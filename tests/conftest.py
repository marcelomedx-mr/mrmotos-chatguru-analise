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


@pytest.fixture
def projeto(tmp_path):
    """Cópia do código, sem dados. Os scripts usam a pasta onde estão: nada toca o projeto real."""
    return sintetico.copiar_projeto(str(tmp_path / "projeto"))


@pytest.fixture(scope="session")
def base_pronta(tmp_path_factory):
    """Pipeline completo (juntar → pré-processar → IA simulada → painel) sobre a base sintética."""
    return sintetico.montar_base(str(tmp_path_factory.mktemp("base") / "projeto"))
