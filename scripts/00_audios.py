# -*- coding: utf-8 -*-
"""
00_audios.py — Fase 0: baixa e transcreve os áudios das conversas.

Os links de mídia da exportação do ChatGuru EXPIRAM 10 MINUTOS depois que o relatório
é gerado. Por isso este script roda antes de tudo (o atualizar.py já faz isso):

    1. Exporte o relatório de Mensagens no ChatGuru
    2. Coloque o CSV em raw/ e rode `python atualizar.py` em seguida

Etapas:
    baixar       lê os CSVs de raw/, baixa os áudios ainda válidos para dados/audios/
    transcrever  manda os áudios baixados e ainda não transcritos para o Gemini;
                 resultado em dados/transcricoes.json (chave = nome do arquivo do áudio)

O 02_classificar_ia.py usa as transcrições no lugar de "[áudio]" ao montar a conversa.

Uso:
    python 00_audios.py                 # baixa (raw/) e transcreve
    python 00_audios.py --so-baixar
    python 00_audios.py --so-transcrever
    python 00_audios.py --estimar       # quantos áudios pendentes, sem chamar a API
"""

import argparse
import csv
import importlib.util
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
import operacao_local
import midia_segura
import armazem  # transcrições também no dados/painel.db (spec 016, etapa 7b; chave MRMOTOS_PAINEL_RODADA)
RAW_DIR = os.path.join(BASE_DIR, "raw")
AUDIOS_DIR = os.path.join(BASE_DIR, "dados", "audios")
TRANSCRICOES_PATH = os.path.join(BASE_DIR, "dados", "transcricoes.json")

MODELO = "gemini-3.8-flash"
DOWNLOADS_PARALELOS = 16
TRANSCRICOES_PARALELAS = 8
TENTATIVAS = 5

PROMPT_TRANSCRICAO = (
    "Transcreva este áudio de WhatsApp (português do Brasil) de forma literal, sem resumir nem comentar. "
    "Responda apenas com a transcrição. Se não houver fala compreensível, responda exatamente: [sem fala]"
)

# Reaproveita a leitura tolerante de CSV do pré-processamento (Excel, ';', Windows-1252)
_spec = importlib.util.spec_from_file_location("pre", os.path.join(os.path.dirname(__file__), "01_preprocessar.py"))
_pre = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_pre)


def chave_audio(link):
    """Nome do arquivo no link, sem a assinatura: estável entre exportações e único por mensagem.
    O link de mídia do Instagram (SellFlux) não tem nome de arquivo (lookaside.fbsbx.com/ig_messaging_cdn/?asset_id=…):
    vale o asset_id. Sem isso, todos os áudios do Instagram teriam a mesma chave vazia. Igual no 02.
    O nome também vira caminho de arquivo: fora do padrão seguro (barra invertida, "..") a chave fica vazia e o
    link não é baixado (auditoria P-01, 01/11/2026)."""
    nome = (link or "").split("?")[0].rsplit("/", 1)[-1]
    if not nome:
        m = re.search(r"[?&]asset_id=(\d+)", link or "")
        nome = f"ig_{m.group(1)}" if m else ""
    return nome if midia_segura.nome_seguro(nome) else ""


