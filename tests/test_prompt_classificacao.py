# -*- coding: utf-8 -*-
"""Prompt da classificação (02_classificar_ia.py): o texto das regras pode melhorar para as PRÓXIMAS classificações
sem mudar o carimbo (hash) das conversas e, portanto, sem reclassificar (pagar de novo) as que já foram analisadas.

O carimbo é sha256(VERSAO_PROMPT|modelo|conversa formatada). O SYSTEM_PROMPT e o schema ficam fora dele; qual texto
classificou cada conversa fica em REVISAO_PROMPT, gravado pelo registrar() fora do hash."""

import hashlib
import os
import sys
from types import SimpleNamespace

import pytest

import sintetico
from conftest import carregar
from test_classificar import resposta_api, resposta_valida

# Valores tirados do código de antes da revisão do prompt (commit e369e6f, VERSAO_PROMPT "v3"). Se um deles mudar,
# TODAS as conversas já classificadas voltam a ficar pendentes e a próxima atualização paga a reclassificação.
DATA_REF = "22/09/2026 17:22"
TOTAL_SINTETICAS = 174
DIGEST_TEXTOS = "4e72049e4d9384a93e429e445c85029545d725940e36b3ee12d372a1cf801688"
DIGEST_HASHES = "1f7b9b3f580460eba02a61e4ea5f240f711a8d9d3fd4daf6f0e42c1c8e630279"
HASH_PRIMEIRA = "ccbe706f12310e7f"
HASH_TODOS_OS_CASOS = "4645719f681403ce"
TEXTO_TODOS_OS_CASOS = (
    "Data da exportação: 22/09/2026 17:22\n"
    "Nome do chat no ChatGuru: Cliente Teste - QUER MT-07\n"
    "DDD do cliente: 62\n"
    "\n"
    "Conversa:\n"
    "[01/10/26 09:00] LEAD: Oi, meu CPF é [CPF] e o fone [TELEFONE]\n"
    "[01/10/26 09:01] IA SellFlux: [mensagem automática] Olá! Recebemos sua mensagem.\n"
    "[01/10/26 09:02] LEAD: [áudio transcrito] Quero financiar, CPF [CPF]\n"
    "[01/10/26 09:03] LEAD: [áudio]\n"
    "[??] VENDEDOR: [imagem]\n"
    "[01/10/26 09:05] Vendedor Teste: [não entregue] Segue o valor: R$ 40.000\n"
    "[01/10/26 09:07] LEAD: Nasci em [DATA]"
)

# Campos obrigatórios e enums da v3: as classificações antigas continuam válidas e quem lê (03, painel, revisão)
# continua recebendo os mesmos valores.
OBRIGATORIOS_V3 = {
    "tipo_negocio", "estagio_funil", "gargalo", "gargalo_descricao", "interesse", "forma_pagamento",
    "financiamento_status", "urgencia", "sentimento", "cidade_lead", "cordialidade", "proatividade",
    "clareza", "comentario_atendimento", "prioridade_retomada", "resumo", "proximo_passo",
    "evidencia", "criterios", "moto_do_cliente", "roteiro", "financeira", "objecao", "resposta_objecao",
    "objecao_contornada", "mensagem_retomada",
}
ESTAGIOS_V3 = ["sem_atendimento", "primeiro_contato", "sondagem", "simulacao", "proposta", "negociacao", "fechamento"]
GARGALOS_V3 = [
    "VENDA_FECHADA", "SEM_RESPOSTA_VEND", "VEND_NAO_SEGUIU", "SEM_RESPOSTA_LEAD", "SEM_ESTOQUE",
    "PRECO_ALTO", "SEM_ENTRADA", "FIN_REPROVADO", "COND_PAGTO", "AVALIACAO_TROCA", "FRETE_DISTANCIA",
    "CONSORCIO", "COMPROU_OUTRO_LUGAR", "APENAS_CONSULTA", "SEM_INTERESSE", "NAO_IDENTIFICADO",
]
FORMAS_PAGTO_V3 = [
    "Financiamento", "Financiamento + Troca", "À vista", "À vista + Troca", "Troca",
    "Cartão", "Cartão + Troca", "Consórcio", "Não identificada",
]


