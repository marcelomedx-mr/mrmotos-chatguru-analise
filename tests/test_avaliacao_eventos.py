# -*- coding: utf-8 -*-
"""Avaliação do atendimento (avaliacao.py, spec 018, seção 4 e 10): eventos de cada um pelos próprios atos (a partir das
regras do jogo, gamificacao.calcular com `anotar`), checklist e venda como eventos, id estável, agregação semanal,
semana congelada, contestação e nenhum dado do cliente. Nomes de vendedor e de cliente inventados."""

import copy
import hashlib
import json
import os
from datetime import date, datetime, timedelta

from conftest import carregar

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
g = carregar(os.path.join(RAIZ, "gamificacao.py"), "gamificacao")
av = carregar(os.path.join(RAIZ, "avaliacao.py"), "avaliacao_eventos_teste")

A = "Bruna Costa - Consultora de Vendas MR Motos"
B = "Rafael Dias - Consultor de Vendas"
C = "Supervisão de Vendas - Otávio Prado"
FORA = "Gerente Teste Fora"
SEG = datetime(2026, 11, 9)          # seg 09/11 a sáb 14/11, sem feriado
TER, QUA, QUI, SEX, SAB = (SEG + timedelta(days=k) for k in range(1, 6))
SEMANA = "2026-11-09"
CONFIG = {"inicio_piloto": "2026-11-02", "feriados": ["2026-11-20"], "fora_do_jogo": [FORA]}
CLIENTE = "Joana Prado Teixeira"
TELEFONE = "62 99876-5432"


def h(dia, hora, minuto=0):
    return dia.replace(hour=hora, minute=minuto)


def L(quando, texto="", tipo="chat"):
    return {"autor": "LEAD", "is_lead": True, "texto": texto, "tipo": tipo, "status": "Recebida",
            "criado_em": quando.strftime("%d-%m-%Y %H:%M:%S")}


def V(quando, texto="", autor=A, tipo="chat", status="Enviada"):
    return {"autor": autor, "is_lead": False, "texto": texto, "tipo": tipo, "status": status,
            "criado_em": quando.strftime("%d-%m-%Y %H:%M:%S")}


def conv(cid, *msgs, nome=CLIENTE):
    return {"chat_id": cid, "chat_name": nome, "phone": TELEFONE, "mensagens": list(msgs)}


def aquecimento(*vendedores):
    msgs = []
    for d in [SEG - timedelta(days=7) + timedelta(days=k) for k in range(13) if k % 7 != 6]:
        msgs.append(L(h(d, 8, 1), "Bom dia, a moto ainda está disponível?"))
        for v in vendedores:
            msgs.append(V(h(d, 8, 2), "Está sim, a CB 500 2021 sai por R$ 38.900 à vista.", autor=v))
    return conv("aquecimento", *msgs, nome="Aquecimento")


def ocorrencias(convs, resultados=None, registros=None, ref=None, config=None, vendedores=(A, B)):
    """Roda o jogo com o gancho `anotar` e devolve (eventos da avaliação, bloco do jogo, bloco sem o gancho)."""
    convs = [aquecimento(*vendedores)] + list(convs)
    resultados = {c["chat_id"]: {"tipo_negocio": "compra", "prioridade": "alta"} for c in convs} | (resultados or {})
    resultados["aquecimento"] = {"tipo_negocio": "outro"}
    ref = ref or h(SAB, 11, 59)
    referencia = {"data_referencia_iso": ref.isoformat(), "chatguru_ate": ref.isoformat()}
    cfg = config or CONFIG
    regs = {"logins": None, **(registros or {})}
    lista = []
    bloco, _, _ = g.calcular(convs, resultados, regs, {}, cfg, referencia, ref + timedelta(minutes=1), anotar=lista.append)
    sem, _, _ = g.calcular(convs, resultados, regs, {}, cfg, referencia, ref + timedelta(minutes=1))
    fora = set(cfg.get("fora_do_jogo") or []) | set((regs.get("inativos") or {}).keys())
    return av.eventos_do_jogo(lista, fora), bloco, sem


def de(eventos, chat_id=None, tipo=None, vendedor="__todos__"):
    return [e for e in eventos if (chat_id is None or e["chat_id"] == chat_id) and (tipo is None or e["tipo"] == tipo)
            and (vendedor == "__todos__" or e["vendedor"] == vendedor)]


def troca(cid="troca"):
    """A responde o lead em 5 min; o cliente pergunta da troca às 10:30 e fica sem resposta; B assume na quarta."""
    return conv(cid, L(h(TER, 10), "Quanto está a MT-03?"), V(h(TER, 10, 5), "Está R$ 31.900, revisada."),
                L(h(TER, 10, 30), "Aceita troca na minha Fan?"), V(h(QUA, 9), "Aceitamos sim, qual o ano da sua Fan?", autor=B))


# ── 1. cada um pelos seus atos (regras do jogo) ─────────────────────────────────────────────────────────────────

