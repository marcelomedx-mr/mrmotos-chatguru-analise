# -*- coding: utf-8 -*-
"""
backup.py — cópia criptografada (7-Zip, AES-256) do que não dá para recriar.

    python backup.py              # faz o backup agora
    python backup.py --se-vencido # só se o último tiver mais de 7 dias (o atualizar.py usa este)
    python backup.py --listar     # mostra os backups existentes

O que entra: exportações do ChatGuru (csv_processados/), classificações da IA e transcrições
(foram pagas), áudios (os links expiram: não dá para baixar de novo), retomados do time,
logins do painel, estoque e seu histórico, retomadas registradas, vendas confirmadas e a auditoria
das mudanças. O que o pipeline recria sozinho (conversas_processadas.json,
analise_completa.json, dashboard/data.js) fica de fora.

Configuração (variáveis de ambiente do usuário, via setx):
    MRMOTOS_BACKUP_SENHA    senha do arquivo — OBRIGATÓRIA. Sem ela o backup não abre: guarde num cofre de senhas.
    MRMOTOS_BACKUP_DESTINO  pasta de destino (padrão: E:\\Backups MR Motos ChatGuru, o disco "MED - Backup")

Para restaurar: abra o .7z com o 7-Zip, digite a senha e extraia na pasta do projeto.
"""

import argparse
import glob
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
DESTINO_PADRAO = r"E:\Backups MR Motos ChatGuru"
MANTER = 8                      # quantos backups antigos guardar
INTERVALO = timedelta(days=7)   # para --se-vencido
PREFIXO = "mrmotos_chatguru_"

# Caminhos relativos à pasta do projeto
INCLUIR = [
    "csv_processados",
    os.path.join("dados", "classificacao_ia.json"),
    os.path.join("dados", "transcricoes.json"),
    os.path.join("dados", "audios"),
    os.path.join("dados", "retomados.json"),
    os.path.join("dados", "retomadas.json"),
    os.path.join("dados", "vendas.json"),
    os.path.join("dados", "painel_usuarios.json"),
    os.path.join("dados", "estoque.json"),
    os.path.join("dados", "estoque_historico.json"),   # dias em estoque e preços: não dá para reconstruir
    os.path.join("dados", "registros_log.jsonl"),       # auditoria de vendas, retomadas e metas
    os.path.join("dados", "metas.json"),
    os.path.join("dados", "vendedores_inativos.json"),
]


def var_usuario(nome):
    """setx grava no registro do usuário; terminais abertos antes não enxergam a variável."""
    if os.environ.get(nome):
        return os.environ[nome]
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                return winreg.QueryValueEx(k, nome)[0]
        except OSError:
            pass
    return None


def achar_7zip():
    for c in (shutil.which("7z"), r"C:\Program Files\7-Zip\7z.exe", r"C:\Program Files (x86)\7-Zip\7z.exe"):
        if c and os.path.exists(c):
            return c
    return None


def listar(destino):
    return sorted(glob.glob(os.path.join(destino, PREFIXO + "*.7z")))


def fazer_backup(destino, senha, sete_zip):
    itens = [p for p in INCLUIR if os.path.exists(os.path.join(BASE, p))]
    if not itens:
        sys.exit("Nada para copiar.")
    os.makedirs(destino, exist_ok=True)
    nome = os.path.join(destino, f"{PREFIXO}{datetime.now():%Y-%m-%d_%H%M}.7z")
    temporario = nome + ".parcial"

    # A lista de arquivos vai por arquivo (não pela linha de comando) e a senha por -p;
    # -mhe=on criptografa também os nomes dos arquivos
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as lista:
        lista.write("\n".join(itens))
    try:
        r = subprocess.run([sete_zip, "a", "-t7z", "-mx=5", "-mhe=on", f"-p{senha}", temporario, f"@{lista.name}"],
                           cwd=BASE, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            if os.path.exists(temporario):
                os.remove(temporario)
            sys.exit(f"❌ 7-Zip falhou (código {r.returncode}):\n{(r.stderr or r.stdout)[-800:]}")
        # Confere se o arquivo abre com a senha antes de considerar o backup feito
        t = subprocess.run([sete_zip, "t", f"-p{senha}", temporario], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if t.returncode != 0:
            os.remove(temporario)
            sys.exit("❌ O arquivo criado não passou no teste de integridade; nada foi substituído.")
        os.replace(temporario, nome)
    finally:
        os.remove(lista.name)

    print(f"✅ Backup criado e conferido: {nome} ({os.path.getsize(nome) / 1e6:.0f} MB)")
    print(f"   Conteúdo: {', '.join(itens)}")
    antigos = listar(destino)[:-MANTER]
    for a in antigos:
        os.remove(a)
    if antigos:
        print(f"   {len(antigos)} backup(s) antigo(s) removido(s); mantidos os {MANTER} mais recentes.")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description="Backup criptografado dos dados do painel")
    ap.add_argument("--se-vencido", action="store_true", help="só faz se o último backup tiver mais de 7 dias")
    ap.add_argument("--listar", action="store_true")
    ap.add_argument("--destino")
    args = ap.parse_args()

    destino = args.destino or var_usuario("MRMOTOS_BACKUP_DESTINO") or DESTINO_PADRAO
    if args.listar:
        for b in listar(destino):
            print(f"{os.path.basename(b)}  {os.path.getsize(b) / 1e6:.0f} MB")
        return

    # Códigos de saída que o atualizar.py mostra como aviso: 2 = falta a senha, 3 = disco ausente
    if not os.path.isdir(os.path.splitdrive(destino)[0] + os.sep):
        print(f"⚠️  Destino indisponível ({destino}). O disco de backup está conectado?")
        sys.exit(3)
    if args.se_vencido:
        existentes = listar(destino)
        if existentes and datetime.now() - datetime.fromtimestamp(os.path.getmtime(existentes[-1])) < INTERVALO:
            print(f"Backup em dia (último: {os.path.basename(existentes[-1])}).")
            return

    senha = var_usuario("MRMOTOS_BACKUP_SENHA")
    if not senha:
        print("⚠️  Defina a senha do backup antes (uma vez), num terminal:\n"
              '       setx MRMOTOS_BACKUP_SENHA "uma-senha-forte"\n'
              "   Guarde essa senha num cofre de senhas: sem ela o backup não abre.")
        sys.exit(2)
    sete_zip = achar_7zip()
    if not sete_zip:
        sys.exit("⚠️  7-Zip não encontrado. Instale em https://www.7-zip.org")
    fazer_backup(destino, senha, sete_zip)


if __name__ == "__main__":
    main()
