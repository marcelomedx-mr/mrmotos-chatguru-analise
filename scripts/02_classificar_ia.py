# -*- coding: utf-8 -*-
"""
02_classificar_ia.py — Fase 1.5: Classificação das conversas com Gemini

Lê dados/conversas_processadas.json, manda cada conversa para o Gemini e grava
dados/classificacao_ia.json (chave = chat_id). O 03_analisar_conversas.py usa
essa classificação quando existe e cai nas regras de palavras-chave quando não.

Só conversas novas ou alteradas são enviadas (cache por hash do texto), então
rodar de novo após uma nova exportação do ChatGuru poupa as conversas inalteradas.
Nas alteradas, usa a classificação anterior + contexto recente + mensagens novas quando
isso economiza pelo menos 20% do texto. Correções no histórico e revisões periódicas usam tudo.

Uso:
    python 02_classificar_ia.py --estimar            # conta conversas pendentes, sem chamar a API
    python 02_classificar_ia.py --preparar-incremental  # prepara o cache atual, sem chamar a API
    python 02_classificar_ia.py --amostra 20         # piloto: 20 conversas em chamadas diretas
    python 02_classificar_ia.py                      # pendentes: até 500 em chamadas diretas paralelas (minutos);
                                                     # acima disso, Batch API (metade do preço, mas pode levar horas)
    python 02_classificar_ia.py --retomar            # espera os lotes já enviados terminarem e baixa o resultado

O lote não trava a atualização: o script envia e sai; cada rodada seguinte confere uma vez se ele
terminou (e classifica em chamadas diretas as conversas novas que não estão nele).

Código de saída (o atualizar.py mostra no painel): 0 = tudo classificado; 2 = parte ficou para a
próxima rodada (lote na fila do Google ou falhas pontuais); 1 = falhou tudo (chave, modelo, conexão); 4 = mais
pendentes que MRMOTOS_IA_LIMITE (a vigia passa 500 enquanto um lote espera o gerente): nada foi para a IA.
    python 02_classificar_ia.py --modelo gemini-3.8-flash

Requer: pip install google-genai   e   GEMINI_API_KEY no ambiente.
"""

import argparse
import hashlib
import importlib.util
import json
import os
import random
import re
import sys
import time
from collections import Counter
from datetime import datetime, timedelta

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
import operacao_local
import armazem  # classificação, conversas e transcrições também no dados/painel.db (spec 016, etapa 7b)
ECONOMIA_POR_CHAT = {}
MEMORIAS_POR_CHAT = {}
AUTORES_POR_CHAT = {}   # vendedores humanos de cada conversa pendente: confere o roteiro_por_vendedor da resposta
INPUT_PATH = os.path.join(BASE_DIR, "dados", "conversas_processadas.json")
OUTPUT_PATH = os.path.join(BASE_DIR, "dados", "classificacao_ia.json")
BATCH_STATE_PATH = os.path.join(BASE_DIR, "dados", "classificacao_ia_lote.json")
# "Atualizar agora" (spec 019): com MRMOTOS_IA_LIMITE, acima desse número de pendentes nada vai para a IA; o 02 sai com
# AGUARDANDO_CONFIRMACAO e grava o número em IA_AGUARDANDO_PATH, que a vigia lê para passar o limite em toda rodada até
# o gerente confirmar o lote (ou os pendentes caírem). Quando o 02 roda, o arquivo sai.
VAR_LIMITE_IA = "MRMOTOS_IA_LIMITE"
AGUARDANDO_CONFIRMACAO = 4
IA_AGUARDANDO_PATH = os.path.join(BASE_DIR, "dados", "ia_aguardando.json")

MODELO_PADRAO = "gemini-3.8-flash"
NIVEL_RACIOCINIO = "low"        # low | medium | high — classificação rende bem em low
MAX_BYTES_POR_LOTE = 15_000_000  # lote inline aceita até 20 MB; margem de segurança
# Tier 1 do Gemini: 3M tokens enfileirados somando os lotes ativos (22/09/2026).
# Medido na v2: ~1.820 tokens de entrada por conversa (prompt + schema ≈ 1.400 + conversa). A v3 tem
# prompt + schema 1,77× maior (≈ 2.500): estimativa até medir de novo com resumo_tokens(). O texto v3.1
# (REVISAO_PROMPT) deixou prompt + schema 1,23× maior em caracteres (14.083 caracteres ≈ 3.100 tokens). A v3.2
# (checklist por vendedor e régua) foi a 16.581 caracteres, 1,18× (≈ 3.650; arredondado para cima). Um teste confere.
MAX_TOKENS_POR_LOTE = 2_500_000
TOKENS_FIXOS_POR_REQUISICAO = 3_700
# Até isso, chamadas diretas em paralelo (minutos); o Batch API custa metade, mas a fila pode levar
# horas: fica para reclassificações grandes (ex.: nova versão do prompt)
LIMITE_CHAMADA_DIRETA = 500
CHAMADAS_PARALELAS = 8
VERSAO_PROMPT = "v3"  # mude ao alterar o prompt/schema para reclassificar tudo
# Revisão do texto do prompt (SYSTEM_PROMPT e pedido incremental). Fica FORA do hash: um texto melhor vale para as
# PRÓXIMAS classificações sem reclassificar (pagar de novo) as antigas. O registrar() grava em cada classificação
# qual texto a fez; as gravadas antes desta constante não têm o campo (foram da "v3").
# v3.1 (2026-11-08): resposta humana x automática, estágio mais avançado, desempate do gargalo, forma de pagamento.
# v3.2 (2026-11-08, spec 018): checklist por vendedor (roteiro_por_vendedor, campo OPCIONAL: as antigas sem ele seguem
# válidas) e régua com exemplos (3, 6, 8, 10) para cordialidade e clareza.
REVISAO_PROMPT = "v3.2"
# Conversa do SellFlux (Chat_ID sf_…) só vai para a IA depois de 30 min sem mensagem nova (spec 010). O leitor roda a
# cada 10 min: sem a espera, cada mensagem de uma conversa em andamento pagaria uma classificação nova.
ESPERA_SELLFLUX_MIN = 30


def esperando_sellflux(conv, agora=None):
    """Conversa do SellFlux com mensagem há menos de ESPERA_SELLFLUX_MIN: fica para uma rodada seguinte (o leitor
    avisa quando ela completa a espera). As do ChatGuru não esperam. Não muda o texto nem o hash da conversa."""
    if not str(conv.get('chat_id') or '').startswith('sf_'):
        return False
    try:
        ultima = datetime.strptime(conv.get('metricas', {}).get('ultima_mensagem_iso') or '', "%Y-%m-%dT%H:%M")
    except ValueError:
        return False
    return (agora or datetime.now()) - ultima < timedelta(minutes=ESPERA_SELLFLUX_MIN)
MAX_ATUALIZACOES_INCREMENTAIS = 4  # a próxima relê o histórico para limitar erros acumulados
MENSAGENS_DE_CONTEXTO = 6
# v3 (09/2026): critérios de compra, moto do cliente, roteiro do atendimento, financeira, objeção +
# resposta do vendedor, evidência e mensagem de retomada. O painel aceita classificações v2 enquanto
# a reclassificação (em lote, ~US$ 5–8 para a base toda) não termina.

# ──────────────────────────────────────────────
# PROMPT E SCHEMA
# ──────────────────────────────────────────────

