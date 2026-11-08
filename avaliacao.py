# -*- coding: utf-8 -*-
"""Avaliação do atendimento (spec 018): uma régua só para o jogo e para a análise do gerente, em que cada um responde
pelos próprios atos. Funções puras, como o operacao_local.py e o gamificacao.py: não lê nem grava arquivo e não chama
a IA. Quem lê os registros e grava o estado é o scripts/03_analisar_conversas.py (integração na próxima frente).

API (na ordem em que o 03 usa):

1. Nomes (spec 3.3). O nome canônico é o do painel (autor no ChatGuru, igual ao `vendedor` dos logins).
   - `indice_de_nomes(nomes_do_painel, mapa)`: índice com dados/vendedores_nomes.json (`validar_mapa`).
   - `nome_canonico(nome, indice)` → (canônico ou None, como): "painel", "mapa", "token" (casamento único por palavra de
     4+ letras sem cargo), "ambiguo" (None: venda só do time + aviso "nome sem dono"), "sem_par" (o próprio nome: quem só
     vende no salão ganha a venda normalmente), "sem_pessoa" (o app do Instagram) ou "vazio".
   - `propor_mapa(...)`: a primeira versão do mapa (scripts/gerar_nomes_vendedores.py).
2. `participacao(conv, ...)` → {vendedor: {mensagens, com_conteudo, primeira, ultima, dias_responsavel, substancial}}.
   Substancial (R5.4): 2+ mensagens humanas com conteúdo, ou responsável (R2) por um dia trabalhado inteiro.
3. `roteiro_por_vendedor(conv, classificacao, ...)` → {vendedor: {item: sim|nao|nao_se_aplica}, "_fonte", "_time"}:
   a IA por vendedor (`roteiro_por_vendedor` da classificação) → conversa de um vendedor só → regra de evidência (R5.3).
   Passo sem evidência em ninguém vai para "_time" (não conta para pessoa nenhuma). Só quem teve atendimento substancial
   leva "nao".
4. `credito_vendas(resultados, vendas, conversas, indice)` → {chat_id: {data, fechou, fonte, assistencias, conferir,
   sem_dono}} (R6) e `nomes_sem_dono(credito)`.
5. Eventos (spec 4): `eventos_do_jogo(ocorrencias, fora)` converte o que o `gamificacao.calcular(..., anotar=...)` anota
   (resposta, resposta_fora, retomada, retomada_fora, esquecido, abandonado), aplicando R2 (folga → time) e R4 (fora do
   jogo, inativo e app → time); `eventos_roteiro(...)` e `eventos_vendas(...)` completam. Todo evento tem id estável
   (`id_evento`) e motivo sem dado do cliente.
6. `aplicar_contestacoes(eventos, contestacoes)` (dados/avaliacao_contestacoes.json, `validar_contestacoes`),
   `congelar(estado, eventos, fechar, agora, ...)` (dados/avaliacao_estado.json: 12 semanas congeladas; contestação
   aceita recalcula aquela pessoa e marca "corrigida") e `montar_bloco(...)` (o bloco `avaliacao` do data.js, spec 10).
"""

import hashlib
import re
from bisect import bisect_left
from datetime import date, datetime, timedelta

import gamificacao as g

VERSAO = 1
ITENS_ROTEIRO = ("se_apresentou", "qualificou_pagamento", "apresentou_a_moto", "ofereceu_simulacao",
                 "ofereceu_alternativa", "convidou_visita", "pediu_fechamento", "fez_follow_up")
VALORES_ROTEIRO = ("sim", "nao", "nao_se_aplica")
NOMES_ITENS = {"se_apresentou": "se apresentou", "qualificou_pagamento": "qualificou o pagamento",
               "apresentou_a_moto": "apresentou a moto", "ofereceu_simulacao": "ofereceu simulação",
               "ofereceu_alternativa": "ofereceu alternativa", "convidou_visita": "convidou para a visita",
               "pediu_fechamento": "pediu o fechamento", "fez_follow_up": "voltou a chamar"}