def test_troca_de_vendedor_cada_um_responde_pelo_seu_ato():
    # base na quarta ao meio-dia: o prazo de B para voltar a chamar ainda corre
    eventos, bloco, sem = ocorrencias([troca()], ref=h(QUA, 12))
    assert bloco == sem                                   # o gancho não muda nada do jogo
    ok = de(eventos, "troca", "resposta")
    assert [(e["vendedor"], e["resultado"], e["peso"]) for e in ok] == [(A, "ok", 1)]
    assert "5 min úteis" in ok[0]["motivo"]
    esq = de(eventos, "troca", "esquecido")
    assert [(e["vendedor"], e["resultado"]) for e in esq] == [(A, "fora")]   # quem deixou o cliente esperando
    assert esq[0]["semana"] == SEMANA and esq[0]["quando"] == "2026-11-10T10:30"
    assert not de(eventos, "troca", vendedor=B)            # B assumiu e respondeu: nada contra ele
    assert not de(eventos, "troca", "abandonado")          # 510 min úteis: menos de 1 dia útil


def test_responsavel_de_folga_leva_a_falta_para_o_time():
    c = conv("folga", L(h(SEG, 10), "Quanto está a MT-03?"), V(h(SEG, 10, 5), "Está R$ 31.900."),
             L(h(SEG, 17), "Aceita troca na minha Fan?"), V(h(QUA, 9), "Aceitamos, qual o ano?", autor=B))
    trabalhando, _, _ = ocorrencias([c], ref=h(QUA, 12))
    assert [(e["tipo"], e["vendedor"], e["resultado"]) for e in de(trabalhando, "folga") if e["tipo"] != "resposta"] == \
        [("abandonado", A, "fora"), ("esquecido", A, "fora")]
    folga, _, _ = ocorrencias([c], registros={"folgas": {A: ["2026-11-10"]}}, ref=h(QUA, 12))
    omissoes = [e for e in de(folga, "folga") if e["tipo"] in ("esquecido", "abandonado")]
    assert {(e["tipo"], e["resultado"]) for e in omissoes} == {("esquecido", "time"), ("abandonado", "time")}
    assert all("folga" in e["motivo"] and e["vendedor"] == A for e in omissoes)   # aparece para ela, mas não conta


def test_transferencia_do_gerente_muda_o_responsavel():
    ajuste = {"troca": {"campos": {"responsavel": B}, "em": "2026-11-10T10:10", "por": "gerente", "obs": ""}}
    eventos, _, _ = ocorrencias([troca()], registros={"ajustes": ajuste})
    assert [(e["vendedor"], e["resultado"]) for e in de(eventos, "troca", "esquecido")] == [(B, "fora")]
    assert [e["vendedor"] for e in de(eventos, "troca", "resposta")] == [A]   # o ato de A continua de A


def test_transferencia_conta_de_quando_o_responsavel_mudou_nao_da_ultima_correcao():
    """O `em` do ajuste muda a cada correção (prioridade, funil...); a transferência começa em `responsavel_em`, gravado
    só quando o responsável muda. Ajuste antigo, sem o campo: vale o `em`."""
    ajuste = {"troca": {"campos": {"responsavel": B, "prioridade": "alta"}, "responsavel_em": "2026-11-10T10:10",
                        "em": "2026-11-12T09:00", "por": "gerente", "obs": ""}}
    eventos, _, _ = ocorrencias([troca()], registros={"ajustes": ajuste})
    assert [(e["vendedor"], e["resultado"]) for e in de(eventos, "troca", "esquecido")] == [(B, "fora")]
    assert av._transferencia(ajuste["troca"], None) == (B, datetime(2026, 11, 10, 10, 10))
    assert g.responsavel_em(troca(), h(TER, 11), ajuste["troca"]) == B
    antigo = {"campos": {"responsavel": B}, "em": "2026-11-10T10:10"}
    assert av._transferencia(antigo, None) == (B, datetime(2026, 11, 10, 10, 10))
    assert g.responsavel_em(troca(), h(TER, 11), antigo) == B and g.responsavel_em(troca(), h(TER, 10, 9), antigo) == A


def test_lead_fora_do_prazo_divide_entre_quem_atendia_e_sem_ninguem_vai_para_o_time():
    convs = [conv("fora", L(h(TER, 11), "Tem MT-07?"), V(h(TER, 11, 16), "Tem sim, R$ 47.900.")),
             conv("b_ativo", L(h(TER, 11, 25), "Tem XRE?"), V(h(TER, 11, 30), "Tem sim, R$ 23.900.", autor=B)),
             conv("ninguem", L(h(TER, 15), "Tem CB 300?"), V(h(TER, 17), "Tem, R$ 19.900."))]
    eventos, _, _ = ocorrencias(convs)
    fora = de(eventos, "fora", "resposta_fora")
    assert sorted((e["vendedor"], e["peso"], e["resultado"]) for e in fora) == [(A, 0.5, "fora"), (B, 0.5, "fora")]
    assert "dividido entre 2 pessoas" in fora[0]["motivo"] and "11:00" in fora[0]["motivo"]
    ninguem = de(eventos, "ninguem", "resposta_fora")
    assert [(e["vendedor"], e["resultado"], e["peso"]) for e in ninguem] == [(None, "time", 1)]


