# -*- coding: utf-8 -*-
"""
00s_sellflux.py — lê as conversas do SellFlux e grava raw/SellFlux_juntado_<data>.csv no formato que o
01_preprocessar já lê (o mesmo das exportações do ChatGuru). Só leitura: nada é gravado no SellFlux.

Spec: D:\\@MR Motos\\specs\\010-sellflux-leitura\\ (spec.md, plan.md). Plano geral: docs/integracao_sellflux.md, seção 2.

    python scripts/00s_sellflux.py                       # base = esta pasta (produção; a vigia chama só com
                                                         # MRMOTOS_SELLFLUX_LEITURA=1)
    python scripts/00s_sellflux.py --base PASTA          # outra base (o sandbox usa sandbox_painel/_base_sellflux)
    python scripts/00s_sellflux.py --desde 2026-10-28    # primeira carga a partir dessa data (padrão: 30 dias)
    python scripts/00s_sellflux.py --mapa-equipe         # grava dados/vendedores_alias.json com a equipe do SellFlux,
                                                         # para o dono trocar pelo nome de cada um no painel

Como cada mensagem vira linha:
    cliente (client) → Autor 'N/D', situação Recebida
    equipe (team)    → nome pelo mapa dados/vendedores_alias.json; sem mapa, o nome no SellFlux (teamList)
    IA (bot)         → 'IA SellFlux', tipo template (fica fora do tempo de resposta, do responsável e do ranking)
    app (device)     → resposta dada no app do canal: 'Equipe (app do Instagram)' ou o nome do mapa para "app"
    nota interna     → não entra (o cliente não vê)
Chat_ID = sf_<id da conversa no SellFlux> (o mesmo id do endereço /chats/<id>). Horário de UTC para Goiânia.

Códigos de saída:
    0  nada novo
    10 gravou um CSV novo em raw/
    11 sem mensagem nova, mas uma conversa completou 30 min parada (a IA paga pode classificá-la agora)
    1  falha (chave, rede ou formato): nada é gravado além do aviso em dados/sellflux_estado.json

O estado (dados/sellflux_estado.json) guarda só ids e horários: nome e texto ficam só no CSV, fora do git.

Respostas dadas pelo app do Instagram (MRMOTOS_ZERNIO_RESPOSTAS=1, desligada por padrão; vale sem reiniciar):
    O SellFlux não devolve o que a equipe digita no app do Instagram. O ig-intel (dono da conexão com o Zernio) publica
    essas mensagens em GET /api/inbox/respostas?desde=AAAA-MM-DD (token de leitura em MRMOTOS_IGINTEL_TOKEN_PAINEL, o
    mesmo do Instagram do estoque; endereço em MRMOTOS_IGINTEL_URL, padrão http://127.0.0.1:8787). Cada uma vira linha
    de "Equipe (app do Instagram)" (ou do nome do mapa para "app") na conversa sf_<id> do mesmo cliente:
    - ligação pelo IGSID: o `from` do atendimento no SellFlux é "ig_<conta>_<IGSID>" e o IGSID é o participantId do
      Zernio (conferido em 01/11/2026: 61 de 61 atendimentos). Com mais de um atendimento do cliente, vai para o último
      aberto antes da resposta; resposta anterior ao primeiro atendimento ou de quem não tem conversa no SellFlux fica fora;
    - sem duplicar o que o SellFlux enviou (equipe, IA ou app): mesma conversa, ±2 min e texto igual (normalizado; foto,
      vídeo e áudio contam como "mídia"). Desses envios o estado guarda só o horário e uma assinatura (hash curto);
    - resposta com menos de 2 min espera a leitura seguinte (dá tempo de o SellFlux registrar o próprio envio);
    - falha do ig-intel (fora do ar, token, Zernio) não muda o código de saída: o SellFlux entra igual, a falha fica em
      estado["zernio"]["ultima_falha"] e a leitura seguinte pede o mesmo período de novo.
O Cloudflare do SellFlux barra o urllib (erro 1010): as chamadas vão pelo curl, com o token pela entrada padrão.
"""

import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import midia_segura  # noqa: E402
from datetime import datetime, timedelta, timezone

BASE_PADRAO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MCP_URL = "https://app.vertachat.com/integration/{}/mcp"
# Lista fechada: o leitor nunca chama outra ferramenta (as de escrita existem na mesma chave)
FERRAMENTAS_LEITURA = {
    "chatList": "contact", "chatGet": "contact", "chatMessages": "contact", "leadActivityDigest": "contact",
    "teamList": "project",
}
VARIAVEIS_TOKEN = ("MRMOTOS_SELLFLUX_TOKEN_PAINEL", "MRMOTOS_SELLFLUX_TOKEN")
GOIANIA = timezone(timedelta(hours=-3))   # Goiânia não tem horário de verão desde 2019
COLUNAS = ['Autor', 'Chat', 'Nº do Chat', 'Chat_ID', 'Tipo', 'Status', 'Criado em', 'Enviado em', 'Texto', 'Link']
PREFIXO_ARQUIVO = "SellFlux_juntado_"
JANELA_DIAS = 30            # primeira carga e conversas conhecidas que ainda podem receber mensagem
ESPERA_IA_MIN = 30          # a IA paga só classifica a conversa depois de 30 min sem mensagem nova
IDS_POR_CONVERSA = 300      # ids de mensagem guardados por conversa (para parar a leitura no que já foi visto)
POR_PAGINA_CHATS, POR_PAGINA_MSGS, LEADS_POR_RESUMO = 30, 60, 50
LIMITE_PAGINAS = 50
LIMITE_TEXTO = 500          # o SellFlux corta o texto da mensagem nesse tamanho
CANAIS = {"instagram": "Instagram", "facebook": "Facebook"}
AUTOR_IA = "IA SellFlux"
AUTOR_APP = "Equipe (app do {})"
RE_URL_SO = re.compile(r"^https?://\S+$")
# Com fronteira de ponto: "xcdninstagram.com" não é a CDN da Meta (auditoria P-01, 01/11/2026)
RE_MIDIA = re.compile(r"^https://(lookaside\.fbsbx\.com|(?:[a-z0-9-]+\.)+cdninstagram\.com|(?:[a-z0-9-]+\.)+fbcdn\.net)/", re.I)
RE_POST_IG = re.compile(r"^https://(?:www\.)?instagram\.com/(reel|reels|p|tv|stories|share)/([^\s&?#]+)", re.I)
SAIDA_NADA, SAIDA_CSV, SAIDA_IA, SAIDA_FALHA = 0, 10, 11, 1

