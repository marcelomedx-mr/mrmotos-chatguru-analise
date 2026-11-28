# -*- coding: utf-8 -*-
"""calibrar_gamificacao.py — réguas do jogo e da avaliação do atendimento, só em agregados.

Lê a base do painel (dados/conversas_processadas.json, dashboard/data.js e os registros do time), roda a mesma conta
do 03 (calcular_avaliacao: o jogo lendo os itens da avaliação) sem estado congelado e sem gravar nada, e imprime, por
semana, as taxas do time e, por vendedor com rótulo V1, V2... (do maior volume para o menor, sem nome): os itens com
estrela e os informativos do jogo, o atendimento (checklist por vendedor), as vendas e assistências e as réguas
sugeridas (faixas, partida da meta do time e tolerância do dia limpo). Também mostra por que as primeiras respostas
viram "vazias" (texto curto, mensagem pronta) para a conferência do dono.

    python -P scripts/calibrar_gamificacao.py [--semanas 12]

Réguas (spec 018, seção 6): bronze perto da mediana das medianas individuais, prata perto do p75 típico, ouro no topo
(o maior p75), arredondados a 5 pontos; meta do time entre a mediana e o p75 das semanas do time; tolerância do dia
limpo: a menor em que todo vendedor ativo teve pelo menos 10% de dias limpos. Não grava nada; não chama a IA."""

import argparse
import importlib.util
import json
import os
import statistics
import sys
from collections import Counter

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MINIMO_SEMANA = {"resposta": 8, "retomada": 5, "atendimento": 6}   # casos na semana para entrar na régua


