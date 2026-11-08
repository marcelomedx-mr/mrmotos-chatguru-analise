# -*- coding: utf-8 -*-
"""Avaliação do atendimento (avaliacao.py, spec 018): nomes entre sistemas, participação de cada vendedor na conversa,
checklist por vendedor (IA, vendedor único e regra de evidência) e crédito da venda (quem fechou e assistências).
Conversas montadas à mão com nomes inventados (como no tests/sintetico.py)."""

import os
from datetime import date, datetime, timedelta

from conftest import carregar

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
av = carregar(os.path.join(RAIZ, "avaliacao.py"), "avaliacao_teste")

A = "Bruna Costa - Consultora de Vendas MR Motos"
B = "Rafael Dias - Consultor de Vendas"
C = "Supervisão de Vendas - Otávio Prado"
PAINEL = [A, B, C, "Equipe (app do Instagram)"]
SEG = datetime(2026, 11, 9)          # seg 09/11 a sáb 14/11, sem feriado
TER, QUA, QUI, SEX, SAB = (SEG + timedelta(days=k) for k in range(1, 6))
ITENS = list(av.ITENS_ROTEIRO)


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


def roteiro(**valores):
    base = {k: "nao_se_aplica" for k in ITENS}
    base.update(valores)
    return base


# ── 1. nomes ────────────────────────────────────────────────────────────────────────────────────────────────────

def test_tokens_do_nome_sem_cargo_nem_palavra_curta():
    assert av.tokens_do_nome(C) == {"otavio", "prado"}
    assert av.tokens_do_nome(A) == {"bruna", "costa"}
    assert av.tokens_do_nome("Caio Mendes Vendedor") == {"caio", "mendes"}
    assert av.tokens_do_nome("Equipe (app do Instagram)") == set()
    assert av.tokens_do_nome("Ana Li") == set()   # menos de 4 letras não identifica ninguém


def test_nome_canonico_pelo_token_unico():
    indice = av.indice_de_nomes(PAINEL)
    assert av.nome_canonico(B, indice) == (B, "painel")
    assert av.nome_canonico("RAFAEL AUGUSTO DIAS", indice) == (B, "token")
    assert av.nome_canonico("Otávio Henrique Prado de Andrade", indice) == (C, "token")
    assert av.nome_canonico("Bruna Ferreira Costa", indice) == (A, "token")


def test_nome_ambiguo_fica_sem_dono_e_sem_par_ganha_com_o_proprio_nome():
    indice = av.indice_de_nomes(PAINEL + ["Rafael Lima"])
    assert av.nome_canonico("Rafael Souza", indice) == (None, "ambiguo")          # dois Rafael no painel
    assert av.nome_canonico("Rafael Lima Dias", indice) == (None, "ambiguo")      # 2 palavras em cada: empate
    assert av.nome_canonico("Rafael Augusto Dias", indice) == (B, "token")        # 2 tokens contra 1: único melhor
    assert av.nome_canonico("Gustavo Pereira Neves", indice) == ("Gustavo Pereira Neves", "sem_par")
    assert av.nome_canonico("", indice) == (None, "vazio")
    assert av.nome_canonico("Equipe (app do Instagram)", indice) == (None, "sem_pessoa")


def test_mapa_do_gerente_vale_antes_do_token():
    mapa = {"versao": 1, "pessoas": {B: {"revendamais": ["Rafael Souza"], "sellflux": ["Rafa"], "outros": []}}}
    indice = av.indice_de_nomes(PAINEL + ["Rafael Lima"], mapa)
    assert av.nome_canonico("RAFAEL SOUZA", indice) == (B, "mapa")
    assert av.nome_canonico("Rafa", indice) == (B, "mapa")
    # pessoa do mapa que ainda não escreveu no painel também vale como nome canônico
    indice = av.indice_de_nomes([A], {"versao": 1, "pessoas": {"Gustavo Neves": {"revendamais": ["Gustavo Pereira Neves"]}}})
    assert av.nome_canonico("Gustavo Pereira Neves", indice) == ("Gustavo Neves", "mapa")


