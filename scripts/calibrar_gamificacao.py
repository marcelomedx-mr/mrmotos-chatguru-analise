# -*- coding: utf-8 -*-
"""calibrar_gamificacao.py — números da semana zero do jogo do atendimento, só em agregados.

Lê a base do painel (dados/conversas_processadas.json, dashboard/data.js e os registros do time), roda o
gamificacao.calcular sem gravar nada e imprime, por semana, as taxas do time (no prazo, fila da noite, desafios) e,
por vendedor com rótulo V1, V2... (do maior volume para o menor, sem nome), os itens com estrela e os informativos.
Também mostra por que as primeiras respostas viram "vazias" (texto curto, mensagem pronta) para a conferência do dono.

    python -P scripts/calibrar_gamificacao.py [--semanas 8]

Regra da semana zero (spec v1, seção 15): se a taxa do time num item se afastar mais de 5 pontos do valor de
referência, as três faixas andam a mesma diferença, arredondada a 5. Não grava nada; não chama a IA."""

import argparse
import importlib.util
import json
import os
import sys
from collections import Counter
from datetime import datetime

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFERENCIA = {"resposta": 0.47, "retomada": 0.19, "no_prazo": 0.37}


def _vizinho(nome):
    spec = importlib.util.spec_from_file_location(nome[:-3], os.path.join(BASE, nome))
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _ler(nome, padrao):
    try:
        with open(os.path.join(BASE, "dados", nome), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return padrao


def _pct(f, t):
    return f"{f / t:.0%}" if t else "—"


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--semanas", type=int, default=8)
    args = ap.parse_args()
    g = _vizinho("gamificacao.py")
    conversas = _ler("conversas_processadas.json", {}).get("conversas", [])
    with open(os.path.join(BASE, "dashboard", "data.js"), encoding="utf-8") as f:
        texto = f.read()
    dados = json.loads(texto[texto.index("{"):texto.rstrip().rstrip(";").rindex("}") + 1])
    usuarios = _ler("painel_usuarios.json", None)
    logins = ({u["vendedor"] for u in usuarios.values() if isinstance(u, dict) and u.get("vendedor")}
              if isinstance(usuarios, dict) else None)
    registros = {"retomadas": _ler("retomadas.json", {}), "vendas": _ler("vendas.json", {}),
                 "ajustes": _ler("ajustes_leads.json", {}), "inativos": _ler("vendedores_inativos.json", {}),
                 "metas": _ler("metas.json", {}), "folgas": _ler("folgas.json", {}), "logins": logins}
    meta = dict(dados["meta"], instagram_medido=bool(dados["meta"].get("sellflux")) and g.variavel("MRMOTOS_ZERNIO_RESPOSTAS") == "1")
    bloco, estado, risco = g.calcular(conversas, {c["id"]: c for c in dados["conversas"]}, registros, {},
                                      _ler("gamificacao_config.json", {}), meta, datetime.now())

    semanas = sorted(estado["semanas"])[-args.semanas:]
    print(f"Base até {meta.get('data_referencia_iso')} · {len(conversas)} conversas · {bloco['time']['membros']} no time · "
          f"{len(bloco['vendedores'])} jogando (com login) · {len(risco)} cliente(s) em risco agora")
    print("\nTime por semana (no prazo = lead novo com conteúdo em 15 min úteis, ou até as 9h com a loja fechada):")
    for s in semanas:
        f, t = estado["semanas"][s]["time"]["no_prazo"]
        print(f"  {s}  no prazo {_pct(f, t):>4} ({f}/{t})  alvo {estado['semanas'][s]['time']['alvo']:.0%}")
    rotulos = {v: f"V{i + 1}" for i, v in enumerate(sorted(bloco["analise"], key=lambda v: -sum(
        s["resposta"][1] for s in bloco["analise"][v]["semanas"])))}
    print(f"\nPor vendedor, soma das últimas {args.semanas} semanas (rótulo por volume; * = joga):")
    soma_item = {"resposta": [0, 0], "retomada": [0, 0], "ritmo": [0, 0]}
    for v, rot in sorted(rotulos.items(), key=lambda kv: int(kv[1][1:])):
        linhas = [x for x in bloco["analise"][v]["semanas"] if x["inicio"] in semanas]
        partes = []
        for item in ("resposta", "retomada", "ritmo"):
            f, t = sum(x[item][0] for x in linhas), sum(x[item][1] for x in linhas)
            soma_item[item][0] += f
            soma_item[item][1] += t
            partes.append(f"{item} {_pct(f, t):>4} ({f:.0f}/{t:.0f})")
        vazia = [x["comecou_vazia"] for x in linhas if x["comecou_vazia"] is not None]
        limpos, trab = sum(x["dias_limpos"] for x in linhas), sum(x["dias_trabalhados"] for x in linhas)
        print(f"  {rot}{'*' if bloco['analise'][v]['joga'] else ' '} " + " · ".join(partes)
              + f" · começou vazia {sum(vazia) / len(vazia):.0%}" * bool(vazia) + f" · dias limpos {limpos}/{trab}"
              + f" · sem mensagem {sum(x['dias_sem_mensagem'] for x in linhas)} · pegou atrasado {sum(x['pegou_atrasado'] for x in linhas)}")
    print("\nFaixas sugeridas pela regra da semana zero (taxa do time medida contra a referência):")
    faixas = g._config(_ler("gamificacao_config.json", {}))["faixas"]
    for item in ("resposta", "retomada"):
        f, t = soma_item[item]
        if not t:
            continue
        medida = f / t
        desvio = medida - REFERENCIA[item]
        passo = round(desvio * 20) / 20 if abs(desvio) > 0.05 else 0.0
        novas = [round(max(0.05, x + passo), 2) for x in faixas[item]]
        print(f"  {item}: medida {medida:.0%}, referência {REFERENCIA[item]:.0%} → faixas {faixas[item]} → {novas}")

    # Por que a 1ª resposta vira vazia: contagem por motivo (sem texto de mensagem)
    prontas = g.mensagens_prontas(conversas)
    motivos = Counter()
    for c in conversas:
        if str(c.get("chat_id")).startswith("sf_") and not meta["instagram_medido"]:
            continue
        viu_cliente = False
        for m in c.get("mensagens") or []:
            if m.get("is_lead"):
                viu_cliente = True
                continue
            if not viu_cliente or m.get("tipo") == "template" or m.get("status") == "Erro" or not g._autor_real(m.get("autor")):
                continue
            t = g._dt(m.get("criado_em"))
            if not t or t.date().isoformat() < semanas[0]:
                break
            n = g._normal(m.get("texto"))
            pronta = g.chave_pronta(m.get("texto"), c.get("chat_name")) in prontas.get(g.semana_de(t), ())
            if g._eh_midia(m):
                motivos["mídia"] += 1
            elif g._tem_dado(n):
                motivos["dado (preço, ano, parcelas)" + (" em mensagem pronta" if pronta and "r$" not in n else "")] += 1
            else:
                le = g._letras_uteis(n)
                ok = le >= 20 or ("?" in n and le >= 10)
                motivos[("texto com conteúdo" if ok else "texto curto/frase vazia") + (" em mensagem pronta" if pronta else "")] += 1
            break
    total = sum(motivos.values())
    print(f"\n1ª mensagem humana depois do cliente ({total} conversas): o que conta como conteúdo é mídia, dado e texto"
          " com conteúdo fora de mensagem pronta")
    for motivo, n in motivos.most_common():
        print(f"  {motivo:45s} {n:6d} ({n / total:.0%})")


if __name__ == "__main__":
    main()
