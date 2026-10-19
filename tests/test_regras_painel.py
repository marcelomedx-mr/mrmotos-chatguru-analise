"""Regras de negócio do painel novo (sandbox_painel/operacao.js), testadas em Node por tests/regras_painel_v2.js.

Antes rodavam só à mão; aqui entram no pytest e, com isso, no CI do GitHub."""

import os
import shutil
import subprocess

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_regras_do_painel_v2():
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    resultado = subprocess.run(
        [node, os.path.join(RAIZ, "tests", "regras_painel_v2.js"), os.path.join(RAIZ, "sandbox_painel", "operacao.js")],
        cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "Regras do painel v2" in resultado.stdout
