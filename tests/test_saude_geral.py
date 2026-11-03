# -*- coding: utf-8 -*-
"""Tela de Saúde (spec 016, item 1): estado de cada fonte, limpeza do que vem de fora, fontes do Painel, consulta aos
outros sistemas e as rotas GET /api/saude/geral e POST /api/saude/backup. Só dados inventados."""

import http.client
import json
import os
import secrets
import threading
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import contrato
from conftest import carregar
from test_servidor import pedir, servidor  # noqa: F401 (fixture)

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLACA, TELEFONE = "TST1A23", "(62) 99999-0000"
AGORA = datetime(2026, 11, 3, 12, 0).astimezone()


@pytest.fixture
def sg():
    modulo = carregar(os.path.join(RAIZ, "saude_geral.py"), "saude_geral_teste")
    yield modulo
    modulo.esquecer()


def h(horas):
    """Instante `horas` antes de AGORA, em texto ISO."""
    return (AGORA - timedelta(hours=horas)).isoformat(timespec="seconds")


# ── estado ───────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("fonte,esperado", [
    ({"ultimo_ok": h(1), "ultimo_erro": None, "mensagem": None, "prazo_horas": 3}, "verde"),
    ({"ultimo_ok": h(4), "ultimo_erro": None, "mensagem": None, "prazo_horas": 3}, "amarelo"),     # passou do prazo
    ({"ultimo_ok": None, "ultimo_erro": None, "mensagem": None, "prazo_horas": 3}, "amarelo"),     # nunca deu certo
    ({"ultimo_ok": h(2), "ultimo_erro": h(1), "mensagem": None, "prazo_horas": 3}, "vermelho"),    # erro depois do ok
    ({"ultimo_ok": h(1), "ultimo_erro": h(2), "mensagem": None, "prazo_horas": 3}, "verde"),       # voltou a dar certo
    ({"ultimo_ok": None, "ultimo_erro": h(5), "mensagem": "x", "prazo_horas": None}, "vermelho"),
    ({"ultimo_ok": h(1), "ultimo_erro": None, "mensagem": "aviso", "prazo_horas": 3}, "amarelo"),
    ({"ultimo_ok": h(100), "ultimo_erro": None, "mensagem": None, "prazo_horas": None}, "verde"),  # sem prazo
    # fusos diferentes (IG Intel em UTC com Z, Dossiê sem fuso = hora deste PC) comparam certo
    ({"ultimo_ok": (AGORA - timedelta(hours=1)).astimezone().replace(tzinfo=None).isoformat(),
      "ultimo_erro": (AGORA - timedelta(minutes=90)).astimezone(tz=None).strftime("%Y-%m-%dT%H:%M:%S%z"),
      "mensagem": None, "prazo_horas": 3}, "verde"),
])
def test_estado_de_cada_fonte(sg, fonte, esperado):
    assert sg.estado(fonte, AGORA) == esperado


def test_instante_aceita_z_fuso_e_hora_local(sg):
    assert sg.instante("2026-11-03T15:00:00Z") == sg.instante("2026-11-03T12:00:00-03:00")
    assert sg.instante("2026-11-03T12:00:00").tzinfo is not None
    assert sg.instante("ontem") is None and sg.instante(None) is None and sg.instante("1" * 50) is None


# ── limpeza ──────────────────────────────────────────────────────────────────

