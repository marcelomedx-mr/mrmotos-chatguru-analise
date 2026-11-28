# -*- coding: utf-8 -*-
"""
sellflux_exportar.py — prepara os arquivos que, mais tarde, serão carregados no SellFlux.

NÃO chama a API nem o MCP do SellFlux e não altera a conta: só lê o que o painel já gerou e grava
arquivos em dados/sellflux/ (pasta ignorada pelo git: tem telefone de cliente).

    python scripts/sellflux_exportar.py produtos   # dados/sellflux/produtos.json (+ produtos_resumo.json)
    python scripts/sellflux_exportar.py contatos   # dados/sellflux/contatos_importacao.json/.csv (+ contatos_resumo.json)
    python scripts/sellflux_exportar.py tudo

Produtos: o estoque do painel (estoque_central.montar: site + histórico + retrato do Dossiê já gravado em
dados/estoque_central.json). O Dossiê em si NÃO é aberto aqui, e placa e rm_id nunca entram.

Contatos: dados/analise_completa.json (saída do 03, que já junta o 01 e a classificação do 02), as vendas
confirmadas no painel (dados/vendas.json) e as do RevendaMais (dados/vendas_rm.json). O contrato é
sellflux_alimentacao/01_vocabulario/campos_lead.json e tags.json.

As funções que montam as linhas (montar_produtos, montar_contatos...) são puras: recebem estruturas em
memória e devolvem linhas. Só `exportar_*` e `main` mexem em arquivos.
"""

import argparse
import csv
import hashlib
import importlib.util
import json
import os
import re
import sys
import unicodedata
from collections import Counter
from datetime import date, datetime

AQUI = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(AQUI)
sys.path.insert(0, BASE)
import estoque_central  # noqa: E402  (a única ponte para o Dossiê; aqui só o montar() sobre arquivos)
import operacao_local   # noqa: E402
import vendas_rm        # noqa: E402

DADOS = os.path.join(BASE, "dados")
VOCABULARIO = os.path.join(BASE, "sellflux_alimentacao", "01_vocabulario")
LIMITE_TEXTO = 1000
LIMITE_NOME = 100
DIAS_POS_VENDA = 90
ARQ_INTERNOS = "sellflux_numeros_internos.txt"   # opcional, em dados/: um telefone por linha (equipe/lojas)


# ──────────────────────────────────────────────
# MÓDULOS DO PIPELINE (os scripts começam com número: carregados pelo caminho)
# ──────────────────────────────────────────────

_modulos = {}


def _script(arquivo):
    if arquivo not in _modulos:
        spec = importlib.util.spec_from_file_location("sf_" + re.sub(r"\W", "_", arquivo[:-3]), os.path.join(AQUI, arquivo))
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        _modulos[arquivo] = modulo
    return _modulos[arquivo]


def mascarar_ia(texto):
    return _script("02_classificar_ia.py").mascarar_dados_pessoais(texto)


def tags_do_chat(nome_do_chat):
    return _script("01_preprocessar.py").extract_chat_tags(nome_do_chat or "")


# ──────────────────────────────────────────────
# TEXTO: mascaramento, placas, limites
# ──────────────────────────────────────────────

RE_PLACA_MERCOSUL = re.compile(r"(?i)\b[a-z]{3}-?\d[a-z]\d{2}\b")
RE_PLACA_ANTIGA = re.compile(r"(?i)\b[a-z]{3}-\d{4}\b")
RE_PLACA_DEPOIS_DA_PALAVRA = re.compile(r"(?i)(\bplaca\b\W{0,4}(?:[ée]\W{0,3})?)[a-z]{3}\s?\d{4}\b")
RE_ANO = re.compile(r"^(?:19|20)\d{2}$")


def remover_placas(texto):
    """Troca placa por [placa]: Mercosul (ABC1D23), antiga com hífen (ABC-1234) e a antiga sem hífen só depois da
    palavra "placa". "PCX-2023" (modelo + ano) não é placa e fica."""
    def antiga(m):
        return m.group(0) if RE_ANO.match(m.group(0).split("-")[1]) else "[placa]"
    texto = RE_PLACA_MERCOSUL.sub("[placa]", texto or "")
    texto = RE_PLACA_ANTIGA.sub(antiga, texto)
    return RE_PLACA_DEPOIS_DA_PALAVRA.sub(r"\1[placa]", texto)


