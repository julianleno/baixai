import base64
import json
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import painel_motor
from painel_motor import Motor

SEGREDO = 'SEGREDO123'


def token(exp):
    meio = base64.urlsafe_b64encode(json.dumps({'exp': exp, 'x': SEGREDO}).encode()).decode().rstrip('=')
    return f'h.{meio}.s'


def curso(exp=None):
    aulas = [{'title': f'A{i}', 'hash': f'h{i}', 'url': 'https://hotmart.com/club/x/products/1/content/h',
              'm3u8Url': 'https://velho/m.m3u8'} for i in range(3)]
    return {'courseName': 'Curso T', 'subdomain': 'x', 'token': token(exp or time.time() + 3600),
            'modules': [{'name': 'Mod', 'order': 1, 'lessons': aulas}]}


def esperar(cond, seg=5):
    fim = time.time() + seg
    while time.time() < fim:
        if cond():
            return True
        time.sleep(0.02)
    return False


def novo_motor(tmp_path, monkeypatch, baixar):
    monkeypatch.setattr(painel_motor, 'links_video_novos', lambda s, p, h: [f'https://novo/{h}.m3u8'])
    monkeypatch.setattr(painel_motor, 'baixar_materiais_da_aula', lambda *a, **k: (False, 0))
    monkeypatch.setattr(painel_motor, 'anexos_pela_api', lambda *a, **k: [])
    monkeypatch.setattr(painel_motor, 'tem_internet', lambda: True)
    monkeypatch.setattr(painel_motor, 'login_recusado', lambda *a: False)
    m = Motor(raiz=str(tmp_path / 'Cursos'), baixar_video=baixar,
              config_path=str(tmp_path / 'cfg.json'), relogio_segundos=None)
    m.config['auto']['ativo'] = False  # modo Leve fixo (1 trabalhador), independente da hora do teste
    return m


def grava(saida):
    with open(saida, 'wb') as f:
        f.write(b'x' * 20000)


def test_fila_pula_baixadas(tmp_path, monkeypatch):
    chamadas = []

    def baixar(url, saida, modo, ao_progresso):
        chamadas.append(url)
        grava(saida)
        return True, 'OK'

    m = novo_motor(tmp_path, monkeypatch, baixar)
    m.carregar_curso(curso())
    pasta = m.aulas[0]['pasta']
    os.makedirs(pasta, exist_ok=True)
    grava(os.path.join(pasta, 'A0.mp4'))
    m.carregar_curso(curso())
    m.rodar()
    assert esperar(lambda: not m.estado()['rodando'])
    assert sorted(chamadas) == ['https://novo/h1.m3u8', 'https://novo/h2.m3u8']
    assert m.estado()['contagem']['baixada'] == 3


def test_pausar_e_continuar(tmp_path, monkeypatch):
    liberar = threading.Event()

    def baixar(url, saida, modo, ao_progresso):
        ao_progresso(10.0)
        while not liberar.is_set():
            if m._parar.is_set():
                return False, 'pausado'
            time.sleep(0.01)
        grava(saida)
        return True, 'OK'

    m = novo_motor(tmp_path, monkeypatch, baixar)
    m.carregar_curso(curso())
    m.rodar()
    assert esperar(lambda: m.estado()['contagem']['baixando'] == 1)
    m.pausar()
    e = m.estado()
    assert e['rodando'] is False and e['contagem']['baixada'] == 0 and e['contagem']['falta'] == 3
    liberar.set()
    m.rodar()
    assert esperar(lambda: m.estado()['contagem']['baixada'] == 3)


def test_falha_tenta_duas_vezes(tmp_path, monkeypatch):
    chamadas = []

    def baixar(url, saida, modo, ao_progresso):
        chamadas.append(url)
        return False, '403 (link recusado)'

    m = novo_motor(tmp_path, monkeypatch, baixar)
    c = curso()
    c['modules'][0]['lessons'] = c['modules'][0]['lessons'][:1]
    m.carregar_curso(c)
    m.rodar()
    assert esperar(lambda: not m.estado()['rodando'])
    aula = m.estado()['aulas'][0]
    assert len(chamadas) == 2 and aula['status'] == 'falhou' and aula['motivo'] == '403 (link recusado)'
    m.tentar_falhas()
    assert esperar(lambda: len(chamadas) == 4 and not m.estado()['rodando'])


def test_para_quando_token_vencido(tmp_path, monkeypatch):
    chamadas = []
    m = novo_motor(tmp_path, monkeypatch, lambda *a: chamadas.append(a) or (True, 'OK'))
    m.carregar_curso(curso(exp=time.time() - 60))
    m.rodar()
    time.sleep(0.2)
    e = m.estado()
    assert chamadas == [] and e['token_vencido'] is True and e['rodando'] is False


