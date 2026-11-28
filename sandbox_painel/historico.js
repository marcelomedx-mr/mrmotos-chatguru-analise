/* Histórico lido do disco pelo servidor, sem chamar APIs de IA. */
let historicoPagina = 1, historicoPaginas = 1, historicoPedido = null, historicoIniciado = false;
let historicoTamanhoManual = false;
const HIST_TIPOS = { classificacao: 'Análise direta', classificacao_lote: 'Resultado de lote', audio: 'Áudio', lote_envio: 'Envio de lote', lote_consulta: 'Consulta de lote' };
const HIST_RESULTADOS = { valida: 'Válida', invalida: 'Resposta inválida', erro: 'Falha', atual: 'Atual', desatualizada: 'Desatualizada', nao_verificada: 'Validade não verificada' };
const HIST_MODOS = { completa: 'Conversa completa', incremental: 'Somente atualização', nao_registrado: 'Modo não registrado' };

function moedaCusto(valor, detalhado = false) {
    if (valor == null) return 'Não disponível';
    if (valor > 0 && valor < (detalhado ? .000001 : .01)) return detalhado ? '< R$ 0,000001' : '< R$ 0,01';
    return valor.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL', minimumFractionDigits: detalhado ? 4 : 2, maximumFractionDigits: detalhado ? 6 : 2 });
}

function faixaCusto(custo, detalhado = false) {
    if (custo.brl_min == null) return custo.estado === 'operacao' ? 'Valor nos resultados do lote' : 'Não disponível';
    const minimo = moedaCusto(custo.brl_min, detalhado), maximo = moedaCusto(custo.brl_max, detalhado);
    return minimo === maximo ? minimo : `${minimo} a ${maximo}`;
}

function opcoesHistorico() {
    const chamadas = document.getElementById('historicoFonte').value === 'chamadas';
    document.getElementById('historicoResultado').innerHTML = '<option value="">Todos</option>' +
        (chamadas ? ['valida', 'invalida', 'erro'] : ['atual', 'desatualizada', 'nao_verificada'])
            .map(k => `<option value="${k}">${HIST_RESULTADOS[k]}</option>`).join('');
    const tipo = document.querySelector('#historicoFiltros [name=tipo]');
    tipo.disabled = !chamadas;
    tipo.value = '';
}

function renderHistorico() {
    if (historicoIniciado || !modoServidor || !gerenteNoPainel()) return;
    historicoIniciado = true;
    carregarHistorico();
}

async function atualizarConsumoHistorico() {
    if (!modoServidor || !gerenteNoPainel()) return;
    try {
        const resposta = await fetch('/api/uso-tokens', { signal: AbortSignal.timeout(10000) });
        if (!resposta.ok) throw new Error('Consumo indisponível');
        ultimoUso = await resposta.json();
        renderConsumo(ultimoUso);
    } catch (e) { document.getElementById('consumoLocal').hidden = true; }
}

async function carregarHistorico() {
    if (!modoServidor || !gerenteNoPainel()) return;
    historicoPedido?.abort();
    const pedido = new AbortController();
    historicoPedido = pedido;
    const status = document.getElementById('historicoStatus'), conteudo = document.getElementById('historicoConteudo');
    status.textContent = 'Lendo registros locais…';
    conteudo.hidden = true;
    const params = new URLSearchParams(new FormData(document.getElementById('historicoFiltros')));
    params.set('pagina', historicoPagina);
    document.querySelectorAll('.history-pagination button').forEach(b => b.disabled = true);
    try {
        const resposta = await fetch('/api/historico-ia?' + params, { signal: pedido.signal });
        const dados = await resposta.json();
        if (!resposta.ok) throw new Error(dados.erro || 'Não foi possível consultar o histórico.');
        if (pedido.signal.aborted) return;
        historicoPagina = dados.pagina;
        historicoPaginas = dados.paginas;
        desenharHistorico(dados);
        conteudo.hidden = false;
        status.textContent = dados.linhas_ignoradas ? `${fmt(dados.linhas_ignoradas)} linhas incompletas ou inválidas foram ignoradas no diário.` : '';
    } catch (e) {
        if (e.name !== 'AbortError') status.textContent = e.message || 'Não foi possível ler os registros. Tente atualizar novamente.';
    }
}

