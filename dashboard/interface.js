/* Interações locais de interface; nenhuma operação de IA. */

// Ícone do sprite de index.html (#i-nome). Único jeito de pôr ícone na tela: nada de emoji como ícone.
function ic(nome, extra = '') {
    return `<svg class="ic${extra ? ' ' + extra : ''}" aria-hidden="true"><use href="#i-${nome}"/></svg>`;
}
// ── Avisos (toast) com Desfazer, em JS puro (spec 019 C: o comportamento do Sonner, sem a biblioteca) ──
// toast(texto, { id, acao: { rotulo, fazer }, tipo: 'erro', duracao }) devolve o id. Regras:
// - até 3 na tela: o 4º tira o mais antigo; cada um some em 4 s (erro em 6 s, para dar tempo de ler);
// - o relógio para com a aba escondida e com o mouse ou o foco em cima dos avisos;
// - o mesmo id atualiza o aviso que já está na tela (texto e ação), sem entrar de novo, e o relógio recomeça;
// - entra pela borda de baixo e sai pela mesma borda; deslizar para o lado ou para baixo fecha (toque);
// - ação e fechar são <button> de verdade; Alt+T leva o foco aos avisos; o leitor de tela ouve pelo aria-live.
// O botão "Desfazer" substitui o confirm() das ações que dá para desfazer (desfazer venda, registrar retomada).
const TOAST_MAX = 3, TOAST_DURACAO = 4000, TOAST_DURACAO_ERRO = 6000;
const toastsVivos = new Map();   // id → { el, restante, inicio, timer, saindo }
let toastSeq = 0, toastPausa = { aba: false, mouse: false, foco: false };

function toastPausado() { return toastPausa.aba || toastPausa.mouse || toastPausa.foco; }

function toastArmar(t) {
    clearTimeout(t.timer);
    t.timer = null;
    if (t.saindo || toastPausado() || !(t.restante > 0)) return;
    t.inicio = performance.now();
    t.timer = setTimeout(() => fecharToast(t.id), t.restante);
}

function toastPausar(motivo, pausar) {
    const antes = toastPausado();
    toastPausa[motivo] = pausar;
    const depois = toastPausado();
    if (antes === depois) return;
    toastsVivos.forEach(t => {
        if (depois) {
            if (t.timer) t.restante = Math.max(0, t.restante - (performance.now() - t.inicio));
            clearTimeout(t.timer);
            t.timer = null;
        } else toastArmar(t);
    });
}

// Os avisos que ficam deslizam para o lugar novo quando um entra ou sai (FLIP com WAAPI: só translate, curva e duração dos tokens),
// em vez de pular de uma vez. Com movimento reduzido, trocam de lugar sem deslizar.
function toastsDeslizam(mudanca) {
    const regiao = document.getElementById('aviso');
    const reduzido = matchMedia('(prefers-reduced-motion: reduce)').matches;
    const antes = reduzido || !regiao ? null : new Map([...regiao.children].map(el => [el, el.getBoundingClientRect().top]));
    mudanca();
    if (!antes) return;
    const tokens = getComputedStyle(document.documentElement);
    const curva = tokens.getPropertyValue('--ease-out').trim() || 'ease-out';
    const duracao = parseFloat(tokens.getPropertyValue('--dur-menu')) || 200;
    antes.forEach((topo, el) => {
        if (!el.isConnected || el.classList.contains('toast-saindo') || el.classList.contains('toast-arrastando')) return;
        const dy = topo - el.getBoundingClientRect().top;
        if (Math.abs(dy) > 1) el.animate([{ translate: `0 ${dy}px` }, { translate: '0 0' }], { duration: duracao, easing: curva });
    });
}

function regiaoToasts() {
    const regiao = document.getElementById('aviso');
    if (regiao && !regiao.dataset.pronto) {
        regiao.dataset.pronto = '1';
        regiao.addEventListener('mouseenter', () => { if (matchMedia('(hover: hover)').matches) toastPausar('mouse', true); });
        regiao.addEventListener('mouseleave', () => toastPausar('mouse', false));
        regiao.addEventListener('focusin', () => toastPausar('foco', true));
        regiao.addEventListener('focusout', e => { if (!regiao.contains(e.relatedTarget)) toastPausar('foco', false); });
        document.addEventListener('visibilitychange', () => toastPausar('aba', document.hidden));
        document.addEventListener('keydown', e => {
            if (!e.altKey || e.ctrlKey || e.metaKey || (e.key || '').toLowerCase() !== 't') return;
            const alvo = regiao.querySelector('.toast:not(.toast-saindo) button');
            if (alvo) { e.preventDefault(); alvo.focus(); }
        });
    }
    return regiao;
}

