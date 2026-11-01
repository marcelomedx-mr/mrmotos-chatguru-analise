# -*- coding: utf-8 -*-
"""Publicação do painel (scripts/publicar_painel.py) testada em pastas temporárias, sem tocar na produção."""

import importlib.util
import os
from datetime import datetime

_spec = importlib.util.spec_from_file_location(
    'publicar_painel', os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scripts', 'publicar_painel.py'))
pp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pp)


def escrever(pasta, rel, texto):
    caminho = pasta / rel
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(texto, encoding='utf-8')


def montar(tmp_path):
    sandbox, prod, copias = tmp_path / 'sandbox', tmp_path / 'dashboard', tmp_path / 'copias'
    escrever(sandbox, 'app.js', 'novo app')
    escrever(sandbox, 'index.html', 'igual')
    escrever(sandbox, 'vendor/chart.umd.min.js', 'novo vendor')
    escrever(sandbox, 'data.js', 'DADOS DO SANDBOX')
    escrever(sandbox, '_dados_teste/painel_usuarios.json', 'LOGINS')
    escrever(sandbox, '.pytest_cache/README.md', 'cache do pytest rodado dentro do sandbox')
    escrever(prod, 'app.js', 'app antigo')
    escrever(prod, 'index.html', 'igual')
    escrever(prod, 'data.js', 'DADOS DA PRODUCAO')
    escrever(prod, 'mensagens.js', 'CONVERSAS')
    return sandbox, prod, copias


def test_nunca_leva_dados_nem_pastas_com_sublinhado(tmp_path):
    sandbox, _, _ = montar(tmp_path)
    assert pp.arquivos_da_interface(str(sandbox)) == ['app.js', 'index.html', os.path.join('vendor', 'chart.umd.min.js')]


def test_diferencas_separa_novos_alterados_e_iguais(tmp_path):
    sandbox, prod, _ = montar(tmp_path)
    novos, alterados, iguais = pp.diferencas(str(sandbox), str(prod))
    assert novos == [os.path.join('vendor', 'chart.umd.min.js')]
    assert alterados == ['app.js']
    assert iguais == ['index.html']


def test_publicar_guarda_a_anterior_troca_e_nao_toca_nos_dados(tmp_path):
    sandbox, prod, copias = montar(tmp_path)
    copia, rels = pp.publicar(str(sandbox), str(prod), str(copias), agora=datetime(2026, 10, 19, 15, 30))
    assert sorted(rels) == sorted(['app.js', os.path.join('vendor', 'chart.umd.min.js')])
    assert (prod / 'app.js').read_text(encoding='utf-8') == 'novo app'
    assert (prod / 'vendor' / 'chart.umd.min.js').read_text(encoding='utf-8') == 'novo vendor'
    assert (prod / 'data.js').read_text(encoding='utf-8') == 'DADOS DA PRODUCAO'
    assert (prod / 'mensagens.js').read_text(encoding='utf-8') == 'CONVERSAS'
    assert not (prod / '_dados_teste').exists()
    assert not list(prod.rglob('*.novo'))
    assert os.path.basename(copia) == '2026-10-19_153000'
    assert (copias / '2026-10-19_153000' / 'app.js').read_text(encoding='utf-8') == 'app antigo'


def test_publicar_nao_troca_a_cadencia_medida_da_producao(tmp_path):
    # cadencia_retomada.js é dado: o atualizar.py regrava o da produção. Em 26/10 o do sandbox (de 23/10) ia
    # substituir o de hoje na publicação.
    sandbox, prod, copias = montar(tmp_path)
    escrever(sandbox, 'cadencia_retomada.js', 'CADENCIA DE 23/10')
    escrever(prod, 'cadencia_retomada.js', 'CADENCIA DE HOJE')
    _, rels = pp.publicar(str(sandbox), str(prod), str(copias))
    assert 'cadencia_retomada.js' not in rels
    assert (prod / 'cadencia_retomada.js').read_text(encoding='utf-8') == 'CADENCIA DE HOJE'


def test_publicar_de_novo_sem_mudanca_nao_faz_nada(tmp_path):
    sandbox, prod, copias = montar(tmp_path)
    pp.publicar(str(sandbox), str(prod), str(copias), agora=datetime(2026, 10, 19, 15, 30))
    copia, rels = pp.publicar(str(sandbox), str(prod), str(copias), agora=datetime(2026, 10, 19, 15, 31))
    assert copia is None and rels == []


def test_voltar_devolve_a_interface_anterior(tmp_path):
    sandbox, prod, copias = montar(tmp_path)
    pp.publicar(str(sandbox), str(prod), str(copias), agora=datetime(2026, 10, 19, 15, 30))
    copia, rels = pp.voltar(str(prod), str(copias))
    assert rels == ['app.js']
    assert (prod / 'app.js').read_text(encoding='utf-8') == 'app antigo'
    assert (prod / 'data.js').read_text(encoding='utf-8') == 'DADOS DA PRODUCAO'
    assert not (copias / '2026-10-19_153000' / 'ARQUIVOS.txt').read_text(encoding='utf-8') == ''


def test_voltar_sem_copia_nao_faz_nada(tmp_path):
    assert pp.voltar(str(tmp_path / 'dashboard'), str(tmp_path / 'nenhuma')) == (None, [])
