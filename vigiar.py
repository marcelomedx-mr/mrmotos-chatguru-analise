# -*- coding: utf-8 -*-
"""
vigiar.py — roda o atualizar.py sozinho quando uma exportação nova cai em raw/.

Os links de áudio da exportação do ChatGuru expiram 10 minutos depois de gerada; com a pasta
vigiada, basta salvar o CSV em raw/ (dá para configurar o navegador para baixar direto nela)
e o processamento começa em ~20 segundos.

    python vigiar.py            # vigia até Ctrl+C
    (o servidor.py já vigia a pasta sozinho; use este só se não estiver usando o servidor)

Estado da última execução em dados/atualizacao_status.json (o painel mostra "dados novos")
e a saída completa em dados/atualizacao.log.
"""

import glob
import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
RAW_DIR = os.path.join(BASE, "raw")
STATUS_PATH = os.path.join(BASE, "dados", "atualizacao_status.json")
LOG_PATH = os.path.join(BASE, "dados", "atualizacao.log")

INTERVALO = 10          # segundos entre verificações da pasta
ESTAVEL_POR = 5         # arquivo precisa ficar do mesmo tamanho por esse tempo (download terminou)

_rodando = threading.Lock()


def assinatura(caminho):
    st = os.stat(caminho)
    return (os.path.basename(caminho), st.st_size, int(st.st_mtime))


def ler_status():
    try:
        with open(STATUS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def gravar_status(**campos):
    status = ler_status()
    status.update(campos)
    os.makedirs(os.path.dirname(STATUS_PATH), exist_ok=True)
    tmp = STATUS_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(status, f, ensure_ascii=False, indent=1)
    os.replace(tmp, STATUS_PATH)


def csvs_prontos():
    """CSVs em raw/ cujo tamanho não mudou nos últimos segundos (download/cópia concluídos)."""
    antes = {}
    for c in glob.glob(os.path.join(RAW_DIR, "*.csv")):
        try:
            antes[c] = os.path.getsize(c)
        except OSError:
            pass
    if not antes:
        return []
    time.sleep(ESTAVEL_POR)
    prontos = []
    for c, tam in antes.items():
        try:
            if os.path.getsize(c) == tam and tam > 0:
                prontos.append(c)
        except OSError:
            pass
    return prontos


def rodar_atualizacao(arquivos, avisar=print):
    """Roda o atualizar.py uma vez (nunca duas ao mesmo tempo). Retorna True se deu certo."""
    if not _rodando.acquire(blocking=False):
        return False
    inicio = time.time()
    nomes = [os.path.basename(a) for a in arquivos]
    try:
        gravar_status(em_andamento=True, iniciado_em=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), arquivos=nomes)
        avisar(f"[vigia] {datetime.now():%H:%M:%S} processando {', '.join(nomes)}...")
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        proc = subprocess.run([sys.executable, os.path.join(BASE, "atualizar.py"), "--sem-abrir"], cwd=BASE, env=env,
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        with open(LOG_PATH, "a", encoding="utf-8") as log:
            log.write(f"\n{'=' * 70}\n{datetime.now():%d/%m/%Y %H:%M:%S} — {', '.join(nomes)} (código {proc.returncode})\n{'=' * 70}\n")
            log.write(proc.stdout + proc.stderr)
        ok = proc.returncode == 0 and not any(os.path.exists(a) for a in arquivos)
        ultima_linha = next((l for l in reversed((proc.stdout + proc.stderr).strip().splitlines()) if l.strip()), "")
        gravar_status(em_andamento=False, concluido_em=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), ok=ok,
                      duracao_s=round(time.time() - inicio), resumo=ultima_linha[:300])
        avisar(f"[vigia] {datetime.now():%H:%M:%S} {'concluído' if ok else 'FALHOU'} em {time.time() - inicio:.0f} s"
               + ("" if ok else f" — veja {LOG_PATH}"))
        return ok
    finally:
        _rodando.release()


def vigiar(parar=None, avisar=print):
    """Laço da vigia. `parar` é um threading.Event opcional (usado pelo servidor)."""
    os.makedirs(RAW_DIR, exist_ok=True)
    falhas = set()     # não insiste num arquivo que já falhou até ele mudar (ex.: CSV de outro relatório)
    avisar(f"[vigia] observando {RAW_DIR} (a cada {INTERVALO} s)")
    while not (parar and parar.is_set()):
        try:
            prontos = [c for c in csvs_prontos() if assinatura(c) not in falhas]
            if prontos:
                sigs = [assinatura(c) for c in prontos]
                if not rodar_atualizacao(prontos, avisar):
                    falhas.update(s for c, s in zip(prontos, sigs) if os.path.exists(c))
        except Exception as e:   # a vigia não pode morrer por um erro pontual
            avisar(f"[vigia] erro: {e}")
        (parar.wait(INTERVALO) if parar else time.sleep(INTERVALO))


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    try:
        vigiar()
    except KeyboardInterrupt:
        print("\n[vigia] parada.")
