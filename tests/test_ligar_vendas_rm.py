# -*- coding: utf-8 -*-
"""Vendas do RevendaMais ligadas às conversas (vendas_rm.py, "cascata venda ↔ conversa", e scripts/ligar_vendas_rm.py).

Regras do dono (2026-11-07): telefone → certo (com e sem DDD, com e sem o 9, dos dois lados: contato, número digitado
na conversa e número do e-mail); nome do e-mail parecido com o do contato e conversa ativa perto da venda → forte;
moto citada + vendedor da venda + janela de 30 dias antes a 3 depois, candidata única → provável; várias → ambígua;
nenhuma → salão. Só certo, forte e revisado contam como venda confirmada. Tudo sintético: nomes e números inventados."""
import inspect
import json
import os
import shutil
import subprocess
import sys
from email.message import EmailMessage

import pytest

from conftest import carregar
import sintetico

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHAVE = b"k" * 32
CHAVES_DA_VENDA_RM = {"data", "vendedor", "veiculo", "ano", "metodo", "confianca"}


@pytest.fixture
def vr(projeto, tmp_path, monkeypatch):
    m = carregar(os.path.join(projeto, "vendas_rm.py"), "vendas_rm_cascata")
    monkeypatch.setattr(m, "VENDAS_PATH", str(tmp_path / "dados" / "vendas_rm.json"))
    monkeypatch.setattr(m, "CHAVE_PATH", str(tmp_path / "dados" / "chave_telefones.bin"))
    monkeypatch.setattr(m, "VARIANTES_PATH", str(tmp_path / "dados" / "vendas_rm_variantes.json"))
    monkeypatch.setattr(m, "LIGADAS_PATH", str(tmp_path / "dados" / "vendas_ligadas.json"))
    return m


# ──────────────────────────────────────────────
# Variações do telefone
# ──────────────────────────────────────────────

def test_variacoes_do_telefone_com_e_sem_ddd_e_com_e_sem_o_9(vr):
    forma = "6298765432"   # DDD + 8 últimos dígitos
    for escrito in ("(62) 99876-5432", "62 9876-5432", "+55 62 99876-5432", "556298765432", "062 99876-5432",
                    "(62) 9 9876-5432", "(62) 999876-5432"):   # o último com um 9 a mais
        assert forma in vr.variacoes_telefone(escrito), escrito
    # Sem DDD: completa com o DDD da conversa e com o da loja (62)
    assert vr.variacoes_telefone("99876-5432", ("11",)) == {"1198765432", "6298765432"}
    assert vr.variacoes_telefone("9876-5432", ("11",)) == {"1198765432", "6298765432"}
    assert vr.variacoes_telefone("99876-5432") == {"6298765432"}
    # Com outro DDD não vira 62
    assert vr.variacoes_telefone("(11) 99876-5432") == {"1198765432"}
    # O que não tem cara de telefone não gera forma nenhuma
    for nada in ("123.456.789-09", "12345678909", "R$ 85.000,00", "2026", "45000", "", None):
        assert vr.variacoes_telefone(nada) == set(), nada
    # As impressões das variações batem com a do número completo
    assert vr.impressoes("9876-5432", CHAVE, ("62",)) == {vr.impressao("(62) 99876-5432", CHAVE)}


def test_numeros_digitados_pelo_cliente(vr):
    texto = "meu outro número é 9 9876-5432, cpf 123.456.789-09, paguei R$ 45.000 em 2026"
    numeros = vr.numeros_digitados(texto)
    assert len(numeros) == 1 and "6298765432" in vr.variacoes_telefone(numeros[0])
    mensagens = [{"is_lead": True, "texto": "me chama no 98111-2222", "tipo": "chat"},
                 {"is_lead": False, "texto": "o da loja é (62) 3333-4444", "tipo": "chat"},
                 {"is_lead": True, "texto": "", "tipo": "audio", "link": "a1"}]
    assert list(vr.textos_do_cliente(mensagens)) == ["me chama no 98111-2222"]
    assert list(vr.textos_do_cliente(mensagens, {"a1": "anota aí 98222-3333"}.get)) == [
        "me chama no 98111-2222", "anota aí 98222-3333"]
    # Sem DDD, o número digitado é completado com o DDD do contato e com o da loja
    ficha = vr.ficha_de_telefones("c1", "5511990000001", vr.textos_do_cliente(mensagens), "2026-10-01", CHAVE)
    assert ficha["tels"] == {vr.impressao("(11) 99000-0001", CHAVE)}
    assert ficha["digitados"] == {vr.impressao("(11) 98111-2222", CHAVE), vr.impressao("(62) 98111-2222", CHAVE)}
    assert vr.impressao("(62) 3333-4444", CHAVE) not in ficha["digitados"], "número escrito pela equipe não conta"


