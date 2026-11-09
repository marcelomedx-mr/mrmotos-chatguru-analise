# -*- coding: utf-8 -*-
"""
vigiar.py — roda o atualizar.py sozinho quando uma exportação nova cai em raw/.

Os links de áudio da exportação do ChatGuru expiram 10 minutos depois de gerada; com a pasta
vigiada, basta salvar o CSV em raw/ (dá para configurar o navegador para baixar direto nela)
e o processamento começa em ~20 segundos. O ChatGuru exporta as mensagens enviadas e as recebidas em
dois arquivos: a vigia junta os dois num só (scripts/00a_juntar_exportacoes.py) e, se chegar só uma
metade, espera a outra por até 3 minutos, baixando os áudios dela nesse meio tempo. Também confere o
estoque do site uma vez por dia (a partir das 7h) mesmo sem exportação nova, para o histórico de
estoque não ter buracos.

Com MRMOTOS_SELLFLUX_LEITURA=1 lê também o SellFlux a cada 10 min (spec 010). Com MRMOTOS_CHATGURU_CSV=0 (decisão
de 01/11/2026, para quando o WhatsApp passar para o SellFlux) deixa os CSVs do ChatGuru em raw/ sem processar e a
checagem diária vira uma rodada completa. As duas chaves valem do registro (setx), sem reiniciar.

    python vigiar.py            # vigia até Ctrl+C
    (o servidor.py já vigia a pasta sozinho; use este só se não estiver usando o servidor)

Estado da última execução em dados/atualizacao_status.json (o painel mostra "dados novos")
e a saída completa em dados/atualizacao.log.
"""

import glob
import importlib.util
import json
import os
import signal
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
LOG_MAX_BYTES = 5_000_000   # atualizacao.log passa para .1 ao chegar nisso
TRAVA_VIGIA = os.path.join(BASE, "dados", ".vigia.lock")
HORA_ESTOQUE_DIARIO = 7   # confere o site 1x por dia a partir desse horário, mesmo sem exportação nova
HISTORICO_ESTOQUE_PATH = os.path.join(BASE, "dados", "estoque_historico.json")
# Rede, site ou API travados não podem prender a vigia para sempre (em_andamento ficaria True e
# nenhuma exportação nova seria processada). Folgado: lotes grandes da IA rodam em segundo plano.
LIMITE_ATUALIZACAO = 60 * 60   # s
LIMITE_TAREFA_CURTA = 15 * 60  # s: estoque diário e download de áudios
EXPIROU = -9                   # código gravado no log quando a vigia encerra um processo travado
# Leitura do SellFlux (spec 010): só com MRMOTOS_SELLFLUX_LEITURA=1 (o dono liga depois do teste no sandbox).
# O leitor grava raw/SellFlux_juntado_*.csv, que esta vigia processa como qualquer exportação, numa rodada leve.
SELLFLUX_INTERVALO = 10 * 60   # s entre leituras
SELLFLUX_LIBEROU_IA = 11       # saída do 00s: conversa parada há 30 min, pode ir para a IA
_ultima_sellflux = 0.0

_spec = importlib.util.spec_from_file_location("juntar", os.path.join(BASE, "scripts", "00a_juntar_exportacoes.py"))
_juntar = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_juntar)
_spec_at = importlib.util.spec_from_file_location("atualizar", os.path.join(BASE, "atualizar.py"))
_atualizar = importlib.util.module_from_spec(_spec_at)
_spec_at.loader.exec_module(_atualizar)   # travar() e o código OCUPADO
_spec_ec = importlib.util.spec_from_file_location("estoque_central_vigia", os.path.join(BASE, "estoque_central.py"))
_estoque_central = importlib.util.module_from_spec(_spec_ec)
_spec_ec.loader.exec_module(_estoque_central)   # de onde vem o histórico do estoque (site daqui ou rota do Dossiê)
_spec_ar = importlib.util.spec_from_file_location("armazem_vigia", os.path.join(BASE, "armazem.py"))
_armazem = importlib.util.module_from_spec(_spec_ar)
_spec_ar.loader.exec_module(_armazem)   # banco do Painel (spec 016, etapa 7a): a comparação diária