def test_estado_sem_token(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.carregar_curso(curso())
    assert SEGREDO not in json.dumps(m.estado(), default=str)


def test_carregar_ultimo(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.carregar_curso(curso())
    m2 = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    assert m2.carregar_ultimo() is True and m2.estado()['curso'] == 'Curso T'


def test_pausar_durante_materiais_nao_inicia_video(tmp_path, monkeypatch):
    chamadas = []
    m = novo_motor(tmp_path, monkeypatch, lambda *a: chamadas.append(a) or (True, 'OK'))
    monkeypatch.setattr(painel_motor, 'baixar_materiais_da_aula', lambda *a, **k: (time.sleep(0.5), 0))
    m.carregar_curso(curso())
    m.rodar()
    time.sleep(0.1)
    inicio = time.time()
    m.pausar()
    assert time.time() - inicio < 3
    time.sleep(1)
    assert chamadas == []
    assert m.estado()['contagem']['falta'] == 3


def test_troca_de_modo_nao_baixa_a_mesma_aula_duas_vezes(tmp_path, monkeypatch):
    saidas = []
    m = novo_motor(tmp_path, monkeypatch, None)
    m.baixar_video = lambda url, saida, modo, p: (saidas.append(saida), grava(saida), (True, 'OK'))[2]
    monkeypatch.setattr(painel_motor, 'baixar_materiais_da_aula', lambda *a, **k: (time.sleep(0.3), 0))
    m.carregar_curso(curso())
    m.rodar()
    time.sleep(0.1)
    m.pausar()
    m.rodar()
    assert esperar(lambda: not m.estado()['rodando'] and m.estado()['contagem']['baixada'] == 3)
    time.sleep(0.6)
    assert len(saidas) == len(set(saidas)) == 3


def test_turbo_manual_sem_auto_nao_expira(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.definir_turbo(True)
    assert m.override[1] == painel_motor.datetime.max


def test_falha_ao_pedir_link_nao_vira_sem_video(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    monkeypatch.setattr(painel_motor, 'links_video_novos', lambda s, p, h: None)
    c = curso()
    c['modules'][0]['lessons'] = [dict(c['modules'][0]['lessons'][0], m3u8Url='')]
    m.carregar_curso(c)
    m.rodar()
    assert esperar(lambda: not m.estado()['rodando'])
    assert m.estado()['aulas'][0]['status'] == 'falhou'


def test_reenviar_curso_continua_se_estava_rodando(tmp_path, monkeypatch):
    liberar = threading.Event()

    def baixar(url, saida, modo, p):
        while not liberar.is_set():
            if m._parar.is_set():
                return False, 'pausado'
            time.sleep(0.01)
        grava(saida)
        return True, 'OK'

    m = novo_motor(tmp_path, monkeypatch, baixar)
    m.carregar_curso(curso())
    m.rodar()
    assert esperar(lambda: m.estado()['contagem']['baixando'] == 1)
    m.carregar_curso(curso())
    assert m.estado()['rodando'] is True
    liberar.set()
    assert esperar(lambda: m.estado()['contagem']['baixada'] == 3)


def test_nome_de_curso_perigoso_fica_dentro_da_raiz(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    c = curso(); c['courseName'] = '..'
    m.carregar_curso(c)
    assert os.path.dirname(os.path.abspath(m.base)) == os.path.abspath(m.raiz)


def test_avisa_quando_termina(tmp_path, monkeypatch):
    avisos = []
    monkeypatch.setattr(painel_motor, 'notificar', lambda titulo, texto: avisos.append(titulo))
    m = novo_motor(tmp_path, monkeypatch, lambda url, saida, modo, p: (grava(saida), (True, 'OK'))[1])
    m.carregar_curso(curso())
    m.rodar()
    assert esperar(lambda: avisos == ['Download concluído'])


def test_avisa_quando_login_vence(tmp_path, monkeypatch):
    avisos = []
    monkeypatch.setattr(painel_motor, 'notificar', lambda titulo, texto: avisos.append(titulo))
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.carregar_curso(curso(exp=time.time() - 60))
    m.rodar()
    assert avisos == ['Login da Hotmart vencido']


def test_atualizar_login_retoma(tmp_path, monkeypatch):
    monkeypatch.setattr(painel_motor, 'notificar', lambda *a: None)
    m = novo_motor(tmp_path, monkeypatch, lambda url, saida, modo, p: (grava(saida), (True, 'OK'))[1])
    m.carregar_curso(curso(exp=time.time() - 60))
    m.rodar()
    assert m.estado()['token_vencido'] is True
    m.atualizar_login(token(time.time() + 3600))
    assert m.estado()['token_vencido'] is False
    assert esperar(lambda: m.estado()['contagem']['baixada'] == 3)
    with open(os.path.join(m.base, 'curso.json'), encoding='utf-8') as f:
        assert json.load(f)['token'] == m.data['token']


def test_definir_modos(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.definir_modos(turbo_aulas=9, leve_kbps=50)
    assert m.config['modos'] == {'turbo_aulas': 6, 'leve_kbps': 128}
    assert m.estado()['modos'] == {'turbo_aulas': 6, 'leve_kbps': 128}


def test_abrir_pasta_e_video(tmp_path, monkeypatch):
    abertos = []
    if os.name == 'nt':
        monkeypatch.setattr(painel_motor.os, 'startfile', lambda p: abertos.append(p))
    else:
        monkeypatch.setattr(painel_motor.subprocess, 'Popen', lambda cmd: abertos.append(cmd[1]))
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.carregar_curso(curso())
    pasta = m.aulas[0]['pasta']; os.makedirs(pasta); grava(os.path.join(pasta, 'A0.mp4'))
    assert m.abrir(0, 'video') is True and abertos[-1].endswith('A0.mp4')
    assert m.abrir(0, 'pasta') is True and abertos[-1] == pasta
    assert m.abrir(1, 'video') is False
    assert m.abrir(99, 'pasta') is False


def test_curso_so_com_produto_monta_pela_api(tmp_path, monkeypatch):
    monkeypatch.setattr(painel_motor, 'curso_pela_api', lambda s, pid, club: [
        {'name': 'Mod', 'order': 1, 'lessons': [{'title': 'A0', 'hash': 'h0', 'order': 1,
                                                 'url': f'https://hotmart.com/pt-BR/club/{club}/products/{pid}/content/h0'}]}])
    descricoes = []
    monkeypatch.setattr(painel_motor, 'descricao_pela_api', lambda s, pid, h: '<p>desc</p>')
    monkeypatch.setattr(painel_motor, 'salvar_descricao', lambda pasta, html: descricoes.append(html))
    m = novo_motor(tmp_path, monkeypatch, lambda url, saida, modo, p: (grava(saida), (True, 'OK'))[1])
    m.carregar_curso({'courseName': 'meu-clube', 'subdomain': 'meu-clube', 'productId': '123',
                      'token': token(time.time() + 3600)})
    assert [a['titulo'] for a in m.aulas] == ['A0']
    m.rodar()
    assert esperar(lambda: m.estado()['contagem']['baixada'] == 1)
    assert descricoes == ['<p>desc</p>']


def test_curso_pela_api_falhou(tmp_path, monkeypatch):
    monkeypatch.setattr(painel_motor, 'curso_pela_api', lambda *a: None)
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    import pytest
    with pytest.raises(ValueError):
        m.carregar_curso({'courseName': 'c', 'subdomain': 'c', 'productId': '1', 'token': token(time.time() + 60)})


def test_reaproveita_video_com_nome_antigo(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    c = curso()
    c['modules'][0]['lessons'][1]['title'] = 'A1 Disponível até 04022027 às'
    m.carregar_curso(c)
    velha = m.aulas[1]['pasta']
    os.makedirs(velha); grava(os.path.join(velha, 'A1 Disponível até 04022027 às.mp4'))
    c['modules'][0]['lessons'][1]['title'] = 'A1'  # nome limpo, como vem da API
    m.carregar_curso(c)
    a = m.aulas[1]
    assert a['status'] == 'baixada'
    assert os.path.isfile(os.path.join(a['pasta'], 'A1.mp4')) and not os.path.exists(velha)


def test_trocar_pasta_move_o_curso(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.carregar_curso(curso())
    pasta = m.aulas[0]['pasta']; os.makedirs(pasta); grava(os.path.join(pasta, 'A0.mp4'))
    nova = str(tmp_path / 'Outro HD' / 'Cursos')
    m.definir_pasta(nova, mover=True)
    assert m.raiz == nova and m.config['pasta'] == nova
    assert m.estado()['contagem']['baixada'] == 1 and m.aulas[0]['pasta'].startswith(nova)
    assert not os.path.exists(pasta)
    assert m.config['ultimo_curso'].startswith(nova)


def test_trocar_pasta_sem_mover(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.carregar_curso(curso())
    pasta = m.aulas[0]['pasta']; os.makedirs(pasta); grava(os.path.join(pasta, 'A0.mp4'))
    m.definir_pasta(str(tmp_path / 'Nova'), mover=False)
    assert os.path.exists(pasta) and m.estado()['contagem']['baixada'] == 0
    assert os.path.isfile(m.config['ultimo_curso'])


def test_pasta_relativa_recusada(tmp_path, monkeypatch):
    import pytest
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    with pytest.raises(ValueError):
        m.definir_pasta('relativa/x')


def test_motor_usa_pasta_salva(tmp_path, monkeypatch):
    cfg = tmp_path / 'cfg.json'
    cfg.write_text(json.dumps({'pasta': str(tmp_path / 'Salva')}), encoding='utf-8')
    m = Motor(raiz=str(tmp_path / 'Padrao'), config_path=str(cfg), relogio_segundos=None)
    assert m.raiz == str(tmp_path / 'Salva') and m.estado()['pasta'] == m.raiz


def test_aula_com_varios_videos_baixa_todos(tmp_path, monkeypatch):
    feitos = []

    def baixar(url, saida, modo, p):
        feitos.append((url, os.path.basename(saida)))
        if url.endswith('v2') and len(feitos) == 1:
            return False, 'caiu'  # 1ª tentativa do extra falha; a 2ª pula o que já existe
        grava(saida)
        return True, 'OK'

    m = novo_motor(tmp_path, monkeypatch, baixar)
    monkeypatch.setattr(painel_motor, 'links_video_novos', lambda s, p, h: ['u/v1', 'u/v2', 'u/v3'])
    c = curso()
    c['modules'][0]['lessons'] = c['modules'][0]['lessons'][:1]
    m.carregar_curso(c)
    m.rodar()
    assert esperar(lambda: not m.estado()['rodando'])
    # extras antes do principal: A0.mp4 só existe quando a aula inteira terminou
    assert feitos == [('u/v2', 'A0 (2).mp4'),
                      ('u/v2', 'A0 (2).mp4'), ('u/v3', 'A0 (3).mp4'), ('u/v1', 'A0.mp4')]
    assert sorted(os.listdir(m.aulas[0]['pasta'])) == ['A0 (2).mp4', 'A0 (3).mp4', 'A0.mp4']
    assert m.estado()['aulas'][0]['status'] == 'baixada'


def test_nao_reaproveita_video_de_outra_aula_com_nome_parecido(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    c = curso()
    c['modules'][0]['lessons'][1]['title'] = 'A1 2'
    m.carregar_curso(c)
    outra = m.aulas[1]['pasta']
    os.makedirs(outra); grava(os.path.join(outra, 'A1 2.mp4'))
    c['modules'][0]['lessons'][1]['title'] = 'A1'  # "Live" não pode roubar o vídeo da "Live 2"
    m.carregar_curso(c)
    assert m.aulas[1]['status'] == 'falta' and os.path.isfile(os.path.join(outra, 'A1 2.mp4'))


def test_pasta_dentro_do_curso_ou_de_rede_recusada(tmp_path, monkeypatch):
    import pytest
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.carregar_curso(curso())
    raiz = m.raiz
    for ruim in [os.path.join(m.base, 'sub'), r'\servidor\share\x']:
        with pytest.raises(ValueError):
            m.definir_pasta(ruim)
        assert m.raiz == raiz and m.config.get('pasta') in (None, raiz)


def test_pasta_nao_muda_se_mover_falhar(tmp_path, monkeypatch):
    import pytest
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.carregar_curso(curso())
    os.makedirs(m.base, exist_ok=True)
    raiz = m.raiz

    def falha(*a):
        raise OSError('disco cheio')
    monkeypatch.setattr(painel_motor.shutil, 'move', falha)
    with pytest.raises(OSError):
        m.definir_pasta(str(tmp_path / 'Nova'))
    assert m.raiz == raiz and m.config.get('pasta') in (None, raiz) and not m.movendo


def test_trocas_de_modo_seguidas_nao_baixam_a_mesma_aula_duas_vezes(tmp_path, monkeypatch):
    ativos, dobrou, trava = set(), [], threading.Lock()
    liberar = threading.Event()

    def baixar(url, saida, modo, p):
        with trava:
            if saida in ativos:
                dobrou.append(saida)
            ativos.add(saida)
        try:
            while not liberar.is_set():
                if painel_motor._PARADO.is_set() and m._local.rodada.parar.is_set():
                    return False, 'pausado'
                time.sleep(0.005)
            grava(saida)
            return True, 'OK'
        finally:
            with trava:
                ativos.discard(saida)

    m = novo_motor(tmp_path, monkeypatch, baixar)
    m.config['modos']['turbo_aulas'] = 3
    m.carregar_curso(curso())
    m.definir_turbo(True)
    m.rodar()
    esperar(lambda: len(ativos) == 3)

    def mexe():
        for i in range(5):
            m.definir_modos(2 + i % 2, 1024)
    ts = [threading.Thread(target=mexe) for _ in range(3)]
    [t.start() for t in ts]; [t.join() for t in ts]
    liberar.set()
    assert esperar(lambda: not m.estado()['rodando'], 15)
    assert dobrou == [] and m.estado()['contagem']['baixada'] == 3


def test_reaproveita_pasta_com_titulo_longo_inteiro(tmp_path, monkeypatch):
    # Antes o título longo não era cortado: a aula já baixada com o nome inteiro não baixa de novo
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    c = curso()
    longo = 'Como precificar ' + 'x' * 70
    c['modules'][0]['lessons'][1]['title'] = longo
    m.carregar_curso(c)
    velha = os.path.join(os.path.dirname(m.aulas[1]['pasta']), '02_' + longo)
    os.makedirs(velha, exist_ok=True); grava(os.path.join(velha, longo + '.mp4'))
    m.carregar_curso(c)
    a = m.aulas[1]
    assert a['status'] == 'baixada' and not os.path.exists(velha)
    assert os.path.isfile(os.path.join(a['pasta'], a['titulo'] + '.mp4'))


YTDLP_FALSO = r'''
import sys
saida, jeito = sys.argv[1], sys.argv[2]
if jeito == 'ok':
    print('[download]  50.0% of 10MiB at 2.00MiB/s', flush=True)
    open(saida, 'wb').write(b'x' * 20000)
    print('[download] 100.0% of 10MiB at 2.00MiB/s', flush=True)
elif jeito == '403':
    print('ERROR: unable to download: HTTP Error 403: Forbidden'); sys.exit(1)
else:
    print('ERROR: falhou em https://cdn/segredo?token=abc'); sys.exit(1)
'''


def ytdlp_falso(tmp_path, monkeypatch, jeito):
    monkeypatch.setattr(painel_motor, 'comando_ytdlp', lambda url, saida, *a: [sys.executable, '-c', YTDLP_FALSO, saida, jeito])
    m = Motor(raiz=str(tmp_path), config_path=str(tmp_path / 'cfg.json'), relogio_segundos=None)
    m._local.rodada = painel_motor._Rodada(None, 1)
    return m


def test_ytdlp_de_verdade_baixa_e_mostra_progresso(tmp_path, monkeypatch):
    m = ytdlp_falso(tmp_path, monkeypatch, 'ok')
    progresso = []
    saida = str(tmp_path / 'Aula.mp4')
    assert m._baixar_ytdlp('https://m3u8', saida, 'leve', lambda pct, vel: progresso.append((pct, vel))) == (True, 'OK')
    assert progresso == [(50.0, 2 * 1024 ** 2), (100.0, 2 * 1024 ** 2)]
    assert not m._processos  # processo saiu da lista que o pausar mata


def test_ytdlp_erros_viram_motivo_sem_link(tmp_path, monkeypatch):
    m = ytdlp_falso(tmp_path, monkeypatch, '403')
    assert m._baixar_ytdlp('u', str(tmp_path / 'A.mp4'), 'turbo', lambda *a: None) == (False, '403 (link recusado)')
    m = ytdlp_falso(tmp_path, monkeypatch, 'erro')
    ok, motivo = m._baixar_ytdlp('u', str(tmp_path / 'A.mp4'), 'turbo', lambda *a: None)
    assert not ok and 'segredo' not in motivo and '<link>' in motivo


def test_ytdlp_nao_comeca_se_ja_pausou(tmp_path, monkeypatch):
    m = ytdlp_falso(tmp_path, monkeypatch, 'ok')
    m._local.rodada.parar.set()
    assert m._baixar_ytdlp('u', str(tmp_path / 'A.mp4'), 'leve', lambda *a: None) == (False, 'pausado')
    assert not (tmp_path / 'A.mp4').exists()


def dois_cursos(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    a, b = curso(), curso()
    a['courseName'], b['courseName'] = 'Curso A', 'Curso B'
    m.carregar_curso(a)
    pasta = m.aulas[0]['pasta']
    os.makedirs(pasta); grava(os.path.join(pasta, m.aulas[0]['titulo'] + '.mp4'))
    m.carregar_curso(b)  # B fica ativo
    return m


def test_vitrine_lista_os_cursos_da_pasta(tmp_path, monkeypatch):
    m = dois_cursos(tmp_path, monkeypatch)
    v = m.cursos()
    assert [(c['pasta'], c['feitas'], c['total'], c['ativo']) for c in v] == [('Curso A', 1, 3, False), ('Curso B', 0, 3, True)]
    assert v[0]['modulos'] == [33] and v[0]['nome'] == 'Curso A'
    assert m.estado()['pasta_curso'] == 'Curso B'


def test_ver_curso_nao_pausa_nem_renomeia(tmp_path, monkeypatch):
    m = dois_cursos(tmp_path, monkeypatch)
    velha = os.path.join(tmp_path, 'Cursos', 'Curso A', '01_Mod', '02_A1 Disponível até 04022027 às')
    os.makedirs(velha); grava(os.path.join(velha, 'x.mp4'))
    m.rodando = True  # finge que está baixando
    r = m.ver_curso('Curso A')
    assert m.rodando and os.path.isdir(velha)
    assert r['curso'] == 'Curso A' and r['contagem'] == {'baixada': 1, 'falta': 2}
    assert [a['status'] for a in r['aulas']] == ['baixada', 'falta', 'falta']


def test_baixar_outro_curso_troca_o_ativo(tmp_path, monkeypatch):
    m = dois_cursos(tmp_path, monkeypatch)
    m.baixar_curso('Curso A')
    assert esperar(lambda: not m.rodando)
    assert m.estado()['pasta_curso'] == 'Curso A' and m.estado()['contagem']['baixada'] == 3
    assert m.config['ultimo_curso'].endswith(os.path.join('Curso A', 'curso.json'))
    assert [c['feitas'] for c in m.cursos()] == [3, 0]


def test_baixar_o_curso_ativo_so_roda(tmp_path, monkeypatch):
    m = dois_cursos(tmp_path, monkeypatch)
    aulas = m.aulas
    m.baixar_curso('Curso B')
    assert esperar(lambda: not m.rodando)
    assert m.aulas is aulas and m.estado()['contagem']['baixada'] == 3


def test_pasta_de_curso_invalida_recusada(tmp_path, monkeypatch):
    import pytest
    m = dois_cursos(tmp_path, monkeypatch)
    for ruim in ('..', 'a/b', 'a\b', 'nao-existe', ''):
        with pytest.raises(ValueError):
            m.ver_curso(ruim)
        with pytest.raises(ValueError):
            m.baixar_curso(ruim)


def test_curso_json_quebrado_fica_fora_da_vitrine(tmp_path, monkeypatch):
    m = dois_cursos(tmp_path, monkeypatch)
    quebrado = tmp_path / 'Cursos' / 'Quebrado'
    quebrado.mkdir()
    (quebrado / 'curso.json').write_text('{nao e json', encoding='utf-8')
    (tmp_path / 'Cursos' / 'Sem json').mkdir()
    assert [c['pasta'] for c in m.cursos()] == ['Curso A', 'Curso B']


def test_curso_json_com_tipos_estranhos_nao_derruba_a_vitrine(tmp_path, monkeypatch):
    m = dois_cursos(tmp_path, monkeypatch)
    estranho = tmp_path / 'Cursos' / 'Estranho'
    estranho.mkdir()
    (estranho / 'curso.json').write_text(json.dumps({'courseName': 2024, 'modules': [
        {'name': ['lista'], 'lessons': [{'title': 'X', 'hash': 'h', 'url': 'u'}]}]}), encoding='utf-8')
    v = m.cursos()
    assert sorted(c['pasta'] for c in v) == ['Curso A', 'Curso B', 'Estranho']
    assert [c['nome'] for c in v if c['pasta'] == 'Estranho'] == ['2024']


def test_pasta_fora_da_raiz_recusada(tmp_path, monkeypatch):
    import pytest
    m = dois_cursos(tmp_path, monkeypatch)
    drive = os.path.splitdrive(str(tmp_path))[0] or 'C:'
    for ruim in (drive, drive + 'Cursos', '.'):
        with pytest.raises(ValueError):
            m.ver_curso(ruim)


def test_trocar_pasta_leva_todos_os_cursos(tmp_path, monkeypatch):
    m = dois_cursos(tmp_path, monkeypatch)
    nova = tmp_path / 'Nova'
    m.definir_pasta(str(nova))
    assert sorted(c['pasta'] for c in m.cursos()) == ['Curso A', 'Curso B']
    assert (nova / 'Curso A' / 'curso.json').is_file() and not (tmp_path / 'Cursos' / 'Curso A').exists()


def test_trabalhador_antigo_continua_com_a_pasta_e_o_login_do_curso_dele(tmp_path, monkeypatch):
    m = dois_cursos(tmp_path, monkeypatch)  # B ativo, A com 1 aula baixada
    solta, entrou, usados = threading.Event(), threading.Event(), []

    def descricao(session, produto, h):  # a rede demora: o pausar() desiste de esperar (2 s)
        entrou.set(); solta.wait(10)
        return ''
    monkeypatch.setattr(painel_motor, 'descricao_pela_api', descricao)
    monkeypatch.setattr(painel_motor, 'baixar_materiais_da_aula',
                        lambda pasta, lesson, session, base: (usados.append((base, session.headers.get('authorization'))), 0))
    m.rodar()
    assert entrou.wait(5)
    base_b, login_b = m.base, m.session.headers['authorization']
    m.data['token'] = token(time.time() + 7200)  # o curso A vai abrir com outro login
    troca = threading.Thread(target=m.baixar_curso, args=('Curso A',))
    troca.start()
    assert esperar(lambda: m.base != base_b, 8)
    solta.set(); troca.join(10)
    assert esperar(lambda: len(usados) >= 2)
    base_a, login_a = m.base, m.session.headers['authorization']
    assert (base_b, login_b) in usados and set(usados) <= {(base_b, login_b), (base_a, login_a)}
    m.pausar()


def token_da_conta(exp, conta):
    meio = base64.urlsafe_b64encode(json.dumps({'exp': exp, 'sub': conta}).encode()).decode().rstrip('=')
    return f'h.{meio}.s'


def curso_nome(nome, produto='1', **extra):
    c = dict(curso(), courseName=nome, **extra)
    for aula in c['modules'][0]['lessons']:
        aula['url'] = f'https://hotmart.com/club/x/products/{produto}/content/h'
    return c


def motor_com_freio(tmp_path, monkeypatch):
    """Motor em que os vídeos só terminam depois de solta.set()."""
    solta = threading.Event()

    def baixar(url, saida, modo, p):
        while not solta.wait(0.01):
            if m._parar.is_set():
                return False, 'pausado'
        grava(saida)
        return True, 'OK'
    m = novo_motor(tmp_path, monkeypatch, baixar)
    return m, solta


def test_fila_de_cursos_emenda_um_no_outro(tmp_path, monkeypatch):
    m, solta = motor_com_freio(tmp_path, monkeypatch)
    m.carregar_curso(curso_nome('A'))
    m.rodar()
    # curso novo chegando pela extensão não interrompe o que está baixando
    assert m.carregar_curso(curso_nome('B', '2')) == {'ok': True, 'na_fila': True}
    assert m.carregar_curso(curso_nome('C', '3'))['na_fila'] and m.enfileirar('B')
    assert m.enfileirar('A') is False  # o atual não entra na fila
    e = m.estado()
    assert e['pasta_curso'] == 'A' and e['rodando'] and e['fila'] == ['B', 'C']
    assert Motor(raiz=m.raiz, config_path=m.config_path, relogio_segundos=None).config['fila'] == ['B', 'C']  # sobrevive a reinício
    m.tirar_da_fila('B')
    m.enfileirar('B')
    os.remove(os.path.join(m.raiz, 'C', 'curso.json'))  # curso apagado não trava a fila
    solta.set()
    assert esperar(lambda: m.estado()['pasta_curso'] == 'B' and not m.estado()['rodando'] and not m.config['continuar'])
    assert m.estado()['contagem']['baixada'] == 3 and m.config['fila'] == []
    assert all(c['feitas'] == 3 for c in m.cursos())


def test_reabrir_o_painel_continua_so_se_nao_foi_pausado(tmp_path, monkeypatch):
    m, _ = motor_com_freio(tmp_path, monkeypatch)
    m.carregar_curso(curso_nome('A'))
    assert m.config['continuar'] is False
    m.rodar()
    ler = lambda: json.load(open(m.config_path, encoding='utf-8'))['continuar']
    assert ler() is True  # desligar o computador agora: ao abrir, continua
    m.parar()
    assert ler() is False


def test_sem_internet_espera_em_vez_de_marcar_falha(tmp_path, monkeypatch):
    rede = {'ok': False}
    m = novo_motor(tmp_path, monkeypatch, lambda u, saida, modo, p: (grava(saida), (True, 'OK'))[1] if rede['ok'] else (False, 'caiu'))
    monkeypatch.setattr(painel_motor, 'tem_internet', lambda: rede['ok'])
    monkeypatch.setattr(painel_motor._Rodada, '__init__', lambda self, *a, _i=painel_motor._Rodada.__init__: (
        _i(self, *a), setattr(self, 'parar', RapidoEvento()))[0])
    m.carregar_curso(curso())
    m.rodar()
    assert esperar(lambda: m.estado()['sem_internet'])
    assert m.estado()['contagem']['falhou'] == 0
    rede['ok'] = True
    assert esperar(lambda: m.estado()['contagem']['baixada'] == 3)
    assert not m.estado()['sem_internet']


class RapidoEvento(threading.Event().__class__):
    def wait(self, timeout=None):
        return super().wait(min(timeout or 0.01, 0.01))


def test_material_que_falha_nao_passa_por_baixado(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda u, saida, modo, p: (grava(saida), (True, 'OK'))[1])
    monkeypatch.setattr(painel_motor, 'baixar_materiais_da_aula', lambda *a, **k: (False, 1))
    c = curso()
    c['modules'][0]['lessons'][2].update(noVideo=True, m3u8Url='')
    m.carregar_curso(c)
    m.rodar()
    assert esperar(lambda: m.estado()['contagem']['falhou'] == 3)
    assert m.estado()['aulas'][0]['motivo'] == '1 material não baixou'
    m.carregar_ultimo()  # reabrir o painel não esquece
    assert m.estado()['contagem']['falta'] == 3
    monkeypatch.setattr(painel_motor, 'baixar_materiais_da_aula', lambda *a, **k: (True, 0))
    m.rodar()
    assert esperar(lambda: m.estado()['contagem']['baixada'] == 3)
    m.carregar_ultimo()
    assert m.estado()['contagem']['baixada'] == 3


def test_api_de_anexos_fora_do_ar_e_falha(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda u, saida, modo, p: (grava(saida), (True, 'OK'))[1])
    monkeypatch.setattr(painel_motor, 'anexos_pela_api', lambda *a: None)
    m.carregar_curso(curso())
    m.rodar()
    assert esperar(lambda: m.estado()['contagem']['falhou'] == 3)


def test_continuar_tenta_as_falhas_quando_so_sobraram_elas(tmp_path, monkeypatch):
    ok = {'v': False}
    m = novo_motor(tmp_path, monkeypatch, lambda u, saida, modo, p: (grava(saida), (True, 'OK'))[1] if ok['v'] else (False, 'erro'))
    m.carregar_curso(curso())
    m.rodar()
    assert esperar(lambda: m.estado()['contagem']['falhou'] == 3 and not m.rodando)
    ok['v'] = True
    m.rodar()
    assert esperar(lambda: m.estado()['contagem']['baixada'] == 3)


def test_dois_cursos_do_mesmo_clube_nao_se_misturam(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.carregar_curso(curso_nome('clube', '10'))
    m.carregar_curso(curso_nome('clube', '20'))
    m.carregar_curso(curso_nome('clube', '10'))
    assert sorted(c['pasta'] for c in m.cursos()) == ['clube', 'clube 20']
    shutil_rmtree(os.path.join(m.raiz, 'clube'))  # apagar o primeiro não muda a pasta do segundo
    m.carregar_curso(curso_nome('clube', '20'))
    assert m.estado()['pasta_curso'] == 'clube 20'


def shutil_rmtree(caminho):
    import shutil
    shutil.rmtree(caminho)


def test_login_novo_acompanha_a_troca_de_curso(tmp_path, monkeypatch):
    agora = time.time()
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    vencido, novo = token_da_conta(agora - 10, 'eu'), token_da_conta(agora + 3600, 'eu')
    m.carregar_curso(curso_nome('Outro dono', '3', token=token_da_conta(agora - 10, 'alguem')))
    m.carregar_curso(curso_nome('B', '2', token=vencido))
    m.carregar_curso(curso_nome('A', '1', token=vencido))
    assert m.atualizar_login(token_da_conta(agora + 9999, 'alguem')) is False  # login de outra conta não serve
    assert m.atualizar_login(novo) is True
    m.baixar_curso('B')
    assert m.data['token'] == novo and not m.token_vencido
    assert esperar(lambda: not m.rodando)
    m.baixar_curso('Outro dono')
    assert m.data['token'] != novo and m.token_vencido


def test_reenviar_curso_depois_do_login_vencer_retoma(tmp_path, monkeypatch):
    monkeypatch.setattr(painel_motor, 'notificar', lambda *a: None)
    m = novo_motor(tmp_path, monkeypatch, lambda u, saida, modo, p: (grava(saida), (True, 'OK'))[1])
    m.carregar_curso(curso(time.time() - 10))
    m.rodar()
    assert m.token_vencido and not m.rodando
    m.carregar_curso(curso())
    assert esperar(lambda: m.estado()['contagem']['baixada'] == 3)


def test_hotmart_recusou_o_login_para_sem_marcar_falhas(tmp_path, monkeypatch):
    avisos = []
    monkeypatch.setattr(painel_motor, 'notificar', lambda t, x: avisos.append(t))
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))

    def recusa(*a):
        raise painel_motor.LoginRecusado()
    monkeypatch.setattr(painel_motor, 'links_video_novos', recusa)
    monkeypatch.setattr(painel_motor, 'login_recusado', lambda *a: True)
    m.carregar_curso(curso())
    m.rodar()
    assert esperar(lambda: m.token_vencido and not m.rodando)
    assert m.estado()['contagem']['falhou'] == 0 and avisos == ['Login da Hotmart vencido']


def test_curso_json_quebrado_nao_impede_o_painel_de_abrir(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.carregar_curso(curso())
    for conteudo in ('{"modules": [', '[]', '{"modules": [1]}'):
        open(m.config['ultimo_curso'], 'w').write(conteudo)
        outro = Motor(raiz=m.raiz, config_path=m.config_path, relogio_segundos=None)
        assert outro.carregar_ultimo() is False and outro.estado()['curso'] is None


def test_gravar_json_espera_quem_esta_lendo(tmp_path):
    alvo = tmp_path / 'c.json'
    alvo.write_text('{"velho": 1}')
    leitor = open(alvo)
    threading.Timer(0.2, leitor.close).start()
    painel_motor._gravar_json(str(alvo), {'novo': 1})
    assert json.loads(alvo.read_text()) == {'novo': 1} and os.listdir(tmp_path) == ['c.json']


def test_erro_inesperado_falha_a_aula_e_segue(tmp_path, monkeypatch):
    def baixar(url, saida, modo, p):
        if 'A0' in saida:
            raise OSError('disco cheio')
        grava(saida)
        return True, 'OK'
    m = novo_motor(tmp_path, monkeypatch, baixar)
    m.carregar_curso(curso())
    m.rodar()
    assert esperar(lambda: m.estado()['contagem'] == {'baixada': 2, 'baixando': 0, 'falhou': 1, 'falta': 0})


def test_pausar_mata_o_ytdlp_de_verdade(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, None)
    monkeypatch.setattr(painel_motor, 'comando_ytdlp', lambda *a: [sys.executable, '-c', 'import time; print("oi", flush=True); time.sleep(60)'])
    m.carregar_curso(curso())
    m.rodar()
    assert esperar(lambda: len(m._processos) == 1)
    p = next(iter(m._processos))
    m.parar()
    assert esperar(lambda: p.poll() is not None) and m.estado()['contagem']['falta'] == 3


def test_pausar_mata_mesmo_se_o_taskkill_falhar(monkeypatch):
    import subprocess
    p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], start_new_session=os.name != 'nt')
    if os.name == 'nt':
        monkeypatch.setattr(painel_motor.subprocess, 'run', lambda *a, **k: None)
    painel_motor._matar(p)
    assert p.wait(5) is not None
    painel_motor._matar(p)  # já morto: não pode dar erro


def test_login_novo_com_video_ainda_terminando_retoma(tmp_path, monkeypatch):
    monkeypatch.setattr(painel_motor, 'notificar', lambda *a: None)
    m, solta = motor_com_freio(tmp_path, monkeypatch)
    m.config['modos']['turbo_aulas'] = 2
    m.definir_turbo(True)
    recusar = threading.Event(); recusar.set()

    def links(s, p, h):
        if h == 'h0' and recusar.is_set():
            time.sleep(0.2)
            raise painel_motor.LoginRecusado()
        return [f'https://novo/{h}.m3u8']
    monkeypatch.setattr(painel_motor, 'links_video_novos', links)
    monkeypatch.setattr(painel_motor, 'login_recusado', lambda *a: recusar.is_set())
    freio = m.baixar_video

    def teimoso(*a):  # como o yt-dlp: só para quando o processo morre, não quando a rodada recebe o sinal
        solta.wait(1)
        return freio(*a)
    m.baixar_video = teimoso
    m.carregar_curso(curso())
    m.rodar()
    assert esperar(lambda: m.token_vencido) and m.rodando
    recusar.clear()
    assert m.atualizar_login(token(time.time() + 9999)) is True
    solta.set()
    assert esperar(lambda: m.estado()['contagem']['baixada'] == 3)


def test_recusa_atrasada_nao_atinge_quem_pausou(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    pediu, responde = threading.Event(), threading.Event()

    def recusado(*a):
        pediu.set(); responde.wait(10)
        return True

    def links(*a):
        raise painel_motor.LoginRecusado()
    monkeypatch.setattr(painel_motor, 'links_video_novos', links)
    monkeypatch.setattr(painel_motor, 'login_recusado', recusado)
    m.carregar_curso(curso())
    m.rodar()
    velhos = m._trabalhadores
    assert pediu.wait(5)
    m.parar()
    responde.set()
    [t.join(5) for t in velhos]
    assert not m.token_vencido and not m._retomar_apos_login


def test_reabrir_na_emenda_entre_dois_cursos_anda_a_fila(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda u, saida, modo, p: (grava(saida), (True, 'OK'))[1])
    m.carregar_curso(curso_nome('B', '2'))
    m.carregar_curso(curso_nome('A'))
    m.rodar()
    assert esperar(lambda: m.estado()['contagem']['baixada'] == 3 and not m.config['continuar'])
    m.config.update(fila=['B'], continuar=True)  # o computador desligou depois de A e antes de B
    m.rodar()
    assert esperar(lambda: m.estado()['pasta_curso'] == 'B' and m.estado()['contagem']['baixada'] == 3)


def test_login_recusado_em_aula_de_material_para_sem_falhas(tmp_path, monkeypatch):
    monkeypatch.setattr(painel_motor, 'notificar', lambda *a: None)
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    monkeypatch.setattr(painel_motor, 'anexos_pela_api', lambda *a: None)
    monkeypatch.setattr(painel_motor, 'login_recusado', lambda *a: True)
    c = curso()
    for aula in c['modules'][0]['lessons']:
        aula.update(noVideo=True, m3u8Url='')
    m.carregar_curso(c)
    m.rodar()
    assert esperar(lambda: m.token_vencido and not m.rodando)
    assert m.estado()['contagem'] == {'baixada': 0, 'baixando': 0, 'falhou': 0, 'falta': 3}


def test_esperando_login_sobrevive_a_reinicio(tmp_path, monkeypatch):
    monkeypatch.setattr(painel_motor, 'notificar', lambda *a: None)
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.carregar_curso(curso(time.time() - 10))
    m.rodar()
    assert json.load(open(m.config_path, encoding='utf-8'))['continuar'] is True


def test_pasta_antiga_com_lixo_no_nome_e_data_no_titulo(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    velha = os.path.join(m.raiz, 'Curso T', '01_Mod', '01_AULA 01 - 1410 (TERÇA) Disponível até 04022027 às')
    os.makedirs(velha); grava(os.path.join(velha, 'AULA 01 - 1410 (TERÇA) Disponível até 04022027 às.mp4'))
    c = curso()
    c['modules'][0]['lessons'][0]['title'] = 'AULA 01 - 14/10 (TERÇA)'
    m.carregar_curso(c)
    assert m.estado()['contagem']['baixada'] == 1


def test_pasta_em_outra_unidade_nao_e_recusada(tmp_path, monkeypatch):
    import pytest
    if os.name != 'nt':
        pytest.skip('só no Windows há unidades')
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.carregar_curso(curso())

    def makedirs(*a, **k):
        raise OSError('chegou a criar a pasta')
    monkeypatch.setattr(painel_motor.os, 'makedirs', makedirs)
    with pytest.raises(OSError, match='chegou'):
        m.definir_pasta('Q:\\Cursos')


def test_reenviar_curso_que_estava_na_fila_tira_da_fila(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.carregar_curso(curso_nome('A'))
    m.config['fila'] = ['B']
    m.carregar_curso(curso_nome('B', '2'))
    assert m.estado()['pasta_curso'] == 'B' and m.estado()['fila'] == []


# ---------- aulas escolhidas ----------
def curso_de(nome, n=4, produto='1', **extra):
    c = curso_nome(nome, produto, **extra)
    c['modules'][0]['lessons'] = [dict(c['modules'][0]['lessons'][0], title=f'A{i}', hash=f'h{i}') for i in range(n)]
    return c


def motor_que_anota(tmp_path, monkeypatch, *falham):
    """Motor com freio que anota a ordem do que baixou. Títulos em falham dão erro."""
    m, solta = motor_com_freio(tmp_path, monkeypatch)
    freio, ordem, falham = m.baixar_video, [], set(falham)

    def baixar(url, saida, *a):
        ok, motivo = freio(url, saida, *a)
        titulo = os.path.basename(saida)[:-4]
        if ok and titulo in falham:
            os.remove(saida)
            return False, 'erro'
        if ok:
            ordem.append(titulo)
        return ok, motivo
    m.baixar_video = baixar
    m.falham = falham
    return m, solta, ordem


def parado(m):
    def terminou():
        with m._controle:  # quem encerra a rodada segura a trava até acabar de gravar
            return not m.rodando and not m.config['continuar']
    return esperar(terminou)


def status(m):
    return [a['status'] for a in m.estado()['aulas']]


def gravado(m):
    with open(m.config_path, encoding='utf-8') as f:
        return json.load(f)


def test_escolhidas_baixam_na_ordem_e_o_curso_para(tmp_path, monkeypatch):
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch)
    m.carregar_curso(curso_de('A'))
    assert m.baixar_aulas('A', [2, 0, 2]) == {'ok': True, 'na_fila': False}
    assert gravado(m)['escolhidas'] == {'A': ['h2', 'h0']}
    solta.set()
    assert parado(m)
    assert ordem == ['A2', 'A0'] and status(m) == ['baixada', 'falta', 'baixada', 'falta']
    assert gravado(m)['escolhidas'] == {}


def test_escolha_invalida_e_recusada(tmp_path, monkeypatch):
    import pytest
    m, _, _ = motor_que_anota(tmp_path, monkeypatch)
    m.carregar_curso(curso_de('A'))
    for ruim in (None, [], 0, 'abc', [True], ['0'], [-1], [4], [0, 1.0], {0: 1}):
        with pytest.raises(ValueError, match='[Aa]ula'):
            m.baixar_aulas('A', ruim)
    with pytest.raises(ValueError):
        m.baixar_aulas('nao-existe', [0])
    for ruim in (None, True, 4, '0'):
        with pytest.raises(ValueError, match='[Aa]ula'):
            m.tirar_aula('A', ruim)
    assert not m.rodando and m.config['escolhidas'] == {}


def test_escolher_aula_ja_baixada_nao_inicia_nada(tmp_path, monkeypatch):
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch)
    m.carregar_curso(curso_de('A'))
    solta.set()
    m.baixar_aulas('A', [0])
    assert parado(m)
    assert m.baixar_aulas('A', [0]) == {'ok': True, 'na_fila': False}
    assert not m.rodando and m.config['escolhidas'] == {}
    m.baixar_aulas('A', [0, 1])
    assert parado(m) and ordem == ['A0', 'A1']


def test_escolher_durante_a_escolha_acrescenta_sem_interromper(tmp_path, monkeypatch):
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch)
    m.carregar_curso(curso_de('A'))
    m.baixar_aulas('A', [3])
    assert esperar(lambda: status(m)[3] == 'baixando')
    rodada = m._rodada
    m.baixar_aulas('A', [1])
    m.baixar_aulas('A', [0, 1, 3])
    assert m._rodada is rodada and not rodada.parar.is_set() and status(m)[3] == 'baixando'
    assert gravado(m)['escolhidas'] == {'A': ['h3', 'h1', 'h0']}
    solta.set()
    assert parado(m) and ordem == ['A3', 'A1', 'A0'] and status(m)[2] == 'falta'


def test_escolher_no_turbo_completa_os_trabalhadores(tmp_path, monkeypatch):
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch)
    m.definir_turbo(True)
    m.carregar_curso(curso_de('A', 6))
    m.baixar_aulas('A', [0])
    assert esperar(lambda: m._rodada.ativos == 1 and status(m)[0] == 'baixando')
    m.baixar_aulas('A', [1, 2, 3])
    assert esperar(lambda: m.estado()['contagem']['baixando'] == 3)
    assert m._rodada.ativos == 3
    solta.set()
    assert parado(m) and sorted(ordem) == ['A0', 'A1', 'A2', 'A3']


def test_escolher_com_o_curso_todo_baixando_passa_na_frente(tmp_path, monkeypatch):
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch)
    m.carregar_curso(curso_de('A', 5))
    m.rodar()
    assert esperar(lambda: status(m)[0] == 'baixando')
    m.baixar_aulas('A', [4, 0, 3])
    assert m.config['escolhidas'] == {} and m.estado()['escolhidas'] == 0
    m.tirar_aula('A', 2)  # não há escolha: a aula continua no curso todo
    solta.set()
    assert parado(m) and ordem == ['A0', 'A4', 'A3', 'A1', 'A2']


def test_escolher_de_outro_curso_entra_na_fila_so_com_a_escolha(tmp_path, monkeypatch):
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch)
    m.carregar_curso(curso_de('B', produto='2'))
    m.carregar_curso(curso_de('A', 1))
    m.rodar()
    assert m.baixar_aulas('B', [3, 1]) == {'ok': True, 'na_fila': True}
    assert m.baixar_aulas('B', [2])['na_fila'] and m.config['fila'] == ['B']
    assert m.estado()['pasta_curso'] == 'A' and m.rodando
    solta.set()
    assert esperar(lambda: m.estado()['pasta_curso'] == 'B') and parado(m)
    assert ordem == ['A0', 'A3', 'A1', 'A2'] and status(m)[0] == 'falta'
    assert m.config['escolhidas'] == {} and m.config['fila'] == []


def test_escolher_de_curso_inteiro_na_fila_nao_o_reduz(tmp_path, monkeypatch):
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch)
    m.carregar_curso(curso_de('B', produto='2'))
    m.carregar_curso(curso_de('A', 1))
    m.rodar()
    m.enfileirar('B')
    assert m.baixar_aulas('B', [3]) == {'ok': True, 'na_fila': True}
    assert m.config['escolhidas'] == {}
    solta.set()
    assert esperar(lambda: m.estado()['pasta_curso'] == 'B') and parado(m)
    assert m.estado()['contagem']['baixada'] == 4


def test_escolher_de_outro_curso_com_o_ativo_parado_troca(tmp_path, monkeypatch):
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch)
    m.carregar_curso(curso_de('B', produto='2'))
    m.carregar_curso(curso_de('A'))
    solta.set()
    assert m.baixar_aulas('B', [1]) == {'ok': True, 'na_fila': False}
    assert parado(m) and m.estado()['pasta_curso'] == 'B' and ordem == ['A1']


def test_escolher_de_outro_curso_esperando_login_entra_na_fila(tmp_path, monkeypatch):
    monkeypatch.setattr(painel_motor, 'notificar', lambda *a: None)
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch)
    m.carregar_curso(curso_de('B', produto='2'))
    m.carregar_curso(curso_de('A', 1, token=token(time.time() - 10)))
    m.rodar()
    assert m.token_vencido
    assert m.baixar_aulas('B', [2]) == {'ok': True, 'na_fila': True}
    assert m.estado()['pasta_curso'] == 'A'
    solta.set()
    m.atualizar_login(token(time.time() + 3600))
    assert esperar(lambda: m.estado()['pasta_curso'] == 'B') and parado(m)
    assert ordem == ['A0', 'A2']


def test_pausar_e_continuar_volta_so_para_a_escolha(tmp_path, monkeypatch):
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch)
    m.carregar_curso(curso_de('A'))
    m.baixar_aulas('A', [2])
    m.parar()
    assert gravado(m)['escolhidas'] == {'A': ['h2']}
    m.baixar_aulas('A', [1])  # soma à pendente
    m.parar()
    solta.set()
    m.rodar()
    assert parado(m) and ordem == ['A2', 'A1']


def test_escolha_sobrevive_a_reabrir_o_painel(tmp_path, monkeypatch):
    m, _, _ = motor_que_anota(tmp_path, monkeypatch)
    c = curso_de('A')
    del c['modules'][0]['lessons'][1]['hash']  # sem hash, a aula é reconhecida pela pasta
    m.carregar_curso(c)
    m.baixar_aulas('A', [3, 1])
    m.pausar()  # o computador desligou: continuar segue True
    novo, solta, ordem = motor_que_anota(tmp_path, monkeypatch)
    assert novo.carregar_ultimo() and novo.config['continuar']
    assert [a['escolhida'] for a in novo.estado()['aulas']] == [False, True, False, True]
    solta.set()
    novo.rodar()
    assert parado(novo) and ordem == ['A3', 'A1']


def test_trocar_o_turbo_no_meio_mantem_a_escolha(tmp_path, monkeypatch):
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch)
    m.carregar_curso(curso_de('A'))
    m.baixar_aulas('A', [3, 1])
    m.definir_turbo(True)
    m.definir_modos(2, 1024)
    assert m.rodando and m.estado()['escolhidas'] == 2
    m.definir_turbo(False)
    solta.set()
    assert parado(m) and ordem == ['A3', 'A1']


def test_login_renovado_retoma_so_a_escolha(tmp_path, monkeypatch):
    monkeypatch.setattr(painel_motor, 'notificar', lambda *a: None)
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch)
    m.carregar_curso(curso_de('A', token=token(time.time() - 10)))
    m.baixar_aulas('A', [2])
    assert m.token_vencido and not m.rodando
    solta.set()
    m.atualizar_login(token(time.time() + 3600))
    assert parado(m) and ordem == ['A2']