# ──────────────────────────────────────────────
# Cascata (o caminho do 03)
# ──────────────────────────────────────────────

def _venda(vr, rm_id, data, tel=None, veiculo="HONDA CB 500 X", vendedor="BRUNA COSTA"):
    return {"rm_id": rm_id, "data": data, "vendedor": vendedor, "veiculo": veiculo, "ano": "2023/2023",
            "tel": vr.impressao(tel, CHAVE) if tel else None}


def _ficha(vr, chat_id, telefone, textos=(), primeiro_dia="2026-10-10"):
    mensagens = [{"is_lead": True, "texto": t, "tipo": "chat"} for t in textos]
    return vr.ficha_de_telefones(chat_id, telefone, vr.textos_do_cliente(mensagens), primeiro_dia, CHAVE)


def test_cascata_pelo_telefone_dos_dois_lados(vr):
    v_sem9 = _venda(vr, "1", "2026-10-15", "62 9876-5432")           # e-mail sem o 9, contato com o 9
    v_digitado = _venda(vr, "2", "2026-10-15", "(62) 98111-2222")    # o cliente digitou o número sem DDD
    v_sem_ddd = _venda(vr, "3", "2026-10-15", "99333-4444")          # e-mail sem DDD: impressão vem das variantes
    v_antes = _venda(vr, "4", "2026-08-01", "(62) 99444-5555")       # comprou 40 dias antes de escrever
    v_loja = _venda(vr, "5", "2026-10-15", "(62) 97777-8888")        # número digitado em 4 conversas
    vendas = [v_sem9, v_digitado, v_sem_ddd, v_antes, v_loja]
    assert v_sem_ddd["tel"] is None
    variantes = {vr.id_venda(v_sem_ddd, CHAVE): vr.impressoes("99333-4444", CHAVE, ("62",))}
    fichas = [_ficha(vr, "c_sem9", "5562998765432"),
              _ficha(vr, "c_digitado", "5511990000001", ["pode chamar no 98111-2222"]),
              _ficha(vr, "c_sem_ddd", "5562993334444"),
              _ficha(vr, "c_antes", "5562994445555"),
              *[_ficha(vr, f"c_loja{i}", f"556297000000{i}", ["liga na loja 97777-8888"]) for i in range(4)]]
    compras, ligacoes, por_venda = vr.ligar_conversas(fichas, vendas, CHAVE, variantes, {})

    assert set(ligacoes) == {"c_sem9", "c_digitado", "c_sem_ddd"}
    for item in ligacoes.values():
        assert set(item) == CHAVES_DA_VENDA_RM and (item["metodo"], item["confianca"]) == ("telefone", "certo")
        assert vr.conta_como_venda(item)
    # compra_rm do telefone continua com o formato de antes; o pós-venda fica só no compra_rm
    assert set(compras["c_sem9"]) == {"data", "vendedor", "veiculo", "ano", "pos_venda"}
    assert compras["c_antes"]["pos_venda"] is True and "c_antes" not in ligacoes
    assert not any(c.startswith("c_loja") for c in compras)
    assert vr.resumo_das_ligacoes(vendas, por_venda, CHAVE) == {
        "vendas": 5, "telefone": 3, "nome": 0, "moto": 0, "revisado": 0, "salao": 2}


