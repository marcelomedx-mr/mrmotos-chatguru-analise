// Regras e números da Fase 2 decididos pelo dono (2026-10-16 e 2026-10-17).
// Rodar com: node tests/regras_painel_v2.js sandbox_painel/operacao.js
const assert = require('assert/strict');
const fs = require('fs');
const vm = require('vm');

const contexto = { Array, Object, Set, Map, Number, String, Boolean, Math, Date, document: { addEventListener() {} } };
vm.createContext(contexto);
vm.runInContext(fs.readFileSync(process.argv[2], 'utf8'), contexto);

// 1. Meta do mês (Decisão a): sem meta cadastrada não inventa percentual fictício
{
    assert.equal(typeof contexto.resumoMetaMes, 'function', 'resumoMetaMes deve existir em operacao.js');

    const semMeta1 = contexto.resumoMetaMes(7, {}, '2026-10', 3);
    assert.equal(semMeta1.temMeta, false);
    assert.equal(semMeta1.meta, null);
    assert.equal(semMeta1.percentual, null);
    assert.equal(semMeta1.rotulo, 'Sem meta definida');
    assert.equal(semMeta1.acao, 'Definir meta');

    const semMeta2 = contexto.resumoMetaMes(12, { '2026-10': {} }, '2026-10', 0);
    assert.equal(semMeta2.temMeta, false);
    assert.equal(semMeta2.percentual, null);

    const comMeta = contexto.resumoMetaMes(6, { '2026-10': { loja: 24 } }, '2026-10', 2);
    assert.equal(comMeta.temMeta, true);
    assert.equal(comMeta.meta, 24);
    assert.equal(comMeta.percentual, 25);
    assert.equal(comMeta.rotulo, '6/24 no mês');
    assert.equal(comMeta.acao, null);
}

// 2. Login de carteira (Decisão de 2026-10-16): escopoCarteira === true nunca vê RevendaMais nem fallback SAIDAS
{
    assert.equal(typeof contexto.filtrarVendasRM, 'function', 'filtrarVendasRM deve existir em operacao.js');
    assert.equal(typeof contexto.filtrarDevolucoesRM, 'function', 'filtrarDevolucoesRM deve existir em operacao.js');

    const vendasRM = [{ nome: 'CG 160 FAN', data: '2026-10-02' }];
    const devolucoesRM = [{ nome: 'XRE 300', data: '2026-10-03' }];
    const saidas = [
        { nome: 'BIZ 125', motivo: 'venda', saiu_em: '2026-10-01' },
        { nome: 'FAZER 250', motivo: 'devolucao', saiu_em: '2026-10-02' },
    ];

    assert.deepEqual(Array.from(contexto.filtrarVendasRM(vendasRM, saidas, true)), []);
    assert.deepEqual(Array.from(contexto.filtrarVendasRM([], saidas, true)), []);
    assert.deepEqual(Array.from(contexto.filtrarDevolucoesRM(devolucoesRM, saidas, true)), []);
    assert.deepEqual(Array.from(contexto.filtrarDevolucoesRM([], saidas, true)), []);

    assert.equal(contexto.filtrarVendasRM(vendasRM, saidas, false).length, 1);
    assert.equal(contexto.filtrarVendasRM([], saidas, false).length, 1);
    assert.equal(contexto.filtrarDevolucoesRM(devolucoesRM, saidas, false).length, 1);
    assert.equal(contexto.filtrarDevolucoesRM([], saidas, false).length, 1);
}

// 3. Cartão "Tarefas & fila do dia": mesma base, mesma janela, soma dos 4 itens === total principal, feitasHoje na data de referência
{
    assert.equal(typeof contexto.calcularTarefasFilaDia, 'function', 'calcularTarefasFilaDia deve existir em operacao.js');

    const conversas = [
        { id: 'q1', ultimo_autor: 'lead', prioridade: 'alta', _fora: false, _diasPendente: 2, _estadoCadencia: 'responder' },
        { id: 'f1', ultimo_autor: 'vendedor', prioridade: 'alta', _fora: false, _diasPendente: 3, _estadoCadencia: 'hoje' },
        { id: 'f_antigo_20d', ultimo_autor: 'vendedor', prioridade: 'alta', _fora: false, _diasPendente: 20, _estadoCadencia: 'vencido' },
        { id: 'p1', ultimo_autor: 'lead', prioridade: 'alta', _fora: true, _diasPendente: 1, _estadoCadencia: 'responder' },
        { id: 'm1', ultimo_autor: 'vendedor', prioridade: 'media', _fora: false, _diasPendente: 4, _estadoCadencia: 'futuro', _matchEstoque: true },
        { id: 'm_duplicado_quente', ultimo_autor: 'lead', prioridade: 'alta', _fora: false, _diasPendente: 1, _estadoCadencia: 'responder', _matchEstoque: true },
        { id: 'feita_ref', ultimo_autor: 'vendedor', prioridade: 'alta', _fechado: true },
    ];
    const retomadas = {
        feita_ref: [{ em: '2026-10-03T14:20:00', resultado: 'respondeu' }],
        q1: [{ em: '2026-09-25T10:00:00', resultado: 'sem_resposta' }],
    };

    const res = contexto.calcularTarefasFilaDia(conversas, {
        janela: '7',
        prios: ['alta', 'media'],
        refDiaISO: '2026-10-03',
        retomadas,
        cadencia: c => ({ estado: c._estadoCadencia || 'futuro', retorno: false }),
        diasPendente: (est, c) => c._diasPendente ?? 0,
        querChegou: c => Boolean(c._matchEstoque),
    });

    // Follow-up de 20 dias atrás fica fora quando janela === '7' (sem janela '30' escondida)
    assert.equal(res.followups, 1, 'Follow-up fora da janela de 7 dias não deve entrar');
    assert.equal(res.quentes, 2);
    assert.equal(res.plantao, 1);
    assert.equal(res.match, 1, 'Lead já contado em quentes não duplica em match');

    const somaItens = res.quentes + res.followups + res.plantao + res.match;
    assert.equal(res.totalPendentes, somaItens, 'Total principal deve bater exatamente com a soma dos 4 itens');

    const idsUnicos = new Set([
        ...res.itens.quentes.map(c => c.id),
        ...res.itens.followups.map(c => c.id),
        ...res.itens.plantao.map(c => c.id),
        ...res.itens.match.map(c => c.id),
    ]);
    assert.equal(idsUnicos.size, res.totalPendentes, 'Nenhum lead deve se repetir entre os 4 itens');
    assert.equal(res.feitasHoje, 1, 'Feitas hoje deve usar refDiaISO da base e não o relógio da máquina');
}

// 4. "Conferir N vendas": mesma fonte entre botão do topo e coluna confirmar do Kanban
{
    assert.equal(typeof contexto.contarVendasAConferir, 'function', 'contarVendasAConferir deve existir em operacao.js');
    assert.equal(typeof contexto.listarVendasAConferir, 'function', 'listarVendasAConferir deve existir em operacao.js');

    const fila = [
        { id: 'v1', _vendaStatus: 'sugerida', _fechado: true, prioridade: 'nenhuma', _diasParado: 45, nome: 'Cliente 1' },
        { id: 'v2', _vendaStatus: '', _vendaRM: { nome: 'TITAN 160', data: '2026-10-01' }, _fechado: false, prioridade: 'baixa', _diasParado: 20, nome: 'Cliente 2' },
        { id: 'n1', _vendaStatus: '', _fechado: false, prioridade: 'alta', ultimo_autor: 'lead', nome: 'Cliente 3' },
    ];
    const fnVendaAConferir = c => c._vendaStatus === 'sugerida' || (!c._vendaStatus && Boolean(c._vendaRM));

    const qtdTopo = contexto.contarVendasAConferir(fila, fnVendaAConferir);
    const listaConfirmar = contexto.listarVendasAConferir(fila, fnVendaAConferir);
    const colsKanban = contexto.distribuirFilaKanban(listaConfirmar, 'confirmar', { vendaAConferir: fnVendaAConferir });
    const colConfirmar = colsKanban.find(c => c.key === 'confirmar');

    assert.equal(qtdTopo, 2);
    assert.equal(listaConfirmar.length, qtdTopo);
    assert(colConfirmar, 'Coluna confirmar deve existir no Kanban');
    assert.equal(colConfirmar.total, qtdTopo, 'Contador do topo e coluna confirmar devem ter exatamente a mesma quantidade');
    assert.deepEqual(Array.from(colConfirmar.leads.map(c => c.id)), ['v1', 'v2']);
}

