# -*- coding: utf-8 -*-
"""Spec 019, frente E, item 2: "Atualizar agora" pela tela do gerente, com dados inventados e sem IA de verdade.

- atualizar.py: com MRMOTOS_IA_LIMITE, conta as conversas pendentes da IA (02 --estimar, sem chamar a API) e, acima do
  limite (ou sem conseguir contar), não roda a IA: a etapa fica "aguardando confirmação" com o número, para o gerente
  confirmar o lote pago. Sem a variável, tudo como antes.
- vigiar.py: o servidor pede uma rodada leve (fila na memória, a vigia roda dentro do servidor); a vigia atende quando
  está livre, respeitando a trava do atualizar (ocupado: o pedido volta para a fila) e o limite de 500 sem confirmação.
- servidor.py: GET/POST /api/atualizar-agora, só o gerente, mostrando o que vai rodar e o estado.
"""

import json
import os
import subprocess
import sys
import threading

import pytest

from conftest import carregar
from test_servidor import pedir, servidor  # noqa: F401  (fixture reaproveitada)
from test_seguranca_painel import novo_login


# ── atualizar.py: limite da IA ───────────────────────────────────────────────────────────────────────────────────

def _atualizar(projeto):
    return carregar(os.path.join(projeto, "atualizar.py"), "atualizar_limite_teste")


@pytest.mark.parametrize("saida, esperado", [
    ("   1,234 conversas | 1,000 já classificadas | 234 pendentes (~0.12M tokens de conversa)\n", 234),
    ("   9,999 conversas | 8,000 já classificadas | 1,999 pendentes (~1.10M tokens de conversa) | 3 do SellFlux\n", 1999),
    ("   10 conversas | 10 já classificadas | 0 pendentes (~0.00M tokens de conversa)\n", 0),
    ("   Existem lotes em andamento; rode com --retomar para baixá-los.\n", None),
    ("", None),
])
def test_pendentes_lidos_da_estimativa(projeto, saida, esperado):
    assert _atualizar(projeto).pendentes_do_texto(saida) == esperado


def test_estimativa_roda_o_02_so_para_contar(projeto, monkeypatch):
    at = _atualizar(projeto)
    chamadas = []

    def falso(args, **kw):
        chamadas.append(args)
        return subprocess.CompletedProcess(args, 0, "   5 conversas | 2 já classificadas | 3 pendentes (~0.00M tokens)\n", "")
    monkeypatch.setattr(at.subprocess, "run", falso)
    assert at.contar_pendentes_ia() == 3
    assert chamadas[0][-2:] == [os.path.join(at.SCRIPTS, "02_classificar_ia.py"), "--estimar"]
    monkeypatch.setattr(at.subprocess, "run", lambda args, **kw: subprocess.CompletedProcess(args, 1, "", "erro"))
    assert at.contar_pendentes_ia() is None


def _rodada(at, monkeypatch, pendentes, limite="500"):
    ordem = []
    monkeypatch.setattr(at, "rodar", lambda caminho, *args: ordem.append(os.path.basename(caminho)) or 0)
    monkeypatch.setattr(at, "chave_gemini", lambda: True)            # com chave, mas o 02 é falso (rodar acima)
    monkeypatch.setattr(at, "contar_pendentes_ia", lambda: pendentes)
    monkeypatch.setenv("MRMOTOS_ARQUIVOS_RAW", "[]")
    if limite is None:
        monkeypatch.delenv("MRMOTOS_IA_LIMITE", raising=False)
    else:
        monkeypatch.setenv("MRMOTOS_IA_LIMITE", limite)
    monkeypatch.setattr(sys, "argv", ["atualizar.py", "--sem-abrir", "--so-conversas"])
    at.main(so_conversas=True)
    with open(at.ETAPAS_PATH, encoding="utf-8") as f:
        return ordem, json.load(f)


def test_acima_do_limite_a_ia_espera_a_confirmacao(projeto, monkeypatch):
    at = _atualizar(projeto)
    ordem, etapas = _rodada(at, monkeypatch, 700)
    assert "02_classificar_ia.py" not in ordem and "03_analisar_conversas.py" in ordem
    assert etapas["etapas"]["ia"] == "aguardando confirmação" and etapas["ia_pendentes"] == 700
    assert any("700" in a and "confirm" in a for a in etapas["avisos"])


def test_sem_contar_a_ia_tambem_espera(projeto, monkeypatch):
    at = _atualizar(projeto)
    ordem, etapas = _rodada(at, monkeypatch, None)
    assert "02_classificar_ia.py" not in ordem
    assert etapas["etapas"]["ia"] == "aguardando confirmação" and etapas["ia_pendentes"] is None


def test_dentro_do_limite_a_ia_roda(projeto, monkeypatch):
    at = _atualizar(projeto)
    ordem, etapas = _rodada(at, monkeypatch, 120)
    assert ordem.index("01_preprocessar.py") < ordem.index("02_classificar_ia.py") < ordem.index("03_analisar_conversas.py")
    assert etapas["etapas"]["ia"] == "ok" and "ia_pendentes" not in etapas


