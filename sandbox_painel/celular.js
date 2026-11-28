// Telas do celular (spec 019, frente D): Hoje, fila por dia, Atender em passos e o "por que" das motos.
// Parte do painel que saiu do app.js (spec 019, frente H), sem mudar nada: script clássico no mesmo escopo global,
// carregado depois do app.js (ordem no index.html). Usa a base do app.js; as telas são desenhadas depois do DOMContentLoaded.

// ═══════════════════════════════════════════════
// CELULAR (spec 019, frente D): Hoje, fila por dia, Atender em passos e o "por que" das motos da ficha.
// O CSS (style.css, seção 20) só mostra estas partes até 768 px; no computador nada muda. Visual de referência do dono
// (08/11): uma cor de atenção só para "precisa de ação", seleção e botão principal em preto, número herói, rótulo
// curto em caixa alta e a conta à vista ("por que"). Gestos em gestos.js (sempre atalho de um botão daqui).
// ═══════════════════════════════════════════════

// Retomadas marcadas por dia, de `inicio` (hoje, ou o 1º dia da semana escolhida na fila por dia) até `dias` dias
// depois: quem tem a próxima conversa combinada. A atrasada (data antes de hoje e o cliente ainda não escreveu) entra
// no dia de hoje, primeiro. Resultado que encerra (comprou, perdido...) não volta, mesmo com data.
function agendaRetomadas(conversas, { hoje, inicio = hoje, dias = 7, registro, encerra }) {
    const lista = [];
    for (let i = 0; i < dias; i++) lista.push({ dia: somarDias(inicio, i), itens: [] });
    const porDia = new Map(lista.map(d => [d.dia, d]));
    const fim = lista[lista.length - 1].dia;
    let total = 0, atrasadas = 0;
    for (const c of conversas) {
        const r = registro(c);
        if (!r || !r.proximo_em || encerra(r)) continue;
        let dia = String(r.proximo_em).slice(0, 10);
        const atrasada = dia < hoje;
        if (atrasada) {
            if (inicio !== hoje) continue;
            dia = hoje;
        }
        if (dia < inicio || dia > fim || !porDia.has(dia)) continue;
        porDia.get(dia).itens.push({ c, r, atrasada });
        total++;
        if (atrasada) atrasadas++;
    }
    lista.forEach(d => d.itens.sort((a, b) => (b.atrasada - a.atrasada)
        || String(a.r.proximo_em).localeCompare(String(b.r.proximo_em)) || String(a.c.nome).localeCompare(String(b.c.nome), 'pt-BR')));
    return { dias: lista, total, atrasadas };
}

// Iniciais no lugar de foto (o painel não mostra foto de cliente): a 1ª letra do primeiro e do último nome, inteira
// (com acento ou composta). Lead sem nome com letra (só o número) fica com "#", e não com uma inicial inventada.
function iniciaisDoNome(nome) {
    const palavras = String(nome || '').split(/\s+/).filter(p => /\p{L}/u.test(p));
    if (!palavras.length) return '#';
    const letra = p => {
        const resto = p.slice(p.search(/\p{L}/u));
        const g = typeof Intl !== 'undefined' && Intl.Segmenter
            ? [...new Intl.Segmenter('pt-BR', { granularity: 'grapheme' }).segment(resto)][0].segment : resto[0];
        return g.toLocaleUpperCase('pt-BR');
    };
    return palavras.length === 1 ? letra(palavras[0]) : letra(palavras[0]) + letra(palavras[palavras.length - 1]);
}

// O "por que" de cada moto da ficha (a conta à vista): é a que o cliente pediu, ou o que a aproxima do que ele quer
// (a regra de alternativasEstoque: categoria, marca, ano e o que ele disse que pode pagar)
function porqueAlternativa(c, it) {
    if ((c._estoque || []).includes(it)) return 'É a moto que o cliente pediu';
    const partes = [];
    if (it.marca && c.marca && String(it.marca).toUpperCase() === String(c.marca).toUpperCase()) partes.push('Mesma marca');
    if (c.categoria && c.categoria !== 'Não identificada' && it._categoria === c.categoria) partes.push(`Mesma categoria (${c.categoria})`);
    const ano = parseInt((String(c.ano || '').match(/(19|20)\d{2}/) || [])[0], 10) || null;
    if (ano && it.ano_modelo) partes.push(it.ano_modelo === ano ? 'mesmo ano' : `ano ${it.ano_modelo} (pediu ${ano})`);
    const orc = c.criterios && c.criterios.orcamento_max;
    if (orc && it.preco) {
        const dif = Math.round(it.preco - orc);
        partes.push(dif === 0 ? 'no limite do que pode pagar' : `R$ ${fmt(Math.abs(dif))} ${dif < 0 ? 'abaixo' : 'acima'} do que pode pagar`);
    }
    return partes.length ? partes.join(' · ') : 'Do estoque de agora';
}

