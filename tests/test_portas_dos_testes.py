# -*- coding: utf-8 -*-
"""Os servidores que os testes sobem nunca usam a porta de um sistema no ar nem a de um preview do projeto.

No Windows, o http.server do Python liga SO_REUSEADDR: um segundo servidor na mesma porta sobe sem erro e passa a
receber parte dos pedidos (conferido em 07/11/2026 no Python 3.14). O tests/painel_smoke.js sorteava a porta entre
8700 e 8789, faixa com o Dossiê (8765) e o ig-intel (8787) da loja: um sorteio em ~45 podia pôr o servidor da base
sintética no lugar do Dossiê de produção durante o teste. As portas estão em docs/MAPA.md e em ../DADOS.md (seção 5).
"""

import glob
import json
import os
import re

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Sistemas no ar neste PC (../DADOS.md, seção 5, coluna Produção) e as portas do tailscale serve
PORTAS_DE_PRODUCAO = {
    8080,    # Painel (servidor.py, tarefa "MR Motos - Painel")
    8765,    # Dossiê
    8787,    # ig-intel
    8090,    # Gestor Financeiro
    8795,    # Repassinho (WAHA)
    4173,    # Lote de Peças
    3000,    # API Bancos (parado, a porta continua dele)
    8443,    # tailscale serve do Dossiê
    10000,   # tailscale serve do ig-intel
}

SORTEIO = re.compile(r"(\d{4,5})\s*\+\s*Math\.floor\(\s*Math\.random\(\)\s*\*\s*(\d+)\s*\)")


def portas_dos_previews():
    with open(os.path.join(RAIZ, ".claude", "launch.json"), encoding="utf-8") as f:
        return {c["port"] for c in json.load(f)["configurations"]}


def faixas_sorteadas():
    """{arquivo: [(primeira, ultima), ...]} das portas sorteadas pelos scripts de navegador."""
    faixas = {}
    for caminho in sorted(glob.glob(os.path.join(RAIZ, "tests", "*.js"))):
        with open(caminho, encoding="utf-8") as f:
            achadas = [(int(a), int(a) + int(n) - 1) for a, n in SORTEIO.findall(f.read())]
        if achadas:
            faixas[os.path.basename(caminho)] = achadas
    return faixas


def test_previews_do_projeto_fora_das_portas_de_producao():
    assert not portas_dos_previews() & PORTAS_DE_PRODUCAO


def test_sorteio_de_porta_dos_testes_nao_cai_em_sistema_no_ar_nem_em_preview():
    faixas = faixas_sorteadas()
    assert "painel_smoke.js" in faixas and "ux_smoke.js" in faixas   # o padrão do sorteio continua reconhecido
    proibidas = PORTAS_DE_PRODUCAO | portas_dos_previews()
    choques = {arq: sorted(p for a, b in lista for p in proibidas if a <= p <= b) for arq, lista in faixas.items()}
    assert not {arq: p for arq, p in choques.items() if p}, choques
