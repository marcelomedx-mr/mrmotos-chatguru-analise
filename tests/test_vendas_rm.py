# -*- coding: utf-8 -*-
"""Vendas do RevendaMais lidas do Gmail: o que fica guardado, o telefone como impressão digital e o cruzamento
com as conversas. Todos os nomes, números e valores daqui são inventados."""

import json
import os
import ssl
import sys
from datetime import date
from email.message import EmailMessage

import pytest

from conftest import carregar

CORPO_VENDA = """*## : : : ALERTA Revenda Mais : : : Venda*

### *Resumo da operação: Venda*
* - Data de Venda:* 14/10/2026
* - Vendedor:* FULANA DE TAL VENDEDORA
* - Veículo:* HONDA CB 500 X
* - Ano:* 2023/2023
* - Placa/Chassi:* ABC1D23
* - Preço fipe:* 0,00
* - Dias de Estoque:* 12 dias
* - Valor da Venda:* R$ 11.111,00
* - Usuário:* FULANA
* - KM de entrada:* 1234 Km

### *Cliente*
* - Nome:* Cliente Inventado Da Silva
* - Telefone:* {telefone}
* - Email:* inventado@exemplo.com

### *Valores da Venda*
* - Valor entrada *: R$ 9.999,00
* - Margem de Lucro *: R$ 1.112,00 = 0,00% sobre o valor de venda

### *Formas de pagamento*
Dinheiro : 11.111,00
*Data:* 14/10/2026
*Descrição:* ENTREGUE AO GERENTE INVENTADO
"""


def corpo(telefone="(62) 99876-5432"):
    return CORPO_VENDA.replace("{telefone}", telefone)


@pytest.fixture
def vr(projeto, tmp_path, monkeypatch):
    m = carregar(os.path.join(projeto, "vendas_rm.py"), "vendas_rm_teste")
    monkeypatch.setattr(m, "VENDAS_PATH", str(tmp_path / "dados" / "vendas_rm.json"))
    monkeypatch.setattr(m, "CHAVE_PATH", str(tmp_path / "dados" / "chave_telefones.bin"))
    return m


def test_telefone_vira_ddd_e_oito_digitos(vr):
    mesmo = {vr.normalizar_telefone(t) for t in ("(62) 99876-5432", "62 9 9876-5432", "+55 62 99876-5432",
                                                 "5562998765432", "556298765432", "6298765432")}
    assert mesmo == {"6298765432"}
    assert vr.normalizar_telefone("(62) 3333-4444") == "6233334444"   # fixo
    for invalido in ("", None, "99876-5432", "123", "0800 123 4567"):
        assert vr.normalizar_telefone(invalido) is None, invalido


def test_impressao_e_estavel_e_nao_revela_o_numero(vr):
    chave = vr.chave()
    assert vr.chave() == chave and len(chave) == 32   # criada uma vez e reaproveitada
    a, b = vr.impressao("(62) 99876-5432", chave), vr.impressao("556298765432", chave)
    assert a == b and "98765432" not in a
    assert vr.impressao("(62) 99876-5432", b"x" * 32) != a   # outra chave, outra impressão
    assert vr.impressao("", chave) is None


def test_venda_guarda_so_o_necessario(vr):
    chave = vr.chave()
    v = vr.ler_venda("Venda - #1234567 HONDA CB 500 X - ABC1D23", corpo(), chave)
    assert v == {"rm_id": "1234567", "data": "2026-10-14", "vendedor": "FULANA DE TAL VENDEDORA",
                 "veiculo": "HONDA CB 500 X", "ano": "2023/2023", "tel": vr.impressao("62998765432", chave)}
    texto = json.dumps(v, ensure_ascii=False)
    for dado in ("Inventado", "inventado@", "98765432", "ABC1D23", "11.111", "9.999", "GERENTE"):
        assert dado not in texto, dado