// 5. Kanban (Decisão d): partição estrita (1 coluna por lead, soma === leadsFiltrados.length) e truncamento em 50
{
    assert.equal(typeof contexto.distribuirFilaKanban, 'function', 'distribuirFilaKanban deve existir em operacao.js');

    const leads = [];
    for (let i = 1; i <= 65; i++) {
        leads.push({ id: `ag_${i}`, ultimo_autor: 'lead', prioridade: 'alta' });
    }
    leads.push(
        { id: 'fin_1', ultimo_autor: 'lead', _finReprovado: true },
        { id: 'fol_1', ultimo_autor: 'vendedor', _estado: 'hoje' },
        { id: 'chg_1', ultimo_autor: 'vendedor', _chegou: true },
        { id: 'sem_1', ultimo_autor: 'vendedor', _semAnuncio: true },
        { id: 'est_1', ultimo_autor: 'vendedor', _estoque: true },
        { id: 'cnf_1', ultimo_autor: 'vendedor', _confirmar: true },
        { id: 'esf_1', ultimo_autor: 'vendedor', _estado: 'futuro' },
        { id: ' dual_1', ultimo_autor: 'lead', _finReprovado: true, _chegou: true }, // deve cair em apenas 1 coluna
        { id: 'bxo_1', ultimo_autor: 'vendedor', _baixou: true },
        { id: 'bxo_chg', ultimo_autor: 'vendedor', _baixou: true, _chegou: true },  // chegou vence: 1 coluna só
        { id: 'pos_1', ultimo_autor: 'lead', _posVenda: true },  // comprou e escreveu: pós-venda, não "aguardando"
        { id: 'rec_1', ultimo_autor: 'vendedor', _recontato: true },
        { id: 'rec_fin', ultimo_autor: 'vendedor', _recontato: true, _finReprovado: true }   // crédito: fica em Fin. Reprovado
    );

    const colunas = contexto.distribuirFilaKanban(leads, 'todas', {
        vendaAConferir: c => Boolean(c._confirmar),
        finReprovado: c => Boolean(c._finReprovado),
        querChegou: c => Boolean(c._chegou),
        querBaixou: c => Boolean(c._baixou),
        querPosVenda: c => Boolean(c._posVenda),
        querRecontato: c => Boolean(c._recontato),
        esperaSemAnuncio: c => Boolean(c._semAnuncio),
        perdeuPorFaltaTemAgora: c => Boolean(c._estoque),
        cadencia: c => ({ estado: c._estado || 'futuro' }),
    }, 50);

    const somaTotal = colunas.reduce((acc, col) => acc + col.total, 0);
    assert.equal(somaTotal, leads.length, 'Soma de col.total de todas as colunas deve ser igual a leadsFiltrados.length');

    const todosIds = colunas.flatMap(col => col.leads.map(c => c.id));
    assert.equal(todosIds.length, leads.length);
    assert.equal(new Set(todosIds).size, leads.length, 'Nenhum lead pode se repetir entre colunas');

    const colAguardando = colunas.find(col => col.key === 'aguardando');
    assert(colAguardando);
    assert.equal(colAguardando.total, 65);
    assert.equal(colAguardando.visiveis.length, 50);
    assert.equal(colAguardando.truncado, true);
    assert.equal(colAguardando.avisoTruncado, 'mostrando 50 de 65');
    const colBaixou = colunas.find(col => col.key === 'baixou');
    assert.deepEqual(Array.from(colBaixou.leads, c => c.id), ['bxo_1'], 'baixou o preço tem coluna própria, depois de Chegou');
    assert.deepEqual(Array.from(colunas.find(col => col.key === 'posvenda').leads, c => c.id), ['pos_1'], 'pós-venda tem coluna própria');
    assert.deepEqual(Array.from(colunas.find(col => col.key === 'recontato').leads, c => c.id), ['rec_1'], 'recontato tem coluna própria; crédito negado continua em Fin. Reprovado');
}

// 6. Rótulos e setas (Decisão c + correção "Fechamento ▲ -85%")
{
    assert.equal(typeof contexto.formatarVariacaoSeta, 'function', 'formatarVariacaoSeta deve existir em operacao.js');

    const queda85 = contexto.formatarVariacaoSeta(-85);
    assert.equal(queda85, '▼ 85%');
    assert(!queda85.includes('▲'), 'Valor negativo nunca pode receber seta ▲');
    assert(!queda85.includes('-'), 'Com seta ▼ não deve repetir sinal negativo contraditório');

    const alta20 = contexto.formatarVariacaoSeta(20);
    assert.equal(alta20, '▲ 20%');

    const neutro = contexto.formatarVariacaoSeta(0);
    assert.equal(neutro, '=');
}

