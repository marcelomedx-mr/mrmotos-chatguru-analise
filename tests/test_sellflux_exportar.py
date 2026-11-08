# -*- coding: utf-8 -*-
"""Exportador para o SellFlux (scripts/sellflux_exportar.py): só dados inventados, nenhuma chamada ao SellFlux."""

import csv
import json
import os
import re
from datetime import date

import pytest

import sintetico
from conftest import carregar

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sx = carregar(os.path.join(RAIZ, "scripts", "sellflux_exportar.py"), "sellflux_exportar_teste")
HOJE = date(2026, 9, 22)
CAMPOS, TAGS = sx.carregar_contrato()
CHAVES = {c["key"] for c in CAMPOS}
FONE = "5562999990001"


def conversa(chat_id, fone=FONE, nome="Ana Souza", ultima="2026-09-20T10:00", ia=True, canal="Instagram", **extra):
    """Uma conversa no formato do resultado do 03 (analise_completa.json → conversas)."""
    r = {
        "chat_id": chat_id, "chat_name": nome, "phone": fone, "canal_origem": canal,
        "perfil_lead": {"nome": re.split(r"[-*|]", nome)[0].strip(), "telefone": fone, "localizacoes": [], "urgencia": "Alta"},
        "interesse": {"marca": "Yamaha", "modelo": "MT-07", "ano": "2022", "categoria": "Naked"},
        "estagio_funil": "proposta", "gargalo": {"codigo": "PRECO_ALTO", "descricao": "caro"},
        "financiamento": {"tentou_financiamento": True, "aprovado": None, "forma_pagamento": "Financiamento"},
        "metricas": {"primeira_mensagem_iso": "2026-09-01T09:00", "ultima_mensagem_iso": ultima},
        "responsavel_inferido": "Bruna Costa", "resumo": "Quer uma MT-07 financiada.",
        "fonte_classificacao": "ia" if ia else "regras",
        "ia": {"tipo_negocio": "compra", "cidade_lead": "Goiânia", "prioridade_retomada": "alta",
               "proximo_passo": "Mandar a simulação.", "criterios": {"orcamento_max": 45000.0, "entrada": 10000, "ano_minimo": 2020},
               "objecao": "PRECO", "objecao_ok": False,
               "moto_cliente": {"marca": "Honda", "modelo": "CB 500X", "ano": "2020", "km": 32000, "valor_pedido": 30000}} if ia else None,
    }
    r.update(extra)
    return r


def montar(resultados, **kw):
    kw.setdefault("hoje", HOJE)
    return sx.montar_contatos(resultados, **kw)


def um(resultados, **kw):
    contatos, resumo = montar(resultados, **kw)
    assert len(contatos) == 1, resumo
    return contatos[0]


# ── telefone ─────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("bruto,esperado", [
    ("5562999990001", "+5562999990001"), ("+55 62 99999-0001", "+5562999990001"), ("(62) 99999-0001", "+5562999990001"),
    ("556299990001", "+5562999990001"),     # WhatsApp antigo, sem o 9: vira o mesmo contato
    ("556233330001", "+556233330001"),      # fixo continua fixo
])
def test_telefone_vira_e164(bruto, esperado):
    assert sx.telefone_e164(bruto) == (esperado, None)


@pytest.mark.parametrize("bruto,motivo", [
    ("", "sem_telefone"), (None, "sem_telefone"), ("sem número", "sem_telefone"),
    ("5562999990001-1600000000", "grupo"), ("120363012345678901@g.us", "grupo"),
    ("12345", "telefone_invalido"), ("00629999900", "telefone_invalido"), ("15551234567", "telefone_invalido"),
])
def test_telefone_que_nao_serve(bruto, motivo):
    assert sx.telefone_e164(bruto) == (None, motivo)


def test_exclusoes_contadas_por_motivo():
    contatos, resumo = montar([
        conversa("a", fone=""), conversa("b", fone="5562999990001-1600000000"), conversa("c", fone="123"),
        conversa("d", fone="5562999990002"), conversa("e", fone="5562999990003"),
    ], internos=["(62) 99999-0002"])
    assert [c["telefone"] for c in contatos] == ["+5562999990003"]
    assert resumo["conversas_excluidas_por_motivo"] == {"sem_telefone": 1, "grupo": 1, "telefone_invalido": 1, "numero_interno": 1}
    assert resumo["conversas_lidas"] == 5


# ── mapeamento de campos e tags ──────────────────────────────────────────────────────────────────

