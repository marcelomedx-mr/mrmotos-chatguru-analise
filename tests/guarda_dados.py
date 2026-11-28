# -*- coding: utf-8 -*-
"""Guarda do dados/ real do projeto durante os testes (ligada pelo tests/conftest.py).

Os testes rodam a partir da pasta do projeto, e na máquina do dono essa pasta é a PRODUÇÃO, com o painel no ar. Um
módulo da raiz carregado por um teste (ou reaproveitado de sys.modules pelo script de uma cópia: o 02 da cópia faz
`import operacao_local` e recebia o da raiz) monta os caminhos com a pasta onde está e gravava no dados/ real. Assim
entraram 887 linhas de teste no dados/uso_tokens.jsonl (modelo "m"), e a tela de custos mostrava ~10% de erro da IA
quando o real era 0,5% (2026-11-07).

Três camadas:
1. desvio(): antes de cada teste, e depois de cada conftest.carregar(), os caminhos de módulo (e os valores padrão
   das funções) que apontam para o dados/ real passam a apontar para uma pasta temporária com a mesma estrutura.
2. Auditoria (sys.addaudithook): neste processo, gravar em dados/, dashboard/, raw/ ou csv_processados/ do projeto
   real (abrir para escrita, renomear, apagar, criar pasta, sqlite sem mode=ro...) é recusado com PermissionError e
   anotado com o nome do teste, que falha mesmo se o código engolir o erro.
3. Retrato do dados/ real (nomes, tamanhos e datas) no começo e no fim da sessão: pega o que um subprocesso gravou.
   Com o painel no ar (porta 8080 respondendo) ele grava no dados/ o tempo todo; aí a diferença vira aviso, e só o
   uso_tokens.jsonl é conferido linha a linha (linha de teste nova = falha).
"""

import contextlib
import importlib.util
import os
import pathlib
import socket
import sys
import types
import warnings
import weakref

import pytest

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
DADOS_REAIS = os.path.join(RAIZ, "dados")
# Pastas da produção que nenhum teste grava (a equipe vê dashboard/ na hora; a vigia lê raw/)
PROTEGIDAS = tuple(os.path.join(RAIZ, p) for p in ("dados", "dashboard", "raw", "csv_processados"))
PORTA_DO_PAINEL = 8080


def _norm(caminho):
    return os.path.normcase(os.path.abspath(caminho))


def _dentro(caminho_norm, pasta_norm):
    return caminho_norm == pasta_norm or caminho_norm.startswith(pasta_norm.rstrip(os.sep) + os.sep)


_RAIZ_N = _norm(RAIZ)
_TESTES_N = _norm(AQUI)
_DADOS_N = _norm(DADOS_REAIS)

_estado = {"ligada": False, "teste": None, "pastas": [_norm(p) for p in PROTEGIDAS], "bloqueios": [],
           "retrato": None, "uso_de_teste": None}
_desvio = {"mp": None, "fabrica": None, "destino": None, "feitos": set()}
_carregados = weakref.WeakSet()


def no_dados_real(caminho):
    """O caminho (absoluto) fica no dados/ do projeto real?"""
    try:
        texto = os.fsdecode(os.fspath(caminho))
    except TypeError:
        return False
    return os.path.isabs(texto) and _dentro(_norm(texto), _DADOS_N)


# ── 2. Auditoria: gravação neste processo ────────────────────────────────────────────────────────────────────────
# evento -> (posição do caminho gravado, posição do dir_fd dele ou None). Com dir_fd (-1 = sem), um nome relativo vale
# na pasta do descritor, não na pasta atual: no Linux o shutil.rmtree apaga com os.rmdir("dados", dir_fd=fd).
_EVENTOS = {"open": ((0, None),), "os.rename": ((0, 2), (1, 3)), "os.remove": ((0, 1),), "os.rmdir": ((0, 1),),
            "os.mkdir": ((0, 2),), "os.truncate": ((0, None),), "os.utime": ((0, 3),), "os.chmod": ((0, 2),),
            "os.link": ((1, 3),), "os.symlink": ((1, 2),), "shutil.copyfile": ((1, None),),
            "shutil.copytree": ((1, None),), "shutil.move": ((0, None), (1, None)), "shutil.rmtree": ((0, 1),),
            "sqlite3.connect": ((0, None),)}
