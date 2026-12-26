import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hotmark import pasta_da_aula, sanitize_filename


def test_pastas_iguais_ao_hotmark():
    mod = {'name': 'FIM DE ANO OURO 2024!', 'order': 7}
    lesson = {'title': 'Comece por aqui!', 'order': 2}
    assert pasta_da_aula('Cursos/x', mod, 7, lesson, 2) == (
        os.path.join('Cursos/x', '07_FIM DE ANO OURO 2024!', '02_Comece por aqui!'),
        'Comece por aqui!',
    )


def test_modulo_com_numero_no_nome():
    mod = {'name': '03 - Vendas', 'order': 3}
    lesson = {'title': 'Aula 1'}
    assert pasta_da_aula('C', mod, 3, lesson, 5) == (os.path.join('C', '03_Vendas', '05_Aula 1'), 'Aula 1')


def test_nome_terminado_em_ponto_vira_pasta_que_existe(tmp_path):
    # Windows corta o ponto do fim da pasta: "E agora..." vira "E agora" e o arquivo dentro não acha o caminho
    pasta, titulo = pasta_da_aula(str(tmp_path), {'name': 'Mod.', 'order': 1}, 1, {'title': 'E agora...'}, 1)
    os.makedirs(pasta)
    with open(os.path.join(pasta, f'{titulo}.mp4'), 'wb') as f:
        f.write(b'x')
    assert os.path.isfile(os.path.join(pasta, f'{titulo}.mp4'))


def test_titulo_longo_cabe_no_limite_do_windows():
    _, titulo = pasta_da_aula('C', {'name': 'M'}, 1, {'title': 'Palavra ' * 20}, 1)
    assert 0 < len(titulo) <= 60 and titulo == titulo.strip()


def test_nomes_do_autor_ficam_inteiros():
    for nome in ('100 ideias', 'Curso Completo de Violão', 'Resultado previsto', 'Desafio 24h', '101.pdf'):
        assert sanitize_filename(nome) == nome
    assert sanitize_filename('AULA 01 - 14/10 (TERÇA) ÁS 16:30') == 'AULA 01 - 14-10 (TERÇA) ÁS 16-30'
    assert sanitize_filename('Extras | Mentorias: "o que?"') == 'Extras - Mentorias o que'
    assert sanitize_filename('..') == sanitize_filename('') == sanitize_filename(None) == 'aula'


def test_pasta_baixada_pela_2_0_continua_valendo(tmp_path):
    mod, lesson = {'name': 'Módulo completo', 'order': 1}, {'title': 'Encontro 14/10 ÁS 16H', 'order': 2}
    nova, titulo = pasta_da_aula(str(tmp_path), mod, 1, lesson, 2)
    assert nova.endswith(os.path.join('01_Módulo completo', '02_Encontro 14-10 ÁS 16H')) and titulo == 'Encontro 14-10 ÁS 16H'
    antiga = tmp_path / '01_Módulo' / '02_Encontro 1410 ÁS'
    antiga.mkdir(parents=True)
    assert pasta_da_aula(str(tmp_path), mod, 1, lesson, 2) == (str(antiga), 'Encontro 1410 ÁS')
