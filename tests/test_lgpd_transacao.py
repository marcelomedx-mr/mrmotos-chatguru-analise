# -*- coding: utf-8 -*-
"""Etapa 7d da spec 016: exclusão a pedido e prazo de guarda numa transação só; backup com o painel.db.

- o banco do Painel (dados/painel.db) perde a conversa em todas as coleções numa transação só, antes de qualquer
  arquivo; se ele recusar, nenhum arquivo muda;
- o pedido é registrado como 'iniciado' antes de mexer em qualquer coisa; uma execução que cai no meio é
  completada pela próxima;
- o backup leva uma cópia consistente do banco (API de backup do SQLite), conferida na restauração.
Tudo com dados inventados (tests/sintetico.py e a base de test_lgpd.py).
"""

import json
import os
import shutil
import sqlite3
import subprocess

import pytest

from conftest import carregar
from test_lgpd import (EXCLUIR, RETENCAO, REF, TEL_OUTRO, TEL_TITULAR, base, fotografia, rodar,  # noqa: F401
                       sem_dado_pessoal, todas_as_linhas)

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SENHA_TESTE = 'senha-de-teste-123'  # inventada; nunca a MRMOTOS_BACKUP_SENHA
MARCA = 'transcrição inventada de chatTitular'   # texto que só a conversa apagada tem


def _arm(nome='armazem_7d'):
    return carregar(os.path.join(RAIZ, 'armazem.py'), nome)


def _lg():
    return carregar(os.path.join(RAIZ, 'scripts', 'lgpd_comum.py'), 'lgpd_comum_7d')


def _banco_da_base(base):
    """Leva os arquivos da base inventada para o painel.db, como a migração das etapas 7a e 7b."""
    arm = _arm()
    dados = str(base / 'dados')
    arm.importar(dados)
    arm.importar_rodada(dados)
    return arm


def _chaves(base):
    conn = sqlite3.connect(str(base / 'dados' / 'painel.db'))
    try:
        return ({tuple(l) for l in conn.execute('SELECT colecao, chave FROM itens')},
                {tuple(l) for l in conn.execute('SELECT colecao, chave FROM rodada')})
    finally:
        conn.close()


def _registro(base, nome='exclusoes_titulares.jsonl'):
    return [json.loads(l) for l in (base / 'dados' / nome).read_text(encoding='utf-8').splitlines()]


def _sem_registro(foto, nome):
    """A fotografia sem o registro e sem a trava vazia (.atualizando.lock), que toda execução de verdade cria."""
    return {k: v for k, v in foto.items() if not k.endswith((nome, '.atualizando.lock'))}


# ---------- exclusão a pedido ----------

def test_exclusao_tira_a_conversa_de_todo_o_banco_e_esvazia_o_wal(base):
    _banco_da_base(base)
    itens, rodada = _chaves(base)
    assert ('retomadas', 'chatTitular1') in itens and ('classificacao', 'chatTitular2') in rodada

    r = rodar(EXCLUIR, base, '--telefone', TEL_TITULAR, '--executar')
    assert r.returncode == 0, r.stderr
    sem_dado_pessoal(r.stdout + r.stderr)
    assert 'linhas_banco' in r.stdout
    itens, rodada = _chaves(base)
    assert not [k for k in itens | rodada if k[1].startswith('chatTitular') and k[0] != 'vendas']
    assert ('vendas', 'chatTitular1') in itens                       # venda fica (obrigação legal)
    assert ('retomadas', 'chatOutro') in itens and ('classificacao', 'chatOutro') in rodada
    assert len([k for k in rodada if k[0] == 'transcricoes']) == 2   # as duas do titular saíram
    wal = base / 'dados' / 'painel.db-wal'
    assert not wal.exists() or wal.stat().st_size == 0
    assert MARCA.encode('utf-8') not in (base / 'dados' / 'painel.db').read_bytes()   # secure_delete


