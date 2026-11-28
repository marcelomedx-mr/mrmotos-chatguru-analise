# -*- coding: utf-8 -*-
"""Avaliação do atendimento (avaliacao.py) nos pontos que a integração com o 03 e o jogo v1.1 pede: retomada de quem
estava de folga só no time (R2), roteiro do data.js em 1/0/null, informativos da semana fechada congelados e os itens do
jogo lidos da avaliação. Nomes de vendedor inventados."""

import os
from datetime import datetime, timedelta

from conftest import carregar

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
g = carregar(os.path.join(RAIZ, "gamificacao.py"), "gamificacao")
av = carregar(os.path.join(RAIZ, "avaliacao.py"), "avaliacao_integracao_teste")

A = "Bruna Costa - Consultora de Vendas MR Motos"
B = "Rafael Dias - Consultor de Vendas"
SEMANA = "2026-11-09"
TER = datetime(2026, 11, 10)


def h(dia, hora, minuto=0):
    return dia.replace(hour=hora, minute=minuto)


def L(quando, texto=""):
    return {"autor": "LEAD", "is_lead": True, "texto": texto, "tipo": "chat", "status": "Recebida",
            "criado_em": quando.strftime("%d-%m-%Y %H:%M:%S")}


def V(quando, texto="", autor=A):
    return {"autor": autor, "is_lead": False, "texto": texto, "tipo": "chat", "status": "Enviada",
            "criado_em": quando.strftime("%d-%m-%Y %H:%M:%S")}


def test_retomada_de_quem_estava_de_folga_fica_so_no_time():
    oc = {"tipo": "retomada", "chat_id": "c1", "vendedor": A, "quando": h(TER, 10), "semana": SEMANA, "resultado": "ok",
          "peso": 1, "trabalhou": False, "como": "mensagem"}
    e = av.eventos_do_jogo([oc])[0]
    assert e["resultado"] == "ok" and not e["individual"] and "folga" in e["motivo"]
    assert av.agregar([e])["vendedores"] == {} and av.agregar([e])["time"][SEMANA]["retomada"] == [1, 1]
    fora = av.eventos_do_jogo([dict(oc, tipo="retomada_fora", resultado="fora", como=None)])[0]
    assert fora["resultado"] == "time" and "folga" in fora["motivo"]
    assert av.eventos_do_jogo([dict(oc, trabalhou=True)])[0]["individual"]


def test_roteiro_do_data_js_em_1_0_e_null_vale_como_o_da_ia():
    conv = {"chat_id": "c1", "chat_name": "Cliente", "mensagens": [
        L(h(TER, 9), "Quanto está a MT-03?"), V(h(TER, 9, 5), "Oi, sou a Bruna da MR Motos. Está R$ 31.900, revisada."),
        L(h(TER, 9, 30), "Aceita troca?"), V(h(TER, 9, 35), "Aceitamos sim, traga a sua para avaliar.")]}
    painel = {"roteiro": {"se_apresentou": 1, "qualificou_pagamento": 0, "apresentou_a_moto": 1, "ofereceu_simulacao": None}}
    rpv = av.roteiro_por_vendedor(conv, painel)
    assert rpv["_fonte"] == "unico"
    assert (rpv[A]["se_apresentou"], rpv[A]["qualificou_pagamento"], rpv[A]["ofereceu_simulacao"]) == ("sim", "nao", "nao_se_aplica")
    eventos = av.eventos_roteiro("c1", rpv, av.participacao(conv), roteiro_conversa=painel["roteiro"])
    time_ = next(e for e in eventos if e["vendedor"] is None)
    assert (time_["feitos"], time_["aplicaveis"]) == (2, 3)


def _ev(tipo, vendedor, resultado, semana=SEMANA, **extra):
    return av.evento(semana, vendedor, tipo, "c1", semana + "T10:00", resultado, "motivo", 1, True, **extra)


