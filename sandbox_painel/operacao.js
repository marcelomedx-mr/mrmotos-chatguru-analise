/* Regras locais: não alteram o cache nem chamam IA. */

// Regra de venda (decisão do dono, docs/memoria/decisoes.md): indicador só conta o que o time confirmou
// ou o que o RevendaMais lançou para o telefone da conversa.
// A IA apenas sugere, e só em compra ou troca; consignação e venda para a loja nunca viram venda.
function negocioDeCompra(tipo) {
    return !tipo || tipo === 'compra' || tipo === 'troca';
}

// Venda do RevendaMais ligada à conversa (compra_rm ou venda_rm, cascata de 2026-11-07 em vendas_rm.py): conta como
// venda confirmada só a de confiança certa (telefone), forte (nome do comprador) ou revisada por alguém. A provável
// (a moto e o vendedor batem) aparece para conferir e fica fora das contas. compra_rm sem confiança é a do telefone,
// de antes da cascata. Quem já tinha comprado antes de escrever (pós-venda) não conta.
function vendaRMConta(rm) {
    if (!rm || rm.pos_venda) return false;
    return !rm.confianca || rm.metodo === 'revisado' || rm.confianca === 'certo' || rm.confianca === 'forte';
}

// Como a venda do RevendaMais foi ligada à conversa: o rótulo curto (lista de vendas do Estoque) e a frase da ficha.
function ligacaoVendaRM(rm) {
    const metodo = (rm && rm.metodo) || 'telefone';
    if (metodo === 'nome') return { curto: 'nome do comprador',
        frase: 'Reconhecida pelo nome do comprador, parecido com o desta conversa, que estava ativa perto do dia da venda.' };
    if (metodo === 'revisado') return { curto: 'conferida pela equipe',
        frase: 'Ligada a esta conversa por quem conferiu as vendas do RevendaMais.' };
    if (metodo === 'moto') return { curto: 'provável: mesma moto e vendedor',
        frase: 'Provável: a conversa cita a moto vendida e foi atendida pelo vendedor da venda. Confira antes de contar.' };
    return { curto: 'mesmo telefone', frase: 'Reconhecida pelo telefone do comprador, que é o desta conversa.' };
}

