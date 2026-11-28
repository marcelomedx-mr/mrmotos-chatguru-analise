# -*- coding: utf-8 -*-
"""A guarda do dados/ real (tests/guarda_dados.py) e a base de sessão montada sem as chaves da máquina.

Nada aqui grava no projeto real: a guarda é testada protegendo uma pasta temporária."""

import json
import os
import pathlib
import shutil
import sqlite3
import sys
import types

import pytest

import conftest
import guarda_dados
import sintetico
from conftest import carregar

RAIZ = guarda_dados.RAIZ


# ── Vazamento do registro de uso (887 linhas de teste no dados/uso_tokens.jsonl real, 2026-11-07) ───────────────
def test_ia_simulada_nao_grava_uso_no_projeto_real(projeto, tmp_path, monkeypatch):
    """O 02 da raiz (carregado por outro teste, ex.: test_sellflux_leitura) deixa em sys.modules o operacao_local da
    raiz; o 02 da cópia faz `import operacao_local`, recebe esse e gravava no dados/uso_tokens.jsonl do projeto real."""
    pytest.importorskip("google.genai")
    from test_classificar import ClienteFalso, sem_ia_de_verdade
    monkeypatch.delitem(sys.modules, "operacao_local", raising=False)
    carregar(os.path.join(RAIZ, "scripts", "02_classificar_ia.py"), "classificar_da_raiz")
    ia = carregar(os.path.join(projeto, "scripts", "02_classificar_ia.py"), "classificar_da_copia")
    assert os.path.dirname(ia.operacao_local.__file__) == RAIZ        # o cenário do vazamento
    assert not guarda_dados.no_dados_real(ia.operacao_local.USO_PATH)  # ... agora desviado
    sem_ia_de_verdade(monkeypatch)                                    # cliente falso: nada sai daqui
    monkeypatch.setattr(ia, "OUTPUT_PATH", str(tmp_path / "classificacao_ia.json"))
    monkeypatch.setattr(ia, "config_requisicao", lambda: {})
    monkeypatch.setattr(ia.time, "sleep", lambda s: None)
    assert ia.rodar_direto(ClienteFalso(), [("a", "h1", "conversa boa")], "m", {}) == 0
    with open(ia.operacao_local.USO_PATH, encoding="utf-8") as f:
        assert [json.loads(l)["modelo"] for l in f] == ["m"]


def test_desvio_troca_variaveis_e_padroes_das_funcoes(tmp_path):
    """Módulo da raiz com caminhos do dados/ real: variável, Path, valor padrão de função; o resto fica."""
    m = types.ModuleType("modulo_da_raiz_ficticio")
    m.__file__ = os.path.join(RAIZ, "modulo_da_raiz_ficticio.py")
    m.USO = os.path.join(guarda_dados.DADOS_REAIS, "uso_tokens.jsonl")
    m.DADOS = guarda_dados.DADOS_REAIS
    m.TRAVA = pathlib.Path(guarda_dados.DADOS_REAIS, ".atualizando.lock")
    m.SCRIPTS = os.path.join(RAIZ, "scripts")
    m.RELATIVO = os.path.join("dados", "x.json")
    exec("def travar(caminho=TRAVA, outro=1, *, log=USO):\n    return caminho, log", m.__dict__)
    original = m.travar.__defaults__
    destino = tmp_path / "desviado"
    mp = pytest.MonkeyPatch()
    do_teste = dict(guarda_dados._desvio)   # o desvio deste teste (fixture autouse) volta no fim
    try:
        guarda_dados._desvio.update(fabrica=lambda: destino, destino=None)
        trocados = guarda_dados.desviar_modulo(m, mp)
        assert sorted(trocados) == ["DADOS", "TRAVA", "USO", "travar()"]
        assert m.USO == os.path.join(str(destino), "uso_tokens.jsonl") and m.DADOS == str(destino)
        assert m.TRAVA == destino / ".atualizando.lock"
        assert m.travar() == (destino / ".atualizando.lock", os.path.join(str(destino), "uso_tokens.jsonl"))
        assert m.SCRIPTS == os.path.join(RAIZ, "scripts") and m.RELATIVO == os.path.join("dados", "x.json")
    finally:
        mp.undo()
        guarda_dados._desvio.update(do_teste)
    assert m.USO == os.path.join(guarda_dados.DADOS_REAIS, "uso_tokens.jsonl") and m.travar.__defaults__ == original


