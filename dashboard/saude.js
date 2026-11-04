// Tela de Saúde (spec 016, item 1): só o gerente. Lê GET /api/saude/geral, que junta Painel, Backup do Drive,
// Dossiê, IG Intel e site. Enquanto a tela está aberta, atualiza a cada minuto. Texto que veio do servidor entra
// sempre por textContent (nunca innerHTML).
const SAUDE_INTERVALO = 60 * 1000;
const SAUDE_ROTULO = { verde: 'Em dia', amarelo: 'Atrasado', vermelho: 'Com erro' };
let saudeTimer = null, saudePedido = null;

function saudeEl(tag, classe, texto) {
    const el = document.createElement(tag);
    if (classe) el.className = classe;
    if (texto !== undefined && texto !== null) el.textContent = texto;
    return el;
}

function saudeQuando(iso) {
    if (!iso) return null;
    const d = new Date(iso);
    if (isNaN(d)) return null;
    const min = Math.round((Date.now() - d) / 60000);
    if (min < 1) return 'agora';
    if (min < 60) return `há ${min} min`;
    if (min < 48 * 60) return `há ${Math.round(min / 60)} h`;
    return d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' }) + ' ' +
        d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
}

function saudePrazo(horas) {
    if (!horas) return 'sem prazo';
    return horas < 1 ? `prazo ${Math.round(horas * 60)} min` : `prazo ${horas} h`;
}

function saudeSelo(estado) {
    const selo = saudeEl('span', 'saude-selo saude-' + estado, SAUDE_ROTULO[estado] || estado);
    return selo;
}

function saudeFonte(f) {
    const li = saudeEl('li', 'saude-fonte');
    li.appendChild(saudeSelo(f.estado));
    const corpo = saudeEl('div', 'saude-fonte-corpo');
    corpo.appendChild(saudeEl('strong', null, f.nome));
    const partes = [];
    const ok = saudeQuando(f.ultimo_ok), erro = saudeQuando(f.ultimo_erro);
    partes.push(ok ? `deu certo ${ok}` : 'nunca deu certo');
    if (erro && f.estado === 'vermelho') partes.push(`falhou ${erro}`);
    partes.push(saudePrazo(f.prazo_horas));
    corpo.appendChild(saudeEl('span', 'saude-detalhe', partes.join(' · ')));
    if (f.mensagem) corpo.appendChild(saudeEl('span', 'saude-mensagem', f.mensagem));
    li.appendChild(corpo);
    return li;
}

function saudeSistema(s) {
    const card = saudeEl('article', 'chart-card saude-card saude-borda-' + s.estado);
    const topo = saudeEl('div', 'saude-card-topo');
    topo.appendChild(saudeEl('h3', 'chart-title', s.nome));
    topo.appendChild(saudeSelo(s.estado));
    card.appendChild(topo);
    if (s.aviso) {
        const quando = saudeQuando(s.consultado_em);
        card.appendChild(saudeEl('p', 'saude-aviso', s.aviso + (quando ? ` (última resposta ${quando})` : '')));
    }
    const lista = saudeEl('ul', 'saude-fontes');
    s.fontes.forEach(f => lista.appendChild(saudeFonte(f)));
    if (!s.fontes.length) lista.appendChild(saudeEl('li', 'saude-vazio', 'Nenhuma fonte informada ainda.'));
    card.appendChild(lista);
    return card;
}

function desenharSaude(dados) {
    const contagem = { verde: 0, amarelo: 0, vermelho: 0 };
    dados.sistemas.forEach(s => s.fontes.forEach(f => { contagem[f.estado] = (contagem[f.estado] || 0) + 1; }));
    const resumo = document.getElementById('saudeResumo');
    resumo.replaceChildren(saudeSelo(dados.estado),
        saudeEl('span', null, ` ${contagem.vermelho} com erro · ${contagem.amarelo} atrasada(s) · ${contagem.verde} em dia. ` +
            `Conferido ${saudeQuando(dados.gerado_em) || 'agora'}.`));
    const grade = document.getElementById('saudeSistemas');
    grade.replaceChildren(...dados.sistemas.map(saudeSistema));
}

async function buscarSaude() {
    const status = document.getElementById('saudeStatus');
    saudePedido?.abort();
    const pedido = new AbortController();
    saudePedido = pedido;
    status.textContent = 'Consultando os sistemas…';
    try {
        const r = await fetch('/api/saude/geral', { signal: AbortSignal.any([pedido.signal, AbortSignal.timeout(20000)]) });
        if (r.status === 403) { status.textContent = 'Só o gerente vê a saúde dos sistemas.'; return; }
        if (!r.ok) throw new Error('HTTP ' + r.status);
        desenharSaude(await r.json());
        status.textContent = '';
    } catch (e) {
        if (pedido.signal.aborted) return;
        const agora = new Date().toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
        status.textContent = `Não consegui consultar o Painel às ${agora}. Tento de novo em 1 minuto.`;
    }
}

function renderSaude() {
    if (!location.protocol.startsWith('http')) {
        document.getElementById('saudeStatus').textContent = 'A saúde dos sistemas só aparece com o painel aberto pelo servidor.';
        return;
    }
    buscarSaude();
    buscarConferencia();
    clearInterval(saudeTimer);
    saudeTimer = setInterval(() => {
        if (currentTab !== 'saude' || document.hidden) return;
        buscarSaude();
    }, SAUDE_INTERVALO);
}

