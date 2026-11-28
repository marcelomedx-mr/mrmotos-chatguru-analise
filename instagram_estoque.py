# -*- coding: utf-8 -*-
"""Instagram de cada moto do estoque: posts, último post, dias sem post e a soma das visualizações (specs/008, T12).

Lê a rota do ig-intel (GET http://127.0.0.1:8787/api/stock/vehicles?state=estoque, token de leitura) e guarda a última
leitura em instagram_estoque.json. O ig-intel é o dono do vínculo post ↔ código da moto (../DADOS.md): o Painel só
mostra o que ele devolve, ligado pelo código (MR21001) ou, sem código, pelo endereço do anúncio. São só números
públicos dos posts: nenhum dado de cliente, placa ou id do RevendaMais.

O token fica na variável de ambiente MRMOTOS_IGINTEL_TOKEN_PAINEL do usuário do Windows (setx), criado pelo dono com
`ig-intel token create painel` (escopo read); nunca no código, em arquivo versionado ou em log. Sem ele, ou com o
ig-intel fora do ar, vale a última leitura guardada, com o motivo e a hora (DADOS.md, seção 4).

    python instagram_estoque.py            # lê o ig-intel agora e grava dados/instagram_estoque.json

Na ficha da moto (painel lateral), os posts de uma moto e a capa de cada post são lidos na hora, só quando a ficha
abre (posts_da_moto, buscar_capa): GET /api/stock/vehicles/<código>/posts e GET /api/posts/<id>/thumb.
"""

import json
import math
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
DADOS_DIR = os.path.join(BASE, "dados")
ARQUIVO = "instagram_estoque.json"
URL = os.environ.get("MRMOTOS_IGINTEL_URL") or "http://127.0.0.1:8787/api/stock/vehicles?state=estoque"
API = URL[:URL.index("/api/") + 4] if "/api/" in URL else "http://127.0.0.1:8787/api"
VAR_TOKEN = "MRMOTOS_IGINTEL_TOKEN_PAINEL"
RE_CODIGO = re.compile(r"^MR\d{5}$")
RE_POST = re.compile(r"^[1-9]\d{0,11}$")
INSTAGRAM = "https://www.instagram.com/"
SITE_LOJA = "https://mrmotos.com.br/"
TIPOS = ("reel", "video", "carousel", "image")
IDADES = ("D1", "D3", "D7", "D30")
CAPA_MAX = 2 * 1024 * 1024


def token():
    """setx grava no registro do usuário; terminais e serviços abertos antes não enxergam a variável."""
    if os.environ.get(VAR_TOKEN):
        return os.environ[VAR_TOKEN]
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                return winreg.QueryValueEx(k, VAR_TOKEN)[0]
        except OSError:
            pass
    return None


def _inteiro(v):
    if v is None or isinstance(v, bool):
        return None
    try:
        return max(0, int(v))
    except (TypeError, ValueError):
        return None


def _dia(v):
    return v if isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) else None


def normalizar(resposta, lido_em=None):
    """Resposta do ig-intel → {lido_em, estoque_lido_em, motos: {codigo: números}, por_anuncio: {link: codigo}}.

    Descarta o que não for código válido; só aceita link do Instagram (melhor post) e do site da loja (anúncio)."""
    motos, por_anuncio = {}, {}
    for v in (resposta or {}).get("items") or []:
        codigo = str(v.get("code") or "")
        if not RE_CODIGO.fullmatch(codigo):
            continue
        melhor = v.get("best_post") or {}
        link = melhor.get("permalink") if isinstance(melhor, dict) else None
        motos[codigo] = {
            "posts": _inteiro(v.get("posts")) or 0,
            "ultimo_post": _dia(v.get("last_post_day")),
            "dias_sem_post": _inteiro(v.get("days_without_post")),
            "views": _inteiro(v.get("views")),
            "alcance": _inteiro(v.get("reach")),
            "melhor_post": link if isinstance(link, str) and link.startswith(INSTAGRAM) else None,
        }
        anuncio = v.get("ad_url")
        if isinstance(anuncio, str) and anuncio.startswith(SITE_LOJA):
            por_anuncio[anuncio] = codigo
    fonte = (resposta or {}).get("source") or {}
    return {
        "lido_em": lido_em or datetime.now().strftime("%Y-%m-%dT%H:%M"),
        "estoque_lido_em": fonte.get("read_at"),      # quando o ig-intel leu os códigos do Dossiê
        "estoque_erro_em": fonte.get("error_at"),     # a última leitura do Dossiê pelo ig-intel falhou
        "motos": motos,
        "por_anuncio": por_anuncio,
    }


def buscar(chave, url=URL, timeout=15):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {chave}", "User-Agent": "MRMotos-Painel/1.0"})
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


