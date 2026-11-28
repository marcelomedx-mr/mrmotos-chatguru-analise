# -*- coding: utf-8 -*-
"""
publicar_painel.py — leva a interface do sandbox (sandbox_painel/) para a produção (dashboard/).

A produção serve dashboard/ direto desta pasta: o que for gravado lá aparece na hora para a equipe.
Por isso o script:
  - sem --confirmar, só mostra o que mudaria (não grava nada);
  - antes de trocar, guarda a interface atual em _obsoletos/painel_publicado/AAAA-MM-DD_HHMMSS/;
  - grava cada arquivo novo ao lado (".novo") e só então troca, para ninguém abrir um arquivo pela metade;
  - nunca mexe em data.js, mensagens.js e cadencia_retomada.js (dados) nem nas pastas do sandbox que começam com "_" ou ".";
  - só leva os arquivos da lista ARQUIVOS_DO_PAINEL do servidor.py (a mesma que o login de carteira pode baixar),
    com extensão de interface (html, js, css, json, svg, png, ico, woff2): um arquivo solto no sandbox (rascunho,
    cópia de dados, .zip) não vai para a produção. Arquivo novo do painel entra primeiro na lista. Sem a lista
    (servidor.py ilegível), vale só a regra das extensões (auditoria P-10, 2026-11-01).

    python scripts/publicar_painel.py                 # mostra o que mudaria
    python scripts/publicar_painel.py --confirmar     # publica (com cópia de segurança)
    python scripts/publicar_painel.py --voltar        # devolve a última interface guardada

Não precisa reiniciar o servidor: são só arquivos da interface (HTML, CSS, JS). Quem estiver com o painel
aberto vê a versão nova ao recarregar a página.
"""

import argparse
import ast
import filecmp
import os
import shutil
import sys
from datetime import datetime

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Dados gerados direto em dashboard/ pelo atualizar.py: a cópia do sandbox é mais velha e não pode substituir
DADOS = {'data.js', 'mensagens.js', 'cadencia_retomada.js'}
EXTENSOES = ('.html', '.js', '.css', '.json', '.svg', '.png', '.ico', '.woff2')
PADRAO = object()   # "use a lista do servidor.py"


def lista_esperada():
    """ARQUIVOS_DO_PAINEL do servidor.py, lido sem importar o servidor (que liga a vigia e o resto). None sem ela."""
    try:
        with open(os.path.join(BASE, 'servidor.py'), encoding='utf-8') as f:
            arvore = ast.parse(f.read())
    except (OSError, SyntaxError, ValueError):
        return None
    for no in arvore.body:
        if isinstance(no, ast.Assign) and any(isinstance(a, ast.Name) and a.id == 'ARQUIVOS_DO_PAINEL' for a in no.targets):
            valor = no.value
            if isinstance(valor, ast.Call) and valor.args:   # frozenset({...})
                valor = valor.args[0]
            try:
                nomes = ast.literal_eval(valor)
            except ValueError:
                return None
            return {str(n) for n in nomes} - DADOS
    return None


def _permitido(rel, permitidos):
    nome = rel.replace(os.sep, '/')
    if not nome.lower().endswith(EXTENSOES):
        return False
    return permitidos is None or nome in permitidos


def _candidatos(origem):
    """Arquivos de `origem` fora dos dados, de pastas com "_" ou "." e de atalhos (que apontariam para fora)."""
    for raiz, pastas, nomes in os.walk(origem):
        pastas[:] = sorted(p for p in pastas if not p.startswith(('_', '.')))   # nem pastas ocultas (.pytest_cache)
        for nome in sorted(nomes):
            caminho = os.path.join(raiz, nome)
            if nome in DADOS or nome.endswith('.novo') or os.path.islink(caminho):
                continue
            yield os.path.relpath(caminho, origem)


def arquivos_da_interface(origem, permitidos=PADRAO):
    """Caminhos relativos dos arquivos da interface em `origem` que podem ser publicados: na lista `permitidos`
    (padrão: a do servidor.py; None: só a regra das extensões) e com extensão de interface."""
    if permitidos is PADRAO:
        permitidos = lista_esperada()
    return [rel for rel in _candidatos(origem) if _permitido(rel, permitidos)]


def recusados(origem, permitidos=PADRAO):
    """Arquivos soltos em `origem` que não vão para a produção (fora da lista ou com extensão estranha)."""
    if permitidos is PADRAO:
        permitidos = lista_esperada()
    return [rel for rel in _candidatos(origem) if not _permitido(rel, permitidos)]


