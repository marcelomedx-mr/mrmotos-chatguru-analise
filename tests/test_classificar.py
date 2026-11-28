# -*- coding: utf-8 -*-
"""Classificação por IA sem chamar o Gemini: respostas simuladas, erros da API e escolha do modo."""

import json
import os
import sys
from types import SimpleNamespace

import pytest

from conftest import carregar

pytest.importorskip("google.genai")
from google.genai import errors  # noqa: E402


@pytest.fixture
def ia(projeto, tmp_path, monkeypatch):
    m = carregar(os.path.join(projeto, "scripts", "02_classificar_ia.py"), "classificar_ia")
    monkeypatch.setattr(m, "OUTPUT_PATH", str(tmp_path / "classificacao_ia.json"))
    monkeypatch.setattr(m, "BATCH_STATE_PATH", str(tmp_path / "lote.json"))
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    monkeypatch.setattr(sys, "stdout", sys.stdout)   # o script troca o stdout; o teste devolve
    sem_ia_de_verdade(monkeypatch)
    return m


def sem_ia_de_verdade(monkeypatch):
    """Os testes daqui usam clientes falsos. Com MRMOTOS_SEM_IA=1 no ambiente (como se roda a bateria nesta máquina) o
    02 os recusava e 5 testes falhavam; sai a chave, e um cliente criado pelo main() também é falso: nada chega ao
    Gemini."""
    from google import genai
    monkeypatch.delenv("MRMOTOS_SEM_IA", raising=False)
    monkeypatch.setattr(genai, "Client", lambda *a, **kw: ClienteFalso())


def resposta_valida(**mudar):
    dados = {
        "tipo_negocio": "compra", "estagio_funil": "proposta", "gargalo": "SEM_RESPOSTA_LEAD",
        "gargalo_descricao": "Parou de responder", "interesse": {"marca": "Yamaha", "modelo": "MT-07", "ano": "2022", "categoria": "Naked"},
        "forma_pagamento": "Financiamento", "financiamento_status": "em_analise", "urgencia": "Média", "sentimento": "Neutro",
        "cidade_lead": None, "cordialidade": 8, "proatividade": 6, "clareza": 7, "comentario_atendimento": "ok",
        "prioridade_retomada": "alta", "resumo": "Quer MT-07.", "proximo_passo": "Mandar simulação",
        "evidencia": "LEAD: consegue 45 mil?", "financeira": "Santander", "objecao": "PRECO",
        "criterios": {"orcamento_max": 45000, "entrada": 10000.5, "parcela_max": None, "ano_minimo": 2020},
        "moto_do_cliente": {"marca": None, "modelo": None, "ano": None, "km": None, "valor_pedido": None, "valor_oferecido_loja": None},
        "roteiro": {k: "sim" for k in ("se_apresentou", "qualificou_pagamento", "apresentou_a_moto", "ofereceu_simulacao",
                                       "ofereceu_alternativa", "convidou_visita", "pediu_fechamento", "fez_follow_up")},
        "resposta_objecao": "Faço 46 com a documentação inclusa.", "objecao_contornada": True,
        "mensagem_retomada": "Oi Ana! Consigo 46 mil com a documentação inclusa. Fechamos?",
    }
    dados.update(mudar)
    return dados


def resposta_api(dados):
    return SimpleNamespace(candidates=[SimpleNamespace(finish_reason=SimpleNamespace(name="STOP"))],
                           text=json.dumps(dados), usage_metadata=None)


def test_validar_aceita_resposta_completa_e_recusa_fora_do_formato(ia):
    assert ia.validar(resposta_valida()) == []
    assert ia.validar(resposta_valida(estagio_funil="comprou"))
    ruim = resposta_valida()
    del ruim["resumo"]
    assert any("resumo" in p for p in ia.validar(ruim))


