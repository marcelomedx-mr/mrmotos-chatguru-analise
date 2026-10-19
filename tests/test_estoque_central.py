# -*- coding: utf-8 -*-
"""Central de estoque: leitura do banco do Dossiê (falso, em pasta temporária), junção com o site e PDF aprovado."""

import hashlib
import json
import os
import sqlite3
import urllib.error

import pytest

from conftest import carregar

T1, T2 = "2026-10-02T10:00:00", "2026-10-03T15:00:00"   # penúltima e última listagem do site feita pelo Dossiê
PDF = b"%PDF-1.4 dossie aprovado de mentira"
PLACAS = ("ABC1D23", "DEF4G56", "GHI7J89", "JKL0M12")
URL = "https://mrmotos.com.br/produtos/{}/".format

ESQUEMA = """
CREATE TABLE motos (slug TEXT PRIMARY KEY, url TEXT, marca TEXT, titulo TEXT, preco REAL, thumb TEXT, status TEXT,
    no_site INTEGER, manual INTEGER, visto_site_em TEXT, criado_em TEXT, atualizado_em TEXT, aprovado_em TEXT,
    pdf_aprovado TEXT, assinatura_aprovada TEXT, aprovado_hash TEXT);
CREATE TABLE alertas_rm (id INTEGER PRIMARY KEY, rm_id TEXT, tipo TEXT, data TEXT, quando TEXT, veiculo TEXT, ano TEXT,
    cor TEXT, placa TEXT, km INTEGER, slug TEXT, certeza TEXT, estado TEXT);
CREATE TABLE execucoes (id INTEGER PRIMARY KEY, inicio TEXT, fim TEXT, estado TEXT, resumo TEXT);
"""
#        slug                  título                         marca     preço    status          no_site visto pdf
MOTOS = [
    ("aprovada-2020-2020", "BMW APROVADA 2020/2020", "BMW", 84900.0, "aprovado", 1, T2, "APROVADA.pdf"),
    ("rascunho-2022-2023", "HONDA RASCUNHO 2022/2023", "Honda", 30000.0, "rascunho", 1, T2, None),
    ("nao-vista-2021-2021", "YAMAHA NAO VISTA 2021/2021", "Yamaha", 40000.0, "rascunho", 1, T1, None),
    ("revisar-2016-2016", "TRIUMPH REVISAR 2016/2016", "Triumph", 50000.0, "revisar", 1, T2, "VELHA.pdf"),
    ("vendida-2019-2019", "HONDA VENDIDA 2019/2019", "Honda", 20000.0, "vendida", 0, T2, None),      # site ainda anuncia
    ("devolvida-2018-2018", "SUZUKI DEVOLVIDA 2018/2018", "Suzuki", 25000.0, "devolvida", 0, T1, None),
    ("sumiu-2017-2017", "KAWASAKI SUMIU 2017/2017", "Kawasaki", 35000.0, "fora_do_site", 0, T1, None),
]
#          id rm_id        tipo        dia           veículo                ano          cor       placa       km     slug                  estado
ALERTAS = [
    (1, "RM-SEGREDO-1", "entrada", "2026-09-10", "BMW APROVADA", "2020/2020", "PRETO", PLACAS[0], 40000, "aprovada-2020-2020", "pendente"),
    (2, "RM-SEGREDO-2", "venda", "2026-09-28", "HONDA VENDIDA", "2019/2019", None, PLACAS[1], None, "vendida-2019-2019", "aplicado"),
    (3, "RM-SEGREDO-3", "entrada", "2026-09-30", "YAMAHA SEM ANUNCIO", "2023", "AZUL", PLACAS[2], 1234, None, "pendente"),
    (4, "RM-SEGREDO-4", "entrada", "2026-09-01", "KAWASAKI JA VENDIDA", "2021", None, PLACAS[3], None, None, "pendente"),
    (5, "RM-SEGREDO-4", "venda", "2026-09-20", "KAWASAKI JA VENDIDA", "2021", None, PLACAS[3], None, None, "pendente"),
    (6, "RM-SEGREDO-5", "entrada", "2026-09-05", "ENTRADA DISPENSADA", "2020", None, PLACAS[3], None, None, "ignorado"),
    (7, "RM-SEGREDO-6", "devolucao", "2026-09-25", "SUZUKI DEVOLVIDA RM", "2018", None, PLACAS[2], None, None, "pendente"),
]