SYSTEM_PROMPT = """Você analisa conversas da MR Motos, loja de motos seminovas em Goiânia (GO) que vende para todo o Brasil. As conversas vêm do WhatsApp (pelo ChatGuru) e do Instagram (pelo SellFlux); o cabeçalho "Nome do chat no ChatGuru" vale para as duas origens. "LEAD" é o cliente; os demais autores são da loja.

Seu trabalho é classificar UMA conversa para um painel gerencial de vendas. Responda só com o JSON pedido, em português.

Como ler a conversa:
- [mensagem automática] é template, robô (inclusive "IA SellFlux") ou disparo automático: NÃO é resposta humana.
- Mídia sem texto do vendedor ([imagem], [vídeo], [áudio], [documento] etc.) NÃO conta, sozinha, como resposta humana. [áudio transcrito] traz o que foi falado e vale como fala de quem enviou.
- [não entregue]: o envio falhou e o cliente não recebeu; NÃO é resposta.
- Fala humana (ou resposta humana) = mensagem de uma pessoa, o cliente ou um vendedor: texto, áudio transcrito ou, do cliente, também mídia. Não contam: mensagem automática, mídia sem texto do vendedor e mensagem não entregue.
- No Instagram, as respostas que a equipe digitou no app do Instagram podem não aparecer (quando aparecem, vêm como "Equipe (app do Instagram)"). Se as falas do cliente mostram que ele recebeu uma resposta que não está na conversa, considere que houve atendimento humano, sem inventar o que foi dito.

Regras de classificação:

estagio_funil — o ponto MAIS AVANÇADO que a conversa atingiu em algum momento (não o último assunto):
- sem_atendimento: nenhum vendedor humano respondeu (só mensagens automáticas, mídia sem texto, mensagens não entregues ou nada).
- primeiro_contato: um vendedor humano respondeu, mas só com saudação; nada foi entendido sobre o cliente. Só mensagem automática, sem vendedor humano, é sem_atendimento.
- sondagem: o vendedor entendeu o que o cliente quer (modelo, forma de pagamento), sem apresentar valor.
- simulacao: houve coleta de dados/CPF ou simulação de financiamento, ainda sem preço ou parcela concretos enviados ao cliente.
- proposta: a loja enviou preço, parcela ou condição concreta para uma moto (ex.: "fica R$ 32.900", "entrada de 5 mil + 36x de 1.100"). Valor concreto enviado = proposta, mesmo que a conversa tenha parado logo depois; resultado de simulação com parcela enviada também é proposta.
- negociacao: houve contraproposta, pedido de desconto, avaliação da moto de troca ou discussão de condições (entrada, prazo, parcela). "Vou pensar" ou aceite sem ação concreta também é negociacao.
- fechamento: evidência clara de venda: sinal, Pix ou pagamento feito; "fechado" confirmando o negócio; documentação/transferência; ou entrega/retirada agendada da moto comprada. Na dúvida entre negociacao e fechamento, use negociacao.

gargalo — o principal motivo de a venda não ter avançado (venda fechada = VENDA_FECHADA, só com estagio_funil fechamento).
1) Quando o CLIENTE dá o motivo, o motivo dele vence (mesmo que depois ele tenha sumido ou ficado sem resposta). Vale também a loja dizer que não tem a moto (SEM_ESTOQUE) ou que o crédito foi negado (FIN_REPROVADO):
- SEM_ESTOQUE: a moto desejada não está disponível / já foi vendida.
- PRECO_ALTO: cliente achou caro ou o valor ficou fora do orçamento.
- SEM_ENTRADA: faltou valor de entrada.
- FIN_REPROVADO: crédito/financiamento negado.
- COND_PAGTO: forma de pagamento desejada não é aceita (parcelamento, cartão etc.).
- AVALIACAO_TROCA: não houve acordo sobre a moto/veículo dado na troca.
- FRETE_DISTANCIA: frete, entrega ou distância impediram.
- CONSORCIO: cliente queria usar consórcio/carta de crédito.
- COMPROU_OUTRO_LUGAR: cliente disse que comprou em outro lugar ou desistiu por outra oferta.
- APENAS_CONSULTA: cliente só estava pesquisando/sem intenção de compra agora.
- SEM_INTERESSE: cliente disse que perdeu o interesse.
2) Sem motivo dito, desempate pela ÚLTIMA fala humana da conversa (mensagem automática, mídia sem texto do vendedor e mensagem não entregue não contam):
- SEM_RESPOSTA_VEND: nenhum vendedor humano respondeu (só mensagens automáticas ou nada).
- VEND_NAO_SEGUIU: a ÚLTIMA fala humana é do CLIENTE e ficou sem retorno; ou o vendedor deixou sem resposta uma pergunta/pedido do cliente e a conversa parou ali.
- SEM_RESPOSTA_LEAD: a ÚLTIMA fala humana é do VENDEDOR, que respondeu o que o cliente pediu, e o cliente sumiu sem dar motivo. Falta de follow-up do vendedor NÃO muda o gargalo (é medida à parte, em roteiro.fez_follow_up).
- NAO_IDENTIFICADO: só quando nada disso dá para afirmar; prefira o desempate acima.
Se o cliente quer VENDER ou consignar a moto dele para a loja, classifique o funil e o gargalo do mesmo jeito, do ponto de vista dessa negociação.

forma_pagamento — a forma que o CLIENTE quer usar (não a que a loja ofereceu):
- Financiamento: pediu simulação, parcelas ou financiamento.
- À vista: à vista, Pix ou dinheiro.
- Cartão: cartão de crédito ou débito.
- Consórcio: consórcio ou carta de crédito.
- Oferece moto ou carro na troca: Financiamento + Troca, À vista + Troca ou Cartão + Troca; Troca quando só a troca foi citada, sem dizer como paga a diferença.
- Não identificada: só quando a conversa não indica nenhuma forma.

interesse — a moto principal que o cliente quer (ou quer vender, se tipo_negocio for venda_para_loja/consignacao). marca e modelo como escritos normalmente (ex.: "Yamaha", "MT-07"). Use null quando não der para saber. ano: ano/modelo citado (ex.: "2022" ou "2021/2022") ou null.

qualidade do atendimento (notas inteiras de 0 a 10; use 0 nas três se nenhum vendedor humano respondeu; com troca de vendedor, avalie o atendimento inteiro):
- cordialidade: educação, apresentação, tom. Régua: 3 = seco ou ríspido, sem cumprimento, ignora o que o cliente disse; 6 = educado, mas frio: só responde, sem cumprimento nem nome; 8 = cumprimenta, trata o cliente pelo nome ou com gentileza, agradece, tom amistoso do começo ao fim; 10 = tudo do 8 e ainda acolhe a dúvida, a pressa ou a reclamação do cliente com empatia, sem exagero.
- proatividade: fez perguntas de qualificação, mandou fotos/vídeos/detalhes, ofereceu alternativas quando não tinha a moto, fez follow-up, puxou para o fechamento.
- clareza: respondeu exatamente o que foi perguntado, com valores e condições claros. Régua: 3 = não responde o que foi perguntado, ou responde confuso ou contraditório; 6 = responde em parte ou vago ("tem sim", "depende"), sem o valor ou a condição pedidos; 8 = responde o que foi perguntado, com o preço ou a condição pedidos, em poucas mensagens; 10 = tudo do 8, completo e organizado (valor, entrada, parcelas, ano/km ou próximo passo), sem deixar pergunta sem resposta.
Nota entre dois pontos da régua fica entre eles. Não avalie tempo de resposta — ele é medido à parte.

prioridade_retomada — vale a pena o vendedor voltar a chamar esse cliente hoje?
- alta: cliente com intenção clara de compra que ficou sem retorno ou parou perto de fechar.
- media: cliente qualificado que esfriou, ou que pode ser atendido com outra moto.
- baixa: pouca chance, mas não descartado.
- nenhuma: venda fechada, cliente comprou em outro lugar, sem interesse, ou sem nada a oferecer.

resumo: 1 a 3 frases objetivas sobre o que aconteceu (o que o cliente queria, o que a loja ofereceu, como terminou).
proximo_passo: uma ação concreta para o vendedor (ex.: "Enviar opções de MT-07 2021-2023 até R$ 45 mil com simulação em 48x"). Se nada a fazer, escreva "Nenhuma ação".
comentario_atendimento: uma frase apontando o principal acerto ou falha do vendedor.
cidade_lead: cidade/UF que o CLIENTE disse morar ou de onde fala, ou null. Ignore menções da própria loja a Goiânia.

evidencia: trecho curto e LITERAL da conversa (até 200 caracteres, pode juntar duas falas com " / ") que sustenta o estagio_funil e o gargalo escolhidos. Nunca invente.

criterios — o que o CLIENTE disse sobre o que pode pagar (valores em reais, números sem símbolo; null quando não disse; nunca chute):
- orcamento_max: valor total máximo da moto. entrada: quanto tem de entrada (sem contar moto na troca). parcela_max: parcela mensal máxima. ano_minimo: ano mais antigo que aceita.

moto_do_cliente — a moto que o CLIENTE oferece para a loja (quer vender, consignar ou dar na troca); todos null se não ofereceu nenhuma. km em número inteiro. valor_pedido: quanto o cliente quer por ela. valor_oferecido_loja: quanto a loja ofereceu/avaliou.

roteiro — o que o VENDEDOR fez, cada item "sim", "nao" ou "nao_se_aplica" (use nao_se_aplica quando não houve atendimento humano ou a situação não pediu):
- se_apresentou: disse o nome e que é da MR Motos.
- qualificou_pagamento: descobriu como o cliente quer pagar (financiamento, à vista, troca, entrada).
- apresentou_a_moto: mandou fotos, vídeo, km, estado ou detalhes da moto pedida.
- ofereceu_simulacao: ofereceu ou fez simulação de financiamento (nao_se_aplica se o cliente vai pagar à vista).
- ofereceu_alternativa: sugeriu outra moto quando a pedida não servia ou não havia (nao_se_aplica se a pedida servia).
- convidou_visita: convidou para ver a moto, test ride ou vídeo-chamada.
- pediu_fechamento: propôs sinal, reserva ou fechamento.
- fez_follow_up: voltou a chamar quando o cliente parou de responder (nao_se_aplica se o cliente não sumiu).

roteiro_por_vendedor — o mesmo roteiro separado por vendedor, para cada um responder pelo que fez: um item para cada vendedor humano que escreveu na conversa (inclusive "Equipe (app do Instagram)"), com "vendedor" igual ao nome do autor exatamente como aparece na conversa e os mesmos 8 itens. Marque só o que AQUELE vendedor fez nas mensagens dele: "sim" se ele fez; "nao" se a situação pedia enquanto ele atendia e ele não fez; "nao_se_aplica" se não pedia (ex.: o pagamento já tinha sido qualificado por outro vendedor). Mensagem automática não conta para ninguém; LEAD e robôs não entram. Cada "sim" do roteiro é "sim" de quem o fez. Sem vendedor humano, lista vazia.

financeira: banco ou financeira citado na análise de crédito (ex.: "Santander", "BV", "Omni", "Itaú"), ou null.

objecao — a principal objeção que o CLIENTE levantou: PRECO (achou caro), ENTRADA (falta entrada), PARCELA (parcela alta), CREDITO (medo/negativa de crédito), TROCA (avaliação da moto dele), FRETE (distância/entrega), CONFIANCA (medo de golpe, procedência, documentação), PRAZO_DECISAO (vai pensar, falar com alguém), OUTRA, NENHUMA.
resposta_objecao: trecho LITERAL da resposta do vendedor a essa objeção (até 300 caracteres), ou "" se não respondeu ou não houve objeção.
objecao_contornada: true se, depois da resposta do vendedor, o cliente seguiu na negociação (pediu proposta, simulação, visita, fez contraproposta ou fechou); false caso contrário.

mensagem_retomada: a mensagem de WhatsApp que o vendedor deve mandar AGORA para retomar ou avançar esta conversa, escrita como ele escreveria (tom cordial e direto, até 3 frases, pode usar o primeiro nome do cliente). Se a última mensagem é do cliente, responda a ela. Não invente preço, condição, estoque, prazo ou dado que não esteja na conversa; não use colchetes nem campos para preencher. Se não há o que fazer (venda fechada, sem interesse, comprou em outro lugar), deixe vazio."""

