# -*- coding: utf-8 -*-
"""Avaliação do atendimento no servidor (spec 018, seções 4 e 9): o bloco `avaliacao` do data.js filtrado por papel
(carteira e equipe sem ser gerente: só a própria entrada e o time em percentual; gerente: tudo) e as rotas de
contestação (permissão, prazo, um pedido por evento, gerente decide, auditoria). Nomes inventados."""

import base64
import http.client
import http.server
import json
import os
import sys
import threading
from datetime import datetime, timedelta

import pytest

from conftest import carregar

BETO, CAIO, DUDA = "Beto Vendedor", "Caio Vendedor", "Duda Vendedora"
SENHA = "senha-segura-123"


@pytest.fixture
def servidor(projeto, tmp_path, monkeypatch):
    sys.path.insert(0, projeto)
    m = carregar(os.path.join(projeto, "servidor.py"), "servidor_avaliacao_teste")
    sys.path.remove(projeto)
    dados = tmp_path / "dados"
    dados.mkdir()
    for nome, arq in (("USUARIOS_PATH", "painel_usuarios.json"), ("RETOMADAS_PATH", "retomadas.json"),
                      ("RETOMADOS_PATH", "retomados.json"), ("VENDAS_PATH", "vendas.json"),
                      ("REGISTROS_LOG_PATH", "registros_log.jsonl"), ("METAS_PATH", "metas.json"),
                      ("VENDEDORES_INATIVOS_PATH", "vendedores_inativos.json"), ("AJUSTES_PATH", "ajustes_leads.json"),
                      ("AVALIACAO_CONTESTACOES_PATH", "avaliacao_contestacoes.json")):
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


def pedir(porta, metodo, caminho, usuario=None, corpo=None, tipo="application/json"):
    con = http.client.HTTPConnection("127.0.0.1", porta, timeout=10)
    cab = {}
    if usuario:
        cab["Authorization"] = "Basic " + base64.b64encode(f"{usuario}:{SENHA}".encode()).decode()
    if corpo is not None:
        cab["Content-Type"] = tipo
        corpo = json.dumps(corpo).encode()
    con.request(metodo, caminho, body=corpo, headers=cab)
    r = con.getresponse()
    dados = r.read()
    return r.status, (json.loads(dados) if dados and r.getheader("Content-Type", "").startswith("application/json") else dados)


def _data_js(corpo):
    texto = corpo.decode("utf-8")
    return json.loads(texto[texto.index("{"):texto.rindex("}") + 1])


def _semana(dias_atras=7):
    """Segunda de uma semana passada (a anterior à atual: ainda dentro do prazo de contestação)."""
    hoje = datetime.now().date()
    seg = hoje - timedelta(days=hoje.weekday()) if hoje.weekday() != 6 else hoje + timedelta(days=1)
    return seg - timedelta(days=dias_atras)


