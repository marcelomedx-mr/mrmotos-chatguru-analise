// Tela Visão geral (aba overview): números do período, comparação, gráficos, insights e cartões do resumo.
// Parte do painel que saiu do app.js (spec 019, frente H), sem mudar nada: script clássico no mesmo escopo global,
// carregado depois do app.js (ordem no index.html). Usa a base do app.js; as telas são desenhadas depois do DOMContentLoaded.

// ═══════════════════════════════════════════════
// VISÃO GERAL
// ═══════════════════════════════════════════════

function obterVendasReaisRM() {
    const lista = (typeof VENDAS_RM !== 'undefined' && VENDAS_RM.length > 0)
        ? VENDAS_RM
        : ((typeof window !== 'undefined' && window.VENDAS_RM && window.VENDAS_RM.length > 0) ? window.VENDAS_RM : []);
    const saidas = typeof SAIDAS !== 'undefined' ? SAIDAS : [];
    return filtrarVendasRM(lista, saidas, escopoCarteira);
}

function obterDevolucoesReaisRM() {
    const lista = (typeof DEVOLUCOES_RM !== 'undefined' && DEVOLUCOES_RM.length > 0)
        ? DEVOLUCOES_RM
        : ((typeof window !== 'undefined' && window.DEVOLUCOES_RM && window.DEVOLUCOES_RM.length > 0) ? window.DEVOLUCOES_RM : []);
    const saidas = typeof SAIDAS !== 'undefined' ? SAIDAS : [];
    return filtrarDevolucoesRM(lista, saidas, escopoCarteira);
}
if (typeof window !== 'undefined') {
    window.obterVendasReaisRM = obterVendasReaisRM;
    window.obterDevolucoesReaisRM = obterDevolucoesReaisRM;
}

