# -*- coding: utf-8 -*-
"""Leitura do estoque do site (sem rede) e trava entre atualizações."""

import json
import os
import sys

import pytest

from conftest import carregar

CARD = '''<div class="col-12 col-sm-12 col-md-12 col-lg-6 col-xl-4">
  <a href="https://mrmotos.com.br/produtos/{slug}/"><img src="https://mrmotos.com.br/f/{slug}.jpg"></a>
  <a href="https://mrmotos.com.br/categoria-produtos/{marca}/" rel="tag">{marca}</a>
  <h3 class="heading-size-xs mb-2">{nome}</h3>
  <div class="blocopreco"><h3>R$ {preco}</h3></div>
</div>'''


def pagina(motos):
    return "<main>" + "".join(CARD.format(**m) for m in motos) + "</main>"


MOTOS = [{"slug": f"moto-{i}", "marca": "Yamaha", "nome": f"YAMAHA MT-0{i} 2021/2022", "preco": f"4{i}.900,00"} for i in range(1, 7)]


@pytest.fixture
def estoque(projeto, tmp_path, monkeypatch):
    m = carregar(os.path.join(projeto, "scripts", "00b_estoque.py"), "estoque_teste")
    monkeypatch.setattr(m, "ESTOQUE_PATH", str(tmp_path / "estoque.json"))
    monkeypatch.setattr(m, "PAUSA_ENTRE_PAGINAS", 0)
    monkeypatch.setattr(sys, "stdout", sys.stdout)   # o script troca o stdout; o teste devolve
    return m


def test_le_nome_ano_preco_e_link(estoque):
    itens = estoque.ler_cards(pagina(MOTOS[:1]))
    assert itens == [{"nome": "YAMAHA MT-01 2021/2022", "marca": "Yamaha", "ano_fabricacao": 2021, "ano_modelo": 2022,
                      "preco": 41900.0, "preco_texto": "R$ 41.900,00", "url": "https://mrmotos.com.br/produtos/moto-1/",
                      "imagem": "https://mrmotos.com.br/f/moto-1.jpg"}]


def test_site_fora_do_ar_sai_com_erro_e_mantem_o_anterior(estoque, monkeypatch):
    json.dump({"itens": [{"url": "x"}]}, open(estoque.ESTOQUE_PATH, "w"))

    def falha(url):
        raise OSError("sem conexão")
    monkeypatch.setattr(estoque, "baixar", falha)
    with pytest.raises(SystemExit) as e:
        estoque.main()
    assert e.value.code not in (0, None)
    assert json.load(open(estoque.ESTOQUE_PATH))["itens"] == [{"url": "x"}]


def test_leitura_parcial_nao_sobrescreve(estoque, monkeypatch):
    anterior = [{"url": f"https://mrmotos.com.br/produtos/a{i}/"} for i in range(20)]
    json.dump({"itens": anterior}, open(estoque.ESTOQUE_PATH, "w"))
    monkeypatch.setattr(estoque, "baixar", lambda url: pagina(MOTOS[:3]))
    with pytest.raises(SystemExit):
        estoque.main()
    assert len(json.load(open(estoque.ESTOQUE_PATH))["itens"]) == 20


def test_leitura_normal_grava(estoque, monkeypatch):
    monkeypatch.setattr(estoque, "baixar", lambda url: pagina(MOTOS))
    estoque.main()
    assert len(json.load(open(estoque.ESTOQUE_PATH))["itens"]) == len(MOTOS)


def test_trava_impede_duas_atualizacoes(projeto, tmp_path):
    atualizar = carregar(os.path.join(projeto, "atualizar.py"), "atualizar_teste")
    caminho = str(tmp_path / ".trava")
    primeira = atualizar.travar(caminho)
    assert primeira is not None
    assert atualizar.travar(caminho) is None      # outra atualização (outro processo ou terminal)
    primeira.close()                               # processo terminou: a trava some sozinha
    assert atualizar.travar(caminho) is not None


SEM_DETALHE = lambda url: {}   # simula "não deu para ler a página desta moto" (sem rede no teste)