const celular = () => matchMedia('(max-width: 768px)').matches;
const diaDaSemanaCurto = dia => new Date(dia + 'T12:00:00').toLocaleDateString('pt-BR', { weekday: 'short' }).replace('.', '').toUpperCase();
const diaDoMes = dia => String(+dia.slice(8, 10));
const encerraRetomada = r => !!RESULTADOS[r.resultado]?.encerra;
function agendaDaFila(inicio = hojeISO()) {
    return agendaRetomadas(filaRows(), { hoje: hojeISO(), inicio, dias: 7, registro: retomadaAtiva, encerra: encerraRetomada });
}

// Hoje: o número herói é a "Fila de hoje" (os 4 grupos do cartão Tarefas, o mesmo número do botão Atender), a faixa
// mostra as retomadas dos próximos 7 dias e os cartões de atenção abrem exatamente os clientes que contam
function renderHojeCelular(tarefas, janelaFila) {
    const el = document.getElementById('celHoje');
    if (!el) return;
    const { paraHoje, feitasHoje, quentes, followups, plantao, match } = tarefas;
    const rotuloJanela = janelaFila ? `parados até ${janelaFila} dias` : 'de qualquer data';
    const ag = agendaDaFila();
    const hoje = hojeISO();
    const cartoes = [
        { n: quentes, nome: 'Esperando resposta', icone: 'flame', porque: 'escreveram no horário da loja', grupo: 'aguardando', ids: tarefas.itens.quentes },
        { n: followups, nome: 'Retomar hoje', icone: 'repeat', porque: 'marcados para hoje ou atrasados', grupo: 'followups', ids: tarefas.itens.followups },
        { n: plantao, nome: 'Fora do horário', icone: 'moon', porque: 'chegaram com a loja fechada', grupo: 'aguardando', ids: tarefas.itens.plantao },
        { n: match, nome: 'Moto que procuravam', icone: 'moto', porque: 'entrou no estoque', grupo: 'chegou', ids: tarefas.itens.match },
    ];
    el.innerHTML = `
        <div class="cel-hoje-topo">
            <p class="cel-rotulo">Fila de hoje</p>
            <span class="cel-pilula">${ic('check-circle')} ${comPlural(feitasHoje, 'feita', 'feitas')}</span>
        </div>
        <p class="cel-heroi"><span class="cel-heroi-num" id="celHojeNumero">${fmt(paraHoje)}</span> <span class="cel-heroi-unid">${paraHoje === 1 ? 'cliente' : 'clientes'}</span></p>
        <p class="cel-porque">Prioridade alta e média, ${esc(rotuloJanela)}: quem espera resposta, as retomadas do dia, quem escreveu com a loja fechada e quem procurava a moto que chegou.</p>
        <button type="button" class="cel-botao" id="celHojeAtender">${paraHoje ? `${ic('play')} Atender a fila` : `${ic('list')} Ver a fila`}</button>
        <div class="cel-semana" id="celSemana" role="group" aria-label="Retomadas marcadas nos próximos 7 dias">
            ${ag.dias.map(d => {
                const n = d.itens.length, atrasada = d.itens.some(x => x.atrasada);
                const rotulo = `${d.dia === hoje ? 'Hoje, ' : ''}${new Date(d.dia + 'T12:00:00').toLocaleDateString('pt-BR', { weekday: 'long', day: 'numeric' })}: ${n ? comPlural(n, 'retomada', 'retomadas') : 'nada marcado'}${atrasada ? ' (com atrasada)' : ''}`;
                return `<button type="button" class="cel-dia${n ? ' tem' : ''}${atrasada ? ' atrasada' : ''}" data-dia="${d.dia}" data-n="${n}"${d.dia === hoje ? ' aria-current="date"' : ''} aria-label="${esc(rotulo)}">
                    <span class="cel-dia-sem">${esc(diaDaSemanaCurto(d.dia))}</span><span class="cel-dia-num">${diaDoMes(d.dia)}</span>
                    <span class="cel-dia-pontos" aria-hidden="true">${'<i></i>'.repeat(Math.min(n, 3))}</span>
                </button>`;
            }).join('')}
        </div>
        <p class="cel-porque" id="celSemanaResumo">${ag.total ? `${comPlural(ag.total, 'retomada', 'retomadas')} nos próximos 7 dias` : 'Nenhuma retomada marcada nos próximos 7 dias'}${ag.atrasadas ? ` · ${comPlural(ag.atrasadas, 'atrasada', 'atrasadas')}` : ''}. Toque num dia para ver quem é.</p>
        <p class="cel-rotulo cel-rotulo-secao">Precisa de você</p>
        <div class="cel-atencoes">
            ${cartoes.map((k, i) => `<button type="button" class="cel-atencao${k.n ? ' precisa' : ''}" data-n="${k.n}" data-cel-atencao="${i}">
                <span class="cel-atencao-topo"><span class="cel-atencao-icone">${ic(k.icone)}</span>${k.n ? '<span class="cel-selo-acao">agir</span>' : ''}</span>
                <span class="cel-atencao-num">${fmt(k.n)}</span>
                <span class="cel-atencao-nome">${esc(k.nome)}</span>
                <span class="cel-atencao-porque">${k.n ? esc(k.porque) : 'Nada agora'}</span>
            </button>`).join('')}
        </div>`;
    const abrirGrupo = (grupo, ids) => {
        showTab('opportunities');
        document.getElementById('oppJanela').value = janelaFila;
        document.getElementById('oppBusca').value = '';
        aplicarFiltroFila(grupo, 'alta,media', ids ? ids.map(c => c.id) : null);
    };
    document.getElementById('celHojeAtender').addEventListener('click', () => {
        abrirGrupo('fila_hoje', null);
        if (paraHoje) abrirAtender();
    });
    el.querySelectorAll('[data-cel-atencao]').forEach(b => b.addEventListener('click', () => {
        const k = cartoes[+b.dataset.celAtencao];
        abrirGrupo(k.grupo, k.ids);
    }));
    el.querySelectorAll('.cel-dia').forEach(b => b.addEventListener('click', () => abrirAgendaCelular(b.dataset.dia)));
}

