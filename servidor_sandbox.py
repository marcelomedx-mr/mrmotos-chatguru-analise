# -*- coding: utf-8 -*-
"""
servidor_sandbox.py — Ambiente controlado de homologação (porta 8767 por padrão).

- Serve os arquivos de interface (HTML/CSS/JS) a partir de `sandbox_painel/` (sem tocar em `dashboard/` da produção 8080).
- Lê os dados reais do servidor em modo somente-leitura (`dashboard/data.js`, `dashboard/mensagens.js`,
  `estoque_central`, `historico_ia`, `operacao_local`, `vigiar`).
- Copia os registros da equipe (ARQUIVOS_COPIADOS: retomadas, retomados, vendas, metas, vendedores desligados e
  ajustes) para `sandbox_painel/_dados_teste/`, para que nenhum clique no sandbox altere `dados/` da produção.

LGPD (2026-11-08): login, senha, convite, chave e token nunca são copiados. Os logins do sandbox são de teste
(USUARIOS_TESTE), gravados a cada início em `usuarios_teste.json`, sem senha (o sandbox roda sem senha, só em
localhost). Com dados reais, a cópia não fica parada no disco: `_dados_teste/` (e o `juntado/` do SellFlux) é apagada
ao iniciar e ao sair (Ctrl+C, Ctrl+Break, SIGTERM). Processo derrubado à força (Gerenciador de Tarefas, parada do
preview) não roda nada ao sair: a cópia sai no próximo início ou com

    python servidor_sandbox.py --limpar          # apaga as cópias de dados reais e sai, sem subir o servidor

Dados sintéticos (sem nenhum dado pessoal, para desenvolver, revisar e tirar prints):

    python tests/sintetico.py sandbox_painel/_base_sintetica      # gera a base uma vez (IA simulada, sem Gemini)
    python servidor_sandbox.py --sintetico sandbox_painel/_base_sintetica

Nesse modo o painel lê `data.js`, `mensagens.js` e `dados/` da base sintética, as gravações vão para
`sandbox_painel/_dados_sintetico/` (ficam entre um uso e outro: não há dado real) e o estoque não consulta o Dossiê.
Pastas que começam com `_` nunca são servidas por HTTP.

Conversas do SellFlux (spec 010, só leitura), junto das da produção:

    python servidor_sandbox.py --porta 8767 --sellflux

A cada 10 min, `scripts/sandbox_sellflux.py` lê o SellFlux para `sandbox_painel/_base_sellflux/` e o sandbox junta as
conversas dessa base às da produção em `_base_sellflux/juntado/`. A produção não muda.
"""

import argparse
import atexit
import http.server
import json
import os
import hashlib
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta
from urllib.parse import unquote

import instagram_estoque
import saude_geral
import servidor
import visitas_site

BASE = os.path.dirname(os.path.abspath(__file__))
SANDBOX_DIR = os.path.join(BASE, "sandbox_painel")
REAL_DASHBOARD_DIR = os.path.join(BASE, "dashboard")   # no modo sintético, aponta para a base sintética
SANDBOX_DADOS_DIR = os.path.join(SANDBOX_DIR, "_dados_teste")
SINTETICO = False
# Conversas do SellFlux (spec 010): base do scripts/sandbox_sellflux.py; o sandbox junta as duas fontes em
# <base>/juntado/ (pasta com `_` no caminho: nunca servida diretamente) e passa a ler de lá
SELLFLUX_BASE = None
ORIGEM_DASHBOARD_DIR = None
SELLFLUX_INTERVALO = 10 * 60
_lock_juntado = threading.Lock()
_juntado = {"assinatura": None}
_sellflux_status = {"rodada_em": None, "codigo": None, "avisos": []}

# Registros da equipe que o sandbox copia de dados/ para gravar sem tocar na produção. Lista fechada (LGPD,
# 2026-11-08): login, senha, convite, chave e token nunca entram (tests/test_servidor_sandbox.py confere os nomes).
ARQUIVOS_COPIADOS = (
    "retomadas.json",
    "retomados.json",
    "vendas.json",
    "metas.json",
    "vendedores_inativos.json",
    "ajustes_leads.json",
    "avaliacao_contestacoes.json",   # spec 018: contestar/decidir no sandbox grava só na cópia
    "folgas.json", "horario_loja.json",   # spec 019: folgas e horário da loja editados pela tela, só na cópia
)
# Logins do sandbox: só de teste, gravados a cada início, sem senha (o sandbox roda sem senha e só em localhost)
ARQUIVO_USUARIOS = "usuarios_teste.json"
USUARIOS_TESTE = {
    "teste-gerente": {"gerente": True},
    "teste-equipe": {},
}
# Cópias de logins que versões antigas do sandbox deixavam na pasta de gravação: saem também da base sintética
LOGINS_ANTIGOS = ("painel_usuarios.json", "usuarios.json")
# Pastas com cópia de dados reais feitas por este processo: saem ao fechar (apagar_copias_reais)
_copias_reais = []


