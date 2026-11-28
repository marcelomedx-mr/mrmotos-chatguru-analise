# -*- coding: utf-8 -*-
"""Banco do Painel, etapa 7b da spec 016 (armazem.py): o que a rodada produz (conversas processadas, análise
completa, classificação da IA e transcrições) vai para o dados/painel.db, uma linha por conversa, gravando só o que
mudou. Chave própria (MRMOTOS_PAINEL_RODADA), leitura igual ao arquivo, arquivo que muda por fora, LGPD chegando
ao banco mesmo com a chave desligada, comparação só com contagens. Só dados inventados."""

import json
import os
import sqlite3
import sys

import pytest

import sintetico
from conftest import carregar

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOME = "Cliente Inventado Rodada"
MARCA = "texto-que-precisa-sumir-7b"


@pytest.fixture
def arm():
    return carregar(os.path.join(RAIZ, "armazem.py"), "armazem_rodada_teste")


def processadas(*ids, extra=""):
    return {"meta": {"processado_em": "03/11/2026 10:00:00", "total_linhas_csv": 9},
            "conversas": [{"chat_id": i, "nome": NOME, "mensagens": [{"texto": f"oi {extra}"}]} for i in ids]}


def gravar(arm, caminho, dados):
    """Como os scripts da rodada: o arquivo primeiro, depois o banco."""
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    return arm.acertar_rodada(caminho, dados)


def linhas(pasta, colecao):
    conn = sqlite3.connect(os.path.join(pasta, "painel.db"))
    try:
        return dict(conn.execute("SELECT chave, valor FROM rodada WHERE colecao = ?", (colecao,)))
    finally:
        conn.close()


def test_sem_a_chave_nada_vai_ao_banco(arm, tmp_path):
    assert arm.modo_rodada() == "json"
    assert gravar(arm, str(tmp_path / "conversas_processadas.json"), processadas("c1")) is None
    assert not (tmp_path / "painel.db").exists()


def test_chave_da_rodada_e_separada_da_7a(arm, monkeypatch):
    monkeypatch.setenv("MRMOTOS_PAINEL_BANCO", "banco")
    assert (arm.modo(), arm.modo_rodada()) == ("banco", "json")
    monkeypatch.setenv("MRMOTOS_PAINEL_RODADA", " Duplo ")
    assert arm.modo_rodada() == "duplo"


def test_duplo_grava_uma_linha_por_conversa_e_so_o_que_mudou(arm, tmp_path, monkeypatch):
    monkeypatch.setenv("MRMOTOS_PAINEL_RODADA", "duplo")
    p = str(tmp_path / "conversas_processadas.json")
    assert gravar(arm, p, processadas("c1", "c2", "c3")) == 3
    assert gravar(arm, p, processadas("c1", "c2", "c3")) == 0                 # nada mudou: nada regravado
    dados = processadas("c1", "c2", "c3")
    dados["conversas"][1]["mensagens"].append({"texto": "nova"})
    assert gravar(arm, p, dados) == 1                                          # só a conversa que mudou
    del dados["conversas"][0]
    assert gravar(arm, p, dados) == 1                                          # a que saiu do arquivo sai do banco
    assert sorted(linhas(str(tmp_path), "conversas")) == ["c2", "c3"]
    assert arm.ler_rodada(p, None) == dados                                    # em duplo, lê do arquivo


def test_conversa_repetida_ou_sem_chat_id_nao_se_perde(arm, tmp_path, monkeypatch):
    monkeypatch.setenv("MRMOTOS_PAINEL_RODADA", "banco")
    p = str(tmp_path / "analise_completa.json")
    dados = {"meta": {"total": 4}, "estatisticas_gerais": {"funil": {"novo": 2}}, "vendedores": [],
             "conversas": [{"chat_id": "c1", "v": 1}, {"chat_id": "c1", "v": 2}, {"v": 3}, "texto solto"]}
    gravar(arm, p, dados)
    assert sorted(linhas(str(tmp_path), "analise")) == ["#2", "#3", "c1", "c1#2"]
    assert arm.ler_rodada(p, None) == dados


