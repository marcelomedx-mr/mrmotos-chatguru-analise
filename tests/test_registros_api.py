import os
from types import SimpleNamespace

import pytest

from conftest import carregar


def test_tentativa_recusada_e_resposta_medida_sem_rede(projeto, monkeypatch):
    from google.genai import errors
    m = carregar(os.path.join(projeto, 'scripts', '02_classificar_ia.py'))
    eventos = []
    monkeypatch.setattr(m.operacao_local, 'registrar_uso', lambda *a, **kw: eventos.append((a, kw)))
    monkeypatch.setattr(m.time, 'sleep', lambda _: None)
    monkeypatch.delenv('MRMOTOS_SEM_IA', raising=False)
    resp = SimpleNamespace(usage_metadata=SimpleNamespace(prompt_token_count=10, candidates_token_count=2,
                           thoughts_token_count=1, cached_content_token_count=0))
    def gerar(**kwargs):
        if not eventos:
            raise errors.APIError(429, {'error': {'message': 'SEGREDO'}})
        return resp
    client = SimpleNamespace(models=SimpleNamespace(generate_content=gerar))
    monkeypatch.setattr(m, 'ler_resposta', lambda r: ({'estagio_funil': 'proposta'}, None))
    m.ECONOMIA_POR_CHAT['c1'] = 500
    m.MEMORIAS_POR_CHAT['c1'] = {'quantidade_mensagens': 20}
    assert m.chamar_uma(client, 'simulado', None, 'c1', 'Texto sintético') is resp
    assert len(eventos) == 2 and eventos[0][0][3] == 'erro'
    assert eventos[0][1]['codigo_http'] == 429 and eventos[1][1]['tentativa'] == 2
    assert eventos[1][0][2]['saida'] == 3
    assert eventos[1][1]['detalhes']['modo'] == 'incremental'
    assert eventos[1][1]['detalhes']['mensagens_analisadas'] == 20
    assert 'SEGREDO' not in str(eventos)


def test_audio_sem_medicao_e_erro_fatal_registrados(projeto, monkeypatch, tmp_path):
    from google.genai import errors
    m = carregar(os.path.join(projeto, 'scripts', '00_audios.py'))
    monkeypatch.setattr(m, 'AUDIOS_DIR', str(tmp_path))
    (tmp_path / 'sintetico.ogg').write_bytes(b'sintetico')
    monkeypatch.delenv('MRMOTOS_SEM_IA', raising=False)
    eventos = []
    monkeypatch.setattr(m.operacao_local, 'registrar_uso', lambda *a, **kw: eventos.append((a, kw)))
    client = SimpleNamespace(models=SimpleNamespace(generate_content=lambda **kw: SimpleNamespace(text='Inventado', usage_metadata=None)))
    assert m.transcrever_um(client, 'sintetico.ogg')[0] == 'Inventado'
    assert eventos[0][0][2] == {}
    def falhar(**kw):
        raise errors.APIError(403, {'error': {'message': 'SEGREDO'}})
    client.models.generate_content = falhar
    with pytest.raises(errors.APIError):
        m.transcrever_um(client, 'sintetico.ogg')
    assert len(eventos) == 2 and eventos[1][1]['codigo_http'] == 403
    assert 'Inventado' not in str(eventos) and 'SEGREDO' not in str(eventos)
