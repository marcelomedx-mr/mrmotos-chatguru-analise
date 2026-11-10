// Tela Fila (aba opportunities) e os registros do time: sincronização com o servidor, gravar retomada e venda,
// janela "Registrar retomada", ficha (venda e retomadas), grupos e filtros da fila e a cadência.
// Parte do painel que saiu do app.js (spec 019, frente H), sem mudar nada: script clássico no mesmo escopo global,
// carregado depois do app.js (ordem no index.html). Usa a base do app.js; as telas são desenhadas depois do DOMContentLoaded.

// ═══════════════════════════════════════════════
// OPORTUNIDADES (follow-up)
// ═══════════════════════════════════════════════

// Registros do time: retomadas (com o resultado de cada contato) e vendas confirmadas.
// Com o servidor.py ficam em dados/retomadas.json e dados/vendas.json, compartilhados e conferidos
// a cada minuto; abrindo o arquivo direto, ficam só neste navegador.

// O que aconteceu na retomada. prazo = dias até o próximo contato sugerido; data = o vendedor informa
// a data; encerra = sai da fila até o cliente escrever de novo
const RESULTADOS = {
    tentativa: { icone: 'send', label: 'Chamei, ainda sem resposta', prazo: 2 },
    respondeu: { icone: 'message', label: 'Respondeu, conversa andando', prazo: 1 },
    proposta: { icone: 'file-text', label: 'Proposta enviada', prazo: 2 },
    visita: { icone: 'moto', label: 'Visita ou test ride agendado', data: 'Data da visita' },
    retorno: { icone: 'calendar', label: 'Pediu para chamar depois', data: 'Chamar de novo em' },
    perdido: { icone: 'x-circle', label: 'Sem interesse / comprou em outro lugar', encerra: true },
    comprou: { icone: 'check-circle', label: 'Comprou com a gente', encerra: true },
    // Não encerra: o cliente pode tentar de novo (outro banco, mais entrada, avalista). Sem data, sai da
    // fila até ele escrever; com data, volta nela. Fica por último para não mexer nas teclas 1–7 do Atender.
    fin_negado: { icone: 'ban', label: 'Financiamento negado' },
    // Pós-venda (2026-10-21): só aparece para quem está numa janela de pós-venda (ver resultadosDe); encerra sem
    // contar como perda e fica fora do quadro de resultados das retomadas
    pos_venda: { icone: 'star', label: 'Contato de pós-venda feito', encerra: true },
};
// Resultados que valem para este cliente: o de pós-venda só para quem está numa etapa de pós-venda
function resultadosDe(c) {
    return Object.keys(RESULTADOS).filter(k => k !== 'pos_venda' || (c && posVendaDoLead(c)));
}

const VENDEDORES = [...new Set(D.conversas.flatMap(c => [c.vendedor_principal, ...(c.vendedores || [])]))].filter(v => v && v !== 'Sem vendedor').sort();


function ultimaRetomada(c) {
    const l = retomadas[c.id];
    return l && l.length ? l[l.length - 1] : null;
}

// O que "Apagar meu último registro" apaga: com o servidor, só o do próprio login (o servidor confere);
// sem ele, o navegador é de uma pessoa só
function meuUltimoRegistro(c) {
    if (!modoServidor) return ultimaRetomada(c);
    const l = retomadas[c.id] || [];
    for (let i = l.length - 1; i >= 0; i--) if (l[i].por === usuarioAtual) return l[i];
    return null;
}

// O registro vale até o cliente escrever de novo depois dele
function retomadaAtiva(c) {
    const r = ultimaRetomada(c);
    return r && !(c.ult_msg_cliente_iso && c.ult_msg_cliente_iso > (r.em || '')) ? r : null;
}

// Fora da fila por enquanto: o resultado encerra, ou o próximo contato combinado ainda não chegou
function isRetomado(c) {
    const r = retomadaAtiva(c);
    if (!r) return false;
    return !!RESULTADOS[r.resultado]?.encerra || !r.proximo_em || r.proximo_em > hojeISO();
}

// Chegou (ou passou) a data combinada: o lead volta para a fila, mesmo com prioridade baixa na IA
function retornoDevido(c) {
    const r = retomadaAtiva(c);
    return r && !RESULTADOS[r.resultado]?.encerra && r.proximo_em && r.proximo_em <= hojeISO() ? r : null;
}

// "Sem interesse" com o motivo escolhido (spec 019): "… — Achou caro"
function rotuloResultado(r) {
    const o = RESULTADOS[r.resultado] || { label: r.resultado };
    const motivo = r.resultado === 'perdido' && typeof gerMotivoTexto === 'function' ? gerMotivoTexto(r.motivo) : '';
    return motivo ? `${o.label} · ${motivo}` : o.label;
}

function descricaoRetomada(r, curta = false) {
    return `${rotuloResultado(r)} — ${r.por || 'sem nome'} em ${formatDate(r.em)}`
        + (r.proximo_em ? ` • ${curta ? 'volta' : 'próximo contato'} ${formatDia(r.proximo_em)}` : '')
        + (r.obs && !curta ? ` • ${r.obs}` : '');
}

// A aba Leads só é redesenhada ao voltar para ela, para não perder a página de quem está navegando.
// Na abertura (sincronizar) o desenho espera os registros e o estoque chegarem.
let desenhoAdiado = false, desenhoPendente = false;
function redesenharAbaAtual() {
    if (desenhoAdiado) { desenhoPendente = true; return; }
    if (currentTab !== 'leads') renderTab(currentTab);
}

async function sincronizar() {
    if (!location.protocol.startsWith('http')) { definirConexao('local'); return; }
    try {
        const eu = await pedirAPI('/api/eu', { signal: AbortSignal.timeout(10000) });
        if (!eu.ok) { definirConexao(sessaoTerminou(eu) ? 'expirada' : 'offline'); return; }
        const quem = await eu.json();
        usuarioAtual = quem.usuario;
        vendedorAtual = quem.vendedor || '';
        escopoCarteira = quem.escopo === 'carteira';
        escopoAtual = quem.escopo || '';   // "time": sem vendedor e sem ser gerente, não vê as ferramentas do gerente
        ehGerenteAtual = quem.gerente === true;   // o servidor responde com a regra dele (_eh_gerente)
        const verHistorico = historicoDisponivel();
        document.getElementById('tab-history').hidden = !verHistorico;
        document.getElementById('mobileHistory').hidden = !verHistorico;
        document.getElementById('mobileHistory').disabled = !verHistorico;
        if (!verHistorico && currentTab === 'history') showTab('overview');
        document.getElementById('btnSair').hidden = quem.usuario === 'local';
        // Registros do time e estoque saem juntos, e a aba aberta é redesenhada uma vez só, quando os dois chegam.
        // Antes iam um depois do outro e cada um redesenhava a aba (2026-10-22: painel demorando ao atualizar)
        let registrosOk;
        desenhoAdiado = true;
        try {
            [registrosOk] = await Promise.all([buscarRegistros(), buscarEstoque(true)]);
        } finally {
            desenhoAdiado = false;
            if (desenhoPendente) { desenhoPendente = false; redesenharAbaAtual(); }
        }
        if (!registrosOk) { if (estadoConexao !== 'expirada') definirConexao('offline'); return; }
        modoServidor = true;
        definirConexao('compartilhado');
        const verSaude = gerenteNoPainel();
        document.getElementById('tab-saude').hidden = !verSaude;
        document.getElementById('mobileSaude').hidden = !verSaude;
        document.getElementById('mobileSaude').disabled = !verSaude;
        if (!verSaude && currentTab === 'saude') showTab('overview');
        if (currentTab === 'history') renderHistorico();
        document.querySelector('.results-hint').innerHTML =
            `${ic('check-circle')} registra o que aconteceu no contato (você: ${esc(usuarioAtual)}${vendedorAtual ? `, fila de ${esc(shortName(vendedorAtual))}` : ''}); o time todo vê. O lead volta para a fila na data combinada ou quando o cliente escrever.`;
        // Gerente ligado a um vendedor abre o painel da loja toda, não a própria fila
        if (vendedorAtual && !gerenteNoPainel()) abrirMinhaFila();
        else if (vendedorAtual && G.vendedor === vendedorAtual) {
            G.vendedor = '';
            try { localStorage.setItem(FILTROS_STORAGE_KEY, JSON.stringify(G)); } catch (e) {}
            syncGlobalInputs();
            ABAS_DADOS.forEach(t => dirtyTabs.add(t));
            renderHeader();
        }
        acompanharAtualizacao();
        if (typeof gerAoConectar === 'function') gerAoConectar();   // vistas do gerente, fila Sem dono e "Hoje às 8h" (gerente.js)
        if (gerenteNoPainel()) {
            // Consumo da IA é extra: se demorar ou falhar, o painel segue conectado (sem prazo, o pedido podia
            // ficar preso e ocupar uma das poucas conexões do navegador)
            try {
                const uso = await fetch('/api/uso-tokens', { signal: AbortSignal.timeout(10000) });
                if (uso.ok) { ultimoUso = await uso.json(); renderConsumo(ultimoUso); }
            } catch (e) { /* tenta de novo na próxima sincronização */ }
        }
    } catch (e) { if (estadoConexao !== 'expirada') definirConexao('offline'); }
}

// Cada vez que abre o painel, o vendedor cai direto na própria fila; o filtro Vendedor continua
// livre para ver o time todo durante o uso
function abrirMinhaFila() {
    if (!D.conversas.some(c => c.vendedor_principal === vendedorAtual)) return;
    G.vendedor = vendedorAtual;
    try { localStorage.setItem(FILTROS_STORAGE_KEY, JSON.stringify(G)); } catch (e) {}
    syncGlobalInputs();
    ABAS_DADOS.forEach(t => dirtyTabs.add(t));
    renderHeader();
    showTab('opportunities');
}

let assinaturaRegistros = '';

// Busca retomadas e vendas do servidor; só redesenha se algo mudou (por exemplo, outra pessoa registrou)
async function buscarRegistros() {
    const consultar = url => pedirAPI(url, { signal: AbortSignal.timeout(10000) });
    const [a, b, m, iv, aj] = await Promise.all([consultar('/api/retomadas'), consultar('/api/vendas'), consultar('/api/metas'), consultar('/api/vendedores'), consultar('/api/ajustes')]);
    if (!a.ok || !b.ok) { definirConexao(sessaoTerminou(a) || sessaoTerminou(b) ? 'expirada' : 'offline'); return false; }
    const novos = [await a.json(), await b.json(), m.ok ? await m.json() : metas, iv.ok ? await iv.json() : vendedoresInativos, aj.ok ? await aj.json() : ajustesLeads];
    const assinatura = JSON.stringify(novos);
    if (assinatura !== assinaturaRegistros) {
        assinaturaRegistros = assinatura;
        [retomadas, vendas, metas, vendedoresInativos, ajustesLeads] = novos;
        aoMudarRegistros();
    }
    return true;
}

// Depois de qualquer registro (daqui ou de outra pessoa): recalcula as vendas e redesenha o que depende delas.
// A aba Leads só é redesenhada ao voltar para ela, para não perder a página de quem está navegando.
function aoMudarRegistros() {
    aplicarVendas();
    popularFiltroVendedor();
    ABAS_DADOS.forEach(t => dirtyTabs.add(t));
    renderHeader();
    redesenharAbaAtual();
    const aberto = document.getElementById('leadModal').style.display === 'flex';
    const c = aberto && D.conversas.find(x => x.id === modalLeadId);
    if (c && !document.getElementById('mVendaForm')) renderRegistrosFicha(c);
    if (atenderAberto()) atSincronizar();
    if (typeof avisosDoJogo === 'function') avisosDoJogo();   // conquista, semana fechada e clientes em risco
}