def test_venda_sem_telefone_ou_vendedor_generico_e_outros_alertas(vr):
    chave = vr.chave()
    v = vr.ler_venda("Venda - #1 HONDA CB 500 X - abc1d23", corpo("").replace("FULANA DE TAL VENDEDORA", "MR Motos"), chave)
    assert v["tel"] is None and v["vendedor"] is None
    html = "<p>" + corpo().replace("\n", "<br>") + "</p>"
    assert vr.ler_venda("Venda - #2 HONDA - x", html, chave)["tel"] == vr.impressao("62998765432", chave)
    for assunto in ("Entrada de estoque - #3 HONDA - x", "Devolução - #4 BMW - x",
                    "Novo lead no CRM do Revenda Mais - [Aniversário de Compra] vendedor: X - 16/10/2026"):
        assert vr.ler_venda(assunto, corpo(), chave) is None


def test_mesclar_e_inicio_da_leitura(vr):
    antigas = [{"rm_id": "1", "data": "2026-09-01", "tel": None}, {"rm_id": "2", "data": "2026-09-10", "tel": "a"}]
    novas = [{"rm_id": "2", "data": "2026-09-10", "tel": "b"}, {"rm_id": "3", "data": "2026-09-12", "tel": None}]
    r = vr.mesclar(antigas, novas)
    assert [(v["rm_id"], v["tel"]) for v in r] == [("1", None), ("2", "b"), ("3", None)]
    assert vr.inicio_da_leitura([], date(2026, 10, 16)) == date(2026, 6, 18)
    assert vr.inicio_da_leitura(r, date(2026, 10, 16)) == date(2026, 9, 2)


def test_cruzamento_pelo_telefone(vr):
    vendas = [{"data": "2026-10-14", "tel": "t1", "vendedor": "V", "veiculo": "HONDA CB 500 X", "ano": "2023"},
              {"data": "2026-11-20", "tel": "t1", "vendedor": "W", "veiculo": "OUTRA", "ano": "2024"},
              {"data": "2026-08-01", "tel": "t2", "vendedor": "V", "veiculo": "XRE", "ano": "2020"},
              {"data": "2026-10-01", "tel": None, "vendedor": "V", "veiculo": "SEM TEL", "ano": "2020"}]
    r = vr.cruzar([("comprou", "t1", "2026-10-01"), ("posvenda", "t2", "2026-09-20"),
                   ("na_folga", "t1", "2026-10-16"), ("outro", "t9", "2026-10-01"), ("sem_tel", None, "2026-10-01")], vendas)
    assert r["comprou"] == {"data": "2026-10-14", "vendedor": "V", "veiculo": "HONDA CB 500 X", "ano": "2023", "pos_venda": False}
    assert r["posvenda"]["pos_venda"] is True and r["posvenda"]["veiculo"] == "XRE"
    assert r["na_folga"]["data"] == "2026-10-14" and r["na_folga"]["pos_venda"] is False   # comprou 2 dias antes de escrever
    assert "outro" not in r and "sem_tel" not in r


