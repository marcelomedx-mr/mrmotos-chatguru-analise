# -*- coding: utf-8 -*-
"""Checklist do atendimento por vendedor (spec 018, seção 5): campo OPCIONAL roteiro_por_vendedor na classificação.

- Classificação antiga, sem o campo, continua válida: senão ela não entra no modo incremental nem ganha memória e, no
  pior caso, seria paga de novo.
- Campo presente nunca invalida a classificação: o que não serve (vendedor que não é autor humano da conversa, valor
  fora de sim/nao/nao_se_aplica, item repetido) é descartado e o resto fica.
- Nomes de vendedor inventados; nada aqui chama a IA (clientes falsos)."""

import copy
import json
import os
import sys
from types import SimpleNamespace

import pytest

from conftest import carregar
from test_classificar import resposta_api, resposta_valida, sem_ia_de_verdade

ITENS = ["se_apresentou", "qualificou_pagamento", "apresentou_a_moto", "ofereceu_simulacao",
         "ofereceu_alternativa", "convidou_visita", "pediu_fechamento", "fez_follow_up"]
ALFA, BETA = "Vendedor Alfa", "Vendedora Beta"


@pytest.fixture
def ia(projeto, tmp_path, monkeypatch):
    sem_ia_de_verdade(monkeypatch)   # clientes falsos, inclusive com MRMOTOS_SEM_IA=1 no ambiente
    m = carregar(os.path.join(projeto, "scripts", "02_classificar_ia.py"), "ia_roteiro_vendedor")
    monkeypatch.setattr(m, "TRANSCRICOES", {})
    monkeypatch.setattr(m, "OUTPUT_PATH", str(tmp_path / "cache.json"))
    monkeypatch.setattr(m, "BATCH_STATE_PATH", str(tmp_path / "lote.json"))
    monkeypatch.setattr(m.operacao_local, "registrar_uso", lambda *a, **k: None)
    monkeypatch.setattr(sys, "stdout", sys.stdout)
    m.AUTORES_POR_CHAT.clear()
    return m


def entrada(vendedor, valor="sim", **mudar):
    item = {"vendedor": vendedor, **{k: valor for k in ITENS}}
    item.update(mudar)
    return item


def msg(quando, lead, texto="", autor=None, tipo="chat", status=None):
    return {"criado_em": quando, "is_lead": lead, "autor": autor, "tipo": tipo, "link": None,
            "status": status or ("Recebida" if lead else "Enviada"), "texto": texto}


def conversa_com_troca(n=80):
    """Alfa atende no começo, Beta assume no fim; robô, envio com erro e autor vazio no meio."""
    mensagens = [msg("01-10-2026 09:00:00", False, "Olá! Recebemos sua mensagem.", "IA SellFlux", tipo="template"),
                 msg("01-10-2026 09:01:00", False, "Oi, sou do time da loja", ALFA)]
    mensagens += [msg(f"01-10-2026 10:{i // 60:02d}:{i % 60:02d}", True, f"Fala antiga {i}: quero financiar uma moto.")
                  for i in range(n)]
    mensagens += [msg("01-10-2026 12:00:00", False, "não chegou", "Vendedor Gama", status="Erro"),
                  msg("01-10-2026 12:01:00", False, "", None, tipo="image"),
                  msg("01-10-2026 12:02:00", False, "Assumo daqui: a entrada é de quanto?", BETA)]
    return {"chat_id": "a", "chat_name": "Cliente Teste", "phone": "5562900000000", "mensagens": mensagens}


# ── schema e validar ─────────────────────────────────────────────────────────

def test_campo_novo_e_opcional_no_schema(ia):
    regra = ia.OUTPUT_SCHEMA["properties"]["roteiro_por_vendedor"]
    assert "roteiro_por_vendedor" not in ia.OUTPUT_SCHEMA["required"]
    assert regra["type"] == "array"
    item = regra["items"]
    assert set(item["required"]) == {"vendedor", *ITENS} and item["additionalProperties"] is False
    assert all(item["properties"][k]["enum"] == ["sim", "nao", "nao_se_aplica"] for k in ITENS)
    assert ia.ITENS_ROTEIRO == ITENS


def test_schema_com_o_campo_aceito_pelo_sdk(ia):
    schema = ia.config_requisicao()["response_schema"]
    assert "roteiro_por_vendedor" in schema.properties
    assert "roteiro_por_vendedor" not in (schema.required or [])
    assert set(schema.properties["roteiro_por_vendedor"].items.properties) == {"vendedor", *ITENS}