function desenharHistorico(dados) {
    const chamadas = dados.fonte === 'chamadas', r = dados.resumo;
    const card = (valor, titulo, ajuda) => `<div class="kpi-card"><span class="kpi-value">${fmt(valor)}</span><span class="kpi-label">${esc(titulo)}</span><small>${esc(ajuda)}</small></div>`;
    const cotacao = document.getElementById('historicoCotacao');
    if (!cotacao.value) cotacao.value = dados.cambio.usd_brl;
    const custo = dados.custo_total;
    const totalCusto = custo.calculados ? faixaCusto(custo) : custo.indisponiveis ? 'Não disponível' : moedaCusto(0);
    const custoCard = `<div class="kpi-card"><span class="kpi-value history-cost-value">${esc(totalCusto)}</span><span class="kpi-label">Custo estimado em reais</span><small>${fmt(custo.calculados)} registros calculados · ${fmt(custo.indisponiveis)} sem custo calculável. O total inclui apenas os registros calculados.</small></div>`;
    document.getElementById('historicoKpis').innerHTML =
        custoCard +
        card(dados.total, chamadas ? 'Registros no período' : 'Últimas análises', chamadas ? 'Inclui tentativas e operações de lote' : 'Uma análise salva por conversa') +
        card(r.entrada + r.saida, 'Tokens medidos', `${fmt(r.entrada)} entrada · ${fmt(r.saida)} saída · ${fmt(r.cache_leitura)} da entrada em cache`) +
        card(chamadas ? r.erros + r.invalidas : r.desatualizadas, chamadas ? 'Falhas e respostas inválidas' : 'Análises desatualizadas', chamadas ? `${fmt(r.erros)} falhas · ${fmt(r.invalidas)} inválidas` : 'A conversa mudou após a análise') +
        card(r.sem_medicao, 'Sem medição completa', 'Ausência de dados não significa custo zero') +
        (chamadas ? card(Math.round(r.economia_chars_estimada / 3.5), 'Contexto evitado · estimativa', 'Texto reduzido pela análise incremental, em tokens aproximados') : '');
    const dias = Object.entries(dados.dias).slice(-14), max = Math.max(1, ...dias.map(([, v]) => v.registros));
    document.getElementById('historicoDias').innerHTML = dias.length ? dias.map(([dia, v]) =>
        `<div class="history-day"><span>${esc(dia)}</span><div class="history-bar"><div style="width:${Math.round(v.registros / max * 100)}%"></div></div><strong>${fmt(v.registros)}</strong><small>${fmt(v.tokens)} tokens medidos</small></div>`).join('') : '<p>Nenhum registro neste período.</p>';
    const cabecalhos = ['Data e hora', 'Conversa', 'Processamento', 'Resultado', 'Tokens', 'Custo estimado (R$)', 'Detalhes'];
    document.getElementById('historicoTotal').textContent = `${fmt(dados.total)} registros encontrados. A ficha abre a situação atual da conversa.`;
    document.getElementById('historicoTabela').innerHTML = '<thead><tr>' + cabecalhos.map(c => `<th scope="col">${c}</th>`).join('') + '</tr></thead><tbody>' +
        (dados.registros.length ? dados.registros.map(item => {
            const t = item.tokens, d = item.detalhes || {};
            const valorToken = k => k in t ? fmt(t[k]) : 'Sem medição';
            const nome = item.nome || (item.tipo === 'audio' ? 'Áudio (sem identificação pessoal)' : item.id || 'Operação de lote');
            const campos = [
                esc(item.em ? formatDate(item.em) : 'Sem data'),
                (item.tem_ficha ? `<button type="button" class="history-open" data-history-id="${esc(item.id)}">${esc(nome)}</button>` : esc(nome)) + (item.id ? `<small>${esc(item.id)}</small>` : ''),
                `${esc(HIST_TIPOS[item.tipo] || item.tipo)}<small>${esc(item.modelo)}<br>${esc(HIST_MODOS[item.modo] || item.modo)}</small>`,
                `<span class="history-result ${['erro', 'invalida', 'desatualizada'].includes(item.resultado) ? 'history-warning' : ''}">${esc(HIST_RESULTADOS[item.resultado] || item.resultado)}</span>${item.codigo_http ? `<small>HTTP ${esc(item.codigo_http)}</small>` : ''}`,
                `${esc(valorToken('entrada'))} entrada<small>${esc(valorToken('saida'))} saída${'cache_leitura' in t ? `<br>${fmt(t.cache_leitura)} da entrada em cache` : ''}</small>`,
                `${esc(faixaCusto(item.custo, true))}<small>${esc(item.custo.motivo || '')}</small>`,
                `<details><summary>Ver detalhes</summary>${d.mensagens_analisadas != null ? `<p>${fmt(d.mensagens_analisadas)} mensagens analisadas</p>` : ''}${d.funil ? `<p>Etapa: ${esc(FUNNEL_LABELS[d.funil] || d.funil)}</p>` : ''}${d.gargalo ? `<p>Gargalo: ${esc(BOTTLENECK_LABELS[d.gargalo] || d.gargalo)}</p>` : ''}${d.prioridade ? `<p>Prioridade: ${esc(PRIORITY_LABELS[d.prioridade] || d.prioridade)}</p>` : ''}${item.tentativa ? `<p>Tentativa ${fmt(item.tentativa)}</p>` : ''}${item.duracao_ms != null ? `<p>Duração: ${(item.duracao_ms / 1000).toLocaleString('pt-BR')} s</p>` : ''}${d.quantidade_conversas ? `<p>${fmt(d.quantidade_conversas)} conversas no lote</p>` : ''}${d.estado_lote ? `<p>${esc(d.estado_lote)}</p>` : ''}${item.execucao ? `<p>Execução: ${esc(item.execucao)}</p>` : ''}${!Object.keys(d).length && !item.execucao ? '<p>Este registro antigo não tem detalhes adicionais.</p>' : ''}</details>`
            ];
            return '<tr>' + campos.map((html, i) => `<td data-title="${cabecalhos[i]}">${html}</td>`).join('') + '</tr>';
        }).join('') : `<tr><td colspan="7">${chamadas ? 'Ainda não há chamadas registradas com estes filtros. O diário será preenchido nas próximas operações normais; as análises antigas estão na visão “Últimas análises salvas”.' : 'Nenhuma análise encontrada com estes filtros.'}</td></tr>`) + '</tbody>';
    document.getElementById('historicoPagina').textContent = `Página ${dados.pagina} de ${dados.paginas}`;
    document.querySelectorAll('.history-page-label').forEach(el => { el.textContent = `Página ${dados.pagina} de ${dados.paginas}`; });
    document.querySelectorAll('[data-history-page]').forEach(b => { b.disabled = b.dataset.historyPage === 'anterior' ? dados.pagina <= 1 : dados.pagina >= dados.paginas; });
    document.getElementById('historicoAnterior').disabled = dados.pagina <= 1;
    document.getElementById('historicoProxima').disabled = dados.pagina >= dados.paginas;
}