CATEGORIAS = ["Naked", "Esportiva", "Trail/Adventure", "Custom/Cruiser", "Scooter", "Street/Urbana", "Não identificada"]
OBJECOES = ["PRECO", "ENTRADA", "PARCELA", "CREDITO", "TROCA", "FRETE", "CONFIANCA", "PRAZO_DECISAO", "OUTRA", "NENHUMA"]
ITENS_ROTEIRO = ["se_apresentou", "qualificou_pagamento", "apresentou_a_moto", "ofereceu_simulacao",
                 "ofereceu_alternativa", "convidou_visita", "pediu_fechamento", "fez_follow_up"]
VALORES_ROTEIRO = ["sim", "nao", "nao_se_aplica"]
GARGALOS = [
    "VENDA_FECHADA", "SEM_RESPOSTA_VEND", "VEND_NAO_SEGUIU", "SEM_RESPOSTA_LEAD", "SEM_ESTOQUE",
    "PRECO_ALTO", "SEM_ENTRADA", "FIN_REPROVADO", "COND_PAGTO", "AVALIACAO_TROCA", "FRETE_DISTANCIA",
    "CONSORCIO", "COMPROU_OUTRO_LUGAR", "APENAS_CONSULTA", "SEM_INTERESSE", "NAO_IDENTIFICADO",
]
FORMAS_PAGTO = [
    "Financiamento", "Financiamento + Troca", "À vista", "À vista + Troca", "Troca",
    "Cartão", "Cartão + Troca", "Consórcio", "Não identificada",
]


def _nullable(tipo):
    return {"type": [tipo, "null"]}


def _objeto(campos):
    return {"type": "object", "properties": campos, "required": list(campos), "additionalProperties": False}


OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "tipo_negocio": {"type": "string", "enum": ["compra", "venda_para_loja", "consignacao", "troca", "outro"]},
        "estagio_funil": {"type": "string", "enum": [
            "sem_atendimento", "primeiro_contato", "sondagem", "simulacao", "proposta", "negociacao", "fechamento"]},
        "gargalo": {"type": "string", "enum": GARGALOS},
        "gargalo_descricao": {"type": "string"},
        "interesse": {
            "type": "object",
            "properties": {
                "marca": _nullable("string"),
                "modelo": _nullable("string"),
                "ano": _nullable("string"),
                "categoria": {"type": "string", "enum": CATEGORIAS},
            },
            "required": ["marca", "modelo", "ano", "categoria"],
            "additionalProperties": False,
        },
        "forma_pagamento": {"type": "string", "enum": FORMAS_PAGTO},
        "financiamento_status": {"type": "string", "enum": ["nao_solicitado", "em_analise", "aprovado", "reprovado"]},
        "urgencia": {"type": "string", "enum": ["Alta", "Média", "Baixa", "Muito Baixa"]},
        "sentimento": {"type": "string", "enum": ["Positivo", "Neutro", "Negativo", "Frustrado"]},
        "cidade_lead": _nullable("string"),
        "cordialidade": {"type": "integer", "minimum": 0, "maximum": 10},
        "proatividade": {"type": "integer", "minimum": 0, "maximum": 10},
        "clareza": {"type": "integer", "minimum": 0, "maximum": 10},
        "comentario_atendimento": {"type": "string"},
        "prioridade_retomada": {"type": "string", "enum": ["alta", "media", "baixa", "nenhuma"]},
        "resumo": {"type": "string"},
        "proximo_passo": {"type": "string"},
        "evidencia": {"type": "string"},
        "criterios": _objeto({"orcamento_max": _nullable("number"), "entrada": _nullable("number"),
                              "parcela_max": _nullable("number"), "ano_minimo": _nullable("integer")}),
        "moto_do_cliente": _objeto({"marca": _nullable("string"), "modelo": _nullable("string"), "ano": _nullable("string"),
                                    "km": _nullable("integer"), "valor_pedido": _nullable("number"),
                                    "valor_oferecido_loja": _nullable("number")}),
        "roteiro": _objeto({k: {"type": "string", "enum": VALORES_ROTEIRO} for k in ITENS_ROTEIRO}),
        # v3.2 (spec 018): OPCIONAL, fora do "required" — classificação antiga sem ele continua válida (não é paga de
        # novo). Quando vem, sanear_roteiro_por_vendedor() descarta o que não serve sem recusar a resposta.
        "roteiro_por_vendedor": {"type": "array", "items": _objeto(
            {"vendedor": {"type": "string"}, **{k: {"type": "string", "enum": VALORES_ROTEIRO} for k in ITENS_ROTEIRO}})},
        "financeira": _nullable("string"),
        "objecao": {"type": "string", "enum": OBJECOES},
        "resposta_objecao": {"type": "string"},
        "objecao_contornada": {"type": "boolean"},
        "mensagem_retomada": {"type": "string"},
    },
    "required": [
        "tipo_negocio", "estagio_funil", "gargalo", "gargalo_descricao", "interesse", "forma_pagamento",
        "financiamento_status", "urgencia", "sentimento", "cidade_lead", "cordialidade", "proatividade",
        "clareza", "comentario_atendimento", "prioridade_retomada", "resumo", "proximo_passo",
        "evidencia", "criterios", "moto_do_cliente", "roteiro", "financeira", "objecao", "resposta_objecao",
        "objecao_contornada", "mensagem_retomada",
    ],
    "additionalProperties": False,
}

