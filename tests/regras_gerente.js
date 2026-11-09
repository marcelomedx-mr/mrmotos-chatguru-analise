// Regras de tela da gestão do gerente e da inteligência comercial (sandbox_painel/gerente.js, spec 019, frentes E e G).
// Os números vêm prontos do servidor e do 03; a tela só escolhe o que mostrar, monta o pedido e confere antes de enviar.
// Rodar com: node tests/regras_gerente.js sandbox_painel/gerente.js sandbox_painel/operacao.js
const assert = require('assert/strict');
const fs = require('fs');
const vm = require('vm');

const contexto = { Array, Object, Set, Map, Number, String, Boolean, Math, Date, JSON, Intl, document: { addEventListener() {} } };
vm.createContext(contexto);
vm.runInContext(fs.readFileSync(process.argv[2], 'utf8'), contexto);
const g = contexto;
const copia = x => JSON.parse(JSON.stringify(x));   // objeto do vm vira objeto daqui (deepEqual compara o protótipo)

// 1. Horário da loja na tela: o que o servidor manda (data.js "horario_loja"); sem ele ou estragado, o de fábrica
{
    const fabrica = copia(g.gerHorarioDaTela(null));
    assert.deepEqual(fabrica.semana, [8, 18]);
    assert.deepEqual(fabrica.sabado, [8, 12]);
    assert.deepEqual(fabrica.dias, { 0: [8, 18], 1: [8, 18], 2: [8, 18], 3: [8, 18], 4: [8, 18], 5: [8, 12], 6: null });
    const servidor = { vigente: { vale_desde: '2026-11-09', semana: [9, 19], sabado: [9, 13], texto: 'seg a qui 9h–19h, sex 9h–20h, sáb 9h–13h',
        dias: { 0: [9, 19], 1: [9, 19], 2: [9, 19], 3: [9, 19], 4: [9, 20], 5: [9, 13], 6: null } }, proxima: null };
    const h = copia(g.gerHorarioDaTela(servidor));
    assert.deepEqual(h.dias[4], [9, 20], 'cada dia com o seu horário');
    assert.deepEqual(h.semana, [9, 19]);
    assert.deepEqual(copia(g.gerHorarioDaTela({ vigente: { dias: { 0: [18, 8] } } })).dias, fabrica.dias, 'dia estragado: o de fábrica inteiro');
    // fora do horário pelo dia de cada um (0 = segunda)
    assert.equal(g.gerForaDoHorario(4, 19, h), false, 'sexta 19h ainda aberto nesse horário');
    assert.equal(g.gerForaDoHorario(3, 19, h), true);
    assert.equal(g.gerForaDoHorario(6, 10, h), true, 'domingo fechado');
    assert.equal(g.gerForaDoHorario(0, 8, h), true, 'antes de abrir');
    assert.equal(g.gerForaDoHorario(null, 10, h), null, 'sem o dia, sem resposta');
}

// 2. Formulário do horário: os 7 dias no formato do servidor ({"0": [8, 18], ..., "6": null}), com o mesmo motivo de recusa
{
    const linhas = [0, 1, 2, 3, 4].map(() => ({ abre: true, de: 8, ate: 18 })).concat([{ abre: true, de: 8, ate: 12 }, { abre: false, de: 8, ate: 12 }]);
    assert.deepEqual(copia(g.gerDiasDoFormulario(linhas)), { dias: { 0: [8, 18], 1: [8, 18], 2: [8, 18], 3: [8, 18], 4: [8, 18], 5: [8, 12], 6: null } });
    const invertido = copia(linhas); invertido[2] = { abre: true, de: 18, ate: 8 };
    assert.match(g.gerDiasDoFormulario(invertido).erro, /Quarta/);
    const domingo = copia(linhas); domingo[6] = { abre: true, de: 8, ate: 12 };
    assert.match(g.gerDiasDoFormulario(domingo).erro, /domingo/i);
    assert.match(g.gerDiasDoFormulario(linhas.map(l => ({ ...l, abre: false }))).erro, /pelo menos um dia/);
    assert.equal(g.gerDiasDoFormulario(linhas.slice(0, 6)).erro, 'Informe os 7 dias da semana.');
}