_ESCRITA = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC


def _pasta_do_fd(fd):
    """Pasta aberta no descritor (Linux: /proc/self/fd), ou None se não dá para saber."""
    try:
        pasta = os.readlink(f"/proc/self/fd/{fd}")
    except (OSError, ValueError):
        return None
    return pasta if os.path.isabs(pasta) else None


def _absoluto(alvo, dir_fd):
    """O caminho gravado, absoluto: nome relativo com dir_fd vale na pasta do descritor. Sem saber a pasta do
    descritor, fica a pasta atual (como sem dir_fd), que é a do projeto quando os testes rodam dele."""
    if os.path.isabs(alvo) or not isinstance(dir_fd, int) or dir_fd < 0:
        return alvo
    pasta = _pasta_do_fd(dir_fd)
    return os.path.join(pasta, alvo) if pasta else alvo


def _caminho(valor):
    if valor is None or isinstance(valor, int):
        return None
    try:
        return os.fsdecode(os.fspath(valor))
    except TypeError:
        return None


def _caminho_sqlite(valor):
    """Banco aberto para gravar (None se só leitura: URI com mode=ro ou immutable=1, ou em memória)."""
    texto = _caminho(valor)
    if not texto or texto == ":memory:":
        return None
    if texto.startswith("file:"):
        texto, _, consulta = texto[5:].partition("?")
        opcoes = consulta.split("&")
        if "mode=ro" in opcoes or "immutable=1" in opcoes or "mode=memory" in opcoes:
            return None
        texto = texto.lstrip("/") if len(texto) > 3 and texto.lstrip("/")[1:2] == ":" else texto
    return texto


def _auditoria(evento, args):
    posicoes = _EVENTOS.get(evento)
    if posicoes is None or not _estado["ligada"]:
        return
    if evento == "open":
        flags = args[2] if len(args) > 2 else 0
        if not isinstance(flags, int) or not flags & _ESCRITA:
            return
    for i, i_fd in posicoes:
        if i >= len(args):
            continue
        alvo = _caminho_sqlite(args[i]) if evento == "sqlite3.connect" else _caminho(args[i])
        if not alvo:
            continue
        if i_fd is not None and i_fd < len(args):
            alvo = _absoluto(alvo, args[i_fd])
        alvo_n = _norm(alvo)
        if not any(_dentro(alvo_n, pasta) for pasta in _estado["pastas"]):
            continue
        if evento == "os.mkdir" and os.path.isdir(alvo):
            continue   # makedirs(..., exist_ok=True) numa pasta que já existe: não cria nada
        _estado["bloqueios"].append((_estado["teste"] or "(fora de um teste: coleta ou fixture de sessão)", evento, alvo))
        raise PermissionError(f"teste tentou gravar na pasta do projeto real ({evento}: {alvo}). "
                              "Use a cópia do teste (fixture projeto/base_pronta) ou tmp_path.")


def bloqueios():
    return list(_estado["bloqueios"])


@contextlib.contextmanager
def protegendo(pasta):
    """Para testar a própria guarda sem tocar no projeto real: `pasta` vira protegida dentro do bloco. Devolve a
    lista dos bloqueios do bloco, que saem da conta da sessão (não fazem o teste falhar)."""
    pasta_n = _norm(pasta)
    antes = len(_estado["bloqueios"])
    _estado["pastas"].append(pasta_n)
    vistos = []
    try:
        yield vistos
    finally:
        _estado["pastas"].remove(pasta_n)
        vistos.extend(_estado["bloqueios"][antes:])
        del _estado["bloqueios"][antes:]


# ── 1. Desvio dos caminhos de módulo ─────────────────────────────────────────────────────────────────────────────
_do_projeto_visto = weakref.WeakKeyDictionary()


def _do_projeto(modulo):
    """Módulo carregado de um arquivo da pasta do projeto real (fora de tests/). Guardado por módulo: roda a cada
    teste sobre todo o sys.modules."""
    try:
        return _do_projeto_visto[modulo]
    except (KeyError, TypeError):
        pass
    try:
        arquivo = vars(modulo).get("__file__")
    except TypeError:
        arquivo = None
    resposta = isinstance(arquivo, str) and _dentro(_norm(arquivo), _RAIZ_N) and not _dentro(_norm(arquivo), _TESTES_N)
    with contextlib.suppress(TypeError):
        _do_projeto_visto[modulo] = resposta
    return resposta


