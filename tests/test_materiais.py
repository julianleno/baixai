import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hotmark


class Download:
    """Resposta do requests.get(stream=True) com o corpo em pedaços."""

    def __init__(self, corpo=b'x' * 5000, status=200, headers=None, text=''):
        self.status_code, self.corpo, self.text = status, corpo, text
        self.headers = {'Content-Type': 'application/pdf', **(headers or {})}

    def iter_content(self, chunk_size):
        yield self.corpo

    def close(self):
        pass


def test_descricao_html_vira_texto_legivel():
    html = '<p>Oi <a href="https://x.com">site</a></p><ul><li>um</li><li>dois</li></ul>linha<br>quebrada'
    texto = hotmark.html_to_clean_text(html)
    assert 'Oi site (https://x.com)' in texto
    assert '• um' in texto and '• dois' in texto
    assert 'linha\nquebrada' in texto
    assert hotmark.html_to_clean_text('  só texto  ') == 'só texto'
    assert hotmark.html_to_clean_text('') == ''


def test_salvar_descricao_grava_txt_e_html_sem_sobrescrever(tmp_path):
    hotmark.salvar_descricao(str(tmp_path), '<p>Primeira</p>')
    hotmark.salvar_descricao(str(tmp_path), '<p>Segunda</p>')
    assert (tmp_path / 'descricao.txt').read_text(encoding='utf-8') == 'Primeira'
    assert (tmp_path / 'descricao.html').read_text(encoding='utf-8') == '<p>Primeira</p>'
    hotmark.salvar_descricao(str(tmp_path / 'nada'), '')
    assert not (tmp_path / 'nada').exists()


def test_links_na_descricao():
    assert hotmark.link_exportacao_google('https://docs.google.com/spreadsheets/d/AB-1/edit#gid=0') == (
        'https://docs.google.com/spreadsheets/d/AB-1/export?format=xlsx', 'xlsx')
    assert hotmark.link_exportacao_google('https://docs.google.com/document/d/X/edit')[1] == 'pdf'
    assert hotmark.link_exportacao_google('https://site.com/a.pdf') == (None, None)
    drive = 'https://drive.usercontent.google.com/download?id={}&export=download&confirm=t'
    assert hotmark.links_externos('veja https://drive.google.com/file/d/ID_1/view e https://drive.google.com/open?id=ID-2 '
                                  'e https://drive.google.com/uc?export=download&amp;id=ID3 e de novo https://drive.google.com/file/d/ID_1/edit'
                                  ) == [drive.format('ID_1'), drive.format('ID-2'), drive.format('ID3')]
    # no HTML da Hotmart o & vem escapado: sem desfazer, o link assinado quebra
    assert hotmark.links_externos('<a href="https://s.com/Guia.PDF?v=2&amp;sig=a">x</a> https://s.com/pagina') == [
        'https://s.com/Guia.PDF?v=2&sig=a']
    assert hotmark.links_externos('') == hotmark.links_externos(None) == []


def test_nome_real_do_anexo():
    nome = hotmark.extrair_nome_real_do_anexo
    assert nome('https://cdn/x', 'Planilha: custos?.xlsx') == 'Planilha custos.xlsx'
    r = Download(headers={'Content-Disposition': "attachment; filename*=UTF-8''Gest%C3%A3o.pdf"})
    assert nome('https://cdn/x', 'material.pdf', r) == 'Gestão.pdf'
    r = Download(headers={'Content-Disposition': 'attachment; filename="Guia final.pdf"'})
    assert nome('https://cdn/x', 'material', r) == 'Guia final.pdf'
    assert nome('https://cdn/download?filename%3DAula%25201.pdf&x=1', 'material') == 'Aula 1.pdf'
    assert nome('https://cdn/pasta/Apostila%202.pdf', 'anexo.pdf') == 'Apostila 2.pdf'
    assert nome('https://cdn/download', 'anexo_F1.pdf') == 'anexo_F1.pdf'
    assert nome('https://cdn/x', '../../fora.pdf') == '..-..-fora.pdf'  # não sai da pasta Materiais


def test_baixar_arquivo_direto(tmp_path, monkeypatch):
    pedidos = []

    def get(url, **k):
        pedidos.append(url)
        return respostas.pop(0)
    monkeypatch.setattr(hotmark.requests, 'get', get)

    respostas = [Download()]
    assert hotmark.baixar_arquivo_direto('https://cdn/Guia.pdf', str(tmp_path / 'Guia.pdf'), str(tmp_path))
    assert (tmp_path / 'Guia.pdf').stat().st_size == 5000
    # já baixado: não pede de novo
    assert hotmark.baixar_arquivo_direto('https://cdn/Guia.pdf', str(tmp_path / 'Guia.pdf'), str(tmp_path))
    assert len(pedidos) == 1

    respostas = [Download(headers={'Content-Type': 'text/html'})]  # página de login, não o arquivo
    assert not hotmark.baixar_arquivo_direto('https://cdn/b.pdf', str(tmp_path / 'b.pdf'), str(tmp_path))
    respostas = [Download(status=404)]
    assert not hotmark.baixar_arquivo_direto('https://cdn/c.pdf', str(tmp_path / 'c.pdf'), str(tmp_path))
    assert not (tmp_path / 'b.pdf').exists() and not (tmp_path / 'c.pdf').exists()

    # Google Planilhas: troca o editor pelo link de exportação e grava .xlsx
    respostas = [Download(headers={'Content-Type': 'application/vnd.ms-excel'})]
    url = 'https://docs.google.com/spreadsheets/d/AB/edit'
    assert hotmark.baixar_arquivo_direto(url, str(tmp_path / 'Planilha.pdf'), str(tmp_path))
    assert pedidos[-1].endswith('/export?format=xlsx') and (tmp_path / 'Planilha.xlsx').exists()
    assert not [p for p in os.listdir(tmp_path) if p.endswith('.part')]


