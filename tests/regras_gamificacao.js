// Regras de tela do jogo do atendimento (sandbox_painel/gamificacao.js). Os números vêm prontos do 03; a tela só
// compara o relógio com em_risco.ate e escolhe o que avisar.
// Rodar com: node tests/regras_gamificacao.js sandbox_painel/gamificacao.js
const assert = require('assert/strict');
const fs = require('fs');
const vm = require('vm');

const contexto = { Array, Object, Set, Map, Number, String, Boolean, Math, Date, JSON, document: { addEventListener() {} } };
vm.createContext(contexto);
vm.runInContext(fs.readFileSync(process.argv[2], 'utf8'), contexto);
const j = contexto;
const quinta = (h, m = 0) => new Date(2026, 10, 12, h, m);   // quinta, 12/11/2026 (horário local)
const sabado = (h, m = 0) => new Date(2026, 10, 14, h, m);

// 1. Aviso de sequência em risco: a partir das 16h (10h30 no sábado); domingo e feriado, nunca
assert.equal(j.jogoHoraDoAviso(quinta(15, 59)), false);
assert.equal(j.jogoHoraDoAviso(quinta(16, 0)), true);
assert.equal(j.jogoHoraDoAviso(sabado(10, 29)), false);
assert.equal(j.jogoHoraDoAviso(sabado(10, 30)), true);
assert.equal(j.jogoHoraDoAviso(new Date(2026, 10, 15, 17)), false);                // domingo
assert.equal(j.jogoHoraDoAviso(new Date(2026, 10, 20, 17), ['2026-11-20']), false); // feriado
assert.equal(j.jogoFechamento(sabado(9)), 12);

// 2. Clientes em risco: só os do vendedor, que passam do meio dia útil até o fechamento de hoje, sem retomada registrada depois
{
    const A = 'Bruna Costa - Consultora de Vendas MR Motos';
    const conversas = [
        { id: 'a', em_risco: { desde: '2026-11-12T13:00', ate: '2026-11-12T17:00', vendedor: A } },
        { id: 'b', em_risco: { desde: '2026-11-12T13:00', ate: '2026-11-12T17:00', vendedor: 'Outro' } },
        { id: 'c', em_risco: { desde: '2026-11-11T13:00', ate: '2026-11-11T17:00', vendedor: A } },   // base de ontem
        { id: 'd', em_risco: { desde: '2026-11-12T12:00', ate: '2026-11-12T16:00', vendedor: A } },
        { id: 'e' },
    ];
    const ids = l => Array.from(l, c => c.id);   // array do contexto do vm vira array daqui
    assert.deepEqual(ids(j.jogoEmRisco(conversas, A, quinta(16, 10))), ['a', 'd']);
    const retomadas = { d: [{ em: '2026-11-12T14:00', resultado: 'tentativa' }], a: [{ em: '2026-11-12T12:00', resultado: 'tentativa' }] };
    assert.deepEqual(ids(j.jogoEmRisco(conversas, A, quinta(16, 10), retomadas)), ['a'], 'retomada depois da mensagem do cliente tira; antes, não');
    assert.deepEqual(ids(j.jogoEmRisco(conversas, '', quinta(16, 10))), []);
    assert.deepEqual(ids(j.jogoEmRisco(conversas, A, new Date(2026, 10, 15, 16))), [], 'domingo não tem fechamento');
}

// 3. Textos
assert.equal(j.jogoTextoFaltam('resposta', { proxima: { faixa: 'prata', faltam: 3 } }), 'faltam 3 respostas no prazo para prata');
assert.equal(j.jogoTextoFaltam('retomada', { proxima: { faixa: 'bronze', faltam: 1 } }), 'faltam 1 retomada em dia para bronze');
assert.equal(j.jogoTextoFaltam('resposta', { amostra: 'pouca' }), '');
assert.equal(j.jogoTextoRisco(3, 18, 6, '2026-11-12T15:42'), '3 clientes esperando: responda até 18h para manter 6 dias limpos (base das 15:42)');
assert.equal(j.jogoTextoRisco(1, 12, 1, null), '1 cliente esperando: responda até 12h para manter 1 dia limpo');
assert.equal(j.jogoTextoRisco(0, 18, 6, null), '');
assert.equal(j.jogoTextoRisco(2, 18, 0, null), '2 clientes esperando: responda até 18h para fechar o dia limpo');

