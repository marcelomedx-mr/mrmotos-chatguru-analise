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


# ── LGPD (2026-11-08): o sandbox não copia logins nem segredos, e a cópia dos dados reais não fica no disco ─────────

import re  # noqa: E402
import signal  # noqa: E402
import socket  # noqa: E402
import sys  # noqa: E402
import threading  # noqa: E402

import servidor  # noqa: E402

LOGIN_OU_SEGREDO = re.compile(r"usuario|login|senha|chave|token|segredo|convite|cookie|\.bin$|\.env$|\.key$", re.I)


@pytest.fixture
def pastas_sandbox(tmp_path, monkeypatch):
    """Um sandbox_painel/ e um dados/ "da produção" de mentira, com logins e chave junto dos registros."""
    sandbox, producao = tmp_path / "sandbox_painel", tmp_path / "dados"
    sandbox.mkdir()
    producao.mkdir()
    for nome, conteudo in {"retomadas.json": {"c1": {"n": 1}}, "vendas.json": {},
                           "painel_usuarios.json": {"alguem": {"hash": "H", "salt": "S"}},
                           "usuarios.json": {"alguem": {}}}.items():
        (producao / nome).write_text(json.dumps(conteudo), encoding="utf-8")
    (producao / "chave_telefones.bin").write_bytes(b"k" * 32)
    monkeypatch.setattr(servidor_sandbox, "SANDBOX_DIR", str(sandbox))
    monkeypatch.setattr(servidor_sandbox, "SANDBOX_DADOS_DIR", str(sandbox / "_dados_teste"))
    monkeypatch.setattr(servidor_sandbox, "SINTETICO", False)
    monkeypatch.setattr(servidor_sandbox, "_copias_reais", [], raising=False)
    return sandbox, producao


def _usuarios_do_sandbox(pasta):
    with open(os.path.join(pasta, servidor_sandbox.ARQUIVO_USUARIOS), encoding="utf-8") as f:
        return json.load(f)


def test_lista_do_que_o_sandbox_copia_nao_tem_login_nem_segredo():
    assert servidor_sandbox.ARQUIVOS_COPIADOS
    assert not [n for n in servidor_sandbox.ARQUIVOS_COPIADOS if LOGIN_OU_SEGREDO.search(n)]


def test_sandbox_nunca_copia_logins_nem_segredos_e_cria_usuarios_de_teste(pastas_sandbox):
    sandbox, producao = pastas_sandbox
    servidor_sandbox.preparar_dados_sandbox(str(producao))
    copiados = set(os.listdir(sandbox / "_dados_teste"))
    assert {"retomadas.json", "vendas.json"} <= copiados
    assert not {"painel_usuarios.json", "usuarios.json", "chave_telefones.bin"} & copiados
    usuarios = _usuarios_do_sandbox(sandbox / "_dados_teste")
    assert usuarios and all(n.startswith("teste") for n in usuarios)
    assert servidor.DONO not in usuarios          # o login do dono é gerente pelo nome
    assert not any(u.get("hash") or u.get("salt") or u.get("convite") for u in usuarios.values())   # ninguém entra


def test_com_dados_reais_a_copia_recomeca_do_zero_a_cada_inicio(pastas_sandbox):
    sandbox, producao = pastas_sandbox
    destino = sandbox / "_dados_teste"
    os.makedirs(destino / "subpasta")
    (destino / "painel_usuarios.json").write_text('{"alguem": {"hash": "H"}}', encoding="utf-8")   # versão antiga
    (destino / "retomadas.json").write_text('{"de_ontem": {}}', encoding="utf-8")
    (destino / "registros_log.jsonl").write_text("{}\n", encoding="utf-8")
    (destino / "subpasta" / "painel.db").write_bytes(b"x")
    servidor_sandbox.preparar_dados_sandbox(str(producao))
    assert sorted(os.listdir(destino)) == sorted(["retomadas.json", "vendas.json", servidor_sandbox.ARQUIVO_USUARIOS])
    assert json.loads((destino / "retomadas.json").read_text(encoding="utf-8")) == {"c1": {"n": 1}}   # o de agora


