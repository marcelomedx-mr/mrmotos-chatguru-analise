# -*- coding: utf-8 -*-
"""Correções da auditoria de segurança do Painel (D:\\@MR Motos\\specs\\015-auditoria-seguranca\\painel.md, 2026-11-01).

P-04 carteira como padrão e gerente só marcado; P-07 AUD por variável e login da Cloudflare só pelo túnel (loopback);
P-08 "Sair" pelo veredus encerra também o login da Cloudflare; P-09 JWT fora do formato vira 403, PBKDF2 com 600 mil
iterações e refeito no login, usuário inexistente custa o mesmo; P-10 HSTS, Permissions-Policy, publicação só da
lista esperada e requirements.txt com faixas de versão. Tudo com dados inventados.
"""

import base64
import hashlib
import http.client
import json
import os
import re
import sys
import time

import pytest

from conftest import carregar
from test_servidor import pedir, servidor  # noqa: F401  (fixture reaproveitada)
from test_tunel_cloudflare import KID, PRIVADA, _b64, pedir_veredus, token, unico  # noqa: F401

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SENHA = "senha-segura-123"


def mudar_usuarios(m, **mudancas):
    usuarios = m.carregar(m.USUARIOS_PATH, {})
    for nome, campos in mudancas.items():
        usuarios.setdefault(nome, {}).update(campos)
    m.salvar(m.USUARIOS_PATH, usuarios)


def novo_login(m, nome, **campos):
    salt = "11" * 16
    mudar_usuarios(m, **{nome: dict({"salt": salt, "hash": m.hash_senha(SENHA, salt), "iteracoes": m.ITERACOES}, **campos)})


@pytest.fixture
def com_painel(servidor, tmp_path, monkeypatch):  # noqa: F811
    m, porta, dados = servidor
    dash = tmp_path / "dashboard"
    dash.mkdir()
    monkeypatch.setattr(m, "DASHBOARD_DIR", str(dash))
    conteudo = {"meta": {}, "templates_retomada": ["privado"], "conversas": [
        {"id": "meu", "vendedor_principal": "Beto Vendedor", "vendedores": ["Beto Vendedor"], "nome": "Cliente B"},
        {"id": "outro", "vendedor_principal": "Ana", "vendedores": ["Ana"], "nome": "Segredo A"}]}
    (dash / "data.js").write_text("const DASHBOARD_DATA = " + json.dumps(conteudo) + ";", encoding="utf-8")
    (dash / "mensagens.js").write_text('window.MENSAGENS = {"outro": "Segredo A"};', encoding="utf-8")
    return m, porta, dados


# ---------------------------------------------------------------- P-04: carteira é o padrão; gerente só marcado

def test_vendedor_sem_escopo_ve_so_a_propria_carteira(com_painel):
    m, porta, _ = com_painel
    assert pedir(porta, "GET", "/api/eu", "beto")[2]["escopo"] == "carteira"
    status, _, corpo = pedir(porta, "GET", "/data.js", "beto")
    assert status == 200 and b"Segredo A" not in corpo and b"Cliente B" in corpo
    assert pedir(porta, "GET", "/mensagens.js", "beto")[0] == 403
    assert pedir(porta, "GET", "/api/conversa/outro", "beto")[0] == 403


def test_vendedor_liberado_para_a_equipe_continua_vendo_tudo(com_painel):
    m, porta, _ = com_painel
    mudar_usuarios(m, beto={"escopo": "equipe"})
    assert pedir(porta, "GET", "/api/eu", "beto")[2]["escopo"] == "equipe"
    assert b"Segredo A" in pedir(porta, "GET", "/data.js", "beto")[2]
    assert pedir(porta, "GET", "/api/eu", "beto")[2]["gerente"] is False      # ver a equipe não é ser gerente


def test_gerente_ligado_a_vendedor_ve_a_loja_toda(com_painel):
    m, porta, _ = com_painel
    mudar_usuarios(m, beto={"gerente": True})
    assert pedir(porta, "GET", "/api/eu", "beto")[2]["escopo"] == "equipe"
    assert b"Segredo A" in pedir(porta, "GET", "/data.js", "beto")[2]


