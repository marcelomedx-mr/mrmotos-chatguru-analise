// tests/celular_smoke.js — o celular premium da spec 019 (frente D) no Chromium, sobre o SANDBOX da base sintética.
//   node tests/celular_smoke.js <base>      (o teste em Python copia sandbox_painel/ para dentro da base)
//
// Em 375×812 e 768×1024, claro e escuro: sem rolagem lateral em nenhuma tela; Hoje com "Fila de hoje" herói, a faixa
// dos próximos 7 dias com as retomadas e os cartões de atenção; fila por dia; Atender em passos (1 ler, 2 responder,
// 3 registrar) com problemas comuns e "Travei"; ficha com motos lado a lado e o "por que"; Estoque em uma coluna, com
// chips e ficha em tela cheia; o básico do celular nativo (destaque de toque, touch-action, user-select, overscroll,
// teclado, theme-color seguindo o tema escolhido) e uma cor só de atenção, seleção e botão principal em preto
// (branco no escuro). Em 375 claro, os gestos com toque de verdade (CDP Input.dispatchTouchEvent): deslizar no
// Atender e na ficha, puxar a folha para fechar (com rascunho ela só resiste), borda da tela e rolagem não contam,
// dica de primeira vez uma vez só. Com movimento reduzido: o gesto continua, sem espiada. No computador nada disso
// aparece. Retomadas inventadas são gravadas pela própria página (base copiada só para este teste).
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

const HOJE = '2026-09-22';
const dia = n => { const d = new Date(HOJE + 'T12:00:00'); d.setDate(d.getDate() + n); return d.toISOString().slice(0, 10); };

// Toque de verdade: o Chromium gera os pointer events (pointerType "touch") e respeita o touch-action
async function deslizar(page, cdp, x0, y0, x1, y1, { passos = 12, ms = 16 } = {}) {
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: x0, y: y0, id: 1 }] });
    for (let i = 1; i <= passos; i++) {
        await page.waitForTimeout(ms);
        await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: x0 + (x1 - x0) * i / passos, y: y0 + (y1 - y0) * i / passos, id: 1 }] });
    }
    await page.waitForTimeout(ms);
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
    await page.waitForTimeout(700);
}

// Grava retomadas inventadas pela página (o servidor do sandbox guarda na base copiada) e devolve os ids usados
async function semearRetomadas(page) {
    return page.evaluate(async ({ datas }) => {
        const livres = D.conversas.filter(c => !retomadas[c.id] && !c._fechado && c.tipo_negocio !== 'venda_para_loja').slice(0, datas.length);
        for (let i = 0; i < livres.length; i++) {
            await gravarRetomada(livres[i], { resultado: 'retorno', proximo_em: datas[i], obs: '' });
        }
        aoMudarRegistros();
        return livres.map(c => c.id);
    }, { datas: [dia(2), dia(2), dia(5), dia(-1)] });
}

