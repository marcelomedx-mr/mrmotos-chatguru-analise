// Porta livre para o servidor que um teste de navegador sobe. No Windows o http.server do Python liga SO_REUSEADDR
// e sobe sem erro numa porta já ocupada, dividindo os pedidos com o outro programa (09/11/2026: o serviço da ASUS na
// 9012 respondia no lugar do painel e o teste de refino falhava com "modoServidor is not defined"). Por isso o
// sorteio só aceita uma porta que o Node consegue ocupar (e solta) antes de passar ao servidor.
const net = require('node:net');

function portaLivre(porta) {
    return new Promise(resolve => {
        const s = net.createServer();
        s.once('error', () => resolve(false));
        s.listen({ port: porta, host: '127.0.0.1', exclusive: true }, () => s.close(() => resolve(true)));
    });
}

// sortear: função que devolve uma porta da faixa do teste (mantenha o formato "N + Math.floor(Math.random() * M)",
// que tests/test_portas_dos_testes.py lê para conferir que a faixa não cai em sistema no ar nem em preview)
async function sortearPorta(sortear, tentativas = 40) {
    for (let i = 0; i < tentativas; i++) {
        const porta = sortear();
        if (await portaLivre(porta)) return porta;
    }
    throw new Error('nenhuma porta livre na faixa do teste');
}

module.exports = { portaLivre, sortearPorta };
