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
def _fontes_de_estoque_e_vendas_so_do_teste(monkeypatch):
    """Com MRMOTOS_ESTOQUE_FONTE=api ou MRMOTOS_VENDAS_RM_FONTE=dossie no ambiente da máquina, os testes que não sobem
    um Dossiê falso consultavam o Dossiê de produção (porta 8765) e falhavam com o estoque real. Saem também
    MRMOTOS_DOSSIE_URL e a chave do histórico (MRMOTOS_ESTOQUE_HISTORICO_FONTE; o registro do Windows, onde o setx
    grava, fica de fora pelo MRMOTOS_SEM_REGISTRO=1 abaixo). Quem testa as rotas define as suas (test_estoque_rota.py,
    test_estoque_historico_dossie.py, test_vendas_rm.py)."""
    for nome in ("MRMOTOS_ESTOQUE_HISTORICO_FONTE", "MRMOTOS_ESTOQUE_FONTE", "MRMOTOS_VENDAS_RM_FONTE", "MRMOTOS_DOSSIE_URL"):
        monkeypatch.delenv(nome, raising=False)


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
    for nome in ("MRMOTOS_CHATGURU_CSV", "MRMOTOS_SELLFLUX_LEITURA",
                 # login único pelo veredus (acesso_cloudflare._var também lê o registro)
                 "MRMOTOS_ACESSO_AUD", "MRMOTOS_ACCESS_AUD", "MRMOTOS_ACCESS_EQUIPE"):
        monkeypatch.setenv(nome, "")   # registra o estado de antes: o atualizar.main grava a chave resolvida no ambiente
        monkeypatch.delenv(nome)
