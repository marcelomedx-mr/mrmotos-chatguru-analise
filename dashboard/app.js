/* ═══════════════════════════════════════════════
   MR Motos Dashboard — Application Logic
   Tudo é calculado aqui a partir de DASHBOARD_DATA.conversas,
   respeitando os filtros globais (período, vendedor, canal, negócio).
   ═══════════════════════════════════════════════ */

// ── GLOBALS ──────────────────────────────────────
const D = DASHBOARD_DATA;
const PAGE_SIZE = 50;
const OPP_PAGE_SIZE = 30;

// Link de uma conversa no ChatGuru. {id} é trocado pelo Chat_ID.
// Pode ser definido pelo botão "⚙️ Link ChatGuru" (fica salvo no navegador) ou fixado aqui.
const CHATGURU_URL_TEMPLATE_PADRAO = 'https://s20.chatguru.app/chats#{id}';
const CHATGURU_STORAGE_KEY = 'mrmotos.chatguruUrlTemplate';
const FILTROS_STORAGE_KEY = 'mrmotos.filtrosGlobais';
const RETOMADOS_STORAGE_KEY = 'mrmotos.retomados';
const ABA_STORAGE_KEY = 'mrmotos.abaAtual';

// Horário comercial usado para separar "dentro" e "fora" do horário (dia_semana: 0 = segunda)
const HORARIO_COMERCIAL = { semana: [8, 18], sabado: [8, 12] };

// "Hoje" é a data da última mensagem exportada, não a data de quem abre o painel
const REF = new Date(D.meta.data_referencia_iso || Date.now());

let filteredLeads = [];
let currentPage = 1;
let sortField = 'primeira_msg_iso';
let sortDir = 'desc';
let drill = null;            // filtro vindo de clique em gráfico: { label, fn }
let oppPage = 1;
let currentTab = 'overview';
const dirtyTabs = new Set();
const charts = {};

// ── CHART DEFAULTS ───────────────────────────────
Chart.defaults.color = '#94a3b8';
Chart.defaults.font.family = "'Inter', sans-serif";
Chart.defaults.font.size = 12;
Chart.defaults.plugins.legend.labels.padding = 16;
Chart.defaults.plugins.legend.labels.usePointStyle = true;
Chart.defaults.plugins.legend.labels.pointStyleWidth = 12;
Chart.defaults.plugins.tooltip.backgroundColor = '#1e293b';
Chart.defaults.plugins.tooltip.borderColor = '#334155';
Chart.defaults.plugins.tooltip.borderWidth = 1;
Chart.defaults.plugins.tooltip.cornerRadius = 8;
Chart.defaults.plugins.tooltip.padding = 10;
Chart.defaults.plugins.tooltip.titleFont = { weight: 'bold' };
Chart.defaults.elements.arc.borderWidth = 2;
Chart.defaults.elements.arc.borderColor = '#0a0e17';
// Só a cor: substituir o objeto grid apaga lineWidth, e o Chart.js usa a espessura da grade
// para posicionar a base das barras (sem ela a base vira NaN e as barras não aparecem)
Chart.defaults.scale.grid.color = 'rgba(148,163,184,0.08)';
Chart.defaults.maintainAspectRatio = false;

const PALETTE = [
    '#6366f1', '#10b981', '#f59e0b', '#ef4444', '#06b6d4',
    '#a855f7', '#ec4899', '#f97316', '#14b8a6', '#8b5cf6',
    '#3b82f6', '#84cc16',
];

const FUNNEL_COLORS = {
    sem_atendimento: '#6b7280',
    primeiro_contato: '#3b82f6',
    sondagem: '#6366f1',
    simulacao: '#a855f7',
    proposta: '#f59e0b',
    negociacao: '#f97316',
    fechamento: '#10b981',
};

const FUNNEL_LABELS = {
    sem_atendimento: 'Sem Atendimento',
    primeiro_contato: 'Primeiro Contato',
    sondagem: 'Sondagem',
    simulacao: 'Simulação',
    proposta: 'Proposta',
    negociacao: 'Negociação',
    fechamento: 'Fechamento',
};

const FUNNEL_ORDER = ['sem_atendimento', 'primeiro_contato', 'sondagem', 'simulacao', 'proposta', 'negociacao', 'fechamento'];
const STAGE_IDX = Object.fromEntries(FUNNEL_ORDER.map((s, i) => [s, i]));

const PRIORITY_LABELS = { alta: 'Alta', media: 'Média', baixa: 'Baixa', nenhuma: 'Nenhuma' };
const PRIORITY_WEIGHT = { alta: 0, media: 1, baixa: 2, nenhuma: 3 };

const TIPO_NEGOCIO_LABELS = {
    compra: 'Quer comprar',
    venda_para_loja: 'Quer vender para a loja',
    consignacao: 'Consignação',
    troca: 'Troca',
    outro: 'Outro',
};

const BOTTLENECK_LABELS = {
    SEM_RESPOSTA_LEAD: 'Lead Parou de Responder',
    SEM_ESTOQUE: 'Sem Estoque',
    VEND_NAO_SEGUIU: 'Vendedor Não Seguiu',
    FRETE_DISTANCIA: 'Frete/Distância',
    NAO_IDENTIFICADO: 'Não Identificado',
    FIN_REPROVADO: 'Financ. Reprovado',
    VENDA_FECHADA: 'Venda Fechada',
    SEM_RESPOSTA_VEND: 'Sem Resposta Vendedor',
    APENAS_CONSULTA: 'Apenas Consulta',
    SEM_ENTRADA: 'Sem Entrada',
    COND_PAGTO: 'Condições Pagto',
    PRECO_ALTO: 'Preço Alto',
    CONSORCIO: 'Consórcio',
    SEM_INTERESSE: 'Sem Interesse',
    AVALIACAO_TROCA: 'Avaliação da Troca',
    COMPROU_OUTRO_LUGAR: 'Comprou em Outro Lugar',
};

// Agrupamento dos motivos para o gráfico "demanda × resultado"
const DESFECHOS = [
    { key: 'vendido', label: 'Vendido', color: '#10b981' },
    { key: 'aberto', label: 'Em aberto (prioridade alta/média)', color: '#6366f1' },
    { key: 'estoque', label: 'Perdido: sem estoque', color: '#ef4444' },
    { key: 'dinheiro', label: 'Perdido: preço/crédito/pagamento', color: '#f59e0b' },
    { key: 'silencio', label: 'Parou (cliente ou vendedor sumiu)', color: '#64748b' },
    { key: 'outros', label: 'Outros motivos', color: '#a855f7' },
];
const MOTIVOS_DINHEIRO = new Set(['PRECO_ALTO', 'FIN_REPROVADO', 'SEM_ENTRADA', 'COND_PAGTO', 'CONSORCIO', 'AVALIACAO_TROCA']);
const MOTIVOS_SILENCIO = new Set(['SEM_RESPOSTA_LEAD', 'VEND_NAO_SEGUIU', 'SEM_RESPOSTA_VEND']);

const DIAS_SEMANA = ['Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb', 'Dom'];


// ═══════════════════════════════════════════════
// PREPARO DOS DADOS
// ═══════════════════════════════════════════════

// "MT-07", "MT 07" e "mt07" viram a mesma chave
function modeloKey(m) {
    if (!m || m === 'N/I') return '';
    return m.toUpperCase().replace(/[^A-Z0-9]/g, '');
}

const MODELOS = {};  // chave → { nome, marca } mais frequentes

(function prepararConversas() {
    const nomes = {};
    D.conversas.forEach(c => {
        c._mk = modeloKey(c.modelo);
        c._dia = (c.primeira_msg_iso || '').slice(0, 10);
        c._semana = inicioSemana(c._dia);
        c._diasParado = c.ultima_msg_iso ? Math.floor((REF - new Date(c.ultima_msg_iso)) / 86400000) : null;
        c._venda = c.funil === 'fechamento' && (!c.tipo_negocio || c.tipo_negocio === 'compra' || c.tipo_negocio === 'troca');
        c._proposta = STAGE_IDX[c.funil] >= STAGE_IDX.proposta;
        c._fora = foraDoHorario(c);
        // Só conversas com resposta humana: mensagem automática sai com o nome do vendedor e a IA dá nota 0
        c._respondeu = c.tempo_1a_resposta != null;
        c._nota = c._respondeu ? (c.score_cordialidade + c.score_proatividade + c.score_clareza) / 3 : null;
        c._desfecho = desfecho(c);
        if (c._mk) {
            nomes[c._mk] = nomes[c._mk] || { nome: {}, marca: {} };
            nomes[c._mk].nome[c.modelo] = (nomes[c._mk].nome[c.modelo] || 0) + 1;
            if (c.marca && c.marca !== 'N/I') nomes[c._mk].marca[c.marca] = (nomes[c._mk].marca[c.marca] || 0) + 1;
        }
    });
    const maisFrequente = obj => Object.entries(obj).sort((a, b) => b[1] - a[1])[0]?.[0] || '';
    Object.entries(nomes).forEach(([k, v]) => { MODELOS[k] = { nome: maisFrequente(v.nome), marca: maisFrequente(v.marca) }; });
})();

// ═══════════════════════════════════════════════
// ESTOQUE DO SITE × LEADS
// ═══════════════════════════════════════════════

// Uma moto do estoque "casa" com um lead quando o modelo que o lead pediu aparece no nome dela
// (ex.: lead "MT-07" × estoque "YAMAHA MT-07 ABS 2023/2023"), ou o contrário para nomes curtos
// do site (estoque "CB600F" × lead "CB 600F Hornet"). Marca precisa bater quando conhecida.
const ESTOQUE = (D.estoque && D.estoque.itens) || [];
const MARCAS_SITE = ['HARLEYDAVIDSON', 'ROYALENFIELD', 'HONDA', 'YAMAHA', 'BMW', 'TRIUMPH', 'KAWASAKI', 'SUZUKI', 'DUCATI', 'KTM', 'SHINERAY', 'ZONTES', 'BAJAJ', 'CFMOTO', 'DAFRA', 'HAOJUE'];

(function cruzarEstoque() {
    const norm = t => (t || '').toUpperCase().normalize('NFD').replace(/[^A-Z0-9]/g, '');
    const catPorChave = {};
    D.conversas.forEach(c => {
        if (!c._mk || !c.categoria || c.categoria === 'Não identificada' || c.categoria === 'N/I') return;
        (catPorChave[c._mk] = catPorChave[c._mk] || {})[c.categoria] = (catPorChave[c._mk][c.categoria] || 0) + 1;
    });
    // chaves com letra e 3+ caracteres: "125" ou "160" sozinhos casariam com qualquer moto
    const chaves = Object.keys(MODELOS).filter(k => k.length >= 3 && /[A-Z]/.test(k));
    const porChave = {};
    ESTOQUE.forEach(it => {
        let mod = norm(it.nome.replace(/\b(19|20)\d{2}\s*\/\s*(19|20)\d{2}\b/g, ''));
        const marca = MARCAS_SITE.find(m => mod.startsWith(m));
        if (marca) mod = mod.slice(marca.length);
        const marcaIt = norm(it.marca);
        it._chaves = chaves.filter(k => {
            const casa = mod.includes(k) || (mod.length >= 4 && k.includes(mod));
            const mk = MODELOS[k].marca;
            return casa && (!mk || norm(mk) === marcaIt);
        });
        it._chaves.forEach(k => (porChave[k] = porChave[k] || []).push(it));
        const cats = {};
        it._chaves.forEach(k => Object.entries(catPorChave[k] || {}).forEach(([cat, n]) => { cats[cat] = (cats[cat] || 0) + n; }));
        it._categoria = Object.entries(cats).sort((a, b) => b[1] - a[1])[0]?.[0] || null;
    });
    D.conversas.forEach(c => { c._estoque = (c._mk && porChave[c._mk]) || []; });
})();

// Sem a moto pedida no estoque: até 3 da mesma categoria, preferindo a mesma marca e ano próximo do desejado
function alternativasEstoque(c) {
    if (c._estoque.length || !c.categoria || c.categoria === 'Não identificada') return [];
    const ano = parseInt(String(c.ano).match(/(19|20)\d{2}/)?.[0]) || null;
    return ESTOQUE.filter(it => it._categoria === c.categoria)
        .map(it => ({ it, custo: (it.marca && c.marca && it.marca.toUpperCase() === c.marca.toUpperCase() ? 0 : 5) + (ano && it.ano_modelo ? Math.abs(it.ano_modelo - ano) : 3) }))
        .sort((a, b) => a.custo - b.custo).slice(0, 3).map(x => x.it);
}

const perdeuPorFaltaTemAgora = c => c.gargalo_cod === 'SEM_ESTOQUE' && c._estoque.length > 0 && !c._venda;

function tagEstoque(c) {
    if (!c._estoque.length) return '';
    const lista = c._estoque.slice(0, 3).map(it => `${it.nome} — ${it.preco_texto}`).join('\n');
    return `<span class="estoque-tag" title="${esc('No estoque agora:\n' + lista)}">🏍️ em estoque${c._estoque.length > 1 ? ` (${c._estoque.length})` : ''}</span>`;
}

function nomeModelo(k, comMarca = true) {
    const m = MODELOS[k];
    if (!m) return k;
    return comMarca && m.marca && !m.nome.toUpperCase().includes(m.marca.toUpperCase()) ? `${m.marca} ${m.nome}` : m.nome;
}

function foraDoHorario(c) {
    if (c.hora_contato == null || c.dia_semana == null) return null;
    const h = c.hora_contato;
    if (c.dia_semana <= 4) return h < HORARIO_COMERCIAL.semana[0] || h >= HORARIO_COMERCIAL.semana[1];
    if (c.dia_semana === 5) return h < HORARIO_COMERCIAL.sabado[0] || h >= HORARIO_COMERCIAL.sabado[1];
    return true;
}

function desfecho(c) {
    if (c._venda) return 'vendido';
    if (c.funil !== 'fechamento' && (c.prioridade === 'alta' || c.prioridade === 'media') && c._diasParado != null && c._diasParado <= 30) return 'aberto';
    if (c.gargalo_cod === 'SEM_ESTOQUE') return 'estoque';
    if (MOTIVOS_DINHEIRO.has(c.gargalo_cod)) return 'dinheiro';
    if (MOTIVOS_SILENCIO.has(c.gargalo_cod)) return 'silencio';
    return 'outros';
}

function inicioSemana(dia) {
    if (!dia) return '';
    const d = new Date(dia + 'T12:00:00');
    const dow = (d.getDay() + 6) % 7;  // 0 = segunda
    d.setDate(d.getDate() - dow);
    return d.toISOString().slice(0, 10);
}

// Oportunidade "quente": prioridade alta, cliente esperando resposta, últimos 30 dias
function isQuenteAguardando(c) {
    return c.prioridade === 'alta' && c.ultimo_autor === 'lead' && c.funil !== 'fechamento'
        && c._diasParado != null && c._diasParado <= 30;
}


// ═══════════════════════════════════════════════
// FILTROS GLOBAIS
// ═══════════════════════════════════════════════

const G = { de: '', ate: '', dias: '', vendedor: '', canal: '', negocio: '' };

function baseRows(de = G.de, ate = G.ate) {
    return D.conversas.filter(c => {
        if (de && (!c._dia || c._dia < de)) return false;
        if (ate && (!c._dia || c._dia > ate)) return false;
        if (G.vendedor && c.vendedor_principal !== G.vendedor) return false;
        if (G.canal && c.canal !== G.canal) return false;
        if (G.negocio === 'comprador' && !(c.tipo_negocio === 'compra' || c.tipo_negocio === 'troca')) return false;
        if (G.negocio === 'fornecedor' && !(c.tipo_negocio === 'venda_para_loja' || c.tipo_negocio === 'consignacao')) return false;
        if (G.negocio === 'outro' && !(c.tipo_negocio === 'outro' || !c.tipo_negocio)) return false;
        return true;
    });
}

