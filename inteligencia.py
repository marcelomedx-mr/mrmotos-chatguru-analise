# -*- coding: utf-8 -*-
"""inteligencia.py — inteligência comercial do painel (spec 019, frente G), calculada no 03 sem IA paga.

Funções puras: recebem as conversas do data.js (`painel`), as do 01 quando precisam do horário das mensagens e os
registros do time; não leem nem gravam arquivo. O 03 monta o bloco `inteligencia` do data.js (`montar_bloco`) e grava
só a foto das 8h (dados/inteligencia_estado.json). O servidor entrega o bloco inteiro só ao gerente; para os outros
logins, `bloco_da_carteira` deixa só a parte da própria pessoa.

Partes do bloco (cada número com a amostra e o "como calculamos"; taxa com poucos casos sai marcada `pouca_amostra`,
com a faixa provável de 95% pelo intervalo de Wilson):
  1. primeira_resposta: tempo da 1ª resposta (minutos com a loja aberta) × venda confirmada, por faixa e por horário
  2. objecoes: objeção da IA × venda confirmada (não só "contornada"), por modelo e por faixa de preço
  3. financeiras: aprovação do crédito por banco × entrada dita pelo cliente
  4. perdas: motivo de perda com código (registro da retomada; sem código, o gargalo da IA) e a volta por motivo
  5. mensagem_sugerida: mensagem copiada no painel × o cliente respondeu em 48 h
  6. custo_ia: custo estimado da IA no mês ÷ vendas confirmadas, com aviso de orçamento
  7. resumo_8h: os 10 primeiros da Fila de hoje às 8h, da loja e de cada vendedor (só ids e motivos)

Sem dado pessoal: ids de conversa, nomes de vendedor (chaves das listas por vendedor), modelos de moto, bancos e
números agregados. Nenhum nome, telefone ou trecho de conversa de cliente.
"""

import calendar
import math
import re
import statistics
import unicodedata
from datetime import date, datetime, timedelta

import gamificacao   # horário da loja (faixa_do_dia, loja_aberta): uma regra só para o painel todo
import vendas_rm     # conta_como_venda: só certo, forte e revisado contam como venda confirmada

VERSAO = 1
ARQUIVO_ESTADO = "inteligencia_estado.json"   # foto das 8h (dados/), única coisa gravada
ARQUIVO_COPIAS = "mensagens_copiadas.jsonl"   # "copiou" (servidor.py, POST /api/mensagem-copiada); aqui só se lê
ARQUIVO_SOMBRA = "inteligencia_sombra.json"   # o bloco fora do painel, com MRMOTOS_INTELIGENCIA=sombra
CHAVE = "MRMOTOS_INTELIGENCIA"                # '' ou 1: no data.js; sombra: só em dados/; 0: desligada


def modo(valor):
    """'ligado' (padrão), 'sombra' (calcula e grava só em dados/, fora do data.js) ou '' (desligada)."""
    valor = str(valor or "").strip().lower()
    if valor == "sombra":
        return "sombra"
    return "" if valor in ("0", "nao", "não", "desligado", "desligada") else "ligado"

AMOSTRA_MINIMA = {
    "venda": 50,       # leads por faixa para a taxa de venda valer (com ~2% de venda, menos que isso é sorte)
    "aprovacao": 10,   # créditos decididos (aprovado ou negado) por banco ou faixa de entrada
    "resposta": 20,    # mensagens copiadas medidas
    "recorte": 20,     # leads com a objeção num modelo ou numa faixa de preço para o recorte aparecer
}
MATURACAO_DIAS = 21          # lead precisa de 21 dias para ter tido tempo de comprar (chance_compra, canais)
JANELA_PADRAO_DIAS = 180     # sem vendas lidas do RevendaMais, a janela de leads começa 180 dias antes de hoje
HORA_RESUMO = 8
RESUMO_ITENS = 10
JANELA_FILA_DIAS = 7
CADENCIA_INTERVALO_DIAS = (1, 2, 4, 7, 7)    # a mesma cadência de follow-up do painel (CADENCIA_INTERVALO_DIAS)
JANELA_RESPOSTA_H = 48       # respondeu = o cliente escreveu em até 48 h depois da cópia (cadencia_retomada.py)
JANELA_ENVIO_MIN = 60        # enviou = mensagem do vendedor de 2 min antes até 60 min depois da cópia
COPIA_REPETIDA_MIN = 30      # a mesma origem copiada de novo em até 30 min é a mesma cópia
ORCAMENTO_IA_PADRAO_BRL = 100.0   # sugestão (out/2026 custou ~R$ 67); dados/operacao_config.json: orcamento_ia_mes_brl

FAIXAS_T1 = (("ate5", 5, "Até 5 min"), ("ate15", 15, "5 a 15 min"), ("ate60", 60, "15 min a 1 h"),
             ("ate240", 240, "1 a 4 h"), ("mais240", None, "Mais de 4 h"), ("sem", None, "Sem resposta"))
FAIXAS_CHEGADA = (("08-10", 8, 10, "8h às 10h"), ("10-12", 10, 12, "10h às 12h"), ("12-14", 12, 14, "12h às 14h"),
                  ("14-16", 14, 16, "14h às 16h"), ("16-18", 16, 18, "16h às 18h"), ("fechada", None, None, "Loja fechada"))
FAIXAS_PRECO = (("ate15", 15000, "Até R$ 15 mil"), ("15-25", 25000, "R$ 15 a 25 mil"), ("25-40", 40000, "R$ 25 a 40 mil"),
                ("40-60", 60000, "R$ 40 a 60 mil"), ("mais60", None, "Mais de R$ 60 mil"))
FAIXAS_ENTRADA = (("ate3", 3000, "Até R$ 3 mil"), ("3-6", 6000, "R$ 3 a 6 mil"), ("6-10", 10000, "R$ 6 a 10 mil"),
                  ("mais10", None, "Mais de R$ 10 mil"), ("sem_info", None, "Entrada não dita"))
OBJECOES = {"PRECO": "Achou caro", "ENTRADA": "Falta entrada", "PARCELA": "Parcela alta",
            "CREDITO": "Medo de o crédito não passar", "TROCA": "Avaliação da moto dele", "FRETE": "Distância ou entrega",
            "CONFIANCA": "Desconfiança (golpe, documentos)", "PRAZO_DECISAO": "Vai pensar ou falar com alguém",
            "OUTRA": "Outra"}

# Motivo de perda com código (campo `motivo` do registro "perdido" em retomadas.json; "fin_negado" já é crédito negado)
MOTIVOS_PERDA = {"preco": "Achou caro", "outra_loja": "Comprou em outra loja", "credito_negado": "Crédito negado",
                 "sem_resposta": "Parou de responder", "desistiu": "Desistiu de comprar", "outro": "Outro motivo"}
