# -*- coding: utf-8 -*-
"""Inteligência comercial (spec 019, frente G): regras do inteligencia.py com dados inventados, sem IA paga.

Cada número sai com a amostra e o "como calculamos"; taxa com poucos casos sai marcada; o bloco não leva nome nem
telefone de cliente; o servidor entrega a quem não é gerente só a própria parte (bloco_da_carteira)."""

import json
import os
from datetime import date, datetime, timedelta

import pytest

from conftest import carregar

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
intel = carregar(os.path.join(RAIZ, "inteligencia.py"))

TERCA = datetime(2026, 11, 10, 8, 30)   # terça-feira, loja aberta


def _msg(quando, lead, texto="oi", tipo="chat", status="Lida", autor=None):
    return {"criado_em": quando.strftime("%d-%m-%Y %H:%M:%S"), "is_lead": lead, "texto": texto, "tipo": tipo,
            "status": status, "autor": autor or ("LEAD" if lead else "Vendedor Teste")}


def _lead(i, **kw):
    base = {"id": f"c{i}", "nome": f"Cliente Inventado {i}", "telefone": f"5562900000{i:03d}", "tipo_negocio": "compra",
            "tempo_1a_resposta_util": 3.0, "primeira_msg_iso": "2026-10-01T09:00", "ultima_msg_iso": "2026-10-01T10:00",
            "modelo": "CG 160", "marca": "Honda", "categoria": "Street", "prioridade": "media", "vendedor_principal": "Ana Teste"}
    base.update(kw)
    return base


# ── venda confirmada: uma regra só ───────────────────────────────────────────────────────────────────────────────

def test_venda_confirmada_vale_o_registro_do_time_e_a_ligacao_certa():
    certa = {"data": "2026-10-05", "confianca": "certo", "metodo": "telefone"}
    assert intel.venda_confirmada(_lead(1, venda_rm=certa), {}) == "2026-10-05"
    assert intel.venda_confirmada(_lead(1, venda_rm={**certa, "confianca": "provavel", "metodo": "moto"}), {}) is None
    assert intel.venda_confirmada(_lead(1, venda_rm={"data": "2026-10-06", "confianca": "provavel", "metodo": "revisado"}), {}) == "2026-10-06"
    # o time negou: a ligação do RevendaMais não vale
    assert intel.venda_confirmada(_lead(1, venda_rm=certa), {"c1": {"status": "negada"}}) is None
    # confirmada pelo time, sem venda no RevendaMais: vale a data do registro
    assert intel.venda_confirmada(_lead(1), {"c1": {"status": "confirmada", "data": "2026-10-07"}}) == "2026-10-07"
    assert intel.venda_confirmada(_lead(1, venda_rm={**certa, "pos_venda": True}), {}) is None


# ── 1. tempo da 1ª resposta × venda ──────────────────────────────────────────────────────────────────────────────

def test_fatos_de_chegada_quem_escreveu_primeiro():
    t = datetime(2026, 10, 1, 9, 0)
    assert intel.fatos_de_chegada({"mensagens": [_msg(t, True), _msg(t + timedelta(minutes=3), False)]}) == \
        {"inbound": True, "chegada": t}
    fora = intel.fatos_de_chegada({"mensagens": [_msg(t, False, tipo="template"), _msg(t + timedelta(hours=2), True)]})
    assert fora["inbound"] is False
    assert intel.fatos_de_chegada({"mensagens": []}) == {"inbound": False, "chegada": None}


