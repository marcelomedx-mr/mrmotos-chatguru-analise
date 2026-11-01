# -*- coding: utf-8 -*-
"""Segurança do backup.py (auditoria 015: T-09, T-11, T-12 e P-06), com a base inventada e a senha de teste.

- a senha vai ao 7-Zip pela entrada padrão, nunca na linha de comando (T-09);
- scratch/restauracao-* com a marca de posse do script é limpa no começo do teste seguinte (T-11);
- o rodízio só apaga numa pasta marcada pelo backup.py, arquivo comum e nome no padrão (T-12);
- o destino secundário tem a mesma poda do principal (P-06).
"""

import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timedelta

import pytest

from conftest import carregar
import sintetico

SENHA_TESTE = 'senha-de-teste-123'  # inventada; nunca a MRMOTOS_BACKUP_SENHA
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def m(projeto):
    return carregar(os.path.join(projeto, 'backup.py'))


def _backups(pasta, n, inicio=datetime(2026, 1, 4, 3, 0)):
    os.makedirs(pasta, exist_ok=True)
    feitos = []
    for i in range(n):
        p = os.path.join(pasta, f"mrmotos_chatguru_{inicio + timedelta(days=7 * i):%Y-%m-%d_%H%M}.7z")
        with open(p, 'wb') as f:
            f.write(b'cifrado inventado')
        feitos.append(p)
    return feitos


# ---------- T-12 e P-06 ----------

def test_poda_so_com_marca(m, tmp_path):
    pasta = str(tmp_path / 'E')
    feitos = _backups(pasta, m.MANTER + 2)
    assert m.podar(pasta) == (0, 2)                      # sem a marca do backup.py: recusa
    assert all(os.path.exists(p) for p in feitos)
    m.marcar_destino(pasta, 'teste')
    assert m.podar(pasta) == (2, 0)
    assert [os.path.exists(p) for p in feitos] == [False, False] + [True] * m.MANTER


def test_poda_recusa_nome_fora_do_padrao_link_e_marca_de_outro(m, tmp_path):
    pasta = str(tmp_path / 'E')
    _backups(pasta, m.MANTER)
    estranho = os.path.join(pasta, 'mrmotos_chatguru_planilha.7z')
    open(estranho, 'wb').close()
    with open(os.path.join(pasta, m.MARCA_DESTINO), 'w', encoding='utf-8') as f:
        json.dump({'dono': 'backup_drive.py'}, f)   # marca de outro script
    assert m.podar(pasta) == (0, 0) and os.path.exists(estranho)   # fora do padrão: nem entra na conta
    assert m._recusa_apagar(pasta, os.path.join(pasta, 'mrmotos_chatguru_2026-01-04_0300.7z'))
    assert m._recusa_apagar(os.path.splitdrive(pasta)[0] + os.sep,
                            os.path.splitdrive(pasta)[0] + os.sep + 'mrmotos_chatguru_2026-01-04_0300.7z')


def test_destino_novo_ganha_marca_existente_nao(m, tmp_path):
    novo = str(tmp_path / 'novo')
    m.preparar_destino(novo)
    assert m._marca_valida(novo)
    velho = str(tmp_path / 'velho')
    _backups(velho, 1)
    m.preparar_destino(velho)
    assert not m._marca_valida(velho)


def test_secundario_tem_a_mesma_poda(m, tmp_path):
    secundario = str(tmp_path / 'segundo')
    m.preparar_destino(secundario)                     # pasta nova: marcada pelo script
    antigos = _backups(secundario, m.MANTER)
    arquivo = tmp_path / 'principal' / 'mrmotos_chatguru_2027-01-03_0300.7z'
    arquivo.parent.mkdir()
    arquivo.write_bytes(b'backup novo inventado')
    m.copiar_secundario(str(arquivo), secundario)
    restantes = sorted(n for n in os.listdir(secundario) if n.endswith('.7z'))
    assert len(restantes) == m.MANTER and restantes[-1] == arquivo.name
    assert not os.path.exists(antigos[0])


def test_adotar_destino(m, tmp_path, monkeypatch, capsys):
    principal, secundario = str(tmp_path / 'E'), str(tmp_path / 'F')
    _backups(principal, 2)
    _backups(secundario, 1)
    monkeypatch.setenv('MRMOTOS_BACKUP_DESTINO_SECUNDARIO', secundario)
    monkeypatch.setattr(sys, 'argv', ['backup.py', '--destino', principal, '--adotar-destino'])
    m.main()
    assert m._marca_valida(principal) and m._marca_valida(secundario)
    saida = capsys.readouterr().out
    assert principal in saida and secundario in saida


