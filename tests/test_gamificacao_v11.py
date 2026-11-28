# -*- coding: utf-8 -*-
"""Jogo do atendimento v1.1 (spec 018, seção 6): meta do time em catraca, etapas por data, dia limpo com o esquecido
contado uma vez, tolerância e coringa, conquistas "5 em 2 semanas" e "10 em 4", evolução pela mediana, desafio com
semana de folga, prêmio proporcional, R2 na retomada, itens lidos da avaliação, aviso só no horário e o roteiro 1/0 do
data.js. Conversas montadas à mão, com nomes de vendedor inventados."""

import json
import os
from datetime import datetime, timedelta

import pytest

from conftest import carregar

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
g = carregar(os.path.join(RAIZ, "gamificacao.py"), "gamificacao_v11_teste")

A = "Bruna Costa - Consultora de Vendas MR Motos"
B = "Rafael Dias - Consultor de Vendas"
IA = "Marcelo - Análise de Chats por IA"
SEG = datetime(2026, 11, 9)          # seg 09/11 a sáb 14/11, sem feriado
TER, QUA, QUI, SEX, SAB = (SEG + timedelta(days=k) for k in range(1, 6))
CONFIG = {"inicio_piloto": "2026-11-09", "feriados": ["2026-11-20"], "semanas_atipicas": []}


def h(dia, hora, minuto=0):
    return dia.replace(hour=hora, minute=minuto)


def L(quando, texto=""):
    return {"autor": "LEAD", "is_lead": True, "texto": texto, "tipo": "chat", "status": "Recebida",
            "criado_em": quando.strftime("%d-%m-%Y %H:%M:%S")}


def V(quando, texto="", autor=A, tipo="chat"):
    return {"autor": autor, "is_lead": False, "texto": texto, "tipo": tipo, "status": "Enviada",
            "criado_em": quando.strftime("%d-%m-%Y %H:%M:%S")}


def conv(cid, *msgs):
    return {"chat_id": cid, "chat_name": "Cliente Teste", "mensagens": list(msgs)}


def aquecimento(*vendedores):
    msgs = []
    for d in [SEG - timedelta(days=7) + timedelta(days=k) for k in range(13) if k % 7 != 6]:
        msgs.append(L(h(d, 8, 1), "Bom dia, a moto ainda está disponível?"))
        for v in vendedores:
            msgs.append(V(h(d, 8, 2), "Está sim, a CB 500 2021 sai por R$ 38.900 à vista.", autor=v))
    return conv("aquecimento", *msgs)


def rodar(convs, registros=None, ref=None, agora=None, config=None, estado=None, **kw):
    resultados = {c["chat_id"]: {"tipo_negocio": "compra", "prioridade": "alta"} for c in convs}
    resultados["aquecimento"] = {"tipo_negocio": "outro"}
    ref = ref or h(SAB, 11, 59)
    referencia = {"data_referencia_iso": ref.isoformat(), "chatguru_ate": ref.isoformat(), **kw.pop("meta", {})}
    return g.calcular(convs, resultados, {"logins": None, **(registros or {})}, estado or {},
                      CONFIG if config is None else config, referencia, agora or ref + timedelta(minutes=1), **kw)


def linha(bloco, vendedor, inicio=SEG):
    return next(s for s in bloco["analise"][vendedor]["semanas"] if s["inicio"] == inicio.date().isoformat())


# ── meta do time em catraca ─────────────────────────────────────────────────────────────────────────────────────

def _semanas(*batidas, inicio="2026-11-02"):
    s = datetime.fromisoformat(inicio).date()
    return {(s + timedelta(days=7 * k)).isoformat(): {"time": {"meta_batida": b}} for k, b in enumerate(batidas)}