def _destino():
    if _desvio["destino"] is None:
        _desvio["destino"] = str(_desvio["fabrica"]())
    return _desvio["destino"]


def _trocar(valor):
    """O mesmo caminho dentro da pasta temporária (None se o valor não é caminho do dados/ real)."""
    if isinstance(valor, str):
        texto = valor
    elif isinstance(valor, pathlib.PurePath):
        texto = str(valor)
    else:
        return None
    if not no_dados_real(texto):
        return None
    relativo = os.path.relpath(os.path.abspath(texto), os.path.abspath(DADOS_REAIS))
    novo = _destino() if relativo == os.curdir else os.path.join(_destino(), relativo)
    return novo if isinstance(valor, str) else type(valor)(novo)


def desviar_modulo(modulo, mp):
    """Troca, com o monkeypatch `mp`, os caminhos do dados/ real nas variáveis do módulo e nos valores padrão das
    funções dele (ex.: def travar(caminho=TRAVA_PATH))."""
    trocados = []
    for nome, valor in list(vars(modulo).items()):
        if nome.startswith("__"):
            continue
        novo = _trocar(valor)
        if novo is not None:
            mp.setattr(modulo, nome, novo)
            trocados.append(nome)
        elif isinstance(valor, types.FunctionType) and getattr(valor, "__module__", None) == modulo.__name__:
            antes_p, antes_n = valor.__defaults__, valor.__kwdefaults__
            padroes = antes_p and tuple(_trocar(v) or v for v in antes_p)
            nomeados = antes_n and {k: _trocar(v) or v for k, v in antes_n.items()}
            if padroes != antes_p:
                mp.setattr(valor, "__defaults__", padroes)
            if nomeados != antes_n:
                mp.setattr(valor, "__kwdefaults__", nomeados)
            if padroes != antes_p or nomeados != antes_n:
                trocados.append(nome + "()")
    return trocados


def desviar_agora():
    """Desvia todo módulo do projeto já carregado (sys.modules e conftest.carregar) que este teste ainda não viu."""
    mp = _desvio["mp"]
    if mp is None:
        return
    for modulo in list(sys.modules.values()) + list(_carregados):
        if id(modulo) in _desvio["feitos"] or not isinstance(modulo, types.ModuleType) or not _do_projeto(modulo):
            continue
        _desvio["feitos"].add(id(modulo))
        desviar_modulo(modulo, mp)


def anotar_carregado(modulo):
    """Chamado pelo conftest.carregar: o módulo novo (e o que ele importou) já sai desviado neste teste."""
    if _do_projeto(modulo):
        _carregados.add(modulo)
    desviar_agora()


@contextlib.contextmanager
def desvio(mp, tmp_path_factory, teste):
    """Um teste: caminhos do dados/ real desviados para uma pasta temporária; gravação bloqueada faz o teste falhar."""
    _desvio.update(mp=mp, fabrica=lambda: tmp_path_factory.mktemp("dados_real_desviado"), destino=None, feitos=set())
    _estado["teste"] = teste
    antes = len(_estado["bloqueios"])
    try:
        desviar_agora()
        yield
    finally:
        _desvio.update(mp=None, fabrica=None, destino=None, feitos=set())
        _estado["teste"] = None
    novos = _estado["bloqueios"][antes:]
    if novos:
        pytest.fail("O teste tentou gravar na pasta do projeto real (recusado):\n" +
                    "\n".join(f"   {evento}: {alvo}" for _, evento, alvo in novos), pytrace=False)


# ── 3. Retrato do dados/ no começo e no fim da sessão ────────────────────────────────────────────────────────────
def retrato(pasta=DADOS_REAIS):
    """{caminho relativo: (tamanho, data em ns)} de cada arquivo; pastas com None. None se a pasta não existe."""
    if not os.path.isdir(pasta):
        return None
    itens, pilha = {}, [pasta]
    while pilha:
        atual = pilha.pop()
        try:
            with os.scandir(atual) as entradas:
                for e in entradas:
                    relativo = os.path.relpath(e.path, pasta)
                    try:
                        if e.is_dir(follow_symlinks=False):
                            itens[relativo + os.sep] = None
                            pilha.append(e.path)
                        else:
                            st = e.stat(follow_symlinks=False)
                            itens[relativo] = (st.st_size, st.st_mtime_ns)
                    except OSError:
                        continue
        except OSError:
            continue
    return itens