def test_curva_por_faixa_de_minutos_uteis_e_por_horario_de_chegada():
    seg9, seg20 = datetime(2026, 10, 5, 9, 10), datetime(2026, 10, 5, 20, 0)
    sab14, feriado = datetime(2026, 10, 10, 14, 0), datetime(2026, 10, 12, 10, 0)
    vendida = {"data": "2026-10-09", "confianca": "certo", "metodo": "telefone"}
    painel = [
        _lead(1, tempo_1a_resposta_util=2.0, venda_rm=vendida),
        _lead(2, tempo_1a_resposta_util=5.0),
        _lead(3, tempo_1a_resposta_util=12.0),
        _lead(4, tempo_1a_resposta_util=300.0),
        _lead(5, tempo_1a_resposta_util=None),                       # escreveu e ninguém respondeu
        _lead(6, tempo_1a_resposta_util=1.0),                        # a loja escreveu primeiro: fora
        _lead(7, tempo_1a_resposta_util=1.0, tipo_negocio="venda_para_loja"),   # quer vender a moto: fora
        _lead(8, tempo_1a_resposta_util=1.0),                        # chegou depois da janela: fora
    ]
    fatos = {"c1": {"inbound": True, "chegada": seg9}, "c2": {"inbound": True, "chegada": seg20},
             "c3": {"inbound": True, "chegada": sab14}, "c4": {"inbound": True, "chegada": feriado},
             "c5": {"inbound": True, "chegada": seg9}, "c6": {"inbound": False, "chegada": seg9},
             "c7": {"inbound": True, "chegada": seg9}, "c8": {"inbound": True, "chegada": datetime(2026, 10, 30, 9)}}
    r = intel.curva_primeira_resposta(painel, fatos, {}, date(2026, 10, 1), date(2026, 10, 20), feriados=("2026-10-12",))
    faixas = {f["faixa"]: f for f in r["faixas"]}
    assert [f["faixa"] for f in r["faixas"]] == ["ate5", "ate15", "ate60", "ate240", "mais240", "sem"]
    assert (faixas["ate5"]["leads"], faixas["ate5"]["vendas"]) == (2, 1)   # 5,0 min ainda é "até 5"
    assert faixas["ate5"]["taxa"] == 0.5 and faixas["ate5"]["pouca_amostra"] is True
    assert faixas["ate15"]["leads"] == 1 and faixas["mais240"]["leads"] == 1 and faixas["sem"]["leads"] == 1
    assert faixas["ate60"]["leads"] == 0 and faixas["ate60"]["taxa"] is None
    lo, hi = faixas["ate5"]["faixa_provavel"]
    assert 0 <= lo < 0.5 < hi <= 1
    assert r["total"] == {"leads": 5, "vendas": 1}
    chegada = {f["faixa"]: f for f in r["por_chegada"]}
    assert chegada["08-10"]["leads"] == 2                                   # c1 e c5
    assert chegada["fechada"]["leads"] == 3                                 # noite, sábado à tarde e feriado
    assert chegada["08-10"]["t1_mediana_min"] == 2.0                        # só quem foi respondido
    assert r["como"] and r["amostra_minima"] == intel.AMOSTRA_MINIMA["venda"]
    assert r["janela"] == {"de": "2026-10-01", "ate": "2026-10-20"}


def test_comparacao_so_e_confiavel_sem_sobreposicao_das_faixas():
    forte = intel.taxa(60, 300, 50)   # 20%
    fraca = intel.taxa(6, 300, 50)    # 2%
    c = intel.comparar(forte, fraca)
    assert c["vezes"] == 10.0 and c["confiavel"] is True
    pouca = intel.comparar(intel.taxa(2, 10, 50), intel.taxa(1, 10, 50))
    assert pouca["confiavel"] is False
    assert intel.comparar(intel.taxa(1, 10, 50), intel.taxa(0, 10, 50))["vezes"] is None


def test_janela_de_leads_comeca_com_as_vendas_lidas_e_espera_21_dias():
    hoje = date(2026, 11, 8)
    assert intel.janela_de_leads(hoje, date(2026, 8, 14)) == (date(2026, 8, 14), date(2026, 10, 18))
    assert intel.janela_de_leads(hoje, None) == (hoje - timedelta(days=180), date(2026, 10, 18))


# ── 2. objeções que viraram venda ────────────────────────────────────────────────────────────────────────────────

def test_objecoes_que_viraram_venda_por_modelo_e_faixa_de_preco():
    vendida = {"data": "2026-10-09", "confianca": "certo", "metodo": "telefone"}
    painel = [
        _lead(1, objecao="PRECO", objecao_ok=True, venda_rm=vendida),
        _lead(2, objecao="PRECO", objecao_ok=True),
        _lead(3, objecao="PRECO", objecao_ok=False),
        _lead(4, objecao="CREDITO", objecao_ok=False, modelo="MT-03", marca="Yamaha"),
        _lead(5),                                            # sem objeção: fora
        _lead(6, objecao="PRECO", primeira_msg_iso="2026-12-01T09:00"),   # fora da janela
    ]
    precos = {"c1": 14000, "c2": 14500, "c3": 30000, "c4": 30000}
    r = intel.objecoes(painel, {}, date(2026, 9, 1), date(2026, 10, 31), preco_de=lambda c: precos.get(c["id"]),
                       minimo_recorte=2)
    itens = {i["objecao"]: i for i in r["itens"]}
    p = itens["PRECO"]
    assert (p["leads"], p["contornadas"], p["vendas"], p["vendas_contornadas"]) == (3, 2, 1, 1)
    assert p["rotulo"] == "Achou caro" and round(p["taxa"], 3) == 0.333
    assert itens["CREDITO"]["vendas"] == 0
    assert r["itens"][0]["objecao"] == "PRECO"                    # mais casos primeiro
    modelos = {(m["modelo"], m["objecao"]): m for m in r["por_modelo"]}
    assert ("CG 160", "PRECO") in modelos and ("MT-03", "CREDITO") not in modelos   # 1 caso < mínimo do recorte
    faixas = {(f["faixa"], f["objecao"]): f for f in r["por_faixa_preco"]}
    assert faixas[("ate15", "PRECO")]["leads"] == 2 and faixas[("ate15", "PRECO")]["vendas"] == 1
    assert r["sem_preco"] == 0 and r["como"]


