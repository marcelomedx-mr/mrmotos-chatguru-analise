"""Regras locais do painel. Não importa SDKs nem faz chamadas à IA."""
import json
import os
import re
import threading
import uuid
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
USO_PATH = os.path.join(BASE, 'dados', 'uso_tokens.jsonl')
CONFIG_PATH = os.path.join(BASE, 'dados', 'operacao_config.json')
_uso_lock = threading.Lock()
EXECUCAO = uuid.uuid4().hex


def ler(path, padrao=None):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return {} if padrao is None else padrao


def papeis_atendimento(conv):
    """Autor da primeira resposta e último atendimento humano entregue, não volume."""
    humanos = [m for m in conv.get('mensagens', []) if not m.get('is_lead')
               and m.get('tipo') != 'template' and m.get('status') != 'Erro'
               and m.get('autor') and m['autor'] not in ('N/D', 'LEAD')]
    primeira_lead = next((m.get('criado_em') for m in conv.get('mensagens', []) if m.get('is_lead')), None)
    primeira = next((m for m in humanos if primeira_lead is None or
                     _data(m.get('criado_em')) >= _data(primeira_lead)), None)
    historico = []
    for m in humanos:
        if not historico or historico[-1]['vendedor'] != m['autor']:
            historico.append({'vendedor': m['autor'], 'em': m.get('criado_em')})
    return {'primeiro_responsavel': (primeira or {}).get('autor'),
            'responsavel_inferido': humanos[-1]['autor'] if humanos else 'Sem vendedor',
            'historico_responsaveis': historico[-30:]}


def atividade_do_time(conv):
    """O que cada pessoa da equipe fez em cada dia nesta conversa:
    [[dia, autor, enviadas, modelos, primeira 'HH:MM', última 'HH:MM'], ...].
    Conta como o relatório "Mensagens enviadas por usuário" do ChatGuru: toda mensagem que alguém da equipe mandou,
    inclusive a de modelo (template), menos as que falharam; sem as do cliente e sem as sem autor (N/D). O dia é o
    da mensagem, não o do 1º contato: é o que deixa ver o que o vendedor fez no dia com clientes antigos também.
    A 1ª e a última hora do dia (2026-11-09) dão o começo e o fim do atendimento de cada um no painel; sem hora na
    mensagem, ficam ''."""
    contagem = {}
    for m in conv.get('mensagens', []):
        autor = m.get('autor')
        if m.get('is_lead') or m.get('status') == 'Erro' or not autor or autor in ('N/D', 'LEAD'):
            continue
        quando = m.get('criado_em') or ''
        data = re.match(r'(\d{2})[-/](\d{2})[-/](\d{4})(?:\s+(\d{1,2}):(\d{2}))?', quando)
        if not data:
            continue
        dia_, mes, ano, h, mi = data.groups()
        hora = f'{int(h):02d}:{mi}' if h is not None else ''
        chave = (f'{ano}-{mes}-{dia_}', autor)
        enviadas, modelos, primeira, ultima = contagem.get(chave, (0, 0, '', ''))
        if hora:
            primeira = min(primeira, hora) if primeira else hora
            ultima = max(ultima, hora)
        contagem[chave] = (enviadas + 1, modelos + (m.get('tipo') == 'template'), primeira, ultima)
    return [[dia, autor, enviadas, modelos, primeira, ultima]
            for (dia, autor), (enviadas, modelos, primeira, ultima) in sorted(contagem.items())]


def _data(valor):
    try:
        return datetime.strptime((valor or '').replace('-', '/'), '%d/%m/%Y %H:%M:%S')
    except (ValueError, TypeError):
        try:
            return datetime.strptime(valor, '%d/%m/%Y %H:%M')
        except (ValueError, TypeError):
            return datetime.min


def validade_ia(conv, entrada, classificador):
    if not entrada:
        return {'estado': 'sem_ia', 'em': None}
    texto = classificador.formatar_conversa(conv, '—')
    atual = classificador.hash_conversa(texto, entrada.get('modelo', '')) == entrada.get('hash')
    return {'estado': 'atual' if atual else 'desatualizada', 'em': entrada.get('classificado_em'),
            'mensagens_analisadas': (entrada.get('memoria') or {}).get('quantidade_mensagens')}


def mascarar_placa(texto):
    """Placa Mercosul (ABC1D23) sempre; a antiga (ABC1234) só com hífen ou depois de "placa", porque sem isso
    casaria com modelos como CBR1000 e GSX1300, que a classificação precisa ver. Sem espaço no meio de propósito:
    "das 8h30" tem o formato de uma placa Mercosul com espaço. Vale no envio à IA e nos textos que vão ao painel."""
    texto = re.sub(r'(?i)\b[a-z]{3}-?\d[a-z]\d{2}\b', '[placa]', texto)
    texto = re.sub(r'(?i)\b[a-z]{3}-\d{4}\b', '[placa]', texto)
    return re.sub(r'(?i)(\bplaca\b\W{0,4}(?:[ée]\W{0,3})?)[a-z]{3}\s?\d{4}\b', r'\1[placa]', texto)


