# -*- coding: utf-8 -*-
"""
midia_segura.py — regras para baixar mídia de link que veio de fora.

O link de áudio chega de mensagem de cliente (SellFlux/Instagram) ou de CSV em raw/. Sem estas regras, um link
montado de propósito gravava arquivo fora de dados/audios e podia pôr código para rodar no PC (auditoria P-01,
01/11/2026). Por isso:
  - só https, só hosts conhecidos (com fronteira de ponto: "xcdninstagram.com" não passa);
  - redirecionamento só para host conhecido, no máximo 3;
  - nome do arquivo só com letras, números, ponto, hífen e sublinhado, e preso à pasta de destino;
  - tamanho máximo e tipo de conteúdo que não seja página nem script.
"""

import os
import re
import urllib.parse
import urllib.request

# Conferido em 01/11/2026 nos CSVs (só os nomes dos hosts): o ChatGuru usa um bucket só; o Instagram, o lookaside,
# que redireciona para as CDNs da Meta
HOSTS_EXATOS = {"lookaside.fbsbx.com", "zapguruusers.s3.amazonaws.com"}
SUFIXOS = (".cdninstagram.com", ".fbcdn.net")
LIMITE_BYTES = 25 * 1024 * 1024          # áudio de WhatsApp/Instagram fica bem abaixo disso
MAX_REDIRECIONAMENTOS = 3
RE_NOME_SEGURO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,199}$")
TIPOS_RECUSADOS = ("text/", "html", "javascript", "json", "xml", "x-msdownload", "x-sh", "x-python")


class MidiaRecusada(Exception):
    """Link, nome, tamanho ou tipo fora das regras. A mensagem não leva o link (pode ter assinatura)."""


def host_permitido(url):
    try:
        partes = urllib.parse.urlsplit(url or "")
        porta = partes.port
    except ValueError:
        return False
    host = (partes.hostname or "").lower().rstrip(".")
    if partes.scheme != "https" or partes.username or partes.password or porta not in (None, 443) or not host:
        return False
    return host in HOSTS_EXATOS or host.endswith(SUFIXOS)


def nome_seguro(nome):
    return bool(nome) and bool(RE_NOME_SEGURO.match(nome)) and ".." not in nome


def caminho_na_pasta(pasta, nome):
    """Caminho do arquivo dentro da pasta, ou MidiaRecusada se o nome sair dela."""
    if not nome_seguro(nome):
        raise MidiaRecusada("nome de arquivo fora do padrão")
    base = os.path.realpath(pasta)
    destino = os.path.realpath(os.path.join(base, nome))
    if os.path.dirname(destino) != base:
        raise MidiaRecusada("nome de arquivo sai da pasta")
    return destino


class _ConfereRedirecionamento(urllib.request.HTTPRedirectHandler):
    max_redirections = MAX_REDIRECIONAMENTOS

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not host_permitido(newurl):
            raise MidiaRecusada("redirecionamento para host fora da lista")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def abridor():
    return urllib.request.build_opener(_ConfereRedirecionamento())


def tipo_recusado(content_type):
    tipo = (content_type or "").lower()
    return any(t in tipo for t in TIPOS_RECUSADOS)


def baixar(url, abrir=None, timeout=60, metodo="GET"):
    """Bytes do link (GET) ou o Content-Type (HEAD), seguindo só redirecionamentos para hosts conhecidos."""
    if not host_permitido(url):
        raise MidiaRecusada("host fora da lista")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}, method=metodo)
    with (abrir or abridor().open)(req, timeout=timeout) as resp:
        final = resp.geturl() if hasattr(resp, "geturl") else url
        if not host_permitido(final):
            raise MidiaRecusada("destino final fora da lista")
        tipo = resp.headers.get("Content-Type", "") if getattr(resp, "headers", None) is not None else ""
        if metodo == "HEAD":
            return tipo.split(";")[0].strip().lower() or None
        if tipo_recusado(tipo):
            raise MidiaRecusada("tipo de conteúdo recusado")
        tamanho = resp.headers.get("Content-Length") if getattr(resp, "headers", None) is not None else None
        if tamanho and tamanho.isdigit() and int(tamanho) > LIMITE_BYTES:
            raise MidiaRecusada("arquivo grande demais")
        dados = resp.read(LIMITE_BYTES + 1)
        if len(dados) > LIMITE_BYTES:
            raise MidiaRecusada("arquivo grande demais")
        return dados
