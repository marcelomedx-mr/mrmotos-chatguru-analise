// tests/consertos_smoke.js — consertos de tela da análise de 09/11/2026 (pacote 1), no Chromium, sobre o SANDBOX da
// base sintética.
//   node tests/consertos_smoke.js <base>      (o teste em Python copia sandbox_painel/ para dentro da base)
//
// No computador (1366×768): o sinal "Perdas por falta de retorno da loja" não aponta vendedor pelo nome ("sem
// ranking", decisão de 08/11); a barra do Pulso do Estoque mostra a proporção de verdade (com 0/0/0 fica vazia, sem
// três terços iguais); exportar a Fila e os Leads avisa o servidor antes de baixar (POST /api/registro/exportou, spec
// 019 F) e, se o aviso falha, não baixa; o velocímetro diz que vale qualquer 1ª mensagem (a régua do jogo é outra);
// os nomes de tela sem jargão (saem SLA, Match de estoque, Plantão e C2B2C; ficam Follow-ups e Score).
// No celular (390 e 320, toque): setas e fechar do Atender com 44 px; observação do Atender e mês da Saúde com 16 px
// (abaixo disso o iPhone dá zoom); sub-itens do menu com 44 px; rótulos da barra de baixo e botões de WhatsApp com
// contraste de leitura (4,5:1) no tema claro; nada alarga a página.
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

// ── Dentro da página: contraste de leitura (WCAG) do texto de um elemento sobre o fundo que de fato aparece ──
function instalarContraste() {
    const ler = s => {
        s = String(s);
        const n = (s.match(/-?[\d.]+(?:e-?\d+)?/g) || []).map(Number);
        if (n.length < 3) return null;
        // color-mix devolve "color(srgb r g b / a)", com os canais de 0 a 1
        if (/^color\(/.test(s)) return { r: n[0] * 255, g: n[1] * 255, b: n[2] * 255, a: n.length > 3 ? n[3] : 1 };
        return { r: n[0], g: n[1], b: n[2], a: n.length > 3 ? n[3] : 1 };
    };
    const sobre = (cima, baixo) => ({
        r: cima.r * cima.a + baixo.r * (1 - cima.a), g: cima.g * cima.a + baixo.g * (1 - cima.a),
        b: cima.b * cima.a + baixo.b * (1 - cima.a), a: 1,
    });
    const fundo = el => {
        const camadas = [];
        for (let e = el; e; e = e.parentElement) {
            const c = ler(getComputedStyle(e).backgroundColor);
            if (c && c.a > 0) { camadas.push(c); if (c.a >= 1) break; }
        }
        const escuro = matchMedia('(prefers-color-scheme: dark)').matches;
        let cor = escuro ? { r: 0, g: 0, b: 0, a: 1 } : { r: 255, g: 255, b: 255, a: 1 };
        for (const c of camadas.reverse()) cor = sobre(c, cor);
        return cor;
    };
    const lum = c => {
        const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
        return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b);
    };
    window.__contraste = el => {
        const fd = fundo(el);
        const texto = sobre(ler(getComputedStyle(el).color), fd);
        const [a, b] = [lum(texto), lum(fd)].sort((x, y) => y - x);
        return (a + 0.05) / (b + 0.05);
    };
}

