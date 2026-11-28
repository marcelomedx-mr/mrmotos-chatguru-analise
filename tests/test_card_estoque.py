"""Card da aba Estoque do sandbox (2026-10-28), testado em Node por tests/card_estoque.js: número curto no quadro,
um selo só na foto (o mais urgente), "nunca postada" e o nome do PDF baixado direto."""

import os
import shutil
import subprocess

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_card_do_estoque():
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    resultado = subprocess.run(
        [node, os.path.join(RAIZ, "tests", "card_estoque.js"), os.path.join(RAIZ, "sandbox_painel", "estoque.js")],
        cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "Card do estoque" in resultado.stdout