def _eh_link(caminho):
    return os.path.islink(caminho) or bool(getattr(os.path, "isjunction", lambda _: False)(caminho))


def apagar_pasta(pasta, tentativas=10, espera=0.3):
    """Apaga inteira uma pasta de cópia do sandbox (nome começando com `_`, ou o `juntado/` do SellFlux); qualquer
    outra é recusada. Link ou junção (a pasta ou algo dentro dela) sai sem levar o destino junto: shutil.rmtree não
    entra neles. No Windows um arquivo ainda aberto recusa por um instante: tenta de novo. True quando a pasta sumiu."""
    nome = os.path.basename(os.path.normpath(pasta))
    if not (nome.startswith("_") or nome == "juntado"):
        print(f"[sandbox] não apago {pasta}: não é uma pasta de cópia do sandbox.", flush=True)
        return False
    for tentativa in range(tentativas):
        if not os.path.lexists(pasta):
            return True
        try:
            if _eh_link(pasta):
                os.unlink(pasta)
            else:
                shutil.rmtree(pasta)
        except FileNotFoundError:
            return True
        except OSError:
            if tentativa + 1 < tentativas:
                time.sleep(espera)
    return not os.path.lexists(pasta)


def apagar_copias_reais(avisar=print):
    """Apaga as cópias de dados reais feitas por este processo (ao sair: finally do main e atexit). Pode repetir."""
    for pasta in list(_copias_reais):
        if apagar_pasta(pasta):
            _copias_reais.remove(pasta)
        else:
            avisar(f"[sandbox] ATENÇÃO: não consegui apagar a cópia de dados reais em {pasta}. "
                   "Apague com: python servidor_sandbox.py --limpar")


def _anotar_copia_real(pasta):
    """Começa do zero (a cópia de antes sai inteira) e anota a pasta para sair ao fechar."""
    if not apagar_pasta(pasta):
        sys.exit(f"Não consegui apagar a cópia anterior em {pasta} (outro sandbox aberto?). Feche-o e tente de novo.")
    if pasta not in _copias_reais:
        _copias_reais.append(pasta)


def gravar_usuarios_teste(caminho):
    criado = datetime.now().strftime("%Y-%m-%d %H:%M")
    tmp = caminho + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({nome: dict(u, criado_em=criado) for nome, u in USUARIOS_TESTE.items()}, f, ensure_ascii=False, indent=1)
    os.replace(tmp, caminho)


def preparar_dados_sandbox(origem_dados):
    """Pasta de gravação do sandbox: os ARQUIVOS_COPIADOS de `origem_dados` e os usuários de teste. Com dados reais,
    começa sempre do zero (inclusive os logins que versões antigas copiavam) e sai ao fechar. Na base sintética, as
    gravações de antes ficam."""
    if not SINTETICO:
        _anotar_copia_real(SANDBOX_DADOS_DIR)
    os.makedirs(SANDBOX_DADOS_DIR, exist_ok=True)
    for nome in LOGINS_ANTIGOS:
        if os.path.isfile(os.path.join(SANDBOX_DADOS_DIR, nome)):
            os.remove(os.path.join(SANDBOX_DADOS_DIR, nome))
    for nome in ARQUIVOS_COPIADOS:
        origem = os.path.join(origem_dados, nome)
        destino = os.path.join(SANDBOX_DADOS_DIR, nome)
        if os.path.exists(origem) and not os.path.exists(destino):
            shutil.copy2(origem, destino)
    gravar_usuarios_teste(os.path.join(SANDBOX_DADOS_DIR, ARQUIVO_USUARIOS))