def diferencas(origem, destino, permitidos=PADRAO):
    """(novos, alterados, iguais) entre a interface de origem e a do destino."""
    novos, alterados, iguais = [], [], []
    for rel in arquivos_da_interface(origem, permitidos):
        alvo = os.path.join(destino, rel)
        if not os.path.exists(alvo):
            novos.append(rel)
        elif filecmp.cmp(os.path.join(origem, rel), alvo, shallow=False):
            iguais.append(rel)
        else:
            alterados.append(rel)
    return novos, alterados, iguais


def guardar(destino, rels, pasta_copias, agora=None):
    """Copia a interface atual (os arquivos que vão mudar) para uma pasta com data e hora; devolve o caminho."""
    carimbo = (agora or datetime.now()).strftime('%Y-%m-%d_%H%M%S')
    copia = os.path.join(pasta_copias, carimbo)
    for rel in rels:
        atual = os.path.join(destino, rel)
        if os.path.exists(atual):
            alvo = os.path.join(copia, rel)
            os.makedirs(os.path.dirname(alvo), exist_ok=True)
            shutil.copy2(atual, alvo)
    os.makedirs(copia, exist_ok=True)
    with open(os.path.join(copia, 'ARQUIVOS.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(rels) + '\n')
    return copia


def trocar(origem, destino, rels):
    """Grava cada arquivo como .novo e depois troca todos (os.replace é atômico por arquivo)."""
    for rel in rels:
        alvo = os.path.join(destino, rel)
        os.makedirs(os.path.dirname(alvo), exist_ok=True)
        shutil.copy2(os.path.join(origem, rel), alvo + '.novo')
    for rel in rels:
        alvo = os.path.join(destino, rel)
        os.replace(alvo + '.novo', alvo)


def publicar(origem, destino, pasta_copias, agora=None, permitidos=PADRAO):
    novos, alterados, _ = diferencas(origem, destino, permitidos)
    rels = novos + alterados
    if not rels:
        return None, []
    copia = guardar(destino, rels, pasta_copias, agora)
    trocar(origem, destino, rels)
    return copia, rels


def voltar(destino, pasta_copias, permitidos=PADRAO):
    """Devolve a última interface guardada. Arquivos que a publicação criou (sem versão anterior) ficam."""
    if not os.path.isdir(pasta_copias):
        return None, []
    copias = sorted(d for d in os.listdir(pasta_copias) if os.path.isdir(os.path.join(pasta_copias, d)))
    if not copias:
        return None, []
    copia = os.path.join(pasta_copias, copias[-1])
    rels = [r for r in arquivos_da_interface(copia, permitidos) if r != 'ARQUIVOS.txt']
    trocar(copia, destino, rels)
    return copia, rels


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description='Publica a interface do sandbox na produção (dashboard/)')
    ap.add_argument('--confirmar', action='store_true', help='publica de verdade (sem isto, só mostra o que mudaria)')
    ap.add_argument('--voltar', action='store_true', help='devolve a última interface guardada')
    args = ap.parse_args()
    origem = os.path.join(BASE, 'sandbox_painel')
    destino = os.path.join(BASE, 'dashboard')
    copias = os.path.join(BASE, '_obsoletos', 'painel_publicado')

    if args.voltar:
        copia, rels = voltar(destino, copias)
        if not copia:
            sys.exit('Nenhuma interface guardada em _obsoletos/painel_publicado/.')
        print(f'Interface devolvida a partir de {copia} ({len(rels)} arquivo(s)). Recarregue o painel.')
        return

    permitidos = lista_esperada()
    if permitidos is None:
        print('Aviso: não achei ARQUIVOS_DO_PAINEL no servidor.py; vale só a regra das extensões.')
    novos, alterados, iguais = diferencas(origem, destino, permitidos)
    print(f'De {origem}\npara {destino}\n')
    for rel in recusados(origem, permitidos):
        print(f'    fica de fora (não está em ARQUIVOS_DO_PAINEL ou não é arquivo de interface): {rel}')
    print(f'  {len(alterados)} arquivo(s) mudam, {len(novos)} novo(s), {len(iguais)} igual(is).')
    for rel in alterados:
        print(f'    muda: {rel}')
    for rel in novos:
        print(f'    novo: {rel}')
    if not (novos or alterados):
        print('\nNada a publicar: a produção já está igual ao sandbox.')
        return
    if not args.confirmar:
        print('\nNada foi gravado. Para publicar: python scripts/publicar_painel.py --confirmar')
        return
    copia, rels = publicar(origem, destino, copias, permitidos=permitidos)
    print(f'\nPublicado: {len(rels)} arquivo(s). Interface anterior guardada em {copia}.')
    print('Recarregue o painel para ver. Para voltar: python scripts/publicar_painel.py --voltar')


if __name__ == '__main__':
    main()