function toast(texto, { id, acao = null, tipo = '', duracao } = {}) {
    const regiao = regiaoToasts();
    if (!regiao) return null;
    id = String(id || `aviso-${++toastSeq}`);
    let t = toastsVivos.get(id);
    if (t && t.saindo) { t.el.remove(); toastsVivos.delete(id); t = null; }
    if (!t) {
        const el = document.createElement('li');
        el.className = 'toast';
        el.dataset.toastId = id;
        el.innerHTML = '<p class="toast-texto"></p><span class="toast-acoes"></span>'
            + `<button type="button" class="toast-fechar" aria-label="Fechar aviso">${ic('x')}</button>`;
        t = { id, el, restante: 0, inicio: 0, timer: null, saindo: false };
        toastsVivos.set(id, t);
        el.querySelector('.toast-fechar').addEventListener('click', () => fecharToast(id));
        arrastarParaFechar(t);
        toastsDeslizam(() => regiao.appendChild(el));
        const vivos = [...toastsVivos.values()].filter(x => !x.saindo);
        if (vivos.length > TOAST_MAX) fecharToast(vivos[0].id);
    }
    t.el.classList.toggle('toast-erro', tipo === 'erro');
    t.el.querySelector('.toast-texto').textContent = texto;
    const acoes = t.el.querySelector('.toast-acoes');
    acoes.textContent = '';
    if (acao && acao.rotulo && typeof acao.fazer === 'function') {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'toast-acao';
        b.textContent = acao.rotulo;
        b.addEventListener('click', () => { fecharToast(id); acao.fazer(); });
        acoes.appendChild(b);
    }
    regiao.hidden = false;
    // Leitor de tela: uma região sempre presente (a lista de avisos aparece e some, e o anúncio se perderia)
    const leitor = document.getElementById(tipo === 'erro' ? 'avisoLeitorUrgente' : 'avisoLeitor');
    if (leitor) { leitor.textContent = ''; setTimeout(() => { leitor.textContent = texto + (acao && acao.rotulo ? `. ${acao.rotulo}: Alt+T` : ''); }, 30); }
    t.restante = duracao || (tipo === 'erro' ? TOAST_DURACAO_ERRO : TOAST_DURACAO);
    toastArmar(t);
    return id;
}

// Sai pela mesma borda por onde entrou (a de baixo); arrastado, sai para o lado do arraste
function fecharToast(id, saida = '') {
    const t = toastsVivos.get(String(id));
    if (!t || t.saindo) return;
    t.saindo = true;
    clearTimeout(t.timer);
    const el = t.el;
    if (saida) el.style.setProperty('--toast-saida', saida);
    el.classList.add('toast-saindo');
    let feito = false;
    const tirar = () => {
        if (feito) return;
        feito = true;
        toastsDeslizam(() => el.remove());
        if (toastsVivos.get(t.id) === t) toastsVivos.delete(t.id);
        const regiao = document.getElementById('aviso');
        if (regiao && ![...toastsVivos.values()].some(x => !x.saindo)) {
            toastPausar('foco', false);
            toastPausar('mouse', false);
            if (!regiao.querySelector('.toast')) regiao.hidden = true;
        }
    };
    el.addEventListener('transitionend', e => { if (e.target === el && e.propertyName === 'opacity') tirar(); });
    setTimeout(tirar, 400);   // movimento reduzido ou aba escondida: a transição pode não terminar
}

// Deslizar fecha (só toque e caneta: o mouse tem o botão de fechar). Rastreia 1:1, decide a direção depois de
// 10 px e fecha passando de 45 px ou com um movimento rápido; senão volta ao lugar
function arrastarParaFechar(t) {
    const el = t.el;
    let g = null;
    el.addEventListener('pointerdown', e => {
        if (g || e.pointerType === 'mouse' || e.target.closest('button, a') || t.saindo) return;   // 2º dedo não rouba
        g = { id: e.pointerId, x0: e.clientX, y0: e.clientY, t0: performance.now(), eixo: '' };
    });
    el.addEventListener('pointermove', e => {
        if (!g || e.pointerId !== g.id) return;
        const dx = e.clientX - g.x0, dy = e.clientY - g.y0;
        if (!g.eixo) {
            if (Math.hypot(dx, dy) < 10) return;
            g.eixo = Math.abs(dx) > Math.abs(dy) ? 'x' : (dy > 0 ? 'y' : '');
            if (!g.eixo) { g = null; return; }
            try { el.setPointerCapture(e.pointerId); } catch (erro) { /* ponteiro já solto */ }
            el.classList.add('toast-arrastando');
            toastPausar('foco', true);
        }
        // Para cima não fecha: atrito crescente em vez de parede
        g.d = g.eixo === 'x' ? dx : (dy >= 0 ? dy : -Math.sqrt(-dy) * 2);
        el.style.transform = g.eixo === 'x' ? `translateX(${g.d}px)` : `translateY(${g.d}px)`;
    });
    const soltar = e => {
        if (!g || e.pointerId !== g.id) return;
        const a = g; g = null;
        if (!a.eixo) return;
        el.classList.remove('toast-arrastando');
        toastPausar('foco', false);
        const rapido = Math.abs(a.d || 0) / Math.max(1, performance.now() - a.t0) > 0.11;
        if (e.type === 'pointerup' && (a.d || 0) * (a.eixo === 'y' ? 1 : Math.sign(a.d || 0)) > 0 && (Math.abs(a.d || 0) > 45 || rapido)) {
            el.style.transform = '';
            fecharToast(t.id, a.eixo === 'x' ? `translateX(${a.d > 0 ? '' : '-'}110%)` : 'translateY(100%)');
        } else el.style.transform = '';
    };
    el.addEventListener('pointerup', soltar);
    el.addEventListener('pointercancel', soltar);
}

// Esqueleto da conversa (spec 019 C): balões no lugar das mensagens enquanto elas chegam. Só aparece depois de ~300 ms
// (o CSS espera): conversa que já estava guardada não pisca. O leitor de tela ouve o texto escondido.
function esqueletoConversa(titulo = 'Carregando a conversa…') {
    const baloes = ['entra', 'sai', 'entra', 'sai', 'entra'].map((lado, i) =>
        `<span class="esqueleto esqueleto-balao esqueleto-balao-${lado}${i === 3 ? ' esqueleto-balao-curto' : ''}"></span>`).join('');
    return `<div class="esqueleto-conversa" role="status"><span class="sr-only">${esc(titulo)}</span><div aria-hidden="true">${baloes}</div></div>`;
}