def tem_placa(texto):
    return remover_placas(texto) != (texto or "")


def mascarar_texto(texto, mascarar=None, anonimizar=None):
    """O mesmo caminho dos textos que saem do painel: 02 (CPF, data, telefone) → anonimizar_payload (e-mail,
    endereço, placa, celular) → placas de novo. Só depois limita o tamanho."""
    t = (mascarar or mascarar_ia)(str(texto))
    t = (anonimizar or operacao_local.anonimizar_payload)(t)
    return limitar(remover_placas(t))


def limitar(texto, limite=LIMITE_TEXTO):
    return re.sub(r"\s+", " ", str(texto)).strip()[:limite]


def milhar(n):
    return f"{int(round(n)):,}".replace(",", ".")


def _norm(s):
    """MAIÚSCULAS, sem acento, hífen/barra/ponto viram espaço."""
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[-_/.]", " ", s.upper())).strip()


# ──────────────────────────────────────────────
# PRODUTOS
# ──────────────────────────────────────────────

def categoria_da_moto(titulo, categorias=None):
    """Categoria pelo modelo, com a lista do 03 (CATEGORIAS_MOTO) mas casando só palavra inteira: 'Z' não pode
    casar dentro de 'SUZUKI'. Vence o nome mais longo. None se nada casar."""
    categorias = categorias or _script("03_analisar_conversas.py").CATEGORIAS_MOTO
    alvo = _norm(titulo)
    melhor = (0, None)
    for categoria, modelos in categorias.items():
        for modelo in modelos:
            m = _norm(modelo)
            if len(m) > melhor[0] and re.search(r"(?<![A-Z0-9])" + re.escape(m) + r"(?![A-Z0-9])", alvo):
                melhor = (len(m), categoria)
    return melhor[1]


def slug_do_anuncio(item):
    """Último pedaço do endereço do anúncio (o mesmo para /produtos/ e /motos/)."""
    url = estoque_central._norm_url(item.get("url") or "").rstrip("/")
    slug = url.rsplit("/", 1)[-1].lower() if url and url != "/" else ""
    return slug or str(item.get("slug") or "").lower()


def id_externo(item):
    """Chave estável da moto no SellFlux: 'moto-' + 12 primeiros caracteres do SHA-1 do slug do anúncio no site.
    Não é placa nem rm_id (nenhum dos dois entra aqui). Muda só se o site trocar o endereço do anúncio; preço,
    km e foto podem mudar à vontade. Sem slug, cai no título + ano (menos estável, mas ainda sem dado sensível)."""
    chave = slug_do_anuncio(item) or _norm(f"{item.get('nome')}|{item.get('ano_modelo')}").lower()
    return "moto-" + hashlib.sha1(chave.encode("utf-8")).hexdigest()[:12]


def descricao_da_moto(item):
    ano = "/".join(str(a) for a in (item.get("ano_fabricacao"), item.get("ano_modelo")) if a)
    if ano and item.get("ano_fabricacao") == item.get("ano_modelo"):
        ano = str(item["ano_modelo"])
    partes = []
    if ano:
        partes.append(f"Ano {ano}")
    if isinstance(item.get("km"), (int, float)) and not isinstance(item.get("km"), bool) and item["km"] >= 0:
        partes.append(f"{milhar(item['km'])} km")
    if str(item.get("cor") or "").strip():
        partes.append("Cor " + str(item["cor"]).strip().capitalize())
    return " · ".join(partes)


def disponibilidade(item):
    return "out of stock" if item.get("disponivel") is False or item.get("vendida") else "in stock"


