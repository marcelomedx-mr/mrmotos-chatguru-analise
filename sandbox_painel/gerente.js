/* Gestão do gerente e inteligência comercial na tela (spec 019, frentes E e G).
 * - Gestão (Atendimento › Gestão, só o gerente): acessos ao painel (desligar e religar sem apagar), folgas por vendedor,
 *   horário da loja (vale da próxima segunda) e a carteira de quem saiu (Redistribuir, com prévia antes de gravar).
 * - "Atualizar agora" (Atualizações e pendências, só o gerente): o que vai rodar e o estado; o lote pago da IA só sai
 *   com o número de conversas que o gerente viu e confirmou.
 * - Fila "Sem dono" (Oportunidades, vendedor e gerente) com "Assumir"; "Voltar a chamar" com as voltas por motivo.
 * - Inteligência (Visão Geral › Inteligência, só o gerente) e "Hoje às 8h" (Visão Geral › Hoje, cada um a sua lista).
 * - Motivo da perda (GER_MOTIVOS_PERDA) e o registro de "copiou a mensagem sugerida" (gerRegistrarCopia), usados no app.js, no fila.js e no atender.js.
 * Quem decide o que cada login pode é o servidor (as recusas dele aparecem na tela); a tela só não oferece o que ele
 * recusaria. Sem ranking: listas de pessoas em ordem alfabética. Nomes globais com os prefixos "ger" e "intel". */

// ── regras de tela (puras: tests/regras_gerente.js) ─────────────────────────────────────────────────────────────

const GER_DONO = 'marcelo';   // o login do dono (servidor.DONO): o acesso dele não sai pela tela
const GER_NOMES_DIAS = ['Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado', 'Domingo'];
const GER_HORARIO_FABRICA = { 0: [8, 18], 1: [8, 18], 2: [8, 18], 3: [8, 18], 4: [8, 18], 5: [8, 12], 6: null };
const GER_FOLGA_ANTES = 60, GER_FOLGA_DEPOIS = 366;   // a janela que o servidor aceita (FOLGA_DIAS_ANTES/DEPOIS)
// Motivo da perda no registro "perdido" (servidor.MOTIVOS_PERDA, na mesma ordem; tests/test_gerente_tela_019.py confere)
const GER_MOTIVOS_PERDA = [
    ['preco', 'Achou caro'], ['outra_loja', 'Comprou em outra loja'], ['credito_negado', 'Crédito negado'],
    ['sem_resposta', 'Parou de responder'], ['desistiu', 'Desistiu de comprar'], ['outro', 'Outro motivo'],
];

function gerMotivoTexto(codigo) {
    const m = GER_MOTIVOS_PERDA.find(x => x[0] === codigo);
    return m ? m[1] : '';
}

function gerFaixaValida(f) {
    return Array.isArray(f) && f.length === 2 && Number.isInteger(f[0]) && Number.isInteger(f[1]) && f[0] >= 0 && f[0] < f[1] && f[1] <= 24;
}

// Horário que vale hoje, do data.js ("horario_loja", montado pelo servidor). Sem ele, ou com um dia estragado, o de fábrica
function gerHorarioDaTela(horarioLoja) {
    const dias = horarioLoja && horarioLoja.vigente && horarioLoja.vigente.dias;
    let lido = null;
    if (dias && typeof dias === 'object') {
        lido = {};
        for (let i = 0; i < 7; i++) {
            const f = dias[i];
            if (f === null) lido[i] = null;
            else if (gerFaixaValida(f)) lido[i] = [f[0], f[1]];
            else { lido = null; break; }
        }
        if (lido && !Object.values(lido).some(Boolean)) lido = null;
    }
    const d = lido || JSON.parse(JSON.stringify(GER_HORARIO_FABRICA));
    return { semana: d[0] || null, sabado: d[5] || null, dias: d };
}

// Fora do horário da loja? (dia 0 = segunda; null sem o dia ou a hora)
function gerForaDoHorario(diaSemana, hora, horario) {
    if (diaSemana == null || hora == null) return null;
    const f = ((horario && horario.dias) || GER_HORARIO_FABRICA)[diaSemana];
    return !f || hora < f[0] || hora >= f[1];
}

// As 7 linhas do formulário ({abre, de, ate}) no formato do servidor, com os motivos de recusa dele em português simples
function gerDiasDoFormulario(linhas) {
    if (!Array.isArray(linhas) || linhas.length !== 7) return { erro: 'Informe os 7 dias da semana.' };
    const dias = {};
    for (let i = 0; i < 7; i++) {
        const l = linhas[i] || {};
        if (!l.abre) { dias[i] = null; continue; }
        if (i === 6) return { erro: 'Domingo fica fechado: a semana do jogo vai de segunda a sábado.' };
        const faixa = [Number(l.de), Number(l.ate)];
        if (!gerFaixaValida(faixa)) return { erro: `${GER_NOMES_DIAS[i]}: a loja abre antes de fechar (horas de 0 a 24).` };
        dias[i] = faixa;
    }
    if (!Object.values(dias).some(Boolean)) return { erro: 'A loja precisa abrir em pelo menos um dia.' };
    return { dias };
}

function gerIso(d) {
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}
function gerSomarDias(iso, n) {
    const d = new Date(iso + 'T12:00:00');
    d.setDate(d.getDate() + n);
    return gerIso(d);
}
function gerDiaMes(iso) { return iso ? `${String(iso).slice(8, 10)}/${String(iso).slice(5, 7)}` : ''; }
function gerHora(iso) { return iso ? String(iso).slice(11, 16) : ''; }

function gerJanelaFolga(hoje) {
    return { de: gerSomarDias(hoje, -GER_FOLGA_ANTES), ate: gerSomarDias(hoje, GER_FOLGA_DEPOIS) };
}

// Calendário de um mês (mes0: 0 = janeiro) em semanas de segunda a domingo; editável dentro da janela do servidor e fora
// do domingo (a loja fecha)
function gerMesCalendario(ano, mes0, folgas, hoje) {
    const marcadas = new Set(folgas || []);
    const janela = gerJanelaFolga(hoje);
    const primeiro = new Date(ano, mes0, 1, 12);
    let d = new Date(ano, mes0, 1 - ((primeiro.getDay() + 6) % 7), 12);
    const semanas = [];
    do {
        const semana = [];
        for (let i = 0; i < 7; i++) {
            const iso = gerIso(d);
            semana.push({ iso, dia: d.getDate(), doMes: d.getMonth() === mes0, folga: marcadas.has(iso), hoje: iso === hoje,
                domingo: i === 6, editavel: i !== 6 && iso >= janela.de && iso <= janela.ate });
            d = new Date(d.getFullYear(), d.getMonth(), d.getDate() + 1, 12);
        }
        semanas.push(semana);
    } while (d.getMonth() === mes0);
    return { titulo: primeiro.toLocaleDateString('pt-BR', { month: 'long', year: 'numeric' }), semanas };
}

function gerProximasFolgas(dias, hoje) {
    return [...(dias || [])].filter(d => d >= hoje).sort();
}

// Acessos: as recusas do servidor (_post_acesso), para o botão já vir desligado com o motivo
function gerPodeMudarAcesso(login, info, { eu, euDono }) {
    const ativo = !info || info.ativo !== false;
    if (login === eu && ativo) return { pode: false, motivo: 'Este é o seu próprio acesso: não dá para desligar.' };
    if (login === GER_DONO && ativo) return { pode: false, motivo: 'O acesso do dono não sai pela tela.' };
    if (info && info.gerente && !euDono) return { pode: false, motivo: 'O acesso de outro gerente só o dono muda.' };
    return { pode: true, motivo: '' };
}

function gerPapelDoLogin(info) {
    if (!info) return '';
    if (info.gerente) return 'Gerente';
    if (info.escopo === 'time' || !info.vendedor) return 'Sem vendedor ligado · vê só os números do time';
    return info.escopo === 'carteira' ? 'Vendedor · vê só os clientes dele' : 'Vendedor · vê a loja toda';
}

function gerSituacaoDoLogin(info) {
    if (info && info.ativo === false) {
        return 'Desligado' + (info.desligado_em ? ' em ' + gerDiaMes(info.desligado_em) : '') + (info.desligado_por ? ' por ' + info.desligado_por : '');
    }
    return info && info.convite_pendente ? 'Ligado · ainda não criou a senha' : 'Ligado';
}

function gerLoginsEmOrdem(usuarios) {
    return Object.entries(usuarios || {}).sort((a, b) => a[0].localeCompare(b[0], 'pt-BR')).map(([login, info]) => ({ login, ...info }));
}

// Prévia da redistribuição em português (por pessoa em ordem alfabética, nunca por desempenho)
function gerResumoPrevia(previa, curto) {
    const nome = curto || (n => n);
    const plano = (previa && previa.plano) || [];
    const contagem = {};
    plano.forEach(p => { contagem[p.para] = (contagem[p.para] || 0) + 1; });
    const porPessoa = Object.keys(contagem).sort((a, b) => a.localeCompare(b, 'pt-BR')).map(para => ({ para, n: contagem[para] }));
    const total = plano.length, ficam = (previa && previa.ficam_sem_dono) || 0, encerradas = (previa && previa.encerradas) || 0;
    const partes = [];
    if (total) partes.push(`${total} ${total === 1 ? 'conversa quente vai' : 'conversas quentes vão'} para: ${porPessoa.map(p => `${nome(p.para)} ${p.n}`).join(', ')}.`);
    else if (ficam || encerradas) partes.push('Nenhuma conversa quente para dividir.');
    // As abertas frias ou antigas vão para Sem dono (decisão do dono na spec 019); as encerradas ficam no histórico
    if (ficam) partes.push(`${ficam} ${ficam === 1 ? 'fria ou antiga vai' : 'frias ou antigas vão'} para Sem dono.`);
    if (encerradas) partes.push(`${encerradas} ${encerradas === 1 ? 'encerrada fica' : 'encerradas ficam'} no histórico de quem saiu.`);
    return { total, ficam, encerradas, gravar: total + ficam, porPessoa, texto: partes.join(' ') || 'Nenhuma conversa na carteira.' };
}

