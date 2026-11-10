// Tela Motos (aba products): modelos procurados, estoque, radar, captação, giro, investir e saídas.
// Parte do painel que saiu do app.js (spec 019, frente H), sem mudar nada: script clássico no mesmo escopo global,
// carregado depois do app.js (ordem no index.html). Usa a base do app.js; as telas são desenhadas depois do DOMContentLoaded.

// ═══════════════════════════════════════════════
// MOTOS
// ═══════════════════════════════════════════════

function modeloDeRM(v) {
    if (!v) return null;
    const pedacos = v._pedacos || pedacosModelo(v.veiculo);
    for (const [k, mod] of Object.entries(MODELOS)) {
        if (k.length < 3 || !/[A-Z]/.test(k)) continue;
        if (v.marca && mod.marca && modeloKey(mod.marca) !== v.marca) continue;
        const partesK = pedacosModelo(k);
        if (partesK.size > 0 && [...partesK].every(p => pedacos.has(p))) return k;
    }
    return null;
}

function agruparModelos(R) {
    const g = {};
    const novo = k => ({ key: k, leads: 0, proposta: 0, vendas: 0, estoque: 0, finRep: 0, abertos: 0, cats: {}, vendasRM: 0, devolucoesRM: 0 });
    R.forEach(c => {
        if (!c._mk) return;
        const m = g[c._mk] = g[c._mk] || novo(c._mk);
        m.leads++;
        if (c._proposta) m.proposta++;
        if (c._vendaStatus === 'confirmada') m.vendas++;
        if (c.gargalo_cod === 'SEM_ESTOQUE') m.estoque++;
        if (c.gargalo_cod === 'FIN_REPROVADO') m.finRep++;
        if (c._desfecho === 'aberto') m.abertos++;
        m.cats[c.categoria] = (m.cats[c.categoria] || 0) + 1;
    });
    if (!escopoCarteira) {
        const filtraData = item => (!G.de || item.data >= G.de) && (!G.ate || item.data <= G.ate);
        const contar = (lista, campo) => lista.filter(filtraData).forEach(v => {
            const k = v._mk || (v._mk = modeloDeRM(v));
            if (k) (g[k] = g[k] || novo(k))[campo]++;
        });
        contar(VENDAS_RM, 'vendasRM');
        contar(DEVOLUCOES_RM, 'devolucoesRM');
    }
    return Object.values(g).map(m => ({
        ...m,
        nome: nomeModelo(m.key, false),
        marca: MODELOS[m.key]?.marca || '—',
        categoria: Object.entries(m.cats).filter(([k]) => k !== 'Não identificada').sort((a, b) => b[1] - a[1])[0]?.[0] || '—',
        taxa: m.leads ? m.proposta / m.leads : 0,
    }));
}

function initProductsControls() {
    document.getElementById('modelBusca').addEventListener('input', debounce(() => renderModelTable(baseRows()), 200));
    document.getElementById('modelMin').addEventListener('change', () => renderModelTable(baseRows()));
    document.getElementById('estoqueFiltro').addEventListener('change', () => renderEstoque(baseRows()));
    document.getElementById('giroPor').addEventListener('change', () => renderGiro(baseRows()));
    document.getElementById('objecaoSel').addEventListener('change', () => renderRespostas(baseRows().filter(c => c.objecao)));
    document.getElementById('metasAcoes').addEventListener('click', onMetasClick);
    document.getElementById('tblGerenciar').addEventListener('change', onGerenciarChange);
    document.getElementById('mostrarInativos').addEventListener('change', onMostrarInativos);
}

function renderEstoque(R) {
    const info = document.getElementById('estoqueInfo');
    if (!ESTOQUE.length) {
        info.textContent = 'O estoque ainda não foi lido. Ele aparece depois da próxima atualização do painel (o gerente pode pedir em Atualizações e pendências).';
        ['tblEstoque', 'tblSaidas', 'tblGiro', 'estoqueKpis'].forEach(id => { document.getElementById(id).innerHTML = ''; });
        return;
    }
    renderRadarEstoque();
    const aberto = c => !c._fechado && (c.prioridade === 'alta' || c.prioridade === 'media') && c._diasParado != null && c._diasParado <= 60;
    const filtro = document.getElementById('estoqueFiltro').value;
    const passa = {
        demanda: l => l.total > 0, todas: () => true, paradas: l => motoParada(l.it),
        reduzidas: l => l.reducao > 0, chegaram: l => chegouAgora(l.it),
    }[filtro] || (() => true);
    const linhas = ESTOQUE.map(it => {
        const leads = R.filter(c => c._estoque.includes(it));
        return {
            it, nome: it.nome, preco: it.preco, ano: it.ano_modelo, dias: diasNaLoja(it), reducao: reducaoPreco(it),
            km: it.km, procura30: it._procura30 || 0,
            perdidos: leads.filter(c => c.gargalo_cod === 'SEM_ESTOQUE' && !c._venda).length,
            abertos: leads.filter(aberto).length,
            total: leads.length,
        };
    }).filter(passa);
    const perdidosTotal = R.filter(perdeuPorFaltaTemAgora).length;
    const inicio = D.estoque.inicio_historico;
    info.textContent = `${ESTOQUE.length} motos no site (lido em ${formatDate(D.estoque.lido_em)}). `
        + `${fmt(perdidosTotal)} leads que desistiram por falta da moto podem ser chamados agora: ela está no estoque. `
        + (inicio ? `Idade contada desde ${formatDia(inicio)}, quando o painel começou a guardar o histórico ("≥" = já estava lá). ` : '')
        + 'Clique numa moto para ver quem procurou.';
    renderDataTable('tblEstoque', [
        { key: 'nome', label: 'Moto', html: l => `<a href="${esc(l.it.url)}" target="_blank" rel="noopener">${esc(l.nome)} ↗</a>`
            + (chegouAgora(l.it) ? ' <span class="tag-mini tag-novo">' + ic('sparkles') + ' chegou</span>' : '')
            + (motoParada(l.it) ? ' <span class="tag-mini tag-parada">' + ic('snowflake') + ' parada</span>' : '') },
        { key: 'preco', label: 'Preço', num: true, html: l => `<div>${l.preco == null ? '—' : 'R$ ' + fmt(Math.round(l.preco))}</div>`
            + (l.reducao ? `<div class="cell-sub" title="${esc(historicoPrecos(l.it))}">▼ R$ ${fmt(Math.round(l.reducao))} desde que entrou</div>` : '') },
        { key: 'dias', label: 'Na loja há', num: true, fmt: (v, l) => l ? tempoNaLojaTexto(l.it) : v, bad: v => v != null && v >= DIAS_PARADA,
          title: 'Dias desde a entrada no estoque (RevendaMais). Sem essa data, desde que a moto apareceu no site (≥: não conseguimos ler a data real de publicação)' },
        { key: 'km', label: 'Km', num: true, fmt: v => v == null ? '—' : fmt(v) },
        { key: 'procura30', label: 'Leads (30 dias)', num: true, fmt: fmt, title: 'Leads que pediram este modelo e conversaram nos últimos 30 dias (qualquer período do filtro)' },
        { key: 'perdidos', label: 'Perderam por falta dela', num: true, fmt: fmt, good: v => v > 0, title: 'Leads cujo motivo de perda foi "sem estoque" para este modelo: agora dá para chamar de volta' },
        { key: 'abertos', label: 'Interessados em aberto', num: true, fmt: fmt, title: 'Prioridade alta/média, não fechados, com mensagem nos últimos 60 dias' },
        { key: 'total', label: 'Procura total', num: true, fmt: fmt, title: 'Todos os leads que pediram este modelo no período do filtro' },
    ], linhas, { porPagina: 25,
        sort: 'perdidos',
        onRow: l => drillTo(`quem procurou ${l.nome}`, c => c._estoque.includes(l.it)),
    });
    renderSaidas(R);
    renderGiro(R);
}

