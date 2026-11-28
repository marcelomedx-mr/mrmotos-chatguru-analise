# -*- coding: utf-8 -*-
"""Tela de Saúde (spec 016, item 1): o Painel junta a saúde de todos os sistemas numa lista só.

Cada sistema publica `GET /api/saude` no formato comum (`tests/contratos/saude.v1.json`): para cada fonte, quando deu
certo pela última vez, quando falhou, uma mensagem fixa e o prazo em horas. Quem lê (aqui) calcula o estado:

    vermelho  a última coisa que aconteceu foi um erro, ou o sistema não respondeu agora
    amarelo   passou do prazo sem dar certo, nunca deu certo, ou o sistema mandou um aviso
    verde     deu certo dentro do prazo

Fontes:
  - painel: rodada, classificação da IA, exportação do ChatGuru, leitura do SellFlux, respostas do Zernio e
    estoque do Dossiê, tirados do que o próprio Painel já guarda (nunca o motivo da falha, que pode ter dado de cliente);
  - dossie e ig-intel: a rota `/api/saude` de cada um (3 s cada; o IG Intel com o token de leitura do Painel);
  - site: `estoque.json` público responde, e quando o estoque foi publicado;
  - backup: o resumo que o backup do Drive manda ao terminar (`POST /api/saude/backup`, só deste computador, com o
    token MRMOTOS_SAUDE_TOKEN). O Painel não abre arquivo de outra pasta.

Nada que vem de fora passa sem limpeza (`limpar`): só nomes de fonte simples, datas, números e mensagens curtas.
Mensagem com cara de placa, telefone ou CPF é trocada por "mensagem omitida".
"""

import hmac
import json
import os
import re
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
DADOS_DIR = os.path.join(BASE, "dados")
VERSAO = 1
TEMPO = 3                    # s: cada sistema tem 3 s para responder
GERAL_SEGUNDOS = 20          # uma consulta geral serve a todas as telas abertas por 20 s
ARQUIVO_BACKUP = "saude_backup.json"
VAR_TOKEN = "MRMOTOS_SAUDE_TOKEN"
URL_SITE = "https://mrmotos.com.br/api/estoque.json"
CORPO_MAX = 64 * 1024        # resposta de saúde maior que isso não é saúde
SITE_MAX = 4 * 1024 * 1024   # o estoque.json do site tem a lista de motos inteira

RE_FONTE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
RE_SENSIVEL = re.compile(r"[A-Za-z]{3}-?\d[A-Za-z0-9]\d{2}|\d[\d .()/-]{7,}\d|@")
FONTES_MAX = 40
MENSAGEM_MAX = 160
PRAZO_MAX = 24 * 400

NOMES_SISTEMAS = {"painel": "Painel", "dossie": "Dossiê", "ig-intel": "IG Intel", "site": "Site", "backup": "Backup do Drive"}
NOMES_FONTES = {
    "painel": {"rodada": "Rodada do painel", "classificacao_ia": "Classificação da IA",
               "chatguru": "Exportação do ChatGuru", "sellflux": "Leitura do SellFlux",
               "respostas_zernio": "Respostas do Instagram", "estoque_dossie": "Estoque do Dossiê",
               "banco_painel": "Banco do Painel × arquivos", "banco_rodada": "Banco do Painel × rodada"},
    "dossie": {"rodada": "Rodada do Dossiê", "site": "Conferência do site", "revendamais": "RevendaMais",
               "instagram": "Instagram", "anuncios": "Anúncios", "destaques": "Destaques", "laudos": "Laudos",
               "ajustes": "Ajustes", "pdfs": "PDFs", "outros": "Outras etapas", "backup": "Backup do Dossiê",
               "fila": "Fila de tarefas"},
    "ig-intel": {"agendador": "Agendador", "posts": "Posts", "insights_conta": "Insights da conta", "stories": "Stories",
                 "conta_zernio": "Conta no Zernio", "token_zernio": "Token do Zernio",
                 "estoque_dossie": "Estoque do Dossiê", "publicacao_reels": "Publicação de reels",
                 "backup": "Backup do IG Intel"},
    "site": {"responde": "Site no ar", "estoque_publicado": "Estoque publicado"},
    "backup": {"backup": "Backup do Drive", "diario": "Cópia diária", "d1": "Banco do site (D1)",
               "painel_semanal": "Painel (semanal)", "midia_semanal": "Fotos e vídeos das motos (semanal)",
               "projetos_midia": "Mídia dos projetos (semanal)", "teste_restauracao": "Teste de restauração"},
}

_lock = threading.Lock()
_ultimas = {}                # sistema → {"doc", "ok_em", "falhou_em", "aviso"}
_geral = {"ate": 0.0, "dados": None}
_marcas = {}                 # fonte do painel → {"ok": instante, "erro": instante}