def test_vendedor_das_vendas_do_estoque(vr):
    """Quadro de metas (2026-10-20): o Dossiê não guarda o vendedor; ele vem do e-mail da mesma venda, pelo dia e
    pelo veículo. Cada e-mail responde por uma venda só; sem par seguro, a venda fica sem vendedor."""
    emails = [{"data": "2026-10-14", "vendedor": "FULANA VENDEDORA", "veiculo": "HONDA CB 500 X", "ano": "2023/2023"},
              {"data": "2026-10-14", "vendedor": "BELTRANO", "veiculo": "YAMAHA MT-07", "ano": "2022"},
              {"data": "2026-10-15", "vendedor": "CICLANO", "veiculo": "XRE 300 SAHARA", "ano": "2024"},
              {"data": "2026-10-16", "vendedor": "A", "veiculo": "CG 160", "ano": "2020"},
              {"data": "2026-10-16", "vendedor": "B", "veiculo": "FAN 125", "ano": "2019"},
              {"data": "2026-10-17", "vendedor": None, "veiculo": "BIZ", "ano": "2021"}]
    estoque = [{"veiculo": "YAMAHA MT07", "ano": "2022", "data": "2026-10-14", "url": None},
               {"veiculo": "Honda CB 500X", "ano": "2023", "data": "2026-10-14", "url": None},
               {"veiculo": "SAHARA 300", "ano": "2024", "data": "2026-10-15", "url": None},
               {"veiculo": "OUTRA MOTO", "ano": "2020", "data": "2026-10-16", "url": None},
               {"veiculo": "BIZ", "ano": "2021", "data": "2026-10-17", "url": None},
               {"veiculo": "PCX", "ano": "2023", "data": "2026-10-18", "url": None}]
    r = vr.vendedor_das_vendas(estoque, emails)
    assert [v.get("vendedor") for v in r] == ["BELTRANO", "FULANA VENDEDORA", "CICLANO", None, None, None]
    assert "vendedor" not in estoque[0], "não altera a lista recebida"
    assert all(set(v) <= {"veiculo", "ano", "data", "url", "vendedor"} for v in r), "nada do e-mail além do vendedor"
    # Venda única no dia casa mesmo com o nome do veículo diferente
    assert vr.vendedor_das_vendas([{"veiculo": "X", "ano": None, "data": "2026-10-15"}], emails)[0]["vendedor"] == "CICLANO"
    assert vr.vendedor_das_vendas(estoque, None) == [dict(v, vendedor=None) for v in estoque]


class CaixaFalsa:
    def __init__(self, mensagens, falhar=False):
        self.mensagens, self.falhar, self.buscas, self.saiu = mensagens, falhar, [], False

    def login(self, usuario, senha):
        if self.falhar:
            raise OSError("sem rede")

    def list(self):
        return "OK", [b'(\\HasNoChildren \\All) "/" "[Gmail]/Todos os e-mails"']

    def select(self, pasta, readonly=False):
        assert readonly and pasta == '"[Gmail]/Todos os e-mails"'
        return "OK", [b"1"]

    def search(self, charset, *criterios):
        self.buscas.append(criterios)
        return "OK", [" ".join(str(i + 1) for i in range(len(self.mensagens))).encode()]

    def fetch(self, numero, partes):
        assert "PEEK" in partes   # não marca como lido
        return "OK", [(b"", self.mensagens[int(numero) - 1])]

    def logout(self):
        self.saiu = True


def test_gmail_confere_certificado_e_nome_do_servidor(vr, monkeypatch):
    """A senha de app só vai para o imap.gmail.com de verdade: contexto TLS que confere certificado e nome."""
    pedidos = []

    def imap_falso(host, **kw):
        pedidos.append((host, kw))
        return CaixaFalsa([])

    monkeypatch.setattr(vr.imaplib, "IMAP4_SSL", imap_falso)
    assert vr.buscar("loja@exemplo.com", "abcd efgh", date(2026, 10, 1), b"k" * 32) == []
    (host, kw), = pedidos
    assert host == "imap.gmail.com"
    contexto = kw.get("ssl_context")
    assert contexto is not None, "sem ssl_context o imaplib não confere o certificado"
    assert contexto.verify_mode == ssl.CERT_REQUIRED and contexto.check_hostname


# Como o Gmail marca os alertas verdadeiros ao receber (formato conferido em 2026-10-23, sem dados do alerta)
GMAIL_OK = ("mx.google.com; dkim=pass header.i=@revendamais.com.br header.s=s1; "
            "spf=pass smtp.mailfrom=bounces@em.revendamais.com.br; "
            "dmarc=pass (p=NONE sp=NONE dis=NONE) header.from=revendamais.com.br")


def mensagem(assunto, texto):
    msg = EmailMessage()
    msg["Authentication-Results"] = GMAIL_OK
    msg["From"], msg["Subject"] = "info@revendamais.com.br", assunto
    msg.set_content(texto)
    return msg.as_bytes()