def test_validar_tipos_da_v3(ia):
    assert ia.validar(resposta_valida(objecao_contornada="sim")), "texto no lugar de verdadeiro/falso"
    ruim = resposta_valida()
    ruim["criterios"] = dict(ruim["criterios"], orcamento_max="45 mil")
    assert any("orcamento_max" in p for p in ia.validar(ruim))
    ruim = resposta_valida()
    ruim["roteiro"] = dict(ruim["roteiro"], se_apresentou="talvez")
    assert any("se_apresentou" in p for p in ia.validar(ruim))
    ruim = resposta_valida()
    ruim["criterios"] = dict(ruim["criterios"], ano_minimo=True)
    assert any("ano_minimo" in p for p in ia.validar(ruim)), "booleano não vale como inteiro"


def test_schema_aceito_pelo_sdk(ia):
    cfg = ia.config_requisicao()
    assert set(cfg["response_schema"].required) == set(ia.OUTPUT_SCHEMA["required"])


def test_painel_recebe_so_campos_com_valor(projeto):
    analise = carregar(os.path.join(projeto, "scripts", "03_analisar_conversas.py"), "analise_v3")
    out = analise.campos_v3(resposta_valida(resposta_objecao="Me passa o CPF 123.456.789-09 que eu simulo"))
    assert out["criterios"] == {"orcamento_max": 45000, "entrada": 10000.5, "ano_minimo": 2020}
    assert "moto_cliente" not in out                    # cliente não ofereceu moto
    assert out["roteiro"]["se_apresentou"] == 1 and out["objecao"] == "PRECO" and out["objecao_ok"] is True
    assert "123.456" not in out["resposta_objecao"]     # texto da IA passa pelo mascaramento de novo
    assert analise.campos_v3(None) == {}
    v2 = resposta_valida()
    for k in ("criterios", "roteiro", "objecao", "mensagem_retomada", "evidencia", "financeira"):
        v2.pop(k)
    assert analise.campos_v3(v2) == {}                  # classificação antiga: nada de v3, sem erro


def test_mascara_cpf_telefone_e_data(ia):
    t = ia.mascarar_dados_pessoais("CPF 123.456.789-09, nasc 01/02/1990, fone (62) 99999-1234")
    assert "123.456" not in t and "1990" not in t and "99999" not in t


def test_hash_ignora_a_data_da_exportacao(ia):
    a = ia.hash_conversa("Data da exportação: 01/09/2026 10:00\nConversa: oi", "m")
    b = ia.hash_conversa("Data da exportação: 22/09/2026 18:00\nConversa: oi", "m")
    assert a == b


def test_codigo_de_saida(ia):
    assert ia.codigo_saida(0, 10) == 0
    assert ia.codigo_saida(3, 10) == 2
    assert ia.codigo_saida(10, 10) == 1
    assert ia.codigo_saida(0, 5, em_lote=True) == 2


class ClienteFalso:
    """generate_content responde pela conversa: 'erro400' recusa, 'ruim' devolve fora do formato."""

    def __init__(self, erro_geral=None):
        self.chamadas = []
        self.erro_geral = erro_geral
        self.models = SimpleNamespace(generate_content=self._gerar)

    def _gerar(self, model, contents, config):
        self.chamadas.append(contents)
        if self.erro_geral:
            raise errors.APIError(self.erro_geral, {"error": {"code": self.erro_geral, "message": "chave inválida"}})
        if "erro400" in contents:
            raise errors.APIError(400, {"error": {"code": 400, "message": "Request contains an invalid argument."}})
        if "ruim" in contents:
            return resposta_api(resposta_valida(estagio_funil="xx"))
        return resposta_api(resposta_valida())


def test_erro_400_numa_conversa_nao_derruba_as_outras(ia, monkeypatch):
    monkeypatch.setattr(ia, "config_requisicao", lambda: {})
    cache = {}
    pendentes = [("a", "h1", "conversa boa"), ("b", "h2", "conversa erro400"), ("c", "h3", "conversa ruim"), ("d", "h4", "boa")]
    falhas = ia.rodar_direto(ClienteFalso(), pendentes, "m", cache)
    assert falhas == 2
    assert set(cache) == {"a", "d"}
    assert json.load(open(ia.OUTPUT_PATH, encoding="utf-8")).keys() == {"a", "d"}