_rodando = threading.Lock()
_monitor_lock = threading.Lock()
_monitoramento = {"estado": "parado", "em": None, "monotonic": None}

# "Atualizar agora" da tela do gerente (spec 019): o servidor põe o pedido nesta fila (a vigia roda dentro dele) e a
# vigia atende quando está livre, com uma rodada leve (atualizar.py --so-conversas). Sem confirmação do lote, a IA só
# roda com até LIMITE_IA_SEM_CONFIRMAR conversas pendentes (acima disso o 02 manda um lote pago sem perguntar); o
# gerente confirma com o número que viu, e o limite vira esse número com uma folga (folga_confirmada).
LIMITE_IA_SEM_CONFIRMAR = 500
# Gravado pelo 02 quando para acima do limite ({"pendentes", "limite", "em"}) e apagado quando ele roda: enquanto existir,
# toda rodada da vigia leva LIMITE_IA_SEM_CONFIRMAR (revisão adversarial da 019: antes a rodada seguinte mandava o lote)
IA_AGUARDANDO_PATH = os.path.join(BASE, "dados", "ia_aguardando.json")
_pedido_lock = threading.Lock()
_pedido = {"aguardando": None, "rodando": None, "ultimo": None}


def folga_confirmada(pendentes):
    """Limite da IA depois que o gerente confirmou `pendentes`: o número dele mais 10% (no mínimo 50) para o que
    chegar entre a confirmação e a rodada; acima disso a IA espera de novo."""
    return pendentes + max(50, pendentes // 10)


def ia_aguardando():
    """{"pendentes": N, ...} enquanto um lote da IA espera a confirmação do gerente, ou None. Vem de
    dados/ia_aguardando.json; sem ele, da última rodada (atualizacao_etapas.json), como antes desse arquivo existir."""
    espera = ler_json(IA_AGUARDANDO_PATH)
    if isinstance(espera, dict) and isinstance(espera.get("pendentes"), int):
        return espera
    etapas = ler_json(ETAPAS_PATH)
    if (etapas.get("etapas") or {}).get("ia") == "aguardando confirmação":
        return {"pendentes": etapas.get("ia_pendentes")}
    return None


def limite_da_rodada(limite_ia=None):
    """O limite da IA numa rodada da vigia: o do pedido ("Atualizar agora", com o número confirmado) ou, com um lote
    esperando a confirmação, LIMITE_IA_SEM_CONFIRMAR, para nenhuma rodada automática (CSV novo, SellFlux, a diária, a
    que conclui a anterior) mandar o lote pago sem o gerente confirmar. Sem espera, None: como sempre foi."""
    if limite_ia is not None:
        return limite_ia
    return LIMITE_IA_SEM_CONFIRMAR if ia_aguardando() is not None else None


def estado_pedido():
    with _pedido_lock:
        return {k: (dict(v) if isinstance(v, dict) else v) for k, v in _pedido.items()}


def pedir_rodada(por, confirmar_lote=False, pendentes=None):
    """Põe um pedido na fila. (True, estado) ou (False, estado) se já há um esperando ou rodando."""
    with _pedido_lock:
        if _pedido["aguardando"] or _pedido["rodando"]:
            return False, {k: (dict(v) if isinstance(v, dict) else v) for k, v in _pedido.items()}
        _pedido["aguardando"] = {
            "pedido_em": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), "por": por, "confirmar_lote": bool(confirmar_lote),
            "pendentes": pendentes if confirmar_lote else None,
            "limite_ia": folga_confirmada(pendentes) if confirmar_lote and pendentes is not None else LIMITE_IA_SEM_CONFIRMAR}
    return True, estado_pedido()