def test_modulo_carregado_da_raiz_ja_sai_desviado():
    """conftest.carregar de um módulo da raiz: os caminhos dele vão para a pasta temporária do teste."""
    vendas_rm = carregar(os.path.join(RAIZ, "vendas_rm.py"), "vendas_rm_guarda")
    assert not guarda_dados.no_dados_real(vendas_rm.DADOS)
    assert os.path.isabs(vendas_rm.DADOS) and not vendas_rm.DADOS.startswith(RAIZ)


# ── Auditoria: gravação neste processo ───────────────────────────────────────────────────────────────────────────
def test_guarda_recusa_gravar_e_deixa_ler(tmp_path):
    pasta = tmp_path / "dados"
    pasta.mkdir()
    (pasta / "vendas.json").write_text("{}", encoding="utf-8")
    sqlite3.connect(str(pasta / "painel.db")).close()
    fora = tmp_path / "fora.json"
    fora.write_text("{}", encoding="utf-8")
    with guarda_dados.protegendo(pasta) as recusados:
        assert (pasta / "vendas.json").read_text(encoding="utf-8") == "{}"           # ler pode
        sqlite3.connect(f"file:{pasta / 'painel.db'}?mode=ro", uri=True).close()   # sqlite só leitura pode
        os.makedirs(pasta, exist_ok=True)                                          # pasta que já existe: nada muda
        tentativas = [
            lambda: open(pasta / "vendas.json", "w"),
            lambda: open(pasta / "uso_tokens.jsonl", "a"),
            lambda: open(pasta / "vendas.json", "r+"),
            lambda: os.open(str(pasta / "novo"), os.O_CREAT | os.O_WRONLY),
            lambda: os.replace(fora, pasta / "vendas.json"),
            lambda: os.replace(pasta / "vendas.json", tmp_path / "levado.json"),
            lambda: os.remove(pasta / "vendas.json"),
            lambda: os.makedirs(pasta / "audios"),
            lambda: sqlite3.connect(str(pasta / "painel.db")),
            lambda: shutil.copyfile(fora, pasta / "copia.json"),
        ]
        for tentativa in tentativas:
            with pytest.raises(PermissionError, match="projeto real"):
                tentativa()
    assert len(recusados) == len(tentativas)
    assert all(nome == recusados[0][0] for nome, _, _ in recusados) and "test_guarda_recusa" in recusados[0][0]
    assert (pasta / "vendas.json").read_text(encoding="utf-8") == "{}" and sorted(os.listdir(pasta)) == ["painel.db", "vendas.json"]
    open(pasta / "vendas.json", "w").close()   # fora do bloco a pasta não é mais protegida


def test_nome_relativo_com_dir_fd_vale_na_pasta_do_dir_fd(tmp_path, monkeypatch):
    """No Linux o shutil.rmtree apaga por descritor de pasta: os.rmdir("dados", dir_fd=fd). A guarda juntava o nome à
    pasta atual (a do projeto real) e recusava apagar a sobra .copia-banco-backup/dados de uma cópia em /tmp: o backup
    engolia o erro e o CI falhava (2026-11-08). O nome vale na pasta do descritor; o Windows não tem dir_fd."""
    monkeypatch.chdir(RAIZ)
    copia = tmp_path / "copia"
    protegida = tmp_path / "protegida"
    pastas = {7: str(copia), 8: str(protegida)}
    monkeypatch.setattr(guarda_dados, "_pasta_do_fd", pastas.get, raising=False)
    with guarda_dados.protegendo(protegida) as recusados:
        for evento, args in [("os.rmdir", ("dados", 7)), ("os.remove", ("raw", 7)), ("os.mkdir", ("dashboard", 0o777, 7)),
                             ("os.rename", ("dados", "csv_processados", 7, 7)), ("os.rmdir", ("dados", -1))]:
            if args[-1] == -1:
                monkeypatch.chdir(copia.parent)   # sem dir_fd: a pasta atual, agora fora do projeto
            guarda_dados._auditoria(evento, args)
        for evento, args in [("os.remove", ("vendas.json", 8)), ("os.rename", ("x", "vendas.json", 7, 8)),
                             ("os.rmdir", ("audios", 8))]:
            with pytest.raises(PermissionError, match="projeto real"):
                guarda_dados._auditoria(evento, args)
    assert [os.path.basename(alvo) for _, _, alvo in recusados] == ["vendas.json", "vendas.json", "audios"]
    assert all(os.path.dirname(alvo) == str(protegida) for _, _, alvo in recusados)


