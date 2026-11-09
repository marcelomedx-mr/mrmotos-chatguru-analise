# -*- coding: utf-8 -*-
"""Spec 019, frente E, item 3: horário da loja configurável (dados/horario_loja.json), lido pelo jogo e pela avaliação
(gamificacao.faixa_do_dia) e entregue à tela pelo servidor. Mudança de horário só vale da segunda seguinte em diante
(regra nova só na segunda): cada dia usa a versão que valia nele, e as semanas passadas não mudam."""

import json
import os
from datetime import date, datetime

import pytest

from conftest import carregar

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PADRAO = {"0": [8, 18], "1": [8, 18], "2": [8, 18], "3": [8, 18], "4": [8, 18], "5": [8, 12], "6": None}
NOVO = {"0": [9, 19], "1": [9, 19], "2": [9, 19], "3": [9, 19], "4": [9, 17], "5": None, "6": None}


@pytest.fixture
def g(monkeypatch):
    m = carregar(os.path.join(RAIZ, "gamificacao.py"), "gamificacao_horario_teste")
    monkeypatch.setattr(m, "_horarios", None)
    return m


def test_sem_arquivo_vale_o_horario_de_sempre(g, tmp_path, monkeypatch):
    monkeypatch.setattr(g, "HORARIO_LOJA_PATH", str(tmp_path / "nao_existe.json"))
    assert g.faixa_do_dia(date(2026, 11, 16)) == (8, 18)      # segunda
    assert g.faixa_do_dia(date(2026, 11, 21)) == (8, 12)      # sábado
    assert g.faixa_do_dia(date(2026, 11, 22)) is None         # domingo
    assert g.texto_horario(g.horario_em(date(2026, 11, 16))) == "seg a sex 8h–18h, sáb 8h–12h"


def test_versao_nova_vale_da_segunda_dela_em_diante(g, tmp_path, monkeypatch):
    arquivo = tmp_path / "horario_loja.json"
    arquivo.write_text(json.dumps({"versoes": [{"vale_desde": "2026-11-16", "dias": NOVO, "por": "ana"}]}), encoding="utf-8")
    monkeypatch.setattr(g, "HORARIO_LOJA_PATH", str(arquivo))
    # semana anterior: o horário de antes
    assert g.faixa_do_dia(date(2026, 11, 13)) == (8, 18) and g.faixa_do_dia(date(2026, 11, 14)) == (8, 12)
    # da segunda 16/11 em diante: o novo (sábado fechado, sexta até 17h)
    assert g.faixa_do_dia(date(2026, 11, 16)) == (9, 19) and g.faixa_do_dia(date(2026, 11, 20)) == (9, 17)
    assert g.faixa_do_dia(date(2026, 11, 21)) is None
    assert not g.loja_aberta(datetime(2026, 11, 21, 10, 0)) and g.loja_aberta(datetime(2026, 11, 14, 10, 0))
    # o relógio da loja atravessa a troca usando a versão de cada dia: sáb 14/11 11h → seg 16/11 10h
    assert g.minutos_uteis(datetime(2026, 11, 14, 11, 0), datetime(2026, 11, 16, 10, 0)) == 60 + 60
    assert g.texto_horario(g.horario_em(date(2026, 11, 16))) == "seg a qui 9h–19h, sex 9h–17h"


def test_versao_fora_da_segunda_vai_para_a_segunda_seguinte(g, tmp_path, monkeypatch):
    arquivo = tmp_path / "horario_loja.json"
    arquivo.write_text(json.dumps({"versoes": [{"vale_desde": "2026-11-18", "dias": NOVO}]}), encoding="utf-8")
    monkeypatch.setattr(g, "HORARIO_LOJA_PATH", str(arquivo))
    assert g.faixa_do_dia(date(2026, 11, 19)) == (8, 18)      # quinta da mesma semana: ainda o de antes
    assert g.faixa_do_dia(date(2026, 11, 23)) == (9, 19)


def test_arquivo_estragado_cai_no_padrao(g, tmp_path, monkeypatch):
    arquivo = tmp_path / "horario_loja.json"
    arquivo.write_text("{ não é json", encoding="utf-8")
    monkeypatch.setattr(g, "HORARIO_LOJA_PATH", str(arquivo))
    assert g.faixa_do_dia(date(2026, 11, 21)) == (8, 12)
    arquivo.write_text(json.dumps({"versoes": [{"vale_desde": "2026-11-16", "dias": {"0": [20, 8]}}]}), encoding="utf-8")
    assert [h for _, h in g.ler_horario_loja(str(arquivo))] == [g.HORARIO_PADRAO]


