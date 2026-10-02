"""Consulta paginada dos registros locais de IA. Não importa SDK nem envia dados."""
import json
import math
import os
from datetime import datetime
from functools import lru_cache
import custos_ia

TIPOS = ('classificacao', 'classificacao_lote', 'audio', 'lote_envio', 'lote_consulta')
RESULTADOS = ('valida', 'invalida', 'erro', 'atual', 'desatualizada', 'nao_verificada')
DETALHES = ('modo', 'mensagens_analisadas', 'funil', 'gargalo', 'prioridade', 'quantidade_conversas', 'estado_lote')


def _assinatura(path):
    try:
        s = os.stat(path)
        return path, s.st_mtime_ns, s.st_size
    except FileNotFoundError:
        return path, 0, 0


@lru_cache(maxsize=6)
def _json(path, mtime, tamanho):
    if not mtime:
        return {}
    with open(path, encoding='utf-8') as f:
        texto = f.read()
    if path.endswith('.js'):
        texto = texto[texto.index('{'):texto.rindex('}') + 1]
    return json.loads(texto)


def _numero(n):
    return n if isinstance(n, int) and not isinstance(n, bool) and n >= 0 else 0


def _tokens(r):
    t = r.get('tokens') or {}
    if not isinstance(t, dict):
        return {}
    return {k: t[k] for k in ('entrada', 'saida', 'cache_leitura')
            if isinstance(t.get(k), int) and not isinstance(t[k], bool) and t[k] >= 0}


@lru_cache(maxsize=2)
def _jornal(path, mtime, tamanho):
    registros, eventos, ignoradas = [], set(), 0
    if not mtime:
        return registros, ignoradas
    with open(path, encoding='utf-8') as f:
        for linha in f:
            try:
                r = json.loads(linha)
                if not isinstance(r, dict) or not isinstance(r.get('evento'), str):
                    raise ValueError('evento inválido')
                datetime.fromisoformat(r['em'])
                if r['tipo'] not in TIPOS or r['resultado'] not in RESULTADOS[:3]:
                    raise ValueError('tipo ou resultado inválido')
                if r['evento'] in eventos:
                    continue
                if r.get('referencia') is not None and not isinstance(r['referencia'], str):
                    raise ValueError('referência inválida')
                tokens = _tokens(r)
                detalhes = r.get('detalhes') or {}
                seguro = {k: detalhes[k] for k in DETALHES if k in detalhes and isinstance(detalhes[k], (str, int))}
                registros.append({
                    'id': r.get('referencia'), 'em': r['em'], 'tipo': r['tipo'],
                    'resultado': r['resultado'], 'modelo': r.get('modelo', ''),
                    'execucao': r.get('execucao', ''), 'tokens': tokens,
                    'modo': seguro.get('modo', 'nao_registrado'), 'detalhes': seguro,
                    'tentativa': _numero(r.get('tentativa')) or None,
                    'duracao_ms': _numero(r.get('duracao_ms')) if 'duracao_ms' in r else None,
                    'codigo_http': _numero(r.get('codigo_http')) or None,
                    'economia_chars_estimada': _numero(r.get('economia_chars_estimada'))})
                eventos.add(r['evento'])
            except (ValueError, TypeError, KeyError, AttributeError):
                ignoradas += 1
    return registros, ignoradas


def _filtros(params):
    p = {k: str(v).strip() for k, v in params.items()}
    fonte = p.get('fonte', 'analises')
    if fonte not in ('analises', 'chamadas'):
        raise ValueError('Fonte inválida.')
    for campo, opcoes in (('tipo', TIPOS), ('resultado', RESULTADOS)):
        if p.get(campo) and p[campo] not in opcoes:
            raise ValueError('Filtro inválido.')
    for campo in ('inicio', 'fim'):
        if p.get(campo):
            if datetime.strptime(p[campo], '%Y-%m-%d').strftime('%Y-%m-%d') != p[campo]:
                raise ValueError('Data inválida.')
    if p.get('inicio') and p.get('fim') and p['inicio'] > p['fim']:
        raise ValueError('A data final precisa ser igual ou posterior à inicial.')
    pagina, tamanho = int(p.get('pagina', 1)), int(p.get('tamanho', 50))
    if pagina < 1 or not 1 <= tamanho <= 100 or len(p.get('busca', '')) > 100:
        raise ValueError('Paginação ou busca inválida.')
    return p, fonte, pagina, tamanho


