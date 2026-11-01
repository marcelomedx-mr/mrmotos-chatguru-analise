# -*- coding: utf-8 -*-
"""Leitor do SellFlux (scripts/00s_sellflux.py, spec 010): só leitura, CSV no formato do 01, estado sem dado
pessoal. Tudo com respostas inventadas no formato real (tests/sintetico.py, SellFluxFalso); nada usa a rede."""

import csv
import glob
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone

import pytest

import sintetico
from conftest import carregar

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sf = carregar(os.path.join(RAIZ, "scripts", "00s_sellflux.py"), "sellflux_leitor")
AGORA = datetime(2026, 10, 29, 17, 0, tzinfo=timezone.utc)   # 14h em Goiânia


def falso(**kw):
    return sintetico.SellFluxFalso(sintetico.sellflux_conversas(AGORA.replace(tzinfo=None)), erro=sf.ErroSellFlux, **kw)


def linhas_csv(base):
    linhas = []
    for caminho in sorted(glob.glob(os.path.join(base, "raw", "SellFlux_juntado_*.csv"))):
        with open(caminho, encoding="utf-8-sig", newline="") as f:
            linhas += list(csv.DictReader(f))
    return linhas


def por_texto(linhas, trecho):
    return next(l for l in linhas if trecho in l["Texto"] or trecho == l["Link"])


# ── Conversão ─────────────────────────────────────────────────────────────────────────────────────────────────

def test_horario_vai_de_utc_para_goiania():
    assert sf.para_goiania("2026-10-29T02:30:00.000Z") == "28-10-2026 23:30:00"
    assert sf.para_goiania("2026-10-29T17:00:05Z") == "29-10-2026 14:00:05"
    assert sf.para_goiania(None) == ""


def test_nome_do_chat_leva_o_canal_e_nao_deixa_o_01_quebrar_o_nome():
    assert sf.nome_do_chat({"name": "Ana Teste"}, "instagram") == "Ana Teste (Instagram)"
    # O 01 divide o nome do chat em "-", "*" e "|" e tomaria o resto por interesse do cliente
    assert sf.nome_do_chat({"name": "Bruno - Quer | MT 03*"}, "instagram") == "Bruno Quer MT 03 (Instagram)"
    assert sf.nome_do_chat({"name": "", "code": "AAAA0003"}, "instagram") == "Contato AAAA0003 (Instagram)"
    assert sf.nome_do_chat({"name": "Diego"}, "whatsapp") == "Diego"


def test_primeira_carga_converte_cada_origem(tmp_path):
    base = str(tmp_path)
    assert sf.rodar(base, falso(), agora=AGORA, avisar=lambda m: None) == sf.SAIDA_CSV
    linhas = linhas_csv(base)
    assert set(linhas[0]) == set(sf.COLUNAS)
    assert {l["Chat_ID"] for l in linhas} == {"sf_101", "sf_102", "sf_103"}   # a 104 só tem mensagem de 40 dias atrás
    assert len(linhas) == 11                                                     # a nota interna não entra

    cliente = por_texto(linhas, "MT-07 ainda")
    assert (cliente["Autor"], cliente["Tipo"], cliente["Status"]) == ("N/D", "chat", "Recebida")
    assert cliente["Criado em"] == "29-10-2026 09:00:00" == cliente["Enviado em"]
    assert cliente["Chat"] == "Ana Teste (Instagram)" and cliente["Nº do Chat"] == ""

    ia = por_texto(linhas, "Já vou te passar")
    assert (ia["Autor"], ia["Tipo"], ia["Status"]) == ("IA SellFlux", "template", "Enviada")
    equipe = por_texto(linhas, "Quer ver hoje")
    assert (equipe["Autor"], equipe["Tipo"]) == ("Bruna SellFlux", "chat")      # nome do teamList, sem mapa
    app = por_texto(linhas, "respondi pelo app")
    assert app["Autor"] == "Equipe (app do Instagram)"
    falhou = por_texto(linhas, "Segue a simulação")
    assert (falhou["Autor"], falhou["Status"], falhou["Enviado em"]) == ("SellFlux · usuário 99", "Erro", "")
    assert not any("nota da equipe" in l["Texto"] for l in linhas)