@pytest.mark.parametrize("arquivo,dados", [
    ("conversas_processadas.json", processadas("c2", "c1", "c3")),
    ("classificacao_ia.json", {"c2": {"classificacao": {"estagio_funil": "novo"}, "hash": "x"}, "c1": {"hash": "y"}}),
    ("transcricoes.json", {"b.ogg": {"texto": f"áudio de {NOME}"}, "a.ogg": {"texto": "[sem fala]"}}),
])
def test_banco_remonta_igual_ao_arquivo_na_mesma_ordem(arm, tmp_path, monkeypatch, arquivo, dados):
    monkeypatch.setenv("MRMOTOS_PAINEL_RODADA", "duplo")
    p = str(tmp_path / arquivo)
    gravar(arm, p, dados)
    monkeypatch.setenv("MRMOTOS_PAINEL_RODADA", "banco")
    lido = arm.ler_rodada(p, None)
    assert lido == dados and json.dumps(lido, ensure_ascii=False) == json.dumps(dados, ensure_ascii=False)


def test_leitura_pelo_banco_nao_le_o_arquivo(arm, tmp_path, monkeypatch):
    monkeypatch.setenv("MRMOTOS_PAINEL_RODADA", "banco")
    p = str(tmp_path / "classificacao_ia.json")
    gravar(arm, p, {"c1": {"hash": "a"}})
    conn = sqlite3.connect(str(tmp_path / "painel.db"))
    conn.execute("UPDATE rodada SET valor = ? WHERE chave = 'c1'", (json.dumps({"hash": "do-banco"}),))
    conn.commit()
    conn.close()
    assert arm.ler_rodada(p, None) == {"c1": {"hash": "do-banco"}}


