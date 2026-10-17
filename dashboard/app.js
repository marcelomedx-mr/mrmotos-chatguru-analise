/* ═══════════════════════════════════════════════
   MR Motos Dashboard — Application Logic
   Tudo é calculado aqui a partir de DASHBOARD_DATA.conversas,
   respeitando os filtros globais (período, vendedor, canal, negócio).
   ═══════════════════════════════════════════════ */

// ── GLOBALS ──────────────────────────────────────
const D = DASHBOARD_DATA;
const PAGE_SIZE = 50;
const OPP_PAGE_SIZE = 30;

// Link de uma conversa no ChatGuru. {id} é trocado pelo Chat_ID.
// Pode ser definido pelo botão "⚙️ Link ChatGuru" (fica salvo no navegador) ou fixado aqui.
const CHATGURU_URL_TEMPLATE_PADRAO = 'https://s20.chatguru.app/chats#{id}';
const CHATGURU_STORAGE_KEY = 'mrmotos.chatguruUrlTemplate';
const FILTROS_STORAGE_KEY = 'mrmotos.filtrosGlobais';
const RETOMADOS_STORAGE_KEY = 'mrmotos.retomados';   // formato antigo, migrado para RETOMADAS
const RETOMADAS_STORAGE_KEY = 'mrmotos.retomadas';
const VENDAS_STORAGE_KEY = 'mrmotos.vendas';
const METAS_STORAGE_KEY = 'mrmotos.metas';
const ABA_STORAGE_KEY = 'mrmotos.abaAtual';

// Horário comercial usado para separar "dentro" e "fora" do horário (dia_semana: 0 = segunda)
const HORARIO_COMERCIAL = { semana: [8, 18], sabado: [8, 12] };

// Dois "hoje" diferentes, de propósito:
//  • REF = data da última mensagem exportada. Vale para a ANÁLISE por período (7/30/90 dias, safras,
//    comparação com o período anterior) e para o aviso de dados velhos: janelas do mesmo tamanho sobre
//    os dados que existem. Sem isso, com a exportação atrasada, "últimos 7 dias" teria só 5 de dados.
//  • O dia de hoje de verdade (hojeISO) vale para tudo que é prazo e recência de um cliente: "últ. há X
//    dias", quantos dias o cliente está parado, retornos combinados. Um sábado exportado não pode
//    continuar sendo "hoje" na segunda-feira.
const REF = new Date(D.meta.data_referencia_iso || Date.now());

// Dias que o cliente está parado, contados até o dia de hoje de verdade
function diasParadoDe(c) {
    return c.ultima_msg_iso ? diasEntre(c.ultima_msg_iso.slice(0, 10), hojeISO()) : null;
}

// Painel aberto de um dia para o outro (vendedor deixa a aba aberta): ao virar o dia, os "há X dias"
// e os filtros por dias parado são recalculados sozinhos, sem precisar recarregar a página
let DIA_DOS_CALCULOS = hojeISO();
function virouODia() {
    if (hojeISO() === DIA_DOS_CALCULOS) return;
    DIA_DOS_CALCULOS = hojeISO();
    D.conversas.forEach(c => { c._diasParado = diasParadoDe(c); });
    aplicarVendas();   // _desfecho depende de _diasParado
    ABAS_DADOS.forEach(t => dirtyTabs.add(t));
    renderHeader();
    renderTab(currentTab);
}

let filteredLeads = [];
let currentPage = 1;
let sortField = 'primeira_msg_iso';
let sortDir = 'desc';
let drill = null;            // filtro vindo de clique em gráfico: { label, fn }
let oppPage = 1;
let currentTab = 'overview';
// Abas que dependem dos dados e dos filtros do topo (o Histórico da IA tem ciclo próprio)
const ABAS_DADOS = ['overview', 'opportunities', 'stock', 'sellers', 'products', 'bottlenecks', 'leads'];
const dirtyTabs = new Set();
const charts = {};

// Registros do time (ver "Registros do time" na seção Oportunidades)
let retomadas = lerLocal(RETOMADAS_STORAGE_KEY, migrarRetomadosLocais);   // chat_id → [registros, do mais antigo ao mais novo]
let vendas = lerLocal(VENDAS_STORAGE_KEY);                               // chat_id → venda confirmada ou negada
let metas = lerLocal(METAS_STORAGE_KEY);                                 // "AAAA-MM" → { loja, vendedores: { nome: n } }
// Vendedores que saíram da loja (só o gerente liga/desliga; compartilhado pelo servidor). Somem dos rankings,
// do placar e dos gráficos por vendedor; as conversas deles continuam nos números da loja (o histórico é real)
const INATIVOS_STORAGE_KEY = 'mrmotos.vendedoresInativos';
const MOSTRAR_INATIVOS_STORAGE_KEY = 'mrmotos.mostrarInativos';
let vendedoresInativos = lerLocal(INATIVOS_STORAGE_KEY);                 // nome → { desde, por, em }
let mostrarInativos = (() => { try { return localStorage.getItem(MOSTRAR_INATIVOS_STORAGE_KEY) === '1'; } catch (e) { return false; } })();
const desligado = v => !!vendedoresInativos[v];
// Entra nas tabelas e gráficos por vendedor? (o desligado só aparece se a pessoa pedir para ver)
const naEquipe = v => !!v && v !== 'Sem vendedor' && (mostrarInativos || !desligado(v));
let modoServidor = false;
let usuarioAtual = '';
let vendedorAtual = '';   // login ligado a um vendedor (servidor.py --vincular): o painel abre na fila dele
let ehGerenteAtual = false;   // mesma regra do servidor (_eh_gerente): um gerente pode estar ligado a um vendedor
// Telas só do gerente: quem não tem vendedor ligado (ou é gerente mesmo ligado a um)
const gerenteNoPainel = () => !vendedorAtual || ehGerenteAtual;
let escopoCarteira = false;   // login que só enxerga as próprias conversas: comparações com a loja toda não fazem sentido
const AJUSTES_STORAGE_KEY = 'mrmotos.ajustesLeads';
let ajustesLeads = lerLocal(AJUSTES_STORAGE_KEY);
let ultimoUso = { meses: {}, nota: 'Consumo disponível com o servidor do painel.' };

// ── CHART DEFAULTS ───────────────────────────────
// Sem o Chart.js (arquivo ausente), o painel segue funcionando: só os gráficos ficam em branco
const TEM_GRAFICOS = typeof Chart !== 'undefined';
if (TEM_GRAFICOS) {
    Chart.defaults.color = '#94a3b8';
    Chart.defaults.font.family = "'Inter', sans-serif";
    Chart.defaults.font.size = 12;
    Chart.defaults.plugins.legend.labels.padding = 16;
    Chart.defaults.plugins.legend.labels.usePointStyle = true;
    Chart.defaults.plugins.legend.labels.pointStyleWidth = 12;
    Chart.defaults.plugins.tooltip.backgroundColor = '#1e293b';
    Chart.defaults.plugins.tooltip.borderColor = '#334155';
    Chart.defaults.plugins.tooltip.borderWidth = 1;
    Chart.defaults.plugins.tooltip.cornerRadius = 8;
    Chart.defaults.plugins.tooltip.padding = 10;
    Chart.defaults.plugins.tooltip.titleFont = { weight: 'bold' };
    Chart.defaults.elements.arc.borderWidth = 2;
    Chart.defaults.elements.arc.borderColor = '#0a0e17';
    // Só a cor: substituir o objeto grid apaga lineWidth, e o Chart.js usa a espessura da grade
    // para posicionar a base das barras (sem ela a base vira NaN e as barras não aparecem)
    Chart.defaults.scale.grid.color = 'rgba(148,163,184,0.08)';
    Chart.defaults.maintainAspectRatio = false;
    // Painel de trabalho: a cada filtro o número aparece na hora, sem a animação de entrada
    Chart.defaults.animation = false;
}

// Cores dos gráficos acompanham o tema claro/escuro (tema.js escolhe antes de a página desenhar)
function aplicarTemaGraficos() {
    if (!TEM_GRAFICOS) return;
    const claro = document.documentElement.dataset.theme === 'light';
    Chart.defaults.color = claro ? '#475569' : '#94a3b8';
    Object.assign(Chart.defaults.plugins.tooltip, {
        backgroundColor: claro ? '#ffffff' : '#1e293b', borderColor: claro ? '#cfd6e4' : '#334155',
        titleColor: claro ? '#0f172a' : '#ffffff', bodyColor: claro ? '#334155' : '#ffffff',
    });
    Chart.defaults.elements.arc.borderColor = claro ? '#ffffff' : '#0a0e17';
    Chart.defaults.scale.grid.color = claro ? 'rgba(15,23,42,0.08)' : 'rgba(148,163,184,0.08)';
}
aplicarTemaGraficos();

const PALETTE = [
    '#6366f1', '#10b981', '#f59e0b', '#ef4444', '#06b6d4',
    '#a855f7', '#ec4899', '#f97316', '#14b8a6', '#8b5cf6',
    '#3b82f6', '#84cc16',
];

const FUNNEL_COLORS = {
    sem_atendimento: '#6b7280',
    primeiro_contato: '#3b82f6',
    sondagem: '#6366f1',
    simulacao: '#a855f7',
    proposta: '#f59e0b',
    negociacao: '#f97316',
    fechamento: '#10b981',
};

const FUNNEL_LABELS = {
    sem_atendimento: 'Sem Atendimento',
    primeiro_contato: 'Primeiro Contato',
    sondagem: 'Sondagem',
    simulacao: 'Simulação',
    proposta: 'Proposta',
    negociacao: 'Negociação',
    fechamento: 'Fechamento',
};

const FUNNEL_ORDER = ['sem_atendimento', 'primeiro_contato', 'sondagem', 'simulacao', 'proposta', 'negociacao', 'fechamento'];
const STAGE_IDX = Object.fromEntries(FUNNEL_ORDER.map((s, i) => [s, i]));

const PRIORITY_LABELS = { alta: 'Alta', media: 'Média', baixa: 'Baixa', nenhuma: 'Nenhuma' };
const PRIORITY_WEIGHT = { alta: 0, media: 1, baixa: 2, nenhuma: 3 };

const TIPO_NEGOCIO_LABELS = {
    compra: 'Quer comprar',
    venda_para_loja: 'Quer vender para a loja',
    consignacao: 'Consignação',
    troca: 'Troca',
    outro: 'Outro',
};

const BOTTLENECK_LABELS = {
    SEM_RESPOSTA_LEAD: 'Lead Parou de Responder',
    SEM_ESTOQUE: 'Sem Estoque',
    VEND_NAO_SEGUIU: 'Vendedor Não Seguiu',
    FRETE_DISTANCIA: 'Frete/Distância',
    NAO_IDENTIFICADO: 'Não Identificado',
    FIN_REPROVADO: 'Financ. Reprovado',
    VENDA_FECHADA: 'Venda Fechada',
    SEM_RESPOSTA_VEND: 'Sem Resposta Vendedor',
    APENAS_CONSULTA: 'Apenas Consulta',
    SEM_ENTRADA: 'Sem Entrada',
    COND_PAGTO: 'Condições Pagto',
    PRECO_ALTO: 'Preço Alto',
    CONSORCIO: 'Consórcio',
    SEM_INTERESSE: 'Sem Interesse',
    AVALIACAO_TROCA: 'Avaliação da Troca',
    COMPROU_OUTRO_LUGAR: 'Comprou em Outro Lugar',
};

// Agrupamento dos motivos para o gráfico "demanda × resultado"
const DESFECHOS = [
    { key: 'vendido', label: 'Vendido', color: '#10b981' },
    { key: 'aberto', label: 'Em aberto (prioridade alta/média)', color: '#6366f1' },
    { key: 'estoque', label: 'Perdido: sem estoque', color: '#ef4444' },
    { key: 'dinheiro', label: 'Perdido: preço/crédito/pagamento', color: '#f59e0b' },
    { key: 'silencio', label: 'Parou (cliente ou vendedor sumiu)', color: '#64748b' },
    { key: 'outros', label: 'Outros motivos', color: '#a855f7' },
];
const MOTIVOS_DINHEIRO = new Set(['PRECO_ALTO', 'FIN_REPROVADO', 'SEM_ENTRADA', 'COND_PAGTO', 'CONSORCIO', 'AVALIACAO_TROCA']);
const MOTIVOS_SILENCIO = new Set(['SEM_RESPOSTA_LEAD', 'VEND_NAO_SEGUIU', 'SEM_RESPOSTA_VEND']);

const DIAS_SEMANA = ['Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb', 'Dom'];

// Classificação v3 da IA (conversas ainda em v2 não têm estes campos: tudo abaixo trata a falta)
const OBJECAO_LABELS = {
    PRECO: 'Preço', ENTRADA: 'Entrada', PARCELA: 'Parcela', CREDITO: 'Crédito', TROCA: 'Avaliação da troca',
    FRETE: 'Frete / distância', CONFIANCA: 'Confiança / procedência', PRAZO_DECISAO: 'Vai pensar / consultar alguém', OUTRA: 'Outra',
};
const ROTEIRO = [
    ['se_apresentou', 'Se apresentou'], ['qualificou_pagamento', 'Descobriu o pagamento'], ['apresentou_a_moto', 'Mostrou a moto'],
    ['ofereceu_simulacao', 'Ofereceu simulação'], ['ofereceu_alternativa', 'Ofereceu alternativa'], ['convidou_visita', 'Convidou p/ visita'],
    ['pediu_fechamento', 'Pediu o fechamento'], ['fez_follow_up', 'Fez follow-up'],
];
const NEGOCIO_CURTO = { venda_para_loja: 'Vender', consignacao: 'Consignar', troca: 'Troca', compra: 'Comprar', outro: 'Outro' };


// ═══════════════════════════════════════════════
// PREPARO DOS DADOS
// ═══════════════════════════════════════════════

// "MT-07", "MT 07" e "mt07" viram a mesma chave
function modeloKey(m) {
    if (!m || m === 'N/I') return '';
    return m.toUpperCase().replace(/[^A-Z0-9]/g, '');
}

const MODELOS = {};  // chave → { nome, marca } mais frequentes
// Do RevendaMais (pela central de estoque): motos que já estão na loja sem anúncio e as vendas lançadas.
// Ficam aqui em cima porque aplicarVendas(), chamada logo abaixo, já as consulta (vazias até carregarEstoque()).
const SEM_ANUNCIO = [];
const VENDAS_RM = [];
const DEVOLUCOES_RM = [];   // devoluções lançadas no RevendaMais (só modelo, ano e dia), para o gráfico semanal

// Nomes do RevendaMais ("YAMAHA MT09 TRACER", "XTZ 250 LANDER") não seguem a escrita do site nem a do cliente
// ("Lander 250"): a comparação é por pedaços, sem depender da ordem. "MT-09" e "MT09" viram {MT, 9}.
const PEDACOS_IGNORADOS = new Set(['DE', 'DA', 'DO', 'E', 'COM', 'ABS', 'CBS', 'CC', 'FLEX']);
const PEDACOS_DE_MARCA = new Set(['HARLEY', 'DAVIDSON', 'ROYAL', 'ENFIELD', 'HONDA', 'YAMAHA', 'BMW', 'TRIUMPH', 'KAWASAKI', 'SUZUKI',
    'DUCATI', 'KTM', 'SHINERAY', 'ZONTES', 'BAJAJ', 'CFMOTO', 'DAFRA', 'HAOJUE']);
function pedacosModelo(texto) {
    const partes = (texto || '').toUpperCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').match(/[A-Z]+|\d+/g) || [];
    return new Set(partes.map(p => /^\d+$/.test(p) ? String(Number(p)) : p).filter(p => !PEDACOS_IGNORADOS.has(p)));
}

// O modelo que o cliente pediu cabe inteiro no nome do veículo do RevendaMais? (e a marca não contradiz)
function casaVeiculoRM(c, v) {
    if (!c._mk || c._mk.length < 3 || !/[A-Z]/.test(c._mk)) return false;
    if (v.marca && c.marca && c.marca !== 'N/I' && modeloKey(c.marca) !== v.marca) return false;
    const pedido = c._pedacos || (c._pedacos = pedacosModelo(c.modelo));
    return pedido.size > 0 && [...pedido].every(p => v._pedacos.has(p));
}

(function prepararConversas() {
    const nomes = {};
    D.conversas.forEach(c => {
        c._mk = modeloKey(c.modelo);
        c._dia = (c.primeira_msg_iso || '').slice(0, 10);
        c._semana = inicioSemana(c._dia);
        // Por dia do calendário (não 24h corridas) e até o dia de hoje de verdade, não até a data da
        // última exportação: com a exportação parada no fim de semana, na segunda o cliente que
        // escreveu no sábado está parado há 2 dias, não "0"
        c._diasParado = diasParadoDe(c);
        c._proposta = STAGE_IDX[c.funil] >= STAGE_IDX.proposta;
        c._fora = foraDoHorario(c);
        // Só conversas com resposta humana: mensagem automática sai com o nome do vendedor e a IA dá nota 0
        c._respondeu = c.tempo_1a_resposta != null;
        c._nota = c._respondeu ? (c.score_cordialidade + c.score_proatividade + c.score_clareza) / 3 : null;
        if (c._mk) {
            nomes[c._mk] = nomes[c._mk] || { nome: {}, marca: {} };
            nomes[c._mk].nome[c.modelo] = (nomes[c._mk].nome[c.modelo] || 0) + 1;
            if (c.marca && c.marca !== 'N/I') nomes[c._mk].marca[c.marca] = (nomes[c._mk].marca[c.marca] || 0) + 1;
        }
    });
    const maisFrequente = obj => Object.entries(obj).sort((a, b) => b[1] - a[1])[0]?.[0] || '';
    Object.entries(nomes).forEach(([k, v]) => { MODELOS[k] = { nome: maisFrequente(v.nome), marca: maisFrequente(v.marca) }; });
    aplicarVendas();
})();

// Venda: confirmada pelo time, ou indicada pela IA (fechamento de compra/troca) e ainda não conferida
function statusVenda(c) {
    return statusVendaLocal(c, vendas[c.id], () => fechamentoConferido(c));   // 'confirmada' | 'negada' | 'sugerida' | ''
}

// Venda confirmada de uma conversa: a registrada pelo time ou, sem registro, a que o RevendaMais lançou para o
// mesmo telefone. Nessa, o vendedor que conta é o da conversa (o nome no RevendaMais é outro cadastro).
function vendaConfirmada(c) {
    const v = vendas[c.id];
    if (v) return v.status === 'confirmada' ? v : null;
    const rm = c.compra_rm;
    return rm && !rm.pos_venda ? { status: 'confirmada', moto: [rm.veiculo, rm.ano].filter(Boolean).join(' '), data: rm.data,
        vendedor: null, vendedorRM: rm.vendedor, origem: 'revendamais' } : null;
}

function fechamentoConferido(c) {
    return c.validade_ia?.estado !== 'desatualizada' || (!!ajustesLeads[c.id]?.campos.funil && !c._ajusteDesatualizado);
}

// _venda conserva a hipótese de fechamento para a fila; indicadores usam confirmação do time.
// Chamada de novo sempre que alguém confirma ou nega uma venda.
function aplicarVendas() {
    D.conversas.forEach(c => {
        if (!c._baseLocal) {
            c._baseLocal = Object.fromEntries(['funil', 'gargalo_cod', 'gargalo_desc', 'modelo', 'marca', 'vendedor_principal', 'prioridade'].map(k => [k, c[k]]));
            c.prioridade_ia = c.prioridade;
        }
        Object.assign(c, c._baseLocal);
        const campos = ajustesLeads[c.id]?.campos || {};
        const ajuste = ajustesLeads[c.id];
        c._ajusteDesatualizado = !!ajuste && ((ajuste.total_msgs != null && ajuste.total_msgs !== c.total_msgs)
            || (ajuste.ultima_msg_iso && ajuste.ultima_msg_iso !== c.ultima_msg_iso));
        c._corrigido = Object.keys(campos).length > 0;
        for (const [k, v] of Object.entries(campos)) {
            if (k === 'responsavel') c.vendedor_principal = v;
            else if (k !== 'prioridade' && !c._ajusteDesatualizado) c[k] = v;
        }
        if (campos.gargalo_cod && !c._ajusteDesatualizado) c.gargalo_desc = BOTTLENECK_LABELS[c.gargalo_cod] || c.gargalo_cod;
        c._prioridadeManual = c._ajusteDesatualizado ? null : campos.prioridade;
        c._mk = modeloKey(c.modelo);
        c._pedacos = null;   // o modelo pode ter sido corrigido pelo time
        c._proposta = STAGE_IDX[c.funil] >= STAGE_IDX.proposta;
        if (c._estoque) c._estoque = ESTOQUE.filter(it => c._mk.length >= 3 && /[A-Z]/.test(c._mk)
            && modeloKey(it.nome).includes(c._mk) && (c.marca === 'N/I' || !c.marca || modeloKey(c.marca) === modeloKey(it.marca)));
        c._semAnuncio = SEM_ANUNCIO.filter(v => casaVeiculoRM(c, v));
        c._vendaStatus = statusVenda(c);
        c._venda = c._vendaStatus === 'confirmada' || c._vendaStatus === 'sugerida';
        c._fechado = c._vendaStatus === 'confirmada' || (c.funil === 'fechamento' && fechamentoConferido(c) && c._vendaStatus !== 'negada');
        c._desfecho = desfecho(c);
        const prio = prioridadeLocal(c, (retomadas[c.id] || []).at(-1), hojeISO());
        c.prioridade = prio.valor;
        c._motivoPrioridade = prio.motivo;
        c._desfecho = desfecho(c);
    });
    cruzarVendasRM();
    cruzarDevolucoesRM();
}

// Vendas lançadas no RevendaMais × conversas. O alerta não diz quem comprou (nem deve): o cruzamento só aponta
// quem PODE ter sido, para alguém conferir. Cada venda fica confirmada (há venda confirmada no painel do mesmo
// modelo, perto da data), a conferir (até 3 conversas que chegaram a proposta e estavam vivas perto da venda) ou
// sem conversa identificada. Os indicadores de venda continuam contando só o que o time confirmou.
const VENDA_RM_DIAS_ANTES = 21, VENDA_RM_DIAS_DEPOIS = 7, VENDA_RM_FOLGA_DATA = 10;
function cruzarVendasRM() {
    D.conversas.forEach(c => { c._vendaRM = null; });
    const usadas = new Set();   // uma venda confirmada no painel responde por uma venda do RevendaMais só
    VENDAS_RM.forEach(v => {
        v._confirmada = null;
        v._candidatos = [];
        const candidatos = [];
        D.conversas.forEach(c => {
            if (usadas.has(c.id) || c.tipo_negocio === 'venda_para_loja' || c.tipo_negocio === 'consignacao') return;
            const venda = vendaConfirmada(c);
            if (venda) {
                const motoVendida = pedacosModelo(venda.moto);
                const mesmaMoto = casaVeiculoRM(c, v) || (v._modelo.size > 0 && [...v._modelo].every(p => motoVendida.has(p)));
                if (!v._confirmada && mesmaMoto && venda.data && Math.abs(diasEntre(venda.data, v.data)) <= VENDA_RM_FOLGA_DATA) v._confirmada = c;
                return;
            }
            if (vendas[c.id] || !c._proposta || !casaVeiculoRM(c, v)) return;
            const ultima = (c.ultima_msg_iso || '').slice(0, 10);
            if (!ultima) return;
            const antes = diasEntre(ultima, v.data);   // > 0: a última mensagem foi antes da venda
            if (antes > VENDA_RM_DIAS_ANTES || antes < -VENDA_RM_DIAS_DEPOIS) return;
            candidatos.push({ c, pontos: STAGE_IDX[c.funil] * 100 - Math.abs(antes) });
        });
        if (v._confirmada) { usadas.add(v._confirmada.id); return; }
        v._candidatos = candidatos.sort((a, b) => b.pontos - a.pontos).slice(0, 3).map(x => x.c);
        v._candidatos.forEach(c => { if (!c._vendaRM) c._vendaRM = v; });
    });
}

// Devoluções lançadas no RevendaMais × conversas: aponta leads que negociavam ou procuravam o modelo
// nos 45 dias anteriores à devolução (oportunidades perdidas ou leads para avisar quando entrar outra unidade).
function cruzarDevolucoesRM() {
    DEVOLUCOES_RM.forEach(dev => {
        dev._candidatos = [];
        const candidatos = [];
        D.conversas.forEach(c => {
            if (c.tipo_negocio === 'venda_para_loja' || c.tipo_negocio === 'consignacao') return;
            if (!casaVeiculoRM(c, dev)) return;
            const ultima = (c.ultima_msg_iso || c.primeira_msg_iso || '').slice(0, 10);
            if (!ultima) return;
            const diff = diasEntre(ultima, dev.data);
            if (diff >= -7 && diff <= 45) candidatos.push({ c, diff });
        });
        dev._candidatos = candidatos.sort((a, b) => Math.abs(a.diff) - Math.abs(b.diff)).map(x => x.c);
    });
}

// Venda para alguém conferir: a IA leu fechamento na conversa, ou o RevendaMais lançou a venda de uma moto que o
// cliente negociava perto da data
const vendaAConferir = c => c._vendaStatus === 'sugerida' || (!c._vendaStatus && !!c._vendaRM);

// ═══════════════════════════════════════════════
// ESTOQUE DO SITE × LEADS
// ═══════════════════════════════════════════════

// Uma moto do estoque "casa" com um lead quando o modelo que o lead pediu aparece no nome dela
// (ex.: lead "MT-07" × estoque "YAMAHA MT-07 ABS 2023/2023"), ou o contrário para nomes curtos
// do site (estoque "CB600F" × lead "CB 600F Hornet"). Marca precisa bater quando conhecida.
// As três listas são sempre os mesmos arrays, repostos no lugar por carregarEstoque(): o estoque pode
// chegar de novo do servidor (/api/estoque) com o painel aberto, sem recarregar a página.
const ESTOQUE = [];
// Motos que saíram (histórico do site + vendas e devoluções do Dossiê): base do giro e do "o que vende rápido"
const SAIDAS = [];
// Giro: devolução não conta (a moto saiu sem ser vendida), nem anúncio-fantasma do começo do histórico
const GIRO = [];
const MOTIVO_SAIDA = { venda: '✅ Vendida', devolucao: '↩️ Devolvida' };
const MARCAS_SITE = ['HARLEYDAVIDSON', 'ROYALENFIELD', 'HONDA', 'YAMAHA', 'BMW', 'TRIUMPH', 'KAWASAKI', 'SUZUKI', 'DUCATI', 'KTM', 'SHINERAY', 'ZONTES', 'BAJAJ', 'CFMOTO', 'DAFRA', 'HAOJUE'];
// Dia da leitura do estoque: referência para "há quantos dias está no site"
let DIA_ESTOQUE = '';
const DIAS_PARADA = 45;   // no site há 45+ dias e no máximo 1 lead nos últimos 30: moto parada
const DIAS_CHEGOU = 7;    // chegou ao site nos últimos 7 dias: avisar quem procurava

function carregarEstoque() {
    const est = D.estoque || {};
    ESTOQUE.length = 0;
    ESTOQUE.push(...(est.itens || []));
    SAIDAS.length = 0;
    SAIDAS.push(...(est.saidas || []));
    GIRO.length = 0;
    GIRO.push(...SAIDAS.filter(it => it.motivo !== 'devolucao' && !it.artefato));
    const marcaRM = nome => { const n = (nome || '').toUpperCase().replace(/[^A-Z0-9]/g, ''); return MARCAS_SITE.find(m => n.startsWith(m)) || ''; };
    const veiculoRM = x => {
        const pedacos = pedacosModelo(x.veiculo);
        return { ...x, nome: [x.veiculo, x.ano].filter(Boolean).join(' '), marca: marcaRM(x.veiculo), _pedacos: pedacos,
            _modelo: new Set([...pedacos].filter(p => !PEDACOS_DE_MARCA.has(p))) };
    };
    SEM_ANUNCIO.length = 0;
    SEM_ANUNCIO.push(...(est.faltam_no_site || []).map(veiculoRM));
    VENDAS_RM.length = 0;
    VENDAS_RM.push(...(est.vendas_rm || []).map(veiculoRM));
    DEVOLUCOES_RM.length = 0;
    DEVOLUCOES_RM.push(...(est.devolucoes_rm || []).map(veiculoRM));
    DIA_ESTOQUE = (est.lido_em || D.meta.data_referencia_iso || '').slice(0, 10) || isoLocal(new Date());
}
carregarEstoque();

function cruzarEstoque() {
    const norm = t => (t || '').toUpperCase().normalize('NFD').replace(/[^A-Z0-9]/g, '');
    const catPorChave = {};
    D.conversas.forEach(c => {
        if (!c._mk || !c.categoria || c.categoria === 'Não identificada' || c.categoria === 'N/I') return;
        (catPorChave[c._mk] = catPorChave[c._mk] || {})[c.categoria] = (catPorChave[c._mk][c.categoria] || 0) + 1;
    });
    // chaves com letra e 3+ caracteres: "125" ou "160" sozinhos casariam com qualquer moto
    const chaves = Object.keys(MODELOS).filter(k => k.length >= 3 && /[A-Z]/.test(k));
    const ligar = it => {
        let mod = norm(it.nome.replace(/\b(19|20)\d{2}\s*\/\s*(19|20)\d{2}\b/g, ''));
        const marca = MARCAS_SITE.find(m => mod.startsWith(m));
        if (marca) mod = mod.slice(marca.length);
        const marcaIt = norm(it.marca);
        it._chaves = chaves.filter(k => {
            const casa = mod.includes(k) || (mod.length >= 4 && k.includes(mod));
            const mk = MODELOS[k].marca;
            return casa && (!mk || norm(mk) === marcaIt);
        });
        const cats = {};
        it._chaves.forEach(k => Object.entries(catPorChave[k] || {}).forEach(([cat, n]) => { cats[cat] = (cats[cat] || 0) + n; }));
        it._categoria = Object.entries(cats).sort((a, b) => b[1] - a[1])[0]?.[0] || null;
    };
    const porChave = {};
    ESTOQUE.forEach(it => {
        ligar(it);
        it._chaves.forEach(k => (porChave[k] = porChave[k] || []).push(it));
    });
    SAIDAS.forEach(ligar);
    D.conversas.forEach(c => { c._estoque = (c._mk && porChave[c._mk]) || []; });
    // Procura recente de cada moto: leads com mensagem nos últimos 30 dias (mede se ela está parada)
    D.conversas.forEach(c => {
        if (c._diasParado != null && c._diasParado <= 30) c._estoque.forEach(it => { it._procura30 = (it._procura30 || 0) + 1; });
    });
}
cruzarEstoque();