def test_reenviar_o_curso_mantem_a_escolha(tmp_path, monkeypatch):
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch)
    m.carregar_curso(curso_de('A'))
    m.baixar_aulas('A', [2])
    m.carregar_curso(curso_de('A'))
    solta.set()
    assert parado(m) and ordem == ['A2']


def test_trocar_de_curso_e_voltar_mantem_a_escolha(tmp_path, monkeypatch):
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch)
    m.carregar_curso(curso_de('B', 1, produto='2'))
    m.carregar_curso(curso_de('A'))
    m.baixar_aulas('A', [2])
    solta.set()
    m.baixar_curso('B')
    assert parado(m)
    ordem.clear()
    m.baixar_curso('A')
    assert parado(m) and ordem in (['A2'], [])  # [] se a aula terminou bem na troca
    assert status(m) == ['falta', 'falta', 'baixada', 'falta'] and m.config['escolhidas'] == {}


def test_escolha_esgotada_nao_vira_curso_todo_e_a_fila_segue(tmp_path, monkeypatch):
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch)
    solta.set()
    m.carregar_curso(curso_de('B', 1, produto='2'))
    m.carregar_curso(curso_de('A'))
    m.baixar_aulas('A', [0])
    assert parado(m)
    # trocaram o Turbo (ou o computador desligou) no instante em que a última escolhida terminou
    m.config.update(escolhidas={'A': ['h0', 'sumiu-do-curso']}, continuar=True, fila=['B'])
    m.rodar()
    assert esperar(lambda: m.estado()['pasta_curso'] == 'B') and parado(m)
    assert m.config['escolhidas'] == {} and m.ver_curso('A')['contagem'] == {'baixada': 1, 'falta': 3}


