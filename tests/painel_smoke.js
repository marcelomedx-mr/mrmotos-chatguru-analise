// tests/painel_smoke.js — abre o painel de uma base sintética no Chromium e procura problemas.
//
//   python tests/sintetico.py /tmp/base
//   node tests/painel_smoke.js /tmp/base [pasta_dos_prints]
//
// Sobe o servidor.py da base (sem senha, só local), passa por todas as abas, abre fichas e a fila,
// e falha se aparecer erro de JavaScript ou se algum nome malicioso da base executar código.
// Requer o pacote "playwright" (npm i -g playwright) e o Chromium dele.

const { sortearPorta } = require('./porta_livre');
const { spawn } = require('child_process');
const path = require('path');
const fs = require('fs');

function carregarPlaywright() {
    for (const p of ['playwright', '/opt/node22/lib/node_modules/playwright']) {
        try { return require(p); } catch (e) { /* tenta o próximo */ }
    }
    throw new Error('Pacote playwright não encontrado (npm i -g playwright)');
}

async function esperarPorta(url, tentativas = 50) {
    for (let i = 0; i < tentativas; i++) {
        try { const r = await fetch(url); if (r.ok) return; } catch (e) { /* ainda subindo */ }
        await new Promise(r => setTimeout(r, 200));
    }
    throw new Error('servidor não respondeu em ' + url);
}

// Pelo menu lateral, como a equipe faz; no celular ele é uma gaveta que abre pelo "Mais" da barra de abas
// (visual Apple) ou pelo botão do topo
async function escolherAba(page, aba) {
    if (await page.locator('[data-tabbar="mais"]').isVisible()) await page.click('[data-tabbar="mais"]');
    else if (await page.locator('#btnMenu').isVisible()) await page.click('#btnMenu');
    await page.click(`.nav-tab[data-tab="${aba}"]`);
}