# ── 3. aprovação por financeira × entrada ───────────────────────────────────────────────────────────────────────

def test_normalizar_financeira():
    assert intel.normalizar_financeira("Banco PAN") == intel.normalizar_financeira("pan") == "PAN"
    assert intel.normalizar_financeira("BV Financeira") == "BV"
    assert intel.normalizar_financeira("Itaú") == "Itaú"
    assert intel.normalizar_financeira("C6 Bank") == "C6" and intel.normalizar_financeira("Banco do Brasil") == "Banco do Brasil"
    assert intel.normalizar_financeira("BV, PAN e C6") == "Mais de um banco"
    assert intel.normalizar_financeira("") is None and intel.normalizar_financeira(None) is None


def test_aprovacao_por_financeira_e_entrada():
    painel = [
        _lead(1, fin_tentou=True, fin_aprovado=True, financeira="BV", criterios={"entrada": 5000}),
        _lead(2, fin_tentou=True, fin_aprovado=False, financeira="BV financeira", criterios={"entrada": 2000}),
        _lead(3, fin_tentou=True, fin_aprovado=None, financeira="BV"),                       # em análise
        _lead(4, fin_tentou=True, fin_aprovado=True, financeira="Banco Pan", criterios={"entrada": 15000}),
        _lead(5, fin_tentou=True, fin_aprovado=False),                                        # banco não citado
        _lead(6, fin_tentou=False, financeira="Santander"),                                   # não tentou: fora
    ]
    r = intel.financeiras(painel, minimo=1)
    bancos = {b["financeira"]: b for b in r["itens"]}
    assert (bancos["BV"]["decididos"], bancos["BV"]["aprovados"], bancos["BV"]["pendentes"]) == (2, 1, 1)
    assert bancos["BV"]["taxa"] == 0.5 and bancos["PAN"]["taxa"] == 1.0
    assert bancos["Banco não citado"]["decididos"] == 1
    assert "Santander" not in bancos
    entradas = {e["faixa"]: e for e in r["por_entrada"]}
    assert entradas["3-6"]["aprovados"] == 1 and entradas["ate3"]["decididos"] == 1 and entradas["mais10"]["taxa"] == 1.0
    assert entradas["sem_info"]["decididos"] == 1                   # o de "banco não citado" não disse a entrada
    cruz = {(x["financeira"], x["faixa"]): x for x in r["cruzado"]}
    assert cruz[("BV", "3-6")]["aprovados"] == 1 and cruz[("BV", "ate3")]["decididos"] == 1
    assert r["total"] == {"decididos": 4, "aprovados": 2, "pendentes": 1}
    assert r["como"]
    pouca = intel.financeiras(painel)                                # mínimo padrão: tudo com poucos casos
    assert all(b["pouca_amostra"] for b in pouca["itens"])


def test_banco_desconhecido_com_poucas_conversas_vai_para_outros():
    """O banco vem de texto livre da IA: nome que não é de banco conhecido e aparece em menos de 3 conversas pode ser
    outra coisa (até nome de pessoa) e não sai com o próprio nome no bloco."""
    painel = [_lead(1, fin_tentou=True, fin_aprovado=True, financeira="Consórcio do Fulano"),
              *[_lead(i, fin_tentou=True, fin_aprovado=False, financeira="Âncora") for i in range(2, 5)]]
    r = intel.financeiras(painel, minimo=1)
    nomes = {b["financeira"] for b in r["itens"]}
    assert "Âncora" in nomes and intel.OUTROS_BANCOS in nomes
    assert "Fulano" not in json.dumps(r, ensure_ascii=False)


