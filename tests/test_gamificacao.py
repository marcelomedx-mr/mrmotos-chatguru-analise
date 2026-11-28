# -*- coding: utf-8 -*-
"""Jogo do atendimento (gamificacao.py): conteúdo, relógio da loja, ritmo, retomada, faixas, fechamento da semana,
sequência de dias limpos, vendas, quem joga, carteira e LGPD. Conversas montadas à mão (nomes inventados, como no
tests/sintetico.py) e, no fim, a base sintética inteira."""

import json
import os
from datetime import datetime, timedelta

import pytest

from conftest import carregar
import sintetico

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
g = carregar(os.path.join(RAIZ, "gamificacao.py"), "gamificacao_teste")

A, B = sintetico.VENDEDORES[0], sintetico.VENDEDORES[1]
SEG = datetime(2026, 11, 9)          # semana sem feriado: seg 09/11 a sáb 14/11
TER, QUA, QUI, SEX, SAB = (SEG + timedelta(days=k) for k in range(1, 6))
CONFIG = {"inicio_piloto": "2026-11-02", "feriados": ["2026-11-20"]}


def h(dia, hora, minuto=0):
    return dia.replace(hour=hora, minute=minuto)


def L(quando, texto="", tipo="chat"):
    return {"autor": "LEAD", "is_lead": True, "texto": texto, "tipo": tipo, "status": "Recebida",
            "criado_em": quando.strftime("%d-%m-%Y %H:%M:%S")}


def V(quando, texto="", autor=A, tipo="chat", status="Enviada"):
    return {"autor": autor, "is_lead": False, "texto": texto, "tipo": tipo, "status": status,
            "criado_em": quando.strftime("%d-%m-%Y %H:%M:%S")}


def conv(cid, *msgs, nome="Cliente Teste"):
    return {"chat_id": cid, "chat_name": nome, "mensagens": list(msgs)}


def aquecimento(*vendedores, dias=None):
    """Uma conversa em que cada vendedor manda mensagem em cada dia: entram no time e na escala."""
    msgs = []
    for d in dias or [SEG - timedelta(days=7) + timedelta(days=k) for k in range(13) if k % 7 != 6]:
        msgs.append(L(h(d, 8, 1), "Bom dia, a moto ainda está disponível?"))
        for v in vendedores:
            msgs.append(V(h(d, 8, 2), "Está sim, a CB 500 2021 sai por R$ 38.900 à vista.", autor=v))
    return conv("aquecimento", *msgs, nome="Aquecimento")


def rodar(convs, resultados=None, registros=None, ref=None, agora=None, config=None, estado=None, **meta):
    resultados = {c["chat_id"]: {"tipo_negocio": "compra", "prioridade": "alta"} for c in convs} | (resultados or {})
    resultados["aquecimento"] = {"tipo_negocio": "outro"}   # só dá os dias trabalhados: fora de lead, ritmo e retomada
    ref = ref or h(SAB, 11, 59)
    referencia = {"data_referencia_iso": ref.isoformat(), "chatguru_ate": ref.isoformat(), **meta}
    return g.calcular(convs, resultados, {"logins": None, **(registros or {})}, estado or {}, config or CONFIG,
                      referencia, agora or ref + timedelta(minutes=1))


def semana_de(bloco, vendedor, inicio=SEG):
    return next(s for s in bloco["analise"][vendedor]["semanas"] if s["inicio"] == inicio.date().isoformat())


# ── 1. conteúdo ─────────────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("texto", ["Oi, tudo bem? Já te respondo", "Bom dia! Aqui é a Bia da MR Motos, em que posso ajudar?",
                                   "Já respondo em 10 min", "Vou te mandar as fotos e o valor agora", "Um segundinho"])
def test_frases_vazias_nao_contam(texto):
    assert not g.resposta_com_conteudo(V(TER, texto))


@pytest.mark.parametrize("texto", ["A CB 500 2021 está R$ 38.900", "Vai ser financiado ou à vista?", "Vai financiar?",
                                   "Faço em 36x com entrada pequena"])
def test_resposta_com_dado_ou_pergunta_conta(texto):
    assert g.resposta_com_conteudo(V(TER, texto))


