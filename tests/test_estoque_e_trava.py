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
