# -*- coding: utf-8 -*-
"""
publicar_painel.py — leva a interface do sandbox (sandbox_painel/) para a produção (dashboard/).

A produção serve dashboard/ direto desta pasta: o que for gravado lá aparece na hora para a equipe.
Por isso o script:
  - sem --confirmar, só mostra o que mudaria (não grava nada);
  - antes de trocar, guarda a interface atual em _obsoletos/painel_publicado/AAAA-MM-DD_HHMMSS/;
  - grava cada arquivo novo ao lado (".novo") e só então troca, para ninguém abrir um arquivo pela metade;
  - nunca mexe em data.js, mensagens.js e cadencia_retomada.js (dados) nem nas pastas do sandbox que começam com "_" ou ".".

    python scripts/publicar_painel.py                 # mostra o que mudaria
    python scripts/publicar_painel.py --confirmar     # publica (com cópia de segurança)
    python scripts/publicar_painel.py --voltar        # devolve a última interface guardada

Não precisa reiniciar o servidor: são só arquivos da interface (HTML, CSS, JS). Quem estiver com o painel
aberto vê a versão nova ao recarregar a página.
"""

import argparse
import filecmp
import os
import shutil
import sys
from datetime import datetime

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Dados gerados direto em dashboard/ pelo atualizar.py: a cópia do sandbox é mais velha e não pode substituir
DADOS = {'data.js', 'mensagens.js', 'cadencia_retomada.js'}


def arquivos_da_interface(origem):
    """Caminhos relativos dos arquivos da interface em `origem` (sem dados e sem pastas com "_")."""
    saida = []
    for raiz, pastas, nomes in os.walk(origem):
        pastas[:] = sorted(p for p in pastas if not p.startswith(('_', '.')))   # nem pastas ocultas (.pytest_cache)
        for nome in sorted(nomes):
            if nome in DADOS or nome.endswith('.novo'):
                continue
            saida.append(os.path.relpath(os.path.join(raiz, nome), origem))
    return saida


def diferencas(origem, destino):
    """(novos, alterados, iguais) entre a interface de origem e a do destino."""
    novos, alterados, iguais = [], [], []
    for rel in arquivos_da_interface(origem):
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


def publicar(origem, destino, pasta_copias, agora=None):
    novos, alterados, _ = diferencas(origem, destino)
    rels = novos + alterados
    if not rels:
        return None, []
    copia = guardar(destino, rels, pasta_copias, agora)
    trocar(origem, destino, rels)
    return copia, rels


def voltar(destino, pasta_copias):
    """Devolve a última interface guardada. Arquivos que a publicação criou (sem versão anterior) ficam."""
    if not os.path.isdir(pasta_copias):
        return None, []
    copias = sorted(d for d in os.listdir(pasta_copias) if os.path.isdir(os.path.join(pasta_copias, d)))
    if not copias:
        return None, []
    copia = os.path.join(pasta_copias, copias[-1])
    rels = [r for r in arquivos_da_interface(copia) if r != 'ARQUIVOS.txt']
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

    novos, alterados, iguais = diferencas(origem, destino)
    print(f'De {origem}\npara {destino}\n')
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
    copia, rels = publicar(origem, destino, copias)
    print(f'\nPublicado: {len(rels)} arquivo(s). Interface anterior guardada em {copia}.')
    print('Recarregue o painel para ver. Para voltar: python scripts/publicar_painel.py --voltar')


if __name__ == '__main__':
    main()
