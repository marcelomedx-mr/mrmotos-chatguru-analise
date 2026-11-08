# -*- coding: utf-8 -*-
"""Avaliação do atendimento (spec 018): uma régua só para o jogo e para a análise do gerente, em que cada um responde
pelos próprios atos. Funções puras, como o operacao_local.py e o gamificacao.py: não lê nem grava arquivo e não chama
a IA. Quem lê os registros e grava o estado é o scripts/03_analisar_conversas.py (calcular_avaliacao e
gerar_avaliacao, sempre, com ou sem a chave do jogo).

API (na ordem em que o 03 usa):

1. Nomes (spec 3.3). O nome canônico é o do painel (autor no ChatGuru, igual ao `vendedor` dos logins).
   - `indice_de_nomes(nomes_do_painel, mapa)`: índice com dados/vendedores_nomes.json (`validar_mapa`).
   - `nome_canonico(nome, indice)` → (canônico ou None, como): "painel", "mapa", "token" (casamento único por palavra de
     4+ letras sem cargo), "ambiguo" (None: venda só do time + aviso "nome sem dono"), "sem_par" (o próprio nome: quem só
     vende no salão ganha a venda normalmente), "sem_pessoa" (o app do Instagram) ou "vazio".
   - `propor_mapa(...)`: a primeira versão do mapa (scripts/gerar_nomes_vendedores.py).
2. `participacao(conv, ...)` → {vendedor: {mensagens, com_conteudo, primeira, ultima, dias_responsavel, substancial}}.
   Substancial (R5.4): 2+ mensagens humanas com conteúdo, ou responsável (R2) por um dia trabalhado inteiro com o
   cliente esperando resposta.
3. `roteiro_por_vendedor(conv, classificacao, ...)` → {vendedor: {item: sim|nao|nao_se_aplica}, "_fonte", "_time"}:
   a IA por vendedor (`roteiro_por_vendedor` da classificação) → conversa de um vendedor só → regra de evidência (R5.3,
   calibrada; veja ITENS_REGRA). Passo sem evidência em ninguém vai para "_time" (não conta para pessoa nenhuma). Só
   quem teve atendimento substancial leva "nao". É o `roteiro_por_vendedor` da conversa no data.js (spec 10).
4. `credito_vendas(resultados, vendas, conversas, indice)` → {chat_id: {data, fechou, fonte, assistencias, conferir,
   sem_dono}} (R6; o `venda_credito` da conversa no data.js) e `nomes_sem_dono(credito)`.
5. Eventos (spec 4): `eventos_do_jogo(ocorrencias, fora)` converte o que o `gamificacao.calcular(..., anotar=...)` anota
   (resposta, resposta_fora, retomada, retomada_fora, esquecido, abandonado), aplicando R2 (folga → time) e R4 (fora do
   jogo, inativo e app → time); `eventos_roteiro(...)` e `eventos_vendas(...)` completam. Todo evento tem id estável
   (`id_evento`) e motivo sem dado do cliente.
6. `aplicar_contestacoes(eventos, contestacoes)` (dados/avaliacao_contestacoes.json, `validar_contestacoes`,
   `contestavel`, `prazo_contestacao`), `congelar(estado, eventos, fechar, agora, ...)` (dados/avaliacao_estado.json:
   12 semanas congeladas; contestação aceita recalcula aquela pessoa e marca "corrigida") e `montar_bloco(...)` (o bloco
   `avaliacao` do data.js, spec 10).

Como o 03 usa (scripts/03_analisar_conversas.py, calcular_avaliacao): roda gamificacao.calcular(..., itens=f), em
que f converte as ocorrências do jogo em eventos (eventos_do_jogo) e devolve itens_do_jogo com as contestações
aceitas: o jogo pontua com os mesmos números da avaliação. Depois, por conversa, participacao → roteiro_por_vendedor
→ eventos_roteiro; credito_vendas → eventos_vendas; esquecer_conversas (LGPD) → congelar (com os informativos da
análise do jogo) → montar_bloco. Conversa no data.js: `roteiro_por_vendedor` ({nome: {passo: "sim"|"nao"}, "_fonte"}; passo ausente = não se aplica) e
`venda_credito` ({fechou, assistencias, conferir}). Evento congelado de conversa excluída tem chat_id null.

A carteira (servidor.py) recebe só a própria entrada em `vendedores` e o time em percentual, como
gamificacao.bloco_da_carteira.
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


def indice_de_nomes(nomes_painel, mapa=None, fortes=None):
    """Índice para `nome_canonico`: os nomes do painel (sem o app do Instagram) e os apelidos do mapa.

    `fortes`: os nomes que são do painel com certeza (logins e autores do ChatGuru). Um apelido do mapa igual a outro
    nome da lista (ex.: o autor das conversas do SellFlux, que vem com outro nome) vence: o nome passa a ser da pessoa
    do mapa e sai dos canônicos. Sem `fortes`, todo nome da lista é do painel e vence o apelido."""
    mapa = validar_mapa(mapa)
    canonicos = {n.strip() for n in nomes_painel or () if isinstance(n, str) and n.strip() and n.strip() not in SEM_PESSOA}
    canonicos |= set(mapa["pessoas"])
    por_normal = {normalizar_nome(n): (n, "painel") for n in canonicos}
    certos = None if fortes is None else {normalizar_nome(n) for n in fortes if isinstance(n, str)} | \
        {normalizar_nome(n) for n in mapa["pessoas"]}
    do_mapa = set()
    for nome, fontes in mapa["pessoas"].items():
        for lista in fontes.values():
            for apelido in lista:
                chave = normalizar_nome(apelido)
                if chave in do_mapa or (chave in por_normal and (certos is None or chave in certos)):
                    continue   # o primeiro apelido vale; nome certo do painel não vira apelido de outro
                fraco = por_normal.get(chave)
                if fraco and fraco[0] != nome:
                    canonicos.discard(fraco[0])
                por_normal[chave] = (nome, "mapa")
                do_mapa.add(chave)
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
    em = g.inicio_transferencia(ajuste)   # responsavel_em (só muda quando o responsável muda); ajuste antigo: em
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


def participacao(conv, prontas=frozenset(), ajuste=None, trabalhou=None, indice=None, ate=None, feriados=(), msgs=None):
    """{vendedor: {mensagens, com_conteudo, primeira, ultima, dias_responsavel, substancial}}.

    mensagens: humanas (não do cliente, não modelo, sem erro, de uma pessoa). com_conteudo: gamificacao.resposta_com_conteudo
    (com `prontas`, as mensagens coladas em 5+ conversas na semana). dias_responsavel: dias trabalhados (`trabalhou(v, dia)`,
    padrão: loja aberta) em que o cliente já esperava resposta na abertura da loja e a pessoa foi a responsável (R2) da
    abertura ao fechamento, até `ate` (a base da rodada; sem ela, a última mensagem da conversa). O transferido pelo
    gerente entra mesmo sem mensagem. `msgs`: as de _mensagens(conv, prontas, indice), quando já lidas."""
    msgs = msgs if msgs is not None else _mensagens(conv, prontas, indice)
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
        # Follow-up: o time falou por último e o cliente ficou FOLLOW_UP_MIN úteis calado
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
                         indice=None, ate=None, feriados=(), transcricao=None, itens_regra=None, msgs=None):
    """Checklist de cada vendedor na conversa (R5): {vendedor: {item: valor}, "_fonte": "ia"|"unico"|"regra"|"time",
    "_time": [itens "sim" da conversa que não ficaram com ninguém]} e, quando a IA deixou alguém fora da lista dela,
    "_regra": [quem foi julgado pela regra de evidência, como se não houvesse lista para ele].

    `classificacao`: a conversa do painel ou a classificação da IA (com `roteiro`, a revisão do gerente quando houver, e
    `roteiro_por_vendedor`, a lista da IA nas classificações novas). `participacao_`: a de `participacao` (calculada se
    faltar, com os mesmos parâmetros)."""
    cls = classificacao or {}
    roteiro = _valores_validos(g.roteiro_normal(g.campo_revisado(cls, "roteiro")))   # IA (sim/nao) ou data.js (1/0/null)
    sims = [i for i in ITENS_ROTEIRO if roteiro[i] == "sim"]
    msgs = msgs if msgs is not None else _mensagens(conv, prontas, indice)
    part = participacao_ if participacao_ is not None else participacao(conv, prontas, ajuste, trabalhou, indice, ate,
                                                                        feriados, msgs)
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
        # Quem a IA deixou fora da lista (pulou quem mandou pouca coisa, ou o nome não bateu) cai na regra de evidência
        faltam = [v for v in pessoas if v not in pela_ia]
        regra = _pela_regra(conv, roteiro, part, pessoas, msgs, prontas, ajuste, indice, feriados, transcricao,
                            itens_regra)[0] if faltam else {}
        saida = {v: _so_substancial(pela_ia[v], part[v]["substancial"]) if v in pela_ia else regra[v] for v in pessoas}
        feitos = {i for x in saida.values() for i, val in x.items() if val == "sim"}
        return {**saida, "_fonte": "ia", "_time": [i for i in sims if i not in feitos], **({"_regra": faltam} if faltam else {})}
    if len(pessoas) == 1:
        v = pessoas[0]
        return {v: _so_substancial(dict(roteiro), part[v]["substancial"]), "_fonte": "unico", "_time": []}
    saida, time_ = _pela_regra(conv, roteiro, part, pessoas, msgs, prontas, ajuste, indice, feriados, transcricao,
                               itens_regra)
    return {**saida, "_fonte": "regra", "_time": time_}


def _pela_regra(conv, roteiro, part, pessoas, msgs, prontas, ajuste, indice, feriados, transcricao, itens_regra):
    """Regra de evidência (R5.3): ({vendedor: {item: valor}}, [itens "sim" sem evidência em ninguém, que vão para o
    time])."""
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
    return saida, time_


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


# ── eventos (spec 4) ─────────────────────────────────────────────────────────────────────────────────────────────
# Evento: {"id", "semana", "vendedor", "tipo", "chat_id", "quando", "resultado", "motivo", "peso", "individual"} e, por
# tipo, "como" (retomada), "itens"/"feitos"/"aplicaveis"/"contestavel_itens"/"fonte" (roteiro) ou "conferir"/"fonte"
# (venda). "individual": conta na linha da pessoa (False: fora do jogo, inativo, app ou sem pessoa; só no time).
# Resultado "time": a falta não é de ninguém (folga, ninguém atendendo, contestação aceita) e só entra no total do time.
# O motivo é gerado aqui, com horário e contagens: nunca texto da conversa nem dado do cliente.
TIPOS_EVENTO = ("resposta", "resposta_fora", "retomada", "retomada_fora", "esquecido", "abandonado", "roteiro", "venda",
                "assistencia")
RESULTADOS = ("ok", "fora", "time")
STATUS_CONTESTACAO = ("pendente", "aceita", "recusada")
_RE_ID = re.compile(r"^[0-9a-f]{12}$")
FAIXAS = {"resposta": [0.25, 0.35, 0.45], "retomada": [0.05, 0.10, 0.20], "atendimento": [0.30, 0.35, 0.40]}
TEXTOS = {
    "resposta": "Lead novo com a loja aberta respondido com conteúdo (preço, foto, pergunta que qualifica) em até 15 min "
                "úteis. Conta para quem mandou a resposta; lead que passou do prazo é falta dividida entre quem estava "
                "atendendo na hora.",
    "retomada": "Cliente que parou de responder chamado de novo até o 2º dia trabalhado. Conta para quem era o responsável "
                "no fim do dia em que ele sumiu; de folga, fica com o time.",
    "atendimento": "Passos do roteiro feitos ÷ passos que se aplicavam, de cada um: cada passo feito conta para quem fez; "
                   "o que faltou só pesa para quem atendeu de verdade (2 mensagens com conteúdo ou um dia como responsável).",
    "vendas": "Venda confirmada (RevendaMais ou painel) conta para quem fechou; quem atendeu o cliente nos 30 dias antes "
              "ganha uma assistência. Vai para a meta do time, sem estrela individual.",
}


def _iso_semana(semana):
    return (semana if isinstance(semana, date) and not isinstance(semana, datetime) else g._dia(semana)).isoformat()


def _iso_quando(quando):
    if isinstance(quando, datetime):
        return g._iso_min(quando)
    if isinstance(quando, date):
        return quando.isoformat()
    return str(quando or "")


def id_evento(semana, tipo, chat_id, quando, vendedor):
    """sha1(semana|tipo|chat_id|quando|vendedor)[:12]: o mesmo ato dá o mesmo id em toda rodada. O checklist ("roteiro")
    é um evento só por pessoa e conversa na semana e o `quando` dele é a última mensagem da pessoa: o id fica sem ele
    (semana|roteiro|chat_id|vendedor), senão a contestação da semana aberta ficava órfã quando a pessoa escrevia de novo."""
    if tipo == "roteiro":
        chave = f"{_iso_semana(semana)}|roteiro|{chat_id}|{vendedor or ''}"
    else:
        chave = f"{_iso_semana(semana)}|{tipo}|{chat_id}|{_iso_quando(quando)}|{vendedor or ''}"
    return hashlib.sha1(chave.encode("utf-8")).hexdigest()[:12]


def evento(semana, vendedor, tipo, chat_id, quando, resultado, motivo, peso=1, individual=True, **extra):
    s, q = _iso_semana(semana), _iso_quando(quando)
    peso = 1 if peso == 1 else round(float(peso), 4)
    e = {"id": id_evento(s, tipo, chat_id, q, vendedor), "semana": s, "vendedor": vendedor, "tipo": tipo,
         "chat_id": chat_id, "quando": q, "resultado": resultado, "motivo": motivo, "peso": peso,
         "individual": bool(individual and vendedor)}
    e.update(extra)
    return e


def _dm(t):
    return t.strftime("%d/%m %H:%M") if isinstance(t, datetime) else str(t or "")


def _dia_mes(valor):
    d = g._dia(valor)
    return d.strftime("%d/%m") if d else ""


def _pessoas(n):
    return f"{n} pessoa" if n == 1 else f"{n} pessoas"


def _motivo_do_jogo(oc):
    tipo, q, esp = oc.get("tipo"), g._dt(oc.get("quando")), oc.get("espera")
    if tipo == "resposta":
        com = "foto ou vídeo" if oc.get("midia") else "conteúdo"
        return f"respondeu o lead das {_dm(q)} com {com} em {esp:.0f} min úteis" if esp is not None else \
            f"respondeu o lead das {_dm(q)} com {com} no prazo"
    if tipo == "resposta_fora":
        como = f"resposta com conteúdo em {esp:.0f} min úteis" if esp is not None else "sem resposta com conteúdo"
        if oc.get("pessoas"):
            return f"lead das {_dm(q)} passou de 15 min úteis ({como}); dividido entre {_pessoas(oc['pessoas'])} atendendo"
        return f"lead das {_dm(q)} passou de 15 min úteis ({como}); ninguém atendendo na hora: fica com o time"
    if tipo == "retomada":
        if oc.get("como") == "registro":
            return f"registrou o resultado do cliente que parou de responder em {_dia_mes(q)}"
        return f"chamou de novo o cliente que parou de responder em {_dia_mes(q)}"
    if tipo == "retomada_fora":
        return f"o cliente parou de responder em {_dia_mes(q)} e não foi chamado de novo em 2 dias trabalhados"
    if tipo == "esquecido":
        return f"cliente esperando resposta desde {_dm(q)} passou de 4 h úteis"
    if tipo == "abandonado":
        return f"cliente que escreveu em {_dm(q)} ficou mais de 1 dia útil sem resposta com conteúdo"
    return tipo or ""


def eventos_do_jogo(ocorrencias, fora=()):
    """Eventos a partir do que o gamificacao.calcular(..., anotar=lista.append) anotou. R4: fora do jogo, inativo e o
    app do Instagram não contam na linha da pessoa (o acerto fica só no time, a falta vira "time"). R2: a falta de
    quem não trabalhou no dia da omissão vai para o time (e aparece para a pessoa, com o motivo)."""
    fora = set(fora or ())
    saida = []
    for oc in ocorrencias or ():
        v = oc.get("vendedor")
        pessoa = v if v and v not in SEM_PESSOA else None
        resultado, motivo = oc.get("resultado"), _motivo_do_jogo(oc)
        individual = bool(pessoa) and pessoa not in fora
        if resultado == "fora" and pessoa and not individual:
            resultado, motivo = "time", motivo + "; fora da conta individual: só no número do time"
        elif resultado == "fora" and pessoa and oc.get("trabalhou") is False:
            resultado, motivo = "time", motivo + "; estava de folga no dia: fica com o time"
        elif oc.get("tipo") == "retomada" and pessoa and individual and oc.get("trabalhou") is False:
            # Retomada é do responsável no fim do dia do sumiço: de folga, nem o acerto nem a falta são dele (jogo v1.1)
            individual, motivo = False, motivo + "; o responsável estava de folga no dia: fica com o time"
        extra = {"como": oc["como"]} if oc.get("como") else {}
        saida.append(evento(oc.get("semana") or g.semana_de(oc.get("quando")), pessoa, oc.get("tipo"), oc.get("chat_id"),
                            oc.get("quando"), resultado, motivo, oc.get("peso", 1), individual, **extra))
    return saida


def _contar_itens(itens):
    feitos = sum(1 for x in itens.values() if x == "sim")
    return feitos, sum(1 for x in itens.values() if x in ("sim", "nao"))


def _motivo_roteiro(itens, fonte):
    feitos, aplic = _contar_itens(itens)
    sims = [NOMES_ITENS[i] for i in ITENS_ROTEIRO if itens.get(i) == "sim"]
    naos = [NOMES_ITENS[i] for i in ITENS_ROTEIRO if itens.get(i) == "nao"]
    texto = f"fez {feitos} de {aplic} passos" + (f" ({', '.join(sims)})" if sims else "")
    texto += f"; faltou: {', '.join(naos)}" if naos else ""
    return texto + {"ia": "; marcado pela IA", "unico": "; conversa só sua", "regra": "; pelas suas mensagens"}.get(fonte, "")


def _completar_roteiro(e):
    itens = e.get("itens") or {}
    e["feitos"], e["aplicaveis"] = _contar_itens(itens)
    e["contestavel_itens"] = [i for i in ITENS_ROTEIRO if itens.get(i) == "nao"]
    if e["vendedor"]:
        e["resultado"] = "ok" if e["feitos"] == e["aplicaveis"] else "fora"
    return e


def eventos_roteiro(chat_id, rpv, participacao_, fora=(), roteiro_conversa=None, quando_conversa=None):
    """Um evento "roteiro" por pessoa com passo que se aplicava (itens "sim"/"nao" da roteiro_por_vendedor), na semana da
    última mensagem dela na conversa, e um do time (vendedor None) com o checklist da conversa inteira, que é o que o
    time e a Visão Geral somam."""
    fora = set(fora or ())
    fonte = (rpv or {}).get("_fonte")
    pela_regra = set((rpv or {}).get("_regra") or ())   # quem a IA deixou fora da lista: julgado pela regra
    ultimas = [p.get("ultima") for p in (participacao_ or {}).values() if p.get("ultima")]
    fim = max(ultimas) if ultimas else _iso_quando(quando_conversa) if quando_conversa else None
    saida = []
    for v in sorted(k for k in (rpv or {}) if not k.startswith("_")):
        itens = {i: x for i, x in rpv[v].items() if i in ITENS_ROTEIRO and x in ("sim", "nao")}
        p = (participacao_ or {}).get(v) or {}
        quando = p.get("ultima") or p.get("primeira") or fim
        if not itens or not quando:
            continue
        fonte_v = "regra" if v in pela_regra else fonte
        e = evento(g.semana_de(quando), v, "roteiro", chat_id, quando, "ok", _motivo_roteiro(itens, fonte_v), 1,
                   v not in fora, itens=itens, fonte=fonte_v)
        saida.append(_completar_roteiro(e))
    conversa = {i: x for i, x in _valores_validos(g.roteiro_normal(roteiro_conversa or {})).items() if x in ("sim", "nao")}
    if conversa and fim:
        feitos, aplic = _contar_itens(conversa)
        e = evento(g.semana_de(fim), None, "roteiro", chat_id, fim, "time",
                   f"checklist da conversa: {feitos} de {aplic} passos", 1, False, itens=conversa, fonte="conversa")
        saida.append(_completar_roteiro(e))
    return saida


def eventos_vendas(credito, fora=()):
    """"venda" para quem fechou (sem dono: vendedor None e resultado "time") e "assistencia" para quem atendeu antes, na
    semana da data da venda."""
    fora = set(fora or ())
    saida = []
    for cid in sorted(credito or {}):
        c = credito[cid]
        dia = g._dia(c.get("data"))
        if not dia:
            continue
        semana = g.semana_de(dia)
        if c.get("fechou"):
            motivo = f"venda de {_dia_mes(dia)} " + ("pelo RevendaMais" if c.get("fonte") == "revendamais" else "registrada no painel")
            motivo += "; conferir: o RevendaMais e o painel trazem vendedores diferentes" if c.get("conferir") else ""
            saida.append(evento(semana, c["fechou"], "venda", cid, dia, "ok", motivo, 1, c["fechou"] not in fora,
                                conferir=bool(c.get("conferir")), fonte=c.get("fonte")))
        else:
            motivo = f"venda de {_dia_mes(dia)} sem dono: " + (
                "o nome do vendedor no RevendaMais casa com mais de uma pessoa (mapa de nomes)" if c.get("sem_dono")
                else "sem vendedor informado")
            saida.append(evento(semana, None, "venda", cid, dia, "time", motivo, 1, False, fonte=c.get("fonte")))
        for a in c.get("assistencias") or []:
            saida.append(evento(semana, a, "assistencia", cid, dia, "ok",
                                f"atendeu o cliente nos 30 dias antes da venda de {_dia_mes(dia)}", 1, a not in fora))
    return saida


# ── contestação (R7) ─────────────────────────────────────────────────────────────────────────────────────────────

def _curto(texto):
    return str(texto or "").strip()[:TEXTO_MAX] if isinstance(texto, str) else ""


def validar_contestacoes(dados):
    """dados/avaliacao_contestacoes.json: {"<id>": {"evento", "vendedor", "motivo", "criado_em", "status", "decidido_por",
    "decidido_em", "nota"}}. Motivo e nota com no máximo 300 caracteres; o que não é do formato sai."""
    saida = {}
    for k, c in (dados or {}).items() if isinstance(dados, dict) else ():
        if not isinstance(k, str) or not isinstance(c, dict):
            continue
        ev, vend, st = c.get("evento"), c.get("vendedor"), c.get("status")
        if not (isinstance(ev, str) and _RE_ID.match(ev) and isinstance(vend, str) and vend.strip()
                and st in STATUS_CONTESTACAO):
            continue
        saida[k] = {"evento": ev, "vendedor": vend, "motivo": _curto(c.get("motivo")),
                    "criado_em": str(c.get("criado_em") or "")[:19], "status": st,
                    "decidido_por": str(c.get("decidido_por") or "")[:80] or None,
                    "decidido_em": str(c.get("decidido_em") or "")[:19] or None, "nota": _curto(c.get("nota"))}
    return saida


def _aceitar(e):
    """Contestação aceita: a falta sai da pessoa (vai para o time); no checklist, saem os passos "nao"."""
    e["motivo"] = e.get("motivo", "") + "; corrigido por contestação aceita"
    if e["tipo"] == "roteiro":
        e["itens_original"] = dict(e.get("itens") or {})
        e["itens"] = {i: x for i, x in e["itens_original"].items() if x == "sim"}
        _completar_roteiro(e)
    elif e["resultado"] == "fora":
        e["resultado_original"], e["resultado"] = "fora", "time"
    return e


def aplicar_contestacoes(eventos, contestacoes):
    """Cópia dos eventos com a contestação de cada um ({"id", "status"}). Só vale a do próprio vendedor do evento; a
    aceita corrige o evento (uma vez só)."""
    cont = validar_contestacoes(contestacoes)
    por_evento = {}
    for k, c in sorted(cont.items(), key=lambda kc: (kc[1]["criado_em"], kc[0])):
        por_evento.setdefault(c["evento"], []).append((k, c))
    saida = []
    for e in eventos or ():
        e2 = dict(e)
        pedidos = [(k, c) for k, c in por_evento.get(e.get("id"), []) if c["vendedor"] == e.get("vendedor")]
        if pedidos and (e.get("contestacao") or {}).get("status") != "aceita":
            aceita = next(((k, c) for k, c in pedidos if c["status"] == "aceita"), None)
            k, c = aceita or pedidos[-1]
            e2["contestacao"] = {"id": k, "status": c["status"]}
            if aceita:
                _aceitar(e2)
        saida.append(e2)
    return saida


def prazo_contestacao(semana):
    """Até 7 dias depois de a semana fechar (a semana fecha na segunda seguinte, às 12h)."""
    return datetime.combine(g._dia(semana) + timedelta(days=7 + CONTESTACAO_DIAS), datetime.min.time()) + timedelta(hours=12)


def contestavel(e, agora):
    """Evento da própria pessoa, com falta (resultado "fora" ou passo "nao"), sem pedido feito e dentro do prazo."""
    if not e.get("vendedor") or not e.get("individual", True) or e.get("contestacao"):
        return False
    falta = e.get("resultado") == "fora" or (e.get("tipo") == "roteiro" and "nao" in (e.get("itens") or {}).values())
    agora = g._dt(agora)
    return bool(falta and agora and agora <= prazo_contestacao(e["semana"]))


# ── agregação semanal (spec 10) ──────────────────────────────────────────────────────────────────────────────────

def _atendimento_vazio():
    return {"feitos": 0, "aplicaveis": 0, "itens": {i: [0, 0] for i in ITENS_ROTEIRO}}


def _entrada_vazia():
    return {"resposta": [0, 0], "retomada": [0, 0], "atendimento": _atendimento_vazio(),
            "vendas": {"fechadas": 0, "assistencias": 0}, "esquecidos": 0, "abandonados": 0, "corrigida": False}


def _time_vazio():
    return {"resposta": [0, 0], "retomada": [0, 0], "atendimento": _atendimento_vazio(), "vendas": 0, "sem_dono": 0,
            "esquecidos": 0, "abandonados": 0}


def _somar_itens(at, itens):
    for i, x in (itens or {}).items():
        if i in at["itens"] and x in ("sim", "nao"):
            at["itens"][i][0] += x == "sim"
            at["itens"][i][1] += 1
            at["feitos"] += x == "sim"
            at["aplicaveis"] += 1


def _arredondar(par):
    return [round(x, 2) if isinstance(x, float) else x for x in par]


def entrada_da_pessoa(eventos):
    """Os itens de uma pessoa numa semana, a partir dos eventos dela (os "time" não contam)."""
    e = _entrada_vazia()
    msg = reg = 0
    for ev in eventos:
        if (ev.get("contestacao") or {}).get("status") == "aceita":
            e["corrigida"] = True
        tipo, peso = ev.get("tipo"), ev.get("peso", 1)
        if ev.get("resultado") == "time":
            continue
        if tipo == "resposta":
            e["resposta"][0] += peso
            e["resposta"][1] += peso
        elif tipo == "resposta_fora":
            e["resposta"][1] += peso
        elif tipo == "retomada":
            msg += ev.get("como") != "registro"
            reg += ev.get("como") == "registro"
            e["retomada"][1] += 1
        elif tipo == "retomada_fora":
            e["retomada"][1] += 1
        elif tipo == "esquecido":
            e["esquecidos"] += 1
        elif tipo == "abandonado":
            e["abandonados"] += 1
        elif tipo == "roteiro":
            _somar_itens(e["atendimento"], ev.get("itens"))
        elif tipo == "venda":
            e["vendas"]["fechadas"] += 1
        elif tipo == "assistencia":
            e["vendas"]["assistencias"] += 1
    e["retomada"][0] = msg + min(reg, msg // 2)   # registro sem mensagem: no máximo 1 a cada 2 (como no jogo)
    e["resposta"] = _arredondar(e["resposta"])
    return e


def entrada_do_time(eventos):
    """Os números do time numa semana: todos os eventos, de qualquer pessoa ou de ninguém (contestação não muda o time)."""
    e = _time_vazio()
    for ev in eventos:
        tipo, peso, ok = ev.get("tipo"), ev.get("peso", 1), ev.get("resultado") == "ok"
        if tipo in ("resposta", "resposta_fora"):
            e["resposta"][1] += peso
            e["resposta"][0] += peso if tipo == "resposta" and ok else 0
        elif tipo in ("retomada", "retomada_fora"):
            e["retomada"][1] += 1
            e["retomada"][0] += tipo == "retomada" and ok
        elif tipo == "esquecido":
            e["esquecidos"] += 1
        elif tipo == "abandonado":
            e["abandonados"] += 1
        elif tipo == "roteiro" and not ev.get("vendedor"):
            _somar_itens(e["atendimento"], ev.get("itens"))
        elif tipo == "venda":
            e["vendas"] += 1
            e["sem_dono"] += not ev.get("vendedor")
    e["resposta"] = _arredondar(e["resposta"])
    return e


def agregar(eventos):
    """{"vendedores": {nome: {semana: itens}}, "time": {semana: itens}} (formato da spec 10, sem os informativos que vêm
    da análise do jogo: ritmo, tempos da 1ª resposta, dias limpos etc. entram por `extras` no montar_bloco)."""
    por_pessoa, por_semana = {}, {}
    for ev in eventos or ():
        por_semana.setdefault(ev["semana"], []).append(ev)
        if ev.get("individual") and ev.get("vendedor"):
            por_pessoa.setdefault(ev["vendedor"], {}).setdefault(ev["semana"], []).append(ev)
    return {"vendedores": {v: {s: entrada_da_pessoa(evs) for s, evs in sem.items()} for v, sem in por_pessoa.items()},
            "time": {s: entrada_do_time(evs) for s, evs in por_semana.items()}}


def itens_do_jogo(eventos):
    """{(segunda, vendedor): {"resposta": [f, t], "retomada": [f, t]}}: os itens com estrela do jogo tirados da avaliação
    (gamificacao.calcular(..., itens=...)), para o jogo não contar de novo. `eventos`: os de eventos_do_jogo, já com as
    contestações aceitas (aplicar_contestacoes)."""
    return {(s, v): {"resposta": list(e["resposta"]), "retomada": list(e["retomada"])}
            for v, sem in agregar(eventos)["vendedores"].items() for s, e in sem.items()}


# ── estado congelado (dados/avaliacao_estado.json) ───────────────────────────────────────────────────────────────

def _estado_valido(estado):
    semanas = (estado or {}).get("semanas") if isinstance(estado, dict) else None
    return {"versao": VERSAO, "semanas": {k: dict(v) for k, v in (semanas or {}).items()
                                          if isinstance(k, str) and isinstance(v, dict)}}


def esquecer_conversas(estado, chats_atuais):
    """LGPD (exclusão a pedido do titular, scripts/excluir_titular.py): conversa que saiu da base sai também da memória
    congelada. Os eventos dela perdem o chat_id (os números da semana ficam: são agregados; o id do evento também, para a
    contestação) e o checklist do time daquela conversa sai."""
    est = _estado_valido(estado)
    atuais = set(chats_atuais or ())
    for s, reg in list(est["semanas"].items()):
        evs = reg.get("eventos") or []
        roteiro_time = reg.get("roteiro_time") or {}
        if any(e.get("chat_id") and e["chat_id"] not in atuais for e in evs) or any(k not in atuais for k in roteiro_time):
            est["semanas"][s] = {**reg, "roteiro_time": {k: v for k, v in roteiro_time.items() if k in atuais},
                                 "eventos": [dict(e, chat_id=None) if e.get("chat_id") and e["chat_id"] not in atuais else e
                                             for e in evs]}
    return est


def descontar_roteiro_congelado(eventos, estado):
    """Conversa que continua depois de uma semana fechada não conta o mesmo passo duas vezes: no evento "roteiro" de
    semana aberta saem os passos com o mesmo valor já contado (para a mesma pessoa e conversa) numa semana fechada.
    O "não" que uma contestação aceita tirou (itens_original) vale como já contado: a correção não se desfaz na semana
    seguinte."""
    est = _estado_valido(estado)
    contados = {}

    def contar(chave, itens):
        par = contados.setdefault(chave, {})
        for i, x in (itens or {}).items():
            par.setdefault(i, set()).add(x)
    for reg in est["semanas"].values():
        for e in reg.get("eventos") or []:
            if e.get("tipo") == "roteiro":
                contar((e.get("chat_id"), e.get("vendedor")), e.get("itens"))
                contar((e.get("chat_id"), e.get("vendedor")), e.get("itens_original"))
        for cid, itens in (reg.get("roteiro_time") or {}).items():
            contar((cid, None), itens)
    saida = []
    for e in eventos or ():
        par = contados.get((e.get("chat_id"), e.get("vendedor"))) if e.get("tipo") == "roteiro" else None
        if par and e["semana"] not in est["semanas"]:
            itens = {i: x for i, x in (e.get("itens") or {}).items() if x not in par.get(i, ())}
            if not itens:
                continue
            e = _completar_roteiro(dict(e, itens=itens))
        saida.append(e)
    return saida


TIPOS_TARDIOS = ("venda", "assistencia")   # chegam depois do fechamento (venda lançada ou ligada à conversa mais tarde)


def _chave_venda(e):
    """A venda conta uma vez por conversa na semana; a assistência, uma por pessoa e conversa (sem a data nem quem
    fechou: se mudarem depois, a semana fechada não ganha outra). Hash, como o id do evento (sem o chat_id aberto)."""
    return id_evento(e["semana"], e["tipo"], e.get("chat_id"), "", e.get("vendedor") if e["tipo"] == "assistencia" else "")


def _vendas_tardias(reg, evs):
    """Semana fechada: acrescenta só as vendas e assistências que ainda não estavam nela (marcadas "chegou_depois"),
    sem mexer no resto. Devolve o registro novo ou None se nada chegou. Semana congelada antes desta regra (sem
    "vendas_chaves"): as vendas desta rodada valem como já contadas (não conta duas vezes)."""
    tardios = [e for e in evs if e.get("tipo") in TIPOS_TARDIOS]
    if "vendas_chaves" not in reg:
        return {**reg, "vendas_chaves": sorted({_chave_venda(e) for e in tardios})}
    conhecidas = set(reg["vendas_chaves"])
    novos = [e for e in tardios if _chave_venda(e) not in conhecidas]
    if not novos:
        return None
    reg = {**reg, "eventos": list(reg.get("eventos") or []), "vendedores": dict(reg.get("vendedores") or {}),
           "time": dict(reg.get("time") or _time_vazio())}
    for e in novos:
        conhecidas.add(_chave_venda(e))
        e = dict(e, chegou_depois=True, motivo=(e.get("motivo") or "") + "; chegou depois de a semana fechar")
        if e["tipo"] == "venda":
            reg["time"]["vendas"] = reg["time"].get("vendas", 0) + 1
            reg["time"]["sem_dono"] = reg["time"].get("sem_dono", 0) + (not e.get("vendedor"))
        if e.get("vendedor") and e.get("individual"):
            reg["eventos"].append(e)
            linha = dict(reg["vendedores"].get(e["vendedor"]) or _entrada_vazia())
            vendas = dict(linha.get("vendas") or {"fechadas": 0, "assistencias": 0})
            vendas["fechadas" if e["tipo"] == "venda" else "assistencias"] += 1
            reg["vendedores"][e["vendedor"]] = {**linha, "vendas": vendas}
    reg["vendas_chaves"] = sorted(conhecidas)
    return reg


def congelar(estado, eventos, fechar, agora, contestacoes=None, semanas=SEMANAS, extras=None, extras_time=None):
    """Estado novo (puro: quem grava é o 03, com armazem.gravar_arquivo). `fechar`: as semanas que já podem fechar
    (gamificacao.semana_fechavel); semana fechada guarda itens, eventos e os informativos do jogo (`extras` e
    `extras_time`, como no montar_bloco) e não muda mais, a não ser por venda ou assistência que chegue depois (só
    acrescenta, marcada "chegou_depois"). Contestação aceita de evento numa semana fechada recalcula só aquela pessoa e
    marca "corrigida". Fica com as 12 semanas mais novas."""
    extras, extras_time = extras or {}, extras_time or {}
    est = _estado_valido(estado)
    agora = g._dt(agora) or datetime.now()
    aceitas = {k: c for k, c in validar_contestacoes(contestacoes).items() if c["status"] == "aceita"}
    atuais = descontar_roteiro_congelado(aplicar_contestacoes(eventos, aceitas), est)
    por_semana = {}
    for e in atuais:
        por_semana.setdefault(e["semana"], []).append(e)
    for s in sorted(est["semanas"]):
        tardio = _vendas_tardias(est["semanas"][s], por_semana.get(s, []))
        if tardio is not None:
            est["semanas"][s] = tardio
    for s in sorted({_iso_semana(x) for x in fechar or ()}):
        if s in est["semanas"]:
            continue
        evs = por_semana.get(s, [])
        ag = agregar(evs)
        # Guarda só o que a pessoa pode ver e contestar (eventos dela) e, do time, o checklist de cada conversa (para não
        # contar duas vezes): os números do time já ficam congelados em "time"
        est["semanas"][s] = {"fechada_em": g._iso_min(agora), "vendedores": {v: sem[s] for v, sem in sorted(ag["vendedores"].items())},
                             "time": ag["time"].get(s) or _time_vazio(),
                             "eventos": [e for e in evs if e.get("vendedor") and e.get("individual")],
                             "roteiro_time": {e["chat_id"]: e.get("itens") or {} for e in evs
                                              if e.get("tipo") == "roteiro" and not e.get("vendedor")},
                             "vendas_chaves": sorted({_chave_venda(e) for e in evs if e.get("tipo") in TIPOS_TARDIOS}),
                             "informativos": {v: dict(x) for (v, sx), x in sorted(extras.items()) if sx == s},
                             "informativos_time": dict(extras_time.get(s) or {})}
    for s, reg in est["semanas"].items():
        evs = reg.get("eventos") or []
        novos = aplicar_contestacoes(evs, aceitas)
        mudaram = sorted({b["vendedor"] for a, b in zip(evs, novos) if a != b and b.get("vendedor")})
        if not mudaram:
            continue
        reg = est["semanas"][s] = {**reg, "eventos": novos, "vendedores": dict(reg.get("vendedores") or {})}
        for v in mudaram:
            reg["vendedores"][v] = entrada_da_pessoa([e for e in novos if e.get("vendedor") == v and e.get("individual")])
        reg["correcoes"] = list(reg.get("correcoes") or []) + [{"vendedores": mudaram, "em": g._iso_min(agora)}]
    limite = (g.semana_de(agora) - timedelta(days=7 * semanas)).isoformat()
    manter = sorted(k for k in est["semanas"] if k >= limite)[-semanas:]
    est["semanas"] = {k: est["semanas"][k] for k in manter}
    return est


def montar_bloco(estado, eventos, semanas, agora, contestacoes=None, pessoas=None, extras=None, extras_time=None,
                 nomes_sem_dono=(), faixas=None, textos=None, semanas_eventos=SEMANAS_EVENTOS_NO_PAINEL):
    """O bloco `avaliacao` do data.js (spec 10). `semanas`: as 12 segundas mostradas (a atual primeiro). Semana fechada
    vem do estado (congelada); a aberta, dos eventos desta rodada. `pessoas`: quem aparece (os membros do time, sem quem
    está fora do jogo); sem a lista, todo mundo com evento. `extras`: {(nome, semana): {...}} e `extras_time`:
    {semana: {...}} com os informativos da análise do jogo (ritmo, t1_p50, dias_limpos, fila_noite...). Os eventos vão só
    das últimas `semanas_eventos` semanas, com "contestavel" e a contestação de cada um."""
    est = _estado_valido(estado)
    cont = validar_contestacoes(contestacoes)
    aceitas = {k: c for k, c in cont.items() if c["status"] == "aceita"}
    atuais = descontar_roteiro_congelado(aplicar_contestacoes(eventos, aceitas), est)
    ag = agregar(atuais)
    lista = [_iso_semana(s) for s in semanas]
    extras, extras_time = extras or {}, extras_time or {}
    if pessoas is None:
        pessoas = set(ag["vendedores"]) | {v for s in lista if s in est["semanas"] for v in est["semanas"][s].get("vendedores") or {}}
    eventos_vistos = []
    for s in lista[:semanas_eventos]:
        eventos_vistos += est["semanas"][s].get("eventos") or [] if s in est["semanas"] else [e for e in atuais if e["semana"] == s]
    eventos_vistos = aplicar_contestacoes(eventos_vistos, cont)
    vendedores = {}
    for v in sorted(pessoas):
        linhas = []
        for s in lista:
            fechada = s in est["semanas"]
            base = (est["semanas"][s].get("vendedores") or {}).get(v) if fechada else ag["vendedores"].get(v, {}).get(s)
            # Semana fechada: só os informativos congelados (sem misturar os da análise ao vivo, que mudam a cada rodada)
            informativos = ((est["semanas"][s].get("informativos") or {}).get(v) or {}) if fechada else extras.get((v, s), {})
            linha = {"inicio": s, "fechada": fechada, **(base or _entrada_vazia()), **informativos}
            linha["corrigida"] = bool((base or {}).get("corrigida"))
            linhas.append(linha)
        vendedores[v] = {
            "semanas": linhas,
            "eventos": [{**e, "contestavel": contestavel(e, agora)} for e in eventos_vistos if e.get("vendedor") == v],
            "contestacoes": [{"id": k, "evento": c["evento"], "status": c["status"]} for k, c in sorted(cont.items())
                             if c["vendedor"] == v]}
    time_ = [{"inicio": s, "fechada": s in est["semanas"],
              **((est["semanas"][s].get("time") if s in est["semanas"] else ag["time"].get(s)) or _time_vazio()),
              **((est["semanas"][s].get("informativos_time") or {}) if s in est["semanas"] else extras_time.get(s, {}))}
             for s in lista]
    return {"versao": VERSAO, "gerado_em": g._iso_min(g._dt(agora)), "semanas": lista,
            "regras": {"itens_roteiro": list(ITENS_ROTEIRO), "faixas": faixas or dict(FAIXAS),
                       "textos": textos or dict(TEXTOS), "contestacao_dias": CONTESTACAO_DIAS},
            "time": {"semanas": time_}, "vendedores": vendedores, "nomes_sem_dono": sorted(nomes_sem_dono or ())}
