// Modo atendimento (Atender): a fila atual, um cliente por vez, em coluna estreita (cabe ao lado do ChatGuru).
// Parte do painel que saiu do app.js (spec 019, frente H), sem mudar nada: script clássico no mesmo escopo global,
// carregado depois do app.js (ordem no index.html). Usa a base do app.js; as telas são desenhadas depois do DOMContentLoaded.

// ── Modo atendimento: a fila atual, um cliente por vez, em coluna estreita (cabe ao lado do ChatGuru) ──
let atLista = [], atIdx = 0, atResultado = null;
const atRascunhos = new Map(), atSalvando = new Set();
let atConcluidos = 0;
// Teclas do Atender: 1 = tentativa, 2 = respondeu, ... (mesma ordem dos botões); a 9 (pós-venda) só para quem comprou
const atTeclas = c => resultadosDe(c);

function guardarRascunhoAtender() {
    const c = atAtual(), campo = document.getElementById('atObs');
    if (!c || !campo) return;
    if (campo.value) atRascunhos.set(c.id, campo.value); else atRascunhos.delete(c.id);
}

function controlesAtender(salvando) {
    document.getElementById('atCorpo').setAttribute('aria-busy', String(salvando));
    document.querySelectorAll('#atCorpo [data-resultado],#atCorpo [data-dias],#atCorpo [data-motivo],#atCorpo [data-at="pular"],#atData,#atObs,#atAnterior,#atProximo').forEach(el => { el.disabled = salvando; });
    if (!salvando) navegacaoAtender();
}

// Posição, barra de progresso e setas: na primeira não há anterior, na última não há próximo
function navegacaoAtender() {
    const total = atLista.length;
    document.getElementById('atPosicao').textContent = total ? `${fmt(atIdx + 1)} de ${fmt(total)}` : '';
    document.getElementById('atProgresso').style.width = total ? `${((atIdx + 1) / total) * 100}%` : '0';
    document.getElementById('atFeitos').textContent = atConcluidos ? `${fmt(atConcluidos)} registrado(s)` : '';
    document.getElementById('atAnterior').disabled = indiceVizinho(atIdx, -1, total) === null;
    document.getElementById('atProximo').disabled = indiceVizinho(atIdx, 1, total) === null;
}

function atenderAberto() {
    return !document.getElementById('atender').hidden;
}

// A lista que o Modo atendimento percorre: a fila com os filtros que estão na aba Oportunidades
function filaDoAtender() {
    return ordemDaFila(filtrarOportunidades(filaDaTela()));
}

// Ordem da fila e do Atender (a mesma nas duas): listas com regra própria mantêm a ordem dela ("Baixou o preço":
// quem achou caro primeiro; aviso de quentes: maior espera primeiro); o resto segue ordenarFila
function ordemDaFila(lista, f = lerFiltrosFila()) {
    if (f.ids && ordemIdsFila) {
        const pos = new Map(ordemIdsFila.map((id, i) => [id, i]));
        return lista.sort((a, b) => (pos.get(a.id) ?? 1e9) - (pos.get(b.id) ?? 1e9));
    }
    if (['baixou', 'posvenda', 'recontato'].includes(f.grupo) && !f.ids) return lista;
    return ordenarFila(lista);
}

// O número no botão é o tamanho dessa mesma lista. Fora da aba Oportunidades basta contar (sem ordenar),
// para a troca de filtro do topo continuar rápida
function atualizarBotaoAtender(lista = null) {
    const botao = document.getElementById('btnAtender');
    const contagem = document.getElementById('atenderContagem');
    if (!botao || !contagem) return;
    const total = lista ? lista.length : filtrarOportunidades(filaDaTela()).length;
    contagem.textContent = total ? fmt(total) : '';
    botao.setAttribute('aria-label', total ? `Atender a fila: ${fmt(total)} cliente(s)` : 'Atender a fila: nenhum cliente com os filtros atuais');
    if (lista) dicaDoAtender(lista);
    else botao.title = 'Atender a fila, um cliente por vez';   // por quem começa: calculado quando o mouse ou o foco chega
}