function renderCommandDeckOverview(R) {
    const deck = document.getElementById('overviewCommandDeck');
    if (!deck) return;

    const refDia = (typeof REF !== 'undefined' && REF ? isoLocal(REF) : null) || hojeISO();
    const refAte = DIA_BASE.ate > refDia ? DIA_BASE.ate : refDia;   // com o SellFlux, o dia da base vai até a última leitura
    const rotuloDiaBase = refAte > refDia ? `${formatDia(refDia)} a ${formatDia(refAte)}` : formatDia(refDia);
    const mAtual = (refDia || '').slice(0, 7) || mesAtual();

    // ── CARD 1: VENDAS DA SEMANA & MÊS (RevendaMais / Bento) ──
    const elVendas = document.getElementById('bentoVendasSemana');
    if (elVendas) {
        const listaRM = obterVendasReaisRM();
        const devolucoesRM = obterDevolucoesReaisRM();
        const usarRM = !escopoCarteira && listaRM.length > 0;
        const refDiaRM = usarRM ? ((D.estoque?.fontes?.alertas_ate) || (listaRM[0]?.data) || refDia) : refDia;

        // Período do filtro do topo (7, 30, 90 dias, datas ou Tudo); sem data inicial, desde a primeira venda
        const baseConversasVendas = escopoCarteira ? filaRows() : D.conversas;   // respeita escopoCarteira
        const noIntervalo = (d, a, b) => Boolean(d) && d >= a && d <= b;
        const fimPer = G.ate || (refAte > refDiaRM ? refAte : refDiaRM);   // o fim do filtro, igual ao das conversas
        // Vendas do time pela data da venda (vendasPelaData, operacao.js; spec 019 A): sem data, fora de qualquer período
        const primeiraData = (usarRM ? listaRM.map(v => v.data) : vendasPelaData(baseConversasVendas, '', '', dataDaVenda).map(dataDaVenda))
            .filter(Boolean).sort()[0];
        const iniPer = G.de || (primeiraData && primeiraData < fimPer ? primeiraData : fimPer);
        const nDias = Math.round((new Date(fimPer + 'T12:00:00') - new Date(iniPer + 'T12:00:00')) / 86400000) + 1;
        const anterior = intervaloAnterior(iniPer, fimPer, G.dias) || { ini: somarDias(iniPer, -nDias), fim: somarDias(iniPer, -1) };
        const antIni = anterior.ini, antFim = anterior.fim;
        const temAnterior = Boolean(G.de);   // em "Tudo" não há período anterior para comparar
        const rotuloPeriodo = rotuloPeriodoG();
        const confirmadasEm = (a, b) => vendasPelaData(baseConversasVendas, a, b, dataDaVenda).length;
        const vendasPerRM = listaRM.filter(v => noIntervalo(v.data, iniPer, fimPer)).length;
        const vendasAntRM = listaRM.filter(v => noIntervalo(v.data, antIni, antFim)).length;
        const confirmadasPer = confirmadasEm(iniPer, fimPer);
        const confirmadasAnt = confirmadasEm(antIni, antFim);

        // Mês de referência: a meta é mensal, então o selo do mês não muda com o filtro
        const mRef = (refDiaRM || '').slice(0, 7) || mAtual;
        const vendasMesRM = listaRM.filter(v => (v.data || '').startsWith(mRef)).length;
        const devolucoesMesRM = devolucoesRM.filter(d => (d.data || '').startsWith(mRef)).length;
        const confirmadasMes = vendasDoMes(baseConversasVendas, mRef, dataDaVenda);

        const pendentes = contarVendasAConferir(filaRows(), vendaAConferir);
        const vendasPerExibidas = usarRM ? vendasPerRM : confirmadasPer;
        const vendasAntExibidas = usarRM ? vendasAntRM : confirmadasAnt;
        const totalVendasExibidas = usarRM ? vendasMesRM : confirmadasMes;
        const infoMeta = resumoMetaMes(totalVendasExibidas, typeof metas !== 'undefined' ? metas : null, mRef, pendentes);

        let tickHtml = '';
        if (infoMeta.temMeta) {
            const rowsTipMeta = usarRM
                ? `No mês (RevendaMais), ${ROTULO_DATA_DA_VENDA}: ${vendasMesRM} | Vendas confirmadas (time): ${confirmadasMes} | Sugeridas (IA) pendentes: ${pendentes} | Faltam para meta: ${infoMeta.faltam}`
                : `Vendas confirmadas pelo time no mês, ${ROTULO_DATA_DA_VENDA}: ${confirmadasMes} | Sugeridas (IA) pendentes: ${pendentes} | Faltam para meta: ${infoMeta.faltam}`;
            const footTipMeta = usarRM ? 'Fonte: RevendaMais + confirmações do time' : 'Fonte: confirmações do time no painel';
            tickHtml = `<div class="tick-bar" role="meter" aria-valuenow="${totalVendasExibidas}" aria-valuemin="0" aria-valuemax="${infoMeta.meta}"
                data-tip-title="Meta Mensal de Vendas"
                data-tip-hero="${totalVendasExibidas} de ${infoMeta.meta} (${infoMeta.percentual}%)"
                data-tip-badge="${totalVendasExibidas >= infoMeta.meta ? 'Meta atingida' : 'Em andamento'}"
                data-tip-rows="${esc(rowsTipMeta)}"
                data-tip-foot="${esc(footTipMeta)}">`;
            for (let i = 0; i < infoMeta.blocosVerdes; i++) tickHtml += '<div class="tick-seg filled-success"></div>';
            for (let i = 0; i < infoMeta.blocosLaranja; i++) tickHtml += '<div class="tick-seg filled-warning"></div>';
            for (let i = 0; i < infoMeta.blocosVazios; i++) tickHtml += '<div class="tick-seg"></div>';
            tickHtml += '</div>';
        } else {
            tickHtml = `<div class="tick-bar tick-bar--empty" aria-label="Sem meta definida para este mês">
                ${Array.from({ length: 24 }, () => '<div class="tick-seg"></div>').join('')}
            </div>`;
        }

        // Barras do período: por dia, semana ou mês, conforme o tamanho do filtro (baldesDoPeriodo)
        const MESES_CURTOS = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
        const baldes = baldesDoPeriodo(iniPer, fimPer);
        const statsBaldes = baldes.map(b => {
            const vRM = usarRM ? listaRM.filter(v => noIntervalo(v.data, b.ini, b.fim)) : [];
            return {
                ...b,
                rotulo: b.tipo === 'dia' ? b.ini.slice(8, 10) : b.tipo === 'semana' ? formatDia(b.ini).slice(0, 5) : MESES_CURTOS[+b.ini.slice(5, 7) - 1],
                titulo: b.ini === b.fim ? formatDia(b.ini) : `${formatDia(b.ini).slice(0, 5)} a ${formatDia(b.fim).slice(0, 5)}`,
                vendasRM: vRM.length,
                devRM: usarRM ? devolucoesRM.filter(v => noIntervalo(v.data, b.ini, b.fim)).length : 0,
                nomesRM: vRM.map(x => x.nome || x.veiculo).filter(Boolean),
                leads: baseConversasVendas.filter(c => noIntervalo(c._dia, b.ini, b.fim)).length,
                vendasConf: confirmadasEm(b.ini, b.fim),
            };
        });

        const maxBarVal = Math.max(1, ...statsBaldes.map(x => usarRM ? x.vendasRM : (x.vendasConf || x.leads)));

        let miniBarsHtml = `<div class="mini-day-bars${statsBaldes.length > 8 ? ' muitas' : ''}">`;   // muitas barras: rótulo em uma sim, outra não
        statsBaldes.forEach((item, idx) => {
            const hasVendaRM = usarRM && item.vendasRM > 0;
            const hasVendaConf = item.vendasConf > 0;
            const val = usarRM ? item.vendasRM : (item.vendasConf || item.leads);
            const hPct = val > 0 ? Math.max(20, Math.round((val / maxBarVal) * 100)) : 12;
            const barToneCls = hasVendaRM ? 'has-sales' : (hasVendaConf ? 'fill-tone-info' : (item.leads > 0 ? 'has-leads' : ''));
            const nomesCurtos = item.nomesRM.length > 6 ? `${item.nomesRM.slice(0, 6).join(', ')} e mais ${item.nomesRM.length - 6}` : item.nomesRM.join(', ');
            const heroText = usarRM ? `${item.vendasRM} venda(s) RevendaMais` : `${item.vendasConf} venda(s) confirmada(s) pelo time`;
            const rowsText = usarRM
                ? `${nomesCurtos ? `Modelos: ${nomesCurtos} | ` : ''}Vendas RevendaMais: ${item.vendasRM} | Devoluções: ${item.devRM} | Confirmadas (time): ${item.vendasConf} | Leads recebidos: ${item.leads}`
                : `Leads: ${item.leads} | Vendas confirmadas pelo time: ${item.vendasConf}`;

            miniBarsHtml += `<div class="bento-day-col"
                data-tip-title="${esc(item.titulo)}"
                data-tip-hero="${esc(heroText)}"
                data-tip-badge="${hasVendaRM ? 'RevendaMais' : (hasVendaConf ? 'Time' : 'Movimento')}"
                data-tip-rows="${esc(rowsText)}"
                data-tip-foot="Passe o mouse nas outras barras para comparar">
                <div class="bento-day-bar-wrap">`
                + `<div class="bento-day-bar ${barToneCls}" style="height:${hPct}%"></div>` // estilo inline dinâmico: altura calculada em tempo real
                + `</div>
                <span class="bento-day-lbl${idx === statsBaldes.length - 1 ? ' is-today' : ''}">${esc(item.rotulo)}</span>
            </div>`;
        });
        miniBarsHtml += '</div>';

        // Comparação com o período anterior de mesmo tamanho (não existe em "Tudo")
        const difPer = vendasPerExibidas - vendasAntExibidas;
        const pctDifPer = vendasAntExibidas > 0 ? Math.round((difPer / vendasAntExibidas) * 100) : 0;
        const deltaPerHtml = temAnterior && vendasAntExibidas > 0 && pctDifPer !== 0
            ? `<span class="cmd-hero-delta ${difPer >= 0 ? 'text-tone-success' : 'text-tone-danger'}" title="${esc(`${fmt(vendasAntExibidas)} no período anterior (${formatDia(antIni)} a ${formatDia(antFim)})`)}">${formatarVariacaoSeta(pctDifPer)} vs período anterior</span>`
            : '';

        const rotuloFontePer = usarRM ? `Vendas RevendaMais (${rotuloPeriodo})` : `Vendas confirmadas pelo time (${rotuloPeriodo})`;
        const rotuloMesFonte = usarRM
            ? `No mês (RevendaMais): ${fmt(vendasMesRM)}${infoMeta.temMeta ? `/${fmt(infoMeta.meta)}` : ''}`
            : `No mês (time): ${fmt(confirmadasMes)}${infoMeta.temMeta ? `/${fmt(infoMeta.meta)}` : ''}`;
        // "Definir meta" só para quem pode gravar a meta (spec 019 C); o vendedor vê só o aviso
        const blocoMetaHtml = infoMeta.temMeta
            ? `<div class="cmd-sub-note">${infoMeta.percentual}% da meta · ${ROTULO_DATA_DA_VENDA}${usarRM && devolucoesMesRM > 0 ? ` · ${devolucoesMesRM} dev.` : ''}</div>`
            : `<div class="cmd-sub-note">
                <span>${esc(infoMeta.rotulo)} · ${ROTULO_DATA_DA_VENDA}${usarRM && devolucoesMesRM > 0 ? ` · ${devolucoesMesRM} dev.` : ''}</span>
                ${podeEditarMetas() ? `<button type="button" class="btn-link cmd-foot-cta" id="cmdBtnDefinirMeta">${esc(infoMeta.acao)} →</button>` : ''}
               </div>`;

        elVendas.innerHTML = `
            <div class="cmd-card-head">
                <div>
                    <span class="cmd-card-kicker">${ic('trophy')} ${esc(rotuloFontePer)}</span>
                    <div class="cmd-hero-row">
                        <span class="cmd-hero-val">${fmt(vendasPerExibidas)}</span>
                        <span class="cmd-hero-unit">${usarRM ? 'vendas no RevendaMais' : 'confirmadas'}</span>
                        ${deltaPerHtml}
                    </div>
                </div>
                <div>
                    <span class="badge ${infoMeta.temMeta && totalVendasExibidas >= infoMeta.meta ? 'badge-success' : 'badge-neutral'}">${esc(rotuloMesFonte)}</span>
                    ${blocoMetaHtml}
                </div>
            </div>
            <div class="cmd-tick-section">${tickHtml}</div>
            <div class="cmd-mini-days-section">${miniBarsHtml}</div>
            <div class="cmd-card-foot">
                ${pendentes > 0 ? `<button type="button" class="btn-link cmd-foot-cta text-tone-warning" id="cmdBtnConfirmarVendas">${ic('zap')} Conferir ${fmt(pendentes)} vendas sugeridas (IA) →</button>` : `<span class="text-tone-muted">${ic('check-circle')} Todas indicações conferidas</span>`}
                <button type="button" class="btn-link cmd-foot-cta" id="cmdBtnVerVendas">${usarRM ? 'RevendaMais →' : 'Ver confirmadas →'}</button>
            </div>
        `;
        document.getElementById('cmdBtnDefinirMeta')?.addEventListener('click', () => {
            editandoMetas = true;
            showTab('sellers');
            mostrarVistaTime('metas', { rolar: true });
            renderMetas();   // já aberta, a aba não redesenha sozinha: aqui ela precisa abrir os campos de edição
        });
        document.getElementById('cmdBtnConfirmarVendas')?.addEventListener('click', () => {
            const buscaEl = document.getElementById('oppBusca');
            if (buscaEl) buscaEl.value = '';
            filtroIdsFila = null;
            showTab('opportunities');
            aplicarFiltroFila('confirmar');
        });
        document.getElementById('cmdBtnVerVendas')?.addEventListener('click', () => {
            const cardLoja = document.getElementById('cardVendasLoja');
            if (usarRM && cardLoja && !cardLoja.hidden) {
                revelarVisao(cardLoja);
                cardLoja.scrollIntoView({ behavior: 'smooth', block: 'center' });
            } else {
                drillTo('vendas confirmadas pelo time', c => c._vendaStatus === 'confirmada');
            }
        });
    }

    // ── CARD 2: TAREFAS & FILA DO DIA (mesma base filaRows() e mesma janela em todos os 4 itens) ──
    const elTarefas = document.getElementById('bentoTarefasHoje');
    if (elTarefas) {
        const janelaFila = document.getElementById('oppJanela')?.value ?? '7';
        const tarefas = tarefasDaFila(filaDaTela(), { janela: janelaFila, prios: ['alta', 'media'] });   // = "Fila de hoje" da fila
        const { paraHoje, feitasHoje, totalTarefas, pctProgresso, quentes: nQuentes, followups: nFollows, plantao: nPlantao, match: nMatch } = tarefas;
        const rotuloJanela = janelaFila ? `${janelaFila} dias` : 'todas as datas';

        elTarefas.innerHTML = `
            <div class="cmd-card-head">
                <div>
                    <span class="cmd-card-kicker">${ic('zap')} Tarefas &amp; Fila do Dia</span>
                    <div class="cmd-hero-row">
                        <span class="cmd-hero-val">${fmt(paraHoje)}</span>
                        <span class="cmd-hero-unit--reg">leads nas 4 filas abaixo (${esc(rotuloJanela)})</span>
                    </div>
                </div>
                <span class="badge ${feitasHoje > 0 ? 'badge-success' : 'badge-neutral'}" title="Retomadas registradas na data de referência da base (${esc(rotuloDiaBase)})">${ic('check-circle')} ${fmt(feitasHoje)} feitas</span>
            </div>
            <div class="cmd-prog-section">
                <div class="cmd-prog-track"
                    data-tip-title="Progresso da Fila do Dia"
                    data-tip-hero="${pctProgresso}% das tarefas concluídas"
                    data-tip-badge="${feitasHoje} de ${totalTarefas} tarefas"
                    data-tip-rows="Concluídas na data da base (${rotuloDiaBase}): ${feitasHoje} | Pendentes nas 4 filas (${rotuloJanela}): ${paraHoje}">`
                    + `<div class="cmd-prog-fill fill-tone-primary" style="width:${pctProgresso}%"></div>` // estilo inline dinâmico: largura calculada em tempo real
                + `</div>
            </div>
            <div class="task-prog-list">
                <div class="task-prog-item" id="cmdTaskQuentes" role="button" tabindex="0"
                    data-tip-title="Esperando resposta"
                    data-tip-hero="${fmt(nQuentes)} leads esperando"
                    data-tip-badge="Prioridade Máxima"
                    data-tip-rows="Critério: Lead esperando resposta em horário comercial | Janela: ${esc(rotuloJanela)}"
                    data-tip-foot="Clique para abrir exatamente estes leads na fila">
                    <span class="task-prog-label">${ic('flame')} <strong class="text-tone-danger">Esperando resposta</strong></span>
                    <span class="task-prog-val">${fmt(nQuentes)}</span>
                </div>
                <div class="task-prog-item" id="cmdTaskFollows" role="button" tabindex="0"
                    data-tip-title="Follow-ups do Dia"
                    data-tip-hero="${fmt(nFollows)} clientes para retomar"
                    data-tip-badge="Follow-up"
                    data-tip-rows="Critério: Retomadas agendadas para hoje ou vencidas | Janela: ${esc(rotuloJanela)}"
                    data-tip-foot="Clique para abrir exatamente estes leads na fila">
                    <span class="task-prog-label">${ic('repeat')} <strong class="text-tone-primary">Follow-ups do dia</strong></span>
                    <span class="task-prog-val">${fmt(nFollows)}</span>
                </div>
                <div class="task-prog-item" id="cmdTaskPlantao" role="button" tabindex="0"
                    data-tip-title="Escreveram com a loja fechada"
                    data-tip-hero="${fmt(nPlantao)} leads sem retorno"
                    data-tip-badge="Loja fechada"
                    data-tip-rows="Critério: Chegaram fora do expediente e aguardam retorno | Janela: ${esc(rotuloJanela)}"
                    data-tip-foot="Clique para abrir exatamente estes leads na fila">
                    <span class="task-prog-label">${ic('moon')} <strong class="text-tone-primary">Escreveram com a loja fechada</strong></span>
                    <span class="task-prog-val">${fmt(nPlantao)}</span>
                </div>
                <div class="task-prog-item" id="cmdTaskMatch" role="button" tabindex="0"
                    data-tip-title="Moto que chegou para o cliente"
                    data-tip-hero="${fmt(nMatch)} oportunidades de aviso"
                    data-tip-badge="Moto que chegou"
                    data-tip-rows="Critério: Moto desejada entrou no estoque ou está na loja sem anúncio | Janela: ${esc(rotuloJanela)}"
                    data-tip-foot="Clique para abrir exatamente estes leads na fila">
                    <span class="task-prog-label">${ic('moto')} <strong class="text-tone-primary">Moto que chegou para o cliente</strong></span>
                    <span class="task-prog-val">${fmt(nMatch)}</span>
                </div>
            </div>
        `;
        const abrirItemTarefa = (grupo, itens) => {
            showTab('opportunities');
            document.getElementById('oppJanela').value = janelaFila;
            document.getElementById('oppBusca').value = '';
            aplicarFiltroFila(grupo, 'alta,media', itens.map(c => c.id));
        };
        document.getElementById('cmdTaskQuentes')?.addEventListener('click', () => abrirItemTarefa('aguardando', tarefas.itens.quentes));
        document.getElementById('cmdTaskFollows')?.addEventListener('click', () => abrirItemTarefa('followups', tarefas.itens.followups));
        document.getElementById('cmdTaskPlantao')?.addEventListener('click', () => abrirItemTarefa('aguardando', tarefas.itens.plantao));
        document.getElementById('cmdTaskMatch')?.addEventListener('click', () => abrirItemTarefa('chegou', tarefas.itens.match));
        renderHojeCelular(tarefas, janelaFila);   // celular: a mesma conta no número herói do Hoje
    }

    // ── CARD 3: VELOCÍMETRO SLA & GAUGE (4 Faixas de 1ª Resposta) ──
    const elSla = document.getElementById('bentoSlaGauge');
    if (elSla) {
        const semAtend = R.filter(c => c.funil === 'sem_atendimento');
        const t1rUtil = R.map(c => c.tempo_1a_resposta_util).filter(t => t != null && t >= 0);
        const t1rFora = R.filter(c => c._fora === true).map(c => c.tempo_1a_resposta).filter(t => t != null && t >= 0);

        // 4 faixas de tempo de 1ª resposta útil: a mesma conta do Atendimento (respostaRapidaUtil, spec 019 A). As três
        // primeiras são % das 1ªs respostas; quem ficou sem atendimento humano aparece só como número
        const faixas = respostaRapidaUtil(R);
        const n15 = faixas.rapidas, n60 = faixas.ate1h, nMais1h = faixas.depois1h;
        const nSemHumano = semAtend.length;
        const totLeads = faixas.respondidas || 1;

        const pctRapido = faixas.taxa == null ? 0 : Math.round(faixas.taxa * 100);
        const corGauge = pctRapido >= 70 ? 'var(--accent-success)' : pctRapido >= 40 ? 'var(--accent-warning)' : 'var(--accent-danger)';
        const nAbandonos = R.filter(c => c.gargalo_cod === 'VEND_NAO_SEGUIU' || c.gargalo_cod === 'SEM_RESPOSTA_VEND').length;

        elSla.innerHTML = `
            <div class="cmd-card-head">
                <span class="cmd-card-kicker">${ic('timer')} Tempo de resposta</span>
                <span class="cmd-sub-note">Útil: <strong>${t1rUtil.length ? formatMinutes(median(t1rUtil)) : '—'}</strong></span>
            </div>
            <div class="sla-gauge-row">
                <div class="sla-gauge-svg-wrap" tabindex="0" aria-label="${pctRapido}% das 1ªs respostas em até 15 minutos úteis"
                    data-tip-title="1ª resposta do vendedor"
                    data-tip-hero="${pctRapido}% em até 15 min úteis"
                    data-tip-badge="Base: ${fmt(faixas.respondidas)} 1ªs respostas"
                    data-tip-rows="Conta só o expediente útil | Vale qualquer 1ª mensagem, até o “oi” | No jogo, o “No prazo” é outra conta: só resposta com conteúdo | Mediana no expediente: ${t1rUtil.length ? formatMinutes(median(t1rUtil)) : '—'} | Fora de hora (mediana): ${t1rFora.length ? formatMinutes(median(t1rFora)) : '—'}">
                    <svg viewBox="0 0 120 68" class="sla-gauge-svg">
                        <path d="M 15,60 A 45,45 0 0 1 105,60" fill="none" stroke="var(--border-color)" stroke-width="9" stroke-linecap="round"/>
                        <path d="M 15,60 A 45,45 0 0 1 105,60" fill="none" stroke="${corGauge}" stroke-width="9" stroke-linecap="round" stroke-dasharray="141.37" stroke-dashoffset="${(141.37 * (1 - pctRapido / 100)).toFixed(1)}"/>
                        <text x="60" y="50" text-anchor="middle" font-size="15" font-weight="700" fill="currentColor">${pctRapido}%</text>
                        <text x="60" y="63" text-anchor="middle" font-size="8" fill="var(--text-muted)">≤15 min útil</text>
                    </svg>
                </div>
                <div class="sla-gauge-copy">
                    <div class="cmd-sub-note">
                        <strong>${pctRapido}%</strong> das 1ªs respostas em até 15 min úteis (só o horário da loja). Vale qualquer mensagem, até o “oi”.
                    </div>
                    <div class="cmd-sub-note text-tone-muted">
                        Fora de hora: <strong>${t1rFora.length ? formatMinutes(median(t1rFora)) : '—'}</strong>
                    </div>
                </div>
            </div>

            <!-- Barra empilhada horizontal das 4 faixas com hover rico -->
            <div class="sla-bar-section">
                <div class="sla-stacked-bar" role="meter" aria-label="Distribuição do tempo de resposta"
                    data-tip-title="Distribuição do Tempo de 1ª Resposta"
                    data-tip-hero="${fmt(faixas.respondidas)} 1ªs respostas"
                    data-tip-badge="Minutos úteis"
                    data-tip-rows="Até 15 min úteis: ${fmt(n15)} (${pct(n15, totLeads)}) | 15–60 min úteis: ${fmt(n60)} (${pct(n60, totLeads)}) | Mais de 1 h útil: ${fmt(nMais1h)} (${pct(nMais1h, totLeads)}) | Sem atendimento humano: ${fmt(nSemHumano)} (fora da conta)"
                    data-tip-foot="Clique nas opções abaixo para filtrar a lista">`
                    + `<div class="sla-seg-fast" style="flex:${Math.max(1, n15)}"></div>` // estilo inline dinâmico: proporção flex calculada em tempo real
                    + `<div class="sla-seg-mid" style="flex:${Math.max(1, n60)}"></div>` // estilo inline dinâmico: proporção flex calculada em tempo real
                    + `<div class="fill-tone-orange" style="flex:${Math.max(1, nMais1h)}"></div>` // estilo inline dinâmico: proporção flex calculada em tempo real
                    + `<div class="sla-seg-slow" style="flex:${Math.max(1, nSemHumano)}"></div>` // estilo inline dinâmico: proporção flex calculada em tempo real
                + `</div>
            </div>

            <!-- Grade 2x2 de pílulas compactas e legíveis -->
            <div class="sla-faixas-grid">
                <div class="sla-faixa-row" id="cmdSla15" role="button" tabindex="0"
                    data-tip-title="Tempo Útil ≤ 15 min"
                    data-tip-hero="${fmt(n15)} leads (${pct(n15, totLeads)})"
                    data-tip-badge="Excelente"
                    data-tip-rows="Critério: 1ª resposta humana em até 15 min úteis | Performance: Alta chance de conversão"
                    data-tip-foot="Clique para ver estes leads na lista">
                    <span class="sla-faixa-label"><span class="dot dot-success"></span> ≤15 min úteis</span>
                    <strong class="sla-faixa-val">${fmt(n15)}</strong>
                </div>
                <div class="sla-faixa-row" id="cmdSla60" role="button" tabindex="0"
                    data-tip-title="Tempo Útil 15 a 60 min"
                    data-tip-hero="${fmt(n60)} leads (${pct(n60, totLeads)})"
                    data-tip-badge="Atenção"
                    data-tip-rows="Critério: Esperaram de 15 a 60 min de expediente"
                    data-tip-foot="Clique para ver estes leads na lista">
                    <span class="sla-faixa-label"><span class="dot dot-warning"></span> 15–60m</span>
                    <strong class="sla-faixa-val">${fmt(n60)}</strong>
                </div>
                <div class="sla-faixa-row" id="cmdSlaMais1h" role="button" tabindex="0"
                    data-tip-title="Tempo Útil Maior que 1 Hora"
                    data-tip-hero="${fmt(nMais1h)} leads (${pct(nMais1h, totLeads)})"
                    data-tip-badge="Gargalo"
                    data-tip-rows="Critério: Demora superior a 60 min úteis | Risco: Perda de interesse"
                    data-tip-foot="Clique para ver estes leads na lista">
                    <span class="sla-faixa-label"><span class="dot dot-orange"></span> &gt;1h útil</span>
                    <strong class="sla-faixa-val">${fmt(nMais1h)}</strong>
                </div>
                <div class="sla-faixa-row" id="cmdSlaSemHumano" role="button" tabindex="0"
                    data-tip-title="Sem Atendimento Humano"
                    data-tip-hero="${fmt(nSemHumano)} leads"
                    data-tip-badge="Crítico"
                    data-tip-rows="Critério: Apenas mensagem do robô ou lead abandonado | Fica fora da conta dos 15 min (não houve resposta para medir)"
                    data-tip-foot="Clique para ver leads sem atendimento humano">
                    <span class="sla-faixa-label"><span class="dot dot-danger"></span> S/ humano</span>
                    <strong class="sla-faixa-val text-tone-danger">${fmt(nSemHumano)}</strong>
                </div>
            </div>

            <div class="cmd-card-foot--compact">
                <span>Horário útil: <strong>08h às 18h</strong></span>
                <span id="cmdDrillAbandDeck" class="cmd-foot-cta text-tone-warning"
                    data-tip-title="Leads com Abandono / Sem Retorno"
                    data-tip-hero="${fmt(nAbandonos)} perdas registradas"
                    data-tip-badge="Vendedor não seguiu"
                    data-tip-rows="Critério: Conversas onde o cliente sumiu após falta de retorno do time"
                    data-tip-foot="Clique para ver na lista">${ic('zap')} Abandonos: <strong>${fmt(nAbandonos)}</strong></span>
            </div>
        `;
        document.getElementById('cmdSla15')?.addEventListener('click', () => drillTo('respondidos em até 15 min úteis', c => c.tempo_1a_resposta_util != null && c.tempo_1a_resposta_util <= 15));
        document.getElementById('cmdSla60')?.addEventListener('click', () => drillTo('respondidos entre 15 e 60 min úteis', c => c.tempo_1a_resposta_util != null && c.tempo_1a_resposta_util > 15 && c.tempo_1a_resposta_util <= 60));
        document.getElementById('cmdSlaMais1h')?.addEventListener('click', () => drillTo('esperaram mais de 1h por resposta útil', c => c.tempo_1a_resposta_util != null && c.tempo_1a_resposta_util > 60));
        document.getElementById('cmdSlaSemHumano')?.addEventListener('click', () => drillTo('leads sem atendimento humano', null, { filterFunnel: 'sem_atendimento' }));
        document.getElementById('cmdDrillAbandDeck')?.addEventListener('click', () => drillTo('loja não respondeu / não deu seguimento', c => c.gargalo_cod === 'VEND_NAO_SEGUIU' || c.gargalo_cod === 'SEM_RESPOSTA_VEND'));
    }

    // ── CARD 4: PULSO DO ESTOQUE & DEMANDA (Clawback / Scout) ──
    const elEstoque = document.getElementById('bentoEstoquePulso');
    if (elEstoque) {
        const rapido = ESTOQUE.filter(it => diasNaLoja(it) <= 15).length;
        const normal = ESTOQUE.filter(it => diasNaLoja(it) > 15 && diasNaLoja(it) < 30).length;
        const paradas = ESTOQUE.filter(motoParada).length;

        const dossies = typeof dossieAprovado === 'function' ? ESTOQUE.filter(dossieAprovado).length : 0;
        const semAn = (typeof SEM_ANUNCIO !== 'undefined' ? SEM_ANUNCIO.length : 0);
        const espSemAn = filaDaTela().filter(esperaSemAnuncio).length;
        const reduzidas = ESTOQUE.filter(it => reducaoPreco(it) > 0).length;

        elEstoque.innerHTML = `
            <div class="cmd-card-head">
                <div>
                    <span class="cmd-card-kicker">${ic('package')} Pulso do Estoque</span>
                    <div class="cmd-hero-row">
                        <span class="cmd-hero-val">${fmt(ESTOQUE.length)}</span>
                        <span class="cmd-hero-unit">motos no site</span>
                    </div>
                </div>
                <button type="button" class="btn-link cmd-foot-cta" id="cmdBtnVerEstoque">Ver estoque →</button>
            </div>
            <div class="stock-mix-section">
                <div class="stock-mix-bar${rapido + normal + paradas ? '' : ' stock-mix-vazia'}"
                    data-tip-title="Composição e Giro do Estoque"
                    data-tip-hero="${fmt(ESTOQUE.length)} motos cadastradas"
                    data-tip-badge="Pulso da Loja"
                    data-tip-rows="Giro Rápido (≤15d): ${rapido} motos (${pct(rapido, ESTOQUE.length || 1)}) | Giro Normal (16–29d): ${normal} motos (${pct(normal, ESTOQUE.length || 1)}) | Paradas (≥30d): ${paradas} motos (${pct(paradas, ESTOQUE.length || 1)})"
                    data-tip-foot="Clique para abrir a aba de estoque">`
                    // A fatia tem o tamanho do número: com Math.max(1, …) a barra saía em três terços iguais com 0/0/0 e
                    // dava um pedaço a quem tinha zero (análise de 09/11). Sem dado de giro, fica só o trilho cinza
                    // (fatia de zero fica escondida, para não deixar o vão dela na barra)
                    + `<div class="stock-seg-active" style="flex:${rapido}"${rapido ? '' : ' hidden'}></div>` // estilo inline dinâmico: proporção flex calculada em tempo real
                    + `<div class="stock-seg-new" style="flex:${normal}"${normal ? '' : ' hidden'}></div>` // estilo inline dinâmico: proporção flex calculada em tempo real
                    + `<div class="fill-tone-danger" style="flex:${paradas}"${paradas ? '' : ' hidden'}></div>` // estilo inline dinâmico: proporção flex calculada em tempo real
                + `</div>
                <div class="cmd-tick-meta">
                    <span><span class="dot dot-success"></span> ${rapido} rápido</span>
                    <span><span class="dot dot-info"></span> ${normal} normal</span>
                    <span><span class="dot dot-danger"></span> ${paradas} paradas</span>
                </div>
            </div>
            <div class="task-prog-list">
                <div class="task-prog-item" id="cmdStockDossie" role="button" tabindex="0"
                    data-tip-title="Dossiês Aprovados"
                    data-tip-hero="${fmt(dossies)} de ${fmt(ESTOQUE.length)} motos"
                    data-tip-badge="${Math.round((dossies / (ESTOQUE.length || 1)) * 100)}% do estoque"
                    data-tip-rows="Motos com PDF de vistoria e histórico gerados e aprovados para envio"
                    data-tip-foot="Clique para abrir a aba de estoque">
                    <span class="task-prog-label">${ic('file-text')} Dossiês aprovados</span>
                    <span class="task-prog-val">${fmt(dossies)} / ${fmt(ESTOQUE.length)}</span>
                </div>
                <div class="task-prog-item" id="cmdStockSemAnuncio" role="button" tabindex="0"
                    data-tip-title="Motos na Loja sem Anúncio"
                    data-tip-hero="${fmt(semAn)} motos fisicamente na loja"
                    data-tip-badge="${fmt(espSemAn)} na fila"
                    data-tip-rows="Entradas na loja que ainda não estão publicadas no site | Oportunidade: avisar clientes antes da publicação"
                    data-tip-foot="Clique para abrir o estoque">
                    <span class="task-prog-label">${ic('zap')} Na loja s/ anúncio</span>
                    <span class="task-prog-val">${fmt(semAn)} (${fmt(espSemAn)} fila)</span>
                </div>
                <div class="task-prog-item" id="cmdStockReduzidas" role="button" tabindex="0"
                    data-tip-title="Motos com Preço Reduzido"
                    data-tip-hero="${fmt(reduzidas)} motos em oportunidade"
                    data-tip-badge="Preço Baixou"
                    data-tip-rows="Motos com desconto recente no site | Oportunidade de reativar leads antigos"
                    data-tip-foot="Clique para abrir motos com desconto no estoque">
                    <span class="task-prog-label">${ic('tag')} Preço reduzido / Oportunidade</span>
                    <span class="task-prog-val">${fmt(reduzidas)} motos</span>
                </div>
            </div>
        `;
        document.getElementById('cmdBtnVerEstoque')?.addEventListener('click', () => showTab('stock'));
        document.getElementById('cmdStockDossie')?.addEventListener('click', () => showTab('stock'));
        document.getElementById('cmdStockSemAnuncio')?.addEventListener('click', () => showTab('stock'));
        document.getElementById('cmdStockReduzidas')?.addEventListener('click', () => showTab('stock'));
    }
}