aplicarVendas(); // considera também as chegadas ao estoque no cálculo diário

// Estoque novo vindo do servidor: repõe as listas, recruza com os leads e redesenha a aba aberta (a Explorar
// Leads só ao voltar para ela, para não perder a página de quem está navegando, como nos registros do time)
function aplicarEstoque(est) {
    D.estoque = est;
    carregarEstoque();
    cruzarEstoque();
    aplicarVendas();
    ABAS_DADOS.forEach(t => dirtyTabs.add(t));
    renderHeader();
    if (currentTab !== 'leads') renderTab(currentTab);
}

// Com o servidor, o estoque vem ao vivo da central (sistema de Dossiê: site + RevendaMais). O que veio no
// data.js fica de reserva: servidor antigo (ainda sem a rota), fora do ar ou painel aberto como arquivo.
let estoqueAoVivo = false;      // /api/estoque já respondeu nesta sessão
let estoqueFalhou = false;      // respondia e parou: a tela mantém a última leitura e oferece tentar de novo
let assinaturaEstoque = '';
let ultimaBuscaEstoque = 0;
let intervaloEstoque = null;

async function buscarEstoque(forcar = false) {
    if (!location.protocol.startsWith('http') || (!forcar && Date.now() - ultimaBuscaEstoque < 30000)) return;
    ultimaBuscaEstoque = Date.now();
    if (!intervaloEstoque) intervaloEstoque = setInterval(() => { if (!document.hidden) buscarEstoque(); }, 5 * 60000);
    const antes = `${estoqueAoVivo}|${estoqueFalhou}`;
    try {
        const r = await fetch('/api/estoque', { signal: AbortSignal.timeout(10000) });
        if (r.status === 401) { definirConexao('expirada'); return; }
        if (!r.ok) throw new Error(r.status);
        const est = await r.json();
        estoqueAoVivo = true;
        estoqueFalhou = false;
        // os carimbos de hora mudam a cada leitura: ficam fora da comparação para não redesenhar à toa
        const assinatura = JSON.stringify({ ...est, gerado_em: 0, saidas_conferidas_em: 0 });
        if (assinatura !== assinaturaEstoque && ((est.itens || []).length || !ESTOQUE.length)) {
            assinaturaEstoque = assinatura;
            aplicarEstoque(est);
            return;
        }
    } catch (e) { estoqueFalhou = estoqueAoVivo; }
    if (antes !== `${estoqueAoVivo}|${estoqueFalhou}`) {   // mudou só a situação da leitura (ao vivo, falhou): botões e aviso mudam
        ABAS_DADOS.forEach(t => dirtyTabs.add(t));
        if (currentTab !== 'leads') renderTab(currentTab);
    }
}

// Dias no site: da 1ª leitura em que apareceu até hoje (ou até sair). desde_inicio = já estava quando o
// histórico começou, então a idade real é maior ("≥")
function diasNoSite(it) {
    return it.desde ? diasEntre(it.desde, it.saiu_em || DIA_ESTOQUE) : null;
}

function idadeTexto(it) {
    const d = diasNoSite(it);
    return d == null ? '—' : `${it.desde_inicio ? '≥ ' : ''}${d} ${d === 1 ? 'dia' : 'dias'}`;
}

function precoInicial(it) {
    return it.precos && it.precos.length ? it.precos[0][1] : it.preco;
}

function precoFinal(it) {
    return it.precos && it.precos.length ? it.precos[it.precos.length - 1][1] : it.preco;
}

function reducaoPreco(it) {
    const p0 = precoInicial(it), p = precoFinal(it);
    return p0 && p && p < p0 ? p0 - p : 0;
}

// Tempo na loja: da entrada no estoque (RevendaMais), quando o Dossiê ligou a moto ao alerta, até hoje ou até
// sair. Sem a entrada, vale o tempo de anúncio. É a base do giro: o anúncio pode ir ao ar dias depois da chegada.
function diasNaLoja(it) {
    return it.entrada_rm ? Math.max(0, diasEntre(it.entrada_rm, it.saiu_em || DIA_ESTOQUE)) : diasNoSite(it);
}

function tempoNaLojaTexto(it) {
    if (!it.entrada_rm) return idadeTexto(it);
    const d = diasNaLoja(it);
    return `${d} ${d === 1 ? 'dia' : 'dias'}`;
}

// Dias entre a entrada no estoque e o anúncio ir ao ar (só quando as duas datas são reais)
function diasAtePublicar(it) {
    if (!it.entrada_rm || !it.desde || it.desde_inicio) return null;
    const d = diasEntre(it.entrada_rm, it.desde);
    return d >= 0 ? d : null;
}

const chegouAgora = it => !!it.desde && !it.desde_inicio && diasNoSite(it) <= DIAS_CHEGOU;
const motoParada = it => (diasNoSite(it) ?? 0) >= DIAS_PARADA && (it._procura30 || 0) <= 1;

// Cliente que pediu uma moto que acabou de chegar: ainda sem compra, sem desistência declarada e com
// conversa nos últimos 120 dias (quem quer vender a moto dele para a loja não entra)
const podeAvisarChegada = c => !c._fechado && !c._venda && c.tipo_negocio !== 'venda_para_loja' && c.tipo_negocio !== 'consignacao'
    && c.gargalo_cod !== 'COMPROU_OUTRO_LUGAR' && c.gargalo_cod !== 'SEM_INTERESSE'
    && c._diasParado != null && c._diasParado <= 120;
const querChegou = c => podeAvisarChegada(c) && c._estoque.some(chegouAgora);
// A moto já está na loja (entrada no RevendaMais) e só falta o anúncio: dá para avisar antes de ir para o site.
// Só quando nenhuma unidade do modelo está anunciada; com unidade no site, o cliente já tem o que ver
const esperaSemAnuncio = c => podeAvisarChegada(c) && !c._estoque.length && c._semAnuncio.length > 0;

function primeiroNome(c) {
    return (c.nome || '').trim().split(/\s+/)[0] || '';
}

// Mensagem para copiar e colar no ChatGuru: a que a IA escreveu para a conversa; se a moto que o cliente
// pediu chegou (ou voltou) ao estoque, junta a moto, o preço e o link do site. Com dossiê aprovado, apresenta o
// PDF (km, preço e anúncio da versão aprovada); moto que já está na loja sem anúncio também vira aviso.
function mensagemSugerida(c) {
    const it = c._estoque.find(chegouAgora) || (perdeuPorFaltaTemAgora(c) ? c._estoque[0] : null);
    const nome = primeiroNome(c);
    const oi = `Oi${nome ? ' ' + nome : ''}! `;
    if (it) {
        const verbo = chegouAgora(it) ? 'Chegou' : 'Temos';
        if (dossieAprovado(it) && it.dossie.mensagem) {
            const corpo = it.dossie.mensagem.split('\n').slice(1).join('\n');   // sem a saudação do Dossiê
            return `${c.mensagem ? c.mensagem + '\n\n' : oi}${verbo} a ${it.nome}: segue o dossiê em PDF.\n${corpo}`;
        }
        const linha = `${it.nome}${it.preco_texto ? ' por ' + it.preco_texto : ''}: ${it.url}`;
        return c.mensagem ? `${c.mensagem}\n\n${verbo} a ${linha}`
            : `${oi}${verbo} a ${linha}. Quer que eu te mande fotos e uma simulação?`;
    }
    if (esperaSemAnuncio(c)) {
        const s = c._semAnuncio[0];
        const chegou = `Chegou uma ${s.nome}${s.cor ? ', ' + s.cor.toLowerCase() : ''} aqui na loja. Ainda nem foi para o site: quer que eu te mande fotos e os detalhes?`;
        return c.mensagem ? `${c.mensagem}\n\n${chegou}` : oi + chegou;
    }
    return c.mensagem || '';
}

const reais = v => v == null ? '—' : 'R$ ' + fmt(Math.round(v));

// Ficha: o que a IA v3 extraiu da conversa (o que o cliente pode pagar, a moto dele, objeção, financeira)
function detalhesV3(c) {
    const itens = [];
    const cr = c.criterios || {};
    const pagar = [cr.orcamento_max && `até ${reais(cr.orcamento_max)}`, cr.entrada && `entrada ${reais(cr.entrada)}`,
        cr.parcela_max && `parcela até ${reais(cr.parcela_max)}`, cr.ano_minimo && `ano ${cr.ano_minimo} ou mais novo`].filter(Boolean);
    if (pagar.length) itens.push(['Pode pagar', pagar.join(' • ')]);
    const m = c.moto_cliente;
    if (m) itens.push([c.tipo_negocio === 'troca' ? 'Moto na troca' : 'Moto do cliente', [[m.marca, m.modelo, m.ano].filter(Boolean).join(' '),
        m.km && `${fmt(m.km)} km`, m.valor_pedido && `pede ${reais(m.valor_pedido)}`, m.valor_oferecido_loja && `loja ofereceu ${reais(m.valor_oferecido_loja)}`]
        .filter(Boolean).join(' • ')]);
    if (c.objecao) itens.push(['Objeção', `${OBJECAO_LABELS[c.objecao] || c.objecao} — ${c.objecao_ok ? 'contornada ✅' : 'não contornada'}`
        + (c.resposta_objecao ? ` • resposta: “${c.resposta_objecao}”` : '')]);
    if (c.financeira) itens.push(['Financeira', c.financeira]);
    return itens.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join('');
}

// Sem a moto pedida no estoque: até 3 da mesma categoria, preferindo a mesma marca e ano próximo do desejado
function alternativasEstoque(c) {
    if (c._estoque.length || !c.categoria || c.categoria === 'Não identificada') return [];
    const ano = parseInt(String(c.ano).match(/(19|20)\d{2}/)?.[0]) || null;
    const orc = c.criterios && c.criterios.orcamento_max;   // o que o cliente disse que pode pagar (IA v3)
    return ESTOQUE.filter(it => it._categoria === c.categoria && !(orc && it.preco && it.preco > orc * 1.1))
        .map(it => ({ it, custo: (it.marca && c.marca && it.marca.toUpperCase() === c.marca.toUpperCase() ? 0 : 5) + (ano && it.ano_modelo ? Math.abs(it.ano_modelo - ano) : 3) }))
        .sort((a, b) => a.custo - b.custo).slice(0, 3).map(x => x.it);
}

const finReprovado = c => c.gargalo_cod === 'FIN_REPROVADO' && !c._fechado;
const perdeuPorFaltaTemAgora = c => c.gargalo_cod === 'SEM_ESTOQUE' && c._estoque.length > 0 && !c._venda;

function tagEstoque(c) {
    if (!c._estoque.length) {
        if (!c._semAnuncio.length) return '';
        const nomes = c._semAnuncio.slice(0, 3).map(s => s.nome).join('\n');
        return `<span class="estoque-tag" title="${esc('Já está na loja, ainda sem anúncio no site:\n' + nomes)}">📦 na loja, sem anúncio</span>`;
    }
    const lista = c._estoque.slice(0, 3).map(it => `${it.nome} — ${it.preco_texto}`).join('\n');
    return `<span class="estoque-tag" title="${esc('No estoque agora:\n' + lista)}">🏍️ em estoque${c._estoque.length > 1 ? ` (${c._estoque.length})` : ''}</span>`;
}

function nomeModelo(k, comMarca = true) {
    const m = MODELOS[k];
    if (!m) return k;
    return comMarca && m.marca && !m.nome.toUpperCase().includes(m.marca.toUpperCase()) ? `${m.marca} ${m.nome}` : m.nome;
}

function foraDoHorario(c) {
    if (c.hora_contato == null || c.dia_semana == null) return null;
    const h = c.hora_contato;
    if (c.dia_semana <= 4) return h < HORARIO_COMERCIAL.semana[0] || h >= HORARIO_COMERCIAL.semana[1];
    if (c.dia_semana === 5) return h < HORARIO_COMERCIAL.sabado[0] || h >= HORARIO_COMERCIAL.sabado[1];
    return true;
}

function desfecho(c) {
    if (c._venda) return 'vendido';
    if (!c._fechado && (c.prioridade === 'alta' || c.prioridade === 'media') && c._diasParado != null && c._diasParado <= 30) return 'aberto';
    if (c.gargalo_cod === 'SEM_ESTOQUE') return 'estoque';
    if (MOTIVOS_DINHEIRO.has(c.gargalo_cod)) return 'dinheiro';
    if (MOTIVOS_SILENCIO.has(c.gargalo_cod)) return 'silencio';
    return 'outros';
}

function inicioSemana(dia) {
    if (!dia) return '';
    const d = new Date(dia + 'T12:00:00');
    const dow = (d.getDay() + 6) % 7;  // 0 = segunda
    d.setDate(d.getDate() - dow);
    return isoLocal(d);
}

// Clientes "quentes": prioridade alta esperando resposta há até 30 dias, fora os já retomados.
// É exatamente a lista que abrirQuentes() mostra na fila, então o número bate com o que se vê ao clicar.
function quentesAguardando() {
    return filtrarOportunidades(filaRows(), { grupo: 'aguardando', prios: ['alta'], janela: '30', ocultar: true, busca: '' });
}

function abrirQuentes() {
    showTab('opportunities');
    document.getElementById('oppJanela').value = '30';
    aplicarFiltroFila('aguardando', 'alta');
}


// ═══════════════════════════════════════════════
// FILTROS GLOBAIS
// ═══════════════════════════════════════════════

const G = { de: '', ate: '', dias: '', vendedor: '', canal: '', negocio: '' };
let intervaloGlobalValido = { de: '', ate: '', dias: '' };

// semVendedor: ignora o filtro de vendedor (para comparar vendedores entre si, como no ranking)
function baseRows(de = G.de, ate = G.ate, { semVendedor = false } = {}) {
    return D.conversas.filter(c => {
        if (de && (!c._dia || c._dia < de)) return false;
        if (ate && (!c._dia || c._dia > ate)) return false;
        if (!semVendedor && G.vendedor && c.vendedor_principal !== G.vendedor) return false;
        if (G.canal && c.canal !== G.canal) return false;
        if (G.negocio === 'comprador' && !(c.tipo_negocio === 'compra' || c.tipo_negocio === 'troca')) return false;
        if (G.negocio === 'fornecedor' && !(c.tipo_negocio === 'venda_para_loja' || c.tipo_negocio === 'consignacao')) return false;
        if (G.negocio === 'outro' && !(c.tipo_negocio === 'outro' || !c.tipo_negocio)) return false;
        return true;
    });
}

// A fila de oportunidades é operacional: vale o que está pendente hoje, não a data do 1º contato.
// Por isso ignora o período (vendedor, canal e negócio continuam valendo).
function filaRows() {
    return baseRows('', '');
}

// Lista do filtro de vendedor: quem está na loja primeiro; os desligados ao fim, marcados (dá para
// escolher um deles para ver o histórico). Refeita quando o gerente liga/desliga alguém.
function popularFiltroVendedor() {
    const sel = document.getElementById('gfVendedor');
    while (sel.options.length > 1) sel.remove(1);   // a 1ª opção é "Todos"
    const todos = getUnique(D.conversas, 'vendedor_principal');
    populateFilter('gfVendedor', [...todos.filter(v => !desligado(v)), ...todos.filter(desligado)]
        .map(v => ({ value: v, label: shortName(v) + (desligado(v) ? ' (desligado)' : '') })));
    sel.value = G.vendedor;
}

function initGlobalFilters() {
    popularFiltroVendedor();
    populateFilter('gfCanal', getUnique(D.conversas, 'canal'));

    const dias = D.conversas.map(c => c._dia).filter(Boolean).sort();
    ['gfDe', 'gfAte'].forEach(id => {
        const el = document.getElementById(id);
        el.min = dias[0];
        el.max = dias[dias.length - 1];
    });

    try { Object.assign(G, JSON.parse(localStorage.getItem(FILTROS_STORAGE_KEY) || '{}')); } catch (e) {}
    if (G.dias) aplicarPreset(G.dias, false);
    if (G.de && G.ate && G.de > G.ate) Object.assign(G, intervaloGlobalValido);
    intervaloGlobalValido = { de: G.de, ate: G.ate, dias: G.dias };
    syncGlobalInputs();

    document.querySelectorAll('.gf-preset').forEach(b => b.addEventListener('click', () => {
        aplicarPreset(b.dataset.dias, true);
    }));
    document.getElementById('gfDe').addEventListener('change', e => { G.de = e.target.value; G.dias = ''; onGlobalChange(); });
    document.getElementById('gfAte').addEventListener('change', e => { G.ate = e.target.value; G.dias = ''; onGlobalChange(); });
    document.getElementById('gfVendedor').addEventListener('change', e => { G.vendedor = e.target.value; onGlobalChange(); });
    document.getElementById('gfCanal').addEventListener('change', e => { G.canal = e.target.value; onGlobalChange(); });
    document.getElementById('gfNegocio').addEventListener('change', e => { G.negocio = e.target.value; onGlobalChange(); });
    document.getElementById('gfLimpar').addEventListener('click', () => {
        Object.assign(G, { de: '', ate: '', dias: '', vendedor: '', canal: '', negocio: '' });
        onGlobalChange();
    });
}

function aplicarPreset(dias, disparar) {
    G.dias = dias || '';
    if (dias) {
        const de = new Date(REF);
        de.setDate(de.getDate() - Number(dias) + 1);
        G.de = isoLocal(de);   // data local: toISOString (UTC) pulava um dia com a última mensagem após as 21h
    } else {
        G.de = '';
    }
    G.ate = '';
    if (disparar) onGlobalChange();
}

function syncGlobalInputs() {
    document.getElementById('gfDe').value = G.de;
    document.getElementById('gfAte').value = G.ate;
    document.getElementById('gfVendedor').value = G.vendedor;
    document.getElementById('gfCanal').value = G.canal;
    document.getElementById('gfNegocio').value = G.negocio;
    document.querySelectorAll('.gf-preset').forEach(b => b.classList.toggle('active', (b.dataset.dias || '') === (G.dias || '') && !(G.dias === '' && (G.de || G.ate))));
    // Resumo no botão "Filtros" (tela estreita, onde os filtros ficam recolhidos)
    const negocio = { comprador: 'compra/troca', fornecedor: 'vender/consignar', outro: 'outros' }[G.negocio];
    const ativos = [G.dias ? `${G.dias} dias` : (G.de || G.ate ? 'período' : ''), G.vendedor && shortName(G.vendedor), G.canal, negocio].filter(Boolean);
    document.getElementById('gfResumo').textContent = ativos.length ? `— ${ativos.join(' • ')}` : '— tudo';
}

function onGlobalChange() {
    if (G.de && G.ate && G.de > G.ate) {
        Object.assign(G, intervaloGlobalValido);
        syncGlobalInputs();
        mostrarAviso('A data inicial deve ser anterior ou igual à final. O último intervalo válido foi mantido.');
        return;
    }
    intervaloGlobalValido = { de: G.de, ate: G.ate, dias: G.dias };
    try { localStorage.setItem(FILTROS_STORAGE_KEY, JSON.stringify(G)); } catch (e) {}
    syncGlobalInputs();
    oppPage = 1;
    ABAS_DADOS.forEach(t => dirtyTabs.add(t));
    renderHeader();
    renderTab(currentTab);
}


// ── Painéis recolhíveis: menos rolagem quando não se quer ver tudo ──
// Vale para todas as abas com painéis (só o Explorar Leads, que é uma tabela única, fica de fora);
// o estado fica neste navegador. Para tirar uma aba, remova o id daqui.
const ABAS_RECOLHIVEIS = ['content-overview', 'content-opportunities', 'content-stock', 'content-sellers', 'content-products', 'content-bottlenecks'];
const PAINEIS_STORAGE_KEY = 'mrmotos.paineisRecolhidos';
let paineisRecolhidos = lerLocal(PAINEIS_STORAGE_KEY);   // "aba:título" → true

function recolherPainel(card, recolher, salvar = true) {
    card.classList.toggle('recolhido', recolher);
    card.querySelector('.card-toggle').setAttribute('aria-expanded', String(!recolher));
    if (recolher) paineisRecolhidos[card.dataset.painel] = true; else delete paineisRecolhidos[card.dataset.painel];
    if (salvar) salvarLocal(PAINEIS_STORAGE_KEY, paineisRecolhidos, false);
    // Gráfico criado com o painel fechado ficou com tamanho 0: para a animação inicial e mede de novo ao abrir
    if (!recolher) card.querySelectorAll('canvas').forEach(cv => { const g = Chart.getChart(cv); if (g) { g.stop(); g.resize(); } });
}

// Quem precisa mostrar um elemento (rolar até ele) abre o painel dele antes
function abrirPainelDe(id) {
    const card = document.getElementById(id)?.closest('.chart-card.recolhido');
    if (card) recolherPainel(card, false);
}

function initPaineisRecolhiveis() {
    ABAS_RECOLHIVEIS.forEach(idAba => {
        const aba = document.getElementById(idAba);
        // Título com id é preenchido pelo código (ex.: Metas do mês) e não entra
        const cards = [...aba.querySelectorAll('.chart-card')].filter(c => { const t = c.querySelector('.chart-title'); return t && !t.id; });
        cards.forEach(card => {
            const titulo = card.querySelector('.chart-title');
            card.dataset.painel = `${idAba}:${titulo.textContent.trim()}`;
            const botao = document.createElement('button');
            botao.type = 'button';
            botao.className = 'card-toggle';
            botao.title = 'Recolher ou expandir este painel';
            botao.append(...titulo.childNodes);
            titulo.append(botao);
            botao.addEventListener('click', () => recolherPainel(card, !card.classList.contains('recolhido')));
            recolherPainel(card, !!paineisRecolhidos[card.dataset.painel], false);
        });
        const barra = document.createElement('div');
        barra.className = 'paineis-acoes';
        barra.innerHTML = '<button type="button" class="btn-link" data-paineis="recolher">Recolher todos</button> · '
            + '<button type="button" class="btn-link" data-paineis="expandir">Expandir todos</button>';
        barra.addEventListener('click', e => {
            const b = e.target.closest('[data-paineis]');
            if (!b) return;
            cards.forEach(c => recolherPainel(c, b.dataset.paineis === 'recolher', false));
            salvarLocal(PAINEIS_STORAGE_KEY, paineisRecolhidos, false);
        });
        aba.insertBefore(barra, aba.querySelector('.chart-card, .charts-grid-2'));
    });
}


// ═══════════════════════════════════════════════
// INICIALIZAÇÃO E ABAS
// ═══════════════════════════════════════════════

document.addEventListener('DOMContentLoaded', () => {
    initGlobalFilters();
    initTabs();
    initOpportunities();
    initRegistros();
    initProductsControls();
    initPaineisRecolhiveis();
    initLeads();
    initModal();
    initFerramentas();
    initInterface();

    const dias = D.conversas.map(c => c._dia).filter(Boolean).sort();
    document.getElementById('headerPeriod').textContent = dias.length ? `${formatDia(dias[0])} a ${formatDia(dias[dias.length - 1])}` : '—';
    document.getElementById('footerDate').textContent = D.meta.processado_em;
    renderFrescor();
    const nIa = D.meta.classificadas_por_ia || 0;
    document.getElementById('footerFonte').textContent = nIa
        ? `${fmt(nIa)} de ${fmt(D.meta.total_conversas)} conversas classificadas por IA (Gemini)`
            + (nIa < D.meta.total_conversas ? ', demais por regras' : '')
        : 'Classificação por regras de palavras-chave';

    ABAS_DADOS.forEach(t => dirtyTabs.add(t));
    renderHeader();
    let aba = 'overview';
    try { aba = localStorage.getItem(ABA_STORAGE_KEY) || 'overview'; } catch (e) {}
    showTab(document.getElementById('tab-' + aba) ? aba : 'overview');
    sincronizar();
    // Aba deixada aberta de um dia para o outro: confere a cada minuto e ao voltar para a aba
    setInterval(virouODia, 60000);
    document.addEventListener('visibilitychange', () => { if (!document.hidden) virouODia(); });
});

// Tudo depende de exportação manual do ChatGuru: mostrar de quando são os dados evita decidir com base velha
function renderFrescor() {
    const el = document.getElementById('headerFreshness');
    if (!D.meta.data_referencia_iso) return;
    const horas = (Date.now() - REF) / 3600000;
    const quando = horas < 1 ? 'há menos de 1 h' : horas < 48 ? `há ${Math.round(horas)} h` : `há ${Math.round(horas / 24)} dias`;
    el.textContent = `Dados até ${formatDate(D.meta.data_referencia_iso)} (${quando})`
        + (horas > 24 ? ' — exporte mensagens e contatos do ChatGuru para raw/. Atualização automática.' : '');
    el.classList.toggle('stale', horas > 24);
}

function initTabs() {
    document.querySelectorAll('.nav-tab').forEach(tab => {
        tab.addEventListener('click', () => showTab(tab.dataset.tab));
    });
}

function showTab(name) {
    if (name === 'history' && !gerenteNoPainel()) name = 'overview';
    currentTab = name;
    document.querySelector('.sticky-bar').classList.toggle('history-active', name === 'history');
    document.querySelectorAll('.nav-tab').forEach(t => {
        t.classList.toggle('active', t.dataset.tab === name);
        t.setAttribute('aria-selected', t.dataset.tab === name);
        t.tabIndex = t.dataset.tab === name ? 0 : -1;
    });
    document.querySelectorAll('.tab-content').forEach(c => c.classList.toggle('active', c.id === 'content-' + name));
    try { localStorage.setItem(ABA_STORAGE_KEY, name); } catch (e) {}
    document.getElementById('navegacaoCompacta').value = name;
    atualizarContextoFiltros();
    renderTab(name);
    if (name === 'stock') buscarEstoque();   // quem abre o estoque quer o de agora
}

// Cada aba só é desenhada quando fica visível (Chart.js não mede canvas escondido)
function renderTab(name) {
    if (name === 'history') { renderHistorico(); return; }
    if (!dirtyTabs.has(name)) return;
    dirtyTabs.delete(name);
    const rows = baseRows();
    ({
        overview: renderOverview,
        opportunities: () => renderOpportunities(filaRows()),
        stock: renderEstoqueAgora,
        sellers: renderSellers,
        products: renderProducts,
        bottlenecks: renderBottlenecks,
        leads: () => applyFilters(),
    })[name](rows);
    prepararTabelasAcessiveis();
}

function renderHeader() {
    const rows = baseRows();
    const quentes = quentesAguardando().length;
    document.getElementById('headerTotalConversas').textContent = fmt(rows.length);
    document.getElementById('headerVendas').textContent = fmt(rows.filter(c => c._vendaStatus === 'confirmada').length);
    document.getElementById('headerPendentes').textContent = fmt(quentes);
    document.getElementById('tabCountOpp').textContent = quentes ? quentes : '';
    const velhas = D.conversas.filter(c => c.validade_ia?.estado === 'desatualizada').length;
    const validade = document.getElementById('headerValidadeIa');
    validade.hidden = !velhas;
    validade.textContent = velhas ? `⚠️ ${fmt(velhas)} análises aguardam atualização após mudanças nas conversas. Confira as mensagens nas fichas.` : '';
    atualizarContextoFiltros();
    atualizarBotaoAtender();
}

function mkChart(id, config) {
    if (charts[id]) charts[id].destroy();
    const el = document.getElementById(id);
    if (!el || !TEM_GRAFICOS) return null;
    el.setAttribute('role', 'img');
    const titulo = el.closest('.chart-card')?.querySelector('.chart-title')?.textContent.trim() || 'Gráfico';
    el.setAttribute('aria-label', titulo);
    let alternativa = el.closest('.chart-card')?.querySelector(`[data-chart-text="${id}"]`);
    if (!alternativa) { alternativa = document.createElement('details'); alternativa.className = 'chart-text'; alternativa.dataset.chartText = id; el.parentElement.after(alternativa); }
    const series = config.data.datasets || [];
    alternativa.innerHTML = '<summary>Ver valores em texto</summary><ul>' + (config.data.labels || []).map((label, i) =>
        `<li>${esc(label)}: ${series.map(s => `${esc(s.label || 'Valor')} ${esc(s.data[i] ?? '—')}`).join(' · ')}</li>`).join('') + '</ul>';
    charts[id] = new Chart(el, config);
    return charts[id];
}

// Clique num elemento do gráfico → chama fn(índice do rótulo, índice da série)
function onChartClick(fn) {
    return {
        onClick: (evt, els) => { if (els.length) fn(els[0].index, els[0].datasetIndex); },
        onHover: (evt, els) => { evt.native.target.style.cursor = els.length ? 'pointer' : 'default'; },
    };
}


// ═══════════════════════════════════════════════
// DRILL-DOWN: de qualquer número para as conversas
// ═══════════════════════════════════════════════

function drillTo(label, fn, localFilters = {}) {
    resetLeadFilters();
    Object.entries(localFilters).forEach(([id, v]) => { document.getElementById(id).value = v; });
    drill = fn ? { label, fn } : null;
    dirtyTabs.add('leads');
    showTab('leads');
    window.scrollTo({ top: 0, behavior: 'smooth' });
}

function renderDrillBar() {
    const bar = document.getElementById('drillBar');
    if (!drill) { bar.hidden = true; bar.innerHTML = ''; return; }
    bar.hidden = false;
    bar.innerHTML = `<span>Mostrando: <strong>${esc(drill.label)}</strong></span>
        <button type="button" class="btn-secondary" id="drillClear">✕ Remover este filtro</button>`;
    document.getElementById('drillClear').addEventListener('click', () => { drill = null; applyFilters(); });
}