def test_classificacao_antiga_sem_o_campo_continua_valida(ia):
    antiga = resposta_valida()
    assert "roteiro_por_vendedor" not in antiga
    assert ia.validar(antiga) == []


@pytest.mark.parametrize("valor", [
    "texto", None, 3, {"vendedor": ALFA}, [entrada(ALFA, "talvez")], [{"vendedor": 7}], ["x"],
    [entrada(ALFA), entrada(ALFA)],
])
def test_campo_malformado_nao_invalida_a_classificacao(ia, valor):
    assert ia.validar(resposta_valida(roteiro_por_vendedor=valor)) == []


# ── saneamento ───────────────────────────────────────────────────────────────

def test_autores_humanos_sao_os_da_loja_que_escreveram_de_verdade(ia):
    conv = conversa_com_troca(2)
    conv["mensagens"].append(msg("01-10-2026 12:03:00", False, "pelo app", "Equipe (app do Instagram)"))
    conv["mensagens"].append(msg("01-10-2026 12:04:00", False, "", "N/D"))
    # na ordem em que aparecem; robô (template), envio com erro, autor vazio, N/D e o cliente ficam de fora
    assert ia.autores_humanos(conv["mensagens"]) == [ALFA, BETA, "Equipe (app do Instagram)"]


def test_saneia_vendedor_que_nao_e_autor_valor_invalido_e_repetido(ia):
    bruto = [
        entrada(ALFA, outro_campo="x"),                                   # campo a mais sai
        entrada("  vendedora   BETA ", "nao", se_apresentou="talvez"),    # nome volta ao do autor; valor inválido sai
        entrada("LEAD"), entrada("IA SellFlux"), entrada("VENDEDOR"),     # não são autores humanos da conversa
        entrada("Vendedor Inventado"),
        entrada(ALFA, "nao"),                                             # repetido: vale o primeiro
        "texto", {"vendedor": 5}, entrada(BETA, "talvez"),                # sem nada aproveitável
    ]
    dados = ia.sanear_roteiro_por_vendedor(resposta_valida(roteiro_por_vendedor=copy.deepcopy(bruto)), [ALFA, BETA])
    assert dados["roteiro_por_vendedor"] == [
        entrada(ALFA),
        {"vendedor": BETA, **{k: "nao" for k in ITENS if k != "se_apresentou"}},
    ]
    assert ia.validar(dados) == []
    sem_campo = resposta_valida()
    assert {k: v for k, v in dados.items() if k != "roteiro_por_vendedor"} == sem_campo   # o resto não muda


@pytest.mark.parametrize("autores", [None, []])
def test_sem_autores_conhecidos_o_campo_sai(ia, autores):
    """Sem a lista de autores (ex.: lote enviado antes da v3.2) não dá para conferir o nome: o campo sai."""
    dados = ia.sanear_roteiro_por_vendedor(resposta_valida(roteiro_por_vendedor=[entrada(ALFA)]), autores)
    assert "roteiro_por_vendedor" not in dados and ia.validar(dados) == []


def test_nada_aproveitavel_tira_o_campo_e_classificacao_antiga_fica_igual(ia):
    dados = ia.sanear_roteiro_por_vendedor(resposta_valida(roteiro_por_vendedor=[entrada("Ninguém")]), [ALFA])
    assert "roteiro_por_vendedor" not in dados
    assert ia.sanear_roteiro_por_vendedor(resposta_valida(), [ALFA]) == resposta_valida()


def test_ler_resposta_saneia_e_nao_recusa(ia):
    resp = resposta_api(resposta_valida(roteiro_por_vendedor=[entrada(ALFA), entrada("Vendedor Inventado")]))
    dados, erro = ia.ler_resposta(resp, [ALFA, BETA])
    assert erro is None and dados["roteiro_por_vendedor"] == [entrada(ALFA)]
    dados, erro = ia.ler_resposta(resp)   # sem autores: classificação aceita, campo fora
    assert erro is None and "roteiro_por_vendedor" not in dados


# ── no fluxo do 02 ───────────────────────────────────────────────────────────