function initGlobalFilters() {
    populateFilter('gfVendedor', getUnique(D.conversas, 'vendedor_principal').map(v => ({ value: v, label: shortName(v) })));
    populateFilter('gfCanal', getUnique(D.conversas, 'canal'));

    const dias = D.conversas.map(c => c._dia).filter(Boolean).sort();
    ['gfDe', 'gfAte'].forEach(id => {
        const el = document.getElementById(id);
        el.min = dias[0];
        el.max = dias[dias.length - 1];
    });

    try { Object.assign(G, JSON.parse(localStorage.getItem(FILTROS_STORAGE_KEY) || '{}')); } catch (e) {}
    if (G.dias) aplicarPreset(G.dias, false);
    syncGlobalInputs();

    document.querySelectorAll('.gf-preset').forEach(b => b.addEventListener('click', () => {
        aplicarPreset(b.dataset.dias, true);
    }));
    document.getElementById('gfDe').addEventListener('change', e => { G.de = e.target.value; G.dias = ''; onGlobalChange(); });
    document.getElementById('gfAte').addEventListener('change', e => { G.ate = e.target.value; G.dias = ''; onGlobalChange(); });
    document.getElementById('gfVendedor').addEventListener('change', e => { G.vendedor = e.target.value; onGlobalChange(); });
    document.getElementById('gfCanal').addEventListener('change', e => { G.canal = e.target.value; onGlobalChange(); });
    document.getElementById('gfNegocio').addEventListener('change', e => { G.negocio = e.target.value; onGlobalChange(); });
    document.getElementById('gfLimpar').addEventListener('click', () => {
        Object.assign(G, { de: '', ate: '', dias: '', vendedor: '', canal: '', negocio: '' });
        onGlobalChange();
    });
}

function aplicarPreset(dias, disparar) {
    G.dias = dias || '';
    if (dias) {
        const de = new Date(REF);
        de.setDate(de.getDate() - Number(dias) + 1);
        G.de = de.toISOString().slice(0, 10);
    } else {
        G.de = '';
    }
    G.ate = '';
    if (disparar) onGlobalChange();
}

function syncGlobalInputs() {
    document.getElementById('gfDe').value = G.de;
    document.getElementById('gfAte').value = G.ate;
    document.getElementById('gfVendedor').value = G.vendedor;
    document.getElementById('gfCanal').value = G.canal;
    document.getElementById('gfNegocio').value = G.negocio;
    document.querySelectorAll('.gf-preset').forEach(b => b.classList.toggle('active', (b.dataset.dias || '') === (G.dias || '') && !(G.dias === '' && (G.de || G.ate))));
}

function onGlobalChange() {
    try { localStorage.setItem(FILTROS_STORAGE_KEY, JSON.stringify(G)); } catch (e) {}
    syncGlobalInputs();
    oppPage = 1;
    ['overview', 'opportunities', 'sellers', 'products', 'bottlenecks', 'leads'].forEach(t => dirtyTabs.add(t));
    renderHeader();
    renderTab(currentTab);
}


// ═══════════════════════════════════════════════
// INICIALIZAÇÃO E ABAS
// ═══════════════════════════════════════════════

document.addEventListener('DOMContentLoaded', () => {
    initGlobalFilters();
    initTabs();
    initOpportunities();
    initProductsControls();
    initLeads();
    initModal();

    const dias = D.conversas.map(c => c._dia).filter(Boolean).sort();
    document.getElementById('headerPeriod').textContent = dias.length ? `${formatDia(dias[0])} a ${formatDia(dias[dias.length - 1])}` : '—';
    document.getElementById('footerDate').textContent = D.meta.processado_em;
    renderFrescor();
    const nIa = D.meta.classificadas_por_ia || 0;
    document.getElementById('footerFonte').textContent = nIa
        ? `${fmt(nIa)} de ${fmt(D.meta.total_conversas)} conversas classificadas por IA (Gemini)`
            + (nIa < D.meta.total_conversas ? ', demais por regras' : '')
        : 'Classificação por regras de palavras-chave';

    ['overview', 'opportunities', 'sellers', 'products', 'bottlenecks', 'leads'].forEach(t => dirtyTabs.add(t));
    renderHeader();
    let aba = 'overview';
    try { aba = localStorage.getItem(ABA_STORAGE_KEY) || 'overview'; } catch (e) {}
    showTab(document.getElementById('tab-' + aba) ? aba : 'overview');
    sincronizarRetomados();
});

// Tudo depende de exportação manual do ChatGuru: mostrar de quando são os dados evita decidir com base velha
function renderFrescor() {
    const el = document.getElementById('headerFreshness');
    if (!D.meta.data_referencia_iso) return;
    const horas = (Date.now() - REF) / 3600000;
    const quando = horas < 1 ? 'há menos de 1 h' : horas < 48 ? `há ${Math.round(horas)} h` : `há ${Math.round(horas / 24)} dias`;
    el.textContent = `Última mensagem nos dados: ${formatDate(D.meta.data_referencia_iso)} (${quando})`
        + (horas > 24 ? ' — exporte do ChatGuru e rode o atualizar.py' : '');
    el.classList.toggle('stale', horas > 24);
}

function initTabs() {
    document.querySelectorAll('.nav-tab').forEach(tab => {
        tab.addEventListener('click', () => showTab(tab.dataset.tab));
    });
}

function showTab(name) {
    currentTab = name;
    document.querySelectorAll('.nav-tab').forEach(t => {
        t.classList.toggle('active', t.dataset.tab === name);
        t.setAttribute('aria-selected', t.dataset.tab === name);
    });
    document.querySelectorAll('.tab-content').forEach(c => c.classList.toggle('active', c.id === 'content-' + name));
    try { localStorage.setItem(ABA_STORAGE_KEY, name); } catch (e) {}
    renderTab(name);
}

// Cada aba só é desenhada quando fica visível (Chart.js não mede canvas escondido)
function renderTab(name) {
    if (!dirtyTabs.has(name)) return;
    dirtyTabs.delete(name);
    const rows = baseRows();
    ({
        overview: renderOverview,
        opportunities: renderOpportunities,
        sellers: renderSellers,
        products: renderProducts,
        bottlenecks: renderBottlenecks,
        leads: () => applyFilters(),
    })[name](rows);
}

function renderHeader() {
    const rows = baseRows();
    const quentes = rows.filter(c => isQuenteAguardando(c) && !isRetomado(c)).length;
    document.getElementById('headerTotalConversas').textContent = fmt(rows.length);
    document.getElementById('headerVendas').textContent = fmt(rows.filter(c => c._venda).length);
    document.getElementById('headerPendentes').textContent = fmt(quentes);
    document.getElementById('tabCountOpp').textContent = quentes ? quentes : '';
}

function mkChart(id, config) {
    if (charts[id]) charts[id].destroy();
    const el = document.getElementById(id);
    if (!el) return null;
    charts[id] = new Chart(el, config);
    return charts[id];
}

// Clique num elemento do gráfico → chama fn(índice do rótulo, índice da série)
function onChartClick(fn) {
    return {
        onClick: (evt, els) => { if (els.length) fn(els[0].index, els[0].datasetIndex); },
        onHover: (evt, els) => { evt.native.target.style.cursor = els.length ? 'pointer' : 'default'; },
    };
}


// ═══════════════════════════════════════════════
// DRILL-DOWN: de qualquer número para as conversas
// ═══════════════════════════════════════════════

function drillTo(label, fn, localFilters = {}) {
    resetLeadFilters();
    Object.entries(localFilters).forEach(([id, v]) => { document.getElementById(id).value = v; });
    drill = fn ? { label, fn } : null;
    dirtyTabs.add('leads');
    showTab('leads');
    window.scrollTo({ top: 0, behavior: 'smooth' });
}

function renderDrillBar() {
    const bar = document.getElementById('drillBar');
    if (!drill) { bar.hidden = true; bar.innerHTML = ''; return; }
    bar.hidden = false;
    bar.innerHTML = `<span>Mostrando: <strong>${esc(drill.label)}</strong></span>
        <button type="button" class="btn-secondary" id="drillClear">✕ Remover este filtro</button>`;
    document.getElementById('drillClear').addEventListener('click', () => { drill = null; applyFilters(); });
}


// ═══════════════════════════════════════════════
// VISÃO GERAL
// ═══════════════════════════════════════════════

function renderOverview(R) {
    const vendas = R.filter(c => c._venda);
    const compradores = R.filter(c => c.tipo_negocio === 'compra' || c.tipo_negocio === 'troca');
    const semAtend = R.filter(c => c.funil === 'sem_atendimento');
    const t1r = R.map(c => c.tempo_1a_resposta).filter(t => t != null && t >= 0);
    const t1rFora = R.filter(c => c._fora === true).map(c => c.tempo_1a_resposta).filter(t => t != null && t >= 0);
    const t1rUtil = R.map(c => c.tempo_1a_resposta_util).filter(t => t != null && t >= 0);
    const quentes = R.filter(c => isQuenteAguardando(c) && !isRetomado(c));
    const nDias = new Set(R.map(c => c._dia).filter(Boolean)).size || 1;

    // Comparação com a janela anterior de mesmo tamanho
    const ant = periodoAnterior();
    const A = ant ? ant.rows : null;
    const taxaProp = rows => rows.length ? rows.filter(c => c._proposta).length / rows.length : null;
    const medT1R = rows => { const t = rows.map(c => c.tempo_1a_resposta).filter(x => x != null && x >= 0); return t.length ? median(t) : null; };

    document.getElementById('kpiGrid').innerHTML = [
        kpi('💬', fmt(R.length) + delta(R.length, A && A.length, {}, ant), 'Leads no período', `${fmt(Math.round(R.length / nDias))} por dia com atividade`, 'kpi-primary',
            'Explorar todos', () => drillTo('todos os leads do filtro', null)),
        kpi('✅', fmt(vendas.length) + delta(vendas.length, A && A.filter(c => c._venda).length, {}, ant), 'Vendas fechadas',
            compradores.length ? `${pct(vendas.length, compradores.length)} dos compradores` : '—', 'kpi-success',
            'Ver vendas', () => drillTo('vendas fechadas', c => c._venda)),
        kpi('📄', pct(R.filter(c => c._proposta).length, R.length) + delta(taxaProp(R), A && taxaProp(A), { pontos: true, fmtAnt: pctN }, ant), 'Chegaram a proposta',
            `${fmt(R.filter(c => c._proposta).length)} leads receberam valor/condição`, 'kpi-warning',
            'Ver', () => drillTo('leads que chegaram a proposta ou além', c => c._proposta)),
        kpi('⚠️', fmt(semAtend.length) + delta(semAtend.length, A && A.filter(c => c.funil === 'sem_atendimento').length, { menorMelhor: true }, ant),
            'Sem atendimento humano', `${pct(semAtend.length, R.length)} — só mensagem automática ou nada`, 'kpi-danger',
            'Ver', () => drillTo('leads sem atendimento humano', null, { filterFunnel: 'sem_atendimento' })),
        kpi('⏱️', (t1r.length ? formatMinutes(median(t1r)) : '—') + delta(medT1R(R), A && medT1R(A), { menorMelhor: true, fmtAnt: formatMinutes }, ant), 'Mediana da 1ª resposta',
            `em horário útil ${t1rUtil.length ? formatMinutes(median(t1rUtil)) : '—'} • lead fora do horário espera ${t1rFora.length ? formatMinutes(median(t1rFora)) : '—'}`, 'kpi-cyan'),
        kpi('🔥', fmt(quentes.length), 'Quentes aguardando', 'prioridade alta, cliente esperando resposta', 'kpi-accent',
            'Abrir fila', () => showTab('opportunities')),
    ].join('');
    bindKpiActions('kpiGrid');

    renderInsights(R);
    renderWeekly(R);
    renderHeatmap(R);
    renderT1RHour(R);
    renderCanais(R);
}

// Mesmo tamanho de janela, imediatamente antes do período escolhido (só quando há data inicial)
function periodoAnterior() {
    if (!G.de) return null;
    const dia = d => new Date(d + 'T12:00:00');
    const iso = d => d.toISOString().slice(0, 10);
    const fim = G.ate || D.conversas.reduce((m, c) => (c._dia > m ? c._dia : m), '');
    const dias = Math.round((dia(fim) - dia(G.de)) / 86400000) + 1;
    const antFim = dia(G.de); antFim.setDate(antFim.getDate() - 1);
    const antIni = new Date(antFim); antIni.setDate(antIni.getDate() - dias + 1);
    return { de: iso(antIni), ate: iso(antFim), dias, rows: baseRows(iso(antIni), iso(antFim)) };
}

// ▲▼ contra o período anterior. pontos = diferença em pontos percentuais (para taxas)
function delta(atual, anterior, { menorMelhor = false, pontos = false, fmtAnt = fmt } = {}, ant = null) {
    if (anterior == null || atual == null || !ant) return '';
    let txt, dif;
    if (pontos) {
        dif = (atual - anterior) * 100;
        if (Math.abs(dif) < 0.5) return `<span class="kpi-delta neutral" title="${esc(tituloAnt(ant, fmtAnt(anterior)))}">= </span>`;
        txt = `${dif > 0 ? '▲' : '▼'} ${Math.abs(dif).toFixed(0)} p.p.`;
    } else {
        if (!anterior) return '';
        dif = (atual - anterior) / anterior * 100;
        if (Math.abs(dif) < 1) return `<span class="kpi-delta neutral" title="${esc(tituloAnt(ant, fmtAnt(anterior)))}">=</span>`;
        txt = `${dif > 0 ? '▲' : '▼'} ${Math.abs(dif).toFixed(0)}%`;
    }
    const bom = menorMelhor ? dif < 0 : dif > 0;
    return `<span class="kpi-delta ${bom ? 'good' : 'bad'}" title="${esc(tituloAnt(ant, fmtAnt(anterior)))}">${txt}</span>`;
}

function tituloAnt(ant, valor) {
    return `Período anterior (${formatDia(ant.de)} a ${formatDia(ant.ate)}, ${ant.dias} dias): ${valor}`;
}

const kpiActions = {};
let kpiSeq = 0;

// Com ação, o cartão inteiro é clicável (mouse e teclado); actionLabel vira só uma dica visual.
// ativo = o filtro do cartão é o que está aplicado agora.
function kpi(icon, value, label, sub, cls, actionLabel, action, ativo = false) {
    let attrs = '', dica = '';
    if (action) {
        const id = 'k' + (++kpiSeq);
        kpiActions[id] = action;
        attrs = ` data-kpi="${id}" role="button" tabindex="0" aria-pressed="${ativo}" title="${esc(ativo ? 'Filtro aplicado (clique para voltar)' : 'Clique para ver na lista')}"`;
        if (actionLabel) dica = `<span class="kpi-action">${esc(actionLabel)} →</span>`;
    }
    return `<div class="kpi-card ${cls}${action ? ' kpi-clickable' : ''}${ativo ? ' kpi-active' : ''}"${attrs}>
        <div class="kpi-icon">${icon}</div>
        <div class="kpi-details">
            <span class="kpi-value">${value}</span>
            <span class="kpi-label">${esc(label)}</span>
            ${sub ? `<span class="kpi-sub">${esc(sub)}</span>` : ''}
            ${dica}
        </div>
    </div>`;
}