function historicoPrecos(it) {
    return (it.precos || []).map(([dia, p]) => `${formatDia(dia)}: R$ ${fmt(Math.round(p))}`).join('\n');
}

function aplicarFiltroEstoque(valor) {
    document.getElementById('estoqueFiltro').value = valor;
    renderEstoque(baseRows());
    abrirPainelDe('tblEstoque');
    document.getElementById('tblEstoque').scrollIntoView({ behavior: 'smooth', block: 'center' });
}

// Cartões do alto da aba Motos: o estoque como gestão (idade, preço, chegadas, saídas)
function renderRadarEstoque() {
    const idades = ESTOQUE.map(diasNaLoja).filter(x => x != null);
    const paradas = ESTOQUE.filter(motoParada);
    const reduzidas = ESTOQUE.filter(it => reducaoPreco(it) > 0);
    const chegaram = ESTOQUE.filter(chegouAgora);
    const interessados = filaRows().filter(querChegou);
    const saidas30 = SAIDAS.filter(it => !it.artefato && diasEntre(it.saiu_em, DIA_ESTOQUE) <= 30);
    const tempoSaida = GIRO.map(diasNaLoja).filter(x => x != null);
    const devolvidas30 = saidas30.filter(it => it.motivo === 'devolucao').length;
    const filtro = document.getElementById('estoqueFiltro').value;
    const semHistorico = !D.estoque.inicio_historico;
    document.getElementById('estoqueKpis').innerHTML = [
        kpi('moto', fmt(ESTOQUE.length), 'Motos no site', idades.length ? `idade mediana ${Math.round(median(idades))} dias` : 'idade: histórico começa na próxima leitura',
            'kpi-primary', 'ver com fotos', () => showTab('stock')),
        kpi('snowflake', fmt(paradas.length), `Paradas há ${DIAS_PARADA}+ dias`, 'no máximo 1 lead nos últimos 30 dias: rever preço, fotos ou anúncio',
            'kpi-danger', null, () => aplicarFiltroEstoque('paradas'), filtro === 'paradas'),
        kpi('tag', fmt(reduzidas.length), 'Com preço reduzido', reduzidas.length ? `redução média R$ ${fmt(Math.round(reduzidas.reduce((s, it) => s + reducaoPreco(it), 0) / reduzidas.length))}` : 'desde a entrada no site',
            'kpi-warning', null, () => aplicarFiltroEstoque('reduzidas'), filtro === 'reduzidas'),
        kpi('sparkles', fmt(chegaram.length), `Chegaram (${DIAS_CHEGOU} dias)`, `${fmt(interessados.length)} cliente(s) procuravam — abrir na fila`,
            'kpi-success', null, () => { showTab('opportunities'); aplicarFiltroFila('chegou'); }),
        kpi('log-out', fmt(saidas30.length), 'Saíram do site (30 dias)', tempoSaida.length ? `${devolvidas30 ? `${devolvidas30} foram devolução • ` : ''}levaram ${Math.round(median(tempoSaida))} dias até sair (mediana, ${GIRO.length} saídas sem devolução)` : (semHistorico ? 'aparece com o histórico' : 'nenhuma saída ainda'),
            'kpi-cyan', null, () => { abrirPainelDe('tblSaidas'); document.getElementById('tblSaidas').scrollIntoView({ behavior: 'smooth', block: 'center' }); }),
    ].join('');
    bindKpiActions('estoqueKpis');
}

// Motos que saíram do site (≈ vendidas): quanto tempo ficaram, se o preço caiu e quanta procura tinham
function renderSaidas(R) {
    const linhas = SAIDAS.map(it => ({
        it, nome: it.nome, saiu: it.saiu_em, dias: diasNaLoja(it), inicial: precoInicial(it), final: precoFinal(it),
        motivo: it.artefato ? 'Anúncio antigo' : MOTIVO_SAIDA[it.motivo] || 'Sem registro',
        procura: R.filter(c => c._mk && it._chaves.includes(c._mk)).length,
    }));
    const conta = m => SAIDAS.filter(it => !it.artefato && (it.motivo || null) === m).length;
    const antigos = SAIDAS.filter(it => it.artefato).length;
    document.getElementById('saidasInfo').textContent = !SAIDAS.length
        ? 'Nenhuma saída registrada ainda: o histórico começa a contar a partir das próximas leituras do site.'
        : D.estoque.saidas_conferidas_em
            ? `${SAIDAS.length} moto(s) saíram nos últimos 180 dias: ${conta('venda')} vendida(s), ${conta('devolucao')} devolvida(s) e ${conta(null)} sem registro (o anúncio saiu do site, sem venda nem devolução lançada no sistema da loja)${antigos ? `, mais ${antigos} anúncio(s) antigo(s) que já não existiam quando o histórico começou` : ''}. Motivo conferido em ${formatDate(D.estoque.saidas_conferidas_em)}. Devoluções e anúncios antigos não entram no giro.`
            : `${SAIDAS.length} moto(s) saíram do site nos últimos 180 dias. Sair do site não prova venda (pode ter sido retirada do anúncio), mas é o melhor sinal de giro que existe sem o sistema da loja.`;
    renderDataTable('tblSaidas', [
        { key: 'nome', label: 'Moto' },
        { key: 'motivo', label: 'Motivo', title: 'Venda ou devolução lançada no RevendaMais ou marcada pela equipe. Anúncio antigo: já estava fora do site quando o painel começou a guardar o histórico' },
        { key: 'saiu', label: 'Saiu em', fmt: formatDia },
        { key: 'dias', label: 'Tempo até sair', num: true, fmt: (v, l) => l ? tempoNaLojaTexto(l.it) : v, good: v => v != null && v <= 30,
          title: 'Da entrada no estoque (RevendaMais) até a saída. Sem a data de entrada, desde que o anúncio apareceu no site' },
        { key: 'inicial', label: 'Preço ao entrar', num: true, fmt: v => v == null ? '—' : 'R$ ' + fmt(Math.round(v)) },
        { key: 'final', label: 'Último preço', num: true, fmt: v => v == null ? '—' : 'R$ ' + fmt(Math.round(v)) },
        { key: 'procura', label: 'Leads do modelo', num: true, fmt: fmt, title: 'Leads do período que pediram este modelo' },
    ], linhas, { porPagina: 25,
        sort: 'saiu',
        onRow: l => drillTo(`quem procurou ${l.nome}`, c => c._mk && l.it._chaves.includes(c._mk)),
    });
}