def test_apelido_do_mapa_vence_autor_das_conversas_do_sellflux():
    """O 03 monta o índice com todos os autores, inclusive os das conversas do Instagram (sf_), que vêm com outro nome.
    Só logins e autores do ChatGuru são certamente nomes do painel (`fortes`): o apelido do mapa vence os outros."""
    sf = "Rafa Instagram"
    mapa = {"versao": 1, "pessoas": {B: {"revendamais": [], "sellflux": [sf], "outros": ["Rafinha Vendas"]}}}
    indice = av.indice_de_nomes(PAINEL + [sf, "Rafinha Vendas"], mapa, fortes=[A, B, C])
    assert av.nome_canonico(sf, indice) == (B, "mapa")
    assert av.nome_canonico("Rafinha Vendas", indice) == (B, "mapa")
    assert sf not in indice["canonicos"] and "Rafinha Vendas" not in indice["canonicos"]
    c = conv("sf_1", L(h(TER, 10), "Tem a MT-03?"), V(h(TER, 10, 5), "Tem sim, R$ 31.900.", autor=sf),
             V(h(TER, 10, 30), "Quer ver o vídeo dela?", autor=B))
    assert set(av.participacao(c, ate=h(TER, 12), indice=indice)) == {B}
    # login ou autor do ChatGuru com o mesmo nome de um apelido continua sendo quem é
    indice = av.indice_de_nomes(PAINEL + [sf], mapa, fortes=[A, B, C, sf])
    assert av.nome_canonico(sf, indice) == (sf, "painel")
    # sem `fortes` (todos os nomes valem como do painel), como antes
    assert av.nome_canonico(sf, av.indice_de_nomes(PAINEL + [sf], mapa)) == (sf, "painel")


def test_o_03_marca_como_fortes_so_logins_e_autores_do_chatguru():
    m03 = carregar(os.path.join(RAIZ, "scripts", "03_analisar_conversas.py"), "analise_nomes_fortes")
    convs = [conv("wa1", L(h(TER, 10), "Oi"), V(h(TER, 10, 5), "Oi!", autor=A), V(h(TER, 10, 6), "", autor="IA SellFlux", tipo="template")),
             conv("sf_1", L(h(TER, 11), "Oi"), V(h(TER, 11, 5), "Oi!", autor="Rafa Instagram"))]
    assert m03.nomes_fortes(convs, {B}) == {A, B}


def test_validar_mapa_descarta_o_que_nao_e_do_formato():
    assert av.validar_mapa(None) == {"versao": 1, "pessoas": {}}
    bruto = {"versao": 1, "pessoas": {B: {"revendamais": ["Rafael Souza", 3, ""], "sellflux": "Rafa", "x": ["y"]},
                                      "": {"revendamais": ["z"]}, "Caio": "errado"}}
    assert av.validar_mapa(bruto) == {"versao": 1, "pessoas": {B: {"revendamais": ["Rafael Souza"], "sellflux": [],
                                                                  "outros": []}}}


def test_propor_mapa_cruza_revendamais_sellflux_e_lista_quem_ficou_sem_dono():
    alias = {"74001": {"sellflux": "Bruna", "painel": "Bruna"}, "74002": {"sellflux": "Rafael D.", "painel": B},
             "74003": "Otávio Prado", "app": {"painel": ""}, "_como_preencher": "texto"}
    externos = {"revendamais": ["BRUNA FERREIRA COSTA", "Rafael Augusto Dias", "Rafael Souza", "Gustavo Pereira Neves"],
                "outros": ["Otávio Prado"]}
    atual = {"versao": 1, "pessoas": {A: {"revendamais": ["Bruna da Loja"], "sellflux": [], "outros": []}}}
    r = av.propor_mapa(PAINEL + ["Rafael Lima"], externos, alias=alias, mapa_atual=atual)
    pessoas = r["mapa"]["pessoas"]
    assert r["mapa"]["versao"] == 1
    assert "Equipe (app do Instagram)" not in pessoas
    assert pessoas[A]["revendamais"] == ["Bruna da Loja", "BRUNA FERREIRA COSTA"]   # o que o gerente escreveu fica
    assert pessoas[A]["sellflux"] == ["Bruna"]
    assert pessoas[B]["revendamais"] == ["Rafael Augusto Dias"] and pessoas[B]["sellflux"] == ["Rafael D."]
    assert pessoas[C]["sellflux"] == ["Otávio Prado"] and pessoas[C]["outros"] == ["Otávio Prado"]
    assert pessoas["Rafael Lima"] == {"revendamais": [], "sellflux": [], "outros": []}
    assert r["ambiguos"] == {"Rafael Souza": ["Rafael Dias - Consultor de Vendas", "Rafael Lima"]}
    assert r["sem_par"] == {"revendamais": ["Gustavo Pereira Neves"]}
    assert r["cobertura"]["revendamais"] == {"nomes": 4, "com_dono": 2}


