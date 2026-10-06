# -*- coding: utf-8 -*-
"""
dossie_motor.py — mantém o sistema de Dossiê ligado e em dia, para o estoque do painel ser o de agora.

O Dossiê (outra pasta, outro programa) só lê o site e os alertas do RevendaMais quando alguém roda. Aqui o
servidor do painel, que já sobe sozinho com o Windows, passa a cuidar disso:

  - mantém o painel do Dossiê no ar (o mesmo `python -m dossie painel` do painel_servidor.bat dele);
  - a cada 30 min pede a conferência leve, o "Conferir agora" (listagem do site + alertas do RevendaMais);
  - a cada 2 h pede a rodada completa, o "Rodar agora" (anúncios, fotos, vídeos e PDFs).

Tudo é pedido ao próprio Dossiê, pela fila dele (um trabalho por vez, pedido igual não se repete): daqui nada
mexe no código nem no banco dele. Rodada feita à mão ou por outro agendador conta: só pede outra 2 h depois.
Fora do horário (HORA_INICIO a HORA_FIM) só mantém o painel no ar.

Se o painel do Dossiê tiver senha (PAINEL_SENHA), os pedidos por HTTP são recusados; aí a conferência e a
rodada são chamadas pela linha de comando do Dossiê, que não depende da senha.

Acesso de outros aparelhos: quando o painel do Dossiê é publicado na rede do Tailscale
(`tailscale serve --bg --https=8443 http://127.0.0.1:8765`), o endereço é descoberto sozinho (url_publicada)
e os cards do estoque passam a abrir o Dossiê de qualquer aparelho da rede.

Desligar: variável MRMOTOS_DOSSIE_MOTOR=0 (ou servidor.py --sem-vigia). Porta do painel do Dossiê:
MRMOTOS_DOSSIE_PORTA (padrão 8765). Pasta: MRMOTOS_DOSSIE_DIR (a mesma da central de estoque).
"""

import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime

import estoque_central

BASE = os.path.dirname(os.path.abspath(__file__))
LOG_PATH = os.path.join(BASE, "dados", "dossie_painel.log")   # saída do painel do Dossiê quando é ligado daqui
ATIVO = os.environ.get("MRMOTOS_DOSSIE_MOTOR", "1").strip().lower() not in ("0", "nao", "não", "false")
PORTA = int(os.environ.get("MRMOTOS_DOSSIE_PORTA") or 8765)

INTERVALO = 30                 # s entre uma olhada e outra
CONFERIR_A_CADA = 30 * 60      # conferência leve: site + RevendaMais
RODADA_A_CADA = 2 * 60 * 60    # rodada completa
HORA_INICIO, HORA_FIM = 7, 21  # fora disso, só mantém o painel no ar
ESPERA_PARA_LIGAR = 5 * 60     # mandou ligar e não subiu: só tenta de novo depois disso
ESPERA_RODADA = 15 * 60        # pediu a rodada: dá esse tempo para ela aparecer na fila antes de pedir outra
SONDA_VALE = 45                # s: por quanto tempo uma resposta de "está no ar?" serve (sem o motor rodando)
PUBLICADO_VALE = 5 * 60        # s entre uma consulta e outra ao Tailscale sobre o endereço publicado

_lock = threading.Lock()
_estado = {"situacao": "desligado", "em": None, "ultima_conferencia": None, "ultima_rodada": None, "aviso": None}
_sonda = {"ate": 0.0, "no_ar": False}
_publicado = {"ate": 0.0, "url": None}

AVISOS = {
    "ausente": "Sistema de Dossiê não encontrado neste computador.",
    "outro_programa": f"A porta {PORTA} está ocupada por outro programa: o painel do Dossiê não pôde ser ligado.",
    "sem_resposta": "O painel do Dossiê está ligado, mas não respondeu.",
}


def _agora():
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def _marcar(situacao, **campos):
    with _lock:
        _estado.update(situacao=situacao, em=_agora(), aviso=AVISOS.get(situacao), **campos)
        _sonda.update(ate=time.monotonic() + SONDA_VALE, no_ar=situacao in ("no_ar", "com_senha"))


def estado():
    """Para o /api/status: como está o Dossiê e quando foi a última conferência pedida daqui."""
    with _lock:
        return dict(_estado)


def url_local(caminho=""):
    return f"http://127.0.0.1:{PORTA}{caminho}"


def porta_aberta():
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", PORTA)) == 0