def test_rmtree_de_copia_com_pastas_de_nome_protegido(tmp_path, monkeypatch):
    """Cópia do projeto em tmp com dados/, dashboard/, raw/ e csv_processados/, apagada a partir da pasta do projeto."""
    monkeypatch.chdir(RAIZ)
    copia = tmp_path / ".copia-banco-backup"
    for nome in ("dados", "dashboard", "raw", "csv_processados"):
        (copia / nome / nome).mkdir(parents=True)
        (copia / nome / nome / "x.json").write_text("{}", encoding="utf-8")
    shutil.rmtree(copia)
    assert not copia.exists() and not guarda_dados.bloqueios()


@pytest.mark.skipif(os.rmdir not in os.supports_dir_fd or not os.path.isdir("/proc/self/fd"),
                    reason="sem dir_fd (Windows) ou sem /proc")
def test_dir_fd_de_verdade_dentro_da_pasta_protegida(tmp_path):
    pasta = tmp_path / "dados"
    (pasta / "audios").mkdir(parents=True)
    fd = os.open(str(pasta), os.O_RDONLY)
    try:
        assert guarda_dados._pasta_do_fd(fd) == str(pasta)
        with guarda_dados.protegendo(pasta) as recusados:
            with pytest.raises(PermissionError, match="projeto real"):
                os.rmdir("audios", dir_fd=fd)
            with pytest.raises(PermissionError, match="projeto real"):
                os.mkdir("novo", dir_fd=fd)
    finally:
        os.close(fd)
    assert len(recusados) == 2 and sorted(os.listdir(pasta)) == ["audios"]


def test_pastas_protegidas_sao_as_da_producao():
    assert guarda_dados.PROTEGIDAS == tuple(os.path.join(RAIZ, p) for p in ("dados", "dashboard", "raw", "csv_processados"))
    assert guarda_dados.no_dados_real(os.path.join(RAIZ, "dados", "uso_tokens.jsonl"))
    assert not guarda_dados.no_dados_real(os.path.join(RAIZ, "dados_outros", "x"))
    assert not guarda_dados.no_dados_real(os.path.join("dados", "x"))   # relativo: não é caminho de módulo


# ── Retrato do dados/ no começo e no fim da sessão ───────────────────────────────────────────────────────────────
def test_retrato_ve_arquivo_novo_alterado_apagado_e_pasta(tmp_path):
    pasta = tmp_path / "dados"
    assert guarda_dados.retrato(str(pasta)) is None
    pasta.mkdir()
    (pasta / "a.json").write_text("1", encoding="utf-8")
    (pasta / "b.json").write_text("1", encoding="utf-8")
    antes = guarda_dados.retrato(str(pasta))
    (pasta / "a.json").write_text("12", encoding="utf-8")
    (pasta / "b.json").unlink()
    (pasta / "audios").mkdir()
    (pasta / "audios" / "x.ogg").write_bytes(b"x")
    depois = guarda_dados.retrato(str(pasta))
    assert guarda_dados.comparar(antes, depois) == [
        ("novo", os.path.join("dados", "audios") + os.sep), ("novo", os.path.join("dados", "audios", "x.ogg")),
        ("apagado", os.path.join("dados", "b.json")), ("alterado", os.path.join("dados", "a.json"))]
    assert guarda_dados.comparar(antes, antes) == []
    assert guarda_dados.comparar(None, None) == []
    assert guarda_dados.comparar(None, {"uso_tokens.jsonl": (1, 1)})[0][0] == "criada"   # worktree sem dados/