// ═══════════════════════════════════════════════
// VISÃO GERAL
// ═══════════════════════════════════════════════

function renderOverview(R) {
    renderVendasLoja();
    const vendidos = R.filter(c => c._vendaStatus === 'confirmada');
    const confirmadas = vendidos.length;
    const sugeridas = R.filter(c => c._vendaStatus === 'sugerida').length;
    const compradores = R.filter(c => c.tipo_negocio === 'compra' || c.tipo_negocio === 'troca');
    const semAtend = R.filter(c => c.funil === 'sem_atendimento');
    const t1r = R.map(c => c.tempo_1a_resposta).filter(t => t != null && t >= 0);
    const t1rFora = R.filter(c => c._fora === true).map(c => c.tempo_1a_resposta).filter(t => t != null && t >= 0);
    const t1rUtil = R.map(c => c.tempo_1a_resposta_util).filter(t => t != null && t >= 0);
    const quentes = quentesAguardando();   // igual à fila: sem período
    const nDias = new Set(R.map(c => c._dia).filter(Boolean)).size || 1;

    // Comparação com a janela anterior de mesmo tamanho
    const ant = periodoAnterior();
    const A = ant ? ant.rows : null;
    const taxaProp = rows => rows.length ? rows.filter(c => c._proposta).length / rows.length : null;
    const medT1R = rows => { const t = rows.map(c => c.tempo_1a_resposta).filter(x => x != null && x >= 0); return t.length ? median(t) : null; };

    const vendasRMPeriodo = !escopoCarteira ? VENDAS_RM.filter(v => (!G.de || v.data >= G.de) && (!G.ate || v.data <= G.ate)) : [];
    const cobTexto = vendasRMPeriodo.length ? ` • ${fmt(confirmadas)} de ${fmt(vendasRMPeriodo.length)} vendas da loja (${pct(confirmadas, vendasRMPeriodo.length)} no WhatsApp)` : '';

    document.getElementById('kpiGrid').innerHTML = [
        kpi('💬', fmt(R.length) + delta(R.length, A && A.length, {}, ant), 'Leads no período', `${fmt(Math.round(R.length / nDias))} por dia com atividade`, 'kpi-primary',
            'Explorar todos', () => drillTo('todos os leads do filtro', null)),
        kpi('✅', fmt(confirmadas) + delta(confirmadas, A && A.filter(c => c._vendaStatus === 'confirmada').length, {}, ant), 'Vendas confirmadas',
            `${fmt(sugeridas)} indicações da IA aguardam conferência`
                + (compradores.length && !vendasRMPeriodo.length ? ` • ${pct(confirmadas, compradores.length)} dos compradores` : '')
                + cobTexto, 'kpi-success',
            'Ver confirmadas', () => drillTo('vendas confirmadas pelo time', c => c._vendaStatus === 'confirmada')),
        kpi('📄', pct(R.filter(c => c._proposta).length, R.length) + delta(taxaProp(R), A && taxaProp(A), { pontos: true, fmtAnt: pctN }, ant), 'Chegaram a proposta',
            `${fmt(R.filter(c => c._proposta).length)} leads receberam valor/condição`, 'kpi-warning',
            'Ver', () => drillTo('leads que chegaram a proposta ou além', c => c._proposta)),
        kpi('⚠️', fmt(semAtend.length) + delta(semAtend.length, A && A.filter(c => c.funil === 'sem_atendimento').length, { menorMelhor: true }, ant),
            'Sem atendimento humano', `${pct(semAtend.length, R.length)} — só mensagem automática ou nada`, 'kpi-danger',
            'Ver', () => drillTo('leads sem atendimento humano', null, { filterFunnel: 'sem_atendimento' })),
        kpi('⏱️', (t1r.length ? formatMinutes(median(t1r)) : '—') + delta(medT1R(R), A && medT1R(A), { menorMelhor: true, fmtAnt: formatMinutes }, ant), 'Mediana da 1ª resposta',
            `em horário útil ${t1rUtil.length ? formatMinutes(median(t1rUtil)) : '—'} • lead fora do horário espera ${t1rFora.length ? formatMinutes(median(t1rFora)) : '—'}`, 'kpi-cyan'),
        kpi('🔥', fmt(quentes.length), 'Quentes aguardando', 'prioridade alta, cliente esperando resposta', 'kpi-accent',
            'Abrir fila', abrirQuentes),
    ].join('');
    bindKpiActions('kpiGrid');
    const nota = document.getElementById('kpiComparacao');
    if (nota) {
        const comparou = !!ant && !!document.querySelector('#kpiGrid .kpi-delta');
        nota.hidden = !comparou;
        nota.textContent = comparou ? `▲▼ comparam com ${ant.dias === 1 ? 'o dia anterior' : `os ${ant.dias} dias anteriores`} (${formatDia(ant.de)} a ${formatDia(ant.ate)}).` : '';
    }

    renderInsights(R);
    renderWeekly(R);
    renderSafras(R);
    renderHeatmap(R);
    renderT1RHour(R);
    renderCanais(R);
}

// Mesmo tamanho de janela, imediatamente antes do período escolhido (só quando há data inicial)
function periodoAnterior() {
    if (!G.de) return null;
    const dia = d => new Date(d + 'T12:00:00');
    const iso = isoLocal;
    const fim = G.ate || D.conversas.reduce((m, c) => (c._dia > m ? c._dia : m), '');
    const dias = Math.round((dia(fim) - dia(G.de)) / 86400000) + 1;
    const antFim = dia(G.de); antFim.setDate(antFim.getDate() - 1);
    const antIni = new Date(antFim); antIni.setDate(antIni.getDate() - dias + 1);
    return { de: iso(antIni), ate: iso(antFim), dias, rows: baseRows(iso(antIni), iso(antFim)) };
}

// ▲▼ contra o período anterior. pontos = diferença em pontos percentuais (para taxas)
function delta(atual, anterior, { menorMelhor = false, pontos = false, fmtAnt = fmt } = {}, ant = null) {
    if (anterior == null || atual == null || !ant) return '';
    let txt, dif;
    if (pontos) {
        dif = (atual - anterior) * 100;
        if (Math.abs(dif) < 0.5) return `<span class="kpi-delta neutral" title="${esc(tituloAnt(ant, fmtAnt(anterior)))}">= </span>`;
        txt = `${dif > 0 ? '▲' : '▼'} ${Math.abs(dif).toFixed(0)} p.p.`;
    } else {
        if (!anterior) return '';
        dif = (atual - anterior) / anterior * 100;
        if (Math.abs(dif) < 1) return `<span class="kpi-delta neutral" title="${esc(tituloAnt(ant, fmtAnt(anterior)))}">=</span>`;
        txt = `${dif > 0 ? '▲' : '▼'} ${Math.abs(dif).toFixed(0)}%`;
    }
    const bom = menorMelhor ? dif < 0 : dif > 0;
    return `<span class="kpi-delta ${bom ? 'good' : 'bad'}" title="${esc(tituloAnt(ant, fmtAnt(anterior)))}">${txt}</span>`;
}

function tituloAnt(ant, valor) {
    return `Período anterior (${formatDia(ant.de)} a ${formatDia(ant.ate)}, ${ant.dias} dias): ${valor}`;
}

const kpiActions = {};
let kpiSeq = 0;

// Com ação, o cartão inteiro é clicável (mouse e teclado); actionLabel vira só uma dica visual.
// ativo = o filtro do cartão é o que está aplicado agora.
function kpi(icon, value, label, sub, cls, actionLabel, action, ativo = false) {
    let attrs = '', dica = '';
    if (action) {
        const id = 'k' + (++kpiSeq);
        kpiActions[id] = action;
        attrs = ` data-kpi="${id}" role="button" tabindex="0" aria-pressed="${ativo}" title="${esc(ativo ? 'Filtro aplicado (clique para voltar)' : 'Clique para ver na lista')}"`;
        if (actionLabel) dica = `<span class="kpi-action">${esc(actionLabel)} →</span>`;
    }
    return `<div class="kpi-card ${cls}${action ? ' kpi-clickable' : ''}${ativo ? ' kpi-active' : ''}"${attrs}>
        <div class="kpi-icon">${icon}</div>
        <div class="kpi-details">
            <span class="kpi-value">${value}</span>
            <span class="kpi-label">${esc(label)}</span>
            ${sub ? `<span class="kpi-sub">${esc(sub)}</span>` : ''}
            ${dica}
        </div>
    </div>`;
}

function bindKpiActions(containerId) {
    // descarta ações de renderizações anteriores
    const vivos = new Set([...document.querySelectorAll('[data-kpi]')].map(b => b.dataset.kpi));
    Object.keys(kpiActions).forEach(k => { if (!vivos.has(k)) delete kpiActions[k]; });
    document.getElementById(containerId).querySelectorAll('[data-kpi]').forEach(b => {
        b.addEventListener('click', () => kpiActions[b.dataset.kpi]());
        b.addEventListener('keydown', e => {
            if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); kpiActions[b.dataset.kpi](); }
        });
    });
}

function renderInsights(R) {
    const grid = document.getElementById('insightsGrid');
    const out = [];
    if (!R.length) { grid.innerHTML = '<p class="empty">Nenhum lead no filtro atual.</p>'; return; }

    const quentes = quentesAguardando();
    if (quentes.length) out.push({
        type: 'critical', title: '🔥 Clientes quentes sem resposta', metric: fmt(quentes.length),
        body: `Leads com prioridade alta em que a última mensagem é do cliente. ${fmt(quentes.filter(c => c._diasParado <= 2).length)} deles escreveram nos últimos 2 dias.`,
        action: ['Abrir fila de follow-up', abrirQuentes],
    });

    // Lista de tarefas: vale para toda a base, como a fila
    const aConfirmar = filaRows().filter(vendaAConferir);
    if (aConfirmar.length) out.push({
        type: 'warning', title: '✅ Vendas para confirmar', metric: fmt(aConfirmar.length),
        body: 'clientes que a IA indica que compraram, ou que negociavam uma moto cuja venda foi lançada no RevendaMais, sem confirmação do time. Confirme na ficha (moto, valor e data) ou marque "não comprou": é o que torna os números de venda confiáveis.',
        action: ['Abrir lista', () => { showTab('opportunities'); aplicarFiltroFila('confirmar'); }],
    });

    // Acerto da IA medido pelo que o time já conferiu: vendas que ela indicou (confirmadas × negadas) e
    // vendas confirmadas que ela não tinha visto. Vale para a base toda, como a lista "Vendas a confirmar"
    const conferidas = filaRows().filter(c => vendas[c.id] && c.funil === 'fechamento' && (!c.tipo_negocio || c.tipo_negocio === 'compra' || c.tipo_negocio === 'troca'));
    const acertos = conferidas.filter(c => vendas[c.id].status === 'confirmada').length;
    const naoViu = filaRows().filter(c => vendas[c.id] && vendas[c.id].status === 'confirmada' && c.funil !== 'fechamento').length;
    if (conferidas.length || naoViu) out.push({
        type: conferidas.length && acertos / conferidas.length < 0.8 ? 'warning' : 'success', title: '🎯 Acerto da IA nas vendas',
        metric: conferidas.length ? pct(acertos, conferidas.length) : '—',
        body: (conferidas.length ? `das ${fmt(conferidas.length)} vendas indicadas pela IA que o time conferiu foram confirmadas (${fmt(conferidas.length - acertos)} negadas). ` : '')
            + (naoViu ? `${fmt(naoViu)} venda(s) confirmada(s) pelo time a IA não tinha visto. ` : '')
            + 'Quanto mais o time confere, mais confiável fica o número de vendas.',
        action: aConfirmar.length ? ['Conferir as que faltam', () => { showTab('opportunities'); aplicarFiltroFila('confirmar'); }] : null,
    });

    const naoSeguiu = R.filter(c => c.gargalo_cod === 'VEND_NAO_SEGUIU' || c.gargalo_cod === 'SEM_RESPOSTA_VEND');
    if (naoSeguiu.length) {
        const porVend = contar(naoSeguiu.filter(c => c.gargalo_cod === 'VEND_NAO_SEGUIU'), c => c.vendedor_principal);
        const top = porVend[0];
        out.push({
            type: 'critical', title: '🙋 Perdas por falta de retorno da loja', metric: pct(naoSeguiu.length, R.length),
            body: `${fmt(naoSeguiu.length)} leads pararam porque a loja não respondeu ou não deu seguimento.`
                + (top ? ` Quem mais deixou conversas sem seguimento: ${shortName(top[0])} (${fmt(top[1])}).` : ''),
            action: ['Ver conversas', () => drillTo('loja não respondeu / não deu seguimento', c => c.gargalo_cod === 'VEND_NAO_SEGUIU' || c.gargalo_cod === 'SEM_RESPOSTA_VEND')],
        });
    }

    const comHora = R.filter(c => c._fora != null);
    const fora = comHora.filter(c => c._fora);
    const tDentro = comHora.filter(c => !c._fora).map(c => c.tempo_1a_resposta).filter(t => t != null && t >= 0);
    const tFora = fora.map(c => c.tempo_1a_resposta).filter(t => t != null && t >= 0);
    if (fora.length && tDentro.length && tFora.length) out.push({
        type: 'warning', title: '🌙 Leads fora do horário comercial', metric: pct(fora.length, comHora.length),
        body: `chegam fora de seg–sex 8h–18h / sáb 8h–12h. A mediana da 1ª resposta é ${formatMinutes(median(tFora))} para eles, contra ${formatMinutes(median(tDentro))} no horário. Uma mensagem automática melhor ou um plantão pode segurar esses leads.`,
        action: ['Ver leads fora do horário', () => drillTo('leads que chegaram fora do horário comercial', c => c._fora === true)],
    });

    const chegouQuem = filaRows().filter(querChegou);   // como a fila: vale o que está pendente hoje
    if (chegouQuem.length) {
        const top = contar(chegouQuem, c => c._estoque.find(chegouAgora).nome).slice(0, 3);
        out.push({
            type: 'success', title: '🆕 Chegou moto que clientes procuravam', metric: fmt(chegouQuem.length),
            body: `cliente(s) pediram modelos que entraram no site nos últimos ${DIAS_CHEGOU} dias e ainda não compraram: ${top.map(([n, q]) => `${n} (${q})`).join(', ')}. Avise enquanto a moto está disponível.`,
            action: ['Ver quem avisar', () => { showTab('opportunities'); aplicarFiltroFila('chegou'); }],
        });
    }

    const naLojaQuem = filaRows().filter(esperaSemAnuncio);
    if (naLojaQuem.length) {
        const top = contar(naLojaQuem, c => c._semAnuncio[0].nome).slice(0, 3);
        out.push({
            type: 'success', title: '📦 Já está na loja, falta o anúncio', metric: fmt(naLojaQuem.length),
            body: `cliente(s) procuram motos que entraram no estoque e ainda não foram para o site: ${top.map(([n, q]) => `${n} (${q})`).join(', ')}. Dá para avisar já, e vale publicar primeiro as mais pedidas.`,
            action: ['Ver quem avisar', () => { showTab('opportunities'); aplicarFiltroFila('semanuncio'); }],
        });
    }

    const paradas = ESTOQUE.filter(motoParada);
    if (paradas.length) out.push({
        type: 'warning', title: `🧊 Motos paradas há ${DIAS_PARADA}+ dias`, metric: fmt(paradas.length),
        body: `motos no site há mais de ${DIAS_PARADA} dias com no máximo 1 lead no último mês. Capital parado: reveja preço, fotos e anúncio, ou impulsione.`,
        action: ['Ver na aba Motos', () => { showTab('products'); aplicarFiltroEstoque('paradas'); }],
    });

    const voltouEstoque = R.filter(perdeuPorFaltaTemAgora);
    if (voltouEstoque.length) {
        const top = contar(voltouEstoque, c => c._estoque[0].nome).slice(0, 3);
        out.push({
            type: 'success', title: '🏍️ A moto que eles queriam chegou', metric: fmt(voltouEstoque.length),
            body: `leads desistiram por falta da moto que hoje está no estoque do site. Mais procuradas: ${top.map(([n, q]) => `${n} (${q})`).join(', ')}.`,
            action: ['Ver quem chamar', () => { showTab('opportunities'); aplicarFiltroFila('estoque'); }],
        });
    }

    const reat = R.reduce((s, c) => s + (c.reativacoes || 0), 0);
    const reatResp = R.reduce((s, c) => s + (c.reativacoes_respondidas || 0), 0);
    const semFollowUp = R.filter(c => c._proposta && sumiuAposVendedor(c) && (c.toques_apos_cliente || 0) < 2);
    if (reat >= 10 && semFollowUp.length) out.push({
        type: 'critical', title: '🔁 Follow-up funciona e quase não é feito', metric: pct(reatResp, reat),
        body: `dos templates de retomada tiveram resposta do cliente. Mesmo assim, ${fmt(semFollowUp.length)} leads que já tinham recebido proposta sumiram e ninguém voltou a chamar.`,
        action: ['Ver quem retomar', () => drillTo('receberam proposta, sumiram e não tiveram follow-up', c => c._proposta && sumiuAposVendedor(c) && (c.toques_apos_cliente || 0) < 2)],
    });

    const semEstoque = contar(R.filter(c => c.gargalo_cod === 'SEM_ESTOQUE' && c._mk), c => c._mk).slice(0, 3);
    if (semEstoque.length) out.push({
        type: 'warning', title: '📦 Procuradas e sem estoque', metric: fmt(R.filter(c => c.gargalo_cod === 'SEM_ESTOQUE').length),
        body: `leads perdidos por falta da moto. Mais pedidas: ${semEstoque.map(([k, n]) => `${nomeModelo(k)} (${n})`).join(', ')}. Bom ponto de partida para compra/avaliação de estoque.`,
        action: ['Ver na aba Motos', () => showTab('products')],
    });

    const devComInteressados = !escopoCarteira ? DEVOLUCOES_RM.filter(d => (d._candidatos || []).length > 0) : [];
    if (devComInteressados.length) {
        const totalLeads = devComInteressados.reduce((s, d) => s + d._candidatos.length, 0);
        out.push({
            type: 'warning', title: '↩️ Motos devolvidas tinham clientes procurando', metric: `${fmt(devComInteressados.length)} moto(s)`,
            body: `motos consignadas voltaram ao proprietário sem venda, mas somaram ${fmt(totalLeads)} lead(s) interessados no WhatsApp. Confira a lista para recalibrar a pedida com os proprietários ou atender esses clientes com opções similares.`,
            action: ['Ver movimentação da loja', () => {
                const loja = document.getElementById('cardVendasLoja');
                if (loja && !loja.hidden) loja.scrollIntoView({ behavior: 'smooth', block: 'start' });
            }],
        });
    }

    const fin = R.filter(c => c.fin_tentou);
    const finRep = fin.filter(c => c.fin_aprovado === false);
    if (fin.length >= 5) out.push({
        type: 'warning', title: '🏦 Crédito reprovado', metric: pct(finRep.length, fin.length),
        body: `de ${fmt(fin.length)} conversas com financiamento terminaram em reprovação. Alternativas: mais financeiras parceiras, entrada maior com moto de menor valor, ou oferecer consórcio.`,
        action: ['Ver reprovados', () => drillTo('financiamento reprovado', c => c.fin_tentou && c.fin_aprovado === false)],
    });

    const modelos = agruparModelos(R).filter(m => m.leads >= 10);
    const melhor = modelos.sort((a, b) => (b.proposta / b.leads) - (a.proposta / a.leads))[0];
    if (melhor) out.push({
        type: 'success', title: '🏍️ Modelo que mais avança', metric: nomeModelo(melhor.key),
        body: `${pct(melhor.proposta, melhor.leads)} dos ${fmt(melhor.leads)} leads chegaram a proposta ou além, com ${fmt(melhor.vendas)} venda(s). Mostra interesse forte; para decidir estoque, pese também as vendas, a margem e o tempo parado.`,
        action: ['Ver leads do modelo', () => drillTo(`modelo ${nomeModelo(melhor.key)}`, c => c._mk === melhor.key)],
    });

    const canais = contar(R, c => c.canal).filter(([canal, n]) => n >= 30 && canal !== 'Origem não identificada')
        .map(([canal, n]) => ({ canal, n, taxa: R.filter(c => c.canal === canal && c._proposta).length / n }))
        .sort((a, b) => b.taxa - a.taxa);
    if (canais.length >= 2) out.push({
        type: 'success', title: '📣 Canal com mais propostas', metric: canais[0].canal,
        body: `${pct(canais[0].taxa * canais[0].n, canais[0].n)} dos leads chegam a proposta, contra ${pct(canais[canais.length - 1].taxa * canais[canais.length - 1].n, canais[canais.length - 1].n)} em ${canais[canais.length - 1].canal}. Proposta não é venda: confira a coluna Vendas na tabela de canais.`,
    });

    // Mais urgente primeiro (crítico, atenção, informativo); dentro de cada grupo, a ordem de sempre
    const URGENCIA = { critical: 0, warning: 1, success: 2 };
    out.forEach((ins, i) => { ins.ordem = i; });
    out.sort((a, b) => (URGENCIA[a.type] ?? 3) - (URGENCIA[b.type] ?? 3) || a.ordem - b.ordem);

    grid.innerHTML = out.map((ins, i) => `
        <div class="insight-card ${ins.type}">
            <div class="insight-title">${esc(ins.title)}</div>
            <span class="insight-metric">${esc(ins.metric)}</span>
            <div class="insight-body">${esc(ins.body)}</div>
            ${ins.action ? `<button type="button" class="insight-action" data-i="${i}">${esc(ins.action[0])} →</button>` : ''}
        </div>`).join('');
    grid.querySelectorAll('.insight-action').forEach(b => b.addEventListener('click', () => out[b.dataset.i].action[1]()));
}

function renderWeekly(R) {
    const contagem = {};
    R.forEach(c => { if (c._semana) contagem[c._semana] = (contagem[c._semana] || 0) + 1; });
    const todas = Object.keys(contagem).sort();
    // Conversas antigas isoladas (uma ou outra semana perdida meses antes) esticam o eixo sem informar nada
    const inicio = todas.find(s => contagem[s] >= 5) || todas[0];
    const semanas = [];
    if (inicio) {
        const d = new Date(inicio + 'T12:00:00');
        const ultima = todas[todas.length - 1];
        while (isoLocal(d) <= ultima) {
            semanas.push(isoLocal(d));
            d.setDate(d.getDate() + 7);
        }
    }
    const ultimaDia = D.conversas.reduce((m, c) => (c._dia > m ? c._dia : m), '');
    const emAndamento = s => new Date(s + 'T12:00:00').getTime() + 6 * 86400000 > new Date(ultimaDia + 'T12:00:00').getTime();
    const por = s => R.filter(c => c._semana === s);
    const cor = (base, s) => emAndamento(s) ? base.replace(/[\d.]+\)$/, '0.25)') : base;
    const tracejado = { borderDash: ctx => emAndamento(semanas[ctx.p1DataIndex]) ? [6, 4] : undefined };
    // RevendaMais: o que a loja de fato lançou, pela semana da operação (não do 1º contato). Não depende da
    // análise da IA nem dos filtros de leads; quem só vê a própria carteira não tem a loja toda para comparar.
    const comRM = !escopoCarteira && (VENDAS_RM.length > 0 || DEVOLUCOES_RM.length > 0);
    const porSemanaRM = lista => {
        const n = {};
        lista.forEach(v => { const s = inicioSemana(v.data); n[s] = (n[s] || 0) + 1; });
        return semanas.map(s => n[s] || 0);
    };
    const datasets = [
        { type: 'bar', label: 'Leads', data: semanas.map(s => por(s).length), backgroundColor: semanas.map(s => cor('rgba(99,102,241,0.55)', s)), borderRadius: 4, order: 3 },
        { type: 'bar', label: 'Chegaram a proposta', data: semanas.map(s => por(s).filter(c => c._proposta).length), backgroundColor: semanas.map(s => cor('rgba(245,158,11,0.75)', s)), borderRadius: 4, order: 2 },
        { type: 'line', label: 'Vendas confirmadas', data: semanas.map(s => por(s).filter(c => c._vendaStatus === 'confirmada').length), borderColor: '#10b981', backgroundColor: '#10b981', yAxisID: 'y2', tension: 0.15, order: 1,
          segment: tracejado },
    ];
    if (comRM) datasets.push(
        { type: 'line', label: 'Vendas reais (RevendaMais)', _rm: true, data: porSemanaRM(VENDAS_RM), borderColor: '#22d3ee', backgroundColor: '#22d3ee',
          yAxisID: 'y2', tension: 0.15, order: 0, borderWidth: 2.5, pointStyle: 'rectRot', pointRadius: 5, segment: tracejado },
        { type: 'line', label: 'Devoluções (RevendaMais)', _rm: true, data: porSemanaRM(DEVOLUCOES_RM), borderColor: '#f43f5e', backgroundColor: '#f43f5e',
          yAxisID: 'y2', tension: 0.15, order: 0, borderWidth: 2, pointStyle: 'triangle', pointRadius: 5, segment: tracejado },
    );
    const ajuda = document.getElementById('chartWeeklyHelp');
    if (ajuda) ajuda.textContent = 'Barras e "Vendas confirmadas": semana do 1º contato (semanas com menos de 5 leads no início foram omitidas). '
        + (comRM ? 'Linhas do RevendaMais: vendas e devoluções realmente lançadas pela loja, pela semana da operação, da loja toda e sem depender da IA nem dos filtros. ' : '')
        + 'Semana marcada com * ainda está em andamento. Clique numa barra para ver os leads daquela semana.';
    mkChart('chartWeekly', {
        data: {
            labels: semanas.map(s => formatDia(s).slice(0, 5) + (emAndamento(s) ? '*' : '')),
            datasets,
        },
        options: {
            responsive: true,
            interaction: { mode: 'index', intersect: false },
            plugins: { legend: { position: 'top', labels: { usePointStyle: true } }, tooltip: { callbacks: { title: items => 'Semana de ' + formatDia(semanas[items[0].dataIndex]) + (emAndamento(semanas[items[0].dataIndex]) ? ' (em andamento)' : '') } } },
            scales: {
                y: { beginAtZero: true, title: { display: true, text: 'Leads' } },
                y2: { beginAtZero: true, position: 'right', grid: { display: false }, title: { display: true, text: comRM ? 'Vendas / devoluções' : 'Vendas' }, ticks: { precision: 0 } },
            },
            ...onChartClick((i, ds) => {
                // Linha do RevendaMais não tem leads por trás: leva à lista de vendas da loja logo abaixo
                const loja = document.getElementById('cardVendasLoja');
                if (datasets[ds]?._rm && loja && !loja.hidden) return loja.scrollIntoView({ behavior: 'smooth', block: 'start' });
                drillTo(`semana de ${formatDia(semanas[i])}`, c => c._semana === semanas[i]);
            }),
        },
    });
}

// Data da venda: a registrada na confirmação pelo time, ou a do RevendaMais quando o telefone do comprador é o da conversa.
function dataDaVenda(c) {
    return vendaConfirmada(c)?.data || null;
}

// Safras: compradores de cada semana e quantos compraram em até 14/30 dias. Janela ainda aberta = em maturação
function renderSafras(R) {
    const hoje = isoLocal(REF);
    const compradores = R.filter(c => c._semana && (!c.tipo_negocio || c.tipo_negocio === 'compra' || c.tipo_negocio === 'troca'));
    const semanas = [...new Set(compradores.map(c => c._semana))].sort().slice(-12);
    const linhas = semanas.map(s => {
        const rows = compradores.filter(c => c._semana === s);
        const idade = diasEntre(somarDias(s, 6), hoje);   // dias desde o último dia da semana
        const ate = n => rows.filter(c => { const d = dataDaVenda(c); return d && diasEntre(c._dia, d) <= n; }).length;
        return { semana: s, leads: rows.length, v14: idade >= 14 ? ate(14) / rows.length : null, n14: ate(14),
                 v30: idade >= 30 ? ate(30) / rows.length : null, n30: ate(30), idade };
    });
    const celula = (taxa, n, r, dias) => taxa == null ? `<span class="cell-sub" title="A semana ainda não completou ${dias} dias">em maturação (${fmt(n)} até agora)</span>` : `${pctN(taxa)} <small class="amostra">(${fmt(n)})</small>`;
    renderDataTable('tblSafras', [
        { key: 'semana', label: 'Semana do 1º contato', fmt: v => 'semana de ' + formatDia(v) },
        { key: 'leads', label: 'Compradores', num: true, fmt: fmt },
        { key: 'v14', label: 'Compraram em até 14 dias', num: true, html: r => celula(r.v14, r.n14, r, 14) },
        { key: 'v30', label: 'Compraram em até 30 dias', num: true, html: r => celula(r.v30, r.n30, r, 30) },
    ], linhas, { sort: 'semana', onRow: r => drillTo(`compradores da semana de ${formatDia(r.semana)}`, c => c._semana === r.semana) });
}

function renderHeatmap(R) {
    const m = Array.from({ length: 7 }, () => Array(24).fill(0));
    R.forEach(c => { if (c.dia_semana != null && c.hora_contato != null) m[c.dia_semana][c.hora_contato]++; });
    const max = Math.max(1, ...m.flat());
    let html = '<div class="hm-row hm-head"><span></span>' + Array.from({ length: 24 }, (_, h) => `<span>${h % 3 === 0 ? h + 'h' : ''}</span>`).join('') + '</div>';
    m.forEach((linha, d) => {
        html += `<div class="hm-row"><span class="hm-label">${DIAS_SEMANA[d]}</span>` + linha.map((n, h) => {
            const comercial = foraDoHorario({ dia_semana: d, hora_contato: h }) === false;
            const a = n ? 0.12 + 0.88 * (n / max) : 0.04;
            return `<button type="button" class="hm-cell${comercial ? ' hm-biz' : ''}" style="background:rgba(99,102,241,${a.toFixed(2)})"
                data-d="${d}" data-h="${h}" title="${DIAS_SEMANA[d]} ${h}h: ${n} lead(s)" aria-label="${DIAS_SEMANA[d]} ${h}h: ${n} leads"></button>`;
        }).join('') + '</div>';
    });
    const el = document.getElementById('heatmap');
    el.innerHTML = html + '<div class="hm-legend"><span class="hm-biz-sample"></span> horário comercial</div>';
    el.querySelectorAll('.hm-cell').forEach(b => b.addEventListener('click', () => {
        const d = +b.dataset.d, h = +b.dataset.h;
        drillTo(`leads de ${DIAS_SEMANA[d]} às ${h}h`, c => c.dia_semana === d && c.hora_contato === h);
    }));
}

