// Tela Leads (aba leads): filtros, tabela, ficha do cliente com a conversa, gaveta de campanha e exportar CSV.
// Parte do painel que saiu do app.js (spec 019, frente H), sem mudar nada: script clássico no mesmo escopo global,
// carregado depois do app.js (ordem no index.html). Usa a base do app.js; as telas são desenhadas depois do DOMContentLoaded.

// ═══════════════════════════════════════════════
// EXPLORAR LEADS
// ═══════════════════════════════════════════════

const LEAD_FILTER_IDS = ['filterFunnel', 'filterBottleneck', 'filterBrand', 'filterUrgency', 'filterSentiment', 'filterStatus', 'filterPriority'];

function initLeads() {
    populateFilter('filterBottleneck', getUnique(D.conversas, 'gargalo_cod').map(v => ({ value: v, label: BOTTLENECK_LABELS[v] || v })));
    populateFilter('filterBrand', getUnique(D.conversas, 'marca').filter(v => v !== 'N/I'));

    LEAD_FILTER_IDS.forEach(id => document.getElementById(id).addEventListener('change', applyFilters));
    // Painel de filtros (abre e fecha pelo botão) e chips dos filtros ativos (clique tira o filtro)
    const botaoFiltros = document.getElementById('btnLeadsFiltros'), painelFiltros = document.getElementById('leadsFiltros');
    botaoFiltros.addEventListener('click', () => {
        painelFiltros.hidden = !painelFiltros.hidden;
        botaoFiltros.setAttribute('aria-expanded', String(!painelFiltros.hidden));
    });
    document.getElementById('leadsChips').addEventListener('click', e => {
        const chip = e.target.closest('[data-limpar-filtro]');
        if (!chip) return;
        document.getElementById(chip.dataset.limparFiltro).value = '';
        applyFilters();
    });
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
            prepararTabelasAcessiveis(document.getElementById('leadsTable'));
            applyFilters();
        });
    });

    document.getElementById('leadsTableBody').addEventListener('click', onLeadActionClick);
    document.getElementById('btnConfigChatguru').addEventListener('click', () => configureChatguru());
    document.getElementById('btnClearFilters').addEventListener('click', clearFilters);
    document.getElementById('leadsTableBody').addEventListener('click', e => { if (e.target.closest('[data-leads-limpar]')) clearFilters(); });
    document.getElementById('btnExportCSV').addEventListener('click', exportCSV);
}

function initModal() {
    document.getElementById('btnCloseModal').addEventListener('click', closeLeadModal);
    document.getElementById('mAnterior').addEventListener('click', e => moverFicha(-1, e.currentTarget));
    document.getElementById('mProximo').addEventListener('click', e => moverFicha(1, e.currentTarget));
    const modalEl = document.getElementById('leadModal');
    modalEl.addEventListener('click', e => { if (e.target === modalEl) closeLeadModal(); });

    document.getElementById('btnFecharDrawerCampanha')?.addEventListener('click', () => window.fecharDrawerCampanha());
    const backdropDrawer = document.getElementById('drawerCampanhaBackdrop');
    if (backdropDrawer) {
        backdropDrawer.addEventListener('click', e => {
            if (e.target === backdropDrawer) window.fecharDrawerCampanha();
        });
    }

    // Teclado: Esc fecha só a janela de cima (gaveta > retomada > ficha > busca > atendimento); Ctrl+K ou / abre a
    // busca; no modo atendimento, atalhos de uma tecla (fora de campos de texto)
    document.addEventListener('keydown', e => {
        if (e.key === 'Escape') {
            if (drawerCampanhaAberta()) return window.fecharDrawerCampanha();
            if (retomadaAberta()) return fecharRetomada();
            if (fichaAberta()) return closeLeadModal();
            if (buscaAberta()) return fecharBusca();
            if (atenderAberto()) return fecharAtender();
            return;
        }
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
            e.preventDefault();
            if (!dialogosAtivos.length || buscaAberta()) abrirBusca();
            return;
        }
        const digitando = e.target.closest && e.target.closest('input, textarea, select, [contenteditable="true"]');
        if ((e.key === 'ArrowLeft' || e.key === 'ArrowRight') && fichaLista && dialogosAtivos.at(-1) === 'leadModal'
            && !digitando && !e.ctrlKey && !e.metaKey && !e.altKey && !e.shiftKey) {
            e.preventDefault();
            return moverFicha(e.key === 'ArrowRight' ? 1 : -1);
        }
        if (digitando || e.ctrlKey || e.metaKey || e.altKey || drawerCampanhaAberta() || retomadaAberta() || fichaAberta() || buscaAberta() || dialogosAtivos.at(-1) === 'systemModal') return;
        if (atenderAberto()) return atTecla(e);
        if (currentTab === 'opportunities' && filaTecla(e)) return;
        if (e.key === '/') { e.preventDefault(); abrirBusca(); }
    });
    document.getElementById('mLinkChatguru').addEventListener('click', onLeadActionClick);
    document.getElementById('mCopyPhone').addEventListener('click', onLeadActionClick);
    document.getElementById('mCopiarMsg').addEventListener('click', e => copiarMensagemSugerida(D.conversas.find(x => x.id === modalLeadId), e.currentTarget, 'ficha'));

    // Ouvinte para scripts de objeção e tudo que abre ficha (data-ficha)
    document.addEventListener('click', e => {
        const btnScript = e.target.closest('[data-usar-script]');
        if (btnScript) return copyText(btnScript.dataset.usarScript, btnScript);
        if (e.target.closest('[data-recarregar]')) return location.reload();
        const alvo = e.target.closest('[data-ficha]');
        if (!alvo) return;
        const acao = e.target.closest('a, button, input, select, label, [data-action]');
        if (acao && acao !== alvo && alvo.contains(acao)) return;   // links e botões da linha fazem a própria ação
        const origem = origemDaFicha(alvo);
        openLeadModal(alvo.dataset.ficha, origem && listaDaOrigem(origem, alvo), origem);
    });
}