def sondar(timeout=5):
    """(situação, estado do Dossiê). no_ar: é o painel do Dossiê e respondeu; com_senha: é ele, pedindo senha;
    outro_programa: a porta responde, mas não é ele; fora: ninguém respondeu."""
    try:
        with urllib.request.urlopen(url_local("/api/estado"), timeout=timeout) as r:
            dados = json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        return ("com_senha" if e.code == 401 else "outro_programa"), None
    except ValueError:
        return "outro_programa", None
    except OSError:   # recusou a conexão ou demorou demais
        return "fora", None
    if isinstance(dados, dict) and "na_fila" in dados and "ultima_execucao" in dados:
        return "no_ar", dados
    return "outro_programa", None


def painel_no_ar():
    """O painel do Dossiê está acessível neste computador? Usa a última olhada do motor; sem o motor rodando
    (servidor de teste, motor desligado), olha por conta própria de vez em quando."""
    with _lock:
        if time.monotonic() < _sonda["ate"]:
            return _sonda["no_ar"]
    no_ar = sondar(timeout=1)[0] in ("no_ar", "com_senha")
    with _lock:
        _sonda.update(ate=time.monotonic() + SONDA_VALE, no_ar=no_ar)
    return no_ar


def _tailscale():
    padrao = r"C:\Program Files\Tailscale\tailscale.exe"
    return padrao if os.path.exists(padrao) else "tailscale"


