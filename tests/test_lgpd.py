# -*- coding: utf-8 -*-
"""LGPD no Painel (auditoria 015, T-04/T-05/P-06): prazo de guarda e exclusão a pedido do titular.

Tudo com a base inventada de tests/sintetico.py numa pasta temporária; os scripts recebem --base e nunca tocam a
pasta do projeto. Telefones, nomes e conversas abaixo são inventados.
"""

import csv
import gzip
import hashlib
import json
import os
import random
import subprocess
import sys
from datetime import timedelta

import pytest

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, AQUI)
import sintetico  # noqa: E402
from sintetico import REF, Conversa  # noqa: E402

EXCLUIR = os.path.join(RAIZ, 'scripts', 'excluir_titular.py')
RETENCAO = os.path.join(RAIZ, 'scripts', 'retencao.py')

TEL_TITULAR = '5562991234567'          # inventado
TEL_TITULAR_ANTIGO = '556291234567'    # o mesmo número no formato antigo do WhatsApp (sem o 9)
TEL_OUTRO = '5562988887777'            # inventado
TEL_ANTIGO = '5564977776666'           # inventado
LINKS = {}                             # chat_id -> links de áudio da base do teste


def _conversa(rng, i, chat_id, telefone, nome, dias, audio=True):
    c = Conversa(rng, i)
    c.id, c.telefone, c.nome = chat_id, telefone, nome
    c.t = (REF - timedelta(days=dias)).replace(hour=10, minute=0, second=0)
    c.lead('Oi, a MT-03 ainda está disponível?').avanca(5).vend('Está sim!')
    if audio:
        c.avanca(2).lead('', tipo='audio', link=sintetico._link_audio(rng, c.t))
    c.avanca(3).lead('Obrigado')
    return c


def _chave_audio(link):
    return link.split('?')[0].rsplit('/', 1)[-1]


def _escrever(caminho, linhas, encoding='utf-8', delim=','):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, 'w', encoding=encoding, newline='') as f:
        w = csv.DictWriter(f, fieldnames=sintetico.COLUNAS, delimiter=delim)
        w.writeheader()
        w.writerows(linhas)


def _ler(caminho, encoding='utf-8', delim=','):
    with open(caminho, encoding=encoding, newline='') as f:
        return list(csv.DictReader(f, delimiter=delim))


@pytest.fixture
def base(tmp_path):
    """Pasta com raw/, csv_processados/ (com originais/ e um arquivo do Excel em cp1252 e ';') e dados/."""
    rng = random.Random(3)
    titular1 = _conversa(rng, 1, 'chatTitular1', TEL_TITULAR, 'Fulano Titular', 20)
    titular2 = _conversa(rng, 2, 'chatTitular2', TEL_TITULAR_ANTIGO, 'Fulano T', 200)
    outro = _conversa(rng, 3, 'chatOutro', TEL_OUTRO, 'Beltrano Outro', 10)
    antigo = _conversa(rng, 4, 'chatAntigo', TEL_ANTIGO, 'Ciclano Antigo', 400)
    convs = [titular1, titular2, outro, antigo]
    b = tmp_path / 'painel'
    sintetico.gravar_exportacao([titular1, outro], str(b / 'raw'))
    _escrever(str(b / 'csv_processados' / 'ChatGuru_messages_2026-08-01.csv'),
              [l for c in (titular2, antigo, outro) for l in c.linhas()])
    _escrever(str(b / 'csv_processados' / 'originais' / 'ChatGuru_messages_recebidas_2026-07-01.csv'),
              [l for l in titular2.linhas() if l['Autor'] == 'N/D'])
    _escrever(str(b / 'csv_processados' / 'excel.csv'), titular1.linhas() + antigo.linhas(), encoding='cp1252', delim=';')
    _escrever(str(b / 'csv_processados' / 'so_titular.csv'), titular1.linhas())
    dados = b / 'dados'
    (dados / 'audios').mkdir(parents=True)
    links = {c.id: [m['Link'] for m in c.msgs if m['Tipo'] == 'audio'] for c in convs}
    transcricoes = {}
    for cid, ls in links.items():
        for link in ls:
            (dados / 'audios' / _chave_audio(link)).write_bytes(b'OggS audio inventado')
            transcricoes[_chave_audio(link)] = f'transcrição inventada de {cid}'
    (dados / 'transcricoes.json').write_text(json.dumps(transcricoes), encoding='utf-8')
    (dados / 'classificacao_ia.json').write_text(json.dumps(
        {c.id: {'classificacao': {'resumo': 'inventado'}} for c in convs}), encoding='utf-8')
    (dados / 'retomadas.json').write_text(json.dumps({'chatTitular1': {'resultado': 'x'}, 'chatOutro': {}}), encoding='utf-8')
    (dados / 'vendas.json').write_text(json.dumps({'chatTitular1': {'status': 'confirmada'}}), encoding='utf-8')
    (dados / 'conversas_processadas.json').write_text(json.dumps(
        {'meta': {}, 'conversas': [{'chat_id': c.id} for c in convs]}), encoding='utf-8')
    with gzip.open(dados / 'ingestao_csv.json.gz', 'wt', encoding='utf-8') as f:
        json.dump({'conversas': {'chatTitular1': {}}}, f)
    (dados / 'chave_telefones.bin').write_bytes(bytes(range(32)))  # chave de teste
    LINKS.clear()
    LINKS.update(links)
    return b


