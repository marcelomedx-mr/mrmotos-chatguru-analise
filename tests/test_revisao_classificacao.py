# -*- coding: utf-8 -*-
"""Camada de revisão da classificação (revisao_classificacao.py): regras dos fatos, revisores, venda registrada e a
precedência IA < regras < revisor válido < venda registrada. Conversas montadas com tests/sintetico.py."""

import json
import os
import random
import shutil
from datetime import datetime, timedelta

import pytest

from conftest import carregar
import sintetico

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rv = carregar(os.path.join(RAIZ, "revisao_classificacao.py"), "revisao_classificacao_teste")
FORMATO = "%d-%m-%Y %H:%M:%S"


def nova(dias=5):
    c = sintetico.Conversa(random.Random(3), 0)
    c.t = (sintetico.REF - timedelta(days=dias)).replace(hour=10, minute=0, second=0)
    return c


def processada(c, chat_id="conversa-teste"):
    """A conversa do sintético no formato de dados/conversas_processadas.json (como o 01 grava)."""
    msgs = []
    for m in sorted(c.msgs, key=lambda m: datetime.strptime(m["Criado em"], FORMATO)):
        lead = m["Autor"] == "N/D"
        texto = m["Texto"] or ""
        if not lead and texto.startswith("*"):   # o 01 tira a assinatura "*Nome:*\n"
            texto = texto.split("\n", 1)[1] if "\n" in texto else ""
        msgs.append({"autor": "LEAD" if lead else m["Autor"], "is_lead": lead, "texto": texto, "tipo": m["Tipo"],
                     "status": m["Status"], "criado_em": m["Criado em"], "link": m["Link"] or None})
    datas = [datetime.strptime(m["criado_em"], FORMATO) for m in msgs]
    iso = lambda d: d.strftime("%Y-%m-%dT%H:%M")
    return {"chat_id": chat_id, "mensagens": msgs,
            "metricas": {"primeira_mensagem_iso": iso(min(datas)), "ultima_mensagem_iso": iso(max(datas)),
                         "total_mensagens": len(msgs)}}


def ia(estagio="sondagem", gargalo="SEM_RESPOSTA_LEAD", forma="Não identificada"):
    return {"estagio_funil": estagio, "gargalo": gargalo, "forma_pagamento": forma}


def revisar(conv, classificacao, **kw):
    return rv.revisar(conv, classificacao, **kw)


# ── fatos: o que conta como resposta humana ──────────────────────────────────

def test_mensagem_automatica_nao_conta_como_resposta_humana():
    c = nova().lead("Oi, a MT-07 está disponível?").avanca(1).vend("Recebemos sua mensagem, já te atendemos.", tipo="template")
    f = rv.fatos_da_conversa(processada(c))
    assert f["cliente_escreveu"] and not f["resposta_humana"] and not f["vendedor_presente"]
    assert f["ultimo_humano"] == "cliente"   # o template depois da fala do cliente não conta


def test_midia_sem_texto_do_vendedor_nao_e_resposta_humana_mas_audio_transcrito_e():
    c = nova().lead("Manda um áudio explicando?").avanca(5).vend("", tipo="audio", link="https://exemplo.invalid/a1.ogg")
    conv = processada(c)
    f = rv.fatos_da_conversa(conv)
    assert not f["resposta_humana"] and f["vendedor_presente"] and f["ultimo_humano"] == "incerto"
    com_transcricao = rv.fatos_da_conversa(conv, texto_audio=lambda m: "Fica 30 mil à vista")
    assert com_transcricao["resposta_humana"] and com_transcricao["ultimo_humano"] == "vendedor"


def test_envio_com_erro_nao_conta_e_figurinha_do_cliente_deixa_o_ultimo_autor_incerto():
    c = nova().lead("Tem a XRE?").avanca(3).vend("Temos sim, R$ 25.900").avanca(10).lead("Me manda fotos?")
    c.avanca(30).vend("Segue", status="Erro")
    assert rv.fatos_da_conversa(processada(c))["ultimo_humano"] == "cliente"
    c.avanca(5).lead("", tipo="sticker")
    assert rv.fatos_da_conversa(processada(c))["ultimo_humano"] == "incerto"