def test_meta_do_time_parte_da_calibracao_e_so_sobe_depois_de_batida_em_2_de_3():
    cfg = {"inicio_piloto": "2026-11-02", "etapas": [], "semanas_atipicas": []}
    assert g.meta_do_time("2026-11-02", {}, cfg) == 0.30                       # partida = mediana/p75 das 12 semanas
    assert g.meta_do_time("2026-11-16", _semanas(True, True), cfg) == 0.32     # batida 2 seguidas: sobe 2 pp
    assert g.meta_do_time("2026-11-16", _semanas(True, False), cfg) == 0.30    # 1 de 2: parada
    assert g.meta_do_time("2026-11-23", _semanas(True, False, True), cfg) == 0.32
    # errou 2 seguidas: fica parada e nunca desce
    assert g.meta_do_time("2026-11-30", _semanas(True, True, False, False), cfg) == 0.32
    # nível novo precisa ser batido de novo: a 3ª batida seguida não sobe outra vez sozinha
    assert g.meta_do_time("2026-11-23", _semanas(True, True, True), cfg) == 0.32
    assert g.meta_do_time("2026-11-30", _semanas(True, True, True, True), cfg) == 0.34
    assert g.meta_do_time("2026-11-30", _semanas(True, True, True, True), {**cfg, "meta_time_no_prazo": 0.5}) == 0.5


def test_semana_atipica_nao_mexe_na_meta():
    cfg = {"inicio_piloto": "2026-11-02", "etapas": [], "semanas_atipicas": []}
    hist = _semanas(True, False, False, True, True)   # 02/11 a 30/11
    assert g.meta_do_time("2026-12-07", hist, cfg) == 0.32
    assert g.meta_do_time("2026-12-07", hist, {**cfg, "semanas_atipicas": ["2026-11-23"]}) == 0.30


def test_meta_do_bloco_e_semana_fechada_guardam_alvo_e_atipica():
    seg2 = SEG + timedelta(days=7)
    convs = [aquecimento(A), conv("x", L(h(TER, 10), "Quanto está a MT-03?"), V(h(TER, 10, 5), "Está R$ 31.900."))]
    cfg = {**CONFIG, "semanas_atipicas": ["2026-11-09"]}
    bloco, estado, _ = rodar(convs, ref=h(seg2, 9), agora=h(seg2, 12, 10), config=cfg)
    fechada = estado["semanas"]["2026-11-09"]["time"]
    assert fechada["alvo"] == 0.30 and fechada["meta_batida"] and fechada["atipica"]
    assert bloco["time"]["meta"]["alvo"] == 0.30 and bloco["time"]["meta"]["ligada"]   # atípica: não subiu


# ── etapas ──────────────────────────────────────────────────────────────────────────────────────────────────────

def test_etapas_por_numero_de_semanas_ou_data():
    cfg = g._config({"inicio_piloto": "2026-11-23"})
    etapas = g.etapas_do_piloto(cfg)
    assert [(q.isoformat(), sorted(p)) for q, p in etapas] == [
        ("2026-11-23", ["dias_limpos", "meta_time", "resposta"]), ("2026-12-07", ["retomada"]),
        ("2026-12-14", ["desafio"]), ("2026-12-21", ["evolucao"])]
    assert g.ligadas_em(datetime(2026, 11, 16).date(), etapas) == set()
    assert g.ligadas_em(datetime(2026, 12, 7).date(), etapas) == {"resposta", "meta_time", "dias_limpos", "retomada"}
    por_data = g.etapas_do_piloto(g._config({"etapas": [{"semana": "2026-11-11", "liga": ["retomada", "inventada"]}]}))
    assert [(q.isoformat(), p) for q, p in por_data] == [("2026-11-09", {"retomada"})]
    tudo = g.etapas_do_piloto(g._config({"inicio_piloto": "2026-11-23", "etapas": []}))
    assert tudo == [(datetime(2026, 11, 23).date(), set(g.ETAPAS))]