// A dica diz por quem a fila começa e por quê (exige a fila ordenada)
function dicaDoAtender(lista = filaDoAtender()) {
    const primeiro = lista[0];
    const motivo = primeiro ? (cadencia(primeiro).texto || '').replace(/^[^\p{L}\p{N}]+/u, '') : '';
    document.getElementById('btnAtender').title = !primeiro ? 'Atender a fila: nenhum cliente com os filtros atuais da fila'
        : `Atender a fila, um cliente por vez: ${fmt(lista.length)} cliente(s) com os filtros da fila. Começa por ${primeiro.nome}${motivo ? ` (${motivo})` : ''}`;
}

function abrirAtender() {
    if (atSalvando.size) return mostrarAviso('Aguarde a confirmação do registro em andamento.');
    if (atenderAberto()) guardarRascunhoAtender();
    if (currentTab !== 'opportunities') showTab('opportunities');   // usa os filtros que estão na fila
    atLista = filaDoAtender().map(c => c.id);
    atIdx = 0;
    atConcluidos = 0;
    document.getElementById('atender').hidden = false;
    document.body.style.overflow = 'hidden';
    renderAtender();
    abrirDialogo('atender', 'atFechar');
}

function fecharAtender() {
    if (atSalvando.size) return mostrarAviso('Aguarde a confirmação do registro em andamento.');
    guardarRascunhoAtender();
    document.getElementById('atender').hidden = true;
    fecharDialogo('atender');
    document.body.style.overflow = 'auto';
    dirtyTabs.add('opportunities');
    renderTab(currentTab);
}

function atAtual() {
    return D.conversas.find(x => x.id === atLista[atIdx]) || null;
}

function atMover(passo) {
    if (!atLista.length || atSalvando.has(atAtual()?.id)) return;
    const novo = indiceVizinho(atIdx, passo, atLista.length);
    if (novo === null) return;
    guardarRascunhoAtender();
    atIdx = novo;
    renderAtender();
}

// Registro feito (aqui, na janela completa ou por outra pessoa): quem saiu da fila sai da lista
function atSincronizar(forcar = false) {
    const c = atAtual();
    if (!c || !(isRetomado(c) || c._fechado)) return;
    const editando = atRascunhos.has(c.id) || atResultado || document.activeElement?.closest('#atObs,#atData') || retomadaAberta();
    if (!forcar && (atSalvando.has(c.id) || editando)) return;
    atLista.splice(atIdx, 1);
    if (atIdx >= atLista.length) atIdx = 0;
    renderAtender();
}