# ── instantes ────────────────────────────────────────────────────────────────

def agora():
    return datetime.now().astimezone()


def instante(valor):
    """Texto ISO (com Z, com fuso ou sem fuso = hora deste computador) → datetime com fuso; o resto → None."""
    if not isinstance(valor, str) or not 10 <= len(valor) <= 40:
        return None
    try:
        d = datetime.fromisoformat(valor.replace("Z", "+00:00"))
    except ValueError:
        return None
    return d.astimezone() if d.tzinfo is None else d


def iso(valor):
    d = instante(valor) if isinstance(valor, str) else valor
    return d.astimezone().isoformat(timespec="seconds") if d else None


def hora(d):
    return d.astimezone().strftime("%H:%M")


# ── limpeza do que vem de fora ───────────────────────────────────────────────

def _mensagem(valor):
    if not isinstance(valor, str) or not valor.strip():
        return None
    texto = valor.strip()[:MENSAGEM_MAX]
    return "mensagem omitida" if RE_SENSIVEL.search(texto) else texto


def _prazo(valor):
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not 0 < valor <= PRAZO_MAX:
        return None
    return valor


def fonte(nome, ultimo_ok=None, ultimo_erro=None, mensagem=None, prazo_horas=None):
    return {"fonte": nome, "ultimo_ok": iso(ultimo_ok), "ultimo_erro": iso(ultimo_erro),
            "mensagem": _mensagem(mensagem), "prazo_horas": _prazo(prazo_horas)}


def limpar(doc, sistema):
    """Documento de saúde de outro sistema → só o que a tela usa. ValueError se não for o formato comum."""
    if not isinstance(doc, dict) or doc.get("versao") != VERSAO or doc.get("sistema") != sistema:
        raise ValueError("formato de saúde inesperado")
    fontes = doc.get("fontes")
    if not isinstance(fontes, list):
        raise ValueError("formato de saúde inesperado")
    limpas = []
    for f in fontes[:FONTES_MAX]:
        if isinstance(f, dict) and isinstance(f.get("fonte"), str) and RE_FONTE.match(f["fonte"]):
            limpas.append(fonte(f["fonte"], f.get("ultimo_ok"), f.get("ultimo_erro"), f.get("mensagem"), f.get("prazo_horas")))
    return {"sistema": sistema, "versao": VERSAO, "gerado_em": iso(doc.get("gerado_em")), "fontes": limpas}


# ── estado ───────────────────────────────────────────────────────────────────

def estado(f, momento=None):
    momento = momento or agora()
    ok, erro = instante(f.get("ultimo_ok")), instante(f.get("ultimo_erro"))
    if erro and (not ok or erro >= ok):
        return "vermelho"
    prazo = f.get("prazo_horas")
    if not ok or (prazo and momento - ok > timedelta(hours=prazo)) or f.get("mensagem"):
        return "amarelo"
    return "verde"


PIOR = {"verde": 0, "amarelo": 1, "vermelho": 2}


def pior(estados, padrao="verde"):
    return max(estados, key=PIOR.get, default=padrao)


# ── fontes do próprio painel ─────────────────────────────────────────────────

def marcar(nome, ok):
    """Leituras que o Painel faz ao vivo (estoque do Dossiê) contam aqui quando deram certo ou não."""
    with _lock:
        _marcas.setdefault(nome, {})["ok" if ok else "erro"] = agora()


def _ler_json(caminho):
    try:
        with open(caminho, encoding="utf-8") as f:
            dados = json.load(f)
    except (OSError, ValueError):
        return {}
    return dados if isinstance(dados, dict) else {}


def _falha_em(registro):
    return registro.get("em") if isinstance(registro, dict) else None


def fonte_banco(dados_dir, ligado, nome="banco_painel", arquivo="painel_banco_comparacao.json"):
    """Semana de conferência das etapas 7a e 7b (spec 016): a comparação diária do banco do Painel com os arquivos."""
    if not ligado:
        return None
    r = _ler_json(os.path.join(dados_dir, arquivo))
    if not r:
        return fonte(nome, mensagem="nenhuma comparação ainda (a vigia compara uma vez por dia)", prazo_horas=26)
    dif = r.get("diferencas")
    if isinstance(dif, int) and not isinstance(dif, bool) and dif == 0:
        return fonte(nome, r.get("em"), prazo_horas=26)
    texto = f"{dif} diferença(s) entre o banco e os arquivos" if isinstance(dif, int) else "comparação não terminou"
    return fonte(nome, None, r.get("em"), texto, 26)


