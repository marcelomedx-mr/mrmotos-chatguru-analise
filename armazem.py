# -*- coding: utf-8 -*-
"""armazem.py — o banco próprio do Painel, `dados/painel.db` (spec 016, item 7, etapas 7a e 7b).

O que a equipe digita (vendas confirmadas, retomadas, retomados, metas, vendedores desligados, ajustes de leads e
o registro de auditoria) passa por aqui. Cada arquivo JSON vira uma "coleção" no banco, com uma linha por item
(a chave do dicionário: o chat_id, o mês, o vendedor); o registro de auditoria vira uma linha por evento.

A chave MRMOTOS_PAINEL_BANCO (ambiente ou registro do Windows, lida a cada uso) decide:

    (sem valor)  como sempre: só os arquivos JSON; o banco nem é aberto
    duplo        grava nos arquivos e no banco; lê dos arquivos (semana de conferência)
    banco        lê do banco; continua gravando também nos arquivos, então voltar a chave atrás não perde nada

Os arquivos JSON continuam sempre gravados nesta etapa: o backup, o sandbox e quem lê direto (chance_compra.py)
seguem funcionando. Se um arquivo mudou por fora (uma cópia restaurada, um script antigo), o banco é refeito a
partir dele na próxima leitura: o arquivo vence.

O banco fica ao lado dos arquivos (a pasta do JSON + painel.db): o sandbox (_dados_teste/) e os testes têm o seu.
Falha do banco nunca impede a gravação do arquivo: fica no log e na comparação diária (`comparar`), que só conta
(nunca mostra conteúdo).

Etapa 7b (o que a rodada produz: conversas processadas, análise completa, classificação da IA e transcrições) tem
a sua chave, MRMOTOS_PAINEL_RODADA, com os mesmos três valores, para ligar e voltar atrás sem mexer na 7a. Cada
script da rodada continua gravando o seu arquivo como sempre e depois chama `acertar_rodada`, que grava no banco só
as conversas que mudaram (uma linha por conversa, comparada pelo resumo SHA-256). `ler_rodada` lê do banco com a
chave em 'banco' (o arquivo vence se mudou por fora). A comparação da 7b (`comparar_rodada`) roda num processo à
parte (scripts/migrar_painel_banco.py --rodada), para os arquivos grandes não pesarem no servidor.

Etapa 7d: a exclusão a pedido e o prazo de guarda (scripts/lgpd_comum.py) tiram as conversas de todas as coleções
do banco numa transação só (`apagar_conversas`), antes de regravar os arquivos; os backups copiam o banco pela API
de backup do SQLite (`copiar_banco`).
"""

import hashlib
import json
import logging
import os
import sqlite3
import sys
import threading
from datetime import datetime

VAR_MODO = "MRMOTOS_PAINEL_BANCO"
ARQUIVO_BANCO = "painel.db"
ARQUIVO_COMPARACAO = "painel_banco_comparacao.json"
VERSAO_ESQUEMA = 1
# arquivo → coleção. Só estes passam pelo banco nesta etapa; qualquer outro caminho segue só como arquivo.
COLECOES = {
    "vendas.json": "vendas",
    "retomadas.json": "retomadas",
    "retomados.json": "retomados",
    "metas.json": "metas",
    "vendedores_inativos.json": "vendedores_inativos",
    "ajustes_leads.json": "ajustes",
}
REGISTROS = "registros_log.jsonl"

VAR_RODADA = "MRMOTOS_PAINEL_RODADA"
ARQUIVO_COMPARACAO_RODADA = "painel_rodada_comparacao.json"
# arquivo da rodada → (coleção, campo da lista). Com campo, o arquivo é {..., campo: [conversas com chat_id]} e cada
# conversa vira uma linha (chave = chat_id); sem campo, é um dicionário e cada chave vira uma linha.
RODADA = {
    "conversas_processadas.json": ("conversas", "conversas"),
    "analise_completa.json": ("analise", "conversas"),
    "classificacao_ia.json": ("classificacao", None),
    "transcricoes.json": ("transcricoes", None),
}

