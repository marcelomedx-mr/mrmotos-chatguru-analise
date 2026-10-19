# -*- coding: utf-8 -*-
"""O sandbox do redesign não pode servir por HTTP as cópias de dados e logins (pastas com `_`)."""

import os

import pytest

import servidor_sandbox


@pytest.mark.parametrize("caminho", [
    "/_dados_teste/painel_usuarios.json",
    "/_dados_sintetico/vendas.json",
    "/_base_sintetica/dashboard/data.js",
    "/%5fdados_teste/painel_usuarios.json",
    "/%5Fdados_teste/painel_usuarios.json",
    "/vendor/../_dados_teste/vendas.json",
    "/vendor/..%2f_dados_teste/vendas.json",
    "/vendor%5c_dados_teste/vendas.json",
    "/_dados_teste/vendas.json?v=1",
])
def test_pastas_com_sublinhado_nao_sao_servidas(caminho):
    assert servidor_sandbox.caminho_privado(caminho)


@pytest.mark.parametrize("caminho", ["/", "/index.html", "/style.css?v=2", "/vendor/chart.umd.min.js", "/data.js"])
def test_arquivos_do_painel_continuam_servidos(caminho):
    assert not servidor_sandbox.caminho_privado(caminho)


def test_translate_path_de_pasta_privada_cai_em_arquivo_inexistente():
    handler = servidor_sandbox.SandboxHandler.__new__(servidor_sandbox.SandboxHandler)
    handler.directory = servidor_sandbox.SANDBOX_DIR
    destino = handler.translate_path("/_dados_teste/painel_usuarios.json")
    assert not os.path.exists(destino)
    assert "_dados_teste" not in destino
