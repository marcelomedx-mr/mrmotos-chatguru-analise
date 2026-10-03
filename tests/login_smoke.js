const { spawn } = require('child_process');
const path = require('path');
const fs = require('fs');
const { chromium } = require('playwright');
(async () => {
    const base = process.argv[2], analises = process.argv[3], port = 8800 + Math.floor(Math.random() * 90);
    const srv = spawn(process.env.PYTHON || 'python3', [path.join(base, 'servidor.py'), '--so-local', '--sem-vigia', '--porta', String(port)], { cwd: base, stdio: 'ignore' });
    let browser;
    try {
        const url = `http://127.0.0.1:${port}`;
        for (let i = 0; i < 50; i++) {
            try { if ((await fetch(url + '/login.html')).ok) break; } catch (e) {}
            await new Promise(r => setTimeout(r, 200));
        }
        browser = await chromium.launch(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH } : {});
        const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
        const erros = [];
        page.on('pageerror', e => erros.push(e.message));
        await page.route(/fonts\.(googleapis|gstatic)\.com/, r => r.fulfill({ contentType: 'text/css', body: '' }));
        await page.goto(url);
        if (!page.url().endsWith('/login.html')) throw new Error('Não redirecionou para login');
        await page.fill('#usuario', 'teste'); await page.fill('#senha', 'senha-sintetica-123');
        await page.click('[data-password="senha"]');
        if (await page.getAttribute('#senha', 'type') !== 'text') throw new Error('Mostrar senha não funciona');
        await page.click('[data-password="senha"]');
        if (await page.getAttribute('#senha', 'type') !== 'password' || await page.inputValue('#senha') !== 'senha-sintetica-123') throw new Error('Ocultar senha alterou o valor');
        const prints = process.env.MRMOTOS_TEST_PRINTS;
        if (prints) { fs.mkdirSync(prints, { recursive: true }); await page.screenshot({ path: path.join(prints, 'login-celular.png') }); }
        await page.click('button[type=submit]');
        await page.waitForURL(url + '/');
        await page.waitForFunction(() => modoServidor);
        await page.selectOption('#navegacaoCompacta','history');
        await page.waitForFunction(() => !document.getElementById('historicoConteudo').hidden);
        await page.selectOption('#historicoTamanho','50');
        await page.waitForFunction(() => !document.getElementById('historicoConteudo').hidden);
        if (!(await page.textContent('#historicoTotal')).startsWith(analises + ' registros')) throw new Error('Histórico não mostra últimas análises');
        await page.selectOption('#historicoFonte', 'chamadas');
        await page.waitForFunction(() => !document.getElementById('historicoConteudo').hidden && document.getElementById('historicoTotal').textContent.includes('56'));
        if (!(await page.textContent('#historicoKpis')).includes('825')) throw new Error('Tokens do histórico incorretos');
        if (!(await page.textContent('#historicoKpis')).includes('Custo estimado em reais')) throw new Error('Custo em reais ausente');
        if (!(await page.textContent('#historicoTabela')).includes('R$')) throw new Error('Custo por chamada ausente');
        await page.fill('#historicoCotacao', '10');
        const cotacaoAtualizada = page.waitForResponse(r => r.url().includes('/api/historico-ia?') && new URL(r.url()).searchParams.get('cotacao') === '10');
        await page.click('#historicoFiltros button[type=submit]');
        if ((await (await cotacaoAtualizada).json()).cambio.usd_brl !== 10) throw new Error('Cotação editada não aplicada');
        await page.waitForFunction(() => !document.getElementById('historicoConteudo').hidden);
        if (!(await page.textContent('#historicoKpis')).includes('0,01')) throw new Error('Cotação editada não recalculou o custo');
        if (await page.locator('#historicoTabela tbody tr').count() !== 50) throw new Error('Histórico sem paginação');
        if (prints) { await page.locator('#historicoKpis').scrollIntoViewIfNeeded(); await page.waitForTimeout(300); await page.screenshot({ path: path.join(prints, 'historico-celular.png') }); }
        if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1)) throw new Error('Histórico ultrapassou tela do celular');
        await page.click('#historicoProxima');
        await page.waitForFunction(() => document.getElementById('historicoPagina').textContent === 'Página 2 de 2');
        if (await page.locator('#historicoTabela tbody tr').count() !== 6) throw new Error('Segunda página incorreta');
        await page.selectOption('#historicoResultado', 'erro');
        await page.click('#historicoFiltros button[type=submit]');
        await page.waitForFunction(() => !document.getElementById('historicoConteudo').hidden && document.getElementById('historicoTotal').textContent.includes('1 registros'));
        if (!(await page.textContent('#historicoTabela')).includes('HTTP 429')) throw new Error('Falha não aparece no histórico');
        await page.click('#historicoLimpar');
        await page.waitForFunction(n => !document.getElementById('historicoConteudo').hidden && document.getElementById('historicoTotal').textContent.startsWith(n + ' registros'), analises);
        await page.click('#historicoTabela [data-history-id] >> nth=0');
        await page.waitForFunction(() => !!modalLeadId);
        await page.click('#btnCloseModal');
        await page.setViewportSize({ width: 1440, height: 1000 });
        await page.evaluate(() => scrollTo(0, 0));
        if (prints) { await page.waitForTimeout(300); await page.screenshot({ path: path.join(prints, 'historico-desktop.png') }); }
        await page.setViewportSize({ width: 390, height: 844 });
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
        await page.route('**/api/primeiro-acesso?*', r => r.fulfill({status:200, contentType:'application/json', body:JSON.stringify({usuario:'convite-teste',vendedor:'Vendedor fictício'})}));
        await page.goto(url + '/primeiro-acesso.html?usuario=convite-teste&token=token-sintetico');
        await page.locator('#form').waitFor({state:'visible'});
        if (await page.locator('#abrir').isVisible()) throw new Error('Convite oferece abrir o painel antes de criar senha');
        await page.fill('#senha', 'nova-senha-teste');
        await page.fill('#repetir', 'senha-diferente');
        await page.click('[data-password="senha"]');
        if (await page.getAttribute('#senha', 'type') !== 'text') throw new Error('Convite não permite conferir senha');
        await page.click('#btn');
        if (!(await page.textContent('#msg')).includes('não conferem')) throw new Error('Convite não orienta sobre senhas diferentes');
        if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1)) throw new Error('Convite ultrapassou tela do celular');
        if (prints) await page.screenshot({ path:path.join(prints,'convite-celular.png') });
        await page.route('**/api/primeiro-acesso', r => r.fulfill({status:200,contentType:'application/json',body:'{"ok":true}'}));
        await page.fill('#repetir', 'nova-senha-teste');
        await page.click('#btn');
        await page.locator('#abrir').waitFor({state:'visible'});
        if (!(await page.textContent('#titulo')).includes('Senha criada')) throw new Error('Convite não confirmou criação');
        if (erros.length) throw new Error(erros.join('\n'));
        console.log('Login, correção persistente e saída conferidos no celular.');
    } finally { if (browser) await browser.close(); srv.kill(); }
})().catch(e => { console.error(e); process.exit(1); });
