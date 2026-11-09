// Fluxos reais em uma cópia sintética: nenhuma chamada ao Gemini.
const { sortearPorta } = require('./porta_livre');
const assert = require('node:assert/strict');
const {spawn} = require('child_process');
const path = require('path');
const fs = require('fs');
const {chromium} = require('playwright');
(async () => {
    const base = path.resolve(process.argv[2]);
    const porta = await sortearPorta(() => 8900 + Math.floor(Math.random() * 80)), url = `http://127.0.0.1:${porta}/`;
    const srv = spawn(process.env.PYTHON || 'python3', [path.join(base, 'servidor.py'), '--so-local', '--sem-senha', '--sem-vigia', '--porta', String(porta)],
        {cwd:base,stdio:'ignore',env:{...process.env,MRMOTOS_SEM_IA:'1'}});
    let browser;
    try {
        for (let i=0;i<60;i++) {try {if ((await fetch(url)).ok) break;} catch {} await new Promise(r=>setTimeout(r,100));}
        browser = await chromium.launch(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH ? {executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH} : {});
        const page = await browser.newPage({viewport:{width:1440,height:900}}), erros=[];
        page.on('pageerror',e=>erros.push(e.message));
        await page.route(/fonts\.(googleapis|gstatic)\.com/,r=>r.fulfill({contentType:'text/css',body:''}));
        await page.goto(url);
        await page.waitForFunction(()=>modoServidor);
        for (const tema of ['light','dark']) {
            await page.evaluate(tema=>{if(document.documentElement.dataset.theme!==tema) alternarTema();},tema);
            const contraste = await page.evaluate(()=>{
                // A cor vem resolvida pelo navegador (hex, rgba, color-mix...). Fundo transparente (o campo de busca é
                // rgba) é misturado com o que fica atrás dele: a página e o cartão.
                const sonda = document.createElement('i'); document.body.append(sonda);
                const cor = v => { sonda.style.color = `var(${v})`; const n = getComputedStyle(sonda).color.match(/[\d.]+/g).map(Number); return n.length > 3 ? n : [...n, 1]; };
                const sobre = ([r,g,b,a], [r2,g2,b2]) => [r*a + r2*(1-a), g*a + g2*(1-a), b*a + b2*(1-a), 1];
                const lum = c => { const l = c.slice(0,3).map(v=>v/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4); return l[0]*.2126+l[1]*.7152+l[2]*.0722; };
                const pagina = cor('--bg-primary'), cartao = sobre(cor('--bg-card'), pagina), campo = cor('--bg-input');
                const texto = lum(sobre(cor('--text-muted'), cartao));
                const r = [pagina, cartao, sobre(campo, pagina), sobre(campo, cartao)].map(f => { const fundo = lum(f); return (Math.max(texto,fundo)+.05)/(Math.min(texto,fundo)+.05); });
                sonda.remove();
                return r;
            });
            assert(contraste.every(c=>c>=4.5),`Texto secundário deve ser legível no tema ${tema}: ${contraste}`);
            if (tema === 'dark' && process.env.MRMOTOS_TEST_PRINTS) { fs.mkdirSync(process.env.MRMOTOS_TEST_PRINTS,{recursive:true}); await page.waitForTimeout(350); await page.screenshot({path:path.join(process.env.MRMOTOS_TEST_PRINTS,'ux-desktop-escuro.png')}); }
        }
        await page.evaluate(()=>alternarTema());
        await page.locator('#tab-overview').focus();
        await page.keyboard.press('ArrowRight');
        assert.equal(await page.evaluate(()=>document.activeElement.id),'tab-opportunities','Seta deve navegar entre abas');
        assert.equal(await page.locator('#tab-opportunities').getAttribute('aria-controls'),'content-opportunities');
        await page.locator('#tab-overview').click();
        // Confirmada = o time confirmou ou o RevendaMais lançou para o telefone; a indicação da IA ("sugerida") não conta
        const vendasConta = await page.evaluate(()=>{
            const rows = baseRows();
            const serie = (charts.chartWeeklyResultado || charts.chartWeekly).data.datasets.find(d=>d.label === 'Vendas confirmadas');
            return { header: document.getElementById('headerVendas').textContent, confirmadas: rows.filter(c=>c._vendaStatus === 'confirmada').length,
                     sugeridas: rows.filter(c=>c._vendaStatus === 'sugerida').length, soma: serie ? serie.data.reduce((a,b)=>a+b,0) : null };
        });
        assert.equal(vendasConta.header,String(vendasConta.confirmadas),'IA não conta como venda confirmada');
        assert(vendasConta.sugeridas > 0,'A base sintética tem indicação da IA para o teste valer');
        assert.match(await page.locator('#kpiGrid').textContent(),/Vendas confirmadas/);
        assert(vendasConta.soma !== null && vendasConta.soma <= vendasConta.confirmadas,'Gráfico não soma indicações como vendas');
        // O time confirma uma venda que ainda não estava confirmada: a conta sobe exatamente 1 (a do RevendaMais já está lá)
        await page.evaluate(()=>{
            const c = baseRows().find(c=>c.tipo_negocio === 'compra' && c._vendaStatus !== 'confirmada');
            vendas[c.id] = {status:'confirmada',data:c.ultima_msg_iso.slice(0,10)};
            aplicarVendas(); renderHeader(); renderOverview(baseRows());
        });
        assert.equal(await page.locator('#headerVendas').textContent(),String(vendasConta.confirmadas + 1),'Confirmação do time deve contar nos indicadores');
        assert.equal(await page.evaluate(()=>(charts.chartWeeklyResultado || charts.chartWeekly).data.datasets.find(d=>d.label === 'Vendas confirmadas').data.reduce((a,b)=>a+b,0)),vendasConta.soma + 1);
        await page.evaluate(()=>{vendas={}; aplicarVendas(); renderHeader(); renderOverview(baseRows());});
        await page.evaluate(()=>renderEstadoAtualizacao({ok:true,concluido_em:'2026-10-03T13:22:00',avisos:['parte dos áudios não foi baixada (links vencidos)'],monitoramento:{estado:'parado'}}));
        await page.locator('#btnOperacao').click();
        assert.match(await page.locator('#systemWarnings').textContent(),/nova exportação/);
        assert.match(await page.locator('#watcherState').textContent(),/Vigia parado/);
        await page.keyboard.press('Escape');
        await page.evaluate(()=>renderEstadoAtualizacao({ok:true,concluido_em:'2026-10-03T13:22:00',avisos:['áudios vencidos'],ultima_execucao:{concluido_em:'2026-10-03T14:00:00',avisos:[],etapas:{painel:'ok'}}}));
        assert.match(await page.locator('#systemWarnings').textContent(),/Sem pendências/,'Rodada nova resolve avisos antigos');
        await page.locator('#tab-leads').click();
        const sort = page.locator('#leadsTable thead button').first();
        await sort.focus();
        const antes = await sort.locator('..').getAttribute('aria-sort');
        await page.keyboard.press('Enter');
        assert.notEqual(await page.locator('#leadsTable th').first().getAttribute('aria-sort'),antes,'Ordenação acessível');
        await page.locator('#btnBusca').click();
        await page.locator('#buscaInput').fill('a');
        await page.keyboard.press('Enter');
        await page.locator('#leadModal').waitFor({state:'visible'});
        await page.keyboard.press('Control+k');
        assert.equal(await page.evaluate(()=>dialogosAtivos.at(-1)),'leadModal','Atalho não abre busca por cima da ficha');
        const ultimo = page.locator('#leadModal button,#leadModal a,#leadModal input,#leadModal select,#leadModal summary,#leadModal [tabindex="0"]').filter({visible:true}).last();
        await ultimo.focus();
        await page.keyboard.press('Tab');
        assert(await page.evaluate(()=>!!document.activeElement.closest('#leadModal')),'Foco deve ficar na ficha');
        await page.keyboard.press('Escape');
        assert.equal(await page.evaluate(()=>document.activeElement.id),'btnBusca','Ficha retorna foco à busca');
        await page.evaluate(()=>{
            const c = D.conversas[0];
            conversasCache[c.id] = [['03/10/2026','', 'áudio','Não entregue',1,1],['03/10/2026','', 'áudio','Sem transcrição',0,0]];
            openLeadModal(c.id);
        });
        await page.waitForFunction(()=>!document.getElementById('mAudioCoverage').hidden);
        assert.match(await page.locator('#mAudioCoverage').textContent(),/1 de 1 áudios não têm transcrição/,'Áudio não entregue não cobre mensagem recebida');
        await page.keyboard.press('Escape');
        if(process.env.MRMOTOS_TEST_PRINTS){fs.mkdirSync(process.env.MRMOTOS_TEST_PRINTS,{recursive:true});await page.locator('#tab-overview').click();await page.waitForTimeout(350);assert.equal(await page.evaluate(()=>currentTab),'overview');await page.screenshot({path:path.join(process.env.MRMOTOS_TEST_PRINTS,'ux-desktop.png')});}
        for (const width of [320,390,768,1024,1440]) {
            await page.setViewportSize({width,height:900});
            await page.waitForTimeout(250);
            for (const aba of ['overview','opportunities','stock','sellers','products','bottlenecks','leads']) {   // Histórico da IA desligado (2026-10-19)
                await page.evaluate(aba=>showTab(aba),aba);
                await page.waitForTimeout(80);
                const largura = await page.evaluate(()=>({largura:document.documentElement.scrollWidth,culpados:[...document.querySelectorAll('body *')].filter(e=>e.getClientRects().length && e.getBoundingClientRect().right>innerWidth+2 && !e.closest('.table-wrapper')).slice(0,8).map(e=>[e.tagName,e.id,e.className,Math.round(e.getBoundingClientRect().right)])}));
                assert(largura.largura<=width+1,`Página não deve alargar: ${width}/${aba}: ${JSON.stringify(largura)}`);
            }
        }
        await page.setViewportSize({width:390,height:900});
        await page.evaluate(()=>showTab('opportunities'));   // o menu do celular é a gaveta lateral; o seletor "Ir para" ficou oculto
        // No celular, grupo, prioridade e janela ficam atrás do "Ajustar" (revisão do celular, 2026-11-04)
        const ajustar = page.locator('#oppAjustar');
        if (await ajustar.isVisible()) await ajustar.click();
        await page.selectOption('#oppGrupo','todas');
        await page.locator('#queueFilters summary').click();
        await page.selectOption('#oppPrioridade','alta,media,baixa');
        await page.selectOption('#oppJanela','');
        await page.locator('#queueFilters summary').click();
        if (await ajustar.isVisible()) await ajustar.click();
        await page.evaluate(()=>scrollTo(0,0));
        assert((await page.locator('#oppBody').boundingBox()).y<900,'Fila deve aparecer na primeira tela');
        if(process.env.MRMOTOS_TEST_PRINTS) { await page.waitForTimeout(350); await page.screenshot({path:path.join(process.env.MRMOTOS_TEST_PRINTS,'ux-fila-celular.png')}); }
        // Tela "Histórico da IA" desligada pelo dono (2026-10-19, HISTORICO_IA_ATIVO): não aparece nem abre
        assert.equal(await page.locator('#tab-history').isHidden(),true,'Histórico da IA desligado');
        await page.evaluate(()=>showTab('history'));
        assert.equal(await page.evaluate(()=>currentTab),'overview','Histórico desligado volta para a Visão Geral');
        // Falha inicial não transforma gravações compartilhadas em registros locais.
        await page.route('**/api/eu',r=>r.fulfill({status:503,contentType:'application/json',body:'{}'}));
        await page.reload();
        await page.waitForFunction(()=>document.getElementById('connectionState').textContent.includes('Sem conexão'));
        const impedido = await page.evaluate(async()=>{try {await gravarRetomada(D.conversas[0],{resultado:'sem_resposta'});return false;}catch{return true;}});
        assert(impedido,'Sem conexão inicial deve bloquear gravação local indevida');
        // Login recupera a sessão sem fazer chamadas pagas.
        await page.unroute('**/api/eu');
        await page.route('**/api/status',r=>r.fulfill({status:401,contentType:'application/json',body:'{}'}));
        await page.reload();
        await page.waitForFunction(()=>estadoConexao === 'expirada');
        assert(await page.locator('#btnLogin').isVisible(),'Sessão vencida oferece novo login');
        const enderecoAntes = page.url();
        await page.evaluate(()=>{document.getElementById('filterSearch').value='busca em andamento';});
        const novaAba = page.waitForEvent('popup');
        await page.locator('#btnLogin').click();
        const login = await novaAba;
        await login.locator('#loginForm').waitFor({state:'visible'});
        assert.equal(page.url(),enderecoAntes,'Renovar sessão deve preservar a página em andamento');
        assert.equal(await page.locator('#filterSearch').inputValue(),'busca em andamento');
        await login.close();
        await page.unroute('**/api/status');
        await page.locator('#btnReconectar').click();
        await page.waitForFunction(()=>estadoConexao === 'compartilhado');
        assert.equal(await page.locator('#filterSearch').inputValue(),'busca em andamento','Reconectar mantém os campos');
        assert.equal(erros.length,0,erros.join('\n'));
        if(process.env.MRMOTOS_TEST_PRINTS){fs.mkdirSync(process.env.MRMOTOS_TEST_PRINTS,{recursive:true});await page.screenshot({path:path.join(process.env.MRMOTOS_TEST_PRINTS,'ux-celular.png')});}
        console.log('UX: vendas, teclado, foco, cinco larguras, fila móvel, paginação e falha de conexão verificados.');
    } finally {if(browser)await browser.close();srv.kill();}
})().catch(e=>{console.error(e);process.exitCode=1;});