def montar_produtos(estoque):
    """(lista de produtos para o POST /products do SellFlux, resumo só com contagens).

    `estoque` é o bloco do painel (estoque_central.montar). Entram só as motos à venda: vendidas, devolvidas e as
    que o Dossiê viu dar 404 já ficam fora do montar(); aqui sai também quem só o Dossiê conhece e a última
    listagem do site não confirmou. Só campos conhecidos são copiados: placa e rm_id não passam, mesmo que apareçam."""
    itens = (estoque or {}).get("itens") or []
    produtos, vistos = [], set()
    r = Counter()
    for it in itens:
        titulo = remover_placas(limitar(it.get("nome") or ""))
        if not titulo:
            r["excluidos_sem_titulo"] += 1
            continue
        if it.get("origem") == "dossie" and it.get("conferida") is False:
            r["excluidos_nao_conferida_no_site"] += 1
            continue
        ident = id_externo(it)
        if ident in vistos:
            r["excluidos_duplicada"] += 1
            continue
        vistos.add(ident)
        descricao = remover_placas(descricao_da_moto(it)) or titulo
        categoria = categoria_da_moto(titulo) or (str(it.get("marca") or "").strip() or None)
        p = {"id_external": ident, "title": titulo}
        if isinstance(it.get("preco"), (int, float)) and not isinstance(it.get("preco"), bool) and it["preco"] > 0:
            p["price"] = round(float(it["preco"]), 2)
        else:
            r["sem_preco"] += 1
        p.update(description=descricao, currency="BRL", availability=disponibilidade(it), quantity=1)
        if categoria:
            p["category"] = categoria
        for chave, origem in (("link", "url"), ("image_link", "imagem")):
            valor = str(it.get(origem) or "").strip()
            if valor and tem_placa(valor):
                r["links_omitidos_por_placa"] += 1
            elif valor:
                p[chave] = valor
        produtos.append(p)
    produtos.sort(key=lambda p: (p["title"], p["id_external"]))
    resumo = {
        "total": len(produtos),
        "por_disponibilidade": dict(Counter(p["availability"] for p in produtos)),
        "por_categoria": dict(Counter(p.get("category") or "sem categoria" for p in produtos).most_common()),
        "sem_imagem": sum(1 for p in produtos if "image_link" not in p),
        "sem_link": sum(1 for p in produtos if "link" not in p),
        "sem_preco": r["sem_preco"],
        "sem_km_na_descricao": sum(1 for p in produtos if " km" not in p["description"]),
        "sem_cor_na_descricao": sum(1 for p in produtos if "Cor " not in p["description"]),
        "excluidos": {k[len("excluidos_"):]: v for k, v in r.items() if k.startswith("excluidos_")},
        "links_omitidos_por_placa": r["links_omitidos_por_placa"],
        "estoque_lido_em": (estoque or {}).get("lido_em"),
        "dossie": ((estoque or {}).get("fontes") or {}).get("dossie"),
    }
    return produtos, resumo


# ──────────────────────────────────────────────
# CONTATOS
# ──────────────────────────────────────────────

def carregar_contrato(pasta=VOCABULARIO):
    """(lista de campos de campos_lead.json, conjunto de tags de tags.json)."""
    with open(os.path.join(pasta, "campos_lead.json"), encoding="utf-8") as f:
        campos = json.load(f)["campos"]
    with open(os.path.join(pasta, "tags.json"), encoding="utf-8") as f:
        tags = {t["tag"] for g in json.load(f)["grupos"] for t in g["tags"]}
    return campos, tags


def telefone_e164(bruto):
    """('+55DDDNÚMERO', None) ou (None, motivo). Motivos: sem_telefone, grupo, telefone_invalido.
    Celular com 8 dígitos (WhatsApp antigo, sem o 9) ganha o 9, para o mesmo cliente não virar dois contatos."""
    texto = str(bruto or "").strip()
    digitos = re.sub(r"\D", "", texto)
    if not digitos:
        return None, "sem_telefone"
    if "@g.us" in texto.lower() or re.fullmatch(r"\d{10,}-\d{8,}", texto) or len(digitos) >= 16:
        return None, "grupo"
    if len(digitos) in (12, 13) and digitos.startswith("55"):
        digitos = digitos[2:]
    if len(digitos) == 10 and digitos[2] in "6789":
        digitos = digitos[:2] + "9" + digitos[2:]
    if len(digitos) not in (10, 11) or digitos[0] == "0" or digitos[1] == "0" or (len(digitos) == 11 and digitos[2] != "9"):
        return None, "telefone_invalido"
    return "+55" + digitos, None


ROTULOS_DO_NOME = re.compile(
    r"\b(?:COMPROU|TROCAR|TROCA|CONSIGNA[CÇ][AÃ]O|REPASSE|QUER\s+VENDER|VENDER|QUER\s+COMPRAR|COMPRAR|"
    r"INSTAGRAM|INSTA|FACEBOOK|FACE|OLX|INDICA[CÇ][AÃ]O|SITE)\b", re.I)