// 3. Aviso de quentes (operacao.js) com o horário de cada dia: sexta até as 20h, a loja ainda está aberta às 19h
{
    const op = { Array, Object, Set, Map, Number, String, Boolean, Math, Date, JSON, document: { addEventListener() {} } };
    vm.createContext(op);
    vm.runInContext(fs.readFileSync(process.argv[3], 'utf8'), op);
    const sexta19 = new Date(2026, 10, 13, 19, 0);
    const lista = [{ id: 'a', ult_msg_cliente_iso: '2026-11-13T18:30', ultimo_autor: 'lead', prioridade: 'alta' }];
    const fabrica = op.alertasQuentes(lista, sexta19, { refISO: '2026-11-13T19:00' });
    assert.equal(fabrica.aberta, false, 'sem horário próprio: fecha às 18h');
    const horario = copia(g.gerHorarioDaTela({ vigente: { dias: { 0: [8, 18], 1: [8, 18], 2: [8, 18], 3: [8, 18], 4: [8, 20], 5: [8, 12], 6: null } } }));
    assert.equal(op.alertasQuentes(lista, sexta19, { refISO: '2026-11-13T19:00', horario }).aberta, true, 'sexta até as 20h');
    assert.equal(op.alertasQuentes(lista, new Date(2026, 10, 12, 19, 0), { refISO: '2026-11-12T19:00', horario }).aberta, false, 'quinta fecha às 18h');
}

// 4. Folgas: calendário do mês começando na segunda, janela do servidor (60 dias atrás a 1 ano à frente), domingo não conta
{
    const cal = copia(g.gerMesCalendario(2026, 10, ['2026-11-10', '2026-11-11'], '2026-11-08'));
    assert.equal(cal.titulo, 'novembro de 2026');
    assert.equal(cal.semanas[0][0].iso, '2026-10-26', 'a 1ª linha começa na segunda antes do dia 1');
    assert.equal(cal.semanas[0][6].iso, '2026-11-01');
    const dia = iso => cal.semanas.flat().find(d => d.iso === iso);
    assert.equal(dia('2026-11-10').folga, true);
    assert.equal(dia('2026-11-08').hoje, true);
    assert.equal(dia('2026-11-08').editavel, false, 'domingo: a loja fecha');
    assert.equal(dia('2026-11-09').editavel, true);
    assert.equal(dia('2026-10-26').doMes, false);
    assert.ok(cal.semanas.every(s => s.length === 7));
    const longe = copia(g.gerMesCalendario(2026, 7, [], '2026-11-08'));   // agosto: mais de 60 dias atrás
    assert.equal(longe.semanas.flat().find(d => d.iso === '2026-08-03').editavel, false);
    assert.deepEqual(copia(g.gerJanelaFolga('2026-11-08')), { de: '2026-09-09', ate: '2027-11-09' });
    assert.deepEqual(copia(g.gerProximasFolgas(['2026-11-01', '2026-11-20', '2026-11-10'], '2026-11-08')), ['2026-11-10', '2026-11-20']);
}

