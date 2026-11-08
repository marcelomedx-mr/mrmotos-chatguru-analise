# -*- coding: utf-8 -*-
"""scripts/limpar_uso_de_teste.py: tira do registro de uso da IA as linhas que os testes gravaram nele.
Tudo sobre um uso_tokens.jsonl inventado numa pasta temporária."""

import json
import os
import subprocess
import sys

import pytest

from conftest import carregar

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(RAIZ, "scripts", "limpar_uso_de_teste.py")


@pytest.fixture
def limpar():
    return carregar(SCRIPT, "limpar_uso_de_teste")


def linha(modelo, tipo="classificacao", resultado="valida", referencia="c1", **extra):
    return json.dumps(dict({"evento": f"{modelo}-{tipo}-{referencia}-{resultado}", "execucao": "x",
                            "em": "2026-10-02T12:00:00", "tipo": tipo, "modelo": modelo, "resultado": resultado,
                            "referencia": referencia, "tokens": {}, "economia_chars_estimada": 0}, **extra),
                      ensure_ascii=False)


@pytest.fixture
def registro(tmp_path, limpar):
    """Registro com linhas reais (modelo do 02 e do 00_audios, e outro Gemini), de teste ("m", "modelo",
    "simulado"), uma interrompida e uma sem modelo. Fim de linha do Windows, como o open('a') grava."""
    real = sorted(limpar.modelos_reais())[0]
    linhas = [linha(real, tokens={"entrada": 100, "saida": 10}), linha("m", referencia="a"),
              linha(real, tipo="audio"), linha("m", tipo="lote_envio", referencia=None), '{"evento": "cort',
              linha("gemini-2.5-flash"), linha("modelo", resultado="erro", referencia="b"), linha("simulado"),
              json.dumps({"evento": "sem-modelo", "tipo": "classificacao"})]
    caminho = tmp_path / "dados" / "uso_tokens.jsonl"
    caminho.parent.mkdir()
    caminho.write_bytes(("\r\n".join(linhas) + "\r\n").encode("utf-8"))
    return caminho


def rodar(*args):
    return subprocess.run([sys.executable, "-P", SCRIPT, *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=dict(os.environ, PYTHONIOENCODING="utf-8"), timeout=60)


def test_modelos_reais_sao_os_do_02_e_do_00_audios(limpar, projeto):
    pytest.importorskip("google.genai")
    ia = carregar(os.path.join(projeto, "scripts", "02_classificar_ia.py"), "classificar_limpeza")
    audios = carregar(os.path.join(projeto, "scripts", "00_audios.py"), "audios_limpeza")
    assert {ia.MODELO_PADRAO, audios.MODELO} == limpar.modelos_reais()


def test_linha_de_teste_e_modelo_que_o_projeto_nunca_usou(limpar):
    reais = limpar.modelos_reais()
    real = sorted(reais)[0]
    assert all(limpar.linha_de_teste({"modelo": m}, reais) for m in ("m", "modelo", "simulado", "outro", ""))
    assert not limpar.linha_de_teste({"modelo": real}, reais)
    assert not limpar.linha_de_teste({"modelo": "gemini-2.5-flash"}, reais), "outro Gemini (--modelo) é custo real"
    assert not limpar.linha_de_teste({"tipo": "audio"}, reais), "sem modelo: na dúvida, fica"
    assert not limpar.linha_de_teste(["m"], reais)


def test_sem_confirmar_so_conta_e_nao_muda_nada(registro):
    antes = registro.read_bytes()
    data = os.stat(registro).st_mtime_ns
    r = rodar("--arquivo", str(registro))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Linhas no arquivo: 9" in r.stdout and "Linhas de teste:   4" in r.stdout and "Ficam:             5" in r.stdout
    assert "Simulação: nada foi alterado" in r.stdout
    assert registro.read_bytes() == antes and os.stat(registro).st_mtime_ns == data
    assert os.listdir(registro.parent) == ["uso_tokens.jsonl"]   # nem cópia, nem trava, nem temporário


def test_confirmar_guarda_copia_e_reescreve_so_com_as_reais(registro, limpar):
    antes = registro.read_bytes()
    r = rodar("--arquivo", str(registro), "--confirmar")
    assert r.returncode == 0, r.stdout + r.stderr
    ficaram = registro.read_bytes().split(b"\r\n")[:-1]

    def modelo(texto):
        try:
            return json.loads(texto).get("modelo")
        except ValueError:
            return "(interrompida)"
    real = sorted(limpar.modelos_reais())[0]
    # na ordem de antes; a interrompida e a sem modelo ficam
    assert [modelo(l) for l in ficaram] == [real, real, "(interrompida)", "gemini-2.5-flash", None]
    assert all(l in antes for l in ficaram) and registro.read_bytes().endswith(b"\r\n")   # bytes originais
    copias = [n for n in os.listdir(registro.parent) if n.startswith("uso_tokens.jsonl.antes-limpeza-")]
    assert len(copias) == 1 and (registro.parent / copias[0]).read_bytes() == antes
    assert not [n for n in os.listdir(registro.parent) if n.endswith(".tmp")]
    # De novo: nada a limpar, nenhuma cópia nova
    r = rodar("--arquivo", str(registro), "--confirmar")
    assert r.returncode == 0 and "Nada a limpar" in r.stdout
    assert len([n for n in os.listdir(registro.parent) if ".antes-limpeza-" in n]) == 1


def test_confirmar_com_atualizacao_rodando_nao_mexe_em_nada(registro, projeto):
    """A mesma trava do atualizar.py: com ela tomada (aqui por este processo), sai com OCUPADO."""
    atualizar = carregar(os.path.join(projeto, "atualizar.py"), "atualizar_trava_teste")
    antes = registro.read_bytes()
    trava = atualizar.travar(str(registro.parent / ".atualizando.lock"))
    assert trava is not None
    try:
        r = rodar("--arquivo", str(registro), "--confirmar")
    finally:
        trava.close()
    assert r.returncode == atualizar.OCUPADO, r.stdout + r.stderr
    assert registro.read_bytes() == antes
    assert not [n for n in os.listdir(registro.parent) if ".antes-limpeza-" in n or n.endswith(".tmp")]


def test_arquivo_que_nao_existe(tmp_path):
    r = rodar("--arquivo", str(tmp_path / "nao_existe.jsonl"))
    assert r.returncode == 1 and "não encontrado" in r.stdout


def test_contar_de_teste_para_a_guarda(registro, limpar, tmp_path):
    assert limpar.contar_de_teste(str(registro)) == 4
    assert limpar.contar_de_teste(str(tmp_path / "nao_existe.jsonl")) is None