def ler_serve():
    """Configuração do `tailscale serve` deste computador (somente consulta). {} se não houver Tailscale."""
    try:
        r = subprocess.run([_tailscale(), "serve", "status", "--json"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", stdin=subprocess.DEVNULL, timeout=10, creationflags=_sem_janela())
        return json.loads(r.stdout or "{}") if r.returncode == 0 else {}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def url_publicada():
    """Endereço do painel do Dossiê para outros aparelhos: o que o Tailscale publica apontando para a porta dele
    neste computador (https://<este-pc>.<rede>.ts.net:8443, por exemplo). None se não foi publicado."""
    with _lock:
        if time.monotonic() < _publicado["ate"]:
            return _publicado["url"]
    url = None
    for endereco, cfg in ((ler_serve() or {}).get("Web") or {}).items():
        alvo = (((cfg or {}).get("Handlers") or {}).get("/") or {}).get("Proxy") or ""
        if re.fullmatch(rf"https?://(127\.0\.0\.1|localhost):{PORTA}/?", alvo) and re.fullmatch(r"[a-z0-9.-]+\.ts\.net(:\d+)?", endereco):
            nome, _, porta = endereco.partition(":")
            url = f"https://{nome}" + ("" if porta in ("", "443") else f":{porta}")
    with _lock:
        _publicado.update(ate=time.monotonic() + PUBLICADO_VALE, url=url)
    return url


def _ultima_rodada(pasta):
    """Início da última rodada, lido do banco do Dossiê (somente leitura): com senha o painel dele não responde."""
    try:
        return ((estoque_central.retrato(pasta) or {}).get("fontes") or {}).get("ultima_rodada_inicio")
    except (sqlite3.Error, OSError):
        return None


def _python():
    """python.exe (o servidor do painel roda com pythonw, sem console): a janela é escondida no Popen."""
    exe = os.path.join(os.path.dirname(sys.executable), "python.exe")
    return exe if os.path.exists(exe) else sys.executable


def _sem_janela():
    return subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def ligar(pasta):
    """Sobe o painel do Dossiê como o painel_servidor.bat dele faz, sem janela. Ele segue vivo por conta própria."""
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    with open(LOG_PATH, "ab") as log:
        log.write(f"\n=== {_agora()} painel do Dossiê ligado pelo servidor do painel ===\n".encode("utf-8"))
        log.flush()
        subprocess.Popen([_python(), "-m", "dossie", "painel", "--porta", str(PORTA)], cwd=pasta,
                         stdin=subprocess.DEVNULL, stdout=log, stderr=log, creationflags=_sem_janela())


def pedir(caminho):
    """Aperta um botão do painel do Dossiê (o pedido entra na fila dele)."""
    req = urllib.request.Request(url_local(caminho), data=b"{}", method="POST", headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.status == 200


def comando(pasta, *args):
    """Linha de comando do Dossiê (painel com senha): espera terminar; a saída vai para o mesmo log."""
    with open(LOG_PATH, "ab") as log:
        log.write(f"\n=== {_agora()} python -m dossie {' '.join(args)} ===\n".encode("utf-8"))
        log.flush()
        return subprocess.run([_python(), "-m", "dossie", *args], cwd=pasta, stdin=subprocess.DEVNULL, stdout=log,
                              stderr=log, creationflags=_sem_janela(), timeout=3 * 60 * 60).returncode


def _segundos_desde(iso, agora):
    try:
        return agora - datetime.fromisoformat(iso).timestamp()
    except (TypeError, ValueError):
        return float("inf")   # nunca rodou (ou data ilegível): está vencida


def passo(pasta, agenda, avisar=print, agora=None, hora=None):
    """Uma olhada: liga o painel do Dossiê se caiu e pede o que estiver vencido. `agenda` guarda os horários
    a partir dos quais cada pedido pode ser feito de novo."""
    agora = time.time() if agora is None else agora
    hora = datetime.now().hour if hora is None else hora
    situacao, dossie = sondar()
    if situacao == "fora":
        if porta_aberta():
            return _marcar("sem_resposta")   # ocupado numa tarefa pesada: não é caso de ligar outro
        if agora >= agenda.get("ligar", 0):
            agenda["ligar"] = agora + ESPERA_PARA_LIGAR
            ligar(pasta)
            avisar(f"[dossiê] {datetime.now():%H:%M:%S} painel do Dossiê estava fora do ar: ligado (porta {PORTA})")
        return _marcar("iniciando")
    if situacao == "outro_programa":
        return _marcar(situacao)
    ultima = ((dossie or {}).get("ultima_execucao") or {}).get("inicio")
    _marcar(situacao, **({"ultima_rodada": ultima} if ultima else {}))
    if not HORA_INICIO <= hora < HORA_FIM:
        return

    if situacao == "com_senha":   # sem acesso aos botões: linha de comando; a última rodada vem do banco
        if agora >= agenda.get("rodada", 0):
            desde = _segundos_desde(_ultima_rodada(pasta), agora)
            if desde < RODADA_A_CADA:   # rodada recente (à mão, pelo painel dele...): confere de novo quando vencer
                agenda["rodada"] = agora + RODADA_A_CADA - max(desde, 0)
        if agora >= agenda.get("rodada", 0):
            agenda["rodada"], agenda["conferir"] = agora + RODADA_A_CADA, agora + CONFERIR_A_CADA
            avisar(f"[dossiê] {datetime.now():%H:%M:%S} rodada completa (linha de comando)")
            comando(pasta, "rodar", "--limite", "20")
            comando(pasta, "videos")
            _marcar(situacao, ultima_rodada=_agora(), ultima_conferencia=_agora())
        elif agora >= agenda.get("conferir", 0):
            agenda["conferir"] = agora + CONFERIR_A_CADA
            comando(pasta, "revendamais")
            _marcar(situacao, ultima_conferencia=_agora())
        return

    na_fila = {t.get("tipo") for t in dossie.get("tarefas") or [] if t.get("estado") in ("pendente", "rodando")}
    if "rodada" in na_fila:
        return   # a rodada já inclui a conferência
    if _segundos_desde(ultima, agora) >= RODADA_A_CADA and agora >= agenda.get("rodada", 0):
        agenda["rodada"], agenda["conferir"] = agora + ESPERA_RODADA, agora + CONFERIR_A_CADA
        if pedir("/api/rodar"):
            avisar(f"[dossiê] {datetime.now():%H:%M:%S} rodada completa pedida ao Dossiê")
            _marcar(situacao, ultima_conferencia=_agora())
    elif agora >= agenda.get("conferir", 0) and "revendamais" not in na_fila:
        agenda["conferir"] = agora + CONFERIR_A_CADA
        if pedir("/api/revendamais/conferir"):
            _marcar(situacao, ultima_conferencia=_agora())


def manter(parar, avisar=print):
    """Laço do motor (uma thread do servidor do painel). Erro pontual não derruba: tenta de novo na próxima olhada."""
    pasta = estoque_central.pasta_dossie()
    if not os.path.exists(os.path.join(pasta, "dossie", "__main__.py")):
        _marcar("ausente")
        avisar(f"[dossiê] sistema de Dossiê não encontrado em {pasta}: nada para manter ligado")
        return
    avisar(f"[dossiê] mantendo o Dossiê ligado e em dia (conferência a cada {CONFERIR_A_CADA // 60} min, rodada a cada {RODADA_A_CADA // 3600} h)")
    agenda = {"conferir": time.time() + 60}   # dá um minuto para o painel do Dossiê subir antes da 1ª conferência
    while not parar.is_set():
        try:
            passo(pasta, agenda, avisar)
        except Exception as e:
            avisar(f"[dossiê] erro: {e}")
        parar.wait(INTERVALO)