def test_login_sem_vendedor_nao_vira_gerente(com_painel):
    m, porta, _ = com_painel
    novo_login(m, "carla")                                                     # sem vendedor e sem marcação
    eu = pedir(porta, "GET", "/api/eu", "carla")[2]
    assert eu["gerente"] is False
    assert pedir(porta, "POST", "/api/metas", "carla", {"mes": "2026-09", "loja": 20})[0] == 403
    assert pedir(porta, "POST", "/api/vendedores", "carla", {"vendedor": "Ana", "ativo": False})[0] == 403
    assert pedir(porta, "GET", "/api/uso-tokens", "carla")[0] == 403
    assert pedir(porta, "POST", "/api/ajustes", "carla", {"id": "meu", "campos": {"responsavel": "Ana"}})[0] == 403


def test_login_do_dono_continua_gerente(com_painel):
    """O login "marcelo" é gerente pelo nome desde 2026-10-15 (decisoes.md); a auditoria não pode tirá-lo."""
    m, porta, _ = com_painel
    novo_login(m, "marcelo")
    assert pedir(porta, "GET", "/api/eu", "marcelo")[2]["gerente"] is True
    mudar_usuarios(m, marcelo={"vendedor": "Ana"})                              # mesmo ligado a um vendedor
    eu = pedir(porta, "GET", "/api/eu", "marcelo")[2]
    assert eu["gerente"] is True and eu["escopo"] == "equipe"
    assert b"Segredo A" in pedir(porta, "GET", "/data.js", "marcelo")[2]


def test_troca_de_senha_preserva_a_marcacao_de_gerente(servidor, monkeypatch):  # noqa: F811
    m, porta, _ = servidor
    mudar_usuarios(m, beto={"gerente": True})
    monkeypatch.setattr(m.getpass, "getpass", lambda _: "nova-senha-sintetica-123")
    m.criar_usuario("beto")
    assert m.carregar(m.USUARIOS_PATH, {})["beto"].get("gerente") is True
    # pelo convite (primeiro acesso) também
    monkeypatch.setattr(m, "montar_link_convite", lambda *a: "http://teste/")
    convite = m.convidar_usuario("beto")
    assert pedir(porta, "POST", "/api/primeiro-acesso", None,
                 {"usuario": "beto", "token": convite, "senha": "outra-senha-sintetica-1"})[0] == 200
    assert m.carregar(m.USUARIOS_PATH, {})["beto"].get("gerente") is True


def test_marcar_e_desmarcar_gerente_pela_linha_de_comando(servidor, monkeypatch):  # noqa: F811
    m, porta, _ = servidor
    monkeypatch.setattr(sys, "argv", ["servidor.py", "--gerente", "beto", "sim"])
    m.main()
    assert pedir(porta, "GET", "/api/eu", "beto")[2]["gerente"] is True
    monkeypatch.setattr(sys, "argv", ["servidor.py", "--gerente", "beto", "nao"])
    m.main()
    assert pedir(porta, "GET", "/api/eu", "beto")[2]["gerente"] is False
    monkeypatch.setattr(sys, "argv", ["servidor.py", "--gerente", "ninguem", "sim"])
    with pytest.raises(SystemExit):
        m.main()



def test_usuarios_relidos_mesmo_com_a_mesma_hora_de_gravacao(servidor):  # noqa: F811
    """No Windows, duas gravações a menos de ~15 ms uma da outra podem sair com a mesma hora de modificação: o
    cache dos logins tem de olhar também o tamanho, senão a troca de gerente de um --gerente seguido não vale."""
    m, _, _ = servidor
    usuarios = m.carregar(m.USUARIOS_PATH, {})
    usuarios["beto"]["gerente"] = True
    m.salvar(m.USUARIOS_PATH, usuarios)
    os.utime(m.USUARIOS_PATH, ns=(1_700_000_000_000_000_000, 1_700_000_000_000_000_000))
    assert m.usuarios_atuais()["beto"].get("gerente") is True
    usuarios["beto"]["gerente"] = False
    m.salvar(m.USUARIOS_PATH, usuarios)
    os.utime(m.USUARIOS_PATH, ns=(1_700_000_000_000_000_000, 1_700_000_000_000_000_000))
    assert m.usuarios_atuais()["beto"].get("gerente") is False


