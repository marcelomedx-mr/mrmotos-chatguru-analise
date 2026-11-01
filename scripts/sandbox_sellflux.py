# -*- coding: utf-8 -*-
"""
sandbox_sellflux.py — mantém a base do SellFlux do sandbox (spec 010), sem tocar na produção.

    python scripts/sandbox_sellflux.py                    # uma rodada: lê o SellFlux e refaz o painel da base
    python scripts/sandbox_sellflux.py --desde 2026-10-28 # primeira carga a partir dessa data
    python scripts/sandbox_sellflux.py --com-ia           # também classifica com a IA paga (só com o dono pedindo)

A base (sandbox_painel/_base_sellflux/, fora do git e nunca servida por HTTP) é uma cópia do código com raw/,
dados/ e dashboard/ próprios: o leitor (00s_sellflux.py) grava lá e o 01 e o 03 rodam lá dentro. O servidor do
sandbox (servidor_sandbox.py --sellflux) junta as conversas dessa base às da produção, só na resposta do sandbox.
Nada vai para raw/, dados/ ou dashboard/ do projeto. O mapa de vendedores é lido de dados/vendedores_alias.json
do projeto (só leitura). Sem --com-ia, a IA paga não roda (MRMOTOS_SEM_IA=1): as conversas ficam com as regras.

Código de saída: o do leitor (0 nada novo, 10 CSV novo, 11 conversa liberada para a IA, 1 falha), ou 2 se o 01 ou o
03 da base falharem.
"""

import argparse
import glob
import os
import shutil
import subprocess
import sys

PROJETO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE_PADRAO = os.path.join(PROJETO, "sandbox_painel", "_base_sellflux")
LIMITE_S = 15 * 60


def copiar_codigo(base):
    """Código atual do projeto na base (scripts/ e os .py da raiz), sem dados. Refeito a cada rodada."""
    for pasta in ("scripts", "raw", "dados", "dashboard", "csv_processados"):
        os.makedirs(os.path.join(base, pasta), exist_ok=True)
    for origem in glob.glob(os.path.join(PROJETO, "scripts", "*.py")):
        shutil.copy2(origem, os.path.join(base, "scripts"))
    for origem in glob.glob(os.path.join(PROJETO, "*.py")):
        shutil.copy2(origem, base)


def ambiente(com_ia):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    env.pop("MRMOTOS_ARQUIVOS_RAW", None)
    env.pop("MRMOTOS_ESTOQUE_FONTE", None)   # o estoque vem da produção; a base não consulta o Dossiê
    if not com_ia:
        env["MRMOTOS_SEM_IA"] = "1"
    return env


def tem_conversas(base):
    return bool(glob.glob(os.path.join(base, "raw", "*.csv")) or glob.glob(os.path.join(base, "csv_processados", "*.csv")))


def rodar(base=BASE_PADRAO, com_ia=False, desde=None, executar=subprocess.run, avisar=print):
    base = os.path.abspath(base)
    copiar_codigo(base)
    env = ambiente(com_ia)
    leitor = [sys.executable, os.path.join(PROJETO, "scripts", "00s_sellflux.py"), "--base", base,
              "--mapa", os.path.join(PROJETO, "dados", "vendedores_alias.json")] + (["--desde", desde] if desde else [])
    r = executar(leitor, cwd=base, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=LIMITE_S)
    for linha in (r.stdout or "").splitlines():   # o leitor só imprime contagens e avisos, nunca dado de cliente
        if linha.strip() and set(linha.strip()) != {"="} and "FASE 0s" not in linha:
            avisar(linha.strip())
    codigo = r.returncode
    if codigo == 1:
        return codigo
    painel = os.path.join(base, "dashboard", "data.js")
    if not tem_conversas(base) or (codigo not in (10, 11) and os.path.exists(painel)):
        return codigo
    etapas = ["01_preprocessar.py"] + (["02_classificar_ia.py"] if com_ia else []) + ["03_analisar_conversas.py"]
    for script in etapas:
        p = executar([sys.executable, os.path.join(base, "scripts", script)], cwd=os.path.join(base, "scripts"), env=env,
                     capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=LIMITE_S)
        if p.returncode not in (0, 2) or (p.returncode == 2 and script != "02_classificar_ia.py"):
            avisar(f"   ❌ {script} falhou na base do SellFlux (código {p.returncode})")
            return 2
    avisar("   [OK] Painel da base do SellFlux refeito")
    return codigo


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description="Base do SellFlux do sandbox (spec 010)")
    ap.add_argument("--base", default=BASE_PADRAO)
    ap.add_argument("--desde", help="primeira carga a partir desta data (AAAA-MM-DD)")
    ap.add_argument("--com-ia", action="store_true", help="classifica com a IA paga (só com o dono pedindo)")
    args = ap.parse_args()
    return rodar(args.base, args.com_ia, args.desde)


if __name__ == "__main__":
    sys.exit(main())
