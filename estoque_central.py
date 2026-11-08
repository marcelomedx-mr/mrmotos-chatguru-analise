# -*- coding: utf-8 -*-
"""
estoque_central.py — a central de estoque: uma leitura só para todas as pontas.

A fonte é o banco do sistema de Dossiê (outra pasta, outro programa), que já junta o site (listagem
sem cache, preço, foto) com os alertas do RevendaMais (entrada, venda, devolução). Aqui ele é lido
SOMENTE LEITURA e vira um retrato que alimenta:

  - o painel (scripts/03 → data.js, e ao vivo por /api/estoque no servidor.py);
  - o botão do dossiê aprovado (o PDF só sai se o Dossiê o aponta como aprovado e o arquivo confere);
  - o arquivo de contexto de estoque para conversas com IA (dados/contexto_estoque.md).

Cuidados que não são opcionais:
  - o pacote `dossie` nunca é importado (ele abre o banco para escrita, migra o esquema e carrega o .env);
  - conexão curta (abrir, ler, fechar): leitor parado segura a manutenção do banco do Dossiê;
  - nenhum arquivo do Dossiê fica aberto (no Windows isso faz o Dossiê falhar ao regravar): lê tudo de uma vez;
  - do RevendaMais só saem dados do veículo (modelo, ano, cor, km, dia). Placa e número do veículo no
    RevendaMais nunca entram no retrato; cliente, vendedor e valores o Dossiê nem guarda.

Pasta do Dossiê: variável MRMOTOS_DOSSIE_DIR (padrão: "@MR Motos - Dossiê" ao lado deste projeto).

De onde vem o retrato (etapa 3 do ../DADOS.md: o dono do estoque publica, o painel não abre o banco dele):
  MRMOTOS_ESTOQUE_FONTE=api    lê GET /api/estoque do Dossiê (MRMOTOS_DOSSIE_URL, padrão http://127.0.0.1:8765).
                               Se a rota falhar, usa o último retrato gravado em dados/estoque_central.json,
                               marcado "erro" e com o aviso "não consegui consultar o Dossiê às HH:MM".
  MRMOTOS_ESTOQUE_FONTE=banco  (padrão até a troca ir para a produção) lê o banco do Dossiê, como sempre.
                               É também o caminho para voltar atrás.

De onde vem o histórico (dias no site, preços, saídas; specs/012-dados-unificados, item 1b: um leitor do site só):
  MRMOTOS_ESTOQUE_HISTORICO_FONTE=dossie  o Dossiê guarda o histórico e o publica em GET /api/estoque/historico,
                               no mesmo formato do dados/estoque_historico.json. O 00b deixa de ler o site: só copia a
                               rota para dados/estoque_historico_dossie.json (o servidor também, a cada 15 min). Se a
                               rota falhar, vale a última cópia, com o aviso "não consegui consultar o histórico do
                               Dossiê às HH:MM". O estoque.json e o estoque_historico.json daqui ficam parados, intactos.
  sem a variável (ou outro valor)  como antes: o 00b lê o site e grava estoque.json e estoque_historico.json.
  A chave é lida a cada uso, primeiro do registro do Windows (onde o setx grava) e depois do ambiente: ligar e voltar
  atrás com setx valem na próxima leitura, sem reiniciar o painel.
"""

import hashlib
import json
import os
import re
import sqlite3
import sys
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

BASE = os.path.dirname(os.path.abspath(__file__))
VERSAO = 1
VERSOES_ACEITAS = (1, 2)   # 2: o Dossiê manda o código da moto (MR21001), specs/004-codigo-moto
SAIDAS_DIAS = 180   # saídas desse período entram no painel (giro, arquivo)
MOTIVOS = {"vendida": "venda", "devolvida": "devolucao"}
FORA = ("vendida", "devolvida", "fora_do_site")
RE_SLUG = re.compile(r"^[a-z0-9-]{1,120}$")
RE_ANOS = re.compile(r"\b((?:19|20)\d{2})\s*/\s*((?:19|20)\d{2})\b")

# Colunas lidas; a que faltar no banco (versão antiga do Dossiê) vira None em vez de derrubar a leitura.
# alertas_rm.placa fica de fora de propósito.
CAMPOS_MOTO = ("slug", "url", "titulo", "marca", "preco", "thumb", "status", "no_site", "visto_site_em",
               "criado_em", "atualizado_em", "aprovado_em", "pdf_aprovado", "aprovado_hash")
CAMPOS_ALERTA = ("id", "rm_id", "tipo", "data", "quando", "veiculo", "ano", "cor", "km", "slug", "estado")

_aprovados = {}   # (slug, hash do PDF aprovado) -> (texto de envio, preço aprovado): o aprovado.json só é lido 1x por versão


class DossieIndisponivel(Exception):
    """O PDF pedido não pode ser entregue. codigo: invalido | ausente | nao_aprovado | arquivo | alterado."""

    def __init__(self, codigo, mensagem):
        super().__init__(mensagem)
        self.codigo = codigo


