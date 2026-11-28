# -*- coding: utf-8 -*-
"""Spec 019, frente E, itens 4 e 5 (decisões do dono de 08/11), com dados inventados.

4. Fila "Sem dono": lead novo (chegou nos últimos 7 dias) sem resposta de ninguém do time, sem transferência e sem
   venda. O vendedor vê a fila e "Assume": vira transferência registrada (ajustes_leads com responsavel = o vendedor do
   login e responsavel_em), que já conta na avaliação. Só se ainda estiver sem dono.
5. "Redistribuir" a carteira de quem saiu (só o gerente): as conversas abertas e quentes do desligado (prioridade média
   ou alta, mensagem nos últimos 30 dias) divididas em rodízio entre quem trabalha; o resto fica como está (sem dono
   ativo). Prévia antes de gravar; a gravação confere que a prévia não mudou.
"""

import json
import os

import pytest

from test_servidor import pedir, servidor  # noqa: F401  (fixture reaproveitada)
from test_seguranca_painel import mudar_usuarios, novo_login

BETO, CAIO, DUDA = "Beto Vendedor", "Caio Vendedor", "Duda Vendedora"
SV = "Sem vendedor"


def conversa(cid, dono=SV, primeira="2026-11-05T09:00", ultima="2026-11-05T09:00", prioridade="media", **extra):
    return {"id": cid, "vendedor_principal": dono, "vendedores": [] if dono == SV else [dono], "nome": f"Cliente {cid}",
            "telefone": "5562900000000", "primeira_msg_iso": primeira, "ultima_msg_iso": ultima, "prioridade": prioridade,
            "funil": "primeiro_contato", "canal": "Instagram", "marca": "Honda", "modelo": "CG 160", "msgs_lead": 2,
            "total_msgs": 3, **extra}


CONVERSAS = [
    # fila sem dono (referência 06/11 10h)
    conversa("novo1", primeira="2026-11-05T09:00", ultima="2026-11-05T09:30"),
    conversa("novo2", primeira="2026-11-02T08:00", ultima="2026-11-02T08:10"),
    conversa("velho", primeira="2026-10-20T09:00"),
    conversa("respondido", dono=BETO),
    conversa("transferido"),
    conversa("vendido"),
    # carteira do Caio (desligado)
    conversa("c1", dono=CAIO, ultima="2026-11-05T10:00", prioridade="alta", primeira="2026-10-01T09:00"),
    conversa("c2", dono=CAIO, ultima="2026-11-01T10:00", prioridade="media", primeira="2026-10-01T09:00"),
    conversa("c3", dono=CAIO, ultima="2026-11-05T10:00", prioridade="baixa", primeira="2026-10-01T09:00"),
    conversa("c4", dono=CAIO, ultima="2026-09-01T10:00", prioridade="alta", primeira="2026-08-01T09:00"),
    conversa("c5", dono=CAIO, ultima="2026-11-04T10:00", prioridade="alta", primeira="2026-10-01T09:00"),
    conversa("c6", dono=BETO, ultima="2026-11-03T10:00", prioridade="media", primeira="2026-10-01T09:00"),
    conversa("c7", dono=CAIO, ultima="2026-11-04T10:00", prioridade="alta", primeira="2026-10-01T09:00"),
    conversa("c8", dono=CAIO, ultima="2026-11-02T10:00", prioridade="baixa", primeira="2026-10-01T09:00"),
    conversa("c9", dono=CAIO, ultima="2026-11-04T10:00", prioridade="alta", primeira="2026-10-01T09:00",
             gargalo_cod="VENDA_FECHADA"),
]
AJUSTES = {
    "transferido": {"campos": {"responsavel": DUDA}, "por": "ana", "em": "2026-11-05T10:00", "obs": ""},
    "c6": {"campos": {"responsavel": CAIO}, "por": "ana", "em": "2026-10-10T10:00", "obs": ""},
    "c8": {"campos": {"prioridade": "alta"}, "por": "caio", "em": "2026-11-02T11:00", "obs": "corrigido"},
}
VENDAS = {"vendido": {"status": "confirmada", "moto": "CG", "data": "2026-11-05", "por": "beto", "em": "2026-11-05T12:00"},
          "c5": {"status": "confirmada", "moto": "CG", "data": "2026-11-05", "por": "caio", "em": "2026-11-05T12:00"}}
