// Tela Atendimento (aba sellers): avaliação, vendedores que saíram, metas, placar, roteiro, objeções e práticas.
// Parte do painel que saiu do app.js (spec 019, frente H), sem mudar nada: script clássico no mesmo escopo global,
// carregado depois do app.js (ordem no index.html). Usa a base do app.js; as telas são desenhadas depois do DOMContentLoaded.

// ═══════════════════════════════════════════════
// ATENDIMENTO (vendedores)
// ═══════════════════════════════════════════════

// Faixas da 1ª resposta por vendedor, em minutos úteis (spec 019 A: o rótulo diz o que a conta usa)
const T1R_FAIXAS = [
    { label: 'até 15 min úteis', test: t => t != null && t <= RESPOSTA_RAPIDA_MIN, color: '#30d158' },
    { label: '15–60 min', test: t => t > 15 && t <= 60, color: '#00c7be' },
    { label: '1–4 h', test: t => t > 60 && t <= 240, color: '#ffcc00' },
    { label: '4–24 h', test: t => t > 240 && t <= 1440, color: '#ff9500' },
    { label: 'mais de 24 h', test: t => t > 1440, color: '#ff453a' },
    { label: 'sem resposta', test: t => t == null, color: '#545458' },
];

function statsVendedor(rows, primeiras = rows) {
    const t = primeiras.map(c => c.tempo_1a_resposta).filter(x => x != null && x >= 0);
    const tUtil = primeiras.map(c => c.tempo_1a_resposta_util).filter(x => x != null && x >= 0);
    const n = rows.length;
    // "% até 15 min" em minutos úteis, sobre as 1ªs respostas (spec 019 A): a mesma conta do velocímetro e do cartão
    const rapida = respostaRapidaUtil(primeiras);
    return {
        leads: n,
        primeiras: primeiras.length,
        respondidas: rapida.respondidas,
        t1r: t.length ? median(t) : null,
        rapido: rapida.taxa,
        t1rUtil: tUtil.length ? median(tUtil) : null,
        naoSeguiu: rows.filter(c => c.gargalo_cod === 'VEND_NAO_SEGUIU').length / (n || 1),
        proposta: rows.filter(c => c._proposta).length / (n || 1),
        vendas: rows.filter(c => c._vendaStatus === 'confirmada').length,
    };
}

// ── Avaliação do atendimento (spec 018) ──
// O ranking pela nota da IA saiu: a tabela do time (gerente) e o cartão "Sua semana" (carteira) ficam em
// gamificacao.js (renderAvaliacao), com os números prontos do bloco `avaliacao` do data.js.

// ── Vendedores que saíram: o gerente desliga, todos os logins passam a ver a mesma lista ──
// O histórico continua todo lá (Visão Geral, Explorar Leads); só o ranking, o placar e os gráficos
// do time deixam de contar com quem saiu.
function renderGerenciarVendedores() {
    const pode = podeEditarMetas();   // mesma regra das metas: login ligado a vendedor só vê
    const ultima = {}, total = {};
    D.conversas.forEach(c => {
        const v = c.vendedor_principal;
        if (!v || v === 'Sem vendedor') return;
        total[v] = (total[v] || 0) + 1;
        if (c.ultima_msg_iso && c.ultima_msg_iso > (ultima[v] || '')) ultima[v] = c.ultima_msg_iso;
    });
    const nomes = [...new Set([...VENDEDORES, ...Object.keys(vendedoresInativos)])];
    // Quem está na loja primeiro, do contato mais recente para o mais antigo (quem sumiu fica no fim dos ativos)
    nomes.sort((a, b) => desligado(a) - desligado(b) || (ultima[b] || '').localeCompare(ultima[a] || '') || a.localeCompare(b));
    const nDesligados = nomes.filter(desligado).length;
    document.getElementById('gerenciarResumo').textContent = `Vendedores na loja${nDesligados ? ` (${nDesligados} desligado${nDesligados > 1 ? 's' : ''})` : ''}`;
    const quando = v => {
        if (!ultima[v]) return '—';
        const d = diasEntre(ultima[v].slice(0, 10), hojeISO());
        return `${formatDia(ultima[v])} · ${d <= 0 ? 'hoje' : d === 1 ? 'há 1 dia' : `há ${d} dias`}`;
    };
    const etiqueta = v => {
        const i = vendedoresInativos[v];
        return i ? ` <span class="tag-mini tag-parada" title="${esc(`Desligado em ${formatDia(i.desde)}${i.por ? ' por ' + i.por : ''}`)}">desligado</span>`
            + (pode && modoServidor && ehGerenteAtual ? ` <button type="button" class="btn-link" data-ger-redistribuir="${esc(v)}">Dividir os clientes</button>` : '') : '';
    };
    document.getElementById('tblGerenciar').innerHTML = `<thead><tr><th>Vendedor</th><th class="num">Conversas</th><th>Última conversa</th>
        <th title="Desmarque quando o vendedor sair da loja">Está na loja</th></tr></thead><tbody>${nomes.map(v => `<tr class="${desligado(v) ? 'rank-fora' : ''}">
        <td><strong>${esc(shortName(v))}</strong>${etiqueta(v)}</td>
        <td class="num">${fmt(total[v] || 0)}</td><td>${esc(quando(v))}</td>
        <td><input type="checkbox" data-vendedor-ativo="${esc(v)}" ${desligado(v) ? '' : 'checked'} ${pode ? '' : 'disabled'}
            aria-label="${esc(shortName(v))} está na loja"></td></tr>`).join('')}</tbody>`;
    document.getElementById('gerenciarNota').textContent = pode
        ? 'Desligar tira a pessoa da avaliação, do placar e dos gráficos do time. As conversas continuam nos números da loja e os leads dela seguem na fila para outro vendedor assumir. Dá para religar a qualquer momento.'
        : 'Só o gerente (login sem vendedor ligado) liga e desliga vendedores.';
    document.getElementById('mostrarInativos').checked = mostrarInativos;
    document.getElementById('gerenciarVendedores').hidden = !nomes.length;
}

async function onGerenciarChange(e) {
    const caixa = e.target.closest('[data-vendedor-ativo]');
    if (!caixa) return;
    const vendedor = caixa.dataset.vendedorAtivo, ativo = caixa.checked;
    const aviso = document.getElementById('vendedoresAviso');
    aviso.hidden = true;
    caixa.disabled = true;
    try {
        await exigirGravacaoDisponivel();
        if (modoServidor) {
            const r = await postJSON('/api/vendedores', { vendedor, ativo });
            if (!r.inativos || typeof r.inativos !== 'object' || Array.isArray(r.inativos)
                || !Array.isArray(r.logins_ligados)) throw erroGravacaoIncerta();
            vendedoresInativos = r.inativos;
            assinaturaRegistros = '';   // a próxima consulta ao servidor não estranha a lista nova
            // Spec 019: o gerente tira o acesso e divide os clientes pela tela (antes: um comando no computador do servidor)
            if (r.logins_ligados.length || !ativo) {
                aviso.innerHTML = (r.logins_ligados.length
                    ? `${esc(shortName(vendedor))} ainda entra no painel com o login ${esc(r.logins_ligados.join(', '))}. `
                        + r.logins_ligados.map(n => `<button type="button" class="btn-link" data-ger-desligar-login="${esc(n)}" data-ativo="nao">Desligar o login ${esc(n)}</button>`).join(' ')
                    : '')
                    + (!ativo ? ` <button type="button" class="btn-link" data-ger-redistribuir="${esc(vendedor)}">Dividir os clientes de ${esc(shortName(vendedor))}</button>` : '');
                aviso.hidden = false;
            }
        } else {
            const novos = { ...vendedoresInativos };
            if (ativo) delete novos[vendedor];
            else novos[vendedor] = { desde: hojeISO(), por: 'este navegador', em: agoraLocal() };
            salvarLocal(INATIVOS_STORAGE_KEY, novos);
            vendedoresInativos = novos;
        }
        popularFiltroVendedor();
        ABAS_DADOS.forEach(t => dirtyTabs.add(t));
        renderTab(currentTab);
    } catch (err) {
        mostrarAviso(`Não foi possível ${ativo ? 'religar' : 'desligar'} ${shortName(vendedor)}: ${String(err.message).replace(/\.$/, '')}.`, { tipo: 'erro' });
        caixa.checked = !ativo;
        caixa.disabled = false;
    }
}

function onMostrarInativos(e) {
    mostrarInativos = e.target.checked;
    try { localStorage.setItem(MOSTRAR_INATIVOS_STORAGE_KEY, mostrarInativos ? '1' : '0'); } catch (err) {}
    ABAS_DADOS.forEach(t => dirtyTabs.add(t));
    renderTab(currentTab);
}

// ── Metas (vendas): seguem o filtro do topo; as vendas vêm do RevendaMais (decisão de 2026-10-20) ──
// Terceira aba do cartão "Desempenho do time" (pedido do dono em 2026-10-21); true enquanto ela estiver aberta
let MOSTRAR_METAS = false;
let editandoMetas = false;
let mesDasMetas = '';   // mês que o quadro mostra (e que "Salvar metas" grava)
const podeEditarMetas = () => !modoServidor || gerenteNoPainel();   // vendedor comum só vê

