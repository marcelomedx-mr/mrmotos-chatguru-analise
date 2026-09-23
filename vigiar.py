# -*- coding: utf-8 -*-
"""
vigiar.py — roda o atualizar.py sozinho quando uma exportação nova cai em raw/.

Os links de áudio da exportação do ChatGuru expiram 10 minutos depois de gerada; com a pasta
vigiada, basta salvar o CSV em raw/ (dá para configurar o navegador para baixar direto nela)
e o processamento começa em ~20 segundos. O ChatGuru exporta as mensagens enviadas e as recebidas em
dois arquivos: a vigia junta os dois num só (scripts/00a_juntar_exportacoes.py) e, se chegar só uma
metade, espera a outra por até 3 minutos, baixando os áudios dela nesse meio tempo.

    python vigiar.py            # vigia até Ctrl+C
    (o servidor.py já vigia a pasta sozinho; use este só se não estiver usando o servidor)

Estado da última execução em dados/atualizacao_status.json (o painel mostra "dados novos")
e a saída completa em dados/atualizacao.log.
"""

import glob
import importlib.util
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
ETAPAS_PATH = os.path.join(BASE, "dados", "atualizacao_etapas.json")   # gravado pelo atualizar.py

INTERVALO = 10          # segundos entre verificações da pasta
ESTAVEL_POR = 5         # arquivo precisa ficar do mesmo tamanho por esse tempo (download terminou)
ESPERA_PAR = 180        # metade da exportação (só enviadas ou só recebidas) espera a outra por até 3 min

_spec = importlib.util.spec_from_file_location("juntar", os.path.join(BASE, "scripts", "00a_juntar_exportacoes.py"))
_juntar = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_juntar)

_rodando = threading.Lock()


def assinatura(caminho):
    """Nome + tamanho + data: identifica a versão do arquivo. None se ele sumiu (já foi processado)."""
    try:
        st = os.stat(caminho)
    except OSError:
        return None
    return (os.path.basename(caminho), st.st_size, int(st.st_mtime))


