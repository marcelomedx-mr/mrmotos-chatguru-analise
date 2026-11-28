# -*- coding: utf-8 -*-
"""Instagram de cada moto do estoque (instagram_estoque.py, specs/008 T12) e a rota do sandbox. Dados inventados."""

import json

import instagram_estoque
import servidor_sandbox

RESPOSTA = {
    "source": {"read_at": "2026-10-28T16:45:00.000Z", "codes_since": "2026-10-27", "error": None, "error_at": None},
    "items": [
        {"code": "MR21001", "title": "HONDA CB 500X 2024/2024", "posts": 6, "last_post_day": "2026-10-26",
         "days_without_post": 2, "views": 18450, "reach": 9100, "ad_url": "https://mrmotos.com.br/motos/honda-cb-500x/",
         "best_post": {"post_id": 7, "permalink": "https://www.instagram.com/reel/ABC/", "lift": 2.1}},
        {"code": "MR21002", "title": "YAMAHA MT-07", "posts": 0, "last_post_day": None, "days_without_post": 31,
         "views": None, "reach": None, "ad_url": None, "best_post": None},
        {"code": "../etc", "posts": 9},
        {"code": "MR21003", "posts": "x", "views": -5, "ad_url": "https://outro.site/x",
         "best_post": {"permalink": "javascript:alert(1)"}},
    ],
}


def test_normalizar_por_codigo_e_so_links_confiaveis():
    dados = instagram_estoque.normalizar(RESPOSTA, lido_em="2026-10-28T14:00")
    assert set(dados["motos"]) == {"MR21001", "MR21002", "MR21003"}
    cb = dados["motos"]["MR21001"]
    assert cb == {"posts": 6, "ultimo_post": "2026-10-26", "dias_sem_post": 2, "views": 18450, "alcance": 9100,
                  "melhor_post": "https://www.instagram.com/reel/ABC/"}
    assert dados["motos"]["MR21002"]["views"] is None and dados["motos"]["MR21002"]["dias_sem_post"] == 31
    estranho = dados["motos"]["MR21003"]
    assert estranho["posts"] == 0 and estranho["views"] == 0 and estranho["melhor_post"] is None
    assert dados["por_anuncio"] == {"https://mrmotos.com.br/motos/honda-cb-500x/": "MR21001"}
    assert dados["estoque_lido_em"] == "2026-10-28T16:45:00.000Z" and dados["lido_em"] == "2026-10-28T14:00"


def test_sem_token_usa_a_ultima_leitura(tmp_path, monkeypatch):
    monkeypatch.setattr(instagram_estoque, "token", lambda: None)
    assert instagram_estoque.atualizar(str(tmp_path)) == (None, "variável MRMOTOS_IGINTEL_TOKEN_PAINEL não definida")
    instagram_estoque.gravar({"lido_em": "ontem", "motos": {}}, str(tmp_path))
    dados, erro = instagram_estoque.atualizar(str(tmp_path))
    assert dados["lido_em"] == "ontem" and erro


def test_ig_intel_fora_do_ar_diz_a_hora_e_nao_expoe_o_token(tmp_path, monkeypatch):
    monkeypatch.setattr(instagram_estoque, "token", lambda: "igi_SEGREDO")
    def falha(chave, url):
        raise ConnectionRefusedError(f"recusado com {chave}")
    monkeypatch.setattr(instagram_estoque, "buscar", falha)
    dados, erro = instagram_estoque.atualizar(str(tmp_path))
    assert dados is None and "igi_SEGREDO" not in erro
    assert erro.startswith("não consegui consultar o ig-intel às ")


def test_leitura_ok_grava_na_pasta_pedida(tmp_path, monkeypatch):
    monkeypatch.setattr(instagram_estoque, "token", lambda: "t")
    monkeypatch.setattr(instagram_estoque, "buscar", lambda chave, url: instagram_estoque.normalizar(RESPOSTA))
    dados, erro = instagram_estoque.atualizar(str(tmp_path))
    assert erro is None
    salvo = json.loads((tmp_path / instagram_estoque.ARQUIVO).read_text(encoding="utf-8"))
    assert salvo["motos"]["MR21001"]["views"] == 18450


def test_buscar_manda_o_token_no_cabecalho(monkeypatch):
    pedidos = []

    class Resposta:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps(RESPOSTA).encode()

    def abrir(req, timeout):
        pedidos.append(req)
        return Resposta()

    monkeypatch.setattr(instagram_estoque.urllib.request, "urlopen", abrir)
    dados = instagram_estoque.buscar("igi_x", "http://127.0.0.1:8787/api/stock/vehicles?state=estoque")
    assert pedidos[0].get_header("Authorization") == "Bearer igi_x"
    assert pedidos[0].full_url.endswith("/api/stock/vehicles?state=estoque")
    assert dados["motos"]["MR21001"]["posts"] == 6


