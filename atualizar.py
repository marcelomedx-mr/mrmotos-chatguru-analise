# -*- coding: utf-8 -*-
"""
atualizar.py — roda o pipeline completo e abre o painel.

    1. Coloque a exportação do ChatGuru (relatório de Mensagens, CSV) na pasta raw/
    2. Rode:  python atualizar.py   — em até 10 minutos após exportar (os links de áudio expiram)

Etapas: 00a_juntar_exportacoes (enviadas + recebidas num arquivo só) → 00_audios (baixa e transcreve áudios) → 00b_estoque (estoque do site) → 00c_dossie (retrato do estoque no Dossiê: site + RevendaMais) → 00d_vendas_rm (vendas do RevendaMais lidas do Gmail) → 01_preprocessar (junta CSVs e descarta repetidas) → 02_classificar_ia (só conversas
novas/alteradas vão para o Gemini) → 03_analisar_conversas (gera dashboard/data.js) → cadencia_retomada (cartão
"Quando retomar") → backup semanal.
Se a IA falhar, o painel é gerado mesmo assim com as classificações que já existiam.

Cada rodada trabalha só com os CSVs que estavam em raw/ quando ela começou (ou os que a vigia
passar em MRMOTOS_ARQUIVOS_RAW): o que chegar no meio fica para a rodada seguinte.
O resultado de cada etapa fica em dados/atualizacao_etapas.json (o painel mostra os avisos).

Só uma atualização roda por vez, mesmo em processos diferentes (servidor + terminal): a segunda
avisa e sai com o código OCUPADO, sem mexer em nada.

    python atualizar.py --so-estoque   # só confere o site e regenera o painel (a vigia chama sozinha,
                                        # 1x por dia a partir das 7h, mesmo sem exportação nova)
    python atualizar.py --so-conversas # só as conversas (áudios → 01 → 02 → 03), sem estoque, Dossiê, Gmail,
                                        # cadência e backup: a rodada leve das leituras do SellFlux (spec 010)
"""

import glob
import json
import os
import re
import subprocess
import sys
import webbrowser
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(BASE, "scripts")
ETAPAS_PATH = os.path.join(BASE, "dados", "atualizacao_etapas.json")
TRAVA_PATH = os.path.join(BASE, "dados", ".atualizando.lock")
OCUPADO = 75   # outra atualização em andamento (a vigia tenta de novo depois, sem marcar falha)


def travar(caminho=TRAVA_PATH):
    """Trava do sistema operacional num arquivo: some sozinha se o processo cair (sem trava órfã).
    Devolve o arquivo aberto (manter até o fim) ou None se outro processo já tem a trava."""
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    f = open(caminho, "a+")
    try:
        if sys.platform == "win32":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


PREFIXO_SELLFLUX = "SellFlux_"   # raw/SellFlux_juntado_*.csv, gravado pelo scripts/00s_sellflux.py (spec 010)


def variavel(nome):
    """Chave que vale sem reiniciar o painel: no Windows, primeiro o registro do usuário (onde o setx grava; o
    servidor aberto antes guarda no ambiente o valor de quando abriu), depois o ambiente do processo.
    Com MRMOTOS_SEM_REGISTRO=1 (os testes, tests/conftest.py) só o ambiente vale."""
    if sys.platform == "win32" and os.environ.get("MRMOTOS_SEM_REGISTRO") != "1":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                return str(winreg.QueryValueEx(k, nome)[0] or "").strip()
        except OSError:
            pass
    return (os.environ.get(nome) or "").strip()


def chatguru_csv_ligado():
    """Decisão do dono (01/11/2026): quando o WhatsApp passar do ChatGuru para o SellFlux, MRMOTOS_CHATGURU_CSV=0
    desliga a análise das exportações do ChatGuru em raw/, sem mudar código. Continuam: as conversas do SellFlux
    (SellFlux_*.csv), o histórico já lido do ChatGuru, estoque, Dossiê, vendas, IA e painel. Sem a variável, ou com
    qualquer outro valor, tudo como antes."""
    return variavel("MRMOTOS_CHATGURU_CSV") != "0"


def do_sellflux(caminho):
    return os.path.basename(caminho).startswith(PREFIXO_SELLFLUX)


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
    # -P: a pasta do script não entra no caminho de import (um .py plantado ali não substitui a biblioteca)
    return subprocess.run([sys.executable, "-P", caminho, *args], cwd=os.path.dirname(caminho), env=env,
                          stdout=sys.stdout, stderr=sys.stderr).returncode