@pytest.fixture
def central(projeto):
    return carregar(os.path.join(projeto, "estoque_central.py"), "estoque_central_teste")


def criar_dossie(pasta):
    """Pasta do Dossiê de mentira: banco com o esquema atual, um PDF aprovado e um arquivado."""
    (pasta / "dados").mkdir(parents=True)
    (pasta / "saida" / "versoes_anteriores").mkdir(parents=True)
    (pasta / "saida" / "APROVADA.pdf").write_bytes(PDF)
    (pasta / "saida" / "versoes_anteriores" / "VELHA.pdf").write_bytes(b"%PDF versao anterior")
    (pasta / "motos" / "aprovada-2020-2020").mkdir(parents=True)
    (pasta / "motos" / "aprovada-2020-2020" / "aprovado.json").write_text(json.dumps({"dados": {
        "marca": "BMW", "modelo": "Aprovada", "ano": "2020/2020", "km": 40040, "preco": 84900,
        "links": {"anuncio": URL("aprovada-2020-2020")}}}), encoding="utf-8")
    con = sqlite3.connect(pasta / "dados" / "dossie.db")
    con.executescript(ESQUEMA)
    for slug, titulo, marca, preco, status, no_site, visto, pdf in MOTOS:
        con.execute("INSERT INTO motos VALUES (?,?,?,?,?,?,?,?,0,?,?,?,?,?,?,?)", (
            slug, URL(slug), marca, titulo, preco, None, status, no_site, visto, "2026-09-30T15:36:45", "2026-10-02T16:31:03",
            T2 if pdf else None, pdf, "assinatura", hashlib.sha256(PDF).hexdigest() if pdf else None))
    con.executemany("INSERT INTO alertas_rm VALUES (?,?,?,?,NULL,?,?,?,?,?,?,NULL,?)", ALERTAS)
    con.execute("INSERT INTO execucoes VALUES (1, ?, ?, 'ok', '{}')", (T2, "2026-10-03T15:12:00"))
    con.commit()
    con.close()
    return pasta


@pytest.fixture
def dossie(tmp_path, monkeypatch):
    pasta = criar_dossie(tmp_path / "Dossiê de teste")
    monkeypatch.setenv("MRMOTOS_DOSSIE_DIR", str(pasta))
    return pasta


def gravar(dados, estoque=None, historico=None):
    os.makedirs(dados, exist_ok=True)
    for nome, conteudo in (("estoque.json", estoque), ("estoque_historico.json", historico)):
        if conteudo is not None:
            json.dump(conteudo, open(os.path.join(dados, nome), "w", encoding="utf-8"))
    return str(dados)


def item(slug, preco=30000.0):
    return {"nome": slug.upper(), "marca": "Honda", "ano_fabricacao": 2020, "ano_modelo": 2020, "preco": preco,
            "preco_texto": "R$ 30.000,00", "url": URL(slug), "imagem": None}