function renderAtender() {
    atResultado = null;
    atPasso = 1;   // cada cliente começa pelo passo 1 (celular)
    document.getElementById('atender').dataset.passo = '1';
    alternarTravei(false);
    const corpo = document.getElementById('atCorpo');
    document.getElementById('atender').scrollTop = 0;   // cada cliente começa do topo
    const c = atAtual();
    if (!c) {
        navegacaoAtender();
        corpo.innerHTML = `<div class="at-fim"><h2 id="atNome">${atConcluidos ? 'Atendimentos desta fila registrados' : 'Nenhum cliente neste filtro'}</h2>
            <p>${atConcluidos ? `${atConcluidos} contato(s) registrado(s) nesta sessão. ` : ''}Confira o grupo, a prioridade e a janela em Oportunidades para ver outras pendências.</p>
            <button type="button" class="btn-export" data-at="sair">Voltar ao painel</button></div>`;
        vigiarRegistroAtender();
        return;
    }
    const est = cadencia(c);
    const moto = [c.marca, c.modelo, c.ano].filter(v => v && v !== 'N/I').join(' ') || 'Moto não identificada';
    const msg = mensagemSugerida(c);
    const r = ultimaRetomada(c);
    const raioX = detalhesV3(c, { comMotivo: false });
    const alternativasCredito = alternativasCreditoHTML(c, (c._estoque?.[0] && c._estoque[0].preco) || (c.criterios && c.criterios.orcamento_max));
    const dossie = dossieNoAtendimento(c);
    const ultimo = atIdx === atLista.length - 1;
    // Mesmo esqueleto para todo cliente, nesta ordem: cliente, Resumo, Últimas mensagens, Mensagem sugerida,
    // Contexto e, por último, o registro (em tela cheia ele fica fixo na coluna da direita)
    corpo.innerHTML = `
        ${barraDePassos()}
        <div class="at-principal">
            <section class="at-cartao at-cliente">
                <div class="at-situacao cadencia-${esc(est.estado)}">${esc(est.texto)}</div>
                <div class="at-cabeca">
                    <h2 id="atNome">${esc(c.nome)}</h2>
                    <span class="badge badge-prio-${esc(c.prioridade)}">${esc(PRIORITY_LABELS[c.prioridade] || '—')}</span>
                </div>
                <div class="at-sub">${esc(c.telefone)} • ${esc(shortName(c.vendedor_principal))}${c.cidade_lead ? ' • ' + esc(c.cidade_lead) : ''}</div>
                <div class="at-moto">${ic('moto')} <strong>${esc(moto)}</strong> <span class="badge badge-funnel-${esc(c.funil)}">${esc(FUNNEL_LABELS[c.funil] || c.funil)}</span> ${tagEstoque(c)}</div>
                <div class="at-acoes">
                    <a class="btn-action btn-chatguru" data-action="chatguru" data-id="${esc(c.id)}" href="${esc(chatguruUrl(c.id) || '#')}" target="_blank" rel="noopener">${ic('message')} ${sistemaDaConversa(c.id)} <kbd>O</kbd></a>
                    ${c.whatsapp ? `<a class="btn-action btn-whatsapp" href="${esc(whatsappUrl(c))}" target="_blank" rel="noopener">${ic('phone')} WhatsApp</a>` : ''}
                    ${botaoTelefoneHTML(c)}
                    <button type="button" class="btn-action" data-ficha="${esc(c.id)}">${ic('file-text')} Ficha</button>
                </div>
            </section>
            <section class="at-cartao at-resumo" data-at-passo="1">
                <h3 class="at-secao-titulo">${ic('file-text')} Resumo da conversa</h3>
                <p class="at-bloco">${esc(c.resumo || '—')}</p>
                <p class="at-bloco"><strong>Próximo passo:</strong> ${esc(c.proximo_passo || '—')}</p>
            </section>
            <section class="at-cartao at-ultimas" id="atUltimas" data-at-passo="1">${esqueletoConversa('Carregando as últimas mensagens…')}</section>
            ${msg ? `<section class="at-cartao mensagem-box" data-at-passo="2">
                <div class="mensagem-head"><h3 class="at-secao-titulo">${ic('message')} Mensagem sugerida</h3>
                    <button type="button" class="btn-action" data-at="copiar">${ic('clipboard')} Copiar <kbd>C</kbd></button></div>
                <p class="mensagem-texto">${esc(msg)}</p>
                ${c.ult_msg_cliente_iso ? `<p class="mensagem-nota">${esc(janela24h(c))}</p>` : ''}
            </section>` : ''}
            ${raioX || dossie || alternativasCredito ? `<section class="at-contexto" data-at-passo="1">
                <h3 class="at-secao-titulo">${ic('user')} Contexto do cliente</h3>
                ${dossie}
                ${raioX}
                ${alternativasCredito}
            </section>` : ''}
            ${problemasDoAtender(c)}
        </div>
        <aside class="at-lateral" data-at-passo="3">
            <div class="at-cartao at-registro">
                <h3 class="at-secao-titulo">${ic('check-circle')} O que aconteceu? <span class="at-dica">teclas 1–${atTeclas(c).length}</span></h3>
                <div class="at-resultados">${atTeclas(c).map((k, i) => `<button type="button" class="at-resultado" data-resultado="${k}">
                    <kbd>${i + 1}</kbd> ${ic(RESULTADOS[k].icone)} <span>${esc(RESULTADOS[k].label)}</span></button>`).join('')}</div>
                <div class="at-data" id="atDataBox" hidden>
                    <span id="atDataLabel">Quando?</span>
                    <button type="button" class="btn-secondary" data-dias="1">Amanhã</button>
                    <button type="button" class="btn-secondary" data-dias="3">Em 3 dias</button>
                    <button type="button" class="btn-secondary" data-dias="7">Em 7 dias</button>
                    <input type="date" id="atData" min="${hojeISO()}" aria-label="Outra data">
                </div>
                <div class="at-data at-motivo" id="atMotivoBox" role="group" aria-labelledby="atMotivoLabel" hidden>
                    <span id="atMotivoLabel">Por que perdeu? <span class="at-dica">teclas 1–${GER_MOTIVOS_PERDA.length}</span></span>
                    ${GER_MOTIVOS_PERDA.map(([cod, rotulo], i) => `<button type="button" class="btn-secondary" data-motivo="${cod}"><kbd>${i + 1}</kbd> ${esc(rotulo)}</button>`).join('')}
                </div>
                <input type="text" id="atObs" maxlength="300" enterkeyhint="done" aria-label="Observação (opcional)" value="${esc(atRascunhos.get(c.id) || '')}" placeholder="Observação (opcional): ex.: vai ver com a esposa">
                <p class="form-erro" id="atErro" role="alert" hidden></p>
                ${r ? `<p class="at-ultimo-registro">Último registro: ${esc(descricaoRetomada(r))}</p>` : ''}
            </div>
            ${ultimo ? '<p class="at-ultimo-registro at-fim-fila">Este é o último cliente da fila.</p>'
                : '<button type="button" class="btn-secondary at-pular" data-at="pular">Pular por agora <kbd>J</kbd></button>'}
        </aside>`;
    controlesAtender(atSalvando.has(c.id));
    vigiarRegistroAtender();
    mensagensDe(c.id).then(todas => {
        if (atLista[atIdx] !== c.id) return;
        const msgs = todas.slice(-4);
        const caixa = document.getElementById('atUltimas');
        caixa.innerHTML = msgs.length
            ? `<h3 class="at-secao-titulo">${ic('message')} Últimas mensagens</h3><div class="wa-chat">${conversaWhatsApp(msgs, c)}</div>` : '';
        caixa.hidden = !msgs.length;
    }).catch(() => { const el = document.getElementById('atUltimas'); if (el) el.hidden = true; });
}

