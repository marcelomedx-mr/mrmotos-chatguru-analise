// tests/sandbox_smoke.js — abre o SANDBOX (sandbox_painel/) de uma base sintética no Chromium e confere tudo
// o que vai para a produção na próxima publicação: visual Apple, grupos novos da fila, aviso de quentes, modo
// Atender, conversa no formato do WhatsApp, cartões da aba Motos, menu lateral e tema claro.
//
//   python tests/sintetico.py /tmp/base      (o teste em Python copia sandbox_painel/ para dentro da base)
//   node tests/sandbox_smoke.js /tmp/base [pasta_dos_prints]
//
// Sobe o servidor_sandbox.py da base em modo sintético, abre o painel no computador e no celular com o relógio
// do navegador em 22/09/2026 17:40 (fuso de Brasília), roda tests/sandbox_verificacoes.js dentro da página e falha
// com qualquer problema, erro de JavaScript ou código injetado. Requer o pacote "playwright" (1.45 ou mais novo).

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
    const porta = await sortearPorta(() => 8800 + Math.floor(Math.random() * 90));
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
            ['celular', { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true }],
        ];
        for (const [nome, opcoes] of telas) {
            // bypassCSP: o servidor só aceita scripts do próprio painel; as verificações entram pelo teste
            const contexto = await browser.newContext({ ...opcoes, timezoneId: 'America/Sao_Paulo', locale: 'pt-BR', bypassCSP: true });
            const page = await contexto.newPage();
            await page.clock.setFixedTime(new Date('2026-09-22T17:40:00-03:00'));   // relógio no dia da base
            page.on('pageerror', e => problemas.push(`[${nome}] erro de JS: ${e.message}`));
            // Abertura: registros do time e estoque saem juntos (antes o estoque esperava os registros chegarem e cada
            // um redesenhava a aba). Medido daqui: o relógio falso da página também esvazia o performance dela.
            const saiu = {}, chegou = {};
            page.on('request', r => { const p = new URL(r.url()).pathname; if (!(p in saiu)) saiu[p] = Date.now(); });
            page.on('requestfinished', r => { const p = new URL(r.url()).pathname; if (!(p in chegou)) chegou[p] = Date.now(); });
            page.on('console', m => { if (m.type() === 'error' && !/cadencia_retomada\.js/.test(m.text())) problemas.push(`[${nome}] console: ${m.text()}`); });
            await page.goto(url, { waitUntil: 'load' });
            await page.waitForTimeout(1500);
            if (!saiu['/api/estoque'] || !chegou['/api/retomadas']) problemas.push(`[${nome}] abertura sem /api/retomadas ou /api/estoque`);
            else if (saiu['/api/estoque'] > chegou['/api/retomadas']) problemas.push(`[${nome}] estoque só foi pedido depois de os registros chegarem`);
            await page.addScriptTag({ path: path.join(__dirname, 'avaliacao_verificacoes.js') });
            await page.addScriptTag({ path: path.join(__dirname, 'sandbox_verificacoes.js') });
            const encontrados = await page.evaluate(o => window.__verificarSandbox(o), { celular: nome === 'celular' });
            encontrados.forEach(p => problemas.push(`[${nome}] ${p}`));
            if (prints) await page.screenshot({ path: path.join(prints, `sandbox-${nome}.png`), fullPage: nome === 'computador' });
            await contexto.close();
        }
        // Script que não carrega (o proxy do Tailscale devolvia 502 com muitos pedidos juntos, 2026-10-23): a página
        // recarrega sozinha uma vez; se falhar sempre, troca o "Carregando os dados" por um aviso com "Tentar de novo"
        for (const [cenario, falhas] of [['uma falha', 1], ['sempre falha', 99]]) {
            const contexto = await browser.newContext({ viewport: { width: 1300, height: 800 }, bypassCSP: true });
            const page = await contexto.newPage();
            let restantes = falhas;
            await page.route('**/app.js', r => (restantes-- > 0 ? r.fulfill({ status: 502, body: 'Bad Gateway' }) : r.continue()));
            await page.goto(url, { waitUntil: 'load' });
            if (falhas === 1) {
                const pronta = await page.waitForFunction(() => typeof modoServidor !== 'undefined' && modoServidor && !document.getElementById('carregandoDados'),
                    null, { timeout: 20000 }).then(() => true, () => false);
                if (!pronta) problemas.push(`[${cenario}] o painel não se recuperou sozinho de um script que falhou`);
            } else {
                const aviso = await page.waitForFunction(() => /Tentar de novo/.test(document.getElementById('carregandoDados')?.textContent || ''),
                    null, { timeout: 20000 }).then(() => true, () => false);
                if (!aviso) problemas.push(`[${cenario}] sem o aviso "Tentar de novo" quando o script falha sempre`);
            }
            await contexto.close();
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
    console.log('Sandbox ok: visual Apple, filas novas, aviso de quentes, Atender, conversa, aba Motos, menu e tema claro' + (prints ? ` (prints em ${prints})` : ''));
})();
