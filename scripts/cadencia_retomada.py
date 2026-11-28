# -*- coding: utf-8 -*-
"""
cadencia_retomada.py — melhor hora e melhor intervalo para retomar, medidos nas conversas reais.

Toque de follow-up: o primeiro recado do vendedor num dia novo, com o cliente calado desde a última resposta do
vendedor (a resposta ao cliente é o 1º toque e não entra). Para cada toque mede se o cliente respondeu em até 48 h e
se comprou em até 21 dias (compra no RevendaMais pelo telefone ou venda confirmada pelo time, como em
chance_compra.py). Agrupa por número do toque, intervalo desde o toque anterior, faixa de hora e dia da semana.

Para não confundir sorte com padrão, cada faixa tem o piso da taxa (intervalo de Wilson, 95%) e a recomendação só
sai com amostra mínima (MINIMO_TOQUES) e pelo piso, não pela taxa crua. Sem IA paga.

    python scripts/cadencia_retomada.py              # tabelas no console e dados/cadencia_retomada.json
    python scripts/cadencia_retomada.py --sandbox    # também sandbox_painel/cadencia_retomada.js (só agregados)

Saída sem dado pessoal: nenhum nome, telefone, texto ou identificador de conversa.
"""

import argparse
import json
import math
import os
import sys
from datetime import datetime, timedelta

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

JANELA_RESPOSTA_H = 48       # respondeu = o cliente escreveu em até 48 h depois do toque
JANELA_COMPRA_DIAS = 21      # comprou = compra em até 21 dias depois do toque (o horizonte de chance_compra.py)
MINIMO_TOQUES = 30           # menos que isso numa faixa não vira recomendação
FAIXAS_INTERVALO = [(1, 1, '1'), (2, 2, '2'), (3, 4, '3-4'), (5, 7, '5-7'), (8, 14, '8-14'), (15, 10 ** 6, '15+')]
FAIXAS_HORA = [(8, 10, '08-10'), (10, 12, '10-12'), (12, 14, '12-14'), (14, 16, '14-16'), (16, 18, '16-18'), (18, 21, '18-21')]
DIAS = ['seg', 'ter', 'qua', 'qui', 'sex', 'sab', 'dom']


def faixa_intervalo(dias):
    return next(nome for ini, fim, nome in FAIXAS_INTERVALO if ini <= dias <= fim)


def faixa_hora(hora):
    return next((nome for ini, fim, nome in FAIXAS_HORA if ini <= hora < fim), 'fora')


def faixa_toque(k):
    return str(k) if k < 6 else '6+'


def toques_da_conversa(msgs, compra=None):
    """msgs: [(datetime, é_do_cliente, tipo, texto)] em ordem. compra: 'aaaa-mm-dd' ou None.
    Devolve os toques de follow-up (do 2º em diante) com o resultado de cada um."""
    msgs = sorted(msgs, key=lambda x: x[0])
    compra_dt = datetime.strptime(compra, '%Y-%m-%d') if compra else None
    toques = []
    k = 0                # toques do vendedor (em dias diferentes) desde a última mensagem do cliente
    dia_anterior = None
    for i, (quando, do_cliente, tipo, _texto) in enumerate(msgs):
        if do_cliente:
            k, dia_anterior = 0, None
            continue
        if dia_anterior == quando.date():
            continue
        if k == 0 and not any(m[1] for m in msgs[:i]):
            continue     # vendedor escreveu antes do cliente: não é retomada
        k += 1
        if k >= 2:
            limite = quando + timedelta(hours=JANELA_RESPOSTA_H)
            respondeu = any(m[1] and quando < m[0] <= limite for m in msgs[i + 1:])
            comprou = bool(compra_dt and quando.date() <= compra_dt.date() <= (quando + timedelta(days=JANELA_COMPRA_DIAS)).date())
            toques.append({
                'toque': k,
                'intervalo': (quando.date() - dia_anterior).days,
                'hora': quando.hour,
                'dia_semana': quando.weekday(),
                'respondeu': respondeu,
                'comprou': comprou,
                'automatica': 'autom' in (tipo or '').lower(),
            })
        dia_anterior = quando.date()
    return toques


def wilson(sim, n, z=1.96):
    """Piso da taxa com 95% de confiança: com poucos casos, uma taxa alta pode ser sorte."""
    if not n:
        return 0
    p = sim / n
    return (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n)


def agregar(toques):
    def tabela(chave):
        linhas = {}
        for t in toques:
            l = linhas.setdefault(chave(t), {'n': 0, 'respostas': 0, 'compras': 0})
            l['n'] += 1
            l['respostas'] += t['respondeu']
            l['compras'] += t['comprou']
        for l in linhas.values():
            l['taxa'] = round(l['respostas'] / l['n'], 3)
            l['minimo'] = round(wilson(l['respostas'], l['n']), 3)
        return linhas
    return {
        'toque': tabela(lambda t: faixa_toque(t['toque'])),
        'intervalo': tabela(lambda t: faixa_intervalo(t['intervalo'])),
        'hora': tabela(lambda t: faixa_hora(t['hora'])),
        'dia_semana': tabela(lambda t: DIAS[t['dia_semana']]),
        'tipo': tabela(lambda t: 'automática' if t['automatica'] else 'do vendedor'),
        'total': {'toques': len(toques), 'respostas': sum(t['respondeu'] for t in toques),
                  'compras': sum(t['comprou'] for t in toques)},
    }


