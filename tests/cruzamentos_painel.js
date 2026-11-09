// Duas contas do app.js do painel corrigidas em 2026-11-08 (bugs confirmados na revisão):
// 1. Estoque × lead: aplicarVendas recalculava c._estoque com uma regra mais estreita que a de cruzarEstoque e
//    desfazia o casamento de nome curto do site (estoque "HONDA CB600F" × lead "CB 600F Hornet"): a moto contava o
//    lead em "quem procurou" e o lead ficava sem a moto ("em estoque", "Chegou").
// 2. Barra de modalidades da Visão geral: "Outros / Não informado" era o total menos a soma de Fin, Troca e À vista,
//    e quem estava em duas (financiou e deu moto na troca) era descontado duas vezes.
// Rodar com: node tests/cruzamentos_painel.js sandbox_painel/app.js   (ou dashboard/app.js)
// Só dados inventados.
const assert = require('assert/strict');
const fs = require('fs');
const vm = require('vm');

const app = require('./fonte_do_painel').fonteDoPainel(process.argv[2]);   // o app.js e as telas que saíram dele
const trecho = (inicio, fim) => {
    const a = app.indexOf(inicio), b = app.indexOf(fim, a + inicio.length);
    assert.ok(a >= 0 && b > a, `trecho ${inicio} … ${fim} não encontrado em ${process.argv[2]}`);
    return app.slice(a, b);
};
const corpo = nome => trecho(`function ${nome}(`, '\nfunction ');

const contexto = { Array, Object, Set, Map, Number, String, Boolean, Math };
vm.createContext(contexto);
vm.runInContext([
    trecho('function modeloKey(', 'const MODELOS'),
    trecho('const MARCAS_SITE', '\n'),
    trecho('function motoServeAoLead(', '\n}\n') + '\n}',
    trecho('function cruzarEstoque(', '\ncruzarEstoque();'),
    trecho('function contarModalidades(', '\nfunction renderOverviewGargalosFinBento('),
].join('\n'), contexto);

