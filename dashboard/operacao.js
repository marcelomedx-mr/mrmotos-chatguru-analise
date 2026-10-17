/* Regras locais: não alteram o cache nem chamam IA. */

// Regra de venda (decisão do dono, docs/memoria/decisoes.md): indicador só conta o que o time confirmou
// ou o que o RevendaMais lançou para o telefone da conversa.
// A IA apenas sugere, e só em compra ou troca; consignação e venda para a loja nunca viram venda.
function negocioDeCompra(tipo) {
    return !tipo || tipo === 'compra' || tipo === 'troca';
}

// registro: o que o time gravou para a conversa (confirmada/negada), se houver.
// fechamentoConferido: função, só avaliada quando não há registro.
function statusVendaLocal(c, registro, fechamentoConferido) {
    if (registro) return registro.status;
    // O RevendaMais lançou a venda para o telefone desta conversa: é venda feita pelo WhatsApp, sem precisar
    // conferir. Quem já tinha comprado antes de escrever (pós-venda) não conta.
    if (c.compra_rm && !c.compra_rm.pos_venda) return 'confirmada';
    return c.funil === 'fechamento' && negocioDeCompra(c.tipo_negocio) && fechamentoConferido() ? 'sugerida' : '';
}

function prioridadeLocal(c, r, hoje) {
    const ativa = r && (!r.ultima_msg_iso || r.ultima_msg_iso >= (c.ultima_msg_iso || ''));
    if (c._fechado || (ativa && ['comprou', 'perdido'].includes(r.resultado))) return { valor: 'nenhuma', motivo: 'Atendimento encerrado' };
    if (ativa && r.proximo_em && r.proximo_em <= hoje) return { valor: 'alta', motivo: 'Contato combinado para hoje ou em atraso' };
    const dias = c._diasParado;
    if (c.ultimo_autor === 'lead' && dias != null && dias <= 7) return { valor: 'alta', motivo: 'Cliente escreveu recentemente e espera resposta' };
    const chegou = (c._estoque || []).some(it => it.desde && !it.desde_inicio && it.desde <= hoje &&
        (Date.parse(hoje + 'T12:00:00') - Date.parse(it.desde + 'T12:00:00')) / 86400000 <= 7);
    if (chegou && dias != null && dias <= 90) return { valor: 'alta', motivo: 'A moto procurada chegou ao estoque' };
    const base = c._prioridadeManual || c.prioridade_ia || 'baixa';
    if (base === 'nenhuma') return { valor: base, motivo: 'Sem retomada indicada' };
    if (dias != null && dias > 30) return { valor: 'baixa', motivo: 'Mais de 30 dias sem atividade; revisar antes de retomar' };
    if (dias != null && dias > 7 && base === 'alta') return { valor: 'media', motivo: 'Intenção alta, mas sem atividade recente' };
    return { valor: base, motivo: c._prioridadeManual ? 'Referência definida pelo time' : 'Intenção da IA ainda recente' };
}

function renderAjustesFicha(c) {
    const atual = ajustesLeads[c.id], campos = atual?.campos || {};
    const opcoes = (obj, campo) => '<option value="">Usar análise original</option>' + Object.entries(obj)
        .map(([k, v]) => `<option value="${esc(k)}" ${campos[campo] === k ? 'selected' : ''}>${esc(v)}</option>`).join('');
    const vendedores = [...new Set(D.conversas.flatMap(x => x.vendedores || []))].sort();
    document.getElementById('mAjustes').innerHTML = `<details><summary>Conferir análise e responsável</summary>
        <p>Correções ficam separadas e não gastam tokens. A nota de atendimento é da conversa, incluindo quem participou.</p>
        <p>Primeira resposta: ${esc(c.primeiro_responsavel || 'Sem resposta')} • Último atendimento humano: ${esc(c.responsavel_inferido || 'Sem vendedor')}
        ${vendas[c.id]?.vendedor ? ` • Venda registrada por: ${esc(vendas[c.id].vendedor)}` : ''}</p>
        ${(c.historico_responsaveis || []).length > 1 ? `<p>Passagens: ${c.historico_responsaveis.map(r => `${esc(r.vendedor)} (${esc(r.em)})`).join(' → ')}</p>` : ''}
        <p>Prioridade hoje: ${esc(PRIORITY_LABELS[c.prioridade])} — ${esc(c._motivoPrioridade)}. Indicação original da IA: ${esc(PRIORITY_LABELS[c.prioridade_ia] || '—')}.</p>
        ${atual ? `<p>Última conferência: ${esc(atual.por)} em ${esc(formatDate(atual.em))} • ${esc(atual.obs || '')}</p>` : ''}
        ${c._ajusteDesatualizado ? '<p>⚠️ A conversa mudou após esta conferência. As correções da análise aguardam nova conferência; a atribuição de responsável continua valendo.</p>' : ''}
        <form id="ajustesForm" data-id="${esc(c.id)}">
        <label>Etapa<select name="funil">${opcoes(FUNNEL_LABELS, 'funil')}</select></label>
        <label>Gargalo<select name="gargalo_cod">${opcoes(BOTTLENECK_LABELS, 'gargalo_cod')}</select></label>
        <label>Prioridade de referência<select name="prioridade">${opcoes(PRIORITY_LABELS, 'prioridade')}</select></label>
        <label>Modelo procurado<input name="modelo" maxlength="100" value="${esc(campos.modelo || '')}" placeholder="Usar análise original"></label>
        <label>Marca<input name="marca" maxlength="100" value="${esc(campos.marca || '')}" placeholder="Usar análise original"></label>
        ${gerenteNoPainel() ? `<label>Responsável atual<select name="responsavel">${opcoes(Object.fromEntries(['Sem vendedor', ...vendedores].map(v => [v, v])), 'responsavel')}</select></label>` : ''}
        <label>Motivo<input name="obs" maxlength="300" value="${esc(atual?.obs || '')}"></label>
        <button class="btn btn-primary" type="submit">Salvar conferência</button><p id="ajusteAviso" role="status"></p></form></details>`;
}

