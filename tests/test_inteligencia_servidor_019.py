# -*- coding: utf-8 -*-
"""Inteligência comercial no servidor (spec 019, frente G ligada à frente F): o bloco `inteligencia` do data.js vai
inteiro só para o gerente; os outros logins recebem só a própria parte (`inteligencia.bloco_da_carteira`: a foto das 8h
e as voltas do próprio vendedor), e a carteira só com as conversas dela. O registro "perdido" da retomada aceita o
motivo com código. Nomes inventados."""

import base64
import http.client
import http.server
import json
import os
import sys
import threading

import pytest

from conftest import carregar

BETO, CAIO = "Beto Vendedor", "Caio Vendedor"
SENHA = "senha-segura-123"


@pytest.fixture
def servidor(projeto, tmp_path, monkeypatch):
    sys.path.insert(0, projeto)
    m = carregar(os.path.join(projeto, "servidor.py"), "servidor_inteligencia_teste")
    sys.path.remove(projeto)
    dados = tmp_path / "dados"
    dados.mkdir()
    for nome, arq in (("USUARIOS_PATH", "painel_usuarios.json"), ("RETOMADAS_PATH", "retomadas.json"),
                      ("RETOMADOS_PATH", "retomados.json"), ("VENDAS_PATH", "vendas.json"),
                      ("REGISTROS_LOG_PATH", "registros_log.jsonl"), ("METAS_PATH", "metas.json"),
                      ("VENDEDORES_INATIVOS_PATH", "vendedores_inativos.json"), ("AJUSTES_PATH", "ajustes_leads.json")):
        monkeypatch.setattr(m, nome, str(dados / arq))
    dash = tmp_path / "dashboard"
    dash.mkdir()
    monkeypatch.setattr(m, "DASHBOARD_DIR", str(dash))
    monkeypatch.setattr(m, "BASE", projeto)
    monkeypatch.setattr(m, "ITERACOES", 1000)
    usuarios = {}
    for nome, extra in (("ana", {"gerente": True}), ("beto", {"vendedor": BETO}), ("caio", {"vendedor": CAIO}),
                        ("recepcao", {})):
        salt = "00" * 16
        usuarios[nome] = {"salt": salt, "hash": m.hash_senha(SENHA, salt), "iteracoes": m.ITERACOES, **extra}
    (dados / "painel_usuarios.json").write_text(json.dumps(usuarios), encoding="utf-8")
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), m.PainelHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield m, srv.server_address[1], dados, dash
    srv.shutdown()


def pedir(porta, metodo, caminho, usuario=None, corpo=None):
    con = http.client.HTTPConnection("127.0.0.1", porta, timeout=10)
    cab = {}
    if usuario:
        cab["Authorization"] = "Basic " + base64.b64encode(f"{usuario}:{SENHA}".encode()).decode()
    if corpo is not None:
        cab["Content-Type"] = "application/json"
        corpo = json.dumps(corpo).encode()
    con.request(metodo, caminho, body=corpo, headers=cab)
    r = con.getresponse()
    dados = r.read()
    return r.status, (json.loads(dados) if dados and r.getheader("Content-Type", "").startswith("application/json") else dados)


def _data_js(corpo):
    texto = corpo.decode("utf-8")
    return json.loads(texto[texto.index("{"):texto.rindex("}") + 1])


def _item(cid, grupo="quentes"):
    return {"id": cid, "grupo": grupo, "motivo": "Esperando resposta há 2 h", "prioridade": "alta"}


def _montar(dash):
    """data.js só com o bloco da inteligência (sem avaliação e sem jogo): o caminho sem filtro não pode valer para
    quem não é gerente só porque os outros blocos faltam."""
    bloco = {
        "versao": 1, "gerado_em": "2026-11-08T08:05",
        "primeira_resposta": {"como": "curva", "faixas": [{"faixa": "ate5", "leads": 60, "vendas": 3}]},
        "objecoes": {"como": "objeções", "itens": []},
        "financeiras": {"como": "bancos", "itens": []},
        "perdas": {"como": "perdas", "total": 2,
                   "voltas": [{"id": "b1", "motivo": "preco", "fonte": "registro", "acao": "avisar_mais_barata",
                               "perdido_em": "2026-10-20", "dias": 19, "vendedor": BETO},
                              {"id": "c1", "motivo": "credito_negado", "fonte": "ia", "acao": "chamar",
                               "perdido_em": "2026-10-01", "dias": 38, "vendedor": CAIO}]},
        "mensagem_sugerida": {"como": "cópias", "copias": 0},
        "custo_ia": {"como": "custo", "mes": "2026-11", "brl_min": 30.0, "brl_max": 31.0, "aviso": "vai_passar"},
        "resumo_8h": {"como": "foto", "dia": "2026-11-08", "em": "2026-11-08T08:05", "total": 3,
                      "loja": [_item("b1"), _item("b2"), _item("c1")],
                      "vendedores": {BETO: [_item("b1"), _item("b2")], CAIO: [_item("c1")]},
                      "total_por_vendedor": {BETO: 2, CAIO: 1}},
    }
    conversas = [{"id": "b1", "vendedor_principal": BETO, "nome": "Cliente B1"},
                 {"id": "b2", "vendedor_principal": CAIO, "nome": "Cliente B2"},   # na foto do Beto, mas hoje é do Caio
                 {"id": "c1", "vendedor_principal": CAIO, "nome": "Cliente C1"}]
    conteudo = {"meta": {}, "templates_retomada": [], "conversas": conversas, "inteligencia": bloco}
    (dash / "data.js").write_text("const DASHBOARD_DATA = " + json.dumps(conteudo, ensure_ascii=False) + ";",
                                  encoding="utf-8")