def test_pausar_na_ultima_escolhida_encerra_a_escolha(tmp_path, monkeypatch):
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch)
    solta.set()
    m.carregar_curso(curso_de('A'))
    m.baixar_aulas('A', [0])
    assert parado(m)
    m.config.update(escolhidas={'A': ['h0']}, continuar=True)  # pausaram antes de o trabalhador sair
    m.parar()
    assert gravado(m)['escolhidas'] == {}
    m.rodar()  # agora é a pessoa pedindo o curso todo
    assert parado(m) and m.estado()['contagem']['baixada'] == 4


def test_escolhida_que_falha_sai_da_escolha(tmp_path, monkeypatch):
    avisos = []
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch, 'A1')
    monkeypatch.setattr(painel_motor, 'notificar', lambda titulo, texto: avisos.append(texto))
    m.carregar_curso(curso_de('A'))
    m.baixar_aulas('A', [1, 2])
    solta.set()
    assert parado(m)
    assert status(m) == ['falta', 'falhou', 'baixada', 'falta'] and gravado(m)['escolhidas'] == {}
    assert avisos == ['1 de 2 aulas escolhidas baixadas, 1 falharam.']


def test_aula_escolhida_quando_o_ultimo_trabalhador_sai_nao_e_esquecida(tmp_path, monkeypatch):
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch)
    m.carregar_curso(curso_de('A'))
    m.baixar_aulas('A', [0])
    assert esperar(lambda: status(m)[0] == 'baixando')

    class FilaQueEnche(painel_motor.collections.deque):
        def __bool__(self):  # o trabalhador viu a fila vazia; a aula chega antes de ele sair
            clique = threading.Thread(target=m.baixar_aulas, args=('A', [2]))
            clique.start(); clique.join(5)
            return False
    m._rodada.fila = FilaQueEnche()
    solta.set()
    assert parado(m) and ordem == ['A0', 'A2'] and m.config['escolhidas'] == {}