def test_foto_conta_e_modelo_e_erro_nao():
    assert g.resposta_com_conteudo(V(TER, "", tipo="image"))
    assert not g.resposta_com_conteudo(V(TER, "A CB 500 2021 está R$ 38.900", tipo="template"))
    assert not g.resposta_com_conteudo(V(TER, "A CB 500 2021 está R$ 38.900", status="Erro"))
    assert not g.resposta_com_conteudo(L(TER, "A CB 500 2021 está R$ 38.900"))


def test_texto_colado_para_5_clientes_vira_vazio_mas_preco_escapa():
    pronta = "Temos mais de 300 motos revisadas no pátio, venha conhecer nossa loja"
    convs = [conv(f"c{i}", L(h(TER, 10)), V(h(TER, 10, 2), pronta)) for i in range(5)]
    prontas = g.mensagens_prontas(convs)
    chave = g.chave_pronta(pronta)
    assert chave in prontas[SEG.date()]
    assert not g.resposta_com_conteudo(V(TER, pronta), prontas[SEG.date()])
    com_preco = g.mensagens_prontas([conv(f"p{i}", V(h(TER, 10), "A CB 500 está R$ 38.900")) for i in range(5)])
    assert g.resposta_com_conteudo(V(TER, "A CB 500 está R$ 38.900"), com_preco[SEG.date()])
    assert not g.mensagens_prontas(convs[:4])   # 4 conversas ainda não é mensagem pronta


def test_vez_vazia():
    assert g.vez_vazia([L(TER, "ok obrigado 👍")])
    assert not g.vez_vazia([L(TER, "ok"), L(TER, "", tipo="image")])
    assert not g.vez_vazia([L(TER, "e a entrada?")])


# ── 2. prazo e relógio ──────────────────────────────────────────────────────────────────────────────────────────

def test_minutos_uteis_e_feriado():
    assert g.minutos_uteis(h(SAB, 11, 55), h(SEG + timedelta(days=7), 8, 10)) == 15
    assert g.minutos_uteis(h(SEG, 22), h(TER, 8, 59)) == 59
    feriado = datetime(2026, 11, 20)
    assert not g.loja_aberta(h(feriado, 10), {"2026-11-20"}) and g.loja_aberta(h(feriado, 10))
    assert g.minutos_uteis(h(feriado, 9), h(feriado, 11), {"2026-11-20"}) == 0
    assert g.somar_minutos_uteis(h(SEX, 17), 240) == h(SAB, 11)   # 60 min na sexta + 180 no sábado


def test_resposta_no_prazo_ate_15_min_e_dono_e_quem_mandou_conteudo():
    convs = [aquecimento(A, B),
             conv("no_prazo", L(h(TER, 10), "Quanto está a MT-03?"), V(h(TER, 10, 15), "Está R$ 31.900, revisada.")),
             conv("fora", L(h(TER, 11), "Quanto está a MT-03?"), V(h(TER, 11, 16), "Está R$ 31.900, revisada.")),
             conv("b_ativo", L(h(TER, 10, 58), "Tem MT-07?"), V(h(TER, 11, 3), "Tem sim, R$ 47.900.", autor=B)),
             conv("oi_depois_preco", L(h(QUA, 10), "Tem a XRE?"), V(h(QUA, 10, 1), "Oi!", autor=A),
                  V(h(QUA, 10, 12), "Tem sim, 2021 por R$ 23.900.", autor=B))]
    bloco, _, _ = rodar(convs)
    sa, sb = semana_de(bloco, A), semana_de(bloco, B)
    # "no_prazo" conta para A; "fora" (16 min) conta como fora para os dois que estavam atendendo na hora (meio para
    # cada); o lead com "oi" em 1 min e preço em 12 min é de B (quem mandou o conteúdo)
    assert sa["resposta"] == [1.0, 1.5] and sb["resposta"] == [2.0, 2.5]
    assert sa["pegou_atrasado"] == 1 and sa["comecou_vazia"] == 0.333
    assert bloco["time"]["no_prazo"]["feitos"] >= 2