// Com o servidor, a vigia processa sozinha cada exportação que cai em raw/. O painel pergunta a cada
// minuto e avisa quando há dados novos (sem recarregar sozinho para não atrapalhar quem está usando).
const CARREGADO_EM = new Date();
let intervaloAtualizacao = null;

function avisoVigiaAtual(st, agora = Date.now()) {
    const aviso = st.aviso_vigia;
    if (!aviso || agora - new Date(aviso.em).getTime() >= 86400000) return '';
    const substituido = st.ok && (st.arquivos || []).length && !st.em_andamento
        && st.iniciado_em > aviso.em && st.concluido_em >= st.iniciado_em;
    return substituido ? '' : aviso.texto;
}

function acompanharAtualizacao() {
    const el = document.getElementById('headerUpdate');
    // jaBuscou: na abertura o sincronizar() acabou de buscar os registros; a 1ª checagem não repete a busca
    const checar = async (jaBuscou = false) => {
        let st;
        let situacao;
        try {
            const r = await pedirAPI('/api/status', { signal: AbortSignal.timeout(10000) });
            if (!r.ok) { definirConexao(sessaoTerminou(r) ? 'expirada' : 'offline'); return; }
            st = await r.json();
            if (jaBuscou !== true && !(await buscarRegistros())) return;
            definirConexao('compartilhado');
            situacao = renderEstadoAtualizacao(st);
        } catch (e) { definirConexao('offline'); return; }
        const {avisos, horario, falhou} = situacao;
        const concluido = horario ? new Date(horario) : null;
        if (st.em_andamento) {
            el.hidden = false; el.className = 'header-update';
            el.textContent = `Processando nova exportação (${(st.arquivos || []).length} arquivo(s))…`;
        } else if (concluido && concluido > CARREGADO_EM) {
            el.hidden = false; el.className = 'header-update ' + (falhou ? 'erro' : avisos.length ? 'aviso' : 'ok');
            el.innerHTML = falhou
                ? 'A atualização falhou. Abra Atualizações e pendências.'
                : `${ic('check-circle')} Dados novos às ${esc(formatDate(horario.slice(0, 16)))}.${avisos.length ? ' Há pendências; confira em Atualizações.' : ''} <button type="button" class="btn-link" data-recarregar>Recarregar</button>`;
        } else if (avisos.length || falhou) {
            el.hidden = false; el.className = 'header-update ' + (falhou ? 'erro' : 'aviso');
            el.textContent = 'Há pendências na última atualização. Abra Atualizações e pendências.';
        } else {
            el.hidden = true;
        }
    };
    checar(true);
    if (!intervaloAtualizacao) intervaloAtualizacao = setInterval(() => checar(), 60000);
}

// Pedido à API do painel. Com X-Requested-With, o login da Cloudflare (veredus) responde 401 quando o acesso vence,
// em vez de redirecionar para a página de login; e o painel nunca redireciona a API, então um redirecionamento
// também é o login pedindo para entrar de novo. Antes, o fetch seguia o redirecionamento e dava "sem conexão".
function pedirAPI(url, opcoes = {}) {
    return fetch(url, { ...opcoes, redirect: 'manual', headers: { 'X-Requested-With': 'XMLHttpRequest', ...(opcoes.headers || {}) } });
}

function sessaoTerminou(r) {
    return r.status === 401 || r.type === 'opaqueredirect';
}

async function postJSON(url, corpo) {
    await exigirGravacaoDisponivel();
    let r;
    try {
        r = await pedirAPI(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corpo), signal: AbortSignal.timeout(20000) });
    } catch (e) {
        definirConexao('offline');
        throw erroGravacaoIncerta();
    }
    // O status vem antes do corpo: o 401 do servidor chega vazio, e ler o corpo primeiro trocava "sua sessão
    // terminou" por "não foi possível confirmar o salvamento" (bateria de usabilidade, 2026-11-03)
    let dados = null;
    try { dados = await r.json(); } catch (e) { /* sem corpo JSON: o status decide */ }
    const objeto = !!dados && typeof dados === 'object' && !Array.isArray(dados);
    if (r.ok && objeto) return dados;
    if (r.ok || r.status >= 500) throw erroGravacaoIncerta();
    // Daqui em diante o pedido foi recusado na entrada: nada foi gravado. 403 sem resposta do painel é o login do
    // veredus recusando o acesso; o painel responde as próprias recusas em JSON.
    if (sessaoTerminou(r) || (r.status === 403 && !objeto)) {
        definirConexao('expirada');
        throw new Error('Sua sessão terminou. Entre novamente; este envio foi recusado.');
    }
    throw new Error((objeto && dados.erro) || `o servidor recusou (código ${r.status}); nada foi gravado`);
}

function erroGravacaoIncerta() {
    const erro = new Error('Não foi possível confirmar o salvamento. Os campos foram mantidos. Reconecte e confira o histórico antes de repetir a ação.');
    erro.confirmacaoDesconhecida = true;
    return erro;
}

// Chave conservada na aba enquanto a inclusão não recebe confirmação do servidor.
const retomadasPendentes = new Map();
function idOperacaoRetomada() {
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    bytes[6] = (bytes[6] & 15) | 64; bytes[8] = (bytes[8] & 63) | 128;
    const h = [...bytes].map(b => b.toString(16).padStart(2, '0')).join('');
    return `${h.slice(0,8)}-${h.slice(8,12)}-${h.slice(12,16)}-${h.slice(16,20)}-${h.slice(20)}`;
}

// Grava primeiro e só então muda a tela: se o servidor recusar, nada fica marcado por engano
async function gravarRetomada(c, dados) {
    await exigirGravacaoDisponivel();
    if (modoServidor) {
        const corpo = { id: c.id, ultima_msg_iso: c.ultima_msg_iso, ...dados };
        const chave = `${usuarioAtual}:${c.id}`;
        const assinatura = JSON.stringify(corpo);
        let pendente = retomadasPendentes.get(chave);
        if (pendente && (retomadas[c.id] || []).some(r => r.por === usuarioAtual && r.operacao_id === pendente.operacao_id)) {
            retomadasPendentes.delete(chave);
            // O histórico confirmou a inclusão cuja resposta se perdeu. Repetir
            // os mesmos campos apenas confirma; uma edição é uma nova intenção.
            if (pendente.assinatura === assinatura) return;
            pendente = null;
        }
        if (pendente && pendente.assinatura !== assinatura) throw new Error('Há uma retomada sem confirmação para este cliente. Confira o histórico ou repita o mesmo registro antes de enviar alterações. Os campos foram mantidos.');
        if (!dados.desfazer) {
            if (!pendente) retomadasPendentes.set(chave, { assinatura, operacao_id: idOperacaoRetomada() });
            corpo.operacao_id = retomadasPendentes.get(chave).operacao_id;
        }
        try {
            const r = await postJSON('/api/retomadas', corpo);
            if (!Array.isArray(r.registros)) throw erroGravacaoIncerta();
            if (r.registros.length) retomadas[c.id] = r.registros; else delete retomadas[c.id];
            retomadasPendentes.delete(chave);
        } catch (e) {
            if (!e.confirmacaoDesconhecida) retomadasPendentes.delete(chave);
            throw e;
        }
        return;
    }
    const lista = [...(retomadas[c.id] || [])];
    if (dados.desfazer) lista.pop();   // sem servidor o navegador é de uma pessoa só: o último é dela
    else lista.push({ em: agoraLocal(), por: usuarioAtual || 'este navegador', resultado: dados.resultado,
        proximo_em: dados.proximo_em || null, obs: dados.obs || '', ultima_msg_iso: c.ultima_msg_iso, ...(dados.motivo ? { motivo: dados.motivo } : {}) });
    const novos = { ...retomadas };
    if (lista.length) novos[c.id] = lista; else delete novos[c.id];
    salvarLocal(RETOMADAS_STORAGE_KEY, novos);
    retomadas = novos;
}

async function gravarVenda(c, dados) {
    await exigirGravacaoDisponivel();
    if (modoServidor) {
        const r = await postJSON('/api/vendas', { id: c.id, ...dados });
        if (!Object.hasOwn(r, 'venda')) throw erroGravacaoIncerta();
        if (r.venda) vendas[c.id] = r.venda; else delete vendas[c.id];
        return;
    }
    const novas = { ...vendas };
    if (dados.status) novas[c.id] = { ...dados, por: usuarioAtual || 'este navegador', em: agoraLocal() };
    else delete novas[c.id];
    salvarLocal(VENDAS_STORAGE_KEY, novas);
    vendas = novas;
}

function sugestaoMoto(c) {
    if (c._vendaRM && !c._vendaStatus) return c._vendaRM.nome;   // a moto cuja venda o RevendaMais lançou
    if (c._estoque.length === 1) return c._estoque[0].nome;
    return [c.marca, c.modelo, c.ano].filter(v => v && v !== 'N/I').join(' ');
}

// Venda única (spec 016, item 3): a venda confirmada leva o código MR da moto. Sugestão: o da venda que o
// RevendaMais lançou; senão, o da moto em estoque quando a conversa casa com uma só.
function sugestaoCodigo(c) {
    if (c._vendaRM && !c._vendaStatus && c._vendaRM.codigo) return c._vendaRM.codigo;
    if (c._estoque.length === 1 && c._estoque[0].codigo) return c._estoque[0].codigo;
    return '';
}

// O campo do código aceita o nome da moto: com uma moto só do estoque que combine com o texto, vale o código dela.
// Antes o campo só aceitava 7 letras e o formato errado parava num balão do navegador (bateria FS6-002, 2026-11-04)
function codigoPeloNome(texto) {
    const simples = t => (t || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/\s+/g, ' ').trim();
    const busca = simples(texto);
    if (busca.length < 3) return null;
    const codigos = new Set(ESTOQUE.filter(it => it.codigo && simples(it.nome).includes(busca)).map(it => it.codigo));
    return codigos.size === 1 ? [...codigos][0] : null;
}

function opcoesCodigoHTML() {
    const vistos = new Set();
    return ESTOQUE.filter(it => it.codigo && !vistos.has(it.codigo) && vistos.add(it.codigo))
        .map(it => `<option value="${esc(it.codigo)}">${esc(it.nome || '')}</option>`).join('');
}

function fmtReais(v) {
    return v == null ? '' : v.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL', minimumFractionDigits: v % 1 ? 2 : 0, maximumFractionDigits: 2 });
}

// "45.900", "45900", "R$ 45.900,00", "45900,5", "33 mil", "33,9 mil" e "33k" viram número. Antes, "33 mil" virava
// R$ 33 e "-5000" virava 5000, gravados sem aviso (bateria de usabilidade, 2026-11-03).
function parseValor(txt) {
    const s = String(txt).toLowerCase();
    if (s.includes('-')) return null;                      // valor negativo ou faixa ("33-35 mil"): pede o valor certo
    const mil = /\d\s*(mil|k)(?![a-z])/.test(s);          // "mil" sozinho; "milhão" não conta
    let t = s.replace(/[^\d,.]/g, '');
    if (t.includes(',')) t = t.replace(/\./g, '').replace(',', '.');
    else if (/^\d{1,3}(\.\d{3})+$/.test(t)) t = t.replace(/\./g, '');
    let n = Number(t);
    if (mil) n = Math.round(n * 100000) / 100;             // × 1000, em centavos para não sobrar 33900,000000004
    return t && isFinite(n) && n > 0 && n < 1e7 ? n : null;
}