def limpar_nome(nome):
    """Nome do contato sem os rótulos que a equipe escrevia no nome do chat. None se sobrar só número/vazio."""
    n = ROTULOS_DO_NOME.sub(" ", str(nome or ""))
    n = re.sub(r"\d{4,}", " ", n)
    n = re.sub(r"\s+", " ", re.sub(r"[-*|•·,;:()\[\]]+", " ", n)).strip()
    return n[:LIMITE_NOME] if re.search(r"[^\W\d_]", n) else None


MAPA_CANAL = {"Instagram": "origem_instagram", "Facebook": "origem_facebook", "OLX": "origem_olx",
              "Site/Landing Page": "origem_site", "Indicação": "origem_indicacao"}
MAPA_NEGOCIO_IA = {"compra": "negocio_compra", "troca": "negocio_troca", "consignacao": "negocio_consignacao",
                   "venda_para_loja": "negocio_venda_para_loja"}
MAPA_NEGOCIO_ROTULO = {"troca": "negocio_troca", "consignacao": "negocio_consignacao", "repasse": "negocio_repasse",
                       "venda": "negocio_venda_para_loja"}
RE_ROTULO_SITE = re.compile(r"(?i)(?<![^\W\d_])SITE(?![^\W\d_])")
RE_ROTULO_INDICACAO = re.compile(r"(?i)INDICA[CÇ][AÃ]O")
VAZIOS = {"", "n/i", "não especificado", "nao especificado", "não identificada", "nao identificada"}


def _tem(v):
    return v is not None and str(v).strip().lower() not in VAZIOS


def _numero(v):
    if isinstance(v, bool) or v is None:
        return None
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    return int(n) if n == int(n) else n


def _data_iso(v):
    try:
        return date.fromisoformat(str(v or "")[:10]).isoformat()
    except ValueError:
        return None


def _junta(*partes):
    """Junta marca/modelo/ano sem repetir a marca quando o modelo já começa com ela."""
    partes = [str(p).strip() for p in partes if _tem(p)]
    if len(partes) >= 2 and partes[1].lower().startswith(partes[0].lower()):
        partes = partes[1:]
    return " ".join(partes)


def _financiamento(fin):
    if not isinstance(fin, dict):
        return None
    if not fin.get("tentou_financiamento"):
        return "nao_solicitado"
    return {True: "aprovado", False: "reprovado"}.get(fin.get("aprovado"), "em_analise")


def campos_da_conversa(r, mascarar):
    """ia_* vindos da classificação por IA de uma conversa (dict do resultado do 03). Só o que tem valor."""
    ia = r.get("ia") or {}
    interesse = r.get("interesse") or {}
    criterios = ia.get("criterios") or {}
    moto = ia.get("moto_cliente") or {}
    c = {
        "ia_etapa": r.get("estagio_funil"),
        "ia_motivo_perda": (r.get("gargalo") or {}).get("codigo"),
        "ia_temperatura": (r.get("perfil_lead") or {}).get("urgencia"),
        "ia_prioridade_retomada": ia.get("prioridade_retomada"),
        "ia_negocio": ia.get("tipo_negocio"),
        "ia_categoria": interesse.get("categoria") if _tem(interesse.get("categoria")) else None,
        "ia_orcamento": _numero(criterios.get("orcamento_max")),
        "ia_entrada": _numero(criterios.get("entrada")),
        "ia_parcela_max": _numero(criterios.get("parcela_max")),
        "ia_ano_minimo": _numero(criterios.get("ano_minimo")),
        "ia_pagamento": (r.get("financiamento") or {}).get("forma_pagamento") if _tem((r.get("financiamento") or {}).get("forma_pagamento")) else None,
        "ia_financiamento": _financiamento(r.get("financiamento")),
    }
    if _tem(interesse.get("modelo")):
        c["ia_moto_interesse"] = limitar(remover_placas(_junta(interesse.get("marca"), interesse.get("modelo"), interesse.get("ano"))))
    if _tem(moto.get("modelo")):
        texto = _junta(moto.get("marca"), moto.get("modelo"), moto.get("ano"))
        if _numero(moto.get("km")):
            texto += f" · {milhar(_numero(moto['km']))} km"
        if _numero(moto.get("valor_pedido")):
            texto += f" · pede R$ {milhar(_numero(moto['valor_pedido']))}"
        c["ia_moto_do_cliente"] = limitar(remover_placas(texto))
    if ia.get("objecao") and ia["objecao"] != "NENHUMA":
        c["ia_objecao"] = f"{ia['objecao']} ({'contornada' if ia.get('objecao_ok') else 'não contornada'})"
    if _tem(r.get("resumo")):
        c["ia_resumo"] = mascarar(r["resumo"])
    if _tem(ia.get("proximo_passo")):
        c["ia_proximo_passo"] = mascarar(ia["proximo_passo"])
    return c