def test_campos_seguem_o_contrato():
    c = um([conversa("a", nome="Ana Souza - INSTAGRAM - QUER MT-07")])
    campos = c["campos"]
    assert set(campos) <= CHAVES
    assert campos["ia_etapa"] == "proposta"
    assert campos["ia_motivo_perda"] == "PRECO_ALTO"
    assert campos["ia_temperatura"] == "Alta"
    assert campos["ia_prioridade_retomada"] == "alta"
    assert campos["ia_negocio"] == "compra"
    assert campos["ia_moto_interesse"] == "Yamaha MT-07 2022"
    assert campos["ia_categoria"] == "Naked"
    assert campos["ia_orcamento"] == 45000 and isinstance(campos["ia_orcamento"], int)   # número, não texto
    assert campos["ia_entrada"] == 10000 and campos["ia_ano_minimo"] == 2020
    assert "ia_parcela_max" not in campos                                                 # vazio não vai
    assert campos["ia_moto_do_cliente"] == "Honda CB 500X 2020 · 32.000 km · pede R$ 30.000"
    assert campos["ia_pagamento"] == "Financiamento"
    assert campos["ia_financiamento"] == "em_analise"
    assert campos["ia_objecao"] == "PRECO (não contornada)"
    assert campos["ia_cidade"] == "Goiânia"
    assert campos["ia_responsavel"] == "Bruna Costa"
    assert campos["ia_ultima_conversa"] == "2026-09-20"
    assert campos["ia_comprou"] is False
    assert campos["ia_fonte"] == "chatguru"
    assert campos["ia_atualizado_em"] == "2026-09-22"
    assert c["nome"] == "Ana Souza" and c["telefone"] == "+5562999990001"


def test_tipos_dos_campos_batem_com_o_contrato():
    c = um([conversa("a")])
    for d in CAMPOS:
        v = c["campos"].get(d["key"])
        if v is None:
            continue
        if d["type"] == "number":
            assert isinstance(v, (int, float)) and not isinstance(v, bool)
        elif d["type"] == "boolean":
            assert isinstance(v, bool)
        elif d["type"] == "date":
            assert date.fromisoformat(v)
        else:
            assert isinstance(v, str) and v


def test_tags_de_origem_negocio_e_chatguru():
    c = um([conversa("a", nome="Ana - TROCA - OLX", canal="OLX")])
    assert c["tags"] == ["negocio_compra", "negocio_troca", "origem_chatguru", "origem_olx"]
    c = um([conversa("a", canal="Origem não identificada", ia=False)])
    assert c["tags"] == ["origem_chatguru"]


def test_rotulo_repasse_e_consignacao_viram_tag_de_negocio():
    assert "negocio_repasse" in um([conversa("a", nome="Beto - REPASSE")])["tags"]
    assert "negocio_consignacao" in um([conversa("a", nome="Beto - CONSIGNAÇÃO")])["tags"]
    assert "negocio_venda_para_loja" in um([conversa("a", nome="Beto - QUER VENDER")])["tags"]


def test_toda_tag_emitida_existe_no_contrato():
    contatos, resumo = montar([conversa("a", nome="Ana - COMPROU - INDICAÇÃO", canal="Indicação"),
                               conversa("b", fone="5562999990002", canal="Site/Landing Page"),
                               conversa("c", fone="5562999990003", canal="TikTok")])
    assert {t for c in contatos for t in c["tags"]} <= TAGS
    assert resumo["canais_sem_tag_no_contrato"] == {"TikTok": 1}   # canal que o contrato não tem: contado, sem inventar tag


def test_sem_ia_so_leva_os_campos_basicos():
    c = um([conversa("a", ia=False, responsavel_inferido="Sem vendedor")])
    assert set(c["campos"]) == {"ia_ultima_conversa", "ia_comprou", "ia_fonte", "ia_atualizado_em"}


def test_valor_fora_do_vocabulario_do_contrato_e_descartado():
    contatos, resumo = montar([conversa("a", estagio_funil="etapa_inventada")])
    assert "ia_etapa" not in contatos[0]["campos"]
    assert resumo["valores_fora_do_contrato_descartados"] == {"ia_etapa": 1}


def test_cidade_vem_da_ia_ou_da_localizacao_nunca_da_etiqueta_com_estado_falso():
    r = conversa("a", nome="Ana - QUER MT-07")   # o 01 leria "MT" como estado: a etiqueta não serve de cidade
    r["ia"]["cidade_lead"] = None
    assert "ia_cidade" not in um([r])["campos"]
    r["perfil_lead"]["localizacoes"] = ["Goiânia e Região Metropolitana - GO (DDD 62)"]
    assert um([r])["campos"]["ia_cidade"] == "Goiânia e Região Metropolitana - GO (DDD 62)"


