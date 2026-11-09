# -*- coding: utf-8 -*-
"""
01_preprocessar.py — Fase 1: Pré-Processamento do CSV ChatGuru
Lê as exportações do ChatGuru, agrupa mensagens por conversa (Chat_ID),
reconstrói a cronologia e exporta JSON estruturado para análise.

Pastas:
    raw/              caixa de entrada — coloque aqui as novas exportações do ChatGuru
    csv_processados/  histórico das exportações já incorporadas

Cada execução junta histórico + caixa de entrada, descarta mensagens já registradas
(as exportações se sobrepõem) e, ao final, move os arquivos de raw/ para csv_processados/.
"""

import codecs
import csv
import glob
import gzip
import json
import re
import os
import shutil
import sys
import unicodedata
from datetime import datetime, timedelta
from collections import Counter, defaultdict

# ──────────────────────────────────────────────
# CONFIGURAÇÃO
# ──────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
import armazem  # noqa: E402  (conversas processadas também no dados/painel.db, spec 016 etapa 7b)
import gamificacao  # noqa: E402  (horário da loja: o mesmo do jogo, da avaliação e da tela, spec 019)
RAW_DIR = os.path.join(BASE_DIR, "raw")
PROCESSADOS_DIR = os.path.join(BASE_DIR, "csv_processados")
OUTPUT_PATH = os.path.join(BASE_DIR, "dados", "conversas_processadas.json")
INGESTAO_PATH = os.path.join(BASE_DIR, 'dados', 'ingestao_csv.json.gz')
VERSAO_INGESTAO = 1


def assinaturas(caminhos):
    return [[os.path.basename(p), os.stat(p).st_size, os.stat(p).st_mtime_ns] for p in caminhos]


def carregar_ingestao(historico):
    """Cache descartável; arquivo alterado/removido/reordenado exige reconstrução."""
    if os.environ.get('MRMOTOS_RECONSTRUIR_CSV') == '1':
        return None
    try:
        with gzip.open(INGESTAO_PATH, 'rt', encoding='utf-8') as f:
            estado = json.load(f)
        anteriores = estado['arquivos']
        if estado['versao'] == VERSAO_INGESTAO and assinaturas(historico[:len(anteriores)]) == anteriores:
            return estado
    except (OSError, ValueError, KeyError, TypeError, EOFError):
        pass
    return None

# ──────────────────────────────────────────────
# FUNÇÕES DE PARSING
# ──────────────────────────────────────────────

def parse_datetime(dt_str):
    """Parse datetime string no formato DD-MM-YYYY HH:MM:SS"""
    if not dt_str or dt_str.strip() == '':
        return None
    try:
        return datetime.strptime(dt_str.strip(), "%d-%m-%Y %H:%M:%S")
    except ValueError:
        return None


def extract_seller_name(autor_text):
    """Extrai nome limpo do vendedor a partir do campo Autor"""
    if not autor_text or autor_text == 'N/D':
        return None
    return autor_text.strip()


def clean_message_text(text):
    """Limpa o texto da mensagem removendo aspas extras e prefixos de vendedor"""
    if not text:
        return ""
    # Remove aspas triplas no início e fim
    text = text.strip()
    if text.startswith('"""') and text.endswith('"""'):
        text = text[3:-3]
    elif text.startswith('"') and text.endswith('"'):
        text = text[1:-1]
    return text.strip()


def extract_seller_prefix(text):
    """Extrai o prefixo do vendedor (ex: '*Flavio Ferreira - Consultor de Vendas:*')"""
    match = re.match(r'\*([^*]+)\*\s*\n?', text)
    if match:
        prefix = match.group(1)
        clean_text = text[match.end():].strip()
        return prefix, clean_text
    return None, text


# Etiquetas que a equipe põe no nome do chat e que não são a moto: status, intenção, canal de origem e pagamento.
# Saem das pontas do interesse_tag (com as palavras de ligação que sobram entre elas e a moto). Status, tipo de negócio
# e canal continuam lidos do nome inteiro. Bateria de usabilidade de 2026-11-04 (A·F01-001): a tela mostrava
# "COMPROU XRE 300", "O TIGER 900" (de "QUERO TIGER 900") e "WHATSAPP" como moto. Só muda o campo derivado: o nome
# do chat que vai para a IA é o mesmo, e o carimbo (hash) da classificação não muda.
ETIQUETAS_NAO_MOTO = frozenset((
    'COMPROU', 'COMPRA', 'COMPRAR', 'COMPRADOR', 'COMPRADORA', 'QUER', 'QUERO', 'VENDER', 'VENDA', 'TROCA', 'TROCAR',
    'CONSIGNACAO', 'CONSIGNADA', 'CONSIGNADO', 'CONSIGNAR', 'CONSIGNANTE', 'CONSIGNADOR', 'DONO', 'SOMENTE',
    'REPASSE', 'INTERESSE', 'INTERESSADO', 'INTERESSADA',
    'AVALIACAO', 'FINANCIAMENTO', 'FINANCIAR', 'PROMISSORIA', 'QUALIFICAR', 'QUALIFICADO', 'QUALIFICADA', 'POS',
    'OLX', 'MOBIAUTO', 'WEBMOTORS', 'SITE', 'SHOWROOM', 'INSTAGRAM', 'INSTA', 'FACEBOOK', 'FACE', 'WHATSAPP', 'WPP',
    'ZAP', 'ADS', 'MOTO', 'MOTOS', 'MODELO', 'CLIENTE', 'DAR',
))
LIGACOES_NAS_PONTAS = frozenset(('A', 'O', 'AS', 'OS', 'UM', 'UMA', 'DE', 'DA', 'DO', 'NA', 'NO', 'EM', 'E', 'OU',
                                 'PARA', 'POR', 'COM'))
UFS = 'AC|AL|AP|AM|BA|CE|DF|ES|GO|MA|MT|MS|MG|PA|PB|PR|PE|PI|RJ|RN|RS|RO|RR|SC|SP|SE|TO'
# Sigla seguida de número é moto, não estado: "MT-07", "MT 09" (Yamaha) não são Mato Grosso
RE_UF = re.compile(r'\b(' + UFS + r')\b(?!\s*-?\s*\d)')


def _sem_acento(texto):
    return ''.join(c for c in unicodedata.normalize('NFKD', texto) if not unicodedata.combining(c))


