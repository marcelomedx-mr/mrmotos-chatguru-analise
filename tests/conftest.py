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


@pytest.fixture(autouse=True)
def _chaves_da_maquina_fora(monkeypatch):
    """As chaves que valem do registro do Windows (atualizar.variavel) não podem mudar o resultado dos testes:
    com o setx do dono (ex.: MRMOTOS_CHATGURU_CSV=0), os testes do ChatGuru passariam a ignorar os CSVs."""
    monkeypatch.setenv("MRMOTOS_SEM_REGISTRO", "1")
    for nome in ("MRMOTOS_CHATGURU_CSV", "MRMOTOS_SELLFLUX_LEITURA", "MRMOTOS_ZERNIO_RESPOSTAS",
                 # login único pelo veredus (acesso_cloudflare._var também lê o registro)
                 "MRMOTOS_ACESSO_AUD", "MRMOTOS_ACCESS_AUD", "MRMOTOS_ACCESS_EQUIPE"):
        monkeypatch.setenv(nome, "")   # registra o estado de antes: o atualizar.main grava a chave resolvida no ambiente
        monkeypatch.delenv(nome)