// registro: o que o time gravou para a conversa (confirmada/negada), se houver.
// fechamentoConferido: função, só avaliada quando não há registro.
function statusVendaLocal(c, registro, fechamentoConferido) {
    if (registro) return registro.status;
    // O RevendaMais lançou a venda para o telefone (ou o nome) desta conversa: é venda feita pelo WhatsApp, sem
    // precisar conferir.
    if (vendaRMConta(c.compra_rm) || vendaRMConta(c.venda_rm)) return 'confirmada';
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

// 0. Vendas confirmadas pela DATA DA VENDA (spec 019 A, decisão do dono de 08/11/2026): uma regra só em todo o painel
// (Visão Geral, "No mês", meta, Análises e o gráfico do resultado), dita no rótulo. Venda confirmada sem data não entra em
// período nenhum: antes caía no dia do 1º contato, e a venda de outubro de um contato de setembro contava em setembro.
// `dataDaVenda(c)` é a do visao.js (registro do time ou RevendaMais); `de`/`ate` vazios = sem limite.
const ROTULO_DATA_DA_VENDA = 'pela data da venda';
function vendasPelaData(conversas, de, ate, dataDaVenda) {
    return (conversas || []).filter(c => {
        if (!c || c._vendaStatus !== 'confirmada') return false;
        const d = String(dataDaVenda(c) || '').slice(0, 10);
        return !!d && (!de || d >= de) && (!ate || d <= ate);
    });
}
function vendasDoMes(conversas, mes, dataDaVenda) {
    return (conversas || []).filter(c => c && c._vendaStatus === 'confirmada'
        && !!mes && String(dataDaVenda(c) || '').slice(0, 7) === mes).length;
}

// 1. Meta mensal (Decisão a): só mostra percentual quando há meta cadastrada para o mês
function resumoMetaMes(vendasExibidas, metasObj, mesRef, pendentes = 0) {
    const meta = Number((metasObj && metasObj[mesRef] && metasObj[mesRef].loja) || 0);
    const totalVendas = Number(vendasExibidas) || 0;
    const totalPendentes = Number(pendentes) || 0;
    if (!(meta > 0)) {
        return {
            temMeta: false,
            meta: null,
            percentual: null,
            rotulo: 'Sem meta definida',
            acao: 'Definir meta',
            faltam: null,
            blocosVerdes: 0,
            blocosLaranja: 0,
            blocosVazios: 24,
        };
    }
    const totalBlocos = 24;
    const blocosVerdes = Math.min(totalBlocos, Math.round((totalVendas / meta) * totalBlocos));
    const blocosLaranja = Math.min(totalBlocos - blocosVerdes, Math.round((totalPendentes / meta) * totalBlocos));
    const blocosVazios = Math.max(0, totalBlocos - blocosVerdes - blocosLaranja);
    return {
        temMeta: true,
        meta,
        percentual: Math.round((totalVendas / meta) * 100),
        rotulo: `${totalVendas}/${meta} no mês`,
        acao: null,
        faltam: Math.max(0, meta - totalVendas),
        blocosVerdes,
        blocosLaranja,
        blocosVazios,
    };
}

// 2. Login de carteira (Decisão de 2026-10-16): escopoCarteira === true nunca enxerga vendas/devoluções do RevendaMais nem SAIDAS
function filtrarVendasRM(vendasRM, saidas, escopoCarteira) {
    if (escopoCarteira) return [];
    if (Array.isArray(vendasRM) && vendasRM.length > 0) return vendasRM;
    if (Array.isArray(saidas) && saidas.length > 0) {
        return saidas.filter(s => s && s.motivo === 'venda').map(s => ({
            nome: s.nome,
            veiculo: s.nome,
            data: s.saiu_em,
            _confirmada: null,
            _candidatos: [],
        }));
    }
    return [];
}

function filtrarDevolucoesRM(devolucoesRM, saidas, escopoCarteira) {
    if (escopoCarteira) return [];
    if (Array.isArray(devolucoesRM) && devolucoesRM.length > 0) return devolucoesRM;
    if (Array.isArray(saidas) && saidas.length > 0) {
        return saidas.filter(s => s && s.motivo === 'devolucao').map(s => ({
            nome: s.nome,
            veiculo: s.nome,
            data: s.saiu_em,
        }));
    }
    return [];
}

// 3. Cartão "Tarefas & fila do dia": mesma base, mesma janela, partição exclusiva nos 4 itens e feitasHoje na data de referência da base
function calcularTarefasFilaDia(conversasFila, opcoes = {}) {
    const lista = Array.isArray(conversasFila) ? conversasFila : [];
    const janela = opcoes.janela !== undefined ? String(opcoes.janela) : '7';
    const prios = Array.isArray(opcoes.prios) && opcoes.prios.length ? opcoes.prios : ['alta', 'media'];
    const refDiaISO = opcoes.refDiaISO || '';
    // Com o SellFlux junto, o dia da base vai da exportação do ChatGuru à última leitura do SellFlux (intervaloDoDia)
    const refAteISO = opcoes.refAteISO && opcoes.refAteISO > refDiaISO ? opcoes.refAteISO : refDiaISO;
    const retomadasMap = opcoes.retomadas || {};
    const fnIsRetomado = opcoes.isRetomado || (c => Boolean(c && c._retomado));
    const fnFinReprovado = opcoes.finReprovado || (c => Boolean(c && (c._finReprovado || c.gargalo_cod === 'FINANC_REPROVADO' || (c.fin_tentou && c.fin_aprovado === false))));
    const fnCadencia = opcoes.cadencia || (c => ({ estado: (c && c._estadoCadencia) || (c && c.ultimo_autor === 'lead' ? 'responder' : 'futuro'), retorno: Boolean(c && c._retorno) }));
    const fnDiasPendente = opcoes.diasPendente || ((est, c) => (c && c._diasPendente != null ? c._diasPendente : (c && c._diasParado != null ? c._diasParado : 0)));
    const fnQuerChegou = opcoes.querChegou || (c => Boolean(c && c._querChegou));
    const fnEsperaSemAnuncio = opcoes.esperaSemAnuncio || (c => Boolean(c && c._esperaSemAnuncio));
    const fnPerdeuPorFalta = opcoes.perdeuPorFaltaTemAgora || (c => Boolean(c && c._perdeuPorFaltaTemAgora));

    const quentes = [];
    const followups = [];
    const plantao = [];
    const match = [];

    for (const c of lista) {
        if (!c || c._fechado || fnIsRetomado(c)) continue;
        const est = fnCadencia(c) || {};
        const dias = fnDiasPendente(est, c);
        if (!est.retorno && janela && dias > Number(janela)) continue;

        const temPrio = Boolean(est.retorno || prios.includes(c.prioridade));
        const ehMatch = Boolean(fnQuerChegou(c) || fnEsperaSemAnuncio(c) || fnPerdeuPorFalta(c));

        // Alocação exclusiva na ordem de prioridade operacional para que a soma dos 4 itens === totalPendentes
        if (c.ultimo_autor === 'lead' && !c._fora && !fnFinReprovado(c) && temPrio) {
            quentes.push(c);
        } else if (c.ultimo_autor === 'lead' && Boolean(c._fora) && !fnFinReprovado(c) && temPrio) {
            plantao.push(c);
        } else if (['vencido', 'hoje'].includes(est.estado) && temPrio) {
            followups.push(c);
        } else if (ehMatch) {
            match.push(c);
        }
    }

    const pendentes = [...quentes, ...followups, ...plantao, ...match];
    const totalPendentes = pendentes.length;

    const baseFeitas = Array.isArray(opcoes.conversasTodas) ? opcoes.conversasTodas : lista;
    const noDiaDaBase = r => { const d = String((r && r.em) || '').slice(0, 10); return Boolean(r) && d >= refDiaISO && d <= refAteISO; };
    const feitasHoje = refDiaISO
        ? baseFeitas.filter(c => c && ((retomadasMap[c.id] || c._retomadas || []).some(noDiaDaBase))).length
        : 0;
    const totalTarefas = totalPendentes + feitasHoje;
    const pctProgresso = totalTarefas ? Math.round((feitasHoje / totalTarefas) * 100) : 100;

    return {
        janela,
        refDiaISO,
        refAteISO,
        totalPendentes,
        paraHoje: totalPendentes,
        feitasHoje,
        totalTarefas,
        pctProgresso,
        quentes: quentes.length,
        followups: followups.length,
        plantao: plantao.length,
        match: match.length,
        itens: {
            quentes,
            followups,
            plantao,
            match,
            todos: pendentes,
        },
    };
}

// 4. "Conferir N vendas": fonte única para o botão do topo e para a coluna/pílula "confirmar"
function listarVendasAConferir(conversasFila, fnVendaAConferir, busca = '') {
    const lista = Array.isArray(conversasFila) ? conversasFila : [];
    const fn = fnVendaAConferir || (c => Boolean(c && (c._vendaStatus === 'sugerida' || (!c._vendaStatus && c._vendaRM))));
    const termo = String(busca || '').toLowerCase().trim();
    const casaBusca = c => !termo || `${c.nome || ''} ${c.marca || ''} ${c.modelo || ''} ${c.proximo_passo || ''} ${c.resumo || ''}`.toLowerCase().includes(termo);
    return lista.filter(c => c && fn(c) && casaBusca(c));
}

function contarVendasAConferir(conversasFila, fnVendaAConferir, busca = '') {
    return listarVendasAConferir(conversasFila, fnVendaAConferir, busca).length;
}

// 5. Kanban (Decisão d): partição estrita (1 coluna por lead, soma de col.total === leadsFiltrados.length) e aviso de truncamento
function distribuirFilaKanban(leadsFiltrados, grupoAtual = 'todas', classificadores = {}, limitePorColuna = 50) {
    const lista = Array.isArray(leadsFiltrados) ? leadsFiltrados : [];
    const lim = Number(limitePorColuna) > 0 ? Number(limitePorColuna) : 50;

    const fnVendaAConferir = classificadores.vendaAConferir || (c => Boolean(c && (c._vendaStatus === 'sugerida' || (!c._vendaStatus && c._vendaRM))));
    const fnFinReprovado = classificadores.finReprovado || (c => Boolean(c && (c._finReprovado || c.gargalo_cod === 'FINANC_REPROVADO' || (c.fin_tentou && c.fin_aprovado === false))));
    const fnQuerChegou = classificadores.querChegou || (c => Boolean(c && c._querChegou));
    const fnQuerBaixou = classificadores.querBaixou || (c => Boolean(c && c._querBaixou));
    const fnPosVenda = classificadores.querPosVenda || (c => Boolean(c && c._querPosVenda));
    const fnRecontato = classificadores.querRecontato || (c => Boolean(c && c._querRecontato));
    const fnEsperaSemAnuncio = classificadores.esperaSemAnuncio || (c => Boolean(c && c._esperaSemAnuncio));
    const fnPerdeuPorFalta = classificadores.perdeuPorFaltaTemAgora || (c => Boolean(c && c._perdeuPorFaltaTemAgora));
    const fnRetomadaAtiva = classificadores.retomadaAtiva || (c => c && c._retomadaAtiva);
    const fnIsRetomado = classificadores.isRetomado || (c => Boolean(c && (c._retomado || fnRetomadaAtiva(c))));
    const fnCadencia = classificadores.cadencia || (c => ({ estado: (c && (c._estado || c._estadoCadencia)) || (c && c.ultimo_autor === 'lead' ? 'responder' : 'futuro') }));

    const definicoes = [
        { key: 'aguardando', icone: 'flame', label: 'Aguardando resposta' },
        { key: 'followups', icone: 'repeat', label: 'Follow-ups' },
        { key: 'esfriando', icone: 'snowflake', label: 'Esfriando' },
        { key: 'finreprovado', icone: 'ban', label: 'Fin. Reprovado' },
        { key: 'chegou', icone: 'sparkles', label: 'Chegou' },
        { key: 'baixou', icone: 'tag', label: 'Baixou o preço' },
        { key: 'semanuncio', icone: 'package', label: 'Sem Anúncio' },
        { key: 'estoque', icone: 'moto', label: 'Estoque' },
        { key: 'recontato', icone: 'refresh', label: 'Recontato' },
        { key: 'confirmar', icone: 'check-circle', label: 'Vendas a confirmar' },
        { key: 'posvenda', icone: 'star', label: 'Pós-venda' },
        { key: 'retomados', icone: 'pen', label: 'Retomados' },
    ];

    const mapa = Object.fromEntries(definicoes.map(d => [d.key, []]));
    const gruposEspecificos = new Set(definicoes.map(d => d.key));
    const fixo = gruposEspecificos.has(grupoAtual) ? grupoAtual : null;

    for (const c of lista) {
        if (!c) continue;
        if (fixo) {
            mapa[fixo].push(c);
            continue;
        }
        const est = fnCadencia(c) || {};
        if (fnVendaAConferir(c)) mapa.confirmar.push(c);
        else if (fnPosVenda(c)) mapa.posvenda.push(c);
        else if (fnFinReprovado(c)) mapa.finreprovado.push(c);
        else if (fnQuerChegou(c)) mapa.chegou.push(c);
        else if (fnQuerBaixou(c)) mapa.baixou.push(c);
        else if (fnEsperaSemAnuncio(c)) mapa.semanuncio.push(c);
        else if (fnPerdeuPorFalta(c)) mapa.estoque.push(c);
        else if (fnRecontato(c)) mapa.recontato.push(c);
        else if (c.ultimo_autor === 'lead') mapa.aguardando.push(c);
        else if (['vencido', 'hoje'].includes(est.estado)) mapa.followups.push(c);
        else if (fnIsRetomado(c)) mapa.retomados.push(c);
        else mapa.esfriando.push(c);
    }

    const montarColuna = d => {
        const itens = mapa[d.key];
        const truncado = itens.length > lim;
        return {
            key: d.key,
            id: d.key,
            icone: d.icone,
            label: d.label,
            title: d.label,
            total: itens.length,
            leads: itens,
            visiveis: itens.slice(0, lim),
            truncado,
            avisoTruncado: truncado ? `mostrando ${lim} de ${itens.length}` : null,
        };
    };

    const todasColunas = definicoes.map(montarColuna);
    if (fixo) {
        return todasColunas.filter(col => col.key === fixo || col.total > 0);
    }
    const principais = new Set(['aguardando', 'followups', 'esfriando', 'finreprovado', 'confirmar']);
    return todasColunas.filter(col => principais.has(col.key) || col.total > 0);
}

// 6. Rótulo de variação/queda com seta coerente com o sinal (nunca contradiz seta e sinal, ex: nunca "▲ -85%")
function formatarVariacaoSeta(valorOuDiff, opcoes = {}) {
    const { sufixo = '%', casas = 0, limiar = 0 } = opcoes || {};
    const n = Number(valorOuDiff);
    if (!Number.isFinite(n) || Math.abs(n) <= limiar) return '=';
    const abs = casas > 0 ? Math.abs(n).toFixed(casas) : String(Math.round(Math.abs(n)));
    return n > 0 ? `▲ ${abs}${sufixo}` : `▼ ${abs}${sufixo}`;
}

// 7a. Checklist do atendimento (spec 018, R5): os 8 passos do roteiro, "feitos ÷ que se aplicavam". Com `vendedor`,
// só o que AQUELE vendedor fez na conversa (roteiro_por_vendedor, que o 03 grava: "sim"/"nao"; o passo que não se
// aplicava nem vem). Sem `vendedor`, o checklist da conversa inteira (roteiro 1/0/null): é o número do time. data.js
// antigo, sem a avaliação (`porVendedor: false`): o checklist da conversa vai para o vendedor principal, como antes.
const ITENS_CHECKLIST = ['se_apresentou', 'qualificou_pagamento', 'apresentou_a_moto', 'ofereceu_simulacao',
    'ofereceu_alternativa', 'convidou_visita', 'pediu_fechamento', 'fez_follow_up'];

function checklistConversas(conversas, vendedor = null, { porVendedor = true } = {}) {
    const out = { feitos: 0, aplicaveis: 0, conversas: 0, itens: Object.fromEntries(ITENS_CHECKLIST.map(i => [i, [0, 0]])) };
    const valor = x => (x === 1 || x === 'sim' ? 1 : x === 0 || x === 'nao' ? 0 : null);
    (conversas || []).forEach(c => {
        let itens = null;
        if (!vendedor) itens = c.roteiro;
        else if (porVendedor) itens = vendedor.startsWith('_') ? null : (c.roteiro_por_vendedor || {})[vendedor];
        else if (c.vendedor_principal === vendedor) itens = c.roteiro;
        if (!itens || typeof itens !== 'object') return;
        let contou = false;
        ITENS_CHECKLIST.forEach(i => {
            const v = valor(itens[i]);
            if (v == null) return;
            out.itens[i][0] += v;
            out.itens[i][1] += 1;
            out.feitos += v;
            out.aplicaveis += 1;
            contou = true;
        });
        if (contou) out.conversas += 1;
    });
    return out;
}

// 7b. Quem vê o número do checklist de cada pessoa (spec 018): só o gerente vê o de todos; o vendedor vê o próprio
// e o do time (o servidor manda a ele só o próprio roteiro_por_vendedor), e a coluna não vira ranking. Login sem
// vendedor e sem ser gerente: só o time.
function checklistVisivel(vendedor, { gerente = false, eu = '' } = {}) {
    return !!gerente || (!!eu && vendedor === eu);
}

// 7a. "% até 15 min" (spec 019 A, decisão do dono de 08/11/2026): em minutos ÚTEIS, como o cartão diz, sobre as 1ªs
// respostas humanas. Uma conta só para o velocímetro da Visão Geral, o cartão e o placar do Atendimento (antes o placar
// usava o tempo corrido e o velocímetro o útil, cada um com uma base). Quem ficou sem resposta humana aparece à parte,
// nunca no meio da taxa. `taxa` é null sem nenhuma resposta: não inventa 0%.
const RESPOSTA_RAPIDA_MIN = 15;
function respostaRapidaUtil(conversas, limite = RESPOSTA_RAPIDA_MIN) {
    const t = (conversas || []).map(c => c && c.tempo_1a_resposta_util).filter(x => x != null && x >= 0);
    const rapidas = t.filter(x => x <= limite).length;
    const ate1h = t.filter(x => x > limite && x <= 60).length;
    return { respondidas: t.length, rapidas, ate1h, depois1h: t.length - rapidas - ate1h, taxa: t.length ? rapidas / t.length : null };
}

// 7. Resumo executivo da aba Atendimento (Command Deck dos vendedores). O 1º cartão é o checklist do time (spec 018:
// a nota da IA saiu da tela), sem "líder": nada de ranking por pessoa
function resumoAtendimentoTime(linhasVendedores = [], timeStats = {}, checklistTime = null) {
    const ativos = (linhasVendedores || []).filter(l => !l.desligado);

    // 1. Atendimento: passos do checklist feitos pelo time, e os que mais ficam para trás
    const ck = checklistTime || {};
    const itensCk = Object.entries(ck.itens || {}).filter(([, par]) => par && par[1] > 0)
        .map(([item, [sim, aplic]]) => ({ item, sim, aplicaveis: aplic, taxa: sim / aplic }));
    const faltam = [...itensCk].sort((a, b) => a.taxa - b.taxa || b.aplicaveis - a.aplicaveis).slice(0, 3);

    // 2. Velocidade 1ª resposta (do time; sem "mais ágil": nada de destaque por pessoa, decisão do dono de 08/11/2026)
    const pctRapido15m = Math.round(((timeStats.rapido || 0) * 100));

    // 3. Conversão & Seguimento
    const pctProposta = Math.round(((timeStats.proposta || 0) * 100));
    const pctNaoSeguiu = Math.round(((timeStats.naoSeguiu || 0) * 100));

    // 4. Carga & Fila Quente: quem tem cliente quente esperando, em ordem alfabética (sem "mais carregado")
    const comQuentes = ativos.filter(l => (l.quentes || 0) > 0).sort((a, b) => String(a.vendedor).localeCompare(String(b.vendedor)));
    const quentesTotal = comQuentes.reduce((s, l) => s + (l.quentes || 0), 0);

    return {
        atendimento: {
            feitos: ck.feitos || 0,
            aplicaveis: ck.aplicaveis || 0,
            taxa: ck.aplicaveis ? Math.round((ck.feitos || 0) / ck.aplicaveis * 100) : null,
            conversas: ck.conversas || 0,
            itens: itensCk,
            faltam,
        },
        velocidade: {
            t1rUtil: timeStats.t1rUtil ?? null,
            t1rCorrido: timeStats.t1r ?? null,
            pctRapido15m,
            primeiras: timeStats.primeiras || 0,
            respondidas: timeStats.respondidas || 0,
        },
        conversao: {
            leads: timeStats.leads || 0,
            pctProposta,
            pctNaoSeguiu,
            vendas: timeStats.vendas || 0,
        },
        carga: {
            quentesTotal,
            vendedoresComQuentes: comQuentes.map(l => ({ vendedor: l.vendedor, quentes: l.quentes, leads: l.leads || 0 })),
        },
    };
}

// 8. Resumo executivo da aba Motos / Produtos (Command Deck de Produtos & Estoque)
function resumoProdutosEstoque(modelosAgrupados = [], estoqueLista = [], saidasLista = [], giroLista = [], captacaoLinhas = []) {
    const ordenadosLeads = [...(modelosAgrupados || [])].sort((a, b) => (b.leads || 0) - (a.leads || 0));
    const top3Modelos = ordenadosLeads.slice(0, 3);
    const totalLeadsComModelo = ordenadosLeads.reduce((s, m) => s + (m.leads || 0), 0);

    // 2. Sem estoque (gargalo de compra)
    const comFalta = (modelosAgrupados || []).filter(m => (m.estoque || 0) > 0).sort((a, b) => b.estoque - a.estoque);
    const totalPerdidosSemEstoque = comFalta.reduce((s, m) => s + (m.estoque || 0), 0);
    const topFaltando = comFalta.slice(0, 3);

    // 3. Giro & Idade do Estoque
    const totalNoSite = (estoqueLista || []).length;
    const paradas = (estoqueLista || []).filter(it => Boolean(it._parada || (it.dias != null && it.dias >= 45)));
    const reduzidas = (estoqueLista || []).filter(it => (it.reducao || 0) > 0);
    const chegaram = (estoqueLista || []).filter(it => Boolean(it._chegouAgora || (it.dias != null && it.dias <= 7)));
    const pctSaudavel = totalNoSite > 0 ? Math.max(0, Math.round(((totalNoSite - paradas.length) / totalNoSite) * 100)) : 100;
    const girosValidos = (giroLista || []).map(g => g.giro).filter(v => Number.isFinite(v));
    const medianaDiasGiro = girosValidos.length ? Math.round(girosValidos.sort((a, b) => a - b)[Math.floor(girosValidos.length / 2)]) : null;

    // 4. Captação C2B2C
    const comProcura = (captacaoLinhas || []).filter(l => (l.procura || 0) > 0);
    const faltandoNaLoja = comProcura.filter(l => !(l.naLoja > 0));
    const topMatch = [...comProcura].sort((a, b) => (b.procura || 0) - (a.procura || 0))[0] || null;

    return {
        demanda: {
            totalModelos: ordenadosLeads.length,
            totalLeadsComModelo,
            lider: top3Modelos[0] || null,
            top3: top3Modelos,
        },
        semEstoque: {
            totalPerdidos: totalPerdidosSemEstoque,
            modelosFaltaCount: comFalta.length,
            principalFalta: topFaltando[0] || null,
            top3Falta: topFaltando,
        },
        giro: {
            totalNoSite,
            paradasCount: paradas.length,
            reduzidasCount: reduzidas.length,
            chegaramCount: chegaram.length,
            pctSaudavel,
            medianaDiasGiro,
        },
        captacao: {
            totalOferecidas: (captacaoLinhas || []).length,
            comProcuraCount: comProcura.length,
            faltamNaLojaCount: faltandoNaLoja.length,
            topMatch: topMatch ? { moto: topMatch.moto || topMatch.nome, procura: topMatch.procura } : null,
        },
    };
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
        ${c._ajusteDesatualizado ? '<p>' + ic('alert') + ' A conversa mudou após esta conferência. As correções da análise aguardam nova conferência; a atribuição de responsável continua valendo.</p>' : ''}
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
        ${uso.limite_tokens_mes ? `Limite de alerta: ${fmt(uso.limite_tokens_mes)} tokens. ${uso.alerta_limite ? 'Limite atingido.' : ''}` : 'Sem limite de alerta configurado.'}</p>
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
        await exigirGravacaoDisponivel();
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
        // Pelo veredus o servidor manda para o logout da Cloudflare (senão o login dela entra de novo sozinho).
        // Só caminho do próprio site: nada de outro endereço
        let destino = '/login.html';
        try {
            const resposta = await r.json();
            if (resposta && typeof resposta.destino === 'string' && resposta.destino.startsWith('/')
                && !resposta.destino.startsWith('//')) destino = resposta.destino;
        } catch (e) {}
        location.replace(destino);
    });
});