def test_retomada_ok_e_fora():
    def sumico(cid, *depois):
        return conv(cid, L(h(TER, 9), "Quero a MT-03"), V(h(TER, 9, 5), "Está R$ 31.900."), L(h(TER, 10), "Vou pensar no valor"),
                    V(h(TER, 10, 5), "Combinado, ela está revisada e com garantia."), *depois)
    eventos, _, _ = ocorrencias([sumico("s_ok", V(h(QUA, 9), "Oi! Conseguiu pensar na MT-03?")), sumico("s_fora")])
    assert [(e["vendedor"], e["resultado"]) for e in de(eventos, "s_ok", "retomada")] == [(A, "ok")]
    assert [(e["vendedor"], e["resultado"]) for e in de(eventos, "s_fora", "retomada_fora")] == [(A, "fora")]


def test_fora_do_jogo_e_inativo_so_contam_no_time():
    c = conv("fj", L(h(TER, 10), "Quanto está a MT-03?"), V(h(TER, 10, 5), "Está R$ 31.900.", autor=FORA),
             L(h(TER, 10, 30), "Aceita troca na minha Fan?"))
    eventos, bloco, sem = ocorrencias([c], vendedores=(A, B, FORA))
    assert bloco == sem                                   # anotar quem está fora não muda o jogo
    meus = de(eventos, "fj")
    assert {(e["tipo"], e["resultado"]) for e in meus} >= {("resposta", "ok"), ("esquecido", "time")}
    assert all(e["individual"] is False for e in meus)
    inativo, _, _ = ocorrencias([troca("ti")], registros={"inativos": {A: {"desde": "2026-11-01"}}})
    assert all(not e["individual"] for e in de(inativo, "ti", vendedor=A))


def test_app_do_instagram_nao_e_pessoa():
    ocs = [{"tipo": "resposta", "chat_id": "sf_1", "vendedor": "Equipe (app do Instagram)", "quando": h(TER, 10),
            "semana": TER.date() - timedelta(days=1), "resultado": "ok", "peso": 1, "trabalhou": True, "espera": 3.0}]
    e = av.eventos_do_jogo(ocs)[0]
    assert e["vendedor"] is None and e["resultado"] == "ok" and e["individual"] is False


# ── 2. checklist e venda como eventos ───────────────────────────────────────────────────────────────────────────

def _troca_roteiro():
    return conv("rt", L(h(SEG, 10), "Oi, tem a CB 500?"), V(h(SEG, 10, 5), "Bom dia! Aqui é a Bruna, da MR Motos."),
                V(h(SEG, 10, 6), "", tipo="image"), V(h(SEG, 10, 7), "Está com 12.000 km, revisada."),
                L(h(SEG, 10, 30), "Qual o valor da entrada?"),
                V(h(TER, 9), "Bom dia! Vai financiar ou pagar à vista?", autor=B), L(h(TER, 9, 10), "Financiar"),
                V(h(TER, 9, 15), "Vem ver a moto aqui na loja amanhã?", autor=B))


def test_eventos_do_checklist_por_vendedor_e_do_time():
    c = _troca_roteiro()
    rot = {k: "nao_se_aplica" for k in av.ITENS_ROTEIRO} | {"se_apresentou": "sim", "qualificou_pagamento": "sim",
                                                             "apresentou_a_moto": "sim", "convidou_visita": "sim",
                                                             "pediu_fechamento": "nao"}
    part = av.participacao(c, ate=h(TER, 12))
    rpv = av.roteiro_por_vendedor(c, {"roteiro": rot}, part, ate=h(TER, 12))
    eventos = av.eventos_roteiro("rt", rpv, part, roteiro_conversa=rot)
    ea, eb = de(eventos, vendedor=A)[0], de(eventos, vendedor=B)[0]
    assert ea["tipo"] == "roteiro" and ea["semana"] == SEMANA and ea["quando"] == "2026-11-09T10:07"
    assert ea["feitos"] == 2 and ea["itens"]["apresentou_a_moto"] == "sim" and ea["itens"]["pediu_fechamento"] == "nao"
    assert ea["resultado"] == "fora" and ea["contestavel_itens"] == ["qualificou_pagamento", "convidou_visita",
                                                                       "pediu_fechamento"]
    assert eb["itens"]["convidou_visita"] == "sim" and eb["quando"] == "2026-11-10T09:15"
    assert "fez 2 de 4 passos" in eb["motivo"] and "faltou: se apresentou" in eb["motivo"]
    time_ = de(eventos, vendedor=None)[0]
    assert time_["resultado"] == "time" and time_["feitos"] == 4 and time_["aplicaveis"] == 5


