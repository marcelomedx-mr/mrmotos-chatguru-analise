# -*- coding: utf-8 -*-
"""
atualizar.py — roda o pipeline completo e abre o painel.

    1. Coloque a exportação do ChatGuru (relatório de Mensagens, CSV) na pasta raw/
    2. Rode:  python atualizar.py   — em até 10 minutos após exportar (os links de áudio expiram)

Etapas: 00a_juntar_exportacoes (enviadas + recebidas num arquivo só) → 00_audios (baixa e transcreve áudios) → 00b_estoque (estoque do site) → 01_preprocessar (junta CSVs e descarta repetidas) → 02_classificar_ia (só conversas
novas/alteradas vão para o Gemini) → 03_analisar_conversas (gera dashboard/data.js) → backup semanal.
Se a IA falhar, o painel é gerado mesmo assim com as classificações que já existiam.

Cada rodada trabalha só com os CSVs que estavam em raw/ quando ela começou (ou os que a vigia
passar em MRMOTOS_ARQUIVOS_RAW): o que chegar no meio fica para a rodada seguinte.
O resultado de cada etapa fica em dados/atualizacao_etapas.json (o painel mostra os avisos).
"""

import glob
import json
import os
import subprocess
import sys
import webbrowser
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(BASE, "scripts")
ETAPAS_PATH = os.path.join(BASE, "dados", "atualizacao_etapas.json")


def chave_gemini():
    """O setx grava a chave no registro do usuário, mas terminais abertos antes não a enxergam."""
    if os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"):
        return True
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                os.environ["GEMINI_API_KEY"] = winreg.QueryValueEx(k, "GEMINI_API_KEY")[0]
                return True
        except OSError:
            pass
    return False


def rodar(caminho, *args):
    """Roda um script e devolve o código de saída."""
    print(f"\n{'─' * 60}\n▶ {os.path.basename(caminho)} {' '.join(args)}\n{'─' * 60}", flush=True)
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    # Saída passada explicitamente: sem janela (pythonw, tarefa do Windows) a etapa não herdaria nenhuma
    # e cairia no primeiro print, sem deixar rastro no log
    return subprocess.run([sys.executable, caminho, *args], cwd=os.path.dirname(caminho), env=env,
                          stdout=sys.stdout, stderr=sys.stderr).returncode


def gravar_etapas(etapas, avisos):
    os.makedirs(os.path.dirname(ETAPAS_PATH), exist_ok=True)
    tmp = ETAPAS_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"concluido_em": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), "etapas": etapas, "avisos": avisos},
                  f, ensure_ascii=False, indent=1)
    os.replace(tmp, ETAPAS_PATH)


