# -*- coding: utf-8 -*-
"""Respostas dadas pelo app do Instagram (lidas do Zernio pelo ig-intel) entrando nas conversas do SellFlux.

O 00s, com MRMOTOS_ZERNIO_RESPOSTAS=1, lê GET /api/inbox/respostas do ig-intel e grava cada resposta como linha de
"Equipe (app do Instagram)" na conversa sf_<id> certa, ligada pelo IGSID (a última parte do `from` do atendimento do
SellFlux, "ig_<conta>_<IGSID>", que é o participantId do Zernio). Sem duplicar o que o próprio SellFlux enviou (mesma
conversa, ±2 min e texto igual). Falha do ig-intel não derruba a leitura do SellFlux. Tudo inventado, sem rede."""

import csv
import glob
import io
import json
import os
import urllib.error
from datetime import date, datetime, timedelta, timezone

import pytest

import sintetico
from conftest import carregar

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sf = carregar(os.path.join(RAIZ, "scripts", "00s_sellflux.py"), "sellflux_leitor_zernio")
AGORA = datetime(2026, 10, 29, 17, 0, tzinfo=timezone.utc)   # 14h em Goiânia
T = lambda minutos: AGORA.replace(tzinfo=None) - timedelta(minutes=minutos)   # noqa: E731
IGSID = {101: "5551", 102: "5552", 103: "5553"}


def conversas():
    convs = sintetico.sellflux_conversas(AGORA.replace(tzinfo=None))
    for cid, igsid in IGSID.items():
        convs[cid]["ig_from"] = f"ig_17841400000000001_{igsid}"
    return convs


def falso_sf(convs=None):
    return sintetico.SellFluxFalso(convs or conversas(), erro=sf.ErroSellFlux)


def resposta(rid, igsid, minutos, texto="Temos sim, pode vir hoje", **kw):
    return dict({"id": rid, "igsid": igsid, "quando": T(minutos), "texto": texto}, **kw)


def calar(_mensagem):
    pass


def linhas_csv(base):
    linhas = []
    for caminho in sorted(glob.glob(os.path.join(base, "raw", "SellFlux_juntado_*.csv"))):
        with open(caminho, encoding="utf-8-sig", newline="") as f:
            linhas += list(csv.DictReader(f))
    return linhas


DO_SELLFLUX = "Temos sim, respondi pelo app"   # a conversa 103 já tem uma resposta do app vinda do SellFlux (device)


def do_app(linhas):
    """Linhas que vieram do Zernio (as de "Equipe (app do Instagram)" menos a que veio do próprio SellFlux)."""
    return [l for l in linhas if l["Autor"] == "Equipe (app do Instagram)" and l["Texto"] != DO_SELLFLUX]


def estado(base):
    with open(os.path.join(base, "dados", "sellflux_estado.json"), encoding="utf-8") as f:
        return json.load(f)


# ── Ligação Zernio ↔ SellFlux ──────────────────────────────────────────────────────────────────────────────────

def test_igsid_e_a_ultima_parte_do_from_do_atendimento():
    assert sf.igsid_do_chat("ig_17841400000000001_1234567890123456") == "1234567890123456"
    assert sf.igsid_do_chat("ig_1_2") == "2"
    for invalido in (None, "", "wa_5562999999999", "ig_123", "ig_1_2_3", "ig_1_abc"):
        assert sf.igsid_do_chat(invalido) is None