# Contas que não são uma pessoa: entram só nos números do time (R4)
SEM_PESSOA = frozenset({"Equipe (app do Instagram)", "IA SellFlux", "N/D", "LEAD"})
SUBSTANCIAL_MENSAGENS = 2     # R5.4: 2 ou mais mensagens humanas com conteúdo
ASSISTENCIA_DIAS = 30         # R6: mensagem com conteúdo nos 30 dias antes da venda
CONTESTACAO_DIAS = 7          # R7: até 7 dias depois de a semana fechar
SEMANAS = 12                  # estado congelado: 12 semanas (minimização LGPD)
SEMANAS_EVENTOS_NO_PAINEL = 2
TEXTO_MAX = 300
FONTES_NOMES = ("revendamais", "sellflux", "outros")

# ── nomes ────────────────────────────────────────────────────────────────────────────────────────────────────────
# Palavras que não identificam ninguém: cargo, setor, conta do sistema e sufixo de família
PALAVRAS_GENERICAS = frozenset({
    "vendas", "venda", "vendedor", "vendedora", "vendedores", "supervisao", "supervisor", "supervisora", "consultor",
    "consultora", "consultores", "gerente", "gerencia", "atendimento", "atendente", "comercial", "equipe", "instagram",
    "whatsapp", "sellflux", "analise", "chats", "chat", "motos", "moto", "loja", "filho", "filha", "neto", "neta",
    "junior", "sobrinho", "segundo", "terceiro", "pelo", "para", "sistema", "teste"})


def normalizar_nome(nome):
    return " ".join(g._normal(str(nome or "")).split())


def tokens_do_nome(nome):
    """Palavras de 4+ letras, sem acento, sem cargo nem sufixo de família: o que casa um nome entre sistemas."""
    return {p for p in re.findall(r"[a-z]+", normalizar_nome(nome)) if len(p) >= 4 and p not in PALAVRAS_GENERICAS}


def validar_mapa(mapa):
    """dados/vendedores_nomes.json no formato da spec 3.3: {"versao": 1, "pessoas": {nome do painel: {"revendamais": [...],
    "sellflux": [...], "outros": [...]}}}. O que não é desse formato é descartado (o arquivo é editado à mão)."""
    pessoas = {}
    for nome, fontes in ((mapa or {}).get("pessoas") or {}).items() if isinstance(mapa, dict) else ():
        if not isinstance(nome, str) or not nome.strip() or not isinstance(fontes, dict):
            continue
        pessoas[nome.strip()] = {f: [x.strip() for x in fontes.get(f) if isinstance(x, str) and x.strip()]
                                 if isinstance(fontes.get(f), list) else [] for f in FONTES_NOMES}
    return {"versao": VERSAO, "pessoas": pessoas}


def indice_de_nomes(nomes_painel, mapa=None):
    """Índice para `nome_canonico`: os nomes do painel (sem o app do Instagram) e os apelidos do mapa."""
    mapa = validar_mapa(mapa)
    canonicos = {n.strip() for n in nomes_painel or () if isinstance(n, str) and n.strip() and n.strip() not in SEM_PESSOA}
    canonicos |= set(mapa["pessoas"])
    por_normal = {normalizar_nome(n): (n, "painel") for n in canonicos}
    for nome, fontes in mapa["pessoas"].items():
        for lista in fontes.values():
            for apelido in lista:
                por_normal.setdefault(normalizar_nome(apelido), (nome, "mapa"))
    return {"canonicos": canonicos, "por_normal": por_normal,
            "tokens": sorted((n, tokens_do_nome(n)) for n in canonicos if tokens_do_nome(n))}


def candidatos_por_token(nome, indice):
    """Nomes do painel com mais palavras em comum com `nome` (empatados no máximo)."""
    meus = tokens_do_nome(nome)
    pontos = [(len(meus & toks), n) for n, toks in indice["tokens"]] if meus else []
    melhor = max((p for p, _ in pontos), default=0)
    return sorted(n for p, n in pontos if p == melhor and p > 0)


def nome_canonico(nome, indice):
    """(nome do painel ou None, como). Veja o docstring do módulo."""
    bruto = (nome or "").strip() if isinstance(nome, str) else ""
    if not bruto:
        return None, "vazio"
    if bruto in SEM_PESSOA:
        return None, "sem_pessoa"
    achado = indice["por_normal"].get(normalizar_nome(bruto))
    if achado:
        return achado
    candidatos = candidatos_por_token(bruto, indice)
    if len(candidatos) == 1:
        return candidatos[0], "token"
    if candidatos:
        return None, "ambiguo"
    return bruto, "sem_par"