// "Atualizar agora": o que a tela mostra a partir de GET /api/atualizar-agora
function gerTelaAtualizar(estado) {
    const e = estado || {};
    const pedido = e.pedido || {}, ia = e.ia || {};
    const u = pedido.ultimo;
    const base = {
        ultimo: u && u.concluido_em ? (u.ok ? `Última atualização pedida terminou às ${gerHora(u.concluido_em)}.`
            : `Última atualização pedida: ${gerHora(u.concluido_em)}, não terminou. Veja as pendências abaixo.`) : '',
        vaiRodar: e.vai_rodar || [], naoRoda: e.nao_roda || [], confirmar: null, botao: null,
    };
    const vigia = (e.vigia || {}).estado;
    if (vigia === 'parado' || vigia === 'falha') {
        return { ...base, situacao: 'parado', titulo: 'A atualização automática está parada',
            texto: 'Reinicie o painel no computador da loja para voltar a atualizar.' };
    }
    // Vigia esperando a trava de outra cópia ou sem sinal: o servidor recusaria o pedido; a tela diz o motivo dele
    if (e.motivo_vigia && !pedido.rodando && !pedido.aguardando) {
        return { ...base, situacao: 'indisponivel', titulo: 'Atualizar agora indisponível', texto: e.motivo_vigia };
    }
    if (pedido.rodando) {
        return { ...base, situacao: 'rodando', titulo: 'Atualizando agora',
            texto: `Começou às ${gerHora(pedido.rodando.iniciado_em)}${pedido.rodando.por ? `, pedido por ${pedido.rodando.por}` : ''}. Pode continuar usando o painel.` };
    }
    if (pedido.aguardando) {
        return { ...base, situacao: 'na_fila', titulo: 'Atualização pedida',
            texto: `Pedido às ${gerHora(pedido.aguardando.pedido_em)}: começa assim que a rodada de agora terminar.` };
    }
    const botao = e.pode_pedir ? 'Atualizar agora' : null;
    const n = Number.isInteger(ia.aguardando_confirmacao) ? ia.aguardando_confirmacao : null;
    if (n != null) {
        return { ...base, situacao: 'confirmar', botao, titulo: 'A IA espera a sua confirmação',
            texto: '"Atualizar agora" traz as conversas novas sem a IA paga.',
            confirmar: { pendentes: n, texto: `A última rodada deixou ${n} conversas esperando a IA. Mandar todas custa (lote pago): só confirme se quiser analisar agora. `
                + `Até você confirmar, nenhuma rodada manda esse lote pago, nem as automáticas; se as pendentes caírem para até ${ia.limite_sem_confirmar || 500}, a IA volta a rodar sozinha.` } };
    }
    return { ...base, situacao: 'pronto', botao, titulo: 'Atualizar agora',
        texto: ia.sem_contagem ? 'Um lote da IA ainda está no Google: a confirmação aparece aqui quando ele voltar.'
            : `Busca as conversas novas e refaz a fila. A IA só roda sozinha com até ${ia.limite_sem_confirmar || 500} conversas; acima disso, ela espera você confirmar.` };
}

// Corpo do POST: {} (rodada leve) ou {confirmar_lote, pendentes} com o número que está na tela; null quando não dá
function gerCorpoAtualizar(estado, confirmarLote) {
    const t = gerTelaAtualizar(estado);
    if (!estado || !estado.pode_pedir || ['parado', 'indisponivel', 'rodando', 'na_fila'].includes(t.situacao)) return null;
    if (!confirmarLote) return {};
    return t.confirmar ? { confirmar_lote: true, pendentes: t.confirmar.pendentes } : null;
}

// Fila "Sem dono": a linha sem nome nem telefone (o servidor não manda; quem assume passa a ver tudo)
function gerMinutosEntre(de, ate) {
    const p = iso => { const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso || ''); return m ? new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5]) : null; };
    const a = p(de), b = p(ate);
    return a && b ? Math.max(0, Math.round((b - a) / 60000)) : null;
}
function gerHaQuanto(min) {
    if (min == null) return '';
    if (min < 60) return `${min} min`;
    const h = Math.floor(min / 60);
    if (h < 24) return `${h} h`;
    const d = Math.floor(h / 24);
    return d === 1 ? '1 dia' : `${d} dias`;
}
function gerLinhaSemDono(item, agoraISO) {
    const titulo = [item.marca, item.modelo].filter(v => v && v !== 'N/I').join(' ') || 'Moto não identificada';
    const espera = gerHaQuanto(gerMinutosEntre(item.chegou_em, agoraISO));
    const quando = espera && (item.de_quem_saiu ? `cliente de quem saiu, escreveu de novo há ${espera}` : `chegou há ${espera}`);
    const sub = [quando, item.canal, item.msgs_lead ? `${item.msgs_lead} ${item.msgs_lead === 1 ? 'mensagem' : 'mensagens'}` : '']
        .filter(Boolean).join(' • ');
    return { titulo, sub };
}

// ── inteligência (números prontos do 03; a tela só escreve) ──

