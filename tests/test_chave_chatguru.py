# -*- coding: utf-8 -*-
"""Chave MRMOTOS_CHATGURU_CSV (decisão do dono, 01/11/2026): com "0", a vigia e o atualizar.py deixam de processar as
exportações do ChatGuru em raw/; as conversas do SellFlux (SellFlux_*.csv) e o resto do pipeline continuam. Sem a
variável, tudo como antes. Dados inventados (tests/sintetico.py)."""

import glob
import json
import os
import subprocess
import sys
from datetime import datetime, timezone

import sintetico
from conftest import carregar

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AGORA = datetime(2026, 10, 29, 17, 0, tzinfo=timezone.utc)


def _raw_com_as_duas_fontes(projeto):
    """raw/ com uma exportação do ChatGuru (as duas metades) e uma leitura do SellFlux."""
    sf = carregar(os.path.join(projeto, "scripts", "00s_sellflux.py"), "sf_chave")
    falso = sintetico.SellFluxFalso(sintetico.sellflux_conversas(AGORA.replace(tzinfo=None)), erro=sf.ErroSellFlux)
    assert sf.rodar(projeto, falso, agora=AGORA, avisar=lambda m: None) == sf.SAIDA_CSV
    chatguru = sintetico.gravar_exportacao(sintetico.gerar_conversas(n=12), os.path.join(projeto, "raw"))
    return chatguru, glob.glob(os.path.join(projeto, "raw", "SellFlux_juntado_*.csv"))


def _rodar_atualizar(projeto, monkeypatch, tmp_path):
    """atualizar.main() com as etapas trocadas por um registro: devolve o que cada etapa receberia de ambiente."""
    atualizar = carregar(os.path.join(projeto, "atualizar.py"), "atualizar_chave")
    vistos = {}
    monkeypatch.setattr(atualizar, "rodar", lambda caminho, *a: vistos.setdefault(os.path.basename(caminho), {
        "arquivos": json.loads(os.environ["MRMOTOS_ARQUIVOS_RAW"]), "chatguru": os.environ.get("MRMOTOS_CHATGURU_CSV")}) and 0)
    monkeypatch.setattr(atualizar, "chave_gemini", lambda: False)
    monkeypatch.setattr(atualizar, "travar", lambda *a: object())
    monkeypatch.setattr(atualizar, "ETAPAS_PATH", str(tmp_path / "etapas.json"))
    monkeypatch.setattr(atualizar.sys, "argv", ["atualizar.py", "--sem-abrir", "--so-conversas"])
    monkeypatch.setenv("MRMOTOS_ARQUIVOS_RAW", "")   # registra para desfazer: o main grava a lista no ambiente
    monkeypatch.delenv("MRMOTOS_ARQUIVOS_RAW")
    atualizar.main(so_conversas=True)
    with open(tmp_path / "etapas.json", encoding="utf-8") as f:
        return vistos, json.load(f)["avisos"]


def test_sem_a_chave_o_chatguru_segue_como_antes(projeto, monkeypatch, tmp_path):
    chatguru, sellflux = _raw_com_as_duas_fontes(projeto)
    vistos, avisos = _rodar_atualizar(projeto, monkeypatch, tmp_path)
    arquivos = vistos["01_preprocessar.py"]["arquivos"]
    assert os.path.basename(sellflux[0]) in arquivos
    assert any(n.startswith("ChatGuru_messages_juntado_") for n in arquivos)       # as metades foram juntadas
    assert not any(os.path.exists(c) for c in chatguru)                             # originais guardados, como sempre
    assert vistos["03_analisar_conversas.py"]["chatguru"] == "1"
    assert not any("ChatGuru" in a for a in avisos)


