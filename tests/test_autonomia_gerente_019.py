# -*- coding: utf-8 -*-
"""Spec 019, frente E (autonomia do gerente), com dados inventados. Cada rota: quem pode (sem login, login sem
vendedor, carteira, equipe, gerente), validação e efeito (arquivo gravado de forma atômica e linha de auditoria).

1. desligar e religar um login pela tela, sem apagar o login;
6. folgas pela tela (dados/folgas.json), só o gerente;
7. "copiou a mensagem sugerida" (id da conversa e origem, sem o texto).
"""

import json
from datetime import date, timedelta

import pytest

from test_servidor import pedir, servidor  # noqa: F401  (fixture reaproveitada)
from test_seguranca_painel import mudar_usuarios, novo_login

SENHA = "senha-segura-123"
BETO, DUDA = "Beto Vendedor", "Duda Vendedora"
CONTEUDO = {"meta": {"total_conversas": 3, "data_referencia_iso": "2026-11-06T10:00"}, "templates_retomada": [],
            "conversas": [
                {"id": "meu", "vendedor_principal": BETO, "vendedores": [BETO], "nome": "Cliente B",
                 "ultima_msg_iso": "2026-11-05T15:00", "msgs_lead": 4, "ultimo_autor": "lead"},
                {"id": "dela", "vendedor_principal": DUDA, "vendedores": [DUDA], "nome": "Cliente D",
                 "ultima_msg_iso": "2026-11-04T11:00", "msgs_lead": 2, "ultimo_autor": "vendedor"},
                {"id": "outro", "vendedor_principal": "Ana", "vendedores": ["Ana"], "nome": "Segredo A"}]}


@pytest.fixture
def loja(servidor, tmp_path, monkeypatch):  # noqa: F811
    m, porta, dados = servidor
    dash = tmp_path / "dashboard"
    dash.mkdir()
    monkeypatch.setattr(m, "DASHBOARD_DIR", str(dash))
    (dash / "data.js").write_text("const DASHBOARD_DATA = " + json.dumps(CONTEUDO) + ";", encoding="utf-8")
    for nome, arq in (("FOLGAS_PATH", "folgas.json"), ("MENSAGENS_COPIADAS_PATH", "mensagens_copiadas.jsonl")):
        monkeypatch.setattr(m, nome, str(dados / arq))
    novo_login(m, "carla")                                   # sem vendedor e sem ser gerente
    novo_login(m, "duda", vendedor=DUDA, escopo="equipe")    # vendedora que vê a equipe
    novo_login(m, "marcelo")                                 # o dono: gerente pelo nome
    return m, porta, dados


def _registros(dados, tipo=None):
    caminho = dados / "registros_log.jsonl"
    linhas = [json.loads(l) for l in caminho.read_text(encoding="utf-8").splitlines() if l.strip()] if caminho.exists() else []
    return [r for r in linhas if tipo is None or r["tipo"] == tipo]


def _sem_temporario(pasta):
    assert not list(pasta.glob("*.tmp")), "gravação atômica: nenhum .tmp sobra"


# ── 1. desligar e religar o login ────────────────────────────────────────────────────────────────────────────────

def test_lista_de_logins_so_para_o_gerente_e_sem_segredos(loja):
    m, porta, _ = loja
    mudar_usuarios(m, beto={"convite": {"hash": "h" * 64, "expira": "2099-01-01T00:00"}})
    for quem in (None, "carla", "beto", "duda"):
        assert pedir(porta, "GET", "/api/usuarios", quem)[0] == (401 if quem is None else 403)
    status, _, lista = pedir(porta, "GET", "/api/usuarios", "ana")
    assert status == 200 and set(lista) == {"ana", "beto", "carla", "duda", "marcelo"}
    assert lista["beto"] == {"vendedor": BETO, "gerente": False, "escopo": "carteira", "ativo": True,
                             "convite_pendente": True, "desligado_em": None, "desligado_por": None}
    assert lista["ana"]["gerente"] is True and lista["carla"]["escopo"] == "time" and lista["duda"]["escopo"] == "equipe"
    texto = json.dumps(lista)
    assert "salt" not in texto and "hash" not in texto and "h" * 64 not in texto


