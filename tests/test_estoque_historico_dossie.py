# -*- coding: utf-8 -*-
"""Histórico do estoque lido da rota do Dossiê (MRMOTOS_ESTOQUE_HISTORICO_FONTE=dossie; specs/012, item 1b).

Um leitor do site só: o Dossiê guarda quando cada anúncio apareceu, os preços e quando saiu, e publica em
GET /api/estoque/historico no formato do dados/estoque_historico.json. O Dossiê é falso (servidor HTTP local ou
função) e os dados são inventados."""

import json
import os
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from conftest import carregar
from test_estoque_central import URL, criar_dossie, gravar, item

HOJE = datetime.now().strftime("%Y-%m-%d")

# O mesmo formato que o 00b grava e que o Dossiê publica (com slug, código e "saiu" a mais)
HISTORICO = {"versao": 1, "inicio": "2026-08-01", "atualizado_em": "2026-10-03", "motos": {
    URL("aprovada-2020-2020"): {"slug": "aprovada-2020-2020", "codigo": "MR21001", "nome": "BMW APROVADA 2020/2020",
                                "marca": "BMW", "ano_modelo": 2020, "primeira_vez": "2026-08-01", "ultima_vez": "2026-10-03",
                                "precos": [["2026-08-01", 89900.0], ["2026-09-10", 84900.0]], "ausente_desde": None,
                                "ausente_ate": None, "saiu": False, "data_publicacao_site": "2026-08-01", "km": 40040,
                                "documentacao_ok": True},
    URL("rascunho-2022-2023"): {"slug": "rascunho-2022-2023", "codigo": None, "nome": "HONDA RASCUNHO 2022/2023",
                                "marca": "Honda", "ano_modelo": 2023, "primeira_vez": "2026-09-15", "ultima_vez": "2026-10-03",
                                "precos": [["2026-09-15", 30000.0]], "ausente_desde": "2026-10-03", "ausente_ate": "2026-10-03",
                                "saiu": False, "data_publicacao_site": "2026-09-15", "km": 5000, "documentacao_ok": None},
    URL("saiu-sem-registro"): {"slug": "saiu-sem-registro", "codigo": None, "nome": "SAIU SEM REGISTRO 2014/2014",
                               "marca": "Honda", "ano_modelo": 2014, "primeira_vez": "2026-08-20", "ultima_vez": "2026-09-26",
                               "precos": [["2026-08-20", 15000.0]], "ausente_desde": "2026-09-27", "ausente_ate": "2026-10-03",
                               "saiu": True, "data_publicacao_site": "2026-08-20", "km": 30000, "documentacao_ok": None},
}}


@pytest.fixture
def central(projeto, monkeypatch, tmp_path):
    m = carregar(os.path.join(projeto, "estoque_central.py"), "estoque_central_historico_teste")
    monkeypatch.setenv("MRMOTOS_DOSSIE_DIR", str(criar_dossie(tmp_path / "dossie")))
    return m


@pytest.fixture
def dossie_http(monkeypatch):
    """Dossiê falso que responde /api/estoque/historico com o corpo e o código que o teste pedir."""
    estado = {"corpo": json.dumps(HISTORICO).encode("utf-8"), "codigo": 200, "pedidos": []}

    class Rota(BaseHTTPRequestHandler):
        def do_GET(self):
            estado["pedidos"].append(self.path)
            self.send_response(estado["codigo"] if self.path == "/api/estoque/historico" else 404)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(estado["corpo"])

        def log_message(self, *_):
            pass

    servidor = ThreadingHTTPServer(("127.0.0.1", 0), Rota)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    monkeypatch.setenv("MRMOTOS_DOSSIE_URL", f"http://127.0.0.1:{servidor.server_address[1]}")
    yield estado
    servidor.shutdown()


def copiar(central, dados, historico=HISTORICO):
    ok, _ = central.atualizar_historico_dossie(str(dados), buscar=lambda: json.loads(json.dumps(historico)))
    assert ok