ESQUEMA = """
CREATE TABLE IF NOT EXISTS esquema (versao INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS itens (
    colecao TEXT NOT NULL,
    chave TEXT NOT NULL,
    valor TEXT NOT NULL,            -- o item em JSON, na forma canônica (chaves ordenadas)
    atualizado_em TEXT NOT NULL,
    PRIMARY KEY (colecao, chave)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS registros (
    id INTEGER PRIMARY KEY,
    linha TEXT NOT NULL,            -- a mesma linha gravada no registros_log.jsonl
    gravado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS colecoes (
    colecao TEXT PRIMARY KEY,
    assinatura TEXT,                -- tamanho e data do arquivo JSON quando o banco foi acertado com ele
    sincronizado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rodada (  -- etapa 7b: uma linha por conversa (ou por transcrição)
    id INTEGER PRIMARY KEY,
    colecao TEXT NOT NULL,
    chave TEXT NOT NULL,
    resumo TEXT NOT NULL,           -- SHA-256 do valor: a rodada compara por ele e grava só o que mudou
    valor TEXT NOT NULL,            -- o item em JSON, na ordem de campos do arquivo
    atualizado_em TEXT NOT NULL,
    UNIQUE (colecao, chave)
);
CREATE TABLE IF NOT EXISTS rodada_doc (
    colecao TEXT PRIMARY KEY,
    resto TEXT NOT NULL,            -- o arquivo sem a lista de conversas (meta, estatísticas); {} nos dicionários
    ordem TEXT NOT NULL,            -- as chaves na ordem do arquivo, para remontar igual
    assinatura TEXT,
    sincronizado_em TEXT NOT NULL
);
"""

log = logging.getLogger("armazem")
_trava = threading.Lock()   # dentro do processo; entre processos vale a transação do SQLite


# ── chave e caminhos ─────────────────────────────────────────────────────────

def _ler_chave(nome):
    valor = os.environ.get(nome)
    if valor is None and sys.platform == "win32" and os.environ.get("MRMOTOS_SEM_REGISTRO") != "1":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                valor = winreg.QueryValueEx(k, nome)[0]
        except OSError:
            valor = None
    valor = (valor or "").strip().lower()
    return valor if valor in ("duplo", "banco") else "json"


def modo():
    """Etapa 7a: 'json', 'duplo' ou 'banco'. setx grava no registro do usuário: lido a cada uso, sem reiniciar.
    Com MRMOTOS_SEM_REGISTRO=1 (os testes) só o ambiente vale."""
    return _ler_chave(VAR_MODO)


def modo_rodada():
    """Etapa 7b (MRMOTOS_PAINEL_RODADA), lida do mesmo jeito."""
    return _ler_chave(VAR_RODADA)


def colecao(caminho):
    return COLECOES.get(os.path.basename(caminho))


def caminho_banco(pasta_dados):
    return os.path.join(pasta_dados, ARQUIVO_BANCO)


