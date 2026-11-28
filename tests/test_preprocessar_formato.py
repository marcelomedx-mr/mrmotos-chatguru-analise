# -*- coding: utf-8 -*-
"""detectar_formato (01) lê só os primeiros 64 KB para decidir entre UTF-8 e Windows-1252. Quando o corte cai no
meio de um caractere acentuado, a exportação UTF-8 não pode virar cp1252 (cabeçalho ilegível: o 00a rejeitava a
metade da exportação como 'outro' e o 01 parava por 'faltam as colunas'). Revisão de 2026-11-08. CSV sintético."""

import csv
import importlib.util
import io
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, 'tests'))
from sintetico import COLUNAS  # noqa: E402

LIMITE = 64 * 1024


def _script(nome, apelido):
    spec = importlib.util.spec_from_file_location(apelido, os.path.join(BASE, 'scripts', nome))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


pre = _script('01_preprocessar.py', 'pre_formato')
junta = _script('00a_juntar_exportacoes.py', 'junta_formato')


def _linha(i, autor, texto):
    return {'Autor': autor, 'Chat': f'Cliente Teste {i}', 'Nº do Chat': '5500000000000', 'Chat_ID': f'teste{i:04d}',
            'Tipo': 'chat', 'Status': 'Lida', 'Criado em': '2026-11-01 10:00:00', 'Enviado em': '2026-11-01 10:00:00',
            'Texto': texto, 'Link': ''}


def _bytes_csv(linhas):
    s = io.StringIO()
    w = csv.DictWriter(s, fieldnames=COLUNAS, lineterminator='\r\n')
    w.writeheader()
    w.writerows(linhas)
    return s.getvalue().encode('utf-8-sig')


def _csv_cortado_no_acento(caminho):
    """Exportação UTF-8 (com BOM, como o 00a grava) de mais de 64 KB em que o 'ã' ocupa os bytes 65535 e 65536:
    os primeiros 64 KB terminam no meio dele."""
    curtas = [_linha(i, 'N/D' if i % 2 else 'Vendedor Teste', 'Olá, tudo bem? Quero ver a moto') for i in range(40)]
    longa = 'x' * 60000
    for _ in range(3):   # acerta o enchimento até o 'ã' cair na fronteira
        dados = _bytes_csv(curtas + [_linha(99, 'Vendedor Teste', longa + 'ão, até amanhã')])
        pos = dados.index('ão, até'.encode('utf-8'))
        longa = 'x' * (len(longa) + (LIMITE - 1 - pos))
    assert pos == LIMITE - 1 and len(dados) > LIMITE
    with open(caminho, 'wb') as f:
        f.write(dados)


def test_corte_dos_64kb_no_meio_do_acento_continua_utf8(tmp_path):
    caminho = str(tmp_path / 'ChatGuru_messages_2026-11-01T10h00m00s.csv')
    _csv_cortado_no_acento(caminho)
    with open(caminho, 'rb') as f:
        inicio = f.read(LIMITE)
    assert inicio[-1:] == b'\xc3'   # confere o cenário: o corte pega só o 1º byte do 'ã'
    assert pre.detectar_formato(caminho) == ('utf-8-sig', ',')
    assert junta.tipo_exportacao(caminho) == 'completa'
    relatorio = []
    linhas = list(pre.ler_linhas([caminho], relatorio, set()))
    assert len(linhas) == 41 and linhas[-1][0]['Texto'].endswith('até amanhã')


def test_bytes_invalidos_no_meio_continuam_cp1252(tmp_path):
    caminho = str(tmp_path / 'excel.csv')
    texto = ';'.join(COLUNAS) + '\r\n' + ';'.join(['N/D', 'Cliente Teste', '1', 'c1', 'chat', 'Lida', '', '', 'Olá', '']) + '\r\n'
    with open(caminho, 'wb') as f:
        f.write(texto.encode('cp1252'))
    assert pre.detectar_formato(caminho) == ('cp1252', ';')


def test_arquivo_curto_que_termina_cortado_nao_vira_utf8(tmp_path):
    """Sem o corte dos 64 KB, um fim incompleto é arquivo quebrado: segue a regra de antes (cp1252)."""
    caminho = str(tmp_path / 'curto.csv')
    with open(caminho, 'wb') as f:
        f.write(','.join(COLUNAS).encode('utf-8') + b'\r\nN/D,a,1,c1,chat,Lida,,,Ol\xc3')
    assert pre.detectar_formato(caminho)[0] == 'cp1252'
