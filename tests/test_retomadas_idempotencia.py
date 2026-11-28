"""Reenvios de uma mesma inclusão não duplicam o contato nem sua auditoria."""

from concurrent.futures import ThreadPoolExecutor
import json

import pytest

from test_servidor import pedir, servidor  # reutiliza o servidor isolado, sem dados reais


OPERACAO = "07f6e7c8-3dd2-442a-a22c-16df8bd365af"


def contato(**campos):
    return {"id": "c1", "resultado": "retorno", "proximo_em": "2026-10-06",
            "obs": "Cliente pediu retorno à tarde", "ultima_msg_iso": "2026-10-05T13:22",
            "operacao_id": OPERACAO, **campos}


def test_reenvio_confirmado_nao_duplica_registro_nem_auditoria(servidor):
    m, porta, dados = servidor
    primeira = pedir(porta, "POST", "/api/retomadas", "ana", contato())
    repetida = pedir(porta, "POST", "/api/retomadas", "ana", contato())
    assert primeira[0] == repetida[0] == 200
    assert repetida[2]["repetida"] is True
    assert primeira[2]["registros"] == repetida[2]["registros"]
    assert len(m.carregar(m.RETOMADAS_PATH, {})["c1"]) == 1
    auditoria = [json.loads(l) for l in (dados / "registros_log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(auditoria) == 1


@pytest.mark.parametrize("alteracao", [
    {"obs": "Observação diferente"}, {"resultado": "visita"},
    {"proximo_em": "2026-10-07"}, {"ultima_msg_iso": "2026-10-05T14:22"},
])
def test_mesma_operacao_com_outro_conteudo_exige_nova_chave(servidor, alteracao):
    m, porta, _ = servidor
    assert pedir(porta, "POST", "/api/retomadas", "ana", contato())[0] == 200
    assert pedir(porta, "POST", "/api/retomadas", "ana", contato(**alteracao))[0] == 409
    assert len(m.carregar(m.RETOMADAS_PATH, {})["c1"]) == 1


def test_chave_e_limitada_ao_usuario_e_cliente(servidor):
    m, porta, _ = servidor
    equipe = m.carregar(m.USUARIOS_PATH, {}); equipe['beto']['escopo'] = 'equipe'; m.salvar(m.USUARIOS_PATH, equipe)   # vendedor liberado para a equipe (P-04)
    for usuario, campos in [("ana", {}), ("beto", {}), ("ana", {"id": "c2"}),
                            ("ana", {"operacao_id": OPERACAO + "-nova"})]:
        assert pedir(porta, "POST", "/api/retomadas", usuario, contato(**campos))[0] == 200
    salvos = m.carregar(m.RETOMADAS_PATH, {})
    assert len(salvos["c1"]) == 3
    assert len(salvos["c2"]) == 1


def test_reenvios_concorrentes_gravam_uma_vez(servidor):
    m, porta, _ = servidor
    with ThreadPoolExecutor(max_workers=4) as executor:
        resultados = list(executor.map(
            lambda _: pedir(porta, "POST", "/api/retomadas", "ana", contato()), range(4)))
    assert all(r[0] == 200 for r in resultados)
    assert len(m.carregar(m.RETOMADAS_PATH, {})["c1"]) == 1


@pytest.mark.parametrize("chave", ["", "curta", "a" * 81, "a" * 16 + "\n", 123, [OPERACAO]])
def test_chave_invalida_e_rejeitada_sem_gravar(servidor, chave):
    m, porta, _ = servidor
    assert pedir(porta, "POST", "/api/retomadas", "ana", contato(operacao_id=chave))[0] == 400
    assert m.carregar(m.RETOMADAS_PATH, {}) == {}


def test_cliente_antigo_sem_chave_continua_funcionando(servidor):
    m, porta, _ = servidor
    corpo = contato()
    corpo.pop("operacao_id")
    assert pedir(porta, "POST", "/api/retomadas", "ana", corpo)[0] == 200
    assert pedir(porta, "POST", "/api/retomadas", "ana", corpo)[0] == 200
    assert len(m.carregar(m.RETOMADAS_PATH, {})["c1"]) == 2
