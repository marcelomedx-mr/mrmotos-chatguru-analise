# -*- coding: utf-8 -*-
"""Juntar enviadas + recebidas, pré-processar e gerar o painel com a base sintética."""

import csv
import glob
import json
import os
import shutil
from datetime import datetime, timedelta

import pytest

from conftest import carregar
import sintetico


def ler_json(caminho):
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def conversas(base):
    return {c["chat_id"]: c for c in ler_json(os.path.join(base, "dados", "conversas_processadas.json"))["conversas"]}


def test_juntar_ordena_por_contato_e_hora(projeto):
    convs = sintetico.gerar_conversas(40)
    sintetico.gravar_exportacao(convs, os.path.join(projeto, "raw"))
    r = sintetico.rodar(projeto, "00a_juntar_exportacoes.py")
    assert r.returncode == 0, r.stdout + r.stderr
    raw = glob.glob(os.path.join(projeto, "raw", "*.csv"))
    assert len(raw) == 1 and "juntado" in raw[0]
    assert len(glob.glob(os.path.join(projeto, "csv_processados", "originais", "*.csv"))) == 2
    with open(raw[0], encoding="utf-8-sig") as f:
        linhas = list(csv.DictReader(f))
    assert len(linhas) == sum(len(c.msgs) for c in convs)
    pre = carregar(os.path.join(projeto, "scripts", "00a_juntar_exportacoes.py"))
    assert [pre.ordem(l) for l in linhas] == sorted(pre.ordem(l) for l in linhas)


def test_csv_que_nao_e_da_exportacao_vai_para_rejeitados(projeto):
    raw = os.path.join(projeto, "raw")
    sintetico.gravar_exportacao(sintetico.gerar_conversas(10), raw)
    # A fila exportada pelo próprio painel, baixada direto em raw/
    with open(os.path.join(raw, "fila_follow_up_2026-09-22.csv"), "w", encoding="utf-8-sig") as f:
        f.write("Prioridade;Cliente;Telefone\nAlta;Fulano;5562999990000\n")
    juntar = carregar(os.path.join(projeto, "scripts", "00a_juntar_exportacoes.py"))
    prontos, aguardando, avisos = juntar.juntar(juntar._pre.arquivos_raw(), avisar=lambda m: None)
    assert len(prontos) == 1 and "juntado" in prontos[0]
    assert os.path.exists(os.path.join(raw, "rejeitados", "fila_follow_up_2026-09-22.csv"))
    assert any("rejeitados" in a for a in avisos)
    # e o pré-processamento segue com os válidos
    r = sintetico.rodar(projeto, "01_preprocessar.py")
    assert r.returncode == 0, r.stdout + r.stderr


def test_preprocessar_descarta_repetidas_e_atualiza_nome(projeto):
    convs = sintetico.gerar_conversas(30)
    raw = os.path.join(projeto, "raw")
    sintetico.gravar_exportacao(convs, raw)
    for s in ("00a_juntar_exportacoes.py", "01_preprocessar.py"):
        assert sintetico.rodar(projeto, s).returncode == 0
    antes = conversas(projeto)
    # Nova exportação sobreposta: mesmas mensagens, um chat renomeado com COMPROU e nada mais
    alvo = convs[0]
    alvo.tags = "COMPROU MT-07"
    sintetico.gravar_exportacao(convs, raw, hora=sintetico.REF + timedelta(hours=2))
    for s in ("00a_juntar_exportacoes.py", "01_preprocessar.py"):
        assert sintetico.rodar(projeto, s).returncode == 0
    depois = conversas(projeto)
    assert len(depois) == len(antes)
    for cid, c in depois.items():
        assert c["metricas"]["total_mensagens"] == antes[cid]["metricas"]["total_mensagens"]
    assert depois[alvo.id]["tags"]["status_tag"] == "COMPROU"


def test_envio_com_erro_nao_conta_como_resposta(projeto):
    c = sintetico.Conversa(__import__("random").Random(1), 0)
    c.t = sintetico.REF - timedelta(days=1)
    c.lead("Tem a MT-07?")
    c.avanca(5).vend("Tem sim")
    c.avanca(10).lead("Manda fotos?")
    c.avanca(30).vend("Segue", status="Erro")
    sintetico.gravar_exportacao([c], os.path.join(projeto, "raw"))
    for s in ("00a_juntar_exportacoes.py", "01_preprocessar.py"):
        assert sintetico.rodar(projeto, s).returncode == 0
    conv = conversas(projeto)[c.id]
    assert conv["metricas"]["ultimo_autor"] == "lead"
    analise = carregar(os.path.join(projeto, "scripts", "03_analisar_conversas.py"))
    sinais = analise.sinais_de_follow_up(conv["mensagens"])
    assert sinais["envio_falhou_iso"] is not None
    assert sinais["toques_apos_cliente"] == 0