def _recencia(r):
    return (r.get("metricas") or {}).get("ultima_mensagem_iso") or ""


def _cidade(grupo, latest_ia):
    if latest_ia and _tem((latest_ia.get("ia") or {}).get("cidade_lead")):
        return limitar(remover_placas(latest_ia["ia"]["cidade_lead"]))
    # Não usa a cidade_tag do 01: "QUER MT-07" no nome do chat vira "estado MT" ali. A localização do 03 já leva
    # em conta o nome do chat e o DDD (é o que o painel mostra).
    for r in grupo:
        for loc in (r.get("perfil_lead") or {}).get("localizacoes") or []:
            if _tem(loc):
                return limitar(loc)
    return None


def compras_do_rm(resultados, vendas, chave):
    """{chat_id: compra} das conversas cujo telefone é o de um comprador do RevendaMais (a mesma conta do 03,
    com caminhos e chave de quem chama)."""
    if not vendas:
        return {}
    return vendas_rm.cruzar(((r["chat_id"], vendas_rm.impressao(r.get("phone"), chave),
                              ((r.get("metricas") or {}).get("primeira_mensagem_iso") or "")[:10]) for r in resultados), vendas)


def montar_contatos(resultados, *, hoje, vendas_time=None, compras_rm=None, internos=(), contrato=None,
                    mascarar=None, anonimizar=None):
    """(lista de contatos, resumo só com contagens). Um contato por telefone.

    resultados  conversas analisadas pelo 03 (analise_completa.json → "conversas")
    vendas_time {chat_id: venda} do painel (dados/vendas.json); vale status == "confirmada"
    compras_rm  {chat_id: compra} do RevendaMais (compras_do_rm)
    internos    telefones da equipe/lojas a deixar de fora (qualquer formato)

    Telefone repetido: ia_* da conversa mais recente que tem classificação por IA; ia_ultima_conversa, nome e
    responsável da mais recente de todas; cliente_comprou se QUALQUER conversa do telefone indica compra."""
    campos_contrato, tags_contrato = contrato or carregar_contrato()
    vendas_time, compras_rm = vendas_time or {}, compras_rm or {}
    proibidos = {e for e in (telefone_e164(t)[0] for t in internos) if e}
    hoje_iso = hoje.isoformat()
    excluidas, grupos = Counter(), {}
    for r in resultados:
        tel, motivo = telefone_e164(r.get("phone"))
        if not tel:
            excluidas[motivo] += 1
        elif tel in proibidos:
            excluidas["numero_interno"] += 1
        else:
            grupos.setdefault(tel, []).append(r)

    contatos, por_tag, por_campo = [], Counter(), Counter()
    descartados, canais_sem_tag = Counter(), Counter()
    sem_nome = com_ia = compradores = 0
    for tel in sorted(grupos):
        grupo = sorted(grupos[tel], key=_recencia, reverse=True)
        ultima = grupo[0]
        com_classificacao = [r for r in grupo if r.get("fonte_classificacao") == "ia" and r.get("ia")]
        latest_ia = com_classificacao[0] if com_classificacao else None

        # Tags
        tags = {"origem_chatguru"}
        rotulos = [tags_do_chat(r.get("chat_name")) for r in grupo]
        for r, t in zip(grupo, rotulos):
            canal = r.get("canal_origem")
            if canal in MAPA_CANAL:
                tags.add(MAPA_CANAL[canal])
            elif canal and canal != "Origem não identificada":
                canais_sem_tag[canal] += 1
            nome_chat = r.get("chat_name") or ""
            if RE_ROTULO_SITE.search(nome_chat):
                tags.add("origem_site")
            if RE_ROTULO_INDICACAO.search(nome_chat):
                tags.add("origem_indicacao")
            if t.get("tipo_negocio") in MAPA_NEGOCIO_ROTULO:
                tags.add(MAPA_NEGOCIO_ROTULO[t["tipo_negocio"]])
        if latest_ia and latest_ia["ia"].get("tipo_negocio") in MAPA_NEGOCIO_IA:
            tags.add(MAPA_NEGOCIO_IA[latest_ia["ia"]["tipo_negocio"]])

        datas_compra = []
        comprou = any(t.get("status_tag") == "COMPROU" for t in rotulos)
        for r in grupo:
            venda = vendas_time.get(r.get("chat_id"))
            if isinstance(venda, dict) and venda.get("status") == "confirmada":
                comprou = True
                datas_compra.append(_data_iso(venda.get("data")))
            compra = compras_rm.get(r.get("chat_id"))
            if compra:
                comprou = True   # quem comprou antes e voltou a escrever (pos_venda no 03) também é cliente
                datas_compra.append(_data_iso(compra.get("data")))
        datas_compra = [d for d in datas_compra if d]
        if comprou:
            tags.add("cliente_comprou")
            compradores += 1
            if datas_compra and (hoje - date.fromisoformat(max(datas_compra))).days <= DIAS_POS_VENDA:
                tags.add("pos_venda")
        desconhecidas = tags - tags_contrato
        if desconhecidas:   # nunca sair do contrato
            raise ValueError(f"Tag fora do contrato (tags.json): {sorted(desconhecidas)}")

        # Campos
        masc = lambda t: mascarar_texto(t, mascarar, anonimizar)  # noqa: E731
        valores = campos_da_conversa(latest_ia, masc) if latest_ia else {}
        if latest_ia:
            com_ia += 1
        valores["ia_cidade"] = _cidade(grupo, latest_ia)
        responsavel = ultima.get("responsavel_inferido")
        if _tem(responsavel) and responsavel != "Sem vendedor":
            valores["ia_responsavel"] = limitar(remover_placas(responsavel))
        valores["ia_ultima_conversa"] = _data_iso(_recencia(ultima))
        valores["ia_comprou"] = comprou
        valores["ia_fonte"] = "chatguru"
        valores["ia_atualizado_em"] = hoje_iso

        campos = {}
        for definicao in campos_contrato:   # na ordem do contrato, com o tipo do contrato
            chave, tipo = definicao["key"], definicao["type"]
            v = valores.get(chave)
            if v is None or v == "":
                continue
            if tipo == "number" and not _numero(v):   # sem número ou zero: é "não informado", não valor
                continue
            if "valores" in definicao and "formato" not in definicao and v not in definicao["valores"]:
                descartados[chave] += 1   # fora do vocabulário do contrato: melhor sem o campo que com lixo
                continue
            campos[chave] = _numero(v) if tipo == "number" else (bool(v) if tipo == "boolean" else v)
            por_campo[chave] += 1

        nome = None
        for r in grupo:
            nome = limpar_nome((r.get("perfil_lead") or {}).get("nome") or r.get("chat_name"))
            if nome:
                break
        sem_nome += nome is None
        ordem = sorted(tags)
        por_tag.update(ordem)
        contatos.append({"nome": nome, "telefone": tel, "tags": ordem, "campos": campos})

    resumo = {
        "gerado_para_o_dia": hoje_iso,
        "conversas_lidas": len(resultados),
        "contatos": len(contatos),
        "conversas_excluidas_por_motivo": dict(excluidas),
        "contatos_com_campos_da_ia": com_ia,
        "contatos_so_com_campos_basicos": len(contatos) - com_ia,
        "contatos_sem_nome": sem_nome,
        "compradores": compradores,
        "por_tag": dict(sorted(por_tag.items())),
        "campos_preenchidos": {d["key"]: por_campo[d["key"]] for d in campos_contrato},
        "valores_fora_do_contrato_descartados": dict(descartados),
        "canais_sem_tag_no_contrato": dict(canais_sem_tag),
    }
    return contatos, resumo