def test_lead_da_noite_conta_so_para_o_time():
    convs = [aquecimento(A),
             conv("noite_ok", L(h(SEG, 22), "Boa noite, tem CB 650R?"), V(h(TER, 8, 59), "Temos sim, 2022 por R$ 49.900.")),
             conv("noite_fora", L(h(SEG, 22, 30), "Boa noite, tem CB 650R?"), V(h(TER, 9, 1), "Temos sim, 2022 por R$ 49.900."))]
    bloco, _, _ = rodar(convs)
    assert bloco["time"]["fila_noite"]["feitos"] == 1 and bloco["time"]["fila_noite"]["total"] == 2
    sa = semana_de(bloco, A)
    assert sa["resposta"][1] == 0   # a fila da noite não entra no item individual


def test_falta_do_lead_atrasado_fica_com_quem_estava_atendendo():
    convs = [aquecimento(A, B), conv("fora", L(h(TER, 14), "Quanto está a MT-03?"), V(h(TER, 14, 30), "Está R$ 31.900.")),
             conv("longe", L(h(TER, 9), "Tem XRE?"), V(h(TER, 9, 5), "Tem sim, R$ 23.900.", autor=B))]
    bloco, _, _ = rodar(convs)
    # B só mandou mensagem às 8h e às 9h: não estava atendendo às 14h e não leva a falta
    assert semana_de(bloco, A)["resposta"] == [0.0, 1.0] and semana_de(bloco, B)["resposta"] == [1.0, 1.0]


def test_lead_ainda_no_prazo_nao_decide():
    convs = [aquecimento(A), conv("agora", L(h(SAB, 11, 50), "Tem a Fazer 250?"))]
    bloco, _, _ = rodar(convs, ref=h(SAB, 11, 55))
    assert semana_de(bloco, A)["resposta"][1] == 0


# ── 3. ritmo ────────────────────────────────────────────────────────────────────────────────────────────────────

def _ritmo(*msgs, registros=None, ref=None):
    bloco, _, _ = rodar([aquecimento(A), conv("r", L(h(TER, 9), "Quero a MT-03"), V(h(TER, 9, 5), "Está R$ 31.900."), *msgs)],
                        registros=registros, ref=ref)
    return semana_de(bloco, A)["ritmo"]


def test_ritmo_ignora_vez_vazia_e_modelo_nao_para_o_relogio():
    assert _ritmo(L(h(TER, 10), "ok obrigado 👍")) == [0, 0]
    assert _ritmo(L(h(TER, 10), "E a entrada, quanto fica?"), V(h(TER, 10, 5), "Olá! Em breve retornamos.", tipo="template"),
                  V(h(TER, 10, 20), "Entrada de R$ 5.000 e 36x.")) == [0, 1]
    assert _ritmo(L(h(TER, 10), "E a entrada, quanto fica?"), V(h(TER, 10, 14), "Entrada de R$ 5.000 e 36x.")) == [1, 1]


def test_ritmo_responsavel_de_folga_sai_da_conta():
    msgs = (L(h(TER, 10), "E a entrada, quanto fica?"), V(h(TER, 10, 40), "Entrada de R$ 5.000 e 36x."))
    assert _ritmo(*msgs) == [0, 1]
    assert _ritmo(*msgs, registros={"folgas": {A: ["2026-11-10"]}}) == [0, 0]


def test_ritmo_vez_pendente():
    vez = L(h(TER, 10), "E a entrada, quanto fica?")
    assert _ritmo(vez, ref=h(TER, 10, 10)) == [0, 0]
    assert _ritmo(vez, ref=h(TER, 10, 16)) == [0, 1]


# ── 4. retomada ─────────────────────────────────────────────────────────────────────────────────────────────────

def _sumico(cid, *depois, nome="Cliente Teste"):
    return conv(cid, L(h(TER, 9), "Quero a MT-03"), V(h(TER, 9, 5), "Está R$ 31.900."), L(h(TER, 10), "Vou pensar no valor"),
                V(h(TER, 10, 5), "Combinado, ela está revisada e com garantia."), *depois, nome=nome)


def _retomada(convs, resultados=None, registros=None, ref=None):
    bloco, _, _ = rodar([aquecimento(A), *convs], resultados=resultados, registros=registros, ref=ref)
    return semana_de(bloco, A)["retomada"]