# ── 4. motivo de perda com código e volta por motivo ────────────────────────────────────────────────────────────

def test_motivo_da_perda_pelo_registro_e_pela_ia():
    assert intel.motivo_da_perda({"resultado": "perdido", "motivo": "outra_loja"}, {}) == ("outra_loja", "registro")
    assert intel.motivo_da_perda({"resultado": "fin_negado"}, {}) == ("credito_negado", "registro")
    assert intel.motivo_da_perda({"resultado": "perdido"}, {"gargalo_cod": "PRECO_ALTO"}) == ("preco", "ia")
    assert intel.motivo_da_perda({"resultado": "perdido"}, {"gargalo_cod": "COMPROU_OUTRO_LUGAR"}) == ("outra_loja", "ia")
    assert intel.motivo_da_perda({"resultado": "perdido", "motivo": "xyz"}, {"gargalo_cod": "NAO_IDENTIFICADO"}) == ("outro", "ia")
    assert intel.motivo_da_perda({"resultado": "respondeu"}, {}) is None
    assert set(intel.MOTIVOS_PERDA) == {"preco", "outra_loja", "credito_negado", "sem_resposta", "desistiu", "outro"}
    assert set(intel.VOLTAS) == set(intel.MOTIVOS_PERDA)


def _estoque(*itens, lido="2026-11-08T10:00"):
    return {"lido_em": lido, "itens": list(itens), "saidas": []}


def test_volta_por_preco_quando_entra_moto_do_mesmo_modelo_mais_barata():
    hoje = date(2026, 11, 8)
    retomadas = {
        "c1": [{"em": "2026-10-20T10:00", "por": "ana", "resultado": "perdido", "motivo": "preco"}],
        "c2": [{"em": "2026-10-20T10:00", "por": "ana", "resultado": "perdido", "motivo": "outra_loja"}],
        "c3": [{"em": "2026-10-01T10:00", "por": "ana", "resultado": "fin_negado"}],          # 38 dias: dentro de 30–45
        "c4": [{"em": "2026-11-01T10:00", "por": "ana", "resultado": "fin_negado"}],          # 7 dias: cedo demais
        "c5": [{"em": "2026-10-20T10:00", "por": "ana", "resultado": "perdido", "motivo": "preco"}],
        "c6": [{"em": "2026-10-20T10:00", "por": "ana", "resultado": "perdido", "motivo": "preco"},
               {"em": "2026-10-25T10:00", "por": "ana", "resultado": "respondeu"}],            # reaberta: não é perda
    }
    painel = [_lead(1, modelo="CG 160", marca="Honda"), _lead(2), _lead(3), _lead(4),
              _lead(5, modelo="CG 160", ult_msg_cliente_iso="2026-10-22T09:00"),              # voltou a escrever
              _lead(6)]
    cara = {"nome": "Honda CG 160 Fan", "marca": "Honda", "preco": 16000, "slug": "cg-160-a", "codigo": "MR21001",
            "desde": "2026-09-01", "precos": [["2026-09-01", 16000]]}
    barata = {"nome": "Honda CG 160 Start", "marca": "Honda", "preco": 14500, "slug": "cg-160-b", "codigo": "MR21002",
              "desde": "2026-11-03", "precos": [["2026-11-03", 14500]]}
    r = intel.perdas_e_voltas(painel, retomadas, {}, {}, _estoque(cara, barata), hoje)
    voltas = {v["id"]: v for v in r["voltas"]}
    assert set(voltas) == {"c1", "c3"}
    assert voltas["c1"]["acao"] == "avisar_mais_barata" and voltas["c1"]["moto"]["codigo"] == "MR21002"
    assert voltas["c1"]["moto"]["preco"] == 14500 and voltas["c1"]["vendedor"] == "Ana Teste"
    assert voltas["c3"]["acao"] == "tentar_credito" and voltas["c3"]["fonte"] == "registro"
    contagem = {x["codigo"]: x for x in r["contagem"]}
    assert contagem["preco"]["registro"] == 2 and contagem["outra_loja"]["registro"] == 1
    assert contagem["credito_negado"]["registro"] == 2
    assert r["voltaram_sozinhos"] == 1 and r["total"] == 5
    assert r["como"] and {c["codigo"] for c in r["codigos"]} == set(intel.MOTIVOS_PERDA)
    # Sem moto mais barata (só a mesma de antes, sem baixa): espera, sem volta
    r2 = intel.perdas_e_voltas(painel, {"c1": retomadas["c1"]}, {}, {}, _estoque(cara), hoje)
    assert r2["voltas"] == [] and r2["esperando_moto"] == 1