def test_nomes_dos_materiais_nao_se_atropelam(tmp_path, monkeypatch):
    """Até a 2.0, 101.pdf e 102.pdf viravam ".pdf", e o segundo era pulado como já baixado."""
    corpos = {'https://c/1': b'a' * 3000, 'https://c/2': b'b' * 3000, 'https://c/3': b'c' * 3000}
    monkeypatch.setattr(hotmark.requests, 'get', lambda url, **k: Download(corpos[url]))
    aula = {'attachments': [{'fileName': '101.pdf', 'fileMembershipId': 'x', 'url': 'https://c/1'},
                            {'fileName': '102.pdf', 'fileMembershipId': 'y', 'url': 'https://c/2'},
                            {'fileName': '101.pdf', 'fileMembershipId': 'z', 'url': 'https://c/3'}]}
    for _ in range(2):  # na segunda vez, tudo já está no disco e nada muda
        assert hotmark.baixar_materiais_da_aula(str(tmp_path), aula, None, str(tmp_path)) == (True, 0)
        pasta = tmp_path / 'Materiais'
        assert {p.name: p.read_bytes()[:1] for p in pasta.iterdir()} == {'101.pdf': b'a', '102.pdf': b'b', '101 (2).pdf': b'c'}


def test_google_docs_e_drive_usam_o_nome_de_verdade(tmp_path, monkeypatch):
    def get(url, **k):
        if 'privado' in url:  # página de login no lugar do arquivo
            return Download(headers={'Content-Type': 'text/html; charset=utf-8'})
        nome = 'Custos.xlsx' if 'spreadsheets' in url else 'Apostila.pdf'
        return Download(url.encode() * 50, headers={'Content-Disposition': f"attachment; filename*=UTF-8''{nome}"})
    monkeypatch.setattr(hotmark.requests, 'get', get)
    aula = {'description': 'https://docs.google.com/spreadsheets/d/AAA/edit https://docs.google.com/spreadsheets/d/BBB/edit '
                           'https://drive.google.com/file/d/CCC/view https://drive.google.com/file/d/privado/view',
            'attachments': [{'fileName': 'https://docs.google.com', 'url': 'https://docs.google.com/spreadsheets/d/AAA/edit'}]}
    assert hotmark.baixar_materiais_da_aula(str(tmp_path), aula, None, str(tmp_path)) == (True, 0)
    # a planilha AAA aparece no anexo e na descrição: baixa uma vez só
    assert sorted(os.listdir(tmp_path / 'Materiais')) == ['Apostila.pdf', 'Custos (2).xlsx', 'Custos.xlsx']


def test_anexo_da_hotmart_que_falha_e_contado(tmp_path, monkeypatch):
    monkeypatch.setattr(hotmark, 'link_do_anexo', lambda s, produto, fid: f'https://cdn/{produto}/{fid}' if fid == 'F9' else '')
    monkeypatch.setattr(hotmark.requests, 'get', lambda url, **k: Download() if url.endswith('/77/F9') else Download(status=404))
    aula = {'url': 'https://hotmart.com/club/x/products/77/content/h', 'description': 'https://s.com/morto.pdf',
            'attachments': [{'fileName': 'Com link.pdf', 'fileMembershipId': 'F9'},
                            {'fileName': 'Sem link.pdf', 'fileMembershipId': 'F1'}, {'fileName': 'Sem nada.pdf'}]}
    assert hotmark.baixar_materiais_da_aula(str(tmp_path), aula, object(), str(tmp_path)) == (True, 1)
    assert os.listdir(tmp_path / 'Materiais') == ['Com link.pdf']


def test_aula_sem_material_nao_cria_pasta(tmp_path):
    assert hotmark.baixar_materiais_da_aula(str(tmp_path), {'description': 'só texto'}, None, str(tmp_path)) == (False, 0)
    assert not (tmp_path / 'Materiais').exists()


def test_anexo_homonimo_que_falhou_baixa_na_segunda_tentativa(tmp_path, monkeypatch):
    fora = {'https://c/1'}
    monkeypatch.setattr(hotmark.requests, 'get', lambda url, **k: Download(status=503) if url in fora else Download(url[-1:].encode() * 3000))
    aula = {'attachments': [{'fileName': 'Apostila.pdf', 'fileMembershipId': i, 'url': f'https://c/{i}'} for i in '12']}
    assert hotmark.baixar_materiais_da_aula(str(tmp_path), aula, None, str(tmp_path)) == (True, 1)
    fora.clear()
    assert hotmark.baixar_materiais_da_aula(str(tmp_path), aula, None, str(tmp_path)) == (True, 0)
    assert {p.name: p.read_bytes()[:1] for p in (tmp_path / 'Materiais').iterdir()} == {'Apostila.pdf': b'1', 'Apostila (2).pdf': b'2'}