def test_midia_vira_o_tipo_certo_e_post_compartilhado_vira_texto(tmp_path):
    base = str(tmp_path)
    sf.rodar(base, falso(), agora=AGORA, avisar=lambda m: None)
    linhas = linhas_csv(base)
    foto, audio = por_texto(linhas, sintetico.SF_FOTO), por_texto(linhas, sintetico.SF_AUDIO)
    assert (foto["Tipo"], foto["Texto"]) == ("image", "")
    assert (audio["Tipo"], audio["Texto"]) == ("audio", "")
    reel = por_texto(linhas, "post do Instagram")
    assert reel["Tipo"] == "chat" and reel["Link"] == ""
    assert reel["Texto"] == "[post do Instagram compartilhado] https://www.instagram.com/reel/DAbCdEf123/"
    longo = por_texto(linhas, "xxxxx")
    assert longo["Texto"].endswith(" [cortado pelo SellFlux]")


def test_midia_sem_cabecalho_vira_documento():
    msg = {"id": "1", "created_at": "2026-10-29T12:00:00.000Z", "from": "client", "message": sintetico.SF_FOTO}
    linha = sf.linha_da_mensagem(msg, "1", "X (Instagram)", "", {}, {}, "instagram", lambda url: None)
    assert (linha["Tipo"], linha["Link"]) == ("document", sintetico.SF_FOTO)


def test_mapa_de_vendedores_vale_para_equipe_e_app(tmp_path):
    base = str(tmp_path)
    os.makedirs(os.path.join(base, "dados"))
    with open(os.path.join(base, "dados", "vendedores_alias.json"), "w", encoding="utf-8") as f:
        json.dump({"7": "Bruna Costa - Consultora de Vendas MR Motos", "app": {"painel": "Rafael Dias - Consultor de Vendas"},
                   "8": ""}, f)
    sf.rodar(base, falso(), agora=AGORA, avisar=lambda m: None)
    linhas = linhas_csv(base)
    assert por_texto(linhas, "Quer ver hoje")["Autor"] == "Bruna Costa - Consultora de Vendas MR Motos"
    assert por_texto(linhas, "respondi pelo app")["Autor"] == "Rafael Dias - Consultor de Vendas"


# ── Varredura incremental e estado ──────────────────────────────────────────────────────────────────────────────

def test_varredura_incremental_grava_so_o_que_e_novo(tmp_path):
    base = str(tmp_path)
    cliente = falso()
    assert sf.rodar(base, cliente, agora=AGORA, avisar=lambda m: None) == sf.SAIDA_CSV
    assert len(glob.glob(os.path.join(base, "raw", "*.csv"))) == 1

    # Nada novo: nenhum arquivo, código 0
    assert sf.rodar(base, cliente, agora=AGORA + timedelta(minutes=1), avisar=lambda m: None) == sf.SAIDA_NADA
    assert len(glob.glob(os.path.join(base, "raw", "*.csv"))) == 1

    # Uma mensagem nova: um arquivo só com ela
    cliente.conversas[102]["mensagens"].append(
        {"id": 22, "quando": (AGORA + timedelta(minutes=2)).replace(tzinfo=None), "from": "client", "message": "Ainda tem?"})
    assert sf.rodar(base, cliente, agora=AGORA + timedelta(minutes=3), avisar=lambda m: None) == sf.SAIDA_CSV
    arquivos = sorted(glob.glob(os.path.join(base, "raw", "*.csv")), key=os.path.getmtime)
    with open(arquivos[-1], encoding="utf-8-sig", newline="") as f:
        novas = list(csv.DictReader(f))
    assert [(l["Chat_ID"], l["Texto"]) for l in novas] == [("sf_102", "Ainda tem?")]


def test_conversa_vai_para_a_ia_so_depois_de_30_minutos_parada(tmp_path):
    base = str(tmp_path)
    cliente = falso()
    sf.rodar(base, cliente, agora=AGORA, avisar=lambda m: None)
    estado = sf.ler_estado(os.path.join(base, "dados", "sellflux_estado.json"))
    assert estado["conversas"]["101"]["ia_liberada"] and estado["conversas"]["103"]["ia_liberada"]
    assert not estado["conversas"]["102"]["ia_liberada"]          # a última mensagem tem 10 min

    assert sf.rodar(base, cliente, agora=AGORA + timedelta(minutes=15), avisar=lambda m: None) == sf.SAIDA_NADA
    assert sf.rodar(base, cliente, agora=AGORA + timedelta(minutes=21), avisar=lambda m: None) == sf.SAIDA_IA
    assert sf.rodar(base, cliente, agora=AGORA + timedelta(minutes=30), avisar=lambda m: None) == sf.SAIDA_NADA   # uma vez só


