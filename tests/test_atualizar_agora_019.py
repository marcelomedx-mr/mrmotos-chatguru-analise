# -*- coding: utf-8 -*-
"""Spec 019, frente E, item 2: "Atualizar agora" pela tela do gerente, com dados inventados e sem IA de verdade.

- atualizar.py: com MRMOTOS_IA_LIMITE, o próprio 02 para acima do limite (sem chamar a API) e grava
  dados/ia_aguardando.json; a etapa fica "aguardando confirmação" com o número, para o gerente confirmar o lote pago.
  Sem a variável, tudo como antes.
- vigiar.py: o servidor pede uma rodada leve (fila na memória, a vigia roda dentro do servidor); a vigia atende quando
  está livre, respeitando a trava do atualizar (ocupado: o pedido volta para a fila) e o limite de 500 sem confirmação.
  Enquanto um lote espera a confirmação, toda rodada da vigia leva o limite (revisão adversarial, achado 3).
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


def _rodada(at, monkeypatch, pendentes, limite="500"):
    """Rodada leve com um 02 falso que segue a regra do de verdade: com MRMOTOS_IA_LIMITE e mais pendentes que o limite,
    para sem chamar a IA (código AGUARDANDO_CONFIRMACAO) e grava dados/ia_aguardando.json; rodando, tira o arquivo."""
    ordem, ia = [], []

    def rodar(caminho, *args):
        nome = os.path.basename(caminho)
        ordem.append(nome)
        if nome == "02_classificar_ia.py":
            lim = os.environ.get("MRMOTOS_IA_LIMITE")
            if lim is not None and pendentes > int(lim):
                with open(at.IA_AGUARDANDO_PATH, "w", encoding="utf-8") as f:
                    json.dump({"pendentes": pendentes, "limite": int(lim)}, f)
                return at.AGUARDANDO_CONFIRMACAO
            ia.append(pendentes)
            if os.path.exists(at.IA_AGUARDANDO_PATH):
                os.remove(at.IA_AGUARDANDO_PATH)
        return 0
    monkeypatch.setattr(at, "rodar", rodar)
    monkeypatch.setattr(at, "chave_gemini", lambda: True)            # com chave, mas o 02 é falso (rodar acima)
    monkeypatch.setattr(at.subprocess, "run", lambda *a, **kw: pytest.fail("nada roda à parte só para contar"))
    monkeypatch.setenv("MRMOTOS_ARQUIVOS_RAW", "[]")
    if limite is None:
        monkeypatch.delenv("MRMOTOS_IA_LIMITE", raising=False)
    else:
        monkeypatch.setenv("MRMOTOS_IA_LIMITE", limite)
    monkeypatch.setattr(sys, "argv", ["atualizar.py", "--sem-abrir", "--so-conversas"])
    at.main(so_conversas=True)
    with open(at.ETAPAS_PATH, encoding="utf-8") as f:
        return ordem, ia, json.load(f)


def test_o_codigo_da_espera_e_o_mesmo_no_02(projeto):
    ia = carregar(os.path.join(projeto, "scripts", "02_classificar_ia.py"), "classificar_ia_codigo")
    at = _atualizar(projeto)
    assert at.AGUARDANDO_CONFIRMACAO == ia.AGUARDANDO_CONFIRMACAO not in (0, 1, 2, at.OCUPADO)
    assert os.path.normcase(at.IA_AGUARDANDO_PATH) == os.path.normcase(ia.IA_AGUARDANDO_PATH)


def test_acima_do_limite_a_ia_espera_a_confirmacao(projeto, monkeypatch):
    at = _atualizar(projeto)
    ordem, ia, etapas = _rodada(at, monkeypatch, 700)
    assert ia == [] and "03_analisar_conversas.py" in ordem         # a IA não rodou; o painel, sim
    assert etapas["etapas"]["ia"] == "aguardando confirmação" and etapas["ia_pendentes"] == 700
    assert any("700" in a and "confirm" in a for a in etapas["avisos"])


def test_dentro_do_limite_a_ia_roda(projeto, monkeypatch):
    at = _atualizar(projeto)
    ordem, ia, etapas = _rodada(at, monkeypatch, 120)
    assert ordem.index("01_preprocessar.py") < ordem.index("02_classificar_ia.py") < ordem.index("03_analisar_conversas.py")
    assert ia == [120] and etapas["etapas"]["ia"] == "ok" and "ia_pendentes" not in etapas


def test_sem_limite_a_ia_roda_como_antes(projeto, monkeypatch):
    at = _atualizar(projeto)
    ordem, ia, etapas = _rodada(at, monkeypatch, 700, limite=None)
    assert ia == [700] and etapas["etapas"]["ia"] == "ok"


# ── vigiar.py: a fila de pedidos ─────────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def vigia(projeto, monkeypatch, tmp_path):
    m = carregar(os.path.join(projeto, "vigiar.py"), "vigia_pedido_teste")
    monkeypatch.setattr(m, "ETAPAS_PATH", str(tmp_path / "etapas.json"))
    monkeypatch.setattr(m, "STATUS_PATH", str(tmp_path / "status.json"))
    monkeypatch.setattr(m, "IA_AGUARDANDO_PATH", str(tmp_path / "ia_aguardando.json"))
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


def _02_falso(espera, pendentes, ia_chamada):
    """O atualizar.py com um 02 que segue a regra do de verdade, olhando o MRMOTOS_IA_LIMITE que a vigia passou."""
    def executar(args, limite, **kw):
        lim = kw["env"].get("MRMOTOS_IA_LIMITE")
        if lim is not None and pendentes > int(lim):
            espera.write_text(json.dumps({"pendentes": pendentes, "limite": int(lim)}), encoding="utf-8")
        else:
            ia_chamada.append(lim)
            if espera.exists():
                espera.unlink()
        return subprocess.CompletedProcess(args, 0, "ok\n", "")
    return executar


def test_lote_esperando_segura_toda_rodada_da_vigia_ate_o_gerente_confirmar(vigia, monkeypatch, tmp_path):
    """Revisão adversarial (achado 3): o "Atualizar agora" parou com 640 pendentes. Sem a confirmação, a rodada por CSV
    novo, a do SellFlux, a que conclui a anterior e a diária completa levam o limite de 500 e a IA não roda; com a
    confirmação, roda (e a espera sai). Sem nada esperando, a rodada automática volta a ser sem limite."""
    espera = tmp_path / "ia_aguardando.json"
    ia_chamada = []
    monkeypatch.setattr(vigia, "executar", _02_falso(espera, 640, ia_chamada))
    espera.write_text(json.dumps({"pendentes": 640, "limite": 500}), encoding="utf-8")
    assert vigia.ia_aguardando()["pendentes"] == 640
    assert vigia.rodar_atualizacao([str(tmp_path / "Exportacao.csv")], lambda _: None) is True   # CSV novo
    assert vigia.rodar_atualizacao([], lambda _: None, so_conversas=True) is True                # SellFlux
    assert vigia.rodar_atualizacao([], lambda _: None) is True                                   # concluindo a anterior
    monkeypatch.setattr(vigia, "HORA_ESTOQUE_DIARIO", 0)
    monkeypatch.setattr(vigia, "estoque_conferido_hoje", lambda: False)
    monkeypatch.setattr(vigia._atualizar, "chatguru_csv_ligado", lambda: False)                  # diária completa
    monkeypatch.setattr(vigia, "registrar_log", lambda *a: None)
    vigia.checar_estoque_diario(lambda _: None)
    assert ia_chamada == [] and espera.exists()
    vigia.pedir_rodada("ana", confirmar_lote=True, pendentes=640)
    vigia.atender_pedido(lambda _: None).join(5)
    assert ia_chamada == ["704"] and not espera.exists()                                         # 640 + 10%
    assert vigia.rodar_atualizacao([], lambda _: None) is True
    assert ia_chamada == ["704", None]


def test_pendentes_que_caem_liberam_a_ia_sozinha(vigia, monkeypatch, tmp_path):
    espera = tmp_path / "ia_aguardando.json"
    ia_chamada = []
    monkeypatch.setattr(vigia, "executar", _02_falso(espera, 300, ia_chamada))   # um lote voltou: sobraram 300
    espera.write_text(json.dumps({"pendentes": 640, "limite": 500}), encoding="utf-8")
    assert vigia.rodar_atualizacao([], lambda _: None) is True
    assert ia_chamada == ["500"] and vigia.ia_aguardando() is None


# ── servidor.py: a rota do gerente ───────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def painel(servidor, tmp_path, monkeypatch):  # noqa: F811
    m, porta, dados = servidor
    monkeypatch.setattr(m.vigiar, "_pedido", {"aguardando": None, "rodando": None, "ultimo": None})
    monkeypatch.setattr(m.vigiar, "ETAPAS_PATH", str(dados / "atualizacao_etapas.json"))
    monkeypatch.setattr(m.vigiar, "STATUS_PATH", str(dados / "atualizacao_status.json"))
    monkeypatch.setattr(m.vigiar, "IA_AGUARDANDO_PATH", str(dados / "ia_aguardando.json"))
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


# Revisão adversarial (achado 7): com a vigia esperando a trava de outra cópia (ou sem sinal), o pedido ficava na fila
# sem ninguém para atender. Só "monitorando" e "processando" aceitam o pedido; nos outros estados, 503 com o motivo.
@pytest.mark.parametrize("estado, trecho", [("aguardando_trava", "outra cópia"), ("sem_informacao", "sinal"),
                                            ("falha", "parada"), ("parado", "parada")])
def test_vigia_que_nao_atende_recusa_o_pedido_com_o_motivo(painel, monkeypatch, estado, trecho):
    m, porta, _ = painel
    monkeypatch.setattr(m.vigiar, "monitoramento", lambda: {"estado": estado, "em": "2026-11-08T10:00:00"})
    corpo = pedir(porta, "GET", "/api/atualizar-agora", "ana")[2]
    assert corpo["pode_pedir"] is False and trecho in corpo["motivo_vigia"]
    status, _, corpo = pedir(porta, "POST", "/api/atualizar-agora", "ana", {})
    assert status == 503 and trecho in corpo["erro"] and "vigia" in corpo["erro"]
    assert m.vigiar.estado_pedido()["aguardando"] is None


def test_vigia_processando_aceita_o_pedido(painel, monkeypatch):
    m, porta, _ = painel
    monkeypatch.setattr(m.vigiar, "monitoramento", lambda: {"estado": "processando", "em": "2026-11-08T10:00:00"})
    corpo = pedir(porta, "GET", "/api/atualizar-agora", "ana")[2]
    assert corpo["pode_pedir"] is True and corpo["motivo_vigia"] is None
    assert pedir(porta, "POST", "/api/atualizar-agora", "ana", {})[0] == 202


def test_confirmar_o_lote_so_com_o_numero_que_o_gerente_viu(painel):
    m, porta, dados = painel
    assert pedir(porta, "POST", "/api/atualizar-agora", "ana", {"confirmar_lote": True, "pendentes": 812})[0] == 409
    # o 02 parou acima do limite e gravou a espera (uma rodada depois, as etapas já podem dizer outra coisa)
    (dados / "ia_aguardando.json").write_text(json.dumps({"pendentes": 812, "limite": 500}), encoding="utf-8")
    (dados / "atualizacao_etapas.json").write_text(json.dumps(
        {"concluido_em": "2026-11-08T10:00:00", "etapas": {"ia": "pulada", "estoque": "ok"}}), encoding="utf-8")
    corpo = pedir(porta, "GET", "/api/atualizar-agora", "ana")[2]
    assert corpo["ia"]["aguardando_confirmacao"] == 812
    assert any("812" in x for x in corpo["vai_rodar_com_confirmacao"])
    assert pedir(porta, "POST", "/api/atualizar-agora", "ana", {"confirmar_lote": True, "pendentes": 900})[0] == 409
    assert pedir(porta, "POST", "/api/atualizar-agora", "ana", {"confirmar_lote": True})[0] == 400
    assert pedir(porta, "POST", "/api/atualizar-agora", "ana", {"confirmar_lote": "sim", "pendentes": 812})[0] == 400
    status, _, corpo = pedir(porta, "POST", "/api/atualizar-agora", "ana", {"confirmar_lote": True, "pendentes": 812})
    assert status == 202 and corpo["pedido"]["aguardando"]["limite_ia"] == 893


def test_espera_antiga_so_nas_etapas_tambem_vale(painel):
    """Rodada de antes do dados/ia_aguardando.json existir: a espera gravada só nas etapas continua valendo (na tela e
    para a vigia segurar o lote)."""
    m, porta, dados = painel
    (dados / "atualizacao_etapas.json").write_text(json.dumps(
        {"concluido_em": "2026-11-08T10:00:00", "etapas": {"ia": "aguardando confirmação"}, "ia_pendentes": 640}),
        encoding="utf-8")
    assert pedir(porta, "GET", "/api/atualizar-agora", "ana")[2]["ia"]["aguardando_confirmacao"] == 640
    assert m.vigiar.ia_aguardando() == {"pendentes": 640}
