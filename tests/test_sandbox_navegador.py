"""O sandbox (sandbox_painel/) no Chromium, antes de publicar na produção.

Os testes de navegador de test_painel.py abrem a produção (dashboard/). Este abre o sandbox com a base sintética
(casos fixos das melhorias de venda em tests/sintetico.py) e o relógio do navegador no dia da base, e roda
tests/sandbox_verificacoes.js pelo tests/sandbox_smoke.js. Sem o Playwright (esta máquina), é pulado; o CI roda."""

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


def test_sandbox_no_navegador(base_pronta, tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    if not _tem_playwright(node):
        pytest.skip("playwright não instalado (npm i playwright && npx playwright install chromium)")
    base = str(tmp_path / "sandbox")
    shutil.copytree(base_pronta, base)
    # A base da sessão é compartilhada: os outros testes de navegador gravam registros nela (o painel_smoke registra
    # um contato no 1º cliente da fila, que é o caso "quente"). O sandbox começa dos registros da base gerada.
    from conftest import sintetico
    for nome in ("retomadas.json", "retomados.json", "ajustes_leads.json", "metas.json", "vendedores_inativos.json"):
        caminho = os.path.join(base, "dados", nome)
        if os.path.exists(caminho):
            os.remove(caminho)
    sintetico.gravar_vendas_time(base)
    # O código do sandbox, sem cópias de dados (pastas com "_") nem o cartão gerado com a base real
    shutil.copytree(os.path.join(RAIZ, "sandbox_painel"), os.path.join(base, "sandbox_painel"), dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("_*", "data.js", "mensagens.js", "cadencia_retomada.js", "__pycache__"))
    # Cartão "Quando retomar": gerado a partir da própria base sintética
    r = subprocess.run([sys.executable, os.path.join(base, "scripts", "cadencia_retomada.py"), "--sandbox"],
                       cwd=base, capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    r = subprocess.run([node, os.path.join(RAIZ, "tests", "sandbox_smoke.js"), base], cwd=RAIZ, capture_output=True,
                       text=True, encoding="utf-8", timeout=600, env={**os.environ, "PYTHON": sys.executable})
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Sandbox ok" in r.stdout
