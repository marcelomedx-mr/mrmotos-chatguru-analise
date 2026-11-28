# -*- coding: utf-8 -*-
"""A mesma moto não aparece duas vezes em "Saíram do estoque" (01/11/2026).

O site antigo usava /produtos/<slug>/ e o novo usa /motos/<slug>/. O histórico podia ter um endereço e o Dossiê o
outro; a junção das saídas comparava o endereço exato e a moto saía duas vezes na lista (86 linhas para 62 motos com
o histórico do Painel, 107 com o do Dossiê). Dados inventados."""

import json
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
import estoque_central  # noqa: E402

ANTIGO = "https://mrmotos.com.br/produtos/moto-teste-2020-2021/"
NOVO = "https://mrmotos.com.br/motos/moto-teste-2020-2021/"


def test_mesma_moto_com_endereco_antigo_e_novo_sai_uma_vez(tmp_path, monkeypatch):
    monkeypatch.setenv("MRMOTOS_ESTOQUE_HISTORICO_FONTE", "site")
    historico = {"inicio": "2026-09-24", "atualizado_em": "2026-11-01", "motos": {
        ANTIGO: {"nome": "Moto Teste 2020/2021", "primeira_vez": "2026-09-24", "ultima_vez": "2026-10-09",
                 "precos": [["2026-09-24", 30000]], "ausente_desde": "2026-10-10", "ausente_ate": "2026-10-12"},
        NOVO: {"nome": "Moto Teste 2020/2021", "primeira_vez": "2026-09-30", "ultima_vez": "2026-10-09",
               "precos": [["2026-09-30", 30000]], "ausente_desde": "2026-10-10", "ausente_ate": "2026-10-12"},
    }}
    (tmp_path / "estoque_historico.json").write_text(json.dumps(historico), encoding="utf-8")
    (tmp_path / "estoque.json").write_text(json.dumps({"lido_em": "2026-11-01T10:00", "itens": []}), encoding="utf-8")
    central = {"fontes": {"site_listado_em": "2026-11-01T09:00"}, "motos": [], "gerado_em": "2026-11-01T09:00",
               "saidas": {NOVO: {"motivo": "venda", "data": "2026-10-10", "fonte": "revendamais",
                                 "slug": "moto-teste-2020-2021", "titulo": "Moto Teste 2020/2021"}}}
    r = estoque_central.montar(str(tmp_path), central)
    da_moto = [s for s in r["saidas"] if s["url"].rstrip("/").endswith("moto-teste-2020-2021")]
    assert len(da_moto) == 1
    assert da_moto[0]["motivo"] == "venda"