function bindKpiActions(containerId) {
    // descarta ações de renderizações anteriores
    const vivos = new Set([...document.querySelectorAll('[data-kpi]')].map(b => b.dataset.kpi));
    Object.keys(kpiActions).forEach(k => { if (!vivos.has(k)) delete kpiActions[k]; });
    document.getElementById(containerId).querySelectorAll('[data-kpi]').forEach(b => {
        b.addEventListener('click', () => kpiActions[b.dataset.kpi]());
        b.addEventListener('keydown', e => {
            if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); kpiActions[b.dataset.kpi](); }
        });
    });
}

function renderInsights(R) {
    const grid = document.getElementById('insightsGrid');
    const out = [];
    if (!R.length) { grid.innerHTML = '<p class="empty">Nenhum lead no filtro atual.</p>'; return; }

    const quentes = R.filter(c => isQuenteAguardando(c) && !isRetomado(c));
    if (quentes.length) out.push({
        type: 'critical', title: '🔥 Clientes quentes sem resposta', metric: fmt(quentes.length),
        body: `Leads com prioridade alta em que a última mensagem é do cliente. ${fmt(quentes.filter(c => c._diasParado <= 2).length)} deles escreveram nos últimos 2 dias.`,
        action: ['Abrir fila de follow-up', () => showTab('opportunities')],
    });

    const naoSeguiu = R.filter(c => c.gargalo_cod === 'VEND_NAO_SEGUIU' || c.gargalo_cod === 'SEM_RESPOSTA_VEND');
    if (naoSeguiu.length) {
        const porVend = contar(naoSeguiu.filter(c => c.gargalo_cod === 'VEND_NAO_SEGUIU'), c => c.vendedor_principal);
        const top = porVend[0];
        out.push({
            type: 'critical', title: '🙋 Perdas por falta de retorno da loja', metric: pct(naoSeguiu.length, R.length),
            body: `${fmt(naoSeguiu.length)} leads pararam porque a loja não respondeu ou não deu seguimento.`
                + (top ? ` Quem mais deixou conversas sem seguimento: ${shortName(top[0])} (${fmt(top[1])}).` : ''),
            action: ['Ver conversas', () => drillTo('loja não respondeu / não deu seguimento', c => c.gargalo_cod === 'VEND_NAO_SEGUIU' || c.gargalo_cod === 'SEM_RESPOSTA_VEND')],
        });
    }

    const comHora = R.filter(c => c._fora != null);
    const fora = comHora.filter(c => c._fora);
    const tDentro = comHora.filter(c => !c._fora).map(c => c.tempo_1a_resposta).filter(t => t != null && t >= 0);
    const tFora = fora.map(c => c.tempo_1a_resposta).filter(t => t != null && t >= 0);
    if (fora.length && tDentro.length && tFora.length) out.push({
        type: 'warning', title: '🌙 Leads fora do horário comercial', metric: pct(fora.length, comHora.length),
        body: `chegam fora de seg–sex 8h–18h / sáb 8h–12h. A mediana da 1ª resposta é ${formatMinutes(median(tFora))} para eles, contra ${formatMinutes(median(tDentro))} no horário. Uma mensagem automática melhor ou um plantão pode segurar esses leads.`,
        action: ['Ver leads fora do horário', () => drillTo('leads que chegaram fora do horário comercial', c => c._fora === true)],
    });

    const voltouEstoque = R.filter(perdeuPorFaltaTemAgora);
    if (voltouEstoque.length) {
        const top = contar(voltouEstoque, c => c._estoque[0].nome).slice(0, 3);
        out.push({
            type: 'success', title: '🏍️ A moto que eles queriam chegou', metric: fmt(voltouEstoque.length),
            body: `leads desistiram por falta da moto que hoje está no estoque do site. Mais procuradas: ${top.map(([n, q]) => `${n} (${q})`).join(', ')}.`,
            action: ['Ver quem chamar', () => { showTab('opportunities'); aplicarFiltroFila('estoque'); }],
        });
    }

    const reat = R.reduce((s, c) => s + (c.reativacoes || 0), 0);
    const reatResp = R.reduce((s, c) => s + (c.reativacoes_respondidas || 0), 0);
    const semFollowUp = R.filter(c => c._proposta && sumiuAposVendedor(c) && (c.toques_apos_cliente || 0) < 2);
    if (reat >= 10 && semFollowUp.length) out.push({
        type: 'critical', title: '🔁 Follow-up funciona e quase não é feito', metric: pct(reatResp, reat),
        body: `dos templates de retomada tiveram resposta do cliente. Mesmo assim, ${fmt(semFollowUp.length)} leads que já tinham recebido proposta sumiram e ninguém voltou a chamar.`,
        action: ['Ver quem retomar', () => drillTo('receberam proposta, sumiram e não tiveram follow-up', c => c._proposta && sumiuAposVendedor(c) && (c.toques_apos_cliente || 0) < 2)],
    });

    const semEstoque = contar(R.filter(c => c.gargalo_cod === 'SEM_ESTOQUE' && c._mk), c => c._mk).slice(0, 3);
    if (semEstoque.length) out.push({
        type: 'warning', title: '📦 Procuradas e sem estoque', metric: fmt(R.filter(c => c.gargalo_cod === 'SEM_ESTOQUE').length),
        body: `leads perdidos por falta da moto. Mais pedidas: ${semEstoque.map(([k, n]) => `${nomeModelo(k)} (${n})`).join(', ')}. Bom ponto de partida para compra/avaliação de estoque.`,
        action: ['Ver na aba Motos', () => showTab('products')],
    });

    const fin = R.filter(c => c.fin_tentou);
    const finRep = fin.filter(c => c.fin_aprovado === false);
    if (fin.length >= 5) out.push({
        type: 'warning', title: '🏦 Crédito reprovado', metric: pct(finRep.length, fin.length),
        body: `de ${fmt(fin.length)} conversas com financiamento terminaram em reprovação. Alternativas: mais financeiras parceiras, entrada maior com moto de menor valor, ou oferecer consórcio.`,
        action: ['Ver reprovados', () => drillTo('financiamento reprovado', c => c.fin_tentou && c.fin_aprovado === false)],
    });

    const modelos = agruparModelos(R).filter(m => m.leads >= 10);
    const melhor = modelos.sort((a, b) => (b.proposta / b.leads) - (a.proposta / a.leads))[0];
    if (melhor) out.push({
        type: 'success', title: '🏍️ Modelo que mais avança', metric: nomeModelo(melhor.key),
        body: `${pct(melhor.proposta, melhor.leads)} dos ${fmt(melhor.leads)} leads chegaram a proposta ou além, com ${fmt(melhor.vendas)} venda(s). Modelo com boa saída para anunciar e manter em estoque.`,
        action: ['Ver leads do modelo', () => drillTo(`modelo ${nomeModelo(melhor.key)}`, c => c._mk === melhor.key)],
    });

    const canais = contar(R, c => c.canal).filter(([, n]) => n >= 30)
        .map(([canal, n]) => ({ canal, n, taxa: R.filter(c => c.canal === canal && c._proposta).length / n }))
        .sort((a, b) => b.taxa - a.taxa);
    if (canais.length >= 2) out.push({
        type: 'success', title: '📣 Canal que mais converte', metric: canais[0].canal,
        body: `${pct(canais[0].taxa * canais[0].n, canais[0].n)} dos leads chegam a proposta, contra ${pct(canais[canais.length - 1].taxa * canais[canais.length - 1].n, canais[canais.length - 1].n)} em ${canais[canais.length - 1].canal}.`,
    });

    grid.innerHTML = out.map((ins, i) => `
        <div class="insight-card ${ins.type}">
            <div class="insight-title">${esc(ins.title)}</div>
            <span class="insight-metric">${esc(ins.metric)}</span>
            <div class="insight-body">${esc(ins.body)}</div>
            ${ins.action ? `<button type="button" class="insight-action" data-i="${i}">${esc(ins.action[0])} →</button>` : ''}
        </div>`).join('');
    grid.querySelectorAll('.insight-action').forEach(b => b.addEventListener('click', () => out[b.dataset.i].action[1]()));
}

function renderWeekly(R) {
    const contagem = {};
    R.forEach(c => { if (c._semana) contagem[c._semana] = (contagem[c._semana] || 0) + 1; });
    const todas = Object.keys(contagem).sort();
    // Conversas antigas isoladas (uma ou outra semana perdida meses antes) esticam o eixo sem informar nada
    const inicio = todas.find(s => contagem[s] >= 5) || todas[0];
    const semanas = [];
    if (inicio) {
        const d = new Date(inicio + 'T12:00:00');
        const ultima = todas[todas.length - 1];
        while (d.toISOString().slice(0, 10) <= ultima) {
            semanas.push(d.toISOString().slice(0, 10));
            d.setDate(d.getDate() + 7);
        }
    }
    const ultimaDia = D.conversas.reduce((m, c) => (c._dia > m ? c._dia : m), '');
    const emAndamento = s => new Date(s + 'T12:00:00').getTime() + 6 * 86400000 > new Date(ultimaDia + 'T12:00:00').getTime();
    const por = s => R.filter(c => c._semana === s);
    const cor = (base, s) => emAndamento(s) ? base.replace(/[\d.]+\)$/, '0.25)') : base;
    mkChart('chartWeekly', {
        data: {
            labels: semanas.map(s => formatDia(s).slice(0, 5) + (emAndamento(s) ? '*' : '')),
            datasets: [
                { type: 'bar', label: 'Leads', data: semanas.map(s => por(s).length), backgroundColor: semanas.map(s => cor('rgba(99,102,241,0.55)', s)), borderRadius: 4, order: 3 },
                { type: 'bar', label: 'Chegaram a proposta', data: semanas.map(s => por(s).filter(c => c._proposta).length), backgroundColor: semanas.map(s => cor('rgba(245,158,11,0.75)', s)), borderRadius: 4, order: 2 },
                { type: 'line', label: 'Vendas', data: semanas.map(s => por(s).filter(c => c._venda).length), borderColor: '#10b981', backgroundColor: '#10b981', yAxisID: 'y2', tension: 0.15, order: 1,
                  segment: { borderDash: ctx => emAndamento(semanas[ctx.p1DataIndex]) ? [6, 4] : undefined } },
            ],
        },
        options: {
            responsive: true,
            interaction: { mode: 'index', intersect: false },
            plugins: { legend: { position: 'top' }, tooltip: { callbacks: { title: items => 'Semana de ' + formatDia(semanas[items[0].dataIndex]) + (emAndamento(semanas[items[0].dataIndex]) ? ' (em andamento)' : '') } } },
            scales: {
                y: { beginAtZero: true, title: { display: true, text: 'Leads' } },
                y2: { beginAtZero: true, position: 'right', grid: { display: false }, title: { display: true, text: 'Vendas' }, ticks: { precision: 0 } },
            },
            ...onChartClick(i => drillTo(`semana de ${formatDia(semanas[i])}`, c => c._semana === semanas[i])),
        },
    });
}

function renderHeatmap(R) {
    const m = Array.from({ length: 7 }, () => Array(24).fill(0));
    R.forEach(c => { if (c.dia_semana != null && c.hora_contato != null) m[c.dia_semana][c.hora_contato]++; });
    const max = Math.max(1, ...m.flat());
    let html = '<div class="hm-row hm-head"><span></span>' + Array.from({ length: 24 }, (_, h) => `<span>${h % 3 === 0 ? h + 'h' : ''}</span>`).join('') + '</div>';
    m.forEach((linha, d) => {
        html += `<div class="hm-row"><span class="hm-label">${DIAS_SEMANA[d]}</span>` + linha.map((n, h) => {
            const comercial = foraDoHorario({ dia_semana: d, hora_contato: h }) === false;
            const a = n ? 0.12 + 0.88 * (n / max) : 0.04;
            return `<button type="button" class="hm-cell${comercial ? ' hm-biz' : ''}" style="background:rgba(99,102,241,${a.toFixed(2)})"
                data-d="${d}" data-h="${h}" title="${DIAS_SEMANA[d]} ${h}h: ${n} lead(s)" aria-label="${DIAS_SEMANA[d]} ${h}h: ${n} leads"></button>`;
        }).join('') + '</div>';
    });
    const el = document.getElementById('heatmap');
    el.innerHTML = html + '<div class="hm-legend"><span class="hm-biz-sample"></span> horário comercial</div>';
    el.querySelectorAll('.hm-cell').forEach(b => b.addEventListener('click', () => {
        const d = +b.dataset.d, h = +b.dataset.h;
        drillTo(`leads de ${DIAS_SEMANA[d]} às ${h}h`, c => c.dia_semana === d && c.hora_contato === h);
    }));
}

function renderT1RHour(R) {
    const horas = Array.from({ length: 24 }, (_, h) => h);
    const t = h => R.filter(c => c.hora_contato === h).map(c => c.tempo_1a_resposta).filter(x => x != null && x >= 0);
    mkChart('chartT1RHour', {
        data: {
            labels: horas.map(h => h + 'h'),
            datasets: [
                { type: 'line', label: 'Mediana 1ª resposta (min)', data: horas.map(h => { const a = t(h); return a.length ? Math.round(median(a)) : null; }),
                  borderColor: '#f59e0b', backgroundColor: '#f59e0b', tension: 0.3, spanGaps: true, yAxisID: 'y' },
                { type: 'bar', label: 'Leads', data: horas.map(h => R.filter(c => c.hora_contato === h).length),
                  backgroundColor: horas.map(h => (h >= 8 && h < 18) ? 'rgba(99,102,241,0.35)' : 'rgba(99,102,241,0.15)'), yAxisID: 'y2' },
            ],
        },
        options: {
            responsive: true,
            interaction: { mode: 'index', intersect: false },
            plugins: { legend: { position: 'top' }, tooltip: { callbacks: { label: ctx => ctx.datasetIndex === 0 ? `Mediana: ${formatMinutes(ctx.raw)}` : `Leads: ${ctx.raw}` } } },
            scales: {
                y: { beginAtZero: true, title: { display: true, text: 'minutos' } },
                y2: { beginAtZero: true, position: 'right', grid: { display: false }, title: { display: true, text: 'leads' } },
            },
            ...onChartClick(i => drillTo(`leads que chegaram às ${i}h`, c => c.hora_contato === i)),
        },
    });
}

function renderCanais(R) {
    const linhas = contar(R, c => c.canal).map(([canal, n]) => {
        const rows = R.filter(c => c.canal === canal);
        const t = rows.map(c => c.tempo_1a_resposta).filter(x => x != null && x >= 0);
        return {
            canal, leads: n, share: n / R.length,
            proposta: rows.filter(c => c._proposta).length / n,
            vendas: rows.filter(c => c._venda).length,
            semAtend: rows.filter(c => c.funil === 'sem_atendimento').length / n,
            t1r: t.length ? median(t) : null,
        };
    });
    renderDataTable('tblCanais', [
        { key: 'canal', label: 'Canal' },
        { key: 'leads', label: 'Leads', num: true, fmt: fmt },
        { key: 'share', label: '% do total', num: true, fmt: v => pctN(v) },
        { key: 'proposta', label: 'Chegou a proposta', num: true, fmt: v => pctN(v), title: '% dos leads do canal que receberam valor/condição ou foram além' },
        { key: 'vendas', label: 'Vendas', num: true, fmt: fmt },
        { key: 'semAtend', label: 'Sem atendimento humano', num: true, fmt: v => pctN(v), bad: v => v > 0.1 },
        { key: 't1r', label: 'Mediana 1ª resposta', num: true, fmt: v => v == null ? '—' : formatMinutes(v) },
    ], linhas, { sort: 'leads', onRow: r => drillTo(`canal ${r.canal}`, c => c.canal === r.canal) });
}


// ═══════════════════════════════════════════════
// OPORTUNIDADES (follow-up)
// ═══════════════════════════════════════════════

