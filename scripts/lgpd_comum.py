# -*- coding: utf-8 -*-
"""lgpd_comum.py — peças comuns do prazo de guarda (retencao.py) e da exclusão a pedido do titular
(excluir_titular.py). Auditoria de segurança 015 (T-04, T-05, P-06), 01/11/2026.

Onde o Painel guarda conversa de cliente, e o que cada script faz com ela:
    raw/*.csv, raw/rejeitados/*.csv,             linhas do contato saem do CSV (formato, separador e data do
    csv_processados/**/*.csv                     arquivo mantidos); CSV que fica sem linhas é apagado
    dados/audios/<chave>                         áudios das linhas removidas (chave = a do 00_audios.py)
    dados/transcricoes.json                      transcrições desses áudios
    dados/classificacao_ia.json, retomadas.json, entradas do chat_id
      retomados.json, ajustes_leads.json
    dados/revisao_classificacao.json             vereditos do chat_id (dentro de "itens"; desde 2026-11-08)
    dados/conversas_processadas.json,            conversa sai (o 01 e o 03 refazem de qualquer jeito)
      analise_completa.json
    dados/painel.db                              sai junto com o arquivo (armazem.py, etapas 7a e 7b)
    dados/ingestao_csv.json.gz                   cache descartável: apagado, o 01 refaz do zero
    dados/vendas.json, registros_log.jsonl       NÃO mexe: venda e auditoria (obrigação legal/contrato);
                                                 só conta, para o dono decidir
    dashboard/data.js, mensagens.js              NÃO mexe (produção ao vivo): saem na próxima atualização

Nada aqui imprime telefone, nome, texto ou chat_id: só contagens. O registro usa a impressão do telefone (HMAC
com dados/chave_telefones.bin, a mesma regra do DADOS.md) e a impressão do chat_id.
"""

import csv
import gzip
import hashlib
import hmac
import importlib.util
import io
import json
import os
import re
import sys
from collections import defaultdict
from datetime import datetime

CODIGO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # pasta do projeto (código)
sys.path.insert(0, CODIGO)
import vendas_rm  # noqa: E402  (normalizar_telefone e impressao: a regra única do DADOS.md)
import armazem  # noqa: E402  (retomadas, retomados e ajustes também no dados/painel.db, spec 016 etapa 7a)

ARQUIVOS_POR_CHAT = ('classificacao_ia.json', 'retomadas.json', 'retomados.json', 'ajustes_leads.json')
# revisão da classificação (revisao_classificacao.py, 07/11): {versao, itens: {chat_id: veredito com motivo}}
REVISAO = 'revisao_classificacao.json'
SO_CONTAR = ('vendas.json',)
NOME_SEGURO = re.compile(r'^[A-Za-z0-9_][A-Za-z0-9._-]{0,200}$')


def variavel(nome):
    """Variável do ambiente ou do registro do usuário (setx), como o atualizar.py. MRMOTOS_SEM_REGISTRO=1 (testes)
    ignora o registro."""
    if os.environ.get(nome) is not None:
        return os.environ[nome]
    if sys.platform == 'win32' and os.environ.get('MRMOTOS_SEM_REGISTRO') != '1':
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment') as k:
                return str(winreg.QueryValueEx(k, nome)[0])
        except OSError:
            pass
    return None


def travar(base):
    """A mesma trava do atualizar.py (dados/.atualizando.lock): nada de reescrever CSV no meio de uma rodada."""
    caminho = os.path.join(base, 'dados', '.atualizando.lock')
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    f = open(caminho, 'a+')
    try:
        if sys.platform == 'win32':
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except OSError:
        f.close()
        return None


# ---------------------------------------------------------------- chaves

def chave_bytes(base):
    """Lê a chave das impressões. Nunca cria uma nova (uma chave nova não reconheceria as impressões antigas)."""
    caminho = os.path.join(base, 'dados', 'chave_telefones.bin')
    try:
        with open(caminho, 'rb') as f:
            dados = f.read()
    except OSError:
        return None
    return dados if len(dados) >= 32 else None


def normalizar(telefone):
    return vendas_rm.normalizar_telefone(telefone)