// ── Computador ──
function verificarComputador() {
    const problemas = [];
    // 1. "Sem ranking": o sinal das perdas não aponta ninguém pelo nome
    const sinais = document.getElementById('insightsGrid');
    const perdas = [...sinais.querySelectorAll('.insight-linha')].find(l => /Perdas por falta de retorno/.test(l.textContent));
    if (!perdas) problemas.push('base sem o sinal "Perdas por falta de retorno da loja" (o teste não confere nada)');
    if (/Principal:/.test(sinais.textContent)) problemas.push('sinal da Visão Geral aponta vendedor pelo nome ("Principal: …")');

    // 2. Pulso do Estoque: a barra tem o tamanho dos números
    const barra = document.querySelector('#bentoEstoquePulso .stock-mix-bar');
    if (!barra) problemas.push('Pulso do Estoque sem a barra');
    else {
        const numeros = [...document.querySelectorAll('#bentoEstoquePulso .cmd-tick-meta > span')].map(s => parseInt(s.textContent.trim(), 10));
        const fatias = [...barra.children].map(f => parseFloat(getComputedStyle(f).flexGrow));
        const soma = numeros.reduce((a, b) => a + b, 0);
        if (numeros.length !== 3 || numeros.some(Number.isNaN)) problemas.push(`Pulso do Estoque: legenda inesperada (${numeros.join('/')})`);
        else if (soma === 0) {
            if (!barra.classList.contains('stock-mix-vazia') || fatias.some(f => f > 0)) problemas.push(`barra do estoque cheia com 0/0/0 (fatias ${fatias.join('/')})`);
        } else if (fatias.join('/') !== numeros.join('/')) problemas.push(`barra do estoque ${fatias.join('/')} para ${numeros.join('/')} motos`);
    }

    // 4. As duas réguas de "15 min": o velocímetro diz que vale qualquer 1ª mensagem
    const dica = document.querySelector('#bentoSla .sla-gauge-svg-wrap, .sla-gauge-svg-wrap')?.dataset.tipRows || '';
    if (!/qualquer/i.test(dica) || !/No prazo/.test(dica)) problemas.push(`velocímetro sem dizer que vale qualquer 1ª mensagem e que o "No prazo" do jogo é outra conta: "${dica}"`);
    return problemas;
}

// 5. Nomes de tela sem jargão (decisão do dono, 09/11): saem SLA, Match de estoque, Plantão e C2B2C; ficam Follow-ups
// e Score. Olha o texto e as dicas (data-tip-*) da tela aberta.
function jargaoNaTela() {
    const dicas = [...document.querySelectorAll('[data-tip-title], [data-tip-badge], [data-tip-hero]')]
        .map(e => [e.dataset.tipTitle, e.dataset.tipBadge, e.dataset.tipHero].join(' '));
    const opcoes = [...document.querySelectorAll('option, button, h3, .cmd-card-kicker, .task-prog-label')].map(e => e.textContent);
    const texto = [document.querySelector('.main-content').innerText, ...dicas, ...opcoes].join('\n');
    return [...new Set(texto.match(/\bSLA\b|C2B2C|Plant[ãa]o|Match de [Ee]stoque/g) || [])];
}