function renderOverview(R) {
    if (typeof renderMinhaSemana === 'function') renderMinhaSemana();   // jogo do atendimento (gamificacao.js)
    if (typeof renderHoje8h === 'function') { renderHoje8h(); renderInteligencia(); }   // "Hoje às 8h" e Inteligência (gerente.js)
    if (typeof renderRelatorioDia === 'function') renderRelatorioDia();   // Relatório do dia (atendimento.js): só desenha aberto
    renderVendasLoja();
    renderCommandDeckOverview(R);
    // Vendas do período pela data da venda (spec 019 A): a conversa pode ter começado antes do período
    const vendidos = vendasPelaData(baseRows('', ''), G.de, G.ate, dataDaVenda);
    const confirmadas = vendidos.length;
    const sugeridas = R.filter(c => c._vendaStatus === 'sugerida').length;
    const compradores = R.filter(c => c.tipo_negocio === 'compra' || c.tipo_negocio === 'troca');
    const semAtend = R.filter(c => c.funil === 'sem_atendimento');
    const t1r = R.map(c => c.tempo_1a_resposta).filter(t => t != null && t >= 0);
    const t1rFora = R.filter(c => c._fora === true).map(c => c.tempo_1a_resposta).filter(t => t != null && t >= 0);
    const t1rUtil = R.map(c => c.tempo_1a_resposta_util).filter(t => t != null && t >= 0);
    const quentes = quentesAguardando();   // igual à fila: sem período
    const nDias = new Set(R.map(c => c._dia).filter(Boolean)).size || 1;

    // Comparação com a janela anterior de mesmo tamanho
    const ant = periodoAnterior();
    const A = ant ? ant.rows : null;
    const taxaProp = rows => rows.length ? rows.filter(c => c._proposta).length / rows.length : null;
    const medT1R = rows => { const t = rows.map(c => c.tempo_1a_resposta).filter(x => x != null && x >= 0); return t.length ? median(t) : null; };

    const vendasRMPeriodo = obterVendasReaisRM().filter(v => (!G.de || v.data >= G.de) && (!G.ate || v.data <= G.ate));
    // Mais vendas do time que da loja (RevendaMais ainda sem a venda lançada): a cobertura em % não faz sentido
    const cobTexto = vendasRMPeriodo.length && confirmadas <= vendasRMPeriodo.length ? ` • ${fmt(confirmadas)} de ${fmt(vendasRMPeriodo.length)} vendas da loja (${pct(confirmadas, vendasRMPeriodo.length)} no WhatsApp)` : '';

    document.getElementById('kpiGrid').innerHTML = [
        kpi('message', fmt(R.length) + delta(R.length, A && A.length, {}, ant), 'Leads no período', `${fmt(Math.round(R.length / nDias))} por dia com atividade`, 'kpi-primary',
            'Explorar todos', () => drillTo('todos os leads do filtro', null)),
        kpi('check-circle', fmt(confirmadas) + delta(confirmadas, ant && vendasPelaData(baseRows('', ''), ant.de, ant.ate, dataDaVenda).length, {}, ant), 'Vendas confirmadas (time)',
            `Pela data da venda • ${fmt(sugeridas)} indicações da IA aguardam conferência`
                + (compradores.length && !vendasRMPeriodo.length ? ` • ${pct(confirmadas, compradores.length)} dos compradores` : '')
                + cobTexto, 'kpi-success',
            'Ver confirmadas', () => { const ids = new Set(vendidos.map(c => c.id)); drillTo(`vendas confirmadas pelo time no período (${ROTULO_DATA_DA_VENDA})`, c => ids.has(c.id), {}, { semPeriodo: true }); }),
        kpi('file-text', pct(R.filter(c => c._proposta).length, R.length) + delta(taxaProp(R), A && taxaProp(A), { pontos: true, fmtAnt: pctN }, ant), 'Chegaram a proposta',
            `${fmt(R.filter(c => c._proposta).length)} leads receberam valor/condição`, 'kpi-warning',
            'Ver', () => drillTo('leads que chegaram a proposta ou além', c => c._proposta)),
        kpi('alert', fmt(semAtend.length) + delta(semAtend.length, A && A.filter(c => c.funil === 'sem_atendimento').length, { menorMelhor: true }, ant),
            'Sem atendimento humano', `${pct(semAtend.length, R.length)} — só mensagem automática ou nada`, 'kpi-danger',
            'Ver', () => drillTo('leads sem atendimento humano', null, { filterFunnel: 'sem_atendimento' })),
        kpi('timer', (t1r.length ? formatMinutes(median(t1r)) : '—') + delta(medT1R(R), A && medT1R(A), { menorMelhor: true, fmtAnt: formatMinutes }, ant), 'Mediana da 1ª resposta',
            `em horário útil ${t1rUtil.length ? formatMinutes(median(t1rUtil)) : '—'} • lead fora do horário espera ${t1rFora.length ? formatMinutes(median(t1rFora)) : '—'}`, 'kpi-cyan'),
        kpi('flame', fmt(quentes.length), 'Quentes aguardando', 'prioridade alta, cliente esperando resposta', 'kpi-accent',
            'Abrir fila', abrirQuentes),
    ].join('');
    bindKpiActions('kpiGrid');
    const nota = document.getElementById('kpiComparacao');
    if (nota) {
        const comparou = !!ant && !!document.querySelector('#kpiGrid .kpi-delta');
        nota.hidden = !comparou;
        nota.textContent = comparou ? `▲▼ comparam com ${ant.mes ? 'o mesmo trecho do mês anterior' : ant.dias === 1 ? 'o dia anterior' : `os ${ant.dias} dias anteriores`} (${formatDia(ant.de)} a ${formatDia(ant.ate)}).` : '';
    }

    renderInsights(R);
    renderWeekly(R);
    renderSafras(R);
    renderOverviewFunnelBento(R);
    renderOverviewTopMotosBento(R);
    renderOverviewGargalosFinBento(R);
    renderCanais(R);
    renderHeatmap(R);
    renderT1RHour(R);
}