function intelPct(t) {
    if (t == null || !isFinite(t)) return '—';
    const v = t * 100;
    return v.toLocaleString('pt-BR', { maximumFractionDigits: v < 10 ? 1 : 0 }) + '%';
}
function intelReais(v, casas = 2) {
    return v == null ? '—' : 'R$ ' + Number(v).toLocaleString('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas });
}
function intelFaixaReais(a, b) {
    if (a == null) return '—';
    return b == null || Math.abs(a - b) < 0.005 ? intelReais(a) : `${intelReais(a)} a ${intelReais(b)}`;
}

// A dúvida de uma taxa com poucos casos, sem esconder o número (faixa provável de 95%)
function intelDuvida(it) {
    if (!it || !it.pouca_amostra) return '';
    if (!it.faixa_provavel) return 'sem casos ainda';
    const n = it.leads ?? it.decididos ?? it.medidas;
    return `poucos casos${n != null ? ` (${n})` : ''}: pode ser de ${intelPct(it.faixa_provavel[0])} a ${intelPct(it.faixa_provavel[1])}`;
}

function intelManchete(pr) {
    const c = pr && pr.comparacao;
    if (!c || !c.vezes) return '';
    const rotulo = f => ((pr.faixas || []).find(x => x.faixa === f) || {}).rotulo || f;
    const vezes = Number(c.vezes).toLocaleString('pt-BR', { maximumFractionDigits: 1 });
    return `Quem recebe resposta em ${rotulo(c.de)} compra ${vezes} vezes mais do que quem espera ${rotulo(c.para)}.`
        + (c.confiavel ? '' : ' Ainda pode ser acaso: poucos casos.');
}

function intelCusto(c) {
    if (!c) return null;
    const aviso = c.aviso === 'passou'
        ? { nivel: 'perigo', texto: `Já passou do orçamento: ${intelReais(c.brl_max ?? c.brl_min)} de ${intelReais(c.orcamento_brl)}.` }
        : c.aviso === 'vai_passar'
            ? { nivel: 'atencao', texto: `No ritmo de hoje, o mês fecha em ${intelReais(c.projecao_brl)}: passa do orçamento de ${intelReais(c.orcamento_brl)}.` }
            : null;
    return { gasto: intelFaixaReais(c.brl_min, c.brl_max),
        porVenda: c.por_venda_min == null ? 'sem venda confirmada no mês ainda' : `${intelFaixaReais(c.por_venda_min, c.por_venda_max)} por venda`,
        aviso };
}

// "Hoje às 8h": o gerente recebe o bloco inteiro (loja e a lista de cada vendedor, em `de`); os outros, só a própria (itens)
function intelResumo8h(bloco, quem, hoje) {
    const r = bloco && bloco.resumo_8h;
    if (!r) return null;
    let itens, total;
    if (Array.isArray(r.itens) && !r.vendedores) { itens = r.itens; total = r.total; }
    else if (quem && quem.de) { itens = (r.vendedores || {})[quem.de] || []; total = (r.total_por_vendedor || {})[quem.de]; }
    else { itens = r.loja || []; total = r.total; }
    return { itens, total: total ?? itens.length, dia: r.dia || null, em: r.em || null, como: r.como || '',
        velha: !!r.dia && r.dia !== hoje, antesDas8: !r.em };
}
function intelVendedoresDoResumo(bloco) {
    const r = bloco && bloco.resumo_8h;
    return Object.keys((r && r.vendedores) || {}).sort((a, b) => a.localeCompare(b, 'pt-BR'));
}

function intelVoltaTexto(v) {
    switch (v && v.acao) {
        case 'avisar_mais_barata':
            return v.moto && v.moto.nome ? `Avisar: entrou ${v.moto.nome}${v.moto.preco ? ' por ' + intelReais(v.moto.preco, 0) : ''}`
                : 'Avisar: entrou moto mais barata do modelo';
        case 'tentar_credito': return 'Chamar de novo: tentar outro banco ou mais entrada';
        case 'ultima_tentativa': return 'Mandar uma última mensagem com novidade do estoque';
        case 'perguntar_de_novo': return 'Perguntar se ainda pensa em moto';
        default: return 'Ver a conversa antes de chamar';
    }
}
// Mais antiga primeiro (nunca por vendedor)
function intelVoltasEmOrdem(voltas) {
    return [...(voltas || [])].sort((a, b) => (a.perdido_em || '').localeCompare(b.perdido_em || '') || String(a.id).localeCompare(String(b.id)));
}

// ── tela ────────────────────────────────────────────────────────────────────────────────────────────────────────

const gerEstado = { usuarios: null, folgas: null, horario: null, previa: null, semDono: null, atualizar: null, erros: {},
    folgaVendedor: '', folgaMes: null, redistribuirDe: '', redistribuirPara: null, confirmandoLote: null, resumoDe: '',
    assumidos: new Set(), precisaRecarregar: false, semDonoEm: 0, timerAtualizar: null };

function gerNoServidor() { return typeof modoServidor !== 'undefined' && modoServidor; }
function gerEhGerente() { return gerNoServidor() && ehGerenteAtual === true; }
function gerVendedorDoLogin() { return gerNoServidor() ? vendedorAtual || '' : ''; }
function gerCurto(n) { return typeof shortName === 'function' ? shortName(n) : n; }
function gerSemPonto(texto) { return String(texto || '').replace(/\.$/, ''); }
function gerComo(texto, titulo = 'Como calculamos') {
    return texto ? `<details class="ger-como"><summary>${ic('help')} ${esc(titulo)}</summary><p>${esc(texto)}</p></details>` : '';
}
function gerVazio(texto, acao = '') { return `<div class="ger-vazio"><p>${esc(texto)}</p>${acao}</div>`; }
function gerCabeca(id, icone, titulo, extra = '') {
    return `<div class="bento-card-head"><h3 class="chart-title" id="${id}Titulo">${ic(icone)} ${esc(titulo)}</h3>${extra}</div>`;
}
function gerCarregando(texto = 'Carregando…') { return `<p class="chart-help ger-carregando" role="status">${esc(texto)}</p>`; }
function gerErroCard(texto, acao = 'data-ger-recarregar') {
    return `<p class="form-erro" role="alert">Não deu para carregar: ${esc(gerSemPonto(texto))}.</p>
        <button type="button" class="btn-secondary" ${acao}>Tentar de novo</button>`;
}
// Erro de uma ação no próprio cartão, perto de onde ela foi feita (nada de alert)
function gerMostrarErro(perto, texto) {
    const card = (perto && perto.closest('.ger-card, .ger-faixa, .ger-atualizar, .intel-card')) || null;
    if (!card) { mostrarAviso(texto, { tipo: 'erro' }); return; }   // longe de um cartão: aviso de erro (6 s, marcado)
    let p = card.querySelector(':scope > .ger-erro');
    if (!p) {
        p = document.createElement('p');
        p.className = 'form-erro ger-erro';
        p.setAttribute('role', 'alert');
        card.appendChild(p);
    }
    p.textContent = texto;
    p.hidden = false;
}

async function gerGet(url) {
    const r = await pedirAPI(url, { signal: AbortSignal.timeout(10000) });
    let dados = null;
    try { dados = await r.json(); } catch (e) { /* sem corpo: o status decide */ }
    if (sessaoTerminou(r)) { definirConexao('expirada'); throw new Error('Sua sessão terminou. Entre novamente'); }
    if (!r.ok) throw new Error((dados && dados.erro) || `o servidor recusou (código ${r.status})`);
    return dados;
}

// Vistas só do gerente: Gestão (Atendimento), Inteligência e Relatório do dia (Visão Geral); "Atualizar agora" na janela
// de atualizações. O Relatório do dia segue o gerenteNoPainel (app.js), como antes no cartão do Time: sem login (arquivo
// aberto no computador do dono) ele aparece
function gerVisibilidade() {
    const gerente = gerEhGerente();
    const intel = gerente && !!(D.inteligencia && D.inteligencia.primeira_resposta);
    [['gestao', gerente, 'sellers', 'visaoGestao'], ['inteligencia', intel, 'overview', 'visaoInteligencia'],
        ['dia', gerenteNoPainel(), 'overview', 'visaoDia']].forEach(([visao, ver, aba, id]) => {
        document.querySelectorAll(`[data-visao="${visao}"]`).forEach(b => { b.hidden = !ver; });
        const grupo = document.getElementById(id);
        if (grupo && !ver && !grupo.hidden && typeof primeiraVisao === 'function') primeiraVisao(aba);
    });
    const at = document.getElementById('atualizarAgora');
    if (at) at.hidden = !gerente;
}

// Chamado pelo fila.js quando o servidor responde quem é o login (sincronizar)
function gerAoConectar() {
    gerVisibilidade();
    renderHoje8h();
    renderInteligencia();
    gerBuscarSemDono(true);
    gerDesenharFaixaVoltas();
    if (currentTab === 'sellers') renderGestao();
}

// ── Gestão (Atendimento › Gestão) ──

function renderGestao() {
    gerVisibilidade();
    const raiz = document.getElementById('gestaoConteudo');
    if (!raiz) return;
    if (!gerEhGerente()) { raiz.innerHTML = ''; delete raiz.dataset.montado; return; }
    if (document.getElementById('visaoGestao')?.hidden) return;   // vista fechada não consulta o servidor; abrir a vista chama de novo
    if (!raiz.dataset.montado) {
        raiz.dataset.montado = '1';
        raiz.innerHTML = ['gerAcessos', 'gerHorario', 'gerFolgas', 'gerRedistribuir'].map(id =>
            `<section class="chart-card bento-span-6 ger-card" id="${id}" aria-labelledby="${id}Titulo"></section>`).join('')
            + '<section class="chart-card bento-span-12 ger-card" id="gerSemDonoGestao" aria-labelledby="gerSemDonoGestaoTitulo"></section>';
    }
    gerCarregarGestao();
}

async function gerCarregarGestao() {
    gerDesenharGestao();
    const tarefas = [['usuarios', '/api/usuarios', r => r], ['folgas', '/api/folgas', r => (r && r.folgas) || {}],
        ['horario', '/api/horario-loja', r => r]];
    await Promise.all(tarefas.map(async ([chave, url, pegar]) => {
        try { gerEstado[chave] = pegar(await gerGet(url)); delete gerEstado.erros[chave]; }
        catch (e) { gerEstado.erros[chave] = e.message; }
    }));
    gerDesenharGestao();
    gerBuscarSemDono(true);
    if (gerEstado.redistribuirDe) gerBuscarPrevia();
}

function gerDesenharGestao() {
    gerDesenharAcessos();
    gerDesenharHorario();
    gerDesenharFolgas();
    gerDesenharRedistribuir();
    gerDesenharSemDonoGestao();
}

function gerDesenharAcessos() {
    const el = document.getElementById('gerAcessos');
    if (!el) return;
    const cab = gerCabeca('gerAcessos', 'shield', 'Acessos ao painel');
    if (gerEstado.erros.usuarios) { el.innerHTML = cab + gerErroCard(gerEstado.erros.usuarios); return; }
    if (!gerEstado.usuarios) { el.innerHTML = cab + gerCarregando(); return; }
    const lista = gerLoginsEmOrdem(gerEstado.usuarios);
    const quem = { eu: usuarioAtual, euDono: usuarioAtual === GER_DONO };
    el.innerHTML = cab + '<p class="chart-help">Desligar tira a entrada no painel na hora, sem apagar nada: a senha, o vendedor ligado e o histórico ficam. Religar devolve tudo.</p>'
        + (lista.length ? `<ul class="ger-lista">${lista.map(l => {
            const pode = gerPodeMudarAcesso(l.login, l, quem);
            const ativo = l.ativo !== false;
            return `<li class="ger-linha${ativo ? '' : ' ger-apagado'}" data-ger-login="${esc(l.login)}">
                <div class="ger-linha-info"><strong>${esc(l.login)}</strong>
                    <span>${esc(gerPapelDoLogin(l))}${l.vendedor ? ` · ${esc(gerCurto(l.vendedor))}` : ''}</span>
                    <small>${esc(gerSituacaoDoLogin(l))}</small></div>
                <div class="ger-linha-acoes">${pode.pode
                    ? `<button type="button" class="${ativo ? 'btn-secondary' : 'btn-export'}" data-ger-acesso="${esc(l.login)}" data-ativo="${ativo ? 'nao' : 'sim'}">${ativo ? 'Desligar' : 'Religar'}</button>`
                    : `<small class="ger-motivo">${esc(pode.motivo)}</small>`}</div>
            </li>`;
        }).join('')}</ul>`
            : gerVazio('Nenhum login cadastrado ainda.', '<button type="button" class="btn-secondary" data-ger-recarregar>Conferir de novo</button>'))
        + gerComo('O gerente vê e muda tudo; o vendedor vê os clientes dele (ou a loja toda, se o gerente liberou); sem vendedor ligado, só os números do time. Desligar e religar fica registrado com quem fez e quando.', 'Quem vê o quê');
}

async function gerMudarAcesso(botao) {
    const login = botao.dataset.gerAcesso || botao.dataset.gerDesligarLogin;
    const ativo = botao.dataset.ativo === 'sim';
    botao.disabled = true;
    try {
        const r = await postJSON('/api/usuarios/acesso', { usuario: login, ativo });
        if (!r.usuario || typeof r.usuario !== 'object') throw erroGravacaoIncerta();
        const info = { ...r.usuario };
        delete info.login;
        gerEstado.usuarios = { ...(gerEstado.usuarios || {}), [login]: info };
        gerDesenharAcessos();
        if (botao.dataset.gerDesligarLogin && botao.isConnected) {
            botao.replaceWith(Object.assign(document.createElement('span'), { className: 'ger-ok', textContent: `Login ${login} desligado.` }));
        }
        mostrarAviso(ativo ? `Acesso de ${login} religado.` : `Acesso de ${login} desligado. Para voltar, toque em Religar.`);
        document.querySelector(`[data-ger-login="${CSS.escape(login)}"] button`)?.focus();
    } catch (e) {
        gerMostrarErro(botao, `Não foi possível ${ativo ? 'religar' : 'desligar'} ${login}: ${gerSemPonto(e.message)}.`);
        botao.disabled = false;
    }
}

function gerOpcoesHoras(sel, de, ate) {
    let h = '';
    for (let i = de; i <= ate; i++) h += `<option value="${i}" ${i === sel ? 'selected' : ''}>${i}h</option>`;
    return h;
}

function gerDesenharHorario() {
    const el = document.getElementById('gerHorario');
    if (!el) return;
    const cab = gerCabeca('gerHorario', 'timer', 'Horário da loja');
    if (gerEstado.erros.horario) { el.innerHTML = cab + gerErroCard(gerEstado.erros.horario); return; }
    if (!gerEstado.horario) { el.innerHTML = cab + gerCarregando(); return; }
    const vig = gerEstado.horario.vigente || {}, prox = gerEstado.horario.proxima;
    const base = (prox && prox.dias) || vig.dias || GER_HORARIO_FABRICA;
    const linhas = GER_NOMES_DIAS.map((nome, i) => {
        const f = base[i];
        if (i === 6) return `<div class="ger-dia" data-dia="6"><span class="ger-dia-nome">${nome}</span><span class="ger-dia-fechado">Fechado</span></div>`;
        return `<div class="ger-dia" data-dia="${i}">
            <label class="ger-dia-nome"><input type="checkbox" data-ger-abre ${f ? 'checked' : ''}> ${nome}</label>
            <span class="ger-dia-horas">
                <select data-ger-de aria-label="${nome}: abre às" ${f ? '' : 'disabled'}>${gerOpcoesHoras(f ? f[0] : 8, 0, 23)}</select>
                <span aria-hidden="true">às</span>
                <select data-ger-ate aria-label="${nome}: fecha às" ${f ? '' : 'disabled'}>${gerOpcoesHoras(f ? f[1] : 18, 1, 24)}</select>
            </span></div>`;
    }).join('');
    el.innerHTML = cab
        + `<p class="ger-agora"><span class="ger-rotulo">Vale hoje</span> <strong>${esc(vig.texto || '—')}</strong></p>`
        + (prox ? `<p class="ger-agora ger-proxima"><span class="ger-rotulo">A partir de ${esc(gerDiaMes(prox.vale_desde))} (segunda)</span> <strong>${esc(prox.texto)}</strong>
            <button type="button" class="btn-link" data-ger-horario-cancelar>Cancelar a mudança</button></p>` : '')
        + `<form class="ger-horario-form" id="gerHorarioForm" novalidate>${linhas}
            <p class="form-erro" id="gerHorarioErro" role="alert" hidden></p>
            <div class="form-acoes"><button type="submit" class="btn-export">Salvar: vale da próxima segunda</button></div></form>`
        + gerComo('A fila, o aviso de cliente esperando e o jogo contam o tempo só com a loja aberta. O horário novo começa na próxima segunda, para a régua da semana não mudar no meio; as semanas que já passaram não mudam.', 'Por que só na segunda');
}

async function gerSalvarHorario(form, dias, cancelar = false) {
    const erro = document.getElementById('gerHorarioErro');
    if (erro) erro.hidden = true;
    const botao = (form && form.querySelector('[type="submit"]')) || null;
    if (botao) botao.disabled = true;
    try {
        const r = await postJSON('/api/horario-loja', { dias });
        if (!r.vigente) throw erroGravacaoIncerta();
        gerEstado.horario = { vigente: r.vigente, proxima: r.proxima };
        gerDesenharHorario();
        mostrarAviso(cancelar || !r.proxima ? 'Horário mantido: nada muda na segunda.' : `Horário salvo: vale a partir de ${gerDiaMes(r.proxima.vale_desde)} (segunda).`);
    } catch (e) {
        if (erro) { erro.textContent = `Não foi possível salvar: ${gerSemPonto(e.message)}.`; erro.hidden = false; }
        if (botao) botao.disabled = false;
    }
}

function gerLinhasDoHorario(form) {
    return GER_NOMES_DIAS.map((_, i) => {
        const linha = form.querySelector(`.ger-dia[data-dia="${i}"]`);
        const abre = linha && linha.querySelector('[data-ger-abre]');
        return { abre: !!(abre && abre.checked), de: linha?.querySelector('[data-ger-de]')?.value, ate: linha?.querySelector('[data-ger-ate]')?.value };
    });
}

function gerVendedoresParaFolga() {
    const nomes = new Set((typeof VENDEDORES !== 'undefined' ? VENDEDORES : []).filter(v => !desligado(v)));
    Object.keys(gerEstado.folgas || {}).forEach(v => nomes.add(v));
    return [...nomes].sort((a, b) => a.localeCompare(b, 'pt-BR'));
}

function gerDesenharFolgas() {
    const el = document.getElementById('gerFolgas');
    if (!el) return;
    const cab = gerCabeca('gerFolgas', 'calendar', 'Folgas');
    const como = gerComo('No dia de folga, o cliente que chega para a pessoa não conta como falta dela no jogo e na avaliação: a falta fica com o time. Toque de novo no dia para tirar a folga. Dá para marcar de 60 dias atrás até um ano à frente; domingo a loja fecha.', 'Como a folga conta');
    if (gerEstado.erros.folgas) { el.innerHTML = cab + gerErroCard(gerEstado.erros.folgas); return; }
    if (!gerEstado.folgas) { el.innerHTML = cab + gerCarregando(); return; }
    const nomes = gerVendedoresParaFolga();
    if (!nomes.length) {
        el.innerHTML = cab + gerVazio('Nenhum vendedor no painel ainda. As folgas aparecem quando houver conversas com vendedor.',
            '<button type="button" class="btn-secondary" data-ger-recarregar>Conferir de novo</button>') + como;
        return;
    }
    if (!nomes.includes(gerEstado.folgaVendedor)) gerEstado.folgaVendedor = nomes[0];
    const hoje = hojeISO();
    if (!gerEstado.folgaMes) gerEstado.folgaMes = [+hoje.slice(0, 4), +hoje.slice(5, 7) - 1];
    const [ano, mes] = gerEstado.folgaMes;
    const quem = gerEstado.folgaVendedor;
    const dias = gerEstado.folgas[quem] || [];
    const cal = gerMesCalendario(ano, mes, dias, hoje);
    const prox = gerProximasFolgas(dias, hoje);
    el.innerHTML = cab
        + `<label class="ger-campo"><span>Vendedor</span><select data-ger-folga-vendedor>${nomes.map(n =>
            `<option value="${esc(n)}" ${n === quem ? 'selected' : ''}>${esc(gerCurto(n))}</option>`).join('')}</select></label>
        <div class="ger-cal" role="group" aria-label="${esc(`Folgas de ${gerCurto(quem)} em ${cal.titulo}`)}">
            <div class="ger-cal-topo">
                <button type="button" class="btn-tool btn-icone" data-ger-mes="-1" aria-label="Mês anterior">${ic('chevron-left')}</button>
                <strong>${esc(cal.titulo)}</strong>
                <button type="button" class="btn-tool btn-icone" data-ger-mes="1" aria-label="Próximo mês">${ic('chevron-right')}</button>
            </div>
            <div class="ger-cal-semana" aria-hidden="true">${['S', 'T', 'Q', 'Q', 'S', 'S', 'D'].map(l => `<span>${l}</span>`).join('')}</div>
            <div class="ger-cal-dias">${cal.semanas.flat().map(d => `<button type="button" class="ger-cal-dia${d.doMes ? '' : ' fora'}${d.hoje ? ' hoje' : ''}${d.folga ? ' folga' : ''}"
                data-ger-folga="${d.iso}" aria-pressed="${d.folga}" ${d.editavel ? '' : 'disabled'}
                aria-label="${esc(gerDiaMes(d.iso) + (d.folga ? ': folga' : '') + (d.domingo ? ': loja fechada' : ''))}">${d.dia}</button>`).join('')}</div>
        </div>
        <p class="ger-folgas-prox" role="status">${prox.length
            ? `Próximas folgas de ${esc(gerCurto(quem))}: ${esc(prox.slice(0, 8).map(gerDiaMes).join(', '))}${prox.length > 8 ? '…' : ''}`
            : `Nenhuma folga marcada para ${esc(gerCurto(quem))}. Toque num dia do calendário para marcar.`}</p>`
        + como;
}

async function gerAlternarFolga(botao) {
    const dia = botao.dataset.gerFolga, vendedor = gerEstado.folgaVendedor;
    const tem = ((gerEstado.folgas || {})[vendedor] || []).includes(dia);
    botao.disabled = true;
    try {
        const r = await postJSON('/api/folgas', { vendedor, [tem ? 'remover' : 'adicionar']: [dia] });
        if (!r.folgas || typeof r.folgas !== 'object') throw erroGravacaoIncerta();
        gerEstado.folgas = r.folgas;
        gerDesenharFolgas();
        mostrarAviso(`${gerCurto(vendedor)}: ${tem ? 'folga tirada' : 'folga marcada'} em ${gerDiaMes(dia)}.`);
        document.querySelector(`[data-ger-folga="${dia}"]`)?.focus();
    } catch (e) {
        gerMostrarErro(botao, `Não foi possível salvar a folga: ${gerSemPonto(e.message)}.`);
        botao.disabled = false;
    }
}

function gerDesenharRedistribuir() {
    const el = document.getElementById('gerRedistribuir');
    if (!el) return;
    const cab = gerCabeca('gerRedistribuir', 'repeat', 'Clientes de quem saiu');
    const como = gerComo('Conversas abertas e quentes (prioridade alta ou média, mensagem nos últimos 30 dias, sem venda e sem perda registrada) vão em rodízio para quem trabalha, alta primeiro. As outras abertas vão para Sem dono: se o cliente escrever de novo, ele aparece na fila Sem dono. As encerradas (venda ou perda) ficam no histórico de quem saiu. Cada transferência fica registrada e conta na avaliação de quem recebe a partir de agora.', 'Como dividimos');
    const saiu = Object.keys(typeof vendedoresInativos !== 'undefined' ? vendedoresInativos : {}).sort((a, b) => a.localeCompare(b, 'pt-BR'));
    if (!saiu.length) {
        el.innerHTML = cab + gerVazio('Ninguém saiu da loja. Quando alguém sair, desligue a pessoa em "Vendedores na loja" (Atendimento › Time) e volte aqui para dividir os clientes dela.',
            '<button type="button" class="btn-secondary" data-ger-ir-vendedores>Abrir Vendedores na loja</button>') + como;
        return;
    }
    if (!saiu.includes(gerEstado.redistribuirDe)) { gerEstado.redistribuirDe = ''; gerEstado.previa = null; }
    const de = gerEstado.redistribuirDe, p = gerEstado.previa;
    let corpo = '';
    if (de && gerEstado.erros.previa) corpo = `<p class="form-erro" role="alert">${esc(gerEstado.erros.previa)}</p>`;
    else if (de && !p) corpo = gerCarregando('Montando a prévia…');
    else if (p) {
        const r = gerResumoPrevia(p, gerCurto);
        const candidatos = p.candidatos || [];
        corpo = `<p class="ger-previa-texto" role="status">${esc(r.texto)}</p>`
            + (candidatos.length ? `<fieldset class="ger-recebem"><legend>Quem recebe</legend>${candidatos.map(n =>
                `<label><input type="checkbox" data-ger-para value="${esc(n)}" ${(p.para || []).includes(n) ? 'checked' : ''}> ${esc(gerCurto(n))}</label>`).join('')}</fieldset>`
                : '<p class="form-erro">Ninguém ativo para receber: religue um vendedor ou o login dele em Acessos ao painel.</p>')
            + (p.plano.length ? `<details class="ger-plano"><summary>Ver as ${p.plano.length} ${p.plano.length === 1 ? 'conversa' : 'conversas'}</summary><ul>${p.plano.slice(0, 60).map(it => {
                const c = D.conversas.find(x => x.id === it.id);
                return `<li><button type="button" class="btn-link" data-ger-ficha="${esc(it.id)}">${esc(c ? c.nome : 'Cliente')}</button>
                    <span aria-hidden="true">→</span><span class="sr-only">vai para</span> ${esc(gerCurto(it.para))}
                    <span class="badge badge-prio-${esc(it.prioridade)}">${esc(PRIORITY_LABELS[it.prioridade] || it.prioridade)}</span></li>`;
            }).join('')}</ul></details>` : '')
            + (r.gravar && (p.para || []).length ? `<div class="form-acoes"><button type="button" class="btn-export" data-ger-redistribuir-confirmar>Transferir ${r.gravar} ${r.gravar === 1 ? 'conversa' : 'conversas'}</button></div>` : '');
    }
    el.innerHTML = cab + '<p class="chart-help">Divide os clientes quentes de quem saiu entre quem trabalha. Você vê a prévia antes de gravar.</p>'
        + `<label class="ger-campo"><span>Quem saiu</span><select data-ger-saiu><option value="">Escolha…</option>${saiu.map(n =>
            `<option value="${esc(n)}" ${n === de ? 'selected' : ''}>${esc(gerCurto(n))}</option>`).join('')}</select></label>`
        + corpo + como;
}

async function gerBuscarPrevia() {
    const de = gerEstado.redistribuirDe;
    gerEstado.previa = null;
    delete gerEstado.erros.previa;
    gerDesenharRedistribuir();
    if (!de) return;
    const q = new URLSearchParams({ vendedor: de });
    (gerEstado.redistribuirPara || []).forEach(n => q.append('para', n));
    try {
        const r = await gerGet('/api/redistribuir?' + q.toString());
        if (gerEstado.redistribuirDe === de) gerEstado.previa = r;
    } catch (e) { gerEstado.erros.previa = e.message; }
    gerDesenharRedistribuir();
}

async function gerConfirmarRedistribuicao(botao) {
    const p = gerEstado.previa;
    if (!p) return;
    botao.disabled = true;
    try {
        const r = await postJSON('/api/redistribuir', { vendedor: p.vendedor, assinatura: p.assinatura, para: p.para });
        if (!r.ok) throw erroGravacaoIncerta();
        mostrarAviso(`${r.transferidas} ${r.transferidas === 1 ? 'conversa transferida' : 'conversas transferidas'} de ${gerCurto(p.vendedor)}`
            + (r.ficam_sem_dono ? `; ${r.ficam_sem_dono} para Sem dono.` : '.'));
        assinaturaRegistros = '';
        await buscarRegistros();   // os ajustes novos trocam o vendedor de cada conversa na tela
        gerEstado.redistribuirPara = null;
        gerBuscarPrevia();
    } catch (e) {
        gerMostrarErro(botao, `Não foi possível transferir: ${gerSemPonto(e.message)}.`);
        botao.disabled = false;
        if (/mudou/.test(e.message)) gerBuscarPrevia();
    }
}

// ── Fila "Sem dono" (Oportunidades, vendedor e gerente; o gerente também na Gestão) ──

async function gerBuscarSemDono(forcar = false) {
    if (!gerNoServidor() || !(gerVendedorDoLogin() || gerEhGerente())) { gerEstado.semDono = null; gerDesenharSemDono(); return; }
    if (!forcar && gerEstado.semDono && Date.now() - gerEstado.semDonoEm < 60000) { gerDesenharSemDono(); return; }
    gerEstado.semDonoEm = Date.now();
    try { gerEstado.semDono = await gerGet('/api/sem-dono'); delete gerEstado.erros.semDono; }
    catch (e) { gerEstado.erros.semDono = e.message; }
    gerDesenharSemDono();
}

function gerDesenharSemDono() {
    gerDesenharFaixaSemDono();
    gerDesenharSemDonoGestao();
}

function gerItensSemDonoHTML(itens) {
    const podeAssumir = !!gerVendedorDoLogin();
    const agora = agoraLocal();
    return `<ul class="ger-lista ger-sem-dono">${itens.map(it => {
        const l = gerLinhaSemDono(it, agora);
        const naTela = D.conversas.some(c => c.id === it.id);
        const assumido = gerEstado.assumidos.has(it.id);
        return `<li class="ger-linha" data-ger-sem-dono="${esc(it.id)}">
            <div class="ger-linha-info"><strong>${esc(l.titulo)}${PRIORITY_LABELS[it.prioridade] ? ` <span class="badge badge-prio-${esc(it.prioridade)}">${esc(PRIORITY_LABELS[it.prioridade])}</span>` : ''}</strong>
                <small>${esc(l.sub)}</small></div>
            <div class="ger-linha-acoes">${assumido ? `<span class="ger-ok">${ic('check-circle')} É seu agora</span>`
                : podeAssumir ? `<button type="button" class="btn-export" data-ger-assumir="${esc(it.id)}">Assumir</button>` : ''}
                ${naTela && (assumido || !podeAssumir) ? `<button type="button" class="btn-secondary" data-ger-ficha="${esc(it.id)}">Abrir ficha</button>` : ''}</div>
        </li>`;
    }).join('')}</ul>`;
}

function gerDesenharFaixaSemDono() {
    const el = document.getElementById('filaSemDono');
    if (!el) return;
    const itens = (gerEstado.semDono && gerEstado.semDono.itens) || [];
    if (!itens.length && !gerEstado.precisaRecarregar) { el.hidden = true; el.innerHTML = ''; return; }
    const aberto = el.querySelector('details')?.open;
    const n = itens.filter(i => !gerEstado.assumidos.has(i.id)).length;
    el.hidden = false;
    el.innerHTML = `<details class="ger-faixa-det"${aberto ? ' open' : ''}>
        <summary>${ic('user-x')} <strong>Sem dono:</strong> ${n ? `${n} ${n === 1 ? 'cliente' : 'clientes'} para assumir` : 'nenhum cliente esperando agora'}</summary>
        <p class="chart-help">${gerVendedorDoLogin()
            ? 'Chegaram nos últimos 7 dias e ninguém do time respondeu. Quem assume vira o vendedor do cliente; conta na sua avaliação a partir de agora.'
            : 'Chegaram nos últimos 7 dias e ninguém do time respondeu. Cada vendedor assume pela fila dele.'}</p>
        ${itens.length ? gerItensSemDonoHTML(itens) : ''}
        ${gerEstado.precisaRecarregar ? `<p class="ger-recarregar">${ic('refresh')} O cliente que você assumiu entra na sua fila quando o painel recarregar.
            <button type="button" class="btn-link" data-ger-recarregar-pagina>Recarregar agora</button></p>` : ''}
    </details>`;
}

function gerDesenharSemDonoGestao() {
    const el = document.getElementById('gerSemDonoGestao');
    if (!el) return;
    const s = gerEstado.semDono;
    const cab = gerCabeca('gerSemDonoGestao', 'user-x', 'Clientes sem dono', s ? `<span class="badge badge-neutral">últimos ${esc(String(s.dias || 7))} dias</span>` : '');
    const como = gerComo('Lead novo (chegou nos últimos 7 dias) sem resposta de ninguém do time e sem transferência. O vendedor vê esta lista em Oportunidades e toca em Assumir: vira transferência registrada, com ele como autor. Lead mais antigo sem dono continua com você.', 'Quem entra nesta lista');
    if (gerEstado.erros.semDono) { el.innerHTML = cab + gerErroCard(gerEstado.erros.semDono, 'data-ger-sem-dono-de-novo') + como; return; }
    if (!s) { el.innerHTML = cab + gerCarregando() + como; return; }
    el.innerHTML = cab + (s.itens && s.itens.length ? gerItensSemDonoHTML(s.itens)
        : gerVazio('Nenhum cliente novo sem dono agora: todos os que chegaram nos últimos 7 dias têm vendedor.',
            '<button type="button" class="btn-secondary" data-intel-ir="fila">Ver a fila de hoje</button>')) + como;
}

async function gerAssumir(botao) {
    const id = botao.dataset.gerAssumir;
    botao.disabled = true;
    try {
        const r = await postJSON('/api/sem-dono/assumir', { id });
        if (!r.ok || !r.ajuste) throw erroGravacaoIncerta();
        gerEstado.assumidos.add(id);
        const c = D.conversas.find(x => x.id === id);
        if (c) {
            ajustesLeads = { ...ajustesLeads, [id]: r.ajuste };
            assinaturaRegistros = '';
            aoMudarRegistros();
            gerDesenharSemDono();
            mostrarAviso('O cliente é seu agora. Abrindo a ficha…');
            openLeadModal(id);
        } else {
            gerEstado.precisaRecarregar = true;
            gerDesenharSemDono();
            mostrarAviso('O cliente é seu agora. Ele entra na sua fila quando o painel recarregar.');
        }
    } catch (e) {
        gerMostrarErro(botao, `Não foi possível assumir: ${gerSemPonto(e.message)}.`);
        botao.disabled = false;
        gerEstado.semDonoEm = 0;
    }
}

// ── "Voltar a chamar": as voltas por motivo da perda (Oportunidades) ──

function intelVoltasDaTela() {
    const b = D.inteligencia;
    if (!b) return [];
    const voltas = b.voltas || (b.perdas && b.perdas.voltas) || [];
    const filtro = typeof G !== 'undefined' ? G.vendedor : '';
    return intelVoltasEmOrdem(voltas.filter(v => !filtro || v.vendedor === filtro));
}

function gerDesenharFaixaVoltas() {
    const el = document.getElementById('filaVoltas');
    if (!el) return;
    const voltas = intelVoltasDaTela();
    if (!voltas.length) { el.hidden = true; el.innerHTML = ''; return; }
    const aberto = el.querySelector('details')?.open;
    const gerente = gerEhGerente();
    const como = (D.inteligencia.perdas && D.inteligencia.perdas.como)
        || 'Cliente que perdemos volta para esta lista no tempo certo do motivo: crédito negado, de 30 a 45 dias depois; parou de responder, de 30 a 60; desistiu, de 60 a 120; achou caro, quando entra moto mais barata. Quem comprou em outra loja não é chamado.';
    el.hidden = false;
    el.innerHTML = `<details class="ger-faixa-det"${aberto ? ' open' : ''}>
        <summary>${ic('repeat')} <strong>Voltar a chamar:</strong> ${voltas.length} ${voltas.length === 1 ? 'cliente perdido' : 'clientes perdidos'}</summary>
        <ul class="ger-lista">${voltas.slice(0, 30).map(v => {
            const c = D.conversas.find(x => x.id === v.id);
            const detalhe = [intelVoltaTexto(v), v.dias != null ? `perdido há ${v.dias} ${v.dias === 1 ? 'dia' : 'dias'}` : '', gerente && v.vendedor ? gerCurto(v.vendedor) : ''];
            return `<li class="ger-linha"><div class="ger-linha-info"><strong>${esc(c ? c.nome : 'Cliente')} <span class="badge badge-neutral">${esc(gerMotivoTexto(v.motivo) || 'Perdido')}</span></strong>
                <small>${esc(detalhe.filter(Boolean).join(' • '))}</small></div>
                <div class="ger-linha-acoes">${c ? `<button type="button" class="btn-secondary" data-ger-ficha="${esc(v.id)}">Abrir ficha</button>` : ''}</div></li>`;
        }).join('')}</ul>${voltas.length > 30 ? `<p class="chart-help">E mais ${fmt(voltas.length - 30)}.</p>` : ''}${gerComo(como, 'Quando o cliente volta')}
    </details>`;
}

function gerDesenharFaixasFila() {
    gerBuscarSemDono();
    gerDesenharFaixaVoltas();
}

// ── Inteligência (Visão Geral › Inteligência, só o gerente) ──

function intelCard(id, icone, titulo, corpo, como, span = 6) {
    return `<section class="chart-card bento-span-${span} intel-card" id="${id}" aria-labelledby="${id}Titulo">
        ${gerCabeca(id, icone, titulo)}${corpo}${gerComo(como)}</section>`;
}
function intelBarra(taxa, max) {
    const v = max > 0 && taxa != null ? Math.max(0, Math.min(1, taxa / max)) : 0;
    return `<span class="intel-barra" aria-hidden="true"><span style="transform: scaleX(${v.toFixed(3)})"></span></span>`;
}
function intelLinhas(itens, rotulo, detalhe) {
    const max = Math.max(0.0001, ...itens.map(i => i.taxa || 0));
    return `<ul class="intel-lista">${itens.map(i => `<li class="intel-linha">
        <span class="intel-rotulo">${esc(rotulo(i))}</span>${intelBarra(i.taxa, max)}<span class="intel-valor">${esc(intelPct(i.taxa))}</span>
        <small class="intel-det">${esc([detalhe(i), intelDuvida(i)].filter(Boolean).join(' · '))}</small></li>`).join('')}</ul>`;
}
function intelAcao(texto, ir) { return `<button type="button" class="btn-secondary" data-intel-ir="${ir}">${esc(texto)}</button>`; }
function intelNomeMes(mes) {
    return mes ? new Date(+mes.slice(0, 4), +mes.slice(5, 7) - 1, 1).toLocaleDateString('pt-BR', { month: 'long', year: 'numeric' }) : '';
}

function intelCardCurva(pr) {
    const titulo = 'Tempo de resposta × venda';
    if (!pr || !pr.total || !pr.total.leads) {
        return intelCard('intelCurva', 'timer', titulo, gerVazio('Ainda não há leads medidos com venda confirmada. Confirme as vendas na fila para a conta começar.',
            intelAcao('Ver vendas a confirmar', 'confirmar')), pr && pr.como);
    }
    const janela = pr.janela || {};
    const corpo = `<p class="intel-manchete">${esc(intelManchete(pr) || `${intelPct(pr.taxa_geral)} dos leads compraram.`)}</p>
        <p class="intel-nota">Leads de ${esc(gerDiaMes(janela.de))} a ${esc(gerDiaMes(janela.ate))}: ${fmt(pr.total.leads)} leads e ${fmt(pr.total.vendas)} vendas. O tempo conta só com a loja aberta.</p>
        <h4 class="intel-sub">Pela demora da 1ª resposta</h4>
        ${intelLinhas(pr.faixas || [], f => f.rotulo, f => `${fmt(f.vendas)} de ${fmt(f.leads)} compraram`)}
        <h4 class="intel-sub">Pelo horário em que o cliente chegou</h4>
        ${intelLinhas(pr.por_chegada || [], f => f.rotulo, f => `${fmt(f.vendas)} de ${fmt(f.leads)}${f.t1_mediana_min != null ? ` · resposta em ${formatMinutes(f.t1_mediana_min)}` : ''}`)}`;
    return intelCard('intelCurva', 'timer', titulo, corpo, pr.como);
}

function intelCardObjecoes(ob) {
    const titulo = 'Objeções que viraram venda';
    if (!ob || !ob.total || !ob.total.leads) {
        return intelCard('intelObjecoes', 'message', titulo, gerVazio('Ainda não há objeções medidas com venda confirmada.',
            intelAcao('Ver vendas a confirmar', 'confirmar')), ob && ob.como);
    }
    const extras = [...(ob.por_modelo || []).map(m => ({ ...m, quem: m.modelo })), ...(ob.por_faixa_preco || []).map(m => ({ ...m, quem: m.rotulo_faixa }))];
    const corpo = `<p class="intel-nota">${fmt(ob.total.leads)} leads com objeção; ${fmt(ob.total.vendas)} viraram venda. "Contornada": o vendedor respondeu a objeção.</p>
        ${intelLinhas(ob.itens || [], i => i.rotulo, i => `${fmt(i.vendas)} de ${fmt(i.leads)} compraram${i.contornadas ? ` · contornada: ${intelPct(i.taxa_contornadas)} compraram` : ''}`)}
        ${extras.length ? `<details class="ger-como intel-mais"><summary>${ic('list')} Por modelo e faixa de preço</summary>
            ${intelLinhas(extras, i => `${i.quem} · ${i.rotulo}`, i => `${fmt(i.vendas)} de ${fmt(i.leads)}`)}</details>` : ''}`;
    return intelCard('intelObjecoes', 'message', titulo, corpo, ob.como);
}

function intelCardBancos(fi) {
    const titulo = 'Banco por perfil';
    if (!fi || !fi.total || !fi.total.decididos) {
        return intelCard('intelBancos', 'bank', titulo, gerVazio('Ainda não há crédito aprovado ou negado nas conversas para comparar os bancos.',
            intelAcao('Abrir a fila', 'fila')), fi && fi.como);
    }
    const corpo = `<p class="intel-nota">${fmt(fi.total.decididos)} créditos decididos (${fmt(fi.total.aprovados)} aprovados); ${fmt(fi.total.pendentes || 0)} ainda esperando o banco.</p>
        <h4 class="intel-sub">Aprovação por banco</h4>
        ${intelLinhas(fi.itens || [], i => i.financeira, i => `${fmt(i.aprovados)} de ${fmt(i.decididos)} aprovados`)}
        <h4 class="intel-sub">Aprovação pela entrada</h4>
        ${intelLinhas(fi.por_entrada || [], i => i.rotulo, i => `${fmt(i.aprovados)} de ${fmt(i.decididos)}`)}
        ${(fi.cruzado || []).length ? `<details class="ger-como intel-mais"><summary>${ic('list')} Banco e entrada juntos</summary>
            ${intelLinhas(fi.cruzado, i => `${i.financeira} · ${i.rotulo}`, i => `${fmt(i.aprovados)} de ${fmt(i.decididos)}`)}</details>` : ''}`;
    return intelCard('intelBancos', 'bank', titulo, corpo, fi.como);
}

function intelCardCusto(c) {
    const titulo = 'Custo da IA por venda';
    if (!c) return '';
    const t = intelCusto(c);
    if (!c.registros && !c.brl_max) {
        return intelCard('intelCusto', 'dollar', titulo, gerVazio(`Nenhuma chamada da IA registrada em ${intelNomeMes(c.mes)} ainda.`,
            intelAcao('Abrir Atualizações e pendências', 'atualizacoes')), c.como);
    }
    const corpo = `${t.aviso ? `<p class="intel-aviso intel-aviso-${t.aviso.nivel}" role="status">${ic('alert')} ${esc(t.aviso.texto)}</p>` : ''}
        <div class="intel-numeros">
            <div><span class="ger-rotulo">Gasto em ${esc(intelNomeMes(c.mes))}</span><strong class="intel-heroi">${esc(t.gasto)}</strong></div>
            <div><span class="ger-rotulo">Por venda confirmada</span><strong>${esc(t.porVenda)}</strong><small>${fmt(c.vendas)} vendas ligadas a uma conversa${c.vendas_loja ? ` (${fmt(c.vendas_loja)} na loja toda)` : ''}</small></div>
            ${c.orcamento_brl ? `<div><span class="ger-rotulo">Orçamento do mês</span><strong>${esc(intelReais(c.orcamento_brl))}</strong><small>gasto ${esc(intelPct(c.gasto_pct))} · projeção ${esc(intelReais(c.projecao_brl))}</small></div>` : ''}
        </div>
        ${(c.meses || []).length > 1 ? `<div class="table-wrapper"><table class="leads-table data-table intel-meses"><thead><tr><th>Mês</th><th class="num">Gasto</th><th class="num">Vendas</th><th class="num">Por venda</th></tr></thead>
            <tbody>${c.meses.map(m => `<tr><td>${esc(intelNomeMes(m.mes))}</td><td class="num">${esc(intelFaixaReais(m.brl_min, m.brl_max))}</td><td class="num">${fmt(m.vendas)}</td>
                <td class="num">${esc(m.por_venda_min == null ? '—' : intelFaixaReais(m.por_venda_min, m.por_venda_max))}</td></tr>`).join('')}</tbody></table></div>` : ''}`;
    return intelCard('intelCusto', 'dollar', titulo, corpo, c.como);
}

function intelCardMensagem(m) {
    const titulo = 'Mensagem sugerida copiada';
    if (!m) return '';
    if (!m.copias) {
        return intelCard('intelMensagem', 'clipboard', titulo, gerVazio('Ninguém copiou uma mensagem pronta ainda. Quando o time tocar em Copiar na fila, no Atender ou na ficha, a conta começa aqui.',
            intelAcao('Abrir a fila', 'fila')), m.como);
    }
    const ref = m.referencia;
    const corpo = `<div class="intel-numeros">
            <div><span class="ger-rotulo">Copiadas</span><strong class="intel-heroi">${fmt(m.copias)}</strong><small>${fmt(m.medidas)} já medidas · ${fmt(m.aguardando)} aguardando 48 h</small></div>
            <div><span class="ger-rotulo">O cliente respondeu</span><strong>${esc(intelPct(m.taxa))}</strong><small>${esc([`${fmt(m.responderam)} de ${fmt(m.medidas)}`, intelDuvida(m)].filter(Boolean).join(' · '))}</small></div>
            ${ref ? `<div><span class="ger-rotulo">${esc(ref.rotulo || 'Todos os follow-ups')}</span><strong>${esc(intelPct(ref.taxa))}</strong><small>para comparar</small></div>` : ''}
        </div>
        ${(m.por_origem || []).length ? `<h4 class="intel-sub">Por tipo de mensagem</h4>${intelLinhas(m.por_origem, o => o.rotulo, o => `${fmt(o.responderam)} de ${fmt(o.medidas)} responderam`)}` : ''}`;
    return intelCard('intelMensagem', 'clipboard', titulo, corpo, m.como);
}

function intelCardPerdas(p) {
    const titulo = 'Perdas por motivo';
    if (!p) return '';
    if (!p.total) {
        return intelCard('intelPerdas', 'x-circle', titulo, gerVazio('Nenhuma perda registrada ainda. Ao marcar "Sem interesse" na retomada, o painel pergunta o motivo.',
            intelAcao('Abrir a fila', 'fila')), p.como);
    }
    const linhas = (p.contagem || []).filter(x => x.registro || x.ia);
    const voltas = (p.voltas || []).length;
    const corpo = `<p class="intel-nota">${fmt(p.total)} clientes perdidos${p.voltaram_sozinhos ? `; ${fmt(p.voltaram_sozinhos)} voltaram a escrever sozinhos` : ''}.</p>
        <div class="table-wrapper"><table class="leads-table data-table intel-perdas"><thead><tr><th>Motivo</th><th class="num">O vendedor marcou</th><th class="num">A IA viu</th></tr></thead>
        <tbody>${linhas.map(x => `<tr><td>${esc(x.rotulo)}</td><td class="num">${fmt(x.registro || 0)}</td><td class="num">${fmt(x.ia || 0)}</td></tr>`).join('')}</tbody></table></div>
        <div class="intel-voltas">${voltas ? `<p>${fmt(voltas)} ${voltas === 1 ? 'cliente já pode ser chamado' : 'clientes já podem ser chamados'} de novo pelo motivo.</p>${intelAcao('Ver em Voltar a chamar', 'voltas')}`
            : '<p>Nenhum cliente para chamar de novo hoje.</p>'}</div>`;
    return intelCard('intelPerdas', 'x-circle', titulo, corpo, p.como);
}

function renderInteligencia() {
    const el = document.getElementById('inteligenciaConteudo');
    if (!el) return;
    gerVisibilidade();
    const b = D.inteligencia;
    if (!gerEhGerente() || !b || !b.primeira_resposta) { el.innerHTML = ''; return; }
    el.innerHTML = `<p class="intel-nota bento-span-12 intel-intro">${ic('bulb')} Contas feitas na atualização do painel, sem IA paga. Cada número mostra quantos casos tem; com poucos casos, ele avisa.</p>`
        + [intelCardCurva(b.primeira_resposta), intelCardObjecoes(b.objecoes), intelCardBancos(b.financeiras),
            intelCardCusto(b.custo_ia), intelCardMensagem(b.mensagem_sugerida), intelCardPerdas(b.perdas)].join('');
}

// ── "Hoje às 8h" (Visão Geral › Hoje): a foto da fila das 8h; cada um vê a sua ──

function renderHoje8h() {
    const el = document.getElementById('cardHoje8h');
    if (!el) return;
    const b = D.inteligencia;
    const gerente = gerEhGerente() || !location.protocol.startsWith('http');
    const r = intelResumo8h(b, { gerente, de: gerente ? gerEstado.resumoDe : '' }, hojeISO());
    if (!r || (D.acesso && D.acesso.conversas === false)) { el.hidden = true; el.innerHTML = ''; return; }
    const nomes = gerente ? intelVendedoresDoResumo(b) : [];
    if (gerEstado.resumoDe && !nomes.includes(gerEstado.resumoDe)) gerEstado.resumoDe = '';
    const seletor = nomes.length ? `<label class="intel-8h-de"><span>Lista de</span><select data-intel-8h-de><option value="">Loja toda</option>${nomes.map(n =>
        `<option value="${esc(n)}" ${n === gerEstado.resumoDe ? 'selected' : ''}>${esc(gerCurto(n))}</option>`).join('')}</select></label>` : '';
    let corpo;
    if (r.antesDas8) corpo = gerVazio('A foto de hoje sai na primeira atualização depois das 8h. Enquanto isso, a fila de agora está em Oportunidades.', intelAcao('Abrir a fila', 'fila'));
    else if (!r.itens.length) corpo = gerVazio('Ninguém na fila às 8h. Bom começo de dia!', intelAcao('Ver a fila de agora', 'fila'));
    else {
        corpo = `<ol class="intel-8h-lista">${r.itens.map((it, i) => {
            const c = D.conversas.find(x => x.id === it.id);
            const feito = !!c && (isRetomado(c) || !!c._fechado);
            return `<li class="${feito ? 'feito' : ''}"><button type="button" class="intel-8h-item" data-ger-ficha="${esc(it.id)}" ${c ? '' : 'disabled'}>
                <span class="intel-8h-n">${i + 1}</span><span class="intel-8h-nome">${esc(c ? c.nome : 'Cliente fora da sua lista')}</span>
                <small class="intel-8h-motivo">${esc(it.motivo || '')}</small>${feito ? `<span class="intel-8h-feito">${ic('check-circle')} feito</span>` : ''}</button></li>`;
        }).join('')}</ol>${r.total > r.itens.length ? `<p class="intel-nota">E mais ${fmt(r.total - r.itens.length)} na fila às 8h.</p>` : ''}
        <div class="form-acoes"><button type="button" class="btn-export" data-intel-atender>${ic('play')} Atender a fila</button></div>`;
    }
    el.hidden = false;
    el.innerHTML = gerCabeca('hoje8h', 'sun', 'Hoje às 8h', seletor)
        + (r.antesDas8 ? '' : `<p class="intel-nota">Foto da fila tirada às ${esc(gerHora(r.em))}${r.velha ? ` de ${esc(gerDiaMes(r.dia))} (a de hoje ainda não saiu)` : ''}${r.itens.length ? `: os ${fmt(r.itens.length)} primeiros${gerente && !gerEstado.resumoDe ? ' da loja' : ''}` : ''}.</p>`)
        + corpo + gerComo(r.como, 'Como a lista é feita');
}

// ── "Atualizar agora" (janela Atualizações e pendências, só o gerente) ──

async function gerBuscarAtualizar() {
    if (!gerEhGerente()) { gerDesenharAtualizar(); return; }
    try { gerEstado.atualizar = await gerGet('/api/atualizar-agora'); delete gerEstado.erros.atualizar; }
    catch (e) { gerEstado.erros.atualizar = e.message; }
    gerDesenharAtualizar();
    clearTimeout(gerEstado.timerAtualizar);
    const t = gerEstado.atualizar && gerTelaAtualizar(gerEstado.atualizar);
    if (!document.getElementById('systemModal').hidden && t && ['rodando', 'na_fila'].includes(t.situacao)) {
        gerEstado.timerAtualizar = setTimeout(gerBuscarAtualizar, 5000);
    }
}

function gerDesenharAtualizar() {
    const el = document.getElementById('atualizarAgora');
    if (!el) return;
    if (!gerEhGerente()) { el.hidden = true; el.innerHTML = ''; return; }
    el.hidden = false;
    const titulo = texto => `<h3 class="ger-atualizar-titulo" id="atualizarTitulo">${ic('refresh')} ${esc(texto)}</h3>`;
    if (gerEstado.erros.atualizar) { el.innerHTML = titulo('Atualizar agora') + gerErroCard(gerEstado.erros.atualizar, 'data-ger-atualizar-de-novo'); return; }
    if (!gerEstado.atualizar) { el.innerHTML = titulo('Atualizar agora') + gerCarregando('Conferindo…'); return; }
    const t = gerTelaAtualizar(gerEstado.atualizar);
    const n = t.confirmar && t.confirmar.pendentes;
    el.dataset.situacao = t.situacao;
    el.innerHTML = titulo(t.titulo)
        + `<p class="ger-atualizar-texto" role="status" aria-live="polite">${esc(t.texto)}</p>`
        + (t.ultimo ? `<p class="chart-help">${esc(t.ultimo)}</p>` : '')
        + (t.botao ? `<div class="form-acoes"><button type="button" class="btn-export" data-ger-atualizar>${ic('refresh')} ${esc(t.botao)}</button></div>` : '')
        + (t.confirmar ? (gerEstado.confirmandoLote === n
            ? `<div class="ger-confirmar" role="group" aria-labelledby="gerConfirmarTexto"><p id="gerConfirmarTexto"><strong>Mandar ${n} conversas para a IA paga?</strong> Depois que a IA começa, não dá para desfazer.</p>
                <div class="form-acoes"><button type="button" class="btn-export" data-ger-lote-sim>Sim, mandar ${n}</button> <button type="button" class="btn-secondary" data-ger-lote-nao>Não</button></div></div>`
            : `<div class="ger-lote"><p>${esc(t.confirmar.texto)}</p><button type="button" class="btn-secondary" data-ger-lote>Confirmar o lote de ${n} conversas</button></div>`) : '')
        + `<details class="ger-como"><summary>${ic('help')} O que roda e o que fica para depois</summary>
            <ul>${t.vaiRodar.map(x => `<li>${esc(x)}</li>`).join('')}</ul>
            ${t.naoRoda.length ? `<p>Fica para a rodada normal:</p><ul>${t.naoRoda.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}</details>`;
}

async function gerPedirAtualizar(confirmarLote, botao) {
    const corpo = gerCorpoAtualizar(gerEstado.atualizar, confirmarLote);
    if (!corpo) return;
    botao.disabled = true;
    try {
        const r = await postJSON('/api/atualizar-agora', corpo);
        gerEstado.atualizar = r;
        gerEstado.confirmandoLote = null;
        gerDesenharAtualizar();
        mostrarAviso(confirmarLote ? `Lote de ${corpo.pendentes} conversas liberado para a IA.` : 'Atualização pedida. Pode continuar usando o painel.');
    } catch (e) {
        gerEstado.confirmandoLote = null;
        gerDesenharAtualizar();
        gerMostrarErro(document.querySelector('#atualizarAgora .ger-atualizar-texto'), `Não foi possível pedir: ${gerSemPonto(e.message)}.`);
        return;
    }
    gerBuscarAtualizar();
}

// ── "Copiou a mensagem sugerida" (sem o texto; o 03 cruza com a resposta do cliente) ──

function gerRegistrarCopia(c, origem, tela) {
    if (!gerNoServidor() || !c || !origem) return;
    pedirAPI('/api/mensagem-copiada', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: c.id, origem, tela }), signal: AbortSignal.timeout(10000) }).catch(() => { /* só medição */ });
}

// ── eventos ──

function gerIrPara(alvo) {
    if (alvo === 'atualizacoes') { document.getElementById('btnOperacao')?.click(); return; }
    showTab('opportunities');
    if (typeof mostrarVisao === 'function') mostrarVisao('opportunities', 'fila');
    if (alvo === 'confirmar') {
        const grupo = document.getElementById('oppGrupo');
        grupo.value = 'confirmar';
        grupo.dispatchEvent(new Event('change'));
    }
    if (alvo === 'voltas') {
        const faixa = document.querySelector('#filaVoltas details');
        if (faixa) { faixa.open = true; faixa.scrollIntoView({ block: 'start' }); faixa.querySelector('summary')?.focus(); }
    }
}

function gerIrParaGestao(vendedor) {
    if (!gerEhGerente()) return;   // a Gestão é só do gerente (o servidor também recusa)
    showTab('sellers');
    if (typeof mostrarVisao === 'function') mostrarVisao('sellers', 'gestao');
    if (vendedor) { gerEstado.redistribuirDe = vendedor; gerEstado.redistribuirPara = null; }
    renderGestao();
    document.getElementById('gerRedistribuir')?.scrollIntoView({ block: 'start' });
}

const GER_ALVOS_CLIQUE = ['data-ger-acesso', 'data-ger-desligar-login', 'data-ger-mes', 'data-ger-folga', 'data-ger-horario-cancelar',
    'data-ger-redistribuir-confirmar', 'data-ger-redistribuir', 'data-ger-assumir', 'data-ger-ficha', 'data-ger-atualizar', 'data-ger-lote',
    'data-ger-lote-sim', 'data-ger-lote-nao', 'data-ger-recarregar', 'data-ger-recarregar-pagina', 'data-ger-ir-vendedores',
    'data-ger-atualizar-de-novo', 'data-ger-sem-dono-de-novo', 'data-intel-ir', 'data-intel-atender'].map(a => `[${a}]`).join(',');

function gerCliqueGeral(e) {
    const b = e.target.closest(GER_ALVOS_CLIQUE);
    if (!b || b.disabled) return;
    const d = b.dataset;
    if ('gerAcesso' in d || 'gerDesligarLogin' in d) return gerMudarAcesso(b);
    if ('gerMes' in d) {
        const [ano, mes] = gerEstado.folgaMes;
        const novo = new Date(ano, mes + Number(d.gerMes), 1);
        gerEstado.folgaMes = [novo.getFullYear(), novo.getMonth()];
        gerDesenharFolgas();
        document.querySelector(`#gerFolgas [data-ger-mes="${d.gerMes}"]`)?.focus();
        return;
    }
    if ('gerFolga' in d) return gerAlternarFolga(b);
    if ('gerHorarioCancelar' in d) {
        const vig = gerEstado.horario && gerEstado.horario.vigente;
        if (vig && vig.dias) gerSalvarHorario(document.getElementById('gerHorarioForm'), vig.dias, true);
        return;
    }
    if ('gerRedistribuirConfirmar' in d) return gerConfirmarRedistribuicao(b);
    if ('gerRedistribuir' in d) return gerIrParaGestao(d.gerRedistribuir);
    if ('gerAssumir' in d) return gerAssumir(b);
    if ('gerFicha' in d) { if (D.conversas.some(c => c.id === d.gerFicha)) openLeadModal(d.gerFicha); return; }
    if ('gerAtualizar' in d) return gerPedirAtualizar(false, b);
    if ('gerLote' in d) {
        const t = gerTelaAtualizar(gerEstado.atualizar);
        gerEstado.confirmandoLote = t.confirmar ? t.confirmar.pendentes : null;
        gerDesenharAtualizar();
        document.querySelector('[data-ger-lote-nao]')?.focus();
        return;
    }
    if ('gerLoteSim' in d) return gerPedirAtualizar(true, b);
    if ('gerLoteNao' in d) { gerEstado.confirmandoLote = null; gerDesenharAtualizar(); document.querySelector('[data-ger-lote]')?.focus(); return; }
    if ('gerRecarregar' in d) return gerCarregarGestao();
    if ('gerRecarregarPagina' in d) return location.reload();
    if ('gerAtualizarDeNovo' in d) return gerBuscarAtualizar();
    if ('gerSemDonoDeNovo' in d) return gerBuscarSemDono(true);
    if ('gerIrVendedores' in d) {
        if (typeof mostrarVisao === 'function') mostrarVisao('sellers', 'time');
        const det = document.getElementById('gerenciarVendedores');
        if (det) { det.open = true; det.scrollIntoView({ block: 'start' }); det.querySelector('summary')?.focus(); }
        return;
    }
    if ('intelIr' in d) return gerIrPara(d.intelIr);
    if ('intelAtender' in d) return abrirAtender();
}