(async () => {
    const base = path.resolve(process.argv[2] || '.');
    const porta = await sortearPorta(() => 9400 + Math.floor(Math.random() * 90));
    const srv = spawn(process.env.PYTHON || 'python3', [path.join(base, 'servidor_sandbox.py'), '--sintetico', base, '--porta', String(porta)],
        { cwd: base, stdio: 'ignore' });
    const url = `http://127.0.0.1:${porta}/`;
    const problemas = [];
    const { chromium } = carregarPlaywright();
    const exe = fs.existsSync('/opt/pw-browsers/chromium/chrome') ? '/opt/pw-browsers/chromium/chrome' : undefined;
    let browser;
    const abrir = async (opcoes, nome) => {
        const contexto = await browser.newContext({ ...opcoes, colorScheme: 'light', timezoneId: 'America/Sao_Paulo', locale: 'pt-BR' });
        await contexto.addInitScript(() => { try { localStorage.setItem('mrmotos.tema', 'light'); } catch (e) { } });
        await contexto.addInitScript(instalarContraste);
        const page = await contexto.newPage();
        await page.clock.setFixedTime(new Date(HOJE + 'T17:40:00-03:00'));
        page.on('pageerror', e => problemas.push(`[${nome}] erro de JS: ${e.message}`));
        await page.goto(url, { waitUntil: 'load' });
        await page.waitForFunction(() => typeof modoServidor !== 'undefined' && modoServidor && !document.getElementById('carregandoDados'), null, { timeout: 30000 });
        await page.waitForTimeout(600);
        return { contexto, page };
    };
    try {
        await esperarPorta(url);
        browser = await chromium.launch(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH } : exe ? { executablePath: exe } : {});

        // ── Computador ──
        {
            const { contexto, page } = await abrir({ viewport: { width: 1366, height: 768 } }, 'computador');
            (await page.evaluate(verificarComputador)).forEach(p => problemas.push(`[computador] ${p}`));
            for (const aba of ['overview', 'opportunities', 'products']) {
                await page.evaluate(a => showTab(a), aba);
                await page.waitForTimeout(500);
                const jargao = await page.evaluate(jargaoNaTela);
                if (jargao.length) problemas.push(`[computador] jargão na tela "${aba}": ${jargao.join(', ')}`);
                if (aba === 'overview' && !/Follow-ups/.test(await page.evaluate(() => document.getElementById('content-overview').innerText))) problemas.push('[computador] "Follow-ups" saiu da Visão Geral (o dono quis manter)');
            }
            await page.evaluate(() => showTab('overview'));
            await page.waitForTimeout(300);

            // 3. Exportar avisa o servidor antes de baixar
            const exportar = async (aba, botao, tela, contar) => {
                await page.evaluate(a => showTab(a), aba);
                await page.waitForTimeout(400);
                const esperado = await page.evaluate(contar);
                const pedido = page.waitForRequest(r => r.url().endsWith('/api/registro/exportou') && r.method() === 'POST', { timeout: 5000 }).catch(() => null);
                const baixou = page.waitForEvent('download', { timeout: 5000 }).catch(() => null);
                await page.evaluate(b => document.getElementById(b).click(), botao);
                const [req, arquivo] = await Promise.all([pedido, baixou]);
                if (!req) { problemas.push(`[computador] exportar em "${aba}" não avisou o servidor (POST /api/registro/exportou)`); return; }
                const corpo = req.postDataJSON();
                if (corpo.tela !== tela || corpo.linhas !== esperado || corpo.formato !== 'csv') problemas.push(`[computador] exportar em "${aba}" avisou ${JSON.stringify(corpo)}; esperado tela ${tela}, ${esperado} linhas, csv`);
                const resposta = await req.response();
                if (!resposta || resposta.status() !== 200) problemas.push(`[computador] o servidor recusou o aviso de exportação de "${aba}" (${resposta && resposta.status()})`);
                if (!arquivo) problemas.push(`[computador] exportar em "${aba}" avisou o servidor mas não baixou o arquivo`);
            };
            await exportar('opportunities', 'btnExportFila', 'fila', () => ordemDaFila(filtrarOportunidades(filaDaTela())).length);
            await exportar('leads', 'btnExportCSV', 'analise', () => filteredLeads.length);

            // Sem o registro, nada sai: o servidor falha e o arquivo não é baixado
            await page.route('**/api/registro/exportou', r => r.fulfill({ status: 500, contentType: 'application/json', body: '{"erro":"falha de teste"}' }));
            await page.evaluate(() => showTab('opportunities'));
            await page.waitForTimeout(300);
            const baixouSemRegistro = page.waitForEvent('download', { timeout: 2500 }).then(() => true, () => false);
            await page.evaluate(() => document.getElementById('btnExportFila').click());
            if (await baixouSemRegistro) problemas.push('[computador] a fila foi baixada mesmo sem o servidor registrar a exportação');
            const aviso = await page.evaluate(() => [...document.querySelectorAll('.toast .toast-texto')].map(t => t.textContent).join(' | '));
            if (!/export/i.test(aviso)) problemas.push(`[computador] exportação recusada sem aviso na tela ("${aviso}")`);
            await contexto.close();
        }

        // ── Celular ──
        for (const largura of [390, 320]) {
            const nome = `celular ${largura}`;
            const { contexto, page } = await abrir({ viewport: { width: largura, height: 844 }, isMobile: true, hasTouch: true }, nome);
            const achados = await page.evaluate(async () => {
                const problemas = [];
                const espera = ms => new Promise(r => setTimeout(r, ms));
                const lateral = onde => { if (document.documentElement.scrollWidth > innerWidth + 1) problemas.push(`${onde}: rolagem lateral (${document.documentElement.scrollWidth} > ${innerWidth})`); };
                const visivel = el => !!el && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden';

                // Sub-itens do menu e campos: valem pelo estilo, com o elemento à vista ou não
                const sub = document.querySelector('.nav-sub-item');
                if (!sub) problemas.push('menu sem sub-itens (.nav-sub-item)');
                else if (parseFloat(getComputedStyle(sub).minHeight) < 44) problemas.push(`sub-item do menu com ${getComputedStyle(sub).minHeight} de altura mínima no toque`);
                const mes = document.getElementById('confMes');
                if (mes && parseFloat(getComputedStyle(mes).fontSize) < 16) problemas.push(`#confMes com ${getComputedStyle(mes).fontSize} (o iPhone dá zoom abaixo de 16 px)`);

                // Barra de baixo: rótulo das abas que não estão abertas
                const aba = document.querySelector('.tabbar-item:not(.active)');
                if (!visivel(aba)) problemas.push('barra de baixo sem aba inativa à vista');
                else if (window.__contraste(aba) < 4.5) problemas.push(`rótulo da barra de baixo com contraste ${window.__contraste(aba).toFixed(2)}:1`);

                // Atender: setas e fechar com 44 px; WhatsApp legível; observação sem zoom
                document.getElementById('tab-opportunities').click();
                await espera(300);
                document.querySelector('[data-pill-grupo="todas"]')?.click();
                await espera(300);
                document.getElementById('btnAtenderFila').click();
                await espera(900);
                document.querySelector('#atender .dica-gesto [data-dica-ok]')?.click();
                await espera(200);
                for (const id of ['atAnterior', 'atProximo', 'atFechar']) {
                    const r = document.getElementById(id).getBoundingClientRect();
                    if (r.width < 43.5 || r.height < 43.5) problemas.push(`#${id} com ${Math.round(r.width)}×${Math.round(r.height)} px (mínimo de 44 no toque)`);
                }
                lateral('Atender');
                const zap = [...document.querySelectorAll('#atender .at-acoes .btn-whatsapp')].find(visivel);
                if (zap && window.__contraste(zap) < 4.5) problemas.push(`WhatsApp do Atender com contraste ${window.__contraste(zap).toFixed(2)}:1`);
                const obs = document.getElementById('atObs');
                if (!obs) problemas.push('Atender sem o campo de observação');
                else if (parseFloat(getComputedStyle(obs).fontSize) < 16) problemas.push(`#atObs com ${getComputedStyle(obs).fontSize} (o iPhone dá zoom abaixo de 16 px)`);
                document.getElementById('atFechar').click();
                await espera(400);

                // Ficha: WhatsApp legível
                const comZap = D.conversas.find(c => c.whatsapp);
                if (!comZap) problemas.push('base sem cliente com WhatsApp para a ficha');
                else {
                    openLeadModal(comZap.id);
                    await espera(700);
                    const link = document.getElementById('mLinkWhatsapp');
                    if (!visivel(link)) problemas.push('ficha sem o botão de WhatsApp à vista');
                    else if (window.__contraste(link) < 4.5) problemas.push(`WhatsApp da ficha com contraste ${window.__contraste(link).toFixed(2)}:1`);
                    lateral('ficha');
                }
                return problemas;
            });
            achados.forEach(p => problemas.push(`[${nome}] ${p}`));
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
    console.log('Consertos ok: sem "Principal", barra do estoque, exportação registrada, réguas de 15 min, toque de 44 px, campos de 16 px e contraste no celular');
})();