INICIO_DE_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def sem_formula(texto):
    """Texto que começa como fórmula (= + - @ tab CR) vira texto puro no Excel/LibreOffice: um apóstrofo na frente,
    como o csvCell do painel. Nome e campos da IA vêm de conversa do cliente (auditoria run-2, 2026-10-23)."""
    return "'" + texto if isinstance(texto, str) and texto.startswith(INICIO_DE_FORMULA) else texto


def linha_csv(contato, campos_contrato):
    campos = contato["campos"]
    def celula(v):
        return "" if v is None else ("true" if v is True else "false" if v is False else sem_formula(v))
    # telefone (E.164 montado aqui) e tags (só do contrato) não passam pelo filtro: o "+55" tem de chegar intacto
    return [sem_formula(contato["nome"] or ""), contato["telefone"], ",".join(contato["tags"])] + [celula(campos.get(d["key"])) for d in campos_contrato]


# ──────────────────────────────────────────────
# ARQUIVOS
# ──────────────────────────────────────────────

def _ler_json(caminho, padrao=None):
    try:
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return padrao


def gravar_json(caminho, dados, **kw):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        json.dump(dados, f, ensure_ascii=False, **kw)
        f.write("\n")
    os.replace(caminho + ".tmp", caminho)


def exportar_produtos(dados_dir=DADOS, saida=None, agora=None):
    saida = saida or os.path.join(dados_dir, "sellflux")
    estoque = estoque_central.montar(dados_dir, estoque_central.ler_json(os.path.join(dados_dir, "estoque_central.json")))
    if not estoque:
        sys.exit("Sem leitura do estoque (dados/estoque.json nem dados/estoque_central.json): rode a atualização do painel.")
    produtos, resumo = montar_produtos(estoque)
    gerado = (agora or datetime.now()).strftime("%Y-%m-%dT%H:%M:%S")
    gravar_json(os.path.join(saida, "produtos.json"), {"gerado_em": gerado, "total": len(produtos), "produtos": produtos}, indent=1)
    resumo["gerado_em"] = gerado
    gravar_json(os.path.join(saida, "produtos_resumo.json"), resumo, indent=1)
    return resumo