def test_tirar_aula_que_espera(tmp_path, monkeypatch):
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch)
    m.carregar_curso(curso_de('A'))
    m.baixar_aulas('A', [0, 1, 2])
    assert esperar(lambda: status(m)[0] == 'baixando')
    m.tirar_aula('A', 1)
    m.tirar_aula('A', 0)  # já está baixando: fica
    m.tirar_aula('A', 3)  # nunca foi escolhida
    assert gravado(m)['escolhidas'] == {'A': ['h0', 'h2']}
    solta.set()
    assert parado(m) and ordem == ['A0', 'A2']


def test_tirar_a_ultima_aula_de_curso_na_fila_tira_o_curso(tmp_path, monkeypatch):
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch)
    m.carregar_curso(curso_de('B', produto='2'))
    m.carregar_curso(curso_de('A', 1))
    m.rodar()
    m.baixar_aulas('B', [1, 2])
    m.tirar_aula('B', 1)
    assert m.config['fila'] == ['B'] and m.config['escolhidas'] == {'B': ['h2']}
    m.tirar_aula('B', 2)
    assert gravado(m)['fila'] == [] and gravado(m)['escolhidas'] == {}
    solta.set()
    assert parado(m) and ordem == ['A0'] and m.estado()['pasta_curso'] == 'A'