def test_historico_idade_precos_e_saida(estoque):
    it = lambda url, preco: {"url": url, "nome": url.upper(), "marca": "Yamaha", "ano_modelo": 2022, "preco": preco}
    h = estoque.atualizar_historico({}, [it("a", 40000), it("b", 30000)], "2026-09-01", buscar_detalhe=SEM_DETALHE)
    assert h["inicio"] == "2026-09-01"
    h = estoque.atualizar_historico(h, [it("a", 38500), it("b", 30000), it("c", 20000)], "2026-09-05", buscar_detalhe=SEM_DETALHE)
    assert h["motos"]["a"]["precos"] == [["2026-09-01", 40000], ["2026-09-05", 38500]]
    assert h["motos"]["c"]["primeira_vez"] == "2026-09-05"
    # "b" some num dia: ainda não conta como saída (pode ter sido uma página que falhou)
    h = estoque.atualizar_historico(h, [it("a", 38500), it("c", 20000)], "2026-09-06", buscar_detalhe=SEM_DETALHE)
    b = h["motos"]["b"]
    assert b["ausente_desde"] == "2026-09-06" and not b["ausente_ate"] > b["ausente_desde"]
    # volta no dia seguinte: a ausência é esquecida
    h = estoque.atualizar_historico(h, [it("a", 38500), it("b", 30000), it("c", 20000)], "2026-09-07", buscar_detalhe=SEM_DETALHE)
    assert h["motos"]["b"]["ausente_desde"] is None
    # some em dois dias diferentes: agora saiu (desde o 1º dia sem ela)
    h = estoque.atualizar_historico(h, [it("a", 38500), it("c", 20000)], "2026-09-08", buscar_detalhe=SEM_DETALHE)
    h = estoque.atualizar_historico(h, [it("a", 38500), it("c", 20000)], "2026-09-09", buscar_detalhe=SEM_DETALHE)
    b = h["motos"]["b"]
    assert b["ausente_desde"] == "2026-09-08" and b["ausente_ate"] == "2026-09-09"


def test_detalhe_le_so_1x_por_moto_e_corrige_a_idade(estoque):
    """A data de publicação real substitui a estimativa (o painel deixa de mostrar "≥"), e a página
    só é consultada de novo enquanto ela não vier (moto nova ou leitura anterior que falhou)."""
    it = lambda url: {"url": url, "nome": url.upper(), "marca": "Yamaha", "ano_modelo": 2022, "preco": 30000}
    chamadas = []

    def detalhe_ok(url):
        chamadas.append(url)
        return {"data_publicacao_site": "2026-05-19", "km": 51179, "documentacao_ok": True}

    h = estoque.atualizar_historico({}, [it("a")], "2026-09-24", buscar_detalhe=detalhe_ok)
    assert chamadas == ["a"]                              # consultou a única moto nova
    assert h["motos"]["a"]["primeira_vez"] == "2026-05-19"   # data real, não "2026-09-24" (o dia da leitura)
    assert h["motos"]["a"]["km"] == 51179
    assert h["motos"]["a"]["documentacao_ok"] is True

    h = estoque.atualizar_historico(h, [it("a")], "2026-09-25", buscar_detalhe=detalhe_ok)
    assert chamadas == ["a"]                              # não consultou de novo: já tinha a data


def test_detalhe_falhou_tenta_de_novo_na_proxima_leitura(estoque):
    it = lambda url: {"url": url, "nome": url.upper(), "marca": "Yamaha", "ano_modelo": 2022, "preco": 30000}
    chamadas = []

    def detalhe_falha(url):
        chamadas.append(url)
        raise OSError("timeout")

    h = estoque.atualizar_historico({}, [it("a")], "2026-09-24", buscar_detalhe=detalhe_falha)
    assert chamadas == ["a"]
    assert h["motos"]["a"]["primeira_vez"] == "2026-09-24"   # sem data real: fica a estimativa ("≥")
    assert h["motos"]["a"].get("data_publicacao_site") is None

    h = estoque.atualizar_historico(h, [it("a")], "2026-09-25", buscar_detalhe=detalhe_falha)
    assert chamadas == ["a", "a"]   # tenta de novo: a leitura anterior não trouxe a data


