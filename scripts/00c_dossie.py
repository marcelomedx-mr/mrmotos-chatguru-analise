# -*- coding: utf-8 -*-
"""
00c_dossie.py — grava o retrato do estoque que o sistema de Dossiê conhece.

O Dossiê (outra pasta, outro programa) confere o estoque com o site e com os alertas do RevendaMais.
Aqui o banco dele é lido (somente leitura, pelo estoque_central.py) e o retrato vai para
dados/estoque_central.json: motos disponíveis (com foto e situação do dossiê), motos em estoque
ainda sem anúncio, vendidas/devolvidas (com motivo e dia) e as que o site ainda anuncia.

O 03 junta esse retrato com a leitura do site e o histórico para montar o estoque do painel. Com o
servidor no ar, o painel ainda consulta o Dossiê ao vivo (/api/estoque); este arquivo é a reserva e a
base das análises.

Só entram dados do anúncio e do veículo. Nada de cliente, vendedor, valores de negociação ou placa.

Códigos de saída: 0 = lido; 2 = Dossiê não está nesta máquina (o painel segue como antes, só com o
site); 1 = não foi possível ler (mantém a última leitura).

Uso:  python 00c_dossie.py
Pasta do Dossiê: variável MRMOTOS_DOSSIE_DIR (padrão: "@MR Motos - Dossiê" ao lado deste projeto).
"""

import json
import os
import sqlite3
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
import estoque_central

SAIDA_PATH = os.path.join(BASE_DIR, "dados", "estoque_central.json")
ANTIGO_PATH = os.path.join(BASE_DIR, "dados", "estoque_dossie.json")   # nome da 1ª versão: só saídas
AUSENTE = 2


def gravar_json(caminho, dados):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho + ".tmp", "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    os.replace(caminho + ".tmp", caminho)


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')   # console/arquivo do Windows em cp1252
    print("=" * 60)
    print("CENTRAL DE ESTOQUE (sistema de Dossiê: site + RevendaMais)")
    print("=" * 60)
    pasta = estoque_central.pasta_dossie()
    try:
        central = estoque_central.retrato(pasta)
    except (sqlite3.Error, OSError) as e:
        sys.exit(f"   ⚠️  Não foi possível ler o banco do Dossiê ({e}). Mantendo a última leitura.")
    if os.path.exists(ANTIGO_PATH):
        os.remove(ANTIGO_PATH)
    if central is None:
        # Sem Dossiê, uma leitura antiga só atrapalharia (moto que voltou ao estoque seguiria "vendida")
        if os.path.exists(SAIDA_PATH):
            os.remove(SAIDA_PATH)
        print(f"   Dossiê não encontrado em {pasta}: o painel segue só com a leitura do site.")
        sys.exit(AUSENTE)
    gravar_json(SAIDA_PATH, central)
    vendas = sum(1 for s in central["saidas"].values() if s["motivo"] == "venda")
    cobertura = central["cobertura_dossie"]
    print(f"   [OK] {cobertura['disponiveis']} disponíveis ({cobertura['aprovados']} com dossiê aprovado), "
          f"{len(central['faltam_no_site'])} sem anúncio no site, {len(central['retirar_do_site'])} a retirar do site, "
          f"{vendas} venda(s) e {len(central['saidas']) - vendas} devolução(ões) → {SAIDA_PATH}")
    fontes = central["fontes"]
    print(f"   Site conferido pelo Dossiê em {fontes['site_listado_em'] or '—'}; alertas do RevendaMais até {fontes['alertas_ate'] or '—'}.")


if __name__ == "__main__":
    main()