def ler_json(caminho):
    try:
        with open(caminho, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def ler_status():
    return ler_json(STATUS_PATH)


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


def registrar_log(titulo, proc):
    with open(LOG_PATH, "a", encoding="utf-8") as log:
        log.write(f"\n{'=' * 70}\n{datetime.now():%d/%m/%Y %H:%M:%S} — {titulo} (código {proc.returncode})\n{'=' * 70}\n")
        log.write(proc.stdout + proc.stderr)


def rodar_atualizacao(arquivos, avisar=print, avisos_entrada=None):
    """Roda o atualizar.py uma vez (nunca duas ao mesmo tempo), só com esses arquivos. Retorna True se deu certo.
    avisos_entrada: avisos da vigia (ex.: metade da exportação sem par) que o atualizar.py repassa ao painel."""
    if not _rodando.acquire(blocking=False):
        return False
    inicio = time.time()
    iniciado_em = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    nomes = [os.path.basename(a) for a in arquivos]
    try:
        gravar_status(em_andamento=True, iniciado_em=iniciado_em, arquivos=nomes)
        avisar(f"[vigia] {datetime.now():%H:%M:%S} processando {', '.join(nomes) or 'só o histórico'}...")
        env = dict(os.environ, PYTHONIOENCODING="utf-8", MRMOTOS_ARQUIVOS_RAW=json.dumps(nomes),
                   MRMOTOS_AVISOS_ENTRADA=json.dumps(avisos_entrada or []))
        proc = subprocess.run([sys.executable, os.path.join(BASE, "atualizar.py"), "--sem-abrir"], cwd=BASE, env=env,
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        registrar_log(", ".join(nomes) or "só o histórico (concluindo a rodada anterior)", proc)
        ok = proc.returncode == 0 and not any(os.path.exists(a) for a in arquivos)
        # Última linha útil: da saída normal (avisos de bibliotecas vão para a de erros); se não houver, da de erros
        ultima_linha = next((l for texto in (proc.stdout, proc.stderr) for l in reversed(texto.strip().splitlines()) if l.strip()), "")
        etapas = ler_json(ETAPAS_PATH)
        avisos = etapas.get("avisos", []) if etapas.get("concluido_em", "") >= iniciado_em else []
        gravar_status(em_andamento=False, concluido_em=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), ok=ok,
                      duracao_s=round(time.time() - inicio), resumo=ultima_linha[:300], avisos=avisos)
        avisar(f"[vigia] {datetime.now():%H:%M:%S} {'concluído' if ok else 'FALHOU'} em {time.time() - inicio:.0f} s"
               + ("" if ok else f" — veja {LOG_PATH}") + (f" — avisos: {'; '.join(avisos)}" if avisos else ""))
        return ok
    finally:
        _rodando.release()


def capturar_audios(arquivos, avisar=print, motivo="atualização em andamento"):
    """Exportação que ainda não pode ser processada (atualização em andamento, ou esperando a outra
    metade): os links de áudio vencem em 10 min, então os áudios são baixados já."""
    nomes = [os.path.basename(a) for a in arquivos]
    avisar(f"[vigia] {datetime.now():%H:%M:%S} {motivo}: baixando já os áudios de {', '.join(nomes)}")
    env = dict(os.environ, PYTHONIOENCODING="utf-8", MRMOTOS_ARQUIVOS_RAW=json.dumps(nomes))
    proc = subprocess.run([sys.executable, os.path.join(BASE, "scripts", "00_audios.py"), "--so-baixar"],
                          cwd=os.path.join(BASE, "scripts"), env=env,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    registrar_log("áudios de " + ", ".join(nomes), proc)


def vigiar(parar=None, avisar=print):
    """Laço da vigia. `parar` é um threading.Event opcional (usado pelo servidor).

    A atualização roda numa thread à parte: assim a vigia continua olhando a pasta e, se outra
    exportação chegar no meio (a IA em lote pode demorar), baixa os áudios dela antes de vencerem.
    """
    os.makedirs(RAW_DIR, exist_ok=True)
    anterior = ler_status()
    if anterior.get("em_andamento"):   # servidor foi fechado no meio de uma atualização
        gravar_status(em_andamento=False, concluido_em=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), ok=False,
                      resumo="Atualização interrompida (servidor fechado no meio).", avisos=[])
    falhas = set()       # não insiste num arquivo que já falhou até ele mudar (ex.: CSV de outro relatório)
    capturados = set()   # arquivos cujos áudios já foram baixados durante outra atualização
    atual = {"thread": None, "arquivos": []}
    avisar(f"[vigia] observando {RAW_DIR} (a cada {INTERVALO} s)")

    # A última rodada não terminou (fechado no meio, Ctrl+C, queda): os CSVs dela já podem estar em
    # csv_processados/, então roda de novo só com o histórico para concluir IA e painel
    if anterior.get("em_andamento") or anterior.get("ok") is False:
        avisar(f"[vigia] {datetime.now():%H:%M:%S} a última atualização não terminou; concluindo com o histórico...")
        atual["thread"] = threading.Thread(target=rodar_atualizacao, args=([], avisar), daemon=True)
        atual["thread"].start()
    while not (parar and parar.is_set()):
        try:
            em_curso = atual["thread"] is not None and atual["thread"].is_alive()
            # Os arquivos da rodada em curso ficam de fora: o pipeline está lendo e movendo eles
            prontos = [c for c in csvs_prontos() if assinatura(c) and assinatura(c) not in falhas
                       and not (em_curso and c in atual["arquivos"])]
            # Enviadas + recebidas viram um arquivo só; metade sem par espera a outra
            prontos, aguardando, avisos_par = _juntar.juntar(prontos, espera_par_s=ESPERA_PAR, avisar=avisar)
            esperando = [c for c in aguardando if assinatura(c) not in capturados]
            if esperando:
                capturados.update(assinatura(c) for c in esperando)
                capturar_audios(esperando, avisar, motivo=f"esperando o arquivo par (até {ESPERA_PAR // 60} min)")
            if em_curso:
                novos = [c for c in prontos if assinatura(c) not in capturados]
                if novos:
                    capturados.update(assinatura(c) for c in novos)
                    capturar_audios(novos, avisar)
            elif prontos:
                sigs = {c: assinatura(c) for c in prontos}

                def trabalho(arquivos=prontos, sigs=sigs, avisos=avisos_par):
                    if not rodar_atualizacao(arquivos, avisar, avisos):
                        falhas.update(s for c, s in sigs.items() if os.path.exists(c))

                atual["arquivos"] = prontos
                atual["thread"] = threading.Thread(target=trabalho, daemon=True)
                atual["thread"].start()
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
