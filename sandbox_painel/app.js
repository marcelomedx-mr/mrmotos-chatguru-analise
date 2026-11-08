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
// Conversa lida do SellFlux (spec 010): Chat_ID "sf_<id>" abre no SellFlux, no endereço /chats/<id>.
const SELLFLUX_URL_TEMPLATE_PADRAO = 'https://app.vertachat.com/chats/{id}';
const FILTROS_STORAGE_KEY = 'mrmotos.filtrosGlobais';
const RETOMADOS_STORAGE_KEY = 'mrmotos.retomados';   // formato antigo, migrado para RETOMADAS
const RETOMADAS_STORAGE_KEY = 'mrmotos.retomadas';
const VENDAS_STORAGE_KEY = 'mrmotos.vendas';
const METAS_STORAGE_KEY = 'mrmotos.metas';
const ABA_STORAGE_KEY = 'mrmotos.abaAtual';

// Horário comercial usado para separar "dentro" e "fora" do horário (dia_semana: 0 = segunda). O de hoje vem do servidor
// (data.js "horario_loja", que o gerente edita na Gestão; spec 019); sem ele, seg a sex 8h–18h e sáb 8h–12h (gerente.js)
const HORARIO_COMERCIAL = gerHorarioDaTela(D.horario_loja);

// Dois "hoje" diferentes, de propósito:
//  • REF = data da última mensagem exportada. Vale para a ANÁLISE por período (7/30/90 dias, safras,
//    comparação com o período anterior) e para o aviso de dados velhos: janelas do mesmo tamanho sobre
//    os dados que existem. Sem isso, com a exportação atrasada, "últimos 7 dias" teria só 5 de dados.
//  • O dia de hoje de verdade (hojeISO) vale para tudo que é prazo e recência de um cliente: "últ. há X
//    dias", quantos dias o cliente está parado, retornos combinados. Um sábado exportado não pode
//    continuar sendo "hoje" na segunda-feira.
const REF = new Date(D.meta.data_referencia_iso || Date.now());
//  • DIA_BASE = o "dia da base" das visões do dia (retomadas feitas, fim do gráfico de vendas): com o SellFlux junto,
//    vai da exportação do ChatGuru (REF) à última leitura do SellFlux, cada origem pelo seu "até" (intervaloDoDia).
const DIA_BASE = intervaloDoDia(D.meta);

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
    if (G.dias === 'hoje') { aplicarPreset('hoje', false); syncGlobalInputs(); }   // "Hoje" anda junto com o dia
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
let oppListaIds = [];   // a fila de Oportunidades da tela (todas as páginas), para as setas da ficha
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
// Número do checklist de cada pessoa (spec 018): o gerente vê o de todos; o vendedor, o próprio e o do time (sem virar
// ranking). Abrindo o arquivo direto, sem servidor, é o computador da loja: vale como gerente
const gerenteDoChecklist = () => ehGerenteAtual || !location.protocol.startsWith('http');
const verChecklistDe = v => checklistVisivel(v, { gerente: gerenteDoChecklist(), eu: vendedorAtual });
// Sem ranking (decisão do dono de 08/11/2026, spec 019 C): a linha de cada pessoa no placar, nas boas práticas, nas metas
// e nos gráficos por vendedor. O gerente vê todos, em ordem alfabética e sem vermelho por pessoa; o vendedor, só a
// própria linha; o login sem vendedor e sem ser gerente, só o time. A mesma regra do checklist (checklistVisivel)
const verLinhaDe = verChecklistDe;
let escopoCarteira = false;   // login que só enxerga as próprias conversas: comparações com a loja toda não fazem sentido
const AJUSTES_STORAGE_KEY = 'mrmotos.ajustesLeads';
let ajustesLeads = lerLocal(AJUSTES_STORAGE_KEY);
let ultimoUso = { meses: {}, nota: 'Consumo disponível com o servidor do painel.' };

// ── CHART DEFAULTS ───────────────────────────────
// Sem o Chart.js (arquivo ausente), o painel segue funcionando: só os gráficos ficam em branco
const TEM_GRAFICOS = typeof Chart !== 'undefined';
if (TEM_GRAFICOS) {
    // Visual Apple: fonte do sistema, grade de fio fino, barras arredondadas, dica no formato de popover
    Chart.defaults.color = '#98989f';
    Chart.defaults.font.family = "-apple-system, BlinkMacSystemFont, 'SF Pro Text', 'Segoe UI Variable Text', 'Segoe UI', system-ui, sans-serif";
    Chart.defaults.font.size = 12;
    Chart.defaults.plugins.legend.labels.padding = 16;
    Chart.defaults.plugins.legend.labels.usePointStyle = true;
    Chart.defaults.plugins.legend.labels.pointStyle = 'circle';
    Chart.defaults.plugins.legend.labels.boxWidth = 8;
    Chart.defaults.plugins.legend.labels.boxHeight = 8;
    Chart.defaults.plugins.tooltip.backgroundColor = '#2c2c2e';
    Chart.defaults.plugins.tooltip.borderColor = 'rgba(84,84,88,0.65)';
    Chart.defaults.plugins.tooltip.borderWidth = 0.5;
    Chart.defaults.plugins.tooltip.cornerRadius = 10;
    Chart.defaults.plugins.tooltip.padding = 12;
    Chart.defaults.plugins.tooltip.boxPadding = 4;
    Chart.defaults.plugins.tooltip.usePointStyle = true;
    Chart.defaults.plugins.tooltip.titleFont = { weight: '600' };
    Chart.defaults.elements.bar.borderRadius = 6;
    // Movimento (revisão de animação da spec 019): o padrão do Chart.js anima 1 s a cada redesenho, e o gráfico redesenha
    // a cada filtro trocado. Fica no limite de UI (250 ms, saída forte) e some com o movimento reduzido
    Chart.defaults.animation.duration = matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 250;
    Chart.defaults.animation.easing = 'easeOutQuart';
    Chart.defaults.elements.bar.borderSkipped = 'start';
    Chart.defaults.elements.line.tension = 0.35;
    Chart.defaults.elements.line.borderWidth = 2.5;
    Chart.defaults.elements.point.radius = 0;
    Chart.defaults.elements.point.hoverRadius = 5;
    Chart.defaults.elements.point.hitRadius = 12;
    Chart.defaults.elements.arc.borderWidth = 2;
    Chart.defaults.elements.arc.borderColor = '#1c1c1e';
    Chart.defaults.scale.border.display = false;
    // Só a cor: substituir o objeto grid apaga lineWidth, e o Chart.js usa a espessura da grade
    // para posicionar a base das barras (sem ela a base vira NaN e as barras não aparecem)
    Chart.defaults.scale.grid.color = 'rgba(142,142,147,0.08)';
    Chart.defaults.maintainAspectRatio = false;
    // Painel de trabalho: a cada filtro o número aparece na hora, sem a animação de entrada
    Chart.defaults.animation = false;
}

// Cores dos gráficos acompanham o tema claro/escuro (tema.js escolhe antes de a página desenhar)
function aplicarTemaGraficos() {
    if (!TEM_GRAFICOS) return;
    const claro = document.documentElement.dataset.theme === 'light';
    Chart.defaults.color = claro ? '#6c6c70' : '#98989f';
    Object.assign(Chart.defaults.plugins.tooltip, {
        backgroundColor: claro ? 'rgba(255,255,255,0.98)' : 'rgba(44,44,46,0.98)',
        borderColor: claro ? 'rgba(60,60,67,0.18)' : 'rgba(84,84,88,0.65)',
        titleColor: claro ? '#1d1d1f' : '#ffffff', bodyColor: claro ? '#3c3c43' : 'rgba(235,235,245,0.85)',
    });
    Chart.defaults.elements.arc.borderColor = claro ? '#ffffff' : '#1c1c1e';
    Chart.defaults.scale.grid.color = claro ? 'rgba(60,60,67,0.10)' : 'rgba(84,84,88,0.40)';
}
aplicarTemaGraficos();

// Cores do sistema da Apple, na ordem em que a Apple as usa em gráficos
const PALETTE = [
    '#0a84ff', '#30d158', '#ff9f0a', '#ff453a', '#64d2ff',
    '#bf5af2', '#ff375f', '#ffd60a', '#00c7be', '#5e5ce6',
    '#ac8e68', '#8e8e93',
];

