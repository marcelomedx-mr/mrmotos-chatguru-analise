// Ferramentas do topo: tema, filtros no celular, atalhos da fila (J/K/Enter/R) e a busca (Ctrl+K ou /).
// Parte do painel que saiu do app.js (spec 019, frente H), sem mudar nada: script clássico no mesmo escopo global,
// carregado depois do app.js (ordem no index.html). Usa a base do app.js; as telas são desenhadas depois do DOMContentLoaded.

// ═══════════════════════════════════════════════
// FERRAMENTAS: TEMA, FILTROS NO CELULAR, BUSCA E MODO ATENDIMENTO
// ═══════════════════════════════════════════════

function initFerramentas() {
    document.getElementById('btnTema').addEventListener('click', alternarTema);
    atualizarBotaoTema();
    const gf = document.getElementById('globalFilters');
    document.getElementById('gfToggle').addEventListener('click', e => {
        const aberto = gf.classList.toggle('aberto');
        e.currentTarget.setAttribute('aria-expanded', String(aberto));
    });
    document.getElementById('btnBusca').addEventListener('click', abrirBusca);
    document.addEventListener('click', e => {
        const b = e.target.closest('[data-vazio]');
        if (b && ACOES_VAZIO[b.dataset.vazio]) { e.stopPropagation(); ACOES_VAZIO[b.dataset.vazio](b); }
    });
    const busca = document.getElementById('busca');
    busca.addEventListener('click', e => {
        if (e.target === busca) return fecharBusca();
        const li = e.target.closest('li[data-i]');
        if (li) abrirResultadoBusca(+li.dataset.i);
    });
    const input = document.getElementById('buscaInput');
    input.addEventListener('input', renderBusca);
    input.addEventListener('keydown', e => {
        if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
            e.preventDefault();
            buscaSel = Math.max(0, Math.min(buscaLista.length - 1, buscaSel + (e.key === 'ArrowDown' ? 1 : -1)));
            marcarBusca();
        } else if (e.key === 'Enter' && buscaLista.length) {
            // Sem isso o Enter "cai" no botão × da ficha (que recebe o foco ao abrir) e fecha na hora
            e.preventDefault();
            abrirResultadoBusca(buscaSel);
        }
    });
    document.getElementById('btnAtender').addEventListener('click', abrirAtender);
    ['mouseenter', 'focus'].forEach(ev => document.getElementById('btnAtender').addEventListener(ev, () => dicaDoAtender()));
    document.getElementById('btnAtenderFila').addEventListener('click', abrirAtender);
    document.getElementById('atFechar').addEventListener('click', fecharAtender);
    document.getElementById('atAnterior').addEventListener('click', () => atMover(-1));
    document.getElementById('atProximo').addEventListener('click', () => atMover(1));
    document.getElementById('atIrRegistro').addEventListener('click', () => {
        const alvo = document.querySelector('#atCorpo .at-registro');
        if (alvo && atEmPassos()) return irPassoAtender(atPasso + 1);   // celular: próximo passo
        if (alvo) alvo.scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
    });
    document.getElementById('atCorpo').addEventListener('click', onAtenderClick);
    document.getElementById('atCorpo').addEventListener('input', e => {
        if (e.target.id === 'atObs') guardarRascunhoAtender();
    });
    document.getElementById('atCorpo').addEventListener('change', e => {
        if (e.target.id === 'atData' && e.target.value && atResultado) atRegistrar(atResultado, e.target.value);
    });
}

// ── Tema ──
function alternarTema() {
    const novo = document.documentElement.dataset.theme === 'light' ? 'dark' : 'light';
    document.documentElement.dataset.theme = novo;
    try { localStorage.setItem('mrmotos.tema', novo); } catch (e) {}
    atualizarBotaoTema();
    aplicarTemaGraficos();
    ABAS_DADOS.forEach(t => dirtyTabs.add(t));
    renderTab(currentTab);
}

function atualizarBotaoTema() {
    const claro = document.documentElement.dataset.theme === 'light';
    const b = document.getElementById('btnTema');
    b.innerHTML = ic(claro ? 'moon' : 'sun');
    b.title = claro ? 'Usar tema escuro' : 'Usar tema claro';
}

