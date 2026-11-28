# -*- coding: utf-8 -*-
"""
03_analisar_conversas.py — Fase 2: Análise Inteligente das Conversas
Classifica cada conversa em 13 dimensões usando regras + heurísticas
baseadas nos padrões reais encontrados nos dados da MR Motos.
"""

import importlib.util
import json
import re
import os
import sys
import time
from datetime import datetime, timedelta
from collections import defaultdict, Counter

# ──────────────────────────────────────────────
# CONFIGURAÇÃO
# ──────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
import operacao_local
import revisao_classificacao  # regras dos fatos, revisores e venda registrada sobre a classificação (2026-11-07)
import armazem  # conversas, classificação e análise também no dados/painel.db (spec 016, etapa 7b)
import estoque_central
import vendas_rm
import gamificacao  # jogo do atendimento e análise dos vendedores v2 (chave MRMOTOS_GAMIFICACAO, 2026-11-08)
import avaliacao  # avaliação do atendimento: cada um pelos próprios atos, sempre calculada (spec 018, 2026-11-08)
import inteligencia  # inteligência comercial sem IA paga: bloco só do gerente (spec 019, frente G, 2026-11-08)
import historico_ia  # registro das chamadas da IA (o mesmo do Histórico da IA), para o custo por venda
import custos_ia
INPUT_PATH = os.path.join(BASE_DIR, "dados", "conversas_processadas.json")
OUTPUT_PATH = os.path.join(BASE_DIR, "dados", "analise_completa.json")
DASHBOARD_DATA_PATH = os.path.join(BASE_DIR, "dashboard", "data.js")
IA_PATH = os.path.join(BASE_DIR, "dados", "classificacao_ia.json")
SELLFLUX_ESTADO_PATH = os.path.join(BASE_DIR, "dados", "sellflux_estado.json")


def status_sellflux():
    """Última leitura do SellFlux (scripts/00s_sellflux.py) para o cabeçalho: hora, falha (hora e motivo, sem dado de
    cliente) e quantas conversas. None quando o leitor nunca rodou nesta base (o painel fica como antes)."""
    try:
        with open(SELLFLUX_ESTADO_PATH, encoding="utf-8") as f:
            estado = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(estado, dict):
        return None
    return {"lido_em": estado.get("varredura_em"), "falha": estado.get("ultima_falha"),
            "conversas": len(estado.get("conversas") or {})}


# ──────────────────────────────────────────────
# CATEGORIAS DE MOTOS
# ──────────────────────────────────────────────

CATEGORIAS_MOTO = {
    'Esportiva': [
        'R1', 'R3', 'R6', 'R7', 'R15', 'YZF', 'CBR', 'CBR 600', 'CBR 650', 'CBR 1000', 'Fireblade', 'Repsol',
        'GSX-R', 'SRAD', 'SRAD 750', 'SRAD 1000', 'Hayabusa', 'Busa', 'GSX 1300',
        'Ninja', 'Ninja 300', 'Ninja 400', 'Ninja 500', 'Ninja 650', 'Ninja 1000', 'ZX-6R', 'ZX-10R', 'ZX-14R', 'ZX', 'H2',
        'Panigale', 'SuperSport', 'Daytona', 'S1000RR', 'S 1000RR', 'S 1000', 'Gixxer', 'RC 390', 'RC', '450SR',
    ],
    'Naked': [
        'MT-03', 'MT-07', 'MT-09', 'MT-10', 'MT 03', 'MT 07', 'MT 09', 'MT 10', 'MT',
        'FZ25', 'FZ 25', 'FZ15', 'FZ 15', 'FZ6', 'Fazer 250', 'Fazer 150', 'Fazer',
        'CB 300F', 'CB 300', 'CB 500F', 'CB 500', 'CB 600F', 'CB 600', 'CB 650R', 'CB 650F', 'CB 650', 'CB 1000R', 'CB 1000', 'Hornet', 'XJ6',
        'Z300', 'Z400', 'Z500', 'Z650', 'Z750', 'Z800', 'Z900', 'Z1000',
        'Z 300', 'Z 400', 'Z 500', 'Z 650', 'Z 750', 'Z 800', 'Z 900', 'Z 1000', 'Z',
        'Monster', 'Streetfighter', 'GSX-S', 'Duke', '390 Duke', '250 Duke', '200 Duke', 'Gladius', 'ER-6',
        'S1000R', 'S 1000 R', 'Speed Triple', 'Street Triple', 'Trident', 'Bandit', 'SV', 'GSR',
        'Dominar 400', 'Dominar 200', 'Dominar 160', 'Dominar', '300NK', '650NK', 'DR 160',
    ],
    'Trail/Adventure': [
        'GS', 'R 1250 GS', 'R 1200 GS', 'R 1300 GS', 'GS 1250', 'GS 1200', 'GS 1300',
        'F 850 GS', 'F 800 GS', 'F 750 GS', 'F 700 GS', 'F 900 GS', 'G 310 GS', 'GS 310',
        'Africa Twin', 'CRF 1100', 'CRF 1000', 'Tiger', 'Tiger 1200', 'Tiger 900', 'Tiger 800', 'Tiger Sport 660', 'Tiger 660',
        'V-Strom', 'Vstrom', 'V-Strom 650', 'V-Strom 1000', 'V-Strom 1050',
        'Versys', 'Versys 650', 'Versys 300', 'Versys 1000',
        'Ténéré', 'Tenere', 'Ténéré 700', 'Tenere 700', 'Ténéré 250', 'Tenere 250', 'Ténéré 1200', 'Tenere 1200', 'Super Ténéré',
        'Multistrada', 'DesertX', 'Desert X', 'XRE', 'XRE 300', 'XRE 190', 'Sahara 300', 'Sahara',
        'Tornado 300', 'Tornado', 'XR 250', 'NXR', 'Bros', 'Lander', 'Lander 250', 'Crosser', 'Crosser 150',
        'XT 660', 'XT660', 'XT', 'Transalp', 'Falcon', 'NX 400', 'NX', 'NC 750', 'NC 750X', 'NC 700',
        'Himalayan 450', 'Himalayan 411', 'Himalayan', 'Ibex 450', '450MT', '800MT', '390 Adventure', 'Adventure',
        'KLR', 'KLX', 'DR', 'S1000XR', 'F 900 XR', 'Explorer', 'Scrambler',
    ],
    'Custom/Cruiser': [
        'Rocket 3 GT', 'Rocket 3', 'Rocket', 'Vulcan S', 'Vulcan 650', 'Vulcan 900', 'Vulcan',
        'Meteor 350', 'Super Meteor 650', 'Meteor', 'Hunter 350', 'Hunter', 'Classic 350', 'Classic', 'Interceptor 650', 'Interceptor', 'Continental GT', 'Shotgun 650',
        'Drag Star', 'Midnight Star', 'Midnight', 'Bolt', 'V-Max', 'XVS 950', 'XVS',
        'Intruder', 'Boulevard', 'Boulevard M1500', 'Boulevard M800',
        'Shadow 750', 'Shadow 600', 'Shadow', 'Rebel 500', 'Rebel 1100', 'Rebel',
        'Iron 883', 'Iron 1200', 'Iron', 'Sportster', 'Fat Boy', 'Fat Bob', 'Heritage', 'Breakout',
        'Low Rider', 'Road King', 'Street Glide', 'Electra Glide', 'Road Glide', 'Ultra', 'Nightster',
        'Bonneville', 'Street Twin', 'Speed Twin', 'Thruxton', 'R nineT', 'R18',
        'Diavel', 'XDiavel', 'W800', 'K 1600', 'Goldwing', 'CTX', 'VTX',
    ],
    'Scooter': [
        'PCX 160', 'PCX 150', 'PCX', 'ADV 150', 'ADV', 'SH 150', 'SH 300', 'SH', 'Biz 125', 'Biz 110', 'Biz', 'Elite 125', 'Elite',
        'NMAX 160', 'NMAX', 'XMAX 250', 'XMAX', 'TMax 560', 'TMax 530', 'TMax', 'Neo 125', 'Neo', 'Fluo 125', 'Fluo',
        'Burgman 400', 'Burgman 125', 'Burgman', 'Citycom 300', 'Citycom', 'Maxsym 400', 'Maxsym', 'Cruisym 150', 'Cruisym',
        'C 400 X', 'C 400 GT', 'C400X', 'C400', 'C 650', 'CE 04', 'Lead',
    ],
    'Street/Urbana': [
        'CG 160', 'CG 150', 'CG 125', 'CG', 'Titan 160', 'Titan 150', 'Titan', 'Fan 160', 'Fan 150', 'Fan 125', 'Fan',
        'Start 160', 'Start', 'Cargo 160', 'Cargo', 'Pop 110', 'Pop 100', 'Pop', 'Bros 160', 'Bros 150',
        'Factor 150', 'Factor 125', 'Factor', 'YBR 150', 'YBR 125', 'YBR', 'Twister', 'CB 250',
        'Next 250', 'Next 300', 'Next', 'Apache 200', 'Apache', 'NH 190', 'Riva', 'Speed', 'Dafra',
        'Yes 125', 'Yes', 'DK 150', 'Chopper Road', 'VR 150', 'TR 150', 'Lindas', 'Hunter', 'G 310 R', 'G 310',
    ],
}


def classify_category(vehicles_list):
    """Classifica a categoria do veículo baseado nos modelos encontrados"""
    if not vehicles_list:
        return 'Não identificada'
    
    for veh in vehicles_list:
        modelo = veh.get('modelo', '')
        for categoria, modelos in CATEGORIAS_MOTO.items():
            for m in modelos:
                if m.upper() in modelo.upper() or modelo.upper() in m.upper():
                    return categoria
    
    return 'Não identificada'


# ──────────────────────────────────────────────
# CLASSIFICAÇÃO DE FUNIL
# ──────────────────────────────────────────────

def classify_funnel_stage(conv):
    """Classifica o estágio no funil de vendas"""
    texto = conv.get('texto_completo', '').lower()
    texto_lead = conv.get('texto_lead', '').lower()
    texto_vendedor = conv.get('texto_vendedor', '').lower()
    metricas = conv.get('metricas', {})
    tags = conv.get('tags', {})
    
    # Tag de COMPROU = Fechamento
    if tags.get('status_tag') == 'COMPROU':
        return 'fechamento'
    
    # Sem resposta do vendedor
    if not metricas.get('tem_resposta_vendedor', False):
        return 'sem_atendimento'
    
    # Apenas template
    if metricas.get('apenas_template', False):
        return 'primeiro_contato'
    
    # Indicadores de FECHAMENTO
    # Evitar termos ambíguos: "vendido" ("já foi vendido" = sem estoque),
    # "fechado"/"fechamos" (horário da loja), "comprou" (pergunta do vendedor)
    fechamento_keywords = [
        'negócio fechado', 'negocio fechado', 'fechamos negócio', 'fechamos negocio',
        'venda fechada', 'venda realizada', 'pagamento confirmado',
        'parabéns pela compra', 'parabens pela compra', 'pix recebido',
        'transferência confirmada', 'transferencia confirmada',
        # "nota fiscal" sozinha não: "a moto tem nota fiscal?" é pergunta de quem ainda vai comprar (2026-11-08)
        'nota fiscal emitida', 'nf emitida', 'emiti a nota', 'documentação transferida',
        'pode retirar', 'retirada agendada', 'entrega agendada',
        'faturado', 'vamos faturar',
    ]
    if any(kw in texto for kw in fechamento_keywords):
        return 'fechamento'
    # "Fechamos pelos R$48.000", "fechamos da forma que sugeriu" (mas não "fechamos às 18h")
    if re.search(r'\bfechamos (pel[oa]s?|por|em r\$|no valor|da forma|a moto|negócio|negocio)\b', texto):
        return 'fechamento'
    
    # Indicadores de NEGOCIAÇÃO
    negociacao_keywords = [
        'contraproposta', 'consigo fazer', 'o melhor que posso',
        'vou conversar com', 'vou ver com a diretoria', 'passo a diretoria',
        'desconto', 'abaixar', 'diminuir o valor', 'facilitar',
        'não consigo esse valor', 'está caro', 'puxado',
        'última oferta', 'melhor preço', 'preço final',
        'aceita troca', 'moto na troca', 'tenho uma moto',
        'condição especial', 'vou pensar', 'deixa eu ver',
    ]
    if any(kw in texto for kw in negociacao_keywords):
        return 'negociacao'
    
    # Indicadores de PROPOSTA (valor foi apresentado)
    proposta_keywords = [
        'r$', 'reais', 'valor', 'preço', 'preco',
        'parcela', 'entrada', 'financiamento',
        'à vista', 'a vista', 'cartão', 'cartao',
        'simulação', 'simulacao', 'simulei',
        'condição', 'condicao',
        'x de', 'vezes de', 'mensais',
    ]
    # "fica" só com valor ("fica 17.900", "fica em R$ ..."): solto, pegava "a loja fica na avenida" e "verificar"
    proposta_vendedor = [
        'r$', 'valor de', 'ficaria', 'parcelas de',
        'entrada de', 'total de', 'preço:', 'preco:',
    ]
    if (any(kw in texto_vendedor for kw in proposta_vendedor)
            or re.search(r'\bfica(?:ria)?\s+(?:em\s+|por\s+)?(?:r\$\s*)?\d', texto_vendedor)):
        return 'proposta'
    
    # Indicadores de SIMULAÇÃO (pediu dados para financiamento)
    simulacao_keywords = [
        'cpf', 'data de nascimento', 'nascimento',
        'nome completo', 'dados do comprador',
        'simular', 'simulação', 'simulacao',
        'aprovado', 'aprovação', 'aprovacao',
        'não aprovado', 'nao aprovado', 'reprovado',
        'cnh', 'habilitação', 'habilitacao',
        'omni', 'bv financeira', 'santander',
    ]
    if any(kw in texto for kw in simulacao_keywords):
        return 'simulacao'
    
    # Indicadores de SONDAGEM (vendedor está entendendo necessidade)
    sondagem_keywords = [
        'como posso te atender', 'como posso lhe atender',
        'qual seu interesse', 'qual o interesse', 'qual moto',
        'qual modelo', 'qual seria', 'forma de aquisição',
        'qual a sua forma', 'teria interesse',
        'qual é a moto', 'interesse em qual',
    ]
    if any(kw in texto_vendedor for kw in sondagem_keywords):
        # Verificar se avançou além da sondagem
        if metricas.get('mensagens_lead', 0) >= 2 and metricas.get('mensagens_vendedor', 0) >= 2:
            if any(kw in texto for kw in proposta_keywords):
                return 'proposta'
            return 'sondagem'
        return 'sondagem'
    
    # Se tem interação mas não identificou padrões claros
    if metricas.get('interacao_real', False):
        if metricas.get('total_mensagens', 0) <= 4:
            return 'primeiro_contato'
        return 'sondagem'
    
    return 'primeiro_contato'