def test_limpar_deixa_so_o_formato_comum_e_tira_dado_pessoal(sg):
    doc = {"sistema": "dossie", "versao": 1, "gerado_em": "2026-11-03T10:00:00", "placa": PLACA, "fontes": [
        {"fonte": "rodada", "ultimo_ok": "2026-11-03T09:00:00", "ultimo_erro": None, "mensagem": None, "prazo_horas": 3,
         "detalhe": f"moto {PLACA}"},
        {"fonte": "revendamais", "ultimo_ok": None, "ultimo_erro": "2026-11-03T09:00:00",
         "mensagem": f"falhou na moto {PLACA}", "prazo_horas": True},
        {"fonte": "fila", "ultimo_ok": "amanhã", "ultimo_erro": None, "mensagem": f"ligar para {TELEFONE}", "prazo_horas": -1},
        {"fonte": "Nome Estranho; DROP", "ultimo_ok": None, "ultimo_erro": None, "mensagem": None, "prazo_horas": 1},
        {"fonte": "laudos", "ultimo_ok": None, "ultimo_erro": None, "mensagem": "avisar fulano@exemplo.com", "prazo_horas": 1},
        "lixo",
    ]}
    limpo = sg.limpar(doc, "dossie")
    assert contrato.validar(limpo, contrato.carregar("saude.v1.json")) == []
    assert [f["fonte"] for f in limpo["fontes"]] == ["rodada", "revendamais", "fila", "laudos"]
    revenda, fila, laudos = limpo["fontes"][1:]
    assert revenda["mensagem"] == "mensagem omitida" and revenda["prazo_horas"] is None
    assert fila["mensagem"] == "mensagem omitida" and fila["ultimo_ok"] is None and fila["prazo_horas"] is None
    assert laudos["mensagem"] == "mensagem omitida"
    texto = json.dumps(limpo)
    assert PLACA not in texto and "99999" not in texto and "exemplo.com" not in texto


@pytest.mark.parametrize("doc", [None, [], {"sistema": "dossie", "versao": 2, "fontes": []},
                                 {"sistema": "ig-intel", "versao": 1, "fontes": []},
                                 {"sistema": "dossie", "versao": 1, "fontes": "nada"}])
def test_limpar_recusa_o_que_nao_e_saude_do_sistema_esperado(sg, doc):
    with pytest.raises(ValueError):
        sg.limpar(doc, "dossie")


def test_mensagem_longa_e_cortada(sg):
    assert len(sg.fonte("x", mensagem="a" * 500)["mensagem"]) == sg.MENSAGEM_MAX


# ── fontes do painel ─────────────────────────────────────────────────────────

def _gravar(pasta, nome, dados):
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / nome).write_text(json.dumps(dados), encoding="utf-8")


def test_fontes_do_painel_sem_nada_gravado(sg, tmp_path):
    doc = sg.fontes_painel(str(tmp_path), meta={}, chatguru_ligado=True, sellflux_ligado=False)
    assert contrato.validar(doc, contrato.carregar("saude.v1.json")) == []
    fontes = {f["fonte"]: f for f in doc["fontes"]}
    assert set(fontes) == {"rodada", "chatguru", "estoque_dossie"}
    assert all(sg.estado(f) == "amarelo" for f in fontes.values())


