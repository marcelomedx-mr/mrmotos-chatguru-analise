# -*- coding: utf-8 -*-
"""Inteligência comercial no 03 (spec 019, frente G): bloco `inteligencia` no data.js, sem dado de cliente; a foto das
8h é tirada uma vez por dia e gravada em dados/inteligencia_estado.json; motivo de perda com código e mensagem copiada
lidos dos registros do servidor; falha aqui não derruba o painel. Base sintética (nomes inventados)."""

import json
import os
import shutil
from datetime import timedelta

import sintetico


def _data_js(base):
    texto = open(os.path.join(base, "dashboard", "data.js"), encoding="utf-8").read()
    return json.loads(texto[texto.index("{"):texto.rstrip().rstrip(";").rindex("}") + 1])


def _gravar(base, nome, dados):
    with open(os.path.join(base, "dados", nome), "w", encoding="utf-8") as f:
        f.write(dados if isinstance(dados, str) else json.dumps(dados, ensure_ascii=False))


def _rodar_03(base, monkeypatch, agora):
    monkeypatch.setenv("MRMOTOS_GAMIFICACAO_AGORA", agora.isoformat())
    r = sintetico.rodar(base, "03_analisar_conversas.py")
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    return r


def test_pipeline_produz_o_bloco_sem_dado_de_cliente(base_pronta):
    dados = _data_js(base_pronta)
    bloco = dados["inteligencia"]
    assert bloco["versao"] == 1
    for parte in ("primeira_resposta", "objecoes", "financeiras", "perdas", "mensagem_sugerida", "custo_ia", "resumo_8h"):
        assert bloco[parte]["como"], parte
    texto = json.dumps(bloco, ensure_ascii=False)
    for c in dados["conversas"]:
        for valor in (c["nome"], c["telefone"], c["whatsapp"]):
            if valor and len(valor) >= 4:
                assert valor not in texto


def test_foto_das_8h_registros_e_reuso_no_mesmo_dia(base_pronta, tmp_path, monkeypatch):
    base = str(tmp_path / "foto")
    shutil.copytree(base_pronta, base)
    dados = _data_js(base)
    ids = [c["id"] for c in dados["conversas"]]
    agora = sintetico.REF + timedelta(minutes=18)          # terça, 17h40
    _gravar(base, "retomadas.json", {ids[0]: [{"em": "2026-09-01T10:00", "por": "teste", "resultado": "perdido",
                                                "motivo": "outra_loja", "proximo_em": None, "obs": "",
                                                "ultima_msg_iso": None}]})
    # o registro como o servidor grava (POST /api/mensagem-copiada): uma linha por cópia, sem o texto
    _gravar(base, "mensagens_copiadas.jsonl", json.dumps({"em": "2026-09-10T10:00:00", "id": ids[1], "por": "teste",
                                                         "vendedor": None, "origem": "ia", "modelo": None, "tela": "fila",
                                                         "ultima_msg_iso": None, "msgs_lead": 1,
                                                         "ultimo_autor": "lead"}) + "\n")
    r = _rodar_03(base, monkeypatch, agora)
    assert "Inteligência comercial" in r.stdout
    bloco = _data_js(base)["inteligencia"]
    resumo = bloco["resumo_8h"]
    assert resumo["dia"] == "2026-09-22" and resumo["em"] == "2026-09-22T17:40"
    assert resumo["loja"] and len(resumo["loja"]) <= 10 and set(resumo["loja"][0]) == {"id", "grupo", "motivo", "prioridade"}
    assert set(resumo["vendedores"]) <= set(sintetico.VENDEDORES)
    estado = json.load(open(os.path.join(base, "dados", "inteligencia_estado.json"), encoding="utf-8"))
    assert estado["resumo_8h"] == resumo
    perdas = {x["codigo"]: x for x in bloco["perdas"]["contagem"]}
    assert perdas["outra_loja"]["registro"] == 1
    assert bloco["mensagem_sugerida"]["copias"] == 1
    # Mais tarde no mesmo dia: a mesma foto (não refaz)
    _rodar_03(base, monkeypatch, agora + timedelta(hours=2))
    assert _data_js(base)["inteligencia"]["resumo_8h"]["em"] == "2026-09-22T17:40"


def test_antes_das_8h_sem_foto_e_estado_ilegivel_se_refaz(base_pronta, tmp_path, monkeypatch):
    base = str(tmp_path / "cedo")
    shutil.copytree(base_pronta, base)
    caminho = os.path.join(base, "dados", "inteligencia_estado.json")
    if os.path.exists(caminho):
        os.remove(caminho)
    cedo = sintetico.REF.replace(hour=7, minute=10)
    _rodar_03(base, monkeypatch, cedo)
    assert _data_js(base)["inteligencia"]["resumo_8h"]["em"] is None and not os.path.exists(caminho)
    _gravar(base, "inteligencia_estado.json", "{ estado cortado")
    _rodar_03(base, monkeypatch, sintetico.REF)
    assert _data_js(base)["inteligencia"]["resumo_8h"]["em"] == sintetico.REF.strftime("%Y-%m-%dT%H:%M")
    assert json.load(open(caminho, encoding="utf-8"))["resumo_8h"]["dia"] == "2026-09-22"


def test_chave_sombra_tira_o_bloco_do_painel_e_zero_desliga(base_pronta, tmp_path, monkeypatch):
    """MRMOTOS_INTELIGENCIA=sombra: calcula e grava dados/inteligencia_sombra.json, fora do data.js (para publicar o 03
    antes do filtro por papel do servidor sem o bloco chegar a quem não é gerente); 0: nem calcula."""
    base = str(tmp_path / "sombra")
    shutil.copytree(base_pronta, base)
    sombra = os.path.join(base, "dados", "inteligencia_sombra.json")
    monkeypatch.setenv("MRMOTOS_INTELIGENCIA", "sombra")
    r = _rodar_03(base, monkeypatch, sintetico.REF)
    assert "Inteligência comercial (sombra)" in r.stdout
    assert "inteligencia" not in _data_js(base)
    assert json.load(open(sombra, encoding="utf-8"))["versao"] == 1
    os.remove(sombra)
    monkeypatch.setenv("MRMOTOS_INTELIGENCIA", "0")
    r = _rodar_03(base, monkeypatch, sintetico.REF)
    assert "inteligencia" not in _data_js(base) and not os.path.exists(sombra)
    assert "Inteligência comercial" not in r.stdout


def test_falha_na_inteligencia_nao_derruba_o_painel(base_pronta, tmp_path, monkeypatch):
    base = str(tmp_path / "falha")
    shutil.copytree(base_pronta, base)
    with open(os.path.join(base, "inteligencia.py"), "a", encoding="utf-8") as f:
        f.write("\n\ndef montar_bloco(*a, **k):\n    raise RuntimeError('quebrado de propósito')\n")
    r = _rodar_03(base, monkeypatch, sintetico.REF)
    assert "Inteligência comercial não calculada" in r.stdout
    dados = _data_js(base)
    assert "inteligencia" not in dados and dados["conversas"] and "avaliacao" in dados