# ──────────────────────────────────────────────
# CLASSIFICAÇÃO DE GARGALO/OBJEÇÃO
# ──────────────────────────────────────────────

def classify_bottleneck(conv, funnel_stage):
    """Identifica o gargalo/objeção principal"""
    texto = conv.get('texto_completo', '').lower()
    texto_lead = conv.get('texto_lead', '').lower()
    texto_vendedor = conv.get('texto_vendedor', '').lower()
    metricas = conv.get('metricas', {})
    msgs = conv.get('mensagens', [])
    
    # Se fechou a venda, não tem gargalo
    if funnel_stage == 'fechamento':
        return {'codigo': 'VENDA_FECHADA', 'descricao': 'Venda concluída com sucesso'}
    
    # Sem atendimento
    if funnel_stage == 'sem_atendimento':
        return {'codigo': 'SEM_RESPOSTA_VEND', 'descricao': 'Vendedor não respondeu ao lead'}
    
    # Financiamento reprovado
    reprovado_kws = ['não aprovado', 'nao aprovado', 'não aprovou', 'nao aprovou', 
                     'reprovado', 'não obteve aprovação', 'nao obteve aprovacao',
                     'não passou', 'nao passou', 'não aprova', 'nao aprova',
                     'sem aprovação', 'sem aprovacao']
    if any(kw in texto for kw in reprovado_kws):
        return {'codigo': 'FIN_REPROVADO', 'descricao': 'Crédito/financiamento não aprovado'}
    
    # Preço alto / objeção de preço
    preco_kws = ['está caro', 'ta caro', 'tá caro', 'muito caro', 'preço alto',
                 'preco alto', 'acima do', 'não tenho esse valor', 'nao tenho esse valor',
                 'fora do orçamento', 'fora do orcamento', 'puxado']
    if any(kw in texto_lead for kw in preco_kws):
        return {'codigo': 'PRECO_ALTO', 'descricao': 'Lead achou o preço alto'}
    
    # Sem entrada suficiente
    entrada_kws = ['não tenho entrada', 'nao tenho entrada', 'sem entrada',
                   'valor mínimo', 'valor minimo', 'menor entrada', 
                   'entrada mais baixa', 'zero de entrada']
    if any(kw in texto_lead for kw in entrada_kws):
        return {'codigo': 'SEM_ENTRADA', 'descricao': 'Lead sem valor de entrada suficiente'}
    
    # Condições de pagamento incompatíveis
    pagto_kws = ['não fazemos parcelamento', 'nao fazemos parcelamento',
                 'não conseguimos parcelar', 'nao conseguimos parcelar',
                 'mais do que isso não podemos', 'máximo 2x', 'maximo 2x',
                 'fica apertado', 'precisamos do giro']
    if any(kw in texto_vendedor for kw in pagto_kws):
        return {'codigo': 'COND_PAGTO', 'descricao': 'Condições de pagamento incompatíveis'}
    
    # Sem estoque
    estoque_kws = ['não temos', 'nao temos', 'sem estoque', 'fora de estoque',
                   'não tenho essa', 'nao tenho essa', 'não tenho esse', 'nao tenho esse',
                   'não tenho ela', 'nao tenho ela', 'não tenho no estoque', 'nao tenho no estoque',
                   'já foi vendid', 'ja foi vendid', 'foi vendid', 'acabou de ser vendid',
                   'indisponível', 'indisponivel', 'esgotad']
    if any(kw in texto_vendedor for kw in estoque_kws):
        return {'codigo': 'SEM_ESTOQUE', 'descricao': 'Modelo desejado indisponível/vendido'}
    
    # Frete/distância
    frete_kws = ['frete', 'entrega em outro estado', 'entregam em outro',
                 'envio', 'transporte', 'distância', 'distancia', 'longe']
    if any(kw in texto for kw in frete_kws):
        return {'codigo': 'FRETE_DISTANCIA', 'descricao': 'Questão de frete/logística de entrega'}
    
    # Consórcio
    consorcio_kws = ['consórcio', 'consorcio', 'carta de crédito', 'carta de credito',
                     'carta contemplada']
    if any(kw in texto for kw in consorcio_kws):
        return {'codigo': 'CONSORCIO', 'descricao': 'Lead quer usar consórcio (não oferecido)'}
    
    # Apenas consulta / pesquisando
    consulta_kws = ['vou conferir', 'vou pensar', 'vou avaliar', 'vou ver',
                    'obrigado pela atenção', 'obrigado pela atencao',
                    'só pesquisando', 'so pesquisando', 'apenas olhando',
                    'quando decidir', 'mais pra frente', 'por enquanto']
    if any(kw in texto_lead for kw in consulta_kws):
        return {'codigo': 'APENAS_CONSULTA', 'descricao': 'Lead estava apenas pesquisando/cotando'}
    
    # Não tem interesse
    sem_interesse_kws = ['não tenho interesse', 'nao tenho interesse', 
                         'perdi o interesse', 'desisti', 'não quero mais',
                         'nao quero mais', 'obrigado mas não', 'mudei de ideia']
    if any(kw in texto_lead for kw in sem_interesse_kws):
        return {'codigo': 'SEM_INTERESSE', 'descricao': 'Lead perdeu o interesse'}
    
    # Lead parou de responder (última mensagem é do vendedor)
    non_empty_msgs = [m for m in msgs if m.get('texto', '').strip()]
    if non_empty_msgs:
        last_msg = non_empty_msgs[-1]
        if not last_msg.get('is_lead', True) and metricas.get('mensagens_lead', 0) >= 1:
            return {'codigo': 'SEM_RESPOSTA_LEAD', 'descricao': 'Lead parou de responder'}
    
    # Vendedor não deu seguimento
    if non_empty_msgs:
        last_msg = non_empty_msgs[-1]
        if last_msg.get('is_lead', False) and metricas.get('mensagens_vendedor', 0) >= 1:
            return {'codigo': 'VEND_NAO_SEGUIU', 'descricao': 'Vendedor não deu seguimento à conversa'}
    
    return {'codigo': 'NAO_IDENTIFICADO', 'descricao': 'Motivo não identificado claramente'}


# ──────────────────────────────────────────────
# QUALIDADE DO ATENDIMENTO
# ──────────────────────────────────────────────

def evaluate_quality(conv):
    """Avalia a qualidade do atendimento"""
    metricas = conv.get('metricas', {})
    texto_vendedor = conv.get('texto_vendedor', '').lower()
    texto_lead = conv.get('texto_lead', '').lower()
    msgs = conv.get('mensagens', [])
    
    scores = {}
    
    # 1. TEMPO DE RESPOSTA (1-10)
    t1 = metricas.get('tempo_primeira_resposta_min')
    if t1 is None:
        scores['tempo_resposta'] = 0  # Sem resposta
    elif t1 <= 5:
        scores['tempo_resposta'] = 10
    elif t1 <= 15:
        scores['tempo_resposta'] = 9
    elif t1 <= 30:
        scores['tempo_resposta'] = 8
    elif t1 <= 60:
        scores['tempo_resposta'] = 7
    elif t1 <= 120:
        scores['tempo_resposta'] = 6
    elif t1 <= 240:
        scores['tempo_resposta'] = 5
    elif t1 <= 480:
        scores['tempo_resposta'] = 4
    elif t1 <= 720:
        scores['tempo_resposta'] = 3
    elif t1 <= 1440:
        scores['tempo_resposta'] = 2
    else:
        scores['tempo_resposta'] = 1
    
    # 2. CORDIALIDADE (1-10)
    cordialidade = 5  # Base
    cordialidade_pos = ['bom dia', 'boa tarde', 'boa noite', 'tudo bem', 
                        'como vai', 'obrigado', 'obrigada', 'por favor',
                        'agradeço', 'agradeco', 'prazer', 'seja bem-vindo',
                        'seja bem vindo', 'à disposição', 'a disposicao',
                        'qualquer dúvida', 'qualquer duvida', 'conte comigo',
                        'estou à disposição', 'estou a disposicao']
    for kw in cordialidade_pos:
        if kw in texto_vendedor:
            cordialidade += 0.5
    
    # Penalidades
    if metricas.get('mensagens_vendedor', 0) == 0:
        cordialidade = 0
    
    # Se o vendedor se apresentou
    if any(kw in texto_vendedor for kw in ['sou o', 'sou a', 'me chamo', 'meu nome é', 'meu nome e']):
        cordialidade += 1
    
    scores['cordialidade'] = min(10, max(0, round(cordialidade)))
    
    # 3. PROATIVIDADE (1-10)
    proatividade = 5  # Base
    
    # Vendedor enviou mídia (fotos do veículo)
    if metricas.get('vendedor_enviou_midia', False):
        proatividade += 2
    
    # Vendedor fez perguntas de qualificação
    qualif_kws = ['forma de aquisição', 'forma de aquisicao', 'valor de entrada',
                  'como pretende', 'quanto pretende', 'sua cidade',
                  'qual seu interesse', 'qual a moto', 'qual modelo']
    for kw in qualif_kws:
        if kw in texto_vendedor:
            proatividade += 0.5
    
    # Vendedor apresentou detalhes técnicos
    tech_kws = ['cilindros', 'potência', 'potencia', 'torque', 'cv',
                'câmbio', 'cambio', 'refrigeração', 'refrigeracao',
                'suspensão', 'suspensao', 'freios', 'abs', 'km',
                'quilometragem', 'documentação ok', 'documentacao ok',
                'placa final', 'revisão', 'revisao']
    tech_count = sum(1 for kw in tech_kws if kw in texto_vendedor)
    proatividade += min(2, tech_count * 0.3)
    
    # Follow-up (template ou mensagem após silêncio)
    template_msgs = [m for m in msgs if m.get('tipo') == 'template' and not m.get('is_lead')]
    if template_msgs:
        proatividade += 1
    
    # Penalidade se poucas mensagens do vendedor
    if metricas.get('mensagens_vendedor', 0) <= 2:
        proatividade -= 2
    
    if metricas.get('mensagens_vendedor', 0) == 0:
        proatividade = 0
    
    scores['proatividade'] = min(10, max(0, round(proatividade)))
    
    # 4. CLAREZA (1-10)
    clareza = 5  # Base
    
    # Detalhou especificações
    if tech_count >= 3:
        clareza += 2
    elif tech_count >= 1:
        clareza += 1
    
    # Apresentou valores claramente
    if re.search(r'r\$\s*[\d.,]+', texto_vendedor):
        clareza += 1
    
    # Apresentou opções de parcelamento
    if re.search(r'\d+x\s*r\$|parcela|vezes de', texto_vendedor):
        clareza += 1
    
    # Respondeu perguntas do lead
    lead_questions = texto_lead.count('?')
    if lead_questions > 0:
        seller_after_question = metricas.get('mensagens_vendedor', 0)
        if seller_after_question >= lead_questions:
            clareza += 1
    
    if metricas.get('mensagens_vendedor', 0) == 0:
        clareza = 0
    
    scores['clareza'] = min(10, max(0, round(clareza)))
    
    # SCORE GERAL (média ponderada)
    if scores['tempo_resposta'] == 0 and scores['cordialidade'] == 0:
        scores['score_geral'] = 0
    else:
        weights = {'tempo_resposta': 0.30, 'cordialidade': 0.20, 'proatividade': 0.30, 'clareza': 0.20}
        scores['score_geral'] = round(sum(scores[k] * weights[k] for k in weights), 1)
    
    return scores


# ──────────────────────────────────────────────
# CLASSIFICAÇÃO DE CANAL
# ──────────────────────────────────────────────

# Texto pré-preenchido dos links de WhatsApp de cada canal (wa.me/55...?text=...): a 1ª mensagem do cliente
# diz de onde ele veio. Frases naturais ("Vim pelo Instagram") ou códigos curtos ([ig]). Ver COMO_USAR.md.
ORIGENS_TEXTO = [
    (r'\[ig\]|vim pelo insta|vi (a moto |o an[uú]ncio )?no insta', 'Instagram'),
    (r'\[site\]|vi (a moto |o an[uú]ncio )?no site|vim pelo site', 'Site/Landing Page'),
    (r'\[olx\]|vi (a moto |o an[uú]ncio )?na olx|vim pela olx', 'OLX'),
    (r'\[fb\]|vim pelo face|vi (a moto |o an[uú]ncio )?no face', 'Facebook'),
    (r'\[google\]|vi (a moto |o an[uú]ncio )?no google|vim pelo google', 'Google'),
    (r'\[yt\]|vi (a moto |o v[ií]deo )?no youtube|vim pelo youtube', 'YouTube'),
    (r'\[tiktok\]|vi (a moto |o v[ií]deo )?no tiktok|vim pelo tiktok', 'TikTok'),
    (r'\[ind\]|me indicaram|fui indicad|indica[çc][ãa]o d', 'Indicação'),
]


def origem_pelo_texto(conv):
    """Canal pelo texto pré-preenchido: só as 2 primeiras mensagens do cliente (é onde o link escreve)."""
    primeiras = ' '.join(m.get('texto', '') for m in conv.get('mensagens', []) if m.get('is_lead'))[:400].lower()
    for padrao, canal in ORIGENS_TEXTO:
        if re.search(padrao, primeiras):
            return canal
    return None


def classify_channel(conv):
    """Canal de origem do lead. "Instagram" fica só para a conversa no direct (SellFlux, sf_); a do ChatGuru é sempre
    WhatsApp, então a que veio do Instagram vira "WhatsApp via Instagram" (pedido do dono, 2026-11-04)."""
    canal = canal_de_origem(conv)
    if canal == 'Instagram' and not str(conv.get('chat_id', '')).startswith('sf_'):
        return 'WhatsApp via Instagram'
    return canal