# ── 2. participação ─────────────────────────────────────────────────────────────────────────────────────────────

def test_participacao_conta_so_mensagem_humana_e_conteudo():
    c = conv("p", L(h(TER, 10), "Tem a MT-03?"), V(h(TER, 10, 2), "Oi! Já te respondo"),
             V(h(TER, 10, 5), "Está R$ 31.900, revisada."), V(h(TER, 10, 6), "", tipo="image"),
             V(h(TER, 10, 7), "Olá! Em breve retornamos.", tipo="template"),
             V(h(TER, 10, 8), "Está R$ 31.900.", status="Erro"), V(h(TER, 11), "Temos outra parecida", autor=B))
    p = av.participacao(c, ate=h(TER, 12))
    assert set(p) == {A, B}
    assert p[A]["mensagens"] == 3 and p[A]["com_conteudo"] == 2
    assert p[A]["primeira"] == "2026-11-10T10:02" and p[A]["ultima"] == "2026-11-10T10:06"
    assert p[A]["substancial"] is True
    assert p[B]["mensagens"] == 1 and p[B]["substancial"] is False   # cobriu com uma mensagem: não é cobrado


def test_participacao_responsavel_por_um_dia_trabalhado_e_folga():
    # A responde na segunda e some; ninguém escreve na terça; B assume na quarta. A foi o responsável a terça inteira.
    c = conv("d", L(h(SEG, 10), "Tem a MT-03?"), V(h(SEG, 10, 5), "Está R$ 31.900."), L(h(SEG, 10, 30), "Aceita troca?"),
             V(h(QUA, 9), "Aceitamos, qual a sua moto?", autor=B))
    p = av.participacao(c, ate=h(QUA, 12))
    assert p[A]["com_conteudo"] == 1 and p[A]["dias_responsavel"] == 1 and p[A]["substancial"] is True
    assert p[B]["dias_responsavel"] == 0 and p[B]["substancial"] is False
    folga = av.participacao(c, ate=h(QUA, 12), trabalhou=lambda v, d: not (v == A and d == TER.date()))
    assert folga[A]["dias_responsavel"] == 0 and folga[A]["substancial"] is False
    # a cobertura das 17h até a manhã seguinte não é um dia inteiro
    cobre = conv("c", L(h(SEG, 16), "Tem a MT-03?"), V(h(SEG, 17), "Está R$ 31.900.", autor=B),
                 V(h(TER, 8, 30), "Bom dia! Ela está revisada, quer ver fotos?"), V(h(TER, 9), "", tipo="image"))
    assert av.participacao(cobre, ate=h(TER, 12))[B]["dias_responsavel"] == 0


def test_conversa_parada_com_cliente_satisfeito_nao_e_dia_de_responsavel():
    # A respondeu e o cliente se despediu: os dias seguintes, parados, não cobram A (amostra conferida, 08/11)
    c = conv("p", L(h(SEG, 10), "Tem a MT-03?"), V(h(SEG, 10, 5), "Já foi vendida, entrando outra te aviso."),
             L(h(SEG, 10, 6), "ok, obrigado"), L(h(SEX, 10), "Chegou alguma MT-03?"),
             V(h(SEX, 10, 30), "Ainda não, te aviso assim que chegar.", autor=B))
    p = av.participacao(c, ate=h(SAB, 11))
    assert p[A]["dias_responsavel"] == 0 and p[A]["substancial"] is False


def test_participacao_transferencia_do_gerente():
    c = conv("t", L(h(SEG, 10), "Tem a MT-03?"), V(h(SEG, 10, 5), "Está R$ 31.900."), L(h(SEG, 10, 30), "Aceita troca?"),
             L(h(QUA, 10), "E aí?"))
    ajuste = {"campos": {"responsavel": B}, "em": "2026-11-09T12:00", "por": "gerente"}
    p = av.participacao(c, ajuste=ajuste, ate=h(QUA, 12))
    # transferido ao meio-dia de segunda: a terça inteira foi de B, que não escreveu nada
    assert p[B]["mensagens"] == 0 and p[B]["dias_responsavel"] == 1 and p[B]["substancial"] is True
    assert p[A]["dias_responsavel"] == 0