def test_retrato_separa_disponiveis_saidas_e_o_que_falta_no_site(central, dossie):
    r = central.retrato()
    assert [m["slug"] for m in r["motos"]] == ["aprovada-2020-2020", "rascunho-2022-2023", "nao-vista-2021-2021", "revisar-2016-2016"]
    por_slug = {m["slug"]: m for m in r["motos"]}
    assert por_slug["nao-vista-2021-2021"]["na_ultima_listagem"] is False and por_slug["rascunho-2022-2023"]["na_ultima_listagem"] is True
    assert (por_slug["aprovada-2020-2020"]["entrada_rm"], por_slug["aprovada-2020-2020"]["cor"]) == ("2026-09-10", "PRETO")
    # só o veículo cujo ÚLTIMO alerta é uma entrada sem moto disponível (vendido depois e entrada dispensada ficam de fora)
    assert r["faltam_no_site"] == [{"veiculo": "YAMAHA SEM ANUNCIO", "ano": "2023", "cor": "AZUL", "km": 1234, "entrada": "2026-09-30"}]
    assert [(x["slug"], x["motivo"], x["data"], x["origem"]) for x in r["retirar_do_site"]] == [("vendida-2019-2019", "venda", "2026-09-28", "revendamais")]
    assert {u.split("/")[-2]: (s["motivo"], s["data"], s["fonte"]) for u, s in r["saidas"].items()} == {
        "vendida-2019-2019": ("venda", "2026-09-28", "revendamais"),
        "devolvida-2018-2018": ("devolucao", "2026-10-02", "painel")}
    assert r["fora_do_site"] == [URL("sumiu-2017-2017")]
    # todas as vendas do RevendaMais, com ou sem moto cadastrada no Dossiê; o link só vem quando a ligação foi aplicada
    assert r["vendas_rm"] == [
        {"veiculo": "HONDA VENDIDA", "ano": "2019/2019", "data": "2026-09-28", "url": URL("vendida-2019-2019")},
        {"veiculo": "KAWASAKI JA VENDIDA", "ano": "2021", "data": "2026-09-20", "url": None}]
    # devoluções do RevendaMais, na mesma forma (alimentam a linha de devoluções do gráfico semanal)
    assert r["devolucoes_rm"] == [{"veiculo": "SUZUKI DEVOLVIDA RM", "ano": "2018", "data": "2026-09-25", "url": None}]
    assert r["saidas"][URL("vendida-2019-2019")]["entrada_rm"] is None and "entrada_rm" in r["saidas"][URL("devolvida-2018-2018")]
    assert r["fontes"] == {"dossie": "ok", "site_listado_em": T2, "alertas_ate": "2026-09-30", "ultima_rodada_em": "2026-10-03T15:12:00",
                           "ultima_rodada_inicio": T2}
    assert r["cobertura_dossie"] == {"aprovados": 1, "disponiveis": 4}


def test_dossie_so_conta_como_aprovado_com_o_pdf_vigente(central, dossie):
    por_slug = {m["slug"]: m["dossie"] for m in central.retrato()["motos"]}
    aprovado = por_slug["aprovada-2020-2020"]
    assert aprovado["estado"] == "aprovado" and aprovado["aprovado_em"] == T2
    assert aprovado["mensagem"].startswith("Olá! Segue o dossiê da BMW Aprovada 2020/2020.\nQuilometragem: 40.040 km. Preço: R$ 84.900.")
    assert URL("aprovada-2020-2020") in aprovado["mensagem"]
    # em revisão (o PDF antigo foi para versoes_anteriores) e rascunho: nada para enviar
    assert aprovado["preco"] == 84900.0
    assert por_slug["revisar-2016-2016"] == {"estado": "em_revisao", "aprovado_em": None, "mensagem": None, "preco": None}
    assert por_slug["rascunho-2022-2023"]["estado"] == "em_revisao"


def test_placa_e_numero_do_revendamais_nunca_saem(central, dossie, tmp_path):
    retrato = central.retrato()
    dados = gravar(tmp_path / "dados", {"lido_em": "2026-10-01T07:00", "itens": [item("vendida-2019-2019")]}, {})
    estoque = central.montar(dados, retrato)
    texto = json.dumps([retrato, estoque], ensure_ascii=False) + central.contexto_md(estoque)
    assert not any(p in texto for p in PLACAS) and "RM-SEGREDO" not in texto and "placa" not in texto and "rm_id" not in texto