def test_informativos_da_semana_fechada_ficam_congelados():
    eventos = [_ev("resposta", A, "ok")]
    extras = {(A, SEMANA): {"ritmo": [3, 4], "t1_p50": 6.0}}
    extras_time = {SEMANA: {"fila_noite": [1, 2], "t1_p50": 9.0}}
    estado = av.congelar({}, eventos, [SEMANA], "2026-11-16T12:30", extras=extras, extras_time=extras_time)
    reg = estado["semanas"][SEMANA]
    assert reg["informativos"] == {A: {"ritmo": [3, 4], "t1_p50": 6.0}} and reg["informativos_time"] == {"fila_noite": [1, 2], "t1_p50": 9.0}
    # rodada seguinte: a análise do jogo mudou, mas a semana fechada mostra o que ficou congelado; a aberta, o atual
    novos = {(A, SEMANA): {"ritmo": [0, 9], "t1_p50": 60.0}, (A, "2026-11-16"): {"ritmo": [1, 1]}}
    bloco = av.montar_bloco(estado, eventos, ["2026-11-16", SEMANA], "2026-11-17T10:00", extras=novos,
                            extras_time={SEMANA: {"fila_noite": [0, 5]}})
    linhas = {s["inicio"]: s for s in bloco["vendedores"][A]["semanas"]}
    assert linhas[SEMANA]["ritmo"] == [3, 4] and linhas[SEMANA]["t1_p50"] == 6.0 and linhas[SEMANA]["resposta"] == [1, 1]
    assert linhas["2026-11-16"]["ritmo"] == [1, 1]
    time_ = {s["inicio"]: s for s in bloco["time"]["semanas"]}
    assert time_[SEMANA]["fila_noite"] == [1, 2]
    # contestação aceita recalcula a pessoa e mantém os informativos congelados
    falta = _ev("resposta_fora", A, "fora")
    estado = av.congelar({}, [falta], [SEMANA], "2026-11-16T12:30", extras=extras)
    cont = {"x1": {"evento": falta["id"], "vendedor": A, "motivo": "estava com cliente na loja", "criado_em": "2026-11-17T09:00",
                   "status": "aceita"}}
    estado = av.congelar(estado, [falta], [SEMANA], "2026-11-17T12:30", cont)
    assert estado["semanas"][SEMANA]["vendedores"][A]["corrigida"] and estado["semanas"][SEMANA]["informativos"][A]["ritmo"] == [3, 4]


def test_semana_fechada_nao_ganha_informativo_ao_vivo():
    """Semana congelada sem um informativo (ex.: congelada antes de ele existir) não o ganha da análise ao vivo: a
    semana fechada só muda por contestação aceita (ou venda que chega depois)."""
    eventos = [_ev("resposta", A, "ok")]
    estado = av.congelar({}, eventos, [SEMANA], "2026-11-16T12:30", extras={(A, SEMANA): {"ritmo": [3, 4]}})
    novos = {(A, SEMANA): {"ritmo": [0, 9], "t1_p50": 60.0, "dias_limpos": 5}, (A, "2026-11-16"): {"t1_p50": 7.0}}
    bloco = av.montar_bloco(estado, eventos, ["2026-11-16", SEMANA], "2026-11-17T10:00", extras=novos,
                            extras_time={SEMANA: {"fila_noite": [0, 5]}, "2026-11-16": {"fila_noite": [1, 3]}})
    linhas = {s["inicio"]: s for s in bloco["vendedores"][A]["semanas"]}
    assert linhas[SEMANA]["ritmo"] == [3, 4] and "t1_p50" not in linhas[SEMANA] and "dias_limpos" not in linhas[SEMANA]
    assert linhas["2026-11-16"]["t1_p50"] == 7.0   # a semana aberta segue com o ao vivo
    time_ = {s["inicio"]: s for s in bloco["time"]["semanas"]}
    assert "fila_noite" not in time_[SEMANA] and time_["2026-11-16"]["fila_noite"] == [1, 3]