RETOMADAS = {"c7": [{"em": "2026-11-04T11:00", "por": "caio", "resultado": "perdido", "proximo_em": None, "obs": ""}]}


@pytest.fixture
def loja(servidor, tmp_path, monkeypatch):  # noqa: F811
    m, porta, dados = servidor
    dash = tmp_path / "dashboard"
    dash.mkdir()
    monkeypatch.setattr(m, "DASHBOARD_DIR", str(dash))
    conteudo = {"meta": {"total_conversas": len(CONVERSAS), "data_referencia_iso": "2026-11-06T10:00"},
                "templates_retomada": [], "conversas": CONVERSAS}
    (dash / "data.js").write_text("const DASHBOARD_DATA = " + json.dumps(conteudo) + ";", encoding="utf-8")
    (dados / "ajustes_leads.json").write_text(json.dumps(AJUSTES), encoding="utf-8")
    (dados / "vendas.json").write_text(json.dumps(VENDAS), encoding="utf-8")
    (dados / "retomadas.json").write_text(json.dumps(RETOMADAS), encoding="utf-8")
    (dados / "vendedores_inativos.json").write_text(json.dumps({CAIO: {"desde": "2026-11-06", "por": "ana"}}),
                                                     encoding="utf-8")
    novo_login(m, "carla")                                   # sem vendedor e sem ser gerente
    novo_login(m, "duda", vendedor=DUDA, escopo="equipe")
    novo_login(m, "caio", vendedor=CAIO)                     # desligado como vendedor, login ainda existe
    return m, porta, dados


def _registros(dados, tipo):
    caminho = dados / "registros_log.jsonl"
    linhas = [json.loads(l) for l in caminho.read_text(encoding="utf-8").splitlines() if l.strip()] if caminho.exists() else []
    return [r for r in linhas if r["tipo"] == tipo]


def _ajustes(dados):
    return json.loads((dados / "ajustes_leads.json").read_text(encoding="utf-8"))


# ── 4. fila "Sem dono" e "Assumir" ───────────────────────────────────────────────────────────────────────────────

def test_regra_da_fila_sem_dono(loja):
    m, _, _ = loja
    fila = m.fila_sem_dono(CONVERSAS, AJUSTES, VENDAS, "2026-11-06T10:00")
    assert [c["id"] for c in fila] == ["novo2", "novo1"]          # quem espera há mais tempo primeiro
    assert fila[1] == {"id": "novo1", "chegou_em": "2026-11-05T09:00", "ultima_msg_iso": "2026-11-05T09:30",
                       "canal": "Instagram", "marca": "Honda", "modelo": "CG 160", "prioridade": "media",
                       "funil": "primeiro_contato", "msgs_lead": 2}
    # o limite é de 7 dias para trás da referência
    assert [c["id"] for c in m.fila_sem_dono(CONVERSAS, AJUSTES, VENDAS, "2026-11-12T10:00")] == ["novo1"]


@pytest.mark.parametrize("quem", ["beto", "duda", "ana"])
def test_vendedor_e_gerente_veem_a_fila_sem_dados_do_cliente(loja, quem):
    _, porta, _ = loja
    status, _, corpo = pedir(porta, "GET", "/api/sem-dono", quem)
    assert status == 200 and [c["id"] for c in corpo["itens"]] == ["novo2", "novo1"]
    assert corpo["total"] == 2 and corpo["dias"] == 7 and corpo["referencia"] == "2026-11-06T10:00"
    texto = json.dumps(corpo)
    assert "Cliente" not in texto and "5562900000000" not in texto       # sem nome nem telefone antes de assumir