def test_gerente_desliga_e_religa_o_login_sem_apagar(loja):
    m, porta, dados = loja
    hash_antes = m.carregar(m.USUARIOS_PATH, {})["beto"]["hash"]
    # sessão aberta por cookie antes de desligar
    _, cab, _ = pedir(porta, "POST", "/api/login", None, {"usuario": "beto", "senha": SENHA})
    cookie = {"Cookie": cab["Set-Cookie"].split(";")[0]}
    assert pedir(porta, "GET", "/api/eu", None, extra=cookie)[0] == 200
    status, _, corpo = pedir(porta, "POST", "/api/usuarios/acesso", "ana", {"usuario": "beto", "ativo": False})
    assert status == 200 and corpo["usuario"] == {**corpo["usuario"], "ativo": False, "desligado_por": "ana"}
    gravado = m.carregar(m.USUARIOS_PATH, {})["beto"]
    assert gravado["hash"] == hash_antes and gravado["desligado"] is True and gravado["vendedor"] == BETO
    # cai na hora: a sessão por cookie, a senha (Basic) e o login novo
    assert pedir(porta, "GET", "/api/eu", None, extra=cookie)[0] == 401
    assert pedir(porta, "GET", "/api/eu", "beto")[0] == 401
    status, cab, corpo = pedir(porta, "POST", "/api/login", None, {"usuario": "beto", "senha": SENHA})
    assert status == 403 and "Set-Cookie" not in cab and "desligado" in corpo["erro"]
    assert pedir(porta, "POST", "/api/login", None, {"usuario": "beto", "senha": "errada-e-longa"})[0] == 401
    # religar devolve o acesso com a mesma senha
    assert pedir(porta, "POST", "/api/usuarios/acesso", "ana", {"usuario": "beto", "ativo": True})[0] == 200
    assert "desligado" not in m.carregar(m.USUARIOS_PATH, {})["beto"]
    assert pedir(porta, "GET", "/api/eu", "beto")[0] == 200
    linhas = _registros(dados, "login_acesso")
    assert [(r["id"], r["por"], r["antes"]["ativo"], r["depois"]["ativo"]) for r in linhas] == [
        ("beto", "ana", True, False), ("beto", "ana", False, True)]
    _sem_temporario(dados)


def test_troca_de_senha_nao_religa_o_login(loja, monkeypatch):
    m, porta, _ = loja
    assert pedir(porta, "POST", "/api/usuarios/acesso", "ana", {"usuario": "beto", "ativo": False})[0] == 200
    monkeypatch.setattr(m.getpass, "getpass", lambda _: "outra-senha-sintetica-1")
    m.criar_usuario("beto")
    assert m.carregar(m.USUARIOS_PATH, {})["beto"].get("desligado") is True


@pytest.mark.parametrize("quem, corpo, codigo", [
    (None, {"usuario": "beto", "ativo": False}, 401),
    ("carla", {"usuario": "beto", "ativo": False}, 403),
    ("beto", {"usuario": "duda", "ativo": False}, 403),
    ("duda", {"usuario": "beto", "ativo": False}, 403),
    ("ana", {"usuario": "ana", "ativo": False}, 409),        # ninguém desliga o próprio login
    ("ana", {"usuario": "marcelo", "ativo": False}, 403),    # o login do dono não sai pela tela
    ("ana", {"usuario": "ninguem", "ativo": False}, 404),
    ("ana", {"usuario": "beto", "ativo": "nao"}, 400),
    ("ana", {"usuario": "", "ativo": False}, 400),
    ("ana", {"usuario": ["beto"], "ativo": False}, 400),
])
def test_desligar_login_permissoes_e_validacao(loja, quem, corpo, codigo):
    m, porta, dados = loja
    assert pedir(porta, "POST", "/api/usuarios/acesso", quem, corpo)[0] == codigo
    assert not m.carregar(m.USUARIOS_PATH, {})["beto"].get("desligado")
    assert not _registros(dados, "login_acesso")


def test_gerente_desliga_outro_gerente_so_se_for_o_dono(loja):
    m, porta, _ = loja
    mudar_usuarios(m, duda={"gerente": True})
    assert pedir(porta, "POST", "/api/usuarios/acesso", "ana", {"usuario": "duda", "ativo": False})[0] == 403
    assert pedir(porta, "POST", "/api/usuarios/acesso", "marcelo", {"usuario": "duda", "ativo": False})[0] == 200


def test_desligar_o_que_ja_esta_desligado_nao_suja_a_auditoria(loja):
    _, porta, dados = loja
    for _ in range(2):
        assert pedir(porta, "POST", "/api/usuarios/acesso", "ana", {"usuario": "beto", "ativo": False})[0] == 200
    assert pedir(porta, "POST", "/api/usuarios/acesso", "ana", {"usuario": "carla", "ativo": True})[0] == 200
    assert len(_registros(dados, "login_acesso")) == 1