def expira_em(link):
    """Momento em que o link assinado deixa de valer (X-Amz-Date + X-Amz-Expires)."""
    d = re.search(r"X-Amz-Date=(\d{8}T\d{6})Z", link or "")
    e = re.search(r"X-Amz-Expires=(\d+)", link or "")
    if not d or not e:
        return None
    return datetime.strptime(d.group(1), "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc) + timedelta(seconds=int(e.group(1)))


def carregar_json(path):
    return armazem.ler_rodada(path, {})


def salvar_json(path, dados):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    armazem.acertar_rodada(path, dados)


# ──────────────────────────────────────────────
# DOWNLOAD
# ──────────────────────────────────────────────

def links_de_audio_em_raw():
    links = {}
    for caminho in _pre.arquivos_raw():   # respeita MRMOTOS_ARQUIVOS_RAW (só os arquivos da rodada)
        encoding, delim = _pre.detectar_formato(caminho)
        with open(caminho, "r", encoding=encoding, newline="") as f:
            for row in csv.DictReader(f, delimiter=delim):
                link = (row.get("Link") or "").strip()
                if (row.get("Tipo") or "").strip() == "audio" and link and chave_audio(link)                         and midia_segura.host_permitido(link):
                    links[chave_audio(link)] = link
    return links


def baixar_um(chave, link):
    """Só host conhecido, nome preso a dados/audios, tamanho e tipo conferidos (midia_segura)."""
    destino = midia_segura.caminho_na_pasta(AUDIOS_DIR, chave)
    dados = midia_segura.baixar(link, timeout=60)
    parcial = f"{destino}.{os.getpid()}.part"   # a vigia pode baixar ao mesmo tempo que o atualizar.py
    with open(parcial, "wb") as f:
        f.write(dados)
    os.replace(parcial, destino)
    return len(dados)


def baixar():
    os.makedirs(AUDIOS_DIR, exist_ok=True)
    links = links_de_audio_em_raw()
    pendentes = {k: v for k, v in links.items() if not os.path.exists(os.path.join(AUDIOS_DIR, k))}
    print(f"\n[>] Áudios nos CSVs de raw/: {len(links):,} | já baixados: {len(links) - len(pendentes):,} | a baixar: {len(pendentes):,}")
    if not pendentes:
        return

    # Validade por link: um CSV antigo esquecido em raw/ não pode impedir o download dos novos
    agora = datetime.now(timezone.utc)
    vencidos = {k for k, v in pendentes.items() if expira_em(v) and expira_em(v) <= agora}
    pendentes = {k: v for k, v in pendentes.items() if k not in vencidos}
    if vencidos:
        print(f"   ⚠️  {len(vencidos):,} link(s) já expiraram (valem 10 min após a exportação). Para esses, exporte de novo.")
    validades = [expira_em(v) for v in pendentes.values() if expira_em(v)]
    if validades:
        restante = (min(validades) - agora).total_seconds()
        print(f"   ⏱️  Links válidos por mais ~{int(restante // 60)} min {int(restante % 60)} s")

    ok = falhas = 0
    expirados = len(vencidos)
    total_bytes = 0
    inicio = time.time()
    with ThreadPoolExecutor(DOWNLOADS_PARALELOS) as ex:
        futuros = {ex.submit(baixar_um, k, v): k for k, v in pendentes.items()}
        for i, fut in enumerate(as_completed(futuros), 1):
            try:
                total_bytes += fut.result()
                ok += 1
            except urllib.error.HTTPError as e:
                corpo = e.read()[:200].decode("utf-8", "replace")
                if "expired" in corpo.lower():
                    expirados += 1
                else:
                    falhas += 1
            except Exception:
                falhas += 1
            if i % 200 == 0:
                print(f"   ... {i:,}/{len(pendentes):,}")
    print(f"   [OK] {ok:,} baixados ({total_bytes / 1e6:.1f} MB em {time.time() - inicio:.0f} s)"
          + (f" | {expirados:,} expirados" if expirados else "") + (f" | {falhas:,} falhas" if falhas else ""))
    if expirados:
        print("   ⚠️  Parte dos links expirou antes do download. Para esses, exporte de novo só os áudios do período.")
    return expirados


# ──────────────────────────────────────────────
# TRANSCRIÇÃO
# ──────────────────────────────────────────────

def tipo_do_audio(dados):
    """Tipo do áudio pelos primeiros bytes. O do WhatsApp é OGG; o do Instagram (SellFlux) chega sem extensão e
    costuma ser MP3 ou MP4. Desconhecido: OGG, como sempre foi."""
    if dados[:3] == b"ID3" or dados[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return "audio/mpeg"
    if dados[4:8] == b"ftyp":
        return "audio/mp4"
    return "audio/ogg"


def eh_audio_baixado(nome):
    """Áudio do WhatsApp (.ogg) ou do Instagram ('ig_<asset_id>', sem extensão). O ponto deixa de fora o download
    em andamento ('<nome>.<pid>.part')."""
    return nome.lower().endswith(".ogg") or (nome.startswith("ig_") and "." not in nome)


def transcrever_um(client, chave):
    if os.environ.get('MRMOTOS_SEM_IA') == '1':
        raise RuntimeError('Chamadas à IA bloqueadas por MRMOTOS_SEM_IA=1.')
    from google.genai import errors, types
    with open(os.path.join(AUDIOS_DIR, chave), "rb") as f:
        audio = f.read()
    tipo = tipo_do_audio(audio)
    config = types.GenerateContentConfig(thinking_config=types.ThinkingConfig(thinking_level="low"), max_output_tokens=4096)
    for tentativa in range(1, TENTATIVAS + 1):
        inicio = time.monotonic()
        try:
            resp = client.models.generate_content(
                model=MODELO,
                contents=[types.Part.from_bytes(data=audio, mime_type=tipo), PROMPT_TRANSCRICAO],
                config=config,
            )
            texto = (resp.text or "").strip()
            u = resp.usage_metadata
            operacao_local.registrar_uso('audio', MODELO,
                                        {'entrada': (u.prompt_token_count or 0) if u else 0,
                                         'saida': (u.candidates_token_count or 0) + (u.thoughts_token_count or 0)} if u else {},
                                        'valida' if texto else 'invalida', tentativa=tentativa,
                                        duracao_ms=round((time.monotonic() - inicio) * 1000))
            return texto, (u.prompt_token_count or 0) if u else 0, ((u.candidates_token_count or 0) + (u.thoughts_token_count or 0)) if u else 0
        except errors.APIError as e:
            operacao_local.registrar_uso('audio', MODELO, {}, 'erro', tentativa=tentativa,
                                        codigo_http=e.code, duracao_ms=round((time.monotonic() - inicio) * 1000))
            # 400/401/403/404 são erro de configuração; 402 é falta de crédito na conta (Google AI Studio →
            # Billing). Nenhum dos dois se resolve tentando de novo — repetir só perde 10 a 120s por vez, à toa.
            if e.code in (400, 401, 402, 403, 404) or tentativa == TENTATIVAS:
                raise
            m = re.search(r"retry in ([\d.]+)s", str(e))
            time.sleep(float(m.group(1)) + 1 if m else min(60, 5 * 2 ** (tentativa - 1)))
        except Exception:
            operacao_local.registrar_uso('audio', MODELO, {}, 'erro', tentativa=tentativa,
                                        duracao_ms=round((time.monotonic() - inicio) * 1000))
            raise


def transcrever(estimar=False):
    cache = carregar_json(TRANSCRICOES_PATH)
    arquivos = sorted(n for n in os.listdir(AUDIOS_DIR) if eh_audio_baixado(n)) if os.path.isdir(AUDIOS_DIR) else []
    pendentes = [a for a in arquivos if a not in cache]
    tamanho = sum(os.path.getsize(os.path.join(AUDIOS_DIR, a)) for a in pendentes)
    # OGG/Opus de WhatsApp ≈ 2 KB por segundo; Gemini cobra 32 tokens por segundo de áudio
    segundos = tamanho / 2000
    print(f"\n[>] Áudios baixados: {len(arquivos):,} | transcritos: {len(arquivos) - len(pendentes):,} | pendentes: {len(pendentes):,}"
          f" (~{segundos / 60:.0f} min de áudio, ~{segundos * 32 / 1e6:.2f}M tokens)")
    if estimar or not pendentes:
        return 0

    if not (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")):
        sys.exit("Defina a variável GEMINI_API_KEY para transcrever.")
    from google import genai
    client = genai.Client()

    ok = falhas = tok_in = tok_out = 0
    with ThreadPoolExecutor(TRANSCRICOES_PARALELAS) as ex:
        futuros = {ex.submit(transcrever_um, client, a): a for a in pendentes}
        for i, fut in enumerate(as_completed(futuros), 1):
            chave = futuros[fut]
            try:
                texto, ti, to = fut.result()
                if not texto:
                    raise ValueError('Resposta de transcrição vazia; áudio permanece pendente.')
                cache[chave] = {"texto": texto, "modelo": MODELO, "transcrito_em": datetime.now().strftime("%Y-%m-%dT%H:%M")}
                tok_in += ti
                tok_out += to
                ok += 1
            except Exception as e:
                falhas += 1
                print(f"   {chave}: {str(e)[:150]}")
            if i % 50 == 0:
                salvar_json(TRANSCRICOES_PATH, cache)
                print(f"   ... {i:,}/{len(pendentes):,}")
    salvar_json(TRANSCRICOES_PATH, cache)
    print(f"   [OK] {ok:,} transcritos, {falhas:,} falhas | tokens: {tok_in:,} entrada, {tok_out:,} saída → {TRANSCRICOES_PATH}")
    if falhas:
        print("   ⚠️  Os áudios que falharam continuam pendentes: a próxima atualização tenta de novo.")
    return falhas


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')   # console/arquivo do Windows em cp1252
    ap = argparse.ArgumentParser(description="Baixa e transcreve os áudios das conversas")
    ap.add_argument("--so-baixar", action="store_true")
    ap.add_argument("--so-transcrever", action="store_true")
    ap.add_argument("--estimar", action="store_true")
    args = ap.parse_args()

    print("=" * 60)
    print("FASE 0: ÁUDIOS (download + transcrição)")
    print("=" * 60)
    expirados = falhas = 0
    if not args.so_transcrever and not args.estimar:
        expirados = baixar() or 0
    if not args.so_baixar:
        falhas = transcrever(estimar=args.estimar) or 0
    # Avisos que o atualizar.py mostra no painel: 2 = parte dos links venceu antes do download,
    # 3 = parte das transcrições falhou (fica para a próxima rodada)
    if expirados:
        sys.exit(2)
    if falhas:
        sys.exit(3)


if __name__ == "__main__":
    main()
