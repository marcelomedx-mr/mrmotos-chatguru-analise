# -*- coding: utf-8 -*-
"""Áudio do Instagram (SellFlux): o link não tem nome de arquivo, a chave é 'ig_<asset_id>' e o arquivo é gravado
sem extensão. O 00_audios tem de transcrevê-lo como os do WhatsApp (specs/010, producao.md, item 3) e mandar o tipo
certo ao Gemini (não é OGG). Revisão de 2026-11-08. Sem IA: a transcrição é trocada por uma função falsa."""

import importlib.util
import os
import sys
import types

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
import armazem  # noqa: E402


def _audios():
    spec = importlib.util.spec_from_file_location('audios_ig', os.path.join(BASE, 'scripts', '00_audios.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _pasta(tmp_path, monkeypatch, audios):
    pasta = tmp_path / 'audios'
    pasta.mkdir()
    (pasta / 'a1b2c3.ogg').write_bytes(b'OggS' + b'\x00' * 64)
    (pasta / 'ig_2222').write_bytes(b'ID3' + b'\x00' * 64)
    (pasta / 'ig_3333.4321.part').write_bytes(b'ID3')        # download em andamento: fica de fora
    (pasta / 'b4c5d6.ogg.4321.part').write_bytes(b'OggS')
    monkeypatch.setattr(audios, 'AUDIOS_DIR', str(pasta))
    monkeypatch.setattr(audios, 'TRANSCRICOES_PATH', str(tmp_path / 'transcricoes.json'))
    return pasta


def test_estimativa_conta_o_audio_do_instagram(tmp_path, monkeypatch, capsys):
    audios = _audios()
    _pasta(tmp_path, monkeypatch, audios)
    audios.transcrever(estimar=True)
    saida = capsys.readouterr().out
    assert 'Áudios baixados: 2 ' in saida and 'pendentes: 2 ' in saida


def test_audio_do_instagram_e_transcrito(tmp_path, monkeypatch):
    audios = _audios()
    _pasta(tmp_path, monkeypatch, audios)
    feitos = []

    def transcrever_falso(client, chave):
        feitos.append(chave)
        return 'Quero ver a moto', 0, 0

    monkeypatch.setattr(audios, 'transcrever_um', transcrever_falso)
    monkeypatch.setenv('GEMINI_API_KEY', 'x')
    genai = types.ModuleType('google.genai')
    genai.Client = lambda: object()
    google = types.ModuleType('google')
    google.genai = genai
    monkeypatch.setitem(sys.modules, 'google', google)
    monkeypatch.setitem(sys.modules, 'google.genai', genai)

    assert audios.transcrever() == 0
    assert sorted(feitos) == ['a1b2c3.ogg', 'ig_2222']
    assert set(armazem.ler_rodada(audios.TRANSCRICOES_PATH, {})) == {'a1b2c3.ogg', 'ig_2222'}


def test_tipo_do_audio_pelos_primeiros_bytes():
    audios = _audios()
    assert audios.tipo_do_audio(b'OggS\x00\x02') == 'audio/ogg'
    assert audios.tipo_do_audio(b'ID3\x04\x00') == 'audio/mpeg'
    assert audios.tipo_do_audio(b'\xff\xfb\x90\x00') == 'audio/mpeg'
    assert audios.tipo_do_audio(b'\x00\x00\x00\x20ftypM4A \x00') == 'audio/mp4'
    assert audios.tipo_do_audio(b'') == 'audio/ogg'            # desconhecido: como antes
    assert audios.tipo_do_audio(b'\x1aE\xdf\xa3') == 'audio/ogg'