function resetLeadFilters() {
    LEAD_FILTER_IDS.forEach(id => { document.getElementById(id).value = ''; });
    document.getElementById('filterSearch').value = '';
}

// Telefone na busca (lista de Leads e Ctrl+K): DDD + 8 últimos dígitos, a regra de vendas_rm.normalizar_telefone.
// O ChatGuru grava o número também no formato antigo do WhatsApp, sem o 9 ('556299991234'), e o vendedor digita o
// número como aparece no celular ('62 99999-1234'): sem isso, a busca dava "nenhum cliente" — 2026-11-08
function digitosTelefone(d) {
    if ((d.length === 12 || d.length === 13) && d.startsWith('55')) d = d.slice(2);
    if (d.length === 11 && d[2] === '9') d = d.slice(0, 2) + d.slice(3);
    else if (d.length === 9 && d[0] === '9') d = d.slice(1);
    return d;
}
// A comparação crua continua valendo (pedaço do número em qualquer formato); a normalizada acha o outro formato
function telefoneCasa(whatsapp, busca) {
    if (busca.length < 4 || !whatsapp) return false;
    return whatsapp.includes(busca) || digitosTelefone(whatsapp).includes(digitosTelefone(busca));
}

function applyFilters() {
    const v = id => document.getElementById(id).value;
    const funnel = v('filterFunnel'), bottleneck = v('filterBottleneck'), brand = v('filterBrand');
    const urgency = v('filterUrgency'), sentiment = v('filterSentiment'), status = v('filterStatus'), priority = v('filterPriority');
    const search = v('filterSearch').toLowerCase().trim();
    const searchDigits = search.replace(/\D/g, '');

    filteredLeads = (drill?.semPeriodo ? baseRows('', '') : baseRows()).filter(c => {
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
            const phoneHit = telefoneCasa(c.whatsapp || '', searchDigits);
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
    renderLeadsChips();
    renderTable();
    renderPagination();
}

// Um chip por filtro ativo ("Funil: Sondagem ×") e a contagem no botão "Filtros"
function renderLeadsChips() {
    const ativos = LEAD_FILTER_IDS.map(id => document.getElementById(id)).filter(el => el && el.value);
    document.getElementById('leadsFiltrosN').textContent = ativos.length ? String(ativos.length) : '';
    document.getElementById('leadsChips').innerHTML = ativos.map(el => {
        const rotulo = document.querySelector(`label[for="${el.id}"]`)?.textContent.trim() || '';
        const valor = el.options[el.selectedIndex]?.textContent.trim() || el.value;
        return `<button type="button" class="leads-chip" data-limpar-filtro="${el.id}" aria-label="Tirar o filtro ${esc(rotulo)}: ${esc(valor)}">`
            + `<span>${esc(rotulo)}: <strong>${esc(valor)}</strong></span>${ic('x')}</button>`;
    }).join('');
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
            ? `<span class="priority-tag" title="${esc(c.proximo_passo || '')}">${ic('flame')} retomar</span>` : '';
        const aguardando = c.ultimo_autor === 'lead'
            ? `<span class="waiting-tag" title="Última mensagem foi do cliente">${ic('hourglass')} aguardando vendedor</span>` : '';
        const anoStr = c.ano && c.ano !== 'N/I' ? ` <span class="cell-sub">(${esc(c.ano)})</span>` : '';

        return `<tr data-ficha="${esc(c.id)}" tabindex="0" title="Abrir ficha do cliente (Enter)">
            <td class="cell-date">
                <div title="Data e hora do primeiro contato do cliente">${esc(formatDate(c.primeira_msg_iso))}</div>
                <div class="cell-sub" title="Última mensagem da conversa (do cliente ou da loja); o contador conta dessa data até hoje">últ. ${esc(formatDate(c.ultima_msg_iso))} · ${esc(timeAgo(c.ultima_msg_iso))}</div>
            </td>
            <td>
                <div><strong>${esc(c.nome)}</strong></div>
                <div class="cell-phone">
                    <span>${esc(c.telefone)}</span>
                    <button type="button" class="btn-icon" data-action="copy" data-id="${esc(c.id)}" title="Copiar telefone" aria-label="Copiar o telefone de ${esc(c.nome)}">${ic('clipboard')}</button>
                </div>
                ${retomar}${aguardando}${tagEstoque(c)}
            </td>
            <td><span class="cell-loc">${ic('pin')} ${esc(c.localizacao)}</span></td>
            <td><strong>${esc(veiculo)}</strong>${anoStr}</td>
            <td><span class="badge badge-funnel-${c.funil}">${FUNNEL_LABELS[c.funil] || c.funil}</span></td>
            <td><span class="badge badge-gargalo">${BOTTLENECK_LABELS[c.gargalo_cod] || c.gargalo_cod}</span></td>
            <td><span class="badge ${urgClass}">${esc(c.urgencia)}</span></td>
            <td><div class="score-cell"><span class="score-dot ${scoreDotClass}"></span>${c.score_geral}</div></td>
            <td>${esc(shortName(c.vendedor_principal))}</td>
            <td>${esc(c.canal)}</td>
            <td class="cell-actions">
                <a class="btn-icon btn-chatguru" data-action="chatguru" data-id="${esc(c.id)}" href="${esc(chatguruUrl(c.id) || '#')}" target="_blank" rel="noopener" title="Abrir conversa no ${sistemaDaConversa(c.id)}" aria-label="Abrir a conversa de ${esc(c.nome)} no ${sistemaDaConversa(c.id)}">${ic('message')}<span class="acao-rotulo">${sistemaDaConversa(c.id)}</span></a>
                ${c.whatsapp ? `<a class="btn-icon btn-whatsapp" href="${esc(whatsappUrl(c))}" target="_blank" rel="noopener" title="Abrir no WhatsApp" aria-label="Abrir ${esc(c.nome)} no WhatsApp">${ic('phone')}<span class="acao-rotulo">WhatsApp</span></a>` : ''}
                <button type="button" class="btn-view-lead" data-ficha="${esc(c.id)}">Ficha</button>
            </td>
        </tr>`;
    }).join('') : '<tr><td colspan="11" class="empty">Nenhum lead com esses filtros. <button type="button" class="btn-secondary vazio-acao" data-leads-limpar>Limpar filtros</button></td></tr>';
}

