# -*- coding: utf-8 -*-
"""Banco do Painel, etapa 7a da spec 016 (armazem.py): a chave MRMOTOS_PAINEL_BANCO, a gravação nos dois lados, a
volta atrás sem perder nada, o arquivo que muda por fora, a LGPD chegando ao banco e a comparação diária (só
contagens). Só dados inventados."""

import json
import os
import sqlite3
import sys

import pytest

from conftest import carregar
from test_servidor import pedir, servidor  # noqa: F401 (fixture)

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOME = "Cliente Inventado da Silva"


@pytest.fixture
def arm(monkeypatch):
    modulo = carregar(os.path.join(RAIZ, "armazem.py"), "armazem_teste")
    return modulo


def _banco(pasta):
    conn = sqlite3.connect(os.path.join(pasta, "painel.db"))
    try:
        itens = conn.execute("SELECT colecao, chave, valor FROM itens ORDER BY colecao, chave").fetchall()
        registros = [l for (l,) in conn.execute("SELECT linha FROM registros ORDER BY id")]
    finally:
        conn.close()
    return itens, registros


def test_sem_a_chave_nada_muda_e_o_banco_nem_e_criado(arm, tmp_path):
    p = str(tmp_path / "vendas.json")
    arm.gravar(p, {"c1": {"status": "confirmada", "moto": "CB 500"}})
    arm.registrar(str(tmp_path / "registros_log.jsonl"), {"tipo": "venda", "id": "c1"})
    assert arm.modo() == "json"
    assert arm.ler(p, {}) == {"c1": {"status": "confirmada", "moto": "CB 500"}}
    assert not (tmp_path / "painel.db").exists()


@pytest.mark.parametrize("valor,esperado", [("duplo", "duplo"), (" BANCO ", "banco"), ("sim", "json"), ("", "json")])
def test_valores_da_chave(arm, monkeypatch, valor, esperado):
    monkeypatch.setenv("MRMOTOS_PAINEL_BANCO", valor)
    assert arm.modo() == esperado


def test_duplo_grava_nos_dois_so_o_que_mudou_e_le_do_arquivo(arm, tmp_path, monkeypatch):
    monkeypatch.setenv("MRMOTOS_PAINEL_BANCO", "duplo")
    p = str(tmp_path / "retomadas.json")
    arm.gravar(p, {"c1": [{"resultado": "tentativa"}], "c2": [{"resultado": "agendou"}]})
    arm.gravar(p, {"c1": [{"resultado": "tentativa"}, {"resultado": "agendou"}]})   # c2 saiu, c1 mudou
    itens, _ = _banco(str(tmp_path))
    assert [(c, k) for c, k, _ in itens] == [("retomadas", "c1")]
    assert json.loads(itens[0][2]) == [{"resultado": "tentativa"}, {"resultado": "agendou"}]
    assert json.loads((tmp_path / "retomadas.json").read_text(encoding="utf-8")) == \
        {"c1": [{"resultado": "tentativa"}, {"resultado": "agendou"}]}


def test_arquivo_que_nao_e_da_etapa_fica_so_como_arquivo(arm, tmp_path, monkeypatch):
    monkeypatch.setenv("MRMOTOS_PAINEL_BANCO", "banco")
    p = str(tmp_path / "painel_usuarios.json")
    arm.gravar(p, {"ana": {"hash": "x"}})
    assert arm.colecao(p) is None and not (tmp_path / "painel.db").exists()


def test_banco_le_do_banco_e_voltar_a_chave_nao_perde_nada(arm, tmp_path, monkeypatch):
    p = str(tmp_path / "metas.json")
    arm.gravar(p, {"2026-10": {"loja": 18}})                    # antes da chave: só o arquivo
    monkeypatch.setenv("MRMOTOS_PAINEL_BANCO", "banco")
    assert arm.ler(p, {}) == {"2026-10": {"loja": 18}}         # primeira leitura leva o arquivo para o banco
    arm.gravar(p, {"2026-10": {"loja": 18}, "2026-11": {"loja": 20}})
    conn = sqlite3.connect(str(tmp_path / "painel.db"))
    conn.execute("UPDATE itens SET valor = ? WHERE chave = '2026-11'", (json.dumps({"loja": 21}),))
    conn.commit()
    conn.close()
    assert arm.ler(p, {})["2026-11"] == {"loja": 21}            # prova de que leu do banco
    monkeypatch.setenv("MRMOTOS_PAINEL_BANCO", "")             # volta atrás: o arquivo tem tudo o que foi gravado
    assert arm.ler(p, {}) == {"2026-10": {"loja": 18}, "2026-11": {"loja": 20}}


