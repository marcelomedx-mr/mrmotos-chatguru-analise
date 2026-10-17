// Regras de venda decididas pelo dono (docs/memoria/decisoes.md). Se um teste daqui falhar, a regra
// mudou: confirme com o dono antes de ajustar o teste.
const assert = require('assert/strict');
const fs = require('fs');
const vm = require('vm');
const contexto = { document: { addEventListener() {} } };
vm.createContext(contexto);
vm.runInContext(fs.readFileSync(process.argv[2], 'utf8'), contexto);
const status = (c, registro = null, conferido = true) => contexto.statusVendaLocal(c, registro, () => conferido);
const fechou = tipo => ({ funil: 'fechamento', tipo_negocio: tipo });

// A decisão do time sempre vale, em qualquer tipo de negócio e etapa
assert.equal(status(fechou('compra'), { status: 'confirmada' }), 'confirmada');
assert.equal(status(fechou('compra'), { status: 'negada' }), 'negada');
assert.equal(status({ funil: 'sondagem', tipo_negocio: 'consignacao' }, { status: 'confirmada' }), 'confirmada');

// A IA só sugere venda em fechamento de compra ou troca (ou sem tipo identificado)
assert.equal(status(fechou('compra')), 'sugerida');
assert.equal(status(fechou('troca')), 'sugerida');
assert.equal(status(fechou(undefined)), 'sugerida');

// Consignação, venda para a loja e outros negócios nunca viram venda sugerida
assert.equal(status(fechou('consignacao')), '');
assert.equal(status(fechou('venda_para_loja')), '');
assert.equal(status(fechou('outro')), '');

// Antes do fechamento não há sugestão; análise desatualizada e não conferida também não sugere
assert.equal(status({ funil: 'negociacao', tipo_negocio: 'compra' }), '');
assert.equal(status(fechou('compra'), null, false), '');

// Compra lançada no RevendaMais com o telefone da conversa confirma a venda sozinha, em qualquer etapa;
// a decisão do time continua valendo, e quem já tinha comprado antes de escrever (pós-venda) não conta
const comprou = (pos_venda = false) => ({ funil: 'sondagem', tipo_negocio: 'compra', compra_rm: { data: '2026-10-14', pos_venda } });
assert.equal(status(comprou()), 'confirmada');
assert.equal(status(comprou(), null, false), 'confirmada');
assert.equal(status(comprou(), { status: 'negada' }), 'negada');
assert.equal(status(comprou(true)), '');

assert.equal(contexto.negocioDeCompra('compra') && contexto.negocioDeCompra('troca'), true);
assert.equal(contexto.negocioDeCompra('consignacao') || contexto.negocioDeCompra('venda_para_loja'), false);
console.log('Regras de venda: confirmação do time, sugestão só em compra/troca, consignação fora.');