def _agora():
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def _canonico(valor):
    return json.dumps(valor, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _assinatura(caminho):
    try:
        st = os.stat(caminho)
    except OSError:
        return None
    return f"{st.st_size}:{st.st_mtime_ns}"


# ── arquivos (como o servidor sempre fez) ────────────────────────────────────

def ler_arquivo(caminho, padrao):
    if os.path.exists(caminho):
        with open(caminho, "r", encoding="utf-8") as f:
            return json.load(f)
    return padrao


def gravar_arquivo(caminho, dados):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    tmp = caminho + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    os.replace(tmp, caminho)


# ── banco ────────────────────────────────────────────────────────────────────

def conectar(pasta_dados):
    os.makedirs(pasta_dados, exist_ok=True)
    conn = sqlite3.connect(caminho_banco(pasta_dados), timeout=10, isolation_level=None)
    conn.execute("PRAGMA busy_timeout = 10000")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA secure_delete = ON")   # conversa apagada (exclusão a pedido) não fica nas páginas livres
    conn.executescript(ESQUEMA)
    if conn.execute("SELECT count(*) FROM esquema").fetchone()[0] == 0:
        conn.execute("INSERT INTO esquema (versao) VALUES (?)", (VERSAO_ESQUEMA,))
    return conn


def _itens(conn, nome):
    return {chave: valor for chave, valor in
            conn.execute("SELECT chave, valor FROM itens WHERE colecao = ?", (nome,))}


def _acertar(conn, nome, dados, assinatura):
    """Deixa a coleção do banco igual a `dados` numa transação, gravando só o que mudou. Devolve quantas linhas mudaram."""
    novos = {str(k): _canonico(v) for k, v in dados.items()}
    agora = _agora()
    conn.execute("BEGIN IMMEDIATE")
    try:
        atuais = _itens(conn, nome)
        mudar = [(nome, k, v, agora) for k, v in novos.items() if atuais.get(k) != v]
        sair = [(nome, k) for k in atuais if k not in novos]
        conn.executemany("INSERT INTO itens (colecao, chave, valor, atualizado_em) VALUES (?, ?, ?, ?) "
                         "ON CONFLICT (colecao, chave) DO UPDATE SET valor = excluded.valor, "
                         "atualizado_em = excluded.atualizado_em", mudar)
        conn.executemany("DELETE FROM itens WHERE colecao = ? AND chave = ?", sair)
        conn.execute("INSERT INTO colecoes (colecao, assinatura, sincronizado_em) VALUES (?, ?, ?) "
                     "ON CONFLICT (colecao) DO UPDATE SET assinatura = excluded.assinatura, "
                     "sincronizado_em = excluded.sincronizado_em", (nome, assinatura, agora))
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return len(mudar) + len(sair)


def _assinatura_guardada(conn, nome):
    linha = conn.execute("SELECT assinatura FROM colecoes WHERE colecao = ?", (nome,)).fetchone()
    return linha[0] if linha else None


# ── o que o resto do Painel chama ────────────────────────────────────────────

def ler(caminho, padrao):
    """Como o carregar() do servidor. Com a chave em 'banco', lê do banco (refeito do arquivo se ele mudou por fora)."""
    nome = colecao(caminho)
    if not nome or modo() != "banco":
        return ler_arquivo(caminho, padrao)
    pasta = os.path.dirname(caminho)
    try:
        with _trava:
            conn = conectar(pasta)
            try:
                if _assinatura_guardada(conn, nome) != _assinatura(caminho):
                    dados = ler_arquivo(caminho, None)
                    if isinstance(dados, dict):
                        n = _acertar(conn, nome, dados, _assinatura(caminho))
                        if n:
                            log.warning("armazém: %s mudou por fora; banco refeito a partir do arquivo (%d linha(s))", nome, n)
                    elif dados is None:
                        return padrao
                itens = _itens(conn, nome)
            finally:
                conn.close()
    except (sqlite3.Error, OSError, ValueError) as erro:
        log.warning("armazém: leitura de %s pelo banco falhou (%s); usando o arquivo", nome, type(erro).__name__)
        return ler_arquivo(caminho, padrao)
    return {k: json.loads(v) for k, v in itens.items()} if itens or os.path.exists(caminho) else padrao


def gravar(caminho, dados, forcar=False):
    """Como o salvar() do servidor: grava o arquivo sempre; com a chave em 'duplo' ou 'banco', acerta o banco também.
    `forcar` (exclusão a pedido e prazo de guarda): acerta o banco que já existe mesmo com a chave desligada, para
    nada apagado do arquivo ficar no banco."""
    gravar_arquivo(caminho, dados)
    nome = colecao(caminho)
    if not nome or (modo() == "json" and not (forcar and os.path.exists(caminho_banco(os.path.dirname(caminho))))):
        return
    if not isinstance(dados, dict):
        log.warning("armazém: %s não é um dicionário; fica só no arquivo", nome)
        return
    try:
        with _trava:
            conn = conectar(os.path.dirname(caminho))
            try:
                _acertar(conn, nome, dados, _assinatura(caminho))
            finally:
                conn.close()
    except (sqlite3.Error, OSError) as erro:
        log.warning("armazém: gravação de %s no banco falhou (%s); o arquivo foi gravado", nome, type(erro).__name__)


def _importar_registros(conn, caminho):
    """Primeira vez com o banco ligado: o registro inteiro vai para o banco."""
    linhas = _linhas_registro(caminho)
    agora = _agora()
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("DELETE FROM registros")
        conn.executemany("INSERT INTO registros (linha, gravado_em) VALUES (?, ?)", [(l, agora) for l in linhas])
        conn.execute("INSERT INTO colecoes (colecao, assinatura, sincronizado_em) VALUES ('registros', NULL, ?) "
                     "ON CONFLICT (colecao) DO UPDATE SET sincronizado_em = excluded.sincronizado_em", (agora,))
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise


def registrar(caminho, evento):
    """Uma linha no registro de auditoria (registros_log.jsonl) e, com o banco ligado, a mesma linha no banco."""
    linha = json.dumps(evento, ensure_ascii=False)
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "a", encoding="utf-8") as f:
        f.write(linha + "\n")
    if modo() == "json":
        return
    try:
        with _trava:
            conn = conectar(os.path.dirname(caminho))
            try:
                if conn.execute("SELECT 1 FROM colecoes WHERE colecao = 'registros'").fetchone():
                    conn.execute("INSERT INTO registros (linha, gravado_em) VALUES (?, ?)", (linha, _agora()))
                else:
                    _importar_registros(conn, caminho)   # o arquivo já tem a linha nova
            finally:
                conn.close()
    except (sqlite3.Error, OSError) as erro:
        log.warning("armazém: registro de auditoria no banco falhou (%s); o arquivo foi gravado", type(erro).__name__)