def tomar_pedido():
    """O pedido que esperava passa a rodar (devolve ele) ou None."""
    with _pedido_lock:
        pedido = _pedido["aguardando"]
        if not pedido:
            return None
        _pedido["aguardando"] = None
        _pedido["rodando"] = dict(pedido, iniciado_em=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"))
        return dict(_pedido["rodando"])


def concluir_pedido(pedido, resultado):
    """Fim da rodada do pedido. Trava do atualizar ocupada (resultado None): o pedido volta para a fila."""
    with _pedido_lock:
        _pedido["rodando"] = None
        if resultado is None:
            if not _pedido["aguardando"]:
                _pedido["aguardando"] = {k: v for k, v in pedido.items() if k != "iniciado_em"}
            return
        etapas = ler_json(ETAPAS_PATH)
        _pedido["ultimo"] = dict(pedido, concluido_em=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), ok=bool(resultado),
                                 ia=(etapas.get("etapas") or {}).get("ia"), ia_pendentes=etapas.get("ia_pendentes"))


def _rodar_pedido(pedido, arquivos, avisar, avisos_entrada=None, so_conversas=True):
    """A rodada de um pedido. Só a trava ocupada (None) devolve o pedido à fila; erro inesperado conta como falha,
    para o pedido não voltar sem fim."""
    resultado = False
    try:
        resultado = rodar_atualizacao(arquivos, avisar, avisos_entrada, so_conversas=so_conversas,
                                      limite_ia=pedido.get("limite_ia"))
    except Exception as e:   # a vigia não pode morrer por um erro pontual
        avisar(f"[vigia] erro na atualização pedida pelo painel: {e}")
    finally:
        concluir_pedido(pedido, resultado)
    return resultado


def atender_pedido(avisar=print):
    """Com a vigia livre e sem CSV pronto: atende o pedido da fila (devolve a thread da rodada) ou None. Com o SellFlux
    ligado, lê antes; se a leitura gravou um CSV novo, o pedido espera a próxima volta, em que esse CSV entra na
    rodada (prontos) levando o limite do pedido."""
    global _ultima_sellflux
    with _pedido_lock:
        pedido = _pedido["aguardando"]
        if not pedido:
            return None
        ler_sellflux = sellflux_ligado() and not pedido.get("sellflux_lido")
        if ler_sellflux:
            pedido["sellflux_lido"] = True
    if ler_sellflux:
        _ultima_sellflux = 0.0          # lê agora, sem esperar os 10 minutos
        codigo = checar_sellflux(avisar)
        precisa_rodada_leve(codigo)     # mantém o aviso de falha do SellFlux em dia
        if codigo == 10:                # SAIDA_CSV do 00s: o CSV novo entra na próxima volta
            return None
    pedido = tomar_pedido()
    if not pedido:
        return None
    avisar(f"[vigia] {datetime.now():%H:%M:%S} atualização pedida pelo painel ({pedido['por']})")
    t = threading.Thread(target=_rodar_pedido, args=(pedido, [], avisar), daemon=True)
    t.start()
    return t


def marcar_monitoramento(estado):
    with _monitor_lock:
        _monitoramento.update(estado=estado, em=datetime.now().strftime('%Y-%m-%dT%H:%M:%S'), monotonic=time.monotonic())


def monitoramento():
    """Saúde desta instância, sem inferir atividade a partir de atualizações antigas."""
    with _monitor_lock:
        estado = dict(_monitoramento)
    marca = estado.pop('monotonic')
    if marca is not None and estado['estado'] not in ('parado', 'falha') and time.monotonic() - marca > INTERVALO * 6:
        estado['estado'] = 'sem_informacao'
    return estado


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
    status = ler_json(STATUS_PATH)
    aviso = status.get("aviso_vigia") or {}
    # Uma importação posterior concluída substitui a notificação antiga. Se outra rejeição
    # chegou durante a rodada, ela permanece: ainda não houve envio posterior a esse aviso.
    if (aviso.get("em") and status.get("ok") and status.get("arquivos")
            and not status.get("em_andamento")
            and status.get("iniciado_em", "") > aviso["em"]
            and status.get("concluido_em", "") >= status["iniciado_em"]):
        status["aviso_vigia"] = None
    return status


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