// Aberto pelo servidor.py: marcações compartilhadas pelo time (quem retomou e quando).
// Aberto direto do arquivo: ficam só neste navegador.
let retomados = (() => {
    try { return JSON.parse(localStorage.getItem(RETOMADOS_STORAGE_KEY) || '{}'); } catch (e) { return {}; }
})();
let modoServidor = false;
let usuarioAtual = '';

async function sincronizarRetomados() {
    if (!location.protocol.startsWith('http')) return;
    try {
        const [eu, lista] = await Promise.all([fetch('/api/eu'), fetch('/api/retomados')]);
        if (!eu.ok || !lista.ok) return;
        usuarioAtual = (await eu.json()).usuario;
        retomados = await lista.json();
        modoServidor = true;
        acompanharAtualizacao();
        document.querySelector('.results-hint').textContent =
            `✔ marca o lead como retomado para todo o time (você: ${usuarioAtual}). Se o cliente mandar mensagem nova, ele volta para a fila.`;
        ['overview', 'opportunities', 'sellers'].forEach(t => dirtyTabs.add(t));
        renderHeader();
        renderTab(currentTab);
    } catch (e) { /* servidor estático sem API: segue no modo local */ }
}

// Com o servidor, a vigia processa sozinha cada exportação que cai em raw/. O painel pergunta a cada
// minuto e avisa quando há dados novos (sem recarregar sozinho para não atrapalhar quem está usando).
const CARREGADO_EM = new Date();

function acompanharAtualizacao() {
    const el = document.getElementById('headerUpdate');
    const checar = async () => {
        let st;
        try { const r = await fetch('/api/status'); if (!r.ok) return; st = await r.json(); } catch (e) { return; }
        const concluido = st.concluido_em ? new Date(st.concluido_em) : null;
        if (st.em_andamento) {
            el.hidden = false; el.className = 'header-update';
            el.textContent = `⏳ Processando nova exportação (${(st.arquivos || []).length} arquivo(s))…`;
        } else if (concluido && concluido > CARREGADO_EM) {
            el.hidden = false; el.className = 'header-update ' + (st.ok ? 'ok' : 'erro');
            el.innerHTML = st.ok
                ? `✅ Dados novos às ${esc(formatDate(st.concluido_em.slice(0, 16)))}. <button type="button" class="btn-link" onclick="location.reload()">Recarregar</button>`
                : `⚠️ A atualização automática falhou (${esc(formatDate(st.concluido_em.slice(0, 16)))}). Veja dados/atualizacao.log no computador do servidor.`;
        } else {
            el.hidden = true;
        }
    };
    checar();
    setInterval(checar, 60000);
}

// Retomado = marcado depois da última mensagem conhecida; mensagem nova do cliente reabre
function isRetomado(c) {
    const r = retomados[c.id];
    return (typeof r === 'string' ? r : r?.ultima_msg_iso) === c.ultima_msg_iso;
}

function quemRetomou(c) {
    const r = retomados[c.id];
    return r && typeof r === 'object' && isRetomado(c) ? `${r.por} em ${formatDate(r.em)}` : '';
}

function setRetomado(c, feito) {
    if (modoServidor) {
        const agora = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 16);  // hora local, como o servidor grava
        if (feito) retomados[c.id] = { ultima_msg_iso: c.ultima_msg_iso, por: usuarioAtual, em: agora };
        else delete retomados[c.id];
        fetch('/api/retomados', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ id: c.id, ultima_msg_iso: c.ultima_msg_iso, feito }),
        }).then(r => { if (!r.ok) throw new Error(r.status); })
          .catch(() => alert('Não foi possível salvar no servidor. Verifique a conexão e marque de novo.'));
        return;
    }
    if (feito) retomados[c.id] = c.ultima_msg_iso; else delete retomados[c.id];
    try { localStorage.setItem(RETOMADOS_STORAGE_KEY, JSON.stringify(retomados)); } catch (e) {}
}

function initOpportunities() {
    ['oppGrupo', 'oppPrioridade', 'oppJanela', 'oppOcultarFeitos'].forEach(id =>
        document.getElementById(id).addEventListener('change', () => { oppPage = 1; renderOpportunities(baseRows()); }));
    document.getElementById('oppBusca').addEventListener('input', debounce(() => { oppPage = 1; renderOpportunities(baseRows()); }, 250));

    document.getElementById('oppBody').addEventListener('change', e => {
        if (!e.target.matches('.opp-done')) return;
        const c = D.conversas.find(x => x.id === e.target.dataset.id);
        setRetomado(c, e.target.checked);
        e.target.closest('tr').classList.toggle('row-done', e.target.checked);
        renderHeader();
        dirtyTabs.add('overview');
    });
    document.getElementById('oppBody').addEventListener('click', onLeadActionClick);
    document.getElementById('btnExportFila').addEventListener('click', exportarFila);
}

// Mesma ordem da tela; serve para distribuir a fila do dia por vendedor
function exportarFila() {
    const lista = ordenarFila(filtrarOportunidades(baseRows()));
    const headers = ['Prioridade', 'Situacao / proximo toque', 'Janela 24h', 'Cliente', 'Telefone', 'Link WhatsApp', 'Link ChatGuru',
        'Moto', 'Etapa', 'Ultima mensagem', 'Quem falou por ultimo', 'Vendedor', 'Proximo passo', 'Resumo'];
    const semEmoji = t => t.replace(/^[^\p{L}\p{N}]+/u, '');
    const linhas = lista.map(c => [
        PRIORITY_LABELS[c.prioridade], semEmoji(cadencia(c).texto), semEmoji(janela24h(c)), c.nome, c.telefone, whatsappUrl(c), chatguruUrl(c.id),
        [c.marca, c.modelo, c.ano].filter(v => v && v !== 'N/I').join(' '), FUNNEL_LABELS[c.funil], c.ultima_msg,
        c.ultimo_autor === 'lead' ? 'Cliente' : 'Vendedor', c.vendedor_principal, c.proximo_passo, c.resumo,
    ].map(csvCell).join(';'));
    baixarCSV([headers.join(';'), ...linhas], `fila_follow_up_${D.meta.data_referencia_iso ? D.meta.data_referencia_iso.slice(0, 10) : 'mr_motos'}.csv`);
}

function ordenarFila(lista) {
    const ordem = new Map(lista.map(c => [c.id, ORDEM_CADENCIA[cadencia(c).estado]]));
    return lista.sort((a, b) =>
        (ordem.get(a.id) - ordem.get(b.id))
        || (PRIORITY_WEIGHT[a.prioridade] - PRIORITY_WEIGHT[b.prioridade])
        || (a.ultimo_autor === 'lead' ? 0 : 1) - (b.ultimo_autor === 'lead' ? 0 : 1)
        || (b.ultima_msg_iso || '').localeCompare(a.ultima_msg_iso || ''));
}