def test_modelo_no_dia_seguinte_conta_e_no_mesmo_dia_nao():
    assert _retomada([_sumico("s", V(h(QUA, 9), "Oi! Conseguiu pensar na MT-03?", tipo="template"))]) == [1, 1]
    assert _retomada([_sumico("s", V(h(TER, 15), "Conseguiu pensar?"))]) == [0, 1]


def test_registro_sem_mensagem_vale_ate_um_terco_dos_acertos():
    perdido = {"retomadas": {"s3": [{"em": "2026-11-12T10:00", "resultado": "perdido", "por": "x"}]}}
    so_registro = _retomada([_sumico("s3")], registros=perdido)
    assert so_registro == [0, 1]   # sozinho não vale: no máximo 1 registro a cada 2 retomadas com mensagem
    com_mensagens = _retomada([_sumico("s1", V(h(QUA, 9), "E aí, fechamos?")), _sumico("s2", V(h(QUI, 9), "E aí, fechamos?")),
                               _sumico("s3")], registros=perdido)
    assert com_mensagens == [3, 3]


def test_cliente_que_escreve_antes_cancela_o_sumico():
    assert _retomada([_sumico("s", L(h(QUA, 9), "Pensei, quero ver ela"))]) == [0, 0]


def test_prioridade_do_jogo_so_sobe():
    baixa = {"s": {"tipo_negocio": "compra", "prioridade": "baixa"}}
    assert _retomada([_sumico("s")], resultados=baixa) == [0, 0]
    subiu = {"ajustes": {"s": {"campos": {"prioridade": "alta"}, "por": "x", "em": "2026-11-10T09:30"}}}
    assert _retomada([_sumico("s")], resultados=baixa, registros=subiu) == [0, 1]
    desceu = {"ajustes": {"s": {"campos": {"prioridade": "baixa"}, "por": "x", "em": "2026-11-10T09:30"}}}
    assert _retomada([_sumico("s")], registros=desceu) == [0, 1]
    tarde = {"ajustes": {"s": {"campos": {"prioridade": "alta"}, "por": "x", "em": "2026-11-12T09:30"}}}
    assert _retomada([_sumico("s")], resultados=baixa, registros=tarde) == [0, 0]   # vale a prioridade do fim do dia D


def test_folga_empurra_o_prazo():
    sexta = _sumico("s", V(h(SEX, 9), "Oi! Conseguiu pensar?"))
    assert _retomada([sexta]) == [0, 1]                                        # prazo era quinta
    assert _retomada([sexta], registros={"folgas": {A: ["2026-11-11"]}}) == [1, 1]   # folga na quarta: prazo sexta


def test_retomada_nao_abre_sumico_novo_e_venda_tira_da_conta():
    c = _sumico("s", V(h(QUA, 9), "Oi! Conseguiu pensar?"), V(h(SEX, 9), "Oi! Ainda tem interesse?"))
    assert _retomada([c]) == [1, 1]
    vendas = {"vendas": {"s": {"status": "confirmada", "data": "2026-11-11"}}}
    assert _retomada([_sumico("s")], registros=vendas) == [0, 0]


def test_prazo_correndo_nao_decide():
    assert _retomada([_sumico("s")], ref=h(QUA, 17)) == [0, 0]


# ── 5. roteiro ──────────────────────────────────────────────────────────────────────────────────────────────────

def test_roteiro_essencial():
    sim = {"se_apresentou": "sim", "qualificou_pagamento": "nao", "apresentou_a_moto": "nao_se_aplica",
           "ofereceu_simulacao": "nao", "convidou_visita": "sim", "pediu_fechamento": "nao"}
    assert g.roteiro_essencial({"roteiro": sim}) == pytest.approx(2 / 3)
    assert g.roteiro_essencial({"roteiro": {k: "nao_se_aplica" for k in sim}}) is None
    revisado = {"roteiro": sim, "revisao": {"por_gerente": True, "roteiro": {**sim, "qualificou_pagamento": "sim"}}}
    assert g.roteiro_essencial(revisado) == 1.0
    assert g.roteiro_essencial({**revisado, "revisao": {**revisado["revisao"], "por_gerente": False}}) == pytest.approx(2 / 3)


