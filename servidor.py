# -*- coding: utf-8 -*-
"""
servidor.py — publica o painel na rede com login, e guarda os "retomados" do time.

    python servidor.py --criar-usuario marcelo     # cria/troca a senha de um usuário (pede a senha)
    python servidor.py --remover-usuario marcelo
    python servidor.py                             # sobe em http://0.0.0.0:8080 (rede local)
    python servidor.py --porta 9000
    python servidor.py --so-local                  # só neste computador (127.0.0.1)
    python servidor.py --sem-vigia                 # não processa sozinho os CSVs que caírem em raw/

Segurança:
    - Só a pasta dashboard/ é servida. dados/, CSVs e áudios nunca saem por aqui.
    - Todo acesso exige usuário e senha (senhas guardadas com PBKDF2, nunca em texto).
    - A senha trafega sem criptografia em HTTP puro: fora da rede da loja, use Tailscale ou
      Cloudflare Tunnel (que criptografam) — nunca abra a porta direto no roteador.

API usada pelo painel:
    GET  /api/eu          → {"usuario": "..."}
    GET  /api/retomados   → {chat_id: {"ultima_msg_iso", "por", "em"}}
    GET  /api/status      → estado da última atualização automática (vigiar.py)
    POST /api/retomados   ← {"id", "ultima_msg_iso", "feito": true|false}
"""

import argparse
import base64
import getpass
import gzip
import hashlib
import hmac
import http.server
import json
import os
import secrets
import socket
import sys
import threading
import time
from datetime import datetime

import vigiar   # vigia da pasta raw/ (mesmo diretório)

BASE = os.path.dirname(os.path.abspath(__file__))
DASHBOARD_DIR = os.path.join(BASE, "dashboard")
USUARIOS_PATH = os.path.join(BASE, "dados", "painel_usuarios.json")
RETOMADOS_PATH = os.path.join(BASE, "dados", "retomados.json")

ITERACOES = 200_000
MAX_FALHAS = 10            # tentativas erradas por IP...
JANELA_FALHAS = 10 * 60    # ...dentro de 10 minutos bloqueiam o IP pela janela

_lock = threading.Lock()
_falhas = {}               # ip → [timestamps]


# ──────────────────────────────────────────────
# USUÁRIOS
# ──────────────────────────────────────────────

def carregar(path, padrao):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return padrao


def salvar(path, dados):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def hash_senha(senha, salt):
    return hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), bytes.fromhex(salt), ITERACOES).hex()


def criar_usuario(nome):
    senha = getpass.getpass(f"Senha para '{nome}' (mín. 10 caracteres): ")
    if len(senha) < 10:
        sys.exit("Senha curta demais.")
    if senha != getpass.getpass("Repita a senha: "):
        sys.exit("As senhas não conferem.")
    usuarios = carregar(USUARIOS_PATH, {})
    salt = secrets.token_hex(16)
    usuarios[nome] = {"salt": salt, "hash": hash_senha(senha, salt), "criado_em": datetime.now().strftime("%Y-%m-%d %H:%M")}
    salvar(USUARIOS_PATH, usuarios)
    print(f"Usuário '{nome}' salvo. Usuários: {', '.join(usuarios)}")


def remover_usuario(nome):
    usuarios = carregar(USUARIOS_PATH, {})
    if usuarios.pop(nome, None) is None:
        sys.exit(f"Usuário '{nome}' não existe.")
    salvar(USUARIOS_PATH, usuarios)
    print(f"Usuário '{nome}' removido.")


_sessoes = {}          # sha256(cabeçalho) → (usuário, validade): evita refazer o PBKDF2 a cada arquivo
SESSAO_SEGUNDOS = 10 * 60


def autenticar(cabecalho, usuarios):
    if not cabecalho or not cabecalho.startswith("Basic "):
        return None
    chave = hashlib.sha256(cabecalho.encode("utf-8")).hexdigest()
    with _lock:
        s = _sessoes.get(chave)
        if s and s[1] > time.time() and s[0] in usuarios:
            return s[0]
    try:
        nome, senha = base64.b64decode(cabecalho[6:]).decode("utf-8").split(":", 1)
    except Exception:
        return None
    u = usuarios.get(nome)
    if u and hmac.compare_digest(hash_senha(senha, u["salt"]), u["hash"]):
        with _lock:
            _sessoes[chave] = (nome, time.time() + SESSAO_SEGUNDOS)
        return nome
    return None


_cache_gzip = {}   # caminho → (mtime, bytes comprimidos); o atualizar.py troca o arquivo e o mtime muda


def comprimido(caminho):
    mtime = os.path.getmtime(caminho)
    with _lock:
        em_cache = _cache_gzip.get(caminho)
        if em_cache and em_cache[0] == mtime:
            return em_cache[1]
    with open(caminho, "rb") as f:
        corpo = gzip.compress(f.read(), compresslevel=6)
    with _lock:
        _cache_gzip[caminho] = (mtime, corpo)
    return corpo


def ip_bloqueado(ip):
    agora = time.time()
    with _lock:
        _falhas[ip] = [t for t in _falhas.get(ip, []) if agora - t < JANELA_FALHAS]
        return len(_falhas[ip]) >= MAX_FALHAS


def registrar_falha(ip):
    with _lock:
        _falhas.setdefault(ip, []).append(time.time())


# ──────────────────────────────────────────────
# HTTP
# ──────────────────────────────────────────────

