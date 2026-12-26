# # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # #
#                                      Hotmart Course Downloader (Ultra 2026)                                           #
#                                                                                                                     #
#  - Baixa o curso inteiro automaticamente em lote via curso.json                                                     #
#  - Baixa vídeos em alta qualidade com barra de % em tempo real                                                      #
#  - Salva a descrição de cada aula em formato .txt limpo e formatado                                                 #
#  - Baixa anexos, PDFs e materiais embutidos do Google Drive                                                         #
#  - Relatório final detalhado confirmando sucessos e listando falhas                                                 #
# # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # #

import os
import sys
import threading
import time
import datetime
import html
import json
import re
import subprocess
import tempfile
import urllib.parse
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup


def sanitize_filename(name):
    """Nome aceito pelo Windows, sem mexer no que o autor escreveu ('100 ideias', 'Curso Completo', '101.pdf')."""
    nome = re.sub(r'[\r\n\t\u00A0]+', ' ', str(name or ''))
    nome = re.sub(r'[/\\|]|(?<=\d):(?=\d)', '-', nome)  # 14/10 -> 14-10
    nome = re.sub(r'[<>:"?*\x00-\x1F]', '', nome)
    # O Windows corta ponto no fim da pasta e o caminho para de existir
    return re.sub(r'\s+', ' ', nome).strip().rstrip('. ') or 'aula'


def nome_ate_2_0(name):
    """Regra de nomes até a versão 2.0 (apagava números e palavras). Só serve para achar as pastas já baixadas."""
    if not name:
        return "aula"
    # 1. Normaliza quebras de linha e espaços
    cleaned = re.sub(r'[\r\n\t\u00A0]+', ' ', str(name))
    # 2. Remove timestamps com dois pontos (ex: 17:51 Aula -> Aula)
    cleaned = re.sub(r'\(?\b\d{1,2}:\d{2}(?::\d{2})?\b\)?', '', cleaned, flags=re.IGNORECASE)
    # 3. Remove durações de 3 a 4 dígitos coladas no início (ex: 1751Ferramentas -> Ferramentas)
    cleaned = re.sub(r'^\s*\d{3,4}\s*', '', cleaned)
    # 4. Remove sufixos de duração (ex: 15 min, 15m)
    cleaned = re.sub(r'\b\d{1,3}\s*(?:min|mins|minutos|seg|s|h|horas)\b', '', cleaned, flags=re.IGNORECASE)
    # 5. Remove status do player mesmo colado no texto
    cleaned = re.sub(r'(?:tocando\s*agora|reproduzindo\s*agora|playing\s*now|assistindo\s*agora|aula\s*atual|em\s*reprodu[çc][aã]o)\s*', '', cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r'(?:conclu[ií]do|assistido|completo|visto|n[aã]o\s*iniciado)\s*', '', cleaned, flags=re.IGNORECASE)
    # 6. Remove símbolos
    cleaned = re.sub(r'^[▶►⏸✓✔•\s|–-]+', '', cleaned)
    cleaned = re.sub(r'[▶►⏸✓✔•\s|–-]+$', '', cleaned)
    # 7. Remove caracteres proibidos no sistema de arquivos
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1F]', '', cleaned)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    cleaned = re.sub(r'^[-–—:]+', '', cleaned).strip()
    cleaned = cleaned.rstrip('. ')  # o Windows corta ponto no fim da pasta e o caminho para de existir
    return cleaned if cleaned else "aula"


def loga(folder, status, msg):
    try:
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "log.txt"), "a", encoding="utf-8") as f:
            f.write(f"[{datetime.datetime.today().replace(microsecond=0)}] {status}: {msg}\n")
    except Exception:
        pass


def format_seconds(seconds):
    if not seconds or seconds < 0:
        return "00:00"
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def html_to_clean_text(html_content):
    """
    Converte código HTML da descrição em texto legível e bem formatado (.txt).
    """
    if not html_content:
        return ""
    if "<" not in html_content and ">" not in html_content:
        return html_content.strip()

    try:
        soup = BeautifulSoup(html_content, 'html.parser')

        # Formata links como: 'Texto (https://...)'
        for a in soup.find_all('a'):
            href = a.get('href', '').strip()
            text = a.get_text().strip()
            if href and text and href != text:
                a.replace_with(f"{text} ({href})")
            elif href:
                a.replace_with(href)

        # Formata quebras de linha em tags de bloco
        for br in soup.find_all('br'):
            br.replace_with('\n')
        for block in soup.find_all(['p', 'div', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'section', 'article']):
            block.insert_before('\n')
            block.insert_after('\n')
        for li in soup.find_all('li'):
            li.insert_before('\n• ')

        text = soup.get_text()
        # Limpa excesso de linhas em branco consecutivas
        text = re.sub(r'\n{3,}', '\n\n', text).strip()
        return text
    except Exception:
        # Fallback simples
        clean = re.sub(r'<br\s*/?>', '\n', html_content, flags=re.IGNORECASE)
        clean = re.sub(r'<[^>]+>', '', clean)
        return clean.strip()