// Camada de revisão da classificação (revisao_classificacao.py, no 03): o campo que a revisão corrigiu ganha o selo
// "revisado", com o valor original da IA no title. Se a equipe ajustou o campo na ficha (_baseLocal), vale o ajuste
// e o selo não aparece.
function seloRevisadoNaFicha(c) {
    const campos = (c.revisao && c.revisao.campos) || {};
    const base = c._baseLocal || {};
    [['estagio_funil', 'funil', 'mFunil', v => FUNNEL_LABELS[v] || v],
     ['gargalo', 'gargalo_cod', 'mGargalo', v => BOTTLENECK_LABELS[v] || v],
     ['forma_pagamento', 'forma_pagto', 'mFormaPagto', v => v]].forEach(([campo, chave, id, rotulo]) => {
        if (!(campo in campos) || (chave in base && base[chave] !== c[chave])) return;
        const selo = document.createElement('span');
        selo.className = 'badge badge-neutral selo-revisado';
        selo.textContent = 'revisado';
        selo.title = `Antes da revisão: ${rotulo(campos[campo]) || '—'}${c.revisao.motivo ? '. ' + c.revisao.motivo : ''}`;
        document.getElementById(id).append(' ', selo);
    });
}

// Avaliação desta conversa na ficha (spec 018, pedido do dono em 2026-11-09): 1ª resposta em minutos úteis contra o
// prazo, o checklist de cada pessoa que atendeu, o crédito da venda e o que contou na avaliação. O vendedor vê só o
// próprio (o servidor já tira o dos colegas); login sem vendedor vê o checklist da conversa inteira
function renderAvaliacaoFicha(c) {
    const util = c.tempo_1a_resposta_util;
    const resp = document.getElementById('mPrimeiraResposta');
    if (util == null) {
        resp.textContent = c.tempo_1a_resposta != null ? `${formatMinutes(c.tempo_1a_resposta)} (fora do horário da loja)` : 'sem resposta humana';
    } else {
        const noPrazo = util <= RESPOSTA_RAPIDA_MIN;
        const quem = c.primeiro_responsavel && naEquipe(c.primeiro_responsavel) ? ` · ${shortName(c.primeiro_responsavel)}` : '';
        resp.innerHTML = `${esc(formatMinutes(util))} úteis${esc(quem)} <span class="badge ${noPrazo ? 'badge-success' : 'badge-warning'}">${noPrazo ? 'no prazo' : 'fora do prazo'}</span>`;
        resp.title = `Prazo: até ${RESPOSTA_RAPIDA_MIN} min úteis (só o horário da loja). Tempo corrido: ${c.tempo_1a_resposta != null ? formatMinutes(c.tempo_1a_resposta) : '—'}`;
    }

    const b = typeof avalBloco === 'function' ? avalBloco() : null;
    const faixas = ((b && b.regras && b.regras.faixas) || {}).atendimento;
    const conta = itens => ITENS_CHECKLIST.reduce((a, i) => {
        const v = itens[i] === 1 || itens[i] === 'sim' ? 1 : itens[i] === 0 || itens[i] === 'nao' ? 0 : null;
        return v == null ? a : [a[0] + v, a[1] + 1];
    }, [0, 0]);
    // Só o que foi feito ou cobrado ("nao_se_aplica" e null não aparecem)
    const chips = itens => ITENS_CHECKLIST.filter(i => [1, 0, 'sim', 'nao'].includes(itens[i])).map(i => {
        const feito = itens[i] === 1 || itens[i] === 'sim';
        return `<span class="aval-passo ${feito ? 'aval-passo-sim' : 'aval-passo-nao'}">${ic(feito ? 'check-circle' : 'x')}${esc(AVAL_PASSOS[i] || i)}${feito ? '' : '<span class="sr-only"> (faltou)</span>'}</span>`;
    }).join('');
    const nota = par => (par[1] ? `${avalChip(par, faixas, 0)} <small>${par[0]} de ${par[1]} passos</small>` : '—');

    // Por pessoa (roteiro_por_vendedor, "sim"/"nao"); sem ele, o da conversa inteira (roteiro, 1/0/null)
    const porPessoa = Object.entries(c.roteiro_por_vendedor || {})
        .filter(([v, itens]) => !v.startsWith('_') && itens && typeof itens === 'object' && verChecklistDe(v))
        .sort(([x], [y]) => x.localeCompare(y, 'pt-BR'));
    const daConversa = c.roteiro && typeof c.roteiro === 'object' ? c.roteiro : null;
    const minha = !gerenteNoPainel() && vendedorAtual && porPessoa.find(([v]) => v === vendedorAtual);
    document.getElementById('mChecklistNota').innerHTML = nota(minha ? conta(minha[1]) : daConversa ? conta(daConversa) : [0, 0]);

    // Os passos da conversa inteira e, embaixo, o que contou para cada pessoa (cada passo para quem fez; a falta só
    // para quem atendeu de verdade: quem não conduziu a conversa fica sem passo contado)
    const partes = [];
    if (daConversa && conta(daConversa)[1]) partes.push(`<p class="aval-passos-ev">${chips(daConversa)}</p>`);
    const comPasso = porPessoa.filter(([, itens]) => conta(itens)[1]);
    const semPasso = porPessoa.filter(([, itens]) => !conta(itens)[1]);
    if (comPasso.length) {
        partes.push(`<ul class="ficha-aval-pessoas">${comPasso.map(([v, itens]) => {
            const par = conta(itens);
            return `<li><div class="ficha-aval-nome"><strong>${esc(shortName(v))}</strong> <small>${par[0]} de ${par[1]} passos para ${porPessoa.length > 1 ? 'esta pessoa' : 'quem atendeu'}</small></div>
                <p class="aval-passos-ev">${chips(itens)}</p></li>`;
        }).join('')}</ul>`);
    }
    if (semPasso.length) partes.push(`<p class="chart-help ficha-aval-sem">Sem passo contado: ${esc(semPasso.map(([v]) => shortName(v)).join(', '))} (a falta só pesa para quem atendeu de verdade).</p>`);
    if (!partes.length) partes.push('<p class="chart-help">O checklist aparece quando a IA analisar esta conversa na versão nova.</p>');

    const vc = c.venda_credito;
    if (vc && (vc.fechou || vc.fechou_colega || (vc.assistencias || []).length)) {
        const fechou = vc.fechou ? shortName(vc.fechou) : vc.fechou_colega ? 'um colega' : '';
        const assist = (vc.assistencias || []).map(shortName).join(', ');
        partes.push(`<p class="ficha-aval-venda">${ic('trophy')} ${fechou ? `Venda de <strong>${esc(fechou)}</strong>` : 'Venda'}${assist ? ` · assistência: ${esc(assist)}` : ''}</p>`);
    }

    // O que contou na avaliação (os eventos ficam no painel por 2 semanas). O checklist já está acima
    const eventos = b ? Object.values(b.vendedores || {}).flatMap(e => (e.eventos || []).filter(x => x.chat_id === c.id && x.tipo !== 'roteiro'))
        .sort((x, y) => String(x.quando).localeCompare(String(y.quando))) : [];
    if (eventos.length) {
        partes.push(`<details class="ficha-aval-eventos"><summary>O que contou na avaliação (${eventos.length})</summary>
            <ul class="aval-eventos">${eventos.map(e => {
                const icone = e.resultado === 'ok' ? 'check-circle' : e.resultado === 'time' ? 'users' : 'alert-circle';
                return `<li class="aval-evento aval-ev-${esc(e.resultado || 'ok')}">
                    <div class="aval-ev-topo">${ic(icone)}<strong>${esc(AVAL_TIPOS[e.tipo] || e.tipo)}</strong>
                        ${e.vendedor ? `<span>${esc(shortName(e.vendedor))}</span>` : ''}
                        <span class="aval-ev-quando">${esc(avalQuando(e.quando))}</span>
                        <span class="aval-ev-res">${esc(avalResultado(e))}</span></div>
                    ${e.motivo ? `<p class="aval-ev-motivo">${esc(e.motivo)}</p>` : ''}</li>`;
            }).join('')}</ul></details>`);
    }
    document.getElementById('mAvaliacaoConversa').innerHTML = partes.join('');
}