# ── 6. faixas e nota ────────────────────────────────────────────────────────────────────────────────────────────

def test_faixas_inclusivas_e_faltam():
    assert g.estrelas_de(0.35, [0.35, 0.5, 0.65]) == 1 and g.estrelas_de(0.349, [0.35, 0.5, 0.65]) == 0
    assert g.faltam_para(20, 41, 0.5) == 1
    assert g.faltam_para(10, 30, 0.5) == 10


def _jogador(estado, convs=(), ref=None, **kw):
    bloco, novo, _ = rodar([aquecimento(A), *convs], estado=estado, ref=ref, **kw)
    return bloco["vendedores"][A]["semana"], novo


def test_amostra_pequena_usa_4_semanas_e_sem_amostra_fica_cinza():
    antes = {s: {"vendedores": {A: {"itens": {"resposta": [4, 6], "retomada": [0, 1]}}}}
             for s in ("2026-10-19", "2026-10-26", "2026-11-02")}
    semana, _ = _jogador({"semanas": antes})
    resposta, retomada = semana["itens"]["resposta"], semana["itens"]["retomada"]
    assert resposta["amostra"] == "4sem" and resposta["taxa"] == pytest.approx(12 / 18, abs=1e-3) and resposta["estrelas"] == 3
    assert retomada["amostra"] == "pouca" and retomada["estrelas"] == 0 and "proxima" not in retomada
    assert semana["possiveis"] == 3 and semana["estrelas"] == 3


def test_estrela_de_evolucao_abaixo_do_bronze():
    """v1.1: evolução sobre a mediana das 4 semanas antes do ciclo (o ciclo de 4 semanas começa na etapa da evolução)."""
    cfg = {**CONFIG, "inicio_piloto": "2026-10-12", "etapas": [{"semana": 0, "liga": ["resposta", "evolucao"]}]}
    antes = {s: {"vendedores": {A: {"itens": {"resposta": r}}}}
             for s, r in (("2026-10-12", [1, 10]), ("2026-10-19", [2, 10]), ("2026-10-26", [1, 10]), ("2026-11-02", [1, 10]))}
    estado = {"semanas": {**antes, "2026-11-09": {"vendedores": {A: {"itens": {"resposta": [2, 10]}}}}}}
    seg2 = SEG + timedelta(days=7)
    # semana corrente (16/11, ciclo de 09/11) sem amostra: soma de 4 semanas 4/30 = 13%; mediana antes do ciclo 10% (não
    # passa de 10% + 5 pp)
    semana, _ = _jogador(estado, ref=h(seg2, 13), agora=h(seg2, 13), config=cfg)
    assert semana["itens"]["resposta"]["estrelas"] == 0 and semana["itens"]["resposta"]["evolucao_ref"] == 0.1
    estado["semanas"]["2026-11-09"]["vendedores"][A]["itens"]["resposta"] = [3, 10]   # 5/30 = 16,7% ≥ 15%
    semana, _ = _jogador(estado, ref=h(seg2, 13), agora=h(seg2, 13), config=cfg)
    item = semana["itens"]["resposta"]
    assert item["estrelas"] == 1 and item["evolucao"] and item["proxima"]["faixa"] == "bronze"


# ── 7. fechamento ───────────────────────────────────────────────────────────────────────────────────────────────

def test_semana_fecha_so_depois_de_segunda_12h_com_base_na_semana_nova():
    seg2 = SEG + timedelta(days=7)
    assert not g.semana_fechavel(SEG.date(), h(SAB, 11), h(seg2, 13))
    assert not g.semana_fechavel(SEG.date(), h(seg2, 9), h(seg2, 11, 59))
    assert g.semana_fechavel(SEG.date(), h(seg2, 9), h(seg2, 12))