# ── regras dos fatos ─────────────────────────────────────────────────────────

def test_sem_resposta_humana_vira_sem_resposta_vend_sem_mexer_no_motivo_do_cliente():
    conv = processada(nova().lead("Quanto está a Fazer 250?").avanca(1).vend("Já te atendemos!", tipo="template"))
    for gargalo in ("SEM_RESPOSTA_LEAD", "VEND_NAO_SEGUIU", "NAO_IDENTIFICADO"):
        final, revisao = revisar(conv, ia("primeiro_contato", gargalo))
        assert final["gargalo"] == "SEM_RESPOSTA_VEND"
        assert revisao == {"fonte": "regra", "campos": {"gargalo": gargalo}, "motivo": rv.MOTIVOS["sem_vendedor"]}
    for gargalo in ("SEM_RESPOSTA_VEND", "PRECO_ALTO", "COMPROU_OUTRO_LUGAR"):
        assert revisar(conv, ia("primeiro_contato", gargalo)) == (ia("primeiro_contato", gargalo), None)


def test_sem_resposta_vend_com_resposta_humana_desempata_pelo_ultimo_autor_humano():
    # o cliente falou por último: o vendedor não seguiu; e não foi "sem atendimento"
    c = nova().lead("Tem a MT-03?").avanca(5).vend("Temos, R$ 30.900").avanca(20).lead("Aceita a minha na troca?")
    final, revisao = revisar(processada(c), ia("sem_atendimento", "SEM_RESPOSTA_VEND"))
    assert final == ia("primeiro_contato", "VEND_NAO_SEGUIU")
    assert revisao["fonte"] == "regra"
    assert revisao["campos"] == {"estagio_funil": "sem_atendimento", "gargalo": "SEM_RESPOSTA_VEND"}
    # o vendedor falou por último (a retomada automática depois não conta): o cliente sumiu
    c = nova().lead("Tem a MT-03?").avanca(5).vend("Temos, R$ 30.900").avanca(60 * 30).vend("Ainda tem interesse?", tipo="template")
    final, revisao = revisar(processada(c), ia("primeiro_contato", "SEM_RESPOSTA_VEND"))
    assert final["gargalo"] == "SEM_RESPOSTA_LEAD" and revisao["campos"] == {"gargalo": "SEM_RESPOSTA_VEND"}


def test_sem_resposta_lead_com_o_cliente_por_ultimo_vira_vend_nao_seguiu():
    c = nova().lead("Tem a CB 500F?").avanca(5).vend("Temos, R$ 34.500").avanca(30).lead("Qual a menor entrada?")
    c.avanca(60 * 26).vend("Oi! Ainda tem interesse?", tipo="template")
    final, revisao = revisar(processada(c), ia("proposta", "SEM_RESPOSTA_LEAD"))
    assert final["gargalo"] == "VEND_NAO_SEGUIU"
    assert revisao == {"fonte": "regra", "campos": {"gargalo": "SEM_RESPOSTA_LEAD"}, "motivo": rv.MOTIVOS["cliente_por_ultimo"]}


def test_o_que_pede_leitura_fica_para_os_revisores():
    # VEND_NAO_SEGUIU com o vendedor por último: ele pode ter deixado uma pergunta sem resposta
    c = nova().lead("Faz 28 mil?").avanca(5).vend("Vou ver com o gerente e te falo")
    assert revisar(processada(c), ia("negociacao", "VEND_NAO_SEGUIU"))[1] is None
    # vendedor só mandou foto (sem texto) e o cliente sumiu ou falou depois: não dá para afirmar
    c = nova().lead("Manda foto?").avanca(5).vend("", tipo="image", link="https://exemplo.invalid/f.jpg")
    assert revisar(processada(c), ia("sondagem", "SEM_RESPOSTA_LEAD"))[1] is None
    assert revisar(processada(c), ia("sem_atendimento", "SEM_RESPOSTA_VEND"))[1] is None
    # forma de pagamento nunca é mudada pelas regras; VENDA_FECHADA também não
    c = nova().lead("Fechado, vou fazer o pix").avanca(5).vend("Pix recebido!").avanca(5).lead("Obrigado")
    assert revisar(processada(c), ia("fechamento", "VENDA_FECHADA", "Não identificada"))[1] is None