def test_estoque_une_site_e_dossie(central, dossie, tmp_path):
    """O Dossiê leu o site por último: manda no preço, acrescenta as motos que a leitura daqui não viu e
    tira as que saíram, mesmo que o site ainda anuncie."""
    estoque = {"lido_em": "2026-10-03T07:00", "fonte": "site", "itens": [
        item("so-no-site"), item("aprovada-2020-2020", 79900.0), item("vendida-2019-2019"), item("sumiu-2017-2017")]}
    historico = {"inicio": "2026-09-24", "motos": {
        URL("aprovada-2020-2020"): {"nome": "BMW APROVADA 2020/2020", "primeira_vez": "2026-08-01", "precos": [["2026-08-01", 79900.0]], "km": 40040},
        # a leitura daqui deu a moto como "saiu", mas o Dossiê diz que está disponível: não é saída
        URL("nao-vista-2021-2021"): {"nome": "YAMAHA NAO VISTA 2021/2021", "primeira_vez": "2026-08-10", "precos": [],
                                     "ausente_desde": "2026-10-01", "ausente_ate": "2026-10-03"},
        # anúncio fantasma: só existia na listagem em cache quando o histórico começou
        URL("fantasma-2015-2015"): {"nome": "FANTASMA 2015/2015", "primeira_vez": "2026-09-24", "precos": [],
                                    "ausente_desde": "2026-09-25", "ausente_ate": "2026-10-03"},
        URL("saiu-sem-registro"): {"nome": "SAIU SEM REGISTRO 2014/2014", "primeira_vez": "2026-08-20", "data_publicacao_site": "2026-08-20",
                                   "precos": [], "ausente_desde": "2026-09-27", "ausente_ate": "2026-10-03"},
    }}
    e = central.montar(gravar(tmp_path / "dados", estoque, historico), central.retrato())
    por_slug = {it["url"].split("/")[-2]: it for it in e["itens"]}
    assert sorted(por_slug) == ["aprovada-2020-2020", "nao-vista-2021-2021", "rascunho-2022-2023", "revisar-2016-2016", "so-no-site"]
    aprovada = por_slug["aprovada-2020-2020"]
    assert (aprovada["preco"], aprovada["preco_texto"], aprovada["origem"], aprovada["conferida"]) == (84900.0, "R$ 84.900,00", "ambos", True)
    assert (aprovada["desde"], aprovada["km"], aprovada["slug"], aprovada["cor"]) == ("2026-08-01", 40040, "aprovada-2020-2020", "PRETO")
    assert aprovada["dossie"]["estado"] == "aprovado"
    so_dossie = por_slug["rascunho-2022-2023"]
    assert (so_dossie["origem"], so_dossie["nome"], so_dossie["ano_modelo"], so_dossie["preco_texto"]) == ("dossie", "HONDA RASCUNHO 2022/2023", 2023, "R$ 30.000,00")
    assert so_dossie["desde"] == "2026-09-30" and so_dossie["precos"] == [["2026-09-30", 30000.0]]
    assert por_slug["nao-vista-2021-2021"]["conferida"] is False and por_slug["nao-vista-2021-2021"]["desde"] == "2026-08-10"
    assert (por_slug["so-no-site"]["origem"], por_slug["so-no-site"]["dossie"], por_slug["so-no-site"]["slug"]) == ("site", None, None)

    saidas = {s["url"].split("/")[-2]: s for s in e["saidas"]}
    assert sorted(saidas) == ["devolvida-2018-2018", "fantasma-2015-2015", "saiu-sem-registro", "vendida-2019-2019"]
    assert (saidas["vendida-2019-2019"]["motivo"], saidas["vendida-2019-2019"]["saiu_em"]) == ("venda", "2026-09-28")
    assert saidas["devolvida-2018-2018"]["nome"] == "SUZUKI DEVOLVIDA 2018/2018" and saidas["devolvida-2018-2018"]["marca"] == "Suzuki"
    assert [(s["artefato"], s["motivo"]) for s in (saidas["fantasma-2015-2015"], saidas["saiu-sem-registro"])] == [(True, None), (False, None)]
    assert len(e["itens"]) == len(por_slug) and not set(por_slug) & set(saidas)   # sem repetição, e ninguém nas duas listas
    assert e["lido_em"] == T2[:16] and e["fontes"]["site_painel_em"] == "2026-10-03T07:00" and e["fontes"]["dossie"] == "ok"
    assert [r["slug"] for r in e["retirar_do_site"]] == ["vendida-2019-2019"] and len(e["faltam_no_site"]) == 1
    assert e["cobertura_dossie"] == {"aprovados": 1, "disponiveis": 5}
    assert [v["veiculo"] for v in e["vendas_rm"]] == ["HONDA VENDIDA", "KAWASAKI JA VENDIDA"] and "entrada_rm" in saidas["vendida-2019-2019"]
    assert [v["veiculo"] for v in e["devolucoes_rm"]] == ["SUZUKI DEVOLVIDA RM"]