class ClienteComRoteiro:
    """Devolve uma classificação com o checklist de Alfa, Beta e de um vendedor que não está na conversa."""

    def __init__(self):
        self.chamadas = []
        self.models = SimpleNamespace(generate_content=self._gerar)

    def _gerar(self, model, contents, config):
        self.chamadas.append(contents)
        return resposta_api(resposta_valida(roteiro_por_vendedor=[
            entrada(ALFA), entrada(BETA, "nao"), entrada("Vendedor Inventado")]))


def test_rodar_direto_confere_os_autores_da_conversa(ia, monkeypatch):
    monkeypatch.setattr(ia, "config_requisicao", lambda: {})
    ia.AUTORES_POR_CHAT["a"] = [ALFA]
    cache = {}
    assert ia.rodar_direto(ClienteComRoteiro(), [("a", "h", "conversa")], "m", cache) == 0
    assert cache["a"]["classificacao"]["roteiro_por_vendedor"] == [entrada(ALFA)]
    assert cache["a"]["revisao_prompt"] == ia.REVISAO_PROMPT and cache["a"]["hash"] == "h"
    assert ia.validar(cache["a"]["classificacao"]) == []


def test_main_grava_o_checklist_dos_autores_da_conversa(ia, tmp_path, monkeypatch):
    conv = dict(conversa_com_troca(2), metricas={"ultima_mensagem_iso": "2026-10-01T12:02"})
    monkeypatch.setattr(ia, "INPUT_PATH", str(tmp_path / "entrada.json"))
    ia.salvar_json(ia.INPUT_PATH, {"conversas": [conv]})
    monkeypatch.setattr(ia, "config_requisicao", lambda: {})
    cliente = ClienteComRoteiro()
    from google import genai
    monkeypatch.setattr(genai, "Client", lambda *a, **kw: cliente)
    monkeypatch.setenv("GEMINI_API_KEY", "teste")
    monkeypatch.setattr(sys, "argv", ["02"])
    assert ia.main() == 0
    cache = ia.carregar_json(ia.OUTPUT_PATH, {})
    assert cache["a"]["classificacao"]["roteiro_por_vendedor"] == [entrada(ALFA), entrada(BETA, "nao")]
    assert cache["a"]["hash"] == ia.hash_conversa(ia.formatar_conversa(conv, "01/10/2026 12:02"), ia.MODELO_PADRAO)
    assert ia.main() == 0 and len(cliente.chamadas) == 1   # classificação nova com o campo: não volta para a fila


def test_lote_guarda_os_autores_do_envio_e_saneia_na_volta(ia, monkeypatch):
    monkeypatch.delenv("MRMOTOS_SEM_IA", raising=False)   # cliente falso abaixo: nada sai para a API
    monkeypatch.setattr(ia, "config_requisicao", lambda: {})
    resposta = resposta_api(resposta_valida(roteiro_por_vendedor=[entrada(ALFA), entrada(BETA), entrada("Fulano")]))
    job = SimpleNamespace(name="lote-1", state=SimpleNamespace(name="JOB_STATE_SUCCEEDED"),
                          dest=SimpleNamespace(inlined_responses=[SimpleNamespace(
                              metadata={"chat_id": "a"}, error=None, response=resposta)]))
    cliente = SimpleNamespace(batches=SimpleNamespace(create=lambda **kw: job, get=lambda **kw: job))
    ia.AUTORES_POR_CHAT["a"] = [ALFA, BETA]
    ia.enviar_lotes(cliente, [("a", "h", "texto")], "m")
    assert ia.carregar_json(ia.BATCH_STATE_PATH, {})["autores"] == {"a": [ALFA, BETA]}
    ia.AUTORES_POR_CHAT.clear()   # a volta do lote pode ser em outra execução: vale o que foi gravado no envio
    cache = {}
    assert ia.acompanhar_lotes(cliente, cache) == (True, 0)
    assert cache["a"]["classificacao"]["roteiro_por_vendedor"] == [entrada(ALFA), entrada(BETA)]

    # lote enviado antes da v3.2 (sem "autores"): a classificação entra, o campo não
    ia.salvar_json(ia.BATCH_STATE_PATH, {"modelo": "m", "hashes": {"a": "h"},
                                         "jobs": [{"nome": "lote-1", "chat_ids": ["a"]}]})
    cache = {}
    assert ia.acompanhar_lotes(cliente, cache) == (True, 0)
    assert "roteiro_por_vendedor" not in cache["a"]["classificacao"] and cache["a"]["revisao_prompt"] == "v3"