# Volta por motivo: o que fazer e quando (dias contados do registro da perda)
VOLTAS = {
    "preco": {"acao": "avisar_mais_barata", "ate": 180,
              "texto": "Avisar quando entrar moto do mesmo modelo mais barata, ou uma que caiba no valor que ele disse "
                       "(até 180 dias depois)"},
    "outra_loja": {"acao": "nao_chamar", "texto": "Não chamar: só volta se ele escrever"},
    "credito_negado": {"acao": "tentar_credito", "de": 30, "ate": 45,
                       "texto": "Chamar de 30 a 45 dias depois para tentar outro banco ou mais entrada"},
    "sem_resposta": {"acao": "ultima_tentativa", "de": 30, "ate": 60,
                     "texto": "Uma última mensagem de 30 a 60 dias depois, com novidade do estoque"},
    "desistiu": {"acao": "perguntar_de_novo", "de": 60, "ate": 120,
                 "texto": "Perguntar de novo de 60 a 120 dias depois se ainda pensa em moto"},
    "outro": {"acao": "sem_volta", "texto": "Sem volta automática"},
}
GARGALO_PARA_MOTIVO = {"PRECO_ALTO": "preco", "SEM_ENTRADA": "preco", "COND_PAGTO": "preco",
                       "FIN_REPROVADO": "credito_negado", "COMPROU_OUTRO_LUGAR": "outra_loja",
                       "SEM_RESPOSTA_LEAD": "sem_resposta", "SEM_INTERESSE": "desistiu", "APENAS_CONSULTA": "desistiu"}
ENCERRA = frozenset({"perdido", "comprou", "pos_venda"})   # resultados da retomada que tiram da fila
# Origens da mensagem copiada: as que o servidor aceita (servidor.ORIGENS_MENSAGEM; um teste confere) e as duas do
# contrato antigo desta frente (sugerida, retomada), que ainda têm nome se aparecerem
ORIGENS_COPIA = {"ia": "Mensagem sugerida da IA", "pos_venda": "Mensagem de pós-venda",
                 "chegou": "Aviso de moto que chegou", "dossie": "Dossiê da moto", "baixa_preco": "Aviso de baixa de preço",
                 "recontato": "Mensagem de recontato", "sem_anuncio": "Moto sem anúncio", "objecao": "Resposta a objeção",
                 "modelo": "Modelo de mensagem", "outra": "Outras",
                 "sugerida": "Mensagem sugerida da IA", "retomada": "Mensagem de retomada"}
COPIAS_POR_CONVERSA = 50
RE_ORIGEM = re.compile(r"^[a-z_]{1,20}$")
GRUPOS_FILA = ("quentes", "followups", "plantao", "match")
PRIORIDADE_ORDEM = {"alta": 0, "media": 1}

# Bancos: chave sem acento, maiúscula e sem "BANCO"/"FINANCEIRA" → nome na tela
BANCOS = {"BV": "BV", "PAN": "PAN", "C6": "C6", "OMNI": "Omni", "SANTANDER": "Santander", "ITAU": "Itaú",
          "BRADESCO": "Bradesco", "CAIXA": "Caixa", "SAFRA": "Safra", "SICOOB": "Sicoob", "SICREDI": "Sicredi",
          "DAYCOVAL": "Daycoval", "HONDA": "Banco Honda", "YAMAHA": "Banco Yamaha", "PORTO SEGURO": "Porto Seguro",
          "DO BRASIL": "Banco do Brasil", "BRASIL": "Banco do Brasil", "BB": "Banco do Brasil", "AYMORE": "Aymoré",
          "MAGAZINE LUIZA": "Magazine Luiza", "BANRISUL": "Banrisul", "INTER": "Inter", "NUBANK": "Nubank"}
VARIOS_BANCOS = "Mais de um banco"
SEM_BANCO = "Banco não citado"
OUTROS_BANCOS = "Outros bancos"
BANCOS_NA_TABELA = 8
MINIMO_NOME_BANCO = 3   # nome fora da lista de bancos só aparece com 3 conversas ou mais (texto livre da IA)


# ── utilidades ───────────────────────────────────────────────────────────────────────────────────────────────────

def _dt(valor):
    return gamificacao._dt(valor)


def _dia(valor):
    try:
        return date.fromisoformat(str(valor or "")[:10])
    except ValueError:
        return None


def _iso_min(d):
    return d.strftime("%Y-%m-%dT%H:%M")


def _dic(valor):
    return valor if isinstance(valor, dict) else {}


def _numero(valor):
    return valor if isinstance(valor, (int, float)) and not isinstance(valor, bool) and math.isfinite(valor) else None


def _chave(texto):
    """Chave de modelo como o modeloKey do painel: só letras e números, maiúsculas ('CG 160' → 'CG160')."""
    if not texto or texto == "N/I":
        return ""
    return re.sub(r"[^A-Z0-9]", "", str(texto).upper())


def wilson(sim, n, z=1.96):
    """Faixa provável da taxa (95%): [mínimo, máximo]. Com poucos casos é larga; sem casos, None."""
    if not n:
        return None
    p = sim / n
    c, d = p + z * z / (2 * n), 1 + z * z / n
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round(max(0.0, (c - m) / d), 3), round(min(1.0, (c + m) / d), 3)]


def taxa(sim, n, minimo):
    """{n, sim, taxa, faixa_provavel, pouca_amostra}: a taxa sai sempre que há casos, marcada quando são poucos."""
    return {"n": n, "sim": sim, "taxa": round(sim / n, 3) if n else None, "faixa_provavel": wilson(sim, n),
            "pouca_amostra": n < minimo}


def comparar(a, b):
    """Quantas vezes a taxa `a` é a `b` e se a diferença é confiável (as faixas de 95% não se encostam)."""
    ta, tb = a.get("taxa"), b.get("taxa")
    vezes = round(ta / tb, 1) if ta is not None and tb else None
    fa, fb = a.get("faixa_provavel"), b.get("faixa_provavel")
    confiavel = bool(fa and fb and vezes and (fa[0] > fb[1] or fb[0] > fa[1]))
    return {"vezes": vezes, "confiavel": confiavel}


def _linha(chave, rotulo, sim, n, minimo, **extra):
    t = taxa(sim, n, minimo)
    return {"faixa": chave, "rotulo": rotulo, "leads": n, "vendas": sim, "taxa": t["taxa"],
            "faixa_provavel": t["faixa_provavel"], "pouca_amostra": t["pouca_amostra"], **extra}


def _br(d):
    return d.strftime("%d/%m/%Y") if d else "—"


# ── venda confirmada: uma regra só ───────────────────────────────────────────────────────────────────────────────

def venda_confirmada(c, vendas):
    """Dia da venda ('AAAA-MM-DD'; '' se confirmada sem data) ou None. Vale o registro do time (dados/vendas.json:
    confirmada conta, negada anula); sem ele, a ligação com o RevendaMais com certeza (certo, forte ou revisado)."""
    v = _dic(vendas).get(c.get("id"))
    if isinstance(v, dict) and v.get("status") in ("confirmada", "negada"):
        if v["status"] == "negada":
            return None
        return str(v.get("data") or v.get("em") or "")[:10]
    rm = c.get("venda_rm")
    if isinstance(rm, dict) and vendas_rm.conta_como_venda(rm):
        return str(rm.get("data") or "")[:10]
    return None


def _dono(c, ajustes):
    """Quem atende o lead: o responsável transferido pelo gerente ou o vendedor principal (a regra da carteira)."""
    campos = _dic(_dic(_dic(ajustes).get(c.get("id"))).get("campos"))
    return campos.get("responsavel") or c.get("vendedor_principal")


# ── 1. tempo da 1ª resposta × venda ──────────────────────────────────────────────────────────────────────────────

def fatos_de_chegada(conv):
    """{inbound, chegada}: o cliente escreveu primeiro (a loja não puxou a conversa) e a hora da 1ª mensagem dele.
    As mensagens do 01 vêm em ordem de horário (como lê o extract_first_contact_hour do 03)."""
    msgs = conv.get("mensagens") or []
    if not msgs:
        return {"inbound": False, "chegada": None}
    primeira_lead = next((m for m in msgs if m.get("is_lead")), None)
    return {"inbound": bool(msgs[0].get("is_lead")),
            "chegada": _dt(primeira_lead.get("criado_em")) if primeira_lead else None}