// Card de vendas da Visão Geral (2026-10-19): acompanha o período do filtro do topo. As barras dividem
// [ini, fim] por dia até 14 dias, por semana (7 dias, terminando em fim) até 120 dias e por mês acima disso
// (só os 12 meses mais recentes). Cada barra: { ini, fim, tipo }.
function baldesDoPeriodo(ini, fim) {
    if (!ini || !fim || ini > fim) return [];
    const data = s => new Date(s + 'T12:00:00Z');
    const iso = t => t.toISOString().slice(0, 10);
    const mais = (s, n) => { const t = data(s); t.setUTCDate(t.getUTCDate() + n); return iso(t); };
    const dias = Math.round((data(fim) - data(ini)) / 86400000) + 1;
    const baldes = [];
    if (dias <= 14) {
        for (let d = ini; d <= fim; d = mais(d, 1)) baldes.push({ ini: d, fim: d, tipo: 'dia' });
    } else if (dias <= 120) {
        for (let f = fim; f >= ini; f = mais(f, -7)) {
            const i = mais(f, -6);
            baldes.unshift({ ini: i < ini ? ini : i, fim: f, tipo: 'semana' });
        }
    } else {
        let mes = fim.slice(0, 7);
        while (mes >= ini.slice(0, 7) && baldes.length < 12) {
            const [a, m] = mes.split('-').map(Number);
            const primeiro = `${mes}-01`;
            const ultimo = iso(new Date(Date.UTC(a, m, 0, 12)));
            baldes.unshift({ ini: primeiro < ini ? ini : primeiro, fim: ultimo > fim ? fim : ultimo, tipo: 'mes' });
            mes = m === 1 ? `${a - 1}-12` : `${a}-${String(m - 1).padStart(2, '0')}`;
        }
    }
    return baldes;
}