// A moto que o cliente oferece (vender, consignar ou dar na troca). Sem a IA v3, quem quer vender/consignar
// usa o próprio "interesse" (é a moto dele); troca sem v3 não diz qual é a moto dele
function motoOferecida(c) {
    if (c.moto_cliente && c.moto_cliente.modelo) return c.moto_cliente;
    if ((c.tipo_negocio === 'venda_para_loja' || c.tipo_negocio === 'consignacao') && c.modelo && c.modelo !== 'N/I') {
        return { marca: c.marca !== 'N/I' ? c.marca : null, modelo: c.modelo, ano: c.ano !== 'N/I' ? c.ano : null };
    }
    return null;
}

// Compradores do match de captação: pediram um modelo, sem compra, com conversa nos últimos 90 dias.
// A contagem da tabela e o Radar de Compradores (clique no botão) usam esta mesma lista
function compradoresCaptacao() {
    return D.conversas.filter(c => c._mk && !c._fechado && !c._venda && c.tipo_negocio !== 'venda_para_loja'
        && c.tipo_negocio !== 'consignacao' && c._diasParado != null && c._diasParado <= 90);
}
const mesmoModeloCaptacao = (k, c) => !!k && (c._mk === k
    || (k.length >= 4 && c._mk.length >= 4 && (c._mk.includes(k) || k.includes(c._mk))));

function obterLinhasCaptacao() {
    const compradores = compradoresCaptacao();
    // Vários clientes oferecem o mesmo modelo: cada modelo é contado uma vez só por desenho da tabela
    const lembrar = fn => { const feitos = new Map(); return k => { if (!feitos.has(k)) feitos.set(k, fn(k)); return feitos.get(k); }; };
    const procuraDe = lembrar(k => compradores.filter(c => mesmoModeloCaptacao(k, c)).length);
    // Unidades do modelo que a loja já tem: anunciadas no site ou já na loja aguardando anúncio
    // A IA às vezes anota duas motos no mesmo campo ("MT-07 2024 / XJ6F 2014"): cada parte é conferida sozinha,
    // por pedaços e sem o ano, e basta uma delas existir na loja
    const unidadesDaLoja = ESTOQUE.concat(SEM_ANUNCIO);
    const naLojaDe = lembrar(modelo => {
        const unidades = new Set();
        (modelo || '').split(/\s*(?:\/|,|;|\bou\b)\s*/i).forEach(parte => {
            const pedido = [...pedacosModelo(parte)].filter(p => !/^(19|20)\d{2}$/.test(p));
            if (pedido.join('').length < 3 || !pedido.some(p => /[A-Z]/.test(p))) return;
            unidadesDaLoja.forEach(it => {
                const nome = it._pedacos || (it._pedacos = pedacosModelo(it.nome));
                if (pedido.every(p => nome.has(p))) unidades.add(it);
            });
        });
        return unidades.size;
    });
    return filaRows().filter(c => !c._fechado && c._diasParado != null && c._diasParado <= 180 && motoOferecida(c)).map(c => {
        const m = motoOferecida(c);
        const procura = procuraDe(modeloKey(m.modelo)), naLoja = naLojaDe(m.modelo);
        return {
            c, cliente: c.nome, moto: [m.marca, m.modelo, m.ano].filter(Boolean).join(' '), km: m.km ?? null,
            pede: m.valor_pedido ?? null, oferecido: m.valor_oferecido_loja ?? null, negocio: NEGOCIO_CURTO[c.tipo_negocio] || '—', procura, naLoja,
            sinal: procura > 0 && !naLoja ? 'procura e nenhuma na loja' : procura > 0 ? `já temos ${naLoja}` : '',
            ordem: procura > 0 && !naLoja ? 100000 + procura : procura,   // primeiro o que tem comprador e falta na loja
            dias: c._diasParado, vendedor: c.vendedor_principal,
        };
    });
}

// Captação: quem quer vender/consignar/dar na troca × quem procura o mesmo modelo (compra guiada pela demanda)
function renderCaptacao() {
    const linhas = obterLinhasCaptacao();
    const comProcura = linhas.filter(l => l.procura > 0).length;
    const faltando = linhas.filter(l => l.procura > 0 && !l.naLoja).length;
    document.getElementById('captacaoInfo').textContent = linhas.length
        ? `${fmt(linhas.length)} moto(s) oferecidas por clientes com conversa nos últimos 180 dias; ${fmt(comProcura)} têm comprador procurando o mesmo modelo (conversas dos últimos 90 dias) e, dessas, ${fmt(faltando)} são de modelos que a loja não tem hoje, nem no site nem aguardando anúncio. Comece por elas: é compra com demanda garantida e sem concorrer com o próprio estoque. Km e valor pedido vêm da análise da IA nova. Clique para abrir a ficha.`
        : 'Nenhum cliente ofereceu moto (vender, consignar ou troca) nos últimos 180 dias.';
    renderDataTable('tblCaptacao', [
        { key: 'cliente', label: 'Cliente' },
        { key: 'moto', label: 'Moto oferecida' },
        { key: 'negocio', label: 'Quer' },
        { key: 'km', label: 'Km', num: true, fmt: v => v == null ? '—' : fmt(v) },
        { key: 'pede', label: 'Pede', num: true, fmt: reais },
        { key: 'oferecido', label: 'Loja ofereceu', num: true, fmt: reais },
        { key: 'procura', label: 'Compradores procurando', num: true, html: l => {
            if (!l.procura) return '—';
            return `<button type="button" class="btn-action drawer-c2b-btn" data-captacao-id="${esc(l.c.id)}">${ic('zap')} Comprar de cliente (${fmt(l.procura)})</button>`;
        }, good: l => l.procura > 0, title: 'Leads comprando o mesmo modelo, sem compra, com conversa nos últimos 90 dias' },
        { key: 'naLoja', label: 'Na loja agora', num: true, fmt: fmt, title: 'Unidades do mesmo modelo que a loja já tem: anunciadas no site ou já na loja aguardando anúncio' },
        { key: 'ordem', label: 'Sinal', fmt: (v, l) => l ? l.sinal : '', title: 'Verde: há comprador procurando e a loja não tem nenhuma unidade do modelo' },
        { key: 'dias', label: 'Última conversa', num: true, fmt: v => v == null ? '—' : v <= 0 ? 'hoje' : `há ${v} dia(s)` },
        { key: 'vendedor', label: 'Vendedor', fmt: shortName },
    ], linhas, { sort: 'ordem', porPagina: 25, onRow: l => openLeadModal(l.c.id) });

    const tblCap = document.getElementById('tblCaptacao');
    if (tblCap && !tblCap._matchBound) {
        tblCap._matchBound = true;
        tblCap.addEventListener('click', e => {
            const btn = e.target.closest('[data-captacao-id]');
            if (!btn) return;
            e.stopPropagation();
            const cid = btn.dataset.captacaoId;
            const c = D.conversas.find(x => x.id === cid);
            if (!c) return;
            const m = motoOferecida(c);
            if (!m) return;
            const k = modeloKey(m.modelo);
            const matches = compradoresCaptacao().filter(comp => mesmoModeloCaptacao(k, comp));

            window.abrirDrawerCampanha({
                tag: 'Comprar de cliente • Radar de Compradores',
                titulo: `${m.modelo || 'Moto Oferecida'} (${matches.length} interessados)`,
                sub: `Fornecedor/Troca: <strong>${esc(c.nome)}</strong> (${esc(c.telefone)}) • Pede: <strong>${reais(m.valor_pedido)}</strong> • Loja ofereceu: <strong>${reais(m.valor_oferecido_loja)}</strong>`,
                html: `
                    <div class="drawer-lead-list">
                        <div class="drawer-c2b-card">
                            <div>
                                <div class="opp-kanban-card-name">Compradores com demanda ativa</div>
                                <div class="drawer-c2b-meta">${matches.length} cliente(s) procurando este modelo</div>
                            </div>
                            <button type="button" class="btn-export drawer-action-btn" id="btnAtenderCompradores">${ic('play')} Atender compradores</button>
                        </div>
                        ${matches.map(comp => `
                            <div class="drawer-c2b-card">
                                <div>
                                    <div class="opp-kanban-card-name">${esc(comp.nome)}</div>
                                    <div class="drawer-c2b-meta">${esc(comp.telefone)} • ${esc(shortName(comp.vendedor_principal))} • parada há ${comp._diasParado ?? 0}d</div>
                                </div>
                                <div class="drawer-c2b-actions">
                                    <a class="btn-icon btn-chatguru" data-action="chatguru" data-id="${esc(comp.id)}" href="${esc(chatguruUrl(comp.id) || '#')}" target="_blank" rel="noopener">${ic('message')}</a>
                                    <button type="button" class="btn-view-lead drawer-c2b-btn" data-ficha="${esc(comp.id)}">Ficha</button>
                                </div>
                            </div>
                        `).join('')}
                    </div>
                `,
                onMount: el => {
                    el.querySelector('#btnAtenderCompradores')?.addEventListener('click', () => {
                        window.atenderListaEspecifica(matches.map(x => x.id), `Compradores ${m.modelo}`);
                    });
                }
            });
        });
    }
}