// 1. Estoque × lead: tudo o que cruzarEstoque casou continua no lead depois de aplicarVendas
{
    const ESTOQUE = [
        { url: 'u1', nome: 'HONDA CB600F 2012/2012', marca: 'Honda' },     // nome curto no site
        { url: 'u2', nome: 'YAMAHA NMAX 160 2023/2023', marca: 'Yamaha' },  // lead com versão no modelo
        { url: 'u3', nome: 'YAMAHA MT-07 ABS 2022/2022', marca: 'Yamaha' }, // casamento direto (já funcionava)
    ];
    const MODELOS = { CB600FHORNET: { nome: 'CB 600F Hornet', marca: 'Honda' }, NMAX160ABS: { nome: 'NMAX 160 ABS', marca: 'Yamaha' },
        MT07: { nome: 'MT-07', marca: 'Yamaha' }, CB500F: { nome: 'CB 500F', marca: 'Honda' } };
    const conversas = [
        { id: 'a', modelo: 'CB 600F Hornet', marca: 'Honda', _diasParado: 3 },
        { id: 'b', modelo: 'NMAX 160 ABS', marca: 'N/I', _diasParado: 3 },
        { id: 'c', modelo: 'MT-07', marca: 'Yamaha', _diasParado: 3 },
        { id: 'd', modelo: 'CB 500F', marca: 'Honda', _diasParado: 3 },  // sem moto no estoque
    ];
    conversas.forEach(c => { c._mk = contexto.modeloKey(c.modelo); });
    Object.assign(contexto, { D: { conversas }, ESTOQUE, SAIDAS: [], MODELOS });
    contexto.cruzarEstoque();
    const doCruzamento = Object.fromEntries(conversas.map(c => [c.id, Array.from(c._estoque, it => it.url)]));
    assert.deepEqual(doCruzamento, { a: ['u1'], b: ['u2'], c: ['u3'], d: [] }, 'cruzarEstoque (referência)');

    // A mesma conta de aplicarVendas, com a regra que ela usa
    assert.match(corpo('aplicarVendas'), /\.filter\(e => motoServeAoLead\(e, c\._mk, marca\)\)/, 'aplicarVendas usa motoServeAoLead');
    const chaves = ESTOQUE.map(it => ({ it, nome: contexto.modeloKey(it.nome), marca: contexto.modeloKey(it.marca) }));
    const doLead = c => {
        const marca = c.marca === 'N/I' || !c.marca ? null : contexto.modeloKey(c.marca);
        return chaves.filter(e => contexto.motoServeAoLead(e, c._mk, marca)).map(e => e.it.url);
    };
    conversas.forEach(c => doCruzamento[c.id].forEach(url =>
        assert.ok(doLead(c).includes(url), `lead ${c.id} perdeu a moto ${url} que cruzarEstoque tinha casado`)));
    assert.deepEqual(doLead(conversas[0]), ['u1'], 'estoque "CB600F" × lead "CB 600F Hornet"');
    assert.deepEqual(doLead(conversas[1]), ['u2'], 'estoque "NMAX 160" × lead "NMAX 160 ABS"');

    // A regra direta continua: modelo no nome da moto, marca batendo quando conhecida (vale para o modelo corrigido
    // pelo time, que pode não estar em MODELOS e por isso não está nas chaves da moto)
    assert.deepEqual(doLead({ _mk: 'MT07', marca: 'Yamaha' }), ['u3']);
    assert.deepEqual(doLead({ _mk: 'CB600F', marca: 'Honda' }), ['u1'], 'modelo corrigido pelo time, fora de MODELOS');
    assert.deepEqual(doLead({ _mk: 'CB600F', marca: 'Yamaha' }), [], 'marca diferente não casa pelo nome');
    // Pela chave, vale a marca do modelo (a de MODELOS, conferida com a da moto em cruzarEstoque), como no lado da moto
    // ("quem procurou" conta o lead pela chave): lead "MT-07" com a marca errada fica com a MT-07 do estoque
    assert.deepEqual(doLead({ _mk: 'MT07', marca: 'Honda' }), ['u3']);
}

// 2. Barra de modalidades: "Outros" é quem não está em nenhuma; quem está em duas conta uma vez só
{
    const lead = (n, campos) => Array.from({ length: n }, () => ({ ...campos }));
    const R = [
        ...lead(2, { fin_tentou: true, tipo_negocio: 'troca', forma_pagto: 'Financiamento + Troca' }),
        ...lead(1, { fin_tentou: true, forma_pagto: 'Financiamento' }),
        ...lead(1, { tipo_negocio: 'troca', forma_pagto: 'Troca' }),
        ...lead(6, { forma_pagto: 'Não identificada' }),
    ];
    const m = contexto.contarModalidades(R);
    assert.deepEqual([m.nFin, m.nTroca, m.nAVista, m.nOutros], [3, 3, 0, 6]);

    const R2 = [...R, ...lead(2, { tipo_negocio: 'troca', forma_pagto: 'À vista' }), ...lead(1, { forma_pagto: 'Dinheiro / PIX' })];
    const m2 = contexto.contarModalidades(R2);
    assert.deepEqual([m2.nFin, m2.nTroca, m2.nAVista, m2.nOutros], [3, 5, 3, 6]);
    // Sobreposição grande: antes dava negativo e virava 0
    const m3 = contexto.contarModalidades([...lead(4, { fin_tentou: true, tipo_negocio: 'troca' }), ...lead(1, {})]);
    assert.equal(m3.nOutros, 1);
    assert.equal(contexto.contarModalidades([]).nOutros, 0);

    const render = corpo('renderOverviewGargalosFinBento');
    assert.match(render, /= contarModalidades\(R\);/, 'a Visão geral conta pela mesma função');
    assert.doesNotMatch(render, /total - nFin/, 'sem a subtração antiga');
}

console.log('Cruzamentos do painel: estoque do lead igual ao de cruzarEstoque depois de aplicarVendas, e "Outros" da barra de modalidades sem descontar duas vezes.');