class PainelHandler(http.server.SimpleHTTPRequestHandler):
    usuarios = {}
    sem_senha = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DASHBOARD_DIR, **kwargs)

    def log_message(self, fmt, *args):
        sys.stderr.write(f"[{datetime.now():%d/%m %H:%M:%S}] {self.client_address[0]} {getattr(self, 'usuario', '-')} {fmt % args}\n")

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")          # dados pessoais: nada em cache
        self.send_header("X-Robots-Tag", "noindex, nofollow")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def _checar_acesso(self):
        if self.sem_senha:
            self.usuario = "local"
            return True
        ip = self.client_address[0]
        if ip_bloqueado(ip):
            self.send_error(429, "Muitas tentativas. Aguarde alguns minutos.")
            return False
        self.usuario = autenticar(self.headers.get("Authorization"), self.usuarios)
        if self.usuario:
            return True
        if self.headers.get("Authorization"):
            registrar_falha(ip)
            time.sleep(1)
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="Painel MR Motos", charset="UTF-8"')
        self.send_header("Content-Length", "0")
        self.end_headers()
        return False

    def _json(self, codigo, dados):
        corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def list_directory(self, path):
        self.send_error(404)          # sem listagem de pastas
        return None

    def do_GET(self):
        if not self._checar_acesso():
            return
        if self.path == "/api/eu":
            return self._json(200, {"usuario": self.usuario})
        if self.path == "/api/retomados":
            with _lock:
                return self._json(200, carregar(RETOMADOS_PATH, {}))
        if self.path == "/api/status":
            return self._json(200, vigiar.ler_status())
        if "gzip" in self.headers.get("Accept-Encoding", "") and self._enviar_comprimido():
            return
        return super().do_GET()

    def _enviar_comprimido(self):
        """data.js e mensagens.js têm ~5 MB cada; comprimidos caem para ~1 MB (importa no celular)."""
        caminho = self.translate_path(self.path)
        if os.path.isdir(caminho):
            caminho = os.path.join(caminho, "index.html")
        if not caminho.endswith((".js", ".css", ".html")) or not os.path.isfile(caminho):
            return False
        corpo = comprimido(caminho)
        self.send_response(200)
        self.send_header("Content-Type", self.guess_type(caminho))
        self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)
        return True

    def do_HEAD(self):
        if self._checar_acesso():
            super().do_HEAD()

    def do_POST(self):
        if not self._checar_acesso():
            return
        if self.path != "/api/retomados":
            return self.send_error(404)
        try:
            tamanho = int(self.headers.get("Content-Length", 0))
            if tamanho > 10_000:
                return self.send_error(413)
            req = json.loads(self.rfile.read(tamanho) or b"{}")
            chat_id, iso, feito = str(req["id"]), str(req.get("ultima_msg_iso") or ""), bool(req["feito"])
        except (ValueError, KeyError):
            return self._json(400, {"erro": "requisição inválida"})
        with _lock:
            dados = carregar(RETOMADOS_PATH, {})
            if feito:
                dados[chat_id] = {"ultima_msg_iso": iso, "por": self.usuario, "em": datetime.now().strftime("%Y-%m-%dT%H:%M")}
            else:
                dados.pop(chat_id, None)
            salvar(RETOMADOS_PATH, dados)
        self._json(200, {"ok": True})


def enderecos_locais():
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    return sorted(ip for ip in ips if not ip.startswith("127."))


def main():
    ap = argparse.ArgumentParser(description="Servidor do painel MR Motos")
    ap.add_argument("--porta", type=int, default=8080)
    ap.add_argument("--so-local", action="store_true", help="aceita conexões só deste computador")
    ap.add_argument("--sem-senha", action="store_true", help="dispensa login (só com --so-local, para testes)")
    ap.add_argument("--sem-vigia", action="store_true", help="não roda o atualizar.py quando um CSV cair em raw/")
    ap.add_argument("--criar-usuario")
    ap.add_argument("--remover-usuario")
    args = ap.parse_args()

    if args.criar_usuario:
        return criar_usuario(args.criar_usuario)
    if args.remover_usuario:
        return remover_usuario(args.remover_usuario)

    if args.sem_senha and not args.so_local:
        sys.exit("--sem-senha só é permitido junto com --so-local.")
    PainelHandler.sem_senha = args.sem_senha
    PainelHandler.usuarios = carregar(USUARIOS_PATH, {})
    if not PainelHandler.usuarios and not args.sem_senha:
        sys.exit("Nenhum usuário cadastrado. Crie um antes:  python servidor.py --criar-usuario seu_nome")

    host = "127.0.0.1" if args.so_local else "0.0.0.0"
    srv = http.server.ThreadingHTTPServer((host, args.porta), PainelHandler)
    print(f"Painel no ar (Ctrl+C para parar). Usuários: {', '.join(PainelHandler.usuarios) or '— (sem senha)'}")
    print(f"  Neste computador: http://localhost:{args.porta}")
    if not args.so_local:
        for ip in enderecos_locais():
            print(f"  Na rede local:    http://{ip}:{args.porta}")
    parar_vigia = threading.Event()
    if not args.sem_vigia:
        # Processa sozinho as exportações salvas em raw/ (os links de áudio expiram em 10 min)
        threading.Thread(target=vigiar.vigiar, args=(parar_vigia,), kwargs={"avisar": lambda m: print(m, flush=True)},
                         daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor parado.")


if __name__ == "__main__":
    main()