def test_cascata_nome_moto_e_revisado_e_provavel_nao_conta(vr, tmp_path):
    vn = _venda(vr, "11", "2026-10-15", "(62) 90000-0011")
    vm = _venda(vr, "12", "2026-10-15", "(62) 90000-0012")
    vrev = _venda(vr, "13", "2026-10-15", "(62) 90000-0013")
    vs = _venda(vr, "14", "2026-10-15", "(62) 90000-0014")
    vt = _venda(vr, "15", "2026-10-15", "(62) 90000-0015")
    vendas = [vn, vm, vrev, vs, vt]
    i = {k: vr.id_venda(v, CHAVE) for k, v in (("n", vn), ("m", vm), ("r", vrev), ("s", vs), ("t", vt))}
    assert all(vr.RE_ID_VENDA.match(x) for x in i.values()) and len(set(i.values())) == 5
    ligadas = {"versao": 1, "ligacoes": [
        {"venda": i["n"], "chat_id": "cn", "metodo": "nome", "confianca": "forte"},
        {"venda": i["m"], "chat_id": "cm", "metodo": "moto", "confianca": "certo"},   # o arquivo não promove
        {"venda": i["r"], "chat_id": "cr", "metodo": "revisado", "confianca": "certo"},
        {"venda": i["s"], "chat_id": None, "metodo": "revisado", "confianca": "certo"},   # salão conferido
        {"venda": i["t"], "chat_id": "cx", "metodo": "nome", "confianca": "forte"},       # o telefone já ligou
        {"venda": "123", "chat_id": "cn", "metodo": "nome"}, {"venda": i["n"], "chat_id": "cn", "metodo": "telefone"},
        "linha estranha"]}
    os.makedirs(tmp_path / "dados", exist_ok=True)
    with open(vr.LIGADAS_PATH, "w", encoding="utf-8") as f:
        json.dump(ligadas, f)
    lidas = vr.ler_ligadas()
    assert set(lidas) == set(i.values()) and lidas[i["m"]] == {"chat_id": "cm", "metodo": "moto"}

    fichas = [_ficha(vr, c, f"55629700000{n}") for n, c in enumerate(("cn", "cm", "cr", "cx"))]
    fichas.append(_ficha(vr, "ct", "5562900000015"))
    compras, ligacoes, por_venda = vr.ligar_conversas(fichas, vendas, CHAVE, {}, lidas)
    assert {c: (x["metodo"], x["confianca"]) for c, x in ligacoes.items()} == {
        "cn": ("nome", "forte"), "cm": ("moto", "provavel"), "cr": ("revisado", "certo"), "ct": ("telefone", "certo")}
    assert all(set(x) == CHAVES_DA_VENDA_RM for x in ligacoes.values())
    # O provável aparece na conversa (venda_rm), mas não conta como venda nem vira compra_rm
    assert not vr.conta_como_venda(ligacoes["cm"]) and "cm" not in compras
    assert all(vr.conta_como_venda(ligacoes[c]) for c in ("cn", "cr", "ct"))
    assert (compras["cn"]["metodo"], compras["cr"]["metodo"]) == ("nome", "revisado")
    assert "cx" not in ligacoes and "cx" not in compras
    assert vr.resumo_das_ligacoes(vendas, por_venda, CHAVE) == {
        "vendas": 5, "telefone": 1, "nome": 1, "moto": 1, "revisado": 1, "salao": 1}


def test_revisado_corrige_um_provavel(vr, tmp_path):
    vm = _venda(vr, "21", "2026-10-15")
    vid = vr.id_venda(vm, CHAVE)
    os.makedirs(tmp_path / "dados", exist_ok=True)
    with open(vr.LIGADAS_PATH, "w", encoding="utf-8") as f:
        json.dump({"ligacoes": [{"venda": vid, "chat_id": "cq", "metodo": "revisado"},
                                {"venda": vid, "chat_id": "cm", "metodo": "moto"}]}, f)
    fichas = [_ficha(vr, "cm", "5562970000001"), _ficha(vr, "cq", "5562970000002")]
    compras, ligacoes, _ = vr.ligar_conversas(fichas, [vm], CHAVE, {}, vr.ler_ligadas())
    assert set(ligacoes) == {"cq"} and ligacoes["cq"]["metodo"] == "revisado" and "cq" in compras


# ──────────────────────────────────────────────
# Script: e-mails sintéticos → vendas_ligadas.json
# ──────────────────────────────────────────────

CORPO = """*## : : : ALERTA Revenda Mais : : : Venda*
### *Resumo da operação: Venda*
* - Data de Venda:* {data}
* - Vendedor:* {vendedor}
* - Veículo:* {veiculo}
* - Ano:* {ano}
* - Placa/Chassi:* ABC1D23
* - Valor da Venda:* R$ 11.111,00
### *Cliente*
* - Nome:* {nome}
* - Telefone:* {telefone}
* - Email:* inventado@exemplo.com
"""
GMAIL_OK = ("mx.google.com; dkim=pass header.i=@revendamais.com.br header.s=s1; "
            "spf=pass smtp.mailfrom=bounces@em.revendamais.com.br; "
            "dmarc=pass (p=NONE sp=NONE dis=NONE) header.from=revendamais.com.br")