def test_fontes_do_painel_com_horarios_e_sem_o_motivo_das_falhas(sg, tmp_path):
    agora = datetime.now()
    recente = (agora - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%S")
    _gravar(tmp_path, "atualizacao_etapas.json", {"concluido_em": recente, "etapas": {"painel": "ok", "ia": "parcial"},
                                                  "avisos": [f"aviso com {PLACA}"]})
    utc = (agora - timedelta(minutes=5)).astimezone().isoformat()
    _gravar(tmp_path, "sellflux_estado.json", {
        "versao": 1, "varredura_em": (agora - timedelta(minutes=20)).astimezone().isoformat(),
        "ultima_falha": {"em": utc, "motivo": f"cliente {TELEFONE} recusou"},
        "conversas": {"123": {"lead_id": "L1", "ig": "conta_inventada"}},
        "zernio": {"lido_em": utc, "ultima_falha": None, "respostas": 2}})
    sg.marcar("estoque_dossie", ok=True)
    doc = sg.fontes_painel(str(tmp_path), meta={"chatguru_ate": recente}, chatguru_ligado=False, sellflux_ligado=True)
    assert contrato.validar(doc, contrato.carregar("saude.v1.json")) == []
    estados = {f["fonte"]: sg.estado(f) for f in doc["fontes"]}
    assert estados == {"rodada": "verde", "classificacao_ia": "amarelo", "sellflux": "vermelho",
                       "respostas_zernio": "verde", "estoque_dossie": "verde"}   # ChatGuru desligado: fora da lista
    texto = json.dumps(doc)
    assert PLACA not in texto and "99999" not in texto and "conta_inventada" not in texto and "L1" not in texto


def test_rodada_que_nao_montou_o_painel_e_vermelha(sg, tmp_path):
    _gravar(tmp_path, "atualizacao_etapas.json", {"concluido_em": "2026-11-03T10:00:00", "etapas": {"painel": "falhou"}})
    rodada = sg.fontes_painel(str(tmp_path), chatguru_ligado=False)["fontes"][0]
    assert rodada["fonte"] == "rodada" and sg.estado(rodada) == "vermelho"


def test_backup_sem_aviso_e_amarelo_e_o_aviso_guardado_vale(sg, tmp_path):
    sem = sg.fontes_backup(str(tmp_path))
    assert [sg.estado(f) for f in sem["fontes"]] == ["amarelo"]
    sg.gravar_backup({"sistema": "backup", "versao": 1, "gerado_em": "2026-11-03T23:10:00", "fontes": [
        {"fonte": "diario", "ultimo_ok": datetime.now().astimezone().isoformat(), "ultimo_erro": None,
         "mensagem": None, "prazo_horas": 26}]}, str(tmp_path))
    com = sg.fontes_backup(str(tmp_path))
    assert [(f["fonte"], sg.estado(f)) for f in com["fontes"]] == [("diario", "verde")]
    with pytest.raises(ValueError):
        sg.gravar_backup({"sistema": "dossie", "versao": 1, "fontes": []}, str(tmp_path))


def test_token_confere(sg):
    assert sg.token_confere("Bearer abc123", "abc123")
    assert not sg.token_confere("Bearer abc124", "abc123")
    assert not sg.token_confere("abc123", "abc123") and not sg.token_confere(None, "abc123")
    assert not sg.token_confere("Bearer ", "") and not sg.token_confere("Bearer x", None)


# ── consulta aos outros sistemas ─────────────────────────────────────────────

@pytest.fixture
def dossie_falso():
    """Um Dossiê de mentira que responde /api/saude; `estado["fora"]` derruba o servidor de verdade."""
    estado = {"corpo": {"sistema": "dossie", "versao": 1, "gerado_em": "2026-11-03T10:00:00", "fontes": [
        {"fonte": "rodada", "ultimo_ok": datetime.now().isoformat(timespec="seconds"), "ultimo_erro": None,
         "mensagem": None, "prazo_horas": 3}]}, "codigo": 200}

    class Rota(BaseHTTPRequestHandler):
        def do_GET(self):
            corpo = json.dumps(estado["corpo"]).encode() if isinstance(estado["corpo"], dict) else estado["corpo"]
            self.send_response(estado["codigo"] if self.path == "/api/saude" else 404)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

        def log_message(self, *_):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Rota)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    estado["url"] = f"http://127.0.0.1:{srv.server_address[1]}"
    estado["servidor"] = srv
    yield estado
    srv.shutdown()


def test_sistema_fora_do_ar_fica_vermelho_e_volta_ao_verde(sg, dossie_falso):
    url = dossie_falso["url"]

    def consultas():
        return {"dossie": lambda: sg.consultar_dossie(url, tempo=1)}

    no_ar = sg.geral(consultas(), [])
    dossie, = no_ar["sistemas"]
    assert (dossie["estado"], dossie["aviso"], dossie["falhou_em"]) == ("verde", None, None)
    assert dossie["fontes"][0]["nome"] == "Rodada do Dossiê"

    dossie_falso["servidor"].shutdown()
    dossie_falso["servidor"].server_close()
    fora = sg.geral(consultas(), [])
    dossie, = fora["sistemas"]
    assert dossie["estado"] == "vermelho" and fora["estado"] == "vermelho"
    assert dossie["aviso"].startswith("não consegui consultar às ")
    assert [f["fonte"] for f in dossie["fontes"]] == ["rodada"]      # a última leitura boa continua na tela
    assert dossie["consultado_em"] is not None