def _linhas_registro(caminho):
    try:
        with open(caminho, encoding="utf-8", errors="replace") as f:
            return [l.rstrip("\n") for l in f if l.strip()]
    except OSError:
        return []


# ── conferência (semana de comparação) ───────────────────────────────────────

def importar(pasta_dados):
    """Leva todos os arquivos da etapa 7a para o banco (só o que mudou). Devolve as contagens por coleção."""
    conn = conectar(pasta_dados)
    try:
        contagens = {}
        for arquivo, nome in COLECOES.items():
            caminho = os.path.join(pasta_dados, arquivo)
            dados = ler_arquivo(caminho, None)
            if isinstance(dados, dict):
                with _trava:
                    _acertar(conn, nome, dados, _assinatura(caminho))
                contagens[nome] = len(dados)
        with _trava:
            _importar_registros(conn, os.path.join(pasta_dados, REGISTROS))
        contagens["registros"] = conn.execute("SELECT count(*) FROM registros").fetchone()[0]
        return contagens
    finally:
        conn.close()


def comparar(pasta_dados):
    """Banco × arquivos, só com contagens: por coleção, quantos itens de cada lado e quantos diferem."""
    resultado = {"em": _agora(), "modo": modo(), "colecoes": {}, "diferencas": 0}
    if not os.path.exists(caminho_banco(pasta_dados)):
        resultado.update(diferencas=None, aviso="banco ainda não criado")
        return resultado
    conn = conectar(pasta_dados)
    try:
        for arquivo, nome in COLECOES.items():
            dados = ler_arquivo(os.path.join(pasta_dados, arquivo), {})
            arquivo_itens = {str(k): _canonico(v) for k, v in dados.items()} if isinstance(dados, dict) else {}
            banco_itens = _itens(conn, nome)
            diferem = sum(1 for k in arquivo_itens.keys() | banco_itens.keys() if arquivo_itens.get(k) != banco_itens.get(k))
            resultado["colecoes"][nome] = {"arquivo": len(arquivo_itens), "banco": len(banco_itens), "diferem": diferem}
            resultado["diferencas"] += diferem
        linhas = _linhas_registro(os.path.join(pasta_dados, REGISTROS))
        no_banco = [l for (l,) in conn.execute("SELECT linha FROM registros ORDER BY id")]
        resumo = lambda ls: hashlib.sha256("\n".join(ls).encode("utf-8")).hexdigest()
        diferem = 0 if resumo(linhas) == resumo(no_banco) else max(1, abs(len(linhas) - len(no_banco)))
        resultado["colecoes"]["registros"] = {"arquivo": len(linhas), "banco": len(no_banco), "diferem": diferem}
        resultado["diferencas"] += diferem
    finally:
        conn.close()
    return resultado


def comparar_e_gravar(pasta_dados):
    """A comparação do dia, gravada em dados/painel_banco_comparacao.json (só números) para a tela de Saúde."""
    try:
        resultado = comparar(pasta_dados)
    except (sqlite3.Error, OSError, ValueError) as erro:
        resultado = {"em": _agora(), "modo": modo(), "colecoes": {}, "diferencas": None,
                     "erro": f"não consegui comparar ({type(erro).__name__})"}
    gravar_arquivo(os.path.join(pasta_dados, ARQUIVO_COMPARACAO), resultado)
    return resultado


# ── etapa 7b: o que a rodada produz ──────────────────────────────────────────