function renderT1RHour(R) {
    const horas = Array.from({ length: 24 }, (_, h) => h);
    const t = h => R.filter(c => c.hora_contato === h).map(c => c.tempo_1a_resposta).filter(x => x != null && x >= 0);
    mkChart('chartT1RHour', {
        data: {
            labels: horas.map(h => h + 'h'),
            datasets: [
                { type: 'line', label: 'Mediana 1ª resposta (min)', data: horas.map(h => { const a = t(h); return a.length ? Math.round(median(a)) : null; }),
                  borderColor: '#f59e0b', backgroundColor: '#f59e0b', tension: 0.3, spanGaps: true, yAxisID: 'y' },
                { type: 'bar', label: 'Leads', data: horas.map(h => R.filter(c => c.hora_contato === h).length),
                  backgroundColor: horas.map(h => (h >= 8 && h < 18) ? 'rgba(99,102,241,0.35)' : 'rgba(99,102,241,0.15)'), yAxisID: 'y2' },
            ],
        },
        options: {
            responsive: true,
            interaction: { mode: 'index', intersect: false },
            plugins: { legend: { position: 'top' }, tooltip: { callbacks: { label: ctx => ctx.datasetIndex === 0 ? `Mediana: ${formatMinutes(ctx.raw)}` : `Leads: ${ctx.raw}` } } },
            scales: {
                y: { beginAtZero: true, title: { display: true, text: 'minutos' } },
                y2: { beginAtZero: true, position: 'right', grid: { display: false }, title: { display: true, text: 'leads' } },
            },
            ...onChartClick(i => drillTo(`leads que chegaram às ${i}h`, c => c.hora_contato === i)),
        },
    });
}

function renderCanais(R) {
    const linhas = contar(R, c => c.canal).map(([canal, n]) => {
        const rows = R.filter(c => c.canal === canal);
        const t = rows.map(c => c.tempo_1a_resposta).filter(x => x != null && x >= 0);
        return {
            canal, leads: n, share: n / R.length,
            proposta: rows.filter(c => c._proposta).length / n,
            vendas: rows.filter(c => c._vendaStatus === 'confirmada').length,
            semAtend: rows.filter(c => c.funil === 'sem_atendimento').length / n,
            t1r: t.length ? median(t) : null,
        };
    });
    renderDataTable('tblCanais', [
        { key: 'canal', label: 'Canal' },
        { key: 'leads', label: 'Leads', num: true, fmt: fmt },
        { key: 'share', label: '% do total', num: true, fmt: v => pctN(v) },
        { key: 'proposta', label: 'Chegou a proposta', num: true, html: r => pctComN(r.proposta, r.leads), title: '% dos leads do canal que receberam valor/condição ou foram além (entre parênteses, quantos leads)' },
        { key: 'vendas', label: 'Vendas', num: true, fmt: fmt },
        { key: 'semAtend', label: 'Sem atendimento humano', num: true, fmt: v => pctN(v), bad: v => v > 0.1 },
        { key: 't1r', label: 'Mediana 1ª resposta', num: true, fmt: v => v == null ? '—' : formatMinutes(v) },
    ], linhas, { sort: 'leads', onRow: r => drillTo(`canal ${r.canal}`, c => c.canal === r.canal) });
}


// ═══════════════════════════════════════════════
// OPORTUNIDADES (follow-up)
// ═══════════════════════════════════════════════

// Registros do time: retomadas (com o resultado de cada contato) e vendas confirmadas.
// Com o servidor.py ficam em dados/retomadas.json e dados/vendas.json, compartilhados e conferidos
// a cada minuto; abrindo o arquivo direto, ficam só neste navegador.

// O que aconteceu na retomada. prazo = dias até o próximo contato sugerido; data = o vendedor informa
// a data; encerra = sai da fila até o cliente escrever de novo
const RESULTADOS = {
    tentativa: { icone: '📤', label: 'Chamei, ainda sem resposta', prazo: 2 },
    respondeu: { icone: '💬', label: 'Respondeu, conversa andando', prazo: 1 },
    proposta: { icone: '📄', label: 'Proposta enviada', prazo: 2 },
    visita: { icone: '🏍️', label: 'Visita ou test ride agendado', data: 'Data da visita' },
    retorno: { icone: '📅', label: 'Pediu para chamar depois', data: 'Chamar de novo em' },
    perdido: { icone: '✋', label: 'Sem interesse / comprou em outro lugar', encerra: true },
    comprou: { icone: '✅', label: 'Comprou com a gente', encerra: true },
    // Não encerra: o cliente pode tentar de novo (outro banco, mais entrada, avalista). Sem data, sai da
    // fila até ele escrever; com data, volta nela. Fica por último para não mexer nas teclas 1–7 do Atender.
    fin_negado: { icone: '🚫', label: 'Financiamento negado' },
};

const VENDEDORES = [...new Set(D.conversas.flatMap(c => [c.vendedor_principal, ...(c.vendedores || [])]))].filter(v => v && v !== 'Sem vendedor').sort();

function lerLocal(chave, migrar) {
    try {
        const v = localStorage.getItem(chave);
        if (v) return JSON.parse(v);
        return migrar ? migrar() : {};
    } catch (e) { return {}; }
}

function salvarLocal(chave, valor, obrigatorio = true) {
    try {
        const texto = JSON.stringify(valor);
        localStorage.setItem(chave, texto);
        if (localStorage.getItem(chave) !== texto) throw new Error('Gravação não confirmada');
    } catch (e) {
        if (obrigatorio) throw new Error('Não foi possível guardar neste navegador. Confira o armazenamento; os campos continuam disponíveis.');
    }
}

// Marcações "retomado" da versão anterior viram o 1º registro (sem data: saem da fila até o cliente escrever)
function migrarRetomadosLocais() {
    const antigos = JSON.parse(localStorage.getItem(RETOMADOS_STORAGE_KEY) || '{}');
    return Object.fromEntries(Object.entries(antigos).map(([id, r]) => {
        const obj = r && typeof r === 'object' ? r : {};
        const ultima = typeof r === 'string' ? r : obj.ultima_msg_iso;
        return [id, [{ em: obj.em || ultima, por: obj.por || '', resultado: 'tentativa', proximo_em: null, obs: '', ultima_msg_iso: ultima }]];
    }));
}

// Datas no fuso de quem usa o painel, no mesmo formato das mensagens exportadas
function agoraLocal() {
    return new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

function hojeISO() {
    return agoraLocal().slice(0, 10);
}

// AAAA-MM-DD no fuso de quem usa o painel (toISOString converte para UTC e muda o dia à noite)
function isoLocal(d) {
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

function somarDias(dia, n) {
    const d = new Date(dia + 'T12:00:00');
    d.setDate(d.getDate() + n);
    return isoLocal(d);
}

function diasEntre(de, ate) {
    return Math.round((new Date(ate + 'T12:00:00') - new Date(de + 'T12:00:00')) / 86400000);
}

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

function descricaoRetomada(r, curta = false) {
    const o = RESULTADOS[r.resultado] || { icone: '✔', label: r.resultado };
    return `${o.icone} ${o.label} — ${r.por || 'sem nome'} em ${formatDate(r.em)}`
        + (r.proximo_em ? ` • ${curta ? 'volta' : 'próximo contato'} ${formatDia(r.proximo_em)}` : '')
        + (r.obs && !curta ? ` • ${r.obs}` : '');
}

async function sincronizar() {
    if (!location.protocol.startsWith('http')) { definirConexao('local'); return; }
    try {
        const eu = await fetch('/api/eu', { signal: AbortSignal.timeout(10000) });
        if (!eu.ok) { definirConexao(eu.status === 401 ? 'expirada' : 'offline'); return; }
        const quem = await eu.json();
        usuarioAtual = quem.usuario;
        vendedorAtual = quem.vendedor || '';
        escopoCarteira = quem.escopo === 'carteira';
        ehGerenteAtual = quem.gerente === true;   // o servidor responde com a regra dele (_eh_gerente)
        document.getElementById('tab-history').hidden = !gerenteNoPainel();
        document.getElementById('mobileHistory').hidden = !gerenteNoPainel();
        document.getElementById('mobileHistory').disabled = !gerenteNoPainel();
        if (!gerenteNoPainel() && currentTab === 'history') showTab('overview');
        document.getElementById('btnSair').hidden = quem.usuario === 'local';
        if (!(await buscarRegistros())) { if (estadoConexao !== 'expirada') definirConexao('offline'); return; }
        modoServidor = true;
        definirConexao('compartilhado');
        buscarEstoque(true);
        if (currentTab === 'history') renderHistorico();
        document.querySelector('.results-hint').textContent =
            `✔ registra o que aconteceu no contato (você: ${usuarioAtual}${vendedorAtual ? `, fila de ${shortName(vendedorAtual)}` : ''}); o time todo vê. O lead volta para a fila na data combinada ou quando o cliente escrever.`;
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
        if (gerenteNoPainel()) {
            const uso = await fetch('/api/uso-tokens');
            if (uso.ok) { ultimoUso = await uso.json(); renderConsumo(ultimoUso); }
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
    const consultar = url => fetch(url, { signal: AbortSignal.timeout(10000) });
    const [a, b, m, iv, aj] = await Promise.all([consultar('/api/retomadas'), consultar('/api/vendas'), consultar('/api/metas'), consultar('/api/vendedores'), consultar('/api/ajustes')]);
    if (!a.ok || !b.ok) { definirConexao(a.status === 401 || b.status === 401 ? 'expirada' : 'offline'); return false; }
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
    if (currentTab !== 'leads') renderTab(currentTab);
    const aberto = document.getElementById('leadModal').style.display === 'flex';
    const c = aberto && D.conversas.find(x => x.id === modalLeadId);
    if (c && !document.getElementById('mVendaForm')) renderRegistrosFicha(c);
    if (atenderAberto()) atSincronizar();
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
    const checar = async () => {
        let st;
        let situacao;
        try {
            const r = await fetch('/api/status', { signal: AbortSignal.timeout(10000) });
            if (!r.ok) { definirConexao(r.status === 401 ? 'expirada' : 'offline'); return; }
            st = await r.json();
            if (!(await buscarRegistros())) return;
            definirConexao('compartilhado');
            situacao = renderEstadoAtualizacao(st);
        } catch (e) { definirConexao('offline'); return; }
        const {avisos, horario, falhou} = situacao;
        const concluido = horario ? new Date(horario) : null;
        if (st.em_andamento) {
            el.hidden = false; el.className = 'header-update';
            el.textContent = `⏳ Processando nova exportação (${(st.arquivos || []).length} arquivo(s))…`;
        } else if (concluido && concluido > CARREGADO_EM) {
            el.hidden = false; el.className = 'header-update ' + (falhou ? 'erro' : avisos.length ? 'aviso' : 'ok');
            el.innerHTML = falhou
                ? '⚠️ A atualização falhou. Abra Atualizações e pendências.'
                : `✅ Dados novos às ${esc(formatDate(horario.slice(0, 16)))}.${avisos.length ? ' Há pendências; confira em Atualizações.' : ''} <button type="button" class="btn-link" data-recarregar>Recarregar</button>`;
        } else if (avisos.length || falhou) {
            el.hidden = false; el.className = 'header-update ' + (falhou ? 'erro' : 'aviso');
            el.textContent = '⚠️ Há pendências na última atualização. Abra Atualizações e pendências.';
        } else {
            el.hidden = true;
        }
    };
    checar();
    if (!intervaloAtualizacao) intervaloAtualizacao = setInterval(checar, 60000);
}

async function postJSON(url, corpo) {
    exigirGravacaoDisponivel();
    let r;
    try {
        r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corpo), signal: AbortSignal.timeout(20000) });
    } catch (e) {
        definirConexao('offline');
        throw erroGravacaoIncerta();
    }
    let dados = {};
    try { dados = await r.json(); } catch (e) { throw erroGravacaoIncerta(); }
    if (!dados || typeof dados !== 'object' || Array.isArray(dados)) throw erroGravacaoIncerta();
    if (!r.ok) {
        if (r.status === 401) definirConexao('expirada');
        if (r.status >= 500) throw erroGravacaoIncerta();
        throw new Error(r.status === 401 ? 'Sua sessão terminou. Entre novamente; este envio foi recusado.' : dados.erro || `o servidor recusou (código ${r.status})`);
    }
    return dados;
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
    exigirGravacaoDisponivel();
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
        proximo_em: dados.proximo_em || null, obs: dados.obs || '', ultima_msg_iso: c.ultima_msg_iso });
    const novos = { ...retomadas };
    if (lista.length) novos[c.id] = lista; else delete novos[c.id];
    salvarLocal(RETOMADAS_STORAGE_KEY, novos);
    retomadas = novos;
}

