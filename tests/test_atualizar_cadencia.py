# -*- coding: utf-8 -*-
"""O atualizar.py refaz o cartão "Quando retomar" (dashboard/cadencia_retomada.js) a cada rodada, depois do painel.
Antes o arquivo só chegava na publicação do sandbox e o cartão ficava parado no dia dela (2026-10-22)."""

import json
import os
import sys

from conftest import carregar


def _atualizar(projeto):
    return carregar(os.path.join(projeto, "atualizar.py"), "atualizar_cadencia_teste")


def test_etapa_grava_o_cartao_do_painel_e_falha_so_avisa(projeto, monkeypatch):
    at = _atualizar(projeto)
    chamadas = []
    monkeypatch.setattr(at, "rodar", lambda caminho, *args: chamadas.append((os.path.basename(caminho), args)) or 0)
    etapas, avisos = {}, []
    at.atualizar_cadencia(etapas, avisos)
    assert chamadas == [("cadencia_retomada.py", ("--painel",))]
    assert etapas == {"cadencia": "ok"} and avisos == []

    monkeypatch.setattr(at, "rodar", lambda caminho, *args: 1)
    etapas, avisos = {}, []
    at.atualizar_cadencia(etapas, avisos)   # não sai do programa: o painel já foi gerado
    assert etapas == {"cadencia": "falhou"}
    assert any("Quando retomar" in a for a in avisos)


def test_rodada_refaz_o_cartao_depois_do_painel_e_antes_do_backup(projeto, monkeypatch):
    at = _atualizar(projeto)
    ordem = []
    monkeypatch.setattr(at, "rodar", lambda caminho, *args: ordem.append(os.path.basename(caminho)) or 0)
    monkeypatch.setattr(at, "chave_gemini", lambda: False)        # sem IA paga no teste
    monkeypatch.setenv("MRMOTOS_ARQUIVOS_RAW", "[]")              # lista da rodada pronta, como a vigia passa
    monkeypatch.setattr(sys, "argv", ["atualizar.py", "--sem-abrir"])
    at.main()
    assert ordem.index("03_analisar_conversas.py") < ordem.index("cadencia_retomada.py") < ordem.index("backup.py")
    with open(at.ETAPAS_PATH, encoding="utf-8") as f:
        assert json.load(f)["etapas"]["cadencia"] == "ok"


def test_base_com_o_cartao_gerado_pelo_script(base_pronta):
    # O script de verdade, rodado pela base sintética: só números agregados, no formato que o painel lê
    with open(os.path.join(base_pronta, "dashboard", "cadencia_retomada.js"), encoding="utf-8") as f:
        texto = f.read()
    assert texto.startswith("// Gerado por scripts/cadencia_retomada.py")
    dados = json.loads(texto[texto.index("{"):texto.rstrip().rstrip(";").rindex("}") + 1])
    assert {"toque", "intervalo", "hora"} <= set(dados)
    assert not os.path.exists(os.path.join(base_pronta, "dashboard", "cadencia_retomada.js.tmp"))