def rodar(script, base, *args, env=None):
    ambiente = dict(os.environ, PYTHONIOENCODING='utf-8', MRMOTOS_SEM_REGISTRO='1')
    ambiente.pop('MRMOTOS_RETENCAO_DIAS', None)
    ambiente.update(env or {})
    return subprocess.run([sys.executable, '-I', script, '--base', str(base), *args], capture_output=True, text=True,
                          encoding='utf-8', env=ambiente, timeout=120)


def fotografia(base):
    """Hash de cada arquivo da base: para provar que o --simular não muda nada."""
    out = {}
    for raiz, _, nomes in os.walk(base):
        for n in nomes:
            p = os.path.join(raiz, n)
            out[os.path.relpath(p, base)] = hashlib.sha256(open(p, 'rb').read()).hexdigest()
    return out


def todas_as_linhas(base):
    linhas = []
    for raiz, _, nomes in os.walk(base):
        for n in nomes:
            if n.endswith('.csv'):
                p = os.path.join(raiz, n)
                enc, delim = ('cp1252', ';') if n == 'excel.csv' else ('utf-8', ',')
                linhas += _ler(p, enc, delim)
    return linhas


def sem_dado_pessoal(texto):
    for proibido in ('91234567', '9123-4567', '88887777', 'Fulano', 'Beltrano', 'chatTitular', 'chatOutro'):
        assert proibido not in texto, proibido


# ---------- exclusão a pedido do titular ----------

def test_simular_e_o_padrao_e_nao_muda_nada(base):
    antes = fotografia(base)
    r = rodar(EXCLUIR, base, '--telefone', '(62) 99123-4567')
    assert r.returncode == 0, r.stderr
    assert fotografia(base) == antes
    assert 'SIMULAÇÃO' in r.stdout
    assert 'conversas: 2' in r.stdout          # as duas conversas do mesmo número
    assert not (base / 'dados' / 'exclusoes_titulares.jsonl').exists()
    sem_dado_pessoal(r.stdout + r.stderr)


def test_executar_por_telefone_remove_tudo_do_titular(base):
    r = rodar(EXCLUIR, base, '--telefone', '(62) 99123-4567', '--executar')
    assert r.returncode == 0, r.stderr
    sem_dado_pessoal(r.stdout + r.stderr)
    linhas = todas_as_linhas(base)
    assert not [l for l in linhas if l['Chat_ID'].startswith('chatTitular')]
    assert {l['Chat_ID'] for l in linhas} == {'chatOutro', 'chatAntigo'}
    assert not (base / 'csv_processados' / 'so_titular.csv').exists()          # ficou sem linhas: apagado
    assert not (base / 'csv_processados' / 'originais' / 'ChatGuru_messages_recebidas_2026-07-01.csv').exists()
    excel = _ler(base / 'csv_processados' / 'excel.csv', 'cp1252', ';')     # mesmo formato do Excel
    assert {l['Chat_ID'] for l in excel} == {'chatAntigo'}
    audios = set(os.listdir(base / 'dados' / 'audios'))
    for cid in ('chatTitular1', 'chatTitular2'):
        assert not {_chave_audio(l) for l in LINKS[cid]} & audios
    for cid in ('chatOutro', 'chatAntigo'):
        assert {_chave_audio(l) for l in LINKS[cid]} <= audios
    trans = json.loads((base / 'dados' / 'transcricoes.json').read_text(encoding='utf-8'))
    assert not any('chatTitular' in v for v in trans.values()) and len(trans) == 2
    classif = json.loads((base / 'dados' / 'classificacao_ia.json').read_text(encoding='utf-8'))
    assert set(classif) == {'chatOutro', 'chatAntigo'}
    assert set(json.loads((base / 'dados' / 'retomadas.json').read_text(encoding='utf-8'))) == {'chatOutro'}
    assert 'chatTitular1' in json.loads((base / 'dados' / 'vendas.json').read_text(encoding='utf-8'))  # venda fica
    assert 'vendas.json' in r.stdout and 'mantid' in r.stdout
    procs = json.loads((base / 'dados' / 'conversas_processadas.json').read_text(encoding='utf-8'))
    assert [c['chat_id'] for c in procs['conversas']] == ['chatOutro', 'chatAntigo']
    assert not (base / 'dados' / 'ingestao_csv.json.gz').exists()           # cache descartável refeito do zero

    registro = (base / 'dados' / 'exclusoes_titulares.jsonl').read_text(encoding='utf-8')
    sem_dado_pessoal(registro)
    inicio, fim = [json.loads(l) for l in registro.splitlines()]      # registrado antes de mexer, e no fim (7d)
    assert inicio['estado'] == 'iniciado' and fim['estado'] == 'concluido' and inicio['pedido'] == fim['pedido']
    assert inicio['tipo'] == 'telefone' and len(inicio['impressoes']) == 1 and len(inicio['chats']) == 2
    assert fim['contagens']['conversas'] == 2 and fim['contagens']['audios'] == 2