def test_reativacao_conta_resposta_so_uma_vez(projeto):
    analise = carregar(os.path.join(projeto, "scripts", "03_analisar_conversas.py"))
    t0 = datetime(2026, 9, 1, 10, 0)

    def m(horas, lead, tipo="chat"):
        return {"criado_em": (t0 + timedelta(hours=horas)).strftime("%d-%m-%Y %H:%M:%S"), "is_lead": lead,
                "tipo": tipo, "status": "Recebida" if lead else "Enviada"}
    msgs = [m(0, True), m(1, False), m(30, False, "template"), m(60, False, "template"), m(61, True)]
    s = analise.sinais_de_follow_up(msgs)
    assert s["reativacoes"] == 2
    assert s["reativacoes_respondidas"] == 1   # a resposta vale para a última retomada antes dela


def test_painel_gerado_com_base_sintetica(base_pronta):
    texto = open(os.path.join(base_pronta, "dashboard", "data.js"), encoding="utf-8").read()
    dados = json.loads(texto[texto.index("{"):texto.rstrip().rstrip(";").rindex("}") + 1])
    assert dados["meta"]["classificadas_por_ia"] == len(dados["conversas"]) > 100
    assert dados["estoque"]["itens"]
    nomes = {c["nome"] for c in dados["conversas"]}
    assert any('onmouseover' in n for n in nomes)   # o nome chega como texto; quem escapa é o painel
    assert os.path.getsize(os.path.join(base_pronta, "dashboard", "mensagens.js")) > 1000


def test_atividade_do_time_chega_ao_painel(base_pronta):
    """Cada conversa leva ao painel o que a equipe mandou por dia (placar do Atendimento e botão "Hoje"): a soma
    bate com as mensagens enviadas sem erro, e só aparecem nomes da equipe."""
    texto = open(os.path.join(base_pronta, "dashboard", "data.js"), encoding="utf-8").read()
    dados = json.loads(texto[texto.index("{"):texto.rstrip().rstrip(";").rindex("}") + 1])
    proc = json.load(open(os.path.join(base_pronta, "dados", "conversas_processadas.json"), encoding="utf-8"))
    enviadas = {c["chat_id"]: sum(1 for m in c["mensagens"] if not m["is_lead"] and m["status"] != "Erro"
                                  and m["autor"] not in ("", "N/D")) for c in proc["conversas"]}
    assert all(isinstance(c.get("atividade_time"), list) for c in dados["conversas"])
    assert sum(len(c["atividade_time"]) for c in dados["conversas"]) > 100
    for c in dados["conversas"]:
        assert sum(n for _, _, n, *_ in c["atividade_time"]) == enviadas[c["id"]]
        assert all(len(dia) == 10 and dia[4] == "-" and autor in sintetico.VENDEDORES for dia, autor, *_ in c["atividade_time"])
        # 1ª e última hora do dia (começo e fim do atendimento no placar): HH:MM, a 1ª nunca depois da última
        assert all(len(x) == 6 and len(x[4]) == 5 and x[4][2] == ":" and x[4] <= x[5] for x in c["atividade_time"])


def test_comprador_do_revendamais_reconhecido_pelo_telefone(base_pronta):
    """A 1ª conversa sintética comprou depois do 1º contato (venda pelo WhatsApp); a 2ª já tinha comprado antes
    de escrever (pós-venda). O telefone não vai para a compra, e só essas duas conversas ganham compra_rm."""
    texto = open(os.path.join(base_pronta, "dashboard", "data.js"), encoding="utf-8").read()
    dados = json.loads(texto[texto.index("{"):texto.rstrip().rstrip(";").rindex("}") + 1])
    convs = sintetico.gerar_conversas(160)
    compras = {c["id"]: c["compra_rm"] for c in dados["conversas"] if "compra_rm" in c}
    assert set(compras) == {convs[0].id, convs[1].id}
    assert compras[convs[0].id]["pos_venda"] is False and compras[convs[0].id]["veiculo"] == "HONDA CB 500F"
    assert compras[convs[1].id]["pos_venda"] is True
    assert set(compras[convs[0].id]) == {"data", "vendedor", "veiculo", "ano", "pos_venda"}


