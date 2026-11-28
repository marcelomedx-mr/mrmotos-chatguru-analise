# -*- coding: utf-8 -*-
"""Spec 019, frente F (segurança e LGPD no servidor), com dados inventados:

- auditoria de leitura sem dado pessoal no registros_log.jsonl: abrir a conversa (/api/conversa/ID) grava só o id opaco
  (ou um hash, se o id não é de uma conversa do painel), exportar a fila grava "exportou N linhas", e o login (certo ou
  errado) grava o IP;
- login sem vendedor e sem ser gerente deixa de receber as conversas da loja (só os números do time);
- cabeçalho Server sem versão; o POST /api/login confere a origem do pedido.
"""

import json
import re

import pytest

from test_servidor import pedir, servidor  # noqa: F401  (fixture reaproveitada)
from test_seguranca_painel import mudar_usuarios, novo_login

CONTEUDO = {"meta": {"total_conversas": 2, "data_referencia_iso": "2026-11-06T10:00"},
            "templates_retomada": ["modelo com Cliente B"], "estoque": {"itens": [{"nome": "Moto Teste"}]},
            "conversas": [
                {"id": "meu", "vendedor_principal": "Beto Vendedor", "vendedores": ["Beto Vendedor"], "nome": "Cliente B",
                 "funil": "proposta", "primeira_msg_iso": "2026-11-05T09:00"},
                {"id": "outro", "vendedor_principal": "Ana", "vendedores": ["Ana"], "nome": "Segredo A",
                 "funil": "sondagem", "primeira_msg_iso": "2026-10-01T09:00"}]}


@pytest.fixture
def loja(servidor, tmp_path, monkeypatch):  # noqa: F811
    m, porta, dados = servidor
    dash = tmp_path / "dashboard"
    dash.mkdir()
    monkeypatch.setattr(m, "DASHBOARD_DIR", str(dash))
    (dash / "data.js").write_text("const DASHBOARD_DATA = " + json.dumps(CONTEUDO) + ";", encoding="utf-8")
    (dash / "mensagens.js").write_text('window.MENSAGENS = {"outro": [["", "", "", "Segredo A disse algo", 0, 0]],'
                                       ' "meu": [["", "", "", "texto do Cliente B", 0, 0]]};', encoding="utf-8")
    (dash / "index.html").write_text("<!doctype html>painel", encoding="utf-8")
    (dash / "rascunho.html").write_text("<!doctype html>rascunho esquecido", encoding="utf-8")
    novo_login(m, "carla")                                     # sem vendedor e sem ser gerente
    return m, porta, dados


def _registros(dados):
    caminho = dados / "registros_log.jsonl"
    if not caminho.exists():
        return []
    return [json.loads(l) for l in caminho.read_text(encoding="utf-8").splitlines() if l.strip()]


def _objeto(corpo):
    texto = corpo.decode("utf-8")
    return json.loads(texto[texto.index("{"):texto.rstrip().rstrip(";").rindex("}") + 1])


# ── cabeçalho Server ─────────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("caminho, usuario", [("/login.html", None), ("/api/eu", "ana"), ("/nao-existe", "ana")])
def test_cabecalho_server_sem_versao(loja, caminho, usuario):
    _, porta, _ = loja
    _, cab, _ = pedir(porta, "GET", caminho, usuario)
    servidor_ = cab.get("Server", "")
    assert "Python" not in servidor_ and "SimpleHTTP" not in servidor_ and not re.search(r"\d", servidor_), servidor_


# ── origem do POST /api/login ────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("extra", [{"Origin": "http://outro-site.example"}, {"Origin": "null"},
                                   {"Sec-Fetch-Site": "cross-site", "Origin": "http://outro-site.example"},
                                   {"Sec-Fetch-Site": "same-site"}])
def test_login_de_outro_site_e_recusado(loja, extra):
    _, porta, dados = loja
    status, cab, corpo = pedir(porta, "POST", "/api/login", None, {"usuario": "ana", "senha": "senha-segura-123"},
                               extra=extra)
    assert status == 403 and "Set-Cookie" not in cab
    assert "outro site" in corpo["erro"]


