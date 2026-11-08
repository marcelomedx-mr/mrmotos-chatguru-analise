/* Gestão do gerente e inteligência comercial na tela (spec 019, frentes E e G).
 * - Gestão (Atendimento › Gestão, só o gerente): acessos ao painel (desligar e religar sem apagar), folgas por vendedor,
 *   horário da loja (vale da próxima segunda) e a carteira de quem saiu (Redistribuir, com prévia antes de gravar).
 * - "Atualizar agora" (Atualizações e pendências, só o gerente): o que vai rodar e o estado; o lote pago da IA só sai
 *   com o número de conversas que o gerente viu e confirmou.
 * - Fila "Sem dono" (Oportunidades, vendedor e gerente) com "Assumir"; "Voltar a chamar" com as voltas por motivo.
 * - Inteligência (Visão Geral › Inteligência, só o gerente) e "Hoje às 8h" (Visão Geral › Hoje, cada um a sua lista).
 * - Motivo da perda (GER_MOTIVOS_PERDA) e o registro de "copiou a mensagem sugerida" (gerRegistrarCopia), usados no app.js.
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
    const total = plano.length, ficam = (previa && previa.ficam_sem_dono) || 0;
    const partes = [];
    if (total) partes.push(`${total} ${total === 1 ? 'conversa quente vai' : 'conversas quentes vão'} para: ${porPessoa.map(p => `${nome(p.para)} ${p.n}`).join(', ')}.`);
    else if (ficam) partes.push('Nenhuma conversa quente para dividir.');
    if (ficam) partes.push(`${ficam} ${ficam === 1 ? 'fica sem vendedor ativo (fria ou antiga)' : 'ficam sem vendedor ativo (frias ou antigas)'}.`);
    return { total, ficam, porPessoa, texto: partes.join(' ') || 'Nenhuma conversa na carteira.' };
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
            confirmar: { pendentes: n, texto: `A última rodada deixou ${n} conversas esperando a IA. Mandar todas custa (lote pago): só confirme se quiser analisar agora.` } };
    }
    return { ...base, situacao: 'pronto', botao, titulo: 'Atualizar agora',
        texto: ia.sem_contagem ? 'Um lote da IA ainda está no Google: a confirmação aparece aqui quando ele voltar.'
            : `Busca as conversas novas e refaz a fila. A IA só roda sozinha com até ${ia.limite_sem_confirmar || 500} conversas; acima disso, ela espera você confirmar.` };
}

// Corpo do POST: {} (rodada leve) ou {confirmar_lote, pendentes} com o número que está na tela; null quando não dá
function gerCorpoAtualizar(estado, confirmarLote) {
    const t = gerTelaAtualizar(estado);
    if (!estado || !estado.pode_pedir || ['parado', 'rodando', 'na_fila'].includes(t.situacao)) return null;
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
    const sub = [espera && `chegou há ${espera}`, item.canal, item.msgs_lead ? `${item.msgs_lead} ${item.msgs_lead === 1 ? 'mensagem' : 'mensagens'}` : '']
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