def test_fila_sem_dono_sem_login_e_sem_vendedor(loja):
    _, porta, _ = loja
    assert pedir(porta, "GET", "/api/sem-dono", None)[0] == 401
    assert pedir(porta, "GET", "/api/sem-dono", "carla")[0] == 403


def test_vendedor_assume_e_o_lead_entra_na_carteira_dele(loja):
    m, porta, dados = loja
    status, _, corpo = pedir(porta, "POST", "/api/sem-dono/assumir", "beto", {"id": "novo1"})
    assert status == 200
    gravado = _ajustes(dados)["novo1"]
    assert gravado["campos"] == {"responsavel": BETO} and gravado["por"] == "beto" and gravado["responsavel_por"] == "beto"
    assert gravado["responsavel_em"] == gravado["em"] and gravado["assumido"] is True
    assert gravado["ultima_msg_iso"] == "2026-11-05T09:30" and gravado["total_msgs"] == 3
    assert corpo["ajuste"] == gravado
    # saiu da fila e entrou na carteira do Beto (data.js e ficha)
    assert [c["id"] for c in pedir(porta, "GET", "/api/sem-dono", "duda")[2]["itens"]] == ["novo2"]
    texto = pedir(porta, "GET", "/data.js", "beto")[2].decode("utf-8")
    ids = [c["id"] for c in json.loads(texto[texto.index("{"):texto.rstrip().rstrip(";").rindex("}") + 1])["conversas"]]
    assert "novo1" in ids
    assert pedir(porta, "GET", "/api/conversa/novo1", "beto")[0] == 200
    # mais ninguém assume o mesmo lead
    assert pedir(porta, "POST", "/api/sem-dono/assumir", "duda", {"id": "novo1"})[0] == 409
    [linha] = _registros(dados, "lead_assumido")
    assert linha["id"] == "novo1" and linha["por"] == "beto" and linha["antes"] is None and linha["depois"] == gravado


def test_assumir_guarda_as_correcoes_que_ja_existiam(loja):
    _, porta, dados = loja
    ajustes = dict(AJUSTES, novo2={"campos": {"prioridade": "alta"}, "por": "ana", "em": "2026-11-03T09:00", "obs": "quente"})
    (dados / "ajustes_leads.json").write_text(json.dumps(ajustes), encoding="utf-8")
    assert pedir(porta, "POST", "/api/sem-dono/assumir", "duda", {"id": "novo2"})[0] == 200
    gravado = _ajustes(dados)["novo2"]
    assert gravado["campos"] == {"prioridade": "alta", "responsavel": DUDA} and gravado["obs"] == "quente"


# Revisão adversarial da 019 (achado 1): a transferência muda só o responsável. A conferência de um ajuste que já existia
# (por, em, total_msgs, ultima_msg_iso) fica como estava, senão uma correção desatualizada (a conversa mudou depois dela)
# voltaria a valer na tela, na fila e no jogo, e o aviso "A conversa mudou após esta conferência" sumiria.
CONFERENCIA = ("por", "em", "obs", "total_msgs", "ultima_msg_iso")
NOVO1_ANTIGO = {"campos": {"funil": "negociacao", "prioridade": "alta"}, "por": "ana", "em": "2026-11-05T09:10",
                "obs": "conferido", "total_msgs": 1, "ultima_msg_iso": "2026-11-05T09:00"}   # hoje: 3 msgs, última 09:30