def test_categoria_nao_identificada_nao_vai():
    c = um([conversa("a", interesse={"marca": None, "modelo": None, "ano": None, "categoria": "Não identificada"})])
    assert "ia_categoria" not in c["campos"] and "ia_moto_interesse" not in c["campos"]


def test_nome_sem_as_etiquetas_da_equipe():
    assert sx.limpar_nome("Carlos COMPROU") == "Carlos"
    assert sx.limpar_nome("Maria Silva INSTAGRAM TROCA") == "Maria Silva"
    assert sx.limpar_nome("5562999990001") is None
    assert sx.limpar_nome("OLX") is None
    contatos, resumo = montar([conversa("a", nome="5562999990001")])
    assert contatos[0]["nome"] is None and resumo["contatos_sem_nome"] == 1


# ── mesmo telefone, várias conversas ─────────────────────────────────────────────────────────────

def test_telefone_repetido_usa_a_conversa_mais_recente():
    velha = conversa("velha", fone="556299990001", ultima="2026-07-01T10:00", estagio_funil="sondagem",
                     perfil_lead={"nome": "Ana", "telefone": "", "localizacoes": [], "urgencia": "Baixa"})
    nova = conversa("nova", fone="5562999990001", ultima="2026-09-10T10:00", estagio_funil="negociacao", responsavel_inferido="Caio")
    contatos, resumo = montar([velha, nova])   # o telefone da velha está no formato antigo, sem o 9
    assert len(contatos) == 1 and resumo["conversas_lidas"] == 2
    campos = contatos[0]["campos"]
    assert campos["ia_etapa"] == "negociacao" and campos["ia_temperatura"] == "Alta"
    assert campos["ia_ultima_conversa"] == "2026-09-10" and campos["ia_responsavel"] == "Caio"


def test_conversa_mais_nova_sem_ia_nao_apaga_a_classificacao_da_anterior():
    ia = conversa("ia", ultima="2026-08-01T10:00", estagio_funil="proposta")
    sem = conversa("sem", ultima="2026-09-15T10:00", ia=False)
    campos = um([sem, ia])["campos"]
    assert campos["ia_etapa"] == "proposta" and campos["ia_ultima_conversa"] == "2026-09-15"


def test_cliente_comprou_vale_se_qualquer_conversa_indicar():
    velha = conversa("velha", nome="Ana - COMPROU", ultima="2026-01-10T10:00")
    nova = conversa("nova", nome="Ana", ultima="2026-09-10T10:00")
    c = um([nova, velha])
    assert "cliente_comprou" in c["tags"] and c["campos"]["ia_comprou"] is True
    assert "pos_venda" not in c["tags"]   # a etiqueta não diz o dia da compra


def test_venda_confirmada_no_painel_e_pos_venda_ate_90_dias():
    venda = lambda dia: {"a": {"status": "confirmada", "moto": "x", "data": dia}}
    c = um([conversa("a")], vendas_time=venda("2026-07-10"))   # 74 dias
    assert {"cliente_comprou", "pos_venda"} <= set(c["tags"])
    c = um([conversa("a")], vendas_time=venda("2026-06-01"))   # 113 dias
    assert "cliente_comprou" in c["tags"] and "pos_venda" not in c["tags"]
    c = um([conversa("a")], vendas_time={"a": {"status": "negada", "data": "2026-09-01"}})
    assert "cliente_comprou" not in c["tags"] and c["campos"]["ia_comprou"] is False


def test_compra_do_revendamais_conta_mesmo_sendo_pos_venda():
    compras = {"a": {"data": "2026-09-01", "vendedor": "x", "veiculo": "HONDA CB 500F", "ano": "2021", "pos_venda": True}}
    c = um([conversa("a")], compras_rm=compras)
    assert {"cliente_comprou", "pos_venda"} <= set(c["tags"])


def test_ultima_compra_manda_no_pos_venda():
    vendas = {"velha": {"status": "confirmada", "data": "2025-01-01"}, "nova": {"status": "confirmada", "data": "2026-09-01"}}
    c = um([conversa("velha", ultima="2025-02-01T10:00"), conversa("nova", ultima="2026-09-02T10:00")], vendas_time=vendas)
    assert "pos_venda" in c["tags"]