def _vizinho(caminho, nome):
    spec = importlib.util.spec_from_file_location(nome, caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _pct(f, t):
    return f"{f / t:.0%}" if t else "—"


def _p75(valores):
    v = sorted(valores)
    return v[min(len(v) - 1, max(0, round(0.75 * (len(v) - 1))))] if v else None


def _cinco(x):
    return round(round(x * 20) / 20, 2)


def reguas(series):
    """{pessoa: [taxas semanais]} → (bronze, prata, ouro) ou None com menos de 2 pessoas com 2 semanas."""
    validas = {v: t for v, t in series.items() if len(t) >= 2}
    if len(validas) < 2:
        return None
    medianas = [statistics.median(t) for t in validas.values()]
    p75 = [_p75(t) for t in validas.values()]
    bronze = max(0.05, _cinco(statistics.median(medianas)))
    prata = max(bronze + 0.05, _cinco(statistics.median(p75)))
    ouro = max(prata + 0.05, _cinco(max(p75)))
    return round(bronze, 2), round(prata, 2), round(ouro, 2)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--semanas", type=int, default=12)
    args = ap.parse_args()
    os.environ.setdefault("MRMOTOS_SEM_IA", "1")
    sys.path.insert(0, BASE)
    m03 = _vizinho(os.path.join(BASE, "scripts", "03_analisar_conversas.py"), "analisar_para_calibrar")
    g = m03.gamificacao
    with open(os.path.join(BASE, "dados", "conversas_processadas.json"), encoding="utf-8") as f:
        conversas = json.load(f).get("conversas", [])
    with open(os.path.join(BASE, "dashboard", "data.js"), encoding="utf-8") as f:
        texto = f.read()
    dados = json.loads(texto[texto.index("{"):texto.rstrip().rstrip(";").rindex("}") + 1])
    ctx = m03.contexto_do_jogo(dados)
    ctx.update(estado_jogo={}, estado_avaliacao={}, contestacoes={})   # a régua olha os dados, não a memória congelada
    ia = m03.modulo_ia()
    calc = m03.calcular_avaliacao(conversas, dados["conversas"], m03.carregar_classificacao_ia(), ctx,
                                  lambda link: ia.TRANSCRICOES.get(ia.chave_audio(link)))
    if not calc["jogo"]:
        sys.exit(f"O jogo não foi calculado: {calc['erro_jogo']}")
    bloco, estado, risco = calc["jogo"]
    av = calc["bloco"]
    meta = ctx["referencia"]

    semanas = sorted(estado["semanas"])[-args.semanas:]
    print(f"Base até {meta.get('data_referencia_iso')} · {len(conversas)} conversas · {bloco['time']['membros']} no time · "
          f"{len(bloco['vendedores'])} jogando (com login) · {len(risco)} cliente(s) em risco agora")
    print("\nTime por semana (no prazo = lead novo com conteúdo em 15 min úteis, ou até as 9h com a loja fechada):")
    taxas_time = []
    for s in semanas:
        f, t = estado["semanas"][s]["time"]["no_prazo"]
        if t:
            taxas_time.append(f / t)
        print(f"  {s}  no prazo {_pct(f, t):>4} ({f}/{t})  alvo {estado['semanas'][s]['time']['alvo']:.0%}")

    # Rótulos: V1, V2... pelo volume de leads (análise do jogo); quem só aparece na avaliação (ex.: vende só no salão), S1...
    volume = {v: sum(s["resposta"][1] for s in bloco["analise"][v]["semanas"]) for v in bloco["analise"]}
    rotulos = {v: f"V{i + 1}" for i, v in enumerate(sorted(volume, key=lambda v: -volume[v]))}
    for i, v in enumerate(sorted(x for x in av["vendedores"] if x not in rotulos)):
        rotulos[v] = f"S{i + 1}"
    ordem = sorted(rotulos.items(), key=lambda kv: (kv[1][0], int(kv[1][1:])))

    print(f"\nPor vendedor, soma das últimas {args.semanas} semanas (rótulo por volume; * = joga):")
    for v, rot in ordem:
        if v not in bloco["analise"]:
            continue
        linhas = [x for x in bloco["analise"][v]["semanas"] if x["inicio"] in semanas]
        partes = []
        for item in ("resposta", "retomada", "ritmo"):
            f, t = sum(x[item][0] for x in linhas), sum(x[item][1] for x in linhas)
            partes.append(f"{item} {_pct(f, t):>4} ({f:.0f}/{t:.0f})")
        vazia = [x["comecou_vazia"] for x in linhas if x["comecou_vazia"] is not None]
        limpos, trab = sum(x["dias_limpos"] + x.get("dias_coringa", 0) for x in linhas), sum(x["dias_trabalhados"] for x in linhas)
        print(f"  {rot}{'*' if bloco['analise'][v]['joga'] else ' '} " + " · ".join(partes)
              + f" · começou vazia {sum(vazia) / len(vazia):.0%}" * bool(vazia) + f" · dias limpos {limpos}/{trab}"
              + f" · sem mensagem {sum(x['dias_sem_mensagem'] for x in linhas)} · pegou atrasado {sum(x['pegou_atrasado'] for x in linhas)}")

    # Avaliação: atendimento, vendas e assistências (cada um pelos próprios atos)
    itens_rot = av["regras"]["itens_roteiro"]
    fontes = calc["fontes"]
    print(f"\nAtendimento (checklist por vendedor, passos feitos ÷ que se aplicavam; conversas: IA {fontes.get('ia', 0)},"
          f" um vendedor só {fontes.get('unico', 0)}, regra de evidência {fontes.get('regra', 0)}, só do time {fontes.get('time', 0)}):")
    print("  " + " " * 6 + " total  " + " ".join(f"{i[:12]:>12}" for i in itens_rot))
    series = {"resposta": {}, "retomada": {}, "atendimento": {}}
    for v, rot in ordem:
        entrada = av["vendedores"].get(v)
        if not entrada:
            continue
        linhas = [x for x in entrada["semanas"] if x["inicio"] in semanas]
        feitos = sum(x["atendimento"]["feitos"] for x in linhas)
        aplic = sum(x["atendimento"]["aplicaveis"] for x in linhas)
        por_item = [_pct(sum(x["atendimento"]["itens"][i][0] for x in linhas), sum(x["atendimento"]["itens"][i][1] for x in linhas))
                    for i in itens_rot]
        if not aplic:
            continue
        print(f"  {rot:5} {_pct(feitos, aplic):>5}  " + " ".join(f"{p:>12}" for p in por_item) + f"  ({aplic} passos)")
        for item in series:
            for x in linhas:
                f, t = (x["atendimento"]["feitos"], x["atendimento"]["aplicaveis"]) if item == "atendimento" else x[item]
                if t >= MINIMO_SEMANA[item]:
                    series[item].setdefault(v, []).append(f / t)
    linhas_t = [x for x in av["time"]["semanas"] if x["inicio"] in semanas]
    ft, at = sum(x["atendimento"]["feitos"] for x in linhas_t), sum(x["atendimento"]["aplicaveis"] for x in linhas_t)
    print(f"  time  {_pct(ft, at):>5}  (checklist da conversa inteira, {at} passos)")

    vendas = calc["vendas"]
    print(f"\nVendas e assistências (venda conta para quem fechou, assistência para quem atendeu nos 30 dias antes). Toda a base: "
          f"{vendas.get('fechou', 0)} com quem fechou, {vendas.get('assistencias', 0)} assistência(s), "
          f"{vendas.get('conferir', 0)} a conferir (RevendaMais e painel divergem), {vendas.get('sem_dono', 0)} sem dono; "
          f"{len(av.get('nomes_sem_dono') or [])} nome(s) de outro sistema sem dono no mapa")
    print(f"  Últimas {args.semanas} semanas:")
    for v, rot in ordem:
        entrada = av["vendedores"].get(v)
        if entrada:
            linhas = [x for x in entrada["semanas"] if x["inicio"] in semanas]
            fech, assist = sum(x["vendas"]["fechadas"] for x in linhas), sum(x["vendas"]["assistencias"] for x in linhas)
            if fech or assist:
                print(f"  {rot:5} fechou {fech:3d} · assistências {assist:3d}")
    print(f"  time  {sum(x['vendas'] for x in linhas_t)} venda(s), {sum(x['sem_dono'] for x in linhas_t)} sem dono")

    # Réguas sugeridas
    cfg = g._config(ctx["config"])
    print("\nRéguas sugeridas (bronze ≈ mediana das medianas de cada um, prata ≈ p75 típico, ouro ≈ topo; semanas com amostra):")
    for item in ("resposta", "retomada", "atendimento"):
        r = reguas(series[item])
        atual = cfg["faixas"].get(item) or m03.avaliacao.FAIXAS.get(item)
        if r:
            print(f"  {item}: bronze {r[0]:.0%} · prata {r[1]:.0%} · ouro {r[2]:.0%} (hoje {atual}; "
                  f"{len(series[item])} pessoa(s) com 2+ semanas)")
        else:
            print(f"  {item}: bronze — (pouca amostra; hoje {atual})")
    if taxas_time:
        med, p75 = statistics.median(taxas_time), _p75(taxas_time)
        print(f"  Meta do time: partida {round((med + p75) / 2, 2):.0%} (mediana {med:.0%}, p75 {p75:.0%}; "
              f"hoje {cfg['meta_time_base'] + (cfg.get('meta_time_degraus') or [0])[0]:.0%})")
    else:
        print("  Meta do time: partida — (sem semana com leads)")
    dias = {}
    for v, analise in bloco["analise"].items():
        h = Counter()
        for x in analise["semanas"]:
            if x["inicio"] in semanas:
                h.update(x.get("dias_por_esquecidos") or {})
        if sum(h.values()) >= 10:
            dias[rotulos[v]] = h
    sugerida = None
    print("  Tolerância do dia limpo (cada esquecido conta uma vez; dias limpos com tolerância 0, 1, 2):")
    for rot, h in sorted(dias.items(), key=lambda kv: (kv[0][0], int(kv[0][1:]))):
        total = sum(h.values())
        limpos = [h.get("0", 0), h.get("0", 0) + h.get("1", 0), h.get("0", 0) + h.get("1", 0) + h.get("2", 0)]
        print(f"    {rot:5} " + " · ".join(f"tol {k}: {n}/{total}" for k, n in enumerate(limpos)))
    for k in range(3):
        if dias and all((h.get("0", 0) + (h.get("1", 0) if k >= 1 else 0) + (h.get("2", 0) if k >= 2 else 0))
                        >= 0.1 * sum(h.values()) for h in dias.values()):
            sugerida = k
            break
    print(f"    sugerida: {sugerida if sugerida is not None else 2} (hoje {cfg['dia_limpo_tolerancia']}, "
          f"coringa {cfg['coringa_semana']} por semana)")

    # Por que a 1ª resposta vira vazia: contagem por motivo (sem texto de mensagem)
    prontas = g.mensagens_prontas(conversas)
    motivos = Counter()
    for c in conversas:
        if str(c.get("chat_id")).startswith("sf_") and not bloco["instagram_medido"]:
            continue
        viu_cliente = False
        for msg in c.get("mensagens") or []:
            if msg.get("is_lead"):
                viu_cliente = True
                continue
            if not viu_cliente or msg.get("tipo") == "template" or msg.get("status") == "Erro" or not g._autor_real(msg.get("autor")):
                continue
            t = g._dt(msg.get("criado_em"))
            if not t or not semanas or t.date().isoformat() < semanas[0]:
                break
            n = g._normal(msg.get("texto"))
            pronta = g.chave_pronta(msg.get("texto"), c.get("chat_name")) in prontas.get(g.semana_de(t), ())
            if g._eh_midia(msg):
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