def fontes_painel(dados_dir=DADOS_DIR, meta=None, chatguru_ligado=True, sellflux_ligado=False, banco_ligado=False,
                  rodada_ligada=False):
    """Do que o Painel já guarda: só horários e o resultado de cada etapa, nunca o motivo da falha."""
    fontes = []
    etapas = _ler_json(os.path.join(dados_dir, "atualizacao_etapas.json"))
    concluido = etapas.get("concluido_em")
    resultado = etapas.get("etapas") if isinstance(etapas.get("etapas"), dict) else {}
    if concluido:
        falhou = resultado.get("painel") == "falhou"
        fontes.append(fonte("rodada", None if falhou else concluido, concluido if falhou else None,
                            "a última rodada não montou o painel" if falhou else None, 26))
        ia = resultado.get("ia")
        if ia in ("ok", "parcial", "falhou"):
            fontes.append(fonte("classificacao_ia", None if ia == "falhou" else concluido, concluido if ia == "falhou" else None,
                                "parte das conversas ficou para a próxima rodada" if ia == "parcial" else None, 26))
    else:
        fontes.append(fonte("rodada", mensagem="nenhuma rodada registrada nesta pasta", prazo_horas=26))
    if chatguru_ligado:
        ate = (meta or {}).get("chatguru_ate")
        fontes.append(fonte("chatguru", ate, None, None if ate else "nenhuma exportação do ChatGuru lida", 26))
    leitor = _ler_json(os.path.join(dados_dir, "sellflux_estado.json"))
    if sellflux_ligado:
        falha = _falha_em(leitor.get("ultima_falha"))
        fontes.append(fonte("sellflux", leitor.get("varredura_em"), falha,
                            "a última leitura falhou" if falha else None, 0.5))
    zernio = leitor.get("zernio") if isinstance(leitor.get("zernio"), dict) else None
    if zernio is not None:
        falha = _falha_em(zernio.get("ultima_falha"))
        fontes.append(fonte("respostas_zernio", zernio.get("lido_em"), falha,
                            "a última leitura falhou" if falha else None, 2))
    with _lock:
        marca = dict(_marcas.get("estoque_dossie") or {})
    fontes.append(fonte("estoque_dossie", marca.get("ok"), marca.get("erro"),
                        None if marca else "ninguém abriu o estoque desde que o Painel ligou", 3))
    for banco in (fonte_banco(dados_dir, banco_ligado),
                  fonte_banco(dados_dir, rodada_ligada, "banco_rodada", "painel_rodada_comparacao.json")):
        if banco:
            fontes.append(banco)
    return {"sistema": "painel", "versao": VERSAO, "gerado_em": iso(agora()), "fontes": fontes}


# ── backup do Drive (o script avisa o Painel) ────────────────────────────────

def token_backup():
    """setx grava no registro do usuário; o Painel aberto antes do setx não enxerga a variável no ambiente."""
    if os.environ.get(VAR_TOKEN):
        return os.environ[VAR_TOKEN]
    if sys.platform == "win32" and os.environ.get("MRMOTOS_SEM_REGISTRO") != "1":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                return winreg.QueryValueEx(k, VAR_TOKEN)[0] or None
        except OSError:
            pass
    return None


def token_confere(cabecalho, esperado):
    if not esperado or not isinstance(cabecalho, str) or not cabecalho.startswith("Bearer "):
        return False
    return hmac.compare_digest(cabecalho[7:].strip().encode("utf-8"), esperado.encode("utf-8"))


def gravar_backup(doc, dados_dir=DADOS_DIR):
    """Guarda o resumo limpo que o backup mandou. ValueError se não for o formato comum com sistema "backup"."""
    limpo = dict(limpar(doc, "backup"), recebido_em=iso(agora()))
    os.makedirs(dados_dir, exist_ok=True)
    caminho = os.path.join(dados_dir, ARQUIVO_BACKUP)
    tmp = caminho + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(limpo, f, ensure_ascii=False, indent=1)
    os.replace(tmp, caminho)
    return limpo


def fontes_backup(dados_dir=DADOS_DIR):
    guardado = _ler_json(os.path.join(dados_dir, ARQUIVO_BACKUP))
    try:
        return limpar(guardado, "backup")
    except ValueError:
        return {"sistema": "backup", "versao": VERSAO, "gerado_em": None,
                "fontes": [fonte("backup", mensagem="o backup do Drive ainda não avisou o Painel", prazo_horas=26)]}


# ── outros sistemas ──────────────────────────────────────────────────────────