MIDIA = {"image": "imagem", "audio": "áudio", "video": "vídeo", "document": "documento",
         "sticker": "figurinha", "location": "localização", "vcard": "contato"}


# ──────────────────────────────────────────────
# MONTAGEM DAS REQUISIÇÕES
# ──────────────────────────────────────────────

RE_CPF = re.compile(r'\b\d{3}[.\s]?\d{3}[.\s]?\d{3}[-.\s]?\d{2}\b')
RE_DATA_NASC = re.compile(r'\b\d{2}[./-]\d{2}[./-](19|20)\d{2}\b')
RE_TELEFONE = re.compile(r'(\+?55\s?)?\(?\b\d{2}\)?\s?9?\d{4}[-\s]?\d{4}\b')


TRANSCRICOES_PATH = os.path.join(BASE_DIR, "dados", "transcricoes.json")


def _carregar_transcricoes():
    """Transcrições feitas pelo 00_audios.py; chave = nome do arquivo no link do áudio."""
    return {k: v["texto"] for k, v in armazem.ler_rodada(TRANSCRICOES_PATH, {}).items()
            if v.get("texto") and v["texto"] != "[sem fala]"}


TRANSCRICOES = _carregar_transcricoes()


def chave_audio(link):
    """Igual à do 00_audios: nome do arquivo no link; no Instagram (sem nome de arquivo), o asset_id."""
    nome = (link or "").split("?")[0].rsplit("/", 1)[-1]
    if nome:
        return nome
    m = re.search(r"[?&]asset_id=(\d+)", link or "")
    return f"ig_{m.group(1)}" if m else ""


def mascarar_dados_pessoais(texto):
    """LGPD: CPF, datas completas e telefones não são necessários para classificar."""
    texto = RE_CPF.sub('[CPF]', texto)
    texto = RE_DATA_NASC.sub('[DATA]', texto)
    return RE_TELEFONE.sub('[TELEFONE]', texto)


def formatar_conversa(conv, data_referencia):
    """Transcrição compacta: [dd/mm HH:MM] AUTOR: texto (dados pessoais mascarados)"""
    linhas = []
    for m in conv['mensagens']:
        try:
            dt = datetime.strptime(m['criado_em'], "%d-%m-%Y %H:%M:%S").strftime("%d/%m/%y %H:%M")
        except (ValueError, TypeError):
            dt = "??"
        autor = "LEAD" if m['is_lead'] else (m['autor'] or "VENDEDOR")
        partes = []
        transcricao = TRANSCRICOES.get(chave_audio(m.get('link'))) if m['tipo'] == 'audio' else None
        if m['tipo'] == 'template':
            partes.append("[mensagem automática]")
        elif transcricao:
            partes.append(f"[áudio transcrito] {mascarar_dados_pessoais(transcricao)}")
        elif m['tipo'] in MIDIA:
            partes.append(f"[{MIDIA[m['tipo']]}]")
        if m.get('status') == 'Erro':
            partes.append("[não entregue]")
        if m.get('texto'):
            partes.append(mascarar_dados_pessoais(m['texto']))
        if partes:
            linhas.append(f"[{dt}] {autor}: {' '.join(partes)}")
    return (
        f"Data da exportação: {data_referencia}\n"
        f"Nome do chat no ChatGuru: {conv['chat_name']}\n"
        f"DDD do cliente: {ddd_do_telefone(conv['phone'])}\n\n"
        "Conversa:\n" + "\n".join(linhas)
    )


def ddd_do_telefone(phone):
    digitos = re.sub(r'\D', '', phone or '')
    if digitos.startswith('55') and len(digitos) >= 12:
        return digitos[2:4]
    return 'estrangeiro' if digitos else 'desconhecido'


def hash_conversa(texto, modelo):
    # A 1ª linha ("Data da exportação") muda a cada exportação sem que a conversa mude;
    # fica fora do hash para não reclassificar tudo a cada novo CSV.
    conteudo = texto.split("\n", 1)[1] if texto.startswith("Data da exportação:") else texto
    return hashlib.sha256(f"{VERSAO_PROMPT}|{modelo}|{conteudo}".encode("utf-8")).hexdigest()[:16]


def memoria_conversa(conv, atualizacoes=0):
    """Marca o trecho coberto pela classificação; só avança junto de uma resposta válida."""
    return {"quantidade_mensagens": len(conv["mensagens"]), "versao_prompt": VERSAO_PROMPT,
            "atualizacoes": atualizacoes}


def autores_humanos(mensagens):
    """Quem da loja escreveu de verdade, na ordem em que aparece (a mesma regra do responsável em
    operacao_local.papeis_atendimento): sem o cliente, sem mensagem automática, sem envio que falhou e sem autor vazio."""
    return list(dict.fromkeys(m['autor'] for m in mensagens if not m.get('is_lead') and m.get('tipo') != 'template'
                              and m.get('status') != 'Erro' and m.get('autor') and m['autor'] not in ('N/D', 'LEAD')))


def _vendedores_no_roteiro(classificacao):
    return {e.get("vendedor") for e in (classificacao or {}).get("roteiro_por_vendedor") or [] if isinstance(e, dict)}


REVISAO_DO_ROTEIRO_POR_VENDEDOR = "v3.2"   # a primeira revisão do prompt que pede o checklist por vendedor


def _revisao_antes_de(revisao, alvo=REVISAO_DO_ROTEIRO_POR_VENDEDOR):
    """A classificação salva é de uma revisão do prompt anterior a `alvo`? Sem revisao_prompt = v3; fora do formato
    vN.N, conta como anterior."""
    def numeros(r):
        achado = re.fullmatch(r"v(\d+(?:\.\d+)*)", str(r or "v3").strip())
        return tuple(int(x) for x in achado.group(1).split(".")) if achado else None
    atual = numeros(revisao)
    return atual is None or atual < numeros(alvo)


def preparar_requisicao(conv, data_ref, modelo, atual):
    """Resumo anterior + contexto recente + novidades, se o prefixo antigo continua idêntico.
    O hash usado pelo cache continua sendo o do histórico COMPLETO, nunca o do resumo enviado."""
    completo = formatar_conversa(conv, data_ref)
    memoria = (atual or {}).get("memoria") or {}
    n = memoria.get("quantidade_mensagens")
    rodadas = memoria.get("atualizacoes", 0)
    if (not isinstance(n, int) or isinstance(n, bool) or not 0 < n < len(conv["mensagens"])
            or not isinstance(rodadas, int) or not 0 <= rodadas < MAX_ATUALIZACOES_INCREMENTAIS
            or memoria.get("versao_prompt") != VERSAO_PROMPT or atual.get("modelo") != modelo
            or validar(atual.get("classificacao"))):
        return completo, memoria_conversa(conv)

    prefixo = dict(conv, mensagens=conv["mensagens"][:n])
    if hash_conversa(formatar_conversa(prefixo, data_ref), modelo) != atual.get("hash"):
        # Correção, mensagem antiga inserida/reordenada, transcrição nova ou metadados alterados.
        return completo, memoria_conversa(conv)
    if _revisao_antes_de(atual.get("revisao_prompt")) and \
            set(autores_humanos(conv["mensagens"][:n])) - _vendedores_no_roteiro(atual["classificacao"]):
        # Checklist por vendedor (v3.2): a classificação de antes da v3.2 não diz o que cada vendedor que já escreveu
        # fez; só o histórico mostra (a conversa já ia para a IA de todo jeito). Uma vez só: depois da v3.2 vale a
        # lista parcial (a IA pode pular quem mandou uma mensagem só e o saneamento tira nome que não bate); senão
        # a conversa iria inteira para a IA a cada mensagem nova, para sempre.
        return completo, memoria_conversa(conv)

    contexto = formatar_conversa(dict(conv, mensagens=conv["mensagens"][max(0, n - MENSAGENS_DE_CONTEXTO):n]), data_ref)
    novas = formatar_conversa(dict(conv, mensagens=conv["mensagens"][n:]), data_ref)
    estado = mascarar_dados_pessoais(json.dumps(atual["classificacao"], ensure_ascii=False, separators=(",", ":")))
    texto = (
        "Atualize a classificação da MESMA conversa usando o estado anterior e as mensagens novas.\n"
        "O estado anterior resume o histórico e pode conter interpretações: não o trate como fala literal. "
        "Mantenha os fatos anteriores que continuam válidos; corrija-os se as novas falas os contradizem. "
        "Avalie o atendimento inteiro, não só as novidades. O estágio é o mais avançado já atingido. "
        "Reaplique as regras atuais a estagio_funil, gargalo e forma_pagamento: o estado anterior pode ter seguido "
        "regras antigas, e o gargalo muda quando as novas falas trazem o motivo do cliente ou mudam a última fala humana. "
        "Em roteiro_por_vendedor, mantenha os vendedores do estado anterior e atualize ou inclua quem escreveu abaixo. "
        "Para evidência e resposta_objecao, use apenas falas literais abaixo ou citações já registradas "
        "nesses campos do estado anterior. Não invente falas. Retorne o JSON completo do schema.\n\n"
        f"Estado anterior (cobre {n} mensagens):\n{estado}\n\n"
        "Contexto recente JÁ analisado (não são mensagens novas):\n" + contexto.split("Conversa:\n", 1)[1]
        + "\n\nMensagens NOVAS:\n" + novas
    )
    # Em chats curtos, o resumo custa mais que o histórico. Exige economia de pelo menos 20%.
    if len(texto) > len(completo) * 0.8:
        return completo, memoria_conversa(conv)
    return texto, memoria_conversa(conv, rodadas + 1)