// ── Verificações dentro da página ──
function verificarTelas({ largura, tema }) {
    const problemas = [];
    const espera = ms => new Promise(r => setTimeout(r, ms));
    const visivel = el => !!el && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden';
    const lum = cor => {
        const m = String(cor).match(/[\d.]+/g);
        if (!m) return null;
        const [r, g, b, a = 1] = m.map(Number);
        if (a < 0.5) return null;
        return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
    };
    const lateral = onde => { if (document.documentElement.scrollWidth > innerWidth + 1) problemas.push(`${onde}: rolagem lateral (${document.documentElement.scrollWidth} > ${innerWidth})`); };
    const escuro = tema === 'dark';
    const forte = el => { const l = lum(getComputedStyle(el).backgroundColor); return l !== null && (escuro ? l > 0.8 : l < 0.15); };
    return (async () => {
        // A. Celular nativo
        const html = getComputedStyle(document.documentElement);
        if (!/rgba\(0, 0, 0, 0\)|transparent/.test(html.webkitTapHighlightColor)) problemas.push(`destaque de toque no html: ${html.webkitTapHighlightColor}`);
        if (!/interactive-widget=resizes-content/.test(document.querySelector('meta[name="viewport"]').content)) problemas.push('viewport sem interactive-widget=resizes-content');
        for (const sel of ['.tabbar-item', '.gf-preset', '#btnAtender', '#btnTema']) {
            const el = document.querySelector(sel), cs = getComputedStyle(el);
            if (cs.touchAction !== 'manipulation') problemas.push(`${sel} sem touch-action: manipulation (${cs.touchAction})`);
            if (cs.userSelect !== 'none' && cs.webkitUserSelect !== 'none') problemas.push(`${sel} sem user-select: none`);
        }
        if (getComputedStyle(document.body).userSelect === 'none') problemas.push('user-select: none no body (texto do cliente tem de poder ser copiado)');
        if (getComputedStyle(document.documentElement).overscrollBehaviorY === 'none') problemas.push('overscroll-behavior: none no html');
        for (const [id, dica] of [['buscaInput', 'search'], ['oppBusca', 'search'], ['estBusca', 'search'], ['rObs', 'done']]) {
            if (document.getElementById(id)?.getAttribute('enterkeyhint') !== dica) problemas.push(`#${id} sem enterkeyhint="${dica}"`);
        }
        // theme-color acompanha o tema escolhido à mão (as duas metas, para qualquer tema do sistema)
        const corDaBarra = () => [...document.querySelectorAll('meta[name="theme-color"]')].map(m => m.content.toLowerCase());
        const hex = cor => '#' + String(cor).match(/\d+/g).slice(0, 3).map(n => (+n).toString(16).padStart(2, '0')).join('');
        document.getElementById('btnTema').click();
        await espera(150);
        const fundo = hex(getComputedStyle(document.body).backgroundColor);
        if (corDaBarra().some(c => c !== fundo)) problemas.push(`theme-color não acompanhou o tema trocado à mão: ${corDaBarra().join(', ')} (fundo ${fundo})`);
        document.getElementById('btnTema').click();
        await espera(150);

        // B. Hoje: "Fila de hoje" herói, faixa dos 7 dias e cartões de atenção
        document.getElementById('tab-overview').click();
        await espera(300);
        scrollTo(0, 0);
        const hoje = document.getElementById('celHoje');
        if (!visivel(hoje)) problemas.push('Hoje do celular não aparece');
        else {
            const numero = document.getElementById('celHojeNumero')?.textContent.trim();
            const contagem = document.getElementById('atenderContagem').textContent.trim() || '0';
            if (numero !== contagem) problemas.push(`"Fila de hoje" mostra ${numero}, o botão Atender diz ${contagem}`);
            const rotulo = hoje.querySelector('.cel-rotulo');
            if (!rotulo || getComputedStyle(rotulo).textTransform !== 'uppercase') problemas.push('rótulo do Hoje sem caixa alta');
            if (parseFloat(getComputedStyle(document.getElementById('celHojeNumero')).fontSize) < 44) problemas.push('número do Hoje não é herói (fonte < 44 px)');
            const botao = document.getElementById('celHojeAtender');
            if (!botao || !forte(botao)) problemas.push(`botão principal do Hoje não é ${escuro ? 'claro' : 'preto'}: ${botao && getComputedStyle(botao).backgroundColor}`);
            if (botao && botao.getBoundingClientRect().width < hoje.getBoundingClientRect().width * 0.7) problemas.push('botão principal do Hoje não é largo');
            const dias = [...document.querySelectorAll('#celSemana .cel-dia')];
            if (dias.length !== 7) problemas.push(`faixa com ${dias.length} dias, e não 7`);
            if (dias[0]?.getAttribute('aria-current') !== 'date') problemas.push('o 1º dia da faixa não é hoje');
            const d2 = document.querySelector(`#celSemana .cel-dia[data-dia="${window.__dia2}"]`);
            if (!d2 || d2.dataset.n !== '2' || !d2.classList.contains('tem')) problemas.push(`dia ${window.__dia2} sem as 2 retomadas marcadas (${d2 && d2.dataset.n})`);
            if (!dias[0]?.classList.contains('atrasada')) problemas.push('retomada atrasada não aparece no dia de hoje');
            const resumo = document.getElementById('celSemanaResumo')?.textContent || '';
            if (!/4 retomadas/.test(resumo) || !/1 atrasada/.test(resumo)) problemas.push(`resumo da faixa sem a conta: "${resumo}"`);
            const cartoes = [...hoje.querySelectorAll('.cel-atencao')];
            if (cartoes.length !== 4) problemas.push(`${cartoes.length} cartões de atenção, e não 4`);
            const acao = getComputedStyle(document.documentElement).getPropertyValue('--cel-acao').trim();
            const comAcao = cartoes.filter(c => c.classList.contains('precisa'));
            if (!comAcao.length) problemas.push('nenhum cartão de atenção marcado como "precisa de ação"');
            for (const c of comAcao) if (!/\d/.test(getComputedStyle(c).boxShadow + getComputedStyle(c).borderColor) || !acao) problemas.push('cartão "precisa de ação" sem a cor de atenção');
            if (cartoes.some(c => !c.classList.contains('precisa') && Number(c.dataset.n) > 0)) problemas.push('cartão com número e sem a cor de atenção');
            // A seleção do período é preta (branca no escuro), não azul
            const periodo = document.querySelector('.gf-preset.active');
            if (periodo && !forte(periodo)) problemas.push(`seleção do período não é ${escuro ? 'clara' : 'preta'}: ${getComputedStyle(periodo).backgroundColor}`);
            const abaAtiva = document.querySelector('.tabbar-item.active');
            if (abaAtiva && getComputedStyle(abaAtiva).color !== getComputedStyle(document.getElementById('pageTitle')).color) problemas.push('aba ativa da barra de baixo não usa a cor do texto');
        }
        lateral('Hoje');

        // C. Um dia da faixa abre a fila por dia, naquele dia
        document.querySelector(`#celSemana .cel-dia[data-dia="${window.__dia2}"]`)?.click();
        await espera(500);
        const agenda = document.getElementById('celAgenda');
        if (!visivel(agenda)) problemas.push('o dia da faixa não abriu a fila por dia');
        else {
            const linhas = [...agenda.querySelectorAll('.agenda-dia')];
            if (linhas.length !== 7) problemas.push(`fila por dia com ${linhas.length} dias, e não 7`);
            const linha = agenda.querySelector(`.agenda-dia[data-dia="${window.__dia2}"]`);
            if (!linha || linha.querySelectorAll('.agenda-item').length !== 2) problemas.push('o dia com 2 retomadas não lista os 2 clientes');
            if (!linhas.some(l => /Nada marcado/.test(l.textContent))) problemas.push('dia vazio sem "Nada marcado"');
            if (agenda.querySelector('.agenda-item .agenda-avatar img')) problemas.push('foto de cliente na fila por dia (só iniciais)');
            const ini = agenda.querySelector('.agenda-avatar')?.textContent.trim() || '';
            if (!/^\S{1,2}$/u.test(ini)) problemas.push(`avatar sem iniciais: "${ini}"`);
            if (!/4 retomadas/.test(document.getElementById('celAgendaResumo')?.textContent || '')) problemas.push('rodapé da fila por dia sem a conta');
            const modo = document.querySelector('#celFilaModo [data-cel-modo="agenda"]');
            if (modo?.getAttribute('aria-pressed') !== 'true' || !forte(modo)) problemas.push('botão "Por dia" não ficou selecionado em preto');
            if (visivel(document.getElementById('oppBody'))) problemas.push('lista da fila continua na tela com a fila por dia');
            document.getElementById('celAgendaProxima')?.click();
            await espera(200);
            if (agenda.querySelector('.agenda-dia')?.dataset.dia !== window.__dia7) problemas.push('› não passou para a semana seguinte');
            lateral('fila por dia');
            document.getElementById('celAgendaAnterior')?.click();
            await espera(200);
            document.querySelector('#celFilaModo [data-cel-modo="lista"]')?.click();
            await espera(300);
            if (!visivel(document.getElementById('oppBody'))) problemas.push('"Lista" não voltou a lista da fila');
        }
        const atenderFila = document.getElementById('btnAtenderFila');
        if (!forte(atenderFila)) problemas.push(`"Atender esta fila" não é ${escuro ? 'claro' : 'preto'}`);
        lateral('fila');

        // D. Atender em passos
        document.querySelector('[data-pill-grupo="todas"]')?.click();
        await espera(300);
        atenderFila.click();
        await espera(900);
        const at = document.getElementById('atender');
        const passo = () => at.dataset.passo;
        const ir = document.getElementById('atIrRegistro');
        if (passo() !== '1') problemas.push(`Atender começa no passo ${passo()}`);
        const barra = at.querySelector('.at-passos');
        if (!visivel(barra) || barra.querySelectorAll('[data-passo]').length !== 3) problemas.push('Atender sem a barra dos 3 passos');
        if (visivel(at.querySelector('.at-registro'))) problemas.push('passo 1 já mostra o registro');
        if (!visivel(at.querySelector('.at-resumo'))) problemas.push('passo 1 sem o resumo');
        if (!/Responder/i.test(ir.textContent) || !forte(ir)) problemas.push(`botão do passo 1: "${ir.textContent.trim()}"`);
        if (!visivel(document.getElementById('atTravei'))) problemas.push('Atender sem o "Travei"');
        lateral('Atender passo 1');
        ir.click();
        await espera(300);
        if (passo() !== '2') problemas.push('"Responder" não levou ao passo 2');
        if (at.querySelector('.mensagem-box') && !visivel(at.querySelector('.mensagem-box'))) problemas.push('passo 2 sem a mensagem sugerida');
        const chips = [...at.querySelectorAll('.at-problemas [data-problema]')];
        if (chips.length < 2) problemas.push('passo 2 sem os atalhos de problemas comuns');
        at.querySelector('[data-problema="sem_resposta"]')?.click();
        await espera(300);
        if (passo() !== '3') problemas.push('"Não responde" não levou ao passo 3');
        if (!at.querySelector('.at-resultado[data-resultado="tentativa"]')?.classList.contains('sugerido')) problemas.push('"Não responde" não sugeriu "Chamei, ainda sem resposta"');
        if (!visivel(at.querySelector('.at-registro'))) problemas.push('passo 3 sem o registro');
        if (!ir.hidden && visivel(ir)) problemas.push('botão de passo continua no passo 3');
        if (document.getElementById('atObs').getBoundingClientRect().top > at.querySelector('.at-resultado').getBoundingClientRect().top) problemas.push('observação depois dos botões que gravam');
        document.getElementById('atTravei')?.click();
        await espera(200);
        const travei = document.getElementById('atTraveiPainel');
        if (!visivel(travei) || !travei?.querySelector('[data-travei="ficha"]')) problemas.push('"Travei" não abriu as saídas');
        travei?.querySelector('[data-travei="passo1"]')?.click();
        await espera(200);
        if (passo() !== '1') problemas.push('"Voltar ao passo 1" não voltou');
        at.querySelector('.at-passos [data-passo="3"]')?.click();
        await espera(200);
        if (passo() !== '3') problemas.push('tocar no passo 3 da barra não foi para ele');
        document.getElementById('atProximo').click();
        await espera(500);
        if (passo() !== '1') problemas.push('próximo cliente não voltou ao passo 1');
        lateral('Atender');
        document.getElementById('atFechar').click();
        await espera(300);

        // E. Ficha: motos lado a lado, com o "por que", e iniciais no lugar de foto
        const comMotos = D.conversas.find(c => (c._estoque.length || alternativasEstoque(c).length) >= 2);
        if (!comMotos) problemas.push('base sem cliente com 2 motos no estoque para a ficha');
        else {
            openLeadModal(comMotos.id);
            await espera(700);
            const itens = [...document.querySelectorAll('#mEstoque .estoque-item')].filter(visivel);
            if (itens.length < 2 || Math.abs(itens[0].getBoundingClientRect().top - itens[1].getBoundingClientRect().top) > 2) problemas.push('motos da ficha uma embaixo da outra (deviam ficar lado a lado)');
            if (!itens.every(i => i.querySelector('.estoque-porque')?.textContent.trim())) problemas.push('moto da ficha sem o "por que"');
            if (document.getElementById('mEstoque').dataset.semArrasto === undefined) problemas.push('faixa de motos da ficha sem data-sem-arrasto (brigaria com o deslizar)');
            const av = document.getElementById('mAvatar').textContent.trim();
            if (!/^\S{1,2}$/u.test(av) || av.length < 1) problemas.push(`avatar da ficha sem iniciais: "${av}"`);
            const folha = document.querySelector('#leadModal .modal-container');
            if (getComputedStyle(folha).overscrollBehaviorY !== 'contain') problemas.push('folha da ficha sem overscroll-behavior: contain');
            if (getComputedStyle(folha).animationName !== 'none') problemas.push(`folha ainda entra por keyframe (${getComputedStyle(folha).animationName}): o gesto não consegue pegar`);
            if (getComputedStyle(document.querySelector('#leadModal .modal-header')).touchAction !== 'none') problemas.push('cabeçalho da folha sem touch-action: none');
            lateral('ficha');
            closeLeadModal();
            await espera(300);
        }

        // F. Estoque: chips, "Ajustar", uma coluna e ficha em tela cheia
        document.getElementById('tab-stock').click();
        await espera(500);
        const chipsEst = [...document.querySelectorAll('#estChips .est-chip')];
        if (chipsEst.length < 4) problemas.push('Estoque sem os chips de filtro');
        else {
            const escolhido = chipsEst[1].dataset.situacao;
            chipsEst[1].click();
            await espera(300);
            if (document.getElementById('estSituacao').value !== escolhido) problemas.push('chip do Estoque não filtrou');
            const marcado = document.querySelector(`#estChips .est-chip[data-situacao="${escolhido}"]`);   // os chips são redesenhados
            if (marcado?.getAttribute('aria-pressed') !== 'true' || !forte(marcado)) problemas.push('chip escolhido não ficou preto');
            document.querySelector('#estChips .est-chip[data-situacao="todas"]')?.click();
            await espera(300);
        }
        const ajustar = document.getElementById('estAjustar');
        if (!visivel(ajustar)) problemas.push('Estoque sem o "Ajustar"');
        else {
            if (visivel(document.getElementById('estOrdem'))) problemas.push('Estoque mostra "Ordenar" sem tocar em Ajustar');
            ajustar.click();
            await espera(150);
            if (!visivel(document.getElementById('estOrdem'))) problemas.push('"Ajustar" não abriu marca e ordem');
            ajustar.click();
        }
        const cards = [...document.querySelectorAll('#estGrade .estoque-card')].slice(0, 4);
        if (cards.length > 1 && new Set(cards.map(c => Math.round(c.getBoundingClientRect().left))).size !== 1) problemas.push('cards do Estoque em mais de uma coluna');
        lateral('Estoque');
        cards[0]?.click();
        await espera(700);
        const gaveta = document.getElementById('drawerCampanhaEstoque').getBoundingClientRect();
        if (gaveta.top > 1 || gaveta.height < innerHeight - 2) problemas.push(`ficha da moto não ocupa a tela toda (topo ${Math.round(gaveta.top)}, altura ${Math.round(gaveta.height)} de ${innerHeight})`);
        lateral('ficha da moto');
        window.fecharDrawerCampanha();
        await espera(400);
        return [...new Set(problemas)].map(p => `[${largura} ${tema}] ${p}`);
    })();
}