# ── pedido incremental ───────────────────────────────────────────────────────

def _anterior(ia, conv, classificacao):
    return {"modelo": "m", "hash": ia.hash_conversa(ia.formatar_conversa(conv, "01/10"), "m"),
            "classificacao": classificacao, "memoria": ia.memoria_conversa(conv)}


def _acrescentar(conv):
    conv["mensagens"].append(msg("02-10-2026 10:00:00", True, "Tenho 15000 de entrada."))


def test_incremental_mantem_o_checklist_por_vendedor_do_estado(ia):
    conv = conversa_com_troca()
    atual = _anterior(ia, conv, resposta_valida(roteiro_por_vendedor=[entrada(ALFA), entrada(BETA, "nao")]))
    _acrescentar(conv)
    texto, memoria = ia.preparar_requisicao(conv, "02/10", "m", atual)
    assert memoria["atualizacoes"] == 1 and "Fala antiga 0:" not in texto
    assert "roteiro_por_vendedor" in texto.split("Estado anterior", 1)[0]   # a instrução vem antes do estado
    assert f'"vendedor":"{ALFA}"' in texto


def test_incremental_rele_tudo_quando_um_vendedor_antigo_ficaria_de_fora(ia):
    """Classificação antiga (sem o campo) e Alfa só escreveu antes do contexto recente: no pedido incremental ninguém
    veria o que Alfa fez. Relê o histórico (a conversa já ia para a IA; não entra nenhuma nova na fila)."""
    conv = conversa_com_troca()
    atual = _anterior(ia, conv, resposta_valida())
    _acrescentar(conv)
    texto, memoria = ia.preparar_requisicao(conv, "02/10", "m", atual)
    assert texto == ia.formatar_conversa(conv, "02/10") and memoria["atualizacoes"] == 0

    # o estado já tem Alfa e Beta: segue incremental
    atual = _anterior(ia, conversa_com_troca(), resposta_valida(roteiro_por_vendedor=[entrada(ALFA), entrada(BETA)]))
    assert ia.preparar_requisicao(conv, "02/10", "m", atual)[1]["atualizacoes"] == 1
    # o estado tem só Beta: Alfa ficaria de fora, relê
    atual = _anterior(ia, conversa_com_troca(), resposta_valida(roteiro_por_vendedor=[entrada(BETA)]))
    assert ia.preparar_requisicao(conv, "02/10", "m", atual)[1]["atualizacoes"] == 0


def test_releitura_completa_so_uma_vez_depois_da_v32_vale_a_lista_parcial(ia):
    """Classificação já feita com a v3.2: a IA pode ter pulado quem mandou uma mensagem só, ou o saneamento tirou o
    nome. Vale a lista parcial; reler o histórico inteiro a cada mensagem nova pagaria a conversa toda para sempre.
    A releitura completa é uma vez só: para a classificação de antes da v3.2 (sem revisao_prompt, v3 ou v3.1)."""
    conv = conversa_com_troca()
    so_beta = dict(_anterior(ia, conv, resposta_valida(roteiro_por_vendedor=[entrada(BETA)])), revisao_prompt="v3.2")
    sem_campo = dict(_anterior(ia, conv, resposta_valida()), revisao_prompt="v3.2")
    antigas = [dict(_anterior(ia, conv, resposta_valida()), revisao_prompt=r) for r in ("v3.1", "v3")]
    antigas.append(_anterior(ia, conv, resposta_valida()))   # sem revisao_prompt: v3
    _acrescentar(conv)
    for atual in (so_beta, sem_campo, dict(so_beta, revisao_prompt="v3.10")):
        texto, memoria = ia.preparar_requisicao(conv, "02/10", "m", atual)
        assert memoria["atualizacoes"] == 1 and "Fala antiga 0:" not in texto
    for atual in antigas:
        texto, memoria = ia.preparar_requisicao(conv, "02/10", "m", atual)
        assert texto == ia.formatar_conversa(conv, "02/10") and memoria["atualizacoes"] == 0


def test_incremental_sem_vendedor_no_historico_continua_incremental(ia):
    conv = conversa_com_troca()
    conv["mensagens"] = [m for m in conv["mensagens"] if m["is_lead"]]
    atual = _anterior(ia, conv, resposta_valida())
    _acrescentar(conv)
    assert ia.preparar_requisicao(conv, "02/10", "m", atual)[1]["atualizacoes"] == 1