def recomendar(linhas, minimo=MINIMO_TOQUES, referencia=None):
    """A faixa com o maior piso de taxa entre as que têm amostra suficiente. Com `referencia` (a taxa geral), só
    recomenda se o piso da melhor passar dela: senão a diferença pode ser sorte e a cadência atual continua."""
    boas = [(wilson(l['respostas'], l['n']), k) for k, l in linhas.items() if k != 'fora' and l['n'] >= minimo]
    if not boas:
        return None
    piso, melhor = max(boas)
    return melhor if referencia is None or piso > referencia else None


def analisar(leads):
    toques = [t for lead in leads for t in toques_da_conversa(lead['msgs'], lead.get('compra'))]
    tab = agregar(toques)
    total = tab['total']
    media = total['respostas'] / total['toques'] if total['toques'] else None
    tab['total']['taxa'] = round(media, 3) if media is not None else None
    tab['recomendacao'] = {
        'hora': recomendar(tab['hora'], referencia=media),
        'intervalo': recomendar(tab['intervalo'], referencia=media),
        'dia_semana': recomendar(tab['dia_semana'], referencia=media),
    }
    tab['regra'] = {'resposta_h': JANELA_RESPOSTA_H, 'compra_dias': JANELA_COMPRA_DIAS, 'minimo_toques': MINIMO_TOQUES}
    return tab


def _pct(x):
    return f'{x * 100:4.0f}%'


def imprimir(tab):
    print(f"Toques de follow-up medidos: {tab['total']['toques']} • responderam em 48 h: {tab['total']['respostas']}"
          f" • compraram em 21 dias: {tab['total']['compras']}")
    ordem = {'intervalo': [f[2] for f in FAIXAS_INTERVALO], 'hora': [f[2] for f in FAIXAS_HORA] + ['fora'],
             'dia_semana': DIAS, 'toque': ['2', '3', '4', '5', '6+'], 'tipo': ['do vendedor', 'automática']}
    nomes = {'toque': 'Número do toque', 'intervalo': 'Dias desde o toque anterior', 'hora': 'Hora do toque',
             'dia_semana': 'Dia da semana', 'tipo': 'Quem mandou'}
    for chave, titulo in nomes.items():
        print(f'\n{titulo}:   faixa   toques  responderam  piso (95%)  compraram')
        for k in ordem[chave]:
            l = tab[chave].get(k)
            if l:
                print(f"  {k:>12}  {l['n']:6}  {_pct(l['taxa'])}       {_pct(l['minimo'])}      {l['compras']:5}")
    r = tab['recomendacao']
    print(f"\nRecomendação (piso acima da média de {_pct(tab['total']['taxa'] or 0).strip()}, com {MINIMO_TOQUES}+ toques "
          f"por faixa): hora {r['hora'] or '—'} • intervalo {r['intervalo'] or '—'} dia(s) • dia {r['dia_semana'] or '—'}")
    if not any(r.values()):
        print('Sem diferença confiável ainda: a cadência atual continua. Repetir quando houver mais toques registrados.')


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--sandbox', action='store_true', help='grava também sandbox_painel/cadencia_retomada.js')
    ap.add_argument('--painel', action='store_true', help='grava também dashboard/cadencia_retomada.js (produção)')
    args = ap.parse_args()
    # Pelo caminho, não pelo nome: as etapas rodam com python -P (a pasta do script fica fora do import)
    import importlib.util
    _spec = importlib.util.spec_from_file_location("chance_compra", os.path.join(os.path.dirname(os.path.abspath(__file__)), "chance_compra.py"))
    chance_compra = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(chance_compra)
    leads, _periodo_rm = chance_compra.carregar_da_pasta(BASE)
    tab = analisar(leads)
    tab['gerado_em'] = datetime.now().strftime('%Y-%m-%dT%H:%M')
    imprimir(tab)
    with open(os.path.join(BASE, 'dados', 'cadencia_retomada.json'), 'w', encoding='utf-8') as f:
        json.dump(tab, f, ensure_ascii=False, indent=1)
    for ligado, pasta in ((args.sandbox, 'sandbox_painel'), (args.painel, 'dashboard')):
        if not ligado:
            continue
        destino = os.path.join(BASE, pasta, 'cadencia_retomada.js')
        with open(destino + '.tmp', 'w', encoding='utf-8', newline='') as f:   # troca de uma vez: o painel lê o arquivo ao vivo
            f.write('// Gerado por scripts/cadencia_retomada.py: só números agregados, sem dado pessoal.\n')
            f.write('window.CADENCIA_MEDIDA = ' + json.dumps(tab, ensure_ascii=False) + ';\n')
        os.replace(destino + '.tmp', destino)
        print(f'\nGravado: {os.path.relpath(destino, BASE)}')


if __name__ == '__main__':
    main()