def test_script_le_o_gmail_e_grava_sem_dado_pessoal(projeto, tmp_path, monkeypatch):
    sys.path.insert(0, projeto)
    script = carregar(os.path.join(projeto, "scripts", "00d_vendas_rm.py"), "vendas_rm_00d")
    sys.path.remove(projeto)
    vr = script.vendas_rm
    monkeypatch.setattr(vr, "VENDAS_PATH", str(tmp_path / "dados" / "vendas_rm.json"))
    monkeypatch.setattr(vr, "CHAVE_PATH", str(tmp_path / "dados" / "chave_telefones.bin"))

    monkeypatch.setattr(vr, "credenciais", lambda: None)
    assert script.main() == script.AUSENTE and not os.path.exists(vr.VENDAS_PATH)

    monkeypatch.setattr(vr, "credenciais", lambda: ("loja@exemplo.com", "abcd efgh ijkl mnop"))
    caixa = CaixaFalsa([mensagem("Venda - #7 HONDA CB 500 X - ABC1D23", corpo()),
                        mensagem("Entrada de estoque - #8 YAMAHA - x", corpo())])
    assert script.main(conectar=lambda: caixa) == 0 and caixa.saiu
    assert caixa.buscas and caixa.buscas[0][:2] == ("FROM", '"info@revendamais.com.br"')
    salvo = open(vr.VENDAS_PATH, encoding="utf-8").read()
    dados = json.loads(salvo)
    assert [v["rm_id"] for v in dados["vendas"]] == ["7"] and dados["vendas"][0]["tel"]
    for dado in ("Inventado", "inventado@", "98765432", "ABC1D23", "11.111"):
        assert dado not in salvo, dado

    # Falha na leitura: mantém o que já tinha
    assert script.main(conectar=lambda: CaixaFalsa([], falhar=True)) == 1
    assert open(vr.VENDAS_PATH, encoding="utf-8").read() == salvo


def mensagem_de(remetente, assunto, texto, autenticacao=(GMAIL_OK,)):
    msg = EmailMessage()
    for resultado in autenticacao:   # na ordem em que aparecem no e-mail; o Gmail põe o dele primeiro
        msg["Authentication-Results"] = resultado
    msg["From"], msg["Subject"] = remetente, assunto
    msg.set_content(texto)
    return msg.as_bytes()


def test_so_aceita_o_endereco_do_revendamais_no_from(vr):
    """A busca do Gmail por FROM aceita o endereço em qualquer parte do cabeçalho; o From é conferido de novo."""
    caixa = CaixaFalsa([
        mensagem_de("info@revendamais.com.br", "Venda - #7 HONDA", corpo()),
        mensagem_de("RevendaMais <INFO@RevendaMais.com.br>", "Venda - #8 HONDA", corpo()),
        mensagem_de('"info@revendamais.com.br" <alguem@exemplo.test>', "Venda - #9 HONDA", corpo()),
        mensagem_de("info@revendamais.com.br.exemplo.test", "Venda - #10 HONDA", corpo()),
    ])
    vendas = vr.buscar("loja@exemplo.com", "x", date(2026, 10, 1), b"k" * 32, conectar=lambda: caixa)
    assert sorted(v["rm_id"] for v in vendas) == ["7", "8"]


