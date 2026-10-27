# -*- coding: utf-8 -*-
"""Procura de cada moto no site (mrmotos.com.br): visitas, cliques no WhatsApp e simulações.

Lê o relatório protegido do site (GET /api/metricas, com a senha METRICAS_TOKEN do site) e guarda a
última leitura em dados/visitas_site.json. São só contagens por anúncio: nenhum dado de cliente.

A senha fica na variável de ambiente MRMOTOS_METRICAS_TOKEN do usuário do Windows (setx); nunca
no código, em arquivo versionado ou em log. Sem ela, vale a última leitura guardada.

    python visitas_site.py            # lê o site agora e grava dados/visitas_site.json
"""

import json
import os
import re
import sys
import urllib.request
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
DADOS_DIR = os.path.join(BASE, "dados")
ARQUIVO = "visitas_site.json"
URL = "https://mrmotos.com.br/api/metricas"
VAR_SENHA = "MRMOTOS_METRICAS_TOKEN"
RE_SLUG = re.compile(r"^[a-z0-9-]{1,150}$")
CAMPOS = ("visitas7d", "whatsapp7d", "simulacoes7d", "visitas30d", "whatsapp30d", "simulacoes30d")


def senha():
    """setx grava no registro do usuário; terminais e serviços abertos antes não enxergam a variável."""
    if os.environ.get(VAR_SENHA):
        return os.environ[VAR_SENHA]
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                return winreg.QueryValueEx(k, VAR_SENHA)[0]
        except OSError:
            pass
    return None


def _inteiro(v):
    try:
        return max(0, int(v or 0))
    except (TypeError, ValueError):
        return 0


def normalizar(resposta, lido_em=None):
    """Resposta do site → {lido_em, periodo, motos: {slug: contagens}}. Descarta o que não for slug válido."""
    motos = {}
    for m in (resposta or {}).get("motos") or []:
        slug = str(m.get("slug") or "")
        if not RE_SLUG.fullmatch(slug):
            continue
        c = {k: _inteiro(m.get(k)) for k in CAMPOS}
        c["conversao30d"] = round(100 * c["whatsapp30d"] / c["visitas30d"], 1) if c["visitas30d"] else 0.0
        motos[slug] = c
    return {
        "lido_em": lido_em or datetime.now().strftime("%Y-%m-%dT%H:%M"),
        "gerado_no_site_em": (resposta or {}).get("geradoEm"),
        "periodo": (resposta or {}).get("periodo") or {},
        "motos": motos,
    }


def buscar(token, url=URL, timeout=15):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}", "User-Agent": "MRMotos-Painel/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return normalizar(json.loads(r.read().decode("utf-8")))


def ler(dados_dir=DADOS_DIR):
    try:
        with open(os.path.join(dados_dir, ARQUIVO), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def gravar(dados, dados_dir=DADOS_DIR):
    os.makedirs(dados_dir, exist_ok=True)
    alvo = os.path.join(dados_dir, ARQUIVO)
    with open(alvo + ".tmp", "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    os.replace(alvo + ".tmp", alvo)


def atualizar(dados_dir=DADOS_DIR):
    """Lê o site e grava. Devolve (dados, erro): sem senha ou com falha, a última leitura guardada e o motivo."""
    token = senha()
    if not token:
        return ler(dados_dir), f"variável {VAR_SENHA} não definida"
    try:
        dados = buscar(token)
    except Exception as e:   # sem internet, site fora, senha trocada: o painel segue com a última leitura
        codigo = getattr(e, "code", None)
        return ler(dados_dir), f"leitura do site falhou ({codigo or type(e).__name__})"
    gravar(dados, dados_dir)
    return dados, None


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    dados, erro = atualizar()
    if erro:
        print(f"⚠️  {erro}." + (" Mantida a última leitura." if dados else ""))
        sys.exit(1)
    m = dados["motos"]
    print(f"✅ Procura no site lida: {len(m)} anúncio(s), {sum(x['visitas7d'] for x in m.values())} visita(s) em 7 dias.")