@pytest.fixture
def dossie(projeto, tmp_path, monkeypatch):
    """Banco do Dossiê no esquema mais antigo (só as colunas essenciais): uma venda com alerta do RevendaMais,
    uma devolução marcada à mão e uma moto ativa. A leitura tem de se virar sem as colunas novas."""
    import sqlite3
    pasta = tmp_path / "dossie"
    (pasta / "dados").mkdir(parents=True)
    con = sqlite3.connect(pasta / "dados" / "dossie.db")
    con.execute("CREATE TABLE motos (slug TEXT, url TEXT, status TEXT, atualizado_em TEXT)")
    con.execute("CREATE TABLE alertas_rm (slug TEXT, tipo TEXT, data TEXT, estado TEXT)")
    con.executemany("INSERT INTO motos VALUES (?, ?, ?, ?)", [
        ("a", "https://x/a/", "vendida", "2026-10-02T16:28:01"),
        ("b", "https://x/b/", "devolvida", "2026-10-02T17:00:34"),
        ("c", "https://x/c/", "rascunho", "2026-10-03T10:00:00")])
    con.executemany("INSERT INTO alertas_rm VALUES (?, ?, ?, ?)", [
        ("a", "venda", "2026-09-21", "aplicado"),
        ("b", "devolucao", "2026-09-30", "pendente"),    # ainda não confirmado: não vale como dia da saída
        ("c", "entrada", "2026-09-15", "pendente")])
    con.commit()
    con.close()
    monkeypatch.setenv("MRMOTOS_DOSSIE_DIR", str(pasta))
    m = carregar(os.path.join(projeto, "scripts", "00c_dossie.py"), "dossie_teste")
    monkeypatch.setattr(m, "SAIDA_PATH", str(tmp_path / "estoque_central.json"))
    monkeypatch.setattr(m, "ANTIGO_PATH", str(tmp_path / "estoque_dossie.json"))
    monkeypatch.setattr(sys, "stdout", sys.stdout)
    return m


def test_dossie_le_venda_e_devolucao_com_o_dia_certo(dossie):
    open(dossie.ANTIGO_PATH, "w").write("{}")   # arquivo da 1ª versão: sai de cena
    dossie.main()
    central = json.load(open(dossie.SAIDA_PATH, encoding="utf-8"))
    assert {u: (s["motivo"], s["data"], s["fonte"]) for u, s in central["saidas"].items()} == {
        "https://x/a/": ("venda", "2026-09-21", "revendamais"),
        "https://x/b/": ("devolucao", "2026-10-02", "painel")}
    assert [(m["url"], m["dossie"]["estado"], m["entrada_rm"]) for m in central["motos"]] == [("https://x/c/", "em_revisao", "2026-09-15")]
    assert central["faltam_no_site"] == [] and central["retirar_do_site"] == []   # banco antigo não tem como saber
    assert not os.path.exists(dossie.ANTIGO_PATH)


def test_dossie_ausente_apaga_a_leitura_antiga(dossie, monkeypatch, tmp_path):
    open(dossie.SAIDA_PATH, "w").write("{}")
    monkeypatch.setenv("MRMOTOS_DOSSIE_DIR", str(tmp_path / "nao-existe"))
    with pytest.raises(SystemExit) as e:
        dossie.main()
    assert e.value.code == dossie.AUSENTE
    assert not os.path.exists(dossie.SAIDA_PATH)


def test_painel_separa_venda_de_devolucao_e_tira_a_vendida_do_estoque(projeto):
    import sintetico
    dados = os.path.join(projeto, "dados")
    sintetico.gravar_estoque(os.path.join(dados, "estoque.json"))
    analise = carregar(os.path.join(projeto, "scripts", "03_analisar_conversas.py"), "analise_dossie")
    antes = analise.carregar_estoque()
    assert antes["saidas_conferidas_em"] is None and antes["fontes"]["dossie"] == "ausente"
    assert all(s["motivo"] is None for s in antes["saidas"]) and antes["faltam_no_site"] == []

    no_site, saiu = antes["itens"][1], antes["saidas"][0]
    json.dump({"gerado_em": "2026-10-04T07:00:00", "fontes": {"dossie": "ok"}, "motos": [], "saidas": {
        no_site["url"]: {"motivo": "venda", "data": saiu["saiu_em"], "fonte": "revendamais"},     # site ainda anuncia
        saiu["url"]: {"motivo": "devolucao", "data": "2020-01-01", "fonte": "painel"}}},
        open(os.path.join(dados, "estoque_central.json"), "w"))
    depois = analise.carregar_estoque()
    assert no_site["url"] not in [it["url"] for it in depois["itens"]]
    assert len(depois["itens"]) == len(antes["itens"]) - 1
    por_url = {s["url"]: s for s in depois["saidas"]}
    assert por_url[no_site["url"]]["motivo"] == "venda" and por_url[no_site["url"]]["desde"] == no_site["desde"]
    # marcada à mão no Dossiê: o dia em que o anúncio sumiu do site continua valendo
    assert por_url[saiu["url"]]["motivo"] == "devolucao" and por_url[saiu["url"]]["saiu_em"] == saiu["saiu_em"]
    assert depois["saidas_conferidas_em"] == "2026-10-04T07:00:00"
    assert [r["url"] for r in depois["retirar_do_site"]] == [no_site["url"]]   # vendida que a leitura do site ainda traz