def test_volta_por_preco_pelo_orcamento_dito_quando_nao_havia_referencia():
    hoje = date(2026, 11, 8)
    ret = {"c1": [{"em": "2026-10-20T10:00", "por": "ana", "resultado": "perdido", "motivo": "preco"}]}
    painel = [_lead(1, modelo="Fazer 250", marca="Yamaha", categoria="Street", criterios={"orcamento_max": 20000})]
    parecida = {"nome": "Honda CB 250 Twister", "marca": "Honda", "preco": 19500, "slug": "twister", "codigo": "MR21003",
                "desde": "2026-11-01", "precos": [["2026-11-01", 19500]]}
    cara = {**parecida, "preco": 26000, "slug": "outra", "codigo": "MR21004"}
    r = intel.perdas_e_voltas(painel, ret, {}, {}, _estoque(parecida, cara), hoje, categoria_de=lambda nome: "Street")
    assert [v["moto"]["codigo"] for v in r["voltas"]] == ["MR21003"] and r["voltas"][0]["por"] == "orcamento"


CARA = {"nome": "Honda CG 160 Fan", "marca": "Honda", "preco": 16000, "slug": "cg-160-a", "codigo": "MR21001",
        "desde": "2026-03-01", "precos": [["2026-03-01", 16000]]}
BARATA = {"nome": "Honda CG 160 Start", "marca": "Honda", "preco": 14500, "slug": "cg-160-b", "codigo": "MR21002",
          "desde": "2026-11-03", "precos": [["2026-11-03", 14500]]}


def test_registro_sem_motivo_conta_mas_nao_gera_volta():
    """Revisão adversarial da 019 (achado 5): registro antigo, sem motivo, usa o gargalo da IA só na contagem. Não entra
    em "Voltar a chamar": a IA pode ter visto preço ou silêncio num cliente que comprou em outra loja."""
    hoje = date(2026, 11, 8)
    retomadas = {"c1": [{"em": "2026-10-01T10:00", "por": "ana", "resultado": "perdido"}],    # IA: parou de responder, 38 dias
                 "c2": [{"em": "2026-10-20T10:00", "por": "ana", "resultado": "perdido"}]}    # IA: preço, há moto mais barata
    painel = [_lead(1, gargalo_cod="SEM_RESPOSTA_LEAD"), _lead(2, gargalo_cod="PRECO_ALTO")]
    r = intel.perdas_e_voltas(painel, retomadas, {}, {}, _estoque(CARA, BARATA), hoje)
    assert r["voltas"] == [] and r["esperando_moto"] == 0
    contagem = {x["codigo"]: x for x in r["contagem"]}
    assert contagem["sem_resposta"]["ia"] == 1 and contagem["preco"]["ia"] == 1 and r["total"] == 2


@pytest.mark.parametrize("perdido_em, volta", [("2026-05-13T10:00", True),     # 179 dias
                                               ("2026-05-12T10:00", True),     # 180 dias
                                               ("2026-05-11T10:00", False),    # 181 dias: a janela fechou
                                               ("2026-04-01T10:00", False)])
def test_volta_por_preco_so_ate_180_dias(perdido_em, volta):
    hoje = date(2026, 11, 8)
    ret = {"c1": [{"em": perdido_em, "por": "ana", "resultado": "perdido", "motivo": "preco"}]}
    r = intel.perdas_e_voltas([_lead(1)], ret, {}, {}, _estoque(CARA, BARATA), hoje)
    assert [v["id"] for v in r["voltas"]] == (["c1"] if volta else [])
    assert r["esperando_moto"] == 0 and r["contagem"][0]["registro"] == 1
    assert {c["codigo"]: c for c in r["codigos"]}["preco"]["ate"] == 180


# ── 5. mensagem sugerida copiada × cliente respondeu ────────────────────────────────────────────────────────────

