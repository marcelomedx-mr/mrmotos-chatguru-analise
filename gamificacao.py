# -*- coding: utf-8 -*-
"""Jogo do atendimento (piloto v1) e análise dos vendedores v2. Funções puras, como o operacao_local.py: não lê nem
grava arquivo e não chama a IA. Quem lê os registros e grava o estado é o scripts/03_analisar_conversas.py.

Escopo do v1 (crítica de 08/11/2026 sobre a spec): meta do time em degraus, dois itens com estrela (`resposta` e
`retomada`), `ritmo` e `roteiro` só como informativos do gerente, sequência de dias limpos (conquistas de 5 e 10 dias),
desafio da semana, aviso de clientes em risco, revisão do dono e o filtro de carteira. XP, níveis e mural ficam para
depois. Glossário: docs/memoria/conceitos.md (no prazo, resposta com conteúdo, vez do cliente, sumiço, dia limpo)."""

import hashlib
import math
import os
import re
import sys
import unicodedata
from bisect import bisect_left, bisect_right
from datetime import date, datetime, timedelta

VERSAO = 1
VERSAO_REGRAS = 1   # regra nova só vale na segunda seguinte: suba aqui e avise no "Como funciona"
CHAVE = "MRMOTOS_GAMIFICACAO"

# Horário da loja (0 = segunda), o mesmo HORARIO_COMERCIAL do 01 e do painel
HORARIO = {0: (8, 18), 1: (8, 18), 2: (8, 18), 3: (8, 18), 4: (8, 18), 5: (8, 12)}
PRAZO_ABERTA = 15        # min úteis para a 1ª resposta (lead com a loja aberta) e para cada vez do cliente
PRAZO_FECHADA = 60       # lead com a loja fechada: até as 9h da abertura
ESQUECIDO_MIN = 240      # meio dia útil esperando: cliente esquecido
ESQUECIDO_DIAS = 7       # mensagem do cliente com mais de 7 dias não conta como esquecida
DIA_UTIL_MIN = 600       # "sem resposta em 1 dia útil"
RETORNO_DIAS = 30        # cliente que volta depois de 30 dias sem mensagem nenhuma é lead novo
ATIVO_MIN = 60           # lead fora do prazo divide a falta entre quem mandou mensagem até 60 min antes ou depois dele
PRONTA_CONVERSAS = 5     # mesmo texto colado à mão em 5 ou mais conversas na semana: mensagem pronta
SEMANAS_ANALISE = 12     # a análise do gerente guarda só 12 semanas (crítica: desempenho é dado pessoal)

ITENS_ESTRELA = ("resposta", "retomada")
MINIMOS = {"resposta": 8, "ritmo": 15, "retomada": 5, "roteiro": 6}
FAIXAS_NOMES = ("bronze", "prata", "ouro")
PRIORIDADE = {"nenhuma": 0, "baixa": 1, "media": 2, "média": 2, "alta": 3}
RESULTADOS_QUE_ENCERRAM = {"comprou", "perdido", "pos_venda", "fin_negado"}
TIPOS_MIDIA = {"image", "video", "audio", "ptt", "voice", "document", "file"}
TIPOS_MIDIA_DESAFIO = {"image", "video", "audio", "ptt", "voice"}

PADROES = {
    "inicio_piloto": "2026-11-23",                       # crítica: piloto de 23/11 a 19/12
    "feriados": ["2026-11-20", "2026-12-25", "2027-01-01"],
    "premio_meta_time": "",
    "fora_do_jogo": ["Marcelo - Análise de Chats por IA"],
    "faixas": {"resposta": [0.35, 0.50, 0.65], "retomada": [0.30, 0.45, 0.60]},
    # Meta em degraus (crítica): base (semana zero, ou a média das 8 semanas medidas: 37%) + 3 pp na 1ª semana do
    # piloto e + 2 pp a cada semana, com teto. "meta_time_no_prazo" fixa um valor e ignora os degraus.
    "meta_time_base": 0.37, "meta_time_degraus": [0.03, 0.02], "meta_time_teto": 0.60, "meta_time_no_prazo": None,
    # Clientes esquecidos tolerados no dia limpo. A spec pede 0; na base de 11/2026 os dois vendedores com mais conversas
    # não tiveram nenhum dia com 0 em 8 semanas: a semana zero decide se sobe.
    "dia_limpo_tolerancia": 0,
    # Alvo = valor da semana zero + 10 pp (crítica). Os padrões usam o "hoje" da spec; a semana zero ajusta.
    "desafios": [{"id": "fila_manha", "alvo": 0.39}, {"id": "foto_video", "alvo": 0.48},
                 {"id": "proximo_passo", "alvo": 0.45}, {"id": "sumidos", "alvo": 0.29}],
}

DESAFIOS = {
    "fila_manha": ("Fila da manhã", "Leads que chegaram com a loja fechada e tiveram resposta com conteúdo até as 9h."),
    "foto_video": ("Mostra a moto", "Conversas de compradores em que o vendedor mandou foto, vídeo ou áudio."),
    "proximo_passo": ("Próximo passo", "Conversas de compradores com simulação, convite para visita ou pedido de fechamento."),
    "sumidos": ("Caçador de sumidos", "Clientes que pararam de responder e foram chamados de novo até o segundo dia trabalhado."),
}
CONQUISTAS = {
    "sequencia_5": ("5 dias limpos", "Cinco dias trabalhados seguidos sem cliente esquecido."),
    "sequencia_10": ("10 dias limpos", "Dez dias trabalhados seguidos sem cliente esquecido."),
}
TEXTOS = {
    "resposta": "Lead novo que chegou com a loja aberta e teve resposta com conteúdo (preço, foto, pergunta que "
                "qualifica) em até 15 min úteis. Lead que passou do prazo conta como fora para quem estava atendendo "
                "na hora, dividido entre todos.",
    "retomada": "Cliente que parou de responder depois de uma resposta sua: alguém do time voltou a chamar (modelo vale) "
                "ou registrou o resultado no primeiro ou no segundo dia trabalhado seguinte.",
}
COMO_FUNCIONA = [
    "O centro é a meta do time. A sua semana compara você com faixas fixas e com você mesmo: não há posição.",
    "Conta o que você controla: responder rápido e com conteúdo e voltar a chamar quem sumiu. A venda entra na meta do time.",
    "Conta taxa, não volume. Abaixo da amostra mínima vale a soma de 4 semanas; sem ela, o item fica cinza e não pesa.",
    "Quem ficar 5 pontos acima da própria média das 4 semanas anteriores ganha 1 estrela, mesmo abaixo do bronze.",
    "O relógio só corre com a loja aberta (seg a sex 8h–18h, sáb 8h–12h). Trabalhar fora do horário não dá ponto.",
    "Mensagem de modelo, mensagem vazia (\"oi, já te respondo\") e texto colado igual para 5 ou mais clientes não param o relógio.",
    "Lead que passou de 15 min conta como fora para quem estava atendendo na hora (mandou mensagem até 1 h antes ou depois). Cobrir o colega conta a seu favor.",
    "Folga e férias: o gerente registra. Sem registro, o dia de loja aberta conta como trabalhado.",
    "Registro de retomada sem mensagem vale, mas no máximo 1 a cada 3 acertos da semana.",
    "O jogo não muda quem é o dono do cliente nem a comissão. Prêmio do time: só para quem trabalhou 3 dias ou mais.",
    "Regra nova só vale na segunda-feira. Semana fechada não muda mais.",
    "Os números servem para o time melhorar: no piloto não servem para punir ninguém. Avisos só aqui no painel.",
]

