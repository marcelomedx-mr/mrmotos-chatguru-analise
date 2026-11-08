"""Bugs do app.js do painel corrigidos em 2026-11-08, testados em Node (dados inventados):

- tests/busca_telefone.js: a busca por telefone (lista de Leads e Ctrl+K) acha o cliente gravado no formato antigo do
  WhatsApp, sem o 9, e o contrário;
- tests/cruzamentos_painel.js: aplicarVendas não desfaz o estoque que cruzarEstoque casou com o lead, e "Outros /
  Não informado" da barra de modalidades não desconta duas vezes quem está em duas modalidades."""

import os
import shutil
import subprocess

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# A correção foi feita no sandbox; a produção (dashboard/) recebe na publicação do painel
# (scripts/publicar_painel.py copia o sandbox). Até lá o caso da produção é uma falha esperada e conhecida.
@pytest.mark.parametrize("pasta", [
    pytest.param("dashboard", marks=pytest.mark.xfail(reason="corrigido no sandbox; chega à produção na publicação", strict=False)),
    "sandbox_painel",
])
@pytest.mark.parametrize("script, aviso", [
    ("busca_telefone.js", "Busca por telefone"),
    ("cruzamentos_painel.js", "Cruzamentos do painel"),
])
def test_app_js_em_node(pasta, script, aviso):
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    resultado = subprocess.run(
        [node, os.path.join(RAIZ, "tests", script), os.path.join(RAIZ, pasta, "app.js")],
        cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert aviso in resultado.stdout