def canal_de_origem(conv):
    """De onde o lead veio, pelas etiquetas e pelo texto, sem olhar onde a conversa aconteceu."""
    texto = conv.get('texto_completo', '').lower()
    texto_lead = conv.get('texto_lead', '').lower()
    tags = conv.get('tags', {})
    chat_name = conv.get('chat_name', '').lower()
    
    # Tag OLX no nome
    if tags.get('canal_tag') == 'OLX' or 'olx' in chat_name:
        return 'OLX'

    origem = origem_pelo_texto(conv)
    if origem:
        return origem
    
    # Mensagem automática de site/landing page
    if 'olá mr motos, estou interessado no modelo' in texto_lead:
        return 'Site/Landing Page'
    if 'ola mr motos, estou interessado no modelo' in texto_lead:
        return 'Site/Landing Page'
    
    # Instagram / Facebook / Indicação: só o texto do lead (vendedor divulga "nosso instagram")
    if tags.get('canal_tag') == 'Instagram' or re.search(r'\b(instagram|insta|reels|stories)\b', texto_lead):
        return 'Instagram'
    
    if tags.get('canal_tag') == 'Facebook' or re.search(r'\b(facebook|marketplace|face)\b', texto_lead):
        return 'Facebook'
    
    if any(kw in texto_lead for kw in ['indicação', 'indicacao', 'amigo indicou', 'fulano indicou',
                                   'me indicaram', 'recomendação', 'recomendacao']):
        return 'Indicação'
    
    # Sem pista na conversa: não dá para afirmar que foi orgânico
    return 'Origem não identificada'


# ──────────────────────────────────────────────
# ANÁLISE DE FINANCIAMENTO
# ──────────────────────────────────────────────

def analyze_financing(conv):
    """Analisa se houve tentativa de financiamento"""
    texto = conv.get('texto_completo', '').lower()
    texto_vendedor = conv.get('texto_vendedor', '').lower()
    
    result = {
        'tentou_financiamento': False,
        'aprovado': None,
        'motivo_reprovacao': None,
        'forma_pagamento': 'Não identificada',
    }
    
    # Detectar financiamento
    fin_kws = ['financ', 'cpf', 'simulação', 'simulacao', 'simular', 'aprovação', 'aprovacao',
               'parcela', 'entrada', 'crédito', 'credito', 'omni', 'bv financeira']
    # o "crédito" de "cartão de crédito" é cartão, não financiamento (o ramo do cartão, abaixo, olha o texto inteiro)
    texto_fin = re.sub(r'cart[aã]o de cr[eé]dito', '', texto)
    if any(kw in texto_fin for kw in fin_kws):
        result['tentou_financiamento'] = True
        
        # Verificar aprovação
        reprovado_kws = ['não aprovado', 'nao aprovado', 'não aprovou', 'nao aprovou',
                        'reprovado', 'não obteve aprovação', 'nao obteve aprovacao',
                        'não passou', 'nao passou', 'não aprova', 'nao aprova']
        # sem "aprovação"/"passou": "aguardando aprovação" e "passou o endereço" não são crédito aprovado
        aprovado_kws = ['aprovado', 'aprovada', 'aprovou']
        
        if any(kw in texto for kw in reprovado_kws):
            result['aprovado'] = False
            result['motivo_reprovacao'] = 'CPF não aprovado no financiamento'
        elif any(kw in texto_vendedor for kw in aprovado_kws) and not any(kw in texto for kw in reprovado_kws):
            result['aprovado'] = True
        
        result['forma_pagamento'] = 'Financiamento'
    
    # Detectar cartão
    if any(kw in texto for kw in ['cartão', 'cartao', 'crédito', 'credito', 'débito', 'debito']):
        if not result['tentou_financiamento']:
            result['forma_pagamento'] = 'Cartão'
    
    # Detectar à vista
    if any(kw in texto for kw in ['à vista', 'a vista', 'pix', 'transferência', 'transferencia', 'dinheiro']):
        if result['forma_pagamento'] == 'Não identificada':
            result['forma_pagamento'] = 'À vista'
    
    # Detectar troca
    if any(kw in texto for kw in ['troca', 'aceita moto', 'tenho uma moto', 'moto na troca',
                                   'pegar na troca', 'trocar']):
        if result['forma_pagamento'] == 'Não identificada':
            result['forma_pagamento'] = 'Troca'
        else:
            result['forma_pagamento'] += ' + Troca'
    
    # Consórcio
    if any(kw in texto for kw in ['consórcio', 'consorcio', 'carta']):
        if result['forma_pagamento'] == 'Não identificada':
            result['forma_pagamento'] = 'Consórcio'
    
    return result


# ──────────────────────────────────────────────
# ANÁLISE DE URGÊNCIA
# ──────────────────────────────────────────────

def classify_urgency(conv):
    """Classifica o nível de urgência do lead"""
    texto_lead = conv.get('texto_lead', '').lower()
    metricas = conv.get('metricas', {})
    
    score = 0
    
    # Indicadores de ALTA urgência
    alta_kws = ['urgente', 'preciso hoje', 'preciso pra hoje', 'amanhã', 'amanha',
                'já quero', 'ja quero', 'quero fechar', 'quero comprar agora',
                'tenho pressa', 'preciso logo', 'hoje mesmo', 'pode ser hoje',
                'posso ir hoje', 'vou hoje', 'vou amanhã']
    if any(kw in texto_lead for kw in alta_kws):
        score += 3
    
    # Lead responde rápido (muitas msgs em pouco tempo)
    if metricas.get('mensagens_lead', 0) >= 5 and metricas.get('duracao_dias', 99) <= 1:
        score += 2
    
    # Lead já tem entrada/forma de pagamento definida
    if any(kw in texto_lead for kw in ['tenho entrada', 'entrada de', 'à vista', 'a vista',
                                        'pago à vista', 'pago a vista', 'já tenho', 'ja tenho']):
        score += 2
    
    # Lead faz perguntas detalhadas (documentação, km, estado)
    if any(kw in texto_lead for kw in ['documentação', 'documentacao', 'quilometragem',
                                        'km', 'revisão', 'revisao', 'original',
                                        'chave reserva', 'manual']):
        score += 1
    
    # Lead envia dados pessoais prontamente (CPF)
    if re.search(r'\d{3}\.?\d{3}\.?\d{3}-?\d{2}', texto_lead) or re.search(r'\d{11}', texto_lead):
        score += 1
    
    # Indicadores de BAIXA urgência
    if any(kw in texto_lead for kw in ['ano que vem', 'mais pra frente', 'no futuro',
                                        'talvez', 'vou pensar', 'só pesquisando',
                                        'so pesquisando', 'quando juntar', 'juntando']):
        score -= 2
    
    if score >= 4:
        return 'Alta'
    elif score >= 2:
        return 'Média'
    elif score >= 0:
        return 'Baixa'
    else:
        return 'Muito Baixa'


# ──────────────────────────────────────────────
# ANÁLISE DE SENTIMENTO
# ──────────────────────────────────────────────

def analyze_sentiment(conv):
    """Analisa o sentimento geral do lead"""
    texto_lead = conv.get('texto_lead', '').lower()
    msgs = conv.get('mensagens', [])
    
    positivo = 0
    negativo = 0
    
    pos_kws = ['obrigado', 'obrigada', 'agradeço', 'agradeco', 'excelente', 
               'top', 'show', 'perfeito', 'maravilhoso', 'adorei', 'gostei',
               'interessante', 'bonita', 'linda', 'joia', 'ótimo', 'otimo',
               'massa', 'muito bom', 'valeu', 'sensacional']
    
    neg_kws = ['absurdo', 'horrível', 'horrivel', 'péssimo', 'pessimo',
               'demora', 'demorou', 'falta de respeito', 'descaso',
               'insatisfeito', 'reclamar', 'reclamação', 'reclamacao']
    
    frustration_patterns = ['???']
    
    for kw in pos_kws:
        if kw in texto_lead:
            positivo += 1
    
    for kw in neg_kws:
        if kw in texto_lead:
            negativo += 1
    
    # Mensagens repetidas de frustração (???, !!)
    for msg in msgs:
        if msg.get('is_lead') and msg.get('texto', ''):
            txt = msg['texto']
            if any(p in txt for p in frustration_patterns):
                negativo += 1
    
    if negativo >= 3:
        return 'Frustrado'
    elif negativo > positivo:
        return 'Negativo'
    elif positivo > negativo and positivo >= 2:
        return 'Positivo'
    else:
        return 'Neutro'


# ──────────────────────────────────────────────
# EXTRAÇÃO DE INTERESSE PRINCIPAL
# ──────────────────────────────────────────────

# ──────────────────────────────────────────────
# EXTRAÇÃO DE INTERESSE PRINCIPAL
# ──────────────────────────────────────────────

BRAND_KEYWORDS = {
    'Honda': ['HONDA', 'CG', 'TITAN', 'FAN', 'START', 'CARGO', 'POP', 'BIZ', 'ELITE', 'PCX', 'ADV', 'SH',
              'CB', 'CBR', 'TWISTER', 'HORNET', 'FIREBLADE', 'REPSOL', 'XRE', 'SAHARA', 'TORNADO', 'BROS',
              'NXR', 'NX', 'FALCON', 'NC', 'AFRICA TWIN', 'CRF', 'TRANSALP', 'SHADOW', 'REBEL', 'GOLDWING'],
    'Yamaha': ['YAMAHA', 'MT', 'R1', 'R3', 'R6', 'R7', 'R15', 'YZF', 'XJ6', 'FAZER', 'FZ25', 'FZ 25', 'FZ15',
               'FZ 15', 'FZ', 'FACTOR', 'YBR', 'LANDER', 'CROSSER', 'XTZ', 'TENERE', 'TÉNÉRÉ', 'XT 660', 'XT660',
               'XT', 'TRACER', 'NMAX', 'XMAX', 'TMAX', 'NEO', 'FLUO', 'MIDNIGHT', 'DRAG STAR', 'BOLT', 'V-MAX', 'XVS'],
    'Suzuki': ['SUZUKI', 'GSX-R', 'GSX-S', 'GSX', 'SRAD', 'HAYABUSA', 'BUSA', 'V-STROM', 'VSTROM', 'DL',
               'BOULEVARD', 'INTRUDER', 'BANDIT', 'GLADIUS', 'SV', 'GSR', 'BURGMAN', 'YES', 'KATANA', 'GIXXER'],
    'Kawasaki': ['KAWASAKI', 'NINJA', 'ZX', 'H2', 'Z1000', 'Z900', 'Z800', 'Z750', 'Z650', 'Z500', 'Z400', 'Z300',
                 'Z 1000', 'Z 900', 'Z 800', 'Z 750', 'Z 650', 'Z 500', 'Z 400', 'Z', 'VERSYS', 'VULCAN', 'ER-6', 'W800', 'KLR', 'KLX'],
    'BMW': ['BMW', 'GS', 'R 1250', 'R 1200', 'R 1300', 'GS 1250', 'GS 1200', 'GS 1300', 'F 850', 'F 800', 'F 750',
            'F 700', 'F 900', 'S 1000', 'S1000RR', 'S 1000RR', 'S1000XR', 'S 1000XR', 'S1000R', 'G 310', 'GS 310',
            'C 400', 'C400', 'C 650', 'K 1600', 'R NINET', 'R18'],
    'Triumph': ['TRIUMPH', 'TIGER', 'STREET TRIPLE', 'SPEED TRIPLE', 'ROCKET', 'BONNEVILLE', 'STREET TWIN',
                'SPEED TWIN', 'SCRAMBLER', 'SPEED 400', 'THRAXTON', 'TRIDENT', 'DAYTONA'],
    'Ducati': ['DUCATI', 'PANIGALE', 'SUPERSPORT', 'MONSTER', 'STREETFIGHTER', 'MULTISTRADA', 'DIAVEL', 'XDIAVEL', 'DESERTX', 'DESERT X', 'HYPERMOTARD'],
    'Harley-Davidson': ['HARLEY', 'HARLEY-DAVIDSON', 'SPORTSTER', 'IRON', 'FAT BOY', 'FAT BOB', 'BREAKOUT', 'HERITAGE', 'LOW RIDER', 'STREET BOB', 'ROAD KING', 'STREET GLIDE', 'ROAD GLIDE', 'PAN AMERICA'],
    'KTM': ['KTM', 'DUKE', 'ADVENTURE', 'RC', 'EXC'],
    'Royal Enfield': ['ROYAL ENFIELD', 'ROYAL', 'METEOR', 'HUNTER', 'CLASSIC', 'INTERCEPTOR', 'CONTINENTAL GT', 'HIMALAYAN', 'SCRAM', 'SHOTGUN'],
    'Dafra': ['DAFRA', 'CITYCOM', 'MAXSYM', 'CRUISYM', 'NEXT', 'NH', 'APACHE', 'RIVA', 'SPEED'],
    'Bajaj': ['BAJAJ', 'DOMINAR', 'PULSAR'],
    'CFMoto': ['CFMOTO', '450SR', '450MT', 'IBEX', '800MT', '700CL-X', 'NK'],
    'Haojue': ['HAOJUE', 'DR 160', 'MASTER RIDE', 'DK 150', 'CHOPPER ROAD', 'VR 150', 'LINDAS', 'TR 150'],
}

def identify_brand_from_text(text):
    """Identifica a marca de moto a partir de um texto"""
    if not text:
        return None
    up = text.upper()
    for brand, kws in BRAND_KEYWORDS.items():
        for kw in kws:
            pattern = r'\b' + re.escape(kw) + r'\b'
            if re.search(pattern, up):
                return brand
    return None


# Como a marca aparece escrita dentro do modelo, além do próprio nome (chave: a marca só com letras e números)
APELIDOS_DE_MARCA = {'HARLEYDAVIDSON': ('HARLEY',), 'ROYALENFIELD': ('ROYAL',), 'CFMOTO': ('CF MOTO',)}
# Ano solto ("2023"), par fabricação/modelo ("2022/2023", "2022/23") ou par curto ("21/22")
RE_ANO_NO_MODELO = re.compile(r'(?<!\d)((?:19|20)\d{2})(?:\s*/\s*((?:19|20)?\d{2}))?(?!\d)|(?<!\d)(\d{2})/(\d{2})(?!\d)')


