# -*- coding: utf-8 -*-
"""revisao_classificacao.py — camada de revisão da classificação da IA, sem chamar a API (2026-11-07).

O 03 aplica esta camada a cada conversa ANTES de contar funil, gargalos e vendedores. Precedência:

    IA  <  regras dos fatos  <  revisor válido  <  venda registrada

- Regras (`regras`): só corrigem o que os fatos das mensagens PROVAM contra as definições do prompt. Mensagem
  automática (template) e mídia sem texto do vendedor não contam como resposta humana. O que pede leitura da
  conversa (ex.: VEND_NAO_SEGUIU com o vendedor por último, forma de pagamento) fica para os revisores.
- Revisores (`dados/revisao_classificacao.json`, `carregar_revisoes`): o veredito vale só com confiança alta ou
  média e só se a conversa não mudou desde a revisão (mesma ultima_mensagem_iso e mesmo número de mensagens);
  se mudou, vale a classificação nova da IA.
- Venda registrada: confirmada pelo time no painel (dados/vendas.json) ou, quando existir, o campo `venda_rm` da
  conversa com confiança certo/forte/revisado. Venda de antes do 1º contato (mais de 3 dias, a regra do
  RevendaMais) é pós-venda e não muda a conversa. Venda NEGADA pelo time desfaz um fechamento da IA.

Cada conversa corrigida ganha `revisao = {"fonte": "regra"|"revisor"|"venda", "campos": {campo: valor_original},
"motivo": texto curto}`: a tela mostra o valor original. Funções puras: nada aqui lê arquivo, menos
`carregar_revisoes`.
"""

import json
import unicodedata
from datetime import date, datetime, timedelta

VERSAO = 1
ARQUIVO = "revisao_classificacao.json"   # em dados/
CAMPOS = ("estagio_funil", "gargalo", "forma_pagamento")

# Os mesmos valores do OUTPUT_SCHEMA de scripts/02_classificar_ia.py (um teste confere)
ESTAGIOS = ("sem_atendimento", "primeiro_contato", "sondagem", "simulacao", "proposta", "negociacao", "fechamento")
GARGALOS = (
    "VENDA_FECHADA", "SEM_RESPOSTA_VEND", "VEND_NAO_SEGUIU", "SEM_RESPOSTA_LEAD", "SEM_ESTOQUE",
    "PRECO_ALTO", "SEM_ENTRADA", "FIN_REPROVADO", "COND_PAGTO", "AVALIACAO_TROCA", "FRETE_DISTANCIA",
    "CONSORCIO", "COMPROU_OUTRO_LUGAR", "APENAS_CONSULTA", "SEM_INTERESSE", "NAO_IDENTIFICADO",
)
FORMAS_PAGTO = (
    "Financiamento", "Financiamento + Troca", "À vista", "À vista + Troca", "Troca",
    "Cartão", "Cartão + Troca", "Consórcio", "Não identificada",
)
VALORES = {"estagio_funil": ESTAGIOS, "gargalo": GARGALOS, "forma_pagamento": FORMAS_PAGTO}

# Gargalos decididos pelo último autor humano (quando o cliente não deu motivo): as regras só mexem nestes
POR_AUTOR = ("SEM_RESPOSTA_VEND", "VEND_NAO_SEGUIU", "SEM_RESPOSTA_LEAD", "NAO_IDENTIFICADO")
FONTES = ("ia", "regra", "revisor", "venda")      # ordem de precedência
CONFIANCAS_REVISOR = ("alta", "media")
CONFIANCAS_VENDA_RM = ("certo", "forte", "revisado")
POS_VENDA_DIAS = 3          # venda mais de 3 dias antes do 1º contato é pós-venda (decisão de 2026-10-16)
MOTIVO_MAX = 200

# Fala do cliente que conta como "última fala humana". Figurinha, mensagem não suportada (reação, enquete) e
# texto vazio deixam o último autor incerto: as regras não decidem por elas.
FALA_CLIENTE = ("chat", "audio", "image", "video", "document", "location", "vcard")

MOTIVOS = {   # sem "; ": o motivo da revisão junta vários com ele
    "resposta_humana_vend": "Houve resposta humana do vendedor e a última fala humana é dele",
    "resposta_humana_cli": "Houve resposta humana do vendedor e a última fala humana é do cliente, sem retorno",
    "atendimento": "Houve resposta humana do vendedor (não foi sem atendimento)",
    "cliente_por_ultimo": "A última fala humana é do cliente, sem retorno do vendedor",
    "sem_vendedor": "Nenhum vendedor humano respondeu (só mensagens automáticas ou nada)",
    "venda_painel": "Venda confirmada pelo time no painel",
    "venda_rm": "Venda no RevendaMais ligada à conversa",
    "venda_negada": "O time marcou no painel que não houve venda",
}