// ── Conferência de vendas do mês (spec 016, item 3): Painel × RevendaMais pelo código MR ──
const CONF_LISTAS = [
    ['so_revendamais', 'Falta confirmar no Painel', 'Lançada no RevendaMais e sem venda confirmada com esse código no Painel.'],
    ['so_painel', 'Falta no RevendaMais', 'Confirmada no Painel e sem lançamento desse código no RevendaMais.'],
    ['painel_sem_codigo', 'Confirmadas sem código', 'Venda confirmada sem o código da moto: abra a ficha e complete.'],
    ['nos_dois', 'Nos dois', 'Mesmo código nos dois lados, com até 15 dias de diferença.'],
];

// A conferência só traz código, data, moto e vendedor (sem a conversa, de propósito). A venda sem código é achada no
// registro de vendas que o gerente já tem no navegador (`vendas`, por conversa): mesma data, moto e vendedor, sem
// código. Cada venda casa com uma conversa só, na ordem; sem par (ou com a conversa fora do painel), fica sem botão
// (bateria de usabilidade FS6-001, 2026-11-04)
function conversasDasVendasSemCodigo(itens, registro, existe = () => true) {
    const usadas = new Set();
    return itens.map(i => {
        const par = Object.entries(registro || {}).find(([id, v]) => !usadas.has(id) && v && v.status === 'confirmada'
            && !v.codigo && v.data === i.data && (v.moto || null) === (i.moto || null) && (v.vendedor || null) === (i.vendedor || null)
            && existe(id));
        if (!par) return null;
        usadas.add(par[0]);
        return par[0];
    });
}

// Abre a ficha da conversa direto no formulário da venda, para completar o código da moto
function preencherCodigoDaVenda(id) {
    const c = D.conversas.find(x => x.id === id);
    if (!c) return;
    openLeadModal(id);
    renderVendaFicha(c, true);
    const campo = document.querySelector('#mVendaForm input[name="codigo"]');
    campo?.scrollIntoView({ block: 'center' });
    campo?.focus();
}

function confItem(i, idConversa = null) {
    const li = saudeEl('li', 'saude-fonte');
    li.appendChild(saudeEl('span', 'saude-codigo', i.codigo || 'sem código'));
    const corpo = saudeEl('div', 'saude-fonte-corpo');
    corpo.appendChild(saudeEl('strong', null, i.moto || 'moto não informada'));
    const quando = new Date(i.data + 'T12:00').toLocaleDateString('pt-BR');
    corpo.appendChild(saudeEl('span', 'saude-detalhe', [quando, i.vendedor && (typeof shortName === 'function' ? shortName(i.vendedor) : i.vendedor)].filter(Boolean).join(' · ')));
    li.appendChild(corpo);
    if (idConversa) {
        const botao = saudeEl('button', 'btn-secondary saude-preencher', 'Preencher código');
        botao.type = 'button';
        botao.dataset.conversa = idConversa;
        botao.addEventListener('click', () => preencherCodigoDaVenda(idConversa));
        li.appendChild(botao);
    }
    return li;
}

let confPedido = null;

async function buscarConferencia() {
    const status = document.getElementById('confStatus');
    const mes = document.getElementById('confMes').value;
    if (!/^\d{4}-\d{2}$/.test(mes)) return;
    confPedido?.abort();   // trocar de mês rápido: só a resposta do último mês pedido entra na tela
    const pedido = new AbortController();
    confPedido = pedido;
    status.textContent = 'Conferindo…';
    try {
        const r = await fetch('/api/vendas/conferencia?mes=' + encodeURIComponent(mes),
            { signal: AbortSignal.any([pedido.signal, AbortSignal.timeout(15000)]) });
        if (!r.ok) throw new Error('HTTP ' + r.status);
        const dados = await r.json();
        const grade = document.getElementById('confListas');
        grade.replaceChildren(...CONF_LISTAS.map(([chave, titulo, ajuda]) => {
            const itens = dados[chave] || [];
            const bloco = saudeEl('div', 'saude-conf-bloco' + (itens.length && chave !== 'nos_dois' ? ' saude-conf-atencao' : ''));
            bloco.appendChild(saudeEl('h4', null, `${titulo} (${itens.length})`));
            bloco.appendChild(saudeEl('p', 'saude-detalhe', ajuda));
            const lista = saudeEl('ul', 'saude-fontes');
            const conversas = chave === 'painel_sem_codigo'
                ? conversasDasVendasSemCodigo(itens, typeof vendas === 'object' ? vendas : {}, id => D.conversas.some(c => c.id === id))
                : [];
            itens.forEach((i, n) => lista.appendChild(confItem(i, conversas[n])));
            if (!itens.length) lista.appendChild(saudeEl('li', 'saude-vazio', 'Nada.'));
            bloco.appendChild(lista);
            return bloco;
        }));
        status.textContent = `${dados.totais.painel} confirmada(s) no Painel e ${dados.totais.revendamais} no RevendaMais em ${mes.slice(5)}/${mes.slice(0, 4)}.`;
    } catch (e) {
        if (pedido.signal.aborted) return;
        status.textContent = 'Não consegui fazer a conferência agora. Tente de novo em instantes.';
    }
}

document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('saudeAtualizar')?.addEventListener('click', buscarSaude);
    const mes = document.getElementById('confMes');
    if (mes) {
        const hoje = new Date();
        mes.value = `${hoje.getFullYear()}-${String(hoje.getMonth() + 1).padStart(2, '0')}`;
        mes.max = mes.value;
        mes.addEventListener('change', buscarConferencia);
    }
});
