# -*- coding: utf-8 -*-
"""Servidor do painel: login, cabeçalhos de segurança, retomadas (desfazer só o próprio) e auditoria."""

import base64
import http.client
import http.server
import json
import os
import sys
import re
import threading

import pytest

from conftest import carregar


@pytest.fixture
def servidor(projeto, tmp_path, monkeypatch):
    sys.path.insert(0, projeto)   # servidor.py importa vigiar.py do mesmo diretório
    srv_mod = carregar(os.path.join(projeto, "servidor.py"), "servidor_teste")
    sys.path.remove(projeto)
    dados = tmp_path / "dados"
    dados.mkdir()
    for nome, arq in (("USUARIOS_PATH", "painel_usuarios.json"), ("RETOMADAS_PATH", "retomadas.json"),
                      ("RETOMADOS_PATH", "retomados.json"), ("VENDAS_PATH", "vendas.json"),
                      ("REGISTROS_LOG_PATH", "registros_log.jsonl"), ("METAS_PATH", "metas.json"),
                      ("VENDEDORES_INATIVOS_PATH", "vendedores_inativos.json")):
        monkeypatch.setattr(srv_mod, nome, str(dados / arq))
    monkeypatch.setattr(srv_mod, 'AJUSTES_PATH', str(dados / 'ajustes_leads.json'))
    monkeypatch.setattr(srv_mod, 'BASE', projeto)
    monkeypatch.setattr(srv_mod, "ITERACOES", 1000)   # teste rápido; a senha real usa 600 mil
    usuarios = {}
    for nome in ("ana", "beto"):
        salt = "00" * 16
        usuarios[nome] = {"salt": salt, "hash": srv_mod.hash_senha("senha-segura-123", salt), "iteracoes": srv_mod.ITERACOES}
    usuarios["ana"]["gerente"] = True                # gerente só com marcação explícita (auditoria P-04, 2026-11-01)
    usuarios["beto"]["vendedor"] = "Beto Vendedor"   # login ligado a vendedor: não define metas
    (dados / "painel_usuarios.json").write_text(json.dumps(usuarios), encoding="utf-8")
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), srv_mod.PainelHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv_mod, srv.server_address[1], dados
    srv.shutdown()


def pedir(porta, metodo, caminho, usuario=None, corpo=None, tipo="application/json", senha="senha-segura-123", extra=None):
    con = http.client.HTTPConnection("127.0.0.1", porta, timeout=10)
    cab = dict(extra or {})
    if usuario:
        cab["Authorization"] = "Basic " + base64.b64encode(f"{usuario}:{senha}".encode()).decode()
    if corpo is not None:
        cab["Content-Type"] = tipo
        corpo = json.dumps(corpo).encode()
    con.request(metodo, caminho, body=corpo, headers=cab)
    r = con.getresponse()
    dados = r.read()
    return r.status, dict(r.getheaders()), (json.loads(dados) if dados and r.getheader("Content-Type", "").startswith("application/json") else dados)


def test_sem_senha_nao_entra(servidor):
    _, porta, _ = servidor
    assert pedir(porta, "GET", "/api/eu")[0] == 401


def test_token_do_convite_nao_vai_para_o_log(servidor, monkeypatch):
    import io
    _, porta, _ = servidor
    log = io.StringIO()
    monkeypatch.setattr(sys, "stderr", log)
    pedir(porta, "GET", "/primeiro-acesso.html?usuario=novo&token=SEGREDO-DO-CONVITE")
    pedir(porta, "GET", "/api/primeiro-acesso?usuario=novo&token=SEGREDO-DO-CONVITE")
    assert "token=***" in log.getvalue()
    assert "SEGREDO-DO-CONVITE" not in log.getvalue()


def test_rajada_de_conexoes_nao_e_recusada(projeto):
    """O proxy do Tailscale pede os ~15 arquivos da página ao mesmo tempo. Com a fila padrão do Python (5), o Windows
    recusava o excesso, o proxy devolvia 502 e, sem um dos scripts, o painel ficava em "Carregando" (2026-10-23)."""
    import time
    import urllib.request
    sys.path.insert(0, projeto)
    m = carregar(os.path.join(projeto, 'servidor.py'), 'servidor_rajada')
    sys.path.remove(projeto)
    assert m.ServidorPainel.request_queue_size >= 64
    srv = m.ServidorPainel(('127.0.0.1', 0), m.PainelHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    porta, n = srv.server_address[1], 60
    barreira, resultados = threading.Barrier(n), []
    # Aquecimento: o 1º pedido de um processo novo prepara o Python (tipos de arquivo etc.) e segura os outros
    with urllib.request.urlopen(f'http://127.0.0.1:{porta}/login.html', timeout=20) as r:
        assert r.status == 200

    def pedir_um():
        barreira.wait()
        inicio = time.monotonic()
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{porta}/login.html', timeout=20) as r:
                resultados.append((r.status, time.monotonic() - inicio))
        except OSError as e:
            resultados.append((type(e).__name__, time.monotonic() - inicio))
    try:
        threads = [threading.Thread(target=pedir_um) for _ in range(n)]
        [t.start() for t in threads]
        [t.join() for t in threads]
    finally:
        srv.shutdown()
    assert [r for r, _ in resultados].count(200) == n, resultados
    # Com a fila cheia, a conexão só entra na nova tentativa do sistema (1 s ou mais): ninguém pode depender dela
    assert max(t for _, t in resultados) < 2.5, max(t for _, t in resultados)


def test_senha_no_endereco_nao_vai_para_o_log(servidor, monkeypatch):
    # Com o login.js sem carregar, o formulário ia por GET e a senha aparecia no endereço e no log (2026-10-23)
    import io
    _, porta, _ = servidor
    log = io.StringIO()
    monkeypatch.setattr(sys, "stderr", log)
    pedir(porta, "GET", "/login.html?username=ana&password=SENHA-DE-TESTE")
    assert "password=***" in log.getvalue() and "SENHA-DE-TESTE" not in log.getvalue()


@pytest.mark.parametrize("pasta", ["dashboard", "sandbox_painel"])
@pytest.mark.parametrize("pagina", ["login.html", "primeiro-acesso.html"])
def test_formulario_de_senha_vai_por_post(pasta, pagina):
    # Sem o script da página, o navegador envia o formulário sozinho: por POST, a senha vai no corpo, não no endereço
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(raiz, pasta, pagina), encoding="utf-8") as f:
        formularios = re.findall(r"<form\s[^>]*>", f.read())
    assert formularios and all(re.search(r'method="post"', fm, re.I) for fm in formularios), formularios


@pytest.mark.parametrize("pagina", ["login.html", "primeiro-acesso.html"])
def test_pagina_de_entrar_carrega_estilos_e_scripts_sem_login(servidor, pagina):
    """Tudo o que a página de entrar pede sai sem login. O apple.css voltava 303 para o login e a página aparecia sem
    o visual (bateria de usabilidade, 2026-11-04)."""
    _, porta, _ = servidor
    status, _, corpo = pedir(porta, "GET", "/" + pagina)
    assert status == 200
    recursos = re.findall(r'(?:href|src)="([^"/:][^":]*\.(?:css|js))"', corpo.decode("utf-8"))
    assert "apple.css" in recursos and "style.css" in recursos, recursos
    for recurso in recursos:
        assert pedir(porta, "GET", "/" + recurso)[0] == 200, recurso


def test_pedido_lento_vai_para_o_log_com_o_tempo(servidor, monkeypatch):
    import io
    m, porta, _ = servidor
    log = io.StringIO()
    monkeypatch.setattr(sys, "stderr", log)
    pedir(porta, "GET", "/api/eu", "ana")                  # rotina rápida: fora do log
    assert "/api/eu" not in log.getvalue()
    monkeypatch.setattr(m, "LENTO_SEGUNDOS", 0.0)           # agora tudo conta como lento
    pedir(porta, "GET", "/api/eu", "ana")
    assert "/api/eu" in log.getvalue() and "(lento: " in log.getvalue()


def test_gerente_ligado_a_vendedor_continua_gerente(servidor):
    m, porta, _ = servidor
    assert pedir(porta, "GET", "/api/eu", "ana")[2]["gerente"] is True        # marcado como gerente
    assert pedir(porta, "GET", "/api/eu", "beto")[2]["gerente"] is False      # vendedor comum
    assert pedir(porta, "GET", "/api/uso-tokens", "beto")[0] == 403
    usuarios = m.carregar(m.USUARIOS_PATH, {})
    usuarios["beto"]["gerente"] = True                                       # gerente que também atende
    m.salvar(m.USUARIOS_PATH, usuarios)
    assert pedir(porta, "GET", "/api/eu", "beto")[2]["gerente"] is True
    assert pedir(porta, "GET", "/api/uso-tokens", "beto")[0] == 200
    # Metas e vendedores ativos também são do gerente, mesmo ligado a um vendedor
    assert pedir(porta, "POST", "/api/metas", "beto", {"mes": "2026-09", "loja": 20})[0] == 200
    assert pedir(porta, "POST", "/api/vendedores", "beto", {"vendedor": "Bruna Costa", "ativo": False})[0] == 200


def test_data_js_e_lido_uma_vez_e_relido_quando_muda(servidor, tmp_path, monkeypatch):
    m, _, _ = servidor
    dash = tmp_path / 'dash_cache'
    dash.mkdir()
    monkeypatch.setattr(m, 'DASHBOARD_DIR', str(dash))
    arq = dash / 'data.js'
    arq.write_text('const DASHBOARD_DATA = {"conversas": [{"id": "a1"}]};', encoding='utf-8')
    primeiro = m.dados_painel()
    primeiro['conversas'] = []                      # filtrar a cópia não estraga o que está guardado
    marca = os.stat(arq).st_mtime_ns
    arq.write_text('const DASHBOARD_DATA = {"conversas": [{"id": "b2"}]};', encoding='utf-8')
    os.utime(arq, ns=(marca, marca))                # mesmo tamanho e mesma data: vale a cópia guardada
    assert [c['id'] for c in m.dados_painel()['conversas']] == ['a1']
    os.utime(arq, ns=(marca + 10**9, marca + 10**9))   # o atualizar.py trocou o arquivo
    assert [c['id'] for c in m.dados_painel()['conversas']] == ['b2']


