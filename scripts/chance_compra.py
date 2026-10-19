# -*- coding: utf-8 -*-
"""
chance_compra.py — chance de um lead comprar nas próximas semanas, aprendida com as vendas reais.

Gabarito: compra no RevendaMais ligada à conversa pelo telefone (`compra_rm` em dashboard/data.js) e venda
confirmada pelo time no painel (dados/vendas.json). Sem IA paga: é uma regressão logística sobre o que dá
para medir nas mensagens até uma data (o "corte"), por isso pode ser testada de volta no tempo sem vazar
o resultado (a classificação da IA é uma foto de hoje, tirada depois da compra, e fica de fora).

    python scripts/chance_compra.py --backtest     # teste de volta no tempo: só números agregados

Saída sem dado pessoal: nenhum nome, telefone ou texto de conversa é impresso.
"""

import argparse
import json
import math
import os
import random
import re
import sys
from datetime import datetime, timedelta

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

HORIZONTE_DIAS = 21          # "comprou" = comprou nos 21 dias depois do corte
ATIVO_DIAS = 60              # só entra no corte quem teve mensagem nos 60 dias anteriores (o universo da fila)

# Sinais de intenção nas mensagens do cliente (texto em minúsculas, sem acento)
PALAVRAS = {
    'kw_entrada': r'\bentrada\b',
    'kw_financiamento': r'financ|parcel|prestac|simula',
    'kw_a_vista': r'a vista|avista|\bpix\b|dinheiro',
    'kw_troca': r'\btroca|minha moto|na troca',
    'kw_visita': r'visitar|passar ai|ir ai|endereco|\bloja\b|horario|amanha|sabado|test ride',
    'kw_documentos': r'\bcpf\b|\brg\b|\bcnh\b|comprovante|documento',
    'kw_preco': r'valor|preco|quanto|desconto|menor',
    'kw_disponivel': r'ainda tem|disponivel|vendeu|ja foi',
}
_PALAVRAS_RE = {k: re.compile(v) for k, v in PALAVRAS.items()}
_ACENTOS = str.maketrans('áàâãäéèêëíìîïóòôõöúùûüç', 'aaaaaeeeeiiiiooooouuuuc')
MIDIA = {'image', 'audio', 'video', 'document', 'location'}


def _data(s):
    """'dd-mm-aaaa HH:MM:SS' (ChatGuru) ou 'aaaa-mm-dd...' (ISO) → datetime; None se vazio ou inválido."""
    if not s:
        return None
    for fmt in ('%d-%m-%Y %H:%M:%S', '%Y-%m-%dT%H:%M:%S', '%Y-%m-%dT%H:%M', '%Y-%m-%d'):
        try:
            return datetime.strptime(s[:19] if 'T' in s else s, fmt)
        except ValueError:
            continue
    return None


def _faixa(valor, limites, nomes):
    for lim, nome in zip(limites, nomes):
        if valor <= lim:
            return nome
    return nomes[-1]


# ── Dados ────────────────────────────────────────────────────────────────────────────────────────────

def montar_leads(conversas_processadas, conversas_painel, vendas_time):
    """Junta mensagens (com data), dados fixos do painel e a data da compra de cada conversa.

    conversas_processadas: lista de dados/conversas_processadas.json["conversas"]
    conversas_painel: lista de dashboard/data.js["conversas"] (canal, categoria, compra_rm)
    vendas_time: dict de dados/vendas.json ({id: {status, data, ...}})"""
    painel = {c['id']: c for c in conversas_painel}
    leads = []
    for conv in conversas_processadas:
        cid = conv.get('chat_id')
        p = painel.get(cid, {})
        msgs = []
        for m in conv.get('mensagens') or []:
            quando = _data(m.get('criado_em'))
            if not quando:
                continue
            texto = (m.get('texto') or '').lower().translate(_ACENTOS) if m.get('is_lead') else ''
            msgs.append((quando, bool(m.get('is_lead')), m.get('tipo') or '', texto))
        if not msgs:
            continue
        msgs.sort(key=lambda x: x[0])
        compras = []
        rm = p.get('compra_rm')
        if rm and not rm.get('pos_venda') and rm.get('data'):
            compras.append(rm['data'][:10])
        v = vendas_time.get(cid)
        if isinstance(v, dict) and v.get('status') == 'confirmada' and (v.get('data') or v.get('em')):
            compras.append((v.get('data') or v.get('em'))[:10])
        leads.append({
            'id': cid,
            'msgs': msgs,
            'canal': p.get('canal') or 'outro',
            'categoria': p.get('categoria') or 'outro',
            'compra': min(compras) if compras else None,
        })
    return leads


