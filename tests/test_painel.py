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