// Período anterior para as comparações ▲▼ (2026-10-19): do mesmo tamanho e logo antes do escolhido; em "Este mês",
// o mesmo trecho do mês anterior (1 a 18/10 compara com 1 a 18/09; se o mês anterior for mais curto, até o fim dele).
function intervaloAnterior(ini, fim, modo) {
    if (!ini || !fim || ini > fim) return null;
    const data = s => new Date(s + 'T12:00:00Z');
    const iso = t => t.toISOString().slice(0, 10);
    const mais = (s, n) => { const t = data(s); t.setUTCDate(t.getUTCDate() + n); return iso(t); };
    if (modo === 'mes') {
        const [a, m] = ini.split('-').map(Number);
        const [pa, pm] = m === 1 ? [a - 1, 12] : [a, m - 1];
        const mesAnt = `${pa}-${String(pm).padStart(2, '0')}`;
        const ultimo = iso(new Date(Date.UTC(pa, pm, 0, 12)));
        const fimAnt = `${mesAnt}-${fim.slice(8, 10)}`;
        return { ini: `${mesAnt}-01`, fim: fimAnt > ultimo ? ultimo : fimAnt };
    }
    const dias = Math.round((data(fim) - data(ini)) / 86400000) + 1;
    return { ini: mais(ini, -dias), fim: mais(ini, -1) };
}

// Fila de Oportunidades e Modo atendimento seguem o período do topo pela data da ÚLTIMA mensagem (decisão do
// dono em 2026-10-19, no lugar da de 23/09 que ignorava o período): "7 dias" = quem conversou nos últimos 7 dias,
// mesmo com primeiro contato antigo. Sem período ("Tudo"), entra todo mundo.
function ultimaMsgNoPeriodo(c, de, ate) {
    if (!de && !ate) return true;
    const dia = ((c && (c.ultima_msg_iso || c.primeira_msg_iso)) || '').slice(0, 10);
    if (!dia) return false;
    return (!de || dia >= de) && (!ate || dia <= ate);
}

// O que o time fez no período, pela data da MENSAGEM (decisão do dono em 2026-11-06): conta o cliente antigo atendido
// no dia, que o filtro por 1º contato deixava de fora. `atividade_time` vem do 03 ([dia, autor, enviadas, modelos],
// como o relatório "Mensagens enviadas por usuário" do ChatGuru). `conta(autor)` escolhe quem entra (time ativo,
// filtro de vendedor). "novas" = conversa com 1º contato dentro do período; "soModelo" = conversa em que só saiu
// mensagem de modelo (retomada); no time, cada conversa conta uma vez.
function atividadeNoPeriodo(conversas, de, ate, { conta = () => true } = {}) {
    const novo = () => ({ conversas: new Map(), novas: new Set(), mensagens: 0, modelos: 0 });   // id → [enviadas, modelos]
    const time = novo();
    const porVendedor = new Map();
    let temDados = false;
    for (const c of conversas || []) {
        if (!Array.isArray(c.atividade_time)) continue;
        temDados = true;
        const primeira = (c.primeira_msg_iso || '').slice(0, 10);
        for (const [dia, autor, enviadas, modelos] of c.atividade_time) {
            if ((de && dia < de) || (ate && dia > ate) || !conta(autor)) continue;
            if (!porVendedor.has(autor)) porVendedor.set(autor, novo());
            for (const alvo of [porVendedor.get(autor), time]) {
                const [e, m] = alvo.conversas.get(c.id) || [0, 0];
                alvo.conversas.set(c.id, [e + (enviadas || 0), m + (modelos || 0)]);
                if (!de || primeira >= de) alvo.novas.add(c.id);
                alvo.mensagens += enviadas || 0;
                alvo.modelos += modelos || 0;
            }
        }
    }
    const resumo = x => ({ conversas: x.conversas.size, novas: x.novas.size, antigas: x.conversas.size - x.novas.size,
        soModelo: [...x.conversas.values()].filter(([e, m]) => e > 0 && e === m).length,
        mensagens: x.mensagens, modelos: x.modelos });
    return { temDados, time: resumo(time), porVendedor: new Map([...porVendedor].map(([v, x]) => [v, resumo(x)])) };
}

// Começo e fim do atendimento de cada um (pedido do dono, 2026-11-09): a 1ª e a última mensagem que a pessoa mandou em
// cada dia (atividade_time, 5º e 6º campos, 'HH:MM', gravados pelo 03). Num dia só, os horários do dia; em vários, a
// mediana dos começos e a dos fins, com quantos dias. O time: quem começou primeiro e quem parou por último, por dia.
// `porDia` (dia → [início, fim]) serve ao relatório do dia. data.js antigo (sem as horas): nada, e a coluna fica "—"
function expedienteNoPeriodo(conversas, de, ate, { conta = () => true } = {}) {
    const porPessoa = new Map(), doTime = new Map();
    const juntar = (m, dia, ini, fim) => {
        const x = m.get(dia);
        m.set(dia, x ? [ini < x[0] ? ini : x[0], fim > x[1] ? fim : x[1]] : [ini, fim]);
    };
    for (const c of conversas || []) {
        if (!Array.isArray(c.atividade_time)) continue;
        for (const [dia, autor, , , ini, fim] of c.atividade_time) {
            if (!ini || !fim || (de && dia < de) || (ate && dia > ate) || !conta(autor)) continue;
            if (!porPessoa.has(autor)) porPessoa.set(autor, new Map());
            juntar(porPessoa.get(autor), dia, ini, fim);
            juntar(doTime, dia, ini, fim);
        }
    }
    const minutos = h => Number(h.slice(0, 2)) * 60 + Number(h.slice(3, 5));
    const hora = m => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;
    const mediana = xs => {
        const s = [...xs].sort((a, b) => a - b), meio = Math.floor(s.length / 2);
        return s.length % 2 ? s[meio] : Math.round((s[meio - 1] + s[meio]) / 2);
    };
    const resumo = m => {
        if (!m.size) return null;
        const dias = [...m.values()];
        if (dias.length === 1) return { inicio: dias[0][0], fim: dias[0][1], dias: 1, mediana: false, porDia: m };
        return { inicio: hora(mediana(dias.map(d => minutos(d[0])))), fim: hora(mediana(dias.map(d => minutos(d[1])))),
            dias: dias.length, mediana: true, porDia: m };
    };
    return { porVendedor: new Map([...porPessoa].map(([v, m]) => [v, resumo(m)])), time: resumo(doTime) };
}

