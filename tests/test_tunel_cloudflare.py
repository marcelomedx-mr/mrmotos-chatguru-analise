# -*- coding: utf-8 -*-
"""Painel atrás do túnel da Cloudflare (painel.veredus.com.br, spec 011, T6).

O túnel entrega todo pedido a partir do próprio PC (127.0.0.1) e a Cloudflare põe o IP de quem acessa no fim
do X-Forwarded-For (acrescentado depois do que o cliente mandar), além de CF-Connecting-IP e
X-Forwarded-Proto: https. Estes testes garantem que uma pessoa errando a senha pelo túnel bloqueia só o
aparelho dela, nunca a equipe toda, e que o cookie sai com Secure.
"""

import http.client
import json

from test_servidor import pedir, servidor  # noqa: F401  (fixture reaproveitada)

SENHA = "senha-segura-123"


def login_pelo_tunel(porta, ip, senha, xff_do_cliente=None):
    """POST /api/login como a Cloudflare entrega: Host público e o IP de quem acessa no fim da lista."""
    xff = f"{xff_do_cliente}, {ip}" if xff_do_cliente else ip
    cab = {"Content-Type": "application/json", "Host": "painel.veredus.com.br", "CF-Connecting-IP": ip,
           "X-Forwarded-For": xff, "X-Forwarded-Proto": "https"}
    con = http.client.HTTPConnection("127.0.0.1", porta, timeout=10)
    con.request("POST", "/api/login", body=json.dumps({"usuario": "ana", "senha": senha}).encode(), headers=cab)
    r = con.getresponse()
    r.read()
    return r.status, dict(r.getheaders())


def errar_ate_bloquear(m, porta, ip):
    for _ in range(m.MAX_FALHAS):
        assert login_pelo_tunel(porta, ip, "senha-errada")[0] == 401
    assert login_pelo_tunel(porta, ip, SENHA)[0] == 429   # bloqueado mesmo com a senha certa


def test_senhas_erradas_pelo_tunel_bloqueiam_so_o_aparelho(servidor):  # noqa: F811
    m, porta, _ = servidor
    errar_ate_bloquear(m, porta, "203.0.113.10")
    assert login_pelo_tunel(porta, "203.0.113.20", SENHA)[0] == 200   # outro aparelho entra


def test_ip_forjado_pelo_cliente_nao_escapa_do_bloqueio(servidor):  # noqa: F811
    m, porta, _ = servidor
    errar_ate_bloquear(m, porta, "203.0.113.10")
    # O cliente manda um X-Forwarded-For inventado; a Cloudflare acrescenta o IP real no fim
    assert login_pelo_tunel(porta, "203.0.113.10", SENHA, xff_do_cliente="198.51.100.99")[0] == 429


def test_pc_da_loja_nao_e_bloqueado_por_quem_erra_pelo_tunel(servidor):  # noqa: F811
    m, porta, _ = servidor
    errar_ate_bloquear(m, porta, "203.0.113.10")
    assert pedir(porta, "POST", "/api/login", corpo={"usuario": "ana", "senha": SENHA})[0] == 200


def test_login_pelo_tunel_sai_com_cookie_seguro(servidor):  # noqa: F811
    _, porta, _ = servidor
    status, cab = login_pelo_tunel(porta, "203.0.113.30", SENHA)
    assert status == 200
    assert "Secure" in cab["Set-Cookie"] and "HttpOnly" in cab["Set-Cookie"]


# ---------------------------------------------------------------- login único (T20/T21): e-mail da Cloudflare entra

import base64  # noqa: E402
import time  # noqa: E402

import pytest  # noqa: E402
from cryptography.hazmat.primitives import hashes  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import padding, rsa  # noqa: E402

KID = "chave-teste"
PRIVADA = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OUTRA = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode("ascii")


@pytest.fixture
def unico(servidor, monkeypatch):  # noqa: F811
    m, porta, dados = servidor
    ac = m.acesso_cloudflare
    monkeypatch.setattr(ac, "_baixar_chaves", lambda: {KID: PRIVADA.public_key()})
    monkeypatch.setattr(ac, "_chaves", {})
    monkeypatch.setattr(ac, "_chaves_lidas_em", 0.0)
    monkeypatch.setattr(ac, "_ligacoes", {"ana@exemplo.com": "ana", "pendente@exemplo.com": "pendente"})
    monkeypatch.setattr(ac, "_ligacoes_lidas_em", time.time() + 10**6)   # não relê a variável no teste
    usuarios = json.loads((dados / "painel_usuarios.json").read_text(encoding="utf-8"))
    usuarios["pendente"] = {"convite": "x"}                               # convite sem senha ainda
    (dados / "painel_usuarios.json").write_text(json.dumps(usuarios), encoding="utf-8")
    return m, porta, ac