def test_so_aceita_alerta_com_dmarc_aprovado_pelo_gmail(vr):
    """Só vale o primeiro Authentication-Results (o do Gmail, no topo), do mx.google.com, com dmarc=pass para o
    domínio do RevendaMais. O domínio publica DMARC p=NONE, então um e-mail falso ainda pode chegar à caixa."""
    falso_no_corpo = "mx.google.com; dmarc=pass (p=NONE) header.from=revendamais.com.br"
    casos = {
        "7": (GMAIL_OK,),                                                                # alerta verdadeiro
        "8": (),                                                                         # sem cabeçalho do Gmail
        "9": ("mx.google.com; spf=fail; dmarc=fail (p=NONE) header.from=revendamais.com.br",),
        "10": ("mx.google.com; dmarc=pass (p=NONE) header.from=outro.exemplo.test",),    # aprovado para outro domínio
        "11": ("mx.exemplo.test; dmarc=pass (p=NONE) header.from=revendamais.com.br",),  # outro servidor
        "12": ("mx.google.com; spf=fail; dmarc=fail (p=NONE) header.from=revendamais.com.br", falso_no_corpo),
    }
    caixa = CaixaFalsa([mensagem_de("info@revendamais.com.br", f"Venda - #{n} HONDA", corpo(), autenticacao=a)
                        for n, a in casos.items()])
    vendas = vr.buscar("loja@exemplo.com", "x", date(2026, 10, 1), b"k" * 32, conectar=lambda: caixa)
    assert [v["rm_id"] for v in vendas] == ["7"], "o cabeçalho escrito pelo remetente (abaixo do do Gmail) não vale"
    # Como chega de verdade: o Gmail quebra o cabeçalho em várias linhas
    import email
    import email.policy
    bruto = (b"Authentication-Results: mx.google.com;\r\n"
             b"       dkim=pass header.i=@revendamais.com.br header.s=s1;\r\n"
             b"       spf=pass smtp.mailfrom=bounces@em.revendamais.com.br;\r\n"
             b"       dmarc=pass (p=NONE sp=NONE dis=NONE) header.from=revendamais.com.br\r\n"
             b"From: Revenda Mais <info@revendamais.com.br>\r\nSubject: Venda - #13 HONDA\r\n\r\nx\r\n")
    assert vr.autenticado_pelo_gmail(email.message_from_bytes(bruto, policy=email.policy.default))


def test_mensagem_ilegivel_e_pulada_sem_perder_as_outras(projeto, tmp_path, monkeypatch):
    """Um e-mail com charset desconhecido não derruba a leitura: é pulado, contado, e as outras vendas ficam."""
    ruim = (b"Authentication-Results: " + GMAIL_OK.encode() + b"\r\n"
            b"From: info@revendamais.com.br\r\nSubject: Venda - #8 YAMAHA\r\n"
            b"Content-Type: text/plain; charset=nao-existe\r\n\r\nData de Venda: 14/10/2026\r\n")
    sys.path.insert(0, projeto)
    script = carregar(os.path.join(projeto, "scripts", "00d_vendas_rm.py"), "vendas_rm_00d_ilegivel")
    sys.path.remove(projeto)
    vr = script.vendas_rm
    monkeypatch.setattr(vr, "VENDAS_PATH", str(tmp_path / "dados" / "vendas_rm.json"))
    monkeypatch.setattr(vr, "CHAVE_PATH", str(tmp_path / "dados" / "chave_telefones.bin"))
    ignoradas = []
    vendas = vr.buscar("loja@exemplo.com", "x", date(2026, 10, 1), b"k" * 32,
                       conectar=lambda: CaixaFalsa([ruim, mensagem("Venda - #7 HONDA", corpo())]), ignoradas=ignoradas)
    assert [v["rm_id"] for v in vendas] == ["7"] and ignoradas == ["LookupError"]
    # O script grava o que leu e não falha por causa da mensagem ruim
    monkeypatch.setattr(vr, "credenciais", lambda: ("loja@exemplo.com", "abcd efgh"))
    assert script.main(conectar=lambda: CaixaFalsa([ruim, mensagem("Venda - #7 HONDA", corpo())])) == 0
    assert [v["rm_id"] for v in json.load(open(vr.VENDAS_PATH, encoding="utf-8"))["vendas"]] == ["7"]


def test_corpo_lido_ate_o_limite_e_etiquetas_html_removidas(vr):
    assert vr.texto_plano("<p>Data</p><b>Venda</b>") == "Data Venda"
    assert len(vr.texto_plano("a" * (vr.CORPO_MAX + 500))) == vr.CORPO_MAX
    html_corpo = "<html><body><p>" + corpo().replace("\n", "<br>") + "</p></body></html>"
    venda = vr.ler_venda("Venda - #7 HONDA", html_corpo, b"k" * 32)
    assert venda["data"] == "2026-10-14" and venda["vendedor"] == "FULANA DE TAL VENDEDORA"
    assert venda["veiculo"] == "HONDA CB 500 X" and venda["ano"] == "2023/2023"


# ---------------------------------------------------------------- leitor único: vendas pelo Dossiê (specs/007)

