// Tela Funil & gargalos (aba bottlenecks): etapas, motivos, financeiras e motivo por vendedor.
// Parte do painel que saiu do app.js (spec 019, frente H), sem mudar nada: script clássico no mesmo escopo global,
// carregado depois do app.js (ordem no index.html). Usa a base do app.js; as telas são desenhadas depois do DOMContentLoaded.

// ═══════════════════════════════════════════════
// FUNIL & GARGALOS
// ═══════════════════════════════════════════════


// Cores dos grupos de motivo (mesmas da legenda do card "Por que não vendeu")
const COR_MOTIVO = { silencio: '#8e8e93', dinheiro: '#ffcc00', estoque: '#ff453a', outros: '#bf5af2' };
const grupoDoMotivo = k => MOTIVOS_SILENCIO.has(k) ? 'silencio' : MOTIVOS_DINHEIRO.has(k) ? 'dinheiro' : k === 'SEM_ESTOQUE' ? 'estoque' : 'outros';

// Painel de resumo da aba Funil & Gargalos (números de resumoFunil, em operacao.js)
function renderFunilDeck(rs, R) {
    const pctN0 = v => v == null ? '—' : `${Math.round(v * 100)}%`;
    const item = (acao, tom, rotulo, valor, dica = '') => `<div class="task-prog-item" data-funil-acao="${acao}" role="button" tabindex="0"${dica ? ` title="${esc(dica)}"` : ''}>
            <span class="task-prog-label"><span class="status-dot-sm fill-tone-${tom}"></span>${esc(rotulo)}</span>
            <span class="task-prog-val text-tone-${tom}">${valor}</span>
        </div>`;

    const etapa = s => rs.etapas.find(e => e.etapa === s) || { n: 0 };
    document.getElementById('bentoFunilConversao').innerHTML = `
        <div class="cmd-card-head">
            <div>
                <span class="cmd-card-kicker">${ic('target')} Funil</span>
                <div class="cmd-hero-row"><span class="cmd-hero-val">${pctN0(rs.pctProposta)}</span><span class="cmd-hero-unit">chegaram à proposta</span></div>
            </div>
            <span class="badge badge-success">${fmt(rs.fechamento)} no fechamento</span>
        </div>
        <div class="task-prog-list">
            ${['sondagem', 'simulacao', 'proposta', 'fechamento'].map(s => item(`etapa:${s}`, s === 'fechamento' ? 'success' : 'primary',
                FUNNEL_LABELS[s], `${pct(etapa(s).n, rs.total)}`, `${fmt(etapa(s).n)} de ${fmt(rs.total)} leads chegaram a ${FUNNEL_LABELS[s]} ou além`)).join('')}
        </div>
        <div class="cmd-card-foot">
            <span>${rs.maiorQueda ? `Maior queda: <strong class="text-tone-danger">${esc(FUNNEL_LABELS[rs.maiorQueda.etapa])} (−${Math.round(rs.maiorQueda.queda * 100)}%)</strong>` : '—'}</span>
            <button type="button" class="btn-link cmd-foot-cta" data-funil-acao="ver:funnelVisual">Ver funil →</button>
        </div>`;

    const top = rs.perdas.motivos.slice(0, 3);
    const lider = top[0];
    document.getElementById('bentoFunilMotivos').innerHTML = `
        <div class="cmd-card-head">
            <div>
                <span class="cmd-card-kicker">${ic('alert')} Por que não vendeu</span>
                <div class="cmd-hero-row"><span class="cmd-hero-val">${lider ? pctN0(lider.share) : '—'}</span><span class="cmd-hero-unit">${lider ? esc(BOTTLENECK_LABELS[lider.cod] || lider.cod) : 'sem perdas no filtro'}</span></div>
            </div>
            <span class="badge badge-neutral">${fmt(rs.perdas.total)} perdas</span>
        </div>
        <div class="task-prog-list">
            ${top.map(m => item(`motivo:${m.cod}`, { silencio: 'muted', dinheiro: 'warning', estoque: 'danger', outros: 'primary' }[grupoDoMotivo(m.cod)],
                BOTTLENECK_LABELS[m.cod] || m.cod, `${fmt(m.n)} <small>(${pctN0(m.share)})</small>`)).join('')}
        </div>
        <div class="cmd-card-foot">
            <span>${fmt(rs.perdas.motivos.length)} motivos diferentes</span>
            <button type="button" class="btn-link cmd-foot-cta" data-funil-acao="ver:chartMotivos">Ver todos →</button>
        </div>`;

    const p = rs.perdas;
    document.getElementById('bentoFunilEvitaveis').innerHTML = `
        <div class="cmd-card-head">
            <div>
                <span class="cmd-card-kicker">${ic('repeat')} Perdas evitáveis</span>
                <div class="cmd-hero-row"><span class="cmd-hero-val">${p.total ? pctN0(p.silencio / p.total) : '—'}</span><span class="cmd-hero-unit">das perdas por falta de retorno</span></div>
            </div>
        </div>
        <div class="task-prog-list">
            ${item('grupo:silencio', 'muted', 'Falta de retorno', `${fmt(p.silencio)} <small>(${pct(p.silencio, p.total)})</small>`, 'Lead parou de responder, vendedor não seguiu ou não respondeu')}
            ${item('grupo:dinheiro', 'warning', 'Dinheiro', `${fmt(p.dinheiro)} <small>(${pct(p.dinheiro, p.total)})</small>`, 'Preço, entrada, condição de pagamento, crédito reprovado, avaliação da troca')}
            ${item('grupo:estoque', 'danger', 'Sem estoque', `${fmt(p.estoque)} <small>(${pct(p.estoque, p.total)})</small>`)}
        </div>
        <div class="cmd-card-foot">
            <span>Falta de retorno se resolve com cadência de retomada</span>
            <button type="button" class="btn-link cmd-foot-cta" data-funil-acao="grupo:silencio">Ver conversas →</button>
        </div>`;

    const f = rs.financiamento;
    document.getElementById('bentoFunilFinanciamento').innerHTML = `
        <div class="cmd-card-head">
            <div>
                <span class="cmd-card-kicker">${ic('bank')} Financiamento</span>
                <div class="cmd-hero-row"><span class="cmd-hero-val">${pctN0(f.taxa)}</span><span class="cmd-hero-unit">de aprovação</span></div>
            </div>
            <span class="badge badge-neutral">${fmt(f.tentou)} pedidos</span>
        </div>
        <div class="task-prog-list">
            ${item('fin:aprovado', 'success', 'Aprovados', fmt(f.aprovados))}
            ${item('fin:reprovado', 'danger', 'Reprovados', fmt(f.reprovados))}
            ${item('fin:sem', 'muted', 'Sem resposta', fmt(f.semResposta))}
        </div>
        <div class="cmd-card-foot">
            <span>${f.melhor ? `Melhor: <strong>${esc(f.melhor.nome)}</strong> (${pctN0(f.melhor.taxa)} de ${fmt(f.melhor.decididos)})` : 'Nenhum banco com 3+ respostas'}</span>
            <button type="button" class="btn-link cmd-foot-cta" data-funil-acao="ver:tblFinanceiras">Bancos →</button>
        </div>`;

    const deck = document.getElementById('funilCommandDeck');
    if (deck._ligado) return;
    deck._ligado = true;
    const agir = alvo => {
        const [tipo, valor] = alvo.dataset.funilAcao.split(':');
        const base = funilRowsAtual;
        if (tipo === 'ver') return document.getElementById(valor)?.closest('.chart-card')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
        if (tipo === 'etapa') {
            const ids = new Set(base.filter(c => STAGE_IDX[c.funil] >= STAGE_IDX[valor]).map(c => c.id));
            return drillTo(`chegaram a ${FUNNEL_LABELS[valor]} ou avançaram além`, c => ids.has(c.id));
        }
        if (tipo === 'motivo') return drillTo(`motivo: ${BOTTLENECK_LABELS[valor] || valor}`, null, { filterBottleneck: valor });
        if (tipo === 'grupo') {
            const nomes = { silencio: 'perdas por falta de retorno', dinheiro: 'perdas por dinheiro', estoque: 'perdas por falta de estoque' };
            return drillTo(nomes[valor], c => c.gargalo_cod && c.gargalo_cod !== 'VENDA_FECHADA' && grupoDoMotivo(c.gargalo_cod) === valor);
        }
        if (tipo === 'fin') {
            const teste = { aprovado: c => c.fin_aprovado === true, reprovado: c => c.fin_aprovado === false, sem: c => c.fin_aprovado == null }[valor];
            return drillTo(`financiamento: ${{ aprovado: 'aprovado', reprovado: 'reprovado', sem: 'sem resposta' }[valor]}`, c => c.fin_tentou && teste(c));
        }
    };
    deck.addEventListener('click', e => { const a = e.target.closest('[data-funil-acao]'); if (a) agir(a); });
    deck.addEventListener('keydown', e => {
        const a = e.target.closest('[data-funil-acao][role="button"]');
        if (a && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); agir(a); }
    });
}
let funilRowsAtual = [];

