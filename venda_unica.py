# -*- coding: utf-8 -*-
"""Venda única (spec 016, item 3; etapa 7 do ../DADOS.md): a venda confirmada no Painel leva o código MR da moto.

Duas leituras, feitas só com o que o Painel já tem (nada de arquivo de outro sistema):
  - confirmadas(): as vendas confirmadas para outro sistema (o Gestor, quando o Marcelo liberar): código MR, data,
    vendedor, quem registrou, canal de origem, impressão do telefone (HMAC, a regra do DADOS.md) e uma impressão da
    conversa (para não contar a mesma venda duas vezes). Sem valor, sem nome nem telefone do cliente, sem moto em
    texto livre (o código basta). Formato em docs/contratos/vendas-confirmadas.v1.json.
  - conferencia(): o mês, vendas confirmadas no Painel x vendas lançadas no RevendaMais (a cópia local da rota
    /api/vendas-rm do Dossiê, dados/vendas_rm.json), casadas pelo código MR. Lista o que está de um lado só.
"""

import hashlib
import hmac
import re
from datetime import date, datetime

VERSAO = 1
RE_CODIGO = re.compile(r"^MR\d{5}$")
RE_DIA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RE_MES = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
JANELA_DIAS = 15   # a mesma moto lançada nos dois com até 15 dias de diferença é a mesma venda (virada de mês)


def codigo_valido(valor):
    """'mr21001' → 'MR21001'; vazio → None; qualquer outra coisa → ValueError."""
    texto = str(valor or "").strip().upper()
    if not texto:
        return None
    if not RE_CODIGO.match(texto):
        raise ValueError("código da moto inválido")
    return texto


def _impressao_chat(chat_id, chave):
    if not chave:
        return None
    return hmac.new(chave, f"chat:{chat_id}".encode("utf-8"), hashlib.sha256).hexdigest()[:24]


def confirmadas(vendas, conversas, chave, impressao_tel, desde=None, agora=None):
    """`vendas`: o dicionário de vendas.json ({chat_id: venda}); `conversas`: as do data.js (para canal e telefone);
    `impressao_tel(telefone, chave)`: a regra única (vendas_rm.impressao)."""
    if desde is not None and not RE_DIA.match(str(desde)):
        raise ValueError("desde deve ser AAAA-MM-DD")
    por_id = {c.get("id"): c for c in conversas or [] if isinstance(c, dict)}
    itens = []
    for chat_id, v in (vendas or {}).items():
        if not isinstance(v, dict) or v.get("status") != "confirmada" or not RE_DIA.match(str(v.get("data") or "")):
            continue
        if desde and v["data"] < desde:
            continue
        conversa = por_id.get(chat_id) or {}
        tel = impressao_tel(conversa.get("telefone"), chave) if chave and conversa.get("telefone") else None
        itens.append({"id": _impressao_chat(chat_id, chave), "codigo": v.get("codigo") or None, "data": v["data"],
                      "vendedor": v.get("vendedor") or None, "registrado_por": v.get("por") or None,
                      "canal": conversa.get("canal") or None, "tel": tel, "situacao": "confirmada"})
    itens.sort(key=lambda i: (i["data"], i["codigo"] or "", i["id"] or ""))
    return {"versao": VERSAO, "desde": desde, "gerado_em": (agora or datetime.now()).strftime("%Y-%m-%dT%H:%M:%S"),
            "vendas": itens}


def _dias(a, b):
    return abs((date.fromisoformat(a) - date.fromisoformat(b)).days)


def conferencia(vendas, vendas_rm, mes):
    """Painel x RevendaMais no mês `mes` (AAAA-MM). Uma venda do mês casa com a do outro lado de mesmo código MR com
    até JANELA_DIAS de diferença (mesmo se cair no mês vizinho). Devolve só código, data, moto e vendedor."""
    if not RE_MES.match(str(mes)):
        raise ValueError("mes deve ser AAAA-MM")
    painel = [{"codigo": v.get("codigo") or None, "data": v["data"], "moto": v.get("moto") or None,
               "vendedor": v.get("vendedor") or None}
              for v in (vendas or {}).values()
              if isinstance(v, dict) and v.get("status") == "confirmada" and RE_DIA.match(str(v.get("data") or ""))]
    rm = [{"codigo": codigo_ou_nada(v.get("codigo")), "data": v["data"],
           "moto": " ".join(p for p in (v.get("veiculo"), v.get("ano")) if p) or None, "vendedor": v.get("vendedor") or None}
          for v in vendas_rm or [] if isinstance(v, dict) and RE_DIA.match(str(v.get("data") or ""))]

    def casa(item, outros):
        return item["codigo"] and any(o["codigo"] == item["codigo"] and _dias(o["data"], item["data"]) <= JANELA_DIAS
                                      for o in outros)

    do_mes = lambda lista: [i for i in lista if i["data"].startswith(mes)]
    p_mes, r_mes = do_mes(painel), do_mes(rm)
    ordem = lambda lista: sorted(lista, key=lambda i: (i["data"], i["codigo"] or ""))
    nos_dois = ordem([dict(i, rm=next(o["data"] for o in rm if o["codigo"] == i["codigo"]
                                      and _dias(o["data"], i["data"]) <= JANELA_DIAS))
                      for i in p_mes if casa(i, rm)])
    return {
        "mes": mes,
        "nos_dois": nos_dois,
        "so_painel": ordem([i for i in p_mes if i["codigo"] and not casa(i, rm)]),       # falta no RevendaMais
        "so_revendamais": ordem([i for i in r_mes if not casa(i, painel)]),              # falta confirmar no Painel
        "painel_sem_codigo": ordem([i for i in p_mes if not i["codigo"]]),               # confirmadas antes do código
        "totais": {"painel": len(p_mes), "revendamais": len(r_mes)},
    }


def codigo_ou_nada(valor):
    try:
        return codigo_valido(valor)
    except ValueError:
        return None