def test_arquivo_mudado_por_fora_vence_e_refaz_o_banco(arm, tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("MRMOTOS_PAINEL_RODADA", "banco")
    p = str(tmp_path / "conversas_processadas.json")
    gravar(arm, p, processadas("c1", "c2"))
    restaurado = processadas("c1", "c9")
    with open(p, "w", encoding="utf-8") as f:                                  # uma cópia restaurada, um script antigo
        json.dump(restaurado, f)
    assert arm.ler_rodada(p, None) == restaurado
    assert sorted(linhas(str(tmp_path), "conversas")) == ["c1", "c9"]
    assert "mudou por fora" in caplog.text and NOME not in caplog.text and "c9" not in caplog.text
    assert arm.ler_rodada(str(tmp_path / "transcricoes.json"), {"padrao": 1}) == {"padrao": 1}   # nem arquivo nem banco


def test_banco_quebrado_nunca_impede_o_arquivo_nem_a_leitura(arm, tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("MRMOTOS_PAINEL_RODADA", "banco")
    (tmp_path / "painel.db").write_bytes(b"isto nao e um banco sqlite" * 200)
    p = str(tmp_path / "conversas_processadas.json")
    assert gravar(arm, p, processadas("c1")) is None
    assert arm.ler_rodada(p, None) == processadas("c1")
    assert "falhou" in caplog.text and NOME not in caplog.text
    assert arm.acertar_rodada(p, ["não é objeto"]) is None                     # formato errado: só o arquivo


def test_comparacao_so_conta_e_acha_a_diferenca(arm, tmp_path, monkeypatch):
    pasta = str(tmp_path)
    assert arm.comparar_rodada(pasta)["diferencas"] is None                    # banco ainda não criado
    monkeypatch.setenv("MRMOTOS_PAINEL_RODADA", "duplo")
    gravar(arm, os.path.join(pasta, "conversas_processadas.json"), processadas("c1", "c2"))
    gravar(arm, os.path.join(pasta, "transcricoes.json"), {"a.ogg": {"texto": NOME}})
    r = arm.comparar_rodada(pasta)
    assert r["diferencas"] == 0 and r["colecoes"]["conversas"] == {"arquivo": 2, "banco": 2, "diferem": 0}
    conn = sqlite3.connect(os.path.join(pasta, "painel.db"))
    conn.execute("UPDATE rodada SET resumo = 'outro' WHERE chave = 'c2'")
    conn.execute("UPDATE rodada_doc SET resto = '{}' WHERE colecao = 'conversas'")
    conn.commit()
    conn.close()
    r = arm.comparar_rodada_e_gravar(pasta)
    assert r["colecoes"]["conversas"]["diferem"] == 2 and r["diferencas"] == 2  # a conversa e o resto (meta)
    gravado = open(os.path.join(pasta, "painel_rodada_comparacao.json"), encoding="utf-8").read()
    assert NOME not in gravado and "c2" not in gravado


def test_forcar_acerta_o_banco_que_existe_mesmo_com_a_chave_desligada(arm, tmp_path, monkeypatch):
    p = str(tmp_path / "classificacao_ia.json")
    assert arm.acertar_rodada(p, {"c1": {}}, forcar=True) is None             # sem banco: forcar não cria um
    assert not (tmp_path / "painel.db").exists()
    monkeypatch.setenv("MRMOTOS_PAINEL_RODADA", "duplo")
    gravar(arm, p, {"c1": {"r": NOME}, "c2": {}})
    monkeypatch.delenv("MRMOTOS_PAINEL_RODADA")
    assert arm.acertar_rodada(p, {"c2": {}}) is None                            # desligada: não mexe
    assert arm.acertar_rodada(p, {"c2": {}}, forcar=True) == 1
    assert list(linhas(str(tmp_path), "classificacao")) == ["c2"]


def test_exclusao_lgpd_tira_a_conversa_de_todo_o_banco_mesmo_com_a_chave_desligada(projeto, monkeypatch):
    monkeypatch.setenv("MRMOTOS_PAINEL_BANCO", "duplo")
    monkeypatch.setenv("MRMOTOS_PAINEL_RODADA", "duplo")
    sys.path.insert(0, projeto)
    try:
        arm = carregar(os.path.join(projeto, "armazem.py"), "armazem")
        sys.modules["armazem"] = arm
        lg = carregar(os.path.join(projeto, "scripts", "lgpd_comum.py"), "lgpd_comum_rodada_teste")
    finally:
        sys.path.remove(projeto)
    dados = os.path.join(projeto, "dados")
    os.makedirs(dados, exist_ok=True)
    conversa = lambda i: {"chat_id": i, "nome": NOME if i == "alvo" else "outro", "mensagens": [{"texto": MARCA if i == "alvo" else "x"}]}
    for nome in ("conversas_processadas.json", "analise_completa.json"):
        gravar(arm, os.path.join(dados, nome), {"meta": {}, "conversas": [conversa("alvo"), conversa("fica")]})
    gravar(arm, os.path.join(dados, "classificacao_ia.json"), {"alvo": {"resumo": MARCA}, "fica": {"resumo": "x"}})
    arm.gravar(os.path.join(dados, "retomadas.json"), {"alvo": [{"obs": MARCA}], "fica": []})
    monkeypatch.delenv("MRMOTOS_PAINEL_BANCO")                                   # as duas chaves desligadas depois
    monkeypatch.delenv("MRMOTOS_PAINEL_RODADA")
    try:
        contagens, _ = lg.aplicar(projeto, chats={"alvo"}, numeros=set(), executar=True)
    finally:
        sys.modules.pop("armazem", None)
    assert contagens["analise_completa.json"] == 1 and contagens["conversas_processadas.json"] == 1
    with open(os.path.join(dados, "analise_completa.json"), encoding="utf-8") as f:
        assert [c["chat_id"] for c in json.load(f)["conversas"]] == ["fica"]
    for colecao in ("conversas", "analise", "classificacao"):
        assert list(linhas(dados, colecao)) == ["fica"]
    conn = sqlite3.connect(os.path.join(dados, "painel.db"))
    assert [k for (k,) in conn.execute("SELECT chave FROM itens WHERE colecao = 'retomadas'")] == ["fica"]
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    conn.close()
    bruto = open(os.path.join(dados, "painel.db"), "rb").read()
    assert MARCA.encode() not in bruto and NOME.encode() not in bruto           # nem nas páginas livres


def test_rodada_sintetica_em_duplo_e_depois_lendo_do_banco(tmp_path, monkeypatch):
    """A rodada de verdade (01 e 03) sobre a base inventada: em duplo o banco fica igual aos arquivos; lendo do banco,
    o 03 monta a mesma análise."""
    monkeypatch.setenv("MRMOTOS_PAINEL_RODADA", "duplo")
    base = sintetico.montar_base(str(tmp_path / "projeto"), n=40)
    dados = os.path.join(base, "dados")
    arm = carregar(os.path.join(base, "armazem.py"), "armazem_rodada_sintetica")
    r = arm.comparar_rodada(dados)
    assert r["colecoes"]["conversas"]["diferem"] == 0 and r["colecoes"]["conversas"]["banco"] >= 40
    assert r["colecoes"]["analise"]["diferem"] == 0
    assert r["colecoes"]["classificacao"]["banco"] == 0                        # a IA simulada grava por fora
    with open(os.path.join(dados, "analise_completa.json"), encoding="utf-8") as f:
        antes = json.load(f)["conversas"]
    monkeypatch.setenv("MRMOTOS_PAINEL_RODADA", "banco")
    saida = sintetico.rodar(base, "03_analisar_conversas.py")
    assert saida.returncode == 0, saida.stderr[-2000:]
    with open(os.path.join(dados, "analise_completa.json"), encoding="utf-8") as f:
        depois = json.load(f)["conversas"]
    assert depois == antes
    r = arm.comparar_rodada(dados)
    assert r["diferencas"] == 0                                                 # a classificação entrou ao ler (arquivo vence)


def test_script_de_migracao_da_rodada_so_mostra_numeros(projeto, monkeypatch, capsys):
    dados = os.path.join(projeto, "dados")
    os.makedirs(dados, exist_ok=True)
    with open(os.path.join(dados, "conversas_processadas.json"), "w", encoding="utf-8") as f:
        json.dump(processadas("c1", "c2"), f)
    with open(os.path.join(dados, "transcricoes.json"), "w", encoding="utf-8") as f:
        json.dump({"a.ogg": {"texto": NOME}}, f)
    script = carregar(os.path.join(projeto, "scripts", "migrar_painel_banco.py"), "migrar_rodada_teste")
    assert script.main(["--rodada", "--comparar", "--dados", dados]) == 1     # sem banco ainda
    assert script.main(["--rodada", "--dados", dados]) == 0
    saida = capsys.readouterr().out
    assert "importado  conversas: 2" in saida and "importado  transcricoes: 1" in saida and "diferenças: 0" in saida
    assert NOME not in saida and "c1" not in saida and "a.ogg" not in saida
    assert script.main(["--rodada", "--comparar", "--gravar", "--dados", dados]) == 0
    assert os.path.exists(os.path.join(dados, "painel_rodada_comparacao.json"))


def test_vigia_compara_a_rodada_uma_vez_por_dia_num_processo_a_parte(projeto, monkeypatch):
    vg = carregar(os.path.join(projeto, "vigiar.py"), "vigiar_rodada_teste")
    chamadas, avisos = [], []

    def rodar(args, limite, **kw):
        chamadas.append(args[2:])
        return __import__("subprocess").CompletedProcess(args, len(chamadas) - 1)

    assert vg.comparar_rodada_diario(avisos.append, "2026-11-03", rodar) is None      # chave desligada
    monkeypatch.setenv("MRMOTOS_PAINEL_RODADA", "duplo")
    assert vg.comparar_rodada_diario(avisos.append, "2026-11-03", rodar) == 0
    assert vg.comparar_rodada_diario(avisos.append, "2026-11-03", rodar) is None      # já comparou hoje
    assert chamadas[0][0].endswith("migrar_painel_banco.py") and chamadas[0][1:] == ["--rodada", "--comparar", "--gravar"]
    assert not avisos
    assert vg.comparar_rodada_diario(avisos.append, "2026-11-04", rodar) == 1
    assert avisos and "diferença ou falha" in avisos[0]


def test_saude_mostra_a_comparacao_da_rodada_so_com_a_chave(tmp_path):
    sg = carregar(os.path.join(RAIZ, "saude_geral.py"), "saude_geral_rodada_teste")
    pasta = str(tmp_path)
    fontes = lambda ligada: {f["fonte"]: f for f in
                             sg.fontes_painel(pasta, chatguru_ligado=False, rodada_ligada=ligada)["fontes"]}
    assert "banco_rodada" not in fontes(False) and "banco_painel" not in fontes(True)
    assert sg.estado(fontes(True)["banco_rodada"]) == "amarelo"
    agora = __import__("datetime").datetime.now().isoformat(timespec="seconds")
    (tmp_path / "painel_rodada_comparacao.json").write_text(json.dumps({"em": agora, "diferencas": 0}), encoding="utf-8")
    assert sg.estado(fontes(True)["banco_rodada"]) == "verde"
    assert sg.NOMES_FONTES["painel"]["banco_rodada"] == "Banco do Painel × rodada"