function mesAtual() {
    return hojeISO().slice(0, 7);
}

function renderMetas() {
    const hoje = hojeISO();
    const jan = janelaDaMeta(G.de, G.ate, hoje);
    const mes = mesDasMetas = jan.mes;
    const m = metas[mes] || {};
    const metaV = m.vendedores || {};
    const doRM = vendasRMPorVendedor(obterVendasReaisRM(), VENDEDORES, G.de, G.ate, shortName);
    const nomeMes = new Date(+mes.slice(0, 4), +mes.slice(5, 7) - 1, 1).toLocaleDateString('pt-BR', { month: 'long', year: 'numeric' });
    const linha = (nome, meta, vendas) => ({ nome, meta, vendas,
        ritmo: jan.comparaMeta ? jan.ritmo(vendas) : null, pct: jan.comparaMeta && meta ? vendas / meta : null });
    // Editando, todos aparecem: "Salvar metas" grava só as linhas da tabela
    const filtrado = G.vendedor && !editandoMetas;
    const nomes = [...new Set([...VENDEDORES, ...Object.keys(metaV), ...Object.keys(doRM.porVendedor)])]
        .filter(n => naEquipe(n) && (!filtrado || n === G.vendedor) && (editandoMetas || verLinhaDe(n)));
    const linhas = nomes.map(n => linha(n, metaV[n] ?? null, doRM.porVendedor[n] || 0));
    const extras = filtrado || !gerenteDoChecklist() ? [] : [
        ...Object.entries(doRM.semCadastro).map(([n, q]) => ({ ...linha(null, null, q), rotulo: `${shortName(n)} (só no RevendaMais)` })),
        ...(doRM.semVendedor ? [{ ...linha(null, null, doRM.semVendedor), rotulo: 'Sem vendedor no RevendaMais' }] : []),
    ];
    const loja = linha('Loja', m.loja ?? null, doRM.total);

    const periodo = G.de || G.ate ? `de ${formatDia(G.de || D.conversas.map(c => c._dia).filter(Boolean).sort()[0])} a ${formatDia(G.ate || hoje)}` : 'em toda a base';
    document.getElementById('metasTitulo').textContent = jan.comparaMeta ? `Metas do mês — ${nomeMes}` : `Vendas por vendedor — ${rotuloPeriodoG()}`;
    const temMeta = m.loja || Object.keys(metaV).length;
    document.getElementById('metasInfo').textContent = (escopoCarteira
        ? 'As vendas do RevendaMais não aparecem para login de carteira.'
        : jan.comparaMeta
            ? `Vendas do RevendaMais ${periodo}, ${ROTULO_DATA_DA_VENDA}.` + (mes === mesAtual() ? ` Dia ${jan.dia} de ${jan.diasMes}.` : '')
            : `Vendas do RevendaMais ${periodo}, ${ROTULO_DATA_DA_VENDA}. Para ver ritmo e % da meta, escolha "Este mês".`)
        + (temMeta ? '' : ` Sem meta para ${nomeMes}.`)
        + (filtrado ? ` Só ${shortName(G.vendedor)}; a linha Loja soma todos.` : '')
        + (extras.some(l => l.rotulo.endsWith('(só no RevendaMais)')) ? ' "Só no RevendaMais": nome sem vendedor no painel.' : '')
        + (podeEditarMetas() ? '' : ' Só o gerente altera as metas.');
    document.getElementById('metasAcoes').innerHTML = !podeEditarMetas() ? ''
        : editandoMetas ? '<button type="button" class="btn-export" data-metas="salvar">Salvar metas</button> <button type="button" class="btn-secondary" data-metas="cancelar">Cancelar</button>'
        : '<button type="button" class="btn-secondary" data-metas="editar">' + ic('pen') + ' Definir metas</button>';
    const campoMeta = (nome, valor) => editandoMetas && nome
        ? `<input type="number" min="0" max="10000" step="1" class="meta-input" data-nome="${esc(nome)}" value="${valor ?? ''}" aria-label="Meta de ${esc(shortName(nome))}">`
        : (valor == null ? '—' : fmt(valor));
    const tr = (l, rotulo) => `<tr><td>${esc(rotulo)}</td><td class="num">${campoMeta(l.nome, l.meta)}</td>
        <td class="num">${fmt(l.vendas)}</td>
        <td class="num">${l.ritmo == null ? '—' : fmt(l.ritmo)}</td>
        <td class="num">${l.pct == null ? '—' : pctN(l.pct)}</td></tr>`;
    document.getElementById('tblMetas').innerHTML = `<thead><tr><th>Vendedor</th><th class="num" title="Meta de ${esc(nomeMes)}">Meta</th>
        <th class="num" title="Vendas lançadas no RevendaMais no período do filtro do topo, pela data da venda">Vendas (RevendaMais)</th>
        <th class="num" title="Projeção para o fim do mês no ritmo atual">Ritmo</th>
        <th class="num">% da meta</th></tr></thead><tbody>${linhas.map(l => tr(l, shortName(l.nome))).join('')}${extras.map(l => tr(l, l.rotulo)).join('')}</tbody>
        <tfoot>${tr(loja, 'Loja')}</tfoot>`;
}

async function onMetasClick(e) {
    const b = e.target.closest('[data-metas]');
    if (!b) return;
    if (b.dataset.metas !== 'salvar') {
        editandoMetas = b.dataset.metas === 'editar';
        return renderMetas();
    }
    const valor = el => el.value === '' ? null : Math.max(0, Math.round(Number(el.value)));
    const vendedores = {};
    let loja = null;
    document.querySelectorAll('#tblMetas .meta-input').forEach(el => {
        if (el.dataset.nome === 'Loja') loja = valor(el); else if (valor(el) != null) vendedores[el.dataset.nome] = valor(el);
    });
    const corpo = { mes: mesDasMetas || mesAtual(), loja, vendedores };
    b.disabled = true;
    try {
        await exigirGravacaoDisponivel();
        if (modoServidor) {
            const r = await postJSON('/api/metas', corpo);
            if (!r.metas || typeof r.metas !== 'object' || Array.isArray(r.metas)) throw erroGravacaoIncerta();
            metas = r.metas;
        }
        else {
            const novas = { ...metas, [corpo.mes]: { loja, vendedores, por: 'este navegador', em: agoraLocal() } };
            salvarLocal(METAS_STORAGE_KEY, novas);
            metas = novas;
        }
        editandoMetas = false;
        dirtyTabs.add('overview');
        renderMetas();
        mostrarAviso(`Metas de ${new Date(+corpo.mes.slice(0, 4), +corpo.mes.slice(5, 7) - 1, 1).toLocaleDateString('pt-BR', { month: 'long', year: 'numeric' })} salvas.`);
    } catch (err) {
        // No próprio cartão, ao lado dos botões (era um alert do navegador, e salvar não mostrava confirmação)
        const acoes = document.getElementById('metasAcoes');
        let erro = acoes.querySelector('.form-erro');
        if (!erro) {
            erro = document.createElement('p');
            erro.className = 'form-erro';
            erro.setAttribute('role', 'alert');
            acoes.appendChild(erro);
        }
        erro.textContent = `Não foi possível salvar as metas: ${String(err.message).replace(/\.$/, '')}.`;
        erro.hidden = false;
        b.disabled = false;
    }
}

