# -*- coding: utf-8 -*-
"""
00b_estoque.py — lê o estoque publicado no site da loja (mrmotos.com.br/produtos).

Grava dados/estoque.json com nome, marca, ano, preço, link e foto de cada moto.
O painel cruza esse estoque com os leads: quem procurou a moto (inclusive quem perdeu
por falta dela) e alternativas parecidas para cada cliente.

Se o site não responder (ou vier bem menos motos que na leitura anterior, sinal de leitura parcial),
o último estoque lido é mantido e o script sai com código 1: o painel mostra o aviso.

Uso:  python 00b_estoque.py
"""

import html
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ESTOQUE_PATH = os.path.join(BASE_DIR, "dados", "estoque.json")
URL_LISTA = "https://mrmotos.com.br/produtos/"
URL_PAGINA = "https://mrmotos.com.br/produtos/page/{n}/"
MAX_PAGINAS = 30          # trava de segurança caso a paginação mude
PAUSA_ENTRE_PAGINAS = 1   # segundos: leitura educada do próprio site
MINIMO_DO_ANTERIOR = 0.5  # leitura com menos da metade das motos da anterior é tratada como falha

RE_CARD = re.compile(r'<div class="col-12 col-sm-12 col-md-12 col-lg-6 col-xl-4">(.*?)(?=<div class="col-12 col-sm-12 col-md-12 col-lg-6 col-xl-4">|</main>|$)', re.S)
RE_LINK = re.compile(r'href="(https://mrmotos\.com\.br/produtos/[^"/]+/)"')
RE_IMG = re.compile(r'<img[^>]+src="([^"]+)"')
RE_MARCA = re.compile(r'categoria-produtos/[^"]+/"[^>]*>([^<]+)</a>')
RE_NOME = re.compile(r'<h3 class="heading-size-xs[^"]*">\s*(.*?)\s*</h3>', re.S)
RE_PRECO = re.compile(r'blocopreco.*?<h3>\s*(.*?)\s*</h3>', re.S)
RE_ANOS = re.compile(r'\b((?:19|20)\d{2})\s*/\s*((?:19|20)\d{2})\b')
RE_PAGINAS = re.compile(r'/produtos/page/(\d+)/')


def ler_estoque_anterior():
    try:
        with open(ESTOQUE_PATH, "r", encoding="utf-8") as f:
            return json.load(f).get("itens", [])
    except (OSError, ValueError):
        return []


def gravar_json(caminho, dados):
    """Grava ao lado e troca de uma vez: o 03 nunca lê um arquivo pela metade."""
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho + ".tmp", "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    os.replace(caminho + ".tmp", caminho)


def baixar(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (painel MR Motos)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", errors="replace")


def preco_para_numero(txt):
    m = re.search(r"R\$\s*([\d.]+),(\d{2})", txt or "")
    return float(m.group(1).replace(".", "") + "." + m.group(2)) if m else None


def ler_cards(pagina_html):
    itens = []
    for card in RE_CARD.findall(pagina_html):
        link, nome = RE_LINK.search(card), RE_NOME.search(card)
        if not link or not nome:
            continue
        nome_txt = html.unescape(re.sub(r"\s+", " ", nome.group(1))).strip()
        anos = RE_ANOS.search(nome_txt)
        preco_txt = html.unescape(RE_PRECO.search(card).group(1)).strip() if RE_PRECO.search(card) else ""
        marca = RE_MARCA.search(card)
        img = RE_IMG.search(card)
        itens.append({
            "nome": nome_txt,
            "marca": html.unescape(marca.group(1)).strip() if marca else None,
            "ano_fabricacao": int(anos.group(1)) if anos else None,
            "ano_modelo": int(anos.group(2)) if anos else None,
            "preco": preco_para_numero(preco_txt),
            "preco_texto": preco_txt,
            "url": link.group(1),
            "imagem": img.group(1) if img else None,
        })
    return itens


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')   # console/arquivo do Windows em cp1252
    print("=" * 60)
    print("ESTOQUE DO SITE (mrmotos.com.br/produtos)")
    print("=" * 60)
    # Código de saída 1 em qualquer falha: o atualizar.py mostra o aviso no painel e segue com o último estoque
    try:
        primeira = baixar(URL_LISTA)
        total_paginas = min(MAX_PAGINAS, max([1] + [int(n) for n in RE_PAGINAS.findall(primeira)]))
        itens = ler_cards(primeira)
        for n in range(2, total_paginas + 1):
            time.sleep(PAUSA_ENTRE_PAGINAS)
            itens += ler_cards(baixar(URL_PAGINA.format(n=n)))
    except Exception as e:
        sys.exit(f"   ⚠️  Não foi possível ler o site ({e}). Mantendo o estoque anterior.")

    unicos = list({i["url"]: i for i in itens}.values())
    if not unicos:
        sys.exit("   ⚠️  Nenhuma moto encontrada — o layout do site pode ter mudado. Mantendo o estoque anterior.")
    anterior = ler_estoque_anterior()
    if len(anterior) >= 10 and len(unicos) < len(anterior) * MINIMO_DO_ANTERIOR:
        sys.exit(f"   ⚠️  Só {len(unicos)} motos lidas, contra {len(anterior)} na leitura anterior: parece leitura parcial "
                 "(página fora do ar ou layout novo). Mantendo o estoque anterior.")
    gravar_json(ESTOQUE_PATH, {"lido_em": datetime.now().strftime("%Y-%m-%dT%H:%M"), "fonte": URL_LISTA,
                               "paginas": total_paginas, "itens": unicos})
    sem_preco = sum(1 for i in unicos if i["preco"] is None)
    print(f"   [OK] {len(unicos)} motos em {total_paginas} página(s)"
          + (f" ({sem_preco} sem preço)" if sem_preco else "") + f" → {ESTOQUE_PATH}")


if __name__ == "__main__":
    main()
