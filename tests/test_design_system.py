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


def test_tokens_documentados_no_topo(css, regras):
    topo = css.lstrip()
    assert topo.startswith("/*"), "o arquivo começa pela documentação dos tokens"
    doc = topo[:topo.index("*/")]
    for nome in ("--ease-out", "--ease-in-out", "--ease-drawer", "--radius-sm", "--shadow-1", "--fs-xs", "--accent-danger"):
        assert nome in doc, f"{nome} sem documentação no topo"
    # as camadas na ordem: tokens, base, componentes, telas (os cabeçalhos de seção, não a menção na documentação)
    fim_doc = css.index("*/")
    posicoes = [css.find("── CAMADA 1 · TOKENS", fim_doc)] + [
        css.find(f"\n   CAMADA {n}\n", fim_doc) for n in ("2 · BASE", "3 · COMPONENTES", "4 · TELAS")]
    assert all(p > 0 for p in posicoes) and posicoes == sorted(posicoes), posicoes
    primeira = regras[0]
    assert primeira[0] == ":root" and not primeira[1], "a primeira regra é o bloco de tokens"


# ── Tipografia ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_fonte_minima_de_12px(regras):
    pequenas = []
    for sel, ctx, p, v, imp in _decls(regras):
        if p == "font-size" or p.startswith("--fs"):
            px = em_px(v)
            if px is not None and px < 12:
                pequenas.append(f"{sel} {{{p}: {v}}}")
    assert not pequenas, pequenas


# ── Raios, sombras e cores ────────────────────────────────────────────────────────────────────────────────────────
RAIOS = {"--radius-sm", "--radius-md", "--radius-lg", "--radius-xl"}


def test_no_maximo_4_raios_por_token(regras):
    tokens = {p for sel, ds in _blocos_de_tokens(regras) for p, v, imp in ds if p.startswith("--radius")}
    assert tokens - {"--radius-full"} == RAIOS, tokens
    soltos = []
    for sel, ctx, p, v, imp in _decls(regras):
        if "radius" in p and not p.startswith("--"):
            # cantos concêntricos derivam do token (o de dentro = o de fora menos o respiro): calc(var(--radius-sm) - 2px)
            resto = re.sub(r"calc\(var\(--radius-(sm|md|lg|xl)\)\s*[-+/*]\s*[\d.]+(px)?\)|var\(--radius-(sm|md|lg|xl|full)\)|\b0\b|50%|inherit",
                           "", v).strip()
            if resto:
                soltos.append(f"{sel} {{{p}: {v}}}")
    assert not soltos, soltos


def test_sombras_em_2_niveis(regras):
    tokens = {p for sel, ds in _blocos_de_tokens(regras) for p, v, imp in ds if p.startswith("--shadow")}
    assert tokens == {"--shadow-1", "--shadow-2"}, tokens
    soltas = [f"{sel} {{box-shadow: {v}}}" for sel, ctx, p, v, imp in _decls(regras)
              if p == "box-shadow" and not re.fullmatch(r"none|var\(--(shadow-1|shadow-2|anel-foco|contorno-[\w-]+)\)", v)]
    assert not soltas, soltas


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


UTILITARIOS = {"[hidden]", ".sr-only", ".cell-good", ".cell-bad", ".score-badge-high", ".score-badge-mid", ".score-badge-low",
               ".canais-donut-wrap canvas"}   # o Chart.js põe largura e altura inline no canvas: só !important vence


def test_important_so_em_utilitarios(regras):
    """Eram 82; agora só os estados que o JS liga (seção Utilitários), o movimento reduzido e o canvas do Chart.js."""
    def utilitario(sel, ctx):
        return any("prefers-reduced-motion" in c for c in ctx) or sel in UTILITARIOS
    fora = [f"{sel} {{{p}: {v} !important}}" for sel, ctx, p, v, imp in _decls(regras) if imp and not utilitario(sel, ctx)]
    assert not fora, fora


# ── Movimento ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _tokens(regras, seletor=":root"):
    return {p: v for sel, ds in _blocos_de_tokens(regras) if sel == seletor for p, v, imp in ds}


