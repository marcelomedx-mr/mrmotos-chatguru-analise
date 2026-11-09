import json
import os
from types import SimpleNamespace

from conftest import carregar


def modulo(projeto):
    return carregar(os.path.join(projeto, 'operacao_local.py'))


def test_papeis_ignoram_templates_erros_e_volume(projeto):
    m = modulo(projeto)
    def msg(autor, data, **kw):
        return dict(autor=autor, criado_em=data, tipo='chat', is_lead=autor == 'LEAD', status='Enviada', **kw)
    msgs = [msg('LEAD', '01-10-2026 09:00:00'), msg('Ana', '01-10-2026 09:01:00'),
            msg('Ana', '01-10-2026 09:02:00'), msg('Bia', '01-10-2026 09:03:00')]
    msgs += [dict(msg('Ana', '01-10-2026 09:04:00'), tipo='template'),
             dict(msg('Ana', '01-10-2026 09:05:00'), status='Erro')]
    r = m.papeis_atendimento({'mensagens': msgs})
    assert r['primeiro_responsavel'] == 'Ana'
    assert r['responsavel_inferido'] == 'Bia'
    assert [x['vendedor'] for x in r['historico_responsaveis']] == ['Ana', 'Bia']


def test_marcelo_reconhecido_como_atendente(projeto):
    m = modulo(projeto)
    def msg(autor, data, **kw):
        return dict(autor=autor, criado_em=data, tipo='chat', is_lead=autor == 'LEAD', status='Enviada', **kw)
    msgs = [msg('LEAD', '01-10-2026 09:00:00'), msg('Marcelo - Análise de Chats por IA', '01-10-2026 09:01:00')]
    r = m.papeis_atendimento({'mensagens': msgs})
    assert r['primeiro_responsavel'] == 'Marcelo - Análise de Chats por IA'
    assert r['responsavel_inferido'] == 'Marcelo - Análise de Chats por IA'
    assert [x['vendedor'] for x in r['historico_responsaveis']] == ['Marcelo - Análise de Chats por IA']


def test_atividade_do_time_conta_como_o_relatorio_do_chatguru(projeto):
    """Regra do dono (2026-11-06): no placar, o que o vendedor fez no dia bate com "Mensagens enviadas por usuário"
    do ChatGuru: mensagem de modelo conta, a que falhou não; cliente e mensagem sem autor (N/D) não são da equipe.
    O dia é o da mensagem, então o cliente antigo atendido hoje entra em hoje."""
    m = modulo(projeto)
    def msg(autor, data, **kw):
        return dict(dict(autor=autor, criado_em=data, tipo='chat', is_lead=autor == 'LEAD', status='Enviada'), **kw)
    msgs = [msg('LEAD', '20-10-2026 09:00:00'), msg('Ana', '20-10-2026 09:01:00'),
            msg('LEAD', '05-11-2026 10:00:00'), msg('Ana', '05-11-2026 10:02:00'),
            msg('Ana', '05-11-2026 10:03:00', tipo='image'), msg('Ana', '05-11-2026 10:04:00', tipo='template'),
            msg('Ana', '05-11-2026 10:05:00', status='Erro'), msg('N/D', '05-11-2026 10:06:00'),
            msg('Bia', '05/11/2026 18:30:00'), msg('Bia', 'sem data')]
    assert [x[:4] for x in m.atividade_do_time({'mensagens': msgs})] == [
        ['2026-10-20', 'Ana', 1, 0], ['2026-11-05', 'Ana', 3, 1], ['2026-11-05', 'Bia', 1, 0]]
    assert m.atividade_do_time({'mensagens': [msg('LEAD', '05-11-2026 10:00:00')]}) == []