@pytest.mark.parametrize("codigo,corpo", [(500, {"detail": "erro"}), (200, b"nao e json"), (200, "grande"),
                                          (200, {"sistema": "dossie", "versao": 9, "fontes": []})],
                         ids=["http-500", "nao-json", "grande-demais", "outra-versao"])
def test_resposta_ruim_vira_aviso_sem_o_texto_do_erro(sg, dossie_falso, codigo, corpo):
    dossie_falso.update(codigo=codigo, corpo=b"{" + b" " * 70000 + b"}" if corpo == "grande" else corpo)
    dossie, = sg.geral({"dossie": lambda: sg.consultar_dossie(dossie_falso["url"], tempo=2)}, [])["sistemas"]
    assert dossie["estado"] == "vermelho" and dossie["aviso"].startswith("não consegui consultar às ")


def test_ig_intel_sem_token_nem_tenta(sg):
    chamado = []

    def nao_chamar(*a, **k):
        chamado.append(1)
        raise AssertionError("não devia consultar")

    sg._ler_url = nao_chamar
    ig, = sg.geral({"ig-intel": lambda: sg.consultar_ig("http://127.0.0.1:1/api", None)}, [])["sistemas"]
    assert ig["aviso"] == "sem o token de leitura do Painel no IG Intel" and not chamado


def test_ig_intel_recebe_o_token_e_o_site_diz_quando_publicou(sg):
    pedidos, limites = [], {}

    def ler(url, cabecalhos=None, tempo=3, limite=None):
        pedidos.append((url, cabecalhos))
        limites[url] = limite
        if url.endswith("/saude"):
            return {"sistema": "ig-intel", "versao": 1, "gerado_em": "2026-11-03T13:00:00Z", "fontes": [
                {"fonte": "agendador", "ultimo_ok": "2026-11-03T13:00:00Z", "ultimo_erro": None, "mensagem": None,
                 "prazo_horas": None}]}
        return {"loja": {}, "total": 1, "atualizadoEm": "2026-11-01T17:08:31.396Z", "motos": [{"placa": PLACA}]}

    sg._ler_url = ler
    resultado = sg.geral({"ig-intel": lambda: sg.consultar_ig("http://127.0.0.1:8787/api", "tok-teste"),
                          "site": sg.consultar_site}, [])
    ig, site = resultado["sistemas"]
    assert pedidos[0] == ("http://127.0.0.1:8787/api/saude", {"Authorization": "Bearer tok-teste"})
    # o estoque.json do site tem todas as motos (passa de 64 KB): não pode cair no teto das respostas de saúde
    assert limites[sg.URL_SITE] == sg.SITE_MAX > 1024 * 1024
    assert ig["estado"] == "verde" and ig["fontes"][0]["nome"] == "Agendador"
    assert [(f["fonte"], f["estado"]) for f in site["fontes"]] == [("responde", "verde"), ("estoque_publicado", "verde")]
    texto = json.dumps(resultado)
    assert PLACA not in texto and "tok-teste" not in texto


def test_consulta_geral_vale_alguns_segundos_para_todos(sg):
    chamadas = []
    for _ in range(3):
        sg.geral_guardado(lambda: chamadas.append(1) or {"ok": True})
    assert len(chamadas) == 1


# ── rotas do servidor ────────────────────────────────────────────────────────

@pytest.fixture
def rotas(servidor, monkeypatch):  # noqa: F811
    srv_mod, porta, dados = servidor
    sg = srv_mod.saude_geral
    sg.esquecer()
    monkeypatch.setattr(srv_mod, "DADOS_DIR", str(dados))

    def fora(*a, **k):
        raise OSError("sem rede no teste")

    for nome in ("consultar_dossie", "consultar_ig", "consultar_site"):
        monkeypatch.setattr(sg, nome, fora)
    yield srv_mod, porta, dados
    sg.esquecer()


