# -*- coding: utf-8 -*-
"""
atualizar.py — roda o pipeline completo e abre o painel.

    1. Coloque a exportação do ChatGuru (relatório de Mensagens, CSV) na pasta raw/
    2. Rode:  python atualizar.py   — em até 10 minutos após exportar (os links de áudio expiram)

Etapas: 00_audios (baixa e transcreve áudios) → 01_preprocessar (junta CSVs e descarta repetidas) → 02_classificar_ia (só conversas
novas/alteradas vão para o Gemini) → 03_analisar_conversas (gera dashboard/data.js).
Se a IA falhar, o painel é gerado mesmo assim com as classificações que já existiam.
"""

import glob
import os
import subprocess
import sys
import webbrowser

BASE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(BASE, "scripts")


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


def rodar(script, *args):
    print(f"\n{'─' * 60}\n▶ {script} {' '.join(args)}\n{'─' * 60}", flush=True)
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args], cwd=SCRIPTS, env=env).returncode == 0


def main():
    novos = glob.glob(os.path.join(BASE, "raw", "*.csv"))
    print(f"{len(novos)} arquivo(s) novo(s) em raw/." + ("" if novos else " Reprocessando só o histórico."))

    tem_chave = chave_gemini()
    # Primeiro de tudo: os links de áudio da exportação expiram 10 min depois de gerada
    if not rodar("00_audios.py", *([] if tem_chave else ["--so-baixar"])):
        print("\n⚠️  Etapa de áudios falhou; seguindo sem as transcrições novas.")

    if not rodar("01_preprocessar.py"):
        sys.exit("\n❌ Pré-processamento falhou; nada foi alterado no painel.")

    ia_ok = False
    if tem_chave:
        ia_ok = rodar("02_classificar_ia.py")
        if not ia_ok:
            print("\n⚠️  Classificação por IA falhou. O painel será gerado com as classificações anteriores;"
                  "\n   rode 'python scripts/02_classificar_ia.py' (ou --retomar) depois para completar.")
    else:
        print("\n⚠️  GEMINI_API_KEY não encontrada: pulando a IA. Conversas novas usarão as regras de palavras-chave.")

    if not rodar("03_analisar_conversas.py"):
        sys.exit("\n❌ Geração do painel falhou.")

    painel = os.path.join(BASE, "dashboard", "index.html")
    print(f"\n✅ Painel atualizado{'' if ia_ok else ' (sem IA nesta rodada)'}: {painel}")
    if "--sem-abrir" not in sys.argv:
        webbrowser.open("file:///" + painel.replace("\\", "/"))


if __name__ == "__main__":
    main()