// Período anterior para os ▲▼ (só quando há data inicial): regra em intervaloAnterior (operacao.js)
function periodoAnterior() {
    if (!G.de) return null;
    const dia = d => new Date(d + 'T12:00:00');
    const fim = G.ate || D.conversas.reduce((m, c) => (c._dia > m ? c._dia : m), '');
    const ant = intervaloAnterior(G.de, fim, G.dias);
    if (!ant) return null;
    const dias = Math.round((dia(ant.fim) - dia(ant.ini)) / 86400000) + 1;
    return { de: ant.ini, ate: ant.fim, dias, mes: G.dias === 'mes', rows: baseRows(ant.ini, ant.fim) };
}

// ▲▼ contra o período anterior. pontos = diferença em pontos percentuais (para taxas)
function delta(atual, anterior, { menorMelhor = false, pontos = false, fmtAnt = fmt } = {}, ant = null) {
    if (anterior == null || atual == null || !ant) return '';
    let txt, dif;
    if (pontos) {
        dif = (atual - anterior) * 100;
        txt = formatarVariacaoSeta(dif, { sufixo: ' p.p.', casas: 0, limiar: 0.5 });
        if (txt === '=') return `<span class="kpi-delta neutral" title="${esc(tituloAnt(ant, fmtAnt(anterior)))}">= </span>`;
    } else {
        if (!anterior) return '';
        dif = (atual - anterior) / anterior * 100;
        txt = formatarVariacaoSeta(dif, { sufixo: '%', casas: 0, limiar: 1 });
        if (txt === '=') return `<span class="kpi-delta neutral" title="${esc(tituloAnt(ant, fmtAnt(anterior)))}">=</span>`;
    }
    const bom = menorMelhor ? dif < 0 : dif > 0;
    return `<span class="kpi-delta ${bom ? 'good' : 'bad'}" title="${esc(tituloAnt(ant, fmtAnt(anterior)))}">${txt}</span>`;
}

function tituloAnt(ant, valor) {
    return `Período anterior (${ant.dias === 1 ? formatDia(ant.de) : `${formatDia(ant.de)} a ${formatDia(ant.ate)}, ${ant.dias} dias`}): ${valor}`;
}

const kpiActions = {};
let kpiSeq = 0;

