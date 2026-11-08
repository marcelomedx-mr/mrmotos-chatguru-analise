# -*- coding: utf-8 -*-
"""
ligar_vendas_rm.py — liga as vendas do RevendaMais às conversas (rodado à mão, não pela atualização).

Para medir a conversão real por vendedor e por canal. Muitas vendas são de salão (o cliente foi direto à loja) e não
têm conversa: o objetivo é ligar o que der com confiança e dizer quanto ficou de fora. A cascata e os níveis de
confiança estão em vendas_rm.py ("cascata venda ↔ conversa"); aqui fica o que precisa do e-mail e da leitura das
conversas inteiras:

  1. Relê os alertas de venda no Gmail só para leitura (caixa aberta em modo somente leitura e BODY.PEEK: nada fica
     marcado como lido), com as credenciais que o vendas_rm.py já usa. O nome e o telefone do comprador ficam só em
     memória. Sem credenciais (ou com --sem-email), segue sem o nome e sem as variações do número do e-mail.
  2. telefone: variações do número do e-mail (sem DDD: com o DDD de cada conversa e com o da loja) → impressões extras
     em vendas_rm_variantes.json; e a cascata do telefone da rodada (contato e números digitados).
  3. nome: o nome do comprador parece o do contato e a conversa estava ativa entre 30 dias antes e 3 dias depois → forte.
  4. moto: a conversa cita a moto vendida (ou o interesse da IA), o vendedor da venda é o responsável e a conversa
     estava ativa na mesma janela → provável se for a única; ambígua (para alguém conferir) se houver várias.
  5. sem candidata → salão.

Grava em --saida (padrão: dados/):
  vendas_rm_variantes.json  {versao, gerado_em, vendas: {id_venda: [impressões]}}: só HMAC, nada em claro
  vendas_ligadas.json       {versao, gerado_em, ligacoes: [{venda, chat_id, metodo, confianca}]}: nome, moto e revisado
  ambiguos_NN.json          vendas com mais de uma candidata, em lotes de 8, com as últimas 40 linhas de cada conversa
                            mascaradas (sem nome, telefone, CPF, placa, e-mail)
  resumo_vendas_ligadas.json  as contagens (sem dado pessoal)
A rodada (03) lê os dois primeiros. O id_venda é opaco (HMAC do número da venda com a chave local), sem o rm_id.

Uso:
  python -P scripts/ligar_vendas_rm.py [--dados PASTA] [--saida PASTA] [--sem-email] [--revisoes ARQ ...]
  --revisoes: decisões de quem conferiu os lotes, [{"venda": "v…", "chat_id": "…"}] (chat_id null = salão):
              entram em vendas_ligadas.json como "revisado" e valem nas próximas execuções.
"""

import argparse
import difflib
import glob
import importlib.util
import json
import os
import re
import sys
import unicodedata
from bisect import bisect_left
from collections import Counter
from datetime import date, datetime, timedelta

AQUI = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(AQUI)


