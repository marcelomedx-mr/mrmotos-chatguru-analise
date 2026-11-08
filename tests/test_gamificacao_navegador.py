"""Jogo do atendimento no sandbox (sandbox_painel/gamificacao.js), no Chromium.

A base sintética é refeita com MRMOTOS_GAMIFICACAO=1 (o 03 põe o bloco gamificacao no data.js) e o relógio do
navegador fica em 22/09/2026 17:40. Roda tests/gamificacao_verificacoes.js pelo tests/gamificacao_smoke.js no
computador e no celular (375 px), nos temas escuro e claro. Sem o Playwright, é pulado."""

import json
import os
import shutil
import subprocess
import sys
from datetime import timedelta

import pytest

from test_sandbox_navegador import RAIZ, _tem_playwright


def test_jogo_no_navegador(base_pronta, tmp_path, monkeypatch):
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    if not _tem_playwright(node):
        pytest.skip("playwright não instalado (npm i playwright && npx playwright install chromium)")
    from conftest import sintetico
    base = str(tmp_path / "jogo")
    shutil.copytree(base_pronta, base)
    for nome in ("retomadas.json", "retomados.json", "ajustes_leads.json", "metas.json", "vendedores_inativos.json",
                 "gamificacao_estado.json"):
        caminho = os.path.join(base, "dados", nome)
        if os.path.exists(caminho):
            os.remove(caminho)
    sintetico.gravar_vendas_time(base)
    with open(os.path.join(base, "dados", "gamificacao_config.json"), "w", encoding="utf-8") as f:
        json.dump({"inicio_piloto": "2026-08-31", "premio_meta_time": "Almoço do time"}, f)
    monkeypatch.setenv("MRMOTOS_GAMIFICACAO", "1")
    monkeypatch.setenv("MRMOTOS_GAMIFICACAO_AGORA", (sintetico.REF + timedelta(minutes=18)).isoformat())
    r = sintetico.rodar(base, "03_analisar_conversas.py")
    assert r.returncode == 0 and "Jogo do atendimento (ligado)" in r.stdout, r.stdout[-2000:] + r.stderr[-2000:]
    shutil.copytree(os.path.join(RAIZ, "sandbox_painel"), os.path.join(base, "sandbox_painel"), dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("_*", "data.js", "mensagens.js", "cadencia_retomada.js", "__pycache__"))
    r = subprocess.run([sys.executable, os.path.join(base, "scripts", "cadencia_retomada.py"), "--sandbox"],
                       cwd=base, capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    prints = os.environ.get("MRMOTOS_PRINTS_JOGO")   # pasta para guardar as telas (opcional, para conferir à mão)
    r = subprocess.run([node, os.path.join(RAIZ, "tests", "gamificacao_smoke.js"), base, *([prints] if prints else [])],
                       cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", timeout=600,
                       env={**os.environ, "PYTHON": sys.executable})
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Jogo ok" in r.stdout