def test_nada_que_identifique_o_veiculo_ou_cliente():
    texto = json.dumps(instagram_estoque.normalizar(RESPOSTA)).lower()
    for palavra in ("placa", "chassi", "rm_id", "telefone", "cpf"):
        assert palavra not in texto


def test_sandbox_sintetico_tem_numeros_estaveis_pelo_anuncio(monkeypatch, tmp_path):
    central = {"motos": [{"url": "https://mrmotos.com.br/produtos/honda-cb-500f-2020-2021/"},
                         {"url": "https://mrmotos.com.br/produtos/yamaha-mt-03/"}]}
    (tmp_path / "estoque_central.json").write_text(json.dumps(central), encoding="utf-8")
    monkeypatch.setattr(servidor_sandbox.servidor, "DADOS_DIR", str(tmp_path))
    um, dois = servidor_sandbox.instagram_sintetico(), servidor_sandbox.instagram_sintetico()
    assert um["motos"] == dois["motos"] and len(um["motos"]) == 2
    codigo = um["por_anuncio"]["https://mrmotos.com.br/produtos/yamaha-mt-03/"]
    assert instagram_estoque.RE_CODIGO.fullmatch(codigo)
    assert um["motos"][codigo]["posts"] >= 0


def test_rota_do_sandbox_guarda_a_leitura_e_diz_o_motivo(monkeypatch, tmp_path):
    monkeypatch.setattr(servidor_sandbox, "SINTETICO", False)
    monkeypatch.setattr(servidor_sandbox, "SANDBOX_DADOS_DIR", str(tmp_path))
    monkeypatch.setattr(servidor_sandbox, "_instagram", {"ate": 0.0, "dados": None})
    leituras = []

    def atualizar(pasta):
        leituras.append(pasta)
        return instagram_estoque.normalizar(RESPOSTA), None
    monkeypatch.setattr(servidor_sandbox.instagram_estoque, "atualizar", atualizar)
    um = servidor_sandbox.instagram_ao_vivo()
    dois = servidor_sandbox.instagram_ao_vivo()
    assert leituras == [str(tmp_path)] and um is dois   # a segunda usa a leitura guardada (10 minutos)
    assert um["motos"]["MR21001"]["views"] == 18450 and um["erro"] is None and um["sintetico"] is False



def test_rota_do_sandbox_sem_token_diz_o_motivo(monkeypatch, tmp_path):
    monkeypatch.setattr(servidor_sandbox, "SINTETICO", False)
    monkeypatch.setattr(servidor_sandbox, "SANDBOX_DADOS_DIR", str(tmp_path))
    monkeypatch.setattr(servidor_sandbox, "_instagram", {"ate": 0.0, "dados": None})
    monkeypatch.setattr(servidor_sandbox.instagram_estoque, "token", lambda: None)
    sem = servidor_sandbox.instagram_ao_vivo()
    assert sem["motos"] == {} and "MRMOTOS_IGINTEL_TOKEN_PAINEL" in sem["erro"]


# ── Ficha da moto: todos os posts de uma moto e a capa de cada um (pedido do dono, 2026-10-28) ──

POSTS = {
    "code": "MR21001",
    "items": [
        {"post_id": 31, "permalink": "https://www.instagram.com/p/C1/", "media_type": "carousel", "published_day": "2026-10-25",
         "has_thumbnail": True, "views": 9000, "reach": 14619, "lift": 2.27, "lift_age": "D7", "lift_is_provisional": False,
         "method": "caption", "confidence": 1.0},
        {"post_id": 30, "permalink": "https://www.instagram.com/reel/R1/", "media_type": "reel", "published_day": "2026-10-20",
         "has_thumbnail": True, "views": 18869, "reach": 11000, "lift": 1.42, "lift_age": "D7", "lift_is_provisional": False},
        {"post_id": 29, "permalink": "javascript:alert(1)", "media_type": "story", "published_day": "ontem",
         "has_thumbnail": False, "views": -3, "reach": None, "lift": float("nan"), "lift_age": "D99", "lift_is_provisional": "sim"},
        {"post_id": True, "permalink": "https://www.instagram.com/p/X/"},
        {"post_id": "32", "permalink": "https://www.instagram.com/p/Y/"},
    ],
}


class _Resposta:
    def __init__(self, corpo, tipo="application/json"):
        self.headers, self.corpo = {"Content-Type": tipo}, corpo

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n=-1):
        return self.corpo[:n] if n >= 0 else self.corpo