// Relatório do dia do gerente (pedido do dono, 2026-11-09): o que cada vendedor fez num dia. Pela data da MENSAGEM
// (atividade_time): começo e fim, conversas, mensagens e as só de modelo, e o checklist das conversas em que a pessoa
// mandou mensagem no dia. Leads novos do dia: a 1ª resposta é de quem respondeu primeiro (primeiro_responsavel), em
// minutos úteis. Da avaliação (eventos do dia do caso, os do painel: 2 semanas): resposta no prazo e retomada
// [acertos, casos] com o peso da falta dividida, esquecidos, sem resposta, vendas e assistências; o que ficou com o
// time não pesa para ninguém. `conta(autor)` escolhe quem entra; `naEquipe` diz quem é do time nos leads novos.
function relatorioDoDia(conversas, dia, { conta = () => true, naEquipe = () => true, eventos = [] } = {}) {
    const nova = () => ({ ids: new Set(), conversasDia: [], mensagens: 0, modelos: 0, soModelo: 0, inicio: '', fim: '', novos: [],
        resposta: [0, 0], retomada: [0, 0], esquecidos: 0, abandonados: 0, vendas: 0, assistencias: 0, eventos: 0 });
    const pessoas = new Map(), time = nova();
    const de = v => { if (!pessoas.has(v)) pessoas.set(v, nova()); return pessoas.get(v); };
    for (const c of conversas || []) {
        for (const [d, autor, enviadas, modelos, ini, fim] of c.atividade_time || []) {
            if (d !== dia || !conta(autor)) continue;
            const p = de(autor);
            for (const alvo of [p, time]) {
                if (!alvo.ids.has(c.id)) { alvo.ids.add(c.id); alvo.conversasDia.push(c); }
                alvo.mensagens += enviadas || 0;
                alvo.modelos += modelos || 0;
                if (ini && (!alvo.inicio || ini < alvo.inicio)) alvo.inicio = ini;
                if (fim && fim > alvo.fim) alvo.fim = fim;
            }
            if (enviadas > 0 && enviadas === modelos) p.soModelo += 1;
        }
        if ((c.primeira_msg_iso || '').slice(0, 10) === dia && naEquipe(c.primeiro_responsavel) && conta(c.primeiro_responsavel)) {
            de(c.primeiro_responsavel).novos.push(c);
            time.novos.push(c);
        }
    }
    for (const e of eventos || []) {
        if (!e || String(e.quando || '').slice(0, 10) !== dia || !e.vendedor || !conta(e.vendedor)) continue;
        const peso = e.peso == null ? 1 : e.peso;
        const conta1 = e.resultado !== 'time';
        for (const alvo of [de(e.vendedor), time]) {
            alvo.eventos += 1;
            if (!conta1) continue;
            if (e.tipo === 'resposta') { alvo.resposta[0] += 1; alvo.resposta[1] += 1; }
            if (e.tipo === 'resposta_fora') alvo.resposta[1] += peso;
            if (e.tipo === 'retomada') { alvo.retomada[0] += 1; alvo.retomada[1] += 1; }
            if (e.tipo === 'retomada_fora') alvo.retomada[1] += peso;
            if (e.tipo === 'esquecido') alvo.esquecidos += peso;
            if (e.tipo === 'abandonado') alvo.abandonados += peso;
            if (e.tipo === 'venda') alvo.vendas += 1;
            if (e.tipo === 'assistencia') alvo.assistencias += 1;
        }
    }
    const fechar = (x, v) => ({ conversas: x.ids.size, conversasDia: x.conversasDia, mensagens: x.mensagens, modelos: x.modelos,
        soModelo: x.soModelo, inicio: x.inicio || null, fim: x.fim || null, novos: x.novos.length, leadsNovos: x.novos,
        primeira: respostaRapidaUtil(x.novos), checklist: checklistConversas(x.conversasDia, v),
        resposta: x.resposta, retomada: x.retomada, esquecidos: x.esquecidos, abandonados: x.abandonados,
        vendas: x.vendas, assistencias: x.assistencias, eventos: x.eventos });
    return { pessoas: new Map([...pessoas].map(([v, x]) => [v, fechar(x, v)])), time: fechar(time, null) };
}

// Dias com mensagem do time, do mais novo para o mais velho (o seletor do relatório do dia anda por eles)
function diasComAtividade(conversas, conta = () => true) {
    const dias = new Set();
    for (const c of conversas || []) for (const [d, autor] of c.atividade_time || []) if (conta(autor)) dias.add(d);
    return [...dias].sort().reverse();
}

// Modo atendimento: anda pela fila sem dar a volta (da primeira não salta para a última).
// Devolve o novo índice, ou null quando não há para onde ir.
function indiceVizinho(idx, passo, total) {
    if (!total) return null;
    const novo = idx + passo;
    return novo < 0 || novo >= total ? null : novo;
}

// Aba Funil & Gargalos (2026-10-19): números do painel de resumo, calculados num lugar só e testados.
// funilOrdem: etapas na ordem (a primeira é "sem atendimento"); grupos: { silencio: Set, dinheiro: Set } de gargalos.
function resumoFunil(conversas = [], funilOrdem = [], grupos = {}) {
    const lista = conversas || [];
    const idx = Object.fromEntries(funilOrdem.map((s, i) => [s, i]));
    const total = lista.length;
    const semAtendimento = lista.filter(c => c.funil === funilOrdem[0]).length;
    const chegou = s => lista.filter(c => (idx[c.funil] ?? -1) >= idx[s]).length;

    // Funil cumulativo: quem chegou em cada etapa ou além; queda = quanto não passou da etapa anterior
    const etapas = funilOrdem.slice(1).map(s => ({ etapa: s, n: chegou(s) }));
    let maiorQueda = null;
    etapas.forEach((e, i) => {
        const anterior = i === 0 ? total - semAtendimento : etapas[i - 1].n;
        e.daAnterior = anterior ? e.n / anterior : null;
        if (i > 0 && e.daAnterior != null && (!maiorQueda || 1 - e.daAnterior > maiorQueda.queda)) {
            maiorQueda = { etapa: e.etapa, queda: 1 - e.daAnterior };
        }
    });
    const nEtapa = s => (etapas.find(e => e.etapa === s) || { n: 0 }).n;

    // Perdas: conversas com motivo apontado, fora as vendas fechadas
    const perdidas = lista.filter(c => c.gargalo_cod && c.gargalo_cod !== 'VENDA_FECHADA');
    const contagem = {};
    perdidas.forEach(c => { contagem[c.gargalo_cod] = (contagem[c.gargalo_cod] || 0) + 1; });
    const motivos = Object.entries(contagem).sort((a, b) => b[1] - a[1])
        .map(([cod, n]) => ({ cod, n, share: n / perdidas.length }));
    const noGrupo = conjunto => perdidas.filter(c => conjunto && conjunto.has(c.gargalo_cod)).length;
    const silencio = noGrupo(grupos.silencio);
    const dinheiro = noGrupo(grupos.dinheiro);
    const estoque = perdidas.filter(c => c.gargalo_cod === 'SEM_ESTOQUE').length;

    // Financiamento: taxa = aprovados ÷ (aprovados + reprovados); melhor financeira com 3+ respostas
    const fin = lista.filter(c => c.fin_tentou);
    const aprovados = fin.filter(c => c.fin_aprovado === true).length;
    const reprovados = fin.filter(c => c.fin_aprovado === false).length;
    const chave = n => String(n).toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '')
        .replace(/\b(banco|financeira|financiamento)\b/g, '').trim();
    const porBanco = {};
    lista.filter(c => c.financeira && (c.fin_aprovado === true || c.fin_aprovado === false)).forEach(c => {
        const k = chave(c.financeira);
        const b = porBanco[k] = porBanco[k] || { nome: c.financeira, aprovados: 0, decididos: 0 };
        b.decididos++;
        if (c.fin_aprovado === true) b.aprovados++;
    });
    const melhor = Object.values(porBanco).filter(b => b.decididos >= 3)
        .map(b => ({ ...b, taxa: b.aprovados / b.decididos }))
        .sort((a, b) => (b.taxa - a.taxa) || (b.decididos - a.decididos))[0] || null;

    return {
        total,
        semAtendimento,
        etapas,
        maiorQueda,
        proposta: nEtapa('proposta'),
        pctProposta: total ? nEtapa('proposta') / total : 0,
        fechamento: nEtapa('fechamento'),
        perdas: { total: perdidas.length, motivos, silencio, dinheiro, estoque, outros: perdidas.length - silencio - dinheiro - estoque },
        financiamento: {
            tentou: fin.length, aprovados, reprovados, semResposta: fin.length - aprovados - reprovados,
            taxa: aprovados + reprovados ? aprovados / (aprovados + reprovados) : null, melhor,
        },
    };
}

