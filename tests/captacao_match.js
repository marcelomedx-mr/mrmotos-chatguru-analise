// Captação C2B2C (aba Motos): o botão "Match C2B2C" da tabela abre o Radar de Compradores com os mesmos
// compradores que a coluna "Compradores procurando" contou. Até 2026-10-21 o clique quebrava com
// "ReferenceError: compradores is not defined" (a lista ficava presa dentro de obterLinhasCaptacao).
// Rodar com: node tests/captacao_match.js dashboard/app.js   (ou sandbox_painel/app.js)
// Só dados sintéticos.
const assert = require('assert/strict');
const fs = require('fs');
const vm = require('vm');

const app = require('./fonte_do_painel').fonteDoPainel(process.argv[2]);   // o app.js e as telas que saíram dele
const trecho = (inicio, fim) => {
    const a = app.indexOf(inicio), b = app.indexOf(fim, a);
    assert.ok(a >= 0 && b > a, `trecho ${inicio} … ${fim} não encontrado em ${process.argv[2]}`);
    return app.slice(a, b);
};
const codigo = trecho('function modeloKey(', 'const MODELOS')
    + trecho('function motoOferecida(', 'const faixaPreco');   // FAIXAS_PRECO saiu do app.js do sandbox em 2026-10-21

const vendedor = { id: 'v1', nome: 'Cliente Vende', telefone: '5500000000001', tipo_negocio: 'venda_para_loja',
    moto_cliente: { marca: 'Honda', modelo: 'CB 500F', ano: '2020', valor_pedido: 30000 }, _diasParado: 5 };
const conversas = [
    vendedor,
    { id: 'c1', nome: 'Comprador Um', telefone: '5500000000002', _mk: 'CB500F', tipo_negocio: 'compra', _diasParado: 3 },
    { id: 'c2', nome: 'Comprador Dois', telefone: '5500000000003', _mk: 'CB500F', tipo_negocio: 'troca', _diasParado: 40 },
    { id: 'c3', nome: 'Já Comprou', _mk: 'CB500F', tipo_negocio: 'compra', _diasParado: 2, _fechado: true },
    { id: 'c4', nome: 'Conversa Antiga', _mk: 'CB500F', tipo_negocio: 'compra', _diasParado: 120 },
    { id: 'c5', nome: 'Outro Modelo', _mk: 'FAN160', tipo_negocio: 'compra', _diasParado: 1 },
];

let ouvinte = null, tabela = null, gaveta = null, listaAtendida = null;
const elementos = {
    captacaoInfo: { textContent: '' },
    tblCaptacao: { addEventListener: (tipo, fn) => { if (tipo === 'click') ouvinte = fn; } },
};
const contexto = {
    Array, Object, Set, Map, Number, String, Boolean, Math, Date, RegExp,
    D: { conversas },
    ESTOQUE: [], SEM_ANUNCIO: [],
    NEGOCIO_CURTO: { venda_para_loja: 'Vender' },
    filaRows: () => conversas,
    pedacosModelo: s => new Set(String(s || '').toUpperCase().split(/[^A-Z0-9]+/).filter(Boolean)),
    fmt: String, reais: v => v == null ? '—' : 'R$ ' + v, esc: s => String(s ?? ''), ic: () => '',
    shortName: s => s || '', chatguruUrl: () => '#', openLeadModal: () => {},
    renderDataTable: (id, colunas, linhas) => { if (id === 'tblCaptacao') tabela = linhas; },
    document: { getElementById: id => elementos[id] || null },
    window: {
        abrirDrawerCampanha: opts => { gaveta = opts; },
        atenderListaEspecifica: ids => { listaAtendida = ids; },
    },
};
vm.createContext(contexto);
vm.runInContext(codigo, contexto);

contexto.renderCaptacao();
assert.equal(typeof ouvinte, 'function', 'a tabela de captação ganha o ouvinte de clique');
const linha = tabela.find(l => l.c.id === 'v1');
assert.equal(linha.procura, 2, 'contagem: só compradores abertos, do mesmo modelo, até 90 dias');

// Clique no botão com data-captacao-id (o mesmo que o HTML da coluna gera)
let parou = false;
const botao = { dataset: { captacaoId: 'v1' } };
ouvinte({ target: { closest: sel => sel === '[data-captacao-id]' ? botao : null }, stopPropagation: () => { parou = true; } });
assert.ok(parou, 'o clique no botão não abre também a ficha da linha');
assert.ok(gaveta, 'o clique abre a gaveta do Radar de Compradores');
assert.match(gaveta.tag, /Radar de Compradores/);
assert.match(gaveta.titulo, /\(2 interessados\)/, 'a gaveta mostra o mesmo número da tabela');
assert.ok(gaveta.html.includes('Comprador Um') && gaveta.html.includes('Comprador Dois'));
assert.ok(!/Já Comprou|Conversa Antiga|Outro Modelo/.test(gaveta.html), 'fora da regra não entra no Radar');

// "Atender Compradores" leva exatamente esses leads
let acao = null;
gaveta.onMount({ querySelector: () => ({ addEventListener: (t, fn) => { acao = fn; } }) });
acao();
assert.deepEqual(Array.from(listaAtendida), ['c1', 'c2']);

// Clique fora do botão não faz nada
gaveta = null;
ouvinte({ target: { closest: () => null }, stopPropagation: () => {} });
assert.equal(gaveta, null);

console.log(`Captação C2B2C: clique no Match abre o Radar de Compradores (${process.argv[2]}).`);
