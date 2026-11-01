# -*- coding: utf-8 -*-
"""Fixtures dos testes: uma cópia do código numa pasta temporária, com a base sintética."""

import importlib.util
import os
import sys

import pytest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)

import sintetico  # noqa: E402


def carregar(caminho, nome=None):
    """Carrega um arquivo .py como módulo (os scripts começam com número)."""
    spec = importlib.util.spec_from_file_location(nome or os.path.basename(caminho)[:-3], caminho)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture(autouse=True)
def _chave_do_historico_so_do_teste(monkeypatch):
    """A chave MRMOTOS_ESTOQUE_HISTORICO_FONTE é lida primeiro do registro do Windows (onde o setx grava): nos testes
    vale só o ambiente que o teste definir, mesmo que o dono já tenha ligado a chave nesta máquina.
    Pelo mesmo motivo saem MRMOTOS_ESTOQUE_FONTE e MRMOTOS_DOSSIE_URL: com MRMOTOS_ESTOQUE_FONTE=api no ambiente da
    máquina, os testes que não sobem um Dossiê falso consultavam o Dossiê de produção (porta 8765) e falhavam com o
    estoque real. Quem testa a rota define as duas (test_estoque_rota.py)."""
    for nome in ("MRMOTOS_ESTOQUE_HISTORICO_FONTE", "MRMOTOS_ESTOQUE_FONTE", "MRMOTOS_DOSSIE_URL"):
        monkeypatch.delenv(nome, raising=False)
    if sys.platform == "win32":
        import winreg
        original = winreg.QueryValueEx

        def consulta(chave, nome):
            if nome == "MRMOTOS_ESTOQUE_HISTORICO_FONTE":
                raise FileNotFoundError(nome)
            return original(chave, nome)
        monkeypatch.setattr(winreg, "QueryValueEx", consulta)


@pytest.fixture
def projeto(tmp_path):
    """Cópia do código, sem dados. Os scripts usam a pasta onde estão: nada toca o projeto real."""
    return sintetico.copiar_projeto(str(tmp_path / "projeto"))


@pytest.fixture(scope="session")
def base_pronta(tmp_path_factory):
    """Pipeline completo (juntar → pré-processar → IA simulada → painel) sobre a base sintética."""
    return sintetico.montar_base(str(tmp_path_factory.mktemp("base") / "projeto"))