function abrirDrawerDesafogarVendedor(vendedorAlvo, vendedoresLista) {
    const leadsDesafogar = quentesAguardando().filter(c => c.vendedor_principal === vendedorAlvo);
    const outrosVendedores = (vendedoresLista || VENDEDORES).filter(v => v !== vendedorAlvo && !desligado(v));
    window.abrirDrawerCampanha({
        tag: 'Gestão de Carteira • Desafogar',
        titulo: `Desafogar: ${shortName(vendedorAlvo)}`,
        sub: `<strong>${leadsDesafogar.length}</strong> lead(s) quentes parados aguardando resposta. Transfira para reequilibrar o atendimento.`,
        html: `
            <div class="drawer-lead-list">
                ${leadsDesafogar.map(c => `
                    <div class="drawer-lead-card" data-desafogar-card="${esc(c.id)}">
                        <div class="drawer-lead-head">
                            <strong class="opp-kanban-card-name">${esc(c.nome)}</strong>
                            <span class="badge badge-prio-${c.prioridade}">${PRIORITY_LABELS[c.prioridade]}</span>
                        </div>
                        <div class="drawer-lead-sub">
                            ${esc(c.modelo || 'Moto não identificada')} • parada há ${c._diasParado ?? 0}d • ${esc(c.telefone)}
                        </div>
                        <div class="drawer-lead-actions">
                            <select class="desafogar-select drawer-transfer-select" data-lead-id="${esc(c.id)}">
                                <option value="">Transferir para...</option>
                                ${outrosVendedores.map(v => `<option value="${esc(v)}">${esc(shortName(v))}</option>`).join('')}
                            </select>
                            <button type="button" class="btn-action desafogar-btn drawer-action-btn" data-lead-id="${esc(c.id)}">Transferir</button>
                        </div>
                    </div>
                `).join('')}
            </div>
        `,
        onMount: el => {
            el.querySelectorAll('.desafogar-btn').forEach(b => {
                b.addEventListener('click', async () => {
                    const cid = b.dataset.leadId;
                    const sel = el.querySelector(`.desafogar-select[data-lead-id="${cid}"]`);
                    const novoVendedor = sel ? sel.value : '';
                    if (!novoVendedor) return mostrarAviso('Selecione o vendedor de destino.');
                    b.disabled = true;
                    b.textContent = 'Transferindo...';
                    try {
                        const res = await postJSON('/api/ajustes', { id: cid, vendedor: novoVendedor, campos: { responsavel: novoVendedor } });
                        if (res && res.erro) {
                            mostrarAviso('Não foi possível transferir: ' + res.erro);
                            b.disabled = false;
                            b.textContent = 'Transferir';
                            return;
                        }
                        if (!ajustesLeads[cid]) ajustesLeads[cid] = { campos: {} };
                        ajustesLeads[cid].campos.responsavel = novoVendedor;
                        const leadObj = D.conversas.find(x => x.id === cid);
                        if (leadObj) leadObj.vendedor_principal = novoVendedor;
                        const card = el.querySelector(`[data-desafogar-card="${cid}"]`);
                        if (card) {
                            card.classList.add('row-done');
                            card.innerHTML = `<span class="drawer-transfer-ok">${ic('check-circle')} Transferido para ${esc(shortName(novoVendedor))}!</span>`;
                        }
                        aoMudarRegistros();
                    } catch (err) {
                        mostrarAviso('Erro ao transferir: ' + err.message);
                        b.disabled = false;
                        b.textContent = 'Transferir';
                    }
                });
            });
        }
    });
}