def _pares_do_alias(alias):
    """(nome que aparece nas conversas do SellFlux, nome no SellFlux) de dados/vendedores_alias.json (00s_sellflux.py):
    {"<id>": {"sellflux", "painel"} ou "<nome no painel>", "app": {"painel"}}."""
    for chave, valor in (alias or {}).items() if isinstance(alias, dict) else ():
        if not isinstance(chave, str) or chave.startswith("_"):
            continue
        if isinstance(valor, str):
            yield valor.strip(), ""
        elif isinstance(valor, dict):
            yield str(valor.get("painel") or "").strip(), str(valor.get("sellflux") or "").strip()


def propor_mapa(nomes_painel, externos, alias=None, mapa_atual=None):
    """Primeira versão de dados/vendedores_nomes.json, cruzando por token. `externos`: {"revendamais": [...],
    "sellflux": [...], "outros": [...]} (nomes vistos nos outros sistemas). O que o gerente já escreveu no mapa fica.
    Devolve {"mapa", "ambiguos": {nome: [candidatos]}, "sem_par": {fonte: [nomes]}, "cobertura": {fonte: {nomes,
    com_dono}}}."""
    atual = validar_mapa(mapa_atual)
    indice = indice_de_nomes(nomes_painel, atual)
    pessoas = {n: {f: list((atual["pessoas"].get(n) or {}).get(f) or []) for f in FONTES_NOMES} for n in indice["canonicos"]}
    ambiguos, sem_par, cobertura = {}, {}, {}

    def anotar(fonte, nome, canonico):
        lista = pessoas[canonico][fonte]
        if nome != canonico and normalizar_nome(nome) not in {normalizar_nome(x) for x in lista}:
            lista.append(nome)

    for nome_conversa, nome_sf in _pares_do_alias(alias):
        if not nome_conversa and not nome_sf:
            continue
        canonico, como = nome_canonico(nome_conversa or nome_sf, indice)
        if canonico in pessoas and como != "sem_par":
            for n in (nome_sf, nome_conversa):
                if n:
                    anotar("sellflux", n, canonico)
    for fonte in FONTES_NOMES:
        vistos = []
        for nome in externos.get(fonte) or ():
            nome = (nome or "").strip() if isinstance(nome, str) else ""
            if nome and nome not in vistos and nome not in SEM_PESSOA:
                vistos.append(nome)
        com_dono = 0
        for nome in vistos:
            canonico, como = nome_canonico(nome, indice)
            if como in ("painel", "mapa", "token"):
                com_dono += 1
                anotar(fonte, nome, canonico)
            elif como == "ambiguo":
                ambiguos[nome] = candidatos_por_token(nome, indice)
            elif como == "sem_par":
                sem_par.setdefault(fonte, []).append(nome)
        if vistos:
            cobertura[fonte] = {"nomes": len(vistos), "com_dono": com_dono}
    mapa = {"versao": VERSAO, "pessoas": {n: pessoas[n] for n in sorted(pessoas, key=normalizar_nome)}}
    return {"mapa": mapa, "ambiguos": ambiguos, "sem_par": sem_par, "cobertura": cobertura}


# ── participação ─────────────────────────────────────────────────────────────────────────────────────────────────

def _quem(autor, indice):
    if not autor or autor in SEM_PESSOA:
        return None
    if indice is None:
        return autor
    canonico, como = nome_canonico(autor, indice)
    return canonico if como != "ambiguo" else autor


def _mensagens(conv, prontas, indice):
    """As mensagens do jogo (gamificacao._mensagens) com o autor no nome canônico ("quem"; None = cliente ou sem pessoa)."""
    msgs = g._mensagens(conv, prontas or frozenset())
    for m in msgs:
        m["quem"] = _quem(m["autor"], indice) if m["humano"] else None
    return msgs


def _transferencia(ajuste, indice):
    resp = g._ajuste_campos(ajuste).get("responsavel")
    em = g._dt((ajuste or {}).get("em"))
    return (_quem(resp, indice), em) if resp and em else (None, None)


def _responsavel(humanos, t, transf):
    """R2 (como gamificacao.responsavel_em): o transferido pelo gerente a partir do `em`; senão o autor da última
    mensagem humana antes de t. `humanos`: [(t, quem)] em ordem."""
    if transf[0] and transf[1] <= t:
        return transf[0]
    k = bisect_left(humanos, (t,))
    return humanos[k - 1][1] if k else None


def _dia_aberto(trabalhou, feriados):
    return trabalhou or (lambda v, d: g.faixa_do_dia(d, feriados) is not None)