def test_resposta_do_app_entra_na_conversa_certa_como_equipe_do_app(tmp_path):
    base = str(tmp_path)
    ig = sintetico.IgIntelFalso([resposta("mid_a", "5552", 5, "Boa tarde! Ainda temos a moto")])
    assert sf.rodar(base, falso_sf(), agora=AGORA, avisar=calar, ig=ig) == sf.SAIDA_CSV
    linhas = linhas_csv(base)
    (app,) = do_app([l for l in linhas if l["Chat_ID"] == "sf_102"])
    cliente = next(l for l in linhas if l["Chat_ID"] == "sf_102" and l["Autor"] == "N/D")
    assert app["Texto"] == "Boa tarde! Ainda temos a moto"
    assert (app["Tipo"], app["Status"]) == ("chat", "Enviada")
    assert app["Criado em"] == "29-10-2026 13:55:00" == app["Enviado em"]
    assert (app["Chat"], app["Nº do Chat"]) == (cliente["Chat"], cliente["Nº do Chat"])   # mesmo nome da conversa
    assert set(app) == set(sf.COLUNAS)


def test_mapa_de_vendedores_da_nome_as_respostas_do_app(tmp_path):
    base = str(tmp_path)
    mapa = tmp_path / "mapa.json"
    mapa.write_text(json.dumps({"app": {"painel": "Marcelo - Análise"}}), encoding="utf-8")
    ig = sintetico.IgIntelFalso([resposta("mid_a", "5552", 5)])
    sf.rodar(base, falso_sf(), agora=AGORA, avisar=calar, ig=ig, mapa_caminho=str(mapa))
    assert any(l["Autor"] == "Marcelo - Análise" and l["Chat_ID"] == "sf_102" for l in linhas_csv(base))


def test_resposta_de_quem_nao_tem_conversa_no_sellflux_fica_de_fora(tmp_path):
    base = str(tmp_path)
    ig = sintetico.IgIntelFalso([resposta("mid_x", "9999", 5)])
    sf.rodar(base, falso_sf(), agora=AGORA, avisar=calar, ig=ig)
    assert do_app(linhas_csv(base)) == []
    assert estado(base)["zernio"]["sem_conversa"] == 1


def test_resposta_anterior_ao_atendimento_fica_de_fora(tmp_path):
    base = str(tmp_path)
    # A conversa 102 começou há 10 min; a resposta de 2 h atrás é de antes do SellFlux ver o cliente
    ig = sintetico.IgIntelFalso([resposta("mid_velha", "5552", 120)])
    sf.rodar(base, falso_sf(), agora=AGORA, avisar=calar, ig=ig)
    assert do_app(linhas_csv(base)) == []


def test_varias_conversas_do_mesmo_cliente_vai_para_a_aberta_na_hora_da_resposta(tmp_path):
    base = str(tmp_path)
    convs = conversas()
    convs[105] = {"lead": {"id": 5001, "name": "Ana Teste", "code": "AAAA0001"}, "attendance_id": 9005,
                  "criado": T(60), "ig_from": convs[101]["ig_from"],
                  "mensagens": [{"id": 51, "quando": T(60), "from": "client", "message": "Voltei"}]}
    ig = sintetico.IgIntelFalso([resposta("r_antes", "5551", 200, "primeira"), resposta("r_depois", "5551", 30, "segunda")])
    sf.rodar(base, falso_sf(convs), agora=AGORA, avisar=calar, ig=ig)
    por_texto = {l["Texto"]: l["Chat_ID"] for l in do_app(linhas_csv(base))}
    assert por_texto == {"primeira": "sf_101", "segunda": "sf_105"}


# ── Sem duplicar o que o SellFlux enviou ───────────────────────────────────────────────────────────────────────

def test_envio_do_proprio_sellflux_nao_entra_duas_vezes(tmp_path):
    base = str(tmp_path)
    # A conversa 101 tem a mensagem da equipe "Está sim! Quer ver hoje?" há 290 min; o Zernio vê o eco 40 s depois
    eco = dict(resposta("mid_eco", "5551", 290, "  está sim!   Quer ver hoje? "), quando=T(290) + timedelta(seconds=40))
    longe = resposta("mid_longe", "5551", 250, "Está sim! Quer ver hoje?")   # mesmo texto, 40 min depois: é outra
    ig = sintetico.IgIntelFalso([eco, longe])
    sf.rodar(base, falso_sf(), agora=AGORA, avisar=calar, ig=ig)
    app = do_app([l for l in linhas_csv(base) if l["Chat_ID"] == "sf_101"])
    assert [l["Criado em"] for l in app] == ["29-10-2026 09:50:00"]
    assert estado(base)["zernio"]["repetidas"] == 1


