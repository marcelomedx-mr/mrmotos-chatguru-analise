// tests/acabamento_smoke.js — acabamento premium da tela (spec 019, frentes A e C) no Chromium, sobre o SANDBOX da base
// sintética. Falha se:
//   - o esqueleto de carregamento aparece antes de ~300 ms, não aparece depois ou não tem a largura dos cartões;
//   - o aviso (toast) foge do combinado: mais de 3, o mesmo id duplica, não some, não para com a aba escondida ou com o
//     mouse em cima, a ação não é <button>, não há aria-live, deslizar não fecha, ou "Desfazer" não desfaz;
//   - o navegador abre alert/confirm/prompt numa ação que dá para desfazer;
//   - o Ctrl+K não traz os comandos (telas, período, tema) ou anima; os atalhos da fila (J, K, Enter, R) não andam;
//   - o gráfico semanal não está dividido em volume e resultado;
//   - aparece destaque ou vermelho por pessoa, o placar não está em ordem alfabética ou o vendedor vê colegas;
//   - uma lista vazia não oferece ação; os números de tempo não dizem "úteis" ou as vendas não dizem a data;
//   - a página rola para o lado em 1440, 768 ou 375 px, claro ou escuro (com aviso e busca abertos);
//   - no celular, o telefone não liga (tel:).
//
//   node tests/acabamento_smoke.js <base>      (o teste em Python copia sandbox_painel/ para dentro da base)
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

const espera = ms => new Promise(r => setTimeout(r, ms));
const ABAS = ['overview', 'opportunities', 'stock', 'sellers', 'products', 'bottlenecks', 'leads'];