function openLeadModal(leadId, lista = null, origem = null) {
    const c = D.conversas.find(conv => conv.id === leadId);
    if (!c) return;
    // Redesenhar a mesma ficha aberta (ex.: depois de salvar uma conferência) mantém a navegação
    const redesenho = !lista && fichaAberta() && modalLeadId === c.id;
    if (!redesenho) {
        fichaLista = lista && lista.includes(c.id) ? lista : null;
        fichaOrigem = fichaLista && origem;
    }
    modalLeadId = c.id;
    atualizarNavFicha();

    document.getElementById('mAvatar').textContent = iniciaisDoNome(c.nome);   // iniciais, nunca foto do cliente
    document.getElementById('mNome').textContent = c.nome;
    document.getElementById('mMeta').innerHTML = `<span class="meta-chat-id">Chat ID: ${esc(c.id)} • </span>1º contato ${esc(c.primeira_msg || '—')} • Última mensagem ${esc(c.ultima_msg || '—')} (${c.ultimo_autor === 'lead' ? 'do cliente' : 'do vendedor'})`;
    const cg = document.getElementById('mLinkChatguru');
    cg.href = chatguruUrl(c.id) || '#';
    cg.dataset.id = c.id;
    cg.dataset.action = 'chatguru';
    document.getElementById('mLinkChatguruTexto').textContent = `Abrir no ${sistemaDaConversa(c.id)}`;
    const zap = document.getElementById('mLinkWhatsapp');
    zap.href = whatsappUrl(c);
    zap.hidden = !c.whatsapp;   // lead do Instagram não tem telefone
    const cp = document.getElementById('mCopyPhone');
    cp.dataset.id = c.id;
    cp.dataset.action = 'copy';
    cp.hidden = !c.telefone;
    const ligar = document.getElementById('mLigar');
    const tel = c.telefone && telaDeToque() ? telUrl(c) : '';
    ligar.hidden = !tel;
    ligar.href = tel || '#';
    ligar.setAttribute('aria-label', `Ligar para ${c.nome}`);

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
    seloRevisadoNaFicha(c);
    let finStatus = 'Não solicitou financiamento';
    if (c.fin_tentou) {
        finStatus = c.fin_aprovado === true ? 'Aprovado ' : c.fin_aprovado === false ? 'Reprovado ' : 'Pendente / Em análise ';
    }
    set('mFinStatus', finStatus);
    set('mDuracao', `${c.duracao_dias} dia(s) (${c.primeira_msg || ''} a ${c.ultima_msg || ''})`);
    set('mMsgs', `${c.total_msgs} mensagens (${c.msgs_lead} do cliente, ${c.msgs_vendedor} do vendedor)`);

    const outros = c.vendedores.filter(v => v !== c.vendedor_principal);
    set('mVendedor', c.vendedor_principal + (outros.length ? ` (participaram também: ${outros.join(', ')})` : ''));
    renderAvaliacaoFicha(c);
    // Spec 018: a nota geral e a proatividade saíram da tela; cordialidade e clareza são só informação do gerente
    [['Cordialidade', 'score_cordialidade'], ['Clareza', 'score_clareza']].forEach(([nome, k]) => {
        set('mScore' + nome, c[k] != null ? `${c[k]}/10` : '—');
        document.getElementById('bar' + nome).style.width = `${Math.min(100, (c[k] || 0) * 10)}%`; // estilo inline dinâmico: largura calculada em tempo real
    });
    document.querySelectorAll('#leadModal [data-so-gerente]').forEach(el => { el.hidden = !gerenteNoPainel(); });

    set('mResumo', c.resumo || 'Sem resumo disponível.');
    document.getElementById('mIaExtra').hidden = c.fonte !== 'ia';
    set('mProximoPasso', c.proximo_passo || '—');
    set('mComentario', c.comentario_atendimento || '—');
    const msg = mensagemSugerida(c);
    document.getElementById('mMensagemBox').hidden = !msg;
    set('mMensagem', msg);
    set('mMensagemNota', c.ult_msg_cliente_iso ? janela24h(c) + (janela24h(c).startsWith('') ? ' — mande o template e, quando o cliente responder, esta mensagem.' : '') : '');
    document.getElementById('mIaV3').innerHTML = detalhesV3(c);
    const ev = document.getElementById('mEvidencia');
    ev.hidden = !c.evidencia;
    ev.textContent = c.evidencia ? `Base na conversa: “${c.evidencia}”` : '';
    set('mFonte', c.fonte === 'ia'
        ? `${c.validade_ia?.estado === 'desatualizada' ? 'Análise desatualizada: há alterações posteriores. Confira a conversa antes de agir.' : 'Classificado por IA'} • análise de ${formatDate(c.validade_ia?.em) || 'data não disponível'} • prioridade hoje: ${PRIORITY_LABELS[c.prioridade] || '—'}`
        : 'Classificado por regras de palavras-chave (sem análise de IA)');
    renderAjustesFicha(c);
    set('mCidadeLead', c.cidade_lead || '—');
    set('mTipoNegocio', TIPO_NEGOCIO_LABELS[c.tipo_negocio] || '—');

    document.getElementById('leadModal').style.display = 'flex';
    document.body.style.overflow = 'hidden';
    abrirDialogo('leadModal', 'btnCloseModal');
    renderConversa(c);
    renderEstoqueFicha(c);
    renderRegistrosFicha(c);
    preCarregarVizinhas();
}