def test_leitura_do_site_mais_nova_manda_no_preco_e_no_que_ainda_esta_anunciado(central, dossie, tmp_path):
    estoque = {"lido_em": "2026-10-04T07:00", "itens": [item("aprovada-2020-2020", 82000.0), item("devolvida-2018-2018")]}
    e = central.montar(gravar(tmp_path / "dados", estoque, {}), central.retrato())
    por_slug = {it["url"].split("/")[-2]: it for it in e["itens"]}
    assert por_slug["aprovada-2020-2020"]["preco"] == 82000.0 and por_slug["aprovada-2020-2020"]["conferida"] is True
    # só o Dossiê conhece e a leitura mais nova do site não trouxe: aparece, mas marcada para conferir
    assert por_slug["rascunho-2022-2023"]["conferida"] is False
    assert [r["slug"] for r in e["retirar_do_site"]] == ["devolvida-2018-2018"]   # a vendida já saiu da listagem
    assert e["lido_em"] == "2026-10-04T07:00"


def test_sem_dossie_o_estoque_segue_so_com_o_site(central, tmp_path, monkeypatch):
    monkeypatch.setenv("MRMOTOS_DOSSIE_DIR", str(tmp_path / "nao-existe"))
    assert central.retrato() is None
    assert central.montar(gravar(tmp_path / "vazio"), None) is None
    e = central.montar(gravar(tmp_path / "dados", {"lido_em": "2026-10-04T07:00", "itens": [item("so-no-site")]}, {}), None)
    assert [it["origem"] for it in e["itens"]] == ["site"] and e["fontes"]["dossie"] == "ausente"
    assert e["faltam_no_site"] == [] and e["retirar_do_site"] == [] and e["vendas_rm"] == [] and e["devolucoes_rm"] == [] and e["cobertura_dossie"] is None