# ── LGPD: texto livre ────────────────────────────────────────────────────────────────────────────

SUJO = ("Cliente CPF 123.456.789-09 nasceu em 01/02/1990, moto placa ABC1D23 e a antiga ABC-1234, "
        "ligar para (62) 99999-1234 ou 62999991234 ou +55 62 9 9999 1234, e-mail joao@exemplo.com.br, "
        "mora na Rua das Flores, 123. Quer uma MT-07.")
PROIBIDOS = ["123.456.789-09", "01/02/1990", "ABC1D23", "ABC-1234", "99999-1234", "62999991234", "9999 1234", "joao@exemplo", "Rua das Flores"]


def test_resumo_e_proximo_passo_saem_mascarados():
    r = conversa("a")
    r["resumo"] = SUJO
    r["ia"]["proximo_passo"] = SUJO
    campos = um([r])["campos"]
    for campo in ("ia_resumo", "ia_proximo_passo"):
        for proibido in PROIBIDOS:
            assert proibido not in campos[campo], (campo, proibido)
        assert "MT-07" in campos[campo]   # o que a classificação precisa continua


def test_texto_longo_e_cortado_em_mil_caracteres():
    r = conversa("a")
    r["resumo"] = "palavra " * 500
    assert len(um([r])["campos"]["ia_resumo"]) == 1000


def test_csv_nao_deixa_texto_virar_formula_no_excel():
    """Nome e resumo vêm da conversa do cliente: no CSV, o que começa com = + - @ chega como texto puro."""
    r = conversa("a", nome="=Ana Souza")
    r["resumo"] = "+1 quer MT-07"
    r["ia"]["proximo_passo"] = "@mandar simulação"
    contato = um([r])
    linha = sx.linha_csv(contato, CAMPOS)
    chaves = ["nome", "telefone", "tags"] + [c["key"] for c in CAMPOS]
    celula = dict(zip(chaves, linha))
    assert celula["nome"].startswith("'=")
    assert celula["ia_resumo"].startswith("'+") and celula["ia_proximo_passo"].startswith("'@")
    assert celula["telefone"] == "+5562999990001", "o telefone vai sem apóstrofo para a importação"
    assert not any(isinstance(v, str) and v.startswith(sx.INICIO_DE_FORMULA) for k, v in celula.items() if k != "telefone")
    assert contato["campos"]["ia_resumo"].startswith("+1"), "o JSON da importação continua com o texto original"


def test_remover_placas():
    assert sx.remover_placas("placa ABC1D23 e ABC-1234") == "placa [placa] e [placa]"
    assert sx.remover_placas("a placa é ABC1234") == "a placa é [placa]"
    assert sx.remover_placas("PCX-2023 e CB 500F 2021/2022") == "PCX-2023 e CB 500F 2021/2022"   # modelo + ano não é placa


def test_nenhum_campo_leva_telefone_cpf_ou_placa_em_claro():
    r = conversa("a")
    r["resumo"] = SUJO
    r["ia"]["cidade_lead"] = "Goiânia ABC1D23"
    r["responsavel_inferido"] = "Bruna ABC-1234"
    texto = json.dumps(um([r])["campos"], ensure_ascii=False)
    assert not re.search(r"[A-Z]{3}-?\d[A-Z0-9]\d{2}", texto, re.I)
    assert "123.456.789" not in texto


# ── produtos ─────────────────────────────────────────────────────────────────────────────────────

URL = "https://mrmotos.com.br/{}/yamaha-mt-07-2021-2022/".format


def item(**kw):
    base = {"nome": "YAMAHA MT-07 ABS 2021/2022", "marca": "Yamaha", "ano_fabricacao": 2021, "ano_modelo": 2022, "preco": 47900.0,
            "preco_texto": "R$ 47.900,00", "url": URL("produtos"), "imagem": "https://mrmotos.com.br/f/1.jpg", "km": 12345,
            "cor": "PRETO", "origem": "ambos", "conferida": True}
    base.update(kw)
    return base


def test_produto_no_formato_do_sellflux():
    produtos, resumo = sx.montar_produtos({"itens": [item()]})
    p = produtos[0]
    assert p["title"] == "YAMAHA MT-07 ABS 2021/2022"
    assert p["price"] == 47900.0 and isinstance(p["price"], float)
    assert p["description"] == "Ano 2021/2022 · 12.345 km · Cor Preto"
    assert p["category"] == "Naked"
    assert (p["currency"], p["availability"], p["quantity"]) == ("BRL", "in stock", 1)
    assert p["link"] == URL("produtos") and p["image_link"] == "https://mrmotos.com.br/f/1.jpg"
    assert re.fullmatch(r"moto-[0-9a-f]{12}", p["id_external"])
    assert resumo["total"] == 1 and resumo["por_disponibilidade"] == {"in stock": 1}