function renderSellersCommandDeck(resumo, R, vendedores) {
    // Card 1: o checklist do time (spec 018: a nota da IA saiu da tela). Mostra os passos que o time mais deixa de
    // fazer no período; o de cada pessoa fica na Avaliação do atendimento, sem ranking
    const elQual = document.getElementById('bentoSellersQualidade');
    if (elQual) {
        const a = resumo.atendimento;
        const nomeItem = Object.fromEntries(ROTEIRO);
        const pct = x => Math.round(x * 100);
        elQual.innerHTML = `
            <div class="cmd-card-head">
                <div>
                    <span class="cmd-card-kicker">${ic('clipboard')} Atendimento (checklist)</span>
                    <div class="cmd-hero-row">
                        <span class="cmd-hero-val">${a.taxa == null ? '—' : a.taxa + '%'}</span>
                        <span class="cmd-hero-unit">dos passos feitos</span>
                    </div>
                </div>
                <span class="badge badge-neutral">${fmt(a.feitos)} de ${fmt(a.aplicaveis)} passos</span>
            </div>
            <div class="task-prog-list">
                ${a.faltam.length ? a.faltam.map(x => `<div class="sla-faixa-row"
                     data-tip-title="${esc(nomeItem[x.item] || x.item)}"
                     data-tip-hero="${pct(x.taxa)}% das conversas em que se aplicava"
                     data-tip-rows="Feito em ${fmt(x.sim)} de ${fmt(x.aplicaveis)} conversas"
                     data-tip-foot="Um dos passos que o time mais deixa de fazer no período">
                    <span class="sla-faixa-label"><span class="status-dot-sm fill-tone-info"></span>${esc(nomeItem[x.item] || x.item)}</span>
                    <div class="sellers-pilar-bar-wrap">
                        <div class="bento-gargalo-track"><div class="bento-gargalo-fill fill-tone-info" style="width:${pct(x.taxa)}%"></div></div>` + // estilo inline dinâmico: largura calculada em tempo real
                        `<strong class="sla-faixa-val">${pct(x.taxa)}%</strong>
                    </div>
                </div>`).join('') : `<div class="cmd-sub-note">${ic('clipboard')} Os passos aparecem quando a IA marcar o checklist das conversas do período.</div>`}
            </div>
            <div class="cmd-card-foot">
                <span>${fmt(a.conversas)} ${a.conversas === 1 ? 'conversa' : 'conversas'} com checklist</span>
                <button type="button" class="btn-link cmd-foot-cta" data-sellers-avaliacao="1">Avaliação de cada um →</button>
            </div>
        `;
    }

    // Card 2: Velocidade Comercial (1ª resposta)
    const elVel = document.getElementById('bentoSellersVelocidade');
    if (elVel) {
        const v = resumo.velocidade;
        const rowsAtivas = R.filter(c => naEquipe(c.primeiro_responsavel) && !desligado(c.primeiro_responsavel));
        // Minutos úteis, sobre as 1ªs respostas (spec 019 A): a mesma conta do selo, do velocímetro e do placar
        const faixas = respostaRapidaUtil(rowsAtivas);
        const tot = faixas.respondidas || 1;
        const nFast = faixas.rapidas, nMid = faixas.ate1h, nSlow = faixas.depois1h;
        const pFast = Math.round((nFast / tot) * 100);
        const pMid = Math.round((nMid / tot) * 100);
        const pSlow = faixas.respondidas ? Math.max(0, 100 - pFast - pMid) : 0;

        elVel.innerHTML = `
            <div class="cmd-card-head">
                <div>
                    <span class="cmd-card-kicker">${ic('zap')} 1ª Resposta (horário útil)</span>
                    <div class="cmd-hero-row">
                        <span class="cmd-hero-val">${v.t1rUtil == null ? '—' : formatMinutes(v.t1rUtil)}</span>
                        <span class="cmd-hero-unit">mediana útil</span>
                    </div>
                </div>
                <span class="badge badge-neutral">${faixas.respondidas ? `${pFast}% até 15 min úteis` : 'Sem 1ª resposta no período'}</span>
            </div>
            <div class="sla-bar-section"
                 data-tip-title="Distribuição da 1ª Resposta"
                 data-tip-hero="${pFast}% até 15 min úteis"
                 data-tip-rows="Até 15 min úteis: ${fmt(nFast)} (${pFast}%) | 15 a 60 min úteis: ${fmt(nMid)} (${pMid}%) | Mais de 1 h útil: ${fmt(nSlow)} (${pSlow}%) | Mediana corrida: ${v.t1rCorrido == null ? '—' : formatMinutes(v.t1rCorrido)}"
                 data-tip-foot="Base: ${fmt(faixas.respondidas)} 1ª(s) resposta(s) do time no período, contando só o horário da loja">
                <div class="sla-bar-meta">
                    <span>Até 15 min (${pFast}%)</span>
                    <span>15–60 min (${pMid}%)</span>
                    <span>Mais de 1 h (${pSlow}%)</span>
                </div>
                <div class="sla-stacked-bar">
                    <div class="sla-seg-fast" style="width:${pFast}%"></div>` + // estilo inline dinâmico: largura calculada em tempo real
                    `<div class="sla-seg-mid" style="width:${pMid}%"></div>` + // estilo inline dinâmico: largura calculada em tempo real
                    `<div class="sla-seg-slow" style="width:${pSlow}%"></div>` + // estilo inline dinâmico: largura calculada em tempo real
                `</div>
            </div>
            <div class="sla-faixas-grid cmd-tick-section">
                <div class="bento-desfecho-item"
                     data-tip-title="Tempo Corrido (Mediana)"
                     data-tip-hero="${v.t1rCorrido == null ? '—' : formatMinutes(v.t1rCorrido)}"
                     data-tip-rows="Inclui noites e domingos | Horário útil: ${v.t1rUtil == null ? '—' : formatMinutes(v.t1rUtil)}">
                    <div class="bento-desfecho-head">Mediana corrida</div>
                    <div class="bento-desfecho-val">${v.t1rCorrido == null ? '—' : formatMinutes(v.t1rCorrido)}</div>
                </div>
                <div class="bento-desfecho-item"
                     data-tip-title="Esperaram mais de 1 hora útil"
                     data-tip-hero="${fmt(nSlow)} cliente(s)"
                     data-tip-rows="1ª resposta depois de 1 hora dentro do horário da loja">
                    <div class="bento-desfecho-head">Mais de 1 h útil</div>
                    <div class="bento-desfecho-val">${fmt(nSlow)}</div>
                </div>
            </div>
            <div class="cmd-card-foot">
                <span>${fmt(faixas.respondidas)} 1ª(s) resposta(s) no período</span>
                ${nSlow ? `<button type="button" class="btn-link cmd-foot-cta" data-sellers-lentos="1">Ver quem esperou →</button>` : '<span></span>'}
            </div>
        `;
    }

    // Card 3: Eficiência de Funil & Seguimento
    const elConv = document.getElementById('bentoSellersConversao');
    if (elConv) {
        const cv = resumo.conversao;
        elConv.innerHTML = `
            <div class="cmd-card-head">
                <div>
                    <span class="cmd-card-kicker">${ic('target')} Evolução p/ Proposta</span>
                    <div class="cmd-hero-row">
                        <span class="cmd-hero-val">${cv.pctProposta}%</span>
                        <span class="cmd-hero-unit">chegaram a proposta</span>
                    </div>
                </div>
                <span class="badge badge-success">${fmt(cv.vendas)} venda(s) conf.</span>
            </div>
            <div class="task-prog-list">
                <div class="task-prog-item" data-sellers-filter-prop="1"
                     data-tip-title="Chegaram a Proposta / Negociação"
                     data-tip-hero="${cv.pctProposta}% da carteira ativa"
                     data-tip-rows="Leads que receberam condição comercial, simulação aprovada ou avançaram ao fechamento"
                     data-tip-foot="Clique para listar as conversas que chegaram a proposta">
                    <span class="task-prog-label"><span class="status-dot-sm fill-tone-success"></span>Com proposta enviada</span>
                    <span class="task-prog-val text-tone-success">${cv.pctProposta}%</span>
                </div>
                <div class="task-prog-item" data-sellers-filter-aband="1"
                     data-tip-title="Vendedor Não Deu Seguimento (IA)"
                     data-tip-hero="${cv.pctNaoSeguiu}% de abandono"
                     data-tip-rows="Conversas em que o cliente demonstrou interesse mas o vendedor parou de acompanhar"
                     data-tip-foot="Clique para auditar as conversas sem seguimento">
                    <span class="task-prog-label"><span class="status-dot-sm fill-tone-danger"></span>Não deu seguimento</span>
                    <span class="task-prog-val text-tone-danger">${cv.pctNaoSeguiu}%</span>
                </div>
            </div>
            <div class="cmd-card-foot">
                <span>Carteira: ${fmt(cv.leads)} leads</span>
                <button type="button" class="btn-link cmd-foot-cta" id="cmdBtnSellersMetas">${ic('target')} Metas do mês →</button>
            </div>
        `;
    }

    // Card 4: Carga & Fila Quente por Vendedor
    const elCarga = document.getElementById('bentoSellersCarga');
    if (elCarga) {
        const cg = resumo.carga;
        // Ordem alfabética (operacao.js), só as linhas que a pessoa pode ver; até 4 nomes e "mais N"
        const visiveis = cg.vendedoresComQuentes.filter(x => verLinhaDe(x.vendedor));
        const top3 = visiveis.slice(0, 4);
        const maxQ = Math.max(1, ...top3.map(x => x.quentes));
        elCarga.innerHTML = `
            <div class="cmd-card-head">
                <div>
                    <span class="cmd-card-kicker">${ic('flame')} Quentes esperando agora</span>
                    <div class="cmd-hero-row">
                        <span class="cmd-hero-val">${fmt(cg.quentesTotal)}</span>
                        <span class="cmd-hero-unit">clientes aguardando</span>
                    </div>
                </div>
                <span class="badge ${cg.quentesTotal > 0 ? 'badge-warning' : 'badge-success'}">${cg.vendedoresComQuentes.length} vendedor(es)</span>
            </div>
            <div class="task-prog-list">
                ${top3.length ? top3.map(item => {
                    const wPct = Math.max(12, Math.round((item.quentes / maxQ) * 100));
                    return `<div class="sla-faixa-row" data-sellers-desafogar="${esc(item.vendedor)}"
                        data-tip-title="Fila quente de ${esc(shortName(item.vendedor))}"
                        data-tip-hero="${fmt(item.quentes)} lead(s) quente(s) esperando"
                        data-tip-rows="Carteira no filtro: ${fmt(item.leads)} leads | Prioridade alta aguardando resposta"
                        data-tip-foot="${gerenteNoPainel() ? 'Clique para desafogar / transferir leads deste vendedor' : 'Clique para ver os leads quentes deste vendedor'}">
                        <span class="sla-faixa-label"><span class="status-dot-sm fill-tone-warning"></span>${esc(shortName(item.vendedor))}</span>
                        <div class="sellers-pilar-bar-wrap">
                            <div class="bento-gargalo-track"><div class="bento-gargalo-fill fill-tone-warning" style="width:${wPct}%"></div></div>` + // estilo inline dinâmico: largura calculada em tempo real
                            `<strong class="sla-faixa-val text-tone-warning">${fmt(item.quentes)}</strong>
                        </div>
                    </div>`;
                }).join('') : cg.quentesTotal
                    // Quem não vê as linhas de cada um (login sem vendedor) vê só o total do time
                    ? `<div class="cmd-sub-note">${ic('flame')} ${fmt(cg.quentesTotal)} cliente(s) quente(s) esperando no time. Abra a fila para atender.</div>`
                    : '<div class="cmd-sub-note">' + ic('sparkles') + ' Nenhum lead quente parado aguardando resposta dos vendedores ativos.</div>'}
            </div>
            <div class="cmd-card-foot">
                <span>${visiveis.length > top3.length ? `e mais ${fmt(visiveis.length - top3.length)} vendedor(es)` : cg.quentesTotal ? 'Clique num nome para ver os clientes' : 'Fila em dia'}</span>
                <button type="button" class="btn-link cmd-foot-cta" id="cmdBtnSellersVerFila">Abrir Fila do Dia →</button>
            </div>
        `;
    }

    // Bind de ações do Command Deck de Atendimento
    const deck = document.getElementById('sellersCommandDeck');
    if (deck && !deck._bound) {
        deck._bound = true;
        deck.addEventListener('click', e => {
            const btnDrill = e.target.closest('[data-sellers-drill]');
            if (btnDrill) {
                const v = btnDrill.dataset.sellersDrill;
                return drillTo(`atendimentos de ${shortName(v)}`, c => c.vendedor_principal === v);
            }
            if (e.target.closest('[data-sellers-lentos]')) {
                return drillTo('esperaram mais de 1 hora útil pela 1ª resposta', c => naEquipe(c.primeiro_responsavel) && c.tempo_1a_resposta_util != null && c.tempo_1a_resposta_util > 60);
            }
            const btnProp = e.target.closest('[data-sellers-filter-prop]');
            if (btnProp) {
                return drillTo('conversas que chegaram a proposta', c => naEquipe(c.vendedor_principal) && c._proposta);
            }
            const btnAband = e.target.closest('[data-sellers-filter-aband]');
            if (btnAband) {
                return drillTo('conversas em que o vendedor não deu seguimento', c => naEquipe(c.vendedor_principal) && c.gargalo_cod === 'VEND_NAO_SEGUIU');
            }
            const btnDesafogar = e.target.closest('[data-sellers-desafogar]');
            if (btnDesafogar) {
                const v = btnDesafogar.dataset.sellersDesafogar;
                if (gerenteNoPainel()) return abrirDrawerDesafogarVendedor(v, VENDEDORES);
                return drillTo(`leads quentes aguardando ${shortName(v)}`, c => c.vendedor_principal === v && c.prioridade === 'alta' && c.ultimo_autor === 'lead');
            }
            if (e.target.closest('#cmdBtnSellersMetas')) {
                mostrarVistaTime('metas', { rolar: true });
            }
            if (e.target.closest('[data-sellers-avaliacao]')) {
                mostrarVistaTime('avaliacao', { rolar: true });
            }
            if (e.target.closest('#cmdBtnSellersVerFila')) {
                showTab('opportunities');
            }
        });
    }
}

// Frase acima das abas do cartão do time: quantas conversas o time atendeu no período, pela data da mensagem, separando
// cliente novo de quem já tinha conversado antes, e até quando vai o WhatsApp (a exportação do ChatGuru é feita à mão)
function renderAtividadeTime(ativ) {
    const el = document.getElementById('atividadeTime');
    if (!el) return;
    if (!ativ.temDados) {
        el.textContent = 'O que cada vendedor fez no período (pela data da mensagem) aparece depois da próxima atualização dos dados.';
        return;
    }
    const t = ativ.time;
    const hoje = hojeISO();
    const quando = !G.de && !G.ate ? 'em toda a base'
        : G.de && G.de === G.ate ? (G.de === hoje ? 'hoje' : `em ${formatDia(G.de)}`)
        : `de ${G.de ? formatDia(G.de) : 'início da base'} a ${G.ate ? formatDia(G.ate) : 'hoje'}`;
    const plural = (n, um, varios) => `${fmt(n)} ${n === 1 ? um : varios}`;
    const detalhes = [
        G.de && t.conversas ? `${plural(t.novas, 'de cliente novo', 'de clientes novos')} e ${fmt(t.antigas)} de quem já tinha conversado antes` : '',
        t.soModelo ? `${fmt(t.soModelo)} só com mensagem de modelo` : '',
    ].filter(Boolean);
    let aviso = '';
    const cg = D.meta.chatguru_ate || '';
    if (G.de && cg && D.meta.chatguru_csv !== false && (G.ate || hoje) >= cg.slice(0, 10)) {
        aviso = (G.ate || hoje) > cg.slice(0, 10)
            ? `O WhatsApp entra até a última exportação do ChatGuru (${formatDia(cg)} ${cg.slice(11, 16)}): exporte de novo para ver o resto.`
            : `WhatsApp exportado do ChatGuru até ${cg.slice(11, 16)} desse dia.`;
    }
    // Pedido do dono (2026-11-09): menos texto à vista. Fica a linha com os números; o resto, em "Saiba mais"
    const mais = [detalhes.length ? `${detalhes.join('; ')}.` : '', 'Conta pela data da mensagem, como o relatório do ChatGuru.', aviso].filter(Boolean).join(' ');
    el.innerHTML = `<strong>${plural(t.conversas, 'conversa', 'conversas')} com mensagem do time</strong> ${quando} · `
        + `${plural(t.mensagens, 'mensagem enviada', 'mensagens enviadas')}`
        + ` <button type="button" class="btn-link" id="atividadeVerPlacar">Ver por vendedor →</button>`
        + `<details class="saiba-mais"><summary>Saiba mais</summary><p>${esc(mais)}</p></details>`;
    document.getElementById('atividadeVerPlacar').onclick = () => mostrarVistaTime('placar');
}