class CaixaSoLeitura:
    """IMAP falso: confere que a caixa abre só para leitura e que nada é marcado como lido (BODY.PEEK)."""

    def __init__(self, mensagens):
        self.mensagens, self.saiu = mensagens, False

    def login(self, usuario, senha):
        pass

    def list(self):
        return "OK", [b'(\\HasNoChildren \\All) "/" "[Gmail]/Todos os e-mails"']

    def select(self, pasta, readonly=False):
        assert readonly
        return "OK", [b"1"]

    def search(self, charset, *criterios):
        return "OK", [" ".join(str(i + 1) for i in range(len(self.mensagens))).encode()]

    def fetch(self, numero, partes):
        assert "PEEK" in partes
        return "OK", [(b"", self.mensagens[int(numero) - 1])]

    def logout(self):
        self.saiu = True


# (rm_id, dia, vendedor, veículo, nome do comprador, telefone do comprador no e-mail): tudo inventado
ALERTAS = [
    ("770001", "20/10/2026", "BRUNA COSTA", "HONDA CG 160 FAN", "Fulano Inventado Um", "(62) 99876-5432"),
    ("770002", "20/10/2026", "BRUNA COSTA", "YAMAHA LANDER 250", "Ciclano Inventado Dois", "99333-4444"),
    ("770003", "20/10/2026", "RAFAEL DIAS", "HONDA PCX 160", "Mevio Inventado Tres", "(62) 98111-2222"),
    ("770004", "20/10/2026", "RAFAEL DIAS", "YAMAHA FAZER 250", "Beltrano Quimerico Dos Testes", "(62) 90000-1234"),
    ("770005", "20/10/2026", "BRUNA COSTA", "HONDA CB 500 X", "Sicrano Inexistente", "(62) 90000-5678"),
    ("770006", "20/10/2026", "CAIO MENDES", "KAWASAKI Z900", "Tiburcio Imaginario", "(62) 90000-9999"),
    ("770007", "20/10/2026", "BRUNA COSTA", "HONDA BIZ 125", "Anacleto Irreal", "(62) 90000-4321"),
]
BRUNA, RAFAEL, CAIO = sintetico.VENDEDORES[0], sintetico.VENDEDORES[1], sintetico.VENDEDORES[2]
# (chat_id, telefone do contato, nome do contato, responsável, [(dia, do cliente?, texto)])
CONVERSAS = [
    ("chat_tel", "5562998765432", "Contato Alfa", BRUNA, [("10", True, "quero a cg fan"), ("10", False, "temos")]),
    ("chat_sem_ddd", "5562993334444", "Contato Beta", BRUNA, [("11", True, "e a lander?"), ("11", False, "temos")]),
    ("chat_digitado", "5511990000001", "Contato Gama", RAFAEL,
     [("12", True, "pode chamar no 98111-2222"), ("12", False, "certo")]),
    ("chat_nome", "5562970001111", "Beltrano Quimerico", RAFAEL, [("13", True, "oi, boa tarde"), ("13", False, "oi")]),
    ("chat_moto", "5562970002222", "Contato Delta", BRUNA,
     [("15", True, "tem a cb 500x ainda?"), ("15", False, "tem sim")]),
    ("chat_amb1", "5562970003333", "Zeferino Postico", CAIO,
     [("16", True, "aqui é o Zeferino, meu nome é Joaquim Postico, quero a z900, meu zap 62 98888-7777"),
      ("16", False, "beleza")]),
    ("chat_amb2", "5562970004444", "Contato Epsilon", CAIO, [("17", True, "z900 disponivel?"), ("17", False, "sim")]),
]
DADOS_PESSOAIS = ("Fulano", "Ciclano", "Mevio", "Beltrano", "Quimerico", "Sicrano", "Tiburcio", "Anacleto", "Zeferino",
                  "Joaquim", "Postico", "98765432", "93334444", "98111", "81112222", "90000", "98888", "88887777",
                  "770001", "770004", "770006", "ABC1D23", "inventado@", "11.111")