def anonimizar_payload(texto):
    """Só o envio muda: a representação canônica usada pelo cache permanece estável."""
    def chat(m):
        etiquetas = re.findall(r'\b(?:COMPROU|TROCA|VENDER|CONSIGNAÇÃO|CONSIGNACAO|INSTAGRAM|FACEBOOK|INDICAÇÃO|INDICACAO)\b', m[2], re.I)
        return m[1] + ': [cliente]' + (' • etiquetas: ' + ', '.join(dict.fromkeys(t.upper() for t in etiquetas)) if etiquetas else '')
    texto = re.sub(r'(?im)^(Chat|Nome do chat(?: no ChatGuru)?):([^\n]*)', chat, texto)
    # Partes com tamanho máximo (64 antes do @, o limite do padrão de e-mail) e só quando há @: sem limite, um texto
    # longo do cliente fazia a busca recomeçar em cada posição (auditoria run-2, 2026-10-23). Só muda o envio.
    if '@' in texto:
        texto = re.sub(r'(?i)\b[\w.+-]{1,64}@[\w.-]{1,255}\.[a-z]{2,}\b', '[e-mail]', texto)
    # Endereço explicitamente identificado; preserva cidade/DDD e critérios de compra.
    texto = re.sub(r'(?im)\b(?:rua|avenida|av\.|alameda|travessa)\s+[^\n,;]{3,100}(?:,?\s*\d{1,6})?', '[endereço]', texto)
    texto = mascarar_placa(texto)
    # Celular com o 9 separado ("(62) 9 9999-1234", "+55 62 9 9999 1234") e o formato do ChatGuru, 55 + DDD
    # sem espaço ("5562999991234"): o 02 não pega. Fica aqui, e não no 02, porque lá mudaria o hash do cache
    # e reclassificaria as conversas (IA paga)
    texto = re.sub(r'(?<![\w.,])(?:\+?55[\s.-]?)?(?:\(?\d{2}\)?[\s.-]?)?9[\s.-]\d{4}[\s.-]?\d{4}(?![.,]?\d)',
                   '[telefone]', texto)
    texto = re.sub(r'(?<![\w+])\+?55\d{2}9?\d{8}(?!\d)', '[telefone]', texto)
    # Celular sem DDD (o mascaramento do 02 só pega número com DDD)
    texto = re.sub(r'(?<![\d.,])\b9\d{4}[-\s]?\d{4}\b(?![.,]?\d)', '[telefone]', texto)
    return texto


def registrar_uso(tipo, modelo, tokens, resultado, referencia=None, evento=None, economia_chars=0,
                  detalhes=None, tentativa=None, duracao_ms=None, codigo_http=None):
    """Uma resposta por evento; inclui respostas inválidas cobradas. Nenhum texto pessoal."""
    registro = {'evento': evento or uuid.uuid4().hex, 'execucao': EXECUCAO,
                'em': datetime.now().isoformat(timespec='seconds'), 'tipo': tipo,
                'modelo': modelo, 'resultado': resultado, 'referencia': referencia,
                'tokens': tokens or {}, 'economia_chars_estimada': max(0, economia_chars)}
    permitidos = ('modo', 'mensagens_analisadas', 'funil', 'gargalo', 'prioridade', 'quantidade_conversas', 'estado_lote')
    if detalhes:
        registro['detalhes'] = {k: v for k, v in detalhes.items() if k in permitidos and isinstance(v, (str, int))}
    for k, v in (('tentativa', tentativa), ('duracao_ms', duracao_ms), ('codigo_http', codigo_http)):
        if isinstance(v, int) and not isinstance(v, bool) and v >= 0:
            registro[k] = v
    os.makedirs(os.path.dirname(USO_PATH), exist_ok=True)
    with _uso_lock, open(USO_PATH, 'a', encoding='utf-8') as f:
        f.write(json.dumps(registro, ensure_ascii=False) + '\n')


def resumo_uso():
    meses, execucoes, eventos = {}, {}, set()
    try:
        with open(USO_PATH, encoding='utf-8') as f:
            for linha in f:
                try:
                    r = json.loads(linha)
                    if r['evento'] in eventos:
                        continue
                    eventos.add(r['evento'])
                    mes = r['em'][:7]
                    for grupo, chave in ((meses, mes), (execucoes, r['execucao'])):
                        s = grupo.setdefault(chave, {'entrada': 0, 'saida': 0, 'cache_leitura': 0,
                                                    'respostas': 0, 'invalidas': 0, 'erros': 0, 'economia_chars_estimada': 0,
                                                    'em': r['em'], 'tipos': {}})
                        for k in ('entrada', 'saida', 'cache_leitura'):
                            s[k] += r.get('tokens', {}).get(k, 0) or 0
                        s['respostas'] += r['resultado'] in ('valida', 'invalida') and r['tipo'] in ('classificacao', 'classificacao_lote', 'audio')
                        s['invalidas'] += r['resultado'] == 'invalida'
                        s['erros'] += r['resultado'] == 'erro'
                        s['economia_chars_estimada'] += r.get('economia_chars_estimada', 0)
                        s['tipos'][r['tipo']] = s['tipos'].get(r['tipo'], 0) + 1
                except (ValueError, KeyError, TypeError):
                    continue  # linha interrompida não descarta o resto do histórico
    except FileNotFoundError:
        pass
    config = ler(CONFIG_PATH)
    limite = config.get('limite_tokens_mes', 0)
    if not isinstance(limite, int) or isinstance(limite, bool) or limite < 0:
        limite = 0
    atual = meses.get(datetime.now().strftime('%Y-%m'), {})
    total = atual.get('entrada', 0) + atual.get('saida', 0)
    return {'meses': meses, 'execucoes': sorted(execucoes.values(), key=lambda r: r['em'], reverse=True)[:30],
            'limite_tokens_mes': limite, 'alerta_limite': bool(limite and total >= limite),
            'nota': 'Registro iniciado nesta versão. O cache antigo não representa todo o consumo passado. '
                    'Valores em tokens; economia de texto é uma estimativa, não uma fatura.'}
