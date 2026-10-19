# -*- coding: utf-8 -*-
"""
00b_estoque.py — lê o estoque publicado no site da loja (mrmotos.com.br/produtos).

Grava dados/estoque.json com nome, marca, ano, preço, link e foto de cada moto.
O painel cruza esse estoque com os leads: quem procurou a moto (inclusive quem perdeu
por falta dela) e alternativas parecidas para cada cliente.

Se o site não responder (ou vier bem menos motos que na leitura anterior, sinal de leitura parcial),
o último estoque lido é mantido e o script sai com código 1: o painel mostra o aviso.

Histórico (dados/estoque_historico.json): a cada leitura, cada moto (pelo link) guarda quando
apareceu no site, os preços ao longo do tempo e quando saiu. É o que dá ao painel dias em estoque,
reduções de preço, motos paradas e giro. Uma moto só conta como "saiu" depois de faltar em
leituras de dois dias diferentes (uma página que falhou num dia não vira venda). Não dá para
recriar este arquivo: ele entra no backup.

Data de publicação e km: a listagem não traz isso, só a página de cada moto. Por isso só é lida
1x por moto (na 1ª vez que ela aparece no histórico) — depois fica guardada, sem ler de novo todo
dia. A data de publicação (do WordPress, em UTC) substitui a estimativa por "1ª vez que o painel
viu": corrige a idade de uma moto que já estava no site antes de começarmos a guardar histórico.

Uso:  python 00b_estoque.py
"""

import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ESTOQUE_PATH = os.path.join(BASE_DIR, "dados", "estoque.json")
HISTORICO_PATH = os.path.join(BASE_DIR, "dados", "estoque_historico.json")
URL_LISTA = "https://mrmotos.com.br/produtos/"
URL_PAGINA = "https://mrmotos.com.br/produtos/page/{n}/"
MAX_PAGINAS = 30          # trava de segurança caso a paginação mude
PAUSA_ENTRE_PAGINAS = 3   # segundos: mais rápido que isso o site responde 429 (o mesmo intervalo do Dossiê)
MINIMO_DO_ANTERIOR = 0.5  # leitura com menos da metade das motos da anterior é tratada como falha
FUSO_BR = timezone(timedelta(hours=-3))   # o site grava em UTC; sem isso um anúncio de madrugada muda de dia