def test_tirar_a_ultima_com_o_curso_parado_apaga_a_escolha(tmp_path, monkeypatch):
    m, _, _ = motor_que_anota(tmp_path, monkeypatch)
    m.carregar_curso(curso_de('A'))
    m.baixar_aulas('A', [1])
    m.parar()
    m.tirar_aula('A', 1)
    assert gravado(m)['escolhidas'] == {}


def test_tirar_a_ultima_esperando_login_nao_vira_curso_todo(tmp_path, monkeypatch):
    monkeypatch.setattr(painel_motor, 'notificar', lambda *a: None)
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch)
    solta.set()
    m.carregar_curso(curso_de('B', 1, produto='2'))
    m.carregar_curso(curso_de('A', token=token(time.time() - 10)))
    m.baixar_aulas('A', [1])
    m.enfileirar('B')
    m.tirar_aula('A', 1)
    m.rodar()  # Continuar com o login ainda vencido não muda nada
    m.atualizar_login(token(time.time() + 3600))
    assert esperar(lambda: m.estado()['pasta_curso'] == 'B') and parado(m)
    assert m.config['escolhidas'] == {} and m.ver_curso('A')['contagem']['baixada'] == 0


def test_reenviar_curso_sem_mais_escolhidas_nao_baixa_tudo(tmp_path, monkeypatch):
    monkeypatch.setattr(painel_motor, 'notificar', lambda *a: None)
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch)
    solta.set()
    m.carregar_curso(curso_de('A', token=token(time.time() - 10)))
    m.baixar_aulas('A', [1])
    m.tirar_aula('A', 1)
    m.carregar_curso(curso_de('A'))  # a extensão mandou o curso de novo, já com login novo
    assert parado(m) and m.config['escolhidas'] == {}
    m.atualizar_login(token(time.time() + 9999))
    assert not m.rodando and ordem == []