def caracteristicas(lead, corte):
    """Sinais medidos só com as mensagens até o fim do dia `corte` (aaaa-mm-dd). None se o lead não está no
    universo da fila nesse dia: sem mensagem até lá, já comprou, ou parado há mais de ATIVO_DIAS."""
    fim = datetime.strptime(corte, '%Y-%m-%d') + timedelta(days=1)
    if lead['compra'] and lead['compra'] <= corte:
        return None
    ate = [m for m in lead['msgs'] if m[0] < fim]
    if not ate:
        return None
    do_cliente = [m for m in ate if m[1]]
    do_vendedor = [m for m in ate if not m[1]]
    ultima = ate[-1][0]
    if (fim - ultima).days > ATIVO_DIAS:
        return None

    f = {'base', f'canal={lead["canal"]}', f'categoria={lead["categoria"]}'}
    idade = (fim - ate[0][0]).days
    f.add('idade=' + _faixa(idade, [1, 3, 7, 14, 30], ['0-1d', '2-3d', '4-7d', '8-14d', '15-30d', '31d+']))
    if do_cliente:
        rec = (fim - do_cliente[-1][0]).days
        f.add('recencia_cliente=' + _faixa(rec, [1, 3, 7, 14, 30], ['0-1d', '2-3d', '4-7d', '8-14d', '15-30d', '31d+']))
        f.add('msgs_cliente=' + _faixa(len(do_cliente), [1, 3, 7, 15], ['1', '2-3', '4-7', '8-15', '16+']))
        dias = len({m[0].date() for m in do_cliente})
        f.add('dias_cliente_escreveu=' + _faixa(dias, [1, 2, 4], ['1', '2', '3-4', '5+']))
        if any(m[2] in MIDIA for m in do_cliente):
            f.add('cliente_mandou_midia')
        if any(m[2] == 'audio' for m in do_cliente):
            f.add('cliente_mandou_audio')
        texto = ' '.join(m[3] for m in do_cliente)
        f.update(k for k, rx in _PALAVRAS_RE.items() if rx.search(texto))
        h = do_cliente[0][0]
        f.add('chegou_' + ('em_horario' if h.weekday() < 6 and 8 <= h.hour < 18 else 'fora_do_horario'))
    else:
        f.add('recencia_cliente=nunca')
    f.add('ultimo=' + ('cliente' if ate[-1][1] else 'vendedor'))
    humanas = [m for m in do_vendedor if m[2] != 'template']
    if humanas and do_cliente:
        depois = [m for m in humanas if m[0] >= do_cliente[0][0]]
        if depois:
            minutos = (depois[0][0] - do_cliente[0][0]).total_seconds() / 60
            f.add('t1r=' + _faixa(minutos, [15, 60, 240, 1440], ['ate15m', '15-60m', '1-4h', '4-24h', '24h+']))
        else:
            f.add('t1r=sem_resposta')
    elif do_cliente:
        f.add('t1r=sem_resposta')
    if any(m[2] in MIDIA for m in humanas):
        f.add('vendedor_mandou_midia')
    if do_vendedor and not humanas:
        f.add('vendedor_so_template')
    return f