// 5. Acessos: as mesmas recusas do servidor, para o botão já vir desligado com o motivo
{
    const ana = { vendedor: 'Ana', gerente: false, escopo: 'carteira', ativo: true };
    assert.equal(g.gerPodeMudarAcesso('ana', ana, { eu: 'chefe', euDono: false }).pode, true);
    assert.match(g.gerPodeMudarAcesso('chefe', { gerente: true, ativo: true }, { eu: 'chefe', euDono: false }).motivo, /seu próprio/);
    assert.match(g.gerPodeMudarAcesso('marcelo', { gerente: true, ativo: true }, { eu: 'chefe', euDono: false }).motivo, /dono/);
    assert.match(g.gerPodeMudarAcesso('outro', { gerente: true, ativo: true }, { eu: 'chefe', euDono: false }).motivo, /outro gerente/i);
    assert.equal(g.gerPodeMudarAcesso('outro', { gerente: true, ativo: true }, { eu: 'marcelo', euDono: true }).pode, true);
    assert.equal(g.gerPodeMudarAcesso('chefe', { gerente: true, ativo: false }, { eu: 'chefe', euDono: false }).pode, false, 'outro gerente desligado: só o dono religa');
    assert.equal(g.gerPapelDoLogin(ana), 'Vendedor · vê só os clientes dele');
    assert.equal(g.gerPapelDoLogin({ vendedor: 'Ana', escopo: 'equipe' }), 'Vendedor · vê a loja toda');
    assert.equal(g.gerPapelDoLogin({ gerente: true, escopo: 'equipe' }), 'Gerente');
    assert.equal(g.gerPapelDoLogin({ escopo: 'time' }), 'Sem vendedor ligado · vê só os números do time');
    assert.equal(g.gerSituacaoDoLogin({ ativo: false, desligado_em: '2026-11-07T10:00', desligado_por: 'chefe' }), 'Desligado em 07/11 por chefe');
    assert.equal(g.gerSituacaoDoLogin({ ativo: true, convite_pendente: true }), 'Ligado · ainda não criou a senha');
    assert.deepEqual(copia(g.gerLoginsEmOrdem({ zeca: { ativo: true }, ana: { ativo: false }, bia: { ativo: true } })).map(l => l.login), ['ana', 'bia', 'zeca'],
        'ordem alfabética, nunca por desempenho');
}

// 6. Redistribuir: a prévia em português, por pessoa em ordem alfabética. Revisão adversarial (achado 6): as abertas
// frias ou antigas vão para Sem dono (decisão do dono na spec); as encerradas ficam no histórico de quem saiu
{
    const previa = { vendedor: 'Saiu', para: ['Caio', 'Ana'], total: 3, ficam_sem_dono: 5, encerradas: 2,
        plano: [{ id: 'a', para: 'Caio' }, { id: 'b', para: 'Ana' }, { id: 'c', para: 'Caio' }] };
    const r = copia(g.gerResumoPrevia(previa, n => n));
    assert.deepEqual(r.porPessoa, [{ para: 'Ana', n: 1 }, { para: 'Caio', n: 2 }]);
    assert.equal(r.gravar, 8, 'o botão grava as quentes e as que vão para Sem dono');
    assert.equal(r.texto, '3 conversas quentes vão para: Ana 1, Caio 2. 5 frias ou antigas vão para Sem dono. 2 encerradas ficam no histórico de quem saiu.');
    assert.equal(g.gerResumoPrevia({ ...previa, plano: [], total: 0, ficam_sem_dono: 2, encerradas: 0 }, n => n).texto,
        'Nenhuma conversa quente para dividir. 2 frias ou antigas vão para Sem dono.');
    assert.equal(g.gerResumoPrevia({ ...previa, plano: [], total: 0, ficam_sem_dono: 0, encerradas: 3 }, n => n).texto,
        'Nenhuma conversa quente para dividir. 3 encerradas ficam no histórico de quem saiu.');
    assert.equal(g.gerResumoPrevia({ ...previa, plano: [], total: 0, ficam_sem_dono: 0, encerradas: 0 }, n => n).texto, 'Nenhuma conversa na carteira.');
    assert.equal(g.gerResumoPrevia({ ...previa, plano: [{ id: 'a', para: 'Ana' }], total: 1, ficam_sem_dono: 1, encerradas: 1 }, n => n).texto,
        '1 conversa quente vai para: Ana 1. 1 fria ou antiga vai para Sem dono. 1 encerrada fica no histórico de quem saiu.');
}