def test_com_a_chave_desligada_o_chatguru_fica_em_raw_e_o_sellflux_segue(projeto, monkeypatch, tmp_path):
    chatguru, sellflux = _raw_com_as_duas_fontes(projeto)
    antes = {c: os.path.getsize(c) for c in chatguru}
    monkeypatch.setenv("MRMOTOS_CHATGURU_CSV", "0")
    vistos, avisos = _rodar_atualizar(projeto, monkeypatch, tmp_path)
    for etapa in ("00_audios.py", "01_preprocessar.py", "03_analisar_conversas.py"):
        assert vistos[etapa]["arquivos"] == [os.path.basename(sellflux[0])], etapa
    assert {c: os.path.getsize(c) for c in chatguru if os.path.exists(c)} == antes   # intocados, nem juntados
    assert not glob.glob(os.path.join(projeto, "raw", "ChatGuru_messages_juntado_*.csv"))
    assert vistos["03_analisar_conversas.py"]["chatguru"] == "0"


def test_com_a_chave_desligada_o_atualizar_tira_o_chatguru_da_lista_da_vigia(projeto, monkeypatch, tmp_path):
    atualizar = carregar(os.path.join(projeto, "atualizar.py"), "atualizar_chave2")
    vistos = {}
    monkeypatch.setattr(atualizar, "rodar", lambda caminho, *a: vistos.setdefault(os.path.basename(caminho),
                                                                                   json.loads(os.environ["MRMOTOS_ARQUIVOS_RAW"])) and 0)
    monkeypatch.setattr(atualizar, "chave_gemini", lambda: False)
    monkeypatch.setattr(atualizar, "travar", lambda *a: object())
    monkeypatch.setattr(atualizar, "ETAPAS_PATH", str(tmp_path / "etapas.json"))
    monkeypatch.setattr(atualizar.sys, "argv", ["atualizar.py", "--sem-abrir"])
    monkeypatch.setattr(atualizar, "atualizar_cadencia", lambda *a: None)
    monkeypatch.setenv("MRMOTOS_CHATGURU_CSV", "0")
    monkeypatch.setenv("MRMOTOS_ARQUIVOS_RAW", json.dumps(["ChatGuru_messages_juntado_1.csv", "SellFlux_juntado_1.csv"]))
    atualizar.main()
    assert vistos["01_preprocessar.py"] == ["SellFlux_juntado_1.csv"]
    with open(tmp_path / "etapas.json", encoding="utf-8") as f:
        assert any("ChatGuru" in a and "desligada" in a for a in json.load(f)["avisos"])


def test_so_o_valor_0_desliga_e_os_testes_nao_leem_o_registro(projeto, monkeypatch):
    atualizar = carregar(os.path.join(projeto, "atualizar.py"), "atualizar_chave3")
    assert atualizar.chatguru_csv_ligado()                       # sem a variável (o conftest tira a da máquina)
    for valor, ligado in (("0", False), (" 0 ", False), ("1", True), ("", True), ("nao", True)):
        monkeypatch.setenv("MRMOTOS_CHATGURU_CSV", valor)
        assert atualizar.chatguru_csv_ligado() is ligado, valor
    assert os.environ["MRMOTOS_SEM_REGISTRO"] == "1"


def test_conftest_tira_as_chaves_da_maquina_do_ambiente_e_do_registro():
    """MRMOTOS_ESTOQUE_FONTE=api e MRMOTOS_VENDAS_RM_FONTE=dossie (setx desta máquina, 01/11/2026) faziam 10 testes de
    estoque e vendas lerem o Dossiê de produção. O conftest tira as chaves do ambiente e da leitura do registro."""
    import pytest
    import conftest
    for nome in ("MRMOTOS_ESTOQUE_FONTE", "MRMOTOS_VENDAS_RM_FONTE", "MRMOTOS_ESTOQUE_HISTORICO_FONTE",
                 "MRMOTOS_CHATGURU_CSV", "MRMOTOS_SELLFLUX_LEITURA"):
        assert nome in conftest.CHAVES_DA_MAQUINA and nome not in os.environ
        if sys.platform == "win32":
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                with pytest.raises(OSError):
                    winreg.QueryValueEx(k, nome)