@pytest.fixture(autouse=True)
def fonte_padrao(monkeypatch):
    """Os testes não dependem da chave gravada no registro desta máquina."""
    monkeypatch.setenv("MRMOTOS_VENDAS_RM_FONTE", "")


class RespostaFalsa:
    def __init__(self, corpo):
        self.corpo = corpo if isinstance(corpo, bytes) else json.dumps(corpo).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self):
        return self.corpo


IMPRESSAO = "0123456789abcdef01234567"
ROTA = {"versao": 1, "com_impressao": True, "vendas": [
    {"id": "rm-1", "data": "2026-10-14", "veiculo": "HONDA CB 500 X", "ano": "2023/2023", "vendedor": "FULANA",
     "tel": IMPRESSAO, "codigo": "MR21001"},
    {"id": "rm-2", "data": "2026-10-15", "veiculo": "YAMAHA", "ano": None, "vendedor": None, "tel": "nao-e-impressao",
     "codigo": None},
    {"id": "rm-3", "data": "ontem", "veiculo": "X"},   # dia estranho: pulada
]}


def script_00d(projeto, tmp_path, monkeypatch, nome):
    sys.path.insert(0, projeto)
    script = carregar(os.path.join(projeto, "scripts", "00d_vendas_rm.py"), nome)
    sys.path.remove(projeto)
    vr = script.vendas_rm
    monkeypatch.setattr(vr, "VENDAS_PATH", str(tmp_path / "dados" / "vendas_rm.json"))
    monkeypatch.setattr(vr, "CHAVE_PATH", str(tmp_path / "dados" / "chave_telefones.bin"))
    return script, vr


def test_com_a_chave_dossie_as_vendas_vem_da_rota_e_o_gmail_nao_e_aberto(projeto, tmp_path, monkeypatch):
    script, vr = script_00d(projeto, tmp_path, monkeypatch, "vendas_rm_00d_dossie")
    monkeypatch.setenv("MRMOTOS_VENDAS_RM_FONTE", "dossie")
    monkeypatch.setenv("MRMOTOS_DOSSIE_URL", "http://127.0.0.1:8768/")
    pedidos = []
    monkeypatch.setattr(vr, "credenciais", lambda: pytest.fail("o Gmail não deve ser aberto"))
    assert script.main(abrir=lambda url: pedidos.append(url) or RespostaFalsa(ROTA)) == 0
    assert pedidos == ["http://127.0.0.1:8768/api/vendas-rm"]
    dados = json.load(open(vr.VENDAS_PATH, encoding="utf-8"))
    assert dados["fonte"] == "dossie"
    assert [(v["id"], v["vendedor"], v["tel"], v["codigo"]) for v in dados["vendas"]] == [
        ("rm-1", "FULANA", IMPRESSAO, "MR21001"), ("rm-2", None, None, None)]
    assert not any("rm_id" in v for v in dados["vendas"])
    # O cruzamento com as conversas continua igual: a impressão é a mesma do Gmail (mesma chave)
    assert vr.cruzar([("c1", IMPRESSAO, "2026-10-10")], dados["vendas"])["c1"]["vendedor"] == "FULANA"


@pytest.mark.parametrize("resposta", [OSError("recusou"), b"nao e json", {"versao": 2, "vendas": []}, {"versao": 1}])
def test_rota_do_dossie_com_falha_mantem_a_ultima_leitura(projeto, tmp_path, monkeypatch, resposta):
    script, vr = script_00d(projeto, tmp_path, monkeypatch, "vendas_rm_00d_dossie_falha")
    monkeypatch.setenv("MRMOTOS_VENDAS_RM_FONTE", "dossie")
    assert script.main(abrir=lambda url: RespostaFalsa(ROTA)) == 0
    salvo = open(vr.VENDAS_PATH, encoding="utf-8").read()

    def abrir(url):
        if isinstance(resposta, Exception):
            raise resposta
        return RespostaFalsa(resposta)
    assert script.main(abrir=abrir) == 1
    assert open(vr.VENDAS_PATH, encoding="utf-8").read() == salvo