def test_assumir_nao_revalida_correcao_desatualizada(loja):
    m, porta, dados = loja
    (dados / "ajustes_leads.json").write_text(json.dumps(dict(AJUSTES, novo1=NOVO1_ANTIGO)), encoding="utf-8")
    assert m.ajuste_desatualizado(NOVO1_ANTIGO, CONVERSAS[0])
    assert pedir(porta, "POST", "/api/sem-dono/assumir", "beto", {"id": "novo1"})[0] == 200
    gravado = _ajustes(dados)["novo1"]
    assert gravado["campos"] == dict(NOVO1_ANTIGO["campos"], responsavel=BETO)
    assert {k: gravado[k] for k in CONFERENCIA} == {k: NOVO1_ANTIGO[k] for k in CONFERENCIA}
    assert gravado["responsavel_por"] == "beto" and gravado["assumido"] is True
    assert gravado["responsavel_em"] > NOVO1_ANTIGO["em"]
    assert m.ajuste_desatualizado(gravado, CONVERSAS[0])               # a tela segue avisando


@pytest.mark.parametrize("quem, corpo, codigo", [
    (None, {"id": "novo1"}, 401),
    ("carla", {"id": "novo1"}, 403),          # sem vendedor
    ("ana", {"id": "novo1"}, 403),            # gerente sem vendedor: transfere pela ficha
    ("caio", {"id": "novo1"}, 403),           # vendedor desligado
    ("beto", {"id": "velho"}, 409),           # lead antigo sem dono fica com o gerente
    ("beto", {"id": "respondido"}, 409),
    ("beto", {"id": "transferido"}, 409),
    ("beto", {"id": "vendido"}, 409),
    ("beto", {"id": "nao-existe"}, 404),
    ("beto", {"id": "../x"}, 400),
    ("beto", {}, 400),
])
def test_assumir_permissoes_e_validacao(loja, quem, corpo, codigo):
    _, porta, dados = loja
    assert pedir(porta, "POST", "/api/sem-dono/assumir", quem, corpo)[0] == codigo
    assert _ajustes(dados) == AJUSTES
    assert not _registros(dados, "lead_assumido")


def test_gerente_ligado_a_vendedor_tambem_assume(loja):
    m, porta, dados = loja
    mudar_usuarios(m, ana={"vendedor": DUDA})
    assert pedir(porta, "POST", "/api/sem-dono/assumir", "ana", {"id": "novo1"})[0] == 200
    assert _ajustes(dados)["novo1"]["campos"]["responsavel"] == DUDA


# ── 5. redistribuir a carteira de quem saiu ──────────────────────────────────────────────────────────────────────

PLANO = [("c1", BETO, "alta"), ("c8", DUDA, "alta"), ("c6", BETO, "media"), ("c2", DUDA, "media")]


def test_previa_divide_as_quentes_em_rodizio_entre_quem_trabalha(loja):
    _, porta, _ = loja
    status, _, corpo = pedir(porta, "GET", "/api/redistribuir?vendedor=" + CAIO.replace(" ", "%20"), "ana")
    assert status == 200
    assert corpo["vendedor"] == CAIO and corpo["candidatos"] == [BETO, DUDA] and corpo["para"] == [BETO, DUDA]
    assert [(p["id"], p["para"], p["prioridade"]) for p in corpo["plano"]] == PLANO
    # revisão adversarial (achado 6): as abertas frias ou antigas vão para Sem dono (decisão do dono na spec); as
    # encerradas (venda, perda, venda fechada) ficam no histórico de quem saiu
    assert corpo["total"] == 4 and corpo["ficam_sem_dono"] == 2 and corpo["encerradas"] == 3   # c3, c4 | c5, c7, c9
    assert [(s["id"], s["prioridade"]) for s in corpo["sem_dono"]] == [("c3", "baixa"), ("c4", "alta")]
    assert corpo["regra"] == {"prioridades": ["alta", "media"], "dias": 30}
    assert len(corpo["assinatura"]) == 16
    assert "Cliente" not in json.dumps(corpo)                             # a tela junta pelo id


def test_previa_so_para_quem_o_gerente_escolher(loja):
    _, porta, _ = loja
    corpo = pedir(porta, "GET", "/api/redistribuir?vendedor=Caio%20Vendedor&para=Duda%20Vendedora", "ana")[2]
    assert {p["para"] for p in corpo["plano"]} == {DUDA}
    assert pedir(porta, "GET", "/api/redistribuir?vendedor=Caio%20Vendedor&para=Caio%20Vendedor", "ana")[0] == 400