def impressao_telefone(telefone, chave):
    return vendas_rm.impressao(telefone, chave)


def impressao_chat(chat_id, chave):
    return hmac.new(chave, b'chat:' + str(chat_id).encode('utf-8'), hashlib.sha256).hexdigest()[:24]


def _carregar_chave_audio():
    """A chave do áudio vem do próprio 00_audios.py: se a regra do nome mudar lá, muda aqui junto."""
    try:
        spec = importlib.util.spec_from_file_location('audios_lgpd', os.path.join(CODIGO, 'scripts', '00_audios.py'))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m.chave_audio
    except Exception:  # noqa: BLE001 — sem o módulo, a regra de 29/10 (nome no link ou ig_<asset_id>)
        def chave_audio(link):
            nome = (link or '').split('?')[0].rsplit('/', 1)[-1]
            if nome:
                return nome
            achou = re.search(r'[?&]asset_id=(\d+)', link or '')
            return f'ig_{achou.group(1)}' if achou else ''
        return chave_audio


chave_audio = _carregar_chave_audio()


def nome_seguro(nome):
    return bool(nome) and NOME_SEGURO.match(nome) is not None and '..' not in nome


# ---------------------------------------------------------------- CSV

def arquivos_csv(base):
    """CSVs com conversa: raw/ e raw/rejeitados/ (só o nível de cada um) e csv_processados/ inteiro.
    Sem seguir link ou junction."""
    achados = []
    for pasta, recursivo in ((os.path.join(base, 'raw'), False), (os.path.join(base, 'raw', 'rejeitados'), False),
                             (os.path.join(base, 'csv_processados'), True)):
        if not os.path.isdir(pasta) or os.path.islink(pasta):
            continue
        for raiz, subpastas, nomes in os.walk(pasta):
            subpastas[:] = sorted(s for s in subpastas if recursivo and not os.path.islink(os.path.join(raiz, s)))
            for n in sorted(nomes):
                p = os.path.join(raiz, n)
                if n.lower().endswith('.csv') and os.path.isfile(p) and not os.path.islink(p):
                    achados.append(p)
    return achados


def ler_csv(caminho):
    """(info do formato, campos, linhas). Mesma tolerância do 01: UTF-8 (com ou sem BOM) ou Windows-1252;
    separador , ; ou tab."""
    with open(caminho, 'rb') as f:
        bruto = f.read()
    try:
        texto = bruto.decode('utf-8')
        encoding = 'utf-8'
    except UnicodeDecodeError:
        texto = bruto.decode('cp1252', errors='replace')
        encoding = 'cp1252'
    bom = texto.startswith('﻿')
    texto = texto.lstrip('﻿')
    primeira = texto.splitlines()[0] if texto else ''
    delim = max([',', ';', '\t'], key=primeira.count)
    leitor = csv.DictReader(io.StringIO(texto, newline=''), delimiter=delim)
    linhas = list(leitor)
    info = {'encoding': encoding, 'bom': bom, 'delim': delim, 'fim': '\r\n' if b'\r\n' in bruto[:65536] else '\n'}
    return info, list(leitor.fieldnames or []), linhas


def gravar_csv(caminho, info, campos, linhas):
    """Regrava no mesmo formato e devolve a data original ao arquivo (o 01 ordena o histórico pela data).
    Sem linhas: apaga o arquivo."""
    if not linhas:
        os.remove(caminho)
        return
    estado = os.stat(caminho)
    saida = io.StringIO(newline='')
    w = csv.DictWriter(saida, fieldnames=campos, delimiter=info['delim'], lineterminator=info['fim'],
                       extrasaction='ignore')
    w.writeheader()
    w.writerows(linhas)
    texto = ('﻿' if info['bom'] else '') + saida.getvalue()
    tmp = caminho + '.lgpd.tmp'
    with open(tmp, 'wb') as f:
        f.write(texto.encode(info['encoding'], errors='replace'))
    os.replace(tmp, caminho)
    os.utime(caminho, ns=(estado.st_atime_ns, estado.st_mtime_ns))