def main():
    try:   # saída redirecionada para arquivo (agendador, vigia) no Windows usaria cp1252 e quebraria nos símbolos
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    etapas, avisos = {}, []
    # Lista fixa da rodada. A vigia passa a sua (já com enviadas + recebidas juntadas e os avisos dela);
    # rodando à mão, junta os pares agora e usa o que está em raw/ depois disso
    if os.environ.get("MRMOTOS_ARQUIVOS_RAW"):
        etapas["juntar"] = "pela vigia"
        avisos += json.loads(os.environ.get("MRMOTOS_AVISOS_ENTRADA") or "[]")
    else:
        r = rodar(os.path.join(SCRIPTS, "00a_juntar_exportacoes.py"))
        if r == 0:
            etapas["juntar"] = "ok"
        elif r == 2:
            etapas["juntar"] = "aviso"
            avisos.append("exportação sem o arquivo par (enviadas/recebidas): processada sozinha")
        else:
            # Os dois arquivos seguem separados: o 01_preprocessar ordena cada conversa pela hora mesmo assim
            etapas["juntar"] = "falhou"
            avisos.append("não foi possível juntar enviadas + recebidas (arquivos processados separados)")
        os.environ["MRMOTOS_ARQUIVOS_RAW"] = json.dumps([os.path.basename(p) for p in glob.glob(os.path.join(BASE, "raw", "*.csv"))])
    novos = json.loads(os.environ["MRMOTOS_ARQUIVOS_RAW"])
    print(f"{len(novos)} arquivo(s) novo(s) em raw/." + ("" if novos else " Reprocessando só o histórico."))

    tem_chave = chave_gemini()

    # Primeiro de tudo: os links de áudio da exportação expiram 10 min depois de gerada
    r = rodar(os.path.join(SCRIPTS, "00_audios.py"), *([] if tem_chave else ["--so-baixar"]))
    if r == 0:
        etapas["audios"] = "ok" if tem_chave else "só download"
    elif r == 2:
        etapas["audios"] = "aviso"
        avisos.append("parte dos áudios não foi baixada (links vencidos)")
    else:
        etapas["audios"] = "falhou"
        avisos.append("etapa de áudios falhou")
        print("\n⚠️  Etapa de áudios falhou; seguindo sem as transcrições novas.")

    # Estoque do site: independente das conversas; se falhar, o painel usa o último lido
    if rodar(os.path.join(SCRIPTS, "00b_estoque.py")) == 0:
        etapas["estoque"] = "ok"
    else:
        etapas["estoque"] = "falhou"
        avisos.append("estoque do site não foi lido (usando o último)")
        print("\n⚠️  Leitura do estoque falhou; seguindo com o último estoque salvo.")

    if rodar(os.path.join(SCRIPTS, "01_preprocessar.py")) != 0:
        etapas["preprocessar"] = "falhou"
        gravar_etapas(etapas, avisos + ["pré-processamento falhou: painel não foi atualizado"])
        sys.exit("\n❌ Pré-processamento falhou; nada foi alterado no painel.")
    etapas["preprocessar"] = "ok"

    ia_ok = False
    if tem_chave:
        ia_ok = rodar(os.path.join(SCRIPTS, "02_classificar_ia.py")) == 0
        etapas["ia"] = "ok" if ia_ok else "falhou"
        if not ia_ok:
            avisos.append("classificação por IA falhou (conversas novas sem IA)")
            print("\n⚠️  Classificação por IA falhou. O painel será gerado com as classificações anteriores;"
                  "\n   rode 'python scripts/02_classificar_ia.py' (ou --retomar) depois para completar.")
    else:
        etapas["ia"] = "pulada"
        avisos.append("sem chave do Gemini: IA não rodou")
        print("\n⚠️  GEMINI_API_KEY não encontrada: pulando a IA. Conversas novas usarão as regras de palavras-chave.")

    if rodar(os.path.join(SCRIPTS, "03_analisar_conversas.py")) != 0:
        etapas["painel"] = "falhou"
        gravar_etapas(etapas, avisos + ["geração do painel falhou"])
        sys.exit("\n❌ Geração do painel falhou.")
    etapas["painel"] = "ok"

    # Backup semanal criptografado (só roda se o último tiver mais de 7 dias); falha aqui não afeta o painel
    r = rodar(os.path.join(BASE, "backup.py"), "--se-vencido")
    etapas["backup"] = {0: "ok", 2: "sem senha", 3: "disco ausente"}.get(r, "falhou")
    if r != 0:
        avisos.append({2: "backup: defina a senha (MRMOTOS_BACKUP_SENHA)",
                       3: "backup: disco de backup não conectado"}.get(r, "backup falhou"))
        print("⚠️  Backup não foi feito nesta rodada (veja a mensagem acima).")

    gravar_etapas(etapas, avisos)
    painel = os.path.join(BASE, "dashboard", "index.html")
    print(f"\n✅ Painel atualizado: {painel}" + (f"\n   Avisos: {'; '.join(avisos)}" if avisos else ""))
    if "--sem-abrir" not in sys.argv:
        webbrowser.open("file:///" + painel.replace("\\", "/"))


if __name__ == "__main__":
    main()