def test_peca_nao_ligada_mostra_a_taxa_sem_estrela():
    # retomada liga na semana 2: na semana 09/11 (semana 0) o item aparece cinza, sem estrela e fora das possíveis
    antes = {s: {"vendedores": {A: {"itens": {"resposta": [4, 6], "retomada": [3, 6]}}}}
             for s in ("2026-10-19", "2026-10-26", "2026-11-02")}
    bloco, _, _ = rodar([aquecimento(A)], estado={"semanas": antes})
    itens = bloco["vendedores"][A]["semana"]["itens"]
    assert itens["resposta"]["ligado"] and itens["resposta"]["estrelas"] == 3
    assert not itens["retomada"]["ligado"] and itens["retomada"]["estrelas"] == 0 and itens["retomada"]["taxa"] == 0.5
    assert "proxima" not in itens["retomada"]
    assert bloco["vendedores"][A]["semana"]["possiveis"] == 3 and bloco["etapas"]["ligadas"] == ["dias_limpos", "meta_time", "resposta"]


# ── dia limpo ───────────────────────────────────────────────────────────────────────────────────────────────────

def _esperando_desde_quarta():
    """Cliente pergunta na quarta às 10h e só é respondido no sábado: passa de 4 h úteis na quarta às 14h."""
    return conv("esq", L(h(TER, 9), "Quero a MT-03"), V(h(TER, 9, 5), "Está R$ 31.900."),
                L(h(QUA, 10), "Aceita a minha na troca?"), V(h(SAB, 9), "Aceito sim, traga para avaliar."))


def test_cliente_esquecido_conta_uma_vez_no_dia_em_que_passa_de_4h():
    cfg = {**CONFIG, "dia_limpo_tolerancia": 0, "coringa_semana": 0}
    _, estado, _ = rodar([aquecimento(A), _esperando_desde_quarta()], config=cfg, ref=h(SAB, 12), agora=h(SAB, 12, 5))
    dias = {d: v.get(A) for d, v in estado["dias"].items()}
    assert [dias[d] for d in ("2026-11-10", "2026-11-11", "2026-11-12", "2026-11-13")] == ["limpo", "esquecido", "limpo", "limpo"]
    # a recontagem do v1 (a mesma espera em todo fechamento) continua possível pela configuração
    _, estado, _ = rodar([aquecimento(A), _esperando_desde_quarta()], config={**cfg, "esquecido_uma_vez": False},
                         ref=h(SAB, 12), agora=h(SAB, 12, 5))
    assert [estado["dias"][d][A] for d in ("2026-11-11", "2026-11-12", "2026-11-13")] == ["esquecido"] * 3


def test_tolerancia_padrao_e_coringa_salvam_a_sequencia():
    segundo = conv("esq2", L(h(TER, 9), "Tem XRE?"), V(h(TER, 9, 5), "Tem sim, R$ 23.900."),
                   L(h(SEX, 9), "Faz por quanto à vista?"))
    convs = [aquecimento(A), _esperando_desde_quarta(), segundo]
    # padrão: tolerância 2, nenhum dia esquecido
    _, estado, _ = rodar(convs, ref=h(SAB, 12), agora=h(SAB, 12, 5))
    assert {estado["dias"][d][A] for d in estado["dias"]} == {"limpo"}
    # tolerância 0 com 1 coringa: a quarta vira coringa (a sequência segue) e a sexta, esquecido
    bloco, estado, _ = rodar(convs, config={**CONFIG, "dia_limpo_tolerancia": 0}, ref=h(SAB, 12), agora=h(SAB, 12, 5))
    assert estado["dias"]["2026-11-11"][A] == "coringa" and estado["dias"]["2026-11-13"][A] == "esquecido"
    assert estado["sequencias"][A]["atual"] == 1 and estado["sequencias"][A]["recorde"] == 4   # seg, ter, qua (coringa), qui
    assert linha(bloco, A)["dias_coringa"] == 1 and linha(bloco, A)["esquecidos"] == 2
    assert linha(bloco, A)["dias_por_esquecidos"] == {"0": 4, "1": 2, "2": 0, "3+": 0}


def test_volta_ao_dia_limpo_e_destacada():
    cfg = {**CONFIG, "dia_limpo_tolerancia": 0, "coringa_semana": 0}
    bloco, estado, _ = rodar([aquecimento(A), _esperando_desde_quarta()], config=cfg, ref=h(QUI, 18, 30), agora=h(QUI, 18, 35))
    assert estado["sequencias"][A]["voltou"] and bloco["vendedores"][A]["sequencia"]["voltou"]
    assert bloco["vendedores"][A]["sequencia"]["dias"] == 1