def test_tokens_de_movimento(regras):
    t = _tokens(regras)
    assert t.get("--ease-out") == "cubic-bezier(0.23, 1, 0.32, 1)"
    assert t.get("--ease-in-out") == "cubic-bezier(0.77, 0, 0.175, 1)"
    assert t.get("--ease-drawer") == "cubic-bezier(0.32, 0.72, 0, 1)"
    ms = {k: float(v[:-2]) for k, v in t.items() if k.startswith("--dur-") and v.endswith("ms")}
    assert 100 <= ms.get("--dur-toque", 0) <= 160, ms
    assert 150 <= ms.get("--dur-menu", 0) <= 250, ms
    assert ms.get("--dur-modal") == 250, ms
    assert ms.get("--dur-folha") == 500, ms


def _movimento(regras):
    return [(sel, ctx, p, v) for sel, ctx, p, v, imp in _decls(regras)
            if p in ("transition", "transition-timing-function", "transition-duration", "transition-property",
                     "animation", "animation-timing-function", "animation-duration")]


def test_curvas_e_duracoes_so_dos_tokens(regras):
    soltas = [f"{sel} {{{p}: {v}}}" for sel, ctx, p, v in _movimento(regras)
              if re.search(r"cubic-bezier|\bease(-in|-out|-in-out)?\b|\blinear\b|\b\d+(\.\d+)?m?s\b", re.sub(r"var\(--[\w-]+\)", "", v))
              and not re.search(r"\binfinite\b", v) and not any("prefers-reduced-motion" in c for c in ctx)]
    assert not soltas, soltas


def test_sem_transition_all_nem_quique(regras):
    ruins = [f"{sel} {{{p}: {v}}}" for sel, ctx, p, v in _movimento(regras)
             if re.search(r"(^|,)\s*all\b", v) or "--ease-spring" in v]
    assert not ruins, ruins
    assert "--ease-spring" not in _tokens(regras)


def test_barras_animam_por_transform(regras):
    """Barras crescem por transform: scaleX (composição na GPU), não por width (recalcula o layout a cada quadro).
    Exceção: o menu recolhido do computador, que abre por cima do conteúdo e cuja largura é o próprio efeito."""
    ruins = [f"{sel} {{{p}: {v}}}" for sel, ctx, p, v in _movimento(regras)
             if re.search(r"\b(width|height|max-height|top|left)\b", v) and sel != "body.menu-recolhido .app-sidebar"]
    assert not ruins, ruins
    barras = [(sel, v) for sel, ctx, p, v in _movimento(regras) if re.search(r"(fill|barra)\b", sel) and p == "transition"
              and not any("prefers-reduced-motion" in c for c in ctx) and not v.startswith("stroke-dashoffset")]
    # Eram 6+ contando barras que nenhuma tela desenhava (topmoto, gargalo, canal, task-prog), apagadas na frente H
    assert len(barras) >= 4 and all(v.startswith("transform ") for sel, v in barras), barras


def test_movimento_reduzido_suave(regras):
    """Com movimento reduzido: sem deslocamento (transform, posição), mas opacidade e cor continuam com transição curta.
    Antes zerava tudo (`* { transition-duration: .01ms }`)."""
    reduzido = [(sel, p, v) for sel, ctx, p, v, imp in _decls(regras) if any("prefers-reduced-motion: reduce" in c for c in ctx)]
    assert reduzido
    assert not [r for r in reduzido if r[1] in ("transition-duration", "transition") and re.match(r"\.?0*1?ms|0s", r[2])], reduzido
    props = [v for sel, p, v in reduzido if p == "transition-property"]
    assert props and all("transform" not in v and "opacity" in v and "color" in v for v in props), props


def test_hover_so_com_mouse(regras):
    """:hover só vale com mouse de verdade; no toque o "hover grudado" deixava o botão aceso depois do toque."""
    soltos = [sel for sel, ctx, ds in regras if ":hover" in sel
              and not any(re.search(r"\(hover:\s*hover\)\s*and\s*\(pointer:\s*fine\)", c) for c in ctx)]
    assert not soltos, soltos