def executar(args, limite, **kwargs):
    """subprocess.run com tempo limite. Ao estourar, encerra o processo E os que ele abriu (o
    atualizar.py chama os scripts em subprocessos; matar só o pai deixaria um script órfão gravando
    em dados/ enquanto a próxima rodada começa) e devolve o código EXPIROU com a saída parcial."""
    if os.name != "nt":
        kwargs.setdefault("start_new_session", True)   # grupo próprio: dá para encerrar os filhos juntos
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", errors="replace", **kwargs)
    try:
        saida, erros = proc.communicate(timeout=limite)
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass
        proc.kill()
        saida, erros = proc.communicate()
        erros = (erros or "") + f"\n[vigia] encerrado: passou de {limite // 60} min sem terminar\n"
        return subprocess.CompletedProcess(args, EXPIROU, saida or "", erros)
    return subprocess.CompletedProcess(args, proc.returncode, saida, erros)


def registrar_log(titulo, proc):
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    if os.path.exists(LOG_PATH) and os.path.getsize(LOG_PATH) > LOG_MAX_BYTES:
        os.replace(LOG_PATH, LOG_PATH + ".1")
    with open(LOG_PATH, "a", encoding="utf-8") as log:
        log.write(f"\n{'=' * 70}\n{datetime.now():%d/%m/%Y %H:%M:%S} — {titulo} (código {proc.returncode})\n{'=' * 70}\n")
        log.write(proc.stdout + proc.stderr)


def rodar_atualizacao(arquivos, avisar=print, avisos_entrada=None, so_conversas=False, limite_ia=None):
    """Roda o atualizar.py uma vez (nunca duas ao mesmo tempo), só com esses arquivos.
    Retorna True se deu certo, False se falhou e None se outra atualização (fora da vigia, ex.: um
    terminal) estava rodando: aí nada foi feito e a vigia tenta de novo na próxima volta.
    avisos_entrada: avisos da vigia (ex.: metade da exportação sem par) que o atualizar.py repassa ao painel.
    so_conversas: rodada leve (atualizar.py --so-conversas), para as leituras do SellFlux.
    limite_ia: "Atualizar agora" (spec 019): a IA só roda com até esse número de conversas pendentes. Sem ele, com um
    lote esperando a confirmação do gerente, vale LIMITE_IA_SEM_CONFIRMAR (limite_da_rodada)."""
    if not _rodando.acquire(blocking=False):
        return None if limite_ia is not None else False
    limite_ia = limite_da_rodada(limite_ia)
    inicio = time.time()
    iniciado_em = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    nomes = [os.path.basename(a) for a in arquivos]
    try:
        gravar_status(em_andamento=True, iniciado_em=iniciado_em, arquivos=nomes)
        avisar(f"[vigia] {datetime.now():%H:%M:%S} processando {', '.join(nomes) or 'só o histórico'}...")
        env = dict(os.environ, PYTHONIOENCODING="utf-8", MRMOTOS_ARQUIVOS_RAW=json.dumps(nomes),
                   MRMOTOS_AVISOS_ENTRADA=json.dumps(avisos_entrada or []))
        env.pop(_atualizar.VAR_LIMITE_IA, None)
        if limite_ia is not None:
            env[_atualizar.VAR_LIMITE_IA] = str(int(limite_ia))
        proc = executar([sys.executable, os.path.join(BASE, "atualizar.py"), "--sem-abrir"]
                        + (["--so-conversas"] if so_conversas else []), LIMITE_ATUALIZACAO, cwd=BASE, env=env)
        if proc.returncode == _atualizar.OCUPADO:
            gravar_status(em_andamento=False, aguardando_outra=True)
            avisar(f"[vigia] {datetime.now():%H:%M:%S} outra atualização está rodando (terminal?); tento de novo em seguida")
            return None
        registrar_log(", ".join(nomes) or "só o histórico (concluindo a rodada anterior)", proc)
        ok = proc.returncode == 0 and not any(os.path.exists(a) for a in arquivos)
        # Última linha útil: da saída normal (avisos de bibliotecas vão para a de erros); se não houver, da de erros
        ultima_linha = next((l for texto in (proc.stdout, proc.stderr) for l in reversed(texto.strip().splitlines()) if l.strip()), "")
        if proc.returncode == EXPIROU:
            ultima_linha = f"Interrompida pela vigia: passou de {LIMITE_ATUALIZACAO // 60} min sem terminar"
        etapas = ler_json(ETAPAS_PATH)
        avisos = etapas.get("avisos", []) if etapas.get("concluido_em", "") >= iniciado_em else []
        gravar_status(em_andamento=False, aguardando_outra=False, concluido_em=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), ok=ok,
                      duracao_s=round(time.time() - inicio), resumo=ultima_linha[:300], avisos=avisos)
        avisar(f"[vigia] {datetime.now():%H:%M:%S} {'concluído' if ok else 'FALHOU'} em {time.time() - inicio:.0f} s"
               + ("" if ok else f" — veja {LOG_PATH}") + (f" — avisos: {'; '.join(avisos)}" if avisos else ""))
        return ok
    finally:
        _rodando.release()