def test_painel_nao_deixa_copia_temporaria_na_pasta_servida(base_pronta):
    """A cópia temporária de data.js/mensagens.js tem os dados de todos os vendedores: nunca fica em dashboard/."""
    assert glob.glob(os.path.join(base_pronta, "dashboard", "*.tmp")) == []
    assert glob.glob(os.path.join(base_pronta, "dados", "*.js.tmp")) == []


def test_gravacao_do_painel_com_falha_nao_deixa_temporario(projeto, monkeypatch):
    analise = carregar(os.path.join(projeto, "scripts", "03_analisar_conversas.py"), "analise_tmp")
    destino = os.path.join(projeto, "dashboard", "data.js")
    pastas = (os.path.join(projeto, "dashboard"), os.path.join(projeto, "dados"))
    vistos = []
    abrir = open

    def abrir_e_anotar(caminho, *a, **k):
        vistos.append(os.path.dirname(os.path.abspath(caminho)))
        return abrir(caminho, *a, **k)

    monkeypatch.setattr(analise, "open", abrir_e_anotar, raising=False)
    analise.gravar_js_do_painel(destino, "// teste\n", "const DASHBOARD_DATA", {"conversas": [1]})
    assert open(destino, encoding="utf-8").read().endswith('const DASHBOARD_DATA = {"conversas":[1]};\n')
    assert vistos and os.path.join(projeto, "dashboard") not in vistos   # o temporário nasce fora da pasta servida

    def falha(*a, **k):
        raise OSError("disco cheio")

    monkeypatch.setattr(analise.json, "dump", falha)
    try:
        analise.gravar_js_do_painel(destino, "// teste\n", "const DASHBOARD_DATA", {"conversas": [2]})
    except OSError:
        pass
    else:
        raise AssertionError("a falha devia subir")
    assert open(destino, encoding="utf-8").read().endswith('{"conversas":[1]};\n')   # o anterior continua inteiro
    assert [a for p in pastas if os.path.isdir(p) for a in os.listdir(p) if a.endswith(".tmp")] == []


def test_rodada_limpa_nao_deixa_nada_em_raw(base_pronta):
    assert glob.glob(os.path.join(base_pronta, "raw", "*.csv")) == []
    assert glob.glob(os.path.join(base_pronta, "csv_processados", "*.csv"))


def test_ranking_de_templates_junta_o_mesmo_texto(projeto):
    analise = carregar(os.path.join(projeto, "scripts", "03_analisar_conversas.py"), "analise_tpl")
    retomadas = [
        ("Oi Ana! Ainda tem interesse na MT-07? Faço 36x de 1.290", True, "Ana Souza", "MT-07"),
        ("Oi Bruno! Ainda tem interesse na CB 500F? Faço 36x de 980", False, "Bruno Lima", "CB 500F"),
        ("Oi Carla! Ainda tem interesse na Tiger 900? Faço 36x de 2.100", True, "Carla Dias", "Tiger 900"),
        ("Bom dia, ainda procurando moto?", False, "Diego", None),
    ]
    r = analise.ranking_templates(retomadas, minimo=2)
    assert r == [{"texto": "Oi {nome}! Ainda tem interesse na {moto}? Faço #x de #", "enviados": 3, "respondidos": 2}]


def test_origem_pelo_texto_do_link(projeto):
    analise = carregar(os.path.join(projeto, "scripts", "03_analisar_conversas.py"), "analise_origem")
    conv = lambda t: {"mensagens": [{"is_lead": True, "texto": t}], "tags": {}, "chat_name": "x", "texto_lead": t.lower(), "texto_completo": t.lower()}
    assert analise.classify_channel(conv("Olá! Vim pelo Instagram, a MT-07 ainda está aí?")) == "WhatsApp via Instagram"
    assert analise.classify_channel(conv("Oi, vi a moto no site [site]")) == "Site/Landing Page"
    assert analise.classify_channel(conv("Olá [google] quero saber da XRE")) == "Google"
    assert analise.classify_channel(conv("Boa tarde, tem CB 500?")) == "Origem não identificada"