// Primeiro nome do contato; vazio quando não há nome de verdade (".", emoji, número), para não sair "Oi .!"
function primeiroNome(c) {
    const nome = ((c && c.nome) || '').trim().split(/\s+/)[0] || '';
    return /\p{L}/u.test(nome) ? nome : '';
}

// Quadro de metas (decisão de 2026-10-20): as vendas de cada vendedor vêm do RevendaMais, no período do
// filtro do topo. O RevendaMais tem outro cadastro de vendedores, então o nome de lá é ligado ao do painel:
// nome inteiro igual (sem acento e sem caixa), um nome de duas ou mais palavras contido no outro, ou o
// primeiro nome quando só um vendedor do painel o tem. Na dúvida não liga: a venda fica numa linha com o nome do RevendaMais.
function pedacosDeNome(nome) {
    return String(nome || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().match(/[a-z0-9]+/g) || [];
}

function vendedorDoPainelPeloRM(nomeRM, vendedores, curto = n => n) {
    const rm = pedacosDeNome(nomeRM);
    if (!rm.length) return null;
    const lista = (vendedores || []).map(v => ({ v, p: pedacosDeNome(curto(v)) })).filter(x => x.p.length);
    const unico = achados => achados.length === 1 ? achados[0].v : null;
    const iguais = lista.filter(x => x.p.join(' ') === rm.join(' '));
    if (iguais.length) return unico(iguais);
    // Um nome de uma palavra só ("Marcelo") cai na regra do primeiro nome, que exige um único no painel
    const contido = (a, b) => a.length > 1 && a.every(p => b.includes(p));
    const parecidos = lista.filter(x => contido(rm, x.p) || contido(x.p, rm));
    if (parecidos.length) return unico(parecidos);
    return unico(lista.filter(x => x.p[0] === rm[0]));
}

function vendasRMPorVendedor(vendasRM, vendedores, de, ate, curto = n => n) {
    const r = { total: 0, porVendedor: {}, semCadastro: {}, semVendedor: 0 };
    const ligados = new Map();
    (vendasRM || []).forEach(v => {
        const dia = (v && v.data || '').slice(0, 10);
        if (!dia || (de && dia < de) || (ate && dia > ate)) return;
        r.total += 1;
        const nomeRM = String(v.vendedor || '').trim();
        if (!nomeRM) { r.semVendedor += 1; return; }
        if (!ligados.has(nomeRM)) ligados.set(nomeRM, vendedorDoPainelPeloRM(nomeRM, vendedores, curto));
        const doPainel = ligados.get(nomeRM);
        if (doPainel) r.porVendedor[doPainel] = (r.porVendedor[doPainel] || 0) + 1;
        else r.semCadastro[nomeRM] = (r.semCadastro[nomeRM] || 0) + 1;
    });
    return r;
}

// A meta é mensal. O mês é o do início do período quando ele começa no dia 1 ("Este mês" no topo) ou o do
// fim do período. % da meta e ritmo só fazem sentido quando o período é esse mês, do dia 1 em diante.
function janelaDaMeta(de, ate, hoje) {
    const fim = ate && ate < hoje ? ate : hoje;
    const mes = (de && de.endsWith('-01') ? de : fim).slice(0, 7);
    const diasMes = new Date(+mes.slice(0, 4), +mes.slice(5, 7), 0).getDate();
    const comparaMeta = de === mes + '-01' && fim.slice(0, 7) === mes;
    const dia = Math.max(1, Math.min(diasMes, +fim.slice(8, 10) || 1));
    return { mes, comparaMeta, dia, diasMes, ritmo: n => Math.round(n / dia * diasMes) };
}

// Baixou o preço (2026-10-21): a moto teve a última mudança de preço para baixo nos últimos `dias` dias.
// precos = [[AAAA-MM-DD, preço], ...] na ordem em que o site mudou (00b_estoque.py só grava quando muda).
// Devolve { dia, de, para, valor } comparando com o preço logo antes da baixa, ou null.
const DIAS_BAIXOU = 7;
function baixaRecente(it, diaRef, dias = DIAS_BAIXOU) {
    const p = it && Array.isArray(it.precos) ? it.precos : [];
    if (p.length < 2 || !diaRef) return null;
    const [dia, para] = p[p.length - 1], de = p[p.length - 2][1];
    if (typeof para !== 'number' || typeof de !== 'number' || !(para < de) || !dia) return null;
    const passou = Math.round((Date.UTC(+diaRef.slice(0, 4), +diaRef.slice(5, 7) - 1, +diaRef.slice(8, 10))
        - Date.UTC(+dia.slice(0, 4), +dia.slice(5, 7) - 1, +dia.slice(8, 10))) / 864e5);
    return passou >= 0 && passou <= dias ? { dia, de, para, valor: de - para } : null;
}

// Quem avisar da baixa: cliente com o modelo no estoque (c._estoque) que baixou e parado desde ANTES do dia da
// baixa (se falou no dia ou depois, pode já saber). podeAvisar(c): os mesmos cortes do aviso de "chegou a moto".
// Quem achou caro (gargalo preço/parcela ou objeção preço/parcela) vem primeiro; depois a conversa mais recente.
function quemAvisarBaixa(conversas, diaRef, podeAvisar, dias = DIAS_BAIXOU) {
    const achouCaro = c => c.gargalo_cod === 'PRECO_ALTO' || c.gargalo_cod === 'PARCELA_ALTA'
        || c.objecao === 'preco' || c.objecao === 'parcela';
    const lista = [];
    (conversas || []).forEach(c => {
        if (!Array.isArray(c._estoque) || !c._estoque.length || !podeAvisar(c)) return;
        const ultima = (c.ultima_msg_iso || '').slice(0, 10);
        for (const it of c._estoque) {
            const baixa = baixaRecente(it, diaRef, dias);
            if (baixa && ultima && ultima < baixa.dia) { lista.push({ c, it, baixa, achouCaro: achouCaro(c) }); return; }
        }
    });
    return lista.sort((a, b) => (b.achouCaro - a.achouCaro)
        || (b.c.ultima_msg_iso || '').localeCompare(a.c.ultima_msg_iso || ''));
}

// Aviso de cliente quente sem resposta (2026-10-21): só para quem está com o painel aberto, nada sai do painel.
// lista: os "Quentes" (quentesAguardando). agora: Date. refISO: horário da última mensagem exportada (a base não é ao
// vivo: o vendedor pode ter respondido depois dela, por isso o aviso mostra a idade da base). horario: { semana: [ini,
// fim], sabado: [ini, fim] } em horas, segunda a sexta e sábado; domingo fechado.
// Só avisa com a loja aberta e só por quem escreveu hoje (quem escreveu à noite é do "plantão"); a espera conta da
// mensagem ou da abertura da loja, o que vier depois. Devolve { aberta, itens: [{ c, esperaMin }], baseMin, baseISO }.
// refISO também pode ser uma função c => horário da base daquela conversa (cada origem tem o seu "até",
// referenciaDaConversa): aí baseMin/baseISO são os da base mais velha entre os clientes do aviso.
const LIMITE_QUENTE_MIN = 15;
function alertasQuentes(lista, agora, { refISO = '', horario = { semana: [8, 18], sabado: [8, 12] }, limiteMin = LIMITE_QUENTE_MIN } = {}) {
    const local = iso => {
        const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso || '');
        return m ? new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5]) : null;
    };
    const idade = iso => { const ref = local(iso); return ref ? Math.max(0, Math.floor((agora - ref) / 60000)) : null; };
    const porConversa = typeof refISO === 'function';
    let baseISO = porConversa ? '' : refISO;
    let baseMin = porConversa ? null : idade(refISO);
    const dia = (agora.getDay() + 6) % 7;   // 0 = segunda
    // Horário de cada dia (spec 019: o gerente edita; gerHorarioDaTela manda `dias`); sem ele, semana e sábado
    const faixa = horario.dias ? horario.dias[dia] || null : dia <= 4 ? horario.semana : dia === 5 ? horario.sabado : null;
    const horaAgora = agora.getHours() + agora.getMinutes() / 60;
    const aberta = !!faixa && horaAgora >= faixa[0] && horaAgora < faixa[1];
    if (!aberta) return { aberta, itens: [], baseMin, baseISO };
    const abertura = new Date(agora.getFullYear(), agora.getMonth(), agora.getDate(), Math.floor(faixa[0]), Math.round((faixa[0] % 1) * 60));
    const itens = [];
    (lista || []).forEach(c => {
        const t = local(c.ult_msg_cliente_iso);
        if (!t || c.ultimo_autor !== 'lead' || t.toDateString() !== agora.toDateString()) return;
        const esperaMin = Math.floor((agora - Math.max(t, abertura)) / 60000);
        if (esperaMin < limiteMin) return;
        itens.push({ c, esperaMin });
        if (porConversa) {
            const iso = refISO(c), min = idade(iso);
            if (min != null && (baseMin == null || min > baseMin)) { baseMin = min; baseISO = iso; }
        }
    });
    return { aberta, itens: itens.sort((a, b) => b.esperaMin - a.esperaMin), baseMin, baseISO };
}