def test_posts_da_moto_marca_o_de_maior_alcance_e_so_aceita_links_do_instagram():
    dados = instagram_estoque.normalizar_posts(POSTS, "MR21001")
    assert dados["codigo"] == "MR21001" and [p["id"] for p in dados["posts"]] == [31, 30, 29]
    carrossel, reels, estranho = dados["posts"]
    # o carrossel alcançou mais gente; o reels teve mais visualizações (que contam repetições)
    assert carrossel["mais_visto"] is True and reels["mais_visto"] is False and estranho["mais_visto"] is False
    assert carrossel == {"id": 31, "link": "https://www.instagram.com/p/C1/", "tipo": "carousel", "dia": "2026-10-25",
                         "views": 9000, "alcance": 14619, "lift": 2.27, "lift_idade": "D7", "provisorio": False,
                         "capa": "/api/instagram-estoque/capa/31", "mais_visto": True}
    assert estranho["link"] is None and estranho["tipo"] is None and estranho["dia"] is None
    assert estranho["lift"] is None and estranho["lift_idade"] is None and estranho["provisorio"] is False
    assert estranho["capa"] is None and estranho["views"] == 0


def test_mais_visto_empata_pelas_visualizacoes_e_depois_pelo_mais_novo():
    um = {"post_id": 2, "published_day": "2026-10-20", "reach": 500, "views": 700}
    dois = {"post_id": 1, "published_day": "2026-10-10", "reach": 500, "views": 900}
    tres = {"post_id": 3, "published_day": "2026-10-25", "reach": 500, "views": 900}

    def marcado(itens):
        return [p["id"] for p in instagram_estoque.normalizar_posts({"items": itens}, "MR21001")["posts"] if p["mais_visto"]]
    assert marcado([um, dois]) == [1]
    assert marcado([tres, dois]) == [3]
    assert marcado([um]) == [], "com um post só, nenhum é marcado"
    assert marcado([{"post_id": 4}, {"post_id": 5}]) == [], "sem números, nenhum é marcado"


def test_buscar_posts_pede_a_moto_pelo_codigo_com_o_token(monkeypatch):
    pedidos = []

    def abrir(req, timeout):
        pedidos.append(req)
        return _Resposta(json.dumps(POSTS).encode())
    monkeypatch.setattr(instagram_estoque.urllib.request, "urlopen", abrir)
    dados = instagram_estoque.buscar_posts("igi_x", "MR21001", api="http://127.0.0.1:8787/api")
    assert pedidos[0].full_url == "http://127.0.0.1:8787/api/stock/vehicles/MR21001/posts"
    assert pedidos[0].get_header("Authorization") == "Bearer igi_x" and len(dados["posts"]) == 3
    for ruim in ("../tokens", "MR2100", "MR21001/../x", None):
        try:
            instagram_estoque.buscar_posts("igi_x", ruim)
            assert False, f"aceitou {ruim!r}"
        except ValueError:
            pass
    assert len(pedidos) == 1, "código inválido não chega ao ig-intel"
    assert instagram_estoque.API.endswith("/api")


def test_posts_da_moto_sem_token_fora_do_ar_e_moto_desconhecida(monkeypatch):
    monkeypatch.setattr(instagram_estoque, "token", lambda: None)
    assert instagram_estoque.posts_da_moto("MR21001") == (None, "variável MRMOTOS_IGINTEL_TOKEN_PAINEL não definida")
    monkeypatch.setattr(instagram_estoque, "token", lambda: "igi_SEGREDO")

    def nao_conhece(chave, codigo, api=None):
        raise instagram_estoque.urllib.error.HTTPError("u", 404, "não", {}, None)
    monkeypatch.setattr(instagram_estoque, "buscar_posts", nao_conhece)
    assert instagram_estoque.posts_da_moto("MR21001") == ({"codigo": "MR21001", "posts": []}, None)

    def fora(chave, codigo, api=None):
        raise ConnectionRefusedError(f"recusado com {chave}")
    monkeypatch.setattr(instagram_estoque, "buscar_posts", fora)
    dados, erro = instagram_estoque.posts_da_moto("MR21001")
    assert dados is None and "igi_SEGREDO" not in erro and erro.startswith("não consegui consultar o ig-intel às ")
    assert instagram_estoque.posts_da_moto("../x") == (None, "código de moto inválido")


