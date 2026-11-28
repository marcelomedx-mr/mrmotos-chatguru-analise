# -*- coding: utf-8 -*-
"""Motor que mantém o Dossiê ligado e em dia: o que ele pede, quando, e como reconhece o painel do Dossiê."""

import http.server
import json
import os
import threading

import pytest

from conftest import carregar

HORA_COMERCIAL, MADRUGADA = 10, 3
AGORA = 1_800_000_000.0   # um instante qualquer; o que importa são as diferenças


@pytest.fixture
def motor(projeto, monkeypatch):
    import sys
    sys.path.insert(0, projeto)   # dossie_motor importa estoque_central do mesmo diretório
    m = carregar(os.path.join(projeto, "dossie_motor.py"), "dossie_motor_teste")
    sys.path.remove(projeto)
    feito = []
    monkeypatch.setattr(m, "ligar", lambda pasta: feito.append("ligar"))
    monkeypatch.setattr(m, "pedir", lambda caminho: feito.append(caminho) or True)
    monkeypatch.setattr(m, "comando", lambda pasta, *args: feito.append(args) or 0)
    monkeypatch.setattr(m, "porta_aberta", lambda: False)
    m.feito = feito
    return m


def dossie(ultima_rodada=None, tarefas=()):
    return {"na_fila": [], "tarefas": [{"tipo": t, "estado": e} for t, e in tarefas],
            "ultima_execucao": {"inicio": ultima_rodada} if ultima_rodada else None}


def responde(m, monkeypatch, situacao, estado=None):
    monkeypatch.setattr(m, "sondar", lambda timeout=5: (situacao, estado))


def iso(segundos_atras):
    from datetime import datetime
    return datetime.fromtimestamp(AGORA - segundos_atras).strftime("%Y-%m-%dT%H:%M:%S")


def test_painel_fora_do_ar_e_ligado_uma_vez_e_de_novo_so_depois_da_espera(motor, monkeypatch):
    responde(motor, monkeypatch, "fora")
    agenda = {}
    for _ in range(4):   # o laço volta a cada 30 s enquanto o painel sobe
        motor.passo("pasta", agenda, lambda _: None, agora=AGORA, hora=MADRUGADA)
    assert motor.feito == ["ligar"] and motor.estado()["situacao"] == "iniciando"
    motor.passo("pasta", agenda, lambda _: None, agora=AGORA + motor.ESPERA_PARA_LIGAR + 1, hora=MADRUGADA)
    assert motor.feito == ["ligar", "ligar"]


def test_painel_ocupado_ou_porta_de_outro_programa_nao_liga_um_segundo(motor, monkeypatch):
    responde(motor, monkeypatch, "fora")
    monkeypatch.setattr(motor, "porta_aberta", lambda: True)   # está lá, só não respondeu a tempo
    motor.passo("pasta", {}, lambda _: None, agora=AGORA, hora=HORA_COMERCIAL)
    assert motor.feito == [] and motor.estado()["situacao"] == "sem_resposta"
    responde(motor, monkeypatch, "outro_programa")
    motor.passo("pasta", {}, lambda _: None, agora=AGORA, hora=HORA_COMERCIAL)
    assert motor.feito == [] and "ocupada por outro programa" in motor.estado()["aviso"]


def test_rodada_vencida_e_pedida_uma_vez_e_rodada_recente_conta(motor, monkeypatch):
    agenda = {}
    responde(motor, monkeypatch, "no_ar", dossie(ultima_rodada=iso(3 * 3600)))
    motor.passo("pasta", agenda, lambda _: None, agora=AGORA, hora=HORA_COMERCIAL)
    motor.passo("pasta", agenda, lambda _: None, agora=AGORA + 30, hora=HORA_COMERCIAL)   # ainda não apareceu na fila
    assert motor.feito == ["/api/rodar"]
    responde(motor, monkeypatch, "no_ar", dossie(ultima_rodada=iso(3 * 3600), tarefas=[("rodada", "rodando")]))
    motor.passo("pasta", agenda, lambda _: None, agora=AGORA + 3600, hora=HORA_COMERCIAL)
    assert motor.feito == ["/api/rodar"]   # com a rodada em curso, nem conferência
    assert motor.estado()["ultima_rodada"] == iso(3 * 3600)

    motor.feito.clear()   # rodada feita há pouco (à mão, por outro agendador...): só a conferência leve
    responde(motor, monkeypatch, "no_ar", dossie(ultima_rodada=iso(600)))
    motor.passo("pasta", {}, lambda _: None, agora=AGORA, hora=HORA_COMERCIAL)
    assert motor.feito == ["/api/revendamais/conferir"]


def test_conferencia_leve_no_intervalo_e_nunca_fora_do_horario(motor, monkeypatch):
    responde(motor, monkeypatch, "no_ar", dossie(ultima_rodada=iso(600)))
    agenda = {}
    for segundos in (0, 30, 600, motor.CONFERIR_A_CADA - 1):
        motor.passo("pasta", agenda, lambda _: None, agora=AGORA + segundos, hora=HORA_COMERCIAL)
    assert motor.feito == ["/api/revendamais/conferir"]
    motor.passo("pasta", agenda, lambda _: None, agora=AGORA + motor.CONFERIR_A_CADA + 1, hora=HORA_COMERCIAL)
    assert motor.feito == ["/api/revendamais/conferir"] * 2 and motor.estado()["ultima_conferencia"]

    motor.feito.clear()
    responde(motor, monkeypatch, "no_ar", dossie(ultima_rodada=None))   # nunca rodou, mas é madrugada
    motor.passo("pasta", {}, lambda _: None, agora=AGORA, hora=MADRUGADA)
    assert motor.feito == [] and motor.estado()["situacao"] == "no_ar"

    responde(motor, monkeypatch, "no_ar", dossie(ultima_rodada=iso(600), tarefas=[("revendamais", "pendente")]))
    motor.passo("pasta", {}, lambda _: None, agora=AGORA, hora=HORA_COMERCIAL)
    assert motor.feito == []   # já há uma conferência esperando na fila do Dossiê


