# -*- coding: utf-8 -*-
"""
retencao.py — prazo de guarda das conversas do Painel (LGPD, art. 15 e 16). DESLIGADO por padrão.

    python scripts/retencao.py             # SIMULAÇÃO (padrão): só mostra as contagens do que sairia
    python scripts/retencao.py --executar  # com MRMOTOS_RETENCAO_DIAS definida: apaga o que passou do prazo

O prazo é decisão do dono: sem a variável MRMOTOS_RETENCAO_DIAS (ou com 0), o script não faz nada. Para ligar,
o dono define (ex.: `setx MRMOTOS_RETENCAO_DIAS 730`, 24 meses) e encaixa `retencao.py --executar` na rotina (ex.:
depois do backup, numa tarefa diária). Sem --executar só simula, mesmo com a variável (2026-11-08: antes, rodar
"para ver" já apagava). --simular continua aceito. Mínimo aceito: 30 dias (um valor digitado errado não apaga tudo).

Regra: a conversa (Chat_ID) cujo ÚLTIMO contato é mais antigo que o prazo sai inteira — linhas dos CSV de raw/ e
csv_processados/, áudios e transcrições ligados, classificação e revisão dela, retomadas, ajustes —, como na exclusão a pedido
(lgpd_comum.aplicar). Também saem os áudios sem nenhuma linha que os cite mais velhos que o prazo e os logs de
dados/ (*.log, *.log.N) sem gravação dentro do prazo. CSV de raw/ com menos de 1 dia (caixa de entrada) não é
regravado nessa rodada. Vendas (vendas.json) e auditoria (registros_log.jsonl) não são tocadas.

Registro: dados/retencao.jsonl (data, prazo, impressões dos chat_id e contagens; nenhum dado pessoal). Duas linhas
por execução (etapa 7d da spec 016): 'iniciado', com as impressões das conversas vencidas, antes de mexer em
qualquer coisa, e 'concluido' no fim. Se a execução cair no meio (com as linhas já fora dos CSV, o último contato
some e a conversa não seria mais achada), a próxima completa pelas impressões. O banco do Painel sai primeiro, numa
transação só; se ele recusar, nenhum arquivo é tocado (código de saída 4). Precisa de dados/chave_telefones.bin.
"""

import argparse
import os
import re
import secrets
import sqlite3
import sys
import time
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lgpd_comum as lg  # noqa: E402

VARIAVEL = 'MRMOTOS_RETENCAO_DIAS'
MINIMO_DIAS = 30
CAIXA_NOVA_S = 24 * 3600
LOG = re.compile(r'^[\w.-]+\.log(\.\d+)?$')
REGISTRO = 'retencao.jsonl'


def _data(texto):
    for formato in ('%d-%m-%Y %H:%M:%S', '%d/%m/%Y %H:%M:%S', '%Y-%m-%d %H:%M:%S', '%d-%m-%Y %H:%M', '%d/%m/%Y %H:%M'):
        try:
            return datetime.strptime((texto or '').strip(), formato)
        except ValueError:
            continue
    return None


def ultimo_contato(todos):
    ultimo = {}
    for _, _, _, linhas in todos:
        for l in linhas:
            cid = (l.get('Chat_ID') or '').strip()
            quando = _data(l.get('Criado em')) or _data(l.get('Enviado em'))
            if cid and quando and (cid not in ultimo or quando > ultimo[cid]):
                ultimo[cid] = quando
    return ultimo


