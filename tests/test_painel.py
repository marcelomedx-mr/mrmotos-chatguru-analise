# -*- coding: utf-8 -*-
"""Painel no navegador (Chromium via Playwright): sem erros de JS e sem código injetado por nome de cliente."""

import os
import shutil
import subprocess

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_app_js_sem_erro_de_sintaxe():
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    r = subprocess.run([node, "--check", os.path.join(RAIZ, "dashboard", "app.js")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_prioridade_local():
    node = shutil.which('node')
    if not node:
        pytest.skip('node não instalado')
    r = subprocess.run([node, os.path.join(RAIZ, 'tests', 'prioridade_local.js'), os.path.join(RAIZ, 'dashboard', 'operacao.js')], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_login_e_correcao_no_navegador(base_pronta, tmp_path):
    import json
    import sys
    from conftest import carregar
    node = shutil.which('node')
    if not node:
        pytest.skip('node não instalado')
    base = str(tmp_path / 'login')
    shutil.copytree(base_pronta, base)
    sys.path.insert(0, base)
    m = carregar(os.path.join(base, 'servidor.py'), 'srv_login')
    sys.path.remove(base)
    salt = 'ab' * 16
    with open(os.path.join(base, 'dados', 'painel_usuarios.json'), 'w', encoding='utf-8') as f:
        json.dump({'teste': {'salt': salt, 'hash': m.hash_senha('senha-sintetica-123', salt)}}, f)
    r = subprocess.run([node, os.path.join(RAIZ, 'tests', 'login_smoke.js'), base], cwd=RAIZ, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr


def test_painel_no_navegador(base_pronta):
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    tem_playwright = subprocess.run(
        [node, "-e", "try{require('playwright')}catch(e){require('/opt/node22/lib/node_modules/playwright')}"],
        cwd=RAIZ, capture_output=True).returncode == 0
    if not tem_playwright:
        pytest.skip("playwright não instalado (npm i playwright && npx playwright install chromium)")
    r = subprocess.run([node, os.path.join(RAIZ, "tests", "painel_smoke.js"), base_pronta],
                       cwd=RAIZ, capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout + r.stderr