def test_participacao_sem_pessoa_e_nomes_do_indice():
    c = conv("sf_1", L(h(TER, 10), "Tem a MT-03?"), V(h(TER, 10, 5), "Está R$ 31.900.", autor="Equipe (app do Instagram)"),
             V(h(TER, 10, 9), "Ela tem 8.000 km.", autor="Bruna"))
    mapa = {"versao": 1, "pessoas": {A: {"sellflux": ["Bruna"]}}}
    p = av.participacao(c, ate=h(TER, 12), indice=av.indice_de_nomes(PAINEL, mapa))
    assert set(p) == {A}


# ── 3. checklist por vendedor ───────────────────────────────────────────────────────────────────────────────────

def _troca():
    """A se apresenta, manda foto e detalhes; o cliente pergunta da entrada e fica sem resposta; B assume no dia seguinte,
    qualifica o pagamento e convida para a visita."""
    return conv("troca",
                L(h(SEG, 10), "Oi, tem a CB 500?"),
                V(h(SEG, 10, 5), "Bom dia! Aqui é a Bruna, da MR Motos."),
                V(h(SEG, 10, 6), "", tipo="image"),
                V(h(SEG, 10, 7), "Está com 12.000 km, revisada e com laudo aprovado."),
                L(h(SEG, 10, 30), "Gostei, qual o valor da entrada?"),
                V(h(SEG, 11), "Olá! Em breve retornamos. Faça já sua simulação de financiamento!", autor=C, tipo="template"),
                V(h(TER, 9), "Bom dia! Vai financiar ou pagar à vista? Tem moto na troca?", autor=B),
                L(h(TER, 9, 10), "Financiar, sem troca"),
                V(h(TER, 9, 15), "Vem ver a moto aqui na loja amanhã? Faço um test ride com você.", autor=B),
                L(h(TER, 9, 20), "Vou ver"))


ROTEIRO_TROCA = roteiro(se_apresentou="sim", qualificou_pagamento="sim", apresentou_a_moto="sim", ofereceu_simulacao="sim",
                        convidou_visita="sim", pediu_fechamento="nao")


def test_regra_de_evidencia_da_cada_passo_a_quem_fez():
    r = av.roteiro_por_vendedor(_troca(), {"roteiro": ROTEIRO_TROCA}, ate=h(TER, 12))
    assert r["_fonte"] == "regra"
    assert set(r) - {"_fonte", "_time"} == {A, B}     # a mensagem automática não põe ninguém na conversa
    a, b = r[A], r[B]
    assert a["se_apresentou"] == "sim" and a["apresentou_a_moto"] == "sim"
    assert b["qualificou_pagamento"] == "sim" and b["convidou_visita"] == "sim"
    # passo que a conversa teve e ninguém mostrou nas mensagens fica para o time (a automática não conta)
    assert "ofereceu_simulacao" in r["_time"]
    assert a["ofereceu_simulacao"] == b["ofereceu_simulacao"] == "nao_se_aplica"
    # passo que ninguém fez é cobrado de quem teve atendimento substancial
    assert a["pediu_fechamento"] == b["pediu_fechamento"] == "nao"
    # A teve a chance de qualificar o pagamento e de convidar antes de B; B chegou com a moto já apresentada
    assert a["qualificou_pagamento"] == "nao" and a["convidou_visita"] == "nao"
    assert b["apresentou_a_moto"] == "nao_se_aplica"
    # apresentar-se é de cada um: quem assume a conversa também se apresenta
    assert b["se_apresentou"] == "nao"
    assert all(a[k] == "nao_se_aplica" for k in ("ofereceu_alternativa", "fez_follow_up"))


def test_quem_so_cobriu_ganha_o_passo_mas_nao_perde_nada():
    c = conv("cobre", L(h(TER, 10), "Tem a MT-03?"), V(h(TER, 10, 5), "Está R$ 31.900, com 9.000 km e revisada."),
             V(h(TER, 10, 20), "Se quiser, financiamos: qual valor de entrada você tem?", autor=B),
             V(h(TER, 10, 30), "", tipo="image"), V(h(TER, 10, 31), "Mais fotos dela, quer vir ver?"))
    rot = roteiro(qualificou_pagamento="sim", apresentou_a_moto="sim", convidou_visita="sim", pediu_fechamento="nao")
    r = av.roteiro_por_vendedor(c, {"roteiro": rot}, ate=h(TER, 12))
    assert r[B]["qualificou_pagamento"] == "sim"
    assert r[B]["pediu_fechamento"] == "nao_se_aplica" and r[B]["convidou_visita"] == "nao_se_aplica"
    assert r[A]["pediu_fechamento"] == "nao" and r[A]["convidou_visita"] == "sim"