def test_vendedor_que_a_ia_deixou_fora_da_lista_cai_na_regra_de_evidencia():
    """A IA marcou só a Bruna; o Rafael também atendeu. Ele não fica sem nada: vale a regra de evidência (R5.3) para ele,
    como se não houvesse lista, e o que ele fez não vai para o time."""
    c = _troca_roteiro()
    rot = {k: "nao_se_aplica" for k in av.ITENS_ROTEIRO} | {"se_apresentou": "sim", "qualificou_pagamento": "sim",
                                                             "apresentou_a_moto": "sim", "convidou_visita": "sim",
                                                             "pediu_fechamento": "nao"}
    da_ia = {"vendedor": A, **{k: "nao_se_aplica" for k in av.ITENS_ROTEIRO}, "se_apresentou": "sim",
             "apresentou_a_moto": "sim", "pediu_fechamento": "nao"}
    part = av.participacao(c, ate=h(TER, 12))
    rpv = av.roteiro_por_vendedor(c, {"roteiro": rot, "roteiro_por_vendedor": [da_ia]}, part, ate=h(TER, 12))
    pela_regra = av.roteiro_por_vendedor(c, {"roteiro": rot}, part, ate=h(TER, 12))
    assert rpv["_fonte"] == "ia" and rpv[A]["apresentou_a_moto"] == "sim" and rpv[A]["qualificou_pagamento"] == "nao_se_aplica"
    assert rpv[B] == pela_regra[B] and rpv[B]["qualificou_pagamento"] == "sim" and rpv[B]["convidou_visita"] == "sim"
    assert rpv["_time"] == []
    eb = de(av.eventos_roteiro("rt", rpv, part, roteiro_conversa=rot), vendedor=B)[0]
    assert "pelas suas mensagens" in eb["motivo"] and eb["fonte"] == "regra"
    ea = de(av.eventos_roteiro("rt", rpv, part, roteiro_conversa=rot), vendedor=A)[0]
    assert "marcado pela IA" in ea["motivo"] and ea["fonte"] == "ia"


def test_eventos_de_venda_e_assistencia_e_venda_sem_dono():
    credito = {"v1": {"data": "2026-11-11", "fechou": C, "fonte": "revendamais", "assistencias": [A], "conferir": True,
                      "sem_dono": None},
               "v2": {"data": "2026-11-12", "fechou": None, "fonte": "revendamais", "assistencias": [B], "conferir": False,
                      "sem_dono": "Rafael Souza"}}
    eventos = av.eventos_vendas(credito)
    assert [(e["tipo"], e["vendedor"], e["resultado"]) for e in de(eventos, "v1")] == \
        [("venda", C, "ok"), ("assistencia", A, "ok")]
    assert "conferir" in de(eventos, "v1", "venda")[0]["motivo"]
    assert [(e["tipo"], e["vendedor"], e["resultado"]) for e in de(eventos, "v2")] == \
        [("venda", None, "time"), ("assistencia", B, "ok")]
    assert all(e["semana"] == SEMANA for e in eventos)


def test_id_do_evento_estavel():
    esperado = hashlib.sha1(f"{SEMANA}|resposta|c1|2026-11-10T10:00|{A}".encode("utf-8")).hexdigest()[:12]
    assert av.id_evento(SEMANA, "resposta", "c1", "2026-11-10T10:00", A) == esperado
    assert av.id_evento(SEMANA, "resposta", "c1", "2026-11-10T10:00", B) != esperado
    primeira, _, _ = ocorrencias([troca()])
    segunda, _, _ = ocorrencias([troca()])
    assert [e["id"] for e in primeira] == [e["id"] for e in segunda]
    assert len({e["id"] for e in primeira}) == len(primeira)
    for tipo in ("resposta_fora", "retomada", "esquecido", "abandonado", "venda", "assistencia"):   # com o `quando`
        assert av.id_evento(SEMANA, tipo, "c1", "2026-11-11", A) == \
            hashlib.sha1(f"{SEMANA}|{tipo}|c1|2026-11-11|{A}".encode("utf-8")).hexdigest()[:12]


def test_id_do_checklist_nao_muda_quando_a_pessoa_escreve_de_novo():
    """O checklist é um evento só por pessoa e conversa na semana: o id não leva o `quando` (a última mensagem da
    pessoa), senão a contestação feita na semana aberta ficava órfã quando ela escrevia de novo."""
    rot = {k: "nao_se_aplica" for k in av.ITENS_ROTEIRO} | {"se_apresentou": "sim", "pediu_fechamento": "nao"}

    def evento_de_a(c, ate):
        part = av.participacao(c, ate=ate)
        rpv = av.roteiro_por_vendedor(c, {"roteiro": rot}, part, ate=ate)
        return de(av.eventos_roteiro("rt", rpv, part, roteiro_conversa=rot), vendedor=A)[0]
    c = _troca_roteiro()
    antes = evento_de_a(c, h(TER, 12))
    assert antes["id"] == hashlib.sha1(f"{SEMANA}|roteiro|rt|{A}".encode("utf-8")).hexdigest()[:12]
    cont = {"k1": {"evento": antes["id"], "vendedor": A, "motivo": "pedi o fechamento por telefone",
                   "criado_em": "2026-11-10T13:00", "status": "pendente"}}
    c["mensagens"].append(V(h(QUA, 10), "Conseguiu ver as fotos que mandei?"))   # A escreve de novo na mesma semana
    depois = evento_de_a(c, h(QUA, 12))
    assert depois["quando"] != antes["quando"] and depois["id"] == antes["id"]
    assert av.aplicar_contestacoes([depois], cont)[0]["contestacao"] == {"id": "k1", "status": "pendente"}