def salvar_descricao(folder_aula, content):
    """
    Salva a descrição da aula em formato .txt e .html (se houver conteúdo).
    """
    if not content:
        return

    try:
        txt_path = os.path.join(folder_aula, 'descricao.txt')
        clean_text = html_to_clean_text(content)

        if clean_text and not os.path.exists(txt_path):
            with open(txt_path, 'w', encoding='utf-8') as f:
                f.write(clean_text)
            print(f"      [DESCRIÇÃO] ✓ Salva: descricao.txt")

        # Salva também o backup em .html caso possua formatação rica
        if "<" in content and ">" in content:
            html_path = os.path.join(folder_aula, 'descricao.html')
            if not os.path.exists(html_path):
                with open(html_path, 'w', encoding='utf-8') as f:
                    f.write(content)
    except Exception as e:
        pass


def get_m3u8_total_duration(m3u8_url):
    """
    Obtém a duração total do vídeo em segundos a partir da playlist m3u8.
    """
    headers = {
        'Referer': 'https://play.hotmart.com/',
        'Origin': 'https://play.hotmart.com',
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
    }
    try:
        r = requests.get(m3u8_url, headers=headers, timeout=6)
        text = r.text

        # Se for Master Playlist, busca a playlist de vídeo interna
        if '#EXT-X-STREAM-INF' in text:
            lines = [l.strip() for l in text.split('\n') if l.strip() and not l.startswith('#')]
            if lines:
                child = lines[-1]
                if not child.startswith('http'):
                    child = urljoin(m3u8_url, child)
                r2 = requests.get(child, headers=headers, timeout=6)
                text = r2.text

        # Soma todas as durações dos segmentos #EXTINF:
        extinfs = re.findall(r'#EXTINF:([\d.]+)', text)
        if extinfs:
            return sum(float(x) for x in extinfs)
    except Exception:
        pass
    return None


