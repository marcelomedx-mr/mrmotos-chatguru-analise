import os

import pytest

from conftest import carregar


@pytest.fixture
def custos(projeto):
    return carregar(os.path.join(projeto, 'custos_ia.py'))


def registro(**campos):
    return dict({'modelo': 'gemini-3.8-flash', 'em': '2026-10-02T12:00',
                 'tipo': 'classificacao', 'tokens': {'entrada': 1_000_000, 'saida': 100_000, 'cache_leitura': 200_000}}, **campos)


def test_custo_cache_thinking_e_cotacao(custos):
    # 800k entrada normal + 200k em cache + 100k saída (já inclui raciocínio).
    r = custos.estimar(registro(), '5')
    assert r['usd_min'] == pytest.approx(.99)
    assert r['brl_min'] == r['brl_max'] == pytest.approx(4.95)
    assert r['estado'] == 'estimado'


def test_lote_e_modalidade_antiga_desconhecida(custos):
    lote = custos.estimar(registro(tipo='classificacao_lote'), '5')
    antigo = custos.estimar(registro(modalidade_desconhecida=True), '5')
    assert lote['brl_min'] == pytest.approx(2.475)
    assert antigo['brl_min'] == lote['brl_min'] and antigo['brl_max'] == pytest.approx(4.95)
    assert antigo['estado'] == 'faixa'


def test_preco_agendado_e_resposta_invalida_tambem_custa(custos):
    r = custos.estimar(registro(em='2027-01-01T00:00', resultado='invalida'), '5')
    assert r['brl_min'] == pytest.approx(9.9)
    assert custos.estimar(registro(tipo='audio'), '5')['brl_min'] == pytest.approx(4.95)


@pytest.mark.parametrize('campos', [
    {'modelo': 'modelo-desconhecido'}, {'tokens': {}}, {'em': ''},
    {'tokens': {'entrada': 100, 'saida': 20, 'cache_leitura': 101}},
    {'tokens': {'entrada': -1, 'saida': 20}}, {'tokens': {'entrada': True, 'saida': 20}}])
def test_sem_dados_nao_inventa_custo_zero(custos, campos):
    r = custos.estimar(registro(**campos), '5')
    assert r['estado'] == 'indisponivel' and r['brl_min'] is None


def test_operacoes_lote_nao_sao_cobradas_duas_vezes(custos):
    r = custos.estimar(registro(tipo='lote_consulta'), '5')
    assert r['estado'] == 'operacao' and r['brl_min'] is None


@pytest.mark.parametrize('valor', ['0', '-1', 'nan', 'inf', '1000', 'abc'])
def test_cotacao_invalida(custos, valor):
    with pytest.raises(ValueError):
        custos.cambio(valor)