def test_sem_limite_nem_conta(projeto, monkeypatch):
    at = _atualizar(projeto)
    monkeypatch.setattr(at, "contar_pendentes_ia", lambda: pytest.fail("sem MRMOTOS_IA_LIMITE não estima"))
    ordem, etapas = _rodada(at, monkeypatch, 0, limite=None)
    assert "02_classificar_ia.py" in ordem


# ── vigiar.py: a fila de pedidos ─────────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def vigia(projeto, monkeypatch, tmp_path):
    m = carregar(os.path.join(projeto, "vigiar.py"), "vigia_pedido_teste")
    monkeypatch.setattr(m, "ETAPAS_PATH", str(tmp_path / "etapas.json"))
    monkeypatch.setattr(m, "STATUS_PATH", str(tmp_path / "status.json"))
    monkeypatch.setattr(m, "sellflux_ligado", lambda: False)
    return m


def test_limite_vai_para_o_atualizar_so_na_rodada_do_pedido(vigia, monkeypatch):
    ambientes = []
    monkeypatch.setattr(vigia, "executar", lambda args, limite, **kw: ambientes.append((args, kw["env"]))
                        or subprocess.CompletedProcess(args, 0, "ok\n", ""))
    monkeypatch.setenv("MRMOTOS_IA_LIMITE", "9")                       # sobra no ambiente não vale para a vigia
    assert vigia.rodar_atualizacao([], lambda _: None, so_conversas=True, limite_ia=500) is True
    assert vigia.rodar_atualizacao([], lambda _: None) is True
    assert ambientes[0][1]["MRMOTOS_IA_LIMITE"] == "500" and "--so-conversas" in ambientes[0][0]
    assert "MRMOTOS_IA_LIMITE" not in ambientes[1][1]


def test_pedido_entra_na_fila_uma_vez(vigia):
    assert vigia.estado_pedido() == {"aguardando": None, "rodando": None, "ultimo": None}
    ok, estado = vigia.pedir_rodada("ana")
    assert ok and estado["aguardando"]["por"] == "ana" and estado["aguardando"]["limite_ia"] == 500
    assert vigia.pedir_rodada("ana")[0] is False


def test_vigia_atende_o_pedido_com_a_rodada_leve_e_o_limite(vigia, monkeypatch):
    chamadas = []

    def rodar(arquivos, avisar=print, avisos_entrada=None, so_conversas=False, limite_ia=None):
        chamadas.append((arquivos, so_conversas, limite_ia))
        with open(vigia.ETAPAS_PATH, "w", encoding="utf-8") as f:
            json.dump({"concluido_em": "2099-01-01T00:00:00", "etapas": {"ia": "aguardando confirmação"},
                       "ia_pendentes": 812}, f)
        return True
    monkeypatch.setattr(vigia, "rodar_atualizacao", rodar)
    assert vigia.atender_pedido(lambda _: None) is None              # nada pedido: nada roda
    vigia.pedir_rodada("ana")
    t = vigia.atender_pedido(lambda _: None)
    t.join(5)
    assert chamadas == [([], True, 500)]
    ultimo = vigia.estado_pedido()["ultimo"]
    assert ultimo["ok"] is True and ultimo["ia"] == "aguardando confirmação" and ultimo["ia_pendentes"] == 812
    assert vigia.estado_pedido()["aguardando"] is None and vigia.estado_pedido()["rodando"] is None


def test_lote_confirmado_leva_o_numero_com_folga(vigia, monkeypatch):
    chamadas = []
    monkeypatch.setattr(vigia, "rodar_atualizacao", lambda *a, **kw: chamadas.append(kw.get("limite_ia")) or True)
    vigia.pedir_rodada("ana", confirmar_lote=True, pendentes=812)
    vigia.atender_pedido(lambda _: None).join(5)
    assert chamadas == [893]                                         # 812 + 10%


def test_trava_ocupada_devolve_o_pedido_para_a_fila(vigia, monkeypatch):
    monkeypatch.setattr(vigia, "rodar_atualizacao", lambda *a, **kw: None)   # outra atualização (terminal) rodando
    vigia.pedir_rodada("ana")
    vigia.atender_pedido(lambda _: None).join(5)
    estado = vigia.estado_pedido()
    assert estado["aguardando"]["por"] == "ana" and estado["rodando"] is None and estado["ultimo"] is None


def test_erro_na_rodada_conta_como_falha_e_nao_volta_sem_fim(vigia, monkeypatch):
    def quebra(*a, **kw):
        raise OSError("disco cheio")
    monkeypatch.setattr(vigia, "rodar_atualizacao", quebra)
    vigia.pedir_rodada("ana")
    vigia.atender_pedido(lambda _: None).join(5)
    estado = vigia.estado_pedido()
    assert estado["aguardando"] is None and estado["ultimo"]["ok"] is False