def test_no_instagram_a_falta_de_resposta_nao_prova_nada_mas_a_presenca_prova():
    """O SellFlux não devolve o que a equipe digita no app do Instagram (só pelo ig-intel): nas conversas sf_ as
    regras que dependem de o vendedor NÃO ter respondido ficam de fora."""
    so_bot = nova().lead("Oi, tem a MT-07?").avanca(1).vend("Já vou te passar para um consultor", tipo="template",
                                                             autor="IA SellFlux")
    assert revisar(processada(so_bot, "sf_101"), ia("primeiro_contato", "SEM_RESPOSTA_LEAD"))[1] is None
    cliente_por_ultimo = nova().lead("Tem a MT-07?").avanca(5).vend("Temos, R$ 47.900").avanca(20).lead("Aceita troca?")
    assert revisar(processada(cliente_por_ultimo, "sf_102"), ia("proposta", "SEM_RESPOSTA_LEAD"))[1] is None
    final, revisao = revisar(processada(cliente_por_ultimo, "sf_102"), ia("sem_atendimento", "SEM_RESPOSTA_VEND"))
    assert final["estagio_funil"] == "primeiro_contato" and final["gargalo"] == "SEM_RESPOSTA_VEND"   # desempate incerto
    vendedor_por_ultimo = nova().lead("Tem a MT-07?").avanca(5).vend("Temos, R$ 47.900")
    assert revisar(processada(vendedor_por_ultimo, "sf_103"), ia("sem_atendimento", "SEM_RESPOSTA_VEND"))[0] == \
        ia("primeiro_contato", "SEM_RESPOSTA_LEAD")


def test_contato_puxado_pelo_vendedor_sem_resposta_nao_muda():
    c = nova().vend("Oi! Temos novidades na loja.", tipo="template")
    assert revisar(processada(c), ia("primeiro_contato", "SEM_RESPOSTA_LEAD"))[1] is None


# ── venda registrada ─────────────────────────────────────────────────────────

def _venda(dia, status="confirmada"):
    return {"status": status, "moto": "MOTO TESTE", "data": dia, "por": "teste"}


def test_venda_confirmada_no_painel_vira_fechamento():
    conv = processada(nova(10).lead("Quero a MT-07").avanca(10).vend("Fica R$ 47.900").avanca(30).lead("Vou pensar"))
    dia = (sintetico.REF - timedelta(days=8)).date().isoformat()
    final, revisao = revisar(conv, ia("negociacao", "SEM_RESPOSTA_LEAD", "À vista"), vendas={conv["chat_id"]: _venda(dia)})
    assert final == ia("fechamento", "VENDA_FECHADA", "À vista")
    assert revisao == {"fonte": "venda", "campos": {"estagio_funil": "negociacao", "gargalo": "SEM_RESPOSTA_LEAD"},
                       "motivo": rv.MOTIVOS["venda_painel"]}
    # já em fechamento: nada muda
    assert revisar(conv, ia("fechamento", "VENDA_FECHADA"), vendas={conv["chat_id"]: _venda(dia)})[1] is None