// 7. "Atualizar agora": nunca pede o lote pago sem o número que o gerente viu; vigia parada não oferece botão
{
    const base = { vigia: { estado: 'monitorando' }, pode_pedir: true, pedido: { aguardando: null, rodando: null, ultimo: null },
        ia: { limite_sem_confirmar: 500, aguardando_confirmacao: null }, vai_rodar: ['a'], vai_rodar_com_confirmacao: [], nao_roda: ['b'], rodada: {} };
    const pronto = copia(g.gerTelaAtualizar(base));
    assert.equal(pronto.situacao, 'pronto');
    assert.equal(pronto.botao, 'Atualizar agora');
    assert.equal(pronto.confirmar, null);
    assert.deepEqual(copia(g.gerCorpoAtualizar(base, false)), {});
    assert.equal(g.gerCorpoAtualizar(base, true), null, 'sem lote esperando, não há o que confirmar');
    const lote = { ...base, ia: { limite_sem_confirmar: 500, aguardando_confirmacao: 812 } };
    const t = copia(g.gerTelaAtualizar(lote));
    assert.equal(t.situacao, 'confirmar');
    assert.equal(t.confirmar.pendentes, 812);
    assert.match(t.confirmar.texto, /812 conversas/);
    // O que a vigia faz de verdade (revisão adversarial, achado 3): o lote fica preso até o "Sim", nas rodadas automáticas também
    assert.match(t.confirmar.texto, /nenhuma rodada manda esse lote pago, nem as automáticas/);
    assert.match(t.confirmar.texto, /até 500/);
    assert.deepEqual(copia(g.gerCorpoAtualizar(lote, true)), { confirmar_lote: true, pendentes: 812 });
    assert.deepEqual(copia(g.gerCorpoAtualizar(lote, false)), {}, 'atualizar sem confirmar: a IA paga continua esperando');
    assert.equal(g.gerCorpoAtualizar({ ...lote, ia: { aguardando_confirmacao: null, sem_contagem: true } }, true), null);
    const parado = copia(g.gerTelaAtualizar({ ...base, vigia: { estado: 'parado' }, pode_pedir: false }));
    assert.equal(parado.situacao, 'parado');
    assert.equal(parado.botao, null);
    assert.equal(g.gerCorpoAtualizar({ ...base, vigia: { estado: 'parado' }, pode_pedir: false }, false), null);
    // Vigia esperando a trava de outra cópia (ou sem sinal): a tela diz o motivo do servidor e não oferece o botão (achado 7)
    const trava = { ...base, vigia: { estado: 'aguardando_trava' }, pode_pedir: false, motivo_vigia: 'A vigia espera outra cópia liberar a pasta.' };
    const semVigia = copia(g.gerTelaAtualizar(trava));
    assert.equal(semVigia.situacao, 'indisponivel');
    assert.equal(semVigia.texto, 'A vigia espera outra cópia liberar a pasta.');
    assert.equal(semVigia.botao, null);
    assert.equal(g.gerCorpoAtualizar(trava, false), null);
    assert.equal(copia(g.gerTelaAtualizar({ ...trava, ia: { limite_sem_confirmar: 500, aguardando_confirmacao: 812 } })).situacao, 'indisponivel');
    const rodando = copia(g.gerTelaAtualizar({ ...base, pode_pedir: false, pedido: { aguardando: null, rodando: { por: 'chefe', iniciado_em: '2026-11-08T10:15:00' } } }));
    assert.equal(rodando.situacao, 'rodando');
    assert.match(rodando.texto, /10:15/);
    assert.equal(rodando.botao, null);
    const fila = copia(g.gerTelaAtualizar({ ...base, pode_pedir: false, pedido: { aguardando: { por: 'chefe', pedido_em: '2026-11-08T10:20:00' }, rodando: null } }));
    assert.equal(fila.situacao, 'na_fila');
    const ultimo = copia(g.gerTelaAtualizar({ ...base, pedido: { aguardando: null, rodando: null, ultimo: { concluido_em: '2026-11-08T09:40:00', ok: false } } }));
    assert.match(ultimo.ultimo, /09:40/);
    assert.match(ultimo.ultimo, /não terminou/);
}