// FAIXAS_PRECO fica em operacao.js (a mesma lista vale para o estoque em dinheiro)
const faixaPreco = p => p == null ? 'sem preço' : FAIXAS_PRECO.find(([a, b]) => p >= a && p < b)[2];

// Procura × oferta × giro por categoria, marca ou faixa de preço: onde comprar mais e onde segurar
function renderGiro(R) {
    const por = document.getElementById('giroPor').value;
    const grupoDe = {
        categoria: it => it._categoria || 'Não identificada',
        marca: it => it.marca || '—',
        preco: it => faixaPreco(precoFinal(it)),
    }[por];
    const leadsDo = {
        categoria: (g, c) => (c.categoria || 'Não identificada') === g,
        marca: (g, c) => (c.marca || '').toUpperCase() === g.toUpperCase(),
        preco: (g, c) => c._estoque.some(it => faixaPreco(precoFinal(it)) === g),
    }[por];
    const grupos = {};
    const novo = g => grupos[g] = grupos[g] || { grupo: g, noSite: [], saidas: [] };
    ESTOQUE.forEach(it => novo(grupoDe(it)).noSite.push(it));
    GIRO.forEach(it => novo(grupoDe(it)).saidas.push(it));
    const linhas = Object.values(grupos).map(g => {
        const idades = g.noSite.map(diasNaLoja).filter(x => x != null);
        const giro = g.saidas.map(diasNaLoja).filter(x => x != null);
        const leads = R.filter(c => leadsDo(g.grupo, c)).length;
        return {
            grupo: g.grupo, noSite: g.noSite.length, idade: idades.length ? median(idades) : null,
            paradas: g.noSite.filter(motoParada).length, saidas: g.saidas.length, giro: giro.length ? median(giro) : null,
            leads, porMoto: g.noSite.length ? leads / g.noSite.length : null,
        };
    });
    // Sinal relativo à média da loja: muita procura por moto e giro rápido → comprar mais;
    // pouca procura por moto ou metade parada → segurar compra / rever preço
    const comMoto = linhas.filter(l => l.porMoto != null);
    const mediaPorMoto = comMoto.length ? comMoto.reduce((s, l) => s + l.leads, 0) / Math.max(1, comMoto.reduce((s, l) => s + l.noSite, 0)) : null;
    const giros = linhas.map(l => l.giro).filter(x => x != null);
    const giroMedio = giros.length ? median(giros) : null;
    linhas.forEach(l => {
        l.sinal = '';
        // Grupo desconhecido é falha de identificação (modelo do site sem lead parecido), não sinal de compra
        if (mediaPorMoto == null || ['Não identificada', 'sem preço', '—'].includes(l.grupo)) return;
        const procuraAlta = l.porMoto != null ? l.porMoto >= mediaPorMoto * 1.5 : l.leads >= 5;
        if (procuraAlta && (l.giro == null || giroMedio == null || l.giro <= giroMedio)) l.sinal = 'comprar mais';
        else if ((l.porMoto != null && l.porMoto <= mediaPorMoto * 0.6) || (l.noSite >= 2 && l.paradas / l.noSite >= 0.5)) l.sinal = 'segurar / rever preço';
    });
    renderDataTable('tblGiro', [
        { key: 'grupo', label: { categoria: 'Categoria', marca: 'Marca', preco: 'Faixa de preço' }[por] },
        { key: 'noSite', label: 'No site', num: true, fmt: fmt },
        { key: 'idade', label: 'Idade mediana', num: true, fmt: v => v == null ? '—' : Math.round(v) + ' dias' },
        { key: 'paradas', label: 'Paradas', num: true, fmt: fmt, bad: v => v > 0 },
        { key: 'saidas', label: 'Saíram (180 dias)', num: true, fmt: fmt },
        { key: 'giro', label: 'Dias até sair (mediana)', num: true, fmt: v => v == null ? '—' : Math.round(v) + ' dias', title: 'Da entrada no estoque (RevendaMais), quando conhecida, ou do anúncio no site, até a saída' },
        { key: 'leads', label: 'Leads no período', num: true, fmt: fmt },
        { key: 'porMoto', label: 'Leads por moto no site', num: true, fmt: v => v == null ? '—' : v.toFixed(1).replace('.', ','), title: 'Procura ÷ oferta: alto = demanda maior que o estoque' },
        { key: 'sinal', label: 'Sinal', title: 'Comparado com a média da loja. É um ponto de partida: confira margem e preço de compra antes de decidir.' },
    ], linhas, { sort: 'leads' });
}

