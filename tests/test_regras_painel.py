"""Regras de negócio do painel novo (sandbox_painel/operacao.js), testadas em Node por tests/regras_painel_v2.js.

Antes rodavam só à mão; aqui entram no pytest e, com isso, no CI do GitHub."""

import os
import shutil
import subprocess

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_regras_do_painel_v2():
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    resultado = subprocess.run(
        [node, os.path.join(RAIZ, "tests", "regras_painel_v2.js"), os.path.join(RAIZ, "sandbox_painel", "operacao.js")],
        cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "Regras do painel v2" in resultado.stdout


def test_gravacao_e_valor_da_venda():
    """Bateria de usabilidade de 2026-11-03: sessão vencida aparecia como "não foi possível confirmar o salvamento"
    e "33 mil" era gravado como R$ 33. Testado em Node por tests/gravacao_e_valor.js."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    resultado = subprocess.run(
        [node, os.path.join(RAIZ, "tests", "gravacao_e_valor.js"), os.path.join(RAIZ, "sandbox_painel", "app.js")],
        cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "Gravação e valor da venda" in resultado.stdout


@pytest.mark.parametrize("pasta", ["sandbox_painel", "dashboard"])
def test_scripts_do_painel_nao_repetem_nomes(pasta, tmp_path):
    # Os scripts do painel dividem o mesmo escopo global: um `const` com o mesmo nome em dois arquivos derruba a
    # página inteira ("already been declared") e passa despercebido quando cada arquivo é testado sozinho
    # (quase aconteceu com FAIXAS_PRECO em 2026-10-21). Junta os scripts na ordem do index.html e confere.
    import re
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    html = open(os.path.join(RAIZ, pasta, "index.html"), encoding="utf-8").read()
    proprios = [s for s in re.findall(r'<script src="([^"]+)"', html)
                if not s.startswith(("vendor/", "http")) and os.path.exists(os.path.join(RAIZ, pasta, s))
                and s not in ("data.js", "mensagens.js")]
    assert "app.js" in proprios
    juntos = tmp_path / "juntos.js"
    juntos.write_text("\n;\n".join(open(os.path.join(RAIZ, pasta, s), encoding="utf-8").read() for s in proprios), encoding="utf-8")
    resultado = subprocess.run([node, "--check", str(juntos)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert resultado.returncode == 0, f"{pasta}: {', '.join(proprios)}\n{resultado.stderr}"


def test_icones_do_sandbox_so_do_sprite():
    """Ícone só do sprite de index.html (ic()), nunca símbolo ou emoji (decisão de 2026-10-19). A bateria de
    usabilidade de 2026-11-04 achou ✔, ▶ e ⊞ em botões, cabeçalhos e avisos, e o histórico de retomadas chegava a
    desenhar ic('✔'), um ícone que não existe no sprite. A spec 019 (C) tirou os ↩️ das devoluções e os ✗/✕/✅ restantes."""
    import glob
    import re
    pasta = os.path.join(RAIZ, "sandbox_painel")
    with open(os.path.join(pasta, "index.html"), encoding="utf-8") as f:
        sprite = set(re.findall(r'id="i-([a-z0-9-]+)"', f.read()))
    simbolos, faltam = [], []
    for caminho in sorted(glob.glob(os.path.join(pasta, "*.js")) + glob.glob(os.path.join(pasta, "*.html"))):
        nome = os.path.basename(caminho)
        with open(caminho, encoding="utf-8") as f:
            texto = f.read()
        simbolos += [f"{nome}: {s}" for s in re.findall(r"[✔✓▶⊞↩✗✕✅]", texto)]
        usados = re.findall(r"\bic\('([^']*)'", texto) + re.findall(r"icone:\s*'([^']*)'", texto) \
            + re.findall(r'href="#i-([^"]*)"', texto)
        faltam += [f"{nome}: {n}" for n in usados
                   if n not in ("nome", "${nome}") and (not re.fullmatch(r"[a-z0-9-]+", n) or n not in sprite)]
    assert not simbolos, simbolos
    assert not faltam, faltam