# ───────────── a chave ─────────────

def test_sem_a_chave_continua_como_antes(central, monkeypatch):
    assert central.fonte_historico() == "site"
    monkeypatch.setenv("MRMOTOS_ESTOQUE_HISTORICO_FONTE", "site")
    assert central.fonte_historico() == "site"
    monkeypatch.setenv("MRMOTOS_ESTOQUE_HISTORICO_FONTE", " Dossie ")
    assert central.fonte_historico() == "dossie"


def test_o_registro_do_setx_vale_mais_que_o_ambiente(central, monkeypatch):
    """Voltar atrás com setx vale sem reiniciar, mesmo que o servidor tenha subido com a variável no ambiente."""
    monkeypatch.setenv("MRMOTOS_ESTOQUE_HISTORICO_FONTE", "dossie")
    monkeypatch.setattr(central, "_registro", lambda nome: "site")
    assert central.fonte_historico() == "site"
    monkeypatch.setattr(central, "_registro", lambda nome: None)   # sem setx: vale o ambiente
    assert central.fonte_historico() == "dossie"


# ───────────── leitura da rota ─────────────

def test_rota_do_historico(central, dossie_http, tmp_path):
    assert central.historico_api()["motos"] == HISTORICO["motos"]
    assert dossie_http["pedidos"] == ["/api/estoque/historico"]


@pytest.mark.parametrize("corpo", [b"nao e json", b'{"versao": 99, "motos": {}}', b'{"versao": 1}', b"[]",
                                   b'{"versao": 1, "motos": {"x": {"nome": "sem primeira vez"}}}'])
def test_resposta_estranha_nao_vira_historico(central, dossie_http, corpo):
    dossie_http["corpo"] = corpo
    with pytest.raises(central.DossieSemResposta):
        central.historico_api()


def test_rota_fora_do_ar_mantem_a_ultima_copia_e_avisa_a_hora(central, dossie_http, tmp_path, monkeypatch):
    monkeypatch.setenv("MRMOTOS_ESTOQUE_HISTORICO_FONTE", "dossie")
    dados = tmp_path / "dados"
    assert central.atualizar_historico_dossie(str(dados))[0]
    dossie_http["codigo"] = 500
    ok, mensagem = central.atualizar_historico_dossie(str(dados))
    assert not ok and "mantendo a última cópia" in mensagem
    copia = json.load(open(dados / central.ARQUIVO_HISTORICO_DOSSIE, encoding="utf-8"))
    assert copia["motos"] == HISTORICO["motos"] and copia["falhou_em"]
    e = central.montar(str(dados), central.retrato())
    assert e["fontes"]["aviso"] == f"não consegui consultar o histórico do Dossiê às {copia['falhou_em']}"
    aprovada = next(it for it in e["itens"] if it["slug"] == "aprovada-2020-2020")
    assert aprovada["desde"] == "2026-08-01" and len(aprovada["precos"]) == 2   # nunca zero: vale a última cópia
    dossie_http["codigo"] = 200                                                 # voltou: o aviso some
    assert central.atualizar_historico_dossie(str(dados))[0]
    assert central.montar(str(dados), central.retrato())["fontes"]["aviso"] is None


def test_falha_antes_da_primeira_copia_nao_grava_historico_vazio(central, dossie_http, tmp_path, monkeypatch):
    monkeypatch.setenv("MRMOTOS_ESTOQUE_HISTORICO_FONTE", "dossie")
    dossie_http["codigo"] = 503
    assert not central.atualizar_historico_dossie(str(tmp_path / "dados"))[0]
    assert not (tmp_path / "dados" / central.ARQUIVO_HISTORICO_DOSSIE).exists()
    e = central.montar(str(tmp_path / "dados"), central.retrato())
    assert e["fontes"]["aviso"] == "o histórico do estoque ainda não foi lido do Dossiê"
    assert len(e["itens"]) == 4   # as motos do Dossiê continuam no painel, contadas desde quando o Dossiê as viu