def test_categoria_cai_na_marca_e_nao_confunde_palavra_dentro_de_palavra():
    assert sx.categoria_da_moto("SUZUKI V-STROM 650 XT 2020/2020") == "Trail/Adventure"   # o 'Z' de SUZUKI não casa
    assert sx.categoria_da_moto("HONDA CB 500F 2021/2021") == "Naked"
    assert sx.categoria_da_moto("MODELO INVENTADO") is None
    produtos, _ = sx.montar_produtos({"itens": [item(nome="MARCA RARA MODELO INVENTADO", marca="Rara")]})
    assert produtos[0]["category"] == "Rara"


def test_produto_sem_foto_link_ou_preco():
    produtos, resumo = sx.montar_produtos({"itens": [item(imagem=None, url="", preco=None, km=None, cor=None, slug="so-o-slug")]})
    p = produtos[0]
    assert "image_link" not in p and "link" not in p and "price" not in p
    assert p["description"] == "Ano 2021/2022"
    assert (resumo["sem_imagem"], resumo["sem_link"], resumo["sem_preco"]) == (1, 1, 1)


def test_fora_da_venda_nao_entra():
    itens = [item(), item(nome="HONDA SO DOSSIE 2020/2020", url=URL("produtos").replace("mt-07", "so-dossie"), origem="dossie", conferida=False),
             item(nome="  ", url=URL("produtos").replace("mt-07", "sem-titulo"))]
    produtos, resumo = sx.montar_produtos({"itens": itens})
    assert [p["title"] for p in produtos] == ["YAMAHA MT-07 ABS 2021/2022"]
    assert resumo["excluidos"] == {"nao_conferida_no_site": 1, "sem_titulo": 1}


def test_vendida_devolvida_e_retirada_ficam_fora_pela_central_do_estoque(tmp_path):
    """Pelo caminho real: estoque_central.montar sobre os arquivos da base sintética (vendida ainda anunciada no site)."""
    dados = tmp_path / "dados"
    dados.mkdir()
    sintetico.gravar_estoque(str(dados / "estoque.json"))
    sintetico.gravar_central(str(dados / "estoque_central.json"))
    estoque = sx.estoque_central.montar(str(dados), sx.estoque_central.ler_json(str(dados / "estoque_central.json")))
    # a moto vendida entra na lista do site para o teste: o montar() precisa tirá-la
    central = sx.estoque_central.ler_json(str(dados / "estoque_central.json"))
    vendida = next(iter(central["saidas"]))
    site = sx.estoque_central.ler_json(str(dados / "estoque.json"))
    site["itens"].append({"nome": "VENDIDA SINTETICA 2019/2019", "marca": "Honda", "ano_fabricacao": 2019, "ano_modelo": 2019,
                          "preco": 1000.0, "preco_texto": "R$ 1.000,00", "url": vendida, "imagem": None})
    (dados / "estoque.json").write_text(json.dumps(site), encoding="utf-8")
    resumo = sx.exportar_produtos(str(dados), saida=str(tmp_path / "saida"))
    produtos = json.loads((tmp_path / "saida" / "produtos.json").read_text(encoding="utf-8"))["produtos"]
    assert resumo["total"] == len(produtos) == len(estoque["itens"]) > 0
    assert all(vendida not in (p.get("link") or "") and "VENDIDA" not in p["title"] for p in produtos)
    assert {p["availability"] for p in produtos} == {"in stock"}


def test_produto_nunca_leva_placa_nem_rm_id():
    sujo = item(nome="HONDA CB 500F ABC1D23 2021/2021", placa="DEF4G56", rm_id="RM-SEGREDO-77", cor="PRETO ABC-1234",
                dossie={"mensagem": "placa GHI7J89"}, url="https://mrmotos.com.br/motos/honda-cb-500f-jkl0m12/")
    produtos, resumo = sx.montar_produtos({"itens": [sujo]})
    texto = json.dumps(produtos, ensure_ascii=False)
    for segredo in ("ABC1D23", "DEF4G56", "RM-SEGREDO-77", "ABC-1234", "GHI7J89", "JKL0M12"):
        assert segredo not in texto
    for chave in ("placa", "rm_id", "dossie", "slug"):
        assert all(chave not in p for p in produtos)
    assert "link" not in produtos[0] and resumo["links_omitidos_por_placa"] == 1   # o endereço trazia uma placa