def rotulo(lead, corte, horizonte=HORIZONTE_DIAS):
    """1 se comprou depois do corte e até `horizonte` dias depois."""
    if not lead['compra']:
        return 0
    limite = (datetime.strptime(corte, '%Y-%m-%d') + timedelta(days=horizonte)).strftime('%Y-%m-%d')
    return 1 if corte < lead['compra'] <= limite else 0


def exemplos(leads, corte, horizonte=HORIZONTE_DIAS):
    """[(características, rótulo, lead)] de todos os leads no universo da fila nesse corte."""
    saida = []
    for lead in leads:
        f = caracteristicas(lead, corte)
        if f is not None:
            saida.append((f, rotulo(lead, corte, horizonte), lead))
    return saida


# ── Modelo ───────────────────────────────────────────────────────────────────────────────────────────

def _sig(z):
    return 1 / (1 + math.exp(-z)) if z > -35 else 0.0


def treinar(amostras, epocas=400, passo=2.0, l2=0.001, minimo=5):
    """Regressão logística com regularização L2, descida de gradiente em lote sobre características binárias.
    Característica que aparece em menos de `minimo` exemplos fica de fora (ruído). Devolve {característica: peso}.
    Parâmetros escolhidos no teste de volta no tempo de 2026-10-19 (com l2=0.02 os pesos ficavam perto de zero:
    só 0,3% dos leads compram em 21 dias)."""
    contagem = {}
    for f, _ in amostras:
        for k in f:
            contagem[k] = contagem.get(k, 0) + 1
    usadas = {k for k, n in contagem.items() if n >= minimo or k == 'base'}
    linhas = [([k for k in f if k in usadas], y) for f, y in amostras]
    n = max(1, len(linhas))
    taxa = sum(y for _, y in linhas) / n
    w = {k: 0.0 for k in usadas}
    w['base'] = math.log((taxa + 1e-6) / (1 - taxa + 1e-6))
    vel = {k: 0.0 for k in usadas}
    for _ in range(epocas):
        g = {k: 0.0 for k in usadas}
        for f, y in linhas:
            erro = _sig(sum(w[k] for k in f)) - y
            for k in f:
                g[k] += erro
        for k in usadas:
            grad = g[k] / n + (l2 * w[k] if k != 'base' else 0.0)
            vel[k] = 0.9 * vel[k] - passo * grad
            w[k] += vel[k]
    return w


def prever(pesos, f):
    return _sig(sum(pesos.get(k, 0.0) for k in f))


# ── Medidas ──────────────────────────────────────────────────────────────────────────────────────────

def auc(notas, rotulos):
    """Área sob a curva ROC: chance de um comprador ficar acima de um não comprador (0,5 = sorteio)."""
    pares = sorted(zip(notas, rotulos), key=lambda x: x[0])
    pos = sum(rotulos)
    neg = len(rotulos) - pos
    if not pos or not neg:
        return None
    soma, i = 0.0, 0
    while i < len(pares):           # postos médios para empates
        j = i
        while j < len(pares) and pares[j][0] == pares[i][0]:
            j += 1
        posto = (i + j + 1) / 2
        soma += posto * sum(r for _, r in pares[i:j])
        i = j
    return (soma - pos * (pos + 1) / 2) / (pos * neg)


def captura_no_topo(notas, rotulos, k):
    """Quantos dos compradores estão entre os k primeiros da ordem."""
    ordem = sorted(range(len(notas)), key=lambda i: -notas[i])[:k]
    return sum(rotulos[i] for i in ordem)


