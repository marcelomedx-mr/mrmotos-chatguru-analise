# -*- coding: utf-8 -*-
"""Regras de texto do 03 (estágio do funil e financiamento) nas conversas que ainda não têm a classificação da IA
(sem chave, IA falhou, lote na fila, SellFlux nos 30 min de espera). Revisão de 2026-11-08: palavras soltas que
casavam frases comuns e mudavam o estágio ou o financiamento. Textos sintéticos, sem dado de cliente."""

import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, 'tests'))
from sintetico import _modulo  # noqa: E402

regras = _modulo(BASE, '03_analisar_conversas.py')


def _conv(lead, vendedor):
    return {
        'texto_completo': f'{lead} {vendedor}',
        'texto_lead': lead,
        'texto_vendedor': vendedor,
        'metricas': {'tem_resposta_vendedor': True, 'apenas_template': False, 'interacao_real': True,
                     'total_mensagens': 3},
        'tags': {},
    }


def _financiamento(texto, vendedor=''):
    return regras.analyze_financing({'texto_completo': texto, 'texto_vendedor': vendedor})


# ── Financiamento ────────────────────────────────────────────

def test_cartao_de_credito_e_cartao_e_nao_financiamento():
    r = _financiamento('pago no cartão de crédito')
    assert r['forma_pagamento'] == 'Cartão' and r['tentou_financiamento'] is False
    r = _financiamento('da pra passar no cartao de credito?')
    assert r['forma_pagamento'] == 'Cartão' and r['tentou_financiamento'] is False


def test_credito_fora_do_cartao_continua_financiamento():
    r = _financiamento('quero ver o crédito para financiar')
    assert r['tentou_financiamento'] is True and r['forma_pagamento'] == 'Financiamento'
    # cartão de crédito junto com pedido de financiamento: vale o financiamento
    r = _financiamento('tenho cartão de crédito mas prefiro dar entrada e parcelar')
    assert r['tentou_financiamento'] is True and r['forma_pagamento'] == 'Financiamento'


def test_aguardando_aprovacao_nao_e_aprovado():
    vendedor = 'seu cadastro está em análise, aguardando aprovação'
    r = _financiamento(f'quero financiar. {vendedor}', vendedor)
    assert r['tentou_financiamento'] is True and r['aprovado'] is None


def test_passou_o_endereco_nao_e_aprovado():
    vendedor = 'passou o endereço da loja? estamos na avenida principal'
    r = _financiamento(f'meu cpf é o do cadastro. {vendedor}', vendedor)
    assert r['tentou_financiamento'] is True and r['aprovado'] is None


def test_aprovado_e_reprovado_continuam_reconhecidos():
    vendedor = 'boa notícia, o financiamento foi aprovado'
    assert _financiamento(f'quero financiar. {vendedor}', vendedor)['aprovado'] is True
    vendedor = 'a financeira aprovou o seu cadastro'
    assert _financiamento(f'simulação feita. {vendedor}', vendedor)['aprovado'] is True
    vendedor = 'infelizmente não aprovado pela financeira'
    r = _financiamento(f'quero financiar. {vendedor}', vendedor)
    assert r['aprovado'] is False and r['motivo_reprovacao']


# ── Estágio do funil ─────────────────────────────────────────

def test_pergunta_sobre_nota_fiscal_nao_e_fechamento():
    assert regras.classify_funnel_stage(_conv('a moto tem nota fiscal?', 'bom dia! sim')) != 'fechamento'
    assert regras.classify_funnel_stage(_conv('tem nota?', 'todas as motos têm nota fiscal')) != 'fechamento'


def test_nota_emitida_continua_fechamento():
    assert regras.classify_funnel_stage(_conv('ok, obrigado', 'nf emitida, pode vir buscar')) == 'fechamento'
    assert regras.classify_funnel_stage(_conv('ok, obrigado', 'emiti a nota hoje cedo')) == 'fechamento'


def test_fica_sem_valor_nao_e_proposta():
    assert regras.classify_funnel_stage(_conv('onde vocês ficam?', 'a loja fica na av. principal')) != 'proposta'
    assert regras.classify_funnel_stage(_conv('posso ir amanhã?', 'fica à vontade para passar aqui')) != 'proposta'
    assert regras.classify_funnel_stage(_conv('ela está revisada?', 'vou verificar com a oficina')) != 'proposta'


def test_fica_com_valor_continua_proposta():
    assert regras.classify_funnel_stage(_conv('quanto ela sai?', 'ela fica 17.900 à vista')) == 'proposta'
    assert regras.classify_funnel_stage(_conv('quanto ela sai?', 'fica R$ 17.900')) == 'proposta'
    assert regras.classify_funnel_stage(_conv('quanto ela sai?', 'ficaria em 18.500')) == 'proposta'