# Respostas pelo app do Instagram, lidas do Zernio pelo ig-intel (veja o cabeçalho)
VARIAVEL_RESPOSTAS = "MRMOTOS_ZERNIO_RESPOSTAS"
VARIAVEL_TOKEN_IGINTEL = "MRMOTOS_IGINTEL_TOKEN_PAINEL"
IGINTEL_API_PADRAO = "http://127.0.0.1:8787/api"
ROTA_RESPOSTAS = "/inbox/respostas"
TEMPO_IGINTEL = 420          # s: a primeira leitura de uma semana leva ~4 min (o ig-intel respeita o limite do Zernio)
RESPOSTAS_JANELA_DIAS = 7    # primeira leitura das respostas, quando não foi pedida uma data (--desde)
RESPOSTAS_MAX_DIAS = 30      # o ig-intel aceita no máximo 31 dias
JUNCAO = timedelta(minutes=2)
IDS_ZERNIO_POR_CONVERSA = 300
ENVIOS_POR_CONVERSA = 100
RE_IGSID = re.compile(r"^ig_\d+_(\d+)$")
TIPO_ANEXO = {"image": "image", "video": "video", "audio": "audio", "file": "document"}
TEXTO_ANEXO = {"share": "[post compartilhado]", "template": "[mensagem com botões]", "sticker": "[figurinha]"}


class ErroSellFlux(Exception):
    """Chave recusada, rede fora ou resposta fora do formato. A mensagem não leva dado de cliente."""


class ErroIgIntel(Exception):
    """ig-intel fora do ar, token recusado ou resposta fora do formato. Sem token nem dado de cliente na mensagem."""


# ──────────────────────────────────────────────
# CHAVE E CLIENTE (curl, só leitura)
# ──────────────────────────────────────────────

def token():
    """A chave limitada do painel, se existir; senão a do dono. No Windows vale primeiro o registro do usuário,
    onde o setx grava: o ambiente do processo guarda o valor de quando ele abriu (em 29/10, a chave trocada no
    meio do dia continuava velha no servidor e o SellFlux respondia "Chave não encontrada")."""
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                for nome in VARIAVEIS_TOKEN:
                    try:
                        valor = winreg.QueryValueEx(k, nome)[0]
                    except OSError:
                        continue
                    if valor and valor.strip():
                        return valor.strip()
        except OSError:
            pass
    for nome in VARIAVEIS_TOKEN:
        if os.environ.get(nome, "").strip():
            return os.environ[nome].strip()
    return None


def _ler_resposta(texto):
    """Corpo do MCP: um JSON ou eventos 'data: {...}' (text/event-stream). Devolve a mensagem com result/error."""
    mensagens = []
    for linha in texto.splitlines():
        if linha.startswith("data:"):
            try:
                mensagens.append(json.loads(linha[5:].strip()))
            except ValueError:
                pass
    if not mensagens and texto.strip().startswith("{"):
        try:
            mensagens.append(json.loads(texto))
        except ValueError:
            pass
    return next((m for m in mensagens if "result" in m or "error" in m), None)