def janela_de_leads(hoje, inicio_vendas=None):
    """(de, até) dos leads medidos: desde a 1ª venda lida do RevendaMais (antes dela, venda não aparece e o lead
    pareceria não ter comprado) até 21 dias atrás (tempo de comprar)."""
    fim = hoje - timedelta(days=MATURACAO_DIAS)
    inicio = inicio_vendas if isinstance(inicio_vendas, date) else hoje - timedelta(days=JANELA_PADRAO_DIAS)
    return inicio, fim


def _faixa_t1(t1):
    t1 = _numero(t1)
    if t1 is None:
        return "sem"
    for chave, limite, _ in FAIXAS_T1:
        if limite is not None and t1 <= limite:
            return chave
    return "mais240"


def _faixa_chegada(quando, feriados=()):
    if not gamificacao.loja_aberta(quando, feriados):
        return "fechada"
    return next((chave for chave, ini, fim, _ in FAIXAS_CHEGADA if ini is not None and ini <= quando.hour < fim), "fechada")


def _eh_lead_de_compra(c):
    return c.get("tipo_negocio") in ("compra", "troca")


def curva_primeira_resposta(painel, fatos, vendas, inicio, fim, feriados=(), minimo=None):
    minimo = AMOSTRA_MINIMA["venda"] if minimo is None else minimo
    por_t1 = {k: [0, 0] for k, _, _ in FAIXAS_T1}
    por_chegada = {k: [0, 0, []] for k, _, _, _ in FAIXAS_CHEGADA}
    for c in painel:
        f = fatos.get(c.get("id")) or {}
        chegada = f.get("chegada")
        if not _eh_lead_de_compra(c) or not f.get("inbound") or not chegada or not inicio <= chegada.date() <= fim:
            continue
        vendeu = venda_confirmada(c, vendas) is not None
        t1 = _numero(c.get("tempo_1a_resposta_util"))
        linha = por_t1[_faixa_t1(t1)]
        linha[0] += 1
        linha[1] += vendeu
        ch = por_chegada[_faixa_chegada(chegada, feriados)]
        ch[0] += 1
        ch[1] += vendeu
        if t1 is not None:
            ch[2].append(t1)
    faixas = [_linha(k, rot, por_t1[k][1], por_t1[k][0], minimo) for k, _, rot in FAIXAS_T1]
    chegadas = [_linha(k, rot, por_chegada[k][1], por_chegada[k][0], minimo,
                       t1_mediana_min=round(statistics.median(por_chegada[k][2]), 1) if por_chegada[k][2] else None)
                for k, _, _, rot in FAIXAS_CHEGADA]
    leads, vendidos = sum(v[0] for v in por_t1.values()), sum(v[1] for v in por_t1.values())
    rapida, lenta = faixas[0], faixas[4]
    return {
        "como": (f"Leads de compra ou troca que escreveram primeiro, chegados de {_br(inicio)} a {_br(fim)} (o lead mais "
                 f"novo tem {MATURACAO_DIAS} dias, para dar tempo de comprar). Venda = confirmada pelo time no painel ou "
                 "ligada ao RevendaMais com certeza (telefone, nome ou revisada). Tempo contado só com a loja aberta, "
                 "até a 1ª resposta de uma pessoa (mensagem automática não conta). Horário = hora da 1ª mensagem do "
                 "cliente. Faixa provável: 95% de confiança; com menos de "
                 f"{minimo} leads na faixa, a taxa pode ser sorte."),
        "amostra_minima": minimo,
        "janela": {"de": inicio.isoformat(), "ate": fim.isoformat()},
        "total": {"leads": leads, "vendas": vendidos},
        "taxa_geral": round(vendidos / leads, 3) if leads else None,
        "faixas": faixas,
        "por_chegada": chegadas,
        "comparacao": {"de": rapida["faixa"], "para": lenta["faixa"],
                       **comparar(rapida, lenta)},
    }


# ── 2. objeções que viraram venda ────────────────────────────────────────────────────────────────────────────────

def _faixa_de(valor, faixas):
    valor = _numero(valor)
    if valor is None or valor <= 0:
        return None
    for chave, limite, _ in faixas:
        if limite is None or valor <= limite:
            return chave
    return None


def preco_de_referencia(estoque):
    """Função c → preço de referência do lead: o valor máximo que o cliente disse (criterios.orcamento_max) ou, sem
    ele, a mediana dos preços das motos do mesmo modelo no estoque e nas saídas recentes."""
    motos = [m for m in (_dic(estoque).get("itens") or []) + (_dic(estoque).get("saidas") or []) if isinstance(m, dict)]
    chaves = []
    for m in motos:
        preco = _numero(m.get("preco"))
        if preco is None and m.get("precos"):
            ultimo = m["precos"][-1]
            preco = _numero(ultimo[1]) if isinstance(ultimo, (list, tuple)) and len(ultimo) > 1 else None
        if preco and preco > 0:
            chaves.append((_chave(m.get("nome")), _chave(m.get("marca")), preco))
    guardado = {}

    def preco_de(c):
        orc = _numero(_dic(c.get("criterios")).get("orcamento_max"))
        if orc and orc > 0:
            return orc
        mk, marca = _chave(c.get("modelo")), _chave(c.get("marca") if c.get("marca") != "N/I" else None)
        if len(mk) < 3 or not re.search(r"[A-Z]", mk):
            return None
        if (mk, marca) not in guardado:
            precos = [p for nome, mm, p in chaves if mk in nome and (not marca or marca == mm)]
            guardado[(mk, marca)] = statistics.median(precos) if precos else None
        return guardado[(mk, marca)]
    return preco_de


