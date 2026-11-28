# -*- coding: utf-8 -*-
"""Economia de contexto sem chamadas reais à IA."""

import copy
import os
import json
import sys
from types import SimpleNamespace

import pytest

from conftest import carregar
from test_classificar import resposta_valida, resposta_api, ClienteFalso, sem_ia_de_verdade


@pytest.fixture
def ia(projeto, monkeypatch):
    sem_ia_de_verdade(monkeypatch)   # clientes falsos, inclusive com MRMOTOS_SEM_IA=1 no ambiente
    return carregar(os.path.join(projeto, "scripts", "02_classificar_ia.py"), "ia_incremental")


def conversa(n=80):
    return {"chat_id": "a", "chat_name": "Ana", "phone": "5562999990000",
            "mensagens": [{"criado_em": f"01-10-2026 10:{i // 60:02d}:{i % 60:02d}",
                           "is_lead": True, "autor": "LEAD", "tipo": "chat", "status": "Recebida",
                           "texto": f"Fala antiga {i}: quero negociar uma moto com financiamento.", "link": None}
                          for i in range(n)]}


def anterior(ia, conv):
    return {"modelo": "m", "hash": ia.hash_conversa(ia.formatar_conversa(conv, "01/10"), "m"),
            "classificacao": resposta_valida(), "memoria": ia.memoria_conversa(conv)}


def acrescentar(conv):
    conv["mensagens"].append({"criado_em": "02-10-2026 10:00:00", "is_lead": True,
                             "autor": "LEAD", "tipo": "chat", "status": "Recebida",
                             "texto": "Tenho 15000 de entrada. CPF 123.456.789-09", "link": None})


def test_so_novas_mais_estado_anterior_e_contexto_recente(ia):
    conv = conversa()
    atual = anterior(ia, conv)
    acrescentar(conv)
    texto, memoria = ia.preparar_requisicao(conv, "02/10", "m", atual)
    assert "Estado anterior" in texto and '"entrada":10000.5' in texto
    assert "Fala antiga 0:" not in texto and "Fala antiga 79:" in texto
    assert texto.count("Tenho 15000 de entrada") == 1 and "123.456.789" not in texto
    assert len(texto) < len(ia.formatar_conversa(conv, "02/10")) * 0.8
    assert memoria["quantidade_mensagens"] == 81 and memoria["atualizacoes"] == 1


@pytest.mark.parametrize("alteracao", ["antiga", "inserida", "nome", "modelo", "prompt", "sem_memoria", "invalida", "periodica"])
def test_historico_completo_quando_a_memoria_nao_e_segura(ia, alteracao):
    conv = conversa()
    atual = anterior(ia, conv)
    acrescentar(conv)
    if alteracao == "antiga":
        conv["mensagens"][0]["texto"] = "Mensagem corrigida"
    elif alteracao == "inserida":
        conv["mensagens"].insert(0, copy.deepcopy(conv["mensagens"][-1]))
    elif alteracao == "nome":
        conv["chat_name"] = "Ana - COMPROU"
    elif alteracao == "modelo":
        atual["modelo"] = "outro"
    elif alteracao == "prompt":
        atual["memoria"]["versao_prompt"] = "v2"
    elif alteracao == "sem_memoria":
        atual.pop("memoria")
    elif alteracao == "invalida":
        atual["classificacao"] = {"resumo": "incompleto"}
    elif alteracao == "periodica":
        atual["memoria"]["atualizacoes"] = ia.MAX_ATUALIZACOES_INCREMENTAIS
    texto, memoria = ia.preparar_requisicao(conv, "02/10", "m", atual)
    assert texto == ia.formatar_conversa(conv, "02/10")
    assert memoria["atualizacoes"] == 0


def test_conversa_curta_usa_a_opcao_mais_economica(ia):
    conv = conversa(2)
    atual = anterior(ia, conv)
    acrescentar(conv)
    texto, memoria = ia.preparar_requisicao(conv, "02/10", "m", atual)
    assert texto == ia.formatar_conversa(conv, "02/10")
    assert memoria["atualizacoes"] == 0


def test_transcricao_antiga_alterada_exige_historico_completo(ia, monkeypatch):
    conv = conversa()
    conv["mensagens"][0].update(tipo="audio", texto="", link="https://example.invalid/a.ogg")
    monkeypatch.setattr(ia, "TRANSCRICOES", {"a.ogg": "Quero uma Yamaha"})
    atual = anterior(ia, conv)
    acrescentar(conv)
    ia.TRANSCRICOES["a.ogg"] = "Quero uma Honda"
    texto, _ = ia.preparar_requisicao(conv, "02/10", "m", atual)
    assert texto == ia.formatar_conversa(conv, "02/10")


def test_registrar_guarda_memoria_apenas_junto_da_resposta(ia):
    cache = {}
    memoria = ia.memoria_conversa(conversa())
    ia.registrar(cache, "a", "hash", "m", resposta_valida(), {}, memoria=memoria)
    assert cache["a"]["memoria"] == memoria