def _mensagem(rm_id, dia, vendedor, veiculo, nome, telefone):
    msg = EmailMessage()
    msg["Authentication-Results"] = GMAIL_OK
    msg["From"], msg["Subject"] = "info@revendamais.com.br", f"Venda - #{rm_id} {veiculo} - ABC1D23"
    msg.set_content(CORPO.format(data=dia, vendedor=vendedor, veiculo=veiculo, ano="2024/2024", nome=nome,
                                 telefone=telefone))
    return msg.as_bytes()


def _conversa(chat_id, telefone, nome, responsavel, falas):
    mensagens = [{"criado_em": f"{dia}-10-2026 10:{n:02d}:00", "is_lead": lead, "texto": texto, "tipo": "chat",
                  "autor": "" if lead else responsavel, "status": "Recebida" if lead else "Enviada", "link": ""}
                 for n, (dia, lead, texto) in enumerate(falas)]
    return {"chat_id": chat_id, "phone": telefone, "chat_name": nome, "tags": {"nome_limpo": nome},
            "metricas": {"primeira_mensagem_iso": f"2026-10-{falas[0][0]}T10:00:00"}, "mensagens": mensagens}


@pytest.fixture
def base_cascata(projeto, tmp_path, monkeypatch):
    sys.path.insert(0, projeto)
    try:
        script = carregar(os.path.join(projeto, "scripts", "ligar_vendas_rm.py"), "ligar_vendas_rm_teste")
    finally:
        sys.path.remove(projeto)
    vr = script.vendas_rm
    dados = tmp_path / "dados"
    dados.mkdir(exist_ok=True)
    (dados / "chave_telefones.bin").write_bytes(CHAVE)
    vendas = [vr.ler_venda(f"Venda - #{a[0]} {a[3]} - ABC1D23", CORPO.format(
        data=a[1], vendedor=a[2], veiculo=a[3], ano="2024/2024", nome=a[4], telefone=a[5]), CHAVE) for a in ALERTAS]
    assert vendas[1]["tel"] is None, "telefone sem DDD no e-mail: a impressão da leitura não serve"
    convs = [_conversa(*c) for c in CONVERSAS]
    analise = [{"chat_id": c[0], "canal_origem": "OLX" if c[0] == "chat_moto" else "Site/Landing Page",
                "responsavel_inferido": c[3], "estagio_funil": "negociacao", "ia": {"tipo_negocio": "compra"},
                "interesse": {}} for c in CONVERSAS]
    for nome, conteudo in (("vendas_rm.json", {"vendas": vendas}), ("conversas_processadas.json", {"conversas": convs}),
                           ("analise_completa.json", {"conversas": analise})):
        with open(dados / nome, "w", encoding="utf-8") as f:
            json.dump(conteudo, f, ensure_ascii=False)
    monkeypatch.setattr(vr, "credenciais", lambda: ("loja@exemplo.com", "abcd efgh ijkl mnop"))
    return script, str(dados), str(tmp_path / "saida"), vendas, convs


def _ler(pasta, nome):
    with open(os.path.join(pasta, nome), encoding="utf-8") as f:
        return json.load(f)


def _sem_dado_pessoal(pasta):
    for nome in os.listdir(pasta):
        texto = open(os.path.join(pasta, nome), encoding="utf-8").read()
        for dado in DADOS_PESSOAIS:
            assert dado not in texto, (nome, dado)