def rodada(caminho):
    """(coleção, campo da lista) do arquivo da rodada, ou None."""
    return RODADA.get(os.path.basename(caminho))


def _texto(valor):
    return json.dumps(valor, ensure_ascii=False, separators=(",", ":"))


def _resumo(texto):
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _decompor(campo, dados):
    """Arquivo → ({chave: texto}, resto, ordem). Conversa repetida ou sem chat_id ganha uma chave própria
    (chat_id#2, #posição) para nada se perder."""
    if not isinstance(dados, dict):
        raise ValueError("o arquivo da rodada não é um objeto JSON")
    if campo is None:
        itens = {str(k): _texto(v) for k, v in dados.items()}
        return itens, "{}", list(itens)
    lista = dados.get(campo)
    if not isinstance(lista, list):
        raise ValueError("o arquivo da rodada não tem a lista de conversas")
    itens, ordem = {}, []
    for i, item in enumerate(lista):
        base = str(item["chat_id"]) if isinstance(item, dict) and item.get("chat_id") else f"#{i}"
        chave, n = base, 1
        while chave in itens:
            n += 1
            chave = f"{base}#{n}"
        itens[chave] = _texto(item)
        ordem.append(chave)
    resto = {k: v for k, v in dados.items() if k != campo}
    return itens, _texto(resto), ordem


def _montar(campo, itens, resto, ordem):
    if campo is None:
        return {k: json.loads(itens[k]) for k in ordem if k in itens}
    dados = json.loads(resto)
    dados[campo] = [json.loads(itens[k]) for k in ordem if k in itens]
    return dados


def _acertar_rodada(conn, nome, itens, resto, ordem, assinatura):
    """Deixa a coleção da rodada igual ao arquivo numa transação, gravando só as linhas cujo resumo mudou."""
    agora = _agora()
    novos = {k: (_resumo(v), v) for k, v in itens.items()}
    conn.execute("BEGIN IMMEDIATE")
    try:
        atuais = dict(conn.execute("SELECT chave, resumo FROM rodada WHERE colecao = ?", (nome,)))
        mudar = [(nome, k, r, v, agora) for k, (r, v) in novos.items() if atuais.get(k) != r]
        sair = [(nome, k) for k in atuais if k not in novos]
        conn.executemany("INSERT INTO rodada (colecao, chave, resumo, valor, atualizado_em) VALUES (?, ?, ?, ?, ?) "
                         "ON CONFLICT (colecao, chave) DO UPDATE SET resumo = excluded.resumo, valor = excluded.valor, "
                         "atualizado_em = excluded.atualizado_em", mudar)
        conn.executemany("DELETE FROM rodada WHERE colecao = ? AND chave = ?", sair)
        conn.execute("INSERT INTO rodada_doc (colecao, resto, ordem, assinatura, sincronizado_em) VALUES (?, ?, ?, ?, ?) "
                     "ON CONFLICT (colecao) DO UPDATE SET resto = excluded.resto, ordem = excluded.ordem, "
                     "assinatura = excluded.assinatura, sincronizado_em = excluded.sincronizado_em",
                     (nome, resto, _texto(ordem), assinatura, agora))
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return len(mudar) + len(sair)


def acertar_rodada(caminho, dados, forcar=False):
    """Chamado pelo script da rodada logo depois de gravar o seu arquivo: com MRMOTOS_PAINEL_RODADA em 'duplo' ou
    'banco', leva ao banco só o que mudou. `forcar` (exclusão a pedido e prazo de guarda): acerta o banco que já
    existe mesmo com a chave desligada. Nunca levanta erro (o arquivo já foi gravado). Devolve quantas linhas
    mudaram, ou None quando não gravou no banco."""
    qual = rodada(caminho)
    banco_existe = os.path.exists(caminho_banco(os.path.dirname(caminho) or "."))
    if not qual or (modo_rodada() == "json" and not (forcar and banco_existe)):
        return None
    nome, campo = qual
    try:
        itens, resto, ordem = _decompor(campo, dados)
        with _trava:
            conn = conectar(os.path.dirname(caminho) or ".")
            try:
                return _acertar_rodada(conn, nome, itens, resto, ordem, _assinatura(caminho))
            finally:
                conn.close()
    except (sqlite3.Error, OSError, ValueError, TypeError) as erro:
        log.warning("armazém: rodada %s no banco falhou (%s); o arquivo foi gravado", nome, type(erro).__name__)
        return None