def test_por_chat_id_pega_o_mesmo_numero_em_outra_conversa(base):
    r = rodar(EXCLUIR, base, '--chat-id', 'chatTitular2', '--executar')
    assert r.returncode == 0, r.stderr
    assert {l['Chat_ID'] for l in todas_as_linhas(base)} == {'chatOutro', 'chatAntigo'}


def test_resultado_do_dossie_e_do_sellflux_aparece_como_passo_manual(base):
    r = rodar(EXCLUIR, base, '--telefone', TEL_OUTRO)
    assert 'Dossiê' in r.stdout and 'SellFlux' in r.stdout


def test_reaplicar_depois_de_restaurar_uma_copia(base, tmp_path):
    import shutil
    copia = tmp_path / 'copia-antiga'
    shutil.copytree(base, copia)                               # "backup" de antes do pedido
    assert rodar(EXCLUIR, base, '--telefone', TEL_TITULAR, '--executar').returncode == 0
    registro = (base / 'dados' / 'exclusoes_titulares.jsonl').read_text(encoding='utf-8')
    (copia / 'dados' / 'exclusoes_titulares.jsonl').write_text(registro, encoding='utf-8')  # o registro mais novo
    antes = fotografia(copia)
    r = rodar(EXCLUIR, copia, '--reaplicar')
    assert r.returncode == 0 and fotografia(copia) == antes and 'conversas: 2' in r.stdout
    r = rodar(EXCLUIR, copia, '--reaplicar', '--executar')
    assert r.returncode == 0, r.stderr
    assert {l['Chat_ID'] for l in todas_as_linhas(copia)} == {'chatOutro', 'chatAntigo'}
    assert len((copia / 'dados' / 'exclusoes_titulares.jsonl').read_text(encoding='utf-8').splitlines()) == 2


def test_sem_chave_de_telefones_recusa(base):
    (base / 'dados' / 'chave_telefones.bin').unlink()
    antes = fotografia(base)
    r = rodar(EXCLUIR, base, '--telefone', TEL_TITULAR, '--executar')
    assert r.returncode != 0 and fotografia(base) == antes
    assert not (base / 'dados' / 'chave_telefones.bin').exists()   # nunca cria uma chave nova


def test_telefone_invalido_ou_sem_alvo(base):
    assert rodar(EXCLUIR, base, '--telefone', '123').returncode != 0
    assert rodar(EXCLUIR, base).returncode != 0


def test_numero_sem_conversa_registra_o_pedido_mesmo_assim(base):
    r = rodar(EXCLUIR, base, '--telefone', '(11) 90000-0001', '--executar')
    assert r.returncode == 0 and 'conversas: 0' in r.stdout
    fim = json.loads((base / 'dados' / 'exclusoes_titulares.jsonl').read_text(encoding='utf-8').splitlines()[-1])
    assert fim['estado'] == 'concluido' and fim['contagens']['conversas'] == 0