def test_instagram_direct_separado_do_whatsapp_que_veio_do_instagram(projeto):
    """Canal "Instagram" é a conversa no direct (SellFlux, com as respostas do Zernio na mesma conversa). Quem chamou
    no WhatsApp (ChatGuru) dizendo que viu no Instagram, ou com a etiqueta INSTAGRAM, é "WhatsApp via Instagram"
    (pedido do dono, 2026-11-04)."""
    analise = carregar(os.path.join(projeto, "scripts", "03_analisar_conversas.py"), "analise_canal_ig")

    def conv(chat_id, texto, canal_tag=None):
        return {"chat_id": chat_id, "mensagens": [{"is_lead": True, "texto": texto}], "tags": {"canal_tag": canal_tag},
                "chat_name": "x", "texto_lead": texto.lower(), "texto_completo": texto.lower()}

    assert analise.classify_channel(conv("sf_101", "Oi, quanto tá?", "Instagram")) == "Instagram"
    assert analise.classify_channel(conv("sf_102", "Vi no insta, ainda tem?", "Instagram")) == "Instagram"
    assert analise.classify_channel(conv("5562", "Oi, quanto tá?", "Instagram")) == "WhatsApp via Instagram"
    assert analise.classify_channel(conv("5563", "Vi no reels, ainda tem?")) == "WhatsApp via Instagram"
    assert analise.classify_channel(conv("5564", "[ig] quero a XRE")) == "WhatsApp via Instagram"
    # O resto não muda: OLX e site seguem pelo que eram
    assert analise.classify_channel(conv("5565", "Vi no insta [olx]", "OLX")) == "OLX"
    assert analise.classify_channel(conv("sf_103", "Oi, tem CB 500?", "Facebook")) == "Facebook"


def test_templates_chegam_ao_painel(base_pronta):
    texto = open(os.path.join(base_pronta, "dashboard", "data.js"), encoding="utf-8").read()
    dados = json.loads(texto[texto.index("{"):texto.rstrip().rstrip(";").rindex("}") + 1])
    tpl = dados["templates_retomada"]
    assert tpl and "{nome}" in tpl[0]["texto"] and tpl[0]["enviados"] >= 3
    assert "_retomadas" not in dados["conversas"][0]


def test_troca_do_painel_tenta_de_novo_se_o_arquivo_estiver_em_uso(projeto, monkeypatch):
    """No Windows o os.replace falha enquanto outro programa lê o data.js: o 03 tenta de novo em vez de
    descartar a geração do painel; outros erros continuam saindo na hora."""
    analise = carregar(os.path.join(projeto, "scripts", "03_analisar_conversas.py"), "analise_troca")
    monkeypatch.setattr(analise, "ESPERA_TROCA_SEGUNDOS", 0)
    destino = os.path.join(projeto, "dashboard", "data.js")
    trocar = os.replace
    falhas = []

    def em_uso_duas_vezes(origem, alvo):
        if len(falhas) < 2:
            falhas.append(alvo)
            raise PermissionError(13, "arquivo em uso")
        return trocar(origem, alvo)

    monkeypatch.setattr(analise.os, "replace", em_uso_duas_vezes)
    analise.gravar_js_do_painel(destino, "// teste\n", "const DASHBOARD_DATA", {"conversas": [3]})
    assert len(falhas) == 2
    assert open(destino, encoding="utf-8").read().endswith('const DASHBOARD_DATA = {"conversas":[3]};\n')

    def sempre_em_uso(origem, alvo):
        raise PermissionError(13, "arquivo em uso")

    monkeypatch.setattr(analise.os, "replace", sempre_em_uso)
    with pytest.raises(PermissionError):
        analise.gravar_js_do_painel(destino, "// teste\n", "const DASHBOARD_DATA", {"conversas": [4]})
    assert open(destino, encoding="utf-8").read().endswith('{"conversas":[3]};\n'), "o painel anterior continua"
    assert not os.path.exists(os.path.join(projeto, "dados", "data.js.tmp")), "o temporário é apagado"


def test_placa_sai_dos_textos_livres_da_ia(projeto):
    """A IA às vezes repete o que o cliente digitou: uma placa passou no campo evidencia do data.js (bateria de
    usabilidade, 2026-11-04). Os textos livres da IA saem sem placa; modelo (CBR1000) e data do resumo ficam."""
    analise = carregar(os.path.join(projeto, "scripts", "03_analisar_conversas.py"), "analise_placa")
    v3 = analise.campos_v3({"evidencia": "Cliente mandou a placa RTX2B45 da moto de troca",
                            "mensagem_retomada": "Oi! Sobre a moto QWE-9876 que você ofereceu na troca...",
                            "objecao": "PRECO", "resposta_objecao": "Placa ABC1234 conferida, valor mantido"})
    assert "RTX2B45" not in v3["evidencia"] and "[placa]" in v3["evidencia"]
    assert "QWE-9876" not in v3["mensagem"] and "ABC1234" not in v3["resposta_objecao"]
    resumo = "Troca a CBR1000 (placa RTX2B45) na MT-07, volta em 10/11/2026"
    assert analise.sem_placa(resumo) == "Troca a CBR1000 (placa [placa]) na MT-07, volta em 10/11/2026"
    assert analise.sem_placa(None) is None and analise.sem_placa("") == ""