def test_conversa_de_um_vendedor_so_recebe_o_roteiro_inteiro():
    c = conv("u", L(h(TER, 10), "Tem a MT-03?"), V(h(TER, 10, 5), "Está R$ 31.900."), V(h(TER, 10, 6), "", tipo="image"))
    rot = roteiro(se_apresentou="nao", apresentou_a_moto="sim", ofereceu_simulacao="sim")
    r = av.roteiro_por_vendedor(c, {"roteiro": rot}, ate=h(TER, 12))
    assert r["_fonte"] == "unico" and r[A] == rot and r["_time"] == []


def test_checklist_da_ia_por_vendedor_vem_primeiro():
    pela_ia = [{"vendedor": A, **roteiro(se_apresentou="sim", apresentou_a_moto="sim", pediu_fechamento="nao")},
               {"vendedor": B, **roteiro(qualificou_pagamento="sim", pediu_fechamento="nao")},
               {"vendedor": "Fulano Que Não Escreveu", **roteiro(pediu_fechamento="sim")}]
    c = conv("ia", L(h(TER, 10), "Tem a MT-03?"), V(h(TER, 10, 5), "Está R$ 31.900."), V(h(TER, 10, 6), "", tipo="image"),
             V(h(TER, 11), "Vai financiar?", autor=B))
    r = av.roteiro_por_vendedor(c, {"roteiro": ROTEIRO_TROCA, "roteiro_por_vendedor": pela_ia}, ate=h(TER, 12))
    assert r["_fonte"] == "ia"
    assert set(r) - {"_fonte", "_time"} == {A, B}           # quem não aparece como autor é descartado
    assert r[A]["se_apresentou"] == "sim" and r[A]["pediu_fechamento"] == "nao"
    assert r[B]["qualificou_pagamento"] == "sim"
    assert r[B]["pediu_fechamento"] == "nao_se_aplica"      # B só cobriu: o "não" da IA não pesa para ele


def test_checklist_usa_a_revisao_do_gerente():
    c = conv("u", L(h(TER, 10), "Tem a MT-03?"), V(h(TER, 10, 5), "Está R$ 31.900."), V(h(TER, 10, 6), "", tipo="image"))
    rot = roteiro(apresentou_a_moto="nao")
    revisado = {"roteiro": rot, "revisao": {"por_gerente": True, "roteiro": roteiro(apresentou_a_moto="sim")}}
    assert av.roteiro_por_vendedor(c, revisado, ate=h(TER, 12))[A]["apresentou_a_moto"] == "sim"


def test_conversa_so_do_app_do_instagram_fica_para_o_time():
    c = conv("sf_2", L(h(TER, 10), "Tem a MT-03?"), V(h(TER, 10, 5), "Está R$ 31.900.", autor="Equipe (app do Instagram)"))
    r = av.roteiro_por_vendedor(c, {"roteiro": roteiro(apresentou_a_moto="sim")}, ate=h(TER, 12))
    assert r == {"_fonte": "time", "_time": ["apresentou_a_moto"]}


def test_evidencias_follow_up_e_falsos_conhecidos():
    c = conv("f", L(h(TER, 9), "Tem a MT-03?"), V(h(TER, 9, 5), "Está R$ 31.900, com chave reserva e manual."),
             V(h(TER, 10), "Olá! Conseguiu ver?", tipo="template"),          # automática não é de ninguém
             V(h(TER, 10, 30), "Ficou alguma dúvida?", autor=B),              # 1h25 calado: ainda não é follow-up
             V(h(TER, 11, 30), "O que achou da moto?", autor=B),              # 2h25: follow-up de B
             L(h(TER, 12), "Achei cara"), V(h(TER, 12, 5), "Estamos localizados no Setor Aeroporto."))
    e = av.evidencias(c)
    assert [v for _, v in e["fez_follow_up"]] == [B]
    assert e["pediu_fechamento"] == []                  # "chave reserva" é da ficha da moto
    assert e["convidou_visita"] == []                   # endereço sozinho não é convite
    assert [v for _, v in e["apresentou_a_moto"]] == [A]