def estoque_conferido_hoje():
    """Com o histórico vindo do Dossiê (MRMOTOS_ESTOQUE_HISTORICO_FONTE=dossie), conta a última cópia certa da rota;
    sem a variável, o dia gravado pelo 00b depois de ler o site."""
    hoje = datetime.now().strftime("%Y-%m-%d")
    if _estoque_central.fonte_historico() == "dossie":
        copia = ler_json(os.path.join(BASE, "dados", _estoque_central.ARQUIVO_HISTORICO_DOSSIE))
        return (copia.get("lido_em") or "")[:10] == hoje
    return ler_json(HISTORICO_ESTOQUE_PATH).get("atualizado_em") == hoje


ESPERA_NOVA_CHECAGEM = 30 * 60   # s: se a leitura do site falhou, só tenta de novo depois disso
_ultima_checagem_estoque = 0.0


def checar_estoque_diario(avisar=print):
    """A partir de HORA_ESTOQUE_DIARIO, confere o site uma vez por dia mesmo sem exportação nova do
    ChatGuru: o histórico de estoque (dias parado, saiu do site) depende de checagem regular, e nem
    todo dia tem exportação. Usa a mesma trava do atualizar.py; se uma atualização normal estiver
    rodando, não insiste — tenta de novo sozinha no próximo laço, sem contar como falha."""
    global _ultima_checagem_estoque
    if datetime.now().hour < HORA_ESTOQUE_DIARIO or estoque_conferido_hoje():
        return
    # Site fora do ar não grava o histórico: sem esta espera, a checagem (e o painel inteiro) se repetiria a cada laço
    if time.monotonic() - _ultima_checagem_estoque < ESPERA_NOVA_CHECAGEM and _ultima_checagem_estoque:
        return
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    if _atualizar.chatguru_csv_ligado():
        args, limite, titulo = ["--so-estoque"], LIMITE_TAREFA_CURTA, "estoque (checagem diária, sem exportação nova)"
    else:
        # MRMOTOS_CHATGURU_CSV=0: sem exportação do ChatGuru nenhuma rodada completa viria mais (o SellFlux só faz
        # rodadas leves). A diária vira completa, sem arquivos: estoque, Dossiê, vendas, cadência e o backup semanal
        args, limite, titulo = ["--sem-abrir"], LIMITE_ATUALIZACAO, "rodada diária completa (ChatGuru desligado)"
        env["MRMOTOS_ARQUIVOS_RAW"] = "[]"
    env.pop(_atualizar.VAR_LIMITE_IA, None)
    if (limite_ia := limite_da_rodada()) is not None:   # lote esperando a confirmação: a diária também não o manda
        env[_atualizar.VAR_LIMITE_IA] = str(limite_ia)
    proc = executar([sys.executable, os.path.join(BASE, "atualizar.py")] + args, limite, cwd=BASE, env=env)
    if proc.returncode == _atualizar.OCUPADO:
        return   # uma atualização normal está rodando; tenta de novo no próximo laço
    _ultima_checagem_estoque = time.monotonic()
    registrar_log(titulo, proc)
    ok = proc.returncode == 0
    avisar(f"[vigia] {datetime.now():%H:%M:%S} {titulo.split(' (')[0]} {'concluída' if ok else 'FALHOU'}"
           + ("" if ok else f" — veja {LOG_PATH}"))