function renderEstoqueFicha(c) {
    const box = document.getElementById('mEstoqueBox');
    const exatas = c._estoque, naLoja = exatas.length ? [] : c._semAnuncio, alternativas = alternativasEstoque(c);
    const itens = exatas.length ? exatas : alternativas;
    const preco = (itens[0] && itens[0].preco) || (c.criterios && c.criterios.orcamento_max) || null;
    const alternativasCredito = alternativasCreditoHTML(c, preco);
    box.hidden = !itens.length && !naLoja.length && !alternativasCredito;
    if (box.hidden) return;
    document.getElementById('mEstoqueTitulo').textContent = exatas.length
        ? `A moto que ${primeiroNome(c) || 'o cliente'} procurou está no estoque`
        : naLoja.length ? `A moto que ${primeiroNome(c) || 'o cliente'} procurou já está na loja, ainda sem anúncio`
        : itens.length ? `Não temos a moto pedida — parecidas no estoque (${c.categoria})`
        : 'Opções no estoque';
    // Entrou pelo RevendaMais e ainda não foi para o site: sem foto nem link, e a disponibilidade se confirma na loja
    const semAnuncio = naLoja.map(s => `
        <div class="estoque-item estoque-sem-anuncio">
            <span class="estoque-nome">${ic('package')} ${esc(s.nome)}</span>
            <span class="estoque-km">${esc([s.cor && s.cor.toLowerCase(), s.km != null && `${fmt(s.km)} km`, `na loja desde ${formatDia(s.entrada)}`].filter(Boolean).join(' • '))}</span>
            <span class="estoque-dossie-estado">Confirme na loja antes de oferecer.</span>
        </div>`).join('');
    const itensHtml = itens.map(it => `
        <div class="estoque-item${exatas.includes(it) ? ' pedida' : ''}">
            <a class="estoque-link" href="${esc(linkDoSite(it.url))}" target="_blank" rel="noopener">
                ${fotoDoSite(it.imagem) ? `<img src="${esc(it.imagem)}" alt="" loading="lazy">` : ''}
                <span class="estoque-nome">${esc(it.nome)}</span>
                <span class="estoque-preco">${esc(it.preco_texto)}</span>
                ${it.km != null ? `<span class="estoque-km">${esc(fmt(it.km))} km</span>` : ''}
            </a>
            <p class="estoque-porque">${esc(porqueAlternativa(c, it))}</p>
            ${acoesDossie(it)}
        </div>`).join('');
    document.getElementById('mEstoque').innerHTML = semAnuncio + itensHtml;
    document.getElementById('mEstoqueCredito').innerHTML = alternativasCredito;   // fora da faixa de motos lado a lado
}