def test_gerente_grava_a_redistribuicao_da_previa(loja):
    _, porta, dados = loja
    previa = pedir(porta, "GET", "/api/redistribuir?vendedor=Caio%20Vendedor", "ana")[2]
    status, _, corpo = pedir(porta, "POST", "/api/redistribuir", "ana", {"vendedor": CAIO, "assinatura": previa["assinatura"]})
    assert status == 200 and corpo["transferidas"] == 4 and corpo["ficam_sem_dono"] == 2
    ajustes = _ajustes(dados)
    assert {cid: ajustes[cid]["campos"]["responsavel"] for cid, _, _ in PLANO} == {cid: para for cid, para, _ in PLANO}
    assert ajustes["c8"]["campos"] == {"prioridade": "alta", "responsavel": DUDA} and ajustes["c8"]["obs"] == "corrigido"
    assert all(ajustes[cid]["responsavel_por"] == "ana" and ajustes[cid]["redistribuido_de"] == CAIO for cid, _, _ in PLANO)
    # sem ajuste antes: a conferência é a de agora; com ajuste (c6, c8), a conferência de antes fica
    assert all(ajustes[cid]["responsavel_em"] == ajustes[cid]["em"] and ajustes[cid]["por"] == "ana" for cid in ("c1", "c2"))
    assert {k: ajustes["c8"][k] for k in ("por", "em")} == {"por": "caio", "em": "2026-11-02T11:00"}
    assert ajustes["c8"]["responsavel_em"] > ajustes["c8"]["em"]
    # as frias ou antigas vão para Sem dono, registradas; as encerradas ficam com quem saiu
    assert all(ajustes[cid]["campos"] == {"responsavel": SV} and ajustes[cid]["redistribuido_de"] == CAIO
               and ajustes[cid]["responsavel_por"] == "ana" for cid in ("c3", "c4"))
    assert not {"c5", "c7", "c9"} & set(ajustes)
    linhas = _registros(dados, "redistribuicao")
    assert sorted(l["id"] for l in linhas) == sorted([cid for cid, _, _ in PLANO] + ["c3", "c4"])
    assert all(l["depois"]["campos"]["responsavel"] != CAIO for l in linhas)
    # de novo, nada a redistribuir nem a deixar sem dono
    depois = pedir(porta, "GET", "/api/redistribuir?vendedor=Caio%20Vendedor", "ana")[2]
    assert depois["total"] == 0 and depois["ficam_sem_dono"] == 0 and depois["encerradas"] == 3


def test_redistribuir_ignora_e_nao_revalida_ajuste_desatualizado(loja):
    """A prioridade e o gargalo de um ajuste desatualizado não valem no plano (como na tela); gravada a transferência,
    a conferência de antes fica e o ajuste continua desatualizado."""
    m, porta, dados = loja
    velho = {"por": "caio", "em": "2026-10-20T10:00", "obs": "", "total_msgs": 1, "ultima_msg_iso": "2026-10-20T09:00"}
    ajustes = dict(AJUSTES,
                   c1=dict(velho, campos={"prioridade": "baixa", "gargalo_cod": "VENDA_FECHADA"}),   # hoje alta e aberta
                   c3=dict(velho, campos={"prioridade": "alta", "funil": "negociacao"}))             # hoje baixa
    (dados / "ajustes_leads.json").write_text(json.dumps(ajustes), encoding="utf-8")
    previa = pedir(porta, "GET", "/api/redistribuir?vendedor=Caio%20Vendedor", "ana")[2]
    plano = {p["id"]: p["prioridade"] for p in previa["plano"]}
    assert plano.get("c1") == "alta" and "c3" not in plano
    assert pedir(porta, "POST", "/api/redistribuir", "ana", {"vendedor": CAIO, "assinatura": previa["assinatura"]})[0] == 200
    gravado = _ajustes(dados)["c1"]
    assert gravado["campos"] == {"prioridade": "baixa", "gargalo_cod": "VENDA_FECHADA", "responsavel": gravado["campos"]["responsavel"]}
    assert gravado["campos"]["responsavel"] != CAIO
    assert {k: gravado[k] for k in CONFERENCIA} == {k: velho[k] for k in CONFERENCIA}
    assert gravado["responsavel_por"] == "ana" and gravado["redistribuido_de"] == CAIO
    assert m.ajuste_desatualizado(gravado, CONVERSAS[6])


