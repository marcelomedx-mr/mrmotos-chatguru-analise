"""Consertos de tela da análise de 09/11/2026 (pacote 1) no Chromium, sobre o sandbox (sandbox_painel/) com a base
sintética: sinal sem "Principal: vendedor", barra do Pulso do Estoque, exportação registrada antes de baixar, as duas
réguas de 15 min, toque de 44 px no Atender e no menu, campos de 16 px e contraste no celular. Roda
tests/consertos_smoke.js. Sem node ou Playwright, é pulado."""

import os
import shutil
import subprocess
import sys

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _tem_playwright(node):
    return subprocess.run(
        [node, "-e", "try{require('playwright')}catch(e){require('/opt/node22/lib/node_modules/playwright')}"],
        cwd=RAIZ, capture_output=True).returncode == 0


def test_consertos_no_navegador(base_pronta, tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    if not _tem_playwright(node):
        pytest.skip("playwright não instalado (npm i playwright && npx playwright install chromium)")
    base = str(tmp_path / "consertos")
    shutil.copytree(base_pronta, base)
    # Os outros testes de navegador gravam registros na base da sessão: aqui a fila é a da base gerada
    for nome in ("retomadas.json", "retomados.json", "ajustes_leads.json"):
        caminho = os.path.join(base, "dados", nome)
        if os.path.exists(caminho):
            os.remove(caminho)
    shutil.copytree(os.path.join(RAIZ, "sandbox_painel"), os.path.join(base, "sandbox_painel"), dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("_*", "data.js", "mensagens.js", "cadencia_retomada.js", "__pycache__"))
    r = subprocess.run([sys.executable, os.path.join(base, "scripts", "cadencia_retomada.py"), "--sandbox"],
                       cwd=base, capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    r = subprocess.run([node, os.path.join(RAIZ, "tests", "consertos_smoke.js"), base], cwd=RAIZ, capture_output=True,
                       text=True, encoding="utf-8", timeout=600, env={**os.environ, "PYTHON": sys.executable})
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Consertos ok" in r.stdout