// mensagens.js (~5 MB) só é baixado na primeira vez que alguém abre uma ficha
let mensagensPromise = null;
let modalLeadId = null;

// Mensagens de uma conversa. Com o servidor, pede só a conversa aberta (no celular faz diferença);
// abrindo o arquivo direto, carrega o mensagens.js inteiro uma vez
const conversasCache = {};
const conversasPedidas = {};   // id → pedido em andamento: a ficha e o pré-carregamento não pedem a mesma conversa duas vezes
async function mensagensDe(id) {
    if (location.protocol.startsWith('http') && !modoServidor) throw new Error('Sem conexão com o servidor');
    if (modoServidor && !window.MENSAGENS) {
        if (conversasCache[id]) return conversasCache[id];
        if (!conversasPedidas[id]) {
            conversasPedidas[id] = (async () => {
                const r = await fetch('/api/conversa/' + encodeURIComponent(id), { signal: AbortSignal.timeout(20000) });
                if (!r.ok) throw new Error('conversa indisponível');
                conversasCache[id] = (await r.json()).mensagens || [];
                return conversasCache[id];
            })().finally(() => { delete conversasPedidas[id]; });
        }
        return conversasPedidas[id];
    }
    await carregarMensagens();
    return (window.MENSAGENS || {})[id] || [];
}

// Andando pelas fichas com ‹ › ou com o dedo, a conversa do vizinho (o de antes e o de depois) já vem baixada: a troca
// não passa pelo esqueleto que pisca e empurra a ficha (pedido do dono, 2026-11-09). Só com o servidor e sem pressa
function preCarregarVizinhas() {
    if (!fichaLista || typeof modoServidor === 'undefined' || !modoServidor || window.MENSAGENS) return;
    const i = fichaLista.indexOf(modalLeadId);
    const vizinhas = [fichaLista[i + 1], fichaLista[i - 1]].filter(id => id && !conversasCache[id]);
    if (vizinhas.length) setTimeout(() => vizinhas.forEach(id => { mensagensDe(id).catch(() => { /* a ficha tenta de novo ao abrir */ }); }), 400);
}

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

// Cada abertura da ficha tem um número: só a mais recente desenha a conversa. Abrir a mesma ficha duas vezes
// seguidas deixava a resposta atrasada da primeira sobrescrever a segunda (achado pelo ux_smoke em 2026-10-22)
let aberturaConversa = 0;

function renderConversa(c) {
    const vez = ++aberturaConversa;
    const box = document.getElementById('mConversa');
    const info = document.getElementById('mConvInfo');
    box.innerHTML = esqueletoConversa();
    info.textContent = '';
    const cobertura = document.getElementById('mAudioCoverage');
    cobertura.hidden = true;
    mensagensDe(c.id).then(msgs => {
        if (modalLeadId !== c.id || vez !== aberturaConversa) return;  // outra ficha (ou a mesma de novo) foi aberta enquanto carregava
        const recebidos = msgs.filter(m => m[2] === 'áudio' && !m[5]);
        const audios = recebidos.filter(m => m[4]).length;
        const totalAudios = recebidos.length;
        const faltam = Math.max(0, totalAudios - audios);
        cobertura.hidden = !totalAudios;
        cobertura.className = faltam ? 'audio-coverage aviso' : 'audio-coverage';
        cobertura.textContent = faltam ? `Conteúdo incompleto: ${faltam} de ${totalAudios} áudios não têm transcrição. A análise pode não considerar o que foi dito neles. Confira os áudios no ChatGuru; recuperação pode exigir uma nova exportação.`
            : `${totalAudios} áudio(s) com transcrição disponível. A validade da análise aparece acima.`;
        info.textContent = `${msgs.length} mensagens${audios ? ` • ${audios} áudio(s) transcrito(s)` : ''}`;
        box.innerHTML = msgs.length ? conversaWhatsApp(msgs, c)
            : `<p class="empty">Sem mensagens guardadas para esta conversa. <a class="btn-secondary vazio-acao" href="${esc(chatguruUrl(c.id) || '#')}" target="_blank" rel="noopener">Abrir no ${esc(sistemaDaConversa(c.id))}</a></p>`;
        box.scrollTop = box.scrollHeight;  // abre no fim: o que aconteceu por último
    }).catch(() => {
        if (modalLeadId === c.id && vez === aberturaConversa) box.innerHTML = vazioHTML('Não foi possível carregar as mensagens. Confira a internet e tente de novo.', { id: 'conversa-de-novo', rotulo: 'Tentar de novo', dado: c.id });
    });
}