# ── frases vazias ────────────────────────────────────────────────────────────────────────────────────────────────
# Texto já em minúsculas e sem acento. O que sobra depois de tirar estas frases (e emoji e pontuação) é o que conta.
FRASES_VAZIAS = [
    r"(oi+e?|ola+|opa+|e ai|eai|hey)",
    r"bo[am] (dia|tarde|noite)",
    r"tudo (bem|bom|certo|joia|tranquilo|otimo|ok|em ordem)( (com voce|e com voce|e voce|por ai))?",
    r"(e voce|como vai|como voce esta)",
    r"(ok+|okay|certo|perfeito|show|beleza|blz|sim|nao|claro|combinado|entendi|entendido|top|massa|legal|otimo|"
    r"ta bom|ta certo|tranquilo|isso|exato|pode ser|joia|fechou|bacana)",
    r"(muito |mt )?obrigad[oa]s?( pelo contato| pela mensagem)?",
    r"(valeu|vlw|disponha|por nada|de nada|imagina)",
    r"(so )?(um|1) (momento|minuto|minutinho|instante|segundo|segundinho)",
    r"(so )?(um|1) (momentinho|instantinho)",
    r"aguarde( um pouco| so um pouco| um pouquinho)?",
    r"ja (te |lhe )?(respondo|retorno|volto|falo|envio|mando|passo|verifico|vejo)",
    r"vou (te |lhe )?(verificar|ver|checar|conferir|mandar|enviar|passar|retornar|responder)",
    r"deixa (eu|me) (ver|verificar|conferir|checar)",
    r"(me chamo|meu nome e|aqui e o|aqui e a|aqui e|sou o|sou a) [a-z]+",
    r"(da |aqui da |aqui na |na )?mr motos",
    r"seja bem[- ]?vind[oa]s?",
    r"(em )?(que|como) (posso|podemos) (te |lhe |o |a )?(ajudar|ser util)",
    r"fico no aguardo|ficamos no aguardo|no aguardo",
    r"qualquer (coisa|duvida) (e so |pode )?(me )?(chama|chamar|fala|falar|avisa|avisar)",
    r"(estou|estamos|fico|ficamos) a (sua |tua )?disposicao",
    r"(k{2,}|(ha){2,}|(he){2,}|rs+)",
]
_RE_VAZIAS = re.compile(r"\b(?:" + "|".join(FRASES_VAZIAS) + r")\b")
_RE_PRECO = re.compile(r"r\$")
_RE_UNIDADE = re.compile(r"\b\d+\s?(mil|km|x|vezes|parcelas|cc)\b")
_RE_NUMERO = re.compile(r"\d[\d.,]*")
_RE_LETRA = re.compile(r"[a-z]")


def _normal(texto):
    t = unicodedata.normalize("NFKD", (texto or "").lower())
    return "".join(ch for ch in t if not unicodedata.combining(ch))


def _tem_dado(n):
    """Valor (R$), número com 3 ou mais caracteres (38.900, 2021) ou número com unidade (36x, 5 mil, 150cc)."""
    if _RE_PRECO.search(n) or _RE_UNIDADE.search(n):
        return True
    return any(len(m.group().rstrip(".,")) >= 3 for m in _RE_NUMERO.finditer(n))


def _letras_uteis(n):
    return len(_RE_LETRA.findall(_RE_VAZIAS.sub(" ", n)))


def texto_com_conteudo(texto):
    """Traz dado, ou 20 letras depois de tirar as frases vazias, ou é pergunta com 10 letras ("vai financiar?")."""
    n = _normal(texto)
    if _tem_dado(n):
        return True
    letras = _letras_uteis(n)
    return letras >= 20 or ("?" in n and letras >= 10)


def chave_pronta(texto, nome=None):
    """Texto normalizado para achar a mensagem pronta: sem acento, sem pontuação e sem o primeiro nome do cliente."""
    n = _normal(texto)
    primeiro = _normal((nome or "").split()[0]) if (nome or "").split() else ""
    if len(primeiro) >= 3:
        n = re.sub(r"\b" + re.escape(primeiro) + r"\b", " ", n)
    return " ".join(re.findall(r"[a-z0-9$]+", n))


def _autor_real(autor):
    return bool(autor) and autor not in ("N/D", "LEAD")


def _eh_midia(msg):
    return (msg.get("tipo") or "").lower() in TIPOS_MIDIA


def resposta_com_conteudo(msg, prontas=frozenset(), nome=None):
    """Mensagem humana (não do cliente, não modelo, sem erro, com autor) com mídia, dado ou texto que diz algo.
    Mensagem pronta (mesmo texto em 5 ou mais conversas na semana, em `prontas`) conta como vazia, a não ser que traga
    preço (R$) ou mídia."""
    if msg.get("is_lead") or msg.get("tipo") == "template" or msg.get("status") == "Erro" or not _autor_real(msg.get("autor")):
        return False
    if _eh_midia(msg):
        return True
    texto = msg.get("texto") or ""
    if prontas and chave_pronta(texto, nome) in prontas and not _RE_PRECO.search(_normal(texto)):
        return False
    return texto_com_conteudo(texto)


def vez_vazia(msgs):
    """Vez do cliente que não pede resposta: só frases vazias ("ok", "obrigado", 👍), sem "?", sem dado, sem mídia."""
    for m in msgs:
        if _eh_midia(m):
            return False
        n = _normal(m.get("texto") or "")
        if "?" in n or _tem_dado(n) or _letras_uteis(n) >= 4:
            return False
    return True


# ── datas e relógio da loja ──────────────────────────────────────────────────────────────────────────────────────