def configurar(sintetico=None, sellflux=None):
    """Aponta o servidor para o sandbox. Com `sintetico`, lê a base gerada por tests/sintetico.py. Com `sellflux`
    (a base de scripts/sandbox_sellflux.py), junta as conversas do SellFlux às da produção (spec 010)."""
    global REAL_DASHBOARD_DIR, SANDBOX_DADOS_DIR
    origem_dados = os.path.join(BASE, "dados")
    if sintetico:
        sintetico = os.path.abspath(sintetico)
        if not os.path.exists(os.path.join(sintetico, "dashboard", "data.js")):
            sys.exit(f"Base sintética não encontrada em {sintetico}. Gere com: python tests/sintetico.py {sintetico}")
        global SINTETICO
        SINTETICO = True
        REAL_DASHBOARD_DIR = os.path.join(sintetico, "dashboard")
        SANDBOX_DADOS_DIR = os.path.join(SANDBOX_DIR, "_dados_sintetico")
        origem_dados = os.path.join(sintetico, "dados")
        servidor.DADOS_DIR = origem_dados
        servidor.BASE = sintetico                                # histórico da IA da base sintética
        # Nunca o Dossiê desta máquina: o retrato que o 00c gravou na base sintética (vendas e devoluções do RevendaMais,
        # dossiês aprovados). Sem ele, a Movimentação da loja e os cartões do Dossiê não apareciam no sandbox.
        central_sintetico = os.path.join(origem_dados, "estoque_central.json")
        servidor.estoque_central.retrato = lambda *a, **k: servidor.estoque_central.ler_json(central_sintetico)

    preparar_dados_sandbox(origem_dados)

    if sellflux:
        global SELLFLUX_BASE, ORIGEM_DASHBOARD_DIR
        SELLFLUX_BASE = os.path.abspath(sellflux)
        ORIGEM_DASHBOARD_DIR = REAL_DASHBOARD_DIR
        REAL_DASHBOARD_DIR = os.path.join(SELLFLUX_BASE, "juntado")
        _anotar_copia_real(REAL_DASHBOARD_DIR)    # a junção leva as conversas reais da produção: refeita e apagada
        garantir_juntado()

    # Redireciona a pasta de estáticos do painel para o sandbox, mantendo leitura real de data.js e mensagens.js
    servidor.DASHBOARD_DIR = SANDBOX_DIR
    servidor.RETOMADOS_PATH = os.path.join(SANDBOX_DADOS_DIR, "retomados.json")
    servidor.RETOMADAS_PATH = os.path.join(SANDBOX_DADOS_DIR, "retomadas.json")
    servidor.VENDAS_PATH = os.path.join(SANDBOX_DADOS_DIR, "vendas.json")
    servidor.METAS_PATH = os.path.join(SANDBOX_DADOS_DIR, "metas.json")
    servidor.VENDEDORES_INATIVOS_PATH = os.path.join(SANDBOX_DADOS_DIR, "vendedores_inativos.json")
    servidor.AJUSTES_PATH = os.path.join(SANDBOX_DADOS_DIR, "ajustes_leads.json")
    servidor.USUARIOS_PATH = os.path.join(SANDBOX_DADOS_DIR, ARQUIVO_USUARIOS)   # logins de teste, nunca os reais
    servidor.REGISTROS_LOG_PATH = os.path.join(SANDBOX_DADOS_DIR, "registros_log.jsonl")
    # contestações da avaliação (spec 018): contestar ou decidir no sandbox não pode gravar no dados/ de produção
    servidor.AVALIACAO_CONTESTACOES_PATH = os.path.join(SANDBOX_DADOS_DIR, "avaliacao_contestacoes.json")
    # Qualquer outra gravação do servidor (*_PATH: folgas, horário da loja, "copiou a mensagem" da spec 019 e as que
    # vierem) também vai para a pasta do sandbox, com o mesmo nome: esquecer uma gravava no dados/ de produção
    pasta = os.path.normcase(os.path.abspath(SANDBOX_DADOS_DIR))
    for nome in dir(servidor):
        valor = getattr(servidor, nome)
        if (nome.endswith("_PATH") and isinstance(valor, str)
                and not os.path.normcase(os.path.abspath(valor)).startswith(pasta + os.sep)):
            setattr(servidor, nome, os.path.join(SANDBOX_DADOS_DIR, os.path.basename(valor)))
    servidor.dados_painel = _dados_painel_real
    servidor.conversa = _conversa_real