def test_voltar_ao_gmail_depois_do_dossie_nao_quebra(projeto, tmp_path, monkeypatch):
    """Rollback: sem a variável, o leitor do Gmail volta; as vendas do Dossiê (sem número do RevendaMais) saem."""
    script, vr = script_00d(projeto, tmp_path, monkeypatch, "vendas_rm_00d_volta")
    monkeypatch.setenv("MRMOTOS_VENDAS_RM_FONTE", "dossie")
    assert script.main(abrir=lambda url: RespostaFalsa(ROTA)) == 0
    monkeypatch.setenv("MRMOTOS_VENDAS_RM_FONTE", "gmail")
    assert vr.fonte() == "gmail"
    monkeypatch.setattr(vr, "credenciais", lambda: ("loja@exemplo.com", "abcd"))
    assert script.main(conectar=lambda: CaixaFalsa([mensagem("Venda - #7 HONDA CB 500 X - ABC1D23", corpo())])) == 0
    dados = json.load(open(vr.VENDAS_PATH, encoding="utf-8"))
    assert [v["rm_id"] for v in dados["vendas"]] == ["7"] and "fonte" not in dados


def test_historico_do_gmail_anterior_ao_dossie_continua(projeto, tmp_path, monkeypatch):
    """O Dossiê começou a guardar vendas depois do Painel: o que o Gmail já deu antes da 1ª venda dele fica."""
    script, vr = script_00d(projeto, tmp_path, monkeypatch, "vendas_rm_00d_historico")
    script.gravar(vr.VENDAS_PATH, {"vendas": [
        {"rm_id": "5", "data": "2026-06-01", "vendedor": "ANTIGA", "veiculo": "X", "ano": None, "tel": None},
        {"rm_id": "6", "data": "2026-10-14", "vendedor": "REPETIDA", "veiculo": "X", "ano": None, "tel": None}]})
    monkeypatch.setenv("MRMOTOS_VENDAS_RM_FONTE", "dossie")
    assert script.main(abrir=lambda url: RespostaFalsa(ROTA)) == 0
    assert script.main(abrir=lambda url: RespostaFalsa(ROTA)) == 0   # a segunda leitura não duplica
    vendas = json.load(open(vr.VENDAS_PATH, encoding="utf-8"))["vendas"]
    assert [v.get("rm_id") or v["id"] for v in vendas] == ["5", "rm-1", "rm-2"]


def test_a_chave_vale_do_ambiente_ou_do_registro_sem_reiniciar(vr, monkeypatch):
    monkeypatch.setenv("MRMOTOS_VENDAS_RM_FONTE", " Dossie ")
    assert vr.fonte() == "dossie"
    monkeypatch.setenv("MRMOTOS_VENDAS_RM_FONTE", "gmail")
    assert vr.fonte() == "gmail"
    monkeypatch.delenv("MRMOTOS_VENDAS_RM_FONTE")
    monkeypatch.setattr(vr.sys, "platform", "linux")   # sem registro: sem a variável, é o Gmail
    assert vr.fonte() == "gmail"


@pytest.mark.skipif(sys.platform != "win32", reason="registro só existe no Windows")
def test_nos_testes_a_chave_do_registro_nao_vale(vr, monkeypatch):
    """01/11/2026: com MRMOTOS_VENDAS_RM_FONTE=dossie gravada pelo setx desta máquina, os testes (e os subprocessos
    deles) liam o Dossiê de produção. Com MRMOTOS_SEM_REGISTRO=1 só vale o ambiente; sem ela, o registro vale como antes."""
    import winreg
    monkeypatch.setattr(winreg, "QueryValueEx", lambda chave, nome: ("dossie", 1))
    monkeypatch.delenv("MRMOTOS_VENDAS_RM_FONTE", raising=False)
    assert os.environ["MRMOTOS_SEM_REGISTRO"] == "1"          # tests/conftest.py
    assert vr.fonte() == "gmail"
    monkeypatch.delenv("MRMOTOS_SEM_REGISTRO")
    assert vr.fonte() == "dossie"                               # produção: o setx vale sem reiniciar