def limpar_interesse_do_chat(texto):
    """Interesse lido do nome do chat sem as etiquetas nas pontas ("COMPROU XRE 300" -> "XRE 300",
    "TIGER 800 REPASSE" -> "TIGER 800"). Só etiqueta (ex.: "WHATSAPP", "CONSIGNAÇÃO") -> None: não é moto."""
    palavras = (texto or '').split()

    def descartavel(palavra):
        # "COMPRAR/TROCAR": cada pedaço entre barras é etiqueta
        pedacos = [p.strip('.,;:!?\\()[]{}"\'_*|-') for p in _sem_acento(palavra).upper().split('/')]
        return all(not p or p in ETIQUETAS_NAO_MOTO or p in LIGACOES_NAS_PONTAS for p in pedacos)

    while palavras and descartavel(palavras[0]):
        palavras.pop(0)
    while palavras and descartavel(palavras[-1]):
        palavras.pop()
    return ' '.join(palavras) or None


def extract_chat_tags(chat_name):
    """Extrai tags completas do nome do chat (interesse, canal, status, localização, etc.)"""
    tags = {
        'nome_limpo': chat_name.strip(),
        'interesse_tag': None,
        'canal_tag': None,
        'status_tag': None,
        'cidade_tag': None,
        'estado_tag': None,
        'ano_tag': None,
        'tipo_negocio': 'compra',
    }
    
    upper = chat_name.upper()
    
    # 1. Detectar tipo de negócio / status
    if 'COMPROU' in upper:
        tags['status_tag'] = 'COMPROU'
        tags['tipo_negocio'] = 'fechado'
    elif 'CONSIGNA' in upper:
        tags['tipo_negocio'] = 'consignacao'
    elif 'REPASSE' in upper:
        tags['tipo_negocio'] = 'repasse'
    elif 'QUER VENDER' in upper or 'VENDER' in upper:
        tags['tipo_negocio'] = 'venda'
    elif 'TROCA' in upper:
        tags['tipo_negocio'] = 'troca'
        
    # 2. Detectar canal
    if 'OLX' in upper:
        tags['canal_tag'] = 'OLX'
    elif 'INSTAGRAM' in upper or 'INSTA' in upper:
        tags['canal_tag'] = 'Instagram'
    elif 'FACEBOOK' in upper or 'FACE' in upper:
        tags['canal_tag'] = 'Facebook'
        
    # 3. Detectar ano no nome do chat (ex: 2022/2022 ou 14/15 ou 2023)
    yr_match = re.search(r'\b(20[0-2]\d)(?:/(20[0-2]\d))?\b', chat_name)
    if yr_match:
        tags['ano_tag'] = yr_match.group(1)
    else:
        short_yr = re.search(r'\b([12]\d)/([12]\d)\b', chat_name)
        if short_yr:
            tags['ano_tag'] = "20" + short_yr.group(1)
            
    # 4. Dividir partes por hífen, asterisco ou pipe
    parts = [p.strip() for p in re.split(r'[-*|]', chat_name) if p.strip()]
    if parts:
        tags['nome_limpo'] = parts[0]   # o nome do cliente continua cortado como sempre
        # Para o interesse e a localização, o hífen entre letra e número fica: "MT-07" é a moto inteira
        partes = [p.strip() for p in re.split(r'[*|]|(?<![A-Za-z])-|-(?!\d)', chat_name) if p.strip()]

        for part in partes[1:]:
            p_up = part.upper()

            # Detectar estado/cidade na tag (ex: "ITAUÇU GO" ou "GOIÂNIA" ou "DF")
            loc_match = RE_UF.search(p_up)
            if loc_match and len(part.split()) <= 4:
                tags['estado_tag'] = loc_match.group(1)
                city = re.sub(r'\b(' + UFS + r')\b', '', part, flags=re.IGNORECASE).strip()
                if city:
                    tags['cidade_tag'] = city
                continue

            # Tirar o ano (fabricação/modelo, vai para ano_tag) e as etiquetas que não são a moto
            clean = re.sub(r'\s*-\s*\d{4}/\d{4}.*$', '', part).strip()
            clean = re.sub(r'\s*\d{4}/\d{4}.*$', '', clean).strip()
            clean = limpar_interesse_do_chat(clean)

            if clean and not tags['interesse_tag']:
                tags['interesse_tag'] = clean

    # Padrão fallback para interesse
    if not tags['interesse_tag']:
        fallback_patterns = [
            r'-\s*QUER\s+(.+?)$',
            r'-\s*COMPRAR\s*-?\s*(.+?)$',
            r'-\s*INTERESSE\s+(.+?)$',
            r'-\s*OLX\s*-?\s*(.+?)$',
            r'\*\s*QUER\s+(.+?)$',
        ]
        for pat in fallback_patterns:
            m = re.search(pat, chat_name, re.IGNORECASE)
            if m:
                tags['interesse_tag'] = limpar_interesse_do_chat(m.group(1))
                break

    return tags