def test_mensagem_copiada_enviada_e_respondida():
    t = datetime(2026, 11, 5, 10, 0)
    msgs = {
        "c1": [_msg(t - timedelta(days=3), True), _msg(t + timedelta(minutes=5), False), _msg(t + timedelta(hours=3), True)],
        "c2": [_msg(t - timedelta(days=3), True), _msg(t + timedelta(minutes=2), False)],                 # não respondeu
        "c3": [_msg(t - timedelta(days=3), True)],                                                        # base velha
    }
    copias = {
        "c1": [{"em": "2026-11-05T10:00", "por": "ana", "origem": "sugerida"},
               {"em": "2026-11-05T10:10", "por": "ana", "origem": "sugerida"}],      # a mesma cópia repetida: conta uma
        "c2": [{"em": "2026-11-05T10:00", "por": "ana", "origem": "retomada"}],
        "c3": [{"em": "2026-11-07T10:00", "por": "ana", "origem": "sugerida"}],
        "c4": [{"em": "2026-11-05T10:00", "por": "ana", "origem": "sugerida"}],      # conversa fora do painel
    }
    base = {"c1": datetime(2026, 11, 8, 12), "c2": datetime(2026, 11, 8, 12), "c3": datetime(2026, 11, 7, 12)}
    r = intel.mensagens_copiadas(copias, msgs.get, base.get, referencia=0.31, minimo=1)
    assert (r["copias"], r["medidas"], r["aguardando"], r["enviadas"], r["responderam"]) == (3, 2, 1, 2, 1)
    assert r["taxa"] == 0.5 and r["referencia"] == {"taxa": 0.31, "rotulo": "Média dos follow-ups (48 h)"}
    origens = {o["origem"]: o for o in r["por_origem"]}
    assert origens["sugerida"]["responderam"] == 1 and origens["retomada"]["medidas"] == 1
    assert r["como"]
    vazio = intel.mensagens_copiadas({}, msgs.get, base.get)
    assert vazio["copias"] == 0 and vazio["taxa"] is None


def test_copias_lidas_do_registro_do_servidor():
    """O servidor grava uma linha por cópia em dados/mensagens_copiadas.jsonl (POST /api/mensagem-copiada, sem o texto);
    a inteligência agrupa por conversa, guarda as 50 últimas de cada uma e pula linha estranha."""
    linhas = [{"em": "2026-11-05T10:00:00", "id": "c1", "por": "ana", "vendedor": "Ana", "origem": "ia", "modelo": None,
               "tela": "fila", "ultima_msg_iso": "2026-11-05T09:50", "msgs_lead": 3, "ultimo_autor": "lead"},
              {"em": "2026-11-05T11:00:00", "id": "c2", "por": "ana", "origem": "baixa_preco", "modelo": "etapa-1"},
              "linha que não é objeto", {"em": "2026-11-05T12:00:00", "origem": "ia"}, {"id": "c3", "origem": "ia"}]
    linhas += [{"em": f"2026-11-06T10:{i:02d}:00", "id": "c9", "por": "ana", "origem": "ia"} for i in range(55)]
    copias = intel.copias_por_conversa(linhas)
    assert set(copias) == {"c1", "c2", "c9"}
    assert copias["c1"] == [{"em": "2026-11-05T10:00:00", "por": "ana", "origem": "ia", "ultima_msg_iso": "2026-11-05T09:50"}]
    assert len(copias["c9"]) == 50 and copias["c9"][0]["em"] == "2026-11-06T10:05:00"
    assert intel.copias_por_conversa([]) == {} and intel.copias_por_conversa(None) == {}
    # as origens do servidor saem com nome de gente na tela
    t = datetime(2026, 11, 5, 10, 0)
    msgs = {"c1": [_msg(t - timedelta(days=1), True), _msg(t + timedelta(hours=1), True)], "c2": []}
    base = {"c1": datetime(2026, 11, 8, 12), "c2": datetime(2026, 11, 8, 12)}
    r = intel.mensagens_copiadas(copias, msgs.get, base.get, minimo=1)
    rotulos = {o["origem"]: o["rotulo"] for o in r["por_origem"]}
    assert rotulos == {"ia": "Mensagem sugerida da IA", "baixa_preco": "Aviso de baixa de preço"}


# ── 6. custo da IA por venda confirmada ─────────────────────────────────────────────────────────────────────────