def test_script_liga_vendas_dos_emails_sinteticos(base_cascata):
    script, dados, saida, vendas, convs = base_cascata
    caixa = CaixaSoLeitura([_mensagem(*a) for a in ALERTAS])
    assert script.main(["--dados", dados, "--saida", saida], conectar=lambda: caixa) == 0 and caixa.saiu
    ids = [script.vendas_rm.id_venda(v, CHAVE) for v in vendas]

    ligadas = {e["venda"]: e for e in _ler(saida, "vendas_ligadas.json")["ligacoes"]}
    assert {(e["chat_id"], e["metodo"], e["confianca"]) for e in ligadas.values()} == {
        ("chat_nome", "nome", "forte"), ("chat_moto", "moto", "provavel")}
    assert ligadas[ids[3]]["chat_id"] == "chat_nome" and ligadas[ids[4]]["chat_id"] == "chat_moto"
    # O número sem DDD do e-mail vira impressões das variações (só HMAC)
    variantes = _ler(saida, "vendas_rm_variantes.json")["vendas"]
    assert set(variantes) == {ids[1]}
    assert script.vendas_rm.impressao("(62) 99333-4444", CHAVE) in variantes[ids[1]]

    resumo = _ler(saida, "resumo_vendas_ligadas.json")
    assert resumo["vendas"] == 7 and resumo["ligadas"] == {"telefone": 3, "nome": 1, "revisado": 0, "moto_provavel": 1}
    assert resumo["telefone_por_origem"] == {"contato": 1, "variacao_do_email_no_contato": 1, "digitado": 1}
    assert (resumo["ambiguas"], resumo["salao"], resumo["contam_como_venda"]) == (1, 1, 4)
    assert resumo["por_vendedor"]["BRUNA COSTA"] == {"vendas": 4, "telefone": 2, "moto": 1, "salao": 1}
    assert resumo["emails"] == {"lidos": 7, "ilegiveis": 0, "pareados": 7, "impressao_diferente_do_dossie": 0}
    # O provável pela moto não entra na conversão (só certo, forte e revisado)
    assert resumo["conversao_por_canal"]["OLX"] == {"conversas": 1, "vendas": 0, "taxa": 0.0}

    # Ambígua: as duas conversas citam a Z900 com o mesmo vendedor; o lote vai mascarado para quem confere
    lote = _ler(saida, "ambiguos_01.json")
    (amb,) = lote["vendas"]
    assert amb["venda"] == ids[5] and amb["total_candidatas"] == 2
    assert {c["chat_id"] for c in amb["candidatas"]} == {"chat_amb1", "chat_amb2"}
    linhas = " ".join(l for c in amb["candidatas"] for l in c["linhas"])
    assert "z900" in linhas and "[NOME]" in linhas
    _sem_dado_pessoal(saida)


def test_script_sem_email_mantem_o_nome_e_aplica_as_revisoes(base_cascata, tmp_path):
    """Bug: rodar de novo com --sem-email (para aplicar as revisões sem reler o Gmail) apagava as ligações pelo nome,
    que só se refazem com o nome do comprador do e-mail."""
    script, dados, saida, vendas, convs = base_cascata
    assert script.main(["--dados", dados, "--saida", saida], conectar=lambda: CaixaSoLeitura(
        [_mensagem(*a) for a in ALERTAS])) == 0
    ids = [script.vendas_rm.id_venda(v, CHAVE) for v in vendas]
    revisoes = tmp_path / "revisoes.json"
    revisoes.write_text(json.dumps([{"venda": ids[5], "chat_id": "chat_amb2"}, {"venda": ids[6], "chat_id": None},
                                    {"venda": "v000000000000", "chat_id": "chat_amb1"}]), encoding="utf-8")

    def sem_gmail():
        raise AssertionError("--sem-email não abre o Gmail")
    assert script.main(["--dados", dados, "--saida", saida, "--sem-email", "--revisoes", str(revisoes)],
                       conectar=sem_gmail) == 0

    ligadas = {e["venda"]: (e["chat_id"], e["metodo"]) for e in _ler(saida, "vendas_ligadas.json")["ligacoes"]}
    assert ligadas == {ids[3]: ("chat_nome", "nome"), ids[4]: ("chat_moto", "moto"),
                       ids[5]: ("chat_amb2", "revisado"), ids[6]: (None, "revisado")}
    assert set(_ler(saida, "vendas_rm_variantes.json")["vendas"]) == {ids[1]}, "as variações do e-mail continuam"
    assert not [n for n in os.listdir(saida) if n.startswith("ambiguos_")]
    resumo = _ler(saida, "resumo_vendas_ligadas.json")
    assert resumo["ligadas"] == {"telefone": 3, "nome": 1, "revisado": 1, "moto_provavel": 1}
    assert (resumo["ambiguas"], resumo["salao"], resumo["salao_conferido"], resumo["contam_como_venda"]) == (0, 1, 1, 5)
    assert resumo["emails"] is None
    _sem_dado_pessoal(saida)

    # A rodada (03) lê o que o script gravou: venda_rm em cada conversa ligada
    vr = script.vendas_rm
    fichas = [vr.ficha_de_telefones(c["chat_id"], c["phone"], vr.textos_do_cliente(c["mensagens"]), "2026-10-10", CHAVE)
              for c in convs]
    compras, ligacoes, _ = vr.ligar_conversas(fichas, vendas, CHAVE, vr.ler_variantes(os.path.join(saida, "vendas_rm_variantes.json")),
                                              vr.ler_ligadas(os.path.join(saida, "vendas_ligadas.json")))
    assert {c: (x["metodo"], x["confianca"]) for c, x in ligacoes.items()} == {
        "chat_tel": ("telefone", "certo"), "chat_sem_ddd": ("telefone", "certo"), "chat_digitado": ("telefone", "certo"),
        "chat_nome": ("nome", "forte"), "chat_moto": ("moto", "provavel"), "chat_amb2": ("revisado", "certo")}
    assert set(compras) == set(ligacoes) - {"chat_moto"}