def config_requisicao():
    from google.genai import types
    # O Batch API ignora response_json_schema (testado em 22/09/2026: 1.790 de 1.790
    # respostas fora do formato). response_schema (formato OpenAPI do Gemini) é respeitado.
    schema = types.Schema.from_json_schema(json_schema=types.JSONSchema(**OUTPUT_SCHEMA), api_option="GEMINI_API")
    return {
        "system_instruction": SYSTEM_PROMPT,
        "response_mime_type": "application/json",
        "response_schema": schema,
        "thinking_config": {"thinking_level": NIVEL_RACIOCINIO},
        "max_output_tokens": 8192,
    }


def validar(dados, schema=OUTPUT_SCHEMA, caminho=""):
    """Confere campos obrigatórios, enums e tipos. Retorna a lista de problemas.
    Campo opcional (fora do "required", como roteiro_por_vendedor) não vira problema: a classificação antiga sem ele
    continua válida (senão perdia a memória e o modo incremental). O que vem nele é conferido e saneado por
    sanear_roteiro_por_vendedor(), na leitura da resposta."""
    if not isinstance(dados, dict):
        return [f"{caminho or 'resposta'} não é objeto"]
    problemas = []
    for campo in schema["required"]:
        if campo not in dados:
            problemas.append(f"falta {caminho}{campo}")
            continue
        regra, valor = schema["properties"][campo], dados[campo]
        tipos = regra.get("type")
        tipos = tipos if isinstance(tipos, list) else [tipos]
        if valor is None:
            if "null" not in tipos:
                problemas.append(f"{caminho}{campo} nulo")
        elif "object" in tipos:
            problemas += validar(valor, regra, f"{caminho}{campo}.")
        elif "enum" in regra and valor not in regra["enum"]:
            problemas.append(f"{caminho}{campo}={valor!r}")
        elif "integer" in tipos and (not isinstance(valor, int) or isinstance(valor, bool)):
            problemas.append(f"{caminho}{campo} não é inteiro")
        elif "number" in tipos and (not isinstance(valor, (int, float)) or isinstance(valor, bool)):
            problemas.append(f"{caminho}{campo} não é número")
        elif "boolean" in tipos and not isinstance(valor, bool):
            problemas.append(f"{caminho}{campo} não é verdadeiro/falso")
        elif "string" in tipos and not isinstance(valor, str):
            problemas.append(f"{caminho}{campo} não é texto")
    return problemas


def _chave_nome(nome):
    return " ".join(nome.split()).casefold()


def sanear_roteiro_por_vendedor(dados, autores):
    """roteiro_por_vendedor nunca recusa a classificação (ela seria paga de novo): fica o que dá para usar e o resto sai.
    Vale só vendedor que é autor humano da conversa (autores_humanos; o nome volta exatamente ao do autor, ignorando
    espaços e maiúsculas), um item por vendedor (o primeiro), só os itens do roteiro com sim/nao/nao_se_aplica. Sem a
    lista de autores (lote enviado antes da v3.2) ou sem nada aproveitável, o campo sai e quem lê usa as regras."""
    bruto = dados.pop("roteiro_por_vendedor", None)
    if not autores or not isinstance(bruto, list):
        return dados
    por_nome = {_chave_nome(a): a for a in autores}
    saneado = {}
    for item in bruto:
        if not isinstance(item, dict) or not isinstance(item.get("vendedor"), str):
            continue
        nome = por_nome.get(_chave_nome(item["vendedor"]))
        marcas = {k: item[k] for k in ITENS_ROTEIRO if item.get(k) in VALORES_ROTEIRO}
        if nome and nome not in saneado and marcas:
            saneado[nome] = {"vendedor": nome, **marcas}
    if saneado:
        dados["roteiro_por_vendedor"] = list(saneado.values())
    return dados


def ler_resposta(response, autores=None):
    """Recebe um GenerateContentResponse; retorna (dict, erro). autores: os vendedores humanos da conversa, para
    conferir o roteiro_por_vendedor (sem eles, o campo sai)."""
    if response is None:
        return None, "sem_resposta"
    candidato = (response.candidates or [None])[0]
    motivo = getattr(getattr(candidato, "finish_reason", None), "name", None)
    if motivo and motivo != "STOP":
        return None, f"finish_reason={motivo}"
    texto = response.text
    if not texto:
        return None, "sem_texto"
    try:
        dados = json.loads(texto)
    except json.JSONDecodeError:
        return None, "json_invalido"
    problemas = validar(dados)
    if problemas:
        return None, "fora_do_formato: " + "; ".join(problemas[:3])
    for k in ("cordialidade", "proatividade", "clareza"):
        dados[k] = max(0, min(10, int(dados.get(k) or 0)))
    return sanear_roteiro_por_vendedor(dados, autores), None


def tokens_de(response):
    u = getattr(response, "usage_metadata", None)
    if not u:
        return {}
    return {
        "entrada": u.prompt_token_count or 0,
        "saida": (u.candidates_token_count or 0) + (u.thoughts_token_count or 0),
        "cache_leitura": u.cached_content_token_count or 0,
    }


# ──────────────────────────────────────────────
# PERSISTÊNCIA
# ──────────────────────────────────────────────

def carregar_json(path, padrao):
    return armazem.ler_rodada(path, padrao)   # arquivo que não é da rodada (estado do lote): sempre o arquivo


def salvar_json(path, dados):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    armazem.acertar_rodada(path, dados)   # só a classificação vai ao banco (o estado do lote não é da rodada)


def registrar(cache, chat_id, h, modelo, dados, tokens, memoria=None, tipo_api='classificacao', revisao_prompt=None):
    cache[chat_id] = {
        "hash": h,
        "modelo": modelo,
        "classificado_em": datetime.now().strftime("%Y-%m-%dT%H:%M"),
        "tokens": tokens,
        "classificacao": dados,
        'tipo_api': tipo_api,
        "revisao_prompt": revisao_prompt or REVISAO_PROMPT,   # qual texto classificou (fora do hash)
    }
    if memoria is not None:
        cache[chat_id]["memoria"] = memoria
        cache[chat_id]['modo'] = 'incremental' if memoria.get('atualizacoes') else 'completa'


def detalhes_analise(dados=None, memoria=None, economia=0):
    dados, memoria = dados or {}, memoria or {}
    return {'modo': 'incremental' if economia else 'completa',
            'mensagens_analisadas': memoria.get('quantidade_mensagens'),
            'funil': dados.get('estagio_funil'), 'gargalo': dados.get('gargalo'),
            'prioridade': dados.get('prioridade_retomada')}


