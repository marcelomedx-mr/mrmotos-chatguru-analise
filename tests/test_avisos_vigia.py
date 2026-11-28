# -*- coding: utf-8 -*-
"""Uma importação bem-sucedida resolve avisos antigos, mas não os novos."""

import json
import os

import pytest

from conftest import carregar


@pytest.mark.parametrize("ok,arquivos,inicio,ativo", [
    (True, ["novo.csv"], "2026-10-02T17:48:57", False),
    (False, ["novo.csv"], "2026-10-02T17:48:57", True),
    (True, [], "2026-10-02T17:48:57", True),
    (True, ["novo.csv"], "2026-10-02T16:00:00", True),
])
def test_aviso_antigo_resolvido_so_por_importacao_posterior(projeto, tmp_path, ok, arquivos, inicio, ativo):
    vigia = carregar(os.path.join(projeto, "vigiar.py"), "vigia_aviso")
    estado = {"ok": ok, "arquivos": arquivos, "em_andamento": False,
              "iniciado_em": inicio, "concluido_em": "2026-10-02T17:50:49",
              "aviso_vigia": {"texto": "CSV rejeitado", "em": "2026-10-02T16:48:16"}}
    caminho = tmp_path / "status.json"
    caminho.write_text(json.dumps(estado), encoding="utf-8")
    vigia.STATUS_PATH = str(caminho)
    assert bool(vigia.ler_status().get("aviso_vigia")) is ativo


def test_aviso_chegado_durante_atualizacao_continua_visivel(projeto, tmp_path):
    vigia = carregar(os.path.join(projeto, "vigiar.py"), "vigia_aviso_novo")
    estado = {"ok": True, "arquivos": ["novo.csv"], "em_andamento": False,
              "iniciado_em": "2026-10-02T17:48:57", "concluido_em": "2026-10-02T17:50:49",
              "aviso_vigia": {"texto": "Outro CSV rejeitado", "em": "2026-10-02T17:49:00"}}
    caminho = tmp_path / "status.json"
    caminho.write_text(json.dumps(estado), encoding="utf-8")
    vigia.STATUS_PATH = str(caminho)
    assert vigia.ler_status()["aviso_vigia"] == estado["aviso_vigia"]