def test_vigia_com_a_chave_desligada_separa_o_chatguru_e_avisa_uma_vez(projeto, monkeypatch, tmp_path):
    vigia = carregar(os.path.join(projeto, "vigiar.py"), "vigia_chave")
    prontos = ["raw/ChatGuru_messages_enviadas_1.csv", "raw/SellFlux_juntado_1.csv"]
    assert vigia.separar_chatguru(prontos) == (prontos, [])                          # padrão: tudo segue
    monkeypatch.setenv("MRMOTOS_CHATGURU_CSV", "0")
    assert vigia.separar_chatguru(prontos) == (["raw/SellFlux_juntado_1.csv"], ["raw/ChatGuru_messages_enviadas_1.csv"])

    # Uma volta do laço: o CSV do ChatGuru fica em raw/, com um aviso no painel, e nenhuma rodada começa por ele
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "ChatGuru_messages_enviadas_2026-11-01T10h00m00s.csv").write_text("x", encoding="utf-8")
    for nome, valor in (("RAW_DIR", str(raw)), ("STATUS_PATH", str(tmp_path / "status.json")),
                        ("TRAVA_VIGIA", str(tmp_path / ".vigia.lock")), ("ESTAVEL_POR", 0), ("INTERVALO", 0)):
        monkeypatch.setattr(vigia, nome, valor)
    monkeypatch.setattr(vigia, "checar_estoque_diario", lambda avisar: None)
    monkeypatch.setattr(vigia, "rodar_atualizacao", lambda *a, **k: (_ for _ in ()).throw(AssertionError("rodou")))
    import threading
    parar, voltas, avisos = threading.Event(), [0], []

    def avisar(m):
        avisos.append(m)

    def wait(_):
        voltas[0] += 1
        if voltas[0] >= 3:
            parar.set()
        return parar.is_set()
    monkeypatch.setattr(parar, "wait", wait)
    vigia.vigiar(parar, avisar)
    assert (raw / "ChatGuru_messages_enviadas_2026-11-01T10h00m00s.csv").exists()
    assert sum("ChatGuru desligada" in a for a in avisos) == 1                        # avisa uma vez, não a cada volta
    assert "ChatGuru desligada" in vigia.ler_status()["aviso_vigia"]["texto"]


def test_vigia_com_o_chatguru_desligado_faz_a_rodada_diaria_completa(projeto, monkeypatch, tmp_path):
    vigia = carregar(os.path.join(projeto, "vigiar.py"), "vigia_chave2")
    chamadas = []
    monkeypatch.setattr(vigia, "executar", lambda args, limite, **kw: chamadas.append((args, kw["env"])) or
                        subprocess.CompletedProcess(args, 0, "", ""))
    monkeypatch.setattr(vigia, "LOG_PATH", str(tmp_path / "log.txt"))
    monkeypatch.setattr(vigia, "estoque_conferido_hoje", lambda: False)
    monkeypatch.setattr(vigia, "HORA_ESTOQUE_DIARIO", 0)
    vigia.checar_estoque_diario(lambda m: None)
    assert chamadas[-1][0][-1] == "--so-estoque"                                     # padrão: como antes
    vigia._ultima_checagem_estoque = 0.0
    monkeypatch.setenv("MRMOTOS_CHATGURU_CSV", "0")
    vigia.checar_estoque_diario(lambda m: None)
    args, env = chamadas[-1]
    assert args[-1] == "--sem-abrir" and "--so-estoque" not in args                  # completa: cadência e backup
    assert env["MRMOTOS_ARQUIVOS_RAW"] == "[]"                                       # sem nenhum CSV