def prazo_dias():
    """None = desligada. Valor inválido: sai com código 2, sem mexer em nada."""
    valor = (lg.variavel(VARIAVEL) or '').strip()
    if valor in ('', '0'):
        return None
    try:
        dias = int(valor)
    except ValueError:
        dias = -1
    if dias < MINIMO_DIAS:
        print(f'{VARIAVEL} inválida (precisa ser um número de dias, no mínimo {MINIMO_DIAS}). Nada foi apagado.')
        sys.exit(2)
    return dias


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description='Prazo de guarda das conversas do Painel (desligado sem a variável)')
    modo = ap.add_mutually_exclusive_group()
    modo.add_argument('--simular', action='store_true', help='só mostra as contagens (o padrão)')
    modo.add_argument('--executar', action='store_true', help='apaga de verdade (precisa de MRMOTOS_RETENCAO_DIAS)')
    ap.add_argument('--base', default=lg.CODIGO, help='pasta do Painel (padrão: a deste script)')
    ap.add_argument('--referencia', help='data de hoje AAAA-MM-DD (para testes)')
    args = ap.parse_args()
    base = os.path.abspath(args.base)

    dias = prazo_dias()
    if dias is None:
        print(f'Retenção desligada ({VARIAVEL} não definida: o prazo de guarda é decisão do dono). Nada foi apagado.')
        return
    hoje = datetime.strptime(args.referencia, '%Y-%m-%d') if args.referencia else datetime.now()
    corte = hoje - timedelta(days=dias)
    executar = args.executar
    chave = lg.chave_bytes(base)
    if executar and chave is None:
        print('Sem dados/chave_telefones.bin: não dá para registrar o que vai ser apagado. Nada foi apagado.')
        sys.exit(2)

    trava = lg.travar(base) if executar else None
    if executar and trava is None:
        print('Atualização do painel em andamento: tente de novo mais tarde. Nada foi apagado.')
        sys.exit(3)
    try:
        todos = lg.ler_todos(base)
        vencidas = {cid for cid, quando in ultimo_contato(todos).items() if quando < corte}
        raw = os.path.normcase(os.path.abspath(os.path.join(base, 'raw')))
        agora = time.time()
        pular = [p for p, _, _, _ in todos
                 if os.path.normcase(os.path.dirname(os.path.abspath(p))) == raw and agora - os.path.getmtime(p) < CAIXA_NOVA_S]
        # execução que caiu no meio (etapa 7d): as conversas dela entram de novo, pelas impressões
        pendentes = lg.pendentes(base, REGISTRO) if chave else []
        if pendentes:
            p_chats, _ = lg.alvos_das_impressoes(base, chave, todos, (), {h for p in pendentes for h in p.get('chats', [])})
            vencidas |= p_chats
            print(f'{"Completando" if executar else "Atenção:"} {len(pendentes)} execução(ões) que pararam no meio.')
        pedido = secrets.token_hex(6) if executar else None
        if pedido:
            lg.iniciar(base, REGISTRO, pedido, dias=dias, corte=corte.strftime('%Y-%m-%d'),
                       chats=sorted(lg.impressao_chat(c, chave) for c in vencidas))
        try:
            contagens, _ = lg.aplicar(base, vencidas, set(), executar, pular=pular, orfaos_antes_de=corte)
        except sqlite3.Error as erro:
            print(f'O banco do Painel (dados/painel.db) não deixou apagar ({type(erro).__name__}). Nenhum arquivo '
                  'foi alterado; a próxima execução tenta de novo.')
            sys.exit(4)

        dados = os.path.join(base, 'dados')
        logs = [os.path.join(dados, n) for n in (os.listdir(dados) if os.path.isdir(dados) else [])
                if LOG.match(n) and os.path.isfile(os.path.join(dados, n)) and not os.path.islink(os.path.join(dados, n))
                and os.path.getmtime(os.path.join(dados, n)) < corte.timestamp()]
        if logs:
            contagens['logs'] = len(logs)
        if executar:
            for p in logs:
                os.remove(p)
            for p in pendentes:
                lg.concluir(base, REGISTRO, p['pedido'], completado_depois=True)
            lg.concluir(base, REGISTRO, pedido, dias=dias, corte=corte.strftime('%Y-%m-%d'), contagens=contagens)
        lg.mostrar(f'Prazo de guarda: {dias} dias (último contato antes de {corte:%d/%m/%Y})', contagens, {}, executar)
    finally:
        if trava is not None:
            trava.close()


if __name__ == '__main__':
    main()