def _montar(m, dash, pessoas=(BETO, CAIO, DUDA)):
    av = m.avaliacao
    s1, velha = _semana().isoformat(), _semana(28).isoformat()
    eventos = {
        BETO: [av.evento(s1, BETO, "resposta_fora", "meu", s1 + "T10:00", "fora", "lead das 10:00 passou de 15 min", 0.5),
               av.evento(s1, BETO, "resposta", "meu", s1 + "T11:00", "ok", "respondeu o lead em 4 min úteis"),
               av.evento(velha, BETO, "resposta_fora", "meu", velha + "T10:00", "fora", "lead antigo")],
        CAIO: [av.evento(s1, CAIO, "resposta_fora", "dele", s1 + "T10:00", "fora", "lead do colega")],
    }

    def linha(inicio):
        return {"inicio": inicio, "fechada": True, "corrigida": False, "resposta": [3, 5], "retomada": [1, 4],
                "atendimento": {"feitos": 6, "aplicaveis": 10, "itens": {}}, "vendas": {"fechadas": 1, "assistencias": 0},
                "esquecidos": 2, "abandonados": 1, "ritmo": [4, 6], "cordialidade": 7.5, "clareza": 8.0}
    bloco = {"versao": 1, "gerado_em": "2026-11-08T12:00", "semanas": [s1], "regras": {"itens_roteiro": list(av.ITENS_ROTEIRO)},
             "time": {"semanas": [{"inicio": s1, "fechada": True, "resposta": [9, 20], "retomada": [2, 10],
                                   "atendimento": {"feitos": 30, "aplicaveis": 60, "itens": {}}, "vendas": 4, "sem_dono": 1,
                                   "fila_noite": [3, 6], "no_prazo": [10, 30], "sem_resposta_1dia": [2, 30], "t1_p50": 14}]},
             "vendedores": {v: {"semanas": [linha(s1)], "eventos": [dict(e, contestavel=True) for e in eventos.get(v, [])],
                                "contestacoes": []} for v in pessoas},
             "nomes_sem_dono": ["NOME DO OUTRO SISTEMA"]}
    conversas = [{"id": "meu", "vendedor_principal": BETO, "nome": "Cliente B", "vendedores": [BETO, CAIO],
                  "roteiro_por_vendedor": {BETO: {"se_apresentou": "sim"}, CAIO: {"se_apresentou": "nao"}, "_fonte": "regra"},
                  "venda_credito": {"fechou": CAIO, "assistencias": [BETO], "conferir": True}},
                 {"id": "dele", "vendedor_principal": CAIO, "nome": "Cliente C"}]
    conteudo = {"meta": {}, "templates_retomada": [], "conversas": conversas, "avaliacao": bloco}
    (dash / "data.js").write_text("const DASHBOARD_DATA = " + json.dumps(conteudo, ensure_ascii=False) + ";", encoding="utf-8")
    return eventos


def test_carteira_recebe_so_a_propria_avaliacao_e_o_time_em_percentual(servidor):
    m, porta, _, dash = servidor
    _montar(m, dash)
    status, corpo = pedir(porta, "GET", "/data.js", "beto")
    assert status == 200
    dados = _data_js(corpo)
    av = dados["avaliacao"]
    assert set(av["vendedores"]) == {BETO} and "nomes_sem_dono" not in av
    texto = json.dumps(av, ensure_ascii=False)
    assert CAIO not in texto and DUDA not in texto and "cordialidade" not in texto and "clareza" not in texto
    assert all(e["vendedor"] == BETO for e in av["vendedores"][BETO]["eventos"])
    time_ = av["time"]["semanas"][0]
    assert time_["percentual"] == {"resposta": 0.45, "retomada": 0.2, "no_prazo": 0.333, "fila_noite": 0.5,
                                   "sem_resposta_1dia": 0.067, "atendimento": 0.5}
    assert set(time_) == {"inicio", "fechada", "percentual"}
    # conversa: só o próprio checklist; da venda, só se foi ele (o nome do colega e o "conferir" saem)
    meu = next(c for c in dados["conversas"] if c["id"] == "meu")
    assert meu["roteiro_por_vendedor"] == {BETO: {"se_apresentou": "sim"}, "_fonte": "regra"}
    assert meu["venda_credito"] == {"fechou": None, "fechou_colega": True, "assistencias": [BETO]}
    # o gerente recebe tudo
    dados = _data_js(pedir(porta, "GET", "/data.js", "ana")[1])
    assert set(dados["avaliacao"]["vendedores"]) == {BETO, CAIO, DUDA} and dados["avaliacao"]["nomes_sem_dono"]
    assert next(c for c in dados["conversas"] if c["id"] == "meu")["venda_credito"]["fechou"] == CAIO


def test_menos_de_3_pessoas_sem_percentual_do_time(servidor):
    m, porta, _, dash = servidor
    _montar(m, dash, pessoas=(BETO, CAIO))
    av = _data_js(pedir(porta, "GET", "/data.js", "beto")[1])["avaliacao"]
    assert av["time"]["semanas"] == [{"inicio": _semana().isoformat(), "fechada": True}]