def test_semana_fechada_congela_e_rodar_duas_vezes_nao_duplica():
    seg2 = SEG + timedelta(days=7)
    convs = [aquecimento(A), conv("x", L(h(TER, 10), "Quanto está a MT-03?"), V(h(TER, 10, 5), "Está R$ 31.900."))]
    bloco, estado, _ = rodar(convs, ref=h(seg2, 9), agora=h(seg2, 12, 10))
    fechada = estado["semanas"][SEG.date().isoformat()]
    assert fechada["vendedores"][A]["itens"]["resposta"] == [1.0, 1.0]
    # a conversa muda depois (resposta atrasada): a semana fechada não muda, e a 2ª rodada não duplica nada
    convs[1]["mensagens"][1] = V(h(TER, 10, 50), "Está R$ 31.900.")
    _, estado2, _ = rodar(convs, ref=h(seg2, 9), agora=h(seg2, 12, 30), estado=json.loads(json.dumps(estado)))
    assert estado2["semanas"][SEG.date().isoformat()] == fechada
    assert estado2["conquistas"] == estado["conquistas"]


# ── 8. sequência de dias limpos ─────────────────────────────────────────────────────────────────────────────────

def _esquecido_na_quarta():
    return conv("esq", L(h(TER, 9), "Quero a MT-03"), V(h(TER, 9, 5), "Está R$ 31.900."),
                L(h(QUA, 10), "Aceita a minha na troca?"), V(h(QUI, 9), "Aceito sim, traga para avaliar."))


def test_sequencia_dia_esquecido_zera_folga_pula_e_aguardando_nao_quebra():
    cfg = {**CONFIG, "inicio_piloto": "2026-11-09", "dia_limpo_tolerancia": 0, "coringa_semana": 0}
    bloco, estado, _ = rodar([aquecimento(A), _esquecido_na_quarta()], config=cfg, ref=h(SAB, 12), agora=h(SAB, 12, 5))
    dias = {d: v.get(A) for d, v in estado["dias"].items()}
    assert dias["2026-11-11"] == "esquecido" and dias["2026-11-10"] == "limpo"
    assert estado["sequencias"][A] == {"atual": 3, "recorde": 3, "ultimo_dia": "2026-11-14", "voltou": False}   # qui, sex, sáb
    # folga na quinta: pulada; base parando na sexta 15h: sexta e sábado aguardando, sem quebrar
    _, estado, _ = rodar([aquecimento(A), _esquecido_na_quarta()], config=cfg, ref=h(SEX, 15), agora=h(SAB, 12, 5),
                         registros={"folgas": {A: ["2026-11-12"]}})
    assert estado["dias"]["2026-11-12"][A] == "folga" and "2026-11-13" not in estado["dias"]
    assert estado["sequencias"][A]["atual"] == 0


def test_conquista_de_5_dias_limpos_uma_vez_so():
    """v1.1: "5 dias limpos em 2 semanas" (a semana e a anterior), uma vez por semana, sem repetir na 2ª rodada."""
    cfg = {**CONFIG, "inicio_piloto": "2026-11-09"}
    _, estado, _ = rodar([aquecimento(A)], config=cfg, ref=h(SAB, 12), agora=h(SAB, 12, 5))
    assert estado["sequencias"][A]["atual"] == 6
    assert [(c["id"], c["semana"]) for c in estado["conquistas"] if c["vendedor"] == A] == [("limpos_5_em_2", "2026-11-09")]
    bloco, estado2, _ = rodar([aquecimento(A)], config=cfg, estado=json.loads(json.dumps(estado)), ref=h(SAB, 12), agora=h(SAB, 12, 5))
    assert estado2["conquistas"] == estado["conquistas"]
    assert {"tipo": "conquista", "id": "limpos_5_em_2", "chave": "conquista:limpos_5_em_2:2026-11-09"} in bloco["vendedores"][A]["novidades"]


def test_cliente_em_risco_hoje():
    c = conv("risco", L(h(TER, 9), "Quero a MT-03"), V(h(TER, 9, 5), "Está R$ 31.900."), L(h(QUI, 13), "Aceita cartão?"))
    bloco, _, risco = rodar([aquecimento(A), c], ref=h(QUI, 13, 5), agora=h(QUI, 16))
    assert risco == {"risco": {"desde": "2026-11-12T13:00", "ate": "2026-11-12T17:00", "vendedor": A}}
    assert bloco["vendedores"][A]["sequencia"]["hoje"] == "em_risco" and bloco["risco_por_vendedor"] == {A: 1}
    # "já te retorno" não tira o cliente do risco; a retomada registrada tira
    c["mensagens"].append(V(h(QUI, 13, 10), "Já te retorno"))
    assert rodar([aquecimento(A), c], ref=h(QUI, 13, 15), agora=h(QUI, 16))[2]
    reg = {"retomadas": {"risco": [{"em": "2026-11-12T14:00", "resultado": "tentativa", "por": "x"}]}}
    assert not rodar([aquecimento(A), c], ref=h(QUI, 13, 15), agora=h(QUI, 16), registros=reg)[2]


