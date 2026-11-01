# -*- coding: utf-8 -*-
"""O sandbox do redesign não pode servir por HTTP as cópias de dados e logins (pastas com `_`)."""

import os

import pytest

import servidor_sandbox


@pytest.mark.parametrize("caminho", [
    "/_dados_teste/painel_usuarios.json",
    "/_dados_sintetico/vendas.json",
    "/_base_sintetica/dashboard/data.js",
    "/%5fdados_teste/painel_usuarios.json",
    "/%5Fdados_teste/painel_usuarios.json",
    "/vendor/../_dados_teste/vendas.json",
    "/vendor/..%2f_dados_teste/vendas.json",
    "/vendor%5c_dados_teste/vendas.json",
    "/_dados_teste/vendas.json?v=1",
])
def test_pastas_com_sublinhado_nao_sao_servidas(caminho):
    assert servidor_sandbox.caminho_privado(caminho)


@pytest.mark.parametrize("caminho", ["/", "/index.html", "/style.css?v=2", "/vendor/chart.umd.min.js", "/data.js"])
def test_arquivos_do_painel_continuam_servidos(caminho):
    assert not servidor_sandbox.caminho_privado(caminho)


def test_translate_path_de_pasta_privada_cai_em_arquivo_inexistente():
    handler = servidor_sandbox.SandboxHandler.__new__(servidor_sandbox.SandboxHandler)
    handler.directory = servidor_sandbox.SANDBOX_DIR
    destino = handler.translate_path("/_dados_teste/painel_usuarios.json")
    assert not os.path.exists(destino)
    assert "_dados_teste" not in destino


# ── Conversas do SellFlux juntadas às da produção, só no sandbox (spec 010) ─────────────────────────────────────

import json  # noqa: E402
import subprocess  # noqa: E402

from conftest import carregar  # noqa: E402


def _js(caminho, variavel, dados):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(f"// teste\n{variavel} = {json.dumps(dados)};\n")


def _ler(caminho, marcador=None):
    with open(caminho, encoding="utf-8") as f:
        return servidor_sandbox._objeto_js(f.read(), marcador)


@pytest.fixture
def sellflux_sandbox(tmp_path, monkeypatch):
    producao, base = tmp_path / "dashboard", tmp_path / "_base_sellflux"
    _js(str(producao / "data.js"), "const DASHBOARD_DATA", {
        "meta": {"data_referencia_iso": "2026-10-20T10:00", "total_conversas": 1}, "estoque": {"itens": ["moto"]},
        "templates_retomada": [{"texto": "t"}], "conversas": [{"id": "a1", "nome": "Cliente WhatsApp"}]})
    _js(str(producao / "mensagens.js"), "window.MENSAGENS", {"a1": [{"texto": "oi"}]})
    _js(str(base / "dashboard" / "data.js"), "const DASHBOARD_DATA", {
        "meta": {"data_referencia_iso": "2026-10-29T14:00"}, "estoque": {}, "conversas": [{"id": "sf_101", "nome": "Lead Instagram"}]})
    _js(str(base / "dashboard" / "mensagens.js"), "window.MENSAGENS", {"sf_101": [{"texto": "vi no insta"}]})
    os.makedirs(base / "dados")
    with open(base / "dados" / "sellflux_estado.json", "w", encoding="utf-8") as f:
        json.dump({"versao": 1, "varredura_em": "2026-10-29T17:00:00Z", "ultima_falha": None, "conversas": {"101": {}}}, f)
    monkeypatch.setattr(servidor_sandbox, "SELLFLUX_BASE", str(base))
    monkeypatch.setattr(servidor_sandbox, "ORIGEM_DASHBOARD_DIR", str(producao))
    monkeypatch.setattr(servidor_sandbox, "REAL_DASHBOARD_DIR", str(base / "juntado"))
    monkeypatch.setitem(servidor_sandbox._juntado, "assinatura", None)
    return producao, base