def test_capa_so_jpeg_de_tamanho_razoavel(monkeypatch):
    pedidos, proxima = [], {}

    def abrir(req, timeout):
        pedidos.append(req.full_url)
        return proxima["r"]
    monkeypatch.setattr(instagram_estoque.urllib.request, "urlopen", abrir)
    jpeg = b"\xff\xd8\xff\xe0" + b"x" * 100
    proxima["r"] = _Resposta(jpeg, "image/jpeg")
    assert instagram_estoque.buscar_capa("t", 31, api="http://ig/api") == jpeg
    assert pedidos[-1] == "http://ig/api/posts/31/thumb"
    proxima["r"] = _Resposta(b"<html>", "text/html")
    assert instagram_estoque.buscar_capa("t", 31) is None
    proxima["r"] = _Resposta(b"<html>", "image/jpeg")
    assert instagram_estoque.buscar_capa("t", 31) is None, "o conteúdo precisa ser JPEG de verdade"
    proxima["r"] = _Resposta(b"\xff\xd8\xff" + b"x" * instagram_estoque.CAPA_MAX, "image/jpeg")
    assert instagram_estoque.buscar_capa("t", 31) is None, "capa grande demais"
    try:
        instagram_estoque.buscar_capa("t", "1/../../tokens")
        assert False, "aceitou post inválido"
    except ValueError:
        pass


def test_rotas_do_sandbox_so_aceitam_codigo_e_post_validos():
    assert servidor_sandbox.ROTA_POSTS.match("/api/instagram-estoque/MR21001/posts")[1] == "MR21001"
    assert servidor_sandbox.ROTA_CAPA.match("/api/instagram-estoque/capa/31")[1] == "31"
    for ruim in ("/api/instagram-estoque/MR2100/posts", "/api/instagram-estoque/../tokens/posts",
                 "/api/instagram-estoque/MR21001/posts/x"):
        assert not servidor_sandbox.ROTA_POSTS.match(ruim)
    for ruim in ("/api/instagram-estoque/capa/0", "/api/instagram-estoque/capa/-1", "/api/instagram-estoque/capa/1a"):
        assert not servidor_sandbox.ROTA_CAPA.match(ruim)


def test_posts_do_sandbox_guardados_e_falha_tenta_de_novo(monkeypatch):
    monkeypatch.setattr(servidor_sandbox, "SINTETICO", False)
    monkeypatch.setattr(servidor_sandbox, "_posts", {})
    leituras = []

    def posts_da_moto(codigo):
        leituras.append(codigo)
        if len(leituras) == 1:
            return None, "não consegui consultar o ig-intel às 10:00 (URLError)"
        return instagram_estoque.normalizar_posts(POSTS, codigo), None
    monkeypatch.setattr(servidor_sandbox.instagram_estoque, "posts_da_moto", posts_da_moto)
    falhou = servidor_sandbox.posts_ao_vivo("MR21001")
    assert falhou["posts"] == [] and falhou["erro"] and falhou["sintetico"] is False
    servidor_sandbox._posts["MR21001"] = (0.0, falhou)      # passou o minuto da falha
    ok = servidor_sandbox.posts_ao_vivo("MR21001")
    de_novo = servidor_sandbox.posts_ao_vivo("MR21001")
    assert leituras == ["MR21001", "MR21001"] and ok is de_novo and ok["erro"] is None and len(ok["posts"]) == 3


def test_posts_sinteticos_batem_com_o_card(monkeypatch, tmp_path):
    central = {"motos": [{"url": "https://mrmotos.com.br/produtos/honda-cb-500f-2020-2021/"},
                         {"url": "https://mrmotos.com.br/produtos/yamaha-mt-03/"}]}
    (tmp_path / "estoque_central.json").write_text(json.dumps(central), encoding="utf-8")
    monkeypatch.setattr(servidor_sandbox.servidor, "DADOS_DIR", str(tmp_path))
    card = servidor_sandbox.instagram_sintetico()["motos"]
    for codigo, numeros in card.items():
        um, dois = servidor_sandbox.posts_sinteticos(codigo), servidor_sandbox.posts_sinteticos(codigo)
        assert um == dois and len(um["posts"]) == numeros["posts"]
        assert all(p["link"].startswith("https://www.instagram.com/") and p["capa"] is None for p in um["posts"])
        assert sum(p["mais_visto"] for p in um["posts"]) == (1 if numeros["posts"] >= 2 else 0)
    assert servidor_sandbox.posts_sinteticos("MR99999") == {"codigo": "MR99999", "posts": []}


def test_ficha_sem_dado_de_cliente_nem_do_veiculo():
    texto = json.dumps(instagram_estoque.normalizar_posts(POSTS, "MR21001")).lower()
    for palavra in ("placa", "chassi", "rm_id", "telefone", "cpf", "method", "confidence"):
        assert palavra not in texto
