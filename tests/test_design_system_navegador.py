"""Design system no Chromium (spec 019, frente B): fonte mínima desenhada, curvas dos tokens, números alinhados,
sem rolagem lateral em 1440/768/375 (claro e escuro) e movimento reduzido suave. Roda tests/design_smoke.js sobre o
sandbox (sandbox_painel/) com a base sintética. Sem node ou Playwright, é pulado; o CI roda."""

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


def test_design_system_no_navegador(base_pronta, tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    if not _tem_playwright(node):
        pytest.skip("playwright não instalado (npm i playwright && npx playwright install chromium)")
    base = str(tmp_path / "design")
    shutil.copytree(base_pronta, base)
    shutil.copytree(os.path.join(RAIZ, "sandbox_painel"), os.path.join(base, "sandbox_painel"), dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("_*", "data.js", "mensagens.js", "cadencia_retomada.js", "__pycache__"))
    r = subprocess.run([sys.executable, os.path.join(base, "scripts", "cadencia_retomada.py"), "--sandbox"],
                       cwd=base, capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    r = subprocess.run([node, os.path.join(RAIZ, "tests", "design_smoke.js"), base], cwd=RAIZ, capture_output=True,
                       text=True, encoding="utf-8", timeout=600, env={**os.environ, "PYTHON": sys.executable})
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Design system ok" in r.stdout