function renderBottlenecks(R) {
    funilRowsAtual = R;
    const resumo = resumoFunil(R, FUNNEL_ORDER, { silencio: MOTIVOS_SILENCIO, dinheiro: MOTIVOS_DINHEIRO });
    renderFunilDeck(resumo, R);
    document.getElementById('funilPerdasBadge').textContent = `${fmt(resumo.perdas.total)} perdas`;
    document.getElementById('funilFinBadge').textContent = resumo.financiamento.taxa == null ? 'sem respostas'
        : `${Math.round(resumo.financiamento.taxa * 100)}% aprovados`;

    // Funil cumulativo: quem chegou em cada etapa ou além
    const etapas = FUNNEL_ORDER.slice(1);
    const chegou = s => R.filter(c => STAGE_IDX[c.funil] >= STAGE_IDX[s]).length;
    const total = R.length || 1;
    const semAt = R.filter(c => c.funil === 'sem_atendimento').length;
    let anterior = R.length - semAt;

    let maxPerda = -1, maxEtapa = null;
    let tempAnt = R.length - semAt;
    etapas.forEach((s, i) => {
        const n = chegou(s);
        if (i > 0 && tempAnt > 0) {
            const conv = Math.round(n / tempAnt * 100);
            const perda = 100 - conv;
            if (perda > maxPerda) {
                maxPerda = perda;
                maxEtapa = s;
            }
        }
        tempAnt = n;
    });

    // Uma linha por etapa: nome | barra proporcional ao total, com o número | % do total e da etapa anterior.
    // A etapa com a maior queda leva o selo na coluna da direita (não cobre a barra).
    const barra = (cls, n) => `<span class="funil-trilha"><span class="funil-barra ${cls}" style="width:calc((100% - 56px) * ${(n / total).toFixed(4)})"></span>`   // estilo inline dinâmico: largura proporcional ao total
        + `<span class="funil-num">${fmt(n)}</span></span>`;
    let html = `<div class="funil-linha funil-cabeca"><span class="funil-rotulo">Leads</span>${barra('funil-barra-total', R.length)}
        <span class="funil-taxa">${semAt ? `<small>${fmt(semAt)} sem atendimento</small>` : ''}</span></div>`;
    etapas.forEach((s, i) => {
        const n = chegou(s);
        const conv = i === 0 ? null : (anterior ? Math.round(n / anterior * 100) : 0);
        const isMaxPerda = s === maxEtapa && maxPerda > 0;
        html += `<button type="button" class="funil-linha" data-stage="${s}" title="Clique para ver quem chegou a ${FUNNEL_LABELS[s]} ou avançou além">
            <span class="funil-rotulo">${FUNNEL_LABELS[s]}</span>
            ${barra(`funnel-stage-fill-${s}`, n)}
            <span class="funil-taxa"><strong>${pct(n, total)}</strong>${conv == null ? '<small>do total</small>' : `<small>${conv}% da etapa anterior</small>`}
                ${isMaxPerda ? `<span class="badge badge-danger funil-perda">Maior queda (−${maxPerda}%)</span>` : ''}</span>
        </button>`;
        anterior = n;
    });
    const fv = document.getElementById('funnelVisual');
    fv.innerHTML = html;
    fv.querySelectorAll('button.funil-linha').forEach(b => b.addEventListener('click', () => {
        const ids = new Set(R.filter(c => STAGE_IDX[c.funil] >= STAGE_IDX[b.dataset.stage]).map(c => c.id));
        drillTo(`chegaram a ${FUNNEL_LABELS[b.dataset.stage]} ou avançaram além`, c => ids.has(c.id));
    }));

    const perdas = R.filter(c => c.gargalo_cod !== 'VENDA_FECHADA');
    const motivos = contar(perdas, c => c.gargalo_cod);
    // Os 9 maiores e o resto somado em "Outros motivos", para as barras caberem legíveis no card
    const principais = motivos.slice(0, 9);
    const resto = motivos.slice(9);
    const barras = resto.length ? [...principais, ['__outros', resto.reduce((s, [, n]) => s + n, 0)]] : principais;
    mkChart('chartMotivos', {
        type: 'bar',
        data: {
            labels: barras.map(([k]) => k === '__outros' ? `Outros motivos (${resto.length})` : BOTTLENECK_LABELS[k] || k),
            datasets: [{
                data: barras.map(([, n]) => n), borderRadius: 5, maxBarThickness: 22,
                backgroundColor: barras.map(([k]) => k === '__outros' ? '#98989f' : COR_MOTIVO[grupoDoMotivo(k)]),
            }],
        },
        options: {
            responsive: true, maintainAspectRatio: false, indexAxis: 'y',
            plugins: { legend: { display: false }, tooltip: { callbacks: { label: ctx => `${fmt(ctx.raw)} leads (${pct(ctx.raw, perdas.length)})` } } },
            scales: { x: { beginAtZero: true } },
            ...onChartClick(i => {
                const k = barras[i][0];
                if (k === '__outros') { const resto9 = new Set(resto.map(([c]) => c)); return drillTo('outros motivos de perda', c => resto9.has(c.gargalo_cod)); }
                drillTo(`motivo: ${BOTTLENECK_LABELS[k] || k}`, null, { filterBottleneck: k });
            }),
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
            responsive: true, maintainAspectRatio: false, indexAxis: 'y',
            plugins: { legend: { position: 'top' } },
            scales: { x: { stacked: true, beginAtZero: true }, y: { stacked: true } },
            ...onChartClick((i, ds) => {
                const k = topMotivos[i][0], s = FUNNEL_ORDER.filter(x => x !== 'fechamento')[ds];
                drillTo(`${BOTTLENECK_LABELS[k]} em ${FUNNEL_LABELS[s]}`, null, { filterBottleneck: k, filterFunnel: s });
            }),
        },
    });

    renderMotivoVendedor(R, motivos.map(([k]) => k));
    renderFinanceiras(R);

    const fin = R.filter(c => c.fin_tentou);
    const finGrupos = [
        ['Aprovado', c => c.fin_aprovado === true, '#30d158'],
        ['Reprovado', c => c.fin_aprovado === false, '#ff453a'],
        ['Em análise / sem retorno', c => c.fin_aprovado == null, '#8e8e93'],
    ];
    mkChart('chartFinanciamento', {
        type: 'doughnut',
        data: { labels: finGrupos.map(g => g[0]), datasets: [{ data: finGrupos.map(g => fin.filter(g[1]).length), backgroundColor: finGrupos.map(g => g[2]) }] },
        options: {
            responsive: true, maintainAspectRatio: false, cutout: '62%', plugins: { legend: { position: 'bottom' } },
            ...onChartClick(i => drillTo(`financiamento: ${finGrupos[i][0].toLowerCase()}`, c => c.fin_tentou && finGrupos[i][1](c))),
        },
    });

    const pag = contar(R.filter(c => c.forma_pagto && c.forma_pagto !== 'Não identificada'), c => c.forma_pagto);
    mkChart('chartPagamento', {
        type: 'bar',
        data: { labels: pag.map(([k]) => k), datasets: [{ data: pag.map(([, n]) => n), backgroundColor: PALETTE, borderRadius: 5 }] },
        options: {
            responsive: true, maintainAspectRatio: false, indexAxis: 'y', plugins: { legend: { display: false } }, scales: { x: { beginAtZero: true } },
            ...onChartClick(i => drillTo(`pagamento: ${pag[i][0]}`, c => c.forma_pagto === pag[i][0])),
        },
    });
}