def test_audio_so_dentro_da_pasta_de_audios(base, tmp_path):
    """Uma chave estranha no CSV nunca vira caminho fora de dados/audios."""
    fora = base / 'dados' / 'fora.ogg'
    fora.write_bytes(b'nao apagar')
    caminho = base / 'csv_processados' / 'estranho.csv'
    linha = {'Autor': 'N/D', 'Chat': 'X', 'Nº do Chat': TEL_TITULAR, 'Chat_ID': 'chatTitular1', 'Tipo': 'audio',
             'Status': 'Recebida', 'Criado em': '01-09-2026 10:00:00', 'Enviado em': '', 'Texto': '',
             'Link': 'https://chatguru-media.s3.amazonaws.com/audios/..\\fora.ogg'}  # barra invertida: P-01
    _escrever(str(caminho), [linha])
    assert rodar(EXCLUIR, base, '--telefone', TEL_TITULAR, '--executar').returncode == 0
    assert fora.exists()


# ---------- prazo de guarda ----------

def test_retencao_desligada_por_padrao(base):
    antes = fotografia(base)
    r = rodar(RETENCAO, base)
    assert r.returncode == 0 and 'desligada' in r.stdout
    assert fotografia(base) == antes


@pytest.mark.parametrize('valor', ['abc', '10', '-5'])
def test_retencao_recusa_valor_ruim(base, valor):
    antes = fotografia(base)
    r = rodar(RETENCAO, base, env={'MRMOTOS_RETENCAO_DIAS': valor})
    assert r.returncode == 2 and fotografia(base) == antes


def test_retencao_simular_so_conta(base):
    antes = fotografia(base)
    r = rodar(RETENCAO, base, '--simular', '--referencia', REF.strftime('%Y-%m-%d'), env={'MRMOTOS_RETENCAO_DIAS': '365'})
    assert r.returncode == 0, r.stderr
    assert fotografia(base) == antes
    assert 'SIMULAÇÃO' in r.stdout and 'conversas: 1' in r.stdout
    sem_dado_pessoal(r.stdout + r.stderr)


def test_retencao_apaga_conversa_sem_contato_ha_mais_que_o_prazo(base):
    velho = base / 'dados' / 'atualizacao.log.1'
    velho.write_text('log antigo', encoding='utf-8')
    novo = base / 'dados' / 'servidor.log'
    novo.write_text('log novo', encoding='utf-8')
    orfao_velho = base / 'dados' / 'audios' / 'orfao-velho.ogg'
    orfao_velho.write_bytes(b'x')
    orfao_novo = base / 'dados' / 'audios' / 'orfao-novo.ogg'
    orfao_novo.write_bytes(b'x')
    muito_antes = (REF - timedelta(days=500)).timestamp()
    for p in (velho, orfao_velho):
        os.utime(p, (muito_antes, muito_antes))
    perto = (REF - timedelta(days=2)).timestamp()
    for p in (novo, orfao_novo):
        os.utime(p, (perto, perto))
    r = rodar(RETENCAO, base, '--executar', '--referencia', REF.strftime('%Y-%m-%d'), env={'MRMOTOS_RETENCAO_DIAS': '365'})
    assert r.returncode == 0, r.stderr
    sem_dado_pessoal(r.stdout + r.stderr)
    # chatAntigo (400 dias) sai; chatTitular2 (200 dias) fica: o prazo conta do último contato
    assert {l['Chat_ID'] for l in todas_as_linhas(base)} == {'chatTitular1', 'chatTitular2', 'chatOutro'}
    audios = set(os.listdir(base / 'dados' / 'audios'))
    assert not {_chave_audio(l) for l in LINKS['chatAntigo']} & audios
    assert {_chave_audio(l) for l in LINKS['chatTitular2']} <= audios
    assert 'orfao-velho.ogg' not in audios and 'orfao-novo.ogg' in audios
    assert set(json.loads((base / 'dados' / 'classificacao_ia.json').read_text(encoding='utf-8'))) == \
        {'chatTitular1', 'chatTitular2', 'chatOutro'}
    trans = json.loads((base / 'dados' / 'transcricoes.json').read_text(encoding='utf-8'))
    assert not any('chatAntigo' in v for v in trans.values())
    assert not velho.exists() and novo.exists()
    inicio, registro = [json.loads(l) for l in (base / 'dados' / 'retencao.jsonl').read_text(encoding='utf-8').splitlines()]
    assert inicio['estado'] == 'iniciado' and len(inicio['chats']) == 1
    assert registro['estado'] == 'concluido' and registro['dias'] == 365 and registro['contagens']['conversas'] == 1
    sem_dado_pessoal(json.dumps(inicio))
    sem_dado_pessoal(json.dumps(registro))