def test_eco_que_chega_numa_leitura_depois_tambem_nao_duplica(tmp_path):
    base = str(tmp_path)
    sf.rodar(base, falso_sf(), agora=AGORA, avisar=calar)   # com a chave ainda desligada
    # Na leitura seguinte o SellFlux não tem nada novo, mas o Zernio traz o eco da mensagem da IA (id 2)
    eco = dict(resposta("mid_eco_ia", "5551", 299, "Olá! Já vou te passar para um consultor."),
               quando=T(299) + timedelta(seconds=70))
    antes = len(linhas_csv(base))
    sf.rodar(base, falso_sf(), agora=AGORA + timedelta(minutes=10), avisar=calar, ig=sintetico.IgIntelFalso([eco]))
    assert len(linhas_csv(base)) == antes


def test_eco_de_midia_enviada_pelo_sellflux_nao_duplica(tmp_path):
    base = str(tmp_path)
    convs = conversas()
    convs[102]["mensagens"].append({"id": 22, "quando": T(8), "from": "team", "user_id": 7, "message": sintetico.SF_FOTO})
    eco = dict(resposta("mid_foto", "5552", 8, "", anexos=["image"]), quando=T(8) + timedelta(seconds=20))
    sf.rodar(base, falso_sf(convs), agora=AGORA, avisar=calar, ig=sintetico.IgIntelFalso([eco]))
    assert do_app(linhas_csv(base)) == []


# ── Incremental, atraso e falha ────────────────────────────────────────────────────────────────────────────────

def test_resposta_ja_gravada_nao_volta_e_a_leitura_seguinte_pede_so_desde_ontem(tmp_path):
    base = str(tmp_path)
    ig = sintetico.IgIntelFalso([resposta("mid_a", "5552", 5)])
    sf.rodar(base, falso_sf(), agora=AGORA, avisar=calar, ig=ig)
    assert ig.chamadas == [date(2026, 10, 22)]          # primeira leitura: 7 dias
    depois = AGORA + timedelta(minutes=10)
    assert sf.rodar(base, falso_sf(), agora=depois, avisar=calar, ig=ig) == sf.SAIDA_NADA
    assert ig.chamadas[-1] == date(2026, 10, 28)         # da leitura anterior menos 1 dia
    assert len(do_app(linhas_csv(base))) == 1


def test_primeira_carga_com_data_pede_as_respostas_desde_ela(tmp_path):
    ig = sintetico.IgIntelFalso([])
    sf.rodar(str(tmp_path), falso_sf(), agora=AGORA, desde=date(2026, 10, 25), avisar=calar, ig=ig)
    assert ig.chamadas == [date(2026, 10, 25)]


def test_resposta_de_menos_de_2_minutos_espera_a_proxima_leitura(tmp_path):
    base = str(tmp_path)
    ig = sintetico.IgIntelFalso([dict(resposta("mid_nova", "5552", 0), quando=T(1))])
    sf.rodar(base, falso_sf(), agora=AGORA, avisar=calar, ig=ig)
    assert do_app(linhas_csv(base)) == []
    assert sf.rodar(base, falso_sf(), agora=AGORA + timedelta(minutes=10), avisar=calar, ig=ig) == sf.SAIDA_CSV
    assert len(do_app(linhas_csv(base))) == 1