# ---------------------------------------------------------------- P-07: AUD por variável; JWT só pelo túnel

def test_aud_aceitos_vem_da_variavel(unico, monkeypatch):
    _, porta, ac = unico
    assert ac.auds() == {ac.AUD_PADRAO}
    monkeypatch.setenv("MRMOTOS_ACESSO_AUD", " aud-do-painel , aud-antigo ")
    assert ac.auds() == {"aud-do-painel", "aud-antigo"}
    assert pedir_veredus(porta, Cf_Access_Jwt_Assertion=token(ac, aud=["aud-do-painel"]))[0] == 200
    # a lista substitui o padrão: o token da regra curinga (que vale no dossie.) deixa de entrar
    assert pedir_veredus(porta, Cf_Access_Jwt_Assertion=token(ac))[0] == 403


def test_conexao_do_tunel_e_so_loopback(unico):
    _, _, ac = unico
    for ip in ("127.0.0.1", "::1", "::ffff:127.0.0.1", "127.0.0.2"):
        assert ac.conexao_do_tunel(ip), ip
    for ip in ("192.168.0.10", "100.101.102.103", "10.0.0.1", "", None, "não-é-ip"):
        assert not ac.conexao_do_tunel(ip), ip


def test_jwt_de_quem_chega_direto_na_porta_e_recusado(unico, monkeypatch):
    m, porta, ac = unico
    # quem está na rede da loja e manda Host veredus direto na 8080 (sem passar pelo cloudflared, que vem de localhost)
    monkeypatch.setattr(ac, "conexao_do_tunel", lambda ip: False)
    assert pedir_veredus(porta, Cf_Access_Jwt_Assertion=token(ac))[0] == 403


# ---------------------------------------------------------------- P-08: "Sair" pelo veredus

def test_sair_pelo_veredus_vai_para_o_logout_da_cloudflare(unico):
    _, porta, ac = unico
    status, corpo = pedir_veredus(porta, "/api/sair", "POST", Cf_Access_Jwt_Assertion=token(ac),
                                  Sec_Fetch_Site="same-origin")
    assert status == 200 and corpo["destino"] == "/cdn-cgi/access/logout"


def test_sair_pelo_endereco_local_volta_para_o_login(servidor):  # noqa: F811
    _, porta, _ = servidor
    status, cab, corpo = pedir(porta, "POST", "/api/sair", "ana", {})
    assert status == 200 and corpo["destino"] == "/login.html"
    assert "Max-Age=0" in cab["Set-Cookie"]


@pytest.mark.parametrize("pasta", ["dashboard", "sandbox_painel"])
def test_botao_sair_segue_o_destino_do_servidor(pasta):
    with open(os.path.join(RAIZ, pasta, "operacao.js"), encoding="utf-8") as f:
        js = f.read()
    trecho = js[js.index("/api/sair"):][:900]
    assert ".destino" in trecho and "location.replace(destino)" in trecho
    assert "startsWith('//')" in trecho          # só caminho do próprio site, nunca outro endereço


# ---------------------------------------------------------------- P-09: JWT malformado, PBKDF2

def _token_cru(cabecalho, corpo, chave=PRIVADA):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding
    cab = _b64(cabecalho if isinstance(cabecalho, bytes) else json.dumps(cabecalho).encode())
    cor = _b64(corpo if isinstance(corpo, bytes) else json.dumps(corpo).encode())
    assinatura = chave.sign(f"{cab}.{cor}".encode("ascii"), padding.PKCS1v15(), hashes.SHA256())
    return f"{cab}.{cor}.{_b64(assinatura)}"