def test_painel_com_senha_usa_a_linha_de_comando(motor, monkeypatch):
    responde(motor, monkeypatch, "com_senha")
    agenda = {}
    motor.passo("pasta", agenda, lambda _: None, agora=AGORA, hora=HORA_COMERCIAL)
    assert motor.feito == [("rodar", "--limite", "20"), ("videos",)]
    motor.passo("pasta", agenda, lambda _: None, agora=AGORA + motor.CONFERIR_A_CADA + 1, hora=HORA_COMERCIAL)
    assert motor.feito[-1] == ("revendamais",) and len(motor.feito) == 3


def test_painel_com_senha_respeita_a_rodada_recente_lida_do_banco(motor, monkeypatch):
    responde(motor, monkeypatch, "com_senha")
    monkeypatch.setattr(motor, "_ultima_rodada", lambda pasta: iso(1800))   # rodou há meia hora (pelo painel dele, à mão...)
    agenda = {}
    motor.passo("pasta", agenda, lambda _: None, agora=AGORA, hora=HORA_COMERCIAL)
    assert motor.feito == [("revendamais",)]   # só a conferência leve
    motor.passo("pasta", agenda, lambda _: None, agora=AGORA + motor.RODADA_A_CADA - 1800 - 60, hora=HORA_COMERCIAL)
    assert ("rodar", "--limite", "20") not in motor.feito
    monkeypatch.setattr(motor, "_ultima_rodada", lambda pasta: iso(1800))   # ninguém rodou de novo: venceu
    motor.passo("pasta", agenda, lambda _: None, agora=AGORA + motor.RODADA_A_CADA - 1800 + 60, hora=HORA_COMERCIAL)
    assert motor.feito[-2:] == [("rodar", "--limite", "20"), ("videos",)]


def test_endereco_publicado_no_tailscale_e_descoberto_sozinho(motor, monkeypatch):
    serve = {"Web": {
        "loja.exemplo.ts.net:443": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:8080"}}},        # o painel de atendimento
        f"loja.exemplo.ts.net:8443": {"Handlers": {"/": {"Proxy": f"http://127.0.0.1:{motor.PORTA}"}}}}}
    monkeypatch.setattr(motor, "ler_serve", lambda: serve)
    motor._publicado["ate"] = 0.0
    assert motor.url_publicada() == "https://loja.exemplo.ts.net:8443"
    monkeypatch.setattr(motor, "ler_serve", lambda: (_ for _ in ()).throw(AssertionError("consultou de novo antes da hora")))
    assert motor.url_publicada() == "https://loja.exemplo.ts.net:8443"   # uma consulta vale por alguns minutos

    for outro in ({}, {"Web": {"loja.exemplo.ts.net:443": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:8080"}}}}},
                  {"Web": {"endereco estranho": {"Handlers": {"/": {"Proxy": f"http://127.0.0.1:{motor.PORTA}"}}}}}):
        monkeypatch.setattr(motor, "ler_serve", lambda outro=outro: outro)
        motor._publicado["ate"] = 0.0
        assert motor.url_publicada() is None   # só o painel de atendimento publicado, nada publicado, ou nome inválido


def test_sem_dossie_na_maquina_o_motor_nao_faz_nada(motor, monkeypatch, tmp_path):
    monkeypatch.setenv("MRMOTOS_DOSSIE_DIR", str(tmp_path / "nao-existe"))
    motor.manter(threading.Event(), avisar=lambda _: None)   # volta na hora, sem laço
    assert motor.feito == [] and motor.estado()["situacao"] == "ausente"


class _Painel(http.server.BaseHTTPRequestHandler):
    resposta = (200, {})

    def do_GET(self):
        codigo, corpo = self.resposta
        dados = json.dumps(corpo).encode()
        self.send_response(codigo)
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def log_message(self, *a):
        pass


def test_reconhece_o_painel_do_dossie_pela_resposta(projeto, monkeypatch):
    import sys
    sys.path.insert(0, projeto)
    m = carregar(os.path.join(projeto, "dossie_motor.py"), "dossie_motor_sonda")
    sys.path.remove(projeto)
    srv = http.server.HTTPServer(("127.0.0.1", 0), _Painel)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(m, "PORTA", srv.server_address[1])
    try:
        _Painel.resposta = (200, dossie(ultima_rodada="2026-10-05T08:00:00"))
        situacao, estado = m.sondar()
        assert situacao == "no_ar" and estado["ultima_execucao"]["inicio"] == "2026-10-05T08:00:00" and m.porta_aberta()
        _Painel.resposta = (401, {})
        assert m.sondar()[0] == "com_senha"
        _Painel.resposta = (200, {"qualquer": "coisa"})      # outro programa na mesma porta
        assert m.sondar()[0] == "outro_programa"
        _Painel.resposta = (404, {})
        assert m.sondar()[0] == "outro_programa"
        m._sonda["ate"] = 0.0
        assert m.painel_no_ar() is False
    finally:
        srv.shutdown()
        srv.server_close()
    assert m.sondar(timeout=1)[0] == "fora" and not m.porta_aberta()