def test_venda_de_antes_do_primeiro_contato_e_pos_venda_e_nao_muda_a_conversa():
    conv = processada(nova(10).lead("Comprei uma XRE com vocês, tudo certo").avanca(10).vend("Que bom!"))
    antiga = (sintetico.REF - timedelta(days=400)).date().isoformat()
    assert revisar(conv, ia("primeiro_contato", "SEM_RESPOSTA_LEAD"), vendas={conv["chat_id"]: _venda(antiga)})[1] is None
    tres_dias = (sintetico.REF - timedelta(days=13)).date().isoformat()   # até 3 dias antes ainda é desta conversa
    assert revisar(conv, ia("primeiro_contato", "SEM_RESPOSTA_LEAD"),
                   vendas={conv["chat_id"]: _venda(tres_dias)})[0]["estagio_funil"] == "fechamento"


def test_venda_negada_pelo_time_desfaz_o_fechamento_da_ia():
    c = nova().lead("Fechado então?").avanca(5).vend("Fechado! Te mando o contrato")
    conv = processada(c)
    final, revisao = revisar(conv, ia("fechamento", "VENDA_FECHADA"), vendas={conv["chat_id"]: {"status": "negada"}})
    assert final["estagio_funil"] == "negociacao" and final["gargalo"] == "SEM_RESPOSTA_LEAD"
    assert revisao["fonte"] == "venda" and revisao["motivo"] == rv.MOTIVOS["venda_negada"]
    assert revisar(conv, ia("proposta", "PRECO_ALTO"), vendas={conv["chat_id"]: {"status": "negada"}})[1] is None


def test_venda_do_revendamais_vale_com_confianca_certo_forte_ou_revisado():
    conv = processada(nova(10).lead("Quero a Ninja 400").avanca(10).vend("Fica R$ 32.900"))
    dia = (sintetico.REF - timedelta(days=5)).date().isoformat()
    for confianca in ("certo", "forte", "revisado", "Forte"):
        final, revisao = revisar(conv, ia("proposta", "SEM_RESPOSTA_LEAD"), venda_rm={"confianca": confianca, "data": dia})
        assert final["estagio_funil"] == "fechamento" and revisao["motivo"] == rv.MOTIVOS["venda_rm"]
    for venda_rm in ({"confianca": "fraca", "data": dia}, {"confianca": "forte", "data": dia, "pos_venda": True},
                     {"confianca": "certo", "data": "2020-01-01"}, "forte", None, [], [{"confianca": "provavel"}]):
        assert revisar(conv, ia("proposta", "SEM_RESPOSTA_LEAD"), venda_rm=venda_rm)[1] is None, venda_rm
    # lida da própria conversa (campo venda_rm), também numa lista
    conv["venda_rm"] = [{"confianca": "fraca"}, {"confianca": "certo", "data": dia}]
    assert revisar(conv, ia("proposta", "SEM_RESPOSTA_LEAD"))[0]["gargalo"] == "VENDA_FECHADA"


# ── revisores ────────────────────────────────────────────────────────────────

def _veredito(conv, confianca="alta", **campos):
    return {"estagio_funil": "proposta", "gargalo": "PRECO_ALTO", "forma_pagamento": "Financiamento",
            "confianca": confianca, "motivo": "Cliente achou a parcela alta",
            "ultima_mensagem_iso": conv["metricas"]["ultima_mensagem_iso"],
            "mensagens": conv["metricas"]["total_mensagens"], **campos}


def _conversa_revisada():
    c = nova().lead("Quero financiar a MT-03").avanca(5).vend("Entrada de 10 mil + 36x de R$ 900")
    return c, processada(c.avanca(30).lead("Ficou pesado pra mim"))


def test_veredito_do_revisor_vale_com_confianca_alta_ou_media():
    _, conv = _conversa_revisada()
    for confianca in ("alta", "media", "média"):
        final, revisao = revisar(conv, ia("proposta", "VEND_NAO_SEGUIU"),
                                 revisoes={conv["chat_id"]: _veredito(conv, confianca)})
        assert final == ia("proposta", "PRECO_ALTO", "Financiamento")
        assert revisao == {"fonte": "revisor", "campos": {"gargalo": "VEND_NAO_SEGUIU", "forma_pagamento": "Não identificada"},
                           "motivo": "Revisão: Cliente achou a parcela alta"}