// 8. Motivo da perda: os 6 códigos do servidor, na ordem da pergunta "Por que perdeu?"
{
    const motivos = copia(vm.runInContext('GER_MOTIVOS_PERDA', contexto));   // const do script: não vira propriedade do contexto
    assert.deepEqual(motivos.map(m => m[0]), ['preco', 'outra_loja', 'credito_negado', 'sem_resposta', 'desistiu', 'outro']);
    assert.equal(g.gerMotivoTexto('outra_loja'), 'Comprou em outra loja');
    assert.equal(g.gerMotivoTexto('inventado'), '');
    assert.equal(g.gerMotivoTexto(undefined), '');
}

// 9. Inteligência: taxa com a amostra, sem esconder a dúvida
{
    assert.equal(g.intelPct(0.037), '3,7%');
    assert.equal(g.intelPct(0.5), '50%');
    assert.equal(g.intelPct(null), '—');
    assert.equal(g.intelDuvida({ pouca_amostra: true, faixa_provavel: [0.01, 0.09], leads: 30 }), 'poucos casos (30): pode ser de 1% a 9%');
    assert.equal(g.intelDuvida({ pouca_amostra: false, faixa_provavel: [0.02, 0.05], leads: 900 }), '');
    assert.equal(g.intelDuvida({ pouca_amostra: true, faixa_provavel: null, decididos: 0 }), 'sem casos ainda');
    const curva = { total: { leads: 2080, vendas: 52 }, comparacao: { de: 'ate5', para: 'mais240', vezes: 2.2, confiavel: false },
        faixas: [{ faixa: 'ate5', rotulo: 'até 5 min' }, { faixa: 'mais240', rotulo: 'mais de 4 h' }] };
    assert.equal(g.intelManchete(curva), 'Quem recebe resposta em até 5 min compra 2,2 vezes mais do que quem espera mais de 4 h. Ainda pode ser acaso: poucos casos.');
    assert.equal(g.intelManchete({ ...curva, comparacao: { ...curva.comparacao, confiavel: true } }),
        'Quem recebe resposta em até 5 min compra 2,2 vezes mais do que quem espera mais de 4 h.');
    assert.equal(g.intelManchete({ ...curva, comparacao: null }), '');
}

// 10. Custo da IA por venda e aviso do orçamento
{
    const c = { mes: '2026-11', brl_min: 31.1, brl_max: 33.4, vendas: 12, por_venda_min: 2.59, por_venda_max: 2.78, orcamento_brl: 100,
        gasto_pct: 0.33, projecao_brl: 116.7, aviso: 'vai_passar' };
    const t = copia(g.intelCusto(c));
    assert.equal(t.gasto, 'R$ 31,10 a R$ 33,40');
    assert.equal(t.porVenda, 'R$ 2,59 a R$ 2,78 por venda');
    assert.equal(t.aviso.nivel, 'atencao');
    assert.equal(t.aviso.texto, 'No ritmo de hoje, o mês fecha em R$ 116,70: passa do orçamento de R$ 100,00.');
    const passou = copia(g.intelCusto({ ...c, aviso: 'passou', brl_min: 104, brl_max: 104 }));
    assert.equal(passou.gasto, 'R$ 104,00');
    assert.equal(passou.aviso.nivel, 'perigo');
    assert.equal(copia(g.intelCusto({ ...c, aviso: null })).aviso, null);
    assert.equal(copia(g.intelCusto({ ...c, vendas: 0, por_venda_min: null, por_venda_max: null })).porVenda, 'sem venda confirmada no mês ainda');
}