def test_bloqueio_por_aparelho_usa_o_endereco_acrescentado_pelo_tailscale(servidor):
    m, _, _ = servidor
    h = m.PainelHandler.__new__(m.PainelHandler)
    h.client_address = ("127.0.0.1", 50000)
    h.headers = {"X-Forwarded-For": "1.2.3.4, 100.64.0.7"}   # o primeiro vem do cliente e é forjável
    assert h.origem() == "tailscale:100.64.0.7"


def test_status_informa_monitoramento_atual_sem_depender_da_ultima_rodada(servidor, monkeypatch):
    m, porta, _ = servidor
    monkeypatch.setattr(m.vigiar, 'monitoramento', lambda: {'estado': 'parado', 'em': None})
    codigo, _, corpo = pedir(porta, 'GET', '/api/status', 'ana')
    assert codigo == 200
    assert corpo['monitoramento']['estado'] == 'parado'


def test_historico_protegido_paginado_e_filtros_invalidos(servidor):
    _, porta, _ = servidor
    assert pedir(porta, 'GET', '/api/historico-ia')[0] == 401
    assert pedir(porta, 'GET', '/api/historico-ia', 'beto')[0] == 403
    status, _, r = pedir(porta, 'GET', '/api/historico-ia?fonte=chamadas', 'ana')
    assert status == 200 and r['total'] == 0 and r['registros'] == []
    assert pedir(porta, 'GET', '/api/historico-ia?inicio=2026-02-30', 'ana')[0] == 400
    assert pedir(porta, 'GET', '/api/historico-ia?pagina=1&pagina=2', 'ana')[0] == 400
    assert pedir(porta, 'GET', '/api/historico-ia?cotacao=nan', 'ana')[0] == 400


def test_browser_nao_reutiliza_basic_guardado(servidor):
    _, porta, _ = servidor
    con = http.client.HTTPConnection('127.0.0.1', porta)
    con.request('GET', '/api/eu', headers={'Sec-Fetch-Mode': 'cors',
        'Authorization': 'Basic ' + base64.b64encode(b'ana:senha-segura-123').decode()})
    r = con.getresponse(); r.read()
    assert r.status == 401
    assert pedir(porta, 'GET', '/api/eu', 'ana')[0] == 200


def test_login_cookie_saida_e_revogacao(servidor):
    m, porta, dados = servidor
    status, cab, _ = pedir(porta, 'POST', '/api/login', corpo={'usuario': 'ana', 'senha': 'senha-segura-123'})
    assert status == 200
    assert 'HttpOnly' in cab['Set-Cookie'] and 'SameSite=Strict' in cab['Set-Cookie']
    cookie = cab['Set-Cookie'].split(';')[0]
    def via_cookie(metodo, url, body=None):
        con = http.client.HTTPConnection('127.0.0.1', porta)
        con.request(metodo, url, headers={'Cookie': cookie, 'Content-Type': 'application/json'}, body=body)
        r = con.getresponse()
        r.read()
        return r.status
    assert via_cookie('GET', '/api/eu') == 200
    assert via_cookie('POST', '/api/sair', '{}') == 200
    assert via_cookie('GET', '/api/eu') == 401
    _, cab, _ = pedir(porta, 'POST', '/api/login', corpo={'usuario': 'ana', 'senha': 'senha-segura-123'})
    cookie = cab['Set-Cookie'].split(';')[0]
    u = m.carregar(m.USUARIOS_PATH, {})
    u.pop('ana')
    m.salvar(m.USUARIOS_PATH, u)
    assert via_cookie('GET', '/api/eu') == 401


def test_cookie_lido_com_limite_de_tamanho(servidor):
    """A sessão sai do cabeçalho Cookie por um split simples e só até COOKIE_MAX_BYTES: cabeçalho maior
    é tratado como sem sessão, antes de qualquer outro processamento."""
    m, porta, _ = servidor
    assert m.token_da_sessao("mrmotos_sessao=abc") == "abc"
    assert m.token_da_sessao("tema=escuro; mrmotos_sessao=abc; outro=1") == "abc"
    assert m.token_da_sessao('mrmotos_sessao="abc"') == "abc"
    assert m.token_da_sessao("outro=1") is None and m.token_da_sessao("") is None and m.token_da_sessao(None) is None
    assert m.token_da_sessao("mrmotos_sessao=") is None
    grande = "preferencia=" + "x" * m.COOKIE_MAX_BYTES + "; mrmotos_sessao=abc"
    assert m.token_da_sessao(grande) is None

    _, cab, _ = pedir(porta, 'POST', '/api/login', corpo={'usuario': 'ana', 'senha': 'senha-segura-123'})
    cookie = cab['Set-Cookie'].split(';')[0]
    def eu(cabecalho_cookie):
        con = http.client.HTTPConnection('127.0.0.1', porta, timeout=10)
        con.request('GET', '/api/eu', headers={'Cookie': cabecalho_cookie, 'Sec-Fetch-Mode': 'cors'})
        r = con.getresponse()
        r.read()
        return r.status
    assert eu(cookie) == 200
    assert eu("tema=escuro; " + cookie) == 200
    assert eu("preferencia=" + "x" * m.COOKIE_MAX_BYTES + "; " + cookie) == 401


def test_correcoes_auditadas_e_transferencia_so_gerente(servidor):
    m, porta, dados = servidor
    equipe = m.carregar(m.USUARIOS_PATH, {}); equipe['beto']['escopo'] = 'equipe'; m.salvar(m.USUARIOS_PATH, equipe)   # vendedor liberado para a equipe (sem isso, só a carteira: P-04)
    assert pedir(porta, 'POST', '/api/ajustes', 'beto', {'id': 'c1', 'campos': {'funil': 'proposta'}})[0] == 200
    assert pedir(porta, 'POST', '/api/ajustes', 'beto', {'id': 'c1', 'campos': {'responsavel': 'Ana'}})[0] == 403
    assert pedir(porta, 'POST', '/api/ajustes', 'ana', {'id': 'c1', 'campos': {'funil': 'inventado'}})[0] == 400
    assert pedir(porta, 'POST', '/api/ajustes', 'ana', {'id': 'c1', 'campos': {'score_geral': 10}})[0] == 400
    assert pedir(porta, 'GET', '/api/ajustes', 'ana')[2]['c1']['campos'] == {'funil': 'proposta'}
    assert pedir(porta, 'POST', '/api/ajustes', 'ana', {'id': 'c1', 'campos': {}})[0] == 200
    log = [json.loads(l) for l in (dados / 'registros_log.jsonl').read_text(encoding='utf-8').splitlines()]
    assert log[-1]['antes']['campos']['funil'] == 'proposta' and log[-1]['depois'] is None


def test_carteira_filtra_dados_conversas_registros_e_post(servidor, tmp_path, monkeypatch):
    m, porta, dados = servidor
    dash = tmp_path / 'dashboard'
    dash.mkdir()
    monkeypatch.setattr(m, 'DASHBOARD_DIR', str(dash))
    conteudo = {'meta': {}, 'templates_retomada': ['privado'], 'conversas': [
        {'id': 'meu', 'vendedor_principal': 'Beto Vendedor', 'nome': 'Cliente B'},
        {'id': 'outro', 'vendedor_principal': 'Ana', 'nome': 'Segredo A'}]}
    (dash / 'data.js').write_text('const DASHBOARD_DATA = ' + json.dumps(conteudo) + ';', encoding='utf-8')
    (dash / 'mensagens.js').write_text('window.MENSAGENS = {};', encoding='utf-8')
    usuarios = m.carregar(m.USUARIOS_PATH, {})
    usuarios['beto']['escopo'] = 'carteira'
    m.salvar(m.USUARIOS_PATH, usuarios)
    m.salvar(m.RETOMADAS_PATH, {'meu': [], 'outro': [{'obs': 'segredo'}]})
    assert pedir(porta, 'GET', '/api/retomadas', 'beto')[2] == {'meu': []}
    for url in ('/data.js', '/data.js?x=1', '/%64ata.js'):
        status, _, body = pedir(porta, 'GET', url, 'beto')
        assert status == 200 and b'Segredo A' not in body and b'Cliente B' in body
    assert pedir(porta, 'GET', '/mensagens.js', 'beto')[0] == 403
    assert pedir(porta, 'GET', '/api/conversa/outro', 'beto')[0] == 403
    assert pedir(porta, 'POST', '/api/retomadas', 'beto', {'id': 'outro', 'resultado': 'tentativa'})[0] == 403
    assert pedir(porta, 'POST', '/api/retomadas', 'beto', {'id': 'meu', 'resultado': 'tentativa'})[0] == 200
    assert b'Segredo A' in pedir(porta, 'GET', '/data.js', 'ana')[2]


def test_carteira_recebe_data_js_comprimido_e_contagens_da_propria_carteira(servidor, tmp_path, monkeypatch):
    """Bateria de usabilidade de 2026-11-03: o data.js da carteira saía sem gzip (4,4 vezes o do gerente) e o
    rodapé dizia "174 de 58 conversas classificadas", com as contagens da loja inteira."""
    import gzip
    m, porta, _ = servidor
    dash = tmp_path / 'dashboard'
    dash.mkdir()
    monkeypatch.setattr(m, 'DASHBOARD_DIR', str(dash))
    meta_loja = {'total_conversas': 3, 'classificadas_por_ia': 3, 'analises_desatualizadas': 2, 'processado_em': 'x'}
    conteudo = {'meta': meta_loja, 'templates_retomada': [], 'conversas': [
        {'id': 'meu1', 'vendedor_principal': 'Beto Vendedor', 'fonte': 'ia', 'validade_ia': {'estado': 'desatualizada'}},
        {'id': 'meu2', 'vendedor_principal': 'Beto Vendedor', 'fonte': 'regras', 'validade_ia': {'estado': 'valida'}},
        {'id': 'outro', 'vendedor_principal': 'Ana', 'fonte': 'ia', 'validade_ia': {'estado': 'desatualizada'}}]}
    (dash / 'data.js').write_text('const DASHBOARD_DATA = ' + json.dumps(conteudo) + ';', encoding='utf-8')
    usuarios = m.carregar(m.USUARIOS_PATH, {})
    usuarios['beto']['escopo'] = 'carteira'
    m.salvar(m.USUARIOS_PATH, usuarios)

    status, cab, corpo = pedir(porta, 'GET', '/data.js', 'beto', extra={'Accept-Encoding': 'gzip, deflate, br'})
    assert status == 200 and cab.get('Content-Encoding') == 'gzip'
    assert cab['Content-Length'] == str(len(corpo))
    texto = gzip.decompress(corpo).decode('utf-8')
    dados = json.loads(texto[texto.index('{'):texto.rindex('}') + 1])
    assert [c['id'] for c in dados['conversas']] == ['meu1', 'meu2']
    assert dados['meta'] == dict(meta_loja, total_conversas=2, classificadas_por_ia=1, analises_desatualizadas=1)

    # Sem gzip no pedido, sai como antes, sem compressão
    status, cab, corpo = pedir(porta, 'GET', '/data.js', 'beto')
    assert status == 200 and 'Content-Encoding' not in cab and corpo.startswith(b'const DASHBOARD_DATA = ')
    # HEAD diz o mesmo tamanho do GET comprimido, sem corpo
    status, cab, corpo = pedir(porta, 'HEAD', '/data.js', 'beto', extra={'Accept-Encoding': 'gzip'})
    assert status == 200 and cab.get('Content-Encoding') == 'gzip' and corpo == b''