def _rodada_do_banco(conn, nome, campo):
    doc = conn.execute("SELECT resto, ordem FROM rodada_doc WHERE colecao = ?", (nome,)).fetchone()
    if not doc:
        return None
    itens = dict(conn.execute("SELECT chave, valor FROM rodada WHERE colecao = ?", (nome,)))
    return _montar(campo, itens, doc[0], json.loads(doc[1]))


def ler_rodada(caminho, padrao):
    """Leitura de um arquivo da rodada. Com MRMOTOS_PAINEL_RODADA em 'banco', remonta do banco (refeito a partir do
    arquivo se ele mudou por fora); em qualquer falha, o arquivo."""
    qual = rodada(caminho)
    if not qual or modo_rodada() != "banco":
        return ler_arquivo(caminho, padrao)
    nome, campo = qual
    try:
        with _trava:
            conn = conectar(os.path.dirname(caminho) or ".")
            try:
                guardada = conn.execute("SELECT assinatura FROM rodada_doc WHERE colecao = ?", (nome,)).fetchone()
                if not guardada or guardada[0] != _assinatura(caminho):
                    dados = ler_arquivo(caminho, None)
                    if dados is None:
                        return padrao
                    n = _acertar_rodada(conn, nome, *_decompor(campo, dados), _assinatura(caminho))
                    if n and guardada:
                        log.warning("armazém: %s mudou por fora; banco refeito a partir do arquivo (%d linha(s))", nome, n)
                    return dados
                dados = _rodada_do_banco(conn, nome, campo)
            finally:
                conn.close()
    except (sqlite3.Error, OSError, ValueError, TypeError) as erro:
        log.warning("armazém: leitura de %s pelo banco falhou (%s); usando o arquivo", nome, type(erro).__name__)
        return ler_arquivo(caminho, padrao)
    return padrao if dados is None else dados


def importar_rodada(pasta_dados):
    """Leva os arquivos da rodada para o banco (só o que mudou). Devolve quantos itens cada coleção tem."""
    contagens = {}
    conn = conectar(pasta_dados)
    try:
        for arquivo, (nome, campo) in RODADA.items():
            caminho = os.path.join(pasta_dados, arquivo)
            dados = ler_arquivo(caminho, None)
            if dados is None:
                continue
            itens, resto, ordem = _decompor(campo, dados)
            del dados
            with _trava:
                _acertar_rodada(conn, nome, itens, resto, ordem, _assinatura(caminho))
            contagens[nome] = len(itens)
    finally:
        conn.close()
    return contagens


def comparar_rodada(pasta_dados):
    """Banco × arquivos da rodada, só com contagens (pelo resumo de cada linha; o valor nem sai do banco)."""
    resultado = {"em": _agora(), "modo": modo_rodada(), "colecoes": {}, "diferencas": 0}
    if not os.path.exists(caminho_banco(pasta_dados)):
        resultado.update(diferencas=None, aviso="banco ainda não criado")
        return resultado
    conn = conectar(pasta_dados)
    try:
        for arquivo, (nome, campo) in RODADA.items():
            dados = ler_arquivo(os.path.join(pasta_dados, arquivo), None)
            itens, resto, ordem = ({}, None, []) if dados is None else _decompor(campo, dados)
            del dados
            arquivo_r = {k: _resumo(v) for k, v in itens.items()}
            banco_r = dict(conn.execute("SELECT chave, resumo FROM rodada WHERE colecao = ?", (nome,)))
            doc = conn.execute("SELECT resto, ordem FROM rodada_doc WHERE colecao = ?", (nome,)).fetchone()
            diferem = sum(1 for k in arquivo_r.keys() | banco_r.keys() if arquivo_r.get(k) != banco_r.get(k))
            if resto is not None and (not doc or doc[0] != resto or json.loads(doc[1]) != ordem):
                diferem += 1   # o resto do arquivo (meta, estatísticas) ou a ordem das conversas
            resultado["colecoes"][nome] = {"arquivo": len(arquivo_r), "banco": len(banco_r), "diferem": diferem}
            resultado["diferencas"] += diferem
    finally:
        conn.close()
    return resultado


# ── etapa 7d: exclusão a pedido e prazo de guarda ────────────────────────────