def test_veredito_com_confianca_baixa_ou_sem_confianca_e_ignorado():
    _, conv = _conversa_revisada()
    for confianca in ("baixa", "", None):
        final, revisao = revisar(conv, ia("proposta", "VEND_NAO_SEGUIU"),
                                 revisoes={conv["chat_id"]: _veredito(conv, confianca)})
        assert final == ia("proposta", "VEND_NAO_SEGUIU") and revisao is None


def test_conversa_que_mudou_depois_da_revisao_fica_com_a_classificacao_nova_da_ia():
    c, conv = _conversa_revisada()
    veredito = _veredito(conv)
    c.avanca(60).vend("Consigo 48x de R$ 700")
    c.avanca(10).lead("Agora sim, vou fechar")
    depois = processada(c)
    final, revisao = revisar(depois, ia("negociacao", "SEM_RESPOSTA_LEAD"), revisoes={conv["chat_id"]: veredito})
    assert final == ia("negociacao", "VEND_NAO_SEGUIU")   # só a regra (cliente por último); o revisor não vale mais
    assert revisao["fonte"] == "regra"
    # mesma última mensagem, mas outro número de mensagens (exportação que trouxe uma do meio): também não vale
    outro = dict(veredito, mensagens=veredito["mensagens"] + 1)
    assert revisar(conv, ia("proposta", "VEND_NAO_SEGUIU"), revisoes={conv["chat_id"]: outro})[1] is None


def test_valor_desconhecido_no_veredito_e_ignorado_e_o_motivo_passa_pelo_mascaramento():
    _, conv = _conversa_revisada()
    veredito = _veredito(conv, gargalo="CARO_DEMAIS", motivo="Pediu 48x, telefone 62 99999-0000")
    final, revisao = revisar(conv, ia("proposta", "VEND_NAO_SEGUIU"), revisoes={conv["chat_id"]: veredito},
                             mascarar=lambda t: t.replace("62 99999-0000", "[TELEFONE]"))
    assert final["gargalo"] == "VEND_NAO_SEGUIU" and final["forma_pagamento"] == "Financiamento"
    assert revisao["motivo"] == "Revisão: Pediu 48x, telefone [TELEFONE]"


def test_arquivo_de_revisao_ausente_ilegivel_ou_de_outra_versao(tmp_path):
    caminho = tmp_path / rv.ARQUIVO
    assert rv.carregar_revisoes(str(caminho)) == {}
    caminho.write_text("{não é json", encoding="utf-8")
    assert rv.carregar_revisoes(str(caminho)) == {}
    caminho.write_text(json.dumps({"versao": 2, "itens": {"a": {}}}), encoding="utf-8")
    assert rv.carregar_revisoes(str(caminho)) == {}
    caminho.write_text(json.dumps({"versao": 1, "gerado_em": "2026-11-07T20:00", "origem": "revisao-teste",
                                   "itens": {"a": {"confianca": "alta"}, "b": "lixo"}}), encoding="utf-8")
    assert rv.carregar_revisoes(str(caminho)) == {"a": {"confianca": "alta"}}
    # sem arquivo, as regras e a venda valem do mesmo jeito
    conv = processada(nova().lead("Oi").avanca(1).vend("Já te atendemos", tipo="template"))
    assert revisar(conv, ia("primeiro_contato", "SEM_RESPOSTA_LEAD"), revisoes={})[0]["gargalo"] == "SEM_RESPOSTA_VEND"


def test_vendas_ilegiveis_nao_derrubam_a_rodada():
    def quebrado(caminho, padrao):
        raise ValueError("json quebrado")
    assert rv.ler_vendas("vendas.json", quebrado) == {}
    assert rv.ler_vendas("vendas.json", lambda c, p: ["lista"]) == {}
    assert rv.ler_vendas("vendas.json", lambda c, p: {"x": {"status": "confirmada"}}) == {"x": {"status": "confirmada"}}


# ── precedência ──────────────────────────────────────────────────────────────