def test_sellflux_desliga_pelo_valor_e_falha_leva_o_aviso_ao_painel_no_maximo_1x_por_hora(projeto, monkeypatch):
    vigia = carregar(os.path.join(projeto, "vigiar.py"), "vigia_chave3")
    assert not vigia.sellflux_ligado()
    monkeypatch.setenv("MRMOTOS_SELLFLUX_LEITURA", "0")
    assert not vigia.sellflux_ligado()
    monkeypatch.setenv("MRMOTOS_SELLFLUX_LEITURA", "1")
    assert vigia.sellflux_ligado()

    relogio = [5000.0]
    monkeypatch.setattr(vigia.time, "monotonic", lambda: relogio[0])
    assert [vigia.precisa_rodada_leve(c) for c in (None, 0, 10)] == [False, False, False]
    assert vigia.precisa_rodada_leve(vigia.SELLFLUX_LIBEROU_IA)
    assert vigia.precisa_rodada_leve(1)                    # 1ª falha: o painel passa a mostrar
    relogio[0] += 30 * 60
    assert not vigia.precisa_rodada_leve(1)                # dentro da hora, não repete
    assert vigia.precisa_rodada_leve(vigia.SELLFLUX_LIBEROU_IA)
    relogio[0] += 31 * 60
    assert vigia.precisa_rodada_leve(1)
    assert vigia.precisa_rodada_leve(0)                    # voltou sem novidade: uma rodada tira o aviso do painel
    assert not vigia.precisa_rodada_leve(0)
    assert vigia.precisa_rodada_leve(1)                    # falha nova depois da volta aparece logo
    assert not vigia.precisa_rodada_leve(1)


def test_painel_mede_a_idade_do_chatguru_sem_as_conversas_do_sellflux(projeto, monkeypatch):
    """O cabeçalho avisa "exporte o ChatGuru" pela última mensagem do ChatGuru, não pela do SellFlux (que chega a cada
    10 min); traz a última leitura do SellFlux e se a análise do ChatGuru está ligada."""
    _raw_com_as_duas_fontes(projeto)
    env = dict(os.environ, PYTHONIOENCODING="utf-8", MRMOTOS_CHATGURU_CSV="0")
    env.pop("MRMOTOS_ARQUIVOS_RAW", None)
    for script in ("01_preprocessar.py", "03_analisar_conversas.py"):
        r = subprocess.run([sys.executable, os.path.join(projeto, "scripts", script)], cwd=os.path.join(projeto, "scripts"),
                           env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
        assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-1500:]
    with open(os.path.join(projeto, "dashboard", "data.js"), encoding="utf-8") as f:
        texto = f.read()
    dados = json.loads(texto[texto.index("{"):texto.rstrip().rstrip(";").rindex("}") + 1])
    meta = dados["meta"]
    ultima = lambda pref: max(c["ultima_msg_iso"] for c in dados["conversas"] if c["id"].startswith("sf_") == pref)
    assert meta["chatguru_ate"] == ultima(False) and meta["chatguru_ate"] < meta["data_referencia_iso"]
    assert meta["data_referencia_iso"] == ultima(True)
    assert meta["chatguru_csv"] is False
    assert meta["sellflux"]["lido_em"] == "2026-10-29T17:00:00Z" and meta["sellflux"]["falha"] is None


def test_com_o_chatguru_ligado_o_dia_de_referencia_segue_a_exportacao_do_chatguru(projeto, monkeypatch):
    """01/11/2026: com o SellFlux trazendo mensagens de hoje, a referência da tela (fila do dia, funil, período) foi
    para hoje e o WhatsApp sumiu das visões do dia. Enquanto o ChatGuru estiver ligado, a referência é a última
    exportação dele; a última atividade de qualquer origem fica em `ultima_atividade_iso`."""
    _raw_com_as_duas_fontes(projeto)
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    env.pop("MRMOTOS_ARQUIVOS_RAW", None)
    env.pop("MRMOTOS_CHATGURU_CSV", None)
    for script in ("01_preprocessar.py", "03_analisar_conversas.py"):
        r = subprocess.run([sys.executable, os.path.join(projeto, "scripts", script)], cwd=os.path.join(projeto, "scripts"),
                           env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
        assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-1500:]
    with open(os.path.join(projeto, "dashboard", "data.js"), encoding="utf-8") as f:
        texto = f.read()
    meta = json.loads(texto[texto.index("{"):texto.rstrip().rstrip(";").rindex("}") + 1])["meta"]
    assert meta["chatguru_csv"] is True
    assert meta["data_referencia_iso"] == meta["chatguru_ate"]
    assert meta["ultima_atividade_iso"] > meta["data_referencia_iso"]