def postar_backup(porta, corpo, token=None, cabecalhos=None):
    con = http.client.HTTPConnection("127.0.0.1", porta, timeout=10)
    cab = dict({"Content-Type": "application/json"}, **(cabecalhos or {}))
    if token:
        cab["Authorization"] = f"Bearer {token}"
    con.request("POST", "/api/saude/backup", body=json.dumps(corpo).encode(), headers=cab)
    r = con.getresponse()
    return r.status, json.loads(r.read() or b"{}")


def test_saude_geral_so_para_o_gerente(rotas):
    srv_mod, porta, _ = rotas
    assert pedir(porta, "GET", "/api/saude/geral")[0] == 401
    assert pedir(porta, "GET", "/api/saude/geral", "beto")[0] == 403
    status, _, r = pedir(porta, "GET", "/api/saude/geral", "ana")
    assert status == 200
    assert [s["sistema"] for s in r["sistemas"]] == ["painel", "backup", "dossie", "ig-intel", "site"]
    assert r["estado"] == "vermelho"     # sem rede no teste: os três de fora não responderam
    assert all(s["aviso"].startswith("não consegui consultar às ") for s in r["sistemas"][2:])
    erros = []
    contrato._proibidos(r, contrato.carregar("saude.v1.json")["x-proibidos"], "$", erros)
    assert erros == []


_HA_1H = (datetime.now() - timedelta(hours=1)).isoformat(timespec="seconds")
BACKUP = {"sistema": "backup", "versao": 1, "gerado_em": _HA_1H, "fontes": [
    {"fonte": "diario", "ultimo_ok": _HA_1H, "ultimo_erro": None, "mensagem": None, "prazo_horas": 26},
    {"fonte": "midia_semanal", "ultimo_ok": None, "ultimo_erro": _HA_1H, "mensagem": f"falhou em {PLACA}", "prazo_horas": 170}]}


def test_backup_avisa_o_painel_so_com_o_token(rotas, monkeypatch):
    srv_mod, porta, dados = rotas
    assert postar_backup(porta, BACKUP)[0] == 503                       # token ainda não criado pelo dono
    token = secrets.token_hex(16)
    monkeypatch.setenv("MRMOTOS_SAUDE_TOKEN", token)
    assert postar_backup(porta, BACKUP)[0] == 401
    assert postar_backup(porta, BACKUP, token[:-1] + "x")[0] == 401
    assert postar_backup(porta, {"sistema": "dossie", "versao": 1, "fontes": []}, token)[0] == 400
    assert not (dados / "saude_backup.json").exists()
    assert postar_backup(porta, BACKUP, token) == (200, {"ok": True})
    guardado = (dados / "saude_backup.json").read_text(encoding="utf-8")
    assert PLACA not in guardado and token not in guardado
    srv_mod.saude_geral.esquecer()
    _, _, r = pedir(porta, "GET", "/api/saude/geral", "ana")
    backup = next(s for s in r["sistemas"] if s["sistema"] == "backup")
    assert [(f["nome"], f["estado"]) for f in backup["fontes"]] == [("Cópia diária", "verde"), ("Fotos e vídeos das motos (semanal)", "vermelho")]
    assert backup["fontes"][1]["mensagem"] == "mensagem omitida"


@pytest.mark.parametrize("cabecalhos", [{"X-Forwarded-For": "100.64.0.9"}, {"Cf-Connecting-Ip": "203.0.113.5"},
                                        {"Cf-Access-Jwt-Assertion": "x.y.z"}, {"Host": "painel.veredus.com.br"},
                                        {"Tailscale-User-Login": "alguem@exemplo.com"}])
def test_backup_so_deste_computador_direto_na_porta(rotas, monkeypatch, cabecalhos):
    _, porta, dados = rotas
    token = secrets.token_hex(16)
    monkeypatch.setenv("MRMOTOS_SAUDE_TOKEN", token)
    assert postar_backup(porta, BACKUP, token, cabecalhos)[0] == 403
    assert not (dados / "saude_backup.json").exists()