(async () => {
    const base = path.resolve(process.argv[2] || '.');
    const prints = process.argv[3] ? path.resolve(process.argv[3]) : null;
    if (prints) fs.mkdirSync(prints, { recursive: true });
    const porta = await sortearPorta(() => 9300 + Math.floor(Math.random() * 90));
    const srv = spawn(process.env.PYTHON || 'python3', [path.join(base, 'servidor_sandbox.py'), '--sintetico', base, '--porta', String(porta)],
        { cwd: base, stdio: 'ignore' });
    const url = `http://127.0.0.1:${porta}/`;
    const problemas = [];
    const { chromium } = carregarPlaywright();
    const exe = fs.existsSync('/opt/pw-browsers/chromium/chrome') ? '/opt/pw-browsers/chromium/chrome' : undefined;
    let browser;
    const abrir = async (opcoes, tema, extra = {}) => {
        const contexto = await browser.newContext({ ...opcoes, colorScheme: tema, timezoneId: 'America/Sao_Paulo', locale: 'pt-BR', ...extra });
        await contexto.addInitScript(t => { try { localStorage.setItem('mrmotos.tema', t); } catch (e) { } }, tema);
        const page = await contexto.newPage();
        await page.clock.setFixedTime(new Date(HOJE + 'T17:40:00-03:00'));
        page.on('pageerror', e => problemas.push(`erro de JS: ${e.message}`));
        await page.goto(url, { waitUntil: 'load' });
        await page.waitForFunction(() => typeof modoServidor !== 'undefined' && modoServidor && !document.getElementById('carregandoDados'), null, { timeout: 30000 });
        await page.waitForTimeout(600);
        await page.evaluate(d => { window.__dia2 = d[0]; window.__dia7 = d[1]; }, [dia(2), dia(7)]);
        return { contexto, page };
    };
    try {
        await esperarPorta(url);
        browser = await chromium.launch(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH } : exe ? { executablePath: exe } : {});
        const celular = { viewport: { width: 375, height: 812 }, isMobile: true, hasTouch: true };
        const tablet = { viewport: { width: 768, height: 1024 }, isMobile: true, hasTouch: true };
        let semeado = false;
        for (const [largura, opcoes] of [['375', celular], ['768', tablet]]) for (const tema of ['light', 'dark']) {
            const { contexto, page } = await abrir(opcoes, tema);
            if (!semeado) { await semearRetomadas(page); semeado = true; await page.reload(); await page.waitForFunction(() => typeof modoServidor !== 'undefined' && modoServidor && !document.getElementById('carregandoDados'), null, { timeout: 30000 }); await page.waitForTimeout(600); await page.evaluate(d => { window.__dia2 = d[0]; window.__dia7 = d[1]; }, [dia(2), dia(7)]); }
            (await page.evaluate(verificarTelas, { largura, tema })).forEach(p => problemas.push(p));
            if (prints) await page.screenshot({ path: path.join(prints, `celular-${largura}-${tema}.png`) });
            await contexto.close();
        }

        // G. Gestos com toque de verdade (375, claro)
        {
            const { contexto, page } = await abrir(celular, 'light');
            const cdp = await contexto.newCDPSession(page);
            const pos = id => page.evaluate(i => document.getElementById(i).textContent.trim(), id);
            await page.evaluate(() => { document.getElementById('tab-opportunities').click(); document.querySelector('[data-pill-grupo="todas"]')?.click(); });
            await page.waitForTimeout(300);
            await page.evaluate(() => document.getElementById('btnAtenderFila').click());
            await page.waitForTimeout(900);
            // Dica de primeira vez: uma linha, "Entendi" e a espiada
            const dica = await page.evaluate(() => { const d = document.querySelector('#atender .dica-gesto'); return d && d.getClientRects().length ? d.textContent : ''; });
            if (!/Arraste/.test(dica)) problemas.push('[gestos] Atender sem a dica de primeira vez');
            await page.evaluate(() => document.querySelector('#atender .dica-gesto [data-dica-ok]')?.click());
            const p0 = await pos('atPosicao');
            await deslizar(page, cdp, 320, 420, 40, 424);
            const p1 = await pos('atPosicao');
            if (p1 === p0) problemas.push(`[gestos] deslizar para a esquerda não passou para o próximo (${p0})`);
            await deslizar(page, cdp, 60, 420, 340, 418);
            if (await pos('atPosicao') !== p0) problemas.push('[gestos] deslizar para a direita não voltou ao anterior');
            await deslizar(page, cdp, 8, 420, 300, 420);
            if (await pos('atPosicao') !== p0) problemas.push('[gestos] deslize começando na borda da tela trocou de cliente');
            await deslizar(page, cdp, 200, 600, 210, 200);
            if (await pos('atPosicao') !== p0) problemas.push('[gestos] rolagem vertical trocou de cliente');
            await deslizar(page, cdp, 320, 420, 290, 421, { passos: 12, ms: 60 });
            if (await pos('atPosicao') !== p0) problemas.push('[gestos] arrasto curto e lento trocou de cliente');
            const sobra = await page.evaluate(() => document.getElementById('atCorpo').style.transform);
            if (sobra && sobra !== 'none' && !/\(0px\)/.test(sobra)) problemas.push(`[gestos] o corpo do Atender ficou deslocado: ${sobra}`);
            await page.evaluate(() => document.getElementById('atFechar').click());
            await page.waitForTimeout(300);
            await page.evaluate(() => document.getElementById('btnAtenderFila').click());
            await page.waitForTimeout(700);
            if (await page.evaluate(() => !!document.querySelector('#atender .dica-gesto'))) problemas.push('[gestos] dica do Atender apareceu de novo depois do "Entendi"');
            await page.evaluate(() => document.getElementById('atFechar').click());
            await page.waitForTimeout(300);

            // Ficha aberta pela fila por dia: deslizar passa de cliente; puxar o cabeçalho fecha
            await page.evaluate(() => { showTab('opportunities'); document.querySelector('#celFilaModo [data-cel-modo="agenda"]')?.click(); });
            await page.waitForTimeout(300);
            await page.evaluate(() => document.querySelector('#celAgenda .agenda-item')?.click());
            await page.waitForTimeout(800);
            await page.evaluate(() => document.querySelector('#leadModal .dica-gesto [data-dica-ok]')?.click());
            const f0 = await pos('mPosicao');
            if (!/de 4$/.test(f0)) problemas.push(`[gestos] ficha aberta pela fila por dia sem as setas da lista ("${f0}")`);
            await deslizar(page, cdp, 320, 560, 40, 562);
            if (await pos('mPosicao') === f0) problemas.push('[gestos] deslizar na ficha não passou para o próximo');
            const cab = await page.evaluate(() => { const r = document.querySelector('#leadModal .modal-header').getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + 20 }; });
            await deslizar(page, cdp, cab.x, cab.y, cab.x + 4, cab.y + 520, { passos: 14, ms: 16 });
            if (await page.evaluate(() => fichaAberta())) problemas.push('[gestos] puxar a ficha para baixo não fechou');
            // Folha com rascunho só resiste
            await page.evaluate(() => { abrirRetomada(D.conversas[0].id); document.getElementById('rObs').value = 'vai ver com a esposa'; });
            await page.waitForTimeout(600);
            const cr = await page.evaluate(() => { const r = document.querySelector('#retomadaModal .modal-header').getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + 20 }; });
            await deslizar(page, cdp, cr.x, cr.y, cr.x, cr.y + 500, { passos: 14, ms: 16 });
            if (!(await page.evaluate(() => retomadaAberta()))) problemas.push('[gestos] folha com observação escrita fechou ao ser puxada (devia só resistir)');
            await page.evaluate(() => { document.getElementById('rObs').value = ''; });
            await deslizar(page, cdp, cr.x, cr.y, cr.x, cr.y + 500, { passos: 14, ms: 16 });
            if (await page.evaluate(() => retomadaAberta())) problemas.push('[gestos] folha sem rascunho não fechou ao ser puxada');
            const fundoPreso = await page.evaluate(() => document.getElementById('retomadaModal').style.backgroundColor);
            if (fundoPreso) problemas.push(`[gestos] o véu da folha ficou com a cor do arrasto: ${fundoPreso}`);
            // Card da fila: desligado sem o aviso com Desfazer; com a chave e o toast, o deslize revela as 2 ações com nome
            const linhaDaFila = () => page.evaluate(() => {
                showTab('opportunities'); definirModoFila('lista');
                const tr = document.querySelector('#oppBody tr[data-ficha]');
                tr.scrollIntoView({ block: 'center' });
                const r = tr.getBoundingClientRect();
                return r.top + r.height / 2;
            });
            let y = await linhaDaFila();
            await deslizar(page, cdp, 300, y, 60, y + 2);
            if (await page.evaluate(() => !!document.querySelector('.acoes-card') || fichaAberta())) problemas.push('[gestos] card da fila reagiu ao deslize sem a chave');
            // Com a chave ligada vale o aviso de verdade (toast da frente C, interface.js), sem imitação
            if (!(await page.evaluate(() => typeof window.toast === 'function'))) problemas.push('[gestos] o painel não tem o aviso com Desfazer (window.toast)');
            await page.evaluate(() => { if (fichaAberta()) closeLeadModal(); Gestos.chaves.cardDaFila = true; document.body.classList.add('gesto-card-fila'); });
            y = await linhaDaFila();
            await deslizar(page, cdp, 300, y, 60, y + 2);
            const acoes = await page.evaluate(() => [...document.querySelectorAll('.acoes-card button')].map(b => b.textContent));
            if (!acoes.includes('Chamei, sem resposta') || !acoes.includes('O que aconteceu?')) problemas.push(`[gestos] card da fila com a chave não revelou as ações (${acoes.join(', ')})`);
            await page.evaluate(() => [...document.querySelectorAll('.acoes-card button')].pop()?.click());
            if (await page.evaluate(() => !!document.querySelector('.acoes-card'))) problemas.push('[gestos] "Cancelar" não fechou as ações do card');
            // "Chamei, sem resposta" grava e o aviso oferece Desfazer, que apaga o registro (o mesmo aviso da retomada)
            y = await linhaDaFila();
            const idCard = await page.evaluate(() => document.querySelector('#oppBody tr[data-ficha]').dataset.ficha);
            const registrosDo = () => page.evaluate(id => (retomadas[id] || []).length, idCard);
            const antes = await registrosDo();
            await deslizar(page, cdp, 300, y, 60, y + 2);
            await page.evaluate(() => [...document.querySelectorAll('.acoes-card button')].find(b => b.textContent === 'Chamei, sem resposta')?.click());
            await page.waitForTimeout(800);
            if (await registrosDo() !== antes + 1) problemas.push('[gestos] "Chamei, sem resposta" do card não gravou o registro');
            const desfazer = await page.evaluate(() => [...document.querySelectorAll('#aviso .toast:not(.toast-saindo) .toast-acao')].map(b => b.textContent));
            if (!desfazer.includes('Desfazer')) problemas.push(`[gestos] o aviso do card não oferece Desfazer (${desfazer.join(', ') || 'sem botão'})`);
            await page.evaluate(() => [...document.querySelectorAll('#aviso .toast-acao')].find(b => b.textContent === 'Desfazer')?.click());
            await page.waitForTimeout(800);
            if (await registrosDo() !== antes) problemas.push('[gestos] Desfazer do card não apagou o registro');
            await contexto.close();
        }

        // H. Movimento reduzido: o gesto continua, sem espiada; nada fica animando transform
        {
            const { contexto, page } = await abrir(celular, 'light', { reducedMotion: 'reduce' });
            const cdp = await contexto.newCDPSession(page);
            await page.evaluate(() => { try { localStorage.removeItem('mrmotos.dica.atender'); } catch (e) { } document.getElementById('tab-opportunities').click(); document.querySelector('[data-pill-grupo="todas"]')?.click(); });
            await page.waitForTimeout(300);
            await page.evaluate(() => document.getElementById('btnAtenderFila').click());
            await page.waitForTimeout(200);
            const animando = await page.evaluate(() => document.getElementById('atCorpo').getAnimations().length);
            if (animando) problemas.push('[reduzido] a dica espiou com movimento reduzido');
            await page.evaluate(() => document.querySelector('#atender .dica-gesto [data-dica-ok]')?.click());
            await page.waitForTimeout(600);
            const p0 = await page.evaluate(() => document.getElementById('atPosicao').textContent);
            await deslizar(page, cdp, 320, 420, 40, 424);
            if (await page.evaluate(() => document.getElementById('atPosicao').textContent) === p0) problemas.push('[reduzido] deslizar não passou de cliente com movimento reduzido');
            const resto = await page.evaluate(() => { const cs = getComputedStyle(document.getElementById('atCorpo')); return cs.transitionProperty.includes('transform') && parseFloat(cs.transitionDuration) > 0 ? cs.transitionProperty : ''; });
            if (resto) problemas.push(`[reduzido] o corpo do Atender ficou com transição de transform: ${resto}`);
            await contexto.close();
        }

        // I. Computador: nada do celular aparece
        {
            const { contexto, page } = await abrir({ viewport: { width: 1440, height: 900 } }, 'light');
            const achados = await page.evaluate(async () => {
                const p = [];
                const vis = el => !!el && el.getClientRects().length > 0;
                if (vis(document.getElementById('celHoje'))) p.push('Hoje do celular aparece no computador');
                document.getElementById('tab-opportunities').click();
                await new Promise(r => setTimeout(r, 300));
                if (vis(document.getElementById('celFilaModo'))) p.push('"Lista | Por dia" aparece no computador');
                document.getElementById('btnAtenderFila').click();
                await new Promise(r => setTimeout(r, 800));
                if (vis(document.querySelector('.at-passos')) || vis(document.querySelector('.at-problemas'))) p.push('passos ou problemas comuns do Atender aparecem no computador');
                if (!vis(document.querySelector('.at-registro')) || !vis(document.querySelector('.at-resumo'))) p.push('Atender do computador escondeu partes');
                if (document.querySelector('#atender .dica-gesto')) p.push('dica de gesto no computador');
                document.getElementById('atFechar').click();
                if (getComputedStyle(document.getElementById('estChips') || document.body).display !== 'none' && document.getElementById('estChips')) {
                    document.getElementById('tab-stock').click();
                    await new Promise(r => setTimeout(r, 300));
                    if (vis(document.getElementById('estChips'))) p.push('chips do Estoque do celular no computador');
                }
                return p;
            });
            achados.forEach(p => problemas.push(`[1440] ${p}`));
            await contexto.close();
        }
    } catch (e) {
        problemas.push('falha no teste: ' + (e.stack || e.message));
    } finally {
        if (browser) await browser.close();
        srv.kill();
    }
    if (problemas.length) {
        console.error([...new Set(problemas)].join('\n'));
        process.exit(1);
    }
    console.log('Celular ok: Hoje, fila por dia, Atender em passos, ficha, Estoque, celular nativo e gestos');
})();
