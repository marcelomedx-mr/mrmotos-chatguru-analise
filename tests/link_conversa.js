// Link da conversa (spec 010): conversa lida do SellFlux ("sf_<id>") abre no SellFlux; as do ChatGuru, como antes.
// E o texto da leitura do SellFlux no cabeçalho (hora da leitura ou da falha).
// Rodar com: node tests/link_conversa.js sandbox_painel/app.js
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
const constantes = trecho('const CHATGURU_URL_TEMPLATE_PADRAO', 'const FILTROS_STORAGE_KEY');
const funcoes = trecho('function ehSellflux(', '// Pede o link de qualquer conversa');

const ctx = { console };
vm.createContext(ctx);   // sem localStorage: getChatguruTemplate cai no padrão
vm.runInContext(constantes + funcoes + '\nthis.f = { ehSellflux, sistemaDaConversa, chatguruUrl, textoSellflux };', ctx);
const { ehSellflux, sistemaDaConversa, chatguruUrl, textoSellflux } = ctx.f;

assert.equal(chatguruUrl('sf_12345678'), 'https://app.vertachat.com/chats/12345678');
assert.equal(sistemaDaConversa('sf_12345678'), 'SellFlux');
assert.equal(chatguruUrl('a1b2c3d4e5f6a1b2c3d4e5f6'), 'https://s20.chatguru.app/chats#a1b2c3d4e5f6a1b2c3d4e5f6');
assert.equal(sistemaDaConversa('a1b2c3d4e5f6a1b2c3d4e5f6'), 'ChatGuru');
assert.ok(!ehSellflux('sf_') && !ehSellflux('sf_12a') && !ehSellflux('xsf_1') && !ehSellflux(null));

assert.equal(textoSellflux(null), '');
assert.equal(textoSellflux({ lido_em: null, falha: null }), 'SellFlux ainda não lido');
const lido = textoSellflux({ lido_em: '2026-10-29T17:00:00Z', falha: null });
assert.match(lido, /^SellFlux lido às \d{2}:\d{2}$/);
const falhou = textoSellflux({ lido_em: '2026-10-29T17:00:00Z', falha: { em: '2026-10-29T17:10:00Z', motivo: 'chatList: Chave não encontrada' } });
assert.match(falhou, /^não consegui consultar o SellFlux às \d{2}:\d{2} \(última leitura às \d{2}:\d{2}\)$/);
assert.ok(!falhou.includes('Chave'));   // o motivo técnico não vai para a tela

// Cabeçalho (renderFrescor): a idade da base é a do ChatGuru; com a análise do ChatGuru desligada
// (MRMOTOS_CHATGURU_CSV=0 → meta.chatguru_csv false), vale a última mensagem e não se pede exportação
const frescor = trecho('function renderFrescor(', 'function initTabs(');
const cabecalho = meta => {
    const el = { textContent: '', classList: { toggle(nome, ligado) { el.stale = ligado; } } };
    const c2 = { document: { getElementById: () => el }, D: { meta }, Date, Math, textoSellflux,
                 formatDate: iso => String(iso).slice(0, 10) };
    vm.createContext(c2);
    vm.runInContext(frescor + ';renderFrescor();', c2);
    return el;
};
const velho = '2026-10-01T10:00:00Z', agora = new Date().toISOString();
let el = cabecalho({ chatguru_ate: velho, data_referencia_iso: agora, sellflux: { lido_em: agora, falha: null } });
assert.ok(el.textContent.startsWith('Dados até 2026-10-01') && el.textContent.includes('exporte') && el.stale);
el = cabecalho({ chatguru_csv: false, chatguru_ate: velho, data_referencia_iso: agora, sellflux: { lido_em: agora, falha: null } });
assert.ok(el.textContent.startsWith(`Dados até ${agora.slice(0, 10)}`) && !el.textContent.includes('exporte') && !el.stale);
el = cabecalho({ chatguru_csv: false, data_referencia_iso: velho });
assert.ok(el.stale && !el.textContent.includes('exporte'));

console.log('link da conversa: ok');