(async () => {
    const base = path.resolve(process.argv[2] || '.');
    const prints = process.argv[3] ? path.resolve(process.argv[3]) : null;
    if (prints) fs.mkdirSync(prints, { recursive: true });
    // Fora das portas da loja e dos previews (a 8700-8789 tinha o Dossiê e o ig-intel): test_portas_dos_testes.py
    const porta = await sortearPorta(() => 9100 + Math.floor(Math.random() * 90));
    const srv = spawn(process.env.PYTHON || 'python3', [path.join(base, 'servidor.py'), '--so-local', '--sem-senha', '--sem-vigia', '--porta', String(porta)],
        { cwd: base, stdio: 'ignore' });
    const url = `http://127.0.0.1:${porta}/`;
    const problemas = [];
    const { chromium } = carregarPlaywright();
    const exe = fs.existsSync('/opt/pw-browsers/chromium/chrome') ? '/opt/pw-browsers/chromium/chrome' : undefined;
    let browser;
    try {
        await esperarPorta(url);
        browser = await chromium.launch(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH } : exe ? { executablePath: exe } : {});
        for (const [nome, viewport] of [['largo', { width: 1440, height: 900 }], ['lateral', { width: 480, height: 900 }], ['celular', { width: 390, height: 844 }]]) {
            const page = await browser.newPage({ viewport });
            page.on('pageerror', e => problemas.push(`[${nome}] erro de JS: ${e.message}`));
            page.on('console', m => { if (m.type() === 'error') problemas.push(`[${nome}] console: ${m.text()}`); });
            // Sem internet no teste: fontes vazias e, para comparar com versões antigas do painel que
            // buscavam o Chart.js no CDN, o arquivo local
            await page.route(/fonts\.(googleapis|gstatic)\.com/, r => r.fulfill({ status: 200, contentType: 'text/css', body: '' }));
            await page.route(/cdn\.jsdelivr\.net\/npm\/chart\.js/, r => r.fulfill({ status: 200, contentType: 'text/javascript',
                body: fs.readFileSync(path.join(__dirname, '..', 'dashboard', 'vendor', 'chart.umd.min.js')) }));
            await page.goto(url, { waitUntil: 'load' });
            await page.waitForTimeout(600);
            // Aviso rejeitado antigo: uma importação posterior deve encerrá-lo. Avisos surgidos
            // durante a rodada e atualizações com falha continuam visíveis.
            if (nome === 'largo') {
                const horario = minutos => new Date(Date.now() - minutos * 60000).toISOString();
                const antigo = { texto: 'CSV antigo rejeitado', em: horario(10) };
                let statusTeste = { aviso_vigia: antigo, avisos: [], arquivos: ['corrigido.csv'],
                    iniciado_em: horario(8), concluido_em: horario(5), ok: true, em_andamento: false };
                await page.route('**/api/status', r => r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(statusTeste) }));
                await page.reload();
                await page.waitForTimeout(400);
                if (await page.locator('#headerUpdate').isVisible()) problemas.push('aviso resolvido ainda visível');
                statusTeste = { ...statusTeste, aviso_vigia: { texto: 'CSV novo rejeitado', em: horario(7) } };
                await page.reload();
                await page.waitForTimeout(400);
                if (!(await page.locator('#headerUpdate').innerText()).includes('pendências') || !(await page.locator('#systemWarnings').textContent()).includes('CSV novo rejeitado')) problemas.push('aviso novo ocultado');
                statusTeste = { ...statusTeste, aviso_vigia: antigo, ok: false };
                await page.reload();
                await page.waitForTimeout(400);
                if (!(await page.locator('#headerUpdate').innerText()).includes('pendências') || !(await page.locator('#systemWarnings').textContent()).includes('CSV antigo rejeitado')) problemas.push('aviso ocultado após falha');
                statusTeste = { avisos: [], arquivos: ['novo.csv'], iniciado_em: horario(4), concluido_em: horario(2), ok:true, em_andamento:false,
                    ultima_execucao: { concluido_em:horario(5), avisos:['áudio antigo vencido'], etapas:{painel:'ok'} } };
                await page.reload();
                await page.waitForTimeout(400);
                if (await page.locator('#headerUpdate').isVisible() || !(await page.locator('#systemWarnings').textContent()).includes('Sem pendências')) problemas.push('rodada concluída não encerrou aviso anterior');
                await page.unroute('**/api/status');
                await page.reload();
                await page.waitForTimeout(400);
            }
            const abas = await page.$$eval('.nav-tab:not([hidden])', els => els.map(e => e.dataset.tab));   // Histórico da IA desligado
            for (const aba of abas) {
                await escolherAba(page, aba);
                await page.waitForTimeout(350);
                if (prints) await page.screenshot({ path: path.join(prints, `${nome}-${aba}.png`), fullPage: nome === 'largo' });
            }
            // Fila: passa o mouse em tudo (dispara onmouseover injetado, se houver)
            await escolherAba(page, 'opportunities');
            // No celular, grupo, prioridade e janela ficam atrás do "Ajustar" (revisão do celular, 2026-11-04)
            const ajustar = page.locator('#oppAjustar');
            if (await ajustar.isVisible() && (await ajustar.getAttribute('aria-expanded')) !== 'true') await ajustar.click();
            if (!(await page.locator('#queueFilters').evaluate(el => el.open))) await page.locator('#queueFilters summary').click();
            await page.selectOption('#oppPrioridade', 'alta,media,baixa').catch(() => {});
            await page.selectOption('#oppJanela', '').catch(() => {});
            await page.waitForTimeout(300);
            // Prazo curto: um elemento coberto por outro esperava 30 s antes de desistir, e 80 deles estouravam o CI.
            // Cobertura de verdade é conferida no teste do sandbox (célula da fila no celular)
            for (const el of (await page.$$('#oppBody button, #oppBody td')).slice(0, 80)) await el.hover({ timeout: 2000 }).catch(() => {});
            // Ficha de um lead com nome malicioso e de um lead comum
            await escolherAba(page, 'leads');
            await page.fill('#filterSearch', 'onmouseover');
            await page.waitForTimeout(400);
            const linha = await page.$('#leadsTableBody tr');
            if (linha) {
                await linha.hover();
                await linha.click();
                await page.waitForTimeout(500);
                if (prints) await page.screenshot({ path: path.join(prints, `${nome}-ficha.png`) });
                await page.keyboard.press('Escape');
            }
            // Busca global: Ctrl+K, digita, Enter abre a ficha
            await page.keyboard.press('Control+k');
            await page.fill('#buscaInput', 'a');
            await page.waitForTimeout(200);
            if (!(await page.$('#buscaResultados li[data-i]'))) problemas.push(`[${nome}] busca sem resultados`);
            await page.keyboard.press('Enter');
            await page.waitForTimeout(300);
            if (!(await page.evaluate(() => document.getElementById('leadModal').style.display === 'flex'))) problemas.push(`[${nome}] busca não abriu a ficha`);
            await page.keyboard.press('Escape');
            // Modo atendimento: abre com a fila, registra com a tecla 1 e o cliente sai da lista
            await page.click('#btnAtender');
            await page.waitForTimeout(400);
            const antes = await page.textContent('#atPosicao');
            if (prints) await page.screenshot({ path: path.join(prints, `${nome}-atender.png`), fullPage: false });
            if (antes) {
                await page.keyboard.press('1');
                await page.waitForTimeout(400);
                const depois = await page.textContent('#atPosicao');
                const total = s => parseInt((s || '').split(' de ')[1] || '0', 10);
                if (!(total(depois) === total(antes) - 1 || (total(antes) === 1 && !depois))) problemas.push(`[${nome}] registro no modo atendimento não tirou o cliente da lista (${antes} → ${depois})`);
                await page.keyboard.press('j');
            }
            await page.keyboard.press('Escape');
            if (await page.evaluate(() => !document.getElementById('atender').hidden)) problemas.push(`[${nome}] Esc não fechou o modo atendimento`);
            // Tema claro
            await page.click('#btnTema');
            await page.waitForTimeout(300);
            if (prints) await page.screenshot({ path: path.join(prints, `${nome}-claro.png`), fullPage: false });
            await page.click('#btnTema');
            const pwned = await page.evaluate(() => window.__pwned);
            if (pwned) problemas.push(`[${nome}] código injetado pelo nome do cliente executou (__pwned=${pwned})`);
            await page.close();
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
    console.log('Painel ok: sem erros de JS e sem código injetado' + (prints ? ` (prints em ${prints})` : ''));
})();
