import os
import subprocess
import sys
import textwrap
import threading
import time

from conftest import carregar


def test_saude_do_vigia_nao_confunde_sucesso_antigo_com_monitor_ativo(projeto, monkeypatch):
    m = carregar(os.path.join(projeto, 'vigiar.py'))
    assert m.monitoramento()['estado'] == 'parado'
    m.marcar_monitoramento('monitorando')
    assert m.monitoramento()['estado'] == 'monitorando'
    monkeypatch.setattr(m.time, 'monotonic', lambda: m._monitoramento['monotonic'] + 90)
    assert m.monitoramento()['estado'] == 'sem_informacao'


def test_trava_temporariamente_ocupada_nao_desliga_vigia(projeto, monkeypatch):
    m = carregar(os.path.join(projeto, 'vigiar.py'))
    trava = object()
    tentativas, avisos = [], []

    def tentar(caminho):
        tentativas.append(caminho)
        return trava if len(tentativas) == 3 else None

    monkeypatch.setattr(m._atualizar, 'travar', tentar)
    monkeypatch.setattr(m.time, 'sleep', lambda _: None)
    assert m.aguardar_trava(avisar=avisos.append) is trava
    assert len(tentativas) == 3 and len(avisos) == 1


def test_parada_durante_espera_nao_processa_csvs(projeto, monkeypatch):
    m = carregar(os.path.join(projeto, 'vigiar.py'))
    parar = threading.Event()
    chamadas = []

    def ocupado(caminho):
        chamadas.append(caminho)
        parar.set()
        return None

    monkeypatch.setattr(m._atualizar, 'travar', ocupado)
    monkeypatch.setattr(m, 'csvs_prontos', lambda: (_ for _ in ()).throw(AssertionError('Leu CSV sem trava')))
    m.vigiar(parar=parar, avisar=lambda _: None)
    assert len(chamadas) == 1


def test_processo_travado_e_encerrado_com_os_filhos(projeto, tmp_path):
    """Rodada que não termina não prende a vigia, e o script aberto por ela não fica órfão gravando."""
    m = carregar(os.path.join(projeto, 'vigiar.py'))
    marca = tmp_path / 'neto_gravou.txt'
    neto = f"import time; time.sleep(2); open({str(marca)!r}, 'w').write('x')"
    pai = textwrap.dedent(f"""
        import subprocess, sys, time
        subprocess.Popen([sys.executable, '-c', {neto!r}])
        print('começou', flush=True)
        time.sleep(60)
    """)
    inicio = time.monotonic()
    proc = m.executar([sys.executable, '-c', pai], 1, env=dict(os.environ, PYTHONIOENCODING='utf-8'))
    assert time.monotonic() - inicio < 15
    assert proc.returncode == m.EXPIROU
    assert 'começou' in proc.stdout and 'passou de' in proc.stderr
    time.sleep(3)
    assert not marca.exists()


def test_rodada_interrompida_fica_registrada_como_falha(projeto, monkeypatch):
    m = carregar(os.path.join(projeto, 'vigiar.py'))
    monkeypatch.setattr(m, 'executar', lambda args, limite, **kw:
                        subprocess.CompletedProcess(args, m.EXPIROU, 'etapa 2 de 5\n', '[vigia] encerrado\n'))
    assert m.rodar_atualizacao([], avisar=lambda _: None) is False
    status = m.ler_status()
    assert status['em_andamento'] is False and status['ok'] is False
    assert status['resumo'].startswith('Interrompida pela vigia')