document.addEventListener('DOMContentLoaded', () => {
    opcoesHistorico();
    if (matchMedia('(max-width: 600px)').matches) document.getElementById('historicoTamanho').value = '10';
    const aplicar = () => { historicoPagina = 1; carregarHistorico(); };
    document.getElementById('historicoFiltros').addEventListener('submit', e => { e.preventDefault(); aplicar(); });
    document.getElementById('historicoFonte').addEventListener('change', () => { opcoesHistorico(); aplicar(); });
    document.getElementById('historicoTamanho').addEventListener('change', () => { historicoTamanhoManual = true; aplicar(); });
    matchMedia('(max-width: 600px)').addEventListener('change', e => {
        if (historicoTamanhoManual) return;
        document.getElementById('historicoTamanho').value = e.matches ? '10' : '50';
        if (historicoIniciado) aplicar();
    });
    document.getElementById('historicoLimpar').addEventListener('click', () => { document.getElementById('historicoFiltros').reset(); if (matchMedia('(max-width: 600px)').matches) document.getElementById('historicoTamanho').value = '10'; opcoesHistorico(); aplicar(); });
    document.getElementById('historicoAtualizar').addEventListener('click', () => { carregarHistorico(); atualizarConsumoHistorico(); });
    document.getElementById('historicoAnterior').addEventListener('click', () => { if (historicoPagina > 1) { historicoPagina--; carregarHistorico(); } });
    document.getElementById('historicoProxima').addEventListener('click', () => { if (historicoPagina < historicoPaginas) { historicoPagina++; carregarHistorico(); } });
    document.querySelectorAll('[data-history-page]').forEach(b => b.addEventListener('click', () => {
        historicoPagina += b.dataset.historyPage === 'anterior' ? -1 : 1;
        carregarHistorico();
    }));
    document.getElementById('historicoTabela').addEventListener('click', e => {
        const botao = e.target.closest('[data-history-id]');
        if (botao && D.conversas.some(c => c.id === botao.dataset.historyId)) openLeadModal(botao.dataset.historyId);
    });
});