def ordens_de_referencia(amostras, corte):
    """Ordens simples parecidas com a fila de hoje, para comparar com o modelo."""
    fim = datetime.strptime(corte, '%Y-%m-%d') + timedelta(days=1)

    def ultima_cliente(lead):
        do_cliente = [m[0] for m in lead['msgs'] if m[1] and m[0] < fim]
        return do_cliente[-1].timestamp() if do_cliente else 0.0

    recencia = [ultima_cliente(lead) for _, _, lead in amostras]
    esperando = [(1e12 if 'ultimo=cliente' in f else 0.0) + r for (f, _, _), r in zip(amostras, recencia)]
    return {'cliente mais recente primeiro': recencia, 'cliente esperando primeiro': esperando}


def backtest(leads, cortes_treino, corte_teste, horizonte=HORIZONTE_DIAS, semente=7):
    """Treina nos cortes antigos e mede no corte de teste, que o modelo nunca viu.
    Os rótulos do treino terminam antes do corte de teste (sem olhar o futuro)."""
    limite = datetime.strptime(corte_teste, '%Y-%m-%d')
    for c in cortes_treino:
        assert datetime.strptime(c, '%Y-%m-%d') + timedelta(days=horizonte) <= limite, f'corte {c} enxerga o teste'
    treino = [(f, y) for c in cortes_treino for f, y, _ in exemplos(leads, c, horizonte)]
    teste = exemplos(leads, corte_teste, horizonte)
    pesos = treinar(treino)
    rot = [y for _, y, _ in teste]
    notas = {'modelo (chance de compra)': [prever(pesos, f) for f, _, _ in teste]}
    notas.update(ordens_de_referencia(teste, corte_teste))
    rng = random.Random(semente)
    notas['sorteio'] = [rng.random() for _ in teste]
    compradores = sum(rot)
    res = {
        'corte_teste': corte_teste,
        'cortes_treino': list(cortes_treino),
        'exemplos_treino': len(treino),
        'compradores_treino': sum(y for _, y in treino),
        'leads_no_teste': len(teste),
        'compradores_no_teste': compradores,
        'ordens': {},
    }
    for nome, n in notas.items():
        res['ordens'][nome] = {
            'auc': auc(n, rot),
            'top50': captura_no_topo(n, rot, 50),
            'top100': captura_no_topo(n, rot, 100),
            'top200': captura_no_topo(n, rot, 200),
        }
    res['pesos'] = pesos
    return res


def backtest_rolante(leads, testes, primeiro, horizonte=HORIZONTE_DIAS):
    """Vários cortes de teste, cada um treinado só com o que veio antes dele; soma os compradores para o
    resultado depender menos da sorte de um único dia. AUC é a média ponderada pelos compradores de cada corte."""
    cortes = []
    for t in testes:
        treino = cortes_semanais(primeiro, t, horizonte)
        if treino:
            cortes.append(backtest(leads, treino, t, horizonte))
    soma = {}
    total = sum(r['compradores_no_teste'] for r in cortes)
    for r in cortes:
        for nome, m in r['ordens'].items():
            s = soma.setdefault(nome, {'auc': 0.0, 'top50': 0, 'top100': 0, 'top200': 0})
            if m['auc'] is not None:
                s['auc'] += m['auc'] * r['compradores_no_teste'] / (total or 1)
            for k in ('top50', 'top100', 'top200'):
                s[k] += m[k]
    return {'cortes': cortes, 'compradores': total, 'leads': sum(r['leads_no_teste'] for r in cortes), 'ordens': soma}


# ── Linha de comando ─────────────────────────────────────────────────────────────────────────────────

def carregar_da_pasta(base=BASE):
    with open(os.path.join(base, 'dados', 'conversas_processadas.json'), encoding='utf-8') as f:
        processadas = json.load(f)['conversas']
    with open(os.path.join(base, 'dashboard', 'data.js'), encoding='utf-8') as f:
        txt = f.read()
    painel = json.loads(txt[txt.index('{'):txt.rstrip().rstrip(';').rindex('}') + 1])['conversas']
    caminho = os.path.join(base, 'dados', 'vendas.json')
    vendas = json.load(open(caminho, encoding='utf-8')) if os.path.exists(caminho) else {}
    caminho = os.path.join(base, 'dados', 'vendas_rm.json')
    rm = json.load(open(caminho, encoding='utf-8')).get('vendas', []) if os.path.exists(caminho) else []
    datas_rm = sorted(v['data'] for v in rm if v.get('data'))
    return montar_leads(processadas, painel, vendas), (datas_rm[0], datas_rm[-1]) if datas_rm else (None, None)