def test_chave_invalida_para_tudo_e_guarda_o_que_ja_chegou(ia, monkeypatch):
    monkeypatch.setattr(ia, "config_requisicao", lambda: {})
    with pytest.raises(errors.APIError):
        ia.rodar_direto(ClienteFalso(erro_geral=401), [("a", "h", "x"), ("b", "h", "y")], "m", {})
    assert os.path.exists(ia.OUTPUT_PATH)


def _preparar_main(ia, projeto, tmp_path, monkeypatch, n):
    conversas = [{"chat_id": f"c{i}", "chat_name": f"Cliente {i}", "phone": "5562999990000",
                  "metricas": {"ultima_mensagem_iso": "2026-09-22T10:00"},
                  "mensagens": [{"criado_em": "22-09-2026 10:00:00", "is_lead": True, "autor": "LEAD", "tipo": "chat",
                                 "texto": f"quero a moto {i}", "status": "Recebida", "link": None}]} for i in range(n)]
    entrada = tmp_path / "conversas.json"
    entrada.write_text(json.dumps({"conversas": conversas}), encoding="utf-8")
    monkeypatch.setattr(ia, "INPUT_PATH", str(entrada))
    monkeypatch.setenv("GEMINI_API_KEY", "teste")
    usados = {}
    monkeypatch.setattr(ia, "rodar_direto", lambda client, pend, modelo, cache, memorias=None: usados.setdefault("direto", len(pend)) and 0)
    monkeypatch.setattr(ia, "enviar_lotes", lambda client, pend, modelo, memorias=None: usados.setdefault("lote", len(pend)))
    return usados


def test_amostra_manda_so_n_conversas(ia, projeto, tmp_path, monkeypatch):
    usados = _preparar_main(ia, projeto, tmp_path, monkeypatch, 40)
    monkeypatch.setattr(sys, "argv", ["02", "--amostra", "5"])
    assert ia.main() == 0
    assert usados == {"direto": 5}


def test_muitas_pendentes_vao_para_lote_sem_esperar(ia, projeto, tmp_path, monkeypatch):
    usados = _preparar_main(ia, projeto, tmp_path, monkeypatch, 12)
    monkeypatch.setattr(ia, "LIMITE_CHAMADA_DIRETA", 10)
    monkeypatch.setattr(sys, "argv", ["02"])
    assert ia.main() == 2          # aviso: lote na fila, painel segue com as classificações anteriores
    assert usados == {"lote": 12}


def test_lote_em_andamento_nao_bloqueia_as_conversas_novas(ia, projeto, tmp_path, monkeypatch):
    usados = _preparar_main(ia, projeto, tmp_path, monkeypatch, 6)
    json.dump({"modelo": "m", "hashes": {}, "jobs": [{"nome": "lote-1", "chat_ids": ["c0", "c1", "c2"]}]},
              open(ia.BATCH_STATE_PATH, "w", encoding="utf-8"))
    monkeypatch.setattr(ia, "acompanhar_lotes", lambda client, cache, esperar=False: (False, 0))
    monkeypatch.setattr(sys, "argv", ["02"])
    assert ia.main() == 2
    assert usados == {"direto": 3}   # só as que não estão no lote


# Revisão adversarial da spec 019 (achado 3): com MRMOTOS_IA_LIMITE, o próprio 02 para acima do limite, sem chamar a
# API e sem contar num processo à parte, e grava dados/ia_aguardando.json com o número; a vigia passa o limite em toda
# rodada enquanto esse arquivo existir. Quando o 02 roda (dentro do limite ou sem limite), o arquivo sai.
def test_acima_do_limite_o_02_para_sem_chamar_a_ia(ia, projeto, tmp_path, monkeypatch):
    usados = _preparar_main(ia, projeto, tmp_path, monkeypatch, 12)
    monkeypatch.setattr(ia, "IA_AGUARDANDO_PATH", str(tmp_path / "ia_aguardando.json"))
    monkeypatch.setattr(ia, "LIMITE_CHAMADA_DIRETA", 10)
    monkeypatch.setenv("MRMOTOS_IA_LIMITE", "10")
    monkeypatch.setattr(sys, "argv", ["02"])
    assert ia.main() == ia.AGUARDANDO_CONFIRMACAO
    assert usados == {}                                              # nem chamada direta nem lote
    espera = json.loads((tmp_path / "ia_aguardando.json").read_text(encoding="utf-8"))
    assert espera["pendentes"] == 12 and espera["limite"] == 10