def test_servidor_so_recopia_a_cada_15_minutos(central, dossie_http, tmp_path):
    dados = str(tmp_path / "dados")
    assert central.garantir_historico_dossie(dados) is True
    assert central.garantir_historico_dossie(dados) is None   # recém-copiado: não pede de novo
    assert len(dossie_http["pedidos"]) == 1
    assert central.garantir_historico_dossie(dados, idade_max=0) is True
    assert len(dossie_http["pedidos"]) == 2


# ───────────── o bloco do painel ─────────────

def test_com_a_chave_o_painel_usa_o_historico_do_dossie_e_ignora_o_site_daqui(central, tmp_path, monkeypatch):
    dados = tmp_path / "dados"
    # leitura do site e histórico antigos daqui: devem ser ignorados com a chave ligada
    gravar(dados, {"lido_em": "2026-10-04T07:00", "itens": [item("so-no-site"), item("aprovada-2020-2020", 1.0)]},
           {"inicio": "2026-01-01", "motos": {URL("aprovada-2020-2020"): {"nome": "X", "primeira_vez": "2026-01-01", "precos": []}}})
    copiar(central, dados)
    monkeypatch.setenv("MRMOTOS_ESTOQUE_HISTORICO_FONTE", "dossie")
    e = central.montar(str(dados), central.retrato())
    por_slug = {it["slug"]: it for it in e["itens"]}
    assert sorted(por_slug) == ["aprovada-2020-2020", "nao-vista-2021-2021", "rascunho-2022-2023", "revisar-2016-2016"]
    aprovada = por_slug["aprovada-2020-2020"]
    assert (aprovada["desde"], aprovada["desde_inicio"], aprovada["km"], aprovada["documentacao_ok"]) == ("2026-08-01", True, 40040, True)
    assert aprovada["precos"] == [["2026-08-01", 89900.0], ["2026-09-10", 84900.0]] and aprovada["preco"] == 84900.0
    # faltou num dia só: não saiu, continua no estoque
    assert por_slug["rascunho-2022-2023"]["desde"] == "2026-09-15"
    saidas = {s["url"].split("/")[-2]: s for s in e["saidas"]}
    assert "saiu-sem-registro" in saidas and saidas["saiu-sem-registro"]["saiu_em"] == "2026-09-27"
    assert "rascunho-2022-2023" not in saidas
    assert e["inicio_historico"] == "2026-08-01"
    assert (e["fontes"]["historico"], e["fontes"]["site_painel_em"], e["fontes"]["historico_atualizado_em"]) == ("dossie", None, "2026-10-03")
    assert e["fontes"]["historico_lido_em"][:10] == HOJE


def test_mesmo_historico_mesma_conta_pelas_duas_fontes(central, tmp_path, monkeypatch):
    """Dias no site, preços e saídas saem iguais lidos do arquivo do 00b ou da cópia da rota do Dossiê."""
    pelo_site = tmp_path / "site"
    gravar(pelo_site, None, {k: v for k, v in HISTORICO.items() if k != "versao"})
    a = central.montar(str(pelo_site), central.retrato())
    pelo_dossie = tmp_path / "dossie_dados"
    copiar(central, pelo_dossie)
    monkeypatch.setenv("MRMOTOS_ESTOQUE_HISTORICO_FONTE", "dossie")
    b = central.montar(str(pelo_dossie), central.retrato())
    campos = ("url", "desde", "desde_inicio", "precos", "km", "documentacao_ok", "preco", "slug")
    assert [{c: it.get(c) for c in campos} for it in a["itens"]] == [{c: it.get(c) for c in campos} for it in b["itens"]]
    assert [(s["url"], s["saiu_em"], s["motivo"], s["artefato"]) for s in a["saidas"]] == \
           [(s["url"], s["saiu_em"], s["motivo"], s["artefato"]) for s in b["saidas"]]