// Nenhuma moto sai por menos que isso: abaixo, quase sempre é "47.9" querendo dizer R$ 47.900
const VALOR_MINIMO_VENDA = 1000;

// O que vai ser gravado, mostrado embaixo do campo enquanto se digita
function valorLidoTexto(txt) {
    if (!String(txt || '').trim()) return '';
    const n = parseValor(txt);
    if (n == null) return 'Valor não reconhecido. Ex.: 45.900 ou 45,9 mil';
    return n < VALOR_MINIMO_VENDA ? `${fmtReais(n)}: baixo para uma moto. Escreva o valor inteiro, ex.: 47.900`
        : `Vai gravar ${fmtReais(n)}`;
}

document.addEventListener('input', e => {
    const dica = e.target.matches?.('input[name="valor"]') && e.target.closest('label')?.querySelector('[data-valor-lido]');
    if (dica) dica.textContent = valorLidoTexto(e.target.value);
});

function camposVendaHTML(c, v = {}) {
    const valorInicial = v.valor != null ? String(v.valor).replace('.', ',') : '';
    const vend = v.vendedor || c.vendedor_principal;
    const opcoes = VENDEDORES.includes(vend) ? VENDEDORES : [vend, ...VENDEDORES].filter(Boolean);
    return `
        <label class="campo campo-largo"><span>Moto vendida</span>
            <input type="text" name="moto" maxlength="120" required value="${esc(v.moto || sugestaoMoto(c))}"></label>
        <label class="campo"><span>Código da moto</span>
            <input type="text" name="codigo" list="listaCodigosVenda" maxlength="80" placeholder="ex.: MR21001 ou o nome da moto" autocapitalize="characters" autocomplete="off"
                value="${esc(v.codigo || sugestaoCodigo(c))}"></label>
        <datalist id="listaCodigosVenda">${opcoesCodigoHTML()}</datalist>
        <label class="campo"><span>Valor (R$)</span>
            <input type="text" name="valor" inputmode="decimal" placeholder="ex.: 45.900" value="${esc(valorInicial)}">
            <small class="campo-dica" data-valor-lido aria-live="polite">${esc(valorLidoTexto(valorInicial))}</small></label>
        <label class="campo"><span>Data da venda</span>
            <input type="date" name="data" required max="${hojeISO()}" value="${esc(v.data || (c._vendaRM && !c._vendaStatus && c._vendaRM.data) || hojeISO())}"></label>
        <label class="campo campo-largo"><span>Vendedor</span>
            <select name="vendedor">${opcoes.map(x => `<option value="${esc(x)}" ${x === vend ? 'selected' : ''}>${esc(shortName(x))}</option>`).join('')}</select></label>`;
}

function lerCamposVenda(box) {
    const g = n => (box.querySelector(`[name="${n}"]`)?.value || '').trim();
    if (!g('moto')) return { erro: 'Informe a moto vendida.' };
    if (!/^\d{4}-\d{2}-\d{2}$/.test(g('data'))) return { erro: 'Informe a data da venda.' };
    if (g('data') > hojeISO()) return { erro: 'A data da venda não pode ser depois de hoje. Confira o dia.' };   // spec 019 C
    const valor = g('valor') ? parseValor(g('valor')) : null;
    if (g('valor') && valor == null) return { erro: 'Valor inválido. Use números, ex.: 45.900, 45.900,00 ou 45,9 mil.' };
    if (valor != null && valor < VALOR_MINIMO_VENDA) return { erro: `Confira o valor: ${fmtReais(valor)} é baixo para uma moto. Escreva o valor inteiro, ex.: 47.900 ou 47,9 mil.` };
    let codigo = g('codigo').toUpperCase();
    if (codigo && !/^MR\d{5}$/.test(codigo)) codigo = codigoPeloNome(g('codigo')) || codigo;
    if (codigo && !/^MR\d{5}$/.test(codigo)) return { erro: 'Código da moto: MR e 5 números (ex.: MR21001), ou o nome de uma moto do estoque, ou deixe em branco.' };
    return { moto: g('moto'), codigo: codigo || null, valor, data: g('data'), vendedor: g('vendedor'), obs: g('obs') };
}

function historicoHTML(c, limite = 0) {
    const lista = [...(retomadas[c.id] || [])].reverse();
    // Na ficha, o vazio leva a registrar; na própria janela de registrar, só o texto
    if (!lista.length) return limite ? '<p class="empty-inline">Nenhuma retomada registrada ainda.</p>'
        : vazioHTML('Nenhuma retomada registrada ainda.', { id: 'registrar', rotulo: 'Registrar o que aconteceu', dado: c.id }, { classe: 'empty-inline' });
    const ativa = retomadaAtiva(c);
    const itens = (limite ? lista.slice(0, limite) : lista).map((r, i) => {
        const o = RESULTADOS[r.resultado] || { icone: 'check-circle', label: r.resultado };
        return `<li class="${i === 0 && ativa ? '' : 'antigo'}">
            <span class="hist-resultado">${ic(o.icone)} ${esc(rotuloResultado(r))}</span>
            <span class="hist-meta">${esc(r.por || '—')} • ${esc(formatDate(r.em))}${r.proximo_em ? ` • próximo contato ${esc(formatDia(r.proximo_em))}` : ''}</span>
            ${r.obs ? `<span class="hist-obs">${esc(r.obs)}</span>` : ''}
        </li>`;
    }).join('');
    return `<ul class="retomada-hist">${itens}</ul>`
        + (!ativa ? '<p class="hist-nota">O cliente escreveu depois do último registro: voltou para a fila normal.</p>' : '')
        + (limite && lista.length > limite ? `<p class="hist-nota">+ ${lista.length - limite} registro(s) anterior(es) na ficha.</p>` : '');
}

// ── Janela "Registrar retomada" ──
let retomadaLeadId = null, retomadaSalvando = false;
// Observação escrita e janela fechada sem salvar: volta na próxima vez que abrir este cliente (spec 019 C; antes sumia)
const rascunhosRetomada = {};

function abrirRetomada(id) {
    if (retomadaSalvando) return mostrarAviso('Aguarde a confirmação do registro em andamento.');
    const c = D.conversas.find(x => x.id === id);
    if (!c) return;
    retomadaLeadId = id;
    document.getElementById('rTitulo').textContent = `Retomada — ${c.nome}`;
    document.getElementById('rSub').textContent = `${sugestaoMoto(c) || 'Moto não identificada'} • última mensagem ${c.ultima_msg || '—'} (${c.ultimo_autor === 'lead' ? 'do cliente' : 'do vendedor'})`;
    document.getElementById('rOpcoes').innerHTML = '<legend>O que aconteceu?</legend>' + resultadosDe(c).map(k => [k, RESULTADOS[k]]).map(([k, o]) => `
        <label class="retomada-opcao"><input type="radio" name="resultado" value="${k}"><span>${ic(o.icone)} ${esc(o.label)}</span></label>`).join('');
    // "Sem interesse" pergunta o motivo (spec 019): é dele que sai a volta (preço → moto mais barata; outra loja → não chama)
    const motivo = document.getElementById('rMotivo');
    motivo.innerHTML = '<legend>Por que perdeu?</legend>' + GER_MOTIVOS_PERDA.map(([cod, rotulo]) => `
        <label class="retomada-opcao"><input type="radio" name="motivo" value="${cod}" disabled><span>${esc(rotulo)}</span></label>`).join('');
    motivo.hidden = true;
    document.getElementById('rObs').value = rascunhosRetomada[id] || '';
    document.getElementById('rData').value = '';
    document.getElementById('rDataCampo').hidden = true;
    const venda = document.getElementById('rVendaCampos');
    venda.innerHTML = camposVendaHTML(c);
    venda.hidden = true;
    venda.querySelectorAll('input, select').forEach(i => { i.disabled = true; });
    document.getElementById('rErro').hidden = true;
    document.getElementById('rDesfazer').hidden = !meuUltimoRegistro(c);
    document.getElementById('rHistorico').innerHTML = historicoHTML(c, 3);
    document.getElementById('retomadaModal').style.display = 'flex';
    abrirDialogo('retomadaModal');
    document.querySelector('#rOpcoes input').focus();
}

function fecharRetomada() {
    if (retomadaSalvando) return mostrarAviso('Aguarde a confirmação do registro em andamento.');
    const obs = document.getElementById('rObs').value;
    if (retomadaLeadId && obs.trim()) rascunhosRetomada[retomadaLeadId] = obs; else if (retomadaLeadId) delete rascunhosRetomada[retomadaLeadId];
    document.getElementById('retomadaModal').style.display = 'none';
    fecharDialogo('retomadaModal');
    retomadaLeadId = null;
}

function retomadaAberta() {
    return document.getElementById('retomadaModal').style.display === 'flex';
}

function aoEscolherResultado(e) {
    if (e && e.target && e.target.name === 'motivo') { document.getElementById('rErro').hidden = true; return; }
    const k = document.querySelector('#rOpcoes input:checked')?.value;
    const o = RESULTADOS[k];
    if (!o) return;
    const motivo = document.getElementById('rMotivo');
    motivo.hidden = k !== 'perdido';
    motivo.querySelectorAll('input').forEach(i => { i.disabled = k !== 'perdido'; });
    if (k === 'perdido') motivo.scrollIntoView({ block: 'nearest' });   // no celular a pergunta abre abaixo da dobra
    const data = document.getElementById('rData');
    document.getElementById('rDataCampo').hidden = !!o.encerra;
    document.getElementById('rDataLabel').textContent = o.data || 'Próximo contato em';
    data.required = !!o.data;
    data.disabled = !!o.encerra;
    data.min = hojeISO();
    data.value = o.prazo ? somarDias(hojeISO(), o.prazo) : '';
    const venda = document.getElementById('rVendaCampos');
    venda.hidden = k !== 'comprou';
    venda.querySelectorAll('input, select').forEach(i => { i.disabled = k !== 'comprou'; });
    document.getElementById('rErro').hidden = true;
}

function erroRetomada(msg) {
    const el = document.getElementById('rErro');
    el.textContent = msg;
    el.hidden = false;
}

function bloquearGravacaoRetomada() {
    retomadaSalvando = true;
    const form = document.getElementById('rForm');
    const controles = [...document.querySelectorAll('#retomadaModal input,#retomadaModal select,#retomadaModal button')]
        .map(el => [el, el.disabled]);
    controles.forEach(([el]) => { el.disabled = true; });
    form.setAttribute('aria-busy', 'true');
    return () => {
        retomadaSalvando = false;
        controles.forEach(([el, disabled]) => { el.disabled = disabled; });
        form.setAttribute('aria-busy', 'false');
    };
}