// Conversa no formato do WhatsApp do iPhone (visual Apple, 2026-10-21): selo com o dia no meio quando a data muda,
// balão do cliente à esquerda e do vendedor à direita, hora no canto de baixo do balão. Sem tique de "lido":
// a exportação do ChatGuru não diz se o cliente leu.
function conversaWhatsApp(msgs, c) {
    let diaAnterior = '';
    return msgs.map(m => {
        const dia = String(m[0] || '').split(' ')[0];
        const selo = dia && dia !== diaAnterior ? `<div class="wa-dia" role="separator"><span>${esc(rotuloDiaWhats(dia))}</span></div>` : '';
        if (dia) diaAnterior = dia;
        return selo + mensagemHTML(m, c);
    }).join('');
}

// "21/09/26" vira "Hoje", "Ontem" ou a data por extenso curta, como no WhatsApp
function rotuloDiaWhats(dia) {
    const [d, m, a] = dia.split('/').map(Number);
    if (!d || !m) return dia;
    const data = new Date(a < 100 ? 2000 + a : a, m - 1, d);
    const hoje = new Date(); hoje.setHours(0, 0, 0, 0);
    const dias = Math.round((hoje - data) / 864e5);
    if (dias === 0) return 'Hoje';
    if (dias === 1) return 'Ontem';
    return data.toLocaleDateString('pt-BR', { day: 'numeric', month: 'short', year: 'numeric' }).replace(/\./g, '');
}

// Cor fixa por atendente, como os nomes num grupo do WhatsApp
function corDoAtendente(autor) {
    let h = 0;
    for (const ch of String(autor)) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
    return h % 6;
}

// Uma mensagem da conversa: [quando, autor ('' = cliente), tipo legível, texto, 1 = áudio transcrito, 1 = não entregue]
function mensagemHTML([quando, autor, tipo, texto, transcrito, erro], c) {
    const lado = autor ? 'msg-vendedor' : 'msg-cliente';
    const etiqueta = transcrito ? 'áudio transcrito' : tipo;
    const hora = String(quando || '').split(' ')[1] || quando || '';
    return `<div class="msg ${lado}${tipo === 'mensagem automática' ? ' msg-auto' : ''}">
        ${autor ? `<div class="wa-autor wa-cor-${corDoAtendente(autor)}">${esc(shortName(autor))}</div>` : ''}
        ${texto ? `<div class="msg-text">${esc(texto)}</div>` : ''}
        <div class="wa-rodape">${etiqueta ? `<span class="msg-tag">${esc(etiqueta)}</span>` : ''}${erro ? '<span class="msg-tag msg-erro">não entregue</span>' : ''}<time title="${esc(quando)}">${esc(hora)}</time></div>
    </div>`;
}

function fichaAberta() {
    return document.getElementById('leadModal').style.display === 'flex';
}

function closeLeadModal() {
    document.getElementById('leadModal').style.display = 'none';
    fecharDialogo('leadModal');
    document.body.style.overflow = atenderAberto() ? 'hidden' : 'auto';   // a ficha pode abrir por cima do atendimento
    // Depois de andar pelas fichas, o foco volta para o último contato visto (o de origem pode ter saído da página)
    if (fichaLista) {
        const el = document.querySelector(`${ORIGENS_FICHA[fichaOrigem]} [data-ficha="${CSS.escape(modalLeadId)}"]`);
        (el && !el.matches('button, a, [tabindex]') ? el.querySelector('button[data-ficha]') : el)?.focus();
    }
    fichaLista = null;
    fichaOrigem = null;
}

// Ficha aberta por uma lista que dá para percorrer com ← →: ids na ordem da tela (filtros e ordenação de quando abriu).
// Explorar Leads e a lista de Oportunidades andam pela lista inteira (todas as páginas); no quadro de
// Oportunidades, pelos cartões da mesma coluna. Aberta de outro lugar (busca, estoque, atendimento), não há setas.
let fichaLista = null, fichaOrigem = null;
const ORIGENS_FICHA = { leads: '#leadsTableBody', opp: '#oppBody', kanban: '#oppKanban', agenda: '#celAgenda' };

function origemDaFicha(alvo) {
    return Object.keys(ORIGENS_FICHA).find(o => alvo.closest(ORIGENS_FICHA[o])) || null;
}

function listaDaOrigem(origem, alvo) {
    if (origem === 'leads') return filteredLeads.map(c => c.id);
    if (origem === 'opp') return oppListaIds.slice();
    if (origem === 'agenda') return celAgendaIds.slice();   // celular: a semana da fila por dia, na ordem da tela
    const coluna = alvo.closest('.opp-kanban-col');
    return coluna ? [...new Set([...coluna.querySelectorAll('[data-ficha]')].map(el => el.dataset.ficha))] : null;
}