def test_equipe_sem_ser_gerente_ve_as_conversas_mas_so_a_propria_avaliacao(servidor):
    m, porta, dados_dir, dash = servidor
    _montar(m, dash)
    usuarios = m.carregar(m.USUARIOS_PATH, {})
    usuarios["beto"]["escopo"] = "equipe"
    m.salvar(m.USUARIOS_PATH, usuarios)
    dados = _data_js(pedir(porta, "GET", "/data.js", "beto")[1])
    assert {c["id"] for c in dados["conversas"]} == {"meu", "dele"}
    assert set(dados["avaliacao"]["vendedores"]) == {BETO}
    # dentro das conversas: só o próprio checklist e, da venda, se foi ele (nem o nome do colega, nem o "conferir")
    meu = next(c for c in dados["conversas"] if c["id"] == "meu")
    assert meu["roteiro_por_vendedor"] == {BETO: {"se_apresentou": "sim"}, "_fonte": "regra"}
    assert meu["venda_credito"] == {"fechou": None, "fechou_colega": True, "assistencias": [BETO]}
    # login sem vendedor e sem ser gerente: só o time
    dados = _data_js(pedir(porta, "GET", "/data.js", "recepcao")[1])
    assert dados["avaliacao"]["vendedores"] == {} and "percentual" in dados["avaliacao"]["time"]["semanas"][0]
    meu = next(c for c in dados["conversas"] if c["id"] == "meu")
    assert "roteiro_por_vendedor" not in meu
    assert meu["venda_credito"] == {"fechou": None, "fechou_colega": True, "assistencias": []}


def test_transferencia_guarda_quando_o_responsavel_mudou(servidor):
    """`em` muda a cada correção; `responsavel_em` só quando o responsável muda (a avaliação e o jogo contam a
    transferência dele). Ajuste antigo, sem o campo: a primeira correção guarda o `em` antigo."""
    m, porta, dados_dir, dash = servidor
    _montar(m, dash)
    ajustes = dados_dir / "ajustes_leads.json"
    ajustes.write_text(json.dumps({"meu": {"campos": {"responsavel": CAIO}, "por": "ana", "em": "2026-11-01T10:00",
                                           "obs": ""}}), encoding="utf-8")
    assert pedir(porta, "POST", "/api/ajustes", "ana", {"id": "meu", "campos": {"responsavel": CAIO, "prioridade": "alta"}})[0] == 200
    gravado = json.loads(ajustes.read_text(encoding="utf-8"))["meu"]
    assert gravado["responsavel_em"] == "2026-11-01T10:00" and gravado["em"] > "2026-11-01T10:00"
    # o vendedor (agora responsável) corrige outro campo: a transferência e a data dela ficam
    assert pedir(porta, "POST", "/api/ajustes", "caio", {"id": "meu", "campos": {"prioridade": "media"}})[0] == 200
    gravado = json.loads(ajustes.read_text(encoding="utf-8"))["meu"]
    assert gravado["campos"]["responsavel"] == CAIO and gravado["responsavel_em"] == "2026-11-01T10:00"
    # o gerente transfere de novo: a data passa a ser a de agora
    assert pedir(porta, "POST", "/api/ajustes", "ana", {"id": "meu", "campos": {"responsavel": BETO}})[0] == 200
    gravado = json.loads(ajustes.read_text(encoding="utf-8"))["meu"]
    assert gravado["responsavel_em"] == gravado["em"] > "2026-11-01T10:00"
    # sem responsável, sem a data
    assert pedir(porta, "POST", "/api/ajustes", "ana", {"id": "meu", "campos": {"prioridade": "alta"}})[0] == 200
    assert "responsavel_em" not in json.loads(ajustes.read_text(encoding="utf-8"))["meu"]