def download_video_ffmpeg(m3u8_url, output_path, base_folder="."):
    """
    Baixa o vídeo HLS (.m3u8) usando FFMPEG com barra de progresso e % em tempo real no terminal.
    Retorna uma tupla: (sucesso: bool, tamanho_mb: float, mensagem_erro: str)
    """
    if not m3u8_url:
        return False, 0.0, "Nenhum link .m3u8 fornecido para esta aula"

    if "textstream" in m3u8_url or "subtitle" in m3u8_url:
        err_msg = "Link capturado é de Legenda (textstream), não de vídeo. Recapture com a nova versão da extensão."
        print(f"      [AVISO] ⚠️ {err_msg}")
        loga(base_folder, "WARN", f"URL de legenda detectada: {output_path}")
        return False, 0.0, err_msg

    if os.path.isfile(output_path) and os.path.getsize(output_path) > 10240:
        tamanho_mb = os.path.getsize(output_path) / (1024 * 1024)
        print(f"      [OK] Vídeo já existente ({tamanho_mb:.1f} MB) - pulando")
        return True, tamanho_mb, "Já baixado anteriormente"

    print(f"      [DOWNLOAD] Conectando ao stream do vídeo...")
    loga(base_folder, "INFO", f"Iniciando download FFMPEG: {output_path}")

    # Obtém duração total para cálculo de porcentagem precisa
    total_duration = get_m3u8_total_duration(m3u8_url)

    # Grava em .parcial.mp4 e só renomeia no fim: download interrompido não pode passar por "já baixado"
    partial_path = output_path[:-4] + ".parcial.mp4" if output_path.endswith(".mp4") else output_path + ".parcial.mp4"

    headers_str = "Referer: https://play.hotmart.com/\r\nOrigin: https://play.hotmart.com\r\nUser-Agent: Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36\r\n"

    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel", "error",
        "-y",
        "-protocol_whitelist", "file,http,https,tcp,tls,crypto",
        "-headers", headers_str,
        "-i", m3u8_url,
        "-c", "copy",
        "-bsf:a", "aac_adtstoasc",
        "-progress", "pipe:1",
        partial_path
    ]

    erros = tempfile.TemporaryFile()
    try:
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=erros,  # num PIPE sem leitor o FFMPEG trava depois de 4 KB de erros
            encoding='utf-8', errors='replace'
        )

        cur_seconds = 0.0
        cur_size_mb = 0.0
        cur_speed = "1.0x"
        bar_length = 24

        while True:
            line = process.stdout.readline()
            if not line and process.poll() is not None:
                break
            
            line = line.strip()
            if not line:
                continue

            if line.startswith("out_time_us="):
                try:
                    us = int(line.split("=")[1])
                    cur_seconds = us / 1000000.0
                except Exception:
                    pass
            elif line.startswith("total_size="):
                try:
                    bytes_dl = int(line.split("=")[1])
                    cur_size_mb = bytes_dl / (1024 * 1024)
                except Exception:
                    pass
            elif line.startswith("speed="):
                cur_speed = line.split("=")[1].strip()

            # Renderiza barra de progresso
            if total_duration and total_duration > 0:
                pct = min(100, int((cur_seconds / total_duration) * 100))
                filled = int(bar_length * pct / 100)
                bar = "█" * filled + "░" * (bar_length - filled)
                time_str = f"{format_seconds(cur_seconds)} / {format_seconds(total_duration)}"
                sys.stdout.write(f"\r      ⏳ Progresso: [{bar}] {pct:3d}% | {cur_size_mb:.1f} MB | {time_str} ({cur_speed})")
                sys.stdout.flush()
            else:
                sys.stdout.write(f"\r      ⏳ Baixando: {cur_size_mb:.1f} MB baixados | Tempo: {format_seconds(cur_seconds)} ({cur_speed})")
                sys.stdout.flush()

        process.wait()
        sys.stdout.write("\r" + " " * 85 + "\r")  # Limpa linha de progresso
        sys.stdout.flush()

        if process.returncode == 0 and os.path.exists(partial_path) and os.path.getsize(partial_path) > 0:
            os.replace(partial_path, output_path)
            final_mb = os.path.getsize(output_path) / (1024 * 1024)
            dur_str = f" ({format_seconds(total_duration)})" if total_duration else ""
            print(f"      [SUCESSO] ✓ Vídeo salvo: {os.path.basename(output_path)} ({final_mb:.1f} MB{dur_str}) [100%]")
            loga(base_folder, "INFO", f"Vídeo concluído: {output_path}")
            return True, final_mb, "OK"
        else:
            erros.seek(0)
            err = erros.read().decode('utf-8', 'replace').strip()
            err_summary = "Erro 403 Forbidden (Token expirado ou link de legenda)" if "403" in err else (err[:100] if err else "Erro desconhecido no FFMPEG")
            print(f"      [ERRO] FFMPEG falhou: {err_summary}")
            loga(base_folder, "ERROR", f"FFMPEG erro ({output_path}): {err}")
            return False, 0.0, err_summary

    except Exception as e:
        sys.stdout.write("\r" + " " * 85 + "\r")
        print(f"      [ERRO] Exceção no download do vídeo: {e}")
        loga(base_folder, "ERROR", f"Exceção FFMPEG: {e}")
        return False, 0.0, str(e)
    finally:
        erros.close()


GATEWAY_HOTMART = 'https://api-club-course-consumption-gateway-ga.cb.hotmart.com'


def links_video_novos(session, product_id, lesson_hash):
    """
    Pede à Hotmart links .m3u8 recém-assinados para a aula.
    Devolve [] se a aula não tem vídeo e None se o pedido falhou (internet ou login).
    Levanta LoginRecusado se a Hotmart não aceita mais o login.
    Os links capturados pela extensão vencem ~8 min depois (hdnts st/exp); uma vez iniciado,
    o FFMPEG segue com o token de 24h que vem dentro do próprio playlist.
    """
    try:
        r = None
        for _ in range(3):
            try:
                # Conexão nova a cada pedido: a do Session cai depois de minutos parada no download
                r = requests.get(f'{GATEWAY_HOTMART}/v2/web/lessons/{lesson_hash}', headers={**session.headers, 'x-product-id': product_id}, timeout=20)
                if r.status_code == 200:
                    break
                if r.status_code == 401:
                    raise LoginRecusado()
            except requests.RequestException as e:
                print(f"      [AVISO] Falha ao pedir link novo ({type(e).__name__}), tentando de novo...")
            time.sleep(3)
        if r is None or r.status_code != 200:
            print(f"      [AVISO] Hotmart não devolveu link novo (HTTP {r.status_code if r is not None else 'sem resposta'})")
            return None
        urls = []
        videos = 0
        for media in r.json().get('medias') or []:
            if media.get('type') != 'VIDEO' or not media.get('url'):
                continue
            videos += 1
            page = requests.get(media['url'], headers={'User-Agent': session.headers.get('user-agent', ''), 'Referer': 'https://hotmart.com/'}, timeout=20).text
            m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, re.S)
            assets = json.loads(m.group(1))['props']['pageProps']['applicationData'].get('mediaAssets') or [] if m else []
            if assets:
                urls.append(max(assets, key=lambda a: a.get('height') or 0)['url'])
        if len(urls) < videos:  # página do player mudou ou barrou: é falha, não "aula sem vídeo"
            print("      [AVISO] Hotmart não devolveu o link de todos os vídeos da aula")
            return None
        return urls
    except LoginRecusado:
        raise
    except Exception as e:
        print(f"      [AVISO] Erro ao montar link novo: {type(e).__name__}")
        return None