def tokens_fora_do_formato(ac):
    agora = int(time.time())
    bom = {"aud": [ac.AUD_PADRAO], "email": "ana@exemplo.com", "iss": ac.emissor(), "exp": agora + 3600}
    cab = {"alg": "RS256", "kid": KID}
    return {
        "dois pedaços": "abc.def",
        "lixo": "x.y.z",
        "cabeçalho lista": _token_cru([1, 2], bom),
        "cabeçalho texto": _token_cru(b'"RS256"', bom),
        "kid lista": _token_cru({"alg": "RS256", "kid": ["x"]}, bom),
        "kid número": _token_cru({"alg": "RS256", "kid": 7}, bom),
        "corpo lista": _token_cru(cab, b"[1]"),
        "aud objeto": token(ac, aud={"x": 1}),
        "aud com lista dentro": token(ac, aud=[["x"]]),
        "email número": token(ac, email=123),
        "exp NaN": _token_cru(cab, json.dumps(dict(bom, exp=float("nan"))).encode()),
        "exp texto": token(ac, exp="amanhã"),
        "exp gigante": token(ac, exp=10 ** 400),
        "nbf texto": token(ac, nbf="ontem"),
        "iss lista": token(ac, iss=[ac.emissor()]),
        "não ascii": "é.é.é",
        "utf-8 inválido": _b64(b"\xff\xfe") + "." + _b64(b"\xff") + ".AA",
    }


def test_jwt_fora_do_formato_vira_login_invalido(unico):
    _, _, ac = unico
    for nome, t in tokens_fora_do_formato(ac).items():
        with pytest.raises(ac.LoginInvalido):
            ac.conferir(t)
            pytest.fail(nome)


def test_jwt_fora_do_formato_responde_403_e_nunca_500(unico):
    _, porta, ac = unico
    for nome, t in tokens_fora_do_formato(ac).items():
        assert pedir_veredus(porta, Cf_Access_Jwt_Assertion=t)[0] == 403, nome


def test_senha_nova_usa_600_mil_iteracoes(projeto):
    sys.path.insert(0, projeto)
    try:
        m = carregar(os.path.join(projeto, "servidor.py"), "servidor_iteracoes")
    finally:
        sys.path.remove(projeto)
    assert m.ITERACOES >= 600_000
    assert m.ITERACOES_LEGADO == 200_000     # hashes antigos continuam valendo


def _login(porta, nome, senha=SENHA):
    status, cab, _ = pedir(porta, "POST", "/api/login", corpo={"usuario": nome, "senha": senha})
    cookie = (cab.get("Set-Cookie") or "").split(";")[0]
    return status, cookie


def _eu_com_cookie(porta, cookie):
    con = http.client.HTTPConnection("127.0.0.1", porta, timeout=10)
    con.request("GET", "/api/eu", headers={"Cookie": cookie})
    r = con.getresponse()
    r.read()
    return r.status


@pytest.mark.parametrize("campo", [None, 500], ids=["sem campo (legado)", "com campo menor"])
def test_hash_antigo_vale_e_e_refeito_no_proximo_login(servidor, monkeypatch, campo):  # noqa: F811
    m, porta, _ = servidor
    salt = "22" * 16
    # no teste ITERACOES é 1000; o legado (200 mil na vida real) fica abaixo disso para valer a mesma regra
    monkeypatch.setattr(m, "ITERACOES_LEGADO", 500)
    antigo = {"salt": salt, "hash": hashlib.pbkdf2_hmac("sha256", SENHA.encode(), bytes.fromhex(salt), 500).hex()}
    if campo:
        antigo["iteracoes"] = campo
    mudar_usuarios(m, velho=dict(antigo, vendedor="Beto Vendedor", escopo="carteira"))
    status, cookie = _login(porta, "velho")
    assert status == 200 and cookie
    novo = m.carregar(m.USUARIOS_PATH, {})["velho"]
    assert novo["iteracoes"] == m.ITERACOES
    assert novo["hash"] == hashlib.pbkdf2_hmac("sha256", SENHA.encode(), bytes.fromhex(novo["salt"]), m.ITERACOES).hex()
    assert novo["vendedor"] == "Beto Vendedor" and novo["escopo"] == "carteira"    # o resto do login fica
    assert _eu_com_cookie(porta, cookie) == 200         # a sessão aberta no login não cai com o hash novo
    assert _login(porta, "velho")[0] == 200             # e a senha continua a mesma
    assert _login(porta, "velho", "senha-errada-123")[0] == 401