// ── Atalhos da fila (spec 019 C): J e K andam pelos clientes da lista, Enter abre a ficha, R registra o que aconteceu.
// Sem animação (troca instantânea, ação de teclado frequente) e com a dica na barra da fila; na tela de toque a dica
// some (não há teclado). O cursor segue o cliente (pelo id) quando a lista é redesenhada.
let filaCursorId = null;
function linhasDaFila() {
    const corpo = document.getElementById('oppBody');
    return corpo && corpo.getClientRects().length ? [...corpo.querySelectorAll('tr[data-ficha]')] : [];
}
function marcarCursorFila(rolar = true) {
    const linhas = linhasDaFila();
    linhas.forEach(tr => {
        const atual = tr.dataset.ficha === filaCursorId;
        tr.classList.toggle('fila-atual', atual);
        if (atual) tr.setAttribute('aria-current', 'true'); else tr.removeAttribute('aria-current');
        if (atual && rolar) tr.scrollIntoView({ block: 'nearest' });
    });
}
function filaTecla(e) {
    const k = (e.key || '').toLowerCase();
    if (!['j', 'k', 'enter', 'r'].includes(k) || e.shiftKey) return false;
    if (k === 'enter' && e.target !== document.body && !e.target.matches?.('tr[data-ficha]')) return false;
    const linhas = linhasDaFila();
    if (!linhas.length) return false;
    let i = linhas.findIndex(tr => tr.dataset.ficha === filaCursorId);
    if (k === 'j' || k === 'k') {
        i = i < 0 ? 0 : Math.max(0, Math.min(linhas.length - 1, i + (k === 'j' ? 1 : -1)));
        filaCursorId = linhas[i].dataset.ficha;
        marcarCursorFila();
        e.preventDefault();
        return true;
    }
    if (i < 0) return false;
    e.preventDefault();
    if (k === 'enter') linhas[i].click();
    else abrirRetomada(linhas[i].dataset.ficha);
    return true;
}

// ── Busca (Ctrl+K ou /): qualquer cliente por nome, telefone ou moto, de qualquer aba ──
let buscaLista = [], buscaSel = 0;

function buscaAberta() {
    return !document.getElementById('busca').hidden;
}

function abrirBusca() {
    document.getElementById('busca').hidden = false;
    const input = document.getElementById('buscaInput');
    input.value = '';
    renderBusca();
    abrirDialogo('busca', 'buscaInput');
}

function fecharBusca() {
    document.getElementById('busca').hidden = true;
    fecharDialogo('busca');
}

