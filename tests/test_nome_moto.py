# -*- coding: utf-8 -*-
"""Nome da moto de interesse (bateria de usabilidade de 2026-11-04, achados A·F01-001 e A·F01-003).

O painel mostrava a moto com as etiquetas que a equipe põe no nome do chat ("COMPROU XRE 300", "O TIGER 900" de
"QUERO TIGER 900", "WHATSAPP" como se fosse moto) e com a marca e o ano repetidos ("Yamaha YAMAHA XJ6 2013 2013").
Regra: o nome da moto é só a moto. Etiquetas de status, intenção e canal saem do interesse do nome do chat (01), e
a marca e o ano, que o painel mostra ao lado, não se repetem dentro do modelo (03).

A correção mexe só no campo derivado (tags e interesse). O nome do chat e as mensagens, que vão para a IA, não
mudam: o carimbo (hash) da classificação continua o mesmo e nada volta para a fila paga.
Nomes e conversas inventados, sem dado de cliente."""

import importlib.util
import os
import sys
import unicodedata

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, 'tests'))
os.environ.setdefault('MRMOTOS_SEM_IA', '1')


def _script(nome, apelido):
    spec = importlib.util.spec_from_file_location(apelido, os.path.join(BASE, 'scripts', nome))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


pre = _script('01_preprocessar.py', 'pre_nome_moto')
ia = _script('02_classificar_ia.py', 'ia_nome_moto')
regras = _script('03_analisar_conversas.py', 'regras_nome_moto')


def _interesse_do_chat(nome_chat):
    return pre.extract_chat_tags(nome_chat)['interesse_tag']


def _moto_na_tela(i):
    """Como a tela monta o nome: marca, modelo e ano lado a lado (sandbox_painel/app.js)."""
    return ' '.join(str(v) for v in (i.get('marca'), i.get('modelo'), i.get('ano')) if v and v != 'N/I')


def _conv(nome_chat, texto_lead=''):
    return {'chat_id': 'teste', 'chat_name': nome_chat, 'phone': '5562900000000',
            'tags': pre.extract_chat_tags(nome_chat),
            'extracao': {'veiculos': pre.extract_vehicle_from_text(texto_lead), 'localizacoes': []},
            'texto_completo': f'LEAD: {texto_lead}', 'texto_lead': texto_lead, 'texto_vendedor': '',
            'mensagens': [{'autor': 'LEAD', 'is_lead': True, 'texto': texto_lead, 'tipo': 'chat', 'status': 'Recebida',
                           'criado_em': '01-11-2026 10:00:00', 'link': None}],
            'metricas': {}}


# ── 01: etiquetas do nome do chat fora do interesse ────────────────────────────────────

def test_etiquetas_de_status_e_intencao_saem_do_interesse():
    assert _interesse_do_chat('Ana Teste - COMPROU XRE 300') == 'XRE 300'
    assert _interesse_do_chat('Bruno Teste - TROCA XJ6') == 'XJ6'
    assert _interesse_do_chat('Carla Teste - TIGER 800 REPASSE') == 'TIGER 800'
    assert _interesse_do_chat('Bruno Teste - TROCA XJ6 - INSTAGRAM') == 'XJ6'
    assert _interesse_do_chat('Diego Teste - QUER TROCAR NA CB 500F') == 'CB 500F'
    assert _interesse_do_chat('Elaine Teste - CONSIGNAÇÃO Z900') == 'Z900'
    assert _interesse_do_chat('Elaine Teste - DONO CONSIGNAÇÃO XMAX AZUL') == 'XMAX AZUL'
    assert _interesse_do_chat('Elaine Teste - SOMENTE VENDA YBR') == 'YBR'


def test_quero_nao_vira_o_na_frente_da_moto():
    # o prefixo "QUER" sem fronteira de palavra cortava "QUERO" e deixava o "O"
    assert _interesse_do_chat('Felipe Teste - QUERO TIGER 900') == 'TIGER 900'
    assert _interesse_do_chat('Gabriela Teste - MOTOS FAZER 250') == 'FAZER 250'


def test_etiqueta_sozinha_nao_e_moto():
    for etiqueta in ('WHATSAPP', 'SITE', 'MOBIAUTO', 'SHOWROOM', 'INSTAGRAM', 'COMPRA', 'VENDER', 'CONSIGNAÇÃO',
                     'TROCA', 'COMPROU', 'QUER', 'MOTOS DE REPASSE', 'QUER COMPRAR/TROCAR', 'WHATSAPP - QUALIFICAR',
                     'PÓS-VENDA', 'SITE - QUALIFICAR MODELO'):
        assert _interesse_do_chat(f'Hugo Teste - {etiqueta}') is None, etiqueta
    # canal na frente e a moto depois: fica a moto
    assert _interesse_do_chat('Hugo Teste - MOBIAUTO - HONDA CG 160 START') == 'HONDA CG 160 START'
    # a exportação às vezes traz o acento decomposto (C + cedilha combinante)
    assert _interesse_do_chat(unicodedata.normalize('NFD', 'Hugo Teste - CONSIGNAÇÃO')) is None