def test_conquista_10_dias_limpos_em_4_semanas():
    dias_antes = {(SEG - timedelta(days=7) + timedelta(days=k)).date().isoformat(): {A: "limpo"} for k in range(6)}
    cfg = {**CONFIG, "inicio_piloto": "2026-11-02"}
    _, estado, _ = rodar([aquecimento(A)], config=cfg, estado={"dias": dias_antes}, ref=h(SAB, 12), agora=h(SAB, 12, 5))
    ganhas = {(c["id"], c["semana"]) for c in estado["conquistas"] if c["vendedor"] == A}
    assert ("limpos_10_em_4", "2026-11-09") in ganhas and ("limpos_5_em_2", "2026-11-02") in ganhas
    assert ("limpos_10_em_4", "2026-11-02") not in ganhas


# ── evolução ────────────────────────────────────────────────────────────────────────────────────────────────────

def test_quem_esta_no_ouro_ganha_a_evolucao_por_se_manter():
    cfg = {**CONFIG, "inicio_piloto": "2026-10-12", "etapas": [{"semana": 0, "liga": ["resposta", "evolucao"]}]}
    semanas = {s: {"vendedores": {A: {"itens": {"resposta": [6, 10]}}}}
               for s in ("2026-10-12", "2026-10-19", "2026-10-26", "2026-11-02", "2026-11-09")}
    seg2 = SEG + timedelta(days=7)
    bloco, _, _ = rodar([aquecimento(A)], estado={"semanas": semanas}, ref=h(seg2, 13), agora=h(seg2, 13), config=cfg)
    item = bloco["vendedores"][A]["semana"]["itens"]["resposta"]
    assert item["estrelas"] == 3 and item["evolucao"]
    # sem a etapa da evolução, nada
    bloco, _, _ = rodar([aquecimento(A)], estado={"semanas": semanas}, ref=h(seg2, 13), agora=h(seg2, 13),
                        config={**cfg, "etapas": [{"semana": 0, "liga": ["resposta"]}]})
    assert not bloco["vendedores"][A]["semana"]["itens"]["resposta"]["evolucao"]


# ── desafio ─────────────────────────────────────────────────────────────────────────────────────────────────────

def test_desafio_gira_e_tem_uma_semana_de_folga_a_cada_4():
    cfg = {**CONFIG, "inicio_piloto": "2026-11-02", "etapas": [{"semana": 0, "liga": ["desafio"]}],
           "desafios": [{"id": "fila_manha", "alvo": 0.4}, {"id": "sumidos"}]}
    vistos = []
    for k in range(7):
        sab = SAB + timedelta(days=7 * (k - 1))
        bloco, _, _ = rodar([aquecimento(A)], config=cfg, ref=h(sab, 11, 59))
        dz = bloco["time"]["desafio"]
        vistos.append((dz["id"], dz["alvo"]) if dz else None)
    # 02/11 fila, 09/11 sumidos, 16/11 fila, 23/11 sumidos, 30/11 sem desafio, 07/12 fila, 14/12 sumidos
    assert vistos == [("fila_manha", 0.4), ("sumidos", 0.08), ("fila_manha", 0.4), ("sumidos", 0.08), None,
                      ("fila_manha", 0.4), ("sumidos", 0.08)]


def test_alvo_do_desafio_e_a_mediana_do_time_mais_5_pontos():
    # fila da noite do time na semana de 02/11: 1 de 2 (50%) → alvo da semana de 09/11 = 55%
    convs = [aquecimento(A),
             conv("n1", L(h(SEG - timedelta(days=7), 7), "Tem CB 650R?"), V(h(SEG - timedelta(days=7), 8, 30), "Temos, R$ 49.900.")),
             conv("n2", L(h(SEG - timedelta(days=7), 7, 10), "Tem CB 650R?"), V(h(SEG - timedelta(days=7), 9, 30), "Temos, R$ 49.900."))]
    cfg = {**CONFIG, "inicio_piloto": "2026-11-09", "etapas": [{"semana": 0, "liga": ["desafio"]}], "desafios": ["fila_manha"]}
    bloco, _, _ = rodar(convs, config=cfg)
    assert bloco["time"]["desafio"]["id"] == "fila_manha" and bloco["time"]["desafio"]["alvo"] == 0.55