def test_voltar_atras_sem_a_chave_usa_os_arquivos_daqui_intactos(central, tmp_path, monkeypatch):
    dados = tmp_path / "dados"
    gravar(dados, {"lido_em": "2026-10-04T07:00", "itens": [item("so-no-site")]}, {"inicio": "2026-09-01", "motos": {}})
    copiar(central, dados)
    monkeypatch.setenv("MRMOTOS_ESTOQUE_HISTORICO_FONTE", "dossie")
    assert "so-no-site" not in json.dumps(central.montar(str(dados), central.retrato())["itens"])
    monkeypatch.delenv("MRMOTOS_ESTOQUE_HISTORICO_FONTE")
    e = central.montar(str(dados), central.retrato())
    assert URL("so-no-site") in [it["url"] for it in e["itens"]] and e["fontes"]["historico"] == "site"
    assert e["inicio_historico"] == "2026-09-01"


# ───────────── 00b e vigia ─────────────

@pytest.fixture
def site(projeto, tmp_path, monkeypatch):
    m = carregar(os.path.join(projeto, "scripts", "00b_estoque.py"), "estoque_site_historico_teste")
    monkeypatch.setattr(m, "ESTOQUE_PATH", str(tmp_path / "dados" / "estoque.json"))
    monkeypatch.setattr(m, "HISTORICO_PATH", str(tmp_path / "dados" / "estoque_historico.json"))
    monkeypatch.setattr(m.sys, "stdout", m.sys.stdout)
    return m


def test_00b_com_a_chave_nao_le_o_site_e_copia_a_rota(site, dossie_http, tmp_path, monkeypatch):
    monkeypatch.setenv("MRMOTOS_ESTOQUE_HISTORICO_FONTE", "dossie")
    gravar(tmp_path / "dados", {"lido_em": "2026-10-01T07:00", "itens": [item("antiga")]}, {"inicio": "2026-09-01", "motos": {}})
    antes = {n: (tmp_path / "dados" / n).read_bytes() for n in ("estoque.json", "estoque_historico.json")}
    monkeypatch.setattr(site, "baixar", lambda *a, **k: pytest.fail("com a chave o painel não lê o site"))
    site.main()
    copia = json.load(open(tmp_path / "dados" / "estoque_historico_dossie.json", encoding="utf-8"))
    assert copia["motos"] == HISTORICO["motos"] and copia["lido_em"][:10] == HOJE
    assert {n: (tmp_path / "dados" / n).read_bytes() for n in antes} == antes   # os arquivos daqui ficam intactos (voltar atrás)


def test_00b_com_a_chave_e_dossie_fora_do_ar_sai_com_erro(site, dossie_http, monkeypatch):
    monkeypatch.setenv("MRMOTOS_ESTOQUE_HISTORICO_FONTE", "dossie")
    dossie_http["codigo"] = 500
    monkeypatch.setattr(site, "baixar", lambda *a, **k: pytest.fail("com a chave o painel não lê o site"))
    with pytest.raises(SystemExit) as saida:
        site.main()
    assert "não respondeu" in str(saida.value.code)   # o atualizar.py registra "falhou" e o painel segue com a última


def test_vigia_conta_o_dia_pela_copia_da_rota(projeto, monkeypatch):
    m = carregar(os.path.join(projeto, "vigiar.py"), "vigia_historico_dossie")
    dados = os.path.join(projeto, "dados")
    os.makedirs(dados, exist_ok=True)
    json.dump({"atualizado_em": HOJE}, open(os.path.join(dados, "estoque_historico.json"), "w", encoding="utf-8"))
    assert m.estoque_conferido_hoje() is True
    monkeypatch.setenv("MRMOTOS_ESTOQUE_HISTORICO_FONTE", "dossie")
    assert m.estoque_conferido_hoje() is False   # ainda não copiou a rota hoje: a checagem diária roda
    json.dump({"motos": {}, "lido_em": f"{HOJE}T07:10"}, open(os.path.join(dados, "estoque_historico_dossie.json"), "w", encoding="utf-8"))
    assert m.estoque_conferido_hoje() is True