(async () => {
    const base = path.resolve(process.argv[2] || '.');
    const porta = await sortearPorta(() => 9300 + Math.floor(Math.random() * 90));
    const srv = spawn(process.env.PYTHON || 'python3', [path.join(base, 'servidor_sandbox.py'), '--sintetico', base, '--porta', String(porta)],
        { cwd: base, stdio: 'ignore' });
    const url = `http://127.0.0.1:${porta}/`;
    const falhas = [];
    const dialogos = [];
    const { chromium } = carregarPlaywright();
    const exe = fs.existsSync('/opt/pw-browsers/chromium/chrome') ? '/opt/pw-browsers/chromium/chrome' : undefined;
    let browser;
    const caso = async (nome, fn) => {
        try { await fn(); } catch (e) { falhas.push(`${nome}: ${e.message.split('\n')[0]}`); }
    };
    const confere = (ok, msg) => { if (!ok) throw new Error(msg); };
    const abrir = async (opcoes, tema = 'light') => {
        const contexto = await browser.newContext({ timezoneId: 'America/Sao_Paulo', locale: 'pt-BR', colorScheme: tema, ...opcoes });
        await contexto.addInitScript(t => { try { localStorage.setItem('mrmotos.tema', t); } catch (e) { } }, tema);
        const page = await contexto.newPage();
        await page.clock.setFixedTime(new Date('2026-09-22T17:40:00-03:00'));
        page.on('pageerror', e => falhas.push(`erro de JS: ${e.message}`));
        page.on('dialog', d => { dialogos.push(d.message()); d.dismiss().catch(() => {}); });
        return { contexto, page };
    };
    const pronta = page => page.waitForFunction(() => typeof modoServidor !== 'undefined' && modoServidor && !document.getElementById('carregandoDados'), null, { timeout: 30000 });
    try {
        await esperarPorta(url);
        browser = await chromium.launch(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH } : exe ? { executablePath: exe } : {});

        // 1. Esqueleto: os dados demoram; antes de 300 ms nada aparece, depois aparece do tamanho dos cartões
        await caso('Esqueleto de carregamento', async () => {
            const { contexto, page } = await abrir({ viewport: { width: 1440, height: 900 } });
            await page.route('**/data.js*', async r => { await espera(2000); await r.continue(); });
            page.goto(url).catch(() => {});
            await page.waitForSelector('#carregandoDados', { state: 'attached' });
            await page.waitForTimeout(80);
            const cedo = await page.evaluate(() => +getComputedStyle(document.getElementById('carregandoDados')).opacity);
            confere(cedo < 0.2, `esqueleto já visível antes de 300 ms (opacidade ${cedo})`);
            await page.waitForTimeout(700);
            const tarde = await page.evaluate(() => ({
                op: +getComputedStyle(document.getElementById('carregandoDados')).opacity,
                larguras: [...document.querySelectorAll('.esqueleto-cartao')].map(e => Math.round(e.getBoundingClientRect().width)),
                telaEscondida: getComputedStyle(document.querySelector('.main-content > .tab-content.active')).display === 'none',
                leitor: document.getElementById('carregandoDados').textContent.includes('Carregando os dados'),
            }));
            confere(tarde.op > 0.9, `esqueleto não apareceu depois de 300 ms (opacidade ${tarde.op})`);
            confere(tarde.larguras.length === 4, `esqueleto com ${tarde.larguras.length} cartões`);
            confere(tarde.telaEscondida, 'a tela vazia aparece junto com o esqueleto');
            confere(tarde.leitor, 'o leitor de tela não ouve "Carregando os dados"');
            await pronta(page);
            const finais = await page.evaluate(() => [...document.querySelectorAll('#overviewCommandDeck > .cmd-card')].map(e => Math.round(e.getBoundingClientRect().width)));
            confere(finais.every((l, i) => Math.abs(l - tarde.larguras[i]) <= 2), `esqueleto ${tarde.larguras} × cartões ${finais}`);
            await contexto.close();
        });

        const { contexto, page } = await abrir({ viewport: { width: 1440, height: 900 } });
        await page.goto(url, { waitUntil: 'load' });
        await pronta(page);
        await page.waitForTimeout(500);

        // 2. Aviso (toast) com o comportamento combinado
        await caso('Aviso: até 3, mesmo id, botão e aria-live', async () => {
            const r = await page.evaluate(async () => {
                ['a', 'b', 'c', 'd'].forEach(t => toast(`aviso ${t}`));
                await new Promise(x => setTimeout(x, 450));
                const vivos = [...document.querySelectorAll('#aviso .toast:not(.toast-saindo)')].map(t => t.querySelector('.toast-texto').textContent);
                toast('primeira versão', { id: 'mesmo' });
                toast('segunda versão', { id: 'mesmo', acao: { rotulo: 'Desfazer', fazer: () => { window.__fez = true; } } });
                const mesmo = document.querySelectorAll('[data-toast-id="mesmo"]');
                const acao = mesmo[0]?.querySelector('.toast-acao');
                const leitor = document.getElementById('avisoLeitor');
                await new Promise(x => setTimeout(x, 80));
                const r = { vivos, nMesmo: mesmo.length, texto: mesmo[0]?.querySelector('.toast-texto').textContent, tagAcao: acao?.tagName,
                    tagFechar: mesmo[0]?.querySelector('.toast-fechar')?.tagName, live: leitor.getAttribute('aria-live'), lido: leitor.textContent,
                    duracao: TOAST_DURACAO, max: TOAST_MAX };
                acao?.click();
                await new Promise(x => setTimeout(x, 450));
                r.fez = window.__fez === true;
                r.fechou = !document.querySelector('[data-toast-id="mesmo"]');
                return r;
            });
            confere(r.vivos.join() === 'aviso b,aviso c,aviso d', `com 4 avisos ficaram ${r.vivos}`);
            confere(r.nMesmo === 1 && r.texto === 'segunda versão', `mesmo id: ${r.nMesmo} aviso(s), "${r.texto}"`);
            confere(r.tagAcao === 'BUTTON' && r.tagFechar === 'BUTTON', `ação ${r.tagAcao}, fechar ${r.tagFechar}`);
            confere(r.live === 'polite' && /segunda versão/.test(r.lido), `aria-live ${r.live}: "${r.lido}"`);
            confere(r.duracao === 4000 && r.max === 3, `duração ${r.duracao}, máximo ${r.max}`);
            confere(r.fez && r.fechou, 'a ação não rodou ou o aviso não fechou');
        });

        await caso('Aviso: some sozinho, pausa com aba escondida e com o mouse', async () => {
            const some = await page.evaluate(async () => {
                document.querySelectorAll('#aviso .toast').forEach(t => fecharToast(t.dataset.toastId));
                await new Promise(x => setTimeout(x, 450));
                toast('curto', { id: 'curto', duracao: 300 });
                await new Promise(x => setTimeout(x, 900));
                return !document.querySelector('[data-toast-id="curto"]');
            });
            confere(some, 'aviso de 300 ms não sumiu');
            const aba = await page.evaluate(async () => {
                const def = v => Object.defineProperty(document, 'hidden', { configurable: true, get: () => v });
                def(true); document.dispatchEvent(new Event('visibilitychange'));
                toast('pausado', { id: 'pausado', duracao: 300 });
                await new Promise(x => setTimeout(x, 800));
                const ficou = !!document.querySelector('[data-toast-id="pausado"]:not(.toast-saindo)');
                def(false); document.dispatchEvent(new Event('visibilitychange'));
                await new Promise(x => setTimeout(x, 900));
                return { ficou, saiu: !document.querySelector('[data-toast-id="pausado"]') };
            });
            confere(aba.ficou && aba.saiu, `aba escondida: ficou ${aba.ficou}, depois saiu ${aba.saiu}`);
            // 1,5 s: o hover do Playwright espera o aviso parar de entrar; com o mouse em cima, ele passa do tempo
            await page.evaluate(() => toast('com o mouse', { id: 'mouse', duracao: 1500 }));
            await page.hover('[data-toast-id="mouse"] .toast-texto', { timeout: 5000 });
            await page.waitForTimeout(2200);
            const ficou = await page.evaluate(() => !!document.querySelector('[data-toast-id="mouse"]:not(.toast-saindo)'));
            await page.mouse.move(700, 300);
            await page.waitForTimeout(2200);
            const saiu = await page.evaluate(() => !document.querySelector('[data-toast-id="mouse"]'));
            confere(ficou && saiu, `mouse em cima: ficou ${ficou}, depois saiu ${saiu}`);
        });

        await caso('Aviso: sai pela borda de baixo e mostrarAviso usa o mesmo componente', async () => {
            const r = await page.evaluate(async () => {
                mostrarAviso('pelo nome antigo');
                const regiao = document.getElementById('aviso');
                const el = document.querySelector('#aviso .toast:last-child');
                fecharToast(el.dataset.toastId);
                return { visivel: !regiao.hidden, texto: regiao.textContent, saida: getComputedStyle(el).getPropertyValue('--toast-saida') };
            });
            confere(r.visivel && /pelo nome antigo/.test(r.texto), 'mostrarAviso não usa o aviso novo');
            confere(/translateY\(calc\(100%/.test(r.saida), `saída por ${r.saida}`);
        });

        // 3. Desfazer em vez de confirm(): venda e registro de retomada
        await caso('Desfazer venda pelo aviso, sem confirm', async () => {
            const id = await page.evaluate(() => Object.keys(vendas).find(k => vendas[k].status === 'confirmada' && D.conversas.some(c => c.id === k)));
            confere(id, 'base sem venda confirmada pelo time');
            const antes = await page.evaluate(i => ({ ...vendas[i] }), id);
            await page.evaluate(i => openLeadModal(i), id);
            await page.waitForSelector('#mVenda [data-venda="desfazer"]');
            await page.click('#mVenda [data-venda="desfazer"]');
            await page.waitForFunction(i => !vendas[i] && document.querySelector(`[data-toast-id="venda-${i}"] .toast-acao`), id, { timeout: 5000 });
            await page.click(`[data-toast-id="venda-${id}"] .toast-acao`);
            await page.waitForFunction(i => vendas[i]?.status === 'confirmada', id, { timeout: 5000 });
            const depois = await page.evaluate(i => ({ ...vendas[i] }), id);
            confere(depois.moto === antes.moto && depois.data === antes.data && depois.valor === antes.valor, `venda voltou diferente: ${JSON.stringify(depois)}`);
            await page.evaluate(() => closeLeadModal());
        });

        await caso('Desfazer registro de retomada e observação que não some', async () => {
            const r = await page.evaluate(async () => {
                const c = filaRows().find(x => x.ultimo_autor === 'lead' && !(retomadas[x.id] || []).length);
                abrirRetomada(c.id);
                document.getElementById('rObs').value = 'rascunho do teste';
                fecharRetomada();
                abrirRetomada(c.id);
                const rascunho = document.getElementById('rObs').value;
                document.querySelector('#rOpcoes input[value="tentativa"]').click();
                document.getElementById('rSalvar').click();
                for (let i = 0; i < 50 && !(retomadas[c.id] || []).length; i++) await new Promise(x => setTimeout(x, 100));
                const gravou = (retomadas[c.id] || []).length;
                const botao = document.querySelector(`[data-toast-id="retomada-${c.id}"] .toast-acao`);
                botao?.click();
                for (let i = 0; i < 50 && (retomadas[c.id] || []).length; i++) await new Promise(x => setTimeout(x, 100));
                abrirRetomada(c.id);
                const depoisDeSalvar = document.getElementById('rObs').value;
                fecharRetomada();
                return { rascunho, gravou, temDesfazer: !!botao, depois: (retomadas[c.id] || []).length, depoisDeSalvar };
            });
            confere(r.rascunho === 'rascunho do teste', `observação sumiu ao fechar: "${r.rascunho}"`);
            confere(r.gravou === 1 && r.temDesfazer, `registro: ${r.gravou}, Desfazer: ${r.temDesfazer}`);
            confere(r.depois === 0, `Desfazer não apagou o registro (${r.depois})`);
            confere(r.depoisDeSalvar === '', `depois de salvar o rascunho voltou: "${r.depoisDeSalvar}"`);
        });

        // 4. Ctrl+K com comandos e sem animação
        await caso('Ctrl+K com comandos', async () => {
            await page.keyboard.press('Control+k');
            await page.waitForSelector('#busca:not([hidden])');
            const r = await page.evaluate(() => ({
                animacoes: document.getElementById('busca').getAnimations({ subtree: true }).length,
                itens: [...document.querySelectorAll('#buscaResultados li[data-i]')].map(li => li.textContent.trim()),
            }));
            confere(r.animacoes === 0, `a busca anima (${r.animacoes})`);
            for (const t of ['Atender a fila', 'Ir para Estoque', 'Este mês']) confere(r.itens.includes(t), `sem o comando "${t}" (${r.itens.join(' | ')})`);
            confere(r.itens.some(t => /^Tema (claro|escuro)$/.test(t)), 'sem o comando de tema');
            await page.keyboard.type('estoque');
            const primeiro = await page.evaluate(() => document.querySelector('#buscaResultados li.sel')?.textContent.trim());
            confere(primeiro === 'Ir para Estoque', `primeiro resultado: ${primeiro}`);
            await page.keyboard.press('Enter');
            confere(await page.evaluate(() => currentTab) === 'stock', 'Enter no comando não abriu o Estoque');
            const tema = await page.evaluate(() => document.documentElement.dataset.theme);
            await page.keyboard.press('Control+k');
            await page.keyboard.type('tema');
            await page.keyboard.press('Enter');
            confere(await page.evaluate(() => document.documentElement.dataset.theme) !== tema, 'o comando de tema não trocou o tema');
            await page.evaluate(() => alternarTema());
        });

        // 5. Atalhos da fila
        await caso('Atalhos da fila: J, K, Enter e R com dica', async () => {
            await page.evaluate(() => { showTab('opportunities'); ampliarFila(); });
            await page.waitForTimeout(300);
            const dica = await page.evaluate(() => { const d = document.getElementById('filaAtalhos'); return d.getClientRects().length ? d.textContent : ''; });
            confere(/J.*K.*Enter.*R/s.test(dica), `dica dos atalhos: "${dica}"`);
            await page.evaluate(() => document.activeElement?.blur());
            const ids = await page.evaluate(() => [...document.querySelectorAll('#oppBody tr[data-ficha]')].slice(0, 2).map(tr => tr.dataset.ficha));
            await page.keyboard.press('j');
            await page.keyboard.press('j');
            await page.keyboard.press('k');
            const atual = await page.evaluate(() => document.querySelector('#oppBody tr.fila-atual')?.dataset.ficha);
            confere(atual === ids[0], `J J K deixou em ${atual}, esperado ${ids[0]}`);
            await page.keyboard.press('j');
            await page.keyboard.press('Enter');
            confere(await page.evaluate(() => fichaAberta() && modalLeadId) === ids[1], 'Enter não abriu a ficha do cliente marcado');
            await page.keyboard.press('Escape');
            await page.keyboard.press('r');
            confere(await page.evaluate(() => retomadaAberta() && retomadaLeadId) === ids[1], 'R não abriu o registro do cliente marcado');
            await page.keyboard.press('Escape');
        });

        // 6. Números (A) e gráfico semanal em dois
        await caso('Rótulos: minutos úteis e data da venda; gráfico semanal em dois', async () => {
            const r = await page.evaluate(async () => {
                showTab('overview'); mostrarVisao('overview', 'analises');
                await new Promise(x => setTimeout(x, 400));
                const kpi = document.getElementById('kpiGrid').textContent;
                const vol = charts.chartWeekly?.data.datasets.map(d => d.label);
                const res = charts.chartWeeklyResultado?.data.datasets.map(d => d.label);
                mostrarVisao('overview', 'hoje');
                showTab('sellers'); mostrarVistaTime('placar');
                await new Promise(x => setTimeout(x, 300));
                return { kpi, vol, res, deck: document.getElementById('sellersCommandDeck').textContent,
                    cab: [...document.querySelectorAll('#tblVendedores thead th')].map(th => th.textContent.trim()) };
            });
            confere(/data da venda/i.test(r.kpi), 'KPI de vendas sem "pela data da venda"');
            confere(JSON.stringify(r.vol) === JSON.stringify(['Leads', 'Chegaram a proposta']), `volume: ${r.vol}`);
            confere(r.res && r.res.includes('Vendas confirmadas') && !r.res.includes('Leads'), `resultado: ${r.res}`);
            confere(/15 min úteis/.test(r.deck), 'cartão da 1ª resposta sem "min úteis"');
            confere(r.cab.includes('Até 15 min úteis'), `placar sem a coluna em minutos úteis: ${r.cab.join(', ')}`);
        });

        // 7. Sem ranking
        await caso('Sem destaque nem vermelho por pessoa', async () => {
            const r = await page.evaluate(async () => {
                showTab('sellers');
                const deck = document.getElementById('sellersCommandDeck').textContent;
                mostrarVistaTime('placar');
                await new Promise(x => setTimeout(x, 200));
                const nomes = [...document.querySelectorAll('#tblVendedores tbody tr strong')].map(s => s.textContent.trim());
                mostrarVistaTime('metas');
                await new Promise(x => setTimeout(x, 200));
                const cores = document.querySelectorAll('#tblVendedores .cell-bad, #tblVendedores .cell-good, #tblPraticas .cell-bad, #tblPraticas .cell-good, #tblMetas .cell-bad, #tblMetas .cell-good, #tblRetomadas .cell-bad').length;
                const eu = VENDEDORES.find(v => naEquipe(v));
                const antes = { v: vendedorAtual, g: ehGerenteAtual };
                vendedorAtual = eu; ehGerenteAtual = false;
                try {
                    renderSellers(baseRows());
                    mostrarVistaTime('placar');
                    const meus = [...document.querySelectorAll('#tblVendedores tbody tr strong')].map(s => s.textContent.trim());
                    const metaAntes = metas; metas = {};
                    renderCommandDeckOverview(baseRows());
                    const definirMeta = !!document.getElementById('cmdBtnDefinirMeta');
                    metas = metaAntes;
                    return { deck, nomes, cores, eu: shortName(eu), meus, definirMeta };
                } finally {
                    vendedorAtual = antes.v; ehGerenteAtual = antes.g;
                    renderSellers(baseRows()); renderCommandDeckOverview(baseRows());
                }
            });
            confere(!/Mais ágil|Destaque:|Maior taxa|Mais carregado/.test(r.deck), 'cartões do Atendimento com destaque por pessoa');
            confere(r.cores === 0, `${r.cores} célula(s) com verde/vermelho por pessoa`);
            confere(r.nomes.length >= 2 && r.nomes.every((n, i) => !i || r.nomes[i - 1].localeCompare(n) <= 0), `placar fora da ordem alfabética: ${r.nomes}`);
            confere(r.meus.length === 1 && r.meus[0] === r.eu, `vendedor vê no placar: ${r.meus}`);
            confere(!r.definirMeta, '"Definir meta" aparece para o vendedor');
        });

        // 8. Estado vazio com ação em todas as listas que aparecem
        await caso('Lista vazia oferece ação', async () => {
            const semAcao = await page.evaluate(async () => {
                Object.assign(G, { de: '2030-01-01', ate: '2030-01-31', dias: '' });
                onGlobalChange();
                const achados = [];
                for (const aba of ['overview', 'opportunities', 'sellers', 'products', 'bottlenecks', 'leads']) {
                    showTab(aba);
                    const grupos = [...document.querySelectorAll(`#content-${aba} > [data-visao-grupo]`)].map(g => g.dataset.visaoGrupo);
                    for (const g of grupos.length ? grupos : ['']) {
                        if (g) mostrarVisao(aba, g);
                        for (const v of aba === 'sellers' ? ['placar', 'metas'] : ['']) {
                            if (v) mostrarVistaTime(v);
                            await new Promise(x => setTimeout(x, 250));
                            document.querySelectorAll(`#content-${aba} :is(.empty, .empty-inline, .bento-empty-msg, td.empty)`).forEach(e => {
                                if (e.getClientRects().length && !e.closest('#vistaAvaliacao') && !e.querySelector('button, a[href]')) achados.push(`${aba}/${g}${v ? '/' + v : ''}: ${e.textContent.trim().slice(0, 60)}`);
                            });
                        }
                    }
                }
                document.getElementById('gfLimpar').click();
                showTab('overview');
                return [...new Set(achados)];
            });
            confere(!semAcao.length, `vazio sem ação: ${semAcao.join(' | ')}`);
        });
        await contexto.close();

        // 9. Sem rolagem lateral (com aviso e busca abertos), e o telefone no celular
        const telas = [
            ['1440', { viewport: { width: 1440, height: 900 } }],
            ['768', { viewport: { width: 768, height: 1024 } }],
            ['375', { viewport: { width: 375, height: 812 }, isMobile: true, hasTouch: true }],
        ];
        for (const [nomeTela, opcoes] of telas) for (const tema of ['dark', 'light']) {
            await caso(`Sem rolagem lateral em ${nomeTela} ${tema}`, async () => {
                const { contexto: ctx, page: pg } = await abrir(opcoes, tema);
                await pg.goto(url, { waitUntil: 'load' });
                await pronta(pg);
                const largas = await pg.evaluate(async abas => {
                    const fora = [];
                    toast('Aviso longo para conferir a largura: Fulano de Tal, chamei, ainda sem resposta • volta em 24/09/2026', { acao: { rotulo: 'Desfazer', fazer() {} }, duracao: 60000 });
                    for (const aba of abas) {
                        showTab(aba);
                        await new Promise(x => setTimeout(x, 300));
                        if (document.documentElement.scrollWidth > innerWidth + 1) fora.push(`${aba} (${document.documentElement.scrollWidth})`);
                    }
                    abrirBusca();
                    await new Promise(x => setTimeout(x, 100));
                    if (document.documentElement.scrollWidth > innerWidth + 1) fora.push('busca aberta');
                    const caixa = document.querySelector('#aviso .toast')?.getBoundingClientRect();
                    if (caixa && (caixa.left < 0 || caixa.right > innerWidth)) fora.push(`aviso fora da tela (${Math.round(caixa.left)}–${Math.round(caixa.right)})`);
                    fecharBusca();
                    return fora;
                }, ABAS);
                confere(!largas.length, `rola para o lado: ${largas.join(', ')}`);
                if (nomeTela === '375' && tema === 'light') {
                    const tel = await pg.evaluate(async () => {
                        const c = filaRows().find(x => x.whatsapp && x.telefone);
                        abrirAtender([c.id]);
                        await new Promise(x => setTimeout(x, 300));
                        const at = document.querySelector('#atCorpo a[href^="tel:"]')?.getAttribute('href');
                        fecharAtender();
                        openLeadModal(c.id);
                        const ficha = document.getElementById('mLigar');
                        const r = { at, ficha: !ficha.hidden && ficha.getAttribute('href') };
                        closeLeadModal();
                        // Deslizar o aviso fecha (toque)
                        toast('deslize para fechar', { id: 'deslize', duracao: 60000 });
                        await new Promise(x => setTimeout(x, 350));
                        const el = document.querySelector('[data-toast-id="deslize"]');
                        const b = el.getBoundingClientRect();
                        const ev = (tipo, x) => el.dispatchEvent(new PointerEvent(tipo, { pointerId: 7, pointerType: 'touch', clientX: x, clientY: b.top + 10, bubbles: true }));
                        ev('pointerdown', b.left + 20);
                        for (let x = 30; x <= 160; x += 26) { ev('pointermove', b.left + x); await new Promise(z => setTimeout(z, 16)); }
                        ev('pointerup', b.left + 160);
                        await new Promise(x => setTimeout(x, 500));
                        r.deslizou = !document.querySelector('[data-toast-id="deslize"]');
                        return r;
                    });
                    confere(/^tel:\+55\d{10,11}$/.test(tel.at || ''), `Atender no celular sem "Ligar" (tel:): ${tel.at}`);
                    confere(/^tel:\+55\d{10,11}$/.test(tel.ficha || ''), `ficha no celular sem "Ligar": ${tel.ficha}`);
                    confere(tel.deslizou, 'deslizar não fechou o aviso');
                }
                await ctx.close();
            });
        }
        if (dialogos.length) falhas.push(`o navegador abriu alert/confirm/prompt: ${dialogos.join(' | ')}`);
    } catch (e) {
        falhas.push('falha no teste: ' + e.message);
    } finally {
        if (browser) await browser.close();
        srv.kill();
    }
    if (falhas.length) {
        console.error([...new Set(falhas)].join('\n'));
        process.exit(1);
    }
    console.log('Acabamento ok: esqueleto depois de 300 ms, avisos com Desfazer, Ctrl+K com comandos, atalhos da fila, gráfico semanal em dois, sem ranking, vazios com ação, minutos úteis e data da venda, sem rolagem lateral e Ligar no celular');
})();
