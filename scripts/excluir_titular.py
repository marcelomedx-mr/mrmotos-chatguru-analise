# -*- coding: utf-8 -*-
"""
excluir_titular.py — exclusão a pedido do titular (LGPD, art. 18), só nas bases do Painel.

    python scripts/excluir_titular.py --telefone "(62) 99999-0000"          # SIMULAÇÃO: só mostra contagens
    python scripts/excluir_titular.py --telefone "(62) 99999-0000" --executar
    python scripts/excluir_titular.py --chat-id <Chat_ID do ChatGuru> [--executar]
    python scripts/excluir_titular.py --reaplicar [--executar]   # depois de restaurar uma cópia: refaz todos os pedidos

Remove as mensagens do contato (todas as conversas com o mesmo número, também no formato antigo sem o 9) dos CSV
de raw/ e csv_processados/, os áudios e as transcrições ligados, a classificação da IA, as retomadas e os ajustes,
a conversa em conversas_processadas.json e o cache de ingestão. Vendas confirmadas (dados/vendas.json) e a
auditoria (registros_log.jsonl) ficam e são só contadas: guardar venda é obrigação legal; o prazo é do dono.
O painel (dashboard/data.js e mensagens.js) deixa de mostrar a conversa na próxima atualização (01 e 03, sem IA).

Registro: dados/exclusoes_titulares.jsonl, uma linha por pedido executado, só com a impressão do telefone e do
chat_id (HMAC com dados/chave_telefones.bin) e as contagens. Nada de telefone, nome ou texto, nem na tela.
Guarde o pedido do titular (e-mail) fora daqui. Este registro vai nas cópias: numa restauração, rode --reaplicar
com o registro mais novo.

Não mexe em: cópias cifradas (não se editam: expiram pelo rodízio, até 12 meses), Dossiê, SellFlux, ChatGuru
(passos à mão em ../specs/015-auditoria-seguranca/lgpd-roteiro.md).
"""

import argparse
import os
import secrets
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lgpd_comum as lg  # noqa: E402

REGISTRO = 'exclusoes_titulares.jsonl'
PASSOS_FORA = """
Fora do Painel (à mão, ver ../specs/015-auditoria-seguranca/lgpd-roteiro.md):
  - SellFlux: apagar o contato e as conversas (Instagram e site);
  - ChatGuru: apagar o contato (senão a próxima exportação traz a conversa de volta; aí rode --reaplicar);
  - Dossiê: laudos e alertas não guardam o telefone do lead; se o titular for dono anterior de uma moto, ver o roteiro;
  - Cópias cifradas: não se editam; expiram pelo rodízio (diárias 30 dias, mensais 12 meses, semanais 8 semanas)."""


def alvos_do_registro(base, chave, todos):
    """Chats e números que batem com as impressões guardadas nos pedidos já executados."""
    pedidos = lg.ler_registro(base, REGISTRO)
    imps = {i for p in pedidos for i in p.get('impressoes', [])}
    hchats = {h for p in pedidos for h in p.get('chats', [])}
    chats, numeros = set(), set()
    for _, _, _, linhas in todos:
        for l in linhas:
            cid = (l.get('Chat_ID') or '').strip()
            num = lg.normalizar(l.get('Nº do Chat'))
            if (num and lg.impressao_telefone(num, chave) in imps) or (cid and lg.impressao_chat(cid, chave) in hchats):
                if cid:
                    chats.add(cid)
                if num:
                    numeros.add(num)
    chats.update(cid for cid in lg.ids_conhecidos(base) if lg.impressao_chat(cid, chave) in hchats)
    return chats, numeros, len(pedidos)


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description='Exclusão a pedido do titular nas bases do Painel (simula por padrão)')
    alvo = ap.add_mutually_exclusive_group(required=True)
    alvo.add_argument('--telefone')
    alvo.add_argument('--chat-id')
    alvo.add_argument('--reaplicar', action='store_true', help='refaz todos os pedidos do registro')
    ap.add_argument('--executar', action='store_true', help='apaga de verdade (sem isto, só simula)')
    ap.add_argument('--simular', action='store_true', help='o padrão: só mostra as contagens')
    ap.add_argument('--base', default=lg.CODIGO, help='pasta do Painel (padrão: a deste script)')
    args = ap.parse_args()
    executar = args.executar and not args.simular
    base = os.path.abspath(args.base)

    chave = lg.chave_bytes(base)
    if chave is None:
        sys.exit('Sem dados/chave_telefones.bin: não dá para registrar o pedido pela impressão. Nada foi alterado.')
    if args.telefone is not None and not lg.normalizar(args.telefone):
        sys.exit('Telefone não reconhecido (precisa de DDD + número). Nada foi alterado.')

    trava = lg.travar(base) if executar else None
    if executar and trava is None:
        print('Atualização do painel em andamento: tente de novo em alguns minutos. Nada foi alterado.')
        sys.exit(3)
    try:
        todos = lg.ler_todos(base)
        if args.reaplicar:
            chats, numeros, n = alvos_do_registro(base, chave, todos)
            titulo = f'Reaplicar {n} pedido(s) do registro'
        else:
            numeros = {lg.normalizar(args.telefone)} if args.telefone else set()
            chats = {args.chat_id.strip()} if args.chat_id else set()
            chats, numeros = lg.chats_e_numeros(todos, chats, numeros)
            titulo = 'Exclusão a pedido do titular'
        contagens, mantidos = lg.aplicar(base, chats, numeros, executar)
        if executar and not args.reaplicar:
            pedido = secrets.token_hex(6)
            lg.registrar(base, REGISTRO, {
                'pedido': pedido, 'em': lg.agora(), 'tipo': 'telefone' if args.telefone else 'chat_id',
                'impressoes': sorted(lg.impressao_telefone(n, chave) for n in numeros),
                'chats': sorted(lg.impressao_chat(c, chave) for c in chats),
                'contagens': contagens, 'mantidos': mantidos})
            titulo += f' (pedido {pedido} registrado em dados/{REGISTRO})'
        lg.mostrar(titulo, contagens, mantidos, executar)
        if not args.reaplicar:
            print(PASSOS_FORA)
        if executar and contagens.get('linhas_csv'):
            print('\nO painel deixa de mostrar a conversa na próxima atualização (01 e 03, sem IA).')
    finally:
        if trava is not None:
            trava.close()


if __name__ == '__main__':
    main()