def test_banco_que_recusa_nao_deixa_mexer_em_nenhum_arquivo(base):
    """Banco estragado (ou travado): código 4, nenhum arquivo muda, o pedido fica 'iniciado' e é completado
    depois."""
    (base / 'dados' / 'painel.db').write_bytes(b'isto nao e um banco SQLite ' * 200)
    antes = fotografia(base)
    r = rodar(EXCLUIR, base, '--telefone', TEL_TITULAR, '--executar')
    assert r.returncode == 4, r.stdout + r.stderr
    sem_dado_pessoal(r.stdout + r.stderr)
    assert _sem_registro(fotografia(base), 'exclusoes_titulares.jsonl') == _sem_registro(antes, 'exclusoes_titulares.jsonl')
    [inicio] = _registro(base)
    assert inicio['estado'] == 'iniciado' and len(inicio['chats']) == 2

    (base / 'dados' / 'painel.db').unlink()                         # o dono acerta o banco
    r = rodar(EXCLUIR, base, '--telefone', TEL_TITULAR)              # a simulação avisa
    assert r.returncode == 0 and 'pararam no meio' in r.stdout
    r = rodar(EXCLUIR, base, '--reaplicar', '--executar')
    assert r.returncode == 0, r.stderr
    assert {l['Chat_ID'] for l in todas_as_linhas(base)} == {'chatOutro', 'chatAntigo'}
    fim = _registro(base)[-1]
    assert fim == dict(fim, estado='concluido', pedido=inicio['pedido'], completado_depois=True)


def test_queda_no_meio_e_completada_pelo_proximo_pedido(base, monkeypatch):
    """A execução cai depois de regravar os CSV: as linhas do titular já saíram, a conversa processada não. O
    próximo pedido (de outra pessoa) completa o que ficou, achando a conversa pela impressão do chat_id."""
    lg = _lg()
    b = str(base)
    chave = lg.chave_bytes(b)
    chats, numeros = lg.chats_e_numeros(lg.ler_todos(b), set(), {lg.normalizar(TEL_TITULAR)})
    lg.iniciar(b, 'exclusoes_titulares.jsonl', 'pedidoquecaiu', tipo='telefone',
               impressoes=sorted(lg.impressao_telefone(n, chave) for n in numeros),
               chats=sorted(lg.impressao_chat(c, chave) for c in chats))
    original = lg._gravar_json

    def cai(caminho, dados):
        if caminho.endswith('conversas_processadas.json'):
            raise RuntimeError('queda simulada')
        original(caminho, dados)
    monkeypatch.setattr(lg, '_gravar_json', cai)
    with pytest.raises(RuntimeError):
        lg.aplicar(b, chats, numeros, True)
    procs = lambda: [c['chat_id'] for c in json.loads((base / 'dados' / 'conversas_processadas.json').read_text(encoding='utf-8'))['conversas']]
    assert not [l for l in todas_as_linhas(base) if l['Chat_ID'].startswith('chatTitular')]
    assert 'chatTitular1' in procs()                                  # ficou pela metade

    r = rodar(EXCLUIR, base, '--telefone', TEL_OUTRO)
    assert r.returncode == 0 and 'pararam no meio' in r.stdout and 'chatTitular1' in procs()
    r = rodar(EXCLUIR, base, '--telefone', TEL_OUTRO, '--executar')
    assert r.returncode == 0, r.stderr
    sem_dado_pessoal(r.stdout + r.stderr)
    assert procs() == ['chatAntigo']
    feitos = {l['pedido']: l for l in _registro(base) if l['estado'] == 'concluido'}
    assert feitos['pedidoquecaiu']['completado_depois'] is True and len(feitos) == 2
    assert not lg.pendentes(b, 'exclusoes_titulares.jsonl')


# ---------- prazo de guarda ----------