def _sem_acento(texto):
    return "".join(c for c in unicodedata.normalize("NFD", str(texto or "")) if unicodedata.category(c) != "Mn").strip().lower()


def _quando(m):
    try:
        return datetime.strptime(m.get("criado_em") or "", "%d-%m-%Y %H:%M:%S")
    except (TypeError, ValueError):
        return None


def _papel(m, texto_audio=None):
    """'automatica', 'humana' (vendedor com texto), 'midia' (vendedor sem texto), 'fala' (cliente) ou 'incerta'."""
    texto = (m.get("texto") or "").strip()
    tipo = m.get("tipo") or ""
    if m.get("is_lead"):
        if tipo in FALA_CLIENTE and (texto or tipo != "chat"):
            return "fala"
        return "incerta"
    if tipo == "template":
        return "automatica"
    if texto or (tipo == "audio" and texto_audio and (texto_audio(m) or "").strip()):
        return "humana"
    return "midia"


def fatos_da_conversa(conv, texto_audio=None):
    """Os fatos que as regras usam, a partir das mensagens entregues (status Erro não chegou ao cliente).

    texto_audio(m): a transcrição de um áudio, se houver (áudio do vendedor com transcrição conta como texto).
    - cliente_escreveu: o cliente mandou alguma mensagem.
    - resposta_humana: o vendedor escreveu (texto, não template) depois da 1ª mensagem do cliente.
    - vendedor_presente: o vendedor mandou alguma coisa que não é template (texto ou mídia), em qualquer momento.
    - ultimo_humano: 'cliente', 'vendedor', 'incerto' (a última é mídia sem texto do vendedor, figurinha ou
      mensagem não suportada do cliente) ou None (nenhuma fala humana). Templates são pulados.
    - ausencia_prova: a falta de resposta do vendedor prova que ele não respondeu (não no Instagram, sf_).
    """
    entregues = [m for m in conv.get("mensagens") or [] if isinstance(m, dict) and m.get("status") != "Erro"]
    ordem = sorted(enumerate(entregues), key=lambda par: (_quando(par[1]) or datetime.min, par[0]))
    papeis = [(m, _papel(m, texto_audio)) for _, m in ordem]
    cliente_escreveu = any(m.get("is_lead") for m, _ in papeis)
    primeira_cliente = next((i for i, (m, _) in enumerate(papeis) if m.get("is_lead")), None)
    resposta_humana = primeira_cliente is not None and any(
        p == "humana" for _, p in papeis[primeira_cliente:])
    vendedor_presente = any(p in ("humana", "midia") for _, p in papeis)
    ultimo = None
    for _, p in reversed(papeis):
        if p == "automatica":
            continue
        ultimo = {"fala": "cliente", "humana": "vendedor"}.get(p, "incerto")
        break
    # Instagram (SellFlux, sf_): o que a equipe digita no app do Instagram só chega pelo ig-intel (00s_sellflux.py,
    # MRMOTOS_ZERNIO_RESPOSTAS). Lá, a FALTA de resposta do vendedor não prova nada; a presença continua provando.
    ausencia_prova = not str(conv.get("chat_id") or "").startswith("sf_")
    if not ausencia_prova and ultimo == "cliente":
        ultimo = "incerto"
    metricas = conv.get("metricas") or {}
    return {
        "cliente_escreveu": cliente_escreveu,
        "resposta_humana": resposta_humana,
        "vendedor_presente": vendedor_presente,
        "ultimo_humano": ultimo,
        "ausencia_prova": ausencia_prova,
        "primeira_mensagem_iso": metricas.get("primeira_mensagem_iso"),
        "ultima_mensagem_iso": metricas.get("ultima_mensagem_iso"),
        "mensagens": metricas.get("total_mensagens", len(conv.get("mensagens") or [])),
    }


def desempate_por_autor(ultimo_humano):
    """Gargalo sem motivo do cliente: pelo último autor humano (None quando não dá para afirmar)."""
    return {"cliente": "VEND_NAO_SEGUIU", "vendedor": "SEM_RESPOSTA_LEAD"}.get(ultimo_humano)