def objecoes(painel, vendas, inicio, fim, preco_de=None, minimo=None, minimo_recorte=None, limite_recortes=12):
    minimo = AMOSTRA_MINIMA["venda"] if minimo is None else minimo
    minimo_recorte = AMOSTRA_MINIMA["recorte"] if minimo_recorte is None else minimo_recorte
    por = {}
    por_modelo, por_faixa = {}, {}
    sem_preco = 0
    for c in painel:
        obj = c.get("objecao")
        dia = _dia(c.get("primeira_msg_iso"))
        if obj not in OBJECOES or not _eh_lead_de_compra(c) or not dia or not inicio <= dia <= fim:
            continue
        vendeu = venda_confirmada(c, vendas) is not None
        ok = bool(c.get("objecao_ok"))
        s = por.setdefault(obj, {"leads": 0, "contornadas": 0, "vendas": 0, "vendas_contornadas": 0})
        s["leads"] += 1
        s["contornadas"] += ok
        s["vendas"] += vendeu
        s["vendas_contornadas"] += vendeu and ok
        modelo = c.get("modelo")
        if modelo and modelo != "N/I":
            m = por_modelo.setdefault((modelo, obj), [0, 0])
            m[0] += 1
            m[1] += vendeu
        faixa = _faixa_de(preco_de(c), FAIXAS_PRECO) if preco_de else None
        if faixa:
            f = por_faixa.setdefault((faixa, obj), [0, 0])
            f[0] += 1
            f[1] += vendeu
        else:
            sem_preco += 1
    itens = []
    for obj, s in sorted(por.items(), key=lambda x: (-x[1]["leads"], x[0])):
        t = taxa(s["vendas"], s["leads"], minimo)
        itens.append({"objecao": obj, "rotulo": OBJECOES[obj], **s,
                      "vendas_sem_contornar": s["vendas"] - s["vendas_contornadas"],
                      "taxa": t["taxa"], "faixa_provavel": t["faixa_provavel"], "pouca_amostra": t["pouca_amostra"],
                      "taxa_contornadas": round(s["vendas_contornadas"] / s["contornadas"], 3) if s["contornadas"] else None})

    def recortes(grupos, campo, rotulos=None):
        saida = []
        for (chave, obj), (n, v) in sorted(grupos.items(), key=lambda x: (-x[1][0], x[0])):
            if n < minimo_recorte:
                continue
            t = taxa(v, n, minimo)
            linha = {campo: chave, "objecao": obj, "rotulo": OBJECOES[obj], "leads": n, "vendas": v, "taxa": t["taxa"],
                     "faixa_provavel": t["faixa_provavel"], "pouca_amostra": t["pouca_amostra"]}
            if rotulos:
                linha["rotulo_faixa"] = rotulos[chave]
            saida.append(linha)
        return saida[:limite_recortes]
    return {
        "como": (f"Leads de compra ou troca com o 1º contato de {_br(inicio)} a {_br(fim)} em que a IA anotou a objeção "
                 "principal do cliente. \"Contornada\" = a IA viu o cliente seguir na negociação depois da resposta; "
                 "\"venda\" = venda confirmada (time ou RevendaMais com certeza), o que conta de verdade. Faixa de preço "
                 "pelo valor que o cliente disse que pode pagar ou, sem ele, pelo preço das motos do mesmo modelo no "
                 f"estoque. Recortes por modelo e por faixa só com {minimo_recorte} leads ou mais."),
        "amostra_minima": minimo,
        "minimo_recorte": minimo_recorte,
        "janela": {"de": inicio.isoformat(), "ate": fim.isoformat()},
        "total": {"leads": sum(s["leads"] for s in por.values()), "vendas": sum(s["vendas"] for s in por.values())},
        "itens": itens,
        "por_modelo": recortes(por_modelo, "modelo"),
        "por_faixa_preco": recortes(por_faixa, "faixa", {k: r for k, _, r in FAIXAS_PRECO}),
        "sem_preco": sem_preco,
    }


# ── 3. aprovação por financeira × entrada ───────────────────────────────────────────────────────────────────────

def _sem_acento(texto):
    return "".join(ch for ch in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(ch))


def normalizar_financeira(texto):
    """Nome do banco como a tela mostra: 'Banco PAN' e 'pan' → 'PAN'; 'BV Financeira' → 'BV'; vários → 'Mais de um
    banco'; vazio → None."""
    if not isinstance(texto, str) or not texto.strip():
        return None
    limpo = re.sub(r"\s+", " ", _sem_acento(texto).upper()).strip()
    if re.search(r",|/|;|\+|\bE\b", limpo):
        return VARIOS_BANCOS
    if limpo in BANCOS:
        return BANCOS[limpo]
    chave = re.sub(r"\b(BANCO|BANK|FINANCEIRA|FINANCIAMENTOS?|S\.?A\.?|S/A)\b", " ", limpo)
    chave = re.sub(r"\s+", " ", chave).strip()
    if chave in BANCOS:
        return BANCOS[chave]
    original = re.sub(r"\s+", " ", texto).strip()
    return original[:30].title() if original.isupper() or original.islower() else original[:30]


def _faixa_entrada(c):
    return _faixa_de(_dic(c.get("criterios")).get("entrada"), FAIXAS_ENTRADA[:4]) or "sem_info"


def financeiras(painel, minimo=None):
    minimo = AMOSTRA_MINIMA["aprovacao"] if minimo is None else minimo
    por_banco, por_entrada, cruzado = {}, {}, {}
    for c in painel:
        if not c.get("fin_tentou"):
            continue
        banco = normalizar_financeira(c.get("financeira")) or SEM_BANCO
        faixa = _faixa_entrada(c)
        aprovado = c.get("fin_aprovado")
        for grupo, chave in ((por_banco, banco), (por_entrada, faixa), (cruzado, (banco, faixa))):
            s = grupo.setdefault(chave, [0, 0, 0])   # decididos, aprovados, pendentes
            if aprovado is True or aprovado is False:
                s[0] += 1
                s[1] += aprovado is True
            else:
                s[2] += 1
    # Nome que não é de banco conhecido e aparece em poucas conversas (texto livre da IA) vai para "Outros bancos"
    conhecidos = set(BANCOS.values())
    nomeados = [b for b, s in sorted(por_banco.items(), key=lambda x: (-(x[1][0] + x[1][2]), x[0]))
                if b not in (SEM_BANCO, VARIOS_BANCOS) and (b in conhecidos or s[0] + s[2] >= MINIMO_NOME_BANCO)]
    na_tabela = set(nomeados[:BANCOS_NA_TABELA]) | {SEM_BANCO, VARIOS_BANCOS}

    def linha(s, **campos):
        t = taxa(s[1], s[0], minimo)
        return {**campos, "decididos": s[0], "aprovados": s[1], "pendentes": s[2], "taxa": t["taxa"],
                "faixa_provavel": t["faixa_provavel"], "pouca_amostra": t["pouca_amostra"]}
    itens, outros = [], [0, 0, 0]
    for banco, s in sorted(por_banco.items(), key=lambda x: (-(x[1][0] + x[1][2]), x[0])):
        if banco in na_tabela:
            itens.append(linha(s, financeira=banco))
        else:
            outros = [a + b for a, b in zip(outros, s)]
    if any(outros):
        itens.append(linha(outros, financeira=OUTROS_BANCOS))
    rotulos = {k: r for k, _, r in FAIXAS_ENTRADA}
    entradas = [linha(por_entrada[k], faixa=k, rotulo=rotulos[k]) for k, _, _ in FAIXAS_ENTRADA if k in por_entrada]
    cruz = [linha(s, financeira=b, faixa=f, rotulo=rotulos[f]) for (b, f), s in sorted(cruzado.items())
            if b in na_tabela]
    total = [sum(s[i] for s in por_banco.values()) for i in range(3)]
    return {
        "como": ("Conversas de toda a base do painel em que o cliente tentou financiar. Aprovação = aprovados ÷ (aprovados "
                 "+ negados), pelo que a conversa mostra; em análise fica de fora da conta e aparece em \"pendentes\". Banco "
                 "= o citado na análise de crédito (a IA lê da conversa; nome fora da lista de bancos citado em menos de "
                 f"{MINIMO_NOME_BANCO} conversas entra em \"Outros bancos\"); entrada = o valor que o cliente disse ter, sem "
                 f"contar moto na troca. Com menos de {minimo} créditos decididos, a taxa pode ser sorte."),
        "amostra_minima": minimo,
        "total": {"decididos": total[0], "aprovados": total[1], "pendentes": total[2]},
        "itens": itens,
        "por_entrada": entradas,
        "cruzado": cruz,
    }


# ── 4. motivo de perda com código e volta por motivo ────────────────────────────────────────────────────────────

def motivo_da_perda(registro, conversa):
    """(código, fonte) da perda registrada, ou None se o registro não é perda. Fonte 'registro': o vendedor escolheu
    o motivo (ou registrou financiamento negado); 'ia': registro sem motivo, vale o gargalo da IA (só na contagem)."""
    resultado = _dic(registro).get("resultado")
    if resultado == "fin_negado":
        return ("credito_negado", "registro")
    if resultado != "perdido":
        return None
    if registro.get("motivo") in MOTIVOS_PERDA:
        return (registro["motivo"], "registro")
    return (GARGALO_PARA_MOTIVO.get(_dic(conversa).get("gargalo_cod"), "outro"), "ia")