def test_contestar_so_o_proprio_evento_com_falta_no_prazo_e_uma_vez(servidor):
    m, porta, dados_dir, dash = servidor
    eventos = _montar(m, dash)
    falta, acerto, velho = eventos[BETO]
    corpo = {"evento": falta["id"], "motivo": "estava atendendo um cliente na loja"}
    assert pedir(porta, "POST", "/api/avaliacao/contestar", "ana", corpo)[0] == 403          # gerente sem vendedor
    assert pedir(porta, "POST", "/api/avaliacao/contestar", "recepcao", corpo)[0] == 403
    assert pedir(porta, "POST", "/api/avaliacao/contestar", "beto", {**corpo, "evento": eventos[CAIO][0]["id"]})[0] == 404
    assert pedir(porta, "POST", "/api/avaliacao/contestar", "beto", {**corpo, "evento": "x"})[0] == 400
    assert pedir(porta, "POST", "/api/avaliacao/contestar", "beto", {**corpo, "motivo": "x" * 301})[0] == 400
    assert pedir(porta, "POST", "/api/avaliacao/contestar", "beto", {**corpo, "motivo": "  "})[0] == 400
    assert pedir(porta, "POST", "/api/avaliacao/contestar", "beto", {**corpo, "evento": acerto["id"]})[0] == 409   # sem falta
    assert pedir(porta, "POST", "/api/avaliacao/contestar", "beto", {**corpo, "evento": velho["id"]})[0] == 409    # fora do prazo
    assert pedir(porta, "POST", "/api/avaliacao/contestar", "beto", corpo, tipo="text/plain")[0] == 415
    status, resposta = pedir(porta, "POST", "/api/avaliacao/contestar", "beto", corpo)
    assert status == 200 and resposta["contestacao"]["status"] == "pendente"
    assert pedir(porta, "POST", "/api/avaliacao/contestar", "beto", corpo)[0] == 409             # um pedido por evento
    gravado = json.loads((dados_dir / "avaliacao_contestacoes.json").read_text(encoding="utf-8"))
    assert gravado == {resposta["id"]: {**resposta["contestacao"]}}
    assert m.avaliacao.validar_contestacoes(gravado) == gravado
    log = [json.loads(x) for x in (dados_dir / "registros_log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert log[-1]["tipo"] == "avaliacao_contestacao" and log[-1]["por"] == "beto" and log[-1]["id"] == falta["id"]


def test_so_o_gerente_decide_e_cada_um_ve_as_suas(servidor):
    m, porta, dados_dir, dash = servidor
    eventos = _montar(m, dash)
    _, r1 = pedir(porta, "POST", "/api/avaliacao/contestar", "beto", {"evento": eventos[BETO][0]["id"], "motivo": "cobri o colega"})
    _, r2 = pedir(porta, "POST", "/api/avaliacao/contestar", "caio", {"evento": eventos[CAIO][0]["id"], "motivo": "estava de folga"})
    assert set(pedir(porta, "GET", "/api/avaliacao/contestacoes", "ana")[1]) == {r1["id"], r2["id"]}
    assert set(pedir(porta, "GET", "/api/avaliacao/contestacoes", "beto")[1]) == {r1["id"]}
    assert pedir(porta, "GET", "/api/avaliacao/contestacoes", "recepcao")[1] == {}
    decisao = {"id": r1["id"], "decisao": "aceita", "nota": "confere com a escala"}
    assert pedir(porta, "POST", "/api/avaliacao/decidir", "beto", decisao)[0] == 403
    assert pedir(porta, "POST", "/api/avaliacao/decidir", "ana", {**decisao, "decisao": "talvez"})[0] == 400
    assert pedir(porta, "POST", "/api/avaliacao/decidir", "ana", {**decisao, "id": "c000000000ff"})[0] == 404
    status, resposta = pedir(porta, "POST", "/api/avaliacao/decidir", "ana", decisao)
    assert status == 200 and resposta["contestacao"]["status"] == "aceita" and resposta["contestacao"]["decidido_por"] == "ana"
    assert pedir(porta, "POST", "/api/avaliacao/decidir", "ana", decisao)[0] == 409   # já decidida
    gravado = json.loads((dados_dir / "avaliacao_contestacoes.json").read_text(encoding="utf-8"))
    assert gravado[r1["id"]]["nota"] == "confere com a escala" and gravado[r2["id"]]["status"] == "pendente"
    log = [json.loads(x) for x in (dados_dir / "registros_log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert log[-1]["tipo"] == "avaliacao_decisao" and log[-1]["antes"]["status"] == "pendente"
    # a aceita vale para o 03 na rodada seguinte (avaliacao.congelar / montar_bloco): o evento passa a "time"
    corrigido = m.avaliacao.aplicar_contestacoes(eventos[BETO], gravado)[0]
    assert corrigido["resultado"] == "time" and corrigido["contestacao"]["status"] == "aceita"


def test_auditoria_da_contestacao_sem_o_texto_livre(servidor):
    """LGPD: o registros_log.jsonl fica para sempre; o motivo e a nota (texto livre, pode trazer dado de cliente por
    engano) ficam só no arquivo de contestações, que guarda 13 semanas. No log, o tamanho e um hash curto."""
    m, porta, dados_dir, dash = servidor
    eventos = _montar(m, dash)
    motivo, nota = "estava atendendo um cliente na loja (teste)", "conferido na escala da semana (teste)"
    _, r = pedir(porta, "POST", "/api/avaliacao/contestar", "beto", {"evento": eventos[BETO][0]["id"], "motivo": motivo})
    assert pedir(porta, "POST", "/api/avaliacao/decidir", "ana", {"id": r["id"], "decisao": "recusada", "nota": nota})[0] == 200
    texto = (dados_dir / "registros_log.jsonl").read_text(encoding="utf-8")
    assert "atendendo" not in texto and "escala" not in texto
    contestou, decidiu = [json.loads(x) for x in texto.splitlines()][-2:]
    assert contestou["tipo"] == "avaliacao_contestacao" and contestou["depois"]["vendedor"] == BETO
    assert contestou["depois"]["motivo_tamanho"] == len(motivo) and len(contestou["depois"]["motivo_hash"]) == 12
    assert decidiu["tipo"] == "avaliacao_decisao" and decidiu["antes"]["status"] == "pendente"
    assert decidiu["depois"]["status"] == "recusada" and decidiu["depois"]["nota_tamanho"] == len(nota)
    assert decidiu["depois"]["motivo_hash"] == contestou["depois"]["motivo_hash"]
    gravado = json.loads((dados_dir / "avaliacao_contestacoes.json").read_text(encoding="utf-8"))[r["id"]]
    assert gravado["motivo"] == motivo and gravado["nota"] == nota   # o texto fica só aqui


def test_gerente_ligado_a_vendedor_nao_decide_a_propria_contestacao(servidor):
    """Revisão humana (LGPD art. 20) é de outra pessoa: o gerente que também atende não decide o pedido dele."""
    m, porta, dados_dir, dash = servidor
    eventos = _montar(m, dash)
    usuarios = m.carregar(m.USUARIOS_PATH, {})
    usuarios["caio"]["gerente"] = True   # gerente ligado ao vendedor Caio
    m.salvar(m.USUARIOS_PATH, usuarios)
    status, r = pedir(porta, "POST", "/api/avaliacao/contestar", "caio", {"evento": eventos[CAIO][0]["id"], "motivo": "estava de folga"})
    assert status == 200
    decisao = {"id": r["id"], "decisao": "aceita", "nota": "confere"}
    assert pedir(porta, "POST", "/api/avaliacao/decidir", "caio", decisao)[0] == 403
    gravado = json.loads((dados_dir / "avaliacao_contestacoes.json").read_text(encoding="utf-8"))
    assert gravado[r["id"]]["status"] == "pendente"
    # outro gerente decide; e o gerente ligado decide o pedido de um colega
    _, r2 = pedir(porta, "POST", "/api/avaliacao/contestar", "beto", {"evento": eventos[BETO][0]["id"], "motivo": "cobri o colega"})
    assert pedir(porta, "POST", "/api/avaliacao/decidir", "ana", decisao)[0] == 200
    assert pedir(porta, "POST", "/api/avaliacao/decidir", "caio", {**decisao, "id": r2["id"]})[0] == 200
