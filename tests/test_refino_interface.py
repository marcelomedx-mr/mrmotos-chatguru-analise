"""Regressões de atendimento e filtros em uma cópia da base fictícia."""

import os
import shutil
import subprocess

import pytest


def test_refino_comportamento_no_navegador(base_pronta, tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    base = tmp_path / "refino"
    shutil.copytree(base_pronta, base)
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    resultado = subprocess.run(
        [node, os.path.join(raiz, "tests", "refino_comportamento_smoke.js"), str(base)],
        cwd=raiz, capture_output=True, text=True, encoding="utf-8", timeout=120,
        env={**os.environ, "MRMOTOS_SEM_IA": "1"},
    )
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