RE_CARD = re.compile(r'<div class="col-12 col-sm-12 col-md-12 col-lg-6 col-xl-4">(.*?)(?=<div class="col-12 col-sm-12 col-md-12 col-lg-6 col-xl-4">|</main>|$)', re.S)
RE_LINK = re.compile(r'href="(https://mrmotos\.com\.br/produtos/[^"/]+/)"')
RE_IMG = re.compile(r'<img[^>]+src="([^"]+)"')
RE_MARCA = re.compile(r'categoria-produtos/[^"]+/"[^>]*>([^<]+)</a>')
RE_NOME = re.compile(r'<h3 class="heading-size-xs[^"]*">\s*(.*?)\s*</h3>', re.S)
RE_PRECO = re.compile(r'blocopreco.*?<h3>\s*(.*?)\s*</h3>', re.S)
RE_ANOS = re.compile(r'\b((?:19|20)\d{2})\s*/\s*((?:19|20)\d{2})\b')
RE_PAGINAS = re.compile(r'/produtos/page/(\d+)/')
RE_LDJSON = re.compile(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', re.S)
RE_DATA_PUBLICACAO = re.compile(r'"datePublished"\s*:\s*"([^"]+)"')
RE_KM = re.compile(r'([\d.]+)\s*quil[ôo]metros', re.I)
RE_DOC_OK = re.compile(r'documenta[çc][ãa]o\s+ok', re.I)


def ler_json(caminho):
    try:
        with open(caminho, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def ler_estoque_anterior():
    return ler_json(ESTOQUE_PATH).get("itens", [])


def gravar_json(caminho, dados):
    """Grava ao lado e troca de uma vez: o 03 nunca lê um arquivo pela metade."""
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho + ".tmp", "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    os.replace(caminho + ".tmp", caminho)


def ler_detalhe(url):
    """Página individual da moto (a listagem não traz isso): data real de publicação (JSON-LD do
    WordPress/Yoast, em UTC — convertida para o fuso do Brasil), km rodados e status da documentação.
    Devolve campos None quando a página não informa (não é erro: nem todo anúncio traz tudo)."""
    pagina = baixar(sem_cache(url, int(time.time())))
    publicado = None
    for bloco in RE_LDJSON.findall(pagina):
        m = RE_DATA_PUBLICACAO.search(bloco)
        if m:
            utc = datetime.strptime(m.group(1)[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
            publicado = utc.astimezone(FUSO_BR).strftime("%Y-%m-%d")
            break
    texto = html.unescape(re.sub(r"<[^>]+>", " ", pagina))
    km = RE_KM.search(texto)
    return {
        "data_publicacao_site": publicado,
        "km": int(km.group(1).replace(".", "")) if km else None,
        "documentacao_ok": bool(RE_DOC_OK.search(texto)) or None,   # None = anúncio não menciona (não é "não ok")
    }


def atualizar_historico(historico, itens, hoje, buscar_detalhe=ler_detalhe, avisar=print):
    """Junta a leitura de hoje (AAAA-MM-DD) ao histórico e devolve o histórico atualizado.

    motos[url] = {nome, marca, ano_modelo, primeira_vez, ultima_vez, precos: [[dia, preço], ...],
                  ausente_desde, ausente_ate, data_publicacao_site, km, documentacao_ok}
    Uma moto some do site: ausente_desde = 1º dia sem ela; ausente_ate = último dia de leitura sem ela.
    Quando ausente_ate > ausente_desde (faltou em dois dias), o painel considera que saiu. Se voltar,
    os dois campos são limpos (foi só uma página que não carregou, ou a moto voltou ao anúncio).

    Data de publicação, km e documentação vêm da página de cada moto, lida só 1x (na 1ª vez que ela
    aparece no histórico, ou de novo se a leitura anterior falhou): motos antigas não são reconsultadas
    todo dia. Quando a data real vem, ela substitui a estimativa e a idade deixa de ser "≥".
    """
    historico = dict(historico or {})
    historico.setdefault("inicio", hoje)   # motos da 1ª leitura: idade desconhecida ("há pelo menos N dias")
    motos = historico.setdefault("motos", {})
    presentes = set()
    novas = 0
    for it in itens:
        url = it["url"]
        presentes.add(url)
        h = motos.get(url)
        if h is None:
            h = motos[url] = {"primeira_vez": hoje, "precos": []}
        h.update(nome=it["nome"], marca=it.get("marca"), ano_modelo=it.get("ano_modelo"), ultima_vez=hoje,
                 ausente_desde=None, ausente_ate=None)
        # preço vazio ou zero é falha de leitura do card, não um preço: não vira ponto do histórico
        if it.get("preco") and (not h["precos"] or h["precos"][-1][1] != it["preco"]):
            h["precos"].append([hoje, it["preco"]])
        if h.get("data_publicacao_site") is None:   # ainda não conseguimos ler a página desta moto
            novas += 1
            try:
                detalhe = buscar_detalhe(url)
            except Exception as e:
                avisar(f"   ⚠️  Não li a página de {it['nome']} ({e}); tento de novo na próxima leitura.")
                detalhe = {}
            if detalhe.get("data_publicacao_site"):
                h["primeira_vez"] = detalhe["data_publicacao_site"]   # data real: melhor que a estimativa
            h["data_publicacao_site"] = detalhe.get("data_publicacao_site") or h.get("data_publicacao_site")
            h["km"] = detalhe.get("km") if detalhe.get("km") is not None else h.get("km")
            h["documentacao_ok"] = detalhe.get("documentacao_ok") if detalhe.get("documentacao_ok") is not None else h.get("documentacao_ok")
            time.sleep(PAUSA_ENTRE_PAGINAS)
    if novas:
        avisar(f"   [>] {novas} moto(s) nova(s) no histórico: lendo a página de cada uma (data de publicação, km)...")
    for url, h in motos.items():
        if url not in presentes:
            h["ausente_desde"] = h.get("ausente_desde") or hoje
            h["ausente_ate"] = hoje
    historico["atualizado_em"] = hoje
    return historico


def sem_cache(url, marca):
    """O site guarda cada página da listagem em cache num horário diferente: lida assim, a listagem vem
    com buracos (motos somem ao mudar de página) e com anúncios já retirados. Um parâmetro inédito,
    o mesmo para todas as páginas da leitura, faz o site montar a versão atual."""
    return f"{url}{'&' if '?' in url else '?'}atualizado={marca}"


def baixar(url, tentativas=3):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (painel MR Motos)"})
    for tentativa in range(tentativas):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:   # sem cache o site monta a página na hora: demora mais
                return r.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            if e.code != 429 or tentativa == tentativas - 1:
                raise
            espera = e.headers.get("Retry-After") or ""   # acessos demais: o site diz quanto esperar
            time.sleep(min(int(espera) if espera.isdigit() else 60, 300) + 5)
        except (TimeoutError, urllib.error.URLError):   # site lento ou fora do ar por um instante
            if tentativa == tentativas - 1:
                raise
            time.sleep(30)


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
        retrato = int(time.time())   # o mesmo para todas as páginas: um retrato só do estoque
        primeira = baixar(sem_cache(URL_LISTA, retrato))
        total_paginas = min(MAX_PAGINAS, max([1] + [int(n) for n in RE_PAGINAS.findall(primeira)]))
        itens = ler_cards(primeira)
        for n in range(2, total_paginas + 1):
            time.sleep(PAUSA_ENTRE_PAGINAS)
            itens += ler_cards(baixar(sem_cache(URL_PAGINA.format(n=n), retrato)))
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
    historico = atualizar_historico(ler_json(HISTORICO_PATH), unicos, datetime.now().strftime("%Y-%m-%d"))
    gravar_json(HISTORICO_PATH, historico)
    sem_preco = sum(1 for i in unicos if i["preco"] is None)
    print(f"   [OK] {len(unicos)} motos em {total_paginas} página(s)"
          + (f" ({sem_preco} sem preço)" if sem_preco else "") + f" → {ESTOQUE_PATH}")


if __name__ == "__main__":
    main()