// Aprovação por banco/financeira citado na conversa (IA v3)
function renderFinanceiras(R) {
    const chave = n => n.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/\b(banco|financeira|financiamento)\b/g, '').trim();
    const nomes = {};
    R.filter(c => c.financeira).forEach(c => { const k = chave(c.financeira); (nomes[k] = nomes[k] || {})[c.financeira] = (nomes[k][c.financeira] || 0) + 1; });
    const linhas = Object.entries(nomes).map(([k, variantes]) => {
        const rows = R.filter(c => c.financeira && chave(c.financeira) === k);
        const aprov = rows.filter(c => c.fin_aprovado === true).length, repr = rows.filter(c => c.fin_aprovado === false).length;
        return { k, nome: Object.entries(variantes).sort((a, b) => b[1] - a[1])[0][0], n: rows.length, aprov, repr,
                 analise: rows.length - aprov - repr, taxa: aprov + repr ? aprov / (aprov + repr) : null, decididos: aprov + repr };
    });
    document.getElementById('financeirasInfo').textContent = linhas.length
        ? 'Banco ou financeira citado na análise de crédito (a IA lê da conversa). Aprovação = aprovados ÷ (aprovados + reprovados); entre parênteses, quantos já tiveram resposta.'
        : 'Aparece quando a IA reclassificar as conversas com a versão nova (v3) e houver financeira citada.';
    renderDataTable('tblFinanceiras', [
        { key: 'nome', label: 'Financeira' },
        { key: 'n', label: 'Conversas', num: true, fmt: fmt },
        { key: 'aprov', label: 'Aprovados', num: true, fmt: fmt },
        { key: 'repr', label: 'Reprovados', num: true, fmt: fmt },
        { key: 'analise', label: 'Sem resposta', num: true, fmt: fmt },
        { key: 'taxa', label: 'Aprovação', num: true, html: r => pctComN(r.taxa, r.decididos) },
    ], linhas, { sort: 'n', onRow: r => drillTo(`financeira ${r.nome}`, c => c.financeira && chave(c.financeira) === r.k) });
}