def comparar(antes, depois):
    """Lista de mudanças (tipo, caminho) entre dois retratos: pasta "criada"/"apagada", arquivo "novo"/"apagado"/
    "alterado" (tamanho ou data)."""
    if antes is None and depois is None:
        return []
    if depois is None:
        return [("apagada", "dados" + os.sep)]
    mudancas = [("criada", "")] if antes is None else []
    antes = antes or {}
    mudancas += [("novo", k) for k in sorted(set(depois) - set(antes))]
    mudancas += [("apagado", k) for k in sorted(set(antes) - set(depois))]
    mudancas += [("alterado", k) for k in sorted(set(antes) & set(depois)) if antes[k] != depois[k]]
    return [(tipo, os.path.join("dados", k)) for tipo, k in mudancas]


def _limpeza():
    spec = importlib.util.spec_from_file_location("limpar_uso_guarda", os.path.join(RAIZ, "scripts", "limpar_uso_de_teste.py"))
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def uso_de_teste(pasta=DADOS_REAIS):
    """Linhas de teste no uso_tokens.jsonl real (None se o arquivo não existe)."""
    try:
        return _limpeza().contar_de_teste(os.path.join(pasta, "uso_tokens.jsonl"))
    except Exception:   # a guarda não derruba a sessão por um arquivo ilegível
        return None


def painel_no_ar(porta=PORTA_DO_PAINEL):
    """O servidor de produção responde nesta máquina (ele e a vigia gravam no dados/ sozinhos)."""
    with contextlib.suppress(OSError), socket.create_connection(("127.0.0.1", porta), timeout=0.5):
        return True
    return False


def avaliar(antes, depois, no_ar, uso_antes, uso_depois, bloqueados):
    """(problemas, avisos) do fim da sessão. Puro, para o teste descrever a regra."""
    problemas, avisos = [], []
    if bloqueados:
        problemas.append("Gravações recusadas na pasta do projeto real:\n" + "\n".join(
            f"   {teste}: {evento} {alvo}" for teste, evento, alvo in bloqueados[:20]))
    if (uso_depois or 0) > (uso_antes or 0):
        problemas.append(f"dados/uso_tokens.jsonl ganhou {(uso_depois or 0) - (uso_antes or 0)} linha(s) de teste "
                         "(modelo fora dos reais) durante a sessão.")
    mudancas = comparar(antes, depois)
    if mudancas:
        lista = "\n".join(f"   {tipo}: {caminho}" for tipo, caminho in mudancas[:20])
        if len(mudancas) > 20:
            lista += f"\n   ... e mais {len(mudancas) - 20}"
        if antes is not None and no_ar:
            avisos.append("O dados/ real mudou durante os testes, com o painel no ar (ele grava sozinho). "
                          "Confira se algum destes é de teste:\n" + lista)
        else:
            problemas.append("Os testes gravaram no dados/ real do projeto (nomes, tamanhos ou datas mudaram):\n" + lista)
    return problemas, avisos


class AvisoDadosReais(UserWarning):
    pass


def ligar():
    """Liga a auditoria e tira o retrato inicial (uma vez por processo; o conftest chama ao ser importado)."""
    if _estado["ligada"]:
        return
    _estado["retrato"] = retrato()
    _estado["uso_de_teste"] = uso_de_teste()
    if not getattr(sys, "_guarda_dados_instalada", False):
        sys.addaudithook(_auditoria)   # não sai mais do processo: _estado["ligada"] liga e desliga
        sys._guarda_dados_instalada = True
    _estado["ligada"] = True


def conferir_sessao():
    """Fim da sessão: falha se algum teste gravou no dados/ real (o retrato pega também os subprocessos)."""
    problemas, avisos = avaliar(_estado["retrato"], retrato(), painel_no_ar(), _estado["uso_de_teste"],
                                uso_de_teste(), bloqueios())
    for aviso in avisos:
        warnings.warn(AvisoDadosReais(aviso), stacklevel=2)
    if problemas:
        pytest.fail("GUARDA DO dados/ REAL\n" + "\n".join(problemas), pytrace=False)
