# -*- coding: utf-8 -*-
"""
scripts/limpar_uso_de_teste.py — tira do dados/uso_tokens.jsonl as linhas que os testes gravaram nele.

Até 2026-11-07 os testes que simulam a IA gravavam no registro de uso do projeto real (o tests/guarda_dados.py
agora impede): a tela de custos contava essas linhas (modelo "m", conversas "a"/"b", sem tokens) como respostas e
erros da IA de verdade.

Linha de teste = modelo que o projeto nunca usou de verdade: nem o MODELO_PADRAO do 02_classificar_ia.py, nem o
MODELO do 00_audios.py, nem outro nome de modelo do Gemini ("gemini-...", que o --modelo do 02 pode ter usado).
Linha que não é JSON (gravação interrompida) fica como está. Nada de conteúdo é mostrado: só contagens.

    python -P scripts/limpar_uso_de_teste.py                    # só simula: mostra quantas sairiam (o padrão)
    python -P scripts/limpar_uso_de_teste.py --confirmar        # guarda uma cópia datada e reescreve sem elas
    python -P scripts/limpar_uso_de_teste.py --arquivo CAMINHO  # outro arquivo (ex.: uma cópia do real)

Com --confirmar usa a mesma trava do atualizar.py (.atualizando.lock na pasta do arquivo): com uma atualização
rodando, sai com o código 75 sem mexer em nada. A troca é atômica (arquivo temporário + os.replace) e a cópia
fica ao lado: uso_tokens.jsonl.antes-limpeza-AAAAMMDD-HHMMSS.
"""

import argparse
import importlib.util
import json
import os
import re
import shutil
import sys
import time
from collections import Counter
from datetime import datetime

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
USO_PADRAO = os.path.join(BASE, "dados", "uso_tokens.jsonl")
OCUPADO = 75   # o mesmo código do atualizar.py: outra atualização em andamento

# Onde o projeto diz qual modelo usa de verdade (constante e arquivo)
FONTES_DOS_MODELOS = (("02_classificar_ia.py", "MODELO_PADRAO"), ("00_audios.py", "MODELO"))
NOME_GEMINI = re.compile(r"^gemini-\d[\w.-]*$")


def modelos_reais(base=BASE):
    """Os modelos que o 02 e o 00_audios usam (lidos do código, sem importar: o 02 puxa o SDK do Gemini)."""
    modelos = set()
    for arquivo, constante in FONTES_DOS_MODELOS:
        try:
            with open(os.path.join(base, "scripts", arquivo), encoding="utf-8") as f:
                texto = f.read()
        except OSError:
            continue
        achado = re.search(rf"^{constante}\s*=\s*[\"']([^\"']+)[\"']", texto, re.M)
        if achado:
            modelos.add(achado.group(1))
    return modelos


def linha_de_teste(registro, reais):
    """Registro gravado por um teste: o modelo não é um dos reais nem nome de modelo do Gemini. Sem modelo (ou um
    registro que não é objeto) fica: na dúvida, não se apaga custo de verdade."""
    if not isinstance(registro, dict):
        return False
    modelo = registro.get("modelo")
    if not isinstance(modelo, str):
        return False
    return modelo not in reais and not NOME_GEMINI.match(modelo)