function renderProductsCommandDeck(resumo, R, modelos) {
    // 1. Demanda de Modelos
    const elDemanda = document.getElementById('bentoProdDemanda');
    if (elDemanda) {
        const d = resumo.demanda;
        const totLeads = d.totalLeadsComModelo || 0;
        const liderNome = d.lider ? (d.lider.nome || d.lider.modelo) : '—';
        const liderLeads = d.lider ? d.lider.leads : 0;
        const top3Rows = d.top3.map(m => {
            const mNome = m.nome || m.modelo;
            const pctShare = totLeads > 0 ? Math.round((m.leads / totLeads) * 100) : 0;
            return `<div class="sla-faixa-row"
                         data-tip-title="${esc(mNome)}"
                         data-tip-hero="${fmt(m.leads)} leads (${pctShare}% da procura)"
                         data-tip-rows="Vendas confirmadas: ${m.vendas || 0} | Propostas: ${m.propostas || 0} | Sem estoque: ${m.estoque || 0}"
                         data-tip-foot="Clique para filtrar na tabela de modelos">
                        <span class="sla-faixa-label"><span class="status-dot-sm fill-tone-primary"></span>${esc(mNome)}</span>
                        <div class="sellers-pilar-bar-wrap">
                            <div class="bento-gargalo-track"><div class="bento-gargalo-fill fill-tone-primary" style="width:${pctShare}%"></div></div>` + // estilo inline dinâmico: largura calculada em tempo real
                            `<strong class="sla-faixa-val">${fmt(m.leads)}</strong>
                        </div>
                    </div>`;
        }).join('');

        elDemanda.innerHTML = `
            <div class="cmd-card-head">
                <div>
                    <span class="cmd-card-kicker">${ic('moto')} Demanda de modelos</span>
                    <div class="cmd-hero-row">
                        <span class="cmd-hero-val">${fmt(totLeads)}</span>
                        <span class="cmd-hero-unit">leads no período</span>
                    </div>
                </div>
                <span class="badge badge-primary">${d.totalModelos} modelos pedidos</span>
            </div>
            <div class="task-prog-list">
                ${top3Rows || vazioHTML('Sem demanda no período.', acaoDoFiltro(), { classe: 'empty-inline' })}
            </div>
            <div class="cmd-card-foot">
                <span>Líder: <strong>${esc(liderNome)}</strong> (${fmt(liderLeads)})</span>
                <button type="button" class="btn-link cmd-foot-cta" id="btnScrollModelos">Ver ranking →</button>
            </div>
        `;
    }

    // 2. Gargalo de Compra / Sem Estoque
    const elFalta = document.getElementById('bentoProdSemEstoque');
    if (elFalta) {
        const s = resumo.semEstoque;
        const totPerdidos = s.totalPerdidos || 0;
        const topFaltaRows = s.top3Falta.map(m => {
            const mNome = m.nome || m.modelo;
            const pctFalta = totPerdidos > 0 ? Math.round((m.estoque / totPerdidos) * 100) : 0;
            return `<div class="sla-faixa-row"
                         data-tip-title="${esc(mNome)}"
                         data-tip-hero="${fmt(m.estoque)} leads perdidos por falta"
                         data-tip-rows="Total de procura: ${fmt(m.leads)} leads | Sugestão: comprar para estoque"
                         data-tip-foot="Clique para ver no gráfico o que comprar">
                        <span class="sla-faixa-label"><span class="status-dot-sm fill-tone-danger"></span>${esc(mNome)}</span>
                        <div class="sellers-pilar-bar-wrap">
                            <div class="bento-gargalo-track"><div class="bento-gargalo-fill fill-tone-danger" style="width:${pctFalta}%"></div></div>` + // estilo inline dinâmico: largura calculada em tempo real
                            `<strong class="sla-faixa-val">${fmt(m.estoque)}</strong>
                        </div>
                    </div>`;
        }).join('');

        elFalta.innerHTML = `
            <div class="cmd-card-head">
                <div>
                    <span class="cmd-card-kicker">${ic('alert')} Perdidos sem estoque</span>
                    <div class="cmd-hero-row">
                        <span class="cmd-hero-val">${fmt(totPerdidos)}</span>
                        <span class="cmd-hero-unit">perdas por falta</span>
                    </div>
                </div>
                <span class="badge ${totPerdidos > 0 ? 'badge-danger' : 'badge-success'}">${s.modelosFaltaCount} modelos com falta</span>
            </div>
            <div class="task-prog-list">
                ${topFaltaRows || vazioHTML('Nenhuma perda por falta de moto no período.', { id: 'estoque', rotulo: 'Ver o estoque' }, { classe: 'empty-inline' })}
            </div>
            <div class="cmd-card-foot">
                <span>Principal: <strong>${s.principalFalta ? esc(s.principalFalta.nome || s.principalFalta.modelo) : 'Nenhum'}</strong></span>
                <button type="button" class="btn-link cmd-foot-cta" id="btnScrollSemEstoque">O que comprar →</button>
            </div>
        `;
    }

    // 3. Saúde & Giro do Estoque
    const elGiro = document.getElementById('bentoProdGiro');
    if (elGiro) {
        const g = resumo.giro;
        const totSite = g.totalNoSite || 1;
        const pChegou = Math.round((g.chegaramCount / totSite) * 100);
        const pParadas = Math.round((g.paradasCount / totSite) * 100);
        const pAtivas = Math.max(0, 100 - pChegou - pParadas);

        elGiro.innerHTML = `
            <div class="cmd-card-head">
                <div>
                    <span class="cmd-card-kicker">${ic('snowflake')} Saúde & giro do estoque</span>
                    <div class="cmd-hero-row">
                        <span class="cmd-hero-val">${g.pctSaudavel}%</span>
                        <span class="cmd-hero-unit">estoque ativo (&lt;45d)</span>
                    </div>
                </div>
                <span class="badge ${g.pctSaudavel >= 70 ? 'badge-success' : 'badge-warning'}">${g.totalNoSite} motos no site</span>
            </div>
            <div class="sla-bar-section"
                 data-tip-title="Composição e Idade do Estoque"
                 data-tip-hero="${g.pctSaudavel}% saudável"
                 data-tip-rows="Novas (≤7d): ${g.chegaramCount} (${pChegou}%) | Ativas (8–44d): ${Math.max(0, g.totalNoSite - g.chegaramCount - g.paradasCount)} (${pAtivas}%) | Paradas (≥45d): ${g.paradasCount} (${pParadas}%) | Preço reduzido: ${g.reduzidasCount} motos"
                 data-tip-foot="Giro mediano: ${g.medianaDiasGiro ? g.medianaDiasGiro + ' dias' : 'em cálculo'}">
                <div class="sla-bar-meta">
                    <span>Novas (${pChegou}%)</span>
                    <span>Ativas (${pAtivas}%)</span>
                    <span>Paradas (${pParadas}%)</span>
                </div>
                <div class="sla-stacked-bar">
                    <div class="sla-seg-fast" style="width:${pChegou}%"></div>` + // estilo inline dinâmico: largura calculada em tempo real
                    `<div class="sla-seg-mid" style="width:${pAtivas}%"></div>` + // estilo inline dinâmico: largura calculada em tempo real
                    `<div class="sla-seg-slow" style="width:${pParadas}%"></div>` + // estilo inline dinâmico: largura calculada em tempo real
                `</div>
            </div>
            <div class="cmd-tick-section">
                <div class="sla-faixa-row">
                    <span class="sla-faixa-label">${ic('sparkles')} Chegaram (≤7d): <strong>${g.chegaramCount}</strong></span>
                    <span class="sla-faixa-label">${ic('tag')} Reduzidas: <strong>${g.reduzidasCount}</strong></span>
                    <span class="sla-faixa-label">${ic('snowflake')} Paradas (≥45d): <strong>${g.paradasCount}</strong></span>
                </div>
            </div>
            <div class="cmd-card-foot">
                <span>Giro mediano: <strong>${g.medianaDiasGiro ? g.medianaDiasGiro + ' dias' : '—'}</strong></span>
                <button type="button" class="btn-link cmd-foot-cta" id="btnScrollGiro">Análise de giro →</button>
            </div>
        `;
    }

    // 4. Captação C2B2C / Match de Compra
    const elCap = document.getElementById('bentoProdCaptacao');
    if (elCap) {
        const c = resumo.captacao;
        const topMatch = c.topMatch;

        elCap.innerHTML = `
            <div class="cmd-card-head">
                <div>
                    <span class="cmd-card-kicker">${ic('users')} Radar: comprar de cliente</span>
                    <div class="cmd-hero-row">
                        <span class="cmd-hero-val">${fmt(c.faltamNaLojaCount)}</span>
                        <span class="cmd-hero-unit">em falta na loja</span>
                    </div>
                </div>
                <span class="badge ${c.faltamNaLojaCount > 0 ? 'badge-success' : 'badge-primary'}">${c.comProcuraCount} com procura</span>
            </div>
            <div class="captacao-top-match-card"
                 data-tip-title="Oportunidade Imediata de Captação"
                 data-tip-hero="${topMatch ? esc(topMatch.moto) : 'Sem match ativo'}"
                 data-tip-rows="Clientes aguardando: ${topMatch ? topMatch.procura : 0} | Motos oferecidas no total: ${fmt(c.totalOferecidas)}"
                 data-tip-foot="Comprar do cliente que ofereceu para abastecer quem procura">
                <div class="captacao-top-match-title">${ic('flame')} Maior oportunidade: comprar de cliente</div>
                <div class="captacao-top-match-desc">${topMatch ? `<strong>${esc(topMatch.moto)}</strong> — ${topMatch.procura} cliente(s) procurando` : 'Nenhum match pendente no momento'}</div>
            </div>
            <div class="cmd-card-foot">
                <span>Total ofertadas: <strong>${fmt(c.totalOferecidas)} motos</strong></span>
                <button type="button" class="btn-link cmd-foot-cta" id="btnScrollCaptacao">Ver captação →</button>
            </div>
        `;
    }

    document.getElementById('btnScrollModelos')?.addEventListener('click', () => {
        abrirPainelDe('tblModelos');
        document.getElementById('tblModelos')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    });
    document.getElementById('btnScrollSemEstoque')?.addEventListener('click', () => {
        abrirPainelDe('chartSemEstoque');
        document.getElementById('chartSemEstoque')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    });
    document.getElementById('btnScrollGiro')?.addEventListener('click', () => {
        abrirPainelDe('tblGiro');
        document.getElementById('tblGiro')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    });
    document.getElementById('btnScrollCaptacao')?.addEventListener('click', () => {
        abrirPainelDe('tblCaptacao');
        document.getElementById('tblCaptacao')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    });
}