def test_so_a_resposta_do_app_ja_grava_csv_e_segura_a_ia_por_30_minutos(tmp_path):
    base = str(tmp_path)
    sf.rodar(base, falso_sf(), agora=AGORA, avisar=calar, ig=sintetico.IgIntelFalso([]))
    depois = AGORA + timedelta(minutes=10)
    ig = sintetico.IgIntelFalso([dict(resposta("mid_tarde", "5553", 0), quando=depois.replace(tzinfo=None) - timedelta(minutes=5))])
    assert sf.rodar(base, falso_sf(), agora=depois, avisar=calar, ig=ig) == sf.SAIDA_CSV
    conversa = estado(base)["conversas"]["103"]
    assert conversa["ia_liberada"] is False and conversa["ultima_msg_em"] == "2026-10-29T17:05:00Z"
    assert sf.rodar(base, falso_sf(), agora=depois + timedelta(minutes=31), avisar=calar,
                    ig=sintetico.IgIntelFalso([])) == sf.SAIDA_IA


def test_midia_do_app_vira_o_tipo_sem_link(tmp_path):
    base = str(tmp_path)
    ig = sintetico.IgIntelFalso([resposta("v", "5552", 5, "", anexos=["video"]), resposta("p", "5552", 4, "", anexos=["share"]),
                                 resposta("t", "5552", 3, "x" * 500, cortado=True)])
    sf.rodar(base, falso_sf(), agora=AGORA, avisar=calar, ig=ig)
    video, post, longo = do_app(linhas_csv(base))
    assert (video["Tipo"], video["Texto"], video["Link"]) == ("video", "", "")
    assert (post["Tipo"], post["Texto"]) == ("chat", "[post compartilhado]")
    assert longo["Texto"] == "x" * 500 + " [cortado]"


def test_falha_do_ig_intel_nao_derruba_a_leitura_do_sellflux(tmp_path):
    base = str(tmp_path)
    ig = sintetico.IgIntelFalso(erro=sf.ErroIgIntel("ig-intel respondeu HTTP 502"))
    avisos = []
    assert sf.rodar(base, falso_sf(), agora=AGORA, avisar=avisos.append, ig=ig) == sf.SAIDA_CSV
    assert len(linhas_csv(base)) == 11                      # o SellFlux entrou inteiro
    e = estado(base)
    assert e["zernio"]["ultima_falha"]["motivo"] == "ig-intel respondeu HTTP 502"
    assert "lido_em" not in e["zernio"]                     # a próxima leitura repete o período
    assert any("app do Instagram" in a for a in avisos)


def test_erro_inesperado_na_juncao_tambem_nao_derruba(tmp_path):
    ig = sintetico.IgIntelFalso(erro=ValueError("formato estranho"))
    assert sf.rodar(str(tmp_path), falso_sf(), agora=AGORA, avisar=calar, ig=ig) == sf.SAIDA_CSV


def test_estado_guarda_so_ids_horarios_e_assinaturas(tmp_path):
    base = str(tmp_path)
    ig = sintetico.IgIntelFalso([resposta("mid_a", "5552", 5, "Texto secreto da resposta")])
    sf.rodar(base, falso_sf(), agora=AGORA, avisar=calar, ig=ig)
    bruto = open(os.path.join(base, "dados", "sellflux_estado.json"), encoding="utf-8").read()
    for proibido in ("Texto secreto", "Está sim", "Ana Teste", "user_5552"):
        assert proibido not in bruto
    conversa = estado(base)["conversas"]["102"]
    assert conversa["ig"] == "5552" and conversa["ids_zernio"] == ["mid_a"]


def test_sem_ig_tudo_igual_a_antes(tmp_path):
    base = str(tmp_path)
    assert sf.rodar(base, falso_sf(), agora=AGORA, avisar=calar) == sf.SAIDA_CSV
    assert do_app(linhas_csv(base)) == []
    assert "zernio" not in estado(base)


# ── Chave e cliente do ig-intel ────────────────────────────────────────────────────────────────────────────────

