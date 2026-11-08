# -*- coding: utf-8 -*-
"""Central de estoque lendo o retrato pela rota GET /api/estoque do Dossiê (etapa 3 do ../DADOS.md).

O Dossiê é falso: um servidor HTTP local que serve o retrato montado do banco de mentira de test_estoque_central.
Só dados inventados."""

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from conftest import carregar
from test_estoque_central import PLACAS, criar_dossie


@pytest.fixture
def central(projeto, tmp_path, monkeypatch):
    modulo = carregar(os.path.join(projeto, "estoque_central.py"), "estoque_central_rota_teste")
    monkeypatch.setattr(modulo, "BASE", str(tmp_path / "painel"))   # dados/estoque_central.json de mentira
    (tmp_path / "painel" / "dados").mkdir(parents=True)
    return modulo


@pytest.fixture
def dossie(central, tmp_path, monkeypatch):
    """Servidor que responde /api/estoque com o retrato do banco de mentira (ou o corpo que o teste pedir)."""
    pasta = tmp_path / "dossie"
    criar_dossie(pasta)
    estado = {"corpo": json.dumps(central.retrato_banco(str(pasta))).encode("utf-8"), "codigo": 200, "pedidos": 0}

    class Rota(BaseHTTPRequestHandler):
        def do_GET(self):
            estado["pedidos"] += 1
            self.send_response(estado["codigo"] if self.path == "/api/estoque" else 404)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(estado["corpo"])

        def log_message(self, *_):
            pass

    servidor = ThreadingHTTPServer(("127.0.0.1", 0), Rota)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    monkeypatch.setenv("MRMOTOS_DOSSIE_URL", f"http://127.0.0.1:{servidor.server_address[1]}")
    monkeypatch.setenv("MRMOTOS_ESTOQUE_FONTE", "api")
    yield {"pasta": pasta, "estado": estado}
    servidor.shutdown()


def _sem_hora(r):
    return {k: v for k, v in r.items() if k != "gerado_em"}


def test_padrao_continua_lendo_o_banco(central, monkeypatch):
    monkeypatch.delenv("MRMOTOS_ESTOQUE_FONTE", raising=False)
    assert central.fonte() == "banco"
    monkeypatch.setenv("MRMOTOS_ESTOQUE_FONTE", "banco")
    assert central.fonte() == "banco"


def test_pela_rota_o_retrato_e_igual_ao_do_banco(central, dossie):
    pela_rota = central.retrato()
    assert dossie["estado"]["pedidos"] == 1
    assert _sem_hora(pela_rota) == _sem_hora(central.retrato_banco(str(dossie["pasta"])))
    texto = json.dumps(pela_rota)
    assert not any(p in texto for p in PLACAS) and "RM-SEGREDO" not in texto


def test_rota_fora_do_ar_usa_o_retrato_gravado_marcado_como_erro(central, dossie):
    gravado = central.retrato_banco(str(dossie["pasta"]))
    with open(os.path.join(central.BASE, "dados", "estoque_central.json"), "w", encoding="utf-8") as f:
        json.dump(gravado, f)
    dossie["estado"]["codigo"] = 500
    r = central.retrato()
    assert r["fontes"]["dossie"] == "erro"
    assert r["fontes"]["aviso"].startswith("não consegui consultar o Dossiê às ")
    assert r["motos"] == gravado["motos"]
    # o aviso chega ao bloco do painel
    assert central.montar(central.BASE, r)["fontes"]["aviso"] == r["fontes"]["aviso"]


def test_rota_fora_do_ar_sem_retrato_gravado_e_erro_de_leitura(central, dossie):
    dossie["estado"]["codigo"] = 500
    with pytest.raises(OSError):   # o servidor e os scripts já tratam OSError mantendo a última leitura
        central.retrato()


def test_script_que_grava_o_retrato_nao_usa_a_reserva(central, dossie):
    """O 00c passa a pasta: se a rota falha, ele mantém o arquivo como está, em vez de regravá-lo marcado."""
    with open(os.path.join(central.BASE, "dados", "estoque_central.json"), "w", encoding="utf-8") as f:
        json.dump(central.retrato_banco(str(dossie["pasta"])), f)
    dossie["estado"]["codigo"] = 503
    with pytest.raises(central.DossieSemResposta):
        central.retrato(str(dossie["pasta"]))


@pytest.mark.parametrize("corpo", [b"nao e json", b'{"versao": 99}', b'{"versao": 1}', b"[]"])
def test_resposta_estranha_nao_vira_estoque(central, dossie, corpo):
    dossie["estado"]["corpo"] = corpo
    with pytest.raises(central.DossieSemResposta):
        central.retrato_api()


def test_aceita_a_versao_2_com_o_codigo_da_moto(central, dossie):
    """specs/004-codigo-moto: o Dossiê passa a mandar o código (MR21001); o painel leva o código até o estoque."""
    v2 = central.retrato_banco(str(dossie["pasta"]))
    v2["versao"] = 2
    for m in v2["motos"]:
        m["codigo"] = "MR21001" if m["slug"] == "aprovada-2020-2020" else None
    v2["faltam_no_site"] = [dict(f, codigo="MR21002") for f in v2["faltam_no_site"]]
    dossie["estado"]["corpo"] = json.dumps(v2).encode("utf-8")
    r = central.retrato()
    assert r["versao"] == 2
    bloco = central.montar(central.BASE, r)
    assert {it["slug"]: it["codigo"] for it in bloco["itens"]}["aprovada-2020-2020"] == "MR21001"
    assert all(f["codigo"] == "MR21002" for f in bloco["faltam_no_site"])


def test_saida_leva_o_codigo_para_o_gestor(central, dossie):
    """O Gestor liga a venda à ficha pelo código: a saída no bloco do painel leva o código da moto vendida."""
    v2 = central.retrato_banco(str(dossie["pasta"]))
    v2["versao"] = 2
    for s in v2["saidas"].values():
        s["codigo"] = "MR21003"
    dossie["estado"]["corpo"] = json.dumps(v2).encode("utf-8")
    bloco = central.montar(central.BASE, central.retrato())
    assert bloco["saidas"] and all(s["codigo"] == "MR21003" for s in bloco["saidas"])


def test_sem_aviso_quando_a_leitura_deu_certo(central, dossie):
    assert central.montar(central.BASE, central.retrato())["fontes"]["aviso"] is None