# ──────────────────────────────────────────────
# EXECUÇÃO
# ──────────────────────────────────────────────

TENTATIVAS = 6


def segundos_para_tentar_de_novo(erro):
    """Extrai o 'Please retry in 45.6s' que a API manda no erro 429."""
    m = re.search(r'retry in ([\d.]+)s', str(erro))
    return float(m.group(1)) + 1 if m else None


def chamar_uma(client, modelo, config, chat_id, texto):
    """Uma conversa, com novas tentativas. Devolve a resposta ou None; erro de configuração (chave,
    modelo, requisição inválida) interrompe tudo."""
    if os.environ.get('MRMOTOS_SEM_IA') == '1':
        raise RuntimeError('Chamadas à IA bloqueadas por MRMOTOS_SEM_IA=1.')
    import httpx
    from google.genai import errors
    for tentativa in range(1, TENTATIVAS + 1):
        inicio = time.monotonic()
        economia = ECONOMIA_POR_CHAT.get(chat_id, 0)
        try:
            resp = client.models.generate_content(model=modelo, contents=operacao_local.anonimizar_payload(texto), config=config)
            dados, erro = ler_resposta(resp)
            operacao_local.registrar_uso('classificacao', modelo, tokens_de(resp), 'invalida' if erro else 'valida',
                                        chat_id, economia_chars=economia,
                                        detalhes=detalhes_analise(dados, MEMORIAS_POR_CHAT.get(chat_id), economia),
                                        tentativa=tentativa, duracao_ms=round((time.monotonic() - inicio) * 1000))
            return resp
        except errors.APIError as e:
            operacao_local.registrar_uso('classificacao', modelo, {}, 'erro', chat_id,
                                        tentativa=tentativa, codigo_http=e.code,
                                        duracao_ms=round((time.monotonic() - inicio) * 1000))
            if e.code in (401, 402, 403, 404):
                # chave, sem crédito na conta (Billing) ou modelo: vale para todas as chamadas
                # seguintes também, não adianta insistir nem seguir para as outras conversas
                raise
            if e.code == 400:
                # Problema desta conversa (ex.: conteúdo recusado): ela fica pendente e as outras seguem
                print(f"   {chat_id}: requisição recusada (400) — {str(e.message)[:160]}")
                return None
            if tentativa == TENTATIVAS:
                print(f"   {chat_id}: erro da API {e.code} — {str(e.message)[:160]}")
                return None
            # 429 (cota) informa quanto esperar; 5xx (sobrecarga) usa espera crescente
            espera = segundos_para_tentar_de_novo(e) or min(120, 10 * 2 ** (tentativa - 1))
            print(f"   {chat_id}: erro {e.code}, nova tentativa em {espera:.0f}s...")
            time.sleep(espera)
        except (httpx.TransportError, ConnectionError) as e:
            operacao_local.registrar_uso('classificacao', modelo, {}, 'erro', chat_id,
                                        tentativa=tentativa, duracao_ms=round((time.monotonic() - inicio) * 1000))
            # queda de internet / DNS: espera e tenta de novo
            if tentativa == TENTATIVAS:
                print(f"   {chat_id}: sem conexão ({e})")
                return None
            time.sleep(min(120, 10 * 2 ** (tentativa - 1)))
    return None