function onAtenderClick(e) {
    if (e.target.closest('[data-action]')) return onLeadActionClick(e);   // telefone, ChatGuru
    const passo = e.target.closest('.at-passos [data-passo]');
    if (passo) return irPassoAtender(+passo.dataset.passo);
    const problema = e.target.closest('[data-problema]');
    if (problema) return atProblema(problema.dataset.problema);
    const b = e.target.closest('[data-at], [data-resultado], [data-dias], [data-motivo]');
    if (!b) return;
    if (b.dataset.at === 'sair') return fecharAtender();
    if (b.dataset.at === 'pular') return atMover(1);
    if (b.dataset.at === 'copiar') return copiarMensagemSugerida(atAtual(), b, 'atender');
    if (b.dataset.motivo) return atRegistrar('perdido', null, b.dataset.motivo);
    if (b.dataset.resultado) return atRegistrar(b.dataset.resultado);
    if (b.dataset.dias && atResultado) return atRegistrar(atResultado, somarDias(hojeISO(), +b.dataset.dias));
}

function atTecla(e) {
    if (e.repeat) return;
    const c = atAtual();
    const k = e.key.toLowerCase();
    if (k === 'j' || e.key === 'ArrowRight') return atMover(1);
    if (k === 'k' || e.key === 'ArrowLeft') return atMover(-1);
    if (!c) return;
    if (k === 'c' && mensagemSugerida(c)) return copiarMensagemSugerida(c, document.querySelector('[data-at="copiar"]') || document.createElement('span'), 'atender');
    if (k === 'o') return window.open(chatguruUrl(c.id), '_blank', 'noopener');
    const n = parseInt(e.key, 10);
    // Depois de "Sem interesse", os números escolhem o motivo (a pergunta está aberta na tela)
    if (atResultado === 'perdido' && !document.getElementById('atMotivoBox')?.hidden) {
        if (n >= 1 && n <= GER_MOTIVOS_PERDA.length) atRegistrar('perdido', null, GER_MOTIVOS_PERDA[n - 1][0]);
        return;
    }
    const teclas = atTeclas(c);
    if (n >= 1 && n <= teclas.length) atRegistrar(teclas[n - 1]);
}