@pytest.mark.parametrize("dias, trecho", [
    ({**PADRAO, "6": [8, 12]}, "domingo"),
    ({k: v for k, v in PADRAO.items() if k != "3"}, "7 dias"),
    ({**PADRAO, "0": [18, 8]}, "abre"),
    ({**PADRAO, "0": [8, 25]}, "abre"),
    ({**PADRAO, "0": [True, 18]}, "abre"),
    ({**PADRAO, "0": [8.5, 18]}, "abre"),
    ({**PADRAO, "0": "8-18"}, "abre"),
    ({k: None for k in PADRAO}, "pelo menos um dia"),
    ("seg a sex", "7 dias"),
])
def test_validar_dias_explica_o_erro(g, dias, trecho):
    with pytest.raises(ValueError) as erro:
        g.validar_dias(dias)
    assert trecho in str(erro.value)


def test_validar_e_voltar_para_json(g):
    assert g.validar_dias(PADRAO) == g.HORARIO_PADRAO
    assert g.dias_para_json(g.validar_dias(NOVO)) == NOVO


def test_regras_do_jogo_mostram_o_horario_da_semana(g):
    texto = g.como_funciona(g.PADROES, g.validar_dias(NOVO))
    assert any("seg a qui 9h–19h, sex 9h–17h" in x for x in texto)
    assert any("seg a sex 8h–18h, sáb 8h–12h" in x for x in g.COMO_FUNCIONA)


def test_01_jogo_e_inteligencia_usam_o_mesmo_horario_editado(tmp_path, monkeypatch):
    """Revisão adversarial da 019 (achado 4): o horário editado na tela chega ao 01 (tempo de 1ª resposta em minutos
    úteis, tempo_1a_resposta_util) e à inteligência ("escreveu com a loja fechada" do Hoje às 8h), como no jogo: cada
    dia com a versão que valia nele. Antes os dois usavam o horário fixo de fábrica."""
    pre = carregar(os.path.join(RAIZ, "scripts", "01_preprocessar.py"), "preprocessar_horario_teste")
    intel = carregar(os.path.join(RAIZ, "inteligencia.py"), "inteligencia_horario_teste")
    import gamificacao as jogo                                   # o mesmo módulo que o 01 e a inteligência importam
    arquivo = tmp_path / "horario_loja.json"
    arquivo.write_text(json.dumps({"versoes": [{"vale_desde": "2026-11-16", "dias": NOVO}]}), encoding="utf-8")
    monkeypatch.setattr(jogo, "_horarios", jogo.ler_horario_loja(str(arquivo)))
    casos = [(datetime(2026, 11, 14, 11, 0), datetime(2026, 11, 16, 10, 0), 120),   # sáb antigo 11–12h + seg nova 9–10h
             (datetime(2026, 11, 20, 16, 0), datetime(2026, 11, 20, 18, 30), 60),   # sexta nova fecha às 17h
             (datetime(2026, 11, 21, 9, 0), datetime(2026, 11, 23, 9, 30), 30),     # sábado novo fechado
             (datetime(2026, 11, 16, 18, 0), datetime(2026, 11, 16, 19, 30), 60)]   # segunda nova até as 19h
    for ini, fim, minutos in casos:
        assert pre.minutos_uteis(ini, fim) == jogo.minutos_uteis(ini, fim) == minutos, (ini, fim)
    for t in (datetime(2026, 11, 14, 10), datetime(2026, 11, 21, 10), datetime(2026, 11, 16, 18), datetime(2026, 11, 16, 8),
              datetime(2026, 11, 13, 17)):
        c = {"hora_contato": t.hour, "dia_semana": t.weekday(), "primeira_msg_iso": t.strftime("%Y-%m-%dT%H:%M")}
        assert intel._fora_do_horario(c) is (not jogo.loja_aberta(t)), t
    # o 1º contato do cliente pode ser dias depois da 1ª mensagem da conversa: vale o dia da semana dele
    c = {"hora_contato": 10, "dia_semana": 5, "primeira_msg_iso": "2026-11-18T09:00"}   # qua → sáb 21/11 (fechado)
    assert intel._fora_do_horario(c) is True


def test_texto_que_vai_a_ia_nao_muda_com_os_minutos_uteis():
    """O 01 passa a medir em minutos úteis com o horário editado, mas o texto da conversa que vai à IA (e o hash dela)
    não usa as métricas: mudar o horário não reclassifica nada (prova nos dados reais: 02 --estimar com 0 pendentes)."""
    ia = carregar(os.path.join(RAIZ, "scripts", "02_classificar_ia.py"), "classificar_horario_teste")
    conv = {"chat_id": "c1", "chat_name": "Cliente inventado", "phone": "5562999990000",
            "metricas": {"ultima_mensagem_iso": "2026-11-16T10:00", "tempo_primeira_resposta_util_min": 5.0},
            "mensagens": [{"criado_em": "16-11-2026 10:00:00", "is_lead": True, "autor": "LEAD", "tipo": "chat",
                           "texto": "quero a moto", "status": "Recebida", "link": None}]}
    antes = ia.formatar_conversa(conv, "16/11/2026 10:00")
    conv["metricas"]["tempo_primeira_resposta_util_min"] = 95.0
    assert ia.formatar_conversa(conv, "16/11/2026 10:00") == antes