const dialogosAtivos = [], origemDialogos = new Map();
let estadoConexao = location.protocol.startsWith('http') ? 'conectando' : 'local';
function definirConexao(estado) {
    estadoConexao = estado;
    const nomes = { conectando: 'Conectando ao painel…', compartilhado: 'Conectado • registros compartilhados com o time',
        local: 'Somente neste navegador • registros não compartilhados', offline: 'Sem conexão • gravações indisponíveis',
        expirada: 'Sessão encerrada • entre novamente para salvar' };
    document.getElementById('connectionState').textContent = nomes[estado];
    document.querySelector('.operation-strip').dataset.state = ['offline', 'expirada'].includes(estado) ? 'erro' : estado;
    document.getElementById('btnReconectar').hidden = !['offline','expirada'].includes(estado);
    document.getElementById('btnReconectar').textContent = estado === 'expirada' ? 'Conferir sessão' : 'Reconectar';
    document.getElementById('btnLogin').hidden = estado !== 'expirada';
}
// Antes de gravar. Com a conexão marcada como caída, confere de novo na hora: no celular, uma falha passageira de rede
// deixava "Sem conexão" até a próxima consulta automática, e salvar era recusado com a rede já de volta (bateria de
// usabilidade, 2026-11-04). Sessão encerrada não volta sozinha: essa continua pedindo para entrar de novo.
async function exigirGravacaoDisponivel() {
    if (estadoConexao === 'offline') await conferirConexaoAgora();
    if (estadoConexao === 'compartilhado' || estadoConexao === 'local') return;
    throw new Error(estadoConexao === 'expirada' ? 'Sua sessão terminou. Entre novamente; este registro ainda não foi salvo.'
        : 'Sem conexão com o time. Reconecte antes de salvar; os campos preenchidos continuam disponíveis.');
}
// Uma consulta curta ao servidor (quem sou eu): respondeu, a conexão voltou; 401, a sessão terminou; falhou, segue caída.
// pedirAPI e sessaoTerminou ficam no fila.js.
async function conferirConexaoAgora() {
    try {
        const r = await pedirAPI('/api/eu', { signal: AbortSignal.timeout(5000) });
        if (r.ok) definirConexao('compartilhado');
        else if (sessaoTerminou(r)) definirConexao('expirada');
    } catch (e) { /* sem rede ainda: continua "Sem conexão" */ }
}
function orientarAviso(texto) {
    if (/áudio|audio|links vencidos|links expir/i.test(texto)) return 'Os textos foram importados, mas parte dos áudios pode estar fora da análise. Faça uma nova exportação do mesmo período e salve os novos CSVs em raw imediatamente. Reenviar o arquivo antigo não renova os links.';
    if (/rejeitad|não é o relatório|vazio/i.test(texto)) return 'Confira se a exportação é o relatório de Mensagens do ChatGuru e contém mensagens no período. Gere um novo arquivo; o rejeitado foi separado e não entrou na base.';
    if (/backup|disco|senha/i.test(texto)) return 'Confira o disco de backup e a configuração de senha no computador do painel. A atualização pode estar pronta, mas a cópia de segurança precisa ser conferida.';
    if (/IA|crédito|lote|classifica/i.test(texto)) return 'Parte das conversas pode conservar a análise anterior ou usar regras. Confira a data da análise na ficha. A próxima atualização normal tenta completar; novas análises da IA têm custo.';
    if (/estoque/i.test(texto)) return 'O estoque pode estar com a leitura anterior. Confira no site da loja antes de prometer disponibilidade ao cliente.';
    return 'Confira os arquivos e etapas abaixo. As informações anteriores continuam disponíveis; procure o responsável pelo painel caso a próxima atualização não resolva.';
}
function situacaoAtualizacao(st) {
    const ultima = st.ultima_execucao || {};
    const recente = ultima.concluido_em && (!st.concluido_em || Date.parse(ultima.concluido_em) > Date.parse(st.concluido_em)) ? ultima : st;
    const avisos = [...new Set([...(recente.avisos || []), avisoVigiaAtual(st)].filter(Boolean))];
    const horario = recente.concluido_em;
    const falhou = recente === st ? st.ok === false : ['painel', 'preprocessar', 'juntar'].some(k => ultima.etapas?.[k] === 'falhou');
    return {ultima, recente, avisos, horario, falhou};
}
function renderEstadoAtualizacao(st) {
    const situacao = situacaoAtualizacao(st);
    const {ultima, avisos, horario, falhou} = situacao;
    document.getElementById('systemStatus').textContent = st.em_andamento ? 'Processando novos arquivos. Você pode continuar consultando os dados anteriores.'
        : horario ? `Última atualização: ${formatDate(horario.slice(0,16))} • ${falhou ? 'falhou' : avisos.length ? 'concluída com pendências' : 'concluída'}.` : 'Ainda não há uma atualização registrada.';
    document.getElementById('systemWarnings').innerHTML = avisos.length ? avisos.map(a => `<article class="system-warning"><h3>${esc(a)}</h3><p>${esc(orientarAviso(a))}</p></article>`).join('')
        : falhou ? `<article class="system-warning"><h3>A atualização não terminou</h3><p>${esc(st.resumo || 'Não foi possível concluir esta rodada.')}</p><p>Confira se os CSVs são exportações de Mensagens. As etapas abaixo ajudam a identificar o que falta.</p></article>` : '<p>Sem pendências registradas na última atualização.</p>';
    const v = st.monitoramento;
    const nomes = {monitorando:'Monitorando a pasta raw',processando:'Monitorando durante o processamento',aguardando_trava:'Aguardando outra instância',parado:'Vigia parado',falha:'Vigia com falha'};
    document.getElementById('watcherState').textContent = v ? `Vigia: ${nomes[v.estado] || 'sem informação recente'}${v.em ? ` • última checagem ${formatDate(v.em.slice(0,16))}` : ''}.`
        : 'Vigia: esta versão do servidor não informa a checagem em tempo real. O último processamento não confirma que o monitoramento está ativo agora.';
    const arquivos = st.arquivos || [];
    const etapas = Object.entries(ultima.etapas || {}).map(([nome, estado]) => `<li>${esc(nome)}: ${esc(estado)}</li>`).join('');
    document.getElementById('systemFiles').innerHTML = `<div class="system-files">${arquivos.length ? '<ul>' + arquivos.map(a=>`<li>${esc(a)}</li>`).join('') + '</ul>' : '<p>Nenhum arquivo registrado.</p>'}${etapas ? '<ul>' + etapas + '</ul>' : ''}<p>Consultar esta tela não chama a IA.</p></div>`;
    const pendencias = avisos.length || (falhou ? 1 : 0);
    const operacao = document.getElementById('btnOperacao');
    const rotuloOperacao = pendencias ? `Atualizações • ${pendencias} ${pendencias === 1 ? 'pendência' : 'pendências'}` : 'Atualizações e pendências';
    operacao.querySelector('span').textContent = rotuloOperacao;
    operacao.title = rotuloOperacao;
    operacao.classList.toggle('tem-pendencia', pendencias > 0);
    return situacao;
}
function abrirDialogo(id, foco) {
    if (!dialogosAtivos.includes(id)) {
        origemDialogos.set(id, document.activeElement);
        dialogosAtivos.push(id);
    }
    atualizarFundoDialogos();
    (document.getElementById(foco) || document.getElementById(id).querySelector('button,input,[tabindex]'))?.focus();
}
function fecharDialogo(id) {
    const i = dialogosAtivos.indexOf(id);
    if (i < 0) return;
    dialogosAtivos.splice(i, 1);
    atualizarFundoDialogos();
    const origem = origemDialogos.get(id);
    origemDialogos.delete(id);
    if (origem?.isConnected && origem.getClientRects().length) origem.focus();
    else document.getElementById('btnBusca')?.focus();
}
function atualizarFundoDialogos() {
    const ativo = document.getElementById(dialogosAtivos.at(-1));
    // A janela pode morar dentro de outro bloco (o painel lateral fica dentro do fundo escurecido): quem a contém
    // não fica inerte. Antes o fundo ficava inerte e levava o painel junto, e a página parecia congelada.
    for (const el of document.body.children) {
        if (el.tagName !== 'SCRIPT') el.inert = !!ativo && !el.contains(ativo) && el.id !== 'aviso';
    }
}
function prepararTabelasAcessiveis(raiz = document) {
    raiz.querySelectorAll('th.sortable').forEach(th => {
        if (!th.querySelector('button')) {
            const b = document.createElement('button');
            b.type = 'button'; b.className = 'table-sort';
            b.append(...th.childNodes); th.append(b);
        }
        const ordem = th.classList.contains('sort-asc') ? 'ascending' : th.classList.contains('sort-desc') ? 'descending' : 'none';
        th.setAttribute('aria-sort', ordem);
    });
}
// No celular as tabelas viram cartões (CSS .mobile-cards): cada célula recebe o nome da coluna em data-label.
// A fila (.opp-table), o histórico e as matrizes de calor têm layout próprio e ficam de fora.
function rotularCelulasTabela(raiz = document) {
    raiz.querySelectorAll('table.leads-table:not(.opp-table):not(.history-table):not(.heat-table)').forEach(tabela => {
        const ths = [...tabela.querySelectorAll('thead tr:last-child th')];
        if (!ths.length) return;
        const nomes = ths.map(th => th.textContent.replace(/[▲▼↑↓⇅]/g, '').trim());
        tabela.classList.add('mobile-cards');
        // O rodapé (linha "Time") também: sem rótulo ele virava um cartão estreito só com números (2026-11-09)
        tabela.querySelectorAll('tbody tr, tfoot tr').forEach(tr => {
            let col = 0;
            for (const td of tr.children) {
                const span = Number(td.getAttribute('colspan') || 1);
                if (span > 1) td.classList.add('mc-full');
                else if (!td.hasAttribute('data-label') && nomes[col]) td.setAttribute('data-label', nomes[col]);
                col += span;
            }
        });
    });
}
function vigiarTabelas() {
    let pendente = false;
    const rodar = () => { pendente = false; rotularCelulasTabela(); };
    // Só mudança de filhos dispara; gravar data-label é atributo e não reentra no observador
    new MutationObserver(() => { if (!pendente) { pendente = true; requestAnimationFrame(rodar); } })
        .observe(document.body, { childList: true, subtree: true });
    rodar();
}
function atualizarContextoFiltros() {
    const el = document.getElementById('filterContext');
    const filtros = [G.vendedor && `Vendedor: ${shortName(G.vendedor)}`, G.canal && `Canal: ${G.canal}`, G.negocio && `Negócio: ${document.querySelector('#gfNegocio option:checked').textContent}`].filter(Boolean);
    const periodo = [G.de && formatDia(G.de), G.ate && formatDia(G.ate)].filter(Boolean).join(' a ');
    el.textContent = currentTab === 'saude' ? 'Saúde: como cada sistema está agora; os filtros não valem aqui.'
        : currentTab === 'history' ? 'Histórico: filtros pela data da operação; valores em reais são estimativas.'
        : currentTab === 'opportunities' ? (periodo ? `Fila: quem conversou ${G.de && !G.ate ? `desde ${periodo}` : `de ${periodo}`} (pela última mensagem).` : 'Fila: todas as conversas pendentes.')
        : currentTab === 'stock' ? `Estoque de agora • "interessados" conta os clientes do filtro (primeiro contato: ${periodo || 'toda a base'}).`
        : `Período do primeiro contato: ${periodo || 'toda a base'}${periodo ? ' • intervalo dos dados exportados' : ''}.`;
    if (currentTab !== 'history' && currentTab !== 'saude' && filtros.length) el.textContent += ' ' + filtros.join(' • ');
}
function initInterface() {
    definirConexao(estadoConexao);
    const mobile = document.getElementById('navegacaoCompacta');
    document.querySelectorAll('.nav-tab').forEach(tab => {
        const painel = document.getElementById('content-' + tab.dataset.tab);
        tab.setAttribute('aria-controls', painel.id);
        painel.setAttribute('role', 'tabpanel'); painel.setAttribute('aria-labelledby', tab.id);
        tab.addEventListener('keydown', e => {
            const tabs = [...document.querySelectorAll('.nav-tab')].filter(t => !t.hidden);
            const indice = tabs.indexOf(tab);
            let alvo;
            if (e.key === 'ArrowRight' || e.key === 'ArrowDown') alvo = tabs[(indice + 1) % tabs.length];
            if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') alvo = tabs[(indice - 1 + tabs.length) % tabs.length];
            if (e.key === 'Home') alvo = tabs[0];
            if (e.key === 'End') alvo = tabs.at(-1);
            if (alvo) { e.preventDefault(); showTab(alvo.dataset.tab); alvo.focus(); }
        });
    });
    mobile.addEventListener('change', () => showTab(mobile.value));
    const mq = matchMedia('(max-width: 768px)');
    const indicadores = document.getElementById('queueMetrics');
    // Quem recolhe (ou abre) os indicadores da fila encontra do mesmo jeito na próxima vez; sem escolha, segue a largura da tela
    const CHAVE_INDICADORES = 'mrmotos.filaIndicadores';
    const escolhaIndicadores = () => { try { return localStorage.getItem(CHAVE_INDICADORES); } catch (e) { return null; } };
    indicadores.open = escolhaIndicadores() ? escolhaIndicadores() === 'aberto' : !mq.matches;
    indicadores.querySelector('summary').addEventListener('click', () => setTimeout(() => {
        try { localStorage.setItem(CHAVE_INDICADORES, indicadores.open ? 'aberto' : 'fechado'); } catch (e) {}
    }));
    // Prioridade e janela começam recolhidas em qualquer tela (pedido do dono em 2026-10-21): o resumo mostra o que vale
    mq.addEventListener('change', e => { if (!escolhaIndicadores()) indicadores.open = !e.matches; });
    document.addEventListener('keydown', e => {
        const ativo = document.getElementById(dialogosAtivos.at(-1));
        if (!ativo || e.key !== 'Tab') return;
        const itens = [...ativo.querySelectorAll('a[href],button,input,select,textarea,summary,[tabindex="0"]')]
            .filter(el => !el.disabled && el.getClientRects().length && !el.closest('[inert]'));
        if (!itens.length) return e.preventDefault();
        const primeiro = itens[0], ultimo = itens.at(-1);
        if (e.shiftKey && (document.activeElement === primeiro || !ativo.contains(document.activeElement))) { e.preventDefault(); ultimo.focus(); }
        else if (!e.shiftKey && (document.activeElement === ultimo || !ativo.contains(document.activeElement))) { e.preventDefault(); primeiro.focus(); }
    }, true);
    document.addEventListener('keydown', e => {
        const linha = e.target.closest?.('tr[data-ficha],tr.clickable');
        if (linha && e.target === linha && ['Enter', ' '].includes(e.key)) { e.preventDefault(); linha.click(); }
    });
    document.getElementById('btnReconectar').addEventListener('click', sincronizar);
    document.getElementById('btnOperacao').addEventListener('click', () => {
        document.getElementById('systemModal').hidden = false;
        abrirDialogo('systemModal', 'systemClose');
    });
    const fecharSistema = () => { document.getElementById('systemModal').hidden = true; fecharDialogo('systemModal'); };
    document.getElementById('systemClose').addEventListener('click', fecharSistema);
    document.getElementById('systemModal').addEventListener('click', e => { if (e.target.id === 'systemModal') fecharSistema(); });
    document.addEventListener('keydown', e => { if(e.key === 'Escape' && dialogosAtivos.at(-1) === 'systemModal') { e.preventDefault(); e.stopImmediatePropagation(); fecharSistema(); } }, true);
    prepararTabelasAcessiveis();
    vigiarTabelas();
    initShell();
    initDesempenhoTime();
    initVisoes();
    initTelaCheia();
}