def test_03_liga_as_vendas_antes_de_analisar(base_cascata, projeto, monkeypatch):
    """O 03 calcula venda_rm antes do laço da análise (a revisão da classificação lê conv['venda_rm'] dentro dele) e
    usa os arquivos do script: telefone (com as variações), nome, moto e revisado."""
    script, dados, saida, vendas, convs = base_cascata
    assert script.main(["--dados", dados, "--saida", saida], conectar=lambda: CaixaSoLeitura(
        [_mensagem(*a) for a in ALERTAS])) == 0
    analise = carregar(os.path.join(projeto, "scripts", "03_analisar_conversas.py"), "analise_vendas_rm")
    for nome, caminho in (("VENDAS_PATH", os.path.join(dados, "vendas_rm.json")),
                          ("CHAVE_PATH", os.path.join(dados, "chave_telefones.bin")),
                          ("VARIANTES_PATH", os.path.join(saida, "vendas_rm_variantes.json")),
                          ("LIGADAS_PATH", os.path.join(saida, "vendas_ligadas.json"))):
        monkeypatch.setattr(analise.vendas_rm, nome, caminho)
    compras, ligacoes = analise.compras_revendamais(convs)
    assert {c: x["metodo"] for c, x in ligacoes.items()} == {
        "chat_tel": "telefone", "chat_sem_ddd": "telefone", "chat_digitado": "telefone", "chat_nome": "nome",
        "chat_moto": "moto"}
    assert all(set(x) == CHAVES_DA_VENDA_RM for x in ligacoes.values())
    assert "chat_moto" not in compras and compras["chat_nome"]["confianca"] == "forte"

    fonte = inspect.getsource(analise.main)
    assert fonte.index("compras_revendamais(conversas)") < fonte.index("conv['venda_rm'] =") < fonte.index(
        "# 2. Analisar cada conversa"), "venda_rm tem de existir antes do laço da análise"


def test_venda_rm_chega_ao_painel(base_pronta):
    """Na base sintética, a 1ª conversa comprou pelo telefone (venda_rm certo); a 2ª já tinha comprado (pós-venda:
    só compra_rm, sem venda_rm)."""
    texto = open(os.path.join(base_pronta, "dashboard", "data.js"), encoding="utf-8").read()
    dados = json.loads(texto[texto.index("{"):texto.rstrip().rstrip(";").rindex("}") + 1])
    convs = sintetico.gerar_conversas(160)
    ligadas = {c["id"]: c["venda_rm"] for c in dados["conversas"] if "venda_rm" in c}
    assert set(ligadas) == {convs[0].id}
    assert set(ligadas[convs[0].id]) == CHAVES_DA_VENDA_RM
    assert (ligadas[convs[0].id]["metodo"], ligadas[convs[0].id]["confianca"]) == ("telefone", "certo")


# ──────────────────────────────────────────────
# Painel (sandbox): o que conta como venda
# ──────────────────────────────────────────────

def test_regras_de_venda_do_revendamais_no_sandbox():
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    operacao = os.path.join(RAIZ, "sandbox_painel", "operacao.js")
    for teste in ("regras_venda.js", "regras_venda_rm.js"):
        r = subprocess.run([node, os.path.join(RAIZ, "tests", teste), operacao], capture_output=True, text=True,
                           encoding="utf-8")
        assert r.returncode == 0, teste + ": " + r.stdout + r.stderr