def test_custo_da_ia_por_venda_e_aviso_de_orcamento():
    agora = datetime(2026, 11, 10, 9, 0)
    est = lambda brl: {"estado": "estimado", "brl_min": brl, "brl_max": brl}
    custos = [("2026-11-01T10:00:00", est(20.0)), ("2026-11-09T10:00:00", est(10.0)),
              ("2026-11-09T11:00:00", {"estado": "indisponivel", "brl_min": None, "brl_max": None}),
              ("2026-10-15T10:00:00", est(50.0))]
    vendas = ["2026-11-03", "2026-11-05", "2026-10-20"]
    r = intel.custo_ia(custos, vendas, ["2026-11-03", "2026-11-05", "2026-11-06"], agora, orcamento=100.0)
    assert r["mes"] == "2026-11" and r["brl_max"] == 30.0 and r["registros"] == 3 and r["sem_custo"] == 1
    assert r["vendas"] == 2 and r["por_venda_max"] == 15.0 and r["vendas_loja"] == 3
    assert r["projecao_brl"] == 90.0 and r["aviso"] is None                  # 30 em 10 dias → 90 em 30 dias
    assert intel.custo_ia(custos, vendas, [], agora, orcamento=80.0)["aviso"] == "vai_passar"
    assert intel.custo_ia(custos, vendas, [], agora, orcamento=25.0)["aviso"] == "passou"
    assert intel.custo_ia(custos, [], [], agora, orcamento=None)["por_venda_max"] is None
    meses = {m["mes"]: m for m in r["meses"]}
    assert meses["2026-10"]["brl_max"] == 50.0 and meses["2026-10"]["vendas"] == 1
    assert r["como"]


# ── 7. resumo das 8h: os 10 primeiros da fila de hoje ───────────────────────────────────────────────────────────

def _fila_base():
    hoje = TERCA
    def quente(i, horas, prio="alta", **kw):
        quando = (hoje - timedelta(hours=horas)).strftime("%Y-%m-%dT%H:%M")
        return _lead(i, ultimo_autor="lead", ult_msg_cliente_iso=quando, ultima_msg_iso=quando, prioridade=prio,
                     **{"hora_contato": 10, "dia_semana": 1, **kw})
    return [
        quente(1, 2),                                                     # espera 2 h, alta
        quente(2, 20),                                                    # espera 20 h, alta: vem antes do c1
        quente(3, 30, prio="media"),                                      # média: depois das altas
        quente(4, 5, hora_contato=22, dia_semana=1),                      # chegou fora do horário: plantão
        quente(5, 3, prio="baixa"),                                       # prioridade baixa: fora
        quente(6, 24 * 9),                                                # parado há 9 dias: fora da janela de 7
        quente(7, 1, venda_rm={"data": "2026-11-09", "confianca": "certo", "metodo": "telefone"}),   # já comprou
        quente(8, 4),                                                     # perdido registrado: fora
        _lead(9, ultimo_autor="vendedor", ultima_msg_iso="2026-11-03T10:00", ult_msg_vendedor_iso="2026-11-03T10:00",
              ult_msg_cliente_iso="2026-11-02T10:00", prioridade="baixa", vendedor_principal="Bia Teste"),   # retorno hoje
        _lead(10, ultimo_autor="vendedor", ultima_msg_iso="2026-11-08T10:00", ult_msg_vendedor_iso="2026-11-08T10:00",
              ult_msg_cliente_iso="2026-11-08T09:00", toques_apos_cliente=1, prioridade="alta"),   # 1º follow-up venceu
    ]


def test_fila_de_hoje_pelas_regras_do_painel():
    retomadas = {"c8": [{"em": "2026-11-10T08:00", "por": "ana", "resultado": "perdido"}],
                 "c9": [{"em": "2026-11-05T10:00", "por": "bia", "resultado": "retorno", "proximo_em": "2026-11-10"}]}
    itens = intel.fila_de_hoje(_fila_base(), retomadas, {}, {}, None, TERCA)
    ids = [i["id"] for i in itens]
    assert ids == ["c2", "c1", "c3", "c10", "c9", "c4"]          # esperando → follow-ups → plantão; alta antes de média
    por_id = {i["id"]: i for i in itens}
    assert por_id["c2"]["grupo"] == "quentes" and por_id["c2"]["motivo"] == "Esperando resposta há 20 h"
    assert por_id["c4"]["grupo"] == "plantao" and "loja fechada" in por_id["c4"]["motivo"]
    assert por_id["c9"]["grupo"] == "followups" and por_id["c9"]["motivo"] == "Retorno combinado para hoje"
    assert por_id["c10"]["motivo"].startswith("1º follow-up")
    assert por_id["c9"]["vendedor"] == "Bia Teste"