def curso_pela_api(session, product_id, club):
    """
    Grade do curso direto da API (/v1/navigation), sem o robô passar aula por aula.
    Devolve a lista de módulos no formato do curso.json, ou None se a API não respondeu.
    Módulos e aulas bloqueados (ainda não liberados) ficam de fora.
    """
    try:
        r = session.get(f'{GATEWAY_HOTMART}/v1/navigation', headers={'x-product-id': product_id}, timeout=20)
        if r.status_code != 200:
            return None
        modulos = []
        for mod in r.json().get('modules') or []:
            if mod.get('locked'):
                continue
            aulas = [{'order': i, 'title': p.get('name') or f'Aula {i}', 'hash': p['hash'],
                      'url': f'https://hotmart.com/pt-BR/club/{club}/products/{product_id}/content/{p["hash"]}',
                      **({} if p.get('hasPlayerMedia') else {'noVideo': True})}
                     for i, p in enumerate((p for p in mod.get('pages') or [] if not p.get('locked') and p.get('hash')), 1)]
            if aulas:
                modulos.append({'order': len(modulos) + 1, 'name': mod.get('name') or f'Módulo {len(modulos) + 1}',
                                'lessons': aulas})
        return modulos
    except Exception:
        return None


def descricao_pela_api(session, product_id, lesson_hash):
    """HTML da descrição da aula ('' se a API não respondeu)."""
    try:
        r = session.get(f'{GATEWAY_HOTMART}/v2/web/lessons/{lesson_hash}', headers={'x-product-id': product_id}, timeout=20)
        return (r.json().get('content') or '') if r.status_code == 200 else ''
    except Exception:
        return ''


ANEXO_HOTMART = 'https://api-club-hot-club-api.cb.hotmart.com/rest/v3/attachment/{}/download'


class LoginRecusado(Exception):
    """A Hotmart respondeu 401: o login não vale mais, mesmo que a data de validade diga que sim."""


def login_recusado(session, product_id):
    """True se a Hotmart recusa o login no curso inteiro, e não só em uma aula."""
    try:
        return session.get(f'{GATEWAY_HOTMART}/v1/navigation', headers={'x-product-id': product_id}, timeout=20).status_code == 401
    except requests.RequestException:
        return False


def tem_internet():
    try:
        requests.head(GATEWAY_HOTMART, timeout=8)
        return True
    except requests.RequestException:
        return False


def link_do_anexo(session, product_id, file_id):
    """Link assinado (CloudFront) para baixar um anexo da Hotmart ('' se não deu)."""
    try:
        # Igual à página: login + produto. Com o cabeçalho 'club' a Hotmart devolve 403.
        r = session.get(ANEXO_HOTMART.format(file_id), headers={'club': None, 'x-product-id': product_id}, timeout=20)
        return (r.json().get('directDownloadUrl') or '') if r.status_code == 200 else ''
    except Exception:
        return ''


def anexos_pela_api(session, product_id, lesson_hash, base=None):
    """Anexos da aula com link de download pronto, na ordem da página (None se a API não respondeu)."""
    try:
        r = session.get(f'{GATEWAY_HOTMART}/v1/pages/{lesson_hash}/complementary-content',
                        headers={'x-product-id': product_id}, timeout=20)
        # Suposição, não documentado: 404 do serviço = aula sem anexos (fica no log). 404 do balanceador (awselb) = rota mudou
        if r.status_code == 204 or (r.status_code == 404 and 'awselb' not in r.headers.get('server', '')):
            if base:
                loga(base, 'AVISO', f'Hotmart respondeu {r.status_code} na lista de anexos da aula {lesson_hash}: tratada como sem anexos')
            return []
        if r.status_code != 200:
            return None
        lista = r.json().get('attachments') or []
    except Exception:
        return None
    return [{'fileName': a.get('fileName'), 'fileMembershipId': a.get('fileMembershipId'),
             'url': link_do_anexo(session, product_id, a.get('fileMembershipId'))}
            for a in sorted(lista, key=lambda a: a.get('fileOrder') or 0)]


def link_exportacao_google(url):
    """docs.google.com/<tipo>/d/<id>/edit -> (link de exportação, extensão). Só funciona se o arquivo estiver público."""
    m = re.search(r'docs\.google\.com/(document|spreadsheets|presentation)/d/([\w-]+)', url or '')
    if not m:
        return None, None
    fmt = {'document': 'pdf', 'spreadsheets': 'xlsx', 'presentation': 'pdf'}[m.group(1)]
    return f'https://docs.google.com/{m.group(1)}/d/{m.group(2)}/export?format={fmt}', fmt