async function salvarRetomada(e) {
    e.preventDefault();
    if (retomadaSalvando) return;
    const c = D.conversas.find(x => x.id === retomadaLeadId);
    const k = document.querySelector('#rOpcoes input:checked')?.value;
    if (!c || !RESULTADOS[k]) return erroRetomada('Escolha o que aconteceu.');
    const o = RESULTADOS[k];
    const proximo = o.encerra ? null : document.getElementById('rData').value || null;
    if (o.data && !proximo) return erroRetomada(`Informe: ${o.data.toLowerCase()}.`);
    let venda = null;
    if (k === 'comprou') {
        venda = lerCamposVenda(document.getElementById('rVendaCampos'));
        if (venda.erro) return erroRetomada(venda.erro);
    }
    const motivo = k === 'perdido' ? document.querySelector('#rMotivo input:checked')?.value : null;
    if (k === 'perdido' && !motivo) {
        document.querySelector('#rMotivo input')?.focus();
        return erroRetomada('Escolha por que perdeu: é isso que diz quando chamar o cliente de novo.');
    }
    const obs = document.getElementById('rObs').value.trim();
    const liberar = bloquearGravacaoRetomada();
    const botao = document.getElementById('rSalvar');
    botao.textContent = 'Salvando…';
    let vendaSalva = false;
    const vendaAntes = venda ? (vendas[c.id] ? { ...vendas[c.id] } : null) : undefined;
    try {
        if (venda) {
            await gravarVenda(c, { status: 'confirmada', ...venda });
            vendaSalva = true;
        }
        await gravarRetomada(c, { resultado: k, proximo_em: proximo, obs, ...(motivo ? { motivo } : {}) });
        delete rascunhosRetomada[c.id];
        document.getElementById('rObs').value = '';   // salvo: fechar a janela não guarda rascunho
        mostrarAviso(`${c.nome}: ${rotuloResultado({ resultado: k, motivo }).toLowerCase()}${proximo ? ` • volta em ${formatDia(proximo)}` : ''}`,
            { id: `retomada-${c.id}`, acao: { rotulo: 'Desfazer', fazer: () => voltarRetomada(c, vendaAntes) } });
        const naFila = atenderAberto() && atAtual()?.id === c.id;
        if (naFila) {
            atRascunhos.delete(c.id);
            document.getElementById('atObs').value = '';
            atResultado = null;
            atConcluidos++;
        }
        liberar();
        fecharRetomada();
        aoMudarRegistros();
        if (naFila && atAtual()?.id === c.id) atSincronizar(true);
    } catch (err) {
        erroRetomada(`${err.message}` + (vendaSalva ? ' A venda foi confirmada; confira o histórico da retomada antes de tentar novamente.' : ''));
        if (vendaSalva) aoMudarRegistros();
    } finally {
        liberar();
        botao.textContent = 'Salvar';
    }
}

async function desfazerRetomada() {
    if (retomadaSalvando) return;
    const c = D.conversas.find(x => x.id === retomadaLeadId);
    const ult = c && meuUltimoRegistro(c);
    if (!ult || !confirm(`Apagar o seu último registro deste cliente?\n\n${descricaoRetomada(ult)}`)) return;
    const liberar = bloquearGravacaoRetomada();
    try {
        await gravarRetomada(c, { desfazer: true });
        liberar();
        fecharRetomada();
        aoMudarRegistros();
    } catch (err) {
        erroRetomada(`Não foi possível apagar: ${err.message}.`);
    } finally {
        liberar();
    }
}

// ── Ficha: venda e retomadas ──
function renderRegistrosFicha(c) {
    renderVendaFicha(c);
    document.getElementById('mRetomadas').innerHTML = historicoHTML(c);
}

function renderVendaFicha(c, editando = false) {
    const box = document.getElementById('mVenda');
    const v = vendas[c.id];
    const st = c._vendaStatus;
    if (editando) {
        box.className = 'venda-box editando';
        box.innerHTML = `<form id="mVendaForm" class="venda-form">
            <div class="venda-titulo">${ic('check-circle')} Confirmar venda</div>
            <div class="venda-campos">${camposVendaHTML(c, v && v.status === 'confirmada' ? v : {})}
                <label class="campo campo-largo"><span>Observação (opcional)</span>
                    <input type="text" name="obs" maxlength="300" value="${esc(v && v.status === 'confirmada' ? v.obs || '' : '')}"></label>
            </div>
            <p class="form-erro" hidden></p>
            <div class="form-acoes">
                <button type="submit" class="btn-export">Salvar venda</button>
                <button type="button" class="btn-secondary" data-venda="cancelar">Cancelar</button>
            </div>
        </form>`;
        box.querySelector('input[name="valor"]').focus();
        return;
    }
    if (st === 'confirmada' && !v && c.compra_rm) {
        const rm = c.compra_rm;
        box.className = 'venda-box confirmada';
        box.innerHTML = `<div class="venda-titulo">${ic('check-circle')} Venda lançada no RevendaMais</div>
            <p>${esc([rm.veiculo, rm.ano].filter(Boolean).join(' '))} • ${esc(formatDia(rm.data))}${rm.vendedor ? ` • ${esc(rm.vendedor)}` : ''}</p>
            <p class="venda-quem">${esc(ligacaoVendaRM(rm).frase)} Valor e pagamento ficam no RevendaMais.</p>
            <div class="form-acoes">
                <button type="button" class="btn-secondary" data-venda="editar">Registrar valor</button>
                <button type="button" class="btn-link" data-venda="negar">Não foi venda deste atendimento</button>
            </div>`;
    } else if (st === 'confirmada') {
        box.className = 'venda-box confirmada';
        box.innerHTML = `<div class="venda-titulo">${ic('check-circle')} Venda confirmada</div>
            <p>${esc(v.moto)}${v.valor != null ? ` • <strong>${esc(fmtReais(v.valor))}</strong>` : ''} • ${esc(formatDia(v.data))}${v.vendedor ? ` • ${esc(shortName(v.vendedor))}` : ''}</p>
            <p class="venda-quem">Registrada por ${esc(v.por || '—')} em ${esc(formatDate(v.em))}${v.obs ? ` — ${esc(v.obs)}` : ''}</p>
            <div class="form-acoes">
                <button type="button" class="btn-secondary" data-venda="editar">Editar</button>
                <button type="button" class="btn-link" data-venda="desfazer">Desfazer confirmação</button>
            </div>`;
    } else if (st === 'negada') {
        box.className = 'venda-box negada';
        box.innerHTML = `<div class="venda-titulo">${ic('x-circle')} Não comprou</div>
            <p class="venda-quem">Havia indicação de venda; ${esc(v.por || '—')} marcou que não houve, em ${esc(formatDate(v.em))}.</p>
            <div class="form-acoes">
                <button type="button" class="btn-secondary" data-venda="editar">Na verdade comprou</button>
                <button type="button" class="btn-link" data-venda="desfazer">Desfazer</button>
            </div>`;
    } else if (st === 'sugerida') {
        box.className = 'venda-box sugerida';
        box.innerHTML = `<div class="venda-titulo">${ic('help')} A IA indica que este cliente comprou</div>
            <p>Confirme com moto, valor e data para contar como venda, ou marque que não comprou.</p>
            <div class="form-acoes">
                <button type="button" class="btn-export" data-venda="editar">${ic('check-circle')} Confirmar venda</button>
                <button type="button" class="btn-secondary" data-venda="negar">${ic('x-circle')} Não comprou</button>
            </div>`;
    } else if (c._vendaRM) {
        box.className = 'venda-box sugerida';
        box.innerHTML = `<div class="venda-titulo">${ic('receipt')} O RevendaMais lançou a venda de uma ${esc(c._vendaRM.nome)} em ${esc(formatDia(c._vendaRM.data))}</div>
            <p>Este cliente negociava esse modelo perto da data. Se foi ele quem comprou, confirme com valor e vendedor; se não foi, marque para ele sair da lista.</p>
            <div class="form-acoes">
                <button type="button" class="btn-export" data-venda="editar">${ic('check-circle')} Foi este cliente</button>
                <button type="button" class="btn-secondary" data-venda="negar">${ic('x-circle')} Não foi este cliente</button>
            </div>`;
    } else {
        const antes = c.compra_rm && c.compra_rm.pos_venda
            ? `<p class="venda-quem">${ic('receipt')} Este telefone já tinha comprado uma ${esc(c.compra_rm.veiculo || 'moto')} em ${esc(formatDia(c.compra_rm.data))} (RevendaMais), antes desta conversa.</p>` : '';
        box.className = 'venda-box';
        box.innerHTML = `<div class="venda-titulo">${ic('dollar')} Venda</div>${antes}
            <div class="venda-linha"><span>Fechou negócio com este cliente?</span>
                <button type="button" class="btn-action" data-venda="editar">${ic('check-circle')} Confirmar venda</button></div>`;
    }
}

async function onVendaClick(e) {
    const b = e.target.closest('[data-venda]');
    const c = b && D.conversas.find(x => x.id === modalLeadId);
    if (!c) return;
    const acao = b.dataset.venda;
    if (acao === 'editar') return renderVendaFicha(c, true);
    if (acao === 'cancelar') return renderVendaFicha(c);
    // Dá para voltar atrás: grava na hora e o aviso oferece "Desfazer" (spec 019 C; era um confirm do navegador)
    const antes = vendas[c.id] ? { ...vendas[c.id] } : null;
    b.disabled = true;
    try {
        await gravarVenda(c, acao === 'negar' ? { status: 'negada' } : { status: null });
        aoMudarRegistros();
        renderVendaFicha(c);
        const texto = acao === 'negar' ? `${c.nome}: marcado que não comprou.`
            : antes && antes.status === 'negada' ? `${c.nome}: voltou a ser indicação de venda.` : `${c.nome}: confirmação de venda desfeita.`;
        mostrarAviso(texto, { id: `venda-${c.id}`, acao: { rotulo: 'Desfazer', fazer: () => voltarVenda(c, antes) } });
    } catch (err) {
        mostrarAviso(`Não foi possível salvar: ${String(err.message).replace(/\.$/, '')}.`, { tipo: 'erro' });
        b.disabled = false;
    }
}

// "Desfazer" do aviso: devolve a venda como estava antes (o mesmo registro: moto, valor, data, vendedor e observação)
async function voltarVenda(c, antes) {
    const campos = antes ? Object.fromEntries(['status', 'moto', 'codigo', 'valor', 'data', 'vendedor', 'obs']
        .filter(k => antes[k] !== undefined).map(k => [k, antes[k]])) : { status: null };
    try {
        await gravarVenda(c, campos);
        aoMudarRegistros();
        if (modalLeadId === c.id) renderVendaFicha(c);
        mostrarAviso(`${c.nome}: venda como estava antes.`, { id: `venda-${c.id}` });
    } catch (err) {
        mostrarAviso(`Não foi possível desfazer: ${String(err.message).replace(/\.$/, '')}.`, { id: `venda-${c.id}`, tipo: 'erro' });
    }
}

// "Desfazer" do aviso de um registro de retomada: apaga o registro que a pessoa acabou de fazer (o mesmo do botão
// "Apagar o meu último registro") e, se o registro confirmou uma venda, devolve a venda como estava
async function voltarRetomada(c, vendaAntes) {
    try {
        await gravarRetomada(c, { desfazer: true });
        if (vendaAntes !== undefined) await gravarVenda(c, vendaAntes ? Object.fromEntries(['status', 'moto', 'codigo', 'valor', 'data', 'vendedor', 'obs']
            .filter(k => vendaAntes[k] !== undefined).map(k => [k, vendaAntes[k]])) : { status: null });
        aoMudarRegistros();
        if (modalLeadId === c.id) renderRegistrosFicha(c);
        mostrarAviso(`${c.nome}: registro desfeito.`, { id: `retomada-${c.id}` });
    } catch (err) {
        mostrarAviso(`Não foi possível desfazer: ${String(err.message).replace(/\.$/, '')}.`, { id: `retomada-${c.id}`, tipo: 'erro' });
    }
}

async function onVendaSubmit(e) {
    e.preventDefault();
    const c = D.conversas.find(x => x.id === modalLeadId);
    const form = e.target;
    const erro = form.querySelector('.form-erro');
    const v = lerCamposVenda(form);
    if (v.erro) { erro.textContent = v.erro; erro.hidden = false; return; }
    const botao = form.querySelector('[type="submit"]');
    botao.disabled = true;
    try {
        await gravarVenda(c, { status: 'confirmada', ...v });
        renderVendaFicha(c);
        aoMudarRegistros();
        // Venda completada a partir da conferência (aba Saúde): a lista refaz e a venda sai de "sem código"
        if (currentTab === 'saude' && typeof buscarConferencia === 'function') buscarConferencia();
    } catch (err) {
        erro.textContent = `Não foi possível salvar: ${err.message}.`;
        erro.hidden = false;
        botao.disabled = false;
    }
}