@pytest.fixture
def ia(projeto, monkeypatch):
    m = carregar(os.path.join(projeto, "scripts", "02_classificar_ia.py"), "ia_prompt")
    monkeypatch.setattr(m, "TRANSCRICOES", {})
    monkeypatch.setattr(sys, "stdout", sys.stdout)
    return m


def conversas_sinteticas():
    """As conversas de tests/sintetico.py no formato do conversas_processadas.json (só os campos que o 02 lê)."""
    convs = []
    for c in sintetico.gerar_conversas():
        linhas = c.linhas()   # uma vez por conversa e na ordem: linhas() sorteia o recuo das datas
        convs.append({
            "chat_id": linhas[0]["Chat_ID"], "chat_name": linhas[0]["Chat"], "phone": linhas[0]["Nº do Chat"],
            "mensagens": [{"criado_em": l["Criado em"], "is_lead": l["Autor"] == "N/D",
                           "autor": None if l["Autor"] == "N/D" else l["Autor"], "tipo": l["Tipo"],
                           "status": l["Status"], "texto": l["Texto"], "link": l["Link"] or None} for l in linhas],
        })
    return convs


def transcricoes_sinteticas(ia, convs):
    """Transcreve o primeiro áudio (com CPF a mascarar); os outros seguem como [áudio] sem transcrição."""
    for conv in convs:
        for m in conv["mensagens"]:
            if m["tipo"] == "audio":
                return {ia.chave_audio(m["link"]): "Quero financiar, meu CPF é 123.456.789-09"}
    return {}


def conversa_de_todos_os_casos():
    """Uma conversa com cada caminho do formatar_conversa: template, áudio com e sem transcrição, mídia, data
    ilegível, autor vazio, mensagem não entregue, mensagem vazia e dados pessoais a mascarar (fictícios)."""
    def msg(quando, lead, tipo="chat", texto="", autor=None, status=None, link=None):
        return {"criado_em": quando, "is_lead": lead, "autor": autor, "tipo": tipo,
                "status": status or ("Recebida" if lead else "Enviada"), "texto": texto, "link": link}
    return {"chat_id": "sf_teste", "chat_name": "Cliente Teste - QUER MT-07", "phone": "5562900000000", "mensagens": [
        msg("01-10-2026 09:00:00", True, texto="Oi, meu CPF é 123.456.789-09 e o fone (62) 99999-1234"),
        msg("01-10-2026 09:01:00", False, "template", "Olá! Recebemos sua mensagem.", autor="IA SellFlux"),
        msg("01-10-2026 09:02:00", True, "audio", link="https://example.invalid/audios/a1.ogg?X-Amz=1"),
        msg("01-10-2026 09:03:00", True, "audio", link="https://example.invalid/audios/a2.ogg"),
        msg("data ruim", False, "image", link="https://example.invalid/i.jpg"),
        msg("01-10-2026 09:05:00", False, texto="Segue o valor: R$ 40.000", autor="Vendedor Teste", status="Erro"),
        msg("01-10-2026 09:06:00", False, autor="Vendedor Teste"),
        msg("01-10-2026 09:07:00", True, texto="Nasci em 01/02/1990"),
    ]}


def _digest(partes):
    return hashlib.sha256("\n\x1e\n".join(partes).encode("utf-8")).hexdigest()


