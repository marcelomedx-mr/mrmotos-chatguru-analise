# -*- coding: utf-8 -*-
"""Avaliação do atendimento no 03 (spec 018, seções 4, 9 e 10): calculada sempre, com ou sem a chave do jogo; estado
de 12 semanas gravado; bloco `avaliacao` no data.js com eventos só das 2 últimas semanas; checklist por vendedor e
crédito da venda em cada conversa; o jogo lê os itens da avaliação; contestação aceita vale na rodada seguinte e marca
a semana; falha não derruba o painel. Base sintética (nomes inventados), sem dado pessoal na saída."""

import json
import os
import shutil
from datetime import date, timedelta

import pytest

import sintetico

VENDEDOR_SALAO = "VENDEDOR SINTETICO"   # nome do RevendaMais sem par no painel: ganha a venda com o próprio nome


def _data_js(base):
    texto = open(os.path.join(base, "dashboard", "data.js"), encoding="utf-8").read()
    return json.loads(texto[texto.index("{"):texto.rstrip().rstrip(";").rindex("}") + 1])


def _ler(base, nome):
    with open(os.path.join(base, "dados", nome), encoding="utf-8") as f:
        return json.load(f)


def _rodar_03(base, monkeypatch, modo=""):
    if modo:
        monkeypatch.setenv("MRMOTOS_GAMIFICACAO", modo)
    monkeypatch.setenv("MRMOTOS_GAMIFICACAO_AGORA", (sintetico.REF + timedelta(minutes=18)).isoformat())
    r = sintetico.rodar(base, "03_analisar_conversas.py")
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    return r


def _copia(base_pronta, destino, config=None):
    shutil.copytree(base_pronta, destino)
    with open(os.path.join(destino, "dados", "gamificacao_config.json"), "w", encoding="utf-8") as f:
        json.dump(config or {"inicio_piloto": "2026-08-31", "etapas": []}, f)
    return destino


def test_pipeline_com_a_chave_desligada_produz_a_avaliacao(base_pronta):
    dados = _data_js(base_pronta)
    assert "gamificacao" not in dados   # jogo desligado: sem bloco do jogo
    bloco = dados["avaliacao"]
    assert bloco["versao"] == 1 and len(bloco["semanas"]) == 12
    assert set(bloco["regras"]) >= {"itens_roteiro", "faixas", "textos", "contestacao_dias"}
    assert len(bloco["time"]["semanas"]) == 12 and bloco["vendedores"]
    assert set(bloco["vendedores"]) <= set(sintetico.VENDEDORES) | {VENDEDOR_SALAO}
    for v, entrada in bloco["vendedores"].items():
        assert len(entrada["semanas"]) == 12
        linha = entrada["semanas"][0]
        assert {"resposta", "retomada", "atendimento", "vendas", "esquecidos", "abandonados", "corrigida"} <= set(linha)
        assert {e["semana"] for e in entrada["eventos"]} <= set(bloco["semanas"][:2])   # só as 2 últimas semanas
        assert all(e["vendedor"] == v and "contestavel" in e for e in entrada["eventos"])
    estado = _ler(base_pronta, "avaliacao_estado.json")
    assert estado["versao"] == 1 and estado["semanas"] and len(estado["semanas"]) <= 12
    # Conversas: checklist por vendedor (fonte de cada um) e o crédito da venda que conta
    fontes = {c["roteiro_por_vendedor"]["_fonte"] for c in dados["conversas"] if "roteiro_por_vendedor" in c}
    assert fontes and fontes <= {"ia", "unico", "regra"}
    for c in dados["conversas"]:
        for nome, itens in (c.get("roteiro_por_vendedor") or {}).items():
            if nome != "_fonte":
                # só "sim" e "nao" (passo ausente = não se aplica: metade do tamanho no data.js)
                assert set(itens) <= set(bloco["regras"]["itens_roteiro"]) and set(itens.values()) <= {"sim", "nao"}
    creditos = [c["venda_credito"] for c in dados["conversas"] if "venda_credito" in c]
    assert creditos and all(set(x) == {"fechou", "assistencias", "conferir"} for x in creditos)


def test_avaliacao_e_estado_sem_dado_de_cliente(base_pronta):
    dados = _data_js(base_pronta)
    saida = json.dumps(dados["avaliacao"], ensure_ascii=False)
    estado = open(os.path.join(base_pronta, "dados", "avaliacao_estado.json"), encoding="utf-8").read()
    for c in dados["conversas"]:
        for valor in (c["nome"], c["telefone"], c["whatsapp"]):
            if valor and len(valor) >= 4:
                assert valor not in saida and valor not in estado


def test_sombra_e_ligado_com_a_avaliacao_e_o_jogo_lendo_os_mesmos_itens(base_pronta, tmp_path, monkeypatch):
    sombra = _copia(base_pronta, str(tmp_path / "sombra"))
    r = _rodar_03(sombra, monkeypatch, "sombra")
    assert "Avaliação do atendimento:" in r.stdout and "Jogo do atendimento (sombra)" in r.stdout
    dados = _data_js(sombra)
    assert "avaliacao" in dados and "gamificacao" not in dados
    assert os.path.exists(os.path.join(sombra, "dados", "gamificacao_sombra.json"))

    ligado = _copia(base_pronta, str(tmp_path / "ligado"))
    _rodar_03(ligado, monkeypatch, "1")
    dados = _data_js(ligado)
    jogo, av = dados["gamificacao"], dados["avaliacao"]
    assert jogo["modo"] == "ligado" and av["vendedores"]
    # uma régua só: o item de resposta da semana no jogo é o da avaliação
    comparados = 0
    for v, entrada in jogo["vendedores"].items():
        if v in av["vendedores"]:
            assert entrada["semana"]["itens"]["resposta"]["semana"] == [float(x) for x in av["vendedores"][v]["semanas"][0]["resposta"]]
            comparados += 1
    assert comparados