def _padrao_da_marca(nome):
    palavras = re.findall(r'[A-Za-z0-9]+', nome)
    if not palavras:
        return None
    return r'(?<![A-Za-z0-9])' + r'[\s\-]*'.join(map(re.escape, palavras)) + r'(?![A-Za-z0-9])'


def sem_marca_e_ano_repetidos(interest):
    """A tela mostra marca, modelo e ano lado a lado: a marca e o ano não se repetem dentro do modelo ("Yamaha" +
    "YAMAHA XJ6 2013" + "2013" -> modelo "XJ6"). Vale para o modelo das regras e para o da IA; o que não é repetição
    fica como veio (outro ano, texto livre). Modelo que era só a marca fica vazio: a tela mostra a marca. Bateria de
    usabilidade de 2026-11-04 (A·F01-003). Só muda a análise: o texto enviado à IA e o carimbo não mudam."""
    modelo = interest.get('modelo')
    if not isinstance(modelo, str) or not modelo.strip():
        return interest
    novo = modelo
    marca = interest.get('marca')
    if isinstance(marca, str) and marca.strip() and marca.strip().upper() != 'N/I':
        for nome in (marca, *APELIDOS_DE_MARCA.get(re.sub(r'[^A-Z0-9]', '', marca.upper()), ())):
            padrao = _padrao_da_marca(nome)
            if padrao:
                novo = re.sub(padrao, ' ', novo, flags=re.IGNORECASE)
    anos = set(re.findall(r'(?:19|20)\d{2}', str(interest.get('ano') or '')))
    if anos:
        def sem_o_ano(m):
            if m.group(1):
                par = m.group(2)
                repetido = m.group(1) in anos or (par and (par if len(par) == 4 else '20' + par) in anos)
            else:
                repetido = '20' + m.group(3) in anos or '20' + m.group(4) in anos
            return ' ' if repetido else m.group(0)
        novo = RE_ANO_NO_MODELO.sub(sem_o_ano, novo)
    if novo == modelo:
        return interest
    novo = re.sub(r'\s+', ' ', re.sub(r'\(\s*\)|\[\s*\]', ' ', novo)).strip(' -/|,.;:')
    return {**interest, 'modelo': novo or None}


def extract_main_interest(conv):
    """Extrai o interesse principal do lead (marca, modelo, ano, categoria)"""
    tags = conv.get('tags', {})
    extracao = conv.get('extracao', {})
    veiculos = extracao.get('veiculos', {}).get('veiculos_mencionados', [])
    anos = extracao.get('veiculos', {}).get('anos_mencionados', [])
    chat_name = conv.get('chat_name', '')
    full_text = conv.get('texto_completo', '')
    lead_text = conv.get('texto_lead', '')
    
    interest = {
        'marca': None,
        'modelo': None,
        'ano': None,
        'categoria': 'Não identificada',
        'fonte_info': 'texto',
    }
    
    # 1. Primeiro: tentar extrair do nome do chat / tag
    if tags.get('interesse_tag'):
        interest['modelo'] = tags['interesse_tag']
        interest['fonte_info'] = 'tag_chat'
        interest['marca'] = identify_brand_from_text(tags['interesse_tag'])
        
    # 2. Segundo: veículos extraídos do texto
    if not interest['modelo'] and veiculos:
        first_veh = veiculos[0]
        interest['modelo'] = first_veh.get('modelo')
        interest['marca'] = first_veh.get('marca') if first_veh.get('marca') != 'N/I' else None
        interest['fonte_info'] = 'texto'
        
    # 3. Terceiro: landing page ("estou interessado no modelo: X")
    if not interest['modelo']:
        lp_match = re.search(r'estou interessado no modelo:\s*([^\n\r]+)', lead_text or full_text, re.IGNORECASE)
        if lp_match:
            lp_model = lp_match.group(1).strip()
            if lp_model and len(lp_model) > 1 and not lp_model.lower().startswith('gostaria'):
                interest['modelo'] = lp_model
                interest['marca'] = identify_brand_from_text(lp_model)
                interest['fonte_info'] = 'landing_page'
                
    # 4. Quarto: partes do nome do chat (ex: "Jhonathan - FZ25")
    if not interest['modelo']:
        parts = [p.strip() for p in re.split(r'[-*|]', chat_name) if p.strip()]
        for p in parts[1:]:
            b = identify_brand_from_text(p)
            if b:
                interest['marca'] = b
                interest['modelo'] = p
                interest['fonte_info'] = 'chat_name'
                break
                
    # Se encontrou modelo mas marca ainda é None, tentar inferir do chat_name ou full_text
    if interest['modelo'] and not interest['marca']:
        interest['marca'] = identify_brand_from_text(interest['modelo']) or identify_brand_from_text(chat_name) or identify_brand_from_text(full_text)
        
    # 5. Ano
    if tags.get('ano_tag'):
        interest['ano'] = tags['ano_tag']
    elif anos:
        interest['ano'] = anos[0]
    else:
        # Procurar ano no chat_name
        yr_match = re.search(r'\b(20[0-2]\d)\b', chat_name)
        if yr_match:
            interest['ano'] = yr_match.group(1)
        else:
            yr_text = re.search(r'\b(20[0-2]\d)\b', full_text)
            if yr_text:
                interest['ano'] = yr_text.group(1)
                
    # 6. Categoria
    if interest['modelo']:
        model_upper = interest['modelo'].upper()
        for cat, models in CATEGORIAS_MOTO.items():
            for m in models:
                pat = r'\b' + re.escape(m.upper()) + r'\b'
                if re.search(pat, model_upper) or m.upper() in model_upper:
                    interest['categoria'] = cat
                    break
            if interest['categoria'] != 'Não identificada':
                break
                
    if interest['categoria'] == 'Não identificada' and veiculos:
        interest['categoria'] = classify_category(veiculos)

    return sem_marca_e_ano_repetidos(interest)   # depois da categoria: ela continua lida do nome inteiro


# ──────────────────────────────────────────────
# HORA DE PICO
# ──────────────────────────────────────────────

CONTAS_SISTEMA = ()


def vendedores_reais(conv):
    return [v for v in conv.get('vendedores', []) if not any(s in v for s in CONTAS_SISTEMA)]


def extract_first_contact_hour(conv):
    """Extrai a hora do primeiro contato do lead"""
    msgs = conv.get('mensagens', [])
    for msg in msgs:
        if msg.get('is_lead') and msg.get('criado_em'):
            try:
                dt = datetime.strptime(msg['criado_em'], "%d-%m-%Y %H:%M:%S")
                return {
                    'hora': dt.hour,
                    'dia_semana': dt.strftime('%A'),
                    'dia_semana_num': dt.weekday(),
                    'data': dt.strftime('%d/%m/%Y'),
                }
            except ValueError:
                pass
    return None


# ──────────────────────────────────────────────
# GERAR RESUMO DA CONVERSA
# ──────────────────────────────────────────────

def generate_summary(conv, funnel_stage, bottleneck, interest, financing):
    """Gera um resumo textual curto da conversa"""
    nome = conv.get('tags', {}).get('nome_limpo', conv.get('chat_name', 'Lead'))
    vendedores = vendedores_reais(conv)
    vendedor = vendedores[0] if vendedores else 'Nenhum'
    
    # Marca e modelo que existem (o modelo pode faltar: o resumo dizia "Honda None" ou "None None")
    moto = ' '.join(str(v) for v in (interest.get('marca'), interest.get('modelo')) if v) or 'moto não identificada'

    stage_labels = {
        'sem_atendimento': 'não foi atendido',
        'primeiro_contato': 'ficou no primeiro contato',
        'sondagem': 'ficou na fase de sondagem',
        'simulacao': 'passou por simulação de financiamento',
        'proposta': 'recebeu proposta de valor',
        'negociacao': 'entrou em negociação',
        'fechamento': 'fechou a compra',
    }
    
    stage_text = stage_labels.get(funnel_stage, funnel_stage)
    
    parts = [f"{nome} demonstrou interesse em {moto}"]
    parts.append(f"e {stage_text}.")
    
    if bottleneck['codigo'] not in ('VENDA_FECHADA', 'NAO_IDENTIFICADO'):
        parts.append(f"Gargalo: {bottleneck['descricao']}.")
    
    if financing.get('tentou_financiamento') and financing.get('aprovado') == False:
        parts.append("Financiamento não aprovado.")
    
    return " ".join(parts)


# ──────────────────────────────────────────────
# CLASSIFICAÇÃO POR IA (02_classificar_ia.py)
# ──────────────────────────────────────────────

GARGALO_DESCRICOES = {
    'VENDA_FECHADA': 'Venda concluída com sucesso',
    'SEM_RESPOSTA_VEND': 'Vendedor não respondeu ao lead',
    'VEND_NAO_SEGUIU': 'Vendedor não deu seguimento à conversa',
    'SEM_RESPOSTA_LEAD': 'Lead parou de responder',
    'SEM_ESTOQUE': 'Modelo desejado indisponível/vendido',
    'PRECO_ALTO': 'Lead achou o preço alto',
    'SEM_ENTRADA': 'Lead sem valor de entrada suficiente',
    'FIN_REPROVADO': 'Crédito/financiamento não aprovado',
    'COND_PAGTO': 'Condições de pagamento incompatíveis',
    'AVALIACAO_TROCA': 'Sem acordo na avaliação da troca',
    'FRETE_DISTANCIA': 'Questão de frete/logística de entrega',
    'CONSORCIO': 'Lead quer usar consórcio (não oferecido)',
    'COMPROU_OUTRO_LUGAR': 'Lead comprou em outro lugar',
    'APENAS_CONSULTA': 'Lead estava apenas pesquisando/cotando',
    'SEM_INTERESSE': 'Lead perdeu o interesse',
    'NAO_IDENTIFICADO': 'Motivo não identificado claramente',
}

FIN_APROVADO = {'aprovado': True, 'reprovado': False}

_ia_mod = None


def modulo_ia():
    """02_classificar_ia.py como módulo (transcrições, mascaramento de dados pessoais)."""
    global _ia_mod
    if _ia_mod is None:
        spec = importlib.util.spec_from_file_location("ia", os.path.join(os.path.dirname(os.path.abspath(__file__)), "02_classificar_ia.py"))
        _ia_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_ia_mod)
    return _ia_mod


def sem_placa(texto):
    """Placa (a mesma regra do envio à IA) fora do texto livre que a IA escreveu, antes de ir ao data.js. A IA às vezes
    repete o que o cliente digitou: uma placa passou no campo evidencia (bateria de usabilidade, 2026-11-04). Só muda
    a saída: nada é reclassificado."""
    return operacao_local.mascarar_placa(texto) if isinstance(texto, str) and texto else texto


def mascarar_texto_livre(texto):
    """Evidência, mensagem e resposta à objeção: CPF, data completa e telefone (regra do 02) e placa. Resumo, próximo
    passo e comentário levam só sem_placa: a regra do 02 trocaria "volta em 10/11/2026" por [DATA], e CPF e
    telefone já chegam mascarados à IA."""
    return sem_placa(modulo_ia().mascarar_dados_pessoais(texto)) if isinstance(texto, str) and texto else texto


def campos_v3(ia):
    """Campos da classificação v3 para o painel (classificações v2 não têm: o painel trata a falta).
    Só entra o que tem valor, e textos livres passam de novo pelo mascaramento de dados pessoais."""
    if not ia:
        return {}
    mascarar = mascarar_texto_livre
    out = {}
    criterios = {k: v for k, v in (ia.get('criterios') or {}).items() if v not in (None, 0)}
    if criterios:
        out['criterios'] = criterios
    moto = {k: v for k, v in (ia.get('moto_do_cliente') or {}).items() if v not in (None, '', 0)}
    if moto.get('modelo'):
        out['moto_cliente'] = moto
    if isinstance(ia.get('roteiro'), dict):
        # 1 = fez, 0 = não fez, null = não se aplica
        out['roteiro'] = {k: {'sim': 1, 'nao': 0}.get(v) for k, v in ia['roteiro'].items()}
    if ia.get('financeira'):
        out['financeira'] = ia['financeira'].strip()[:40]
    if ia.get('objecao') and ia['objecao'] != 'NENHUMA':
        out['objecao'] = ia['objecao']
        out['objecao_ok'] = bool(ia.get('objecao_contornada'))
        if (ia.get('resposta_objecao') or '').strip():
            out['resposta_objecao'] = mascarar(ia['resposta_objecao'].strip())[:300]
    for campo, destino, limite in (('evidencia', 'evidencia', 220), ('mensagem_retomada', 'mensagem', 500)):
        if (ia.get(campo) or '').strip():
            out[destino] = mascarar(ia[campo].strip())[:limite]
    return out


def carregar_classificacao_ia():
    campos = ('tipo_negocio', 'estagio_funil', 'gargalo', 'interesse', 'forma_pagamento', 'financiamento_status',
              'urgencia', 'sentimento', 'cordialidade', 'proatividade', 'clareza', 'prioridade_retomada',
              'resumo', 'proximo_passo', 'comentario_atendimento')
    dados = {chat_id: v['classificacao'] for chat_id, v in armazem.ler_rodada(IA_PATH, {}).items()}
    # Classificação incompleta volta para as regras em vez de quebrar a análise
    return {k: c for k, c in dados.items()
            if isinstance(c, dict) and all(f in c for f in campos) and isinstance(c['interesse'], dict)}


def aplicar_ia(ia, funnel, bottleneck, quality, financing, urgency, sentiment, interest):
    """Sobrepõe a classificação por regras com a da IA. Tempo de resposta continua medido."""
    funnel = ia['estagio_funil']
    bottleneck = {
        'codigo': ia['gargalo'],
        'descricao': ia.get('gargalo_descricao') or GARGALO_DESCRICOES.get(ia['gargalo'], ia['gargalo']),
    }

    quality = dict(quality)
    for k in ('cordialidade', 'proatividade', 'clareza'):
        quality[k] = ia[k]
    if quality['tempo_resposta'] == 0 and quality['cordialidade'] == 0:
        quality['score_geral'] = 0
    else:
        weights = {'tempo_resposta': 0.30, 'cordialidade': 0.20, 'proatividade': 0.30, 'clareza': 0.20}
        quality['score_geral'] = round(sum(quality[k] * weights[k] for k in weights), 1)

    status = ia['financiamento_status']
    financing = {
        'tentou_financiamento': status != 'nao_solicitado',
        'aprovado': FIN_APROVADO.get(status),
        'motivo_reprovacao': 'Crédito não aprovado' if status == 'reprovado' else None,
        'forma_pagamento': ia['forma_pagamento'],
    }

    # Interesse: a IA vence, mas campos que ela deixou nulos mantêm o que as regras acharam
    ii = ia['interesse']
    interest = sem_marca_e_ano_repetidos({
        'marca': ii.get('marca') or interest.get('marca'),
        'modelo': ii.get('modelo') or interest.get('modelo'),
        'ano': ii.get('ano') or interest.get('ano'),
        'categoria': ii['categoria'] if ii.get('categoria') != 'Não identificada' else interest.get('categoria'),
        'fonte_info': 'ia',
    })
    return funnel, bottleneck, quality, financing, ia['urgencia'], ia['sentimento'], interest


