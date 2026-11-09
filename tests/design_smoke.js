// tests/design_smoke.js — confere no Chromium o que o design system promete e só aparece com a página desenhada
// (spec 019, frente B). Abre o SANDBOX da base sintética em 1440, 768 e 375 px, claro e escuro, passa por todas as
// abas e falha se:
//   - algum texto desenhado tem fonte menor que 12 px (fora o texto de SVG, que escala com o viewBox, e o 0 px que
//     esconde a contagem no menu recolhido);
//   - algum elemento anima com curva fora dos tokens (--ease-out, --ease-in-out, --ease-drawer, --ease) ou com quique;
//   - a página rola para o lado;
//   - números de tabela e selos não têm largura fixa (tabular-nums);
//   - com movimento reduzido, algo ainda anima transform ou "all", ou nada mais troca cor/opacidade com transição.
//
//   node tests/design_smoke.js <base>      (o teste em Python copia sandbox_painel/ para dentro da base)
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

const CURVAS = new Set(['ease', 'linear', 'cubic-bezier(0.25, 0.1, 0.25, 1)', 'cubic-bezier(0.23, 1, 0.32, 1)', 'cubic-bezier(0.77, 0, 0.175, 1)', 'cubic-bezier(0.32, 0.72, 0, 1)']);
const ABAS = ['overview', 'opportunities', 'stock', 'sellers', 'products', 'bottlenecks', 'leads'];

function verificar({ abas, curvas }) {
    const problemas = [];
    const nome = e => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (e.classList.length ? '.' + [...e.classList].slice(0, 2).join('.') : '');
    return (async () => {
        for (const aba of abas) {
            document.getElementById('tab-' + aba).click();
            await new Promise(r => setTimeout(r, 400));
            for (const el of document.querySelectorAll('body *')) {
                if (!el.getClientRects().length || el.closest('svg')) continue;
                const cs = getComputedStyle(el);
                const temTexto = [...el.childNodes].some(n => n.nodeType === 3 && n.nodeValue.trim());
                const px = parseFloat(cs.fontSize);
                if (temTexto && px > 0 && px < 12 && cs.visibility !== 'hidden') problemas.push(`${aba}: fonte de ${px}px em ${nome(el)}`);
                for (const c of cs.transitionTimingFunction.split(/,(?![^(]*\))/).concat(cs.animationName !== 'none' && !/infinite/.test(cs.animationIterationCount) ? cs.animationTimingFunction.split(/,(?![^(]*\))/) : [])) {
                    const t = c.trim();
                    if (!curvas.includes(t) && !/^steps/.test(t)) problemas.push(`${aba}: curva solta ${t} em ${nome(el)}`);
                }
            }
            for (const td of document.querySelectorAll('td')) {
                if (td.getClientRects().length && !/tabular-nums/.test(getComputedStyle(td).fontVariantNumeric)) { problemas.push(`${aba}: célula sem tabular-nums em ${nome(td)}`); break; }
            }
            if (document.documentElement.scrollWidth > innerWidth + 1) problemas.push(`${aba}: rolagem lateral (${document.documentElement.scrollWidth} > ${innerWidth})`);
        }
        return [...new Set(problemas)].slice(0, 30);
    })();
}

function verificarReduzido() {
    const problemas = [];
    let suaves = 0;
    for (const el of document.querySelectorAll('body *')) {
        const cs = getComputedStyle(el);
        const props = cs.transitionProperty.split(',').map(s => s.trim());
        const durs = cs.transitionDuration.split(',').map(s => parseFloat(s) * (s.trim().endsWith('ms') ? 1 : 1000));
        props.forEach((p, i) => {
            const d = durs[i % durs.length];
            if (d > 1 && (p === 'transform' || p === 'all' || p === 'translate' || p === 'scale')) problemas.push(`movimento reduzido: ${p} anima em ${el.tagName.toLowerCase()}.${el.className}`);
            if (d >= 100 && (p === 'opacity' || p === 'color' || p === 'background-color')) suaves++;
        });
    }
    if (!suaves) problemas.push('movimento reduzido: nada troca cor ou opacidade com transição (zerou tudo)');
    return [...new Set(problemas)].slice(0, 10);
}

(async () => {
    const base = path.resolve(process.argv[2] || '.');
    const porta = await sortearPorta(() => 9200 + Math.floor(Math.random() * 90));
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
            ['1440', { viewport: { width: 1440, height: 900 } }],
            ['768', { viewport: { width: 768, height: 1024 } }],
            ['375', { viewport: { width: 375, height: 812 }, isMobile: true, hasTouch: true }],
        ];
        for (const [nomeTela, opcoes] of telas) for (const tema of ['dark', 'light']) {
            const contexto = await browser.newContext({ ...opcoes, colorScheme: tema, timezoneId: 'America/Sao_Paulo', locale: 'pt-BR' });
            await contexto.addInitScript(t => { try { localStorage.setItem('mrmotos.tema', t); } catch (e) { } }, tema);
            const page = await contexto.newPage();
            await page.clock.setFixedTime(new Date('2026-09-22T17:40:00-03:00'));
            page.on('pageerror', e => problemas.push(`[${nomeTela} ${tema}] erro de JS: ${e.message}`));
            await page.goto(url, { waitUntil: 'load' });
            await page.waitForFunction(() => typeof modoServidor !== 'undefined' && !document.getElementById('carregandoDados'), null, { timeout: 30000 });
            await page.waitForTimeout(800);
            const achados = await page.evaluate(verificar, { abas: ABAS, curvas: [...CURVAS] });
            achados.forEach(p => problemas.push(`[${nomeTela} ${tema}] ${p}`));
            await contexto.close();
        }
        // movimento reduzido: cor e opacidade continuam, deslocamento não
        const contexto = await browser.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce' });
        const page = await contexto.newPage();
        await page.goto(url, { waitUntil: 'load' });
        await page.waitForFunction(() => typeof modoServidor !== 'undefined' && !document.getElementById('carregandoDados'), null, { timeout: 30000 });
        (await page.evaluate(verificarReduzido)).forEach(p => problemas.push(p));
        await contexto.close();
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
    console.log('Design system ok: fonte mínima, curvas dos tokens, números alinhados, sem rolagem lateral e movimento reduzido suave');
})();
