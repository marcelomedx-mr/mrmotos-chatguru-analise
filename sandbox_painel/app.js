/* ═══════════════════════════════════════════════
   MR Motos Dashboard — base do painel
   Tudo é calculado a partir de DASHBOARD_DATA.conversas, respeitando os filtros globais (período, vendedor, canal,
   negócio). Aqui fica o que todas as telas usam: globais e gráficos, preparo dos dados, estoque × leads, filtros,
   abertura e abas, drill-down, balões, datas e armazenamento local, tabela ordenável, links e utilitários.
   As telas saíram para arquivos próprios (spec 019, frente H), carregados logo depois deste, nesta ordem: visao.js,
   fila.js, atendimento.js, motos.js, funil.js, leads.js, ferramentas.js, atender.js e celular.js. São scripts
   clássicos no mesmo escopo global (sem módulos: o atualizar.py abre o painel por file://). O que roda na carga só
   usa o que veio antes (por isso as datas e o lerLocal ficam aqui); o resto roda depois do DOMContentLoaded (abaixo).
   Arquivo novo entra no index.html, em ARQUIVOS_DO_PAINEL (servidor.py) e em tests/fonte_do_painel.js.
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
let escopoAtual = '';   // /api/eu: "equipe" (gerente também), "carteira" ou "time" (sem vendedor e sem ser gerente)
// O servidor mandou o data.js sem as conversas (login sem vendedor e sem ser gerente, spec 019): a tela mostra só os
// números do time (resumo_loja) e o estoque, até o gerente ligar o login a um vendedor
const semConversasDaLoja = () => !!(D.acesso && D.acesso.conversas === false);
// Telas só do gerente: o gerente (mesmo ligado a um vendedor) ou quem não tem vendedor ligado (o computador da loja, sem
// servidor), menos o login "time", que antes aparecia como gerente (revisão adversarial da 019)
const gerenteNoPainel = () => ehGerenteAtual || (!vendedorAtual && escopoAtual !== 'time' && !semConversasDaLoja());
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
    aplicarSemConversas();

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

// Login sem vendedor e sem ser gerente (spec 019): só a Visão Geral (o cartão com os números do time) e o estoque. As
// telas que dependem das conversas somem do menu, da barra de baixo e do "Ir para"
const ABAS_SEM_CONVERSAS = ['overview', 'stock'];
function aplicarSemConversas() {
    const so = semConversasDaLoja();
    document.body.classList.toggle('sem-conversas', so);
    const card = document.getElementById('cardSoTime');
    if (card) card.hidden = !so;
    if (!so) return;
    const fica = aba => ABAS_SEM_CONVERSAS.includes(aba);
    document.querySelectorAll('.nav-tab').forEach(b => { if (!fica(b.dataset.tab)) b.hidden = true; });
    document.querySelectorAll('.tabbar-item').forEach(b => { if (b.dataset.tabbar !== 'mais' && !fica(b.dataset.tabbar)) b.hidden = true; });
    document.querySelectorAll('#navegacaoCompacta option').forEach(o => { if (!fica(o.value)) { o.hidden = true; o.disabled = true; } });
    // Título de seção do menu sem nenhuma tela embaixo
    document.querySelectorAll('.nav-secao').forEach(s => {
        let el = s.nextElementSibling, alguma = false;
        for (; el && !el.classList.contains('nav-secao'); el = el.nextElementSibling) alguma ||= el.classList.contains('nav-tab') && !el.hidden;
        s.hidden = !alguma;
    });
    const r = D.resumo_loja || {};
    const funil = FUNNEL_ORDER.filter(s => (r.funil || {})[s]);
    card.innerHTML = `<h3 class="section-title" id="soTimeTitulo">${ic('users')} Números do time</h3>
        <p class="intel-aviso intel-aviso-atencao">${ic('alert')} Peça ao gerente para ligar seu login a um vendedor.</p>
        <div class="intel-numeros"><div><strong class="intel-heroi">${fmt(r.conversas || 0)}</strong><small>conversas no painel</small></div>
            ${funil.map(s => `<div><strong>${fmt(r.funil[s])}</strong><small>${esc(FUNNEL_LABELS[s])}</small></div>`).join('')}</div>`;
}

function showTab(name) {
    if (semConversasDaLoja() && !ABAS_SEM_CONVERSAS.includes(name)) name = 'overview';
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
// DATAS E ARMAZENAMENTO LOCAL (usados já na carga: retomadas, vendas e metas guardadas e o dia de hoje)
// ═══════════════════════════════════════════════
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