def extract_vehicle_from_text(text):
    """Tenta extrair marca/modelo de moto a partir do texto"""
    vehicles = []
    
    brands_models = {
        'Honda': [
            'CG 160', 'CG 150', 'CG 125', 'CG', 'Titan 160', 'Titan 150', 'Titan', 'Fan 160', 'Fan 150', 'Fan 125', 'Fan',
            'Start 160', 'Start', 'Cargo 160', 'Cargo', 'Pop 110', 'Pop 100', 'Pop', 'Biz 125', 'Biz 110', 'Biz',
            'Elite 125', 'Elite', 'PCX 160', 'PCX 150', 'PCX', 'ADV 150', 'ADV', 'SH 150', 'SH 300', 'SH',
            'CB 300F', 'CB 300', 'CB 250', 'Twister', 'CB 500F', 'CB 500X', 'CB 500', 'CB 650R', 'CB 650F', 'CB 650',
            'CB 600F', 'CB 600', 'Hornet', 'CB 1000R', 'CB 1000', 'CB 1300', 'CBX 250', 'CBX 750', 'CBX',
            'CBR 600RR', 'CBR 600F', 'CBR 600', 'CBR 650R', 'CBR 650F', 'CBR 650', 'CBR 1000RR', 'CBR 1000',
            'Fireblade', 'Repsol',
            'XRE 300', 'XRE 190', 'XRE', 'Sahara 300', 'Sahara', 'Tornado 300', 'Tornado', 'XR 250',
            'NXR 160', 'NXR 150', 'Bros 160', 'Bros 150', 'Bros', 'NX 400', 'Falcon', 'NX',
            'NC 750X', 'NC 750', 'NC 700', 'Africa Twin', 'CRF 1100', 'CRF 1000', 'CRF 250', 'CRF 230', 'CRF',
            'Transalp', 'Shadow 750', 'Shadow 600', 'Shadow', 'Rebel 500', 'Rebel 1100', 'Rebel',
            'Goldwing', 'CTX 700', 'VTX 1800',
        ],
        'Yamaha': [
            'MT-03', 'MT 03', 'MT-07', 'MT 07', 'MT-09', 'MT 09', 'MT-10', 'MT 10', 'MT',
            'YZF-R1', 'YZF-R3', 'YZF-R6', 'YZF-R7', 'YZF-R15', 'R1', 'R3', 'R6', 'R7', 'R15', 'YZF',
            'XJ6N', 'XJ6F', 'XJ6', 'Fazer 250', 'Fazer 150', 'FZ25', 'FZ 25', 'FZ15', 'FZ 15', 'FZ6', 'Fazer',
            'Factor 150', 'Factor 125', 'Factor', 'YBR 150', 'YBR 125', 'YBR',
            'Lander 250', 'Lander', 'Crosser 150', 'Crosser', 'XTZ 250', 'XTZ 150', 'XTZ 125', 'XTZ',
            'Ténéré 700', 'Tenere 700', 'Ténéré 250', 'Tenere 250', 'Ténéré 1200', 'Tenere 1200', 'Super Ténéré', 'Ténéré', 'Tenere',
            'XT 660R', 'XT 660Z', 'XT 660', 'XT660', 'XT',
            'Tracer 900', 'Tracer 9', 'Tracer 700', 'Tracer',
            'NMAX 160', 'NMAX', 'XMAX 250', 'XMAX', 'TMax 560', 'TMax 530', 'TMax', 'Neo 125', 'Neo', 'Fluo 125', 'Fluo',
            'Midnight Star', 'XVS 950', 'Drag Star 650', 'Drag Star', 'Bolt 950', 'Bolt', 'V-Max',
        ],
        'Suzuki': [
            'GSX-R 1000', 'GSX-R 750', 'GSX-R', 'GSX-S 1000', 'GSX-S 750', 'GSX-S', 'GSX 650F', 'GSX',
            'SRAD 1000', 'SRAD 750', 'SRAD', 'Hayabusa', 'Busa', 'GSX 1300R',
            'V-Strom 1050', 'V-Strom 1000', 'V-Strom 650', 'Vstrom 650', 'V-Strom', 'Vstrom', 'DL 1000', 'DL 650',
            'Boulevard M1500', 'Boulevard M800', 'Boulevard C1500', 'Boulevard', 'Intruder 125', 'Intruder 250', 'Intruder',
            'Bandit 1250', 'Bandit 650', 'Bandit', 'Gladius 650', 'Gladius', 'SV 650', 'SV', 'GSR 750', 'GSR',
            'Burgman 400', 'Burgman 125', 'Burgman', 'Yes 125', 'Yes', 'Katana', 'Gixxer',
        ],
        'Kawasaki': [
            'Ninja ZX-10R', 'Ninja ZX-6R', 'Ninja ZX-4R', 'Ninja 1000', 'Ninja 650', 'Ninja 400', 'Ninja 300', 'Ninja 500', 'Ninja 250', 'Ninja',
            'ZX-10R', 'ZX-6R', 'ZX-14R', 'ZX', 'H2',
            'Z1000', 'Z900', 'Z800', 'Z750', 'Z650', 'Z500', 'Z400', 'Z300', 'Z 1000', 'Z 900', 'Z 800', 'Z 750', 'Z 650', 'Z 500', 'Z 400',
            'Versys 1000', 'Versys 650', 'Versys 300', 'Versys',
            'Vulcan S 650', 'Vulcan 900', 'Vulcan 650', 'Vulcan', 'ER-6n', 'ER-6f', 'ER-6', 'W800',
            'KLR 650', 'KLX 300', 'KLX 110', 'KX 450', 'KX 250',
        ],
        'BMW': [
            'R 1250 GS', 'R 1200 GS', 'R 1300 GS', 'GS 1250', 'GS 1200', 'GS 1300', 'R 1250', 'R 1200',
            'F 850 GS', 'F 800 GS', 'F 750 GS', 'F 700 GS', 'F 900 R', 'F 900 XR', 'F 900 GS', 'F 800', 'F 850', 'F 750', 'F 900',
            'S 1000 RR', 'S1000RR', 'S 1000RR', 'S 1000 XR', 'S1000XR', 'S 1000 R', 'S1000R', 'S 1000',
            'G 310 GS', 'G 310 R', 'G 310', 'GS 310',
            'C 400 X', 'C 400 GT', 'C400X', 'C400', 'C 650 GT', 'C 650', 'K 1600 GTL', 'K 1600 B', 'K 1600',
            'R nineT', 'R18', 'CE 04',
        ],
        'Triumph': [
            'Tiger 1200 Explorer', 'Tiger 1200', 'Tiger 900 GT Pro', 'Tiger 900 Rally Pro', 'Tiger 900 GT', 'Tiger 900', 'Tiger 800 XRx', 'Tiger 800 XCx', 'Tiger 800', 'Tiger Sport 660', 'Tiger 660', 'Tiger',
            'Street Triple 765', 'Street Triple 675', 'Street Triple', 'Speed Triple 1200', 'Speed Triple',
            'Rocket 3 GT', 'Rocket 3 R', 'Rocket 3', 'Rocket',
            'Bonneville T120', 'Bonneville T100', 'Bonneville', 'Street Twin 900', 'Street Twin', 'Speed Twin 1200', 'Speed Twin 900', 'Speed Twin',
            'Scrambler 1200', 'Scrambler 900', 'Scrambler 400X', 'Speed 400', 'Scrambler',
            'Thruxton 1200', 'Thruxton', 'Trident 660', 'Trident', 'Daytona 675', 'Daytona 660', 'Daytona',
        ],
        'Ducati': [
            'Panigale V4 S', 'Panigale V4', 'Panigale V2', 'Panigale', 'SuperSport 950', 'SuperSport',
            'Monster 1200', 'Monster 821', 'Monster 797', 'Monster', 'Streetfighter V4', 'Streetfighter V2', 'Streetfighter',
            'Multistrada V4', 'Multistrada 1260', 'Multistrada 1200', 'Multistrada 950', 'Multistrada',
            'Diavel 1260', 'Diavel', 'XDiavel S', 'XDiavel', 'DesertX', 'Desert X',
            'Scrambler Icon', 'Scrambler Ducati', 'Hypermotard 950', 'Hypermotard',
        ],
        'Harley-Davidson': [
            'Sportster S', 'Iron 883', 'Iron 1200', 'Sportster', 'Forty-Eight', 'Nightster',
            'Softail Fat Boy', 'Fat Boy 114', 'Fat Boy', 'Fat Bob 114', 'Fat Bob', 'Breakout 117', 'Breakout',
            'Heritage Classic', 'Heritage Softail', 'Heritage', 'Low Rider S', 'Low Rider ST', 'Low Rider',
            'Street Bob', 'Deluxe', 'Slim',
            'Road King Special', 'Road King', 'Street Glide Special', 'Street Glide', 'Road Glide Special', 'Road Glide',
            'Ultra Limited', 'Electra Glide', 'Pan America 1250', 'Pan America',
        ],
        'KTM': [
            '1290 Super Duke R', '1290 Super Duke', '890 Duke R', '890 Duke', '790 Duke', '390 Duke', '250 Duke', '200 Duke', 'Duke',
            '1290 Super Adventure', '890 Adventure R', '890 Adventure', '790 Adventure', '390 Adventure', 'Adventure',
            'RC 390', 'RC 200', 'RC', 'EXC 300', 'EXC 250', 'EXC',
        ],
        'Royal Enfield': [
            'Super Meteor 650', 'Meteor 350', 'Meteor', 'Hunter 350', 'Hunter', 'Classic 350', 'Classic 500', 'Classic',
            'Interceptor 650', 'Interceptor', 'Continental GT 650', 'Continental GT',
            'Himalayan 450', 'Himalayan 411', 'Himalayan', 'Scram 411', 'Scram', 'Shotgun 650',
        ],
        'Dafra': [
            'Citycom 300', 'Citycom', 'Maxsym 400', 'Maxsym', 'Cruisym 150', 'Cruisym',
            'Next 300', 'Next 250', 'Next', 'NH 190', 'NH 300', 'NH', 'Apache RTR 200', 'Apache', 'Riva 150', 'Speed 150',
        ],
        'Bajaj': [
            'Dominar 400', 'Dominar 200', 'Dominar 160', 'Dominar', 'Pulsar',
        ],
        'CFMoto': [
            '450SR', '450MT', 'Ibex 450', 'Ibex 800', '800MT', '700CL-X', '300NK', '650NK',
        ],
        'Haojue': [
            'DR 160', 'Master Ride 150', 'DK 150', 'Chopper Road 150', 'VR 150', 'Lindas 125', 'TR 150',
        ],
    }
    
    text_upper = text.upper()
    
    # 1. Checar landing page template
    lp_match = re.search(r'estou interessado no modelo:\s*([^\n\r]+)', text, re.IGNORECASE)
    if lp_match:
        lp_model = lp_match.group(1).strip()
        if lp_model and len(lp_model) > 1 and not lp_model.lower().startswith('gostaria'):
            # Detectar marca dentro do texto da landing page
            lp_brand = None
            for b, models in brands_models.items():
                if b.upper() in lp_model.upper():
                    lp_brand = b
                    break
                for m in models:
                    if m.upper() in lp_model.upper():
                        lp_brand = b
                        break
                if lp_brand:
                    break
            vehicles.append({'marca': lp_brand or 'N/I', 'modelo': lp_model})
            
    # 2. Checar lista de modelos nas mensagens
    for brand, models in brands_models.items():
        for model in models:
            pattern = r'\b' + re.escape(model.upper()) + r'\b'
            if re.search(pattern, text_upper):
                vehicles.append({'marca': brand, 'modelo': model})
                break
    
    # Extrair anos mencionados (1990-2029)
    years = re.findall(r'\b(19[89]\d|20[0-2]\d)\b', text)
    
    # Extrair valores monetários. O (?<![\d.]) só deixa a captura começar no início de um número: sem ele, cada
    # dígito de um número longo recomeçava a busca e o tempo crescia com o quadrado do tamanho do texto do
    # cliente (auditoria run-2, 2026-10-23). O campo não entra no hash nem no texto da IA: mudar não reclassifica.
    values = re.findall(r'R\$\s*[\d.,]+|(?<![\d.])(\d{1,3}(?:\.\d{3})*(?:,\d{2})?)\s*(?:mil|reais|conto)', text, re.IGNORECASE)
    
    return {
        'veiculos_mencionados': vehicles,
        'anos_mencionados': list(dict.fromkeys(years)),
        'valores_mencionados': [v for v in values if v],
    }