def test_estado_guarda_so_ids_e_horarios(tmp_path):
    base = str(tmp_path)
    sf.rodar(base, falso(), agora=AGORA, avisar=lambda m: None)
    with open(os.path.join(base, "dados", "sellflux_estado.json"), encoding="utf-8") as f:
        texto = f.read()
    for pessoal in ("Ana Teste", "Bruno", "MT-07", "financiamento", "Bruna SellFlux", "lookaside"):
        assert pessoal not in texto
    estado = json.loads(texto)
    # envios = [horário, hash curto] do que a loja mandou (para não repetir o eco das respostas do app do Instagram)
    assert set(estado["conversas"]["101"]) == {"lead_id", "ultima_msg_em", "ids", "ia_liberada", "envios"}
    assert all(len(e) == 2 and len(e[1]) == 16 for e in estado["conversas"]["101"]["envios"])
    assert estado["varredura_em"] == "2026-10-29T17:00:00Z" and estado["ultima_falha"] is None


def test_primeira_carga_le_todas_as_paginas_e_depois_so_a_primeira(tmp_path):
    base = str(tmp_path)
    inicio = AGORA.replace(tzinfo=None) - timedelta(hours=5)
    conversas = {200: {"lead": {"id": 6000, "name": "Longa Conversa"}, "attendance_id": 9200, "criado": inicio,
                       "mensagens": [{"id": 1000 + i, "quando": inicio + timedelta(minutes=i), "from": "client",
                                      "message": f"mensagem {i}"} for i in range(130)]}}
    cliente = sintetico.SellFluxFalso(conversas, erro=sf.ErroSellFlux)
    sf.rodar(base, cliente, agora=AGORA, avisar=lambda m: None)
    assert len(linhas_csv(base)) == 130
    assert sum(1 for f, a in cliente.chamadas if f == "chatMessages") == 3        # 60 + 60 + 10

    cliente.chamadas.clear()
    conversas[200]["mensagens"].append({"id": 2000, "quando": AGORA.replace(tzinfo=None), "from": "client", "message": "nova"})
    sf.rodar(base, cliente, agora=AGORA + timedelta(minutes=1), avisar=lambda m: None)
    assert sum(1 for f, a in cliente.chamadas if f == "chatMessages") == 1        # para no id já visto
    assert len(linhas_csv(base)) == 131


def test_conversa_fechada_com_mensagem_nova_e_achada_pelo_resumo(tmp_path):
    base = str(tmp_path)
    inicio = AGORA.replace(tzinfo=None) - timedelta(days=3)
    conversas = {300: {"lead": {"id": 7000, "name": "Fechada"}, "attendance_id": 9300, "criado": inicio,
                       "mensagens": [{"id": 1, "quando": inicio, "from": "client", "message": "oi"}]}}
    cliente = sintetico.SellFluxFalso(conversas, erro=sf.ErroSellFlux)
    sf.rodar(base, cliente, agora=AGORA, avisar=lambda m: None)
    conversas[300]["status"] = 3       # o atendimento foi finalizado: sai da lista de abertos
    conversas[300]["mensagens"].append({"id": 2, "quando": AGORA.replace(tzinfo=None), "from": "team", "user_id": 8,
                                        "message": "Passando para saber se ainda tem interesse"})
    assert sf.rodar(base, cliente, agora=AGORA + timedelta(minutes=10), avisar=lambda m: None) == sf.SAIDA_CSV
    assert por_texto(linhas_csv(base), "ainda tem interesse")["Autor"] == "Rafael SellFlux"


def test_falha_na_leitura_nao_grava_csv_e_avisa(tmp_path):
    base = str(tmp_path)
    sf.rodar(base, falso(), agora=AGORA, avisar=lambda m: None)
    avisos = []
    assert sf.rodar(base, falso(falhar_em="chatList"), agora=AGORA + timedelta(minutes=10), avisar=avisos.append) == sf.SAIDA_FALHA
    assert len(glob.glob(os.path.join(base, "raw", "*.csv"))) == 1
    estado = sf.ler_estado(os.path.join(base, "dados", "sellflux_estado.json"))
    assert estado["ultima_falha"] == {"em": "2026-10-29T17:10:00Z", "motivo": "chatList: Chave não encontrada"}
    assert "101" in estado["conversas"] and estado["varredura_em"] == "2026-10-29T17:00:00Z"
    assert any("Não consegui consultar o SellFlux" in a for a in avisos)


