"""Regras do celular premium (spec 019, frente D), testadas em Node, sem navegador:
- motor de gestos (sandbox_painel/gestos.js) por tests/gestos_regras.js: limiares, cancelamento, borda elástica,
  folha com rascunho, hora do evento e movimento reduzido;
- telas (sandbox_painel/app.js) por tests/celular_regras.js: agenda das retomadas, iniciais e o "por que" das motos."""

import os
import shutil
import subprocess

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_regras_dos_gestos():
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    resultado = subprocess.run(
        [node, os.path.join(RAIZ, "tests", "gestos_regras.js"), os.path.join(RAIZ, "sandbox_painel", "gestos.js")],
        cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "Regras dos gestos ok" in resultado.stdout


def test_gestos_carregam_depois_do_shell_e_entram_na_lista_do_servidor():
    """O motor clica nos botões que o app.js e o apple-shell.js montam: carrega por último. Arquivo novo do painel
    entra em ARQUIVOS_DO_PAINEL (login de carteira só baixa o que está na lista)."""
    import re
    import servidor
    html = open(os.path.join(RAIZ, "sandbox_painel", "index.html"), encoding="utf-8").read()
    scripts = re.findall(r'<script src="([^"]+)"', html)
    assert scripts[-1] == "gestos.js", scripts
    assert "gestos.js" in servidor.ARQUIVOS_DO_PAINEL


def test_regras_das_telas_do_celular():
    """Faixa dos próximos 7 dias e fila por dia, iniciais no lugar de foto e o "por que" das motos da ficha
    (sandbox_painel/app.js), testados em Node por tests/celular_regras.js."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    resultado = subprocess.run(
        [node, os.path.join(RAIZ, "tests", "celular_regras.js"), os.path.join(RAIZ, "sandbox_painel", "app.js")],
        cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "Regras das telas do celular ok" in resultado.stdout