def participacao(conv, prontas=frozenset(), ajuste=None, trabalhou=None, indice=None, ate=None, feriados=()):
    """{vendedor: {mensagens, com_conteudo, primeira, ultima, dias_responsavel, substancial}}.

    mensagens: humanas (não do cliente, não modelo, sem erro, de uma pessoa). com_conteudo: gamificacao.resposta_com_conteudo
    (com `prontas`, as mensagens coladas em 5+ conversas na semana). dias_responsavel: dias trabalhados (`trabalhou(v, dia)`,
    padrão: loja aberta) em que o cliente já esperava resposta na abertura da loja e a pessoa foi a responsável (R2) da
    abertura ao fechamento, até `ate` (a base da rodada; sem ela, a última mensagem da conversa). O transferido pelo
    gerente entra mesmo sem mensagem."""
    msgs = _mensagens(conv, prontas, indice)
    transf = _transferencia(ajuste, indice)
    trabalhou = _dia_aberto(trabalhou, feriados)
    saida = {}

    def nova():
        return {"mensagens": 0, "com_conteudo": 0, "primeira": None, "ultima": None, "dias_responsavel": 0,
                "substancial": False, "_dias": set()}
    for m in msgs:
        if not (m["humano"] and m["quem"]):
            continue
        p = saida.setdefault(m["quem"], nova())
        p["mensagens"] += 1
        p["com_conteudo"] += bool(m["conteudo"])
        p["primeira"] = p["primeira"] or g._iso_min(m["t"])
        p["ultima"] = g._iso_min(m["t"])
    if transf[0] and transf[0] not in saida:
        saida[transf[0]] = nova()
    humanos = [(m["t"], m["quem"]) for m in msgs if m["humano"] and m["quem"]]
    fim = g._dt(ate) or (msgs[-1]["t"] if msgs else None)
    # Dia de responsável: o cliente já esperava resposta com conteúdo na abertura da loja (vez do cliente aberta,
    # gamificacao.vezes_do_cliente) e a mesma pessoa foi a responsável da abertura ao fechamento. Conversa parada,
    # com o cliente satisfeito ("ok, obrigado"), não conta: na amostra conferida, contar todo dia parado cobrava quem só
    # respondeu e se despediu (40 de 54 casos discordavam dos conferentes).
    for vez in g.vezes_do_cliente(conv, msgs) if fim else ():
        ate_vez = min(fim, vez["resposta"]["t"] if vez["resposta"] else datetime.max)
        d = vez["inicio"].date()
        while d <= ate_vez.date():
            faixa = g.faixa_do_dia(d, feriados)
            if faixa:
                abre, fecha = datetime(d.year, d.month, d.day, faixa[0]), datetime(d.year, d.month, d.day, faixa[1])
                if vez["inicio"] < abre < ate_vez and fecha <= fim:
                    v = _responsavel(humanos, abre, transf)
                    if v and v == _responsavel(humanos, fecha, transf) and v in saida and trabalhou(v, d):
                        saida[v]["_dias"].add(d)
            d += timedelta(days=1)
    for p in saida.values():
        p["dias_responsavel"] = len(p.pop("_dias"))
        p["substancial"] = p["com_conteudo"] >= SUBSTANCIAL_MENSAGENS or p["dias_responsavel"] >= 1
    return saida