def _vizinho(nome, caminho):
    spec = importlib.util.spec_from_file_location(nome, caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


vendas_rm = _vizinho("vendas_rm", os.path.join(BASE, "vendas_rm.py"))
operacao_local = _vizinho("operacao_local", os.path.join(BASE, "operacao_local.py"))

DIAS_ANTES, DIAS_DEPOIS = 30, 3          # janela de atividade da conversa em volta do dia da venda
TAMANHO_DO_LOTE = 8
LINHAS_POR_CONVERSA = 40
MAX_CANDIDATAS_NO_LOTE = 6
NEGOCIOS_QUE_NAO_COMPRAM = {"venda_para_loja", "consignacao"}
NOME_COMUM = 3   # conversas da base inteira com nome parecido com o do comprador a partir das quais o nome é comum


# ──────────────────────────────────────────────
# ARQUIVOS
# ──────────────────────────────────────────────

def ler_json(caminho, padrao=None):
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


def ler_chave(caminho):
    """A chave da impressão, só leitura: este script nunca cria nem copia a chave."""
    try:
        with open(caminho, "rb") as f:
            chave = f.read()
    except OSError:
        return None
    return chave if len(chave) >= 32 else None


# ──────────────────────────────────────────────
# NOMES (vendedor e comprador)
# ──────────────────────────────────────────────

def sem_acento(texto):
    return "".join(c for c in unicodedata.normalize("NFD", str(texto or "")) if not unicodedata.combining(c))


def nome_curto(nome):
    """O shortName do painel (sandbox_painel/app.js): tira cargo e sufixo; conta "Equipe (app do X)" vira "App do X"."""
    if not nome:
        return ""
    limpo = (nome.replace("Supervisão de Vendas - ", "").replace(" - Consultor de Vendas", "")
             .replace("Consultor de Vendas - ", "").replace(" - Consultora de Vendas MR Motos", "")
             .replace(" Vendedor", "").replace("Marcelo - Análise de Chats por IA", "Marcelo").strip())
    entre = re.search(r"\(([^)]+)\)\s*$", limpo)
    if entre:
        return entre.group(1)[:1].upper() + entre.group(1)[1:]
    partes = limpo.split()
    return f"{partes[0]} {partes[-1]}" if len(limpo) > 20 and len(partes) > 2 else limpo


def pedacos_de_nome(nome):
    return re.findall(r"[a-z0-9]+", sem_acento(nome).lower())


def vendedor_do_painel(nome_rm, vendedores):
    """vendedorDoPainelPeloRM (sandbox_painel/operacao.js) em Python: o nome do RevendaMais ligado a um nome do painel
    (nome inteiro igual; um de 2+ palavras contido no outro; o primeiro nome quando só um vendedor o tem). Na dúvida, None."""
    rm = pedacos_de_nome(nome_rm)
    if not rm:
        return None
    lista = [(v, pedacos_de_nome(v)) for v in vendedores]
    lista = [x for x in lista if x[1]]

    def unico(achados):
        return achados[0][0] if len(achados) == 1 else None
    iguais = [x for x in lista if x[1] == rm]
    if iguais:
        return unico(iguais)

    def contido(a, b):
        return len(a) > 1 and all(p in b for p in a)
    parecidos = [x for x in lista if contido(rm, x[1]) or contido(x[1], rm)]
    if parecidos:
        return unico(parecidos)
    return unico([x for x in lista if x[1][0] == rm[0]])


PARTICULAS = {"de", "da", "do", "das", "dos", "e"}


def palavras_do_nome(nome):
    return [p for p in re.findall(r"[a-z]+", sem_acento(nome).lower()) if len(p) >= 2 and p not in PARTICULAS]


def _mesma_palavra(a, b):
    return a == b or (min(len(a), len(b)) >= 5 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.85)


def nome_parecido(comprador, contato):
    """"forte": o primeiro nome e mais um batem, ou todas as palavras (2+) do contato estão no nome do comprador;
    "primeiro": só o primeiro nome bate; None: não parece."""
    b, c = palavras_do_nome(comprador), palavras_do_nome(contato)
    if not b or not c:
        return None
    comuns = sum(1 for p in c if any(_mesma_palavra(p, q) for q in b))
    primeiro = _mesma_palavra(b[0], c[0])
    if (primeiro and comuns >= 2) or (len(c) >= 2 and comuns == len(c)):
        return "forte"
    return "primeiro" if primeiro else None


# ──────────────────────────────────────────────
# MOTO CITADA NA CONVERSA
# ──────────────────────────────────────────────

MARCAS = {"HONDA", "YAMAHA", "KAWASAKI", "SUZUKI", "BMW", "TRIUMPH", "DUCATI", "KTM", "HARLEY", "DAVIDSON", "ROYAL",
          "ENFIELD", "SHINERAY", "DAFRA", "HAOJUE", "KASINSKI", "TRAXX", "BAJAJ", "BENELLI", "VOGE", "GUZZI", "MV",
          "AGUSTA", "APRILIA", "INDIAN", "CFMOTO", "HUSQVARNA", "ZONTES", "MOTO"}
GENERICAS = {"ABS", "CBS", "FLEX", "EFI", "CC", "ED", "SE", "PRO", "SPORT", "PREMIUM", "EDITION", "SPECIAL", "CLASSIC",
             "TRIPLE", "BLACK", "START", "STANDARD", "LIMITED", "TOURING", "NAKED", "MAX", "PLUS"}


def pecas(texto):
    """"YAMAHA MT-07" e "mt07" viram [MT, 7]: letras e números separados, sem acento, número sem zero à esquerda.
    "R$" sai antes, para "R$ 1250" não virar a BMW R 1250."""
    t = re.sub(r"R\$", " ", sem_acento(texto).upper())
    return [p.lstrip("0") or "0" if p.isdigit() else p for p in re.findall(r"[A-Z]+|\d+", t)]


def assinaturas_moto(veiculo):
    """Sequências de pedaços que, escritas na conversa, indicam a moto vendida: o modelo até o 1º número (com a letra
    que vem colada nele: CB 500 F ≠ CB 500 X), a última palavra antes do número com ele (FZ 25, ZX 10 R) e cada nome
    de versão com o número (TITAN 160, LANDER 250). Sem número: os pares de palavras (ROAD KING) e a palavra única."""
    p = [x for x in pecas(veiculo) if x not in MARCAS]
    assin = set()
    num = next((i for i, x in enumerate(p) if x.isdigit()), None)
    if num is not None:
        fim = num + 1
        if fim < len(p) and len(p[fim]) == 1 and p[fim].isalpha():
            fim += 1
        if num > 0:
            assin.add(tuple(p[:fim]))
            assin.add(tuple(p[num - 1:fim]))
        for palavra in p[fim:]:
            if palavra.isalpha() and len(palavra) >= 4 and palavra not in GENERICAS:
                assin.add((palavra, p[num]))
    else:
        alfa = [x for x in p if x not in GENERICAS]
        assin.update(zip(alfa, alfa[1:]))
        if len(alfa) == 1 and len(alfa[0]) >= 4:
            assin.add((alfa[0],))
    return {a for a in assin if any(x.isalpha() for x in a)}


def anos_da_venda(ano):
    return set(re.findall(r"(?:19|20)\d{2}", str(ano or "")))


VERSOES_GENERICAS = GENERICAS - {"START", "SPORT", "PRO", "SPECIAL", "CLASSIC", "TOURING"}


def palavras_da_versao(veiculo):
    """Os pedaços do nome da moto sem a marca e sem o genérico (ABS, FLEX): CG 160 FAN, TIGER 900 GT. Só quando dizem
    mais que a assinatura (o modelo): para separar uma CG 160 Fan de uma CG 160 Start."""
    p = {x for x in pecas(veiculo) if x not in MARCAS and x not in VERSOES_GENERICAS}
    return p if p - {x for a in assinaturas_moto(veiculo) for x in a} else set()


# ──────────────────────────────────────────────
# CONVERSAS
# ──────────────────────────────────────────────

def dia_da_mensagem(m):
    q = m.get("criado_em") or ""
    return f"{q[6:10]}-{q[3:5]}-{q[0:2]}" if re.match(r"\d{2}[-/]\d{2}[-/]\d{4}", q) else None


def _humana(m):
    """Mensagem de gente: do cliente, ou da equipe entregue e que não é modelo automático (retomada em massa)."""
    return m.get("is_lead") or (m.get("tipo") != "template" and m.get("status") != "Erro"
                                and m.get("autor") not in (None, "", "N/D"))


class Conversa:
    """O que a cascata usa de uma conversa. O texto para procurar a moto é montado só quando preciso."""

    def __init__(self, conv, analise, transcricao, chave):
        self.chat_id = conv["chat_id"]
        self.conv = conv
        self.analise = analise or {}
        self.transcricao = transcricao
        self.nome = (conv.get("tags") or {}).get("nome_limpo") or conv.get("chat_name") or ""
        self.canal = self.analise.get("canal_origem") or "Origem não identificada"
        self.tipo_negocio = (self.analise.get("ia") or {}).get("tipo_negocio")
        self.funil = self.analise.get("estagio_funil")
        self.responsavel = self.analise.get("responsavel_inferido")
        if not self.responsavel:
            self.responsavel = operacao_local.papeis_atendimento(conv)["responsavel_inferido"]
        mensagens = conv.get("mensagens") or []
        self.dias = sorted({d for d in map(dia_da_mensagem, mensagens) if d})
        self.dias_cliente = sorted({dia_da_mensagem(m) for m in mensagens if m.get("is_lead")} - {None})
        self.dias_humanos = sorted({dia_da_mensagem(m) for m in mensagens if _humana(m)} - {None})
        self.autores = {}   # dia → nomes curtos de quem atendeu
        for m in mensagens:
            if not m.get("is_lead") and _humana(m):
                d = dia_da_mensagem(m)
                if d:
                    self.autores.setdefault(d, set()).add(nome_curto(m["autor"]))
        self.primeiro_dia = ((conv.get("metricas") or {}).get("primeira_mensagem_iso") or "")[:10] or (self.dias[0] if self.dias else "")
        self.ficha = vendas_rm.ficha_de_telefones(self.chat_id, conv.get("phone"),
                                                  vendas_rm.textos_do_cliente(mensagens, transcricao),
                                                  self.primeiro_dia, chave)
        self._textos = None

    @staticmethod
    def _tem_dia(dias, de, ate):
        i = bisect_left(dias, de)
        return i < len(dias) and dias[i] <= ate

    def ativa(self, de, ate):
        """O cliente ou alguém da equipe escreveu (sem contar o modelo automático) entre `de` e `ate`."""
        return self._tem_dia(self.dias_humanos, de, ate)

    def cliente_ativo(self, de, ate):
        return self._tem_dia(self.dias_cliente, de, ate)

    def responsaveis(self, de, ate):
        """Quem da equipe escreveu nesta conversa na janela; sem ninguém, o responsável de agora."""
        nomes = set()
        for d, quem in self.autores.items():
            if de <= d <= ate:
                nomes |= quem
        if not nomes and self.responsavel and self.responsavel != "Sem vendedor":
            nomes.add(nome_curto(self.responsavel))
        return nomes

    def _montar_textos(self):
        """[(dia, texto)] de cada mensagem de gente, com os pedaços separados por espaço e espaços nas pontas: procurar
        uma sequência de pedaços vira procurar um trecho de texto, sem juntar mensagens diferentes. Dia None: o
        interesse que a IA leu na conversa inteira e a etiqueta do ChatGuru."""
        if self._textos is None:
            textos = []
            for m in self.conv.get("mensagens") or []:
                if not _humana(m):
                    continue
                partes = [m.get("texto") or ""]
                if self.transcricao and m.get("tipo") == "audio":
                    partes.append(self.transcricao(m.get("link")) or "")
                t = " ".join(pecas(" ".join(partes)))
                if t:
                    textos.append((dia_da_mensagem(m), f" {t} "))
            interesse = self.analise.get("interesse") or {}
            fixo = " ".join(pecas(" ".join(str(interesse.get(k) or "") for k in ("marca", "modelo", "ano")) + " " +
                                  ((self.conv.get("tags") or {}).get("interesse_tag") or "")))
            textos.append((None, f" {fixo} "))
            self._textos = textos
        return self._textos

    def cita(self, assinaturas, de=None, ate=None):
        """A moto aparece no interesse da IA ou numa mensagem de gente (entre `de` e `ate`, quando dados)."""
        procurados = [f" {' '.join(a)} " for a in assinaturas]
        return any(any(p in t for p in procurados) for d, t in self._montar_textos()
                   if d is None or de is None or (d and de <= d <= ate))

    def cita_ano(self, anos, de=None, ate=None):
        return self.cita({(a,) for a in anos}, de, ate) if anos else False

    def cita_versao(self, palavras, de=None, ate=None):
        """Todas as palavras do nome da moto (com a versão: FAN, START, GT) numa mesma mensagem de gente da janela."""
        return bool(palavras) and any(palavras <= set(t.split()) for d, t in self._montar_textos()
                                      if d is None or de is None or (d and de <= d <= ate))


def janela(dia):
    d = date.fromisoformat(dia)
    return (d - timedelta(days=DIAS_ANTES)).isoformat(), (d + timedelta(days=DIAS_DEPOIS)).isoformat()


# ──────────────────────────────────────────────
# E-MAILS ↔ VENDAS
# ──────────────────────────────────────────────

def parear(vendas, alertas, chave):
    """{índice da venda: alerta}. Em ordem: mesmo número do RevendaMais e dia (vendas lidas do Gmail); mesmo dia e
    mesma impressão do telefone (vendas do Dossiê, que guarda a impressão); mesmo dia e mesmo veículo; um veículo
    contido no outro; por fim o único alerta do dia para a única venda do dia ainda sem par."""
    imp = [vendas_rm.impressao(a.get("telefone"), chave) for a in alertas]
    veic = [vendas_rm._pedacos_veiculo(a.get("veiculo")) for a in alertas]
    livres = set(range(len(alertas)))
    par = {}

    def mesmo_dia(v, j):
        return v.get("data") == alertas[j].get("data")
    regras = (
        lambda v, j: bool(v.get("rm_id")) and v["rm_id"] == alertas[j].get("rm_id") and mesmo_dia(v, j),
        lambda v, j: bool(v.get("tel")) and v["tel"] == imp[j] and mesmo_dia(v, j),
        lambda v, j: mesmo_dia(v, j) and vendas_rm._pedacos_veiculo(v.get("veiculo")) == veic[j],
        lambda v, j: mesmo_dia(v, j) and bool(veic[j]) and bool(vendas_rm._pedacos_veiculo(v.get("veiculo"))) and (
            vendas_rm._pedacos_veiculo(v.get("veiculo")) <= veic[j] or veic[j] <= vendas_rm._pedacos_veiculo(v.get("veiculo"))),
    )
    for regra in regras:
        for i, v in enumerate(vendas):
            if i in par:
                continue
            achados = [j for j in livres if regra(v, j)]
            if len(achados) == 1:
                par[i] = alertas[achados[0]]
                livres.discard(achados[0])
    sem_par = {}
    for i, v in enumerate(vendas):
        if i not in par:
            sem_par.setdefault(v.get("data"), []).append(i)
    for dia, indices in sem_par.items():
        do_dia = [j for j in livres if alertas[j].get("data") == dia]
        if len(indices) == 1 and len(do_dia) == 1:
            par[indices[0]] = alertas[do_dia[0]]
            livres.discard(do_dia[0])
    return par


def ler_emails(desde, chave, conectar=None):
    """Alertas inteiros (com nome e telefone, só em memória), lidos sem marcar nada. None: sem credenciais."""
    acesso = vendas_rm.credenciais()
    if not acesso:
        return None, 0
    ignoradas = []
    alertas = vendas_rm.buscar(*acesso, desde, chave, conectar=conectar, ignoradas=ignoradas, ler=vendas_rm.ler_alerta)
    return alertas, len(ignoradas)


# ──────────────────────────────────────────────
# MASCARAMENTO DOS LOTES
# ──────────────────────────────────────────────

_ia = None
RE_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
RE_NUMERO_LONGO = re.compile(r"\d[\d\s.-]{6,}\d")
RE_MEU_NOME = re.compile(r"\b([Mm]eu nome [ée]|[Mm]e chamo|[Ss]ou o|[Ss]ou a)\s+[A-ZÀ-Ú][\wÀ-ú]*(?:\s+[A-ZÀ-Ú][\wÀ-ú]*)*")


def _mascarar_base(texto):
    """CPF, datas completas e telefones pela regra do 02 (a mesma das instruções da IA), placa pela do painel."""
    global _ia
    if _ia is None:
        _ia = _vizinho("classificar_ia_mascara", os.path.join(AQUI, "02_classificar_ia.py"))
    return operacao_local.mascarar_placa(_ia.mascarar_dados_pessoais(texto))


def mascarar(texto, nomes=()):
    """Texto de uma conversa candidata para o lote de revisão: sem CPF, data completa, telefone, placa, e-mail, número
    comprido, "meu nome é …" e sem as palavras dos nomes dados (o do contato e o do comprador)."""
    t = _mascarar_base(str(texto or ""))
    t = RE_EMAIL.sub("[EMAIL]", t)
    t = RE_NUMERO_LONGO.sub("[NÚMERO]", t)
    t = RE_MEU_NOME.sub(lambda m: m.group(1) + " [NOME]", t)
    for palavra in sorted({p for n in nomes for p in palavras_do_nome(n) if len(p) >= 3}, key=len, reverse=True):
        t = _trocar_palavra(t, palavra)
    return t


def _trocar_palavra(texto, palavra):
    """Troca a palavra (sem olhar acento nem caixa) por [NOME], mantendo o resto do texto como está."""
    base = sem_acento(texto).lower()
    if len(base) != len(texto):   # acento que muda o tamanho: troca no texto sem acento
        texto, base = sem_acento(texto), sem_acento(texto).lower()
    saida, i = [], 0
    for m in re.finditer(r"\b" + re.escape(palavra) + r"\b", base):
        saida.append(texto[i:m.start()])
        saida.append("[NOME]")
        i = m.end()
    saida.append(texto[i:])
    return "".join(saida)


def linhas_mascaradas(c, nomes, limite=LINHAS_POR_CONVERSA):
    linhas = []
    for m in (c.conv.get("mensagens") or [])[-limite:]:
        q = m.get("criado_em") or ""
        quando = f"{q[0:2]}/{q[3:5]}/{q[8:10]} {q[11:16]}" if len(q) >= 16 else "?"
        quem = "CLIENTE" if m.get("is_lead") else (nome_curto(m.get("autor")) or "LOJA")
        texto = m.get("texto") or ""
        if m.get("tipo") == "audio" and c.transcricao:
            texto = c.transcricao(m.get("link")) or ""
            texto = f"[áudio] {texto}" if texto else "[áudio]"
        elif m.get("tipo") not in (None, "chat"):
            texto = f"[{m.get('tipo')}] {texto}".strip()
        linhas.append(f"[{quando}] {quem}: {mascarar(texto, nomes)[:600]}")
    return linhas


# ──────────────────────────────────────────────
# CASCATA
# ──────────────────────────────────────────────

def ligar(vendas, conversas, chave, alertas_por_venda, variantes, revisadas, vendedores, nomes_anteriores=None):
    """Cascata do script, depois do telefone (o mesmo caminho da rodada). Devolve (ligacoes {id_venda: {chat_id, metodo,
    confianca}} por nome e moto, ambiguas [{venda, data, veiculo, ano, vendedor, motivo, candidatas, comprador}],
    por_venda do telefone).

    `nomes_anteriores` {id_venda: chat_id}: as ligações pelo nome gravadas antes, mantidas quando o e-mail não foi relido
    (--sem-email, ou sem credenciais): sem o nome do comprador, a cascata não as refaria e elas se perderiam."""
    fichas = [c.ficha for c in conversas]
    _, ligacoes_tel, por_venda = vendas_rm.ligar_conversas(fichas, vendas, chave, variantes, {})
    # Conversas que o telefone ou alguém que conferiu já deu a uma venda
    ocupadas = set(ligacoes_tel) | {e["chat_id"] for e in revisadas.values() if e.get("chat_id")}
    ligacoes, ambiguas = {}, []
    existentes = {c.chat_id for c in conversas}
    for vid, chat_id in sorted((nomes_anteriores or {}).items()):
        if vid not in por_venda and vid not in revisadas and chat_id in existentes and chat_id not in ocupadas:
            ligacoes[vid] = {"chat_id": chat_id, "metodo": "nome", "confianca": "forte"}
            ocupadas.add(chat_id)
    ordem = sorted(range(len(vendas)), key=lambda i: (vendas[i].get("data") or "", vendas_rm.id_venda(vendas[i], chave)))
    for i in ordem:
        v = vendas[i]
        vid = vendas_rm.id_venda(v, chave)
        if vid in por_venda or vid in revisadas or vid in ligacoes or not v.get("data"):
            continue
        de, ate = janela(v["data"])
        ativas = [c for c in conversas if c.chat_id not in ocupadas and c.tipo_negocio not in NEGOCIOS_QUE_NAO_COMPRAM
                  and c.ativa(de, ate)]
        assin = assinaturas_moto(v.get("veiculo"))
        alerta = alertas_por_venda.get(i) or {}
        comprador = alerta.get("nome") or ""
        base = {"venda": vid, "data": v["data"], "veiculo": v.get("veiculo"), "ano": v.get("ano"), "vendedor": v.get("vendedor")}

        painel = vendedor_do_painel(v.get("vendedor"), vendedores) if v.get("vendedor") else None

        # nome → forte. Nome comum na base (mais de NOME_COMUM conversas com nome parecido) só vale com mais um sinal:
        # a moto citada ou o vendedor da venda atendendo na janela; sem ele, vai para alguém conferir
        pelo_nome = [c for c in ativas if comprador and nome_parecido(comprador, c.nome) == "forte"]
        if len(pelo_nome) > 1:
            com_moto = [c for c in pelo_nome if c.cita(assin)]
            pelo_nome = com_moto if len(com_moto) == 1 else pelo_nome
        if len(pelo_nome) == 1:
            c = pelo_nome[0]
            outro_sinal = c.cita(assin) or bool(painel and painel in c.responsaveis(de, ate))
            if outro_sinal or sum(1 for x in conversas if nome_parecido(comprador, x.nome) == "forte") <= NOME_COMUM:
                ligacoes[vid] = {"chat_id": c.chat_id, "metodo": "nome", "confianca": "forte"}
                ocupadas.add(c.chat_id)
            else:
                ambiguas.append(dict(base, motivo="nome: nome comum na base e a conversa não cita a moto nem tem o "
                                     "vendedor da venda", candidatas=pelo_nome, comprador=comprador))
            continue
        if len(pelo_nome) > 1:
            ambiguas.append(dict(base, motivo=f"nome: {len(pelo_nome)} conversas com nome parecido com o do comprador",
                                 candidatas=ordenar(pelo_nome, v, comprador), comprador=comprador))
            continue

        # moto → provável (única) ou ambígua (várias): o cliente escreveu na janela e a moto foi citada nela (ou é o
        # interesse que a IA leu), com o vendedor da venda atendendo
        pela_moto = [c for c in ativas if assin and c.cliente_ativo(de, ate) and c.cita(assin, de, ate)]
        if not pela_moto:
            continue
        if not painel:
            ambiguas.append(dict(base, motivo="moto: o vendedor da venda não tem par no painel; "
                                 f"{len(pela_moto)} conversa(s) citam a moto na janela",
                                 candidatas=ordenar(pela_moto, v, comprador), comprador=comprador))
            continue
        pela_moto = [c for c in pela_moto if painel in c.responsaveis(de, ate)]
        if len(pela_moto) > 1:
            anos = anos_da_venda(v.get("ano"))
            versao = palavras_da_versao(v.get("veiculo"))
            for desempate in (lambda c: c.cita_versao(versao, de, ate),
                              lambda c: c.cita_ano(anos, de, ate),
                              lambda c: bool(comprador) and nome_parecido(comprador, c.nome) == "primeiro",
                              lambda c: c.funil == "fechamento"):
                filtradas = [c for c in pela_moto if desempate(c)]
                if len(filtradas) == 1:
                    pela_moto = filtradas
                    break
        if len(pela_moto) == 1:
            ligacoes[vid] = {"chat_id": pela_moto[0].chat_id, "metodo": "moto", "confianca": "provavel"}
            ocupadas.add(pela_moto[0].chat_id)
        elif pela_moto:
            ambiguas.append(dict(base, motivo=f"moto: {len(pela_moto)} conversas citam a moto, com o mesmo vendedor, "
                                 "na janela da venda", candidatas=ordenar(pela_moto, v, comprador), comprador=comprador))
    return ligacoes, ambiguas, por_venda


ETAPAS = ("fechamento", "negociacao", "simulacao", "proposta")


def ordenar(candidatas, venda, comprador):
    """Para quem confere: primeiro as que citam a versão e o ano, depois o primeiro nome do comprador, a etapa do funil
    mais adiantada e o cliente que escreveu mais perto do dia da venda."""
    de, ate = janela(venda["data"])
    anos = anos_da_venda(venda.get("ano"))
    versao = palavras_da_versao(venda.get("veiculo"))

    def pontos(c):
        ultima = max((d for d in c.dias_cliente if de <= d <= ate), default="")
        return (c.cita_versao(versao, de, ate), c.cita_ano(anos, de, ate),
                bool(comprador) and nome_parecido(comprador, c.nome) is not None,
                -ETAPAS.index(c.funil) if c.funil in ETAPAS else -len(ETAPAS), ultima, c.chat_id)
    return sorted(candidatas, key=pontos, reverse=True)


def origem_do_telefone(venda, vid, conversas_da_venda, variantes):
    """De onde veio o par pelo telefone: o número do contato, um número digitado pelo cliente, ou uma variação do número
    do e-mail (sem DDD, por exemplo) que bateu com um dos dois."""
    tel = {venda["tel"]} if venda.get("tel") else set()
    extras = set(variantes.get(vid, ())) - tel
    for campo, nome in (("tels", "contato"), ("digitados", "digitado")):
        if any(tel & c.ficha[campo] for c in conversas_da_venda):
            return nome
    for campo, nome in (("tels", "variacao_do_email_no_contato"), ("digitados", "variacao_do_email_digitada")):
        if any(extras & c.ficha[campo] for c in conversas_da_venda):
            return nome
    return "?"


# ──────────────────────────────────────────────
# PRINCIPAL
# ──────────────────────────────────────────────

def carregar_revisoes(caminhos, ids_validos):
    """[{venda, chat_id}] de cada arquivo de revisão → {id_venda: chat_id ou None}."""
    saida = {}
    for caminho in caminhos or []:
        for e in ler_json(caminho, []) or []:
            if isinstance(e, dict) and e.get("venda") in ids_validos and (e.get("chat_id") is None or isinstance(e.get("chat_id"), str)):
                saida[e["venda"]] = e.get("chat_id") or None
    return saida


def main(argv=None, conectar=None, hoje=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # console do Windows em cp1252
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dados", default=os.path.join(BASE, "dados"), help="pasta dos dados (padrão: dados/)")
    ap.add_argument("--saida", help="onde gravar (padrão: a pasta dos dados)")
    ap.add_argument("--sem-email", action="store_true", help="não relê os e-mails (sem nome e sem variações do número)")
    ap.add_argument("--revisoes", nargs="*", default=[], help="decisões dos lotes ambíguos [{venda, chat_id}]")
    args = ap.parse_args(argv)
    dados = os.path.abspath(args.dados)
    saida = os.path.abspath(args.saida or dados)
    agora = (hoje or datetime.now()).strftime("%Y-%m-%dT%H:%M:%S")

    chave = ler_chave(os.path.join(dados, "chave_telefones.bin"))
    if not chave:
        print("Sem a chave das impressões (dados/chave_telefones.bin): nada a fazer.")
        return 2
    vendas = (ler_json(os.path.join(dados, "vendas_rm.json"), {}) or {}).get("vendas") or []
    proc = (ler_json(os.path.join(dados, "conversas_processadas.json"), {}) or {}).get("conversas") or []
    if not vendas or not proc:
        print("Sem vendas do RevendaMais ou sem conversas processadas: nada a fazer.")
        return 2
    analise = {r["chat_id"]: r for r in (ler_json(os.path.join(dados, "analise_completa.json"), {}) or {}).get("conversas") or []}
    transcricoes = {k: v.get("texto") for k, v in (ler_json(os.path.join(dados, "transcricoes.json"), {}) or {}).items()
                    if isinstance(v, dict) and v.get("texto") and v["texto"] != "[sem fala]"}

    def transcricao(link):
        nome = (link or "").split("?")[0].rsplit("/", 1)[-1]
        if not nome:
            m = re.search(r"[?&]asset_id=(\d+)", link or "")
            nome = f"ig_{m.group(1)}" if m else ""
        return transcricoes.get(nome)

    conversas = [Conversa(c, analise.get(c["chat_id"]), transcricao, chave) for c in proc if c.get("chat_id")]
    alias = ler_json(os.path.join(dados, "vendedores_alias.json"), {}) or {}
    vendedores = sorted({nome_curto(r.get("responsavel_inferido")) for r in analise.values()} |
                        {q for c in conversas for quem in c.autores.values() for q in quem} |
                        {nome_curto(v.get("painel")) for v in alias.values() if isinstance(v, dict)} - {"", "Sem vendedor"})

    # 1. e-mails (só leitura)
    alertas, ilegiveis, por_venda_alerta = None, 0, {}
    if not args.sem_email:
        desde = date.fromisoformat(min(v["data"] for v in vendas)) - timedelta(days=vendas_rm.FOLGA_RELEITURA_DIAS)
        alertas, ilegiveis = ler_emails(desde, chave, conectar)
        if alertas is None:
            print("Sem as credenciais do Gmail: segue sem o nome do comprador e sem as variações do número do e-mail.")
        else:
            por_venda_alerta = parear(vendas, alertas, chave)

    # 2. variações do número do e-mail (só impressões); sem DDD, completa com o DDD de cada conversa e com o da loja
    ddds = sorted({n[:2] for n in (vendas_rm.normalizar_telefone(c.conv.get("phone")) for c in conversas) if n})
    ids = {vendas_rm.id_venda(v, chave): i for i, v in enumerate(vendas)}
    variantes_antigas = vendas_rm.ler_variantes(os.path.join(saida, "vendas_rm_variantes.json"))
    variantes = {k: set(t) for k, t in variantes_antigas.items() if k in ids}
    impressao_diferente = 0
    for i, alerta in por_venda_alerta.items():
        v = vendas[i]
        vid = vendas_rm.id_venda(v, chave)
        formas = vendas_rm.impressoes(alerta.get("telefone"), chave, ddds)
        impressao_diferente += bool(v.get("tel")) and bool(formas) and v["tel"] not in formas
        extras = formas - {v.get("tel")}
        if extras:
            variantes[vid] = extras
        else:
            variantes.pop(vid, None)

    # 3. revisões (as já gravadas e as novas)
    antigas = ler_json(os.path.join(saida, "vendas_ligadas.json")) or ler_json(os.path.join(dados, "vendas_ligadas.json")) or {}
    revisadas = {e["venda"]: {"chat_id": e.get("chat_id"), "em": e.get("em")} for e in antigas.get("ligacoes") or []
                 if isinstance(e, dict) and e.get("metodo") == "revisado" and e.get("venda") in ids}
    for vid, chat_id in carregar_revisoes(args.revisoes, set(ids)).items():
        revisadas[vid] = {"chat_id": chat_id, "em": agora[:10]}
    # Sem reler o e-mail não há o nome do comprador: as ligações pelo nome de antes continuam valendo
    nomes_anteriores = {} if alertas is not None else {
        e["venda"]: e["chat_id"] for e in antigas.get("ligacoes") or []
        if isinstance(e, dict) and e.get("metodo") == "nome" and e.get("venda") in ids and isinstance(e.get("chat_id"), str)}

    # 4. cascata
    ligacoes, ambiguas, por_venda = ligar(vendas, conversas, chave, por_venda_alerta, variantes, revisadas, vendedores,
                                          nomes_anteriores)

    # 5. gravar
    gravar_json(os.path.join(saida, "vendas_rm_variantes.json"),
                {"versao": vendas_rm.VERSAO_LIGACOES, "gerado_em": agora,
                 "vendas": {k: sorted(t) for k, t in sorted(variantes.items()) if t}})
    linhas = [{"venda": vid, "chat_id": e["chat_id"], "metodo": e["metodo"], "confianca": e["confianca"]}
              for vid, e in sorted(ligacoes.items())]
    linhas += [{"venda": vid, "chat_id": e["chat_id"], "metodo": "revisado", "confianca": "certo", "em": e.get("em")}
               for vid, e in sorted(revisadas.items())]
    gravar_json(os.path.join(saida, "vendas_ligadas.json"),
                {"versao": vendas_rm.VERSAO_LIGACOES, "gerado_em": agora, "ligacoes": linhas})
    for velho in glob.glob(os.path.join(saida, "ambiguos_[0-9][0-9].json")):
        os.remove(velho)
    lotes = []
    for n in range(0, len(ambiguas), TAMANHO_DO_LOTE):
        lote = []
        for a in ambiguas[n:n + TAMANHO_DO_LOTE]:
            de, ate = janela(a["data"])
            candidatas = a["candidatas"]   # já na ordem de quem confere (ordenar)
            nomes = [a.get("comprador") or ""]
            lote.append({**{k: a[k] for k in ("venda", "data", "veiculo", "ano", "vendedor", "motivo")},
                         "total_candidatas": len(candidatas),
                         "candidatas": [{"chat_id": c.chat_id, "responsavel": nome_curto(c.responsavel), "canal": c.canal,
                                         "etapa_funil": c.funil,
                                         "primeira_msg": c.dias[0] if c.dias else None,
                                         "ultima_msg": c.dias[-1] if c.dias else None,
                                         "cliente_na_janela": max((d for d in c.dias_cliente if de <= d <= ate), default=None),
                                         "cita_ano": c.cita_ano(anos_da_venda(a.get("ano")), de, ate),
                                         "primeiro_nome_do_comprador": bool(a.get("comprador")) and
                                         nome_parecido(a["comprador"], c.nome) is not None,
                                         "linhas": linhas_mascaradas(c, nomes + [c.nome])}
                                        for c in candidatas[:MAX_CANDIDATAS_NO_LOTE]]})
        caminho = os.path.join(saida, f"ambiguos_{len(lotes) + 1:02d}.json")
        gravar_json(caminho, {"lote": len(lotes) + 1, "gerado_em": agora,
                              "como_responder": "Para cada venda, o chat_id da conversa do comprador, ou null se nenhuma "
                                                "candidata comprou (salão). Devolva [{\"venda\": \"v…\", \"chat_id\": …}] "
                                                "e rode de novo com --revisoes ARQUIVO.",
                              "vendas": lote})
        lotes.append(caminho)

    resumo = resumir(vendas, conversas, chave, ligacoes, ambiguas, por_venda, revisadas, variantes)
    resumo.update({"emails": None if alertas is None else {"lidos": len(alertas), "ilegiveis": ilegiveis,
                                                            "pareados": len(por_venda_alerta),
                                                            "impressao_diferente_do_dossie": impressao_diferente},
                   "lotes_ambiguos": [os.path.basename(c) for c in lotes]})
    gravar_json(os.path.join(saida, "resumo_vendas_ligadas.json"), dict(resumo, gerado_em=agora))
    imprimir(resumo)
    return 0


def resumir(vendas, conversas, chave, ligacoes, ambiguas, por_venda, revisadas, variantes):
    """Contagens sem dado pessoal: por método, por vendedor (nome do RevendaMais), e a conversão por canal e por
    responsável da conversa (vendas que contam ÷ conversas que começaram no período das vendas, com 30 dias antes)."""
    por_id = {c.chat_id: c for c in conversas}
    ambiguas_ids = {a["venda"] for a in ambiguas}
    total, origem_tel = Counter(), Counter()
    por_vendedor, vendas_canal, vendas_resp = {}, Counter(), Counter()
    for v in vendas:
        vid = vendas_rm.id_venda(v, chave)
        chats = []
        if vid in por_venda:
            metodo, chats = "telefone", por_venda[vid]["chats"]
            origem_tel[origem_do_telefone(v, vid, [por_id[c] for c in chats if c in por_id], variantes)] += 1
        elif vid in revisadas:
            chat = revisadas[vid]["chat_id"]
            metodo, chats = ("revisado", [chat]) if chat else ("salao_revisado", [])
        elif vid in ligacoes:
            metodo, chats = ligacoes[vid]["metodo"], [ligacoes[vid]["chat_id"]]
        elif vid in ambiguas_ids:
            metodo = "ambigua"
        else:
            metodo = "salao"
        total[metodo] += 1
        linha = por_vendedor.setdefault(v.get("vendedor") or "(sem vendedor)", Counter())
        linha["vendas"] += 1
        linha[metodo] += 1
        if metodo in ("telefone", "nome", "revisado") and chats and chats[0] in por_id:
            vendas_canal[por_id[chats[0]].canal] += 1
            vendas_resp[nome_curto(por_id[chats[0]].responsavel) or "Sem vendedor"] += 1
    datas = sorted(v["data"] for v in vendas if v.get("data"))
    conv_canal, conv_resp = Counter(), Counter()
    if datas:
        inicio = (date.fromisoformat(datas[0]) - timedelta(days=DIAS_ANTES)).isoformat()
        for c in conversas:
            if inicio <= c.primeiro_dia <= datas[-1]:
                conv_canal[c.canal] += 1
                conv_resp[nome_curto(c.responsavel) or "Sem vendedor"] += 1

    def conversao(vendidas, conversas_por):
        return {k: {"conversas": conversas_por[k], "vendas": vendidas[k],
                    "taxa": round(vendidas[k] / conversas_por[k], 4) if conversas_por[k] else None}
                for k in sorted(set(conversas_por) | set(vendidas))}
    return {"vendas": len(vendas),
            "ligadas": {"telefone": total["telefone"], "nome": total["nome"], "revisado": total["revisado"],
                        "moto_provavel": total["moto"]},
            "contam_como_venda": total["telefone"] + total["nome"] + total["revisado"],
            "telefone_por_origem": dict(origem_tel),
            "ambiguas": total["ambigua"],
            "salao": total["salao"] + total["salao_revisado"],
            "salao_conferido": total["salao_revisado"],
            "por_vendedor": {k: dict(v) for k, v in sorted(por_vendedor.items())},
            "periodo": [datas[0], datas[-1]] if datas else None,
            "conversao_por_canal": conversao(vendas_canal, conv_canal),
            "conversao_por_responsavel": conversao(vendas_resp, conv_resp)}


def imprimir(r):
    print(f"Vendas do RevendaMais: {r['vendas']} ({r['periodo'][0]} a {r['periodo'][1]})" if r.get("periodo") else
          f"Vendas do RevendaMais: {r['vendas']}")
    print(f"  ligadas pelo telefone: {r['ligadas']['telefone']} {r['telefone_por_origem']}")
    print(f"  pelo nome (forte): {r['ligadas']['nome']} • revisadas: {r['ligadas']['revisado']} • "
          f"prováveis pela moto: {r['ligadas']['moto_provavel']}")
    print(f"  ambíguas (para conferir): {r['ambiguas']} • salão (sem conversa): {r['salao']}")
    print(f"  contam como venda: {r['contam_como_venda']}")
    if r.get("emails"):
        print(f"  e-mails: {r['emails']}")
    for vendedor, linha in r["por_vendedor"].items():
        print(f"  vendedor {vendedor}: {linha}")
    for titulo, campo in (("canal", "conversao_por_canal"), ("responsável", "conversao_por_responsavel")):
        for nome, linha in r[campo].items():
            print(f"  {titulo} {nome}: {linha}")


if __name__ == "__main__":
    sys.exit(main())