def test_login_da_propria_pagina_entra(loja):
    _, porta, _ = loja
    host = f"127.0.0.1:{porta}"
    for extra in ({}, {"Origin": f"http://{host}"}, {"Sec-Fetch-Site": "same-origin", "Origin": f"http://{host}"},
                  {"Origin": "https://painel.exemplo.ts.net", "X-Forwarded-Host": "painel.exemplo.ts.net"}):
        status, cab, _ = pedir(porta, "POST", "/api/login", None, {"usuario": "ana", "senha": "senha-segura-123"},
                               extra=extra)
        assert status == 200 and "mrmotos_sessao=" in cab.get("Set-Cookie", ""), extra


# ── auditoria do login (certo e errado, com IP) ──────────────────────────────────────────────────────────────────

def test_login_certo_e_errado_vao_para_a_auditoria_com_o_ip(loja):
    _, porta, dados = loja
    assert pedir(porta, "POST", "/api/login", None, {"usuario": "ana", "senha": "senha-segura-123"})[0] == 200
    assert pedir(porta, "POST", "/api/login", None, {"usuario": "ana", "senha": "errada-mas-longa"})[0] == 401
    assert pedir(porta, "POST", "/api/login", None, {"usuario": "minha-senha-123", "senha": "x" * 12})[0] == 401
    logins = [r for r in _registros(dados) if r["tipo"] == "login"]
    assert [r["depois"]["ok"] for r in logins] == [True, False, False]
    assert all(r["depois"]["ip"] == "127.0.0.1" for r in logins)
    assert logins[0]["por"] == "ana" and logins[1]["por"] == "ana"
    # nome que não existe pode ser uma senha digitada no campo errado: não vai para o registro
    assert logins[2]["por"] is None and logins[2]["depois"]["usuario_existe"] is False
    assert "minha-senha-123" not in json.dumps(logins)
    assert "senha" not in json.dumps([r["depois"] for r in logins]).replace("usuario_existe", "")


def test_login_pelo_tailscale_grava_o_aparelho(loja):
    _, porta, dados = loja
    pedir(porta, "POST", "/api/login", None, {"usuario": "ana", "senha": "senha-segura-123"},
          extra={"X-Forwarded-For": "100.64.0.9"})
    assert [r["depois"]["ip"] for r in _registros(dados) if r["tipo"] == "login"] == ["tailscale:100.64.0.9"]


# ── auditoria da leitura da conversa ─────────────────────────────────────────────────────────────────────────────

def test_abrir_a_conversa_grava_so_o_id_opaco(loja):
    _, porta, dados = loja
    assert pedir(porta, "GET", "/api/conversa/outro", "ana")[0] == 200
    assert pedir(porta, "GET", "/api/conversa/outro", "ana")[0] == 200     # reaberta logo depois: uma linha só
    assert pedir(porta, "GET", "/api/conversa/meu", "beto")[0] == 200
    lidas = [r for r in _registros(dados) if r["tipo"] == "conversa_aberta"]
    assert [(r["id"], r["por"]) for r in lidas] == [("outro", "ana"), ("meu", "beto")]
    texto = json.dumps(lidas, ensure_ascii=False)
    assert "Segredo A" not in texto and "Cliente B" not in texto
    assert lidas[0]["depois"] == {"mensagens": 1}


def test_conversa_negada_e_id_desconhecido_vao_so_com_hash(loja):
    _, porta, dados = loja
    assert pedir(porta, "GET", "/api/conversa/outro", "beto")[0] == 403      # fora da carteira
    assert pedir(porta, "GET", "/api/conversa/5562999990000", "ana")[0] == 200   # id que não é do painel
    linhas = _registros(dados)
    negada = [r for r in linhas if r["tipo"] == "conversa_negada"]
    assert [(r["id"], r["por"]) for r in negada] == [("outro", "beto")]
    desconhecida = [r for r in linhas if r["tipo"] == "conversa_aberta"]
    assert len(desconhecida) == 1 and desconhecida[0]["id"] is None
    assert re.fullmatch(r"[0-9a-f]{16}", desconhecida[0]["depois"]["id_hash"])
    assert "5562999990000" not in json.dumps(linhas)