# ── checklist por vendedor ───────────────────────────────────────────────────────────────────────────────────────
# Regra de evidência (R5.3), calibrada contra a amostra conferida de 150 conversas com troca (08/11/2026). Texto sem
# acento e em minúsculas. Item fora de ITENS_REGRA vai para o time quando a conversa tem "sim" (acerto < 85%).
EVIDENCIAS = {
    "qualificou_pagamento": re.compile(
        r"\b(entrada|financ\w*|a vista|avista|troca|consorcio|cartao|forma de pagamento|como (vai|pretende|quer) pagar|"
        r"pagamento)\b"),
    "apresentou_a_moto": re.compile(
        r"\b(\d[\d.]*\s?(mil )?km|km|quilometr\w*|revisad\w*|revisao|revisoes|laudo|vistoria|cautelar|unico dono|"
        r"manual|chave reserva|pneus?|ipva|licenciad\w*|garantia|original|conservad\w*|impecavel|estado|"
        r"(ano|modelo) (19|20)\d{2}|(19|20)\d{2}\s?/\s?(19|20)?\d{2})\b"),
    "ofereceu_simulacao": re.compile(
        r"\b(simula\w*|parcelas?|parcelad\w*|\d+\s?x|\d+\s?vezes|ficha|cadastro|aprovacao|analise de credito)\b"),
    "ofereceu_alternativa": re.compile(
        r"\b(outras? (motos?|opc\w*|cor|versao)|outros? modelos?|temos tambem|tenho tambem|tem tambem|similar\w*|"
        r"parecid\w*|semelhante\w*|alternativ\w*|mas (tenho|temos)|te interessaria|teria interesse)\b"),
    # Endereço sozinho (resposta a "onde fica?") não é convite: na amostra, 5 de 5 casos só com ele estavam errados
    "convidou_visita": re.compile(
        r"\b(venha|vem (ver|conhecer|aqui|na loja|olhar|pessoalmente)|vir|vim|viria|virem|pessoalmente|visita\w*|"
        r"test ?ride|agendar|agendamento|video ?chamada|chamada de video|passar aqui|passa aqui|te espero|"
        r"te aguard\w*|esperamos voce|trazer (ela|a moto|sua moto)|que dia fica bom|qual (o )?horario)\b"),
    # "Chave reserva" é da ficha da moto, não pedido de reserva
    "pediu_fechamento": re.compile(
        r"\b(sinal|(?<!chave )reserv\w*|fecha|fechar|fechamos|fechamento|finalizar|finalizamos|segurar (a|ela|pra)|"
        r"garantir (a|ela|sua)|contrato|bater o martelo|(pra gente|podemos) seguir)\b"),
}
ITENS_PESSOAIS = frozenset({"se_apresentou"})   # cada um que assume a conversa se apresenta
TIPOS_MIDIA_MOTO = frozenset({"image", "video"})
# Follow-up: mensagem humana depois de o time ter falado por último e o cliente ficar calado 2 h úteis. A spec falava em
# 1 dia útil: na amostra, isso não pegou nenhum dos 37 follow-ups conferidos ("o que achou da moto?" no fim da tarde,
# "conseguiu ver?" na manhã seguinte); com 2 h úteis acertou 10 de 12.
FOLLOW_UP_MIN = 120
# Calibração (08/11/2026) contra 150 conversas com troca conferidas por vendedor. Acerto = dos "sim" que a regra deu,
# quantos o conferente também deu à mesma pessoa, nas conversas em que ele concorda que o passo aconteceu (entre
# parênteses, contando também as que ele acha que ninguém fez; nesses casos o "sim" da conversa veio da IA e a regra só
# escolhe a pessoa). Todos os itens ficaram em 85% ou mais e entram na regra; o que fica abaixo vai para o time.
#   se_apresentou 100% (100%) · qualificou_pagamento 96% (95%) · apresentou_a_moto 91% (88%) · ofereceu_simulacao 98% (91%)
#   ofereceu_alternativa 100% (91%) · convidou_visita 94% (80%: os "erros" eram convites para trazer a moto do cliente à
#   loja, conferidos à mão) · pediu_fechamento 93% (88%) · fez_follow_up 91% (83%, só 12 casos)
# Os "sim" sem evidência em ninguém (33% no total; 62% da alternativa e 68% do follow-up) ficam para o time. Atendimento
# substancial (R5.4) bateu com o dos conferentes em 86% das pessoas.
ITENS_REGRA = frozenset(ITENS_ROTEIRO)


def _texto(m, transcricao):
    texto = (m["m"].get("texto") or "")
    if transcricao and (m["m"].get("tipo") or "").lower() in ("audio", "ptt", "voice"):
        texto = " ".join(x for x in (transcricao(m["m"].get("link")), texto) if x)
    return g._normal(texto)