def ler_todos(base):
    """[(caminho, info, campos, linhas)] dos CSVs com as colunas do ChatGuru; os outros ficam de fora."""
    todos = []
    for caminho in arquivos_csv(base):
        info, campos, linhas = ler_csv(caminho)
        if 'Chat_ID' in campos or 'Nº do Chat' in campos:
            todos.append((caminho, info, campos, linhas))
    return todos


def chats_e_numeros(todos, chats, numeros):
    """Fecha o alvo: conversas com o número pedido e números das conversas pedidas (uma pessoa com dois chats,
    ou o mesmo número no formato antigo do WhatsApp, sem o 9)."""
    chats, numeros = set(chats), set(numeros)
    for _ in range(2):
        for _, _, _, linhas in todos:
            for l in linhas:
                cid = (l.get('Chat_ID') or '').strip()
                num = normalizar(l.get('Nº do Chat'))
                if num and num in numeros and cid:
                    chats.add(cid)
                if cid in chats and num:
                    numeros.add(num)
    return chats, numeros


# ---------------------------------------------------------------- JSON

def _ler_json(caminho):
    try:
        with open(caminho, encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return None


def _gravar_json(caminho, dados):
    tmp = caminho + '.lgpd.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    os.replace(tmp, caminho)
    # arquivo da rodada (spec 016, etapa 7b): a conversa sai do dados/painel.db junto, mesmo com a chave desligada
    armazem.acertar_rodada(caminho, dados, forcar=True)


def ids_conhecidos(base):
    """Todos os chat_id que aparecem nos arquivos por conversa (para reaplicar um pedido mesmo sem CSV)."""
    dados = os.path.join(base, 'dados')
    ids = set()
    for nome in ARQUIVOS_POR_CHAT:
        d = _ler_json(os.path.join(dados, nome))
        if isinstance(d, dict):
            ids.update(d)
    rev = _ler_json(os.path.join(dados, REVISAO))
    if isinstance(rev, dict) and isinstance(rev.get('itens'), dict):
        ids.update(rev['itens'])
    procs = _ler_json(os.path.join(dados, 'conversas_processadas.json'))
    if isinstance(procs, dict):
        ids.update(c.get('chat_id') for c in procs.get('conversas', []) if isinstance(c, dict) and c.get('chat_id'))
    return ids


# ---------------------------------------------------------------- aplicar

def aplicar(base, chats, numeros, executar, pular=(), orfaos_antes_de=None):
    """Remove (ou só conta, sem `executar`) tudo das conversas `chats` / números `numeros` (normalizados).
    `pular`: CSVs que não são regravados (caixa de entrada recém-chegada). `orfaos_antes_de` (datetime): também
    apaga áudios sem nenhuma linha que os cite e mais velhos que essa data (prazo de guarda).
    Ordem (etapa 7d da spec 016): primeiro conta tudo; depois tira as conversas do dados/painel.db numa transação
    só (armazem.apagar_conversas); só então regrava os arquivos. Se o banco recusar (sqlite3.Error), nenhum arquivo
    foi tocado. Uma queda no meio dos arquivos é completada pela próxima execução (o pedido fica registrado antes
    como 'iniciado': veja pendentes). Devolve as contagens (só números)."""
    chats, numeros = set(chats), set(numeros)
    c = defaultdict(int)
    removidas, citadas, achados = set(), set(), set()
    regravar = []   # (caminho, info, campos, linhas que ficam): só depois do banco
    pular = {os.path.normcase(os.path.abspath(p)) for p in pular}
    for caminho, info, campos, linhas in ler_todos(base):
        ficam, saem = [], []
        for l in linhas:
            alvo = (l.get('Chat_ID') or '').strip() in chats or (numeros and normalizar(l.get('Nº do Chat')) in numeros)
            if alvo and os.path.normcase(os.path.abspath(caminho)) not in pular:
                saem.append(l)
            else:
                ficam.append(l)
        for l in ficam:
            if (l.get('Tipo') or '').strip() == 'audio' and l.get('Link'):
                citadas.add(chave_audio(l['Link'].strip()))
        if not saem:
            continue
        c['linhas_csv'] += len(saem)
        c['csv_apagados' if not ficam else 'csv_alterados'] += 1
        for l in saem:
            achados.add((l.get('Chat_ID') or '').strip() or ('numero', normalizar(l.get('Nº do Chat'))))
            if (l.get('Tipo') or '').strip() == 'audio' and l.get('Link'):
                removidas.add(chave_audio(l['Link'].strip()))
        regravar.append((caminho, info, campos, ficam))

    dados = os.path.join(base, 'dados')
    pasta_audios = os.path.join(dados, 'audios')
    apagar_audios = {k for k in removidas - citadas if nome_seguro(k)}
    if orfaos_antes_de is not None and os.path.isdir(pasta_audios) and not os.path.islink(pasta_audios):
        limite = orfaos_antes_de.timestamp()
        for nome in os.listdir(pasta_audios):
            p = os.path.join(pasta_audios, nome)
            if nome not in citadas and nome_seguro(nome) and os.path.isfile(p) and os.path.getmtime(p) < limite:
                apagar_audios.add(nome)
    if executar:
        # o banco primeiro, numa transação só: se ele recusar, nada dos arquivos foi tocado
        saiu = armazem.apagar_conversas(dados, chats, (removidas - citadas) | apagar_audios)
        if saiu:
            c['linhas_banco'] = saiu
        for caminho, info, campos, ficam in regravar:
            gravar_csv(caminho, info, campos, ficam)
    for nome in sorted(apagar_audios):
        p = os.path.join(pasta_audios, nome)
        if os.path.isfile(p) and not os.path.islink(p) and \
                os.path.normcase(os.path.dirname(os.path.abspath(p))) == os.path.normcase(os.path.abspath(pasta_audios)):
            c['audios'] += 1
            if executar:
                os.remove(p)

    trans_path = os.path.join(dados, 'transcricoes.json')
    trans = _ler_json(trans_path)
    if isinstance(trans, dict):
        sair = [k for k in trans if k in removidas - citadas or k in apagar_audios]
        c['transcricoes'] = len(sair)
        if executar and sair:
            _gravar_json(trans_path, {k: v for k, v in trans.items() if k not in sair})

    for nome in ARQUIVOS_POR_CHAT:
        p = os.path.join(dados, nome)
        d = _ler_json(p)
        if isinstance(d, dict):
            sair = [k for k in d if k in chats]
            achados.update(sair)
            if sair:
                c[nome] = len(sair)
                if executar:
                    # pelo armazém: com o banco ligado, a conversa sai do banco na mesma hora que sai do arquivo
                    # (com forcar, também quando a chave foi desligada depois de o banco guardar a conversa)
                    if armazem.colecao(p):
                        armazem.gravar(p, {k: v for k, v in d.items() if k not in chats}, forcar=True)
                    else:
                        _gravar_json(p, {k: v for k, v in d.items() if k not in chats})

    p = os.path.join(dados, REVISAO)
    rev = _ler_json(p)
    if isinstance(rev, dict) and isinstance(rev.get('itens'), dict):
        sair = [k for k in rev['itens'] if k in chats]
        achados.update(sair)
        if sair:
            c[REVISAO] = len(sair)
            if executar:
                _gravar_json(p, {**rev, 'itens': {k: v for k, v in rev['itens'].items() if k not in chats}})

    # analise_completa.json: ninguém lê fora da rodada, mas tem a conversa inteira e também vai para o banco (7b)
    for nome in ('conversas_processadas.json', 'analise_completa.json'):
        p = os.path.join(dados, nome)
        procs = _ler_json(p)
        if isinstance(procs, dict) and isinstance(procs.get('conversas'), list):
            ficam = [x for x in procs['conversas'] if not (isinstance(x, dict) and x.get('chat_id') in chats)]
            achados.update(x['chat_id'] for x in procs['conversas'] if isinstance(x, dict) and x.get('chat_id') in chats)
            if len(ficam) != len(procs['conversas']):
                c[nome] = len(procs['conversas']) - len(ficam)
                if executar:
                    _gravar_json(p, {**procs, 'conversas': ficam})

    cache = os.path.join(dados, 'ingestao_csv.json.gz')
    if c.get('linhas_csv') and os.path.isfile(cache):
        c['cache_ingestao_apagado'] = 1
        if executar:
            os.remove(cache)

    c['conversas'] = len(achados)
    mantidos = {}
    for nome in SO_CONTAR:
        d = _ler_json(os.path.join(dados, nome))
        if isinstance(d, dict):
            n = sum(1 for k in d if k in chats)
            if n:
                mantidos[nome] = n
    log = os.path.join(dados, 'registros_log.jsonl')
    if chats and os.path.isfile(log):
        with open(log, encoding='utf-8', errors='replace') as f:
            n = sum(1 for linha in f if any(cid in linha for cid in chats))
        if n:
            mantidos['registros_log.jsonl'] = n
    return dict(c), mantidos


def registrar(base, nome, dados):
    """Uma linha JSON por evento em dados/<nome>, sem dado pessoal (só impressões e contagens)."""
    caminho = os.path.join(base, 'dados', nome)
    with open(caminho, 'a', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(dados, ensure_ascii=False, separators=(',', ':')) + '\n')


def ler_registro(base, nome):
    caminho = os.path.join(base, 'dados', nome)
    if not os.path.isfile(caminho):
        return []
    with open(caminho, encoding='utf-8') as f:
        return [json.loads(l) for l in f if l.strip()]


# ---------------------------------------------------------------- pedido registrado antes (etapa 7d)
#
# Cada execução que apaga grava duas linhas no seu registro: {'estado': 'iniciado', ...alvos em impressões} antes de
# mexer em qualquer coisa e {'estado': 'concluido', 'pedido': ...} no fim. Uma linha 'iniciado' sem a 'concluido'
# quer dizer que a execução caiu no meio: a próxima execução com --executar refaz aquele alvo (apagar de novo o que
# já saiu não muda nada). Linhas antigas, sem 'estado', são pedidos que terminaram.

def iniciar(base, nome, pedido, **dados):
    registrar(base, nome, {'pedido': pedido, 'em': agora(), 'estado': 'iniciado', **dados})


def concluir(base, nome, pedido, **dados):
    registrar(base, nome, {'pedido': pedido, 'em': agora(), 'estado': 'concluido', **dados})


def pendentes(base, nome):
    """Pedidos 'iniciado' sem a linha 'concluido': a execução caiu no meio."""
    linhas = ler_registro(base, nome)
    feitos = {l.get('pedido') for l in linhas if l.get('estado') == 'concluido'}
    return [l for l in linhas if l.get('estado') == 'iniciado' and l.get('pedido') not in feitos]


def alvos_das_impressoes(base, chave, todos, impressoes, hchats):
    """Chats e números que batem com impressões guardadas (telefone ou chat_id): nos CSV e, para conversa cujas
    linhas já saíram dos CSV, nos arquivos por conversa."""
    impressoes, hchats = set(impressoes), set(hchats)
    chats, numeros = set(), set()
    for _, _, _, linhas in todos:
        for l in linhas:
            cid = (l.get('Chat_ID') or '').strip()
            num = normalizar(l.get('Nº do Chat'))
            if (num and impressao_telefone(num, chave) in impressoes) or (cid and impressao_chat(cid, chave) in hchats):
                if cid:
                    chats.add(cid)
                if num:
                    numeros.add(num)
    chats.update(cid for cid in ids_conhecidos(base) if impressao_chat(cid, chave) in hchats)
    return chats, numeros


def mostrar(titulo, contagens, mantidos, executar):
    print(('' if executar else 'SIMULAÇÃO (nada foi alterado; use --executar para valer)\n') + titulo)
    print(f"  conversas: {contagens.get('conversas', 0)}")
    for k in ('linhas_csv', 'csv_alterados', 'csv_apagados', 'audios', 'transcricoes', *ARQUIVOS_POR_CHAT, REVISAO,
              'conversas_processadas.json', 'analise_completa.json', 'cache_ingestao_apagado', 'linhas_banco', 'logs'):
        if contagens.get(k):
            print(f'  {k}: {contagens[k]}')
    for k, n in mantidos.items():
        print(f'  {k}: {n} entrada(s) mantida(s) (venda/auditoria: o dono decide o prazo)')


def agora():
    return datetime.now().astimezone().isoformat(timespec='seconds')