// Tela cheia para cards com tabela ou gráfico: o card sai da grade para uma camada por cima da página (mesmo
// elemento, então cliques, ordenação e paginação continuam) e volta ao lugar ao sair (Esc, clique fora ou o botão)
function initTelaCheia() {
    const cards = [...document.querySelectorAll('.chart-card')].filter(c =>
        !c.closest('.overview-command-deck') && c.querySelector('.table-wrapper, canvas') && c.querySelector('.bento-card-head, .card-head'));
    cards.forEach(card => {
        const cabeca = card.querySelector('.bento-card-head, .card-head');
        if (cabeca.querySelector('.card-tela-cheia-btn')) return;
        const botao = document.createElement('button');
        botao.type = 'button';
        botao.className = 'btn-tool btn-icone card-tela-cheia-btn';
        botao.title = 'Ver em tela cheia';
        botao.setAttribute('aria-label', 'Ver este painel em tela cheia');
        botao.innerHTML = ic('maximize');
        botao.addEventListener('click', () => (card.closest('#cardTelaCheia') ? fecharTelaCheia() : abrirTelaCheia(card)));
        cabeca.append(botao);
    });
    document.addEventListener('keydown', e => {
        if (e.key === 'Escape' && document.getElementById('cardTelaCheia') && dialogosAtivos.at(-1) === 'cardTelaCheia') {
            e.preventDefault();
            e.stopImmediatePropagation();
            fecharTelaCheia();
        }
    }, true);
}

