// Vendas do RevendaMais ligadas às conversas (cascata de 2026-11-07, vendas_rm.py): só certo, forte e revisado contam
// como venda confirmada; o provável (mesma moto e vendedor) aparece e fica fora das contas. Se falhar, a regra mudou:
// confirme com o dono antes de ajustar o teste.
const assert = require('assert/strict');
const fs = require('fs');
const vm = require('vm');
const contexto = { document: { addEventListener() {} } };
vm.createContext(contexto);
vm.runInContext(fs.readFileSync(process.argv[2], 'utf8'), contexto);
const status = (c, registro = null, conferido = true) => contexto.statusVendaLocal(c, registro, () => conferido);
const ligada = (metodo, confianca, extra = {}) => ({ funil: 'sondagem', tipo_negocio: 'compra',
    venda_rm: { data: '2026-10-20', vendedor: 'X', veiculo: 'HONDA CB 500 X', ano: '2023', metodo, confianca, ...extra } });

// compra_rm do telefone (formato de antes, sem confiança) conta; o pós-venda não
assert.equal(contexto.vendaRMConta({ data: '2026-10-14', pos_venda: false }), true);
assert.equal(contexto.vendaRMConta({ data: '2026-10-14', pos_venda: true }), false);
assert.equal(contexto.vendaRMConta(null), false);

// venda_rm: certo (telefone), forte (nome) e revisado confirmam a venda em qualquer etapa
assert.equal(status(ligada('telefone', 'certo')), 'confirmada');
assert.equal(status(ligada('nome', 'forte')), 'confirmada');
assert.equal(status(ligada('revisado', 'certo')), 'confirmada');
assert.equal(status(ligada('nome', 'forte'), null, false), 'confirmada');
// a decisão do time continua valendo
assert.equal(status(ligada('nome', 'forte'), { status: 'negada' }), 'negada');

// provável (moto) não confirma: fora do fechamento não vira nada; no fechamento fica só a sugestão da IA
assert.equal(status(ligada('moto', 'provavel')), '');
assert.equal(status({ ...ligada('moto', 'provavel'), funil: 'fechamento' }), 'sugerida');
assert.equal(contexto.vendaRMConta({ metodo: 'moto', confianca: 'provavel' }), false);
assert.equal(contexto.vendaRMConta({ metodo: 'nome', confianca: 'forte', pos_venda: true }), false);

// Como a venda foi ligada: a ficha e a lista do Estoque dizem o método
assert.match(contexto.ligacaoVendaRM({ data: '2026-10-14', pos_venda: false }).frase, /telefone/);
assert.equal(contexto.ligacaoVendaRM(undefined).curto, 'mesmo telefone');
assert.match(contexto.ligacaoVendaRM({ metodo: 'nome' }).frase, /nome do comprador/);
assert.match(contexto.ligacaoVendaRM({ metodo: 'revisado' }).curto, /conferida/);
assert.match(contexto.ligacaoVendaRM({ metodo: 'moto' }).curto, /provável/);
console.log('Vendas do RevendaMais: certo, forte e revisado contam; provável não.');
