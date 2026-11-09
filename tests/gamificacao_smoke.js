// tests/gamificacao_smoke.js — abre o sandbox de uma base sintética com o jogo do atendimento ligado e roda
// tests/gamificacao_verificacoes.js no computador (1440×900) e no celular (375×812), com o relógio em 22/09/2026 17:40.
//   node tests/gamificacao_smoke.js /caminho/da/base [pasta_dos_prints]
// Quem prepara a base (com o bloco gamificacao) é tests/test_gamificacao_navegador.py.
const { sortearPorta } = require('./porta_livre');
const { spawn } = require('child_process');
const path = require('path');
const fs = require('fs');

function carregarPlaywright() {
    for (const p of ['playwright', '/opt/node22/lib/node_modules/playwright']) {
        try { return require(p); } catch (e) { /* tenta o próximo */ }
    }
    throw new Error('Pacote playwright não encontrado (npm i playwright)');
}

async function esperarPorta(url, tentativas = 75) {
    for (let i = 0; i < tentativas; i++) {
        try { const r = await fetch(url); if (r.ok) return; } catch (e) { /* ainda subindo */ }
        await new Promise(r => setTimeout(r, 200));
    }
    throw new Error('servidor do sandbox não respondeu em ' + url);
}

(async () => {
    const base = path.resolve(process.argv[2] || '.');
    const prints = process.argv[3] ? path.resolve(process.argv[3]) : null;
    if (prints) fs.mkdirSync(prints, { recursive: true });
    const porta = await sortearPorta(() => 8900 + Math.floor(Math.random() * 90));
    const srv = spawn(process.env.PYTHON || 'python3', [path.join(base, 'servidor_sandbox.py'), '--sintetico', base, '--porta', String(porta)],
        { cwd: base, stdio: 'ignore' });
    const url = `http://127.0.0.1:${porta}/`;
    const problemas = [];
    const { chromium } = carregarPlaywright();
    const exe = fs.existsSync('/opt/pw-browsers/chromium/chrome') ? '/opt/pw-browsers/chromium/chrome' : undefined;
    let browser;
    try {
        await esperarPorta(url);
        browser = await chromium.launch(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH } : exe ? { executablePath: exe } : {});
        const telas = [
            ['computador', { viewport: { width: 1440, height: 900 } }],
            ['celular', { viewport: { width: 375, height: 812 }, isMobile: true, hasTouch: true }],
        ];
        let decidida = false;
        for (const [nome, opcoes] of telas) {
            for (const tema of ['dark', 'light']) {
                const contexto = await browser.newContext({ ...opcoes, timezoneId: 'America/Sao_Paulo', locale: 'pt-BR', bypassCSP: true, colorScheme: tema });
                const page = await contexto.newPage();
                await page.clock.setFixedTime(new Date('2026-09-22T17:40:00-03:00'));
                const tag = `[${nome}, tema ${tema === 'dark' ? 'escuro' : 'claro'}]`;
                page.on('pageerror', e => problemas.push(`${tag} erro de JS: ${e.message}`));
                page.on('console', m => { if (m.type() === 'error' && !/cadencia_retomada\.js/.test(m.text())) problemas.push(`${tag} console: ${m.text()}`); });
                const pronta = async () => {
                    await page.goto(url, { waitUntil: 'load' });
                    await page.waitForFunction(() => typeof modoServidor !== 'undefined' && modoServidor && !document.getElementById('carregandoDados'), null, { timeout: 20000 });
                    await page.waitForTimeout(500);
                    await page.addScriptTag({ path: path.join(__dirname, 'gamificacao_verificacoes.js') });
                    await page.addScriptTag({ path: path.join(__dirname, 'avaliacao_verificacoes.js') });
                };
                await pronta();
                (await page.evaluate(o => window.__verificarJogo(o), { celular: nome === 'celular' })).forEach(p => problemas.push(`${tag} ${p}`));
                // Avaliação do atendimento: a contestação pendente da base é decidida de verdade só na primeira rodada
                (await page.evaluate(o => window.__verificarAvaliacao(o), { celular: nome === 'celular', jogo: true, decidir: !decidida }))
                    .forEach(p => problemas.push(`${tag} ${p}`));
                decidida = true;
                if (prints) {
                    await page.evaluate(() => { document.getElementById('tab-sellers').click(); mostrarVisao('sellers', 'time'); mostrarVistaTime('avaliacao'); });
                    await page.waitForTimeout(300);
                    await page.screenshot({ path: path.join(prints, `avaliacao-${nome}-${tema}-gerente.png`), fullPage: true });
                    await page.evaluate(() => { document.querySelector('#tblAvaliacao tbody tr[data-aval-pessoa]')?.click(); });
                    await page.waitForTimeout(300);
                    await page.screenshot({ path: path.join(prints, `avaliacao-${nome}-${tema}-pessoa.png`), fullPage: true });
                    await page.evaluate(() => { const b = D.avaliacao; window.__avalComoVendedor(Object.keys(b.vendedores).sort()[0]); renderAvaliacao(); });
                    await page.waitForTimeout(300);
                    await page.screenshot({ path: path.join(prints, `avaliacao-${nome}-${tema}-vendedor.png`), fullPage: true });
                    await page.evaluate(() => { window.__avalComoGerente(); renderAvaliacao(); });
                }
                if (prints) {
                    await page.evaluate(() => { document.getElementById('tab-sellers').click(); document.querySelector('[data-visao-aba="sellers"][data-visao="desafio"]').click(); renderDesafio(); });
                    await page.waitForTimeout(300);
                    await page.screenshot({ path: path.join(prints, `jogo-${nome}-${tema}-gerente.png`), fullPage: true });
                    await page.evaluate(() => { window.__jogoComoVendedor(); renderDesafio(); });
                    await page.screenshot({ path: path.join(prints, `jogo-${nome}-${tema}-vendedor.png`), fullPage: true });
                    await page.evaluate(() => window.__jogoComoGerente());
                }
                await pronta();   // recarrega: o aviso já visto não pode voltar
                (await page.evaluate(() => window.__verificarJogoRecarga())).forEach(p => problemas.push(`${tag} ${p}`));
                await contexto.close();
            }
        }
    } catch (e) {
        problemas.push('falha no teste: ' + e.message);
    } finally {
        if (browser) await browser.close();
        srv.kill();
    }
    if (problemas.length) {
        console.error([...new Set(problemas)].join('\n'));
        process.exit(1);
    }
    console.log('Jogo ok: vista Desafio no computador e no celular, nos dois temas; carteira, mini-cartão e aviso uma vez só;'
        + ' avaliação do atendimento (gerente, carteira, contestação e decisão)');
})();
