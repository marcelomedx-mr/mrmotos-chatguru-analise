# -*- coding: utf-8 -*-
# ATENÇÃO (LGPD): A pasta `sandbox_painel/_dados_teste/` guarda dados pessoais e credenciais
# (incluindo logins/usuários e ajustes copiados de `dados/`) e DEVE SER APAGADA ao fim dos testes.
"""
servidor_sandbox.py — Ambiente controlado de homologação (porta 8767 por padrão).

- Serve os arquivos de interface (HTML/CSS/JS) a partir de `sandbox_painel/` (sem tocar em `dashboard/` da produção 8080).
- Lê os dados reais do servidor em modo somente-leitura (`dashboard/data.js`, `dashboard/mensagens.js`,
  `estoque_central`, `historico_ia`, `operacao_local`, `vigiar`).
- Clona o estado inicial de `retomadas.json`, `retomados.json`, `vendas.json`, `metas.json`,
  `vendedores_inativos.json`, `ajustes_leads.json` e `usuarios.json` para `sandbox_painel/_dados_teste/`,
  garantindo que qualquer clique ou teste de gravação no ambiente de homologação NUNCA altere os
  arquivos reais de produção em `dados/`.
- AVISO IMPORTANTE: `sandbox_painel/_dados_teste/` armazena dados pessoais (incluindo logins/ajustes copiados)
  e deve ser integralmente apagado ao término da homologação.

Dados sintéticos (sem nenhum dado pessoal, para desenvolver, revisar e tirar prints):

    python tests/sintetico.py sandbox_painel/_base_sintetica      # gera a base uma vez (IA simulada, sem Gemini)
    python servidor_sandbox.py --sintetico sandbox_painel/_base_sintetica

Nesse modo o painel lê `data.js`, `mensagens.js` e `dados/` da base sintética, as gravações vão para
`sandbox_painel/_dados_sintetico/` e o estoque não consulta o Dossiê. Pastas que começam com `_` nunca
são servidas por HTTP.
"""

import argparse
import http.server
import json
import os
import hashlib
import shutil
import sys
import threading
import time
from urllib.parse import unquote

import servidor
import visitas_site

BASE = os.path.dirname(os.path.abspath(__file__))
SANDBOX_DIR = os.path.join(BASE, "sandbox_painel")
REAL_DASHBOARD_DIR = os.path.join(BASE, "dashboard")   # no modo sintético, aponta para a base sintética
SANDBOX_DADOS_DIR = os.path.join(SANDBOX_DIR, "_dados_teste")
SINTETICO = False

ARQUIVOS_COPIADOS = (
    "retomadas.json",
    "retomados.json",
    "vendas.json",
    "metas.json",
    "vendedores_inativos.json",
    "ajustes_leads.json",
    "painel_usuarios.json",
    "usuarios.json",
)


def preparar_dados_sandbox(origem_dados):
    os.makedirs(SANDBOX_DADOS_DIR, exist_ok=True)
    for nome in ARQUIVOS_COPIADOS:
        origem = os.path.join(origem_dados, nome)
        destino = os.path.join(SANDBOX_DADOS_DIR, nome)
        if os.path.exists(origem) and not os.path.exists(destino):
            shutil.copy2(origem, destino)


def configurar(sintetico=None):
    """Aponta o servidor para o sandbox. Com `sintetico`, lê a base gerada por tests/sintetico.py."""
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

    # Redireciona a pasta de estáticos do painel para o sandbox, mantendo leitura real de data.js e mensagens.js
    servidor.DASHBOARD_DIR = SANDBOX_DIR
    servidor.RETOMADOS_PATH = os.path.join(SANDBOX_DADOS_DIR, "retomados.json")
    servidor.RETOMADAS_PATH = os.path.join(SANDBOX_DADOS_DIR, "retomadas.json")
    servidor.VENDAS_PATH = os.path.join(SANDBOX_DADOS_DIR, "vendas.json")
    servidor.METAS_PATH = os.path.join(SANDBOX_DADOS_DIR, "metas.json")
    servidor.VENDEDORES_INATIVOS_PATH = os.path.join(SANDBOX_DADOS_DIR, "vendedores_inativos.json")
    servidor.AJUSTES_PATH = os.path.join(SANDBOX_DADOS_DIR, "ajustes_leads.json")
    servidor.USUARIOS_PATH = os.path.join(SANDBOX_DADOS_DIR, "painel_usuarios.json")
    servidor.REGISTROS_LOG_PATH = os.path.join(SANDBOX_DADOS_DIR, "registros_log.jsonl")
    servidor.dados_painel = _dados_painel_real
    servidor.conversa = _conversa_real


def _dados_painel_real():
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
        return super().do_GET()

    def translate_path(self, path):
        if caminho_privado(path):
            return os.path.join(SANDBOX_DIR, "nao-existe")
        traduzido = super().translate_path(path)
        nome = os.path.basename(traduzido)
        if nome in ("data.js", "mensagens.js") and not self._carteira():
            return os.path.join(REAL_DASHBOARD_DIR, nome)
        return traduzido


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description="Servidor Sandbox MR Motos (porta 8767)")
    ap.add_argument("--porta", type=int, default=8767)
    ap.add_argument("--sintetico", metavar="PASTA", help="base gerada por tests/sintetico.py (sem dados pessoais)")
    args = ap.parse_args()
    configurar(args.sintetico)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", args.porta), SandboxHandler)
    origem = "dados sintéticos" if args.sintetico else "dados reais em leitura"
    print(f"🧪 Sandbox MR Motos no ar em http://localhost:{args.porta} ({origem}, gravações isoladas em {SANDBOX_DADOS_DIR})", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nSandbox encerrado.")


if __name__ == "__main__":
    main()