const FUNNEL_COLORS = {
    sem_atendimento: '#8e8e93',
    primeiro_contato: '#0a84ff',
    sondagem: '#0a84ff',
    simulacao: '#bf5af2',
    proposta: '#ffcc00',
    negociacao: '#ff9500',
    fechamento: '#30d158',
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
    { key: 'vendido', label: 'Vendido', color: '#30d158' },
    { key: 'aberto', label: 'Em aberto (prioridade alta/média)', color: '#0a84ff' },
    { key: 'estoque', label: 'Perdido: sem estoque', color: '#ff453a' },
    { key: 'dinheiro', label: 'Perdido: preço/crédito/pagamento', color: '#ffcc00' },
    { key: 'silencio', label: 'Parou (cliente ou vendedor sumiu)', color: '#8e8e93' },
    { key: 'outros', label: 'Outros motivos', color: '#bf5af2' },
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

// "MT-07", "MT 07" e "mt07" viram a mesma chave. Guardada por texto: a abertura do painel chamava esta função
// centenas de milhares de vezes com os mesmos nomes (4.800 conversas × estoque, a cada aplicarVendas) — 2026-10-23
// O guardado fica na própria função: os testes copiam só ela (tests/captacao_match.js)
function modeloKey(m) {
    if (!m || m === 'N/I') return '';
    const guardadas = modeloKey.guardadas || (modeloKey.guardadas = new Map());
    let chave = guardadas.get(m);
    if (chave === undefined) {
        chave = m.toUpperCase().replace(/[^A-Z0-9]/g, '');
        if (guardadas.size < 50000) guardadas.set(m, chave);
    }
    return chave;
}

const MODELOS = {};  // chave → { nome, marca } mais frequentes
// Do RevendaMais (pela central de estoque): motos que já estão na loja sem anúncio e as vendas lançadas.
// Ficam aqui em cima porque aplicarVendas(), chamada logo abaixo, já as consulta (vazias até carregarEstoque()).
const SEM_ANUNCIO = [];
const VENDAS_RM = [];
const DEVOLUCOES_RM = [];   // devoluções lançadas no RevendaMais (só modelo, ano e dia), para o gráfico semanal
if (typeof window !== 'undefined') {
    window.VENDAS_RM = VENDAS_RM;
    window.DEVOLUCOES_RM = DEVOLUCOES_RM;
}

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

// Moto do estoque (e = { it, nome, marca } em chave de modelo) que serve ao lead de chave mk: o modelo dele no nome da
// moto, com a marca batendo quando conhecida, ou a chave dele entre as que cruzarEstoque deu à moto (nome curto do
// site: estoque "CB600F" × lead "CB 600F Hornet"). Sem a 2ª parte, aplicarVendas desfazia esse cruzamento: a moto
// contava o lead em "quem procurou" e o lead ficava sem a moto (sem "em estoque" nem "Chegou") — 2026-11-08
function motoServeAoLead(e, mk, marca) {
    return (e.nome.includes(mk) && (marca === null || marca === e.marca)) || (e.it._chaves || []).includes(mk);
}

// _venda conserva a hipótese de fechamento para a fila; indicadores usam confirmação do time.
// Chamada de novo sempre que alguém confirma ou nega uma venda.
function aplicarVendas() {
    // Chaves do estoque uma vez por chamada, e não uma vez por conversa (4.800 × estoque). Feitas só na primeira
    // conversa que precisa: a 1ª chamada (prepararConversas) acontece antes de ESTOQUE existir
    let chavesEstoque = null;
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
        if (c._estoque) {
            const marca = c.marca === 'N/I' || !c.marca ? null : modeloKey(c.marca);
            c._estoque = c._mk.length >= 3 && /[A-Z]/.test(c._mk)
                ? (chavesEstoque ||= ESTOQUE.map(it => ({ it, nome: modeloKey(it.nome), marca: modeloKey(it.marca) })))
                    .filter(e => motoServeAoLead(e, c._mk, marca)).map(e => e.it) : [];
        }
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
    // O que cada conversa tem não muda de uma venda do RevendaMais para outra: separa uma vez só (mesma ordem)
    const comVenda = [], abertas = [];
    D.conversas.forEach(c => {
        if (c.tipo_negocio === 'venda_para_loja' || c.tipo_negocio === 'consignacao') return;
        const venda = vendaConfirmada(c);
        if (venda) comVenda.push({ c, venda, motoVendida: pedacosModelo(venda.moto) });
        else if (!vendas[c.id] && c._proposta && (c.ultima_msg_iso || '').slice(0, 10)) abertas.push(c);
    });
    VENDAS_RM.forEach(v => {
        v._confirmada = null;
        v._candidatos = [];
        const candidatos = [];
        for (const { c, venda, motoVendida } of comVenda) {
            if (v._confirmada) break;
            if (usadas.has(c.id)) continue;
            const mesmaMoto = casaVeiculoRM(c, v) || (v._modelo.size > 0 && [...v._modelo].every(p => motoVendida.has(p)));
            if (mesmaMoto && venda.data && Math.abs(diasEntre(venda.data, v.data)) <= VENDA_RM_FOLGA_DATA) v._confirmada = c;
        }
        if (!v._confirmada) abertas.forEach(c => {
            if (usadas.has(c.id) || !casaVeiculoRM(c, v)) return;
            const ultima = c.ultima_msg_iso.slice(0, 10);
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
const MOTIVO_SAIDA = { venda: 'Vendida', devolucao: 'Devolvida' };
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
    redesenharAbaAtual();
}

// Com o servidor, o estoque vem ao vivo da central (sistema de Dossiê: site + RevendaMais). O que veio no
// data.js fica de reserva: servidor antigo (ainda sem a rota), fora do ar ou painel aberto como arquivo.
let estoqueAoVivo = false;      // /api/estoque já respondeu nesta sessão
let estoqueFalhou = false;      // respondia e parou: a tela mantém a última leitura e oferece tentar de novo
let assinaturaEstoque = '';
let ultimaBuscaEstoque = 0;
let intervaloEstoque = null;

// Duas telas pedindo o estoque ao mesmo tempo (abertura do painel na aba Estoque) usam a mesma leitura
let estoqueEmCurso = null;
function buscarEstoque(forcar = false) {
    if (estoqueEmCurso) return estoqueEmCurso;
    estoqueEmCurso = buscarEstoqueAgora(forcar).finally(() => { estoqueEmCurso = null; });
    return estoqueEmCurso;
}

async function buscarEstoqueAgora(forcar = false) {
    if (!location.protocol.startsWith('http') || (!forcar && Date.now() - ultimaBuscaEstoque < 30000)) return;
    ultimaBuscaEstoque = Date.now();
    if (!intervaloEstoque) intervaloEstoque = setInterval(() => { if (!document.hidden) buscarEstoque(); }, 5 * 60000);
    const antes = `${estoqueAoVivo}|${estoqueFalhou}`;
    try {
        const r = await pedirAPI('/api/estoque', { signal: AbortSignal.timeout(10000) });
        if (sessaoTerminou(r)) { definirConexao('expirada'); return; }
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
        redesenharAbaAtual();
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
// Baixou o preço (2026-10-21; regras em operacao.js): a moto que o cliente pediu baixou nos últimos 7 dias e
// ele está parado desde antes da baixa. Mesmos cortes do aviso de chegada. A data de referência é a do estoque.
const diaDaBaixa = () => DIA_ESTOQUE || hojeISO();
const avisarBaixa = R => quemAvisarBaixa(R, diaDaBaixa(), podeAvisarChegada);
const baixaDoLead = c => avisarBaixa([c])[0] || null;
const querBaixou = c => !!baixaDoLead(c);

// Pós-venda e recompra (2026-10-21; regras em operacao.js): quem comprou recebe o contato de satisfação e avaliação
// (7 a 20 dias), de indicação (30 a 59) e a oferta de troca (12 a 24 meses). Ignora o período do topo (as janelas
// são contadas da compra), mas respeita vendedor, canal e o login de carteira.
const LINK_AVALIACAO_GOOGLE = '';   // link de avaliação da loja no Google; vazio = a mensagem pede sem o link
const posVendaDoDia = R => quemPosVenda(R, hojeISO(), dataDaVenda, c => retomadas[c.id] || []);
const posVendaDoLead = c => posVendaDoDia([c])[0] || null;
const querPosVenda = c => !!posVendaDoLead(c);
// Recontato por motivo de perda (2026-10-21; regras em operacao.js): crédito reprovado (30 a 45 dias), só pesquisando
// (60 a 120) e desistiu por falta quando chega moto parecida. Ignora o período do topo (são clientes parados há
// semanas) e respeita vendedor, canal e carteira. Fica de fora quem o time já encerrou (sem interesse, comprou) ou
// tem retorno combinado para uma data futura; "financiamento negado" sem data não bloqueia: é o caso de tentar de novo.
function bloqueadoPorRegistro(c) {
    const r = retomadaAtiva(c);
    return !!r && (r.resultado === 'perdido' || r.resultado === 'comprou' || (!!r.proximo_em && r.proximo_em > hojeISO()));
}
const podeRecontatar = c => podeAvisarChegada(c) && !bloqueadoPorRegistro(c);
// Moto parecida que acabou de chegar: mesma categoria, preço até 10% acima do que ele disse que pode pagar (a regra das
// alternativas do estoque), só quando o modelo exato não está no estoque; mesma marca e ano mais perto primeiro
function motoParecidaNova(c) {
    if (c.gargalo_cod !== 'SEM_ESTOQUE' || c._estoque.length || !c.categoria || c.categoria === 'Não identificada') return null;
    const orc = c.criterios && c.criterios.orcamento_max;
    const ano = parseInt(String(c.ano).match(/(19|20)\d{2}/)?.[0]) || null;
    const custo = it => (it.marca && c.marca && it.marca.toUpperCase() === c.marca.toUpperCase() ? 0 : 5) + (ano && it.ano_modelo ? Math.abs(it.ano_modelo - ano) : 3);
    const it = ESTOQUE.filter(it => chegouAgora(it) && it._categoria === c.categoria && !(orc && it.preco && it.preco > orc * 1.1))
        .sort((a, b) => custo(a) - custo(b))[0];
    return it ? { it, desde: it.desde } : null;
}
const recontatosDoDia = R => quemRecontatar(R, hojeISO(), podeRecontatar, motoParecidaNova, c => retomadas[c.id] || []);
const recontatoDoLead = c => recontatosDoDia([c])[0] || null;
const querRecontato = c => !!recontatoDoLead(c);
function mensagemRecontato(c, r) {
    const nome = primeiroNome(c);
    const oi = `Oi${nome ? ' ' + nome : ''}! `;
    const pedida = [c.marca, c.modelo].filter(v => v && v !== 'N/I').join(' ');
    if (r.motivo === 'parecida') {
        const it = r.it;
        return `${oi}Da última vez não tínhamos a ${pedida || 'moto que você procurava'}, mas chegou uma ${it.nome}`
            + `${it.preco_texto ? ' por ' + it.preco_texto : ''}${it.url ? ': ' + it.url : ''}. É da mesma categoria e pode te atender. `
            + 'Quer que eu te mande fotos e uma simulação?';
    }
    if (r.motivo === 'fin') {
        return `${oi}Lembrei de você: da última vez o financiamento não foi aprovado. As condições dos bancos mudam, e dá para `
            + `tentar de novo em outro banco, com uma entrada maior ou com avalista. Quer que eu faça uma nova simulação${pedida ? ' da ' + pedida : ''}?`;
    }
    return `${oi}Tudo bem? Faz uns ${Math.round(r.dias / 30)} meses que você olhou${pedida ? ' a ' + pedida : ' motos'} com a gente. `
        + 'Ainda está pensando em moto? Chegaram novidades no estoque e posso te mandar as opções.';
}

function motoComprada(c) {
    return vendaConfirmada(c)?.moto || [c.marca, c.modelo].filter(v => v && v !== 'N/I').join(' ') || 'moto';
}
function mensagemPosVenda(c, pv) {
    const nome = primeiroNome(c);
    const oi = `Oi${nome ? ' ' + nome : ''}! Aqui é da MR Motos. `;
    const moto = motoComprada(c);
    if (pv.etapa.id === 'satisfacao') {
        const semanas = ['uma semana', 'duas semanas', 'três semanas'][Math.min(2, Math.max(0, Math.round(pv.dias / 7) - 1))];
        return `${oi}Já faz ${semanas} que você levou a ${moto}: está tudo certo com ela? Se puder, deixa uma avaliação `
            + `pra gente no Google${LINK_AVALIACAO_GOOGLE ? ': ' + LINK_AVALIACAO_GOOGLE : ''}. Ajuda muito a loja!`;
    }
    if (pv.etapa.id === 'indicacao') {
        return `${oi}Como está a ${moto}? Se algum amigo ou parente estiver procurando moto, pode indicar a gente: `
            + 'cuidamos dele do mesmo jeito que cuidamos de você.';
    }
    const anos = pv.dias >= 700 ? 'quase dois anos' : pv.dias >= 540 ? 'um ano e meio' : 'um ano';
    return `${oi}Já faz ${anos} que você está com a ${moto}. Quer saber quanto ela vale hoje na troca por uma mais nova? `
        + 'Chegaram motos novas no estoque.';
}
// A moto já está na loja (entrada no RevendaMais) e só falta o anúncio: dá para avisar antes de ir para o site.
// Só quando nenhuma unidade do modelo está anunciada; com unidade no site, o cliente já tem o que ver
const esperaSemAnuncio = c => podeAvisarChegada(c) && !c._estoque.length && c._semAnuncio.length > 0;


// Mensagem para copiar e colar no ChatGuru: a que a IA escreveu para a conversa; se a moto que o cliente
// pediu chegou (ou voltou) ao estoque, junta a moto, o preço e o link do site. Com dossiê aprovado, apresenta o
// PDF (km, preço e anúncio da versão aprovada); moto que já está na loja sem anúncio também vira aviso.
function mensagemSugerida(c) {
    return mensagemSugeridaComOrigem(c).texto;
}

// A mensagem e de onde ela veio (spec 019: o "copiou" vai para o servidor só com a origem, nunca com o texto; as origens
// são as de servidor.ORIGENS_MENSAGEM, conferidas em tests/test_gerente_tela_019.py)
function mensagemSugeridaComOrigem(c) {
    const pv = posVendaDoLead(c);
    if (pv) return { texto: mensagemPosVenda(c, pv), origem: 'pos_venda' };   // quem comprou: a da etapa de pós-venda
    const it = c._estoque.find(chegouAgora) || (perdeuPorFaltaTemAgora(c) ? c._estoque[0] : null);
    const nome = primeiroNome(c);
    const oi = `Oi${nome ? ' ' + nome : ''}! `;
    if (it) {
        const verbo = chegouAgora(it) ? 'Chegou' : 'Temos';
        if (dossieAprovado(it) && it.dossie.mensagem) {
            const corpo = it.dossie.mensagem.split('\n').slice(1).join('\n');   // sem a saudação do Dossiê
            return { texto: `${c.mensagem ? c.mensagem + '\n\n' : oi}${verbo} a ${it.nome}: segue o dossiê em PDF.\n${corpo}`, origem: 'dossie' };
        }
        const linha = `${it.nome}${it.preco_texto ? ' por ' + it.preco_texto : ''}: ${it.url}`;
        return { texto: c.mensagem ? `${c.mensagem}\n\n${verbo} a ${linha}` : `${oi}${verbo} a ${linha}. Quer que eu te mande fotos e uma simulação?`, origem: 'chegou' };
    }
    const baixa = baixaDoLead(c);
    if (baixa) {
        const { it: m, baixa: b } = baixa;
        const aviso = `Boa notícia: a ${m.nome} baixou de ${reais(b.de)} para ${reais(b.para)}${m.url ? ` (${m.url})` : ''}. `
            + (baixa.achouCaro ? 'Ficou mais perto do que você queria pagar. Quer que eu refaça a simulação?' : 'Quer que eu te mande uma simulação com o preço novo?');
        return { texto: c.mensagem ? `${c.mensagem}\n\n${aviso}` : oi + aviso, origem: 'baixa_preco' };
    }
    const rec = recontatoDoLead(c);
    if (rec) return { texto: mensagemRecontato(c, rec), origem: 'recontato' };   // recontato: a mensagem é a do motivo
    if (esperaSemAnuncio(c)) {
        const s = c._semAnuncio[0];
        const chegou = `Chegou uma ${s.nome}${s.cor ? ', ' + s.cor.toLowerCase() : ''} aqui na loja. Ainda nem foi para o site: quer que eu te mande fotos e os detalhes?`;
        return { texto: c.mensagem ? `${c.mensagem}\n\n${chegou}` : oi + chegou, origem: 'sem_anuncio' };
    }
    return { texto: c.mensagem || '', origem: 'ia' };
}

// Copiar a mensagem sugerida: depois de copiar, o servidor anota quem, a conversa, a origem e a tela (sem o texto)
function copiarMensagemSugerida(c, el, tela) {
    if (!c) return;
    const m = mensagemSugeridaComOrigem(c);
    if (!m.texto) return;
    copyText(m.texto, el, () => { if (typeof gerRegistrarCopia === 'function') gerRegistrarCopia(c, m.origem, tela); });
}

const reais = v => v == null ? '—' : 'R$ ' + fmt(Math.round(v));

// Ficha: o que a IA v3 extraiu da conversa (o que o cliente pode pagar, a moto dele, objeção, financeira)
// Raio-X do cliente em blocos (motivo, pagamento, troca, roteiro, objeção). Usado na ficha e no Modo atendimento,
// sempre dentro de um <div>: nada de <dl> em volta (a grade de rótulo/valor espremia os blocos em 34 px).
function detalhesV3(c, { comMotivo = true } = {}) {
    const cr = c.criterios || {};
    const m = c.moto_cliente;

    // Bloco 1: Por que precisa de você agora (.retainr-why-box)
    const motivoTexto = c._motivoPrioridade || c.gargalo_desc || cadencia(c).texto || 'Aguardando atendimento da equipe';
    const whyBox = `<div class="retainr-why-box">
        <strong>${ic('zap')} Por que precisa de você agora:</strong> ${esc(motivoTexto)}${c.objecao ? ` • Objeção identificada: <strong>${esc(OBJECAO_LABELS[c.objecao] || c.objecao)}</strong>` : ''}
    </div>`;

    // Bloco 2: Cards visuais estruturados (.raiox-cards-grid com .raiox-card)
    let cardsRaioX = '';
    const temPagar = cr.orcamento_max || cr.entrada || cr.parcela_max || cr.ano_minimo || cr.forma_pagto || c.financeira;
    const cardPagar = temPagar ? `
        <div class="raiox-card">
            <div class="raiox-card-title">
                ${ic('dollar')} <span>Capacidade de Pagamento</span>
            </div>
            <div class="raiox-card-body">
                ${cr.orcamento_max ? `<div>Orçamento máx: <strong>${reais(cr.orcamento_max)}</strong></div>` : ''}
                ${cr.entrada ? `<div>Entrada disponível: <strong>${reais(cr.entrada)}</strong></div>` : ''}
                ${cr.parcela_max ? `<div>Parcela máxima: <strong>${reais(cr.parcela_max)}/mês</strong></div>` : ''}
                ${cr.ano_minimo ? `<div>Ano mínimo: <strong>${esc(cr.ano_minimo)}</strong></div>` : ''}
                ${cr.forma_pagto ? `<div>Forma de pagamento: <strong>${esc(cr.forma_pagto)}</strong></div>` : ''}
                ${c.financeira ? `<div>Financeira / Banco: <strong>${esc(c.financeira)}</strong></div>` : ''}
            </div>
        </div>` : '';

    const gapTroca = (m && m.valor_pedido && m.valor_oferecido_loja) ? Math.abs(m.valor_pedido - m.valor_oferecido_loja) : null;
    const cardTroca = m ? `
        <div class="raiox-card">
            <div class="raiox-card-title text-tone-orange">
                ${ic('refresh')} <span>Avaliador de Troca</span>
            </div>
            <div class="raiox-card-body">
                <div>Modelo: <strong>${esc([m.marca, m.modelo, m.ano].filter(Boolean).join(' ') || 'Moto na troca')}</strong>${m.km ? ` (${fmt(m.km)} km)` : ''}</div>
                ${m.valor_pedido ? `<div>Cliente pede: <strong>${reais(m.valor_pedido)}</strong></div>` : ''}
                ${m.valor_oferecido_loja ? `<div>Loja ofereceu: <strong>${reais(m.valor_oferecido_loja)}</strong></div>` : ''}
                ${gapTroca != null ? `
                    <div class="raiox-gap-alert">
                        ${ic('alert')} Gap de Avaliação: ${reais(gapTroca)} ${m.valor_pedido > m.valor_oferecido_loja ? '(cliente pede a mais)' : '(loja ofereceu a mais)'}
                    </div>
                ` : ''}
            </div>
        </div>` : '';

    if (cardPagar || cardTroca) {
        cardsRaioX = `<div class="raiox-cards-grid">${cardPagar}${cardTroca}</div>`;
    }

    // Bloco 3: Checklist Vivo do Roteiro (.roteiro-live-grid)
    let roteiroHtml = '';
    if (c.roteiro) {
        const chips = ROTEIRO.filter(([k]) => c.roteiro[k] != null).map(([k, label]) => {
            const ok = c.roteiro[k] === 1;
            return `<span class="roteiro-chip ${ok ? 'feito' : 'faltou'}">
                ${ic(ok ? 'check-circle' : 'x-circle')} ${ok ? 'Feito' : 'Faltou'}: ${esc(label)}
            </span>`;
        }).join('');
        if (chips) {
            roteiroHtml = `<div class="roteiro-section"><div class="raiox-card-title text-tone-muted">${ic('clipboard')} Roteiro de Conversão:</div><div class="roteiro-live-grid roteiro-chips-wrap">${chips}</div></div>`;
        }
    }

    // Bloco 4: Smart Battlecard de Objeção (.smart-battlecard)
    let battlecardHtml = '';
    if (c.objecao) {
        const campeoes = (D.conversas || []).filter(x => x.objecao === c.objecao && x.objecao_ok && x.resposta_objecao && x.resposta_objecao.trim()).slice(0, 2);
        battlecardHtml = `<div class="smart-battlecard">
            <div class="battlecard-head">
                <strong class="battlecard-kicker">${ic('shield')} Smart Battlecard • Objeção: ${esc(OBJECAO_LABELS[c.objecao] || c.objecao)}</strong>
                <span class="badge ${c.objecao_ok ? 'badge-prio-baixa' : 'badge-prio-alta'}">${c.objecao_ok ? 'Objeção Contornada ' : 'Objeção Aberta '}</span>
            </div>
            ${c.resposta_objecao ? `<p class="battlecard-quote"><strong>Neste atendimento:</strong> “${esc(c.resposta_objecao)}”</p>` : ''}
            ${campeoes.length ? `
                <div class="raiox-card-title">Argumentos que fizeram o cliente seguir:</div>
                ${campeoes.map(x => `
                    <div class="battlecard-script-box">
                        <div class="battlecard-script-head">
                            <span class="battlecard-script-label">${ic('message')} Resposta que funcionou</span>
                            ${x.modelo && x.modelo !== 'N/I' ? `<span class="text-tone-muted">${esc(x.modelo)}</span>` : ''}
                        </div>
                        <div class="battlecard-script-text">“${esc(x.resposta_objecao)}”</div>
                        <button type="button" class="btn-action battlecard-copy-btn" data-usar-script="${esc(x.resposta_objecao)}">${ic('clipboard')} Copiar este argumento</button>
                    </div>
                `).join('')}
            ` : vazioHTML('Ainda não há resposta da equipe que fez o cliente seguir nesta objeção.', { id: 'objecoes', rotulo: 'Ver as respostas de outras objeções' }, { classe: 'battlecard-quote' })}
        </div>`;
    }

    return `${comMotivo ? whyBox : ''}${cardsRaioX}${roteiroHtml}${battlecardHtml}`;
}

// Crédito reprovado: até 2 motos do estoque pelo menos 15% mais baratas que a desejada (preço real do site).
// O simulador Tabela Price que ficava aqui saiu em 2026-10-19: taxa e entrada eram inventadas.
function alternativasCreditoHTML(c, preco) {
    if (!finReprovado(c) || !preco) return '';
    const baratas = ESTOQUE.filter(it => it.preco && it.preco < preco * 0.85).slice(0, 2);
    if (!baratas.length) return '';
    return `<div class="downsell-box">
        <div class="downsell-title">${ic('bulb')} Crédito reprovado: opções mais baratas no estoque</div>
        <div class="downsell-list">
            ${baratas.map(it => `<div class="downsell-row">
                <a href="${esc(linkDoSite(it.url))}" target="_blank" rel="noopener" class="downsell-link">${ic('moto')} ${esc(it.nome)}</a>
                <span class="downsell-price">${esc(it.preco_texto || reais(it.preco))}</span>
            </div>`).join('')}
        </div>
    </div>`;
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
        return `<span class="estoque-tag" title="${esc('Já está na loja, ainda sem anúncio no site:\n' + nomes)}">${ic('package')} na loja, sem anúncio</span>`;
    }
    const lista = c._estoque.slice(0, 3).map(it => `${it.nome} — ${it.preco_texto}`).join('\n');
    return `<span class="estoque-tag" title="${esc('No estoque agora:\n' + lista)}">${ic('moto')} em estoque${c._estoque.length > 1 ? ` (${c._estoque.length})` : ''}</span>`;
}

function nomeModelo(k, comMarca = true) {
    const m = MODELOS[k];
    if (!m) return k;
    return comMarca && m.marca && !m.nome.toUpperCase().includes(m.marca.toUpperCase()) ? `${m.marca} ${m.nome}` : m.nome;
}

function foraDoHorario(c) {
    return gerForaDoHorario(c.dia_semana, c.hora_contato, HORARIO_COMERCIAL);   // o horário de cada dia (gerente.js)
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
// "Fila de hoje" (decisão do dono, 2026-10-19): os 4 grupos do cartão Tarefas — cliente esperando em horário,
// plantão fora do horário, follow-ups de hoje/vencidos e moto que chegou —, com a prioridade e a janela da fila.
// É o padrão da tela de Oportunidades e do Atender, para os três mostrarem o mesmo número.
function tarefasDaFila(R, { janela = '7', prios = ['alta', 'media'] } = {}) {
    return calcularTarefasFilaDia(R, {
        janela,
        prios,
        refDiaISO: (typeof REF !== 'undefined' && REF ? isoLocal(REF) : null) || hojeISO(),
        refAteISO: DIA_BASE.ate,   // o SellFlux chega depois da exportação do ChatGuru: o dia da base vai até ele
        retomadas,
        conversasTodas: escopoCarteira ? filaRows() : D.conversas,
        isRetomado,
        finReprovado,
        cadencia,
        diasPendente: est => diasPendente(est),
        querChegou,
        esperaSemAnuncio,
        perdeuPorFaltaTemAgora,
    });
}

function quentesAguardando() {
    return filtrarOportunidades(filaDaTela(), { grupo: 'aguardando', prios: ['alta'], janela: '7', ocultar: true, busca: '' });
}

function abrirQuentes() {
    showTab('opportunities');
    document.getElementById('oppJanela').value = '7';
    aplicarFiltroFila('aguardando', 'alta');
}

// Aviso de cliente quente sem resposta (2026-10-21; regra em alertasQuentes, operacao.js). Só para quem está com o
// painel aberto e nada sai dele: faixa no topo, o número no título da aba e, se a pessoa permitir, notificação do
// navegador quando entra um cliente novo e a aba está em segundo plano. "Dispensar" esconde a faixa até entrar
// outro cliente (vale nesta aba). Recalcula a cada minuto: a espera cresce mesmo sem dados novos.
const alertaJaNotificados = new Set();
const alertaDispensados = new Set();
let intervaloAlerta = null;
let alertaQuantos = 0;
// "(3) Visão Geral · MR Motos": o número aparece na aba do navegador mesmo com o painel em segundo plano
function aplicarTituloAlerta() {
    const base = document.title.replace(/^\(\d+\) /, '');
    document.title = alertaQuantos ? `(${alertaQuantos}) ${base}` : base;
}

function horaDe(iso) { return iso ? String(iso).slice(11, 16) : ''; }
function esperaTexto(min) { return min < 60 ? `${min} min` : `${Math.floor(min / 60)} h${min % 60 ? ' ' + String(min % 60).padStart(2, '0') : ''}`; }
const podePedirNotificacao = () => 'Notification' in window && Notification.permission === 'default';

function calcularAlertaQuentes() {
    // A idade da base é a da origem de cada cliente: o SellFlux é lido a cada 10 min, o ChatGuru só na exportação
    return alertasQuentes(quentesAguardando(), new Date(), { refISO: c => referenciaDaConversa(c, D.meta), horario: HORARIO_COMERCIAL });
}

function renderAlertaQuentes() {
    const el = document.getElementById('alertaQuentes');
    if (!el) return;
    const r = calcularAlertaQuentes();
    alertaQuantos = r.itens.length;
    aplicarTituloAlerta();
    const visiveis = r.itens.filter(x => !alertaDispensados.has(x.c.id));
    // Dispensado só vale enquanto o cliente continua na lista: se sair e voltar, avisa de novo
    const naLista = new Set(r.itens.map(x => x.c.id));
    [...alertaDispensados].forEach(id => { if (!naLista.has(id)) alertaDispensados.delete(id); });
    [...alertaJaNotificados].forEach(id => { if (!naLista.has(id)) alertaJaNotificados.delete(id); });
    el.hidden = !visiveis.length;
    if (visiveis.length) {
        const nomes = visiveis.slice(0, 3).map(x => `<strong>${esc(primeiroNome(x.c) || x.c.nome)}</strong> há ${esperaTexto(x.esperaMin)}`).join(', ');
        const resto = visiveis.length > 3 ? ` e mais ${visiveis.length - 3}` : '';
        const base = r.baseMin == null ? ''
            : `Sem resposta até a última atualização da base (${horaDe(r.baseISO)})${r.baseMin > 60 ? ': a base tem mais de 1 h e o vendedor pode já ter respondido' : ''}.`;
        el.innerHTML = `<span class="alerta-quentes-icone">${ic('flame')}</span>
            <div class="alerta-quentes-texto">
                <p><strong>${visiveis.length === 1 ? '1 cliente quente esperando' : `${visiveis.length} clientes quentes esperando`}</strong> há mais de ${LIMITE_QUENTE_MIN} min: ${nomes}${resto}.</p>
                ${base ? `<p class="alerta-quentes-base">${esc(base)}</p>` : ''}
            </div>
            <div class="alerta-quentes-acoes">
                <button type="button" class="btn-tool btn-tool-destaque" data-alerta="atender">${ic('play')} Atender agora</button>
                ${podePedirNotificacao() ? `<button type="button" class="btn-secondary" data-alerta="notificar">Avisar também no navegador</button>` : ''}
                <button type="button" class="btn-tool btn-icone" data-alerta="dispensar" title="Dispensar até entrar outro cliente" aria-label="Dispensar aviso">${ic('x')}</button>
            </div>`;
    }
    notificarQuentesNovos(r.itens);
}

function notificarQuentesNovos(itens) {
    const novos = itens.filter(x => !alertaJaNotificados.has(x.c.id));
    novos.forEach(x => alertaJaNotificados.add(x.c.id));
    // Com o painel na frente, a faixa basta; a notificação é para quem está no ChatGuru ou em outra aba
    if (!novos.length || !document.hidden || !('Notification' in window) || Notification.permission !== 'granted') return;
    const primeiro = novos[0];
    const moto = [primeiro.c.marca, primeiro.c.modelo].filter(v => v && v !== 'N/I').join(' ');
    const n = new Notification(novos.length === 1 ? 'Cliente quente esperando resposta' : `${novos.length} clientes quentes esperando resposta`, {
        body: `${primeiro.c.nome}${moto ? ' (' + moto + ')' : ''} espera há ${esperaTexto(primeiro.esperaMin)}${novos.length > 1 ? ` e mais ${novos.length - 1}` : ''}.`,
        tag: 'mrmotos-quentes',   // substitui a anterior em vez de empilhar
    });
    n.onclick = () => { window.focus(); n.close(); atenderAlertaQuentes(); };
}

function atenderAlertaQuentes() {
    const ids = calcularAlertaQuentes().itens.map(x => x.c.id);
    if (!ids.length) return;
    showTab('opportunities');
    aplicarFiltroFila('aguardando', 'alta', ids, { manterOrdem: true });
    abrirAtender();
}

function initAlertaQuentes() {
    const el = document.getElementById('alertaQuentes');
    if (!el) return;
    el.addEventListener('click', async e => {
        const b = e.target.closest('[data-alerta]');
        if (!b) return;
        if (b.dataset.alerta === 'atender') return atenderAlertaQuentes();
        if (b.dataset.alerta === 'dispensar') {
            calcularAlertaQuentes().itens.forEach(x => alertaDispensados.add(x.c.id));
            return renderAlertaQuentes();
        }
        if (b.dataset.alerta === 'notificar' && podePedirNotificacao()) {
            const p = await Notification.requestPermission();
            mostrarAviso(p === 'granted' ? 'Pronto: o navegador avisa quando entrar um cliente quente e o painel estiver em segundo plano.'
                : 'O navegador não permitiu os avisos. Dá para liberar depois no cadeado da barra de endereço.');
            renderAlertaQuentes();
        }
    });
    renderAlertaQuentes();
    if (!intervaloAlerta) intervaloAlerta = setInterval(renderAlertaQuentes, 60000);
}


// ═══════════════════════════════════════════════
// CELULAR (spec 019, frente D): Hoje, fila por dia, Atender em passos e o "por que" das motos da ficha.
// O CSS (style.css, seção 19) só mostra estas partes até 768 px; no computador nada muda. Visual de referência do dono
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
        <p class="cel-porque">Prioridade alta e média, ${esc(rotuloJanela)}: quem espera resposta, as retomadas do dia, o plantão e quem procurava a moto que chegou.</p>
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

// Base operacional: todas as conversas pendentes, sem período (vendedor, canal e negócio valem).
// Usada nos cartões da Visão Geral (tarefas, quentes, vendas a conferir), que olham o que está pendente hoje.
function filaRows() {
    return baseRows('', '');
}

// A fila que a tela Oportunidades, o Modo atendimento e a exportação mostram: segue o período do topo
// pela data da última mensagem (ultimaMsgNoPeriodo, em operacao.js)
function filaDaTela() {
    return filaRows().filter(c => ultimaMsgNoPeriodo(c, G.de, G.ate));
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

// Nome do período escolhido no filtro do topo, para rótulos ("7 dias", "este mês", "período", "toda a base")
function rotuloPeriodoG() {
    return G.dias === 'hoje' ? 'hoje' : G.dias === 'mes' ? 'este mês' : G.dias ? `${G.dias} dias` : (G.de || G.ate ? 'período' : 'toda a base');
}

function aplicarPreset(dias, disparar) {
    G.dias = dias || '';
    if (dias === 'hoje') {
        // O dia de hoje de verdade, não o da última exportação (como "7 dias"): é o que o time fez hoje.
        // Aberto no dia seguinte, o botão volta a valer o novo dia (initGlobalFilters e virouODia)
        G.de = G.ate = hojeISO();
        if (disparar) onGlobalChange();
        return;
    }
    if (dias === 'mes') {
        G.de = isoLocal(REF).slice(0, 8) + '01';   // do dia 1 do mês dos dados até o fim da base
    } else if (dias) {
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
    const ativos = [G.de || G.ate ? rotuloPeriodoG() : '', G.vendedor && shortName(G.vendedor), G.canal, negocio].filter(Boolean);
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
const ABAS_RECOLHIVEIS = ['content-opportunities', 'content-stock', 'content-sellers', 'content-products', 'content-bottlenecks'];
const PAINEIS_STORAGE_KEY = 'mrmotos.paineisRecolhidos';
let paineisRecolhidos = lerLocal(PAINEIS_STORAGE_KEY);   // "aba:título" → true

function recolherPainel(card, recolher, salvar = true) {
    if (!card) return;
    card.classList.toggle('recolhido', recolher);
    const toggle = card.querySelector('.card-toggle');
    if (toggle) toggle.setAttribute('aria-expanded', String(!recolher));
    if (card.dataset.painel) {
        if (recolher) paineisRecolhidos[card.dataset.painel] = true; else delete paineisRecolhidos[card.dataset.painel];
        if (salvar) salvarLocal(PAINEIS_STORAGE_KEY, paineisRecolhidos, false);
    }
    // Gráfico criado com o painel fechado ficou com tamanho 0: para a animação inicial e mede de novo ao abrir
    if (!recolher) card.querySelectorAll('canvas').forEach(cv => { const g = Chart.getChart(cv); if (g) { g.stop(); g.resize(); } });
}

// Quem precisa mostrar um elemento (rolar até ele) abre o painel dele antes
function abrirPainelDe(id) {
    revelarVisao(document.getElementById(id));   // e a vista da página em que ele está (Procura, Compra...)
    const card = document.getElementById(id)?.closest('.chart-card.recolhido');
    if (card) recolherPainel(card, false);
}

function initPaineisRecolhiveis() {
    document.querySelectorAll('#content-overview .chart-card.recolhido').forEach(c => c.classList.remove('recolhido'));
    ABAS_RECOLHIVEIS.forEach(idAba => {
        const aba = document.getElementById(idAba);
        if (!aba) return;
        // Título com id é preenchido pelo código (ex.: Metas do mês) e não entra
        const cards = [...aba.querySelectorAll('.chart-card')].filter(c => {
            if (c.closest('.overview-command-deck')) return false;
            const t = c.querySelector('.chart-title');
            return t && !t.id;
        });
        cards.forEach(card => {
            const titulo = card.querySelector('.chart-title');
            if (!titulo) return;
            card.dataset.painel = `${idAba}:${titulo.textContent.trim()}`;
            if (titulo.querySelector('.card-toggle')) return;
            const botao = document.createElement('button');
            botao.type = 'button';
            botao.className = 'card-toggle';
            botao.title = 'Recolher ou expandir este painel';
            botao.append(...titulo.childNodes);
            titulo.append(botao);
            botao.addEventListener('click', () => recolherPainel(card, !card.classList.contains('recolhido')));
            recolherPainel(card, !!paineisRecolhidos[card.dataset.painel], false);
        });
        // Uma barra "Recolher todos · Expandir todos" por vista (Fila, Time...), valendo só para os painéis dela;
        // página sem vistas: uma barra antes do primeiro painel
        const porBloco = new Map();
        cards.forEach(c => {
            const bloco = c.closest('[data-visao-grupo]') || aba;
            if (!porBloco.has(bloco)) porBloco.set(bloco, []);
            porBloco.get(bloco).push(c);
        });
        porBloco.forEach((doBloco, bloco) => {
            const barra = document.createElement('div');
            barra.className = 'paineis-acoes';
            barra.innerHTML = '<button type="button" class="btn-link" data-paineis="recolher">Recolher todos</button> · '
                + '<button type="button" class="btn-link" data-paineis="expandir">Expandir todos</button>';
            barra.addEventListener('click', e => {
                const b = e.target.closest('[data-paineis]');
                if (!b) return;
                doBloco.forEach(c => recolherPainel(c, b.dataset.paineis === 'recolher', false));
                salvarLocal(PAINEIS_STORAGE_KEY, paineisRecolhidos, false);
            });
            if (bloco !== aba) return bloco.insertBefore(barra, bloco.firstElementChild);
            const primeiroPainel = aba.querySelector('.overview-bento-grid, .chart-card, .charts-grid-2');
            if (primeiroPainel) primeiroPainel.parentElement.insertBefore(barra, primeiroPainel);
        });
    });
}


function initOverviewDelegates() {
    const ov = document.getElementById('content-overview');
    if (!ov) return;
    ov.addEventListener('click', e => {
        // Alternador de visão semanal / safras: [data-ov-tab]
        const btnTab = e.target.closest('[data-ov-tab]');
        if (btnTab) {
            const modo = btnTab.dataset.ovTab;
            const card = btnTab.closest('.chart-card') || ov;
            card.querySelectorAll('[data-ov-tab]').forEach(b => b.classList.toggle('active', b === btnTab));
            const pSemanal = document.getElementById('ovPaneSemanal');
            const pSafras = document.getElementById('ovPaneSafras');
            if (pSemanal) pSemanal.hidden = (modo !== 'semanal');
            if (pSafras) pSafras.hidden = (modo !== 'safras');
            if (modo === 'semanal') ['chartWeekly', 'chartWeeklyResultado'].forEach(id => {
                const g = Chart.getChart(id);
                if (g) { g.stop(); g.resize(); }
            });
            return;
        }

        // Alternador de canais gráfico / tabela: [data-ov-canais]
        const btnCanais = e.target.closest('[data-ov-canais]');
        if (btnCanais) {
            const modo = btnCanais.dataset.ovCanais;
            const card = btnCanais.closest('.chart-card') || ov;
            card.querySelectorAll('[data-ov-canais]').forEach(b => b.classList.toggle('active', b === btnCanais));
            const pGraf = document.getElementById('ovPaneCanaisGrafico');
            const pTab = document.getElementById('ovPaneCanaisTabela');
            if (pGraf) pGraf.hidden = (modo !== 'grafico');
            if (pTab) pTab.hidden = (modo !== 'tabela');
            if (modo === 'grafico') {
                const g = Chart.getChart('chartCanaisDonut');
                if (g) { g.stop(); g.resize(); }
            }
            return;
        }

        // Navegação direta: [data-goto-tab]
        const btnGoto = e.target.closest('[data-goto-tab]');
        if (btnGoto) {
            showTab(btnGoto.dataset.gotoTab);
            return;
        }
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
    initOverviewDelegates();
    initLeads();
    initModal();
    initFerramentas();
    initInterface();
    if (typeof initGerente === 'function') initGerente();   // gestão do gerente e inteligência (gerente.js), depois das vistas
    initAlertaQuentes();
    try { initCelular(); } catch (e) { console.error('celular', e); }   // erro aqui não pode derrubar o resto da abertura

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
    // Some o esqueleto antes de desenhar (no mesmo passo, sem pintar a tela no meio): a tela desenha já visível e os
    // gráficos e medidas pegam o tamanho de verdade. Se um init acima quebrar, o esqueleto fica (sinal de falha)
    document.getElementById('carregandoDados')?.remove();
    showTab(document.getElementById('tab-' + aba) ? aba : 'overview');
    sincronizar();
    // Aba deixada aberta de um dia para o outro: confere a cada minuto e ao voltar para a aba
    setInterval(virouODia, 60000);
    document.addEventListener('visibilitychange', () => { if (!document.hidden) virouODia(); });
});

// Tudo depende de exportação manual do ChatGuru: mostrar de quando são os dados evita decidir com base velha
function renderFrescor() {
    const el = document.getElementById('headerFreshness');
    // Com o SellFlux junto, a idade da base é a da última exportação do ChatGuru (chatguru_ate). Com a análise do
    // ChatGuru desligada (MRMOTOS_CHATGURU_CSV=0, meta.chatguru_csv false), vale a última mensagem e não se pede exportação
    const comChatguru = D.meta.chatguru_csv !== false;
    const refChatguru = comChatguru ? (D.meta.chatguru_ate || D.meta.data_referencia_iso) : D.meta.data_referencia_iso;
    if (!refChatguru) return;
    const horas = (Date.now() - new Date(refChatguru)) / 3600000;
    const quando = horas < 1 ? 'há menos de 1 h' : horas < 48 ? `há ${Math.round(horas)} h` : `há ${Math.round(horas / 24)} dias`;
    el.textContent = `Dados até ${formatDate(refChatguru)} (${quando})`
        + (D.meta.sellflux ? ` · ${textoSellflux(D.meta.sellflux)}` : '')
        + (horas > 24 && comChatguru ? ' — exporte mensagens e contatos do ChatGuru para raw/. Atualização automática.' : '');
    el.classList.toggle('stale', horas > 24);
}

function initTabs() {
    document.querySelectorAll('.nav-tab').forEach(tab => {
        tab.addEventListener('click', () => showTab(tab.dataset.tab));
    });
}

// Tela "Histórico da IA" desligada pelo dono (2026-10-19). O código fica; para religar, mude para true.
const HISTORICO_IA_ATIVO = false;
function historicoDisponivel() {
    return HISTORICO_IA_ATIVO && gerenteNoPainel();
}

function showTab(name) {
    if (name === 'history' && !historicoDisponivel()) name = 'overview';
    if (name === 'saude' && !(modoServidor && gerenteNoPainel())) name = 'overview';   // tela de Saúde: só o gerente
    // Outra tela abre do topo, como uma página nova (antes ela abria na altura em que a anterior estava)
    const trocouDeTela = name !== currentTab;
    if (trocouDeTela) window.scrollTo({ top: 0, behavior: 'instant' });
    currentTab = name;
    document.querySelector('.sticky-bar').classList.toggle('history-active', name === 'history' || name === 'saude');
    document.querySelectorAll('.nav-tab').forEach(t => {
        t.classList.toggle('active', t.dataset.tab === name);
        t.setAttribute('aria-selected', t.dataset.tab === name);
        t.tabIndex = t.dataset.tab === name ? 0 : -1;
    });
    document.querySelectorAll('.tab-content').forEach(c => c.classList.toggle('active', c.id === 'content-' + name));
    if (typeof marcarSubmenu === 'function') marcarSubmenu(name);   // vistas da tela aberta no menu lateral (interface.js)
    if (trocouDeTela && typeof primeiraVisao === 'function') primeiraVisao(name);   // outra tela abre na 1ª vista
    try { localStorage.setItem(ABA_STORAGE_KEY, name); } catch (e) {}
    document.getElementById('navegacaoCompacta').value = name;
    const aba = document.getElementById('tab-' + name);
    if (aba) {
        document.getElementById('pageTitle').textContent = nomeDaTela(aba);
        document.title = nomeDaTela(aba) + ' · MR Motos';
        aplicarTituloAlerta();
    }
    atualizarContextoFiltros();
    renderTab(name);
    if (name === 'stock') buscarEstoque();   // quem abre o estoque quer o de agora
}

// Cada aba só é desenhada quando fica visível (Chart.js não mede canvas escondido)
function renderTab(name) {
    if (name === 'history') { renderHistorico(); return; }
    if (name === 'saude') { renderSaude(); return; }
    if (!dirtyTabs.has(name)) return;
    dirtyTabs.delete(name);
    const rows = baseRows();
    ({
        overview: renderOverview,
        opportunities: () => renderOpportunities(filaDaTela()),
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
    document.getElementById('headerVendas').textContent = fmt(vendasPelaData(baseRows('', ''), G.de, G.ate, dataDaVenda).length);
    document.getElementById('headerPendentes').textContent = fmt(quentes);
    document.getElementById('tabCountOpp').textContent = quentes ? quentes : '';
    renderAlertaQuentes();
    const velhas = D.conversas.filter(c => c.validade_ia?.estado === 'desatualizada').length;
    const validade = document.getElementById('headerValidadeIa');
    validade.hidden = !velhas;
    validade.textContent = velhas ? `${fmt(velhas)} análises aguardam atualização após mudanças nas conversas. Confira as mensagens nas fichas.` : '';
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

// ── Estado vazio com ação (spec 019 C): a lista vazia diz por quê e oferece o próximo passo num botão. Um ouvinte só
// (initFerramentas) atende todos os botões [data-vazio] pelo mapa ACOES_VAZIO ──
const ACOES_VAZIO = {
    'periodo-tudo': () => document.querySelector('.gf-preset[data-dias=""]')?.click(),
    'limpar-filtros': () => document.getElementById('gfLimpar').click(),
    'atualizacoes': () => document.getElementById('btnOperacao').click(),
    'fila': () => showTab('opportunities'),
    'fila-ampliar': () => { if (currentTab !== 'opportunities') showTab('opportunities'); ampliarFila(); },
    'estoque': () => showTab('stock'),
    'registrar': b => abrirRetomada(b.dataset.id),
    'objecoes': () => { if (fichaAberta()) closeLeadModal(); showTab('sellers'); mostrarVisao('sellers', 'qualidade'); },
    'conversa-de-novo': b => { const c = D.conversas.find(x => x.id === b.dataset.id); if (c) renderConversa(c); },
};
// O que destrava uma lista vazia pelo filtro do topo: tirar o período, depois os outros filtros; sem filtro nenhum, a
// base ainda não tem o dado (a ação mostra quando foi a última atualização)
function acaoDoFiltro() {
    if (G.de || G.ate) return { id: 'periodo-tudo', rotulo: 'Ver todo o período' };
    if (G.vendedor || G.canal || G.negocio) return { id: 'limpar-filtros', rotulo: 'Limpar filtros' };
    return { id: 'atualizacoes', rotulo: 'Ver atualizações' };
}
function vazioHTML(texto, acao = acaoDoFiltro(), { tag = 'p', classe = 'empty' } = {}) {
    const botao = acao ? ` <button type="button" class="btn-secondary vazio-acao" data-vazio="${esc(acao.id)}"${acao.dado ? ` data-id="${esc(acao.dado)}"` : ''}>${esc(acao.rotulo)}</button>` : '';
    return `<${tag} class="${classe}">${esc(texto)}${botao}</${tag}>`;
}

// semPeriodo: a lista não se limita ao período do topo pelo 1º contato (ex.: vendas, que vão pela data da venda)
function drillTo(label, fn, localFilters = {}, { semPeriodo = false } = {}) {
    resetLeadFilters();
    Object.entries(localFilters).forEach(([id, v]) => { document.getElementById(id).value = v; });
    drill = fn ? { label, fn, semPeriodo } : null;
    dirtyTabs.add('leads');
    showTab('leads');
    window.scrollTo({ top: 0, behavior: 'smooth' });
}

function renderDrillBar() {
    const bar = document.getElementById('drillBar');
    if (!drill) { bar.hidden = true; bar.innerHTML = ''; return; }
    bar.hidden = false;
    bar.innerHTML = `<span>Mostrando: <strong>${esc(drill.label)}</strong></span>
        <button type="button" class="btn-secondary" id="drillClear">${ic('x')} Remover este filtro</button>`;
    document.getElementById('drillClear').addEventListener('click', () => { drill = null; applyFilters(); });
}


// ═══════════════════════════════════════════════
// MOTOR GLOBAL DE RICH HOVER TOOLTIP (PADRÃO LINEAR / STRIPE)
// ═══════════════════════════════════════════════

function stripHtml(s) {
    return (s || '').replace(/<[^>]*>/g, '').trim();
}

function initSaasHoverTooltip() {
    let tipEl = document.getElementById('saasHoverTooltip');
    if (!tipEl) {
        tipEl = document.createElement('div');
        tipEl.id = 'saasHoverTooltip';
        tipEl.className = 'saas-hover-tooltip';
        tipEl.setAttribute('role', 'tooltip');
        tipEl.hidden = true;
        document.body.appendChild(tipEl);
    }

    let activeTarget = null;

    function formatRows(rowsRaw) {
        if (!rowsRaw) return '';
        let items = [];
        if (Array.isArray(rowsRaw)) {
            items = rowsRaw;
        } else if (typeof rowsRaw === 'string') {
            const trimmed = rowsRaw.trim();
            if (trimmed.startsWith('[') && trimmed.endsWith(']')) {
                try { items = JSON.parse(trimmed); } catch (e) { items = []; }
            }
            if (!items.length) {
                items = trimmed.split(/\s*\|\s*|\n/).map(line => {
                    const colonIdx = line.indexOf(':');
                    if (colonIdx > 0) {
                        return [line.slice(0, colonIdx).trim(), line.slice(colonIdx + 1).trim()];
                    }
                    return ['', line.trim()];
                }).filter(r => r[0] || r[1]);
            }
        }
        if (!items.length) return '';
        return '<div class="sht-rows">' + items.map(([lbl, val]) => {
            if (!lbl) return `<div class="sht-row"><span class="sht-row-sub">${esc(val)}</span></div>`;
            return `<div class="sht-row"><span class="sht-label">${esc(lbl)}</span><strong class="sht-val">${esc(val)}</strong></div>`;
        }).join('') + '</div>';
    }

    function showTooltip(target, e) {
        activeTarget = target;
        const title = target.dataset.tipTitle || '';
        const badge = target.dataset.tipBadge || '';
        const hero = target.dataset.tipHero || '';
        const rows = target.dataset.tipRows || '';
        const foot = target.dataset.tipFoot || '';
        const simpleText = target.dataset.tipText || '';

        if (target.hasAttribute('title')) {
            target.dataset.storedTitle = target.getAttribute('title');
            target.removeAttribute('title');
        }

        let content = '';
        if (title || badge) {
            content += `<div class="sht-head">${title ? `<span class="sht-title">${esc(title)}</span>` : ''}${badge ? `<span class="sht-badge">${esc(badge)}</span>` : ''}</div>`;
        }
        if (hero) {
            content += `<div class="sht-hero">${esc(hero)}</div>`;
        }
        if (rows) {
            content += formatRows(rows);
        } else if (simpleText && !hero && !title) {
            content += `<div class="sht-simple">${esc(simpleText)}</div>`;
        }
        if (foot) {
            content += `<div class="sht-foot">${esc(foot)}</div>`;
        }

        if (!content) return;

        tipEl.innerHTML = content;
        tipEl.hidden = false;
        positionTooltip(e);
    }

    function positionTooltip(e) {
        if (tipEl.hidden) return;
        const pad = 14;
        const w = tipEl.offsetWidth || 220;
        const h = tipEl.offsetHeight || 80;
        let x = e.clientX + pad;
        let y = e.clientY + pad;

        if (x + w > window.innerWidth - 12) {
            x = e.clientX - w - pad;
        }
        if (y + h > window.innerHeight - 12) {
            y = e.clientY - h - pad;
        }
        if (x < 10) x = 10;
        if (y < 10) y = 10;

        tipEl.style.left = x + 'px'; // estilo inline dinâmico: coordenada X do tooltip calculada em tempo real
        tipEl.style.top = y + 'px'; // estilo inline dinâmico: coordenada Y do tooltip calculada em tempo real
    }

    function hideTooltip() {
        if (!tipEl.hidden) {
            tipEl.hidden = true;
        }
        if (activeTarget && activeTarget.dataset.storedTitle) {
            activeTarget.setAttribute('title', activeTarget.dataset.storedTitle);
            delete activeTarget.dataset.storedTitle;
        }
        activeTarget = null;
    }

    // Só com mouse ou caneta: no celular cada toque dispara pointerover e o balão abria por cima do que se tocou
    // (revisão do celular, 2026-11-04)
    document.addEventListener('pointerover', e => {
        if (e.pointerType === 'touch') return;
        const target = e.target.closest('[data-tip-title], [data-tip-hero], [data-tip-rows], [data-tip-text]');
        if (target) {
            showTooltip(target, e);
        }
    }, { passive: true });

    document.addEventListener('pointermove', e => {
        if (activeTarget && !tipEl.hidden) {
            positionTooltip(e);
        }
    }, { passive: true });

    document.addEventListener('pointerout', e => {
        if (activeTarget) {
            const toEl = e.relatedTarget;
            if (!toEl || !activeTarget.contains(toEl)) {
                hideTooltip();
            }
        }
    }, { passive: true });

    window.addEventListener('scroll', hideTooltip, { passive: true });
    document.addEventListener('click', hideTooltip, { passive: true });
}
if (typeof window !== 'undefined') {
    window.initSaasHoverTooltip = initSaasHoverTooltip;
}
if (typeof document !== 'undefined') {
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initSaasHoverTooltip);
    } else {
        initSaasHoverTooltip();
    }
}


// ═══════════════════════════════════════════════
// VISÃO GERAL
// ═══════════════════════════════════════════════

function obterVendasReaisRM() {
    const lista = (typeof VENDAS_RM !== 'undefined' && VENDAS_RM.length > 0)
        ? VENDAS_RM
        : ((typeof window !== 'undefined' && window.VENDAS_RM && window.VENDAS_RM.length > 0) ? window.VENDAS_RM : []);
    const saidas = typeof SAIDAS !== 'undefined' ? SAIDAS : [];
    return filtrarVendasRM(lista, saidas, escopoCarteira);
}

function obterDevolucoesReaisRM() {
    const lista = (typeof DEVOLUCOES_RM !== 'undefined' && DEVOLUCOES_RM.length > 0)
        ? DEVOLUCOES_RM
        : ((typeof window !== 'undefined' && window.DEVOLUCOES_RM && window.DEVOLUCOES_RM.length > 0) ? window.DEVOLUCOES_RM : []);
    const saidas = typeof SAIDAS !== 'undefined' ? SAIDAS : [];
    return filtrarDevolucoesRM(lista, saidas, escopoCarteira);
}
if (typeof window !== 'undefined') {
    window.obterVendasReaisRM = obterVendasReaisRM;
    window.obterDevolucoesReaisRM = obterDevolucoesReaisRM;
}

function renderCommandDeckOverview(R) {
    const deck = document.getElementById('overviewCommandDeck');
    if (!deck) return;

    const refDia = (typeof REF !== 'undefined' && REF ? isoLocal(REF) : null) || hojeISO();
    const refAte = DIA_BASE.ate > refDia ? DIA_BASE.ate : refDia;   // com o SellFlux, o dia da base vai até a última leitura
    const rotuloDiaBase = refAte > refDia ? `${formatDia(refDia)} a ${formatDia(refAte)}` : formatDia(refDia);
    const mAtual = (refDia || '').slice(0, 7) || mesAtual();

    // ── CARD 1: VENDAS DA SEMANA & MÊS (RevendaMais / Bento) ──
    const elVendas = document.getElementById('bentoVendasSemana');
    if (elVendas) {
        const listaRM = obterVendasReaisRM();
        const devolucoesRM = obterDevolucoesReaisRM();
        const usarRM = !escopoCarteira && listaRM.length > 0;
        const refDiaRM = usarRM ? ((D.estoque?.fontes?.alertas_ate) || (listaRM[0]?.data) || refDia) : refDia;

        // Período do filtro do topo (7, 30, 90 dias, datas ou Tudo); sem data inicial, desde a primeira venda
        const baseConversasVendas = escopoCarteira ? filaRows() : D.conversas;   // respeita escopoCarteira
        const noIntervalo = (d, a, b) => Boolean(d) && d >= a && d <= b;
        const fimPer = G.ate || (refAte > refDiaRM ? refAte : refDiaRM);   // o fim do filtro, igual ao das conversas
        // Vendas do time pela data da venda (vendasPelaData, operacao.js; spec 019 A): sem data, fora de qualquer período
        const primeiraData = (usarRM ? listaRM.map(v => v.data) : vendasPelaData(baseConversasVendas, '', '', dataDaVenda).map(dataDaVenda))
            .filter(Boolean).sort()[0];
        const iniPer = G.de || (primeiraData && primeiraData < fimPer ? primeiraData : fimPer);
        const nDias = Math.round((new Date(fimPer + 'T12:00:00') - new Date(iniPer + 'T12:00:00')) / 86400000) + 1;
        const anterior = intervaloAnterior(iniPer, fimPer, G.dias) || { ini: somarDias(iniPer, -nDias), fim: somarDias(iniPer, -1) };
        const antIni = anterior.ini, antFim = anterior.fim;
        const temAnterior = Boolean(G.de);   // em "Tudo" não há período anterior para comparar
        const rotuloPeriodo = rotuloPeriodoG();
        const confirmadasEm = (a, b) => vendasPelaData(baseConversasVendas, a, b, dataDaVenda).length;
        const vendasPerRM = listaRM.filter(v => noIntervalo(v.data, iniPer, fimPer)).length;
        const vendasAntRM = listaRM.filter(v => noIntervalo(v.data, antIni, antFim)).length;
        const confirmadasPer = confirmadasEm(iniPer, fimPer);
        const confirmadasAnt = confirmadasEm(antIni, antFim);

        // Mês de referência: a meta é mensal, então o selo do mês não muda com o filtro
        const mRef = (refDiaRM || '').slice(0, 7) || mAtual;
        const vendasMesRM = listaRM.filter(v => (v.data || '').startsWith(mRef)).length;
        const devolucoesMesRM = devolucoesRM.filter(d => (d.data || '').startsWith(mRef)).length;
        const confirmadasMes = vendasDoMes(baseConversasVendas, mRef, dataDaVenda);

        const pendentes = contarVendasAConferir(filaRows(), vendaAConferir);
        const vendasPerExibidas = usarRM ? vendasPerRM : confirmadasPer;
        const vendasAntExibidas = usarRM ? vendasAntRM : confirmadasAnt;
        const totalVendasExibidas = usarRM ? vendasMesRM : confirmadasMes;
        const infoMeta = resumoMetaMes(totalVendasExibidas, typeof metas !== 'undefined' ? metas : null, mRef, pendentes);

        let tickHtml = '';
        if (infoMeta.temMeta) {
            const rowsTipMeta = usarRM
                ? `No mês (RevendaMais), ${ROTULO_DATA_DA_VENDA}: ${vendasMesRM} | Vendas confirmadas (time): ${confirmadasMes} | Sugeridas (IA) pendentes: ${pendentes} | Faltam para meta: ${infoMeta.faltam}`
                : `Vendas confirmadas pelo time no mês, ${ROTULO_DATA_DA_VENDA}: ${confirmadasMes} | Sugeridas (IA) pendentes: ${pendentes} | Faltam para meta: ${infoMeta.faltam}`;
            const footTipMeta = usarRM ? 'Fonte: RevendaMais + confirmações do time' : 'Fonte: confirmações do time no painel';
            tickHtml = `<div class="tick-bar" role="meter" aria-valuenow="${totalVendasExibidas}" aria-valuemin="0" aria-valuemax="${infoMeta.meta}"
                data-tip-title="Meta Mensal de Vendas"
                data-tip-hero="${totalVendasExibidas} de ${infoMeta.meta} (${infoMeta.percentual}%)"
                data-tip-badge="${totalVendasExibidas >= infoMeta.meta ? 'Meta atingida' : 'Em andamento'}"
                data-tip-rows="${esc(rowsTipMeta)}"
                data-tip-foot="${esc(footTipMeta)}">`;
            for (let i = 0; i < infoMeta.blocosVerdes; i++) tickHtml += '<div class="tick-seg filled-success"></div>';
            for (let i = 0; i < infoMeta.blocosLaranja; i++) tickHtml += '<div class="tick-seg filled-warning"></div>';
            for (let i = 0; i < infoMeta.blocosVazios; i++) tickHtml += '<div class="tick-seg"></div>';
            tickHtml += '</div>';
        } else {
            tickHtml = `<div class="tick-bar tick-bar--empty" aria-label="Sem meta definida para este mês">
                ${Array.from({ length: 24 }, () => '<div class="tick-seg"></div>').join('')}
            </div>`;
        }

        // Barras do período: por dia, semana ou mês, conforme o tamanho do filtro (baldesDoPeriodo)
        const MESES_CURTOS = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
        const baldes = baldesDoPeriodo(iniPer, fimPer);
        const statsBaldes = baldes.map(b => {
            const vRM = usarRM ? listaRM.filter(v => noIntervalo(v.data, b.ini, b.fim)) : [];
            return {
                ...b,
                rotulo: b.tipo === 'dia' ? b.ini.slice(8, 10) : b.tipo === 'semana' ? formatDia(b.ini).slice(0, 5) : MESES_CURTOS[+b.ini.slice(5, 7) - 1],
                titulo: b.ini === b.fim ? formatDia(b.ini) : `${formatDia(b.ini).slice(0, 5)} a ${formatDia(b.fim).slice(0, 5)}`,
                vendasRM: vRM.length,
                devRM: usarRM ? devolucoesRM.filter(v => noIntervalo(v.data, b.ini, b.fim)).length : 0,
                nomesRM: vRM.map(x => x.nome || x.veiculo).filter(Boolean),
                leads: baseConversasVendas.filter(c => noIntervalo(c._dia, b.ini, b.fim)).length,
                vendasConf: confirmadasEm(b.ini, b.fim),
            };
        });

        const maxBarVal = Math.max(1, ...statsBaldes.map(x => usarRM ? x.vendasRM : (x.vendasConf || x.leads)));

        let miniBarsHtml = `<div class="mini-day-bars${statsBaldes.length > 8 ? ' muitas' : ''}">`;   // muitas barras: rótulo em uma sim, outra não
        statsBaldes.forEach((item, idx) => {
            const hasVendaRM = usarRM && item.vendasRM > 0;
            const hasVendaConf = item.vendasConf > 0;
            const val = usarRM ? item.vendasRM : (item.vendasConf || item.leads);
            const hPct = val > 0 ? Math.max(20, Math.round((val / maxBarVal) * 100)) : 12;
            const barToneCls = hasVendaRM ? 'has-sales' : (hasVendaConf ? 'fill-tone-info' : (item.leads > 0 ? 'has-leads' : ''));
            const nomesCurtos = item.nomesRM.length > 6 ? `${item.nomesRM.slice(0, 6).join(', ')} e mais ${item.nomesRM.length - 6}` : item.nomesRM.join(', ');
            const heroText = usarRM ? `${item.vendasRM} venda(s) RevendaMais` : `${item.vendasConf} venda(s) confirmada(s) pelo time`;
            const rowsText = usarRM
                ? `${nomesCurtos ? `Modelos: ${nomesCurtos} | ` : ''}Vendas RevendaMais: ${item.vendasRM} | Devoluções: ${item.devRM} | Confirmadas (time): ${item.vendasConf} | Leads recebidos: ${item.leads}`
                : `Leads: ${item.leads} | Vendas confirmadas pelo time: ${item.vendasConf}`;

            miniBarsHtml += `<div class="bento-day-col"
                data-tip-title="${esc(item.titulo)}"
                data-tip-hero="${esc(heroText)}"
                data-tip-badge="${hasVendaRM ? 'RevendaMais' : (hasVendaConf ? 'Time' : 'Movimento')}"
                data-tip-rows="${esc(rowsText)}"
                data-tip-foot="Passe o mouse nas outras barras para comparar">
                <div class="bento-day-bar-wrap">`
                + `<div class="bento-day-bar ${barToneCls}" style="height:${hPct}%"></div>` // estilo inline dinâmico: altura calculada em tempo real
                + `</div>
                <span class="bento-day-lbl${idx === statsBaldes.length - 1 ? ' is-today' : ''}">${esc(item.rotulo)}</span>
            </div>`;
        });
        miniBarsHtml += '</div>';

        // Comparação com o período anterior de mesmo tamanho (não existe em "Tudo")
        const difPer = vendasPerExibidas - vendasAntExibidas;
        const pctDifPer = vendasAntExibidas > 0 ? Math.round((difPer / vendasAntExibidas) * 100) : 0;
        const deltaPerHtml = temAnterior && vendasAntExibidas > 0 && pctDifPer !== 0
            ? `<span class="cmd-hero-delta ${difPer >= 0 ? 'text-tone-success' : 'text-tone-danger'}" title="${esc(`${fmt(vendasAntExibidas)} no período anterior (${formatDia(antIni)} a ${formatDia(antFim)})`)}">${formatarVariacaoSeta(pctDifPer)} vs período anterior</span>`
            : '';

        const rotuloFontePer = usarRM ? `Vendas RevendaMais (${rotuloPeriodo})` : `Vendas confirmadas pelo time (${rotuloPeriodo})`;
        const rotuloMesFonte = usarRM
            ? `No mês (RevendaMais): ${fmt(vendasMesRM)}${infoMeta.temMeta ? `/${fmt(infoMeta.meta)}` : ''}`
            : `No mês (time): ${fmt(confirmadasMes)}${infoMeta.temMeta ? `/${fmt(infoMeta.meta)}` : ''}`;
        // "Definir meta" só para quem pode gravar a meta (spec 019 C); o vendedor vê só o aviso
        const blocoMetaHtml = infoMeta.temMeta
            ? `<div class="cmd-sub-note">${infoMeta.percentual}% da meta · ${ROTULO_DATA_DA_VENDA}${usarRM && devolucoesMesRM > 0 ? ` · ${devolucoesMesRM} dev.` : ''}</div>`
            : `<div class="cmd-sub-note">
                <span>${esc(infoMeta.rotulo)} · ${ROTULO_DATA_DA_VENDA}${usarRM && devolucoesMesRM > 0 ? ` · ${devolucoesMesRM} dev.` : ''}</span>
                ${podeEditarMetas() ? `<button type="button" class="btn-link cmd-foot-cta" id="cmdBtnDefinirMeta">${esc(infoMeta.acao)} →</button>` : ''}
               </div>`;

        elVendas.innerHTML = `
            <div class="cmd-card-head">
                <div>
                    <span class="cmd-card-kicker">${ic('trophy')} ${esc(rotuloFontePer)}</span>
                    <div class="cmd-hero-row">
                        <span class="cmd-hero-val">${fmt(vendasPerExibidas)}</span>
                        <span class="cmd-hero-unit">${usarRM ? 'vendas no RevendaMais' : 'confirmadas'}</span>
                        ${deltaPerHtml}
                    </div>
                </div>
                <div>
                    <span class="badge ${infoMeta.temMeta && totalVendasExibidas >= infoMeta.meta ? 'badge-success' : 'badge-neutral'}">${esc(rotuloMesFonte)}</span>
                    ${blocoMetaHtml}
                </div>
            </div>
            <div class="cmd-tick-section">${tickHtml}</div>
            <div class="cmd-mini-days-section">${miniBarsHtml}</div>
            <div class="cmd-card-foot">
                ${pendentes > 0 ? `<button type="button" class="btn-link cmd-foot-cta text-tone-warning" id="cmdBtnConfirmarVendas">${ic('zap')} Conferir ${fmt(pendentes)} vendas sugeridas (IA) →</button>` : `<span class="text-tone-muted">${ic('check-circle')} Todas indicações conferidas</span>`}
                <button type="button" class="btn-link cmd-foot-cta" id="cmdBtnVerVendas">${usarRM ? 'RevendaMais →' : 'Ver confirmadas →'}</button>
            </div>
        `;
        document.getElementById('cmdBtnDefinirMeta')?.addEventListener('click', () => {
            editandoMetas = true;
            showTab('sellers');
            mostrarVistaTime('metas', { rolar: true });
            renderMetas();   // já aberta, a aba não redesenha sozinha: aqui ela precisa abrir os campos de edição
        });
        document.getElementById('cmdBtnConfirmarVendas')?.addEventListener('click', () => {
            const buscaEl = document.getElementById('oppBusca');
            if (buscaEl) buscaEl.value = '';
            filtroIdsFila = null;
            showTab('opportunities');
            aplicarFiltroFila('confirmar');
        });
        document.getElementById('cmdBtnVerVendas')?.addEventListener('click', () => {
            const cardLoja = document.getElementById('cardVendasLoja');
            if (usarRM && cardLoja && !cardLoja.hidden) {
                revelarVisao(cardLoja);
                cardLoja.scrollIntoView({ behavior: 'smooth', block: 'center' });
            } else {
                drillTo('vendas confirmadas pelo time', c => c._vendaStatus === 'confirmada');
            }
        });
    }

    // ── CARD 2: TAREFAS & FILA DO DIA (mesma base filaRows() e mesma janela em todos os 4 itens) ──
    const elTarefas = document.getElementById('bentoTarefasHoje');
    if (elTarefas) {
        const janelaFila = document.getElementById('oppJanela')?.value ?? '7';
        const tarefas = tarefasDaFila(filaDaTela(), { janela: janelaFila, prios: ['alta', 'media'] });   // = "Fila de hoje" da fila
        const { paraHoje, feitasHoje, totalTarefas, pctProgresso, quentes: nQuentes, followups: nFollows, plantao: nPlantao, match: nMatch } = tarefas;
        const rotuloJanela = janelaFila ? `${janelaFila} dias` : 'todas as datas';

        elTarefas.innerHTML = `
            <div class="cmd-card-head">
                <div>
                    <span class="cmd-card-kicker">${ic('zap')} Tarefas &amp; Fila do Dia</span>
                    <div class="cmd-hero-row">
                        <span class="cmd-hero-val">${fmt(paraHoje)}</span>
                        <span class="cmd-hero-unit--reg">leads nas 4 filas abaixo (${esc(rotuloJanela)})</span>
                    </div>
                </div>
                <span class="badge ${feitasHoje > 0 ? 'badge-success' : 'badge-neutral'}" title="Retomadas registradas na data de referência da base (${esc(rotuloDiaBase)})">${ic('check-circle')} ${fmt(feitasHoje)} feitas</span>
            </div>
            <div class="cmd-prog-section">
                <div class="cmd-prog-track"
                    data-tip-title="Progresso da Fila do Dia"
                    data-tip-hero="${pctProgresso}% das tarefas concluídas"
                    data-tip-badge="${feitasHoje} de ${totalTarefas} tarefas"
                    data-tip-rows="Concluídas na data da base (${rotuloDiaBase}): ${feitasHoje} | Pendentes nas 4 filas (${rotuloJanela}): ${paraHoje}">`
                    + `<div class="cmd-prog-fill fill-tone-primary" style="width:${pctProgresso}%"></div>` // estilo inline dinâmico: largura calculada em tempo real
                + `</div>
            </div>
            <div class="task-prog-list">
                <div class="task-prog-item" id="cmdTaskQuentes" role="button" tabindex="0"
                    data-tip-title="Esperando resposta"
                    data-tip-hero="${fmt(nQuentes)} leads esperando"
                    data-tip-badge="Prioridade Máxima"
                    data-tip-rows="Critério: Lead esperando resposta em horário comercial | Janela: ${esc(rotuloJanela)}"
                    data-tip-foot="Clique para abrir exatamente estes leads na fila">
                    <span class="task-prog-label">${ic('flame')} <strong class="text-tone-danger">Esperando resposta</strong></span>
                    <span class="task-prog-val">${fmt(nQuentes)}</span>
                </div>
                <div class="task-prog-item" id="cmdTaskFollows" role="button" tabindex="0"
                    data-tip-title="Follow-ups do Dia"
                    data-tip-hero="${fmt(nFollows)} clientes para retomar"
                    data-tip-badge="Follow-up"
                    data-tip-rows="Critério: Retomadas agendadas para hoje ou vencidas | Janela: ${esc(rotuloJanela)}"
                    data-tip-foot="Clique para abrir exatamente estes leads na fila">
                    <span class="task-prog-label">${ic('repeat')} <strong class="text-tone-primary">Follow-ups do dia</strong></span>
                    <span class="task-prog-val">${fmt(nFollows)}</span>
                </div>
                <div class="task-prog-item" id="cmdTaskPlantao" role="button" tabindex="0"
                    data-tip-title="Plantão Fora de Horário"
                    data-tip-hero="${fmt(nPlantao)} leads sem retorno"
                    data-tip-badge="Plantão"
                    data-tip-rows="Critério: Chegaram fora do expediente e aguardam retorno | Janela: ${esc(rotuloJanela)}"
                    data-tip-foot="Clique para abrir exatamente estes leads na fila">
                    <span class="task-prog-label">${ic('moon')} <strong class="text-tone-primary">Plantão fora de hora</strong></span>
                    <span class="task-prog-val">${fmt(nPlantao)}</span>
                </div>
                <div class="task-prog-item" id="cmdTaskMatch" role="button" tabindex="0"
                    data-tip-title="Match de Estoque"
                    data-tip-hero="${fmt(nMatch)} oportunidades de aviso"
                    data-tip-badge="Match Estoque"
                    data-tip-rows="Critério: Moto desejada entrou no estoque ou está na loja sem anúncio | Janela: ${esc(rotuloJanela)}"
                    data-tip-foot="Clique para abrir exatamente estes leads na fila">
                    <span class="task-prog-label">${ic('moto')} <strong class="text-tone-primary">Match de estoque</strong></span>
                    <span class="task-prog-val">${fmt(nMatch)}</span>
                </div>
            </div>
        `;
        const abrirItemTarefa = (grupo, itens) => {
            showTab('opportunities');
            document.getElementById('oppJanela').value = janelaFila;
            document.getElementById('oppBusca').value = '';
            aplicarFiltroFila(grupo, 'alta,media', itens.map(c => c.id));
        };
        document.getElementById('cmdTaskQuentes')?.addEventListener('click', () => abrirItemTarefa('aguardando', tarefas.itens.quentes));
        document.getElementById('cmdTaskFollows')?.addEventListener('click', () => abrirItemTarefa('followups', tarefas.itens.followups));
        document.getElementById('cmdTaskPlantao')?.addEventListener('click', () => abrirItemTarefa('aguardando', tarefas.itens.plantao));
        document.getElementById('cmdTaskMatch')?.addEventListener('click', () => abrirItemTarefa('chegou', tarefas.itens.match));
        renderHojeCelular(tarefas, janelaFila);   // celular: a mesma conta no número herói do Hoje
    }

    // ── CARD 3: VELOCÍMETRO SLA & GAUGE (4 Faixas de 1ª Resposta) ──
    const elSla = document.getElementById('bentoSlaGauge');
    if (elSla) {
        const semAtend = R.filter(c => c.funil === 'sem_atendimento');
        const t1rUtil = R.map(c => c.tempo_1a_resposta_util).filter(t => t != null && t >= 0);
        const t1rFora = R.filter(c => c._fora === true).map(c => c.tempo_1a_resposta).filter(t => t != null && t >= 0);

        // 4 faixas de tempo de 1ª resposta útil: a mesma conta do Atendimento (respostaRapidaUtil, spec 019 A). As três
        // primeiras são % das 1ªs respostas; quem ficou sem atendimento humano aparece só como número
        const faixas = respostaRapidaUtil(R);
        const n15 = faixas.rapidas, n60 = faixas.ate1h, nMais1h = faixas.depois1h;
        const nSemHumano = semAtend.length;
        const totLeads = faixas.respondidas || 1;

        const pctRapido = faixas.taxa == null ? 0 : Math.round(faixas.taxa * 100);
        const corGauge = pctRapido >= 70 ? 'var(--accent-success)' : pctRapido >= 40 ? 'var(--accent-warning)' : 'var(--accent-danger)';
        const nAbandonos = R.filter(c => c.gargalo_cod === 'VEND_NAO_SEGUIU' || c.gargalo_cod === 'SEM_RESPOSTA_VEND').length;

        elSla.innerHTML = `
            <div class="cmd-card-head">
                <span class="cmd-card-kicker">${ic('timer')} SLA &amp; Atendimento</span>
                <span class="cmd-sub-note">Útil: <strong>${t1rUtil.length ? formatMinutes(median(t1rUtil)) : '—'}</strong></span>
            </div>
            <div class="sla-gauge-row">
                <div class="sla-gauge-svg-wrap" tabindex="0" aria-label="${pctRapido}% das 1ªs respostas em até 15 minutos úteis"
                    data-tip-title="1ª resposta do vendedor"
                    data-tip-hero="${pctRapido}% em até 15 min úteis"
                    data-tip-badge="Base: ${fmt(faixas.respondidas)} 1ªs respostas"
                    data-tip-rows="Conta só o expediente útil | Mediana no expediente: ${t1rUtil.length ? formatMinutes(median(t1rUtil)) : '—'} | Fora de hora (mediana): ${t1rFora.length ? formatMinutes(median(t1rFora)) : '—'}">
                    <svg viewBox="0 0 120 68" class="sla-gauge-svg">
                        <path d="M 15,60 A 45,45 0 0 1 105,60" fill="none" stroke="var(--border-color)" stroke-width="9" stroke-linecap="round"/>
                        <path d="M 15,60 A 45,45 0 0 1 105,60" fill="none" stroke="${corGauge}" stroke-width="9" stroke-linecap="round" stroke-dasharray="141.37" stroke-dashoffset="${(141.37 * (1 - pctRapido / 100)).toFixed(1)}"/>
                        <text x="60" y="50" text-anchor="middle" font-size="15" font-weight="700" fill="currentColor">${pctRapido}%</text>
                        <text x="60" y="63" text-anchor="middle" font-size="8" fill="var(--text-muted)">≤15 min útil</text>
                    </svg>
                </div>
                <div class="sla-gauge-copy">
                    <div class="cmd-sub-note">
                        <strong>${pctRapido}%</strong> das 1ªs respostas em até 15 min úteis (só o horário da loja).
                    </div>
                    <div class="cmd-sub-note text-tone-muted">
                        Fora de hora: <strong>${t1rFora.length ? formatMinutes(median(t1rFora)) : '—'}</strong>
                    </div>
                </div>
            </div>

            <!-- Barra empilhada horizontal das 4 faixas com hover rico -->
            <div class="sla-bar-section">
                <div class="sla-stacked-bar" role="meter" aria-label="Distribuição do tempo de resposta"
                    data-tip-title="Distribuição do Tempo de 1ª Resposta"
                    data-tip-hero="${fmt(faixas.respondidas)} 1ªs respostas"
                    data-tip-badge="Minutos úteis"
                    data-tip-rows="Até 15 min úteis: ${fmt(n15)} (${pct(n15, totLeads)}) | 15–60 min úteis: ${fmt(n60)} (${pct(n60, totLeads)}) | Mais de 1 h útil: ${fmt(nMais1h)} (${pct(nMais1h, totLeads)}) | Sem atendimento humano: ${fmt(nSemHumano)} (fora da conta)"
                    data-tip-foot="Clique nas opções abaixo para filtrar a lista">`
                    + `<div class="sla-seg-fast" style="flex:${Math.max(1, n15)}"></div>` // estilo inline dinâmico: proporção flex calculada em tempo real
                    + `<div class="sla-seg-mid" style="flex:${Math.max(1, n60)}"></div>` // estilo inline dinâmico: proporção flex calculada em tempo real
                    + `<div class="fill-tone-orange" style="flex:${Math.max(1, nMais1h)}"></div>` // estilo inline dinâmico: proporção flex calculada em tempo real
                    + `<div class="sla-seg-slow" style="flex:${Math.max(1, nSemHumano)}"></div>` // estilo inline dinâmico: proporção flex calculada em tempo real
                + `</div>
            </div>

            <!-- Grade 2x2 de pílulas compactas e legíveis -->
            <div class="sla-faixas-grid">
                <div class="sla-faixa-row" id="cmdSla15" role="button" tabindex="0"
                    data-tip-title="Tempo Útil ≤ 15 min"
                    data-tip-hero="${fmt(n15)} leads (${pct(n15, totLeads)})"
                    data-tip-badge="Excelente"
                    data-tip-rows="Critério: 1ª resposta humana em até 15 min úteis | Performance: Alta chance de conversão"
                    data-tip-foot="Clique para ver estes leads na lista">
                    <span class="sla-faixa-label"><span class="dot dot-success"></span> ≤15 min úteis</span>
                    <strong class="sla-faixa-val">${fmt(n15)}</strong>
                </div>
                <div class="sla-faixa-row" id="cmdSla60" role="button" tabindex="0"
                    data-tip-title="Tempo Útil 15 a 60 min"
                    data-tip-hero="${fmt(n60)} leads (${pct(n60, totLeads)})"
                    data-tip-badge="Atenção"
                    data-tip-rows="Critério: Esperaram de 15 a 60 min de expediente"
                    data-tip-foot="Clique para ver estes leads na lista">
                    <span class="sla-faixa-label"><span class="dot dot-warning"></span> 15–60m</span>
                    <strong class="sla-faixa-val">${fmt(n60)}</strong>
                </div>
                <div class="sla-faixa-row" id="cmdSlaMais1h" role="button" tabindex="0"
                    data-tip-title="Tempo Útil Maior que 1 Hora"
                    data-tip-hero="${fmt(nMais1h)} leads (${pct(nMais1h, totLeads)})"
                    data-tip-badge="Gargalo"
                    data-tip-rows="Critério: Demora superior a 60 min úteis | Risco: Perda de interesse"
                    data-tip-foot="Clique para ver estes leads na lista">
                    <span class="sla-faixa-label"><span class="dot dot-orange"></span> &gt;1h útil</span>
                    <strong class="sla-faixa-val">${fmt(nMais1h)}</strong>
                </div>
                <div class="sla-faixa-row" id="cmdSlaSemHumano" role="button" tabindex="0"
                    data-tip-title="Sem Atendimento Humano"
                    data-tip-hero="${fmt(nSemHumano)} leads"
                    data-tip-badge="Crítico"
                    data-tip-rows="Critério: Apenas mensagem do robô ou lead abandonado | Fica fora da conta dos 15 min (não houve resposta para medir)"
                    data-tip-foot="Clique para ver leads sem atendimento humano">
                    <span class="sla-faixa-label"><span class="dot dot-danger"></span> S/ humano</span>
                    <strong class="sla-faixa-val text-tone-danger">${fmt(nSemHumano)}</strong>
                </div>
            </div>

            <div class="cmd-card-foot--compact">
                <span>Horário útil: <strong>08h às 18h</strong></span>
                <span id="cmdDrillAbandDeck" class="cmd-foot-cta text-tone-warning"
                    data-tip-title="Leads com Abandono / Sem Retorno"
                    data-tip-hero="${fmt(nAbandonos)} perdas registradas"
                    data-tip-badge="Vendedor não seguiu"
                    data-tip-rows="Critério: Conversas onde o cliente sumiu após falta de retorno do time"
                    data-tip-foot="Clique para ver na lista">${ic('zap')} Abandonos: <strong>${fmt(nAbandonos)}</strong></span>
            </div>
        `;
        document.getElementById('cmdSla15')?.addEventListener('click', () => drillTo('respondidos em até 15 min úteis', c => c.tempo_1a_resposta_util != null && c.tempo_1a_resposta_util <= 15));
        document.getElementById('cmdSla60')?.addEventListener('click', () => drillTo('respondidos entre 15 e 60 min úteis', c => c.tempo_1a_resposta_util != null && c.tempo_1a_resposta_util > 15 && c.tempo_1a_resposta_util <= 60));
        document.getElementById('cmdSlaMais1h')?.addEventListener('click', () => drillTo('esperaram mais de 1h por resposta útil', c => c.tempo_1a_resposta_util != null && c.tempo_1a_resposta_util > 60));
        document.getElementById('cmdSlaSemHumano')?.addEventListener('click', () => drillTo('leads sem atendimento humano', null, { filterFunnel: 'sem_atendimento' }));
        document.getElementById('cmdDrillAbandDeck')?.addEventListener('click', () => drillTo('loja não respondeu / não deu seguimento', c => c.gargalo_cod === 'VEND_NAO_SEGUIU' || c.gargalo_cod === 'SEM_RESPOSTA_VEND'));
    }

    // ── CARD 4: PULSO DO ESTOQUE & DEMANDA (Clawback / Scout) ──
    const elEstoque = document.getElementById('bentoEstoquePulso');
    if (elEstoque) {
        const rapido = ESTOQUE.filter(it => diasNaLoja(it) <= 15).length;
        const normal = ESTOQUE.filter(it => diasNaLoja(it) > 15 && diasNaLoja(it) < 30).length;
        const paradas = ESTOQUE.filter(motoParada).length;

        const dossies = typeof dossieAprovado === 'function' ? ESTOQUE.filter(dossieAprovado).length : 0;
        const semAn = (typeof SEM_ANUNCIO !== 'undefined' ? SEM_ANUNCIO.length : 0);
        const espSemAn = filaDaTela().filter(esperaSemAnuncio).length;
        const reduzidas = ESTOQUE.filter(it => reducaoPreco(it) > 0).length;

        elEstoque.innerHTML = `
            <div class="cmd-card-head">
                <div>
                    <span class="cmd-card-kicker">${ic('package')} Pulso do Estoque</span>
                    <div class="cmd-hero-row">
                        <span class="cmd-hero-val">${fmt(ESTOQUE.length)}</span>
                        <span class="cmd-hero-unit">motos no site</span>
                    </div>
                </div>
                <button type="button" class="btn-link cmd-foot-cta" id="cmdBtnVerEstoque">Ver estoque →</button>
            </div>
            <div class="stock-mix-section">
                <div class="stock-mix-bar"
                    data-tip-title="Composição e Giro do Estoque"
                    data-tip-hero="${fmt(ESTOQUE.length)} motos cadastradas"
                    data-tip-badge="Pulso da Loja"
                    data-tip-rows="Giro Rápido (≤15d): ${rapido} motos (${pct(rapido, ESTOQUE.length || 1)}) | Giro Normal (16–29d): ${normal} motos (${pct(normal, ESTOQUE.length || 1)}) | Paradas (≥30d): ${paradas} motos (${pct(paradas, ESTOQUE.length || 1)})"
                    data-tip-foot="Clique para abrir a aba de estoque">`
                    + `<div class="stock-seg-active" style="flex:${Math.max(1, rapido)}"></div>` // estilo inline dinâmico: proporção flex calculada em tempo real
                    + `<div class="stock-seg-new" style="flex:${Math.max(1, normal)}"></div>` // estilo inline dinâmico: proporção flex calculada em tempo real
                    + `<div class="fill-tone-danger" style="flex:${Math.max(1, paradas)}"></div>` // estilo inline dinâmico: proporção flex calculada em tempo real
                + `</div>
                <div class="cmd-tick-meta">
                    <span><span class="dot dot-success"></span> ${rapido} rápido</span>
                    <span><span class="dot dot-info"></span> ${normal} normal</span>
                    <span><span class="dot dot-danger"></span> ${paradas} paradas</span>
                </div>
            </div>
            <div class="task-prog-list">
                <div class="task-prog-item" id="cmdStockDossie" role="button" tabindex="0"
                    data-tip-title="Dossiês Aprovados"
                    data-tip-hero="${fmt(dossies)} de ${fmt(ESTOQUE.length)} motos"
                    data-tip-badge="${Math.round((dossies / (ESTOQUE.length || 1)) * 100)}% do estoque"
                    data-tip-rows="Motos com PDF de vistoria e histórico gerados e aprovados para envio"
                    data-tip-foot="Clique para abrir a aba de estoque">
                    <span class="task-prog-label">${ic('file-text')} Dossiês aprovados</span>
                    <span class="task-prog-val">${fmt(dossies)} / ${fmt(ESTOQUE.length)}</span>
                </div>
                <div class="task-prog-item" id="cmdStockSemAnuncio" role="button" tabindex="0"
                    data-tip-title="Motos na Loja sem Anúncio"
                    data-tip-hero="${fmt(semAn)} motos fisicamente na loja"
                    data-tip-badge="${fmt(espSemAn)} na fila"
                    data-tip-rows="Entradas na loja que ainda não estão publicadas no site | Oportunidade: avisar clientes antes da publicação"
                    data-tip-foot="Clique para abrir o estoque">
                    <span class="task-prog-label">${ic('zap')} Na loja s/ anúncio</span>
                    <span class="task-prog-val">${fmt(semAn)} (${fmt(espSemAn)} fila)</span>
                </div>
                <div class="task-prog-item" id="cmdStockReduzidas" role="button" tabindex="0"
                    data-tip-title="Motos com Preço Reduzido"
                    data-tip-hero="${fmt(reduzidas)} motos em oportunidade"
                    data-tip-badge="Preço Baixou"
                    data-tip-rows="Motos com desconto recente no site | Oportunidade de reativar leads antigos"
                    data-tip-foot="Clique para abrir motos com desconto no estoque">
                    <span class="task-prog-label">${ic('tag')} Preço reduzido / Oportunidade</span>
                    <span class="task-prog-val">${fmt(reduzidas)} motos</span>
                </div>
            </div>
        `;
        document.getElementById('cmdBtnVerEstoque')?.addEventListener('click', () => showTab('stock'));
        document.getElementById('cmdStockDossie')?.addEventListener('click', () => showTab('stock'));
        document.getElementById('cmdStockSemAnuncio')?.addEventListener('click', () => showTab('stock'));
        document.getElementById('cmdStockReduzidas')?.addEventListener('click', () => showTab('stock'));
    }
}

function renderOverview(R) {
    if (typeof renderMinhaSemana === 'function') renderMinhaSemana();   // jogo do atendimento (gamificacao.js)
    if (typeof renderHoje8h === 'function') { renderHoje8h(); renderInteligencia(); }   // "Hoje às 8h" e Inteligência (gerente.js)
    renderVendasLoja();
    renderCommandDeckOverview(R);
    // Vendas do período pela data da venda (spec 019 A): a conversa pode ter começado antes do período
    const vendidos = vendasPelaData(baseRows('', ''), G.de, G.ate, dataDaVenda);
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

    const vendasRMPeriodo = obterVendasReaisRM().filter(v => (!G.de || v.data >= G.de) && (!G.ate || v.data <= G.ate));
    // Mais vendas do time que da loja (RevendaMais ainda sem a venda lançada): a cobertura em % não faz sentido
    const cobTexto = vendasRMPeriodo.length && confirmadas <= vendasRMPeriodo.length ? ` • ${fmt(confirmadas)} de ${fmt(vendasRMPeriodo.length)} vendas da loja (${pct(confirmadas, vendasRMPeriodo.length)} no WhatsApp)` : '';

    document.getElementById('kpiGrid').innerHTML = [
        kpi('message', fmt(R.length) + delta(R.length, A && A.length, {}, ant), 'Leads no período', `${fmt(Math.round(R.length / nDias))} por dia com atividade`, 'kpi-primary',
            'Explorar todos', () => drillTo('todos os leads do filtro', null)),
        kpi('check-circle', fmt(confirmadas) + delta(confirmadas, ant && vendasPelaData(baseRows('', ''), ant.de, ant.ate, dataDaVenda).length, {}, ant), 'Vendas confirmadas (time)',
            `Pela data da venda • ${fmt(sugeridas)} indicações da IA aguardam conferência`
                + (compradores.length && !vendasRMPeriodo.length ? ` • ${pct(confirmadas, compradores.length)} dos compradores` : '')
                + cobTexto, 'kpi-success',
            'Ver confirmadas', () => { const ids = new Set(vendidos.map(c => c.id)); drillTo(`vendas confirmadas pelo time no período (${ROTULO_DATA_DA_VENDA})`, c => ids.has(c.id), {}, { semPeriodo: true }); }),
        kpi('file-text', pct(R.filter(c => c._proposta).length, R.length) + delta(taxaProp(R), A && taxaProp(A), { pontos: true, fmtAnt: pctN }, ant), 'Chegaram a proposta',
            `${fmt(R.filter(c => c._proposta).length)} leads receberam valor/condição`, 'kpi-warning',
            'Ver', () => drillTo('leads que chegaram a proposta ou além', c => c._proposta)),
        kpi('alert', fmt(semAtend.length) + delta(semAtend.length, A && A.filter(c => c.funil === 'sem_atendimento').length, { menorMelhor: true }, ant),
            'Sem atendimento humano', `${pct(semAtend.length, R.length)} — só mensagem automática ou nada`, 'kpi-danger',
            'Ver', () => drillTo('leads sem atendimento humano', null, { filterFunnel: 'sem_atendimento' })),
        kpi('timer', (t1r.length ? formatMinutes(median(t1r)) : '—') + delta(medT1R(R), A && medT1R(A), { menorMelhor: true, fmtAnt: formatMinutes }, ant), 'Mediana da 1ª resposta',
            `em horário útil ${t1rUtil.length ? formatMinutes(median(t1rUtil)) : '—'} • lead fora do horário espera ${t1rFora.length ? formatMinutes(median(t1rFora)) : '—'}`, 'kpi-cyan'),
        kpi('flame', fmt(quentes.length), 'Quentes aguardando', 'prioridade alta, cliente esperando resposta', 'kpi-accent',
            'Abrir fila', abrirQuentes),
    ].join('');
    bindKpiActions('kpiGrid');
    const nota = document.getElementById('kpiComparacao');
    if (nota) {
        const comparou = !!ant && !!document.querySelector('#kpiGrid .kpi-delta');
        nota.hidden = !comparou;
        nota.textContent = comparou ? `▲▼ comparam com ${ant.mes ? 'o mesmo trecho do mês anterior' : ant.dias === 1 ? 'o dia anterior' : `os ${ant.dias} dias anteriores`} (${formatDia(ant.de)} a ${formatDia(ant.ate)}).` : '';
    }

    renderInsights(R);
    renderWeekly(R);
    renderSafras(R);
    renderOverviewFunnelBento(R);
    renderOverviewTopMotosBento(R);
    renderOverviewGargalosFinBento(R);
    renderCanais(R);
    renderHeatmap(R);
    renderT1RHour(R);
}


// Período anterior para os ▲▼ (só quando há data inicial): regra em intervaloAnterior (operacao.js)
function periodoAnterior() {
    if (!G.de) return null;
    const dia = d => new Date(d + 'T12:00:00');
    const fim = G.ate || D.conversas.reduce((m, c) => (c._dia > m ? c._dia : m), '');
    const ant = intervaloAnterior(G.de, fim, G.dias);
    if (!ant) return null;
    const dias = Math.round((dia(ant.fim) - dia(ant.ini)) / 86400000) + 1;
    return { de: ant.ini, ate: ant.fim, dias, mes: G.dias === 'mes', rows: baseRows(ant.ini, ant.fim) };
}

// ▲▼ contra o período anterior. pontos = diferença em pontos percentuais (para taxas)
function delta(atual, anterior, { menorMelhor = false, pontos = false, fmtAnt = fmt } = {}, ant = null) {
    if (anterior == null || atual == null || !ant) return '';
    let txt, dif;
    if (pontos) {
        dif = (atual - anterior) * 100;
        txt = formatarVariacaoSeta(dif, { sufixo: ' p.p.', casas: 0, limiar: 0.5 });
        if (txt === '=') return `<span class="kpi-delta neutral" title="${esc(tituloAnt(ant, fmtAnt(anterior)))}">= </span>`;
    } else {
        if (!anterior) return '';
        dif = (atual - anterior) / anterior * 100;
        txt = formatarVariacaoSeta(dif, { sufixo: '%', casas: 0, limiar: 1 });
        if (txt === '=') return `<span class="kpi-delta neutral" title="${esc(tituloAnt(ant, fmtAnt(anterior)))}">=</span>`;
    }
    const bom = menorMelhor ? dif < 0 : dif > 0;
    return `<span class="kpi-delta ${bom ? 'good' : 'bad'}" title="${esc(tituloAnt(ant, fmtAnt(anterior)))}">${txt}</span>`;
}

function tituloAnt(ant, valor) {
    return `Período anterior (${ant.dias === 1 ? formatDia(ant.de) : `${formatDia(ant.de)} a ${formatDia(ant.ate)}, ${ant.dias} dias`}): ${valor}`;
}

const kpiActions = {};
let kpiSeq = 0;

let insightsExpandidos = false;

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
    const cleanVal = stripHtml(value);
    const cleanSub = stripHtml(sub);
    const tipAttrs = ` data-tip-title="${esc(label)}" data-tip-hero="${esc(cleanVal)}" data-tip-badge="${esc(actionLabel || 'KPI')}" data-tip-rows="${esc(cleanSub)}" data-tip-foot="${action ? (ativo ? 'Filtro aplicado: clique para voltar' : 'Clique para ver na lista') : ''}"`;

    return `<div class="kpi-card ${cls}${action ? ' kpi-clickable' : ''}${ativo ? ' kpi-active' : ''}"${attrs}${tipAttrs}>
        <div class="kpi-head"><span class="kpi-icon">${ic(icon)}</span><span class="kpi-label">${esc(label)}</span></div>
        <span class="kpi-value">${value}</span>
        ${sub ? `<span class="kpi-sub">${esc(sub)}</span>` : ''}
        ${dica}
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
    if (!grid) return;
    const btnToggle = document.getElementById('btnToggleInsights');
    const out = [];
    if (!R.length) {
        grid.innerHTML = vazioHTML('Nenhum lead no filtro atual.');
        if (btnToggle) btnToggle.hidden = true;
        return;
    }

    const quentes = quentesAguardando();
    if (quentes.length) out.push({
        type: 'critical', title: 'Clientes quentes sem resposta', metric: fmt(quentes.length),
        body: `${fmt(quentes.filter(c => c._diasParado <= 2).length)} escreveram nos últimos 2 dias e aguardam vendedor.`,
        // Abre os "Quentes" (aguardando resposta, alta, até 7 dias); dizia "fila de follow-up", que é outro botão
        action: ['Abrir os quentes na fila', abrirQuentes],
    });

    // Lista de tarefas: mesma base da fila (segue o período pela última mensagem), para o clique mostrar o mesmo número
    const aConfirmar = filaDaTela().filter(vendaAConferir);
    if (aConfirmar.length) out.push({
        type: 'warning', title: 'Vendas para confirmar', metric: fmt(aConfirmar.length),
        body: 'Leads indicados pela IA ou RevendaMais aguardando conferência do time.',
        action: ['Abrir lista', () => { showTab('opportunities'); aplicarFiltroFila('confirmar'); }],
    });

    const conferidas = filaRows().filter(c => vendas[c.id] && c.funil === 'fechamento' && (!c.tipo_negocio || c.tipo_negocio === 'compra' || c.tipo_negocio === 'troca'));
    const acertos = conferidas.filter(c => vendas[c.id].status === 'confirmada').length;
    const naoViu = filaRows().filter(c => vendas[c.id] && vendas[c.id].status === 'confirmada' && c.funil !== 'fechamento').length;
    if (conferidas.length || naoViu) out.push({
        type: conferidas.length && acertos / conferidas.length < 0.8 ? 'warning' : 'success', title: 'Acerto da IA nas vendas',
        metric: conferidas.length ? pct(acertos, conferidas.length) : '—',
        body: `${fmt(acertos)} confirmadas de ${fmt(conferidas.length)} indicadas pelo time` + (naoViu ? ` (${fmt(naoViu)} não vistas pela IA)` : '') + '.',
        action: aConfirmar.length ? ['Conferir as que faltam', () => { showTab('opportunities'); aplicarFiltroFila('confirmar'); }] : null,
    });

    const naoSeguiu = R.filter(c => c.gargalo_cod === 'VEND_NAO_SEGUIU' || c.gargalo_cod === 'SEM_RESPOSTA_VEND');
    if (naoSeguiu.length) {
        const porVend = contar(naoSeguiu.filter(c => c.gargalo_cod === 'VEND_NAO_SEGUIU'), c => c.vendedor_principal);
        const top = porVend[0];
        out.push({
            type: 'critical', title: 'Perdas por falta de retorno da loja', metric: pct(naoSeguiu.length, R.length),
            body: `${fmt(naoSeguiu.length)} leads pararam sem resposta da loja.` + (top ? ` Principal: ${shortName(top[0])} (${fmt(top[1])}).` : ''),
            action: ['Ver conversas', () => drillTo('loja não respondeu / não deu seguimento', c => c.gargalo_cod === 'VEND_NAO_SEGUIU' || c.gargalo_cod === 'SEM_RESPOSTA_VEND')],
        });
    }

    const comHora = R.filter(c => c._fora != null);
    const fora = comHora.filter(c => c._fora);
    const tDentro = comHora.filter(c => !c._fora).map(c => c.tempo_1a_resposta).filter(t => t != null && t >= 0);
    const tFora = fora.map(c => c.tempo_1a_resposta).filter(t => t != null && t >= 0);
    if (fora.length && tDentro.length && tFora.length) out.push({
        type: 'warning', title: 'Leads fora do horário comercial', metric: pct(fora.length, comHora.length),
        body: `Espera mediana de ${formatMinutes(median(tFora))} vs ${formatMinutes(median(tDentro))} em horário útil.`,
        action: ['Ver leads fora do horário', () => drillTo('leads que chegaram fora do horário comercial', c => c._fora === true)],
    });

    const chegouQuem = filaDaTela().filter(querChegou);
    if (chegouQuem.length) {
        const top = contar(chegouQuem, c => c._estoque.find(chegouAgora).nome).slice(0, 3);
        out.push({
            type: 'success', title: 'Chegou moto que clientes procuravam', metric: fmt(chegouQuem.length),
            body: `Entraram no site nos últimos ${DIAS_CHEGOU} dias: ${top.map(([n, q]) => `${n} (${q})`).join(', ')}.`,
            action: ['Ver quem avisar', () => { showTab('opportunities'); aplicarFiltroFila('chegou'); }],
        });
    }

    const naLojaQuem = filaDaTela().filter(esperaSemAnuncio);
    if (naLojaQuem.length) {
        const top = contar(naLojaQuem, c => c._semAnuncio[0].nome).slice(0, 3);
        out.push({
            type: 'success', title: 'Já está na loja, falta o anúncio', metric: fmt(naLojaQuem.length),
            body: `Entraram no estoque e ainda não estão no site: ${top.map(([n, q]) => `${n} (${q})`).join(', ')}.`,
            action: ['Ver quem avisar', () => { showTab('opportunities'); aplicarFiltroFila('semanuncio'); }],
        });
    }

    const paradas = ESTOQUE.filter(motoParada);
    if (paradas.length) out.push({
        type: 'warning', title: `Motos paradas há ${DIAS_PARADA}+ dias`, metric: fmt(paradas.length),
        body: `Motos com ≤1 lead no último mês. Capital parado pedindo revisão de preço ou anúncio.`,
        action: ['Ver na aba Motos', () => { showTab('products'); aplicarFiltroEstoque('paradas'); }],
    });

    const voltouEstoque = R.filter(perdeuPorFaltaTemAgora);
    if (voltouEstoque.length) {
        const top = contar(voltouEstoque, c => c._estoque[0].nome).slice(0, 3);
        out.push({
            type: 'success', title: 'A moto que queriam voltou ao estoque', metric: fmt(voltouEstoque.length),
            body: `Desistiram por falta da moto que agora está no site: ${top.map(([n, q]) => `${n} (${q})`).join(', ')}.`,
            action: ['Ver quem chamar', () => { showTab('opportunities'); aplicarFiltroFila('estoque'); }],
        });
    }

    const reat = R.reduce((s, c) => s + (c.reativacoes || 0), 0);
    const reatResp = R.reduce((s, c) => s + (c.reativacoes_respondidas || 0), 0);
    const semFollowUp = R.filter(c => c._proposta && sumiuAposVendedor(c) && (c.toques_apos_cliente || 0) < 2);
    if (reat >= 10 && semFollowUp.length) out.push({
        type: 'critical', title: 'Follow-up gera resposta e falta fazer', metric: pct(reatResp, reat),
        body: `Taxa de resposta em retomadas. ${fmt(semFollowUp.length)} leads com proposta sumiram sem novo contato.`,
        action: ['Ver quem retomar', () => drillTo('receberam proposta, sumiram e não tiveram follow-up', c => c._proposta && sumiuAposVendedor(c) && (c.toques_apos_cliente || 0) < 2)],
    });

    const semEstoque = contar(R.filter(c => c.gargalo_cod === 'SEM_ESTOQUE' && c._mk), c => c._mk).slice(0, 3);
    if (semEstoque.length) out.push({
        type: 'warning', title: 'Procuradas e sem estoque', metric: fmt(R.filter(c => c.gargalo_cod === 'SEM_ESTOQUE').length),
        body: `Leads perdidos por falta de estoque. Principais: ${semEstoque.map(([k, n]) => `${nomeModelo(k)} (${n})`).join(', ')}.`,
        action: ['Ver na aba Motos', () => showTab('products')],
    });

    const devComInteressados = !escopoCarteira ? DEVOLUCOES_RM.filter(d => (d._candidatos || []).length > 0) : [];
    if (devComInteressados.length) {
        const totalLeads = devComInteressados.reduce((s, d) => s + d._candidatos.length, 0);
        out.push({
            type: 'warning', title: 'Motos devolvidas tinham clientes procurando', metric: `${fmt(devComInteressados.length)} moto(s)`,
            body: `motos consignadas voltaram ao proprietário sem venda, mas somaram ${fmt(totalLeads)} lead(s) interessados no WhatsApp. Confira a lista para recalibrar a pedida com os proprietários ou atender esses clientes com opções similares.`,
            action: ['Ver movimentação da loja', () => {
                const loja = document.getElementById('cardVendasLoja');
                if (loja && !loja.hidden) { revelarVisao(loja); loja.scrollIntoView({ behavior: 'smooth', block: 'start' }); }
            }],
        });
    }

    const fin = R.filter(c => c.fin_tentou);
    const finRep = fin.filter(c => c.fin_aprovado === false);
    if (fin.length >= 5) out.push({
        type: 'warning', title: 'Crédito reprovado', metric: pct(finRep.length, fin.length),
        body: `De ${fmt(fin.length)} propostas com financiamento, terminaram reprovadas.`,
        action: ['Ver reprovados', () => drillTo('financiamento reprovado', c => c.fin_tentou && c.fin_aprovado === false)],
    });

    const modelos = agruparModelos(R).filter(m => m.leads >= 10);
    const melhor = modelos.sort((a, b) => (b.proposta / b.leads) - (a.proposta / a.leads))[0];
    if (melhor) out.push({
        type: 'success', title: 'Modelo que mais avança', metric: nomeModelo(melhor.key),
        body: `${pct(melhor.proposta, melhor.leads)} dos ${fmt(melhor.leads)} leads receberam proposta (${fmt(melhor.vendas)} vendas).`,
        action: ['Ver leads do modelo', () => drillTo(`modelo ${nomeModelo(melhor.key)}`, c => c._mk === melhor.key)],
    });

    const canais = contar(R, c => c.canal).filter(([canal, n]) => n >= 30 && canal !== 'Origem não identificada')
        .map(([canal, n]) => ({ canal, n, taxa: R.filter(c => c.canal === canal && c._proposta).length / n }))
        .sort((a, b) => b.taxa - a.taxa);
    if (canais.length >= 2) out.push({
        type: 'success', title: 'Canal com mais propostas', metric: canais[0].canal,
        body: `${pct(canais[0].taxa * canais[0].n, canais[0].n)} dos leads chegam a proposta (vs ${pct(canais[canais.length - 1].taxa * canais[canais.length - 1].n, canais[canais.length - 1].n)} em ${canais[canais.length - 1].canal}).`,
    });

    // Ordenação: crítico > atenção > informativo
    const URGENCIA = { critical: 0, warning: 1, success: 2 };
    out.forEach((ins, i) => { ins.ordem = i; });
    out.sort((a, b) => (URGENCIA[a.type] ?? 3) - (URGENCIA[b.type] ?? 3) || a.ordem - b.ordem);

    // Controle de expansão
    if (btnToggle) {
        if (out.length > 4) {
            btnToggle.hidden = false;
            btnToggle.textContent = insightsExpandidos ? 'Recolher' : `Ver todos (${out.length})`;
            btnToggle.onclick = () => {
                insightsExpandidos = !insightsExpandidos;
                renderInsights(R);
            };
        } else {
            btnToggle.hidden = true;
            insightsExpandidos = false;
        }
    }

    // Lista no estilo dos Ajustes do iPhone: ícone de cor pela urgência, título e explicação, número e a ação com seta
    const ICONE_SINAL = { critical: 'alert-circle', warning: 'alert', success: 'bulb' };
    grid.innerHTML = out.map((ins, i) => {
        const ocultar = (!insightsExpandidos && i >= 4);
        const tipBadge = ins.type === 'critical' ? 'Alerta Crítico' : ins.type === 'warning' ? 'Atenção' : 'Oportunidade';
        return `
        <div class="insight-linha ${ins.type}${ocultar ? ' insight-hidden' : ''}"
            data-tip-title="${esc(ins.title)}"
            data-tip-hero="${esc(ins.metric)}"
            data-tip-badge="${esc(tipBadge)}"
            data-tip-rows="${esc(ins.body)}">
            <span class="insight-icone" aria-hidden="true">${ic(ICONE_SINAL[ins.type] || 'bulb')}</span>
            <div class="insight-texto">
                <div class="insight-title">${esc(ins.title)}</div>
                <div class="insight-body">${esc(ins.body)}</div>
            </div>
            <span class="insight-metric">${esc(ins.metric)}</span>
            ${ins.action ? `<button type="button" class="insight-action" data-i="${i}">${esc(ins.action[0])}${ic('chevron-right')}</button>` : '<span></span>'}
        </div>`;
    }).join('');

    grid.querySelectorAll('.insight-action').forEach(b => b.addEventListener('click', () => out[b.dataset.i].action[1]()));
}

// Evolução semanal em dois gráficos (spec 019 C): o VOLUME (leads e propostas, pela semana do 1º contato) e o RESULTADO
// (vendas do time pela data da venda e o que o RevendaMais lançou, pela semana da operação). Juntos num gráfico só, as
// barras de leads (dezenas) achatavam as vendas (unidades) e cada série contava por uma data diferente.
function renderWeekly(R) {
    const contagem = {};
    R.forEach(c => { if (c._semana) contagem[c._semana] = (contagem[c._semana] || 0) + 1; });
    // Vendas do time no período pela data da venda (vendasPelaData, operacao.js): a conversa pode ser de antes
    const vendasTime = vendasPelaData(baseRows('', ''), G.de, G.ate, dataDaVenda);
    const semanaDaVenda = c => inicioSemana(String(dataDaVenda(c)).slice(0, 10));
    const todas = Object.keys(contagem).sort();
    // Conversas antigas isoladas (uma ou outra semana perdida meses antes) esticam o eixo sem informar nada
    const inicio = todas.find(s => contagem[s] >= 5) || todas[0] || vendasTime.map(semanaDaVenda).sort()[0];
    const semanas = [];
    if (inicio) {
        const d = new Date(inicio + 'T12:00:00');
        const ultima = [todas[todas.length - 1] || inicio, ...vendasTime.map(semanaDaVenda)].sort().at(-1);
        while (isoLocal(d) <= ultima) {
            semanas.push(isoLocal(d));
            d.setDate(d.getDate() + 7);
        }
    }
    const ultimaDia = D.conversas.reduce((m, c) => (c._dia > m ? c._dia : m), '');
    const emAndamento = s => new Date(s + 'T12:00:00').getTime() + 6 * 86400000 > new Date(ultimaDia + 'T12:00:00').getTime();
    const por = s => R.filter(c => c._semana === s);
    const vendasDaSemana = s => vendasTime.filter(c => semanaDaVenda(c) === s);
    // Venda antiga (de conversa de meses antes) não estica o eixo: conta no selo e é dita na ajuda
    const antesDoEixo = semanas.length ? vendasTime.filter(c => semanaDaVenda(c) < semanas[0]).length : 0;
    const cor = (base, s) => emAndamento(s) ? base.replace(/[\d.]+\)$/, '0.25)') : base;
    const tracejado = { borderDash: ctx => emAndamento(semanas[ctx.p1DataIndex]) ? [6, 4] : undefined };
    // RevendaMais: o que a loja de fato lançou, pela semana da operação (não do 1º contato). Não depende da
    // análise da IA nem dos filtros de leads; quem só vê a própria carteira não tem a loja toda para comparar.
    const listaVendasRM = obterVendasReaisRM();
    const listaDevsRM = obterDevolucoesReaisRM();
    const comRM = !escopoCarteira && (listaVendasRM.length > 0 || listaDevsRM.length > 0);
    const porSemanaRM = lista => {
        const n = {};
        lista.forEach(v => { const s = inicioSemana(v.data); n[s] = (n[s] || 0) + 1; });
        return semanas.map(s => n[s] || 0);
    };
    const vendasRMSem = porSemanaRM(listaVendasRM);
    const devsRMSem = porSemanaRM(listaDevsRM);

    // Selos do período: volume e resultado, com a regra de cada número no balão
    const elPills = document.getElementById('weeklySummaryPills');
    if (elPills) {
        const totalLeads = R.length;
        const totalProp = R.filter(c => c._proposta).length;
        const totalConf = vendasTime.length;
        // Totais do selo no período do filtro do topo (antes somavam a lista inteira do RevendaMais)
        const noPeriodoRM = x => (!G.de || (x.data || '') >= G.de) && (!G.ate || (x.data || '') <= G.ate);
        const totalRM = comRM ? listaVendasRM.filter(noPeriodoRM).length : 0;
        const totalDevRM = comRM ? listaDevsRM.filter(noPeriodoRM).length : 0;

        let pillsHtml = `<span class="badge badge-primary badge-interactive"
            data-tip-title="Volume do período"
            data-tip-hero="${fmt(totalLeads)} leads"
            data-tip-badge="${pct(totalProp, totalLeads || 1)} proposta"
            data-tip-rows="Leads (pela data do 1º contato): ${fmt(totalLeads)} | Chegaram a proposta: ${fmt(totalProp)} (${pct(totalProp, totalLeads || 1)})"
            data-tip-foot="Clique numa semana do gráfico de volume para ver os leads">${ic('message')} <strong>${fmt(totalLeads)}</strong> leads · <strong>${fmt(totalProp)}</strong> propostas</span>`;
        pillsHtml += ` <span class="badge badge-success badge-interactive"
            data-tip-title="Resultado do período"
            data-tip-hero="${fmt(totalConf)} vendas do time"
            data-tip-badge="${ROTULO_DATA_DA_VENDA}"
            data-tip-rows="Vendas confirmadas pelo time: ${fmt(totalConf)}${comRM ? ` | Vendas RevendaMais: ${fmt(totalRM)} | Devoluções: ${fmt(totalDevRM)}` : ''}"
            data-tip-foot="Clique numa semana do gráfico de resultado para ver as vendas">${ic('cart')} <strong>${fmt(totalConf)}</strong> vendas do time${comRM && totalRM > 0 ? ` · <strong>${fmt(totalRM)}</strong> RevendaMais` : ''}${comRM && totalDevRM > 0 ? ` · <span class="text-tone-rose">${fmt(totalDevRM)} dev.</span>` : ''}</span>`;
        elPills.innerHTML = pillsHtml;
    }

    const ajuda = document.getElementById('chartWeeklyHelp');
    if (ajuda) ajuda.textContent = 'Volume: leads e propostas pela semana do 1º contato (semanas com menos de 5 leads no início ficam de fora). '
        + 'Resultado: vendas do time pela semana da venda'
        + (comRM ? ' e o que o RevendaMais lançou (vendas e devoluções da loja toda, sem depender da IA nem dos filtros)' : '')
        + '. Semana com * ainda está em andamento. Clique numa barra para ver a lista daquela semana.'
        + (antesDoEixo ? ` ${fmt(antesDoEixo)} venda(s) do time de antes de ${formatDia(semanas[0])} contam no selo, mas ficam fora do gráfico.` : '');
    const rotulos = semanas.map(s => formatDia(s).slice(0, 5) + (emAndamento(s) ? '*' : ''));
    const legenda = { position: 'top', labels: { usePointStyle: true, boxWidth: 7, boxHeight: 7, padding: 10, font: { size: 12 } } };
    const tituloSemana = items => 'Semana de ' + formatDia(semanas[items[0].dataIndex]) + (emAndamento(semanas[items[0].dataIndex]) ? ' (em andamento)' : '');

    // 1. Volume: leads e propostas (barras), pela semana do 1º contato
    mkChart('chartWeekly', {
        data: {
            labels: rotulos,
            datasets: [
                { type: 'bar', label: 'Leads', data: semanas.map(s => por(s).length), backgroundColor: semanas.map(s => cor('rgba(10,132,255,0.55)', s)), borderRadius: 4 },
                { type: 'bar', label: 'Chegaram a proposta', data: semanas.map(s => por(s).filter(c => c._proposta).length), backgroundColor: semanas.map(s => cor('rgba(255,204,0,0.75)', s)), borderRadius: 4 },
            ],
        },
        options: {
            responsive: true, maintainAspectRatio: false, interaction: { mode: 'index', intersect: false },
            plugins: {
                legend: legenda,
                tooltip: { callbacks: { title: tituloSemana, afterBody: items => {
                    const s = semanas[items[0].dataIndex], leads = por(s).length, prop = por(s).filter(c => c._proposta).length;
                    return leads ? [`Taxa de proposta: ${pct(prop, leads)}`] : [];
                } } },
            },
            scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
            ...onChartClick(i => drillTo(`leads da semana de ${formatDia(semanas[i])}`, c => c._semana === semanas[i])),
        },
    });

    // 2. Resultado: vendas do time (pela data da venda) e do RevendaMais (pela data da operação)
    const resultado = [
        { type: 'bar', label: 'Vendas confirmadas', data: semanas.map(s => vendasDaSemana(s).length), backgroundColor: semanas.map(s => cor('rgba(48,209,88,0.8)', s)), borderRadius: 4 },
    ];
    if (comRM) resultado.push(
        { type: 'bar', label: 'Vendas (RevendaMais)', _rm: true, data: vendasRMSem, backgroundColor: semanas.map(s => cor('rgba(112,215,255,0.8)', s)), borderRadius: 4 },
        { type: 'line', label: 'Devoluções (RevendaMais)', _rm: true, data: devsRMSem, borderColor: '#ff2d55', backgroundColor: '#ff2d55',
          tension: 0.15, borderWidth: 2, pointStyle: 'triangle', pointRadius: 4, segment: tracejado },
    );
    mkChart('chartWeeklyResultado', {
        data: { labels: rotulos, datasets: resultado },
        options: {
            responsive: true, maintainAspectRatio: false, interaction: { mode: 'index', intersect: false },
            plugins: {
                legend: legenda,
                tooltip: { callbacks: { title: tituloSemana, afterBody: items => {
                    if (!comRM) return [];
                    const i = items[0].dataIndex, saldo = (vendasRMSem[i] || 0) - (devsRMSem[i] || 0);
                    return [`Saldo do RevendaMais: ${saldo >= 0 ? '+' : ''}${saldo} moto(s)`];
                } } },
            },
            scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
            ...onChartClick((i, ds) => {
                // Linha do RevendaMais não tem leads por trás: leva à lista de vendas da loja logo abaixo
                const loja = document.getElementById('cardVendasLoja');
                if (resultado[ds]?._rm && loja && !loja.hidden) return loja.scrollIntoView({ behavior: 'smooth', block: 'start' });
                const ids = new Set(vendasDaSemana(semanas[i]).map(c => c.id));
                drillTo(`vendas da semana de ${formatDia(semanas[i])} (${ROTULO_DATA_DA_VENDA})`, c => ids.has(c.id), {}, { semPeriodo: true });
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
    const celula = (taxa, n, r, dias) => taxa == null
        ? `<span class="cell-sub" title="A semana ainda não completou ${dias} dias">em maturação (${fmt(n)} até agora)</span>`
        : `<div class="safra-cell-wrap"><span>${pctN(taxa)} <small class="amostra">(${fmt(n)})</small></span><div class="safra-bar">`
          + `<i class="safra-bar-fill safra-bar-fill--${dias}" style="width:${Math.min(100, Math.round(taxa * 100 * 3))}%"></i>` // estilo inline dinâmico: largura calculada em tempo real
          + `</div></div>`;
    renderDataTable('tblSafras', [
        { key: 'semana', label: 'Semana do 1º contato', fmt: v => 'semana de ' + formatDia(v) },
        { key: 'leads', label: 'Compradores', num: true, fmt: fmt },
        { key: 'v14', label: 'Compraram em até 14 dias', num: true, html: r => celula(r.v14, r.n14, r, 14) },
        { key: 'v30', label: 'Compraram em até 30 dias', num: true, html: r => celula(r.v30, r.n30, r, 30) },
    ], linhas, { sort: 'semana', onRow: r => drillTo(`compradores da semana de ${formatDia(r.semana)}`, c => c._semana === r.semana) });
}

const DESFECHO_TONE_CLASS = {
    vendido: 'fill-tone-success',
    aberto: 'fill-tone-primary',
    estoque: 'fill-tone-danger',
    dinheiro: 'fill-tone-warning',
    silencio: 'fill-tone-muted',
    outros: 'fill-tone-purple',
};

function renderOverviewFunnelBento(R) {
    const el = document.getElementById('overviewFunnelBento');
    if (!el) return;
    if (!R.length) {
        el.innerHTML = vazioHTML('Nenhum lead no filtro atual.', acaoDoFiltro(), { classe: 'empty bento-empty-msg' });
        return;
    }

    const etapas = FUNNEL_ORDER.slice(1);
    const total = R.length;
    const chegou = s => R.filter(c => STAGE_IDX[c.funil] >= STAGE_IDX[s]).length;
    const semAt = R.filter(c => c.funil === 'sem_atendimento').length;

    let maxPerda = -1, maxEtapa = null;
    let tempAnt = total - semAt;
    etapas.forEach((s, i) => {
        const n = chegou(s);
        if (i > 0 && tempAnt > 0) {
            const conv = Math.round((n / tempAnt) * 100);
            const perda = 100 - conv;
            if (perda > maxPerda) {
                maxPerda = perda;
                maxEtapa = s;
            }
        }
        tempAnt = n;
    });

    let html = '<div class="bento-funnel-stages">';
    let anterior = total - semAt;
    etapas.forEach((s, i) => {
        const n = chegou(s);
        const conv = i === 0 ? null : (anterior ? Math.round((n / anterior) * 100) : 0);
        const isMax = (s === maxEtapa && maxPerda > 0);
        const wPct = Math.max(2, Math.round((n / total) * 100));
        const rotulo = FUNNEL_LABELS[s] || s;

        html += `<div class="bento-funnel-row" data-stage="${s}" role="button" tabindex="0"
            data-tip-title="Etapa do Funil: ${esc(rotulo)}"
            data-tip-hero="${fmt(n)} leads (${pct(n, total)})"
            data-tip-badge="${conv != null ? `${conv}% da etapa anterior` : 'Etapa inicial'}"
            data-tip-rows="Avançaram até aqui: ${fmt(n)} leads | Retenção da etapa anterior: ${conv != null ? conv + '%' : '100%'}${isMax ? ` | Maior queda do funil: ${formatarVariacaoSeta(-maxPerda)}` : ''}"
            data-tip-foot="Clique para explorar os leads desta etapa">
            <div class="bento-funnel-row-head">
                <span class="bento-funnel-stage-name">
                    <span class="bento-funnel-stage-dot funnel-stage-fill-${s}"></span>
                    ${esc(rotulo)}
                    ${isMax ? `<span class="badge badge-danger bento-moto-badge-sm">${formatarVariacaoSeta(-maxPerda)}</span>` : ''}
                </span>
                <span class="bento-funnel-stage-stats"><strong>${fmt(n)}</strong> <small class="bento-funnel-stage-pct">(${pct(n, total)})</small></span>
            </div>
            <div class="bento-funnel-track">`
                + `<div class="bento-funnel-fill funnel-stage-fill-${s}" style="width:${wPct}%"></div>` // estilo inline dinâmico: largura calculada em tempo real
            + `</div>
        </div>`;
        anterior = n;
    });
    html += '</div>';

    // ── PARTE INFERIOR: COMO TERMINARAM AS CONVERSAS (DESFECHOS) ──
    const desfechosContagem = DESFECHOS.map(d => ({
        ...d,
        count: R.filter(c => c._desfecho === d.key).length,
    }));

    html += '<div class="bento-section-divider">';
    html += '<div class="desfechos-header">'
        + '<span class="desfechos-title">Como terminaram as conversas (Desfechos)</span>'
        + `<span>${fmt(total)} conversas</span>`
        + '</div>';

    // Barra multicor empilhada de desfechos com hover rico
    html += '<div class="desfechos-stacked-bar" role="meter" aria-label="Distribuição dos desfechos">';
    desfechosContagem.forEach(d => {
        if (d.count > 0) {
            const toneCls = DESFECHO_TONE_CLASS[d.key] || 'fill-tone-primary';
            html += `<div class="${toneCls}" style="flex:${d.count}"` // estilo inline dinâmico: proporção flex calculada em tempo real
                + ` data-tip-title="Desfecho: ${esc(d.label)}"
                data-tip-hero="${fmt(d.count)} conversas (${pct(d.count, total)})"
                data-tip-badge="Desfecho"
                data-tip-foot="Clique no desfecho abaixo para filtrar conversas"></div>`;
        }
    });
    html += '</div>';

    // Grade de desfechos clicáveis e hover rico
    html += '<div class="desfechos-grid">';
    desfechosContagem.forEach(d => {
        const toneCls = DESFECHO_TONE_CLASS[d.key] || 'fill-tone-primary';
        html += `<div class="bento-desfecho-item" data-desfecho="${esc(d.key)}" role="button" tabindex="0"
            data-tip-title="${esc(d.label)}"
            data-tip-hero="${fmt(d.count)} conversas"
            data-tip-badge="${pct(d.count, total)} do período"
            data-tip-foot="Clique para abrir conversas deste desfecho">
            <div class="bento-desfecho-head">
                <span class="status-dot-xs ${toneCls}"></span>
                <span class="text-truncate">${esc(d.label.split(' (')[0].replace('Perdido: ', ''))}</span>
            </div>
            <div class="bento-desfecho-val">${fmt(d.count)} <small class="bento-desfecho-pct">(${pct(d.count, total)})</small></div>
        </div>`;
    });
    html += '</div></div>';

    el.innerHTML = html;
    el.querySelectorAll('.bento-funnel-row').forEach(row => {
        const s = row.dataset.stage;
        const handler = () => {
            const ids = new Set(R.filter(c => STAGE_IDX[c.funil] >= STAGE_IDX[s]).map(c => c.id));
            drillTo(`chegaram a ${FUNNEL_LABELS[s] || s} ou além`, c => ids.has(c.id));
        };
        row.addEventListener('click', handler);
        row.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); handler(); } });
    });
    el.querySelectorAll('.bento-desfecho-item').forEach(item => {
        const k = item.dataset.desfecho;
        const dObj = DESFECHOS.find(x => x.key === k);
        const label = dObj ? dObj.label : k;
        const handler = () => drillTo(`desfecho: ${label.toLowerCase()}`, c => c._desfecho === k);
        item.addEventListener('click', handler);
        item.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); handler(); } });
    });
}

function renderOverviewTopMotosBento(R) {
    const el = document.getElementById('overviewTopMotosBento');
    if (!el) return;
    const top = agruparModelos(R).sort((a, b) => b.leads - a.leads).slice(0, 6);
    if (!top.length) {
        el.innerHTML = vazioHTML('Nenhum lead com modelo identificado no período.', acaoDoFiltro(), { classe: 'empty bento-empty-msg' });
        return;
    }
    const maxLeads = top[0].leads || 1;
    let html = '<div class="bento-motos-list">';
    top.forEach((m, idx) => {
        const pctBar = Math.max(3, Math.round((m.leads / maxLeads) * 100));
        const unEstoque = ESTOQUE.filter(it => m.key.length >= 3 && /[A-Z]/.test(m.key) && modeloKey(it.nome).includes(m.key)).length;
        const badgeEstoque = unEstoque > 0
            ? `<span class="badge badge-success bento-moto-badge-sm"><span class="dot dot-success"></span> ${unEstoque} no site</span>`
            : `<span class="badge badge-danger bento-moto-badge-sm"><span class="dot dot-danger"></span> 0 no site${m.estoque ? ` — ${m.estoque} perdidos` : ''}</span>`;
        const tipBadge = unEstoque > 0 ? `${unEstoque} disponíveis no site` : 'Sem estoque no site';
        const tipRows = `Chegaram a proposta: ${fmt(m.proposta)} (${pct(m.proposta, m.leads)}) | Unidades no site: ${unEstoque}${m.estoque ? ` | Perdidos por falta de estoque: ${m.estoque}` : ''}`;
        html += `<div class="bento-moto-row" data-mk="${esc(m.key)}" role="button" tabindex="0"
            data-tip-title="${esc(m.nome)}"
            data-tip-hero="${fmt(m.leads)} leads interessados"
            data-tip-badge="${esc(tipBadge)}"
            data-tip-rows="${esc(tipRows)}"
            data-tip-foot="Clique para filtrar conversas deste modelo">
            <div class="bento-moto-head">
                <span class="bento-moto-name-wrap" title="${esc(m.nome)}"><span class="bento-moto-rank">#${idx + 1}</span>${esc(m.nome)}</span>
                <span class="bento-moto-badges">${badgeEstoque}</span>
            </div>
            <div class="bento-moto-bars">
                <div class="bento-moto-track">`
                    + `<div class="bento-moto-fill-prop" style="width:${pctBar}%"></div>` // estilo inline dinâmico: largura calculada em tempo real
                + `</div>
                <span class="bento-moto-prop-pct"><strong class="bento-moto-leads">${fmt(m.leads)}</strong> leads · <strong>${pct(m.proposta, m.leads)}</strong> prop.</span>
            </div>
        </div>`;
    });
    html += '</div>';
    el.innerHTML = html;
    el.querySelectorAll('.bento-moto-row').forEach(row => {
        const handler = () => {
            const mk = row.dataset.mk;
            drillTo(`modelo ${nomeModelo(mk)}`, c => c._mk === mk);
        };
        row.addEventListener('click', handler);
        row.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); handler(); } });
    });
}

// Leads de cada modalidade da barra de pagamento da Visão geral. Um lead pode estar em mais de uma (pediu simulação e
// deu moto na troca): "Outros / Não informado" é quem não está em nenhuma. Antes era o total menos a soma das três,
// e quem estava em duas era descontado duas vezes — 2026-11-08
function contarModalidades(R) {
    const fin = R.filter(c => c.fin_tentou || c.forma_pagto === 'Financiamento');
    const trocaLeads = R.filter(c => c.tipo_negocio === 'troca' || c.forma_pagto === 'Troca');
    const aVistaLeads = R.filter(c => c.forma_pagto === 'À vista' || c.forma_pagto === 'A vista' || c.forma_pagto === 'Dinheiro / PIX');
    const comModalidade = new Set([...fin, ...trocaLeads, ...aVistaLeads]);
    return { fin, trocaLeads, aVistaLeads, nFin: fin.length, nTroca: trocaLeads.length, nAVista: aVistaLeads.length,
        nOutros: R.length - comModalidade.size };
}

function renderOverviewGargalosFinBento(R) {
    const el = document.getElementById('overviewGargalosFinBento');
    if (!el) return;
    if (!R.length) {
        el.innerHTML = vazioHTML('Nenhum lead no filtro atual.', acaoDoFiltro(), { classe: 'empty bento-empty-msg' });
        return;
    }

    const total = R.length;

    // 1. TOP 5 GARGALOS DO PERÍODO
    const perdas = R.filter(c => c.gargalo_cod && c.gargalo_cod !== 'VENDA_FECHADA');
    const motivos = contar(perdas, c => c.gargalo_cod).slice(0, 5);

    let html = '<div class="bento-stack-col">';

    html += '<div>';
    html += '<div class="desfechos-header">'
        + '<span class="desfechos-title">Top 5 Gargalos do Período</span>'
        + `<span class="text-tone-danger">${fmt(perdas.length)} perdas</span>`
        + '</div>';

    if (motivos.length) {
        html += '<div class="bento-gargalos-list">';
        motivos.forEach(([k, n]) => {
            const rotulo = BOTTLENECK_LABELS[k] || k;
            const toneCls = MOTIVOS_SILENCIO.has(k) ? 'fill-tone-muted' : MOTIVOS_DINHEIRO.has(k) ? 'fill-tone-warning' : k === 'SEM_ESTOQUE' ? 'fill-tone-danger' : 'fill-tone-purple';
            const wG = Math.max(3, Math.round((n / (perdas.length || 1)) * 100));
            html += `<div class="bento-gargalo-row" data-gargalo="${esc(k)}" role="button" tabindex="0"
                data-tip-title="Gargalo: ${esc(rotulo)}"
                data-tip-hero="${fmt(n)} perdas (${pct(n, total)})"
                data-tip-badge="${pct(n, perdas.length || 1)} dos gargalos"
                data-tip-rows="Ocorrências no período: ${fmt(n)} leads | Impacto relativo: ${pct(n, perdas.length || 1)} de todas as perdas"
                data-tip-foot="Clique para abrir conversas com este gargalo">
                <div class="bento-gargalo-head">
                    <span class="bento-gargalo-name"><span class="status-dot-xs ${toneCls}"></span>${esc(rotulo)}</span>
                    <span class="bento-gargalo-stats"><strong>${fmt(n)}</strong> <small class="bento-gargalo-pct">(${pct(n, total)})</small></span>
                </div>
                <div class="bento-gargalo-track">`
                    + `<div class="bento-gargalo-fill ${toneCls}" style="width:${wG}%"></div>` // estilo inline dinâmico: largura calculada em tempo real
                + `</div>
            </div>`;
        });
        html += '</div>';
    } else {
        html += vazioHTML('Nenhum gargalo identificado no período.', acaoDoFiltro(), { tag: 'div', classe: 'bento-empty-msg' });
    }
    html += '</div>';

    // 2. RAIO-X DE FINANCIAMENTO, TROCA E À VISTA
    const { fin, trocaLeads, nFin, nTroca, nAVista, nOutros } = contarModalidades(R);
    const finAprov = fin.filter(c => c.fin_aprovado === true).length;
    const finRepr = fin.filter(c => c.fin_aprovado === false).length;
    const taxaAprovFin = (finAprov + finRepr) > 0 ? finAprov / (finAprov + finRepr) : null;

    const trocaProp = trocaLeads.filter(c => c._proposta).length;
    const trocaVendas = trocaLeads.filter(c => c._vendaStatus === 'confirmada').length;

    html += '<div class="bento-section-divider">';
    html += '<div class="bento-pagto-head"><span>Raio-X de Financiamento &amp; Troca</span></div>';

    html += '<div class="bento-fin-grid bento-fin-grid--2col">';

    // Card Financiamento com hover rico
    html += `<div class="bento-fin-item" data-tipo="fin" role="button" tabindex="0"
        data-tip-title="Simulações e Financiamentos"
        data-tip-hero="${fmt(nFin)} leads com financiamento"
        data-tip-badge="${taxaAprovFin != null ? `${pctN(taxaAprovFin)} aprovados` : 'Em análise'}"
        data-tip-rows="Aprovados: ${fmt(finAprov)} | Reprovados: ${fmt(finRepr)} | Taxa efetiva de aprovação: ${taxaAprovFin != null ? pctN(taxaAprovFin) : '—'}"
        data-tip-foot="Clique para ver os leads com financiamento">
        <div class="bento-fin-label">${ic('bank')} Financiamento</div>
        <div class="bento-fin-val">${fmt(nFin)}</div>
        <div class="bento-fin-pct">
            ${taxaAprovFin != null ? `<span class="dot dot-success"></span> <strong>${pctN(taxaAprovFin)}</strong> aprov. (${fmt(finAprov)})` : `${fmt(finAprov)} aprov.`}
            ${finRepr > 0 ? ` · ${fmt(finRepr)} repr.` : ''}
        </div>
    </div>`;

    // Card Troca com hover rico
    html += `<div class="bento-fin-item" data-tipo="troca" role="button" tabindex="0"
        data-tip-title="Leads com Moto na Troca"
        data-tip-hero="${fmt(nTroca)} leads com troca"
        data-tip-badge="${pct(trocaProp, nTroca)} receberam proposta"
        data-tip-rows="Chegaram a proposta: ${fmt(trocaProp)} (${pct(trocaProp, nTroca)}) | Vendas confirmadas com troca: ${fmt(trocaVendas)}"
        data-tip-foot="Clique para ver os leads com moto na troca">
        <div class="bento-fin-label">${ic('refresh')} Moto na Troca</div>
        <div class="bento-fin-val">${fmt(nTroca)}</div>
        <div class="bento-fin-pct">
            <strong>${pct(trocaProp, nTroca)}</strong> proposta${trocaVendas > 0 ? ` · <strong>${fmt(trocaVendas)}</strong> vendas` : ''}
        </div>
    </div>`;

    html += '</div>';

    // Barra de distribuição das modalidades com hover rico
    html += '<div class="bento-pagto-bar">'
        + `<div class="fill-tone-primary" style="flex:${Math.max(1, nFin)}"` // estilo inline dinâmico: proporção flex calculada em tempo real
            + ` data-tip-title="Modalidade: Financiamento"
            data-tip-hero="${fmt(nFin)} leads (${pct(nFin, total)})"
            data-tip-badge="Financiamento"
            data-tip-rows="Leads que tentaram ou citaram financiamento bancário"></div>`
        + `<div class="fill-tone-purple" style="flex:${Math.max(1, nTroca)}"` // estilo inline dinâmico: proporção flex calculada em tempo real
            + ` data-tip-title="Modalidade: Moto na Troca"
            data-tip-hero="${fmt(nTroca)} leads (${pct(nTroca, total)})"
            data-tip-badge="Troca"
            data-tip-rows="Clientes que pretendem dar moto usada como parte do pagamento"></div>`
        + `<div class="fill-tone-success" style="flex:${Math.max(1, nAVista)}"` // estilo inline dinâmico: proporção flex calculada em tempo real
            + ` data-tip-title="Modalidade: À vista / PIX"
            data-tip-hero="${fmt(nAVista)} leads (${pct(nAVista, total)})"
            data-tip-badge="À vista"
            data-tip-rows="Clientes com pagamento à vista ou PIX"></div>`
        + `<div class="fill-tone-muted" style="flex:${Math.max(1, nOutros)}"` // estilo inline dinâmico: proporção flex calculada em tempo real
            + ` data-tip-title="Modalidade: Outros / Não informado"
            data-tip-hero="${fmt(nOutros)} leads (${pct(nOutros, total)})"
            data-tip-badge="Sem detalhe"
            data-tip-rows="Forma de pagamento não especificada na conversa"></div>`
        + '</div>';

    html += '<div class="bento-pagto-legend">'
        + `<span class="bento-pagto-chip"><span class="status-dot-xs fill-tone-primary"></span><span class="bento-pagto-chip-name">Fin: <strong>${fmt(nFin)}</strong></span></span>`
        + `<span class="bento-pagto-chip"><span class="status-dot-xs fill-tone-purple"></span><span class="bento-pagto-chip-name">Troca: <strong>${fmt(nTroca)}</strong></span></span>`
        + `<span class="bento-pagto-chip"><span class="status-dot-xs fill-tone-success"></span><span class="bento-pagto-chip-name">À vista: <strong>${fmt(nAVista)}</strong></span></span>`
        + '</div>';

    html += '</div></div>';

    el.innerHTML = html;

    el.querySelectorAll('.bento-gargalo-row').forEach(row => {
        const k = row.dataset.gargalo;
        const handler = () => drillTo(`gargalo: ${BOTTLENECK_LABELS[k] || k}`, c => c.gargalo_cod === k);
        row.addEventListener('click', handler);
        row.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); handler(); } });
    });

    el.querySelectorAll('.bento-fin-item').forEach(item => {
        const tipo = item.dataset.tipo;
        if (tipo === 'fin') {
            const handler = () => drillTo('financiamento (tentaram ou citaram)', c => c.fin_tentou || c.forma_pagto === 'Financiamento');
            item.addEventListener('click', handler);
            item.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); handler(); } });
        } else if (tipo === 'troca') {
            const handler = () => drillTo('com moto na troca', c => c.tipo_negocio === 'troca' || c.forma_pagto === 'Troca');
            item.addEventListener('click', handler);
            item.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); handler(); } });
        }
    });
}


function renderHeatmap(R) {
    const comHora = R.filter(c => c._fora != null);
    const nComercial = comHora.filter(c => !c._fora).length;
    const nFora = comHora.filter(c => c._fora).length;
    const elHeatBadges = document.getElementById('heatmapSummaryBadges');
    if (elHeatBadges) {
        elHeatBadges.innerHTML = `
            <span class="badge badge-success" title="Dentro do horário comercial">${ic('sun')} ${fmt(nComercial)} comercial (${pct(nComercial, comHora.length || 1)})</span>
            <span class="badge badge-warning" title="Fora do horário comercial (noite / domingo)">${ic('moon')} ${fmt(nFora)} fora (${pct(nFora, comHora.length || 1)})</span>
        `;
    }

    const m = Array.from({ length: 7 }, () => Array(24).fill(0));
    R.forEach(c => { if (c.dia_semana != null && c.hora_contato != null) m[c.dia_semana][c.hora_contato]++; });
    const max = Math.max(1, ...m.flat());
    let html = '<div class="hm-row hm-head"><span></span>' + Array.from({ length: 24 }, (_, h) => `<span>${h % 3 === 0 ? h + 'h' : ''}</span>`).join('') + '</div>';
    m.forEach((linha, d) => {
        html += `<div class="hm-row"><span class="hm-label">${DIAS_SEMANA[d]}</span>` + linha.map((n, h) => {
            const comercial = foraDoHorario({ dia_semana: d, hora_contato: h }) === false;
            const a = n ? 0.12 + 0.88 * (n / max) : 0.04;
            const tipTitle = `${DIAS_SEMANA[d]} às ${h}h`;
            const tipBadge = comercial ? 'Horário comercial' : 'Fora do horário';
            const tipRows = `Volume: ${n} lead(s) iniciado(s) | Horário: ${comercial ? 'Expediente comercial útil' : 'Noite, madrugada ou domingo'}`;
            return `<button type="button" class="hm-cell${comercial ? ' hm-biz' : ''}" style="background:rgba(10,132,255,${a.toFixed(2)})"` // estilo inline dinâmico: opacidade do heatmap calculada em tempo real
                + ` data-d="${d}" data-h="${h}"
                data-tip-title="${tipTitle}"
                data-tip-hero="${n} lead(s)"
                data-tip-badge="${tipBadge}"
                data-tip-rows="${tipRows}"
                data-tip-foot="Clique para ver os leads deste horário"
                aria-label="${DIAS_SEMANA[d]} ${h}h: ${n} leads"></button>`;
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
    const t1rUtil = R.map(c => c.tempo_1a_resposta_util).filter(t => t != null && t >= 0);
    const t1rFora = R.filter(c => c._fora === true).map(c => c.tempo_1a_resposta).filter(t => t != null && t >= 0);
    const elT1rBadges = document.getElementById('t1rHourBadges');
    if (elT1rBadges) {
        elT1rBadges.innerHTML = `
            <span class="badge badge-primary" title="Mediana em horário comercial útil">${ic('timer')} Útil: <strong>${t1rUtil.length ? formatMinutes(median(t1rUtil)) : '—'}</strong></span>
            <span class="badge badge-neutral" title="Mediana de espera fora do horário comercial">${ic('moon')} Fora: <strong>${t1rFora.length ? formatMinutes(median(t1rFora)) : '—'}</strong></span>
        `;
    }

    const horas = Array.from({ length: 24 }, (_, h) => h);
    const t = h => R.filter(c => c.hora_contato === h).map(c => c.tempo_1a_resposta).filter(x => x != null && x >= 0);
    mkChart('chartT1RHour', {
        data: {
            labels: horas.map(h => h + 'h'),
            datasets: [
                { type: 'line', label: 'Mediana 1ª resposta (min)', data: horas.map(h => { const a = t(h); return a.length ? Math.round(median(a)) : null; }),
                  borderColor: '#ffcc00', backgroundColor: '#ffcc00', tension: 0.3, spanGaps: true, yAxisID: 'y' },
                { type: 'bar', label: 'Leads', data: horas.map(h => R.filter(c => c.hora_contato === h).length),
                  backgroundColor: horas.map(h => (h >= 8 && h < 18) ? 'rgba(10,132,255,0.35)' : 'rgba(10,132,255,0.15)'), yAxisID: 'y2' },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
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

const CANAL_CORES_MAP = {
    'WhatsApp': '#30d158',
    'Instagram': '#ff375f',            // conversa no direct (SellFlux)
    'WhatsApp via Instagram': '#bf5af2',   // chamou no WhatsApp vindo do Instagram (2026-11-04)
    'Facebook': '#0a84ff',
    'Site': '#0a84ff',
    'Web': '#0a84ff',
    'OLX': '#ff9500',
    'Telefone': '#5e5ce6',
    'Balcão': '#40c8e0',
    'Indicação': '#ffcc00',
};

function renderCanais(R) {
    const totalLeads = R.length || 1;
    const linhas = contar(R, c => c.canal).map(([canal, n]) => {
        const rows = R.filter(c => c.canal === canal);
        const t = rows.map(c => c.tempo_1a_resposta).filter(x => x != null && x >= 0);
        return {
            canal, leads: n, share: n / totalLeads,
            proposta: rows.filter(c => c._proposta).length / n,
            vendas: rows.filter(c => c._vendaStatus === 'confirmada').length,
            semAtend: rows.filter(c => c.funil === 'sem_atendimento').length / n,
            t1r: t.length ? median(t) : null,
        };
    });

    // 1. Tabela de Canais (preserva 100% dos contratos)
    renderDataTable('tblCanais', [
        { key: 'canal', label: 'Canal' },
        { key: 'leads', label: 'Leads', num: true, fmt: fmt },
        { key: 'share', label: '% do total', num: true, fmt: v => pctN(v) },
        { key: 'proposta', label: 'Chegou a proposta', num: true, html: r => pctComN(r.proposta, r.leads), title: '% dos leads do canal que receberam valor/condição ou foram além (entre parênteses, quantos leads)' },
        { key: 'vendas', label: 'Vendas destes leads', num: true, fmt: fmt, title: 'Vendas confirmadas dos leads que chegaram por este canal no período (a conversão do canal). O total de vendas do período, pela data da venda, está no cartão Vendas confirmadas.' },
        { key: 'semAtend', label: 'Sem atendimento humano', num: true, fmt: v => pctN(v), bad: v => v > 0.1 },
        { key: 't1r', label: 'Mediana 1ª resposta', num: true, fmt: v => v == null ? '—' : formatMinutes(v) },
    ], linhas, { sort: 'leads', onRow: r => drillTo(`canal ${r.canal}`, c => c.canal === r.canal) });

    // 2. Gráfico de Rosca (Donut) no canvas #chartCanaisDonut
    const cvDonut = document.getElementById('chartCanaisDonut');
    if (cvDonut) {
        const topCanais = linhas.slice(0, 5);
        const outrosLeads = linhas.slice(5).reduce((s, r) => s + r.leads, 0);
        const donutLabels = topCanais.map(r => r.canal);
        const donutData = topCanais.map(r => r.leads);
        const palette = ['#30d158', '#ff375f', '#0a84ff', '#ffcc00', '#0a84ff', '#5e5ce6'];
        const donutColors = topCanais.map((r, i) => CANAL_CORES_MAP[r.canal] || palette[i % palette.length]);
        if (outrosLeads > 0) {
            donutLabels.push('Outros');
            donutData.push(outrosLeads);
            donutColors.push('#8e8e93');
        }

        const corBordaCanvas = (document.documentElement.dataset.theme === 'light') ? '#ffffff' : '#1c1c1e';

        // Números de cada fatia ("Outros" soma os canais fora do top 5)
        const outrasLinhas = linhas.slice(5);
        const somaOutros = k => outrasLinhas.reduce((s, r) => s + (r[k] || 0), 0);
        const linhaDaFatia = i => donutLabels[i] === 'Outros'
            ? { canal: 'Outros', leads: outrosLeads, share: outrosLeads / (totalLeads || 1), vendas: somaOutros('vendas'),
                proposta: outrosLeads ? outrasLinhas.reduce((s, r) => s + r.proposta * r.leads, 0) / outrosLeads : 0, t1r: null }
            : topCanais[i];
        const elDonutCenter = document.getElementById('canaisDonutCenter');
        const centroTotal = () => { if (elDonutCenter) elDonutCenter.innerHTML = `<strong>${fmt(R.length)}</strong><small>leads</small>`; };
        const centroFatia = i => {
            const r = linhaDaFatia(i);
            if (elDonutCenter && r) elDonutCenter.innerHTML = `<span class="canais-donut-canal">${esc(r.canal)}</span>`
                + `<strong>${fmt(r.leads)}</strong><small>${pctN(r.share)} dos leads</small>`
                + `<span class="canais-donut-extra">Proposta ${pctN(r.proposta)} · ${fmt(r.vendas)} venda(s)</span>`
                + (r.t1r != null ? `<span class="canais-donut-extra">1ª resposta ${formatMinutes(r.t1r)}</span>` : '');
        };

        mkChart('chartCanaisDonut', {
            type: 'doughnut',
            data: {
                labels: donutLabels,
                datasets: [{
                    data: donutData,
                    backgroundColor: donutColors,
                    borderWidth: 2,
                    borderColor: corBordaCanvas,
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: '70%',
                plugins: {
                    legend: { display: false },
                    tooltip: { enabled: false },   // os valores aparecem no centro do gráfico ao passar o mouse
                },
                ...onChartClick(i => {
                    const cNome = donutLabels[i];
                    if (cNome === 'Outros') drillTo('outros canais', c => !donutLabels.slice(0, 5).includes(c.canal));
                    else drillTo(`canal ${cNome}`, c => c.canal === cNome);
                }),
                // Depois do onChartClick, que também define onHover (cursor): aqui o centro mostra o canal sob o mouse
                onHover: (evt, ativos) => {
                    evt.native.target.style.cursor = ativos.length ? 'pointer' : 'default';
                    if (ativos.length) centroFatia(ativos[0].index); else centroTotal();
                },
            }
        });

        centroTotal();
        cvDonut.onmouseleave = centroTotal;

        // Legenda: só cor e nome (os números ficam no gráfico, ao passar o mouse, e na aba Tabela)
        const legenda = document.getElementById('canaisLegenda');
        if (legenda) {
            legenda.innerHTML = donutLabels.map((nome, i) => `<li><button type="button" class="canais-legenda-item" data-i="${i}">`
                + `<span class="canais-legenda-cor" style="background:${donutColors[i]}"></span>${esc(nome)}</button></li>`).join('');   // estilo inline dinâmico: cor do canal
            legenda.querySelectorAll('.canais-legenda-item').forEach(b => {
                const i = +b.dataset.i;
                const grafico = Chart.getChart('chartCanaisDonut');
                const realcar = ativo => {
                    if (!grafico) return;
                    grafico.setActiveElements(ativo ? [{ datasetIndex: 0, index: i }] : []);
                    grafico.update();
                    if (ativo) centroFatia(i); else centroTotal();
                };
                b.addEventListener('mouseenter', () => realcar(true));
                b.addEventListener('mouseleave', () => realcar(false));
                b.addEventListener('focus', () => realcar(true));
                b.addEventListener('blur', () => realcar(false));
                b.addEventListener('click', () => {
                    const nome = donutLabels[i];
                    if (nome === 'Outros') drillTo('outros canais', c => !donutLabels.slice(0, 5).includes(c.canal));
                    else drillTo(`canal ${nome}`, c => c.canal === nome);
                });
            });
        }
    }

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
    const blob = new Blob(['﻿' + linhas.join('\n') + '\n'], { type: 'text/csv;charset-utf-8;' });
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
            overnightBanner.innerHTML = `<span>${ic('moon')} <strong>${fmt(leadsFora.length)}</strong> cliente(s) escreveram fora do horário comercial e aguardam retorno</span>
                <button type="button" class="btn-action" id="btnAtenderForaHorario">Atender plantão →</button>`;
            document.getElementById('btnAtenderForaHorario')?.addEventListener('click', () => {
                window.atenderListaEspecifica(leadsFora.map(c => c.id), 'Plantão / Fora do Horário');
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


// ═══════════════════════════════════════════════
// ATENDIMENTO (vendedores)
// ═══════════════════════════════════════════════

// Faixas da 1ª resposta por vendedor, em minutos úteis (spec 019 A: o rótulo diz o que a conta usa)
const T1R_FAIXAS = [
    { label: 'até 15 min úteis', test: t => t != null && t <= RESPOSTA_RAPIDA_MIN, color: '#30d158' },
    { label: '15–60 min', test: t => t > 15 && t <= 60, color: '#00c7be' },
    { label: '1–4 h', test: t => t > 60 && t <= 240, color: '#ffcc00' },
    { label: '4–24 h', test: t => t > 240 && t <= 1440, color: '#ff9500' },
    { label: 'mais de 24 h', test: t => t > 1440, color: '#ff453a' },
    { label: 'sem resposta', test: t => t == null, color: '#545458' },
];

function statsVendedor(rows, primeiras = rows) {
    const t = primeiras.map(c => c.tempo_1a_resposta).filter(x => x != null && x >= 0);
    const tUtil = primeiras.map(c => c.tempo_1a_resposta_util).filter(x => x != null && x >= 0);
    const n = rows.length;
    // "% até 15 min" em minutos úteis, sobre as 1ªs respostas (spec 019 A): a mesma conta do velocímetro e do cartão
    const rapida = respostaRapidaUtil(primeiras);
    return {
        leads: n,
        primeiras: primeiras.length,
        respondidas: rapida.respondidas,
        t1r: t.length ? median(t) : null,
        rapido: rapida.taxa,
        t1rUtil: tUtil.length ? median(tUtil) : null,
        naoSeguiu: rows.filter(c => c.gargalo_cod === 'VEND_NAO_SEGUIU').length / (n || 1),
        proposta: rows.filter(c => c._proposta).length / (n || 1),
        vendas: rows.filter(c => c._vendaStatus === 'confirmada').length,
    };
}

// ── Avaliação do atendimento (spec 018) ──
// O ranking pela nota da IA saiu: a tabela do time (gerente) e o cartão "Sua semana" (carteira) ficam em
// gamificacao.js (renderAvaliacao), com os números prontos do bloco `avaliacao` do data.js.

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
    document.getElementById('gerenciarResumo').textContent = `Vendedores na loja${nDesligados ? ` (${nDesligados} desligado${nDesligados > 1 ? 's' : ''})` : ''}`;
    const quando = v => {
        if (!ultima[v]) return '—';
        const d = diasEntre(ultima[v].slice(0, 10), hojeISO());
        return `${formatDia(ultima[v])} · ${d <= 0 ? 'hoje' : d === 1 ? 'há 1 dia' : `há ${d} dias`}`;
    };
    const etiqueta = v => {
        const i = vendedoresInativos[v];
        return i ? ` <span class="tag-mini tag-parada" title="${esc(`Desligado em ${formatDia(i.desde)}${i.por ? ' por ' + i.por : ''}`)}">desligado</span>`
            + (pode && modoServidor && ehGerenteAtual ? ` <button type="button" class="btn-link" data-ger-redistribuir="${esc(v)}">Dividir os clientes</button>` : '') : '';
    };
    document.getElementById('tblGerenciar').innerHTML = `<thead><tr><th>Vendedor</th><th class="num">Conversas</th><th>Última conversa</th>
        <th title="Desmarque quando o vendedor sair da loja">Está na loja</th></tr></thead><tbody>${nomes.map(v => `<tr class="${desligado(v) ? 'rank-fora' : ''}">
        <td><strong>${esc(shortName(v))}</strong>${etiqueta(v)}</td>
        <td class="num">${fmt(total[v] || 0)}</td><td>${esc(quando(v))}</td>
        <td><input type="checkbox" data-vendedor-ativo="${esc(v)}" ${desligado(v) ? '' : 'checked'} ${pode ? '' : 'disabled'}
            aria-label="${esc(shortName(v))} está na loja"></td></tr>`).join('')}</tbody>`;
    document.getElementById('gerenciarNota').textContent = pode
        ? 'Desligar tira a pessoa da avaliação, do placar e dos gráficos do time. As conversas continuam nos números da loja e os leads dela seguem na fila para outro vendedor assumir. Dá para religar a qualquer momento.'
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
        await exigirGravacaoDisponivel();
        if (modoServidor) {
            const r = await postJSON('/api/vendedores', { vendedor, ativo });
            if (!r.inativos || typeof r.inativos !== 'object' || Array.isArray(r.inativos)
                || !Array.isArray(r.logins_ligados)) throw erroGravacaoIncerta();
            vendedoresInativos = r.inativos;
            assinaturaRegistros = '';   // a próxima consulta ao servidor não estranha a lista nova
            // Spec 019: o gerente tira o acesso e divide os clientes pela tela (antes: um comando no computador do servidor)
            if (r.logins_ligados.length || !ativo) {
                aviso.innerHTML = (r.logins_ligados.length
                    ? `${esc(shortName(vendedor))} ainda entra no painel com o login ${esc(r.logins_ligados.join(', '))}. `
                        + r.logins_ligados.map(n => `<button type="button" class="btn-link" data-ger-desligar-login="${esc(n)}" data-ativo="nao">Desligar o login ${esc(n)}</button>`).join(' ')
                    : '')
                    + (!ativo ? ` <button type="button" class="btn-link" data-ger-redistribuir="${esc(vendedor)}">Dividir os clientes de ${esc(shortName(vendedor))}</button>` : '');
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
        mostrarAviso(`Não foi possível ${ativo ? 'religar' : 'desligar'} ${shortName(vendedor)}: ${String(err.message).replace(/\.$/, '')}.`, { tipo: 'erro' });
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

// ── Metas (vendas): seguem o filtro do topo; as vendas vêm do RevendaMais (decisão de 2026-10-20) ──
// Terceira aba do cartão "Desempenho do time" (pedido do dono em 2026-10-21); true enquanto ela estiver aberta
let MOSTRAR_METAS = false;
let editandoMetas = false;
let mesDasMetas = '';   // mês que o quadro mostra (e que "Salvar metas" grava)
const podeEditarMetas = () => !modoServidor || gerenteNoPainel();   // vendedor comum só vê

function mesAtual() {
    return hojeISO().slice(0, 7);
}

function renderMetas() {
    const hoje = hojeISO();
    const jan = janelaDaMeta(G.de, G.ate, hoje);
    const mes = mesDasMetas = jan.mes;
    const m = metas[mes] || {};
    const metaV = m.vendedores || {};
    const doRM = vendasRMPorVendedor(obterVendasReaisRM(), VENDEDORES, G.de, G.ate, shortName);
    const nomeMes = new Date(+mes.slice(0, 4), +mes.slice(5, 7) - 1, 1).toLocaleDateString('pt-BR', { month: 'long', year: 'numeric' });
    const linha = (nome, meta, vendas) => ({ nome, meta, vendas,
        ritmo: jan.comparaMeta ? jan.ritmo(vendas) : null, pct: jan.comparaMeta && meta ? vendas / meta : null });
    // Editando, todos aparecem: "Salvar metas" grava só as linhas da tabela
    const filtrado = G.vendedor && !editandoMetas;
    const nomes = [...new Set([...VENDEDORES, ...Object.keys(metaV), ...Object.keys(doRM.porVendedor)])]
        .filter(n => naEquipe(n) && (!filtrado || n === G.vendedor) && (editandoMetas || verLinhaDe(n)));
    const linhas = nomes.map(n => linha(n, metaV[n] ?? null, doRM.porVendedor[n] || 0));
    const extras = filtrado || !gerenteDoChecklist() ? [] : [
        ...Object.entries(doRM.semCadastro).map(([n, q]) => ({ ...linha(null, null, q), rotulo: `${shortName(n)} (só no RevendaMais)` })),
        ...(doRM.semVendedor ? [{ ...linha(null, null, doRM.semVendedor), rotulo: 'Sem vendedor no RevendaMais' }] : []),
    ];
    const loja = linha('Loja', m.loja ?? null, doRM.total);

    const periodo = G.de || G.ate ? `de ${formatDia(G.de || D.conversas.map(c => c._dia).filter(Boolean).sort()[0])} a ${formatDia(G.ate || hoje)}` : 'em toda a base';
    document.getElementById('metasTitulo').textContent = jan.comparaMeta ? `Metas do mês — ${nomeMes}` : `Vendas por vendedor — ${rotuloPeriodoG()}`;
    const temMeta = m.loja || Object.keys(metaV).length;
    document.getElementById('metasInfo').textContent = (escopoCarteira
        ? 'As vendas do RevendaMais não aparecem para login de carteira.'
        : jan.comparaMeta
            ? `Vendas do RevendaMais ${periodo}, ${ROTULO_DATA_DA_VENDA}.` + (mes === mesAtual() ? ` Dia ${jan.dia} de ${jan.diasMes}.` : '')
            : `Vendas do RevendaMais ${periodo}, ${ROTULO_DATA_DA_VENDA}. Para ver ritmo e % da meta, escolha "Este mês".`)
        + (temMeta ? '' : ` Sem meta para ${nomeMes}.`)
        + (filtrado ? ` Só ${shortName(G.vendedor)}; a linha Loja soma todos.` : '')
        + (extras.some(l => l.rotulo.endsWith('(só no RevendaMais)')) ? ' "Só no RevendaMais": nome sem vendedor no painel.' : '')
        + (podeEditarMetas() ? '' : ' Só o gerente altera as metas.');
    document.getElementById('metasAcoes').innerHTML = !podeEditarMetas() ? ''
        : editandoMetas ? '<button type="button" class="btn-export" data-metas="salvar">Salvar metas</button> <button type="button" class="btn-secondary" data-metas="cancelar">Cancelar</button>'
        : '<button type="button" class="btn-secondary" data-metas="editar">' + ic('pen') + ' Definir metas</button>';
    const campoMeta = (nome, valor) => editandoMetas && nome
        ? `<input type="number" min="0" max="10000" step="1" class="meta-input" data-nome="${esc(nome)}" value="${valor ?? ''}" aria-label="Meta de ${esc(shortName(nome))}">`
        : (valor == null ? '—' : fmt(valor));
    const tr = (l, rotulo) => `<tr><td>${esc(rotulo)}</td><td class="num">${campoMeta(l.nome, l.meta)}</td>
        <td class="num">${fmt(l.vendas)}</td>
        <td class="num">${l.ritmo == null ? '—' : fmt(l.ritmo)}</td>
        <td class="num">${l.pct == null ? '—' : pctN(l.pct)}</td></tr>`;
    document.getElementById('tblMetas').innerHTML = `<thead><tr><th>Vendedor</th><th class="num" title="Meta de ${esc(nomeMes)}">Meta</th>
        <th class="num" title="Vendas lançadas no RevendaMais no período do filtro do topo, pela data da venda">Vendas (RevendaMais)</th>
        <th class="num" title="Projeção para o fim do mês no ritmo atual">Ritmo</th>
        <th class="num">% da meta</th></tr></thead><tbody>${linhas.map(l => tr(l, shortName(l.nome))).join('')}${extras.map(l => tr(l, l.rotulo)).join('')}</tbody>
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
    const corpo = { mes: mesDasMetas || mesAtual(), loja, vendedores };
    b.disabled = true;
    try {
        await exigirGravacaoDisponivel();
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
        dirtyTabs.add('overview');
        renderMetas();
        mostrarAviso(`Metas de ${new Date(+corpo.mes.slice(0, 4), +corpo.mes.slice(5, 7) - 1, 1).toLocaleDateString('pt-BR', { month: 'long', year: 'numeric' })} salvas.`);
    } catch (err) {
        // No próprio cartão, ao lado dos botões (era um alert do navegador, e salvar não mostrava confirmação)
        const acoes = document.getElementById('metasAcoes');
        let erro = acoes.querySelector('.form-erro');
        if (!erro) {
            erro = document.createElement('p');
            erro.className = 'form-erro';
            erro.setAttribute('role', 'alert');
            acoes.appendChild(erro);
        }
        erro.textContent = `Não foi possível salvar as metas: ${String(err.message).replace(/\.$/, '')}.`;
        erro.hidden = false;
        b.disabled = false;
    }
}

function abrirDrawerDesafogarVendedor(vendedorAlvo, vendedoresLista) {
    const leadsDesafogar = quentesAguardando().filter(c => c.vendedor_principal === vendedorAlvo);
    const outrosVendedores = (vendedoresLista || VENDEDORES).filter(v => v !== vendedorAlvo && !desligado(v));
    window.abrirDrawerCampanha({
        tag: 'Gestão de Carteira • Desafogar',
        titulo: `Desafogar: ${shortName(vendedorAlvo)}`,
        sub: `<strong>${leadsDesafogar.length}</strong> lead(s) quentes parados aguardando resposta. Transfira para reequilibrar o atendimento.`,
        html: `
            <div class="drawer-lead-list">
                ${leadsDesafogar.map(c => `
                    <div class="drawer-lead-card" data-desafogar-card="${esc(c.id)}">
                        <div class="drawer-lead-head">
                            <strong class="opp-kanban-card-name">${esc(c.nome)}</strong>
                            <span class="badge badge-prio-${c.prioridade}">${PRIORITY_LABELS[c.prioridade]}</span>
                        </div>
                        <div class="drawer-lead-sub">
                            ${esc(c.modelo || 'Moto não identificada')} • parada há ${c._diasParado ?? 0}d • ${esc(c.telefone)}
                        </div>
                        <div class="drawer-lead-actions">
                            <select class="desafogar-select drawer-transfer-select" data-lead-id="${esc(c.id)}">
                                <option value="">Transferir para...</option>
                                ${outrosVendedores.map(v => `<option value="${esc(v)}">${esc(shortName(v))}</option>`).join('')}
                            </select>
                            <button type="button" class="btn-action desafogar-btn drawer-action-btn" data-lead-id="${esc(c.id)}">Transferir</button>
                        </div>
                    </div>
                `).join('')}
            </div>
        `,
        onMount: el => {
            el.querySelectorAll('.desafogar-btn').forEach(b => {
                b.addEventListener('click', async () => {
                    const cid = b.dataset.leadId;
                    const sel = el.querySelector(`.desafogar-select[data-lead-id="${cid}"]`);
                    const novoVendedor = sel ? sel.value : '';
                    if (!novoVendedor) return mostrarAviso('Selecione o vendedor de destino.');
                    b.disabled = true;
                    b.textContent = 'Transferindo...';
                    try {
                        const res = await postJSON('/api/ajustes', { id: cid, vendedor: novoVendedor, campos: { responsavel: novoVendedor } });
                        if (res && res.erro) {
                            mostrarAviso('Não foi possível transferir: ' + res.erro);
                            b.disabled = false;
                            b.textContent = 'Transferir';
                            return;
                        }
                        if (!ajustesLeads[cid]) ajustesLeads[cid] = { campos: {} };
                        ajustesLeads[cid].campos.responsavel = novoVendedor;
                        const leadObj = D.conversas.find(x => x.id === cid);
                        if (leadObj) leadObj.vendedor_principal = novoVendedor;
                        const card = el.querySelector(`[data-desafogar-card="${cid}"]`);
                        if (card) {
                            card.classList.add('row-done');
                            card.innerHTML = `<span class="drawer-transfer-ok">${ic('check-circle')} Transferido para ${esc(shortName(novoVendedor))}!</span>`;
                        }
                        aoMudarRegistros();
                    } catch (err) {
                        mostrarAviso('Erro ao transferir: ' + err.message);
                        b.disabled = false;
                        b.textContent = 'Transferir';
                    }
                });
            });
        }
    });
}

function renderSellersCommandDeck(resumo, R, vendedores) {
    // Card 1: o checklist do time (spec 018: a nota da IA saiu da tela). Mostra os passos que o time mais deixa de
    // fazer no período; o de cada pessoa fica na Avaliação do atendimento, sem ranking
    const elQual = document.getElementById('bentoSellersQualidade');
    if (elQual) {
        const a = resumo.atendimento;
        const nomeItem = Object.fromEntries(ROTEIRO);
        const pct = x => Math.round(x * 100);
        elQual.innerHTML = `
            <div class="cmd-card-head">
                <div>
                    <span class="cmd-card-kicker">${ic('clipboard')} Atendimento (checklist)</span>
                    <div class="cmd-hero-row">
                        <span class="cmd-hero-val">${a.taxa == null ? '—' : a.taxa + '%'}</span>
                        <span class="cmd-hero-unit">dos passos feitos</span>
                    </div>
                </div>
                <span class="badge badge-neutral">${fmt(a.feitos)} de ${fmt(a.aplicaveis)} passos</span>
            </div>
            <div class="task-prog-list">
                ${a.faltam.length ? a.faltam.map(x => `<div class="sla-faixa-row"
                     data-tip-title="${esc(nomeItem[x.item] || x.item)}"
                     data-tip-hero="${pct(x.taxa)}% das conversas em que se aplicava"
                     data-tip-rows="Feito em ${fmt(x.sim)} de ${fmt(x.aplicaveis)} conversas"
                     data-tip-foot="Um dos passos que o time mais deixa de fazer no período">
                    <span class="sla-faixa-label"><span class="status-dot-sm fill-tone-info"></span>${esc(nomeItem[x.item] || x.item)}</span>
                    <div class="sellers-pilar-bar-wrap">
                        <div class="bento-gargalo-track"><div class="bento-gargalo-fill fill-tone-info" style="width:${pct(x.taxa)}%"></div></div>` + // estilo inline dinâmico: largura calculada em tempo real
                        `<strong class="sla-faixa-val">${pct(x.taxa)}%</strong>
                    </div>
                </div>`).join('') : `<div class="cmd-sub-note">${ic('clipboard')} Os passos aparecem quando a IA marcar o checklist das conversas do período.</div>`}
            </div>
            <div class="cmd-card-foot">
                <span>${fmt(a.conversas)} ${a.conversas === 1 ? 'conversa' : 'conversas'} com checklist</span>
                <button type="button" class="btn-link cmd-foot-cta" data-sellers-avaliacao="1">Avaliação de cada um →</button>
            </div>
        `;
    }

    // Card 2: Velocidade Comercial (1ª resposta)
    const elVel = document.getElementById('bentoSellersVelocidade');
    if (elVel) {
        const v = resumo.velocidade;
        const rowsAtivas = R.filter(c => naEquipe(c.primeiro_responsavel) && !desligado(c.primeiro_responsavel));
        // Minutos úteis, sobre as 1ªs respostas (spec 019 A): a mesma conta do selo, do velocímetro e do placar
        const faixas = respostaRapidaUtil(rowsAtivas);
        const tot = faixas.respondidas || 1;
        const nFast = faixas.rapidas, nMid = faixas.ate1h, nSlow = faixas.depois1h;
        const pFast = Math.round((nFast / tot) * 100);
        const pMid = Math.round((nMid / tot) * 100);
        const pSlow = faixas.respondidas ? Math.max(0, 100 - pFast - pMid) : 0;

        elVel.innerHTML = `
            <div class="cmd-card-head">
                <div>
                    <span class="cmd-card-kicker">${ic('zap')} 1ª Resposta (horário útil)</span>
                    <div class="cmd-hero-row">
                        <span class="cmd-hero-val">${v.t1rUtil == null ? '—' : formatMinutes(v.t1rUtil)}</span>
                        <span class="cmd-hero-unit">mediana útil</span>
                    </div>
                </div>
                <span class="badge badge-neutral">${faixas.respondidas ? `${pFast}% até 15 min úteis` : 'Sem 1ª resposta no período'}</span>
            </div>
            <div class="sla-bar-section"
                 data-tip-title="Distribuição da 1ª Resposta"
                 data-tip-hero="${pFast}% até 15 min úteis"
                 data-tip-rows="Até 15 min úteis: ${fmt(nFast)} (${pFast}%) | 15 a 60 min úteis: ${fmt(nMid)} (${pMid}%) | Mais de 1 h útil: ${fmt(nSlow)} (${pSlow}%) | Mediana corrida: ${v.t1rCorrido == null ? '—' : formatMinutes(v.t1rCorrido)}"
                 data-tip-foot="Base: ${fmt(faixas.respondidas)} 1ª(s) resposta(s) do time no período, contando só o horário da loja">
                <div class="sla-bar-meta">
                    <span>Até 15 min (${pFast}%)</span>
                    <span>15–60 min (${pMid}%)</span>
                    <span>Mais de 1 h (${pSlow}%)</span>
                </div>
                <div class="sla-stacked-bar">
                    <div class="sla-seg-fast" style="width:${pFast}%"></div>` + // estilo inline dinâmico: largura calculada em tempo real
                    `<div class="sla-seg-mid" style="width:${pMid}%"></div>` + // estilo inline dinâmico: largura calculada em tempo real
                    `<div class="sla-seg-slow" style="width:${pSlow}%"></div>` + // estilo inline dinâmico: largura calculada em tempo real
                `</div>
            </div>
            <div class="sla-faixas-grid cmd-tick-section">
                <div class="bento-desfecho-item"
                     data-tip-title="Tempo Corrido (Mediana)"
                     data-tip-hero="${v.t1rCorrido == null ? '—' : formatMinutes(v.t1rCorrido)}"
                     data-tip-rows="Inclui noites e domingos | Horário útil: ${v.t1rUtil == null ? '—' : formatMinutes(v.t1rUtil)}">
                    <div class="bento-desfecho-head">Mediana corrida</div>
                    <div class="bento-desfecho-val">${v.t1rCorrido == null ? '—' : formatMinutes(v.t1rCorrido)}</div>
                </div>
                <div class="bento-desfecho-item"
                     data-tip-title="Esperaram mais de 1 hora útil"
                     data-tip-hero="${fmt(nSlow)} cliente(s)"
                     data-tip-rows="1ª resposta depois de 1 hora dentro do horário da loja">
                    <div class="bento-desfecho-head">Mais de 1 h útil</div>
                    <div class="bento-desfecho-val">${fmt(nSlow)}</div>
                </div>
            </div>
            <div class="cmd-card-foot">
                <span>${fmt(faixas.respondidas)} 1ª(s) resposta(s) no período</span>
                ${nSlow ? `<button type="button" class="btn-link cmd-foot-cta" data-sellers-lentos="1">Ver quem esperou →</button>` : '<span></span>'}
            </div>
        `;
    }

    // Card 3: Eficiência de Funil & Seguimento
    const elConv = document.getElementById('bentoSellersConversao');
    if (elConv) {
        const cv = resumo.conversao;
        elConv.innerHTML = `
            <div class="cmd-card-head">
                <div>
                    <span class="cmd-card-kicker">${ic('target')} Evolução p/ Proposta</span>
                    <div class="cmd-hero-row">
                        <span class="cmd-hero-val">${cv.pctProposta}%</span>
                        <span class="cmd-hero-unit">chegaram a proposta</span>
                    </div>
                </div>
                <span class="badge badge-success">${fmt(cv.vendas)} venda(s) conf.</span>
            </div>
            <div class="task-prog-list">
                <div class="task-prog-item" data-sellers-filter-prop="1"
                     data-tip-title="Chegaram a Proposta / Negociação"
                     data-tip-hero="${cv.pctProposta}% da carteira ativa"
                     data-tip-rows="Leads que receberam condição comercial, simulação aprovada ou avançaram ao fechamento"
                     data-tip-foot="Clique para listar as conversas que chegaram a proposta">
                    <span class="task-prog-label"><span class="status-dot-sm fill-tone-success"></span>Com proposta enviada</span>
                    <span class="task-prog-val text-tone-success">${cv.pctProposta}%</span>
                </div>
                <div class="task-prog-item" data-sellers-filter-aband="1"
                     data-tip-title="Vendedor Não Deu Seguimento (IA)"
                     data-tip-hero="${cv.pctNaoSeguiu}% de abandono"
                     data-tip-rows="Conversas em que o cliente demonstrou interesse mas o vendedor parou de acompanhar"
                     data-tip-foot="Clique para auditar as conversas sem seguimento">
                    <span class="task-prog-label"><span class="status-dot-sm fill-tone-danger"></span>Não deu seguimento</span>
                    <span class="task-prog-val text-tone-danger">${cv.pctNaoSeguiu}%</span>
                </div>
            </div>
            <div class="cmd-card-foot">
                <span>Carteira: ${fmt(cv.leads)} leads</span>
                <button type="button" class="btn-link cmd-foot-cta" id="cmdBtnSellersMetas">${ic('target')} Metas do mês →</button>
            </div>
        `;
    }

    // Card 4: Carga & Fila Quente por Vendedor
    const elCarga = document.getElementById('bentoSellersCarga');
    if (elCarga) {
        const cg = resumo.carga;
        // Ordem alfabética (operacao.js), só as linhas que a pessoa pode ver; até 4 nomes e "mais N"
        const visiveis = cg.vendedoresComQuentes.filter(x => verLinhaDe(x.vendedor));
        const top3 = visiveis.slice(0, 4);
        const maxQ = Math.max(1, ...top3.map(x => x.quentes));
        elCarga.innerHTML = `
            <div class="cmd-card-head">
                <div>
                    <span class="cmd-card-kicker">${ic('flame')} Quentes esperando agora</span>
                    <div class="cmd-hero-row">
                        <span class="cmd-hero-val">${fmt(cg.quentesTotal)}</span>
                        <span class="cmd-hero-unit">clientes aguardando</span>
                    </div>
                </div>
                <span class="badge ${cg.quentesTotal > 0 ? 'badge-warning' : 'badge-success'}">${cg.vendedoresComQuentes.length} vendedor(es)</span>
            </div>
            <div class="task-prog-list">
                ${top3.length ? top3.map(item => {
                    const wPct = Math.max(12, Math.round((item.quentes / maxQ) * 100));
                    return `<div class="sla-faixa-row" data-sellers-desafogar="${esc(item.vendedor)}"
                        data-tip-title="Fila quente de ${esc(shortName(item.vendedor))}"
                        data-tip-hero="${fmt(item.quentes)} lead(s) quente(s) esperando"
                        data-tip-rows="Carteira no filtro: ${fmt(item.leads)} leads | Prioridade alta aguardando resposta"
                        data-tip-foot="${gerenteNoPainel() ? 'Clique para desafogar / transferir leads deste vendedor' : 'Clique para ver os leads quentes deste vendedor'}">
                        <span class="sla-faixa-label"><span class="status-dot-sm fill-tone-warning"></span>${esc(shortName(item.vendedor))}</span>
                        <div class="sellers-pilar-bar-wrap">
                            <div class="bento-gargalo-track"><div class="bento-gargalo-fill fill-tone-warning" style="width:${wPct}%"></div></div>` + // estilo inline dinâmico: largura calculada em tempo real
                            `<strong class="sla-faixa-val text-tone-warning">${fmt(item.quentes)}</strong>
                        </div>
                    </div>`;
                }).join('') : cg.quentesTotal
                    // Quem não vê as linhas de cada um (login sem vendedor) vê só o total do time
                    ? `<div class="cmd-sub-note">${ic('flame')} ${fmt(cg.quentesTotal)} cliente(s) quente(s) esperando no time. Abra a fila para atender.</div>`
                    : '<div class="cmd-sub-note">' + ic('sparkles') + ' Nenhum lead quente parado aguardando resposta dos vendedores ativos.</div>'}
            </div>
            <div class="cmd-card-foot">
                <span>${visiveis.length > top3.length ? `e mais ${fmt(visiveis.length - top3.length)} vendedor(es)` : cg.quentesTotal ? 'Clique num nome para ver os clientes' : 'Fila em dia'}</span>
                <button type="button" class="btn-link cmd-foot-cta" id="cmdBtnSellersVerFila">Abrir Fila do Dia →</button>
            </div>
        `;
    }

    // Bind de ações do Command Deck de Atendimento
    const deck = document.getElementById('sellersCommandDeck');
    if (deck && !deck._bound) {
        deck._bound = true;
        deck.addEventListener('click', e => {
            const btnDrill = e.target.closest('[data-sellers-drill]');
            if (btnDrill) {
                const v = btnDrill.dataset.sellersDrill;
                return drillTo(`atendimentos de ${shortName(v)}`, c => c.vendedor_principal === v);
            }
            if (e.target.closest('[data-sellers-lentos]')) {
                return drillTo('esperaram mais de 1 hora útil pela 1ª resposta', c => naEquipe(c.primeiro_responsavel) && c.tempo_1a_resposta_util != null && c.tempo_1a_resposta_util > 60);
            }
            const btnProp = e.target.closest('[data-sellers-filter-prop]');
            if (btnProp) {
                return drillTo('conversas que chegaram a proposta', c => naEquipe(c.vendedor_principal) && c._proposta);
            }
            const btnAband = e.target.closest('[data-sellers-filter-aband]');
            if (btnAband) {
                return drillTo('conversas em que o vendedor não deu seguimento', c => naEquipe(c.vendedor_principal) && c.gargalo_cod === 'VEND_NAO_SEGUIU');
            }
            const btnDesafogar = e.target.closest('[data-sellers-desafogar]');
            if (btnDesafogar) {
                const v = btnDesafogar.dataset.sellersDesafogar;
                if (gerenteNoPainel()) return abrirDrawerDesafogarVendedor(v, VENDEDORES);
                return drillTo(`leads quentes aguardando ${shortName(v)}`, c => c.vendedor_principal === v && c.prioridade === 'alta' && c.ultimo_autor === 'lead');
            }
            if (e.target.closest('#cmdBtnSellersMetas')) {
                mostrarVistaTime('metas', { rolar: true });
            }
            if (e.target.closest('[data-sellers-avaliacao]')) {
                mostrarVistaTime('avaliacao', { rolar: true });
            }
            if (e.target.closest('#cmdBtnSellersVerFila')) {
                showTab('opportunities');
            }
        });
    }
}

// Frase acima das abas do cartão do time: quantas conversas o time atendeu no período, pela data da mensagem, separando
// cliente novo de quem já tinha conversado antes, e até quando vai o WhatsApp (a exportação do ChatGuru é feita à mão)
function renderAtividadeTime(ativ) {
    const el = document.getElementById('atividadeTime');
    if (!el) return;
    if (!ativ.temDados) {
        el.textContent = 'O que cada vendedor fez no período (pela data da mensagem) aparece depois da próxima atualização dos dados.';
        return;
    }
    const t = ativ.time;
    const hoje = hojeISO();
    const quando = !G.de && !G.ate ? 'em toda a base'
        : G.de && G.de === G.ate ? (G.de === hoje ? 'hoje' : `em ${formatDia(G.de)}`)
        : `de ${G.de ? formatDia(G.de) : 'início da base'} a ${G.ate ? formatDia(G.ate) : 'hoje'}`;
    const plural = (n, um, varios) => `${fmt(n)} ${n === 1 ? um : varios}`;
    const detalhes = [
        G.de && t.conversas ? `${plural(t.novas, 'de cliente novo', 'de clientes novos')} e ${fmt(t.antigas)} de quem já tinha conversado antes` : '',
        t.soModelo ? `${fmt(t.soModelo)} só com mensagem de modelo` : '',
    ].filter(Boolean);
    const partes = detalhes.length ? ` (${detalhes.join('; ')})` : '';
    let aviso = '';
    const cg = D.meta.chatguru_ate || '';
    if (G.de && cg && D.meta.chatguru_csv !== false && (G.ate || hoje) >= cg.slice(0, 10)) {
        aviso = (G.ate || hoje) > cg.slice(0, 10)
            ? ` O WhatsApp entra até a última exportação do ChatGuru (${formatDia(cg)} ${cg.slice(11, 16)}): exporte de novo para ver o resto.`
            : ` WhatsApp exportado do ChatGuru até ${cg.slice(11, 16)} desse dia.`;
    }
    el.innerHTML = `<strong>${plural(t.conversas, 'conversa', 'conversas')} com mensagem do time</strong> ${quando}${partes}, `
        + `com ${plural(t.mensagens, 'mensagem enviada', 'mensagens enviadas')}. Conta pela data da mensagem, como o relatório do ChatGuru.${esc(aviso)}`
        + ` <button type="button" class="btn-link" id="atividadeVerPlacar">Ver por vendedor →</button>`;
    document.getElementById('atividadeVerPlacar').onclick = () => mostrarVistaTime('placar');
}

// O checklist em colunas do placar: taxa (para ordenar) e quantos passos se aplicavam
function passosDe(ck) {
    return { checklist: ck, passos: ck.aplicaveis ? ck.feitos / ck.aplicaveis : null, passosAplicaveis: ck.aplicaveis };
}

function renderSellers(R) {
    if (typeof renderDesafio === 'function') renderDesafio();   // vista Desafio (gamificacao.js)
    if (typeof renderGestao === 'function') renderGestao();     // vista Gestão do gerente (gerente.js)
    if (MOSTRAR_METAS && !editandoMetas) renderMetas();
    if (typeof renderAvaliacao === 'function') renderAvaliacao();   // Avaliação do atendimento (gamificacao.js)
    renderGerenciarVendedores();
    // Checklist por pessoa (spec 018, R5): o roteiro_por_vendedor de cada conversa; data.js antigo, o da conversa toda
    const porVendedor = !!D.avaliacao;
    // Quem saiu da loja fica de fora (a menos que a pessoa peça para ver): placar, boas práticas, roteiro e gráficos
    const vendedores = [...new Set(R.flatMap(c => [c.vendedor_principal, c.primeiro_responsavel]).filter(naEquipe))].sort();
    // "Quentes esperando" é a pendência de hoje: conta como a fila, sem o período
    const quentes = quentesAguardando();
    // O que cada um fez no período pela data da MENSAGEM, com o cliente antigo junto (atividadeNoPeriodo, operacao.js):
    // é o número justo para olhar um dia. O vendedor do filtro do topo vale pelo autor; numa carteira, só o próprio
    const ativ = atividadeNoPeriodo(baseRows('', '', { semVendedor: true }), G.de, G.ate, {
        conta: v => naEquipe(v) && (!G.vendedor || v === G.vendedor) && (!escopoCarteira || !vendedorAtual || v === vendedorAtual),
    });
    renderAtividadeTime(ativ);
    const doDia = (a, campo) => (ativ.temDados ? (a ? a[campo] : 0) : null);
    // No placar entra também quem só atendeu cliente antigo no período (sem lead novo)
    const noPlacar = [...new Set([...vendedores, ...ativ.porVendedor.keys()])].sort();
    // Vendas do período pela data da venda (spec 019 A), não pelo dia do 1º contato do lead
    const vendasDoPeriodo = vendasPelaData(baseRows('', '', { semVendedor: true }), G.de, G.ate, dataDaVenda);
    const linhas = noPlacar.map(v => ({
        vendedor: v,
        desligado: desligado(v),
        ...statsVendedor(R.filter(c => c.vendedor_principal === v), R.filter(c => c.primeiro_responsavel === v)),
        // O checklist do colega fica em branco para quem não é gerente: a coluna não vira ranking
        ...passosDe(checklistConversas(verChecklistDe(v) ? R : [], v, { porVendedor })),
        quentes: quentes.filter(c => c.vendedor_principal === v).length,
        vendas: vendasDoPeriodo.filter(c => c.vendedor_principal === v).length,
        atendidas: doDia(ativ.porVendedor.get(v), 'conversas'),
        soModelo: doDia(ativ.porVendedor.get(v), 'soModelo'),
        mensagens: doDia(ativ.porVendedor.get(v), 'mensagens'),
    }));
    const time = {
        ...statsVendedor(R.filter(c => naEquipe(c.vendedor_principal))),
        ...passosDe(checklistConversas(R.filter(c => naEquipe(c.vendedor_principal)))),
        quentes: quentes.filter(c => naEquipe(c.vendedor_principal)).length,
        vendas: vendasDoPeriodo.filter(c => naEquipe(c.vendedor_principal) && (!G.vendedor || c.vendedor_principal === G.vendedor)).length,
        atendidas: doDia(ativ.time, 'conversas'),
        soModelo: doDia(ativ.time, 'soModelo'),
        mensagens: doDia(ativ.time, 'mensagens'),
    };

    // Numa carteira, o cartão do checklist mostra os passos da própria pessoa (cada um pelos seus atos)
    const checklistDoCartao = escopoCarteira && vendedorAtual && porVendedor ? checklistConversas(R, vendedorAtual) : time.checklist;
    const resumoExec = resumoAtendimentoTime(linhas, time, checklistDoCartao);
    renderSellersCommandDeck(resumoExec, R, vendedores);

    renderDataTable('tblVendedores', [
        { key: 'vendedor', label: 'Vendedor', html: r => `<strong>${esc(shortName(r.vendedor))}</strong>` + (desligado(r.vendedor) ? ' <span class="tag-mini tag-parada">desligado</span>' : '') },
        { key: 'atendidas', label: 'Conversas', num: true, html: r => fmt(r.atendidas) + (r.soModelo ? `<div class="cell-sub">${fmt(r.soModelo)} só modelo</div>` : ''),
          title: 'Conversas em que o vendedor mandou mensagem no período, pela data da mensagem: entra o cliente que já tinha conversado antes. "Só modelo": conversas em que ele só mandou mensagem de modelo (retomada). No Time, cada conversa conta uma vez.' },
        { key: 'mensagens', label: 'Mensagens', num: true, fmt: fmt, title: 'Mensagens que o vendedor mandou no período, contadas como no relatório do ChatGuru (Mensagens enviadas por usuário): inclui mensagem de modelo, sem as que falharam.' },
        { key: 'leads', label: 'Leads novos', num: true, fmt: fmt, title: 'Leads com 1º contato no período, na carteira do vendedor (responsável definido pelo gerente ou último atendimento humano entregue). As colunas à direita falam desses leads.' },
        { key: 't1r', label: '1ª resp. (corrido)', num: true, fmt: v => v == null ? '—' : formatMinutes(v), title: 'Tempo corrido entre a 1ª mensagem do cliente e a 1ª resposta humana do vendedor (mensagens automáticas e com erro não contam)' },
        { key: 'rapido', label: 'Até 15 min úteis', num: true, html: r => pctComBarra(r.rapido, r.respondidas, 'success'), title: '% das 1ªs respostas desse vendedor dadas em até 15 minutos de horário útil (entre parênteses, quantas 1ªs respostas). Cliente sem resposta não entra nesta conta.' },
        { key: 't1rUtil', label: '1ª resp. (útil)', num: true, fmt: v => v == null ? '—' : formatMinutes(v), title: 'Mediana contando só o tempo dentro do horário comercial: lead das 22h respondido às 8h05 conta 5 min. É a comparação justa entre vendedores.' },
        { key: 'naoSeguiu', label: 'Sem seguimento', num: true, html: r => pctComBarra(r.naoSeguiu, r.leads, 'neutral'), title: '% dos leads em que a IA apontou que o vendedor abandonou a conversa' },
        { key: 'proposta', label: 'Chegou a proposta', num: true, html: r => pctComBarra(r.proposta, r.leads, 'primary'), title: '% dos leads que receberam valor/condição ou foram além (entre parênteses, quantos leads)' },
        { key: 'vendas', label: 'Vendas', num: true, fmt: fmt, title: 'Vendas confirmadas no período, pela data da venda (a conversa pode ter começado antes)' },
        { key: 'passos', label: 'Atendimento', num: true, html: r => pctComBarra(r.passos, r.passosAplicaveis, 'info'), title: 'Passos do checklist que o vendedor fez ÷ os que se aplicavam nas conversas que ele atendeu (entre parênteses, quantos passos). Cada passo conta para quem fez; o que faltou só pesa para quem atendeu de verdade.' + (gerenteDoChecklist() ? '' : ' Você vê o seu e o do time; o de cada colega, só o gerente.') },
        { key: 'quentes', label: 'Quentes', num: true, html: r => {
            const num = fmt(r.quentes);
            const desafogar = (r.quentes > 0 && gerenteNoPainel())
                ? ` <button type="button" class="btn-link" data-desafogar="${esc(r.vendedor)}" title="Reatribuir leads quentes parados para outro vendedor">${ic('zap')} Desafogar</button>`
                : '';
            return `${num}${desafogar}`;
        }, title: 'Prioridade alta com o cliente aguardando resposta há até 30 dias, fora os já retomados (independe do período escolhido)' },
    ], linhas.filter(r => verLinhaDe(r.vendedor)), {
        sort: 'vendedor', dir: 'asc',
        onRow: r => drillTo(`atendimentos de ${shortName(r.vendedor)}`, c => c.vendedor_principal === r.vendedor),
        footer: { vendedor: mostrarInativos ? 'Time (com desligados)' : 'Time', ...time },
    });

    const tblVend = document.getElementById('tblVendedores');
    if (tblVend && !tblVend._desafogarBound) {
        tblVend._desafogarBound = true;
        tblVend.addEventListener('click', e => {
            const btn = e.target.closest('[data-desafogar]');
            if (!btn) return;
            e.stopPropagation();
            abrirDrawerDesafogarVendedor(btn.dataset.desafogar, vendedores);
        });
    }

    renderPraticas(R, vendedores);
    renderRoteiro(R, vendedores);
    renderObjecoes(R);

    const noGraficoT1R = vendedores.filter(verLinhaDe);
    mkChart('chartT1RBuckets', {
        type: 'bar',
        data: {
            labels: noGraficoT1R.map(shortName),
            datasets: T1R_FAIXAS.map(f => ({
                label: f.label,
                data: noGraficoT1R.map(v => {
                    const rows = R.filter(c => c.primeiro_responsavel === v);
                    return Math.round(rows.filter(c => f.test(c.tempo_1a_resposta_util)).length / (rows.length || 1) * 1000) / 10;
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

    // Passos do checklist de cada um (spec 018): a nota da IA saiu da tela; ordem alfabética, uma cor só. Quem não é
    // gerente vê o próprio e o do time
    const noGrafico = vendedores.filter(verChecklistDe).map(v => [shortName(v), checklistConversas(R, v, { porVendedor })]);
    if (!gerenteDoChecklist()) noGrafico.push(['Time', time.checklist]);
    const passosPorVendedor = noGrafico.map(([, p]) => p);
    mkChart('chartQualidade', {
        type: 'bar',
        data: {
            labels: noGrafico.map(([nome]) => nome),
            datasets: [{
                label: 'Passos feitos (%)', backgroundColor: '#0a84ff', borderRadius: 3,
                data: passosPorVendedor.map(p => (p.aplicaveis ? Math.round(p.feitos / p.aplicaveis * 100) : null)),
            }],
        },
        options: {
            responsive: true, indexAxis: 'y', plugins: { legend: { display: false },
                tooltip: { callbacks: { label: ctx => { const p = passosPorVendedor[ctx.dataIndex]; return `${ctx.raw ?? '—'}% (${p.feitos} de ${p.aplicaveis} passos)`; } } } },
            scales: { x: { beginAtZero: true, max: 100, ticks: { callback: v => v + '%' } } },
        },
    });

    renderVendedoresAtencao(R);
}

// Pontos de atenção: onde a IA viu falta de condução ou de seguimento em leads que valiam a pena (a nota de
// proatividade só escolhe a conversa: não aparece na tela, spec 018)
const ATENCAO_POR_PAGINA = 9;
let atencaoPagina = 1;
function renderVendedoresAtencao(R) {
    const atencaoAll = R.filter(c => naEquipe(c.vendedor_principal) && c.msgs_vendedor > 0 && c.comentario_atendimento
            && (c.gargalo_cod === 'VEND_NAO_SEGUIU' || c.score_proatividade <= 3)
            && (c.prioridade === 'alta' || c.prioridade === 'media'))
        .sort((a, b) => (PRIORITY_WEIGHT[a.prioridade] - PRIORITY_WEIGHT[b.prioridade]) || (b.ultima_msg_iso || '').localeCompare(a.ultima_msg_iso || ''));
    const badgeAtencao = document.getElementById('attentionCountBadge');
    if (badgeAtencao) {
        badgeAtencao.textContent = `${fmt(atencaoAll.length)} caso${atencaoAll.length === 1 ? '' : 's'}`;
        badgeAtencao.className = `badge ${atencaoAll.length > 0 ? 'badge-warning' : 'badge-success'}`;
    }
    // Paginado como as respostas de Objeções, ao lado: a lista não estica o card
    const paginasAtencao = Math.max(1, Math.ceil(atencaoAll.length / ATENCAO_POR_PAGINA));
    atencaoPagina = Math.min(atencaoPagina, paginasAtencao);
    const atencao = atencaoAll.slice((atencaoPagina - 1) * ATENCAO_POR_PAGINA, atencaoPagina * ATENCAO_POR_PAGINA);
    renderPager('atencaoPager', atencaoPagina, paginasAtencao, p => { atencaoPagina = p; renderVendedoresAtencao(R); });
    const box = document.getElementById('attentionList');
    box.innerHTML = atencao.length ? atencao.map(c => {
        const motoTxt = [c.marca !== 'N/I' ? c.marca : '', c.modelo !== 'N/I' ? c.modelo : ''].join(' ').trim() || 'moto não identificada';
        return `
        <button type="button" class="attention-item" data-ficha="${esc(c.id)}"
            data-tip-title="${esc(c.nome)}"
            data-tip-hero="Atendido por ${esc(shortName(c.vendedor_principal))}"
            data-tip-badge="${esc(PRIORITY_LABELS[c.prioridade] || c.prioridade)}"
            data-tip-rows="Interesse: ${esc(motoTxt)} | Gargalo: ${esc(BOTTLENECK_LABELS[c.gargalo_cod] || c.gargalo_cod)}"
            data-tip-foot="Clique para abrir a ficha completa e ouvir/ler a conversa">
            <div class="attention-head">
                <strong>${esc(shortName(c.vendedor_principal))}</strong>
                <span class="badge badge-prio-${c.prioridade}">${PRIORITY_LABELS[c.prioridade]}</span>
                <span class="cell-sub">${esc(formatDate(c.ultima_msg_iso))}</span>
            </div>
            <div class="attention-lead">${esc(c.nome)} — ${esc(motoTxt)}</div>
            <div class="attention-text">${esc(c.comentario_atendimento)}</div>
        </button>`;
    }).join('') : vazioHTML('Nenhum ponto de atenção no filtro atual.');
}


// Percentual com o tamanho da amostra: "72% (18)" — evita tirar conclusão de 3 conversas
function pctComN(v, n) {
    return v == null ? '—' : `${pctN(v)} <small class="amostra">(${fmt(n)})</small>`;
}

function pctComBarra(v, n, tone = 'primary') {
    if (v == null) return '—';
    const w = Math.max(0, Math.min(100, Math.round(v * 100)));
    return `<div class="cell-bar-wrap"><span>${pctN(v)} <small class="amostra">(${fmt(n)})</small></span>`
        + `<span class="cell-micro-bar"><i class="fill-tone-${tone}" style="width:${w}%"></i></span></div>`; // estilo inline dinâmico: largura calculada em tempo real
}

// Checklist do atendimento por vendedor (spec 018, R5): cada passo conta para quem fez (roteiro_por_vendedor); o que
// faltou só pesa para quem atendeu de verdade. O time soma o checklist da conversa inteira. Sem cor por pessoa
function renderRoteiro(R, vendedores) {
    const porVendedor = !!D.avaliacao;
    const stats = ck => {
        const out = { n: ck.conversas, passos: ck.aplicaveis ? ck.feitos / ck.aplicaveis : null, passos_n: ck.aplicaveis };
        ROTEIRO.forEach(([k]) => {
            const [sim, aplic] = ck.itens[k];
            out[k] = aplic ? sim / aplic : null;
            out[k + '_n'] = aplic;
        });
        return out;
    };
    const time = stats(checklistConversas(R.filter(c => naEquipe(c.vendedor_principal))));
    // Uma linha por pessoa só para o gerente; o vendedor vê a própria e a do time
    const linhas = vendedores.filter(verChecklistDe).map(v => ({ vendedor: v, ...stats(checklistConversas(R, v, { porVendedor })) })).filter(l => l.n);
    document.getElementById('roteiroInfo').textContent = time.n
        ? `${fmt(time.n)} de ${fmt(R.length)} conversas com checklist no filtro. Cada passo conta para quem fez; o que faltou só pesa para quem atendeu de verdade. Clique no vendedor para listar.`
        : 'Aparece quando a IA marcar o checklist das conversas (versão nova).';
    const participou = (c, v) => (porVendedor ? !!(c.roteiro_por_vendedor || {})[v] : c.vendedor_principal === v && !!c.roteiro);
    renderDataTable('tblRoteiro', [
        { key: 'vendedor', label: 'Vendedor', fmt: shortName },
        { key: 'n', label: 'Conversas', num: true, fmt: fmt },
        { key: 'passos', label: 'Passos feitos', num: true, html: r => pctComBarra(r.passos, r.passos_n, 'primary'),
          title: 'Passos feitos ÷ passos que se aplicavam (entre parênteses, quantos passos)' },
        ...ROTEIRO.map(([k, label]) => ({ key: k, label, num: true, html: r => pctComBarra(r[k], r[k + '_n'], 'info') })),
    ], linhas, {
        sort: 'n',
        onRow: r => drillTo(`conversas de ${shortName(r.vendedor)} com checklist`, c => participou(c, r.vendedor)),
        footer: time.n ? { vendedor: 'Time', ...time } : null,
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
        return { k, objecao: OBJECAO_LABELS[k] || k, vezes: n, ok, taxa: ok / n,
                 argumentos: rows.filter(c => c.objecao_ok && c.resposta_objecao).length };
    });
    document.getElementById('objecoesInfo').textContent = com.length
        ? '"Contornada" = o cliente avançou após a resposta. Clique numa objeção para ver abaixo os argumentos reais que mais converteram.'
        : 'Aparece quando a IA reclassificar as conversas com a versão nova (v3).';
    renderDataTable('tblObjecoes', [
        { key: 'objecao', label: 'Objeção do cliente' },
        { key: 'vezes', label: 'Casos', num: true, fmt: fmt },
        { key: 'taxa', label: 'Contornadas', num: true, html: r => pctComBarra(r.taxa, r.vezes, 'success') },
        { key: 'argumentos', label: 'Argumentos para copiar', num: true, fmt: fmt, title: 'Respostas dos vendedores que fizeram o cliente seguir: aparecem abaixo, prontas para copiar' },
    ], linhas, { sort: 'vezes', onRow: r => { sel.value = r.k; renderRespostas(com); } });
    renderRespostas(com);
}

const RESPOSTAS_POR_PAGINA = 4;
let respostasPagina = 1, respostasObjecao = '';
function renderRespostas(com) {
    const k = document.getElementById('objecaoSel').value;
    if (k !== respostasObjecao) { respostasObjecao = k; respostasPagina = 1; }
    const todos = com.filter(c => c.objecao === k && c.resposta_objecao)
        .sort((a, b) => (b.objecao_ok - a.objecao_ok) || (STAGE_IDX[b.funil] - STAGE_IDX[a.funil]));
    const paginas = Math.max(1, Math.ceil(todos.length / RESPOSTAS_POR_PAGINA));
    respostasPagina = Math.min(respostasPagina, paginas);
    const exemplos = todos.slice((respostasPagina - 1) * RESPOSTAS_POR_PAGINA, respostasPagina * RESPOSTAS_POR_PAGINA);
    renderPager('respostasPager', respostasPagina, paginas, p => { respostasPagina = p; renderRespostas(com); });
    document.getElementById('respostasLista').innerHTML = exemplos.map(c => `
        <button type="button" class="resposta-item ${c.objecao_ok ? 'ok' : ''}" data-ficha="${esc(c.id)}">
            <span class="resposta-texto">“${esc(c.resposta_objecao)}”</span>
            <span class="resposta-meta">${esc(shortName(c.vendedor_principal))} • ${esc(c.nome)} • chegou a ${esc(FUNNEL_LABELS[c.funil] || c.funil)}
                • ${c.objecao_ok ? 'cliente seguiu' : 'cliente parou'}</span>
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

    const linhas = vendedores.filter(verLinhaDe).map(v => ({ vendedor: v, ...statsPraticas(R.filter(c => c.vendedor_principal === v)) }));
    const time = statsPraticas(R.filter(c => naEquipe(c.vendedor_principal)));
    renderDataTable('tblPraticas', [
        { key: 'vendedor', label: 'Vendedor', fmt: shortName },
        { key: 'rapido', label: 'Respondeu em até 5 min', num: true, fmt: pctN, title: '% dos leads com 1ª resposta humana em até 5 min de horário útil' },
        { key: 'midia', label: 'Mandou foto/vídeo/áudio', num: true, fmt: pctN, title: '% das conversas atendidas em que o vendedor mandou foto, vídeo ou áudio (não conta mensagem automática)' },
        { key: 'pagto', label: 'Descobriu o pagamento', num: true, fmt: pctN, title: '% dos compradores atendidos em que ficou claro como vão pagar (financiamento, à vista, troca…)' },
        { key: 'followup', label: 'Fez follow-up quando o cliente sumiu', num: true, fmt: pctN, title: 'Leads alta/média em que o vendedor falou por último há 2+ dias: % em que ele voltou a escrever em outro dia' },
        { key: 'sumiram', label: 'Clientes que sumiram', num: true, fmt: fmt, title: 'Leads alta/média parados há 2+ dias com o vendedor tendo falado por último' },
        { key: 'reatResp', label: 'Retomadas com resposta', num: true, fmt: pctN, title: '% dos templates de retomada (após 20h+ de silêncio) que o cliente respondeu' },
    ], linhas, {
        sort: 'vendedor', dir: 'asc',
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
        info.textContent = 'O estoque ainda não foi lido. Ele aparece depois da próxima atualização do painel (o gerente pode pedir em Atualizações e pendências).';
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
            + (chegouAgora(l.it) ? ' <span class="tag-mini tag-novo">' + ic('sparkles') + ' chegou</span>' : '')
            + (motoParada(l.it) ? ' <span class="tag-mini tag-parada">' + ic('snowflake') + ' parada</span>' : '') },
        { key: 'preco', label: 'Preço', num: true, html: l => `<div>${l.preco == null ? '—' : 'R$ ' + fmt(Math.round(l.preco))}</div>`
            + (l.reducao ? `<div class="cell-sub" title="${esc(historicoPrecos(l.it))}">▼ R$ ${fmt(Math.round(l.reducao))} desde que entrou</div>` : '') },
        { key: 'dias', label: 'Na loja há', num: true, fmt: (v, l) => l ? tempoNaLojaTexto(l.it) : v, bad: v => v != null && v >= DIAS_PARADA,
          title: 'Dias desde a entrada no estoque (RevendaMais). Sem essa data, desde que a moto apareceu no site (≥: não conseguimos ler a data real de publicação)' },
        { key: 'km', label: 'Km', num: true, fmt: v => v == null ? '—' : fmt(v) },
        { key: 'procura30', label: 'Leads (30 dias)', num: true, fmt: fmt, title: 'Leads que pediram este modelo e conversaram nos últimos 30 dias (qualquer período do filtro)' },
        { key: 'perdidos', label: 'Perderam por falta dela', num: true, fmt: fmt, good: v => v > 0, title: 'Leads cujo motivo de perda foi "sem estoque" para este modelo: agora dá para chamar de volta' },
        { key: 'abertos', label: 'Interessados em aberto', num: true, fmt: fmt, title: 'Prioridade alta/média, não fechados, com mensagem nos últimos 60 dias' },
        { key: 'total', label: 'Procura total', num: true, fmt: fmt, title: 'Todos os leads que pediram este modelo no período do filtro' },
    ], linhas, { porPagina: 25,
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
        kpi('moto', fmt(ESTOQUE.length), 'Motos no site', idades.length ? `idade mediana ${Math.round(median(idades))} dias` : 'idade: histórico começa na próxima leitura',
            'kpi-primary', 'ver com fotos', () => showTab('stock')),
        kpi('snowflake', fmt(paradas.length), `Paradas há ${DIAS_PARADA}+ dias`, 'no máximo 1 lead nos últimos 30 dias: rever preço, fotos ou anúncio',
            'kpi-danger', null, () => aplicarFiltroEstoque('paradas'), filtro === 'paradas'),
        kpi('tag', fmt(reduzidas.length), 'Com preço reduzido', reduzidas.length ? `redução média R$ ${fmt(Math.round(reduzidas.reduce((s, it) => s + reducaoPreco(it), 0) / reduzidas.length))}` : 'desde a entrada no site',
            'kpi-warning', null, () => aplicarFiltroEstoque('reduzidas'), filtro === 'reduzidas'),
        kpi('sparkles', fmt(chegaram.length), `Chegaram (${DIAS_CHEGOU} dias)`, `${fmt(interessados.length)} cliente(s) procuravam — abrir na fila`,
            'kpi-success', null, () => { showTab('opportunities'); aplicarFiltroFila('chegou'); }),
        kpi('log-out', fmt(saidas30.length), 'Saíram do site (30 dias)', tempoSaida.length ? `${devolvidas30 ? `${devolvidas30} foram devolução • ` : ''}levaram ${Math.round(median(tempoSaida))} dias até sair (mediana, ${GIRO.length} saídas sem devolução)` : (semHistorico ? 'aparece com o histórico' : 'nenhuma saída ainda'),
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
            ? `${SAIDAS.length} moto(s) saíram nos últimos 180 dias: ${conta('venda')} vendida(s), ${conta('devolucao')} devolvida(s) e ${conta(null)} sem registro (o anúncio saiu do site, sem venda nem devolução lançada no sistema da loja)${antigos ? `, mais ${antigos} anúncio(s) antigo(s) que já não existiam quando o histórico começou` : ''}. Motivo conferido em ${formatDate(D.estoque.saidas_conferidas_em)}. Devoluções e anúncios antigos não entram no giro.`
            : `${SAIDAS.length} moto(s) saíram do site nos últimos 180 dias. Sair do site não prova venda (pode ter sido retirada do anúncio), mas é o melhor sinal de giro que existe sem o sistema da loja.`;
    renderDataTable('tblSaidas', [
        { key: 'nome', label: 'Moto' },
        { key: 'motivo', label: 'Motivo', title: 'Venda ou devolução lançada no RevendaMais ou marcada pela equipe. Anúncio antigo: já estava fora do site quando o painel começou a guardar o histórico' },
        { key: 'saiu', label: 'Saiu em', fmt: formatDia },
        { key: 'dias', label: 'Tempo até sair', num: true, fmt: (v, l) => l ? tempoNaLojaTexto(l.it) : v, good: v => v != null && v <= 30,
          title: 'Da entrada no estoque (RevendaMais) até a saída. Sem a data de entrada, desde que o anúncio apareceu no site' },
        { key: 'inicial', label: 'Preço ao entrar', num: true, fmt: v => v == null ? '—' : 'R$ ' + fmt(Math.round(v)) },
        { key: 'final', label: 'Último preço', num: true, fmt: v => v == null ? '—' : 'R$ ' + fmt(Math.round(v)) },
        { key: 'procura', label: 'Leads do modelo', num: true, fmt: fmt, title: 'Leads do período que pediram este modelo' },
    ], linhas, { porPagina: 25,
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

// Compradores do match de captação: pediram um modelo, sem compra, com conversa nos últimos 90 dias.
// A contagem da tabela e o Radar de Compradores (clique no botão) usam esta mesma lista
function compradoresCaptacao() {
    return D.conversas.filter(c => c._mk && !c._fechado && !c._venda && c.tipo_negocio !== 'venda_para_loja'
        && c.tipo_negocio !== 'consignacao' && c._diasParado != null && c._diasParado <= 90);
}
const mesmoModeloCaptacao = (k, c) => !!k && (c._mk === k
    || (k.length >= 4 && c._mk.length >= 4 && (c._mk.includes(k) || k.includes(c._mk))));

function obterLinhasCaptacao() {
    const compradores = compradoresCaptacao();
    // Vários clientes oferecem o mesmo modelo: cada modelo é contado uma vez só por desenho da tabela
    const lembrar = fn => { const feitos = new Map(); return k => { if (!feitos.has(k)) feitos.set(k, fn(k)); return feitos.get(k); }; };
    const procuraDe = lembrar(k => compradores.filter(c => mesmoModeloCaptacao(k, c)).length);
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
    return filaRows().filter(c => !c._fechado && c._diasParado != null && c._diasParado <= 180 && motoOferecida(c)).map(c => {
        const m = motoOferecida(c);
        const procura = procuraDe(modeloKey(m.modelo)), naLoja = naLojaDe(m.modelo);
        return {
            c, cliente: c.nome, moto: [m.marca, m.modelo, m.ano].filter(Boolean).join(' '), km: m.km ?? null,
            pede: m.valor_pedido ?? null, oferecido: m.valor_oferecido_loja ?? null, negocio: NEGOCIO_CURTO[c.tipo_negocio] || '—', procura, naLoja,
            sinal: procura > 0 && !naLoja ? 'procura e nenhuma na loja' : procura > 0 ? `já temos ${naLoja}` : '',
            ordem: procura > 0 && !naLoja ? 100000 + procura : procura,   // primeiro o que tem comprador e falta na loja
            dias: c._diasParado, vendedor: c.vendedor_principal,
        };
    });
}

// Captação: quem quer vender/consignar/dar na troca × quem procura o mesmo modelo (compra guiada pela demanda)
function renderCaptacao() {
    const linhas = obterLinhasCaptacao();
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
        { key: 'oferecido', label: 'Loja ofereceu', num: true, fmt: reais },
        { key: 'procura', label: 'Compradores procurando', num: true, html: l => {
            if (!l.procura) return '—';
            return `<button type="button" class="btn-action drawer-c2b-btn" data-captacao-id="${esc(l.c.id)}">${ic('zap')} Match C2B2C (${fmt(l.procura)})</button>`;
        }, good: l => l.procura > 0, title: 'Leads comprando o mesmo modelo, sem compra, com conversa nos últimos 90 dias' },
        { key: 'naLoja', label: 'Na loja agora', num: true, fmt: fmt, title: 'Unidades do mesmo modelo que a loja já tem: anunciadas no site ou já na loja aguardando anúncio' },
        { key: 'ordem', label: 'Sinal', fmt: (v, l) => l ? l.sinal : '', title: 'Verde: há comprador procurando e a loja não tem nenhuma unidade do modelo' },
        { key: 'dias', label: 'Última conversa', num: true, fmt: v => v == null ? '—' : v <= 0 ? 'hoje' : `há ${v} dia(s)` },
        { key: 'vendedor', label: 'Vendedor', fmt: shortName },
    ], linhas, { sort: 'ordem', porPagina: 25, onRow: l => openLeadModal(l.c.id) });

    const tblCap = document.getElementById('tblCaptacao');
    if (tblCap && !tblCap._matchBound) {
        tblCap._matchBound = true;
        tblCap.addEventListener('click', e => {
            const btn = e.target.closest('[data-captacao-id]');
            if (!btn) return;
            e.stopPropagation();
            const cid = btn.dataset.captacaoId;
            const c = D.conversas.find(x => x.id === cid);
            if (!c) return;
            const m = motoOferecida(c);
            if (!m) return;
            const k = modeloKey(m.modelo);
            const matches = compradoresCaptacao().filter(comp => mesmoModeloCaptacao(k, comp));

            window.abrirDrawerCampanha({
                tag: 'Match C2B2C • Radar de Compradores',
                titulo: `${m.modelo || 'Moto Oferecida'} (${matches.length} interessados)`,
                sub: `Fornecedor/Troca: <strong>${esc(c.nome)}</strong> (${esc(c.telefone)}) • Pede: <strong>${reais(m.valor_pedido)}</strong> • Loja ofereceu: <strong>${reais(m.valor_oferecido_loja)}</strong>`,
                html: `
                    <div class="drawer-lead-list">
                        <div class="drawer-c2b-card">
                            <div>
                                <div class="opp-kanban-card-name">Compradores com demanda ativa</div>
                                <div class="drawer-c2b-meta">${matches.length} cliente(s) procurando este modelo</div>
                            </div>
                            <button type="button" class="btn-export drawer-action-btn" id="btnAtenderCompradores">${ic('play')} Atender compradores</button>
                        </div>
                        ${matches.map(comp => `
                            <div class="drawer-c2b-card">
                                <div>
                                    <div class="opp-kanban-card-name">${esc(comp.nome)}</div>
                                    <div class="drawer-c2b-meta">${esc(comp.telefone)} • ${esc(shortName(comp.vendedor_principal))} • parada há ${comp._diasParado ?? 0}d</div>
                                </div>
                                <div class="drawer-c2b-actions">
                                    <a class="btn-icon btn-chatguru" data-action="chatguru" data-id="${esc(comp.id)}" href="${esc(chatguruUrl(comp.id) || '#')}" target="_blank" rel="noopener">${ic('message')}</a>
                                    <button type="button" class="btn-view-lead drawer-c2b-btn" data-ficha="${esc(comp.id)}">Ficha</button>
                                </div>
                            </div>
                        `).join('')}
                    </div>
                `,
                onMount: el => {
                    el.querySelector('#btnAtenderCompradores')?.addEventListener('click', () => {
                        window.atenderListaEspecifica(matches.map(x => x.id), `Compradores ${m.modelo}`);
                    });
                }
            });
        });
    }
}

// FAIXAS_PRECO fica em operacao.js (a mesma lista vale para o estoque em dinheiro)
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
        if (procuraAlta && (l.giro == null || giroMedio == null || l.giro <= giroMedio)) l.sinal = 'comprar mais';
        else if ((l.porMoto != null && l.porMoto <= mediaPorMoto * 0.6) || (l.noSite >= 2 && l.paradas / l.noSite >= 0.5)) l.sinal = 'segurar / rever preço';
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

function renderProductsCommandDeck(resumo, R, modelos) {
    // 1. Demanda de Modelos
    const elDemanda = document.getElementById('bentoProdDemanda');
    if (elDemanda) {
        const d = resumo.demanda;
        const totLeads = d.totalLeadsComModelo || 0;
        const liderNome = d.lider ? (d.lider.nome || d.lider.modelo) : '—';
        const liderLeads = d.lider ? d.lider.leads : 0;
        const top3Rows = d.top3.map(m => {
            const mNome = m.nome || m.modelo;
            const pctShare = totLeads > 0 ? Math.round((m.leads / totLeads) * 100) : 0;
            return `<div class="sla-faixa-row"
                         data-tip-title="${esc(mNome)}"
                         data-tip-hero="${fmt(m.leads)} leads (${pctShare}% da procura)"
                         data-tip-rows="Vendas confirmadas: ${m.vendas || 0} | Propostas: ${m.propostas || 0} | Sem estoque: ${m.estoque || 0}"
                         data-tip-foot="Clique para filtrar na tabela de modelos">
                        <span class="sla-faixa-label"><span class="status-dot-sm fill-tone-primary"></span>${esc(mNome)}</span>
                        <div class="sellers-pilar-bar-wrap">
                            <div class="bento-gargalo-track"><div class="bento-gargalo-fill fill-tone-primary" style="width:${pctShare}%"></div></div>` + // estilo inline dinâmico: largura calculada em tempo real
                            `<strong class="sla-faixa-val">${fmt(m.leads)}</strong>
                        </div>
                    </div>`;
        }).join('');

        elDemanda.innerHTML = `
            <div class="cmd-card-head">
                <div>
                    <span class="cmd-card-kicker">${ic('moto')} Demanda de modelos</span>
                    <div class="cmd-hero-row">
                        <span class="cmd-hero-val">${fmt(totLeads)}</span>
                        <span class="cmd-hero-unit">leads no período</span>
                    </div>
                </div>
                <span class="badge badge-primary">${d.totalModelos} modelos pedidos</span>
            </div>
            <div class="task-prog-list">
                ${top3Rows || vazioHTML('Sem demanda no período.', acaoDoFiltro(), { classe: 'empty-inline' })}
            </div>
            <div class="cmd-card-foot">
                <span>Líder: <strong>${esc(liderNome)}</strong> (${fmt(liderLeads)})</span>
                <button type="button" class="btn-link cmd-foot-cta" id="btnScrollModelos">Ver ranking →</button>
            </div>
        `;
    }

    // 2. Gargalo de Compra / Sem Estoque
    const elFalta = document.getElementById('bentoProdSemEstoque');
    if (elFalta) {
        const s = resumo.semEstoque;
        const totPerdidos = s.totalPerdidos || 0;
        const topFaltaRows = s.top3Falta.map(m => {
            const mNome = m.nome || m.modelo;
            const pctFalta = totPerdidos > 0 ? Math.round((m.estoque / totPerdidos) * 100) : 0;
            return `<div class="sla-faixa-row"
                         data-tip-title="${esc(mNome)}"
                         data-tip-hero="${fmt(m.estoque)} leads perdidos por falta"
                         data-tip-rows="Total de procura: ${fmt(m.leads)} leads | Sugestão: comprar para estoque"
                         data-tip-foot="Clique para ver no gráfico o que comprar">
                        <span class="sla-faixa-label"><span class="status-dot-sm fill-tone-danger"></span>${esc(mNome)}</span>
                        <div class="sellers-pilar-bar-wrap">
                            <div class="bento-gargalo-track"><div class="bento-gargalo-fill fill-tone-danger" style="width:${pctFalta}%"></div></div>` + // estilo inline dinâmico: largura calculada em tempo real
                            `<strong class="sla-faixa-val">${fmt(m.estoque)}</strong>
                        </div>
                    </div>`;
        }).join('');

        elFalta.innerHTML = `
            <div class="cmd-card-head">
                <div>
                    <span class="cmd-card-kicker">${ic('alert')} Perdidos sem estoque</span>
                    <div class="cmd-hero-row">
                        <span class="cmd-hero-val">${fmt(totPerdidos)}</span>
                        <span class="cmd-hero-unit">perdas por falta</span>
                    </div>
                </div>
                <span class="badge ${totPerdidos > 0 ? 'badge-danger' : 'badge-success'}">${s.modelosFaltaCount} modelos com falta</span>
            </div>
            <div class="task-prog-list">
                ${topFaltaRows || vazioHTML('Nenhuma perda por falta de moto no período.', { id: 'estoque', rotulo: 'Ver o estoque' }, { classe: 'empty-inline' })}
            </div>
            <div class="cmd-card-foot">
                <span>Principal: <strong>${s.principalFalta ? esc(s.principalFalta.nome || s.principalFalta.modelo) : 'Nenhum'}</strong></span>
                <button type="button" class="btn-link cmd-foot-cta" id="btnScrollSemEstoque">O que comprar →</button>
            </div>
        `;
    }

    // 3. Saúde & Giro do Estoque
    const elGiro = document.getElementById('bentoProdGiro');
    if (elGiro) {
        const g = resumo.giro;
        const totSite = g.totalNoSite || 1;
        const pChegou = Math.round((g.chegaramCount / totSite) * 100);
        const pParadas = Math.round((g.paradasCount / totSite) * 100);
        const pAtivas = Math.max(0, 100 - pChegou - pParadas);

        elGiro.innerHTML = `
            <div class="cmd-card-head">
                <div>
                    <span class="cmd-card-kicker">${ic('snowflake')} Saúde & giro do estoque</span>
                    <div class="cmd-hero-row">
                        <span class="cmd-hero-val">${g.pctSaudavel}%</span>
                        <span class="cmd-hero-unit">estoque ativo (&lt;45d)</span>
                    </div>
                </div>
                <span class="badge ${g.pctSaudavel >= 70 ? 'badge-success' : 'badge-warning'}">${g.totalNoSite} motos no site</span>
            </div>
            <div class="sla-bar-section"
                 data-tip-title="Composição e Idade do Estoque"
                 data-tip-hero="${g.pctSaudavel}% saudável"
                 data-tip-rows="Novas (≤7d): ${g.chegaramCount} (${pChegou}%) | Ativas (8–44d): ${Math.max(0, g.totalNoSite - g.chegaramCount - g.paradasCount)} (${pAtivas}%) | Paradas (≥45d): ${g.paradasCount} (${pParadas}%) | Preço reduzido: ${g.reduzidasCount} motos"
                 data-tip-foot="Giro mediano: ${g.medianaDiasGiro ? g.medianaDiasGiro + ' dias' : 'em cálculo'}">
                <div class="sla-bar-meta">
                    <span>Novas (${pChegou}%)</span>
                    <span>Ativas (${pAtivas}%)</span>
                    <span>Paradas (${pParadas}%)</span>
                </div>
                <div class="sla-stacked-bar">
                    <div class="sla-seg-fast" style="width:${pChegou}%"></div>` + // estilo inline dinâmico: largura calculada em tempo real
                    `<div class="sla-seg-mid" style="width:${pAtivas}%"></div>` + // estilo inline dinâmico: largura calculada em tempo real
                    `<div class="sla-seg-slow" style="width:${pParadas}%"></div>` + // estilo inline dinâmico: largura calculada em tempo real
                `</div>
            </div>
            <div class="cmd-tick-section">
                <div class="sla-faixa-row">
                    <span class="sla-faixa-label">${ic('sparkles')} Chegaram (≤7d): <strong>${g.chegaramCount}</strong></span>
                    <span class="sla-faixa-label">${ic('tag')} Reduzidas: <strong>${g.reduzidasCount}</strong></span>
                    <span class="sla-faixa-label">${ic('snowflake')} Paradas (≥45d): <strong>${g.paradasCount}</strong></span>
                </div>
            </div>
            <div class="cmd-card-foot">
                <span>Giro mediano: <strong>${g.medianaDiasGiro ? g.medianaDiasGiro + ' dias' : '—'}</strong></span>
                <button type="button" class="btn-link cmd-foot-cta" id="btnScrollGiro">Análise de giro →</button>
            </div>
        `;
    }

    // 4. Captação C2B2C / Match de Compra
    const elCap = document.getElementById('bentoProdCaptacao');
    if (elCap) {
        const c = resumo.captacao;
        const topMatch = c.topMatch;

        elCap.innerHTML = `
            <div class="cmd-card-head">
                <div>
                    <span class="cmd-card-kicker">${ic('users')} Radar Captação C2B2C</span>
                    <div class="cmd-hero-row">
                        <span class="cmd-hero-val">${fmt(c.faltamNaLojaCount)}</span>
                        <span class="cmd-hero-unit">em falta na loja</span>
                    </div>
                </div>
                <span class="badge ${c.faltamNaLojaCount > 0 ? 'badge-success' : 'badge-primary'}">${c.comProcuraCount} com procura</span>
            </div>
            <div class="captacao-top-match-card"
                 data-tip-title="Oportunidade Imediata de Captação"
                 data-tip-hero="${topMatch ? esc(topMatch.moto) : 'Sem match ativo'}"
                 data-tip-rows="Clientes aguardando: ${topMatch ? topMatch.procura : 0} | Motos oferecidas no total: ${fmt(c.totalOferecidas)}"
                 data-tip-foot="Comprar do cliente que ofereceu para abastecer quem procura">
                <div class="captacao-top-match-title">${ic('flame')} Maior Oportunidade C2B2C</div>
                <div class="captacao-top-match-desc">${topMatch ? `<strong>${esc(topMatch.moto)}</strong> — ${topMatch.procura} cliente(s) procurando` : 'Nenhum match pendente no momento'}</div>
            </div>
            <div class="cmd-card-foot">
                <span>Total ofertadas: <strong>${fmt(c.totalOferecidas)} motos</strong></span>
                <button type="button" class="btn-link cmd-foot-cta" id="btnScrollCaptacao">Ver captação →</button>
            </div>
        `;
    }

    document.getElementById('btnScrollModelos')?.addEventListener('click', () => {
        abrirPainelDe('tblModelos');
        document.getElementById('tblModelos')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    });
    document.getElementById('btnScrollSemEstoque')?.addEventListener('click', () => {
        abrirPainelDe('chartSemEstoque');
        document.getElementById('chartSemEstoque')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    });
    document.getElementById('btnScrollGiro')?.addEventListener('click', () => {
        abrirPainelDe('tblGiro');
        document.getElementById('tblGiro')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    });
    document.getElementById('btnScrollCaptacao')?.addEventListener('click', () => {
        abrirPainelDe('tblCaptacao');
        document.getElementById('tblCaptacao')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    });
}

// Onde investir em anúncio (2026-10-21; regras em operacao.js). Canais: conversão com a venda real (RevendaMais
// pelo telefone ou confirmada pelo time), sem o período do topo (só conta quem já teve 21 dias para comprar); vendedor,
// canal e negócio valem. Motos: cliques no WhatsApp por visita no site, com os números da procura no site que a aba
// Estoque lê (estoque.js); sem eles, essa parte avisa e some.
function renderInvestir() {
    if (!document.getElementById('tblInvestirCanais')) return;
    const r = conversaoPorCanal(filaRows(), hojeISO(), dataDaVenda);
    const pctx = v => v == null ? '—' : `${(v * 100).toFixed(v < 0.1 ? 1 : 0).replace('.', ',')}%`;
    renderDataTable('tblInvestirCanais', [
        { key: 'canal', label: 'Canal' },
        { key: 'leads', label: 'Compradores', num: true, fmt: fmt, title: 'Querem comprar ou trocar, com o 1º contato há 21 dias ou mais' },
        { key: 'vendas', label: 'Vendas reais', num: true, fmt: fmt },
        { key: 'taxa', label: 'Conversão', num: true, fmt: pctx },
        { key: 'minimo', label: 'Faixa provável', num: true, html: l => `${pctx(l.minimo)} a ${pctx(l.maximo)}`, title: 'Intervalo de 95%: com poucos leads a faixa é larga e a taxa pode ser sorte' },
        { key: 'partVendas', label: '% das vendas', num: true, html: l => `${pctx(l.partVendas)} <span class="cell-sub">(${pctx(l.partLeads)} dos leads)</span>` },
        { key: 'diasAteCompra', label: 'Dias até comprar', num: true, fmt: v => v == null ? '—' : fmt(v), title: 'Mediana do 1º contato até a compra' },
        { key: 'selo', label: 'Leitura', html: l => l.selo === 'rende mais' ? '<span class="badge badge-success">Rende mais</span>'
            : l.selo === 'rende menos' ? '<span class="badge badge-danger">Rende menos</span>' : '<span class="cell-sub">na média ou pouco dado</span>' },
    ], r.linhas, { sort: 'vendas', onRow: l => drillTo(`canal ${l.canal}`, c => (c.canal || 'Não identificado') === l.canal) });
    const fortes = r.linhas.filter(l => l.selo === 'rende mais').map(l => l.canal), fracos = r.linhas.filter(l => l.selo === 'rende menos').map(l => l.canal);
    document.getElementById('investirCanaisInfo').textContent = r.total.leads
        ? `${fmt(r.total.leads)} compradores com o 1º contato até ${formatDia(r.limite)}: ${fmt(r.total.vendas)} ${r.total.vendas === 1 ? 'comprou' : 'compraram'} (${pctx(r.total.taxa)}). `
            + (fortes.length || fracos.length
                ? [fortes.length && `Rende mais que a média: ${fortes.join(', ')}.`, fracos.length && `Rende menos: ${fracos.join(', ')}.`].filter(Boolean).join(' ')
                : 'Nenhum canal se afasta da média com segurança: ainda é cedo para mudar onde anunciar.')
            + ' Não segue o período do topo.'
        : 'Sem compradores com 21 dias ou mais desde o 1º contato neste filtro.';

    // Motos no site: precisa dos números da procura no site (estoque.js); busca uma vez e redesenha quando chegam
    const temSite = typeof visitasDa === 'function' && typeof VISITAS_SITE !== 'undefined';
    const infoMotos = document.getElementById('investirMotosInfo');
    const tabelaMotos = document.getElementById('tblInvestirMotos').closest('.table-wrapper');
    if (!temSite || !VISITAS_SITE || !VISITAS_SITE.motos) {
        infoMotos.textContent = 'Sem os números de visitas do site ainda: a parte das motos aparece quando o painel conseguir ler a procura no site.';
        tabelaMotos.hidden = true;
        if (temSite && typeof buscarVisitasSite === 'function' && !renderInvestir._buscou) {
            renderInvestir._buscou = true;
            buscarVisitasSite().then(() => { if (VISITAS_SITE && currentTab === 'products') renderInvestir(); });
        }
        return;
    }
    const comSite = ESTOQUE.map(it => ({ it, v: visitasDa(it) })).filter(x => x.v);
    const soma = comSite.reduce((s, x) => ({ visitas: s.visitas + (x.v.visitas30d || 0), cliques: s.cliques + (x.v.whatsapp30d || 0) }), { visitas: 0, cliques: 0 });
    const media = { visitas: comSite.length ? soma.visitas / comSite.length : 0, clique: soma.visitas ? soma.cliques / soma.visitas : 0 };
    const linhas = comSite.map(({ it, v }) => ({
        nome: it.nome, it, visitas: v.visitas30d || 0, cliques: v.whatsapp30d || 0, simulacoes: v.simulacoes30d || 0,
        clique: v.visitas30d ? (v.whatsapp30d || 0) / v.visitas30d : null,
        conversas: D.conversas.filter(c => c._estoque && c._estoque.includes(it)).length,
        sugestao: sugestaoAnuncioMoto(v, media),
    })).sort((a, b) => (!!b.sugestao - !!a.sugestao) || (b.visitas - a.visitas));
    tabelaMotos.hidden = false;
    renderDataTable('tblInvestirMotos', [
        { key: 'nome', label: 'Moto no site' },
        { key: 'visitas', label: 'Visitas (30 dias)', num: true, fmt: fmt },
        { key: 'cliques', label: 'Cliques no WhatsApp', num: true, fmt: fmt },
        { key: 'clique', label: 'Cliques por visita', num: true, fmt: pctx },
        { key: 'simulacoes', label: 'Simulações', num: true, fmt: fmt },
        { key: 'conversas', label: 'Conversas que pediram', num: true, fmt: fmt },
        { key: 'sugestao', label: 'Sugestão', html: l => l.sugestao === 'impulsionar' ? '<span class="badge badge-success">Impulsionar</span>'
            : l.sugestao === 'rever anúncio' ? '<span class="badge badge-warning">Rever anúncio</span>' : '' },
    ], linhas, { porPagina: 15 });
    const imp = linhas.filter(l => l.sugestao === 'impulsionar').length, rev = linhas.filter(l => l.sugestao === 'rever anúncio').length;
    infoMotos.textContent = `No site, em média ${pctx(media.clique)} das visitas viram clique no WhatsApp. `
        + `Impulsionar (${fmt(imp)}): pouco vista, mas quem vê chama o dobro da média; levar mais gente ao anúncio rende. `
        + `Rever anúncio (${fmt(rev)}): muito vista e pouca gente chama; conferir preço, fotos e texto.`
        + `${VISITAS_SITE.sintetico ? ' Visitas simuladas.' : ''}`;
}

// Estoque em dinheiro (2026-10-21; regras em operacao.js). Lista de compra e captação: quem perdeu por falta de moto
// no período do topo (como o gráfico "Procuradas e sem estoque"), por modelo, com o preço de referência (mediana das
// unidades do modelo que passaram pela loja), se há na loja agora, quantos clientes oferecem o modelo (captação) e em
// quantos dias ele costuma vender. E o que aconteceu depois de cada redução de preço (interessados novos e venda).
const mediana = v => { if (!v.length) return null; const s = [...v].sort((a, b) => a - b), k = s.length >> 1; return s.length % 2 ? s[k] : (s[k - 1] + s[k]) / 2; };
const unidadesDoModelo = (lista, k) => lista.filter(it => (it._chaves || []).includes(k));
function renderEstoqueEmDinheiro(R) {
    if (!document.getElementById('tblDinheiroModelos')) return;
    const oferecidos = new Map();
    filaRows().forEach(c => {
        const m = !c._fechado && c._diasParado != null && c._diasParado <= 180 && motoOferecida(c);
        if (m) { const k = modeloKey(m.modelo); oferecidos.set(k, (oferecidos.get(k) || 0) + 1); }
    });
    const ref = {
        precoModelo: k => mediana(unidadesDoModelo(ESTOQUE.concat(SAIDAS), k).map(it => it.preco).filter(p => p > 0)),
        naLoja: k => unidadesDoModelo(ESTOQUE, k).length,
        oferecendo: k => oferecidos.get(k) || 0,
        giro: k => { const d = mediana(unidadesDoModelo(GIRO, k).map(diasNaLoja).filter(x => x != null)); return d == null ? null : Math.round(d); },
    };
    const r = procuraPerdida(R.filter(c => c.gargalo_cod === 'SEM_ESTOQUE' && !c._venda), ref);
    const acaoHTML = a => ({
        'comprar': '<span class="badge badge-danger">Comprar</span>',
        'captar com cliente': '<span class="badge badge-success">Captar com cliente</span>',
        'já tem: chamar de volta': '<span class="badge badge-primary">Já tem: chamar de volta</span>',
    })[a] || '<span class="cell-sub">observar</span>';
    renderDataTable('tblDinheiroModelos', [
        { key: 'nome', label: 'Modelo pedido' },
        { key: 'perdidos', label: 'Perderam por falta', num: true, fmt: fmt },
        { key: 'valor', label: 'Valor procurado', num: true, fmt: v => v ? reais(v) : '—', title: 'Perderam × preço de referência: o valor das motos pedidas, não faturamento perdido' },
        { key: 'preco', label: 'Preço de referência', num: true, fmt: v => v ? reais(v) : '—', title: 'Mediana das unidades do modelo que passaram pela loja; sem elas, o que os clientes disseram que podem pagar' },
        { key: 'faixa', label: 'Faixa' },
        { key: 'naLoja', label: 'Na loja', num: true, fmt: fmt },
        { key: 'oferecendo', label: 'Clientes oferecendo', num: true, fmt: fmt, title: 'Clientes querendo vender ou consignar este modelo (últimos 180 dias)' },
        { key: 'giro', label: 'Dias para vender', num: true, fmt: v => v == null ? '—' : fmt(v), title: 'Mediana de dias na loja das unidades do modelo que já venderam' },
        { key: 'acao', label: 'O que fazer', html: l => acaoHTML(l.acao) },
    ], r.modelos.map(m => ({ ...m, nome: nomeModelo(m.key) })), { porPagina: 15, sort: 'perdidos',
        onRow: l => drillTo(`perderam ${nomeModelo(l.key)} por falta`, c => c._mk === l.key && c.gargalo_cod === 'SEM_ESTOQUE') });
    renderDataTable('tblDinheiroFaixas', [
        { key: 'faixa', label: 'Faixa de preço' },
        { key: 'perdidos', label: 'Perderam por falta', num: true, fmt: fmt },
        { key: 'modelos', label: 'Modelos', num: true, fmt: fmt },
        { key: 'valor', label: 'Valor procurado', num: true, fmt: v => v ? reais(v) : '—' },
    ], r.faixas);
    const conta = a => r.modelos.filter(m => m.acao === a).length;
    document.getElementById('dinheiroInfo').textContent = r.total.perdidos
        ? `${fmt(r.total.perdidos)} clientes perderam por falta de moto no período, procurando ${reais(r.total.valor)} em motos`
            + `${r.total.semPreco ? ` (${fmt(r.total.semPreco)} sem preço de referência)` : ''}. `
            + `Comprar: ${fmt(conta('comprar'))} modelo(s) • captar com cliente: ${fmt(conta('captar com cliente'))} • `
            + `já tem e dá para chamar de volta: ${fmt(conta('já tem: chamar de volta'))}. É o valor das motos pedidas, não faturamento perdido.`
        : 'Ninguém perdeu por falta de moto no período do filtro.';

    const base = filaRows();
    const interessados = (it, ini, fim) => base.filter(c => {
        const d = (c.primeira_msg_iso || '').slice(0, 10);
        return c._mk && (it._chaves || []).includes(c._mk) && d >= ini && d < fim;
    }).length;
    const e = efeitoReducoes(ESTOQUE.concat(SAIDAS), interessados, hojeISO());
    renderDataTable('tblDinheiroReducoes', [
        { key: 'nome', label: 'Moto' },
        { key: 'dia', label: 'Baixou em', fmt: v => formatDia(v) },
        { key: 'valor', label: 'Redução', num: true, html: l => `${esc(reais(l.valor))} <span class="cell-sub">(${Math.round(l.pct * 100)}%)</span>` },
        { key: 'antes', label: 'Interessados 14 dias antes', num: true, fmt: fmt },
        { key: 'depois', label: '14 dias depois', num: true, fmt: fmt, good: v => v > 0 },
        { key: 'vendeu', label: 'Vendeu em 30 dias', fmt: v => v ? 'sim' : 'não' },
    ], e.linhas, { porPagina: 10 });
    const s = e.resumo;
    document.getElementById('reducoesInfo').textContent = s.reducoes
        ? `${fmt(s.reducoes)} redução(ões) com 14 dias já passados: ${fmt(s.antes)} interessados novos nos 14 dias antes e ${fmt(s.depois)} nos 14 depois; `
            + `${fmt(s.mais)} tiveram mais interessados depois e ${fmt(s.vendidas)} venderam em até 30 dias. Mostra o que aconteceu depois da baixa, não prova que foi por causa dela.`
        : 'Nenhuma redução de preço com 14 dias já passados para comparar.';
}

function renderProducts(R) {
    const modelos = agruparModelos(R).sort((a, b) => b.leads - a.leads);
    const estoqueAdaptado = ESTOQUE.map(it => ({
        ...it,
        dias: diasNaLoja(it),
        reducao: reducaoPreco(it),
        _parada: motoParada(it),
        _chegouAgora: chegouAgora(it),
    }));
    const giroAdaptado = GIRO.map(it => ({ ...it, giro: diasNaLoja(it) }));
    const captacaoLinhas = obterLinhasCaptacao();
    const resumo = resumoProdutosEstoque(modelos, estoqueAdaptado, SAIDAS, giroAdaptado, captacaoLinhas);
    renderProductsCommandDeck(resumo, R, modelos);

    renderEstoque(R);
    renderCaptacao();
    renderInvestir();
    renderEstoqueEmDinheiro(R);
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
        data: { labels: est.map(m => nomeModelo(m.key)), datasets: [{ data: est.map(m => m.estoque), backgroundColor: 'rgba(255,69,58,0.75)', borderRadius: 5 }] },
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
                  borderColor: '#ffcc00', backgroundColor: '#ffcc00', yAxisID: 'y2' },
                { type: 'bar', label: 'Leads', data: cats.map(([, n]) => n), backgroundColor: 'rgba(10,132,255,0.6)', borderRadius: 5 },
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
                { label: 'Leads', data: FAIXAS_ANO.map(f => R.filter(c => { const a = anoDe(c); return a && f[1](a); }).length), backgroundColor: 'rgba(100,210,255,0.7)', borderRadius: 5 },
                { label: 'Chegaram a proposta', data: FAIXAS_ANO.map(f => R.filter(c => { const a = anoDe(c); return a && f[1](a) && c._proposta; }).length), backgroundColor: 'rgba(255,204,0,0.75)', borderRadius: 5 },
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
        { key: 'taxa', label: 'Chegou a proposta', num: true, html: r => r.leads ? pctComBarra(r.taxa, r.leads, 'primary') : '<span class="cell-sub">—</span>', good: v => v >= 0.5, title: '% dos leads do modelo que receberam valor/condição ou foram além (entre parênteses, quantos leads)' },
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
    renderDataTable('tblModelos', cols, linhas, { sort: 'leads', porPagina: 25, onRow: m => drillTo(`modelo ${nomeModelo(m.key)}`, c => c._mk === m.key) });
}


// ═══════════════════════════════════════════════
// FUNIL & GARGALOS
// ═══════════════════════════════════════════════


// Cores dos grupos de motivo (mesmas da legenda do card "Por que não vendeu")
const COR_MOTIVO = { silencio: '#8e8e93', dinheiro: '#ffcc00', estoque: '#ff453a', outros: '#bf5af2' };
const grupoDoMotivo = k => MOTIVOS_SILENCIO.has(k) ? 'silencio' : MOTIVOS_DINHEIRO.has(k) ? 'dinheiro' : k === 'SEM_ESTOQUE' ? 'estoque' : 'outros';

// Painel de resumo da aba Funil & Gargalos (números de resumoFunil, em operacao.js)
function renderFunilDeck(rs, R) {
    const pctN0 = v => v == null ? '—' : `${Math.round(v * 100)}%`;
    const item = (acao, tom, rotulo, valor, dica = '') => `<div class="task-prog-item" data-funil-acao="${acao}" role="button" tabindex="0"${dica ? ` title="${esc(dica)}"` : ''}>
            <span class="task-prog-label"><span class="status-dot-sm fill-tone-${tom}"></span>${esc(rotulo)}</span>
            <span class="task-prog-val text-tone-${tom}">${valor}</span>
        </div>`;

    const etapa = s => rs.etapas.find(e => e.etapa === s) || { n: 0 };
    document.getElementById('bentoFunilConversao').innerHTML = `
        <div class="cmd-card-head">
            <div>
                <span class="cmd-card-kicker">${ic('target')} Funil</span>
                <div class="cmd-hero-row"><span class="cmd-hero-val">${pctN0(rs.pctProposta)}</span><span class="cmd-hero-unit">chegaram à proposta</span></div>
            </div>
            <span class="badge badge-success">${fmt(rs.fechamento)} no fechamento</span>
        </div>
        <div class="task-prog-list">
            ${['sondagem', 'simulacao', 'proposta', 'fechamento'].map(s => item(`etapa:${s}`, s === 'fechamento' ? 'success' : 'primary',
                FUNNEL_LABELS[s], `${pct(etapa(s).n, rs.total)}`, `${fmt(etapa(s).n)} de ${fmt(rs.total)} leads chegaram a ${FUNNEL_LABELS[s]} ou além`)).join('')}
        </div>
        <div class="cmd-card-foot">
            <span>${rs.maiorQueda ? `Maior queda: <strong class="text-tone-danger">${esc(FUNNEL_LABELS[rs.maiorQueda.etapa])} (−${Math.round(rs.maiorQueda.queda * 100)}%)</strong>` : '—'}</span>
            <button type="button" class="btn-link cmd-foot-cta" data-funil-acao="ver:funnelVisual">Ver funil →</button>
        </div>`;

    const top = rs.perdas.motivos.slice(0, 3);
    const lider = top[0];
    document.getElementById('bentoFunilMotivos').innerHTML = `
        <div class="cmd-card-head">
            <div>
                <span class="cmd-card-kicker">${ic('alert')} Por que não vendeu</span>
                <div class="cmd-hero-row"><span class="cmd-hero-val">${lider ? pctN0(lider.share) : '—'}</span><span class="cmd-hero-unit">${lider ? esc(BOTTLENECK_LABELS[lider.cod] || lider.cod) : 'sem perdas no filtro'}</span></div>
            </div>
            <span class="badge badge-neutral">${fmt(rs.perdas.total)} perdas</span>
        </div>
        <div class="task-prog-list">
            ${top.map(m => item(`motivo:${m.cod}`, { silencio: 'muted', dinheiro: 'warning', estoque: 'danger', outros: 'primary' }[grupoDoMotivo(m.cod)],
                BOTTLENECK_LABELS[m.cod] || m.cod, `${fmt(m.n)} <small>(${pctN0(m.share)})</small>`)).join('')}
        </div>
        <div class="cmd-card-foot">
            <span>${fmt(rs.perdas.motivos.length)} motivos diferentes</span>
            <button type="button" class="btn-link cmd-foot-cta" data-funil-acao="ver:chartMotivos">Ver todos →</button>
        </div>`;

    const p = rs.perdas;
    document.getElementById('bentoFunilEvitaveis').innerHTML = `
        <div class="cmd-card-head">
            <div>
                <span class="cmd-card-kicker">${ic('repeat')} Perdas evitáveis</span>
                <div class="cmd-hero-row"><span class="cmd-hero-val">${p.total ? pctN0(p.silencio / p.total) : '—'}</span><span class="cmd-hero-unit">das perdas por falta de retorno</span></div>
            </div>
        </div>
        <div class="task-prog-list">
            ${item('grupo:silencio', 'muted', 'Falta de retorno', `${fmt(p.silencio)} <small>(${pct(p.silencio, p.total)})</small>`, 'Lead parou de responder, vendedor não seguiu ou não respondeu')}
            ${item('grupo:dinheiro', 'warning', 'Dinheiro', `${fmt(p.dinheiro)} <small>(${pct(p.dinheiro, p.total)})</small>`, 'Preço, entrada, condição de pagamento, crédito reprovado, avaliação da troca')}
            ${item('grupo:estoque', 'danger', 'Sem estoque', `${fmt(p.estoque)} <small>(${pct(p.estoque, p.total)})</small>`)}
        </div>
        <div class="cmd-card-foot">
            <span>Falta de retorno se resolve com cadência de retomada</span>
            <button type="button" class="btn-link cmd-foot-cta" data-funil-acao="grupo:silencio">Ver conversas →</button>
        </div>`;

    const f = rs.financiamento;
    document.getElementById('bentoFunilFinanciamento').innerHTML = `
        <div class="cmd-card-head">
            <div>
                <span class="cmd-card-kicker">${ic('bank')} Financiamento</span>
                <div class="cmd-hero-row"><span class="cmd-hero-val">${pctN0(f.taxa)}</span><span class="cmd-hero-unit">de aprovação</span></div>
            </div>
            <span class="badge badge-neutral">${fmt(f.tentou)} pedidos</span>
        </div>
        <div class="task-prog-list">
            ${item('fin:aprovado', 'success', 'Aprovados', fmt(f.aprovados))}
            ${item('fin:reprovado', 'danger', 'Reprovados', fmt(f.reprovados))}
            ${item('fin:sem', 'muted', 'Sem resposta', fmt(f.semResposta))}
        </div>
        <div class="cmd-card-foot">
            <span>${f.melhor ? `Melhor: <strong>${esc(f.melhor.nome)}</strong> (${pctN0(f.melhor.taxa)} de ${fmt(f.melhor.decididos)})` : 'Nenhum banco com 3+ respostas'}</span>
            <button type="button" class="btn-link cmd-foot-cta" data-funil-acao="ver:tblFinanceiras">Bancos →</button>
        </div>`;

    const deck = document.getElementById('funilCommandDeck');
    if (deck._ligado) return;
    deck._ligado = true;
    const agir = alvo => {
        const [tipo, valor] = alvo.dataset.funilAcao.split(':');
        const base = funilRowsAtual;
        if (tipo === 'ver') return document.getElementById(valor)?.closest('.chart-card')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
        if (tipo === 'etapa') {
            const ids = new Set(base.filter(c => STAGE_IDX[c.funil] >= STAGE_IDX[valor]).map(c => c.id));
            return drillTo(`chegaram a ${FUNNEL_LABELS[valor]} ou avançaram além`, c => ids.has(c.id));
        }
        if (tipo === 'motivo') return drillTo(`motivo: ${BOTTLENECK_LABELS[valor] || valor}`, null, { filterBottleneck: valor });
        if (tipo === 'grupo') {
            const nomes = { silencio: 'perdas por falta de retorno', dinheiro: 'perdas por dinheiro', estoque: 'perdas por falta de estoque' };
            return drillTo(nomes[valor], c => c.gargalo_cod && c.gargalo_cod !== 'VENDA_FECHADA' && grupoDoMotivo(c.gargalo_cod) === valor);
        }
        if (tipo === 'fin') {
            const teste = { aprovado: c => c.fin_aprovado === true, reprovado: c => c.fin_aprovado === false, sem: c => c.fin_aprovado == null }[valor];
            return drillTo(`financiamento: ${{ aprovado: 'aprovado', reprovado: 'reprovado', sem: 'sem resposta' }[valor]}`, c => c.fin_tentou && teste(c));
        }
    };
    deck.addEventListener('click', e => { const a = e.target.closest('[data-funil-acao]'); if (a) agir(a); });
    deck.addEventListener('keydown', e => {
        const a = e.target.closest('[data-funil-acao][role="button"]');
        if (a && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); agir(a); }
    });
}
let funilRowsAtual = [];

function renderBottlenecks(R) {
    funilRowsAtual = R;
    const resumo = resumoFunil(R, FUNNEL_ORDER, { silencio: MOTIVOS_SILENCIO, dinheiro: MOTIVOS_DINHEIRO });
    renderFunilDeck(resumo, R);
    document.getElementById('funilPerdasBadge').textContent = `${fmt(resumo.perdas.total)} perdas`;
    document.getElementById('funilFinBadge').textContent = resumo.financiamento.taxa == null ? 'sem respostas'
        : `${Math.round(resumo.financiamento.taxa * 100)}% aprovados`;

    // Funil cumulativo: quem chegou em cada etapa ou além
    const etapas = FUNNEL_ORDER.slice(1);
    const chegou = s => R.filter(c => STAGE_IDX[c.funil] >= STAGE_IDX[s]).length;
    const total = R.length || 1;
    const semAt = R.filter(c => c.funil === 'sem_atendimento').length;
    let anterior = R.length - semAt;

    let maxPerda = -1, maxEtapa = null;
    let tempAnt = R.length - semAt;
    etapas.forEach((s, i) => {
        const n = chegou(s);
        if (i > 0 && tempAnt > 0) {
            const conv = Math.round(n / tempAnt * 100);
            const perda = 100 - conv;
            if (perda > maxPerda) {
                maxPerda = perda;
                maxEtapa = s;
            }
        }
        tempAnt = n;
    });

    // Uma linha por etapa: nome | barra proporcional ao total, com o número | % do total e da etapa anterior.
    // A etapa com a maior queda leva o selo na coluna da direita (não cobre a barra).
    const barra = (cls, n) => `<span class="funil-trilha"><span class="funil-barra ${cls}" style="width:calc((100% - 56px) * ${(n / total).toFixed(4)})"></span>`   // estilo inline dinâmico: largura proporcional ao total
        + `<span class="funil-num">${fmt(n)}</span></span>`;
    let html = `<div class="funil-linha funil-cabeca"><span class="funil-rotulo">Leads</span>${barra('funil-barra-total', R.length)}
        <span class="funil-taxa">${semAt ? `<small>${fmt(semAt)} sem atendimento</small>` : ''}</span></div>`;
    etapas.forEach((s, i) => {
        const n = chegou(s);
        const conv = i === 0 ? null : (anterior ? Math.round(n / anterior * 100) : 0);
        const isMaxPerda = s === maxEtapa && maxPerda > 0;
        html += `<button type="button" class="funil-linha" data-stage="${s}" title="Clique para ver quem chegou a ${FUNNEL_LABELS[s]} ou avançou além">
            <span class="funil-rotulo">${FUNNEL_LABELS[s]}</span>
            ${barra(`funnel-stage-fill-${s}`, n)}
            <span class="funil-taxa"><strong>${pct(n, total)}</strong>${conv == null ? '<small>do total</small>' : `<small>${conv}% da etapa anterior</small>`}
                ${isMaxPerda ? `<span class="badge badge-danger funil-perda">Maior queda (−${maxPerda}%)</span>` : ''}</span>
        </button>`;
        anterior = n;
    });
    const fv = document.getElementById('funnelVisual');
    fv.innerHTML = html;
    fv.querySelectorAll('button.funil-linha').forEach(b => b.addEventListener('click', () => {
        const ids = new Set(R.filter(c => STAGE_IDX[c.funil] >= STAGE_IDX[b.dataset.stage]).map(c => c.id));
        drillTo(`chegaram a ${FUNNEL_LABELS[b.dataset.stage]} ou avançaram além`, c => ids.has(c.id));
    }));

    const perdas = R.filter(c => c.gargalo_cod !== 'VENDA_FECHADA');
    const motivos = contar(perdas, c => c.gargalo_cod);
    // Os 9 maiores e o resto somado em "Outros motivos", para as barras caberem legíveis no card
    const principais = motivos.slice(0, 9);
    const resto = motivos.slice(9);
    const barras = resto.length ? [...principais, ['__outros', resto.reduce((s, [, n]) => s + n, 0)]] : principais;
    mkChart('chartMotivos', {
        type: 'bar',
        data: {
            labels: barras.map(([k]) => k === '__outros' ? `Outros motivos (${resto.length})` : BOTTLENECK_LABELS[k] || k),
            datasets: [{
                data: barras.map(([, n]) => n), borderRadius: 5, maxBarThickness: 22,
                backgroundColor: barras.map(([k]) => k === '__outros' ? '#98989f' : COR_MOTIVO[grupoDoMotivo(k)]),
            }],
        },
        options: {
            responsive: true, maintainAspectRatio: false, indexAxis: 'y',
            plugins: { legend: { display: false }, tooltip: { callbacks: { label: ctx => `${fmt(ctx.raw)} leads (${pct(ctx.raw, perdas.length)})` } } },
            scales: { x: { beginAtZero: true } },
            ...onChartClick(i => {
                const k = barras[i][0];
                if (k === '__outros') { const resto9 = new Set(resto.map(([c]) => c)); return drillTo('outros motivos de perda', c => resto9.has(c.gargalo_cod)); }
                drillTo(`motivo: ${BOTTLENECK_LABELS[k] || k}`, null, { filterBottleneck: k });
            }),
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
            responsive: true, maintainAspectRatio: false, indexAxis: 'y',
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
        ['Aprovado', c => c.fin_aprovado === true, '#30d158'],
        ['Reprovado', c => c.fin_aprovado === false, '#ff453a'],
        ['Em análise / sem retorno', c => c.fin_aprovado == null, '#8e8e93'],
    ];
    mkChart('chartFinanciamento', {
        type: 'doughnut',
        data: { labels: finGrupos.map(g => g[0]), datasets: [{ data: finGrupos.map(g => fin.filter(g[1]).length), backgroundColor: finGrupos.map(g => g[2]) }] },
        options: {
            responsive: true, maintainAspectRatio: false, cutout: '62%', plugins: { legend: { position: 'bottom' } },
            ...onChartClick(i => drillTo(`financiamento: ${finGrupos[i][0].toLowerCase()}`, c => c.fin_tentou && finGrupos[i][1](c))),
        },
    });

    const pag = contar(R.filter(c => c.forma_pagto && c.forma_pagto !== 'Não identificada'), c => c.forma_pagto);
    mkChart('chartPagamento', {
        type: 'bar',
        data: { labels: pag.map(([k]) => k), datasets: [{ data: pag.map(([, n]) => n), backgroundColor: PALETTE, borderRadius: 5 }] },
        options: {
            responsive: true, maintainAspectRatio: false, indexAxis: 'y', plugins: { legend: { display: false } }, scales: { x: { beginAtZero: true } },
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
            return `<td class="num heat" style="background:rgba(255,69,58,${Math.min(0.85, p * 2.2).toFixed(2)})"` + // estilo inline dinâmico: opacidade proporcional à taxa de perda
                ` data-v="${esc(v)}" data-k="${k}" title="${fmt(n)} de ${fmt(tot[v])} leads">${n ? pctN(p) : '—'}</td>`;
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

// opts.porPagina: tabela grande desenha só uma página por vez (paginador logo abaixo dela). Antes, a tabela de
// captação da aba Motos desenhava 1.149 linhas (16,9 mil elementos) de uma vez.
function renderDataTable(id, cols, rows, opts = {}) {
    const st = tableState[id] = tableState[id] || { sort: opts.sort, dir: opts.dir || 'desc', pagina: 1 };
    const tbl = document.getElementById(id);
    const sorted = [...rows].sort((a, b) => {
        const va = a[st.sort], vb = b[st.sort];
        if (va == null && vb == null) return 0;
        if (va == null) return 1;
        if (vb == null) return -1;
        const r = typeof va === 'string' ? va.localeCompare(vb) : va - vb;
        return st.dir === 'asc' ? r : -r;
    });
    const porPagina = opts.porPagina || 0;
    const paginas = porPagina ? Math.max(1, Math.ceil(sorted.length / porPagina)) : 1;
    st.pagina = Math.min(st.pagina || 1, paginas);
    const visiveis = porPagina ? sorted.slice((st.pagina - 1) * porPagina, st.pagina * porPagina) : sorted;
    const cell = (col, r) => {
        const v = r[col.key];
        const cls = [col.num ? 'num' : '', col.bad && col.bad(v) ? 'cell-bad' : '', col.good && col.good(v) ? 'cell-good' : ''].filter(Boolean).join(' ');
        if (col.html) return `<td class="${cls}">${col.html(r)}</td>`;  // col.html escapa por conta própria
        return `<td class="${cls}">${esc(col.fmt ? col.fmt(v, r) : (v ?? '—'))}</td>`;
    };
    let html = '<thead><tr>' + cols.map(c => `<th class="sortable ${c.num ? 'num' : ''} ${st.sort === c.key ? 'sort-' + st.dir : ''}"
        data-key="${c.key}" ${c.title ? `title="${esc(c.title)}"` : ''}>${esc(c.label)}</th>`).join('') + '</tr></thead><tbody>';
    html += visiveis.length ? visiveis.map((r, i) => `<tr data-i="${i}" class="${opts.onRow ? 'clickable' : ''}">${cols.map(c => cell(c, r)).join('')}</tr>`).join('')
        : `<tr><td colspan="${cols.length}" class="empty">${opts.vazio ? vazioHTML(opts.vazio.texto, opts.vazio.acao, { tag: 'span', classe: 'vazio-texto' }) : vazioHTML('Sem dados no filtro atual.', acaoDoFiltro(), { tag: 'span', classe: 'vazio-texto' })}</td></tr>`;
    html += '</tbody>';
    if (opts.footer) html += '<tfoot><tr>' + cols.map(c => cell({ ...c, bad: null, good: null }, opts.footer)).join('') + '</tr></tfoot>';
    tbl.innerHTML = html;
    prepararTabelasAcessiveis(tbl);
    if (porPagina) {
        const caixa = tbl.closest('.table-wrapper') || tbl;
        let pager = document.getElementById(id + 'Pager');
        if (!pager) {
            pager = document.createElement('div');
            pager.id = id + 'Pager';
            pager.className = 'pagination pagination-card';
            caixa.after(pager);
        }
        renderPager(pager.id, st.pagina, paginas, p => { st.pagina = p; renderDataTable(id, cols, rows, opts); caixa.scrollTop = 0; });
    }

    tbl.querySelectorAll('th.sortable').forEach(th => th.addEventListener('click', () => {
        st.dir = st.sort === th.dataset.key && st.dir === 'desc' ? 'asc' : 'desc';
        st.sort = th.dataset.key;
        st.pagina = 1;
        renderDataTable(id, cols, rows, opts);
        tbl.querySelector(`th[data-key="${st.sort}"] button`)?.focus();
    }));
    if (opts.onRow) tbl.querySelectorAll('tbody tr.clickable').forEach(tr => {
        tr.tabIndex = 0;
        tr.addEventListener('click', e => { if (!e.target.closest('a, button, select, input')) { tr.focus(); opts.onRow(visiveis[tr.dataset.i]); } });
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
    const scoreEl = document.getElementById('mScoreGeral');
    scoreEl.textContent = `${c.score_geral} / 10`;
    scoreEl.classList.remove('score-badge-high', 'score-badge-mid', 'score-badge-low');
    scoreEl.classList.add(c.score_geral >= 7 ? 'score-badge-high' : c.score_geral >= 5 ? 'score-badge-mid' : 'score-badge-low');

    set('mT1RVal', c.tempo_1a_resposta != null ? formatMinutes(c.tempo_1a_resposta) : 'Sem resposta');
    // Spec 018: proatividade saiu da tela; cordialidade e clareza são só informação do gerente
    [['Tempo', 'score_tempo'], ['Cordialidade', 'score_cordialidade'], ['Clareza', 'score_clareza']].forEach(([nome, k]) => {
        set('mScore' + nome, `${c[k]}/10`);
        document.getElementById('bar' + nome).style.width = `${Math.min(100, c[k] * 10)}%`; // estilo inline dinâmico: largura calculada em tempo real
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
async function mensagensDe(id) {
    if (location.protocol.startsWith('http') && !modoServidor) throw new Error('Sem conexão com o servidor');
    if (modoServidor && !window.MENSAGENS) {
        if (!conversasCache[id]) {
            const r = await fetch('/api/conversa/' + encodeURIComponent(id), { signal: AbortSignal.timeout(20000) });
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

    baixarCSV([headers.join(';'), ...rows.map(r => r.join(';'))], 'leads_analise_mr_motos.csv');
}


// ═══════════════════════════════════════════════
// LINKS (ChatGuru / SellFlux / WhatsApp)
// ═══════════════════════════════════════════════

function ehSellflux(id) {
    return /^sf_\d+$/.test(String(id || ''));
}

// Onde a conversa está: o rótulo dos botões ("Abrir no SellFlux" / "Abrir no ChatGuru")
function sistemaDaConversa(id) {
    return ehSellflux(id) ? 'SellFlux' : 'ChatGuru';
}

// A leitura do SellFlux (meta.sellflux: o 03 lê do estado do leitor; no sandbox, o servidor_sandbox --sellflux): de quando é
// e se a última falhou. Hora local do navegador.
function textoSellflux(sf) {
    if (!sf) return '';
    const hora = iso => {
        const d = new Date(iso || '');
        return isNaN(d) ? '' : d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
    };
    if (sf.falha && sf.falha.em) {
        return `não consegui consultar o SellFlux às ${hora(sf.falha.em)}` + (sf.lido_em ? ` (última leitura às ${hora(sf.lido_em)})` : '');
    }
    return sf.lido_em ? `SellFlux lido às ${hora(sf.lido_em)}` : 'SellFlux ainda não lido';
}

function getChatguruTemplate() {
    try {
        return localStorage.getItem(CHATGURU_STORAGE_KEY) || CHATGURU_URL_TEMPLATE_PADRAO;
    } catch (e) {
        return CHATGURU_URL_TEMPLATE_PADRAO;
    }
}

// Endereço da conversa no sistema de atendimento: SellFlux para "sf_<id>", ChatGuru para o resto
function chatguruUrl(id) {
    if (ehSellflux(id)) return SELLFLUX_URL_TEMPLATE_PADRAO.replace('{id}', encodeURIComponent(String(id).slice(3)));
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
            mostrarAviso('Esse link não é de uma conversa do ChatGuru. Abra uma conversa no ChatGuru e copie o endereço completo.', { tipo: 'erro' });
            return false;
        }
        const last = ids[ids.length - 1];
        const pos = tpl.lastIndexOf(last);
        tpl = tpl.slice(0, pos) + '{id}' + tpl.slice(pos + last.length);
    }
    try {
        localStorage.setItem(CHATGURU_STORAGE_KEY, tpl);
    } catch (e) {
        mostrarAviso('Este navegador não deixou guardar o link. Peça ao gerente para ajustar o link do ChatGuru do painel.', { tipo: 'erro' });
        return false;
    }
    renderTable();
    return true;
}

// Ligar pelo celular (spec 019 C): na tela de toque o botão do telefone disca (tel:); no computador ele copia o número.
// O whatsapp é o número cru do ChatGuru (com ou sem o 55); o lead do Instagram não tem telefone
const telaDeToque = () => matchMedia('(pointer: coarse)').matches;
function telUrl(c) {
    const d = String(c.whatsapp || '').replace(/\D/g, '');
    if (d.length < 10) return '';
    return 'tel:+' + (d.length <= 11 ? '55' + d : d);
}
function botaoTelefoneHTML(c) {
    if (!c.telefone) return '';
    const tel = telaDeToque() && telUrl(c);
    return tel ? `<a class="btn-action" href="${esc(tel)}" aria-label="Ligar para ${esc(c.nome)}">${ic('phone')} Ligar</a>`
        : `<button type="button" class="btn-action" data-action="copy" data-id="${esc(c.id)}">${ic('clipboard')} Telefone</button>`;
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
        if (!ehSellflux(c.id) && !getChatguruTemplate()) {
            e.preventDefault();
            if (configureChatguru()) window.open(chatguruUrl(c.id), '_blank', 'noopener');
        }
    } else if (el.dataset.action === 'copy') {
        copyText(c.telefone, el);
    } else if (el.dataset.action === 'msg') {
        copiarMensagemSugerida(c, el, 'fila');
    }
}

// aoCopiar: chamado só quando o texto foi mesmo para a área de transferência (o "copiou a mensagem sugerida")
function copyText(text, el, aoCopiar = null) {
    // O botão mostra o ícone de feito por um instante e volta como era (com o ícone dele: antes voltava só o texto).
    // Dois cliques seguidos não guardam o ícone de feito como se fosse o conteúdo do botão.
    const done = () => {
        if (el && !el.dataset.copiado) {
            el.dataset.copiado = '1';
            const antes = el.innerHTML;
            el.innerHTML = ic('check-circle');
            setTimeout(() => { el.innerHTML = antes; delete el.dataset.copiado; }, 1200);
        }
        mostrarAviso('Texto copiado.');
        if (aoCopiar) aoCopiar();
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
    document.addEventListener('click', e => {
        const b = e.target.closest('[data-vazio]');
        if (b && ACOES_VAZIO[b.dataset.vazio]) { e.stopPropagation(); ACOES_VAZIO[b.dataset.vazio](b); }
    });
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
    document.getElementById('atIrRegistro').addEventListener('click', () => {
        const alvo = document.querySelector('#atCorpo .at-registro');
        if (alvo && atEmPassos()) return irPassoAtender(atPasso + 1);   // celular: próximo passo
        if (alvo) alvo.scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
    });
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
    b.innerHTML = ic(claro ? 'moon' : 'sun');
    b.title = claro ? 'Usar tema escuro' : 'Usar tema claro';
}

// ── Atalhos da fila (spec 019 C): J e K andam pelos clientes da lista, Enter abre a ficha, R registra o que aconteceu.
// Sem animação (troca instantânea, ação de teclado frequente) e com a dica na barra da fila; na tela de toque a dica
// some (não há teclado). O cursor segue o cliente (pelo id) quando a lista é redesenhada.
let filaCursorId = null;
function linhasDaFila() {
    const corpo = document.getElementById('oppBody');
    return corpo && corpo.getClientRects().length ? [...corpo.querySelectorAll('tr[data-ficha]')] : [];
}
function marcarCursorFila(rolar = true) {
    const linhas = linhasDaFila();
    linhas.forEach(tr => {
        const atual = tr.dataset.ficha === filaCursorId;
        tr.classList.toggle('fila-atual', atual);
        if (atual) tr.setAttribute('aria-current', 'true'); else tr.removeAttribute('aria-current');
        if (atual && rolar) tr.scrollIntoView({ block: 'nearest' });
    });
}
function filaTecla(e) {
    const k = (e.key || '').toLowerCase();
    if (!['j', 'k', 'enter', 'r'].includes(k) || e.shiftKey) return false;
    if (k === 'enter' && e.target !== document.body && !e.target.matches?.('tr[data-ficha]')) return false;
    const linhas = linhasDaFila();
    if (!linhas.length) return false;
    let i = linhas.findIndex(tr => tr.dataset.ficha === filaCursorId);
    if (k === 'j' || k === 'k') {
        i = i < 0 ? 0 : Math.max(0, Math.min(linhas.length - 1, i + (k === 'j' ? 1 : -1)));
        filaCursorId = linhas[i].dataset.ficha;
        marcarCursorFila();
        e.preventDefault();
        return true;
    }
    if (i < 0) return false;
    e.preventDefault();
    if (k === 'enter') linhas[i].click();
    else abrirRetomada(linhas[i].dataset.ficha);
    return true;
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

// Comandos do Ctrl+K (spec 019 C): telas, período, Atender e tema, ao lado da busca de clientes. Sem animação (ação de
// teclado frequente). As telas saem do menu (só as que a pessoa vê), com o mesmo nome e ícone
const textoSemAcento = t => String(t || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
function comandosDaBusca() {
    const ICONE_TELA = { overview: 'home', opportunities: 'flame', leads: 'search', bottlenecks: 'pie', stock: 'package',
        products: 'moto', sellers: 'users', history: 'file-text', saude: 'shield' };
    const telas = [...document.querySelectorAll('.nav-tab')].filter(t => !t.hidden).map(t => ({
        rotulo: `Ir para ${nomeDaTela(t)}`, icone: ICONE_TELA[t.dataset.tab] || 'chevron-right',
        palavras: `tela aba abrir ${t.dataset.tab}`, fazer: () => showTab(t.dataset.tab),
    }));
    const periodo = (rotulo, dias, palavras) => ({ rotulo, icone: 'calendar', palavras: `periodo filtro data ${palavras}`,
        fazer: () => document.querySelector(`.gf-preset[data-dias="${dias}"]`)?.click() });
    const claro = document.documentElement.dataset.theme === 'light';
    return [
        { rotulo: 'Atender a fila', icone: 'play', palavras: 'atender fila proximo cliente modo atendimento', fazer: abrirAtender },
        ...telas,
        periodo('Hoje', 'hoje', 'dia hoje'),
        periodo('Últimos 7 dias', '7', 'semana 7'),
        periodo('Este mês', 'mes', 'mes mensal'),
        periodo('Tudo (sem período)', '', 'tudo todos limpar'),
        { rotulo: claro ? 'Tema escuro' : 'Tema claro', icone: claro ? 'moon' : 'sun', palavras: 'tema cor escuro claro noite dia', fazer: alternarTema },
        { rotulo: 'Atualizações e pendências', icone: 'refresh', palavras: 'atualizacao sistema dados pendencias', fazer: () => document.getElementById('btnOperacao').click() },
    ];
}

function renderBusca() {
    const q = document.getElementById('buscaInput').value.toLowerCase().trim();
    const digitos = q.replace(/\D/g, '');
    const qs = textoSemAcento(q);
    // Cada palavra digitada tem de começar uma palavra do comando ("tema" não acha "sistemas"); o rótulo pesa mais
    const palavrasDe = t => textoSemAcento(t).split(/[^a-z0-9]+/).filter(Boolean);
    const casa = (t, partes) => partes.every(p => palavrasDe(t).some(w => w.startsWith(p)));
    const partes = palavrasDe(qs);
    const comandos = comandosDaBusca().map((cmd, i) => ({ cmd, i, nota: !partes.length ? 0 : casa(cmd.rotulo, partes) ? 1 : casa(`${cmd.rotulo} ${cmd.palavras}`, partes) ? 2 : 0 }))
        .filter(x => !partes.length || x.nota).sort((a, b) => (a.nota - b.nota) || (a.i - b.i))
        .slice(0, q ? 5 : 20).map(x => ({ tipo: 'comando', ...x.cmd }));
    const clientes = !q ? [] : D.conversas.filter(c => `${c.nome} ${c.marca} ${c.modelo} ${c.cidade_lead || ''}`.toLowerCase().includes(q)
            || telefoneCasa(c.whatsapp || '', digitos))
        .sort((a, b) => (b.ultima_msg_iso || '').localeCompare(a.ultima_msg_iso || '')).slice(0, 12).map(c => ({ tipo: 'cliente', c }));
    // Com texto, o cliente vem antes (é o que se busca mais); sem texto, só os comandos
    buscaLista = [...clientes, ...comandos];
    buscaSel = 0;
    const item = (x, i) => {
        if (x.tipo === 'comando') return `<li role="option" data-i="${i}" class="busca-comando">${ic(x.icone)}<span class="busca-nome">${esc(x.rotulo)}</span></li>`;
        const c = x.c;
        const moto = [c.marca, c.modelo, c.ano].filter(v => v && v !== 'N/I').join(' ') || 'moto não identificada';
        return `<li role="option" data-i="${i}">
            <span class="busca-nome">${esc(c.nome)}</span>
            <span class="badge badge-funnel-${esc(c.funil)}">${esc(FUNNEL_LABELS[c.funil] || c.funil)}</span>
            <span class="busca-sub">${esc(moto)} • ${esc(c.telefone)} • ${esc(shortName(c.vendedor_principal))} • última ${esc(timeAgo(c.ultima_msg_iso))}</span>
        </li>`;
    };
    const grupo = (titulo, de, ate) => de < ate ? `<li class="busca-grupo" role="presentation">${titulo}</li>` + buscaLista.slice(de, ate).map((x, j) => item(x, de + j)).join('') : '';
    document.getElementById('buscaResultados').innerHTML = grupo('Clientes', 0, clientes.length)
        + grupo('Comandos', clientes.length, buscaLista.length)
        || (q ? '<li class="busca-vazio">Nenhum cliente nem comando com esse texto. Tente o nome, o telefone ou a moto.</li>' : '');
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
    const x = buscaLista[i];
    if (!x) return;
    fecharBusca();
    if (x.tipo === 'comando') return x.fazer();
    openLeadModal(x.c.id);
}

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

// Aviso rápido: o toast de interface.js (até 3, 4 s, com Desfazer quando der). O nome fica para estoque.js e gamificacao.js
function mostrarAviso(texto, opcoes) {
    return toast(texto, opcoes);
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

// Nome do vendedor para mostrar. Sem os cargos do ChatGuru e, se passar de NOME_CURTO_MAX letras, só o primeiro e o
// último nome: nomes de 31 a 44 letras quebravam tabelas e o gráfico do time (bateria de usabilidade FS1-003,
// 2026-11-04). Só para exibir: comparações usam o nome inteiro
const NOME_CURTO_MAX = 20;
function shortName(name) {
    if (!name) return '—';
    const limpo = name
        .replace('Supervisão de Vendas - ', '')
        .replace(' - Consultor de Vendas', '')
        .replace('Consultor de Vendas - ', '')
        .replace(' - Consultora de Vendas MR Motos', '')
        .replace(' Vendedor', '')
        .replace('Marcelo - Análise de Chats por IA', 'Marcelo')
        .trim();
    // Conta da equipe com o canal entre parênteses ("Equipe (app do Instagram)", do SellFlux): vale o que está dentro.
    // Primeiro e último nome cortavam no meio ("Equipe Instagram)")
    const entre = limpo.match(/\(([^)]+)\)\s*$/);
    if (entre) return entre[1].charAt(0).toUpperCase() + entre[1].slice(1);
    const partes = limpo.split(/\s+/);
    return limpo.length > NOME_CURTO_MAX && partes.length > 2 ? `${partes[0]} ${partes[partes.length - 1]}` : limpo;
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