def test_rodar_tudo_apaga_a_escolha(tmp_path, monkeypatch):
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch)
    m.carregar_curso(curso_de('A'))
    m.baixar_aulas('A', [2])
    m.rodar_tudo('A')
    assert m.rodando and gravado(m)['escolhidas'] == {}
    rodada = m._rodada
    m.rodar_tudo('A')  # já está baixando tudo: não interrompe
    assert m._rodada is rodada and not rodada.parar.is_set()
    solta.set()
    assert parado(m) and m.estado()['contagem']['baixada'] == 4


def test_rodar_tudo_de_curso_na_fila_com_escolha(tmp_path, monkeypatch):
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch)
    m.carregar_curso(curso_de('B', produto='2'))
    m.carregar_curso(curso_de('A', 1))
    m.rodar()
    m.baixar_aulas('B', [2])
    solta.set()
    m.rodar_tudo('B')
    assert parado(m) and m.estado()['pasta_curso'] == 'B' and m.estado()['contagem']['baixada'] == 4
    assert m.config['fila'] == [] and m.config['escolhidas'] == {}


def test_tentar_falhas_parado_refaz_so_as_falhas(tmp_path, monkeypatch):
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch, 'A1')
    m.carregar_curso(curso_de('A'))
    solta.set()
    m.baixar_aulas('A', [1])
    assert parado(m) and status(m)[1] == 'falhou'
    m.falham.clear()
    m.tentar_falhas()
    assert parado(m) and ordem == ['A1'] and m.estado()['contagem']['falta'] == 3
    m.tentar_falhas()  # sem falhas, não faz nada
    assert not m.rodando