def test_retencao_que_caiu_no_meio_e_completada_na_proxima(base, monkeypatch):
    """Sem a linha 'iniciado', a conversa que já saiu dos CSV não seria mais achada (sem último contato) e a
    classificação dela ficaria para sempre."""
    lg = _lg()
    b = str(base)
    chave = lg.chave_bytes(b)
    lg.iniciar(b, 'retencao.jsonl', 'rodadaquecaiu', dias=365, corte='2025-01-01',
               chats=[lg.impressao_chat('chatAntigo', chave)])
    original = lg._gravar_json

    def cai(caminho, dados):
        if caminho.endswith('classificacao_ia.json'):
            raise RuntimeError('queda simulada')
        original(caminho, dados)
    monkeypatch.setattr(lg, '_gravar_json', cai)
    with pytest.raises(RuntimeError):
        lg.aplicar(b, {'chatAntigo'}, set(), True)
    classif = lambda: set(json.loads((base / 'dados' / 'classificacao_ia.json').read_text(encoding='utf-8')))
    assert 'chatAntigo' not in {l['Chat_ID'] for l in todas_as_linhas(base)} and 'chatAntigo' in classif()

    r = rodar(RETENCAO, base, '--executar', '--referencia', REF.strftime('%Y-%m-%d'), env={'MRMOTOS_RETENCAO_DIAS': '365'})
    assert r.returncode == 0, r.stderr
    sem_dado_pessoal(r.stdout + r.stderr)
    assert 'chatAntigo' not in classif() and 'chatOutro' in classif()
    feitos = {l['pedido']: l for l in _registro(base, 'retencao.jsonl') if l['estado'] == 'concluido'}
    assert feitos['rodadaquecaiu']['completado_depois'] is True


def test_retencao_sem_chave_de_telefones_nao_apaga(base):
    (base / 'dados' / 'chave_telefones.bin').unlink()
    antes = fotografia(base)
    r = rodar(RETENCAO, base, '--executar', '--referencia', REF.strftime('%Y-%m-%d'), env={'MRMOTOS_RETENCAO_DIAS': '365'})
    assert r.returncode == 2 and fotografia(base) == antes


def test_retencao_tira_do_banco_tambem(base):
    _banco_da_base(base)
    r = rodar(RETENCAO, base, '--executar', '--referencia', REF.strftime('%Y-%m-%d'), env={'MRMOTOS_RETENCAO_DIAS': '365'})
    assert r.returncode == 0, r.stderr
    itens, rodada = _chaves(base)
    assert not [k for k in itens | rodada if k[1] == 'chatAntigo']
    assert ('classificacao', 'chatTitular2') in rodada


# ---------- armazem.apagar_conversas ----------

@pytest.fixture
def banco(tmp_path, monkeypatch):
    monkeypatch.setenv('MRMOTOS_PAINEL_BANCO', 'duplo')
    monkeypatch.setenv('MRMOTOS_PAINEL_RODADA', 'duplo')
    arm = _arm('armazem_7d_unidade')
    d = tmp_path / 'dados'
    d.mkdir()

    def gravar_rodada(nome, dados):
        (d / nome).write_text(json.dumps(dados), encoding='utf-8')
        arm.acertar_rodada(str(d / nome), dados)
    conversas = [{'chat_id': c} for c in ('alvo', 'alvo', 'alvo2', 'a%', 'abc')]   # 'alvo' repetido vira alvo#2
    gravar_rodada('conversas_processadas.json', {'meta': {}, 'conversas': conversas})
    gravar_rodada('classificacao_ia.json', {'alvo': {'r': MARCA}, 'alvo2': {}, 'a%': {}, 'abc': {}})
    gravar_rodada('transcricoes.json', {'audio-alvo.ogg': MARCA, 'audio-fica.ogg': 'x'})
    arm.gravar(str(d / 'retomadas.json'), {'alvo': [MARCA], 'abc': []})
    arm.gravar(str(d / 'vendas.json'), {'alvo': {'status': 'confirmada'}})
    return arm, d


def test_apagar_conversas_tira_o_alvo_e_so_ele(banco, tmp_path):
    arm, d = banco
    assert arm.apagar_conversas(str(d), {'alvo', 'a%'}, {'audio-alvo.ogg'}) == 7
    itens, rodada = _chaves(tmp_path)
    assert {k for k in rodada if k[0] == 'conversas'} == {('conversas', 'alvo2'), ('conversas', 'abc')}
    assert {k for k in rodada if k[0] == 'classificacao'} == {('classificacao', 'alvo2'), ('classificacao', 'abc')}
    assert {k for k in rodada if k[0] == 'transcricoes'} == {('transcricoes', 'audio-fica.ogg')}
    assert itens == {('retomadas', 'abc'), ('vendas', 'alvo')}       # venda fica
    assert MARCA.encode('utf-8') not in (d / 'painel.db').read_bytes()