def test_sair_apaga_a_copia_dos_dados_reais(pastas_sandbox):
    sandbox, producao = pastas_sandbox
    servidor_sandbox.preparar_dados_sandbox(str(producao))
    assert os.path.isdir(sandbox / "_dados_teste")
    servidor_sandbox.apagar_copias_reais()
    assert not os.path.exists(sandbox / "_dados_teste")
    servidor_sandbox.apagar_copias_reais()        # de novo (atexit depois do finally): sem erro


def test_base_sintetica_guarda_as_gravacoes_e_tambem_nao_tem_login(pastas_sandbox, monkeypatch):
    sandbox, producao = pastas_sandbox
    destino = sandbox / "_dados_sintetico"
    monkeypatch.setattr(servidor_sandbox, "SINTETICO", True)
    monkeypatch.setattr(servidor_sandbox, "SANDBOX_DADOS_DIR", str(destino))
    destino.mkdir()
    (destino / "retomadas.json").write_text('{"clique_de_teste": {}}', encoding="utf-8")
    (destino / "painel_usuarios.json").write_text("{}", encoding="utf-8")
    servidor_sandbox.preparar_dados_sandbox(str(producao))
    assert json.loads((destino / "retomadas.json").read_text(encoding="utf-8")) == {"clique_de_teste": {}}
    assert not (destino / "painel_usuarios.json").exists()
    assert _usuarios_do_sandbox(destino)
    servidor_sandbox.apagar_copias_reais()        # sem dado real: a base sintética fica
    assert (destino / "retomadas.json").exists()


def test_configurar_aponta_os_logins_do_servidor_para_os_usuarios_de_teste(pastas_sandbox, monkeypatch, tmp_path):
    sandbox, producao = pastas_sandbox
    for nome in ("DASHBOARD_DIR", "RETOMADOS_PATH", "RETOMADAS_PATH", "VENDAS_PATH", "METAS_PATH",
                 "VENDEDORES_INATIVOS_PATH", "AJUSTES_PATH", "USUARIOS_PATH", "REGISTROS_LOG_PATH", "dados_painel",
                 "conversa"):
        monkeypatch.setattr(servidor, nome, getattr(servidor, nome))   # o configurar mexe neles: voltam no fim
    monkeypatch.setattr(servidor, "_usuarios", {"assinatura": None, "dados": {}})
    monkeypatch.setattr(servidor_sandbox, "BASE", str(tmp_path))      # dados/ "da produção" = producao
    servidor_sandbox.configurar()
    assert servidor.USUARIOS_PATH == os.path.join(str(sandbox / "_dados_teste"), servidor_sandbox.ARQUIVO_USUARIOS)
    assert servidor.usuarios_atuais() and all(n.startswith("teste") for n in servidor.usuarios_atuais())
    servidor_sandbox.apagar_copias_reais()
    assert not os.path.exists(sandbox / "_dados_teste")


def test_configurar_desvia_toda_gravacao_do_servidor_para_o_sandbox(pastas_sandbox, monkeypatch, tmp_path):
    """Todo *_PATH do servidor que aponta para o dados/ do projeto tem de ir para a pasta do sandbox: em 08/11 as
    contestações da avaliação (AVALIACAO_CONTESTACOES_PATH) ficaram de fora e, no sandbox com dados reais, contestar
    ou decidir pela tela gravaria no dados/ de produção."""
    sandbox, _ = pastas_sandbox
    nomes = [n for n in dir(servidor) if n.endswith("_PATH") and isinstance(getattr(servidor, n), str)]
    for nome in nomes + ["DASHBOARD_DIR", "dados_painel", "conversa"]:
        monkeypatch.setattr(servidor, nome, getattr(servidor, nome))   # o configurar mexe neles: voltam no fim
    monkeypatch.setattr(servidor, "_usuarios", {"assinatura": None, "dados": {}})
    monkeypatch.setattr(servidor_sandbox, "BASE", str(tmp_path))
    servidor_sandbox.configurar()
    # (a guarda dos testes já desvia os caminhos do servidor para uma pasta temporária: comparar com o dados/ real
    # não pegaria nada; o certo é exigir que todos estejam na pasta do sandbox)
    pasta = os.path.normcase(os.path.abspath(servidor_sandbox.SANDBOX_DADOS_DIR))
    fora = [n for n in nomes if not os.path.normcase(os.path.abspath(getattr(servidor, n))).startswith(pasta + os.sep)]
    assert not fora, f"gravação do servidor fora da pasta do sandbox: {fora}"
    servidor_sandbox.apagar_copias_reais()