// Onde investir em anúncio (2026-10-21; regras em operacao.js). Canais: conversão com a venda real (RevendaMais
// pelo telefone ou confirmada pelo time), sem o período do topo (só conta quem já teve 21 dias para comprar); vendedor,
// canal e negócio valem. Motos: cliques no WhatsApp por visita no site, com os números da procura no site que a aba
// Estoque lê (estoque.js); sem eles, essa parte avisa e some.
function renderInvestir() {
    if (!document.getElementById('tblInvestirCanais')) return;
    const r = conversaoPorCanal(filaRows(), hojeISO(), dataDaVenda);
    const pctx = v => v == null ? '—' : `${(v * 100).toFixed(v < 0.1 ? 1 : 0).replace('.', ',')}%`;
    renderDataTable('tblInvestirCanais', [
        { key: 'canal', label: 'Canal' },
        { key: 'leads', label: 'Compradores', num: true, fmt: fmt, title: 'Querem comprar ou trocar, com o 1º contato há 21 dias ou mais' },
        { key: 'vendas', label: 'Vendas reais', num: true, fmt: fmt },
        { key: 'taxa', label: 'Conversão', num: true, fmt: pctx },
        { key: 'minimo', label: 'Faixa provável', num: true, html: l => `${pctx(l.minimo)} a ${pctx(l.maximo)}`, title: 'Intervalo de 95%: com poucos leads a faixa é larga e a taxa pode ser sorte' },
        { key: 'partVendas', label: '% das vendas', num: true, html: l => `${pctx(l.partVendas)} <span class="cell-sub">(${pctx(l.partLeads)} dos leads)</span>` },
        { key: 'diasAteCompra', label: 'Dias até comprar', num: true, fmt: v => v == null ? '—' : fmt(v), title: 'Mediana do 1º contato até a compra' },
        { key: 'selo', label: 'Leitura', html: l => l.selo === 'rende mais' ? '<span class="badge badge-success">Rende mais</span>'
            : l.selo === 'rende menos' ? '<span class="badge badge-danger">Rende menos</span>' : '<span class="cell-sub">na média ou pouco dado</span>' },
    ], r.linhas, { sort: 'vendas', onRow: l => drillTo(`canal ${l.canal}`, c => (c.canal || 'Não identificado') === l.canal) });
    const fortes = r.linhas.filter(l => l.selo === 'rende mais').map(l => l.canal), fracos = r.linhas.filter(l => l.selo === 'rende menos').map(l => l.canal);
    document.getElementById('investirCanaisInfo').textContent = r.total.leads
        ? `${fmt(r.total.leads)} compradores com o 1º contato até ${formatDia(r.limite)}: ${fmt(r.total.vendas)} ${r.total.vendas === 1 ? 'comprou' : 'compraram'} (${pctx(r.total.taxa)}). `
            + (fortes.length || fracos.length
                ? [fortes.length && `Rende mais que a média: ${fortes.join(', ')}.`, fracos.length && `Rende menos: ${fracos.join(', ')}.`].filter(Boolean).join(' ')
                : 'Nenhum canal se afasta da média com segurança: ainda é cedo para mudar onde anunciar.')
            + ' Não segue o período do topo.'
        : 'Sem compradores com 21 dias ou mais desde o 1º contato neste filtro.';

    // Motos no site: precisa dos números da procura no site (estoque.js); busca uma vez e redesenha quando chegam
    const temSite = typeof visitasDa === 'function' && typeof VISITAS_SITE !== 'undefined';
    const infoMotos = document.getElementById('investirMotosInfo');
    const tabelaMotos = document.getElementById('tblInvestirMotos').closest('.table-wrapper');
    if (!temSite || !VISITAS_SITE || !VISITAS_SITE.motos) {
        infoMotos.textContent = 'Sem os números de visitas do site ainda: a parte das motos aparece quando o painel conseguir ler a procura no site.';
        tabelaMotos.hidden = true;
        if (temSite && typeof buscarVisitasSite === 'function' && !renderInvestir._buscou) {
            renderInvestir._buscou = true;
            buscarVisitasSite().then(() => { if (VISITAS_SITE && currentTab === 'products') renderInvestir(); });
        }
        return;
    }
    const comSite = ESTOQUE.map(it => ({ it, v: visitasDa(it) })).filter(x => x.v);
    const soma = comSite.reduce((s, x) => ({ visitas: s.visitas + (x.v.visitas30d || 0), cliques: s.cliques + (x.v.whatsapp30d || 0) }), { visitas: 0, cliques: 0 });
    const media = { visitas: comSite.length ? soma.visitas / comSite.length : 0, clique: soma.visitas ? soma.cliques / soma.visitas : 0 };
    const linhas = comSite.map(({ it, v }) => ({
        nome: it.nome, it, visitas: v.visitas30d || 0, cliques: v.whatsapp30d || 0, simulacoes: v.simulacoes30d || 0,
        clique: v.visitas30d ? (v.whatsapp30d || 0) / v.visitas30d : null,
        conversas: D.conversas.filter(c => c._estoque && c._estoque.includes(it)).length,
        sugestao: sugestaoAnuncioMoto(v, media),
    })).sort((a, b) => (!!b.sugestao - !!a.sugestao) || (b.visitas - a.visitas));
    tabelaMotos.hidden = false;
    renderDataTable('tblInvestirMotos', [
        { key: 'nome', label: 'Moto no site' },
        { key: 'visitas', label: 'Visitas (30 dias)', num: true, fmt: fmt },
        { key: 'cliques', label: 'Cliques no WhatsApp', num: true, fmt: fmt },
        { key: 'clique', label: 'Cliques por visita', num: true, fmt: pctx },
        { key: 'simulacoes', label: 'Simulações', num: true, fmt: fmt },
        { key: 'conversas', label: 'Conversas que pediram', num: true, fmt: fmt },
        { key: 'sugestao', label: 'Sugestão', html: l => l.sugestao === 'impulsionar' ? '<span class="badge badge-success">Impulsionar</span>'
            : l.sugestao === 'rever anúncio' ? '<span class="badge badge-warning">Rever anúncio</span>' : '' },
    ], linhas, { porPagina: 15 });
    const imp = linhas.filter(l => l.sugestao === 'impulsionar').length, rev = linhas.filter(l => l.sugestao === 'rever anúncio').length;
    infoMotos.textContent = `No site, em média ${pctx(media.clique)} das visitas viram clique no WhatsApp. `
        + `Impulsionar (${fmt(imp)}): pouco vista, mas quem vê chama o dobro da média; levar mais gente ao anúncio rende. `
        + `Rever anúncio (${fmt(rev)}): muito vista e pouca gente chama; conferir preço, fotos e texto.`
        + `${VISITAS_SITE.sintetico ? ' Visitas simuladas.' : ''}`;
}