def separar(conteudo, reais):
    """conteudo (bytes do arquivo) -> (linhas que ficam, linhas de teste, contagem de teste por modelo e tipo,
    linhas inválidas que ficam). As linhas guardam os bytes originais (inclusive o fim de linha)."""
    ficam, de_teste, invalidas = [], [], 0
    por_modelo = Counter()
    for linha in conteudo.splitlines(keepends=True):
        try:
            registro = json.loads(linha.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            invalidas += 1
            ficam.append(linha)
            continue
        if linha_de_teste(registro, reais):
            de_teste.append(linha)
            por_modelo[(registro.get("modelo"), str(registro.get("tipo")))] += 1
        else:
            ficam.append(linha)
    return ficam, de_teste, por_modelo, invalidas


def contar_de_teste(caminho, reais=None):
    """Quantas linhas de teste o arquivo tem (None se não existe). Usado pela guarda dos testes."""
    try:
        with open(caminho, "rb") as f:
            conteudo = f.read()
    except FileNotFoundError:
        return None
    return len(separar(conteudo, modelos_reais() if reais is None else reais)[1])


def _atualizar():
    spec = importlib.util.spec_from_file_location("atualizar_trava_limpeza", os.path.join(BASE, "atualizar.py"))
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def travar(caminho):
    """A trava do atualizar.py (msvcrt no Windows) no .atualizando.lock da pasta do arquivo."""
    return _atualizar().travar(caminho)


def _trocar(origem, destino, tentativas=20):
    """os.replace com novas tentativas: no Windows falha enquanto outro processo lê o arquivo (o painel)."""
    for tentativa in range(tentativas):
        try:
            os.replace(origem, destino)
            return
        except PermissionError:
            if tentativa == tentativas - 1:
                raise
            time.sleep(0.25)


def relatorio(total, de_teste, por_modelo, invalidas):
    print(f"Linhas no arquivo: {total}")
    print(f"Linhas de teste:   {len(de_teste)}")
    for (modelo, tipo), n in sorted(por_modelo.items(), key=lambda x: (-x[1], str(x[0]))):
        print(f"   modelo {modelo!r}, tipo {tipo}: {n}")
    print(f"Ficam:             {total - len(de_teste)}" + (f" (com {invalidas} linha(s) que não são JSON)" if invalidas else ""))


def main(argv=None):
    try:
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser(description="Tira do uso_tokens.jsonl as linhas gravadas pelos testes.")
    ap.add_argument("--arquivo", default=USO_PADRAO, help="registro de uso (padrão: dados/uso_tokens.jsonl)")
    ap.add_argument("--confirmar", action="store_true", help="reescreve o arquivo (sem isto, só simula)")
    args = ap.parse_args(argv)
    caminho = os.path.abspath(args.arquivo)
    if not os.path.isfile(caminho):
        print(f"Arquivo não encontrado: {caminho}")
        return 1
    reais = modelos_reais()
    print(f"Modelos reais: {', '.join(sorted(reais)) or '(nenhum achado no código)'} e outros nomes gemini-...")

    if not args.confirmar:
        with open(caminho, "rb") as f:
            conteudo = f.read()
        ficam, de_teste, por_modelo, invalidas = separar(conteudo, reais)
        relatorio(len(ficam) + len(de_teste), de_teste, por_modelo, invalidas)
        print("Simulação: nada foi alterado." + (" Para limpar, rode de novo com --confirmar." if de_teste else ""))
        return 0

    trava = travar(os.path.join(os.path.dirname(caminho), ".atualizando.lock"))
    if trava is None:
        print("Uma atualização está rodando (a vigia do servidor ou outro terminal). Nada foi alterado; "
              "rode de novo quando ela terminar.")
        return OCUPADO
    try:
        with open(caminho, "rb") as f:
            conteudo = f.read()
        ficam, de_teste, por_modelo, invalidas = separar(conteudo, reais)
        relatorio(len(ficam) + len(de_teste), de_teste, por_modelo, invalidas)
        if not de_teste:
            print("Nada a limpar.")
            return 0
        copia = f"{caminho}.antes-limpeza-{datetime.now():%Y%m%d-%H%M%S}"
        shutil.copy2(caminho, copia)
        temporario = caminho + ".limpeza.tmp"
        with open(temporario, "wb") as f:
            f.write(b"".join(ficam))
            f.flush()
            os.fsync(f.fileno())
        # Alguém gravou no meio? O 02 e o 00_audios gravam sob a trava do atualizar; rodados à mão, sem ela
        if os.path.getsize(caminho) != len(conteudo):
            os.remove(temporario)
            print("O arquivo mudou durante a limpeza. Nada foi alterado; rode de novo.")
            return OCUPADO
        _trocar(temporario, caminho)
        print(f"Pronto: {len(de_teste)} linha(s) de teste removidas. Cópia de antes: {copia}")
        return 0
    finally:
        trava.close()


if __name__ == "__main__":
    sys.exit(main())