def test_arquivo_mudado_por_fora_vence_e_refaz_o_banco(arm, tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("MRMOTOS_PAINEL_BANCO", "banco")
    p = str(tmp_path / "vendas.json")
    arm.gravar(p, {"c1": {"status": "confirmada"}})
    arm.gravar_arquivo(p, {"c9": {"status": "negada"}})        # uma cópia restaurada por cima, sem passar por aqui
    os.utime(p, ns=(1, 1))                                      # garante assinatura diferente mesmo no mesmo instante
    assert arm.ler(p, {}) == {"c9": {"status": "negada"}}
    assert "mudou por fora" in caplog.text
    assert [k for _, k, _ in _banco(str(tmp_path))[0]] == ["c9"]


def test_sem_arquivo_e_sem_banco_devolve_o_padrao(arm, tmp_path, monkeypatch):
    monkeypatch.setenv("MRMOTOS_PAINEL_BANCO", "banco")
    assert arm.ler(str(tmp_path / "vendas.json"), {"vazio": True}) == {"vazio": True}


def test_banco_quebrado_nunca_impede_o_arquivo(arm, tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("MRMOTOS_PAINEL_BANCO", "duplo")
    (tmp_path / "painel.db").mkdir()                            # o banco não abre
    p = str(tmp_path / "ajustes_leads.json")
    arm.gravar(p, {"c1": {"campos": {"responsavel": "Vendedor Teste"}}})
    arm.registrar(str(tmp_path / "registros_log.jsonl"), {"tipo": "ajuste_lead", "id": "c1"})
    assert json.loads(open(p, encoding="utf-8").read()) == {"c1": {"campos": {"responsavel": "Vendedor Teste"}}}
    assert (tmp_path / "registros_log.jsonl").read_text(encoding="utf-8").count("\n") == 1
    monkeypatch.setenv("MRMOTOS_PAINEL_BANCO", "banco")
    assert arm.ler(p, {}) == {"c1": {"campos": {"responsavel": "Vendedor Teste"}}}   # cai para o arquivo
    assert "falhou" in caplog.text


def test_registro_de_auditoria_leva_o_que_ja_existia_na_primeira_vez(arm, tmp_path, monkeypatch):
    log = str(tmp_path / "registros_log.jsonl")
    arm.registrar(log, {"tipo": "venda", "id": "c1"})
    arm.registrar(log, {"tipo": "venda", "id": "c2"})
    monkeypatch.setenv("MRMOTOS_PAINEL_BANCO", "duplo")
    arm.registrar(log, {"tipo": "retomada", "id": "c3"})
    arm.registrar(log, {"tipo": "retomada", "id": "c4"})
    _, registros = _banco(str(tmp_path))
    assert [json.loads(l)["id"] for l in registros] == ["c1", "c2", "c3", "c4"]


def test_comparacao_so_conta_e_acha_a_diferenca(arm, tmp_path, monkeypatch):
    monkeypatch.setenv("MRMOTOS_PAINEL_BANCO", "duplo")
    pasta = str(tmp_path)
    arm.gravar(os.path.join(pasta, "vendas.json"), {"c1": {"comprador": NOME}, "c2": {"status": "negada"}})
    arm.registrar(os.path.join(pasta, "registros_log.jsonl"), {"tipo": "venda", "id": "c1", "por": NOME})
    r = arm.comparar_e_gravar(pasta)
    assert r["diferencas"] == 0 and r["colecoes"]["vendas"] == {"arquivo": 2, "banco": 2, "diferem": 0}
    conn = sqlite3.connect(os.path.join(pasta, "painel.db"))
    conn.execute("DELETE FROM itens WHERE chave = 'c2'")
    conn.execute("INSERT INTO registros (linha, gravado_em) VALUES ('{}', 'x')")
    conn.commit()
    conn.close()
    r = arm.comparar_e_gravar(pasta)
    assert r["colecoes"]["vendas"]["diferem"] == 1 and r["colecoes"]["registros"]["diferem"] == 1
    gravado = (tmp_path / "painel_banco_comparacao.json").read_text(encoding="utf-8")
    assert NOME not in gravado and "c1" not in gravado and "c2" not in gravado


def test_comparacao_sem_banco_avisa(arm, tmp_path):
    r = arm.comparar(str(tmp_path))
    assert r["diferencas"] is None and r["aviso"] == "banco ainda não criado"


def test_importar_e_o_script_de_migracao(projeto, monkeypatch, capsys):
    dados = os.path.join(projeto, "dados")
    os.makedirs(dados, exist_ok=True)
    for nome, conteudo in (("vendas.json", {"c1": {"comprador": NOME}}), ("metas.json", {"2026-11": {"loja": 20}})):
        with open(os.path.join(dados, nome), "w", encoding="utf-8") as f:
            json.dump(conteudo, f)
    with open(os.path.join(dados, "registros_log.jsonl"), "w", encoding="utf-8") as f:
        f.write(json.dumps({"tipo": "venda", "id": "c1"}) + "\n")
    script = carregar(os.path.join(projeto, "scripts", "migrar_painel_banco.py"), "migrar_painel_banco_teste")
    assert script.main(["--dados", dados]) == 0
    saida = capsys.readouterr().out
    assert "importado  vendas: 1" in saida and "importado  registros: 1" in saida and "diferenças: 0" in saida
    assert NOME not in saida and "c1" not in saida
    for arquivo in ("vendas.json", "metas.json"):   # a migração não mexe nos arquivos
        assert os.path.exists(os.path.join(dados, arquivo))


def test_exclusao_lgpd_tira_a_conversa_do_banco_tambem(projeto, monkeypatch):
    monkeypatch.setenv("MRMOTOS_PAINEL_BANCO", "duplo")
    sys.path.insert(0, projeto)
    try:
        arm = carregar(os.path.join(projeto, "armazem.py"), "armazem")
        sys.modules["armazem"] = arm
        lg = carregar(os.path.join(projeto, "scripts", "lgpd_comum.py"), "lgpd_comum_teste")
    finally:
        sys.path.remove(projeto)
    dados = os.path.join(projeto, "dados")
    for nome in ("retomadas.json", "ajustes_leads.json"):
        arm.gravar(os.path.join(dados, nome), {"alvo": [{"obs": NOME}], "fica": [{"obs": "outro"}]})
    try:
        lg.aplicar(projeto, chats={"alvo"}, numeros=set(), executar=True)
    finally:
        sys.modules.pop("armazem", None)
    itens, _ = _banco(dados)
    assert sorted((c, k) for c, k, _ in itens) == [("ajustes", "fica"), ("retomadas", "fica")]
    assert NOME not in json.dumps(itens)


def test_venda_pela_tela_chega_ao_banco_e_a_auditoria(servidor, monkeypatch):  # noqa: F811
    m, porta, dados = servidor
    monkeypatch.setenv("MRMOTOS_PAINEL_BANCO", "duplo")
    venda = {"id": "c9", "status": "confirmada", "moto": "MT-07 2022", "valor": 45900, "data": "2026-09-20", "vendedor": "Bruna"}
    assert pedir(porta, "POST", "/api/vendas", "ana", venda)[0] == 200
    meta = {"mes": "2026-11", "loja": 20, "vendedores": {}}
    assert pedir(porta, "POST", "/api/metas", "ana", meta)[0] == 200
    itens, registros = _banco(str(dados))
    colecoes = {(c, k): json.loads(v) for c, k, v in itens}
    assert colecoes[("vendas", "c9")]["status"] == "confirmada" and ("metas", "2026-11") in colecoes
    assert len(registros) == (dados / "registros_log.jsonl").read_text(encoding="utf-8").count("\n") >= 1
    monkeypatch.setenv("MRMOTOS_PAINEL_BANCO", "banco")          # lendo do banco, a tela vê a mesma venda
    status, _, r = pedir(porta, "GET", "/api/vendas", "ana")
    assert status == 200 and r["c9"]["moto"] == "MT-07 2022"


def test_saude_mostra_a_comparacao_so_com_a_chave_ligada(tmp_path):
    sg = carregar(os.path.join(RAIZ, "saude_geral.py"), "saude_geral_banco_teste")
    pasta = str(tmp_path)
    fontes = lambda ligado: {f["fonte"]: f for f in sg.fontes_painel(pasta, chatguru_ligado=False, banco_ligado=ligado)["fontes"]}
    assert "banco_painel" not in fontes(False)
    assert sg.estado(fontes(True)["banco_painel"]) == "amarelo"          # ligada, sem comparação ainda
    agora = __import__("datetime").datetime.now().isoformat(timespec="seconds")
    (tmp_path / "painel_banco_comparacao.json").write_text(json.dumps({"em": agora, "diferencas": 0}), encoding="utf-8")
    assert sg.estado(fontes(True)["banco_painel"]) == "verde"
    (tmp_path / "painel_banco_comparacao.json").write_text(json.dumps({"em": agora, "diferencas": 3}), encoding="utf-8")
    banco = fontes(True)["banco_painel"]
    assert sg.estado(banco) == "vermelho" and banco["mensagem"] == "3 diferença(s) entre o banco e os arquivos"


def test_vigia_compara_uma_vez_por_dia_e_so_com_a_chave(projeto, monkeypatch):
    vg = carregar(os.path.join(projeto, "vigiar.py"), "vigiar_banco_teste")
    dados = os.path.join(projeto, "dados")
    avisos = []
    assert vg.comparar_banco_diario(avisos.append, dados, "2026-11-03") is None      # chave desligada
    monkeypatch.setenv("MRMOTOS_PAINEL_BANCO", "duplo")
    vg._armazem.gravar(os.path.join(dados, "vendas.json"), {"c1": {"status": "confirmada"}})
    assert vg.comparar_banco_diario(avisos.append, dados, "2026-11-03")["diferencas"] == 0
    assert vg.comparar_banco_diario(avisos.append, dados, "2026-11-03") is None      # já comparou hoje
    assert os.path.exists(os.path.join(dados, "painel_banco_comparacao.json")) and not avisos