# ── 3. agregação, congelamento e contestação ────────────────────────────────────────────────────────────────────

def _ev(tipo, vendedor, resultado, chat="c1", semana=SEMANA, quando="2026-11-10T10:00", peso=1, **extra):
    return av.evento(semana, vendedor, tipo, chat, quando, resultado, "motivo de teste", peso, **extra)


def _semana_base():
    return [_ev("resposta", A, "ok"), _ev("resposta_fora", A, "fora", chat="c2", peso=0.5),
            _ev("resposta_fora", B, "fora", chat="c2", peso=0.5), _ev("resposta_fora", None, "time", chat="c3"),
            _ev("retomada", A, "ok", chat="c4", como="mensagem"), _ev("retomada", A, "ok", chat="c5", como="registro"),
            _ev("retomada", A, "ok", chat="c6", como="registro"), _ev("retomada_fora", B, "fora", chat="c7"),
            _ev("esquecido", B, "fora", chat="c8"), _ev("esquecido", B, "time", chat="c9"),
            _ev("abandonado", A, "fora", chat="c8"),
            _ev("roteiro", A, "fora", chat="c10", itens={"se_apresentou": "sim", "pediu_fechamento": "nao"}),
            _ev("roteiro", None, "time", chat="c10", itens={"se_apresentou": "sim", "pediu_fechamento": "nao",
                                                             "convidou_visita": "sim"}),
            _ev("venda", C, "ok", chat="c11", quando="2026-11-11"), _ev("assistencia", A, "ok", chat="c11", quando="2026-11-11"),
            _ev("venda", None, "time", chat="c12", quando="2026-11-12")]


def test_agregar_no_formato_da_spec():
    ag = av.agregar(_semana_base())
    a, b = ag["vendedores"][A][SEMANA], ag["vendedores"][B][SEMANA]
    assert a["resposta"] == [1, 1.5] and b["resposta"] == [0, 0.5]
    assert a["retomada"] == [1, 3]                 # registro sem mensagem: no máximo 1 a cada 2 com mensagem
    assert b["retomada"] == [0, 1] and b["esquecidos"] == 1 and a["abandonados"] == 1
    assert a["atendimento"] == {"feitos": 1, "aplicaveis": 2, "itens": {**{i: [0, 0] for i in av.ITENS_ROTEIRO},
                                                                         "se_apresentou": [1, 1], "pediu_fechamento": [0, 1]}}
    assert a["vendas"] == {"fechadas": 0, "assistencias": 1}
    assert ag["vendedores"][C][SEMANA]["vendas"] == {"fechadas": 1, "assistencias": 0}
    t = ag["time"][SEMANA]
    assert t["resposta"] == [1, 3] and t["retomada"] == [3, 4] and t["vendas"] == 2 and t["sem_dono"] == 1
    assert t["atendimento"]["feitos"] == 2 and t["atendimento"]["aplicaveis"] == 3
    assert t["abandonados"] == 1 and t["esquecidos"] == 2


def test_semana_fechada_nao_muda_e_guarda_12_semanas():
    eventos = _semana_base()
    estado = av.congelar({}, eventos, fechar=[SEMANA], agora=h(SEG + timedelta(days=7), 12, 5))
    congelada = estado["semanas"][SEMANA]
    assert congelada["vendedores"][A]["resposta"] == [1, 1.5] and congelada["fechada_em"] == "2026-11-16T12:05"
    # na rodada seguinte os registros mudaram (ex.: mensagem apagada): a semana fechada continua igual
    outro = av.congelar(estado, [_ev("resposta_fora", A, "fora", chat="c99")], fechar=[SEMANA], agora=h(SEG, 13) + timedelta(days=8))
    assert outro["semanas"][SEMANA] == congelada
    # a 13ª semana sai
    velhas = {"versao": 1, "semanas": {(date(2026, 8, 3) + timedelta(days=7 * k)).isoformat(): {"vendedores": {}, "time": {},
                                                                                               "eventos": []}
                                      for k in range(14)}}
    podado = av.congelar(velhas, [], fechar=[], agora=h(SEG, 12))
    assert len(podado["semanas"]) == 12 and min(podado["semanas"]) == "2026-08-17"