def test_mt_com_numero_e_moto_nao_mato_grosso():
    # "MT-07" partia no hífen e o "MT" virava o estado: o interesse ficava "07"
    tags = pre.extract_chat_tags('Isabela Teste - QUER MT-07')
    assert tags['interesse_tag'] == 'MT-07' and tags['estado_tag'] is None
    assert _interesse_do_chat('Isabela Teste - COMPROU MT-09 2022/2022') == 'MT-09'
    assert _interesse_do_chat('Isabela Teste - MT 03') == 'MT 03'
    assert _interesse_do_chat('Isabela Teste - MT 09 2022/2022') == 'MT 09'
    # o estado de verdade continua reconhecido
    tags = pre.extract_chat_tags('Isabela Teste - CUIABÁ MT')
    assert tags['estado_tag'] == 'MT' and tags['interesse_tag'] is None


def test_etiquetas_continuam_lidas_do_nome_inteiro():
    # status, tipo de negócio e canal não dependem do interesse: o 03 e o SellFlux usam
    tags = pre.extract_chat_tags('Ana Teste - COMPROU XRE 300')
    assert tags['status_tag'] == 'COMPROU' and tags['tipo_negocio'] == 'fechado'
    tags = pre.extract_chat_tags('Bruno Teste - TROCA XJ6 - INSTAGRAM')
    assert tags['tipo_negocio'] == 'troca' and tags['canal_tag'] == 'Instagram'
    tags = pre.extract_chat_tags('Bruno Teste - QUER VENDER MT-07 2020')
    assert tags['tipo_negocio'] == 'venda' and tags['ano_tag'] == '2020'


def test_nomes_de_moto_que_ja_estavam_certos_nao_mudam():
    for nome_chat, esperado in (('Karina Teste - CB 500F', 'CB 500F'),
                                ('Karina Teste - Tiger 900 Rally Pro', 'Tiger 900 Rally Pro'),
                                ('Karina Teste - QUER VENDER Fazer 250', 'Fazer 250'),
                                ('Karina Teste - INTERESSE Ninja 400', 'Ninja 400'),
                                ('Karina Teste - OLX - Biz 125', 'Biz 125'),
                                ('Karina Teste - CB 500X 2022/2022', 'CB 500X'),
                                ('Karina Teste - HONDA ELITE 125', 'HONDA ELITE 125'),
                                ('Karina Teste - R 1250 GS ADVENTURE', 'R 1250 GS ADVENTURE'),
                                ('Karina Teste - ITAUÇU GO', None),
                                ('Karina Teste', None)):
        assert _interesse_do_chat(nome_chat) == esperado, nome_chat


def test_nome_do_cliente_nao_muda():
    # nome_limpo é o nome que a tela mostra: continua a primeira parte do nome do chat, como antes
    assert pre.extract_chat_tags('Ana-Maria Teste - QUER MT-07')['nome_limpo'] == 'Ana'
    assert pre.extract_chat_tags('Lucas Teste - COMPROU XRE 300')['nome_limpo'] == 'Lucas Teste'
    assert pre.extract_chat_tags('Lucas Teste * QUER CB 500F')['nome_limpo'] == 'Lucas Teste'


# ── 03: marca e ano sem repetir dentro do modelo ───────────────────────────────────────

def test_marca_e_ano_nao_se_repetem_no_nome_da_moto():
    i = regras.extract_main_interest(_conv('Marina Teste - YAMAHA XJ6 2013'))
    assert (i['marca'], i['modelo'], i['ano']) == ('Yamaha', 'XJ6', '2013')
    assert _moto_na_tela(i) == 'Yamaha XJ6 2013'
    i = regras.extract_main_interest(_conv('Marina Teste - XT 660 2013'))
    assert _moto_na_tela(i) == 'Yamaha XT 660 2013'


def test_moto_so_com_a_marca_fica_sem_modelo():
    i = regras.extract_main_interest(_conv('Nelson Teste - HONDA'))
    assert i['marca'] == 'Honda' and i['modelo'] is None
    assert _moto_na_tela(i) == 'Honda'


