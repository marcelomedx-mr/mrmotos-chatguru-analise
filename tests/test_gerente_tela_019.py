# -*- coding: utf-8 -*-
"""Tela da gestão do gerente e da inteligência comercial (spec 019, frentes E e G): regras puras do
sandbox_painel/gerente.js em Node (tests/regras_gerente.js) e as ligações com o servidor (lista de arquivos que a
carteira baixa, códigos do motivo da perda e origens da mensagem copiada). Sem dado de cliente."""

import ast
import os
import re
import shutil
import subprocess

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SANDBOX = os.path.join(RAIZ, "sandbox_painel")


def _ler(*partes):
    with open(os.path.join(RAIZ, *partes), encoding="utf-8") as f:
        return f.read()


def _constante_python(texto, nome):
    """O valor literal de NOME = ... num arquivo .py, sem importar o módulo (o servidor sobe threads ao importar)."""
    arvore = ast.parse(texto)
    for no in arvore.body:
        if isinstance(no, ast.Assign) and any(isinstance(a, ast.Name) and a.id == nome for a in no.targets):
            valor = no.value
            if isinstance(valor, ast.Call) and getattr(valor.func, "id", "") == "frozenset":
                valor = valor.args[0]
            return ast.literal_eval(valor)
    raise AssertionError(f"{nome} não encontrado")


def test_regras_da_tela_do_gerente():
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    r = subprocess.run([node, os.path.join(RAIZ, "tests", "regras_gerente.js"), os.path.join(SANDBOX, "gerente.js"),
                        os.path.join(SANDBOX, "operacao.js")], cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Regras da gestão do gerente e da inteligência ok" in r.stdout


def test_scripts_do_sandbox_estao_na_lista_da_carteira():
    """Script novo do painel que a carteira não pode baixar quebra a página do vendedor (404 no gerente.js): todo script
    próprio do sandbox_painel/index.html está em servidor.ARQUIVOS_DO_PAINEL."""
    html = _ler("sandbox_painel", "index.html")
    proprios = {s for s in re.findall(r'<script src="([^"]+)"', html) if s not in ("data.js", "mensagens.js")}
    assert "gerente.js" in proprios
    lista = _constante_python(_ler("servidor.py"), "ARQUIVOS_DO_PAINEL")
    assert proprios <= set(lista), proprios - set(lista)


def test_motivos_da_perda_iguais_aos_do_servidor_e_da_inteligencia():
    js = _ler("sandbox_painel", "gerente.js")
    bloco = re.search(r"const GER_MOTIVOS_PERDA = \[(.*?)\];", js, re.S).group(1)
    codigos = tuple(re.findall(r"\['([a-z_]+)',", bloco))
    assert codigos == tuple(_constante_python(_ler("servidor.py"), "MOTIVOS_PERDA"))
    assert codigos == tuple(_constante_python(_ler("inteligencia.py"), "MOTIVOS_PERDA"))