def evidencias(conv, prontas=frozenset(), indice=None, transcricao=None, feriados=(), msgs=None):
    """{item: [(t, vendedor)]}: as mensagens humanas que mostram cada passo (R5.3). Mensagem automática (modelo) não
    conta para ninguém. `transcricao(link)`: texto do áudio (o TRANSCRICOES do 02), quando houver."""
    msgs = msgs if msgs is not None else _mensagens(conv, prontas, indice)
    achados = {i: [] for i in ITENS_ROTEIRO}
    ultimo_cliente, ultimo_time = None, None
    for m in msgs:
        if m["lead"]:
            ultimo_cliente, ultimo_time = m["t"], None
            continue
        if not (m["humano"] and m["quem"]):
            if m["time"]:
                ultimo_time = ultimo_time or m["t"]
            continue
        v, t = m["quem"], m["t"]
        texto = _texto(m, transcricao)
        tipo = (m["m"].get("tipo") or "").lower()
        if "mr motos" in texto or "mrmotos" in texto:
            if tokens_do_nome(m["autor"]) & set(re.findall(r"[a-z]+", texto)):
                achados["se_apresentou"].append((t, v))
        if tipo in TIPOS_MIDIA_MOTO:
            achados["apresentou_a_moto"].append((t, v))
        for item, padrao in EVIDENCIAS.items():
            if padrao.search(texto):
                achados[item].append((t, v))
        # Follow-up: o time falou por último e o cliente ficou 1 dia útil calado
        if ultimo_cliente is not None and ultimo_time is not None and \
                g.minutos_uteis(ultimo_time, t, feriados, limite=FOLLOW_UP_MIN) >= FOLLOW_UP_MIN:
            achados["fez_follow_up"].append((t, v))
        ultimo_time = ultimo_time or t
    return achados


def _valores_validos(item_valores):
    return {i: (item_valores.get(i) if item_valores.get(i) in VALORES_ROTEIRO else "nao_se_aplica") for i in ITENS_ROTEIRO}


def _so_substancial(valores, substancial):
    """R5.4: quem não teve atendimento substancial não leva "nao"."""
    return valores if substancial else {i: ("nao_se_aplica" if x == "nao" else x) for i, x in valores.items()}


def roteiro_por_vendedor(conv, classificacao, participacao_=None, prontas=frozenset(), ajuste=None, trabalhou=None,
                         indice=None, ate=None, feriados=(), transcricao=None, itens_regra=None):
    """Checklist de cada vendedor na conversa (R5): {vendedor: {item: valor}, "_fonte": "ia"|"unico"|"regra"|"time",
    "_time": [itens "sim" da conversa que não ficaram com ninguém]}.

    `classificacao`: a conversa do painel ou a classificação da IA (com `roteiro`, a revisão do gerente quando houver, e
    `roteiro_por_vendedor`, a lista da IA nas classificações novas). `participacao_`: a de `participacao` (calculada se
    faltar, com os mesmos parâmetros)."""
    cls = classificacao or {}
    roteiro = g.campo_revisado(cls, "roteiro")
    roteiro = _valores_validos(roteiro if isinstance(roteiro, dict) else {})
    sims = [i for i in ITENS_ROTEIRO if roteiro[i] == "sim"]
    msgs = _mensagens(conv, prontas, indice)
    part = participacao_ if participacao_ is not None else participacao(conv, prontas, ajuste, trabalhou, indice, ate, feriados)
    pessoas = sorted(part)
    if not pessoas:
        return {"_fonte": "time", "_time": sims}

    pela_ia = {}
    for e in cls.get("roteiro_por_vendedor") or [] if isinstance(cls.get("roteiro_por_vendedor"), list) else []:
        if isinstance(e, dict):
            quem = _quem(e.get("vendedor"), indice) if isinstance(e.get("vendedor"), str) else None
            if quem in part:
                pela_ia[quem] = _valores_validos(e)
    if pela_ia:
        saida = {v: _so_substancial(pela_ia.get(v) or _valores_validos({}), part[v]["substancial"]) for v in pessoas}
        feitos = {i for x in pela_ia.values() for i, val in x.items() if val == "sim"}
        return {**saida, "_fonte": "ia", "_time": [i for i in sims if i not in feitos]}
    if len(pessoas) == 1:
        v = pessoas[0]
        return {v: _so_substancial(dict(roteiro), part[v]["substancial"]), "_fonte": "unico", "_time": []}

    regra = ITENS_REGRA if itens_regra is None else set(itens_regra)
    achados = evidencias(conv, prontas, indice, transcricao, feriados, msgs)
    transf = _transferencia(ajuste, indice)
    inicio = {}
    for m in msgs:
        if m["humano"] and m["quem"]:
            inicio.setdefault(m["quem"], m["t"])
    if transf[0]:
        inicio[transf[0]] = min(inicio.get(transf[0], datetime.max), transf[1])
    saida = {v: {} for v in pessoas}
    time_ = []
    for i in ITENS_ROTEIRO:
        valor = roteiro[i]
        quem_fez = {v for _, v in achados[i] if v in part} if valor == "sim" and i in regra else set()
        if valor == "sim" and not quem_fez:
            time_.append(i)
        for v in pessoas:
            if valor == "nao_se_aplica" or (valor == "sim" and not quem_fez):
                saida[v][i] = "nao_se_aplica"
            elif v in quem_fez:
                saida[v][i] = "sim"
            elif not part[v]["substancial"]:
                saida[v][i] = "nao_se_aplica"
            elif valor == "sim" and i not in ITENS_PESSOAIS and \
                    any(t < inicio.get(v, datetime.max) for t, x in achados[i] if x != v and x in part):
                saida[v][i] = "nao_se_aplica"   # um colega já tinha feito antes de esta pessoa entrar na conversa
            else:
                saida[v][i] = "nao"
    return {**saida, "_fonte": "regra", "_time": time_}