# ---------- T-11 ----------

def _sobra(scratch, nome, marca):
    p = os.path.join(scratch, nome)
    os.makedirs(os.path.join(p, 'dados'))
    with open(os.path.join(p, 'dados', 'transcricoes.json'), 'w', encoding='utf-8') as f:
        f.write('{}')
    if marca is not None:
        with open(os.path.join(p, '.mrmotos-backup-temp'), 'w', encoding='utf-8') as f:
            json.dump(marca, f)
    return p


def test_limpa_sobras_de_restauracao_com_marca(m, projeto):
    scratch = os.path.join(projeto, 'scratch')
    morta = {'dono': 'backup.py', 'pid': 999_999_999, 'criado_em': '2026-10-01T03:00:00'}
    a = _sobra(scratch, 'restauracao-abc', morta)
    b = _sobra(scratch, 'restauracao-semmarca', None)
    c = _sobra(scratch, 'restauracao-viva', {'dono': 'backup.py', 'pid': os.getppid(),
                                             'criado_em': datetime.now().isoformat(timespec='seconds')})
    d = _sobra(scratch, 'outra-coisa', morta)
    assert m.limpar_sobras() == {'apagadas': 1, 'recusadas': 2}
    assert not os.path.exists(a) and os.path.exists(b) and os.path.exists(c) and os.path.exists(d)


# ---------- T-09 ----------

def test_senha_nao_vai_na_linha_de_comando(m, monkeypatch):
    chamadas = []

    def falso(args, **kw):
        chamadas.append((args, kw))
        return subprocess.CompletedProcess(args, 0, b'', b'')

    monkeypatch.setattr(m.subprocess, 'run', falso)
    m.rodar_7zip('7z.exe', SENHA_TESTE, ['t', 'a.7z'])
    m.rodar_7zip('7z.exe', SENHA_TESTE, ['a', '-t7z', 'a.7z', '@lista.txt'])
    for args, kw in chamadas:
        assert not any(SENHA_TESTE in a for a in args)
        assert SENHA_TESTE.encode() in kw['input']
    assert '-p' not in chamadas[0][0] and '-p' in chamadas[1][0]


def test_nenhum_7zip_com_senha_na_linha_no_codigo():
    with open(os.path.join(RAIZ, 'backup.py'), encoding='utf-8') as f:
        codigo = f.read()
    assert codigo.count("f'-p{senha}'") + codigo.count('f"-p{senha}"') == 1   # só o caminho de exceção (fora da OEM)


# ---------- de ponta a ponta (7-Zip de verdade, base inventada) ----------

@pytest.mark.skipif(not (shutil.which('7z') or os.path.exists(r'C:\Program Files\7-Zip\7z.exe')),
                    reason='7-Zip não instalado')
def test_backup_completo_com_secundario_e_poda(tmp_path, monkeypatch):
    base = sintetico.montar_base(str(tmp_path / 'projeto'))
    b = carregar(os.path.join(base, 'backup.py'))
    principal, secundario = str(tmp_path / 'E'), str(tmp_path / 'F')
    b.preparar_destino(principal)
    b.preparar_destino(secundario)
    _backups(principal, b.MANTER)
    _backups(secundario, b.MANTER + 1)
    monkeypatch.setenv('MRMOTOS_BACKUP_SENHA', SENHA_TESTE)
    monkeypatch.setenv('MRMOTOS_BACKUP_DESTINO_SECUNDARIO', secundario)
    nome = b.fazer_backup(principal, SENHA_TESTE, b.achar_7zip())
    for pasta in (principal, secundario):
        nomes = sorted(n for n in os.listdir(pasta) if n.endswith('.7z'))
        assert len(nomes) == b.MANTER and nomes[-1] == os.path.basename(nome)
    with open(os.path.join(base, 'dados', 'backup_restauracao.json'), encoding='utf-8') as f:
        assert json.load(f)['ok']
    scratch = os.path.join(base, 'scratch')
    assert not os.path.isdir(scratch) or not [n for n in os.listdir(scratch) if n.startswith('restauracao-')]
    # o arquivo abre com a senha passada do jeito antigo
    assert subprocess.run([b.achar_7zip(), 't', f'-p{SENHA_TESTE}', nome], capture_output=True).returncode == 0
