# -*- coding: utf-8 -*-
"""Chance de compra (scripts/chance_compra.py): o modelo só pode olhar o que existia até o corte."""

import importlib.util
import os
import random

import pytest

_spec = importlib.util.spec_from_file_location(
    'chance_compra', os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scripts', 'chance_compra.py'))
cc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cc)


def msg(quando, lead, texto='', tipo='chat'):
    return {'criado_em': quando, 'is_lead': lead, 'texto': texto, 'tipo': tipo}


def lead_de(chat_id, mensagens, compra=None, canal='Instagram'):
    proc = [{'chat_id': chat_id, 'mensagens': mensagens}]
    painel = [{'id': chat_id, 'canal': canal, 'categoria': 'street',
               **({'compra_rm': {'data': compra, 'pos_venda': False}} if compra else {})}]
    return cc.montar_leads(proc, painel, {})[0]


def test_nada_depois_do_corte_entra_nas_caracteristicas():
    lead = lead_de('a', [msg('01-09-2026 10:00:00', True, 'oi, quanto custa?'),
                         msg('01-09-2026 10:05:00', False, 'R$ 20 mil'),
                         msg('10-09-2026 09:00:00', True, 'te mando o CPF e vou na loja amanha', 'image')])
    f = cc.caracteristicas(lead, '2026-09-05')
    assert 'kw_preco' in f
    assert 'kw_documentos' not in f and 'kw_visita' not in f and 'cliente_mandou_midia' not in f
    assert 'ultimo=vendedor' in f and 't1r=ate15m' in f
    depois = cc.caracteristicas(lead, '2026-09-10')
    assert {'kw_documentos', 'kw_visita', 'cliente_mandou_midia', 'ultimo=cliente'} <= depois


def test_quem_ja_comprou_ou_ainda_nao_chegou_fica_fora_do_corte():
    comprou = lead_de('b', [msg('01-09-2026 10:00:00', True, 'oi')], compra='2026-09-03')
    assert cc.caracteristicas(comprou, '2026-09-05') is None
    assert cc.caracteristicas(comprou, '2026-09-02') is not None
    novo = lead_de('c', [msg('20-09-2026 10:00:00', True, 'oi')])
    assert cc.caracteristicas(novo, '2026-09-05') is None
    parado = lead_de('d', [msg('01-05-2026 10:00:00', True, 'oi')])
    assert cc.caracteristicas(parado, '2026-09-05') is None, 'parado há mais de 60 dias não está na fila'


def test_vendedor_so_com_template_nao_conta_como_resposta():
    lead = lead_de('e', [msg('01-09-2026 10:00:00', True, 'oi'), msg('01-09-2026 10:01:00', False, 'Olá!', 'template')])
    f = cc.caracteristicas(lead, '2026-09-02')
    assert 't1r=sem_resposta' in f and 'vendedor_so_template' in f


def test_rotulo_vale_so_para_compra_depois_do_corte_e_dentro_do_horizonte():
    lead = lead_de('f', [msg('01-09-2026 10:00:00', True, 'oi')], compra='2026-09-20')
    assert cc.rotulo(lead, '2026-09-05', 21) == 1
    assert cc.rotulo(lead, '2026-08-20', 21) == 0, 'compra fora dos 21 dias'
    assert cc.rotulo(lead, '2026-09-20', 21) == 0, 'compra no próprio dia do corte já aconteceu'


def test_venda_confirmada_pelo_time_tambem_e_gabarito():
    proc = [{'chat_id': 'g', 'mensagens': [msg('01-09-2026 10:00:00', True, 'oi')]}]
    painel = [{'id': 'g', 'canal': 'Site', 'categoria': 'trail'}]
    lead = cc.montar_leads(proc, painel, {'g': {'status': 'confirmada', 'data': '2026-09-12'}})[0]
    assert lead['compra'] == '2026-09-12'
    pos_venda = cc.montar_leads(proc, [{**painel[0], 'compra_rm': {'data': '2026-07-01', 'pos_venda': True}}], {})[0]
    assert pos_venda['compra'] is None, 'quem já tinha comprado antes de escrever não é venda da conversa'


def test_auc():
    assert cc.auc([0.9, 0.8, 0.2, 0.1], [1, 1, 0, 0]) == 1.0
    assert cc.auc([0.1, 0.2, 0.8, 0.9], [1, 1, 0, 0]) == 0.0
    assert cc.auc([0.5, 0.5, 0.5, 0.5], [1, 0, 1, 0]) == 0.5
    assert cc.auc([0.3, 0.2], [0, 0]) is None


def test_modelo_aprende_um_sinal_e_ganha_do_sorteio():
    rng = random.Random(3)
    leads = []
    for i in range(400):
        quer = rng.random() < 0.3
        texto = 'qual o endereco da loja? vou levar o cpf' if quer else 'so olhando'
        compra = '2026-09-15' if (quer and rng.random() < 0.6) or rng.random() < 0.02 else None
        leads.append(lead_de(f'l{i}', [msg('01-09-2026 10:00:00', True, texto)], compra=compra))
    amostras = [(f, y) for f, y, _ in cc.exemplos(leads, '2026-09-05')]
    pesos = cc.treinar(amostras, epocas=150)
    assert pesos['kw_documentos'] > 0.5 and pesos['kw_visita'] > 0.5
    notas = [cc.prever(pesos, f) for f, _ in amostras]
    assert cc.auc(notas, [y for _, y in amostras]) > 0.8


def test_backtest_nao_deixa_o_treino_enxergar_o_teste():
    lead = lead_de('h', [msg('01-08-2026 10:00:00', True, 'oi')])
    with pytest.raises(AssertionError):
        cc.backtest([lead], ['2026-09-01'], '2026-09-10', horizonte=21)


def test_cortes_semanais_terminam_antes_do_teste():
    cortes = cc.cortes_semanais('2026-08-14', '2026-09-26', 21)
    assert cortes[-1] == '2026-09-05' and cortes[0] >= '2026-08-14'
    assert all(c2 > c1 for c1, c2 in zip(cortes, cortes[1:]))
