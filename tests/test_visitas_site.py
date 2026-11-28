# -*- coding: utf-8 -*-
"""Procura no site (visitas_site.py) e a rota do sandbox: só contagens, nunca a senha."""

import json

import visitas_site
import servidor_sandbox


def test_normalizar_descarta_slug_invalido_e_calcula_conversao():
    dados = visitas_site.normalizar({"geradoEm": "x", "motos": [
        {"slug": "honda-cb-500f-2020-2021", "visitas7d": 10, "whatsapp7d": 1, "visitas30d": 40, "whatsapp30d": 3},
        {"slug": "../etc", "visitas7d": 99},
        {"slug": "yamaha-mt-03", "visitas7d": "abc", "visitas30d": None},
    ]}, lido_em="2026-10-20 10:00")
    assert set(dados["motos"]) == {"honda-cb-500f-2020-2021", "yamaha-mt-03"}
    honda = dados["motos"]["honda-cb-500f-2020-2021"]
    assert honda["conversao30d"] == 7.5 and honda["simulacoes7d"] == 0
    assert dados["motos"]["yamaha-mt-03"]["visitas7d"] == 0
    assert dados["lido_em"] == "2026-10-20 10:00"


def test_sem_senha_usa_a_ultima_leitura(tmp_path, monkeypatch):
    monkeypatch.setattr(visitas_site, "senha", lambda: None)
    assert visitas_site.atualizar(str(tmp_path)) == (None, "variável MRMOTOS_METRICAS_TOKEN não definida")
    visitas_site.gravar({"lido_em": "ontem", "motos": {}}, str(tmp_path))
    dados, erro = visitas_site.atualizar(str(tmp_path))
    assert dados["lido_em"] == "ontem" and erro


def test_falha_no_site_nao_expoe_a_senha(tmp_path, monkeypatch):
    monkeypatch.setattr(visitas_site, "senha", lambda: "SENHA-SECRETA")
    def falha(token, **k):
        raise RuntimeError(f"erro com {token}")
    monkeypatch.setattr(visitas_site, "buscar", falha)
    dados, erro = visitas_site.atualizar(str(tmp_path))
    assert dados is None and "SENHA-SECRETA" not in erro


def test_leitura_ok_grava_na_pasta_pedida(tmp_path, monkeypatch):
    monkeypatch.setattr(visitas_site, "senha", lambda: "t")
    monkeypatch.setattr(visitas_site, "buscar", lambda token: visitas_site.normalizar({"motos": [{"slug": "a-b", "visitas7d": 3}]}))
    dados, erro = visitas_site.atualizar(str(tmp_path))
    assert erro is None
    salvo = json.loads((tmp_path / visitas_site.ARQUIVO).read_text(encoding="utf-8"))
    assert salvo["motos"]["a-b"]["visitas7d"] == 3


def test_slug_do_link_do_anuncio():
    assert servidor_sandbox._slug_do_link("https://mrmotos.com.br/motos/honda-cb-500f-2020-2021/") == "honda-cb-500f-2020-2021"
    assert servidor_sandbox._slug_do_link("https://mrmotos.com.br/produtos/yamaha-mt-03/?x=1") == "yamaha-mt-03"
    assert servidor_sandbox._slug_do_link("https://mrmotos.com.br/blog/post/") is None