def test_precedencia_ia_regras_revisor_venda():
    c = nova(10).lead("Quero a Tiger 900").avanca(10).vend("Fica R$ 71.900").avanca(30).lead("Faz 68?")
    conv = processada(c)
    cid = conv["chat_id"]
    # IA < regra: cliente por último
    assert revisar(conv, ia("negociacao", "SEM_RESPOSTA_LEAD"))[0]["gargalo"] == "VEND_NAO_SEGUIU"
    # regra < revisor: o revisor leu e confirmou a IA; nada muda e não há revisão
    confirma = _veredito(conv, estagio_funil="negociacao", gargalo="SEM_RESPOSTA_LEAD", forma_pagamento="Não identificada")
    assert revisar(conv, ia("negociacao", "SEM_RESPOSTA_LEAD"), revisoes={cid: confirma}) == (ia("negociacao", "SEM_RESPOSTA_LEAD"), None)
    # revisor < venda registrada: a forma de pagamento do revisor fica, o funil e o gargalo vêm da venda
    dia = (sintetico.REF - timedelta(days=2)).date().isoformat()
    final, revisao = revisar(conv, ia("negociacao", "SEM_RESPOSTA_LEAD"), revisoes={cid: _veredito(conv)},
                             vendas={cid: _venda(dia)})
    assert final == ia("fechamento", "VENDA_FECHADA", "Financiamento")
    assert revisao["fonte"] == "venda"
    assert revisao["campos"] == {"estagio_funil": "negociacao", "gargalo": "SEM_RESPOSTA_LEAD", "forma_pagamento": "Não identificada"}
    assert revisao["motivo"] == rv.MOTIVOS["venda_painel"] + "; Revisão: Cliente achou a parcela alta"


def test_gancho_do_03_troca_descricao_do_gargalo_e_forma_de_pagamento():
    _, conv = _conversa_revisada()
    gargalo = {"codigo": "VEND_NAO_SEGUIU", "descricao": "texto que a IA escreveu"}
    financiamento = {"tentou_financiamento": True, "forma_pagamento": "Não identificada"}
    funil, gargalo2, fin2, revisao = rv.revisar_analise(conv, "proposta", gargalo, financiamento, {"PRECO_ALTO": "Achou caro"},
                                                        revisoes={conv["chat_id"]: _veredito(conv)})
    assert (funil, gargalo2, revisao["fonte"]) == ("proposta", {"codigo": "PRECO_ALTO", "descricao": "Achou caro"}, "revisor")
    assert fin2 == {"tentou_financiamento": True, "forma_pagamento": "Financiamento"} and financiamento["forma_pagamento"] == "Não identificada"
    # sem correção, devolve os mesmos objetos
    assert rv.revisar_analise(conv, "proposta", gargalo, financiamento, {}) == ("proposta", gargalo, financiamento, None)


def test_valores_sao_os_mesmos_do_classificador(projeto):
    """Os valores aceitos (do revisor e das regras) são os do OUTPUT_SCHEMA da IA: um prompt novo que mude a lista
    precisa mudar aqui também."""
    classificador = carregar(os.path.join(projeto, "scripts", "02_classificar_ia.py"), "classificador_revisao")
    propriedades = classificador.OUTPUT_SCHEMA["properties"]
    assert list(rv.ESTAGIOS) == propriedades["estagio_funil"]["enum"]
    assert list(rv.GARGALOS) == propriedades["gargalo"]["enum"]
    assert list(rv.FORMAS_PAGTO) == propriedades["forma_pagamento"]["enum"]


# ── no pipeline ──────────────────────────────────────────────────────────────

def _data_js(base):
    texto = open(os.path.join(base, "dashboard", "data.js"), encoding="utf-8").read()
    return json.loads(texto[texto.index("{"):texto.rstrip().rstrip(";").rindex("}") + 1])