# ── venda e assistência ──────────────────────────────────────────────────────────────────────────────────────────

def venda_rm_conta(rm):
    """Como vendas_rm.conta_como_venda: certo, forte ou revisado; nunca a provável nem o pós-venda."""
    return isinstance(rm, dict) and not rm.get("pos_venda") and g._dia(rm.get("data")) is not None and (
        rm.get("metodo") == "revisado" or str(rm.get("confianca") or "").lower() in ("certo", "forte"))


def credito_vendas(resultados, vendas=None, conversas=None, indice=None, prontas=frozenset()):
    """R6. {chat_id: {"data": AAAA-MM-DD, "fechou": nome canônico ou None, "fonte": "revendamais"|"painel",
    "assistencias": [nomes], "conferir": bool, "sem_dono": nome do outro sistema sem dono ou None}}.

    resultados: {chat_id: conversa do painel} (com `venda_rm`). vendas: dados/vendas.json. conversas: {chat_id: conversa
    com `mensagens`} (para as assistências). Fechou: o vendedor do RevendaMais (mapeado); sem ele, o da venda confirmada no
    painel; os dois divergem → vale o RevendaMais e "conferir". Assistência: quem mandou mensagem humana com conteúdo
    nos 30 dias antes da data da venda e não é quem fechou."""
    indice = indice or indice_de_nomes(())
    conversas = conversas or {}
    saida = {}
    chats = set(resultados or {}) | set(vendas or {})
    for cid in sorted(chats):
        rm = (resultados or {}).get(cid, {}).get("venda_rm") if isinstance((resultados or {}).get(cid), dict) else None
        rm = rm if venda_rm_conta(rm) else None
        painel = (vendas or {}).get(cid)
        painel = painel if isinstance(painel, dict) and painel.get("status") == "confirmada" and g._dia(painel.get("data")) else None
        if not rm and not painel:
            continue
        nome_rm = (rm or {}).get("vendedor") if rm else None
        nome_painel = (painel or {}).get("vendedor") if painel else None
        fechou_rm, como_rm = nome_canonico(nome_rm, indice) if nome_rm else (None, "vazio")
        fechou_p, como_p = nome_canonico(nome_painel, indice) if nome_painel else (None, "vazio")
        if rm and nome_rm:
            fechou, como, bruto, fonte = fechou_rm, como_rm, nome_rm, "revendamais"
        elif painel and nome_painel:
            fechou, como, bruto, fonte = fechou_p, como_p, nome_painel, "painel"
        else:
            fechou, como, bruto, fonte = None, "vazio", None, "revendamais" if rm else "painel"
        conferir = bool(rm and nome_rm and painel and nome_painel and (fechou_rm or nome_rm) != (fechou_p or nome_painel))
        dia = g._dia((rm or painel)["data"])
        assist = []
        conv = conversas.get(cid)
        if conv:
            de = dia - timedelta(days=ASSISTENCIA_DIAS)
            for m in _mensagens(conv, prontas, indice):
                if m["humano"] and m["conteudo"] and m["quem"] and de <= m["t"].date() <= dia and \
                        m["quem"] != fechou and m["quem"] not in assist:
                    assist.append(m["quem"])
        saida[cid] = {"data": dia.isoformat(), "fechou": fechou, "fonte": fonte, "assistencias": sorted(assist),
                      "conferir": conferir, "sem_dono": bruto if como == "ambiguo" else None}
    return saida


def nomes_sem_dono(credito):
    return sorted({c["sem_dono"] for c in (credito or {}).values() if c.get("sem_dono")})