def rodar_direto(client, pendentes, modelo, cache, memorias=None):
    """Chamadas diretas em paralelo: a atualização do dia (dezenas a centenas de conversas) termina em
    poucos minutos, em vez de esperar a fila do Batch API (que pode levar horas)."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    config = config_requisicao()
    MEMORIAS_POR_CHAT.clear()
    MEMORIAS_POR_CHAT.update(memorias or {})
    falhas = 0
    with ThreadPoolExecutor(CHAMADAS_PARALELAS) as ex:
        futuros = {ex.submit(chamar_uma, client, modelo, config, chat_id, texto): (chat_id, h)
                   for chat_id, h, texto in pendentes}
        try:
            for i, fut in enumerate(as_completed(futuros), 1):
                chat_id, h = futuros[fut]
                resp = fut.result()   # erro de configuração sobe daqui e para tudo
                if resp is None:
                    falhas += 1
                    continue
                dados, erro = ler_resposta(resp, AUTORES_POR_CHAT.get(chat_id))
                if erro:
                    print(f"   [{i}/{len(pendentes)}] {chat_id}: {erro}")
                    falhas += 1
                    continue
                registrar(cache, chat_id, h, modelo, dados, tokens_de(resp),
                          memoria=(memorias or {}).get(chat_id))   # só esta thread mexe no cache
                print(f"   [{i}/{len(pendentes)}] {chat_id}: {dados['estagio_funil']} / {dados['gargalo']}")
                if i % 25 == 0:
                    salvar_json(OUTPUT_PATH, cache)
        except BaseException:
            # Chave/modelo errado ou Ctrl+C: não começa as chamadas que faltam (cada uma é cobrada)
            # e guarda as respostas que já chegaram
            ex.shutdown(wait=False, cancel_futures=True)
            salvar_json(OUTPUT_PATH, cache)
            raise
    salvar_json(OUTPUT_PATH, cache)
    return falhas


def dividir_em_lotes(pendentes):
    """Lote inline tem limite de 20 MB; cada requisição repete prompt e schema."""
    base = len(json.dumps(
        config_requisicao(), ensure_ascii=False,
        default=lambda o: o.model_dump(exclude_none=True, mode="json"),  # Schema do SDK
    ).encode("utf-8"))
    lotes, atual, tamanho, tokens = [], [], 0, 0
    for item in pendentes:
        t = base + len(item[2].encode("utf-8")) + 200
        tk = TOKENS_FIXOS_POR_REQUISICAO + len(item[2]) / 3.5
        if atual and (tamanho + t > MAX_BYTES_POR_LOTE or tokens + tk > MAX_TOKENS_POR_LOTE):
            lotes.append(atual)
            atual, tamanho, tokens = [], 0, 0
        atual.append(item)
        tamanho += t
        tokens += tk
    if atual:
        lotes.append(atual)
    return lotes


def enviar_lotes(client, pendentes, modelo, memorias=None):
    if os.environ.get('MRMOTOS_SEM_IA') == '1':
        raise RuntimeError('Chamadas à IA bloqueadas por MRMOTOS_SEM_IA=1.')
    from google.genai import errors
    config = config_requisicao()
    jobs = []
    restantes = list(pendentes)
    limite = None  # nº máximo de conversas por lote, reduzido quando a API recusa por cota
    n = 0
    while restantes:
        lote = dividir_em_lotes(restantes)[0]
        if limite:
            lote = lote[:limite]
        n += 1
        requests = [
            {
                "contents": [{"role": "user", "parts": [{"text": operacao_local.anonimizar_payload(texto)}]}],
                "config": config,
                "metadata": {"chat_id": chat_id},
            }
            for chat_id, _, texto in lote
        ]
        inicio = time.monotonic()
        try:
            job = client.batches.create(
                model=modelo,
                src=requests,
                config={"display_name": f"mrmotos-chatguru-{datetime.now():%Y%m%d-%H%M}-{n}"},
            )
            operacao_local.registrar_uso('lote_envio', modelo, {}, 'valida',
                                        detalhes={'quantidade_conversas': len(lote)},
                                        duracao_ms=round((time.monotonic() - inicio) * 1000))
        except errors.APIError as e:
            operacao_local.registrar_uso('lote_envio', modelo, {}, 'erro', codigo_http=e.code,
                                        detalhes={'quantidade_conversas': len(lote)},
                                        duracao_ms=round((time.monotonic() - inicio) * 1000))
            if e.code != 429:
                raise
            # Cota de tokens enfileirados em lote. Na prática ela ficou abaixo dos 3M
            # documentados para o Tier 1, então descobrimos o tamanho que cabe reduzindo pela metade.
            if jobs:
                print(f"   Cota de lote cheia (429). {len(restantes)} conversas ficam para a próxima execução.")
                break
            if len(lote) <= 50:
                print("   Cota de lote esgotada mesmo com lote pequeno; tente mais tarde.")
                break
            limite = len(lote) // 2
            print(f"   Lote de {len(lote)} recusado por cota (429); tentando com {limite}...")
            n -= 1
            continue
        jobs.append({"nome": job.name, "chat_ids": [c for c, _, _ in lote]})
        enviados = {c for c, _, _ in lote}
        restantes = [p for p in restantes if p[0] not in enviados]
        print(f"   Lote {n} enviado: {job.name} ({len(lote)} conversas; {len(restantes)} ainda pendentes)")
        # grava a cada lote para poder retomar mesmo se cair no meio
        salvar_json(BATCH_STATE_PATH, {
            "modelo": modelo,
            "revisao_prompt": REVISAO_PROMPT,   # o texto pode mudar enquanto o lote está na fila
            "enviado_em": datetime.now().strftime("%Y-%m-%dT%H:%M"),
            "hashes": {chat_id: h for chat_id, h, _ in pendentes},
            "memorias": memorias or {},  # fotografia no envio; o histórico pode mudar enquanto o lote roda
            "economias_chars": ECONOMIA_POR_CHAT,
            # vendedores de cada conversa no envio: a volta (talvez em outra execução) confere o roteiro_por_vendedor
            "autores": {c: AUTORES_POR_CHAT[c] for c, _, _ in pendentes if c in AUTORES_POR_CHAT},
            "jobs": jobs,
        })


ESTADOS_FINAIS = {"JOB_STATE_SUCCEEDED", "JOB_STATE_FAILED", "JOB_STATE_CANCELLED", "JOB_STATE_EXPIRED"}


def chat_ids_em_lote():
    estado = carregar_json(BATCH_STATE_PATH, None) or {}
    return {c for j in estado.get("jobs", []) for c in j["chat_ids"]}


def acompanhar_lotes(client, cache, esperar=False):
    """Confere os lotes enviados. Sem esperar (o normal nas atualizações), olha uma vez e devolve
    (False, 0) se algum ainda está na fila do Google. Quando todos terminaram, grava as classificações
    e devolve (True, falhas)."""
    if os.environ.get('MRMOTOS_SEM_IA') == '1':
        raise RuntimeError('Consultas à IA bloqueadas por MRMOTOS_SEM_IA=1.')
    estado = carregar_json(BATCH_STATE_PATH, None)
    if not estado:
        print("   Nenhum lote pendente.")
        return True, 0
    jobs = {j["nome"]: j for j in estado["jobs"]}
    finalizados = {}
    while True:
        for nome in jobs:
            if nome in finalizados:
                continue
            inicio = time.monotonic()
            try:
                job = client.batches.get(name=nome)
            except Exception:
                operacao_local.registrar_uso('lote_consulta', estado['modelo'], {}, 'erro',
                                            duracao_ms=round((time.monotonic() - inicio) * 1000))
                raise
            operacao_local.registrar_uso('lote_consulta', estado['modelo'], {}, 'valida',
                                        detalhes={'estado_lote': job.state.name},
                                        duracao_ms=round((time.monotonic() - inicio) * 1000))
            if job.state.name in ESTADOS_FINAIS:
                finalizados[nome] = job
        pend = len(jobs) - len(finalizados)
        print(f"   {datetime.now():%H:%M} {len(finalizados)}/{len(jobs)} lotes concluídos"
              + (f", aguardando {pend}..." if pend else ""))
        if not pend:
            break
        if not esperar:
            return False, 0
        time.sleep(60)

    falhas = 0
    motivos = Counter()
    for nome, job in finalizados.items():
        chat_ids = jobs[nome]["chat_ids"]
        if job.state.name != "JOB_STATE_SUCCEEDED":
            for chat_id in chat_ids:
                operacao_local.registrar_uso('classificacao_lote', estado['modelo'], {}, 'erro', chat_id,
                                            evento=f'{nome}:{chat_id}:{estado["hashes"].get(chat_id)}',
                                            detalhes={'estado_lote': job.state.name})
            print(f"   Lote {nome} terminou como {job.state.name}; {len(chat_ids)} conversas ficam para a próxima execução")
            falhas += len(chat_ids)
            continue
        for i, r in enumerate(job.dest.inlined_responses or []):
            chat_id = (r.metadata or {}).get("chat_id") or chat_ids[i]
            if r.error or not r.response:
                operacao_local.registrar_uso('classificacao_lote', estado['modelo'], {}, 'erro', chat_id,
                                            evento=f'{nome}:{chat_id}:{estado["hashes"].get(chat_id)}')
                falhas += 1
                continue
            # lote de antes da v3.2 não guardou "autores": o roteiro_por_vendedor sai (nem estava no schema dele)
            dados, erro = ler_resposta(r.response, (estado.get("autores") or {}).get(chat_id))
            operacao_local.registrar_uso('classificacao_lote', estado['modelo'], tokens_de(r.response),
                                        'invalida' if erro else 'valida', chat_id,
                                        evento=f'{nome}:{chat_id}:{estado["hashes"].get(chat_id)}',
                                        economia_chars=estado.get('economias_chars', {}).get(chat_id, 0),
                                        detalhes=detalhes_analise(dados, estado.get('memorias', {}).get(chat_id),
                                                                estado.get('economias_chars', {}).get(chat_id, 0)))
            if erro:
                falhas += 1
                motivos[erro.split(":")[0]] += 1
                continue
            registrar(cache, chat_id, estado["hashes"].get(chat_id), estado["modelo"], dados, tokens_de(r.response),
                      memoria=estado.get("memorias", {}).get(chat_id), tipo_api='classificacao_lote',
                      revisao_prompt=estado.get("revisao_prompt", "v3"))   # lote de antes da v3.1: texto v3
    salvar_json(OUTPUT_PATH, cache)
    os.remove(BATCH_STATE_PATH)
    if motivos:
        print(f"   Respostas descartadas (ficam pendentes): {dict(motivos)}")
    return True, falhas


def resumo_tokens(cache, chat_ids):
    feitos = [cache[c]["tokens"] for c in chat_ids if c in cache and cache[c].get("tokens")]
    if not feitos:
        return
    ent = sum(t.get("entrada", 0) for t in feitos)
    sai = sum(t.get("saida", 0) for t in feitos)
    print(f"   Tokens: {ent:,} entrada ({ent / len(feitos):,.0f}/conversa), "
          f"{sai:,} saída incl. raciocínio ({sai / len(feitos):,.0f}/conversa)")


def codigo_saida(falhas, total, em_lote=False):
    """0 = tudo classificado; 2 = parte ficou para depois; 1 = nada deu certo (provável chave/modelo/conexão)."""
    if total and falhas >= total:
        return 1
    return 2 if (falhas or em_lote) else 0


def limite_sem_confirmar():
    """MRMOTOS_IA_LIMITE (inteiro >= 0, passado pela vigia) ou None: sem limite, como sempre foi."""
    valor = (os.environ.get(VAR_LIMITE_IA) or "").strip()
    return int(valor) if valor.isdigit() else None


def tirar_espera():
    """O 02 mandou as pendentes (ou não há nenhuma): o lote não espera mais a confirmação do gerente."""
    try:
        os.remove(IA_AGUARDANDO_PATH)
    except FileNotFoundError:
        pass


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')   # console/arquivo do Windows em cp1252
    ap = argparse.ArgumentParser(description="Classifica as conversas do ChatGuru com Gemini")
    ap.add_argument("--modelo", default=MODELO_PADRAO)
    ap.add_argument("--amostra", type=int, help="classifica N conversas pendentes (sorteadas) em chamadas diretas")
    ap.add_argument("--estimar", action="store_true", help="só conta o que está pendente")
    ap.add_argument("--preparar-incremental", action="store_true", help="prepara as análises já válidas, sem chamar a API")
    ap.add_argument("--retomar", action="store_true", help="espera os lotes já enviados terminarem e baixa o resultado")
    ap.add_argument("--limite", type=int, help="envia no máximo N conversas pendentes em lote (teste do Batch API)")
    args = ap.parse_args()

    if args.preparar_incremental:
        # Usa a mesma trava do pipeline: preparar o cache não pode sobrescrever respostas
        # de uma atualização que esteja classificando ao mesmo tempo.
        spec = importlib.util.spec_from_file_location("atualizar_memoria", os.path.join(BASE_DIR, "atualizar.py"))
        atualizar = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(atualizar)
        trava_preparacao = atualizar.travar()
        if trava_preparacao is None:
            print("Outra atualização está rodando. Prepare o cache depois que ela terminar.")
            return atualizar.OCUPADO

    print("=" * 60)
    print("FASE 1.5: CLASSIFICACAO COM IA")
    print("=" * 60)

    cache = carregar_json(OUTPUT_PATH, {})

    if not (args.estimar or args.preparar_incremental):
        try:
            from google import genai
        except ImportError:
            sys.exit("Pacote 'google-genai' não instalado. Rode: pip install google-genai")
        if not (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")):
            sys.exit("Defina a variável GEMINI_API_KEY (chave em https://aistudio.google.com/apikey).")
        client = genai.Client()

    em_lote = set()
    if not args.preparar_incremental and (args.retomar or os.path.exists(BATCH_STATE_PATH)):
        if args.estimar:
            print("   Existem lotes em andamento; rode com --retomar para baixá-los.")
            return 0
        print("\n[>] Conferindo lotes enviados antes...")
        concluido, falhas = acompanhar_lotes(client, cache, esperar=args.retomar)
        if args.retomar:
            print(f"   [OK] Classificações salvas em {OUTPUT_PATH} ({falhas} falhas)")
            return 0 if not falhas else 2
        if concluido:
            print(f"   [OK] Lote concluído: classificações salvas ({falhas} falhas; elas voltam a ficar pendentes)")
        else:
            em_lote = chat_ids_em_lote()
            print(f"   Lote ainda na fila do Google ({len(em_lote):,} conversas): elas seguem com a classificação anterior.")

    data = armazem.ler_rodada(INPUT_PATH, None)
    if data is None:
        raise FileNotFoundError(INPUT_PATH)   # como o open() de antes: sem o 01, não há o que classificar
    conversas = data["conversas"]
    iso_ref = max((c['metricas'].get('ultima_mensagem_iso') or '' for c in conversas), default='')
    data_ref = datetime.strptime(iso_ref, "%Y-%m-%dT%H:%M").strftime("%d/%m/%Y %H:%M") if iso_ref else '—'

    pendentes, memorias = [], {}
    preparados = incrementais = chars_completos = esperando = 0
    agora = datetime.now()
    for conv in conversas:
        if conv['chat_id'] in em_lote:
            continue   # já está no lote em andamento
        texto = formatar_conversa(conv, data_ref)
        h = hash_conversa(texto, args.modelo)
        atual = cache.get(conv['chat_id'])
        if atual and atual.get("hash") == h:
            # Migração local: só associa memória quando a análise cobre exatamente esta conversa.
            # Não muda o hash, a resposta ou os tokens; não dispara reclassificação.
            if not args.estimar and not atual.get("memoria") and not validar(atual.get("classificacao")):
                atual["memoria"] = memoria_conversa(conv)
                preparados += 1
            continue
        if esperando_sellflux(conv, agora):
            esperando += 1
            continue
        tamanho_completo = len(texto)
        chars_completos += tamanho_completo
        AUTORES_POR_CHAT[conv['chat_id']] = autores_humanos(conv['mensagens'])
        texto, memoria = preparar_requisicao(conv, data_ref, args.modelo, atual)
        memorias[conv['chat_id']] = memoria
        incrementais += bool(memoria["atualizacoes"])
        pendentes.append((conv['chat_id'], h, texto))
        ECONOMIA_POR_CHAT[conv['chat_id']] = tamanho_completo - len(texto)

    if preparados:
        salvar_json(OUTPUT_PATH, cache)
        print(f"   Memória preparada localmente: {preparados:,} análises, sem chamadas à API.")
    if args.preparar_incremental:
        print(f"   Preparação concluída. {len(pendentes):,} conversas alteradas aguardam análise normal.")
        trava_preparacao.close()
        return 0

    total_chars = sum(len(t) for _, _, t in pendentes)
    print(f"\n   {len(conversas):,} conversas | {len(conversas) - len(pendentes) - len(em_lote) - esperando:,} já classificadas | "
          f"{len(pendentes):,} pendentes (~{total_chars / 3.5 / 1e6:.2f}M tokens de conversa)"
          + (f" | {len(em_lote):,} no lote em andamento" if em_lote else "")
          + (f" | {esperando:,} do SellFlux esperando {ESPERA_SELLFLUX_MIN} min sem mensagem" if esperando else ""))
    print(f"   Modelo: {args.modelo} (raciocínio: {NIVEL_RACIOCINIO})")
    if pendentes:
        print(f"   Contexto: {incrementais:,} incrementais, {len(pendentes) - incrementais:,} completas; "
              f"~{(chars_completos - total_chars) / 3.5:,.0f} tokens de texto evitados (estimativa; prompt/schema à parte).")

    if args.estimar or not pendentes:
        if not args.estimar:
            tirar_espera()   # nada pendente: não há lote esperando a confirmação
        return 2 if em_lote else 0

    # Piloto: sempre em chamadas diretas e só com N conversas, qualquer que seja o total pendente
    if args.amostra:
        random.seed(42)
        amostra = random.sample(pendentes, min(args.amostra, len(pendentes)))
        print(f"\n[>] Piloto com {len(amostra)} conversas (chamadas diretas)...")
        falhas = rodar_direto(client, amostra, args.modelo, cache, memorias=memorias)
        resumo_tokens(cache, [c for c, _, _ in amostra])
        print(f"   [OK] {len(amostra) - falhas} classificadas, {falhas} falhas → {OUTPUT_PATH}")
        return codigo_saida(falhas, len(amostra))

    if args.limite:
        pendentes = pendentes[:args.limite]

    limite_ia = limite_sem_confirmar()
    if limite_ia is not None and len(pendentes) > limite_ia:
        salvar_json(IA_AGUARDANDO_PATH, {"pendentes": len(pendentes), "limite": limite_ia,
                                         "em": datetime.now().strftime("%Y-%m-%dT%H:%M:%S")})
        print(f"\n⏸  IA não rodou: {len(pendentes):,} conversas pendentes, acima do limite desta rodada ({limite_ia}). "
              "O gerente confirma o lote pelo painel.")
        return AGUARDANDO_CONFIRMACAO

    # Poucas conversas (atualização do dia): chamada direta é mais rápida que esperar a fila do lote
    if len(pendentes) <= LIMITE_CHAMADA_DIRETA and not args.limite:
        print(f"\n[>] {len(pendentes)} conversas: chamadas diretas, {CHAMADAS_PARALELAS} em paralelo (até {LIMITE_CHAMADA_DIRETA} não compensa esperar o lote)...")
        falhas = rodar_direto(client, pendentes, args.modelo, cache, memorias=memorias)
        tirar_espera()   # só depois de mandar: se quebrar no meio, a espera fica e a vigia segue com o limite
        resumo_tokens(cache, [c for c, _, _ in pendentes])
        print(f"   [OK] {len(pendentes) - falhas} classificadas, {falhas} falhas → {OUTPUT_PATH}")
        if falhas:
            print("   As que falharam continuam pendentes: a próxima atualização tenta de novo.")
        return codigo_saida(falhas, len(pendentes), bool(em_lote))

    if em_lote:
        print(f"\n   {len(pendentes):,} pendentes, mas um lote ainda está na fila: o próximo sai quando ele terminar.")
        return 2

    print(f"\n[>] Enviando {len(pendentes):,} conversas (Batch API)...")
    enviar_lotes(client, pendentes, args.modelo, memorias=memorias)
    tirar_espera()   # o lote confirmado saiu (com outro lote ainda na fila, acima, nada sai e a espera fica)
    print("   Lote enviado. O painel segue com as classificações anteriores; cada atualização confere se ele")
    print("   terminou (normalmente minutos a poucas horas; limite 48h). Para esperar agora: --retomar")
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        # 402 = créditos da conta esgotados (não é erro de código); o resto do pipeline continua
        # com a classificação já em cache, e o painel usa regras de palavras-chave para o que falta
        if getattr(e, "code", None) == 402:
            sys.exit(f"\n❌ Sem créditos na conta do Gemini: {str(getattr(e, 'message', e))[:200]}\n"
                     "   Recarregue em https://ai.studio/projects (Billing) e rode de novo.")
        raise