# ── 9. vendas ───────────────────────────────────────────────────────────────────────────────────────────────────

def test_vendas_que_contam():
    resultados = {"rm_certo": {"venda_rm": {"confianca": "certo", "data": "2026-11-10"}},
                  "rm_provavel": {"venda_rm": {"confianca": "provavel", "data": "2026-11-10"}},
                  "dupla": {"venda_rm": {"confianca": "forte", "data": "2026-11-12"}},
                  "sem_campos": {}}
    vendas = {"dupla": {"status": "confirmada", "data": "2026-11-11", "vendedor": A},
              "negada": {"status": "negada", "data": "2026-11-11"}}
    conta = g.vendas_que_contam(resultados, vendas)
    assert set(conta) == {"rm_certo", "dupla"}
    assert conta["dupla"]["data"].isoformat() == "2026-11-11" and conta["dupla"]["vendedor"] == A


def test_meta_de_vendas_da_semana_so_com_meta_do_mes():
    metas = {"2026-11": {"loja": 25}}
    bloco, _, _ = rodar([aquecimento(A)], registros={"metas": metas, "vendas": {"aquecimento": {"status": "confirmada", "data": "2026-11-10"}}})
    # novembro de 2026: 24 dias de loja aberta sem o feriado de 20/11; a semana de 09/11 tem 6
    assert bloco["time"]["vendas"] == {"feitas": 1, "meta": 7}
    assert rodar([aquecimento(A)])[0]["time"]["vendas"] is None


# ── 10. quem joga ───────────────────────────────────────────────────────────────────────────────────────────────

def test_desligado_fora_do_jogo_e_sem_login_nao_jogam_mas_contam_no_time():
    ia = "Marcelo - Análise de Chats por IA"
    convs = [aquecimento(A, B, ia), conv("do_b", L(h(TER, 10), "Tem MT-07?"), V(h(TER, 10, 5), "Tem sim, R$ 47.900.", autor=B)),
             conv("da_ia", L(h(TER, 11), "Tem MT-09?"), V(h(TER, 11, 5), "Tem sim, R$ 57.900.", autor=ia))]
    bloco, _, _ = rodar(convs, registros={"inativos": {B: {"desde": "2026-11-01"}}})
    assert set(bloco["vendedores"]) == {A} and set(bloco["analise"]) == {A}
    assert (bloco["time"]["no_prazo"]["feitos"], bloco["time"]["no_prazo"]["total"]) == (2, 2)
    bloco, _, _ = rodar(convs, registros={"logins": {B}})
    assert set(bloco["vendedores"]) == {B} and set(bloco["analise"]) == {A, B} and not bloco["analise"][A]["joga"]


# ── 11. carteira e LGPD ─────────────────────────────────────────────────────────────────────────────────────────

def test_bloco_da_carteira():
    bloco, _, _ = rodar([aquecimento(A, B), conv("x", L(h(TER, 10), "Tem MT-07?"), V(h(TER, 10, 5), "Tem sim, R$ 47.900."))],
                        config={**CONFIG, "desafios": ["fila_manha"], "inicio_piloto": "2026-11-09"})
    carteira = g.bloco_da_carteira(bloco, A)
    assert set(carteira["vendedores"]) == {A} and "analise" not in carteira and "risco_por_vendedor" not in carteira
    assert carteira["regras"] == bloco["regras"] and carteira["semana"] == bloco["semana"]
    texto = json.dumps(carteira["time"])
    assert '"feitos"' not in texto and '"total"' not in texto
    assert "taxa" not in carteira["time"]["no_prazo"]   # 2 pessoas no time: nem o percentual
    assert g.bloco_da_carteira(bloco, "Ninguém")["vendedores"] == {}