def test_id_external_estavel_e_sem_dado_sensivel():
    a = sx.montar_produtos({"itens": [item()]})[0][0]["id_external"]
    assert sx.montar_produtos({"itens": [item()]})[0][0]["id_external"] == a                          # outra rodada
    assert sx.montar_produtos({"itens": [item(preco=1.0, km=9, cor="AZUL", imagem=None)]})[0][0]["id_external"] == a   # preço/km/foto mudam
    assert sx.montar_produtos({"itens": [item(url=URL("motos"))]})[0][0]["id_external"] == a            # site antigo e novo
    outra = sx.montar_produtos({"itens": [item(url=URL("motos").replace("mt-07", "mt-09"))]})[0][0]["id_external"]
    assert outra != a
    assert "yamaha" not in a and "mt" not in a


def test_produtos_duplicados_viram_um():
    produtos, resumo = sx.montar_produtos({"itens": [item(), item(url=URL("motos"))]})
    assert len(produtos) == 1 and resumo["excluidos"] == {"duplicada": 1}


def test_disponibilidade_fora_de_estoque():
    produtos, resumo = sx.montar_produtos({"itens": [item(disponivel=False)]})
    assert produtos[0]["availability"] == "out of stock"


# ── de ponta a ponta, na base sintética do pipeline ──────────────────────────────────────────────

def test_exportacao_completa_na_base_sintetica(base_pronta, tmp_path):
    dados = os.path.join(base_pronta, "dados")
    saida = str(tmp_path / "sellflux")
    produtos = sx.exportar_produtos(dados, saida=saida)
    resumo = sx.exportar_contatos(dados, saida=saida, hoje=sintetico.REF.date())
    assert produtos["total"] > 0 and produtos["por_disponibilidade"] == {"in stock": produtos["total"]}
    assert resumo["contatos"] > 100 and resumo["contatos_com_campos_da_ia"] > 100

    arquivo = json.load(open(os.path.join(saida, "contatos_importacao.json"), encoding="utf-8"))
    contatos = arquivo["contatos"]
    assert arquivo["total"] == len(contatos) == resumo["contatos"]
    assert len({c["telefone"] for c in contatos}) == len(contatos)             # um por telefone
    assert all(re.fullmatch(r"\+55\d{10,11}", c["telefone"]) and "origem_chatguru" in c["tags"] for c in contatos)
    assert {t for c in contatos for t in c["tags"]} <= TAGS
    assert all(set(c["campos"]) <= CHAVES and c["campos"]["ia_fonte"] == "chatguru" for c in contatos)

    linhas = list(csv.reader(open(os.path.join(saida, "contatos_importacao.csv"), encoding="utf-8-sig", newline="")))
    assert linhas[0] == ["nome", "telefone", "tags"] + [d["key"] for d in CAMPOS]
    assert len(linhas) == len(contatos) + 1 and all(len(l) == len(linhas[0]) for l in linhas)

    # pós-venda do painel (dados/vendas.json): comprou há 9 dias entra; há 37 e 400, é cliente mas já passou dos 90?
    analise = json.load(open(os.path.join(dados, "analise_completa.json"), encoding="utf-8"))["conversas"]
    por_tel = {c["telefone"]: c for c in contatos}
    tags_de = lambda caso: por_tel[sx.telefone_e164(next(r["phone"] for r in analise if r["chat_id"] == sintetico._id_caso(caso)))[0]]["tags"]
    assert {"cliente_comprou", "pos_venda"} <= set(tags_de("compra_9"))
    assert {"cliente_comprou", "pos_venda"} <= set(tags_de("compra_37"))
    assert "cliente_comprou" in tags_de("compra_400") and "pos_venda" not in tags_de("compra_400")
    assert resumo["compras_revendamais_ligadas_a_conversas"] >= 2             # a venda pelo WhatsApp e o pós-venda
    assert resumo["compradores"] >= 5


def test_nada_chama_o_sellflux():
    codigo = open(os.path.join(RAIZ, "scripts", "sellflux_exportar.py"), encoding="utf-8").read()
    assert not re.search(r"^\s*(?:import|from)\s+(?:requests|urllib\.request|http\.client|socket|httpx)\b", codigo, re.M)
    assert "api.sellflux" not in codigo.lower()
