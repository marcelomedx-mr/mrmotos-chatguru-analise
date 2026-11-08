# -*- coding: utf-8 -*-
"""scripts/calibrar_gamificacao.py (spec 018, seção 7): além do jogo, mostra o atendimento (checklist por vendedor),
as vendas e assistências e as réguas sugeridas, só em agregados e com rótulos V1, V2... (nenhum nome), sem gravar nada."""

import json
import os
import shutil

import sintetico


def test_calibracao_mostra_atendimento_vendas_e_reguas_sem_nome_e_sem_gravar(base_pronta, tmp_path, monkeypatch):
    base = str(tmp_path / "calibrar")
    shutil.copytree(base_pronta, base)
    monkeypatch.setenv("MRMOTOS_GAMIFICACAO_AGORA", (sintetico.REF.replace(hour=17, minute=40)).isoformat())
    antes = {n: os.path.getmtime(os.path.join(base, "dados", n)) for n in os.listdir(os.path.join(base, "dados"))}
    r = sintetico.rodar(base, "calibrar_gamificacao.py", "--semanas", "4")
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    saida = r.stdout
    for trecho in ("Atendimento (checklist por vendedor", "Vendas e assistências", "Réguas sugeridas",
                   "resposta: bronze", "atendimento: bronze", "Meta do time: partida", "Tolerância do dia limpo"):
        assert trecho in saida, trecho
    assert "V1" in saida
    # só agregados: nenhum nome de vendedor nem de cliente
    for nome in sintetico.VENDEDORES + ["VENDEDOR SINTETICO"]:
        assert nome not in saida
    texto = open(os.path.join(base, "dashboard", "data.js"), encoding="utf-8").read()
    dados = json.loads(texto[texto.index("{"):texto.rstrip().rstrip(";").rindex("}") + 1])
    for c in dados["conversas"]:
        if c.get("nome") and len(c["nome"]) >= 4:
            assert c["nome"] not in saida
    # não grava nada no dados/
    depois = {n: os.path.getmtime(os.path.join(base, "dados", n)) for n in os.listdir(os.path.join(base, "dados"))}
    assert depois == antes