def test_resumo_8h_da_loja_e_de_cada_vendedor():
    itens = [{"id": f"c{i}", "grupo": "quentes", "motivo": "x", "prioridade": "alta",
              "vendedor": "Ana Teste" if i % 2 else "Bia Teste"} for i in range(1, 25)]
    r = intel.resumo_8h(itens, TERCA)
    assert len(r["loja"]) == 10 and r["total"] == 24 and r["dia"] == "2026-11-10" and r["em"] == "2026-11-10T08:30"
    assert set(r["vendedores"]) == {"Ana Teste", "Bia Teste"}
    assert len(r["vendedores"]["Ana Teste"]) == 10 and r["total_por_vendedor"]["Ana Teste"] == 12
    assert all("vendedor" not in i for i in r["loja"])         # o nome do responsável fica na chave, não em cada item
    assert r["como"]


def test_foto_das_8h_fica_congelada_no_dia():
    chamadas = []

    def calcular():
        chamadas.append(1)
        return {"dia": "2026-11-10", "em": "x", "loja": [], "vendedores": {}, "total": 0, "total_por_vendedor": {}}
    cedo = datetime(2026, 11, 10, 7, 50)
    resumo, estado = intel.foto_das_8h({}, calcular, cedo)
    assert resumo is None and estado is None and not chamadas       # antes das 8h: nada
    resumo, estado = intel.foto_das_8h({}, calcular, TERCA)
    assert resumo["dia"] == "2026-11-10" and estado["resumo_8h"] == resumo and len(chamadas) == 1
    de_novo, estado2 = intel.foto_das_8h(estado, calcular, TERCA + timedelta(hours=5))
    assert de_novo == resumo and estado2 is None and len(chamadas) == 1   # mesma foto, sem regravar
    amanha_cedo = intel.foto_das_8h(estado, calcular, datetime(2026, 11, 11, 7, 0))
    assert amanha_cedo == (None, None)                              # a foto de ontem não vale hoje


# ── bloco e filtro por papel ────────────────────────────────────────────────────────────────────────────────────

def _bloco():
    painel = _fila_base()
    for c in painel:
        c.setdefault("objecao", "PRECO")
    conversas = [{"chat_id": c["id"], "mensagens": [_msg(datetime(2026, 10, 1, 9), True)]} for c in painel]
    registros = {"vendas": {}, "retomadas": {"c9": [{"em": "2026-11-05T10:00", "por": "bia", "resultado": "retorno",
                                                     "proximo_em": "2026-11-10"}]},
                 "ajustes": {}, "copias": {}, "estado": {}, "orcamento": None}
    return intel.montar_bloco(painel, conversas, registros, None, [], TERCA, meta={})


def test_montar_bloco_tem_todas_as_partes_com_como_e_amostra():
    bloco, estado = _bloco()
    assert bloco["versao"] == intel.VERSAO and bloco["gerado_em"] == "2026-11-10T08:30"
    for parte in ("primeira_resposta", "objecoes", "financeiras", "perdas", "mensagem_sugerida", "custo_ia", "resumo_8h"):
        assert bloco[parte]["como"], parte
    assert estado and estado["resumo_8h"] == bloco["resumo_8h"]
    texto = json.dumps(bloco, ensure_ascii=False)
    for c in _fila_base():
        assert c["nome"] not in texto and c["telefone"] not in texto


def test_bloco_da_carteira_so_leva_a_parte_do_vendedor():
    bloco, _ = _bloco()
    bloco["perdas"]["voltas"] = [{"id": "c1", "vendedor": "Ana Teste", "acao": "tentar_credito"},
                                 {"id": "c9", "vendedor": "Bia Teste", "acao": "tentar_credito"}]
    bia = intel.bloco_da_carteira(bloco, "Bia Teste")
    assert set(bia) == {"versao", "gerado_em", "resumo_8h", "voltas"}
    assert [i["id"] for i in bia["resumo_8h"]["itens"]] == ["c9"] and bia["resumo_8h"]["total"] == 1
    assert [v["id"] for v in bia["voltas"]] == ["c9"]
    assert intel.bloco_da_carteira(bia, "Bia Teste") == bia            # aplicar duas vezes dá o mesmo
    so_permitidos = intel.bloco_da_carteira(bloco, "Bia Teste", permitidos=set())
    assert so_permitidos["resumo_8h"]["itens"] == [] and so_permitidos["voltas"] == []
    ninguem = intel.bloco_da_carteira(bloco, None)
    assert ninguem["resumo_8h"]["itens"] == [] and ninguem["voltas"] == []
    texto = json.dumps(bia, ensure_ascii=False)
    for parte in ("primeira_resposta", "objecoes", "financeiras", "custo_ia", "Ana Teste"):
        assert parte not in texto
    assert intel.bloco_da_carteira(None, "Bia Teste") is None