@pytest.mark.parametrize("limite", ["20", None])
def test_dentro_do_limite_o_02_roda_e_tira_a_espera(ia, projeto, tmp_path, monkeypatch, limite):
    usados = _preparar_main(ia, projeto, tmp_path, monkeypatch, 12)
    espera = tmp_path / "ia_aguardando.json"
    espera.write_text(json.dumps({"pendentes": 12, "limite": 10}), encoding="utf-8")
    monkeypatch.setattr(ia, "IA_AGUARDANDO_PATH", str(espera))
    monkeypatch.setattr(ia, "LIMITE_CHAMADA_DIRETA", 10)
    if limite is None:
        monkeypatch.delenv("MRMOTOS_IA_LIMITE", raising=False)
    else:
        monkeypatch.setenv("MRMOTOS_IA_LIMITE", limite)
    monkeypatch.setattr(sys, "argv", ["02"])
    assert ia.main() == 2 and usados == {"lote": 12}                 # o gerente confirmou: o lote sai
    assert not espera.exists()


def test_estimar_nao_mexe_na_espera(ia, projeto, tmp_path, monkeypatch):
    _preparar_main(ia, projeto, tmp_path, monkeypatch, 12)
    espera = tmp_path / "ia_aguardando.json"
    espera.write_text(json.dumps({"pendentes": 12, "limite": 10}), encoding="utf-8")
    monkeypatch.setattr(ia, "IA_AGUARDANDO_PATH", str(espera))
    monkeypatch.setenv("MRMOTOS_IA_LIMITE", "10")
    monkeypatch.setattr(sys, "argv", ["02", "--estimar"])
    assert ia.main() == 0 and espera.exists()


def _espera_confirmada(ia, tmp_path, monkeypatch):
    espera = tmp_path / "ia_aguardando.json"
    espera.write_text(json.dumps({"pendentes": 12, "limite": 10}), encoding="utf-8")
    monkeypatch.setattr(ia, "IA_AGUARDANDO_PATH", str(espera))
    monkeypatch.setattr(ia, "LIMITE_CHAMADA_DIRETA", 10)
    monkeypatch.setenv("MRMOTOS_IA_LIMITE", "20")                    # o gerente confirmou (12 + folga)
    monkeypatch.setattr(sys, "argv", ["02"])
    return espera


def test_lote_que_falha_ao_enviar_mantem_a_espera(ia, projeto, tmp_path, monkeypatch):
    """A espera só sai depois que algo foi mandado: se o envio quebra, a próxima rodada automática não manda sem o gerente."""
    _preparar_main(ia, projeto, tmp_path, monkeypatch, 12)
    espera = _espera_confirmada(ia, tmp_path, monkeypatch)

    def quebra(*a, **kw):
        raise RuntimeError("falha de rede inventada")
    monkeypatch.setattr(ia, "enviar_lotes", quebra)
    with pytest.raises(RuntimeError):
        ia.main()
    assert espera.exists()


def test_lote_adiado_por_outro_na_fila_mantem_a_espera(ia, projeto, tmp_path, monkeypatch):
    usados = _preparar_main(ia, projeto, tmp_path, monkeypatch, 13)
    espera = _espera_confirmada(ia, tmp_path, monkeypatch)
    json.dump({"modelo": "m", "hashes": {}, "jobs": [{"nome": "lote-1", "chat_ids": ["c0"]}]},
              open(ia.BATCH_STATE_PATH, "w", encoding="utf-8"))
    monkeypatch.setattr(ia, "acompanhar_lotes", lambda client, cache, esperar=False: (False, 0))
    assert ia.main() == 2 and usados == {}                            # nada mandado: outro lote ainda na fila
    assert espera.exists()