# ── 6. folgas pela tela ──────────────────────────────────────────────────────────────────────────────────────────

def _dia(n):
    return (date.today() + timedelta(days=n)).isoformat()


def test_folgas_so_o_gerente_le_e_grava(loja):
    _, porta, dados = loja
    corpo = {"vendedor": BETO, "adicionar": [_dia(1)]}
    for quem in (None, "carla", "beto", "duda"):
        esperado = 401 if quem is None else 403
        assert pedir(porta, "GET", "/api/folgas", quem)[0] == esperado
        assert pedir(porta, "POST", "/api/folgas", quem, corpo)[0] == esperado
    assert not (dados / "folgas.json").exists()


def test_gerente_registra_e_tira_folgas(loja):
    _, porta, dados = loja
    assert pedir(porta, "GET", "/api/folgas", "ana")[2] == {"folgas": {}}
    status, _, corpo = pedir(porta, "POST", "/api/folgas", "ana",
                             {"vendedor": BETO, "adicionar": [_dia(3), _dia(1), _dia(1)]})
    assert status == 200 and corpo["folgas"] == {BETO: [_dia(1), _dia(3)]}
    assert json.loads((dados / "folgas.json").read_text(encoding="utf-8")) == {BETO: [_dia(1), _dia(3)]}
    pedir(porta, "POST", "/api/folgas", "ana", {"vendedor": DUDA, "adicionar": [_dia(-2)]})
    status, _, corpo = pedir(porta, "POST", "/api/folgas", "ana", {"vendedor": BETO, "remover": [_dia(1), _dia(3)]})
    assert status == 200 and corpo["folgas"] == {DUDA: [_dia(-2)]}       # sem dia nenhum, o nome sai
    assert pedir(porta, "GET", "/api/folgas", "ana")[2] == {"folgas": {DUDA: [_dia(-2)]}}
    linhas = _registros(dados, "folgas")
    assert [(r["id"], r["antes"], r["depois"]) for r in linhas] == [
        (BETO, [], [_dia(1), _dia(3)]), (DUDA, [], [_dia(-2)]), (BETO, [_dia(1), _dia(3)], [])]
    _sem_temporario(dados)


def test_folga_que_nao_muda_nada_nao_grava(loja):
    _, porta, dados = loja
    pedir(porta, "POST", "/api/folgas", "ana", {"vendedor": BETO, "adicionar": [_dia(1)]})
    assert pedir(porta, "POST", "/api/folgas", "ana", {"vendedor": BETO, "adicionar": [_dia(1)], "remover": [_dia(9)]})[0] == 200
    assert len(_registros(dados, "folgas")) == 1


@pytest.mark.parametrize("corpo", [
    {"vendedor": BETO, "adicionar": ["2026-13-01"]},
    {"vendedor": BETO, "adicionar": ["amanhã"]},
    {"vendedor": BETO, "adicionar": [_dia(-61)]},            # semana fechada há muito tempo não muda
    {"vendedor": BETO, "adicionar": [_dia(400)]},
    {"vendedor": BETO, "adicionar": "2026-11-20"},
    {"vendedor": BETO},
    {"vendedor": "Pessoa Que Não Existe", "adicionar": [_dia(1)]},
    {"vendedor": "", "adicionar": [_dia(1)]},
    {"vendedor": BETO, "adicionar": [_dia(1 + k) for k in range(370)]},
])
def test_folgas_validam_o_pedido(loja, corpo):
    _, porta, dados = loja
    assert pedir(porta, "POST", "/api/folgas", "ana", corpo)[0] == 400
    assert not (dados / "folgas.json").exists()


def test_folga_de_quem_ja_esta_no_arquivo_pode_sair_mesmo_fora_do_painel(loja):
    _, porta, dados = loja
    (dados / "folgas.json").write_text(json.dumps({"Ex Vendedor": [_dia(2)]}), encoding="utf-8")
    assert pedir(porta, "POST", "/api/folgas", "ana", {"vendedor": "Ex Vendedor", "remover": [_dia(2)]})[2]["folgas"] == {}


# ── 7. copiou a mensagem sugerida ────────────────────────────────────────────────────────────────────────────────

def _copiadas(dados):
    caminho = dados / "mensagens_copiadas.jsonl"
    return [json.loads(l) for l in caminho.read_text(encoding="utf-8").splitlines()] if caminho.exists() else []