def test_painel_recebe_idade_e_saidas(base_pronta):
    texto = open(os.path.join(base_pronta, "dashboard", "data.js"), encoding="utf-8").read()
    dados = json.loads(texto[texto.index("{"):texto.rstrip().rstrip(";").rindex("}") + 1])
    est = dados["estoque"]
    assert est["inicio_historico"]
    assert all("desde" in it for it in est["itens"])
    assert len(est["saidas"]) == 6 and all(s["saiu_em"] for s in est["saidas"])


def test_le_api_novo_site_astro(estoque):
    api_mock = {
        "motos": [
            {
                "slug": "kawasaki-z650-2021-2021",
                "url": "https://mrmotos.com.br/motos/kawasaki-z650-2021-2021/",
                "marca": "Kawasaki",
                "modelo": "Z650",
                "anoFabricacao": 2021,
                "anoModelo": 2021,
                "ano": "2021/2021",
                "preco": 39900,
                "precoFormatado": "R$ 39.900",
                "km": 16927,
                "fotoPrincipal": "https://mrmotos.com.br/media/z650.webp",
                "ficha": ["Apenas 16.927 km", "Documentação Ok"],
                "disponivel": True,
                "status": "disponivel",
            },
            {
                "slug": "moto-vendida",
                "url": "https://mrmotos.com.br/motos/moto-vendida/",
                "marca": "Honda",
                "status": "vendida",
                "disponivel": False,
            },
        ]
    }
    itens = estoque.ler_api(api_mock)
    assert len(itens) == 1
    m = itens[0]
    assert m["nome"] == "KAWASAKI Z650 2021/2021"
    assert m["marca"] == "Kawasaki"
    assert m["preco"] == 39900.0
    assert m["km"] == 16927
    assert m["documentacao_ok"] is True
    assert m["url"] == "https://mrmotos.com.br/motos/kawasaki-z650-2021-2021/"


def test_historico_migra_url_de_produtos_para_motos(estoque):
    historico = {
        "inicio": "2026-09-01",
        "motos": {
            "https://mrmotos.com.br/produtos/z650/": {
                "nome": "KAWASAKI Z650 2021/2021",
                "marca": "Kawasaki",
                "ano_modelo": 2021,
                "primeira_vez": "2026-09-01",
                "precos": [["2026-09-01", 42000.0]],
                "km": 16927,
                "data_publicacao_site": "2026-09-01",
            }
        },
    }
    itens = [{
        "nome": "KAWASAKI Z650 2021/2021",
        "marca": "Kawasaki",
        "ano_modelo": 2021,
        "preco": 39900.0,
        "url": "https://mrmotos.com.br/motos/z650/",
        "km": 16927,
        "documentacao_ok": True,
    }]
    novo_hist = estoque.atualizar_historico(historico, itens, "2026-10-20")
    # A chave foi migrada para o endereço novo
    assert "https://mrmotos.com.br/produtos/z650/" not in novo_hist["motos"]
    assert "https://mrmotos.com.br/motos/z650/" in novo_hist["motos"]
    h = novo_hist["motos"]["https://mrmotos.com.br/motos/z650/"]
    assert h["primeira_vez"] == "2026-09-01"
    assert h["precos"] == [["2026-09-01", 42000.0], ["2026-10-20", 39900.0]]
    assert h["ausente_desde"] is None
