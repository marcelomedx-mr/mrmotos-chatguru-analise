const { spawn } = require('child_process');
const path = require('path');
const fs = require('fs');
const { chromium } = require('playwright');
(async () => {
    const base = process.argv[2], port = 8800 + Math.floor(Math.random() * 90);
    const srv = spawn(process.env.PYTHON || 'python3', [path.join(base, 'servidor.py'), '--so-local', '--sem-vigia', '--porta', String(port)], { cwd: base, stdio: 'ignore' });
    let browser;
    try {
        const url = `http://127.0.0.1:${port}`;
        for (let i = 0; i < 50; i++) {
            try { if ((await fetch(url + '/login.html')).ok) break; } catch (e) {}
            await new Promise(r => setTimeout(r, 200));
        }
        browser = await chromium.launch();
        const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
        const erros = [];
        page.on('pageerror', e => erros.push(e.message));
        await page.route(/fonts\.(googleapis|gstatic)\.com/, r => r.fulfill({ contentType: 'text/css', body: '' }));
        await page.goto(url);
        if (!page.url().endsWith('/login.html')) throw new Error('Não redirecionou para login');
        await page.fill('#usuario', 'teste'); await page.fill('#senha', 'senha-sintetica-123');
        const prints = process.env.MRMOTOS_TEST_PRINTS;
        if (prints) { fs.mkdirSync(prints, { recursive: true }); await page.screenshot({ path: path.join(prints, 'login-celular.png') }); }
        await page.click('button[type=submit]');
        await page.waitForURL(url + '/');
        await page.waitForFunction(() => modoServidor);
        await page.evaluate(() => openLeadModal(D.conversas[0].id));
        const cabe = await page.evaluate(() => {
            const nome = document.getElementById('mNome').getBoundingClientRect();
            const fechar = document.getElementById('btnCloseModal').getBoundingClientRect();
            return nome.right <= innerWidth && fechar.right <= innerWidth;
        });
        if (!cabe) throw new Error('Nome longo ou botão fechar ultrapassou a tela do celular');
        await page.click('#mAjustes summary');
        await page.selectOption('#ajustesForm select[name=funil]', 'proposta');
        await page.fill('#ajustesForm input[name=obs]', 'Conferência sintética');
        if (prints) { await page.locator('#ajustesForm button').scrollIntoViewIfNeeded(); await page.screenshot({ path: path.join(prints, 'correcao-celular.png') }); }
        await page.click('#ajustesForm button');
        await page.waitForFunction(() => document.getElementById('ajusteAviso')?.textContent.includes('Conferência salva'));
        const id = await page.evaluate(() => modalLeadId);
        await page.reload();
        await page.waitForFunction(() => modoServidor);
        if (!(await page.evaluate(cid => ajustesLeads[cid]?.campos.funil === 'proposta', id))) throw new Error('Correção não persistiu');
        const protegido = await page.evaluate(cid => {
            const c = D.conversas.find(c => c.id === cid);
            c.total_msgs++;
            aplicarVendas();
            return c._ajusteDesatualizado && c.funil === c._baseLocal.funil;
        }, id);
        if (!protegido) throw new Error('Correção antiga continuou sobrepondo mensagens novas');
        const pendente = await page.evaluate(cid => {
            const c = D.conversas.find(c => c.id === cid);
            c._baseLocal.funil = 'fechamento'; c.validade_ia.estado = 'desatualizada';
            aplicarVendas();
            return !c._fechado && c._vendaStatus !== 'sugerida';
        }, id);
        if (!pendente) throw new Error('Fechamento desatualizado escondeu cliente da fila');
        await page.click('#btnSair');
        await page.waitForURL(url + '/login.html');
        const codigo = await page.evaluate(async () => (await fetch('/api/eu')).status);
        if (codigo !== 401) throw new Error('Sessão continuou válida após sair');
        if (erros.length) throw new Error(erros.join('\n'));
        console.log('Login, correção persistente e saída conferidos no celular.');
    } finally { if (browser) await browser.close(); srv.kill(); }
})().catch(e => { console.error(e); process.exit(1); });