# Dicionário ANATEL de DDDs brasileiros
DDD_MAP = {
    '11': ('São Paulo / Região Metropolitana', 'SP'),
    '12': ('Vale do Paraíba / Litoral Norte', 'SP'),
    '13': ('Baixada Santista', 'SP'),
    '14': ('Bauru / Marília / Centro-Oeste Paulista', 'SP'),
    '15': ('Sorocaba / Itapetininga', 'SP'),
    '16': ('Ribeirão Preto / Franca / Araraquara', 'SP'),
    '17': ('São José do Rio Preto / Barretos', 'SP'),
    '18': ('Presidente Prudente / Araçatuba', 'SP'),
    '19': ('Campinas / Piracicaba', 'SP'),
    '21': ('Rio de Janeiro / Grande Rio', 'RJ'),
    '22': ('Campos / Macaé / Região dos Lagos', 'RJ'),
    '24': ('Volta Redonda / Angra / Petrópolis', 'RJ'),
    '27': ('Vitória / Grande Vitória', 'ES'),
    '28': ('Cachoeiro de Itapemirim / Sul do ES', 'ES'),
    '31': ('Belo Horizonte / Região Metropolitana', 'MG'),
    '32': ('Juiz de Fora / Zona da Mata', 'MG'),
    '33': ('Governador Valadares / Leste de MG', 'MG'),
    '34': ('Uberlândia / Uberaba / Triângulo Mineiro', 'MG'),
    '35': ('Poços de Caldas / Pouso Alegre / Sul de MG', 'MG'),
    '37': ('Divinópolis / Centro-Oeste de MG', 'MG'),
    '38': ('Montes Claros / Norte de MG', 'MG'),
    '41': ('Curitiba / Região Metropolitana', 'PR'),
    '42': ('Ponta Grossa / Campos Gerais', 'PR'),
    '43': ('Londrina / Norte do PR', 'PR'),
    '44': ('Maringá / Noroeste do PR', 'PR'),
    '45': ('Foz do Iguaçu / Cascavel / Oeste do PR', 'PR'),
    '46': ('Francisco Beltrão / Pato Branco / Sudoeste do PR', 'PR'),
    '47': ('Joinville / Blumenau / Litoral Norte', 'SC'),
    '48': ('Florianópolis / Criciúma / Litoral Sul', 'SC'),
    '49': ('Chapecó / Lages / Oeste de SC', 'SC'),
    '51': ('Porto Alegre / Região Metropolitana', 'RS'),
    '53': ('Pelotas / Rio Grande / Sul do RS', 'RS'),
    '54': ('Caxias do Sul / Serra Gaúcha', 'RS'),
    '55': ('Santa Maria / Uruguaiana / Oeste do RS', 'RS'),
    '61': ('Brasília e Entorno', 'DF/GO'),
    '62': ('Goiânia e Região Metropolitana', 'GO'),
    '63': ('Palmas / Tocantins', 'TO'),
    '64': ('Rio Verde / Caldas Novas / Sul de Goiás', 'GO'),
    '65': ('Cuiabá e Região Metropolitana', 'MT'),
    '66': ('Rondonópolis / Sinop / Interior de MT', 'MT'),
    '67': ('Campo Grande e Mato Grosso do Sul', 'MS'),
    '68': ('Rio Branco / Acre', 'AC'),
    '69': ('Porto Velho / Rondônia', 'RO'),
    '71': ('Salvador e Região Metropolitana', 'BA'),
    '73': ('Ilhéus / Itabuna / Sul da Bahia', 'BA'),
    '74': ('Juazeiro / Norte da Bahia', 'BA'),
    '75': ('Feira de Santana / Interior da BA', 'BA'),
    '77': ('Vitória da Conquista / Barreiras', 'BA'),
    '79': ('Aracaju / Sergipe', 'SE'),
    '81': ('Recife e Região Metropolitana', 'PE'),
    '82': ('Maceió / Alagoas', 'AL'),
    '83': ('João Pessoa / Campina Grande', 'PB'),
    '84': ('Natal / Mossoró / Rio Grande do Norte', 'RN'),
    '85': ('Fortaleza e Região Metropolitana', 'CE'),
    '86': ('Teresina / Parnaíba / Norte do PI', 'PI'),
    '87': ('Petrolina / Garanhuns / Sertão de PE', 'PE'),
    '88': ('Juazeiro do Norte / Sobral / Interior do CE', 'CE'),
    '89': ('Picos / Floriano / Sul do PI', 'PI'),
    '91': ('Belém e Região Metropolitana', 'PA'),
    '92': ('Manaus e Região Metropolitana', 'AM'),
    '93': ('Santarém / Oeste do Pará', 'PA'),
    '94': ('Marabá / Sul do Pará', 'PA'),
    '95': ('Boa Vista / Roraima', 'RR'),
    '96': ('Macapá / Amapá', 'AP'),
    '97': ('Interior do Amazonas', 'AM'),
    '98': ('São Luís e Região Metropolitana', 'MA'),
    '99': ('Imperatriz / Interior do MA', 'MA'),
}