def test_sandbox_junta_as_conversas_e_mensagens_do_sellflux_as_da_producao(sellflux_sandbox):
    producao, base = sellflux_sandbox
    servidor_sandbox.garantir_juntado()
    dados = _ler(base / "juntado" / "data.js")
    assert [c["id"] for c in dados["conversas"]] == ["a1", "sf_101"]
    assert dados["estoque"] == {"itens": ["moto"]} and dados["templates_retomada"] == [{"texto": "t"}]   # da produção
    assert dados["meta"]["data_referencia_iso"] == "2026-10-29T14:00" and dados["meta"]["total_conversas"] == 2
    assert dados["meta"]["sellflux"]["lido_em"] == "2026-10-29T17:00:00Z" and dados["meta"]["sellflux"]["falha"] is None
    assert set(_ler(base / "juntado" / "mensagens.js", "window.MENSAGENS")) == {"a1", "sf_101"}
    # A produção não muda
    assert [c["id"] for c in _ler(producao / "data.js")["conversas"]] == ["a1"]


def test_sandbox_refaz_a_juncao_quando_uma_fonte_muda(sellflux_sandbox):
    producao, base = sellflux_sandbox
    servidor_sandbox.garantir_juntado()
    _js(str(base / "dashboard" / "data.js"), "const DASHBOARD_DATA", {
        "meta": {}, "conversas": [{"id": "sf_101"}, {"id": "sf_102", "nome": "Outro lead, com o nome mais comprido"}]})
    servidor_sandbox.garantir_juntado()
    assert [c["id"] for c in _ler(base / "juntado" / "data.js")["conversas"]] == ["a1", "sf_101", "sf_102"]


def test_sandbox_mostra_a_falha_do_sellflux_e_segue_com_a_producao(sellflux_sandbox):
    producao, base = sellflux_sandbox
    os.remove(base / "dashboard" / "data.js")
    with open(base / "dados" / "sellflux_estado.json", "w", encoding="utf-8") as f:
        json.dump({"versao": 1, "varredura_em": None, "conversas": {},
                   "ultima_falha": {"em": "2026-10-29T17:10:00Z", "motivo": "chatList: Chave não encontrada"}}, f)
    servidor_sandbox.garantir_juntado()
    dados = _ler(base / "juntado" / "data.js")
    assert [c["id"] for c in dados["conversas"]] == ["a1"]
    assert dados["meta"]["sellflux"]["falha"]["motivo"] == "chatList: Chave não encontrada"


def test_sem_sellflux_o_sandbox_fica_como_antes(tmp_path, monkeypatch):
    monkeypatch.setattr(servidor_sandbox, "SELLFLUX_BASE", None)
    servidor_sandbox.garantir_juntado()     # não faz nada e não cria pasta
    assert not os.listdir(tmp_path)


def test_rodada_da_base_nao_roda_a_ia_paga_nem_toca_no_projeto(tmp_path):
    rodada = carregar(os.path.join(os.path.dirname(servidor_sandbox.__file__), "scripts", "sandbox_sellflux.py"), "sandbox_sf")
    base = str(tmp_path / "_base_sellflux")
    chamadas = []

    def executar(args, **kw):
        chamadas.append((args, kw))
        if args[1].endswith("00s_sellflux.py"):
            os.makedirs(os.path.join(base, "raw"), exist_ok=True)
            open(os.path.join(base, "raw", "SellFlux_juntado_2026-10-29T14h00m00s.csv"), "w").close()
            return subprocess.CompletedProcess(args, 10, "   [OK] 3 mensagem(ns) nova(s) em 1 conversa(s)\n", "")
        return subprocess.CompletedProcess(args, 0, "", "")

    assert rodada.rodar(base, executar=executar, avisar=lambda m: None) == 10
    scripts = [os.path.basename(a[1]) for a, _ in chamadas]
    assert scripts == ["00s_sellflux.py", "01_preprocessar.py", "03_analisar_conversas.py"]   # sem o 02
    leitor = chamadas[0][0]
    assert leitor[leitor.index("--base") + 1] == os.path.abspath(base)
    assert all(kw["env"].get("MRMOTOS_SEM_IA") == "1" and "MRMOTOS_ESTOQUE_FONTE" not in kw["env"] for _, kw in chamadas)
    assert all(os.path.abspath(a[1]).startswith(os.path.abspath(base)) for a, _ in chamadas[1:])   # 01 e 03 da base

    chamadas.clear()

    def falha(args, **kw):
        chamadas.append((args, kw))
        return subprocess.CompletedProcess(args, 1, "   ❌ Não consegui consultar o SellFlux\n", "")

    assert rodada.rodar(base, executar=falha, avisar=lambda m: None) == 1
    assert len(chamadas) == 1     # leitura falhou: o painel da base não é refeito