# ──────────────────────────────────────────────
# SINAIS DE FOLLOW-UP E BOAS PRÁTICAS
# ──────────────────────────────────────────────

def sinais_de_follow_up(mensagens):
    """O que o painel precisa para a cadência de follow-up e o placar de boas práticas.

    - ult_msg_cliente_iso: janela de 24h da Meta (dentro dela o vendedor pode escrever livre;
      fora, só template aprovado)
    - toques_apos_cliente: em quantos DIAS diferentes o vendedor escreveu depois da última
      mensagem do cliente (uma rajada de mensagens no mesmo dia conta como um toque)
    - reativacoes: templates enviados após 20h+ sem resposta do cliente (follow-up de verdade no WABA);
      a resposta conta só para a última reativação antes dela
    - envio_falhou_iso: o vendedor tentou mandar algo depois da última mensagem entregue e deu erro
    - midia_humana: vendedor mandou foto/vídeo/áudio pessoalmente (não conta template)
    Mensagens com status Erro não chegaram ao cliente: não contam como toque nem como última do vendedor.
    """
    ms = []
    for m in mensagens:
        try:
            ms.append((datetime.strptime(m['criado_em'], "%d-%m-%Y %H:%M:%S"), m))
        except (ValueError, TypeError):
            pass
    ms.sort(key=lambda x: x[0])
    validas = [(t, m) for t, m in ms if m.get('status') != 'Erro']
    ult_cliente = max((t for t, m in ms if m['is_lead']), default=None)
    depois = [(t, m) for t, m in validas if not m['is_lead'] and (ult_cliente is None or t > ult_cliente)]
    ult_vendedor = max((t for t, m in validas if not m['is_lead']), default=None)
    ult_valida = max((t for t, m in validas), default=None)
    falhou = max((t for t, m in ms if not m['is_lead'] and m.get('status') == 'Erro'
                  and (ult_valida is None or t > ult_valida)), default=None)
    reativacoes, textos = [], []
    ultimo_do_cliente = None
    for t, m in validas:
        if m['is_lead']:
            ultimo_do_cliente = t
        elif m['tipo'] == 'template' and ultimo_do_cliente and (t - ultimo_do_cliente).total_seconds() >= 20 * 3600:
            reativacoes.append(t)
            textos.append(m.get('texto') or '')
    do_cliente = [t for t, m in ms if m['is_lead']]
    limites = reativacoes[1:] + [datetime.max]
    resposta = [any(r < t2 < fim for t2 in do_cliente) for r, fim in zip(reativacoes, limites)]
    respondidas = sum(resposta)
    return {
        '_retomadas': list(zip(textos, resposta)),   # para o ranking de templates (sai antes do data.js)
        'ult_msg_cliente_iso': ult_cliente.strftime("%Y-%m-%dT%H:%M") if ult_cliente else None,
        'ult_msg_vendedor_iso': ult_vendedor.strftime("%Y-%m-%dT%H:%M") if ult_vendedor else None,
        'envio_falhou_iso': falhou.strftime("%Y-%m-%dT%H:%M") if falhou else None,
        'toques_apos_cliente': len({t.date() for t, m in depois}),
        'reativacoes': len(reativacoes),
        'reativacoes_respondidas': respondidas,
        'midia_humana': any(not m['is_lead'] and m['tipo'] in ('image', 'video', 'audio') and m.get('status') != 'Erro'
                            for t, m in ms),
    }


def normalizar_template(texto, nome=None, modelo=None):
    """O mesmo template enviado para clientes diferentes vira um texto só: nome e moto do cliente viram
    {nome} e {moto}; números (valores, datas) viram #."""
    t = texto or ''
    primeiro = (nome or '').split()[0] if (nome or '').split() else ''
    if len(primeiro) >= 3:
        t = re.sub(r'\b' + re.escape(primeiro) + r'\b', '{nome}', t, flags=re.IGNORECASE)
    if modelo and len(modelo) >= 2:
        t = re.sub(re.escape(modelo), '{moto}', t, flags=re.IGNORECASE)
    t = re.sub(r'\d+([.,]\d+)*', '#', t)
    return re.sub(r'\s+', ' ', t).strip()


def ranking_templates(retomadas, minimo=3, limite=15):
    """Templates de retomada (enviados após 20h+ de silêncio do cliente): quantos saíram e quantos tiveram
    resposta antes da retomada seguinte. Base toda: o painel não filtra este ranking."""
    contagem = defaultdict(lambda: [0, 0])
    for texto, respondeu, nome, modelo in retomadas:
        chave = normalizar_template(texto, nome, modelo)
        if not chave:
            continue
        contagem[chave][0] += 1
        contagem[chave][1] += int(bool(respondeu))
    mascarar = modulo_ia().mascarar_dados_pessoais
    linhas = [{'texto': mascarar(k)[:400], 'enviados': e, 'respondidos': r} for k, (e, r) in contagem.items() if e >= minimo]
    return sorted(linhas, key=lambda l: -l['enviados'])[:limite]


# ──────────────────────────────────────────────
# CONVERSAS PARA A FICHA DO LEAD
# ──────────────────────────────────────────────

MENSAGENS_JS_PATH = os.path.join(BASE_DIR, "dashboard", "mensagens.js")
TIPOS_MSG = {'chat': '', 'image': 'imagem', 'audio': 'áudio', 'video': 'vídeo', 'document': 'documento',
             'sticker': 'figurinha', 'location': 'localização', 'vcard': 'contato', 'template': 'mensagem automática'}


def carregar_estoque():
    """O estoque do painel, montado pela central (estoque_central.py): leitura do site (00b), histórico de
    dias e preços, e o retrato do Dossiê gravado pelo 00c (disponíveis, saídas com motivo, dossiês aprovados,
    motos sem anúncio). Sem o retrato, vale só o site, como antes."""
    dados = os.path.join(BASE_DIR, "dados")
    return estoque_central.montar(dados, estoque_central.ler_json(os.path.join(dados, "estoque_central.json")))


def gravar_contexto_estoque(estoque, resultados):
    """dados/contexto_estoque.md: o estoque de agora em texto, sem dados pessoais, para conversas com IA.
    A procura por modelo entra só como contagem (leads e perdidos por falta de estoque)."""
    leads, perdidos = Counter(), Counter()
    for r in resultados:
        interesse = r['interesse']
        if not interesse.get('modelo'):
            continue
        modelo = ' '.join(filter(None, [interesse.get('marca'), interesse['modelo']]))
        leads[modelo] += 1
        perdidos[modelo] += r['gargalo']['codigo'] == 'SEM_ESTOQUE'
    procura = [(m, n, perdidos[m]) for m, n in leads.most_common(30)]
    caminho = os.path.join(BASE_DIR, "dados", "contexto_estoque.md")
    with open(caminho + ".tmp", "w", encoding="utf-8") as f:
        f.write(estoque_central.contexto_md(estoque, procura))
    os.replace(caminho + ".tmp", caminho)
    return caminho


def compras_revendamais(conversas):
    """Vendas do RevendaMais (00d_vendas_rm.py) ligadas às conversas pela cascata de vendas_rm.ligar_conversas: o
    telefone do contato ou um número que o cliente digitou (com as variações), e as ligações por nome, moto e revisadas
    de dados/vendas_ligadas.json (scripts/ligar_vendas_rm.py). Devolve ({chat_id: compra_rm}, {chat_id: venda_rm}).
    Roda antes da análise de cada conversa: a revisão da classificação lê conv['venda_rm'] dentro do laço.
    Sem vendas lidas, nenhuma."""
    vendas = (vendas_rm.ler_arquivo() or {}).get("vendas") or []
    if not vendas:
        return {}, {}
    chave = vendas_rm.chave()
    ia = modulo_ia()

    def transcricao(link):
        return ia.TRANSCRICOES.get(ia.chave_audio(link))
    fichas = [vendas_rm.ficha_de_telefones(c['chat_id'], c.get('phone'),
                                           vendas_rm.textos_do_cliente(c.get('mensagens'), transcricao),
                                           ((c.get('metricas') or {}).get('primeira_mensagem_iso') or '')[:10], chave)
              for c in conversas]
    compras, ligacoes, por_venda = vendas_rm.ligar_conversas(fichas, vendas, chave, vendas_rm.ler_variantes(),
                                                             vendas_rm.ler_ligadas())
    pos_venda = sum(1 for c in compras.values() if c['pos_venda'])
    r = vendas_rm.resumo_das_ligacoes(vendas, por_venda, chave)
    print(f"   [OK] RevendaMais: {r['vendas']} venda(s) lidas; ligadas a conversas: {r['telefone']} pelo telefone,"
          f" {r['nome']} pelo nome, {r['revisado']} revisada(s), {r['moto']} provável(is) pela moto; {r['salao']} sem"
          f" conversa ligada (salão ou a conferir); {pos_venda} conversa(s) de quem já tinha comprado")
    return compras, ligacoes


TENTATIVAS_TROCA = 5
ESPERA_TROCA_SEGUNDOS = 1.0


def trocar_com_nova_tentativa(tmp, destino):
    """os.replace com novas tentativas: no Windows ele falha (PermissionError) enquanto outro programa lê o
    destino, como um antivírus ou um download em andamento. Antes, uma falha dessas descartava a geração inteira
    do painel (auditoria run-2, 2026-10-23)."""
    for tentativa in range(TENTATIVAS_TROCA):
        try:
            return os.replace(tmp, destino)
        except PermissionError:
            if tentativa == TENTATIVAS_TROCA - 1:
                raise
            time.sleep(ESPERA_TROCA_SEGUNDOS)


def gravar_js_do_painel(destino, cabecalho, variavel, dados):
    """Grava ao lado e troca de uma vez: o servidor nunca entrega um arquivo pela metade. A cópia temporária
    (com os dados de todos os vendedores) fica em dados/, no mesmo disco, e não na pasta servida pelo painel,
    onde um login de carteira poderia baixá-la; se a gravação falhar, ela é apagada."""
    pasta = os.path.join(BASE_DIR, "dados")
    os.makedirs(pasta, exist_ok=True)
    tmp = os.path.join(pasta, os.path.basename(destino) + ".tmp")
    try:
        with open(tmp, 'w', encoding='utf-8') as f:
            f.write(cabecalho)
            f.write(variavel + " = ")
            json.dump(dados, f, ensure_ascii=False, separators=(',', ':'))
            f.write(";\n")
        trocar_com_nova_tentativa(tmp, destino)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def gerar_mensagens_js(conversas):
    """dashboard/mensagens.js: a conversa de cada lead para a ficha, carregado só quando uma ficha é aberta.
    Mesmo mascaramento das instruções da IA (CPF, datas completas, telefones); áudios com transcrição."""
    ia = modulo_ia()

    saida = {}
    for conv in conversas:
        linhas = []
        for m in conv['mensagens']:
            try:
                quando = datetime.strptime(m['criado_em'], "%d-%m-%Y %H:%M:%S").strftime("%d/%m/%y %H:%M")
            except (ValueError, TypeError):
                quando = ''
            transcricao = ia.TRANSCRICOES.get(ia.chave_audio(m.get('link'))) if m['tipo'] == 'audio' else None
            texto = transcricao or m.get('texto') or ''
            # [quando, autor ('' = cliente), tipo legível, texto mascarado, 1 = áudio transcrito, 1 = não entregue]
            linhas.append([quando, '' if m['is_lead'] else (m['autor'] or 'Vendedor'), TIPOS_MSG.get(m['tipo'], m['tipo']),
                           ia.mascarar_dados_pessoais(texto), 1 if transcricao else 0, 1 if m.get('status') == 'Erro' else 0])
        saida[conv['chat_id']] = linhas

    gravar_js_do_painel(MENSAGENS_JS_PATH, "// Gerado por 03_analisar_conversas.py — conversas com dados pessoais mascarados\n",
                        "window.MENSAGENS", saida)
    print(f"   [OK] Conversas para a ficha: {MENSAGENS_JS_PATH} ({os.path.getsize(MENSAGENS_JS_PATH) / 1e6:.1f} MB)")


AVALIACAO_ESTADO = "avaliacao_estado.json"            # 12 semanas congeladas da avaliação (spec 018, seção 4)
AVALIACAO_CONTESTACOES = "avaliacao_contestacoes.json"   # contestações (servidor.py grava; aqui só se lê)
VENDEDORES_NOMES = "vendedores_nomes.json"             # mapa de nomes entre sistemas (scripts/gerar_nomes_vendedores.py)
# Informativos da análise do jogo que entram na linha de cada pessoa (spec 10). Cordialidade e clareza saem das notas
# da IA ([cordialidade, proatividade, clareza]): só informação do gerente; proatividade sai da tela.
INFORMATIVOS_DO_JOGO = ("ritmo", "t1_p50", "t1_p90", "ate5", "ate15", "ate60", "comecou_vazia", "pegou_atrasado",
                        "so_registro", "objecoes", "dias_trabalhados", "dias_limpos", "dias_coringa", "dias_sem_mensagem")


