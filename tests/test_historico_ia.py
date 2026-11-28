import json
import os

import pytest

from conftest import carregar


@pytest.fixture
def historico(projeto):
    m = carregar(os.path.join(projeto, 'historico_ia.py'))
    os.makedirs(os.path.join(projeto, 'dados'), exist_ok=True)
    cache = {
        'c1': {'classificado_em': '2026-10-02T12:00', 'modelo': 'simulado',
               'tokens': {'entrada': 100, 'saida': 20, 'cache_leitura': 30},
               'memoria': {'quantidade_mensagens': 7},
               'classificacao': {'estagio_funil': 'proposta', 'gargalo': 'preco'}},
        'c2': {'classificado_em': '2026-09-30T11:00', 'modelo': 'antigo', 'tokens': {},
               'classificacao': {'estagio_funil': 'contato'}}}
    with open(os.path.join(projeto, 'dados', 'classificacao_ia.json'), 'w', encoding='utf-8') as f:
        json.dump(cache, f)
    dados = {'conversas': [
        {'id': 'c1', 'nome': 'Cliente sintético', 'validade_ia': {'estado': 'atual'}},
        {'id': 'c2', 'nome': '<img src=x onerror=alert(1)>', 'validade_ia': {'estado': 'desatualizada'}}]}
    with open(os.path.join(projeto, 'dashboard', 'data.js'), 'w', encoding='utf-8') as f:
        f.write('const DASHBOARD_DATA = ' + json.dumps(dados) + ';')
    return m, projeto


def test_cache_nao_vira_historico_ficticio(historico):
    m, base = historico
    path = os.path.join(base, 'dados', 'classificacao_ia.json')
    antes = open(path, 'rb').read()
    r = m.consultar(base, {})
    assert r['total'] == 2 and r['resumo']['desatualizadas'] == 1
    assert r['resumo']['entrada'] == 100 and r['resumo']['saida'] == 20
    assert r['resumo']['sem_medicao'] == 1
    assert r['registros'][0]['modo'] == 'nao_registrado'
    assert m.consultar(base, {'fonte': 'chamadas'})['total'] == 0
    assert open(path, 'rb').read() == antes


def test_custo_total_filtrado_antes_da_paginacao(historico):
    m, base = historico
    path = os.path.join(base, 'dados', 'uso_tokens.jsonl')
    with open(path, 'w', encoding='utf-8') as f:
        for evento, tipo in (('e1', 'classificacao'), ('e2', 'classificacao_lote')):
            f.write(json.dumps({'evento': evento, 'execucao': 'x', 'em': '2026-10-02T13:00',
                               'tipo': tipo, 'modelo': 'gemini-3.8-flash', 'resultado': 'valida',
                               'tokens': {'entrada': 1_000_000, 'saida': 0}}) + '\n')
    r = m.consultar(base, {'fonte': 'chamadas', 'cotacao': '5', 'tamanho': '1'})
    assert len(r['registros']) == 1 and r['custo_total']['calculados'] == 2
    assert r['custo_total']['brl_min'] == pytest.approx(5.625)
    r = m.consultar(base, {'fonte': 'chamadas', 'cotacao': '5', 'tipo': 'classificacao_lote'})
    assert r['custo_total']['brl_min'] == pytest.approx(1.875)
    r = m.consultar(base, {'fonte': 'chamadas', 'cotacao': '10'})
    assert r['custo_total']['brl_min'] == pytest.approx(11.25) and r['cambio']['manual']


def test_cache_custo_faixa_preserva_modalidade_e_nao_altera_cache(historico):
    m, base = historico
    path = os.path.join(base, 'dados', 'classificacao_ia.json')
    with open(path, encoding='utf-8') as f:
        cache = json.load(f)
    cache['c1']['modelo'] = 'gemini-3.8-flash'
    cache['c1']['tokens'] = {'entrada': 1_000_000, 'saida': 0}
    cache['c2']['modelo'] = 'gemini-3.8-flash'
    cache['c2']['tokens'] = {'entrada': 1_000_000, 'saida': 0}
    cache['c2']['tipo_api'] = 'classificacao_lote'
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(cache, f)
    antes = open(path, 'rb').read()
    r = m.consultar(base, {'cotacao': '5'})
    assert r['custo_total']['brl_min'] == pytest.approx(3.75)
    assert r['custo_total']['brl_max'] == pytest.approx(5.625)
    assert r['custo_total']['faixas'] == 1
    assert r['registros'][1]['tipo'] == 'classificacao_lote'
    assert open(path, 'rb').read() == antes


def test_jornal_dedup_filtros_paginacao_e_sem_textos(historico):
    m, base = historico
    path = os.path.join(base, 'dados', 'uso_tokens.jsonl')
    evento = {'evento': 'e1', 'execucao': 'x', 'em': '2026-10-02T13:00:00',
              'tipo': 'classificacao', 'modelo': 'simulado', 'referencia': 'c1',
              'resultado': 'valida', 'tokens': {'entrada': 50, 'saida': 10, 'cache_leitura': 20},
              'detalhes': {'modo': 'incremental', 'mensagens_analisadas': 8, 'texto': 'SEGREDO'}}
    falha = dict(evento, evento='e2', em='2026-10-02T12:00:00', resultado='erro', tokens={}, codigo_http=429)
    with open(path, 'w', encoding='utf-8') as f:
        for r in (evento, evento, falha):
            f.write(json.dumps(r) + '\n')
        f.write('{linha interrompida\n')
    r = m.consultar(base, {'fonte': 'chamadas', 'tamanho': '1'})
    assert r['total'] == 2 and len(r['registros']) == 1 and r['paginas'] == 2
    assert r['resumo']['entrada'] + r['resumo']['saida'] == 60
    assert r['resumo']['erros'] == 1 and r['linhas_ignoradas'] == 1
    assert 'SEGREDO' not in json.dumps(r)
    r = m.consultar(base, {'fonte': 'chamadas', 'resultado': 'erro', 'inicio': '2026-10-02', 'fim': '2026-10-02', 'busca': 'sintético'})
    assert r['total'] == 1 and r['registros'][0]['codigo_http'] == 429
    assert m.consultar(base, {'fonte': 'chamadas', 'fim': '2026-10-01'})['total'] == 0
    assert m.consultar(base, {'fonte': 'chamadas', 'pagina': '999', 'tamanho': '1'})['pagina'] == 2
    # Leitura é atualizada após o arquivo crescer, sem reiniciar o servidor.
    with open(path, 'a', encoding='utf-8') as f:
        f.write(json.dumps(dict(evento, evento='e3')) + '\n')
    assert m.consultar(base, {'fonte': 'chamadas'})['total'] == 3


@pytest.mark.parametrize('params', [
    {'inicio': '2026-02-30'}, {'inicio': '2026-10-02', 'fim': '2026-09-01'},
    {'pagina': '-1'}, {'tamanho': '10000'}, {'fonte': '../dados'},
    {'resultado': 'inventado'}, {'tipo': 'qualquer'}, {'busca': 'a' * 101}, {'cotacao': 'nan'}])
def test_filtros_invalidos(historico, params):
    m, base = historico
    with pytest.raises(ValueError):
        m.consultar(base, params)