async function gravarVenda(c, dados) {
    exigirGravacaoDisponivel();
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

function fmtReais(v) {
    return v == null ? '' : v.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL', minimumFractionDigits: v % 1 ? 2 : 0, maximumFractionDigits: 2 });
}

// "45.900", "45900", "R$ 45.900,00" e "45900,5" viram número
function parseValor(txt) {
    let t = String(txt).replace(/[^\d,.]/g, '');
    if (t.includes(',')) t = t.replace(/\./g, '').replace(',', '.');
    else if (/^\d{1,3}(\.\d{3})+$/.test(t)) t = t.replace(/\./g, '');
    const n = Number(t);
    return t && isFinite(n) && n > 0 && n < 1e7 ? n : null;
}

function camposVendaHTML(c, v = {}) {
    const vend = v.vendedor || c.vendedor_principal;
    const opcoes = VENDEDORES.includes(vend) ? VENDEDORES : [vend, ...VENDEDORES].filter(Boolean);
    return `
        <label class="campo campo-largo"><span>Moto vendida</span>
            <input type="text" name="moto" maxlength="120" required value="${esc(v.moto || sugestaoMoto(c))}"></label>
        <label class="campo"><span>Valor (R$)</span>
            <input type="text" name="valor" inputmode="decimal" placeholder="ex.: 45.900" value="${v.valor != null ? esc(String(v.valor).replace('.', ',')) : ''}"></label>
        <label class="campo"><span>Data da venda</span>
            <input type="date" name="data" required max="${hojeISO()}" value="${esc(v.data || (c._vendaRM && !c._vendaStatus && c._vendaRM.data) || hojeISO())}"></label>
        <label class="campo campo-largo"><span>Vendedor</span>
            <select name="vendedor">${opcoes.map(x => `<option value="${esc(x)}" ${x === vend ? 'selected' : ''}>${esc(shortName(x))}</option>`).join('')}</select></label>`;
}

function lerCamposVenda(box) {
    const g = n => (box.querySelector(`[name="${n}"]`)?.value || '').trim();
    if (!g('moto')) return { erro: 'Informe a moto vendida.' };
    if (!/^\d{4}-\d{2}-\d{2}$/.test(g('data'))) return { erro: 'Informe a data da venda.' };
    const valor = g('valor') ? parseValor(g('valor')) : null;
    if (g('valor') && valor == null) return { erro: 'Valor inválido. Use só números, ex.: 45900 ou 45.900,00.' };
    return { moto: g('moto'), valor, data: g('data'), vendedor: g('vendedor'), obs: g('obs') };
}

function historicoHTML(c, limite = 0) {
    const lista = [...(retomadas[c.id] || [])].reverse();
    if (!lista.length) return '<p class="empty-inline">Nenhuma retomada registrada ainda.</p>';
    const ativa = retomadaAtiva(c);
    const itens = (limite ? lista.slice(0, limite) : lista).map((r, i) => {
        const o = RESULTADOS[r.resultado] || { icone: '✔', label: r.resultado };
        return `<li class="${i === 0 && ativa ? '' : 'antigo'}">
            <span class="hist-resultado">${o.icone} ${esc(o.label)}</span>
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

function abrirRetomada(id) {
    if (retomadaSalvando) return mostrarAviso('Aguarde a confirmação do registro em andamento.');
    const c = D.conversas.find(x => x.id === id);
    if (!c) return;
    retomadaLeadId = id;
    document.getElementById('rTitulo').textContent = `Retomada — ${c.nome}`;
    document.getElementById('rSub').textContent = `${sugestaoMoto(c) || 'Moto não identificada'} • última mensagem ${c.ultima_msg || '—'} (${c.ultimo_autor === 'lead' ? 'do cliente' : 'do vendedor'})`;
    document.getElementById('rOpcoes').innerHTML = '<legend>O que aconteceu?</legend>' + Object.entries(RESULTADOS).map(([k, o]) => `
        <label class="retomada-opcao"><input type="radio" name="resultado" value="${k}"><span>${o.icone} ${esc(o.label)}</span></label>`).join('');
    document.getElementById('rObs').value = '';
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
    document.getElementById('retomadaModal').style.display = 'none';
    fecharDialogo('retomadaModal');
    retomadaLeadId = null;
}

function retomadaAberta() {
    return document.getElementById('retomadaModal').style.display === 'flex';
}

function aoEscolherResultado() {
    const k = document.querySelector('#rOpcoes input:checked')?.value;
    const o = RESULTADOS[k];
    if (!o) return;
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
    const obs = document.getElementById('rObs').value.trim();
    const liberar = bloquearGravacaoRetomada();
    const botao = document.getElementById('rSalvar');
    botao.textContent = 'Salvando…';
    let vendaSalva = false;
    try {
        if (venda) {
            await gravarVenda(c, { status: 'confirmada', ...venda });
            vendaSalva = true;
        }
        await gravarRetomada(c, { resultado: k, proximo_em: proximo, obs });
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
            <div class="venda-titulo">✅ Confirmar venda</div>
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
        box.innerHTML = `<div class="venda-titulo">✅ Venda lançada no RevendaMais</div>
            <p>${esc([rm.veiculo, rm.ano].filter(Boolean).join(' '))} • ${esc(formatDia(rm.data))}${rm.vendedor ? ` • ${esc(rm.vendedor)}` : ''}</p>
            <p class="venda-quem">Reconhecida pelo telefone do comprador, que é o desta conversa. Valor e pagamento ficam no RevendaMais.</p>
            <div class="form-acoes">
                <button type="button" class="btn-secondary" data-venda="editar">Registrar valor</button>
                <button type="button" class="btn-link" data-venda="negar">Não foi venda deste atendimento</button>
            </div>`;
    } else if (st === 'confirmada') {
        box.className = 'venda-box confirmada';
        box.innerHTML = `<div class="venda-titulo">✅ Venda confirmada</div>
            <p>${esc(v.moto)}${v.valor != null ? ` • <strong>${esc(fmtReais(v.valor))}</strong>` : ''} • ${esc(formatDia(v.data))}${v.vendedor ? ` • ${esc(shortName(v.vendedor))}` : ''}</p>
            <p class="venda-quem">Registrada por ${esc(v.por || '—')} em ${esc(formatDate(v.em))}${v.obs ? ` — ${esc(v.obs)}` : ''}</p>
            <div class="form-acoes">
                <button type="button" class="btn-secondary" data-venda="editar">Editar</button>
                <button type="button" class="btn-link" data-venda="desfazer">Desfazer confirmação</button>
            </div>`;
    } else if (st === 'negada') {
        box.className = 'venda-box negada';
        box.innerHTML = `<div class="venda-titulo">✗ Não comprou</div>
            <p class="venda-quem">Havia indicação de venda; ${esc(v.por || '—')} marcou que não houve, em ${esc(formatDate(v.em))}.</p>
            <div class="form-acoes">
                <button type="button" class="btn-secondary" data-venda="editar">Na verdade comprou</button>
                <button type="button" class="btn-link" data-venda="desfazer">Desfazer</button>
            </div>`;
    } else if (st === 'sugerida') {
        box.className = 'venda-box sugerida';
        box.innerHTML = `<div class="venda-titulo">🤔 A IA indica que este cliente comprou</div>
            <p>Confirme com moto, valor e data para contar como venda, ou marque que não comprou.</p>
            <div class="form-acoes">
                <button type="button" class="btn-export" data-venda="editar">✅ Confirmar venda</button>
                <button type="button" class="btn-secondary" data-venda="negar">✗ Não comprou</button>
            </div>`;
    } else if (c._vendaRM) {
        box.className = 'venda-box sugerida';
        box.innerHTML = `<div class="venda-titulo">🧾 O RevendaMais lançou a venda de uma ${esc(c._vendaRM.nome)} em ${esc(formatDia(c._vendaRM.data))}</div>
            <p>Este cliente negociava esse modelo perto da data. Se foi ele quem comprou, confirme com valor e vendedor; se não foi, marque para ele sair da lista.</p>
            <div class="form-acoes">
                <button type="button" class="btn-export" data-venda="editar">✅ Foi este cliente</button>
                <button type="button" class="btn-secondary" data-venda="negar">✗ Não foi este cliente</button>
            </div>`;
    } else {
        const antes = c.compra_rm && c.compra_rm.pos_venda
            ? `<p class="venda-quem">🧾 Este telefone já tinha comprado uma ${esc(c.compra_rm.veiculo || 'moto')} em ${esc(formatDia(c.compra_rm.data))} (RevendaMais), antes desta conversa.</p>` : '';
        box.className = 'venda-box';
        box.innerHTML = `<div class="venda-titulo">💰 Venda</div>${antes}
            <div class="venda-linha"><span>Fechou negócio com este cliente?</span>
                <button type="button" class="btn-action" data-venda="editar">✅ Confirmar venda</button></div>`;
    }
}

async function onVendaClick(e) {
    const b = e.target.closest('[data-venda]');
    const c = b && D.conversas.find(x => x.id === modalLeadId);
    if (!c) return;
    const acao = b.dataset.venda;
    if (acao === 'editar') return renderVendaFicha(c, true);
    if (acao === 'cancelar') return renderVendaFicha(c);
    if (acao === 'desfazer' && !confirm('Desfazer o registro de venda deste cliente?')) return;
    b.disabled = true;
    try {
        await gravarVenda(c, acao === 'negar' ? { status: 'negada' } : { status: null });
        aoMudarRegistros();
        renderVendaFicha(c);
    } catch (err) {
        alert(`Não foi possível salvar: ${err.message}.`);
        b.disabled = false;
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
    } catch (err) {
        erro.textContent = `Não foi possível salvar: ${err.message}.`;
        erro.hidden = false;
        botao.disabled = false;
    }
}

function initRegistros() {
    document.getElementById('rForm').addEventListener('submit', salvarRetomada);
    document.getElementById('rOpcoes').addEventListener('change', aoEscolherResultado);
    document.getElementById('rFechar').addEventListener('click', fecharRetomada);
    document.getElementById('rCancelar').addEventListener('click', fecharRetomada);
    document.getElementById('rDesfazer').addEventListener('click', desfazerRetomada);
    const modal = document.getElementById('retomadaModal');
    modal.addEventListener('click', e => { if (e.target === modal) fecharRetomada(); });
    document.getElementById('mRegistrar').addEventListener('click', () => abrirRetomada(modalLeadId));
    document.getElementById('mVenda').addEventListener('click', onVendaClick);
    document.getElementById('mVenda').addEventListener('submit', onVendaSubmit);
}

// ── Fila ──
function initOpportunities() {
    ['oppGrupo', 'oppPrioridade', 'oppJanela', 'oppOcultarFeitos'].forEach(id =>
        document.getElementById(id).addEventListener('change', () => { oppPage = 1; renderOpportunities(filaRows()); }));
    document.getElementById('oppBusca').addEventListener('input', debounce(() => { oppPage = 1; renderOpportunities(filaRows()); }, 250));
    document.getElementById('oppBody').addEventListener('click', e => {
        const b = e.target.closest('.opp-reg');
        if (b) return abrirRetomada(b.dataset.reg);
        onLeadActionClick(e);
    });
    document.getElementById('btnExportFila').addEventListener('click', exportarFila);
}

// Mesma ordem da tela; serve para distribuir a fila do dia por vendedor
function exportarFila() {
    const lista = ordenarFila(filtrarOportunidades(filaRows()));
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
    baixarCSV([headers.join(';'), ...linhas], `fila_follow_up_${D.meta.data_referencia_iso ? D.meta.data_referencia_iso.slice(0, 10) : 'mr_motos'}.csv`);
}

function ordenarFila(lista) {
    const ordem = new Map(lista.map(c => [c.id, ORDEM_CADENCIA[cadencia(c).estado]]));
    return lista.sort((a, b) =>
        (ordem.get(a.id) - ordem.get(b.id))
        || (PRIORITY_WEIGHT[a.prioridade] - PRIORITY_WEIGHT[b.prioridade])
        || (a.ultimo_autor === 'lead' ? 0 : 1) - (b.ultimo_autor === 'lead' ? 0 : 1)
        || (b.ultima_msg_iso || '').localeCompare(a.ultima_msg_iso || ''));
}

function baixarCSV(linhas, nome) {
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
            texto: `${o.icone} ${o.label}: retorno combinado ${atraso >= 1 ? `para ${formatDia(devido.proximo_em).slice(0, 5)} (atrasado ${atraso} dia(s))` : 'para hoje'}`,
        };
    }
    if (c.envio_falhou_iso) {
        return {
            estado: 'falhou', desde: new Date(c.envio_falhou_iso).getTime(),
            texto: `⚠️ Envio falhou em ${formatDate(c.envio_falhou_iso)}: o cliente não recebeu`
                + (c.ultimo_autor === 'lead' ? ` e espera há ${duracaoDesde(c.ult_msg_cliente_iso)}` : ''),
        };
    }
    if (c.ultimo_autor === 'lead' || !c.ult_msg_vendedor_iso) {
        const desde = c.ult_msg_cliente_iso || c.ultima_msg_iso;
        return { estado: 'responder', desde: desde ? new Date(desde).getTime() : null, texto: `⏳ cliente aguardando há ${duracaoDesde(desde)}` };
    }
    const toques = Math.max(1, c.toques_apos_cliente || 0);
    if (toques > CADENCIA_INTERVALO_DIAS.length) {
        return { estado: 'encerrada', desde: new Date(c.ultima_msg_iso).getTime(), texto: `✋ cadência encerrada (${toques - 1} follow-ups sem resposta)` };
    }
    const vence = new Date(c.ult_msg_vendedor_iso).getTime() + CADENCIA_INTERVALO_DIAS[toques - 1] * 86400000;
    const dias = (Date.now() - vence) / 86400000;
    const n = `${toques}º follow-up`;
    if (dias >= 1) return { estado: 'vencido', desde: vence, texto: `🔁 ${n} atrasado ${Math.floor(dias)} dia(s)` };
    if (dias >= 0) return { estado: 'hoje', desde: vence, texto: `🔁 ${n}: fazer hoje` };
    return { estado: 'futuro', desde: null, texto: `📅 ${n} em ${Math.ceil(-dias)} dia(s)` };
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
        return `💬 janela aberta: escreva livre até ${String(h.getHours()).padStart(2, '0')}:${String(h.getMinutes()).padStart(2, '0')}`;
    }
    return '📨 fora da janela de 24h: use template';
}

function duracaoDesde(iso) {
    if (!iso) return '—';
    const min = (Date.now() - new Date(iso).getTime()) / 60000;
    return min < 60 ? `${Math.max(1, Math.round(min))} min` : min < 2880 ? `${Math.round(min / 60)} h` : `${Math.round(min / 1440)} dias`;
}

function aplicarFiltroFila(grupo, prio) {
    document.getElementById('oppGrupo').value = grupo;
    if (prio) document.getElementById('oppPrioridade').value = prio;
    if (grupo !== 'retomados') document.getElementById('oppOcultarFeitos').checked = true;  // os cartões não contam retomados
    oppPage = 1;
    renderOpportunities(filaRows());
    // No celular os cartões empilham e empurram a lista para baixo: rola até ela
    const alvo = document.querySelector('#content-opportunities .results-bar');
    const topo = alvo.getBoundingClientRect().top;
    if (topo > window.innerHeight * 0.6) {
        const barra = document.querySelector('.sticky-bar');
        const fixa = getComputedStyle(barra).position === 'sticky' ? barra.offsetHeight : 0;
        window.scrollTo({ top: window.scrollY + topo - fixa - 12, behavior: 'smooth' });
    }
}

function lerFiltrosFila() {
    return {
        grupo: document.getElementById('oppGrupo').value,
        prios: document.getElementById('oppPrioridade').value.split(','),
        janela: document.getElementById('oppJanela').value,
        ocultar: document.getElementById('oppOcultarFeitos').checked,
        busca: document.getElementById('oppBusca').value.toLowerCase().trim(),
    };
}

// Os cartões chamam com filtros próprios: o número do cartão é sempre o tamanho da lista que ele abre
function filtrarOportunidades(R, f = lerFiltrosFila()) {
    const { grupo, prios, janela, ocultar, busca } = f;
    const casaBusca = c => !busca || `${c.nome} ${c.marca} ${c.modelo} ${c.proximo_passo} ${c.resumo}`.toLowerCase().includes(busca);
    // Listas especiais: ignoram prioridade e janela
    if (grupo === 'retomados') return R.filter(c => retomadaAtiva(c) && casaBusca(c));
    if (grupo === 'confirmar') return R.filter(c => vendaAConferir(c) && casaBusca(c));
    // Quem desistiu por falta da moto costuma ter prioridade baixa na IA ("nada a oferecer")
    if (grupo === 'estoque') return R.filter(c => perdeuPorFaltaTemAgora(c) && !(ocultar && isRetomado(c)) && casaBusca(c));
    if (grupo === 'chegou') return R.filter(c => querChegou(c) && !(ocultar && isRetomado(c)) && casaBusca(c));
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
    const f = lerFiltrosFila();
    const base = { ...f, ocultar: true, busca: '' };
    const conta = (grupo, prios = f.prios) => filtrarOportunidades(R, { ...base, grupo, prios }).length;
    const registradas = R.filter(c => retomadaAtiva(c));
    const agendadas = registradas.filter(c => isRetomado(c) && !RESULTADOS[retomadaAtiva(c).resultado]?.encerra).length;
    document.getElementById('oppPeriodoNota').hidden = !(G.de || G.ate);

    // Cada cartão aplica o filtro que reproduz exatamente o número dele; clicar de novo volta ao padrão
    const prioSel = f.prios.join(',');
    const ativo = (g, p) => f.grupo === g && (!p || prioSel === p);
    const filtro = (g, p) => () => ativo(g, p) ? aplicarFiltroFila('hoje', 'alta') : aplicarFiltroFila(g, p);
    document.getElementById('oppKpis').innerHTML = [
        kpi('🔥', fmt(conta('aguardando', ['alta'])), 'Aguardando resposta — alta', 'cliente escreveu por último', 'kpi-danger',
            null, filtro('aguardando', 'alta'), ativo('aguardando', 'alta')),
        kpi('⏳', fmt(conta('aguardando', ['media'])), 'Aguardando resposta — média', 'cliente escreveu por último', 'kpi-warning',
            null, filtro('aguardando', 'media'), ativo('aguardando', 'media')),
        kpi('🧊', fmt(conta('esfriando', ['alta'])), 'Esfriando — alta', 'vendedor falou por último e o cliente sumiu', 'kpi-cyan',
            null, filtro('esfriando', 'alta'), ativo('esfriando', 'alta')),
        kpi('🚫', fmt(conta('finreprovado')), 'Financiamento reprovado', 'gargalo "Financ. Reprovado" • qualquer prioridade', 'kpi-danger',
            null, filtro('finreprovado'), ativo('finreprovado')),
        kpi('🔁', fmt(conta('followups')), 'Follow-ups para hoje', `cadência D+1 a D+21 e retornos combinados • prioridade ${f.prios.map(p => PRIORITY_LABELS[p].toLowerCase()).join('/')}`, 'kpi-accent',
            null, filtro('followups'), ativo('followups')),
        kpi('📝', fmt(registradas.length), 'Retomadas registradas', `${fmt(agendadas)} com retorno marcado • ${modoServidor ? 'time todo' : 'neste navegador'}`, 'kpi-success',
            null, filtro('retomados'), ativo('retomados')),
        kpi('✅', fmt(conta('confirmar')), 'Vendas a confirmar', 'a IA ou o RevendaMais indicam venda e ninguém confirmou', 'kpi-warning',
            null, filtro('confirmar'), ativo('confirmar')),
    ].join('');
    bindKpiActions('oppKpis');

    const lista = ordenarFila(filtrarOportunidades(R, f));
    atualizarBotaoAtender(lista);   // é a mesma lista que o botão Atender abre

    document.getElementById('oppCount').textContent = `${fmt(lista.length)} oportunidade(s)`;
    const pages = Math.max(1, Math.ceil(lista.length / OPP_PAGE_SIZE));
    oppPage = Math.min(oppPage, pages);
    const slice = lista.slice((oppPage - 1) * OPP_PAGE_SIZE, oppPage * OPP_PAGE_SIZE);

    document.getElementById('oppBody').innerHTML = slice.length ? slice.map(c => {
        const r = retomadaAtiva(c);
        const novo = f.grupo === 'chegou' && c._estoque.find(chegouAgora);
        const naLoja = f.grupo === 'semanuncio' && c._semAnuncio[0];
        const est = f.grupo === 'confirmar' ? { estado: 'confirmar', texto: c._vendaStatus === 'sugerida' ? '🤔 A IA indica que comprou: confirme na ficha'
                : `🧾 O RevendaMais lançou a venda de uma ${c._vendaRM.nome} em ${formatDia(c._vendaRM.data)}: foi este cliente? Confira na ficha` }
            : novo ? { estado: 'hoje', texto: `🆕 Chegou ${novo.nome}${novo.preco_texto ? ' — ' + novo.preco_texto : ''} (há ${diasNoSite(novo)} dia(s))` }
            : naLoja ? { estado: 'hoje', texto: `📦 Chegou ${naLoja.nome}: na loja desde ${formatDia(naLoja.entrada)}, ainda sem anúncio` }
            : cadencia(c);
        const comDossie = dossieDoLead(c);
        const veiculo = [c.marca !== 'N/I' ? c.marca : '', c.modelo !== 'N/I' ? c.modelo : '', c.ano !== 'N/I' ? c.ano : ''].filter(Boolean).join(' ') || 'Moto não identificada';
        const botao = r
            ? `<button type="button" class="opp-reg feito" data-reg="${esc(c.id)}" title="${esc(descricaoRetomada(r) + ' — clique para registrar de novo')}" aria-label="Registrar nova retomada de ${esc(c.nome)}">${RESULTADOS[r.resultado]?.icone || '✔'}</button>`
            : `<button type="button" class="opp-reg" data-reg="${esc(c.id)}" title="Registrar retomada" aria-label="Registrar retomada de ${esc(c.nome)}">✔</button>`;
        return `<tr class="${isRetomado(c) ? 'row-done' : ''}" data-ficha="${esc(c.id)}" title="Clique para ver a Ficha Completa do Lead">
            <td>${botao}</td>
            <td><span class="badge badge-prio-${c.prioridade}">${PRIORITY_LABELS[c.prioridade]}</span></td>
            <td data-label="Cliente">
                <div><strong>${esc(c.nome)}</strong></div>
                <div class="cell-phone"><span>${esc(c.telefone)}</span>
                    <button type="button" class="btn-icon" data-action="copy" data-id="${esc(c.id)}" title="Copiar telefone" aria-label="Copiar o telefone de ${esc(c.nome)}">📋</button></div>
            </td>
            <td data-label="Moto / etapa"><div><strong>${esc(veiculo)}</strong></div>
                <span class="badge badge-funnel-${c.funil}">${FUNNEL_LABELS[c.funil]}</span>${tagEstoque(c)}</td>
            <td class="cell-date cadencia-${est.estado}" data-label="Situação / próximo toque">
                <div>${esc(est.texto)}</div>
                ${r ? `<div class="cell-sub cell-reg" title="${esc(descricaoRetomada(r))}">📝 ${esc(descricaoRetomada(r, true))}</div>` : ''}
                <div class="cell-sub">${esc(janela24h(c))}</div>
            </td>
            <td data-label="Vendedor">${esc(shortName(c.vendedor_principal))}${desligado(c.vendedor_principal) ? ' <span class="tag-mini tag-parada" title="Vendedor desligado: lead para outro vendedor assumir">desligado</span>' : ''}</td>
            <td class="cell-next" data-label="Próximo passo">${esc(c.proximo_passo || '—')}</td>
            <td class="cell-actions">
                <a class="btn-icon btn-chatguru" data-action="chatguru" data-id="${esc(c.id)}" href="${esc(chatguruUrl(c.id) || '#')}" target="_blank" rel="noopener" title="Abrir conversa no ChatGuru" aria-label="Abrir a conversa de ${esc(c.nome)} no ChatGuru">💬</a>
                <a class="btn-icon btn-whatsapp" href="${esc(whatsappUrl(c))}" target="_blank" rel="noopener" title="Abrir no WhatsApp" aria-label="Abrir ${esc(c.nome)} no WhatsApp">📱</a>
                ${mensagemSugerida(c) ? `<button type="button" class="btn-icon" data-action="msg" data-id="${esc(c.id)}" title="${esc('Copiar mensagem sugerida:\n' + mensagemSugerida(c))}" aria-label="Copiar a mensagem sugerida para ${esc(c.nome)}">✉️</button>` : ''}
                ${comDossie ? `<a class="btn-icon" href="${esc(linkDossiePdf(comDossie))}" target="_blank" rel="noopener" title="${esc('Abrir o dossiê aprovado (PDF) da ' + comDossie.nome)}" aria-label="${esc('Abrir o dossiê aprovado (PDF) da ' + comDossie.nome)}">📄</a>` : ''}
                <button type="button" class="btn-view-lead" data-ficha="${esc(c.id)}">Ficha</button>
            </td>
        </tr>`;
    }).join('') : '<tr><td colspan="8" class="empty">Nenhum cliente com estes filtros. Amplie o grupo, a prioridade ou a janela para conferir outras pendências.</td></tr>';

    renderPager('oppPagination', oppPage, pages, p => { oppPage = p; renderOpportunities(filaRows()); });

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
                backgroundColor: { alta: '#ef4444', media: '#f59e0b', baixa: '#64748b' }[p],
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
    R.forEach(c => (retomadas[c.id] || []).filter(noPeriodo).forEach(r => {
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
        : 'Nenhuma retomada registrada no período. Use o ✔ na fila (ou "Registrar retomada" na ficha) para anotar o resultado de cada contato.';
    renderDataTable('tblRetomadas', [
        { key: 'quem', label: 'Quem registrou' },
        { key: 'registros', label: 'Registros', num: true, fmt: fmt },
        { key: 'clientes', label: 'Clientes', num: true, fmt: fmt },
        { key: 'responderam', label: 'Responderam depois', num: true, fmt: v => v == null ? '—' : pctN(v), title: '% dos clientes retomados que mandaram mensagem depois do registro' },
        { key: 'avancos', label: 'Propostas / visitas', num: true, fmt: fmt },
        { key: 'perdidos', label: 'Perdidos', num: true, fmt: fmt },
        { key: 'vendas', label: 'Vendas depois', num: true, fmt: fmt, title: 'Clientes com venda confirmada com data igual ou posterior à retomada' },
    ], Object.values(por).map(linha), { sort: 'registros', footer: time.registros ? linha(time) : null });
}


// ═══════════════════════════════════════════════
// ATENDIMENTO (vendedores)
// ═══════════════════════════════════════════════

const T1R_FAIXAS = [
    { label: 'até 15 min', test: t => t != null && t <= 15, color: '#10b981' },
    { label: '15–60 min', test: t => t > 15 && t <= 60, color: '#84cc16' },
    { label: '1–4 h', test: t => t > 60 && t <= 240, color: '#f59e0b' },
    { label: '4–24 h', test: t => t > 240 && t <= 1440, color: '#f97316' },
    { label: 'mais de 24 h', test: t => t > 1440, color: '#ef4444' },
    { label: 'sem resposta', test: t => t == null, color: '#475569' },
];

function statsVendedor(rows, primeiras = rows) {
    const t = primeiras.map(c => c.tempo_1a_resposta).filter(x => x != null && x >= 0);
    const tUtil = primeiras.map(c => c.tempo_1a_resposta_util).filter(x => x != null && x >= 0);
    const notas = rows.map(c => c._nota).filter(x => x != null);
    const n = rows.length;
    return {
        leads: n,
        primeiras: primeiras.length,
        t1r: t.length ? median(t) : null,
        rapido: t.length ? t.filter(x => x <= 15).length / primeiras.length : 0,
        t1rUtil: tUtil.length ? median(tUtil) : null,
        naoSeguiu: rows.filter(c => c.gargalo_cod === 'VEND_NAO_SEGUIU').length / (n || 1),
        proposta: rows.filter(c => c._proposta).length / (n || 1),
        vendas: rows.filter(c => c._vendaStatus === 'confirmada').length,
        nota: notas.length ? notas.reduce((a, b) => a + b, 0) / notas.length : null,
    };
}

// ── Ranking dos vendedores pela nota da conversa ──
// Só entram conversas em que houve resposta humana (mensagem automática sai com o nome do vendedor e a
// IA dá nota 0). Quem tem poucas conversas avaliadas aparece, mas sem posição: uma conversa boa ou ruim
// não faz ninguém o melhor ou o pior do time.
const MIN_CONVERSAS_RANKING = 20;
const CRITERIOS_NOTA = [['score_cordialidade', 'Cordialidade'], ['score_proatividade', 'Proatividade'], ['score_clareza', 'Clareza']];
const MEDALHAS = ['🥇', '🥈', '🥉'];

function renderRankingNotas() {
    // Compara pessoas: ignora o filtro de vendedor (período, canal e tipo de negócio continuam valendo)
    const R = baseRows(G.de, G.ate, { semVendedor: true }).filter(c => c._nota != null && c.vendedor_principal !== 'Sem vendedor');
    const media = (rows, campo) => rows.reduce((s, c) => s + c[campo], 0) / rows.length;
    const por = {};
    R.forEach(c => (por[c.vendedor_principal] = por[c.vendedor_principal] || []).push(c));
    const linhas = Object.entries(por).filter(([vendedor]) => naEquipe(vendedor)).map(([vendedor, rows]) => ({
        vendedor, n: rows.length, nota: media(rows, '_nota'),
        ...Object.fromEntries(CRITERIOS_NOTA.map(([campo]) => [campo, media(rows, campo)])),
    }));
    // A média do time é a de quem está na loja: quem saiu não puxa o número para cima nem para baixo
    const atuais = R.filter(c => !desligado(c.vendedor_principal));
    const notaTime = atuais.length ? media(atuais, '_nota') : null;
    const ativos = linhas.filter(l => !desligado(l.vendedor));
    const ranqueados = ativos.filter(l => l.n >= MIN_CONVERSAS_RANKING).sort((a, b) => b.nota - a.nota || b.n - a.n);
    const fora = ativos.filter(l => l.n < MIN_CONVERSAS_RANKING).sort((a, b) => b.n - a.n);
    const saidos = linhas.filter(l => desligado(l.vendedor)).sort((a, b) => b.n - a.n);

    document.getElementById('rankingInfo').textContent = R.length
        ? `Média das notas da IA (0–10) das conversas da carteira atual, para cordialidade, proatividade e clareza. A nota inclui todos os participantes e não isola desempenho individual. `
          + `Entra na posição quem tem ${MIN_CONVERSAS_RANKING} ou mais conversas avaliadas no período; os demais ficam abaixo, sem posição. `
          + 'Vale o período, o canal e o tipo de negócio escolhidos no topo (o filtro de vendedor não se aplica: aqui todos se comparam).'
          + (saidos.length ? ' Quem saiu da loja aparece no fim, sem posição, e não entra na média do time.' : '')
        : 'Nenhuma conversa com resposta do vendedor neste filtro.';

    const cor = v => v >= 7 ? 'cell-good' : v < 5 ? 'cell-bad' : '';
    const nota1 = v => v == null ? '—' : v.toFixed(1).replace('.', ',');
    const diff = l => {
        if (notaTime == null || desligado(l.vendedor)) return '—';
        const d = l.nota - notaTime;
        return Math.abs(d) < 0.05 ? '=' : `${d > 0 ? '▲' : '▼'} ${nota1(Math.abs(d))}`;
    };
    const linha = (l, pos) => `<tr class="clickable ${pos ? '' : 'rank-fora'} ${l.vendedor === vendedorAtual ? 'rank-voce' : ''}" data-vendedor="${esc(l.vendedor)}"
            title="Ver os atendimentos de ${esc(shortName(l.vendedor))}">
        <td class="rank-pos">${pos ? (MEDALHAS[pos - 1] || pos + 'º') : '—'}</td>
        <td><strong>${esc(shortName(l.vendedor))}</strong>${l.vendedor === vendedorAtual ? ' <span class="tag-mini tag-novo">você</span>' : ''}${desligado(l.vendedor) ? ' <span class="tag-mini tag-parada">desligado</span>' : ''}
            ${pos ? '' : `<div class="cell-sub">${desligado(l.vendedor) ? 'ex-vendedor, fora do ranking' : `amostra pequena: menos de ${MIN_CONVERSAS_RANKING} conversas`}</div>`}</td>
        <td class="num ${cor(l.nota)}"><div class="rank-nota"><strong>${nota1(l.nota)}</strong>
            <span class="rank-barra"><i style="width:${Math.max(0, Math.min(100, l.nota * 10))}%"></i></span></div></td>
        ${CRITERIOS_NOTA.map(([campo]) => `<td class="num ${cor(l[campo])}">${nota1(l[campo])}</td>`).join('')}
        <td class="num" title="Conversas em que o vendedor respondeu e a IA avaliou">${fmt(l.n)}</td>
        <td class="num" title="Diferença para a média do time (${nota1(notaTime)})">${diff(l)}</td>
    </tr>`;
    document.getElementById('tblRanking').innerHTML = linhas.length
        ? `<thead><tr><th>#</th><th>Vendedor</th><th class="num">Nota</th>${CRITERIOS_NOTA.map(([, nome]) => `<th class="num">${nome}</th>`).join('')}
            <th class="num">Conversas avaliadas</th><th class="num" title="Diferença para a média do time">vs. time</th></tr></thead>
           <tbody>${ranqueados.map((l, i) => linha(l, i + 1)).join('')}${fora.map(l => linha(l, 0)).join('')}${saidos.map(l => linha(l, 0)).join('')}</tbody>
           <tfoot><tr><td></td><td>Média do time</td><td class="num">${nota1(notaTime)}</td>
            ${CRITERIOS_NOTA.map(([campo]) => `<td class="num">${atuais.length ? nota1(media(atuais, campo)) : '—'}</td>`).join('')}<td class="num">${fmt(atuais.length)}</td><td></td></tr></tfoot>`
        : '<tbody><tr><td class="empty">Sem dados no filtro atual.</td></tr></tbody>';
    document.getElementById('tblRanking').onclick = e => {
        const tr = e.target.closest('tr[data-vendedor]');
        if (tr) {
            G.vendedor = tr.dataset.vendedor;
            onGlobalChange();
            drillTo(`atendimentos de ${shortName(G.vendedor)}`, c => c.vendedor_principal === tr.dataset.vendedor);
        }
    };
    renderGerenciarVendedores();
}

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
    document.getElementById('gerenciarResumo').textContent = `⚙️ Vendedores na loja${nDesligados ? ` (${nDesligados} desligado${nDesligados > 1 ? 's' : ''})` : ''}`;
    const quando = v => {
        if (!ultima[v]) return '—';
        const d = diasEntre(ultima[v].slice(0, 10), hojeISO());
        return `${formatDia(ultima[v])} · ${d <= 0 ? 'hoje' : d === 1 ? 'há 1 dia' : `há ${d} dias`}`;
    };
    const etiqueta = v => {
        const i = vendedoresInativos[v];
        return i ? ` <span class="tag-mini tag-parada" title="${esc(`Desligado em ${formatDia(i.desde)}${i.por ? ' por ' + i.por : ''}`)}">desligado</span>` : '';
    };
    document.getElementById('tblGerenciar').innerHTML = `<thead><tr><th>Vendedor</th><th class="num">Conversas</th><th>Última conversa</th>
        <th title="Desmarque quando o vendedor sair da loja">Está na loja</th></tr></thead><tbody>${nomes.map(v => `<tr class="${desligado(v) ? 'rank-fora' : ''}">
        <td><strong>${esc(shortName(v))}</strong>${etiqueta(v)}</td>
        <td class="num">${fmt(total[v] || 0)}</td><td>${esc(quando(v))}</td>
        <td><input type="checkbox" data-vendedor-ativo="${esc(v)}" ${desligado(v) ? '' : 'checked'} ${pode ? '' : 'disabled'}
            aria-label="${esc(shortName(v))} está na loja"></td></tr>`).join('')}</tbody>`;
    document.getElementById('gerenciarNota').textContent = pode
        ? 'Desligar tira a pessoa do ranking, do placar e dos gráficos do time. As conversas continuam nos números da loja e os leads dela seguem na fila para outro vendedor assumir. Dá para religar a qualquer momento.'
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
        exigirGravacaoDisponivel();
        if (modoServidor) {
            const r = await postJSON('/api/vendedores', { vendedor, ativo });
            if (!r.inativos || typeof r.inativos !== 'object' || Array.isArray(r.inativos)
                || !Array.isArray(r.logins_ligados)) throw erroGravacaoIncerta();
            vendedoresInativos = r.inativos;
            assinaturaRegistros = '';   // a próxima consulta ao servidor não estranha a lista nova
            if (r.logins_ligados.length) {
                aviso.textContent = `${shortName(vendedor)} continua com login de acesso ao painel (${r.logins_ligados.join(', ')}). `
                    + 'Para tirar o acesso, no computador do servidor: ' + r.logins_ligados.map(n => `python servidor.py --remover-usuario ${n}`).join('  ·  ');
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
        alert(`Não foi possível ${ativo ? 'religar' : 'desligar'} ${shortName(vendedor)}: ${err.message}.`);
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

// ── Metas do mês (vendas): valem para o mês corrente, independente do período do topo ──
// Oculto por enquanto: troque para true para o cartão voltar (dados e API de metas seguem funcionando)
const MOSTRAR_METAS = false;
let editandoMetas = false;
const podeEditarMetas = () => !modoServidor || gerenteNoPainel();   // vendedor comum só vê

function mesAtual() {
    return hojeISO().slice(0, 7);
}

// Vendas do mês por vendedor: confirmadas (pela data da venda) e as indicadas pela IA ainda sem conferência
function vendasDoMes(mes) {
    const out = [];
    D.conversas.forEach(c => {
        const v = vendaConfirmada(c);
        if (v) {
            if ((v.data || '').startsWith(mes)) out.push({ vendedor: v.vendedor || c.vendedor_principal, confirmada: true });
        } else if (c._vendaStatus === 'sugerida' && (c.ultima_msg_iso || '').startsWith(mes)) {
            out.push({ vendedor: c.vendedor_principal, confirmada: false });
        }
    });
    return out;
}

function renderMetas() {
    const mes = mesAtual();
    const m = metas[mes] || {};
    const metaV = m.vendedores || {};
    const doMes = vendasDoMes(mes);
    const dia = +hojeISO().slice(8, 10);
    const diasMes = new Date(+mes.slice(0, 4), +mes.slice(5, 7), 0).getDate();
    const ritmo = n => Math.round(n / Math.max(1, dia) * diasMes);
    const nomes = [...new Set([...VENDEDORES, ...Object.keys(metaV)])].filter(naEquipe);
    const linha = (nome, meta, lista) => {
        const conf = lista.filter(x => x.confirmada).length, ia = lista.length - conf;
        return { nome, meta, conf, ia, ritmo: ritmo(conf), pct: meta ? conf / meta : null };
    };
    const linhas = nomes.map(n => linha(n, metaV[n] ?? null, doMes.filter(x => x.vendedor === n)));
    const loja = linha('Loja', m.loja ?? null, doMes);
    const nomeMes = new Date(+mes.slice(0, 4), +mes.slice(5, 7) - 1, 1).toLocaleDateString('pt-BR', { month: 'long', year: 'numeric' });
    document.getElementById('metasTitulo').textContent = `Metas do mês — ${nomeMes}`;
    document.getElementById('metasInfo').textContent = (m.loja || Object.keys(metaV).length
        ? `Dia ${dia} de ${diasMes}. Meta e ritmo usam apenas vendas confirmadas pelo time. Indicações da IA aparecem separadas para conferência.`
        : 'Nenhuma meta definida para este mês.')
        + (podeEditarMetas() ? '' : ' Só o gerente (login sem vendedor ligado) altera as metas.')
        + (m.por ? ` Definidas por ${m.por} em ${formatDate(m.em)}.` : '');
    document.getElementById('metasAcoes').innerHTML = !podeEditarMetas() ? ''
        : editandoMetas ? '<button type="button" class="btn-export" data-metas="salvar">Salvar metas</button> <button type="button" class="btn-secondary" data-metas="cancelar">Cancelar</button>'
        : '<button type="button" class="btn-secondary" data-metas="editar">✏️ Definir metas</button>';
    const campoMeta = (nome, valor) => editandoMetas
        ? `<input type="number" min="0" max="10000" step="1" class="meta-input" data-nome="${esc(nome)}" value="${valor ?? ''}" aria-label="Meta de ${esc(shortName(nome))}">`
        : (valor == null ? '—' : fmt(valor));
    const tr = (l, rotulo) => `<tr><td>${esc(rotulo)}</td><td class="num">${campoMeta(l.nome, l.meta)}</td>
        <td class="num">${fmt(l.conf)}</td><td class="num">${l.ia ? '+ ' + fmt(l.ia) : '—'}</td>
        <td class="num ${l.meta && l.ritmo >= l.meta ? 'cell-good' : l.meta ? 'cell-bad' : ''}">${fmt(l.ritmo)}</td>
        <td class="num">${l.pct == null ? '—' : pctN(l.pct)}</td></tr>`;
    document.getElementById('tblMetas').innerHTML = `<thead><tr><th>Vendedor</th><th class="num">Meta</th><th class="num">Confirmadas</th>
        <th class="num" title="Indicadas pela IA e ainda não conferidas">Só pela IA</th><th class="num" title="Projeção para o fim do mês no ritmo atual">Ritmo</th>
        <th class="num">% da meta</th></tr></thead><tbody>${linhas.map(l => tr(l, shortName(l.nome))).join('')}</tbody>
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
    const corpo = { mes: mesAtual(), loja, vendedores };
    b.disabled = true;
    try {
        exigirGravacaoDisponivel();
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
        renderMetas();
    } catch (err) {
        alert(`Não foi possível salvar as metas: ${err.message}.`);
        b.disabled = false;
    }
}

function renderSellers(R) {
    document.getElementById('cardMetas').hidden = !MOSTRAR_METAS;
    if (MOSTRAR_METAS && !editandoMetas) renderMetas();
    renderRankingNotas();
    // Quem saiu da loja fica de fora (a menos que a pessoa peça para ver): placar, boas práticas, roteiro e gráficos
    const vendedores = [...new Set(R.flatMap(c => [c.vendedor_principal, c.primeiro_responsavel]).filter(naEquipe))].sort();
    // "Quentes esperando" é a pendência de hoje: conta como a fila, sem o período
    const quentes = quentesAguardando();
    const linhas = vendedores.map(v => ({ vendedor: v, ...statsVendedor(R.filter(c => c.vendedor_principal === v), R.filter(c => c.primeiro_responsavel === v)),
        quentes: quentes.filter(c => c.vendedor_principal === v).length }));
    const time = { ...statsVendedor(R.filter(c => naEquipe(c.vendedor_principal))),
        quentes: quentes.filter(c => naEquipe(c.vendedor_principal)).length };

    renderDataTable('tblVendedores', [
        { key: 'vendedor', label: 'Vendedor', html: r => esc(shortName(r.vendedor)) + (desligado(r.vendedor) ? ' <span class="tag-mini tag-parada">desligado</span>' : '') },
        { key: 'leads', label: 'Leads', num: true, fmt: fmt, title: 'Carteira atual: responsável definido pelo gerente ou último atendimento humano entregue' },
        { key: 't1r', label: '1ª resposta (mediana)', num: true, fmt: v => v == null ? '—' : formatMinutes(v), bad: v => v != null && v > 60, good: v => v != null && v <= 15, title: 'Tempo corrido entre a 1ª mensagem do cliente e a 1ª resposta humana do vendedor (mensagens automáticas e com erro não contam)' },
        { key: 'rapido', label: 'Resp. ≤ 15 min', num: true, html: r => pctComN(r.rapido, r.primeiras), good: v => v >= 0.5, title: '% dos atendimentos iniciados por esse vendedor respondidos em até 15 minutos' },
        { key: 't1rUtil', label: '1ª resposta (horário útil)', num: true, fmt: v => v == null ? '—' : formatMinutes(v), bad: v => v != null && v > 30, good: v => v != null && v <= 10, title: 'Mediana contando só o tempo dentro do horário comercial: lead das 22h respondido às 8h05 conta 5 min. É a comparação justa entre vendedores.' },
        { key: 'naoSeguiu', label: 'Não deu seguimento', num: true, html: r => pctComN(r.naoSeguiu, r.leads), bad: v => v > time.naoSeguiu * 1.3, title: '% dos leads em que a IA apontou que o vendedor abandonou a conversa' },
        { key: 'proposta', label: 'Chegou a proposta', num: true, html: r => pctComN(r.proposta, r.leads), good: v => v > time.proposta * 1.15, title: '% dos leads que receberam valor/condição ou foram além (entre parênteses, quantos leads)' },
        { key: 'vendas', label: 'Vendas', num: true, fmt: fmt },
        { key: 'nota', label: 'Nota da conversa', num: true, fmt: v => v == null ? '—' : v.toFixed(1), bad: v => v != null && v < 5, good: v => v != null && v >= 7, title: 'Média de cordialidade, proatividade e clareza (IA, 0–10)' },
        { key: 'quentes', label: '🔥 Quentes esperando', num: true, fmt: fmt, bad: v => v >= 5, title: 'Prioridade alta com o cliente aguardando resposta há até 30 dias, fora os já retomados (independe do período escolhido)' },
    ], linhas, {
        sort: 'leads',
        onRow: r => drillTo(`atendimentos de ${shortName(r.vendedor)}`, c => c.vendedor_principal === r.vendedor),
        footer: { vendedor: mostrarInativos ? 'Time (com desligados)' : 'Time', ...time },
    });

    renderPraticas(R, vendedores);
    renderRoteiro(R, vendedores);
    renderObjecoes(R);

    mkChart('chartT1RBuckets', {
        type: 'bar',
        data: {
            labels: vendedores.map(shortName),
            datasets: T1R_FAIXAS.map(f => ({
                label: f.label,
                data: vendedores.map(v => {
                    const rows = R.filter(c => c.primeiro_responsavel === v);
                    return Math.round(rows.filter(c => f.test(c.tempo_1a_resposta)).length / (rows.length || 1) * 1000) / 10;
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

    const media = (rows, k) => { const a = rows.filter(c => c._respondeu).map(c => c[k]); return a.length ? +(a.reduce((x, y) => x + y, 0) / a.length).toFixed(1) : 0; };
    mkChart('chartQualidade', {
        type: 'bar',
        data: {
            labels: vendedores.map(shortName),
            datasets: [
                ['score_cordialidade', 'Cordialidade', '#10b981'],
                ['score_proatividade', 'Proatividade', '#6366f1'],
                ['score_clareza', 'Clareza', '#06b6d4'],
            ].map(([k, label, color]) => ({
                label, backgroundColor: color, borderRadius: 3,
                data: vendedores.map(v => media(R.filter(c => c.vendedor_principal === v), k)),
            })),
        },
        options: { responsive: true, indexAxis: 'y', plugins: { legend: { position: 'top' } }, scales: { x: { beginAtZero: true, max: 10 } } },
    });

    // Pontos de atenção: onde o vendedor falhou em leads que valiam a pena
    const atencao = R.filter(c => naEquipe(c.vendedor_principal) && c.msgs_vendedor > 0 && c.comentario_atendimento
            && (c.gargalo_cod === 'VEND_NAO_SEGUIU' || c.score_proatividade <= 3)
            && (c.prioridade === 'alta' || c.prioridade === 'media'))
        .sort((a, b) => (PRIORITY_WEIGHT[a.prioridade] - PRIORITY_WEIGHT[b.prioridade]) || (b.ultima_msg_iso || '').localeCompare(a.ultima_msg_iso || ''))
        .slice(0, 24);
    const box = document.getElementById('attentionList');
    box.innerHTML = atencao.length ? atencao.map(c => `
        <button type="button" class="attention-item" data-ficha="${esc(c.id)}">
            <div class="attention-head">
                <strong>${esc(shortName(c.vendedor_principal))}</strong>
                <span class="badge badge-prio-${c.prioridade}">${PRIORITY_LABELS[c.prioridade]}</span>
                <span class="cell-sub">${esc(formatDate(c.ultima_msg_iso))}</span>
            </div>
            <div class="attention-lead">${esc(c.nome)} — ${esc([c.marca !== 'N/I' ? c.marca : '', c.modelo !== 'N/I' ? c.modelo : ''].join(' ').trim() || 'moto não identificada')}</div>
            <div class="attention-text">${esc(c.comentario_atendimento)}</div>
        </button>`).join('') : '<p class="empty">Nenhum ponto de atenção no filtro atual.</p>';
}


// Percentual com o tamanho da amostra: "72% (18)" — evita tirar conclusão de 3 conversas
function pctComN(v, n) {
    return v == null ? '—' : `${pctN(v)} <small class="amostra">(${fmt(n)})</small>`;
}

// O que o vendedor fez em cada conversa, segundo a IA (v3). Só conta onde o item se aplica
function renderRoteiro(R, vendedores) {
    const com = R.filter(c => c.roteiro);
    const stats = rows => {
        const out = { n: rows.length };
        ROTEIRO.forEach(([k]) => {
            const aplica = rows.filter(c => c.roteiro[k] != null);
            out[k] = aplica.length ? aplica.filter(c => c.roteiro[k] === 1).length / aplica.length : null;
            out[k + '_n'] = aplica.length;
        });
        return out;
    };
    const time = stats(com.filter(c => naEquipe(c.vendedor_principal)));
    const linhas = vendedores.map(v => ({ vendedor: v, ...stats(com.filter(c => c.vendedor_principal === v)) })).filter(l => l.n);
    document.getElementById('roteiroInfo').textContent = com.length
        ? `A IA confere em cada conversa se o vendedor fez cada passo (só conta onde ele se aplica; entre parênteses, em quantas conversas). ${fmt(com.length)} de ${fmt(R.length)} conversas do filtro já têm essa análise. Verde/vermelho: bem acima/abaixo do time. Clique no vendedor para ver as conversas.`
        : 'Aparece quando a IA reclassificar as conversas com a versão nova (v3).';
    renderDataTable('tblRoteiro', [
        { key: 'vendedor', label: 'Vendedor', fmt: shortName },
        { key: 'n', label: 'Conversas', num: true, fmt: fmt },
        ...ROTEIRO.map(([k, label]) => ({
            key: k, label, num: true, html: r => pctComN(r[k], r[k + '_n']),
            good: v => v != null && time[k] != null && v >= time[k] * 1.15, bad: v => v != null && time[k] != null && v <= time[k] * 0.85,
        })),
    ], linhas, {
        sort: 'n',
        onRow: r => drillTo(`conversas de ${shortName(r.vendedor)} com roteiro avaliado`, c => c.vendedor_principal === r.vendedor && !!c.roteiro),
        footer: com.length ? { vendedor: 'Time', ...time } : null,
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
        const porVend = contar(rows, c => c.vendedor_principal).filter(([v, q]) => q >= 3 && v !== 'Sem vendedor')
            .map(([v, q]) => [v, rows.filter(c => c.vendedor_principal === v && c.objecao_ok).length / q, q]).sort((a, b) => b[1] - a[1]);
        return { k, objecao: OBJECAO_LABELS[k] || k, vezes: n, ok, taxa: ok / n,
                 melhor: porVend.length ? `${shortName(porVend[0][0])} — ${pctN(porVend[0][1])} de ${porVend[0][2]}` : '—' };
    });
    document.getElementById('objecoesInfo').textContent = com.length
        ? '"Contornada" = depois da resposta do vendedor, o cliente seguiu (pediu proposta, simulação, visita, fez contraproposta ou fechou). Abaixo, respostas reais da loja para a objeção escolhida, primeiro as que funcionaram: material de treino.'
        : 'Aparece quando a IA reclassificar as conversas com a versão nova (v3).';
    renderDataTable('tblObjecoes', [
        { key: 'objecao', label: 'Objeção do cliente' },
        { key: 'vezes', label: 'Conversas', num: true, fmt: fmt },
        { key: 'taxa', label: 'Contornadas', num: true, html: r => pctComN(r.taxa, r.vezes) },
        { key: 'melhor', label: 'Quem mais contorna (3+ conversas)' },
    ], linhas, { sort: 'vezes', onRow: r => { sel.value = r.k; renderRespostas(com); } });
    renderRespostas(com);
}

function renderRespostas(com) {
    const k = document.getElementById('objecaoSel').value;
    const exemplos = com.filter(c => c.objecao === k && c.resposta_objecao)
        .sort((a, b) => (b.objecao_ok - a.objecao_ok) || (STAGE_IDX[b.funil] - STAGE_IDX[a.funil])).slice(0, 8);
    document.getElementById('respostasLista').innerHTML = exemplos.map(c => `
        <button type="button" class="resposta-item ${c.objecao_ok ? 'ok' : ''}" data-ficha="${esc(c.id)}">
            <span class="resposta-texto">“${esc(c.resposta_objecao)}”</span>
            <span class="resposta-meta">${esc(shortName(c.vendedor_principal))} • ${esc(c.nome)} • chegou a ${esc(FUNNEL_LABELS[c.funil] || c.funil)}
                • ${c.objecao_ok ? '✅ cliente seguiu' : '✗ cliente parou'}</span>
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

    const linhas = vendedores.map(v => ({ vendedor: v, ...statsPraticas(R.filter(c => c.vendedor_principal === v)) }));
    const time = statsPraticas(R.filter(c => naEquipe(c.vendedor_principal)));
    const acima = k => v => v != null && time[k] != null && v >= time[k] * 1.15;
    const abaixo = k => v => v != null && time[k] != null && v <= time[k] * 0.85;
    renderDataTable('tblPraticas', [
        { key: 'vendedor', label: 'Vendedor', fmt: shortName },
        { key: 'rapido', label: 'Respondeu em até 5 min', num: true, fmt: pctN, good: acima('rapido'), bad: abaixo('rapido'), title: '% dos leads com 1ª resposta humana em até 5 min de horário útil' },
        { key: 'midia', label: 'Mandou foto/vídeo/áudio', num: true, fmt: pctN, good: acima('midia'), bad: abaixo('midia'), title: '% das conversas atendidas em que o vendedor mandou foto, vídeo ou áudio (não conta mensagem automática)' },
        { key: 'pagto', label: 'Descobriu o pagamento', num: true, fmt: pctN, good: acima('pagto'), bad: abaixo('pagto'), title: '% dos compradores atendidos em que ficou claro como vão pagar (financiamento, à vista, troca…)' },
        { key: 'followup', label: 'Fez follow-up quando o cliente sumiu', num: true, fmt: pctN, good: acima('followup'), bad: abaixo('followup'), title: 'Leads alta/média em que o vendedor falou por último há 2+ dias: % em que ele voltou a escrever em outro dia' },
        { key: 'sumiram', label: 'Clientes que sumiram', num: true, fmt: fmt, title: 'Leads alta/média parados há 2+ dias com o vendedor tendo falado por último' },
        { key: 'reatResp', label: 'Retomadas com resposta', num: true, fmt: pctN, title: '% dos templates de retomada (após 20h+ de silêncio) que o cliente respondeu' },
    ], linhas, {
        sort: 'sumiram',
        onRow: r => drillTo(`clientes que sumiram — ${shortName(r.vendedor)}`, c => c.vendedor_principal === r.vendedor && sumiuAposVendedor(c) && (c.toques_apos_cliente || 0) < 2),
        footer: { vendedor: 'Time', ...time },
    });
}


// ═══════════════════════════════════════════════
// MOTOS
// ═══════════════════════════════════════════════

function modeloDeRM(v) {
    if (!v) return null;
    const pedacos = v._pedacos || pedacosModelo(v.veiculo);
    for (const [k, mod] of Object.entries(MODELOS)) {
        if (k.length < 3 || !/[A-Z]/.test(k)) continue;
        if (v.marca && mod.marca && modeloKey(mod.marca) !== v.marca) continue;
        const partesK = pedacosModelo(k);
        if (partesK.size > 0 && [...partesK].every(p => pedacos.has(p))) return k;
    }
    return null;
}

function agruparModelos(R) {
    const g = {};
    const novo = k => ({ key: k, leads: 0, proposta: 0, vendas: 0, estoque: 0, finRep: 0, abertos: 0, cats: {}, vendasRM: 0, devolucoesRM: 0 });
    R.forEach(c => {
        if (!c._mk) return;
        const m = g[c._mk] = g[c._mk] || novo(c._mk);
        m.leads++;
        if (c._proposta) m.proposta++;
        if (c._vendaStatus === 'confirmada') m.vendas++;
        if (c.gargalo_cod === 'SEM_ESTOQUE') m.estoque++;
        if (c.gargalo_cod === 'FIN_REPROVADO') m.finRep++;
        if (c._desfecho === 'aberto') m.abertos++;
        m.cats[c.categoria] = (m.cats[c.categoria] || 0) + 1;
    });
    if (!escopoCarteira) {
        const filtraData = item => (!G.de || item.data >= G.de) && (!G.ate || item.data <= G.ate);
        const contar = (lista, campo) => lista.filter(filtraData).forEach(v => {
            const k = v._mk || (v._mk = modeloDeRM(v));
            if (k) (g[k] = g[k] || novo(k))[campo]++;
        });
        contar(VENDAS_RM, 'vendasRM');
        contar(DEVOLUCOES_RM, 'devolucoesRM');
    }
    return Object.values(g).map(m => ({
        ...m,
        nome: nomeModelo(m.key, false),
        marca: MODELOS[m.key]?.marca || '—',
        categoria: Object.entries(m.cats).filter(([k]) => k !== 'Não identificada').sort((a, b) => b[1] - a[1])[0]?.[0] || '—',
        taxa: m.leads ? m.proposta / m.leads : 0,
    }));
}

function initProductsControls() {
    document.getElementById('modelBusca').addEventListener('input', debounce(() => renderModelTable(baseRows()), 200));
    document.getElementById('modelMin').addEventListener('change', () => renderModelTable(baseRows()));
    document.getElementById('estoqueFiltro').addEventListener('change', () => renderEstoque(baseRows()));
    document.getElementById('giroPor').addEventListener('change', () => renderGiro(baseRows()));
    document.getElementById('objecaoSel').addEventListener('change', () => renderRespostas(baseRows().filter(c => c.objecao)));
    document.getElementById('metasAcoes').addEventListener('click', onMetasClick);
    document.getElementById('tblGerenciar').addEventListener('change', onGerenciarChange);
    document.getElementById('mostrarInativos').addEventListener('change', onMostrarInativos);
}

function renderEstoque(R) {
    const info = document.getElementById('estoqueInfo');
    if (!ESTOQUE.length) {
        info.textContent = 'Estoque ainda não lido. Rode o atualizar.py (ele lê mrmotos.com.br/produtos).';
        ['tblEstoque', 'tblSaidas', 'tblGiro', 'estoqueKpis'].forEach(id => { document.getElementById(id).innerHTML = ''; });
        return;
    }
    renderRadarEstoque();
    const aberto = c => !c._fechado && (c.prioridade === 'alta' || c.prioridade === 'media') && c._diasParado != null && c._diasParado <= 60;
    const filtro = document.getElementById('estoqueFiltro').value;
    const passa = {
        demanda: l => l.total > 0, todas: () => true, paradas: l => motoParada(l.it),
        reduzidas: l => l.reducao > 0, chegaram: l => chegouAgora(l.it),
    }[filtro] || (() => true);
    const linhas = ESTOQUE.map(it => {
        const leads = R.filter(c => c._estoque.includes(it));
        return {
            it, nome: it.nome, preco: it.preco, ano: it.ano_modelo, dias: diasNaLoja(it), reducao: reducaoPreco(it),
            km: it.km, procura30: it._procura30 || 0,
            perdidos: leads.filter(c => c.gargalo_cod === 'SEM_ESTOQUE' && !c._venda).length,
            abertos: leads.filter(aberto).length,
            total: leads.length,
        };
    }).filter(passa);
    const perdidosTotal = R.filter(perdeuPorFaltaTemAgora).length;
    const inicio = D.estoque.inicio_historico;
    info.textContent = `${ESTOQUE.length} motos no site (lido em ${formatDate(D.estoque.lido_em)}). `
        + `${fmt(perdidosTotal)} leads que desistiram por falta da moto podem ser chamados agora: ela está no estoque. `
        + (inicio ? `Idade contada desde ${formatDia(inicio)}, quando o painel começou a guardar o histórico ("≥" = já estava lá). ` : '')
        + 'Clique numa moto para ver quem procurou.';
    renderDataTable('tblEstoque', [
        { key: 'nome', label: 'Moto', html: l => `<a href="${esc(l.it.url)}" target="_blank" rel="noopener">${esc(l.nome)} ↗</a>`
            + (chegouAgora(l.it) ? ' <span class="tag-mini tag-novo">🆕 chegou</span>' : '')
            + (motoParada(l.it) ? ' <span class="tag-mini tag-parada">🧊 parada</span>' : '') },
        { key: 'preco', label: 'Preço', num: true, html: l => `<div>${l.preco == null ? '—' : 'R$ ' + fmt(Math.round(l.preco))}</div>`
            + (l.reducao ? `<div class="cell-sub" title="${esc(historicoPrecos(l.it))}">▼ R$ ${fmt(Math.round(l.reducao))} desde que entrou</div>` : '') },
        { key: 'dias', label: 'Na loja há', num: true, fmt: (v, l) => l ? tempoNaLojaTexto(l.it) : v, bad: v => v != null && v >= DIAS_PARADA,
          title: 'Dias desde a entrada no estoque (RevendaMais). Sem essa data, desde que a moto apareceu no site (≥: não conseguimos ler a data real de publicação)' },
        { key: 'km', label: 'Km', num: true, fmt: v => v == null ? '—' : fmt(v) },
        { key: 'procura30', label: 'Leads (30 dias)', num: true, fmt: fmt, title: 'Leads que pediram este modelo e conversaram nos últimos 30 dias (qualquer período do filtro)' },
        { key: 'perdidos', label: 'Perderam por falta dela', num: true, fmt: fmt, good: v => v > 0, title: 'Leads cujo motivo de perda foi "sem estoque" para este modelo: agora dá para chamar de volta' },
        { key: 'abertos', label: 'Interessados em aberto', num: true, fmt: fmt, title: 'Prioridade alta/média, não fechados, com mensagem nos últimos 60 dias' },
        { key: 'total', label: 'Procura total', num: true, fmt: fmt, title: 'Todos os leads que pediram este modelo no período do filtro' },
    ], linhas, {
        sort: 'perdidos',
        onRow: l => drillTo(`quem procurou ${l.nome}`, c => c._estoque.includes(l.it)),
    });
    renderSaidas(R);
    renderGiro(R);
}

function historicoPrecos(it) {
    return (it.precos || []).map(([dia, p]) => `${formatDia(dia)}: R$ ${fmt(Math.round(p))}`).join('\n');
}

function aplicarFiltroEstoque(valor) {
    document.getElementById('estoqueFiltro').value = valor;
    renderEstoque(baseRows());
    abrirPainelDe('tblEstoque');
    document.getElementById('tblEstoque').scrollIntoView({ behavior: 'smooth', block: 'center' });
}

// Cartões do alto da aba Motos: o estoque como gestão (idade, preço, chegadas, saídas)
function renderRadarEstoque() {
    const idades = ESTOQUE.map(diasNaLoja).filter(x => x != null);
    const paradas = ESTOQUE.filter(motoParada);
    const reduzidas = ESTOQUE.filter(it => reducaoPreco(it) > 0);
    const chegaram = ESTOQUE.filter(chegouAgora);
    const interessados = filaRows().filter(querChegou);
    const saidas30 = SAIDAS.filter(it => !it.artefato && diasEntre(it.saiu_em, DIA_ESTOQUE) <= 30);
    const tempoSaida = GIRO.map(diasNaLoja).filter(x => x != null);
    const devolvidas30 = saidas30.filter(it => it.motivo === 'devolucao').length;
    const filtro = document.getElementById('estoqueFiltro').value;
    const semHistorico = !D.estoque.inicio_historico;
    document.getElementById('estoqueKpis').innerHTML = [
        kpi('🏍️', fmt(ESTOQUE.length), 'Motos no site', idades.length ? `idade mediana ${Math.round(median(idades))} dias` : 'idade: histórico começa na próxima leitura',
            'kpi-primary', 'ver com fotos', () => showTab('stock')),
        kpi('🧊', fmt(paradas.length), `Paradas há ${DIAS_PARADA}+ dias`, 'no máximo 1 lead nos últimos 30 dias: rever preço, fotos ou anúncio',
            'kpi-danger', null, () => aplicarFiltroEstoque('paradas'), filtro === 'paradas'),
        kpi('🏷️', fmt(reduzidas.length), 'Com preço reduzido', reduzidas.length ? `redução média R$ ${fmt(Math.round(reduzidas.reduce((s, it) => s + reducaoPreco(it), 0) / reduzidas.length))}` : 'desde a entrada no site',
            'kpi-warning', null, () => aplicarFiltroEstoque('reduzidas'), filtro === 'reduzidas'),
        kpi('🆕', fmt(chegaram.length), `Chegaram (${DIAS_CHEGOU} dias)`, `${fmt(interessados.length)} cliente(s) procuravam — abrir na fila`,
            'kpi-success', null, () => { showTab('opportunities'); aplicarFiltroFila('chegou'); }),
        kpi('💨', fmt(saidas30.length), 'Saíram do site (30 dias)', tempoSaida.length ? `${devolvidas30 ? `${devolvidas30} foram devolução • ` : ''}levaram ${Math.round(median(tempoSaida))} dias até sair (mediana, ${GIRO.length} saídas sem devolução)` : (semHistorico ? 'aparece com o histórico' : 'nenhuma saída ainda'),
            'kpi-cyan', null, () => { abrirPainelDe('tblSaidas'); document.getElementById('tblSaidas').scrollIntoView({ behavior: 'smooth', block: 'center' }); }),
    ].join('');
    bindKpiActions('estoqueKpis');
}

// Motos que saíram do site (≈ vendidas): quanto tempo ficaram, se o preço caiu e quanta procura tinham
function renderSaidas(R) {
    const linhas = SAIDAS.map(it => ({
        it, nome: it.nome, saiu: it.saiu_em, dias: diasNaLoja(it), inicial: precoInicial(it), final: precoFinal(it),
        motivo: it.artefato ? 'Anúncio antigo' : MOTIVO_SAIDA[it.motivo] || 'Sem registro',
        procura: R.filter(c => c._mk && it._chaves.includes(c._mk)).length,
    }));
    const conta = m => SAIDAS.filter(it => !it.artefato && (it.motivo || null) === m).length;
    const antigos = SAIDAS.filter(it => it.artefato).length;
    document.getElementById('saidasInfo').textContent = !SAIDAS.length
        ? 'Nenhuma saída registrada ainda: o histórico começa a contar a partir das próximas leituras do site.'
        : D.estoque.saidas_conferidas_em
            ? `${SAIDAS.length} moto(s) saíram nos últimos 180 dias: ${conta('venda')} vendida(s), ${conta('devolucao')} devolvida(s) e ${conta(null)} sem registro (o anúncio saiu do site, sem venda nem devolução no sistema de Dossiê)${antigos ? `, mais ${antigos} anúncio(s) antigo(s) que já não existiam quando o histórico começou` : ''}. Motivo conferido em ${formatDate(D.estoque.saidas_conferidas_em)}. Devoluções e anúncios antigos não entram no giro.`
            : `${SAIDAS.length} moto(s) saíram do site nos últimos 180 dias. Sair do site não prova venda (pode ter sido retirada do anúncio), mas é o melhor sinal de giro que existe sem o sistema da loja.`;
    renderDataTable('tblSaidas', [
        { key: 'nome', label: 'Moto' },
        { key: 'motivo', label: 'Motivo', title: 'Venda ou devolução registrada no sistema de Dossiê (alertas do RevendaMais ou marcação da equipe). Anúncio antigo: só existia na listagem em cache do site quando o histórico começou' },
        { key: 'saiu', label: 'Saiu em', fmt: formatDia },
        { key: 'dias', label: 'Tempo até sair', num: true, fmt: (v, l) => l ? tempoNaLojaTexto(l.it) : v, good: v => v != null && v <= 30,
          title: 'Da entrada no estoque (RevendaMais) até a saída. Sem a data de entrada, desde que o anúncio apareceu no site' },
        { key: 'inicial', label: 'Preço ao entrar', num: true, fmt: v => v == null ? '—' : 'R$ ' + fmt(Math.round(v)) },
        { key: 'final', label: 'Último preço', num: true, fmt: v => v == null ? '—' : 'R$ ' + fmt(Math.round(v)) },
        { key: 'procura', label: 'Leads do modelo', num: true, fmt: fmt, title: 'Leads do período que pediram este modelo' },
    ], linhas, {
        sort: 'saiu',
        onRow: l => drillTo(`quem procurou ${l.nome}`, c => c._mk && l.it._chaves.includes(c._mk)),
    });
}

// A moto que o cliente oferece (vender, consignar ou dar na troca). Sem a IA v3, quem quer vender/consignar
// usa o próprio "interesse" (é a moto dele); troca sem v3 não diz qual é a moto dele
function motoOferecida(c) {
    if (c.moto_cliente && c.moto_cliente.modelo) return c.moto_cliente;
    if ((c.tipo_negocio === 'venda_para_loja' || c.tipo_negocio === 'consignacao') && c.modelo && c.modelo !== 'N/I') {
        return { marca: c.marca !== 'N/I' ? c.marca : null, modelo: c.modelo, ano: c.ano !== 'N/I' ? c.ano : null };
    }
    return null;
}

// Captação: quem quer vender/consignar/dar na troca × quem procura o mesmo modelo (compra guiada pela demanda)
function renderCaptacao() {
    const compradores = D.conversas.filter(c => c._mk && !c._fechado && !c._venda && c.tipo_negocio !== 'venda_para_loja'
        && c.tipo_negocio !== 'consignacao' && c._diasParado != null && c._diasParado <= 90);
    // Vários clientes oferecem o mesmo modelo: cada modelo é contado uma vez só por desenho da tabela
    const lembrar = fn => { const feitos = new Map(); return k => { if (!feitos.has(k)) feitos.set(k, fn(k)); return feitos.get(k); }; };
    const procuraDe = lembrar(k => !k ? 0 : compradores.filter(c => c._mk === k
        || (k.length >= 4 && c._mk.length >= 4 && (c._mk.includes(k) || k.includes(c._mk)))).length);
    // Unidades do modelo que a loja já tem: anunciadas no site ou já na loja aguardando anúncio
    // A IA às vezes anota duas motos no mesmo campo ("MT-07 2024 / XJ6F 2014"): cada parte é conferida sozinha,
    // por pedaços e sem o ano, e basta uma delas existir na loja
    const unidadesDaLoja = ESTOQUE.concat(SEM_ANUNCIO);
    const naLojaDe = lembrar(modelo => {
        const unidades = new Set();
        (modelo || '').split(/\s*(?:\/|,|;|\bou\b)\s*/i).forEach(parte => {
            const pedido = [...pedacosModelo(parte)].filter(p => !/^(19|20)\d{2}$/.test(p));
            if (pedido.join('').length < 3 || !pedido.some(p => /[A-Z]/.test(p))) return;
            unidadesDaLoja.forEach(it => {
                const nome = it._pedacos || (it._pedacos = pedacosModelo(it.nome));
                if (pedido.every(p => nome.has(p))) unidades.add(it);
            });
        });
        return unidades.size;
    });
    const linhas = filaRows().filter(c => !c._fechado && c._diasParado != null && c._diasParado <= 180 && motoOferecida(c)).map(c => {
        const m = motoOferecida(c);
        const procura = procuraDe(modeloKey(m.modelo)), naLoja = naLojaDe(m.modelo);
        return {
            c, cliente: c.nome, moto: [m.marca, m.modelo, m.ano].filter(Boolean).join(' '), km: m.km ?? null,
            pede: m.valor_pedido ?? null, negocio: NEGOCIO_CURTO[c.tipo_negocio] || '—', procura, naLoja,
            sinal: procura > 0 && !naLoja ? '🟢 procura e nenhuma na loja' : procura > 0 ? `já temos ${naLoja}` : '',
            ordem: procura > 0 && !naLoja ? 100000 + procura : procura,   // primeiro o que tem comprador e falta na loja
            dias: c._diasParado, vendedor: c.vendedor_principal,
        };
    });
    const comProcura = linhas.filter(l => l.procura > 0).length;
    const faltando = linhas.filter(l => l.procura > 0 && !l.naLoja).length;
    document.getElementById('captacaoInfo').textContent = linhas.length
        ? `${fmt(linhas.length)} moto(s) oferecidas por clientes com conversa nos últimos 180 dias; ${fmt(comProcura)} têm comprador procurando o mesmo modelo (conversas dos últimos 90 dias) e, dessas, ${fmt(faltando)} são de modelos que a loja não tem hoje, nem no site nem aguardando anúncio. Comece por elas: é compra com demanda garantida e sem concorrer com o próprio estoque. Km e valor pedido vêm da análise da IA nova. Clique para abrir a ficha.`
        : 'Nenhum cliente ofereceu moto (vender, consignar ou troca) nos últimos 180 dias.';
    renderDataTable('tblCaptacao', [
        { key: 'cliente', label: 'Cliente' },
        { key: 'moto', label: 'Moto oferecida' },
        { key: 'negocio', label: 'Quer' },
        { key: 'km', label: 'Km', num: true, fmt: v => v == null ? '—' : fmt(v) },
        { key: 'pede', label: 'Pede', num: true, fmt: reais },
        { key: 'procura', label: 'Compradores procurando', num: true, fmt: fmt, good: v => v > 0, title: 'Leads comprando o mesmo modelo, sem compra, com conversa nos últimos 90 dias' },
        { key: 'naLoja', label: 'Na loja agora', num: true, fmt: fmt, title: 'Unidades do mesmo modelo que a loja já tem: anunciadas no site ou já na loja aguardando anúncio' },
        { key: 'ordem', label: 'Sinal', fmt: (v, l) => l ? l.sinal : '', title: 'Verde: há comprador procurando e a loja não tem nenhuma unidade do modelo' },
        { key: 'dias', label: 'Última conversa', num: true, fmt: v => v == null ? '—' : v <= 0 ? 'hoje' : `há ${v} dia(s)` },
        { key: 'vendedor', label: 'Vendedor', fmt: shortName },
    ], linhas, { sort: 'ordem', onRow: l => openLeadModal(l.c.id) });
}

const FAIXAS_PRECO = [[0, 20000, 'até R$ 20 mil'], [20000, 35000, 'R$ 20–35 mil'], [35000, 50000, 'R$ 35–50 mil'],
    [50000, 80000, 'R$ 50–80 mil'], [80000, Infinity, 'acima de R$ 80 mil']];
const faixaPreco = p => p == null ? 'sem preço' : FAIXAS_PRECO.find(([a, b]) => p >= a && p < b)[2];

// Procura × oferta × giro por categoria, marca ou faixa de preço: onde comprar mais e onde segurar
function renderGiro(R) {
    const por = document.getElementById('giroPor').value;
    const grupoDe = {
        categoria: it => it._categoria || 'Não identificada',
        marca: it => it.marca || '—',
        preco: it => faixaPreco(precoFinal(it)),
    }[por];
    const leadsDo = {
        categoria: (g, c) => (c.categoria || 'Não identificada') === g,
        marca: (g, c) => (c.marca || '').toUpperCase() === g.toUpperCase(),
        preco: (g, c) => c._estoque.some(it => faixaPreco(precoFinal(it)) === g),
    }[por];
    const grupos = {};
    const novo = g => grupos[g] = grupos[g] || { grupo: g, noSite: [], saidas: [] };
    ESTOQUE.forEach(it => novo(grupoDe(it)).noSite.push(it));
    GIRO.forEach(it => novo(grupoDe(it)).saidas.push(it));
    const linhas = Object.values(grupos).map(g => {
        const idades = g.noSite.map(diasNaLoja).filter(x => x != null);
        const giro = g.saidas.map(diasNaLoja).filter(x => x != null);
        const leads = R.filter(c => leadsDo(g.grupo, c)).length;
        return {
            grupo: g.grupo, noSite: g.noSite.length, idade: idades.length ? median(idades) : null,
            paradas: g.noSite.filter(motoParada).length, saidas: g.saidas.length, giro: giro.length ? median(giro) : null,
            leads, porMoto: g.noSite.length ? leads / g.noSite.length : null,
        };
    });
    // Sinal relativo à média da loja: muita procura por moto e giro rápido → comprar mais;
    // pouca procura por moto ou metade parada → segurar compra / rever preço
    const comMoto = linhas.filter(l => l.porMoto != null);
    const mediaPorMoto = comMoto.length ? comMoto.reduce((s, l) => s + l.leads, 0) / Math.max(1, comMoto.reduce((s, l) => s + l.noSite, 0)) : null;
    const giros = linhas.map(l => l.giro).filter(x => x != null);
    const giroMedio = giros.length ? median(giros) : null;
    linhas.forEach(l => {
        l.sinal = '';
        // Grupo desconhecido é falha de identificação (modelo do site sem lead parecido), não sinal de compra
        if (mediaPorMoto == null || ['Não identificada', 'sem preço', '—'].includes(l.grupo)) return;
        const procuraAlta = l.porMoto != null ? l.porMoto >= mediaPorMoto * 1.5 : l.leads >= 5;
        if (procuraAlta && (l.giro == null || giroMedio == null || l.giro <= giroMedio)) l.sinal = '🟢 comprar mais';
        else if ((l.porMoto != null && l.porMoto <= mediaPorMoto * 0.6) || (l.noSite >= 2 && l.paradas / l.noSite >= 0.5)) l.sinal = '🔴 segurar / rever preço';
    });
    renderDataTable('tblGiro', [
        { key: 'grupo', label: { categoria: 'Categoria', marca: 'Marca', preco: 'Faixa de preço' }[por] },
        { key: 'noSite', label: 'No site', num: true, fmt: fmt },
        { key: 'idade', label: 'Idade mediana', num: true, fmt: v => v == null ? '—' : Math.round(v) + ' dias' },
        { key: 'paradas', label: 'Paradas', num: true, fmt: fmt, bad: v => v > 0 },
        { key: 'saidas', label: 'Saíram (180 dias)', num: true, fmt: fmt },
        { key: 'giro', label: 'Dias até sair (mediana)', num: true, fmt: v => v == null ? '—' : Math.round(v) + ' dias', title: 'Da entrada no estoque (RevendaMais), quando conhecida, ou do anúncio no site, até a saída' },
        { key: 'leads', label: 'Leads no período', num: true, fmt: fmt },
        { key: 'porMoto', label: 'Leads por moto no site', num: true, fmt: v => v == null ? '—' : v.toFixed(1).replace('.', ','), title: 'Procura ÷ oferta: alto = demanda maior que o estoque' },
        { key: 'sinal', label: 'Sinal', title: 'Comparado com a média da loja. É um ponto de partida: confira margem e preço de compra antes de decidir.' },
    ], linhas, { sort: 'leads' });
}

function renderProducts(R) {
    renderEstoque(R);
    renderCaptacao();
    const modelos = agruparModelos(R).sort((a, b) => b.leads - a.leads);
    const top = modelos.slice(0, 15);

    mkChart('chartModelOutcome', {
        type: 'bar',
        data: {
            labels: top.map(m => nomeModelo(m.key)),
            datasets: DESFECHOS.map(d => ({
                label: d.label, backgroundColor: d.color,
                data: top.map(m => R.filter(c => c._mk === m.key && c._desfecho === d.key).length),
            })),
        },
        options: {
            responsive: true, indexAxis: 'y',
            plugins: { legend: { position: 'top' } },
            scales: { x: { stacked: true, beginAtZero: true }, y: { stacked: true } },
            ...onChartClick((i, ds) => {
                const m = top[i], d = DESFECHOS[ds];
                drillTo(`${nomeModelo(m.key)} — ${d.label.toLowerCase()}`, c => c._mk === m.key && c._desfecho === d.key);
            }),
        },
    });

    renderModelTable(R);

    const est = modelos.filter(m => m.estoque).sort((a, b) => b.estoque - a.estoque).slice(0, 12);
    mkChart('chartSemEstoque', {
        type: 'bar',
        data: { labels: est.map(m => nomeModelo(m.key)), datasets: [{ data: est.map(m => m.estoque), backgroundColor: 'rgba(239,68,68,0.75)', borderRadius: 5 }] },
        options: {
            responsive: true, indexAxis: 'y', plugins: { legend: { display: false } }, scales: { x: { beginAtZero: true, ticks: { precision: 0 } } },
            ...onChartClick(i => drillTo(`${nomeModelo(est[i].key)} — perdido por falta de estoque`, c => c._mk === est[i].key, { filterBottleneck: 'SEM_ESTOQUE' })),
        },
    });

    const cats = contar(R.filter(c => c.categoria && c.categoria !== 'Não identificada' && c.categoria !== 'N/I'), c => c.categoria);
    mkChart('chartCategorias', {
        data: {
            labels: cats.map(([k]) => k),
            datasets: [
                { type: 'line', label: '% chegou a proposta', data: cats.map(([k, n]) => Math.round(R.filter(c => c.categoria === k && c._proposta).length / n * 100)),
                  borderColor: '#f59e0b', backgroundColor: '#f59e0b', yAxisID: 'y2' },
                { type: 'bar', label: 'Leads', data: cats.map(([, n]) => n), backgroundColor: 'rgba(99,102,241,0.6)', borderRadius: 5 },
            ],
        },
        options: {
            responsive: true,
            plugins: { legend: { position: 'top' } },
            scales: { y: { beginAtZero: true }, y2: { beginAtZero: true, max: 100, position: 'right', grid: { display: false }, ticks: { callback: v => v + '%' } } },
            ...onChartClick(i => drillTo(`categoria ${cats[i][0]}`, c => c.categoria === cats[i][0])),
        },
    });

    const marcas = contar(R.filter(c => c.marca && c.marca !== 'N/I'), c => c.marca).slice(0, 12);
    mkChart('chartMarcas', {
        type: 'bar',
        data: { labels: marcas.map(([k]) => k), datasets: [{ data: marcas.map(([, n]) => n), backgroundColor: PALETTE, borderRadius: 5 }] },
        options: {
            responsive: true, indexAxis: 'y', plugins: { legend: { display: false } }, scales: { x: { beginAtZero: true } },
            ...onChartClick(i => drillTo(`marca ${marcas[i][0]}`, null, { filterBrand: marcas[i][0] })),
        },
    });

    const FAIXAS_ANO = [
        ['até 2015', a => a <= 2015], ['2016–2018', a => a >= 2016 && a <= 2018], ['2019–2021', a => a >= 2019 && a <= 2021],
        ['2022–2024', a => a >= 2022 && a <= 2024], ['2025+', a => a >= 2025],
    ];
    const anoDe = c => { const m = String(c.ano || '').match(/(19|20)\d{2}/); return m ? +m[0] : null; };
    mkChart('chartAnos', {
        type: 'bar',
        data: {
            labels: FAIXAS_ANO.map(f => f[0]),
            datasets: [
                { label: 'Leads', data: FAIXAS_ANO.map(f => R.filter(c => { const a = anoDe(c); return a && f[1](a); }).length), backgroundColor: 'rgba(6,182,212,0.7)', borderRadius: 5 },
                { label: 'Chegaram a proposta', data: FAIXAS_ANO.map(f => R.filter(c => { const a = anoDe(c); return a && f[1](a) && c._proposta; }).length), backgroundColor: 'rgba(245,158,11,0.75)', borderRadius: 5 },
            ],
        },
        options: {
            responsive: true, plugins: { legend: { position: 'top' } }, scales: { y: { beginAtZero: true } },
            ...onChartClick(i => drillTo(`motos ano ${FAIXAS_ANO[i][0]}`, c => { const a = anoDe(c); return a && FAIXAS_ANO[i][1](a); })),
        },
    });
}

function renderModelTable(R) {
    const busca = document.getElementById('modelBusca').value.toLowerCase().trim();
    const min = Number(document.getElementById('modelMin').value);
    const linhas = agruparModelos(R).filter(m => (m.leads >= min || m.vendasRM > 0)
        && (!busca || `${m.nome} ${m.marca} ${m.categoria}`.toLowerCase().includes(busca)));
    const comRM = !escopoCarteira && (VENDAS_RM.length > 0 || DEVOLUCOES_RM.length > 0);
    const cols = [
        { key: 'nome', label: 'Modelo' },
        { key: 'marca', label: 'Marca' },
        { key: 'categoria', label: 'Categoria' },
        { key: 'leads', label: 'Leads', num: true, fmt: fmt },
        { key: 'taxa', label: 'Chegou a proposta', num: true, html: r => r.leads ? pctComN(r.taxa, r.leads) : '<span class="cell-sub">—</span>', good: v => v >= 0.5, title: '% dos leads do modelo que receberam valor/condição ou foram além (entre parênteses, quantos leads)' },
        { key: 'vendas', label: 'Vendas (WhatsApp)', num: true, fmt: fmt, good: v => v > 0, title: 'Vendas confirmadas originadas no WhatsApp' },
    ];
    if (comRM) cols.push(
        { key: 'vendasRM', label: 'Vendas loja (RM)', num: true, fmt: fmt, good: v => v > 0, title: 'Total de vendas reais lançadas no RevendaMais no período' },
        { key: 'devolucoesRM', label: 'Devoluções (RM)', num: true, fmt: fmt, bad: v => v > 0, title: 'Devoluções ao proprietário lançadas no RevendaMais no período' },
    );
    cols.push(
        { key: 'estoque', label: 'Perdidos sem estoque', num: true, fmt: fmt, bad: v => v >= 3 },
        { key: 'finRep', label: 'Crédito reprovado', num: true, fmt: fmt },
        { key: 'abertos', label: 'Em aberto (alta/média)', num: true, fmt: fmt, title: 'Leads com prioridade alta/média e atividade nos últimos 30 dias' },
    );
    renderDataTable('tblModelos', cols, linhas, { sort: 'leads', onRow: m => drillTo(`modelo ${nomeModelo(m.key)}`, c => c._mk === m.key) });
}


// ═══════════════════════════════════════════════
// FUNIL & GARGALOS
// ═══════════════════════════════════════════════

function renderBottlenecks(R) {
    // Funil cumulativo: quem chegou em cada etapa ou além
    const etapas = FUNNEL_ORDER.slice(1);
    const chegou = s => R.filter(c => STAGE_IDX[c.funil] >= STAGE_IDX[s]).length;
    const total = R.length || 1;
    const semAt = R.filter(c => c.funil === 'sem_atendimento').length;
    let anterior = R.length - semAt;
    let html = `<div class="funnel-stage funnel-head" data-stage=""><span class="funnel-stage-label">Leads</span>
        <div class="funnel-track"><div class="funnel-stage-bar" style="width:calc(100% - 64px);background:#334155"></div><span class="funnel-stage-value">${fmt(R.length)}</span></div>
        <span class="funnel-stage-pct">${semAt ? `${fmt(semAt)} sem atendimento` : ''}</span></div>`;
    etapas.forEach((s, i) => {
        const n = chegou(s);
        const conv = i === 0 ? null : (anterior ? Math.round(n / anterior * 100) : 0);
        html += `<button type="button" class="funnel-stage" data-stage="${s}" title="Clique para ver quem chegou a ${FUNNEL_LABELS[s]} ou avançou além">
            <span class="funnel-stage-label">${FUNNEL_LABELS[s]}</span>
            <div class="funnel-track"><div class="funnel-stage-bar" style="width:calc((100% - 64px) * ${(n / total).toFixed(4)});background:${FUNNEL_COLORS[s]}"></div>
                <span class="funnel-stage-value">${fmt(n)}</span></div>
            <span class="funnel-stage-pct">${pct(n, total)}${conv == null ? '' : ` <small>(${conv}% da etapa anterior)</small>`}</span>
        </button>`;
        anterior = n;
    });
    const fv = document.getElementById('funnelVisual');
    fv.innerHTML = html;
    fv.querySelectorAll('button.funnel-stage').forEach(b => b.addEventListener('click', () => {
        const ids = new Set(R.filter(c => STAGE_IDX[c.funil] >= STAGE_IDX[b.dataset.stage]).map(c => c.id));
        drillTo(`chegaram a ${FUNNEL_LABELS[b.dataset.stage]} ou avançaram além`, c => ids.has(c.id));
    }));

    const perdas = R.filter(c => c.gargalo_cod !== 'VENDA_FECHADA');
    const motivos = contar(perdas, c => c.gargalo_cod);
    mkChart('chartMotivos', {
        type: 'bar',
        data: {
            labels: motivos.map(([k]) => BOTTLENECK_LABELS[k] || k),
            datasets: [{
                data: motivos.map(([, n]) => n), borderRadius: 5,
                backgroundColor: motivos.map(([k]) => MOTIVOS_SILENCIO.has(k) ? '#64748b' : MOTIVOS_DINHEIRO.has(k) ? '#f59e0b' : k === 'SEM_ESTOQUE' ? '#ef4444' : '#a855f7'),
            }],
        },
        options: {
            responsive: true, indexAxis: 'y',
            plugins: { legend: { display: false }, tooltip: { callbacks: { label: ctx => `${fmt(ctx.raw)} leads (${pct(ctx.raw, perdas.length)})` } } },
            scales: { x: { beginAtZero: true } },
            ...onChartClick(i => drillTo(`motivo: ${BOTTLENECK_LABELS[motivos[i][0]] || motivos[i][0]}`, null, { filterBottleneck: motivos[i][0] })),
        },
    });

    const topMotivos = motivos.slice(0, 10);
    mkChart('chartMotivoEtapa', {
        type: 'bar',
        data: {
            labels: topMotivos.map(([k]) => BOTTLENECK_LABELS[k] || k),
            datasets: FUNNEL_ORDER.filter(s => s !== 'fechamento').map(s => ({
                label: FUNNEL_LABELS[s], backgroundColor: FUNNEL_COLORS[s],
                data: topMotivos.map(([k]) => perdas.filter(c => c.gargalo_cod === k && c.funil === s).length),
            })),
        },
        options: {
            responsive: true, indexAxis: 'y',
            plugins: { legend: { position: 'top' } },
            scales: { x: { stacked: true, beginAtZero: true }, y: { stacked: true } },
            ...onChartClick((i, ds) => {
                const k = topMotivos[i][0], s = FUNNEL_ORDER.filter(x => x !== 'fechamento')[ds];
                drillTo(`${BOTTLENECK_LABELS[k]} em ${FUNNEL_LABELS[s]}`, null, { filterBottleneck: k, filterFunnel: s });
            }),
        },
    });

    renderMotivoVendedor(R, motivos.map(([k]) => k));
    renderFinanceiras(R);

    const fin = R.filter(c => c.fin_tentou);
    const finGrupos = [
        ['Aprovado', c => c.fin_aprovado === true, '#10b981'],
        ['Reprovado', c => c.fin_aprovado === false, '#ef4444'],
        ['Em análise / sem retorno', c => c.fin_aprovado == null, '#64748b'],
    ];
    mkChart('chartFinanciamento', {
        type: 'doughnut',
        data: { labels: finGrupos.map(g => g[0]), datasets: [{ data: finGrupos.map(g => fin.filter(g[1]).length), backgroundColor: finGrupos.map(g => g[2]) }] },
        options: {
            responsive: true, cutout: '55%', plugins: { legend: { position: 'right' } },
            ...onChartClick(i => drillTo(`financiamento: ${finGrupos[i][0].toLowerCase()}`, c => c.fin_tentou && finGrupos[i][1](c))),
        },
    });

    const pag = contar(R.filter(c => c.forma_pagto && c.forma_pagto !== 'Não identificada'), c => c.forma_pagto);
    mkChart('chartPagamento', {
        type: 'bar',
        data: { labels: pag.map(([k]) => k), datasets: [{ data: pag.map(([, n]) => n), backgroundColor: PALETTE, borderRadius: 5 }] },
        options: {
            responsive: true, indexAxis: 'y', plugins: { legend: { display: false } }, scales: { x: { beginAtZero: true } },
            ...onChartClick(i => drillTo(`pagamento: ${pag[i][0]}`, c => c.forma_pagto === pag[i][0])),
        },
    });
}

// Aprovação por banco/financeira citado na conversa (IA v3)
function renderFinanceiras(R) {
    const chave = n => n.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/\b(banco|financeira|financiamento)\b/g, '').trim();
    const nomes = {};
    R.filter(c => c.financeira).forEach(c => { const k = chave(c.financeira); (nomes[k] = nomes[k] || {})[c.financeira] = (nomes[k][c.financeira] || 0) + 1; });
    const linhas = Object.entries(nomes).map(([k, variantes]) => {
        const rows = R.filter(c => c.financeira && chave(c.financeira) === k);
        const aprov = rows.filter(c => c.fin_aprovado === true).length, repr = rows.filter(c => c.fin_aprovado === false).length;
        return { k, nome: Object.entries(variantes).sort((a, b) => b[1] - a[1])[0][0], n: rows.length, aprov, repr,
                 analise: rows.length - aprov - repr, taxa: aprov + repr ? aprov / (aprov + repr) : null, decididos: aprov + repr };
    });
    document.getElementById('financeirasInfo').textContent = linhas.length
        ? 'Banco ou financeira citado na análise de crédito (a IA lê da conversa). Aprovação = aprovados ÷ (aprovados + reprovados); entre parênteses, quantos já tiveram resposta.'
        : 'Aparece quando a IA reclassificar as conversas com a versão nova (v3) e houver financeira citada.';
    renderDataTable('tblFinanceiras', [
        { key: 'nome', label: 'Financeira' },
        { key: 'n', label: 'Conversas', num: true, fmt: fmt },
        { key: 'aprov', label: 'Aprovados', num: true, fmt: fmt },
        { key: 'repr', label: 'Reprovados', num: true, fmt: fmt },
        { key: 'analise', label: 'Sem resposta', num: true, fmt: fmt },
        { key: 'taxa', label: 'Aprovação', num: true, html: r => pctComN(r.taxa, r.decididos) },
    ], linhas, { sort: 'n', onRow: r => drillTo(`financeira ${r.nome}`, c => c.financeira && chave(c.financeira) === r.k) });
}

function renderMotivoVendedor(R, motivos) {
    const vendedores = contar(R.filter(c => naEquipe(c.vendedor_principal)), c => c.vendedor_principal).slice(0, 8).map(([v]) => v);
    const tbl = document.getElementById('tblMotivoVendedor');
    const tot = Object.fromEntries(vendedores.map(v => [v, R.filter(c => c.vendedor_principal === v).length]));
    let html = '<thead><tr><th>Motivo</th>' + vendedores.map(v => `<th class="num">${esc(shortName(v))}</th>`).join('') + '</tr></thead><tbody>';
    motivos.forEach(k => {
        html += `<tr><td>${esc(BOTTLENECK_LABELS[k] || k)}</td>` + vendedores.map(v => {
            const n = R.filter(c => c.vendedor_principal === v && c.gargalo_cod === k).length;
            const p = tot[v] ? n / tot[v] : 0;
            return `<td class="num heat" style="background:rgba(239,68,68,${Math.min(0.85, p * 2.2).toFixed(2)})"
                data-v="${esc(v)}" data-k="${k}" title="${fmt(n)} de ${fmt(tot[v])} leads">${n ? pctN(p) : '—'}</td>`;
        }).join('') + '</tr>';
    });
    tbl.innerHTML = html + '</tbody>';
    tbl.querySelectorAll('td.heat').forEach(td => td.addEventListener('click', () =>
        drillTo(`${BOTTLENECK_LABELS[td.dataset.k]} — ${shortName(td.dataset.v)}`, c => c.vendedor_principal === td.dataset.v, { filterBottleneck: td.dataset.k })));
}


// ═══════════════════════════════════════════════
// TABELA GENÉRICA ORDENÁVEL
// ═══════════════════════════════════════════════

const tableState = {};

function renderDataTable(id, cols, rows, opts = {}) {
    const st = tableState[id] = tableState[id] || { sort: opts.sort, dir: 'desc' };
    const tbl = document.getElementById(id);
    const sorted = [...rows].sort((a, b) => {
        const va = a[st.sort], vb = b[st.sort];
        if (va == null && vb == null) return 0;
        if (va == null) return 1;
        if (vb == null) return -1;
        const r = typeof va === 'string' ? va.localeCompare(vb) : va - vb;
        return st.dir === 'asc' ? r : -r;
    });
    const cell = (col, r) => {
        const v = r[col.key];
        const cls = [col.num ? 'num' : '', col.bad && col.bad(v) ? 'cell-bad' : '', col.good && col.good(v) ? 'cell-good' : ''].filter(Boolean).join(' ');
        if (col.html) return `<td class="${cls}">${col.html(r)}</td>`;  // col.html escapa por conta própria
        return `<td class="${cls}">${esc(col.fmt ? col.fmt(v, r) : (v ?? '—'))}</td>`;
    };
    let html = '<thead><tr>' + cols.map(c => `<th class="sortable ${c.num ? 'num' : ''} ${st.sort === c.key ? 'sort-' + st.dir : ''}"
        data-key="${c.key}" ${c.title ? `title="${esc(c.title)}"` : ''}>${esc(c.label)}</th>`).join('') + '</tr></thead><tbody>';
    html += sorted.length ? sorted.map((r, i) => `<tr data-i="${i}" class="${opts.onRow ? 'clickable' : ''}">${cols.map(c => cell(c, r)).join('')}</tr>`).join('')
        : `<tr><td colspan="${cols.length}" class="empty">Sem dados no filtro atual.</td></tr>`;
    html += '</tbody>';
    if (opts.footer) html += '<tfoot><tr>' + cols.map(c => cell({ ...c, bad: null, good: null }, opts.footer)).join('') + '</tr></tfoot>';
    tbl.innerHTML = html;
    prepararTabelasAcessiveis(tbl);

    tbl.querySelectorAll('th.sortable').forEach(th => th.addEventListener('click', () => {
        st.dir = st.sort === th.dataset.key && st.dir === 'desc' ? 'asc' : 'desc';
        st.sort = th.dataset.key;
        renderDataTable(id, cols, rows, opts);
        tbl.querySelector(`th[data-key="${st.sort}"] button`)?.focus();
    }));
    if (opts.onRow) tbl.querySelectorAll('tbody tr.clickable').forEach(tr => {
        tr.tabIndex = 0;
        tr.addEventListener('click', e => { if (!e.target.closest('a')) { tr.focus(); opts.onRow(sorted[tr.dataset.i]); } });
    });
}


// ═══════════════════════════════════════════════
// EXPLORAR LEADS
// ═══════════════════════════════════════════════

const LEAD_FILTER_IDS = ['filterFunnel', 'filterBottleneck', 'filterBrand', 'filterUrgency', 'filterSentiment', 'filterStatus', 'filterPriority'];

function initLeads() {
    populateFilter('filterBottleneck', getUnique(D.conversas, 'gargalo_cod').map(v => ({ value: v, label: BOTTLENECK_LABELS[v] || v })));
    populateFilter('filterBrand', getUnique(D.conversas, 'marca').filter(v => v !== 'N/I'));

    LEAD_FILTER_IDS.forEach(id => document.getElementById(id).addEventListener('change', applyFilters));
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
    document.getElementById('btnExportCSV').addEventListener('click', exportCSV);
}

function initModal() {
    document.getElementById('btnCloseModal').addEventListener('click', closeLeadModal);
    const modalEl = document.getElementById('leadModal');
    modalEl.addEventListener('click', e => { if (e.target === modalEl) closeLeadModal(); });
    // Teclado: Esc fecha só a janela de cima (retomada > ficha > busca > atendimento); Ctrl+K ou / abre a
    // busca; no modo atendimento, atalhos de uma tecla (fora de campos de texto)
    document.addEventListener('keydown', e => {
        if (e.key === 'Escape') {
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
        if (digitando || e.ctrlKey || e.metaKey || e.altKey || retomadaAberta() || fichaAberta() || buscaAberta() || dialogosAtivos.at(-1) === 'systemModal') return;
        if (atenderAberto()) return atTecla(e);
        if (e.key === '/') { e.preventDefault(); abrirBusca(); }
    });
    document.getElementById('mLinkChatguru').addEventListener('click', onLeadActionClick);
    document.getElementById('mCopyPhone').addEventListener('click', onLeadActionClick);
    document.getElementById('mCopiarMsg').addEventListener('click', e => copyText(document.getElementById('mMensagem').textContent, e.currentTarget));
    // Um só ouvinte para tudo que abre ficha (data-ficha) — sem onclick no HTML, o servidor pode
    // proibir script embutido na página (Content-Security-Policy)
    document.addEventListener('click', e => {
        if (e.target.closest('[data-recarregar]')) return location.reload();
        const alvo = e.target.closest('[data-ficha]');
        if (!alvo) return;
        const acao = e.target.closest('a, button, input, select, label, [data-action]');
        if (acao && acao !== alvo && alvo.contains(acao)) return;   // links e botões da linha fazem a própria ação
        openLeadModal(alvo.dataset.ficha);
    });
}

function resetLeadFilters() {
    LEAD_FILTER_IDS.forEach(id => { document.getElementById(id).value = ''; });
    document.getElementById('filterSearch').value = '';
}

function applyFilters() {
    const v = id => document.getElementById(id).value;
    const funnel = v('filterFunnel'), bottleneck = v('filterBottleneck'), brand = v('filterBrand');
    const urgency = v('filterUrgency'), sentiment = v('filterSentiment'), status = v('filterStatus'), priority = v('filterPriority');
    const search = v('filterSearch').toLowerCase().trim();
    const searchDigits = search.replace(/\D/g, '');

    filteredLeads = baseRows().filter(c => {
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
            const phoneHit = searchDigits.length >= 4 && (c.whatsapp || '').includes(searchDigits);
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
    renderTable();
    renderPagination();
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
            ? `<span class="priority-tag" title="${esc(c.proximo_passo || '')}">🔥 retomar</span>` : '';
        const aguardando = c.ultimo_autor === 'lead'
            ? `<span class="waiting-tag" title="Última mensagem foi do cliente">⏳ aguardando vendedor</span>` : '';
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
                    <button type="button" class="btn-icon" data-action="copy" data-id="${esc(c.id)}" title="Copiar telefone" aria-label="Copiar o telefone de ${esc(c.nome)}">📋</button>
                </div>
                ${retomar}${aguardando}${tagEstoque(c)}
            </td>
            <td><span class="cell-loc">📍 ${esc(c.localizacao)}</span></td>
            <td><strong>${esc(veiculo)}</strong>${anoStr}</td>
            <td><span class="badge badge-funnel-${c.funil}">${FUNNEL_LABELS[c.funil] || c.funil}</span></td>
            <td><span class="badge badge-gargalo">${BOTTLENECK_LABELS[c.gargalo_cod] || c.gargalo_cod}</span></td>
            <td><span class="badge ${urgClass}">${esc(c.urgencia)}</span></td>
            <td><div class="score-cell"><span class="score-dot ${scoreDotClass}"></span>${c.score_geral}</div></td>
            <td>${esc(shortName(c.vendedor_principal))}</td>
            <td>${esc(c.canal)}</td>
            <td class="cell-actions">
                <a class="btn-icon btn-chatguru" data-action="chatguru" data-id="${esc(c.id)}" href="${esc(chatguruUrl(c.id) || '#')}" target="_blank" rel="noopener" title="Abrir conversa no ChatGuru" aria-label="Abrir a conversa de ${esc(c.nome)} no ChatGuru">💬</a>
                <a class="btn-icon btn-whatsapp" href="${esc(whatsappUrl(c))}" target="_blank" rel="noopener" title="Abrir no WhatsApp" aria-label="Abrir ${esc(c.nome)} no WhatsApp">📱</a>
                <button type="button" class="btn-view-lead" data-ficha="${esc(c.id)}">Ficha</button>
            </td>
        </tr>`;
    }).join('') : '<tr><td colspan="11" class="empty">Nenhum lead com esses filtros.</td></tr>';
}

function openLeadModal(leadId) {
    const c = D.conversas.find(conv => conv.id === leadId);
    if (!c) return;
    modalLeadId = c.id;

    document.getElementById('mAvatar').textContent = (c.nome || 'L').charAt(0).toUpperCase();
    document.getElementById('mNome').textContent = c.nome;
    document.getElementById('mMeta').textContent = `Chat ID: ${c.id} • 1º contato ${c.primeira_msg || '—'} • Última mensagem ${c.ultima_msg || '—'} (${c.ultimo_autor === 'lead' ? 'do cliente' : 'do vendedor'})`;
    const cg = document.getElementById('mLinkChatguru');
    cg.href = chatguruUrl(c.id) || '#';
    cg.dataset.id = c.id;
    cg.dataset.action = 'chatguru';
    document.getElementById('mLinkWhatsapp').href = whatsappUrl(c);
    const cp = document.getElementById('mCopyPhone');
    cp.dataset.id = c.id;
    cp.dataset.action = 'copy';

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
    let finStatus = 'Não solicitou financiamento';
    if (c.fin_tentou) {
        finStatus = c.fin_aprovado === true ? 'Aprovado ✅' : c.fin_aprovado === false ? 'Reprovado ❌' : 'Pendente / Em análise ⏳';
    }
    set('mFinStatus', finStatus);
    set('mDuracao', `${c.duracao_dias} dia(s) (${c.primeira_msg || ''} a ${c.ultima_msg || ''})`);
    set('mMsgs', `${c.total_msgs} mensagens (${c.msgs_lead} do cliente, ${c.msgs_vendedor} do vendedor)`);

    const outros = c.vendedores.filter(v => v !== c.vendedor_principal);
    set('mVendedor', c.vendedor_principal + (outros.length ? ` (participaram também: ${outros.join(', ')})` : ''));
    const scoreEl = document.getElementById('mScoreGeral');
    scoreEl.textContent = `${c.score_geral} / 10`;
    scoreEl.style.background = c.score_geral >= 7 ? '#10b981' : c.score_geral >= 5 ? '#f59e0b' : '#ef4444';

    set('mT1RVal', c.tempo_1a_resposta != null ? formatMinutes(c.tempo_1a_resposta) : 'Sem resposta');
    [['Tempo', 'score_tempo'], ['Cordialidade', 'score_cordialidade'], ['Proatividade', 'score_proatividade'], ['Clareza', 'score_clareza']].forEach(([nome, k]) => {
        set('mScore' + nome, `${c[k]}/10`);
        document.getElementById('bar' + nome).style.width = `${Math.min(100, c[k] * 10)}%`;
    });

    set('mResumo', c.resumo || 'Sem resumo disponível.');
    document.getElementById('mIaExtra').style.display = c.fonte === 'ia' ? '' : 'none';
    set('mProximoPasso', c.proximo_passo || '—');
    set('mComentario', c.comentario_atendimento || '—');
    const msg = mensagemSugerida(c);
    document.getElementById('mMensagemBox').hidden = !msg;
    set('mMensagem', msg);
    set('mMensagemNota', c.ult_msg_cliente_iso ? janela24h(c) + (janela24h(c).startsWith('📨') ? ' — mande o template e, quando o cliente responder, esta mensagem.' : '') : '');
    document.getElementById('mIaV3').innerHTML = detalhesV3(c);
    const ev = document.getElementById('mEvidencia');
    ev.hidden = !c.evidencia;
    ev.textContent = c.evidencia ? `Base na conversa: “${c.evidencia}”` : '';
    set('mFonte', c.fonte === 'ia'
        ? `${c.validade_ia?.estado === 'desatualizada' ? '⚠️ Análise desatualizada: há alterações posteriores. Confira a conversa antes de agir.' : 'Classificado por IA'} • análise de ${formatDate(c.validade_ia?.em) || 'data não disponível'} • prioridade hoje: ${PRIORITY_LABELS[c.prioridade] || '—'}`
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
}

function renderEstoqueFicha(c) {
    const box = document.getElementById('mEstoqueBox');
    const exatas = c._estoque, naLoja = exatas.length ? [] : c._semAnuncio, alternativas = alternativasEstoque(c);
    const itens = exatas.length ? exatas : alternativas;
    box.hidden = !itens.length && !naLoja.length;
    if (box.hidden) return;
    document.getElementById('mEstoqueTitulo').textContent = exatas.length
        ? `A moto que ${c.nome.split(' ')[0]} procurou está no estoque`
        : naLoja.length ? `A moto que ${c.nome.split(' ')[0]} procurou já está na loja, ainda sem anúncio`
        : `Não temos a moto pedida — parecidas no estoque (${c.categoria})`;
    // Entrou pelo RevendaMais e ainda não foi para o site: sem foto nem link, e a disponibilidade se confirma na loja
    const semAnuncio = naLoja.map(s => `
        <div class="estoque-item estoque-sem-anuncio">
            <span class="estoque-nome">📦 ${esc(s.nome)}</span>
            <span class="estoque-km">${esc([s.cor && s.cor.toLowerCase(), s.km != null && `${fmt(s.km)} km`, `na loja desde ${formatDia(s.entrada)}`].filter(Boolean).join(' • '))}</span>
            <span class="estoque-dossie-estado">Confirme na loja antes de oferecer.</span>
        </div>`).join('');
    document.getElementById('mEstoque').innerHTML = semAnuncio + itens.map(it => `
        <div class="estoque-item">
            <a class="estoque-link" href="${esc(linkDoSite(it.url))}" target="_blank" rel="noopener">
                ${fotoDoSite(it.imagem) ? `<img src="${esc(it.imagem)}" alt="" loading="lazy">` : ''}
                <span class="estoque-nome">${esc(it.nome)}</span>
                <span class="estoque-preco">${esc(it.preco_texto)}</span>
                ${it.km != null ? `<span class="estoque-km">${esc(fmt(it.km))} km</span>` : ''}
            </a>
            ${acoesDossie(it)}
        </div>`).join('');
}

// mensagens.js (~5 MB) só é baixado na primeira vez que alguém abre uma ficha
let mensagensPromise = null;
let modalLeadId = null;

// Mensagens de uma conversa. Com o servidor, pede só a conversa aberta (no celular faz diferença);
// abrindo o arquivo direto, carrega o mensagens.js inteiro uma vez
const conversasCache = {};
async function mensagensDe(id) {
    if (location.protocol.startsWith('http') && !modoServidor) throw new Error('Sem conexão com o servidor');
    if (modoServidor && !window.MENSAGENS) {
        if (!conversasCache[id]) {
            const r = await fetch('/api/conversa/' + encodeURIComponent(id));
            if (!r.ok) throw new Error('conversa indisponível');
            conversasCache[id] = (await r.json()).mensagens || [];
        }
        return conversasCache[id];
    }
    await carregarMensagens();
    return (window.MENSAGENS || {})[id] || [];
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

function renderConversa(c) {
    const box = document.getElementById('mConversa');
    const info = document.getElementById('mConvInfo');
    box.innerHTML = '<p class="empty">Carregando conversa…</p>';
    info.textContent = '';
    const cobertura = document.getElementById('mAudioCoverage');
    cobertura.hidden = true;
    mensagensDe(c.id).then(msgs => {
        if (modalLeadId !== c.id) return;  // outra ficha foi aberta enquanto carregava
        const recebidos = msgs.filter(m => m[2] === 'áudio' && !m[5]);
        const audios = recebidos.filter(m => m[4]).length;
        const totalAudios = recebidos.length;
        const faltam = Math.max(0, totalAudios - audios);
        cobertura.hidden = !totalAudios;
        cobertura.className = faltam ? 'audio-coverage aviso' : 'audio-coverage';
        cobertura.textContent = faltam ? `Conteúdo incompleto: ${faltam} de ${totalAudios} áudios não têm transcrição. A análise pode não considerar o que foi dito neles. Confira os áudios no ChatGuru; recuperação pode exigir uma nova exportação.`
            : `${totalAudios} áudio(s) com transcrição disponível. A validade da análise aparece acima.`;
        info.textContent = `${msgs.length} mensagens${audios ? ` • ${audios} áudio(s) transcrito(s)` : ''}`;
        box.innerHTML = msgs.length ? msgs.map(m => mensagemHTML(m, c)).join('') : '<p class="empty">Sem mensagens para esta conversa.</p>';
        box.scrollTop = box.scrollHeight;  // abre no fim: o que aconteceu por último
    }).catch(() => {
        if (modalLeadId === c.id) box.innerHTML = '<p class="empty">Não foi possível carregar as mensagens. Confira a conexão e reabra a ficha. Se o problema continuar, consulte Atualizações e pendências.</p>';
    });
}

// Uma mensagem da conversa: [quando, autor ('' = cliente), tipo legível, texto, 1 = áudio transcrito, 1 = não entregue]
function mensagemHTML([quando, autor, tipo, texto, transcrito, erro], c) {
    const lado = autor ? 'msg-vendedor' : 'msg-cliente';
    const etiqueta = transcrito ? '🎙️ áudio transcrito' : tipo;
    return `<div class="msg ${lado}${tipo === 'mensagem automática' ? ' msg-auto' : ''}">
        <div class="msg-head"><strong>${esc(autor ? shortName(autor) : c.nome)}</strong> <span>${esc(quando)}</span>
            ${etiqueta ? `<span class="msg-tag">${esc(etiqueta)}</span>` : ''}${erro ? '<span class="msg-tag msg-erro">não entregue</span>' : ''}</div>
        ${texto ? `<div class="msg-text">${esc(texto)}</div>` : ''}
    </div>`;
}

function fichaAberta() {
    return document.getElementById('leadModal').style.display === 'flex';
}

function closeLeadModal() {
    document.getElementById('leadModal').style.display = 'none';
    fecharDialogo('leadModal');
    document.body.style.overflow = atenderAberto() ? 'hidden' : 'auto';   // a ficha pode abrir por cima do atendimento
}

window.openLeadModal = openLeadModal;
window.closeLeadModal = closeLeadModal;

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

    baixarCSV([headers.join(';'), ...rows.map(r => r.join(';'))], 'leads_analise_mr_motos.csv');
}


// ═══════════════════════════════════════════════
// LINKS (ChatGuru / WhatsApp)
// ═══════════════════════════════════════════════

function getChatguruTemplate() {
    try {
        return localStorage.getItem(CHATGURU_STORAGE_KEY) || CHATGURU_URL_TEMPLATE_PADRAO;
    } catch (e) {
        return CHATGURU_URL_TEMPLATE_PADRAO;
    }
}

function chatguruUrl(id) {
    const tpl = getChatguruTemplate();
    return tpl ? tpl.replace('{id}', encodeURIComponent(id)) : '';
}

// Pede o link de qualquer conversa do ChatGuru e troca o Chat_ID (24 hex) por {id}
function configureChatguru() {
    const atual = getChatguruTemplate();
    const input = prompt(
        'Cole o link de QUALQUER conversa aberta no ChatGuru (copie da barra de endereço).\n' +
        'O painel troca o ID daquela conversa pelo de cada lead.\n\n' +
        'Também aceita um modelo com {id}. Deixe vazio para voltar ao padrão.',
        atual
    );
    if (input == null) return false;
    const url = input.trim();
    if (!url) {
        try { localStorage.removeItem(CHATGURU_STORAGE_KEY); } catch (e) {}
        renderTable();
        return false;
    }
    let tpl = url;
    if (!tpl.includes('{id}')) {
        const ids = tpl.match(/[0-9a-f]{24}/gi);
        if (!ids) {
            alert('Não encontrei o ID da conversa nesse link. Abra uma conversa no ChatGuru e copie o endereço completo.');
            return false;
        }
        const last = ids[ids.length - 1];
        const pos = tpl.lastIndexOf(last);
        tpl = tpl.slice(0, pos) + '{id}' + tpl.slice(pos + last.length);
    }
    try {
        localStorage.setItem(CHATGURU_STORAGE_KEY, tpl);
    } catch (e) {
        alert('Não foi possível salvar no navegador. Defina CHATGURU_URL_TEMPLATE_PADRAO no app.js.');
        return false;
    }
    renderTable();
    return true;
}

function whatsappUrl(c) {
    return c.whatsapp ? `https://wa.me/${c.whatsapp}` : '#';
}

function onLeadActionClick(e) {
    const el = e.target.closest('[data-action]');
    if (!el) return;
    e.stopPropagation();
    const c = D.conversas.find(conv => conv.id === el.dataset.id);
    if (!c) return;
    if (el.dataset.action === 'chatguru') {
        if (!getChatguruTemplate()) {
            e.preventDefault();
            if (configureChatguru()) window.open(chatguruUrl(c.id), '_blank', 'noopener');
        }
    } else if (el.dataset.action === 'copy') {
        copyText(c.telefone, el);
    } else if (el.dataset.action === 'msg') {
        copyText(mensagemSugerida(c), el);
    }
}

function copyText(text, el) {
    const done = () => {
        const old = el.textContent;
        el.textContent = '✔';
        setTimeout(() => { el.textContent = old; }, 1200);
        mostrarAviso('Texto copiado.');
    };
    if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(text).then(done, () => fallbackCopy(text, done));
    } else {
        fallbackCopy(text, done);
    }
}

function fallbackCopy(text, done) {
    const ta = document.createElement('textarea');
    ta.value = text;
    const origem = document.activeElement;
    (document.getElementById(dialogosAtivos.at(-1)) || document.body).appendChild(ta);
    ta.select();
    try { if (document.execCommand('copy')) done(); else mostrarAviso('Não foi possível copiar. Selecione o texto e copie manualmente.'); }
    catch (e) { mostrarAviso('Não foi possível copiar. Selecione o texto e copie manualmente.'); }
    ta.remove();
    origem?.focus();
}

function clearFilters() {
    resetLeadFilters();
    drill = null;
    applyFilters();
}


// ═══════════════════════════════════════════════
// FERRAMENTAS: TEMA, FILTROS NO CELULAR, BUSCA E MODO ATENDIMENTO
// ═══════════════════════════════════════════════

function initFerramentas() {
    document.getElementById('btnTema').addEventListener('click', alternarTema);
    atualizarBotaoTema();
    const gf = document.getElementById('globalFilters');
    document.getElementById('gfToggle').addEventListener('click', e => {
        const aberto = gf.classList.toggle('aberto');
        e.currentTarget.setAttribute('aria-expanded', String(aberto));
    });
    document.getElementById('btnBusca').addEventListener('click', abrirBusca);
    const busca = document.getElementById('busca');
    busca.addEventListener('click', e => {
        if (e.target === busca) return fecharBusca();
        const li = e.target.closest('li[data-i]');
        if (li) abrirResultadoBusca(+li.dataset.i);
    });
    const input = document.getElementById('buscaInput');
    input.addEventListener('input', renderBusca);
    input.addEventListener('keydown', e => {
        if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
            e.preventDefault();
            buscaSel = Math.max(0, Math.min(buscaLista.length - 1, buscaSel + (e.key === 'ArrowDown' ? 1 : -1)));
            marcarBusca();
        } else if (e.key === 'Enter' && buscaLista.length) {
            // Sem isso o Enter "cai" no botão × da ficha (que recebe o foco ao abrir) e fecha na hora
            e.preventDefault();
            abrirResultadoBusca(buscaSel);
        }
    });
    document.getElementById('btnAtender').addEventListener('click', abrirAtender);
    ['mouseenter', 'focus'].forEach(ev => document.getElementById('btnAtender').addEventListener(ev, () => dicaDoAtender()));
    document.getElementById('btnAtenderFila').addEventListener('click', abrirAtender);
    document.getElementById('atFechar').addEventListener('click', fecharAtender);
    document.getElementById('atAnterior').addEventListener('click', () => atMover(-1));
    document.getElementById('atProximo').addEventListener('click', () => atMover(1));
    document.getElementById('atCorpo').addEventListener('click', onAtenderClick);
    document.getElementById('atCorpo').addEventListener('input', e => {
        if (e.target.id === 'atObs') guardarRascunhoAtender();
    });
    document.getElementById('atCorpo').addEventListener('change', e => {
        if (e.target.id === 'atData' && e.target.value && atResultado) atRegistrar(atResultado, e.target.value);
    });
}

// ── Tema ──
function alternarTema() {
    const novo = document.documentElement.dataset.theme === 'light' ? 'dark' : 'light';
    document.documentElement.dataset.theme = novo;
    try { localStorage.setItem('mrmotos.tema', novo); } catch (e) {}
    atualizarBotaoTema();
    aplicarTemaGraficos();
    ABAS_DADOS.forEach(t => dirtyTabs.add(t));
    renderTab(currentTab);
}

function atualizarBotaoTema() {
    const claro = document.documentElement.dataset.theme === 'light';
    const b = document.getElementById('btnTema');
    b.textContent = claro ? '🌙' : '☀️';
    b.title = claro ? 'Usar tema escuro' : 'Usar tema claro';
}

// ── Busca (Ctrl+K ou /): qualquer cliente por nome, telefone ou moto, de qualquer aba ──
let buscaLista = [], buscaSel = 0;

function buscaAberta() {
    return !document.getElementById('busca').hidden;
}

function abrirBusca() {
    document.getElementById('busca').hidden = false;
    const input = document.getElementById('buscaInput');
    input.value = '';
    renderBusca();
    abrirDialogo('busca', 'buscaInput');
}

function fecharBusca() {
    document.getElementById('busca').hidden = true;
    fecharDialogo('busca');
}

function renderBusca() {
    const q = document.getElementById('buscaInput').value.toLowerCase().trim();
    const digitos = q.replace(/\D/g, '');
    buscaLista = !q ? [] : D.conversas.filter(c => `${c.nome} ${c.marca} ${c.modelo} ${c.cidade_lead || ''}`.toLowerCase().includes(q)
            || (digitos.length >= 4 && (c.whatsapp || '').includes(digitos)))
        .sort((a, b) => (b.ultima_msg_iso || '').localeCompare(a.ultima_msg_iso || '')).slice(0, 12);
    buscaSel = 0;
    document.getElementById('buscaResultados').innerHTML = buscaLista.map((c, i) => {
        const moto = [c.marca, c.modelo, c.ano].filter(v => v && v !== 'N/I').join(' ') || 'moto não identificada';
        return `<li role="option" data-i="${i}">
            <span class="busca-nome">${esc(c.nome)}</span>
            <span class="badge badge-funnel-${esc(c.funil)}">${esc(FUNNEL_LABELS[c.funil] || c.funil)}</span>
            <span class="busca-sub">${esc(moto)} • ${esc(c.telefone)} • ${esc(shortName(c.vendedor_principal))} • última ${esc(timeAgo(c.ultima_msg_iso))}</span>
        </li>`;
    }).join('') || (q ? '<li class="busca-vazio">Nenhum cliente com esse nome, telefone ou moto.</li>' : '');
    marcarBusca();
}

function marcarBusca() {
    document.querySelectorAll('#buscaResultados li[data-i]').forEach(li => {
        const sel = +li.dataset.i === buscaSel;
        li.classList.toggle('sel', sel);
        li.setAttribute('aria-selected', String(sel));
        if (sel) li.scrollIntoView({ block: 'nearest' });
    });
}

function abrirResultadoBusca(i) {
    const c = buscaLista[i];
    if (!c) return;
    fecharBusca();
    openLeadModal(c.id);
}

// ── Modo atendimento: a fila atual, um cliente por vez, em coluna estreita (cabe ao lado do ChatGuru) ──
let atLista = [], atIdx = 0, atResultado = null;
const atRascunhos = new Map(), atSalvando = new Set();
let atConcluidos = 0;
const AT_TECLAS = Object.keys(RESULTADOS);   // 1 = tentativa, 2 = respondeu, ... (mesma ordem dos botões)

function guardarRascunhoAtender() {
    const c = atAtual(), campo = document.getElementById('atObs');
    if (!c || !campo) return;
    if (campo.value) atRascunhos.set(c.id, campo.value); else atRascunhos.delete(c.id);
}

function controlesAtender(salvando) {
    document.getElementById('atCorpo').setAttribute('aria-busy', String(salvando));
    document.querySelectorAll('#atCorpo [data-resultado],#atCorpo [data-dias],#atCorpo [data-at="pular"],#atData,#atObs,#atAnterior,#atProximo').forEach(el => { el.disabled = salvando; });
}

function atenderAberto() {
    return !document.getElementById('atender').hidden;
}

// A lista que o Modo atendimento percorre: a fila com os filtros que estão na aba Oportunidades
function filaDoAtender() {
    return ordenarFila(filtrarOportunidades(filaRows()));
}

// O número no botão é o tamanho dessa mesma lista. Fora da aba Oportunidades basta contar (sem ordenar),
// para a troca de filtro do topo continuar rápida
function atualizarBotaoAtender(lista = null) {
    const botao = document.getElementById('btnAtender');
    const contagem = document.getElementById('atenderContagem');
    if (!botao || !contagem) return;
    const total = lista ? lista.length : filtrarOportunidades(filaRows()).length;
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
    guardarRascunhoAtender();
    atIdx = (atIdx + passo + atLista.length) % atLista.length;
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
    const corpo = document.getElementById('atCorpo');
    document.getElementById('atPosicao').textContent = atLista.length ? `${atIdx + 1} de ${atLista.length}` : '';
    const c = atAtual();
    if (!c) {
        corpo.innerHTML = `<div class="at-fim"><h2 id="atNome">${atConcluidos ? 'Atendimentos desta fila registrados' : 'Nenhum cliente neste filtro'}</h2>
            <p>${atConcluidos ? `${atConcluidos} contato(s) registrado(s) nesta sessão. ` : ''}Confira o grupo, a prioridade e a janela em Oportunidades para ver outras pendências.</p>
            <button type="button" class="btn-export" data-at="sair">Voltar ao painel</button></div>`;
        return;
    }
    const est = cadencia(c);
    const moto = [c.marca, c.modelo, c.ano].filter(v => v && v !== 'N/I').join(' ') || 'Moto não identificada';
    const msg = mensagemSugerida(c);
    const r = ultimaRetomada(c);
    corpo.innerHTML = `
        <div class="at-situacao cadencia-${esc(est.estado)}">${esc(est.texto)}</div>
        <div class="at-cabeca">
            <span class="badge badge-prio-${esc(c.prioridade)}">${esc(PRIORITY_LABELS[c.prioridade] || '—')}</span>
            <h2 id="atNome">${esc(c.nome)}</h2>
            <div class="at-sub">${esc(c.telefone)} • ${esc(shortName(c.vendedor_principal))}${c.cidade_lead ? ' • ' + esc(c.cidade_lead) : ''}</div>
        </div>
        <div class="at-moto"><strong>${esc(moto)}</strong> <span class="badge badge-funnel-${esc(c.funil)}">${esc(FUNNEL_LABELS[c.funil] || c.funil)}</span> ${tagEstoque(c)}</div>
        <div class="at-acoes">
            <a class="btn-action btn-chatguru" data-action="chatguru" data-id="${esc(c.id)}" href="${esc(chatguruUrl(c.id) || '#')}" target="_blank" rel="noopener">💬 ChatGuru <kbd>O</kbd></a>
            <a class="btn-action btn-whatsapp" href="${esc(whatsappUrl(c))}" target="_blank" rel="noopener">📱 WhatsApp</a>
            <button type="button" class="btn-action" data-action="copy" data-id="${esc(c.id)}">📋 Telefone</button>
            <button type="button" class="btn-action" data-ficha="${esc(c.id)}">📄 Ficha</button>
        </div>
        ${dossieNoAtendimento(c)}
        ${msg ? `<div class="mensagem-box">
            <div class="mensagem-head"><strong>💬 Mensagem sugerida</strong>
                <button type="button" class="btn-action" data-at="copiar">📋 Copiar <kbd>C</kbd></button></div>
            <p class="mensagem-texto">${esc(msg)}</p>
            ${c.ult_msg_cliente_iso ? `<p class="mensagem-nota">${esc(janela24h(c))}</p>` : ''}
        </div>` : ''}
        <p class="at-bloco"><strong>Resumo:</strong> ${esc(c.resumo || '—')}</p>
        <p class="at-bloco"><strong>Próximo passo:</strong> ${esc(c.proximo_passo || '—')}</p>
        <dl class="ia-detalhes">${detalhesV3(c)}</dl>
        <div class="at-ultimas" id="atUltimas"><p class="empty-inline">Carregando as últimas mensagens…</p></div>
        <div class="at-registro">
            <div class="at-registro-titulo">O que aconteceu? <span class="at-dica">teclas 1–${AT_TECLAS.length}</span></div>
            <div class="at-resultados">${AT_TECLAS.map((k, i) => `<button type="button" class="at-resultado" data-resultado="${k}">
                <kbd>${i + 1}</kbd> ${RESULTADOS[k].icone} ${esc(RESULTADOS[k].label)}</button>`).join('')}</div>
            <div class="at-data" id="atDataBox" hidden>
                <span id="atDataLabel">Quando?</span>
                <button type="button" class="btn-secondary" data-dias="1">Amanhã</button>
                <button type="button" class="btn-secondary" data-dias="3">Em 3 dias</button>
                <button type="button" class="btn-secondary" data-dias="7">Em 7 dias</button>
                <input type="date" id="atData" min="${hojeISO()}" aria-label="Outra data">
            </div>
            <input type="text" id="atObs" maxlength="300" aria-label="Observação (opcional)" value="${esc(atRascunhos.get(c.id) || '')}" placeholder="Observação (opcional): ex.: vai ver com a esposa">
            <p class="form-erro" id="atErro" role="alert" hidden></p>
            ${r ? `<p class="at-ultimo-registro">Último registro: ${esc(descricaoRetomada(r))}</p>` : ''}
        </div>
        <button type="button" class="btn-link at-pular" data-at="pular">Pular por agora → <kbd>J</kbd></button>`;
    controlesAtender(atSalvando.has(c.id));
    mensagensDe(c.id).then(todas => {
        if (atLista[atIdx] !== c.id) return;
        const msgs = todas.slice(-4);
        document.getElementById('atUltimas').innerHTML = msgs.length
            ? `<div class="at-ultimas-titulo">Últimas mensagens</div>${msgs.map(m => mensagemHTML(m, c)).join('')}` : '';
    }).catch(() => { const el = document.getElementById('atUltimas'); if (el) el.innerHTML = ''; });
}

function onAtenderClick(e) {
    if (e.target.closest('[data-action]')) return onLeadActionClick(e);   // telefone, ChatGuru
    const b = e.target.closest('[data-at], [data-resultado], [data-dias]');
    if (!b) return;
    if (b.dataset.at === 'sair') return fecharAtender();
    if (b.dataset.at === 'pular') return atMover(1);
    if (b.dataset.at === 'copiar') return copyText(mensagemSugerida(atAtual()), b);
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
    if (k === 'c' && mensagemSugerida(c)) return copyText(mensagemSugerida(c), document.querySelector('[data-at="copiar"]') || document.createElement('span'));
    if (k === 'o') return window.open(chatguruUrl(c.id), '_blank', 'noopener');
    const n = parseInt(e.key, 10);
    if (n >= 1 && n <= AT_TECLAS.length) atRegistrar(AT_TECLAS[n - 1]);
}

// Um clique registra: resultados com prazo padrão salvam na hora; "chamar depois" e "visita" pedem a data;
// "comprou" abre a janela completa (moto, valor e data da venda)
async function atRegistrar(k, proximo) {
    const c = atAtual();
    const o = RESULTADOS[k];
    if (!c || !o || atSalvando.has(c.id)) return;
    guardarRascunhoAtender();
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
    const erro = document.getElementById('atErro');
    atSalvando.add(c.id);
    controlesAtender(true);
    erro.hidden = false;
    erro.textContent = 'Salvando registro…';
    try {
        await gravarRetomada(c, { resultado: k, proximo_em: proximoEm, obs: document.getElementById('atObs').value.trim() });
        atRascunhos.delete(c.id);
        document.getElementById('atObs').value = '';
        atConcluidos++;
        mostrarAviso(`✔ ${c.nome}: ${o.label.toLowerCase()}${proximoEm ? ` • volta em ${formatDia(proximoEm)}` : ''}`);
        aoMudarRegistros();   // tira o cliente da lista e mostra o próximo (atSincronizar)
        if (atAtual()?.id === c.id) atSincronizar(true);
        const titulo = document.getElementById('atNome');
        titulo.tabIndex = -1; titulo.focus();
    } catch (err) {
        erro.textContent = err.message;
        erro.hidden = false;
    } finally {
        atSalvando.delete(c.id);
        controlesAtender(false);
    }
}

let avisoTimer = null;
function mostrarAviso(texto) {
    const el = document.getElementById('aviso');
    el.textContent = texto;
    el.hidden = false;
    clearTimeout(avisoTimer);
    avisoTimer = setTimeout(() => { el.hidden = true; }, 3500);
}


// ═══════════════════════════════════════════════
// UTILITÁRIOS
// ═══════════════════════════════════════════════

// [[chave, quantidade], ...] do maior para o menor
function contar(rows, keyFn) {
    const m = new Map();
    rows.forEach(r => { const k = keyFn(r); if (k != null && k !== '') m.set(k, (m.get(k) || 0) + 1); });
    return [...m.entries()].sort((a, b) => b[1] - a[1]);
}

function pct(n, total) {
    return total ? Math.round(n / total * 100) + '%' : '—';
}

function pctN(v) {
    return v == null ? '—' : Math.round(v * 100) + '%';
}

function formatDia(iso) {
    if (!iso) return '—';
    const [y, m, d] = iso.slice(0, 10).split('-');
    return `${d}/${m}/${y}`;
}

function formatDate(iso) {
    if (!iso) return '—';
    const [d, t] = iso.split('T');
    const [y, m, day] = d.split('-');
    return `${day}/${m}/${y.slice(2)} ${t || ''}`.trim();
}

// Tempo relativo à data da exportação (não ao "hoje" de quem abre o painel)
function timeAgo(iso) {
    if (!iso) return '—';
    // Por dia do calendário (como diasEntre), não por 24h corridas: uma mensagem de ontem às 23h
    // não pode aparecer como "hoje" só porque ainda não completou 24h.
    const days = diasEntre(iso.slice(0, 10), hojeISO());   // hoje de verdade, não a data da última exportação
    if (days <= 0) return 'hoje';
    if (days === 1) return 'há 1 dia';
    return `há ${days} dias`;
}

function urgencyClass(u) {
    return 'badge-urgency-' + (u || 'baixa').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/ /g, '-');
}

function csvCell(v) {
    if (v == null) return '';
    let s = String(v);
    // Texto que começa com = + - @ vira fórmula no Excel: o apóstrofo faz ele ficar como texto
    if (typeof v === 'string' && /^[=+\-@\t\r]/.test(s)) s = "'" + s;
    return /[;"\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

function median(arr) {
    const s = [...arr].sort((a, b) => a - b);
    const mid = Math.floor(s.length / 2);
    return s.length % 2 ? s[mid] : (s[mid - 1] + s[mid]) / 2;
}

function fmt(n) {
    if (n == null) return '—';
    return n.toLocaleString('pt-BR');
}

function formatMinutes(min) {
    if (min == null || min < 0) return '—';
    const total = Math.round(min);  // arredonda antes de dividir: evita "12h60"
    if (total < 60) return total + 'min';
    if (total >= 1440) {
        const dias = (total / 1440).toFixed(1).replace('.', ',').replace(',0', '');
        return dias + (dias === '1' ? ' dia' : ' dias');
    }
    const h = Math.floor(total / 60);
    const m = total % 60;
    return h + 'h' + (m > 0 ? m.toString().padStart(2, '0') : '');
}

function shortName(name) {
    if (!name) return '—';
    return name
        .replace('Supervisão de Vendas - ', '')
        .replace(' - Consultor de Vendas', '')
        .replace('Consultor de Vendas - ', '')
        .replace(' - Consultora de Vendas MR Motos', '')
        .replace(' Vendedor', '')
        .replace('Marcelo - Análise de Chats por IA', 'Marcelo')
        .trim();
}

// Texto seguro para HTML, inclusive dentro de atributos (title="…", value="…"): aspas também são
// trocadas. Nome do cliente vem do perfil do WhatsApp e observações são digitadas pelo time.
const ESC_MAP = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
function esc(str) {
    if (str == null || str === '') return '';
    return String(str).replace(/[&<>"']/g, ch => ESC_MAP[ch]);
}

function getUnique(arr, field) {
    return [...new Set(arr.map(item => item[field]))].filter(Boolean).sort();
}

function populateFilter(selectId, values) {
    const sel = document.getElementById(selectId);
    values.forEach(v => {
        const opt = document.createElement('option');
        if (typeof v === 'object') {
            opt.value = v.value;
            opt.textContent = v.label;
        } else {
            opt.value = v;
            opt.textContent = v;
        }
        sel.appendChild(opt);
    });
}

function debounce(fn, delay) {
    let timer;
    return (...args) => {
        clearTimeout(timer);
        timer = setTimeout(() => fn(...args), delay);
    };
}