function renderConsumo(uso) {
    const box = document.getElementById('consumoLocal');
    if (!box || !gerenteNoPainel()) return;
    const mes = hojeISO().slice(0, 7), atual = uso.meses?.[mes] || {};
    const conferir = D.conversas.filter(c => c._corrigido && !c._ajusteDesatualizado);
    let diferentes = 0, campos = 0;
    conferir.forEach(c => Object.entries(ajustesLeads[c.id].campos).forEach(([k, v]) => {
        if (k !== 'responsavel') { campos++; if (c._baseLocal[k] !== v) diferentes++; }
    }));
    box.hidden = false;
    box.innerHTML = `<details><summary>Consumo e conferências do time</summary>
        <p>${esc(mes)}: ${fmt(atual.entrada || 0)} tokens de entrada / ${fmt(atual.saida || 0)} de saída • ${fmt(atual.invalidas || 0)} respostas inválidas • ${fmt(atual.erros || 0)} falhas.
        ${uso.limite_tokens_mes ? `Limite de alerta: ${fmt(uso.limite_tokens_mes)} tokens. ${uso.alerta_limite ? '⚠️ Limite atingido.' : ''}` : 'Sem limite de alerta configurado.'}</p>
        <p>Texto evitado: aproximadamente ${fmt(Math.round((atual.economia_chars_estimada || 0) / 3.5))} tokens de contexto.</p><p>${esc(uso.nota || '')}</p>
        <p>${fmt(conferir.length)} clientes conferidos; ${fmt(diferentes)} de ${fmt(campos)} campos conferidos diferem da análise original. Amostra escolhida pelo time; não mede precisão na base inteira.</p>
        ${(uso.execucoes || []).slice(0, 5).map(r => `<p>${esc(formatDate(r.em))}: ${fmt(r.entrada)} entrada / ${fmt(r.saida)} saída • ${esc(Object.keys(r.tipos).join(', '))}</p>`).join('')}</details>`;
}

document.addEventListener('submit', async event => {
    if (event.target.id !== 'ajustesForm') return;
    event.preventDefault();
    const form = event.target, cid = form.dataset.id, campos = {};
    for (const [k, v] of new FormData(form)) if (k !== 'obs' && v.trim()) campos[k] = v.trim();
    const aviso = document.getElementById('ajusteAviso'), button = form.querySelector('button');
    button.disabled = true;
    try {
        exigirGravacaoDisponivel();
        if (modoServidor) {
            const r = await postJSON('/api/ajustes', { id: cid, campos, obs: form.elements.obs.value });
            if (!Object.hasOwn(r, 'ajuste')) throw erroGravacaoIncerta();
            if (r.ajuste) ajustesLeads[cid] = r.ajuste; else delete ajustesLeads[cid];
        } else {
            const c = D.conversas.find(c => c.id === cid);
            const novos = { ...ajustesLeads };
            if (Object.keys(campos).length) novos[cid] = { campos, obs: form.elements.obs.value, por: 'este navegador', em: agoraLocal(), total_msgs: c.total_msgs, ultima_msg_iso: c.ultima_msg_iso };
            else delete novos[cid];
            salvarLocal(AJUSTES_STORAGE_KEY, novos);
            ajustesLeads = novos;
        }
        aoMudarRegistros(); openLeadModal(cid);
        document.querySelector('#mAjustes details').open = true;
        document.getElementById('ajusteAviso').textContent = 'Conferência salva. Nenhuma chamada à IA.';
        renderConsumo(ultimoUso);
    } catch (e) { aviso.textContent = e.message || 'Não foi possível salvar.'; button.disabled = false; }
});

document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('btnSair').addEventListener('click', async () => {
        const r = await fetch('/api/sair', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
        if (!r.ok) return;
        for (const chave of [RETOMADAS_STORAGE_KEY, VENDAS_STORAGE_KEY, AJUSTES_STORAGE_KEY, FILTROS_STORAGE_KEY]) {
            try { localStorage.removeItem(chave); } catch (e) {}
        }
        location.replace('/login.html');
    });
});