def test_id_desconhecido_com_a_chave_vai_como_hmac(loja, tmp_path, monkeypatch):
    import hashlib
    import hmac
    m, porta, dados = loja
    chave = tmp_path / "chave_telefones.bin"
    chave.write_bytes(b"k" * 32)
    monkeypatch.setattr(m.vendas_rm, "CHAVE_PATH", str(chave))
    assert pedir(porta, "GET", "/api/conversa/5562999990000", "ana")[0] == 200
    [linha] = [r for r in _registros(dados) if r["tipo"] == "conversa_aberta"]
    assert linha["depois"]["id_hash"] == hmac.new(b"k" * 32, b"5562999990000", hashlib.sha256).hexdigest()[:16]


# Revisão adversarial da 019 (achado 8): cada id inventado em /api/conversa gravava uma linha, sem teto. Agora, por login e
# minuto, no máximo SUSPEITAS_POR_MINUTO leituras negadas ou de id fora do painel viram linha; das de id fora do painel,
# só uma amostra (AMOSTRA_FORA_DO_PAINEL). As demais são só contadas e saem numa linha "leituras_poupadas" quando o
# minuto vira. A memória das leituras repetidas tem teto de verdade (as mais antigas saem).
def test_leituras_suspeitas_tem_teto_por_login(loja, monkeypatch):
    m, porta, dados = loja
    monkeypatch.setattr(m, "SUSPEITAS_POR_MINUTO", 3)
    monkeypatch.setattr(m, "AMOSTRA_FORA_DO_PAINEL", 2)
    for i in range(10):                                                   # ids inventados: negados para a carteira
        assert pedir(porta, "GET", f"/api/conversa/inventado{i}", "beto")[0] == 403
    assert pedir(porta, "GET", "/api/conversa/outro", "beto")[0] == 403    # do painel, fora da carteira: ainda cabe
    assert pedir(porta, "GET", "/api/conversa/meu", "beto")[0] == 200      # leitura normal não tem teto
    for i in range(5):                                                    # outro login, outra conta
        assert pedir(porta, "GET", f"/api/conversa/outro{i}x", "ana")[0] == 200
    linhas = _registros(dados)
    negadas = [r for r in linhas if r["tipo"] == "conversa_negada"]
    assert [r["id"] for r in negadas] == [None, None, "outro"]            # 2 de amostra (com hash) + a do painel
    assert len([r for r in linhas if r["tipo"] == "conversa_aberta" and r["por"] == "ana"]) == 2
    assert [r["id"] for r in linhas if r["tipo"] == "conversa_aberta" and r["por"] == "beto"] == ["meu"]
    assert not [r for r in linhas if r["tipo"] == "leituras_poupadas"]
    # passado o minuto, a próxima leitura do login leva o total do que não virou linha
    m._suspeitas["beto"]["inicio"] -= 61
    assert pedir(porta, "GET", "/api/conversa/inventado99", "beto")[0] == 403
    [resumo] = [r for r in _registros(dados) if r["tipo"] == "leituras_poupadas"]
    assert resumo["por"] == "beto" and resumo["id"] is None and resumo["depois"] == {"poupadas": 8, "janela_s": 60}
    assert "inventado" not in json.dumps(_registros(dados))


def test_memoria_das_leituras_tem_teto(loja, monkeypatch):
    m, _, _ = loja
    monkeypatch.setattr(m, "LEITURAS_MAX", 5)
    for i in range(20):
        m.auditar_leitura("conversa_aberta", f"c{i}", "ana", True, {})
    assert len(m._leituras) == 5
    assert ("conversa_aberta", "ana", "c0") not in m._leituras and ("conversa_aberta", "ana", "c19") in m._leituras


# ── exportar a fila ──────────────────────────────────────────────────────────────────────────────────────────────

def test_exportar_a_fila_fica_registrado(loja):
    _, porta, dados = loja
    status, _, corpo = pedir(porta, "POST", "/api/registro/exportou", "beto", {"tela": "fila", "linhas": 42, "formato": "csv"})
    assert status == 200 and corpo == {"ok": True}
    linha = [r for r in _registros(dados) if r["tipo"] == "exportou"]
    assert len(linha) == 1 and linha[0]["por"] == "beto" and linha[0]["id"] is None
    assert linha[0]["depois"] == {"tela": "fila", "linhas": 42, "formato": "csv"}


