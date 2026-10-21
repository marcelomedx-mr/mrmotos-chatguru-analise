"""Melhor hora de retomar (2026-10-21): toques de follow-up medidos nas mensagens, sem dado pessoal.

Toque de follow-up = o primeiro recado do vendedor num dia novo, com o cliente calado desde a última resposta do
vendedor (a resposta ao cliente é o 1º toque e não entra). Respondeu = o cliente escreveu em até 48 h; comprou =
compra em até 21 dias depois do toque."""

import os
from datetime import datetime

from conftest import carregar

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
m = carregar(os.path.join(RAIZ, 'scripts', 'cadencia_retomada.py'))


def d(dia, hora, minuto=0):
    return datetime(2026, 9, dia, hora, minuto)


def cliente(quando):
    return (quando, True, 'text', '')


def vendedor(quando, tipo='text'):
    return (quando, False, tipo, '')


def test_toques_de_follow_up_e_resultado():
    msgs = [
        cliente(d(1, 10)), vendedor(d(1, 10, 30)),            # resposta ao cliente: 1º toque, não entra
        vendedor(d(1, 18)),                                    # mesmo dia: não é toque novo
        vendedor(d(2, 11)),                                    # 2º toque, 1 dia depois
        cliente(d(2, 15)), vendedor(d(2, 15, 10)),            # respondeu; nova resposta do vendedor
        vendedor(d(5, 9)),                                     # 2º toque, 3 dias depois, sem resposta
        vendedor(d(12, 16), tipo='mensagem automática'),       # 3º toque, 7 dias depois (automático)
    ]
    toques = m.toques_da_conversa(msgs, compra='2026-09-20')
    assert [(t['toque'], t['intervalo'], t['hora'], t['respondeu']) for t in toques] == [
        (2, 1, 11, True), (2, 3, 9, False), (3, 7, 16, False)]
    assert [t['comprou'] for t in toques] == [True, True, True], 'compra em até 21 dias depois de cada toque'
    assert toques[2]['automatica'] is True and toques[0]['automatica'] is False
    assert toques[0]['dia_semana'] == 2, '02/09/2026 é quarta-feira (0 = segunda)'


def test_resposta_depois_de_48_horas_nao_conta():
    msgs = [cliente(d(1, 9)), vendedor(d(1, 9, 5)), vendedor(d(2, 12)), cliente(d(4, 13))]
    assert [t['respondeu'] for t in m.toques_da_conversa(msgs)] == [False]
    msgs = [cliente(d(1, 9)), vendedor(d(1, 9, 5)), vendedor(d(2, 12)), cliente(d(4, 11))]
    assert [t['respondeu'] for t in m.toques_da_conversa(msgs)] == [True], '47 h ainda conta'


def test_sem_resposta_do_vendedor_nao_ha_follow_up():
    assert m.toques_da_conversa([cliente(d(1, 9)), cliente(d(3, 9))]) == []
    assert m.toques_da_conversa([]) == []
    compra_longe = m.toques_da_conversa([cliente(d(1, 9)), vendedor(d(1, 9, 5)), vendedor(d(2, 12))], compra='2026-09-30')
    assert compra_longe[0]['comprou'] is False, '28 dias depois do toque: fora dos 21'


def test_faixas_e_agregado():
    assert m.faixa_intervalo(1) == '1' and m.faixa_intervalo(4) == '3-4' and m.faixa_intervalo(7) == '5-7'
    assert m.faixa_intervalo(15) == '15+'
    assert m.faixa_hora(9) == '08-10' and m.faixa_hora(17) == '16-18' and m.faixa_hora(22) == 'fora' and m.faixa_hora(6) == 'fora'
    toques = [{'toque': 2, 'intervalo': 1, 'hora': 10, 'dia_semana': 0, 'respondeu': r, 'comprou': False, 'automatica': False}
              for r in (True, True, False, False)]
    tab = m.agregar(toques)
    assert tab['intervalo']['1'] == {'n': 4, 'respostas': 2, 'taxa': 0.5, 'compras': 0, 'minimo': round(m.wilson(2, 4), 3)}
    assert tab['hora']['10-12']['n'] == 4
    assert tab['toque']['2']['n'] == 4
    assert tab['total'] == {'toques': 4, 'respostas': 2, 'compras': 0}


def test_wilson_e_recomendacao_so_com_amostra_suficiente():
    assert m.wilson(0, 0) == 0
    assert abs(m.wilson(50, 100) - 0.404) < 0.001
    linhas = {'08-10': {'n': 40, 'respostas': 20}, '10-12': {'n': 200, 'respostas': 90}, '18-21': {'n': 5, 'respostas': 5}}
    # 18-21 tem 100%, mas só 5 casos; 08-10 tem taxa maior que 10-12, mas o piso (Wilson) de 10-12 é mais alto
    assert m.recomendar(linhas, minimo=30) == '10-12'
    assert m.recomendar({'08-10': {'n': 10, 'respostas': 9}}, minimo=30) is None


def test_so_recomenda_quando_o_piso_supera_a_media():
    # Com a média geral em 40%, 10-12 (45% em 200, piso 38%) não é diferença confiável; 120 de 200 (piso 53%) é
    linhas = {'08-10': {'n': 40, 'respostas': 20}, '10-12': {'n': 200, 'respostas': 90}}
    assert m.recomendar(linhas, minimo=30, referencia=0.40) is None
    linhas['10-12']['respostas'] = 120
    assert m.recomendar(linhas, minimo=30, referencia=0.40) == '10-12'
    msgs = [(datetime(2026, 9, 1, 9), True, 'text', ''), (datetime(2026, 9, 1, 9, 5), False, 'text', ''),
            (datetime(2026, 9, 2, 12), False, 'text', '')]
    tab = m.analisar([{'msgs': msgs, 'compra': None}])
    assert tab['recomendacao'] == {'hora': None, 'intervalo': None, 'dia_semana': None}, 'um toque só: sem recomendação'
    assert tab['total']['toques'] == 1
