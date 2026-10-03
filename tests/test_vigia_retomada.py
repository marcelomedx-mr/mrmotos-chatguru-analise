import os
import threading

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