def test_apagar_conversas_e_tudo_ou_nada(banco, tmp_path):
    """Uma falha no meio (aqui, uma trava no próprio banco) desfaz o que já tinha saído."""
    arm, d = banco
    conn = sqlite3.connect(str(d / 'painel.db'))
    conn.execute("CREATE TRIGGER trava BEFORE DELETE ON rodada WHEN old.colecao = 'transcricoes' "
                 "BEGIN SELECT RAISE(ABORT, 'falha simulada'); END")
    conn.commit()
    conn.close()
    antes = _chaves(tmp_path)
    with pytest.raises(sqlite3.Error):
        arm.apagar_conversas(str(d), {'alvo'}, {'audio-alvo.ogg'})
    assert _chaves(tmp_path) == antes


def test_apagar_conversas_sem_banco_nao_cria_um(tmp_path):
    assert _arm('armazem_7d_vazio').apagar_conversas(str(tmp_path), {'alvo'}) == 0
    assert not (tmp_path / 'painel.db').exists()


# ---------- backup ----------

def test_copiar_banco_sai_inteiro_num_arquivo_so(banco, tmp_path):
    arm, d = banco
    assert arm.copiar_banco(str(tmp_path / 'sem-banco'), str(tmp_path / 'x.db')) is None
    destino = tmp_path / 'copia' / 'painel.db'
    contagens = arm.copiar_banco(str(d), str(destino))
    assert contagens['rodada'] == 11 and contagens['itens'] == 3
    assert not (tmp_path / 'copia' / 'painel.db-wal').exists()
    conn = sqlite3.connect(str(destino))
    try:
        assert conn.execute('PRAGMA journal_mode').fetchone()[0] == 'delete'
        assert conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    finally:
        conn.close()


def test_restauracao_recusa_banco_estragado(projeto, tmp_path):
    b = carregar(os.path.join(projeto, 'backup.py'))
    pasta = tmp_path / 'restaurado' / 'dados'
    pasta.mkdir(parents=True)
    (pasta / 'classificacao_ia.json').write_text('{}', encoding='utf-8')
    assert b.validar_restaurado(str(tmp_path / 'restaurado')) == 0
    (pasta / 'painel.db').write_bytes(b'estragado ' * 500)
    with pytest.raises((ValueError, sqlite3.DatabaseError)):
        b.validar_restaurado(str(tmp_path / 'restaurado'))


SETE_ZIP = shutil.which('7z') or (r'C:\Program Files\7-Zip\7z.exe' if os.path.exists(r'C:\Program Files\7-Zip\7z.exe') else None)


@pytest.mark.skipif(not SETE_ZIP, reason='7-Zip não instalado')
def test_backup_leva_o_banco_como_dados_painel_db(projeto, tmp_path, monkeypatch):
    monkeypatch.setenv('MRMOTOS_PAINEL_BANCO', 'duplo')
    dados = os.path.join(projeto, 'dados')
    os.makedirs(dados, exist_ok=True)
    _arm('armazem_7d_backup').gravar(os.path.join(dados, 'retomadas.json'), {'c1': [], 'c2': []})
    b = carregar(os.path.join(projeto, 'backup.py'))
    arquivo = str(tmp_path / 'teste.7z')
    assert b.adicionar_banco(arquivo, SENHA_TESTE, SETE_ZIP) == os.path.join('dados', 'painel.db')
    assert not os.path.exists(os.path.join(dados, '.copia-banco-backup'))   # a cópia em claro sai
    saida = tmp_path / 'aberto'
    r = subprocess.run([SETE_ZIP, 'x', '-y', f'-p{SENHA_TESTE}', f'-o{saida}', arquivo], capture_output=True)
    assert r.returncode == 0
    conn = sqlite3.connect(str(saida / 'dados' / 'painel.db'))
    try:
        assert conn.execute("SELECT count(*) FROM itens WHERE colecao = 'retomadas'").fetchone()[0] == 2
    finally:
        conn.close()


def test_backup_sem_banco_nao_muda_nada(projeto, tmp_path):
    b = carregar(os.path.join(projeto, 'backup.py'))
    assert b.adicionar_banco(str(tmp_path / 'teste.7z'), SENHA_TESTE, 'nao-chamado') is None