def test_copiou_a_mensagem_fica_registrado_sem_o_texto(loja):
    _, porta, dados = loja
    status, _, corpo = pedir(porta, "POST", "/api/mensagem-copiada", "beto", {"id": "meu", "origem": "ia", "tela": "fila"})
    assert status == 200 and corpo == {"ok": True}
    [linha] = _copiadas(dados)
    assert {k: linha[k] for k in ("id", "por", "vendedor", "origem", "modelo", "tela", "ultima_msg_iso", "msgs_lead",
                                  "ultimo_autor")} == {
        "id": "meu", "por": "beto", "vendedor": BETO, "origem": "ia", "modelo": None, "tela": "fila",
        "ultima_msg_iso": "2026-11-05T15:00", "msgs_lead": 4, "ultimo_autor": "lead"}
    assert "Cliente B" not in json.dumps(linha, ensure_ascii=False)
    # o mesmo clique logo em seguida não vira outra linha
    assert pedir(porta, "POST", "/api/mensagem-copiada", "beto", {"id": "meu", "origem": "ia"})[2] == {"ok": True, "repetido": True}
    pedir(porta, "POST", "/api/mensagem-copiada", "beto", {"id": "meu", "origem": "baixa_preco", "modelo": "etapa-1"})
    assert [l["origem"] for l in _copiadas(dados)] == ["ia", "baixa_preco"]


@pytest.mark.parametrize("quem, corpo, codigo", [
    (None, {"id": "meu", "origem": "ia"}, 401),
    ("carla", {"id": "meu", "origem": "ia"}, 403),            # sem vendedor: nenhuma conversa
    ("beto", {"id": "dela", "origem": "ia"}, 403),            # fora da carteira
    ("beto", {"id": "nao-existe", "origem": "ia"}, 403),      # carteira: como nas outras gravações, 403 antes de 404
    ("ana", {"id": "nao-existe", "origem": "ia"}, 404),
    ("beto", {"id": "meu", "origem": "texto livre"}, 400),
    ("beto", {"id": "meu", "origem": "ia", "modelo": "x" * 41}, 400),
    ("beto", {"id": "meu", "origem": "ia", "tela": "<b>"}, 400),
    ("beto", {"id": "../meu", "origem": "ia"}, 400),
    ("beto", {"id": "meu", "origem": "ia", "texto": "Oi Cliente B"}, 400),   # o texto nunca vem
])
def test_copiou_permissoes_e_validacao(loja, quem, corpo, codigo):
    _, porta, dados = loja
    assert pedir(porta, "POST", "/api/mensagem-copiada", quem, corpo)[0] == codigo
    assert not _copiadas(dados)


def test_copiou_equipe_e_gerente_em_qualquer_conversa(loja):
    _, porta, dados = loja
    assert pedir(porta, "POST", "/api/mensagem-copiada", "duda", {"id": "meu", "origem": "objecao"})[0] == 200
    assert pedir(porta, "POST", "/api/mensagem-copiada", "ana", {"id": "dela", "origem": "modelo"})[0] == 200
    assert [(l["por"], l["vendedor"]) for l in _copiadas(dados)] == [("duda", DUDA), ("ana", None)]


# ── 3. horário da loja configurável ──────────────────────────────────────────────────────────────────────────────

PADRAO = {"0": [8, 18], "1": [8, 18], "2": [8, 18], "3": [8, 18], "4": [8, 18], "5": [8, 12], "6": None}
NOVO = {"0": [9, 19], "1": [9, 19], "2": [9, 19], "3": [9, 19], "4": [9, 19], "5": None, "6": None}


def _proxima_segunda():
    hoje = date.today()
    return (hoje + timedelta(days=7 - hoje.weekday())).isoformat()


@pytest.fixture
def com_horario(loja, monkeypatch):
    m, porta, dados = loja
    monkeypatch.setattr(m, "HORARIO_LOJA_PATH", str(dados / "horario_loja.json"))
    return m, porta, dados


def test_todo_login_le_o_horario_e_sem_login_nao(com_horario):
    _, porta, _ = com_horario
    assert pedir(porta, "GET", "/api/horario-loja", None)[0] == 401
    for quem in ("ana", "beto", "carla", "duda"):
        status, _, corpo = pedir(porta, "GET", "/api/horario-loja", quem)
        assert status == 200
        assert corpo["vigente"] == {"vale_desde": None, "dias": PADRAO, "semana": [8, 18], "sabado": [8, 12],
                                    "texto": "seg a sex 8h–18h, sáb 8h–12h"}
        assert corpo["proxima"] is None


