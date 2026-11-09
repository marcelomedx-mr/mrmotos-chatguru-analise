// O texto do app.js do painel, que foi dividido por tela (spec 019, frente H): os pedaços juntos na ordem do
// index.html. Os testes recortam funções pelo nome (trecho, funcao, corpo); com este ajudante recortam do mesmo texto,
// esteja a função no app.js ou no arquivo da tela. Na produção (dashboard/) ainda sem a divisão, é só o app.js.
//   const { fonteDoPainel } = require('./fonte_do_painel');
//   const app = fonteDoPainel(process.argv[2]);   // sandbox_painel/app.js (ou a pasta)
const fs = require('fs');
const path = require('path');

// Os arquivos que saíram do app.js, na ordem do index.html. Arquivo novo de tela entra aqui, no index.html e em
// ARQUIVOS_DO_PAINEL (servidor.py); tests/test_divisao_painel.py confere os três.
const PECAS_DO_APP = ['app.js', 'visao.js', 'fila.js', 'atendimento.js', 'motos.js', 'funil.js', 'leads.js',
    'ferramentas.js', 'atender.js', 'celular.js'];

function pecasDoPainel(caminho) {
    const pasta = fs.statSync(caminho).isDirectory() ? caminho : path.dirname(caminho);
    const html = fs.readFileSync(path.join(pasta, 'index.html'), 'utf8');
    const pecas = [...html.matchAll(/<script src="([^"?]+)/g)].map(m => m[1]).filter(s => PECAS_DO_APP.includes(s));
    if (!pecas.includes('app.js')) throw new Error(`app.js fora do index.html de ${pasta}`);
    return pecas.map(s => path.join(pasta, s));
}

function fonteDoPainel(caminho) {
    return pecasDoPainel(caminho).map(p => fs.readFileSync(p, 'utf8')).join('\n');
}

module.exports = { PECAS_DO_APP, pecasDoPainel, fonteDoPainel };
