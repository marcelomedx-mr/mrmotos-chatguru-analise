# -*- coding: utf-8 -*-
"""Painel no navegador (Chromium via Playwright): sem erros de JS e sem código injetado por nome de cliente."""

import os
import shutil
import subprocess

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Os testes de navegador sobem o servidor com o Python de process.env.PYTHON (sem ela, "python3", que não existe
# no Windows): passa o Python que está rodando o pytest
ENV_NAVEGADOR = {**os.environ, "PYTHON": __import__('sys').executable}


def test_fluxos_ux_no_navegador(base_pronta):
    node = shutil.which('node')
    if not node:
        pytest.skip('node não instalado')
    r = subprocess.run([node, os.path.join(RAIZ, 'tests', 'ux_smoke.js'), base_pronta],
                       cwd=RAIZ, capture_output=True, text=True, encoding='utf-8', timeout=180, env=ENV_NAVEGADOR)
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.parametrize("arquivo", ["app.js", "estoque.js", "interface.js", "operacao.js"])
def test_app_js_sem_erro_de_sintaxe(arquivo):
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    r = subprocess.run([node, "--check", os.path.join(RAIZ, "dashboard", arquivo)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_prioridade_local():
    node = shutil.which('node')
    if not node:
        pytest.skip('node não instalado')
    r = subprocess.run([node, os.path.join(RAIZ, 'tests', 'prioridade_local.js'), os.path.join(RAIZ, 'dashboard', 'operacao.js')], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_regras_de_venda():
    node = shutil.which('node')
    if not node:
        pytest.skip('node não instalado')
    r = subprocess.run([node, os.path.join(RAIZ, 'tests', 'regras_venda.js'), os.path.join(RAIZ, 'dashboard', 'operacao.js')],
                       capture_output=True, text=True, encoding='utf-8')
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
        json.dump({'teste': {'salt': salt, 'hash': m.hash_senha('senha-sintetica-123', salt),
                             'iteracoes': m.ITERACOES, 'gerente': True}}, f)
    with open(os.path.join(base, 'dados', 'classificacao_ia.json'), encoding='utf-8') as f:
        cache = json.load(f)
        cid = next(iter(cache))
    with open(os.path.join(base, 'dados', 'uso_tokens.jsonl'), 'w', encoding='utf-8') as f:
        for i in range(55):
            json.dump({'evento': f'sintetico-{i}', 'execucao': 'execucao-sintetica', 'em': '2026-10-02T12:00:00',
                       'referencia': cid, 'tipo': 'classificacao', 'modelo': 'gemini-3.8-flash', 'resultado': 'valida',
                       'tokens': {'entrada': 12, 'saida': 3}, 'detalhes': {'modo': 'incremental'}}, f)
            f.write('\n')
        json.dump({'evento': 'erro-sintetico', 'execucao': 'execucao-sintetica', 'em': '2026-10-02T13:00:00',
                   'tipo': 'audio', 'modelo': 'simulado', 'resultado': 'erro', 'tokens': {}, 'codigo_http': 429}, f)
        f.write('\n')
    r = subprocess.run([node, os.path.join(RAIZ, 'tests', 'login_smoke.js'), base, str(len(cache))], cwd=RAIZ, capture_output=True, text=True, encoding='utf-8', timeout=120, env=ENV_NAVEGADOR)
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
                       cwd=RAIZ, capture_output=True, text=True, encoding='utf-8', timeout=600, env=ENV_NAVEGADOR)
    assert r.returncode == 0, r.stdout + r.stderr
