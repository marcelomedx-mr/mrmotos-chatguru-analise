// Regressões de atendimento e filtros; executar somente contra cópia sintética.
const { sortearPorta } = require('./porta_livre');
const assert = require('node:assert/strict');
const {spawn} = require('node:child_process');
const path = require('node:path');
const {chromium} = require('playwright');
(async () => {
    const base = path.resolve(process.argv[2]);
    const porta = await sortearPorta(() => 9010 + Math.floor(Math.random() * 80)), url = `http://127.0.0.1:${porta}/`;
    const srv = spawn(process.env.PYTHON || 'python', [path.join(base, 'servidor.py'), '--so-local', '--sem-senha', '--sem-vigia', '--porta', String(porta)],
        {cwd:base, stdio:'ignore', env:{...process.env, MRMOTOS_SEM_IA:'1'}});
    let browser;
    const falhas = [];
    try {
        for (let i=0;i<80;i++) {try {if((await fetch(url)).ok) break;} catch {} await new Promise(r=>setTimeout(r,100));}
        browser = await chromium.launch(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH ? {executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH} : {});
        async function caso(nome, fn) {
            const page = await browser.newPage({viewport:{width:1440,height:900}});
            await page.route(/fonts\.(googleapis|gstatic)\.com/,r=>r.fulfill({contentType:'text/css',body:''}));
            try {await page.goto(url); await page.waitForFunction(()=>modoServidor); await fn(page); console.log('OK:',nome);}
            catch(e) {falhas.push(`${nome}: ${e.message}`); console.log('FALHOU:',nome,e.message);}
            finally {await page.close();}
        }
        const atender = page => page.evaluate(()=>{
            abrirAtender(); atLista = D.conversas.filter(c=>!c._fechado).slice(0,2).map(c=>c.id); atIdx=0; renderAtender();
        });
        await caso('Rascunho permanece ao pular, voltar e receber atualização', async page=>{
            await atender(page);
            const primeiro = await page.evaluate(()=>atAtual().id);
            await page.locator('#atObs').fill('Confirmar horário com o cliente');
            await page.locator('#atProximo').click(); await page.locator('#atAnterior').click();
            assert.equal(await page.locator('#atObs').inputValue(),'Confirmar horário com o cliente');
            await page.evaluate(()=>{atAtual()._fechado=true; atSincronizar();});
            assert.equal(await page.evaluate(()=>atAtual().id),primeiro);
            assert.equal(await page.locator('#atObs').inputValue(),'Confirmar horário com o cliente');
        });
        await caso('Um envio por cliente, incluindo atalhos e tecla repetida', async page=>{
            await atender(page);
            let pedidos=0, liberar;
            const aguardar = new Promise(r=>liberar=r);
            await page.route('**/api/retomadas',async route=>{
                if(route.request().method()!=='POST') return route.continue();
                pedidos++; await aguardar; await route.abort();
            });
            try {
                const id = await page.evaluate(()=>atAtual().id);
                await page.locator('#atFechar').focus();
                await page.keyboard.down('1'); await page.keyboard.down('1'); await page.keyboard.up('1');
                await page.evaluate(()=>{atRegistrar(atTeclas(atAtual())[0]); atMover(1); atAtual()._fechado=true; atSincronizar();});
                await page.waitForTimeout(150);
                assert.equal(pedidos,1);
                assert.equal(await page.evaluate(()=>atAtual().id),id);
            } finally {liberar(); await page.waitForTimeout(100);}
        });
        await caso('Resposta perdida mantém campos e reutiliza operação na tentativa seguinte', async page=>{
            await atender(page);
            await page.locator('#atObs').fill('Observação preservada');
            const corpos=[];
            const id=await page.evaluate(()=>atAtual().id);
            const antes=(await (await fetch(url+'api/retomadas')).json())[id]?.length || 0;
            await page.route('**/api/retomadas',async route=>{
                if(route.request().method()!=='POST') return route.continue();
                const corpo=route.request().postDataJSON(); corpos.push(corpo);
                const resposta=await route.fetch();
                assert.equal(resposta.status(),200);
                if(corpos.length===1) return route.abort(); // servidor gravou, navegador perdeu resposta
                return route.fulfill({response:resposta});
            });
            await page.evaluate(()=>atRegistrar(atTeclas(atAtual())[0]));
            const mensagem = await page.locator('#atErro').textContent();
            assert.match(mensagem,/confirm|desconhecid/i);
            assert.doesNotMatch(mensagem,/nada foi registrado/i);
            assert.equal(await page.locator('#atObs').inputValue(),'Observação preservada');
            await page.evaluate(()=>definirConexao('compartilhado'));
            await page.evaluate(()=>atRegistrar(atTeclas(atAtual())[0]));
            assert.equal(corpos.length,2);
            assert.match(corpos[0].operacao_id || '',/^[0-9a-f-]{36}$/i);
            assert.equal(corpos[0].operacao_id,corpos[1].operacao_id);
            assert.equal((await (await fetch(url+'api/retomadas')).json())[id].length,antes+1);
        });
        await caso('Histórico confirma resposta perdida sem duplicar a mesma inclusão', async page=>{
            const id=await page.evaluate(()=>D.conversas.find(c=>!c._fechado).id);
            const corpos=[];
            await page.route('**/api/retomadas',async route=>{
                if(route.request().method()!=='POST') return route.continue();
                corpos.push(route.request().postDataJSON());
                const resposta=await route.fetch();
                if(corpos.length===1) return route.abort();
                return route.fulfill({response:resposta});
            });
            const corpo={resultado:'respondeu',obs:'Contato conferido pelo histórico'};
            await page.evaluate(async({id,corpo})=>{try {await gravarRetomada(D.conversas.find(c=>c.id===id),corpo);}catch{}},{id,corpo});
            await page.evaluate(async()=>{await buscarRegistros();definirConexao('compartilhado');});
            await page.evaluate(async({id,corpo})=>gravarRetomada(D.conversas.find(c=>c.id===id),corpo),{id,corpo});
            assert.equal(corpos.length,1,'GET confirmado dispensa novo POST da mesma inclusão');
            await page.evaluate(async({id,corpo})=>gravarRetomada(D.conversas.find(c=>c.id===id),{...corpo,obs:'Novo contato intencional'}),{id,corpo});
            assert.equal(corpos.length,2,'Uma nova intenção permanece permitida');
            assert.notEqual(corpos[0].operacao_id,corpos[1].operacao_id);
        });
        await caso('Compra confirmada na janela completa libera rascunho e avança a fila', async page=>{
            await atender(page);
            const id=await page.evaluate(()=>atAtual().id);
            await page.locator('#atObs').fill('Cliente fechou a compra');
            await page.locator('[data-resultado="visita"]').click();
            await page.locator('[data-resultado="comprou"]').click();
            await page.locator('#rVendaCampos [name="moto"]').fill('Moto de teste');
            await page.locator('#rSalvar').click();
            await page.locator('#retomadaModal').waitFor({state:'hidden'});
            assert.notEqual(await page.evaluate(()=>atAtual()?.id),id);
            assert.equal(await page.evaluate(id=>atRascunhos.has(id),id),false);
            assert.equal(await page.evaluate(()=>atResultado),null);
            assert.equal(await page.evaluate(()=>atConcluidos),1);
        });
        await caso('Janela completa bloqueia segundo envio e fechamento durante gravação',async page=>{
            await atender(page);
            await page.locator('[data-resultado="comprou"]').click();
            await page.locator('#rVendaCampos [name="moto"]').fill('Outra moto de teste');
            let pedidos=0,liberar;
            const aguardando=new Promise(r=>liberar=r);
            await page.route('**/api/vendas',async route=>{
                if(route.request().method()!=='POST') return route.continue();
                pedidos++; await aguardando; return route.abort();
            });
            try {
                await page.locator('#rSalvar').click();
                await page.evaluate(()=>{salvarRetomada({preventDefault(){}});});
                await page.evaluate(()=>fecharRetomada());
                assert(await page.locator('#retomadaModal').isVisible());
                assert.equal(pedidos,1);
                assert(await page.locator('#rObs').isDisabled());
            } finally {liberar();await page.waitForTimeout(100);}
        });
        await caso('Sessão vencida após confirmar venda explica gravação parcial e mantém campos',async page=>{
            await atender(page);
            const id=await page.evaluate(()=>atAtual().id);
            await page.locator('#atObs').fill('Compra com retomada ainda pendente');
            await page.locator('[data-resultado="comprou"]').click();
            await page.locator('#rVendaCampos [name="moto"]').fill('Moto com venda confirmada');
            await page.route('**/api/retomadas',route=>route.request().method()==='POST'
                ? route.fulfill({status:401,contentType:'application/json',body:JSON.stringify({erro:'sessão encerrada'})})
                : route.continue());
            await page.locator('#rSalvar').click();
            await page.waitForFunction(()=>document.getElementById('rErro').textContent.includes('A venda foi confirmada'));
            assert(await page.locator('#retomadaModal').isVisible());
            assert.equal(await page.locator('#rObs').inputValue(),'Compra com retomada ainda pendente');
            assert.doesNotMatch(await page.locator('#rErro').textContent(),/nada foi salvo|nada foi registrado/i);
            assert.equal((await (await fetch(url+'api/vendas')).json())[id].moto,'Moto com venda confirmada');
            assert.equal(await page.evaluate(()=>estadoConexao),'expirada');
        });
        await caso('Falha de armazenamento local não altera registro em memória',async page=>{
            const resultado=await page.evaluate(async()=>{
                modoServidor=false; definirConexao('local');
                const c=D.conversas[0], antes=JSON.stringify({retomadas,vendas});
                const gravar=Storage.prototype.setItem; Storage.prototype.setItem=()=>{throw new DOMException('cheio','QuotaExceededError');};
                const erros=[];
                try {
                    try {await gravarRetomada(c,{resultado:'tentativa',obs:'teste'});}catch(e){erros.push(e.message);}
                    try {await gravarVenda(c,{status:'confirmada',moto:'Moto de teste'});}catch(e){erros.push(e.message);}
                    return {erros,inalterado:antes===JSON.stringify({retomadas,vendas})};
                }finally{Storage.prototype.setItem=gravar;}
            });
            assert.equal(resultado.erros.length,2); assert(resultado.inalterado);
        });
        await caso('Falha local de conferência preserva valores e formulário',async page=>{
            const antes=await page.evaluate(()=>{
                modoServidor=false;definirConexao('local');openLeadModal(D.conversas[0].id);
                document.querySelector('#mAjustes details').open=true;
                Storage.prototype.setItem=()=>{throw new DOMException('cheio','QuotaExceededError');};
                return JSON.stringify(ajustesLeads);
            });
            await page.locator('#ajustesForm [name="modelo"]').fill('Modelo conferido');
            await page.locator('#ajustesForm button[type="submit"]').click();
            assert.equal(await page.evaluate(()=>JSON.stringify(ajustesLeads)),antes);
            assert.equal(await page.locator('#ajustesForm [name="modelo"]').inputValue(),'Modelo conferido');
            assert.match(await page.locator('#ajusteAviso').textContent(),/guardar|armazenamento/i);
        });
        await caso('Clique no funil abre a mesma população cumulativa',async page=>{
            const esperado=await page.evaluate(()=>{showTab('bottlenecks');return baseRows().filter(c=>STAGE_IDX[c.funil]>=STAGE_IDX.proposta).map(c=>c.id).sort();});
            await page.locator('#funnelVisual button[data-stage="proposta"]').click();
            assert.deepEqual(await page.evaluate(()=>filteredLeads.map(c=>c.id).sort()),esperado);
        });
        await caso('Ranking substitui vendedor conflitante sem apagar outros filtros',async page=>{
            // Painel antigo: a linha do ranking pela nota da IA. Painel novo (spec 018): a linha da Avaliação do
            // atendimento abre a pessoa, e "Ver os atendimentos" troca o filtro do topo
            const esperado=await page.evaluate(()=>{
                const vendedores=[...new Set(D.conversas.map(c=>c.vendedor_principal))].filter(Boolean);
                G.vendedor=vendedores[0]; onGlobalChange(); showTab('sellers');
                const antigo=!!document.getElementById('tblRanking');
                const linhas=antigo?[...document.querySelectorAll('#tblRanking tr[data-vendedor]')].map(t=>[t,t.dataset.vendedor])
                    :[...document.querySelectorAll('#tblAvaliacao tr[data-aval-pessoa]')].map(t=>[t,t.dataset.avalPessoa]);
                const [alvo,v]=linhas.find(([,nome])=>nome!==G.vendedor&&D.conversas.some(c=>c.vendedor_principal===nome))||[];
                if(!alvo) throw new Error('Fixture precisa de outro vendedor no ranking');
                const ids=baseRows(G.de,G.ate,{semVendedor:true}).filter(c=>c.vendedor_principal===v).map(c=>c.id).sort();
                alvo.click();
                if(!antigo) document.querySelector(`#avaliacaoPessoa [data-aval-conversas]`).click();
                return {v,ids};
            });
            assert.equal(await page.evaluate(()=>G.vendedor),esperado.v);
            assert.deepEqual(await page.evaluate(()=>filteredLeads.map(c=>c.id).sort()),esperado.ids);
        });
        await caso('Datas invertidas preservam intervalo válido e explicam o erro',async page=>{
            await page.evaluate(()=>{G.de='2026-09-01';G.ate='2026-09-20';G.dias='';onGlobalChange();});
            const antes=await page.evaluate(()=>baseRows().map(c=>c.id));
            if (!(await page.locator('#globalFilters').isVisible())) await page.click('#gfToggle');   // datas ficam no painel Filtros
            await page.locator('#gfDe').fill('2026-09-21'); await page.locator('#gfDe').dispatchEvent('change');
            assert.deepEqual(await page.evaluate(()=>baseRows().map(c=>c.id)),antes);
            assert.equal(await page.evaluate(()=>G.de),'2026-09-01');
            assert.match(await page.locator('#aviso').textContent(),/data|período|intervalo/i);
        });
        await caso('Filtro vazio não anuncia fila concluída',async page=>{
            await page.evaluate(()=>{showTab('opportunities');document.getElementById('oppBusca').value='nenhum-cliente-com-este-nome';renderOpportunities(filaRows());abrirAtender();});
            assert.doesNotMatch(await page.locator('#oppBody').textContent(),/🎉/);
            assert.doesNotMatch(await page.locator('#atNome').textContent(),/concluída/i);
        });
        assert.equal(falhas.length,0,falhas.join('\n'));
    } finally {if(browser) await browser.close(); srv.kill();}
})().catch(e=>{console.error(e);process.exitCode=1;});