def test_redistribuir_recusa_se_a_carteira_mudou_depois_da_previa(loja):
    _, porta, dados = loja
    previa = pedir(porta, "GET", "/api/redistribuir?vendedor=Caio%20Vendedor", "ana")[2]
    ajustes = _ajustes(dados)
    ajustes["c1"] = {"campos": {"responsavel": DUDA}, "por": "ana", "em": "2026-11-06T11:00", "obs": ""}
    (dados / "ajustes_leads.json").write_text(json.dumps(ajustes), encoding="utf-8")
    status, _, corpo = pedir(porta, "POST", "/api/redistribuir", "ana", {"vendedor": CAIO, "assinatura": previa["assinatura"]})
    assert status == 409 and corpo["previa"]["total"] == 3
    assert _ajustes(dados) == ajustes and not _registros(dados, "redistribuicao")


@pytest.mark.parametrize("quem", [None, "carla", "beto", "duda"])
def test_redistribuir_so_o_gerente(loja, quem):
    _, porta, dados = loja
    esperado = 401 if quem is None else 403
    assert pedir(porta, "GET", "/api/redistribuir?vendedor=Caio%20Vendedor", quem)[0] == esperado
    assert pedir(porta, "POST", "/api/redistribuir", quem, {"vendedor": CAIO, "assinatura": "0" * 16})[0] == esperado
    assert _ajustes(dados) == AJUSTES


def test_redistribuir_so_de_quem_foi_desligado_e_com_quem_receber(loja):
    m, porta, dados = loja
    assert pedir(porta, "GET", "/api/redistribuir?vendedor=Beto%20Vendedor", "ana")[0] == 409
    assert pedir(porta, "GET", "/api/redistribuir", "ana")[0] == 400
    assert pedir(porta, "POST", "/api/redistribuir", "ana", {"vendedor": CAIO})[0] == 400
    # ninguém ativo para receber: a prévia diz, a gravação recusa
    (dados / "vendedores_inativos.json").write_text(json.dumps({CAIO: {}, BETO: {}}), encoding="utf-8")
    mudar_usuarios(m, duda={"desligado": True})
    previa = pedir(porta, "GET", "/api/redistribuir?vendedor=Caio%20Vendedor", "ana")[2]
    assert previa["candidatos"] == [] and previa["total"] == 0 and previa["ficam_sem_dono"] == 2
    assert pedir(porta, "POST", "/api/redistribuir", "ana", {"vendedor": CAIO, "assinatura": previa["assinatura"]})[0] == 409


