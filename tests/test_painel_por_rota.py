# -*- coding: utf-8 -*-
"""Etapa 7c da spec 016: a tela recebe os dados por rota, pelo papel de quem pediu.

- data.js sai sempre montado pelo servidor (nunca o arquivo direto do disco), para todo papel: gerente e equipe
  recebem a base da loja, a carteira só as conversas dela.
- mensagens.js (todas as conversas de todos os clientes) não sai para ninguém: a ficha pede a conversa aberta
  em /api/conversa/ID.
- /api/metas para login de carteira: só a meta da loja e a dele, sem quem gravou (auditoria P-10).
Tudo com dados inventados.
"""

import gzip
import http.client
import json

import pytest

from test_servidor import pedir, servidor  # noqa: F401  (fixture reaproveitada)
from test_seguranca_painel import mudar_usuarios

CONTEUDO = {"meta": {"total_conversas": 2}, "templates_retomada": ["modelo da loja"], "estoque": {"itens": []},
            "conversas": [
                {"id": "meu", "vendedor_principal": "Beto Vendedor", "nome": "Cliente B"},
                {"id": "outro", "vendedor_principal": "Ana", "nome": "Segredo A"}]}


@pytest.fixture
def painel(servidor, tmp_path, monkeypatch):  # noqa: F811
    m, porta, dados = servidor
    dash = tmp_path / "dashboard"
    dash.mkdir()
    monkeypatch.setattr(m, "DASHBOARD_DIR", str(dash))
    (dash / "data.js").write_text("// Dados gerados automaticamente - 03/11/2026 10:00:00\nconst DASHBOARD_DATA = "
                                  + json.dumps(CONTEUDO) + ";\n", encoding="utf-8")
    (dash / "mensagens.js").write_text('window.MENSAGENS = {"outro": [["", "", "", "Segredo A", 0, 0]]};',
                                       encoding="utf-8")
    (dash / "index.html").write_text("<!doctype html>painel", encoding="utf-8")
    return m, porta, dash


def _objeto(corpo):
    texto = corpo.decode("utf-8")
    assert texto.startswith("const DASHBOARD_DATA = "), "data.js montado pelo servidor, sem o cabeçalho do arquivo"
    dados = json.loads(texto[len("const DASHBOARD_DATA = "):].rstrip().rstrip(";"))
    # o servidor acrescenta o horário da loja (spec 019) para todo papel; o resto é o que veio do arquivo
    assert dados.pop("horario_loja")["vigente"]["dias"]
    return dados


def _pedir_gzip(porta, caminho, usuario):
    import base64
    con = http.client.HTTPConnection("127.0.0.1", porta, timeout=10)
    cab = {"Authorization": "Basic " + base64.b64encode(f"{usuario}:senha-segura-123".encode()).decode(),
           "Accept-Encoding": "gzip"}
    con.request("GET", caminho, headers=cab)
    r = con.getresponse()
    return r.status, dict(r.getheaders()), r.read()


@pytest.mark.parametrize("usuario, ajuste", [("ana", {}), ("beto", {"escopo": "equipe"})])
def test_gerente_e_equipe_recebem_a_base_pela_rota(painel, usuario, ajuste):
    m, porta, _ = painel
    if ajuste:
        mudar_usuarios(m, beto=ajuste)
    status, cab, corpo = pedir(porta, "GET", "/data.js", usuario)
    assert status == 200 and cab["Cache-Control"] == "no-store"
    assert cab["Content-Type"].startswith("application/javascript")
    assert _objeto(corpo) == CONTEUDO

    status, cab, comprimido = _pedir_gzip(porta, "/data.js", usuario)
    assert status == 200 and cab["Content-Encoding"] == "gzip"
    assert _objeto(gzip.decompress(comprimido)) == CONTEUDO


def test_carteira_recebe_so_a_dela_pela_mesma_rota(painel):
    _, porta, _ = painel
    for pedido in (lambda: pedir(porta, "GET", "/data.js", "beto")[2],
                   lambda: gzip.decompress(_pedir_gzip(porta, "/data.js", "beto")[2])):
        dados = _objeto(pedido())
        assert [c["id"] for c in dados["conversas"]] == ["meu"]
        assert dados["templates_retomada"] == [] and dados["meta"]["total_conversas"] == 1


def test_base_da_equipe_e_montada_uma_vez_por_versao_do_arquivo(painel, monkeypatch):
    m, porta, dash = painel
    montagens = []
    original = m.corpo_data_js
    monkeypatch.setattr(m, "corpo_data_js", lambda d: montagens.append(1) or original(d))
    for _ in range(3):
        assert pedir(porta, "GET", "/data.js", "ana")[0] == 200
    assert len(montagens) <= 2, "a base inteira não é remontada a cada pedido"
    antes = len(montagens)
    novo = dict(CONTEUDO, conversas=CONTEUDO["conversas"][:1])
    (dash / "data.js").write_text("const DASHBOARD_DATA = " + json.dumps(novo) + ";", encoding="utf-8")
    assert _objeto(pedir(porta, "GET", "/data.js", "ana")[2])["conversas"] == novo["conversas"]
    assert len(montagens) == antes + 1