def test_atividade_do_time_guarda_a_primeira_e_a_ultima_hora_do_dia(projeto):
    """Pedido do dono (2026-11-09): o placar mostra a que horas cada vendedor começou e parou de atender no dia. A
    1ª e a última mensagem que a pessoa mandou no dia (a de modelo conta; a que falhou e a do cliente, não). Hora de
    um dígito vira HH:MM; mensagem sem hora conta, mas não mexe no horário."""
    m = modulo(projeto)
    def msg(autor, data, **kw):
        return dict(dict(autor=autor, criado_em=data, tipo='chat', is_lead=autor == 'LEAD', status='Enviada'), **kw)
    msgs = [msg('LEAD', '05-11-2026 07:10:00'), msg('Ana', '05-11-2026 18:40:00'), msg('Ana', '05-11-2026 8:05:00'),
            msg('Ana', '05-11-2026 12:00:00', tipo='template'), msg('Ana', '05-11-2026 07:00:00', status='Erro'),
            msg('Ana', '05-11-2026'), msg('Bia', '05/11/2026 09:15'), msg('Ana', '06-11-2026 08:30:00')]
    assert m.atividade_do_time({'mensagens': msgs}) == [
        ['2026-11-05', 'Ana', 4, 1, '08:05', '18:40'], ['2026-11-05', 'Bia', 1, 0, '09:15', '09:15'],
        ['2026-11-06', 'Ana', 1, 0, '08:30', '08:30']]
    assert m.atividade_do_time({'mensagens': [msg('Ana', '05-11-2026')]}) == [['2026-11-05', 'Ana', 1, 0, '', '']]


def test_validade_compara_mesmo_hash_sem_chamada(projeto):
    m = modulo(projeto)
    fake = SimpleNamespace(formatar_conversa=lambda c, ref: c['texto'], hash_conversa=lambda t, mod: t + mod)
    assert m.validade_ia({'texto': 'novo'}, {'hash': 'antigom', 'modelo': 'm'}, fake)['estado'] == 'desatualizada'
    assert m.validade_ia({'texto': 'novo'}, {'hash': 'novom', 'modelo': 'm'}, fake)['estado'] == 'atual'


def test_anonimiza_nome_email_endereco_preserva_contexto(projeto):
    m = modulo(projeto)
    texto = 'Nome do chat no ChatGuru: Maria Silva\nDDD do cliente: 62\nLEAD: Quero MT-07, entrada 5000\nmeu@email.com\nRua das Flores, 123\n'
    r = m.anonimizar_payload(texto)
    assert 'Maria Silva' not in r and 'meu@email.com' not in r and 'das Flores' not in r
    assert 'MT-07' in r and '5000' in r and '62' in r


def test_anonimiza_placa_e_celular_sem_ddd_sem_apagar_modelo(projeto):
    m = modulo(projeto)
    texto = ('LEAD: minha placa é abc1234, a da esposa RTX-2B45 e a outra QWE-9876\n'
             'LEAD: me liga no 98765-4321 ou 987654321\n'
             'LEAD: troco minha CBR1000 e uma GSX1300 na XRE300 2022, 15.000 km, R$ 25.900\n')
    r = m.anonimizar_payload(texto)
    for dado in ('abc1234', 'RTX-2B45', 'QWE-9876', '98765-4321', '987654321'):
        assert dado not in r
    assert r.count('[placa]') == 3 and r.count('[telefone]') == 2
    for preservado in ('CBR1000', 'GSX1300', 'XRE300', '2022', '15.000', '25.900'):
        assert preservado in r


def test_anonimiza_celular_com_9_separado_e_com_55_sem_espaco(projeto):
    """Auditoria de 2026-10-16: esses formatos passavam pelo 02 e por aqui e chegavam ao Gemini. A correção fica
    só no envio: o texto que gera o hash do cache não muda, então nenhuma conversa é reclassificada."""
    m = modulo(projeto)
    telefones = ('(62) 9 9999-1234', '+55 62 9 9999 1234', '62 9 9999 1234', '55 (62) 9 8888-1234', '62 9.9999.1234',
                 '9 9999-1234', '5562999991234', '+5562999991234', '556233334444')
    for tel in telefones:
        r = m.anonimizar_payload(f'LEAD: me chama no {tel} depois das 18h\n')
        assert '1234' not in r and '4444' not in r, (tel, r)
        assert '[telefone]' in r and 'depois das 18h' in r, (tel, r)
    texto = ('LEAD: troco minha CBR1000 e uma GSX1300 na XRE 300 2022, 15.000 km, R$ 25.900, entrada 9.000\n'
             'LEAD: parcelas de 1.290 em 48x, 9 meses de uso, DDD 62\n')
    assert m.anonimizar_payload(texto) == texto