def modulo(nome_arquivo):
    """Carrega um script de scripts/ como módulo (os nomes começam com número)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(nome_arquivo[:-3], os.path.join(SCRIPTS, nome_arquivo))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def gravar_etapas(etapas, avisos, **extra):
    os.makedirs(os.path.dirname(ETAPAS_PATH), exist_ok=True)
    tmp = ETAPAS_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"concluido_em": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), "etapas": etapas, "avisos": avisos,
                   **extra}, f, ensure_ascii=False, indent=1)
    os.replace(tmp, ETAPAS_PATH)


# "Atualizar agora" da tela do gerente (spec 019): a vigia passa MRMOTOS_IA_LIMITE e, acima dele, a IA não roda (acima
# de 500 pendentes o 02 manda um lote pago sem perguntar). A conta é a do próprio 02 (--estimar, sem chamar a API),
# depois do 01, então inclui as conversas que acabaram de chegar
VAR_LIMITE_IA = "MRMOTOS_IA_LIMITE"
RE_PENDENTES = re.compile(r"\|\s*([\d.,]+) pendentes \(")


def pendentes_do_texto(saida):
    """Quantas conversas a IA classificaria, lidas da saída do 02 --estimar; None se ela não disse (lote em andamento)."""
    achado = RE_PENDENTES.search(saida or "")
    return int(re.sub(r"\D", "", achado[1])) if achado else None


def contar_pendentes_ia():
    """Roda o 02 só para contar (--estimar não chama a API nem grava). None se não deu para contar."""
    try:
        proc = subprocess.run([sys.executable, "-P", os.path.join(SCRIPTS, "02_classificar_ia.py"), "--estimar"],
                              cwd=SCRIPTS, env=dict(os.environ, PYTHONIOENCODING="utf-8"), capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=15 * 60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    print(proc.stdout, end="", flush=True)
    return pendentes_do_texto(proc.stdout) if proc.returncode == 0 else None


def limite_da_ia():
    """O limite da rodada (MRMOTOS_IA_LIMITE, inteiro >= 0) ou None (sem limite: como sempre foi)."""
    valor = (os.environ.get(VAR_LIMITE_IA) or "").strip()
    return int(valor) if valor.isdigit() else None


def conferir_dossie(etapas, avisos):
    """Retrato do estoque no sistema de Dossiê (site + RevendaMais). Sem ele nesta máquina, o painel segue só com o site."""
    tinha = os.path.exists(os.path.join(BASE, "dados", "estoque_central.json"))
    r = rodar(os.path.join(SCRIPTS, "00c_dossie.py"))
    etapas["dossie"] = {0: "ok", 2: "ausente"}.get(r, "falhou")
    if etapas["dossie"] == "falhou":
        avisos.append("estoque do Dossiê não foi lido (usando a última leitura)")
    elif etapas["dossie"] == "ausente" and tinha:   # sumiu de uma rodada para a outra: pasta movida ou renomeada
        avisos.append("Dossiê não encontrado: estoque sem vendas, devoluções e dossiês aprovados")


def conferir_vendas_rm(etapas, avisos):
    """Vendas do RevendaMais lidas do Gmail (comprador reconhecido pelo telefone). Sem o Gmail configurado,
    o painel segue como antes; com falha na leitura, usa a última."""
    r = rodar(os.path.join(SCRIPTS, "00d_vendas_rm.py"))
    etapas["vendas_rm"] = {0: "ok", 2: "ausente"}.get(r, "falhou")
    if etapas["vendas_rm"] == "falhou":
        avisos.append("vendas do RevendaMais não foram lidas do Gmail (usando a última leitura)")


def atualizar_cadencia(etapas, avisos):
    """Cartão "Quando retomar" do painel (dashboard/cadencia_retomada.js): a cadência de follow-up medida nas
    conversas, refeita a cada rodada. Antes só existia a cópia levada na publicação do sandbox e o cartão ficava
    parado no dia dela (2026-10-22). Falha aqui não afeta o painel: o cartão fica com a última medição."""
    r = rodar(os.path.join(SCRIPTS, "cadencia_retomada.py"), "--painel")
    etapas["cadencia"] = "ok" if r == 0 else "falhou"
    if r != 0:
        avisos.append('cartão "Quando retomar" não foi atualizado (usando a última medição)')
        print('\n⚠️  Cartão "Quando retomar" não foi atualizado; o painel segue com a última medição.')


def so_estoque():
    """Confere o site e atualiza o painel sem mexer nas conversas. Usada pela vigia uma vez por dia,
    mesmo sem exportação nova do ChatGuru: o histórico de estoque (dias parado, saiu do site) perde
    precisão se passar um dia sem checagem."""
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    trava = travar()
    if trava is None:
        print("⏳ Outra atualização já está rodando. Tento de novo depois.")
        sys.exit(OCUPADO)
    os.environ["MRMOTOS_CHATGURU_CSV"] = "1" if chatguru_csv_ligado() else "0"   # o 03 marca o aviso de exportar
    etapas, avisos = {}, []
    if rodar(os.path.join(SCRIPTS, "00b_estoque.py")) == 0:
        etapas["estoque"] = "ok"
    else:
        etapas["estoque"] = "falhou"
        avisos.append("estoque do site não foi lido (usando o último)")
        print("\n⚠️  Leitura do estoque falhou; seguindo com o último estoque salvo.")
    conferir_dossie(etapas, avisos)
    conferir_vendas_rm(etapas, avisos)

    if rodar(os.path.join(SCRIPTS, "03_analisar_conversas.py")) != 0:
        etapas["painel"] = "falhou"
        gravar_etapas(etapas, avisos + ["geração do painel falhou"])
        sys.exit("\n❌ Geração do painel falhou.")
    etapas["painel"] = "ok"

    gravar_etapas(etapas, avisos)
    print(f"\n✅ Estoque conferido e painel atualizado." + (f"\n   Avisos: {'; '.join(avisos)}" if avisos else ""))


def main(so_conversas=False):
    """so_conversas: a leitura do SellFlux roda a cada 10 min (vigia); estoque, Dossiê, Gmail, cadência e backup
    ficam para as rodadas normais (exportação do ChatGuru e a checagem diária do estoque)."""
    try:   # saída redirecionada para arquivo (agendador, vigia) no Windows usaria cp1252 e quebraria nos símbolos
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    trava = travar()
    if trava is None:
        print("⏳ Outra atualização já está rodando (a vigia do servidor ou outro terminal). Espere ela terminar.")
        sys.exit(OCUPADO)
    etapas, avisos = {}, []
    # Lista fixa da rodada. A vigia passa a sua (já com enviadas + recebidas juntadas e os avisos dela);
    # rodando à mão, junta os pares agora e usa o que está em raw/ depois disso
    if os.environ.get("MRMOTOS_ARQUIVOS_RAW"):
        etapas["juntar"] = "pela vigia"
        avisos += json.loads(os.environ.get("MRMOTOS_AVISOS_ENTRADA") or "[]")
    else:
        print(f"\n{'─' * 60}\n▶ 00a_juntar_exportacoes (enviadas + recebidas)\n{'─' * 60}", flush=True)
        try:
            juntar = modulo("00a_juntar_exportacoes.py")
            entrada = juntar._pre.arquivos_raw()
            if not chatguru_csv_ligado():   # os do ChatGuru nem passam pela junção: ficam em raw/ como estão
                entrada = [c for c in entrada if do_sellflux(c)]
            _, _, avisos_juntar = juntar.juntar(entrada)
            etapas["juntar"] = "aviso" if avisos_juntar else "ok"
            avisos += avisos_juntar   # metade sem par, CSV que não é da exportação etc.
        except Exception as e:
            # Os dois arquivos seguem separados: o 01_preprocessar ordena cada conversa pela hora mesmo assim
            print(f"⚠️  Não foi possível juntar enviadas + recebidas: {e}")
            etapas["juntar"] = "falhou"
            avisos.append("não foi possível juntar enviadas + recebidas (arquivos processados separados)")
        os.environ["MRMOTOS_ARQUIVOS_RAW"] = json.dumps([os.path.basename(p) for p in glob.glob(os.path.join(BASE, "raw", "*.csv"))])
    if not chatguru_csv_ligado():
        lista = json.loads(os.environ["MRMOTOS_ARQUIVOS_RAW"])
        parados = [n for n in lista if not do_sellflux(n)]
        os.environ["MRMOTOS_ARQUIVOS_RAW"] = json.dumps([n for n in lista if do_sellflux(n)])
        print("⏸  Análise dos CSV do ChatGuru desligada (MRMOTOS_CHATGURU_CSV=0): só as conversas do SellFlux."
              + (f" {len(parados)} arquivo(s) do ChatGuru ficam em raw/ sem processar." if parados else ""))
        if parados:
            avisos.append(f"{len(parados)} exportação(ões) do ChatGuru em raw/ não processada(s): a análise do ChatGuru está desligada")
    # As etapas (o 03 marca no painel se o aviso "exporte o ChatGuru" vale) recebem a chave já resolvida
    os.environ["MRMOTOS_CHATGURU_CSV"] = "1" if chatguru_csv_ligado() else "0"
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
    elif r == 3:
        etapas["audios"] = "aviso"
        avisos.append("parte dos áudios não foi transcrita (tenta de novo na próxima rodada)")
    else:
        etapas["audios"] = "falhou"
        avisos.append("etapa de áudios falhou")
        print("\n⚠️  Etapa de áudios falhou; seguindo sem as transcrições novas.")

    # Estoque do site: independente das conversas; se falhar, o painel usa o último lido
    if so_conversas:
        etapas["estoque"] = "pulada (só conversas)"
    elif rodar(os.path.join(SCRIPTS, "00b_estoque.py")) == 0:
        etapas["estoque"] = "ok"
    else:
        etapas["estoque"] = "falhou"
        avisos.append("estoque do site não foi lido (usando o último)")
        print("\n⚠️  Leitura do estoque falhou; seguindo com o último estoque salvo.")
    if not so_conversas:
        conferir_dossie(etapas, avisos)
        conferir_vendas_rm(etapas, avisos)

    if rodar(os.path.join(SCRIPTS, "01_preprocessar.py")) != 0:
        etapas["preprocessar"] = "falhou"
        gravar_etapas(etapas, avisos + ["pré-processamento falhou: painel não foi atualizado"])
        sys.exit("\n❌ Pré-processamento falhou; nada foi alterado no painel.")
    etapas["preprocessar"] = "ok"

    limite, extra = limite_da_ia(), {}
    pendentes = contar_pendentes_ia() if tem_chave and limite is not None else None
    if tem_chave and limite is not None and (pendentes is None or pendentes > limite):
        # "Atualizar agora": acima do limite (ou sem conseguir contar) a IA fica para o gerente confirmar o lote
        etapas["ia"] = "aguardando confirmação"
        extra["ia_pendentes"] = pendentes
        avisos.append(f"IA: {pendentes} conversas esperando: confirme o lote no painel para classificar"
                      if pendentes is not None else
                      "IA: não deu para contar as conversas pendentes (lote em andamento?): confirme no painel")
        print(f"\n⏸  IA não rodou: {pendentes if pendentes is not None else 'não sei quantas'} conversas pendentes, "
              f"acima do limite desta rodada ({limite}). O gerente confirma pelo painel.")
    elif tem_chave:
        r = rodar(os.path.join(SCRIPTS, "02_classificar_ia.py"))
        etapas["ia"] = {0: "ok", 2: "parcial"}.get(r, "falhou")
        if r == 2:
            avisos.append("IA: parte das conversas fica para a próxima rodada (lote na fila do Google ou falhas pontuais)")
        elif r != 0:
            avisos.append("classificação por IA falhou (conversas novas sem IA)")
            print("\n⚠️  Classificação por IA falhou. O painel será gerado com as classificações anteriores;"
                  "\n   rode 'python scripts/02_classificar_ia.py' (ou --retomar) depois para completar.")
    else:
        etapas["ia"] = "pulada"
        avisos.append("sem chave do Gemini: IA não rodou")
        print("\n⚠️  GEMINI_API_KEY não encontrada: pulando a IA. Conversas novas usarão as regras de palavras-chave.")

    if rodar(os.path.join(SCRIPTS, "03_analisar_conversas.py")) != 0:
        etapas["painel"] = "falhou"
        gravar_etapas(etapas, avisos + ["geração do painel falhou"], **extra)
        sys.exit("\n❌ Geração do painel falhou.")
    etapas["painel"] = "ok"
    if so_conversas:
        gravar_etapas(etapas, avisos, **extra)
        print(f"\n✅ Conversas atualizadas no painel (rodada leve)." + (f"\n   Avisos: {'; '.join(avisos)}" if avisos else ""))
        return
    atualizar_cadencia(etapas, avisos)

    # Backup semanal criptografado (só roda se o último tiver mais de 7 dias); falha aqui não afeta o painel
    r = rodar(os.path.join(BASE, "backup.py"), "--se-vencido")
    etapas["backup"] = {0: "ok", 2: "sem senha", 3: "disco ausente"}.get(r, "falhou")
    if r != 0:
        avisos.append({2: "backup: defina a senha (MRMOTOS_BACKUP_SENHA)",
                       3: "backup: disco de backup não conectado"}.get(r, "backup falhou"))
        print("⚠️  Backup não foi feito nesta rodada (veja a mensagem acima).")

    gravar_etapas(etapas, avisos, **extra)
    painel = os.path.join(BASE, "dashboard", "index.html")
    print(f"\n✅ Painel atualizado: {painel}" + (f"\n   Avisos: {'; '.join(avisos)}" if avisos else ""))
    if "--sem-abrir" not in sys.argv:
        webbrowser.open("file:///" + painel.replace("\\", "/"))


if __name__ == "__main__":
    so_estoque() if "--so-estoque" in sys.argv else main(so_conversas="--so-conversas" in sys.argv)