def regras(classificacao, fatos):
    """[(campo, valor_novo, chave do motivo)]: as contradições que os fatos provam. Não mexe em motivo dado pelo
    cliente (SEM_ESTOQUE, PRECO_ALTO...), em VENDA_FECHADA nem na forma de pagamento."""
    mudancas = []
    gargalo = classificacao.get("gargalo")
    estagio = classificacao.get("estagio_funil")
    if not fatos["cliente_escreveu"]:
        return mudancas   # contato puxado pelo vendedor, sem resposta: nada a provar
    if not fatos["vendedor_presente"]:
        # só automáticas ou nada: SEM_RESPOSTA_VEND, nunca "o cliente sumiu" ou "o vendedor não seguiu"
        if fatos["ausencia_prova"] and gargalo in POR_AUTOR and gargalo != "SEM_RESPOSTA_VEND":
            mudancas.append(("gargalo", "SEM_RESPOSTA_VEND", "sem_vendedor"))
        return mudancas
    if not fatos["resposta_humana"]:
        return mudancas   # o vendedor só mandou mídia sem texto: não dá para afirmar nada
    if estagio == "sem_atendimento":
        mudancas.append(("estagio_funil", "primeiro_contato", "atendimento"))
    if gargalo == "SEM_RESPOSTA_VEND":
        novo = desempate_por_autor(fatos["ultimo_humano"])
        if novo:
            chave = "resposta_humana_cli" if novo == "VEND_NAO_SEGUIU" else "resposta_humana_vend"
            mudancas.append(("gargalo", novo, chave))
    elif gargalo == "SEM_RESPOSTA_LEAD" and fatos["ultimo_humano"] == "cliente":
        # SEM_RESPOSTA_LEAD pede o vendedor como última fala humana
        mudancas.append(("gargalo", "VEND_NAO_SEGUIU", "cliente_por_ultimo"))
    return mudancas


# ── revisores ────────────────────────────────────────────────────────────────

def carregar_revisoes(caminho):
    """{chat_id: veredito} de dados/revisao_classificacao.json. Arquivo ausente, ilegível ou de outra versão: {}."""
    try:
        with open(caminho, encoding="utf-8") as f:
            dados = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(dados, dict) or dados.get("versao", VERSAO) != VERSAO or not isinstance(dados.get("itens"), dict):
        return {}
    return {str(k): v for k, v in dados["itens"].items() if isinstance(v, dict)}


def ler_vendas(caminho, ler):
    """dados/vendas.json pelo leitor do painel (`armazem.ler`). Ilegível: {} (a revisão nunca derruba a rodada)."""
    try:
        dados = ler(caminho, {})
    except (OSError, ValueError):
        return {}
    return dados if isinstance(dados, dict) else {}


def veredito_valido(item, fatos):
    """Os campos do veredito que valem para a conversa de agora ({} quando não vale): confiança alta ou média,
    conversa sem mensagem nova desde a revisão e só valores conhecidos."""
    if not isinstance(item, dict) or _sem_acento(item.get("confianca")) not in CONFIANCAS_REVISOR:
        return {}
    if not item.get("ultima_mensagem_iso") or item.get("ultima_mensagem_iso") != fatos["ultima_mensagem_iso"]:
        return {}
    try:
        if int(item.get("mensagens")) != int(fatos["mensagens"]):
            return {}
    except (TypeError, ValueError):
        return {}
    return {c: item[c] for c in CAMPOS if item.get(c) in VALORES[c]}


# ── venda registrada ─────────────────────────────────────────────────────────

def _dia(valor):
    try:
        return date.fromisoformat(str(valor or "")[:10])
    except ValueError:
        return None


def _antes_do_contato(dia_venda, primeira_iso):
    """Venda mais de POS_VENDA_DIAS antes do 1º contato: pós-venda, não é desta conversa."""
    venda, contato = _dia(dia_venda), _dia(primeira_iso)
    return bool(venda and contato and venda < contato - timedelta(days=POS_VENDA_DIAS))


def venda_rm_valida(venda_rm, primeira_iso=None):
    """O campo venda_rm da conversa (lido de forma tolerante: um dicionário ou uma lista deles) vale com confiança
    certo, forte ou revisado, sem ser pós-venda."""
    itens = venda_rm if isinstance(venda_rm, list) else [venda_rm]
    for v in itens:
        if not isinstance(v, dict):
            continue
        confianca = _sem_acento(v.get("confianca") or v.get("confiança"))
        if confianca not in CONFIANCAS_VENDA_RM or v.get("pos_venda"):
            continue
        if _antes_do_contato(v.get("data"), primeira_iso):
            continue
        return True
    return False