// 7. Resumo executivo da aba Atendimento (Command Deck dos vendedores)
{
    assert.equal(typeof contexto.resumoAtendimentoTime, 'function', 'resumoAtendimentoTime deve existir em operacao.js');

    const linhas = [
        { vendedor: 'Carlos Silva', leads: 40, primeiras: 35, t1r: 12, rapido: 0.7, t1rUtil: 4, naoSeguiu: 0.1, proposta: 0.45, vendas: 5, nota: 8.4, quentes: 3, desligado: false },
        { vendedor: 'Ana Souza', leads: 30, primeiras: 28, t1r: 25, rapido: 0.5, t1rUtil: 9, naoSeguiu: 0.2, proposta: 0.30, vendas: 2, nota: 7.6, quentes: 7, desligado: false },
        { vendedor: 'Ex Vendedor', leads: 50, primeiras: 50, t1r: 2, rapido: 0.95, t1rUtil: 1, naoSeguiu: 0.0, proposta: 0.90, vendas: 10, nota: 9.5, quentes: 12, desligado: true },
    ];
    const time = { leads: 70, primeiras: 63, t1r: 18, rapido: 0.61, t1rUtil: 6, naoSeguiu: 0.14, proposta: 0.38, vendas: 7, quentes: 10 };
    // Spec 018: o cartão de qualidade passa da nota da IA para o checklist do time (passos feitos por item), sem líder
    const checklist = { feitos: 30, aplicaveis: 48, conversas: 9,
        itens: { se_apresentou: [2, 6], convidou_visita: [5, 6], pediu_fechamento: [1, 6], fez_follow_up: [0, 0] } };

    const res = contexto.resumoAtendimentoTime(linhas, time, checklist);
    assert.equal(res.atendimento.feitos, 30);
    assert.equal(res.atendimento.aplicaveis, 48);
    assert.equal(res.atendimento.taxa, 63, '30 de 48 passos = 63%');
    assert.equal(res.atendimento.conversas, 9);
    assert.deepEqual(Array.from(res.atendimento.faltam, x => x.item), ['pediu_fechamento', 'se_apresentou', 'convidou_visita'],
        'os passos que o time mais deixa de fazer primeiro; passo que não se aplicou em nenhuma conversa fica de fora');
    assert.equal(res.qualidade, undefined, 'sem a nota da IA no resumo');
    assert.ok(!/proatividade|lider"/.test(JSON.stringify(res.atendimento)), 'sem proatividade e sem líder');
    const vazio = contexto.resumoAtendimentoTime(linhas, time, null);
    assert.equal(vazio.atendimento.taxa, null);
    assert.equal(vazio.atendimento.faltam.length, 0);
    assert.equal(res.velocidade.t1rUtil, 6);
    assert.equal(res.velocidade.pctRapido15m, 61);
    assert.equal(res.conversao.pctProposta, 38);
    assert.equal(res.conversao.pctNaoSeguiu, 14);
    assert.equal(res.carga.quentesTotal, 10, 'Quentes de desligados não entram na carga ativa do time');
    // Sem ranking (decisão do dono de 08/11/2026, spec 019 C): o resumo não escolhe "mais ágil", "maior taxa" nem "mais
    // carregado"; quem tem cliente quente esperando vem em ordem alfabética, sem o desligado
    assert.equal(res.velocidade.maisRapido, undefined, 'sem "Mais ágil"');
    assert.equal(res.conversao.liderProposta, undefined, 'sem "Maior taxa"');
    assert.equal(res.carga.maiorFila, undefined, 'sem "Mais carregado"');
    assert.deepEqual(Array.from(res.carga.vendedoresComQuentes, x => x.vendedor), ['Ana Souza', 'Carlos Silva'].filter(v => linhas.some(l => l.vendedor === v && l.quentes > 0)),
        'ordem alfabética, não pela fila maior');
}

// 7b. Checklist do atendimento (spec 018, R5): cada passo conta para quem fez, pelo roteiro_por_vendedor da conversa;
// o time soma o checklist da conversa inteira. data.js antigo (sem a avaliação): o da conversa vai para quem a atendeu
{
    assert.equal(typeof contexto.checklistConversas, 'function', 'checklistConversas deve existir em operacao.js');
    const conversas = [
        { vendedor_principal: 'Yara Teste', roteiro: { se_apresentou: 1, convidou_visita: 0, pediu_fechamento: null },
          roteiro_por_vendedor: { 'Xavier Teste': { se_apresentou: 'sim' }, 'Yara Teste': { convidou_visita: 'nao' }, _fonte: 'regra' } },
        { vendedor_principal: 'Yara Teste', roteiro: { se_apresentou: 1 },
          roteiro_por_vendedor: { 'Yara Teste': { se_apresentou: 'sim', pediu_fechamento: 'nao', ofereceu_simulacao: 'nao_se_aplica' }, _fonte: 'ia' } },
        { vendedor_principal: 'Xavier Teste', roteiro: { fez_follow_up: 1 } },
        { vendedor_principal: 'Xavier Teste' },
    ];
    const par = (r, i) => Array.from(r.itens[i]);
    const time = contexto.checklistConversas(conversas);
    assert.equal(time.feitos, 3);
    assert.equal(time.aplicaveis, 4);
    assert.equal(time.conversas, 3);
    assert.deepEqual(par(time, 'se_apresentou'), [2, 2]);
    assert.deepEqual(par(time, 'convidou_visita'), [0, 1]);
    const x = contexto.checklistConversas(conversas, 'Xavier Teste');
    assert.equal(x.feitos, 1, 'Xavier fez a apresentação na conversa que a Yara terminou');
    assert.equal(x.aplicaveis, 1, 'o checklist da conversa do Xavier sem roteiro_por_vendedor não vira dele');
    const y = contexto.checklistConversas(conversas, 'Yara Teste');
    assert.equal(y.feitos, 1);
    assert.equal(y.aplicaveis, 3, '"nao_se_aplica" não entra na conta');
    assert.equal(y.conversas, 2);
    assert.equal(contexto.checklistConversas(conversas, '_fonte').aplicaveis, 0);
    const antigo = contexto.checklistConversas(conversas, 'Yara Teste', { porVendedor: false });
    assert.equal(antigo.feitos, 2);
    assert.equal(antigo.aplicaveis, 3);

    // O número de checklist de cada pessoa é só do gerente; o vendedor vê o próprio (e o do time, sem vendedor)
    assert.equal(typeof contexto.checklistVisivel, 'function', 'checklistVisivel deve existir em operacao.js');
    assert.equal(contexto.checklistVisivel('Xavier Teste', { gerente: true, eu: 'Yara Teste' }), true);
    assert.equal(contexto.checklistVisivel('Yara Teste', { gerente: false, eu: 'Yara Teste' }), true);
    assert.equal(contexto.checklistVisivel('Xavier Teste', { gerente: false, eu: 'Yara Teste' }), false, 'nada do colega');
    assert.equal(contexto.checklistVisivel('Xavier Teste', { gerente: false, eu: '' }), false, 'login sem vendedor: só o time');
    assert.equal(contexto.checklistVisivel('', { gerente: false, eu: '' }), false);
}

// 8. Resumo executivo da aba Motos / Produtos (Command Deck)
{
    const modelosAgrupados = [
        { modelo: 'Honda CG 160 Fan', leads: 50, estoque: 8 },
        { modelo: 'Yamaha Fazer 250', leads: 30, estoque: 2 },
        { modelo: 'Honda Biz 125', leads: 20, estoque: 0 },
        { modelo: 'Yamaha Lander 250', leads: 15, estoque: 5 },
    ];
    const estoqueLista = [
        { id: '1', modelo: 'Honda CG 160 Fan', dias: 10, reducao: 0 },
        { id: '2', modelo: 'Honda Biz 125', dias: 5, _chegouAgora: true, reducao: 0 },
        { id: '3', modelo: 'Yamaha Fazer 250', dias: 55, _parada: true, reducao: 500 },
        { id: '4', modelo: 'BMW G 310 GS', dias: 60, reducao: 0 },
    ];
    const saidasLista = [
        { id: '10', modelo: 'Honda CG 160 Fan', motivo: 'venda', dias_estoque: 12 },
    ];
    const giroLista = [
        { modelo: 'Honda CG 160 Fan', giro: 14 },
        { modelo: 'Yamaha Fazer 250', giro: 45 },
        { modelo: 'Honda Biz 125', giro: 8 },
    ];
    const captacaoLinhas = [
        { moto: 'Honda CB 300F Twister', procura: 12, naLoja: 0 },
        { moto: 'Yamaha NMAX 160', procura: 5, naLoja: 1 },
        { moto: 'Suzuki Burgman', procura: 0, naLoja: 0 },
    ];

    const res = contexto.resumoProdutosEstoque(modelosAgrupados, estoqueLista, saidasLista, giroLista, captacaoLinhas);

    // Demanda
    assert.equal(res.demanda.totalModelos, 4);
    assert.equal(res.demanda.totalLeadsComModelo, 115);
    assert.equal(res.demanda.lider.modelo, 'Honda CG 160 Fan');
    assert.equal(res.demanda.top3.length, 3);

    // Sem estoque (gargalo de compra)
    assert.equal(res.semEstoque.totalPerdidos, 15); // 8 + 2 + 5
    assert.equal(res.semEstoque.modelosFaltaCount, 3);
    assert.equal(res.semEstoque.principalFalta.modelo, 'Honda CG 160 Fan');

    // Giro & Saúde do estoque
    assert.equal(res.giro.totalNoSite, 4);
    assert.equal(res.giro.paradasCount, 2); // dias >= 45 (dias 55 e 60)
    assert.equal(res.giro.reduzidasCount, 1);
    assert.equal(res.giro.chegaramCount, 1); // dias 5 (_chegouAgora)
    assert.equal(res.giro.pctSaudavel, 50); // (4 - 2) / 4 = 50%
    assert.equal(res.giro.medianaDiasGiro, 14); // ordenados: 8, 14, 45 -> mediana 14

    // Captação C2B2C
    assert.equal(res.captacao.totalOferecidas, 3);
    assert.equal(res.captacao.comProcuraCount, 2);
    assert.equal(res.captacao.faltamNaLojaCount, 1); // Twister tem procura 12 e naLoja 0
    assert.equal(res.captacao.topMatch.moto, 'Honda CB 300F Twister');
    assert.equal(res.captacao.topMatch.procura, 12);
}

// Modo atendimento (2026-10-19): anda pela fila sem dar a volta. Antes, "‹" no 1º cliente saltava para o último
{
    assert.equal(typeof contexto.indiceVizinho, 'function', 'indiceVizinho deve existir em operacao.js');
    assert.equal(contexto.indiceVizinho(0, -1, 252), null);
    assert.equal(contexto.indiceVizinho(0, 1, 252), 1);
    assert.equal(contexto.indiceVizinho(250, 1, 252), 251);
    assert.equal(contexto.indiceVizinho(251, 1, 252), null);
    assert.equal(contexto.indiceVizinho(0, 1, 0), null);
}

// Card de vendas da Visão Geral acompanha o filtro de período (2026-10-19): barras por dia até 14 dias,
// por semana até 120 dias e por mês acima disso (12 meses no máximo)
{
    const b = (i, f) => Array.from(contexto.baldesDoPeriodo(i, f)).map(x => ({ ...x }));
    const sete = b('2026-10-12', '2026-10-18');
    assert.equal(sete.length, 7);
    assert.deepEqual(sete[0], { ini: '2026-10-12', fim: '2026-10-12', tipo: 'dia' });
    assert.equal(sete[6].fim, '2026-10-18');

    const trinta = b('2026-09-19', '2026-10-18');
    assert.equal(trinta.length, 5);
    assert.ok(trinta.every(x => x.tipo === 'semana'));
    assert.deepEqual(trinta[4], { ini: '2026-10-12', fim: '2026-10-18', tipo: 'semana' });
    assert.equal(trinta[0].ini, '2026-09-19', 'a primeira semana começa no início do filtro, sem passar dele');

    const tudo = b('2025-11-28', '2026-10-18');
    assert.equal(tudo.length, 12);
    assert.ok(tudo.every(x => x.tipo === 'mes'));
    assert.deepEqual(tudo[0], { ini: '2025-11-28', fim: '2025-11-30', tipo: 'mes' });
    assert.deepEqual(tudo[11], { ini: '2026-10-01', fim: '2026-10-18', tipo: 'mes' });
    assert.equal(b('2024-01-01', '2026-10-18').length, 12, 'no máximo os 12 meses mais recentes');
    assert.equal(b('2026-02-01', '2026-02-28').filter(x => x.tipo === 'semana').length, 4);

    assert.equal(b('', '2026-10-18').length, 0);
    assert.equal(b('2026-10-19', '2026-10-18').length, 0);
}

// Período anterior das comparações ▲▼ (2026-10-19): mesmo tamanho logo antes; em "Este mês", o mesmo trecho do mês anterior
{
    const ant = (i, f, m) => ({ ...contexto.intervaloAnterior(i, f, m) });
    assert.deepEqual(ant('2026-10-12', '2026-10-18', '7'), { ini: '2026-10-05', fim: '2026-10-11' });
    assert.deepEqual(ant('2026-10-01', '2026-10-18', 'mes'), { ini: '2026-09-01', fim: '2026-09-18' });
    assert.deepEqual(ant('2026-03-01', '2026-03-31', 'mes'), { ini: '2026-02-01', fim: '2026-02-28' }, 'mês anterior mais curto vai até o fim dele');
    assert.deepEqual(ant('2026-01-01', '2026-01-10', 'mes'), { ini: '2025-12-01', fim: '2025-12-10' }, 'janeiro compara com dezembro do ano anterior');
    assert.equal(contexto.intervaloAnterior('', '2026-10-18', 'mes'), null);
}

// Fila de Oportunidades segue o período do topo pela última mensagem (2026-10-19; antes ignorava o período)
{
    const lead = (ultima, primeira = '2025-12-01T10:00') => ({ ultima_msg_iso: ultima, primeira_msg_iso: primeira });
    assert.equal(contexto.ultimaMsgNoPeriodo(lead('2026-10-17T15:00'), '2026-10-12', ''), true, 'conversou na semana');
    assert.equal(contexto.ultimaMsgNoPeriodo(lead('2026-10-17T15:00', '2025-01-05T09:00'), '2026-10-12', ''), true,
        'primeiro contato antigo não tira da fila quem voltou a escrever');
    assert.equal(contexto.ultimaMsgNoPeriodo(lead('2026-09-30T15:00'), '2026-10-12', ''), false);
    assert.equal(contexto.ultimaMsgNoPeriodo(lead('2026-10-17T15:00'), '2026-10-01', '2026-10-10'), false, 'respeita a data final');
    assert.equal(contexto.ultimaMsgNoPeriodo(lead('2020-01-01T00:00'), '', ''), true, '"Tudo" mostra a fila inteira');
    assert.equal(contexto.ultimaMsgNoPeriodo({ primeira_msg_iso: '2026-10-15T08:00' }, '2026-10-12', ''), true, 'sem última, usa a primeira');
}

// Resumo da aba Funil & Gargalos (2026-10-19)
{
    const ORDEM = ['sem_atendimento', 'primeiro_contato', 'sondagem', 'simulacao', 'proposta', 'negociacao', 'fechamento'];
    const grupos = { silencio: new Set(['SEM_RESPOSTA_LEAD', 'VEND_NAO_SEGUIU']), dinheiro: new Set(['PRECO_ALTO', 'FIN_REPROVADO']) };
    const c = (funil, gargalo_cod, extra = {}) => ({ funil, gargalo_cod, ...extra });
    const conversas = [
        c('sem_atendimento', 'SEM_RESPOSTA_VEND'),
        c('primeiro_contato', 'SEM_RESPOSTA_LEAD'),
        c('sondagem', 'SEM_RESPOSTA_LEAD'),
        c('sondagem', 'PRECO_ALTO'),
        c('proposta', 'FIN_REPROVADO', { fin_tentou: true, fin_aprovado: false, financeira: 'Banco Alfa' }),
        c('proposta', 'SEM_ESTOQUE', { fin_tentou: true, fin_aprovado: true, financeira: 'Alfa' }),
        c('negociacao', 'VEND_NAO_SEGUIU', { fin_tentou: true, fin_aprovado: true, financeira: 'alfa financeira' }),
        c('fechamento', 'VENDA_FECHADA', { fin_tentou: true, fin_aprovado: true, financeira: 'Beta' }),
    ];
    const r = contexto.resumoFunil(conversas, ORDEM, grupos);
    assert.equal(r.total, 8);
    assert.equal(r.semAtendimento, 1);
    assert.deepEqual(Array.from(r.etapas, e => e.n), [7, 6, 4, 4, 2, 1], 'cumulativo: quem chegou na etapa ou além');
    assert.equal(r.proposta, 4);
    assert.equal(r.pctProposta, 0.5);
    assert.equal(r.fechamento, 1);
    assert.equal(r.maiorQueda.etapa, 'negociacao', 'proposta→negociação e negociação→fechamento perdem 50%; no empate, vale a primeira');
    assert.equal(r.maiorQueda.queda, 0.5);
    assert.equal(r.perdas.total, 7, 'venda fechada não é perda');
    assert.equal(r.perdas.motivos[0].cod, 'SEM_RESPOSTA_LEAD');
    assert.equal(r.perdas.silencio, 3);
    assert.equal(r.perdas.dinheiro, 2);
    assert.equal(r.perdas.estoque, 1);
    assert.equal(r.perdas.outros, 1);
    assert.equal(r.financiamento.tentou, 4);
    assert.equal(r.financiamento.taxa, 0.75);
    assert.equal(r.financiamento.melhor.decididos, 3, '"Banco Alfa", "Alfa" e "alfa financeira" são o mesmo banco');
    assert.equal(Math.round(r.financiamento.melhor.taxa * 100), 67);
    assert.equal(contexto.resumoFunil([], ORDEM, grupos).financiamento.taxa, null);
}

// Nome do contato sem letras (".", emoji, número) não vira saudação nem título (2026-10-19: aparecia "A moto que . procurou")
{
    assert.equal(contexto.primeiroNome({ nome: 'Rafael Souza' }), 'Rafael');
    assert.equal(contexto.primeiroNome({ nome: '  João  ' }), 'João');
    assert.equal(contexto.primeiroNome({ nome: '.' }), '');
    assert.equal(contexto.primeiroNome({ nome: '5562999990000' }), '');
    assert.equal(contexto.primeiroNome({ nome: '🏍️ Carlos' }), '', 'primeira palavra sem letra');
    assert.equal(contexto.primeiroNome({}), '');
}

// Raio-X do cliente (detalhesV3) nunca dentro de <dl>: a grade de rótulo/valor espremia os blocos
// em 34 px, uma palavra por linha (ficha e Modo atendimento, 2026-10-19)
{
    const pasta = require('path').dirname(process.argv[2]);
    const app = require('./fonte_do_painel').fonteDoPainel(require('path').join(pasta, 'app.js'));   // app.js e telas
    const html = fs.readFileSync(require('path').join(pasta, 'index.html'), 'utf8');
    assert.ok(!/<dl[^>]*>\s*\$\{detalhesV3\(/.test(app), 'detalhesV3 não pode ser posto dentro de <dl>');
    assert.ok(!/<dl[^>]*id="mIaV3"/.test(html), 'a ficha recebe detalhesV3 num <div>, não num <dl>');
    const corpo = app.slice(app.indexOf('function detalhesV3('), app.indexOf('function alternativasCreditoHTML('));
    assert.ok(!/<dt>/.test(corpo), 'detalhesV3 não gera <dt>/<dd>');

    // Um número por nome (decisão de 2026-10-19): a fila abre em "Fila de hoje", alta + média, até 7 dias —
    // os mesmos parâmetros do cartão Tarefas — e "Quentes" usa a mesma janela de 7 dias
    assert.ok(/<option value="fila_hoje" selected>/.test(html), 'a fila abre em "Fila de hoje"');
    assert.ok(/<option value="alta,media" selected>/.test(html), 'prioridade padrão da fila: alta + média');
    assert.ok(/<select id="oppJanela">[\s\S]*?<option value="7" selected>/.test(html), 'janela padrão da fila: 7 dias');
    assert.ok(/tarefasDaFila\(filaDaTela\(\), \{ janela: janelaFila, prios: \['alta', 'media'\] \}\)/.test(app), 'o cartão usa a mesma função da fila');
    assert.ok(/grupo: 'aguardando', prios: \['alta'\], janela: '7'/.test(app), 'Quentes: alta, até 7 dias');
}

// Quadro de metas (decisão de 2026-10-20): vendas vêm do RevendaMais, pelo período do filtro do topo, e o
// nome do vendedor no RevendaMais (outro cadastro) é ligado ao vendedor do painel pelo nome
{
    const curto = n => n.replace('Supervisão de Vendas - ', '').replace(' Vendedor', '');
    const painel = ['ALINY GONÇALVES', 'Supervisão de Vendas - Diogo Henrique', 'Mateus Vendedor', 'Marcelo', 'Marcelo Souza'];
    const lig = nome => contexto.vendedorDoPainelPeloRM(nome, painel, curto);
    assert.equal(lig('Aliny Goncalves'), 'ALINY GONÇALVES', 'sem acento e sem caixa');
    assert.equal(lig('Diogo'), 'Supervisão de Vendas - Diogo Henrique', 'só o primeiro nome, único no painel');
    assert.equal(lig('Mateus Ribeiro'), 'Mateus Vendedor', 'primeiro nome único no painel');
    assert.equal(lig('Marcelo Souza'), 'Marcelo Souza', 'nome inteiro vence o primeiro nome repetido');
    assert.equal(lig('Marcelo Lima'), null, 'dois Marcelos no painel: não adivinha');
    assert.equal(lig('Fulano'), null);
    assert.equal(lig(null), null);

    const vendas = [
        { data: '2026-09-30', vendedor: 'Aliny Goncalves' },
        { data: '2026-10-01', vendedor: 'Aliny Goncalves' },
        { data: '2026-10-05', vendedor: 'Diogo' },
        { data: '2026-10-07', vendedor: 'Fulano' },
        { data: '2026-10-08', vendedor: null },
        { data: '2026-10-21', vendedor: 'Diogo' },
    ];
    const r = contexto.vendasRMPorVendedor(vendas, painel, '2026-10-01', '2026-10-20', curto);
    assert.equal(r.total, 4, 'só as vendas dentro do período');
    assert.equal(r.porVendedor['ALINY GONÇALVES'], 1);
    assert.equal(r.porVendedor['Supervisão de Vendas - Diogo Henrique'], 1);
    assert.equal(r.semCadastro.Fulano, 1, 'vendedor do RevendaMais sem par no painel fica com o nome de lá');
    assert.equal(r.semVendedor, 1);
    assert.equal(contexto.vendasRMPorVendedor(vendas, painel, '', '', curto).total, 6, 'sem período: toda a base');

    // A meta é mensal: % e ritmo só quando o período é um mês a partir do dia 1
    const esteMes = contexto.janelaDaMeta('2026-10-01', '', '2026-10-20');
    assert.equal(esteMes.mes, '2026-10');
    assert.equal(esteMes.comparaMeta, true);
    assert.equal(esteMes.ritmo(10), 16, '10 vendas em 20 dias de 31 → 16');
    const mesFechado = contexto.janelaDaMeta('2026-09-01', '2026-09-30', '2026-10-20');
    assert.equal(mesFechado.mes, '2026-09');
    assert.equal(mesFechado.comparaMeta, true);
    assert.equal(mesFechado.ritmo(12), 12, 'mês encerrado: ritmo é o total');
    const seteDias = contexto.janelaDaMeta('2026-10-14', '', '2026-10-20');
    assert.equal(seteDias.mes, '2026-10');
    assert.equal(seteDias.comparaMeta, false, '7 dias não se compara com meta mensal');
    assert.equal(contexto.janelaDaMeta('', '', '2026-10-20').comparaMeta, false, 'toda a base');
    assert.equal(contexto.janelaDaMeta('2026-09-01', '2026-10-20', '2026-10-20').comparaMeta, false, 'mais de um mês');
}

// Baixou o preço (2026-10-21): a última mudança de preço da moto foi para baixo, nos últimos 7 dias, e o
// cliente que pediu o modelo está parado desde antes da baixa (ainda não sabe). Quem achou caro vem primeiro.
{
    assert.equal(typeof contexto.baixaRecente, 'function', 'baixaRecente deve existir em operacao.js');
    assert.equal(typeof contexto.quemAvisarBaixa, 'function', 'quemAvisarBaixa deve existir em operacao.js');
    const hoje = '2026-10-21';
    const fazer = { url: 'fazer', precos: [['2026-09-30', 19900], ['2026-10-18', 18500]] };
    const b = contexto.baixaRecente(fazer, hoje);
    assert.deepEqual({ ...b }, { dia: '2026-10-18', de: 19900, para: 18500, valor: 1400 });
    assert.equal(contexto.baixaRecente({ precos: [['2026-09-01', 20000], ['2026-10-11', 19000]] }, hoje), null, 'baixa de 10 dias atrás não é novidade');
    assert.equal(contexto.baixaRecente({ precos: [['2026-09-01', 20000], ['2026-10-14', 19000]] }, hoje).valor, 1000, 'exatamente 7 dias ainda conta');
    assert.equal(contexto.baixaRecente({ precos: [['2026-10-01', 18000], ['2026-10-20', 18900]] }, hoje), null, 'subiu: não avisa');
    assert.equal(contexto.baixaRecente({ precos: [['2026-10-20', 18000]] }, hoje), null, 'só um preço: nada mudou');
    assert.equal(contexto.baixaRecente({ preco: 18000 }, hoje), null, 'sem histórico');
    const duas = contexto.baixaRecente({ precos: [['2026-09-01', 22000], ['2026-10-02', 21000], ['2026-10-19', 20000]] }, hoje);
    assert.equal(duas.de, 21000, 'vale a última baixa, comparada com o preço logo antes dela');
    assert.equal(duas.valor, 1000);
    assert.equal(contexto.baixaRecente({ precos: [['2026-10-18', 19900], ['2026-10-19', 'x']] }, hoje), null, 'preço inválido');

    const cbr = { url: 'cbr', precos: [['2026-10-01', 30000]] };
    const conversas = [
        { id: 'parado', ultima_msg_iso: '2026-10-10T15:00:00', _estoque: [fazer] },
        { id: 'caro', ultima_msg_iso: '2026-10-05T09:00:00', gargalo_cod: 'PRECO_ALTO', _estoque: [fazer] },
        { id: 'parcela', ultima_msg_iso: '2026-10-12T09:00:00', objecao: 'parcela', _estoque: [cbr, fazer] },
        { id: 'ja_sabe', ultima_msg_iso: '2026-10-18T10:00:00', _estoque: [fazer] },   // falou no dia da baixa
        { id: 'comprou', ultima_msg_iso: '2026-10-01T10:00:00', _estoque: [fazer], _bloq: true },
        { id: 'sem_baixa', ultima_msg_iso: '2026-10-01T10:00:00', _estoque: [cbr] },
        { id: 'sem_estoque', ultima_msg_iso: '2026-10-01T10:00:00' },
    ];
    const lista = contexto.quemAvisarBaixa(conversas, hoje, c => !c._bloq);
    assert.deepEqual(Array.from(lista, x => x.c.id), ['parcela', 'caro', 'parado'],
        'achou caro (preço ou parcela) primeiro; depois quem falou por último mais recentemente');
    assert.equal(lista[0].it, fazer, 'a moto que baixou, não a primeira do estoque');
    assert.equal(lista[0].achouCaro, true);
    assert.equal(lista[2].achouCaro, false);
    assert.equal(lista[1].baixa.valor, 1400);
    assert.equal(contexto.quemAvisarBaixa([], hoje, () => true).length, 0);
}

// Aviso de cliente quente sem resposta (2026-10-21): só com a loja aberta, só quem escreveu hoje, espera contada da
// mensagem ou da abertura (o que vier depois), a partir de 15 min; maior espera primeiro; diz a idade da base.
{
    assert.equal(typeof contexto.alertasQuentes, 'function', 'alertasQuentes deve existir em operacao.js');
    const horario = { semana: [8, 18], sabado: [8, 12] };
    const terca = (h, m) => new Date(2026, 9, 20, h, m);   // terça-feira, 20/10/2026
    const lista = [
        { id: 'meia_hora', ultimo_autor: 'lead', ult_msg_cliente_iso: '2026-10-20T10:00' },
        { id: 'recente', ultimo_autor: 'lead', ult_msg_cliente_iso: '2026-10-20T10:20' },
        { id: 'cedo', ultimo_autor: 'lead', ult_msg_cliente_iso: '2026-10-20T07:40' },
        { id: 'ontem', ultimo_autor: 'lead', ult_msg_cliente_iso: '2026-10-19T17:50' },
        { id: 'respondido', ultimo_autor: 'vendedor', ult_msg_cliente_iso: '2026-10-20T09:00' },
        { id: 'quinze', ultimo_autor: 'lead', ult_msg_cliente_iso: '2026-10-20T10:15' },
        { id: 'sem_data', ultimo_autor: 'lead' },
    ];
    const r = contexto.alertasQuentes(lista, terca(10, 30), { refISO: '2026-10-20T10:05', horario, limiteMin: 15 });
    assert.deepEqual(Array.from(r.itens, x => x.c.id), ['cedo', 'meia_hora', 'quinze'], 'maior espera primeiro; 15 min exatos já avisam');
    assert.equal(r.itens[0].esperaMin, 150, 'quem escreveu antes de abrir conta da abertura (8h)');
    assert.equal(r.itens[1].esperaMin, 30);
    assert.equal(r.baseMin, 25, 'idade da base: minutos desde a última mensagem exportada');
    assert.equal(r.aberta, true);

    const noite = contexto.alertasQuentes(lista, terca(19, 0), { refISO: '2026-10-20T10:05', horario });
    assert.equal(noite.aberta, false);
    assert.equal(noite.itens.length, 0, 'loja fechada: não avisa');
    assert.equal(contexto.alertasQuentes(lista, new Date(2026, 9, 25, 10, 30), { horario }).itens.length, 0, 'domingo: fechado');

    const sabado = [{ id: 'sab', ultimo_autor: 'lead', ult_msg_cliente_iso: '2026-10-24T10:30' }];
    assert.equal(contexto.alertasQuentes(sabado, new Date(2026, 9, 24, 11, 0), { horario }).itens.length, 1, 'sábado de manhã');
    assert.equal(contexto.alertasQuentes(sabado, new Date(2026, 9, 24, 12, 30), { horario }).itens.length, 0, 'sábado depois das 12h');
    assert.equal(contexto.alertasQuentes([], terca(10, 30), { horario }).baseMin, null, 'sem base, sem idade');

    // Cada origem tem o seu "até" (2026-11-01): com o ChatGuru exportado ontem e o SellFlux lido agora, a idade da base
    // de um cliente do Instagram é a da leitura do SellFlux, não a da exportação de ontem
    const meta = { data_referencia_iso: '2026-10-19T18:40', chatguru_ate: '2026-10-19T18:40',
                   sellflux_ate: '2026-10-20T10:20', ultima_atividade_iso: '2026-10-20T10:20' };
    const refDe = c => contexto.referenciaDaConversa(c, meta);
    const instagram = [{ id: 'sf_1', ultimo_autor: 'lead', ult_msg_cliente_iso: '2026-10-20T10:00' }];
    const soInstagram = contexto.alertasQuentes(instagram, terca(10, 30), { refISO: refDe, horario });
    assert.equal(soInstagram.itens.length, 1);
    assert.equal(soInstagram.baseMin, 10, 'cliente do Instagram: base de 10 min (leitura do SellFlux)');
    assert.equal(soInstagram.baseISO, '2026-10-20T10:20');
    const misturado = contexto.alertasQuentes(instagram.concat([{ id: 'zap', ultimo_autor: 'lead', ult_msg_cliente_iso: '2026-10-20T09:00' }]),
                                              terca(10, 30), { refISO: refDe, horario });
    assert.equal(misturado.baseISO, '2026-10-19T18:40', 'com um cliente do WhatsApp no aviso vale a base mais velha');
    assert.equal(contexto.alertasQuentes([], terca(10, 30), { refISO: refDe, horario }).baseMin, null, 'ninguém no aviso, sem idade');
}

// Visões "do dia" com o SellFlux (2026-11-01): cada origem conta pelo seu "até" e o dia da base vai do mais antigo (o
// do ChatGuru, data_referencia_iso) ao mais novo (ultima_atividade_iso), sem esconder o que veio depois da exportação
{
    const meta = { data_referencia_iso: '2026-10-31T18:40', chatguru_ate: '2026-10-31T18:40',
                   sellflux_ate: '2026-11-01T10:20', ultima_atividade_iso: '2026-11-01T10:20' };
    assert.deepEqual({ ...contexto.intervaloDoDia(meta) }, { de: '2026-10-31', ate: '2026-11-01' });
    assert.equal(contexto.referenciaDaConversa({ id: 'sf_9' }, meta), '2026-11-01T10:20');
    assert.equal(contexto.referenciaDaConversa({ id: '5511' }, meta), '2026-10-31T18:40');
    // data.js de antes (sem sellflux_ate): o SellFlux usa a última atividade
    assert.equal(contexto.referenciaDaConversa({ id: 'sf_9' }, { ...meta, sellflux_ate: undefined }), '2026-11-01T10:20');
    // uma origem só, ou o SellFlux parado antes da exportação do ChatGuru: um dia só
    assert.deepEqual({ ...contexto.intervaloDoDia({ data_referencia_iso: '2026-10-31T18:40', ultima_atividade_iso: '2026-10-31T18:40' }) },
                     { de: '2026-10-31', ate: '2026-10-31' });
    assert.deepEqual({ ...contexto.intervaloDoDia({ data_referencia_iso: '2026-10-31T18:40' }) }, { de: '2026-10-31', ate: '2026-10-31' });
    assert.deepEqual({ ...contexto.intervaloDoDia({}) }, { de: '', ate: '' });

    // Retomadas "feitas" do cartão Tarefas & Fila do Dia: as do dia do ChatGuru e as do dia do SellFlux
    const retomadas = { a: [{ em: '2026-10-31T19:00:00' }], b: [{ em: '2026-11-01T09:00:00' }], c: [{ em: '2026-10-30T12:00:00' }] };
    const todas = [{ id: 'a' }, { id: 'b' }, { id: 'c' }];
    const dia = contexto.intervaloDoDia(meta);
    const comIntervalo = contexto.calcularTarefasFilaDia([], { refDiaISO: dia.de, refAteISO: dia.ate, retomadas, conversasTodas: todas });
    assert.equal(comIntervalo.feitasHoje, 2, 'o dia do ChatGuru e o do SellFlux contam; o anterior não');
    assert.equal(comIntervalo.refAteISO, '2026-11-01');
    const semIntervalo = contexto.calcularTarefasFilaDia([], { refDiaISO: dia.de, retomadas, conversasTodas: todas });
    assert.equal(semIntervalo.feitasHoje, 1, 'sem refAteISO: só o dia da referência, como antes');
}

// Pós-venda e recompra (2026-10-21): 3 contatos a partir da data da compra, cada um na sua janela; etapa feita
// quando há registro de contato a partir do 1º dia da janela; janela vencida não volta.
{
    assert.equal(typeof contexto.etapaPosVenda, 'function', 'etapaPosVenda deve existir em operacao.js');
    assert.equal(typeof contexto.quemPosVenda, 'function', 'quemPosVenda deve existir em operacao.js');
    const venda = '2026-10-10';
    const etapa = (hoje, regs = []) => { const e = contexto.etapaPosVenda(venda, regs, hoje); return e && e.etapa.id; };
    assert.equal(etapa('2026-10-16'), null, '6 dias: cedo');
    assert.equal(etapa('2026-10-17'), 'satisfacao', '7 dias: satisfação e avaliação');
    assert.equal(etapa('2026-10-30'), 'satisfacao', '20 dias: ainda na janela');
    assert.equal(etapa('2026-10-31'), null, '21 dias: janela da satisfação passou');
    assert.equal(etapa('2026-10-19', [{ em: '2026-10-18T10:00' }]), null, 'contato feito na janela');
    assert.equal(etapa('2026-10-19', [{ em: '2026-10-10T15:00', resultado: 'comprou' }]), 'satisfacao', 'o registro da compra não conta');
    assert.equal(etapa('2026-11-09', [{ em: '2026-10-18T10:00' }]), 'indicacao', '30 dias: indicação, mesmo com a satisfação feita');
    assert.equal(etapa('2026-12-08'), 'indicacao', '59 dias');
    assert.equal(etapa('2026-12-09'), null, '60 dias: passou');
    assert.equal(etapa('2027-10-10'), 'troca', '12 meses: oferta de troca');
    assert.equal(etapa('2028-10-09'), 'troca', '730 dias');
    assert.equal(etapa('2028-10-10'), null, 'mais de 24 meses');
    assert.equal(etapa('2027-11-01', [{ em: '2027-10-20T09:00' }]), null, 'troca oferecida: não repete');
    assert.equal(contexto.etapaPosVenda(null, [], '2026-10-17'), null, 'sem data da compra');
    const e = contexto.etapaPosVenda(venda, [], '2026-10-20');
    assert.equal(e.dias, 10);
    assert.equal(e.inicio, '2026-10-17');

    const conversas = [
        { id: 'troca', _venda: '2025-10-01' },
        { id: 'indic', _venda: '2026-09-15' },
        { id: 'satis_nova', _venda: '2026-10-12' },
        { id: 'satis_velha', _venda: '2026-10-03' },
        { id: 'sem_compra' },
        { id: 'feita', _venda: '2026-10-05', _regs: [{ em: '2026-10-13T11:00' }] },
    ];
    const lista = contexto.quemPosVenda(conversas, '2026-10-20', c => c._venda || null, c => c._regs || []);
    assert.deepEqual(Array.from(lista, x => x.c.id), ['satis_velha', 'satis_nova', 'indic', 'troca'],
        'satisfação primeiro (é a que vence antes), depois indicação e troca; na mesma etapa, a compra mais antiga');
    assert.equal(lista[0].etapa.id, 'satisfacao');
    assert.equal(lista[3].dias, 384);
}

// Recontato por motivo de perda (2026-10-21): financiamento reprovado (30 a 45 dias parado), só pesquisando (60 a 120)
// e desistiu por falta quando chega moto parecida (parado desde antes da chegada); uma vez por janela.
{
    assert.equal(typeof contexto.recontatoPorPerda, 'function', 'recontatoPorPerda deve existir em operacao.js');
    assert.equal(typeof contexto.quemRecontatar, 'function', 'quemRecontatar deve existir em operacao.js');
    const hoje = '2026-10-21';
    const motivo = (c, op) => { const r = contexto.recontatoPorPerda(c, hoje, op); return r && r.motivo; };
    const fin = d => ({ gargalo_cod: 'FIN_REPROVADO', ultima_msg_iso: d + 'T10:00:00' });
    assert.equal(motivo(fin('2026-09-22')), null, '29 dias: cedo');
    assert.equal(motivo(fin('2026-09-21')), 'fin', '30 dias: tentar de novo');
    assert.equal(motivo(fin('2026-09-06')), 'fin', '45 dias');
    assert.equal(motivo(fin('2026-09-05')), null, '46 dias: passou');
    assert.equal(motivo(fin('2026-09-21'), { registros: [{ em: '2026-10-21T09:00' }] }), null, 'recontato feito');
    assert.equal(motivo(fin('2026-09-21'), { registros: [{ em: '2026-09-21T11:00', resultado: 'fin_negado' }] }), 'fin',
        'o registro do crédito negado, no dia da conversa, não conta');
    const pesq = d => ({ gargalo_cod: 'APENAS_CONSULTA', ultima_msg_iso: d + 'T10:00:00' });
    assert.equal(motivo(pesq('2026-08-23')), null, '59 dias');
    assert.equal(motivo(pesq('2026-08-22')), 'pesquisando', '60 dias');
    assert.equal(motivo(pesq('2026-06-23')), 'pesquisando', '120 dias');
    assert.equal(motivo(pesq('2026-06-22')), null, '121 dias: velho demais');
    const falta = { gargalo_cod: 'SEM_ESTOQUE', ultima_msg_iso: '2026-09-30T10:00:00' };
    const parecida = { it: { nome: 'HONDA CB 300F TWISTER' }, desde: '2026-10-18' };
    assert.equal(motivo(falta), null, 'sem moto parecida, nada a oferecer');
    assert.equal(motivo(falta, { parecida }), 'parecida');
    assert.equal(contexto.recontatoPorPerda(falta, hoje, { parecida }).it.nome, 'HONDA CB 300F TWISTER');
    assert.equal(motivo({ ...falta, ultima_msg_iso: '2026-10-19T10:00:00' }, { parecida }), null, 'falou depois da chegada: já pode saber');
    assert.equal(motivo(falta, { parecida, registros: [{ em: '2026-10-19T10:00' }] }), null, 'avisado depois da chegada');
    assert.equal(motivo({ gargalo_cod: 'PRECO_ALTO', ultima_msg_iso: '2026-09-21T10:00:00' }), null, 'outro motivo: não entra');

    const conversas = [
        { id: 'pesq', ...pesq('2026-08-01') },
        { id: 'fin_novo', ...fin('2026-09-20') },
        { id: 'fin_velho', ...fin('2026-09-08') },
        { id: 'falta', ...falta },
        { id: 'bloq', ...fin('2026-09-20'), _bloq: true },
    ];
    const lista = contexto.quemRecontatar(conversas, hoje, c => !c._bloq, c => c.id === 'falta' ? parecida : null, () => []);
    assert.deepEqual(Array.from(lista, x => x.c.id), ['falta', 'fin_velho', 'fin_novo', 'pesq'],
        'moto parecida primeiro (oferta concreta), depois crédito e pesquisa; no mesmo motivo, o mais perto de vencer');
    assert.equal(lista[1].dias, 43);
}

// Onde investir em anúncio (2026-10-21): conversão por canal com venda real, só de compradores com 21+ dias desde o
// 1º contato; selo só quando a diferença para a média é confiável (Wilson 95%). E, por moto, cliques por visita no site.
{
    assert.equal(typeof contexto.faixaWilson, 'function', 'faixaWilson deve existir em operacao.js');
    assert.equal(typeof contexto.conversaoPorCanal, 'function', 'conversaoPorCanal deve existir em operacao.js');
    assert.equal(typeof contexto.sugestaoAnuncioMoto, 'function', 'sugestaoAnuncioMoto deve existir em operacao.js');
    const [mn, mx] = contexto.faixaWilson(50, 100);
    assert(Math.abs(mn - 0.404) < 0.001 && Math.abs(mx - 0.596) < 0.001);
    assert.deepEqual(Array.from(contexto.faixaWilson(0, 0)), [0, 1]);

    const hoje = '2026-10-21';
    const lead = (canal, primeiro, compra, tipo = 'compra') => ({ canal, primeira_msg_iso: primeiro + 'T10:00:00', tipo_negocio: tipo, _compra: compra });
    const conversas = [];
    for (let i = 0; i < 100; i++) conversas.push(lead('Instagram', '2026-08-01', i < 30 ? '2026-08-20' : null));   // 30%
    for (let i = 0; i < 100; i++) conversas.push(lead('Site', '2026-08-01', i < 5 ? '2026-08-10' : null));        // 5%
    for (let i = 0; i < 10; i++) conversas.push(lead('Indicação', '2026-08-01', i < 3 ? '2026-08-05' : null));    // 30%, poucos
    conversas.push(lead('Instagram', '2026-10-10', '2026-10-15'));   // primeiro contato há 11 dias: ainda maturando, fora
    conversas.push(lead('Site', '2026-08-01', null, 'venda_para_loja'));   // quer vender a moto: fora
    const r = contexto.conversaoPorCanal(conversas, hoje, c => c._compra);
    const por = Object.fromEntries(r.linhas.map(l => [l.canal, l]));
    assert.equal(r.total.leads, 210);
    assert.equal(r.total.vendas, 38);
    assert.equal(por.Instagram.leads, 100);
    assert.equal(por.Instagram.vendas, 30);
    assert.equal(por.Instagram.taxa, 0.3);
    assert.equal(por.Instagram.selo, 'rende mais', '30% com mínimo provável acima da média de 18%');
    assert.equal(por.Site.selo, 'rende menos', '5% com máximo provável abaixo da média');
    assert.equal(por['Indicação'].selo, null, '30% mas com 10 leads: pode ser sorte');
    assert.equal(por.Instagram.diasAteCompra, 19, 'mediana de dias do 1º contato até a compra');
    assert.equal(Math.round(por.Instagram.partVendas * 100), 79, '30 das 38 vendas');
    assert.deepEqual(Array.from(r.linhas, l => l.canal), ['Instagram', 'Site', 'Indicação'], 'mais vendas primeiro');

    // Por moto: cliques no WhatsApp por visita, comparado com a média do site
    const media = { visitas: 100, clique: 0.05 };
    assert.equal(contexto.sugestaoAnuncioMoto({ visitas30d: 40, whatsapp30d: 6 }, media), 'impulsionar', 'pouco vista, 15% clicam');
    assert.equal(contexto.sugestaoAnuncioMoto({ visitas30d: 300, whatsapp30d: 3 }, media), 'rever anúncio', 'muito vista, 1% clicam');
    assert.equal(contexto.sugestaoAnuncioMoto({ visitas30d: 100, whatsapp30d: 5 }, media), null, 'na média');
    assert.equal(contexto.sugestaoAnuncioMoto({ visitas30d: 10, whatsapp30d: 5 }, media), null, 'menos de 20 visitas: pouco para medir');
    assert.equal(contexto.sugestaoAnuncioMoto(null, media), null, 'sem dado do site');
    assert.equal(contexto.sugestaoAnuncioMoto({ visitas30d: 40, whatsapp30d: 6 }, { visitas: 0, clique: 0 }), null, 'site sem movimento');
}

// Estoque em dinheiro (2026-10-21): procura perdida por falta de moto, por modelo e faixa de preço, com a ação
// (chamar de volta, captar com cliente, comprar, observar); e o efeito de cada redução de preço nos interessados.
{
    assert.equal(typeof contexto.procuraPerdida, 'function', 'procuraPerdida deve existir em operacao.js');
    assert.equal(typeof contexto.efeitoReducoes, 'function', 'efeitoReducoes deve existir em operacao.js');
    assert.equal(contexto.faixaDePreco(12000), 'até R$ 20 mil');
    assert.equal(contexto.faixaDePreco(20000), 'R$ 20–35 mil');
    assert.equal(contexto.faixaDePreco(90000), 'acima de R$ 80 mil');
    assert.equal(contexto.faixaDePreco(null), 'sem preço');

    const perdidos = [
        { _mk: 'MT07' }, { _mk: 'MT07' }, { _mk: 'MT07' },               // sem estoque, ninguém oferecendo: comprar
        { _mk: 'XRE300' }, { _mk: 'XRE300' },                           // um cliente oferece: captar
        { _mk: 'CG160', criterios: { orcamento_max: 14000 } },          // tem na loja: chamar de volta
        { _mk: 'BIZ' },                                                  // um só e sem preço: observar
    ];
    const ref = {
        precoModelo: k => ({ MT07: 47900, XRE300: 26900 })[k] || null,
        naLoja: k => (k === 'CG160' ? 1 : 0),
        oferecendo: k => (k === 'XRE300' ? 1 : 0),
        giro: k => (k === 'MT07' ? 12 : null),
    };
    const r = contexto.procuraPerdida(perdidos, ref);
    const por = Object.fromEntries(r.modelos.map(m => [m.key, m]));
    assert.deepEqual(Array.from(r.modelos, m => m.key), ['MT07', 'XRE300', 'CG160', 'BIZ'], 'mais perdidos primeiro; depois mais valor');
    assert.equal(por.MT07.acao, 'comprar');
    assert.equal(por.MT07.valor, 3 * 47900);
    assert.equal(por.MT07.faixa, 'R$ 35–50 mil');
    assert.equal(por.MT07.giro, 12);
    assert.equal(por.XRE300.acao, 'captar com cliente');
    assert.equal(por.CG160.acao, 'já tem: chamar de volta');
    assert.equal(por.CG160.preco, 14000, 'sem preço do modelo, vale o que o cliente disse que pode pagar');
    assert.equal(por.BIZ.acao, 'observar');
    assert.equal(por.BIZ.valor, 0);
    assert.deepEqual({ ...r.total }, { perdidos: 7, valor: 3 * 47900 + 2 * 26900 + 14000, semPreco: 1 });
    const faixas = Object.fromEntries(r.faixas.map(f => [f.faixa, f]));
    assert.equal(faixas['R$ 35–50 mil'].perdidos, 3);
    assert.equal(faixas['R$ 20–35 mil'].valor, 2 * 26900);
    assert.equal(faixas['sem preço'].perdidos, 1);

    // Redução de preço: interessados novos 14 dias antes × 14 dias depois; vendeu em até 30 dias
    const itens = [
        { nome: 'FAZER 250', precos: [['2026-09-01', 19900], ['2026-09-20', 18500]], motivo: 'venda', saiu_em: '2026-10-05' },
        { nome: 'PCX 160', precos: [['2026-08-01', 16000], ['2026-09-01', 15000]] },
        { nome: 'RECENTE', precos: [['2026-10-01', 20000], ['2026-10-15', 19000]] },     // menos de 14 dias: ainda não mede
        { nome: 'SUBIU', precos: [['2026-08-01', 20000], ['2026-09-01', 21000]] },
    ];
    const contagem = { 'FAZER 250': [2, 6], 'PCX 160': [3, 1] };
    const interessados = (it, ini, fim) => (contagem[it.nome] || [0, 0])[ini < (it.precos.at(-1)[0]) ? 0 : 1];
    const e = contexto.efeitoReducoes(itens, interessados, '2026-10-21');
    assert.deepEqual(Array.from(e.linhas, l => l.nome), ['FAZER 250', 'PCX 160']);
    const fz = e.linhas[0];
    assert.equal(fz.valor, 1400);
    assert.equal(Math.round(fz.pct * 1000), 70, '7% de redução');
    assert.equal(fz.antes, 2);
    assert.equal(fz.depois, 6);
    assert.equal(fz.vendeu, true, 'vendeu 15 dias depois da baixa');
    assert.equal(e.linhas[1].vendeu, false);
    assert.deepEqual({ ...e.resumo }, { reducoes: 2, antes: 5, depois: 7, mais: 1, vendidas: 1 });
}

// Placar pelo dia (decisão do dono em 2026-11-06): o que o time fez no período vai pela data da MENSAGEM, com o
// cliente antigo atendido no dia; no time cada conversa conta uma vez; o filtro escolhe quem entra
{
    const conv = (id, primeira, atividade) => ({ id, primeira_msg_iso: primeira + 'T09:00', atividade_time: atividade });
    const base = [
        conv('novo', '2026-11-05', [['2026-11-05', 'Ana', 4, 0], ['2026-11-05', 'Bia', 2, 1]]),
        conv('antigo', '2026-10-20', [['2026-10-20', 'Ana', 3, 0], ['2026-11-05', 'Ana', 5, 2], ['2026-11-06', 'Ana', 1, 0]]),
        conv('so_antes', '2026-10-01', [['2026-10-01', 'Bia', 7, 0]]),
        conv('retomada', '2026-09-01', [['2026-11-05', 'Bia', 1, 1]]),
        conv('desligado', '2026-11-05', [['2026-11-05', 'Caio', 9, 0]]),
        { id: 'sem_campo', primeira_msg_iso: '2026-11-05T10:00' },
    ];
    const dia = contexto.atividadeNoPeriodo(base, '2026-11-05', '2026-11-05', { conta: v => v !== 'Caio' });
    assert.equal(dia.temDados, true);
    assert.deepEqual({ ...dia.time }, { conversas: 3, novas: 1, antigas: 2, soModelo: 1, mensagens: 12, modelos: 4 },
        'os clientes antigos atendidos em 05/11 entram no dia; Caio fica de fora');
    assert.deepEqual({ ...dia.porVendedor.get('Ana') }, { conversas: 2, novas: 1, antigas: 1, soModelo: 0, mensagens: 9, modelos: 2 });
    assert.deepEqual({ ...dia.porVendedor.get('Bia') }, { conversas: 2, novas: 1, antigas: 1, soModelo: 1, mensagens: 3, modelos: 2 },
        'na conversa nova Bia mandou modelo e texto; na retomada, só o modelo');
    assert.equal(dia.porVendedor.has('Caio'), false);

    const tudo = contexto.atividadeNoPeriodo(base, '', '');
    assert.equal(tudo.time.conversas, 5, 'sem período, toda conversa com mensagem da equipe');
    assert.equal(tudo.time.antigas, 0, 'sem data inicial não há "de antes"');
    assert.equal(tudo.time.mensagens, 32);
    assert.equal(contexto.atividadeNoPeriodo([{ id: 'x' }], '', '').temDados, false, 'data.js antigo, sem o campo');
}

// "% até 15 min" (spec 019 A, decisão do dono de 08/11/2026): em minutos ÚTEIS, sobre as 1ªs respostas humanas. Uma conta
// só para o velocímetro da Visão Geral, o cartão e o placar do Atendimento; quem ficou sem resposta não entra na base
{
    assert.equal(typeof contexto.respostaRapidaUtil, 'function', 'respostaRapidaUtil deve existir em operacao.js');
    assert.equal(vm.runInContext('RESPOSTA_RAPIDA_MIN', contexto), 15, 'o limite do cartão: 15 min úteis');
    const conv = (corrido, util) => ({ tempo_1a_resposta: corrido, tempo_1a_resposta_util: util });
    const base = [
        conv(600, 5),      // chegou às 22h, respondido 8h05: 10 h corridas, 5 min úteis -> rápido
        conv(10, 10),      // rápido nos dois
        conv(12, 40),      // corrido parece rápido, mas foram 40 min úteis (o cálculo antigo contava como rápido)
        conv(90, 90),
        conv(null, null),  // sem resposta humana: fica fora da base
        conv(5, -1),       // tempo negativo (relógio torto) não conta
    ];
    const r = contexto.respostaRapidaUtil(base);
    assert.equal(r.respondidas, 4);
    assert.equal(r.rapidas, 2, 'conta pelo tempo útil: 5 e 10 min');
    assert.equal(r.ate1h, 1);
    assert.equal(r.depois1h, 1);
    assert.equal(r.taxa, 0.5);
    assert.equal(contexto.respostaRapidaUtil([conv(null, null)]).taxa, null, 'sem resposta nenhuma não inventa 0%');
    assert.equal(contexto.respostaRapidaUtil([]).respondidas, 0);
    // O cartão do Atendimento usa a mesma conta (era o tempo corrido do statsVendedor)
    const resumo = contexto.resumoAtendimentoTime([], { rapido: r.taxa });
    assert.equal(resumo.velocidade.pctRapido15m, 50);
}

// "Vendas do mês" (spec 019 A, decisão do dono de 08/11/2026): uma regra só em todo o painel, pela DATA DA VENDA. Venda
// confirmada sem data não entra em período nenhum (antes caía no dia do 1º contato: a venda de outubro ia para setembro)
{
    assert.equal(typeof contexto.vendasPelaData, 'function', 'vendasPelaData deve existir em operacao.js');
    assert.equal(typeof contexto.vendasDoMes, 'function', 'vendasDoMes deve existir em operacao.js');
    assert.equal(vm.runInContext('ROTULO_DATA_DA_VENDA', contexto), 'pela data da venda');
    const datas = { a: '2026-10-03', b: '2026-10-31T18:00:00', c: '2026-11-01', d: null, e: '2026-10-10' };
    const conv = (id, status, primeira) => ({ id, _vendaStatus: status, _dia: primeira });
    const base = [
        conv('a', 'confirmada', '2026-09-20'),   // contato em setembro, venda em outubro: conta em outubro
        conv('b', 'confirmada', '2026-10-30'),   // data com hora
        conv('c', 'confirmada', '2026-10-25'),   // contato em outubro, venda em novembro: fora de outubro
        conv('d', 'confirmada', '2026-10-05'),   // confirmada sem data: fora de qualquer mês
        conv('e', 'sugerida', '2026-10-01'),     // sugestão da IA não é venda
    ];
    const dataDaVenda = c => datas[c.id];
    assert.equal(contexto.vendasDoMes(base, '2026-10', dataDaVenda), 2);
    assert.equal(contexto.vendasDoMes(base, '2026-11', dataDaVenda), 1);
    assert.equal(contexto.vendasDoMes(base, '2026-09', dataDaVenda), 0, 'o mês do 1º contato não conta');
    assert.deepEqual(Array.from(contexto.vendasPelaData(base, '2026-10-01', '2026-10-31', dataDaVenda), c => c.id), ['a', 'b']);
    assert.deepEqual(Array.from(contexto.vendasPelaData(base, '2026-10-31', '', dataDaVenda), c => c.id), ['b', 'c'], 'sem fim: até hoje');
    assert.equal(contexto.vendasPelaData(base, '', '', dataDaVenda).length, 3, 'sem período: toda venda confirmada com data');
    assert.equal(contexto.vendasPelaData(null, '', '', dataDaVenda).length, 0);
}

// Começo e fim do atendimento (pedido do dono, 2026-11-09): 1ª e última mensagem de cada um no dia; em vários dias, a
// mediana dos começos e a dos fins; o time pega quem começou primeiro e quem parou por último. data.js antigo: nada
{
    const base = [
        { id: 'a', atividade_time: [['2026-11-05', 'Ana', 3, 0, '08:10', '12:00'], ['2026-11-06', 'Ana', 2, 0, '09:00', '18:30'],
            ['2026-11-05', 'Bia', 1, 0, '07:55', '07:55']] },
        { id: 'b', atividade_time: [['2026-11-05', 'Ana', 1, 1, '17:40', '17:40'], ['2026-11-07', 'Ana', 1, 0, '', '']] },
        { id: 'c', atividade_time: [['2026-11-05', 'Ana', 1, 0]] },   // data.js antigo: sem as horas
    ];
    const dia = contexto.expedienteNoPeriodo(base, '2026-11-05', '2026-11-05');
    assert.deepEqual([dia.porVendedor.get('Ana').inicio, dia.porVendedor.get('Ana').fim, dia.porVendedor.get('Ana').mediana], ['08:10', '17:40', false]);
    assert.deepEqual([dia.time.inicio, dia.time.fim], ['07:55', '17:40'], 'o time: quem começou primeiro e quem parou por último');
    const semana = contexto.expedienteNoPeriodo(base, '2026-11-01', '2026-11-07', { conta: v => v === 'Ana' });
    const ana = semana.porVendedor.get('Ana');
    assert.deepEqual([ana.inicio, ana.fim, ana.dias, ana.mediana], ['08:35', '18:05', 2, true], 'mediana de 2 dias (o dia sem hora não entra)');
    assert.equal(semana.porVendedor.has('Bia'), false, 'conta() tira quem não entra');
    assert.equal(contexto.expedienteNoPeriodo([{ id: 'x', atividade_time: [['2026-11-05', 'Ana', 1, 0]] }], '', '').time, null);
}

// Relatório do dia do gerente (2026-11-09): pela data da mensagem; leads novos do dia para quem respondeu primeiro;
// eventos da avaliação pelo dia do caso, com a falta dividida pelo peso e o que ficou com o time fora da pessoa
{
    const sim = { se_apresentou: 'sim', qualificou_pagamento: 'nao' };
    const base = [
        { id: 'a', primeira_msg_iso: '2026-11-05T08:00', primeiro_responsavel: 'Ana', tempo_1a_resposta_util: 5,
            atividade_time: [['2026-11-05', 'Ana', 3, 0, '08:05', '09:00'], ['2026-11-05', 'Bia', 1, 0, '10:00', '10:00']],
            roteiro: { se_apresentou: 1, qualificou_pagamento: 0 }, roteiro_por_vendedor: { Ana: sim, Bia: {}, _fonte: 'regra' } },
        { id: 'b', primeira_msg_iso: '2026-10-20T08:00', primeiro_responsavel: 'Bia', tempo_1a_resposta_util: 50,
            atividade_time: [['2026-11-05', 'Ana', 2, 2, '17:00', '17:30'], ['2026-11-06', 'Ana', 1, 0, '08:00', '08:00']] },
        { id: 'c', primeira_msg_iso: '2026-11-05T11:00', primeiro_responsavel: 'Bia', tempo_1a_resposta_util: 40, atividade_time: [] },
    ];
    const eventos = [
        { vendedor: 'Ana', tipo: 'resposta', resultado: 'ok', quando: '2026-11-05T08:05' },
        { vendedor: 'Ana', tipo: 'resposta_fora', resultado: 'fora', peso: 0.5, quando: '2026-11-05T11:00' },
        { vendedor: 'Bia', tipo: 'resposta_fora', resultado: 'fora', peso: 0.5, quando: '2026-11-05T11:00' },
        { vendedor: 'Ana', tipo: 'esquecido', resultado: 'time', quando: '2026-11-05T15:00' },   // folga: não pesa para ela
        { vendedor: 'Ana', tipo: 'retomada', resultado: 'ok', quando: '2026-11-04T10:00' },     // outro dia
        { vendedor: 'Bia', tipo: 'venda', resultado: 'ok', quando: '2026-11-05' },
    ];
    const r = contexto.relatorioDoDia(base, '2026-11-05', { eventos });
    const ana = r.pessoas.get('Ana'), bia = r.pessoas.get('Bia');
    assert.deepEqual([ana.conversas, ana.mensagens, ana.soModelo, ana.inicio, ana.fim], [2, 5, 1, '08:05', '17:30'], 'cliente antigo atendido no dia entra');
    assert.deepEqual([ana.novos, ana.primeira.rapidas, bia.novos, bia.primeira.rapidas], [1, 1, 1, 0], 'lead novo do dia vai para quem respondeu primeiro');
    assert.deepEqual([ana.checklist.feitos, ana.checklist.aplicaveis, bia.checklist.aplicaveis], [1, 2, 0], 'checklist da pessoa nas conversas do dia');
    // (JSON: os arrays vêm do contexto do vm, com outro protótipo)
    assert.deepEqual(JSON.parse(JSON.stringify([ana.resposta, bia.resposta, ana.esquecidos, ana.retomada])), [[1, 1.5], [0, 0.5], 0, [0, 0]]);
    assert.deepEqual([bia.vendas, r.time.vendas, r.time.conversas, r.time.mensagens, r.time.inicio, r.time.fim], [1, 1, 2, 6, '08:05', '17:30']);
    assert.deepEqual(Array.from(contexto.diasComAtividade(base)), ['2026-11-06', '2026-11-05']);
    assert.equal(contexto.relatorioDoDia(base, '2026-11-07').pessoas.size, 0, 'dia sem mensagem: ninguém');
}

console.log('Regras do painel v2: meta, carteira s/ RM, tarefas do dia, vendas a conferir, Kanban, setas, atendimento, produtos, navegação do Modo atendimento, baixou o preço, aviso de quentes, pós-venda, recontato, onde investir e estoque em dinheiro verificados.');