def test_sessao_de_outro_aparelho_nao_cai_com_o_hash_novo(servidor):  # noqa: F811
    m, porta, _ = servidor
    salt = "33" * 16
    mudar_usuarios(m, velho={"salt": salt, "hash": hashlib.pbkdf2_hmac(
        "sha256", SENHA.encode(), bytes.fromhex(salt), 500).hex(), "iteracoes": 500})
    with m._lock:   # sessão aberta antes (outro aparelho), presa ao hash antigo
        m._cookies["cookie-antigo"] = ("velho", time.time() + 600, m.carregar(m.USUARIOS_PATH, {})["velho"]["hash"])
    assert _login(porta, "velho")[0] == 200
    assert _eu_com_cookie(porta, "mrmotos_sessao=cookie-antigo") == 200


def test_usuario_inexistente_tambem_roda_o_pbkdf2(servidor, monkeypatch):  # noqa: F811
    m, _, _ = servidor
    chamadas = []
    original = m.hash_senha
    monkeypatch.setattr(m, "hash_senha", lambda *a, **k: chamadas.append(a) or original(*a, **k))
    usuarios = dict(m.usuarios_atuais(), pendente={"convite": {"hash": "x", "expira": "2099-01-01T00:00"}})
    for nome in ("ninguem", "pendente"):
        chamadas.clear()
        cab = "Basic " + base64.b64encode(f"{nome}:{SENHA}".encode()).decode()
        assert m.autenticar(cab, usuarios) is None
        assert len(chamadas) == 1, nome


# ---------------------------------------------------------------- cabeçalhos: HSTS e Permissions-Policy

def test_permissions_policy_em_toda_resposta(servidor):  # noqa: F811
    _, porta, _ = servidor
    for caminho, usuario in (("/api/eu", "ana"), ("/login.html", None), ("/api/eu", None)):
        cab = pedir(porta, "GET", caminho, usuario)[1]
        politica = cab.get("Permissions-Policy", "")
        assert "camera=()" in politica and "microphone=()" in politica and "geolocation=()" in politica, caminho


def test_hsts_so_atras_do_https(unico):
    _, porta, ac = unico
    con = http.client.HTTPConnection("127.0.0.1", porta, timeout=10)
    con.request("GET", "/login.html", headers={"Host": "painel.veredus.com.br", "X-Forwarded-Proto": "https"})
    r = con.getresponse()
    r.read()
    assert "max-age=" in (r.getheader("Strict-Transport-Security") or "")
    # HTTP puro (rede da loja, localhost): sem HSTS
    con.request("GET", "/login.html")
    r = con.getresponse()
    r.read()
    assert r.getheader("Strict-Transport-Security") is None


# ---------------------------------------------------------------- publicar_painel: só a lista esperada

def _publicar():
    import importlib.util
    spec = importlib.util.spec_from_file_location("publicar_painel_seg", os.path.join(RAIZ, "scripts", "publicar_painel.py"))
    pp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pp)
    return pp


def test_publicar_le_a_lista_do_servidor():
    pp = _publicar()
    lista = pp.lista_esperada()
    assert {"index.html", "app.js", "vendor/chart.umd.min.js", "login.html"} <= lista
    assert "data.js" not in lista and "mensagens.js" not in lista


def test_publicar_leva_so_o_que_esta_na_lista(tmp_path):
    pp = _publicar()
    sandbox, prod, copias = tmp_path / "sandbox", tmp_path / "dashboard", tmp_path / "copias"
    for rel in ("app.js", "vendor/chart.umd.min.js", "rascunho.js", "notas.txt", "copia.zip", "teste.html"):
        (sandbox / rel).parent.mkdir(parents=True, exist_ok=True)
        (sandbox / rel).write_text("x", encoding="utf-8")
    prod.mkdir()
    lista = {"app.js", "vendor/chart.umd.min.js"}
    assert pp.arquivos_da_interface(str(sandbox), lista) == ["app.js", os.path.join("vendor", "chart.umd.min.js")]
    assert sorted(pp.recusados(str(sandbox), lista)) == sorted(["rascunho.js", "notas.txt", "copia.zip", "teste.html"])
    _, rels = pp.publicar(str(sandbox), str(prod), str(copias), permitidos=lista)
    assert sorted(rels) == sorted(["app.js", os.path.join("vendor", "chart.umd.min.js")])
    assert not (prod / "rascunho.js").exists() and not (prod / "notas.txt").exists()


