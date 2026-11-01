# -*- coding: utf-8 -*-
"""Login único pelo veredus.com.br (../specs/011-veredus-online, T20/T21).

Quem abre o painel por `painel.veredus.com.br` já passou pelo login da Cloudflare Access (Google ou código por
e-mail). A Cloudflare manda junto o login assinado (`Cf-Access-Jwt-Assertion`); aqui a assinatura RS256 é conferida
com as chaves públicas da equipe, junto com emissor, aplicação (AUD) e validade. Com o e-mail confirmado e ligado a um
usuário do painel, a pessoa entra direto, sem a senha do painel.

- Endereço local e Tailscale: nada muda, vale a senha de sempre (entrada de emergência, decisão 3 da spec).
- Endereço veredus sem login assinado válido: recusado (o túnel já barra antes; esta é a segunda tranca).
- E-mail sem usuário ligado: segue para a senha do painel.
- Alteração vinda de outro site pelo endereço veredus: recusada.

Ligação e-mail → usuário: variável MRMOTOS_ACESSO_EMAILS (setx), no formato
`email=usuario;email2=usuario2`. Vale sem reiniciar (relida do registro do Windows a cada minuto). Na fase 2 ela
passa a vir da tela de acessos (veredus.com.br/acessos).

Nada aqui é segredo: equipe e AUD são públicos e mudam por MRMOTOS_ACCESS_EQUIPE e MRMOTOS_ACESSO_AUD (lista
separada por vírgula; o nome antigo MRMOTOS_ACCESS_AUD continua valendo). O padrão é o AUD da regra curinga
"veredus - porta padrao", que também vale no dossie.: quando o Painel ganhar aplicação própria no Access, ponha o AUD
dela na variável e o token do Dossiê deixa de abrir o Painel (auditoria P-07, 2026-11-01).

O login assinado só vale de quem conecta pelo localhost (o cloudflared do túnel): alguém da rede da loja batendo
direto na 8080 com Host veredus e um token copiado é recusado (`conexao_do_tunel`).
Mesma regra do Dossiê (`dossie/acesso.py`), copiada de propósito: um sistema não importa código do outro.
"""
from __future__ import annotations

import base64
import ipaddress
import json
import math
import os
import sys
import threading
import time
import urllib.request
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

EQUIPE_PADRAO = "mrmotos-veredus"
AUD_PADRAO = "605d601f2a0b858ac02f5da15d3526ad6ccca7bd7b0794311f7566adc7eb8319"   # "veredus - porta padrao"
DOMINIO = "veredus.com.br"
METODOS_QUE_ALTERAM = {"POST", "PUT", "PATCH", "DELETE"}
CHAVES_VALIDADE = 60 * 60
CHAVES_INTERVALO_MIN = 5 * 60
FOLGA_RELOGIO = 60
LIGACOES_VALIDADE = 60


class LoginInvalido(Exception):
    pass


def _var(nome: str) -> str | None:
    """Do ambiente ou, no Windows, do registro do usuário (setx vale sem reiniciar o painel). Com
    MRMOTOS_SEM_REGISTRO=1 (os testes, tests/conftest.py) só o ambiente vale."""
    if os.environ.get(nome):
        return os.environ[nome]
    if sys.platform == "win32" and os.environ.get("MRMOTOS_SEM_REGISTRO") != "1":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                return winreg.QueryValueEx(k, nome)[0]
        except OSError:
            return None
    return None


def equipe() -> str:
    return (_var("MRMOTOS_ACCESS_EQUIPE") or EQUIPE_PADRAO).strip()


def auds() -> set[str]:
    """AUDs aceitos: MRMOTOS_ACESSO_AUD (ou o nome antigo MRMOTOS_ACCESS_AUD), separados por vírgula. A lista substitui
    o padrão; vazia, vale o padrão."""
    lista = {a.strip() for a in (_var("MRMOTOS_ACESSO_AUD") or _var("MRMOTOS_ACCESS_AUD") or "").split(",") if a.strip()}
    return lista or {AUD_PADRAO}