# ── prêmio, R2, R4 e itens da avaliação ─────────────────────────────────────────────────────────────────────────

def test_premio_proporcional_aos_dias_trabalhados():
    folgas = {"folgas": {A: ["2026-11-11", "2026-11-12"]}}
    semana = rodar([aquecimento(A)], registros=folgas)[0]["vendedores"][A]["semana"]
    assert semana["dias_trabalhados"] == 4 and semana["recebe_premio"] and semana["premio_parte"] == 0.67
    semana = rodar([aquecimento(A)], registros=folgas, config={**CONFIG, "premio_proporcional": False})[0]["vendedores"][A]["semana"]
    assert semana["recebe_premio"] and semana["premio_parte"] is None


def _sumico(cid, autor=A):
    return conv(cid, L(h(TER, 9), "Quero a MT-03"), V(h(TER, 9, 5), "Está R$ 31.900.", autor=autor),
                L(h(TER, 10), "Vou pensar no valor"), V(h(TER, 10, 5), "Combinado, ela está revisada e com garantia.", autor=autor))


def test_retomada_do_responsavel_de_folga_fica_com_o_time():
    cfg = {**CONFIG, "etapas": []}
    ocorrencias = []
    bloco, _, _ = rodar([aquecimento(A), _sumico("s")], config=cfg, registros={"folgas": {A: ["2026-11-10"]}},
                        anotar=ocorrencias.append)
    assert linha(bloco, A)["retomada"] == [0, 0]
    assert bloco["analise_time"][0]["inicio"] == "2026-11-09" and bloco["analise_time"][0]["retomada"] == [0, 1]
    assert [(o["tipo"], o["trabalhou"]) for o in ocorrencias if o["chat_id"] == "s" and o["tipo"].startswith("retomada")] == [("retomada_fora", False)]
    sem_folga, _, _ = rodar([aquecimento(A), _sumico("s")], config=cfg)
    assert linha(sem_folga, A)["retomada"] == [0, 1]


def test_retomada_de_quem_esta_fora_do_jogo_conta_so_no_time():
    bloco, _, _ = rodar([aquecimento(A, IA), _sumico("s", autor=IA)], config={**CONFIG, "etapas": []})
    assert IA not in bloco["analise"] and bloco["analise_time"][0]["retomada"] == [0, 1]


def test_itens_recebem_as_mesmas_ocorrencias_que_anotar():
    """Bug achado na prova com os dados reais (08/11): com só `itens` (como o 03 chama), o jogo não passava os clientes
    abandonados (vez do cliente sem resposta por mais de 1 dia útil) e a avaliação mostrava 0 em todas as semanas."""
    abandonado = conv("ab", L(h(SEG, 9), "Quero a MT-03"), V(h(SEG, 9, 5), "Está R$ 31.900."),
                      L(h(SEG, 10), "Aceita a minha na troca?"), V(h(QUI, 9), "Aceito sim, traga para avaliar."))
    convs = [aquecimento(A), abandonado, _sumico("s")]
    anotadas, recebidas = [], []
    rodar(convs, anotar=anotadas.append)
    rodar(convs, itens=lambda ocs: recebidas.extend(ocs))
    assert any(o["tipo"] == "abandonado" for o in anotadas)
    assert recebidas == anotadas