def test_email_mascarado_com_partes_de_tamanho_limitado(projeto):
    """E-mails comuns seguem mascarados; a regra só roda com @ no texto e cada parte tem tamanho máximo."""
    m = modulo(projeto)
    for email in ('ana@exemplo.com', 'ana.souza+loja@exemplo.com.br', 'joao_1990@mail.exemplo.net'):
        r = m.anonimizar_payload(f'LEAD: meu e-mail é {email}, obrigado\n')
        assert email not in r and '[e-mail]' in r and 'obrigado' in r, (email, r)
    sem_arroba = 'LEAD: modelo a.b.c-d+e, versão 2.0, R$ 25.900\n'
    assert m.anonimizar_payload(sem_arroba) == sem_arroba
    assert '[e-mail]' in m.anonimizar_payload('x' * 64 + '@exemplo.com')


def test_valores_do_01_comecam_no_inicio_do_numero(projeto):
    """A busca de valores só começa no início de um número: valores comuns saem iguais e um pedaço do meio
    de um número maior não vira valor."""
    pre = carregar(os.path.join(projeto, 'scripts', '01_preprocessar.py'), 'pre_valores')
    texto = 'custa R$ 25.000 ou 25 mil, entrada 1.500,00 reais, sobra 30 conto'
    assert pre.extract_vehicle_from_text(texto)['valores_mencionados'] == ['25', '1.500,00', '30']
    assert pre.extract_vehicle_from_text('pedido 12345 mil')['valores_mencionados'] == []
    assert pre.extract_vehicle_from_text('quero gastar 12.500 reais')['valores_mencionados'] == ['12.500']


def test_consumo_inclui_invalidas_e_nao_duplica_evento(projeto, monkeypatch):
    m = modulo(projeto)
    m.registrar_uso('classificacao', 'm', {'entrada': 100, 'saida': 10}, 'invalida', evento='lote-a-c1')
    m.registrar_uso('classificacao', 'm', {'entrada': 100, 'saida': 10}, 'invalida', evento='lote-a-c1')
    m.registrar_uso('audio', 'm', {'entrada': 20}, 'valida')
    with open(m.CONFIG_PATH, 'w') as f:
        json.dump({'limite_tokens_mes': 125}, f)
    r = m.resumo_uso()
    assert r['alerta_limite'] is True
    s = next(iter(r['meses'].values()))
    assert s['entrada'] == 120 and s['saida'] == 10
    assert s['invalidas'] == 1 and s['respostas'] == 2


def test_falhas_e_operacoes_nao_inflam_respostas_ou_tokens(projeto):
    m = modulo(projeto)
    m.registrar_uso('classificacao', 'm', {}, 'erro', 'c1', tentativa=2, codigo_http=429,
                    duracao_ms=110, detalhes={'texto': 'SEGREDO', 'modo': 'incremental'})
    m.registrar_uso('lote_envio', 'm', {}, 'valida')
    r = m.resumo_uso()
    s = next(iter(r['meses'].values()))
    assert s['respostas'] == 0 and s['invalidas'] == 0 and s['erros'] == 1
    assert s['entrada'] + s['saida'] == 0
    texto = open(m.USO_PATH, encoding='utf-8').read()
    assert 'SEGREDO' not in texto and '429' in texto and 'incremental' in texto


