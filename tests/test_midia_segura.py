# -*- coding: utf-8 -*-
"""Auditoria P-01/P-02/P-03 (01/11/2026): link de mídia vindo de cliente não grava fora de dados/audios,
não baixa de host qualquer, não segue redirecionamento para fora e não aceita arquivo gigante."""

import importlib.util
import io
import os
import sys

import pytest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
import midia_segura as ms  # noqa: E402


def _script(nome):
    spec = importlib.util.spec_from_file_location(nome[:-3].replace("0", "m", 1), os.path.join(BASE, "scripts", nome))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.mark.parametrize("url", [
    "https://lookaside.fbsbx.com/ig_messaging_cdn/?asset_id=1",
    "https://scontent-gru2-1.cdninstagram.com/v/a.mp4",
    "https://video.xx.fbcdn.net/v/a.mp4",
    "https://zapguruusers.s3.amazonaws.com/audios/0a1b.ogg?X-Amz-Date=1",
])
def test_hosts_conhecidos_passam(url):
    assert ms.host_permitido(url)


@pytest.mark.parametrize("url", [
    "https://evilcdninstagram.com/x.ogg",             # sem fronteira de ponto
    "https://cdninstagram.com.evil.com/x.ogg",
    "https://cdninstagram.com/x.ogg",                  # domínio raiz não é CDN
    "http://lookaside.fbsbx.com/x",                    # só https
    "https://lookaside.fbsbx.com:8443/x",
    "https://user@lookaside.fbsbx.com/x",
    "https://127.0.0.1/x", "https://localhost/x",
    "https://outro-bucket.s3.amazonaws.com/x.ogg",
    "", "nada",
])
def test_hosts_estranhos_sao_recusados(url):
    assert not ms.host_permitido(url)


@pytest.mark.parametrize("nome", ["..\\..\\scripts\\json.py", "../x", ".oculto", "a/b", "a\\b", "", "x" * 300, "c:x"])
def test_nome_que_sai_da_pasta_e_recusado(tmp_path, nome):
    with pytest.raises(ms.MidiaRecusada):
        ms.caminho_na_pasta(str(tmp_path), nome)


def test_nome_normal_fica_na_pasta(tmp_path):
    assert ms.caminho_na_pasta(str(tmp_path), "0a1b2c3d.ogg") == os.path.join(os.path.realpath(tmp_path), "0a1b2c3d.ogg")


def test_chave_do_audio_com_barra_invertida_vira_vazia():
    audios = _script("00_audios.py")
    assert audios.chave_audio("https://x.cdninstagram.com/..\\..\\scripts\\json.py") == ""
    assert audios.chave_audio("https://zapguruusers.s3.amazonaws.com/audios/0a1b2c3d.ogg?sig=1") == "0a1b2c3d.ogg"
    assert audios.chave_audio("https://lookaside.fbsbx.com/ig_messaging_cdn/?asset_id=2222&sig=x") == "ig_2222"


def test_baixar_um_nao_vai_a_host_estranho_nem_grava_fora(tmp_path, monkeypatch):
    audios = _script("00_audios.py")
    monkeypatch.setattr(audios, "AUDIOS_DIR", str(tmp_path))
    chamou = []
    monkeypatch.setattr(ms.urllib.request, "urlopen", lambda *a, **k: chamou.append(a))
    with pytest.raises(ms.MidiaRecusada):
        audios.baixar_um("json.py", "https://evilcdninstagram.com/json.py")
    with pytest.raises(ms.MidiaRecusada):
        audios.baixar_um("..\\fora.py", "https://x.cdninstagram.com/..\\fora.py")
    assert chamou == [] and os.listdir(tmp_path) == []


class _Resposta(io.BytesIO):
    def __init__(self, dados, tipo="audio/ogg", url="https://x.cdninstagram.com/a", tamanho=None):
        super().__init__(dados)
        self.headers = {"Content-Type": tipo}
        if tamanho:
            self.headers["Content-Length"] = str(tamanho)
        self._url = url

    def geturl(self):
        return self._url


def test_arquivo_grande_tipo_de_pagina_e_destino_estranho_sao_recusados(monkeypatch):
    monkeypatch.setattr(ms, "LIMITE_BYTES", 10)
    url = "https://lookaside.fbsbx.com/a"
    assert ms.baixar(url, abrir=lambda r, timeout: _Resposta(b"123")) == b"123"
    for resp in (_Resposta(b"x" * 11), _Resposta(b"1", tamanho=999), _Resposta(b"<html>", tipo="text/html"),
                 _Resposta(b"1", url="https://127.0.0.1/a")):
        with pytest.raises(ms.MidiaRecusada):
            ms.baixar(url, abrir=lambda r, timeout, resp=resp: resp)


def test_redirecionamento_para_fora_e_recusado():
    h = ms._ConfereRedirecionamento()
    with pytest.raises(ms.MidiaRecusada):
        h.redirect_request(None, None, 302, "", {}, "https://192.168.0.1/admin")


def test_leitor_do_sellflux_nao_trata_host_parecido_como_midia():
    sf = _script("00s_sellflux.py")
    assert not sf.RE_MIDIA.match("https://evilcdninstagram.com/a.ogg")
    assert not sf.RE_MIDIA.match("https://evilfbcdn.net/a.ogg")
    assert sf.RE_MIDIA.match("https://scontent.cdninstagram.com/a.ogg")
    assert sf.RE_MIDIA.match("https://lookaside.fbsbx.com/ig_messaging_cdn/?asset_id=1")


def test_tipo_do_link_nao_consulta_host_estranho():
    sf = _script("00s_sellflux.py")
    chamadas = []
    cliente = sf.ClienteSellFlux("segredo", executar=lambda *a, **k: chamadas.append(a))
    assert cliente.tipo_do_link("https://evilcdninstagram.com/a") is None
    assert chamadas == []


def test_etapas_rodam_sem_a_pasta_do_script_no_caminho():
    """Defesa extra: um .py plantado na pasta de scripts não substitui módulo da biblioteca padrão."""
    for arquivo in ("atualizar.py", "vigiar.py"):
        texto = open(os.path.join(BASE, arquivo), encoding="utf-8").read()
        assert "[sys.executable, caminho" not in texto and '[sys.executable, os.path.join(BASE, "scripts"' not in texto, arquivo