// 4. Novidades: cada uma aparece uma vez (o que já foi visto fica no navegador)
{
    const entrada = { novidades: [{ tipo: 'conquista', id: 'sequencia_5', chave: 'conquista:sequencia_5' },
                                  { tipo: 'semana', id: '2026-11-09', chave: 'semana:2026-11-09', estrelas: 4, possiveis: 6 }] };
    assert.equal(j.jogoNovidades(entrada, new Set()).length, 2);
    assert.deepEqual(Array.from(j.jogoNovidades(entrada, new Set(['conquista:sequencia_5'])), n => n.chave), ['semana:2026-11-09']);
    const regras = { conquistas: [{ id: 'sequencia_5', nome: '5 dias limpos' }] };
    assert.equal(j.jogoTextoNovidade(entrada.novidades[0], regras), 'Conquista: 5 dias limpos');
    assert.equal(j.jogoTextoNovidade(entrada.novidades[1], regras), 'Semana de 09/11 fechada: 4 de 6 estrelas');
}

// 5. Jogo v1.1: a volta ao dia limpo é destacada, o coringa aparece e nada fala em "quebrou"
{
    const regras = { dia_limpo: { tolerancia: 2, coringa_semana: 1 }, evolucao_pp: { resposta: 0.05, retomada: 0.03 } };
    const linhas = seq => Array.from(j.jogoTextosSequencia(seq, regras, '23/11'));
    assert.ok(linhas({ dias: 3, voltou: true, coringas: 1 }).includes('De volta aos dias limpos'));
    assert.ok(linhas({ dias: 3, coringas: 1 }).some(t => /1 coringa nesta semana/.test(t)));
    assert.ok(linhas({ dias: 3, coringas: 0 }).some(t => /coringa da semana já foi usado/i.test(t)));
    assert.ok(linhas({ dias: 0, ligada: false }).some(t => /23\/11/.test(t)), 'peça ainda não ligada diz quando liga');
    const todos = [linhas({ dias: 0, hoje: 'esquecido', coringas: 0 }), linhas({ dias: 4, hoje: 'coringa', coringas: 0 }),
        Object.values(vm.runInContext('JOGO_ESTADO_HOJE', contexto))].flat().join(' | ');
    assert.ok(!/quebr/i.test(todos), `nunca "quebrou": ${todos}`);
    assert.equal(j.jogoTextoEvolucao('resposta', regras), 'evolução: +5 pontos sobre a mediana das suas 4 semanas');
    assert.equal(j.jogoTextoEvolucao('retomada', regras), 'evolução: +3 pontos sobre a mediana das suas 4 semanas');
    assert.equal(j.jogoTextoPremio({ premio: 'Almoço do time', proporcional: true }, { premio_parte: 0.83 }),
        'Prêmio: Almoço do time, proporcional aos dias trabalhados (sua parte: 83%)');
    assert.equal(j.jogoTextoPremio({ premio: 'Almoço do time', proporcional: false }, {}), 'Prêmio: Almoço do time, para quem trabalhou 3 dias ou mais');
    assert.equal(j.jogoTextoPremio({ premio: '' }, {}), '');
    const etapas = { calendario: [{ semana: '2026-11-23', liga: ['dias_limpos', 'meta_time', 'resposta'] }, { semana: '2026-12-07', liga: ['retomada'] }] };
    assert.equal(j.jogoLigaEm('retomada', etapas), '07/12');
    assert.equal(j.jogoLigaEm('evolucao', etapas), '');
}