def _juncao(destino, link):
    if sys.platform == "win32":
        import _winapi
        _winapi.CreateJunction(str(destino), str(link))
    else:
        os.symlink(destino, link, target_is_directory=True)


def test_apagar_a_copia_nao_entra_em_juncao_nem_link(tmp_path):
    fora = tmp_path / "fora"
    fora.mkdir()
    (fora / "importante.json").write_text("{}", encoding="utf-8")
    pasta = tmp_path / "_dados_teste"
    pasta.mkdir()
    (pasta / "vendas.json").write_text("{}", encoding="utf-8")
    try:
        _juncao(fora, pasta / "atalho")
    except OSError as e:
        pytest.skip(f"sem permissão para criar junção/link: {e}")
    assert servidor_sandbox.apagar_pasta(str(pasta))
    assert not os.path.exists(pasta)
    assert (fora / "importante.json").exists()


def test_apagar_recusa_pasta_que_nao_e_copia_do_sandbox(tmp_path):
    pasta = tmp_path / "dados"
    pasta.mkdir()
    (pasta / "vendas.json").write_text("{}", encoding="utf-8")
    assert not servidor_sandbox.apagar_pasta(str(pasta))
    assert (pasta / "vendas.json").exists()


def test_limpar_apaga_as_copias_sem_subir_o_servidor(pastas_sandbox, monkeypatch):
    sandbox, _ = pastas_sandbox
    (sandbox / "_dados_teste").mkdir()
    (sandbox / "_dados_teste" / "vendas.json").write_text("{}", encoding="utf-8")
    juntado = sandbox / "_base_sellflux" / "juntado"
    os.makedirs(juntado)
    (juntado / "data.js").write_text("const DASHBOARD_DATA = {};", encoding="utf-8")
    os.makedirs(sandbox / "_base_sellflux" / "dados")
    (sandbox / "_base_sellflux" / "dados" / "sellflux_estado.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["servidor_sandbox.py", "--limpar"])
    monkeypatch.setattr(servidor_sandbox.http.server, "ThreadingHTTPServer",
                        lambda *a, **k: pytest.fail("--limpar não sobe o servidor"))
    servidor_sandbox.main()
    assert not os.path.exists(sandbox / "_dados_teste")
    assert not os.path.exists(juntado)
    assert (sandbox / "_base_sellflux" / "dados" / "sellflux_estado.json").exists()   # a leitura do SellFlux fica


def _porta_livre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_sandbox_de_verdade_apaga_a_copia_ao_ser_encerrado(projeto):
    """O processo inteiro: sobe com dados reais (de mentira), copia sem logins e, encerrado com Ctrl+Break (Windows)
    ou SIGTERM, não deixa a cópia no disco."""
    dados = os.path.join(projeto, "dados")
    os.makedirs(dados)
    for nome in ("retomadas.json", "vendas.json", "painel_usuarios.json"):
        with open(os.path.join(dados, nome), "w", encoding="utf-8") as f:
            json.dump({"alguem": {"hash": "H"}} if nome == "painel_usuarios.json" else {}, f)
    copia = os.path.join(projeto, "sandbox_painel", "_dados_teste")
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "MRMOTOS_SEM_IA": "1", "MRMOTOS_SEM_REGISTRO": "1"}
    extra = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32" else {}
    proc = subprocess.Popen([sys.executable, os.path.join(projeto, "servidor_sandbox.py"), "--porta", str(_porta_livre())],
                            cwd=projeto, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", **extra)
    linhas, no_ar = [], threading.Event()

    def ler():
        for linha in proc.stdout:
            linhas.append(linha)
            if "no ar" in linha:
                no_ar.set()
    threading.Thread(target=ler, daemon=True).start()
    try:
        assert no_ar.wait(60), "".join(linhas)
        assert sorted(os.listdir(copia)) == sorted(["retomadas.json", "vendas.json", servidor_sandbox.ARQUIVO_USUARIOS])
        proc.send_signal(signal.CTRL_BREAK_EVENT if sys.platform == "win32" else signal.SIGTERM)
        proc.wait(30)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(10)
    assert not os.path.exists(copia), "".join(linhas)
