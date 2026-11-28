// Busca por telefone na lista de Leads (applyFilters) e no Ctrl+K (renderBusca). O ChatGuru grava o número também no
// formato antigo do WhatsApp, sem o 9 ('556299991234'), e o vendedor digita o número como aparece no celular
// ('62 99999-1234'). Até 2026-11-08 a comparação era por pedaço cru e dava "nenhum cliente" (bug de 2026-11-08).
// Rodar com: node tests/busca_telefone.js sandbox_painel/app.js   (ou dashboard/app.js)
// Só números inventados.
const assert = require('assert/strict');
const fs = require('fs');
const vm = require('vm');

const app = require('./fonte_do_painel').fonteDoPainel(process.argv[2]);   // o app.js e as telas que saíram dele
const trecho = (inicio, fim) => {
    const a = app.indexOf(inicio), b = app.indexOf(fim, a + inicio.length);
    assert.ok(a >= 0 && b > a, `trecho ${inicio} … ${fim} não encontrado em ${process.argv[2]}`);
    return app.slice(a, b);
};

const contexto = { String };
vm.createContext(contexto);
vm.runInContext(trecho('function digitosTelefone(', '\nfunction applyFilters('), contexto);
const casa = contexto.telefoneCasa;

// 1. Formato antigo gravado (sem o 9) × busca com o 9, com e sem DDD
assert.equal(casa('556299991234', '62999991234'), true, 'gravado sem o 9, digitado com DDD e o 9');
assert.equal(casa('556299991234', '999991234'), true, 'gravado sem o 9, digitado sem DDD com o 9');
// 2. Gravado com o 9 × busca sem o 9
assert.equal(casa('5562999991234', '6299991234'), true, 'gravado com o 9, digitado sem o 9');
assert.equal(casa('5562999991234', '556299991234'), true, 'gravado com o 9, digitado com 55 e sem o 9');
// 3. O que já achava continua achando: pedaço do número em qualquer formato
assert.equal(casa('5562999991234', '62999991234'), true);
assert.equal(casa('5562999991234', '99991234'), true, 'os 8 últimos dígitos');
assert.equal(casa('556299991234', '99991234'), true);
assert.equal(casa('5562999991234', '6299'), true, 'começo do número');
// 4. Número diferente, busca curta demais ou lead sem telefone não casam
assert.equal(casa('5562999991234', '62888881234'), false);
assert.equal(casa('556299991234', '62988881234'), false);
assert.equal(casa('5562999991234', '999'), false, 'menos de 4 dígitos não busca por telefone');
assert.equal(casa('', '62999991234'), false);

// 5. As duas buscas usam a mesma regra
const corpo = nome => trecho(`function ${nome}(`, '\nfunction ');
assert.match(corpo('applyFilters'), /telefoneCasa\(c\.whatsapp \|\| '', searchDigits\)/, 'lista de Leads usa telefoneCasa');
assert.match(corpo('renderBusca'), /telefoneCasa\(c\.whatsapp \|\| '', digitos\)/, 'Ctrl+K usa telefoneCasa');

console.log('Busca por telefone: formato antigo do WhatsApp (sem o 9) e o novo se acham nos dois sentidos, na lista de Leads e no Ctrl+K.');