// 6. Avaliação do atendimento (spec 018): faixas fixas, sem vermelho por pessoa; contestação só no prazo
{
    const faixas = [0.25, 0.35, 0.45];
    assert.equal(j.avalNivel([5, 10], faixas, 8).nivel, 3);
    assert.equal(j.avalNivel([3, 10], faixas, 8).nivel, 1);
    assert.equal(j.avalNivel([2, 10], faixas, 8).nivel, 0);
    const pouca = j.avalNivel([1, 2], faixas, 8);
    assert.equal(pouca.pouca, true, 'abaixo da amostra mínima: sem cor');
    assert.equal(pouca.nivel, null);
    assert.equal(pouca.taxa, 0.5);
    assert.equal(j.avalNivel([0, 0], faixas, 8).taxa, null);
    assert.equal(j.avalNivel([4, 10], null, 0).nivel, null, 'coluna sem faixa fica neutra');
    assert.equal(j.avalNivel([2.5, 3.5], faixas, 3).nivel, 3, 'falta dividida: total fracionário');
    assert.equal(vm.runInContext('AVAL_FAIXAS_NOMES[0]', contexto), 'abaixo do bronze');   // const: fora do objeto do contexto

    // Prazo: até 7 dias depois de a semana fechar (fecha na segunda seguinte, 12h)
    const prazo = j.avalPrazoContestacao('2026-09-14', 7);
    assert.equal(`${prazo.getDate()}/${prazo.getMonth() + 1} ${prazo.getHours()}h`, '28/9 12h');
    const ev = { id: 'abc123abc123', semana: '2026-09-14', contestavel: true, resultado: 'fora' };
    assert.equal(j.avalPodeContestar(ev, new Date(2026, 8, 28, 11, 59)), true);
    assert.equal(j.avalPodeContestar(ev, new Date(2026, 8, 28, 12, 1)), false, 'passou do prazo desde que o painel foi gerado');
    assert.equal(j.avalPodeContestar({ ...ev, contestavel: false }, new Date(2026, 8, 20)), false);
    assert.equal(j.avalPodeContestar({ ...ev, contestacao: { id: 'c1', status: 'pendente' } }, new Date(2026, 8, 20)), false);
    assert.equal(j.avalPodeContestar(ev, new Date(2026, 8, 20), 7, new Set(['abc123abc123'])), false, 'já pedido nesta sessão');

    assert.equal(j.avalTextoVendas({ fechadas: 2, assistencias: 1 }), '2 vendas e 1 assistência');
    assert.equal(j.avalTextoVendas({ fechadas: 1, assistencias: 0 }), '1 venda');
    assert.equal(j.avalTextoVendas({ fechadas: 0, assistencias: 3 }), '3 assistências');
    assert.equal(j.avalTextoVendas({ fechadas: 0, assistencias: 0 }), 'nenhuma');
    assert.equal(j.avalTextoPassos({ feitos: 8, aplicaveis: 12 }), '8 de 12 passos');
    assert.equal(j.avalTextoPassos({ feitos: 0, aplicaveis: 0 }), '—');
    assert.deepEqual(Array.from(j.avalNomes({ vendedores: { 'Zeca Teste': {}, 'Ana Teste': {}, 'Érica Teste': {} } })),
        ['Ana Teste', 'Érica Teste', 'Zeca Teste'], 'ordem alfabética, nunca por nota');
    assert.deepEqual(Array.from(j.avalNomes(null)), []);
    assert.equal(j.avalResultado({ tipo: 'resposta_fora', resultado: 'fora', peso: 0.5 }), 'faltou (dividido: 0,5)');
    assert.equal(j.avalResultado({ tipo: 'esquecido', resultado: 'time' }), 'ficou com o time');
    assert.equal(j.avalResultado({ tipo: 'roteiro', resultado: 'fora', feitos: 3, aplicaveis: 5 }), '3 de 5 passos');
    assert.equal(j.avalResultado({ tipo: 'assistencia', resultado: 'ok' }), 'contou');
}

console.log('Regras do jogo ok');