def test_revisao_chega_ao_painel_e_entra_nas_contagens(base_pronta):
    """A conversa sintética só com a mensagem automática ('sem_resposta') sai da IA simulada como SEM_RESPOSTA_LEAD;
    a revisão a corrige antes de contar, e a ficha recebe o valor original."""
    dados = _data_js(base_pronta)
    proc = {c["chat_id"]: c for c in json.load(open(os.path.join(base_pronta, "dados", "conversas_processadas.json"),
                                                    encoding="utf-8"))["conversas"]}
    so_automatica = [c for c in dados["conversas"]
                     if all(m["is_lead"] or m["tipo"] == "template" for m in proc[c["id"]]["mensagens"])
                     and any(m["is_lead"] for m in proc[c["id"]]["mensagens"])]
    assert so_automatica
    # nenhuma fica como "o cliente sumiu" ou "o vendedor não seguiu" (motivo dito pelo cliente continua valendo)
    assert not [c for c in so_automatica if c["gargalo_cod"] in ("SEM_RESPOSTA_LEAD", "VEND_NAO_SEGUIU", "NAO_IDENTIFICADO")]
    corrigidas = [c for c in so_automatica if "revisao" in c]
    assert corrigidas and all(c["gargalo_cod"] == "SEM_RESPOSTA_VEND" and c["revisao"]["fonte"] == "regra"
                              and c["revisao"]["campos"] == {"gargalo": "SEM_RESPOSTA_LEAD"} for c in corrigidas)
    analise = json.load(open(os.path.join(base_pronta, "dados", "analise_completa.json"), encoding="utf-8"))
    contagem = analise["estatisticas_gerais"]["gargalos"]
    assert contagem["SEM_RESPOSTA_VEND"] == sum(1 for c in dados["conversas"] if c["gargalo_cod"] == "SEM_RESPOSTA_VEND")
    assert all("revisao" not in c or set(c["revisao"]) == {"fonte", "campos", "motivo"} for c in dados["conversas"])


def test_veredito_do_revisor_no_pipeline_vale_so_para_a_conversa_igual(base_pronta, tmp_path):
    base = str(tmp_path / "projeto")
    shutil.copytree(base_pronta, base)
    analise = json.load(open(os.path.join(base, "dados", "analise_completa.json"), encoding="utf-8"))
    alvo, mudou = [r for r in analise["conversas"] if r["estagio_funil"] in ("proposta", "negociacao")
                   and r["gargalo"]["codigo"] not in ("VENDA_FECHADA", "AVALIACAO_TROCA")][:2]
    itens = {}
    assert alvo["metricas"]["ultima_mensagem_iso"]
    for r, ultima in ((alvo, alvo["metricas"]["ultima_mensagem_iso"]), (mudou, "2020-01-01T10:00")):
        itens[r["chat_id"]] = {"estagio_funil": "negociacao", "gargalo": "AVALIACAO_TROCA", "forma_pagamento": "À vista + Troca",
                               "confianca": "alta", "motivo": "Sem acordo no valor da moto do cliente",
                               "ultima_mensagem_iso": ultima, "mensagens": r["metricas"]["total_mensagens"]}
    with open(os.path.join(base, "dados", rv.ARQUIVO), "w", encoding="utf-8") as f:
        json.dump({"versao": 1, "gerado_em": "2026-11-07T20:00", "origem": "revisao-teste", "itens": itens}, f)
    r = sintetico.rodar(base, "03_analisar_conversas.py")
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    assert "Revisão da classificação" in r.stdout and "2 veredito(s) no arquivo" in r.stdout
    convs = {c["id"]: c for c in _data_js(base)["conversas"]}
    c = convs[alvo["chat_id"]]
    assert (c["funil"], c["gargalo_cod"], c["forma_pagto"]) == ("negociacao", "AVALIACAO_TROCA", "À vista + Troca")
    assert c["revisao"]["fonte"] == "revisor" and c["revisao"]["campos"]["gargalo"] == alvo["gargalo"]["codigo"]
    assert convs[mudou["chat_id"]]["gargalo_cod"] != "AVALIACAO_TROCA"   # conversa mudou depois da revisão
