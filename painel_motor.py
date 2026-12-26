"""Motor do painel de download: modos Turbo/Leve, fila de aulas e processos do yt-dlp."""
import base64
import collections
import functools
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta

from hotmark import (TITULO_MAX, LoginRecusado, anexos_pela_api, baixar_materiais_da_aula, curso_pela_api, descricao_pela_api,
                     links_video_novos, loga, login_recusado, nome_ate_2_0, nome_existente, pasta_da_aula, salvar_descricao,
                     sanitize_filename, sessao_hotmart, tem_internet)

AQUI = os.path.dirname(os.path.abspath(__file__))

# Valores dos modos. O limite do Leve é o total; o yt-dlp aplica --limit-rate por conexão.
MODOS = {
    'turbo': {'aulas': 3, 'pedacos': 8, 'prioridade_baixa': False},
    'leve': {'aulas': 1, 'pedacos': 2, 'prioridade_baixa': True},
}
MODOS_PADRAO = {'turbo_aulas': 3, 'leve_kbps': 1024}
# Fica na pasta da aula do começo ao fim do download: sem ele, aula interrompida nos materiais passaria por pronta
PENDENTE = '.incompleta'


def _na_janela(hora, inicio, fim):
    if inicio == fim:
        return True  # "das 0h às 0h" = o dia todo
    return inicio <= hora < fim if inicio < fim else (hora >= inicio or hora < fim)


def modo_atual(agora, auto, inicio, fim, override):
    """'turbo' ou 'leve'. A escolha manual (override = (modo, expira)) vale até expirar."""
    if override and agora < override[1]:
        return override[0]
    return 'turbo' if auto and _na_janela(agora.hour, inicio, fim) else 'leve'


def fim_do_periodo(agora, inicio, fim):
    """Próxima virada da janela do Turbo automático (hora de início ou de fim)."""
    hoje = agora.replace(minute=0, second=0, microsecond=0)
    candidatos = [hoje.replace(hour=hh) + timedelta(days=d) for d in (0, 1) for hh in (inicio, fim)]
    return min(c for c in candidatos if c > agora)


def comando_ytdlp(url, saida, modo, leve_kbps=MODOS_PADRAO['leve_kbps']):
    m = MODOS[modo]
    cmd = [sys.executable, '-m', 'yt_dlp', '--newline', '--no-warnings', '--continue',
           '--abort-on-unavailable-fragments', '-N', str(m['pedacos'])]
    if modo == 'leve':
        cmd += ['--limit-rate', f"{max(1, leve_kbps // m['pedacos'])}K"]
    return cmd + ['--add-header', 'Referer:https://play.hotmart.com/',
                  '--add-header', 'Origin:https://play.hotmart.com', '-o', saida, '--', url]


def ler_progresso(linha):
    m = re.match(r'\[download\]\s+([\d.]+)%', linha.strip())
    return float(m.group(1)) if m else None


_UNIDADES = {'B': 1, 'KiB': 1024, 'MiB': 1024 ** 2, 'GiB': 1024 ** 3}


def ler_velocidade(linha):
    """Bytes/s de uma linha de progresso do yt-dlp ('... at 2.50MiB/s ...')."""
    m = re.search(r' at\s+([\d.]+)(B|KiB|MiB|GiB)/s', linha)
    return float(m.group(1)) * _UNIDADES[m.group(2)] if m else None


def estimar_eta(decorrido, feitas, restantes):
    """Segundos até acabar, pelo ritmo desta rodada. Só depois de 2 aulas, para não chutar."""
    return None if feitas < 2 else decorrido / feitas * restantes