// Cada origem tem o seu "até" (2026-11-01): o ChatGuru vale até a última exportação (manual); o SellFlux, até a última
// leitura (a cada 10 min). meta: o do data.js (chatguru_ate, sellflux_ate, data_referencia_iso, ultima_atividade_iso).
function referenciaDaConversa(c, meta) {
    const m = meta || {};
    const doSellFlux = String((c && c.id) || '').startsWith('sf_');
    return (doSellFlux ? (m.sellflux_ate || m.ultima_atividade_iso) : m.chatguru_ate) || m.data_referencia_iso || '';
}

// O "dia da base" das visões do dia (2026-11-01): do "até" mais antigo (data_referencia_iso, o do ChatGuru enquanto a
// análise dele estiver ligada) ao mais novo (ultima_atividade_iso). O Instagram que chegou depois da exportação do
// ChatGuru não some e o dia do ChatGuru não fica vazio. { de, ate } em AAAA-MM-DD; com uma origem só, de === ate.
function intervaloDoDia(meta) {
    const m = meta || {};
    const de = String(m.data_referencia_iso || m.ultima_atividade_iso || '').slice(0, 10);
    const ate = String(m.ultima_atividade_iso || '').slice(0, 10);
    return { de, ate: ate > de ? ate : de };
}

// Pós-venda e recompra (2026-10-21): quem comprou (data da venda confirmada pelo time ou do RevendaMais pelo telefone)
// recebe 3 contatos, cada um numa janela contada da compra. Uma etapa está feita quando há qualquer contato registrado
// a partir do 1º dia da janela (o registro "comprou", do dia da venda, não conta); janela vencida não volta.
const ETAPAS_POS_VENDA = [
    { id: 'satisfacao', de: 7, ate: 20, label: 'Satisfação e avaliação' },
    { id: 'indicacao', de: 30, ate: 59, label: 'Pedir indicação' },
    { id: 'troca', de: 365, ate: 730, label: 'Oferta de troca' },
];
function diaUTC(iso) { return Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10)); }
function somarDiasISO(iso, n) { return new Date(diaUTC(iso) + n * 864e5).toISOString().slice(0, 10); }

// Etapa devida hoje: { etapa, dias (desde a compra), inicio (1º dia da janela) }, ou null
function etapaPosVenda(dataVenda, registros, hoje) {
    if (!dataVenda || !hoje) return null;
    const dias = Math.round((diaUTC(hoje) - diaUTC(dataVenda)) / 864e5);
    const etapa = ETAPAS_POS_VENDA.find(e => dias >= e.de && dias <= e.ate);
    if (!etapa) return null;
    const inicio = somarDiasISO(dataVenda, etapa.de);
    const feita = (registros || []).some(r => (r.em || '').slice(0, 10) >= inicio);
    return feita ? null : { etapa, dias, inicio };
}

// Lista do dia: satisfação primeiro (a janela mais curta, vence antes), depois indicação e troca; na mesma etapa,
// a compra mais antiga (mais perto de perder a janela). dataDe(c) e registrosDe(c) vêm do painel.
function quemPosVenda(conversas, hoje, dataDe, registrosDe) {
    const ordem = Object.fromEntries(ETAPAS_POS_VENDA.map((e, i) => [e.id, i]));
    const lista = [];
    (conversas || []).forEach(c => {
        const e = etapaPosVenda(dataDe(c), registrosDe(c), hoje);
        if (e) lista.push({ c, ...e });
    });
    return lista.sort((a, b) => (ordem[a.etapa.id] - ordem[b.etapa.id]) || (b.dias - a.dias));
}

// Recontato por motivo de perda (2026-10-21). Três motivos, cada um com o dia em que o recontato passa a valer:
//  • parecida: desistiu por falta (SEM_ESTOQUE), chegou uma moto parecida e ele está parado desde antes da chegada;
//    vale do dia da chegada. parecida = { it, desde } vem do painel (mesma categoria e preço que ele pode pagar).
//  • fin: financiamento reprovado, de 30 a 45 dias sem conversa (bancos e condições mudam; outra entrada, avalista).
//  • pesquisando: só pesquisando (APENAS_CONSULTA), de 60 a 120 dias sem conversa.
// Uma vez por janela: some com qualquer contato registrado a partir do dia em que passou a valer.
const RECONTATO = {
    parecida: { ordem: 0, label: 'Desistiu por falta: chegou moto parecida' },
    fin: { ordem: 1, de: 30, ate: 45, label: 'Financiamento reprovado: tentar de novo' },
    pesquisando: { ordem: 2, de: 60, ate: 120, label: 'Só pesquisando: retomar' },
};
function recontatoPorPerda(c, hoje, { parecida = null, registros = [] } = {}) {
    const ultima = (c.ultima_msg_iso || '').slice(0, 10);
    if (!ultima || !hoje) return null;
    const dias = Math.round((diaUTC(hoje) - diaUTC(ultima)) / 864e5);
    let r = null;
    if (c.gargalo_cod === 'SEM_ESTOQUE' && parecida && parecida.desde && ultima < parecida.desde && dias <= 120) {
        r = { motivo: 'parecida', inicio: parecida.desde, it: parecida.it };
    } else if (c.gargalo_cod === 'FIN_REPROVADO' && dias >= RECONTATO.fin.de && dias <= RECONTATO.fin.ate) {
        r = { motivo: 'fin', inicio: somarDiasISO(ultima, RECONTATO.fin.de) };
    } else if (c.gargalo_cod === 'APENAS_CONSULTA' && dias >= RECONTATO.pesquisando.de && dias <= RECONTATO.pesquisando.ate) {
        r = { motivo: 'pesquisando', inicio: somarDiasISO(ultima, RECONTATO.pesquisando.de) };
    }
    if (!r || (registros || []).some(x => (x.em || '').slice(0, 10) >= r.inicio)) return null;
    return { ...r, dias, label: RECONTATO[r.motivo].label };
}

// Lista do dia: moto parecida primeiro (oferta concreta), depois crédito e pesquisa; no mesmo motivo, o mais perto de
// vencer a janela (mais dias parado). podeAvisar(c), parecidaDe(c) e registrosDe(c) vêm do painel.
function quemRecontatar(conversas, hoje, podeAvisar, parecidaDe, registrosDe) {
    const lista = [];
    (conversas || []).forEach(c => {
        if (!podeAvisar(c)) return;
        const r = recontatoPorPerda(c, hoje, { parecida: parecidaDe(c), registros: registrosDe(c) });
        if (r) lista.push({ c, ...r });
    });
    return lista.sort((a, b) => (RECONTATO[a.motivo].ordem - RECONTATO[b.motivo].ordem) || (b.dias - a.dias));
}

// Faixa provável de uma taxa (intervalo de Wilson, 95%): [mínimo, máximo]. Com poucos casos a faixa é larga e uma
// taxa alta pode ser sorte; sem casos, vai de 0 a 1.
function faixaWilson(sim, n, z = 1.96) {
    if (!n) return [0, 1];
    const p = sim / n, c = p + z * z / (2 * n), m = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)), d = 1 + z * z / n;
    return [Math.max(0, (c - m) / d), Math.min(1, (c + m) / d)];
}