def test_etiqueta_sozinha_cai_para_a_moto_da_conversa():
    i = regras.extract_main_interest(_conv('Otávio Teste - WHATSAPP', 'oi, a CB 500F ainda está aí?'))
    assert _moto_na_tela(i) == 'Honda CB 500F'


def test_nome_da_ia_tambem_sem_repeticao():
    i = regras.sem_marca_e_ano_repetidos({'marca': 'Yamaha', 'modelo': 'Yamaha MT-03 2023', 'ano': '2023'})
    assert _moto_na_tela(i) == 'Yamaha MT-03 2023'
    i = regras.sem_marca_e_ano_repetidos({'marca': 'Harley-Davidson', 'modelo': 'Harley Fat Boy', 'ano': None})
    assert i['modelo'] == 'Fat Boy'
    i = regras.sem_marca_e_ano_repetidos({'marca': 'Royal Enfield', 'modelo': 'ROYAL ENFIELD METEOR 350', 'ano': '2022'})
    assert i['modelo'] == 'METEOR 350'
    i = regras.sem_marca_e_ano_repetidos({'marca': 'Honda', 'modelo': 'CB 500F (2021)', 'ano': '2021/2022'})
    assert i['modelo'] == 'CB 500F'
    i = regras.sem_marca_e_ano_repetidos({'marca': 'Kawasaki', 'modelo': 'Z900 21/22', 'ano': '2021'})
    assert i['modelo'] == 'Z900'


def test_aplicar_ia_entrega_o_nome_sem_repeticao():
    classificacao = {'estagio_funil': 'sondagem', 'gargalo': 'SEM_RESPOSTA_LEAD', 'cordialidade': 5,
                     'proatividade': 5, 'clareza': 5, 'financiamento_status': 'nao_solicitado',
                     'forma_pagamento': 'Não identificada', 'urgencia': 'Média', 'sentimento': 'Neutro',
                     'interesse': {'marca': 'Yamaha', 'modelo': 'YAMAHA FAZER 250 2023', 'ano': '2023',
                                   'categoria': 'Street'}}
    regras_antes = {'marca': None, 'modelo': None, 'ano': None, 'categoria': 'Não identificada'}
    *_, interesse = regras.aplicar_ia(classificacao, 'sondagem', {'codigo': 'X'},
                                      {'tempo_resposta': 5, 'cordialidade': 5}, {}, 'Média', 'Neutro', regras_antes)
    assert _moto_na_tela(interesse) == 'Yamaha FAZER 250 2023'


def test_nomes_que_nao_repetem_nao_mudam():
    for interesse in ({'marca': 'Honda', 'modelo': 'CB 500F', 'ano': '2021'},
                      {'marca': 'Triumph', 'modelo': 'Tiger 1200', 'ano': '2020'},
                      {'marca': 'BMW', 'modelo': 'R 1250 GS', 'ano': '2021'},
                      {'marca': 'Yamaha', 'modelo': 'MT-07 2019', 'ano': '2023'},   # ano diferente: não é repetição
                      {'marca': None, 'modelo': 'Motos de repasse', 'ano': None},   # texto da IA fica como veio
                      {'marca': 'Honda', 'modelo': 'Hornet', 'ano': None},
                      {'marca': None, 'modelo': None, 'ano': None}):
        assert regras.sem_marca_e_ano_repetidos(interesse) == interesse, interesse


def test_resumo_sem_none_quando_falta_o_modelo():
    i = regras.extract_main_interest(_conv('Nelson Teste - HONDA'))
    resumo = regras.generate_summary(_conv('Nelson Teste - HONDA'), 'sondagem', {'codigo': 'NAO_IDENTIFICADO'}, i, {})
    assert 'None' not in resumo and 'interesse em Honda e' in resumo
    vazio = {'marca': None, 'modelo': None, 'ano': None}
    resumo = regras.generate_summary(_conv('Nelson Teste'), 'sondagem', {'codigo': 'NAO_IDENTIFICADO'}, vazio, {})
    assert 'None' not in resumo


# ── O carimbo da IA não depende das tags ───────────────────────────────────────────────

def test_carimbo_da_classificacao_nao_depende_das_tags():
    conv = _conv('Patrícia Teste - COMPROU XRE 300', 'quero a xre 300')
    antes = ia.hash_conversa(ia.formatar_conversa(conv, '01/11/2026 10:00'), 'modelo-x')
    conv_suja = dict(conv, tags=dict(conv['tags'], interesse_tag='COMPROU XRE 300'))
    assert ia.hash_conversa(ia.formatar_conversa(conv_suja, '01/11/2026 10:00'), 'modelo-x') == antes
    assert 'Nome do chat no ChatGuru: Patrícia Teste - COMPROU XRE 300' in ia.formatar_conversa(conv, '—')