def test_mapa_equipe_acrescenta_quem_falta_sem_mexer_no_que_existe(tmp_path):
    base = str(tmp_path)
    os.makedirs(os.path.join(base, "dados"))
    caminho = os.path.join(base, "dados", "vendedores_alias.json")
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump({"7": "Bruna Costa - Consultora de Vendas MR Motos"}, f)
    sf.mapa_equipe(base, falso(), avisar=lambda m: None)
    with open(caminho, encoding="utf-8") as f:
        mapa = json.load(f)
    assert mapa["7"] == "Bruna Costa - Consultora de Vendas MR Motos"
    assert mapa["8"] == {"sellflux": "Rafael SellFlux", "painel": ""}
    assert mapa["app"] == {"painel": ""} and "_como_preencher" in mapa
    # Recém-gravado, sem preencher, não muda nenhum autor: "painel" vazio e a nota "_" não valem
    assert sf.ler_mapa(caminho) == {"7": "Bruna Costa - Consultora de Vendas MR Motos"}


# ── Cliente: só leitura, token fora da linha de comando ─────────────────────────────────────────────────────────

class CurlFalso:
    """Faz o papel do subprocess.run do curl: responde ao MCP como o SellFlux (text/event-stream)."""

    def __init__(self, resposta_ferramenta=None, http="200"):
        self.chamadas = []
        self.resposta = resposta_ferramenta if resposta_ferramenta is not None else {"ok": True, "data": {"data": [], "total": 0}}
        self.http = http

    def __call__(self, args, input=None, **kw):
        self.chamadas.append((list(args), input))
        if "notifications/initialized" in input:
            return subprocess.CompletedProcess(args, 0, "\n@@HTTP 202", "")
        if "initialize" in input:
            corpo = {"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2025-03-26"}}
        else:
            corpo = {"jsonrpc": "2.0", "id": 2, "result": {"content": [{"type": "text", "text": json.dumps(self.resposta)}]}}
        return subprocess.CompletedProcess(args, 0, f"event: message\ndata: {json.dumps(corpo)}\n\n\n@@HTTP {self.http}", "")


def test_cliente_manda_o_token_so_pela_entrada_padrao():
    curl = CurlFalso()
    cliente = sf.ClienteSellFlux("segredo-de-teste-123", executar=curl)
    assert cliente.chamar("chatList", {}) == {"data": [], "total": 0}
    for args, entrada in curl.chamadas:
        assert args == ["curl", "-K", "-"]
        assert "segredo-de-teste-123" not in " ".join(args)
        assert "Authorization: Bearer segredo-de-teste-123" in entrada
        assert "/integration/contact/mcp" in entrada


def test_cliente_recusa_ferramenta_de_escrita_antes_de_chamar():
    curl = CurlFalso()
    cliente = sf.ClienteSellFlux("segredo", executar=curl)
    for ferramenta in ("leadUpdate", "chatTransfer", "notificationSend", "leadTagBulk", "chatSend"):
        with pytest.raises(sf.ErroSellFlux, match="fora da lista de leitura"):
            cliente.chamar(ferramenta, {})
    assert curl.chamadas == []


def test_chave_recusada_vira_erro_sem_mostrar_o_token():
    cliente = sf.ClienteSellFlux("segredo-xyz", executar=CurlFalso({"ok": False, "field": "server", "msg": "Chave não encontrada"}))
    with pytest.raises(sf.ErroSellFlux, match="Chave não encontrada"):
        cliente.chamar("chatList", {})
    cliente = sf.ClienteSellFlux("segredo-xyz", executar=CurlFalso(http="401"))
    with pytest.raises(sf.ErroSellFlux) as erro:
        cliente.chamar("chatList", {})
    assert "401" in str(erro.value) and "segredo-xyz" not in str(erro.value)


def test_resposta_fora_do_formato_falha_avisando():
    cliente = sf.ClienteSellFlux("segredo", executar=CurlFalso({"ok": True, "data": {"data": [{"id": "1"}]}}))
    with pytest.raises(sf.ErroSellFlux, match="sem id, created_at ou from"):
        cliente.chamar("chatMessages", {"chat_id": 1})


def test_sem_chave_nao_comeca():
    with pytest.raises(sf.ErroSellFlux, match="sem chave"):
        sf.ClienteSellFlux(None)