def test_contestacao_aceita_vale_na_rodada_seguinte_e_marca_a_semana(base_pronta, tmp_path, monkeypatch):
    base = _copia(base_pronta, str(tmp_path / "contestacao"))
    _rodar_03(base, monkeypatch)
    bloco = _data_js(base)["avaliacao"]
    fechada = next(s["inicio"] for s in bloco["time"]["semanas"] if s["fechada"])
    alvo = next((v, e) for v, x in sorted(bloco["vendedores"].items()) for e in x["eventos"]
                if e["contestavel"] and e["semana"] == fechada)
    vendedor, evento = alvo
    contestacoes = {"c0001": {"evento": evento["id"], "vendedor": vendedor, "motivo": "estava atendendo na loja",
                              "criado_em": "2026-09-22T17:30", "status": "aceita", "decidido_por": "gerente",
                              "decidido_em": "2026-09-22T17:35", "nota": "confere"}}
    with open(os.path.join(base, "dados", "avaliacao_contestacoes.json"), "w", encoding="utf-8") as f:
        json.dump(contestacoes, f)
    _rodar_03(base, monkeypatch)
    bloco = _data_js(base)["avaliacao"]
    corrigido = next(e for e in bloco["vendedores"][vendedor]["eventos"] if e["id"] == evento["id"])
    assert corrigido["contestacao"] == {"id": "c0001", "status": "aceita"} and not corrigido["contestavel"]
    assert "corrigido por contestação" in corrigido["motivo"]
    linha = next(s for s in bloco["vendedores"][vendedor]["semanas"] if s["inicio"] == fechada)
    assert linha["corrigida"] and linha["fechada"]
    assert bloco["vendedores"][vendedor]["contestacoes"] == [{"id": "c0001", "evento": evento["id"], "status": "aceita"}]
    estado = _ler(base, "avaliacao_estado.json")
    assert estado["semanas"][fechada]["correcoes"][0]["vendedores"] == [vendedor]


def _modulo_03(base, monkeypatch):
    """O 03 da base de teste carregado como módulo (para trocar uma função por uma que falha) e as conversas dela."""
    monkeypatch.setenv("MRMOTOS_GAMIFICACAO_AGORA", (sintetico.REF + timedelta(minutes=18)).isoformat())
    m = sintetico._modulo(base, "03_analisar_conversas.py")
    with open(os.path.join(base, "dados", "conversas_processadas.json"), encoding="utf-8") as f:
        return m, json.load(f)["conversas"]


@pytest.mark.parametrize("quebra", ["jogo", "eventos do jogo"])
def test_falha_do_jogo_nao_congela_semana_sem_os_eventos_do_jogo(base_pronta, tmp_path, monkeypatch, capsys, quebra):
    """Semana fechada não muda mais: congelada numa rodada em que o jogo falhou, ficaria para sempre sem as respostas,
    retomadas e esquecidos. Nessa rodada nada congela e o estado não é regravado; a tela sai com o que der."""
    base = _copia(base_pronta, str(tmp_path / "jogo_falhou"))
    estado = os.path.join(base, "dados", "avaliacao_estado.json")
    os.remove(estado)   # sem semana congelada: uma rodada boa fecharia as semanas passadas
    m, conversas = _modulo_03(base, monkeypatch)

    def falha(*args, **kwargs):
        raise RuntimeError("falha de teste")
    if quebra == "jogo":
        monkeypatch.setattr(m.gamificacao, "calcular", falha)
    else:
        monkeypatch.setattr(m.avaliacao, "eventos_do_jogo", falha)
    dados = _data_js(base)
    calculo = m.gerar_avaliacao(dados, conversas, m.carregar_classificacao_ia())
    assert calculo and calculo["erro_jogo"] and calculo["estado"]["semanas"] == {}
    assert not os.path.exists(estado)
    assert dados["avaliacao"]["vendedores"] and not any(s["fechada"] for s in dados["avaliacao"]["time"]["semanas"])
    assert "nenhuma semana fechada nesta rodada" in capsys.readouterr().out


def test_falha_na_avaliacao_nao_derruba_o_painel(base_pronta, tmp_path, monkeypatch):
    base = _copia(base_pronta, str(tmp_path / "falha"))
    with open(os.path.join(base, "dados", "avaliacao_estado.json"), "w", encoding="utf-8") as f:
        f.write("{ estado cortado")
    r = _rodar_03(base, monkeypatch)
    assert "Avaliação do atendimento não calculada" in r.stdout
    dados = _data_js(base)
    assert "avaliacao" not in dados and dados["conversas"]
    # o estado ilegível não é sobrescrito (a memória congelada não se refaz sozinha)
    assert open(os.path.join(base, "dados", "avaliacao_estado.json"), encoding="utf-8").read() == "{ estado cortado"