// Onde investir em anúncio (2026-10-21), parte 1: conversão por canal com a venda real (RevendaMais pelo telefone ou
// confirmada pelo time; compraDe(c) devolve a data ou null). Só quem quer comprar ou trocar e teve o 1º contato há
// 21 dias ou mais (antes disso ainda não deu tempo de comprar). Selo só com diferença confiável para a média:
// "rende mais" quando o mínimo provável do canal passa a média; "rende menos" quando o máximo provável fica abaixo.
const MATURACAO_CANAL_DIAS = 21;
function conversaoPorCanal(conversas, hoje, compraDe, maturacao = MATURACAO_CANAL_DIAS) {
    const limite = somarDiasISO(hoje, -maturacao);
    const base = (conversas || []).filter(c => {
        const t = c.tipo_negocio;
        const primeiro = (c.primeira_msg_iso || '').slice(0, 10);
        return primeiro && primeiro <= limite && (!t || t === 'compra' || t === 'troca');
    });
    const porCanal = new Map();
    base.forEach(c => {
        const canal = c.canal || 'Não identificado';
        const l = porCanal.get(canal) || { canal, leads: 0, vendas: 0, dias: [] };
        l.leads++;
        const compra = compraDe(c);
        if (compra) {
            l.vendas++;
            l.dias.push(Math.max(0, Math.round((diaUTC(compra) - diaUTC(c.primeira_msg_iso.slice(0, 10))) / 864e5)));
        }
        porCanal.set(canal, l);
    });
    const totalLeads = base.length, totalVendas = [...porCanal.values()].reduce((s, l) => s + l.vendas, 0);
    const media = totalLeads ? totalVendas / totalLeads : 0;
    const mediana = v => { if (!v.length) return null; const s = [...v].sort((a, b) => a - b), k = s.length >> 1; return s.length % 2 ? s[k] : Math.round((s[k - 1] + s[k]) / 2); };
    const linhas = [...porCanal.values()].map(l => {
        const [minimo, maximo] = faixaWilson(l.vendas, l.leads);
        return {
            canal: l.canal, leads: l.leads, vendas: l.vendas, taxa: l.vendas / l.leads, minimo, maximo,
            selo: minimo > media ? 'rende mais' : maximo < media ? 'rende menos' : null,
            diasAteCompra: mediana(l.dias),
            partLeads: totalLeads ? l.leads / totalLeads : 0, partVendas: totalVendas ? l.vendas / totalVendas : 0,
        };
    }).sort((a, b) => (b.vendas - a.vendas) || (b.leads - a.leads));
    return { linhas, total: { leads: totalLeads, vendas: totalVendas, taxa: media }, limite };
}

// Parte 2: por moto no site, cliques no WhatsApp por visita (30 dias), comparados com a média do site.
// v = { visitas30d, whatsapp30d }; media = { visitas, clique }. "impulsionar": vista menos que a média e clica 2x
// mais (levar mais gente ao anúncio rende); "rever anúncio": vista 1,5x mais e clica metade (preço, fotos ou texto).
const VISITAS_MINIMAS_ANUNCIO = 20;
function sugestaoAnuncioMoto(v, media) {
    if (!v || !media || !(media.visitas > 0) || !(media.clique > 0) || !(v.visitas30d >= VISITAS_MINIMAS_ANUNCIO)) return null;
    const clique = (v.whatsapp30d || 0) / v.visitas30d;
    if (v.visitas30d < media.visitas && clique >= 2 * media.clique) return 'impulsionar';
    if (v.visitas30d >= 1.5 * media.visitas && clique <= 0.5 * media.clique) return 'rever anúncio';
    return null;
}

// Estoque em dinheiro (2026-10-21), parte 1: procura perdida por falta de moto. perdidos: os leads com o motivo
// "sem estoque". ref: { precoModelo(k), naLoja(k), oferecendo(k), giro(k) } vêm do painel. O valor de cada lead é o
// preço de referência do modelo (mediana do que passou pela loja) ou, sem ele, o que o cliente disse que pode pagar.
// É o valor das motos pedidas, não faturamento perdido: nem todo interessado compraria.
// As mesmas faixas da tabela "Procura × oferta × giro" (motos.js usa esta lista)
const FAIXAS_PRECO = [[0, 20000, 'até R$ 20 mil'], [20000, 35000, 'R$ 20–35 mil'], [35000, 50000, 'R$ 35–50 mil'],
    [50000, 80000, 'R$ 50–80 mil'], [80000, Infinity, 'acima de R$ 80 mil']];
function faixaDePreco(v) {
    if (!(v > 0)) return 'sem preço';
    return FAIXAS_PRECO.find(([ini, fim]) => v >= ini && v < fim)[2];
}
function procuraPerdida(perdidos, ref) {
    const porModelo = new Map();
    (perdidos || []).forEach(c => {
        if (!c._mk) return;
        const m = porModelo.get(c._mk) || { key: c._mk, perdidos: 0, valor: 0, orcamentos: [] };
        m.perdidos++;
        const orc = c.criterios && c.criterios.orcamento_max;
        if (orc > 0) m.orcamentos.push(orc);
        porModelo.set(c._mk, m);
    });
    const mediana = v => { const s = [...v].sort((a, b) => a - b), k = s.length >> 1; return s.length % 2 ? s[k] : (s[k - 1] + s[k]) / 2; };
    const modelos = [...porModelo.values()].map(m => {
        const preco = ref.precoModelo(m.key) || (m.orcamentos.length ? mediana(m.orcamentos) : null);
        const naLoja = ref.naLoja(m.key) || 0, oferecendo = ref.oferecendo(m.key) || 0;
        const acao = naLoja ? 'já tem: chamar de volta' : oferecendo ? 'captar com cliente' : m.perdidos >= 2 ? 'comprar' : 'observar';
        return { key: m.key, perdidos: m.perdidos, preco, valor: preco ? preco * m.perdidos : 0, faixa: faixaDePreco(preco),
            naLoja, oferecendo, giro: ref.giro(m.key), acao };
    }).sort((a, b) => (b.perdidos - a.perdidos) || (b.valor - a.valor));
    const faixas = new Map();
    modelos.forEach(m => {
        const f = faixas.get(m.faixa) || { faixa: m.faixa, perdidos: 0, valor: 0, modelos: 0 };
        f.perdidos += m.perdidos; f.valor += m.valor; f.modelos++;
        faixas.set(m.faixa, f);
    });
    const ordem = [...FAIXAS_PRECO.map(f => f[2]), 'sem preço'];
    return {
        modelos,
        faixas: [...faixas.values()].sort((a, b) => ordem.indexOf(a.faixa) - ordem.indexOf(b.faixa)),
        total: { perdidos: modelos.reduce((s, m) => s + m.perdidos, 0), valor: modelos.reduce((s, m) => s + m.valor, 0),
            semPreco: modelos.filter(m => !m.preco).reduce((s, m) => s + m.perdidos, 0) },
    };
}

// Parte 2: efeito da redução de preço. Para a última baixa de cada moto, com 14 dias já passados, compara os
// interessados novos no modelo 14 dias antes e 14 dias depois (interessadosEntre(it, ini, fim): fim exclusivo) e diz
// se ela vendeu em até 30 dias. Mostra o que aconteceu depois da baixa; não prova que foi por causa dela.
function efeitoReducoes(itens, interessadosEntre, hoje, janela = 14, vendaDias = 30) {
    const linhas = [];
    (itens || []).forEach(it => {
        const p = Array.isArray(it.precos) ? it.precos : [];
        let i = p.length - 1;
        while (i > 0 && !(p[i][1] < p[i - 1][1])) i--;
        if (i <= 0) return;
        const [dia, para] = p[i], de = p[i - 1][1];
        if (somarDiasISO(dia, janela) > hoje) return;
        const vendeu = it.motivo === 'venda' && !!it.saiu_em && it.saiu_em >= dia && it.saiu_em <= somarDiasISO(dia, vendaDias);
        linhas.push({ it, nome: it.nome, dia, de, para, valor: de - para, pct: (de - para) / de,
            antes: interessadosEntre(it, somarDiasISO(dia, -janela), dia), depois: interessadosEntre(it, dia, somarDiasISO(dia, janela)), vendeu });
    });
    linhas.sort((a, b) => b.dia.localeCompare(a.dia));
    return {
        linhas,
        resumo: { reducoes: linhas.length, antes: linhas.reduce((s, l) => s + l.antes, 0), depois: linhas.reduce((s, l) => s + l.depois, 0),
            mais: linhas.filter(l => l.depois > l.antes).length, vendidas: linhas.filter(l => l.vendeu).length },
    };
}

if (typeof module !== 'undefined' && module.exports) {
    module.exports = {
        vendedorDoPainelPeloRM,
        vendasRMPorVendedor,
        janelaDaMeta,
        indiceVizinho,
        primeiroNome,
        resumoFunil,
        ultimaMsgNoPeriodo,
        atividadeNoPeriodo,
        expedienteNoPeriodo,
        relatorioDoDia,
        diasComAtividade,
        checklistConversas,
        baldesDoPeriodo,
        intervaloAnterior,
        negocioDeCompra,
        vendaRMConta,
        ligacaoVendaRM,
        statusVendaLocal,
        prioridadeLocal,
        resumoMetaMes,
        vendasPelaData,
        vendasDoMes,
        filtrarVendasRM,
        filtrarDevolucoesRM,
        calcularTarefasFilaDia,
        referenciaDaConversa,
        intervaloDoDia,
        listarVendasAConferir,
        contarVendasAConferir,
        distribuirFilaKanban,
        formatarVariacaoSeta,
        checklistVisivel,
        respostaRapidaUtil,
        resumoAtendimentoTime,
        resumoProdutosEstoque,
    };
}