def notificar(titulo, texto):
    """Aviso do Windows (toast), sem dependências: usa o WinRT pelo PowerShell."""
    if os.name != 'nt':
        return
    xml = ('<toast><visual><binding template="ToastGeneric"><text>{}</text><text>{}</text>'
           '</binding></visual></toast>').format(
        *(t.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;') for t in (titulo, texto)))
    ps = ("[Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime]|Out-Null;"
          "[Windows.Data.Xml.Dom.XmlDocument,Windows.Data.Xml.Dom,ContentType=WindowsRuntime]|Out-Null;"
          "$x=New-Object Windows.Data.Xml.Dom.XmlDocument;$x.LoadXml($env:HD_XML);"
          r"$id='{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe';"
          "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($id).Show("
          "[Windows.UI.Notifications.ToastNotification]::new($x))")
    try:
        subprocess.Popen(['powershell', '-NoProfile', '-WindowStyle', 'Hidden', '-Command', ps],
                         env=dict(os.environ, HD_XML=xml), creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except OSError:
        pass


def _criar_job():
    """Job do Windows que mata o yt-dlp (e o ffmpeg dele) se o painel morrer."""
    if os.name != 'nt':
        return None
    import ctypes
    from ctypes import wintypes

    class Basico(ctypes.Structure):
        _fields_ = [('a', ctypes.c_int64), ('b', ctypes.c_int64), ('LimitFlags', wintypes.DWORD),
                    ('c', ctypes.c_size_t), ('d', ctypes.c_size_t), ('e', wintypes.DWORD),
                    ('f', ctypes.c_size_t), ('g', wintypes.DWORD), ('h', wintypes.DWORD)]

    class Estendido(ctypes.Structure):
        _fields_ = [('Basic', Basico), ('Io', ctypes.c_uint64 * 6), ('i', ctypes.c_size_t),
                    ('j', ctypes.c_size_t), ('k', ctypes.c_size_t), ('l', ctypes.c_size_t)]

    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    job = k32.CreateJobObjectW(None, None)
    info = Estendido()
    info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not job or not k32.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(info), ctypes.sizeof(info)):
        return None
    return k32, job


def _campo_do_token(token, campo):
    """Um campo do JWT, sem verificar assinatura (None se não der)."""
    try:
        meio = token.split('.')[1]
        return json.loads(base64.urlsafe_b64decode(meio + '=' * (-len(meio) % 4)))[campo]
    except Exception:
        return None


def validade_token(token):
    try:
        return datetime.fromtimestamp(_campo_do_token(token, 'exp'))
    except Exception:
        return None


def _gravar_json(caminho, dados):
    """Grava ao lado e troca no fim: queda de luz no meio não deixa o arquivo pela metade."""
    texto = json.dumps(dados, ensure_ascii=False, indent=2)
    parcial = f'{caminho}.{threading.get_ident()}.tmp'
    with open(parcial, 'w', encoding='utf-8') as f:
        f.write(texto)
    for tentativa in range(20):
        try:
            return os.replace(parcial, caminho)
        except PermissionError:  # no Windows, a troca falha enquanto alguém está lendo o arquivo
            if tentativa == 19:
                os.remove(parcial)
                raise
            time.sleep(0.05)


def _produto(data):
    """Número do produto na Hotmart: o mesmo clube pode ter vários cursos."""
    if data.get('productId'):
        return str(data['productId'])
    urls = (str(aula.get('url', '')) for mod in data.get('modules') or [] for aula in mod.get('lessons') or [])
    return next((m.group(1) for m in (re.search(r'/products/(\d+)/', u) for u in urls) if m), None)


def _matar(processo):
    """Mata o yt-dlp e os filhos dele (só processos que o painel abriu)."""
    if os.name == 'nt':
        subprocess.run(['taskkill', '/T', '/F', '/PID', str(processo.pid)], capture_output=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
        processo.kill()  # o taskkill às vezes falha com o computador ocupado; se já morreu, não faz nada
        return
    try:
        os.killpg(processo.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def _manter_acordado():
    """O Windows não suspende enquanto esta thread viver (ES_CONTINUOUS | ES_SYSTEM_REQUIRED). A tela apaga normalmente."""
    if os.name == 'nt':
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)


def _video_pronto(arq):
    return os.path.isfile(arq) and os.path.getsize(arq) > 10240


def aula_baixada(pasta, titulo, video=True):
    if os.path.exists(os.path.join(pasta, PENDENTE)):
        return False
    return _video_pronto(os.path.join(pasta, f'{titulo}.mp4')) if video else os.path.isdir(pasta)


_PARADO = threading.Event()
_PARADO.set()


class _Rodada:
    def __init__(self, fila, ativos, session=None, base=None):
        # login e pasta do curso desta rodada: trocar de curso no meio não mexe no que ainda está baixando
        self.parar, self.fila, self.ativos, self.session, self.base = threading.Event(), fila, ativos, session, base
        self.inicio, self.feitas = time.time(), 0


def _reaproveitar_nome_antigo(pasta, titulo, completo):
    """
    A coleta antiga grudava lixo no título ("…Disponível até 04022027 às"). Se a aula de mesmo número
    no módulo já tem um vídeo inteiro com outro nome, renomeia para o nome novo em vez de baixar de novo.
    Vale também para a pasta com o título inteiro (completo), de antes do título longo ser cortado.
    """
    modulo, nome = os.path.split(pasta)
    prefixo = nome.split('_', 1)[0] + '_'
    inicio = completo[:TITULO_MAX].rstrip('. ')
    if not os.path.isdir(modulo):
        return
    for outra in os.listdir(modulo):
        velha = os.path.join(modulo, outra)
        # Só a mesma aula: mesmo número e o nome antigo começa com o nome novo (o lixo vinha no fim)
        resto = outra[len(prefixo + inicio):]
        mesma = 'Dispon' in resto or (completo != inicio and outra == prefixo + completo)
        if outra == nome or not outra.startswith(prefixo + inicio) or not mesma or not os.path.isdir(velha):
            continue
        videos = [f for f in os.listdir(velha) if f.endswith('.mp4') and not f.endswith('.parcial.mp4')
                  and os.path.getsize(os.path.join(velha, f)) > 10240]
        if len(videos) != 1:
            continue
        if not os.path.exists(pasta):
            os.rename(velha, pasta)
            os.rename(os.path.join(pasta, videos[0]), os.path.join(pasta, f'{titulo}.mp4'))
        else:
            os.replace(os.path.join(velha, videos[0]), os.path.join(pasta, f'{titulo}.mp4'))
        return


def _serial(metodo):
    """Uma ação de rodar/pausar por vez: sem isso, dois cliques seguidos criam duas rodadas na mesma aula."""
    @functools.wraps(metodo)
    def envolto(self, *a, **k):
        with self._controle:
            return metodo(self, *a, **k)
    return envolto


def _tem_video(lesson):
    return bool(lesson.get('m3u8Url')) or (bool(lesson.get('hash')) and not lesson.get('noVideo'))


def _aulas_do_curso(data, base):
    """(nome do módulo, pasta, título, lesson) de cada aula, pulando módulos desligados."""
    for mi, mod in enumerate(data.get('modules', []), 1):
        if mod.get('ignored') is True or mod.get('enabled') is False:
            continue
        for li, lesson in enumerate(mod.get('lessons', []), 1):
            pasta, titulo = pasta_da_aula(base, mod, mi, lesson, li)
            yield str(mod.get('name', f'Módulo {mi}')), pasta, titulo, lesson


def _id_da_aula(lesson, pasta, base):
    """O que identifica a aula entre uma abertura e outra do painel, mesmo se a lista mudar de ordem."""
    return str(lesson.get('hash') or os.path.relpath(pasta, base))


def _chave(caminho):
    return os.path.normcase(os.path.abspath(caminho))


class Motor:
    """Fila de aulas de um curso, com N trabalhadores conforme o modo (Turbo/Leve)."""

    def __init__(self, raiz=os.path.join(AQUI, 'Cursos'), baixar_video=None,
                 config_path=os.path.join(AQUI, 'painel_config.json'), relogio_segundos=30):
        self.config_path = config_path
        self.baixar_video = baixar_video or self._baixar_ytdlp
        self.config = self._ler_config()
        self.raiz = self.config.get('pasta') or raiz
        self.movendo = self.sem_internet = False
        self.override = None  # (modo, expira) escolhido no interruptor
        self.data, self.base, self.aulas = None, None, []
        self.rodando, self.modo_em_uso, self.token_vencido = False, None, False
        self.session = None
        self._lock = threading.Lock()
        self._controle = threading.RLock()  # ver _serial
        self._local = threading.local()
        self._rodada = None
        self._trabalhadores = []
        self._processos = set()
        self._retomar_apos_login = False
        self._na_frente = []  # ids que passaram na frente do curso todo: valem até o painel fechar
        self._resumos = {}  # cursos fora do ativo: chave do curso.json -> (nome, aulas)
        self._job = _criar_job()
        if relogio_segundos:
            threading.Thread(target=self._relogio, args=(relogio_segundos,), daemon=True).start()

    # ---------- configuração ----------
    def _ler_config(self):
        try:
            with open(self.config_path, encoding='utf-8') as f:
                cfg = json.load(f)
        except (OSError, ValueError):
            cfg = {}
        cfg.setdefault('auto', {'ativo': True, 'inicio': 0, 'fim': 7})
        cfg['modos'] = {**MODOS_PADRAO, **cfg.get('modos', {})}
        cfg.setdefault('fila', [])  # pastas dos próximos cursos, na ordem
        cfg.setdefault('escolhidas', {})  # pasta do curso -> ids das aulas pedidas, na ordem; sem a pasta = curso todo
        cfg.setdefault('continuar', False)  # estava baixando: volta sozinho quando o painel abrir de novo
        return cfg

    def _salvar_config(self):
        _gravar_json(self.config_path, self.config)

    def _lembrar(self, baixando):
        if self.config['continuar'] != baixando:
            self.config['continuar'] = baixando
            self._salvar_config()

    # ---------- curso ----------
    def _pasta_do_curso(self, data):
        nome = str(data.get('courseName') or '')
        nome = nome_existente(self.raiz, sanitize_filename(nome), nome_ate_2_0(nome)) if nome.strip(' .') else 'Curso_Hotmart'
        produto = _produto(data)
        try:
            with open(os.path.join(self.raiz, nome, 'curso.json'), encoding='utf-8') as f:
                outro = _produto(json.load(f))
        except (OSError, ValueError, AttributeError):
            outro = None
        # Dois cursos do mesmo clube chegam com o mesmo nome: o segundo não pode gravar por cima do primeiro
        com_numero = f'{nome} {produto}'
        if produto and ((outro and outro != produto) or os.path.isdir(os.path.join(self.raiz, com_numero))):
            return com_numero
        return nome

    @_serial
    def carregar_curso(self, data):
        """Recebe um curso da extensão. Se outro está baixando, entra na fila em vez de interromper."""
        if not data.get('modules') and data.get('productId'):
            # Coleta rápida: a extensão manda só login + produto, e a grade vem da API
            club = data.get('subdomain') or data.get('courseName', '')
            modulos = curso_pela_api(sessao_hotmart(data), str(data['productId']), club)
            if not modulos:
                raise ValueError('Não consegui pegar a grade do curso na Hotmart. Confira se o login está válido '
                                 'e se a internet está funcionando.')
            data = dict(data, modules=modulos)
        base = os.path.join(self.raiz, self._pasta_do_curso(data))
        os.makedirs(base, exist_ok=True)
        caminho = os.path.join(base, 'curso.json')
        ocupado = self.rodando or self._retomar_apos_login  # baixando, ou parado só à espera de login novo
        if ocupado and not self._eh_ativo(caminho):
            _gravar_json(caminho, data)
            self._resumos.pop(_chave(caminho), None)
            if self._escolhidas(os.path.basename(base), self._aulas_de(caminho)[1]) == []:
                del self.config['escolhidas'][os.path.basename(base)]  # as escolhidas saíram da grade nova
            na_fila = self.enfileirar(os.path.basename(base))
            self.atualizar_login(data.get('token', ''))
            return {'ok': True, 'na_fila': na_fila}
        self.tirar_da_fila(os.path.basename(base))
        self.pausar()
        _gravar_json(caminho, data)
        self.config['ultimo_curso'] = caminho
        self._salvar_config()
        self._montar(data, base)
        if ocupado:
            self.rodar()
        else:
            self._concluir_escolha()

    @_serial
    def atualizar_login(self, token):
        """Troca o login do curso por um mais novo (vindo da extensão) e retoma se parou por login vencido."""
        if not self.data or not token:
            return False
        velho = self.data.get('token', '')
        novo, atual = validade_token(token), validade_token(velho)
        if novo is None or (atual is not None and novo <= atual):
            return False
        contas = {_campo_do_token(token, 'sub'), _campo_do_token(velho, 'sub')} - {None}
        if len(contas) > 1:  # login de outra conta da Hotmart não abre os cursos desta
            return False
        with self._lock:
            self.data['token'] = token
            self.token_vencido = False
            if self.session:
                self.session.headers['authorization'] = f'Bearer {token}'
            retomar, self._retomar_apos_login = self._retomar_apos_login, False
        _gravar_json(os.path.join(self.base, 'curso.json'), self.data)
        if retomar:
            self.pausar()  # um vídeo da rodada antiga pode ainda estar terminando
            self.rodar()
        return True

    @_serial
    def definir_pasta(self, nova, mover=True):
        """Troca a pasta de download. Com mover=True, leva junto o curso já baixado (não baixa de novo)."""
        nova = os.path.normpath(str(nova or ''))
        if not os.path.isabs(nova) or nova.startswith('\\\\'):
            raise ValueError('Escolha uma pasta deste computador, por exemplo D:\\Cursos.')
        antiga = self.base
        if antiga and (_chave(nova) + os.sep).startswith(_chave(antiga) + os.sep):
            raise ValueError('A pasta nova não pode ficar dentro da pasta do curso.')
        estava_rodando = self.rodando
        self.movendo = True
        try:
            self.pausar()
            if any(t.is_alive() for t in self._trabalhadores):
                raise ValueError('Ainda terminando um download. Tente de novo em alguns segundos.')
            os.makedirs(nova, exist_ok=True)
            if mover:  # os outros cursos da vitrine vão junto
                for outro in os.listdir(self.raiz) if os.path.isdir(self.raiz) else []:
                    de, para = os.path.join(self.raiz, outro), os.path.join(nova, outro)
                    if (os.path.isfile(os.path.join(de, 'curso.json')) and not os.path.exists(para)
                            and not (antiga and _chave(de) == _chave(antiga))):
                        shutil.move(de, para)
                self._resumos.clear()
            if self.data:
                base = os.path.join(nova, os.path.basename(antiga))
                if mover and os.path.isdir(antiga) and not os.path.exists(base):
                    shutil.move(antiga, base)  # outro disco: copia tudo e só depois apaga a antiga
                os.makedirs(base, exist_ok=True)
                _gravar_json(os.path.join(base, 'curso.json'), self.data)
                self.config['ultimo_curso'] = os.path.join(base, 'curso.json')
                self._montar(self.data, base)
            self.raiz = self.config['pasta'] = nova
            self._salvar_config()
        finally:
            self.movendo = False
            if estava_rodando:
                self.rodar()

    @_serial
    def definir_modos(self, turbo_aulas, leve_kbps):
        self.config['modos'] = {'turbo_aulas': min(6, max(1, int(turbo_aulas))),
                                'leve_kbps': min(20000, max(128, int(leve_kbps)))}
        self._salvar_config()
        if self.rodando:  # reinicia para aplicar já; o yt-dlp continua do pedaço onde estava
            self.pausar()
            self.rodar()

    def abrir(self, indice, tipo):
        """Abre a pasta da aula ou o vídeo baixado no programa padrão do computador."""
        if not isinstance(indice, int) or not 0 <= indice < len(self.aulas):
            return False
        a = self.aulas[indice]
        if tipo == 'video':
            alvo = os.path.join(a['pasta'], f"{a['titulo']}.mp4")
            if not _video_pronto(alvo):
                return False
        else:
            alvo = a['pasta']
            if not os.path.isdir(alvo):
                return False
        if os.name == 'nt':
            os.startfile(alvo)
        else:
            subprocess.Popen(['open' if sys.platform == 'darwin' else 'xdg-open', alvo])
        return True

    def carregar_ultimo(self):
        caminho = self.config.get('ultimo_curso')
        if not caminho or not os.path.isfile(caminho):
            return False
        try:
            with open(caminho, encoding='utf-8') as f:
                self._montar(json.load(f), os.path.dirname(caminho))
        except Exception as e:  # curso.json quebrado não pode impedir o painel de abrir
            loga(self.raiz, 'ERROR', f'Não abri o último curso ({caminho}): {e}')
            return False
        return True

    def _montar(self, data, base):
        if self.base and os.path.basename(base) != os.path.basename(self.base):
            self._concluir_escolha()  # depois da troca, o que falhou no curso antigo pareceria ainda pendente
            self._na_frente = []
        aulas = []
        for modulo, pasta, titulo, lesson in _aulas_do_curso(data, base):
            video = _tem_video(lesson)
            for regra in (sanitize_filename, nome_ate_2_0):
                if video and not _video_pronto(os.path.join(pasta, f'{titulo}.mp4')):
                    _reaproveitar_nome_antigo(pasta, titulo, regra(lesson.get('title', '')))
            pronta = aula_baixada(pasta, titulo, video)
            aulas.append({'id': _id_da_aula(lesson, pasta, base), 'modulo': modulo, 'titulo': titulo, 'pasta': pasta,
                          'lesson': lesson, 'video': video, 'pct': 0.0, 'motivo': '',
                          'status': 'baixada' if pronta else 'falta'})
        with self._lock:
            if self.base:  # o curso que deixa de ser o ativo baixou mais: o resumo antigo dele não vale
                self._resumos.pop(_chave(os.path.join(self.base, 'curso.json')), None)
            self.data, self.base, self.aulas = data, base, aulas
            self.token_vencido = False

    # ---------- vitrine ----------
    def _curso_json(self, pasta):
        pasta = str(pasta or '')
        caminho = os.path.join(self.raiz, pasta, 'curso.json')
        dentro = _chave(os.path.dirname(os.path.dirname(os.path.abspath(caminho)))) == _chave(self.raiz)
        if pasta in ('', '.', '..') or any(c in pasta for c in '/\\:') or not dentro or not os.path.isfile(caminho):
            raise ValueError('Curso não encontrado na pasta de download.')
        return caminho

    def _eh_ativo(self, caminho):
        return bool(self.base) and _chave(caminho) == _chave(os.path.join(self.base, 'curso.json'))

    def _aulas_de(self, caminho):
        """(nome, aulas) de um curso. O ativo vem da memória; os outros, do disco, sem renomear nada."""
        with self._lock:
            if self._eh_ativo(caminho):
                return (self.data.get('courseName') or os.path.basename(self.base),
                        [{k: a[k] for k in ('id', 'modulo', 'titulo', 'status')} for a in self.aulas])
        chave = _chave(caminho)
        if chave not in self._resumos:
            with open(caminho, encoding='utf-8') as f:
                data = json.load(f)
            base = os.path.dirname(caminho)
            aulas = []
            for modulo, pasta, titulo, lesson in _aulas_do_curso(data, base):
                pronta = aula_baixada(pasta, titulo, _tem_video(lesson))
                aulas.append({'id': _id_da_aula(lesson, pasta, base), 'modulo': modulo, 'titulo': titulo,
                              'status': 'baixada' if pronta else 'falta'})
            self._resumos[chave] = (data.get('courseName') or os.path.basename(base), aulas)
        return self._resumos[chave]

    def cursos(self):
        """Todos os cursos da pasta de download (cada um com curso.json), para a vitrine."""
        try:
            pastas = os.listdir(self.raiz)
        except OSError:
            return []
        lista = []
        for pasta in pastas:
            caminho = os.path.join(self.raiz, pasta, 'curso.json')
            if not os.path.isfile(caminho):
                continue
            try:
                nome, aulas = self._aulas_de(caminho)
                por_modulo = {}
                for a in aulas:
                    feitas, total = por_modulo.get(a['modulo'], (0, 0))
                    por_modulo[a['modulo']] = (feitas + (a['status'] == 'baixada'), total + 1)
                lista.append({'pasta': pasta, 'nome': str(nome), 'total': len(aulas), 'ativo': self._eh_ativo(caminho),
                              'feitas': sum(a['status'] == 'baixada' for a in aulas),
                              'escolhidas': len(self._escolhidas(pasta, aulas) or []),
                              'modulos': [round(f * 100 / t) for f, t in por_modulo.values()]})
            except Exception as e:  # curso.json quebrado ou estranho fica fora, sem derrubar a vitrine
                loga(self.raiz, 'WARN', f'Curso {pasta} fora da vitrine: {e}')
        return sorted(lista, key=lambda c: c['nome'].lower())

    def ver_curso(self, pasta):
        """Aulas de qualquer curso, só para olhar: não pausa o download nem troca o curso ativo."""
        caminho = self._curso_json(pasta)
        self._resumos.pop(_chave(caminho), None)
        nome, aulas = self._aulas_de(caminho)
        feitas = sum(a['status'] == 'baixada' for a in aulas)
        escolha = self._escolhidas(pasta, aulas) or []
        return {'curso': nome, 'pasta': pasta, 'escolhidas': len(escolha),
                'aulas': [{'modulo': a['modulo'], 'titulo': a['titulo'], 'status': a['status'], 'escolhida': i in escolha}
                          for i, a in enumerate(aulas)],
                'contagem': {'baixada': feitas, 'falta': len(aulas) - feitas}}

    @_serial
    def baixar_curso(self, pasta):
        """Passa a baixar este curso (um por vez: o atual pausa e continua de onde parou depois)."""
        caminho = self._curso_json(pasta)
        self.tirar_da_fila(pasta)
        if not self._eh_ativo(caminho):
            self.pausar()
            with open(caminho, encoding='utf-8') as f:
                data = json.load(f)
            self._usar_login_mais_novo(data, caminho)
            self.config['ultimo_curso'] = caminho
            self._salvar_config()
            self._montar(data, os.path.dirname(caminho))
        self.rodar()

    def _usar_login_mais_novo(self, data, caminho):
        """O login novo chega só para o curso ativo; ao trocar de curso na mesma conta, ele vai junto."""
        atual, velho = (self.data or {}).get('token', ''), data.get('token', '')
        conta, validade = _campo_do_token(atual, 'sub'), validade_token(atual)
        if conta and conta == _campo_do_token(velho, 'sub') and validade and validade > (validade_token(velho) or datetime.min):
            data['token'] = atual
            _gravar_json(caminho, data)

    # ---------- aulas escolhidas ----------
    def _escolhidas(self, pasta, aulas):
        """Posições das aulas escolhidas que ainda faltam, na ordem pedida. None = sem escolha (curso todo)."""
        escolha = self.config['escolhidas'].get(pasta)
        if escolha is None:
            return None
        onde = {a['id']: i for i, a in enumerate(aulas) if a['status'] in ('falta', 'baixando')}
        return [onde[x] for x in escolha if x in onde]

    def _escolhidas_do_ativo(self):
        return self._escolhidas(os.path.basename(self.base or ''), self.aulas)

    def _concluir_escolha(self):
        """Tira da config a escolha do curso ativo que se esgotou."""
        if self._escolhidas_do_ativo() == []:
            del self.config['escolhidas'][os.path.basename(self.base)]
            self._salvar_config()

    def _para_escolher(self, pasta, indices):
        """(é o ativo, pasta, aulas) do curso, conferindo as posições que vieram da página."""
        caminho = self._curso_json(pasta)
        self._resumos.pop(_chave(caminho), None)
        aulas = self._aulas_de(caminho)[1]
        if not isinstance(indices, list) or not indices:
            raise ValueError('Escolha pelo menos uma aula.')
        if any(type(i) is not int or not 0 <= i < len(aulas) for i in indices):
            raise ValueError('Aula não encontrada neste curso. Atualize a página e escolha de novo.')
        ativo = self._eh_ativo(caminho)
        return ativo, os.path.basename(self.base) if ativo else pasta, aulas

    @_serial
    def baixar_aulas(self, pasta, indices):
        """Baixa só estas aulas, na ordem pedida. Com o curso todo já baixando, elas passam na frente."""
        ativo, pasta, aulas = self._para_escolher(pasta, indices)
        novas = [i for i in dict.fromkeys(indices) if aulas[i]['status'] != 'baixada']
        if not novas:
            return {'ok': True, 'na_fila': False}
        refeitas = {aulas[i]['id'] for i in novas if aulas[i]['status'] == 'falhou'}
        atual = self.config['escolhidas'].get(pasta)
        if ativo:
            self._esquecer_falhas(novas)
            # Esperando login no meio do curso todo também conta: a escolha não pode encolher o que ia voltar inteiro
            if atual is None and (self._por_na_rodada(novas, na_frente=True) or self.rodando or self._retomar_apos_login):
                self._na_frente = list(dict.fromkeys([aulas[i]['id'] for i in novas] + self._na_frente))
                return {'ok': True, 'na_fila': False, 'na_frente': True}
        ocupado = not ativo and (self.rodando or self._retomar_apos_login)
        if not ativo and atual is None and pasta in self.config['fila']:  # já ia baixar inteiro, e continua assim
            if ocupado:
                return {'ok': True, 'na_fila': True}
            self.baixar_curso(pasta)
            return self.baixar_aulas(pasta, novas)
        self.config['escolhidas'][pasta] = list(dict.fromkeys(
            [x for x in atual or [] if x not in refeitas] + [aulas[i]['id'] for i in novas]))
        self._salvar_config()
        if ocupado:
            return {'ok': True, 'na_fila': self.enfileirar(pasta)}
        if not ativo:
            self.baixar_curso(pasta)
        elif not self._por_na_rodada(novas):
            self.rodar()
        return {'ok': True, 'na_fila': False}

    def _esquecer_falhas(self, indices):
        with self._lock:
            for a in (self.aulas[i] for i in indices):
                if a['status'] == 'falhou':
                    a['status'], a['motivo'] = 'falta', ''

    def _por_na_rodada(self, indices, na_frente=False):
        """Acrescenta aulas ao que está baixando, sem interromper. False se nada está baixando."""
        with self._lock:
            if not self.rodando or self._parar.is_set():
                return False
            novas = [i for i in indices if self.aulas[i]['status'] == 'falta']
            fila = self._rodada.fila
            self._rodada.fila = collections.deque(dict.fromkeys([*novas, *fila] if na_frente else [*fila, *novas]))
            self._completar_trabalhadores()
        return True

    @_serial
    def tirar_aula(self, pasta, indice):
        """Desiste de uma aula escolhida que ainda não começou."""
        ativo, pasta, aulas = self._para_escolher(pasta, [indice])
        escolha, aula = self.config['escolhidas'].get(pasta, []), aulas[indice]['id']
        with self._lock:
            if aula not in escolha or (self.aulas if ativo else aulas)[indice]['status'] != 'falta':
                return
            if ativo and self.rodando:
                self._rodada.fila = collections.deque(i for i in self._rodada.fila if i != indice)
            self.config['escolhidas'][pasta] = [x for x in escolha if x != aula]
        # Rodando ou à espera de login, a escolha vazia fica até o rodar(): sem ela, a retomada baixaria o curso todo
        if self._escolhidas(pasta, aulas) == [] and not (ativo and self.config['continuar']):
            self.tirar_da_fila(pasta)  # antes de apagar: na fila e sem escolha, baixaria inteiro
            del self.config['escolhidas'][pasta]
        self._salvar_config()

    @_serial
    def rodar_tudo(self, pasta):
        """Esquece a escolha e passa a baixar o curso todo."""
        caminho = self._curso_json(pasta)
        ativo = self._eh_ativo(caminho)
        nome = os.path.basename(self.base) if ativo else pasta
        if nome in self.config['escolhidas']:
            if ativo:
                self.pausar()
            del self.config['escolhidas'][nome]
            self._salvar_config()
        self.baixar_curso(pasta)

    # ---------- fila de cursos ----------
    @_serial
    def enfileirar(self, pasta):
        """Põe o curso para baixar quando o atual terminar. True se ficou na fila, False se já começou ou é o atual."""
        if self._eh_ativo(self._curso_json(pasta)):
            return False
        if not self.rodando and not self.token_vencido:
            self.baixar_curso(pasta)
            return False
        if pasta not in self.config['fila']:
            self.config['fila'].append(pasta)
            self._salvar_config()
        return True

    @_serial
    def tirar_da_fila(self, pasta):
        if pasta in self.config['fila']:
            self.config['fila'].remove(pasta)
            self._salvar_config()

    @_serial
    def _proximo_da_fila(self):
        """Curso terminou: começa o próximo da fila que ainda tenha o que baixar."""
        if self.rodando or self.token_vencido:  # já começaram outro, ou outro espera o login
            return
        self._retomar_apos_login = False  # este curso não tem mais o que retomar
        self._lembrar(False)
        self._concluir_escolha()
        while self.config['fila'] and not self.rodando and not self.token_vencido:
            pasta = self.config['fila'][0]
            try:
                self.baixar_curso(pasta)
            except Exception as e:  # curso apagado ou quebrado não trava os outros
                loga(self.raiz, 'ERROR', f'Curso {pasta} saiu da fila: {e}')
                self.tirar_da_fila(pasta)

    # ---------- modo ----------
    def modo(self):
        a = self.config['auto']
        return modo_atual(datetime.now(), a['ativo'], a['inicio'], a['fim'], self.override)

    def definir_turbo(self, ligado):
        a = self.config['auto']
        # Com o automático ligado, a escolha vale até a próxima virada; sem ele, até mudar de novo
        expira = fim_do_periodo(datetime.now(), a['inicio'], a['fim']) if a['ativo'] else datetime.max
        self.override = ('turbo' if ligado else 'leve', expira)
        self._aplicar_modo()

    @_serial
    def definir_auto(self, ativo, inicio, fim):
        self.config['auto'] = {'ativo': bool(ativo), 'inicio': int(inicio) % 24, 'fim': int(fim) % 24}
        self.override = None
        self._salvar_config()
        self._aplicar_modo()

    @_serial
    def _aplicar_modo(self):
        if self.rodando and self.modo() != self.modo_em_uso:
            self.pausar()
            self.rodar()

    def _relogio(self, segundos):
        while True:
            time.sleep(segundos)
            try:
                with self._controle:
                    if self.rodando and self._token_venceu():
                        self.pausar()
                        self._login_vencido()
                    else:
                        self._aplicar_modo()
            except Exception as e:  # o relógio não pode morrer
                loga(self.base or self.raiz, 'ERROR', f'Relógio do painel: {e}')

    def _login_vencido(self):
        if not self.token_vencido:
            self.token_vencido = self._retomar_apos_login = True
            notificar('Login da Hotmart vencido',
                      'Abra qualquer aula da Hotmart com a extensão ligada para o download continuar.')

    def _token_venceu(self):
        validade = validade_token((self.data or {}).get('token', ''))
        return validade is not None and validade <= datetime.now()

    # ---------- rodar / pausar ----------
    @property
    def _parar(self):
        """Sinal de parada da rodada atual (sem rodada: já parado)."""
        return self._rodada.parar if self._rodada else _PARADO

    @_serial
    def rodar(self):
        with self._lock:
            if not self.data or self.rodando or self.movendo:
                return
            escolha = self._escolhidas_do_ativo()
            if escolha is None and all(a['status'] != 'falta' for a in self.aulas):  # só sobraram falhas: Continuar tenta de novo
                for a in self.aulas:
                    if a['status'] == 'falhou':
                        a['status'], a['motivo'] = 'falta', ''
            if escolha is None:
                vez = {x: n for n, x in enumerate(self._na_frente)}
                escolha = sorted((i for i, a in enumerate(self.aulas) if a['status'] == 'falta'),
                                 key=lambda i: vez.get(self.aulas[i]['id'], len(vez)))
            fila = collections.deque(escolha)
            if not fila:
                if self.token_vencido:  # o login novo chama de novo; encerrar a escolha agora faria ele baixar o curso todo
                    return
                if self.config['continuar']:  # o painel fechou (ou o login venceu) bem na emenda entre dois cursos
                    threading.Thread(target=self._proximo_da_fila, daemon=True).start()
                else:
                    self._concluir_escolha()
                return
            if self._token_venceu():
                self._login_vencido()
                self._retomar_apos_login = True  # pausaram com o login já vencido: o aviso não se repete, a retomada sim
                self._lembrar(True)
                return
            self.token_vencido = self._retomar_apos_login = False
            self.rodando, self.modo_em_uso = True, self.modo()
            self.session = sessao_hotmart(self.data)
            # Cada rodada tem sinal, fila e contador próprios: trabalhador antigo não mexe na rodada nova
            self._rodada, self._trabalhadores = _Rodada(fila, 0, self.session, self.base), []
            self._completar_trabalhadores()
        self._lembrar(True)

    def _completar_trabalhadores(self):
        """Inicia os trabalhadores que faltam na rodada para o modo em uso (chamar com _lock)."""
        n = self.config['modos']['turbo_aulas'] if self.modo_em_uso == 'turbo' else MODOS['leve']['aulas']
        novos = [threading.Thread(target=self._trabalhar, args=(self._rodada,), daemon=True)
                 for _ in range(n - self._rodada.ativos)]
        self._rodada.ativos += len(novos)
        self._trabalhadores += novos
        for t in novos:
            t.start()

    @_serial
    def parar(self):
        """Pausa pedida pela pessoa: não volta sozinha ao reabrir o painel nem com login novo."""
        self.pausar()
        self._retomar_apos_login = False
        self._lembrar(False)
        self._concluir_escolha()  # pausou bem quando a última escolhida terminou

    @_serial
    def pausar(self):
        with self._lock:
            if self._rodada:
                self._rodada.parar.set()
            processos, trabalhadores = list(self._processos), list(self._trabalhadores)
        for p in processos:
            _matar(p)
        for t in trabalhadores:
            t.join(2)  # quem ainda estiver baixando materiais termina sozinho e não inicia vídeo
        with self._lock:
            self.rodando = self.sem_internet = False
            for a in self.aulas:
                if a['status'] == 'baixando':
                    a['status'] = 'falta'

    @_serial
    def tentar_falhas(self):
        falhas = [i for i, a in enumerate(self.aulas) if a['status'] == 'falhou']
        if falhas:
            self.baixar_aulas(os.path.basename(self.base), falhas)

    def _trabalhar(self, rodada):
        self._local.rodada = rodada
        _manter_acordado()
        try:
            while rodada.fila and not rodada.parar.is_set():
                if self._token_venceu():
                    self._login_vencido()
                    rodada.parar.set()
                    break
                with self._lock:
                    if not rodada.fila:
                        break
                    aula = self.aulas[rodada.fila.popleft()]
                    aula['status'], aula['pct'] = 'baixando', 0.0
                try:
                    self._baixar_aula(aula, rodada)
                except Exception as e:  # disco cheio, pasta sem permissão: falha a aula, não o curso
                    loga(rodada.base, 'ERROR', f'Aula {aula["titulo"]}: {e}')
                    self._marcar(aula, 'falhou', str(e)[:160])
        finally:
            acabou = False
            with self._lock:
                # Escolheram mais aulas depois que este trabalhador viu a fila vazia: ele continua
                sobrou = bool(rodada.fila) and not rodada.parar.is_set()
                rodada.ativos -= not sobrou
                if rodada.ativos == 0 and rodada is self._rodada:
                    self.rodando = False
                    for a in self.aulas:
                        if a['status'] == 'baixando':
                            a['status'] = 'falta'
                    acabou = not rodada.parar.is_set()
                    escolha = self.config['escolhidas'].get(os.path.basename(self.base))
                    c = collections.Counter(a['status'] for a in self.aulas if escolha is None or a['id'] in escolha)
            if sobrou:
                self._trabalhar(rodada)
            elif acabou:
                texto = f"{c['baixada']} de {c.total()} aulas {'' if escolha is None else 'escolhidas '}baixadas"
                notificar('Download concluído', texto + (f", {c['falhou']} falharam." if c['falhou'] else '.'))
                threading.Thread(target=self._proximo_da_fila, daemon=True).start()

    def _esperar_internet(self, rodada):
        """False se a internet está de pé. Se caiu, espera voltar (ou a pausa) e devolve True: a aula tenta de novo."""
        if tem_internet():
            return False
        loga(rodada.base, 'WARN', 'Sem internet: esperando voltar')
        self.sem_internet = True
        while not rodada.parar.wait(20) and not tem_internet():
            pass
        self.sem_internet = False
        return True

    def _login_caiu(self, rodada, produto):
        """True se a Hotmart recusou o login do curso: para a rodada, em vez de marcar aula por aula como falha."""
        if not produto or rodada.parar.is_set() or not login_recusado(rodada.session, produto):
            return False
        with self._lock:  # pausaram ou trocaram de curso enquanto a resposta vinha: não é mais assunto desta rodada
            if rodada.parar.is_set():
                return True
            rodada.parar.set()
        self._login_vencido()
        return True

    def _materiais(self, aula, produto, rodada):
        """Descrição e anexos da aula. Devolve o motivo da falha ('' se deu tudo certo)."""
        lesson, pasta = aula['lesson'], aula['pasta']
        try:
            os.makedirs(pasta, exist_ok=True)
            open(os.path.join(pasta, PENDENTE), 'w').close()
            anexos = lesson.get('attachments')
            if lesson.get('hash') and produto:
                if not lesson.get('description'):
                    lesson['description'] = descricao_pela_api(rodada.session, produto, lesson['hash'])
                # link assinado vence: pede na hora e não guarda no curso.json
                da_api = anexos_pela_api(rodada.session, produto, lesson['hash'], rodada.base)
                if da_api is None and not anexos:
                    return 'não consegui ver os materiais da aula'
                anexos = da_api or anexos
            if lesson.get('description'):
                salvar_descricao(pasta, lesson['description'])
            _, falhas = baixar_materiais_da_aula(pasta, {**lesson, 'attachments': anexos or []}, rodada.session, rodada.base)
            return f"{falhas} {'material não baixou' if falhas == 1 else 'materiais não baixaram'}" if falhas else ''
        except Exception as e:
            loga(rodada.base, 'ERROR', f'Materiais de {aula["titulo"]}: {e}')
            return 'os materiais da aula falharam'

    def _baixar_aula(self, aula, rodada):
        lesson, pasta = aula['lesson'], aula['pasta']
        m = re.search(r'/products/(\d+)/', lesson.get('url', ''))
        produto = m.group(1) if m else None
        falta_material = self._materiais(aula, produto, rodada)
        if falta_material and not rodada.parar.is_set() and self._esperar_internet(rodada) and not rodada.parar.is_set():
            falta_material = self._materiais(aula, produto, rodada)
        if rodada.parar.is_set() or (falta_material and self._login_caiu(rodada, produto)):
            return  # pausado: a aula volta para "falta"
        if not aula['video']:
            return self._concluir(aula, falta_material)
        saida = os.path.join(pasta, f'{aula["titulo"]}.mp4')
        motivo, tentativas = '', 0
        while tentativas < 2:
            try:
                novos = links_video_novos(rodada.session, produto, lesson['hash']) if produto and lesson.get('hash') else None
            except LoginRecusado:
                novos = None
                if self._login_caiu(rodada, produto):
                    return
            if rodada.parar.is_set():
                return
            if novos == []:
                aula['video'] = False
                return self._concluir(aula, falta_material)
            urls, ok = novos or [lesson.get('m3u8Url')], True
            if not urls[0]:
                ok, motivo = False, 'não consegui pedir o link do vídeo (internet ou login)'
            else:
                # Vídeos extras antes do principal: "Título.mp4" só existe quando a aula inteira terminou
                extras = [os.path.join(pasta, f'{aula["titulo"]} ({i}).mp4') for i in range(2, len(urls) + 1)]
                for url, arq in zip(urls[1:] + urls[:1], extras + [saida]):
                    if _video_pronto(arq):
                        continue
                    ok, motivo = self.baixar_video(url, arq, self.modo_em_uso,
                                                   lambda pct, vel=None: aula.update(pct=pct, vel=vel or 0))
                    if rodada.parar.is_set():
                        return
                    if not ok:
                        break
            if ok:
                rodada.feitas += 1
                return self._concluir(aula, falta_material)
            aula['vel'] = 0
            if not self._esperar_internet(rodada):  # queda de internet não gasta tentativa
                tentativas += 1
            if rodada.parar.is_set():
                return
        loga(rodada.base, 'ERROR', f'Vídeo falhou ({aula["titulo"]}): {motivo}')
        self._marcar(aula, 'falhou', motivo)

    def _concluir(self, aula, falta_material):
        if falta_material:
            return self._marcar(aula, 'falhou', falta_material)
        if os.path.exists(os.path.join(aula['pasta'], PENDENTE)):
            os.remove(os.path.join(aula['pasta'], PENDENTE))
        self._marcar(aula, 'baixada')

    def _marcar(self, aula, status, motivo=''):
        with self._lock:
            aula['status'], aula['motivo'], aula['vel'] = status, motivo, 0
            if status == 'baixada':
                aula['pct'] = 100.0

    def _baixar_ytdlp(self, url, saida, modo, ao_progresso):
        flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        if MODOS[modo]['prioridade_baixa']:
            flags |= getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0)
        rodada = getattr(self._local, 'rodada', None)
        with self._lock:  # mesmo lock do pausar(): ou vê a parada, ou entra na lista que ele mata
            if rodada is None or rodada.parar.is_set():
                return False, 'pausado'
            p = subprocess.Popen(comando_ytdlp(url, saida, modo, self.config['modos']['leve_kbps']),
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, encoding='utf-8', errors='replace', creationflags=flags,
                                 start_new_session=os.name != 'nt')
            self._processos.add(p)
            if self._job:
                from ctypes import wintypes
                k32, job = self._job
                k32.AssignProcessToJobObject(wintypes.HANDLE(job), wintypes.HANDLE(int(p._handle)))
        ultimas = collections.deque(maxlen=8)
        try:
            for linha in p.stdout:
                pct = ler_progresso(linha)
                if pct is not None:
                    ao_progresso(pct, ler_velocidade(linha))
                elif linha.strip():
                    ultimas.append(linha.strip())
            p.wait()
        finally:
            self._processos.discard(p)
        if p.returncode == 0 and _video_pronto(saida):
            return True, 'OK'
        if '403' in '\n'.join(ultimas):
            return False, '403 (link recusado)'
        erro = next((x for x in reversed(ultimas) if 'ERROR' in x), ultimas[-1] if ultimas else 'yt-dlp falhou')
        return False, re.sub(r'https?://\S+', '<link>', erro)[:160]

    # ---------- estado ----------
    def estado(self):
        with self._lock:
            contagem = collections.Counter(a['status'] for a in self.aulas)
            validade = validade_token((self.data or {}).get('token', ''))
            manual = self.override if self.override and datetime.now() < self.override[1] else None
            r = self._rodada
            escolha = self._escolhidas_do_ativo()
            restantes = contagem['falta'] + contagem['baixando'] if escolha is None else len(escolha)
            eta = estimar_eta(time.time() - r.inicio, r.feitas, restantes) if self.rodando and r else None
            return {
                'curso': (self.data or {}).get('courseName'),
                'pasta_curso': os.path.basename(self.base) if self.base else None,
                'rodando': self.rodando,
                'sem_internet': self.sem_internet,
                'fila': list(self.config['fila']),
                'modo': self.modo(),
                'turbo_auto': dict(self.config['auto']),
                'turbo_manual_ate': (None if not manual else 'sem prazo' if manual[1] == datetime.max
                                     else manual[1].strftime('%d/%m %H:%M')),
                'token_valido_ate': validade.strftime('%d/%m/%Y %H:%M') if validade else None,
                'token_vencido': self.token_vencido or self._token_venceu(),
                'contagem': {k: contagem.get(k, 0) for k in ('baixada', 'baixando', 'falhou', 'falta')},
                'velocidade': sum(x.get('vel', 0) for x in self.aulas if x['status'] == 'baixando'),
                'eta_segundos': round(eta) if eta is not None else None,
                'modos': dict(self.config['modos']),
                'pasta': self.raiz,
                'movendo': self.movendo,
                'escolhidas': len(escolha or []),
                'aulas': [{'modulo': x['modulo'], 'titulo': x['titulo'], 'status': x['status'], 'video': x['video'],
                           'pct': round(x['pct'], 1), 'motivo': x['motivo'], 'escolhida': i in (escolha or [])}
                          for i, x in enumerate(self.aulas)],
            }