def _preco_no_dia(moto, dia):
    """Preço da moto no dia (histórico `precos` [[dia, preço]]), ou None se ela não estava no estoque nesse dia."""
    desde, saiu = _dia(moto.get("desde")), _dia(moto.get("saiu_em"))
    if desde is None or desde > dia or (saiu is not None and saiu < dia):
        return None
    preco = None
    for item in moto.get("precos") or []:
        if isinstance(item, (list, tuple)) and len(item) > 1 and _dia(item[0]) and _dia(item[0]) <= dia:
            preco = _numero(item[1])
    return preco if preco is not None else _numero(moto.get("preco"))


def _moto_resumida(m):
    return {k: m.get(k) for k in ("nome", "preco", "slug", "codigo", "url") if m.get(k) not in (None, "")}


def _mais_barata(c, perdido_em, estoque, categoria_de=None):
    """(moto, por) para quem perdeu por preço: a moto do mesmo modelo hoje no estoque mais barata que a mais barata
    do mesmo modelo no dia da perda; sem referência daquele dia, uma que entrou depois da perda, do mesmo modelo ou da
    mesma categoria, cabendo no valor que o cliente disse (orcamento_max). (None, 'esperando') ou (None, 'sem_referencia')."""
    est = _dic(estoque)
    itens = [m for m in est.get("itens") or [] if isinstance(m, dict) and _numero(m.get("preco"))]
    todos = itens + [m for m in est.get("saidas") or [] if isinstance(m, dict)]
    mk = _chave(c.get("modelo"))
    marca = _chave(c.get("marca") if c.get("marca") != "N/I" else None)
    valido = len(mk) >= 3 and bool(re.search(r"[A-Z]", mk))

    def serve(m):
        return valido and mk in _chave(m.get("nome")) and (not marca or marca == _chave(m.get("marca")))
    referencias = [p for m in todos if serve(m) and (p := _preco_no_dia(m, perdido_em))]
    if referencias:
        ref = min(referencias)
        baratas = sorted((m for m in itens if serve(m) and m["preco"] < ref), key=lambda m: m["preco"])
        return (baratas[0], "mais_barata") if baratas else (None, "esperando")
    orc = _numero(_dic(c.get("criterios")).get("orcamento_max"))
    if not orc:
        return (None, "sem_referencia")
    categoria = c.get("categoria")
    tem_categoria = categoria_de is not None and categoria not in (None, "", "N/I", "Não identificada")
    novas = sorted((m for m in itens if (_dia(m.get("desde")) or date.min) > perdido_em and m["preco"] <= orc
                    and (serve(m) or (tem_categoria and categoria_de(m.get("nome") or "") == categoria))),
                   key=lambda m: m["preco"])
    return (novas[0], "orcamento") if novas else (None, "esperando")


def perdas_e_voltas(painel, retomadas, vendas, ajustes, estoque, hoje, categoria_de=None):
    por_id = {c.get("id"): c for c in painel}
    contagem = {k: {"registro": 0, "ia": 0} for k in MOTIVOS_PERDA}
    voltas, total, sozinhos, esperando, sem_ref = [], 0, 0, 0, 0
    for cid, lista in _dic(retomadas).items():
        if not isinstance(lista, list) or not lista:
            continue
        registros = sorted((r for r in lista if isinstance(r, dict)), key=lambda r: str(r.get("em") or ""))
        if not registros:
            continue
        ultimo = registros[-1]
        c = por_id.get(cid) or {}
        motivo = motivo_da_perda(ultimo, c)
        if not motivo:
            continue
        codigo, fonte = motivo
        total += 1
        contagem[codigo][fonte] += 1
        perdido_em = _dia(ultimo.get("em"))
        if not c or not perdido_em:
            continue
        if str(c.get("ult_msg_cliente_iso") or "") > str(ultimo.get("em") or ""):
            sozinhos += 1          # o cliente escreveu depois da perda: a conversa voltou sozinha
            continue
        venda = venda_confirmada(c, vendas)
        if venda is not None and (not venda or _dia(venda) is None or _dia(venda) >= perdido_em):
            continue
        if fonte == "ia":
            continue   # sem o motivo escolhido não há volta: o palpite da IA pode ser de quem comprou em outra loja
        regra = VOLTAS[codigo]
        dias = (hoje - perdido_em).days
        item = {"id": cid, "motivo": codigo, "fonte": fonte, "acao": regra["acao"], "perdido_em": perdido_em.isoformat(),
                "dias": dias, "vendedor": _dono(c, ajustes)}
        if codigo == "preco" and dias <= regra["ate"]:
            moto, por = _mais_barata(c, perdido_em, estoque, categoria_de)
            if moto:
                voltas.append({**item, "moto": _moto_resumida(moto), "por": por})
            elif por == "esperando":
                esperando += 1
            else:
                sem_ref += 1
        elif "de" in regra and regra["de"] <= dias <= regra["ate"]:
            voltas.append(item)
    voltas.sort(key=lambda v: (list(MOTIVOS_PERDA).index(v["motivo"]), -v["dias"], v["id"]))
    return {
        "como": ("Perdas registradas pelo time na retomada (\"Sem interesse / comprou em outro lugar\" e \"Financiamento "
                 "negado\"), pelo último registro de cada cliente. Motivo: o que o vendedor escolheu no registro; registro "
                 "antigo, sem motivo, usa o motivo que a IA viu na conversa (fonte \"ia\") só na contagem, sem volta. "
                 "Cliente que escreveu depois da perda conta em \"voltaram sozinhos\" e não entra na volta. Preço: até "
                 "180 dias da perda, compara com a moto do mesmo modelo mais barata no dia da perda, pelo histórico de "
                 "preços do estoque."),
        "codigos": [{"codigo": k, "rotulo": MOTIVOS_PERDA[k], "acao": VOLTAS[k]["acao"], "volta": VOLTAS[k]["texto"],
                     **{p: VOLTAS[k][p] for p in ("de", "ate") if p in VOLTAS[k]}}
                    for k in MOTIVOS_PERDA],
        "total": total,
        "contagem": [{"codigo": k, "rotulo": MOTIVOS_PERDA[k], **contagem[k]} for k in MOTIVOS_PERDA],
        "voltaram_sozinhos": sozinhos,
        "esperando_moto": esperando,
        "sem_referencia": sem_ref,
        "voltas": voltas,
    }


# ── 5. mensagem sugerida copiada × cliente respondeu ────────────────────────────────────────────────────────────

def _origem(valor):
    return valor if isinstance(valor, str) and RE_ORIGEM.match(valor) else "outra"


def copias_por_conversa(linhas, limite=COPIAS_POR_CONVERSA):
    """As linhas de dados/mensagens_copiadas.jsonl (uma por cópia, como o servidor grava: {em, id, por, vendedor, origem,
    modelo, tela, ultima_msg_iso, msgs_lead, ultimo_autor}) agrupadas por conversa: {chat_id: [{em, por, origem,
    ultima_msg_iso}]}, as `limite` últimas de cada uma. Linha sem id ou sem hora fica de fora."""
    saida = {}
    for linha in linhas or []:
        if not isinstance(linha, dict) or not isinstance(linha.get("id"), str) or not linha.get("em"):
            continue
        saida.setdefault(linha["id"], []).append({k: linha.get(k) for k in ("em", "por", "origem", "ultima_msg_iso")})
    return {cid: lista[-limite:] for cid, lista in saida.items()}


