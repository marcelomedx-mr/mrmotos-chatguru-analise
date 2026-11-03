# -*- coding: utf-8 -*-
"""migrar_painel_banco.py — leva para dados/painel.db o que a equipe digita e o que a rodada produz (spec 016, item 7).

    python scripts/migrar_painel_banco.py                       # 7a: importa (só o que mudou) e compara
    python scripts/migrar_painel_banco.py --comparar            # 7a: só compara banco × arquivos
    python scripts/migrar_painel_banco.py --rodada              # 7b: importa as saídas da rodada e compara
    python scripts/migrar_painel_banco.py --rodada --comparar   # 7b: só compara
    ... --rodada --comparar --gravar                            # e grava o resultado para a tela de Saúde (a vigia)

Não muda nenhum arquivo JSON e não liga nada sozinho: quem decide ler e gravar no banco são as chaves
MRMOTOS_PAINEL_BANCO (7a) e MRMOTOS_PAINEL_RODADA (7b), com os valores duplo / banco. Pode rodar de novo quantas
vezes quiser (grava só o que mudou). Nunca imprime conteúdo: só o nome de cada coleção e números.
"""

import argparse
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
import armazem  # noqa: E402


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--comparar", action="store_true", help="só compara, sem gravar no banco")
    ap.add_argument("--rodada", action="store_true", help="etapa 7b: as saídas da rodada")
    ap.add_argument("--gravar", action="store_true", help="grava a comparação da 7b para a tela de Saúde")
    ap.add_argument("--dados", default=os.path.join(BASE, "dados"), help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if args.rodada:
        if not args.comparar:
            for nome, n in armazem.importar_rodada(args.dados).items():
                print(f"importado  {nome}: {n}")
        r = (armazem.comparar_rodada_e_gravar if args.gravar else armazem.comparar_rodada)(args.dados)
        chave = armazem.VAR_RODADA
    else:
        if not args.comparar:
            for nome, n in armazem.importar(args.dados).items():
                print(f"importado  {nome}: {n}")
        r = armazem.comparar(args.dados)
        chave = armazem.VAR_MODO
    for nome, c in r["colecoes"].items():
        print(f"comparado  {nome}: arquivo {c['arquivo']}, banco {c['banco']}, diferem {c['diferem']}")
    print(f"chave {chave}: {r['modo']}; diferenças: {r['diferencas']}" + (f" ({r['erro']})" if r.get("erro") else ""))
    return 0 if r["diferencas"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
