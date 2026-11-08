"""Design system único do painel (spec 019, frente B): uma folha de estilo só, em camadas (tokens → base →
componentes → telas), com as regras de tipografia, raios, sombras, cores, tema e movimento medidas aqui.

Lê sandbox_painel/style.css com um leitor mínimo de CSS (sem dependência nova). A prova de que a junção não mudou o
visual está nos prints antes/depois da rodada (base sintética, 1440 e 375 px, claro e escuro); o que pode ser
conferido no navegador (fonte mínima desenhada, curvas em uso, movimento reduzido) está em
test_design_system_navegador.py."""

import os
import re

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASTA = os.path.join(RAIZ, "sandbox_painel")


# ── Leitor mínimo de CSS ──────────────────────────────────────────────────────────────────────────────────────────
def _sem_comentarios(t):
    return re.sub(r"/\*.*?\*/", "", t, flags=re.S)


def _fim_do_bloco(t, i):
    nivel = 0
    j = i
    while j < len(t):
        c = t[j]
        if c in "\"'":
            j = t.index(c, j + 1) + 1
            continue
        if c == "{":
            nivel += 1
        elif c == "}":
            nivel -= 1
            if nivel == 0:
                return j
        j += 1
    raise ValueError("bloco sem fim")


def _declaracoes(corpo):
    saida, atual, nivel, j = [], "", 0, 0
    while j < len(corpo):
        c = corpo[j]
        if c in "\"'":
            k = corpo.index(c, j + 1) + 1
            atual += corpo[j:k]
            j = k
            continue
        nivel += (c == "(") - (c == ")")
        if c == ";" and nivel == 0:
            saida.append(atual)
            atual = ""
        else:
            atual += c
        j += 1
    saida.append(atual)
    decls = []
    for d in saida:
        if ":" not in d:
            continue
        prop, valor = d.split(":", 1)
        valor = valor.strip()
        importante = bool(re.search(r"!\s*important\s*$", valor, re.I))
        valor = re.sub(r"\s*!\s*important\s*$", "", valor, flags=re.I)
        decls.append((prop.strip().lower(), valor, importante))
    return decls


def ler_regras(texto, contexto=()):
    """[(seletor, contexto de @media/@supports, [(prop, valor, importante)])], na ordem do arquivo."""
    t = _sem_comentarios(texto) if not contexto else texto
    regras, j, inicio = [], 0, 0
    while j < len(t):
        c = t[j]
        if c in "\"'":
            j = t.index(c, j + 1) + 1
            continue
        if c == "{":
            fim = _fim_do_bloco(t, j)
            cabeca = " ".join(t[inicio:j].split())
            if cabeca.startswith("@media") or cabeca.startswith("@supports"):
                regras += ler_regras(t[j + 1:fim], contexto + (cabeca,))
            elif not cabeca.startswith("@"):
                regras.append((cabeca, contexto, _declaracoes(t[j + 1:fim])))
            j = inicio = fim + 1
            continue
        if c == ";" and t[inicio:j].strip().startswith("@"):
            inicio = j + 1
        j += 1
    return regras


def em_px(valor):
    m = re.fullmatch(r"(-?[\d.]+)(px|rem)", valor.strip())
    if not m:
        return None
    return float(m.group(1)) * (16 if m.group(2) == "rem" else 1)


@pytest.fixture(scope="module")
def css():
    with open(os.path.join(PASTA, "style.css"), encoding="utf-8") as f:
        return f.read()


@pytest.fixture(scope="module")
def regras(css):
    return ler_regras(css)


def _decls(regras):
    return [(sel, ctx, p, v, imp) for sel, ctx, ds in regras for p, v, imp in ds]


def _blocos_de_tokens(regras):
    """Os blocos :root de tokens (escuro, que é o padrão) e :root[data-theme="light"], fora de @media."""
    return [(sel, ds) for sel, ctx, ds in regras if not ctx and sel in (':root', ':root[data-theme="light"]')]


# ── Uma folha só ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_painel_carrega_uma_folha_de_estilo_so():
    with open(os.path.join(PASTA, "index.html"), encoding="utf-8") as f:
        html = f.read()
    folhas = re.findall(r'<link[^>]+rel="stylesheet"[^>]+href="([^"]+)"', html)
    assert folhas == ["style.css"], folhas
    # apple.css fica vazio enquanto as páginas de entrar e o servidor ainda o pedem
    with open(os.path.join(PASTA, "apple.css"), encoding="utf-8") as f:
        assert not ler_regras(f.read())


# ── Raios, sombras e cores ────────────────────────────────────────────────────────────────────────────────────────
RAIOS = {"--radius-sm", "--radius-md", "--radius-lg", "--radius-xl"}


def test_cores_semanticas_definidas_uma_vez(regras):
    """Cada cor semântica é definida uma vez por tema (escuro no :root, claro no :root[data-theme="light"])."""
    vistos = {}
    for sel, ctx, p, v, imp in _decls(regras):
        if p.startswith("--accent") or p.startswith("--text-") or p.startswith("--bg-"):
            chave = (sel, ctx, p)
            vistos[chave] = vistos.get(chave, 0) + 1
    repetidas = [k for k, n in vistos.items() if n > 1]
    assert not repetidas, repetidas
    fora = [(sel, ctx, p) for sel, ctx, p, v, imp in _decls(regras)
            if p.startswith("--accent") and sel not in (":root", ':root[data-theme="light"]')]
    assert not fora, fora


def test_tema_claro_so_por_tokens(regras):
    """O tema claro troca tokens; não há regra de componente presa a um tema (eram ~133)."""
    soltas = [sel for sel, ctx, ds in regras if "data-theme" in sel
              and not (sel in (':root', ':root[data-theme="light"]') and all(p.startswith("--") or p == "color-scheme" for p, v, i in ds))]
    assert not soltas, soltas


# ── Movimento ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _tokens(regras, seletor=":root"):
    return {p: v for sel, ds in _blocos_de_tokens(regras) if sel == seletor for p, v, imp in ds}


def _movimento(regras):
    return [(sel, ctx, p, v) for sel, ctx, p, v, imp in _decls(regras)
            if p in ("transition", "transition-timing-function", "transition-duration", "transition-property",
                     "animation", "animation-timing-function", "animation-duration")]