def test_pdf_so_sai_aprovado_integro_e_da_raiz_de_saida(central, dossie):
    assert central.pdf_aprovado("aprovada-2020-2020") == ("APROVADA.pdf", PDF)

    def recusa(slug):
        with pytest.raises(central.DossieIndisponivel) as e:
            central.pdf_aprovado(slug)
        return e.value.codigo

    assert recusa("rascunho-2022-2023") == "nao_aprovado"
    assert recusa("revisar-2016-2016") == "nao_aprovado"       # tem PDF antigo, mas a aprovação caiu
    assert recusa("vendida-2019-2019") == "nao_aprovado"
    assert recusa("nao-existe") == "nao_aprovado"
    assert [recusa(s) for s in ("../segredo", "Aprovada", "a/b", "", "x" * 121)] == ["invalido"] * 5

    con = sqlite3.connect(dossie / "dados" / "dossie.db")
    con.execute("UPDATE motos SET status='aprovado', pdf_aprovado='versoes_anteriores/VELHA.pdf' WHERE slug='revisar-2016-2016'")
    con.execute("UPDATE motos SET status='aprovado', pdf_aprovado='..\\\\dados\\\\dossie.db' WHERE slug='rascunho-2022-2023'")
    con.commit()
    con.close()
    assert recusa("revisar-2016-2016") == "arquivo" and recusa("rascunho-2022-2023") == "arquivo"   # nunca fora da raiz de saida/

    (dossie / "saida" / "APROVADA.pdf").write_bytes(PDF + b" alterado")
    assert recusa("aprovada-2020-2020") == "alterado"
    (dossie / "saida" / "APROVADA.pdf").unlink()
    assert recusa("aprovada-2020-2020") == "arquivo"


def test_pdf_sem_dossie_na_maquina(central, tmp_path, monkeypatch):
    monkeypatch.setenv("MRMOTOS_DOSSIE_DIR", str(tmp_path / "nao-existe"))
    with pytest.raises(central.DossieIndisponivel) as e:
        central.pdf_aprovado("aprovada-2020-2020")
    assert e.value.codigo == "ausente"


def test_contexto_para_ia_tem_estoque_e_procura_sem_dados_pessoais(central, dossie, tmp_path):
    estoque = central.montar(gravar(tmp_path / "dados", {"lido_em": "2026-10-03T07:00", "itens": [item("vendida-2019-2019")]}, {}), central.retrato())
    texto = central.contexto_md(estoque, [("Yamaha MT-07", 12, 3)])
    assert "## Disponíveis agora (4)" in texto and "BMW APROVADA 2020/2020" in texto and "| sim |" in texto
    assert "YAMAHA SEM ANUNCIO 2023, azul, 1.234 km — entrou em 30/09/2026" in texto
    assert "HONDA VENDIDA 2019/2019 — vendida em 28/09/2026" in texto
    assert "| Yamaha MT-07 | 12 | 3 |" in texto


# ───────────── leitura do site (00b) e vigia ─────────────

@pytest.fixture
def site(projeto, tmp_path, monkeypatch):
    m = carregar(os.path.join(projeto, "scripts", "00b_estoque.py"), "estoque_site_teste")
    monkeypatch.setattr(m, "ESTOQUE_PATH", str(tmp_path / "estoque.json"))
    monkeypatch.setattr(m, "HISTORICO_PATH", str(tmp_path / "estoque_historico.json"))
    monkeypatch.setattr(m, "PAUSA_ENTRE_PAGINAS", 0)
    monkeypatch.setattr(m.sys, "stdout", m.sys.stdout)   # o script troca o stdout; o teste devolve
    return m


def test_leitura_do_site_fura_o_cache_com_o_mesmo_parametro_em_todas_as_paginas(site, monkeypatch):
    card = ('<div class="col-12 col-sm-12 col-md-12 col-lg-6 col-xl-4"><a href="https://mrmotos.com.br/produtos/moto-{n}/"></a>'
            '<h3 class="heading-size-xs mb-2">HONDA MOTO {n} 2021/2022</h3><div class="blocopreco"><h3>R$ 4{n}.900,00</h3></div></div>')
    pedidos = []

    def baixar(url):
        pedidos.append(url)
        n = 2 if "/page/2/" in url else 1
        return "<main>" + card.format(n=n) + '<a href="/produtos/page/2/">2</a></main>'

    monkeypatch.setattr(site, "baixar", baixar)
    monkeypatch.setattr(site, "ler_detalhe", lambda url: {})
    site.main()
    listagem = [u for u in pedidos if "/produtos/moto-" not in u]
    marcas = {u.split("atualizado=")[1] for u in listagem}
    assert len(listagem) == 2 and len(marcas) == 1 and all("?atualizado=" in u for u in listagem)
    itens = json.load(open(site.ESTOQUE_PATH, encoding="utf-8"))["itens"]
    assert [i["url"] for i in itens] == ["https://mrmotos.com.br/produtos/moto-1/", "https://mrmotos.com.br/produtos/moto-2/"]   # o link guardado é o do anúncio