function renderMotivoVendedor(R, motivos) {
    const vendedores = contar(R.filter(c => naEquipe(c.vendedor_principal)), c => c.vendedor_principal).slice(0, 8).map(([v]) => v);
    const tbl = document.getElementById('tblMotivoVendedor');
    const tot = Object.fromEntries(vendedores.map(v => [v, R.filter(c => c.vendedor_principal === v).length]));
    let html = '<thead><tr><th>Motivo</th>' + vendedores.map(v => `<th class="num">${esc(shortName(v))}</th>`).join('') + '</tr></thead><tbody>';
    motivos.forEach(k => {
        html += `<tr><td>${esc(BOTTLENECK_LABELS[k] || k)}</td>` + vendedores.map(v => {
            const n = R.filter(c => c.vendedor_principal === v && c.gargalo_cod === k).length;
            const p = tot[v] ? n / tot[v] : 0;
            return `<td class="num heat" style="background:rgba(255,69,58,${Math.min(0.85, p * 2.2).toFixed(2)})"` + // estilo inline dinâmico: opacidade proporcional à taxa de perda
                ` data-v="${esc(v)}" data-k="${k}" title="${fmt(n)} de ${fmt(tot[v])} leads">${n ? pctN(p) : '—'}</td>`;
        }).join('') + '</tr>';
    });
    tbl.innerHTML = html + '</tbody>';
    tbl.querySelectorAll('td.heat').forEach(td => td.addEventListener('click', () =>
        drillTo(`${BOTTLENECK_LABELS[td.dataset.k]} — ${shortName(td.dataset.v)}`, c => c.vendedor_principal === td.dataset.v, { filterBottleneck: td.dataset.k })));
}