function initRegistros() {
    document.getElementById('rForm').addEventListener('submit', salvarRetomada);
    document.getElementById('rOpcoes').addEventListener('change', aoEscolherResultado);
    document.getElementById('rMotivo').addEventListener('change', aoEscolherResultado);
    document.getElementById('rFechar').addEventListener('click', fecharRetomada);
    document.getElementById('rCancelar').addEventListener('click', fecharRetomada);
    document.getElementById('rDesfazer').addEventListener('click', desfazerRetomada);
    const modal = document.getElementById('retomadaModal');
    modal.addEventListener('click', e => { if (e.target === modal) fecharRetomada(); });
    document.getElementById('mRegistrar').addEventListener('click', () => abrirRetomada(modalLeadId));
    document.getElementById('mVenda').addEventListener('click', onVendaClick);
    document.getElementById('mVenda').addEventListener('submit', onVendaSubmit);
}

let oppViewMode = 'lista';
let filtroIdsFila = null;
let ordemIdsFila = null;   // com filtroIdsFila: a ordem em que a lista foi pedida (aviso de quentes), ou null

function initOpportunities() {
    ['oppGrupo', 'oppPrioridade', 'oppJanela', 'oppOcultarFeitos'].forEach(id =>
        document.getElementById(id).addEventListener('change', () => { filtroIdsFila = null; oppPage = 1; renderOpportunities(filaDaTela()); }));
    document.getElementById('oppBusca').addEventListener('input', debounce(() => { oppPage = 1; renderOpportunities(filaDaTela()); }, 250));
    const faixaDeGrupos = document.getElementById('oppPillsBar');
    faixaDeGrupos.addEventListener('scroll', () => bordasDaFaixa(faixaDeGrupos), { passive: true });
    document.getElementById('oppAjustar').addEventListener('click', e => {
        const aberto = document.getElementById('oppControles').classList.toggle('ajustes-abertos');
        e.currentTarget.setAttribute('aria-expanded', String(aberto));
    });
    document.getElementById('oppBody').addEventListener('click', e => {
        if (e.target.closest('[data-fila-ampliar]')) return ampliarFila();
        const b = e.target.closest('.opp-reg');
        if (b) return abrirRetomada(b.dataset.reg);
        onLeadActionClick(e);
    });
    const oppKanbanEl = document.getElementById('oppKanban');
    if (oppKanbanEl) {
        oppKanbanEl.addEventListener('click', e => {
            const b = e.target.closest('.opp-reg');
            if (b) return abrirRetomada(b.dataset.reg);
            onLeadActionClick(e);
        });
    }
    const btnLista = document.getElementById('btnViewLista');
    const btnKanban = document.getElementById('btnViewKanban');
    if (btnLista) {
        btnLista.addEventListener('click', () => {
            oppViewMode = 'lista';
            btnLista.classList.add('active');
            btnKanban?.classList.remove('active');
            renderOpportunities(filaDaTela());
        });
    }
    if (btnKanban) {
        btnKanban.addEventListener('click', () => {
            oppViewMode = 'kanban';
            btnKanban.classList.add('active');
            btnLista?.classList.remove('active');
            renderOpportunities(filaDaTela());
        });
    }
    document.getElementById('btnExportFila').addEventListener('click', exportarFila);
}

// Mesma ordem da tela; serve para distribuir a fila do dia por vendedor
function exportarFila() {
    const lista = ordemDaFila(filtrarOportunidades(filaDaTela()));
    const headers = ['Prioridade', 'Situacao / proximo toque', 'Janela 24h', 'Cliente', 'Telefone', 'Link WhatsApp', 'Link ChatGuru',
        'Moto', 'Etapa', 'Ultima mensagem', 'Quem falou por ultimo', 'Vendedor', 'Ultima retomada registrada', 'Proximo passo', 'Resumo'];
    const semEmoji = t => t.replace(/^[^\p{L}\p{N}]+/u, '');
    const linhas = lista.map(c => {
        const r = ultimaRetomada(c);
        return [
            PRIORITY_LABELS[c.prioridade], semEmoji(cadencia(c).texto), semEmoji(janela24h(c)), c.nome, c.telefone, whatsappUrl(c), chatguruUrl(c.id),
            [c.marca, c.modelo, c.ano].filter(v => v && v !== 'N/I').join(' '), FUNNEL_LABELS[c.funil], c.ultima_msg,
            c.ultimo_autor === 'lead' ? 'Cliente' : 'Vendedor', c.vendedor_principal, r ? semEmoji(descricaoRetomada(r)) : '', c.proximo_passo, c.resumo,
        ].map(csvCell).join(';');
    });
    baixarCSV([headers.join(';'), ...linhas], `fila_follow_up_${D.meta.data_referencia_iso ? D.meta.data_referencia_iso.slice(0, 10) : 'mr_motos'}.csv`, 'fila');
}

function ordenarFila(lista) {
    const ordem = new Map(lista.map(c => [c.id, ORDEM_CADENCIA[cadencia(c).estado]]));
    return lista.sort((a, b) =>
        (ordem.get(a.id) - ordem.get(b.id))
        || (PRIORITY_WEIGHT[a.prioridade] - PRIORITY_WEIGHT[b.prioridade])
        || (a.ultimo_autor === 'lead' ? 0 : 1) - (b.ultimo_autor === 'lead' ? 0 : 1)
        || (b.ultima_msg_iso || '').localeCompare(a.ultima_msg_iso || ''));
}