def links_externos(texto):
    """Links de arquivo na descrição (Google Drive, Google Docs/Planilhas e diretos), sem repetir, na ordem."""
    texto = html.unescape(texto or '')  # no HTML da Hotmart, o & dos links vem como &amp;
    drive = re.findall(r'drive\.google\.com/(?:file/d/|(?:open|uc)\?(?:[^"\'\s<>]*&)?id=)([\w-]+)', texto)
    docs = re.findall(r'https?://docs\.google\.com/(?:document|spreadsheets|presentation)/d/(?!e/)[\w-]+', texto)
    diretos = re.findall(r'https?://[^\s<>\"\'\)]+?\.(?:pdf|zip|rar|7z|docx?|xlsx?|pptx?|epub|csv|txt|tar\.gz)(?:\?[^\s<>\"\'\)]*)?',
                         texto, flags=re.IGNORECASE)
    # confirm=t pula a página "não foi possível verificar vírus" dos arquivos grandes
    return list(dict.fromkeys([f'https://drive.usercontent.google.com/download?id={i}&export=download&confirm=t' for i in drive]
                              + docs + diretos))


def _generico(nome):
    return os.path.splitext(nome)[0].lower() in ('', 'material', 'anexo', 'material_anexo')


def extrair_nome_real_do_anexo(url, nome_fornecido="material.pdf", response=None):
    clean_fornecido = sanitize_filename(nome_fornecido or "material.pdf")
    if not _generico(clean_fornecido):
        return clean_fornecido

    if response and 'Content-Disposition' in response.headers:
        cd = response.headers['Content-Disposition']
        match_utf8 = re.search(r"filename\*\s*=\s*UTF-8''([^;\s]+)", cd, re.IGNORECASE)
        if match_utf8:
            return sanitize_filename(urllib.parse.unquote(match_utf8.group(1)))
        match_std = re.search(r'filename\s*=\s*"?([^";\n]+)"?', cd, re.IGNORECASE)
        if match_std:
            return sanitize_filename(urllib.parse.unquote(match_std.group(1)))

    if url:
        parsed = urllib.parse.urlparse(url)
        match = re.search(r'filename(?:%3D|=)([^&;]+)', parsed.query, re.IGNORECASE)
        if match:
            raw = match.group(1).strip('\"\'')
            unquoted = urllib.parse.unquote(urllib.parse.unquote(raw))
            if unquoted and len(unquoted) > 2:
                return sanitize_filename(unquoted)

        path_name = os.path.basename(parsed.path)
        if path_name and path_name.lower() not in ["download", "attachment", "files"]:
            unquoted = urllib.parse.unquote(path_name)
            if unquoted and len(unquoted) > 2 and '.' in unquoted:
                return sanitize_filename(unquoted)

    return clean_fornecido


def _caminho_livre(pasta, nome, usados):
    """Caminho do arquivo; se outro material desta aula já usou o nome, vira "nome (2).pdf"."""
    raiz, ext = os.path.splitext(nome)
    caminho, n = os.path.join(pasta, nome), 2
    while os.path.normcase(caminho) in usados:
        caminho, n = os.path.join(pasta, f'{raiz} ({n}){ext}'), n + 1
    return caminho