class ClienteSellFlux:
    """Chama as ferramentas de leitura do MCP do SellFlux pelo curl. O token vai pela entrada padrão (-K -),
    nunca na linha de comando, e não aparece em erro nem saída."""

    def __init__(self, chave, executar=subprocess.run, tempo_limite=60):
        if not chave:
            raise ErroSellFlux("sem chave do SellFlux (MRMOTOS_SELLFLUX_TOKEN)")
        self._chave = chave
        self._executar = executar
        self._tempo = tempo_limite
        self._iniciados = set()
        self._id = 0

    def _post(self, servidor, corpo, aceitos=("200",)):
        dados = json.dumps(corpo, ensure_ascii=True).replace("\\", "\\\\").replace('"', '\\"')
        cfg = [f'url = "{MCP_URL.format(servidor)}"', 'request = "POST"', 'silent', 'show-error',
               f'max-time = {self._tempo}', 'write-out = "\\n@@HTTP %{http_code}"',
               f'header = "Authorization: Bearer {self._chave}"', 'header = "Content-Type: application/json"',
               'header = "Accept: application/json, text/event-stream"', 'header = "User-Agent: mrmotos-painel/1.0"',
               f'data = "{dados}"']
        try:
            p = self._executar(["curl", "-K", "-"], input="\n".join(cfg), capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=self._tempo + 15,
                               creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise ErroSellFlux(f"curl não respondeu ({type(e).__name__})")
        saida = (p.stdout or "").replace(self._chave, "<token>")
        if p.returncode != 0:
            raise ErroSellFlux(f"curl falhou (código {p.returncode}): {(p.stderr or '').replace(self._chave, '<token>')[:120].strip()}")
        corpo_resp, _, codigo = saida.rpartition("\n@@HTTP ")
        if codigo.strip() not in aceitos:
            raise ErroSellFlux(f"SellFlux respondeu HTTP {codigo.strip() or '?'}")
        return corpo_resp

    def _iniciar(self, servidor):
        if servidor in self._iniciados:
            return
        self._id += 1
        r = _ler_resposta(self._post(servidor, {"jsonrpc": "2.0", "id": self._id, "method": "initialize", "params": {
            "protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "mrmotos-painel", "version": "1"}}}))
        if not r or "error" in r:
            raise ErroSellFlux("o SellFlux recusou a conexão (initialize)")
        # Aviso do protocolo, sem resposta: o SellFlux devolve 202
        self._post(servidor, {"jsonrpc": "2.0", "method": "notifications/initialized"}, aceitos=("200", "202", "204"))
        self._iniciados.add(servidor)

    def chamar(self, ferramenta, argumentos=None):
        servidor = FERRAMENTAS_LEITURA.get(ferramenta)
        if not servidor:
            raise ErroSellFlux(f"ferramenta fora da lista de leitura: {ferramenta}")
        self._iniciar(servidor)
        self._id += 1
        r = _ler_resposta(self._post(servidor, {"jsonrpc": "2.0", "id": self._id, "method": "tools/call",
                                                "params": {"name": ferramenta, "arguments": argumentos or {}}}))
        if not r:
            raise ErroSellFlux(f"{ferramenta}: resposta vazia")
        if "error" in r:
            raise ErroSellFlux(f"{ferramenta}: {str(r['error'].get('message', ''))[:120]}")
        resultado = r.get("result") or {}
        textos = [c.get("text", "") for c in resultado.get("content") or [] if c.get("type") == "text"]
        if resultado.get("isError"):
            raise ErroSellFlux(f"{ferramenta}: {' '.join(textos)[:120]}")
        try:
            dado = json.loads(textos[0]) if textos else resultado.get("structuredContent")
        except ValueError:
            raise ErroSellFlux(f"{ferramenta}: resposta fora do formato")
        return conferir_resposta(ferramenta, dado)

    def tipo_do_link(self, url):
        """Content-Type do link de mídia, só pelo cabeçalho (nada é baixado). None se não deu para saber.
        Só consulta host conhecido e só segue redirecionamento para host conhecido (auditoria P-03)."""
        if not midia_segura.host_permitido(url):
            return None
        try:
            return midia_segura.baixar(url, metodo="HEAD", timeout=20)
        except Exception:
            return None


def conferir_resposta(ferramenta, dado):
    """Formato mínimo de cada ferramenta (conferido na conta real em 29/10/2026). Fora dele, falha avisando."""
    if not isinstance(dado, dict):
        raise ErroSellFlux(f"{ferramenta}: resposta fora do formato")
    if dado.get("ok") is False:
        raise ErroSellFlux(f"{ferramenta}: {str(dado.get('msg') or 'recusado')[:120]}")
    corpo = dado.get("data")
    if ferramenta in ("chatList", "chatMessages", "leadActivityDigest", "teamList"):
        if not isinstance(corpo, dict) or not isinstance(corpo.get("data"), list):
            raise ErroSellFlux(f"{ferramenta}: resposta fora do formato (sem data.data)")
        if ferramenta == "chatMessages":
            for m in corpo["data"]:
                if not all(k in m for k in ("id", "created_at", "from")):
                    raise ErroSellFlux("chatMessages: mensagem sem id, created_at ou from")
        if ferramenta == "chatList":
            for c in corpo["data"]:
                if not all(k in c for k in ("id", "lead_id", "created_at")):
                    raise ErroSellFlux("chatList: atendimento sem id, lead_id ou created_at")
    elif ferramenta == "chatGet":
        if not isinstance(corpo, dict):
            raise ErroSellFlux("chatGet: resposta fora do formato")
    return corpo


def paginar(cliente, ferramenta, argumentos, por_pagina):
    """Todas as páginas de uma lista (data.data), até a última ou LIMITE_PAGINAS."""
    itens = []
    for pagina in range(1, LIMITE_PAGINAS + 1):
        corpo = cliente.chamar(ferramenta, dict(argumentos, page=pagina, limit=por_pagina))
        lote = corpo["data"]
        itens += lote
        total = corpo.get("total")
        if not lote or len(lote) < por_pagina or (isinstance(total, int) and len(itens) >= total):
            break
    return itens


# ──────────────────────────────────────────────
# CONVERSÃO: MENSAGEM DO SELLFLUX → LINHA DO 01
# ──────────────────────────────────────────────

def utc(valor):
    """'2026-10-29T02:30:00.000Z' → datetime em UTC (None se vazio ou fora do formato)."""
    if not valor:
        return None
    try:
        return datetime.fromisoformat(str(valor).replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return None


def iso_utc(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def para_goiania(valor):
    """Horário do SellFlux (UTC) no formato das exportações do ChatGuru, em Goiânia: 'dd-mm-aaaa HH:MM:SS'."""
    dt = utc(valor)
    return dt.astimezone(GOIANIA).strftime("%d-%m-%Y %H:%M:%S") if dt else ""


def nome_do_chat(lead, canal):
    """Nome do contato + o canal entre parênteses: é assim que o 01 já reconhece o canal pelo nome do chat.
    Hífen, asterisco e barra viram espaço (o 01 divide o nome nesses sinais e tomaria o resto por interesse)."""
    nome = re.sub(r"[-*|]+", " ", (lead or {}).get("name") or "")
    nome = re.sub(r"\s+", " ", nome).strip()
    if not nome:
        nome = f"Contato {(lead or {}).get('code') or (lead or {}).get('id') or ''}".strip()
    rotulo = CANAIS.get((canal or "").lower())
    return f"{nome} ({rotulo})" if rotulo else nome


def autor_da_mensagem(msg, mapa, equipe, canal):
    """Autor como o 01 espera, ou None para mensagem que não entra (nota interna)."""
    origem = msg.get("from")
    if msg.get("internal") or origem == "internal":
        return None
    if origem == "client":
        return "N/D"
    if origem == "bot":
        return AUTOR_IA
    if origem == "device":
        return mapa.get("app") or AUTOR_APP.format(CANAIS.get((canal or "").lower(), "canal"))
    uid = str(msg.get("user_id") or "")
    return mapa.get(uid) or equipe.get(uid) or (f"SellFlux · usuário {uid}" if uid else "SellFlux · equipe")


def tipo_pela_midia(content_type):
    tipo = (content_type or "").lower()
    for prefixo, nome in (("image/", "image"), ("audio/", "audio"), ("video/", "video")):
        if tipo.startswith(prefixo):
            return nome
    return "document"


def linha_da_mensagem(msg, chat_id, nome_chat, telefone, mapa, equipe, canal, tipo_do_link):
    """Uma linha no formato das exportações do ChatGuru (COLUNAS), ou None se a mensagem não entra."""
    autor = autor_da_mensagem(msg, mapa, equipe, canal)
    if autor is None:
        return None
    texto = (msg.get("message") or "").strip()
    tipo, link = "chat", ""
    if RE_URL_SO.match(texto) and RE_MIDIA.match(texto):
        tipo, link, texto = tipo_pela_midia(tipo_do_link(texto)), texto, ""
    elif RE_URL_SO.match(texto) and RE_POST_IG.match(texto):
        m = RE_POST_IG.match(texto)
        texto = f"[post do Instagram compartilhado] https://www.instagram.com/{m.group(1)}/{m.group(2).rstrip('/')}/"
    elif len(texto) >= LIMITE_TEXTO:
        texto += " [cortado pelo SellFlux]"
    if autor == AUTOR_IA:
        tipo = "template"
    criado = para_goiania(msg.get("created_at"))
    falhou = msg.get("send_error") is not None
    return {
        'Autor': autor,
        'Chat': nome_chat,
        'Nº do Chat': telefone,
        'Chat_ID': f"sf_{chat_id}",
        'Tipo': tipo,
        'Status': 'Recebida' if autor == "N/D" else ('Erro' if falhou else 'Enviada'),
        'Criado em': criado,
        'Enviado em': '' if falhou else criado,
        'Texto': texto,
        'Link': link,
    }


def ordem(linha):
    """Por conversa e hora; no mesmo segundo, o cliente antes da loja (como no 00a)."""
    try:
        quando = datetime.strptime(linha['Criado em'], "%d-%m-%Y %H:%M:%S")
    except ValueError:
        quando = datetime.max
    return linha['Chat_ID'], quando, 0 if linha['Autor'] == 'N/D' else 1


# ──────────────────────────────────────────────
# ESTADO E ARQUIVOS
# ──────────────────────────────────────────────

def caminhos(base):
    return {"raw": os.path.join(base, "raw"), "estado": os.path.join(base, "dados", "sellflux_estado.json"),
            "mapa": os.path.join(base, "dados", "vendedores_alias.json")}


def ler_json(caminho, padrao):
    try:
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return padrao


def gravar_json(caminho, dados):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    tmp = caminho + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    os.replace(tmp, caminho)


def ler_estado(caminho):
    estado = ler_json(caminho, {})
    if estado.get("versao") != 1:
        estado = {"versao": 1, "varredura_em": None, "ultima_falha": None, "conversas": {}}
    estado.setdefault("conversas", {})
    return estado


def ler_mapa(caminho):
    """{user_id: nome no painel}. Aceita o valor como texto ou {"painel": nome}; vazio não vale."""
    mapa = {}
    for chave, valor in (ler_json(caminho, {}) or {}).items():
        if isinstance(valor, dict):
            valor = valor.get("painel")
        if isinstance(valor, str) and valor.strip() and not str(chave).startswith("_"):
            mapa[str(chave)] = valor.strip()
    return mapa


def livre(caminho):
    base, ext = os.path.splitext(caminho)
    n = 2
    while os.path.exists(caminho):
        caminho = f"{base}_{n}{ext}"
        n += 1
    return caminho


def gravar_csv(pasta_raw, linhas, agora):
    """Grava ao lado (.parcial) e renomeia: a vigia só enxerga o arquivo pronto."""
    os.makedirs(pasta_raw, exist_ok=True)
    destino = livre(os.path.join(pasta_raw, f"{PREFIXO_ARQUIVO}{agora.astimezone(GOIANIA):%Y-%m-%dT%Hh%Mm%Ss}.csv"))
    parcial = destino + ".parcial"
    with open(parcial, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS)
        w.writeheader()
        w.writerows(sorted(linhas, key=ordem))
    os.replace(parcial, destino)
    return destino


# ──────────────────────────────────────────────
# VARREDURA
# ──────────────────────────────────────────────

def nomes_da_equipe(cliente):
    """{user_id: nome} da equipe no SellFlux (só para dar nome a quem não está no mapa). Falha aqui não para a leitura."""
    try:
        return {str(m["id"]): (m.get("name") or "").strip() for m in paginar(cliente, "teamList", {}, POR_PAGINA_CHATS)
                if m.get("id") is not None and (m.get("name") or "").strip()}
    except ErroSellFlux:
        return {}


def conversas_candidatas(cliente, estado, agora, desde, info=None):
    """{chat_id: lead_id} das conversas que podem ter mensagem nova: abertas, iniciadas desde a última varredura
    e conhecidas com atividade recente segundo o resumo por contato. `info` (dict) recebe {chat_id: {ig, criado_em}}
    dos atendimentos listados, para ligar as respostas do app do Instagram."""
    ultima = utc(estado.get("varredura_em"))
    inicio = (ultima - timedelta(days=1)).date() if ultima else desde
    hoje = agora.astimezone(timezone.utc).date()
    candidatas = {}
    for argumentos in ({}, {"start_date": inicio.isoformat(), "end_date": hoje.isoformat()}):
        for item in paginar(cliente, "chatList", argumentos, POR_PAGINA_CHATS):
            candidatas[str(item["id"])] = str(item["lead_id"])
            if info is not None:
                info[str(item["id"])] = dados_do_atendimento(item)

    # Conhecidas fora da lista acima (atendimento já fechado): entram se o resumo mostrar mensagem mais nova
    limite = agora - timedelta(days=JANELA_DIAS)
    por_lead = {}
    for cid, c in estado["conversas"].items():
        if cid not in candidatas and (utc(c.get("ultima_msg_em")) or limite) >= limite:
            por_lead.setdefault(str(c.get("lead_id")), []).append(cid)
    leads = [l for l in por_lead if l and l != "None"]
    inicio_resumo = (ultima or agora - timedelta(days=1)).date() - timedelta(days=1)
    for k in range(0, len(leads), LEADS_POR_RESUMO):
        corpo = cliente.chamar("leadActivityDigest", {"lead_ids": [int(l) for l in leads[k:k + LEADS_POR_RESUMO]],
                                                      "start_date": inicio_resumo.isoformat(), "end_date": hoje.isoformat(),
                                                      "messages_per_lead": 0})
        for x in corpo["data"]:
            recente = max(filter(None, (utc(x.get("last_client_at")), utc(x.get("last_team_at")))), default=None)
            for cid in por_lead.get(str(x.get("lead_id")), []):
                conhecida = utc(estado["conversas"][cid].get("ultima_msg_em"))
                if recente and (not conhecida or recente > conhecida):
                    candidatas[cid] = str(x.get("lead_id"))
    return candidatas


def mensagens_novas(cliente, chat_id, vistos, desde_dt):
    """Mensagens da conversa ainda não vistas, da mais nova para a mais antiga, até achar uma conhecida.
    Na primeira leitura da conversa, até a data de corte."""
    novas = []
    for pagina in range(1, LIMITE_PAGINAS + 1):
        corpo = cliente.chamar("chatMessages", {"chat_id": int(chat_id), "page": pagina, "limit": POR_PAGINA_MSGS})
        lote = corpo["data"]
        for m in lote:
            if str(m["id"]) in vistos:
                return novas
            quando = utc(m.get("created_at"))
            if not vistos and quando and quando < desde_dt:
                return novas
            novas.append(m)
        if len(lote) < POR_PAGINA_MSGS:
            break
    return novas


def varrer(cliente, estado, agora, desde, mapa, avisar=print, ig=None, desde_respostas=None):
    """Uma varredura. Devolve (linhas novas, conversas liberadas para a IA) e atualiza o estado em memória.
    Com `ig` (ClienteIgIntel), junta também as respostas dadas pelo app do Instagram."""
    desde_dt = datetime.combine(desde, datetime.min.time(), tzinfo=timezone.utc)
    info = {}
    candidatas = conversas_candidatas(cliente, estado, agora, desde, info)
    equipe = None
    linhas = []
    detalhes = {}
    for cid, lead_id in candidatas.items():
        conhecida = estado["conversas"].get(cid) or {}
        vistos = set(conhecida.get("ids") or [])
        novas = mensagens_novas(cliente, cid, vistos, desde_dt)
        if not novas:
            if not conhecida:
                estado["conversas"][cid] = {"lead_id": lead_id, "ultima_msg_em": None, "ids": [], "ia_liberada": True}
            continue
        detalhe = detalhes[cid] = cliente.chamar("chatGet", {"id": int(cid)})
        canal = ((detalhe.get("device") or {}).get("type") or "")
        lead = detalhe.get("lead") or {}
        if equipe is None and any(m.get("from") == "team" for m in novas):
            equipe = nomes_da_equipe(cliente)
        nome = nome_do_chat(lead, canal)
        telefone = re.sub(r"\D", "", lead.get("phone") or "")
        for m in novas:
            linha = linha_da_mensagem(m, cid, nome, telefone, mapa, equipe or {}, canal, cliente.tipo_do_link)
            if linha:
                linhas.append(linha)
        ids = [str(m["id"]) for m in sorted(novas, key=lambda m: m.get("created_at") or "")]
        ultima = max((utc(m.get("created_at")) for m in novas if utc(m.get("created_at"))), default=None)
        anterior = utc(conhecida.get("ultima_msg_em"))
        estado["conversas"][cid] = dict(conhecida, **{
            "lead_id": lead_id,
            "ultima_msg_em": iso_utc(max(filter(None, (ultima, anterior)))) if (ultima or anterior) else None,
            "ids": ((conhecida.get("ids") or []) + ids)[-IDS_POR_CONVERSA:],
            "ia_liberada": False,
        })
        # Mesmo com as respostas do app desligadas: quando forem ligadas, o eco do que o SellFlux já enviou não repete
        guardar_envios(estado["conversas"][cid], novas)

    if ig is not None:
        for cid, dados in info.items():
            if cid in estado["conversas"]:
                estado["conversas"][cid].update({k: v for k, v in dados.items() if v})
        linhas += juntar_respostas(cliente, ig, estado, agora, desde_respostas or desde, mapa, detalhes, avisar)

    liberadas = []
    for cid, c in estado["conversas"].items():
        ultima = utc(c.get("ultima_msg_em"))
        if not c.get("ia_liberada") and ultima and agora - ultima >= timedelta(minutes=ESPERA_IA_MIN):
            c["ia_liberada"] = True
            liberadas.append(cid)
    return linhas, liberadas


def rodar(base, cliente, agora=None, desde=None, mapa_caminho=None, avisar=print, ig=None):
    """Uma varredura completa com gravação. Devolve o código de saída (SAIDA_*). `ig`: ClienteIgIntel, ou None (o
    padrão: sem as respostas do app do Instagram, tudo como antes)."""
    agora = agora or datetime.now(timezone.utc)
    cam = caminhos(base)
    estado = ler_estado(cam["estado"])
    desde_respostas = desde or (agora - timedelta(days=RESPOSTAS_JANELA_DIAS)).date()
    desde = desde or (agora - timedelta(days=JANELA_DIAS)).date()
    mapa = ler_mapa(mapa_caminho or cam["mapa"])
    try:
        linhas, liberadas = varrer(cliente, estado, agora, desde, mapa, avisar, ig=ig, desde_respostas=desde_respostas)
    except ErroSellFlux as e:
        falha = ler_estado(cam["estado"])   # o estado do disco, sem nada pela metade
        falha["ultima_falha"] = {"em": iso_utc(agora), "motivo": str(e)[:160]}
        gravar_json(cam["estado"], falha)
        avisar(f"   ❌ Não consegui consultar o SellFlux: {e}")
        return SAIDA_FALHA
    arquivo = gravar_csv(cam["raw"], linhas, agora) if linhas else None
    estado.update(varredura_em=iso_utc(agora), ultima_falha=None)
    gravar_json(cam["estado"], estado)   # depois do CSV: se cair no meio, o 01 descarta as repetidas
    conversas = len({l['Chat_ID'] for l in linhas})
    if arquivo:
        avisar(f"   [OK] {len(linhas)} mensagem(ns) nova(s) em {conversas} conversa(s) → raw/{os.path.basename(arquivo)}")
        return SAIDA_CSV
    if liberadas:
        avisar(f"   {len(liberadas)} conversa(s) completaram {ESPERA_IA_MIN} min sem mensagem: podem ir para a IA")
        return SAIDA_IA
    avisar("   Nada novo no SellFlux.")
    return SAIDA_NADA


# ──────────────────────────────────────────────
# RESPOSTAS PELO APP DO INSTAGRAM (Zernio, pela rota do ig-intel)
# ──────────────────────────────────────────────

def _variavel(nome):
    """Do registro do usuário (onde o setx grava; vale sem reiniciar), depois do ambiente. Com MRMOTOS_SEM_REGISTRO=1
    (os testes) só o ambiente vale. Como o atualizar.variavel."""
    if sys.platform == "win32" and os.environ.get("MRMOTOS_SEM_REGISTRO") != "1":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                valor = str(winreg.QueryValueEx(k, nome)[0] or "").strip()
                if valor:
                    return valor
        except OSError:
            pass
    return (os.environ.get(nome) or "").strip()


def respostas_ligadas():
    return _variavel(VARIAVEL_RESPOSTAS) == "1"


def token_igintel():
    return _variavel(VARIAVEL_TOKEN_IGINTEL) or None


def api_igintel():
    """MRMOTOS_IGINTEL_URL (a mesma do instagram_estoque.py) até o /api; sem ela, o ig-intel deste PC."""
    url = _variavel("MRMOTOS_IGINTEL_URL")
    return url[:url.index("/api/") + 4] if "/api/" in url else IGINTEL_API_PADRAO


class ClienteIgIntel:
    """Lê GET /api/inbox/respostas do ig-intel (só leitura, token Bearer). O token não aparece em erro nem saída."""

    def __init__(self, chave, api=None, abrir=None, tempo_limite=TEMPO_IGINTEL):
        self._chave = (chave or "").strip()
        self._api = (api or api_igintel()).rstrip("/")
        self._abrir = abrir or urllib.request.urlopen
        self._tempo = tempo_limite

    def respostas(self, desde):
        if not self._chave:
            raise ErroIgIntel(f"sem token do ig-intel ({VARIAVEL_TOKEN_IGINTEL})")
        url = f"{self._api}{ROTA_RESPOSTAS}?desde={desde.isoformat()}"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {self._chave}",
                                                   "Accept": "application/json", "User-Agent": "mrmotos-painel/1.0"})
        try:
            with self._abrir(req, timeout=self._tempo) as r:
                corpo = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise ErroIgIntel(f"ig-intel respondeu HTTP {e.code}") from None
        except (urllib.error.URLError, OSError) as e:
            raise ErroIgIntel(f"ig-intel fora do ar ({type(e).__name__})") from None
        except ValueError:
            raise ErroIgIntel("ig-intel: resposta fora do formato (não é JSON)") from None
        if not isinstance(corpo, dict) or not isinstance(corpo.get("items"), list):
            raise ErroIgIntel("ig-intel: resposta fora do formato (sem items)")
        for item in corpo["items"]:
            if not isinstance(item, dict) or not all(item.get(k) for k in ("id", "participant_id", "created_at")):
                raise ErroIgIntel("ig-intel: resposta fora do formato (item sem id, participant_id ou created_at)")
        return corpo


def igsid_do_chat(origem):
    """'ig_<conta>_<IGSID>' (o `from` do atendimento do Instagram no SellFlux) → IGSID; outro formato → None."""
    m = RE_IGSID.match(str(origem or ""))
    return m.group(1) if m else None


def dados_do_atendimento(item):
    criado = utc(item.get("created_at"))
    return {"ig": igsid_do_chat(item.get("from")), "criado_em": iso_utc(criado) if criado else None}


def assinatura(texto, midia=False):
    """Hash curto do texto normalizado (minúsculas, espaços juntos, 200 primeiros caracteres): compara a resposta do
    Zernio com o envio do SellFlux sem guardar o texto. Foto, vídeo, áudio ou link de mídia contam como "mídia"."""
    texto = (texto or "").strip()
    if midia or (RE_URL_SO.match(texto) and RE_MIDIA.match(texto)):
        base = "<midia>"
    else:
        base = re.sub(r"\s+", " ", texto.lower())[:200]
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:16]


def guardar_envios(conversa, mensagens):
    """Horário e assinatura do que a loja mandou pelo SellFlux (equipe, IA ou app), para não repetir o eco do Zernio."""
    envios = conversa.get("envios") or []
    for m in mensagens:
        quando = utc(m.get("created_at"))
        if m.get("internal") or m.get("from") in ("client", "internal") or not quando:
            continue
        envios.append([iso_utc(quando), assinatura(m.get("message"))])
    conversa["envios"] = envios[-ENVIOS_POR_CONVERSA:]


def preencher_ig(cliente, estado, agora):
    """Uma vez por dia, enquanto houver conversa conhecida sem IGSID (estado gravado antes desta versão): lista os
    atendimentos dos últimos 30 dias para ligar cada um ao cliente do Instagram."""
    z = estado.setdefault("zernio", {})
    hoje = agora.astimezone(timezone.utc).date()
    if all(c.get("ig") for c in estado["conversas"].values()) or z.get("ig_preenchido_em") == hoje.isoformat():
        return
    inicio = hoje - timedelta(days=JANELA_DIAS)
    for item in paginar(cliente, "chatList", {"start_date": inicio.isoformat(), "end_date": hoje.isoformat()},
                        POR_PAGINA_CHATS):
        conversa = estado["conversas"].get(str(item["id"]))
        if conversa is not None:
            conversa.update({k: v for k, v in dados_do_atendimento(item).items() if v})
    z["ig_preenchido_em"] = hoje.isoformat()


def conversa_da_resposta(por_ig, igsid, quando):
    """O atendimento do cliente aberto por último antes da resposta (com 2 min de folga); None se não houver."""
    abertas = [(criado, cid) for criado, cid in por_ig.get(igsid, []) if criado - JUNCAO <= quando]
    return max(abertas)[1] if abertas else None


def anexo_e_midia(item):
    return not str(item.get("text") or "").strip() and any(
        str((a or {}).get("type")) in TIPO_ANEXO for a in item.get("attachments") or [])


def linha_da_resposta(item, quando, chat_id, nome, telefone, mapa, canal):
    """Uma resposta do app no formato das exportações (COLUNAS). Mídia sem link (o endereço da Meta vence e não sai
    do ig-intel): só o tipo."""
    tipos = [str((a or {}).get("type") or "") for a in item.get("attachments") or []]
    texto = str(item.get("text") or "").strip()
    tipo = "chat"
    if not texto and tipos:
        tipo = TIPO_ANEXO.get(tipos[0], "chat")
        texto = "" if tipo != "chat" else TEXTO_ANEXO.get(tipos[0], "[anexo]")
    elif item.get("text_truncated"):
        texto += " [cortado]"
    criado = quando.astimezone(GOIANIA).strftime("%d-%m-%Y %H:%M:%S")
    return {'Autor': autor_da_mensagem({"from": "device"}, mapa, {}, canal), 'Chat': nome, 'Nº do Chat': telefone,
            'Chat_ID': f"sf_{chat_id}", 'Tipo': tipo, 'Status': 'Enviada', 'Criado em': criado, 'Enviado em': criado,
            'Texto': texto, 'Link': ''}


def juntar_respostas(cliente, ig, estado, agora, desde_padrao, mapa, detalhes, avisar=print):
    """Linhas das respostas dadas pelo app do Instagram. Falha do ig-intel (ou qualquer erro aqui que não seja do
    SellFlux) não derruba a leitura: fica em estado["zernio"]["ultima_falha"] e devolve []."""
    z = estado.setdefault("zernio", {})
    lido = utc(z.get("lido_em"))
    desde = (lido - timedelta(days=1)).date() if lido else desde_padrao
    desde = max(desde, (agora - timedelta(days=RESPOSTAS_MAX_DIAS)).date())
    conversas = estado["conversas"]
    try:
        preencher_ig(cliente, estado, agora)
        corpo = ig.respostas(desde)
        por_ig = {}
        for cid, c in conversas.items():
            criado = utc(c.get("criado_em"))
            if c.get("ig") and criado:
                por_ig.setdefault(c["ig"], []).append((criado, cid))
        linhas, contagem = [], {"respostas": 0, "repetidas": 0, "sem_conversa": 0, "esperando": 0}
        marcar = []   # (conversa, id) só depois de tudo dar certo: com erro no meio, a próxima leitura refaz
        for item in sorted(corpo["items"], key=lambda i: str(i.get("created_at"))):
            quando = utc(item.get("created_at"))
            if not quando:
                continue
            if agora - quando < JUNCAO:
                contagem["esperando"] += 1
                continue
            cid = conversa_da_resposta(por_ig, str(item["participant_id"]), quando)
            if cid is None:
                contagem["sem_conversa"] += 1
                continue
            conversa, mid = conversas[cid], str(item["id"])
            if mid in (conversa.get("ids_zernio") or []) or any(m == mid for _, m in marcar):
                continue
            marcar.append((conversa, mid))
            sinal = assinatura(item.get("text"), midia=anexo_e_midia(item))
            if any(s == sinal and abs((utc(t) or quando) - quando) <= JUNCAO for t, s in conversa.get("envios") or []):
                contagem["repetidas"] += 1
                continue
            if cid not in detalhes:
                detalhes[cid] = cliente.chamar("chatGet", {"id": int(cid)})
            canal = ((detalhes[cid].get("device") or {}).get("type") or "instagram")
            lead = detalhes[cid].get("lead") or {}
            linhas.append(linha_da_resposta(item, quando, cid, nome_do_chat(lead, canal),
                                            re.sub(r"\D", "", lead.get("phone") or ""), mapa, canal))
            contagem["respostas"] += 1
    except ErroSellFlux:
        raise
    except Exception as e:   # ig-intel fora, token, formato ou erro inesperado: o SellFlux segue sem as respostas
        motivo = str(e)[:160] if isinstance(e, ErroIgIntel) else f"erro ao juntar ({type(e).__name__})"
        z["ultima_falha"] = {"em": iso_utc(agora), "motivo": motivo}
        avisar(f"   ⚠️ Respostas do app do Instagram fora desta leitura: {motivo}")
        return []
    for conversa, mid in marcar:
        conversa["ids_zernio"] = ((conversa.get("ids_zernio") or []) + [mid])[-IDS_ZERNIO_POR_CONVERSA:]
    for linha in linhas:
        conversa = conversas[linha['Chat_ID'][3:]]
        quando = datetime.strptime(linha['Criado em'], "%d-%m-%Y %H:%M:%S").replace(tzinfo=GOIANIA)
        anterior = utc(conversa.get("ultima_msg_em"))
        conversa["ultima_msg_em"] = iso_utc(max(filter(None, (quando, anterior))))
        conversa["ia_liberada"] = False
    z.update(lido_em=iso_utc(agora), ultima_falha=None, **contagem)
    if linhas or contagem["repetidas"]:
        avisar(f"   [OK] {contagem['respostas']} resposta(s) do app do Instagram"
               f" ({contagem['repetidas']} já vinda(s) do SellFlux, {contagem['sem_conversa']} sem conversa no SellFlux)")
    return linhas


COMO_PREENCHER = ("Para cada pessoa, escreva em \"painel\" o nome do vendedor exatamente como aparece na aba Vendedores "
                  "do Painel (ex.: \"Bruna Costa - Consultora de Vendas MR Motos\"). Vazio = fica o nome do SellFlux. "
                  "\"app\" = em nome de quem ficam as respostas dadas pelo app do Instagram (vazio = \"Equipe (app do "
                  "Instagram)\"). Não apague o número da frente: é o id da pessoa no SellFlux.")


def mapa_equipe(base, cliente, avisar=print):
    """Grava dados/vendedores_alias.json com quem falta da equipe do SellFlux ({"sellflux": nome lá, "painel": ""}),
    para o dono preencher o nome de cada vendedor no painel. Quem já está no arquivo não muda; "painel" vazio não vale
    (fica o nome do SellFlux), então o arquivo recém-gravado não muda nada até ser preenchido."""
    caminho = caminhos(base)["mapa"]
    atual = ler_json(caminho, {}) or {}
    equipe = nomes_da_equipe(cliente)
    if not equipe:
        raise ErroSellFlux("teamList não trouxe a equipe")
    novos = {uid: {"sellflux": nome, "painel": ""} for uid, nome in equipe.items() if uid not in atual}
    atual.update(novos)
    atual.setdefault("app", {"painel": ""})
    atual.setdefault("_como_preencher", COMO_PREENCHER)
    gravar_json(caminho, atual)
    avisar(f"   [OK] {len(novos)} pessoa(s) da equipe acrescentada(s) em {caminho} ({len(equipe)} no SellFlux)."
           " Preencha \"painel\" com o nome de cada vendedor no painel; \"app\" é quem responde pelo app do Instagram.")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description="Lê as conversas do SellFlux (só leitura) para o painel")
    ap.add_argument("--base", default=BASE_PADRAO, help="pasta com raw/ e dados/ (padrão: a do projeto)")
    ap.add_argument("--desde", help="primeira carga a partir desta data (AAAA-MM-DD; padrão: 30 dias)")
    ap.add_argument("--mapa", help="mapa de vendedores (padrão: BASE/dados/vendedores_alias.json)")
    ap.add_argument("--mapa-equipe", action="store_true", help="grava o mapa de vendedores com a equipe do SellFlux")
    args = ap.parse_args()
    print("=" * 60)
    print("FASE 0s: LEITURA DO SELLFLUX")
    print("=" * 60)
    try:
        cliente = ClienteSellFlux(token())
        if args.mapa_equipe:
            mapa_equipe(args.base, cliente)
            return SAIDA_NADA
    except ErroSellFlux as e:
        print(f"   ❌ {e}")
        return SAIDA_FALHA
    desde = datetime.strptime(args.desde, "%Y-%m-%d").date() if args.desde else None
    ig = ClienteIgIntel(token_igintel()) if respostas_ligadas() else None
    return rodar(os.path.abspath(args.base), cliente, desde=desde, mapa_caminho=args.mapa, ig=ig)


if __name__ == "__main__":
    sys.exit(main())