// ══ Relatório do dia (gerente; pedido do dono, 2026-11-09) ═══════════════════════════════════════════════════════
// Subpágina da Visão Geral (Visão › Relatório do dia), só para o gerente (gerVisibilidade, gerente.js). Uma linha por
// vendedor com o que fez no dia escolhido (relatorioDoDia, operacao.js), em ordem alfabética e sem cor de ranking
// (spec 018). Não segue o período do topo: tem o próprio dia, com ‹ › pelos dias com atendimento. Clicar na pessoa
// lista as conversas dela no dia; embaixo, as conversas do dia para o gerente revisar. Só se desenha aberta: abrir a
// vista (mostrarVisao) e redesenhar a Visão Geral (renderOverview) chamam esta função
let relDiaEscolhido = null;

function relDiaConta(v) { return naEquipe(v); }

function renderRelatorioDia() {
    ligarRelatorioDia();
    const vista = document.getElementById('visaoDia');
    if (!vista || vista.hidden || !gerenteNoPainel()) return;
    const todas = baseRows('', '', { semVendedor: true });
    const dias = diasComAtividade(todas, relDiaConta);
    const campo = document.getElementById('relDia');
    if (!relDiaEscolhido || (!dias.includes(relDiaEscolhido) && relDiaEscolhido > (dias[0] || ''))) relDiaEscolhido = dias[0] || hojeISO();
    campo.value = relDiaEscolhido;
    if (dias.length) { campo.min = dias[dias.length - 1]; campo.max = dias[0]; }
    document.getElementById('relDiaAnterior').disabled = !dias.some(d => d < relDiaEscolhido);
    document.getElementById('relDiaSeguinte').disabled = !dias.some(d => d > relDiaEscolhido);

    const b = typeof avalBloco === 'function' ? avalBloco() : null;
    const eventos = b ? Object.values(b.vendedores || {}).flatMap(e => e.eventos || []) : [];
    const rel = relatorioDoDia(todas, relDiaEscolhido, { conta: relDiaConta, naEquipe, eventos });
    const t = rel.time;
    const comEventos = eventos.some(e => String(e.quando || '').slice(0, 10) === relDiaEscolhido);
    const resumo = document.getElementById('relDiaResumo');
    resumo.innerHTML = t.conversas
        ? `<strong>${esc(formatDia(relDiaEscolhido))}</strong>: time de ${esc(t.inicio || '—')} a ${esc(t.fim || '—')} · ${fmt(t.conversas)} ${t.conversas === 1 ? 'conversa' : 'conversas'} · ${fmt(t.mensagens)} mensagens · ${fmt(t.novos)} ${t.novos === 1 ? 'lead novo' : 'leads novos'}`
          + (t.primeira.taxa != null ? ` · ${pctN(t.primeira.taxa)} respondidos em até ${RESPOSTA_RAPIDA_MIN} min úteis` : '')
          + `<details class="saiba-mais"><summary>Saiba mais</summary><p>Conta pela data da mensagem: entra o cliente antigo atendido no dia. Início e fim:
              a 1ª e a última mensagem que a pessoa mandou. 1ª resposta: dos leads que chegaram no dia, para quem respondeu primeiro, em minutos úteis.
              Checklist: das conversas em que a pessoa mandou mensagem no dia. ${comEventos ? 'Resposta no prazo, retomada, esquecidos e sem resposta vêm da avaliação, pelo dia do caso.'
              : 'Resposta no prazo, retomada, esquecidos e sem resposta vêm da avaliação, que guarda os casos das 2 últimas semanas: neste dia não há.'}
              ${relDiaEscolhido === hojeISO() ? ' Hoje o dia ainda não fechou: o fim é a última mensagem até a exportação do ChatGuru.' : ''}</p></details>`
        : `Nenhuma mensagem do time em ${esc(formatDia(relDiaEscolhido))}.`;

    const par = p => (p && p[1] ? `${pctN(p[0] / p[1])} <small class="amostra">(${fmt(Math.round(p[1] * 10) / 10)})</small>` : '—');
    const passos = ck => (ck && ck.aplicaveis ? `${pctN(ck.feitos / ck.aplicaveis)} <small class="amostra">(${fmt(ck.feitos)} de ${fmt(ck.aplicaveis)})</small>` : '—');
    const taxa = p => (p && p[1] ? p[0] / p[1] : null);
    const linhas = [...rel.pessoas].map(([v, r]) => ({ vendedor: v, ...r, rapido: r.primeira.taxa, respostaPrazo: taxa(r.resposta),
        retomadaDia: taxa(r.retomada), taxaPassos: r.checklist.aplicaveis ? r.checklist.feitos / r.checklist.aplicaveis : null }));
    renderDataTable('tblRelDia', [
        { key: 'vendedor', label: 'Vendedor', html: r => `<strong>${esc(shortName(r.vendedor))}</strong>` },
        { key: 'inicio', label: 'Início–fim', html: r => (r.inicio ? `${esc(r.inicio)}–${esc(r.fim)}` : '—'), title: 'A 1ª e a última mensagem que a pessoa mandou no dia' },
        { key: 'conversas', label: 'Conversas', num: true, html: r => fmt(r.conversas) + (r.soModelo ? `<div class="cell-sub">${fmt(r.soModelo)} só modelo</div>` : ''), title: 'Conversas em que a pessoa mandou mensagem no dia (com cliente antigo)' },
        { key: 'mensagens', label: 'Mensagens', num: true, fmt: fmt },
        { key: 'novos', label: 'Leads novos', num: true, fmt: fmt, title: 'Leads que chegaram no dia e que a pessoa respondeu primeiro' },
        { key: 'rapido', label: `Até ${RESPOSTA_RAPIDA_MIN} min úteis`, num: true, html: r => (r.primeira.taxa == null ? '—' : `${pctN(r.primeira.taxa)} <small class="amostra">(${fmt(r.primeira.respondidas)})</small>`), title: '1ªs respostas dos leads novos do dia em até 15 minutos úteis' },
        { key: 'taxaPassos', label: 'Checklist', num: true, html: r => passos(r.checklist), title: 'Passos do checklist que a pessoa fez nas conversas em que mandou mensagem no dia ÷ os que se aplicavam' },
        { key: 'respostaPrazo', label: 'Resposta no prazo', num: true, html: r => par(r.resposta), title: 'Da avaliação: leads respondidos no prazo ÷ casos da pessoa no dia (falta dividida conta a fração)' },
        { key: 'retomadaDia', label: 'Retomada', num: true, html: r => par(r.retomada), title: 'Da avaliação: clientes que pararam de responder no dia e foram chamados de novo ÷ casos da pessoa' },
        { key: 'esquecidos', label: 'Esquecidos', num: true, fmt: v => fmt(Math.round(v * 10) / 10), title: 'Da avaliação: cliente de prioridade média ou alta esperando mais de 4 h úteis' },
        { key: 'abandonados', label: 'Sem resposta', num: true, fmt: v => fmt(Math.round(v * 10) / 10), title: 'Da avaliação: cliente que ficou mais de 1 dia útil sem resposta com conteúdo' },
        { key: 'vendas', label: 'Vendas', num: true, html: r => fmt(r.vendas) + (r.assistencias ? ` <small>+${fmt(r.assistencias)} assist.</small>` : '') },
    ], linhas, {
        sort: 'vendedor', dir: 'asc',
        onRow: r => drillTo(`conversas de ${shortName(r.vendedor)} em ${formatDia(relDiaEscolhido)}`, c => (c.atividade_time || []).some(([d, a]) => d === relDiaEscolhido && a === r.vendedor)),
        footer: { vendedor: 'Time', ...t, taxaPassos: null, _time: true },
        vazio: { texto: 'Ninguém do time mandou mensagem neste dia.' },
    });

    // Para revisar: conversas do dia em que a IA viu o vendedor sem seguimento ou que ficaram com 3 ou mais passos
    // por fazer (até 5 por pessoa; o resto pela lista da pessoa)
    const revisar = linhas.map(r => {
        const casos = r.conversasDia.filter(c => {
            const itens = (c.roteiro_por_vendedor || {})[r.vendedor];
            const faltas = itens ? Object.values(itens).filter(x => x === 'nao').length : 0;
            return c.gargalo_cod === 'VEND_NAO_SEGUIU' || faltas >= 3;
        });
        return [r.vendedor, casos];
    }).filter(([, casos]) => casos.length).sort(([x], [y]) => x.localeCompare(y, 'pt-BR'));
    document.getElementById('relDiaRevisar').innerHTML = revisar.length ? `<h4 class="time-vista-titulo">Para revisar</h4>
        <details class="saiba-mais"><summary>Saiba mais</summary><p>Conversas do dia em que a IA viu falta de seguimento ou que ficaram com 3 ou mais passos do checklist por fazer.</p></details>
        <ul class="rel-dia-lista">${revisar.map(([v, casos]) => `<li><strong>${esc(shortName(v))}</strong>
            <span class="rel-dia-casos">${casos.slice(0, 5).map(c => `<button type="button" class="btn-tool" data-ficha="${esc(c.id)}">${esc(primeiroNome(c) || c.nome || 'cliente')}${c.gargalo_cod === 'VEND_NAO_SEGUIU' ? ' · sem seguimento' : ''}</button>`).join('')}
            ${casos.length > 5 ? `<small>e mais ${fmt(casos.length - 5)}</small>` : ''}</span></li>`).join('')}</ul>` : '';
}