# Coleções com uma linha por conversa (chave = chat_id). Vendas e auditoria não entram: guardar venda é obrigação
# legal, e o prazo delas é do dono (lgpd_comum.SO_CONTAR).
POR_CONVERSA_7A = ("retomadas", "retomados", "ajustes")
POR_CONVERSA_7B = ("conversas", "analise", "classificacao")


def apagar_conversas(pasta_dados, chats, transcricoes=()):
    """Tira do banco, numa transação só, tudo das conversas `chats` (7a: retomadas, retomados e ajustes; 7b:
    conversas processadas, análise e classificação, também as cópias repetidas chat_id#2) e as `transcricoes` pelo
    nome do áudio. Ou sai tudo ou nada: uma queda no meio deixa o banco como estava. Depois esvazia o WAL, para a
    conversa apagada não ficar nele (secure_delete só limpa o arquivo principal).
    Sem banco, não faz nada (nunca cria um). Erro do SQLite sobe: quem chama não mexe nos arquivos.
    Devolve quantas linhas saíram."""
    if not os.path.exists(caminho_banco(pasta_dados)):
        return 0
    chats = sorted({str(c) for c in chats if c})
    transcricoes = sorted({str(t) for t in transcricoes if t})
    if not chats and not transcricoes:
        return 0
    with _trava:
        conn = conectar(pasta_dados)
        try:
            antes = conn.total_changes
            conn.execute("BEGIN IMMEDIATE")
            try:
                for cid in chats:
                    conn.execute(f"DELETE FROM itens WHERE chave = ? AND colecao IN ({','.join('?' * len(POR_CONVERSA_7A))})",
                                 (cid, *POR_CONVERSA_7A))
                    # chat_id repetido na lista vira chat_id#2 (_decompor); substr evita os curingas do LIKE
                    conn.execute(f"DELETE FROM rodada WHERE colecao IN ({','.join('?' * len(POR_CONVERSA_7B))}) "
                                 "AND (chave = ? OR substr(chave, 1, ?) = ?)",
                                 (*POR_CONVERSA_7B, cid, len(cid) + 1, cid + "#"))
                conn.executemany("DELETE FROM rodada WHERE colecao = 'transcricoes' AND chave = ?",
                                 [(t,) for t in transcricoes])
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            saiu = conn.total_changes - antes
            try:
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            except sqlite3.Error as erro:   # um leitor segurando o WAL: o próximo checkpoint limpa
                log.warning("armazém: checkpoint depois da exclusão não terminou (%s)", type(erro).__name__)
            return saiu
        finally:
            conn.close()


def copiar_banco(pasta_dados, destino):
    """Cópia consistente do painel.db pela API de backup do SQLite (o arquivo copiado direto, com o WAL aberto,
    pode sair pela metade). Confere a cópia com integrity_check. Devolve as contagens por tabela, ou None sem banco."""
    origem_caminho = caminho_banco(pasta_dados)
    if not os.path.exists(origem_caminho):
        return None
    os.makedirs(os.path.dirname(os.path.abspath(destino)), exist_ok=True)
    if os.path.exists(destino):
        os.remove(destino)
    from pathlib import Path
    origem = sqlite3.connect(f"{Path(origem_caminho).resolve().as_uri()}?mode=ro", uri=True, timeout=30)
    copia = sqlite3.connect(destino)
    try:
        origem.backup(copia)
        if copia.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise sqlite3.DatabaseError("a cópia do painel.db não passou no integrity_check")
        copia.execute("PRAGMA journal_mode = DELETE")   # cópia num arquivo só, sem -wal ao lado
        tabelas = [t for (t,) in copia.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        return {t: copia.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0] for t in tabelas}
    finally:
        copia.close()
        origem.close()


def comparar_rodada_e_gravar(pasta_dados):
    """A comparação da 7b, gravada em dados/painel_rodada_comparacao.json (só números) para a tela de Saúde."""
    try:
        resultado = comparar_rodada(pasta_dados)
    except (sqlite3.Error, OSError, ValueError) as erro:
        resultado = {"em": _agora(), "modo": modo_rodada(), "colecoes": {}, "diferencas": None,
                     "erro": f"não consegui comparar ({type(erro).__name__})"}
    gravar_arquivo(os.path.join(pasta_dados, ARQUIVO_COMPARACAO_RODADA), resultado)
    return resultado