def test_venda_que_chega_depois_do_fechamento_entra_na_semana_fechada_uma_vez():
    """Venda registrada (ou ligada à conversa) depois de a semana fechar conta na semana da data da venda: entra na
    semana congelada só acrescentando, marcada "chegou depois", sem mudar o resto; rodar de novo não duplica."""
    eventos = _semana_base()
    estado = av.congelar({}, eventos, fechar=[SEMANA], agora=h(SEG + timedelta(days=7), 12, 5))
    antes = copy.deepcopy(estado["semanas"][SEMANA])
    tardias = [_ev("venda", B, "ok", chat="c20", quando="2026-11-13"),
               _ev("assistencia", A, "ok", chat="c20", quando="2026-11-13"),
               _ev("venda", None, "time", chat="c21", quando="2026-11-13", individual=False)]
    novo = av.congelar(estado, eventos + tardias, fechar=[SEMANA], agora=h(SEG + timedelta(days=8), 12))
    reg = novo["semanas"][SEMANA]
    assert reg["vendedores"][B]["vendas"] == {"fechadas": 1, "assistencias": 0}
    assert reg["vendedores"][A]["vendas"] == {"fechadas": 0, "assistencias": 2}
    assert reg["time"]["vendas"] == antes["time"]["vendas"] + 2 and reg["time"]["sem_dono"] == antes["time"]["sem_dono"] + 1
    for v in (A, B):   # o resto da semana não muda
        assert {k: x for k, x in reg["vendedores"][v].items() if k != "vendas"} == \
            {k: x for k, x in antes["vendedores"][v].items() if k != "vendas"}
    assert {k: x for k, x in reg["time"].items() if k not in ("vendas", "sem_dono")} == \
        {k: x for k, x in antes["time"].items() if k not in ("vendas", "sem_dono")}
    tardia = de(reg["eventos"], "c20", "venda", B)[0]
    assert tardia["chegou_depois"] is True and "chegou depois" in tardia["motivo"]
    assert reg["eventos"][:len(antes["eventos"])] == antes["eventos"]
    # a mesma rodada de novo não duplica
    assert av.congelar(novo, eventos + tardias, fechar=[SEMANA], agora=h(SEG + timedelta(days=9), 12)) == novo
    # na tela, a semana fechada mostra a venda que chegou depois
    semanas = [date(2026, 11, 16), date(2026, 11, 9)]
    bloco = av.montar_bloco(novo, eventos + tardias, semanas, h(SEG + timedelta(days=9), 12), pessoas=[A, B, C])
    linha = bloco["vendedores"][B]["semanas"][1]
    assert linha["fechada"] and linha["vendas"]["fechadas"] == 1 and not linha["corrigida"]
    assert [e["chat_id"] for e in bloco["vendedores"][B]["eventos"] if e.get("chegou_depois")] == ["c20"]
    assert bloco["time"]["semanas"][1]["vendas"] == antes["time"]["vendas"] + 2


def test_contestacao_aceita_corrige_so_aquela_pessoa():
    eventos = _semana_base()
    estado = av.congelar({}, eventos, fechar=[SEMANA], agora=h(SEG + timedelta(days=7), 12, 5))
    falta_a = de(estado["semanas"][SEMANA]["eventos"], "c2", "resposta_fora", A)[0]
    roteiro_a = de(estado["semanas"][SEMANA]["eventos"], "c10", "roteiro", A)[0]
    cont = {"k1": {"evento": falta_a["id"], "vendedor": A, "motivo": "estava em test ride", "criado_em": "2026-11-17T09:00",
                   "status": "aceita", "decidido_por": "gerente", "decidido_em": "2026-11-17T10:00", "nota": "ok"},
            "k2": {"evento": roteiro_a["id"], "vendedor": A, "motivo": "pedi o fechamento por telefone",
                   "criado_em": "2026-11-17T09:00", "status": "aceita", "decidido_por": "gerente",
                   "decidido_em": "2026-11-17T10:00", "nota": ""},
            "k3": {"evento": falta_a["id"], "vendedor": B, "motivo": "não é meu", "criado_em": "2026-11-17T09:00",
                   "status": "aceita"}}   # B não pode contestar evento de A
    novo = av.congelar(estado, eventos, fechar=[SEMANA], agora=h(SEG + timedelta(days=8), 12), contestacoes=cont)
    sa, sb = novo["semanas"][SEMANA]["vendedores"][A], novo["semanas"][SEMANA]["vendedores"][B]
    assert sa["corrigida"] is True and sa["resposta"] == [1, 1.0]
    assert sa["atendimento"]["feitos"] == 1 and sa["atendimento"]["aplicaveis"] == 1   # o "não" contestado sai
    assert sb == estado["semanas"][SEMANA]["vendedores"][B] and sb["corrigida"] is False
    assert novo["semanas"][SEMANA]["time"] == estado["semanas"][SEMANA]["time"]
    ev = de(novo["semanas"][SEMANA]["eventos"], "c2", "resposta_fora", A)[0]
    assert ev["resultado"] == "time" and ev["resultado_original"] == "fora" and ev["contestacao"]["status"] == "aceita"
    # de novo: não aplica duas vezes
    assert av.congelar(novo, eventos, fechar=[SEMANA], agora=h(SEG + timedelta(days=9), 12), contestacoes=cont) == novo