def test_gerente_muda_o_horario_e_vale_da_proxima_segunda(com_horario):
    m, porta, dados = com_horario
    assert pedir(porta, "POST", "/api/horario-loja", None, {"dias": NOVO})[0] == 401
    for quem in ("beto", "carla", "duda"):
        assert pedir(porta, "POST", "/api/horario-loja", quem, {"dias": NOVO})[0] == 403
    status, _, corpo = pedir(porta, "POST", "/api/horario-loja", "ana", {"dias": NOVO})
    assert status == 200 and corpo["vigente"]["dias"] == PADRAO
    assert corpo["proxima"]["vale_desde"] == _proxima_segunda() and corpo["proxima"]["dias"] == NOVO
    assert corpo["proxima"]["texto"] == "seg a sex 9h–19h"
    arquivo = json.loads((dados / "horario_loja.json").read_text(encoding="utf-8"))
    assert arquivo["versoes"] == [{"vale_desde": _proxima_segunda(), "dias": NOVO, "por": "ana",
                                   "em": arquivo["versoes"][0]["em"]}]
    # mudou de ideia antes da segunda: a versão pendente é trocada, não somada
    outro = dict(NOVO, **{"5": [8, 13]})
    pedir(porta, "POST", "/api/horario-loja", "ana", {"dias": outro})
    assert [v["dias"] for v in json.loads((dados / "horario_loja.json").read_text(encoding="utf-8"))["versoes"]] == [outro]
    # voltar para o horário que vale hoje cancela a mudança
    status, _, corpo = pedir(porta, "POST", "/api/horario-loja", "ana", {"dias": PADRAO})
    assert status == 200 and corpo["proxima"] is None
    assert json.loads((dados / "horario_loja.json").read_text(encoding="utf-8"))["versoes"] == []
    linhas = _registros(dados, "horario_loja")
    assert [(l["antes"]["proxima"], l["depois"]["proxima"]) for l in linhas] == [(None, NOVO), (NOVO, outro), (outro, None)]
    _sem_temporario(dados)


def test_versao_que_ja_vale_fica_no_arquivo(com_horario):
    """Semana passada não muda: a versão que já começou fica guardada (o jogo recalcula as semanas abertas com ela)."""
    m, porta, dados = com_horario
    antiga = {"vale_desde": "2026-01-05", "dias": NOVO, "por": "ana", "em": "2026-01-01T10:00"}
    (dados / "horario_loja.json").write_text(json.dumps({"versoes": [antiga]}), encoding="utf-8")
    corpo = pedir(porta, "GET", "/api/horario-loja", "beto")[2]
    assert corpo["vigente"]["dias"] == NOVO and corpo["vigente"]["vale_desde"] == "2026-01-05"
    pedir(porta, "POST", "/api/horario-loja", "ana", {"dias": PADRAO})
    versoes = json.loads((dados / "horario_loja.json").read_text(encoding="utf-8"))["versoes"]
    assert versoes[0] == antiga and versoes[1]["dias"] == PADRAO and versoes[1]["vale_desde"] == _proxima_segunda()


@pytest.mark.parametrize("corpo", [{"dias": {**PADRAO, "6": [8, 12]}}, {"dias": {**PADRAO, "0": [18, 8]}},
                                   {"dias": "seg a sex"}, {}, {"dias": {k: None for k in PADRAO}}])
def test_horario_valida_o_pedido(com_horario, corpo):
    _, porta, dados = com_horario
    status, _, resposta = pedir(porta, "POST", "/api/horario-loja", "ana", corpo)
    assert status == 400 and resposta["erro"]
    assert not (dados / "horario_loja.json").exists()


def test_data_js_leva_o_horario_para_a_tela(com_horario):
    _, porta, dados = com_horario

    def horario_no_data_js(quem):
        texto = pedir(porta, "GET", "/data.js", quem)[2].decode("utf-8")
        return json.loads(texto[texto.index("{"):texto.rstrip().rstrip(";").rindex("}") + 1])["horario_loja"]
    for quem in ("ana", "beto", "carla", "duda"):
        assert horario_no_data_js(quem)["vigente"]["dias"] == PADRAO
    pedir(porta, "POST", "/api/horario-loja", "ana", {"dias": NOVO})
    for quem in ("ana", "beto", "carla", "duda"):         # sem esperar o atualizar: a montagem guardada é refeita
        assert horario_no_data_js(quem)["proxima"]["dias"] == NOVO