def test_carimbo_das_conversas_sinteticas_nao_muda(ia, monkeypatch):
    """Mudar o texto do prompt não pode mexer no texto formatado nem no hash: senão tudo volta a ficar pendente."""
    convs = conversas_sinteticas()
    monkeypatch.setattr(ia, "TRANSCRICOES", transcricoes_sinteticas(ia, convs))
    textos = [ia.formatar_conversa(c, DATA_REF) for c in convs]
    hashes = [ia.hash_conversa(t, ia.MODELO_PADRAO) for t in textos]
    assert "[áudio transcrito]" in "".join(textos) and "[não entregue]" in "".join(textos)
    assert len(convs) == TOTAL_SINTETICAS
    assert hashes[0] == HASH_PRIMEIRA
    assert _digest(textos) == DIGEST_TEXTOS, "formatar_conversa mudou: reclassifica tudo (pago)"
    assert _digest(hashes) == DIGEST_HASHES, "hash_conversa, VERSAO_PROMPT ou MODELO_PADRAO mudou: reclassifica tudo"


def test_carimbo_de_cada_caminho_do_formatar_conversa(ia, monkeypatch):
    monkeypatch.setattr(ia, "TRANSCRICOES", {"a1.ogg": "Quero financiar, CPF 98765432100"})
    conv = conversa_de_todos_os_casos()
    texto = ia.formatar_conversa(conv, DATA_REF)
    assert texto == TEXTO_TODOS_OS_CASOS
    assert ia.hash_conversa(texto, ia.MODELO_PADRAO) == HASH_TODOS_OS_CASOS
    assert ia.memoria_conversa(conv) == {"quantidade_mensagens": 8, "versao_prompt": "v3", "atualizacoes": 0}


def test_texto_do_prompt_e_revisao_ficam_fora_do_carimbo(ia, monkeypatch):
    texto = ia.formatar_conversa(conversa_de_todos_os_casos(), DATA_REF)
    antes = ia.hash_conversa(texto, ia.MODELO_PADRAO)
    monkeypatch.setattr(ia, "SYSTEM_PROMPT", "outro texto")
    monkeypatch.setattr(ia, "REVISAO_PROMPT", "v9.9")
    assert ia.hash_conversa(texto, ia.MODELO_PADRAO) == antes
    assert ia.VERSAO_PROMPT == "v3" and ia.REVISAO_PROMPT != ia.VERSAO_PROMPT


def test_schema_so_cresce_com_campos_opcionais(ia):
    assert set(ia.OUTPUT_SCHEMA["required"]) == OBRIGATORIOS_V3
    assert ia.OUTPUT_SCHEMA["properties"]["estagio_funil"]["enum"] == ESTAGIOS_V3
    assert ia.GARGALOS == GARGALOS_V3 and ia.FORMAS_PAGTO == FORMAS_PAGTO_V3


def test_classificacao_v3_antiga_continua_valida_e_fora_da_fila(ia, tmp_path, monkeypatch):
    """Uma análise gravada antes da revisão (sem revisao_prompt) segue válida e não volta a ser paga."""
    assert ia.validar(resposta_valida()) == []
    conv = dict(conversa_de_todos_os_casos(), metricas={"ultima_mensagem_iso": "2026-10-01T09:07"})
    antiga = {"hash": ia.hash_conversa(ia.formatar_conversa(conv, "01/10/2026 09:07"), ia.MODELO_PADRAO),
              "modelo": ia.MODELO_PADRAO, "classificado_em": "2026-10-01T10:00", "tokens": {},
              "classificacao": resposta_valida(), "tipo_api": "classificacao", "memoria": ia.memoria_conversa(conv)}
    monkeypatch.setattr(ia, "INPUT_PATH", str(tmp_path / "entrada.json"))
    monkeypatch.setattr(ia, "OUTPUT_PATH", str(tmp_path / "cache.json"))
    monkeypatch.setattr(ia, "BATCH_STATE_PATH", str(tmp_path / "lote.json"))
    ia.salvar_json(ia.INPUT_PATH, {"conversas": [conv]})
    ia.salvar_json(ia.OUTPUT_PATH, {conv["chat_id"]: antiga})
    antes = open(ia.OUTPUT_PATH, encoding="utf-8").read()
    monkeypatch.setenv("GEMINI_API_KEY", "teste")
    nao_chamar = lambda **kw: pytest.fail("não deve chamar a API")   # noqa: E731
    from google import genai
    monkeypatch.setattr(genai, "Client", lambda: SimpleNamespace(models=SimpleNamespace(generate_content=nao_chamar),
                                                                 batches=SimpleNamespace(create=nao_chamar)))
    monkeypatch.setattr(sys, "argv", ["02"])
    assert ia.main() == 0
    assert open(ia.OUTPUT_PATH, encoding="utf-8").read() == antes   # nem a revisão é carimbada nas antigas