# Revisão adversarial (achado 6): a fila "Sem dono" mostra também o cliente de quem saiu que escreveu de novo (depois do
# desligamento, nos últimos 7 dias, esperando resposta) e o que a redistribuição deixou sem dono e voltou a escrever.
VOLTAS = [
    conversa("volta", dono=CAIO, primeira="2026-08-01T09:00", ultima="2026-11-06T09:00",
             ult_msg_cliente_iso="2026-11-06T09:00", ultimo_autor="lead"),
    conversa("antes", dono=CAIO, primeira="2026-08-01T09:00", ultima="2026-11-05T09:00",
             ult_msg_cliente_iso="2026-11-05T09:00", ultimo_autor="lead"),            # escreveu antes do desligamento
    conversa("respondida", dono=CAIO, primeira="2026-08-01T09:00", ultima="2026-11-06T09:30",
             ult_msg_cliente_iso="2026-11-06T09:00", ultimo_autor="vendedor"),        # já respondida
    conversa("ativo", dono=BETO, primeira="2026-08-01T09:00", ultima="2026-11-06T09:00",
             ult_msg_cliente_iso="2026-11-06T09:00", ultimo_autor="lead"),            # dono trabalha: fica com ele
    conversa("fria", dono=CAIO, primeira="2026-08-01T09:00", ultima="2026-11-06T09:45",
             ult_msg_cliente_iso="2026-11-06T09:45", ultimo_autor="lead"),
    conversa("fria_velha", dono=CAIO, primeira="2026-08-01T09:00", ultima="2026-11-06T09:10",
             ult_msg_cliente_iso="2026-11-06T09:10", ultimo_autor="lead"),
]
AJUSTES_VOLTAS = dict(AJUSTES, **{cid: {"campos": {"responsavel": SV}, "por": "ana", "em": "2026-10-01T10:00", "obs": "",
                                         "responsavel_em": "2026-11-06T09:30", "responsavel_por": "ana",
                                         "redistribuido_de": CAIO} for cid in ("fria", "fria_velha", "volta")})
INATIVOS = {CAIO: {"desde": "2026-11-06", "por": "ana"}}


def test_fila_sem_dono_com_cliente_de_quem_saiu_que_escreveu_de_novo(loja):
    m, _, _ = loja
    ajustes = {k: v for k, v in AJUSTES_VOLTAS.items() if k != "volta"}
    fila = m.fila_sem_dono(CONVERSAS + VOLTAS, ajustes, VENDAS, "2026-11-06T10:00", INATIVOS)
    assert [c["id"] for c in fila] == ["novo2", "novo1", "volta", "fria"]
    volta = next(c for c in fila if c["id"] == "volta")
    assert volta["de_quem_saiu"] is True and volta["chegou_em"] == "2026-11-06T09:00"
    assert "Cliente" not in json.dumps(fila) and CAIO not in json.dumps(fila)
    # sem a lista dos desligados, só a regra do lead novo e o que foi deixado sem dono
    assert [c["id"] for c in m.fila_sem_dono(CONVERSAS + VOLTAS, ajustes, VENDAS, "2026-11-06T10:00")] == ["novo2", "novo1", "fria"]
    # passados 7 dias da mensagem, sai da fila (fica com o gerente)
    assert [c["id"] for c in m.fila_sem_dono(CONVERSAS + VOLTAS, ajustes, VENDAS, "2026-11-14T10:00", INATIVOS)] == []


def test_vendedor_assume_o_cliente_de_quem_saiu(loja):
    m, porta, dados = loja
    conteudo = {"meta": {"total_conversas": 1, "data_referencia_iso": "2026-11-06T10:00"}, "templates_retomada": [],
                "conversas": CONVERSAS + VOLTAS}
    with open(os.path.join(m.DASHBOARD_DIR, "data.js"), "w", encoding="utf-8") as f:
        f.write("const DASHBOARD_DATA = " + json.dumps(conteudo) + ";")
    (dados / "vendedores_inativos.json").write_text(json.dumps(INATIVOS), encoding="utf-8")
    ids = [c["id"] for c in pedir(porta, "GET", "/api/sem-dono", "duda")[2]["itens"]]
    assert ids == ["novo2", "novo1", "volta", "fria_velha", "fria"]          # sem ajuste: as três são de quem saiu
    assert pedir(porta, "POST", "/api/sem-dono/assumir", "beto", {"id": "volta"})[0] == 200
    assert _ajustes(dados)["volta"]["campos"]["responsavel"] == BETO and _ajustes(dados)["volta"]["assumido"] is True
    assert pedir(porta, "POST", "/api/sem-dono/assumir", "beto", {"id": "antes"})[0] == 409
    assert pedir(porta, "POST", "/api/sem-dono/assumir", "beto", {"id": "respondida"})[0] == 409