def cortes_semanais(primeiro, ultimo_teste, horizonte=HORIZONTE_DIAS):
    """Cortes de 7 em 7 dias, terminando no corte de teste; o treino usa os que terminam antes dele."""
    teste = datetime.strptime(ultimo_teste, '%Y-%m-%d')
    cortes, d = [], teste - timedelta(days=horizonte)
    while d >= datetime.strptime(primeiro, '%Y-%m-%d'):
        cortes.append(d.strftime('%Y-%m-%d'))
        d -= timedelta(days=7)
    return sorted(cortes)


def _pct(a, b):
    return f'{100 * a / b:.0f}%' if b else '—'


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description='Chance de compra aprendida com as vendas reais')
    ap.add_argument('--backtest', action='store_true', help='teste de volta no tempo (só números agregados)')
    ap.add_argument('--horizonte', type=int, default=HORIZONTE_DIAS)
    args = ap.parse_args()
    leads, (rm_ini, rm_fim) = carregar_da_pasta()
    if not args.backtest:
        ap.print_help()
        return
    if not rm_ini:
        sys.exit('Sem vendas do RevendaMais em dados/vendas_rm.json: não há gabarito para testar.')
    print(f'Leads: {len(leads)} • compras ligadas a conversas: {sum(1 for l in leads if l["compra"])} • '
          f'vendas do RevendaMais de {rm_ini} a {rm_fim} • horizonte: {args.horizonte} dias\n')
    fim = datetime.strptime(rm_fim, '%Y-%m-%d')
    testes = [(fim - timedelta(days=args.horizonte + 7 * i)).strftime('%Y-%m-%d') for i in (3, 2, 1, 0)]
    r = backtest_rolante(leads, testes, rm_ini, args.horizonte)
    if not r['cortes']:
        sys.exit('Poucas semanas de vendas do RevendaMais para treinar e testar.')
    c = r['compradores']
    print(f'Teste de volta no tempo em {len(r["cortes"])} corte(s): {", ".join(x["corte_teste"] for x in r["cortes"])}. '
          f'Cada um treinado só com cortes anteriores.')
    print(f'Em cada corte, ~{r["leads"] // len(r["cortes"])} leads na fila; somando, {c} compraram nos {args.horizonte} dias seguintes.\n')
    print(f'  {"Ordem":34} {"AUC":>5} {"top 50":>8} {"top 100":>8} {"top 200":>8}   (compradores achados / {c})')
    for nome, m in r['ordens'].items():
        print(f'  {nome:34} {m["auc"]:>5.2f} {m["top50"]:>8} {m["top100"]:>8} {m["top200"]:>8}')
    ultimo = r['cortes'][-1]
    sinais = sorted(((k, v) for k, v in ultimo['pesos'].items() if k != 'base'), key=lambda x: -x[1])
    print('\n  Sinais que mais aumentam a chance (último treino): ' + ', '.join(f'{k} ({v:+.2f})' for k, v in sinais[:8]))
    print('  Sinais que mais diminuem: ' + ', '.join(f'{k} ({v:+.2f})' for k, v in sinais[-6:]))
    print(f'\n  Por corte: ' + ' | '.join(f'{x["corte_teste"]}: {x["compradores_no_teste"]} compradores, '
          f'AUC modelo {x["ordens"]["modelo (chance de compra)"]["auc"] or 0:.2f}' for x in r['cortes']))


if __name__ == '__main__':
    main()