def test_registrar_grava_a_revisao_do_prompt(ia):
    cache = {}
    ia.registrar(cache, "a", "h", "m", resposta_valida(), {})
    assert cache["a"]["revisao_prompt"] == ia.REVISAO_PROMPT == "v3.2"
    assert cache["a"]["hash"] == "h"   # a revisão não entra no hash


def test_lote_grava_a_revisao_do_envio(ia, tmp_path, monkeypatch):
    """O lote pode voltar depois de uma troca de texto: vale a revisão de quando foi enviado; lote antigo = v3."""
    monkeypatch.delenv("MRMOTOS_SEM_IA", raising=False)   # cliente falso abaixo: nada sai para a API
    monkeypatch.setattr(ia, "OUTPUT_PATH", str(tmp_path / "cache.json"))
    monkeypatch.setattr(ia, "BATCH_STATE_PATH", str(tmp_path / "lote.json"))
    monkeypatch.setattr(ia, "config_requisicao", lambda: {})
    monkeypatch.setattr(ia.operacao_local, "registrar_uso", lambda *a, **k: None)
    job = SimpleNamespace(name="lote-1", state=SimpleNamespace(name="JOB_STATE_SUCCEEDED"),
                          dest=SimpleNamespace(inlined_responses=[SimpleNamespace(
                              metadata={"chat_id": "a"}, error=None, response=resposta_api(resposta_valida()))]))
    cliente = SimpleNamespace(batches=SimpleNamespace(create=lambda **kw: job, get=lambda **kw: job))
    ia.enviar_lotes(cliente, [("a", "h", "texto")], "m")
    assert ia.carregar_json(ia.BATCH_STATE_PATH, {})["revisao_prompt"] == "v3.2"
    monkeypatch.setattr(ia, "REVISAO_PROMPT", "v3.3")   # o texto mudou enquanto o lote estava na fila
    cache = {}
    assert ia.acompanhar_lotes(cliente, cache) == (True, 0)
    assert cache["a"]["revisao_prompt"] == "v3.2"

    estado = {"modelo": "m", "hashes": {"a": "h"}, "jobs": [{"nome": "lote-1", "chat_ids": ["a"]}]}
    ia.salvar_json(ia.BATCH_STATE_PATH, estado)   # lote enviado antes da revisão: sem a chave
    cache = {}
    assert ia.acompanhar_lotes(cliente, cache) == (True, 0)
    assert cache["a"]["revisao_prompt"] == "v3"


@pytest.mark.parametrize("trecho", [
    # mensagem automática, mídia sem texto e mensagem não entregue não são resposta humana
    "[mensagem automática]", "[não entregue]", "mídia sem texto",
    # estágio: o mais avançado; dúvida entre negociação e fechamento fica em negociação
    "MAIS AVANÇADO", "Na dúvida entre negociacao e fechamento, use negociacao",
    # gargalo: o motivo dito pelo cliente vence; sem motivo, desempate pelo último autor humano
    "o motivo dele vence", "ÚLTIMA fala humana", "Falta de follow-up do vendedor NÃO muda o gargalo",
    # forma de pagamento: a que o cliente quer usar
    "a forma que o CLIENTE quer usar",
    # canais
    "Instagram", "SellFlux",
])
def test_prompt_descreve_as_regras_da_revisao(ia, trecho):
    assert trecho in ia.SYSTEM_PROMPT