def test_publicar_sem_lista_recusa_extensao_estranha(tmp_path):
    pp = _publicar()
    sandbox = tmp_path / "sandbox"
    for rel in ("a.html", "b.js", "c.css", "d.json", "e.svg", "f.png", "g.ico", "h.woff2", "i.txt", "j.py", "k.zip", "l.db"):
        (sandbox / rel).parent.mkdir(parents=True, exist_ok=True)
        (sandbox / rel).write_text("x", encoding="utf-8")
    assert pp.arquivos_da_interface(str(sandbox), None) == [
        "a.html", "b.js", "c.css", "d.json", "e.svg", "f.png", "g.ico", "h.woff2"]


def test_publicar_sem_servidor_cai_nas_extensoes(tmp_path, monkeypatch):
    pp = _publicar()
    monkeypatch.setattr(pp, "BASE", str(tmp_path))       # sem servidor.py: não há lista
    assert pp.lista_esperada() is None


# ---------------------------------------------------------------- requirements.txt com faixa de versões

def test_requirements_com_minimo_e_maximo():
    with open(os.path.join(RAIZ, "requirements.txt"), encoding="utf-8") as f:
        linhas = [l.split("#")[0].strip() for l in f]
    pacotes = [l for l in linhas if l]
    assert pacotes
    for linha in pacotes:
        assert re.search(r">=\s*[\d.]+", linha) and re.search(r",\s*<\s*[\d.]+", linha), linha


def _pedido_com_cookie(porta, caminho, cookie, metodo="GET", corpo=None):
    con = http.client.HTTPConnection("127.0.0.1", porta, timeout=10)
    cab = {"Cookie": cookie}
    if corpo is not None:
        cab["Content-Type"] = "application/json"
    con.request(metodo, caminho, body=json.dumps(corpo).encode() if corpo is not None else None, headers=cab)
    r = con.getresponse()
    r.read()
    return r.status, r.getheader("Set-Cookie")


def test_sessao_renova_com_o_uso(servidor):  # noqa: F811
    """A sessão vence 8 h depois do último uso, não do login: quem entrava às 8h caía às 16h no meio do expediente
    (bateria de usabilidade F10-003, 2026-11-04). O cookie novo vai no máximo a cada 15 min, não em todo pedido."""
    m, porta, _ = servidor
    status, cookie = _login(porta, "ana")
    assert status == 200 and cookie.startswith("mrmotos_sessao=")
    token = cookie.split("=", 1)[1]
    # Logo depois do login: nada a renovar
    assert _pedido_com_cookie(porta, "/api/eu", cookie) == (200, None)
    # Sete horas e meia depois do login (faltam 30 min): o pedido renova no servidor e no navegador
    with m._lock:
        usuario, _, hash_sessao = m._cookies[token]
        m._cookies[token] = (usuario, time.time() + 30 * 60, hash_sessao)
    status, renovado = _pedido_com_cookie(porta, "/api/eu", cookie)
    assert status == 200 and renovado
    assert renovado.startswith(f"mrmotos_sessao={token};") and f"Max-Age={m.COOKIE_SEGUNDOS}" in renovado
    assert "HttpOnly" in renovado and "SameSite=Strict" in renovado
    with m._lock:
        assert m._cookies[token][1] > time.time() + m.COOKIE_SEGUNDOS - 60
    # Sessão vencida continua vencida: uso não ressuscita
    with m._lock:
        m._cookies[token] = (usuario, time.time() - 1, hash_sessao)
    assert _pedido_com_cookie(porta, "/api/eu", cookie)[0] == 401


def test_sair_nao_devolve_o_cookie_renovado(servidor):  # noqa: F811
    m, porta, _ = servidor
    _, cookie = _login(porta, "ana")
    token = cookie.split("=", 1)[1]
    with m._lock:
        usuario, _, hash_sessao = m._cookies[token]
        m._cookies[token] = (usuario, time.time() + 30 * 60, hash_sessao)   # pedido renovaria a sessão
    status, cabecalho = _pedido_com_cookie(porta, "/api/sair", cookie, "POST", {})
    assert status == 200 and "Max-Age=0" in cabecalho and token not in cabecalho
    with m._lock:
        assert token not in m._cookies