def consultar(base, params):
    p, fonte, pagina, tamanho = _filtros(params)
    cambio = custos_ia.cambio(p.get('cotacao'))
    dados = _json(*_assinatura(os.path.join(base, 'dashboard', 'data.js')))
    conversas = {c['id']: c for c in dados.get('conversas', [])}
    ignoradas = 0
    if fonte == 'analises':
        cache = _json(*_assinatura(os.path.join(base, 'dados', 'classificacao_ia.json')))
        registros = []
        for cid, entrada in cache.items():
            c = conversas.get(cid, {})
            cl = entrada.get('classificacao') or {}
            registros.append({
                'id': cid, 'em': entrada.get('classificado_em', ''), 'tipo': entrada.get('tipo_api', 'classificacao'),
                'modalidade_desconhecida': not entrada.get('tipo_api'),
                'modelo': entrada.get('modelo', ''), 'tokens': _tokens(entrada),
                'resultado': (c.get('validade_ia') or {}).get('estado', 'nao_verificada'),
                'modo': entrada.get('modo', 'nao_registrado'),
                'detalhes': {'mensagens_analisadas': (entrada.get('memoria') or {}).get('quantidade_mensagens'),
                             'funil': cl.get('estagio_funil'), 'gargalo': cl.get('gargalo'),
                             'prioridade': cl.get('prioridade_retomada')},
                'economia_chars_estimada': 0})
    else:
        registros, ignoradas = _jornal(*_assinatura(os.path.join(base, 'dados', 'uso_tokens.jsonl')))
    selecionados = []
    for r in registros:
        # Nome vem do painel atual, nunca do conteúdo enviado à API.
        nome = conversas.get(r['id'], {}).get('nome', '')
        dia = r['em'][:10]
        if p.get('inicio') and dia < p['inicio'] or p.get('fim') and dia > p['fim']:
            continue
        if any(p.get(k) and p[k] != r[k] for k in ('tipo', 'resultado')):
            continue
        busca = p.get('busca', '').casefold()
        if busca and busca not in ' '.join(str(x or '') for x in (nome, r['id'], r['modelo'], r.get('execucao'))).casefold():
            continue
        selecionados.append(dict(r, nome=nome, tem_ficha=r['id'] in conversas))
    selecionados.sort(key=lambda r: r['em'], reverse=True)
    resumo = {k: 0 for k in ('entrada', 'saida', 'cache_leitura', 'validas', 'invalidas', 'erros',
                             'desatualizadas', 'sem_medicao', 'economia_chars_estimada')}
    dias = {}
    custo_total = {'brl_min': 0.0, 'brl_max': 0.0, 'calculados': 0, 'indisponiveis': 0, 'faixas': 0}
    for r in selecionados:
        r['custo'] = custos_ia.estimar(r, cambio['usd_brl'])
        custo = r['custo']
        if custo['brl_min'] is not None:
            custo_total['brl_min'] += custo['brl_min']
            custo_total['brl_max'] += custo['brl_max']
            custo_total['calculados'] += 1
            custo_total['faixas'] += custo['estado'] == 'faixa'
        else:
            custo_total['indisponiveis'] += custo['estado'] == 'indisponivel'
        tokens = r['tokens']
        for k in ('entrada', 'saida', 'cache_leitura'):
            resumo[k] += tokens.get(k, 0)
        resumo['sem_medicao'] += not ('entrada' in tokens and 'saida' in tokens)
        for k, resultado in (('validas', 'valida'), ('invalidas', 'invalida'), ('erros', 'erro'), ('desatualizadas', 'desatualizada')):
            resumo[k] += r['resultado'] == resultado
        resumo['economia_chars_estimada'] += r['economia_chars_estimada']
        dia = dias.setdefault(r['em'][:10] or 'Sem data', {'registros': 0, 'tokens': 0})
        dia['registros'] += 1
        dia['tokens'] += tokens.get('entrada', 0) + tokens.get('saida', 0)
    paginas = max(1, math.ceil(len(selecionados) / tamanho))
    pagina = min(pagina, paginas)
    return {'fonte': fonte, 'registros': selecionados[(pagina - 1) * tamanho:pagina * tamanho],
            'total': len(selecionados), 'pagina': pagina, 'paginas': paginas, 'resumo': resumo,
            'dias': dict(sorted(dias.items())), 'linhas_ignoradas': ignoradas,
            'cambio': cambio, 'custo_total': custo_total,
            'nota': ('Uma última análise por conversa. Tokens são os dessa resposta, quando disponíveis; '
                     'não representam o consumo de todas as análises anteriores.' if fonte == 'analises' else
                     'Chamadas, respostas e tentativas registradas desde a implantação do diário. Envios e consultas de lote '
                     'são operações sem medição de tokens de processamento. Resultados de lote são '
                     'registros por conversa, não chamadas individuais. Falhas sem medição não significam custo zero. '
                     'Tokens de cache já estão incluídos na entrada. Economia de texto é estimada, não uma fatura.')}