// 11. "Hoje às 8h": o gerente recebe o bloco inteiro (loja e cada vendedor); os outros, só a própria lista (itens)
{
    const gerente = { resumo_8h: { dia: '2026-11-08', em: '2026-11-08T08:05', total: 14, loja: [{ id: 'a' }, { id: 'b' }],
        vendedores: { Ana: [{ id: 'a' }] }, total_por_vendedor: { Ana: 3 } } };
    const r = copia(g.intelResumo8h(gerente, { gerente: true }, '2026-11-08'));
    assert.deepEqual(r.itens.map(i => i.id), ['a', 'b']);
    assert.equal(r.total, 14);
    assert.equal(r.velha, false);
    assert.deepEqual(copia(g.intelResumo8h(gerente, { gerente: true, de: 'Ana' }, '2026-11-08')).itens.map(i => i.id), ['a']);
    assert.equal(copia(g.intelResumo8h(gerente, { gerente: true, de: 'Ana' }, '2026-11-08')).total, 3);
    const carteira = { resumo_8h: { dia: '2026-11-07', em: '2026-11-07T08:10', itens: [{ id: 'c' }], total: 1 } };
    const v = copia(g.intelResumo8h(carteira, { gerente: false }, '2026-11-08'));
    assert.deepEqual(v.itens.map(i => i.id), ['c']);
    assert.equal(v.velha, true, 'foto de outro dia');
    const cedo = copia(g.intelResumo8h({ resumo_8h: { dia: '2026-11-08', em: null, itens: [], total: null } }, { gerente: false }, '2026-11-08'));
    assert.equal(cedo.antesDas8, true);
    assert.equal(copia(g.intelResumo8h(null, { gerente: true }, '2026-11-08')), null);
    assert.deepEqual(copia(g.intelVendedoresDoResumo(gerente)), ['Ana'], 'quem tem lista, em ordem alfabética');
}

// 12. Voltas por motivo: o que fazer, em palavras; mais antiga primeiro (nunca por vendedor)
{
    assert.equal(g.intelVoltaTexto({ acao: 'tentar_credito' }), 'Chamar de novo: tentar outro banco ou mais entrada');
    assert.equal(g.intelVoltaTexto({ acao: 'avisar_mais_barata', moto: { nome: 'CG 160', preco: 15900 } }), 'Avisar: entrou CG 160 por R$ 15.900');
    assert.equal(g.intelVoltaTexto({ acao: 'avisar_mais_barata' }), 'Avisar: entrou moto mais barata do modelo');
    assert.equal(g.intelVoltaTexto({ acao: 'ultima_tentativa' }), 'Mandar uma última mensagem com novidade do estoque');
    assert.equal(g.intelVoltaTexto({ acao: 'perguntar_de_novo' }), 'Perguntar se ainda pensa em moto');
    const voltas = [{ id: 'b', perdido_em: '2026-10-02', vendedor: 'Zeca' }, { id: 'a', perdido_em: '2026-09-20', vendedor: 'Ana' }];
    assert.deepEqual(copia(g.intelVoltasEmOrdem(voltas)).map(v => v.id), ['a', 'b']);
}

// 13. Fila "Sem dono": o que a linha mostra, sem nome nem telefone (o servidor nem manda)
{
    const item = { id: 'x', chegou_em: '2026-11-08T07:10', marca: 'Honda', modelo: 'CG 160', canal: 'Instagram', msgs_lead: 3, prioridade: 'alta' };
    const l = copia(g.gerLinhaSemDono(item, '2026-11-08T10:40'));
    assert.equal(l.titulo, 'Honda CG 160');
    assert.equal(l.sub, 'chegou há 3 h • Instagram • 3 mensagens');
    assert.equal(copia(g.gerLinhaSemDono({ id: 'y', chegou_em: '2026-11-05T09:00', modelo: 'N/I', msgs_lead: 1 }, '2026-11-08T10:40')).sub, 'chegou há 3 dias • 1 mensagem');
    assert.equal(copia(g.gerLinhaSemDono({ id: 'y', chegou_em: '2026-11-08T10:35', msgs_lead: 0 }, '2026-11-08T10:40')).titulo, 'Moto não identificada');
    assert.equal(copia(g.gerLinhaSemDono({ id: 'y', chegou_em: '2026-11-08T10:35' }, '2026-11-08T10:40')).sub, 'chegou há 5 min');
    // cliente de quem saiu que escreveu de novo (revisão adversarial, achado 6)
    assert.equal(copia(g.gerLinhaSemDono({ id: 'y', chegou_em: '2026-11-08T10:35', de_quem_saiu: true }, '2026-11-08T10:40')).sub,
        'cliente de quem saiu, escreveu de novo há 5 min');
}

console.log('Regras da gestão do gerente e da inteligência ok');