def _so_a_propria_parte(intel):
    assert set(intel) == {"versao", "gerado_em", "resumo_8h", "voltas"}
    texto = json.dumps(intel, ensure_ascii=False)
    for fora in ("custo_ia", "primeira_resposta", "objecoes", "financeiras", "mensagem_sugerida", "loja",
                 "total_por_vendedor", CAIO):
        assert fora not in texto, fora


def test_gerente_recebe_o_bloco_inteiro(servidor):
    _, porta, _, dash = servidor
    _montar(dash)
    intel = _data_js(pedir(porta, "GET", "/data.js", "ana")[1])["inteligencia"]
    assert intel["custo_ia"]["aviso"] == "vai_passar" and intel["primeira_resposta"]["faixas"]
    assert set(intel["resumo_8h"]["vendedores"]) == {BETO, CAIO} and len(intel["perdas"]["voltas"]) == 2


def test_equipe_sem_ser_gerente_recebe_so_a_propria_foto_e_as_proprias_voltas(servidor):
    m, porta, _, dash = servidor
    _montar(dash)
    usuarios = m.carregar(m.USUARIOS_PATH, {})
    usuarios["beto"]["escopo"] = "equipe"
    m.salvar(m.USUARIOS_PATH, usuarios)
    dados = _data_js(pedir(porta, "GET", "/data.js", "beto")[1])
    assert {c["id"] for c in dados["conversas"]} == {"b1", "b2", "c1"}   # vê a loja...
    intel = dados["inteligencia"]
    _so_a_propria_parte(intel)                                          # ...mas da inteligência só a parte dele
    assert [i["id"] for i in intel["resumo_8h"]["itens"]] == ["b1", "b2"] and intel["resumo_8h"]["total"] == 2
    assert [v["id"] for v in intel["voltas"]] == ["b1"]


def test_carteira_recebe_so_o_que_e_da_carteira(servidor):
    _, porta, _, dash = servidor
    _montar(dash)
    intel = _data_js(pedir(porta, "GET", "/data.js", "beto")[1])["inteligencia"]
    _so_a_propria_parte(intel)
    # b2 estava na foto das 8h do Beto, mas a conversa hoje é do Caio: sai da carteira e o total acompanha
    assert [i["id"] for i in intel["resumo_8h"]["itens"]] == ["b1"] and intel["resumo_8h"]["total"] == 1
    assert [v["id"] for v in intel["voltas"]] == ["b1"]


def test_login_sem_vendedor_recebe_listas_vazias(servidor):
    _, porta, _, dash = servidor
    _montar(dash)
    dados = _data_js(pedir(porta, "GET", "/data.js", "recepcao")[1])
    assert dados["conversas"] == []
    intel = dados["inteligencia"]
    _so_a_propria_parte(intel)
    assert intel["resumo_8h"]["itens"] == [] and intel["voltas"] == []


# ── motivo de perda com código no registro da retomada (contrato em docs/inteligencia_comercial.md) ──────────────

def test_retomada_perdida_grava_o_motivo_com_codigo(servidor):
    _, porta, dados, dash = servidor
    _montar(dash)
    status, r = pedir(porta, "POST", "/api/retomadas", "ana", {"id": "b1", "resultado": "perdido", "motivo": "preco"})
    assert status == 200 and r["registros"][-1]["motivo"] == "preco"
    salvo = json.loads((dados / "retomadas.json").read_text(encoding="utf-8"))
    assert salvo["b1"][-1]["motivo"] == "preco"
    # código fora da lista: recusado
    status, _ = pedir(porta, "POST", "/api/retomadas", "ana", {"id": "b1", "resultado": "perdido", "motivo": "caro"})
    assert status == 400
    # sem motivo segue valendo (a tela de hoje não pergunta; o 03 usa o gargalo da IA)
    status, r = pedir(porta, "POST", "/api/retomadas", "ana", {"id": "c1", "resultado": "perdido"})
    assert status == 200 and "motivo" not in r["registros"][-1]
    # nos outros resultados o motivo é ignorado
    status, r = pedir(porta, "POST", "/api/retomadas", "ana", {"id": "c1", "resultado": "tentativa", "motivo": "preco"})
    assert status == 200 and "motivo" not in r["registros"][-1]


def test_reenvio_da_mesma_operacao_com_outro_motivo_e_recusado(servidor):
    _, porta, _, dash = servidor
    _montar(dash)
    corpo = {"id": "b1", "resultado": "perdido", "motivo": "preco", "operacao_id": "op-motivo-0000000001"}
    assert pedir(porta, "POST", "/api/retomadas", "ana", corpo)[0] == 200
    status, r = pedir(porta, "POST", "/api/retomadas", "ana", corpo)
    assert status == 200 and r.get("repetida") is True
    status, _ = pedir(porta, "POST", "/api/retomadas", "ana", dict(corpo, motivo="outra_loja"))
    assert status == 409


def test_motivos_do_servidor_sao_os_da_inteligencia(servidor):
    m = servidor[0]
    assert tuple(m.MOTIVOS_PERDA) == tuple(m.inteligencia.MOTIVOS_PERDA)


def test_inteligencia_le_o_registro_de_copias_que_o_servidor_grava(servidor):
    """O servidor grava "copiou a mensagem" e a inteligência lê: mesmo arquivo e toda origem aceita com nome na tela."""
    m = servidor[0]
    assert os.path.basename(m.MENSAGENS_COPIADAS_PATH) == m.inteligencia.ARQUIVO_COPIAS
    assert set(m.ORIGENS_MENSAGEM) <= set(m.inteligencia.ORIGENS_COPIA)