function ligarRelatorioDia() {
    const campo = document.getElementById('relDia');
    if (!campo || campo._ligado) return;
    campo._ligado = true;
    const andar = passo => {
        const dias = diasComAtividade(baseRows('', '', { semVendedor: true }), relDiaConta);
        const alvo = passo < 0 ? dias.find(d => d < relDiaEscolhido) : [...dias].reverse().find(d => d > relDiaEscolhido);
        if (alvo) { relDiaEscolhido = alvo; renderRelatorioDia(); }
    };
    campo.addEventListener('change', () => { if (campo.value) { relDiaEscolhido = campo.value; renderRelatorioDia(); } });
    document.getElementById('relDiaAnterior').addEventListener('click', () => andar(-1));
    document.getElementById('relDiaSeguinte').addEventListener('click', () => andar(1));
}

// "08:05–18:40" com a nota de baixo: "até agora" (hoje, a exportação ainda vai trazer mais) ou "mediana de N dias"
function expedienteHTML(e) {
    if (!e) return '—';
    const hoje = !e.mediana && e.porDia && e.porDia.has(hojeISO());
    const nota = e.mediana ? `mediana de ${fmt(e.dias)} dias` : hoje ? 'até agora' : '';
    return `<span class="expediente">${esc(e.inicio)}–${esc(e.fim)}</span>${nota ? `<div class="cell-sub">${nota}</div>` : ''}`;
}

// O checklist em colunas do placar: taxa (para ordenar) e quantos passos se aplicavam
function passosDe(ck) {
    return { checklist: ck, passos: ck.aplicaveis ? ck.feitos / ck.aplicaveis : null, passosAplicaveis: ck.aplicaveis };
}