def sellflux_ligado():
    """Do registro ou do ambiente (_atualizar.variavel): setx MRMOTOS_SELLFLUX_LEITURA 0 desliga sem reiniciar."""
    return _atualizar.variavel("MRMOTOS_SELLFLUX_LEITURA") == "1"


def separar_chatguru(prontos):
    """Com MRMOTOS_CHATGURU_CSV=0, os CSVs do ChatGuru saem da rodada e ficam em raw/ sem processar; só os do leitor
    do SellFlux seguem. Devolve (os que seguem, os parados). Ligado (padrão), todos seguem."""
    if _atualizar.chatguru_csv_ligado():
        return list(prontos), []
    return [c for c in prontos if _atualizar.do_sellflux(c)], [c for c in prontos if not _atualizar.do_sellflux(c)]


def so_do_sellflux(arquivos):
    """Rodada só com arquivos do leitor do SellFlux: vai na versão leve do atualizar.py."""
    return bool(arquivos) and all(os.path.basename(a).startswith("SellFlux_") for a in arquivos)


def checar_sellflux(avisar=print):
    """Roda o leitor do SellFlux (scripts/00s_sellflux.py) no máximo a cada SELLFLUX_INTERVALO, só com
    MRMOTOS_SELLFLUX_LEITURA=1. Devolve o código do leitor, ou None quando não rodou. O CSV que ele grava em raw/
    é pego pela vigia na volta seguinte; a saída SELLFLUX_LIBEROU_IA pede uma rodada leve sem arquivo novo."""
    global _ultima_sellflux
    if not sellflux_ligado():
        return None
    if _ultima_sellflux and time.monotonic() - _ultima_sellflux < SELLFLUX_INTERVALO:
        return None
    _ultima_sellflux = time.monotonic()
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    proc = executar([sys.executable, "-P", os.path.join(BASE, "scripts", "00s_sellflux.py")], LIMITE_TAREFA_CURTA, cwd=BASE, env=env)
    if proc.returncode != 0:   # nada novo não enche o log a cada 10 min
        registrar_log("SellFlux (leitura das conversas)", proc)
    if proc.returncode not in (0, 10, SELLFLUX_LIBEROU_IA):
        avisar(f"[vigia] {datetime.now():%H:%M:%S} leitura do SellFlux FALHOU — veja {LOG_PATH}")
    return proc.returncode


_comparacao_banco = {"dia": None}


def comparar_banco_diario(avisar=print, dados_dir=None, hoje=None):
    """Semana de conferência da etapa 7a: com MRMOTOS_PAINEL_BANCO ligada, uma vez por dia compara o banco
    (dados/painel.db) com os arquivos e grava só as contagens (dados/painel_banco_comparacao.json), que a tela de
    Saúde mostra. Com a chave desligada, nada."""
    hoje = hoje or datetime.now().strftime("%Y-%m-%d")
    if _armazem.modo() == "json" or _comparacao_banco["dia"] == hoje:
        return None
    _comparacao_banco["dia"] = hoje
    r = _armazem.comparar_e_gravar(dados_dir or os.path.join(BASE, "dados"))
    if r.get("diferencas"):
        avisar(f"[vigia] {datetime.now():%H:%M:%S} banco do Painel: {r['diferencas']} diferença(s) com os arquivos")
    elif r.get("erro") or r.get("diferencas") is None:
        avisar(f"[vigia] {datetime.now():%H:%M:%S} banco do Painel: {r.get('erro') or r.get('aviso')}")
    return r


_comparacao_rodada = {"dia": None}


def comparar_rodada_diario(avisar=print, hoje=None, rodar=None):
    """Etapa 7b: com MRMOTOS_PAINEL_RODADA ligada, uma vez por dia (fora de rodada) compara as saídas da rodada
    com o banco. Num processo à parte e esperando ele acabar: os arquivos grandes não pesam no servidor e nenhuma
    rodada começa no meio da comparação. Grava só contagens (dados/painel_rodada_comparacao.json)."""
    hoje = hoje or datetime.now().strftime("%Y-%m-%d")
    if _armazem.modo_rodada() == "json" or _comparacao_rodada["dia"] == hoje:
        return None
    _comparacao_rodada["dia"] = hoje
    proc = (rodar or executar)([sys.executable, "-P", os.path.join(BASE, "scripts", "migrar_painel_banco.py"),
                                "--rodada", "--comparar", "--gravar"], LIMITE_TAREFA_CURTA, cwd=BASE)
    if proc.returncode != 0:
        avisar(f"[vigia] {datetime.now():%H:%M:%S} banco do Painel (rodada): "
               + ("comparação passou do tempo" if proc.returncode == EXPIROU else "diferença ou falha na comparação"))
    return proc.returncode