let telaCheiaLugar = null;
function abrirTelaCheia(card) {
    if (document.getElementById('cardTelaCheia')) fecharTelaCheia();
    if (card.classList.contains('recolhido') && typeof recolherPainel === 'function') recolherPainel(card, false, false);
    const fundo = document.createElement('div');
    fundo.id = 'cardTelaCheia';
    fundo.className = 'card-tela-cheia-fundo';
    fundo.setAttribute('role', 'dialog');
    fundo.setAttribute('aria-modal', 'true');
    fundo.setAttribute('aria-label', card.querySelector('.chart-title')?.textContent.trim() || 'Painel em tela cheia');
    fundo.addEventListener('click', e => { if (e.target === fundo) fecharTelaCheia(); });
    telaCheiaLugar = document.createComment('lugar do painel em tela cheia');
    card.before(telaCheiaLugar);
    fundo.append(card);
    document.body.append(fundo);
    document.body.style.overflow = 'hidden';
    trocarBotaoTelaCheia(card, true);
    redimensionarGraficos(card);
    abrirDialogo('cardTelaCheia', null);
    card.querySelector('.card-tela-cheia-btn')?.focus();
}

function fecharTelaCheia() {
    const fundo = document.getElementById('cardTelaCheia');
    if (!fundo) return;
    const card = fundo.querySelector('.chart-card');
    if (card && telaCheiaLugar?.isConnected) telaCheiaLugar.replaceWith(card);
    telaCheiaLugar = null;
    fundo.remove();
    document.body.style.overflow = '';
    fecharDialogo('cardTelaCheia');
    if (card) {
        trocarBotaoTelaCheia(card, false);
        redimensionarGraficos(card);
        card.querySelector('.card-tela-cheia-btn')?.focus();
    }
}

