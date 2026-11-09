// Regras das telas do celular (spec 019, frente D), tiradas do sandbox_painel/app.js. Rodar com:
//   node tests/celular_regras.js sandbox_painel/app.js
// Faixa dos próximos 7 dias e fila por dia (agendaRetomadas), iniciais no lugar de foto (iniciaisDoNome) e o
// "por que" de cada moto da ficha (porqueAlternativa). Dados inventados.
const assert = require('assert/strict');
const fs = require('fs');
const vm = require('vm');

const fonte = require('./fonte_do_painel').fonteDoPainel(process.argv[2] || 'sandbox_painel/app.js');   // app.js e telas

function funcao(nome) {
    const m = new RegExp(`(?:async\\s+)?function ${nome}\\(`).exec(fonte);
    assert.ok(m, `${nome} deve existir no app.js ou nas telas`);
    let i = m.index + m[0].length, nivel = 1;
    while (nivel) { const ch = fonte[i++]; if (ch === '(') nivel++; else if (ch === ')') nivel--; }
    let fim = fonte.indexOf('{', i);
    nivel = 0;
    do { const ch = fonte[fim++]; if (ch === '{') nivel++; else if (ch === '}') nivel--; } while (nivel);
    return fonte.slice(m.index, fim);
}

const contexto = { Intl, fmt: n => (n == null ? '—' : n.toLocaleString('pt-BR')) };
vm.createContext(contexto);
vm.runInContext(['isoLocal', 'somarDias', 'diasEntre', 'agendaRetomadas', 'iniciaisDoNome', 'porqueAlternativa']
    .map(funcao).join('\n'), contexto);
const { agendaRetomadas, iniciaisDoNome, porqueAlternativa } = contexto;

// ── 1. Agenda das retomadas ──
const HOJE = '2026-09-22';
const reg = {
    a: { resultado: 'retorno', proximo_em: '2026-09-24' },
    b: { resultado: 'visita', proximo_em: '2026-09-24' },
    c: { resultado: 'tentativa', proximo_em: '2026-09-27' },
    d: { resultado: 'retorno', proximo_em: '2026-09-21' },    // atrasada
    e: { resultado: 'perdido', proximo_em: null },             // encerra
    f: { resultado: 'retorno', proximo_em: '2026-09-29' },    // fora da semana
    g: { resultado: 'comprou', proximo_em: '2026-09-23' },    // encerra mesmo com data
    h: { resultado: 'retorno', proximo_em: '2026-09-22T00:00' },
};
const conversas = Object.keys(reg).concat('sem').map(id => ({ id, nome: `Cliente ${id.toUpperCase()}` }));
const opcoes = { hoje: HOJE, registro: c => reg[c.id] || null, encerra: r => ['perdido', 'comprou'].includes(r.resultado) };
let ag = agendaRetomadas(conversas, opcoes);
assert.deepEqual(Array.from(ag.dias, d => d.dia), ['2026-09-22', '2026-09-23', '2026-09-24', '2026-09-25', '2026-09-26', '2026-09-27', '2026-09-28']);
const ids = d => Array.from(ag.dias.find(x => x.dia === d).itens, x => x.c.id);
assert.deepEqual(ids('2026-09-24'), ['a', 'b'], 'as duas do dia 24, em ordem de nome');
assert.deepEqual(ids('2026-09-22'), ['d', 'h'], 'a atrasada entra em hoje, antes das de hoje');
assert.equal(ag.dias[0].itens[0].atrasada, true);
assert.equal(ag.dias[0].itens[1].atrasada, false);
assert.deepEqual(ids('2026-09-23'), [], 'quem comprou não volta, mesmo com data');
assert.equal(ag.total, 5);
assert.equal(ag.atrasadas, 1);
// Semana seguinte: começa no dia 29, sem as atrasadas (elas ficam em hoje)
ag = agendaRetomadas(conversas, { ...opcoes, inicio: '2026-09-29' });
assert.equal(ag.dias[0].dia, '2026-09-29');
assert.deepEqual(ids('2026-09-29'), ['f']);
assert.equal(ag.total, 1);
assert.equal(ag.atrasadas, 0);
// Nada marcado
ag = agendaRetomadas([{ id: 'sem', nome: 'X' }], opcoes);
assert.equal(ag.total, 0);
assert.equal(ag.dias.length, 7);
// A virada do mês e do horário de verão não pulam nem repetem dia
ag = agendaRetomadas([], { ...opcoes, hoje: '2026-10-30', inicio: '2026-10-30' });
assert.deepEqual(Array.from(ag.dias, d => d.dia), ['2026-10-30', '2026-10-31', '2026-11-01', '2026-11-02', '2026-11-03', '2026-11-04', '2026-11-05']);

// ── 2. Iniciais no lugar de foto ──
assert.equal(iniciaisDoNome('Otávio Quente'), 'OQ');
assert.equal(iniciaisDoNome('maria'), 'M');
assert.equal(iniciaisDoNome('Ana de Souza Lima'), 'AL', 'primeiro e último nome');
assert.equal(iniciaisDoNome('  ícaro   brandão '), 'ÍB');
assert.equal(iniciaisDoNome('🏍️ Zé Moto'), 'ZM', 'emoji não vira inicial');
assert.equal(iniciaisDoNome('5562999991234'), '#', 'só número (lead sem nome): sem inicial inventada');
assert.equal(iniciaisDoNome(''), '#');
assert.equal(iniciaisDoNome(null), '#');

// ── 3. O "por que" de cada moto da ficha ──
const lead = { marca: 'Honda', ano: '2020', categoria: 'Street', criterios: { orcamento_max: 30000 }, _estoque: [] };
const pedida = { nome: 'HONDA CB 500F 2020', marca: 'HONDA', ano_modelo: 2020, preco: 28000, _categoria: 'Street' };
assert.equal(porqueAlternativa({ ...lead, _estoque: [pedida] }, pedida), 'É a moto que o cliente pediu');
const outra = { nome: 'YAMAHA MT-03 2022', marca: 'YAMAHA', ano_modelo: 2022, preco: 26000, _categoria: 'Street' };
const p = porqueAlternativa(lead, outra);
assert.match(p, /mesma categoria \(Street\)/i);
assert.match(p, /ano 2022 \(pediu 2020\)/);
assert.match(p, /R\$ 4\.000 abaixo do que pode pagar/);
assert.doesNotMatch(p, /mesma marca/i);
const mesmaMarca = { nome: 'HONDA CB 300F 2020', marca: 'HONDA', ano_modelo: 2020, preco: 31500, _categoria: 'Street' };
const q = porqueAlternativa(lead, mesmaMarca);
assert.match(q, /mesma marca/i);
assert.match(q, /mesmo ano/);
assert.match(q, /R\$ 1\.500 acima do que pode pagar/);
assert.equal(porqueAlternativa({ categoria: 'Não identificada', _estoque: [] }, { nome: 'X', preco: null }), 'Do estoque de agora', 'sem pista: diz só de onde veio');

console.log('Regras das telas do celular ok');