// Estoque em dinheiro (2026-10-21; regras em operacao.js). Lista de compra e captação: quem perdeu por falta de moto
// no período do topo (como o gráfico "Procuradas e sem estoque"), por modelo, com o preço de referência (mediana das
// unidades do modelo que passaram pela loja), se há na loja agora, quantos clientes oferecem o modelo (captação) e em
// quantos dias ele costuma vender. E o que aconteceu depois de cada redução de preço (interessados novos e venda).
const mediana = v => { if (!v.length) return null; const s = [...v].sort((a, b) => a - b), k = s.length >> 1; return s.length % 2 ? s[k] : (s[k - 1] + s[k]) / 2; };
const unidadesDoModelo = (lista, k) => lista.filter(it => (it._chaves || []).includes(k));
function renderEstoqueEmDinheiro(R) {
    if (!document.getElementById('tblDinheiroModelos')) return;
    const oferecidos = new Map();
    filaRows().forEach(c => {
        const m = !c._fechado && c._diasParado != null && c._diasParado <= 180 && motoOferecida(c);
        if (m) { const k = modeloKey(m.modelo); oferecidos.set(k, (oferecidos.get(k) || 0) + 1); }
    });
    const ref = {
        precoModelo: k => mediana(unidadesDoModelo(ESTOQUE.concat(SAIDAS), k).map(it => it.preco).filter(p => p > 0)),
        naLoja: k => unidadesDoModelo(ESTOQUE, k).length,
        oferecendo: k => oferecidos.get(k) || 0,
        giro: k => { const d = mediana(unidadesDoModelo(GIRO, k).map(diasNaLoja).filter(x => x != null)); return d == null ? null : Math.round(d); },
    };
    const r = procuraPerdida(R.filter(c => c.gargalo_cod === 'SEM_ESTOQUE' && !c._venda), ref);
    const acaoHTML = a => ({
        'comprar': '<span class="badge badge-danger">Comprar</span>',
        'captar com cliente': '<span class="badge badge-success">Captar com cliente</span>',
        'já tem: chamar de volta': '<span class="badge badge-primary">Já tem: chamar de volta</span>',
    })[a] || '<span class="cell-sub">observar</span>';
    renderDataTable('tblDinheiroModelos', [
        { key: 'nome', label: 'Modelo pedido' },
        { key: 'perdidos', label: 'Perderam por falta', num: true, fmt: fmt },
        { key: 'valor', label: 'Valor procurado', num: true, fmt: v => v ? reais(v) : '—', title: 'Perderam × preço de referência: o valor das motos pedidas, não faturamento perdido' },
        { key: 'preco', label: 'Preço de referência', num: true, fmt: v => v ? reais(v) : '—', title: 'Mediana das unidades do modelo que passaram pela loja; sem elas, o que os clientes disseram que podem pagar' },
        { key: 'faixa', label: 'Faixa' },
        { key: 'naLoja', label: 'Na loja', num: true, fmt: fmt },
        { key: 'oferecendo', label: 'Clientes oferecendo', num: true, fmt: fmt, title: 'Clientes querendo vender ou consignar este modelo (últimos 180 dias)' },
        { key: 'giro', label: 'Dias para vender', num: true, fmt: v => v == null ? '—' : fmt(v), title: 'Mediana de dias na loja das unidades do modelo que já venderam' },
        { key: 'acao', label: 'O que fazer', html: l => acaoHTML(l.acao) },
    ], r.modelos.map(m => ({ ...m, nome: nomeModelo(m.key) })), { porPagina: 15, sort: 'perdidos',
        onRow: l => drillTo(`perderam ${nomeModelo(l.key)} por falta`, c => c._mk === l.key && c.gargalo_cod === 'SEM_ESTOQUE') });
    renderDataTable('tblDinheiroFaixas', [
        { key: 'faixa', label: 'Faixa de preço' },
        { key: 'perdidos', label: 'Perderam por falta', num: true, fmt: fmt },
        { key: 'modelos', label: 'Modelos', num: true, fmt: fmt },
        { key: 'valor', label: 'Valor procurado', num: true, fmt: v => v ? reais(v) : '—' },
    ], r.faixas);
    const conta = a => r.modelos.filter(m => m.acao === a).length;
    document.getElementById('dinheiroInfo').textContent = r.total.perdidos
        ? `${fmt(r.total.perdidos)} clientes perderam por falta de moto no período, procurando ${reais(r.total.valor)} em motos`
            + `${r.total.semPreco ? ` (${fmt(r.total.semPreco)} sem preço de referência)` : ''}. `
            + `Comprar: ${fmt(conta('comprar'))} modelo(s) • captar com cliente: ${fmt(conta('captar com cliente'))} • `
            + `já tem e dá para chamar de volta: ${fmt(conta('já tem: chamar de volta'))}. É o valor das motos pedidas, não faturamento perdido.`
        : 'Ninguém perdeu por falta de moto no período do filtro.';

    const base = filaRows();
    const interessados = (it, ini, fim) => base.filter(c => {
        const d = (c.primeira_msg_iso || '').slice(0, 10);
        return c._mk && (it._chaves || []).includes(c._mk) && d >= ini && d < fim;
    }).length;
    const e = efeitoReducoes(ESTOQUE.concat(SAIDAS), interessados, hojeISO());
    renderDataTable('tblDinheiroReducoes', [
        { key: 'nome', label: 'Moto' },
        { key: 'dia', label: 'Baixou em', fmt: v => formatDia(v) },
        { key: 'valor', label: 'Redução', num: true, html: l => `${esc(reais(l.valor))} <span class="cell-sub">(${Math.round(l.pct * 100)}%)</span>` },
        { key: 'antes', label: 'Interessados 14 dias antes', num: true, fmt: fmt },
        { key: 'depois', label: '14 dias depois', num: true, fmt: fmt, good: v => v > 0 },
        { key: 'vendeu', label: 'Vendeu em 30 dias', fmt: v => v ? 'sim' : 'não' },
    ], e.linhas, { porPagina: 10 });
    const s = e.resumo;
    document.getElementById('reducoesInfo').textContent = s.reducoes
        ? `${fmt(s.reducoes)} redução(ões) com 14 dias já passados: ${fmt(s.antes)} interessados novos nos 14 dias antes e ${fmt(s.depois)} nos 14 depois; `
            + `${fmt(s.mais)} tiveram mais interessados depois e ${fmt(s.vendidas)} venderam em até 30 dias. Mostra o que aconteceu depois da baixa, não prova que foi por causa dela.`
        : 'Nenhuma redução de preço com 14 dias já passados para comparar.';
}