def test_conversa_excluida_sai_da_memoria_congelada():
    """LGPD (exclusão a pedido do titular): a conversa que saiu da base perde o chat_id nos eventos congelados; os
    números da semana ficam (são agregados) e o id do evento também (a contestação continua achando o evento)."""
    eventos = [_ev("resposta", A, "ok"), av.evento(SEMANA, A, "assistencia", "c2", SEMANA, "ok", "atendeu", 1, True),
               av.evento(SEMANA, None, "roteiro", "c2", SEMANA + "T11:00", "time", "checklist", 1, False,
                         itens={"se_apresentou": "sim"})]
    estado = av.congelar({}, eventos, [SEMANA], "2026-11-16T12:30")
    limpo = av.esquecer_conversas(estado, {"c1"})
    reg = limpo["semanas"][SEMANA]
    assert "c2" not in str(reg) and reg["vendedores"] == estado["semanas"][SEMANA]["vendedores"]
    assert [e["chat_id"] for e in reg["eventos"]] == ["c1", None] and reg["eventos"][1]["id"] == eventos[1]["id"]
    assert av.esquecer_conversas(estado, {"c1", "c2"}) == estado


def test_mensagens_calculadas_uma_vez_dao_o_mesmo_resultado():
    """O 03 lê as mensagens de cada conversa uma vez e passa para a participação e o checklist (era 3 vezes)."""
    conv = {"chat_id": "c1", "chat_name": "Cliente", "mensagens": [
        L(h(TER, 9), "Quanto está a MT-03?"), V(h(TER, 9, 5), "Está R$ 31.900, revisada."),
        L(h(TER, 9, 30), "Faz em quantas vezes?"), V(h(TER, 10), "Em até 48x, quer simular?", autor=B)]}
    cls = {"roteiro": {"apresentou_a_moto": "sim", "ofereceu_simulacao": "sim", "se_apresentou": "nao"}}
    msgs = av._mensagens(conv, frozenset(), None)
    part = av.participacao(conv)
    assert av.participacao(conv, msgs=msgs) == part
    assert av.roteiro_por_vendedor(conv, cls, part, msgs=msgs) == av.roteiro_por_vendedor(conv, cls, part)


def test_data_do_chatguru_lida_rapido_e_igual():
    assert g._dt("05-11-2026 10:12:33") == datetime(2026, 11, 5, 10, 12, 33)
    assert g._dt("31-02-2026 10:00:00") is None and g._dt("05/11/2026 10:12") == datetime(2026, 11, 5, 10, 12)
    assert g._dt("2026-11-05T10:12") == datetime(2026, 11, 5, 10, 12) and g._dt("") is None


def test_calcular_devolve_as_mensagens_prontas_e_a_atividade_para_reaproveitar():
    conv = {"chat_id": "c1", "chat_name": "Cliente", "mensagens": [L(h(TER, 9), "Oi"), V(h(TER, 9, 5), "Está R$ 31.900.")]}
    contexto = {}
    ref = h(TER, 12).isoformat()
    g.calcular([conv], {"c1": {"tipo_negocio": "compra"}}, {"logins": None}, {}, {}, {"data_referencia_iso": ref},
               h(TER, 12, 5), contexto=contexto)
    assert contexto["prontas"] == g.mensagens_prontas([conv]) and contexto["atividade"] == g.dias_trabalhados([conv])


def test_itens_do_jogo_saem_da_avaliacao():
    oc = [{"tipo": "resposta", "chat_id": "c1", "vendedor": A, "quando": h(TER, 10), "semana": SEMANA, "resultado": "ok",
           "peso": 1, "trabalhou": True},
          {"tipo": "resposta_fora", "chat_id": "c2", "vendedor": A, "quando": h(TER, 11), "semana": SEMANA,
           "resultado": "fora", "peso": 0.5, "trabalhou": True},
          {"tipo": "retomada", "chat_id": "c3", "vendedor": B, "quando": h(TER, 12), "semana": SEMANA, "resultado": "ok",
           "peso": 1, "trabalhou": True, "como": "mensagem"}]
    itens = av.itens_do_jogo(av.eventos_do_jogo(oc))
    assert itens[(SEMANA, A)] == {"resposta": [1, 1.5], "retomada": [0, 0]}
    assert itens[(SEMANA, B)]["retomada"] == [1, 1]