def test_fim_da_sessao_regra_da_guarda():
    """Sem o painel no ar, qualquer mudança no dados/ falha. Com ele no ar (grava sozinho), vira aviso; mas linha de
    teste nova no uso_tokens.jsonl e gravação recusada falham sempre. dados/ criado onde não existia falha sempre."""
    antes, mudou = {"vendas.json": (2, 1)}, {"vendas.json": (3, 2)}
    assert guarda_dados.avaliar(antes, antes, False, 0, 0, []) == ([], [])
    problemas, avisos = guarda_dados.avaliar(antes, mudou, False, 0, 0, [])
    assert len(problemas) == 1 and "vendas.json" in problemas[0] and not avisos
    problemas, avisos = guarda_dados.avaliar(antes, mudou, True, 0, 0, [])
    assert not problemas and len(avisos) == 1 and "vendas.json" in avisos[0]
    problemas, _ = guarda_dados.avaliar(antes, antes, True, 887, 889, [])
    assert len(problemas) == 1 and "2 linha(s) de teste" in problemas[0]
    problemas, _ = guarda_dados.avaliar(None, {"uso_tokens.jsonl": (1, 1)}, True, None, None, [])
    assert len(problemas) == 1 and "criada" in problemas[0]
    problemas, _ = guarda_dados.avaliar(antes, antes, True, 0, 0, [("t::x", "open", "dados/x")])
    assert len(problemas) == 1 and "t::x" in problemas[0]


# ── Base de sessão sem as chaves da máquina ──────────────────────────────────────────────────────────────────────
def test_base_de_sessao_montada_sem_as_chaves_da_maquina(tmp_path, monkeypatch):
    """base_pronta (sessão) era montada antes das fixtures autouse que escondem as chaves: com o setx do dono
    (MRMOTOS_ESTOQUE_HISTORICO_FONTE=dossie) o pipeline da base ia ao Dossiê e o painel saía sem idade e saídas."""
    monkeypatch.setenv("MRMOTOS_ESTOQUE_HISTORICO_FONTE", "dossie")
    monkeypatch.setenv("MRMOTOS_DOSSIE_URL", "http://127.0.0.1:9")
    monkeypatch.delenv("MRMOTOS_SEM_REGISTRO")
    visto = {}

    def montar(destino, **kw):
        visto.update({n: os.environ.get(n) for n in conftest.CHAVES_DA_MAQUINA + ("MRMOTOS_SEM_REGISTRO",)}, kw=kw)
        if sys.platform == "win32":
            import winreg
            with pytest.raises(FileNotFoundError):
                winreg.QueryValueEx(None, "MRMOTOS_ESTOQUE_HISTORICO_FONTE")   # nem do registro
        return destino
    monkeypatch.setattr(sintetico, "montar_base", montar)
    assert conftest.montar_base_sem_chaves(str(tmp_path / "projeto"), n=20) == str(tmp_path / "projeto")
    assert visto.pop("MRMOTOS_SEM_REGISTRO") == "1" and visto.pop("kw") == {"n": 20}
    assert set(visto.values()) == {None}
    assert os.environ["MRMOTOS_ESTOQUE_HISTORICO_FONTE"] == "dossie"   # devolvidas ao sair
    assert "MRMOTOS_SEM_REGISTRO" not in os.environ


def test_base_com_chave_dossie_na_maquina_tem_idade_e_saidas(tmp_path, monkeypatch):
    """O mesmo de test_estoque_e_trava.py::test_painel_recebe_idade_e_saidas, com a chave definida antes de montar
    a base (como o setx deixa no ambiente). O endereço do Dossiê é uma porta fechada: nada sai daqui."""
    monkeypatch.setenv("MRMOTOS_ESTOQUE_HISTORICO_FONTE", "dossie")
    monkeypatch.setenv("MRMOTOS_DOSSIE_URL", "http://127.0.0.1:9")
    base = conftest.montar_base_sem_chaves(str(tmp_path / "projeto"), n=20)
    texto = open(os.path.join(base, "dashboard", "data.js"), encoding="utf-8").read()
    est = json.loads(texto[texto.index("{"):texto.rstrip().rstrip(";").rindex("}") + 1])["estoque"]
    assert est["inicio_historico"] and all("desde" in it for it in est["itens"])
    assert len(est["saidas"]) == 6 and all(s["saiu_em"] for s in est["saidas"])