def test_passo_que_a_regra_nao_acerta_vai_para_o_time():
    r = av.roteiro_por_vendedor(_troca(), {"roteiro": ROTEIRO_TROCA}, ate=h(TER, 12),
                                itens_regra=set(ITENS) - {"convidou_visita"})
    assert "convidou_visita" in r["_time"] and r[B]["convidou_visita"] == "nao_se_aplica"


# ── 4. venda e assistência ──────────────────────────────────────────────────────────────────────────────────────

def _venda_conv():
    return conv("v1", L(h(SEG, 10) - timedelta(days=40), "Tem a MT-03?"),
                V(h(SEG, 10) - timedelta(days=40), "Está R$ 31.900, revisada.", autor=B),   # 40 dias antes: não conta
                L(h(SEG, 10), "Ainda tem a MT-03?"), V(h(SEG, 10, 5), "Tem sim, R$ 31.900."),
                V(h(TER, 9), "Oi!", autor=B),                                                  # sem conteúdo: não conta
                L(h(TER, 10), "Vou passar aí amanhã"))


def test_venda_fechada_no_salao_por_quem_nunca_escreveu_e_assistencia():
    indice = av.indice_de_nomes(PAINEL)
    resultados = {"v1": {"venda_rm": {"data": "2026-11-11", "vendedor": "Otávio Henrique Prado", "metodo": "telefone",
                                      "confianca": "certo"}}}
    cred = av.credito_vendas(resultados, {}, {"v1": _venda_conv()}, indice)
    assert cred["v1"] == {"data": "2026-11-11", "fechou": C, "fonte": "revendamais", "assistencias": [A],
                          "conferir": False, "sem_dono": None}


def test_venda_do_painel_e_divergencia_com_o_revendamais():
    indice = av.indice_de_nomes(PAINEL)
    painel = {"v1": {"status": "confirmada", "data": "2026-11-12", "vendedor": B}}
    cred = av.credito_vendas({}, painel, {"v1": _venda_conv()}, indice)
    assert cred["v1"]["fechou"] == B and cred["v1"]["fonte"] == "painel" and cred["v1"]["assistencias"] == [A]
    rm = {"v1": {"venda_rm": {"data": "2026-11-11", "vendedor": "Bruna Ferreira Costa", "metodo": "nome", "confianca": "forte"}}}
    cred = av.credito_vendas(rm, painel, {"v1": _venda_conv()}, indice)
    assert cred["v1"]["fechou"] == A and cred["v1"]["conferir"] is True and cred["v1"]["data"] == "2026-11-11"
    assert cred["v1"]["assistencias"] == []   # B só mandou "Oi!" nos 30 dias antes da venda
    mesmo = {"v1": {"venda_rm": {**rm["v1"]["venda_rm"], "vendedor": "Rafael Augusto Dias"}}}
    assert av.credito_vendas(mesmo, painel, {"v1": _venda_conv()}, indice)["v1"]["conferir"] is False


def test_venda_provavel_pos_venda_e_negada_nao_contam():
    indice = av.indice_de_nomes(PAINEL)
    resultados = {"p": {"venda_rm": {"data": "2026-11-11", "vendedor": "Rafael Dias", "metodo": "moto", "confianca": "provavel"}},
                  "pv": {"venda_rm": {"data": "2026-11-11", "vendedor": "Rafael Dias", "metodo": "telefone",
                                      "confianca": "certo", "pos_venda": True}}}
    painel = {"n": {"status": "negada"}, "sem_data": {"status": "confirmada", "vendedor": B}}
    assert av.credito_vendas(resultados, painel, {}, indice) == {}


def test_nome_ambiguo_deixa_a_venda_so_com_o_time_e_sem_par_ganha():
    indice = av.indice_de_nomes(PAINEL + ["Rafael Lima"])
    rm = {"a": {"venda_rm": {"data": "2026-11-11", "vendedor": "Rafael Souza", "metodo": "telefone", "confianca": "certo"}},
          "s": {"venda_rm": {"data": "2026-11-11", "vendedor": "Gustavo Pereira Neves", "metodo": "revisado",
                             "confianca": "certo"}}}
    cred = av.credito_vendas(rm, {}, {}, indice)
    assert cred["a"]["fechou"] is None and cred["a"]["sem_dono"] == "Rafael Souza"
    assert cred["s"]["fechou"] == "Gustavo Pereira Neves" and cred["s"]["sem_dono"] is None
    assert av.nomes_sem_dono(cred) == ["Rafael Souza"]