// A tabela acompanha a ficha: ao fechar, a página aberta é a do contato que está nela
function acompanharPagina(id) {
    if (fichaOrigem === 'leads') {
        const i = filteredLeads.findIndex(c => c.id === id);
        const pagina = i >= 0 ? Math.floor(i / PAGE_SIZE) + 1 : currentPage;
        if (pagina !== currentPage) { currentPage = pagina; renderTable(); renderPagination(); }
    } else if (fichaOrigem === 'opp') {
        const i = oppListaIds.indexOf(id);
        const pagina = i >= 0 ? Math.floor(i / OPP_PAGE_SIZE) + 1 : oppPage;
        if (pagina !== oppPage) { oppPage = pagina; renderOpportunities(filaDaTela()); }
    }
}

function atualizarNavFicha() {
    const nav = document.getElementById('mNav');
    nav.hidden = !fichaLista;
    if (!fichaLista) return;
    const i = fichaLista.indexOf(modalLeadId);
    document.getElementById('mPosicao').textContent = `${fmt(i + 1)} de ${fmt(fichaLista.length)}`;
    document.getElementById('mAnterior').disabled = i <= 0;
    document.getElementById('mProximo').disabled = i >= fichaLista.length - 1;
}

// Vai para o contato anterior (-1) ou o próximo (+1). Para no primeiro e no último (não dá a volta).
function moverFicha(passo, botao = null) {
    if (!fichaLista) return;
    const novo = fichaLista.indexOf(modalLeadId) + passo;
    if (novo < 0 || novo >= fichaLista.length) return;
    const id = fichaLista[novo];
    openLeadModal(id, fichaLista, fichaOrigem);
    document.querySelector('#leadModal .modal-container').scrollTop = 0;
    acompanharPagina(id);
    // Clicando no botão, o foco fica nele (abrir a ficha manda o foco para o ×); no fim da lista, vai para o outro
    if (botao) (botao.disabled ? document.getElementById(botao.id === 'mProximo' ? 'mAnterior' : 'mProximo') : botao).focus();
}

window.openLeadModal = openLeadModal;
window.closeLeadModal = closeLeadModal;

function drawerCampanhaAberta() {
    const el = document.getElementById('drawerCampanhaBackdrop');
    return el && !el.hidden;
}

window.abrirDrawerCampanha = function(opts = {}) {
    const { tag, tagClass, titulo, sub, subHtml, html, bodyHtml, onMount } = opts;
    const backdrop = document.getElementById('drawerCampanhaBackdrop');
    const drawer = document.getElementById('drawerCampanhaEstoque');
    if (!backdrop || !drawer) return;
    const tagEl = document.getElementById('drawerCampanhaTag');
    const tituloEl = document.getElementById('drawerCampanhaTitulo');
    const subEl = document.getElementById('drawerCampanhaSub');
    const bodyEl = document.getElementById('drawerCampanhaBody');

    if (tagEl) {
        tagEl.className = 'badge' + (tagClass ? ' ' + tagClass : '');
        if (tag) { tagEl.textContent = tag; tagEl.hidden = false; }
        else { tagEl.hidden = true; }
    }
    if (tituloEl) tituloEl.textContent = titulo || 'Campanha / Match';
    const subContent = sub !== undefined ? sub : subHtml;
    if (subEl) {
        if (subContent) { subEl.innerHTML = subContent; subEl.hidden = false; }
        else { subEl.innerHTML = ''; subEl.hidden = true; }
    }
    const bodyContent = html !== undefined ? html : bodyHtml;
    if (bodyEl) {
        bodyEl.innerHTML = bodyContent || '';
    }
    if (typeof atualizarNavMoto === 'function') atualizarNavMoto();   // ‹ › só na ficha da moto aberta pela grade
    backdrop.hidden = false;
    backdrop.classList.add('open', 'active');
    drawer.classList.add('open', 'active');
    document.body.style.overflow = 'hidden';
    abrirDialogo('drawerCampanhaEstoque', 'btnFecharDrawerCampanha');
    if (typeof onMount === 'function') {
        try { onMount(bodyEl); } catch (e) { console.error('Erro em onMount do drawerCampanha:', e); }
    }
};

window.fecharDrawerCampanha = function() {
    const backdrop = document.getElementById('drawerCampanhaBackdrop');
    const drawer = document.getElementById('drawerCampanhaEstoque');
    if (!backdrop || backdrop.hidden) return;
    backdrop.classList.remove('open', 'active');
    if (drawer) drawer.classList.remove('open', 'active');
    backdrop.hidden = true;
    fecharDialogo('drawerCampanhaEstoque');
    document.body.style.overflow = (fichaAberta() || atenderAberto()) ? 'hidden' : 'auto';
};

window.atenderListaEspecifica = function(ids, rotulo) {
    if (!ids || !ids.length) return mostrarAviso('Nenhum cliente para atender nesta lista.', { acao: { rotulo: 'Ver todas as abertas', fazer: ACOES_VAZIO['fila-ampliar'] } });
    if (atSalvando.size) return mostrarAviso('Aguarde a confirmação do registro em andamento.');
    if (atenderAberto()) guardarRascunhoAtender();
    if (drawerCampanhaAberta()) window.fecharDrawerCampanha();
    atLista = [...ids];
    atIdx = 0;
    atConcluidos = 0;
    document.getElementById('atender').hidden = false;
    document.body.style.overflow = 'hidden';
    renderAtender();
    abrirDialogo('atender', 'atFechar');
};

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

    baixarCSV([headers.join(';'), ...rows.map(r => r.join(';'))], 'leads_analise_mr_motos.csv', 'analise');
}


function clearFilters() {
    resetLeadFilters();
    drill = null;
    applyFilters();
}