def test_contestacao_aceita_do_checklist_vale_nas_semanas_seguintes():
    """O passo "não" tirado por contestação aceita não volta a pesar quando a conversa continua na semana seguinte."""
    antes = [_ev("roteiro", A, "fora", chat="c10", itens={"se_apresentou": "sim", "pediu_fechamento": "nao"})]
    estado = av.congelar({}, antes, fechar=[SEMANA], agora=h(SEG + timedelta(days=7), 12, 5))
    cont = {"k1": {"evento": antes[0]["id"], "vendedor": A, "motivo": "pedi o fechamento por telefone",
                   "criado_em": "2026-11-17T09:00", "status": "aceita"}}
    estado = av.congelar(estado, antes, fechar=[SEMANA], agora=h(SEG + timedelta(days=8), 12), contestacoes=cont)
    assert estado["semanas"][SEMANA]["vendedores"][A]["atendimento"]["aplicaveis"] == 1
    semanas = [date(2026, 11, 16) - timedelta(days=7 * k) for k in range(12)]

    def semana_atual(itens):
        depois = [_ev("roteiro", A, "fora", chat="c10", semana="2026-11-16", quando="2026-11-17T10:00", itens=itens)]
        bloco = av.montar_bloco(estado, depois, semanas, h(SEG + timedelta(days=8), 13), cont, pessoas=[A])
        return bloco["vendedores"][A]["semanas"][0]["atendimento"]
    atual = semana_atual({"se_apresentou": "sim", "pediu_fechamento": "nao", "convidou_visita": "sim"})
    assert atual["itens"]["pediu_fechamento"] == [0, 0]       # a correção aceita não é desfeita
    assert atual["feitos"] == 1 and atual["aplicaveis"] == 1   # só o convite, que é novo
    # o passo que passou a "sim" conta normalmente
    assert semana_atual({"se_apresentou": "sim", "pediu_fechamento": "sim"})["itens"]["pediu_fechamento"] == [1, 1]


def test_contestacao_pendente_recusada_e_prazo():
    eventos = _semana_base()
    falta = de(eventos, "c2", "resposta_fora", A)[0]
    cont = {"k1": {"evento": falta["id"], "vendedor": A, "motivo": "x", "criado_em": "2026-11-17T09:00", "status": "pendente"}}
    aplicados = av.aplicar_contestacoes(eventos, cont)
    ev = de(aplicados, "c2", "resposta_fora", A)[0]
    assert ev["resultado"] == "fora" and ev["contestacao"] == {"id": "k1", "status": "pendente"}
    assert de(eventos, "c2", "resposta_fora", A)[0].get("contestacao") is None   # não altera a lista original
    assert av.contestavel(falta, h(SEG + timedelta(days=14), 11, 59)) is True
    assert av.contestavel(falta, h(SEG + timedelta(days=14), 12, 1)) is False     # 7 dias depois de a semana fechar
    assert av.contestavel(de(eventos, "c1", "resposta", A)[0], h(TER, 12)) is False   # acerto não se contesta
    assert av.contestavel(de(eventos, "c3", "resposta_fora", None)[0], h(TER, 12)) is False


def test_validar_contestacoes():
    bruto = {"k1": {"evento": "abc123abc123", "vendedor": A, "motivo": "x" * 400, "criado_em": "2026-11-17T09:00",
                    "status": "aceita", "nota": "y" * 400},
             "k2": {"evento": "abc123abc123", "vendedor": A, "status": "talvez"},
             "k3": "lixo", "k4": {"vendedor": A, "status": "pendente"}}
    v = av.validar_contestacoes(bruto)
    assert set(v) == {"k1"} and len(v["k1"]["motivo"]) == 300 and len(v["k1"]["nota"]) == 300