# ── O CSV no pipeline (00a, 01, 02, 03) ─────────────────────────────────────────────────────────────────────────

def test_csv_do_sellflux_passa_pelo_pipeline_como_conversa_do_painel(projeto):
    assert sf.rodar(projeto, falso(), agora=AGORA, avisar=lambda m: None) == sf.SAIDA_CSV
    arquivo = glob.glob(os.path.join(projeto, "raw", "SellFlux_juntado_*.csv"))[0]
    juntar = carregar(os.path.join(projeto, "scripts", "00a_juntar_exportacoes.py"), "juntar_sf")
    assert juntar.tipo_exportacao(arquivo) == "completa"          # não espera par, mesmo só com mensagens do cliente
    prontos, aguardando, avisos = juntar.juntar([arquivo], espera_par_s=180, avisar=lambda m: None)
    assert (prontos, aguardando, avisos) == ([arquivo], [], [])

    for script in ("01_preprocessar.py", "03_analisar_conversas.py"):
        r = sintetico.rodar(projeto, script)
        assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-1500:]
    with open(os.path.join(projeto, "dados", "conversas_processadas.json"), encoding="utf-8") as f:
        conversas = {c["chat_id"]: c for c in json.load(f)["conversas"]}
    ana = conversas["sf_101"]
    assert ana["tags"]["canal_tag"] == "Instagram"
    assert ana["metricas"]["ultimo_autor"] == "lead"
    assert ana["metricas"]["tipos_mensagem"]["template"] == 1 and ana["metricas"]["tipos_mensagem"]["image"] == 1
    # A IA do SellFlux respondeu 1 min depois, a equipe 10 min depois: o tempo de 1ª resposta é o da equipe
    assert ana["metricas"]["tempo_primeira_resposta_min"] == 10.0
    assert conversas["sf_103"]["metricas"]["msgs_com_erro"] == 1

    with open(os.path.join(projeto, "dashboard", "data.js"), encoding="utf-8") as f:
        texto = f.read()
    painel = {c["id"]: c for c in json.loads(texto[texto.index("{"):texto.rstrip().rstrip(";").rindex("}") + 1])["conversas"]}
    assert painel["sf_101"]["canal"] == "Instagram"
    assert painel["sf_101"]["vendedor_principal"] == "Bruna SellFlux"       # a IA não vira responsável
    assert "IA SellFlux" not in painel["sf_101"]["vendedores"] or painel["sf_101"]["primeiro_responsavel"] == "Bruna SellFlux"
    assert painel["sf_102"]["vendedor_principal"] == "Sem vendedor"
    assert painel["sf_101"]["whatsapp"] == "" and painel["sf_101"]["telefone"] == ""


def test_ia_paga_espera_30_minutos_so_nas_conversas_do_sellflux():
    ia = carregar(os.path.join(RAIZ, "scripts", "02_classificar_ia.py"), "classificar_sf")
    agora = datetime(2026, 10, 29, 14, 0)
    conv = lambda cid, minutos: {"chat_id": cid, "metricas": {
        "ultima_mensagem_iso": (agora - timedelta(minutes=minutos)).strftime("%Y-%m-%dT%H:%M")}}
    assert ia.esperando_sellflux(conv("sf_1", 10), agora)
    assert ia.esperando_sellflux(conv("sf_1", 29), agora)
    assert not ia.esperando_sellflux(conv("sf_1", 30), agora)
    assert not ia.esperando_sellflux(conv("sf_1", 40), agora)
    assert not ia.esperando_sellflux(conv("a1b2c3d4e5f6a1b2c3d4e5f6", 1), agora)   # ChatGuru não espera
    assert not ia.esperando_sellflux({"chat_id": "sf_2", "metricas": {}}, agora)


def test_chave_do_audio_do_instagram_usa_o_asset_id_e_a_do_chatguru_nao_muda():
    audios = carregar(os.path.join(RAIZ, "scripts", "00_audios.py"), "audios_sf")
    ia = carregar(os.path.join(RAIZ, "scripts", "02_classificar_ia.py"), "classificar_sf2")
    chatguru = ("https://chatguru-media.s3.amazonaws.com/audios/0a1b2c3d.ogg"
                "?X-Amz-Date=20260922T171500Z&X-Amz-Expires=600&X-Amz-Signature=ff")
    for modulo in (audios, ia):
        assert modulo.chave_audio(chatguru) == "0a1b2c3d.ogg"
        assert modulo.chave_audio(sintetico.SF_AUDIO) == "ig_2222"
        assert modulo.chave_audio(sintetico.SF_FOTO) != modulo.chave_audio(sintetico.SF_AUDIO)
        assert modulo.chave_audio("") == ""