SELLFLUX_AVISO_FALHA = 60 * 60   # s: entre rodadas leves que levam ao painel o aviso de leitura falha
_ultimo_aviso_falha = 0.0
_painel_com_falha = False   # a última rodada leve levou ao painel "não consegui consultar o SellFlux"


def precisa_rodada_leve(codigo):
    """Depois de uma leitura do SellFlux: rodada leve (só conversas, sem arquivo) quando uma conversa liberou a IA;
    quando a leitura falhou e o painel ainda não mostra isso (o cabeçalho lê a falha do estado do leitor pelo 03,
    no máximo 1x por hora enquanto continuar falhando); e uma vez quando a leitura volta sem novidade, para o aviso
    sair do painel."""
    global _ultimo_aviso_falha, _painel_com_falha
    if codigo is None:
        return False
    if codigo in (0, 10, SELLFLUX_LIBEROU_IA):
        voltou = _painel_com_falha and codigo == 0
        _painel_com_falha = False   # com 10 ou 11 a rodada já vem, e o 03 grava a leitura boa
        _ultimo_aviso_falha = 0.0   # falha nova depois de uma leitura boa aparece logo
        return codigo == SELLFLUX_LIBEROU_IA or voltou
    if _ultimo_aviso_falha and time.monotonic() - _ultimo_aviso_falha < SELLFLUX_AVISO_FALHA:
        return False
    _ultimo_aviso_falha = time.monotonic()
    _painel_com_falha = True
    return True


def capturar_audios(arquivos, avisar=print, motivo="atualização em andamento"):
    """Exportação que ainda não pode ser processada (atualização em andamento, ou esperando a outra
    metade): os links de áudio vencem em 10 min, então os áudios são baixados já."""
    nomes = [os.path.basename(a) for a in arquivos]
    avisar(f"[vigia] {datetime.now():%H:%M:%S} {motivo}: baixando já os áudios de {', '.join(nomes)}")
    env = dict(os.environ, PYTHONIOENCODING="utf-8", MRMOTOS_ARQUIVOS_RAW=json.dumps(nomes))
    proc = executar([sys.executable, "-P", os.path.join(BASE, "scripts", "00_audios.py"), "--so-baixar"],
                    LIMITE_TAREFA_CURTA, cwd=os.path.join(BASE, "scripts"), env=env)
    registrar_log("áudios de " + ", ".join(nomes), proc)


def aguardar_trava(parar=None, avisar=print):
    """Mantém a vigilância disponível durante a saída de uma instância anterior."""
    avisou = False
    while not (parar and parar.is_set()):
        marcar_monitoramento('aguardando_trava')
        trava = _atualizar.travar(TRAVA_VIGIA)
        if trava is not None:
            return trava
        if not avisou:
            avisar('[vigia] outra instância está vigiando; aguardando a liberação da trava para assumir')
            avisou = True
        (parar.wait(INTERVALO) if parar else time.sleep(INTERVALO))
    return None


def vigiar(parar=None, avisar=print):
    try:
        _vigiar(parar, avisar)
    except BaseException:
        marcar_monitoramento('falha')
        raise
    else:
        marcar_monitoramento('parado')