def detect_location(phone, chat_name, text):
    """Detecta localização do lead combinando menções de cidade/estado e DDD do telefone"""
    cidades_go = [
        'Goiânia', 'Goiania', 'Aparecida de Goiânia', 'Aparecida de Goiania', 'Anápolis', 'Anapolis',
        'Rio Verde', 'Jataí', 'Jatai', 'Caldas Novas', 'Itumbiara', 'Catalão', 'Catalao',
        'Senador Canedo', 'Trindade', 'Formosa', 'Luziânia', 'Luziania', 'Valparaíso', 'Valparaiso',
        'Morrinhos', 'Goianésia', 'Goianesia', 'Inhumas', 'Jaraguá', 'Jaragua', 'Porangatu',
        'Uruaçu', 'Uruacu', 'Mineiros', 'Cristalina', 'Iporá', 'Ipora', 'Itauçu', 'Itaucu',
        'Planaltina', 'Águas Lindas', 'Aguas Lindas', 'Ceres', 'Pires do Rio', 'Ipameri',
        'São Luís de Montes Belos', 'Sao Luis de Montes Belos', 'Quirinópolis', 'Quirinopolis',
        'Palmeiras de Goiás', 'Palmeiras de Goias', 'Bela Vista de Goiás', 'Bela Vista de Goias',
    ]
    
    combined = (chat_name + " " + text).lower()
    found_city = None
    for c in cidades_go:
        if c.lower() in combined:
            found_city = c
            break
            
    outras_cidades = [
        ('Brasília', 'DF'), ('Brasilia', 'DF'), ('São Paulo', 'SP'), ('Sao Paulo', 'SP'),
        ('Rio de Janeiro', 'RJ'), ('Belo Horizonte', 'MG'), ('Uberlândia', 'MG'), ('Uberlandia', 'MG'),
        ('Campo Grande', 'MS'), ('Cuiabá', 'MT'), ('Cuiaba', 'MT'), ('Palmas', 'TO'),
        ('Curitiba', 'PR'), ('Porto Alegre', 'RS'), ('Salvador', 'BA'), ('Fortaleza', 'CE'),
        ('Recife', 'PE'),
    ]
    found_other = None
    if not found_city:
        for c, uf in outras_cidades:
            if c.lower() in combined:
                found_other = f"{c} - {uf}"
                break
                
    # DDD do telefone
    clean_digits = re.sub(r'\D', '', phone or '')
    ddd = None
    if clean_digits.startswith('55') and len(clean_digits) >= 4:
        ddd = clean_digits[2:4]
    elif len(clean_digits) in (10, 11):
        ddd = clean_digits[:2]
        
    ddd_info = DDD_MAP.get(ddd)
    locations = []
    
    if found_city:
        ddd_str = f" (DDD {ddd})" if ddd else ""
        locations.append(f"{found_city} - GO{ddd_str}")
    elif found_other:
        ddd_str = f" (DDD {ddd})" if ddd else ""
        locations.append(f"{found_other}{ddd_str}")
    elif ddd_info:
        regiao, uf = ddd_info
        locations.append(f"{regiao} - {uf} (DDD {ddd})")
        
    # Detectar exterior
    if re.search(r'\b(estados unidos|eua|usa|exterior|fora do brasil)\b', combined):
        locations.append('Exterior')
        
    return locations


def minutos_uteis(inicio, fim):
    """Minutos entre inicio e fim que caem dentro do horário da loja: o de dados/horario_loja.json, cada dia com a
    versão que valia nele (gamificacao.faixa_do_dia, a mesma régua do jogo e da avaliação; sem o arquivo, seg a sex
    8h–18h e sáb 8h–12h). Só a métrica muda: o texto que vai à IA não usa as métricas.
    Um lead que chega às 22h e é respondido às 8h05 conta 5 minutos, não 10h05."""
    if fim <= inicio:
        return 0.0
    total = 0.0
    dia = inicio.replace(hour=0, minute=0, second=0, microsecond=0)
    while dia <= fim:
        faixa = gamificacao.faixa_do_dia(dia.date())
        if faixa:
            abre, fecha = dia.replace(hour=faixa[0]), dia.replace(hour=faixa[1])
            a, b = max(inicio, abre), min(fim, fecha)
            if b > a:
                total += (b - a).total_seconds() / 60
        dia += timedelta(days=1)
    return total


def chave_mensagem(row):
    """Identifica uma mensagem entre exportações.
    Do Link entra só o caminho do arquivo: a assinatura (?X-Amz-...) muda a cada exportação, mas o caminho
    distingue fotos diferentes enviadas no mesmo segundo (álbuns), que têm texto vazio."""
    link = (row.get('Link') or '').strip().split('?')[0]
    return (row.get('Chat_ID', '').strip(), row.get('Criado em', '').strip(), row.get('Autor', '').strip(),
            row.get('Tipo', '').strip(), row.get('Texto', ''), link)