def test_chave_desligada_por_padrao_e_ligada_com_1(monkeypatch):
    assert sf.respostas_ligadas() is False
    monkeypatch.setenv("MRMOTOS_ZERNIO_RESPOSTAS", "1")
    assert sf.respostas_ligadas() is True
    monkeypatch.setenv("MRMOTOS_ZERNIO_RESPOSTAS", "0")
    assert sf.respostas_ligadas() is False


class Resposta(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_cliente_pede_a_rota_com_o_token_de_leitura():
    pedidos = []

    def abrir(req, timeout):
        pedidos.append((req, timeout))
        return Resposta(json.dumps({"items": [], "source": "zernio"}).encode())

    cli = sf.ClienteIgIntel("igi_teste_123", api="http://127.0.0.1:8787/api", abrir=abrir)
    assert cli.respostas(date(2026, 10, 28)) == {"items": [], "source": "zernio"}
    req, timeout = pedidos[0]
    assert req.full_url == "http://127.0.0.1:8787/api/inbox/respostas?desde=2026-10-28"
    assert req.get_header("Authorization") == "Bearer igi_teste_123"
    assert timeout >= 300


def test_cliente_sem_token_ou_com_erro_avisa_sem_mostrar_o_token():
    with pytest.raises(sf.ErroIgIntel, match="MRMOTOS_IGINTEL_TOKEN_PAINEL"):
        sf.ClienteIgIntel(None).respostas(date(2026, 10, 28))

    def recusa(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized igi_teste_123", {}, io.BytesIO(b""))

    with pytest.raises(sf.ErroIgIntel) as erro:
        sf.ClienteIgIntel("igi_teste_123", abrir=recusa).respostas(date(2026, 10, 28))
    assert "401" in str(erro.value) and "igi_teste_123" not in str(erro.value)

    def fora(req, timeout):
        raise urllib.error.URLError("conexão recusada")

    with pytest.raises(sf.ErroIgIntel, match="fora do ar"):
        sf.ClienteIgIntel("igi_x", abrir=fora).respostas(date(2026, 10, 28))


def test_cliente_recusa_resposta_fora_do_formato():
    for corpo in ({"itens": []}, {"items": [{"id": "x"}]}, []):
        abrir = lambda req, timeout, c=corpo: Resposta(json.dumps(c).encode())   # noqa: E731
        with pytest.raises(sf.ErroIgIntel, match="formato"):
            sf.ClienteIgIntel("igi_x", abrir=abrir).respostas(date(2026, 10, 28))


def test_estado_antigo_sem_igsid_e_completado_uma_vez_por_dia(tmp_path):
    base = str(tmp_path)
    convs = conversas()
    convs[102]["status"] = 3                                   # atendimento fechado: some da lista de abertos
    convs[102]["criado"] = T(60 * 24 * 5)                      # e aberto antes da janela da leitura seguinte
    sf.rodar(base, falso_sf(convs), agora=AGORA, avisar=calar)  # leitura de antes desta versão: sem IGSID
    assert "ig" not in estado(base)["conversas"]["102"]
    depois = AGORA + timedelta(days=3)
    resposta_tarde = dict(resposta("mid_t", "5552", 0), quando=depois.replace(tzinfo=None) - timedelta(minutes=5))
    falso = falso_sf(convs)
    sf.rodar(base, falso, agora=depois, avisar=calar, ig=sintetico.IgIntelFalso([resposta_tarde]))
    assert [l["Chat_ID"] for l in do_app(linhas_csv(base))] == ["sf_102"]
    janela = [a for f, a in falso.chamadas if f == "chatList" and a.get("start_date") == "2026-10-02"]
    assert len(janela) >= 1
    falso.chamadas.clear()
    sf.rodar(base, falso, agora=depois + timedelta(minutes=10), avisar=calar, ig=sintetico.IgIntelFalso([]))
    assert not [a for f, a in falso.chamadas if f == "chatList" and a.get("start_date") == "2026-10-02"]