def _vigiar(parar=None, avisar=print):
    """Laço da vigia. `parar` é um threading.Event opcional (usado pelo servidor).

    A atualização roda numa thread à parte: assim a vigia continua olhando a pasta e, se outra
    exportação chegar no meio (a IA em lote pode demorar), baixa os áudios dela antes de vencerem.
    """
    os.makedirs(RAW_DIR, exist_ok=True)
    trava = aguardar_trava(parar, avisar)
    if trava is None:
        return
    anterior = ler_status()
    if anterior.get("em_andamento"):   # servidor foi fechado no meio de uma atualização
        gravar_status(em_andamento=False, concluido_em=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), ok=False,
                      resumo="Atualização interrompida (servidor fechado no meio).", avisos=[])
    # Não insiste numa rodada que falhou: assinatura do arquivo → nomes da rodada. Se a rodada muda
    # (alguém apagou ou trocou um dos arquivos, como o COMO_USAR orienta), os outros voltam a ser tentados
    falhas = {}
    capturados = set()   # arquivos cujos áudios já foram baixados durante outra atualização
    parados_avisados = set()   # CSVs do ChatGuru deixados em raw/ com a análise desligada (avisa uma vez cada)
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
            marcar_monitoramento('processando' if em_curso else 'monitorando')
            presentes = {os.path.basename(c) for c in glob.glob(os.path.join(RAW_DIR, "*.csv"))}
            for sig in [s for s, rodada in falhas.items() if not rodada <= presentes]:
                del falhas[sig]
            # Os arquivos da rodada em curso ficam de fora: o pipeline está lendo e movendo eles
            prontos = [c for c in csvs_prontos() if assinatura(c) and assinatura(c) not in falhas
                       and not (em_curso and c in atual["arquivos"])]
            prontos, parados = separar_chatguru(prontos)
            novos_parados = [c for c in parados if assinatura(c) not in parados_avisados]
            if novos_parados:
                parados_avisados.update(assinatura(c) for c in novos_parados)
                texto = (f"Análise do ChatGuru desligada (MRMOTOS_CHATGURU_CSV=0): "
                         f"{', '.join(os.path.basename(c) for c in novos_parados)} ficou em raw/ sem processar")
                avisar(f"[vigia] {datetime.now():%H:%M:%S} {texto}")
                gravar_status(aviso_vigia={"texto": texto, "em": datetime.now().strftime("%Y-%m-%dT%H:%M:%S")})
            # Enviadas + recebidas viram um arquivo só; metade sem par espera a outra; CSV que não é
            # da exportação vai para raw/rejeitados/
            prontos, aguardando, avisos_par = _juntar.juntar(prontos, espera_par_s=ESPERA_PAR, avisar=avisar)
            rejeitados = [a for a in avisos_par if "raw/rejeitados" in a]
            if rejeitados:
                gravar_status(aviso_vigia={"texto": "; ".join(rejeitados), "em": datetime.now().strftime("%Y-%m-%dT%H:%M:%S")})
                avisos_par = [a for a in avisos_par if a not in rejeitados]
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
                pedido = tomar_pedido()   # "Atualizar agora" pedido pelo painel: esta rodada atende, com o limite dele

                def trabalho(arquivos=prontos, sigs=sigs, avisos=avisos_par, pedido=pedido):
                    leve = so_do_sellflux(arquivos)
                    resultado = (_rodar_pedido(pedido, arquivos, avisar, avisos, so_conversas=leve) if pedido
                                 else rodar_atualizacao(arquivos, avisar, avisos, so_conversas=leve))
                    if resultado is False:
                        rodada = frozenset(os.path.basename(c) for c in arquivos)
                        falhas.update({s: rodada for c, s in sigs.items() if os.path.exists(c)})

                atual["arquivos"] = prontos
                atual["thread"] = threading.Thread(target=trabalho, daemon=True)
                atual["thread"].start()
            elif not em_curso and (pedida := atender_pedido(avisar)) is not None:
                atual["arquivos"] = []
                atual["thread"] = pedida
            elif not em_curso:
                checar_estoque_diario(avisar)
                comparar_banco_diario(avisar)
                comparar_rodada_diario(avisar)
                # Conversa do SellFlux parada há 30 min: rodada leve, sem arquivo novo, para a IA classificá-la.
                # Leitura que falhou também (no máximo 1x por hora): o painel passa a mostrar "não consegui consultar"
                if precisa_rodada_leve(checar_sellflux(avisar)):
                    atual["arquivos"] = []
                    atual["thread"] = threading.Thread(target=rodar_atualizacao, args=([], avisar, None, True), daemon=True)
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