def test_tentar_falhas_com_o_curso_baixando_volta_para_a_rodada(tmp_path, monkeypatch):
    m, solta, ordem = motor_que_anota(tmp_path, monkeypatch, 'A0')
    freio, segura = m.baixar_video, threading.Event()

    def baixar(url, saida, *a):
        if 'A1' in saida:
            segura.wait(5)
        return freio(url, saida, *a)
    m.baixar_video = baixar
    solta.set()
    m.carregar_curso(curso_de('A'))
    m.rodar()
    assert esperar(lambda: status(m)[:2] == ['falhou', 'baixando'])
    m.falham.clear()
    m.tentar_falhas()
    assert status(m)[0] == 'falta' and m.config['escolhidas'] == {}
    segura.set()
    assert parado(m) and ordem == ['A1', 'A0', 'A2', 'A3']


def test_estado_e_ver_curso_mostram_a_escolha(tmp_path, monkeypatch):
    m, solta, _ = motor_que_anota(tmp_path, monkeypatch)
    m.carregar_curso(curso_de('B', produto='2'))
    m.carregar_curso(curso_de('A'))
    m.baixar_aulas('A', [2, 0])
    m.baixar_aulas('B', [1])
    e, v = m.estado(), m.ver_curso('B')
    assert e['escolhidas'] == 2 and [a['escolhida'] for a in e['aulas']] == [True, False, True, False]
    assert v['escolhidas'] == 1 and [a['escolhida'] for a in v['aulas']] == [False, True, False, False]
    assert m.ver_curso('A')['escolhidas'] == 2
    m._rodada.feitas, m._rodada.inicio = 2, time.time() - 20  # 10 s por aula: o prazo conta só a escolha
    assert m.estado()['eta_segundos'] == 20


def test_vitrine_conta_as_escolhidas_de_curso_que_nao_e_o_ativo(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.carregar_curso(curso_nome('B', '2'))
    m.carregar_curso(curso_nome('A'))
    m.config['escolhidas']['B'] = [m._aulas_de(m._curso_json('B'))[1][1]['id']]
    assert {c['pasta']: c['escolhidas'] for c in m.cursos()} == {'A': 0, 'B': 1}


def curso_esperando_login(tmp_path, monkeypatch):
    baixou = []
    m = novo_motor(tmp_path, monkeypatch, lambda u, saida, modo, p: (baixou.append(os.path.basename(saida)), grava(saida), (True, 'OK'))[2])
    m.carregar_curso(curso(time.time() - 10))
    m.rodar()
    assert m.token_vencido and not m.rodando
    return m, baixou


def test_escolher_com_o_curso_todo_esperando_login_nao_encolhe_o_curso(tmp_path, monkeypatch):
    m, baixou = curso_esperando_login(tmp_path, monkeypatch)
    pasta = m.estado()['pasta_curso']
    assert m.baixar_aulas(pasta, [2])['na_frente'] is True
    m.tirar_aula(pasta, 2)
    assert m.atualizar_login(token(time.time() + 9999))
    assert esperar(lambda: m.estado()['contagem']['baixada'] == 3)
    assert baixou[0] == f"{m.aulas[2]['titulo']}.mp4"


def test_escolher_depois_de_pausar_com_login_vencido_retoma_no_login_novo(tmp_path, monkeypatch):
    m, baixou = curso_esperando_login(tmp_path, monkeypatch)
    m.parar()
    m.baixar_aulas(m.estado()['pasta_curso'], [1])
    assert m.atualizar_login(token(time.time() + 9999))
    assert esperar(lambda: m.estado()['contagem']['baixada'] == 1 and not m.rodando)
    assert baixou == [f"{m.aulas[1]['titulo']}.mp4"]


def test_escolher_em_curso_inteiro_na_fila_com_o_ativo_parado_baixa_inteiro(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda u, saida, modo, p: (grava(saida), (True, 'OK'))[1])
    m.carregar_curso(curso_nome('B', '2'))
    m.carregar_curso(curso_nome('A'))
    m.config['fila'] = ['B']
    m.baixar_aulas('B', [2])
    assert esperar(lambda: m.estado()['pasta_curso'] == 'B' and m.estado()['contagem']['baixada'] == 3)


def test_passou_na_frente_sobrevive_a_troca_de_velocidade(tmp_path, monkeypatch):
    m, solta = motor_com_freio(tmp_path, monkeypatch)
    m.carregar_curso(curso())
    m.rodar()
    assert esperar(lambda: m.estado()['contagem'].get('baixando') == 1)
    m.baixar_aulas(m.estado()['pasta_curso'], [2])
    m.definir_modos(1, 2048)
    assert esperar(lambda: m.aulas[2]['status'] == 'baixando')
    solta.set()
    assert esperar(lambda: m.estado()['contagem']['baixada'] == 3)


def test_curso_reenviado_sem_as_escolhidas_esquece_a_escolha(tmp_path, monkeypatch):
    m, solta = motor_com_freio(tmp_path, monkeypatch)
    m.carregar_curso(curso_nome('B', '2'))
    m.carregar_curso(curso_nome('A'))
    m.config['escolhidas'] = {'A': ['sumiu'], 'B': ['sumiu']}
    m.carregar_curso(curso_nome('A'))
    assert 'A' not in m.config['escolhidas']
    m.rodar()
    m.carregar_curso(curso_nome('B', '2'))
    assert m.config['escolhidas'] == {} and m.config['fila'] == ['B']
    solta.set()
    assert esperar(lambda: m.estado()['pasta_curso'] == 'B' and m.estado()['contagem']['baixada'] == 3)
