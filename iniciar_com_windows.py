# -*- coding: utf-8 -*-
"""
iniciar_com_windows.py — faz o servidor do painel (com a vigia da pasta raw/) subir sozinho
quando você entra no Windows, sem janela aberta.

    python iniciar_com_windows.py            # cria (ou atualiza) a tarefa e já inicia o servidor
    python iniciar_com_windows.py --status   # mostra se está rodando
    python iniciar_com_windows.py --parar    # para agora (volta no próximo login)
    python iniciar_com_windows.py --remover  # desfaz: o servidor não sobe mais sozinho

Cria a tarefa agendada "MR Motos - Painel" no Agendador de Tarefas do Windows, para o seu usuário,
sem privilégio de administrador. Ela roda `pythonw servidor.py --log`: a saída vai para
dados/servidor.log. Se o Windows reiniciar e ninguém entrar na conta, o servidor não sobe.
"""

import argparse
import json
import os
import socket
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
TAREFA = "MR Motos - Painel"
PORTA = 8080


def porta_ocupada():
    """Já tem um servidor rodando (por exemplo, aberto à mão num terminal)?"""
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", PORTA)) == 0


def powershell(comando):
    """-Command não depende da política de execução de scripts (.ps1) do Windows."""
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", comando],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def pythonw():
    caminho = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(caminho):
        sys.exit(f"pythonw.exe não encontrado ao lado de {sys.executable}.")
    return caminho


def aspas(texto):
    return texto.replace("'", "''")   # dentro de '...' no PowerShell


def instalar():
    servidor = os.path.join(BASE, "servidor.py")
    r = powershell(f"""
        $usuario = "$env:USERDOMAIN\\$env:USERNAME"
        $acao = New-ScheduledTaskAction -Execute '{aspas(pythonw())}' -Argument '"{aspas(servidor)}" --log' -WorkingDirectory '{aspas(BASE)}'
        $gatilho = New-ScheduledTaskTrigger -AtLogOn -User $usuario
        $config = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
            -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
        $quem = New-ScheduledTaskPrincipal -UserId $usuario -LogonType Interactive -RunLevel Limited
        Register-ScheduledTask -TaskName '{TAREFA}' -Action $acao -Trigger $gatilho -Settings $config -Principal $quem `
            -Description 'Painel MR Motos (servidor.py) e vigia da pasta raw/' -Force | Out-Null
    """)
    if r.returncode != 0:
        sys.exit(f"Não foi possível criar a tarefa:\n{(r.stderr or r.stdout).strip()[-1500:]}")
    print(f"✅ Tarefa \"{TAREFA}\" criada: o servidor sobe sozinho sempre que você entrar no Windows.")
    if porta_ocupada():
        # Duas cópias disputariam a porta e a pasta raw/: a tarefa só começa quando a outra fechar
        print(f"⚠️  Já há um servidor na porta {PORTA} (provavelmente aberto num terminal). Feche-o (Ctrl+C na janela)")
        print("   e rode de novo:  python iniciar_com_windows.py")
        return
    iniciar = powershell(f"Start-ScheduledTask -TaskName '{TAREFA}'")
    if iniciar.returncode != 0:
        sys.exit(f"Tarefa criada, mas não iniciou: {iniciar.stderr.strip()}")
    print("   Iniciado agora, sem janela. Saída em dados/servidor.log. Para parar: python iniciar_com_windows.py --parar")


def status():
    # Só valores crus do PowerShell (a saída dele não é UTF-8); o texto é montado aqui
    r = powershell(f"""
        $t = Get-ScheduledTask -TaskName '{TAREFA}' -ErrorAction SilentlyContinue
        if ($t) {{
            $i = Get-ScheduledTaskInfo -TaskName '{TAREFA}'
            "$($t.State)|$($i.LastRunTime.ToString('dd/MM/yyyy HH:mm'))|$($i.LastTaskResult)"
        }}
    """)
    if not r.stdout.strip():
        print(f"Tarefa \"{TAREFA}\": não instalada (rode: python iniciar_com_windows.py)")
        return
    estado, quando, resultado = r.stdout.strip().split("|")
    estados = {"Running": "rodando", "Ready": "parada (sobe no próximo login)", "Disabled": "desativada"}
    resultados = {"0": "terminou sem erro", "267009": "rodando", "267011": "ainda não rodou", "267014": "parada à mão"}
    print(f"Tarefa \"{TAREFA}\": {estados.get(estado, estado)}"
          + ("" if resultado == "267011" else f" | última vez: {quando} ({resultados.get(resultado, f'código {resultado}')})")
          + (f" | porta {PORTA} em uso" if porta_ocupada() else f" | porta {PORTA} livre"))


def parar():
    try:
        with open(os.path.join(BASE, "dados", "atualizacao_status.json"), encoding="utf-8") as f:
            if json.load(f).get("em_andamento"):
                print("⚠️  Havia uma atualização em andamento: ela será concluída sozinha quando o servidor voltar.")
    except (OSError, ValueError):
        pass
    r = powershell(f"Stop-ScheduledTask -TaskName '{TAREFA}'")
    print("Servidor parado." if r.returncode == 0 else f"Não foi possível parar: {r.stderr.strip()}")


def remover():
    r = powershell(f"Stop-ScheduledTask -TaskName '{TAREFA}' -ErrorAction SilentlyContinue; "
                   f"Unregister-ScheduledTask -TaskName '{TAREFA}' -Confirm:$false")
    print("Tarefa removida: o servidor não sobe mais sozinho." if r.returncode == 0 else f"Não foi possível remover: {r.stderr.strip()}")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    if sys.platform != "win32":
        sys.exit("Só para Windows.")
    ap = argparse.ArgumentParser(description="Servidor do painel iniciando com o Windows")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--status", action="store_true")
    g.add_argument("--parar", action="store_true")
    g.add_argument("--remover", action="store_true")
    args = ap.parse_args()
    if args.status:
        status()
    elif args.parar:
        parar()
    elif args.remover:
        remover()
    else:
        instalar()


if __name__ == "__main__":
    main()