// Um clique registra: resultados com prazo padrão salvam na hora; "chamar depois" e "visita" pedem a data;
// "comprou" abre a janela completa (moto, valor e data da venda)
async function atRegistrar(k, proximo, motivo = null) {
    const c = atAtual();
    const o = RESULTADOS[k];
    if (!c || !o || atSalvando.has(c.id)) return;
    guardarRascunhoAtender();
    // "Sem interesse" pergunta o motivo antes de gravar (um toque a mais; é dele que sai a volta do cliente)
    if (k === 'perdido' && !motivo) {
        atResultado = k;
        document.getElementById('atDataBox').hidden = true;
        document.getElementById('atMotivoBox').hidden = false;
        document.querySelectorAll('.at-resultado').forEach(b => b.classList.toggle('escolhido', b.dataset.resultado === k));
        document.querySelector('#atMotivoBox [data-motivo]')?.focus();
        return;
    }
    if (k !== 'perdido') document.getElementById('atMotivoBox').hidden = true;
    if (k === 'comprou') {
        abrirRetomada(c.id);
        const radio = document.querySelector('#rOpcoes input[value="comprou"]');
        if (radio) { radio.checked = true; aoEscolherResultado(); }
        document.getElementById('rObs').value = document.getElementById('atObs').value;
        return;
    }
    if (o.data && !proximo) {
        atResultado = k;
        document.getElementById('atDataBox').hidden = false;
        document.getElementById('atDataLabel').textContent = o.data + ':';
        document.querySelectorAll('.at-resultado').forEach(b => b.classList.toggle('escolhido', b.dataset.resultado === k));
        return;
    }
    const proximoEm = o.encerra ? null : (proximo || (o.prazo ? somarDias(hojeISO(), o.prazo) : null));
    atSalvando.add(c.id);
    controlesAtender(true);
    avisoDoAtender('Salvando registro…');
    try {
        await gravarRetomada(c, { resultado: k, proximo_em: proximoEm, obs: document.getElementById('atObs').value.trim(), ...(motivo ? { motivo } : {}) });
        atRascunhos.delete(c.id);
        document.getElementById('atObs').value = '';
        atConcluidos++;
        mostrarAviso(`${c.nome}: ${rotuloResultado({ resultado: k, motivo }).toLowerCase()}${proximoEm ? ` • volta em ${formatDia(proximoEm)}` : ''}`,
            { id: `retomada-${c.id}`, acao: { rotulo: 'Desfazer', fazer: () => voltarRetomada(c) } });
        aoMudarRegistros();   // tira o cliente da lista e mostra o próximo (atSincronizar)
        if (atAtual()?.id === c.id) atSincronizar(true);
        const titulo = document.getElementById('atNome');
        titulo.tabIndex = -1; titulo.focus();
    } catch (err) {
        avisoDoAtender(err.message);
    } finally {
        atSalvando.delete(c.id);
        controlesAtender(false);
    }
}

// "Salvando…" e o erro da gravação no Atender, sempre à vista. No celular o aviso ficava abaixo da borda da tela:
// o vendedor tocava o botão no meio da tela e não via que não tinha salvado (revisão do celular, 2026-11-04)
function avisoDoAtender(texto) {
    const erro = document.getElementById('atErro');
    if (!erro) return;
    erro.textContent = texto;
    erro.hidden = false;
    erro.scrollIntoView({ block: 'nearest', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
}

// Celular e tablet (uma coluna): o "O que aconteceu?" fica no fim do cliente, a mais de uma tela do topo. O botão fixo
// leva até ele e some quando ele aparece (revisão do celular, 2026-11-04). No computador a coluna da direita já está
// à vista e o CSS esconde o botão
let atObservador = null;
function vigiarRegistroAtender() {
    const botao = document.getElementById('atIrRegistro');
    const alvo = document.querySelector('#atCorpo .at-registro');
    if (atObservador) { atObservador.disconnect(); atObservador = null; }
    // Celular (Atender em passos): o botão leva ao próximo passo e some no passo 3, onde o registro já está à vista
    const passos = !!alvo && atEmPassos();
    document.getElementById('atTravei').hidden = !passos;
    if (passos) {
        const p = PASSOS_ATENDER[atPasso - 1];
        botao.innerHTML = p.botao ? `${esc(p.botao)} ${ic('chevron-right')}` : '';
        botao.hidden = !p.botao;
        return;
    }
    botao.innerHTML = `${ic('check-circle')} O que aconteceu?`;
    botao.hidden = !alvo;
    if (!alvo || !('IntersectionObserver' in window)) return;
    atObservador = new IntersectionObserver(([e]) => { botao.hidden = e.isIntersecting; }, { root: document.getElementById('atender') });
    atObservador.observe(alvo);
}