def arquivos_raw():
    """CSVs de raw/, do mais antigo para o mais novo. Com MRMOTOS_ARQUIVOS_RAW (lista JSON de nomes,
    definida pelo atualizar.py), só os daquela rodada: o que chegar durante a execução fica para a
    próxima, em vez de ser movido para csv_processados/ sem os áudios baixados."""
    todos = glob.glob(os.path.join(RAW_DIR, "*.csv"))
    so = os.environ.get("MRMOTOS_ARQUIVOS_RAW")
    if so:
        nomes = set(json.loads(so))
        todos = [c for c in todos if os.path.basename(c) in nomes]
    return sorted(todos, key=os.path.getmtime)


def listar_csvs():
    """Histórico e caixa de entrada, cada um do arquivo mais antigo para o mais novo."""
    hist = sorted(glob.glob(os.path.join(PROCESSADOS_DIR, "*.csv")), key=os.path.getmtime)
    return hist, arquivos_raw()


def ler_linhas(caminhos, relatorio, novos):
    """Percorre as linhas de todos os CSVs em ordem, registrando no relatório de onde veio cada uma."""
    for caminho in caminhos:
        relatorio.append({
            'arquivo': os.path.basename(caminho),
            'origem': 'novo' if caminho in novos else 'histórico',
            'linhas': 0,
            'mensagens_ineditas': 0,
        })
        encoding, delimitador = detectar_formato(caminho)
        with open(caminho, 'r', encoding=encoding, newline='') as f:
            reader = csv.DictReader(f, delimiter=delimitador)
            faltando = [c for c in COLUNAS_OBRIGATORIAS if c not in (reader.fieldnames or [])]
            if faltando:
                sys.exit(f"\n❌ {os.path.basename(caminho)}: faltam as colunas {faltando}.\n"
                         f"   Colunas encontradas: {reader.fieldnames}\n"
                         f"   Use o CSV exportado do relatório de Mensagens do ChatGuru, sem editar os cabeçalhos.")
            for row in reader:
                relatorio[-1]['linhas'] += 1
                yield row, caminho


COLUNAS_OBRIGATORIAS = ['Autor', 'Chat', 'Nº do Chat', 'Chat_ID', 'Tipo', 'Status', 'Criado em', 'Texto']


def detectar_formato(caminho):
    """Aceita o CSV do ChatGuru mesmo depois de passar por Excel/Google Planilhas
    (Excel em português salva com ';' e em Windows-1252)."""
    limite = 64 * 1024
    bruto = open(caminho, 'rb').read(limite)
    try:
        # o corte dos 64 KB pode cair no meio de um caractere acentuado: esse fim incompleto não é erro
        # (só quando o arquivo continua depois do corte; bytes inválidos no meio seguem levando ao cp1252)
        codecs.getincrementaldecoder('utf-8')().decode(bruto, final=len(bruto) < limite)
        encoding = 'utf-8-sig'
    except UnicodeDecodeError:
        encoding = 'cp1252'
    cabecalho = bruto.decode(encoding, errors='replace').lstrip('﻿').splitlines()[0]
    delimitador = max([',', ';', '\t'], key=cabecalho.count)
    return encoding, delimitador


def is_lead_message(row):
    """Determina se a mensagem é do lead (cliente) ou do vendedor"""
    return row.get('Autor', '').strip() == 'N/D'


# ──────────────────────────────────────────────
# PROCESSAMENTO PRINCIPAL
# ──────────────────────────────────────────────