def test_prompt_explica_todos_os_valores_do_schema(ia):
    for valor in ESTAGIOS_V3 + GARGALOS_V3 + FORMAS_PAGTO_V3:
        assert valor in ia.SYSTEM_PROMPT, valor


def test_pedido_incremental_reaplica_as_regras_atuais(ia):
    conv = {"chat_id": "a", "chat_name": "Cliente Teste", "phone": "5562900000000",
            "mensagens": [{"criado_em": f"01-10-2026 10:{i // 60:02d}:{i % 60:02d}", "is_lead": True, "autor": None,
                           "tipo": "chat", "status": "Recebida", "link": None,
                           "texto": f"Fala antiga {i}: quero negociar uma moto com financiamento."} for i in range(80)]}
    atual = {"modelo": "m", "hash": ia.hash_conversa(ia.formatar_conversa(conv, "01/10"), "m"),
             "classificacao": resposta_valida(), "memoria": ia.memoria_conversa(conv)}
    conv["mensagens"].append(dict(conv["mensagens"][-1], criado_em="02-10-2026 10:00:00", texto="Ainda tem?"))
    texto, memoria = ia.preparar_requisicao(conv, "02/10", "m", atual)
    assert memoria["atualizacoes"] == 1
    assert "regras atuais" in texto and "Estado anterior" in texto
    assert "roteiro_por_vendedor" in texto   # v3.2: o checklist por vendedor segue o estado anterior


# ── v3.2 (spec 018): checklist por vendedor e régua de cordialidade e clareza ─────────────────────────────────

def _linha(ia, comeco):
    return next(l for l in ia.SYSTEM_PROMPT.splitlines() if l.startswith(comeco))


@pytest.mark.parametrize("nota", ["- cordialidade:", "- clareza:"])
def test_prompt_tem_regua_com_exemplos(ia, nota):
    """Cordialidade e clareza ficam (só informação do gerente), com régua: o que é 3, 6, 8 e 10."""
    linha = _linha(ia, nota)
    for ponto in ("3 =", "6 =", "8 =", "10 ="):
        assert ponto in linha, (nota, ponto)
    assert linha.index("3 =") < linha.index("6 =") < linha.index("8 =") < linha.index("10 =")


def test_proatividade_continua_no_schema_e_no_prompt(ia):
    assert "proatividade" in ia.OUTPUT_SCHEMA["required"] and _linha(ia, "- proatividade:")


@pytest.mark.parametrize("trecho", [
    "roteiro_por_vendedor", "exatamente como aparece", "AQUELE vendedor", "Mensagem automática não conta para ninguém",
])
def test_prompt_pede_o_checklist_por_vendedor(ia, trecho):
    assert trecho in ia.SYSTEM_PROMPT


def test_prompt_lista_os_mesmos_itens_do_roteiro(ia):
    bloco = ia.SYSTEM_PROMPT.split("roteiro_por_vendedor", 1)[0].rsplit("roteiro —", 1)[1]
    assert all(f"- {k}:" in bloco for k in ia.ITENS_ROTEIRO)
    assert "os mesmos 8 itens" in ia.SYSTEM_PROMPT and len(ia.ITENS_ROTEIRO) == 8


def test_tokens_fixos_acompanham_o_tamanho_do_prompt(ia):
    """O lote é dividido por TOKENS_FIXOS_POR_REQUISICAO (prompt + schema repetidos em cada conversa). Medida da v3.1:
    14.083 caracteres ≈ 3.100 tokens. Prompt maior sem ajustar a constante estoura a cota do lote (429)."""
    import json
    tamanho = len(ia.SYSTEM_PROMPT) + len(json.dumps(ia.OUTPUT_SCHEMA, ensure_ascii=False))
    assert abs(ia.TOKENS_FIXOS_POR_REQUISICAO - tamanho * 3_100 / 14_083) <= 100
