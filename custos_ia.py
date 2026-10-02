"""Estimativas locais da Gemini Developer API; nenhuma consulta de rede.

Referências verificadas em 02/10/2026. Não representa uma fatura Google.
"""
from datetime import datetime
from decimal import Decimal, InvalidOperation

FONTE_PRECOS = 'https://ai.google.dev/gemini-api/docs/pricing#gemini-3.8-flash'
FONTE_CAMBIO = 'https://ptax.bcb.gov.br/ptax_internet/consultarUltimaCotacaoDolar.do'
DATA_REFERENCIA = '2026-10-02'
USD_BRL = Decimal('5.2238')  # PTAX de venda, fechamento em 02/10/2026.
MILHAO = Decimal(1_000_000)


def cambio(valor=None):
    try:
        taxa = Decimal(str(valor).replace(',', '.')) if valor not in (None, '') else USD_BRL
    except InvalidOperation as e:
        raise ValueError('Cotação inválida.') from e
    if not taxa.is_finite() or not Decimal('0.01') <= taxa <= Decimal('100'):
        raise ValueError('Cotação deve estar entre 0,01 e 100 reais por dólar.')
    return {'usd_brl': float(taxa), 'data': DATA_REFERENCIA, 'manual': taxa != USD_BRL,
            'fonte': FONTE_CAMBIO, 'precos_fonte': FONTE_PRECOS,
            'nota': 'Estimativa de tokens pela tabela paga da Gemini Developer API. Conversão pela '
                    'cotação de referência exibida, inclusive para registros antigos; não é câmbio histórico '
                    'nem valor debitado. Não inclui impostos, spread, créditos, armazenamento ou serviços extras.'}


def estimar(registro, cotacao=None):
    taxa = Decimal(str(cambio(cotacao)['usd_brl']))
    vazio = {'estado': 'indisponivel', 'usd_min': None, 'usd_max': None, 'brl_min': None, 'brl_max': None}
    if registro.get('tipo') in ('lote_envio', 'lote_consulta'):
        return dict(vazio, estado='operacao', motivo='Valor de processamento nos resultados do lote.')
    if registro.get('modelo') != 'gemini-3.8-flash':
        return dict(vazio, motivo='Preço não cadastrado para este modelo.')
    try:
        dia = datetime.fromisoformat(registro.get('em', '')).date().isoformat()
    except (ValueError, TypeError):
        return dict(vazio, motivo='Data da operação indisponível.')
    tokens = registro.get('tokens') or {}
    if not isinstance(tokens, dict):
        return dict(vazio, motivo='Medição indisponível.')
    for campo in ('entrada', 'saida'):
        if not isinstance(tokens.get(campo), int) or isinstance(tokens[campo], bool) or tokens[campo] < 0:
            return dict(vazio, motivo='Medição completa de entrada e saída indisponível.')
    cached = tokens.get('cache_leitura', 0)
    if not isinstance(cached, int) or isinstance(cached, bool) or not 0 <= cached <= tokens['entrada']:
        return dict(vazio, motivo='Medição de cache inconsistente.')
    # Preços por milhão, incluindo raciocínio na saída. Entrada em cache é um subconjunto da entrada.
    entrada, saida, cache = (Decimal('.75'), Decimal('3.75'), Decimal('.075'))
    if dia >= '2027-01-01':
        entrada, saida, cache = entrada * 2, saida * 2, cache * 2
    usd = ((tokens['entrada'] - cached) * entrada + cached * cache + tokens['saida'] * saida) / MILHAO
    if registro.get('tipo') == 'classificacao_lote':
        minimo = maximo = usd / 2
    elif registro.get('modalidade_desconhecida'):
        minimo, maximo = usd / 2, usd
    else:
        minimo = maximo = usd
    return {'estado': 'faixa' if minimo != maximo else 'estimado',
            'usd_min': float(minimo), 'usd_max': float(maximo),
            'brl_min': float(minimo * taxa), 'brl_max': float(maximo * taxa),
            'motivo': 'Modalidade antiga não registrada: faixa entre lote e chamada direta.'
                      if registro.get('modalidade_desconhecida') else 'Estimativa pelos tokens medidos.',
            'precos_usd_milhao': {'entrada': float(entrada), 'saida': float(saida), 'cache': float(cache)},
            'desconto_lote': registro.get('tipo') == 'classificacao_lote'}