def contexto_do_jogo(dashboard_data, modo=None):
    """O que o jogo e a avaliação leem do dados/: registros do time, configuração, estados, contestações e o mapa de
    nomes. Nada é gravado aqui."""
    pasta = os.path.join(BASE_DIR, "dados")
    ler = lambda nome, padrao=None: armazem.ler(os.path.join(pasta, nome), {} if padrao is None else padrao)
    arquivo = lambda nome, padrao=None: armazem.ler_arquivo(os.path.join(pasta, nome), padrao)
    usuarios = arquivo("painel_usuarios.json")   # só o vendedor ligado a cada login: quem joga
    logins = ({u["vendedor"] for u in usuarios.values() if isinstance(u, dict) and u.get("vendedor")}
              if isinstance(usuarios, dict) else None)
    meta = dashboard_data["meta"]
    return {
        "registros": {"retomadas": ler("retomadas.json"), "vendas": ler("vendas.json"), "ajustes": ler("ajustes_leads.json"),
                      "inativos": ler("vendedores_inativos.json"), "metas": ler("metas.json"),
                      "folgas": arquivo("folgas.json", {}), "logins": logins},
        "config": arquivo("gamificacao_config.json", {}),
        "referencia": {**meta, "modo": modo or "ligado", "instagram_medido": bool(meta.get("sellflux"))
                       and gamificacao.variavel("MRMOTOS_ZERNIO_RESPOSTAS") == "1"},
        # MRMOTOS_GAMIFICACAO_AGORA: só nos testes (relógio fixo na base sintética)
        "agora": gamificacao._dt(os.environ.get("MRMOTOS_GAMIFICACAO_AGORA")) or datetime.now(),
        "estado_jogo": arquivo("gamificacao_estado.json", {}),
        "estado_avaliacao": arquivo(AVALIACAO_ESTADO, {}),
        "contestacoes": arquivo(AVALIACAO_CONTESTACOES, {}),
        "mapa_nomes": arquivo(VENDEDORES_NOMES, None),
    }


def nomes_fortes(conversas, logins=()):
    """Os nomes que são do painel com certeza: o vendedor dos logins e os autores das conversas do ChatGuru. O autor
    das conversas do SellFlux (sf_) vem com outro nome: se for apelido no mapa de nomes, vale a pessoa do mapa."""
    nomes = set(logins or ())
    for conv in conversas:
        if not gamificacao._instagram(conv):
            nomes.update(m["autor"] for m in conv.get("mensagens") or []
                         if not m.get("is_lead") and m.get("tipo") != "template" and m.get("autor"))
    return nomes


def calcular_avaliacao(conversas, painel, classificacao_ia, ctx, transcricao=None):
    """Avaliação do atendimento (avaliacao.py) e jogo (gamificacao.py) numa conta só, sem ler nem gravar arquivo (o
    scripts/calibrar_gamificacao.py também usa). `painel`: as conversas do data.js (com venda_rm e roteiro); `ctx`: o
    de contexto_do_jogo. O jogo lê os itens da avaliação (gamificacao.calcular(..., itens=...)): uma regra só.

    Devolve {"jogo": (bloco, estado, em_risco) ou None se o jogo falhou, "erro_jogo", "bloco", "estado",
    "gravar_estado", "por_conversa": {chat_id: {"roteiro_por_vendedor", "venda_credito"}}, "eventos", "fontes",
    "vendas", "falhas"}. Jogo que falhou ou sem os eventos do jogo: nenhuma semana congela nesta rodada e
    "gravar_estado" vem False (semana fechada não muda mais: ficaria para sempre sem respostas, retomadas e esquecidos)."""
    registros, agora = ctx["registros"], ctx["agora"]
    cfg = gamificacao._config(ctx["config"])
    feriados = cfg["feriados"]
    fora = set(cfg.get("fora_do_jogo") or []) | set((registros.get("inativos") or {}).keys())
    contestacoes = avaliacao.validar_contestacoes(ctx.get("contestacoes"))
    aceitas = {k: c for k, c in contestacoes.items() if c["status"] == "aceita"}
    resultados = {c["id"]: c for c in painel}
    captura = {"eventos": []}

    def itens(ocorrencias):
        """Eventos do jogo (R2 e R4) para a avaliação e, com as contestações aceitas, os itens com estrela do jogo."""
        try:
            captura["eventos"] = avaliacao.eventos_do_jogo(ocorrencias, fora)
            captura["completos"] = True
            return avaliacao.itens_do_jogo(avaliacao.aplicar_contestacoes(captura["eventos"], aceitas))
        except Exception as e:   # o jogo segue com os próprios contadores (mesmas regras)
            captura["erro_itens"] = f"{type(e).__name__}: {e}"
            return None
    jogo, erro_jogo, aux = None, None, {}
    try:
        jogo = gamificacao.calcular(conversas, resultados, registros, ctx.get("estado_jogo") or {}, ctx["config"],
                                    ctx["referencia"], agora, itens=itens, contexto=aux)
    except Exception as e:
        erro_jogo = f"{type(e).__name__}: {e}"
    # Reaproveita o que o jogo já leu das mensagens (o 03 ficava ~10 s mais lento lendo tudo de novo)
    atividade = aux["atividade"] if "atividade" in aux else gamificacao.dias_trabalhados(conversas)
    prontas = aux["prontas"] if "prontas" in aux else gamificacao.mensagens_prontas(conversas)
    indice = avaliacao.indice_de_nomes(set(atividade) | set(registros.get("logins") or ()), ctx.get("mapa_nomes"),
                                       fortes=nomes_fortes(conversas, registros.get("logins")))

    meta = ctx["referencia"]
    ref = gamificacao._dt(meta.get("data_referencia_iso")) or agora
    base_wa = gamificacao._dt(meta.get("chatguru_ate")) or ref
    base_ig = gamificacao._dt(meta.get("sellflux_ate")) or ref
    escala = gamificacao.Escala(atividade, registros.get("folgas"), feriados, fora, ref.date())
    ajustes = registros.get("ajustes") or {}
    ias = classificacao_ia or {}
    eventos = list(captura["eventos"])
    por_conversa, fontes, falhas = {}, Counter(), 0
    conversas_por_id = {}
    for conv in conversas:
        cid = conv.get("chat_id")
        conversas_por_id[cid] = conv
        try:
            ajuste = ajustes.get(cid)
            base = base_ig if str(cid).startswith("sf_") else base_wa
            msgs = avaliacao._mensagens(conv, prontas, indice)   # lidas uma vez para a participação e o checklist
            if not any(m["time"] for m in msgs):
                continue   # sem ninguém do time na conversa: nada a avaliar
            part = avaliacao.participacao(conv, prontas, ajuste, escala.trabalhou, indice, ate=base, feriados=feriados,
                                          msgs=msgs)
            res = resultados.get(cid) or {}
            ia = ias.get(cid) or {}
            # O roteiro da conversa (IA "sim"/"nao" ou data.js 1/0) e, nas classificações novas, o da IA por vendedor
            cls = {**res, **({"roteiro_por_vendedor": ia["roteiro_por_vendedor"]} if ia.get("roteiro_por_vendedor") else {})}
            rpv = avaliacao.roteiro_por_vendedor(conv, cls, part, prontas, ajuste, escala.trabalhou, indice, base, feriados,
                                                 transcricao, msgs=msgs)
            fontes[rpv.get("_fonte")] += 1
            # No data.js, só "sim" e "nao" de cada pessoa (passo que falta = não se aplica): metade do tamanho
            pessoas = {v: {i: x for i, x in itens_v.items() if x != "nao_se_aplica"}
                       for v, itens_v in rpv.items() if not v.startswith("_")}
            if pessoas:
                por_conversa.setdefault(cid, {})["roteiro_por_vendedor"] = {**pessoas, "_fonte": rpv["_fonte"]}
            eventos += avaliacao.eventos_roteiro(cid, rpv, part, fora, roteiro_conversa=res.get("roteiro"),
                                                 quando_conversa=max(m["t"] for m in msgs if m["time"]))
        except Exception:
            falhas += 1   # uma conversa estranha não derruba a avaliação inteira
    # Venda do painel só com a conversa ainda na base (a de um titular excluído fica em vendas.json, mas sai daqui)
    vendas_painel = {cid: x for cid, x in (registros.get("vendas") or {}).items() if cid in resultados}
    credito = avaliacao.credito_vendas(resultados, vendas_painel, conversas_por_id, indice, prontas)
    for cid, c in credito.items():
        if cid in resultados:
            por_conversa.setdefault(cid, {})["venda_credito"] = {"fechou": c["fechou"], "assistencias": c["assistencias"],
                                                                 "conferir": c["conferir"]}
    eventos += avaliacao.eventos_vendas(credito, fora)

    semana_atual = gamificacao.semana_de(ref)
    semanas = [semana_atual - timedelta(days=7 * k) for k in range(avaliacao.SEMANAS)]
    extras, extras_time, membros = {}, {}, set()
    if jogo:
        bloco_jogo = jogo[0]
        membros = set(bloco_jogo.get("analise") or {})
        for v, analise in (bloco_jogo.get("analise") or {}).items():
            for linha in analise.get("semanas") or []:
                notas = linha.get("notas") or [None, None, None]
                extras[(v, linha["inicio"])] = {**{k: linha.get(k) for k in INFORMATIVOS_DO_JOGO},
                                                "cordialidade": notas[0], "clareza": notas[2]}
        for linha in bloco_jogo.get("analise_time") or []:
            extras_time[linha["inicio"]] = {"no_prazo": linha["no_prazo"], "sem_resposta_1dia": linha["sem_resposta_1dia"],
                                            "fila_noite": linha["fila_noite"], "t1_p50": linha["t1_p50"]}
    # Sem o jogo ou sem os eventos dele, nada congela (a semana seria guardada sem respostas, retomadas e esquecidos)
    jogo_completo = jogo is not None and not erro_jogo and captura.get("completos", False)
    fechar = [s for s in semanas if gamificacao.semana_fechavel(s, ref, agora)] if jogo_completo else []
    # LGPD: conversa excluída a pedido do titular sai também da memória congelada
    congelado = avaliacao.esquecer_conversas(ctx.get("estado_avaliacao") or {}, conversas_por_id)
    estado = avaliacao.congelar(congelado, eventos, fechar, agora, contestacoes,
                                extras=extras, extras_time=extras_time)
    lista = {s.isoformat() for s in semanas}
    pessoas = (membros | {e["vendedor"] for e in eventos if e.get("individual") and e.get("vendedor") and e["semana"] in lista}
               | {v for s, reg in estado["semanas"].items() if s in lista for v in reg.get("vendedores") or {}})
    pessoas -= fora | set(avaliacao.SEM_PESSOA)
    faixas = {**avaliacao.FAIXAS, **{k: v for k, v in cfg["faixas"].items() if k in ("resposta", "retomada", "atendimento")}}
    bloco = avaliacao.montar_bloco(estado, eventos, semanas, agora, contestacoes, pessoas, extras, extras_time,
                                   avaliacao.nomes_sem_dono(credito), faixas)
    vendas = Counter()
    for c in credito.values():
        vendas["fechou" if c["fechou"] else "sem_dono"] += 1
        vendas["assistencias"] += len(c["assistencias"])
        vendas["conferir"] += bool(c["conferir"])
    return {"jogo": jogo, "erro_jogo": erro_jogo or captura.get("erro_itens") or (None if jogo_completo else
                                                                                   "o jogo não devolveu os eventos"),
            "bloco": bloco, "estado": estado, "gravar_estado": jogo_completo, "por_conversa": por_conversa, "eventos": len(eventos), "fontes": dict(fontes), "vendas": dict(vendas),
            "falhas": falhas}


def gerar_avaliacao(dashboard_data, conversas, classificacao_ia=None):
    """Avaliação do atendimento (spec 018), SEMPRE, com ou sem a chave do jogo: calcula com o avaliacao.py, grava
    dados/avaliacao_estado.json (troca atômica), põe o bloco `avaliacao` no data.js (eventos só das 2 últimas semanas)
    e, em cada conversa, `roteiro_por_vendedor` e `venda_credito`. O servidor filtra o bloco para a carteira. Devolve a
    conta (o gerar_gamificacao reaproveita o jogo calculado aqui) ou None. Falha aqui não derruba o painel."""
    inicio = time.time()
    try:
        ctx = contexto_do_jogo(dashboard_data, gamificacao.modo_da_chave())
        ia = modulo_ia()

        def transcricao(link):
            return ia.TRANSCRICOES.get(ia.chave_audio(link))
        calculo = calcular_avaliacao(conversas, dashboard_data["conversas"], classificacao_ia, ctx, transcricao)
        if calculo["gravar_estado"]:
            armazem.gravar_arquivo(os.path.join(BASE_DIR, "dados", AVALIACAO_ESTADO), calculo["estado"])
        dashboard_data["avaliacao"] = calculo["bloco"]
        for c in dashboard_data["conversas"]:
            c.update(calculo["por_conversa"].get(c["id"]) or {})
        f, v = calculo["fontes"], calculo["vendas"]
        print(f"   [OK] Avaliação do atendimento: {len(calculo['bloco']['vendedores'])} pessoa(s), {calculo['eventos']:,} eventos;"
              f" checklist por vendedor em {sum(1 for x in calculo['por_conversa'].values() if 'roteiro_por_vendedor' in x):,}"
              f" conversa(s) (IA {f.get('ia', 0)}, um vendedor só {f.get('unico', 0)}, regra {f.get('regra', 0)});"
              f" vendas: {v.get('fechou', 0)} com quem fechou, {v.get('assistencias', 0)} assistência(s),"
              f" {v.get('conferir', 0)} a conferir, {v.get('sem_dono', 0)} sem dono ({time.time() - inicio:.1f} s)")
        if calculo["falhas"]:
            print(f"   ⚠️  Avaliação: {calculo['falhas']} conversa(s) puladas por erro.")
        if calculo["erro_jogo"]:
            print(f"   ⚠️  Avaliação sem os itens do jogo ({calculo['erro_jogo']}).")
        if not calculo["gravar_estado"]:
            print("   ⚠️  Avaliação: nenhuma semana fechada nesta rodada e o estado não foi regravado (sem os eventos do"
                  " jogo); fecha na próxima rodada boa.")
        return calculo
    except Exception as e:
        print(f"   ⚠️  Avaliação do atendimento não calculada ({type(e).__name__}: {e}).")
        return None