def test_carteira_nao_recebe_copia_temporaria_nem_fluxo_alternativo(servidor, tmp_path, monkeypatch):
    """Auditoria de 2026-10-16: o filtro da carteira só reconhecia os nomes exatos data.js e mensagens.js.
    Uma cópia temporária largada na pasta (data.js.tmp) ou o fluxo do NTFS (data.js::$DATA) saíam inteiros."""
    m, porta, dados = servidor
    dash = tmp_path / 'dashboard'
    dash.mkdir()
    monkeypatch.setattr(m, 'DASHBOARD_DIR', str(dash))
    conteudo = 'const DASHBOARD_DATA = ' + json.dumps({'meta': {}, 'conversas': [
        {'id': 'meu', 'vendedor_principal': 'Beto Vendedor', 'nome': 'Cliente B'},
        {'id': 'outro', 'vendedor_principal': 'Ana', 'nome': 'Segredo A'}]}) + ';'
    for nome in ('data.js', 'data.js.tmp'):
        (dash / nome).write_text(conteudo, encoding='utf-8')
    for nome in ('mensagens.js', 'mensagens.js.tmp'):
        (dash / nome).write_text('window.MENSAGENS = {"outro": "Segredo A"};', encoding='utf-8')
    (dash / 'index.html').write_text('<!doctype html>painel', encoding='utf-8')
    usuarios = m.carregar(m.USUARIOS_PATH, {})
    usuarios['beto']['escopo'] = 'carteira'
    m.salvar(m.USUARIOS_PATH, usuarios)
    for url in ('/data.js.tmp', '/mensagens.js.tmp', '/data.js::$DATA', '/data.js%3A%3A%24DATA', '/mensagens.js::$DATA',
                '/DATA.JS', '/data.js.', '/data.js%20', '/data.js.TMP'):
        for metodo in ('GET', 'HEAD'):
            status, _, body = pedir(porta, metodo, url, 'beto')
            assert b'Segredo A' not in (body or b''), (metodo, url)
            assert status in (200, 403, 404), (metodo, url)
    # O painel em si continua abrindo para a carteira
    assert pedir(porta, 'GET', '/', 'beto')[0] == 200
    assert pedir(porta, 'GET', '/index.html', 'beto')[0] == 200
    # Arquivo que não é do painel não sai para a carteira, mesmo com extensão de código
    (dash / 'rascunho.js').write_text('// teste', encoding='utf-8')
    assert pedir(porta, 'GET', '/rascunho.js', 'beto')[0] == 404
    # Ninguém recebe cópia temporária nem fluxo alternativo, nem o gerente
    for url in ('/data.js.tmp', '/data.js::$DATA'):
        assert pedir(porta, 'GET', url, 'ana')[0] == 404, url


def test_lista_de_arquivos_da_carteira_cobre_o_painel(servidor):
    """Todo arquivo do painel versionado no git está na lista que a carteira pode baixar; dados nunca."""
    import subprocess
    m = servidor[0]
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        saida = subprocess.run(['git', 'ls-files', 'dashboard'], cwd=raiz, capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip('git indisponível')
    versionados = {linha[len('dashboard/'):] for linha in saida.splitlines() if linha}
    assert versionados and versionados <= m.ARQUIVOS_DO_PAINEL, versionados - m.ARQUIVOS_DO_PAINEL
    assert not set(m.ARQUIVOS_DE_DADOS) & m.ARQUIVOS_DO_PAINEL


def test_icone_da_tela_inicial_sai_sem_login_e_para_a_carteira(servidor):
    """O Safari busca o ícone ao pôr o atalho na tela inicial: sem ele, o iPhone mostra só uma letra. Não tem dado
    nenhum, então sai sem login e também para o login de vendedor (2026-11-04)."""
    _, porta, _ = servidor
    for arquivo in ('/apple-touch-icon.png', '/favicon.png'):
        for usuario in (None, 'beto', 'ana'):
            status, cab, corpo = pedir(porta, 'GET', arquivo, usuario)
            assert status == 200, (arquivo, usuario, status)
            assert cab.get('Content-type', cab.get('Content-Type', '')).startswith('image/png')
            assert corpo[:8] == b'\x89PNG\r\n\x1a\n'
    # O resto continua pedindo login
    assert pedir(porta, 'GET', '/index.html')[0] in (302, 303, 401)


@pytest.mark.parametrize("pasta", ["dashboard", "sandbox_painel"])
@pytest.mark.parametrize("pagina", ["index.html", "login.html"])
def test_paginas_apontam_o_icone_e_o_nome_do_atalho(pasta, pagina):
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(raiz, pasta, pagina), encoding="utf-8") as f:
        texto = f.read()
    assert '<link rel="apple-touch-icon" href="apple-touch-icon.png">' in texto
    assert '<meta name="apple-mobile-web-app-title" content="Painel">' in texto


def test_sem_senha_so_atende_endereco_local(servidor, monkeypatch):
    """--sem-senha: com Host de outro nome (DNS rebinding), a página de um site qualquer leria e gravaria
    os dados como gerente. Só localhost, 127.0.0.1 e [::1] passam."""
    m, porta, dados = servidor
    monkeypatch.setattr(m.PainelHandler, 'sem_senha', True)

    def com_host(metodo, caminho, host, corpo=None):
        con = http.client.HTTPConnection('127.0.0.1', porta, timeout=10)
        cab = {'Host': host} if host is not None else {}
        if corpo is not None:
            cab['Content-Type'] = 'application/json'
            corpo = json.dumps(corpo).encode()
        con.putrequest(metodo, caminho, skip_host=True)
        for k, v in cab.items():
            con.putheader(k, v)
        if corpo is not None:
            con.putheader('Content-Length', str(len(corpo)))
        con.endheaders(corpo)
        r = con.getresponse()
        return r.status, r.read()

    for host in (f'localhost:{porta}', f'127.0.0.1:{porta}', f'[::1]:{porta}', 'localhost', 'LOCALHOST:' + str(porta)):
        assert com_host('GET', '/api/eu', host)[0] == 200, host
    for host in (f'rebind.test:{porta}', 'evil.com', f'127.0.0.1.nip.io:{porta}', f'localhost.evil.com:{porta}',
                 f'127.0.0.2:{porta}', '', None, f'localhost:{porta}@evil.com'):
        for metodo, caminho in (('GET', '/api/eu'), ('GET', '/api/vendas'), ('GET', '/index.html'), ('HEAD', '/api/eu')):
            status, body = com_host(metodo, caminho, host)
            assert 400 <= status < 500, (host, metodo, caminho, status)
            assert b'"usuario"' not in body
        # POST recusado: o servidor responde 403 sem ler o corpo; no Windows a conexão às vezes cai antes
        # da resposta chegar. Em qualquer caso, nada pode ter sido gravado.
        try:
            status = com_host('POST', '/api/metas', host, {'mes': '2026-09', 'loja': 20})[0]
            assert 400 <= status < 500, (host, status)
        except ConnectionError:
            pass
        assert not (dados / 'metas.json').exists(), host
    assert com_host('POST', '/api/metas', f'localhost:{porta}', {'mes': '2026-09', 'loja': 20})[0] == 200


def test_conexao_que_nao_manda_o_pedido_cai_pelo_prazo(servidor, monkeypatch):
    """Auditoria de 2026-10-16: sem prazo, quem abria a conexão e não mandava nada prendia uma thread para sempre."""
    import socket
    m, porta, _ = servidor
    monkeypatch.setattr(m.PainelHandler, 'timeout', 0.5)
    with socket.create_connection(('127.0.0.1', porta), timeout=5) as s:
        s.sendall(b'GET /login.html HTTP/1.1\r\nHost: localhost\r\n')   # cabeçalhos pela metade
        try:
            assert s.recv(1024) == b''        # o servidor desiste e fecha, em vez de esperar para sempre
        except ConnectionResetError:
            pass
    # Pedido malformado recebe resposta de erro (antes, o registro no log quebrava e a conexão caía sem resposta).
    # Sem versão HTTP, o Python 3.11 (CI) responde como HTTP/0.9: só a página de erro, sem a linha "HTTP/1.x 400"
    with socket.create_connection(('127.0.0.1', porta), timeout=5) as s:
        s.sendall(b'LIXO\r\n\r\n')
        resposta = s.recv(256)
        assert resposta, 'o servidor deve responder ao pedido malformado'
        if resposta.startswith(b'HTTP/'):
            assert resposta.split(b' ')[1] == b'400'
        else:
            assert b'400' in resposta or b'Bad request' in resposta
    # Pedido normal continua funcionando, inclusive o segundo na mesma conexão
    con = http.client.HTTPConnection('127.0.0.1', porta, timeout=5)
    for _ in range(2):
        con.request('GET', '/login.html')
        r = con.getresponse()
        assert r.status == 200 and r.read()