def mensagens_copiadas(copias, mensagens_de, base_ate_de, referencia=None, minimo=None):
    """`copias`: as cópias por conversa (copias_por_conversa: {chat_id: [{em, por, origem, ultima_msg_iso}]}); `mensagens_de(id)`:
    as mensagens do 01 da conversa (None = fora do painel); `base_ate_de(id)`: até quando a base daquela conversa vai
    (ChatGuru ou SellFlux). Cópia sem 48 h de base depois e sem resposta ainda fica "aguardando", fora da conta."""
    minimo = AMOSTRA_MINIMA["resposta"] if minimo is None else minimo
    tot = {"copias": 0, "medidas": 0, "aguardando": 0, "enviadas": 0, "responderam": 0}
    por_origem = {}
    for cid, lista in _dic(copias).items():
        if not isinstance(lista, list):
            continue
        msgs = mensagens_de(cid)
        if msgs is None:
            continue
        eventos = sorted((t, _origem(r.get("origem"))) for r in lista if isinstance(r, dict) and (t := _dt(r.get("em"))))
        mantidos, ultima = [], {}
        for t, origem in eventos:
            if origem in ultima and t - ultima[origem] <= timedelta(minutes=COPIA_REPETIDA_MIN):
                continue
            ultima[origem] = t
            mantidos.append((t, origem))
        if not mantidos:
            continue
        horarios = [(t, bool(m.get("is_lead")), m.get("status")) for m in msgs if isinstance(m, dict)
                    and (t := _dt(m.get("criado_em")))]
        base = base_ate_de(cid)
        for t, origem in mantidos:
            o = por_origem.setdefault(origem, {"medidas": 0, "responderam": 0, "aguardando": 0})
            tot["copias"] += 1
            limite = t + timedelta(hours=JANELA_RESPOSTA_H)
            respondeu = any(lead and t < h <= limite for h, lead, _ in horarios)
            if not respondeu and (base is None or base < limite):
                tot["aguardando"] += 1
                o["aguardando"] += 1
                continue
            tot["medidas"] += 1
            o["medidas"] += 1
            tot["enviadas"] += any(not lead and st != "Erro" and t - timedelta(minutes=2) <= h <= t + timedelta(minutes=JANELA_ENVIO_MIN)
                                   for h, lead, st in horarios)
            tot["responderam"] += respondeu
            o["responderam"] += respondeu
    t = taxa(tot["responderam"], tot["medidas"], minimo)
    origens = []
    for origem, o in sorted(por_origem.items(), key=lambda x: (-x[1]["medidas"], x[0])):
        to = taxa(o["responderam"], o["medidas"], minimo)
        origens.append({"origem": origem, "rotulo": ORIGENS_COPIA.get(origem, origem), **o, "taxa": to["taxa"],
                        "faixa_provavel": to["faixa_provavel"], "pouca_amostra": to["pouca_amostra"]})
    ref = _numero(referencia)
    return {
        "como": ("Cada vez que alguém copia uma mensagem pronta no painel (botão Copiar), o servidor anota a conversa e a "
                 f"hora. Respondeu = o cliente escreveu em até {JANELA_RESPOSTA_H} h depois da cópia; enviou = saiu "
                 f"mensagem do vendedor até {JANELA_ENVIO_MIN} min depois. Cópia repetida em {COPIA_REPETIDA_MIN} min conta "
                 f"uma vez. Sem {JANELA_RESPOSTA_H} h de base depois da cópia, fica em \"aguardando\". A referência é a "
                 "resposta de todos os follow-ups medidos."),
        "amostra_minima": minimo,
        **tot,
        "taxa": t["taxa"], "faixa_provavel": t["faixa_provavel"], "pouca_amostra": t["pouca_amostra"],
        "por_origem": origens,
        "referencia": {"taxa": round(ref, 3), "rotulo": f"Média dos follow-ups ({JANELA_RESPOSTA_H} h)"} if ref is not None else None,
    }


# ── 6. custo da IA por venda confirmada ─────────────────────────────────────────────────────────────────────────

def custo_ia(custos, vendas_dias, vendas_loja_dias, agora, orcamento=None, meses_historico=3):
    """`custos`: [(em_iso, estimativa de custos_ia.estimar)]; `vendas_dias`: dias das vendas confirmadas com conversa;
    `vendas_loja_dias`: dias de todas as vendas do RevendaMais (salão incluído); `orcamento`: R$ por mês ou None."""
    mes = agora.strftime("%Y-%m")
    por_mes = {}
    for em, est in custos or []:
        m = str(em or "")[:7]
        if not re.match(r"^\d{4}-\d{2}$", m):
            continue
        s = por_mes.setdefault(m, {"registros": 0, "sem_custo": 0, "brl_min": 0.0, "brl_max": 0.0})
        s["registros"] += 1
        est = _dic(est)
        if _numero(est.get("brl_min")) is not None and _numero(est.get("brl_max")) is not None:
            s["brl_min"] += est["brl_min"]
            s["brl_max"] += est["brl_max"]
        elif est.get("estado") == "indisponivel":
            s["sem_custo"] += 1
    vendas_mes, loja_mes = {}, {}
    for dias, alvo in ((vendas_dias, vendas_mes), (vendas_loja_dias, loja_mes)):
        for d in dias or []:
            m = str(d or "")[:7]
            alvo[m] = alvo.get(m, 0) + 1

    def resumo(m):
        s = por_mes.get(m) or {"registros": 0, "sem_custo": 0, "brl_min": 0.0, "brl_max": 0.0}
        n = vendas_mes.get(m, 0)
        return {"mes": m, "brl_min": round(s["brl_min"], 2), "brl_max": round(s["brl_max"], 2), "registros": s["registros"],
                "sem_custo": s["sem_custo"], "vendas": n, "vendas_loja": loja_mes.get(m, 0),
                "por_venda_min": round(s["brl_min"] / n, 2) if n else None,
                "por_venda_max": round(s["brl_max"] / n, 2) if n else None}
    atual = resumo(mes)
    dias_mes = calendar.monthrange(agora.year, agora.month)[1]
    projecao = round(atual["brl_max"] / agora.day * dias_mes, 2)
    orc = _numero(orcamento)
    orc = orc if orc and orc > 0 else None
    aviso = None
    if orc is not None:
        aviso = "passou" if atual["brl_max"] >= orc else "vai_passar" if projecao >= orc else None
    meses = sorted({m for m in por_mes if m <= mes} | {mes})[-meses_historico:]
    return {
        "como": ("Soma das estimativas de cada chamada da IA registrada no mês (classificação e áudio), pela tabela de "
                 "preços do Google e o câmbio de referência do Histórico da IA: não é a fatura. Vendas confirmadas pela "
                 "data da venda, só as ligadas a uma conversa (time ou RevendaMais com certeza); \"vendas da loja\" conta "
                 "todas as do RevendaMais, salão incluído. Projeção = gasto até hoje ÷ dias corridos × dias do mês."),
        **atual,
        "orcamento_brl": orc,
        "gasto_pct": round(atual["brl_max"] / orc, 3) if orc else None,
        "projecao_brl": projecao,
        "aviso": aviso,
        "meses": [resumo(m) for m in meses],
    }


