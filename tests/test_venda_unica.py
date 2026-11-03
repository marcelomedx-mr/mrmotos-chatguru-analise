# -*- coding: utf-8 -*-
"""Venda única (spec 016, item 3): código MR na venda confirmada, GET /api/vendas/confirmadas (contrato, sem dado do
cliente) e a conferência do mês Painel × RevendaMais. Só dados inventados."""

import json
import os

import pytest

import contrato
from conftest import carregar
from test_servidor import pedir, servidor  # noqa: F401 (fixture)

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHAVE = b"k" * 32
TELEFONE, NOME = "(62) 99999-0001", "Cliente Inventado"
CONTRATO = os.path.join(RAIZ, "docs", "contratos", "vendas-confirmadas.v1.json")


@pytest.fixture
def vu():
    return carregar(os.path.join(RAIZ, "venda_unica.py"), "venda_unica_teste")


@pytest.fixture
def vr():
    return carregar(os.path.join(RAIZ, "vendas_rm.py"), "vendas_rm_venda_unica")


def esquema():
    with open(CONTRATO, encoding="utf-8") as f:
        return json.load(f)


def venda(dia, codigo=None, **extra):
    return dict({"status": "confirmada", "moto": "Moto Teste 300", "codigo": codigo, "valor": 19900, "data": dia,
                 "vendedor": "Vendedor Teste", "obs": f"ligar para {NOME}", "por": "ana", "em": dia + "T10:00"}, **extra)


@pytest.mark.parametrize("entrada,saida", [("MR21001", "MR21001"), (" mr21001 ", "MR21001"), ("", None), (None, None)])
def test_codigo_valido(vu, entrada, saida):
    assert vu.codigo_valido(entrada) == saida


@pytest.mark.parametrize("ruim", ["MR2100", "MR210011", "AB21001", "MR2100A", 21001])
def test_codigo_invalido(vu, ruim):
    with pytest.raises(ValueError):
        vu.codigo_valido(ruim)


def test_confirmadas_no_formato_sem_dado_do_cliente(vu, vr):
    vendas = {"c1": venda("2026-11-02", "MR29001"), "c2": venda("2026-10-01", "MR29002"),
              "c3": {"status": "negada", "obs": "x", "por": "ana", "em": "2026-11-01T10:00"}}
    conversas = [{"id": "c1", "telefone": TELEFONE, "canal": "Instagram", "nome": NOME}]
    r = vu.confirmadas(vendas, conversas, CHAVE, vr.impressao, desde="2026-10-15")
    assert contrato.validar(r, esquema()) == []
    item, = r["vendas"]                                            # c2 é antes de "desde"; c3 foi negada
    assert (item["codigo"], item["canal"], item["vendedor"], item["registrado_por"]) == ("MR29001", "Instagram", "Vendedor Teste", "ana")
    assert item["tel"] == vr.impressao(TELEFONE, CHAVE) and item["id"] and item["id"] != "c1"
    texto = json.dumps(r, ensure_ascii=False)
    assert NOME not in texto and "99999" not in texto and "19900" not in texto and "Moto Teste" not in texto


def test_confirmadas_sem_chave_sai_sem_impressoes(vu, vr):
    r = vu.confirmadas({"c1": venda("2026-11-02", "MR29001")}, [{"id": "c1", "telefone": TELEFONE}], None, vr.impressao)
    assert r["vendas"][0]["tel"] is None and r["vendas"][0]["id"] is None
    with pytest.raises(ValueError):
        vu.confirmadas({}, [], None, vr.impressao, desde="ontem")


def test_conferencia_do_mes(vu):
    vendas = {"a": venda("2026-11-03", "MR29001"),          # nos dois
              "b": venda("2026-11-10", "MR29002"),          # só no Painel
              "c": venda("2026-11-12"),                     # sem código
              "d": venda("2026-10-30", "MR29004")}          # outubro no Painel, novembro no RevendaMais
    rm = [{"data": "2026-11-04", "codigo": "MR29001", "veiculo": "MOTO TESTE", "ano": "2022", "vendedor": "V", "tel": "x" * 24},
          {"data": "2026-11-20", "codigo": "MR29003", "veiculo": "OUTRA MOTO", "ano": "2021", "vendedor": "V"},
          {"data": "2026-11-02", "codigo": "MR29004", "veiculo": "TERCEIRA", "ano": "2020", "vendedor": "V"},
          {"data": "2026-11-05", "codigo": "lixo", "veiculo": "SEM CÓDIGO", "ano": "", "vendedor": "V"}]
    r = vu.conferencia(vendas, rm, "2026-11")
    assert [i["codigo"] for i in r["nos_dois"]] == ["MR29001"] and r["nos_dois"][0]["rm"] == "2026-11-04"
    assert [i["codigo"] for i in r["so_painel"]] == ["MR29002"]
    assert [i["codigo"] for i in r["so_revendamais"]] == [None, "MR29003"]     # MR29004 casou com o Painel de outubro
    assert [i["data"] for i in r["painel_sem_codigo"]] == ["2026-11-12"]
    assert r["totais"] == {"painel": 3, "revendamais": 4}
    assert NOME not in json.dumps(r, ensure_ascii=False)
    with pytest.raises(ValueError):
        vu.conferencia({}, [], "2026-13")


# ── rotas do servidor ────────────────────────────────────────────────────────

def test_venda_com_codigo_pela_tela_e_a_rota_de_leitura(servidor):  # noqa: F811
    m, porta, dados = servidor
    base = {"id": "c9", "status": "confirmada", "moto": "Moto Teste 300", "valor": 45900, "data": "2026-11-02", "vendedor": "Bruna"}
    assert pedir(porta, "POST", "/api/vendas", "ana", dict(base, codigo="MR2900"))[0] == 400
    status, _, r = pedir(porta, "POST", "/api/vendas", "ana", dict(base, codigo="mr29001"))
    assert status == 200 and r["venda"]["codigo"] == "MR29001"
    assert pedir(porta, "GET", "/api/vendas/confirmadas")[0] == 401
    assert pedir(porta, "GET", "/api/vendas/confirmadas", "beto")[0] == 403
    assert pedir(porta, "GET", "/api/vendas/confirmadas?desde=ontem", "ana")[0] == 400
    status, _, r = pedir(porta, "GET", "/api/vendas/confirmadas?desde=2026-11-01", "ana")
    assert status == 200 and contrato.validar(r, esquema()) == []
    assert [(v["codigo"], v["data"], v["registrado_por"]) for v in r["vendas"]] == [("MR29001", "2026-11-02", "ana")]
    assert "45900" not in json.dumps(r)


def test_conferencia_pela_rota_mostra_o_que_so_esta_no_revendamais(servidor, monkeypatch):  # noqa: F811
    m, porta, dados = servidor
    monkeypatch.setattr(m, "DADOS_DIR", str(dados))
    (dados / "vendas_rm.json").write_text(json.dumps({"vendas": [
        {"id": "rm1", "data": "2026-11-05", "codigo": "MR29007", "veiculo": "MOTO SÓ NO RM", "ano": "2023", "vendedor": "V"}]}),
        encoding="utf-8")
    assert pedir(porta, "GET", "/api/vendas/conferencia?mes=2026-11", "beto")[0] == 403
    assert pedir(porta, "GET", "/api/vendas/conferencia?mes=nov", "ana")[0] == 400
    status, _, r = pedir(porta, "GET", "/api/vendas/conferencia?mes=2026-11", "ana")
    assert status == 200
    assert [(i["codigo"], i["moto"]) for i in r["so_revendamais"]] == [("MR29007", "MOTO SÓ NO RM 2023")]
