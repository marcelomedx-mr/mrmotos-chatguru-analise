# -*- coding: utf-8 -*-
"""migrar_painel_banco.py — leva para dados/painel.db o que a equipe digita (spec 016, item 7, etapa 7a).

    python scripts/migrar_painel_banco.py              # importa (só o que mudou) e compara; mostra só contagens
    python scripts/migrar_painel_banco.py --comparar   # só compara banco × arquivos, sem gravar no banco

Não muda nenhum arquivo JSON e não liga nada sozinho: quem decide ler e gravar no banco é a chave
MRMOTOS_PAINEL_BANCO (duplo / banco). Pode rodar de novo quantas vezes quiser (grava só o que mudou).
Nunca imprime conteúdo: só o nome de cada coleção e números.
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
    ap.add_argument("--dados", default=os.path.join(BASE, "dados"), help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if not args.comparar:
        for nome, n in armazem.importar(args.dados).items():
            print(f"importado  {nome}: {n}")
    r = armazem.comparar(args.dados)
    for nome, c in r["colecoes"].items():
        print(f"comparado  {nome}: arquivo {c['arquivo']}, banco {c['banco']}, diferem {c['diferem']}")
    print(f"chave MRMOTOS_PAINEL_BANCO: {r['modo']}; diferenças: {r['diferencas']}")
    return 0 if r["diferencas"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