def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')   # console/arquivo do Windows em cp1252
    
    print("=" * 60)
    print("FASE 1: PRE-PROCESSAMENTO DO CSV CHATGURU")
    print("=" * 60)
    
    # 1. Ler as exportações (histórico + caixa de entrada), sem repetir mensagens
    os.makedirs(PROCESSADOS_DIR, exist_ok=True)
    os.makedirs(RAW_DIR, exist_ok=True)
    csvs_hist, csvs_novos = listar_csvs()
    if not csvs_hist and not csvs_novos:
        sys.exit(f"Nenhum CSV em {RAW_DIR} nem em {PROCESSADOS_DIR}.")
    print(f"\n[>] {len(csvs_hist)} exportação(ões) no histórico, {len(csvs_novos)} nova(s) em raw/")

    conversations = defaultdict(lambda: {
        'chat_id': '',
        'chat_name': '',
        'phone': '',
        'tags': {},
        'messages': [],
        'vendedores': defaultdict(int),
    })

    total_rows = 0
    skipped_rows = 0
    duplicadas = 0
    # Descarta só o que uma exportação ANTERIOR já trouxe. Repetições dentro do mesmo arquivo
    # (mensagem enviada duas vezes no mesmo segundo) são mantidas: aceitamos de cada chave
    # o maior número de ocorrências visto em um único arquivo.
    aceitas = Counter()
    no_arquivo = Counter()
    arquivo_atual = None
    relatorio_arquivos = []

    estado = carregar_ingestao(csvs_hist)
    restantes_hist = csvs_hist
    if estado:
        for cid, conv in estado['conversas'].items():
            conv['vendedores'] = defaultdict(int, conv['vendedores'])
            conversations[cid] = conv
        aceitas.update({tuple(k): n for k, n in estado['aceitas']})
        total_rows, skipped_rows, duplicadas = estado['totais']
        relatorio_arquivos = [dict(r, origem='histórico') for r in estado['relatorio']]
        restantes_hist = csvs_hist[len(estado['arquivos']):]
        print(f"   Cache local: {len(estado['arquivos'])} CSVs reaproveitados, sem analisar linhas novamente.")

    for row, caminho in ler_linhas(restantes_hist + csvs_novos, relatorio_arquivos, csvs_novos):
        total_rows += 1
        if caminho != arquivo_atual:
            arquivo_atual, no_arquivo = caminho, Counter()

        chat_id = (row.get('Chat_ID') or '').strip()
        if not chat_id:
            skipped_rows += 1
            continue

        conv = conversations[chat_id]
        conv['chat_id'] = chat_id
        # arquivos são lidos do mais antigo ao mais novo: nome/telefone da exportação mais recente.
        # Antes da deduplicação: uma exportação sem mensagem nova, só com o nome trocado
        # (ex.: marca COMPROU), também atualiza o chat
        conv['chat_name'] = row.get('Chat', '').strip()
        conv['phone'] = row.get('Nº do Chat', '').strip()

        chave = chave_mensagem(row)
        no_arquivo[chave] += 1
        if no_arquivo[chave] <= aceitas[chave]:
            duplicadas += 1
            continue
        aceitas[chave] += 1
        relatorio_arquivos[-1]['mensagens_ineditas'] += 1

        # Processar mensagem
        autor = row.get('Autor', '').strip()
        texto = clean_message_text(row.get('Texto', ''))
        criado_em = row.get('Criado em', '').strip()
        enviado_em = row.get('Enviado em', '').strip()
        tipo = row.get('Tipo', '').strip()
        status = row.get('Status', '').strip()
        link = row.get('Link', '').strip()
        
        is_lead = is_lead_message(row)
        
        # Extrair prefixo do vendedor do texto
        seller_prefix = None
        clean_text = texto
        if not is_lead and texto:
            seller_prefix, clean_text = extract_seller_prefix(texto)
        
        # Registrar vendedores
        if not is_lead and autor != 'N/D':
            conv['vendedores'][autor] += 1
        
        msg = {
            'autor': autor if not is_lead else 'LEAD',
            'autor_original': autor,
            'is_lead': is_lead,
            'texto': clean_text,
            'texto_original': texto,
            'tipo': tipo,
            'status': status,
            'criado_em': criado_em,
            'enviado_em': enviado_em,
            'link': link if link else None,
            'seller_prefix': seller_prefix,
        }
        
        conv['messages'].append(msg)

    # Fotografia antes de ordenar/mutar mensagens. Preserva a ordem de ingestão inclusive
    # para datas iguais, os links originais e a multiplicidade em cada exportação.
    os.makedirs(os.path.dirname(INGESTAO_PATH), exist_ok=True)
    with gzip.open(INGESTAO_PATH + '.tmp', 'wt', encoding='utf-8') as f:
        json.dump({'versao': VERSAO_INGESTAO, 'conversas': conversations,
                   'aceitas': [[k, n] for k, n in aceitas.items()],
                   'totais': [total_rows, skipped_rows, duplicadas], 'relatorio': relatorio_arquivos},
                  f, ensure_ascii=False, separators=(',', ':'))

    # Tags do nome do chat mais recente (ex.: vendedor marcou "COMPROU" depois)
    for conv in conversations.values():
        conv['tags'] = extract_chat_tags(conv['chat_name'])

    for r in relatorio_arquivos:
        print(f"   [{r['origem']}] {r['arquivo']}: {r['linhas']:,} linhas, {r['mensagens_ineditas']:,} mensagens inéditas")
    print(f"   ✅ {total_rows:,} linhas lidas")
    print(f"   ♻️  {duplicadas:,} mensagens já registradas descartadas")
    print(f"   ⚠️  {skipped_rows:,} linhas sem Chat_ID (ignoradas)")
    print(f"   📊 {len(conversations):,} conversas únicas encontradas")
    
    # 2. Ordenar mensagens cronologicamente e processar
    print(f"\n⚙️  Processando conversas...")
    
    processed = []
    stats = {
        'total_conversas': len(conversations),
        'com_resposta_vendedor': 0,
        'sem_resposta': 0,
        'apenas_template': 0,
        'com_interacao_real': 0,
        'vendas_confirmadas': 0,
    }
    
    for chat_id, conv in conversations.items():
        # Ordenar mensagens por data
        for msg in conv['messages']:
            dt = parse_datetime(msg['criado_em'])
            msg['_dt'] = dt
        
        conv['messages'].sort(key=lambda m: m['_dt'] if m['_dt'] else datetime.min)
        
        # Calcular metadados
        lead_msgs = [m for m in conv['messages'] if m['is_lead']]
        seller_msgs = [m for m in conv['messages'] if not m['is_lead']]
        
        first_lead_msg = next((m for m in conv['messages'] if m['is_lead'] and m['_dt']), None)
        
        # Tempo de primeira resposta: primeiro vendedor APÓS a primeira mensagem do lead!
        # Só conta resposta humana entregue: templates automáticos saem com o nome do vendedor
        # e mensagens com status "Erro" não chegaram ao cliente.
        tempo_primeira_resposta_min = None
        tempo_primeira_resposta_util_min = None
        if first_lead_msg and first_lead_msg['_dt']:
            first_seller_after = next((m for m in conv['messages']
                                       if not m['is_lead'] and m['_dt'] and m['_dt'] >= first_lead_msg['_dt']
                                       and m['tipo'] != 'template' and m['status'] != 'Erro'), None)
            if first_seller_after:
                delta = first_seller_after['_dt'] - first_lead_msg['_dt']
                tempo_primeira_resposta_min = round(max(0.0, delta.total_seconds() / 60), 1)
                tempo_primeira_resposta_util_min = round(minutos_uteis(first_lead_msg['_dt'], first_seller_after['_dt']), 1)
        
        # Calcular tempos de resposta do vendedor (lead msg → next seller msg)
        response_times = []
        last_lead_time = None
        for msg in conv['messages']:
            if msg['is_lead'] and msg['_dt']:
                last_lead_time = msg['_dt']
            elif not msg['is_lead'] and msg['_dt'] and last_lead_time:
                if msg['_dt'] >= last_lead_time:
                    delta = (msg['_dt'] - last_lead_time).total_seconds() / 60
                    response_times.append(round(delta, 1))
                last_lead_time = None
        
        tempo_medio_resposta_min = round(sum(response_times) / len(response_times), 1) if response_times else None
        
        # Período da conversa
        all_dates = [m['_dt'] for m in conv['messages'] if m['_dt']]
        primeira_msg = min(all_dates).strftime("%d/%m/%Y %H:%M") if all_dates else None
        ultima_msg = max(all_dates).strftime("%d/%m/%Y %H:%M") if all_dates else None
        duracao_dias = (max(all_dates) - min(all_dates)).days if len(all_dates) > 1 else 0
        primeira_msg_iso = min(all_dates).strftime("%Y-%m-%dT%H:%M") if all_dates else None
        ultima_msg_iso = max(all_dates).strftime("%Y-%m-%dT%H:%M") if all_dates else None
        # Tentativa de envio com erro não conta: o cliente não recebeu nada e continua esperando
        ultima_msg_obj = next((m for m in reversed(conv['messages']) if m['_dt'] and m.get('status') != 'Erro'), None)
        ultimo_autor = None if not ultima_msg_obj else ('lead' if ultima_msg_obj['is_lead'] else 'vendedor')
        
        # Concatenar todo o texto da conversa para análise
        full_text = "\n".join([
            f"{'LEAD' if m['is_lead'] else m['autor']}: {m['texto']}"
            for m in conv['messages'] if m['texto']
        ])
        
        # Texto só do lead
        lead_text = " ".join([m['texto'] for m in lead_msgs if m['texto']])
        
        # Texto só do vendedor
        seller_text = " ".join([m['texto'] for m in seller_msgs if m['texto']])
        
        # Extrair veículos mencionados
        vehicle_info = extract_vehicle_from_text(full_text)
        
        # Extrair localização (telefone/DDD + nome do chat + texto do LEAD — o vendedor cita "Goiânia" o tempo todo)
        locations = detect_location(conv['phone'], conv['chat_name'], lead_text)
        
        # Classificar tipo de conversa
        has_seller_response = len(seller_msgs) > 0
        has_real_interaction = len(lead_msgs) > 0 and len(seller_msgs) > 0
        has_only_template = all(m['tipo'] == 'template' for m in seller_msgs) if seller_msgs else False
        
        # Detectar se houve envio de mídia pelo vendedor
        seller_media = [m for m in seller_msgs if m['tipo'] in ('image', 'video', 'document')]
        
        # Detectar mensagens com erro
        error_msgs = [m for m in conv['messages'] if m['status'] == 'Erro']
        
        # Stats
        if has_seller_response:
            stats['com_resposta_vendedor'] += 1
        else:
            stats['sem_resposta'] += 1
        
        if has_only_template and has_seller_response:
            stats['apenas_template'] += 1
        
        if has_real_interaction:
            stats['com_interacao_real'] += 1
        
        if conv['tags'].get('status_tag') == 'COMPROU':
            stats['vendas_confirmadas'] += 1
        
        # Montar objeto processado
        # Remover _dt (não serializável)
        messages_clean = []
        for msg in conv['messages']:
            msg_copy = {k: v for k, v in msg.items() if k != '_dt'}
            messages_clean.append(msg_copy)
        
        processed_conv = {
            'chat_id': chat_id,
            'chat_name': conv['chat_name'],
            'phone': conv['phone'],
            'tags': conv['tags'],
            'vendedores': sorted(conv['vendedores'], key=lambda v: -conv['vendedores'][v]),
            'metricas': {
                'total_mensagens': len(conv['messages']),
                'mensagens_lead': len(lead_msgs),
                'mensagens_vendedor': len(seller_msgs),
                'tempo_primeira_resposta_min': tempo_primeira_resposta_min,
                'tempo_primeira_resposta_util_min': tempo_primeira_resposta_util_min,
                'tempo_medio_resposta_min': tempo_medio_resposta_min,
                'tempos_resposta_individuais': response_times,
                'primeira_mensagem': primeira_msg,
                'ultima_mensagem': ultima_msg,
                'primeira_mensagem_iso': primeira_msg_iso,
                'ultima_mensagem_iso': ultima_msg_iso,
                'ultimo_autor': ultimo_autor,
                'duracao_dias': duracao_dias,
                'tipos_mensagem': {
                    'chat': len([m for m in conv['messages'] if m['tipo'] == 'chat']),
                    'image': len([m for m in conv['messages'] if m['tipo'] == 'image']),
                    'audio': len([m for m in conv['messages'] if m['tipo'] == 'audio']),
                    'video': len([m for m in conv['messages'] if m['tipo'] == 'video']),
                    'template': len([m for m in conv['messages'] if m['tipo'] == 'template']),
                    'document': len([m for m in conv['messages'] if m['tipo'] == 'document']),
                },
                'vendedor_enviou_midia': len(seller_media) > 0,
                'qtd_midia_vendedor': len(seller_media),
                'msgs_com_erro': len(error_msgs),
                'tem_resposta_vendedor': has_seller_response,
                'interacao_real': has_real_interaction,
                'apenas_template': has_only_template,
            },
            'extracao': {
                'veiculos': vehicle_info,
                'localizacoes': locations,
            },
            'texto_completo': full_text,
            'texto_lead': lead_text,
            'texto_vendedor': seller_text,
            'mensagens': messages_clean,
        }
        
        processed.append(processed_conv)
    
    # Ordenar por data da primeira mensagem
    processed.sort(key=lambda c: c['metricas']['primeira_mensagem_iso'] or '', reverse=True)
    
    # 3. Salvar output
    output = {
        'meta': {
            'arquivo_origem': ', '.join(r['arquivo'] for r in relatorio_arquivos),
            'arquivos': relatorio_arquivos,
            'mensagens_repetidas_descartadas': duplicadas,
            'processado_em': datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
            'total_linhas_csv': total_rows,
            'estatisticas': stats,
        },
        'conversas': processed,
    }
    
    print(f"\n💾 Salvando em: {OUTPUT_PATH}")
    # Grava ao lado e troca de uma vez: a IA e o painel nunca leem o arquivo pela metade
    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    with open(OUTPUT_PATH + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    os.replace(OUTPUT_PATH + '.tmp', OUTPUT_PATH)
    armazem.acertar_rodada(OUTPUT_PATH, output)   # no banco, só as conversas que mudaram (etapa 7b)

    file_size_mb = os.path.getsize(OUTPUT_PATH) / (1024 * 1024)
    print(f"   ✅ Arquivo salvo ({file_size_mb:.1f} MB)")

    # Só depois de salvar: move as exportações novas para o histórico
    ordem_ingerida = list(csvs_hist)
    for caminho in csvs_novos:
        destino = os.path.join(PROCESSADOS_DIR, os.path.basename(caminho))
        if os.path.exists(destino):
            base, ext = os.path.splitext(destino)
            destino = f"{base} ({datetime.now():%Y%m%d-%H%M%S}){ext}"
        shutil.move(caminho, destino)
        ordem_ingerida.append(destino)
        print(f"   📁 {os.path.basename(caminho)} → csv_processados/")

    # Publica o cache apenas depois do output e da movimentação dos CSVs. Se cair antes,
    # a próxima rodada reconstrói a partir dos originais em vez de perder mensagens.
    with gzip.open(INGESTAO_PATH + '.tmp', 'rt', encoding='utf-8') as f:
        fotografia = json.load(f)
    fotografia['arquivos'] = assinaturas(listar_csvs()[0])
    with gzip.open(INGESTAO_PATH + '.tmp', 'wt', encoding='utf-8') as f:
        json.dump(fotografia, f, ensure_ascii=False, separators=(',', ':'))
    if fotografia['arquivos'] == assinaturas(ordem_ingerida):
        os.replace(INGESTAO_PATH + '.tmp', INGESTAO_PATH)
    else:
        os.remove(INGESTAO_PATH + '.tmp')
        if os.path.exists(INGESTAO_PATH):
            os.remove(INGESTAO_PATH)
        print('   Histórico reordenado: a próxima rodada reconstruirá o cache de ingestão.')
    
    # 4. Resumo
    print(f"\n{'=' * 60}")
    print(f"RESUMO DO PRÉ-PROCESSAMENTO")
    print(f"{'=' * 60}")
    print(f"  Total de conversas:        {stats['total_conversas']:,}")
    print(f"  Com resposta do vendedor:   {stats['com_resposta_vendedor']:,}")
    print(f"  Sem resposta:              {stats['sem_resposta']:,}")
    print(f"  Apenas template:           {stats['apenas_template']:,}")
    print(f"  Com interação real:        {stats['com_interacao_real']:,}")
    print(f"  Vendas confirmadas (tag):  {stats['vendas_confirmadas']:,}")
    print(f"{'=' * 60}")


if __name__ == '__main__':
    main()