@pytest.mark.parametrize("usuario, ajuste", [("ana", {}), ("beto", {"escopo": "equipe"}), ("beto", {})])
@pytest.mark.parametrize("url", ["/mensagens.js", "/MENSAGENS.JS", "/%6Densagens.js", "/mensagens.js?v=1",
                                 "/mensagens.js.", "/mensagens.js%20", "/MENSAG~1.JS", "/./mensagens.js"])
def test_mensagens_js_nao_sai_para_ninguem(painel, usuario, ajuste, url):
    m, porta, _ = painel
    if ajuste:
        mudar_usuarios(m, beto=ajuste)
    for metodo in ("GET", "HEAD"):
        status, _, corpo = pedir(porta, metodo, url, usuario)
        assert status in (403, 404), (metodo, url)
        assert b"Segredo A" not in (corpo if isinstance(corpo, bytes) else json.dumps(corpo).encode())


def test_head_do_data_js_nao_manda_corpo(painel):
    _, porta, _ = painel
    for usuario in ("ana", "beto"):
        status, cab, corpo = pedir(porta, "HEAD", "/data.js", usuario)
        assert status == 200 and not corpo and int(cab["Content-Length"]) > 0


def test_ficha_continua_trazendo_a_conversa_aberta(painel):
    _, porta, _ = painel
    status, _, corpo = pedir(porta, "GET", "/api/conversa/outro", "ana")
    assert status == 200 and corpo["mensagens"]
    assert pedir(porta, "GET", "/api/conversa/outro", "beto")[0] == 403


METAS = {"2026-11": {"loja": 30, "vendedores": {"Beto Vendedor": 8, "Ana": 12}, "por": "ana", "em": "2026-11-01T09:00"},
         "2026-10": {"loja": 25, "vendedores": {"Ana": 10}, "por": "ana", "em": "2026-10-01T09:00"}}


def test_carteira_ve_so_a_meta_da_loja_e_a_dela(painel):
    m, porta, _ = painel
    m.salvar(m.METAS_PATH, METAS)
    assert pedir(porta, "GET", "/api/metas", "beto")[2] == {
        "2026-11": {"loja": 30, "vendedores": {"Beto Vendedor": 8}},
        "2026-10": {"loja": 25, "vendedores": {}}}
    assert pedir(porta, "GET", "/api/metas", "ana")[2] == METAS
    mudar_usuarios(m, beto={"escopo": "equipe"})
    assert pedir(porta, "GET", "/api/metas", "beto")[2] == METAS


def test_jogo_do_atendimento_na_carteira_so_a_propria_entrada(painel):
    """gamificacao.bloco_da_carteira no _enviar_data_js: o login de carteira recebe só a própria entrada em
    `vendedores`, sem a análise do gerente e sem o em_risco das conversas dos colegas; o gerente recebe tudo."""
    m, porta, dash = painel
    jogo = {"versao": 1, "semana": {"inicio": "2026-11-16"}, "regras": {"versao": 1},
            "time": {"no_prazo": {"feitos": 98, "total": 230, "taxa": 0.426}, "membros": 5,
                     "meta": {"alvo": 0.4, "batida": True}},
            "vendedores": {"Beto Vendedor": {"semana": {"estrelas": 3}}, "Ana": {"semana": {"estrelas": 5}}},
            "analise": {"Ana": {"revisao": ["outro"]}}, "risco_por_vendedor": {"Ana": 1}}
    conteudo = dict(CONTEUDO, gamificacao=jogo, conversas=[
        dict(CONTEUDO["conversas"][0], em_risco={"desde": "2026-11-18T13:00", "ate": "2026-11-18T17:00", "vendedor": "Beto Vendedor"}),
        dict(CONTEUDO["conversas"][1], em_risco={"desde": "2026-11-18T12:00", "ate": "2026-11-18T16:00", "vendedor": "Ana"})])
    (dash / "data.js").write_text("const DASHBOARD_DATA = " + json.dumps(conteudo) + ";\n", encoding="utf-8")
    carteira = _objeto(pedir(porta, "GET", "/data.js", "beto")[2])
    assert set(carteira["gamificacao"]["vendedores"]) == {"Beto Vendedor"}
    assert "analise" not in carteira["gamificacao"] and "risco_por_vendedor" not in carteira["gamificacao"]
    assert carteira["gamificacao"]["time"]["no_prazo"] == {"taxa": 0.426}
    assert [c["em_risco"]["vendedor"] for c in carteira["conversas"]] == ["Beto Vendedor"]
    assert _objeto(pedir(porta, "GET", "/data.js", "ana")[2]) == conteudo