def test_estrelas_usam_os_itens_da_avaliacao():
    recebidas = []

    def itens(ocorrencias):
        recebidas.extend(ocorrencias)
        return {("2026-11-09", A): {"resposta": [9, 10], "retomada": [0, 0]}}
    convs = [aquecimento(A), conv("x", L(h(TER, 10), "Quanto está a MT-03?"), V(h(TER, 10, 5), "Está R$ 31.900."))]
    bloco, _, _ = rodar(convs, itens=itens)
    item = bloco["vendedores"][A]["semana"]["itens"]["resposta"]
    assert item["semana"] == [9.0, 10.0] and item["estrelas"] == 3 and linha(bloco, A)["resposta"] == [9.0, 10.0]
    assert any(o["tipo"] == "resposta" and o["chat_id"] == "x" for o in recebidas)
    # sem a função (ou devolvendo None), valem os contadores do jogo
    assert linha(rodar(convs)[0], A)["resposta"] == [1.0, 1.0]
    assert linha(rodar(convs, itens=lambda oc: None)[0], A)["resposta"] == [1.0, 1.0]


# ── avisos, roteiro e Instagram ─────────────────────────────────────────────────────────────────────────────────

def test_aviso_de_risco_so_com_a_loja_aberta_e_para_quem_trabalha_hoje():
    c = conv("risco", L(h(TER, 9), "Quero a MT-03"), V(h(TER, 9, 5), "Está R$ 31.900."), L(h(QUI, 13), "Aceita cartão?"))
    assert rodar([aquecimento(A), c], ref=h(QUI, 13, 5), agora=h(QUI, 16))[2]
    assert not rodar([aquecimento(A), c], ref=h(QUI, 13, 5), agora=h(QUI, 18, 30))[2]   # loja fechada
    assert not rodar([aquecimento(A), c], ref=h(QUI, 13, 5), agora=h(QUI, 16), registros={"folgas": {A: ["2026-11-12"]}})[2]


def test_roteiro_do_data_js_em_1_0_e_null():
    res = {"roteiro": {"se_apresentou": 1, "qualificou_pagamento": 0, "apresentou_a_moto": None, "convidou_visita": 1}}
    assert g.roteiro_essencial(res) == pytest.approx(2 / 3) and g.proximo_passo(res) is True
    assert g.roteiro_normal({"a": True, "b": "sim", "c": [1], "d": 0.0}) == {"a": "sim", "b": "sim", "c": "nao_se_aplica", "d": "nao"}


def test_instagram_fora_do_jogo_pela_configuracao():
    bloco, _, _ = rodar([aquecimento(A)], config={**CONFIG, "medir_instagram": False}, meta={"instagram_medido": True})
    assert bloco["instagram_medido"] is False
    assert rodar([aquecimento(A)], meta={"instagram_medido": True})[0]["instagram_medido"] is True


def test_carteira_do_jogo_recebe_as_etapas_e_nao_a_analise_do_time():
    bloco = rodar([aquecimento(A, B)])[0]
    carteira = g.bloco_da_carteira(bloco, A)
    assert carteira["etapas"] == bloco["etapas"] and "analise_time" not in carteira and "analise" not in carteira


def test_padroes_da_calibracao_e_configuracao_por_arquivo():
    cfg = g._config({})
    assert cfg["faixas"] == {"resposta": [0.25, 0.35, 0.45], "retomada": [0.05, 0.10, 0.20]}
    assert cfg["dia_limpo_tolerancia"] == 2 and cfg["coringa_semana"] == 1 and cfg["premio_proporcional"]
    assert "Equipe (app do Instagram)" in cfg["fora_do_jogo"]
    assert g._config({"tolerancia": 1})["dia_limpo_tolerancia"] == 1
    assert g._config({"tolerancia": 1, "dia_limpo_tolerancia": 3})["dia_limpo_tolerancia"] == 3
    assert g._config({"faixas": {"resposta": [0.2, 0.3, 0.4]}})["faixas"]["retomada"] == [0.05, 0.10, 0.20]
    assert [d["alvo"] for d in g._config({"desafios": [{"id": "sumidos", "alvo": 0.1}, "fila_manha", "x"]})["desafios"]] == [0.1, None]
    regras = rodar([aquecimento(A)])[0]["regras"]
    assert regras["versao"] == 2 and regras["dia_limpo"] == {"tolerancia": 2, "coringa_semana": 1, "uma_vez": True}
    assert any("até 2 clientes esquecidos" in x for x in regras["como_funciona"])
    assert json.dumps(regras, ensure_ascii=False)