def token(ac, email="ana@exemplo.com", chave=PRIVADA, **mudar):
    agora = int(time.time())
    corpo = {"aud": [ac.AUD_PADRAO], "email": email, "iss": ac.emissor(), "iat": agora, "nbf": agora,
             "exp": agora + 3600}
    corpo.update(mudar)
    cab = _b64(json.dumps({"alg": "RS256", "kid": KID}).encode())
    cor = _b64(json.dumps(corpo).encode())
    assinatura = chave.sign(f"{cab}.{cor}".encode("ascii"), padding.PKCS1v15(), hashes.SHA256())
    return f"{cab}.{cor}.{_b64(assinatura)}"


def pedir_veredus(porta, caminho="/api/eu", metodo="GET", host="painel.veredus.com.br", con=None, **cab):
    cabecalhos = {"Host": host, **{k.replace("_", "-"): v for k, v in cab.items()}}
    con = con or http.client.HTTPConnection("127.0.0.1", porta, timeout=10)
    corpo = b"{}" if metodo == "POST" else None
    if corpo:
        cabecalhos["Content-Type"] = "application/json"
    con.request(metodo, caminho, body=corpo, headers=cabecalhos)
    r = con.getresponse()
    dados = r.read()
    return r.status, (json.loads(dados) if dados and r.getheader("Content-Type", "").startswith("application/json") else None)


def test_email_ligado_entra_sem_a_senha_do_painel(unico):
    _, porta, ac = unico
    status, corpo = pedir_veredus(porta, Cf_Access_Jwt_Assertion=token(ac))
    assert status == 200 and corpo["usuario"] == "ana"


def test_veredus_sem_login_assinado_e_recusado(unico):
    _, porta, ac = unico
    assert pedir_veredus(porta)[0] == 403
    assert pedir_veredus(porta, Cf_Access_Authenticated_User_Email="ana@exemplo.com")[0] == 403   # e-mail forjado
    assert pedir_veredus(porta, Cf_Access_Jwt_Assertion=token(ac, chave=OUTRA))[0] == 403          # outra chave
    assert pedir_veredus(porta, Cf_Access_Jwt_Assertion=token(ac, exp=int(time.time()) - 3600))[0] == 403
    assert pedir_veredus(porta, Cf_Access_Jwt_Assertion=token(ac, aud=["outra-app"]))[0] == 403


def test_email_sem_usuario_ou_sem_senha_cai_no_login_do_painel(unico):
    _, porta, ac = unico
    assert pedir_veredus(porta, Cf_Access_Jwt_Assertion=token(ac, email="alguem@exemplo.com"))[0] == 401
    assert pedir_veredus(porta, Cf_Access_Jwt_Assertion=token(ac, email="pendente@exemplo.com"))[0] == 401


def test_endereco_local_ignora_o_login_da_cloudflare(unico):
    _, porta, ac = unico
    assert pedir_veredus(porta, host="localhost:8080", Cf_Access_Jwt_Assertion=token(ac))[0] == 401


def test_alteracao_de_outro_site_pelo_veredus_e_recusada(unico):
    _, porta, ac = unico
    status, _ = pedir_veredus(porta, "/api/retomadas", "POST", Cf_Access_Jwt_Assertion=token(ac),
                              Sec_Fetch_Site="cross-site")
    assert status == 403


def test_mesma_conexao_nao_herda_o_usuario_do_pedido_anterior(unico):
    _, porta, ac = unico
    con = http.client.HTTPConnection("127.0.0.1", porta, timeout=10)
    assert pedir_veredus(porta, con=con, Cf_Access_Jwt_Assertion=token(ac))[0] == 200
    assert pedir_veredus(porta, con=con)[0] == 403                      # mesmo navegador, sem login: recusa
    assert pedir_veredus(porta, con=con, host="localhost:8080")[0] == 401


def test_post_recusado_le_o_corpo_antes_de_responder(unico):
    """Na bateria de 08/11 o 403 do POST de outro site se perdeu (WinError 10053): a recusa saía antes de o corpo
    chegar e o servidor fechava a conexão com bytes por ler, o que no Windows reseta o TCP e o cliente fica sem a
    resposta. Como no 415, o corpo (limitado) é lido antes de conferir o acesso."""
    import socket
    _, porta, ac = unico
    cabecalhos = (f"POST /api/retomadas HTTP/1.1\r\nHost: painel.veredus.com.br\r\nCf-Access-Jwt-Assertion: {token(ac)}\r\n"
                  "Sec-Fetch-Site: cross-site\r\nContent-Type: application/json\r\nContent-Length: 2\r\n\r\n")
    with socket.create_connection(("127.0.0.1", porta), timeout=10) as s:
        s.sendall(cabecalhos.encode("ascii"))
        s.settimeout(0.6)
        try:
            adiantada = s.recv(64)
        except socket.timeout:
            adiantada = b""
        assert adiantada == b"", "respondeu antes de ler o corpo"
        s.settimeout(10)
        s.sendall(b"{}")
        resposta = b""
        while b"\r\n" not in resposta:
            parte = s.recv(256)
            if not parte:
                break
            resposta += parte
    assert resposta.split(b" ")[1] == b"403"