# ── Números e acessibilidade ──────────────────────────────────────────────────────────────────────────────────────
def test_numeros_com_largura_fixa(regras):
    com = {sel for sel, ctx, p, v, imp in _decls(regras) if p == "font-variant-numeric" and "tabular-nums" in v}
    texto = " ".join(com)
    for classe in (".kpi-value", "td", ".badge", ".opp-pill-count"):
        assert classe in texto, f"{classe} sem tabular-nums"


def test_contraste_alto_e_transparencia_reduzida(css):
    assert re.search(r"@media\s*\(prefers-contrast:\s*more\)", css)
    assert re.search(r"@media\s*\(prefers-reduced-transparency:\s*reduce\)", css)


# ── CSS sem uso (spec 019, frente H) ──────────────────────────────────────────────────────────────────────────────
# Classe ou id do style.css que nenhum arquivo do painel monta é regra morta: pesa a folha e confunde quem mexe nela.
# Nome montado no código conta como usado: pedaço antes de `${...}` ou de `' + x` (prefixo, "badge-urgency-") e depois
# (sufixo, "-ativo"). Por cautela, os .py do projeto também contam (HTML montado no servidor).
def _codigo_do_painel():
    import glob
    arquivos = glob.glob(os.path.join(PASTA, "*.js")) + glob.glob(os.path.join(PASTA, "*.html")) \
        + glob.glob(os.path.join(PASTA, "vendor", "*.js")) + glob.glob(os.path.join(RAIZ, "*.py")) \
        + glob.glob(os.path.join(RAIZ, "scripts", "*.py"))
    textos = []
    for caminho in arquivos:
        if os.path.basename(caminho) in ("data.js", "mensagens.js", "cadencia_retomada.js"):
            continue   # dados gerados, fora do git
        with open(caminho, encoding="utf-8") as f:
            textos.append(f.read())
    return "\n".join(textos)


def _nomes_que_precisam_existir(seletor):
    """Classes e ids sem os quais o seletor não casa: fora de :not(), :is(), :where(), :has() e de [atributo]."""
    s = seletor
    while True:
        novo = re.sub(r":(not|is|where|has|nth-child|nth-last-child)\([^()]*\)", " ", s)
        if novo == s:
            break
        s = novo
    s = re.sub(r"\[[^\]]*\]", " ", s)
    return re.findall(r"[.#](-?[A-Za-z_][\w-]*)", s)


def test_css_sem_regra_morta(regras):
    codigo = _codigo_do_painel()
    prefixos = {p for p in set(re.findall(r"([A-Za-z][\w-]*)\$\{", codigo)) | set(re.findall(r"([A-Za-z][\w-]*)['\"]\s*\+", codigo))
                if len(p) >= 3 and p[-1] in "-_"}
    sufixos = {s for s in set(re.findall(r"\}([\w-]*[A-Za-z][\w-]*)", codigo)) | set(re.findall(r"\+\s*['\"]([\w-]+)", codigo))
               if len(s) >= 3 and s[0] in "-_"}

    palavras = set(re.findall(r"[\w-]+", codigo))   # o nome inteiro, com hífen: "btn" não vale por "btn-link"

    def usado(nome):
        return nome in palavras or any(nome.startswith(p) for p in prefixos) or any(nome.endswith(s) for s in sufixos)

    mortos = set()
    for sel, ctx, ds in regras:
        if sel.startswith("@") or re.fullmatch(r"(from|to|[\d.%,\s]+)", sel):
            continue
        for parte in re.split(r",(?![^()]*\))", sel):
            faltam = [n for n in _nomes_que_precisam_existir(parte) if not usado(n)]
            if faltam:
                mortos.add(f"{parte.strip()}  (sem uso: {', '.join(faltam)})")
    assert not mortos, f"{len(mortos)} seletores sem uso no código do painel:\n" + "\n".join(sorted(mortos))