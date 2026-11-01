# -*- coding: utf-8 -*-
"""
00a_juntar_exportacoes.py — junta as duas metades da exportação do ChatGuru num arquivo só.

O ChatGuru exporta o relatório de Mensagens em dois arquivos: um só com as mensagens ENVIADAS
(vendedores e robô) e outro só com as RECEBIDAS (clientes). Processar um sem o outro deixa as
conversas pela metade: quem falou por último, tempo de resposta e a classificação da IA erram
(e a IA ainda cobra duas vezes quando a outra metade chega). Esta etapa:

    1. identifica cada CSV de raw/ pelo conteúdo: "enviadas" (nenhuma mensagem de cliente),
       "recebidas" (só de clientes) ou "completa" (as duas, formato antigo);
    2. forma os pares enviadas + recebidas pela hora da exportação (até 30 min de diferença);
    3. grava um arquivo único em raw/, ordenado pelo contato (coluna C, "Nº do Chat") e pela hora
       em que a mensagem foi criada (coluna G, "Criado em"). No mesmo segundo, a mensagem do
       cliente vem antes da do vendedor;
    4. guarda os dois originais em csv_processados/originais/ (o pipeline não lê essa pasta).

    python 00a_juntar_exportacoes.py     # o atualizar.py já roda; a vigia usa juntar() direto

Arquivo completo passa sem mudança. Metade sem par: a vigia espera alguns minutos pela outra
(baixando já os áudios, que vencem em 10 min); rodando à mão, segue sozinha com um aviso.
CSV que não é o relatório de Mensagens (ex.: a fila exportada pelo próprio painel, se o navegador
baixa direto em raw/) vai para raw/rejeitados/ com um aviso, em vez de derrubar a rodada.
"""

import csv
import importlib.util
import os
import re
import shutil
import sys
import time
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW_DIR = os.path.join(BASE_DIR, "raw")
ORIGINAIS_DIR = os.path.join(BASE_DIR, "csv_processados", "originais")
REJEITADOS_DIR = os.path.join(RAW_DIR, "rejeitados")
JANELA_PAR_S = 30 * 60   # enviadas e recebidas da mesma exportação saem com segundos de diferença

# Reaproveita a leitura tolerante de CSV e as regras do pré-processamento
_spec = importlib.util.spec_from_file_location("pre", os.path.join(os.path.dirname(os.path.abspath(__file__)), "01_preprocessar.py"))
_pre = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_pre)

RE_HORA_NO_NOME = re.compile(r"(\d{4}-\d{2}-\d{2})T(\d{2})h(\d{2})m(\d{2})s")
_tipos = {}   # (caminho, tamanho, data) → tipo: a vigia pergunta de novo a cada volta enquanto espera o par


def ler(caminho):
    encoding, delimitador = _pre.detectar_formato(caminho)
    with open(caminho, "r", encoding=encoding, newline="") as f:
        leitor = csv.DictReader(f, delimiter=delimitador)
        return list(leitor.fieldnames or []), list(leitor)


def tipo_exportacao(caminho):
    """'enviadas', 'recebidas', 'completa' ou 'outro' (sem as colunas do ChatGuru ou sem mensagens).
    O arquivo do leitor do SellFlux (scripts/00s_sellflux.py) já sai completo: uma conversa nova só com mensagens
    do cliente não pode ficar esperando um par que nunca vem."""
    if os.path.basename(caminho).startswith("SellFlux_"):
        return "completa"
    st = os.stat(caminho)
    chave = (caminho, st.st_size, st.st_mtime)
    if chave not in _tipos:
        try:
            cabecalho, linhas = ler(caminho)
        except (UnicodeDecodeError, csv.Error, IndexError):
            cabecalho, linhas = [], []   # nem é um CSV legível
        validas = [l for l in linhas if (l.get("Chat_ID") or "").strip()]
        if any(c not in cabecalho for c in _pre.COLUNAS_OBRIGATORIAS) or not validas:
            tipo = "outro"
        else:
            clientes = sum(_pre.is_lead_message(l) for l in validas)
            tipo = "recebidas" if clientes == len(validas) else "enviadas" if clientes == 0 else "completa"
        _tipos[chave] = tipo
    return _tipos[chave]


def hora_no_nome(caminho):
    """Hora da exportação que o ChatGuru põe no nome (…_2026-09-22T21h16m57s.csv), se houver."""
    m = RE_HORA_NO_NOME.search(os.path.basename(caminho))
    return datetime.strptime(f"{m.group(1)} {m.group(2)}:{m.group(3)}:{m.group(4)}", "%Y-%m-%d %H:%M:%S") if m else None


def distancia_s(a, b):
    """Segundos entre as exportações: pela hora no nome quando os dois têm; senão, pela data do arquivo."""
    ha, hb = hora_no_nome(a), hora_no_nome(b)
    if ha and hb:
        return abs((ha - hb).total_seconds())
    return abs(os.path.getmtime(a) - os.path.getmtime(b))


def formar_pares(enviadas, recebidas):
    """Pares mais próximos primeiro, cada arquivo em um par só."""
    candidatos = sorted((distancia_s(e, r), e, r) for e in enviadas for r in recebidas if distancia_s(e, r) <= JANELA_PAR_S)
    pares, usados = [], set()
    for _, e, r in candidatos:
        if e not in usados and r not in usados:
            pares.append((e, r))
            usados |= {e, r}
    return pares