# ── 7. resumo das 8h: os 10 primeiros da Fila de hoje ───────────────────────────────────────────────────────────

def _retomada_ativa(c, retomadas):
    """O último registro de retomada (de qualquer pessoa), enquanto o cliente não escreveu depois dele."""
    lista = [r for r in (_dic(retomadas).get(c.get("id")) or []) if isinstance(r, dict)]
    if not lista:
        return None
    r = max(lista, key=lambda r: str(r.get("em") or ""))
    return None if str(c.get("ult_msg_cliente_iso") or "") > str(r.get("em") or "") else r


def _fechado(c, vendas):
    v = _dic(vendas).get(c.get("id"))
    negada = isinstance(v, dict) and v.get("status") == "negada"
    if venda_confirmada(c, vendas) is not None:
        return True
    rm = c.get("compra_rm")
    if not negada and isinstance(rm, dict) and not rm.get("pos_venda"):
        return True
    return (c.get("funil") == "fechamento" and _dic(c.get("validade_ia")).get("estado") != "desatualizada"
            and not negada)


def _fora_do_horario(c):
    """Como o foraDoHorario do painel: pela hora e o dia do 1º contato, com o horário da loja editado na tela
    (gamificacao.faixa_do_dia: a versão que valia no dia, como no jogo e no 01). None sem a informação."""
    h, d = c.get("hora_contato"), c.get("dia_semana")
    if h is None or d is None:
        return None
    dia = _dia_do_contato(c)
    faixa = gamificacao.faixa_do_dia(dia) if dia else gamificacao.HORARIO_PADRAO.get(d)
    return not faixa or not faixa[0] <= h < faixa[1]


def _dia_do_contato(c):
    """A data do 1º contato do cliente: o dia da semana dele (dia_semana) a partir da 1ª mensagem da conversa
    (primeira_msg_iso; quase sempre a do próprio cliente). None sem a data."""
    base, d = _dia(c.get("primeira_msg_iso")), c.get("dia_semana")
    if base is None or not isinstance(d, int) or isinstance(d, bool):
        return None
    return base + timedelta(days=(d - base.weekday()) % 7)


def _duracao(minutos):
    if minutos < 60:
        return f"{max(1, round(minutos))} min"
    if minutos < 2880:
        return f"{round(minutos / 60)} h"
    return f"{round(minutos / 1440)} dias"


def _cadencia(c, ativa, agora):
    hoje = agora.date()
    if ativa and ativa.get("resultado") not in ENCERRA and _dia(ativa.get("proximo_em")) and _dia(ativa["proximo_em"]) <= hoje:
        dia = _dia(ativa["proximo_em"])
        atraso = (hoje - dia).days
        return {"estado": "vencido" if atraso >= 1 else "hoje", "retorno": True,
                "desde": datetime(dia.year, dia.month, dia.day),
                "texto": f"Retorno combinado atrasado {atraso} dia(s)" if atraso >= 1 else "Retorno combinado para hoje"}
    if c.get("envio_falhou_iso"):
        return {"estado": "falhou", "desde": _dt(c["envio_falhou_iso"])}
    if c.get("ultimo_autor") == "lead" or not c.get("ult_msg_vendedor_iso"):
        return {"estado": "responder", "desde": _dt(c.get("ult_msg_cliente_iso") or c.get("ultima_msg_iso"))}
    toques = max(1, int(_numero(c.get("toques_apos_cliente")) or 0))
    if toques > len(CADENCIA_INTERVALO_DIAS):
        return {"estado": "encerrada", "desde": _dt(c.get("ultima_msg_iso"))}
    ult = _dt(c.get("ult_msg_vendedor_iso"))
    if not ult:
        return {"estado": "futuro", "desde": None}
    vence = ult + timedelta(days=CADENCIA_INTERVALO_DIAS[toques - 1])
    dias = (agora - vence).total_seconds() / 86400
    if dias >= 1:
        return {"estado": "vencido", "desde": vence, "texto": f"{toques}º follow-up atrasado {math.floor(dias)} dia(s)"}
    if dias >= 0:
        return {"estado": "hoje", "desde": vence, "texto": f"{toques}º follow-up: fazer hoje"}
    return {"estado": "futuro", "desde": None}


def _motos_do_lead(c, itens):
    mk = _chave(c.get("modelo"))
    if len(mk) < 3 or not re.search(r"[A-Z]", mk):
        return []
    marca = _chave(c.get("marca") if c.get("marca") != "N/I" else None)
    return [m for m in itens if mk in _chave(m.get("nome")) and (not marca or marca == _chave(m.get("marca")))]


def fila_de_hoje(painel, retomadas, vendas, ajustes, estoque, agora):
    """A Fila de hoje do painel (calcularTarefasFilaDia, operacao.js), refeita aqui com as mesmas regras: prioridade
    alta ou média (ou retorno combinado que chegou), parada há até 7 dias, sem venda e sem retomada que tire da fila;
    grupos na ordem cliente esperando em horário → follow-up de hoje ou atrasado → escreveu com a loja fechada → chegou
    a moto que ele pediu. Dentro do grupo: alta antes de média e quem espera há mais tempo primeiro. Retomada vale a de
    qualquer pessoa (no painel, a de quem está logado)."""
    hoje = agora.date()
    est = _dic(estoque)
    itens_estoque = [m for m in est.get("itens") or [] if isinstance(m, dict)]
    dia_estoque = _dia(est.get("lido_em")) or hoje
    saida = []
    for c in painel:
        if _fechado(c, vendas):
            continue
        ativa = _retomada_ativa(c, retomadas)
        if ativa and (ativa.get("resultado") in ENCERRA or not ativa.get("proximo_em")
                      or str(ativa.get("proximo_em")) > hoje.isoformat()):
            continue   # retomado: o resultado encerra ou o próximo contato ainda não chegou
        cad = _cadencia(c, ativa, agora)
        desde = cad.get("desde")
        dias = max(0, math.floor((agora - desde).total_seconds() / 86400)) if desde else 0
        if not cad.get("retorno") and dias > JANELA_FILA_DIAS:
            continue
        prioridade = _dic(_dic(_dic(ajustes).get(c.get("id"))).get("campos")).get("prioridade") or c.get("prioridade")
        tem_prio = bool(cad.get("retorno")) or prioridade in PRIORIDADE_ORDEM
        fin_reprovado = c.get("gargalo_cod") == "FIN_REPROVADO"
        fora = _fora_do_horario(c)
        espera = _duracao((agora - desde).total_seconds() / 60) if desde and desde <= agora else None
        grupo = motivo = None
        if c.get("ultimo_autor") == "lead" and not fin_reprovado and tem_prio:
            grupo = "plantao" if fora else "quentes"
            motivo = (f"Escreveu com a loja fechada, há {espera}" if fora else f"Esperando resposta há {espera}") if espera \
                else ("Escreveu com a loja fechada" if fora else "Esperando resposta")
        elif cad["estado"] in ("vencido", "hoje") and tem_prio:
            grupo, motivo = "followups", cad.get("texto")
        else:
            parado = (hoje - (_dia(c.get("ultima_msg_iso")) or hoje)).days
            motos = _motos_do_lead(c, itens_estoque)
            pode_avisar = (c.get("tipo_negocio") not in ("venda_para_loja", "consignacao")
                           and c.get("gargalo_cod") not in ("COMPROU_OUTRO_LUGAR", "SEM_INTERESSE") and parado <= 120)
            chegou = [m for m in motos if m.get("desde") and not m.get("desde_inicio") and _dia(m["desde"])
                      and (dia_estoque - _dia(m["desde"])).days <= 7]
            if pode_avisar and chegou:
                grupo, motivo = "match", "Chegou a moto que ele pediu"
            elif c.get("gargalo_cod") == "SEM_ESTOQUE" and motos:
                grupo, motivo = "match", "Perdeu por falta e a moto chegou"
        if grupo:
            saida.append({"id": c.get("id"), "grupo": grupo, "motivo": motivo,
                          "prioridade": prioridade if prioridade in PRIORIDADE_ORDEM else None,
                          "vendedor": _dono(c, ajustes), "_desde": desde or agora})
    saida.sort(key=lambda i: (GRUPOS_FILA.index(i["grupo"]), PRIORIDADE_ORDEM.get(i["prioridade"], 2), i["_desde"], str(i["id"])))
    for i in saida:
        i.pop("_desde")
    return saida