def baixar_arquivo_direto(url, output_path, base_folder=".", session=None, usados=None):
    """
    Baixa um arquivo e devolve True se ele está no disco. usados (set) guarda os caminhos dos materiais desta
    aula: sem ele, dois anexos diferentes com o mesmo nome passariam por "já baixado".
    """
    usados = set() if usados is None else usados
    r = None
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Referer': 'https://hotmart.com/'
        }
        curr_dir, nome = os.path.split(output_path)
        final_url = url

        # 0. Google Docs/Planilhas/Apresentações: troca a página do editor pelo link de exportação
        export_url, export_ext = link_exportacao_google(url)
        if export_url:
            final_url, nome = export_url, os.path.splitext(nome)[0] + '.' + export_ext

        # 1. Se a URL for da API de download de anexo, resolve a URL real (S3/CDN) do JSON
        if '/attachment/' in url and '/download' in url:
            try:
                api_resp = session.get(url, timeout=20) if session else requests.get(url, headers=headers, timeout=20)
                if api_resp.status_code == 200:
                    j_info = api_resp.json()
                    dl = j_info.get('directDownloadUrl') or j_info.get('downloadUrl') or j_info.get('url')
                    if dl and dl.startswith('http'):
                        final_url = dl
            except Exception:
                pass

        # 2. Com nome próprio, dá para saber antes de pedir se o arquivo já está no disco
        nome = extrair_nome_real_do_anexo(final_url, nome)
        if not export_url and not _generico(nome):
            destino = _caminho_livre(curr_dir, nome, usados)
            if os.path.exists(destino) and os.path.getsize(destino) > 1024:
                usados.add(os.path.normcase(destino))
                return True

        # 3. Baixa o arquivo binário da URL final
        r = requests.get(final_url, headers=headers, stream=True, timeout=60)
        if r.status_code != 200:
            loga(base_folder, "WARN", f"Status {r.status_code} ao baixar {final_url}")
            return False
        if 'text/html' in r.headers.get('Content-Type', '').lower() and not nome.endswith('.html'):
            loga(base_folder, "WARN", f"Ignorado arquivo pois retornou página HTML: {final_url}")
            return False

        # O nome de verdade de um Google Docs só vem no cabeçalho da resposta
        do_cabecalho = extrair_nome_real_do_anexo(final_url, 'material.pdf' if export_url else nome, r)
        if not (export_url and _generico(do_cabecalho)):
            nome = do_cabecalho
        destino = _caminho_livre(curr_dir, nome, usados)
        # Com gzip o Content-Length é do comprimido e o requests entrega descomprimido
        esperado = 0 if r.headers.get('Content-Encoding') else int(r.headers.get('Content-Length') or 0)
        if not (esperado and os.path.exists(destino) and os.path.getsize(destino) == esperado):
            os.makedirs(curr_dir, exist_ok=True)
            # Grava em .part e só dá o nome final no fim: arquivo cortado não passa por "já baixado"
            parcial = f'{destino}.{threading.get_ident()}.part'
            try:
                with open(parcial, 'wb') as f:
                    for chunk in r.iter_content(chunk_size=65536):
                        if chunk:
                            f.write(chunk)
                tamanho = os.path.getsize(parcial)
                if not tamanho or (esperado and tamanho != esperado):
                    raise IOError(f'veio {tamanho} de {esperado} bytes')
                os.replace(parcial, destino)
            finally:
                if os.path.exists(parcial):
                    os.remove(parcial)
            print(f"      [MATERIAL] ✓ Baixado: {os.path.basename(destino)} ({tamanho / (1024 * 1024):.1f} MB)")
            loga(base_folder, "INFO", f"Material baixado: {destino}")
        usados.add(os.path.normcase(destino))
        return True
    except Exception as e:
        loga(base_folder, "WARN", f"Falha download direto {url}: {e}")
        return False
    finally:
        if r is not None:
            r.close()


def baixar_materiais_da_aula(lesson_folder_path, lesson, session, base_folder="."):
    """
    Baixa os anexos da Hotmart e os arquivos linkados na descrição (Google Drive, Docs e links diretos).
    Devolve (baixou algo, quantos anexos da Hotmart falharam). Link externo morto ou privado só vai para o log.
    """
    mat_folder = os.path.join(lesson_folder_path, 'Materiais')
    produto = re.search(r'/products/(\d+)/', lesson.get('url', ''))
    usados, vistos = set(), set()
    baixou_algo, falhas = False, 0

    def baixar(url, nome):
        nonlocal baixou_algo
        vistos.add(link_exportacao_google(url)[0] or url)
        ok = baixar_arquivo_direto(url, os.path.join(mat_folder, nome), base_folder, session, usados)
        baixou_algo = baixou_algo or ok
        return ok

    for att in lesson.get('attachments') or []:
        att_id = att.get('fileMembershipId')
        url = att.get('url') or att.get('directDownloadUrl')
        if not url and att_id and session and produto:
            url = link_do_anexo(session, produto.group(1), att_id)
        nome = extrair_nome_real_do_anexo(url, att.get('fileName') or att.get('name') or f"anexo_{att_id or 'mat'}.pdf")
        if not (url and baixar(url, nome)):
            falhas += bool(att_id)
            # Guarda o nome: sem isso, outro anexo de mesmo nome ocupa o lugar e este passa por baixado depois
            usados.add(os.path.normcase(_caminho_livre(mat_folder, nome, usados)))

    for url in links_externos(lesson.get('description')):
        if (link_exportacao_google(url)[0] or url) not in vistos:
            baixar(url, 'material.pdf')
    return baixou_algo, falhas


def sessao_hotmart(data):
    """requests.Session com o login do curso (token, club) nos headers."""
    token, subdomain = data.get('token', ''), data.get('subdomain', '')
    session = requests.Session()
    session.headers.update({
        'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'authorization': f'Bearer {token}' if token else '',
        'origin': f'https://{subdomain}.club.hotmart.com' if subdomain else 'https://hotmart.com',
        'referer': f'https://{subdomain}.club.hotmart.com/' if subdomain else 'https://hotmart.com/',
        'club': subdomain
    })
    return session