def pasta_dossie():
    return os.environ.get("MRMOTOS_DOSSIE_DIR") or os.path.join(os.path.dirname(BASE), "@MR Motos - Dossiê")


def ler_json(caminho):
    try:
        with open(caminho, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _abrir(caminho_db):
    con = sqlite3.connect(Path(caminho_db).resolve().as_uri() + "?mode=ro", uri=True, timeout=3)
    con.row_factory = sqlite3.Row
    return con


def _ler(con, tabela, campos):
    """Linhas da tabela só com os campos pedidos; coluna ausente vem None, tabela ausente vem []."""
    colunas = {c[1] for c in con.execute(f"PRAGMA table_info({tabela})")}
    if not colunas:
        return []
    lista = ", ".join(c if c in colunas else f"NULL AS {c}" for c in campos)
    return [dict(linha) for linha in con.execute(f"SELECT {lista} FROM {tabela}")]


def _ordem(a):
    return (a["data"] or "", a["quando"] or "", a["id"] or 0)


def _milhar(n):
    return f"{int(n):,}".replace(",", ".")


def _reais(valor):
    """84900.0 -> 'R$ 84.900,00' (o formato do site)."""
    return "R$ " + f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") if valor else ""


def _versao_aprovada(pasta, moto):
    """(texto de envio, preço) da versão aprovada. O texto é o mesmo que o painel do Dossiê prepara em
    "Preparar envio"; o preço serve para avisar quando o site já mostra outro valor."""
    chave = (moto["slug"], moto["aprovado_hash"] or moto["aprovado_em"])
    if chave not in _aprovados:
        try:
            dados = json.loads((Path(pasta) / "motos" / moto["slug"] / "aprovado.json").read_bytes())["dados"]
            _aprovados[chave] = (
                f"Olá! Segue o dossiê da {dados['marca']} {dados['modelo']} {dados['ano']}.\n"
                f"Quilometragem: {_milhar(dados['km'])} km. Preço: R$ {_milhar(dados['preco'])}.\n"
                f"Fotos, informações e apresentação estão no PDF.\nAnúncio: {dados['links']['anuncio']}\n"
                "Posso ajudar com troca, financiamento ou uma visita à MR Motos?", float(dados["preco"]))
        except (OSError, ValueError, KeyError, TypeError):
            return None, None   # arquivo sendo regravado ou incompleto: tenta de novo na próxima leitura
    return _aprovados[chave]


def _aprovado_em_disco(pasta, moto):
    """Dossiê que pode ser oferecido: aprovado, moto no site e PDF na raiz de saida/ (subpastas são arquivo morto)."""
    nome = moto["pdf_aprovado"]
    return bool(moto["status"] == "aprovado" and moto["no_site"] and nome and os.path.basename(nome) == nome
                and os.path.isfile(os.path.join(pasta, "saida", nome)))


# ──────────────────────────────────────────────
# RETRATO: o que o Dossiê sabe do estoque agora
# ──────────────────────────────────────────────

class DossieSemResposta(OSError):
    """A rota /api/estoque do Dossiê não respondeu um retrato válido (OSError: quem chama já mantém a última leitura)."""


def fonte():
    return "api" if (os.environ.get("MRMOTOS_ESTOQUE_FONTE") or "").strip().lower() == "api" else "banco"


def url_dossie():
    return (os.environ.get("MRMOTOS_DOSSIE_URL") or "http://127.0.0.1:8765").rstrip("/")


CHAVES_RETRATO = ("versao", "gerado_em", "fontes", "motos", "faltam_no_site", "retirar_do_site", "saidas",
                  "vendas_rm", "devolucoes_rm", "fora_do_site", "cobertura_dossie")


def retrato_api(timeout=5):
    """O retrato publicado pelo Dossiê em GET /api/estoque. DossieSemResposta em qualquer falha."""
    try:
        with urllib.request.urlopen(url_dossie() + "/api/estoque", timeout=timeout) as r:
            dados = json.loads(r.read().decode("utf-8"))
    except (OSError, ValueError) as erro:   # urllib.error.URLError e timeout são OSError
        raise DossieSemResposta(f"o Dossiê não respondeu ({type(erro).__name__})") from None
    if not isinstance(dados, dict) or dados.get("versao") not in VERSOES_ACEITAS or any(k not in dados for k in CHAVES_RETRATO):
        raise DossieSemResposta("o Dossiê respondeu num formato que este painel não conhece")
    return dados


# ──────────────────────────────────────────────
# HISTÓRICO DO ESTOQUE: do site lido aqui (00b) ou da rota do Dossiê
# ──────────────────────────────────────────────

ARQUIVO_HISTORICO_DOSSIE = "estoque_historico_dossie.json"
VERSOES_HISTORICO = (1,)
HISTORICO_SEGUNDOS = 15 * 60   # o servidor recopia a rota no máximo a cada 15 min (o Dossiê lê o site a cada rodada)


def _registro(nome):
    """Valor gravado pelo setx (registro do usuário no Windows); None fora do Windows ou se não há.
    Com MRMOTOS_SEM_REGISTRO=1 (os testes, tests/conftest.py) só o ambiente vale, como em atualizar.variavel."""
    if sys.platform != "win32" or os.environ.get("MRMOTOS_SEM_REGISTRO") == "1":
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            return winreg.QueryValueEx(k, nome)[0]
    except OSError:
        return None


def _chave_viva(nome):
    """Primeiro o registro (o setx grava lá; um servidor já rodando não enxerga a mudança no próprio ambiente),
    depois o ambiente do processo. Assim ligar e voltar atrás valem sem reiniciar, mesmo se o servidor subiu com a
    variável no ambiente."""
    valor = _registro(nome)
    if valor is None:
        valor = os.environ.get(nome)
    return (valor or "").strip()


def fonte_historico():
    return "dossie" if _chave_viva("MRMOTOS_ESTOQUE_HISTORICO_FONTE").lower() == "dossie" else "site"


def historico_api(timeout=10):
    """O histórico publicado pelo Dossiê em GET /api/estoque/historico. DossieSemResposta em qualquer falha."""
    try:
        with urllib.request.urlopen(url_dossie() + "/api/estoque/historico", timeout=timeout) as r:
            dados = json.loads(r.read().decode("utf-8"))
    except (OSError, ValueError) as erro:
        raise DossieSemResposta(f"o Dossiê não respondeu o histórico ({type(erro).__name__})") from None
    if (not isinstance(dados, dict) or dados.get("versao") not in VERSOES_HISTORICO or not isinstance(dados.get("motos"), dict)
            or any(not isinstance(h, dict) or not h.get("primeira_vez") for h in dados["motos"].values())):
        raise DossieSemResposta("o Dossiê respondeu o histórico num formato que este painel não conhece")
    return dados


def _gravar_json(caminho, dados):
    """Grava ao lado e troca de uma vez (nome próprio por processo: o servidor e o 00b podem gravar juntos)."""
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    tmp = f"{caminho}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    os.replace(tmp, caminho)


def atualizar_historico_dossie(dados_dir, buscar=None):
    """Copia o histórico da rota do Dossiê para dados/estoque_historico_dossie.json. (True, mensagem) se copiou.

    Se a rota falha, a última cópia fica como estava, só marcada com a hora da falha (o painel avisa "não consegui
    consultar o histórico do Dossiê às HH:MM"); nunca vira histórico vazio."""
    caminho = os.path.join(dados_dir, ARQUIVO_HISTORICO_DOSSIE)
    agora = datetime.now()
    try:
        dados = (buscar or historico_api)()
    except DossieSemResposta as erro:
        anterior = ler_json(caminho)
        tem_copia = isinstance(anterior, dict) and isinstance(anterior.get("motos"), dict)
        if tem_copia:
            anterior.update(falhou_em=agora.strftime("%H:%M"), falhou_dia=agora.strftime("%Y-%m-%d"),
                            tentou_em=agora.strftime("%Y-%m-%dT%H:%M:%S"))
            _gravar_json(caminho, anterior)
        return False, f"{erro}; mantendo a última cópia do histórico" if tem_copia else f"{erro}; ainda não há cópia do histórico"
    dados = dict(dados, lido_em=agora.strftime("%Y-%m-%dT%H:%M"), tentou_em=agora.strftime("%Y-%m-%dT%H:%M:%S"),
                 falhou_em=None, falhou_dia=None)
    _gravar_json(caminho, dados)
    return True, f"{len(dados['motos'])} anúncios no histórico do Dossiê (atualizado em {dados.get('atualizado_em') or '—'})"


def garantir_historico_dossie(dados_dir, idade_max=HISTORICO_SEGUNDOS):
    """Para o servidor: recopia a rota se a última tentativa (certa ou não) tem mais de idade_max segundos.
    None quando não precisou tentar; senão, se copiou."""
    gravado = ler_json(os.path.join(dados_dir, ARQUIVO_HISTORICO_DOSSIE)) or {}
    try:
        tentou = datetime.strptime(gravado.get("tentou_em") or "", "%Y-%m-%dT%H:%M:%S").timestamp()
    except (TypeError, ValueError):
        tentou = 0
    if time.time() - tentou < idade_max:
        return None
    return atualizar_historico_dossie(dados_dir)[0]


def ler_historico(dados_dir):
    """(histórico no formato do estoque_historico.json, aviso ou None, fonte, lido em) pela fonte escolhida."""
    if fonte_historico() != "dossie":
        return ler_json(os.path.join(dados_dir, "estoque_historico.json")) or {}, None, "site", None
    gravado = ler_json(os.path.join(dados_dir, ARQUIVO_HISTORICO_DOSSIE))
    if not isinstance(gravado, dict) or not isinstance(gravado.get("motos"), dict):
        return {}, "o histórico do estoque ainda não foi lido do Dossiê", "dossie", None
    aviso = None
    if gravado.get("falhou_em"):
        quando = gravado["falhou_em"]
        if gravado.get("falhou_dia") and gravado["falhou_dia"] != datetime.now().strftime("%Y-%m-%d"):
            quando = f"{gravado['falhou_dia'][8:10]}/{gravado['falhou_dia'][5:7]} {quando}"
        aviso = f"não consegui consultar o histórico do Dossiê às {quando}"
    return gravado, aviso, "dossie", gravado.get("lido_em")


def retrato_reserva(motivo_hora=None):
    """O último retrato gravado (dados/estoque_central.json), marcado como leitura que falhou. None se não há."""
    gravado = ler_json(os.path.join(BASE, "dados", "estoque_central.json"))
    if not isinstance(gravado, dict) or gravado.get("versao") not in VERSOES_ACEITAS:
        return None
    hora = motivo_hora or datetime.now().strftime("%H:%M")
    gravado["fontes"] = dict(gravado.get("fontes") or {}, dossie="erro", falhou_em=hora,
                             aviso=f"não consegui consultar o Dossiê às {hora}")
    return gravado


def retrato(dossie_dir=None):
    """O retrato do estoque, pela fonte escolhida (fonte()).

    Banco: None se o Dossiê não está nesta máquina; sqlite3.Error se o banco não pôde ser lido.
    Rota: com `dossie_dir` (os scripts que gravam o retrato), falha vira DossieSemResposta e quem chama mantém a
    última leitura; sem `dossie_dir` (o servidor ao vivo), falha usa o retrato gravado, marcado "erro"."""
    if fonte() == "api":
        try:
            return retrato_api()
        except DossieSemResposta:
            reserva = None if dossie_dir else retrato_reserva()
            if reserva is None:
                raise
            return reserva
    return retrato_banco(dossie_dir)


def retrato_banco(dossie_dir=None):
    """Lê o banco do Dossiê e devolve o retrato do estoque. None se o Dossiê não está nesta máquina;
    sqlite3.Error se o banco não pôde ser lido (quem chama decide manter a última leitura)."""
    pasta = dossie_dir or pasta_dossie()
    caminho = os.path.join(pasta, "dados", "dossie.db")
    if not os.path.exists(caminho):
        return None
    con = _abrir(caminho)
    try:
        motos = _ler(con, "motos", CAMPOS_MOTO)
        tem_no_site = "no_site" in {c[1] for c in con.execute("PRAGMA table_info(motos)")}
        alertas = sorted(_ler(con, "alertas_rm", CAMPOS_ALERTA), key=_ordem)
        rodadas = _ler(con, "execucoes", ("inicio", "fim"))
    finally:
        con.close()

    for m in motos:
        if not tem_no_site:   # banco antigo: sem a coluna, está no site quem não saiu
            m["no_site"] = 0 if m["status"] in FORA else 1
    listado = max((m["visto_site_em"] for m in motos if m["visto_site_em"]), default=None)
    por_slug = {m["slug"]: m for m in motos}

    entrada_de, saida_de = {}, {}   # o alerta mais recente de cada tipo ligado à moto
    for a in alertas:
        if a["slug"] and a["tipo"] == "entrada" and a["estado"] != "ignorado":
            entrada_de[a["slug"]] = a
        elif a["slug"] and a["tipo"] in ("venda", "devolucao") and a["estado"] == "aplicado":
            saida_de[(a["slug"], a["tipo"])] = a

    disponiveis, saidas, retirar, fora_do_site = [], {}, [], []
    for m in motos:
        if not m["url"]:
            continue
        if m["status"] in MOTIVOS:
            motivo = MOTIVOS[m["status"]]
            alerta = saida_de.get((m["slug"], motivo))
            # Com alerta, vale o dia da operação no RevendaMais; sem ele, a saída foi marcada à mão no Dossiê
            dia = alerta["data"] if alerta else (m["atualizado_em"] or "")[:10]
            if not dia:
                continue
            entrada = entrada_de.get(m["slug"])
            saidas[m["url"]] = {"motivo": motivo, "data": dia, "fonte": "revendamais" if alerta else "painel",
                                "slug": m["slug"], "titulo": m["titulo"], "marca": m["marca"], "thumb": m["thumb"],
                                "entrada_rm": entrada and entrada["data"]}
            if listado and m["visto_site_em"] == listado:   # saiu do estoque, mas o site ainda anuncia
                retirar.append({"slug": m["slug"], "url": m["url"], "titulo": m["titulo"], "motivo": motivo,
                                "data": dia, "origem": saidas[m["url"]]["fonte"]})
        elif m["status"] == "fora_do_site" or not m["no_site"]:
            fora_do_site.append(m["url"])
        else:
            entrada = entrada_de.get(m["slug"])
            aprovado = _aprovado_em_disco(pasta, m)
            mensagem, preco_aprovado = _versao_aprovada(pasta, m) if aprovado else (None, None)
            disponiveis.append({
                "slug": m["slug"], "url": m["url"], "titulo": m["titulo"], "marca": m["marca"], "preco": m["preco"],
                "thumb": m["thumb"], "status": m["status"],
                "na_ultima_listagem": not listado or m["visto_site_em"] == listado,
                "criado_em": m["criado_em"], "entrada_rm": entrada and entrada["data"], "cor": entrada and entrada["cor"],
                "dossie": {"estado": "aprovado" if aprovado else "em_revisao",
                           "aprovado_em": m["aprovado_em"] if aprovado else None,
                           "mensagem": mensagem, "preco": preco_aprovado},
            })

    # Falta no site: o último alerta do veículo é uma entrada e não há moto disponível ligada a ele
    por_veiculo = {}
    for a in alertas:
        if a["rm_id"] is not None:
            por_veiculo.setdefault(a["rm_id"], []).append(a)
    faltam = []
    for grupo in por_veiculo.values():
        ultimo = grupo[-1]
        moto = por_slug.get(ultimo["slug"] or "")
        if ultimo["tipo"] != "entrada" or ultimo["estado"] == "ignorado" or (moto and moto["status"] not in FORA):
            continue
        anos = [a["ano"] for a in grupo if a["ano"]]
        faltam.append({
            "veiculo": max((a["veiculo"] or "" for a in grupo), key=len),
            "ano": next((x for x in reversed(anos) if "/" in x), anos[-1] if anos else None),
            "cor": next((a["cor"] for a in grupo if a["cor"]), None),
            "km": next((a["km"] for a in grupo if a["km"]), None),
            "entrada": ultimo["data"],
        })
    faltam.sort(key=lambda f: f["entrada"] or "", reverse=True)
    retirar.sort(key=lambda r: r["data"], reverse=True)
    # Todas as vendas lançadas no RevendaMais, inclusive as de motos que o Dossiê não chegou a cadastrar: é o total
    # de vendas da loja, para comparar com as vendas confirmadas no painel. Só modelo, ano e dia.
    def lancamentos(tipo):
        lista = [{"veiculo": a["veiculo"], "ano": a["ano"], "data": a["data"],
                  "url": por_slug[a["slug"]]["url"] if a["estado"] == "aplicado" and a["slug"] in por_slug else None}
                 for a in alertas if a["tipo"] == tipo and a["estado"] != "ignorado" and a["veiculo"] and a["data"]]
        lista.sort(key=lambda v: v["data"], reverse=True)
        return lista
    vendas = lancamentos("venda")
    # Devoluções lançadas no RevendaMais (moto consignada que voltou ao dono): mesma forma das vendas
    devolucoes = lancamentos("devolucao")

    return {
        "versao": VERSAO,
        "gerado_em": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "fontes": {"dossie": "ok", "site_listado_em": listado,
                   "alertas_ate": max((a["data"] for a in alertas if a["data"]), default=None),
                   "ultima_rodada_em": max((r["fim"] for r in rodadas if r["fim"]), default=None),
                   "ultima_rodada_inicio": max((r["inicio"] for r in rodadas if r["inicio"]), default=None)},
        "motos": disponiveis,
        "faltam_no_site": faltam,
        "retirar_do_site": retirar,
        "saidas": saidas,
        "vendas_rm": vendas,
        "devolucoes_rm": devolucoes,
        "fora_do_site": fora_do_site,
        "cobertura_dossie": {"aprovados": sum(1 for d in disponiveis if d["dossie"]["estado"] == "aprovado"),
                             "disponiveis": len(disponiveis)},
    }


def pdf_aprovado(slug, dossie_dir=None):
    """(nome do arquivo, bytes) do dossiê aprovado e vigente da moto; DossieIndisponivel em qualquer dúvida.

    Os bytes devolvidos são os mesmos que tiveram o hash conferido: o Dossiê pode arquivar o PDF entre
    a listagem e o clique, e o cliente não pode receber uma versão que deixou de valer."""
    if not isinstance(slug, str) or not RE_SLUG.fullmatch(slug):
        raise DossieIndisponivel("invalido", "Moto inválida.")
    pasta = dossie_dir or pasta_dossie()
    caminho = os.path.join(pasta, "dados", "dossie.db")
    if not os.path.exists(caminho):
        raise DossieIndisponivel("ausente", "O sistema de Dossiê não está disponível neste computador.")
    con = _abrir(caminho)
    try:
        moto = next((m for m in _ler(con, "motos", CAMPOS_MOTO) if m["slug"] == slug), None)
    finally:
        con.close()
    nome = (moto or {}).get("pdf_aprovado") or ""
    if not moto or moto["status"] != "aprovado" or not moto["no_site"] or not nome:
        raise DossieIndisponivel("nao_aprovado", "Esta moto não tem dossiê aprovado no momento.")
    saida = os.path.realpath(os.path.join(pasta, "saida"))
    arquivo = os.path.realpath(os.path.join(saida, nome))
    if os.path.basename(nome) != nome or not nome.lower().endswith(".pdf") or os.path.dirname(arquivo) != saida:
        raise DossieIndisponivel("arquivo", "O dossiê aprovado não foi encontrado.")
    try:
        conteudo = Path(arquivo).read_bytes()
    except OSError:
        raise DossieIndisponivel("arquivo", "O dossiê aprovado não foi encontrado.") from None
    if moto["aprovado_hash"] and hashlib.sha256(conteudo).hexdigest() != moto["aprovado_hash"]:
        raise DossieIndisponivel("alterado", "O dossiê mudou depois da aprovação; revise e aprove a versão atual no Dossiê.")
    return nome, conteudo


# ──────────────────────────────────────────────
# ESTOQUE DO PAINEL: retrato + leitura do site + histórico
# ──────────────────────────────────────────────

def _norm_url(u):
    """Normaliza o endereço para casar /produtos/ (site antigo/Dossiê) com /motos/ (site novo)."""
    return re.sub(r"^https?://mrmotos\.com\.br/(?:produtos|motos)/", "https://mrmotos.com.br/motos/", u or "").rstrip("/") + "/"


def _dias(de, ate):
    return (datetime.strptime(ate[:10], "%Y-%m-%d") - datetime.strptime(de[:10], "%Y-%m-%d")).days


def montar(dados_dir, central=None):
    """O bloco "estoque" do painel: a mesma forma no data.js (03) e em /api/estoque (servidor).

    Junta a leitura do site feita aqui (00b: estoque.json), o histórico (dias no site e preços) e o retrato do
    Dossiê (`central`; None = Dossiê ausente, vale só o site, como antes). A chave de tudo é o link do anúncio.
    None quando não há leitura nenhuma.

    Com MRMOTOS_ESTOQUE_HISTORICO_FONTE=dossie o painel não lê o site: as motos vêm só do retrato do Dossiê e o
    histórico da cópia da rota dele (ler_historico); estoque.json e estoque_historico.json daqui são ignorados."""
    historico, aviso_historico, fonte_hist, historico_lido_em = ler_historico(dados_dir)
    site = ler_json(os.path.join(dados_dir, "estoque.json")) if fonte_hist == "site" else None
    if site is None and not central:
        return None
    site, central = site or {}, central or {}
    inicio, hist = historico.get("inicio"), historico.get("motos") or {}
    fontes = central.get("fontes") or {}
    lido_site, listado = site.get("lido_em"), fontes.get("site_listado_em")
    # Quem leu o site por último manda em preço, nome e foto quando os dois conhecem a moto
    dossie_mais_novo = bool(listado) and (not lido_site or listado[:16] > lido_site[:16])
    reais = central.get("saidas") or {}
    reais_norm = {_norm_url(k): v for k, v in reais.items()}
    da_central = {_norm_url(m["url"]): m for m in central.get("motos") or [] if m.get("url")}
    fora = {_norm_url(u) for u in (central.get("fora_do_site") or [])}
    lido_em = max(filter(None, [lido_site, (listado or "")[:16]]), default=None)

    def completar(it, m):
        u_norm = _norm_url(it["url"])
        h = hist.get(it["url"]) or hist.get(u_norm) or hist.get(u_norm.replace("/motos/", "/produtos/"))
        if h:
            it["desde"] = h["primeira_vez"]
            it["desde_inicio"] = h["primeira_vez"] == inicio   # já estava na 1ª leitura: idade real é maior
            it["precos"] = h.get("precos", [])
            it["km"] = h.get("km")
            it["documentacao_ok"] = h.get("documentacao_ok")
        elif m:   # o site daqui ainda não viu: conta desde quando o Dossiê viu
            desde = (m.get("criado_em") or "")[:10] or None
            it.update(desde=desde, desde_inicio=False, km=None, documentacao_ok=None,
                      precos=[[desde, it["preco"]]] if desde and it.get("preco") else [])
        it["slug"] = m["slug"] if m else None
        it["codigo"] = m.get("codigo") if m else None   # retrato versão 2 do Dossiê
        it["cor"] = m.get("cor") if m else None
        it["entrada_rm"] = m.get("entrada_rm") if m else None
        it["dossie"] = m.get("dossie") if m else None
        return it

    itens, vistos = [], set()
    for it in site.get("itens", []):
        url = it["url"]
        u_norm = _norm_url(url)
        # Vendida ou devolvida (ou anúncio que o Dossiê já viu dar 404): não é estoque para oferecer a ninguém
        if u_norm in reais_norm or u_norm in fora or u_norm in vistos:
            continue
        vistos.add(u_norm)
        it, m = dict(it), da_central.get(u_norm)
        it["origem"] = "ambos" if m else "site"
        it["conferida"] = True
        if m and dossie_mais_novo:
            it["conferida"] = bool(m["na_ultima_listagem"])
            it["nome"] = m["titulo"] or it["nome"]
            it["imagem"] = m["thumb"] or it.get("imagem")
            if m["preco"]:
                it["preco"], it["preco_texto"] = m["preco"], _reais(m["preco"])
        itens.append(completar(it, m))
    for u_norm, m in da_central.items():
        if u_norm in vistos:
            continue
        vistos.add(u_norm)
        anos = RE_ANOS.search(m["titulo"] or "")
        itens.append(completar({
            "nome": m["titulo"], "marca": m["marca"],
            "ano_fabricacao": int(anos.group(1)) if anos else None, "ano_modelo": int(anos.group(2)) if anos else None,
            "preco": m["preco"], "preco_texto": _reais(m["preco"]), "url": m.get("url") or u_norm, "imagem": m["thumb"],
            # Só o Dossiê conhece: vale se a leitura dele é a mais nova e a moto estava nela
            "origem": "dossie", "conferida": dossie_mais_novo and bool(m["na_ultima_listagem"]),
        }, m))

    dia_ref = (lido_em or datetime.now().strftime("%Y-%m-%d"))[:10]
    limite = (datetime.strptime(dia_ref, "%Y-%m-%d") - timedelta(days=SAIDAS_DIAS)).strftime("%Y-%m-%d")
    saidas, em_saida = [], set()

    def saida(url, h, nome, sumiu_em):
        real = reais.get(url) or reais_norm.get(_norm_url(url))
        saiu_em = sumiu_em
        if real and (real["fonte"] == "revendamais" or not saiu_em):
            saiu_em = real["data"]   # dia da operação no RevendaMais vale mais que o dia em que o anúncio sumiu
        desde = h.get("primeira_vez")
        # /produtos/ (site antigo) e /motos/ (novo) são o mesmo anúncio: a moto sai uma vez só na lista
        if not saiu_em or _norm_url(url) in em_saida:
            return
        saiu_em = max(saiu_em, desde or saiu_em)   # anúncio republicado depois: sem idade negativa
        if saiu_em < limite:
            return
        em_saida.add(_norm_url(url))
        anos = RE_ANOS.search(nome or "")
        saidas.append({
            "url": url, "nome": nome, "marca": h.get("marca") or (real or {}).get("marca"),
            "ano_modelo": h.get("ano_modelo") or (int(anos.group(2)) if anos else None),
            "desde": desde, "desde_inicio": bool(desde) and desde == inicio, "saiu_em": saiu_em,
            "precos": h.get("precos", []), "km": h.get("km"),
            "motivo": real["motivo"] if real else None, "imagem": (real or {}).get("thumb"),
            "entrada_rm": (real or {}).get("entrada_rm"),
            "codigo": (real or {}).get("codigo"),   # retrato versão 2: o Gestor liga a venda pelo código
            # Anúncio fantasma: já não existia quando o histórico começou (só estava na listagem em cache do site)
            "artefato": bool(not real and desde and desde == inicio and not h.get("data_publicacao_site")
                             and _dias(desde, saiu_em) <= 2),
        })

    for url, h in hist.items():
        sumiu = h.get("ausente_desde") and h.get("ausente_ate") and h["ausente_ate"] > h["ausente_desde"]
        if sumiu and _norm_url(url) not in vistos:   # o Dossiê diz que está disponível: não saiu (a leitura daqui é que falhou)
            saida(url, h, h["nome"], h["ausente_desde"])
    for url, real in reais.items():
        saida(url, hist.get(url) or hist.get(_norm_url(url)) or {}, (hist.get(url) or hist.get(_norm_url(url)) or {}).get("nome") or real.get("titulo") or url, None)

    # Vendida/devolvida ainda anunciada: vale a leitura mais recente do site
    anunciadas = {_norm_url(it["url"]) for it in site.get("itens", [])}
    if anunciadas and not dossie_mais_novo:
        retirar = [{"slug": r.get("slug"), "url": url, "titulo": r.get("titulo"), "motivo": r["motivo"],
                    "data": r["data"], "origem": r["fonte"]} for url, r in reais.items() if _norm_url(url) in anunciadas]
        retirar.sort(key=lambda r: r["data"], reverse=True)
    else:
        retirar = central.get("retirar_do_site") or []

    return {
        "lido_em": lido_em, "fonte": site.get("fonte"), "itens": itens, "inicio_historico": inicio, "saidas": saidas,
        "saidas_conferidas_em": central.get("gerado_em"),
        "gerado_em": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "fontes": {"dossie": fontes.get("dossie") or "ausente", "site_listado_em": listado,
                   "alertas_ate": fontes.get("alertas_ate"), "ultima_rodada_em": fontes.get("ultima_rodada_em"),
                   "site_painel_em": lido_site,
                   "aviso": "; ".join(filter(None, [fontes.get("aviso"), aviso_historico])) or None,
                   # de onde vieram dias no site, preços e saídas: "site" (00b daqui) ou "dossie" (rota do Dossiê)
                   "historico": fonte_hist, "historico_lido_em": historico_lido_em,
                   "historico_atualizado_em": historico.get("atualizado_em")},
        "faltam_no_site": central.get("faltam_no_site") or [],
        "retirar_do_site": retirar,
        "vendas_rm": [v for v in central.get("vendas_rm") or [] if v["data"] >= limite],
        "devolucoes_rm": [v for v in central.get("devolucoes_rm") or [] if v["data"] >= limite],
        # Código da moto (retrato versão 2 do Dossiê): anúncios do site sem ligação certa e se os códigos já existem
        "codigos_ativos": bool(central.get("codigos_ativos")),
        "divergencias_codigo": central.get("divergencias_codigo") or [],
        "cobertura_dossie": {"aprovados": sum(1 for it in itens if (it.get("dossie") or {}).get("estado") == "aprovado"),
                             "disponiveis": len(itens)} if central else None,
    }


# ──────────────────────────────────────────────
# CONTEXTO PARA IA: o estoque em texto, sem dados pessoais
# ──────────────────────────────────────────────

def _dia_br(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}" + (f" {iso[11:16]}" if len(iso) > 10 else "") if iso else "—"


def contexto_md(estoque, procura=None):
    """Markdown curto com o estoque de agora, para colar ou anexar em conversas com IA (Claude, SellFlux...).

    `procura` é opcional: [(modelo, leads, perdidos por falta de estoque)], só contagens. Nada aqui
    identifica cliente, vendedor ou veículo (sem placa)."""
    f = estoque.get("fontes") or {}
    hoje = (estoque.get("lido_em") or estoque.get("gerado_em") or "")[:10]
    linhas = [
        "# Estoque da MR Motos — contexto para IA",
        "",
        f"Gerado em {_dia_br(estoque.get('gerado_em'))}. Fonte: sistema de Dossiê (site + alertas do RevendaMais) "
        "e histórico do painel de Análise de Atendimento. Sem dados pessoais.",
        "",
        f"- Site conferido pelo Dossiê em: {_dia_br(f.get('site_listado_em'))}",
        f"- Site lido pelo painel em: {_dia_br(f.get('site_painel_em'))}",
        f"- Alertas do RevendaMais até: {_dia_br(f.get('alertas_ate'))}",
        f"- Situação do Dossiê: {f.get('dossie') or 'ausente'}",
        "",
        "Confirme com a loja antes de prometer disponibilidade: o estoque muda ao longo do dia.",
        "",
        f"## Disponíveis agora ({len(estoque.get('itens') or [])})",
        "",
        "| Moto | Km | Cor | Preço | Dias no site | Dossiê aprovado | Anúncio |",
        "|---|---|---|---|---|---|---|",
    ]
    for it in sorted(estoque.get("itens") or [], key=lambda i: i.get("nome") or ""):
        dias = _dias(it["desde"], hoje) if it.get("desde") and hoje else None
        linhas.append("| " + " | ".join([
            it.get("nome") or "—",
            _milhar(it["km"]) if it.get("km") else "—",
            it.get("cor") or "—",
            it.get("preco_texto") or "—",
            "—" if dias is None else (("≥ " if it.get("desde_inicio") else "") + str(dias)),
            "sim" if (it.get("dossie") or {}).get("estado") == "aprovado" else "não",
            it.get("url") or "—",
        ]) + " |")

    faltam = estoque.get("faltam_no_site") or []
    linhas += ["", f"## Em estoque, ainda sem anúncio no site ({len(faltam)})", ""]
    linhas += [f"- {x.get('veiculo') or '—'}" + (f" {x['ano']}" if x.get("ano") else "") + (f", {x['cor'].lower()}" if x.get("cor") else "")
               + (f", {_milhar(x['km'])} km" if x.get("km") else "") + f" — entrou em {_dia_br(x.get('entrada'))}" for x in faltam] or ["Nenhuma."]

    retirar = estoque.get("retirar_do_site") or []
    linhas += ["", f"## Vendidas ou devolvidas que o site ainda anuncia ({len(retirar)})", "",
               "Não oferecer: já saíram do estoque.", ""]
    linhas += [f"- {x.get('titulo') or x.get('url')} — {'vendida' if x.get('motivo') == 'venda' else 'devolvida'} em {_dia_br(x.get('data'))}"
               for x in retirar] or ["Nenhuma."]

    recentes = [s for s in estoque.get("saidas") or [] if hoje and not s.get("artefato") and _dias(s["saiu_em"], hoje) <= 30]
    linhas += ["", f"## Saíram nos últimos 30 dias ({len(recentes)})", ""]
    rotulo = {"venda": "vendida", "devolucao": "devolvida ao proprietário"}
    linhas += [f"- {s['nome']} — {rotulo.get(s.get('motivo'), 'saiu do site, sem registro de venda ou devolução')} em {_dia_br(s['saiu_em'])}"
               for s in sorted(recentes, key=lambda s: s["saiu_em"], reverse=True)] or ["Nenhuma."]

    if procura:
        linhas += ["", "## Procura por modelo (conversas de WhatsApp, só contagens)", "",
                   "| Modelo | Leads | Perdidos por falta de estoque |", "|---|---|---|"]
        linhas += [f"| {modelo} | {leads} | {perdidos} |" for modelo, leads, perdidos in procura]
    return "\n".join(linhas) + "\n"