def conexao_do_tunel(ip: str | None) -> bool:
    """A conexão veio deste computador (loopback)? O cloudflared do túnel entrega todo pedido pelo localhost."""
    try:
        endereco = ipaddress.ip_address((ip or "").split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(endereco, ipaddress.IPv6Address) and endereco.ipv4_mapped:
        endereco = endereco.ipv4_mapped
    return endereco.is_loopback


def emissor() -> str:
    return f"https://{equipe()}.cloudflareaccess.com"


def _nome_do_host(host: str | None) -> str:
    host = (host or "").strip().lower()
    return host.rsplit(":", 1)[0] if host.count(":") == 1 else host


def host_publico(host: str | None) -> bool:
    nome = _nome_do_host(host)
    return nome == DOMINIO or nome.endswith("." + DOMINIO)


def pedido_de_outro_site(metodo: str, cabecalhos) -> bool:
    """True quando um pedido que altera algo saiu de outra página (outro site, ou outro sistema do veredus)."""
    if (metodo or "").upper() not in METODOS_QUE_ALTERAM:
        return False
    sec = (cabecalhos.get("Sec-Fetch-Site") or "").lower()
    if sec:
        return sec not in ("same-origin", "none")
    origem = cabecalhos.get("Origin")
    if not origem:
        return False
    if origem == "null":
        return True
    return urlsplit(origem).netloc.lower() != (cabecalhos.get("Host") or "").lower()


# ---------------------------------------------------------------- e-mail → usuário do painel

_ligacoes: dict[str, str] = {}
_ligacoes_lidas_em = 0.0


def ligacoes() -> dict[str, str]:
    global _ligacoes, _ligacoes_lidas_em
    if time.time() - _ligacoes_lidas_em > LIGACOES_VALIDADE:
        novas = {}
        for par in (_var("MRMOTOS_ACESSO_EMAILS") or "").replace(",", ";").split(";"):
            email, _, usuario = par.partition("=")
            if email.strip() and usuario.strip():
                novas[email.strip().lower()] = usuario.strip()
        _ligacoes, _ligacoes_lidas_em = novas, time.time()
    return _ligacoes


def usuario_do_email(email: str | None) -> str | None:
    return ligacoes().get(email.strip().lower()) if isinstance(email, str) else None


# ---------------------------------------------------------------- chaves públicas da Cloudflare

_chaves: dict[str, rsa.RSAPublicKey] = {}
_chaves_lidas_em = 0.0
_trava = threading.Lock()


def _b64(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def _baixar_chaves() -> dict[str, rsa.RSAPublicKey]:
    with urllib.request.urlopen(f"{emissor()}/cdn-cgi/access/certs", timeout=10) as resposta:
        dados = json.loads(resposta.read())
    chaves = {}
    for jwk in dados.get("keys", []):
        if jwk.get("kty") == "RSA" and jwk.get("kid"):
            numeros = rsa.RSAPublicNumbers(int.from_bytes(_b64(jwk["e"]), "big"), int.from_bytes(_b64(jwk["n"]), "big"))
            chaves[jwk["kid"]] = numeros.public_key()
    return chaves


def _chave(kid: str) -> rsa.RSAPublicKey:
    global _chaves, _chaves_lidas_em
    with _trava:
        agora = time.time()
        vencidas = agora - _chaves_lidas_em > CHAVES_VALIDADE
        desconhecida = kid not in _chaves and agora - _chaves_lidas_em > CHAVES_INTERVALO_MIN
        if vencidas or desconhecida:
            try:
                _chaves, _chaves_lidas_em = _baixar_chaves(), agora
            except (OSError, ValueError) as erro:
                if not _chaves:
                    raise LoginInvalido("não consegui ler as chaves da Cloudflare") from erro
        if kid not in _chaves:
            raise LoginInvalido("chave desconhecida")
        return _chaves[kid]


def _instante(valor) -> float | None:
    """exp/nbf: número finito (bool e NaN não contam)."""
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return None
    try:
        valor = float(valor)
    except OverflowError:      # inteiro grande demais para float
        return None
    return valor if math.isfinite(valor) else None


def conferir(token: str | None) -> dict:
    """Confere o login assinado pela Cloudflare Access e devolve o conteúdo (com o e-mail). Erro: LoginInvalido.

    Qualquer formato inesperado (cabeçalho ou corpo que não é objeto, kid ou aud de outro tipo, e-mail que não é
    texto, caractere fora do ASCII) vira LoginInvalido, e o painel responde 403, nunca 500 (auditoria P-09)."""
    if not token or not isinstance(token, str):
        raise LoginInvalido("sem login")
    try:
        token.encode("ascii")
        cab_b64, corpo_b64, assinatura_b64 = token.split(".")
        cabecalho = json.loads(_b64(cab_b64))
        corpo = json.loads(_b64(corpo_b64))
        assinatura = _b64(assinatura_b64)
    except (ValueError, TypeError) as erro:     # UnicodeError e JSONDecodeError são ValueError
        raise LoginInvalido("login malformado") from erro
    if not isinstance(cabecalho, dict) or not isinstance(corpo, dict):
        raise LoginInvalido("login malformado")
    if cabecalho.get("alg") != "RS256":
        raise LoginInvalido("algoritmo não aceito")
    kid = cabecalho.get("kid")
    if not isinstance(kid, str) or not kid:
        raise LoginInvalido("chave desconhecida")
    try:
        _chave(kid).verify(assinatura, f"{cab_b64}.{corpo_b64}".encode("ascii"), padding.PKCS1v15(), hashes.SHA256())
    except InvalidSignature as erro:
        raise LoginInvalido("assinatura inválida") from erro
    agora = time.time()
    if not isinstance(corpo.get("iss"), str) or corpo["iss"] != emissor():
        raise LoginInvalido("emissor errado")
    aud = corpo.get("aud")
    lista = aud if isinstance(aud, list) else [aud]
    if not any(isinstance(a, str) and a in auds() for a in lista):
        raise LoginInvalido("aplicação errada")
    exp, nbf = _instante(corpo.get("exp")), _instante(corpo.get("nbf"))
    if exp is None or exp < agora - FOLGA_RELOGIO:
        raise LoginInvalido("login vencido")
    if "nbf" in corpo and (nbf is None or nbf > agora + FOLGA_RELOGIO):
        raise LoginInvalido("login ainda não vale")
    if "email" in corpo and not isinstance(corpo["email"], str):     # sem e-mail (token de serviço): segue para a senha
        raise LoginInvalido("e-mail malformado")
    return corpo
