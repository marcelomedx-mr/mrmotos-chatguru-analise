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
    clearInterval(saudeTimer);
    saudeTimer = setInterval(() => {
        if (currentTab !== 'saude' || document.hidden) return;
        buscarSaude();
    }, SAUDE_INTERVALO);
}

document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('saudeAtualizar')?.addEventListener('click', buscarSaude);
});