function trocarBotaoTelaCheia(card, aberto) {
    const botao = card.querySelector('.card-tela-cheia-btn');
    if (!botao) return;
    botao.innerHTML = ic(aberto ? 'minimize' : 'maximize');
    botao.title = aberto ? 'Sair da tela cheia (Esc)' : 'Ver em tela cheia';
    botao.setAttribute('aria-label', aberto ? 'Sair da tela cheia' : 'Ver este painel em tela cheia');
}

// O tamanho que o Chart.js grava no canvas estica o contêiner (que tem flex: 1): limpa já, antes do navegador
// refazer o layout no lugar novo, e mede de novo logo depois, com o layout pronto. Sem isso o gráfico
// ficava com a altura antiga ao entrar e ao sair da tela cheia
function redimensionarGraficos(card) {
    const graficos = [...card.querySelectorAll('canvas')].map(cv => [cv, typeof Chart !== 'undefined' && Chart.getChart(cv)]).filter(([, g]) => g);
    graficos.forEach(([cv, g]) => { g.stop(); cv.style.height = ''; cv.style.width = ''; });
    setTimeout(() => graficos.forEach(([, g]) => g.resize()), 60);   // setTimeout, não rAF: rAF para com a aba em segundo plano
}

// Card "Desempenho do time": Avaliação do atendimento (spec 018), Placar operacional e Metas do mês no mesmo lugar,
// um de cada vez
const VISTAS_TIME = { avaliacao: 'vistaAvaliacao', placar: 'vistaPlacar', metas: 'vistaMetas' };

function mostrarVistaTime(vista, { rolar = false } = {}) {
    const card = document.getElementById('cardDesempenhoTime');
    if (!card || !VISTAS_TIME[vista]) return;
    card.querySelectorAll('[data-time-vista]').forEach(b => {
        const ativo = b.dataset.timeVista === vista;
        b.classList.toggle('active', ativo);
        b.setAttribute('aria-selected', String(ativo));
    });
    Object.entries(VISTAS_TIME).forEach(([nome, id]) => { document.getElementById(id).hidden = nome !== vista; });
    card.querySelectorAll('[data-vista-de]').forEach(el => { el.hidden = el.dataset.vistaDe !== vista; });
    const jaEstava = MOSTRAR_METAS;
    MOSTRAR_METAS = vista === 'metas';
    // Clicar de novo na aba durante a edição não apaga as metas digitadas e ainda não salvas
    if (MOSTRAR_METAS && !(jaEstava && editandoMetas)) renderMetas();
    if (rolar) { revelarVisao(card); card.scrollIntoView({ behavior: 'smooth', block: 'start' }); }
}