TITULO_MAX = 60


def nome_existente(pai, novo, antigo):
    """O nome novo, a não ser que em pai só exista a pasta com o nome que a versão 2.0 dava (nada baixa de novo)."""
    if antigo != novo and not os.path.isdir(os.path.join(pai, novo)) and os.path.isdir(os.path.join(pai, antigo)):
        return antigo
    return novo


def pasta_da_aula(base_folder, mod, m_idx, lesson, l_idx):
    """(pasta da aula, título sanitizado) no formato 01_MODULO/02_AULA. Não cria pastas."""
    def modulo(limpar):
        nome = re.sub(r'^\d{1,2}[_ -]+', '', limpar(mod.get('name', f"Modulo_{m_idx}"))).strip()
        return f"{mod.get('order', m_idx):02d}_{nome}"

    def titulo(limpar):
        # Título cortado: pasta + arquivo repetem o título e passariam dos 260 caracteres do Windows
        return limpar(lesson.get('title', f"Aula_{l_idx}"))[:TITULO_MAX].rstrip('. ') or 'aula'

    pasta_mod = os.path.join(base_folder, nome_existente(base_folder, modulo(sanitize_filename), modulo(nome_ate_2_0)))
    ordem = f"{lesson.get('order', l_idx):02d}_"
    l_title = nome_existente(pasta_mod, ordem + titulo(sanitize_filename), ordem + titulo(nome_ate_2_0))[len(ordem):]
    return os.path.join(pasta_mod, ordem + l_title), l_title