def test_bloco_e_estado_da_base_sintetica_sem_dado_de_cliente(base_pronta):
    with open(os.path.join(base_pronta, "dados", "conversas_processadas.json"), encoding="utf-8") as f:
        conversas = json.load(f)["conversas"]
    texto = open(os.path.join(base_pronta, "dashboard", "data.js"), encoding="utf-8").read()
    dados = json.loads(texto[texto.index("{"):texto.rstrip().rstrip(";").rindex("}") + 1])
    assert "gamificacao" not in dados   # chave desligada: data.js como antes
    resultados = {c["id"]: c for c in dados["conversas"]}
    meta = dict(dados["meta"])
    config = {"inicio_piloto": "2026-08-31"}
    bloco, estado, risco = g.calcular(conversas, resultados, {"logins": None}, {}, config, meta, sintetico.REF + timedelta(minutes=18))
    assert bloco["vendedores"] and bloco["analise"] and estado["semanas"]
    saida_bloco = json.dumps(bloco, ensure_ascii=False)
    saida_estado = json.dumps(estado, ensure_ascii=False)
    for c in dados["conversas"]:
        for valor in (c["nome"], c["telefone"], c["whatsapp"]):
            if valor and len(valor) >= 4:
                assert valor not in saida_bloco and valor not in saida_estado
        assert c["id"] not in saida_estado
    assert all(v["vendedor"] in sintetico.VENDEDORES for v in risco.values())


# ── tela (regras puras do gamificacao.js, em Node) ──────────────────────────────────────────────────────────────

def test_regras_de_tela_do_jogo():
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    r = subprocess.run([node, os.path.join(RAIZ, "tests", "regras_gamificacao.js"), os.path.join(RAIZ, "sandbox_painel", "gamificacao.js")],
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0 and "Regras do jogo ok" in r.stdout, r.stdout + r.stderr


# ── pipeline (03) ───────────────────────────────────────────────────────────────────────────────────────────────

def _data_js(base):
    texto = open(os.path.join(base, "dashboard", "data.js"), encoding="utf-8").read()
    return json.loads(texto[texto.index("{"):texto.rstrip().rstrip(";").rindex("}") + 1])


def _base_com_jogo(base_pronta, destino, monkeypatch, modo):
    import shutil
    shutil.copytree(base_pronta, destino)
    with open(os.path.join(destino, "dados", "gamificacao_config.json"), "w", encoding="utf-8") as f:
        json.dump({"inicio_piloto": "2026-08-31"}, f)
    monkeypatch.setenv("MRMOTOS_GAMIFICACAO", modo)
    monkeypatch.setenv("MRMOTOS_GAMIFICACAO_AGORA", (sintetico.REF + timedelta(minutes=18)).isoformat())
    r = sintetico.rodar(destino, "03_analisar_conversas.py")
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    assert "Jogo do atendimento (" in r.stdout, r.stdout[-2000:]
    return destino


def test_pipeline_com_a_chave_ligada_gera_o_bloco_e_o_estado(base_pronta, tmp_path, monkeypatch):
    base = _base_com_jogo(base_pronta, str(tmp_path / "ligado"), monkeypatch, "1")
    dados = _data_js(base)
    bloco = dados["gamificacao"]
    assert bloco["modo"] == "ligado" and bloco["vendedores"] and set(bloco["vendedores"]) <= set(sintetico.VENDEDORES)
    assert any("em_risco" in c for c in dados["conversas"])
    estado = json.load(open(os.path.join(base, "dados", "gamificacao_estado.json"), encoding="utf-8"))
    assert estado["semanas"] and not os.path.exists(os.path.join(base, "dados", "gamificacao_sombra.json"))


def test_pipeline_em_sombra_nao_poe_o_jogo_no_painel(base_pronta, tmp_path, monkeypatch):
    base = _base_com_jogo(base_pronta, str(tmp_path / "sombra"), monkeypatch, "sombra")
    dados = _data_js(base)
    assert "gamificacao" not in dados and not any("em_risco" in c for c in dados["conversas"])
    sombra = json.load(open(os.path.join(base, "dados", "gamificacao_sombra.json"), encoding="utf-8"))
    assert sombra["modo"] == "sombra" and sombra["analise"]
