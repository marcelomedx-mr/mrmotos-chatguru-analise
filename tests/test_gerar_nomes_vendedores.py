# -*- coding: utf-8 -*-
"""scripts/gerar_nomes_vendedores.py (spec 018, 3.3): sem --confirmar só mostra o mapa proposto e quem ficou sem dono;
com --confirmar grava dados/vendedores_nomes.json (escrita atômica) e mantém o que o gerente já escreveu. Nomes
inventados numa pasta temporária."""

import json
import os

from conftest import carregar

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
gn = carregar(os.path.join(RAIZ, "scripts", "gerar_nomes_vendedores.py"), "gerar_nomes_teste")

A = "Bruna Costa - Consultora de Vendas MR Motos"
B = "Rafael Dias - Consultor de Vendas"
C = "Supervisão de Vendas - Otávio Prado"


def _gravar(base, nome, dados):
    os.makedirs(os.path.join(base, "dados"), exist_ok=True)
    with open(os.path.join(base, "dados", nome), "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False)


def _msg(autor, tipo="chat", lead=False):
    return {"autor": "LEAD" if lead else autor, "is_lead": lead, "texto": "Tem a MT-03?", "tipo": tipo, "status": "Enviada",
            "criado_em": "10-11-2026 10:00:00"}


def _base(tmp_path, com_mapa=False):
    base = str(tmp_path / "base")
    conversas = [{"chat_id": "c1", "chat_name": "Cliente Um", "mensagens": [_msg(None, lead=True), _msg(A), _msg(B)]},
                 {"chat_id": "c2", "chat_name": "Cliente Dois", "mensagens": [_msg(C), _msg("Rafael Lima"),
                                                                                _msg("Robô", tipo="template")]},
                 {"chat_id": "sf_9", "chat_name": "Cliente Três", "mensagens": [_msg("Equipe (app do Instagram)"),
                                                                                  _msg("Bruna")]}]
    _gravar(base, "conversas_processadas.json", {"meta": {}, "conversas": conversas})
    _gravar(base, "painel_usuarios.json", {"bruna": {"vendedor": A, "hash": "x"}, "dono": {"gerente": True}})
    _gravar(base, "vendedores_alias.json", {"1": {"sellflux": "Bruna", "painel": "Bruna"}, "app": {"painel": ""}})
    _gravar(base, "vendas_rm.json", {"vendas": [{"vendedor": "BRUNA FERREIRA COSTA", "data": "2026-11-02"},
                                                {"vendedor": "Rafael Souza", "data": "2026-11-03"},
                                                {"vendedor": "Gustavo Pereira Neves", "data": "2026-11-04"},
                                                {"vendedor": "Otávio Henrique Prado", "data": "2026-11-05"},
                                                {"vendedor": None, "data": "2026-11-06"}]})
    _gravar(base, "vendas.json", {"c1": {"status": "confirmada", "data": "2026-11-02", "vendedor": "Bruna C."},
                                  "c2": {"status": "negada"}})
    if com_mapa:
        _gravar(base, "vendedores_nomes.json", {"versao": 1, "pessoas": {B: {"revendamais": ["Rafael Souza"],
                                                                             "sellflux": [], "outros": []}}})
    return base


def test_sem_confirmar_so_mostra(tmp_path, capsys):
    base = _base(tmp_path)
    assert gn.main(["--base", base]) == 0
    saida = capsys.readouterr().out
    assert not os.path.exists(os.path.join(base, "dados", "vendedores_nomes.json"))
    assert "BRUNA FERREIRA COSTA" in saida and "Gustavo Pereira Neves" in saida
    assert "Rafael Souza" in saida and "ambíguo" in saida
    assert "--confirmar" in saida
    assert "Cliente" not in saida                       # nenhum dado de cliente na tela
    assert "vendas do RevendaMais: 5" in saida and "com dono no painel: 2" in saida


def test_confirmar_grava_e_mantem_o_do_gerente(tmp_path, capsys):
    base = _base(tmp_path, com_mapa=True)
    assert gn.main(["--base", base, "--confirmar"]) == 0
    caminho = os.path.join(base, "dados", "vendedores_nomes.json")
    with open(caminho, encoding="utf-8") as f:
        mapa = json.load(f)
    assert not os.path.exists(caminho + ".tmp")
    assert mapa["versao"] == 1
    pessoas = mapa["pessoas"]
    assert set(pessoas) == {A, B, C, "Rafael Lima"}     # sem o app do Instagram e sem o autor de mensagem automática
    assert pessoas[A]["revendamais"] == ["BRUNA FERREIRA COSTA"] and pessoas[A]["sellflux"] == ["Bruna"]
    assert pessoas[B]["revendamais"] == ["Rafael Souza"]    # o gerente resolveu o ambíguo: fica
    assert pessoas[C]["revendamais"] == ["Otávio Henrique Prado"]
    saida = capsys.readouterr().out
    assert "gravado" in saida
    assert "com dono no painel: 3" in saida


def test_sem_conversas_nao_grava(tmp_path, capsys):
    base = str(tmp_path / "vazia")
    os.makedirs(os.path.join(base, "dados"))
    assert gn.main(["--base", base, "--confirmar"]) == 2
    assert not os.path.exists(os.path.join(base, "dados", "vendedores_nomes.json"))
