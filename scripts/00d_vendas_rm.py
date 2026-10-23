# -*- coding: utf-8 -*-
"""
00d_vendas_rm.py — lê do Gmail os alertas de venda do RevendaMais (vendas_rm.py) e grava dados/vendas_rm.json.

Fica só o dia, o vendedor, o veículo, o ano e a impressão digital do telefone do comprador; o 03 usa a
impressão para reconhecer o comprador numa conversa do WhatsApp. Nada daqui vai para a IA.

Códigos de saída: 0 = lido; 2 = Gmail não configurado (MRMOTOS_GMAIL_USUARIO e MRMOTOS_GMAIL_SENHA_APP),
o painel segue como antes; 1 = não foi possível ler (mantém a última leitura).

Uso:  python 00d_vendas_rm.py
"""

import imaplib
import json
import os
import socket
import sys
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
import vendas_rm

AUSENTE = 2


def gravar(caminho, dados):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho + ".tmp", "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    os.replace(caminho + ".tmp", caminho)


def main(conectar=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # console/arquivo do Windows em cp1252
    except AttributeError:
        pass
    acesso = vendas_rm.credenciais()
    if not acesso:
        print("   Gmail não configurado (MRMOTOS_GMAIL_USUARIO e MRMOTOS_GMAIL_SENHA_APP): vendas do RevendaMais não lidas.")
        return AUSENTE
    anterior = vendas_rm.ler_arquivo() or {}
    vendas = anterior.get("vendas") or []
    desde = vendas_rm.inicio_da_leitura(vendas)
    ignoradas = []
    try:
        novas = vendas_rm.buscar(*acesso, desde, vendas_rm.chave(), conectar=conectar, ignoradas=ignoradas)
    except (imaplib.IMAP4.error, OSError, socket.timeout) as e:
        print(f"   Leitura do Gmail falhou ({type(e).__name__}); mantendo a última leitura.")
        return 1
    if ignoradas:
        # Só o tipo do erro: o conteúdo do e-mail tem dados do cliente
        print(f"   [AVISO] {len(ignoradas)} e-mail(s) de venda ilegível(is) pulado(s) ({', '.join(sorted(set(ignoradas)))}).")
    vendas = vendas_rm.mesclar(vendas, novas)
    gravar(vendas_rm.VENDAS_PATH, {"lido_em": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), "vendas": vendas})
    com_tel = sum(1 for v in vendas if v.get("tel"))
    print(f"   [OK] Vendas do RevendaMais: {len(novas)} lida(s) desde {desde:%d/%m/%Y}; {len(vendas)} no total, {com_tel} com telefone do comprador.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