def gerar_gamificacao(dashboard_data, conversas, calculo=None):
    """Jogo do atendimento (gamificacao.py), só com a chave MRMOTOS_GAMIFICACAO: grava o estado. Ligada: o bloco vai no
    data.js e a conversa em risco ganha `em_risco`. Sombra: o bloco vai só para dados/gamificacao_sombra.json, fora do
    painel (o data.js de um servidor ainda sem o filtro de carteira o levaria a qualquer login). Usa o jogo já
    calculado pela avaliação (`calculo`, com os itens dela); sem ele, calcula sozinho. Falha aqui não derruba o
    painel, como o contexto do estoque."""
    modo = gamificacao.modo_da_chave()
    if not modo:
        return
    try:
        pasta = os.path.join(BASE_DIR, "dados")
        estado_path = os.path.join(pasta, "gamificacao_estado.json")
        if calculo and calculo.get("jogo"):
            bloco, estado, em_risco = calculo["jogo"]
            bloco["modo"] = modo
        else:
            ctx = contexto_do_jogo(dashboard_data, modo)
            bloco, estado, em_risco = gamificacao.calcular(
                conversas, {c["id"]: c for c in dashboard_data["conversas"]}, ctx["registros"], ctx["estado_jogo"],
                ctx["config"], ctx["referencia"], ctx["agora"])
        armazem.gravar_arquivo(estado_path, estado)
        if modo == "sombra":
            armazem.gravar_arquivo(os.path.join(pasta, "gamificacao_sombra.json"), {**bloco, "em_risco": em_risco})
        else:
            dashboard_data["gamificacao"] = bloco
            for c in dashboard_data["conversas"]:
                if c["id"] in em_risco:
                    c["em_risco"] = em_risco[c["id"]]
        print(f"   [OK] Jogo do atendimento ({modo}): {len(bloco['vendedores'])} jogando, {len(em_risco)} cliente(s) em risco")
    except Exception as e:
        print(f"   ⚠️  Jogo do atendimento não calculado ({type(e).__name__}: {e}).")


def contexto_da_inteligencia(dashboard_data):
    """O que a inteligência comercial lê do dados/ (nada é gravado aqui). Arquivo ilegível vale como vazio, exceto
    os registros do time, que passam pelo armazém como no resto do 03."""
    pasta = os.path.join(BASE_DIR, "dados")

    def arquivo(nome, padrao):
        try:
            dados = armazem.ler_arquivo(os.path.join(pasta, nome), padrao)
        except (OSError, ValueError):
            return padrao
        return dados if isinstance(dados, type(padrao)) else padrao
    ler = lambda nome: armazem.ler(os.path.join(pasta, nome), {})

    def linhas_jsonl(nome):
        """Registro de uma linha por evento (o servidor só acrescenta): linha ilegível fica de fora."""
        linhas = []
        try:
            with open(os.path.join(pasta, nome), encoding="utf-8") as f:
                for texto in f:
                    try:
                        linhas.append(json.loads(texto))
                    except ValueError:
                        continue
        except OSError:
            pass
        return linhas
    config = arquivo("operacao_config.json", {})
    orcamento = config.get("orcamento_ia_mes_brl", inteligencia.ORCAMENTO_IA_PADRAO_BRL)   # 0 ou null: sem orçamento
    vendas_loja = [v.get("data") for v in (vendas_rm.ler_arquivo() or {}).get("vendas") or []
                   if isinstance(v, dict) and v.get("data")]
    jornal, _ignoradas = historico_ia._jornal(*historico_ia._assinatura(os.path.join(pasta, "uso_tokens.jsonl")))
    cadencia = arquivo("cadencia_retomada.json", {})
    return {
        "registros": {"vendas": ler("vendas.json"), "retomadas": ler("retomadas.json"), "ajustes": ler("ajustes_leads.json"),
                      "copias": inteligencia.copias_por_conversa(linhas_jsonl(inteligencia.ARQUIVO_COPIAS)),
                      "estado": arquivo(inteligencia.ARQUIVO_ESTADO, {}),
                      "orcamento": orcamento, "vendas_loja": vendas_loja,
                      "inicio_vendas": min(vendas_loja) if vendas_loja else None,
                      "referencia_resposta": (cadencia.get("total") or {}).get("taxa")},
        "custos": [(r["em"], custos_ia.estimar(r)) for r in jornal],
        "feriados": tuple(gamificacao._config(arquivo("gamificacao_config.json", {})).get("feriados") or ()),
        # MRMOTOS_GAMIFICACAO_AGORA: só nos testes (relógio fixo na base sintética), como no jogo
        "agora": gamificacao._dt(os.environ.get("MRMOTOS_GAMIFICACAO_AGORA")) or datetime.now(),
    }


def gerar_inteligencia(dashboard_data, conversas):
    """Inteligência comercial (inteligencia.py, spec 019 frente G), sem IA paga: bloco `inteligencia` no data.js, que
    o servidor entrega inteiro só ao gerente (inteligencia.bloco_da_carteira para os outros logins). Grava só a foto
    das 8h (dados/inteligencia_estado.json, uma vez por dia). Chave MRMOTOS_INTELIGENCIA: sombra = o bloco vai só para
    dados/inteligencia_sombra.json (servidor ainda sem o filtro por papel); 0 = desligada. Falha aqui não derruba o
    painel."""
    modo = inteligencia.modo(gamificacao.variavel(inteligencia.CHAVE))
    if not modo:
        return
    inicio = time.time()
    try:
        ctx = contexto_da_inteligencia(dashboard_data)
        bloco, estado = inteligencia.montar_bloco(
            dashboard_data["conversas"], conversas, ctx["registros"], dashboard_data.get("estoque"), ctx["custos"],
            ctx["agora"], meta=dashboard_data.get("meta"), feriados=ctx["feriados"],
            categoria_de=lambda nome: classify_category([{"modelo": nome}]))
        if estado is not None:
            armazem.gravar_arquivo(os.path.join(BASE_DIR, "dados", inteligencia.ARQUIVO_ESTADO), estado)
        if modo == "sombra":
            armazem.gravar_arquivo(os.path.join(BASE_DIR, "dados", inteligencia.ARQUIVO_SOMBRA), bloco)
        else:
            dashboard_data["inteligencia"] = bloco
        r, c = bloco["resumo_8h"], bloco["custo_ia"]
        print(f"   [OK] Inteligência comercial{' (sombra)' if modo == 'sombra' else ''}:"
              f" {bloco['primeira_resposta']['total']['leads']:,} leads na curva da 1ª"
              f" resposta; {bloco['perdas']['total']} perda(s) registrada(s), {len(bloco['perdas']['voltas'])} volta(s)"
              f" hoje; {bloco['mensagem_sugerida']['copias']} mensagem(ns) copiada(s); foto das 8h "
              f"{'de ' + r['em'][11:] if r['em'] else 'ainda não tirada'}"
              f"{' (nova)' if estado is not None else ''}; IA no mês R$ {c['brl_max']:.2f}"
              f"{' — ORÇAMENTO ' + ('PASSOU' if c['aviso'] == 'passou' else 'VAI PASSAR') if c['aviso'] else ''}"
              f" ({time.time() - inicio:.1f} s)")
    except Exception as e:
        print(f"   ⚠️  Inteligência comercial não calculada ({type(e).__name__}: {e}).")


# ──────────────────────────────────────────────
# PROCESSAMENTO PRINCIPAL
# ──────────────────────────────────────────────

