"""O app.js do painel dividido por tela (spec 019, frente H), sem mudar o comportamento.

Os scripts do painel são clássicos e dividem o mesmo escopo global (sem módulos: o atualizar.py abre o painel por
file://). Os arquivos das telas entram no index.html no lugar do app.js, na ordem que o código usa ao carregar, e na
lista que o login de carteira pode baixar (ARQUIVOS_DO_PAINEL, que o publicar_painel.py também lê)."""

import ast
import os
import re
import shutil
import subprocess

import pytest

from conftest import fonte_do_painel, pecas_do_app

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SANDBOX = os.path.join(RAIZ, "sandbox_painel")


def _scripts(pasta):
    with open(os.path.join(pasta, "index.html"), encoding="utf-8") as f:
        return re.findall(r'<script src="([^"?]+)', f.read())


def _arquivos_do_painel():
    with open(os.path.join(RAIZ, "servidor.py"), encoding="utf-8") as f:
        arvore = ast.parse(f.read())
    for no in arvore.body:
        if isinstance(no, ast.Assign) and any(isinstance(a, ast.Name) and a.id == "ARQUIVOS_DO_PAINEL" for a in no.targets):
            return set(ast.literal_eval(no.value.args[0]))
    raise AssertionError("ARQUIVOS_DO_PAINEL não encontrado no servidor.py")


def test_telas_em_arquivos_proprios_no_lugar_do_app_js():
    """As telas entram juntas, no lugar do app.js: depois do gerente.js (que o app.js usa ao carregar, no horário da
    loja) e antes do apple-shell.js e do gestos.js (que clicam nos botões que as telas montam)."""
    pecas = pecas_do_app()
    assert pecas[0] == "app.js" and len(pecas) > 5, pecas
    scripts = _scripts(SANDBOX)
    assert [s for s in scripts if s in pecas] == pecas, scripts
    i = scripts.index("app.js")
    assert scripts[i:i + len(pecas)] == pecas, "as telas ficam juntas, sem outro script no meio"
    assert scripts[i - 1] == "gerente.js" and scripts[i + len(pecas):] == ["apple-shell.js", "gestos.js"], scripts
    for peca in pecas:
        assert os.path.exists(os.path.join(SANDBOX, peca)), peca


def test_telas_na_lista_da_carteira_e_da_publicacao():
    """Sem o arquivo em ARQUIVOS_DO_PAINEL, o login de carteira recebe 404 e a página do vendedor quebra; a publicação
    (publicar_painel.py) também só leva o que está nessa lista."""
    lista = _arquivos_do_painel()
    assert set(pecas_do_app()) <= lista, set(pecas_do_app()) - lista
    import importlib.util
    spec = importlib.util.spec_from_file_location("publicar_painel_div", os.path.join(RAIZ, "scripts", "publicar_painel.py"))
    pp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pp)
    assert set(pecas_do_app()) <= set(pp.arquivos_da_interface(SANDBOX)), "a publicação leva todas as telas"


def test_cada_script_do_sandbox_tem_sintaxe_valida_sozinho():
    """Juntos, dois pedaços de uma função cortada no meio passariam no node --check; cada arquivo, sozinho, não."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    for nome in _scripts(SANDBOX):
        caminho = os.path.join(SANDBOX, nome)
        if nome.startswith("vendor/") or not os.path.exists(caminho):
            continue
        r = subprocess.run([node, "--check", caminho], capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 0, f"{nome}: {r.stderr}"


def test_fonte_do_painel_junta_as_telas_na_ordem(tmp_path):
    """Os testes que recortam funções do app.js pelo nome leem o texto de todas as telas (tests/fonte_do_painel.js)."""
    texto = fonte_do_painel(SANDBOX)
    for funcao in ("function initTabs(", "function renderOverview(", "function renderOpportunities(",
                   "function renderSellers(", "function renderProducts(", "function renderBottlenecks(",
                   "function applyFilters(", "function renderBusca(", "function abrirAtender(", "function renderHojeCelular("):
        assert texto.count(funcao) == 1, funcao
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    js = "require('fs').writeFileSync(process.argv[3], require(process.argv[1]).fonteDoPainel(process.argv[2]))"
    for pasta in ("sandbox_painel", "dashboard"):
        saida = tmp_path / f"{pasta}.js"
        r = subprocess.run([node, "-e", js, os.path.join(RAIZ, "tests", "fonte_do_painel.js"), os.path.join(RAIZ, pasta, "app.js"),
                            str(saida)], capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 0, r.stderr
        assert saida.read_text(encoding="utf-8") == fonte_do_painel(os.path.join(RAIZ, pasta)), pasta