COMO_RESUMO = ("Foto da Fila de hoje tirada na 1ª atualização do painel depois das 8h (vale o dia todo): os 10 primeiros "
               "da loja e de cada vendedor (pelo responsável do lead). Mesmas regras da fila: cliente esperando em horário, "
               "follow-up de hoje ou atrasado, quem escreveu com a loja fechada e moto que chegou; alta antes de média e "
               "quem espera há mais tempo primeiro.")


def resumo_8h(itens, agora, limite=RESUMO_ITENS):
    """A foto: os `limite` primeiros da loja e de cada vendedor, só id, grupo, motivo e prioridade."""
    def curto(i):
        return {k: i[k] for k in ("id", "grupo", "motivo", "prioridade")}
    vendedores, totais = {}, {}
    for i in itens:
        v = i.get("vendedor")
        if not v or v == "Sem vendedor":
            continue
        totais[v] = totais.get(v, 0) + 1
        if len(vendedores.setdefault(v, [])) < limite:
            vendedores[v].append(curto(i))
    return {"como": COMO_RESUMO, "dia": agora.date().isoformat(), "em": _iso_min(agora), "total": len(itens),
            "loja": [curto(i) for i in itens[:limite]], "vendedores": vendedores, "total_por_vendedor": totais}


def foto_das_8h(estado, calcular, agora):
    """(resumo, estado novo ou None). Antes das 8h: (None, None). A foto do dia, já tirada, vale até o fim do dia; sem
    ela, `calcular()` tira agora e o estado novo (para gravar) volta junto."""
    if agora.hour < HORA_RESUMO:
        return None, None
    estado = _dic(estado)
    salvo = estado.get("resumo_8h")
    if isinstance(salvo, dict) and salvo.get("dia") == agora.date().isoformat():
        return salvo, None
    resumo = calcular()
    return resumo, {**estado, "versao": VERSAO, "resumo_8h": resumo}


def _resumo_vazio(agora):
    return {"como": COMO_RESUMO, "dia": agora.date().isoformat(), "em": None, "total": None, "loja": [],
            "vendedores": {}, "total_por_vendedor": {}}


# ── bloco e filtro por papel ────────────────────────────────────────────────────────────────────────────────────

def montar_bloco(painel, conversas, registros, estoque, custos, agora, meta=None, feriados=(), categoria_de=None):
    """(bloco, estado novo ou None). `registros`: {vendas, retomadas, ajustes, copias, estado, orcamento, inicio_vendas
    (date), vendas_loja (dias), referencia_resposta (taxa)}; `custos`: [(em, estimativa)]; `meta`: o do data.js."""
    registros = _dic(registros)
    meta = _dic(meta)
    vendas, retomadas, ajustes = (_dic(registros.get(k)) for k in ("vendas", "retomadas", "ajustes"))
    painel = [c for c in painel or [] if isinstance(c, dict)]
    hoje = agora.date()
    fatos = {conv.get("chat_id"): fatos_de_chegada(conv) for conv in conversas or [] if isinstance(conv, dict)}
    inicio_vendas = registros.get("inicio_vendas")
    inicio, fim = janela_de_leads(hoje, inicio_vendas if isinstance(inicio_vendas, date) else _dia(inicio_vendas))
    copias = _dic(registros.get("copias"))
    mensagens = {conv.get("chat_id"): conv.get("mensagens") or [] for conv in conversas or []
                 if isinstance(conv, dict) and conv.get("chat_id") in copias}
    no_painel = {c.get("id") for c in painel}
    base_wa, base_ig = _dt(meta.get("chatguru_ate")), _dt(meta.get("sellflux_ate"))

    def base_ate(cid):
        return base_ig if str(cid).startswith("sf_") else base_wa
    vendas_dias = [d for c in painel if (d := venda_confirmada(c, vendas))]
    resumo, estado = foto_das_8h(registros.get("estado"), lambda: resumo_8h(
        fila_de_hoje(painel, retomadas, vendas, ajustes, estoque, agora), agora), agora)
    bloco = {
        "versao": VERSAO,
        "gerado_em": _iso_min(agora),
        "primeira_resposta": curva_primeira_resposta(painel, fatos, vendas, inicio, fim, feriados),
        "objecoes": objecoes(painel, vendas, inicio, fim, preco_de_referencia(estoque)),
        "financeiras": financeiras(painel),
        "perdas": perdas_e_voltas(painel, retomadas, vendas, ajustes, estoque, hoje, categoria_de),
        "mensagem_sugerida": mensagens_copiadas(copias, lambda cid: mensagens.get(cid) if cid in no_painel else None,
                                                base_ate, registros.get("referencia_resposta")),
        "custo_ia": custo_ia(custos, vendas_dias, registros.get("vendas_loja"), agora, registros.get("orcamento")),
        "resumo_8h": resumo or _resumo_vazio(agora),
    }
    return bloco, estado


def bloco_da_carteira(bloco, vendedor, permitidos=None):
    """O bloco para quem não é gerente: só a própria parte. `resumo_8h` com a lista do vendedor (em `itens`) e as
    `voltas` dele; os números da loja (curva, objeções, bancos, custo, mensagens) e as listas dos colegas saem.
    `permitidos`: ids da carteira (o servidor passa os do login de carteira). Aplicar duas vezes dá o mesmo."""
    if not isinstance(bloco, dict):
        return bloco
    resumo = _dic(bloco.get("resumo_8h"))
    if "itens" in resumo and "vendedores" not in resumo:   # já filtrado
        itens, total = resumo.get("itens") or [], resumo.get("total")
    else:
        itens = list(_dic(resumo.get("vendedores")).get(vendedor) or []) if vendedor else []
        total = _dic(resumo.get("total_por_vendedor")).get(vendedor, 0) if vendedor else 0
    voltas = bloco.get("voltas") if "voltas" in bloco else _dic(bloco.get("perdas")).get("voltas")
    voltas = [v for v in voltas or [] if isinstance(v, dict) and vendedor and v.get("vendedor") == vendedor]
    if permitidos is not None:
        antes = len(itens)
        itens = [i for i in itens if i.get("id") in permitidos]
        if len(itens) != antes:
            total = len(itens)
        voltas = [v for v in voltas if v.get("id") in permitidos]
    return {"versao": bloco.get("versao"), "gerado_em": bloco.get("gerado_em"),
            "resumo_8h": {"como": resumo.get("como") or COMO_RESUMO, "dia": resumo.get("dia"), "em": resumo.get("em"),
                          "itens": itens, "total": total},
            "voltas": voltas}