def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')   # console/arquivo do Windows em cp1252
    
    print("=" * 60)
    print("FASE 2: ANALISE INTELIGENTE DAS CONVERSAS")
    print("=" * 60)
    
    # 1. Carregar dados pré-processados
    print(f"\n[>] Carregando: {INPUT_PATH}")
    data = armazem.ler_rodada(INPUT_PATH, None)
    if data is None:
        raise FileNotFoundError(INPUT_PATH)   # como o open() de antes: sem o 01, não há o que analisar

    conversas = data['conversas']
    print(f"   [OK] {len(conversas):,} conversas carregadas")
    # Vendas do RevendaMais ligadas às conversas, antes da análise: venda_rm na conversa vale para a revisão
    compras, vendas_ligadas = compras_revendamais(conversas)
    for conv in conversas:
        if conv['chat_id'] in vendas_ligadas:
            conv['venda_rm'] = vendas_ligadas[conv['chat_id']]

    classificacao_ia = carregar_classificacao_ia()
    cache_ia = operacao_local.ler(IA_PATH)
    total_ia = sum(1 for c in conversas if c['chat_id'] in classificacao_ia)
    print(f"   [OK] {total_ia:,} com classificação por IA; {len(conversas) - total_ia:,} usarão as regras")
    # Revisão da classificação (revisao_classificacao.py), antes de contar: sem dados/revisao_classificacao.json, as
    # regras dos fatos e a venda registrada valem do mesmo jeito
    contexto_revisao = {
        'vendas': revisao_classificacao.ler_vendas(os.path.join(BASE_DIR, "dados", "vendas.json"), armazem.ler),
        'revisoes': revisao_classificacao.carregar_revisoes(os.path.join(BASE_DIR, "dados", revisao_classificacao.ARQUIVO)),
        'texto_audio': lambda m: modulo_ia().TRANSCRICOES.get(modulo_ia().chave_audio(m.get('link'))),
        'mascarar': mascarar_texto_livre,
    }
    revisadas = Counter()

    # 2. Analisar cada conversa
    print(f"\n[>] Analisando conversas...")
    
    resultados = []
    
    # Contadores para estatísticas
    funnel_counter = Counter()
    bottleneck_counter = Counter()
    channel_counter = Counter()
    urgency_counter = Counter()
    sentiment_counter = Counter()
    category_counter = Counter()
    brand_counter = Counter()
    financing_counter = Counter()
    seller_stats = defaultdict(lambda: {
        'total_chats': 0,
        'scores': [],
        'tempos_resposta': [],
        'funil': Counter(),
        'conversoes': 0,
    })
    hourly_counter = Counter()
    weekday_counter = Counter()
    
    for i, conv in enumerate(conversas):
        if (i + 1) % 500 == 0:
            print(f"   ... {i+1:,}/{len(conversas):,} processadas")
        
        # Classificações
        funnel = classify_funnel_stage(conv)
        bottleneck = classify_bottleneck(conv, funnel)
        quality = evaluate_quality(conv)
        channel = classify_channel(conv)
        financing = analyze_financing(conv)
        urgency = classify_urgency(conv)
        sentiment = analyze_sentiment(conv)
        interest = extract_main_interest(conv)
        first_contact = extract_first_contact_hour(conv)

        ia = classificacao_ia.get(conv['chat_id'])
        validade = operacao_local.validade_ia(conv, cache_ia.get(conv['chat_id']) if ia else None, modulo_ia())
        papeis = operacao_local.papeis_atendimento(conv)
        if ia:
            funnel, bottleneck, quality, financing, urgency, sentiment, interest = aplicar_ia(
                ia, funnel, bottleneck, quality, financing, urgency, sentiment, interest)
            summary = sem_placa(ia['resumo'])
        else:
            summary = generate_summary(conv, funnel, bottleneck, interest, financing)
        funnel, bottleneck, financing, revisao = revisao_classificacao.revisar_analise(
            conv, funnel, bottleneck, financing, GARGALO_DESCRICOES, **contexto_revisao)
        revisadas[revisao['fonte'] if revisao else None] += 1

        # Contabilizar
        funnel_counter[funnel] += 1
        bottleneck_counter[bottleneck['codigo']] += 1
        channel_counter[channel] += 1
        urgency_counter[urgency] += 1
        sentiment_counter[sentiment] += 1
        
        if interest.get('categoria'):
            category_counter[interest['categoria']] += 1
        if interest.get('marca'):
            brand_counter[interest['marca']] += 1
        
        financing_counter[financing['forma_pagamento']] += 1
        
        if first_contact:
            hourly_counter[first_contact['hora']] += 1
            weekday_counter[first_contact['dia_semana_num']] += 1
        
        # Stats por vendedor
        t1 = conv['metricas'].get('tempo_primeira_resposta_min')
        primeiro_vendedor = papeis['primeiro_responsavel']
        if primeiro_vendedor and t1 is not None and t1 >= 0:
            seller_stats[primeiro_vendedor]['tempos_resposta'].append(t1)
        for vendedor in [papeis['responsavel_inferido']]:
            if vendedor == 'Sem vendedor':
                continue
            seller_stats[vendedor]['total_chats'] += 1
            if quality['score_geral'] > 0:
                seller_stats[vendedor]['scores'].append(quality['score_geral'])
            seller_stats[vendedor]['funil'][funnel] += 1
            if funnel in ('proposta', 'negociacao', 'fechamento'):
                seller_stats[vendedor]['conversoes'] += 1
        
        # Montar resultado
        resultado = {
            'validade_ia': validade,
            **papeis,
            'chat_id': conv['chat_id'],
            'chat_name': conv['chat_name'],
            'phone': conv['phone'],
            'perfil_lead': {
                'nome': conv.get('tags', {}).get('nome_limpo', conv['chat_name']),
                'telefone': conv['phone'],
                'localizacoes': conv.get('extracao', {}).get('localizacoes', []),
                'urgencia': urgency,
            },
            'interesse': interest,
            'estagio_funil': funnel,
            'gargalo': bottleneck,
            'qualidade_atendimento': quality,
            'canal_origem': channel,
            'financiamento': financing,
            'sentimento': sentiment,
            'vendedores': conv.get('vendedores', []),
            'metricas': conv.get('metricas', {}),
            'primeiro_contato': first_contact,
            'resumo': summary,
            'fonte_classificacao': 'ia' if ia else 'regras',
            **({'revisao': revisao} if revisao else {}),   # {fonte, campos: valor original, motivo}
            'ia': {
                'tipo_negocio': ia['tipo_negocio'],
                'cidade_lead': ia.get('cidade_lead'),
                'prioridade_retomada': ia['prioridade_retomada'],
                'proximo_passo': sem_placa(ia['proximo_passo']),
                'comentario_atendimento': sem_placa(ia['comentario_atendimento']),
                **campos_v3(ia),
            } if ia else None,
        }
        
        resultados.append(resultado)
    
    print(f"   [OK] {len(resultados):,} conversas analisadas")
    print(f"   [OK] Revisão da classificação: {len(resultados) - revisadas[None]:,} corrigida(s) "
          f"(regra {revisadas['regra']}, revisor {revisadas['revisor']}, venda {revisadas['venda']}; "
          f"{len(contexto_revisao['revisoes']):,} veredito(s) no arquivo)")
    
    # 3. Consolidar estatísticas de vendedores
    seller_summary = {}
    for vendedor, stats in seller_stats.items():
        seller_summary[vendedor] = {
            'total_chats': stats['total_chats'],
            'score_medio': round(sum(stats['scores']) / len(stats['scores']), 1) if stats['scores'] else 0,
            'tempo_medio_primeira_resposta_min': round(sum(stats['tempos_resposta']) / len(stats['tempos_resposta']), 1) if stats['tempos_resposta'] else None,
            'tempo_mediano_primeira_resposta_min': round(sorted(stats['tempos_resposta'])[len(stats['tempos_resposta'])//2], 1) if stats['tempos_resposta'] else None,
            'funil': dict(stats['funil']),
            'conversoes_avancadas': stats['conversoes'],
            'taxa_avanco': round(stats['conversoes'] / stats['total_chats'] * 100, 1) if stats['total_chats'] > 0 else 0,
        }
    
    # 4. Montar output final
    dias_semana_map = {0: 'Segunda', 1: 'Terça', 2: 'Quarta', 3: 'Quinta', 4: 'Sexta', 5: 'Sábado', 6: 'Domingo'}
    
    datas_iso = sorted(r['metricas'].get('primeira_mensagem_iso') for r in resultados if r['metricas'].get('primeira_mensagem_iso'))
    def _br(iso):
        return datetime.strptime(iso[:10], '%Y-%m-%d').strftime('%d/%m/%Y') if iso else None
    data_inicio, data_fim = (_br(datas_iso[0]), _br(datas_iso[-1])) if datas_iso else (None, None)
    ultima_atividade_iso = max((r['metricas'].get('ultima_mensagem_iso') or '' for r in resultados), default='') or None
    # Spec 010: com as conversas do SellFlux (sf_) chegando a cada 10 min, a idade da base do ChatGuru (que depende de
    # exportação manual) é medida só nas conversas dele; o painel avisa "exporte o ChatGuru" por ela
    chatguru_ate_iso = max((r['metricas'].get('ultima_mensagem_iso') or '' for r in resultados
                            if not str(r['chat_id']).startswith('sf_')), default='') or None
    # Cada origem tem o seu "até": o do SellFlux é a última mensagem das conversas sf_. A tela cobre das visões "do dia"
    # o intervalo entre data_referencia_iso e ultima_atividade_iso (intervaloDoDia, sandbox_painel/operacao.js) e mede a
    # idade da base de cada conversa pelo "até" da origem dela (referenciaDaConversa)
    sellflux_ate_iso = max((r['metricas'].get('ultima_mensagem_iso') or '' for r in resultados
                            if str(r['chat_id']).startswith('sf_')), default='') or None
    # O dia de referência da tela (fila do dia, funil do dia, período) segue a última exportação do ChatGuru enquanto
    # ela estiver ligada: as conversas do SellFlux são de agora e puxavam o "hoje" para um dia sem nada do WhatsApp
    # (01/11/2026: a fila do dia ficou só com o Instagram). Com o ChatGuru desligado, vale a última atividade.
    chatguru_ligado = os.environ.get('MRMOTOS_CHATGURU_CSV', '').strip() != '0'
    referencia_iso = (chatguru_ate_iso if chatguru_ligado and chatguru_ate_iso else ultima_atividade_iso)

    loc_counter = Counter()
    for r in resultados:
        loc = ', '.join(r['perfil_lead']['localizacoes']) if r['perfil_lead']['localizacoes'] else 'Não identificada'
        loc_counter[loc] += 1
    
    output = {
        'meta': {
            'processado_em': datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
            'total_conversas': len(resultados),
            'periodo': f"{data_inicio} a {data_fim}" if data_inicio else '—',
            'data_inicio': data_inicio,
            'data_fim': data_fim,
            'data_referencia_iso': referencia_iso,
            'ultima_atividade_iso': ultima_atividade_iso,
            'classificadas_por_ia': sum(1 for r in resultados if r['fonte_classificacao'] == 'ia'),
            'analises_desatualizadas': sum(r['validade_ia']['estado'] == 'desatualizada' for r in resultados),
            'arquivo_origem': data.get('meta', {}).get('arquivo_origem', 'ChatGuru - Conversas 22-09-2026.csv'),
            'chatguru_ate': chatguru_ate_iso,
            'sellflux_ate': sellflux_ate_iso,
            # MRMOTOS_CHATGURU_CSV=0 (o atualizar.py repassa resolvido): exportações do ChatGuru desligadas, sem o aviso de exportar
            'chatguru_csv': os.environ.get('MRMOTOS_CHATGURU_CSV', '').strip() != '0',
            **({'sellflux': sf} if (sf := status_sellflux()) else {}),
        },
        'estatisticas_gerais': {
            'funil': dict(funnel_counter.most_common()),
            'gargalos': dict(bottleneck_counter.most_common()),
            'canais': dict(channel_counter.most_common()),
            'urgencia': dict(urgency_counter.most_common()),
            'sentimento': dict(sentiment_counter.most_common()),
            'categorias_moto': dict(category_counter.most_common()),
            'marcas': dict(brand_counter.most_common()),
            'forma_pagamento': dict(financing_counter.most_common()),
            'leads_por_hora': {str(h): hourly_counter.get(h, 0) for h in range(24)},
            'leads_por_dia_semana': {dias_semana_map.get(d, str(d)): weekday_counter.get(d, 0) for d in range(7)},
            'localizacoes': dict(loc_counter.most_common(15)),
        },
        'vendedores': seller_summary,
        'conversas': resultados,
    }
    
    # 5. Salvar JSON completo
    print(f"\n[>] Salvando analise completa: {OUTPUT_PATH}")
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    armazem.acertar_rodada(OUTPUT_PATH, output)   # no banco, só as conversas cuja análise mudou (etapa 7b)

    file_size_mb = os.path.getsize(OUTPUT_PATH) / (1024 * 1024)
    print(f"   [OK] Arquivo salvo ({file_size_mb:.1f} MB)")
    
    # 6. Gerar data.js para o dashboard (versão compacta sem textos completos)
    print(f"\n[>] Gerando dados para dashboard: {DASHBOARD_DATA_PATH}")
    
    sinais = {c['chat_id']: sinais_de_follow_up(c['mensagens']) for c in conversas}
    atividade = {c['chat_id']: operacao_local.atividade_do_time(c) for c in conversas}
    modelo_de = {r['chat_id']: r['interesse'].get('modelo') for r in resultados}
    nome_de = {r['chat_id']: r['perfil_lead']['nome'] for r in resultados}
    templates_retomada = ranking_templates(
        (texto, resp, nome_de.get(cid), modelo_de.get(cid)) for cid, sin in sinais.items() for texto, resp in sin.pop('_retomadas'))

    dashboard_conversas = []
    for r in resultados:
        dashboard_conversas.append({
            **({'compra_rm': compras[r['chat_id']]} if r['chat_id'] in compras else {}),
            **({'venda_rm': vendas_ligadas[r['chat_id']]} if r['chat_id'] in vendas_ligadas else {}),
            'validade_ia': r['validade_ia'],
            **{k: r[k] for k in ('primeiro_responsavel', 'responsavel_inferido', 'historico_responsaveis')},
            # por dia e por pessoa da equipe, pela data da mensagem (placar do Atendimento, botão "Hoje")
            'atividade_time': atividade.get(r['chat_id'], []),
            **sinais.get(r['chat_id'], {}),
            'id': r['chat_id'],
            'nome': r['perfil_lead']['nome'],
            'telefone': r['phone'],
            'whatsapp': re.sub(r'\D', '', r['phone'] or ''),
            'localizacao': ', '.join(r['perfil_lead']['localizacoes']) if r['perfil_lead']['localizacoes'] else 'Não identificada',
            'urgencia': r['perfil_lead']['urgencia'],
            'marca': r['interesse'].get('marca') or 'N/I',
            'modelo': r['interesse'].get('modelo') or 'N/I',
            'ano': r['interesse'].get('ano') or 'N/I',
            'categoria': r['interesse'].get('categoria') or 'N/I',
            'funil': r['estagio_funil'],
            'gargalo_cod': r['gargalo']['codigo'],
            'gargalo_desc': r['gargalo']['descricao'],
            'score_geral': r['qualidade_atendimento']['score_geral'],
            'score_tempo': r['qualidade_atendimento']['tempo_resposta'],
            'score_cordialidade': r['qualidade_atendimento']['cordialidade'],
            'score_proatividade': r['qualidade_atendimento']['proatividade'],
            'score_clareza': r['qualidade_atendimento']['clareza'],
            'canal': r['canal_origem'],
            'forma_pagto': r['financiamento']['forma_pagamento'],
            'fin_tentou': r['financiamento']['tentou_financiamento'],
            'fin_aprovado': r['financiamento']['aprovado'],
            'sentimento': r['sentimento'],
            'vendedores': vendedores_reais(r),
            'vendedor_principal': r['responsavel_inferido'],
            'tempo_1a_resposta': r['metricas'].get('tempo_primeira_resposta_min'),
            'tempo_1a_resposta_util': r['metricas'].get('tempo_primeira_resposta_util_min'),
            'total_msgs': r['metricas'].get('total_mensagens', 0),
            'msgs_lead': r['metricas'].get('mensagens_lead', 0),
            'msgs_vendedor': r['metricas'].get('mensagens_vendedor', 0),
            'enviou_midia': r['metricas'].get('vendedor_enviou_midia', False),
            'primeira_msg': r['metricas'].get('primeira_mensagem'),
            'ultima_msg': r['metricas'].get('ultima_mensagem'),
            'primeira_msg_iso': r['metricas'].get('primeira_mensagem_iso'),
            'ultima_msg_iso': r['metricas'].get('ultima_mensagem_iso'),
            'ultimo_autor': r['metricas'].get('ultimo_autor'),
            'duracao_dias': r['metricas'].get('duracao_dias', 0),
            'hora_contato': r['primeiro_contato']['hora'] if r['primeiro_contato'] else None,
            'dia_semana': r['primeiro_contato']['dia_semana_num'] if r['primeiro_contato'] else None,
            'resumo': r['resumo'],
            'fonte': r['fonte_classificacao'],
            **({'revisao': r['revisao']} if r.get('revisao') else {}),   # a ficha mostra o valor original da IA
            'tipo_negocio': (r['ia'] or {}).get('tipo_negocio'),
            'cidade_lead': (r['ia'] or {}).get('cidade_lead'),
            'prioridade': (r['ia'] or {}).get('prioridade_retomada'),
            'proximo_passo': (r['ia'] or {}).get('proximo_passo'),
            'comentario_atendimento': (r['ia'] or {}).get('comentario_atendimento'),
            # v3: só presentes quando a IA já reclassificou a conversa
            **{k: v for k, v in (r['ia'] or {}).items() if k in ('criterios', 'moto_cliente', 'roteiro', 'financeira', 'objecao',
                                                                'objecao_ok', 'resposta_objecao', 'evidencia', 'mensagem')},
        })
    
    estoque = carregar_estoque()
    dashboard_data = {
        'meta': output['meta'],
        # estatísticas agregadas ficam só em analise_completa.json: o painel recalcula tudo com os filtros
        # (exceção: o ranking de templates de retomada, calculado sobre a base toda)
        'templates_retomada': templates_retomada,
        # estoque do site (00b_estoque.py): o painel cruza com os leads
        'estoque': estoque,
        'conversas': dashboard_conversas,
    }
    # Avaliação do atendimento sempre (depois da venda_rm e da revisão); o jogo, só com a chave, reaproveita a conta
    calculo_avaliacao = gerar_avaliacao(dashboard_data, conversas, classificacao_ia)
    gerar_gamificacao(dashboard_data, conversas, calculo_avaliacao)   # só com a chave MRMOTOS_GAMIFICACAO
    gerar_inteligencia(dashboard_data, conversas)   # depois da venda_rm e da avaliação; o servidor filtra por papel

    gravar_js_do_painel(DASHBOARD_DATA_PATH, "// Dados gerados automaticamente - " + datetime.now().strftime("%d/%m/%Y %H:%M:%S") + "\n",
                        "const DASHBOARD_DATA", dashboard_data)
    
    file_size_mb2 = os.path.getsize(DASHBOARD_DATA_PATH) / (1024 * 1024)
    print(f"   [OK] Arquivo salvo ({file_size_mb2:.1f} MB)")

    gerar_mensagens_js(conversas)

    if estoque:
        try:   # arquivo de apoio: falha aqui não pode derrubar o painel
            print(f"   [OK] Contexto de estoque para IA: {gravar_contexto_estoque(estoque, resultados)}")
        except Exception as e:
            print(f"   ⚠️  Contexto de estoque não gravado ({e}).")

    # 7. Resumo Final
    print(f"\n{'=' * 60}")
    print("RESUMO DA ANALISE")
    print(f"{'=' * 60}")
    
    print("\n--- FUNIL DE VENDAS ---")
    for stage, count in funnel_counter.most_common():
        pct = count / len(resultados) * 100
        bar = '#' * int(pct / 2)
        print(f"  {stage:20s}: {count:5d} ({pct:5.1f}%) {bar}")
    
    print("\n--- TOP 10 GARGALOS ---")
    for code, count in bottleneck_counter.most_common(10):
        pct = count / len(resultados) * 100
        print(f"  {code:25s}: {count:5d} ({pct:5.1f}%)")
    
    print("\n--- CANAIS DE ORIGEM ---")
    for channel, count in channel_counter.most_common():
        pct = count / len(resultados) * 100
        print(f"  {channel:20s}: {count:5d} ({pct:5.1f}%)")
    
    print("\n--- MARCAS MAIS PROCURADAS ---")
    for brand, count in brand_counter.most_common(10):
        print(f"  {brand:20s}: {count:5d}")
    
    print("\n--- VENDEDORES (Score medio) ---")
    for vendedor, stats in sorted(seller_summary.items(), key=lambda x: x[1]['score_medio'], reverse=True):
        print(f"  {vendedor:45s}: Score {stats['score_medio']:4.1f} | {stats['total_chats']:4d} chats | T1R: {stats['tempo_medio_primeira_resposta_min'] or 'N/A'} min | Avanco: {stats['taxa_avanco']:.1f}%")
    
    print(f"\n{'=' * 60}")
    print("FASE 2 CONCLUIDA COM SUCESSO!")
    print(f"{'=' * 60}")


if __name__ == '__main__':
    main()
