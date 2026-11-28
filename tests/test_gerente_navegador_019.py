# -*- coding: utf-8 -*-
"""Gestão do gerente, fila "Sem dono", motivo da perda, "copiou a mensagem" e inteligência no navegador (spec 019,
frentes E e G), no Chromium.

Sobe o servidor de verdade (servidor.PainelHandler) sobre a base sintética, com o código do sandbox_painel no lugar do
painel publicado e três logins de teste: o gerente, uma vendedora de carteira e um vendedor. Cada um entra com a
própria senha, então o data.js sai filtrado por papel como na produção (o bloco "inteligencia" inteiro só para o
gerente). tests/gerente_smoke.js roda em 1440, 768 e 375 px, nos temas escuro e claro, e faz as ações de verdade
(desligar e religar acesso, horário, folga, redistribuir, assumir, perda com motivo, copiar a mensagem); aqui se confere
o que ficou gravado. Um quarto login, sem vendedor e sem ser gerente, vê só o cartão com os números do time.
Nomes e conversas inventados. Sem o Playwright, é pulado."""

import http.server
import json
import os
import shutil
import subprocess
import sys
import threading

import pytest

from conftest import carregar, sintetico
from test_sandbox_navegador import RAIZ, _tem_playwright

SENHA = "senha-de-teste-019"
BRUNA, RAFAEL, CAIO = sintetico.VENDEDORES   # Rafael saiu da loja (desligado): a carteira dele é redistribuída


def _linhas(caminho):
    if not os.path.exists(caminho):
        return []
    with open(caminho, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def _json(caminho, padrao=None):
    if not os.path.exists(caminho):
        return padrao
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def test_gestao_e_inteligencia_no_navegador(base_pronta, tmp_path, monkeypatch):
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    if not _tem_playwright(node):
        pytest.skip("playwright não instalado (npm i playwright && npx playwright install chromium)")
    base = str(tmp_path / "gerente")
    shutil.copytree(base_pronta, base)
    dados = os.path.join(base, "dados")
    for nome in ("retomadas.json", "retomados.json", "ajustes_leads.json", "metas.json", "vendedores_inativos.json",
                 "folgas.json", "horario_loja.json", "mensagens_copiadas.jsonl", "registros_log.jsonl"):
        if os.path.exists(os.path.join(dados, nome)):
            os.remove(os.path.join(dados, nome))
    # O código do sandbox no lugar do painel publicado; data.js e mensagens.js da base sintética ficam
    dash = os.path.join(base, "dashboard")
    origem = os.path.join(RAIZ, "sandbox_painel")
    for nome in os.listdir(origem):
        if nome.startswith("_") or nome in ("data.js", "mensagens.js", "cadencia_retomada.js"):
            continue
        de, para = os.path.join(origem, nome), os.path.join(dash, nome)
        if os.path.isdir(de):
            shutil.copytree(de, para, dirs_exist_ok=True)
        else:
            shutil.copy2(de, para)

    sys.path.insert(0, base)
    m = carregar(os.path.join(base, "servidor.py"), "servidor_gerente_navegador")
    sys.path.remove(base)
    assert os.path.normcase(m.DASHBOARD_DIR) == os.path.normcase(dash)
    monkeypatch.setattr(m, "ITERACOES", 1000)
    monkeypatch.setattr(m.PainelHandler, "log_message", lambda self, *a, **k: None)   # sem uma linha por pedido na saída
    usuarios = {}
    for nome, extra in (("gerente", {"gerente": True}), ("bruna", {"vendedor": BRUNA}), ("caio", {"vendedor": CAIO}),
                        ("carla", {})):   # carla: sem vendedor e sem ser gerente (só os números do time)
        salt = "11" * 16
        usuarios[nome] = {"salt": salt, "hash": m.hash_senha(SENHA, salt), "iteracoes": 1000, **extra}
    with open(m.USUARIOS_PATH, "w", encoding="utf-8") as f:
        json.dump(usuarios, f)
    with open(m.VENDEDORES_INATIVOS_PATH, "w", encoding="utf-8") as f:
        json.dump({RAFAEL: {"desde": "2026-09-20", "por": "gerente", "em": "2026-09-20T10:00"}}, f)

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), m.PainelHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        cfg = tmp_path / "cfg.json"
        cfg.write_text(json.dumps({"gerente": {"usuario": "gerente", "senha": SENHA},
                                   "vendedor": {"usuario": "bruna", "senha": SENHA, "nome": BRUNA},
                                   "time": {"usuario": "carla", "senha": SENHA},
                                   "terceiro": "caio", "desligado": RAFAEL}), encoding="utf-8")
        prints = os.environ.get("MRMOTOS_PRINTS_GERENTE")   # pasta para guardar as telas (opcional, para conferir à mão)
        r = subprocess.run([node, os.path.join(RAIZ, "tests", "gerente_smoke.js"), f"http://127.0.0.1:{srv.server_address[1]}/",
                            str(cfg), *([prints] if prints else [])],
                           cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", timeout=900)
    finally:
        srv.shutdown()
        srv.server_close()
    assert r.returncode == 0, r.stdout[-4000:] + r.stderr[-4000:]
    assert "Gestão do gerente ok" in r.stdout

    # O que as ações da tela gravaram (a tela só mostra; quem grava e confere é o servidor)
    log = _linhas(m.REGISTROS_LOG_PATH)
    acessos = [l for l in log if l.get("tipo") == "login_acesso" and l.get("id") == "caio"]
    assert [a["depois"]["ativo"] for a in acessos] == [False, True], acessos   # desligou e religou, sem apagar
    assert _json(m.USUARIOS_PATH)["caio"]["hash"] == usuarios["caio"]["hash"]
    horario = _json(m.HORARIO_LOJA_PATH, {"versoes": []})
    assert horario["versoes"] == []                                        # salvou para a segunda e cancelou
    assert [l["depois"]["proxima"]["4"] if l["depois"]["proxima"] else None for l in log if l.get("tipo") == "horario_loja"] == [[8, 20], None]
    folgas = _json(m.FOLGAS_PATH, {})
    assert list(folgas) == [BRUNA] and len(folgas[BRUNA]) == 1, folgas     # marcou, tirou e marcou de novo
    ajustes = _json(m.AJUSTES_PATH, {})
    redistribuidas = {cid: a for cid, a in ajustes.items() if a.get("redistribuido_de") == RAFAEL}
    recebem = {a["campos"]["responsavel"] for a in redistribuidas.values()}
    assert recebem & {BRUNA, CAIO} and recebem <= {BRUNA, CAIO, "Sem vendedor"}   # as frias vão para Sem dono
    assumidas = [a for a in ajustes.values() if a.get("assumido")]
    assert len(assumidas) == 1 and assumidas[0]["campos"]["responsavel"] == BRUNA and assumidas[0]["por"] == "bruna"
    retomadas = _json(m.RETOMADAS_PATH, {})
    motivos = sorted((r["por"], r.get("motivo")) for lista in retomadas.values() for r in lista if r["resultado"] == "perdido")
    assert motivos == [("bruna", "preco"), ("gerente", "outra_loja")], motivos
    copias = _linhas(m.MENSAGENS_COPIADAS_PATH)
    assert copias and copias[0]["tela"] == "ficha" and copias[0]["por"] == "gerente" and copias[0]["origem"] in m.ORIGENS_MENSAGEM
    assert "texto" not in copias[0] and "mensagem" not in copias[0]       # só a origem, nunca o texto