# A tela (sandbox_painel/operacao.js) com o meta e as conversas que o 03 gravou: o dia da base, o "até" de cada conversa e
# as retomadas "feitas" do cartão Tarefas & Fila do Dia
VISOES_DO_DIA_JS = r"""
const fs = require('fs'), vm = require('vm');
const [operacao, entrada] = process.argv.slice(1);
const ctx = { Array, Object, Set, Map, Number, String, Boolean, Math, Date, document: { addEventListener() {} } };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(operacao, 'utf8'), ctx);
const { meta, cg, sf } = JSON.parse(fs.readFileSync(entrada, 'utf8'));
const dia = ctx.intervaloDoDia(meta);
const retomadas = { [cg.id]: [{ em: meta.chatguru_ate, resultado: 'respondeu' }],
                    [sf.id]: [{ em: meta.sellflux_ate, resultado: 'respondeu' }] };
const tarefas = ctx.calcularTarefasFilaDia([], { refDiaISO: dia.de, refAteISO: dia.ate, retomadas, conversasTodas: [cg, sf] });
console.log(JSON.stringify({ dia, feitas: tarefas.feitasHoje,
                             refCg: ctx.referenciaDaConversa(cg, meta), refSf: ctx.referenciaDaConversa(sf, meta) }));
"""


def test_cada_origem_conta_pelo_seu_ate_e_o_dia_da_base_cobre_as_duas(projeto, tmp_path):
    """01/11/2026: com a referência presa à exportação do ChatGuru, os leads do Instagram mais novos que ela ficavam fora
    das visões "do dia". Cada origem leva o seu "até" no meta (ChatGuru: última mensagem exportada; SellFlux: última
    leitura) e o dia da base vai do mais antigo ao mais novo: o Instagram não some e o dia do WhatsApp não fica vazio.
    `data_referencia_iso` e `ultima_atividade_iso` continuam como a tela de hoje lê."""
    import shutil
    node = shutil.which("node")
    if not node:
        import pytest
        pytest.skip("node não instalado")
    _raw_com_as_duas_fontes(projeto)
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    env.pop("MRMOTOS_ARQUIVOS_RAW", None)
    for script in ("01_preprocessar.py", "03_analisar_conversas.py"):
        r = subprocess.run([sys.executable, os.path.join(projeto, "scripts", script)], cwd=os.path.join(projeto, "scripts"),
                           env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
        assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-1500:]
    with open(os.path.join(projeto, "dashboard", "data.js"), encoding="utf-8") as f:
        texto = f.read()
    dados = json.loads(texto[texto.index("{"):texto.rstrip().rstrip(";").rindex("}") + 1])
    meta, conversas = dados["meta"], dados["conversas"]
    ultima = lambda pref: max(c["ultima_msg_iso"] for c in conversas if c["id"].startswith("sf_") == pref)
    assert meta["chatguru_ate"] == ultima(False)
    assert meta["sellflux_ate"] == ultima(True)
    assert meta["chatguru_ate"][:10] < meta["sellflux_ate"][:10]                    # dias diferentes, como em 31/10 e 01/11
    assert meta["data_referencia_iso"] == meta["chatguru_ate"]                       # a tela publicada continua igual
    assert meta["ultima_atividade_iso"] == meta["sellflux_ate"]

    cg = next(c for c in conversas if not c["id"].startswith("sf_"))
    sf = next(c for c in conversas if c["id"].startswith("sf_"))
    entrada = tmp_path / "visoes.json"
    entrada.write_text(json.dumps({"meta": meta, "cg": cg, "sf": sf}), encoding="utf-8")
    r = subprocess.run([node, "-e", VISOES_DO_DIA_JS, os.path.join(RAIZ, "sandbox_painel", "operacao.js"), str(entrada)],
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    tela = json.loads(r.stdout)
    assert tela["dia"] == {"de": meta["chatguru_ate"][:10], "ate": meta["sellflux_ate"][:10]}
    assert tela["refCg"] == meta["chatguru_ate"] and tela["refSf"] == meta["sellflux_ate"]
    assert tela["feitas"] == 2                     # a retomada do dia do ChatGuru e a do dia do SellFlux