function renderProducts(R) {
    const modelos = agruparModelos(R).sort((a, b) => b.leads - a.leads);
    const estoqueAdaptado = ESTOQUE.map(it => ({
        ...it,
        dias: diasNaLoja(it),
        reducao: reducaoPreco(it),
        _parada: motoParada(it),
        _chegouAgora: chegouAgora(it),
    }));
    const giroAdaptado = GIRO.map(it => ({ ...it, giro: diasNaLoja(it) }));
    const captacaoLinhas = obterLinhasCaptacao();
    const resumo = resumoProdutosEstoque(modelos, estoqueAdaptado, SAIDAS, giroAdaptado, captacaoLinhas);
    renderProductsCommandDeck(resumo, R, modelos);

    renderEstoque(R);
    renderCaptacao();
    renderInvestir();
    renderEstoqueEmDinheiro(R);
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
        data: { labels: est.map(m => nomeModelo(m.key)), datasets: [{ data: est.map(m => m.estoque), backgroundColor: 'rgba(255,69,58,0.75)', borderRadius: 5 }] },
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
                  borderColor: '#ffcc00', backgroundColor: '#ffcc00', yAxisID: 'y2' },
                { type: 'bar', label: 'Leads', data: cats.map(([, n]) => n), backgroundColor: 'rgba(10,132,255,0.6)', borderRadius: 5 },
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
                { label: 'Leads', data: FAIXAS_ANO.map(f => R.filter(c => { const a = anoDe(c); return a && f[1](a); }).length), backgroundColor: 'rgba(100,210,255,0.7)', borderRadius: 5 },
                { label: 'Chegaram a proposta', data: FAIXAS_ANO.map(f => R.filter(c => { const a = anoDe(c); return a && f[1](a) && c._proposta; }).length), backgroundColor: 'rgba(255,204,0,0.75)', borderRadius: 5 },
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
    const linhas = agruparModelos(R).filter(m => (m.leads >= min || m.vendasRM > 0)
        && (!busca || `${m.nome} ${m.marca} ${m.categoria}`.toLowerCase().includes(busca)));
    const comRM = !escopoCarteira && (VENDAS_RM.length > 0 || DEVOLUCOES_RM.length > 0);
    const cols = [
        { key: 'nome', label: 'Modelo' },
        { key: 'marca', label: 'Marca' },
        { key: 'categoria', label: 'Categoria' },
        { key: 'leads', label: 'Leads', num: true, fmt: fmt },
        { key: 'taxa', label: 'Chegou a proposta', num: true, html: r => r.leads ? pctComBarra(r.taxa, r.leads, 'primary') : '<span class="cell-sub">—</span>', good: v => v >= 0.5, title: '% dos leads do modelo que receberam valor/condição ou foram além (entre parênteses, quantos leads)' },
        { key: 'vendas', label: 'Vendas (WhatsApp)', num: true, fmt: fmt, good: v => v > 0, title: 'Vendas confirmadas originadas no WhatsApp' },
    ];
    if (comRM) cols.push(
        { key: 'vendasRM', label: 'Vendas loja (RM)', num: true, fmt: fmt, good: v => v > 0, title: 'Total de vendas reais lançadas no RevendaMais no período' },
        { key: 'devolucoesRM', label: 'Devoluções (RM)', num: true, fmt: fmt, bad: v => v > 0, title: 'Devoluções ao proprietário lançadas no RevendaMais no período' },
    );
    cols.push(
        { key: 'estoque', label: 'Perdidos sem estoque', num: true, fmt: fmt, bad: v => v >= 3 },
        { key: 'finRep', label: 'Crédito reprovado', num: true, fmt: fmt },
        { key: 'abertos', label: 'Em aberto (alta/média)', num: true, fmt: fmt, title: 'Leads com prioridade alta/média e atividade nos últimos 30 dias' },
    );
    renderDataTable('tblModelos', cols, linhas, { sort: 'leads', porPagina: 25, onRow: m => drillTo(`modelo ${nomeModelo(m.key)}`, c => c._mk === m.key) });
}