function baixarCSV(linhas, nome) {
    const blob = new Blob(['\ufeff' + linhas.join('\n') + '\n'], { type: 'text/csv;charset=utf-8;' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = nome;
    link.click();
}

// Cadência de follow-up: depois da resposta do vendedor, novos toques em D+1, D+3, D+7, D+14 e D+21.
// A mediana até a venda é de ~12 dias e 75% fecham em até 25: a cadência cobre essa janela.
// O 1º toque depois da última mensagem do cliente é a própria resposta; os seguintes são follow-ups.
const CADENCIA_INTERVALO_DIAS = [1, 2, 4, 7, 7];
const ORDEM_CADENCIA = { responder: 0, vencido: 1, hoje: 2, futuro: 3, encerrada: 4 };

function cadencia(c) {
    if (c.ultimo_autor === 'lead' || !c.ult_msg_vendedor_iso) {
        return { estado: 'responder', texto: `⏳ cliente aguardando há ${duracaoDesde(c.ult_msg_cliente_iso || c.ultima_msg_iso)}` };
    }
    const toques = Math.max(1, c.toques_apos_cliente || 0);
    if (toques > CADENCIA_INTERVALO_DIAS.length) {
        return { estado: 'encerrada', texto: `✋ cadência encerrada (${toques - 1} follow-ups sem resposta)` };
    }
    const vence = new Date(c.ult_msg_vendedor_iso).getTime() + CADENCIA_INTERVALO_DIAS[toques - 1] * 86400000;
    const dias = (Date.now() - vence) / 86400000;
    const n = `${toques}º follow-up`;
    if (dias >= 1) return { estado: 'vencido', texto: `🔁 ${n} atrasado ${Math.floor(dias)} dia(s)` };
    if (dias >= 0) return { estado: 'hoje', texto: `🔁 ${n}: fazer hoje` };
    return { estado: 'futuro', texto: `📅 ${n} em ${Math.ceil(-dias)} dia(s)` };
}

// WhatsApp oficial (Meta): até 24h após a última mensagem do cliente o vendedor escreve livre;
// depois disso, só template aprovado
function janela24h(c) {
    if (!c.ult_msg_cliente_iso) return '';
    const fecha = new Date(c.ult_msg_cliente_iso).getTime() + 24 * 3600000;
    if (Date.now() < fecha) {
        const h = new Date(fecha);
        return `💬 janela aberta: escreva livre até ${String(h.getHours()).padStart(2, '0')}:${String(h.getMinutes()).padStart(2, '0')}`;
    }
    return '📨 fora da janela de 24h: use template';
}

function duracaoDesde(iso) {
    if (!iso) return '—';
    const min = (Date.now() - new Date(iso).getTime()) / 60000;
    return min < 60 ? `${Math.max(1, Math.round(min))} min` : min < 2880 ? `${Math.round(min / 60)} h` : `${Math.round(min / 1440)} dias`;
}

function aplicarFiltroFila(grupo, prio) {
    document.getElementById('oppGrupo').value = grupo;
    if (prio) document.getElementById('oppPrioridade').value = prio;
    if (grupo !== 'retomados') document.getElementById('oppOcultarFeitos').checked = true;  // os cartões não contam retomados
    oppPage = 1;
    renderOpportunities(baseRows());
    // No celular os cartões empilham e empurram a lista para baixo: rola até ela
    const alvo = document.querySelector('#content-opportunities .results-bar');
    const topo = alvo.getBoundingClientRect().top;
    if (topo > window.innerHeight * 0.6) {
        const barra = document.querySelector('.sticky-bar');
        const fixa = getComputedStyle(barra).position === 'sticky' ? barra.offsetHeight : 0;
        window.scrollTo({ top: window.scrollY + topo - fixa - 12, behavior: 'smooth' });
    }
}

function filtrarOportunidades(R, { ignorarGrupo = false } = {}) {
    const grupo = document.getElementById('oppGrupo').value;
    const prios = document.getElementById('oppPrioridade').value.split(',');
    const janela = document.getElementById('oppJanela').value;
    const ocultar = document.getElementById('oppOcultarFeitos').checked;
    const busca = document.getElementById('oppBusca').value.toLowerCase().trim();
    const casaBusca = c => !busca || `${c.nome} ${c.marca} ${c.modelo} ${c.proximo_passo} ${c.resumo}`.toLowerCase().includes(busca);
    // "Já retomados" mostra todas as marcações (mesmo número do cartão), sem os outros filtros da fila
    if (!ignorarGrupo && grupo === 'retomados') return R.filter(c => isRetomado(c) && casaBusca(c));
    // Quem desistiu por falta da moto costuma ter prioridade baixa na IA ("nada a oferecer"): ignora prioridade e janela
    if (!ignorarGrupo && grupo === 'estoque') return R.filter(c => perdeuPorFaltaTemAgora(c) && !(ocultar && isRetomado(c)) && casaBusca(c));
    return R.filter(c => {
        if (c.funil === 'fechamento' || !prios.includes(c.prioridade)) return false;
        if (janela && (c._diasParado == null || c._diasParado > Number(janela))) return false;
        if (!ignorarGrupo && grupo === 'hoje' && !['responder', 'vencido', 'hoje'].includes(cadencia(c).estado)) return false;
        if (!ignorarGrupo && grupo === 'followups' && !['vencido', 'hoje'].includes(cadencia(c).estado)) return false;
        if (!ignorarGrupo && grupo === 'aguardando' && c.ultimo_autor !== 'lead') return false;
        if (!ignorarGrupo && grupo === 'esfriando' && c.ultimo_autor !== 'vendedor') return false;
        if (ocultar && isRetomado(c)) return false;
        if (busca && !(`${c.nome} ${c.marca} ${c.modelo} ${c.proximo_passo} ${c.resumo}`.toLowerCase().includes(busca))) return false;
        return true;
    });
}

function renderOpportunities(R) {
    const janela = document.getElementById('oppJanela').value;
    const naJanela = c => c.funil !== 'fechamento' && (!janela || (c._diasParado != null && c._diasParado <= Number(janela)));
    const ag = R.filter(c => naJanela(c) && c.ultimo_autor === 'lead' && !isRetomado(c));
    const esf = R.filter(c => naJanela(c) && c.ultimo_autor === 'vendedor' && c.prioridade === 'alta' && !isRetomado(c));
    const feitos = R.filter(c => isRetomado(c)).length;
    const prios = document.getElementById('oppPrioridade').value.split(',');
    const vencidos = R.filter(c => naJanela(c) && c.ultimo_autor === 'vendedor' && prios.includes(c.prioridade)
        && !isRetomado(c) && ['vencido', 'hoje'].includes(cadencia(c).estado)).length;

    // Cada cartão aplica o filtro que reproduz exatamente o número dele; clicar de novo volta ao padrão
    const grupo = document.getElementById('oppGrupo').value;
    const prioSel = document.getElementById('oppPrioridade').value;
    const ativo = (g, p) => grupo === g && (!p || prioSel === p);
    const filtro = (g, p) => () => ativo(g, p) ? aplicarFiltroFila('hoje', 'alta') : aplicarFiltroFila(g, p);
    document.getElementById('oppKpis').innerHTML = [
        kpi('🔥', fmt(ag.filter(c => c.prioridade === 'alta').length), 'Aguardando resposta — alta', 'cliente escreveu por último', 'kpi-danger',
            null, filtro('aguardando', 'alta'), ativo('aguardando', 'alta')),
        kpi('⏳', fmt(ag.filter(c => c.prioridade === 'media').length), 'Aguardando resposta — média', 'cliente escreveu por último', 'kpi-warning',
            null, filtro('aguardando', 'media'), ativo('aguardando', 'media')),
        kpi('🧊', fmt(esf.length), 'Esfriando — alta', 'vendedor falou por último e o cliente sumiu', 'kpi-cyan',
            null, filtro('esfriando', 'alta'), ativo('esfriando', 'alta')),
        kpi('🔁', fmt(vencidos), 'Follow-ups para hoje', `cadência D+1, D+3, D+7, D+14, D+21 • prioridade ${prios.map(p => PRIORITY_LABELS[p].toLowerCase()).join('/')}`, 'kpi-accent',
            null, filtro('followups'), ativo('followups')),
        kpi('✔', fmt(feitos), 'Marcados como retomados', modoServidor ? 'pelo time (compartilhado)' : 'neste navegador', 'kpi-success',
            null, filtro('retomados'), ativo('retomados')),
    ].join('');
    bindKpiActions('oppKpis');

    const lista = ordenarFila(filtrarOportunidades(R));

    document.getElementById('oppCount').textContent = `${fmt(lista.length)} oportunidade(s)`;
    const pages = Math.max(1, Math.ceil(lista.length / OPP_PAGE_SIZE));
    oppPage = Math.min(oppPage, pages);
    const slice = lista.slice((oppPage - 1) * OPP_PAGE_SIZE, oppPage * OPP_PAGE_SIZE);

    document.getElementById('oppBody').innerHTML = slice.length ? slice.map(c => {
        const feito = isRetomado(c);
        const veiculo = [c.marca !== 'N/I' ? c.marca : '', c.modelo !== 'N/I' ? c.modelo : '', c.ano !== 'N/I' ? c.ano : ''].filter(Boolean).join(' ') || 'Moto não identificada';
        return `<tr class="${feito ? 'row-done' : ''}">
            <td><input type="checkbox" class="opp-done" data-id="${c.id}" ${feito ? 'checked' : ''} aria-label="Marcar ${esc(c.nome)} como retomado"
                title="${esc(quemRetomou(c) ? 'Retomado por ' + quemRetomou(c) : 'Marcar como retomado')}"></td>
            <td><span class="badge badge-prio-${c.prioridade}">${PRIORITY_LABELS[c.prioridade]}</span></td>
            <td data-label="Cliente">
                <div><strong>${esc(c.nome)}</strong></div>
                <div class="cell-phone"><span>${esc(c.telefone)}</span>
                    <button class="btn-icon" data-action="copy" data-id="${c.id}" title="Copiar telefone">📋</button></div>
            </td>
            <td data-label="Moto / etapa"><div><strong>${esc(veiculo)}</strong></div>
                <span class="badge badge-funnel-${c.funil}">${FUNNEL_LABELS[c.funil]}</span>${tagEstoque(c)}</td>
            <td class="cell-date cadencia-${cadencia(c).estado}" data-label="Situação / próximo toque">
                <div>${esc(cadencia(c).texto)}</div>
                <div class="cell-sub">${esc(janela24h(c))}</div>
            </td>
            <td data-label="Vendedor">${esc(shortName(c.vendedor_principal))}</td>
            <td class="cell-next" data-label="Próximo passo">${esc(c.proximo_passo || '—')}</td>
            <td class="cell-actions">
                <a class="btn-icon btn-chatguru" data-action="chatguru" data-id="${c.id}" href="${esc(chatguruUrl(c.id) || '#')}" target="_blank" rel="noopener" title="Abrir conversa no ChatGuru">💬</a>
                <a class="btn-icon btn-whatsapp" href="${whatsappUrl(c)}" target="_blank" rel="noopener" title="Abrir no WhatsApp">📱</a>
                <button class="btn-view-lead" onclick="openLeadModal('${c.id}')">Ficha</button>
            </td>
        </tr>`;
    }).join('') : '<tr><td colspan="8" class="empty">Nenhuma oportunidade com esses critérios. 🎉</td></tr>';

    renderPager('oppPagination', oppPage, pages, p => { oppPage = p; renderOpportunities(baseRows()); });

    // Pendências por vendedor (todos os grupos)
    const abertas = filtrarOportunidades(R, { ignorarGrupo: true });
    const vend = contar(abertas, c => c.vendedor_principal).map(([v]) => v);
    mkChart('chartOppSeller', {
        type: 'bar',
        data: {
            labels: vend.map(shortName),
            datasets: ['alta', 'media', 'baixa'].filter(p => abertas.some(c => c.prioridade === p)).map(p => ({
                label: 'Prioridade ' + PRIORITY_LABELS[p].toLowerCase(),
                data: vend.map(v => abertas.filter(c => c.vendedor_principal === v && c.prioridade === p).length),
                backgroundColor: { alta: '#ef4444', media: '#f59e0b', baixa: '#64748b' }[p],
                borderRadius: 4,
            })),
        },
        options: {
            responsive: true, indexAxis: 'y',
            plugins: { legend: { position: 'top' } },
            scales: { x: { stacked: true, beginAtZero: true }, y: { stacked: true } },
            ...onChartClick(i => { G.vendedor = vend[i]; onGlobalChange(); }),
        },
    });
}


// ═══════════════════════════════════════════════
// ATENDIMENTO (vendedores)
// ═══════════════════════════════════════════════

const T1R_FAIXAS = [
    { label: 'até 15 min', test: t => t != null && t <= 15, color: '#10b981' },
    { label: '15–60 min', test: t => t > 15 && t <= 60, color: '#84cc16' },
    { label: '1–4 h', test: t => t > 60 && t <= 240, color: '#f59e0b' },
    { label: '4–24 h', test: t => t > 240 && t <= 1440, color: '#f97316' },
    { label: 'mais de 24 h', test: t => t > 1440, color: '#ef4444' },
    { label: 'sem resposta', test: t => t == null, color: '#475569' },
];

function statsVendedor(rows) {
    const t = rows.map(c => c.tempo_1a_resposta).filter(x => x != null && x >= 0);
    const tUtil = rows.map(c => c.tempo_1a_resposta_util).filter(x => x != null && x >= 0);
    const notas = rows.map(c => c._nota).filter(x => x != null);
    const n = rows.length;
    return {
        leads: n,
        t1r: t.length ? median(t) : null,
        rapido: t.length ? t.filter(x => x <= 15).length / n : 0,
        t1rUtil: tUtil.length ? median(tUtil) : null,
        naoSeguiu: rows.filter(c => c.gargalo_cod === 'VEND_NAO_SEGUIU').length / (n || 1),
        proposta: rows.filter(c => c._proposta).length / (n || 1),
        vendas: rows.filter(c => c._venda).length,
        nota: notas.length ? notas.reduce((a, b) => a + b, 0) / notas.length : null,
        quentes: rows.filter(c => isQuenteAguardando(c) && !isRetomado(c)).length,
    };
}

function renderSellers(R) {
    const vendedores = contar(R.filter(c => c.vendedor_principal !== 'Sem vendedor'), c => c.vendedor_principal).map(([v]) => v);
    const linhas = vendedores.map(v => ({ vendedor: v, ...statsVendedor(R.filter(c => c.vendedor_principal === v)) }));
    const time = statsVendedor(R.filter(c => c.vendedor_principal !== 'Sem vendedor'));

    renderDataTable('tblVendedores', [
        { key: 'vendedor', label: 'Vendedor', fmt: shortName },
        { key: 'leads', label: 'Leads', num: true, fmt: fmt, title: 'Conversas em que o vendedor mandou mais mensagens' },
        { key: 't1r', label: '1ª resposta (mediana)', num: true, fmt: v => v == null ? '—' : formatMinutes(v), bad: v => v != null && v > 60, good: v => v != null && v <= 15, title: 'Tempo corrido entre a 1ª mensagem do cliente e a 1ª resposta humana do vendedor (mensagens automáticas e com erro não contam)' },
        { key: 'rapido', label: 'Resp. ≤ 15 min', num: true, fmt: pctN, good: v => v >= 0.5, title: '% dos leads respondidos em até 15 minutos' },
        { key: 't1rUtil', label: '1ª resposta (horário útil)', num: true, fmt: v => v == null ? '—' : formatMinutes(v), bad: v => v != null && v > 30, good: v => v != null && v <= 10, title: 'Mediana contando só o tempo dentro do horário comercial: lead das 22h respondido às 8h05 conta 5 min. É a comparação justa entre vendedores.' },
        { key: 'naoSeguiu', label: 'Não deu seguimento', num: true, fmt: pctN, bad: v => v > time.naoSeguiu * 1.3, title: '% dos leads em que a IA apontou que o vendedor abandonou a conversa' },
        { key: 'proposta', label: 'Chegou a proposta', num: true, fmt: pctN, good: v => v > time.proposta * 1.15, title: '% dos leads que receberam valor/condição ou foram além' },
        { key: 'vendas', label: 'Vendas', num: true, fmt: fmt },
        { key: 'nota', label: 'Nota da conversa', num: true, fmt: v => v == null ? '—' : v.toFixed(1), bad: v => v != null && v < 5, good: v => v != null && v >= 7, title: 'Média de cordialidade, proatividade e clareza (IA, 0–10)' },
        { key: 'quentes', label: '🔥 Quentes esperando', num: true, fmt: fmt, bad: v => v >= 5, title: 'Prioridade alta com o cliente aguardando resposta (30 dias)' },
    ], linhas, {
        sort: 'leads',
        onRow: r => drillTo(`atendimentos de ${shortName(r.vendedor)}`, c => c.vendedor_principal === r.vendedor),
        footer: { vendedor: 'Time', ...time },
    });

    renderPraticas(R, vendedores);

    mkChart('chartT1RBuckets', {
        type: 'bar',
        data: {
            labels: vendedores.map(shortName),
            datasets: T1R_FAIXAS.map(f => ({
                label: f.label,
                data: vendedores.map(v => {
                    const rows = R.filter(c => c.vendedor_principal === v);
                    return Math.round(rows.filter(c => f.test(c.tempo_1a_resposta)).length / (rows.length || 1) * 1000) / 10;
                }),
                backgroundColor: f.color,
            })),
        },
        options: {
            responsive: true, indexAxis: 'y',
            plugins: { legend: { position: 'top' }, tooltip: { callbacks: { label: ctx => `${ctx.dataset.label}: ${ctx.raw}%` } } },
            scales: { x: { stacked: true, max: 100, ticks: { callback: v => v + '%' } }, y: { stacked: true } },
        },
    });

    const media = (rows, k) => { const a = rows.filter(c => c._respondeu).map(c => c[k]); return a.length ? +(a.reduce((x, y) => x + y, 0) / a.length).toFixed(1) : 0; };
    mkChart('chartQualidade', {
        type: 'bar',
        data: {
            labels: vendedores.map(shortName),
            datasets: [
                ['score_cordialidade', 'Cordialidade', '#10b981'],
                ['score_proatividade', 'Proatividade', '#6366f1'],
                ['score_clareza', 'Clareza', '#06b6d4'],
            ].map(([k, label, color]) => ({
                label, backgroundColor: color, borderRadius: 3,
                data: vendedores.map(v => media(R.filter(c => c.vendedor_principal === v), k)),
            })),
        },
        options: { responsive: true, indexAxis: 'y', plugins: { legend: { position: 'top' } }, scales: { x: { beginAtZero: true, max: 10 } } },
    });

    // Pontos de atenção: onde o vendedor falhou em leads que valiam a pena
    const atencao = R.filter(c => c.msgs_vendedor > 0 && c.comentario_atendimento
            && (c.gargalo_cod === 'VEND_NAO_SEGUIU' || c.score_proatividade <= 3)
            && (c.prioridade === 'alta' || c.prioridade === 'media'))
        .sort((a, b) => (PRIORITY_WEIGHT[a.prioridade] - PRIORITY_WEIGHT[b.prioridade]) || (b.ultima_msg_iso || '').localeCompare(a.ultima_msg_iso || ''))
        .slice(0, 24);
    const box = document.getElementById('attentionList');
    box.innerHTML = atencao.length ? atencao.map(c => `
        <button type="button" class="attention-item" onclick="openLeadModal('${c.id}')">
            <div class="attention-head">
                <strong>${esc(shortName(c.vendedor_principal))}</strong>
                <span class="badge badge-prio-${c.prioridade}">${PRIORITY_LABELS[c.prioridade]}</span>
                <span class="cell-sub">${esc(formatDate(c.ultima_msg_iso))}</span>
            </div>
            <div class="attention-lead">${esc(c.nome)} — ${esc([c.marca !== 'N/I' ? c.marca : '', c.modelo !== 'N/I' ? c.modelo : ''].join(' ').trim() || 'moto não identificada')}</div>
            <div class="attention-text">${esc(c.comentario_atendimento)}</div>
        </button>`).join('') : '<p class="empty">Nenhum ponto de atenção no filtro atual.</p>';
}


// Hábitos que andam junto com as conversas que avançam (medido nos dados da loja).
// É correlação: clientes mais engajados também recebem mais mídia; mas a diferença é grande e consistente.
const eComprador = c => c.tipo_negocio === 'compra' || c.tipo_negocio === 'troca';
const pagtoDefinido = c => c.forma_pagto && c.forma_pagto !== 'Não identificada';
const sumiuAposVendedor = c => c.ultimo_autor === 'vendedor' && c.funil !== 'fechamento'
    && (c.prioridade === 'alta' || c.prioridade === 'media') && c.ult_msg_vendedor_iso
    && (REF - new Date(c.ult_msg_vendedor_iso)) > 2 * 86400000;

function statsPraticas(rows) {
    const resp = rows.filter(c => c._respondeu);
    const comp = resp.filter(eComprador);
    const sumiram = rows.filter(sumiuAposVendedor);
    const reat = rows.reduce((s, c) => s + (c.reativacoes || 0), 0);
    const reatResp = rows.reduce((s, c) => s + (c.reativacoes_respondidas || 0), 0);
    return {
        leads: rows.length,
        rapido: rows.length ? rows.filter(c => c.tempo_1a_resposta_util != null && c.tempo_1a_resposta_util <= 5).length / rows.length : null,
        midia: resp.length ? resp.filter(c => c.midia_humana).length / resp.length : null,
        pagto: comp.length ? comp.filter(pagtoDefinido).length / comp.length : null,
        followup: sumiram.length ? sumiram.filter(c => (c.toques_apos_cliente || 0) >= 2).length / sumiram.length : null,
        sumiram: sumiram.length,
        reatResp: reat ? reatResp / reat : null,
    };
}

function renderPraticas(R, vendedores) {
    // Evidência calculada ao vivo sobre os compradores do filtro atual
    const comp = R.filter(c => eComprador(c) && c._respondeu);
    const taxa = rows => rows.length ? Math.round(rows.filter(c => c._proposta).length / rows.length * 100) + '%' : '—';
    const reat = R.reduce((s, c) => s + (c.reativacoes || 0), 0), reatResp = R.reduce((s, c) => s + (c.reativacoes_respondidas || 0), 0);
    document.getElementById('praticasEvidencia').textContent =
        `Nos compradores deste filtro, quantos chegam a proposta: com foto/vídeo/áudio do vendedor ${taxa(comp.filter(c => c.midia_humana))} (sem: ${taxa(comp.filter(c => !c.midia_humana))}) • `
        + `pagamento definido ${taxa(comp.filter(pagtoDefinido))} (não definido: ${taxa(comp.filter(c => !pagtoDefinido(c)))}) • `
        + `resposta em até 5 min ${taxa(comp.filter(c => c.tempo_1a_resposta_util <= 5))} (mais lenta: ${taxa(comp.filter(c => c.tempo_1a_resposta_util > 5))}). `
        + (reat ? `Templates de retomada: ${Math.round(reatResp / reat * 100)}% tiveram resposta do cliente. ` : '')
        + 'É correlação, não prova de causa — mas são os hábitos das conversas que avançam.';

    const linhas = vendedores.map(v => ({ vendedor: v, ...statsPraticas(R.filter(c => c.vendedor_principal === v)) }));
    const time = statsPraticas(R.filter(c => c.vendedor_principal !== 'Sem vendedor'));
    const acima = k => v => v != null && time[k] != null && v >= time[k] * 1.15;
    const abaixo = k => v => v != null && time[k] != null && v <= time[k] * 0.85;
    renderDataTable('tblPraticas', [
        { key: 'vendedor', label: 'Vendedor', fmt: shortName },
        { key: 'rapido', label: 'Respondeu em até 5 min', num: true, fmt: pctN, good: acima('rapido'), bad: abaixo('rapido'), title: '% dos leads com 1ª resposta humana em até 5 min de horário útil' },
        { key: 'midia', label: 'Mandou foto/vídeo/áudio', num: true, fmt: pctN, good: acima('midia'), bad: abaixo('midia'), title: '% das conversas atendidas em que o vendedor mandou foto, vídeo ou áudio (não conta mensagem automática)' },
        { key: 'pagto', label: 'Descobriu o pagamento', num: true, fmt: pctN, good: acima('pagto'), bad: abaixo('pagto'), title: '% dos compradores atendidos em que ficou claro como vão pagar (financiamento, à vista, troca…)' },
        { key: 'followup', label: 'Fez follow-up quando o cliente sumiu', num: true, fmt: pctN, good: acima('followup'), bad: abaixo('followup'), title: 'Leads alta/média em que o vendedor falou por último há 2+ dias: % em que ele voltou a escrever em outro dia' },
        { key: 'sumiram', label: 'Clientes que sumiram', num: true, fmt: fmt, title: 'Leads alta/média parados há 2+ dias com o vendedor tendo falado por último' },
        { key: 'reatResp', label: 'Retomadas com resposta', num: true, fmt: pctN, title: '% dos templates de retomada (após 20h+ de silêncio) que o cliente respondeu' },
    ], linhas, {
        sort: 'sumiram',
        onRow: r => drillTo(`clientes que sumiram — ${shortName(r.vendedor)}`, c => c.vendedor_principal === r.vendedor && sumiuAposVendedor(c) && (c.toques_apos_cliente || 0) < 2),
        footer: { vendedor: 'Time', ...time },
    });
}


// ═══════════════════════════════════════════════
// MOTOS
// ═══════════════════════════════════════════════

function agruparModelos(R) {
    const g = {};
    R.forEach(c => {
        if (!c._mk) return;
        const m = g[c._mk] = g[c._mk] || { key: c._mk, leads: 0, proposta: 0, vendas: 0, estoque: 0, finRep: 0, abertos: 0, cats: {} };
        m.leads++;
        if (c._proposta) m.proposta++;
        if (c._venda) m.vendas++;
        if (c.gargalo_cod === 'SEM_ESTOQUE') m.estoque++;
        if (c.gargalo_cod === 'FIN_REPROVADO') m.finRep++;
        if (c._desfecho === 'aberto') m.abertos++;
        m.cats[c.categoria] = (m.cats[c.categoria] || 0) + 1;
    });
    return Object.values(g).map(m => ({
        ...m,
        nome: nomeModelo(m.key, false),
        marca: MODELOS[m.key]?.marca || '—',
        categoria: Object.entries(m.cats).filter(([k]) => k !== 'Não identificada').sort((a, b) => b[1] - a[1])[0]?.[0] || '—',
        taxa: m.proposta / m.leads,
    }));
}

function initProductsControls() {
    document.getElementById('modelBusca').addEventListener('input', debounce(() => renderModelTable(baseRows()), 200));
    document.getElementById('modelMin').addEventListener('change', () => renderModelTable(baseRows()));
    document.getElementById('estoqueFiltro').addEventListener('change', () => renderEstoque(baseRows()));
}

function renderEstoque(R) {
    const info = document.getElementById('estoqueInfo');
    if (!ESTOQUE.length) {
        info.textContent = 'Estoque ainda não lido. Rode o atualizar.py (ele lê mrmotos.com.br/produtos).';
        document.getElementById('tblEstoque').innerHTML = '';
        return;
    }
    const aberto = c => c.funil !== 'fechamento' && (c.prioridade === 'alta' || c.prioridade === 'media') && c._diasParado != null && c._diasParado <= 60;
    const linhas = ESTOQUE.map(it => {
        const leads = R.filter(c => c._estoque.includes(it));
        return {
            it, nome: it.nome, preco: it.preco, ano: it.ano_modelo,
            perdidos: leads.filter(c => c.gargalo_cod === 'SEM_ESTOQUE' && !c._venda).length,
            abertos: leads.filter(aberto).length,
            total: leads.length,
        };
    }).filter(l => document.getElementById('estoqueFiltro').value === 'todas' || l.total > 0);
    const perdidosTotal = R.filter(perdeuPorFaltaTemAgora).length;
    info.textContent = `${ESTOQUE.length} motos no site (lido em ${formatDate(D.estoque.lido_em)}). `
        + `${fmt(perdidosTotal)} leads que desistiram por falta da moto podem ser chamados agora: ela está no estoque. `
        + 'Clique numa moto para ver quem procurou.';
    renderDataTable('tblEstoque', [
        { key: 'nome', label: 'Moto', html: l => `<a href="${esc(l.it.url)}" target="_blank" rel="noopener" onclick="event.stopPropagation()">${esc(l.nome)} ↗</a>` },
        { key: 'preco', label: 'Preço', num: true, fmt: v => v == null ? '—' : 'R$ ' + fmt(Math.round(v)) },
        { key: 'perdidos', label: 'Perderam por falta dela', num: true, fmt: fmt, good: v => v > 0, title: 'Leads cujo motivo de perda foi "sem estoque" para este modelo: agora dá para chamar de volta' },
        { key: 'abertos', label: 'Interessados em aberto', num: true, fmt: fmt, title: 'Prioridade alta/média, não fechados, com mensagem nos últimos 60 dias' },
        { key: 'total', label: 'Procura total', num: true, fmt: fmt, title: 'Todos os leads que pediram este modelo no período do filtro' },
    ], linhas, {
        sort: 'perdidos',
        onRow: l => drillTo(`quem procurou ${l.nome}`, c => c._estoque.includes(l.it)),
    });
}

function renderProducts(R) {
    renderEstoque(R);
    const modelos = agruparModelos(R).sort((a, b) => b.leads - a.leads);
    const top = modelos.slice(0, 15);

    mkChart('chartModelOutcome', {
        type: 'bar',
        data: {
            labels: top.map(m => nomeModelo(m.key)),
            datasets: DESFECHOS.map(d => ({
                label: d.label, backgroundColor: d.color,
                data: top.map(m => R.filter(c => c._mk === m.key && c._desfecho === d.key).length),
            })),
        },
        options: {
            responsive: true, indexAxis: 'y',
            plugins: { legend: { position: 'top' } },
            scales: { x: { stacked: true, beginAtZero: true }, y: { stacked: true } },
            ...onChartClick((i, ds) => {
                const m = top[i], d = DESFECHOS[ds];
                drillTo(`${nomeModelo(m.key)} — ${d.label.toLowerCase()}`, c => c._mk === m.key && c._desfecho === d.key);
            }),
        },
    });

    renderModelTable(R);

    const est = modelos.filter(m => m.estoque).sort((a, b) => b.estoque - a.estoque).slice(0, 12);
    mkChart('chartSemEstoque', {
        type: 'bar',
        data: { labels: est.map(m => nomeModelo(m.key)), datasets: [{ data: est.map(m => m.estoque), backgroundColor: 'rgba(239,68,68,0.75)', borderRadius: 5 }] },
        options: {
            responsive: true, indexAxis: 'y', plugins: { legend: { display: false } }, scales: { x: { beginAtZero: true, ticks: { precision: 0 } } },
            ...onChartClick(i => drillTo(`${nomeModelo(est[i].key)} — perdido por falta de estoque`, c => c._mk === est[i].key, { filterBottleneck: 'SEM_ESTOQUE' })),
        },
    });

    const cats = contar(R.filter(c => c.categoria && c.categoria !== 'Não identificada' && c.categoria !== 'N/I'), c => c.categoria);
    mkChart('chartCategorias', {
        data: {
            labels: cats.map(([k]) => k),
            datasets: [
                { type: 'line', label: '% chegou a proposta', data: cats.map(([k, n]) => Math.round(R.filter(c => c.categoria === k && c._proposta).length / n * 100)),
                  borderColor: '#f59e0b', backgroundColor: '#f59e0b', yAxisID: 'y2' },
                { type: 'bar', label: 'Leads', data: cats.map(([, n]) => n), backgroundColor: 'rgba(99,102,241,0.6)', borderRadius: 5 },
            ],
        },
        options: {
            responsive: true,
            plugins: { legend: { position: 'top' } },
            scales: { y: { beginAtZero: true }, y2: { beginAtZero: true, max: 100, position: 'right', grid: { display: false }, ticks: { callback: v => v + '%' } } },
            ...onChartClick(i => drillTo(`categoria ${cats[i][0]}`, c => c.categoria === cats[i][0])),
        },
    });

    const marcas = contar(R.filter(c => c.marca && c.marca !== 'N/I'), c => c.marca).slice(0, 12);
    mkChart('chartMarcas', {
        type: 'bar',
        data: { labels: marcas.map(([k]) => k), datasets: [{ data: marcas.map(([, n]) => n), backgroundColor: PALETTE, borderRadius: 5 }] },
        options: {
            responsive: true, indexAxis: 'y', plugins: { legend: { display: false } }, scales: { x: { beginAtZero: true } },
            ...onChartClick(i => drillTo(`marca ${marcas[i][0]}`, null, { filterBrand: marcas[i][0] })),
        },
    });

    const FAIXAS_ANO = [
        ['até 2015', a => a <= 2015], ['2016–2018', a => a >= 2016 && a <= 2018], ['2019–2021', a => a >= 2019 && a <= 2021],
        ['2022–2024', a => a >= 2022 && a <= 2024], ['2025+', a => a >= 2025],
    ];
    const anoDe = c => { const m = String(c.ano || '').match(/(19|20)\d{2}/); return m ? +m[0] : null; };
    mkChart('chartAnos', {
        type: 'bar',
        data: {
            labels: FAIXAS_ANO.map(f => f[0]),
            datasets: [
                { label: 'Leads', data: FAIXAS_ANO.map(f => R.filter(c => { const a = anoDe(c); return a && f[1](a); }).length), backgroundColor: 'rgba(6,182,212,0.7)', borderRadius: 5 },
                { label: 'Chegaram a proposta', data: FAIXAS_ANO.map(f => R.filter(c => { const a = anoDe(c); return a && f[1](a) && c._proposta; }).length), backgroundColor: 'rgba(245,158,11,0.75)', borderRadius: 5 },
            ],
        },
        options: {
            responsive: true, plugins: { legend: { position: 'top' } }, scales: { y: { beginAtZero: true } },
            ...onChartClick(i => drillTo(`motos ano ${FAIXAS_ANO[i][0]}`, c => { const a = anoDe(c); return a && FAIXAS_ANO[i][1](a); })),
        },
    });
}

function renderModelTable(R) {
    const busca = document.getElementById('modelBusca').value.toLowerCase().trim();
    const min = Number(document.getElementById('modelMin').value);
    const linhas = agruparModelos(R).filter(m => m.leads >= min
        && (!busca || `${m.nome} ${m.marca} ${m.categoria}`.toLowerCase().includes(busca)));
    renderDataTable('tblModelos', [
        { key: 'nome', label: 'Modelo' },
        { key: 'marca', label: 'Marca' },
        { key: 'categoria', label: 'Categoria' },
        { key: 'leads', label: 'Leads', num: true, fmt: fmt },
        { key: 'taxa', label: 'Chegou a proposta', num: true, fmt: pctN, good: v => v >= 0.5, title: '% dos leads do modelo que receberam valor/condição ou foram além' },
        { key: 'vendas', label: 'Vendas', num: true, fmt: fmt, good: v => v > 0 },
        { key: 'estoque', label: 'Perdidos sem estoque', num: true, fmt: fmt, bad: v => v >= 3 },
        { key: 'finRep', label: 'Crédito reprovado', num: true, fmt: fmt },
        { key: 'abertos', label: 'Em aberto (alta/média)', num: true, fmt: fmt, title: 'Leads com prioridade alta/média e atividade nos últimos 30 dias' },
    ], linhas, { sort: 'leads', onRow: m => drillTo(`modelo ${nomeModelo(m.key)}`, c => c._mk === m.key) });
}


// ═══════════════════════════════════════════════
// FUNIL & GARGALOS
// ═══════════════════════════════════════════════

function renderBottlenecks(R) {
    // Funil cumulativo: quem chegou em cada etapa ou além
    const etapas = FUNNEL_ORDER.slice(1);
    const chegou = s => R.filter(c => STAGE_IDX[c.funil] >= STAGE_IDX[s]).length;
    const total = R.length || 1;
    const semAt = R.filter(c => c.funil === 'sem_atendimento').length;
    let anterior = R.length - semAt;
    let html = `<div class="funnel-stage funnel-head" data-stage=""><span class="funnel-stage-label">Leads</span>
        <div class="funnel-track"><div class="funnel-stage-bar" style="width:calc(100% - 64px);background:#334155"></div><span class="funnel-stage-value">${fmt(R.length)}</span></div>
        <span class="funnel-stage-pct">${semAt ? `${fmt(semAt)} sem atendimento` : ''}</span></div>`;
    etapas.forEach((s, i) => {
        const n = chegou(s);
        const conv = i === 0 ? null : (anterior ? Math.round(n / anterior * 100) : 0);
        html += `<button type="button" class="funnel-stage" data-stage="${s}" title="Clique para ver quem parou em ${FUNNEL_LABELS[s]}">
            <span class="funnel-stage-label">${FUNNEL_LABELS[s]}</span>
            <div class="funnel-track"><div class="funnel-stage-bar" style="width:calc((100% - 64px) * ${(n / total).toFixed(4)});background:${FUNNEL_COLORS[s]}"></div>
                <span class="funnel-stage-value">${fmt(n)}</span></div>
            <span class="funnel-stage-pct">${pct(n, total)}${conv == null ? '' : ` <small>(${conv}% da etapa anterior)</small>`}</span>
        </button>`;
        anterior = n;
    });
    const fv = document.getElementById('funnelVisual');
    fv.innerHTML = html;
    fv.querySelectorAll('button.funnel-stage').forEach(b => b.addEventListener('click', () =>
        drillTo(`leads parados em ${FUNNEL_LABELS[b.dataset.stage]}`, null, { filterFunnel: b.dataset.stage })));

    const perdas = R.filter(c => c.gargalo_cod !== 'VENDA_FECHADA');
    const motivos = contar(perdas, c => c.gargalo_cod);
    mkChart('chartMotivos', {
        type: 'bar',
        data: {
            labels: motivos.map(([k]) => BOTTLENECK_LABELS[k] || k),
            datasets: [{
                data: motivos.map(([, n]) => n), borderRadius: 5,
                backgroundColor: motivos.map(([k]) => MOTIVOS_SILENCIO.has(k) ? '#64748b' : MOTIVOS_DINHEIRO.has(k) ? '#f59e0b' : k === 'SEM_ESTOQUE' ? '#ef4444' : '#a855f7'),
            }],
        },
        options: {
            responsive: true, indexAxis: 'y',
            plugins: { legend: { display: false }, tooltip: { callbacks: { label: ctx => `${fmt(ctx.raw)} leads (${pct(ctx.raw, perdas.length)})` } } },
            scales: { x: { beginAtZero: true } },
            ...onChartClick(i => drillTo(`motivo: ${BOTTLENECK_LABELS[motivos[i][0]] || motivos[i][0]}`, null, { filterBottleneck: motivos[i][0] })),
        },
    });

    const topMotivos = motivos.slice(0, 10);
    mkChart('chartMotivoEtapa', {
        type: 'bar',
        data: {
            labels: topMotivos.map(([k]) => BOTTLENECK_LABELS[k] || k),
            datasets: FUNNEL_ORDER.filter(s => s !== 'fechamento').map(s => ({
                label: FUNNEL_LABELS[s], backgroundColor: FUNNEL_COLORS[s],
                data: topMotivos.map(([k]) => perdas.filter(c => c.gargalo_cod === k && c.funil === s).length),
            })),
        },
        options: {
            responsive: true, indexAxis: 'y',
            plugins: { legend: { position: 'top' } },
            scales: { x: { stacked: true, beginAtZero: true }, y: { stacked: true } },
            ...onChartClick((i, ds) => {
                const k = topMotivos[i][0], s = FUNNEL_ORDER.filter(x => x !== 'fechamento')[ds];
                drillTo(`${BOTTLENECK_LABELS[k]} em ${FUNNEL_LABELS[s]}`, null, { filterBottleneck: k, filterFunnel: s });
            }),
        },
    });

    renderMotivoVendedor(R, motivos.map(([k]) => k));

    const fin = R.filter(c => c.fin_tentou);
    const finGrupos = [
        ['Aprovado', c => c.fin_aprovado === true, '#10b981'],
        ['Reprovado', c => c.fin_aprovado === false, '#ef4444'],
        ['Em análise / sem retorno', c => c.fin_aprovado == null, '#64748b'],
    ];
    mkChart('chartFinanciamento', {
        type: 'doughnut',
        data: { labels: finGrupos.map(g => g[0]), datasets: [{ data: finGrupos.map(g => fin.filter(g[1]).length), backgroundColor: finGrupos.map(g => g[2]) }] },
        options: {
            responsive: true, cutout: '55%', plugins: { legend: { position: 'right' } },
            ...onChartClick(i => drillTo(`financiamento: ${finGrupos[i][0].toLowerCase()}`, c => c.fin_tentou && finGrupos[i][1](c))),
        },
    });

    const pag = contar(R.filter(c => c.forma_pagto && c.forma_pagto !== 'Não identificada'), c => c.forma_pagto);
    mkChart('chartPagamento', {
        type: 'bar',
        data: { labels: pag.map(([k]) => k), datasets: [{ data: pag.map(([, n]) => n), backgroundColor: PALETTE, borderRadius: 5 }] },
        options: {
            responsive: true, indexAxis: 'y', plugins: { legend: { display: false } }, scales: { x: { beginAtZero: true } },
            ...onChartClick(i => drillTo(`pagamento: ${pag[i][0]}`, c => c.forma_pagto === pag[i][0])),
        },
    });
}

function renderMotivoVendedor(R, motivos) {
    const vendedores = contar(R.filter(c => c.vendedor_principal !== 'Sem vendedor'), c => c.vendedor_principal).slice(0, 8).map(([v]) => v);
    const tbl = document.getElementById('tblMotivoVendedor');
    const tot = Object.fromEntries(vendedores.map(v => [v, R.filter(c => c.vendedor_principal === v).length]));
    let html = '<thead><tr><th>Motivo</th>' + vendedores.map(v => `<th class="num">${esc(shortName(v))}</th>`).join('') + '</tr></thead><tbody>';
    motivos.forEach(k => {
        html += `<tr><td>${esc(BOTTLENECK_LABELS[k] || k)}</td>` + vendedores.map(v => {
            const n = R.filter(c => c.vendedor_principal === v && c.gargalo_cod === k).length;
            const p = tot[v] ? n / tot[v] : 0;
            return `<td class="num heat" style="background:rgba(239,68,68,${Math.min(0.85, p * 2.2).toFixed(2)})"
                data-v="${esc(v)}" data-k="${k}" title="${fmt(n)} de ${fmt(tot[v])} leads">${n ? pctN(p) : '—'}</td>`;
        }).join('') + '</tr>';
    });
    tbl.innerHTML = html + '</tbody>';
    tbl.querySelectorAll('td.heat').forEach(td => td.addEventListener('click', () =>
        drillTo(`${BOTTLENECK_LABELS[td.dataset.k]} — ${shortName(td.dataset.v)}`, c => c.vendedor_principal === td.dataset.v, { filterBottleneck: td.dataset.k })));
}


// ═══════════════════════════════════════════════
// TABELA GENÉRICA ORDENÁVEL
// ═══════════════════════════════════════════════

const tableState = {};

function renderDataTable(id, cols, rows, opts = {}) {
    const st = tableState[id] = tableState[id] || { sort: opts.sort, dir: 'desc' };
    const tbl = document.getElementById(id);
    const sorted = [...rows].sort((a, b) => {
        const va = a[st.sort], vb = b[st.sort];
        if (va == null && vb == null) return 0;
        if (va == null) return 1;
        if (vb == null) return -1;
        const r = typeof va === 'string' ? va.localeCompare(vb) : va - vb;
        return st.dir === 'asc' ? r : -r;
    });
    const cell = (col, r) => {
        if (col.html) return `<td class="${col.num ? 'num' : ''}">${col.html(r)}</td>`;  // col.html escapa por conta própria
        const v = r[col.key];
        const cls = [col.num ? 'num' : '', col.bad && col.bad(v) ? 'cell-bad' : '', col.good && col.good(v) ? 'cell-good' : ''].filter(Boolean).join(' ');
        return `<td class="${cls}">${esc(col.fmt ? col.fmt(v) : (v ?? '—'))}</td>`;
    };
    let html = '<thead><tr>' + cols.map(c => `<th class="sortable ${c.num ? 'num' : ''} ${st.sort === c.key ? 'sort-' + st.dir : ''}"
        data-key="${c.key}" ${c.title ? `title="${esc(c.title)}"` : ''}>${esc(c.label)}</th>`).join('') + '</tr></thead><tbody>';
    html += sorted.length ? sorted.map((r, i) => `<tr data-i="${i}" class="${opts.onRow ? 'clickable' : ''}">${cols.map(c => cell(c, r)).join('')}</tr>`).join('')
        : `<tr><td colspan="${cols.length}" class="empty">Sem dados no filtro atual.</td></tr>`;
    html += '</tbody>';
    if (opts.footer) html += '<tfoot><tr>' + cols.map(c => cell({ ...c, bad: null, good: null }, opts.footer)).join('') + '</tr></tfoot>';
    tbl.innerHTML = html;

    tbl.querySelectorAll('th.sortable').forEach(th => th.addEventListener('click', () => {
        st.dir = st.sort === th.dataset.key && st.dir === 'desc' ? 'asc' : 'desc';
        st.sort = th.dataset.key;
        renderDataTable(id, cols, rows, opts);
    }));
    if (opts.onRow) tbl.querySelectorAll('tbody tr.clickable').forEach(tr =>
        tr.addEventListener('click', () => opts.onRow(sorted[tr.dataset.i])));
}


// ═══════════════════════════════════════════════
// EXPLORAR LEADS
// ═══════════════════════════════════════════════

const LEAD_FILTER_IDS = ['filterFunnel', 'filterBottleneck', 'filterBrand', 'filterUrgency', 'filterSentiment', 'filterStatus', 'filterPriority'];

function initLeads() {
    populateFilter('filterBottleneck', getUnique(D.conversas, 'gargalo_cod').map(v => ({ value: v, label: BOTTLENECK_LABELS[v] || v })));
    populateFilter('filterBrand', getUnique(D.conversas, 'marca').filter(v => v !== 'N/I'));

    LEAD_FILTER_IDS.forEach(id => document.getElementById(id).addEventListener('change', applyFilters));
    document.getElementById('filterSearch').addEventListener('input', debounce(applyFilters, 300));

    document.querySelectorAll('#leadsTable th.sortable').forEach(th => {
        th.addEventListener('click', () => {
            const field = th.dataset.sort;
            if (sortField === field) {
                sortDir = sortDir === 'asc' ? 'desc' : 'asc';
            } else {
                sortField = field;
                sortDir = 'desc';
            }
            document.querySelectorAll('#leadsTable th').forEach(h => h.classList.remove('sort-asc', 'sort-desc'));
            th.classList.add(sortDir === 'asc' ? 'sort-asc' : 'sort-desc');
            applyFilters();
        });
    });

    document.getElementById('leadsTableBody').addEventListener('click', onLeadActionClick);
    document.getElementById('btnConfigChatguru').addEventListener('click', () => configureChatguru());
    document.getElementById('btnClearFilters').addEventListener('click', clearFilters);
    document.getElementById('btnExportCSV').addEventListener('click', exportCSV);
}

function initModal() {
    document.getElementById('btnCloseModal').addEventListener('click', closeLeadModal);
    const modalEl = document.getElementById('leadModal');
    modalEl.addEventListener('click', e => { if (e.target === modalEl) closeLeadModal(); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape') closeLeadModal(); });
    document.getElementById('mLinkChatguru').addEventListener('click', onLeadActionClick);
    document.getElementById('mCopyPhone').addEventListener('click', onLeadActionClick);
}

function resetLeadFilters() {
    LEAD_FILTER_IDS.forEach(id => { document.getElementById(id).value = ''; });
    document.getElementById('filterSearch').value = '';
}

function applyFilters() {
    const v = id => document.getElementById(id).value;
    const funnel = v('filterFunnel'), bottleneck = v('filterBottleneck'), brand = v('filterBrand');
    const urgency = v('filterUrgency'), sentiment = v('filterSentiment'), status = v('filterStatus'), priority = v('filterPriority');
    const search = v('filterSearch').toLowerCase().trim();
    const searchDigits = search.replace(/\D/g, '');

    filteredLeads = baseRows().filter(c => {
        if (drill && !drill.fn(c)) return false;
        if (funnel && c.funil !== funnel) return false;
        if (bottleneck && c.gargalo_cod !== bottleneck) return false;
        if (brand && c.marca !== brand) return false;
        if (urgency && c.urgencia !== urgency) return false;
        if (sentiment && c.sentimento !== sentiment) return false;
        if (status && c.ultimo_autor !== status) return false;
        if (priority && c.prioridade !== priority) return false;
        if (search) {
            const hay = (c.nome + ' ' + c.modelo + ' ' + c.marca + ' ' + c.telefone + ' ' + c.localizacao + ' ' + c.vendedor_principal + ' ' + c.resumo).toLowerCase();
            // Busca por telefone ignora formatação: "62 99999" acha "+55 (62) 99999..."
            const phoneHit = searchDigits.length >= 4 && (c.whatsapp || '').includes(searchDigits);
            if (!hay.includes(search) && !phoneHit) return false;
        }
        return true;
    });

    if (sortField) {
        filteredLeads.sort((a, b) => {
            let va = a[sortField], vb = b[sortField];
            if (va == null) va = sortDir === 'asc' ? Infinity : -Infinity;
            if (vb == null) vb = sortDir === 'asc' ? Infinity : -Infinity;
            if (typeof va === 'string') return sortDir === 'asc' ? va.localeCompare(vb) : vb.localeCompare(va);
            return sortDir === 'asc' ? va - vb : vb - va;
        });
    }

    currentPage = 1;
    renderDrillBar();
    renderTable();
    renderPagination();
}

function renderTable() {
    const tbody = document.getElementById('leadsTableBody');
    const start = (currentPage - 1) * PAGE_SIZE;
    const slice = filteredLeads.slice(start, start + PAGE_SIZE);

    document.getElementById('resultsCount').textContent = `${fmt(filteredLeads.length)} resultados`;

    tbody.innerHTML = slice.length ? slice.map(c => {
        const scoreDotClass = c.score_geral >= 7 ? 'high' : c.score_geral >= 5 ? 'mid' : 'low';
        const urgClass = urgencyClass(c.urgencia);
        const veiculo = c.marca !== 'N/I' ? `${c.marca} ${c.modelo}` : c.modelo;
        const retomar = c.prioridade === 'alta'
            ? `<span class="priority-tag" title="${esc(c.proximo_passo || '')}">🔥 retomar</span>` : '';
        const aguardando = c.ultimo_autor === 'lead'
            ? `<span class="waiting-tag" title="Última mensagem foi do cliente">⏳ aguardando vendedor</span>` : '';
        const anoStr = c.ano && c.ano !== 'N/I' ? ` <span class="cell-sub">(${esc(c.ano)})</span>` : '';

        return `<tr onclick="openLeadModal('${c.id}')" title="Clique para ver a Ficha Completa do Lead">
            <td class="cell-date">
                <div>${esc(formatDate(c.primeira_msg_iso))}</div>
                <div class="cell-sub" title="Última mensagem: ${esc(c.ultima_msg || '—')}">últ. ${esc(timeAgo(c.ultima_msg_iso))}</div>
            </td>
            <td>
                <div><strong>${esc(c.nome)}</strong></div>
                <div class="cell-phone">
                    <span>${esc(c.telefone)}</span>
                    <button class="btn-icon" data-action="copy" data-id="${c.id}" title="Copiar telefone">📋</button>
                </div>
                ${retomar}${aguardando}${tagEstoque(c)}
            </td>
            <td><span class="cell-loc">📍 ${esc(c.localizacao)}</span></td>
            <td><strong>${esc(veiculo)}</strong>${anoStr}</td>
            <td><span class="badge badge-funnel-${c.funil}">${FUNNEL_LABELS[c.funil] || c.funil}</span></td>
            <td><span class="badge badge-gargalo">${BOTTLENECK_LABELS[c.gargalo_cod] || c.gargalo_cod}</span></td>
            <td><span class="badge ${urgClass}">${esc(c.urgencia)}</span></td>
            <td><div class="score-cell"><span class="score-dot ${scoreDotClass}"></span>${c.score_geral}</div></td>
            <td>${esc(shortName(c.vendedor_principal))}</td>
            <td>${esc(c.canal)}</td>
            <td class="cell-actions">
                <a class="btn-icon btn-chatguru" data-action="chatguru" data-id="${c.id}" href="${esc(chatguruUrl(c.id) || '#')}" target="_blank" rel="noopener" title="Abrir conversa no ChatGuru">💬</a>
                <a class="btn-icon btn-whatsapp" href="${whatsappUrl(c)}" target="_blank" rel="noopener" onclick="event.stopPropagation()" title="Abrir no WhatsApp">📱</a>
                <button class="btn-view-lead" onclick="event.stopPropagation(); openLeadModal('${c.id}')">Ficha</button>
            </td>
        </tr>`;
    }).join('') : '<tr><td colspan="11" class="empty">Nenhum lead com esses filtros.</td></tr>';
}

function openLeadModal(leadId) {
    const c = D.conversas.find(conv => conv.id === leadId);
    if (!c) return;
    modalLeadId = c.id;

    document.getElementById('mAvatar').textContent = (c.nome || 'L').charAt(0).toUpperCase();
    document.getElementById('mNome').textContent = c.nome;
    document.getElementById('mMeta').textContent = `Chat ID: ${c.id} • 1º contato ${c.primeira_msg || '—'} • Última mensagem ${c.ultima_msg || '—'} (${c.ultimo_autor === 'lead' ? 'do cliente' : 'do vendedor'})`;
    const cg = document.getElementById('mLinkChatguru');
    cg.href = chatguruUrl(c.id) || '#';
    cg.dataset.id = c.id;
    cg.dataset.action = 'chatguru';
    document.getElementById('mLinkWhatsapp').href = whatsappUrl(c);
    const cp = document.getElementById('mCopyPhone');
    cp.dataset.id = c.id;
    cp.dataset.action = 'copy';

    const bFunil = document.getElementById('mBadgeFunil');
    bFunil.className = `badge badge-funnel-${c.funil}`;
    bFunil.textContent = FUNNEL_LABELS[c.funil] || c.funil;

    const bUrg = document.getElementById('mBadgeUrgencia');
    bUrg.className = `badge ${urgencyClass(c.urgencia)}`;
    bUrg.textContent = 'Urgência: ' + c.urgencia;

    const set = (id, v) => { document.getElementById(id).textContent = v; };
    set('mTelefone', c.telefone);
    set('mLocalizacao', c.localizacao);
    set('mUrgencia', c.urgencia);
    set('mSentimento', c.sentimento);
    set('mCanal', c.canal);
    set('mMarca', c.marca);
    set('mModelo', c.modelo);
    set('mAno', c.ano);
    set('mCategoria', c.categoria);
    set('mFormaPagto', c.forma_pagto);
    set('mFunil', FUNNEL_LABELS[c.funil] || c.funil);
    set('mGargalo', `${c.gargalo_desc} (${BOTTLENECK_LABELS[c.gargalo_cod] || c.gargalo_cod})`);
    let finStatus = 'Não solicitou financiamento';
    if (c.fin_tentou) {
        finStatus = c.fin_aprovado === true ? 'Aprovado ✅' : c.fin_aprovado === false ? 'Reprovado ❌' : 'Pendente / Em análise ⏳';
    }
    set('mFinStatus', finStatus);
    set('mDuracao', `${c.duracao_dias} dia(s) (${c.primeira_msg || ''} a ${c.ultima_msg || ''})`);
    set('mMsgs', `${c.total_msgs} mensagens (${c.msgs_lead} do cliente, ${c.msgs_vendedor} do vendedor)`);

    set('mVendedor', c.vendedor_principal + (c.vendedores.length > 1 ? ` (+ ${c.vendedores.slice(1).join(', ')})` : ''));
    const scoreEl = document.getElementById('mScoreGeral');
    scoreEl.textContent = `${c.score_geral} / 10`;
    scoreEl.style.background = c.score_geral >= 7 ? '#10b981' : c.score_geral >= 5 ? '#f59e0b' : '#ef4444';

    set('mT1RVal', c.tempo_1a_resposta != null ? formatMinutes(c.tempo_1a_resposta) : 'Sem resposta');
    [['Tempo', 'score_tempo'], ['Cordialidade', 'score_cordialidade'], ['Proatividade', 'score_proatividade'], ['Clareza', 'score_clareza']].forEach(([nome, k]) => {
        set('mScore' + nome, `${c[k]}/10`);
        document.getElementById('bar' + nome).style.width = `${Math.min(100, c[k] * 10)}%`;
    });

    set('mResumo', c.resumo || 'Sem resumo disponível.');
    document.getElementById('mIaExtra').style.display = c.fonte === 'ia' ? '' : 'none';
    set('mProximoPasso', c.proximo_passo || '—');
    set('mComentario', c.comentario_atendimento || '—');
    set('mFonte', c.fonte === 'ia'
        ? `Classificado por IA • prioridade de retomada: ${PRIORITY_LABELS[c.prioridade] || '—'}`
        : 'Classificado por regras de palavras-chave (sem análise de IA)');
    set('mCidadeLead', c.cidade_lead || '—');
    set('mTipoNegocio', TIPO_NEGOCIO_LABELS[c.tipo_negocio] || '—');

    document.getElementById('leadModal').style.display = 'flex';
    document.body.style.overflow = 'hidden';
    document.getElementById('btnCloseModal').focus();
    renderConversa(c);
    renderEstoqueFicha(c);
}

function renderEstoqueFicha(c) {
    const box = document.getElementById('mEstoqueBox');
    const exatas = c._estoque, alternativas = alternativasEstoque(c);
    const itens = exatas.length ? exatas : alternativas;
    box.hidden = !itens.length;
    if (!itens.length) return;
    document.getElementById('mEstoqueTitulo').textContent = exatas.length
        ? `A moto que ${c.nome.split(' ')[0]} procurou está no estoque`
        : `Não temos a moto pedida — parecidas no estoque (${c.categoria})`;
    document.getElementById('mEstoque').innerHTML = itens.map(it => `
        <a class="estoque-item" href="${esc(it.url)}" target="_blank" rel="noopener">
            ${it.imagem ? `<img src="${esc(it.imagem)}" alt="" loading="lazy">` : ''}
            <span class="estoque-nome">${esc(it.nome)}</span>
            <span class="estoque-preco">${esc(it.preco_texto)}</span>
        </a>`).join('');
}

// mensagens.js (~5 MB) só é baixado na primeira vez que alguém abre uma ficha
let mensagensPromise = null;
let modalLeadId = null;

function carregarMensagens() {
    if (window.MENSAGENS) return Promise.resolve();
    if (!mensagensPromise) {
        mensagensPromise = new Promise((resolve, reject) => {
            const s = document.createElement('script');
            s.src = 'mensagens.js';
            s.onload = resolve;
            s.onerror = () => { mensagensPromise = null; reject(); };
            document.head.appendChild(s);
        });
    }
    return mensagensPromise;
}

function renderConversa(c) {
    const box = document.getElementById('mConversa');
    const info = document.getElementById('mConvInfo');
    box.innerHTML = '<p class="empty">Carregando conversa…</p>';
    info.textContent = '';
    carregarMensagens().then(() => {
        if (modalLeadId !== c.id) return;  // outra ficha foi aberta enquanto carregava
        const msgs = (window.MENSAGENS || {})[c.id] || [];
        const audios = msgs.filter(m => m[4]).length;
        info.textContent = `${msgs.length} mensagens${audios ? ` • ${audios} áudio(s) transcrito(s)` : ''}`;
        box.innerHTML = msgs.length ? msgs.map(([quando, autor, tipo, texto, transcrito, erro]) => {
            const lado = autor ? 'msg-vendedor' : 'msg-cliente';
            const etiqueta = transcrito ? '🎙️ áudio transcrito' : tipo;
            return `<div class="msg ${lado}${tipo === 'mensagem automática' ? ' msg-auto' : ''}">
                <div class="msg-head"><strong>${esc(autor ? shortName(autor) : c.nome)}</strong> <span>${esc(quando)}</span>
                    ${etiqueta ? `<span class="msg-tag">${esc(etiqueta)}</span>` : ''}${erro ? '<span class="msg-tag msg-erro">não entregue</span>' : ''}</div>
                ${texto ? `<div class="msg-text">${esc(texto)}</div>` : ''}
            </div>`;
        }).join('') : '<p class="empty">Sem mensagens para esta conversa.</p>';
        box.scrollTop = box.scrollHeight;  // abre no fim: o que aconteceu por último
    }).catch(() => {
        box.innerHTML = '<p class="empty">Não foi possível carregar as conversas (arquivo mensagens.js ausente). Rode o atualizar.py.</p>';
    });
}

function closeLeadModal() {
    document.getElementById('leadModal').style.display = 'none';
    document.body.style.overflow = 'auto';
}

window.openLeadModal = openLeadModal;
window.closeLeadModal = closeLeadModal;

function renderPagination() {
    const totalPages = Math.ceil(filteredLeads.length / PAGE_SIZE);
    renderPager('pagination', currentPage, totalPages, goToPage);
}

function renderPager(id, current, totalPages, onGo) {
    const pag = document.getElementById(id);
    if (totalPages <= 1) { pag.innerHTML = ''; return; }
    const maxButtons = 7;
    let startPage = Math.max(1, current - Math.floor(maxButtons / 2));
    const endPage = Math.min(totalPages, startPage + maxButtons - 1);
    if (endPage - startPage < maxButtons - 1) startPage = Math.max(1, endPage - maxButtons + 1);

    const pages = [];
    if (startPage > 1) { pages.push(1); if (startPage > 2) pages.push('…'); }
    for (let i = startPage; i <= endPage; i++) pages.push(i);
    if (endPage < totalPages) { if (endPage < totalPages - 1) pages.push('…'); pages.push(totalPages); }

    pag.innerHTML = pages.map(p => p === '…' ? '<button disabled>…</button>'
        : `<button data-p="${p}" class="${p === current ? 'active' : ''}">${p}</button>`).join('');
    pag.querySelectorAll('button[data-p]').forEach(b => b.addEventListener('click', () => onGo(+b.dataset.p)));
}

function goToPage(page) {
    currentPage = page;
    renderTable();
    renderPagination();
    document.querySelector('#content-leads .table-wrapper').scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function exportCSV() {
    const headers = ['Primeiro contato', 'Ultima mensagem', 'Aguardando', 'Nome', 'Telefone', 'Link ChatGuru', 'Link WhatsApp', 'Localizacao', 'Marca', 'Modelo', 'Ano', 'Categoria', 'Funil', 'Gargalo', 'Score', 'Vendedor', 'Canal', 'FormaPagto', 'T1R_min', 'TotalMsgs', 'Urgencia', 'Sentimento', 'Resumo', 'Prioridade retomada', 'Proximo passo', 'Classificacao', 'Chat ID'];
    const rows = filteredLeads.map(c => [
        c.primeira_msg, c.ultima_msg,
        c.ultimo_autor === 'lead' ? 'Vendedor' : c.ultimo_autor === 'vendedor' ? 'Lead' : '',
        c.nome, c.telefone, chatguruUrl(c.id), whatsappUrl(c), c.localizacao,
        c.marca, c.modelo, c.ano, c.categoria, FUNNEL_LABELS[c.funil] || c.funil,
        BOTTLENECK_LABELS[c.gargalo_cod] || c.gargalo_cod, c.score_geral, c.vendedor_principal, c.canal,
        c.forma_pagto, c.tempo_1a_resposta ?? '', c.total_msgs,
        c.urgencia, c.sentimento, c.resumo, PRIORITY_LABELS[c.prioridade] || '', c.proximo_passo || '',
        c.fonte === 'ia' ? 'IA' : 'Regras', c.id,
    ].map(csvCell));

    baixarCSV([headers.join(';'), ...rows.map(r => r.join(';'))], 'leads_analise_mr_motos.csv');
}


// ═══════════════════════════════════════════════
// LINKS (ChatGuru / WhatsApp)
// ═══════════════════════════════════════════════

function getChatguruTemplate() {
    try {
        return localStorage.getItem(CHATGURU_STORAGE_KEY) || CHATGURU_URL_TEMPLATE_PADRAO;
    } catch (e) {
        return CHATGURU_URL_TEMPLATE_PADRAO;
    }
}

function chatguruUrl(id) {
    const tpl = getChatguruTemplate();
    return tpl ? tpl.replace('{id}', encodeURIComponent(id)) : '';
}

// Pede o link de qualquer conversa do ChatGuru e troca o Chat_ID (24 hex) por {id}
function configureChatguru() {
    const atual = getChatguruTemplate();
    const input = prompt(
        'Cole o link de QUALQUER conversa aberta no ChatGuru (copie da barra de endereço).\n' +
        'O painel troca o ID daquela conversa pelo de cada lead.\n\n' +
        'Também aceita um modelo com {id}. Deixe vazio para voltar ao padrão.',
        atual
    );
    if (input == null) return false;
    const url = input.trim();
    if (!url) {
        try { localStorage.removeItem(CHATGURU_STORAGE_KEY); } catch (e) {}
        renderTable();
        return false;
    }
    let tpl = url;
    if (!tpl.includes('{id}')) {
        const ids = tpl.match(/[0-9a-f]{24}/gi);
        if (!ids) {
            alert('Não encontrei o ID da conversa nesse link. Abra uma conversa no ChatGuru e copie o endereço completo.');
            return false;
        }
        const last = ids[ids.length - 1];
        const pos = tpl.lastIndexOf(last);
        tpl = tpl.slice(0, pos) + '{id}' + tpl.slice(pos + last.length);
    }
    try {
        localStorage.setItem(CHATGURU_STORAGE_KEY, tpl);
    } catch (e) {
        alert('Não foi possível salvar no navegador. Defina CHATGURU_URL_TEMPLATE_PADRAO no app.js.');
        return false;
    }
    renderTable();
    return true;
}

function whatsappUrl(c) {
    return c.whatsapp ? `https://wa.me/${c.whatsapp}` : '#';
}

function onLeadActionClick(e) {
    const el = e.target.closest('[data-action]');
    if (!el) return;
    e.stopPropagation();
    const c = D.conversas.find(conv => conv.id === el.dataset.id);
    if (!c) return;
    if (el.dataset.action === 'chatguru') {
        if (!getChatguruTemplate()) {
            e.preventDefault();
            if (configureChatguru()) window.open(chatguruUrl(c.id), '_blank', 'noopener');
        }
    } else if (el.dataset.action === 'copy') {
        copyText(c.telefone, el);
    }
}

function copyText(text, el) {
    const done = () => {
        const old = el.textContent;
        el.textContent = '✔';
        setTimeout(() => { el.textContent = old; }, 1200);
    };
    if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(text).then(done, () => fallbackCopy(text, done));
    } else {
        fallbackCopy(text, done);
    }
}

function fallbackCopy(text, done) {
    const ta = document.createElement('textarea');
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand('copy'); done(); } catch (e) {}
    ta.remove();
}

function clearFilters() {
    resetLeadFilters();
    drill = null;
    applyFilters();
}


// ═══════════════════════════════════════════════
// UTILITÁRIOS
// ═══════════════════════════════════════════════

// [[chave, quantidade], ...] do maior para o menor
function contar(rows, keyFn) {
    const m = new Map();
    rows.forEach(r => { const k = keyFn(r); if (k != null && k !== '') m.set(k, (m.get(k) || 0) + 1); });
    return [...m.entries()].sort((a, b) => b[1] - a[1]);
}

function pct(n, total) {
    return total ? Math.round(n / total * 100) + '%' : '—';
}

function pctN(v) {
    return v == null ? '—' : Math.round(v * 100) + '%';
}

function formatDia(iso) {
    if (!iso) return '—';
    const [y, m, d] = iso.slice(0, 10).split('-');
    return `${d}/${m}/${y}`;
}

function formatDate(iso) {
    if (!iso) return '—';
    const [d, t] = iso.split('T');
    const [y, m, day] = d.split('-');
    return `${day}/${m}/${y.slice(2)} ${t || ''}`.trim();
}

// Tempo relativo à data da exportação (não ao "hoje" de quem abre o painel)
function timeAgo(iso) {
    if (!iso) return '—';
    const days = Math.floor((REF - new Date(iso)) / 86400000);
    if (days <= 0) return 'hoje';
    if (days === 1) return 'há 1 dia';
    return `há ${days} dias`;
}

function urgencyClass(u) {
    return 'badge-urgency-' + (u || 'baixa').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/ /g, '-');
}

function csvCell(v) {
    if (v == null) return '';
    const s = String(v);
    return /[;"\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

function median(arr) {
    const s = [...arr].sort((a, b) => a - b);
    const mid = Math.floor(s.length / 2);
    return s.length % 2 ? s[mid] : (s[mid - 1] + s[mid]) / 2;
}

function fmt(n) {
    if (n == null) return '—';
    return n.toLocaleString('pt-BR');
}

function formatMinutes(min) {
    if (min == null || min < 0) return '—';
    const total = Math.round(min);  // arredonda antes de dividir: evita "12h60"
    if (total < 60) return total + 'min';
    if (total >= 1440) {
        const dias = (total / 1440).toFixed(1).replace('.', ',').replace(',0', '');
        return dias + (dias === '1' ? ' dia' : ' dias');
    }
    const h = Math.floor(total / 60);
    const m = total % 60;
    return h + 'h' + (m > 0 ? m.toString().padStart(2, '0') : '');
}

function shortName(name) {
    if (!name) return '—';
    return name
        .replace('Supervisão de Vendas - ', '')
        .replace(' - Consultor de Vendas', '')
        .replace('Consultor de Vendas - ', '')
        .replace(' - Consultora de Vendas MR Motos', '')
        .replace(' Vendedor', '')
        .replace('Marcelo - Análise de Chats por IA', 'Marcelo (IA)')
        .trim();
}

function esc(str) {
    if (str == null || str === '') return '';
    const div = document.createElement('div');
    div.textContent = String(str);
    return div.innerHTML;
}

function getUnique(arr, field) {
    return [...new Set(arr.map(item => item[field]))].filter(Boolean).sort();
}

function populateFilter(selectId, values) {
    const sel = document.getElementById(selectId);
    values.forEach(v => {
        const opt = document.createElement('option');
        if (typeof v === 'object') {
            opt.value = v.value;
            opt.textContent = v.label;
        } else {
            opt.value = v;
            opt.textContent = v;
        }
        sel.appendChild(opt);
    });
}

function debounce(fn, delay) {
    let timer;
    return (...args) => {
        clearTimeout(timer);
        timer = setTimeout(() => fn(...args), delay);
    };
}