def test_com_sellflux_le_antes_e_espera_o_arquivo_novo(vigia, monkeypatch):
    lidas = []
    monkeypatch.setattr(vigia, "sellflux_ligado", lambda: True)
    monkeypatch.setattr(vigia, "checar_sellflux", lambda avisar: lidas.append(1) or 10)   # gravou um CSV novo
    monkeypatch.setattr(vigia, "rodar_atualizacao", lambda *a, **kw: pytest.fail("espera o CSV entrar na rodada"))
    vigia.pedir_rodada("ana")
    assert vigia.atender_pedido(lambda _: None) is None and lidas == [1]
    assert vigia.estado_pedido()["aguardando"]["sellflux_lido"] is True
    # a rodada do CSV novo leva o pedido (e o limite dele)
    assert vigia.tomar_pedido()["limite_ia"] == 500 and vigia.estado_pedido()["rodando"]


# ── servidor.py: a rota do gerente ───────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def painel(servidor, tmp_path, monkeypatch):  # noqa: F811
    m, porta, dados = servidor
    monkeypatch.setattr(m.vigiar, "_pedido", {"aguardando": None, "rodando": None, "ultimo": None})
    monkeypatch.setattr(m.vigiar, "ETAPAS_PATH", str(dados / "atualizacao_etapas.json"))
    monkeypatch.setattr(m.vigiar, "STATUS_PATH", str(dados / "atualizacao_status.json"))
    monkeypatch.setattr(m.vigiar, "monitoramento", lambda: {"estado": "monitorando", "em": "2026-11-08T10:00:00"})
    monkeypatch.setattr(m.vigiar, "sellflux_ligado", lambda: False)
    novo_login(m, "carla")
    return m, porta, dados


def _registros(dados):
    caminho = dados / "registros_log.jsonl"
    return [json.loads(l) for l in caminho.read_text(encoding="utf-8").splitlines()] if caminho.exists() else []


@pytest.mark.parametrize("quem", [None, "beto", "carla"])
def test_atualizar_agora_so_o_gerente(painel, quem):
    m, porta, _ = painel
    esperado = 401 if quem is None else 403
    assert pedir(porta, "GET", "/api/atualizar-agora", quem)[0] == esperado
    assert pedir(porta, "POST", "/api/atualizar-agora", quem, {})[0] == esperado
    assert m.vigiar.estado_pedido()["aguardando"] is None


def test_gerente_pede_e_ve_o_que_vai_rodar(painel):
    m, porta, dados = painel
    status, _, corpo = pedir(porta, "GET", "/api/atualizar-agora", "ana")
    assert status == 200 and corpo["pode_pedir"] is True and corpo["pedido"]["aguardando"] is None
    assert corpo["ia"] == {"limite_sem_confirmar": 500, "aguardando_confirmacao": None}
    assert any("500" in x for x in corpo["vai_rodar"]) and any("backup" in x for x in corpo["nao_roda"])
    status, _, corpo = pedir(porta, "POST", "/api/atualizar-agora", "ana", {})
    assert status == 202 and corpo["pedido"]["aguardando"]["por"] == "ana" and corpo["vai_rodar"]
    assert pedir(porta, "POST", "/api/atualizar-agora", "ana", {})[0] == 409                # já pedido
    assert pedir(porta, "GET", "/api/atualizar-agora", "ana")[2]["pode_pedir"] is False
    [linha] = [r for r in _registros(dados) if r["tipo"] == "atualizar_agora"]
    assert linha["por"] == "ana" and linha["depois"] == {"confirmar_lote": False, "pendentes": None, "limite_ia": 500}


def test_vigia_parada_nao_aceita_pedido(painel, monkeypatch):
    m, porta, _ = painel
    monkeypatch.setattr(m.vigiar, "monitoramento", lambda: {"estado": "parado", "em": None})
    status, _, corpo = pedir(porta, "POST", "/api/atualizar-agora", "ana", {})
    assert status == 503 and "vigia" in corpo["erro"]
    assert m.vigiar.estado_pedido()["aguardando"] is None


def test_confirmar_o_lote_so_com_o_numero_que_o_gerente_viu(painel):
    m, porta, dados = painel
    assert pedir(porta, "POST", "/api/atualizar-agora", "ana", {"confirmar_lote": True, "pendentes": 812})[0] == 409
    (dados / "atualizacao_etapas.json").write_text(json.dumps(
        {"concluido_em": "2026-11-08T10:00:00", "etapas": {"ia": "aguardando confirmação"}, "ia_pendentes": 812}),
        encoding="utf-8")
    corpo = pedir(porta, "GET", "/api/atualizar-agora", "ana")[2]
    assert corpo["ia"]["aguardando_confirmacao"] == 812
    assert any("812" in x for x in corpo["vai_rodar_com_confirmacao"])
    assert pedir(porta, "POST", "/api/atualizar-agora", "ana", {"confirmar_lote": True, "pendentes": 900})[0] == 409
    assert pedir(porta, "POST", "/api/atualizar-agora", "ana", {"confirmar_lote": True})[0] == 400
    assert pedir(porta, "POST", "/api/atualizar-agora", "ana", {"confirmar_lote": "sim", "pendentes": 812})[0] == 400
    status, _, corpo = pedir(porta, "POST", "/api/atualizar-agora", "ana", {"confirmar_lote": True, "pendentes": 812})
    assert status == 202 and corpo["pedido"]["aguardando"]["limite_ia"] == 893