def test_teto_de_conexoes_simultaneas(projeto, monkeypatch):
    """Além do teto, a conexão nova é fechada na hora; quando as paradas caem, o painel volta a atender."""
    import socket
    import time
    sys.path.insert(0, projeto)
    m = carregar(os.path.join(projeto, 'servidor.py'), 'servidor_teto')
    sys.path.remove(projeto)
    monkeypatch.setattr(m.ServidorPainel, 'MAX_CONEXOES', 2)
    srv = m.ServidorPainel(('127.0.0.1', 0), m.PainelHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    porta = srv.server_address[1]
    try:
        paradas = [socket.create_connection(('127.0.0.1', porta), timeout=5) for _ in range(2)]
        time.sleep(0.3)
        with socket.create_connection(('127.0.0.1', porta), timeout=5) as s:
            try:
                s.sendall(b'GET /login.html HTTP/1.1\r\nHost: localhost\r\n\r\n')
                assert s.recv(1024) == b''
            except (ConnectionResetError, ConnectionAbortedError):
                pass
        for p in paradas:
            p.close()
        for _ in range(50):
            try:
                con = http.client.HTTPConnection('127.0.0.1', porta, timeout=5)
                con.request('GET', '/login.html')
                if con.getresponse().status == 200:
                    break
            except (ConnectionError, http.client.RemoteDisconnected):
                time.sleep(0.1)
        else:
            raise AssertionError('o painel não voltou a atender depois que as conexões paradas caíram')
    finally:
        srv.shutdown()
        srv.server_close()


def test_transferencia_manual_prevalece_na_carteira(servidor, tmp_path, monkeypatch):
    m, porta, _ = servidor
    dash = tmp_path / 'dash'; dash.mkdir()
    monkeypatch.setattr(m, 'DASHBOARD_DIR', str(dash))
    (dash / 'data.js').write_text('const DASHBOARD_DATA = ' + json.dumps({'conversas': [
        {'id': 'c1', 'vendedor_principal': 'Ana', 'vendedores': ['Ana', 'Beto Vendedor']}], 'meta': {}}) + ';', encoding='utf-8')
    usuarios = m.carregar(m.USUARIOS_PATH, {})
    usuarios['beto']['escopo'] = 'carteira'; m.salvar(m.USUARIOS_PATH, usuarios)
    assert pedir(porta, 'GET', '/api/conversa/c1', 'beto')[0] == 403
    assert pedir(porta, 'POST', '/api/ajustes', 'ana', {'id': 'c1', 'campos': {'responsavel': 'Beto Vendedor'}})[0] == 200
    assert pedir(porta, 'GET', '/api/conversa/c1', 'beto')[0] == 200
    assert pedir(porta, 'POST', '/api/ajustes', 'beto', {'id': 'c1', 'campos': {}})[0] == 200
    assert pedir(porta, 'GET', '/api/conversa/c1', 'beto')[0] == 200


def test_troca_senha_preserva_escopo(servidor, monkeypatch):
    m, _, _ = servidor
    usuarios = m.carregar(m.USUARIOS_PATH, {})
    usuarios['beto']['escopo'] = 'carteira'
    m.salvar(m.USUARIOS_PATH, usuarios)
    monkeypatch.setattr(m.getpass, 'getpass', lambda _: 'nova-senha-sintetica-123')
    m.criar_usuario('beto')
    assert m.carregar(m.USUARIOS_PATH, {})['beto']['escopo'] == 'carteira'


def test_cabecalhos_de_seguranca(servidor):
    _, porta, _ = servidor
    status, cab, _ = pedir(porta, "GET", "/api/eu", "ana")
    assert status == 200
    assert "script-src 'self'" in cab["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in cab["Content-Security-Policy"]
    assert cab["X-Frame-Options"] == "DENY"
    assert cab["Cross-Origin-Resource-Policy"] == "same-origin"
    assert cab["Cache-Control"] == "no-store"


def test_post_so_com_json(servidor):
    _, porta, _ = servidor
    status, _, _ = pedir(porta, "POST", "/api/retomadas", "ana", {"id": "abc", "resultado": "tentativa"}, tipo="text/plain")
    assert status == 415
    for _ in range(10):
        assert pedir(porta, 'POST', '/api/primeiro-acesso', corpo={'usuario': 'teste', 'senha': 'sintetica-12345'}, tipo='text/plain')[0] == 415


def test_desfazer_apaga_so_o_registro_de_quem_pediu(servidor):
    m, porta, dados = servidor
    equipe = m.carregar(m.USUARIOS_PATH, {}); equipe['beto']['escopo'] = 'equipe'; m.salvar(m.USUARIOS_PATH, equipe)   # vendedor liberado para a equipe (sem isso, só a carteira: P-04)
    assert pedir(porta, "POST", "/api/retomadas", "ana", {"id": "c1", "resultado": "tentativa"})[0] == 200
    assert pedir(porta, "POST", "/api/retomadas", "beto", {"id": "c1", "resultado": "respondeu"})[0] == 200
    status, _, r = pedir(porta, "POST", "/api/retomadas", "ana", {"id": "c1", "desfazer": True})
    assert status == 200
    assert [x["por"] for x in r["registros"]] == ["beto"]
    # Ana não tem mais registro nesse cliente: não pode apagar o do Beto
    assert pedir(porta, "POST", "/api/retomadas", "ana", {"id": "c1", "desfazer": True})[0] == 409
    log = [json.loads(l) for l in (dados / "registros_log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [l["tipo"] for l in log] == ["retomada", "retomada", "retomada_apagada"]


def test_venda_registra_antes_e_depois(servidor):
    m, porta, dados = servidor
    equipe = m.carregar(m.USUARIOS_PATH, {}); equipe['beto']['escopo'] = 'equipe'; m.salvar(m.USUARIOS_PATH, equipe)   # vendedor liberado para a equipe (sem isso, só a carteira: P-04)
    venda = {"id": "c9", "status": "confirmada", "moto": "MT-07 2022", "valor": 45900, "data": "2026-09-20", "vendedor": "Bruna"}
    assert pedir(porta, "POST", "/api/vendas", "ana", venda)[0] == 200
    assert pedir(porta, "POST", "/api/vendas", "beto", {"id": "c9", "status": "negada"})[0] == 200
    log = [json.loads(l) for l in (dados / "registros_log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert log[1]["antes"]["status"] == "confirmada" and log[1]["depois"]["status"] == "negada"
    assert log[1]["por"] == "beto"


def test_retomada_com_data_invalida_e_recusada(servidor):
    _, porta, _ = servidor
    assert pedir(porta, "POST", "/api/retomadas", "ana", {"id": "c1", "resultado": "retorno", "proximo_em": "amanhã"})[0] == 400
    assert pedir(porta, "POST", "/api/retomadas", "ana", {"id": "../x", "resultado": "tentativa"})[0] == 400


def test_retomada_financiamento_negado_com_e_sem_data(servidor):
    _, porta, _ = servidor
    assert pedir(porta, "POST", "/api/retomadas", "ana", {"id": "c1", "resultado": "fin_negado"})[0] == 200
    status, _, r = pedir(porta, "POST", "/api/retomadas", "ana", {"id": "c1", "resultado": "fin_negado", "proximo_em": "2026-10-20", "obs": "tentar outro banco"})
    assert status == 200
    assert [x["resultado"] for x in r["registros"]] == ["fin_negado", "fin_negado"]
    assert r["registros"][-1]["proximo_em"] == "2026-10-20"


def test_retomada_pos_venda_e_aceita(servidor):
    # Pós-venda (2026-10-21): contato de satisfação, indicação ou troca com quem já comprou; encerra sem contar como perda
    _, porta, _ = servidor
    status, _, r = pedir(porta, "POST", "/api/retomadas", "ana", {"id": "c1", "resultado": "pos_venda", "obs": "pediu avaliação"})
    assert status == 200
    assert r["registros"][-1]["resultado"] == "pos_venda"


def test_metas_so_o_gerente_define(servidor):
    _, porta, dados = servidor
    metas = {"mes": "2026-09", "loja": 20, "vendedores": {"Bruna Costa": 8}}
    assert pedir(porta, "POST", "/api/metas", "beto", metas)[0] == 403
    status, _, r = pedir(porta, "POST", "/api/metas", "ana", metas)
    assert status == 200 and r["metas"]["2026-09"]["loja"] == 20
    # Login de carteira vê a meta da loja e a dele, não a dos colegas (auditoria P-10, etapa 7c)
    assert pedir(porta, "GET", "/api/metas", "beto")[2]["2026-09"] == {"loja": 20, "vendedores": {}}
    assert pedir(porta, "GET", "/api/metas", "ana")[2]["2026-09"]["vendedores"] == {"Bruna Costa": 8}
    assert pedir(porta, "POST", "/api/metas", "ana", {"mes": "setembro", "loja": 20})[0] == 400
    assert pedir(porta, "POST", "/api/metas", "ana", {"mes": "2026-09", "loja": -1})[0] == 400
    log = [json.loads(l) for l in (dados / "registros_log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert log[-1]["tipo"] == "metas" and log[-1]["por"] == "ana"


def test_vendedor_desligado_so_o_gerente_muda_e_todos_veem(servidor):
    _, porta, dados = servidor
    assert pedir(porta, "GET", "/api/vendedores", "beto")[2] == {}
    # login ligado a vendedor só vê
    assert pedir(porta, "POST", "/api/vendedores", "beto", {"vendedor": "João Noel", "ativo": False})[0] == 403
    status, _, r = pedir(porta, "POST", "/api/vendedores", "ana", {"vendedor": "João Noel", "ativo": False})
    assert status == 200 and list(r["inativos"]) == ["João Noel"] and r["inativos"]["João Noel"]["por"] == "ana"
    assert r["logins_ligados"] == []
    # todos os logins enxergam a mesma lista (é o que evita cada um ter a sua)
    assert list(pedir(porta, "GET", "/api/vendedores", "beto")[2]) == ["João Noel"]
    # religar
    status, _, r = pedir(porta, "POST", "/api/vendedores", "ana", {"vendedor": "João Noel", "ativo": True})
    assert status == 200 and r["inativos"] == {}
    log = [json.loads(l) for l in (dados / "registros_log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [l["tipo"] for l in log] == ["vendedor_ativo", "vendedor_ativo"]
    assert log[0]["antes"] is None and log[0]["depois"]["por"] == "ana" and log[1]["depois"] is None


def test_desligar_avisa_do_login_que_continua_ligado_ao_vendedor(servidor):
    """Desligar no painel não tira o acesso: quem ainda tem login precisa ser removido no servidor."""
    _, porta, _ = servidor
    status, _, r = pedir(porta, "POST", "/api/vendedores", "ana", {"vendedor": "Beto Vendedor", "ativo": False})
    assert status == 200 and r["logins_ligados"] == ["beto"]


def test_vendedor_repetido_ou_invalido(servidor):
    _, porta, dados = servidor
    pedir(porta, "POST", "/api/vendedores", "ana", {"vendedor": "João Noel", "ativo": False})
    pedir(porta, "POST", "/api/vendedores", "ana", {"vendedor": "João Noel", "ativo": False})      # de novo: nada muda
    pedir(porta, "POST", "/api/vendedores", "ana", {"vendedor": "Quem Nunca Saiu", "ativo": True})   # já está ligado
    log = (dados / "registros_log.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(log) == 1                                   # só a mudança real entrou na auditoria
    for corpo in ({"vendedor": "", "ativo": False}, {"vendedor": "x" * 81, "ativo": False}, {"vendedor": "A", "ativo": "sim"},
                  {"ativo": False}, {"vendedor": 7, "ativo": False}):
        assert pedir(porta, "POST", "/api/vendedores", "ana", corpo)[0] == 400
    assert pedir(porta, "POST", "/api/vendedores", "ana", {"vendedor": "A", "ativo": False}, tipo="text/plain")[0] == 415
    assert pedir(porta, "GET", "/api/vendedores")[0] == 401


def test_convite_deixa_a_propria_pessoa_definir_a_senha(servidor):
    """--convidar-usuario: a senha antiga (se houver) continua valendo até o link ser usado; depois disso
    é a senha nova, e o link não funciona de novo."""
    srv_mod, porta, dados = servidor
    token = srv_mod.convidar_usuario("carla", vendedor=None, dias=7, porta=porta)
    status, _, r = pedir(porta, "GET", f"/api/primeiro-acesso?usuario=carla&token={token}")
    assert status == 200 and r == {"usuario": "carla", "vendedor": None}
    # ainda sem senha: login nenhum funciona
    assert pedir(porta, "GET", "/api/eu", "carla", senha="qualquer-coisa-1234")[0] == 401
    status, _, r = pedir(porta, "POST", "/api/primeiro-acesso", corpo={"usuario": "carla", "token": token, "senha": "senha-nova-123456"})
    assert status == 200 and r == {"ok": True}
    assert pedir(porta, "GET", "/api/eu", "carla", senha="senha-nova-123456")[0] == 200
    # uso único: o mesmo link não define de novo
    assert pedir(porta, "POST", "/api/primeiro-acesso", corpo={"usuario": "carla", "token": token, "senha": "outra-senha-99999"})[0] == 400
    log = [json.loads(l) for l in (dados / "registros_log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert log[-1]["tipo"] == "usuario_senha_definida" and log[-1]["por"] == "carla"


def test_convite_redefine_senha_sem_derrubar_a_antiga_ate_o_link_ser_usado(servidor):
    """Convidar de novo um login que já tem senha (esqueceu a senha): a antiga continua valendo até o link
    ser usado; depois, só a nova — e o vínculo com o vendedor não se perde."""
    srv_mod, porta, _ = servidor   # 'beto' já existe na fixture, com vendedor ligado
    token = srv_mod.convidar_usuario("beto", dias=7, porta=porta)
    assert pedir(porta, "GET", "/api/eu", "beto")[0] == 200   # senha antiga ainda funciona
    status, _, r = pedir(porta, "POST", "/api/primeiro-acesso", corpo={"usuario": "beto", "token": token, "senha": "senha-nova-do-beto-1"})
    assert status == 200 and r == {"ok": True}
    assert pedir(porta, "GET", "/api/eu", "beto")[0] == 401   # senha antiga não vale mais
    status, _, r = pedir(porta, "GET", "/api/eu", "beto", senha="senha-nova-do-beto-1")
    assert status == 200 and r["vendedor"] == "Beto Vendedor"   # continua ligado ao mesmo vendedor


def test_convite_vencido_ou_token_errado_nao_funciona(servidor):
    srv_mod, porta, dados = servidor
    token = srv_mod.convidar_usuario("marcia", dias=7, porta=porta)
    assert pedir(porta, "GET", "/api/primeiro-acesso?usuario=marcia&token=token-errado")[0] == 400
    assert pedir(porta, "POST", "/api/primeiro-acesso", corpo={"usuario": "marcia", "token": "errado", "senha": "senha-valida-12345"})[0] == 400
    assert pedir(porta, "GET", "/api/primeiro-acesso?usuario=ninguem&token=" + token)[0] == 400
    # convite vencido
    usuarios = json.loads((dados / "painel_usuarios.json").read_text(encoding="utf-8"))
    usuarios["marcia"]["convite"]["expira"] = "2000-01-01T00:00"
    (dados / "painel_usuarios.json").write_text(json.dumps(usuarios), encoding="utf-8")
    assert pedir(porta, "GET", f"/api/primeiro-acesso?usuario=marcia&token={token}")[0] == 400
    assert pedir(porta, "POST", "/api/primeiro-acesso", corpo={"usuario": "marcia", "token": token, "senha": "senha-valida-12345"})[0] == 400


def test_convite_senha_curta_e_json_obrigatorio(servidor):
    srv_mod, porta, dados = servidor
    token = srv_mod.convidar_usuario("paulo", dias=7, porta=porta)
    assert pedir(porta, "POST", "/api/primeiro-acesso", corpo={"usuario": "paulo", "token": token, "senha": "123"})[0] == 400
    assert pedir(porta, "POST", "/api/primeiro-acesso", corpo={"usuario": "paulo", "token": token, "senha": "senha-valida-12345"}, tipo="text/plain")[0] == 415
    # não precisa de login: sem Authorization nenhuma, mesmo assim funciona
    status, _, r = pedir(porta, "POST", "/api/primeiro-acesso", usuario=None, corpo={"usuario": "paulo", "token": token, "senha": "senha-valida-12345"})
    assert status == 200 and r["ok"] is True


def test_pagina_de_convite_e_publica(servidor):
    _, porta, _ = servidor
    status, _, corpo = pedir(porta, "GET", "/primeiro-acesso.html")
    assert status == 200 and b"primeiro-acesso.js" in corpo
    status, _, corpo = pedir(porta, "GET", "/primeiro-acesso.js")
    assert status == 200 and b"api/primeiro-acesso" in corpo


def test_conversa_sob_demanda(servidor, tmp_path, monkeypatch):
    srv_mod, porta, _ = servidor
    painel = tmp_path / "painel"
    painel.mkdir()
    (painel / "mensagens.js").write_text('// gerado\nwindow.MENSAGENS = {"abc123":[["22/09/26 10:00","","","oi",0,0]]};\n', encoding="utf-8")
    monkeypatch.setattr(srv_mod, "DASHBOARD_DIR", str(painel))
    status, _, r = pedir(porta, "GET", "/api/conversa/abc123", "ana")
    assert status == 200 and r["mensagens"][0][3] == "oi"
    assert pedir(porta, "GET", "/api/conversa/naoexiste", "ana")[2] == {"mensagens": []}
    assert pedir(porta, "GET", "/api/conversa/..%2Fdados", "ana")[0] == 400
    assert pedir(porta, "GET", "/api/conversa/abc123")[0] == 401   # sem login, nada


# ───────────── estoque ao vivo e dossiê aprovado ─────────────

@pytest.fixture
def com_dossie(servidor, tmp_path, monkeypatch):
    """Servidor apontando para um Dossiê de mentira e para uma pasta de dados só do teste."""
    from test_estoque_central import criar_dossie
    m, porta, dados = servidor
    pasta = criar_dossie(tmp_path / "Dossiê do servidor")
    monkeypatch.setenv("MRMOTOS_DOSSIE_DIR", str(pasta))
    monkeypatch.setattr(m, "DADOS_DIR", str(dados))
    monkeypatch.setattr(m, "_estoque", {"ate": 0.0, "dados": None, "bom": None})
    return m, porta, dados, pasta


def test_estoque_ao_vivo_exige_login_e_serve_gerente_e_vendedor(com_dossie):
    from test_estoque_central import PLACAS, URL, item
    m, porta, dados, _ = com_dossie
    json.dump({"lido_em": "2026-10-03T07:00", "itens": [item("vendida-2019-2019"), item("so-no-site")]},
              open(dados / "estoque.json", "w", encoding="utf-8"))
    assert pedir(porta, "GET", "/api/estoque")[0] == 401
    codigo, _, estoque = pedir(porta, "GET", "/api/estoque?t=1", "ana")
    assert codigo == 200 and estoque["fontes"]["dossie"] == "ok"
    urls = [it["url"] for it in estoque["itens"]]
    assert URL("vendida-2019-2019") not in urls and URL("so-no-site") in urls and URL("rascunho-2022-2023") in urls
    aprovada = next(it for it in estoque["itens"] if it["slug"] == "aprovada-2020-2020")
    assert aprovada["dossie"]["estado"] == "aprovado" and "Segue o dossiê" in aprovada["dossie"]["mensagem"]
    assert len(estoque["faltam_no_site"]) == 1 and [r["slug"] for r in estoque["retirar_do_site"]] == ["vendida-2019-2019"]
    assert pedir(porta, "GET", "/api/estoque", "beto")[2]["itens"] == estoque["itens"]   # vendedor vê o mesmo estoque
    bruto = json.dumps(estoque)
    assert not any(p in bruto for p in PLACAS) and "RM-SEGREDO" not in bruto


def test_estoque_ao_vivo_com_o_historico_do_dossie(com_dossie, monkeypatch):
    """MRMOTOS_ESTOQUE_HISTORICO_FONTE=dossie (specs/012, item 1b): o servidor copia o histórico da rota do Dossiê
    (no máximo a cada 15 min) e não usa a leitura do site daqui; se a rota cair, vale a última cópia, com aviso."""
    from test_estoque_central import URL, item
    m, porta, dados, _ = com_dossie
    json.dump({"lido_em": "2026-10-03T07:00", "itens": [item("so-no-site")]}, open(dados / "estoque.json", "w", encoding="utf-8"))
    historico = {"versao": 1, "inicio": "2026-08-01", "atualizado_em": "2026-10-03", "motos": {
        URL("aprovada-2020-2020"): {"nome": "BMW APROVADA 2020/2020", "primeira_vez": "2026-08-01", "km": 40040,
                                    "precos": [["2026-08-01", 89900.0], ["2026-09-10", 84900.0]]}}}
    pedidos = []

    def rota():
        pedidos.append(1)
        if len(pedidos) > 1:
            raise m.estoque_central.DossieSemResposta("fora do ar")
        return json.loads(json.dumps(historico))
    monkeypatch.setattr(m.estoque_central, "historico_api", rota)
    monkeypatch.setenv("MRMOTOS_ESTOQUE_HISTORICO_FONTE", "dossie")
    codigo, _, estoque = pedir(porta, "GET", "/api/estoque?t=1", "ana")
    assert codigo == 200 and estoque["fontes"]["historico"] == "dossie" and estoque["fontes"]["aviso"] is None
    urls = [it["url"] for it in estoque["itens"]]
    assert URL("so-no-site") not in urls   # a leitura do site daqui não vale com a chave ligada
    aprovada = next(it for it in estoque["itens"] if it["slug"] == "aprovada-2020-2020")
    assert (aprovada["desde"], aprovada["km"], len(aprovada["precos"])) == ("2026-08-01", 40040, 2)
    # Rota fora do ar na recópia seguinte: a última cópia continua valendo, com a hora da falha
    m._estoque.update(ate=0.0, dados=None)
    monkeypatch.setattr(m.estoque_central, "HISTORICO_SEGUNDOS", 0)
    monkeypatch.setattr(m.estoque_central.garantir_historico_dossie, "__defaults__", (0,))
    codigo, _, estoque = pedir(porta, "GET", "/api/estoque?t=2", "ana")
    assert len(pedidos) == 2 and estoque["fontes"]["aviso"].startswith("não consegui consultar o histórico do Dossiê às ")
    assert next(it for it in estoque["itens"] if it["slug"] == "aprovada-2020-2020")["desde"] == "2026-08-01"


def test_visitas_site_exige_login_e_guarda_a_leitura(servidor, monkeypatch):
    """Rota de produção da procura no site (commit 4020893): só com login, relida a cada 15 minutos, sem a senha."""
    m, porta, dados = servidor
    monkeypatch.setattr(m, "DADOS_DIR", str(dados))
    monkeypatch.setattr(m, "_visitas", {"ate": 0.0, "dados": None})
    leituras = []

    def atualizar(pasta):
        leituras.append(pasta)
        return {"lido_em": "2026-10-27T10:00:00", "motos": {"cb-500x-2024": {"visitas7d": 12, "whatsapp7d": 2}}}, None
    monkeypatch.setattr(m.visitas_site, "atualizar", atualizar)
    assert pedir(porta, "GET", "/api/visitas-site")[0] == 401
    codigo, _, corpo = pedir(porta, "GET", "/api/visitas-site", "beto")
    assert codigo == 200 and corpo["motos"]["cb-500x-2024"]["visitas7d"] == 12 and corpo["erro"] is None
    pedir(porta, "GET", "/api/visitas-site", "ana")
    assert leituras == [str(dados)]   # a segunda consulta usa a leitura guardada (15 minutos)


def test_visitas_site_sem_senha_responde_com_o_motivo(servidor, monkeypatch):
    m, porta, dados = servidor
    monkeypatch.setattr(m, "DADOS_DIR", str(dados))
    monkeypatch.setattr(m, "_visitas", {"ate": 0.0, "dados": None})
    monkeypatch.setattr(m.visitas_site, "senha", lambda: None)
    codigo, _, corpo = pedir(porta, "GET", "/api/visitas-site", "ana")
    assert codigo == 200 and corpo["motos"] == {} and "MRMOTOS_METRICAS_TOKEN" in corpo["erro"]


def test_instagram_estoque_exige_login_e_guarda_a_leitura(servidor, monkeypatch):
    """Instagram de cada moto (specs/008, T15): só com login, lido do ig-intel a cada 10 minutos, gravado em dados/."""
    m, porta, dados = servidor
    monkeypatch.setattr(m, "DADOS_DIR", str(dados))
    monkeypatch.setattr(m, "_instagram", {"ate": 0.0, "dados": None})
    leituras = []

    def atualizar(pasta):
        leituras.append(pasta)
        return {"lido_em": "2026-10-28T14:00", "motos": {"MR21001": {"posts": 3, "views": 48480}}, "por_anuncio": {}}, None
    monkeypatch.setattr(m.instagram_estoque, "atualizar", atualizar)
    assert pedir(porta, "GET", "/api/instagram-estoque")[0] == 401
    codigo, _, corpo = pedir(porta, "GET", "/api/instagram-estoque", "beto")
    assert codigo == 200 and corpo["motos"]["MR21001"]["views"] == 48480 and corpo["erro"] is None
    pedir(porta, "GET", "/api/instagram-estoque", "ana")
    assert leituras == [str(dados)]   # a segunda consulta usa a leitura guardada


def test_posts_da_moto_na_ficha_exige_login_e_codigo_valido(servidor, monkeypatch):
    m, porta, _ = servidor
    monkeypatch.setattr(m, "_posts_instagram", {})
    pedidos = []

    def posts_da_moto(codigo):
        pedidos.append(codigo)
        return {"codigo": codigo, "posts": [{"id": 31, "link": "https://www.instagram.com/p/C1/", "mais_visto": True}]}, None
    monkeypatch.setattr(m.instagram_estoque, "posts_da_moto", posts_da_moto)
    assert pedir(porta, "GET", "/api/instagram-estoque/MR21001/posts")[0] == 401
    codigo, _, corpo = pedir(porta, "GET", "/api/instagram-estoque/MR21001/posts", "beto")
    assert codigo == 200 and corpo["posts"][0]["mais_visto"] is True and corpo["erro"] is None
    pedir(porta, "GET", "/api/instagram-estoque/MR21001/posts", "ana")
    for ruim in ("/api/instagram-estoque/MR2100/posts", "/api/instagram-estoque/..%2Ftokens/posts", "/api/instagram-estoque/MR21001"):
        assert pedir(porta, "GET", ruim, "ana")[0] == 404
    assert pedidos == ["MR21001"]   # guardada; código inválido não chega ao ig-intel


def test_capa_do_post_pelo_servidor_sem_expor_o_token(servidor, monkeypatch):
    m, porta, _ = servidor
    monkeypatch.setattr(m, "_capas_instagram", {})
    jpeg = b"\xff\xd8\xff\xe0" + b"x" * 50
    chaves = []

    def buscar_capa(chave, post_id):
        chaves.append(chave)
        return jpeg if post_id == 31 else None
    monkeypatch.setattr(m.instagram_estoque, "token", lambda: "igi_SEGREDO")
    monkeypatch.setattr(m.instagram_estoque, "buscar_capa", buscar_capa)
    assert pedir(porta, "GET", "/api/instagram-estoque/capa/31")[0] == 401
    codigo, cab, corpo = pedir(porta, "GET", "/api/instagram-estoque/capa/31", "beto")
    assert codigo == 200 and corpo == jpeg and cab["Content-Type"] == "image/jpeg"
    assert "Content-Security-Policy" in cab and cab["X-Content-Type-Options"] == "nosniff"
    assert "igi_SEGREDO" not in json.dumps(cab)
    assert pedir(porta, "GET", "/api/instagram-estoque/capa/32", "beto")[0] == 404   # sem capa: a ficha mostra o ícone
    assert pedir(porta, "GET", "/api/instagram-estoque/capa/0", "beto")[0] == 404
    pedir(porta, "GET", "/api/instagram-estoque/capa/31", "ana")
    assert chaves == ["igi_SEGREDO", "igi_SEGREDO"]   # a 31 foi guardada; a 32 tentou e não tinha


def test_estoque_ao_vivo_traz_o_vendedor_das_vendas_rm(com_dossie, monkeypatch):
    """Quadro de metas (2026-10-20): cada venda do RevendaMais chega com o vendedor do e-mail da venda, nada mais."""
    m, porta, dados, _ = com_dossie
    vendas = [{"veiculo": "HONDA CB 500 X", "ano": "2023", "data": "2026-10-14", "url": None},
              {"veiculo": "PCX", "ano": "2023", "data": "2026-10-15", "url": None}]
    monkeypatch.setattr(m.estoque_central, "montar", lambda pasta, central: {"itens": [], "vendas_rm": vendas, "fontes": {}})
    json.dump({"vendas": [{"rm_id": "RM-SEGREDO", "data": "2026-10-14", "vendedor": "FULANA", "veiculo": "HONDA CB 500 X",
                           "ano": "2023", "tel": "impressao-secreta"}]}, open(dados / "vendas_rm.json", "w", encoding="utf-8"))
    estoque = pedir(porta, "GET", "/api/estoque", "ana")[2]
    assert [v["vendedor"] for v in estoque["vendas_rm"]] == ["FULANA", None]
    bruto = json.dumps(estoque)
    assert "RM-SEGREDO" not in bruto and "impressao-secreta" not in bruto


def test_estoque_ao_vivo_le_o_dossie_uma_vez_por_intervalo(com_dossie, monkeypatch):
    m, porta, _, _ = com_dossie
    leituras, original = [], m.estoque_central.retrato
    monkeypatch.setattr(m.estoque_central, "retrato", lambda: leituras.append(1) or original())
    for _ in range(3):
        assert pedir(porta, "GET", "/api/estoque", "ana")[0] == 200
    assert len(leituras) == 1
    m._estoque["ate"] = 0.0   # passou o intervalo
    pedir(porta, "GET", "/api/estoque", "ana")
    assert len(leituras) == 2


def test_estoque_sem_dossie_e_com_banco_ilegivel(com_dossie, monkeypatch, tmp_path):
    import sqlite3
    m, porta, _, _ = com_dossie
    bom = pedir(porta, "GET", "/api/estoque", "ana")[2]
    assert len(bom["itens"]) == 4
    retrato = m.estoque_central.retrato

    def falha():
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(m.estoque_central, "retrato", falha)
    m._estoque["ate"] = 0.0
    codigo, _, velho = pedir(porta, "GET", "/api/estoque", "ana")
    assert codigo == 200 and velho["fontes"]["dossie"] == "erro" and velho["itens"] == bom["itens"]   # repete a última leitura boa

    monkeypatch.setattr(m.estoque_central, "retrato", retrato)   # banco legível de novo, mas agora sem Dossiê na máquina
    monkeypatch.setenv("MRMOTOS_DOSSIE_DIR", str(tmp_path / "nao-existe"))
    monkeypatch.setattr(m, "DADOS_DIR", str(tmp_path / "sem-dados"))
    monkeypatch.setattr(m, "_estoque", {"ate": 0.0, "dados": None, "bom": None})
    codigo, _, vazio = pedir(porta, "GET", "/api/estoque", "ana")
    assert codigo == 200 and vazio["itens"] == [] and vazio["fontes"]["dossie"] == "ausente"


def test_pdf_do_dossie_aprovado(com_dossie):
    from test_estoque_central import PDF
    m, porta, dados, pasta = com_dossie
    assert pedir(porta, "GET", "/api/dossie/aprovada-2020-2020/pdf")[0] == 401
    codigo, cab, corpo = pedir(porta, "GET", "/api/dossie/aprovada-2020-2020/pdf", "beto")
    assert codigo == 200 and corpo == PDF and cab["Content-Type"] == "application/pdf"
    assert cab["Content-Disposition"] == "attachment; filename=\"APROVADA.pdf\"; filename*=UTF-8''APROVADA.pdf"
    assert cab["X-Frame-Options"] == "DENY" and cab["Cache-Control"] == "no-store" and "script-src 'self'" in cab["Content-Security-Policy"]
    log = [json.loads(l) for l in (dados / "registros_log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(l["tipo"], l["id"], l["por"], l["depois"]) for l in log] == [("dossie_baixado", "aprovada-2020-2020", "beto", {"arquivo": "APROVADA.pdf"})]

    assert pedir(porta, "GET", "/api/dossie/rascunho-2022-2023/pdf", "ana")[0] == 404     # sem dossiê aprovado
    assert pedir(porta, "GET", "/api/dossie/revisar-2016-2016/pdf", "ana")[0] == 404      # aprovação caiu
    assert pedir(porta, "GET", "/api/dossie/vendida-2019-2019/pdf", "ana")[0] == 404
    assert pedir(porta, "GET", "/api/dossie/..%2Fdados%2Fdossie.db/pdf", "ana")[0] == 400
    assert pedir(porta, "GET", "/api/dossie/aprovada-2020-2020", "ana")[0] == 404          # o endereço é só /pdf
    assert pedir(porta, "GET", "/api/dossie/aprovada-2020-2020/pdf/extra", "ana")[0] == 404

    (pasta / "saida" / "APROVADA.pdf").write_bytes(PDF + b"x")   # arquivo trocado depois da aprovação
    codigo, _, erro = pedir(porta, "GET", "/api/dossie/aprovada-2020-2020/pdf", "ana")
    assert codigo == 409 and "aprove" in erro["erro"]
    assert len((dados / "registros_log.jsonl").read_text(encoding="utf-8").splitlines()) == 1   # recusa não conta como download


def test_nome_do_pdf_com_acento_vai_inteiro_e_sem_quebrar_o_cabecalho(com_dossie):
    import sqlite3
    from test_estoque_central import PDF
    _, porta, _, pasta = com_dossie
    nome = "HONDA BIZ 125 EX 2025 - 10.382 km - R$ 18.900 édição.pdf"
    (pasta / "saida" / nome).write_bytes(PDF)
    con = sqlite3.connect(pasta / "dados" / "dossie.db")
    con.execute("UPDATE motos SET pdf_aprovado = ? WHERE slug = 'aprovada-2020-2020'", (nome,))
    con.commit()
    con.close()
    codigo, cab, corpo = pedir(porta, "GET", "/api/dossie/aprovada-2020-2020/pdf", "ana")
    assert codigo == 200 and corpo == PDF
    assert cab["Content-Disposition"].startswith('attachment; filename="HONDA BIZ 125 EX 2025 - 10.382 km - R_ 18.900 edicao.pdf"; filename*=UTF-8\'\'HONDA%20BIZ')
    assert "%C3%A9di%C3%A7%C3%A3o.pdf" in cab["Content-Disposition"]


def test_pdf_abre_no_navegador_e_recusa_com_frase_legivel(com_dossie):
    from test_estoque_central import PDF
    _, porta, _, _ = com_dossie
    codigo, cab, corpo = pedir(porta, "GET", "/api/dossie/aprovada-2020-2020/pdf?abrir=1", "ana")
    assert codigo == 200 and corpo == PDF and cab["Content-Disposition"].startswith('inline; filename="APROVADA.pdf"')
    # o leitor de PDF do navegador não pode ser barrado pela política das páginas; o resto da proteção continua
    assert "Content-Security-Policy" not in cab and cab["X-Frame-Options"] == "DENY" and cab["X-Content-Type-Options"] == "nosniff"
    assert "Content-Security-Policy" in pedir(porta, "GET", "/api/eu", "ana")[1]   # e só o PDF fica sem ela
    codigo, cab, corpo = pedir(porta, "GET", "/api/dossie/rascunho-2022-2023/pdf?abrir=1", "ana")
    assert codigo == 404 and cab["Content-Type"] == "text/plain; charset=utf-8"
    assert corpo.decode("utf-8") == "Esta moto não tem dossiê aprovado no momento."
    assert pedir(porta, "GET", "/api/dossie/aprovada-2020-2020/pdf?abrir=1")[0] == 401


def test_endereco_do_painel_do_dossie_so_para_quem_esta_neste_computador(com_dossie, monkeypatch):
    m, porta, _, _ = com_dossie
    monkeypatch.delenv("MRMOTOS_DOSSIE_URL", raising=False)
    monkeypatch.setattr(m.dossie_motor, "painel_no_ar", lambda: True)
    publicado = [None]   # o que o Tailscale publica (nada, por enquanto)
    monkeypatch.setattr(m.dossie_motor, "url_publicada", lambda: publicado[0])

    def painel(xff=None):
        con = http.client.HTTPConnection("127.0.0.1", porta, timeout=10)
        cab = {"Authorization": "Basic " + base64.b64encode(b"ana:senha-segura-123").decode()}
        if xff:
            cab["X-Forwarded-For"] = xff
        con.request("GET", "/api/estoque", headers=cab)
        return json.loads(con.getresponse().read())["painel_dossie"]

    assert painel() == {"url": f"http://localhost:{m.dossie_motor.PORTA}", "no_ar": True}     # no próprio computador
    assert painel("100.64.0.9")["url"] is None                                                # celular pelo Tailscale
    assert painel("127.0.0.1, 100.64.0.9")["url"] is None                                     # cabeçalho forjado não engana
    monkeypatch.setattr(m, "ips_deste_computador", lambda: {"127.0.0.1", "100.64.0.9"})
    assert painel("100.64.0.9")["url"] is not None                                            # este PC, pelo endereço do Tailscale
    monkeypatch.setattr(m, "ips_deste_computador", lambda: {"127.0.0.1"})
    publicado[0] = "https://loja.exemplo.ts.net:8443"                                         # publicado pelo Tailscale
    assert painel("100.64.0.9") == {"url": "https://loja.exemplo.ts.net:8443", "no_ar": True}
    assert painel()["url"] == f"http://localhost:{m.dossie_motor.PORTA}"                      # neste computador segue local
    publicado[0] = None
    monkeypatch.setenv("MRMOTOS_DOSSIE_URL", "https://loja.exemplo.ts.net:8443/")             # ou informado à mão
    monkeypatch.setattr(m, "ips_deste_computador", lambda: {"127.0.0.1"})
    assert painel("100.64.0.9") == {"url": "https://loja.exemplo.ts.net:8443", "no_ar": True}


def test_status_mostra_a_situacao_do_dossie(servidor, monkeypatch):
    m, porta, _ = servidor
    monkeypatch.setattr(m.dossie_motor, "estado", lambda: {"situacao": "no_ar", "ultima_conferencia": "2026-10-05T11:00:00"})
    assert pedir(porta, "GET", "/api/status", "ana")[2]["dossie"]["situacao"] == "no_ar"


def test_codigo_do_painel_revalida_e_dados_seguem_sem_cache(servidor):
    m, porta, _ = servidor

    def pedir_com(caminho, cabecalhos, usuario=None):
        con = http.client.HTTPConnection("127.0.0.1", porta, timeout=10)
        if usuario:
            cabecalhos = dict(cabecalhos, Authorization="Basic " + base64.b64encode(f"{usuario}:senha-segura-123".encode()).decode())
        con.request("GET", caminho, headers=cabecalhos)
        r = con.getresponse()
        return r.status, dict(r.getheaders()), r.read()

    # Código do painel não tem dado pessoal: o navegador guarda a cópia, mas confere com o servidor a cada uso
    status, cab, corpo = pedir_com("/style.css", {})
    assert status == 200 and corpo and cab["Cache-Control"] == "no-cache, private"
    marca = cab["ETag"]
    assert marca.startswith('W/"') and "script-src 'self'" in cab["Content-Security-Policy"]
    status, cab304, corpo = pedir_com("/style.css", {"If-None-Match": marca})
    assert status == 304 and corpo == b"" and cab304["ETag"] == marca and cab304["Cache-Control"] == "no-cache, private"
    # A mesma marca vale para a cópia comprimida
    status, cab, corpo = pedir_com("/style.css", {"Accept-Encoding": "gzip"})
    assert status == 200 and cab["Content-Encoding"] == "gzip" and cab["ETag"] == marca and corpo[:2] == b"\x1f\x8b"
    # Arquivo alterado: marca nova, conteúdo novo
    with open(os.path.join(m.DASHBOARD_DIR, "style.css"), "a", encoding="utf-8") as f:
        f.write("\n/* mudou */\n")
    status, cab, corpo = pedir_com("/style.css", {"If-None-Match": marca})
    assert status == 200 and cab["ETag"] != marca and corpo.rstrip().endswith(b"/* mudou */")

    # A conferência não dispensa o login: sem sessão, o script do painel não é confirmado nem entregue
    status, cab, _ = pedir_com("/app.js", {})
    assert status == 303 and cab["Cache-Control"] == "no-store" and "ETag" not in cab
    status, cab, _ = pedir_com("/app.js", {}, "ana")
    assert status == 200 and cab["Cache-Control"] == "no-cache, private"
    assert pedir_com("/app.js", {"If-None-Match": cab["ETag"]})[0] == 303
    assert pedir_com("/app.js", {"If-None-Match": cab["ETag"]}, "ana")[0] == 304

    # Dados dos clientes e respostas da API continuam sem cache nenhum, mesmo quando o navegador manda uma marca
    with open(os.path.join(m.DASHBOARD_DIR, "data.js"), "w", encoding="utf-8") as f:
        f.write('const DASHBOARD_DATA = {"conversas": []};')
    for caminho in ("/data.js", "/api/eu"):
        status, cab, _ = pedir_com(caminho, {"If-None-Match": marca, "Accept-Encoding": "gzip"}, "ana")
        assert status == 200 and cab["Cache-Control"] == "no-store" and "ETag" not in cab, caminho


def test_rotacao_do_log_que_falha_nao_fecha_o_log(projeto, tmp_path, monkeypatch):
    """Se a troca para servidor.log.1 falhar (no Windows: outro programa com o arquivo aberto), o log segue no
    mesmo arquivo. Antes ficava fechado, e todo print seguinte derrubava respostas e a vigia."""
    sys.path.insert(0, projeto)
    m = carregar(os.path.join(projeto, "servidor.py"), "servidor_log_teste")
    sys.path.remove(projeto)
    monkeypatch.setattr(m, "LOG_MAX_BYTES", 10)
    caminho = str(tmp_path / "dados" / "servidor.log")
    log = m.LogRotativo(caminho)
    os.makedirs(caminho + ".1")   # destino ocupado: a troca falha em qualquer sistema
    log.write("primeira linha, passa do limite\n")
    log.write("segunda linha\n")   # aqui a troca falha
    log.write("terceira linha\n")
    log.flush()
    texto = open(caminho, encoding="utf-8").read()
    assert "segunda linha" in texto and "terceira linha" in texto
    assert os.path.isdir(caminho + ".1")
    # Com o caminho livre de novo, volta a girar depois da espera
    os.rmdir(caminho + ".1")
    log.proxima_rotacao = 0.0
    log.write("quarta linha\n")
    assert os.path.isfile(caminho + ".1") and "quarta linha" in open(caminho, encoding="utf-8").read()


def test_limite_de_conexoes_por_endereco(projeto, monkeypatch):
    """Um endereço sozinho não ocupa todas as vagas; o loopback (equipe pelo tailscale serve) fica fora da conta."""
    sys.path.insert(0, projeto)
    m = carregar(os.path.join(projeto, "servidor.py"), "servidor_por_endereco")
    sys.path.remove(projeto)
    monkeypatch.setattr(m.ServidorPainel, "MAX_POR_ENDERECO", 2)
    srv = m.ServidorPainel(("127.0.0.1", 0), m.PainelHandler)
    try:
        assert srv.reservar_endereco("192.168.1.50") and srv.reservar_endereco("192.168.1.50")
        assert not srv.reservar_endereco("192.168.1.50"), "terceira conexão do mesmo aparelho é recusada"
        assert srv.reservar_endereco("192.168.1.51"), "outro aparelho continua entrando"
        srv.liberar_endereco("192.168.1.50")
        assert srv.reservar_endereco("192.168.1.50"), "ao fechar uma, a vaga volta"
        assert all(srv.reservar_endereco("127.0.0.1") for _ in range(10)), "loopback não tem limite por endereço"
        for _ in range(3):
            srv.liberar_endereco("192.168.1.50")
        srv.liberar_endereco("192.168.1.51")
        assert srv._por_endereco == {}, "sem conexões abertas, nada fica guardado"
    finally:
        srv.server_close()


def test_tentativa_de_senha_reservada_antes_de_conferir(projeto, monkeypatch):
    """Conferências em andamento já contam no limite: com MAX_FALHAS reservas abertas, a próxima é recusada antes
    do PBKDF2. Senha certa devolve a vaga; senha errada vira falha registrada."""
    sys.path.insert(0, projeto)
    m = carregar(os.path.join(projeto, "servidor.py"), "servidor_tentativas")
    sys.path.remove(projeto)
    monkeypatch.setattr(m, "MAX_FALHAS", 3)
    ip = "192.168.1.60"
    assert all(m.reservar_tentativa(ip) for _ in range(3))
    assert not m.reservar_tentativa(ip), "três conferências abertas: a quarta espera"
    m.encerrar_tentativa(ip, falhou=False)          # senha certa: vaga devolvida, nada registrado
    assert m.reservar_tentativa(ip)
    for _ in range(3):
        m.encerrar_tentativa(ip, falhou=True)        # senhas erradas: viram falhas
    assert m.ip_bloqueado(ip) and not m.reservar_tentativa(ip)
    assert ip not in m._tentativas, "nenhuma reserva fica presa"
    assert m.reservar_tentativa("192.168.1.61"), "outro aparelho não é afetado"


def test_gravacao_so_para_conversa_do_painel_e_sem_regravar_sem_mudanca(servidor):
    """Com dados no painel, só se grava para conversa que existe nele (ou que já tem registro, para corrigir ou
    apagar); pedido que não muda nada não regrava o arquivo nem o registro de auditoria."""
    m, porta, dados = servidor
    arq = os.path.join(m.DASHBOARD_DIR, 'data.js')
    def painel(ids):
        with open(arq, 'w', encoding='utf-8') as f:
            f.write('const DASHBOARD_DATA = ' + json.dumps({'conversas': [{'id': i} for i in ids]}) + ';')
    painel(['c1', 'c2'])
    retomada = {'resultado': 'tentativa', 'proximo_em': None}
    assert pedir(porta, 'POST', '/api/retomadas', 'ana', dict(retomada, id='c1'))[0] == 200
    for rota, corpo in (('/api/retomadas', retomada), ('/api/vendas', {'status': 'negada'}),
                        ('/api/ajustes', {'campos': {'funil': 'proposta'}})):
        assert pedir(porta, 'POST', rota, 'ana', dict(corpo, id='inventada'))[0] == 404, rota
    assert 'inventada' not in m.carregar(m.RETOMADAS_PATH, {})

    # Registro de conversa que saiu do painel ainda pode ser apagado
    assert pedir(porta, 'POST', '/api/vendas', 'ana', {'id': 'c2', 'status': 'negada'})[0] == 200
    painel(['c1'])
    assert pedir(porta, 'POST', '/api/vendas', 'ana', {'id': 'c2', 'status': None})[0] == 200
    assert 'c2' not in m.carregar(m.VENDAS_PATH, {})

    # Nada muda: nem o arquivo nem a auditoria
    log = dados / 'registros_log.jsonl'
    linhas = log.read_text(encoding='utf-8').count('\n')
    antes = os.stat(m.VENDAS_PATH).st_mtime_ns
    assert pedir(porta, 'POST', '/api/vendas', 'ana', {'id': 'c1', 'status': None})[0] == 200
    assert pedir(porta, 'POST', '/api/ajustes', 'ana', {'id': 'c1', 'campos': {}})[0] == 200
    assert pedir(porta, 'POST', '/api/ajustes', 'ana', {'id': 'c1', 'campos': {'funil': 'proposta'}})[0] == 200
    linhas_com_ajuste = log.read_text(encoding='utf-8').count('\n')
    assert linhas_com_ajuste == linhas + 1, "só o ajuste que mudou algo foi auditado"
    assert pedir(porta, 'POST', '/api/ajustes', 'ana', {'id': 'c1', 'campos': {'funil': 'proposta'}})[0] == 200
    assert log.read_text(encoding='utf-8').count('\n') == linhas_com_ajuste, "o mesmo ajuste de novo não regrava"
    assert os.stat(m.VENDAS_PATH).st_mtime_ns == antes


def test_cache_gzip_por_arquivo_real_e_com_limite(projeto, tmp_path, monkeypatch):
    """Grafias diferentes do mesmo arquivo usam a mesma entrada; o cache não passa de CACHE_GZIP_MAX."""
    import gzip
    sys.path.insert(0, projeto)
    m = carregar(os.path.join(projeto, "servidor.py"), "servidor_cache_gzip")
    sys.path.remove(projeto)
    pasta = tmp_path / "painel"
    (pasta / "sub").mkdir(parents=True)
    (pasta / "app.js").write_text("console.log('painel');" * 50, encoding="utf-8")
    grafias = [str(pasta / "app.js"), str(pasta / "." / "app.js"), str(pasta / "sub" / ".." / "app.js")]
    if os.name == "nt":   # no Windows (NTFS) maiúsculas não mudam o arquivo
        grafias.append(str(pasta / "APP.JS"))
    for g in grafias:
        assert gzip.decompress(m.comprimido(g)).decode("utf-8").startswith("console.log")
    assert len(m._cache_gzip) == 1
    monkeypatch.setattr(m, "CACHE_GZIP_MAX", 3)
    for i in range(6):
        arq = pasta / f"arquivo{i}.js"
        arq.write_text(f"var x{i} = {i};", encoding="utf-8")
        m.comprimido(str(arq))
    assert len(m._cache_gzip) == 3
    assert os.path.normcase(os.path.realpath(str(pasta / "arquivo5.js"))) in m._cache_gzip, "o mais novo fica"


def test_data_js_sem_gzip_sai_da_memoria(servidor, monkeypatch):
    """data.js e mensagens.js pedidos sem gzip são lidos inteiros e o arquivo é fechado antes do envio: o envio
    direto do http.server (que segura o arquivo aberto) não é usado para eles."""
    m, porta, _ = servidor
    conteudo = 'const DASHBOARD_DATA = ' + json.dumps({'conversas': [{'id': 'c1', 'nome': 'Cliente Inventado'}]}) + ';'
    with open(os.path.join(m.DASHBOARD_DIR, 'data.js'), 'w', encoding='utf-8') as f:
        f.write(conteudo)

    def nao_usar(*a, **k):
        raise AssertionError("data.js não pode sair pelo envio direto do http.server")

    monkeypatch.setattr(m.http.server.SimpleHTTPRequestHandler, "do_GET", nao_usar)
    status, cab, corpo = pedir(porta, 'GET', '/data.js', 'ana')
    texto = corpo.decode('utf-8')
    dados = json.loads(texto[len('const DASHBOARD_DATA = '):].rstrip(';'))
    assert dados.pop('horario_loja')['vigente']   # o servidor acrescenta o horário da loja (spec 019)
    assert status == 200 and texto.startswith('const DASHBOARD_DATA = ') and dados == {'conversas': [{'id': 'c1', 'nome': 'Cliente Inventado'}]}
    assert cab['Content-Length'] == str(len(corpo)) and 'Content-Encoding' not in cab
    assert pedir(porta, 'GET', '/mensagens.js', 'ana')[0] == 403   # não sai para ninguém (etapa 7c, spec 016)