def exportar_contatos(dados_dir=DADOS, saida=None, hoje=None, contrato=None):
    saida = saida or os.path.join(dados_dir, "sellflux")
    hoje = hoje or date.today()
    analise = _ler_json(os.path.join(dados_dir, "analise_completa.json"))
    if not analise or not analise.get("conversas"):
        sys.exit("Falta dados/analise_completa.json (saída do 03): rode a atualização do painel antes.")
    resultados = analise["conversas"]
    vendas_time = _ler_json(os.path.join(dados_dir, "vendas.json"), {})
    vendas = ((vendas_rm.ler_arquivo(os.path.join(dados_dir, "vendas_rm.json")) or {}).get("vendas")) or []
    chave = vendas_rm.chave(os.path.join(dados_dir, "chave_telefones.bin")) if vendas else None
    compras = compras_do_rm(resultados, vendas, chave)
    internos = []
    try:
        with open(os.path.join(dados_dir, ARQ_INTERNOS), encoding="utf-8") as f:
            internos = [l.strip() for l in f if l.strip() and not l.lstrip().startswith("#")]
    except OSError:
        pass
    contrato = contrato or carregar_contrato()
    contatos, resumo = montar_contatos(resultados, hoje=hoje, vendas_time=vendas_time, compras_rm=compras,
                                       internos=internos, contrato=contrato)
    gerado = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    gravar_json(os.path.join(saida, "contatos_importacao.json"),
                {"gerado_em": gerado, "total": len(contatos), "contatos": contatos}, separators=(",", ":"))
    caminho_csv = os.path.join(saida, "contatos_importacao.csv")
    os.makedirs(saida, exist_ok=True)
    with open(caminho_csv + ".tmp", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["nome", "telefone", "tags"] + [d["key"] for d in contrato[0]])
        w.writerows(linha_csv(c, contrato[0]) for c in contatos)
    os.replace(caminho_csv + ".tmp", caminho_csv)
    resumo.update(gerado_em=gerado, numeros_internos_informados=len(internos),
                  compras_revendamais_ligadas_a_conversas=len(compras))
    gravar_json(os.path.join(saida, "contatos_resumo.json"), resumo, indent=1)
    return resumo


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Prepara produtos e contatos para carregar no SellFlux (não chama o SellFlux).")
    ap.add_argument("o_que", choices=("produtos", "contatos", "tudo"))
    ap.add_argument("--dados", default=DADOS, help="pasta de dados (padrão: dados/)")
    args = ap.parse_args(argv)
    saida = os.path.join(args.dados, "sellflux")
    if args.o_que in ("produtos", "tudo"):
        r = exportar_produtos(args.dados)
        print(f"[produtos] {r['total']} moto(s) → {os.path.join(saida, 'produtos.json')}")
    if args.o_que in ("contatos", "tudo"):
        r = exportar_contatos(args.dados)
        print(f"[contatos] {r['contatos']} contato(s) de {r['conversas_lidas']} conversa(s) → "
              f"{os.path.join(saida, 'contatos_importacao.json')} e .csv")


if __name__ == "__main__":
    main()