def ordem(linha):
    """Coluna C (contato, só os dígitos) e coluna G (criada em); no mesmo segundo, cliente antes do vendedor."""
    numero = re.sub(r"\D", "", linha.get("Nº do Chat") or "")
    quando = _pre.parse_datetime(linha.get("Criado em")) or datetime.max
    return numero, quando, 0 if _pre.is_lead_message(linha) else 1


def livre(caminho):
    """Mesmo nome com sufixo, se já existir um arquivo com esse nome."""
    base, ext = os.path.splitext(caminho)
    n = 2
    while os.path.exists(caminho):
        caminho = f"{base}_{n}{ext}"
        n += 1
    return caminho


def gravar_juntado(enviadas, recebidas):
    cab_e, linhas_e = ler(enviadas)
    cab_r, linhas_r = ler(recebidas)
    cabecalho = cab_e + [c for c in cab_r if c not in cab_e]
    linhas = sorted(linhas_e + linhas_r, key=ordem)   # sort estável: empates totais mantêm a ordem dos arquivos

    horas = [h for h in (hora_no_nome(enviadas), hora_no_nome(recebidas)) if h]
    hora = max(horas) if horas else datetime.now()
    destino = livre(os.path.join(os.path.dirname(recebidas), f"ChatGuru_messages_juntado_{hora:%Y-%m-%dT%Hh%Mm%Ss}.csv"))
    parcial = destino + ".parcial"   # não termina em .csv: a vigia só enxerga o arquivo pronto
    with open(parcial, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cabecalho, extrasaction="ignore")
        w.writeheader()
        w.writerows(linhas)
    os.replace(parcial, destino)

    # Originais saem de raw/ só depois do arquivo juntado pronto (se algo falhar aqui, a deduplicação
    # do 01_preprocessar descarta as mensagens repetidas entre o juntado e os originais)
    os.makedirs(ORIGINAIS_DIR, exist_ok=True)
    for original in (enviadas, recebidas):
        shutil.move(original, livre(os.path.join(ORIGINAIS_DIR, os.path.basename(original))))
    return destino, len(linhas_e), len(linhas_r)


def rejeitar(caminho):
    """Tira de raw/ um CSV que não é o relatório de Mensagens: sem isso, ele faria o pré-processamento
    abortar e levaria junto as exportações válidas da mesma rodada."""
    os.makedirs(REJEITADOS_DIR, exist_ok=True)
    destino = livre(os.path.join(REJEITADOS_DIR, os.path.basename(caminho)))
    shutil.move(caminho, destino)
    return destino


def juntar(arquivos, espera_par_s=0, avisar=print):
    """Junta os pares e diz o que já pode ser processado.

    Retorna (prontos, aguardando, avisos):
      prontos    arquivos para o pipeline (juntados, completos e metades sem par já liberadas)
      aguardando metades sem par há menos de espera_par_s segundos (a vigia espera a outra)
      avisos     metades liberadas sozinhas e arquivos rejeitados
    """
    por_tipo = {"enviadas": [], "recebidas": [], "completa": [], "outro": []}
    for a in arquivos:
        por_tipo[tipo_exportacao(a)].append(a)

    prontos, aguardando, avisos = list(por_tipo["completa"]), [], []
    for a in por_tipo["outro"]:
        rejeitar(a)
        aviso = (f"{os.path.basename(a)} não é o relatório de Mensagens do ChatGuru (ou está vazio): "
                 "movido para raw/rejeitados/")
        avisar(f"   ⚠️  {aviso}")
        avisos.append(aviso)
    usados = set()
    for e, r in formar_pares(por_tipo["enviadas"], por_tipo["recebidas"]):
        destino, n_e, n_r = gravar_juntado(e, r)
        avisar(f"   🔗 {os.path.basename(e)} (enviadas, {n_e:,}) + {os.path.basename(r)} (recebidas, {n_r:,})"
               f"\n      → {os.path.basename(destino)} ({n_e + n_r:,} mensagens, por contato e hora)")
        prontos.append(destino)
        usados |= {e, r}

    agora = time.time()
    for a in por_tipo["enviadas"] + por_tipo["recebidas"]:
        if a in usados:
            continue
        if agora - os.path.getmtime(a) < espera_par_s:
            aguardando.append(a)
            continue
        tipo = tipo_exportacao(a)
        falta = "recebidas" if tipo == "enviadas" else "enviadas"
        avisos.append(f"{os.path.basename(a)} só tem mensagens {tipo}; o arquivo de {falta} não chegou (processado sozinho)")
        prontos.append(a)
    return prontos, aguardando, avisos


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    print("=" * 60)
    print("FASE 0a: JUNTAR ENVIADAS + RECEBIDAS")
    print("=" * 60)
    arquivos = _pre.arquivos_raw()
    if not arquivos:
        print("   Nenhum CSV em raw/.")
        return
    for a in arquivos:
        print(f"   {os.path.basename(a)}: {tipo_exportacao(a)}")
    prontos, _, avisos = juntar(arquivos, avisar=lambda m: None)
    for aviso in avisos:
        print(f"   ⚠️  {aviso}")
    print(f"   [OK] {len(prontos)} arquivo(s) para processar")
    if avisos:
        sys.exit(2)   # avisos acima (o atualizar.py chama juntar() direto e mostra cada um no painel)


if __name__ == "__main__":
    main()