// Vistas das páginas (pedido do dono em 2026-10-21 e 22). Cada página pode ter blocos [data-visao-grupo] com nome e
// ícone (index.html); daqui saem o seletor no alto da página e o submenu no menu lateral, embaixo da página aberta.
// Abrir a página pelo menu mostra sempre a primeira vista (pedido do dono em 2026-10-22); o submenu abre a outra direto.
// Quem pede um cartão de outra vista (botão, sinal) é levado até ela.
const abaDaSecao = secao => secao.id.replace(/^content-/, '');
const gruposDaAba = aba => [...(document.getElementById('content-' + aba)?.children || [])].filter(e => e.dataset.visaoGrupo);

function mostrarVisao(aba, visao) {
    const grupos = gruposDaAba(aba);
    if (!grupos.some(g => g.dataset.visaoGrupo === visao)) return;
    document.querySelectorAll(`[data-visao-aba="${aba}"]`).forEach(b => {
        const ativo = b.dataset.visao === visao;
        b.classList.toggle('active', ativo);
        if (b.getAttribute('role') === 'tab') b.setAttribute('aria-selected', String(ativo));
        else if (ativo) b.setAttribute('aria-current', 'true');
        else b.removeAttribute('aria-current');
        if (ativo) mostrarNoSeletor(b);
    });
    grupos.forEach(g => {
        const mostrar = g.dataset.visaoGrupo === visao;
        if (g.hidden === !mostrar) return;
        g.hidden = !mostrar;
        if (mostrar) redimensionarGraficos(g);   // gráficos desenhados com a vista escondida ficam sem tamanho
    });
    // O Relatório do dia (Visão Geral) só se desenha aberto: abrir a vista o desenha com os dados de agora
    if (visao === 'dia' && typeof renderRelatorioDia === 'function') renderRelatorioDia();
}

// Seletor de vistas que rola de lado (celular, style.css): a vista escolhida fica inteira à vista dentro dele. Mexe só na
// rolagem do seletor (scrollIntoView rolaria também a página)
function mostrarNoSeletor(botao) {
    const seletor = botao.closest('.visao-switch');
    if (!seletor || seletor.scrollWidth <= seletor.clientWidth) return;
    const s = seletor.getBoundingClientRect(), b = botao.getBoundingClientRect();
    if (b.left < s.left) seletor.scrollLeft -= s.left - b.left + 8;
    else if (b.right > s.right) seletor.scrollLeft += b.right - s.right + 8;
}

// Antes de rolar até um elemento: abre a vista em que ele está
function revelarVisao(el) {
    const grupo = el && el.closest('[data-visao-grupo]');
    if (grupo && grupo.hidden) mostrarVisao(abaDaSecao(grupo.parentElement), grupo.dataset.visaoGrupo);
}

// Chamado por showTab quando a página muda: ela abre na primeira vista
function primeiraVisao(aba) {
    const primeiro = gruposDaAba(aba)[0];
    if (primeiro) mostrarVisao(aba, primeiro.dataset.visaoGrupo);
}

// O submenu aparece só embaixo da página aberta (chamado por showTab)
function marcarSubmenu(aba) {
    document.querySelectorAll('.nav-sub').forEach(sub => { sub.hidden = sub.dataset.subDe !== aba; });
}

function initVisoes() {
    document.querySelectorAll('.tab-content').forEach(secao => {
        const grupos = [...secao.children].filter(e => e.dataset.visaoGrupo);
        if (grupos.length < 2) return;
        const aba = abaDaSecao(secao);
        const nomeDaTelaAba = nomeDaTela(document.getElementById('tab-' + aba) || secao);
        const seletor = document.createElement('div');
        seletor.className = 'bento-mini-tabs visao-switch';
        seletor.setAttribute('role', 'tablist');
        seletor.setAttribute('aria-label', 'Vistas de ' + nomeDaTelaAba);
        seletor.innerHTML = grupos.map(g => `<button type="button" class="bento-tab-btn" role="tab" aria-selected="false" aria-controls="${g.id}"
            data-visao-aba="${aba}" data-visao="${g.dataset.visaoGrupo}">${ic(g.dataset.visaoIcone)} ${esc(g.dataset.visaoNome)}</button>`).join('');
        secao.insertBefore(seletor, grupos[0]);
        const tab = document.getElementById('tab-' + aba);
        if (tab) {
            const sub = document.createElement('div');
            sub.className = 'nav-sub';
            sub.dataset.subDe = aba;
            sub.setAttribute('role', 'presentation');
            sub.hidden = !tab.classList.contains('active');
            sub.innerHTML = grupos.map(g => `<button type="button" class="nav-sub-item" title="${esc(nomeDaTelaAba + ' · ' + g.dataset.visaoNome)}"
                data-visao-aba="${aba}" data-visao="${g.dataset.visaoGrupo}">${ic(g.dataset.visaoIcone)}<span class="nav-sub-rotulo">${esc(g.dataset.visaoNome)}</span></button>`).join('');
            tab.after(sub);
        }
        primeiraVisao(aba);
    });
    // Clicar na página já aberta também volta para a primeira vista
    document.querySelectorAll('.nav-tab').forEach(tab => tab.addEventListener('click', () => primeiraVisao(tab.dataset.tab)));
    document.addEventListener('click', e => {
        const botao = e.target.closest('[data-visao-aba][data-visao]');
        if (!botao) return;
        const aba = botao.dataset.visaoAba;
        const doMenu = botao.classList.contains('nav-sub-item');
        if (doMenu && currentTab !== aba) showTab(aba);
        mostrarVisao(aba, botao.dataset.visao);
        if (doMenu) {
            window.scrollTo({ top: 0, behavior: 'instant' });
            if (document.body.classList.contains('menu-aberto')) document.getElementById('sidebarVeu')?.click();   // celular: fecha a gaveta
        }
    });
}