def executar_download_do_curso(data):
    """
    Executa o download de todos os módulos e aulas fornecidos no mapa do curso
    e exibe um relatório final confirmando sucessos e listando com precisão os erros.
    """
    course_name = data.get('courseName') or 'Curso_Hotmart'
    course_name = nome_existente('Cursos', sanitize_filename(course_name), nome_ate_2_0(course_name))
    modules = data.get('modules', [])

    if not modules:
        print("[AVISO] Nenhum módulo encontrado na grade do curso.")
        return

    base_folder = os.path.join("Cursos", course_name)
    os.makedirs(base_folder, exist_ok=True)

    session = sessao_hotmart(data)

    total_lessons = sum(len(m.get('lessons', [])) for m in modules)
    print(f"\n" + "=" * 65)
    print(f"   🚀 INICIANDO DOWNLOAD COMPLETO DO CURSO EM LOTE")
    print(f"   Curso: {course_name}")
    print(f"   Módulos: {len(modules)} | Total de Aulas: {total_lessons}")
    print("=" * 65 + "\n")

    sucessos = []
    falhas = []
    current_lesson_num = 0

    for m_idx, mod in enumerate(modules, 1):
        if mod.get('ignored') is True or mod.get('enabled') is False:
            print(f"\n⏭️ [PULANDO MÓDULO IGNORADO]: {mod.get('name', f'Modulo {m_idx}')}")
            continue

        mod_name = sanitize_filename(mod.get('name', f"Modulo_{m_idx}"))
        lessons = mod.get('lessons', [])
        print(f"\n📁 [{m_idx}/{len(modules)}] MÓDULO: {mod_name} ({len(lessons)} aulas)")

        for l_idx, lesson in enumerate(lessons, 1):
            current_lesson_num += 1
            lesson_folder_path, l_title = pasta_da_aula(base_folder, mod, m_idx, lesson, l_idx)
            l_hash = lesson.get('hash', '')
            l_m3u8 = lesson.get('m3u8Url', '')
            l_desc = lesson.get('description', '')
            os.makedirs(lesson_folder_path, exist_ok=True)
            product_match = re.search(r'/products/(\d+)/', lesson.get('url', ''))
            if l_hash and product_match:
                l_desc = l_desc or descricao_pela_api(session, product_match.group(1), l_hash)
                anexos = anexos_pela_api(session, product_match.group(1), l_hash)
                lesson = {**lesson, 'attachments': anexos or lesson.get('attachments') or []}

            print(f"  🎬 [{current_lesson_num}/{total_lessons}] {l_title}")

            # 1. Salva a descrição da aula em .txt se já estiver no JSON
            if l_desc:
                salvar_descricao(lesson_folder_path, l_desc)

            # 2. Baixa todos os materiais, anexos, PDFs e Google Drive da aula
            tem_material, sem_baixar = baixar_materiais_da_aula(lesson_folder_path, lesson, session, base_folder)
            if sem_baixar:
                falhas.append({"module": mod_name, "title": l_title, "reason": f"{sem_baixar} anexo(s) não baixaram"})

            # 3. Troca o link capturado (vence em ~8 min) por um recém-assinado
            # ponytail: aula com 2+ vídeos baixa só o primeiro no terminal; o painel baixa todos

            def renovar_link(atual):
                if l_hash and product_match:
                    try:
                        novos = links_video_novos(session, product_match.group(1), l_hash)
                    except LoginRecusado:
                        print("      [AVISO] A Hotmart recusou o login. Salve um curso.json novo pela extensão.")
                        novos = None
                    if novos:
                        return novos[0]
                return atual

            l_m3u8 = renovar_link(l_m3u8)

            # 4. Download do vídeo com barra de porcentagem em tempo real
            if l_m3u8:
                video_out = os.path.join(lesson_folder_path, f"{l_title}.mp4")
                ok, size_mb, msg = download_video_ffmpeg(l_m3u8, video_out, base_folder)
                if not ok:
                    print("      [RETRY] Pedindo link novo e tentando mais uma vez...")
                    l_m3u8 = renovar_link(l_m3u8)
                    ok, size_mb, msg = download_video_ffmpeg(l_m3u8, video_out, base_folder)
                if ok:
                    sucessos.append({
                        "module": mod_name,
                        "title": l_title,
                        "size_mb": size_mb,
                        "type": "Vídeo"
                    })
                else:
                    falhas.append({
                        "module": mod_name,
                        "title": l_title,
                        "hash": l_hash,
                        "m3u8": l_m3u8,
                        "reason": msg
                    })
            else:
                # Aula sem vídeo (ex: aula de download de PDF, apostila ou texto)
                has_atts = bool(lesson.get('attachments'))
                if tem_material or has_atts or l_desc:
                    print(f"      [SUCESSO] ✓ Aula de Material/Texto concluída.")
                    sucessos.append({
                        "module": mod_name,
                        "title": l_title,
                        "size_mb": 0.0,
                        "type": "Material/Texto"
                    })
                else:
                    falhas.append({
                        "module": mod_name,
                        "title": l_title,
                        "hash": l_hash,
                        "m3u8": "",
                        "reason": "Aula sem link de vídeo nem materiais capturados"
                    })

            time.sleep(0.3)

    # 4. RELATÓRIO FINAL DETALHADO DE CONFIRMAÇÃO
    print(f"\n" + "=" * 65)
    print(f"                 📊 RESUMO DO DOWNLOAD DO CURSO")
    print(f"=" * 65)
    print(f"📁 Curso: {course_name}")
    print(f"📦 Total de Aulas no Curso: {total_lessons}")
    print(f"✅ Aulas Baixadas com Sucesso: {len(sucessos)}")
    print(f"⚠️ Aulas Pendentes / com Falha: {len(falhas)}")
    print(f"📂 Pasta de Destino: {os.path.abspath(base_folder)}")
    print(f"-" * 65)

    if falhas:
        print(f"\n❌ LISTA DETALHADA DE AULAS QUE NÃO PUDERAM SER BAIXADAS:\n")
        for f_idx, item in enumerate(falhas, 1):
            print(f"  {f_idx}. [{item['module']}] {item['title']}")
            print(f"     ↳ Motivo: {item['reason']}")
            if item.get('m3u8') and 'textstream' in item['m3u8']:
                print(f"     ↳ Dica: Link era de legenda. Recarregue a extensão e recapture esta aula!")
            print()
        print(f"💡 DICA: Para baixar as aulas que falharam, basta abrir as aulas pendentes na Hotmart")
        print(f"com a extensão ativada, clicar em 'Salvar curso.json' e o script baixará apenas as que faltam!")
    else:
        print(f"\n🎉 PERFEITO! TODAS as {total_lessons} aulas foram baixadas com 100% de sucesso!")

    print(f"=" * 65 + "\n")


def main():
    sys.stdout.reconfigure(errors='replace')  # saída redirecionada em cp1252 não tem os símbolos do progresso
    print("\n" + "=" * 65)
    print("      BAIXAI · modo terminal      ")
    print("=" * 65)

    # 1. Se existir argumento de arquivo JSON ou curso.json
    if len(sys.argv) > 1 and sys.argv[1].endswith('.json') and os.path.exists(sys.argv[1]):
        with open(sys.argv[1], 'r', encoding='utf-8') as f:
            data = json.load(f)
        executar_download_do_curso(data)
        return

    if os.path.exists('curso.json'):
        print("\n[INFO] Arquivo 'curso.json' encontrado no diretório!")
        resp = input("Deseja iniciar o download das aulas de 'curso.json' agora? (S/n): ").strip().lower()
        if resp != 'n':
            with open('curso.json', 'r', encoding='utf-8') as f:
                data = json.load(f)
            executar_download_do_curso(data)
            return

    print("\nUso: python hotmark.py caminho/para/curso.json")
    print("Para baixar pelo navegador (pausar, continuar, modo Turbo), use o painel: python painel.py")

if __name__ == "__main__":
    main()