def test_retencao_nao_mexe_em_arquivo_novo_da_caixa_de_entrada(base):
    """raw/ é a caixa de entrada do vigia: CSV com menos de um dia fica para a próxima rodada."""
    antigo_em_raw = base / 'raw' / 'ChatGuru_messages_velho.csv'
    rng = random.Random(9)
    _escrever(str(antigo_em_raw), _conversa(rng, 9, 'chatVelhoRaw', '5562900001111', 'X', 600).linhas())
    r = rodar(RETENCAO, base, '--executar', '--referencia', REF.strftime('%Y-%m-%d'), env={'MRMOTOS_RETENCAO_DIAS': '365'})
    assert r.returncode == 0, r.stderr
    assert antigo_em_raw.exists()  # acabou de chegar (mtime de agora)


def test_retencao_sem_executar_so_simula_mesmo_ligada(base):
    """Ligar o prazo (setx) não apaga nada sozinho: sem --executar, quem roda para ver só vê (2026-11-08)."""
    antes = fotografia(base)
    r = rodar(RETENCAO, base, '--referencia', REF.strftime('%Y-%m-%d'), env={'MRMOTOS_RETENCAO_DIAS': '365'})
    assert r.returncode == 0, r.stderr
    assert fotografia(base) == antes
    assert 'SIMULAÇÃO' in r.stdout and 'conversas: 1' in r.stdout and '--executar' in r.stdout
    sem_dado_pessoal(r.stdout + r.stderr)


def test_retencao_recusa_simular_e_executar_juntos(base):
    antes = fotografia(base)
    r = rodar(RETENCAO, base, '--simular', '--executar', env={'MRMOTOS_RETENCAO_DIAS': '365'})
    assert r.returncode == 2 and fotografia(base) == antes


def test_retencao_tira_a_revisao_da_classificacao_da_conversa_vencida(base):
    """dados/revisao_classificacao.json (07/11) guarda veredito e motivo por conversa: sai junto com a classificação."""
    revisao = base / 'dados' / 'revisao_classificacao.json'
    revisao.write_text(json.dumps({'versao': 1, 'itens': {'chatAntigo': {'motivo': 'inventado'},
                                                          'chatOutro': {'motivo': 'inventado'}}}), encoding='utf-8')
    simulado = rodar(RETENCAO, base, '--referencia', REF.strftime('%Y-%m-%d'), env={'MRMOTOS_RETENCAO_DIAS': '365'})
    assert 'revisao_classificacao.json: 1' in simulado.stdout
    r = rodar(RETENCAO, base, '--executar', '--referencia', REF.strftime('%Y-%m-%d'), env={'MRMOTOS_RETENCAO_DIAS': '365'})
    assert r.returncode == 0, r.stderr
    dados = json.loads(revisao.read_text(encoding='utf-8'))
    assert dados['versao'] == 1 and set(dados['itens']) == {'chatOutro'}


# ---------- de ponta a ponta com o pipeline (01 e 03 sem IA) ----------

def test_depois_da_exclusao_o_pipeline_refaz_o_painel_sem_o_titular(tmp_path):
    """Os CSV regravados continuam legíveis pelo 01 (o cache de ingestão é refeito) e o painel sai sem o titular."""
    base = sintetico.montar_base(str(tmp_path / 'projeto'))
    (tmp_path / 'projeto' / 'dados' / 'chave_telefones.bin').write_bytes(bytes(range(32)))
    alvo = sintetico.gerar_conversas(160)[0]
    procs = lambda: json.load(open(os.path.join(base, 'dados', 'conversas_processadas.json'), encoding='utf-8'))['conversas']
    assert alvo.id in {c['chat_id'] for c in procs()}
    total = len(procs())
    with open(os.path.join(base, 'dashboard', 'data.js'), encoding='utf-8') as f:
        assert alvo.id in f.read()
    r = rodar(os.path.join(base, 'scripts', 'excluir_titular.py'), base, '--telefone', alvo.telefone, '--executar')
    assert r.returncode == 0, r.stderr
    for script in ('01_preprocessar.py', '03_analisar_conversas.py'):
        feito = sintetico.rodar(base, script)
        assert feito.returncode == 0, feito.stdout[-1500:] + feito.stderr[-1500:]
    ids = {c['chat_id'] for c in procs()}
    assert alvo.id not in ids and len(ids) == total - 1
    with open(os.path.join(base, 'dashboard', 'data.js'), encoding='utf-8') as f:
        assert alvo.id not in f.read()