function gerMudancaGeral(e) {
    const t = e.target;
    if (t.matches('[data-ger-abre]')) {
        t.closest('.ger-dia').querySelectorAll('select').forEach(s => { s.disabled = !t.checked; });
    } else if (t.matches('[data-ger-folga-vendedor]')) {
        gerEstado.folgaVendedor = t.value;
        gerDesenharFolgas();
        document.querySelector('[data-ger-folga-vendedor]')?.focus();
    } else if (t.matches('[data-ger-saiu]')) {
        gerEstado.redistribuirDe = t.value;
        gerEstado.redistribuirPara = null;
        gerBuscarPrevia().then(() => document.querySelector('[data-ger-saiu]')?.focus());
    } else if (t.matches('[data-ger-para]')) {
        gerEstado.redistribuirPara = [...document.querySelectorAll('[data-ger-para]:checked')].map(x => x.value);
        gerBuscarPrevia();
    } else if (t.matches('[data-intel-8h-de]')) {
        gerEstado.resumoDe = t.value;
        renderHoje8h();
        document.querySelector('[data-intel-8h-de]')?.focus();
    }
}

function gerEnvioGeral(e) {
    if (e.target.id !== 'gerHorarioForm') return;
    e.preventDefault();
    const r = gerDiasDoFormulario(gerLinhasDoHorario(e.target));
    if (r.erro) {
        const erro = document.getElementById('gerHorarioErro');
        erro.textContent = r.erro;
        erro.hidden = false;
        return;
    }
    gerSalvarHorario(e.target, r.dias);
}

// Chamado pelo app.js no início (DOMContentLoaded), depois das vistas (initInterface)
function initGerente() {
    document.addEventListener('click', gerCliqueGeral);
    document.addEventListener('change', gerMudancaGeral);
    document.addEventListener('submit', gerEnvioGeral);
    document.getElementById('btnOperacao')?.addEventListener('click', gerBuscarAtualizar);
    // A vista Gestão consulta o servidor quando é aberta (o seletor das vistas e o submenu ficam no interface.js)
    document.addEventListener('click', e => { if (e.target.closest('[data-visao="gestao"]')) renderGestao(); });
    gerVisibilidade();
}