def regras_de_venda(classificacao, fatos, venda_time=None, venda_rm=None):
    """[(campo, valor_novo, chave do motivo)] pela venda registrada (vence tudo)."""
    status = venda_time.get("status") if isinstance(venda_time, dict) else None
    confirmada = status == "confirmada" and not _antes_do_contato(venda_time.get("data"), fatos["primeira_mensagem_iso"])
    if confirmada or venda_rm_valida(venda_rm, fatos["primeira_mensagem_iso"]):
        motivo = "venda_painel" if confirmada else "venda_rm"
        return [(c, v, motivo) for c, v in (("estagio_funil", "fechamento"), ("gargalo", "VENDA_FECHADA"))
                if classificacao.get(c) != v]
    if status == "negada":
        mudancas = []
        if classificacao.get("estagio_funil") == "fechamento":
            mudancas.append(("estagio_funil", "negociacao", "venda_negada"))   # na dúvida, negociação
        if classificacao.get("gargalo") == "VENDA_FECHADA":
            mudancas.append(("gargalo", desempate_por_autor(fatos["ultimo_humano"]) or "NAO_IDENTIFICADO", "venda_negada"))
        return mudancas
    return []


# ── tudo junto ───────────────────────────────────────────────────────────────

def revisar(conv, classificacao, vendas=None, revisoes=None, venda_rm=None, texto_audio=None, mascarar=None):
    """(classificação final, revisao ou None). `classificacao` = {estagio_funil, gargalo, forma_pagamento} da IA
    (ou das regras do 03, sem IA); `vendas` = dados/vendas.json; `revisoes` = carregar_revisoes(); `venda_rm` = o
    campo da conversa (padrão: conv['venda_rm']); `mascarar(texto)`: tira dado pessoal do motivo do revisor."""
    original = {c: classificacao.get(c) for c in CAMPOS}
    final = dict(original)
    origem = {}
    fatos = fatos_da_conversa(conv, texto_audio)
    for campo, valor, chave in regras(final, fatos):
        final[campo], origem[campo] = valor, ("regra", MOTIVOS[chave])
    chat_id = str(conv.get("chat_id"))
    item = (revisoes or {}).get(chat_id)
    campos_revisor = veredito_valido(item, fatos)
    if campos_revisor:
        motivo = str(item.get("motivo") or "").strip()
        motivo = "Revisão: " + ((mascarar(motivo) if mascarar else motivo) if motivo else "classificação conferida")
        for campo, valor in campos_revisor.items():
            final[campo], origem[campo] = valor, ("revisor", motivo)
    venda_rm = conv.get("venda_rm") if venda_rm is None else venda_rm
    for campo, valor, chave in regras_de_venda(final, fatos, (vendas or {}).get(chat_id), venda_rm):
        final[campo], origem[campo] = valor, ("venda", MOTIVOS[chave])
    mudou = {c: original[c] for c in CAMPOS if final[c] != original[c]}
    if not mudou:
        return final, None
    fonte = max((origem[c][0] for c in mudou), key=FONTES.index)
    motivo = "; ".join(dict.fromkeys(origem[c][1] for c in mudou))
    return final, {"fonte": fonte, "campos": mudou, "motivo": motivo[:MOTIVO_MAX]}


def revisar_analise(conv, funnel, bottleneck, financing, descricoes, **contexto):
    """O gancho do 03: (funnel, bottleneck, financing, revisao) depois da revisão. `bottleneck` = {codigo,
    descricao}; `financing` = {..., forma_pagamento}; `descricoes` = GARGALO_DESCRICOES do 03 (gargalo trocado
    ganha a descrição padrão no lugar da que a IA escreveu)."""
    final, revisao = revisar(conv, {"estagio_funil": funnel, "gargalo": bottleneck.get("codigo"),
                                    "forma_pagamento": financing.get("forma_pagamento")}, **contexto)
    if not revisao:
        return funnel, bottleneck, financing, None
    if "gargalo" in revisao["campos"]:
        bottleneck = {"codigo": final["gargalo"], "descricao": descricoes.get(final["gargalo"], final["gargalo"])}
    if "forma_pagamento" in revisao["campos"]:
        financing = dict(financing, forma_pagamento=final["forma_pagamento"])
    return final["estagio_funil"], bottleneck, financing, revisao
