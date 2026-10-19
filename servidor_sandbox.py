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
"""

import argparse
import http.server
import json
import os
import shutil
import sys

import servidor

BASE = os.path.dirname(os.path.abspath(__file__))
REAL_DASHBOARD_DIR = os.path.join(BASE, "dashboard")
SANDBOX_DIR = os.path.join(BASE, "sandbox_painel")
SANDBOX_DADOS_DIR = os.path.join(SANDBOX_DIR, "_dados_teste")


def preparar_dados_sandbox():
    os.makedirs(SANDBOX_DADOS_DIR, exist_ok=True)
    arquivos = (
        "retomadas.json",
        "retomados.json",
        "vendas.json",
        "metas.json",
        "vendedores_inativos.json",
        "ajustes_leads.json",
        "painel_usuarios.json",
        "usuarios.json",
    )
    for nome in arquivos:
        origem = os.path.join(BASE, "dados", nome)
        destino = os.path.join(SANDBOX_DADOS_DIR, nome)
        if os.path.exists(origem) and not os.path.exists(destino):
            shutil.copy2(origem, destino)


preparar_dados_sandbox()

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


servidor.dados_painel = _dados_painel_real
servidor.conversa = _conversa_real


class SandboxHandler(servidor.PainelHandler):
    sem_senha = True

    def __init__(self, *args, **kwargs):
        http.server.SimpleHTTPRequestHandler.__init__(self, *args, directory=SANDBOX_DIR, **kwargs)

    def translate_path(self, path):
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
    args = ap.parse_args()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", args.porta), SandboxHandler)
    print(f"🧪 Sandbox MR Motos no ar em http://localhost:{args.porta} (dados reais em leitura, gravações isoladas em sandbox_painel/_dados_teste/)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nSandbox encerrado.")


if __name__ == "__main__":
    main()