def _objeto_js(texto, marcador=None):
    """O objeto JSON de um data.js ou mensagens.js gerado pelo 03."""
    inicio = texto.index("{", texto.index(marcador)) if marcador else texto.index("{")
    return json.loads(texto[inicio:texto.rstrip().rstrip(";").rindex("}") + 1])


def _ler_js(caminho, marcador=None):
    try:
        with open(caminho, encoding="utf-8") as f:
            return _objeto_js(f.read(), marcador)
    except (OSError, ValueError):
        return None


def _gravar_js(caminho, cabecalho, variavel, dados):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    tmp = caminho + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(cabecalho + variavel + " = ")
        json.dump(dados, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")
    os.replace(tmp, caminho)


def status_sellflux():
    """O que o painel mostra sobre a leitura do SellFlux: última varredura, falha (hora e motivo, sem dado de
    cliente) e quantas conversas. Lido do estado do leitor na base."""
    estado = {}
    try:
        with open(os.path.join(SELLFLUX_BASE, "dados", "sellflux_estado.json"), encoding="utf-8") as f:
            estado = json.load(f)
    except (OSError, ValueError, TypeError):
        pass
    return {"lido_em": estado.get("varredura_em"), "falha": estado.get("ultima_falha"),
            "conversas": len(estado.get("conversas") or {}), "rodada_em": _sellflux_status["rodada_em"]}


def garantir_juntado():
    """Refaz <base>/juntado/data.js e mensagens.js quando a produção ou a base do SellFlux mudam: as conversas e as
    mensagens das duas fontes juntas, o resto (estoque, ranking de templates) da produção. Os números são
    recalculados no navegador a partir das conversas, então juntar a lista basta."""
    if not SELLFLUX_BASE:
        return
    fontes = [os.path.join(ORIGEM_DASHBOARD_DIR, "data.js"), os.path.join(ORIGEM_DASHBOARD_DIR, "mensagens.js"),
              os.path.join(SELLFLUX_BASE, "dashboard", "data.js"), os.path.join(SELLFLUX_BASE, "dashboard", "mensagens.js"),
              os.path.join(SELLFLUX_BASE, "dados", "sellflux_estado.json")]
    assinatura = []
    for caminho in fontes:
        try:
            st = os.stat(caminho)
            assinatura.append((caminho, st.st_mtime_ns, st.st_size))
        except OSError:
            assinatura.append((caminho, None, None))
    assinatura = tuple(assinatura)
    with _lock_juntado:
        destino = os.path.join(SELLFLUX_BASE, "juntado")
        if _juntado["assinatura"] == assinatura and os.path.exists(os.path.join(destino, "data.js")):
            return
        producao = _ler_js(fontes[0]) or {"meta": {}, "conversas": []}
        sellflux = _ler_js(fontes[2]) or {"conversas": []}
        ids = {c.get("id") for c in producao.get("conversas", [])}
        conversas = producao.get("conversas", []) + [c for c in sellflux.get("conversas", []) if c.get("id") not in ids]
        meta = dict(producao.get("meta") or {})
        referencias = [r for r in ((producao.get("meta") or {}).get("data_referencia_iso"),
                                   (sellflux.get("meta") or {}).get("data_referencia_iso")) if r]
        meta.update(total_conversas=len(conversas), sellflux=status_sellflux(),
                    chatguru_ate=(producao.get("meta") or {}).get("chatguru_ate")
                    or (producao.get("meta") or {}).get("data_referencia_iso"))
        if referencias:
            meta["data_referencia_iso"] = max(referencias)
        dados = dict(producao, meta=meta, conversas=conversas)
        _gravar_js(os.path.join(destino, "data.js"), "// Sandbox: produção + SellFlux (servidor_sandbox.py --sellflux)\n",
                   "const DASHBOARD_DATA", dados)
        mensagens = dict(_ler_js(fontes[1], "window.MENSAGENS") or {})
        for cid, msgs in (_ler_js(fontes[3], "window.MENSAGENS") or {}).items():
            mensagens.setdefault(cid, msgs)
        _gravar_js(os.path.join(destino, "mensagens.js"), "// Sandbox: produção + SellFlux (servidor_sandbox.py --sellflux)\n",
                   "window.MENSAGENS", mensagens)
        _juntado["assinatura"] = assinatura


def rodada_sellflux(executar=subprocess.run):
    """Uma rodada do scripts/sandbox_sellflux.py na base e a junção. Só contagens e avisos no console."""
    r = executar([sys.executable, os.path.join(BASE, "scripts", "sandbox_sellflux.py"), "--base", SELLFLUX_BASE],
                 cwd=BASE, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20 * 60)
    _sellflux_status.update(rodada_em=time.strftime("%Y-%m-%dT%H:%M:%S"), codigo=r.returncode,
                            avisos=[l.strip() for l in (r.stdout or "").splitlines() if l.strip()][-5:])
    garantir_juntado()
    return r.returncode


def laco_sellflux(parar, intervalo=SELLFLUX_INTERVALO, avisar=print):
    """Lê o SellFlux a cada 10 minutos enquanto o sandbox estiver no ar. Uma falha não derruba o laço."""
    while not parar.is_set():
        try:
            codigo = rodada_sellflux()
            avisar(f"[sellflux] {time.strftime('%H:%M:%S')} código {codigo}: {' | '.join(_sellflux_status['avisos'][-2:])}")
        except Exception as e:   # o sandbox continua no ar com a última junção
            avisar(f"[sellflux] {time.strftime('%H:%M:%S')} erro: {type(e).__name__}")
        parar.wait(intervalo)


def _dados_painel_real():
    garantir_juntado()
    caminho = os.path.join(REAL_DASHBOARD_DIR, "data.js")
    try:
        st = os.stat(caminho)
    except OSError:
        return {"conversas": []}
    assinatura = (caminho, st.st_mtime_ns, st.st_size)
    with servidor._lock_arquivos:
        if servidor._cache_painel["assinatura"] != assinatura:
            try:
                with open(caminho, encoding="utf-8") as f:
                    txt = f.read()
                dados = json.loads(txt[txt.index("{"):txt.rstrip().rstrip(";").rindex("}") + 1])
            except (OSError, ValueError):
                return {"conversas": []}
            servidor._cache_painel.update(assinatura=assinatura, dados=dados)
        return dict(servidor._cache_painel["dados"])


def _conversa_real(chat_id):
    garantir_juntado()
    caminho = os.path.join(REAL_DASHBOARD_DIR, "mensagens.js")
    try:
        mtime = os.path.getmtime(caminho)
    except OSError:
        return []
    with servidor._lock_arquivos:
        if servidor._cache_mensagens["mtime"] != mtime:
            with open(caminho, "r", encoding="utf-8") as f:
                texto = f.read()
            inicio = texto.index("{", texto.index("window.MENSAGENS"))
            servidor._cache_mensagens.update(
                mtime=mtime,
                dados=json.loads(texto[inicio:texto.rstrip().rstrip(";").rindex("}") + 1]),
            )
        return servidor._cache_mensagens["dados"].get(chat_id, [])


# ── Procura no site (visitas, WhatsApp, simulações por anúncio) ──
# Só no sandbox por enquanto. A leitura real vai para a pasta de dados do sandbox (nunca para dados/).
VISITAS_SEGUNDOS = 15 * 60
_visitas = {"ate": 0.0, "dados": None}
_lock_visitas = threading.Lock()


def _slug_do_link(url):
    partes = [p for p in (url or "").split("?")[0].split("/") if p]
    return partes[-1] if len(partes) >= 2 and partes[-2] in ("motos", "produtos") else None


def visitas_sinteticas():
    """Números inventados (estáveis) para as motos da base sintética: servem para desenhar e testar a tela."""
    try:
        with open(os.path.join(servidor.DADOS_DIR, "estoque.json"), encoding="utf-8") as f:
            itens = json.load(f).get("itens", [])
    except (OSError, ValueError):
        itens = []
    resposta = {"motos": []}
    for it in itens:
        slug = _slug_do_link(it.get("url"))
        if not slug:
            continue
        h = hashlib.sha256(slug.encode()).digest()
        v7 = h[0] % 60
        resposta["motos"].append({"slug": slug, "visitas7d": v7, "whatsapp7d": v7 * (h[1] % 20) // 100,
                                  "simulacoes7d": v7 * (h[2] % 10) // 100, "visitas30d": v7 * 3 + h[3] % 40,
                                  "whatsapp30d": (v7 * 3) * (h[1] % 20) // 100, "simulacoes30d": (v7 * 3) * (h[2] % 10) // 100})
    return visitas_site.normalizar(resposta)


def visitas_ao_vivo():
    """Última leitura da procura no site, relida a cada 15 minutos. Sem senha ou sem internet: a última guardada."""
    with _lock_visitas:
        if _visitas["dados"] is not None and time.monotonic() < _visitas["ate"]:
            return _visitas["dados"]
        if SINTETICO:
            dados, erro = visitas_sinteticas(), None
        else:
            dados, erro = visitas_site.atualizar(SANDBOX_DADOS_DIR)
        resposta = dict(dados or {"lido_em": None, "motos": {}}, erro=erro, sintetico=SINTETICO)
        _visitas.update(ate=time.monotonic() + VISITAS_SEGUNDOS, dados=resposta)
        return resposta


# ── Instagram de cada moto (posts, dias sem post, soma das visualizações), lido do ig-intel (specs/008, T12) ──
# Só no sandbox por enquanto. A leitura real vai para a pasta de dados do sandbox (nunca para dados/).
INSTAGRAM_SEGUNDOS = 10 * 60
_instagram = {"ate": 0.0, "dados": None}
_lock_instagram = threading.Lock()


def instagram_sintetico():
    """Números inventados (estáveis) para as motos da base sintética, no formato da rota do ig-intel.
    A base sintética ainda não tem o código da moto: o card acha os números pelo endereço do anúncio."""
    try:
        with open(os.path.join(servidor.DADOS_DIR, "estoque_central.json"), encoding="utf-8") as f:
            motos = json.load(f).get("motos", [])
    except (OSError, ValueError):
        motos = []
    hoje = time.strftime("%Y-%m-%d")
    itens = []
    for i, m in enumerate(motos):
        url = m.get("url") or ""
        if not url:
            continue
        h = hashlib.sha256(url.encode()).digest()
        posts = h[0] % 9
        dias = h[1] % 40
        ultimo = time.strftime("%Y-%m-%d", time.localtime(time.time() - dias * 86400)) if posts else None
        itens.append({"code": f"MR29{i:03d}", "posts": posts, "last_post_day": ultimo,
                      "days_without_post": dias if posts else 30 + h[1] % 20,
                      "views": posts * (500 + (h[2] * 37) % 4000) if posts else None,
                      "reach": posts * (300 + (h[3] * 29) % 2500) if posts else None, "ad_url": url,
                      "best_post": {"permalink": f"https://www.instagram.com/reel/SINT{i:03d}/"} if posts else None})
    return instagram_estoque.normalizar({"source": {"read_at": hoje + "T09:00:00.000Z"}, "items": itens})


def instagram_ao_vivo():
    """Última leitura do Instagram do estoque, relida a cada 10 minutos. Sem token ou ig-intel fora: a última guardada."""
    with _lock_instagram:
        if _instagram["dados"] is not None and time.monotonic() < _instagram["ate"]:
            return _instagram["dados"]
        if SINTETICO:
            dados, erro = instagram_sintetico(), None
        else:
            dados, erro = instagram_estoque.atualizar(SANDBOX_DADOS_DIR)
        resposta = dict(dados or {"lido_em": None, "motos": {}, "por_anuncio": {}}, erro=erro, sintetico=SINTETICO)
        _instagram.update(ate=time.monotonic() + INSTAGRAM_SEGUNDOS, dados=resposta)
        return resposta


# ── Ficha da moto (pedido do dono, 2026-10-28): todos os posts de uma moto e a capa de cada um, lidos do ig-intel
# só quando a ficha abre. A leitura que deu certo vale 10 minutos; a que falhou, 1 minuto (para tentar de novo logo).
POSTS_SEGUNDOS, POSTS_ERRO_SEGUNDOS = 10 * 60, 60
CAPAS_MAX, CAPAS_SEGUNDOS = 300, 60 * 60
_posts, _capas = {}, {}
_lock_posts = threading.Lock()
ROTA_POSTS = re.compile(r"^/api/instagram-estoque/(MR\d{5})/posts$")
ROTA_CAPA = re.compile(r"^/api/instagram-estoque/capa/([1-9]\d{0,11})$")


def posts_sinteticos(codigo):
    """Posts inventados (estáveis) para uma moto da base sintética: tantos quantos o card mostra, sem capa."""
    moto = (instagram_sintetico().get("motos") or {}).get(codigo)
    if not moto:
        return {"codigo": codigo, "posts": []}
    tipos = ("reel", "carousel", "image")
    itens = []
    for k in range(moto["posts"]):
        h = hashlib.sha256(f"{codigo}-{k}".encode()).digest()
        dia = time.strftime("%Y-%m-%d", time.localtime(time.time() - (moto["dias_sem_post"] + k * 9) * 86400))
        itens.append({"post_id": int.from_bytes(h[:3], "big") + 1, "permalink": f"https://www.instagram.com/p/SINT{codigo}{k}/",
                      "media_type": tipos[h[0] % 3], "published_day": dia, "views": 300 + h[1] * 40,
                      "reach": 200 + h[2] * 25, "lift": round(0.3 + h[3] / 100, 2), "lift_age": "D7" if k else "D3",
                      "lift_is_provisional": k == 0, "has_thumbnail": False})
    return instagram_estoque.normalizar_posts({"items": itens}, codigo)


def posts_ao_vivo(codigo):
    with _lock_posts:
        guardado = _posts.get(codigo)
        if guardado and time.monotonic() < guardado[0]:
            return guardado[1]
    if SINTETICO:
        dados, erro = posts_sinteticos(codigo), None
    else:
        dados, erro = instagram_estoque.posts_da_moto(codigo)
    resposta = dict(dados or {"codigo": codigo, "posts": []}, erro=erro, sintetico=SINTETICO)
    with _lock_posts:
        if len(_posts) > 500:
            _posts.clear()
        _posts[codigo] = (time.monotonic() + (POSTS_ERRO_SEGUNDOS if erro else POSTS_SEGUNDOS), resposta)
    return resposta


def capa_ao_vivo(post_id):
    """A capa do post pelo ig-intel (com o token do painel, que não vai para o navegador), guardada 1 hora."""
    with _lock_posts:
        guardada = _capas.get(post_id)
        if guardada and time.monotonic() < guardada[0]:
            return guardada[1]
    chave = None if SINTETICO else instagram_estoque.token()
    capa = instagram_estoque.buscar_capa(chave, post_id) if chave else None
    if capa:
        with _lock_posts:
            if len(_capas) >= CAPAS_MAX:
                _capas.pop(next(iter(_capas)))   # sai a mais antiga
            _capas[post_id] = (time.monotonic() + CAPAS_SEGUNDOS, capa)
    return capa


def saude_sintetica():
    """Tela de Saúde no modo sintético: sistemas e horários inventados (não consulta Dossiê, IG Intel nem site)."""
    agora = saude_geral.agora()

    def h(horas):
        return agora - timedelta(hours=horas)

    f = saude_geral.fonte
    locais = [
        {"sistema": "painel", "versao": 1, "gerado_em": saude_geral.iso(agora), "fontes": [
            f("rodada", h(0.5), prazo_horas=26), f("classificacao_ia", h(0.5), mensagem="parte das conversas ficou para a próxima rodada", prazo_horas=26),
            f("sellflux", h(0.1), prazo_horas=0.5), f("respostas_zernio", h(0.3), prazo_horas=2), f("estoque_dossie", h(0.2), prazo_horas=3)]},
        {"sistema": "backup", "versao": 1, "gerado_em": saude_geral.iso(h(13)), "fontes": [
            f("diario", h(13), prazo_horas=26), f("midia_semanal", h(200), prazo_horas=170)]},
        {"sistema": "dossie", "versao": 1, "gerado_em": saude_geral.iso(agora), "fontes": [
            f("rodada", h(1), prazo_horas=3), f("site", h(1), prazo_horas=6), f("revendamais", h(3), h(1), "última execução com erro", 6),
            f("backup", h(10), prazo_horas=26), f("fila", h(0))]},
        {"sistema": "ig-intel", "versao": 1, "gerado_em": saude_geral.iso(agora), "fontes": [
            f("agendador", h(0)), f("posts", h(0.5), prazo_horas=3), f("token_zernio", h(20), prazo_horas=26),
            f("publicacao_reels", None, prazo_horas=1)]},
        {"sistema": "site", "versao": 1, "gerado_em": saude_geral.iso(agora), "fontes": [
            f("responde", agora, prazo_horas=1), f("estoque_publicado", h(40))]},
    ]
    return saude_geral.geral({}, locais, agora)


def caminho_privado(caminho_url):
    """Pastas e arquivos com `_` no início (cópias de dados, base sintética) não saem por HTTP."""
    caminho = unquote(caminho_url.split("?", 1)[0].split("#", 1)[0]).replace("\\", "/")
    return any(p.startswith("_") for p in caminho.split("/"))


class SandboxHandler(servidor.PainelHandler):
    sem_senha = True

    def __init__(self, *args, **kwargs):
        http.server.SimpleHTTPRequestHandler.__init__(self, *args, directory=SANDBOX_DIR, **kwargs)

    def do_GET(self):
        if self.path.split("?")[0] == "/api/visitas-site":
            if not self._checar_acesso():
                return
            return self._json(200, visitas_ao_vivo())
        if self.path.split("?")[0] == "/api/instagram-estoque":
            if not self._checar_acesso():
                return
            return self._json(200, instagram_ao_vivo())
        if SINTETICO and self.path.split("?")[0] == "/api/saude/geral":
            if not self._checar_acesso():
                return
            if not self._eh_gerente():
                return self._json(403, {"erro": "Somente o gerente consulta a saúde dos sistemas."})
            return self._json(200, saude_sintetica())
        posts, capa = ROTA_POSTS.match(self.path.split("?")[0]), ROTA_CAPA.match(self.path.split("?")[0])
        if posts or capa:
            if not self._checar_acesso():
                return
            if posts:
                return self._json(200, posts_ao_vivo(posts[1]))
            imagem = capa_ao_vivo(int(capa[1]))
            if not imagem:
                return self._json(404, {"erro": "capa indisponível"})
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(imagem)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(imagem)
            return
        return super().do_GET()

    def translate_path(self, path):
        if caminho_privado(path):
            return os.path.join(SANDBOX_DIR, "nao-existe")
        # data.js e mensagens.js não saem do disco: o servidor monta data.js pela rota, por papel, a partir de
        # _dados_painel_real, e mensagens.js não sai para ninguém (etapa 7c da spec 016)
        return super().translate_path(path)


def _encerrar_por_sinal(numero, _quadro):
    """Ctrl+Break (Windows) ou SIGTERM: sai pelo caminho normal, que apaga a cópia dos dados reais."""
    raise SystemExit(0)


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description="Servidor Sandbox MR Motos (porta 8767)")
    ap.add_argument("--porta", type=int, default=8767)
    ap.add_argument("--sintetico", metavar="PASTA", help="base gerada por tests/sintetico.py (sem dados pessoais)")
    ap.add_argument("--sellflux", nargs="?", const=os.path.join(SANDBOX_DIR, "_base_sellflux"), metavar="PASTA",
                    help="junta as conversas do SellFlux (lidas a cada 10 min, spec 010) às da produção")
    ap.add_argument("--limpar", action="store_true",
                    help="apaga as cópias de dados reais (_dados_teste/ e o juntado/ do SellFlux) e sai, sem subir o servidor")
    args = ap.parse_args()
    if args.limpar:
        pastas = (SANDBOX_DADOS_DIR, os.path.join(args.sellflux or os.path.join(SANDBOX_DIR, "_base_sellflux"), "juntado"))
        sobrou = [p for p in pastas if not apagar_pasta(p)]
        print("Cópias de dados reais do sandbox apagadas." if not sobrou else f"Não consegui apagar: {', '.join(sobrou)}")
        if sobrou:
            sys.exit(1)
        return
    if args.sellflux and args.sintetico:
        sys.exit("--sellflux é só com os dados reais (sem --sintetico).")
    configurar(args.sintetico, args.sellflux)
    if _copias_reais:
        atexit.register(apagar_copias_reais)
        for nome in ("SIGTERM", "SIGBREAK"):
            if hasattr(signal, nome):
                signal.signal(getattr(signal, nome), _encerrar_por_sinal)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", args.porta), SandboxHandler)
    if args.sellflux:
        threading.Thread(target=laco_sellflux, args=(threading.Event(),), daemon=True).start()
    origem = "dados sintéticos" if args.sintetico else "dados reais em leitura" + (" + SellFlux" if args.sellflux else "")
    destino = SANDBOX_DADOS_DIR + ("" if args.sintetico else ", apagada ao sair")
    print(f"🧪 Sandbox MR Motos no ar em http://localhost:{args.porta} ({origem}, gravações isoladas em {destino})", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nSandbox encerrado.")
    finally:
        srv.server_close()
        apagar_copias_reais()


if __name__ == "__main__":
    main()