@pytest.mark.parametrize("corpo", [{"tela": "fila", "linhas": -1}, {"tela": "fila", "linhas": "42"},
                                   {"tela": "fila", "linhas": True}, {"tela": "<script>", "linhas": 3},
                                   {"tela": "fila", "linhas": 3, "formato": "pdf"}, {"linhas": 3},
                                   {"tela": "fila", "linhas": 1_000_001}])
def test_exportou_valida_o_pedido(loja, corpo):
    _, porta, dados = loja
    assert pedir(porta, "POST", "/api/registro/exportou", "beto", corpo)[0] == 400
    assert not [r for r in _registros(dados) if r["tipo"] == "exportou"]


def test_exportou_exige_login_e_json(loja):
    _, porta, _ = loja
    assert pedir(porta, "POST", "/api/registro/exportou", None, {"tela": "fila", "linhas": 1})[0] == 401
    assert pedir(porta, "POST", "/api/registro/exportou", "ana", {"tela": "fila", "linhas": 1}, tipo="text/plain")[0] == 415


# ── login sem vendedor e sem ser gerente: só os números do time ──────────────────────────────────────────────────

def test_login_sem_vendedor_nao_recebe_as_conversas_da_loja(loja):
    m, porta, _ = loja
    eu = pedir(porta, "GET", "/api/eu", "carla")[2]
    assert eu["escopo"] == "time" and eu["gerente"] is False and eu["vendedor"] is None
    status, _, corpo = pedir(porta, "GET", "/data.js", "carla")
    assert status == 200 and b"Segredo A" not in corpo and b"Cliente B" not in corpo
    dados = _objeto(corpo)
    assert dados["conversas"] == [] and dados["templates_retomada"] == []
    assert dados["acesso"] == {"escopo": "time", "conversas": False}
    assert dados["meta"]["total_conversas"] == 2                       # números da loja continuam
    assert dados["resumo_loja"]["conversas"] == 2
    assert dados["resumo_loja"]["funil"] == {"proposta": 1, "sondagem": 1}
    assert dados["estoque"] == CONTEUDO["estoque"]
    assert pedir(porta, "GET", "/api/conversa/meu", "carla")[0] == 403
    assert pedir(porta, "GET", "/api/retomadas", "carla")[2] == {}
    assert pedir(porta, "POST", "/api/retomadas", "carla", {"id": "meu", "resultado": "tentativa"})[0] == 403
    assert pedir(porta, "GET", "/rascunho.html", "carla")[0] == 404    # só os arquivos do painel
    assert pedir(porta, "GET", "/index.html", "carla")[0] == 200


def test_gerente_carteira_e_equipe_seguem_como_antes(loja):
    m, porta, _ = loja
    gerente = _objeto(pedir(porta, "GET", "/data.js", "ana")[2])          # gerente sem vendedor: a loja toda
    assert [c["id"] for c in gerente["conversas"]] == ["meu", "outro"] and "acesso" not in gerente
    carteira = _objeto(pedir(porta, "GET", "/data.js", "beto")[2])
    assert [c["id"] for c in carteira["conversas"]] == ["meu"] and "acesso" not in carteira
    mudar_usuarios(m, beto={"escopo": "equipe"})
    assert [c["id"] for c in _objeto(pedir(porta, "GET", "/data.js", "beto")[2])["conversas"]] == ["meu", "outro"]
    assert pedir(porta, "GET", "/api/eu", "beto")[2]["escopo"] == "equipe"
    # ligado a um vendedor pelo gerente, o login sem vendedor passa a ver a carteira
    mudar_usuarios(m, carla={"vendedor": "Ana"})
    assert pedir(porta, "GET", "/api/eu", "carla")[2]["escopo"] == "carteira"
    assert [c["id"] for c in _objeto(pedir(porta, "GET", "/data.js", "carla")[2])["conversas"]] == ["outro"]