def _ler_url(url, cabecalhos=None, tempo=TEMPO, limite=CORPO_MAX):
    req = urllib.request.Request(url, headers=dict({"User-Agent": "MRMotos-Painel/1.0", "Accept": "application/json"},
                                                   **(cabecalhos or {})))
    with urllib.request.urlopen(req, timeout=tempo) as r:
        corpo = r.read(limite + 1)
    if len(corpo) > limite:
        raise ValueError("resposta grande demais")
    return json.loads(corpo.decode("utf-8"))


def consultar_dossie(url_base, tempo=TEMPO):
    return limpar(_ler_url(url_base.rstrip("/") + "/api/saude", tempo=tempo), "dossie")


def consultar_ig(api, token, tempo=TEMPO):
    """`api` termina em /api (instagram_estoque.API). Sem o token de leitura do Painel, nem tenta."""
    if not token:
        raise PermissionError("sem token")
    return limpar(_ler_url(api.rstrip("/") + "/saude", {"Authorization": f"Bearer {token}"}, tempo), "ig-intel")


def consultar_site(url=URL_SITE, tempo=TEMPO):
    dados = _ler_url(url, tempo=tempo, limite=SITE_MAX)
    if not isinstance(dados, dict) or not isinstance(dados.get("motos"), list):
        raise ValueError("estoque do site em formato inesperado")
    momento = agora()
    return {"sistema": "site", "versao": VERSAO, "gerado_em": iso(momento),
            "fontes": [fonte("responde", momento, prazo_horas=1),
                       fonte("estoque_publicado", dados.get("atualizadoEm"),
                             mensagem=None if instante(dados.get("atualizadoEm")) else "o site não diz quando publicou")]}


AVISOS = {PermissionError: "sem o token de leitura do Painel no IG Intel"}


def _consultar(sistema, funcao):
    """Uma consulta; guarda a última boa. Falhou: a última boa segue na tela, com o aviso da hora da falha."""
    momento = agora()
    try:
        doc, aviso = funcao(), None
    except Exception as e:   # rede, formato, token: o texto do erro nunca sai daqui
        doc, aviso = None, AVISOS.get(type(e), f"não consegui consultar às {hora(momento)}")
    with _lock:
        ultima = _ultimas.setdefault(sistema, {"doc": None, "ok_em": None, "falhou_em": None, "aviso": None})
        if doc is not None:
            ultima.update(doc=doc, ok_em=momento, falhou_em=None, aviso=None)
        else:
            ultima.update(falhou_em=momento, aviso=aviso)
        return dict(ultima)


def nome_fonte(sistema, nome):
    return NOMES_FONTES.get(sistema, {}).get(nome) or nome.replace("_", " ").capitalize()


def _sistema(sistema, ultima, momento):
    doc = ultima.get("doc") or {"fontes": []}
    fontes = []
    for f in doc["fontes"]:
        fontes.append(dict(f, nome=nome_fonte(sistema, f["fonte"]),
                           estado=estado(f, momento)))
    falhou = ultima.get("falhou_em") is not None
    return {"sistema": sistema, "nome": NOMES_SISTEMAS.get(sistema, sistema),
            "estado": "vermelho" if falhou else pior((f["estado"] for f in fontes)),
            "consultado_em": iso(ultima.get("ok_em")), "falhou_em": iso(ultima.get("falhou_em")),
            "aviso": ultima.get("aviso"), "fontes": fontes}


def geral(consultas, locais, momento=None):
    """consultas: {sistema: função sem argumento que devolve o documento limpo}, rodadas juntas (3 s cada);
    locais: documentos já prontos (painel, backup). Devolve a lista na ordem: locais primeiro, depois os outros."""
    momento = momento or agora()
    sistemas = [_sistema(doc["sistema"], {"doc": doc, "ok_em": momento}, momento) for doc in locais]
    if consultas:
        with ThreadPoolExecutor(max_workers=len(consultas)) as grupo:
            futuros = {nome: grupo.submit(_consultar, nome, funcao) for nome, funcao in consultas.items()}
            for nome, futuro in futuros.items():
                sistemas.append(_sistema(nome, futuro.result(), momento))
    return {"versao": VERSAO, "gerado_em": iso(momento), "estado": pior(s["estado"] for s in sistemas),
            "sistemas": sistemas}


def geral_guardado(montar):
    """Uma consulta geral vale GERAL_SEGUNDOS para todos (várias telas abertas não multiplicam as consultas)."""
    with _lock:
        if _geral["dados"] is not None and time.monotonic() < _geral["ate"]:
            return _geral["dados"]
    dados = montar()
    with _lock:
        _geral.update(ate=time.monotonic() + GERAL_SEGUNDOS, dados=dados)
    return dados


def esquecer():
    """Para os testes: começa sem nada guardado."""
    with _lock:
        _ultimas.clear()
        _marcas.clear()
        _geral.update(ate=0.0, dados=None)