def _dt(valor):
    if isinstance(valor, datetime):
        return valor.replace(tzinfo=None)
    s = str(valor or "").strip()
    if not s:
        return None
    if re.match(r"\d{4}-\d{2}-\d{2}", s):
        try:
            return datetime.fromisoformat(s.replace("Z", "")[:19]).replace(tzinfo=None)
        except ValueError:
            return None
    for fmt in ("%d-%m-%Y %H:%M:%S", "%d/%m/%Y %H:%M:%S", "%d-%m-%Y %H:%M", "%d/%m/%Y %H:%M"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass
    return None


def _dia(valor):
    if isinstance(valor, date) and not isinstance(valor, datetime):
        return valor
    t = _dt(valor)
    return t.date() if t else None


def _iso_min(t):
    return t.strftime("%Y-%m-%dT%H:%M") if t else None


def faixa_do_dia(d, feriados=()):
    if d.isoformat() in feriados:
        return None
    return HORARIO.get(d.weekday())


def loja_aberta(t, feriados=()):
    f = faixa_do_dia(t.date(), feriados)
    return bool(f) and t.replace(hour=f[0], minute=0, second=0, microsecond=0) <= t < t.replace(hour=f[1], minute=0, second=0, microsecond=0)


def fechamento(d, feriados=()):
    f = faixa_do_dia(d, feriados)
    return datetime(d.year, d.month, d.day, f[1]) if f else None


def minutos_uteis(ini, fim, feriados=(), dias=None, limite=None):
    """Minutos com a loja aberta entre ini e fim (com `dias`, só nesses dias). Sem feriado dá o mesmo que o
    minutos_uteis do 01. `limite`: para de contar ao passar dele (só interessa saber se passou)."""
    if ini is None or fim is None or fim <= ini:
        return 0.0
    total = 0.0
    d = ini.date()
    while d <= fim.date():
        f = faixa_do_dia(d, feriados)
        if f and (dias is None or d in dias):
            a = max(ini, datetime(d.year, d.month, d.day, f[0]))
            b = min(fim, datetime(d.year, d.month, d.day, f[1]))
            if b > a:
                total += (b - a).total_seconds() / 60
                if limite is not None and total > limite:
                    return total
        d += timedelta(days=1)
    return total


def somar_minutos_uteis(ini, minutos, feriados=(), max_dias=40):
    """Quando `minutos` úteis se completam a partir de ini (o relógio só corre com a loja aberta)."""
    restante = float(minutos)
    d = ini.date()
    for _ in range(max_dias):
        f = faixa_do_dia(d, feriados)
        if f:
            a = max(ini, datetime(d.year, d.month, d.day, f[0]))
            b = datetime(d.year, d.month, d.day, f[1])
            if b > a:
                disponivel = (b - a).total_seconds() / 60
                if disponivel >= restante:
                    return a + timedelta(minutes=restante)
                restante -= disponivel
        d += timedelta(days=1)
    return None


def semana_de(valor):
    """Segunda-feira da semana do jogo (seg a sáb). Domingo, com a loja fechada, vai para a semana seguinte."""
    d = _dia(valor)
    if d.weekday() == 6:
        return d + timedelta(days=1)
    return d - timedelta(days=d.weekday())


def semana_fechavel(semana, referencia, agora):
    """Fecha na 1ª rodada em que a base já está na semana seguinte e já passou de segunda às 12h."""
    seguinte = datetime.combine(_dia(semana) + timedelta(days=7), datetime.min.time())
    ref, ag = _dt(referencia), _dt(agora)
    return bool(ref and ag and ref >= seguinte and ag >= seguinte + timedelta(hours=12))


# ── conversas ────────────────────────────────────────────────────────────────────────────────────────────────────

def _instagram(conv):
    return str(conv.get("chat_id") or conv.get("id") or "").startswith("sf_")


def _mensagens(conv, prontas=frozenset()):
    """Mensagens válidas em ordem: t, lead, humano (pessoa do time, não modelo, sem erro), time (modelo vale),
    autor, conteudo, midia e o dicionário original."""
    saida = []
    nome = conv.get("chat_name") or conv.get("nome")
    for i, m in enumerate(conv.get("mensagens") or []):
        t = _dt(m.get("criado_em"))
        if t is None or m.get("status") == "Erro":
            continue
        lead = bool(m.get("is_lead"))
        autor = None if lead else m.get("autor")
        real = not lead and _autor_real(autor)
        humano = real and m.get("tipo") != "template"
        saida.append({"t": t, "i": i, "lead": lead, "humano": humano, "time": real, "autor": autor if real else None,
                      "midia": _eh_midia(m), "conteudo": humano and resposta_com_conteudo(m, prontas.get(semana_de(t), ()) if isinstance(prontas, dict) else prontas, nome),
                      "m": m})
    saida.sort(key=lambda x: (x["t"], x["i"]))
    return saida


def mensagens_prontas(conversas):
    """{semana: {chave}}: textos colados à mão (sem mídia) em PRONTA_CONVERSAS ou mais conversas na mesma semana."""
    contagem = {}
    for conv in conversas:
        nome = conv.get("chat_name") or conv.get("nome")
        vistos = set()
        for m in conv.get("mensagens") or []:
            if m.get("is_lead") or m.get("tipo") == "template" or m.get("status") == "Erro" or _eh_midia(m):
                continue
            if not _autor_real(m.get("autor")):
                continue
            t = _dt(m.get("criado_em"))
            chave = chave_pronta(m.get("texto"), nome)
            if t is None or len(chave) < 3:
                continue
            vistos.add((semana_de(t), chave))
        for par in vistos:
            contagem[par] = contagem.get(par, 0) + 1
    prontas = {}
    for (semana, chave), n in contagem.items():
        if n >= PRONTA_CONVERSAS:
            prontas.setdefault(semana, set()).add(chave)
    return prontas


def leads_novos(conv, msgs=None):
    """Índices (em `msgs`) onde começa um lead novo: 1ª mensagem do contato vinda do cliente, ou cliente que volta
    depois de RETORNO_DIAS sem mensagem nenhuma."""
    msgs = _mensagens(conv) if msgs is None else msgs
    inicios = []
    for k, m in enumerate(msgs):
        if not m["lead"]:
            continue
        if k == 0 or (m["t"] - msgs[k - 1]["t"]) >= timedelta(days=RETORNO_DIAS):
            inicios.append(k)
    return inicios


def vezes_do_cliente(conv, msgs=None):
    """Vezes do cliente depois da 1ª resposta humana: [{inicio, msgs, resposta, fechou}]. A vez fica aberta até uma
    resposta humana com conteúdo (modelo e frase vazia não fecham); começa na 1ª mensagem do cliente que não é vazia.
    Vez só de frases vazias fica de fora."""
    msgs = _mensagens(conv) if msgs is None else msgs
    vezes, aberta, viu_humano = [], None, False
    for m in msgs:
        if m["humano"] and not viu_humano:
            viu_humano = True
            if m["conteudo"]:
                aberta = None
                continue
        if not viu_humano:
            continue
        if m["lead"]:
            if aberta is None:
                aberta = {"msgs": [], "resposta": None}
            aberta["msgs"].append(m)
        elif m["conteudo"] and aberta is not None:
            aberta["resposta"] = m
            vezes.append(aberta)
            aberta = None
    if aberta is not None:
        vezes.append(aberta)
    saida = []
    for v in vezes:
        uteis = [m for m in v["msgs"] if not vez_vazia([m["m"]])]
        if not uteis:
            continue
        v["inicio"] = uteis[0]["t"]
        v["ultima"] = v["msgs"][-1]["t"]
        saida.append(v)
    return saida


def _ajuste_campos(ajuste):
    return (ajuste or {}).get("campos") or {}


def prioridade_do_jogo(res, ajuste=None, ate=None):
    """A maior entre a da IA e a de uma correção (feita até `ate`): corrigir para baixo não tira o cliente da conta."""
    ia = PRIORIDADE.get(str((res or {}).get("prioridade") or "").lower(), 0)
    corr = _ajuste_campos(ajuste).get("prioridade")
    if corr and (ate is None or (_dt((ajuste or {}).get("em")) or datetime.max) <= ate):
        return max(ia, PRIORIDADE.get(corr, 0))
    return ia


def responsavel_em(conv, t, ajuste=None, msgs=None):
    """Autor da última mensagem humana antes de t; com transferência do gerente (ajustes_leads.json, campo
    responsavel, que só o gerente grava), o transferido a partir do `em` do ajuste."""
    resp = _ajuste_campos(ajuste).get("responsavel")
    em = _dt((ajuste or {}).get("em"))
    if resp and em and em <= t:
        return resp
    msgs = _mensagens(conv) if msgs is None else msgs
    ultimo = None
    for m in msgs:
        if m["t"] >= t:
            break
        if m["humano"]:
            ultimo = m["autor"]
    return ultimo


def campo_revisado(res, campo):
    """Valor do campo com a revisão de gerente, se houver (`revisao` com por_gerente). Formato provisório: se mudar,
    ajusta-se só aqui e em vendas_que_contam()."""
    rev = (res or {}).get("revisao")
    if isinstance(rev, dict) and rev.get("por_gerente") is True and campo in rev and campo != "campos":
        return rev[campo]
    return (res or {}).get(campo)


def vendas_que_contam(resultados, vendas=None):
    """{chat_id: {data, vendedor}}: vendas.json confirmada; venda_rm com confiança certo/forte (provável sozinha não);
    revisão de gerente marcando venda. Cada conversa conta uma vez; a semana é a da data da venda."""
    saida = {}
    for cid, v in (vendas or {}).items():
        if isinstance(v, dict) and v.get("status") == "confirmada" and _dia(v.get("data")):
            saida[cid] = {"data": _dia(v.get("data")), "vendedor": v.get("vendedor") or None}
    for cid, res in (resultados or {}).items():
        if cid in saida:
            continue
        rm = res.get("venda_rm")
        if isinstance(rm, dict) and str(rm.get("confianca") or "").lower() in ("certo", "forte") and _dia(rm.get("data")):
            saida[cid] = {"data": _dia(rm.get("data")), "vendedor": rm.get("vendedor") or None}
            continue
        rev = res.get("revisao")
        if isinstance(rev, dict) and rev.get("por_gerente") is True and (rev.get("venda") is True or rev.get("funil") == "fechamento"):
            quando = _dia(rev.get("data") or rev.get("em"))
            if quando:
                saida[cid] = {"data": quando, "vendedor": rev.get("vendedor") or None}
    return saida


def roteiro_essencial(res):
    """Média dos passos aplicáveis: se apresentou, qualificou o pagamento, apresentou a moto e próximo passo
    (simulação, visita ou fechamento). None quando nenhum se aplica. Usa a revisão do gerente, se houver."""
    roteiro = campo_revisado(res, "roteiro") or {}
    if not isinstance(roteiro, dict):
        return None
    valores = []
    for k in ("se_apresentou", "qualificou_pagamento", "apresentou_a_moto"):
        v = roteiro.get(k)
        if v in ("sim", "nao"):
            valores.append(1.0 if v == "sim" else 0.0)
    passo = [roteiro.get(k) for k in ("ofereceu_simulacao", "convidou_visita", "pediu_fechamento")]
    if "sim" in passo:
        valores.append(1.0)
    elif "nao" in passo:
        valores.append(0.0)
    return sum(valores) / len(valores) if valores else None


def proximo_passo(res):
    roteiro = campo_revisado(res, "roteiro") or {}
    passo = [roteiro.get(k) for k in ("ofereceu_simulacao", "convidou_visita", "pediu_fechamento")] if isinstance(roteiro, dict) else []
    return True if "sim" in passo else False if "nao" in passo else None


def dias_trabalhados(conversas):
    """{vendedor: {dias com pelo menos uma mensagem humana}}. Com a escala do gerente, só sugere folga."""
    dias = {}
    for conv in conversas:
        for m in conv.get("mensagens") or []:
            if m.get("is_lead") or m.get("tipo") == "template" or m.get("status") == "Erro" or not _autor_real(m.get("autor")):
                continue
            d = _dia(m.get("criado_em"))
            if d:
                dias.setdefault(m["autor"], set()).add(d)
    return dias


class Escala:
    """Escala mínima (crítica): todo vendedor do time trabalha nos dias de loja aberta, menos as folgas que o gerente
    registra (dados/folgas.json, {vendedor: [AAAA-MM-DD]}). Do time na semana: mandou mensagem nas 4 semanas antes
    ou na própria semana. As mensagens só sugerem folga (informativo "dias sem mensagem")."""

    def __init__(self, atividade, folgas, feriados, fora, ate):
        self.atividade = atividade
        self.folgas = {v: {_dia(d) for d in (ds or []) if _dia(d)} for v, ds in (folgas or {}).items()}
        self.feriados = feriados
        self.fora = set(fora)
        self.ate = ate
        self.primeiro = {v: min(ds) for v, ds in atividade.items() if ds}
        self.ordenado = {v: sorted(ds) for v, ds in atividade.items()}
        self._membros = {}

    def membros(self, semana):
        if semana not in self._membros:
            ini, fim = semana - timedelta(days=28), semana + timedelta(days=6)
            self._membros[semana] = {v for v, ds in self.ordenado.items() if v not in self.fora
                                     and bisect_right(ds, fim) > bisect_left(ds, ini)}
        return self._membros[semana]

    def trabalhou(self, v, d):
        return (faixa_do_dia(d, self.feriados) is not None and d <= self.ate and v in self.membros(semana_de(d))
                and d >= self.primeiro.get(v, date.max) and d not in self.folgas.get(v, ()))

    def no_dia(self, d):
        return {v for v in self.membros(semana_de(d)) if self.trabalhou(v, d)}

    def proximos(self, v, d, n):
        """Os n próximos dias trabalhados de v depois de d (para o prazo da retomada)."""
        saida, x = [], d
        for _ in range(60):
            x += timedelta(days=1)
            if faixa_do_dia(x, self.feriados) is not None and x not in self.folgas.get(v, ()):
                saida.append(x)
                if len(saida) == n:
                    break
        return saida


# ── cálculo ──────────────────────────────────────────────────────────────────────────────────────────────────────

def _config(config):
    c = {**PADROES, **{k: v for k, v in (config or {}).items() if v is not None}}
    c["faixas"] = {**PADROES["faixas"], **((config or {}).get("faixas") or {})}
    desafios = []
    for d in c.get("desafios") or []:
        item = {"id": d} if isinstance(d, str) else dict(d)
        if item.get("id") in DESAFIOS:
            padrao = next((x for x in PADROES["desafios"] if x["id"] == item["id"]), {})
            item.setdefault("alvo", padrao.get("alvo", 0.5))
            desafios.append(item)
    c["desafios"] = desafios or PADROES["desafios"]
    c["feriados"] = set(c.get("feriados") or [])
    return c


def _taxa(f, t):
    return round(f / t, 3) if t else None


def _r(x, n=1):
    return round(x, n) if isinstance(x, float) else x


def estrelas_de(taxa, faixas):
    """Faixa inclusiva: 0,35 já dá bronze."""
    return 0 if taxa is None else sum(1 for limite in faixas if taxa >= limite - 1e-9)


def faltam_para(feitos, total, alvo):
    """Próximos casos no prazo que levam à faixa `alvo`: ceil((alvo × total − feitos) ÷ (1 − alvo))."""
    if alvo >= 1:
        return None
    return max(0, math.ceil((alvo * total - feitos) / (1 - alvo) - 1e-9))


def _novo_contador():
    return {"resposta": [0, 0.0], "retomada_msg": 0, "retomada_reg": 0, "retomada_total": 0, "ritmo": [0, 0],
            "roteiro": [0.0, 0], "pp": [0, 0], "t1": [], "vazia": [0, 0], "esperas": 0, "atrasado": 0,
            "objecoes": [0, 0], "notas": [], "vendas": 0, "fila": [0, 0], "midia": [0, 0], "revisao": set(),
            "dias_sem_mensagem": 0}


def _item_retomada(c):
    """Registro sem mensagem vale no máximo 1/3 dos acertos (reg ≤ msg/2); o que passar conta como fora."""
    reg = min(c["retomada_reg"], c["retomada_msg"] // 2)
    return [c["retomada_msg"] + reg, c["retomada_total"]]


def calcular(conversas, resultados, registros, estado, config, referencia, agora, anotar=None):
    """Monta o bloco `gamificacao` do data.js, o estado novo e {chat_id: em_risco}.

    conversas: as de dados/conversas_processadas.json (com `mensagens`). resultados: {chat_id: conversa do painel}
    (tipo_negocio, prioridade, roteiro, vendedor_principal, notas, venda_rm/revisao quando houver). registros:
    {retomadas, vendas, ajustes, inativos, metas, folgas, logins (vendedores com login; None = todos jogam)}.
    referencia: o `meta` do data.js (data_referencia_iso, chatguru_ate, sellflux_ate, chatguru_csv) mais
    instagram_medido e modo. agora: datetime da rodada.

    anotar: função opcional que recebe cada ocorrência que conta para alguém, com as mesmas regras dos contadores
    (avaliacao.eventos_do_jogo transforma em eventos): {"tipo" (resposta, resposta_fora, retomada, retomada_fora,
    esquecido, abandonado), "chat_id", "vendedor" (autor ou None), "quando", "semana", "resultado" (ok, fora, time),
    "peso", "trabalhou" (o responsável trabalhou no dia da omissão) e detalhes para o motivo (espera, pessoas, como)}.
    Também anota quem está fora do jogo ou inativo (os contadores do jogo continuam sem eles): a avaliação os põe só
    no número do time (R4)."""
    def _anota(**oc):
        if anotar:
            anotar(oc)
    cfg = _config(config)
    feriados = cfg["feriados"]
    agora = _dt(agora) or datetime.now()
    ref = _dt(referencia.get("data_referencia_iso")) or agora
    instagram_medido = bool(referencia.get("instagram_medido"))
    base_wa = _dt(referencia.get("chatguru_ate")) or ref
    base_ig = _dt(referencia.get("sellflux_ate")) or ref
    chatguru_ligado = referencia.get("chatguru_csv") is not False
    base_dia = base_wa if chatguru_ligado else max(base_wa, base_ig, ref)   # até quando um dia pode ser avaliado
    inicio_piloto = _dia(cfg.get("inicio_piloto")) or date.max
    retomadas = registros.get("retomadas") or {}
    ajustes = registros.get("ajustes") or {}
    inativos = set((registros.get("inativos") or {}).keys())
    fora = set(cfg.get("fora_do_jogo") or []) | inativos
    logins = registros.get("logins")
    estado = _estado_valido(estado)

    semana_atual = semana_de(ref)
    semanas = [semana_atual - timedelta(days=7 * k) for k in range(SEMANAS_ANALISE + 3)]
    janela_ini = datetime.combine(semanas[-1], datetime.min.time())

    prontas = mensagens_prontas(conversas)
    atividade = dias_trabalhados(conversas)
    escala = Escala(atividade, registros.get("folgas"), feriados, fora, ref.date())
    vendas = vendas_que_contam(resultados, registros.get("vendas"))

    # Quando cada um mandou mensagem humana (para saber quem estava atendendo na hora de um lead)
    momentos = {}
    for conv in conversas:
        if _instagram(conv) and not instagram_medido:
            continue
        for m in conv.get("mensagens") or []:
            if m.get("is_lead") or m.get("tipo") == "template" or m.get("status") == "Erro" or not _autor_real(m.get("autor")):
                continue
            t = _dt(m.get("criado_em"))
            if t and t >= janela_ini - timedelta(days=1):
                momentos.setdefault(m["autor"], []).append(t)
    for lista in momentos.values():
        lista.sort()

    def ativo_em(v, t):
        lista = momentos.get(v, [])
        k = bisect_left(lista, t - timedelta(minutes=ATIVO_MIN))
        return k < len(lista) and lista[k] <= t + timedelta(minutes=ATIVO_MIN)

    cont = {}     # (semana, vendedor) → contador
    time_ = {}    # semana → contador do time

    def c_de(semana, v):
        if (semana, v) not in cont:
            cont[(semana, v)] = _novo_contador()
        return cont[(semana, v)]

    def t_de(semana):
        if semana not in time_:
            time_[semana] = {"no_prazo": [0, 0], "sem_resposta": [0, 0], "fila": [0, 0], "midia": [0, 0], "pp": [0, 0],
                             "retomada": [0, 0], "vendas": 0}
        return time_[semana]

    esperas_abertas = []   # vezes do cliente para "cliente esquecido": (inicio, fecha_em, cid)
    preparadas = {}

    for conv in conversas:
        cid = conv.get("chat_id")
        res = resultados.get(cid) or {}
        ig = _instagram(conv)
        if ig and not instagram_medido:
            continue
        msgs = _mensagens(conv, prontas)
        if not msgs or msgs[-1]["t"] < janela_ini - timedelta(days=RETORNO_DIAS):
            continue
        ajuste = ajustes.get(cid)
        base = base_ig if ig else base_wa
        outro = res.get("tipo_negocio") == "outro"
        comprador = res.get("tipo_negocio") in ("compra", "troca")
        humanos = [(m["t"], m["autor"]) for m in msgs if m["humano"]]
        tempos_h = [h[0] for h in humanos]

        def resp_em(t, _h=humanos, _th=tempos_h, _aj=ajuste):
            r = _ajuste_campos(_aj).get("responsavel")
            em = _dt((_aj or {}).get("em"))
            if r and em and em <= t:
                return r
            k = bisect_left(_th, t)
            return _h[k - 1][1] if k else None

        regs = sorted((_dt(r.get("em")), r.get("resultado")) for r in retomadas.get(cid, []) if _dt(r.get("em")))
        venda = vendas.get(cid)
        preparadas[cid] = {"resp_em": resp_em, "ajuste": ajuste, "res": res, "regs": regs, "venda": venda}

        # 1ª resposta dos leads novos
        inicios = leads_novos(conv, msgs) if not outro else []
        for n, k0 in enumerate(inicios):
            t0 = msgs[k0]["t"]
            if t0 < janela_ini:
                continue
            fim = msgs[inicios[n + 1]]["t"] if n + 1 < len(inicios) else datetime.max
            janela = [m for m in msgs[k0 + 1:] if m["t"] < fim]
            primeira = next((m for m in janela if m["humano"]), None)
            conteudo = next((m for m in janela if m["conteudo"]), None)
            aberta = loja_aberta(t0, feriados)
            prazo = PRAZO_ABERTA if aberta else PRAZO_FECHADA
            espera = minutos_uteis(t0, conteudo["t"], feriados) if conteudo else None
            no_prazo = espera is not None and espera <= prazo
            if espera is None and minutos_uteis(t0, base, feriados, limite=prazo) <= prazo:
                continue   # ainda dentro do prazo na base: não decide
            semana = semana_de(t0)
            tm = t_de(semana)
            tm["no_prazo"][0] += no_prazo
            tm["no_prazo"][1] += 1
            sem_resp = espera is None or espera > DIA_UTIL_MIN
            if espera is not None or minutos_uteis(t0, base, feriados, limite=DIA_UTIL_MIN) > DIA_UTIL_MIN:
                tm["sem_resposta"][0] += sem_resp
                tm["sem_resposta"][1] += 1
            dono = (conteudo or primeira or {}).get("autor")
            if not aberta:
                tm["fila"][0] += no_prazo
                tm["fila"][1] += 1
                if dono:
                    cd = c_de(semana, dono)
                    cd["fila"][0] += no_prazo
                    cd["fila"][1] += 1
            else:
                if no_prazo:
                    cd = c_de(semana, dono)
                    cd["resposta"][0] += 1
                    cd["resposta"][1] += 1
                    cd["revisao"].add(cid)
                    _anota(tipo="resposta", chat_id=cid, vendedor=dono, quando=t0, semana=semana, resultado="ok",
                           peso=1, trabalhou=True, espera=espera, midia=conteudo["midia"])
                else:
                    # Passou do prazo: fora para quem estava atendendo na hora (mensagem até 60 min antes ou depois),
                    # dividido entre eles. Crítica: ninguém ganha deixando o lead de 14 min para o colega; e quem não
                    # estava no WhatsApp (loja cheia, test-ride, outra tarefa) não leva a falta dos outros
                    equipe = [v for v in escala.no_dia(t0.date()) if ativo_em(v, t0)]
                    for v in equipe:
                        c_de(semana, v)["resposta"][1] += 1 / len(equipe)
                        _anota(tipo="resposta_fora", chat_id=cid, vendedor=v, quando=t0, semana=semana,
                               resultado="fora", peso=1 / len(equipe), trabalhou=True, espera=espera, pessoas=len(equipe))
                    if not equipe:
                        _anota(tipo="resposta_fora", chat_id=cid, vendedor=None, quando=t0, semana=semana,
                               resultado="time", peso=1, trabalhou=True, espera=espera, pessoas=0)
                    if conteudo:
                        c_de(semana, conteudo["autor"])["atrasado"] += 1
                if conteudo:
                    c_de(semana, conteudo["autor"])["t1"].append(espera)
            if primeira:
                cp = c_de(semana, primeira["autor"])
                cp["vazia"][0] += not primeira["conteudo"]
                cp["vazia"][1] += 1
            # Desafio "Mostra a moto" e roteiro: compradores que conversaram (2+ mensagens do cliente) com resposta
            if comprador and primeira:
                ultimo_h = next((m for m in reversed(janela) if m["humano"]), primeira)
                quem = resp_em(ultimo_h["t"] + timedelta(seconds=1))
                midia = any(m["humano"] and (m["m"].get("tipo") or "").lower() in TIPOS_MIDIA_DESAFIO for m in janela)
                tm["midia"][0] += midia
                tm["midia"][1] += 1
                if quem:
                    cq = c_de(semana, quem)
                    cq["midia"][0] += midia
                    cq["midia"][1] += 1
                if 1 + sum(m["lead"] for m in janela) >= 2 and n == len(inicios) - 1:
                    dono_fim = _ajuste_campos(ajuste).get("responsavel") or res.get("vendedor_principal") or quem
                    cf = c_de(semana, dono_fim)
                    nota = roteiro_essencial(res)
                    if nota is not None:
                        cf["roteiro"][0] += nota
                        cf["roteiro"][1] += 1
                    pp = proximo_passo(res)
                    if pp is not None:
                        cf["pp"][0] += pp
                        cf["pp"][1] += 1
                        tm["pp"][0] += pp
                        tm["pp"][1] += 1
                    obj = res.get("objecao")
                    if obj and obj != "NENHUMA":
                        cf["objecoes"][0] += bool(res.get("objecao_ok"))
                        cf["objecoes"][1] += 1
                    notas = [res.get(k) for k in ("score_cordialidade", "score_proatividade", "score_clareza")]
                    if all(isinstance(x, (int, float)) for x in notas) and any(notas):
                        cf["notas"].append(notas)

        # Ritmo e esperas (vezes do cliente)
        vezes = vezes_do_cliente(conv, msgs) if not outro else []
        for v in vezes:
            ini = v["inicio"]
            fecha = v["resposta"]["t"] if v["resposta"] else None
            reg_depois = next((t for t, _ in regs if t > ini), None)
            fecha_esq = min(x for x in (fecha, reg_depois, datetime.max) if x is not None)
            esperas_abertas.append((ini, fecha_esq, cid))
            if ini < janela_ini:
                continue
            espera = minutos_uteis(ini, fecha or base, feriados, limite=DIA_UTIL_MIN)
            dono = resp_em(ini)
            if not dono:
                continue
            semana = semana_de(ini)
            if espera > DIA_UTIL_MIN:
                c_de(semana, dono)["esperas"] += 1
                if anotar:
                    # R2: vale o dia em que a vez passou de 1 dia útil sem resposta (folga nesse dia → time)
                    passou = somar_minutos_uteis(ini, DIA_UTIL_MIN, feriados) or ini
                    _anota(tipo="abandonado", chat_id=cid, vendedor=dono, quando=ini, semana=semana, resultado="fora",
                           peso=1, trabalhou=escala.trabalhou(dono, passou.date()))
            if not loja_aberta(ini, feriados) or not escala.trabalhou(dono, ini.date()):
                continue
            if fecha is None and espera <= PRAZO_ABERTA:
                continue   # vez pendente ainda dentro do prazo
            cd = c_de(semana, dono)
            dentro = fecha is not None and espera <= PRAZO_ABERTA
            cd["ritmo"][0] += dentro
            cd["ritmo"][1] += 1
            if dentro:
                cd["revisao"].add(cid)

        # Retomada: sumiço depois de uma resposta humana
        if not outro:
            tempos = [m["t"] for m in msgs]
            for v in vezes:
                k = bisect_right(tempos, v["ultima"])
                prox_cli, gap = None, []
                for m in msgs[k:]:
                    if m["lead"]:
                        prox_cli = m
                        break
                    gap.append(m)
                hum = [m for m in gap if m["humano"]]
                if not hum:
                    continue
                d = hum[0]["t"].date()
                if prox_cli and prox_cli["t"].date() == d:
                    continue   # o cliente voltou no mesmo dia: não sumiu
                fim_d = datetime.combine(d, datetime.max.time())
                s = resp_em(fim_d)
                if not s or (s in fora and not anotar):
                    continue
                if prioridade_do_jogo(res, ajuste, fim_d) < PRIORIDADE["media"]:
                    continue
                if any(t <= fim_d and r in RESULTADOS_QUE_ENCERRAM for t, r in regs):
                    continue
                dias_prazo = escala.proximos(s, d, 2)
                if len(dias_prazo) < 2:
                    continue
                if venda and venda["data"] <= dias_prazo[-1]:
                    continue
                fim_prazo = datetime.combine(dias_prazo[-1], datetime.max.time())
                toque_msg = next((m["t"] for m in gap if m["time"] and fim_d < m["t"] <= fim_prazo), None)
                toque_reg = next((t for t, _ in regs if fim_d < t <= fim_prazo), None)
                cliente = prox_cli["t"] if prox_cli and prox_cli["t"] <= fim_prazo else None
                primeiro_toque = min(x for x in (toque_msg, toque_reg, datetime.max) if x is not None)
                if cliente and cliente < primeiro_toque:
                    continue   # o cliente escreveu antes: cancelado
                if primeiro_toque == datetime.max:
                    fechar = fechamento(dias_prazo[-1], feriados) or fim_prazo
                    if min(base, agora) < fechar:
                        continue   # prazo ainda correndo
                semana = semana_de(dias_prazo[-1])
                como = "mensagem" if toque_msg and toque_msg == primeiro_toque else "registro" if toque_reg else None
                _anota(tipo="retomada" if como else "retomada_fora", chat_id=cid, vendedor=s, quando=hum[0]["t"],
                       semana=semana, resultado="ok" if como else "fora", peso=1, trabalhou=True, como=como,
                       toque=primeiro_toque if como else None)
                if s in fora:
                    continue   # fora do jogo ou inativo: só a avaliação anota (número do time)
                cs = c_de(semana, s)
                cs["retomada_total"] += 1
                tm = t_de(semana)
                tm["retomada"][1] += 1
                if toque_msg and toque_msg == primeiro_toque:
                    cs["retomada_msg"] += 1
                    tm["retomada"][0] += 1
                elif toque_reg:
                    cs["retomada_reg"] += 1
                    tm["retomada"][0] += 1

    # Vendas que contam (pela data da venda)
    for cid, v in vendas.items():
        semana = semana_de(v["data"])
        t_de(semana)["vendas"] += 1
        quem = v.get("vendedor")
        if not quem and cid in preparadas:
            quem = preparadas[cid]["resp_em"](datetime.combine(v["data"], datetime.max.time()))
        if quem:
            c_de(semana, quem)["vendas"] += 1

    # Dias limpos: estado de cada dia trabalhado (no fechamento da loja)
    esperas_abertas.sort()
    inicios_esp = [e[0] for e in esperas_abertas]

    def esquecidos_em(T, minimo=ESQUECIDO_MIN, so_quem=None, com_fora=False):
        """{vendedor: [(cid, inicio)]} com cliente esperando desde inicio (até 7 dias) e sem resposta em T."""
        saida = {}
        k0 = bisect_left(inicios_esp, T - timedelta(days=ESQUECIDO_DIAS))
        k1 = bisect_left(inicios_esp, T)
        for ini, fecha, cid in esperas_abertas[k0:k1]:
            if fecha <= T:
                continue
            p = preparadas.get(cid)
            if not p:
                continue
            quem = p["resp_em"](T)
            if not quem or (quem in fora and not com_fora) or (so_quem and quem != so_quem):
                continue
            if prioridade_do_jogo(p["res"], p["ajuste"], T) < PRIORIDADE["media"]:
                continue
            if p["venda"] and p["venda"]["data"] <= T.date():
                continue
            if any(t <= T and r in RESULTADOS_QUE_ENCERRAM for t, r in p["regs"]):
                continue
            if minimo and minutos_uteis(ini, T, feriados, limite=minimo) < minimo:
                continue
            saida.setdefault(quem, []).append((cid, ini))
        return saida

    dias_estado = {d: dict(v) for d, v in estado["dias"].items()}
    esquecidos_anotados = set()
    d = semanas[-1]
    hoje = agora.date()
    while d <= ref.date():
        T = fechamento(d, feriados)
        if T is None:
            d += timedelta(days=1)
            continue
        equipe = escala.membros(semana_de(d))
        avaliavel = T <= base_dia and T <= agora
        esquecidos = esquecidos_em(T) if avaliavel else {}
        if anotar and avaliavel:
            # Avaliação: cada cliente esquecido conta uma vez, no dia em que passou de 4 h úteis esperando (calibração
            # de 08/11: a recontagem diária cobrava a mesma espera até 5 dias seguidos); folga nesse dia → time (R2)
            for quem, lista in sorted(esquecidos_em(T, com_fora=True).items()):
                for cid_e, ini_e in lista:
                    if (cid_e, ini_e) not in esquecidos_anotados:
                        esquecidos_anotados.add((cid_e, ini_e))
                        _anota(tipo="esquecido", chat_id=cid_e, vendedor=quem, quando=ini_e, semana=semana_de(d),
                               resultado="fora", peso=1, trabalhou=escala.trabalhou(quem, d))
        chave = d.isoformat()
        for v in equipe:
            if not escala.trabalhou(v, d):
                st = "folga"
            elif chave in dias_estado and dias_estado[chave].get(v) in ("limpo", "esquecido"):
                st = dias_estado[chave][v]   # dia já avaliado fica congelado
            elif not avaliavel:
                st = "aguardando"
            else:
                st = "esquecido" if len(esquecidos.get(v, ())) > int(cfg.get("dia_limpo_tolerancia") or 0) else "limpo"
            if d >= inicio_piloto and st != "aguardando":
                dias_estado.setdefault(chave, {})[v] = st
            elif chave in dias_estado and st == "aguardando":
                dias_estado[chave].pop(v, None)
            cd = c_de(semana_de(d), v)
            cd.setdefault("dias", {})[chave] = st
            if escala.trabalhou(v, d) and d not in atividade.get(v, ()):
                cd["dias_sem_mensagem"] += 1
        d += timedelta(days=1)

    # Membros e jogadores
    membros = escala.membros(semana_atual) | escala.membros(semana_atual - timedelta(days=7))
    jogadores = sorted(v for v in membros if logins is None or v in logins)

    def item(semana, v, nome):
        c = cont.get((semana, v)) or _novo_contador()
        if nome == "resposta":
            return [c["resposta"][0], c["resposta"][1]]
        if nome == "retomada":
            return _item_retomada(c)
        return list(c[nome])

    def avaliar(semana, v, nome, congeladas):
        """Taxa, estrelas e amostra de um item na semana: semana; abaixo do mínimo, soma de 4 semanas; sem isso, cinza."""
        faixas = cfg["faixas"][nome]
        minimo = MINIMOS[nome]

        def pegar(s):
            sem = congeladas.get(s.isoformat(), {}).get("vendedores", {}).get(v, {}).get("itens", {}).get(nome)
            return sem if sem is not None else item(s, v, nome)

        f, t = pegar(semana)
        if t >= minimo:
            uf, ut, amostra = f, t, "semana"
        else:
            soma = [pegar(semana - timedelta(days=7 * k)) for k in range(4)]
            uf, ut = sum(x[0] for x in soma), sum(x[1] for x in soma)
            amostra = "4sem" if ut >= minimo else "pouca"
        taxa = _taxa(uf, ut) if amostra != "pouca" else None
        estrelas = estrelas_de(taxa, faixas)
        evolucao = False
        if amostra != "pouca" and estrelas == 0:
            ant = [pegar(semana - timedelta(days=7 * k)) for k in range(1, 5)]
            af, at = sum(x[0] for x in ant), sum(x[1] for x in ant)
            if at >= minimo and taxa >= af / at + 0.05 - 1e-9:
                estrelas, evolucao = 1, True
        saida = {"feitos": _r(float(uf)), "total": _r(float(ut)), "taxa": taxa, "estrelas": estrelas, "amostra": amostra,
                 "semana": [_r(float(f)), _r(float(t))], "taxa_semana": _taxa(f, t), "evolucao": evolucao}
        nivel = estrelas_de(taxa, faixas)
        if amostra != "pouca" and nivel < 3:
            saida["proxima"] = {"faixa": FAIXAS_NOMES[nivel], "faltam": faltam_para(uf, ut, faixas[nivel])}
        return saida

    def meta_alvo(semana):
        if cfg.get("meta_time_no_prazo"):
            return float(cfg["meta_time_no_prazo"])
        n = max(1, (semana - semana_de(inicio_piloto)).days // 7 + 1) if inicio_piloto != date.max else 1
        degraus = cfg.get("meta_time_degraus") or [0.03, 0.02]
        return round(min(cfg.get("meta_time_teto") or 1, cfg["meta_time_base"] + degraus[0] + degraus[1] * (n - 1)), 3)

    def desafio_da(semana):
        if inicio_piloto == date.max or semana < semana_de(inicio_piloto):
            return None
        n = (semana - semana_de(inicio_piloto)).days // 7
        return cfg["desafios"][n % len(cfg["desafios"])]

    def desafio_conta(semana, quem=None):
        dz = desafio_da(semana)
        if not dz:
            return None, None
        campo = {"fila_manha": "fila", "foto_video": "midia", "proximo_passo": "pp", "sumidos": "retomada"}[dz["id"]]
        if quem is None:
            return dz, list(t_de(semana)[campo])
        c = cont.get((semana, quem)) or _novo_contador()
        return dz, (_item_retomada(c) if campo == "retomada" else list(c[campo]))

    def meta_vendas(semana):
        metas = registros.get("metas") or {}
        total, tem = 0.0, False
        for k in range(6):
            d = semana + timedelta(days=k)
            m = metas.get(d.strftime("%Y-%m"))
            loja = m.get("loja") if isinstance(m, dict) else None
            if not isinstance(loja, (int, float)) or loja <= 0:
                continue
            uteis = sum(1 for x in range(1, 32) if _dia_valido(d.year, d.month, x) and
                        faixa_do_dia(date(d.year, d.month, x), feriados))
            if faixa_do_dia(d, feriados) and uteis:
                total += loja / uteis
                tem = True
        return math.ceil(total - 1e-9) if tem else None

    # Fechamento: semana fechada fica congelada no estado (itens, estrelas, meta e desafio)
    congeladas = estado["semanas"]
    for semana in sorted(semanas):
        chave = semana.isoformat()
        if chave in congeladas or not semana_fechavel(semana, ref, agora):
            continue
        tm = t_de(semana)
        alvo = meta_alvo(semana)
        dz, conta = desafio_conta(semana)
        registro = {"fechada_em": _iso_min(agora), "base_ate": _iso_min(base_dia),
                    "time": {"no_prazo": list(tm["no_prazo"]), "alvo": alvo,
                             "meta_batida": bool(tm["no_prazo"][1]) and tm["no_prazo"][0] / tm["no_prazo"][1] >= alvo - 1e-9},
                    "vendedores": {}}
        if dz:
            registro["time"]["desafio"] = {"id": dz["id"], "feitos": conta[0], "total": conta[1],
                                           "batido": bool(conta[1]) and conta[0] / conta[1] >= dz["alvo"] - 1e-9}
        for v in sorted(escala.membros(semana)):
            itens = {n: [_r(float(x), 2) for x in item(semana, v, n)] for n in ITENS_ESTRELA}
            registro["vendedores"][v] = {"itens": itens}
        congeladas[chave] = registro
        # estrelas com a regra da 4 semanas, já com esta semana congelada
        for v in registro["vendedores"]:
            av = {n: avaliar(semana, v, n, congeladas) for n in ITENS_ESTRELA}
            dias = (cont.get((semana, v)) or {}).get("dias", {})
            registro["vendedores"][v].update({
                "estrelas": sum(a["estrelas"] for a in av.values()),
                "possiveis": 3 * sum(a["amostra"] != "pouca" for a in av.values()),
                "dias_trabalhados": sum(1 for s in dias.values() if s in ("limpo", "esquecido", "aguardando")),
                "dias_limpos": sum(1 for s in dias.values() if s == "limpo")})

    # Sequência de dias limpos e conquistas (só a partir do início do piloto)
    sequencias, conquistas = {}, list(estado["conquistas"])
    ganhas = {(c["vendedor"], c["id"]) for c in conquistas}
    for v in jogadores:
        atual, recorde, ultimo = 0, 0, None
        for chave in sorted(k for k in dias_estado if k >= inicio_piloto.isoformat() if inicio_piloto != date.max):
            st = dias_estado[chave].get(v)
            if st == "limpo":
                atual += 1
                ultimo = chave
                for n, cid_conq in ((5, "sequencia_5"), (10, "sequencia_10")):
                    if atual >= n and (v, cid_conq) not in ganhas:
                        ganhas.add((v, cid_conq))
                        conquistas.append({"vendedor": v, "id": cid_conq, "semana": semana_de(chave).isoformat()})
            elif st == "esquecido":
                atual = 0
                ultimo = chave
            recorde = max(recorde, atual)
        anterior = estado["sequencias"].get(v, {})
        sequencias[v] = {"atual": atual, "recorde": max(recorde, anterior.get("recorde", 0)), "ultimo_dia": ultimo}

    # Clientes em risco hoje: vão passar de 240 min úteis até o fechamento
    em_risco = {}
    fecha_hoje = fechamento(hoje, feriados)
    risco_por = {}
    if fecha_hoje and agora < fecha_hoje:
        for v, lista in esquecidos_em(agora, minimo=0).items():
            if v not in jogadores:
                continue
            for cid, ini in lista:
                ate = somar_minutos_uteis(ini, ESQUECIDO_MIN, feriados)
                if ate and ate <= fecha_hoje:
                    em_risco[cid] = {"desde": _iso_min(ini), "ate": _iso_min(ate), "vendedor": v}
                    risco_por[v] = risco_por.get(v, 0) + 1

    # Bloco
    tm = t_de(semana_atual)
    alvo = meta_alvo(semana_atual)
    taxa_time = _taxa(*tm["no_prazo"])
    meta_v = meta_vendas(semana_atual)
    dz, conta = desafio_conta(semana_atual)
    anterior = semana_atual - timedelta(days=7)
    estado_semana = lambda s: ("fechada" if s.isoformat() in congeladas else
                               "parcial" if s == semana_atual else "aguardando")
    bloco = {
        "versao": VERSAO, "modo": referencia.get("modo") or "ligado", "gerado_em": _iso_min(agora),
        "base_ate": {"whatsapp": _iso_min(base_wa), **({"instagram": _iso_min(base_ig)} if instagram_medido else {})},
        "instagram_medido": instagram_medido,
        "inicio_piloto": inicio_piloto.isoformat() if inicio_piloto != date.max else None,
        "semana": {"inicio": semana_atual.isoformat(), "fim": (semana_atual + timedelta(days=5)).isoformat(),
                   "estado": estado_semana(semana_atual),
                   "anterior": {"inicio": anterior.isoformat(), "estado": estado_semana(anterior)}},
        "regras": {"versao": VERSAO_REGRAS, "itens": list(ITENS_ESTRELA), "prazo_aberta_min": PRAZO_ABERTA,
                   "prazo_fechada_min": PRAZO_FECHADA, "esquecido_min": ESQUECIDO_MIN,
                   "faixas": {n: cfg["faixas"][n] for n in ITENS_ESTRELA}, "minimos": dict(MINIMOS),
                   "textos": dict(TEXTOS), "como_funciona": list(COMO_FUNCIONA),
                   "conquistas": [{"id": k, "nome": n, "regra": r} for k, (n, r) in CONQUISTAS.items()],
                   "horario": {"semana": [8, 18], "sabado": [8, 12]}, "feriados": sorted(feriados)},
        "time": {
            "no_prazo": {"feitos": tm["no_prazo"][0], "total": tm["no_prazo"][1], "taxa": taxa_time},
            "meta": {"alvo": alvo, "batida": taxa_time is not None and taxa_time >= alvo - 1e-9,
                     "premio": cfg.get("premio_meta_time") or "",
                     "dias_restantes": sum(1 for k in range(6) if semana_atual + timedelta(days=k) > ref.date()
                                           and faixa_do_dia(semana_atual + timedelta(days=k), feriados))},
            "vendas": ({"feitas": tm["vendas"], "meta": meta_v} if meta_v else None),
            "sem_resposta": {"n": tm["sem_resposta"][0], "total": tm["sem_resposta"][1]},
            "fila_noite": {"feitos": tm["fila"][0], "total": tm["fila"][1], "taxa": _taxa(*tm["fila"])},
            "desafio": ({"id": dz["id"], "titulo": DESAFIOS[dz["id"]][0], "regra": DESAFIOS[dz["id"]][1],
                         "feitos": conta[0], "total": conta[1], "taxa": _taxa(*conta), "alvo": dz["alvo"],
                         "batido": bool(conta[1]) and conta[0] / conta[1] >= dz["alvo"] - 1e-9} if dz else None),
            "membros": len(membros),
        },
        "vendedores": {},
        "analise": {},
        "risco_por_vendedor": risco_por,
    }

    ultima_fechada = max((s for s in congeladas if s >= (inicio_piloto.isoformat() if inicio_piloto != date.max else "9")),
                         default=None)
    for v in jogadores:
        av = {n: avaliar(semana_atual, v, n, congeladas) for n in ITENS_ESTRELA}
        dias = (cont.get((semana_atual, v)) or {}).get("dias", {})
        trabalhados = sum(1 for s in dias.values() if s != "folga")
        _, contrib = desafio_conta(semana_atual, v)
        hoje_st = dias.get(hoje.isoformat())
        if faixa_do_dia(hoje, feriados) is None or hoje in escala.folgas.get(v, ()):
            hoje_st = "folga"
        seq = sequencias.get(v, {"atual": 0, "recorde": 0})
        entrada = {
            "semana": {"itens": av, "estrelas": sum(a["estrelas"] for a in av.values()),
                       "possiveis": 3 * sum(a["amostra"] != "pouca" for a in av.values()),
                       "dias_trabalhados": trabalhados,
                       "desafio": ({"feitos": contrib[0], "total": contrib[1]} if contrib else None),
                       "recebe_premio": trabalhados >= 3},
            "sequencia": {"dias": seq["atual"], "recorde": seq["recorde"],
                          "hoje": ("em_risco" if risco_por.get(v) else "folga" if hoje_st == "folga" else
                                   "esquecido" if hoje_st == "esquecido" else "limpo")},
            "conquistas": [{"id": c["id"], "semana": c["semana"]} for c in conquistas if c["vendedor"] == v],
            "novidades": [{"tipo": "conquista", "id": c["id"], "chave": "conquista:" + c["id"]}
                          for c in conquistas if c["vendedor"] == v],
        }
        if ultima_fechada and v in congeladas[ultima_fechada]["vendedores"]:
            reg = congeladas[ultima_fechada]["vendedores"][v]
            entrada["novidades"].append({"tipo": "semana", "id": ultima_fechada, "chave": "semana:" + ultima_fechada,
                                         "estrelas": reg.get("estrelas", 0), "possiveis": reg.get("possiveis", 0)})
        bloco["vendedores"][v] = entrada

    # Análise dos vendedores (só gerente): 12 semanas, colorida pelas faixas
    for v in sorted(membros):
        linhas = []
        for semana in semanas[:SEMANAS_ANALISE]:
            c = cont.get((semana, v)) or _novo_contador()
            congelada = congeladas.get(semana.isoformat(), {}).get("vendedores", {}).get(v, {}).get("itens", {})
            t1 = sorted(c["t1"])
            dias = c.get("dias", {})
            linhas.append({
                "inicio": semana.isoformat(), "fechada": semana.isoformat() in congeladas,
                "resposta": congelada.get("resposta") or [_r(float(c["resposta"][0]), 2), _r(c["resposta"][1], 2)],
                "retomada": congelada.get("retomada") or _item_retomada(c),
                "ritmo": list(c["ritmo"]),
                "roteiro": [round(c["roteiro"][0] / c["roteiro"][1], 2) if c["roteiro"][1] else None, c["roteiro"][1]],
                "t1_p50": _percentil(t1, 0.5), "t1_p90": _percentil(t1, 0.9),
                "ate5": _taxa(sum(x <= 5 for x in t1), len(t1)), "ate15": _taxa(sum(x <= 15 for x in t1), len(t1)),
                "ate60": _taxa(sum(x <= 60 for x in t1), len(t1)),
                "comecou_vazia": _taxa(*c["vazia"]), "esperas_1dia": c["esperas"], "so_registro": c["retomada_reg"],
                "pegou_atrasado": c["atrasado"], "proximo_passo": _taxa(*c["pp"]), "objecoes": list(c["objecoes"]),
                "notas": [round(sum(n[k] for n in c["notas"]) / len(c["notas"]), 1) for k in range(3)] if c["notas"] else None,
                "vendas": c["vendas"],
                "dias_trabalhados": sum(1 for s in dias.values() if s != "folga"),
                "dias_limpos": sum(1 for s in dias.values() if s == "limpo"),
                "dias_sem_mensagem": c["dias_sem_mensagem"],
            })
        # Revisão do dono: 5 conversas sorteadas (reproduzível) da última semana fechada, entre as que contaram
        alvo_rev = semana_atual - timedelta(days=7)
        candidatos = sorted((cont.get((alvo_rev, v)) or _novo_contador())["revisao"],
                            key=lambda cid: hashlib.sha1(f"{alvo_rev.isoformat()}|{v}|{cid}".encode()).hexdigest())
        bloco["analise"][v] = {"semanas": linhas, "revisao": candidatos[:5], "revisao_semana": alvo_rev.isoformat(),
                               "joga": v in jogadores}

    novo_estado = {"versao": VERSAO, "semanas": congeladas,
                   "dias": {k: v for k, v in sorted(dias_estado.items()) if v}, "conquistas": conquistas,
                   "sequencias": sequencias}
    return bloco, novo_estado, em_risco


def _dia_valido(a, m, d):
    try:
        date(a, m, d)
        return True
    except ValueError:
        return False


def _percentil(lista, p):
    if not lista:
        return None
    k = min(len(lista) - 1, max(0, int(math.ceil(p * len(lista))) - 1))
    return round(lista[k], 1)


def _estado_valido(estado):
    e = estado if isinstance(estado, dict) else {}
    return {"versao": VERSAO, "semanas": dict(e.get("semanas") or {}), "dias": dict(e.get("dias") or {}),
            "conquistas": list(e.get("conquistas") or []), "sequencias": dict(e.get("sequencias") or {})}


def bloco_da_carteira(bloco, vendedor):
    """O que um login de carteira recebe: semana, regras, os números do time só em percentual e a própria entrada em
    `vendedores`. Sai a análise do gerente, a contagem de risco dos colegas e as entradas dos colegas. Com menos de 3
    pessoas no time, até o percentual do time some (daria para deduzir o número do colega)."""
    if not isinstance(bloco, dict):
        return bloco
    saida = {k: bloco[k] for k in ("versao", "modo", "gerado_em", "base_ate", "instagram_medido", "inicio_piloto",
                                   "semana", "regras") if k in bloco}
    time_ = bloco.get("time") or {}
    poucos = (time_.get("membros") or 0) < 3

    def so_taxa(x):
        if not isinstance(x, dict):
            return x
        return {k: v for k, v in x.items() if k not in ("feitos", "total", "n", "feitas", "meta")
                and not (poucos and k == "taxa")}
    vendas = time_.get("vendas")
    saida["time"] = {
        "no_prazo": so_taxa(time_.get("no_prazo")), "meta": time_.get("meta"),
        "vendas": ({"taxa": _taxa(vendas["feitas"], vendas["meta"])} if vendas and vendas.get("meta") and not poucos else None),
        "desafio": so_taxa(time_.get("desafio")),
    }
    if poucos and isinstance(saida["time"]["meta"], dict):
        saida["time"]["meta"] = {k: v for k, v in saida["time"]["meta"].items() if k != "batida"}
    proprio = (bloco.get("vendedores") or {}).get(vendedor)
    saida["vendedores"] = {vendedor: proprio} if proprio is not None else {}
    return saida


def variavel(nome):
    """Como o atualizar.variavel: primeiro o registro do usuário no Windows (o setx grava lá e vale sem reiniciar),
    depois o ambiente; com MRMOTOS_SEM_REGISTRO=1 (os testes), só o ambiente."""
    if sys.platform == "win32" and os.environ.get("MRMOTOS_SEM_REGISTRO") != "1":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                return str(winreg.QueryValueEx(k, nome)[0] or "").strip()
        except OSError:
            pass
    return (os.environ.get(nome) or "").strip()


def modo_da_chave(nome=CHAVE):
    """'' (desligada: sem bloco e sem estado), 'sombra' (calcula e grava fora do painel) ou 'ligado' ('1')."""
    valor = variavel(nome).lower()
    return "sombra" if valor == "sombra" else "ligado" if valor in ("1", "ligado", "sim") else ""