function initDesempenhoTime() {
    const card = document.getElementById('cardDesempenhoTime');
    if (!card) return;
    card.addEventListener('click', e => {
        const botao = e.target.closest('[data-time-vista]');
        if (botao) mostrarVistaTime(botao.dataset.timeVista);
    });
}

// Nome da tela sem o selo de contagem (o texto solto do botão do menu)
function nomeDaTela(tab) {
    return (tab.querySelector('.nav-rotulo')?.textContent || tab.textContent).trim();
}

// Menu lateral (recolhível no computador, gaveta no celular) e painel de filtros que abre do botão
function initShell() {
    const corpo = document.body;
    const CHAVE_MENU = 'mrmotos.menuRecolhido';
    // Sem escolha salva, começa recolhido: abre sozinho ao passar o mouse e fecha ao sair
    let salvo = null;
    try { salvo = localStorage.getItem(CHAVE_MENU); } catch (e) { /* sem armazenamento */ }
    corpo.classList.toggle('menu-recolhido', salvo !== '0');
    const recolher = document.getElementById('btnRecolherMenu');
    const lateral = document.getElementById('appSidebar');
    const marcarRecolher = () => {
        const recolhido = corpo.classList.contains('menu-recolhido');
        recolher.setAttribute('aria-pressed', String(recolhido));
        recolher.title = recolhido ? 'Deixar o menu sempre aberto' : 'Recolher menu (abre ao passar o mouse)';
        recolher.querySelector('span').textContent = recolhido ? 'Fixar menu aberto' : 'Recolher menu';
    };
    marcarRecolher();
    recolher.addEventListener('click', () => {
        lateral.classList.remove('expandida');
        const recolhido = corpo.classList.toggle('menu-recolhido');
        try { localStorage.setItem(CHAVE_MENU, recolhido ? '1' : '0'); } catch (e) {}
        marcarRecolher();
    });
    document.querySelectorAll('.nav-tab').forEach(tab => { tab.title = nomeDaTela(tab); });

    // Menu recolhido no computador: abre depois de uma pausa curta do mouse (passar por cima a caminho de outro
    // lugar não abre), fecha ao sair e fecha na hora ao escolher uma tela, sem precisar clicar fora
    const telaLarga = matchMedia('(min-width: 1025px)');
    const recolhidoNaTelaLarga = () => corpo.classList.contains('menu-recolhido') && telaLarga.matches;
    let timerMenu = null, esperarSair = false;
    const expandir = abrir => { clearTimeout(timerMenu); lateral.classList.toggle('expandida', abrir); };
    lateral.addEventListener('mouseenter', () => {
        if (!recolhidoNaTelaLarga() || esperarSair) return;
        clearTimeout(timerMenu);
        timerMenu = setTimeout(() => expandir(true), 140);
    });
    lateral.addEventListener('mouseleave', () => { esperarSair = false; expandir(false); });
    lateral.addEventListener('focusin', e => { if (recolhidoNaTelaLarga() && e.target.matches(':focus-visible')) expandir(true); });
    lateral.addEventListener('focusout', e => { if (!lateral.contains(e.relatedTarget)) expandir(false); });
    lateral.addEventListener('click', e => {
        const tab = e.target.closest('.nav-tab, .nav-sub-item');
        if (!tab || !recolhidoNaTelaLarga()) return;
        esperarSair = true;          // não reabre enquanto o mouse ainda está em cima
        expandir(false);
        if (e.detail) tab.blur();    // clique do mouse: tira o foco para o menu não ficar aberto
    });

    const botaoMenu = document.getElementById('btnMenu'), veu = document.getElementById('sidebarVeu');
    const menuCelular = abrir => {
        corpo.classList.toggle('menu-aberto', abrir);
        veu.hidden = !abrir;
        botaoMenu.setAttribute('aria-expanded', String(abrir));
        if (abrir) document.querySelector('.nav-tab.active')?.focus();
    };
    botaoMenu.addEventListener('click', () => menuCelular(!corpo.classList.contains('menu-aberto')));
    veu.addEventListener('click', () => menuCelular(false));
    document.querySelectorAll('.nav-tab').forEach(tab => tab.addEventListener('click', () => {
        if (corpo.classList.contains('menu-aberto')) { menuCelular(false); botaoMenu.focus(); }
    }));

    const filtros = document.getElementById('globalFilters'), botaoFiltros = document.getElementById('gfToggle');
    const fecharFiltros = () => { filtros.classList.remove('aberto'); botaoFiltros.setAttribute('aria-expanded', 'false'); };
    document.addEventListener('click', e => {
        if (filtros.classList.contains('aberto') && !e.target.closest('.gf-popover')) fecharFiltros();
    });
    document.addEventListener('keydown', e => {
        if (e.key !== 'Escape') return;
        if (filtros.classList.contains('aberto')) { fecharFiltros(); botaoFiltros.focus(); }
        else if (corpo.classList.contains('menu-aberto')) { menuCelular(false); botaoMenu.focus(); }
    });
}