// Exportar leva nome e telefone para fora do painel: antes de baixar, o servidor registra quem exportou, de que tela e
// quantas linhas, sem o conteúdo (POST /api/registro/exportou, spec 019 F; até 09/11/2026 a rota existia e nenhuma tela
// a chamava). Sem a confirmação do registro, o arquivo não sai. linhas: o cabeçalho e uma linha por cliente; tela: uma
// das TELAS_EXPORTACAO do servidor. Painel aberto como arquivo, sem servidor: não há a quem avisar.
async function baixarCSV(linhas, nome, tela) {
    if (modoServidor) {
        try {
            await postJSON('/api/registro/exportou', { tela, linhas: linhas.length - 1, formato: 'csv' });
        } catch (e) {
            const motivo = e.confirmacaoDesconhecida ? 'o painel não conseguiu registrar a exportação. Tente de novo' : String(e.message).replace(/\.$/, '');
            mostrarAviso(`A lista não foi exportada: ${motivo}.`, { id: 'exportar', tipo: 'erro' });
            return;
        }
    }
    const blob = new Blob(['﻿' + linhas.join('\n') + '\n'], { type: 'text/csv;charset=utf-8;' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = nome;
    link.click();
}

// Cadência de follow-up: depois da resposta do vendedor, novos toques em D+1, D+3, D+7, D+14 e D+21.
// A mediana até a venda é de ~12 dias e 75% fecham em até 25: a cadência cobre essa janela.
// O 1º toque depois da última mensagem do cliente é a própria resposta; os seguintes são follow-ups.
const CADENCIA_INTERVALO_DIAS = [1, 2, 4, 7, 7];
const ORDEM_CADENCIA = { falhou: 0, responder: 0, vencido: 1, hoje: 2, futuro: 3, encerrada: 4, confirmar: 5 };

// Situação do lead na fila. desde = quando a pendência começou (para a janela "parada há até N dias");
// retorno = a data foi combinada numa retomada registrada (vale mais que a cadência padrão)
function cadencia(c) {
    const devido = retornoDevido(c);
    if (devido) {
        const o = RESULTADOS[devido.resultado];
        const atraso = diasEntre(devido.proximo_em, hojeISO());
        return {
            estado: atraso >= 1 ? 'vencido' : 'hoje', retorno: true,
            desde: new Date(devido.proximo_em + 'T00:00:00').getTime(),
            texto: `${o.label}: retorno combinado ${atraso >= 1 ? `para ${formatDia(devido.proximo_em).slice(0, 5)} (atrasado ${atraso} dia(s))` : 'para hoje'}`,
        };
    }
    if (c.envio_falhou_iso) {
        return {
            estado: 'falhou', desde: new Date(c.envio_falhou_iso).getTime(),
            texto: `Envio falhou em ${formatDate(c.envio_falhou_iso)}: o cliente não recebeu`
                + (c.ultimo_autor === 'lead' ? ` e espera há ${duracaoDesde(c.ult_msg_cliente_iso)}` : ''),
        };
    }
    if (c.ultimo_autor === 'lead' || !c.ult_msg_vendedor_iso) {
        const desde = c.ult_msg_cliente_iso || c.ultima_msg_iso;
        return { estado: 'responder', desde: desde ? new Date(desde).getTime() : null, texto: `cliente aguardando há ${duracaoDesde(desde)}` };
    }
    const toques = Math.max(1, c.toques_apos_cliente || 0);
    if (toques > CADENCIA_INTERVALO_DIAS.length) {
        return { estado: 'encerrada', desde: new Date(c.ultima_msg_iso).getTime(), texto: `cadência encerrada (${toques - 1} follow-ups sem resposta)` };
    }
    const vence = new Date(c.ult_msg_vendedor_iso).getTime() + CADENCIA_INTERVALO_DIAS[toques - 1] * 86400000;
    const dias = (Date.now() - vence) / 86400000;
    const n = `${toques}º follow-up`;
    if (dias >= 1) return { estado: 'vencido', desde: vence, texto: `${n} atrasado ${Math.floor(dias)} dia(s)` };
    if (dias >= 0) return { estado: 'hoje', desde: vence, texto: `${n}: fazer hoje` };
    return { estado: 'futuro', desde: null, texto: `${n} em ${Math.ceil(-dias)} dia(s)` };
}

// Há quantos dias a pendência está parada (0 = ainda não venceu)
function diasPendente(est) {
    return est.desde ? Math.max(0, Math.floor((Date.now() - est.desde) / 86400000)) : 0;
}

// WhatsApp oficial (Meta): até 24h após a última mensagem do cliente o vendedor escreve livre;
// depois disso, só template aprovado
function janela24h(c) {
    if (!c.ult_msg_cliente_iso) return '';
    const fecha = new Date(c.ult_msg_cliente_iso).getTime() + 24 * 3600000;
    if (Date.now() < fecha) {
        const h = new Date(fecha);
        return `janela aberta: escreva livre até ${String(h.getHours()).padStart(2, '0')}:${String(h.getMinutes()).padStart(2, '0')}`;
    }
    return 'fora da janela de 24h: use template';
}

function duracaoDesde(iso) {
    if (!iso) return '—';
    const min = (Date.now() - new Date(iso).getTime()) / 60000;
    return min < 60 ? `${Math.max(1, Math.round(min))} min` : min < 2880 ? `${Math.round(min / 60)} h` : `${Math.round(min / 1440)} dias`;
}

function aplicarFiltroFila(grupo, prio, idsEspecificos = null, { manterOrdem = false } = {}) {
    filtroIdsFila = Array.isArray(idsEspecificos) ? new Set(idsEspecificos) : null;
    ordemIdsFila = filtroIdsFila && manterOrdem ? idsEspecificos.slice() : null;
    document.getElementById('oppGrupo').value = grupo;
    if (prio) document.getElementById('oppPrioridade').value = prio;
    if (grupo !== 'retomados') document.getElementById('oppOcultarFeitos').checked = true;  // os cartões não contam retomados
    oppPage = 1;
    renderOpportunities(filaDaTela());
    // No celular os cartões empilham e empurram a lista para baixo: rola até ela
    const alvo = document.querySelector('#content-opportunities .results-bar');
    const topo = alvo.getBoundingClientRect().top;
    if (topo > window.innerHeight * 0.6) {
        window.scrollTo({ top: window.scrollY + topo - alturaPresaNoTopo() - 12, behavior: 'smooth' });
    }
}

// Celular: os 14 grupos da fila ficam numa faixa que rola de lado, com só 2 e meio à vista. A borda esmaece do lado em
// que há mais grupos, e o grupo escolhido entra na parte à vista (revisão do celular, 2026-11-04). No computador os
// grupos quebram linha e a faixa não rola: nada muda
function bordasDaFaixa(faixa) {
    const fim = faixa.scrollWidth - faixa.clientWidth;
    faixa.classList.toggle('mais-a-direita', fim > 2 && faixa.scrollLeft < fim - 2);
    faixa.classList.toggle('mais-a-esquerda', fim > 2 && faixa.scrollLeft > 2);
}
function mostrarPilulaAtiva(faixa) {
    const ativa = faixa.querySelector('.opp-pill.active');
    if (ativa && faixa.scrollWidth > faixa.clientWidth) {
        const esquerda = ativa.getBoundingClientRect().left - faixa.getBoundingClientRect().left;
        if (esquerda < 0 || esquerda + ativa.offsetWidth > faixa.clientWidth) faixa.scrollLeft += esquerda - 16;
    }
    bordasDaFaixa(faixa);
}

// Altura do que fica preso no topo ao rolar: a barra inteira no computador; no celular, só a linha do título e dos
// botões (o cabeçalho se desmonta com display: contents e período e Filtros rolam com a página, 2026-11-04)
function alturaPresaNoTopo() {
    const barra = document.querySelector('.sticky-bar');
    if (getComputedStyle(barra).display === 'contents') return document.getElementById('pageTitle').offsetHeight;
    return getComputedStyle(barra).position === 'sticky' ? barra.offsetHeight : 0;
}

// Celular: grupo, prioridade e janela recolhidos atrás do "Ajustar". O botão ganha um ponto quando a prioridade, a
// janela ou o "ocultar já retomados" saem do padrão, para o filtro escondido não passar despercebido
function marcarAjustesFila() {
    const mudou = document.getElementById('oppPrioridade').value !== 'alta,media' || document.getElementById('oppJanela').value !== '7'
        || !document.getElementById('oppOcultarFeitos').checked;
    document.getElementById('oppAjustar').classList.toggle('com-ajuste', mudou);
}

// Lista vazia: um toque mostra todas as abertas, de qualquer prioridade e prazo, sem a busca (antes só havia o texto
// pedindo para ampliar, bateria de usabilidade FS7-003, 2026-11-04)
function ampliarFila() {
    document.getElementById('oppGrupo').value = 'todas';
    document.getElementById('oppPrioridade').value = 'alta,media,baixa';
    document.getElementById('oppJanela').value = '';
    document.getElementById('oppBusca').value = '';
    filtroIdsFila = null;
    oppPage = 1;
    renderOpportunities(filaDaTela());
}

function lerFiltrosFila() {
    return {
        grupo: document.getElementById('oppGrupo').value,
        prios: document.getElementById('oppPrioridade').value.split(','),
        janela: document.getElementById('oppJanela').value,
        ocultar: document.getElementById('oppOcultarFeitos').checked,
        busca: document.getElementById('oppBusca').value.toLowerCase().trim(),
        ids: filtroIdsFila,
    };
}

// Os cartões chamam com filtros próprios: o número do cartão é sempre o tamanho da lista que ele abre
function filtrarOportunidades(R, f = lerFiltrosFila()) {
    const { grupo, prios, janela, ocultar, busca, ids } = f;
    const casaBusca = c => !busca || `${c.nome} ${c.marca} ${c.modelo} ${c.proximo_passo} ${c.resumo}`.toLowerCase().includes(busca);
    if (ids instanceof Set) return R.filter(c => ids.has(c.id) && !(ocultar && isRetomado(c)) && casaBusca(c));
    if (grupo === 'fila_hoje') {
        const daFila = new Set(tarefasDaFila(R, { janela, prios }).itens.todos.map(c => c.id));
        return R.filter(c => daFila.has(c.id) && casaBusca(c));
    }
    // Listas especiais: ignoram prioridade e janela
    if (grupo === 'retomados') return R.filter(c => retomadaAtiva(c) && casaBusca(c));
    if (grupo === 'confirmar') return listarVendasAConferir(R, vendaAConferir, busca);
    // Quem desistiu por falta da moto costuma ter prioridade baixa na IA ("nada a oferecer")
    if (grupo === 'estoque') return R.filter(c => perdeuPorFaltaTemAgora(c) && !(ocultar && isRetomado(c)) && casaBusca(c));
    if (grupo === 'chegou') return R.filter(c => querChegou(c) && !(ocultar && isRetomado(c)) && casaBusca(c));
    // Baixou o preço: já vem na ordem da regra (quem achou caro primeiro), que a tela mantém
    if (grupo === 'baixou') return avisarBaixa(R).map(x => x.c).filter(c => !(ocultar && isRetomado(c)) && casaBusca(c));
    // Pós-venda: base sem o período do topo; quem já comprou tem "comprou" registrado, então "ocultar" não se aplica
    if (grupo === 'posvenda') return posVendaDoDia(filaRows()).map(x => x.c).filter(casaBusca);
    // Recontato: base sem o período do topo; os bloqueios por registro já estão em podeRecontatar
    if (grupo === 'recontato') return recontatosDoDia(filaRows()).map(x => x.c).filter(casaBusca);
    if (grupo === 'semanuncio') return R.filter(c => esperaSemAnuncio(c) && !(ocultar && isRetomado(c)) && casaBusca(c));
    // Crédito negado tem lista própria (ignora prioridade e janela, como "perderam por falta") e sai de "Aguardando"
    if (grupo === 'finreprovado') return R.filter(c => finReprovado(c) && !(ocultar && isRetomado(c)) && casaBusca(c));
    return R.filter(c => {
        if (c._fechado || (ocultar && isRetomado(c))) return false;
        const est = cadencia(c);
        // Retorno combinado numa retomada aparece mesmo com prioridade baixa ou fora da janela
        if (!est.retorno && !prios.includes(c.prioridade)) return false;
        if (!est.retorno && janela && diasPendente(est) > Number(janela)) return false;
        if (grupo === 'hoje' && !['falhou', 'responder', 'vencido', 'hoje'].includes(est.estado)) return false;
        if (grupo === 'followups' && !['vencido', 'hoje'].includes(est.estado)) return false;
        if (grupo === 'aguardando' && (c.ultimo_autor !== 'lead' || finReprovado(c))) return false;
        if (grupo === 'esfriando' && c.ultimo_autor !== 'vendedor') return false;
        return casaBusca(c);
    });
}

function renderOpportunities(R) {
    const resumoFiltros = document.querySelector('#queueFilters > summary');
    resumoFiltros.textContent = `Prioridade e janela • ${document.querySelector('#oppPrioridade option:checked').textContent} • ${document.querySelector('#oppJanela option:checked').textContent}`;
    marcarAjustesFila();
    const f = lerFiltrosFila();
    const base = { ...f, ids: null, ocultar: true, busca: '' };
    const conta = (grupo, prios = f.prios) => filtrarOportunidades(R, { ...base, grupo, prios }).length;
    const registradas = R.filter(c => retomadaAtiva(c));
    const agendadas = registradas.filter(c => isRetomado(c) && !RESULTADOS[retomadaAtiva(c).resultado]?.encerra).length;
    document.getElementById('oppPeriodoNota').hidden = !(G.de || G.ate);
    if (typeof gerDesenharFaixasFila === 'function') gerDesenharFaixasFila();   // "Sem dono" e "Voltar a chamar" (gerente.js)

    // Segmented Queue Pills
    const pillsBar = document.getElementById('oppPillsBar');
    if (pillsBar) {
        const OPP_PILLS = [
            { id: 'fila_hoje', icone: 'zap', label: 'Fila de hoje' },
            { id: 'aguardando', icone: 'flame', label: 'Aguardando', destaque: true },   // sempre em cor de destaque (pedido do dono, 2026-10-22)
            { id: 'followups', icone: 'repeat', label: 'Follow-ups' },
            { id: 'esfriando', icone: 'snowflake', label: 'Esfriando' },
            { id: 'finreprovado', icone: 'ban', label: 'Fin. Reprovado' },
            { id: 'chegou', icone: 'sparkles', label: 'Chegou' },
            { id: 'baixou', icone: 'tag', label: 'Baixou o preço' },
            { id: 'posvenda', icone: 'star', label: 'Pós-venda' },
            { id: 'recontato', icone: 'refresh', label: 'Recontato' },
            { id: 'semanuncio', icone: 'package', label: 'Sem Anúncio' },
            { id: 'estoque', icone: 'moto', label: 'Estoque' },
            { id: 'confirmar', icone: 'check-circle', label: 'Confirmar' },
            { id: 'retomados', icone: 'pen', label: 'Retomados' },
            { id: 'todas', icone: 'globe', label: 'Todas' },
        ];
        pillsBar.innerHTML = OPP_PILLS.map(p => {
            const qtd = conta(p.id);
            const active = f.grupo === p.id && !f.ids ? 'active' : '';
            return `<button type="button" class="opp-pill ${active}${p.destaque ? ' opp-pill--destaque' : ''}" data-pill-grupo="${p.id}" aria-pressed="${active ? 'true' : 'false'}">
                ${p.icone ? ic(p.icone) : ''}<span>${p.label}</span>
                <span class="opp-pill-count">${fmt(qtd)}</span>
            </button>`;
        }).join('');
        pillsBar.querySelectorAll('.opp-pill').forEach(b => {
            b.addEventListener('click', () => {
                filtroIdsFila = null;
                document.getElementById('oppGrupo').value = b.dataset.pillGrupo;
                oppPage = 1;
                renderOpportunities(filaDaTela());
            });
        });
        mostrarPilulaAtiva(pillsBar);
    }

    // Banner "Chegaram fora do horário"
    const overnightBanner = document.getElementById('oppOvernightBanner');
    if (overnightBanner) {
        const leadsFora = R.filter(c => c._fora && c.ultimo_autor === 'lead' && !c._fechado && !isRetomado(c));
        if (leadsFora.length > 0) {
            overnightBanner.hidden = false;
            const um = leadsFora.length === 1;
            overnightBanner.innerHTML = `<span>${ic('moon')} <strong>${fmt(leadsFora.length)}</strong> ${um ? 'cliente escreveu' : 'clientes escreveram'} fora do horário e ${um ? 'aguarda' : 'aguardam'} retorno</span>
                <button type="button" class="btn-action" id="btnAtenderForaHorario">Atender esses clientes →</button>`;
            document.getElementById('btnAtenderForaHorario')?.addEventListener('click', () => {
                window.atenderListaEspecifica(leadsFora.map(c => c.id), 'Escreveram com a loja fechada');
            });
        } else {
            overnightBanner.hidden = true;
            overnightBanner.innerHTML = '';
        }
    }

    // Cada cartão aplica o filtro que reproduz exatamente o número dele; clicar de novo volta ao padrão
    const prioSel = f.prios.join(',');
    const ativo = (g, p) => !f.ids && f.grupo === g && (!p || prioSel === p);
    const filtro = (g, p) => () => ativo(g, p) ? aplicarFiltroFila('fila_hoje', 'alta,media') : aplicarFiltroFila(g, p);
    document.getElementById('oppKpis').innerHTML = [
        kpi('flame', fmt(conta('aguardando', ['alta'])), 'Aguardando resposta — alta', 'cliente escreveu por último', 'kpi-danger',
            null, filtro('aguardando', 'alta'), ativo('aguardando', 'alta')),
        kpi('hourglass', fmt(conta('aguardando', ['media'])), 'Aguardando resposta — média', 'cliente escreveu por último', 'kpi-warning',
            null, filtro('aguardando', 'media'), ativo('aguardando', 'media')),
        kpi('snowflake', fmt(conta('esfriando', ['alta'])), 'Esfriando — alta', 'vendedor falou por último e o cliente sumiu', 'kpi-cyan',
            null, filtro('esfriando', 'alta'), ativo('esfriando', 'alta')),
        kpi('ban', fmt(conta('finreprovado')), 'Financiamento reprovado', 'gargalo "Financ. Reprovado" • qualquer prioridade', 'kpi-danger',
            null, filtro('finreprovado'), ativo('finreprovado')),
        kpi('repeat', fmt(conta('followups')), 'Follow-ups para hoje', `cadência D+1 a D+21 e retornos combinados • prioridade ${f.prios.map(p => PRIORITY_LABELS[p].toLowerCase()).join('/')}`, 'kpi-accent',
            null, filtro('followups'), ativo('followups')),
        kpi('pen', fmt(registradas.length), 'Retomadas registradas', `${fmt(agendadas)} com retorno marcado • ${modoServidor ? 'time todo' : 'neste navegador'}`, 'kpi-success',
            null, filtro('retomados'), ativo('retomados')),
        kpi('check-circle', fmt(conta('confirmar')), 'Vendas a confirmar', 'a IA ou o RevendaMais indicam venda e ninguém confirmou', 'kpi-warning',
            null, filtro('confirmar'), ativo('confirmar')),
    ].join('');
    bindKpiActions('oppKpis');

    const lista = ordemDaFila(filtrarOportunidades(R, f), f);
    atualizarBotaoAtender(lista);   // é a mesma lista que o botão Atender abre
    oppListaIds = lista.map(c => c.id);
    atualizarModoFilaCelular();   // celular: a contagem do "Por dia" e a fila por dia, se estiver aberta

    document.getElementById('oppCount').textContent = `${fmt(lista.length)} oportunidade(s)`;
    const pages = Math.max(1, Math.ceil(lista.length / OPP_PAGE_SIZE));
    oppPage = Math.min(oppPage, pages);
    const slice = lista.slice((oppPage - 1) * OPP_PAGE_SIZE, oppPage * OPP_PAGE_SIZE);

    document.getElementById('oppBody').innerHTML = slice.length ? slice.map(c => {
        const r = retomadaAtiva(c);
        const novo = f.grupo === 'chegou' && c._estoque.find(chegouAgora);
        const naLoja = f.grupo === 'semanuncio' && c._semAnuncio[0];
        const baixa = f.grupo === 'baixou' && baixaDoLead(c);
        const pv = f.grupo === 'posvenda' && posVendaDoLead(c);
        const rec = f.grupo === 'recontato' && recontatoDoLead(c);
        const est = f.grupo === 'confirmar' ? { estado: 'confirmar', texto: c._vendaStatus === 'sugerida' ? 'A IA indica que comprou: confirme na ficha'
                : `O RevendaMais lançou a venda de uma ${c._vendaRM.nome} em ${formatDia(c._vendaRM.data)}: foi este cliente? Confira na ficha` }
            : novo ? { estado: 'hoje', texto: `Chegou ${novo.nome}${novo.preco_texto ? ' — ' + novo.preco_texto : ''} (há ${diasNoSite(novo)} dia(s))` }
            : naLoja ? { estado: 'hoje', texto: `Chegou ${naLoja.nome}: na loja desde ${formatDia(naLoja.entrada)}, ainda sem anúncio` }
            : rec ? { estado: 'hoje', texto: `${rec.label}${rec.it ? ': ' + rec.it.nome + (rec.it.preco_texto ? ' — ' + rec.it.preco_texto : '') : ''} • ${rec.dias} dias sem conversa` }
            : pv ? { estado: 'hoje', texto: `${pv.etapa.label}: comprou ${motoComprada(c)} há ${pv.dias} dias (${formatDia(dataDaVenda(c))})` }
            : baixa ? { estado: 'hoje', texto: `${baixa.it.nome} baixou ${reais(baixa.baixa.valor)} em ${formatDia(baixa.baixa.dia)}: de ${reais(baixa.baixa.de)} para ${reais(baixa.baixa.para)}${baixa.achouCaro ? ' • achou caro' : ''}` }
            : cadencia(c);
        const comDossie = dossieDoLead(c);
        const veiculo = [c.marca !== 'N/I' ? c.marca : '', c.modelo !== 'N/I' ? c.modelo : '', c.ano !== 'N/I' ? c.ano : ''].filter(Boolean).join(' ') || 'Moto não identificada';
        const botao = r
            ? `<button type="button" class="opp-reg feito" data-reg="${esc(c.id)}" title="${esc(descricaoRetomada(r) + ' — clique para registrar de novo')}" aria-label="Registrar nova retomada de ${esc(c.nome)}">${RESULTADOS[r.resultado] ? ic(RESULTADOS[r.resultado].icone) : ic('check-circle')}</button>`
            : `<button type="button" class="opp-reg" data-reg="${esc(c.id)}" title="Registrar retomada" aria-label="Registrar retomada de ${esc(c.nome)}">${ic('check-circle')}</button>`;
        return `<tr class="${isRetomado(c) ? 'row-done' : ''}" data-ficha="${esc(c.id)}" title="Clique para ver a Ficha Completa do Lead">
            <td>${botao}</td>
            <td><span class="badge badge-prio-${c.prioridade}">${PRIORITY_LABELS[c.prioridade]}</span></td>
            <td data-label="Cliente">
                <div><strong>${esc(c.nome)}</strong></div>
                <div class="cell-phone"><span>${esc(c.telefone)}</span>
                    <button type="button" class="btn-icon" data-action="copy" data-id="${esc(c.id)}" title="Copiar telefone" aria-label="Copiar o telefone de ${esc(c.nome)}">${ic('clipboard')}</button></div>
            </td>
            <td data-label="Moto / etapa"><div><strong>${esc(veiculo)}</strong></div>
                <span class="badge badge-funnel-${c.funil}">${FUNNEL_LABELS[c.funil]}</span>${tagEstoque(c)}</td>
            <td class="cell-date cadencia-${est.estado}" data-label="Situação / próximo toque">
                <div>${esc(est.texto)}</div>
                ${r ? `<div class="cell-sub cell-reg" title="${esc(descricaoRetomada(r))}">${ic('pen')} ${esc(descricaoRetomada(r, true))}</div>` : ''}
                <div class="cell-sub">${esc(janela24h(c))}</div>
            </td>
            <td data-label="Vendedor">${esc(shortName(c.vendedor_principal))}${desligado(c.vendedor_principal) ? ' <span class="tag-mini tag-parada" title="Vendedor desligado: lead para outro vendedor assumir">desligado</span>' : ''}</td>
            <td class="cell-next" data-label="Próximo passo">${esc(c.proximo_passo || '—')}</td>
            <td class="cell-actions">
                <a class="btn-icon btn-chatguru" data-action="chatguru" data-id="${esc(c.id)}" href="${esc(chatguruUrl(c.id) || '#')}" target="_blank" rel="noopener" title="Abrir conversa no ${sistemaDaConversa(c.id)}" aria-label="Abrir a conversa de ${esc(c.nome)} no ${sistemaDaConversa(c.id)}">${ic('message')}<span class="acao-rotulo">${sistemaDaConversa(c.id)}</span></a>
                ${c.whatsapp ? `<a class="btn-icon btn-whatsapp" href="${esc(whatsappUrl(c))}" target="_blank" rel="noopener" title="Abrir no WhatsApp" aria-label="Abrir ${esc(c.nome)} no WhatsApp">${ic('phone')}<span class="acao-rotulo">WhatsApp</span></a>` : ''}
                ${mensagemSugerida(c) ? `<button type="button" class="btn-icon" data-action="msg" data-id="${esc(c.id)}" title="${esc('Copiar mensagem sugerida:\n' + mensagemSugerida(c))}" aria-label="Copiar a mensagem sugerida para ${esc(c.nome)}">${ic('clipboard')}<span class="acao-rotulo">Mensagem</span></button>` : ''}
                ${comDossie ? `<a class="btn-icon" href="${esc(linkDossiePdf(comDossie))}" target="_blank" rel="noopener" title="${esc('Abrir o dossiê aprovado (PDF) da ' + comDossie.nome)}" aria-label="${esc('Abrir o dossiê aprovado (PDF) da ' + comDossie.nome)}">${ic('file-text')}<span class="acao-rotulo">Dossiê</span></a>` : ''}
                <button type="button" class="btn-view-lead" data-ficha="${esc(c.id)}">Ficha</button>
            </td>
        </tr>`;
    }).join('') : '<tr><td colspan="8" class="empty">Nenhum cliente com estes filtros. Amplie o grupo, a prioridade ou a janela para conferir outras pendências. <button type="button" class="btn-secondary vazio-acao" data-fila-ampliar>Ver todas as abertas</button></td></tr>';
    marcarCursorFila(false);

    renderPager('oppPagination', oppPage, pages, p => {
        oppPage = p;
        renderOpportunities(filaDaTela());
        // A página nova começa do primeiro cliente: o botão fica no pé da lista, e a lista seguia rolada até ele
        const alvo = document.querySelector('#content-opportunities .results-bar');
        const topo = alvo.getBoundingClientRect().top - alturaPresaNoTopo() - 12;
        if (topo < 0) window.scrollTo({ top: window.scrollY + topo, behavior: 'smooth' });
    });

    // Alternância Lista vs Kanban (Decisão d: mesma lista filtrada, 1 coluna por lead, aviso mostrando 50 de N)
    const tabWrap = document.querySelector('#content-opportunities .table-wrapper');
    const pagin = document.getElementById('oppPagination');
    const kanbanEl = document.getElementById('oppKanban');

    const noKanban = oppViewMode === 'kanban' && !matchMedia('(max-width: 768px)').matches;
    document.getElementById('filaAtalhos').hidden = noKanban || !slice.length;   // atalhos só andam na lista
    if (noKanban) {
        if (tabWrap) tabWrap.hidden = true;
        if (pagin) pagin.hidden = true;
        if (kanbanEl) {
            kanbanEl.hidden = false;
            const colunasKanban = distribuirFilaKanban(lista, f.grupo, {
                vendaAConferir,
                finReprovado,
                querChegou,
                querBaixou,
                querPosVenda,
                querRecontato,
                esperaSemAnuncio,
                perdeuPorFaltaTemAgora,
                retomadaAtiva,
                isRetomado,
                cadencia,
            }, 50);
            kanbanEl.innerHTML = colunasKanban.map(col => {
                return `<div class="opp-kanban-col" data-col="${col.key}">
                    <div class="opp-kanban-header">
                        ${col.icone ? ic(col.icone) : ''}<span>${col.label}</span>
                        <div class="opp-kanban-card-actions">
                            ${col.truncado ? `<span class="opp-kanban-truncado text-tone-muted">${esc(col.avisoTruncado)}</span>` : ''}
                            <span class="badge badge-sub">${fmt(col.total)}</span>
                        </div>
                    </div>
                    <div class="opp-kanban-list">
                        ${col.visiveis.length ? col.visiveis.map(c => {
                            const r = retomadaAtiva(c);
                            const est = cadencia(c);
                            const sla = duracaoDesde(c.ult_msg_cliente_iso || c.ultima_msg_iso);
                            const veiculo = [c.marca !== 'N/I' ? c.marca : '', c.modelo !== 'N/I' ? c.modelo : '', c.ano !== 'N/I' ? c.ano : ''].filter(Boolean).join(' ') || 'Moto não identificada';
                            const alerta = c.gargalo_desc || est.texto || 'Aguardando';
                            const botao = r
                                ? `<button type="button" class="opp-reg feito" data-reg="${esc(c.id)}" title="${esc(descricaoRetomada(r) + ' — clique para registrar de novo')}">${RESULTADOS[r.resultado] ? ic(RESULTADOS[r.resultado].icone) : ic('check-circle')}</button>`
                                : `<button type="button" class="opp-reg" data-reg="${esc(c.id)}" title="Registrar retomada" aria-label="Registrar retomada de ${esc(c.nome)}">${ic('check-circle')}</button>`;
                            return `<div class="opp-kanban-card ${isRetomado(c) ? 'row-done' : ''}" data-ficha="${esc(c.id)}">
                                <div class="opp-kanban-card-head">
                                    <span class="badge badge-prio-${c.prioridade}">${PRIORITY_LABELS[c.prioridade]}</span>
                                    <span class="opp-card-sla opp-card-sla--muted" title="Tempo desde a última mensagem">${ic('timer')} ${sla}</span>
                                </div>
                                <div class="opp-kanban-card-name">${esc(c.nome)}</div>
                                <div class="opp-kanban-card-moto">
                                    <strong>${esc(veiculo)}</strong> ${tagEstoque(c)}
                                </div>
                                <div class="opp-sla-banner">
                                    <span>${esc(alerta)}</span>
                                </div>
                                <div class="opp-kanban-card-foot">
                                    <div class="opp-kanban-card-seller">${esc(shortName(c.vendedor_principal))}</div>
                                    <div class="opp-kanban-card-actions">
                                        ${botao}
                                        <a class="btn-icon btn-chatguru" data-action="chatguru" data-id="${esc(c.id)}" href="${esc(chatguruUrl(c.id) || '#')}" target="_blank" rel="noopener" title="Abrir no ${sistemaDaConversa(c.id)}">${ic('message')}</a>
                                        <button type="button" class="btn-view-lead drawer-c2b-btn" data-ficha="${esc(c.id)}">Ficha</button>
                                    </div>
                                </div>
                            </div>`;
                        }).join('') + (col.truncado ? `<div class="opp-kanban-truncado-foot text-tone-muted">${esc(col.avisoTruncado)}</div>` : '') : vazioHTML('Nenhum lead nesta etapa.', { id: 'fila-ampliar', rotulo: 'Ver todas as abertas' })}
                    </div>
                </div>`;
            }).join('');
        }
    } else {
        if (tabWrap) tabWrap.hidden = false;
        if (pagin) pagin.hidden = false;
        if (kanbanEl) kanbanEl.hidden = true;
    }

    // Pendências por vendedor (todos os grupos)
    const abertas = filtrarOportunidades(R, { ...f, grupo: 'todas', busca: '' });
    const vend = contar(abertas, c => c.vendedor_principal).map(([v]) => v);
    mkChart('chartOppSeller', {
        type: 'bar',
        data: {
            labels: vend.map(v => shortName(v) + (desligado(v) ? ' (desligado)' : '')),
            datasets: ['alta', 'media', 'baixa'].filter(p => abertas.some(c => c.prioridade === p)).map(p => ({
                label: 'Prioridade ' + PRIORITY_LABELS[p].toLowerCase(),
                data: vend.map(v => abertas.filter(c => c.vendedor_principal === v && c.prioridade === p).length),
                backgroundColor: { alta: '#ff453a', media: '#ffcc00', baixa: '#8e8e93' }[p],
                borderRadius: 4,
            })),
        },
        options: {
            responsive: true, indexAxis: 'y',
            plugins: { legend: { position: 'top' } },
            scales: { x: { stacked: true, beginAtZero: true }, y: { stacked: true } },
            ...onChartClick(i => { G.vendedor = vend[i]; onGlobalChange(); }),
        },
    });

    renderResultadoRetomadas(R);
    renderTemplates();
    renderCadenciaMedida();
}

// Quando retomar (2026-10-21): resposta e compra depois de cada follow-up, por intervalo e por hora, medidas em todas
// as conversas por scripts/cadencia_retomada.py (cadencia_retomada.js, só números agregados). Só aponta uma faixa
// quando o piso dela (mínimo provável, 95%) passa a média: com poucos casos, uma taxa alta pode ser sorte.
const ROTULO_INTERVALO = { 1: '1 dia', 2: '2 dias', '3-4': '3 a 4 dias', '5-7': '5 a 7 dias', '8-14': '8 a 14 dias', '15+': '15 dias ou mais' };
const ROTULO_HORA = { '08-10': '8h às 10h', '10-12': '10h às 12h', '12-14': '12h às 14h', '14-16': '14h às 16h', '16-18': '16h às 18h', '18-21': '18h às 21h', fora: 'Fora do horário' };
function renderCadenciaMedida() {
    const card = document.getElementById('cardCadencia');
    const M = window.CADENCIA_MEDIDA;
    if (!card) return;
    card.hidden = !(M && M.total && M.total.toques);
    if (card.hidden) return;
    const pctx = v => v == null ? '—' : `${Math.round(v * 100)}%`;
    const linhas = (tab, rotulos) => Object.keys(rotulos).filter(k => tab[k])
        .map(k => ({ faixa: rotulos[k], n: tab[k].n, taxa: tab[k].taxa, minimo: tab[k].minimo, compras: tab[k].compras }));
    const cols = titulo => [
        { key: 'faixa', label: titulo },
        { key: 'n', label: 'Follow-ups', num: true, fmt: fmt },
        { key: 'taxa', label: 'Responderam em 48 h', num: true, fmt: pctx },
        { key: 'minimo', label: 'Mínimo provável', num: true, fmt: pctx, title: 'Piso da taxa com 95% de confiança: com poucos casos, uma taxa alta pode ser sorte' },
        { key: 'compras', label: 'Compraram em 21 dias', num: true, fmt: fmt },
    ];
    renderDataTable('tblCadIntervalo', cols('Dias desde o toque anterior'), linhas(M.intervalo || {}, ROTULO_INTERVALO));
    renderDataTable('tblCadHora', cols('Hora do follow-up'), linhas(M.hora || {}, ROTULO_HORA));
    const r = M.recomendacao || {};
    const achados = [r.intervalo && `intervalo de ${ROTULO_INTERVALO[r.intervalo]}`, r.hora && `das ${ROTULO_HORA[r.hora]}`,
        r.dia_semana && `${r.dia_semana}`].filter(Boolean);
    document.getElementById('cadenciaInfo').textContent =
        `${fmt(M.total.toques)} follow-ups medidos em todas as conversas: ${pctx(M.total.taxa)} tiveram resposta em até 48 h `
        + `e ${fmt(M.total.compras)} terminaram em compra em até 21 dias. `
        + (achados.length ? `Responde mais: ${achados.join(', ')}.`
            : 'Ainda não há diferença confiável entre as faixas (o mínimo provável de nenhuma passa a média), então a cadência atual — 1, 3, 7, 14 e 21 dias — continua.')
        + ` Medido em ${formatDate(M.gerado_em)}; não segue os filtros do topo.`;
}

function renderTemplates() {
    const linhas = (D.templates_retomada || []).map(t => ({ ...t, taxa: t.enviados ? t.respondidos / t.enviados : null }));
    renderDataTable('tblTemplates', [
        { key: 'texto', label: 'Template (texto enviado)' },
        { key: 'enviados', label: 'Enviados', num: true, fmt: fmt },
        { key: 'taxa', label: 'Responderam', num: true, html: r => pctComN(r.taxa, r.enviados), good: v => v != null && v >= 0.6 },
    ], linhas, { sort: 'taxa' });
}

// Por quem registrou, no período do topo (pela data do registro). Mostra o que aconteceu DEPOIS da
// retomada; não prova que a resposta ou a venda aconteceram por causa dela.
function renderResultadoRetomadas(R) {
    const noPeriodo = r => (!G.de || (r.em || '').slice(0, 10) >= G.de) && (!G.ate || (r.em || '').slice(0, 10) <= G.ate);
    const novo = quem => ({ quem, registros: 0, clientes: new Set(), responderam: new Set(), avancos: 0, perdidos: 0, vendas: new Set() });
    const por = {}, time = novo('Time');
    // O contato de pós-venda é com quem já comprou: não é retomada e não entra nesta conta
    R.forEach(c => (retomadas[c.id] || []).filter(r => r.resultado !== 'pos_venda' && noPeriodo(r)).forEach(r => {
        const quem = r.por || '—';
        [por[quem] = por[quem] || novo(quem), time].forEach(p => {
            p.registros++;
            p.clientes.add(c.id);
            if (c.ult_msg_cliente_iso && c.ult_msg_cliente_iso > r.em) p.responderam.add(c.id);
            if (r.resultado === 'proposta' || r.resultado === 'visita') p.avancos++;
            if (r.resultado === 'perdido') p.perdidos++;
            const v = vendaConfirmada(c);
            if (v && v.data >= (r.em || '').slice(0, 10)) p.vendas.add(c.id);
        });
    }));
    const linha = p => ({ quem: p.quem, registros: p.registros, clientes: p.clientes.size,
        responderam: p.clientes.size ? p.responderam.size / p.clientes.size : null, avancos: p.avancos, perdidos: p.perdidos, vendas: p.vendas.size });
    document.getElementById('retomadasInfo').textContent = time.registros
        ? `${fmt(time.registros)} registro(s) em ${fmt(time.clientes.size)} cliente(s)${G.de || G.ate ? ' no período' : ''}: ${pct(time.responderam.size, time.clientes.size)} responderam depois e ${fmt(time.vendas.size)} viraram venda confirmada. É o que aconteceu depois da retomada, não prova de que foi por causa dela.`
        : 'Nenhuma retomada registrada no período. Use o botão de registrar na fila (ou "Registrar retomada" na ficha) para anotar o resultado de cada contato.';
    renderDataTable('tblRetomadas', [
        { key: 'quem', label: 'Quem registrou' },
        { key: 'registros', label: 'Registros', num: true, fmt: fmt },
        { key: 'clientes', label: 'Clientes', num: true, fmt: fmt },
        { key: 'responderam', label: 'Responderam depois', num: true, fmt: v => v == null ? '—' : pctN(v), title: '% dos clientes retomados que mandaram mensagem depois do registro' },
        { key: 'avancos', label: 'Propostas / visitas', num: true, fmt: fmt },
        { key: 'perdidos', label: 'Perdidos', num: true, fmt: fmt },
        { key: 'vendas', label: 'Vendas depois', num: true, fmt: fmt, title: 'Clientes com venda confirmada com data igual ou posterior à retomada' },
    // Sem ranking (spec 019 C): ordem alfabética; quem não é gerente vê a própria linha e o time
    ], Object.values(por).filter(l => gerenteDoChecklist() || l.quem === usuarioAtual).map(linha),
        { sort: 'quem', dir: 'asc', footer: time.registros ? linha(time) : null,
          vazio: { texto: 'Nenhuma retomada registrada no período.', acao: { id: 'fila', rotulo: 'Abrir a fila para registrar' } } });
}