# ── Tela do sandbox ─────────────────────────────────────────────────────────────────────────────────────────────

def test_conversa_do_sellflux_abre_no_sellflux_no_sandbox():
    import shutil
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    r = subprocess.run([node, os.path.join(RAIZ, "tests", "link_conversa.js"), os.path.join(RAIZ, "sandbox_painel", "app.js")],
                       cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "link da conversa: ok" in r.stdout


# ── Produção pronta e desligada: vigia e rodada leve ───────────────────────────────────────────────────────────

def test_vigia_so_le_o_sellflux_com_a_variavel_ligada_e_no_maximo_a_cada_10_min(projeto, monkeypatch):
    vigia = carregar(os.path.join(projeto, "vigiar.py"), "vigia_sf")
    chamadas = []
    monkeypatch.setattr(vigia, "executar", lambda args, limite, **kw: chamadas.append(args) or subprocess.CompletedProcess(args, 0, "", ""))
    monkeypatch.delenv("MRMOTOS_SELLFLUX_LEITURA", raising=False)
    assert vigia.checar_sellflux(lambda m: None) is None and chamadas == []          # desligada: nunca chama

    monkeypatch.setenv("MRMOTOS_SELLFLUX_LEITURA", "1")
    relogio = [1000.0]
    monkeypatch.setattr(vigia.time, "monotonic", lambda: relogio[0])
    assert vigia.checar_sellflux(lambda m: None) == 0
    assert chamadas[-1][-1].endswith(os.path.join("scripts", "00s_sellflux.py"))
    relogio[0] += 9 * 60
    assert vigia.checar_sellflux(lambda m: None) is None and len(chamadas) == 1      # antes de 10 min, não
    relogio[0] += 61
    assert vigia.checar_sellflux(lambda m: None) == 0 and len(chamadas) == 2


def test_rodada_so_com_arquivos_do_sellflux_e_leve(projeto, monkeypatch, tmp_path):
    vigia = carregar(os.path.join(projeto, "vigiar.py"), "vigia_sf2")
    assert vigia.so_do_sellflux([os.path.join("raw", "SellFlux_juntado_2026-10-29T14h00m00s.csv")])
    assert not vigia.so_do_sellflux(["raw/SellFlux_juntado_1.csv", "raw/ChatGuru_messages_juntado_1.csv"])
    assert not vigia.so_do_sellflux([])
    monkeypatch.setattr(vigia, "STATUS_PATH", str(tmp_path / "status.json"))
    monkeypatch.setattr(vigia, "LOG_PATH", str(tmp_path / "atualizacao.log"))
    args_vistos = []
    monkeypatch.setattr(vigia, "executar", lambda args, limite, **kw: args_vistos.append(args) or subprocess.CompletedProcess(args, 0, "ok", ""))
    vigia.rodar_atualizacao([], lambda m: None, None, so_conversas=True)
    vigia.rodar_atualizacao([], lambda m: None)
    assert "--so-conversas" in args_vistos[0] and "--so-conversas" not in args_vistos[1]


def test_atualizar_so_conversas_pula_estoque_dossie_gmail_cadencia_e_backup(projeto, monkeypatch, tmp_path):
    atualizar = carregar(os.path.join(projeto, "atualizar.py"), "atualizar_sf")
    rodados = []
    monkeypatch.setattr(atualizar, "rodar", lambda caminho, *a: rodados.append(os.path.basename(caminho)) or 0)
    monkeypatch.setattr(atualizar, "chave_gemini", lambda: True)
    monkeypatch.setattr(atualizar, "travar", lambda *a: object())
    monkeypatch.setattr(atualizar, "ETAPAS_PATH", str(tmp_path / "etapas.json"))
    monkeypatch.setenv("MRMOTOS_ARQUIVOS_RAW", json.dumps(["SellFlux_juntado_2026-10-29T14h00m00s.csv"]))
    monkeypatch.setattr(atualizar.sys, "argv", ["atualizar.py", "--sem-abrir", "--so-conversas"])
    atualizar.main(so_conversas=True)
    assert rodados == ["00_audios.py", "01_preprocessar.py", "02_classificar_ia.py", "03_analisar_conversas.py"]