def preparar_main(ia, tmp_path, monkeypatch, conv, atual):
    conv["metricas"] = {"ultima_mensagem_iso": "2026-10-02T10:00"}
    ia.INPUT_PATH = str(tmp_path / "entrada.json")
    ia.OUTPUT_PATH = str(tmp_path / "cache.json")
    ia.BATCH_STATE_PATH = str(tmp_path / "lote.json")
    with open(ia.INPUT_PATH, "w", encoding="utf-8") as f:
        json.dump({"conversas": [conv]}, f)
    with open(ia.OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump({"a": atual}, f)
    monkeypatch.setenv("GEMINI_API_KEY", "teste")


def test_main_envia_delta_e_guarda_hash_do_historico_completo(ia, tmp_path, monkeypatch):
    conv = conversa()
    atual = anterior(ia, conv)
    acrescentar(conv)
    preparar_main(ia, tmp_path, monkeypatch, conv, atual)
    cliente = ClienteFalso()
    from google import genai
    monkeypatch.setattr(genai, "Client", lambda: cliente)
    monkeypatch.setattr(ia, "config_requisicao", lambda: {})
    monkeypatch.setattr(sys, "argv", ["02", "--modelo", "m"])
    assert ia.main() == 0
    assert len(cliente.chamadas) == 1 and "Fala antiga 0:" not in cliente.chamadas[0]
    cache = ia.carregar_json(ia.OUTPUT_PATH, {})
    assert cache["a"]["memoria"]["quantidade_mensagens"] == 81
    assert cache["a"]["hash"] == ia.hash_conversa(ia.formatar_conversa(conv, "02/10"), "m")
    assert ia.main() == 0 and len(cliente.chamadas) == 1  # repetição não cobra de novo


def test_preparar_memoria_antiga_sem_api_e_estimar_sem_escrever(ia, tmp_path, monkeypatch):
    conv = conversa()
    atual = anterior(ia, conv)
    atual.pop("memoria")
    preparar_main(ia, tmp_path, monkeypatch, conv, atual)
    monkeypatch.delenv("GEMINI_API_KEY")
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    from google import genai
    monkeypatch.setattr(genai, "Client", lambda: pytest.fail("Não deve criar cliente da API"))
    antes = open(ia.OUTPUT_PATH, encoding="utf-8").read()
    monkeypatch.setattr(sys, "argv", ["02", "--modelo", "m", "--estimar"])
    assert ia.main() == 0 and open(ia.OUTPUT_PATH, encoding="utf-8").read() == antes
    monkeypatch.setattr(sys, "argv", ["02", "--modelo", "m", "--preparar-incremental"])
    assert ia.main() == 0
    cache = ia.carregar_json(ia.OUTPUT_PATH, {})
    assert cache["a"]["memoria"]["quantidade_mensagens"] == 80
    assert cache["a"]["hash"] == atual["hash"] and cache["a"]["classificacao"] == atual["classificacao"]


def test_resposta_invalida_nao_avanca_memoria(ia, tmp_path, monkeypatch):
    conv = conversa()
    atual = anterior(ia, conv)
    acrescentar(conv)
    preparar_main(ia, tmp_path, monkeypatch, conv, atual)
    from google import genai
    cliente = ClienteFalso()
    cliente.models.generate_content = lambda **kw: resposta_api(resposta_valida(estagio_funil="invalido"))
    monkeypatch.setattr(genai, "Client", lambda: cliente)
    monkeypatch.setattr(ia, "config_requisicao", lambda: {})
    monkeypatch.setattr(sys, "argv", ["02", "--modelo", "m"])
    assert ia.main() == 1
    assert ia.carregar_json(ia.OUTPUT_PATH, {})["a"] == atual


def test_lote_persiste_memoria_do_envio_e_restaura_na_resposta(ia, tmp_path, monkeypatch):
    ia.OUTPUT_PATH = str(tmp_path / "cache.json")
    ia.BATCH_STATE_PATH = str(tmp_path / "lote.json")
    monkeypatch.setattr(ia, "config_requisicao", lambda: {})
    memoria = ia.memoria_conversa(conversa(), 1)
    job = SimpleNamespace(name="lote-1", state=SimpleNamespace(name="JOB_STATE_SUCCEEDED"),
                          dest=SimpleNamespace(inlined_responses=[SimpleNamespace(
                              metadata={"chat_id": "a"}, error=None, response=resposta_api(resposta_valida()))]))
    cliente = SimpleNamespace(batches=SimpleNamespace(create=lambda **kw: job, get=lambda **kw: job))
    ia.enviar_lotes(cliente, [("a", "hash-do-envio", "texto incremental")], "m", memorias={"a": memoria})
    cache = {}
    assert ia.acompanhar_lotes(cliente, cache) == (True, 0)
    assert cache["a"]["memoria"] == memoria and cache["a"]["hash"] == "hash-do-envio"


def test_preparacao_nao_sobrescreve_atualizacao_em_andamento(ia, tmp_path, monkeypatch):
    conv = conversa()
    atual = anterior(ia, conv)
    atual.pop("memoria")
    preparar_main(ia, tmp_path, monkeypatch, conv, atual)
    atualizar = carregar(os.path.join(ia.BASE_DIR, "atualizar.py"), "atualizar_lock_incremental")
    trava = atualizar.travar()
    assert trava is not None
    try:
        monkeypatch.setattr(sys, "argv", ["02", "--modelo", "m", "--preparar-incremental"])
        assert ia.main() == atualizar.OCUPADO
        assert ia.carregar_json(ia.OUTPUT_PATH, {})["a"] == atual
    finally:
        trava.close()