def atualizar(dados_dir=DADOS_DIR, url=URL):
    """Lê o ig-intel e grava. Devolve (dados, erro): sem token ou com falha, a última leitura guardada e o motivo."""
    chave = token()
    if not chave:
        return ler(dados_dir), f"variável {VAR_TOKEN} não definida"
    try:
        dados = buscar(chave, url)
    except Exception as e:   # ig-intel fora do ar, token revogado: o painel segue com a última leitura
        codigo = getattr(e, "code", None)
        return ler(dados_dir), f"não consegui consultar o ig-intel às {datetime.now():%H:%M} ({codigo or type(e).__name__})"
    gravar(dados, dados_dir)
    return dados, None


# ── Ficha da moto: todos os posts de uma moto e a capa de cada um ──

def _lift(v):
    if v is None or isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return round(f, 2) if math.isfinite(f) and f >= 0 else None


def normalizar_posts(resposta, codigo):
    """Posts de uma moto, do mais novo ao mais antigo (a ordem do ig-intel), só com links do Instagram.

    "mais_visto" marca o post de maior alcance (pessoas diferentes que viram, o único número que dá para comparar
    entre reels e carrossel); empate fica com o de mais visualizações e depois com o mais novo. Com um post só,
    nenhum é marcado. A capa sai pelo servidor do painel, que guarda o token do ig-intel."""
    posts = []
    for p in (resposta or {}).get("items") or []:
        pid = p.get("post_id")
        if isinstance(pid, bool) or not isinstance(pid, int) or not RE_POST.fullmatch(str(pid)):
            continue
        link = p.get("permalink")
        posts.append({
            "id": pid,
            "link": link if isinstance(link, str) and link.startswith(INSTAGRAM) else None,
            "tipo": p.get("media_type") if p.get("media_type") in TIPOS else None,
            "dia": _dia(p.get("published_day")),
            "views": _inteiro(p.get("views")),
            "alcance": _inteiro(p.get("reach")),
            "lift": _lift(p.get("lift")),
            "lift_idade": p.get("lift_age") if p.get("lift_age") in IDADES else None,
            "provisorio": p.get("lift_is_provisional") is True,
            "capa": f"/api/instagram-estoque/capa/{pid}" if p.get("has_thumbnail") is True else None,
            "mais_visto": False,
        })
    com_numero = [p for p in posts if p["alcance"] or p["views"]]
    if len(posts) >= 2 and com_numero:
        # max fica com o primeiro dos empatados: na ordem do ig-intel, o mais novo
        max(com_numero, key=lambda p: (p["alcance"] or 0, p["views"] or 0, p["dia"] or ""))["mais_visto"] = True
    return {"codigo": codigo, "posts": posts}


def _pedido(chave, endereco):
    return urllib.request.Request(endereco, headers={"Authorization": f"Bearer {chave}", "User-Agent": "MRMotos-Painel/1.0"})


def buscar_posts(chave, codigo, api=None, timeout=10):
    if not RE_CODIGO.fullmatch(codigo or ""):
        raise ValueError("código de moto inválido")
    with urllib.request.urlopen(_pedido(chave, f"{api or API}/stock/vehicles/{codigo}/posts"), timeout=timeout) as r:
        return normalizar_posts(json.loads(r.read().decode("utf-8")), codigo)


def posts_da_moto(codigo, api=None):
    """(dados, erro). Código que o ig-intel não conhece (404) volta sem posts e sem erro."""
    if not RE_CODIGO.fullmatch(codigo or ""):
        return None, "código de moto inválido"
    chave = token()
    if not chave:
        return None, f"variável {VAR_TOKEN} não definida"
    try:
        return buscar_posts(chave, codigo, api), None
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {"codigo": codigo, "posts": []}, None
        return None, f"não consegui consultar o ig-intel às {datetime.now():%H:%M} ({e.code})"
    except Exception as e:   # ig-intel fora do ar: a ficha diz o motivo, sem o token
        return None, f"não consegui consultar o ig-intel às {datetime.now():%H:%M} ({type(e).__name__})"


def buscar_capa(chave, post_id, api=None, timeout=10):
    """A capa (JPEG) de um post, ou None se o ig-intel não tiver, mandar outra coisa ou passar de CAPA_MAX."""
    if not RE_POST.fullmatch(str(post_id)):
        raise ValueError("post inválido")
    try:
        with urllib.request.urlopen(_pedido(chave, f"{api or API}/posts/{post_id}/thumb"), timeout=timeout) as r:
            if not (r.headers.get("Content-Type") or "").startswith("image/jpeg"):
                return None
            corpo = r.read(CAPA_MAX + 1)
    except Exception:   # capa indisponível ou ig-intel fora: a ficha mostra o ícone no lugar
        return None
    return corpo if len(corpo) <= CAPA_MAX and corpo.startswith(b"\xff\xd8\xff") else None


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
    print(f"✅ Instagram do estoque lido: {len(m)} moto(s), {sum(x['posts'] for x in m.values())} post(s) ligados.")