// Fila por dia: a semana das retomadas, um dia por linha (como uma agenda), com ‹ › para as semanas seguintes. Fica
// atrás do "Por dia" da fila; "Lista" volta à lista de sempre
let celModoFila = 'lista', celSemana = 0, celAgendaIds = [];
const CEL_SEMANAS = 8;
function definirModoFila(modo) {
    celModoFila = modo === 'agenda' ? 'agenda' : 'lista';
    document.getElementById('visaoFila').classList.toggle('modo-agenda', celModoFila === 'agenda');
    document.querySelectorAll('#celFilaModo [data-cel-modo]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.celModo === celModoFila)));
    if (celModoFila === 'agenda') renderAgendaCelular();
}
function renderAgendaCelular() {
    const el = document.getElementById('celAgenda');
    if (!el) return;
    const hoje = hojeISO(), inicio = somarDias(hoje, celSemana * 7);
    const ag = agendaDaFila(inicio);
    celAgendaIds = ag.dias.flatMap(d => d.itens.map(x => x.c.id));
    const fim = ag.dias[ag.dias.length - 1].dia;
    const mes = dia => new Date(dia + 'T12:00:00').toLocaleDateString('pt-BR', { month: 'short' }).replace('.', '');
    const titulo = `${diaDoMes(inicio)}${mes(inicio) !== mes(fim) ? ' ' + mes(inicio) : ''} – ${diaDoMes(fim)} ${mes(fim)}`;
    el.innerHTML = `
        <div class="agenda-topo">
            <div><p class="cel-rotulo">${celSemana ? 'Retomadas' : 'Retomadas desta semana'}</p><h2 class="agenda-titulo" id="celAgendaTitulo">${esc(titulo)}</h2></div>
            <div class="agenda-nav">
                <button type="button" class="btn-tool btn-icone" id="celAgendaAnterior" aria-label="Semana anterior"${celSemana === 0 ? ' disabled' : ''}>${ic('chevron-left')}</button>
                <button type="button" class="btn-tool btn-icone" id="celAgendaProxima" aria-label="Semana seguinte"${celSemana >= CEL_SEMANAS ? ' disabled' : ''}>${ic('chevron-right')}</button>
            </div>
        </div>
        <ol class="agenda-lista">${ag.dias.map(d => `<li class="agenda-dia${d.itens.length ? ' tem' : ''}${d.itens.some(x => x.atrasada) ? ' atrasada' : ''}" data-dia="${d.dia}">
            <span class="agenda-data"${d.dia === hoje ? ' aria-current="date"' : ''}><span class="agenda-sem">${esc(diaDaSemanaCurto(d.dia))}</span><span class="agenda-num">${diaDoMes(d.dia)}</span></span>
            <div class="agenda-itens">${d.itens.length ? d.itens.map(x => {
                const moto = [x.c.marca, x.c.modelo].filter(v => v && v !== 'N/I').join(' ') || 'moto não identificada';
                return `<button type="button" class="agenda-item" data-ficha="${esc(x.c.id)}">
                    <span class="agenda-avatar" aria-hidden="true">${esc(iniciaisDoNome(x.c.nome))}</span>
                    <span class="agenda-texto"><span class="agenda-nome">${esc(x.c.nome)}</span><span class="agenda-sub">${esc(moto)} · ${esc(RESULTADOS[x.r.resultado]?.label || '')}</span></span>
                    ${x.atrasada ? `<span class="cel-selo-acao">atrasada</span>` : ''}
                </button>`;
            }).join('') : '<p class="agenda-vazio">Nada marcado</p>'}</div>
        </li>`).join('')}</ol>
        <p class="cel-porque agenda-resumo" id="celAgendaResumo">${ag.total ? comPlural(ag.total, 'retomada', 'retomadas') + (celSemana ? ' nesta semana' : ' até ' + formatDia(fim).slice(0, 5)) : 'Nenhuma retomada nesta semana'}${ag.atrasadas ? ` · ${comPlural(ag.atrasadas, 'atrasada', 'atrasadas')}` : ''}. A retomada volta para a fila no dia marcado.</p>`;
    document.getElementById('celAgendaAnterior').addEventListener('click', () => { celSemana = Math.max(0, celSemana - 1); renderAgendaCelular(); });
    document.getElementById('celAgendaProxima').addEventListener('click', () => { celSemana = Math.min(CEL_SEMANAS, celSemana + 1); renderAgendaCelular(); });
}
function abrirAgendaCelular(dia) {
    showTab('opportunities');
    revelarVisao(document.getElementById('celAgenda'));
    celSemana = Math.max(0, Math.min(CEL_SEMANAS, Math.floor(diasEntre(hojeISO(), dia) / 7)));
    definirModoFila('agenda');
    const linha = document.querySelector(`#celAgenda .agenda-dia[data-dia="${CSS.escape(dia)}"]`);
    if (linha) {
        linha.classList.add('foco');
        linha.scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
        setTimeout(() => linha.classList.remove('foco'), 1600);
    }
}
function atualizarModoFilaCelular() {
    const n = agendaDaFila().total;
    const contagem = document.querySelector('#celFilaModo .cel-contagem');
    if (contagem) contagem.textContent = n ? fmt(n) : '';
    if (celModoFila === 'agenda') renderAgendaCelular();
}
// Atender em passos (celular): 1 ler o resumo, 2 responder, 3 registrar. O CSS mostra só a parte do passo
// (#atender[data-passo] e data-at-passo) e o cliente fica sempre em cima; no computador tudo continua junto.
// Nada daqui grava: o registro continua só nos botões do passo 3
const PASSOS_ATENDER = [
    { n: 1, nome: 'Ler', botao: 'Próximo: responder' },
    { n: 2, nome: 'Responder', botao: 'Próximo: registrar' },
    { n: 3, nome: 'Registrar', botao: '' },
];
let atPasso = 1;
const atEmPassos = () => celular();
function barraDePassos() {
    return `<nav class="at-passos" aria-label="Passos do atendimento">${PASSOS_ATENDER.map(p => `<button type="button" data-passo="${p.n}"${p.n === 1 ? ' aria-current="step"' : ''}>`
        + `<span class="at-passo-barra" aria-hidden="true"></span><span>${p.n} · ${p.nome}</span></button>`).join('')}</nav>`;
}
function irPassoAtender(n) {
    atPasso = Math.min(3, Math.max(1, n));
    document.getElementById('atender').dataset.passo = String(atPasso);
    document.querySelectorAll('#atCorpo .at-passos [data-passo]').forEach(b => {
        const k = +b.dataset.passo;
        b.classList.toggle('feito', k < atPasso);
        if (k === atPasso) b.setAttribute('aria-current', 'step'); else b.removeAttribute('aria-current');
    });
    alternarTravei(false);
    vigiarRegistroAtender();
    document.getElementById('atender').scrollTop = 0;
}
// Problemas comuns do passo 2: levam à resposta certa do passo 3, já marcada (sem gravar), ou à ficha
const PROBLEMAS_ATENDER = {
    sem_resposta: { rotulo: 'Não responde', resultado: 'tentativa' },
    depois: { rotulo: 'Pediu para chamar depois', resultado: 'retorno' },
    credito: { rotulo: 'Crédito negado', resultado: 'fin_negado' },
    outras: { rotulo: 'Quer ver outras motos', ficha: 'mEstoqueBox' },
};
function problemasDoAtender(c) {
    const temMotos = c._estoque.length > 1 || alternativasEstoque(c).length > 0;
    const itens = Object.entries(PROBLEMAS_ATENDER).filter(([k]) => k !== 'outras' || temMotos);
    return `<section class="at-cartao at-problemas" data-at-passo="2">
        <p class="cel-rotulo">Problemas comuns</p>
        <div class="at-problemas-lista">${itens.map(([k, p]) => `<button type="button" data-problema="${k}">${esc(p.rotulo)}</button>`).join('')}</div>
        <p class="cel-porque">Responda pelo ${sistemaDaConversa(c.id)} ou pelo WhatsApp (botões lá em cima). O atalho só leva à resposta certa no passo 3: nada é gravado sem você tocar nela.</p>
    </section>`;
}
function atProblema(k) {
    const c = atAtual(), p = PROBLEMAS_ATENDER[k];
    if (!c || !p) return;
    if (p.ficha) {
        openLeadModal(c.id);
        document.getElementById(p.ficha)?.scrollIntoView({ block: 'start' });
        return;
    }
    irPassoAtender(3);
    document.querySelectorAll('#atCorpo .at-resultado').forEach(b => b.classList.toggle('sugerido', b.dataset.resultado === p.resultado));
    if (RESULTADOS[p.resultado]?.data) atRegistrar(p.resultado);   // só abre a escolha da data; grava quando a data é escolhida
    document.querySelector(`#atCorpo .at-resultado[data-resultado="${p.resultado}"]`)?.focus({ preventScroll: true });
}
function alternarTravei(abrir) {
    const painel = document.getElementById('atTraveiPainel');
    if (!painel) return;
    const aberto = abrir ?? painel.hidden;
    painel.hidden = !aberto;
    document.getElementById('atTravei').setAttribute('aria-expanded', String(aberto));
    if (aberto) {
        painel.querySelector('[data-travei="pular"]').hidden = indiceVizinho(atIdx, 1, atLista.length) === null;
        painel.querySelector('button:not([hidden])')?.focus();
    }
}
function onTraveiClick(e) {
    const b = e.target.closest('[data-travei]');
    if (!b) return;
    const c = atAtual();
    alternarTravei(false);
    if (b.dataset.travei === 'ficha' && c) openLeadModal(c.id);
    else if (b.dataset.travei === 'passo1') irPassoAtender(1);
    else if (b.dataset.travei === 'pular') atMover(1);
    else if (b.dataset.travei === 'sair') fecharAtender();
    else document.getElementById('atTravei').focus();
}

// Card da fila (gesto atrás da chave Gestos.chaves.cardDaFila, gestos.js): "Chamei, sem resposta" grava e mostra o aviso
// com Desfazer, o mesmo do registro pela janela (voltarRetomada). Sem o aviso (toast, frente C) não faz nada: um toque
// errado ficaria sem volta
async function registrarSemResposta(id) {
    const c = D.conversas.find(x => x.id === id);
    if (!c || typeof window.toast !== 'function') return;
    try {
        await gravarRetomada(c, { resultado: 'tentativa', proximo_em: somarDias(hojeISO(), RESULTADOS.tentativa.prazo), obs: '' });
        aoMudarRegistros();
        mostrarAviso(`${c.nome}: chamei, ainda sem resposta`,
            { id: `retomada-${c.id}`, acao: { rotulo: 'Desfazer', fazer: () => voltarRetomada(c) } });
    } catch (err) {
        mostrarAviso(`Não foi possível registrar: ${String(err.message).replace(/\.$/, '')}.`, { id: `retomada-${c.id}`, tipo: 'erro' });
    }
}
window.registrarSemResposta = registrarSemResposta;

function initCelular() {
    document.getElementById('atTravei').addEventListener('click', () => alternarTravei());
    document.getElementById('atTraveiPainel').addEventListener('click', onTraveiClick);
    // Girou o tablet ou mudou a janela de tamanho com o Atender aberto: os passos entram ou saem
    matchMedia('(max-width: 768px)').addEventListener('change', () => { if (atenderAberto()) vigiarRegistroAtender(); });
    document.getElementById('celFilaModo')?.addEventListener('click', e => {
        const b = e.target.closest('[data-cel-modo]');
        if (b) definirModoFila(b.dataset.celModo);
    });
}