def test_bloco_no_formato_da_spec_10():
    eventos = _semana_base()
    agora = h(SEG + timedelta(days=7), 12, 5)
    extras = {(A, SEMANA): {"t1_p50": 6.0, "ritmo": [3, 4]}}
    # os informativos da semana fechada são os congelados com ela (como o 03 faz)
    estado = av.congelar({}, eventos, fechar=[SEMANA], agora=agora, extras=extras, extras_time={SEMANA: {"fila_noite": [1, 2]}})
    semana_atual = [_ev("resposta", A, "ok", chat="n1", semana="2026-11-16", quando="2026-11-16T10:00")]
    semanas = [date(2026, 11, 16) - timedelta(days=7 * k) for k in range(12)]
    bloco = av.montar_bloco(estado, semana_atual, semanas, agora, pessoas=[A, B, C], extras=extras,
                            extras_time={SEMANA: {"fila_noite": [1, 2]}}, nomes_sem_dono=["Rafael Souza"],
                            faixas={"resposta": [0.25, 0.35, 0.45], "retomada": [0.05, 0.10, 0.20]})
    assert bloco["versao"] == 1 and bloco["semanas"][0] == "2026-11-16" and len(bloco["semanas"]) == 12
    assert bloco["regras"]["itens_roteiro"] == list(av.ITENS_ROTEIRO) and bloco["regras"]["contestacao_dias"] == 7
    assert bloco["regras"]["faixas"]["resposta"] == [0.25, 0.35, 0.45]
    va = bloco["vendedores"][A]
    assert [s["inicio"] for s in va["semanas"]][:2] == ["2026-11-16", SEMANA]
    atual, fechada = va["semanas"][0], va["semanas"][1]
    assert atual["fechada"] is False and atual["resposta"] == [1, 1]
    assert fechada["fechada"] is True and fechada["corrigida"] is False and fechada["resposta"] == [1, 1.5]
    assert fechada["t1_p50"] == 6.0 and fechada["ritmo"] == [3, 4]
    assert va["semanas"][5]["resposta"] == [0, 0]                      # semana sem nada: zeros
    assert {e["semana"] for e in va["eventos"]} == {"2026-11-16", SEMANA}   # só as 2 últimas semanas
    assert all("contestavel" in e for e in va["eventos"])
    assert bloco["time"]["semanas"][1]["fila_noite"] == [1, 2] and bloco["time"]["semanas"][1]["fechada"] is True
    assert bloco["nomes_sem_dono"] == ["Rafael Souza"]
    assert set(bloco["vendedores"]) == {A, B, C}


def test_checklist_de_conversa_que_continua_nao_conta_duas_vezes():
    antes = [_ev("roteiro", A, "fora", chat="c10", itens={"se_apresentou": "sim", "pediu_fechamento": "nao"}),
             _ev("roteiro", None, "time", chat="c10", itens={"se_apresentou": "sim", "pediu_fechamento": "nao"})]
    estado = av.congelar({}, antes, fechar=[SEMANA], agora=h(SEG + timedelta(days=7), 12, 5))
    assert estado["semanas"][SEMANA]["roteiro_time"] == {"c10": {"se_apresentou": "sim", "pediu_fechamento": "nao"}}
    assert all(e["vendedor"] for e in estado["semanas"][SEMANA]["eventos"])   # do time, só o resumo por conversa
    itens = {"se_apresentou": "sim", "pediu_fechamento": "sim", "convidou_visita": "sim"}
    depois = [_ev("roteiro", A, "ok", chat="c10", semana="2026-11-16", quando="2026-11-17T10:00", itens=itens),
              _ev("roteiro", None, "time", chat="c10", semana="2026-11-16", quando="2026-11-17T10:00", itens=itens)]
    semanas = [date(2026, 11, 16) - timedelta(days=7 * k) for k in range(12)]
    bloco = av.montar_bloco(estado, depois, semanas, h(SEG + timedelta(days=8), 12), pessoas=[A])
    atual = bloco["vendedores"][A]["semanas"][0]["atendimento"]
    # se_apresentou já contou na semana fechada; o pedido de fechamento que virou "sim" e o convite contam agora
    assert atual["feitos"] == 2 and atual["aplicaveis"] == 2 and atual["itens"]["se_apresentou"] == [0, 0]
    time_ = bloco["time"]["semanas"][0]["atendimento"]
    assert time_["feitos"] == 2 and time_["aplicaveis"] == 2


# ── 4. nenhum dado do cliente ───────────────────────────────────────────────────────────────────────────────────

def test_eventos_estado_e_bloco_sem_dado_do_cliente():
    c = conv("priv", L(h(TER, 10), f"Oi, sou a {CLIENTE}, meu telefone é {TELEFONE}"),
             V(h(TER, 10, 5), f"Oi {CLIENTE}! Está R$ 31.900, com 9.000 km."), L(h(TER, 10, 30), "Aceita troca? CPF 123.456.789-09"),
             V(h(QUA, 9), "Aceitamos, qual o ano?", autor=B))
    eventos, _, _ = ocorrencias([c])
    rot = {k: "nao" for k in av.ITENS_ROTEIRO}
    part = av.participacao(c, ate=h(QUA, 12))
    eventos += av.eventos_roteiro("priv", av.roteiro_por_vendedor(c, {"roteiro": rot}, part, ate=h(QUA, 12)), part,
                                  roteiro_conversa=rot)
    eventos += av.eventos_vendas(av.credito_vendas({}, {"priv": {"status": "confirmada", "data": "2026-11-11", "vendedor": B,
                                                                 "obs": CLIENTE}}, {"priv": c}, av.indice_de_nomes([A, B])))
    estado = av.congelar({}, eventos, fechar=[SEMANA], agora=h(SEG + timedelta(days=7), 12, 5))
    bloco = av.montar_bloco(estado, eventos, [date(2026, 11, 9)], h(SEG + timedelta(days=7), 12, 5), pessoas=[A, B])
    texto = json.dumps([eventos, estado, bloco], ensure_ascii=False).lower()
    for proibido in ("joana", "teixeira", "99876", "5432", "123.456", "troca?", "telefone"):
        assert proibido not in texto