let insightsExpandidos = false;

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
    const cleanVal = stripHtml(value);
    const cleanSub = stripHtml(sub);
    const tipAttrs = ` data-tip-title="${esc(label)}" data-tip-hero="${esc(cleanVal)}" data-tip-badge="${esc(actionLabel || 'KPI')}" data-tip-rows="${esc(cleanSub)}" data-tip-foot="${action ? (ativo ? 'Filtro aplicado: clique para voltar' : 'Clique para ver na lista') : ''}"`;

    return `<div class="kpi-card ${cls}${action ? ' kpi-clickable' : ''}${ativo ? ' kpi-active' : ''}"${attrs}${tipAttrs}>
        <div class="kpi-head"><span class="kpi-icon">${ic(icon)}</span><span class="kpi-label">${esc(label)}</span></div>
        <span class="kpi-value">${value}</span>
        ${sub ? `<span class="kpi-sub">${esc(sub)}</span>` : ''}
        ${dica}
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
    if (!grid) return;
    const btnToggle = document.getElementById('btnToggleInsights');
    const out = [];
    if (!R.length) {
        grid.innerHTML = vazioHTML('Nenhum lead no filtro atual.');
        if (btnToggle) btnToggle.hidden = true;
        return;
    }

    const quentes = quentesAguardando();
    if (quentes.length) out.push({
        type: 'critical', title: 'Clientes quentes sem resposta', metric: fmt(quentes.length),
        body: `${fmt(quentes.filter(c => c._diasParado <= 2).length)} escreveram nos últimos 2 dias e aguardam vendedor.`,
        // Abre os "Quentes" (aguardando resposta, alta, até 7 dias); dizia "fila de follow-up", que é outro botão
        action: ['Abrir os quentes na fila', abrirQuentes],
    });

    // Lista de tarefas: mesma base da fila (segue o período pela última mensagem), para o clique mostrar o mesmo número
    const aConfirmar = filaDaTela().filter(vendaAConferir);
    if (aConfirmar.length) out.push({
        type: 'warning', title: 'Vendas para confirmar', metric: fmt(aConfirmar.length),
        body: 'Leads indicados pela IA ou RevendaMais aguardando conferência do time.',
        action: ['Abrir lista', () => { showTab('opportunities'); aplicarFiltroFila('confirmar'); }],
    });

    const conferidas = filaRows().filter(c => vendas[c.id] && c.funil === 'fechamento' && (!c.tipo_negocio || c.tipo_negocio === 'compra' || c.tipo_negocio === 'troca'));
    const acertos = conferidas.filter(c => vendas[c.id].status === 'confirmada').length;
    const naoViu = filaRows().filter(c => vendas[c.id] && vendas[c.id].status === 'confirmada' && c.funil !== 'fechamento').length;
    if (conferidas.length || naoViu) out.push({
        type: conferidas.length && acertos / conferidas.length < 0.8 ? 'warning' : 'success', title: 'Acerto da IA nas vendas',
        metric: conferidas.length ? pct(acertos, conferidas.length) : '—',
        body: `${fmt(acertos)} confirmadas de ${fmt(conferidas.length)} indicadas pelo time` + (naoViu ? ` (${fmt(naoViu)} não vistas pela IA)` : '') + '.',
        action: aConfirmar.length ? ['Conferir as que faltam', () => { showTab('opportunities'); aplicarFiltroFila('confirmar'); }] : null,
    });

    const naoSeguiu = R.filter(c => c.gargalo_cod === 'VEND_NAO_SEGUIU' || c.gargalo_cod === 'SEM_RESPOSTA_VEND');
    if (naoSeguiu.length) {
        // Sem nome de vendedor (antes: "Principal: Fulano (N)", visível a todos os logins): "sem ranking", decisão de
        // 08/11. Quem quer ver de quem são abre "Ver conversas"
        out.push({
            type: 'critical', title: 'Perdas por falta de retorno da loja', metric: pct(naoSeguiu.length, R.length),
            body: `${fmt(naoSeguiu.length)} leads pararam sem resposta da loja.`,
            action: ['Ver conversas', () => drillTo('loja não respondeu / não deu seguimento', c => c.gargalo_cod === 'VEND_NAO_SEGUIU' || c.gargalo_cod === 'SEM_RESPOSTA_VEND')],
        });
    }

    const comHora = R.filter(c => c._fora != null);
    const fora = comHora.filter(c => c._fora);
    const tDentro = comHora.filter(c => !c._fora).map(c => c.tempo_1a_resposta).filter(t => t != null && t >= 0);
    const tFora = fora.map(c => c.tempo_1a_resposta).filter(t => t != null && t >= 0);
    if (fora.length && tDentro.length && tFora.length) out.push({
        type: 'warning', title: 'Leads fora do horário comercial', metric: pct(fora.length, comHora.length),
        body: `Espera mediana de ${formatMinutes(median(tFora))} vs ${formatMinutes(median(tDentro))} em horário útil.`,
        action: ['Ver leads fora do horário', () => drillTo('leads que chegaram fora do horário comercial', c => c._fora === true)],
    });

    const chegouQuem = filaDaTela().filter(querChegou);
    if (chegouQuem.length) {
        const top = contar(chegouQuem, c => c._estoque.find(chegouAgora).nome).slice(0, 3);
        out.push({
            type: 'success', title: 'Chegou moto que clientes procuravam', metric: fmt(chegouQuem.length),
            body: `Entraram no site nos últimos ${DIAS_CHEGOU} dias: ${top.map(([n, q]) => `${n} (${q})`).join(', ')}.`,
            action: ['Ver quem avisar', () => { showTab('opportunities'); aplicarFiltroFila('chegou'); }],
        });
    }

    const naLojaQuem = filaDaTela().filter(esperaSemAnuncio);
    if (naLojaQuem.length) {
        const top = contar(naLojaQuem, c => c._semAnuncio[0].nome).slice(0, 3);
        out.push({
            type: 'success', title: 'Já está na loja, falta o anúncio', metric: fmt(naLojaQuem.length),
            body: `Entraram no estoque e ainda não estão no site: ${top.map(([n, q]) => `${n} (${q})`).join(', ')}.`,
            action: ['Ver quem avisar', () => { showTab('opportunities'); aplicarFiltroFila('semanuncio'); }],
        });
    }

    const paradas = ESTOQUE.filter(motoParada);
    if (paradas.length) out.push({
        type: 'warning', title: `Motos paradas há ${DIAS_PARADA}+ dias`, metric: fmt(paradas.length),
        body: `Motos com ≤1 lead no último mês. Capital parado pedindo revisão de preço ou anúncio.`,
        action: ['Ver na aba Motos', () => { showTab('products'); aplicarFiltroEstoque('paradas'); }],
    });

    const voltouEstoque = R.filter(perdeuPorFaltaTemAgora);
    if (voltouEstoque.length) {
        const top = contar(voltouEstoque, c => c._estoque[0].nome).slice(0, 3);
        out.push({
            type: 'success', title: 'A moto que queriam voltou ao estoque', metric: fmt(voltouEstoque.length),
            body: `Desistiram por falta da moto que agora está no site: ${top.map(([n, q]) => `${n} (${q})`).join(', ')}.`,
            action: ['Ver quem chamar', () => { showTab('opportunities'); aplicarFiltroFila('estoque'); }],
        });
    }

    const reat = R.reduce((s, c) => s + (c.reativacoes || 0), 0);
    const reatResp = R.reduce((s, c) => s + (c.reativacoes_respondidas || 0), 0);
    const semFollowUp = R.filter(c => c._proposta && sumiuAposVendedor(c) && (c.toques_apos_cliente || 0) < 2);
    if (reat >= 10 && semFollowUp.length) out.push({
        type: 'critical', title: 'Follow-up gera resposta e falta fazer', metric: pct(reatResp, reat),
        body: `Taxa de resposta em retomadas. ${fmt(semFollowUp.length)} leads com proposta sumiram sem novo contato.`,
        action: ['Ver quem retomar', () => drillTo('receberam proposta, sumiram e não tiveram follow-up', c => c._proposta && sumiuAposVendedor(c) && (c.toques_apos_cliente || 0) < 2)],
    });

    const semEstoque = contar(R.filter(c => c.gargalo_cod === 'SEM_ESTOQUE' && c._mk), c => c._mk).slice(0, 3);
    if (semEstoque.length) out.push({
        type: 'warning', title: 'Procuradas e sem estoque', metric: fmt(R.filter(c => c.gargalo_cod === 'SEM_ESTOQUE').length),
        body: `Leads perdidos por falta de estoque. Principais: ${semEstoque.map(([k, n]) => `${nomeModelo(k)} (${n})`).join(', ')}.`,
        action: ['Ver na aba Motos', () => showTab('products')],
    });

    const devComInteressados = !escopoCarteira ? DEVOLUCOES_RM.filter(d => (d._candidatos || []).length > 0) : [];
    if (devComInteressados.length) {
        const totalLeads = devComInteressados.reduce((s, d) => s + d._candidatos.length, 0);
        out.push({
            type: 'warning', title: 'Motos devolvidas tinham clientes procurando', metric: `${fmt(devComInteressados.length)} moto(s)`,
            body: `motos consignadas voltaram ao proprietário sem venda, mas somaram ${fmt(totalLeads)} lead(s) interessados no WhatsApp. Confira a lista para recalibrar a pedida com os proprietários ou atender esses clientes com opções similares.`,
            action: ['Ver movimentação da loja', () => {
                const loja = document.getElementById('cardVendasLoja');
                if (loja && !loja.hidden) { revelarVisao(loja); loja.scrollIntoView({ behavior: 'smooth', block: 'start' }); }
            }],
        });
    }

    const fin = R.filter(c => c.fin_tentou);
    const finRep = fin.filter(c => c.fin_aprovado === false);
    if (fin.length >= 5) out.push({
        type: 'warning', title: 'Crédito reprovado', metric: pct(finRep.length, fin.length),
        body: `De ${fmt(fin.length)} propostas com financiamento, terminaram reprovadas.`,
        action: ['Ver reprovados', () => drillTo('financiamento reprovado', c => c.fin_tentou && c.fin_aprovado === false)],
    });

    const modelos = agruparModelos(R).filter(m => m.leads >= 10);
    const melhor = modelos.sort((a, b) => (b.proposta / b.leads) - (a.proposta / a.leads))[0];
    if (melhor) out.push({
        type: 'success', title: 'Modelo que mais avança', metric: nomeModelo(melhor.key),
        body: `${pct(melhor.proposta, melhor.leads)} dos ${fmt(melhor.leads)} leads receberam proposta (${fmt(melhor.vendas)} vendas).`,
        action: ['Ver leads do modelo', () => drillTo(`modelo ${nomeModelo(melhor.key)}`, c => c._mk === melhor.key)],
    });

    const canais = contar(R, c => c.canal).filter(([canal, n]) => n >= 30 && canal !== 'Origem não identificada')
        .map(([canal, n]) => ({ canal, n, taxa: R.filter(c => c.canal === canal && c._proposta).length / n }))
        .sort((a, b) => b.taxa - a.taxa);
    if (canais.length >= 2) out.push({
        type: 'success', title: 'Canal com mais propostas', metric: canais[0].canal,
        body: `${pct(canais[0].taxa * canais[0].n, canais[0].n)} dos leads chegam a proposta (vs ${pct(canais[canais.length - 1].taxa * canais[canais.length - 1].n, canais[canais.length - 1].n)} em ${canais[canais.length - 1].canal}).`,
    });

    // Ordenação: crítico > atenção > informativo
    const URGENCIA = { critical: 0, warning: 1, success: 2 };
    out.forEach((ins, i) => { ins.ordem = i; });
    out.sort((a, b) => (URGENCIA[a.type] ?? 3) - (URGENCIA[b.type] ?? 3) || a.ordem - b.ordem);

    // Controle de expansão
    if (btnToggle) {
        if (out.length > 4) {
            btnToggle.hidden = false;
            btnToggle.textContent = insightsExpandidos ? 'Recolher' : `Ver todos (${out.length})`;
            btnToggle.onclick = () => {
                insightsExpandidos = !insightsExpandidos;
                renderInsights(R);
            };
        } else {
            btnToggle.hidden = true;
            insightsExpandidos = false;
        }
    }

    // Lista no estilo dos Ajustes do iPhone: ícone de cor pela urgência, título e explicação, número e a ação com seta
    const ICONE_SINAL = { critical: 'alert-circle', warning: 'alert', success: 'bulb' };
    grid.innerHTML = out.map((ins, i) => {
        const ocultar = (!insightsExpandidos && i >= 4);
        const tipBadge = ins.type === 'critical' ? 'Alerta Crítico' : ins.type === 'warning' ? 'Atenção' : 'Oportunidade';
        return `
        <div class="insight-linha ${ins.type}${ocultar ? ' insight-hidden' : ''}"
            data-tip-title="${esc(ins.title)}"
            data-tip-hero="${esc(ins.metric)}"
            data-tip-badge="${esc(tipBadge)}"
            data-tip-rows="${esc(ins.body)}">
            <span class="insight-icone" aria-hidden="true">${ic(ICONE_SINAL[ins.type] || 'bulb')}</span>
            <div class="insight-texto">
                <div class="insight-title">${esc(ins.title)}</div>
                <div class="insight-body">${esc(ins.body)}</div>
            </div>
            <span class="insight-metric">${esc(ins.metric)}</span>
            ${ins.action ? `<button type="button" class="insight-action" data-i="${i}">${esc(ins.action[0])}${ic('chevron-right')}</button>` : '<span></span>'}
        </div>`;
    }).join('');

    grid.querySelectorAll('.insight-action').forEach(b => b.addEventListener('click', () => out[b.dataset.i].action[1]()));
}

// Evolução semanal em dois gráficos (spec 019 C): o VOLUME (leads e propostas, pela semana do 1º contato) e o RESULTADO
// (vendas do time pela data da venda e o que o RevendaMais lançou, pela semana da operação). Juntos num gráfico só, as
// barras de leads (dezenas) achatavam as vendas (unidades) e cada série contava por uma data diferente.
function renderWeekly(R) {
    const contagem = {};
    R.forEach(c => { if (c._semana) contagem[c._semana] = (contagem[c._semana] || 0) + 1; });
    // Vendas do time no período pela data da venda (vendasPelaData, operacao.js): a conversa pode ser de antes
    const vendasTime = vendasPelaData(baseRows('', ''), G.de, G.ate, dataDaVenda);
    const semanaDaVenda = c => inicioSemana(String(dataDaVenda(c)).slice(0, 10));
    const todas = Object.keys(contagem).sort();
    // Conversas antigas isoladas (uma ou outra semana perdida meses antes) esticam o eixo sem informar nada
    const inicio = todas.find(s => contagem[s] >= 5) || todas[0] || vendasTime.map(semanaDaVenda).sort()[0];
    const semanas = [];
    if (inicio) {
        const d = new Date(inicio + 'T12:00:00');
        const ultima = [todas[todas.length - 1] || inicio, ...vendasTime.map(semanaDaVenda)].sort().at(-1);
        while (isoLocal(d) <= ultima) {
            semanas.push(isoLocal(d));
            d.setDate(d.getDate() + 7);
        }
    }
    const ultimaDia = D.conversas.reduce((m, c) => (c._dia > m ? c._dia : m), '');
    const emAndamento = s => new Date(s + 'T12:00:00').getTime() + 6 * 86400000 > new Date(ultimaDia + 'T12:00:00').getTime();
    const por = s => R.filter(c => c._semana === s);
    const vendasDaSemana = s => vendasTime.filter(c => semanaDaVenda(c) === s);
    // Venda antiga (de conversa de meses antes) não estica o eixo: conta no selo e é dita na ajuda
    const antesDoEixo = semanas.length ? vendasTime.filter(c => semanaDaVenda(c) < semanas[0]).length : 0;
    const cor = (base, s) => emAndamento(s) ? base.replace(/[\d.]+\)$/, '0.25)') : base;
    const tracejado = { borderDash: ctx => emAndamento(semanas[ctx.p1DataIndex]) ? [6, 4] : undefined };
    // RevendaMais: o que a loja de fato lançou, pela semana da operação (não do 1º contato). Não depende da
    // análise da IA nem dos filtros de leads; quem só vê a própria carteira não tem a loja toda para comparar.
    const listaVendasRM = obterVendasReaisRM();
    const listaDevsRM = obterDevolucoesReaisRM();
    const comRM = !escopoCarteira && (listaVendasRM.length > 0 || listaDevsRM.length > 0);
    const porSemanaRM = lista => {
        const n = {};
        lista.forEach(v => { const s = inicioSemana(v.data); n[s] = (n[s] || 0) + 1; });
        return semanas.map(s => n[s] || 0);
    };
    const vendasRMSem = porSemanaRM(listaVendasRM);
    const devsRMSem = porSemanaRM(listaDevsRM);

    // Selos do período: volume e resultado, com a regra de cada número no balão
    const elPills = document.getElementById('weeklySummaryPills');
    if (elPills) {
        const totalLeads = R.length;
        const totalProp = R.filter(c => c._proposta).length;
        const totalConf = vendasTime.length;
        // Totais do selo no período do filtro do topo (antes somavam a lista inteira do RevendaMais)
        const noPeriodoRM = x => (!G.de || (x.data || '') >= G.de) && (!G.ate || (x.data || '') <= G.ate);
        const totalRM = comRM ? listaVendasRM.filter(noPeriodoRM).length : 0;
        const totalDevRM = comRM ? listaDevsRM.filter(noPeriodoRM).length : 0;

        let pillsHtml = `<span class="badge badge-primary badge-interactive"
            data-tip-title="Volume do período"
            data-tip-hero="${fmt(totalLeads)} leads"
            data-tip-badge="${pct(totalProp, totalLeads || 1)} proposta"
            data-tip-rows="Leads (pela data do 1º contato): ${fmt(totalLeads)} | Chegaram a proposta: ${fmt(totalProp)} (${pct(totalProp, totalLeads || 1)})"
            data-tip-foot="Clique numa semana do gráfico de volume para ver os leads">${ic('message')} <strong>${fmt(totalLeads)}</strong> leads · <strong>${fmt(totalProp)}</strong> propostas</span>`;
        pillsHtml += ` <span class="badge badge-success badge-interactive"
            data-tip-title="Resultado do período"
            data-tip-hero="${fmt(totalConf)} vendas do time"
            data-tip-badge="${ROTULO_DATA_DA_VENDA}"
            data-tip-rows="Vendas confirmadas pelo time: ${fmt(totalConf)}${comRM ? ` | Vendas RevendaMais: ${fmt(totalRM)} | Devoluções: ${fmt(totalDevRM)}` : ''}"
            data-tip-foot="Clique numa semana do gráfico de resultado para ver as vendas">${ic('cart')} <strong>${fmt(totalConf)}</strong> vendas do time${comRM && totalRM > 0 ? ` · <strong>${fmt(totalRM)}</strong> RevendaMais` : ''}${comRM && totalDevRM > 0 ? ` · <span class="text-tone-rose">${fmt(totalDevRM)} dev.</span>` : ''}</span>`;
        elPills.innerHTML = pillsHtml;
    }

    const ajuda = document.getElementById('chartWeeklyHelp');
    if (ajuda) ajuda.textContent = 'Volume: leads e propostas pela semana do 1º contato (semanas com menos de 5 leads no início ficam de fora). '
        + 'Resultado: vendas do time pela semana da venda'
        + (comRM ? ' e o que o RevendaMais lançou (vendas e devoluções da loja toda, sem depender da IA nem dos filtros)' : '')
        + '. Semana com * ainda está em andamento. Clique numa barra para ver a lista daquela semana.'
        + (antesDoEixo ? ` ${fmt(antesDoEixo)} venda(s) do time de antes de ${formatDia(semanas[0])} contam no selo, mas ficam fora do gráfico.` : '');
    const rotulos = semanas.map(s => formatDia(s).slice(0, 5) + (emAndamento(s) ? '*' : ''));
    const legenda = { position: 'top', labels: { usePointStyle: true, boxWidth: 7, boxHeight: 7, padding: 10, font: { size: 12 } } };
    const tituloSemana = items => 'Semana de ' + formatDia(semanas[items[0].dataIndex]) + (emAndamento(semanas[items[0].dataIndex]) ? ' (em andamento)' : '');

    // 1. Volume: leads e propostas (barras), pela semana do 1º contato
    mkChart('chartWeekly', {
        data: {
            labels: rotulos,
            datasets: [
                { type: 'bar', label: 'Leads', data: semanas.map(s => por(s).length), backgroundColor: semanas.map(s => cor('rgba(10,132,255,0.55)', s)), borderRadius: 4 },
                { type: 'bar', label: 'Chegaram a proposta', data: semanas.map(s => por(s).filter(c => c._proposta).length), backgroundColor: semanas.map(s => cor('rgba(255,204,0,0.75)', s)), borderRadius: 4 },
            ],
        },
        options: {
            responsive: true, maintainAspectRatio: false, interaction: { mode: 'index', intersect: false },
            plugins: {
                legend: legenda,
                tooltip: { callbacks: { title: tituloSemana, afterBody: items => {
                    const s = semanas[items[0].dataIndex], leads = por(s).length, prop = por(s).filter(c => c._proposta).length;
                    return leads ? [`Taxa de proposta: ${pct(prop, leads)}`] : [];
                } } },
            },
            scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
            ...onChartClick(i => drillTo(`leads da semana de ${formatDia(semanas[i])}`, c => c._semana === semanas[i])),
        },
    });

    // 2. Resultado: vendas do time (pela data da venda) e do RevendaMais (pela data da operação)
    const resultado = [
        { type: 'bar', label: 'Vendas confirmadas', data: semanas.map(s => vendasDaSemana(s).length), backgroundColor: semanas.map(s => cor('rgba(48,209,88,0.8)', s)), borderRadius: 4 },
    ];
    if (comRM) resultado.push(
        { type: 'bar', label: 'Vendas (RevendaMais)', _rm: true, data: vendasRMSem, backgroundColor: semanas.map(s => cor('rgba(112,215,255,0.8)', s)), borderRadius: 4 },
        { type: 'line', label: 'Devoluções (RevendaMais)', _rm: true, data: devsRMSem, borderColor: '#ff2d55', backgroundColor: '#ff2d55',
          tension: 0.15, borderWidth: 2, pointStyle: 'triangle', pointRadius: 4, segment: tracejado },
    );
    mkChart('chartWeeklyResultado', {
        data: { labels: rotulos, datasets: resultado },
        options: {
            responsive: true, maintainAspectRatio: false, interaction: { mode: 'index', intersect: false },
            plugins: {
                legend: legenda,
                tooltip: { callbacks: { title: tituloSemana, afterBody: items => {
                    if (!comRM) return [];
                    const i = items[0].dataIndex, saldo = (vendasRMSem[i] || 0) - (devsRMSem[i] || 0);
                    return [`Saldo do RevendaMais: ${saldo >= 0 ? '+' : ''}${saldo} moto(s)`];
                } } },
            },
            scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
            ...onChartClick((i, ds) => {
                // Linha do RevendaMais não tem leads por trás: leva à lista de vendas da loja logo abaixo
                const loja = document.getElementById('cardVendasLoja');
                if (resultado[ds]?._rm && loja && !loja.hidden) return loja.scrollIntoView({ behavior: 'smooth', block: 'start' });
                const ids = new Set(vendasDaSemana(semanas[i]).map(c => c.id));
                drillTo(`vendas da semana de ${formatDia(semanas[i])} (${ROTULO_DATA_DA_VENDA})`, c => ids.has(c.id), {}, { semPeriodo: true });
            }),
        },
    });
}
// Data da venda: a registrada na confirmação pelo time, ou a do RevendaMais quando o telefone do comprador é o da conversa.
function dataDaVenda(c) {
    return vendaConfirmada(c)?.data || null;
}

// Safras: compradores de cada semana e quantos compraram em até 14/30 dias. Janela ainda aberta = em maturação
function renderSafras(R) {
    const hoje = isoLocal(REF);
    const compradores = R.filter(c => c._semana && (!c.tipo_negocio || c.tipo_negocio === 'compra' || c.tipo_negocio === 'troca'));
    const semanas = [...new Set(compradores.map(c => c._semana))].sort().slice(-12);
    const linhas = semanas.map(s => {
        const rows = compradores.filter(c => c._semana === s);
        const idade = diasEntre(somarDias(s, 6), hoje);   // dias desde o último dia da semana
        const ate = n => rows.filter(c => { const d = dataDaVenda(c); return d && diasEntre(c._dia, d) <= n; }).length;
        return { semana: s, leads: rows.length, v14: idade >= 14 ? ate(14) / rows.length : null, n14: ate(14),
                 v30: idade >= 30 ? ate(30) / rows.length : null, n30: ate(30), idade };
    });
    const celula = (taxa, n, r, dias) => taxa == null
        ? `<span class="cell-sub" title="A semana ainda não completou ${dias} dias">em maturação (${fmt(n)} até agora)</span>`
        : `<div class="safra-cell-wrap"><span>${pctN(taxa)} <small class="amostra">(${fmt(n)})</small></span><div class="safra-bar">`
          + `<i class="safra-bar-fill safra-bar-fill--${dias}" style="width:${Math.min(100, Math.round(taxa * 100 * 3))}%"></i>` // estilo inline dinâmico: largura calculada em tempo real
          + `</div></div>`;
    renderDataTable('tblSafras', [
        { key: 'semana', label: 'Semana do 1º contato', fmt: v => 'semana de ' + formatDia(v) },
        { key: 'leads', label: 'Compradores', num: true, fmt: fmt },
        { key: 'v14', label: 'Compraram em até 14 dias', num: true, html: r => celula(r.v14, r.n14, r, 14) },
        { key: 'v30', label: 'Compraram em até 30 dias', num: true, html: r => celula(r.v30, r.n30, r, 30) },
    ], linhas, { sort: 'semana', onRow: r => drillTo(`compradores da semana de ${formatDia(r.semana)}`, c => c._semana === r.semana) });
}

const DESFECHO_TONE_CLASS = {
    vendido: 'fill-tone-success',
    aberto: 'fill-tone-primary',
    estoque: 'fill-tone-danger',
    dinheiro: 'fill-tone-warning',
    silencio: 'fill-tone-muted',
    outros: 'fill-tone-purple',
};

function renderOverviewFunnelBento(R) {
    const el = document.getElementById('overviewFunnelBento');
    if (!el) return;
    if (!R.length) {
        el.innerHTML = vazioHTML('Nenhum lead no filtro atual.', acaoDoFiltro(), { classe: 'empty bento-empty-msg' });
        return;
    }

    const etapas = FUNNEL_ORDER.slice(1);
    const total = R.length;
    const chegou = s => R.filter(c => STAGE_IDX[c.funil] >= STAGE_IDX[s]).length;
    const semAt = R.filter(c => c.funil === 'sem_atendimento').length;

    let maxPerda = -1, maxEtapa = null;
    let tempAnt = total - semAt;
    etapas.forEach((s, i) => {
        const n = chegou(s);
        if (i > 0 && tempAnt > 0) {
            const conv = Math.round((n / tempAnt) * 100);
            const perda = 100 - conv;
            if (perda > maxPerda) {
                maxPerda = perda;
                maxEtapa = s;
            }
        }
        tempAnt = n;
    });

    let html = '<div class="bento-funnel-stages">';
    let anterior = total - semAt;
    etapas.forEach((s, i) => {
        const n = chegou(s);
        const conv = i === 0 ? null : (anterior ? Math.round((n / anterior) * 100) : 0);
        const isMax = (s === maxEtapa && maxPerda > 0);
        const wPct = Math.max(2, Math.round((n / total) * 100));
        const rotulo = FUNNEL_LABELS[s] || s;

        html += `<div class="bento-funnel-row" data-stage="${s}" role="button" tabindex="0"
            data-tip-title="Etapa do Funil: ${esc(rotulo)}"
            data-tip-hero="${fmt(n)} leads (${pct(n, total)})"
            data-tip-badge="${conv != null ? `${conv}% da etapa anterior` : 'Etapa inicial'}"
            data-tip-rows="Avançaram até aqui: ${fmt(n)} leads | Retenção da etapa anterior: ${conv != null ? conv + '%' : '100%'}${isMax ? ` | Maior queda do funil: ${formatarVariacaoSeta(-maxPerda)}` : ''}"
            data-tip-foot="Clique para explorar os leads desta etapa">
            <div class="bento-funnel-row-head">
                <span class="bento-funnel-stage-name">
                    <span class="bento-funnel-stage-dot funnel-stage-fill-${s}"></span>
                    ${esc(rotulo)}
                    ${isMax ? `<span class="badge badge-danger bento-moto-badge-sm">${formatarVariacaoSeta(-maxPerda)}</span>` : ''}
                </span>
                <span class="bento-funnel-stage-stats"><strong>${fmt(n)}</strong> <small class="bento-funnel-stage-pct">(${pct(n, total)})</small></span>
            </div>
            <div class="bento-funnel-track">`
                + `<div class="bento-funnel-fill funnel-stage-fill-${s}" style="width:${wPct}%"></div>` // estilo inline dinâmico: largura calculada em tempo real
            + `</div>
        </div>`;
        anterior = n;
    });
    html += '</div>';

    // ── PARTE INFERIOR: COMO TERMINARAM AS CONVERSAS (DESFECHOS) ──
    const desfechosContagem = DESFECHOS.map(d => ({
        ...d,
        count: R.filter(c => c._desfecho === d.key).length,
    }));

    html += '<div class="bento-section-divider">';
    html += '<div class="desfechos-header">'
        + '<span class="desfechos-title">Como terminaram as conversas (Desfechos)</span>'
        + `<span>${fmt(total)} conversas</span>`
        + '</div>';

    // Barra multicor empilhada de desfechos com hover rico
    html += '<div class="desfechos-stacked-bar" role="meter" aria-label="Distribuição dos desfechos">';
    desfechosContagem.forEach(d => {
        if (d.count > 0) {
            const toneCls = DESFECHO_TONE_CLASS[d.key] || 'fill-tone-primary';
            html += `<div class="${toneCls}" style="flex:${d.count}"` // estilo inline dinâmico: proporção flex calculada em tempo real
                + ` data-tip-title="Desfecho: ${esc(d.label)}"
                data-tip-hero="${fmt(d.count)} conversas (${pct(d.count, total)})"
                data-tip-badge="Desfecho"
                data-tip-foot="Clique no desfecho abaixo para filtrar conversas"></div>`;
        }
    });
    html += '</div>';

    // Grade de desfechos clicáveis e hover rico
    html += '<div class="desfechos-grid">';
    desfechosContagem.forEach(d => {
        const toneCls = DESFECHO_TONE_CLASS[d.key] || 'fill-tone-primary';
        html += `<div class="bento-desfecho-item" data-desfecho="${esc(d.key)}" role="button" tabindex="0"
            data-tip-title="${esc(d.label)}"
            data-tip-hero="${fmt(d.count)} conversas"
            data-tip-badge="${pct(d.count, total)} do período"
            data-tip-foot="Clique para abrir conversas deste desfecho">
            <div class="bento-desfecho-head">
                <span class="status-dot-xs ${toneCls}"></span>
                <span class="text-truncate">${esc(d.label.split(' (')[0].replace('Perdido: ', ''))}</span>
            </div>
            <div class="bento-desfecho-val">${fmt(d.count)} <small class="bento-desfecho-pct">(${pct(d.count, total)})</small></div>
        </div>`;
    });
    html += '</div></div>';

    el.innerHTML = html;
    el.querySelectorAll('.bento-funnel-row').forEach(row => {
        const s = row.dataset.stage;
        const handler = () => {
            const ids = new Set(R.filter(c => STAGE_IDX[c.funil] >= STAGE_IDX[s]).map(c => c.id));
            drillTo(`chegaram a ${FUNNEL_LABELS[s] || s} ou além`, c => ids.has(c.id));
        };
        row.addEventListener('click', handler);
        row.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); handler(); } });
    });
    el.querySelectorAll('.bento-desfecho-item').forEach(item => {
        const k = item.dataset.desfecho;
        const dObj = DESFECHOS.find(x => x.key === k);
        const label = dObj ? dObj.label : k;
        const handler = () => drillTo(`desfecho: ${label.toLowerCase()}`, c => c._desfecho === k);
        item.addEventListener('click', handler);
        item.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); handler(); } });
    });
}

function renderOverviewTopMotosBento(R) {
    const el = document.getElementById('overviewTopMotosBento');
    if (!el) return;
    const top = agruparModelos(R).sort((a, b) => b.leads - a.leads).slice(0, 6);
    if (!top.length) {
        el.innerHTML = vazioHTML('Nenhum lead com modelo identificado no período.', acaoDoFiltro(), { classe: 'empty bento-empty-msg' });
        return;
    }
    const maxLeads = top[0].leads || 1;
    let html = '<div class="bento-motos-list">';
    top.forEach((m, idx) => {
        const pctBar = Math.max(3, Math.round((m.leads / maxLeads) * 100));
        const unEstoque = ESTOQUE.filter(it => m.key.length >= 3 && /[A-Z]/.test(m.key) && modeloKey(it.nome).includes(m.key)).length;
        const badgeEstoque = unEstoque > 0
            ? `<span class="badge badge-success bento-moto-badge-sm"><span class="dot dot-success"></span> ${unEstoque} no site</span>`
            : `<span class="badge badge-danger bento-moto-badge-sm"><span class="dot dot-danger"></span> 0 no site${m.estoque ? ` — ${m.estoque} perdidos` : ''}</span>`;
        const tipBadge = unEstoque > 0 ? `${unEstoque} disponíveis no site` : 'Sem estoque no site';
        const tipRows = `Chegaram a proposta: ${fmt(m.proposta)} (${pct(m.proposta, m.leads)}) | Unidades no site: ${unEstoque}${m.estoque ? ` | Perdidos por falta de estoque: ${m.estoque}` : ''}`;
        html += `<div class="bento-moto-row" data-mk="${esc(m.key)}" role="button" tabindex="0"
            data-tip-title="${esc(m.nome)}"
            data-tip-hero="${fmt(m.leads)} leads interessados"
            data-tip-badge="${esc(tipBadge)}"
            data-tip-rows="${esc(tipRows)}"
            data-tip-foot="Clique para filtrar conversas deste modelo">
            <div class="bento-moto-head">
                <span class="bento-moto-name-wrap" title="${esc(m.nome)}"><span class="bento-moto-rank">#${idx + 1}</span>${esc(m.nome)}</span>
                <span class="bento-moto-badges">${badgeEstoque}</span>
            </div>
            <div class="bento-moto-bars">
                <div class="bento-moto-track">`
                    + `<div class="bento-moto-fill-prop" style="width:${pctBar}%"></div>` // estilo inline dinâmico: largura calculada em tempo real
                + `</div>
                <span class="bento-moto-prop-pct"><strong class="bento-moto-leads">${fmt(m.leads)}</strong> leads · <strong>${pct(m.proposta, m.leads)}</strong> prop.</span>
            </div>
        </div>`;
    });
    html += '</div>';
    el.innerHTML = html;
    el.querySelectorAll('.bento-moto-row').forEach(row => {
        const handler = () => {
            const mk = row.dataset.mk;
            drillTo(`modelo ${nomeModelo(mk)}`, c => c._mk === mk);
        };
        row.addEventListener('click', handler);
        row.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); handler(); } });
    });
}

// Leads de cada modalidade da barra de pagamento da Visão geral. Um lead pode estar em mais de uma (pediu simulação e
// deu moto na troca): "Outros / Não informado" é quem não está em nenhuma. Antes era o total menos a soma das três,
// e quem estava em duas era descontado duas vezes — 2026-11-08
function contarModalidades(R) {
    const fin = R.filter(c => c.fin_tentou || c.forma_pagto === 'Financiamento');
    const trocaLeads = R.filter(c => c.tipo_negocio === 'troca' || c.forma_pagto === 'Troca');
    const aVistaLeads = R.filter(c => c.forma_pagto === 'À vista' || c.forma_pagto === 'A vista' || c.forma_pagto === 'Dinheiro / PIX');
    const comModalidade = new Set([...fin, ...trocaLeads, ...aVistaLeads]);
    return { fin, trocaLeads, aVistaLeads, nFin: fin.length, nTroca: trocaLeads.length, nAVista: aVistaLeads.length,
        nOutros: R.length - comModalidade.size };
}

function renderOverviewGargalosFinBento(R) {
    const el = document.getElementById('overviewGargalosFinBento');
    if (!el) return;
    if (!R.length) {
        el.innerHTML = vazioHTML('Nenhum lead no filtro atual.', acaoDoFiltro(), { classe: 'empty bento-empty-msg' });
        return;
    }

    const total = R.length;

    // 1. TOP 5 GARGALOS DO PERÍODO
    const perdas = R.filter(c => c.gargalo_cod && c.gargalo_cod !== 'VENDA_FECHADA');
    const motivos = contar(perdas, c => c.gargalo_cod).slice(0, 5);

    let html = '<div class="bento-stack-col">';

    html += '<div>';
    html += '<div class="desfechos-header">'
        + '<span class="desfechos-title">Top 5 Gargalos do Período</span>'
        + `<span class="text-tone-danger">${fmt(perdas.length)} perdas</span>`
        + '</div>';

    if (motivos.length) {
        html += '<div class="bento-gargalos-list">';
        motivos.forEach(([k, n]) => {
            const rotulo = BOTTLENECK_LABELS[k] || k;
            const toneCls = MOTIVOS_SILENCIO.has(k) ? 'fill-tone-muted' : MOTIVOS_DINHEIRO.has(k) ? 'fill-tone-warning' : k === 'SEM_ESTOQUE' ? 'fill-tone-danger' : 'fill-tone-purple';
            const wG = Math.max(3, Math.round((n / (perdas.length || 1)) * 100));
            html += `<div class="bento-gargalo-row" data-gargalo="${esc(k)}" role="button" tabindex="0"
                data-tip-title="Gargalo: ${esc(rotulo)}"
                data-tip-hero="${fmt(n)} perdas (${pct(n, total)})"
                data-tip-badge="${pct(n, perdas.length || 1)} dos gargalos"
                data-tip-rows="Ocorrências no período: ${fmt(n)} leads | Impacto relativo: ${pct(n, perdas.length || 1)} de todas as perdas"
                data-tip-foot="Clique para abrir conversas com este gargalo">
                <div class="bento-gargalo-head">
                    <span class="bento-gargalo-name"><span class="status-dot-xs ${toneCls}"></span>${esc(rotulo)}</span>
                    <span class="bento-gargalo-stats"><strong>${fmt(n)}</strong> <small class="bento-gargalo-pct">(${pct(n, total)})</small></span>
                </div>
                <div class="bento-gargalo-track">`
                    + `<div class="bento-gargalo-fill ${toneCls}" style="width:${wG}%"></div>` // estilo inline dinâmico: largura calculada em tempo real
                + `</div>
            </div>`;
        });
        html += '</div>';
    } else {
        html += vazioHTML('Nenhum gargalo identificado no período.', acaoDoFiltro(), { tag: 'div', classe: 'bento-empty-msg' });
    }
    html += '</div>';

    // 2. RAIO-X DE FINANCIAMENTO, TROCA E À VISTA
    const { fin, trocaLeads, nFin, nTroca, nAVista, nOutros } = contarModalidades(R);
    const finAprov = fin.filter(c => c.fin_aprovado === true).length;
    const finRepr = fin.filter(c => c.fin_aprovado === false).length;
    const taxaAprovFin = (finAprov + finRepr) > 0 ? finAprov / (finAprov + finRepr) : null;

    const trocaProp = trocaLeads.filter(c => c._proposta).length;
    const trocaVendas = trocaLeads.filter(c => c._vendaStatus === 'confirmada').length;

    html += '<div class="bento-section-divider">';
    html += '<div class="bento-pagto-head"><span>Raio-X de Financiamento &amp; Troca</span></div>';

    html += '<div class="bento-fin-grid bento-fin-grid--2col">';

    // Card Financiamento com hover rico
    html += `<div class="bento-fin-item" data-tipo="fin" role="button" tabindex="0"
        data-tip-title="Simulações e Financiamentos"
        data-tip-hero="${fmt(nFin)} leads com financiamento"
        data-tip-badge="${taxaAprovFin != null ? `${pctN(taxaAprovFin)} aprovados` : 'Em análise'}"
        data-tip-rows="Aprovados: ${fmt(finAprov)} | Reprovados: ${fmt(finRepr)} | Taxa efetiva de aprovação: ${taxaAprovFin != null ? pctN(taxaAprovFin) : '—'}"
        data-tip-foot="Clique para ver os leads com financiamento">
        <div class="bento-fin-label">${ic('bank')} Financiamento</div>
        <div class="bento-fin-val">${fmt(nFin)}</div>
        <div class="bento-fin-pct">
            ${taxaAprovFin != null ? `<span class="dot dot-success"></span> <strong>${pctN(taxaAprovFin)}</strong> aprov. (${fmt(finAprov)})` : `${fmt(finAprov)} aprov.`}
            ${finRepr > 0 ? ` · ${fmt(finRepr)} repr.` : ''}
        </div>
    </div>`;

    // Card Troca com hover rico
    html += `<div class="bento-fin-item" data-tipo="troca" role="button" tabindex="0"
        data-tip-title="Leads com Moto na Troca"
        data-tip-hero="${fmt(nTroca)} leads com troca"
        data-tip-badge="${pct(trocaProp, nTroca)} receberam proposta"
        data-tip-rows="Chegaram a proposta: ${fmt(trocaProp)} (${pct(trocaProp, nTroca)}) | Vendas confirmadas com troca: ${fmt(trocaVendas)}"
        data-tip-foot="Clique para ver os leads com moto na troca">
        <div class="bento-fin-label">${ic('refresh')} Moto na Troca</div>
        <div class="bento-fin-val">${fmt(nTroca)}</div>
        <div class="bento-fin-pct">
            <strong>${pct(trocaProp, nTroca)}</strong> proposta${trocaVendas > 0 ? ` · <strong>${fmt(trocaVendas)}</strong> vendas` : ''}
        </div>
    </div>`;

    html += '</div>';

    // Barra de distribuição das modalidades com hover rico
    html += '<div class="bento-pagto-bar">'
        + `<div class="fill-tone-primary" style="flex:${Math.max(1, nFin)}"` // estilo inline dinâmico: proporção flex calculada em tempo real
            + ` data-tip-title="Modalidade: Financiamento"
            data-tip-hero="${fmt(nFin)} leads (${pct(nFin, total)})"
            data-tip-badge="Financiamento"
            data-tip-rows="Leads que tentaram ou citaram financiamento bancário"></div>`
        + `<div class="fill-tone-purple" style="flex:${Math.max(1, nTroca)}"` // estilo inline dinâmico: proporção flex calculada em tempo real
            + ` data-tip-title="Modalidade: Moto na Troca"
            data-tip-hero="${fmt(nTroca)} leads (${pct(nTroca, total)})"
            data-tip-badge="Troca"
            data-tip-rows="Clientes que pretendem dar moto usada como parte do pagamento"></div>`
        + `<div class="fill-tone-success" style="flex:${Math.max(1, nAVista)}"` // estilo inline dinâmico: proporção flex calculada em tempo real
            + ` data-tip-title="Modalidade: À vista / PIX"
            data-tip-hero="${fmt(nAVista)} leads (${pct(nAVista, total)})"
            data-tip-badge="À vista"
            data-tip-rows="Clientes com pagamento à vista ou PIX"></div>`
        + `<div class="fill-tone-muted" style="flex:${Math.max(1, nOutros)}"` // estilo inline dinâmico: proporção flex calculada em tempo real
            + ` data-tip-title="Modalidade: Outros / Não informado"
            data-tip-hero="${fmt(nOutros)} leads (${pct(nOutros, total)})"
            data-tip-badge="Sem detalhe"
            data-tip-rows="Forma de pagamento não especificada na conversa"></div>`
        + '</div>';

    html += '<div class="bento-pagto-legend">'
        + `<span class="bento-pagto-chip"><span class="status-dot-xs fill-tone-primary"></span><span class="bento-pagto-chip-name">Fin: <strong>${fmt(nFin)}</strong></span></span>`
        + `<span class="bento-pagto-chip"><span class="status-dot-xs fill-tone-purple"></span><span class="bento-pagto-chip-name">Troca: <strong>${fmt(nTroca)}</strong></span></span>`
        + `<span class="bento-pagto-chip"><span class="status-dot-xs fill-tone-success"></span><span class="bento-pagto-chip-name">À vista: <strong>${fmt(nAVista)}</strong></span></span>`
        + '</div>';

    html += '</div></div>';

    el.innerHTML = html;

    el.querySelectorAll('.bento-gargalo-row').forEach(row => {
        const k = row.dataset.gargalo;
        const handler = () => drillTo(`gargalo: ${BOTTLENECK_LABELS[k] || k}`, c => c.gargalo_cod === k);
        row.addEventListener('click', handler);
        row.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); handler(); } });
    });

    el.querySelectorAll('.bento-fin-item').forEach(item => {
        const tipo = item.dataset.tipo;
        if (tipo === 'fin') {
            const handler = () => drillTo('financiamento (tentaram ou citaram)', c => c.fin_tentou || c.forma_pagto === 'Financiamento');
            item.addEventListener('click', handler);
            item.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); handler(); } });
        } else if (tipo === 'troca') {
            const handler = () => drillTo('com moto na troca', c => c.tipo_negocio === 'troca' || c.forma_pagto === 'Troca');
            item.addEventListener('click', handler);
            item.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); handler(); } });
        }
    });
}


function renderHeatmap(R) {
    const comHora = R.filter(c => c._fora != null);
    const nComercial = comHora.filter(c => !c._fora).length;
    const nFora = comHora.filter(c => c._fora).length;
    const elHeatBadges = document.getElementById('heatmapSummaryBadges');
    if (elHeatBadges) {
        elHeatBadges.innerHTML = `
            <span class="badge badge-success" title="Dentro do horário comercial">${ic('sun')} ${fmt(nComercial)} comercial (${pct(nComercial, comHora.length || 1)})</span>
            <span class="badge badge-warning" title="Fora do horário comercial (noite / domingo)">${ic('moon')} ${fmt(nFora)} fora (${pct(nFora, comHora.length || 1)})</span>
        `;
    }

    const m = Array.from({ length: 7 }, () => Array(24).fill(0));
    R.forEach(c => { if (c.dia_semana != null && c.hora_contato != null) m[c.dia_semana][c.hora_contato]++; });
    const max = Math.max(1, ...m.flat());
    let html = '<div class="hm-row hm-head"><span></span>' + Array.from({ length: 24 }, (_, h) => `<span>${h % 3 === 0 ? h + 'h' : ''}</span>`).join('') + '</div>';
    m.forEach((linha, d) => {
        html += `<div class="hm-row"><span class="hm-label">${DIAS_SEMANA[d]}</span>` + linha.map((n, h) => {
            const comercial = foraDoHorario({ dia_semana: d, hora_contato: h }) === false;
            const a = n ? 0.12 + 0.88 * (n / max) : 0.04;
            const tipTitle = `${DIAS_SEMANA[d]} às ${h}h`;
            const tipBadge = comercial ? 'Horário comercial' : 'Fora do horário';
            const tipRows = `Volume: ${n} lead(s) iniciado(s) | Horário: ${comercial ? 'Expediente comercial útil' : 'Noite, madrugada ou domingo'}`;
            return `<button type="button" class="hm-cell${comercial ? ' hm-biz' : ''}" style="background:rgba(10,132,255,${a.toFixed(2)})"` // estilo inline dinâmico: opacidade do heatmap calculada em tempo real
                + ` data-d="${d}" data-h="${h}"
                data-tip-title="${tipTitle}"
                data-tip-hero="${n} lead(s)"
                data-tip-badge="${tipBadge}"
                data-tip-rows="${tipRows}"
                data-tip-foot="Clique para ver os leads deste horário"
                aria-label="${DIAS_SEMANA[d]} ${h}h: ${n} leads"></button>`;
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
    const t1rUtil = R.map(c => c.tempo_1a_resposta_util).filter(t => t != null && t >= 0);
    const t1rFora = R.filter(c => c._fora === true).map(c => c.tempo_1a_resposta).filter(t => t != null && t >= 0);
    const elT1rBadges = document.getElementById('t1rHourBadges');
    if (elT1rBadges) {
        elT1rBadges.innerHTML = `
            <span class="badge badge-primary" title="Mediana em horário comercial útil">${ic('timer')} Útil: <strong>${t1rUtil.length ? formatMinutes(median(t1rUtil)) : '—'}</strong></span>
            <span class="badge badge-neutral" title="Mediana de espera fora do horário comercial">${ic('moon')} Fora: <strong>${t1rFora.length ? formatMinutes(median(t1rFora)) : '—'}</strong></span>
        `;
    }

    const horas = Array.from({ length: 24 }, (_, h) => h);
    const t = h => R.filter(c => c.hora_contato === h).map(c => c.tempo_1a_resposta).filter(x => x != null && x >= 0);
    mkChart('chartT1RHour', {
        data: {
            labels: horas.map(h => h + 'h'),
            datasets: [
                { type: 'line', label: 'Mediana 1ª resposta (min)', data: horas.map(h => { const a = t(h); return a.length ? Math.round(median(a)) : null; }),
                  borderColor: '#ffcc00', backgroundColor: '#ffcc00', tension: 0.3, spanGaps: true, yAxisID: 'y' },
                { type: 'bar', label: 'Leads', data: horas.map(h => R.filter(c => c.hora_contato === h).length),
                  backgroundColor: horas.map(h => (h >= 8 && h < 18) ? 'rgba(10,132,255,0.35)' : 'rgba(10,132,255,0.15)'), yAxisID: 'y2' },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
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

const CANAL_CORES_MAP = {
    'WhatsApp': '#30d158',
    'Instagram': '#ff375f',            // conversa no direct (SellFlux)
    'WhatsApp via Instagram': '#bf5af2',   // chamou no WhatsApp vindo do Instagram (2026-11-04)
    'Facebook': '#0a84ff',
    'Site': '#0a84ff',
    'Web': '#0a84ff',
    'OLX': '#ff9500',
    'Telefone': '#5e5ce6',
    'Balcão': '#40c8e0',
    'Indicação': '#ffcc00',
};

function renderCanais(R) {
    const totalLeads = R.length || 1;
    const linhas = contar(R, c => c.canal).map(([canal, n]) => {
        const rows = R.filter(c => c.canal === canal);
        const t = rows.map(c => c.tempo_1a_resposta).filter(x => x != null && x >= 0);
        return {
            canal, leads: n, share: n / totalLeads,
            proposta: rows.filter(c => c._proposta).length / n,
            vendas: rows.filter(c => c._vendaStatus === 'confirmada').length,
            semAtend: rows.filter(c => c.funil === 'sem_atendimento').length / n,
            t1r: t.length ? median(t) : null,
        };
    });

    // 1. Tabela de Canais (preserva 100% dos contratos)
    renderDataTable('tblCanais', [
        { key: 'canal', label: 'Canal' },
        { key: 'leads', label: 'Leads', num: true, fmt: fmt },
        { key: 'share', label: '% do total', num: true, fmt: v => pctN(v) },
        { key: 'proposta', label: 'Chegou a proposta', num: true, html: r => pctComN(r.proposta, r.leads), title: '% dos leads do canal que receberam valor/condição ou foram além (entre parênteses, quantos leads)' },
        { key: 'vendas', label: 'Vendas destes leads', num: true, fmt: fmt, title: 'Vendas confirmadas dos leads que chegaram por este canal no período (a conversão do canal). O total de vendas do período, pela data da venda, está no cartão Vendas confirmadas.' },
        { key: 'semAtend', label: 'Sem atendimento humano', num: true, fmt: v => pctN(v), bad: v => v > 0.1 },
        { key: 't1r', label: 'Mediana 1ª resposta', num: true, fmt: v => v == null ? '—' : formatMinutes(v) },
    ], linhas, { sort: 'leads', onRow: r => drillTo(`canal ${r.canal}`, c => c.canal === r.canal) });

    // 2. Gráfico de Rosca (Donut) no canvas #chartCanaisDonut
    const cvDonut = document.getElementById('chartCanaisDonut');
    if (cvDonut) {
        const topCanais = linhas.slice(0, 5);
        const outrosLeads = linhas.slice(5).reduce((s, r) => s + r.leads, 0);
        const donutLabels = topCanais.map(r => r.canal);
        const donutData = topCanais.map(r => r.leads);
        const palette = ['#30d158', '#ff375f', '#0a84ff', '#ffcc00', '#0a84ff', '#5e5ce6'];
        const donutColors = topCanais.map((r, i) => CANAL_CORES_MAP[r.canal] || palette[i % palette.length]);
        if (outrosLeads > 0) {
            donutLabels.push('Outros');
            donutData.push(outrosLeads);
            donutColors.push('#8e8e93');
        }

        const corBordaCanvas = (document.documentElement.dataset.theme === 'light') ? '#ffffff' : '#1c1c1e';

        // Números de cada fatia ("Outros" soma os canais fora do top 5)
        const outrasLinhas = linhas.slice(5);
        const somaOutros = k => outrasLinhas.reduce((s, r) => s + (r[k] || 0), 0);
        const linhaDaFatia = i => donutLabels[i] === 'Outros'
            ? { canal: 'Outros', leads: outrosLeads, share: outrosLeads / (totalLeads || 1), vendas: somaOutros('vendas'),
                proposta: outrosLeads ? outrasLinhas.reduce((s, r) => s + r.proposta * r.leads, 0) / outrosLeads : 0, t1r: null }
            : topCanais[i];
        const elDonutCenter = document.getElementById('canaisDonutCenter');
        const centroTotal = () => { if (elDonutCenter) elDonutCenter.innerHTML = `<strong>${fmt(R.length)}</strong><small>leads</small>`; };
        const centroFatia = i => {
            const r = linhaDaFatia(i);
            if (elDonutCenter && r) elDonutCenter.innerHTML = `<span class="canais-donut-canal">${esc(r.canal)}</span>`
                + `<strong>${fmt(r.leads)}</strong><small>${pctN(r.share)} dos leads</small>`
                + `<span class="canais-donut-extra">Proposta ${pctN(r.proposta)} · ${fmt(r.vendas)} venda(s)</span>`
                + (r.t1r != null ? `<span class="canais-donut-extra">1ª resposta ${formatMinutes(r.t1r)}</span>` : '');
        };

        mkChart('chartCanaisDonut', {
            type: 'doughnut',
            data: {
                labels: donutLabels,
                datasets: [{
                    data: donutData,
                    backgroundColor: donutColors,
                    borderWidth: 2,
                    borderColor: corBordaCanvas,
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: '70%',
                plugins: {
                    legend: { display: false },
                    tooltip: { enabled: false },   // os valores aparecem no centro do gráfico ao passar o mouse
                },
                ...onChartClick(i => {
                    const cNome = donutLabels[i];
                    if (cNome === 'Outros') drillTo('outros canais', c => !donutLabels.slice(0, 5).includes(c.canal));
                    else drillTo(`canal ${cNome}`, c => c.canal === cNome);
                }),
                // Depois do onChartClick, que também define onHover (cursor): aqui o centro mostra o canal sob o mouse
                onHover: (evt, ativos) => {
                    evt.native.target.style.cursor = ativos.length ? 'pointer' : 'default';
                    if (ativos.length) centroFatia(ativos[0].index); else centroTotal();
                },
            }
        });

        centroTotal();
        cvDonut.onmouseleave = centroTotal;

        // Legenda: só cor e nome (os números ficam no gráfico, ao passar o mouse, e na aba Tabela)
        const legenda = document.getElementById('canaisLegenda');
        if (legenda) {
            legenda.innerHTML = donutLabels.map((nome, i) => `<li><button type="button" class="canais-legenda-item" data-i="${i}">`
                + `<span class="canais-legenda-cor" style="background:${donutColors[i]}"></span>${esc(nome)}</button></li>`).join('');   // estilo inline dinâmico: cor do canal
            legenda.querySelectorAll('.canais-legenda-item').forEach(b => {
                const i = +b.dataset.i;
                const grafico = Chart.getChart('chartCanaisDonut');
                const realcar = ativo => {
                    if (!grafico) return;
                    grafico.setActiveElements(ativo ? [{ datasetIndex: 0, index: i }] : []);
                    grafico.update();
                    if (ativo) centroFatia(i); else centroTotal();
                };
                b.addEventListener('mouseenter', () => realcar(true));
                b.addEventListener('mouseleave', () => realcar(false));
                b.addEventListener('focus', () => realcar(true));
                b.addEventListener('blur', () => realcar(false));
                b.addEventListener('click', () => {
                    const nome = donutLabels[i];
                    if (nome === 'Outros') drillTo('outros canais', c => !donutLabels.slice(0, 5).includes(c.canal));
                    else drillTo(`canal ${nome}`, c => c.canal === nome);
                });
            });
        }
    }

}
