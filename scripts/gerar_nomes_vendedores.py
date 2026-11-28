# -*- coding: utf-8 -*-
"""Mapa de nomes dos vendedores entre sistemas: dados/vendedores_nomes.json (spec 018, seção 3.3).

    python scripts/gerar_nomes_vendedores.py              # só mostra o mapa proposto e quem ficou sem dono (não grava)
    python scripts/gerar_nomes_vendedores.py --confirmar  # grava (escrita atômica); o que o gerente já escreveu fica

O nome canônico é o do painel: o autor das mensagens do ChatGuru e o `vendedor` dos logins (dados/painel_usuarios.json).
Os nomes do RevendaMais (dados/vendas_rm.json), das conversas do Instagram e do mapa do SellFlux
(dados/vendedores_alias.json) e o vendedor das vendas confirmadas no painel (dados/vendas.json) são casados por palavra de
4 letras ou mais, sem cargo (avaliacao.propor_mapa). Casamento ambíguo fica de fora e é listado para o gerente escrever à
mão no arquivo; nome sem par (quem só vende no salão) ganha a venda com o próprio nome. Só lê nomes de vendedor."""

import argparse
import os
import sys

BASE_PADRAO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_PADRAO)

import armazem  # noqa: E402
import avaliacao  # noqa: E402

ARQUIVO = "vendedores_nomes.json"


def _ler(base, nome, padrao):
    """Leitura simples do arquivo (sem o banco do armazém): o script não grava nada fora do mapa."""
    try:
        dados = armazem.ler_arquivo(os.path.join(base, "dados", nome), padrao)
    except (OSError, ValueError):
        return padrao
    return dados if isinstance(dados, type(padrao)) else padrao


def coletar(base):
    """Nomes do painel e dos outros sistemas: {"painel", "externos", "alias", "atual", "vendas_rm"}."""
    conversas = (_ler(base, "conversas_processadas.json", {}).get("conversas") or [])
    painel, do_instagram = set(), set()
    for c in conversas:
        instagram = str(c.get("chat_id") or "").startswith("sf_")
        for m in c.get("mensagens") or []:
            autor = m.get("autor")
            if m.get("is_lead") or m.get("tipo") == "template" or m.get("status") == "Erro" or not autor:
                continue
            if autor in avaliacao.SEM_PESSOA:
                continue
            (do_instagram if instagram else painel).add(autor)
    usuarios = _ler(base, "painel_usuarios.json", {})
    painel |= {u["vendedor"] for u in usuarios.values() if isinstance(u, dict) and isinstance(u.get("vendedor"), str)
               and u["vendedor"].strip()}
    vendas_rm = [v for v in _ler(base, "vendas_rm.json", {}).get("vendas") or [] if isinstance(v, dict)]
    vendas = _ler(base, "vendas.json", {})
    externos = {
        "revendamais": sorted({v["vendedor"] for v in vendas_rm if isinstance(v.get("vendedor"), str)}),
        "sellflux": sorted(do_instagram - painel),
        "outros": sorted({v["vendedor"] for v in vendas.values() if isinstance(v, dict) and v.get("status") == "confirmada"
                          and isinstance(v.get("vendedor"), str) and v["vendedor"] not in painel}),
    }
    return {"conversas": len(conversas), "painel": sorted(painel), "externos": externos,
            "alias": _ler(base, "vendedores_alias.json", {}), "atual": _ler(base, ARQUIVO, {}), "vendas_rm": vendas_rm}


def cobertura_das_vendas(vendas_rm, indice):
    """Quantas vendas do RevendaMais têm dono com o mapa: {"vendas", "com_dono", "sem_par", "ambiguo", "sem_vendedor"}."""
    r = {"vendas": len(vendas_rm), "com_dono": 0, "sem_par": 0, "ambiguo": 0, "sem_vendedor": 0}
    for v in vendas_rm:
        _, como = avaliacao.nome_canonico(v.get("vendedor"), indice)
        if como in ("painel", "mapa", "token"):
            r["com_dono"] += 1
        elif como in ("sem_par", "ambiguo"):
            r[como] += 1
        else:
            r["sem_vendedor"] += 1
    return r


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description="Gera dados/vendedores_nomes.json (mapa de nomes dos vendedores)")
    ap.add_argument("--base", default=BASE_PADRAO, help="pasta com dados/ (padrão: a do projeto)")
    ap.add_argument("--confirmar", action="store_true", help="grava o arquivo (sem isto, só mostra)")
    args = ap.parse_args(argv)

    dados = coletar(args.base)
    if not dados["conversas"] or not dados["painel"]:
        print("Sem conversas processadas com vendedor: nada a fazer.")
        return 2
    proposta = avaliacao.propor_mapa(dados["painel"], dados["externos"], alias=dados["alias"], mapa_atual=dados["atual"])
    indice = avaliacao.indice_de_nomes(dados["painel"], proposta["mapa"])

    print(f"Pessoas no painel: {len(proposta['mapa']['pessoas'])}")
    for nome, fontes in proposta["mapa"]["pessoas"].items():
        apelidos = "; ".join(f"{f}: {', '.join(lista)}" for f, lista in fontes.items() if lista)
        print(f"  {nome}" + (f"  ←  {apelidos}" if apelidos else ""))
    for fonte, c in proposta["cobertura"].items():
        print(f"Nomes vindos de {fonte}: {c['nomes']}, com dono no painel: {c['com_dono']}")
    if proposta["ambiguos"]:
        print("Nome ambíguo (casa com mais de uma pessoa; a venda fica só com o time até o gerente escrever no mapa):")
        for nome, candidatos in proposta["ambiguos"].items():
            print(f"  {nome}  →  {' | '.join(candidatos)}")
    for fonte, nomes in proposta["sem_par"].items():
        print(f"Sem par no painel ({fonte}; ganha a venda com o próprio nome): {', '.join(nomes)}")
    cob = cobertura_das_vendas(dados["vendas_rm"], indice)
    print(f"vendas do RevendaMais: {cob['vendas']}, com dono no painel: {cob['com_dono']}, sem par (salão): {cob['sem_par']},"
          f" ambíguas: {cob['ambiguo']}, sem vendedor: {cob['sem_vendedor']}")

    caminho = os.path.join(args.base, "dados", ARQUIVO)
    if not args.confirmar:
        print(f"Nada gravado. Confira e rode de novo com --confirmar para gravar {caminho}.")
        return 0
    armazem.gravar_arquivo(caminho, proposta["mapa"])   # grava ao lado e troca de uma vez (os.replace)
    print(f"[OK] Mapa gravado em {caminho}. O gerente pode editar o arquivo; rodar de novo mantém o que ele escreveu.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