// Comandos do Ctrl+K (spec 019 C): telas, período, Atender e tema, ao lado da busca de clientes. Sem animação (ação de
// teclado frequente). As telas saem do menu (só as que a pessoa vê), com o mesmo nome e ícone
const textoSemAcento = t => String(t || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
function comandosDaBusca() {
    const ICONE_TELA = { overview: 'home', opportunities: 'flame', leads: 'search', bottlenecks: 'pie', stock: 'package',
        products: 'moto', sellers: 'users', history: 'file-text', saude: 'shield' };
    const telas = [...document.querySelectorAll('.nav-tab')].filter(t => !t.hidden).map(t => ({
        rotulo: `Ir para ${nomeDaTela(t)}`, icone: ICONE_TELA[t.dataset.tab] || 'chevron-right',
        palavras: `tela aba abrir ${t.dataset.tab}`, fazer: () => showTab(t.dataset.tab),
    }));
    const periodo = (rotulo, dias, palavras) => ({ rotulo, icone: 'calendar', palavras: `periodo filtro data ${palavras}`,
        fazer: () => document.querySelector(`.gf-preset[data-dias="${dias}"]`)?.click() });
    const claro = document.documentElement.dataset.theme === 'light';
    return [
        { rotulo: 'Atender a fila', icone: 'play', palavras: 'atender fila proximo cliente modo atendimento', fazer: abrirAtender },
        ...telas,
        periodo('Hoje', 'hoje', 'dia hoje'),
        periodo('Últimos 7 dias', '7', 'semana 7'),
        periodo('Este mês', 'mes', 'mes mensal'),
        periodo('Tudo (sem período)', '', 'tudo todos limpar'),
        { rotulo: claro ? 'Tema escuro' : 'Tema claro', icone: claro ? 'moon' : 'sun', palavras: 'tema cor escuro claro noite dia', fazer: alternarTema },
        { rotulo: 'Atualizações e pendências', icone: 'refresh', palavras: 'atualizacao sistema dados pendencias', fazer: () => document.getElementById('btnOperacao').click() },
    ];
}

function renderBusca() {
    const q = document.getElementById('buscaInput').value.toLowerCase().trim();
    const digitos = q.replace(/\D/g, '');
    const qs = textoSemAcento(q);
    // Cada palavra digitada tem de começar uma palavra do comando ("tema" não acha "sistemas"); o rótulo pesa mais
    const palavrasDe = t => textoSemAcento(t).split(/[^a-z0-9]+/).filter(Boolean);
    const casa = (t, partes) => partes.every(p => palavrasDe(t).some(w => w.startsWith(p)));
    const partes = palavrasDe(qs);
    const comandos = comandosDaBusca().map((cmd, i) => ({ cmd, i, nota: !partes.length ? 0 : casa(cmd.rotulo, partes) ? 1 : casa(`${cmd.rotulo} ${cmd.palavras}`, partes) ? 2 : 0 }))
        .filter(x => !partes.length || x.nota).sort((a, b) => (a.nota - b.nota) || (a.i - b.i))
        .slice(0, q ? 5 : 20).map(x => ({ tipo: 'comando', ...x.cmd }));
    const clientes = !q ? [] : D.conversas.filter(c => `${c.nome} ${c.marca} ${c.modelo} ${c.cidade_lead || ''}`.toLowerCase().includes(q)
            || telefoneCasa(c.whatsapp || '', digitos))
        .sort((a, b) => (b.ultima_msg_iso || '').localeCompare(a.ultima_msg_iso || '')).slice(0, 12).map(c => ({ tipo: 'cliente', c }));
    // Com texto, o cliente vem antes (é o que se busca mais); sem texto, só os comandos
    buscaLista = [...clientes, ...comandos];
    buscaSel = 0;
    const item = (x, i) => {
        if (x.tipo === 'comando') return `<li role="option" data-i="${i}" class="busca-comando">${ic(x.icone)}<span class="busca-nome">${esc(x.rotulo)}</span></li>`;
        const c = x.c;
        const moto = [c.marca, c.modelo, c.ano].filter(v => v && v !== 'N/I').join(' ') || 'moto não identificada';
        return `<li role="option" data-i="${i}">
            <span class="busca-nome">${esc(c.nome)}</span>
            <span class="badge badge-funnel-${esc(c.funil)}">${esc(FUNNEL_LABELS[c.funil] || c.funil)}</span>
            <span class="busca-sub">${esc(moto)} • ${esc(c.telefone)} • ${esc(shortName(c.vendedor_principal))} • última ${esc(timeAgo(c.ultima_msg_iso))}</span>
        </li>`;
    };
    const grupo = (titulo, de, ate) => de < ate ? `<li class="busca-grupo" role="presentation">${titulo}</li>` + buscaLista.slice(de, ate).map((x, j) => item(x, de + j)).join('') : '';
    document.getElementById('buscaResultados').innerHTML = grupo('Clientes', 0, clientes.length)
        + grupo('Comandos', clientes.length, buscaLista.length)
        || (q ? '<li class="busca-vazio">Nenhum cliente nem comando com esse texto. Tente o nome, o telefone ou a moto.</li>' : '');
    marcarBusca();
}

function marcarBusca() {
    document.querySelectorAll('#buscaResultados li[data-i]').forEach(li => {
        const sel = +li.dataset.i === buscaSel;
        li.classList.toggle('sel', sel);
        li.setAttribute('aria-selected', String(sel));
        if (sel) li.scrollIntoView({ block: 'nearest' });
    });
}

function abrirResultadoBusca(i) {
    const x = buscaLista[i];
    if (!x) return;
    fecharBusca();
    if (x.tipo === 'comando') return x.fazer();
    openLeadModal(x.c.id);
}