function renderSellers(R) {
    if (typeof renderDesafio === 'function') renderDesafio();   // vista Desafio (gamificacao.js)
    if (typeof renderGestao === 'function') renderGestao();     // vista Gestão do gerente (gerente.js)
    if (MOSTRAR_METAS && !editandoMetas) renderMetas();
    if (typeof renderAvaliacao === 'function') renderAvaliacao();   // Avaliação do atendimento (gamificacao.js)
    renderGerenciarVendedores();
    // Checklist por pessoa (spec 018, R5): o roteiro_por_vendedor de cada conversa; data.js antigo, o da conversa toda
    const porVendedor = !!D.avaliacao;
    // Quem saiu da loja fica de fora (a menos que a pessoa peça para ver): placar, boas práticas, roteiro e gráficos
    const vendedores = [...new Set(R.flatMap(c => [c.vendedor_principal, c.primeiro_responsavel]).filter(naEquipe))].sort();
    // "Quentes esperando" é a pendência de hoje: conta como a fila, sem o período
    const quentes = quentesAguardando();
    // O que cada um fez no período pela data da MENSAGEM, com o cliente antigo junto (atividadeNoPeriodo, operacao.js):
    // é o número justo para olhar um dia. O vendedor do filtro do topo vale pelo autor; numa carteira, só o próprio
    const contaAutor = v => naEquipe(v) && (!G.vendedor || v === G.vendedor) && (!escopoCarteira || !vendedorAtual || v === vendedorAtual);
    const ativ = atividadeNoPeriodo(baseRows('', '', { semVendedor: true }), G.de, G.ate, { conta: contaAutor });
    // Começo e fim do atendimento no dia (1ª e última mensagem de cada um; em vários dias, a mediana)
    const expediente = expedienteNoPeriodo(baseRows('', '', { semVendedor: true }), G.de, G.ate, { conta: contaAutor });
    renderAtividadeTime(ativ);
    const doDia = (a, campo) => (ativ.temDados ? (a ? a[campo] : 0) : null);
    // No placar entra também quem só atendeu cliente antigo no período (sem lead novo)
    const noPlacar = [...new Set([...vendedores, ...ativ.porVendedor.keys()])].sort();
    // Vendas do período pela data da venda (spec 019 A), não pelo dia do 1º contato do lead
    const vendasDoPeriodo = vendasPelaData(baseRows('', '', { semVendedor: true }), G.de, G.ate, dataDaVenda);
    const linhas = noPlacar.map(v => ({
        vendedor: v,
        desligado: desligado(v),
        ...statsVendedor(R.filter(c => c.vendedor_principal === v), R.filter(c => c.primeiro_responsavel === v)),
        // O checklist do colega fica em branco para quem não é gerente: a coluna não vira ranking
        ...passosDe(checklistConversas(verChecklistDe(v) ? R : [], v, { porVendedor })),
        quentes: quentes.filter(c => c.vendedor_principal === v).length,
        vendas: vendasDoPeriodo.filter(c => c.vendedor_principal === v).length,
        atendidas: doDia(ativ.porVendedor.get(v), 'conversas'),
        soModelo: doDia(ativ.porVendedor.get(v), 'soModelo'),
        mensagens: doDia(ativ.porVendedor.get(v), 'mensagens'),
        expediente: expediente.porVendedor.get(v) || null,
        inicio: (expediente.porVendedor.get(v) || {}).inicio || null,
    }));
    const time = {
        ...statsVendedor(R.filter(c => naEquipe(c.vendedor_principal))),
        ...passosDe(checklistConversas(R.filter(c => naEquipe(c.vendedor_principal)))),
        quentes: quentes.filter(c => naEquipe(c.vendedor_principal)).length,
        vendas: vendasDoPeriodo.filter(c => naEquipe(c.vendedor_principal) && (!G.vendedor || c.vendedor_principal === G.vendedor)).length,
        atendidas: doDia(ativ.time, 'conversas'),
        soModelo: doDia(ativ.time, 'soModelo'),
        mensagens: doDia(ativ.time, 'mensagens'),
        expediente: expediente.time,
    };

    // Numa carteira, o cartão do checklist mostra os passos da própria pessoa (cada um pelos seus atos)
    const checklistDoCartao = escopoCarteira && vendedorAtual && porVendedor ? checklistConversas(R, vendedorAtual) : time.checklist;
    const resumoExec = resumoAtendimentoTime(linhas, time, checklistDoCartao);
    renderSellersCommandDeck(resumoExec, R, vendedores);

    renderDataTable('tblVendedores', [
        { key: 'vendedor', label: 'Vendedor', html: r => `<strong>${esc(shortName(r.vendedor))}</strong>` + (desligado(r.vendedor) ? ' <span class="tag-mini tag-parada">desligado</span>' : '') },
        { key: 'atendidas', label: 'Conversas', num: true, html: r => fmt(r.atendidas) + (r.soModelo ? `<div class="cell-sub">${fmt(r.soModelo)} só modelo</div>` : ''),
          title: 'Conversas em que o vendedor mandou mensagem no período, pela data da mensagem: entra o cliente que já tinha conversado antes. "Só modelo": conversas em que ele só mandou mensagem de modelo (retomada). No Time, cada conversa conta uma vez.' },
        { key: 'mensagens', label: 'Mensagens', num: true, fmt: fmt, title: 'Mensagens que o vendedor mandou no período, contadas como no relatório do ChatGuru (Mensagens enviadas por usuário): inclui mensagem de modelo, sem as que falharam.' },
        { key: 'inicio', label: 'Início–fim', num: true, html: r => expedienteHTML(r.expediente),
          title: 'Hora da 1ª e da última mensagem que a pessoa mandou no dia (mensagem de modelo conta). Num período de vários dias, a mediana dos começos e a dos fins. No Time, quem começou primeiro e quem parou por último. Hoje, o fim é a última mensagem até a exportação do ChatGuru.' },
        { key: 'leads', label: 'Leads novos', num: true, fmt: fmt, title: 'Leads com 1º contato no período, na carteira do vendedor (responsável definido pelo gerente ou último atendimento humano entregue). As colunas à direita falam desses leads.' },
        { key: 't1r', label: '1ª resp. (corrido)', num: true, fmt: v => v == null ? '—' : formatMinutes(v), title: 'Tempo corrido entre a 1ª mensagem do cliente e a 1ª resposta humana do vendedor (mensagens automáticas e com erro não contam)' },
        { key: 'rapido', label: 'Até 15 min úteis', num: true, html: r => pctComBarra(r.rapido, r.respondidas, 'success'), title: '% das 1ªs respostas desse vendedor dadas em até 15 minutos de horário útil (entre parênteses, quantas 1ªs respostas). Cliente sem resposta não entra nesta conta. Vale qualquer 1ª mensagem, até o “oi”; o “No prazo” da Avaliação e do jogo é outra conta, só com resposta com conteúdo.' },
        { key: 't1rUtil', label: '1ª resp. (útil)', num: true, fmt: v => v == null ? '—' : formatMinutes(v), title: 'Mediana contando só o tempo dentro do horário comercial: lead das 22h respondido às 8h05 conta 5 min. É a comparação justa entre vendedores.' },
        { key: 'naoSeguiu', label: 'Sem seguimento', num: true, html: r => pctComBarra(r.naoSeguiu, r.leads, 'neutral'), title: '% dos leads em que a IA apontou que o vendedor abandonou a conversa' },
        { key: 'proposta', label: 'Chegou a proposta', num: true, html: r => pctComBarra(r.proposta, r.leads, 'primary'), title: '% dos leads que receberam valor/condição ou foram além (entre parênteses, quantos leads)' },
        { key: 'vendas', label: 'Vendas', num: true, fmt: fmt, title: 'Vendas confirmadas no período, pela data da venda (a conversa pode ter começado antes)' },
        { key: 'passos', label: 'Atendimento', num: true, html: r => pctComBarra(r.passos, r.passosAplicaveis, 'info'), title: 'Passos do checklist que o vendedor fez ÷ os que se aplicavam nas conversas que ele atendeu (entre parênteses, quantos passos). Cada passo conta para quem fez; o que faltou só pesa para quem atendeu de verdade.' + (gerenteDoChecklist() ? '' : ' Você vê o seu e o do time; o de cada colega, só o gerente.') },
        { key: 'quentes', label: 'Quentes', num: true, html: r => {
            const num = fmt(r.quentes);
            const desafogar = (r.quentes > 0 && gerenteNoPainel() && !r._time)   // na linha do Time não há a quem desafogar
                ? ` <button type="button" class="btn-link" data-desafogar="${esc(r.vendedor)}" title="Reatribuir leads quentes parados para outro vendedor">${ic('zap')} Desafogar</button>`
                : '';
            return `${num}${desafogar}`;
        }, title: 'Prioridade alta com o cliente aguardando resposta há até 30 dias, fora os já retomados (independe do período escolhido)' },
    ], linhas.filter(r => verLinhaDe(r.vendedor)), {
        sort: 'vendedor', dir: 'asc',
        onRow: r => drillTo(`atendimentos de ${shortName(r.vendedor)}`, c => c.vendedor_principal === r.vendedor),
        footer: { vendedor: mostrarInativos ? 'Time (com desligados)' : 'Time', ...time, _time: true },
    });

    const tblVend = document.getElementById('tblVendedores');
    if (tblVend && !tblVend._desafogarBound) {
        tblVend._desafogarBound = true;
        tblVend.addEventListener('click', e => {
            const btn = e.target.closest('[data-desafogar]');
            if (!btn) return;
            e.stopPropagation();
            abrirDrawerDesafogarVendedor(btn.dataset.desafogar, vendedores);
        });
    }

    renderPraticas(R, vendedores);
    renderRoteiro(R, vendedores);
    renderObjecoes(R);

    const noGraficoT1R = vendedores.filter(verLinhaDe);
    mkChart('chartT1RBuckets', {
        type: 'bar',
        data: {
            labels: noGraficoT1R.map(shortName),
            datasets: T1R_FAIXAS.map(f => ({
                label: f.label,
                data: noGraficoT1R.map(v => {
                    const rows = R.filter(c => c.primeiro_responsavel === v);
                    return Math.round(rows.filter(c => f.test(c.tempo_1a_resposta_util)).length / (rows.length || 1) * 1000) / 10;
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

    // Passos do checklist de cada um (spec 018): a nota da IA saiu da tela; ordem alfabética, uma cor só. Quem não é
    // gerente vê o próprio e o do time
    const noGrafico = vendedores.filter(verChecklistDe).map(v => [shortName(v), checklistConversas(R, v, { porVendedor })]);
    if (!gerenteDoChecklist()) noGrafico.push(['Time', time.checklist]);
    const passosPorVendedor = noGrafico.map(([, p]) => p);
    mkChart('chartQualidade', {
        type: 'bar',
        data: {
            labels: noGrafico.map(([nome]) => nome),
            datasets: [{
                label: 'Passos feitos (%)', backgroundColor: '#0a84ff', borderRadius: 3,
                data: passosPorVendedor.map(p => (p.aplicaveis ? Math.round(p.feitos / p.aplicaveis * 100) : null)),
            }],
        },
        options: {
            responsive: true, indexAxis: 'y', plugins: { legend: { display: false },
                tooltip: { callbacks: { label: ctx => { const p = passosPorVendedor[ctx.dataIndex]; return `${ctx.raw ?? '—'}% (${p.feitos} de ${p.aplicaveis} passos)`; } } } },
            scales: { x: { beginAtZero: true, max: 100, ticks: { callback: v => v + '%' } } },
        },
    });

    renderVendedoresAtencao(R);
}

// Pontos de atenção: onde a IA viu falta de condução ou de seguimento em leads que valiam a pena (a nota de
// proatividade só escolhe a conversa: não aparece na tela, spec 018)
const ATENCAO_POR_PAGINA = 9;
let atencaoPagina = 1;
function renderVendedoresAtencao(R) {
    const atencaoAll = R.filter(c => naEquipe(c.vendedor_principal) && c.msgs_vendedor > 0 && c.comentario_atendimento
            && (c.gargalo_cod === 'VEND_NAO_SEGUIU' || c.score_proatividade <= 3)
            && (c.prioridade === 'alta' || c.prioridade === 'media'))
        .sort((a, b) => (PRIORITY_WEIGHT[a.prioridade] - PRIORITY_WEIGHT[b.prioridade]) || (b.ultima_msg_iso || '').localeCompare(a.ultima_msg_iso || ''));
    const badgeAtencao = document.getElementById('attentionCountBadge');
    if (badgeAtencao) {
        badgeAtencao.textContent = `${fmt(atencaoAll.length)} caso${atencaoAll.length === 1 ? '' : 's'}`;
        badgeAtencao.className = `badge ${atencaoAll.length > 0 ? 'badge-warning' : 'badge-success'}`;
    }
    // Paginado como as respostas de Objeções, ao lado: a lista não estica o card
    const paginasAtencao = Math.max(1, Math.ceil(atencaoAll.length / ATENCAO_POR_PAGINA));
    atencaoPagina = Math.min(atencaoPagina, paginasAtencao);
    const atencao = atencaoAll.slice((atencaoPagina - 1) * ATENCAO_POR_PAGINA, atencaoPagina * ATENCAO_POR_PAGINA);
    renderPager('atencaoPager', atencaoPagina, paginasAtencao, p => { atencaoPagina = p; renderVendedoresAtencao(R); });
    const box = document.getElementById('attentionList');
    box.innerHTML = atencao.length ? atencao.map(c => {
        const motoTxt = [c.marca !== 'N/I' ? c.marca : '', c.modelo !== 'N/I' ? c.modelo : ''].join(' ').trim() || 'moto não identificada';
        return `
        <button type="button" class="attention-item" data-ficha="${esc(c.id)}"
            data-tip-title="${esc(c.nome)}"
            data-tip-hero="Atendido por ${esc(shortName(c.vendedor_principal))}"
            data-tip-badge="${esc(PRIORITY_LABELS[c.prioridade] || c.prioridade)}"
            data-tip-rows="Interesse: ${esc(motoTxt)} | Gargalo: ${esc(BOTTLENECK_LABELS[c.gargalo_cod] || c.gargalo_cod)}"
            data-tip-foot="Clique para abrir a ficha completa e ouvir/ler a conversa">
            <div class="attention-head">
                <strong>${esc(shortName(c.vendedor_principal))}</strong>
                <span class="badge badge-prio-${c.prioridade}">${PRIORITY_LABELS[c.prioridade]}</span>
                <span class="cell-sub">${esc(formatDate(c.ultima_msg_iso))}</span>
            </div>
            <div class="attention-lead">${esc(c.nome)} — ${esc(motoTxt)}</div>
            <div class="attention-text">${esc(c.comentario_atendimento)}</div>
        </button>`;
    }).join('') : vazioHTML('Nenhum ponto de atenção no filtro atual.');
}


// Percentual com o tamanho da amostra: "72% (18)" — evita tirar conclusão de 3 conversas
function pctComN(v, n) {
    return v == null ? '—' : `${pctN(v)} <small class="amostra">(${fmt(n)})</small>`;
}

function pctComBarra(v, n, tone = 'primary') {
    if (v == null) return '—';
    const w = Math.max(0, Math.min(100, Math.round(v * 100)));
    return `<div class="cell-bar-wrap"><span>${pctN(v)} <small class="amostra">(${fmt(n)})</small></span>`
        + `<span class="cell-micro-bar"><i class="fill-tone-${tone}" style="width:${w}%"></i></span></div>`; // estilo inline dinâmico: largura calculada em tempo real
}

// Checklist do atendimento por vendedor (spec 018, R5): cada passo conta para quem fez (roteiro_por_vendedor); o que
// faltou só pesa para quem atendeu de verdade. O time soma o checklist da conversa inteira. Sem cor por pessoa
function renderRoteiro(R, vendedores) {
    const porVendedor = !!D.avaliacao;
    const stats = ck => {
        const out = { n: ck.conversas, passos: ck.aplicaveis ? ck.feitos / ck.aplicaveis : null, passos_n: ck.aplicaveis };
        ROTEIRO.forEach(([k]) => {
            const [sim, aplic] = ck.itens[k];
            out[k] = aplic ? sim / aplic : null;
            out[k + '_n'] = aplic;
        });
        return out;
    };
    const time = stats(checklistConversas(R.filter(c => naEquipe(c.vendedor_principal))));
    // Uma linha por pessoa só para o gerente; o vendedor vê a própria e a do time
    const linhas = vendedores.filter(verChecklistDe).map(v => ({ vendedor: v, ...stats(checklistConversas(R, v, { porVendedor })) })).filter(l => l.n);
    document.getElementById('roteiroInfo').textContent = time.n
        ? `${fmt(time.n)} de ${fmt(R.length)} conversas com checklist no filtro. Cada passo conta para quem fez; o que faltou só pesa para quem atendeu de verdade. Clique no vendedor para listar.`
        : 'Aparece quando a IA marcar o checklist das conversas (versão nova).';
    const participou = (c, v) => (porVendedor ? !!(c.roteiro_por_vendedor || {})[v] : c.vendedor_principal === v && !!c.roteiro);
    renderDataTable('tblRoteiro', [
        { key: 'vendedor', label: 'Vendedor', fmt: shortName },
        { key: 'n', label: 'Conversas', num: true, fmt: fmt },
        { key: 'passos', label: 'Passos feitos', num: true, html: r => pctComBarra(r.passos, r.passos_n, 'primary'),
          title: 'Passos feitos ÷ passos que se aplicavam (entre parênteses, quantos passos)' },
        ...ROTEIRO.map(([k, label]) => ({ key: k, label, num: true, html: r => pctComBarra(r[k], r[k + '_n'], 'info') })),
    ], linhas, {
        sort: 'n',
        onRow: r => drillTo(`conversas de ${shortName(r.vendedor)} com checklist`, c => participou(c, r.vendedor)),
        footer: time.n ? { vendedor: 'Time', ...time } : null,
    });
}

// Objeções mais comuns, quanto a loja contorna e as respostas dos vendedores que fizeram o cliente seguir
function renderObjecoes(R) {
    const com = R.filter(c => c.objecao);
    const grupos = contar(com, c => c.objecao);
    const sel = document.getElementById('objecaoSel');
    const atual = sel.value;
    sel.innerHTML = grupos.map(([k, n]) => `<option value="${esc(k)}">${esc(OBJECAO_LABELS[k] || k)} (${n})</option>`).join('');
    if (grupos.some(([k]) => k === atual)) sel.value = atual;
    const linhas = grupos.map(([k, n]) => {
        const rows = com.filter(c => c.objecao === k);
        const ok = rows.filter(c => c.objecao_ok).length;
        return { k, objecao: OBJECAO_LABELS[k] || k, vezes: n, ok, taxa: ok / n,
                 argumentos: rows.filter(c => c.objecao_ok && c.resposta_objecao).length };
    });
    document.getElementById('objecoesInfo').textContent = com.length
        ? '"Contornada" = o cliente avançou após a resposta. Clique numa objeção para ver abaixo os argumentos reais que mais converteram.'
        : 'Aparece quando a IA reclassificar as conversas com a versão nova (v3).';
    renderDataTable('tblObjecoes', [
        { key: 'objecao', label: 'Objeção do cliente' },
        { key: 'vezes', label: 'Casos', num: true, fmt: fmt },
        { key: 'taxa', label: 'Contornadas', num: true, html: r => pctComBarra(r.taxa, r.vezes, 'success') },
        { key: 'argumentos', label: 'Argumentos para copiar', num: true, fmt: fmt, title: 'Respostas dos vendedores que fizeram o cliente seguir: aparecem abaixo, prontas para copiar' },
    ], linhas, { sort: 'vezes', onRow: r => { sel.value = r.k; renderRespostas(com); } });
    renderRespostas(com);
}

const RESPOSTAS_POR_PAGINA = 4;
let respostasPagina = 1, respostasObjecao = '';
function renderRespostas(com) {
    const k = document.getElementById('objecaoSel').value;
    if (k !== respostasObjecao) { respostasObjecao = k; respostasPagina = 1; }
    const todos = com.filter(c => c.objecao === k && c.resposta_objecao)
        .sort((a, b) => (b.objecao_ok - a.objecao_ok) || (STAGE_IDX[b.funil] - STAGE_IDX[a.funil]));
    const paginas = Math.max(1, Math.ceil(todos.length / RESPOSTAS_POR_PAGINA));
    respostasPagina = Math.min(respostasPagina, paginas);
    const exemplos = todos.slice((respostasPagina - 1) * RESPOSTAS_POR_PAGINA, respostasPagina * RESPOSTAS_POR_PAGINA);
    renderPager('respostasPager', respostasPagina, paginas, p => { respostasPagina = p; renderRespostas(com); });
    document.getElementById('respostasLista').innerHTML = exemplos.map(c => `
        <button type="button" class="resposta-item ${c.objecao_ok ? 'ok' : ''}" data-ficha="${esc(c.id)}">
            <span class="resposta-texto">“${esc(c.resposta_objecao)}”</span>
            <span class="resposta-meta">${esc(shortName(c.vendedor_principal))} • ${esc(c.nome)} • chegou a ${esc(FUNNEL_LABELS[c.funil] || c.funil)}
                • ${c.objecao_ok ? 'cliente seguiu' : 'cliente parou'}</span>
        </button>`).join('');
}

// Hábitos que andam junto com as conversas que avançam (medido nos dados da loja).
// É correlação: clientes mais engajados também recebem mais mídia; mas a diferença é grande e consistente.
const eComprador = c => c.tipo_negocio === 'compra' || c.tipo_negocio === 'troca';
const pagtoDefinido = c => c.forma_pagto && c.forma_pagto !== 'Não identificada';
const sumiuAposVendedor = c => c.ultimo_autor === 'vendedor' && !c._fechado
    && (c.prioridade === 'alta' || c.prioridade === 'media') && c.ult_msg_vendedor_iso
    && (Date.now() - new Date(c.ult_msg_vendedor_iso)) > 2 * 86400000;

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

    const linhas = vendedores.filter(verLinhaDe).map(v => ({ vendedor: v, ...statsPraticas(R.filter(c => c.vendedor_principal === v)) }));
    const time = statsPraticas(R.filter(c => naEquipe(c.vendedor_principal)));
    renderDataTable('tblPraticas', [
        { key: 'vendedor', label: 'Vendedor', fmt: shortName },
        { key: 'rapido', label: 'Respondeu em até 5 min', num: true, fmt: pctN, title: '% dos leads com 1ª resposta humana em até 5 min de horário útil' },
        { key: 'midia', label: 'Mandou foto/vídeo/áudio', num: true, fmt: pctN, title: '% das conversas atendidas em que o vendedor mandou foto, vídeo ou áudio (não conta mensagem automática)' },
        { key: 'pagto', label: 'Descobriu o pagamento', num: true, fmt: pctN, title: '% dos compradores atendidos em que ficou claro como vão pagar (financiamento, à vista, troca…)' },
        { key: 'followup', label: 'Fez follow-up quando o cliente sumiu', num: true, fmt: pctN, title: 'Leads alta/média em que o vendedor falou por último há 2+ dias: % em que ele voltou a escrever em outro dia' },
        { key: 'sumiram', label: 'Clientes que sumiram', num: true, fmt: fmt, title: 'Leads alta/média parados há 2+ dias com o vendedor tendo falado por último' },
        { key: 'reatResp', label: 'Retomadas com resposta', num: true, fmt: pctN, title: '% dos templates de retomada (após 20h+ de silêncio) que o cliente respondeu' },
    ], linhas, {
        sort: 'vendedor', dir: 'asc',
        onRow: r => drillTo(`clientes que sumiram — ${shortName(r.vendedor)}`, c => c.vendedor_principal === r.vendedor && sumiuAposVendedor(c) && (c.toques_apos_cliente || 0) < 2),
        footer: { vendedor: 'Time', ...time },
    });
}