def test_site_pede_calma_e_a_leitura_espera_e_tenta_de_novo(site, monkeypatch):
    esperas, tentativas = [], []

    class Resposta:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return "página".encode()

    def urlopen(req, timeout):
        tentativas.append(req.full_url)
        if len(tentativas) == 1:
            raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {"Retry-After": "7"}, None)
        return Resposta()

    monkeypatch.setattr(site.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(site.time, "sleep", esperas.append)
    assert site.baixar("https://mrmotos.com.br/produtos/") == "página"
    assert len(tentativas) == 2 and esperas == [12]


def test_site_lento_tenta_de_novo_antes_de_desistir(site, monkeypatch):
    """Em 18/10 um único timeout derrubou a leitura do estoque, embora baixar() tivesse 3 tentativas."""
    esperas, tentativas = [], []

    class Resposta:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return "página".encode()

    def urlopen(req, timeout):
        tentativas.append(req.full_url)
        if len(tentativas) == 1:
            raise TimeoutError("The read operation timed out")
        if len(tentativas) == 2:
            raise urllib.error.URLError(TimeoutError("timed out"))
        return Resposta()

    monkeypatch.setattr(site.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(site.time, "sleep", esperas.append)
    assert site.baixar("https://mrmotos.com.br/produtos/") == "página"
    assert len(tentativas) == 3 and len(esperas) == 2

    tentativas.clear()
    monkeypatch.setattr(site.urllib.request, "urlopen", lambda req, timeout: (tentativas.append(1), (_ for _ in ()).throw(TimeoutError("lento")))[1])
    with pytest.raises(TimeoutError):
        site.baixar("https://mrmotos.com.br/produtos/")
    assert len(tentativas) == 3


def test_preco_zero_nao_vira_ponto_do_historico(site):
    it = lambda preco: [{"url": "a", "nome": "A", "marca": "Honda", "ano_modelo": 2022, "preco": preco}]
    h = site.atualizar_historico({}, it(0.0), "2026-09-25", buscar_detalhe=lambda url: {})
    assert h["motos"]["a"]["precos"] == []
    h = site.atualizar_historico(h, it(52900.0), "2026-09-26", buscar_detalhe=lambda url: {})
    assert h["motos"]["a"]["precos"] == [["2026-09-26", 52900.0]]


def test_vigia_nao_repete_a_checagem_do_estoque_quando_o_site_falha(projeto, monkeypatch):
    m = carregar(os.path.join(projeto, "vigiar.py"), "vigia_estoque")
    rodadas, relogio = [], [1000.0]

    class Falhou:
        returncode, stdout, stderr = 1, "", ""

    monkeypatch.setattr(m, "HORA_ESTOQUE_DIARIO", 0)
    monkeypatch.setattr(m, "estoque_conferido_hoje", lambda: False)    # o site não respondeu: o histórico não foi gravado
    monkeypatch.setattr(m, "registrar_log", lambda *a, **k: None)
    monkeypatch.setattr(m, "executar", lambda *a, **k: rodadas.append(1) or Falhou())
    monkeypatch.setattr(m.time, "monotonic", lambda: relogio[0])
    for _ in range(5):                     # o laço da vigia volta aqui a cada poucos segundos
        m.checar_estoque_diario(avisar=lambda _: None)
    assert len(rodadas) == 1
    relogio[0] += m.ESPERA_NOVA_CHECAGEM + 1
    m.checar_estoque_diario(avisar=lambda _: None)
    assert len(rodadas) == 2