def test_ingestao_pula_csv_inalterado_e_reconstroi_editado(projeto, monkeypatch):
    import sintetico
    pre = carregar(os.path.join(projeto, 'scripts', '01_preprocessar.py'), 'pre_local')
    sintetico.gravar_exportacao(sintetico.gerar_conversas(3), os.path.join(projeto, 'raw'))
    pre.main()
    antes = json.load(open(pre.OUTPUT_PATH, encoding='utf-8'))['conversas']
    original = pre.ler_linhas
    chamadas = []
    def espiar(caminhos, *args):
        chamadas.extend(caminhos)
        yield from original(caminhos, *args)
    monkeypatch.setattr(pre, 'ler_linhas', espiar)
    pre.main()
    assert chamadas == []
    assert json.load(open(pre.OUTPUT_PATH, encoding='utf-8'))['conversas'] == antes
    hist, _ = pre.listar_csvs()
    with open(hist[0], 'a', encoding='utf-8') as f:
        f.write('\n')
    pre.main()
    assert hist[0] in chamadas


def test_ingestao_incremental_igual_reconstrucao_com_sobreposicao(projeto, monkeypatch):
    import sintetico
    from datetime import timedelta
    pre = carregar(os.path.join(projeto, 'scripts', '01_preprocessar.py'), 'pre_comparacao')
    convs = sintetico.gerar_conversas(5)
    # Mensagens legitimamente repetidas no mesmo arquivo não podem desaparecer.
    convs[0].msgs.append(dict(convs[0].msgs[-1]))
    sintetico.gravar_exportacao(convs, os.path.join(projeto, 'raw'))
    pre.main()
    convs[0].tags = 'COMPROU'
    convs[0].avanca(3).lead('Quero outro modelo')
    sintetico.gravar_exportacao(convs, os.path.join(projeto, 'raw'), hora=sintetico.REF + timedelta(hours=1))
    pre.main()
    incremental = json.load(open(pre.OUTPUT_PATH, encoding='utf-8'))
    monkeypatch.setenv('MRMOTOS_RECONSTRUIR_CSV', '1')
    pre.main()
    completo = json.load(open(pre.OUTPUT_PATH, encoding='utf-8'))
    assert incremental['conversas'] == completo['conversas']
    assert incremental['meta']['mensagens_repetidas_descartadas'] == completo['meta']['mensagens_repetidas_descartadas']


def test_guardas_impedem_chamadas_reais(projeto, monkeypatch):
    import pytest
    m = carregar(os.path.join(projeto, 'scripts', '02_classificar_ia.py'), 'ia_bloqueada')
    monkeypatch.setenv('MRMOTOS_SEM_IA', '1')
    with pytest.raises(RuntimeError, match='bloqueadas'):
        m.chamar_uma(None, 'modelo', None, 'id', 'texto')
    with pytest.raises(RuntimeError, match='bloqueadas'):
        m.enviar_lotes(None, [], 'modelo')
    audio = carregar(os.path.join(projeto, 'scripts', '00_audios.py'))
    with pytest.raises(RuntimeError, match='bloqueadas'):
        audio.transcrever_um(None, 'audio.ogg')


def test_painel_marca_cache_antigo_sem_modificar_classificacao(base_pronta, tmp_path):
    import shutil
    import sintetico
    base = str(tmp_path / 'validade')
    shutil.copytree(base_pronta, base)
    path = os.path.join(base, 'dados', 'conversas_processadas.json')
    cachepath = os.path.join(base, 'dados', 'classificacao_ia.json')
    antes = open(cachepath, 'rb').read()
    d = json.load(open(path, encoding='utf-8'))
    alvo = d['conversas'][0]
    alvo['mensagens'][0]['texto'] += ' alteração posterior'
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False)
    r = sintetico.rodar(base, '03_analisar_conversas.py')
    assert r.returncode == 0, r.stderr
    resultado = json.load(open(os.path.join(base, 'dados', 'analise_completa.json'), encoding='utf-8'))
    estados = {c['chat_id']: c['validade_ia']['estado'] for c in resultado['conversas']}
    assert estados[alvo['chat_id']] == 'desatualizada'
    assert sum(v == 'desatualizada' for v in estados.values()) == 1
    assert open(cachepath, 'rb').read() == antes
