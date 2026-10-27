// Aba Estoque: o que a loja tem para oferecer agora, com foto, e o que pede ação no site.
// Os dados são os de D.estoque, montados pela central de estoque (site + sistema de Dossiê/RevendaMais) e
// atualizados ao vivo por buscarEstoque() quando o painel roda pelo servidor. As listas e funções usadas
// aqui (ESTOQUE, SAIDAS, kpi, renderDataTable, drillTo, copyText...) são as do app.js.

const EST_POR_PAGINA = 24;
let estPagina = 1;
let estArquivoDias = 30;
let estInteressados = new Map();   // link do anúncio → clientes do filtro interessados nela
let estLinhas = [];                // as conversas do filtro, para as contagens por moto

// Só o site da loja vira link ou foto: nada que venha de fora aponta a página para outro endereço
const SITE_LOJA = 'https://mrmotos.com.br/';
function linkDoSite(url) { return typeof url === 'string' && url.startsWith(SITE_LOJA) ? url : '#'; }
function fotoDoSite(url) { return typeof url === 'string' && url.startsWith(SITE_LOJA) ? url : ''; }

// ── Procura no site: visitas, cliques no WhatsApp e simulações de cada anúncio (/api/visitas-site) ──
// Só contagens por anúncio, sem dado de cliente. A chave é o endereço do anúncio (/motos/<slug>/).
// Sem a rota (servidor sem a senha do site, ou painel aberto como arquivo) a aba segue como antes.
const VISITAS_MUITAS = 20;   // visitas em 7 dias a partir das quais "vista e ninguém chamou" chama atenção
// "Pouco vista" só compara quando o site já tem movimento: média de 10+ visitas por moto na semana.
// Pouco vista = até 20% dessa média, com 7+ dias no site. Antes disso (site novo) nenhuma recebe o selo.
const VISITAS_MEDIA_MINIMA = 10;
const VISITAS_FRACAO_POUCA = 0.2;
let VISITAS_SITE = null;     // {lido_em, motos: {slug: {visitas7d, whatsapp7d, ...}}, erro}
let ultimaBuscaVisitas = 0;

function slugDoAnuncio(url) {
    const m = /\/(?:motos|produtos)\/([a-z0-9-]{1,150})\/?(?:[?#].*)?$/.exec(url || '');
    return m ? m[1] : null;
}

// null = ainda sem leitura do site; anúncio sem nenhum registro conta como zero
function visitasDa(it) {
    if (!VISITAS_SITE || !VISITAS_SITE.motos) return null;
    const s = slugDoAnuncio(it.url);
    if (!s) return null;
    return VISITAS_SITE.motos[s] || { visitas7d: 0, whatsapp7d: 0, simulacoes7d: 0, visitas30d: 0, whatsapp30d: 0, simulacoes30d: 0, conversao30d: 0 };
}

// Muito vista no site e ninguém chamou (nem no WhatsApp do anúncio, nem no filtro): preço, fotos ou texto
function vistaSemContato(it) {
    const v = visitasDa(it);
    return !!v && v.visitas7d >= VISITAS_MUITAS && !v.whatsapp7d && !estInteressados.get(it.url);
}

function mediaVisitasSemana() {
    if (!VISITAS_SITE || !ESTOQUE.length) return 0;
    return ESTOQUE.reduce((soma, it) => soma + ((visitasDa(it) || {}).visitas7d || 0), 0) / ESTOQUE.length;
}

function poucoVista(it) {
    const v = visitasDa(it), media = mediaVisitasSemana();
    return !!v && media >= VISITAS_MEDIA_MINIMA && v.visitas7d <= media * VISITAS_FRACAO_POUCA && (diasNoSite(it) ?? 0) >= 7;
}

async function buscarVisitasSite() {
    if (!location.protocol.startsWith('http') || Date.now() - ultimaBuscaVisitas < 5 * 60000) return;
    ultimaBuscaVisitas = Date.now();
    try {
        const r = await fetch('/api/visitas-site', { signal: AbortSignal.timeout(20000) });
        if (!r.ok) return;
        VISITAS_SITE = await r.json();
    } catch (e) { return; }
    if (document.getElementById('estGrade')) {
        renderFonteEstoque();
        desenharGradeEstoque();
    }
}

function linhaVisitas(it) {
    const v = visitasDa(it);
    if (!v) return '';
    const plural = (n, um, varios) => `${fmt(n)} ${n === 1 ? um : varios}`;
    const titulo = `Últimos 30 dias no site: ${plural(v.visitas30d, 'visita', 'visitas')}, ${plural(v.whatsapp30d, 'clique', 'cliques')} no WhatsApp`
        + `, ${plural(v.simulacoes30d, 'simulação', 'simulações')}${v.visitas30d ? ` (${String(v.conversao30d).replace('.', ',')}% chamaram no WhatsApp)` : ''}.`
        + ' Cada visitante conta uma vez por dia.';
    const partes = [plural(v.visitas7d, 'visita', 'visitas')];
    if (v.whatsapp7d) partes.push(`${fmt(v.whatsapp7d)} WhatsApp`);
    if (v.simulacoes7d) partes.push(plural(v.simulacoes7d, 'simulação', 'simulações'));
    return `<p class="estoque-visitas" title="${esc(titulo)}">${ic('globe')} ${esc(partes.join(' • '))} <span class="estoque-visitas-periodo">(site, 7 dias)</span></p>`;
}

function dossieAprovado(it) {
    return !!(it.dossie && it.dossie.estado === 'aprovado' && /^[a-z0-9-]+$/.test(it.slug || ''));
}

// O PDF aprovado, aberto numa aba do navegador (dali dá para ver, baixar ou compartilhar). O servidor confere
// na hora se o dossiê continua aprovado e íntegro; se não, a aba mostra o motivo em vez do arquivo
function linkDossiePdf(it) {
    return `/api/dossie/${encodeURIComponent(it.slug)}/pdf?abrir=1`;
}

// A moto no painel do Dossiê (revisar, editar, aprovar). O servidor só manda o endereço quando o painel do
// Dossiê está no ar e é alcançável de onde este painel foi aberto (ele atende no computador da loja)
function linkPainelDossie(it) {
    const painel = (D.estoque || {}).painel_dossie;
    if (!painel || !painel.no_ar || !/^https?:\/\//.test(painel.url || '') || !/^[a-z0-9-]+$/.test(it.slug || '')) return '';
    return `${painel.url}/#/moto/${encodeURIComponent(it.slug)}`;
}

// A moto do interesse do cliente com dossiê pronto para baixar (o download depende do servidor do painel)
function dossieDoLead(c) {
    return (estoqueAoVivo && c._estoque.find(dossieAprovado)) || null;
}

// No "Atender esta fila": o PDF fica a um clique; a mensagem sugerida logo abaixo já apresenta o dossiê
function dossieNoAtendimento(c) {
    const it = dossieDoLead(c);
    return it ? `<div class="at-dossie"><span>${ic('file-text')} Dossiê aprovado da ${esc(it.nome)}</span>
        <a class="btn-action" href="${esc(linkDossiePdf(it))}" target="_blank" rel="noopener">Abrir PDF</a></div>` : '';
}

// Cliente que ainda pode comprar: sem compra nem desistência declarada, conversa nos últimos 120 dias
// (a mesma régua de "chegou a moto que procuravam"); quem quer vender a moto dele para a loja não entra
function interessadoEmMoto(c) {
    return !c._fechado && !c._venda && c.tipo_negocio !== 'venda_para_loja' && c.tipo_negocio !== 'consignacao'
        && c.gargalo_cod !== 'COMPROU_OUTRO_LUGAR' && c.gargalo_cod !== 'SEM_INTERESSE'
        && c._diasParado != null && c._diasParado <= 120;
}

// Botões do dossiê de uma moto: no card da aba Estoque e na ficha do lead
function acoesDossie(it) {
    if (!it.dossie) return '';
    if (!dossieAprovado(it)) return '<div class="estoque-acoes"><span class="estoque-dossie-estado">Dossiê em revisão, ainda não aprovado para envio</span></div>';
    const baixar = estoqueAoVivo
        ? `<a class="btn-action" href="${esc(linkDossiePdf(it))}" target="_blank" rel="noopener" title="Abre o PDF aprovado numa aba: dali dá para baixar ou compartilhar">${ic('file-text')} Abrir dossiê</a>`
        : '<span class="estoque-dossie-estado">' + ic('file-text') + ' Dossiê aprovado. O arquivo abre pelo servidor do painel.</span>';
    const copiar = it.dossie.mensagem
        ? `<button type="button" class="btn-action" data-est-acao="copiar" data-slug="${esc(it.slug)}" title="Texto pronto para mandar junto com o PDF">Copiar mensagem</button>` : '';
    // O PDF e a mensagem levam o preço aprovado; se o site já mostra outro, o vendedor precisa saber antes de enviar
    const outroPreco = it.dossie.preco && it.preco && Math.round(it.dossie.preco) !== Math.round(it.preco)
        ? `<span class="estoque-dossie-aviso">${ic('alert')} O dossiê traz R$ ${fmt(Math.round(it.dossie.preco))} e o site, R$ ${fmt(Math.round(it.preco))}. Confirme o preço antes de enviar.</span>` : '';
    return `<div class="estoque-acoes">${baixar}${copiar}${outroPreco}</div>`;
}

let drawerContext = null;

function garantirEstilosDrawer() {
    if (typeof document === 'undefined' || document.getElementById('estoqueDrawerStyles')) return;
    const style = document.createElement('style');
    style.id = 'estoqueDrawerStyles';
    style.textContent = `
        .stock-drawer-header {
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            padding: 16px 20px 12px;
            border-bottom: 1px solid var(--border-color);
            background: var(--bg-card);
        }
        .stock-drawer-header h3 {
            margin: 4px 0 0;
            font-size: var(--fs-xl);
            font-weight: 700;
            color: var(--text-primary);
            line-height: 1.3;
        }
        .stock-drawer-sub {
            padding: 12px 20px;
            background: var(--bg-secondary, rgba(255,255,255,0.02));
            border-bottom: 1px solid var(--border-color);
        }
        .stock-drawer-body {
            flex: 1;
            overflow-y: auto;
            padding: 16px 20px 24px;
            display: flex;
            flex-direction: column;
            gap: 16px;
        }
        .radar-sub-wrapper {
            display: flex;
            flex-direction: column;
            gap: 8px;
        }
        .radar-moto-header {
            display: flex;
            gap: 12px;
            align-items: center;
        }
        .radar-moto-thumb {
            width: 64px;
            height: 48px;
            border-radius: var(--radius-sm);
            object-fit: cover;
            background: var(--bg-input);
            border: 1px solid var(--border-color);
            flex-shrink: 0;
        }
        .radar-moto-info {
            flex: 1;
            min-width: 0;
        }
        .radar-moto-preco {
            font-size: var(--fs-xl);
            font-weight: 800;
            color: var(--accent-primary, #0a84ff);
            display: flex;
            align-items: center;
            gap: 8px;
            flex-wrap: wrap;
        }
        .radar-moto-reducao {
            font-size: var(--fs-sm);
            font-weight: 600;
            color: #ff453a;
            background: rgba(255,69,58, 0.12);
            padding: 2px 6px;
            border-radius: var(--radius-sm);
        }
        .radar-moto-dias {
            font-size: var(--fs-xs);
            color: var(--text-muted);
            margin-top: 2px;
        }
        .radar-atender-todos-btn {
            width: 100%;
            padding: 9px 14px;
            font-weight: 600;
            font-size: var(--fs-md);
            border-radius: var(--radius-sm);
            display: flex;
            align-items: center;
            justify-content: center;
            gap: 8px;
            cursor: pointer;
        }
        .radar-cluster {
            display: flex;
            flex-direction: column;
            gap: 10px;
        }
        .radar-cluster-badge {
            font-size: var(--fs-sm);
            font-weight: 700;
            padding: 4px 10px;
            border-radius: var(--radius-sm);
            display: inline-flex;
            align-items: center;
            align-self: flex-start;
        }
        .badge-falta {
            background: rgba(255,69,58, 0.15);
            color: #ff453a;
            border: 1px solid rgba(255,69,58, 0.3);
        }
        .badge-preco {
            background: rgba(255,204,0, 0.15);
            color: #ffcc00;
            border: 1px solid rgba(255,204,0, 0.3);
        }
        .badge-direto {
            background: rgba(10,132,255, 0.15);
            color: #409cff;
            border: 1px solid rgba(10,132,255, 0.3);
        }
        .badge-categoria {
            background: rgba(90, 200, 250, 0.15);
            color: #5ac8fa;
            border: 1px solid rgba(90, 200, 250, 0.3);
        }
        .radar-lead-card {
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: var(--radius-md);
            padding: 10px 12px;
            display: flex;
            flex-direction: column;
            gap: 6px;
            transition: border-color 0.15s ease, box-shadow 0.15s ease;
        }
        .radar-lead-card:hover {
            border-color: var(--accent-primary, #0a84ff);
            box-shadow: 0 2px 8px rgba(0,0,0,0.12);
        }
        .radar-lead-top {
            display: flex;
            justify-content: space-between;
            align-items: baseline;
            gap: 8px;
        }
        .radar-lead-nome {
            font-weight: 700;
            font-size: var(--fs-md);
            color: var(--text-primary);
        }
        .radar-lead-vendedor {
            font-size: var(--fs-xs);
            color: var(--text-muted);
        }
        .radar-lead-meta {
            display: flex;
            flex-wrap: wrap;
            gap: 5px;
            font-size: var(--fs-xs);
        }
        .radar-lead-actions {
            display: flex;
            flex-wrap: wrap;
            gap: 6px;
            margin-top: 4px;
            padding-top: 6px;
            border-top: 1px solid var(--border-color);
        }
        .btn-success {
            background: #30d158;
            color: #fff;
            border-color: #248a3d;
        }
        .btn-success:hover {
            background: #248a3d;
        }
    `;
    document.head.appendChild(style);
}

function fecharDrawerCampanha() {
    const backdrop = document.getElementById('drawerCampanhaBackdrop');
    const drawer = document.getElementById('drawerCampanhaEstoque');
    if (drawer) drawer.classList.remove('open', 'active');
    if (backdrop) {
        backdrop.classList.remove('open', 'active');
        setTimeout(() => {
            if (!drawer?.classList.contains('open')) backdrop.hidden = true;
        }, 250);
    }
    document.body.style.overflow = '';
}
window.fecharDrawerCampanha = fecharDrawerCampanha;

function abrirDrawerCampanha(opcoes = {}) {
    garantirEstilosDrawer();
    const backdrop = document.getElementById('drawerCampanhaBackdrop');
    const drawer = document.getElementById('drawerCampanhaEstoque');
    if (!drawer || !backdrop) {
        if (typeof opcoes.onFallback === 'function') opcoes.onFallback();
        return;
    }

    const tagEl = document.getElementById('drawerCampanhaTag');
    const tituloEl = document.getElementById('drawerCampanhaTitulo');
    const subEl = document.getElementById('drawerCampanhaSub');
    const bodyEl = document.getElementById('drawerCampanhaBody');

    if (tagEl) {
        tagEl.textContent = opcoes.tag || 'Radar Comercial';
        tagEl.className = 'badge ' + (opcoes.tagClass || 'badge-primary');
    }
    if (tituloEl) {
        tituloEl.textContent = opcoes.titulo || 'Compradores Compatíveis';
    }
    if (subEl) {
        if (opcoes.subHtml != null) {
            subEl.innerHTML = opcoes.subHtml;
            subEl.hidden = false;
        } else if (opcoes.sub) {
            subEl.textContent = opcoes.sub;
            subEl.hidden = false;
        } else {
            subEl.innerHTML = '';
            subEl.hidden = true;
        }
    }
    if (bodyEl) {
        bodyEl.innerHTML = opcoes.bodyHtml || '';
    }

    backdrop.hidden = false;
    requestAnimationFrame(() => {
        backdrop.classList.add('open', 'active');
        drawer.classList.add('open', 'active');
    });
    document.body.style.overflow = 'hidden';
}
window.abrirDrawerCampanha = window.abrirDrawerCampanha || abrirDrawerCampanha;

function dispararAtendimentoEspecifico(ids, titulo) {
    if (typeof window.atenderListaEspecifica === 'function' && window.atenderListaEspecifica !== dispararAtendimentoEspecifico) {
        window.atenderListaEspecifica(ids, titulo);
    } else {
        fecharDrawerCampanha();
        if (typeof drillTo === 'function') {
            drillTo(titulo || 'atendimento específico', c => ids.includes(c.id));
        }
    }
}
if (typeof window.atenderListaEspecifica !== 'function') {
    window.atenderListaEspecifica = dispararAtendimentoEspecifico;
}

function clustersCompradoresMoto(it) {
    const fonte = (estLinhas && estLinhas.length) ? estLinhas : (typeof filaRows === 'function' ? filaRows() : (window.D?.conversas || []));
    const ativos = fonte.filter(interessadoEmMoto);

    const perderamFalta = [];
    const precoReduzido = [];
    const interessadosDiretos = [];
    const matchCategoria = [];

    const temReducao = typeof reducaoPreco === 'function' && reducaoPreco(it) > 0;
    const catMoto = it._categoria || it.categoria || null;
    const directIds = new Set();

    ativos.forEach(c => {
        const temEssaMoto = Array.isArray(c._estoque) && c._estoque.some(x => x.url === it.url);
        if (temEssaMoto) {
            directIds.add(c.id);
            if (c.gargalo_cod === 'SEM_ESTOQUE') {
                perderamFalta.push(c);
            } else if (temReducao && (c.gargalo_cod === 'PRECO_ALTO' || c.gargalo_cod === 'PARCELA_ALTA' || c.objecao === 'preco' || c.objecao === 'parcela')) {
                precoReduzido.push(c);
            } else {
                interessadosDiretos.push(c);
            }
        }
    });

    if (catMoto) {
        const candidatosCat = ativos.filter(c => {
            if (directIds.has(c.id)) return false;
            if (Array.isArray(c._estoque) && c._estoque.some(x => x.url === it.url)) return false;
            if (c.categoria !== catMoto) return false;
            const orc = c.criterios && c.criterios.orcamento_max;
            if (orc && it.preco) {
                return it.preco <= orc * 1.15;
            }
            return true;
        });
        candidatosCat.sort((a, b) => (b.ultima_msg_iso || '').localeCompare(a.ultima_msg_iso || ''));
        matchCategoria.push(...candidatosCat.slice(0, 5));
    }

    const todosIds = [...new Set([...perderamFalta, ...precoReduzido, ...interessadosDiretos, ...matchCategoria].map(c => c.id))];

    return {
        perderamFalta,
        precoReduzido,
        interessadosDiretos,
        matchCategoria,
        todosIds,
        total: todosIds.length
    };
}

function gerarPitchLead(c, it, clusterKey) {
    const nomeLead = (c.primeiro_nome || (c.nome || '').split(' ')[0] || '').trim();
    const precoFmt = it.preco ? `R$ ${fmt(Math.round(it.preco))}` : 'ótimo preço';

    if (clusterKey === 'perderamFalta') {
        return `Olá ${nomeLead}! Você tinha procurado a ${it.nome} com a gente e na época não tínhamos ela disponível. Acabou de entrar uma unidade em nosso estoque por ${precoFmt}! Quer que eu te envie fotos e detalhes dela?`;
    }
    if (clusterKey === 'precoReduzido') {
        const reducao = typeof reducaoPreco === 'function' ? reducaoPreco(it) : 0;
        const reducaoFmt = reducao > 0 ? ` de R$ ${fmt(Math.round(reducao))}` : '';
        return `Olá ${nomeLead}! Ótima notícia sobre a ${it.nome} que conversamos: ela acabou de ter uma redução de preço${reducaoFmt}, saindo agora por ${precoFmt}! Vamos aproveitar?`;
    }
    if (clusterKey === 'matchCategoria') {
        const cat = it._categoria || c.categoria || '';
        return `Olá ${nomeLead}! Como você busca uma moto${cat ? ` na categoria ${cat}` : ' desse perfil'}, temos uma oportunidade incrível aqui na loja: a ${it.nome} por ${precoFmt}. Gostaria de ver as fotos e detalhes?`;
    }
    if (it.dossie?.mensagem) {
        return it.dossie.mensagem;
    }
    return `Olá ${nomeLead}! A ${it.nome} que você estava olhando está disponível aqui na MR Motos por ${precoFmt}. Gostaria de ver mais fotos ou agendar uma visita?`;
}

function abrirRadarCompradoresMoto(it) {
    if (!it) return;
    const clusters = clustersCompradoresMoto(it);
    const { perderamFalta, precoReduzido, interessadosDiretos, matchCategoria, todosIds } = clusters;

    if (!document.getElementById('drawerCampanhaEstoque') && typeof window.abrirDrawerCampanha !== 'function') {
        drillTo(`interessados em ${it.nome}`, c => interessadoEmMoto(c) && c._estoque.some(x => x.url === it.url));
        return;
    }

    drawerContext = { tipo: 'radar', it, clusters, todosIds };

    const foto = fotoDoSite(it.imagem);
    const reducao = typeof reducaoPreco === 'function' ? reducaoPreco(it) : 0;
    const dLoja = typeof diasNaLoja === 'function' ? diasNaLoja(it) : null;

    const subHtml = `
        <div class="radar-sub-wrapper">
            <div class="radar-moto-header">
                ${foto ? `<img src="${esc(foto)}" class="radar-moto-thumb" alt="">` : ''}
                <div class="radar-moto-info">
                    <div class="radar-moto-preco">
                        <span>${it.preco ? 'R$ ' + fmt(Math.round(it.preco)) : 'Preço sob consulta'}</span>
                        ${reducao ? `<span class="radar-moto-reducao">▼ R$ ${fmt(Math.round(reducao))}</span>` : ''}
                    </div>
                    <div class="radar-moto-dias">
                        ${dLoja != null ? `${dLoja} dia(s) em estoque` : ''}
                        ${it.km != null ? ` • ${fmt(it.km)} km` : ''}
                        ${it.cor ? ` • ${esc(it.cor)}` : ''}
                    </div>
                </div>
            </div>
            ${todosIds.length ? `
                <button type="button" class="btn-action btn-primary radar-atender-todos-btn" data-radar-atender="1">
                    ▶ Atender Todos da Moto (${fmt(todosIds.length)})
                </button>
            ` : ''}
        </div>`;

    function renderClusterLeads(lista, clusterKey, badgeClass, badgeLabel) {
        if (!lista.length) return '';
        return `
            <div class="radar-cluster">
                <div class="radar-cluster-badge ${badgeClass}">${badgeLabel} (${lista.length})</div>
                ${lista.map(c => {
                    const vendedor = c.vendedor_principal ? (typeof shortName === 'function' ? shortName(c.vendedor_principal) : c.vendedor_principal) : 'Sem vendedor';
                    const etapa = c.etapa || c.funil || 'Em aberto';
                    const orcInfo = c.criterios?.orcamento_max ? `Máx: R$ ${fmt(Math.round(c.criterios.orcamento_max))}` : '';
                    const trocaInfo = c.moto_cliente?.modelo ? `Troca: ${esc(c.moto_cliente.modelo)}` : '';
                    const urlGuru = typeof chatguruUrl === 'function' ? chatguruUrl(c.id) : null;
                    return `
                        <div class="radar-lead-card">
                            <div class="radar-lead-top">
                                <strong class="radar-lead-nome">${esc(c.nome)}</strong>
                                <span class="radar-lead-vendedor">${esc(vendedor)}</span>
                            </div>
                            <div class="radar-lead-meta">
                                <span class="tag-mini">${esc(etapa)}</span>
                                ${orcInfo ? `<span class="tag-mini">${orcInfo}</span>` : ''}
                                ${trocaInfo ? `<span class="tag-mini">${trocaInfo}</span>` : ''}
                            </div>
                            <div class="radar-lead-actions">
                                ${urlGuru ? `<a class="btn-action" href="${esc(urlGuru)}" target="_blank" rel="noopener">${ic('message')} ChatGuru</a>` : ''}
                                <button type="button" class="btn-action" data-pitch-cluster="${clusterKey}" data-pitch-lead="${esc(c.id)}">${ic('clipboard')} Copiar Pitch</button>
                                <button type="button" class="btn-action" data-ficha="${esc(c.id)}">${ic('file-text')} Ficha</button>
                            </div>
                        </div>`;
                }).join('')}
            </div>`;
    }

    let clustersHtml = [
        renderClusterLeads(perderamFalta, 'perderamFalta', 'badge-falta', 'Desistiu por falta — agora temos!'),
        renderClusterLeads(precoReduzido, 'precoReduzido', 'badge-preco', `Achou caro — baixou R$ ${fmt(Math.round(reducao))}!`),
        renderClusterLeads(interessadosDiretos, 'interessadosDiretos', 'badge-direto', 'Pediu este modelo'),
        renderClusterLeads(matchCategoria, 'matchCategoria', 'badge-categoria', 'Match de Categoria/Orçamento')
    ].filter(Boolean).join('');

    if (!clustersHtml) {
        clustersHtml = '<p class="empty" style="padding: 32px 16px; text-align: center;">Nenhum lead com perfil ativo para este modelo no momento.</p>';
    }

    abrirDrawerCampanha({
        tag: 'Radar Comercial',
        tagClass: 'badge-primary',
        titulo: it.nome,
        subHtml,
        bodyHtml: clustersHtml,
        onFallback: () => drillTo(`interessados em ${it.nome}`, c => interessadoEmMoto(c) && c._estoque.some(x => x.url === it.url))
    });
}

function abrirPreVendaFaltamNoSite(l) {
    const clientes = estLinhas.filter(c => esperaSemAnuncio(c) && c._semAnuncio.some(x => x.nome === l.v.nome && x.entrada === l.v.entrada));
    const ids = clientes.map(c => c.id);
    const motoNome = l.v.nome || l.moto;

    if (!document.getElementById('drawerCampanhaEstoque') && typeof window.abrirDrawerCampanha !== 'function') {
        drillTo(`esperando ${motoNome}, que já está na loja sem anúncio`, c => esperaSemAnuncio(c) && c._semAnuncio.some(x => x.nome === l.v.nome && x.entrada === l.v.entrada));
        return;
    }

    drawerContext = { tipo: 'prevenda', l, clientes, ids, motoNome };

    const detalhes = [l.ano && `Ano ${l.ano}`, l.cor && `Cor ${l.cor}`, l.km != null && `${fmt(l.km)} km`].filter(Boolean).join(' • ');
    const subHtml = `
        <div class="radar-sub-wrapper">
            <div style="font-size: var(--fs-md); line-height: 1.4; margin-bottom: 6px;">
                <strong>Entrou no estoque:</strong> ${formatDia(l.entrada)} (RevendaMais)<br>
                ${detalhes ? `<span class="cell-sub">${esc(detalhes)}</span>` : ''}
            </div>
            <div style="display: flex; gap: 8px; flex-wrap: wrap;">
                <button type="button" class="btn-action btn-primary radar-atender-todos-btn" data-prevenda-atender="1" style="flex: 1; min-width: 200px;">
                    ▶ Atender Fila de Pré-Venda (${fmt(clientes.length)})
                </button>
                <button type="button" class="btn-action" data-prevenda-copiar-geral="1" title="Copiar pitch padrão de pré-venda">
                    ${ic('clipboard')} Copiar Pitch Geral
                </button>
            </div>
        </div>`;

    const bodyHtml = `
        <div class="radar-cluster">
            <div class="radar-cluster-badge badge-preco">${ic('zap')} Clientes esperando este modelo antes do anúncio (${fmt(clientes.length)})</div>
            ${clientes.map(c => {
                const vendedor = c.vendedor_principal ? (typeof shortName === 'function' ? shortName(c.vendedor_principal) : c.vendedor_principal) : 'Sem vendedor';
                const diasSemContato = c._diasParado != null ? `${c._diasParado}d sem contato` : '';
                const etapa = c.etapa || c.funil || 'Em aberto';
                const urlGuru = typeof chatguruUrl === 'function' ? chatguruUrl(c.id) : null;
                const orcInfo = c.criterios?.orcamento_max ? `Máx: R$ ${fmt(Math.round(c.criterios.orcamento_max))}` : '';
                const trocaInfo = c.moto_cliente?.modelo ? `Troca: ${esc(c.moto_cliente.modelo)}` : '';
                return `
                    <div class="radar-lead-card">
                        <div class="radar-lead-top">
                            <strong class="radar-lead-nome">${esc(c.nome)}</strong>
                            <span class="radar-lead-vendedor">${esc(vendedor)}</span>
                        </div>
                        <div class="radar-lead-meta">
                            <span class="tag-mini">${esc(etapa)}</span>
                            ${diasSemContato ? `<span class="tag-mini">${ic('timer')} ${diasSemContato}</span>` : ''}
                            ${orcInfo ? `<span class="tag-mini">${orcInfo}</span>` : ''}
                            ${trocaInfo ? `<span class="tag-mini">${trocaInfo}</span>` : ''}
                        </div>
                        <div class="radar-lead-actions">
                            ${urlGuru ? `<a class="btn-action" href="${esc(urlGuru)}" target="_blank" rel="noopener">${ic('message')} ChatGuru</a>` : ''}
                            <button type="button" class="btn-action" data-prevenda-copiar-lead="${esc(c.id)}">${ic('clipboard')} Copiar Mensagem</button>
                            <button type="button" class="btn-action" data-ficha="${esc(c.id)}">${ic('file-text')} Ficha</button>
                        </div>
                    </div>`;
            }).join('')}
        </div>`;

    abrirDrawerCampanha({
        tag: 'Pré-Venda VIP',
        tagClass: 'badge-warning',
        titulo: motoNome,
        subHtml,
        bodyHtml,
        onFallback: () => drillTo(`esperando ${motoNome}, que já está na loja sem anúncio`, c => esperaSemAnuncio(c) && c._semAnuncio.some(x => x.nome === l.v.nome && x.entrada === l.v.entrada))
    });
}

function abrirConciliacaoVenda(v) {
    if (!document.getElementById('drawerCampanhaEstoque') && typeof window.abrirDrawerCampanha !== 'function') {
        drillTo(`possíveis compradores da ${v.nome} vendida em ${formatDia(v.data)}`, c => v._candidatos.includes(c));
        return;
    }

    drawerContext = { tipo: 'conciliacao', v };

    const subHtml = `
        <div class="radar-sub-wrapper">
            <div style="font-size: var(--fs-md); line-height: 1.4;">
                <strong>Venda lançada no RevendaMais:</strong> ${formatDia(v.data)}<br>
                <span class="cell-sub">Identificamos ${v._candidatos.length} conversa(s) compatíveis com este modelo. Confirme abaixo quem comprou para conciliar no painel em 1 clique:</span>
            </div>
        </div>`;

    const bodyHtml = `
        <div class="radar-cluster">
            <div class="radar-cluster-badge badge-direto">${ic('search')} Possíveis Compradores no WhatsApp (${fmt(v._candidatos.length)})</div>
            ${v._candidatos.map(cand => {
                const vendedor = cand.vendedor_principal ? (typeof shortName === 'function' ? shortName(cand.vendedor_principal) : cand.vendedor_principal) : 'Sem vendedor';
                const etapa = cand.etapa || cand.funil || '—';
                const gargalo = cand.gargalo || cand.gargalo_cod || '';
                const dataMsg = cand.ultima_msg_iso ? formatDia(cand.ultima_msg_iso.slice(0, 10)) : '';
                const urlGuru = typeof chatguruUrl === 'function' ? chatguruUrl(cand.id) : null;
                return `
                    <div class="radar-lead-card">
                        <div class="radar-lead-top">
                            <strong class="radar-lead-nome">${esc(cand.nome)}</strong>
                            <span class="radar-lead-vendedor">${esc(vendedor)}</span>
                        </div>
                        <div class="radar-lead-meta">
                            <span class="tag-mini">${esc(etapa)}</span>
                            ${gargalo ? `<span class="tag-mini tag-conferir">${esc(gargalo)}</span>` : ''}
                            ${dataMsg ? `<span class="tag-mini">Última msg: ${dataMsg}</span>` : ''}
                        </div>
                        <div class="radar-lead-actions" style="margin-top: 6px;">
                            <button type="button" class="btn-action btn-success" data-conciliar-venda="${esc(cand.id)}" style="font-weight: 700;">
                                ${ic('check-circle')} Confirmar que foi este cliente
                            </button>
                            ${urlGuru ? `<a class="btn-action" href="${esc(urlGuru)}" target="_blank" rel="noopener">${ic('message')} ChatGuru</a>` : ''}
                            <button type="button" class="btn-action" data-ficha="${esc(cand.id)}">${ic('file-text')} Abrir Ficha</button>
                        </div>
                    </div>`;
            }).join('')}
        </div>`;

    abrirDrawerCampanha({
        tag: 'Conciliação 1-Clique',
        tagClass: 'badge-success',
        titulo: v.nome,
        subHtml,
        bodyHtml,
        onFallback: () => drillTo(`possíveis compradores da ${v.nome} vendida em ${formatDia(v.data)}`, c => v._candidatos.includes(c))
    });
}

function onDrawerClick(e) {
    if (e.target.closest('#btnFecharDrawerCampanha')) {
        fecharDrawerCampanha();
        return;
    }

    if (e.target.closest('[data-radar-atender]')) {
        if (drawerContext?.tipo === 'radar' && drawerContext.todosIds?.length) {
            dispararAtendimentoEspecifico(drawerContext.todosIds, `Compradores: ${drawerContext.it.nome}`);
        }
        return;
    }

    if (e.target.closest('[data-pitch-lead]')) {
        const btn = e.target.closest('[data-pitch-lead]');
        const leadId = btn.dataset.pitchLead;
        const clusterKey = btn.dataset.pitchCluster;
        const c = (estLinhas && estLinhas.find(x => x.id === leadId)) || (typeof filaRows === 'function' ? filaRows().find(x => x.id === leadId) : null);
        if (c && drawerContext?.it) {
            const pitch = gerarPitchLead(c, drawerContext.it, clusterKey);
            copyText(pitch, btn);
        }
        return;
    }

    if (e.target.closest('[data-prevenda-atender]')) {
        if (drawerContext?.tipo === 'prevenda' && drawerContext.ids?.length) {
            dispararAtendimentoEspecifico(drawerContext.ids, `Pré-Venda VIP: ${drawerContext.motoNome}`);
        }
        return;
    }

    if (e.target.closest('[data-prevenda-copiar-geral]')) {
        const btn = e.target.closest('[data-prevenda-copiar-geral]');
        if (drawerContext?.tipo === 'prevenda') {
            const l = drawerContext.l;
            const pitch = `Olá! Chegou aqui na loja uma ${l.v.nome}${l.ano ? ` (${l.ano})` : ''}${l.cor ? ` cor ${l.cor}` : ''} e ainda nem subiu pro site! Como você estava procurando esse modelo, te avisei primeiro. Tem interesse em ver?`;
            copyText(pitch, btn);
        }
        return;
    }

    if (e.target.closest('[data-prevenda-copiar-lead]')) {
        const btn = e.target.closest('[data-prevenda-copiar-lead]');
        const leadId = btn.dataset.prevendaCopiarLead;
        const c = estLinhas && estLinhas.find(x => x.id === leadId);
        if (c && drawerContext?.l) {
            const l = drawerContext.l;
            const nomeLead = (c.primeiro_nome || (c.nome || '').split(' ')[0] || '').trim();
            const pitch = `Olá ${nomeLead}! Chegou aqui na loja uma ${l.v.nome} e ainda nem subiu pro site! Lembrei de você que procurava esse modelo. Quer ver as fotos antes de publicarmos?`;
            copyText(pitch, btn);
        }
        return;
    }

    if (e.target.closest('[data-conciliar-venda]')) {
        const btn = e.target.closest('[data-conciliar-venda]');
        const candId = btn.dataset.conciliarVenda;
        if (drawerContext?.tipo === 'conciliacao') {
            const v = drawerContext.v;
            const cand = v._candidatos.find(c => c.id === candId);
            if (cand) {
                btn.disabled = true;
                btn.textContent = 'Confirmando…';
                (async () => {
                    try {
                        await gravarVenda(cand, {
                            status: 'confirmada',
                            moto: v.nome,
                            valor: null,
                            data: v.data,
                            vendedor: cand.vendedor_principal
                        });
                        if (typeof aoMudarRegistros === 'function') aoMudarRegistros();
                        fecharDrawerCampanha();
                        if (typeof mostrarAviso === 'function') mostrarAviso(`Venda de ${v.nome} confirmada para ${cand.nome}!`);
                    } catch (err) {
                        btn.disabled = false;
                        btn.textContent = 'Confirmar que foi este cliente';
                        if (typeof mostrarAviso === 'function') mostrarAviso('Erro ao confirmar venda: ' + (err.message || err));
                    }
                })();
            }
        }
        return;
    }
}

function initDrawerCampanha() {
    garantirEstilosDrawer();
    const btnFechar = document.getElementById('btnFecharDrawerCampanha');
    if (btnFechar) btnFechar.addEventListener('click', fecharDrawerCampanha);
    const backdrop = document.getElementById('drawerCampanhaBackdrop');
    if (backdrop) {
        backdrop.addEventListener('click', e => {
            if (e.target === backdrop) fecharDrawerCampanha();
        });
    }
    const drawerEl = document.getElementById('drawerCampanhaEstoque');
    if (drawerEl) {
        drawerEl.addEventListener('click', onDrawerClick);
    }
    document.addEventListener('keydown', e => {
        if (e.key === 'Escape') {
            const bd = document.getElementById('drawerCampanhaBackdrop');
            if (bd && !bd.hidden) {
                fecharDrawerCampanha();
            }
        }
    });
}

function onEstoqueAcao(e) {
    if (e.target.closest('#estAtualizar')) {
        e.target.closest('#estAtualizar').textContent = 'Atualizando…';
        buscarEstoque(true).then(() => { dirtyTabs.add('stock'); if (currentTab === 'stock') renderTab('stock'); });
        return;
    }
    const el = e.target.closest('[data-est-acao]');
    if (!el) {
        // O card inteiro abre a moto (no painel do Dossiê, ou o anúncio); links e botões de dentro fazem o que dizem
        const card = e.target.closest('.estoque-card[data-abrir]');
        if (card && !e.target.closest('a, button')) window.open(card.dataset.abrir, '_blank', 'noopener');
        return;
    }
    if (el.dataset.estAcao === 'leads') {
        const url = el.dataset.url;
        const it = ESTOQUE.find(x => x.url === url);
        if (it) abrirRadarCompradoresMoto(it);
        return;
    }
    const it = ESTOQUE.find(x => x.slug === el.dataset.slug);
    if (it && dossieAprovado(it) && el.dataset.estAcao === 'copiar') copyText(it.dossie.mensagem, el);
}

document.addEventListener('DOMContentLoaded', () => {
    initDrawerCampanha();
    document.addEventListener('click', e => {
        const botao = e.target.closest('[data-copiar-codigo]');
        if (!botao) return;
        e.stopPropagation();
        e.preventDefault();
        copyText(botao.dataset.copiarCodigo, botao);
    }, true);
    document.getElementById('content-stock').addEventListener('click', onEstoqueAcao);
    document.getElementById('mEstoque').addEventListener('click', onEstoqueAcao);
    document.getElementById('estBusca').addEventListener('input', debounce(() => { estPagina = 1; desenharGradeEstoque(); }, 200));
    ['estSituacao', 'estMarca', 'estOrdem'].forEach(id => document.getElementById(id).addEventListener('change', () => {
        estPagina = 1;
        renderKpisEstoque();
        desenharGradeEstoque();
    }));
    document.getElementById('estLimpar').addEventListener('click', () => {
        document.getElementById('estBusca').value = '';
        document.getElementById('estMarca').value = '';
        filtrarEstoque('todas');
    });
    document.getElementById('estArquivoPeriodo').addEventListener('change', e => { estArquivoDias = +e.target.value; renderArquivoEstoque(); });
});


// ── Tela ──

function renderEstoqueAgora(R) {
    estInteressados = new Map();
    estLinhas = R || baseRows();
    estLinhas.forEach(c => {
        if (interessadoEmMoto(c)) c._estoque.forEach(it => estInteressados.set(it.url, (estInteressados.get(it.url) || 0) + 1));
    });
    renderFonteEstoque();
    renderKpisEstoque();
    popularMarcasEstoque();
    buscarVisitasSite();
    desenharGradeEstoque();
    renderFaltamNoSite();
    renderRetirarDoSite();
    renderCodigosSite();
    renderArquivoEstoque();
}

// De quando é o que está na tela, e de onde veio. Estado saudável fica discreto; fonte parada aparece por extenso
function renderFonteEstoque() {
    const est = D.estoque || {}, f = est.fontes || {};
    const partes = [estoqueFalhou ? 'Não foi possível atualizar agora: esta é a última leitura'
        : estoqueAoVivo ? 'Ao vivo' : 'Leitura da última atualização do painel'];
    if (est.lido_em) partes.push(`site conferido em ${formatDate(est.lido_em)}`);
    if (f.alertas_ate) partes.push(`RevendaMais até ${formatDia(f.alertas_ate)}`);
    if (VISITAS_SITE && VISITAS_SITE.lido_em) partes.push(`visitas do site de ${formatDate(VISITAS_SITE.lido_em)}${VISITAS_SITE.sintetico ? ' (simuladas)' : ''}`);
    let alerta = '';
    const conferido = [f.site_listado_em, f.ultima_rodada_em].filter(Boolean).sort().pop();
    if (est.fontes && f.dossie === 'ausente') alerta = 'Sistema de Dossiê não encontrado neste computador: sem vendas, devoluções e dossiês aprovados.';
    else if (f.dossie === 'erro') alerta = 'O Dossiê não pôde ser lido agora: valem os dados da última leitura dele.';
    else if (est.painel_dossie && !est.painel_dossie.no_ar) alerta = 'O painel do Dossiê está fora do ar: sem ele o site e o RevendaMais não são conferidos.';
    else if (conferido && Date.now() - new Date(conferido).getTime() > 24 * 3600000) {
        alerta = `O Dossiê não confere o site nem o RevendaMais desde ${formatDate(conferido.slice(0, 16))}: vendas e entradas mais recentes podem não aparecer.`;
    }
    const el = document.getElementById('estFonte');
    el.classList.toggle('stale', !!alerta || estoqueFalhou);
    el.innerHTML = esc(partes.join(' • ')) + '.' + (alerta ? ` <strong>${esc(alerta)}</strong>` : '')
        + (location.protocol.startsWith('http') ? ' <button type="button" class="btn-link" id="estAtualizar">Atualizar</button>' : '');
}

function saidasDoArquivo(dias) {
    return SAIDAS.filter(s => !s.artefato && diasEntre(s.saiu_em, DIA_ESTOQUE) <= dias);
}

function irParaPainelEstoque(id) {
    abrirPainelDe(id);
    document.getElementById(id).scrollIntoView({ behavior: 'smooth', block: 'center' });
}

function filtrarEstoque(situacao) {
    const sel = document.getElementById('estSituacao');
    sel.value = sel.value === situacao ? 'todas' : situacao;
    estPagina = 1;
    renderKpisEstoque();
    desenharGradeEstoque();
}

// Cada número abre exatamente a lista que conta
function renderKpisEstoque() {
    const est = D.estoque || {};
    const faltam = est.faltam_no_site || [], retirar = est.retirar_do_site || [];
    const comDossie = !!est.cobertura_dossie;   // sem o sistema de Dossiê não há o que contar
    const situacao = document.getElementById('estSituacao').value;
    const comInteresse = ESTOQUE.filter(it => estInteressados.get(it.url)).length;
    const saidas30 = saidasDoArquivo(30);
    const conta = m => saidas30.filter(s => (s.motivo || null) === m).length;
    const espera = faltam.length ? Math.max(...faltam.map(x => x.entrada ? diasEntre(x.entrada, hojeISO()) : 0)) : 0;
    const esperando = estLinhas.filter(esperaSemAnuncio).length;
    document.getElementById('estKpis').innerHTML = [
        kpi('moto', fmt(ESTOQUE.length), 'Disponíveis agora', `${fmt(comInteresse)} com clientes interessados`,
            'kpi-primary', null, () => filtrarEstoque('todas')),
        kpi('file-text', comDossie ? `${fmt(ESTOQUE.filter(dossieAprovado).length)} de ${fmt(ESTOQUE.length)}` : '—', 'Com dossiê aprovado',
            comDossie ? 'PDF pronto para enviar ao cliente' : 'aparece com o sistema de Dossiê',
            'kpi-success', null, comDossie ? () => filtrarEstoque('dossie') : null, situacao === 'dossie'),
        kpi('pen', comDossie ? fmt(faltam.length) : '—', 'Em estoque, sem anúncio',
            faltam.length ? `${fmt(esperando)} cliente(s) esperando • a mais antiga entrou há ${espera} dia(s)` : comDossie ? 'tudo o que entrou está no site' : 'aparece com o sistema de Dossiê',
            'kpi-warning', null, faltam.length ? () => irParaPainelEstoque('tblFaltamSite') : null),
        kpi('ban', fmt(retirar.length), 'Vendidas ainda anunciadas', retirar.length ? 'pedir para retirar do site' : 'nenhuma no momento',
            'kpi-danger', null, retirar.length ? () => irParaPainelEstoque('tblRetirarSite') : null),
        kpi('log-out', fmt(saidas30.length), 'Saíram (30 dias)',
            saidas30.length ? `${conta('venda')} vendida(s), ${conta('devolucao')} devolvida(s)${conta(null) ? `, ${conta(null)} sem registro` : ''}` : 'nenhuma saída no período',
            'kpi-cyan', null, () => {
                estArquivoDias = 30;
                document.getElementById('estArquivoPeriodo').value = '30';
                renderArquivoEstoque();
                irParaPainelEstoque('tblArquivo');
            }),
    ].join('');
    bindKpiActions('estKpis');
}

function popularMarcasEstoque() {
    const sel = document.getElementById('estMarca');
    const atual = sel.value;
    const marcas = new Map();   // sem diferença entre "HONDA" e "Honda"
    ESTOQUE.forEach(it => { if (it.marca && !marcas.has(it.marca.toUpperCase())) marcas.set(it.marca.toUpperCase(), it.marca); });
    sel.innerHTML = '<option value="">Todas</option>' + [...marcas.keys()].sort()
        .map(m => `<option value="${esc(m)}">${esc(m.charAt(0) + m.slice(1).toLowerCase())}</option>`).join('');
    sel.value = marcas.has(atual) ? atual : '';
}

const SITUACOES_ESTOQUE = {
    todas: () => true,
    interessados: it => !!estInteressados.get(it.url),
    dossie: dossieAprovado,
    semdossie: it => !!estInteressados.get(it.url) && !dossieAprovado(it),   // ordem de aprovação: mais interessados primeiro
    chegaram: it => chegouAgora(it),
    paradas: it => motoParada(it),
    reduzidas: it => reducaoPreco(it) > 0,
    conferir: it => it.conferida === false,
    vistasemcontato: vistaSemContato,
    poucovista: poucoVista,
};

const ORDENS_ESTOQUE = {
    interessados: (a, b) => (estInteressados.get(b.url) || 0) - (estInteressados.get(a.url) || 0) || a.nome.localeCompare(b.nome),
    recentes: (a, b) => (b.desde || '').localeCompare(a.desde || ''),
    antigas: (a, b) => (diasNaLoja(b) ?? -1) - (diasNaLoja(a) ?? -1),
    menor: (a, b) => (a.preco ?? Infinity) - (b.preco ?? Infinity),
    maior: (a, b) => (b.preco ?? -1) - (a.preco ?? -1),
    nome: (a, b) => a.nome.localeCompare(b.nome),
    vistas: (a, b) => ((visitasDa(b) || {}).visitas7d ?? -1) - ((visitasDa(a) || {}).visitas7d ?? -1) || a.nome.localeCompare(b.nome),
};

function estoqueFiltrado() {
    const semAcento = t => (t || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');
    const busca = semAcento(document.getElementById('estBusca').value.trim());
    const marca = document.getElementById('estMarca').value;
    const passa = SITUACOES_ESTOQUE[document.getElementById('estSituacao').value] || SITUACOES_ESTOQUE.todas;
    return ESTOQUE.filter(it => (!marca || (it.marca || '').toUpperCase() === marca)
        && (!busca || semAcento(`${it.nome} ${it.marca || ''} ${it.cor || ''}`).includes(busca)) && passa(it))
        .sort(ORDENS_ESTOQUE[document.getElementById('estOrdem').value] || ORDENS_ESTOQUE.interessados);
}

function cardMotoEstoque(it) {
    const foto = fotoDoSite(it.imagem), anuncio = linkDoSite(it.url), painel = linkPainelDossie(it);
    const link = esc(painel || anuncio);
    const destino = painel ? 'Abrir a moto no painel do Dossiê' : 'Abrir o anúncio no site';
    const n = estInteressados.get(it.url) || 0;
    const reducao = reducaoPreco(it);
    const detalhes = [it.km != null && `${fmt(it.km)} km`, it.cor && it.cor.toLowerCase(),
        it.entrada_rm ? `na loja há ${tempoNaLojaTexto(it)}` : diasNoSite(it) != null && `no site há ${idadeTexto(it)}`].filter(Boolean);
    const publicar = diasAtePublicar(it);
    const entrada = it.entrada_rm ? `Entrou no estoque em ${formatDia(it.entrada_rm)} (RevendaMais)${publicar != null ? `; o anúncio foi ao ar ${publicar} dia(s) depois` : ''}` : '';
    const dLoja = typeof diasNaLoja === 'function' ? diasNaLoja(it) : null;
    const termometroGiro = dLoja != null ? (
        dLoja <= 15 ? `<span class="tag-mini tag-dossie">${ic('zap')} giro rápido (${dLoja}d)</span>`
        : dLoja <= 29 ? `<span class="tag-mini">${ic('timer')} ${dLoja}d na loja</span>`
        : ''
    ) : '';
    const etiquetas = [
        chegouAgora(it) && '<span class="tag-mini tag-novo">' + ic('sparkles') + ' chegou</span>',
        termometroGiro,
        motoParada(it) && '<span class="tag-mini tag-parada">' + ic('snowflake') + ' parada</span>',
        vistaSemContato(it) && '<span class="tag-mini tag-conferir" title="Muito vista no site nos últimos 7 dias e ninguém chamou: vale revisar preço, fotos e texto do anúncio">' + ic('globe') + ' vista, sem contato</span>',
        poucoVista(it) && '<span class="tag-mini" title="Quase ninguém abriu o anúncio nos últimos 7 dias: vale divulgar ou destacar">' + ic('globe') + ' pouco vista</span>',
        dossieAprovado(it) && '<span class="tag-mini tag-dossie">' + ic('file-text') + ' dossiê aprovado</span>',
        it.conferida === false && '<span class="tag-mini tag-conferir" title="Não apareceu na leitura mais recente do site: confirme antes de oferecer">' + ic('alert') + ' confirmar no site</span>',
    ].filter(Boolean).join('');

    let btnInteresse = '';
    if (n > 0) {
        btnInteresse = `<button type="button" class="btn-link estoque-interessados" data-est-acao="leads" data-url="${esc(it.url)}"
                    title="Clientes do filtro que pediram este modelo, ainda sem compra, com conversa nos últimos 120 dias">${ic('target')} Radar de Compradores (${fmt(n)}) →</button>`;
    } else {
        const cl = clustersCompradoresMoto(it);
        if (cl.matchCategoria.length > 0) {
            btnInteresse = `<button type="button" class="btn-link estoque-interessados" data-est-acao="leads" data-url="${esc(it.url)}"
                    title="Clientes que buscam motos desta mesma categoria e faixa de orçamento">${ic('search')} Ver Match de Categoria →</button>`;
        } else {
            btnInteresse = '<span class="estoque-sem-interesse">Sem interessados no filtro</span>';
        }
    }

    return `<article class="estoque-card"${link !== '#' ? ` data-abrir="${link}"` : ''}>
        <a class="estoque-foto" href="${link}" target="_blank" rel="noopener" title="${destino}">
            ${foto ? `<img src="${esc(foto)}" alt="" loading="lazy">` : `<span class="estoque-sem-foto">${esc(it.marca || 'Sem foto')}</span>`}
            ${etiquetas ? `<span class="estoque-tags estoque-tags-foto">${etiquetas}</span>` : ''}
        </a>
        <div class="estoque-corpo">
            <h4 class="estoque-nome"><a href="${link}" target="_blank" rel="noopener" title="${destino}">${esc(it.nome)}</a></h4>
            ${detalhes.length ? `<p class="estoque-detalhes"${entrada ? ` title="${esc(entrada)}"` : ''}>${esc(detalhes.join(' • '))}</p>` : ''}
            <p class="estoque-preco">${it.preco ? 'R$ ' + fmt(Math.round(it.preco)) : 'Preço sob consulta'}${reducao
                ? ` <span class="estoque-reducao" title="${esc(historicoPrecos(it))}">▼ R$ ${fmt(Math.round(reducao))}</span>` : ''}</p>
            ${linhaVisitas(it)}
            ${btnInteresse}
            ${painel && anuncio !== '#' ? `<a class="estoque-anuncio" href="${esc(anuncio)}" target="_blank" rel="noopener">${ic('external')} ver anúncio no site</a>` : ''}
            ${acoesDossie(it)}
        </div>
    </article>`;
}

function desenharGradeEstoque() {
    const grade = document.getElementById('estGrade');
    const itens = estoqueFiltrado();
    const filtrado = itens.length !== ESTOQUE.length;
    const paginas = Math.max(1, Math.ceil(itens.length / EST_POR_PAGINA));
    estPagina = Math.min(estPagina, paginas);
    document.getElementById('estCount').textContent = ESTOQUE.length
        ? `${fmt(itens.length)} moto(s)${filtrado ? ` de ${fmt(ESTOQUE.length)} disponíveis` : ' disponíveis'}` : '';
    document.getElementById('estLimpar').hidden = !filtrado;
    grade.innerHTML = !ESTOQUE.length
        ? '<p class="empty">Estoque ainda não lido. A próxima atualização do painel lê o site e o sistema de Dossiê.</p>'
        : !itens.length ? '<p class="empty">Nenhuma moto neste filtro.</p>'
        : itens.slice((estPagina - 1) * EST_POR_PAGINA, estPagina * EST_POR_PAGINA).map(cardMotoEstoque).join('');
    renderPager('estPaginacao', estPagina, paginas, p => {
        estPagina = p;
        desenharGradeEstoque();
        document.getElementById('estCount').scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
}

// Motos que entraram no estoque (alerta do RevendaMais) e ainda não têm anúncio: dá para oferecer, falta publicar.
// "Clientes esperando" dá a ordem de publicação: quem pediu o modelo e não tem nenhuma unidade dele no site
function renderFaltamNoSite() {
    const est = D.estoque || {};
    const linhas = SEM_ANUNCIO.map(v => ({
        v, codigo: v.codigo || null, moto: v.veiculo, ano: v.ano, cor: v.cor ? v.cor.toLowerCase() : null, km: v.km, entrada: v.entrada,
        dias: v.entrada ? diasEntre(v.entrada, hojeISO()) : null,
        clientes: estLinhas.filter(c => esperaSemAnuncio(c) && c._semAnuncio.includes(v)).length,
    }));
    const atePublicar = ESTOQUE.concat(SAIDAS).map(diasAtePublicar).filter(x => x != null);
    document.getElementById('estFaltamInfo').textContent = (!est.cobertura_dossie
        ? 'Aparece quando o sistema de Dossiê (que lê os alertas do RevendaMais) está neste computador.'
        : linhas.length ? `${linhas.length} moto(s) entraram no estoque pelo RevendaMais e ainda não têm anúncio no site. Dá para oferecer (confirme a disponibilidade na loja) e falta publicar: comece pelas que têm clientes esperando. Clique na moto para ver quem avisar.`
        : 'Tudo o que entrou no estoque pelo RevendaMais já está anunciado no site.')
        + (atePublicar.length >= 3 ? ` Nas ${atePublicar.length} motos com as duas datas conhecidas, o anúncio foi ao ar em mediana ${Math.round(median(atePublicar))} dia(s) depois da entrada.` : '');
    renderDataTable('tblFaltamSite', [
        { key: 'codigo', label: 'Código', html: l => htmlCodigo(l.codigo),
          title: 'Código da moto (MR21001), dado pelo Dossiê na entrada. Copie e cole no campo Código do anúncio no /admin do site' },
        { key: 'moto', label: 'Moto' },
        { key: 'ano', label: 'Ano' },
        { key: 'cor', label: 'Cor' },
        { key: 'km', label: 'Km', num: true, fmt: v => v == null ? '—' : fmt(v) },
        { key: 'entrada', label: 'Entrou em', fmt: formatDia },
        { key: 'dias', label: 'Sem anúncio há', num: true, fmt: v => v == null ? '—' : `${v} dia(s)`, bad: v => v != null && v >= 7 },
        { key: 'clientes', label: 'Clientes esperando', num: true, fmt: fmt, good: v => v > 0,
          title: 'Clientes do filtro que pediram este modelo, ainda sem compra, com conversa nos últimos 120 dias, e sem nenhuma unidade dele anunciada no site' },
        { key: 'acao', label: 'Ação de Pré-Venda', html: l => l.clientes ? '<button type="button" class="btn-action" data-prevenda="1">' + ic('zap') + ' Pré-Venda VIP (' + fmt(l.clientes) + ')</button>' : '<span class="cell-sub">Aguardando anúncio</span>' },
    ], linhas, {
        sort: 'clientes',
        onRow: l => l.clientes && abrirPreVendaFaltamNoSite(l),
    });
}

function renderRetirarDoSite() {
    const linhas = ((D.estoque || {}).retirar_do_site || []).map(x => ({
        x, codigo: x.codigo || null, moto: x.titulo || x.url, motivo: MOTIVO_SAIDA[x.motivo] || '—', data: x.data,
        origem: x.origem === 'revendamais' ? 'RevendaMais' : 'marcada no Dossiê',
    }));
    document.getElementById('estRetirarInfo').textContent = linhas.length
        ? `${linhas.length} moto(s) já saíram do estoque, mas o anúncio continua no ar. Elas não aparecem na grade acima; peça a retirada do anúncio para o cliente não procurar por uma moto que não existe mais.`
        : 'Nenhuma moto vendida ou devolvida está anunciada no site.';
    renderDataTable('tblRetirarSite', [
        { key: 'moto', label: 'Moto', html: l => `<a href="${esc(linkDoSite(l.x.url))}" target="_blank" rel="noopener">${esc(l.moto)} ↗</a>` },
        { key: 'motivo', label: 'Motivo' },
        { key: 'data', label: 'Saiu em', fmt: formatDia },
        { key: 'origem', label: 'Registro', title: 'De onde veio a saída: alerta do RevendaMais ou marcação da equipe no Dossiê' },
        { key: 'codigo', label: 'Código', html: l => htmlCodigo(l.codigo) },
        { key: 'acao', label: 'Tirar do site', html: () => `<a class="btn-action" href="${ADMIN_SITE}" target="_blank" rel="noopener"
            title="Abra o anúncio no painel do site e mude a situação para Vendida (decisão de 27/10: o sistema avisa, uma pessoa confirma)">Abrir o /admin ↗</a>` },
    ], linhas, { sort: 'data' });
}

// Código da moto (specs/004-codigo-moto): mostrado com um botão de copiar; sem código, um traço
const ADMIN_SITE = SITE_LOJA + '/admin/#/collections/motos';
function htmlCodigo(codigo) {
    if (!codigo) return '<span class="cell-sub">—</span>';
    return `<span class="codigo-moto">${esc(codigo)}</span> <button type="button" class="btn-action btn-copiar-codigo" data-copiar-codigo="${esc(codigo)}" title="Copiar o código">copiar</button>`;
}

// Anúncios do site com problema de código: o Dossiê não liga anúncio e moto na dúvida (sem código, código
// desconhecido, repetido ou já usado em outro anúncio). Aparece depois da carga inicial dos códigos.
const DIVERGENCIA_CODIGO = {
    sem_codigo: 'Anúncio sem código', codigo_invalido: 'Código fora do formato MR + 5 números',
    codigo_desconhecido: 'Código que o Dossiê não emitiu', codigo_repetido: 'Mesmo código em dois anúncios',
    codigo_em_outro_anuncio: 'Código já ligado a outro anúncio',
};
function renderCodigosSite() {
    const est = D.estoque || {};
    const linhas = (est.divergencias_codigo || []).map(d => ({
        d, problema: DIVERGENCIA_CODIGO[d.tipo] || d.tipo, anuncio: d.slug, codigo: d.codigo,
    }));
    document.getElementById('estCodigoInfo').textContent = !est.codigos_ativos
        ? 'Aparece depois da carga inicial dos códigos das motos (MR21001), feita no Dossiê.'
        : linhas.length ? `${linhas.length} anúncio(s) do site sem ligação certa com uma moto do estoque. Corrija o campo Código no /admin do site.`
        : 'Todos os anúncios do site têm um código certo.';
    renderDataTable('tblCodigoSite', [
        { key: 'problema', label: 'Problema' },
        { key: 'anuncio', label: 'Anúncio', html: l => `<a href="${esc(linkDoSite(SITE_LOJA + '/motos/' + encodeURIComponent(l.anuncio) + '/'))}" target="_blank" rel="noopener">${esc(l.anuncio)} ↗</a>` },
        { key: 'codigo', label: 'Código no anúncio', html: l => l.codigo ? esc(l.codigo) : '<span class="cell-sub">—</span>' },
    ], linhas, { sort: 'problema' });
}

function interessadosDeSaida(s) {
    if (!s) return [];
    return (D.conversas || []).filter(c => {
        if (c.tipo_negocio === 'venda_para_loja' || c.tipo_negocio === 'consignacao') return false;
        const casa = (s._chaves && s._chaves.length)
            ? s._chaves.includes(c._mk)
            : casaVeiculoRM(c, { veiculo: s.nome, marca: s.marca, _pedacos: pedacosModelo(s.nome) });
        if (!casa) return false;
        if (s.desde && c._dia && c._dia < s.desde) return false;
        if (s.saiu_em && c._dia && c._dia > somarDias(s.saiu_em, 7)) return false;
        return true;
    });
}

// Arquivo: venda e devolução do RevendaMais tiram a moto do estoque sozinhas e ela passa a morar aqui
function renderArquivoEstoque() {
    const saidas = saidasDoArquivo(estArquivoDias);
    const conta = m => saidas.filter(s => (s.motivo || null) === m).length;
    const linhas = saidas.map(s => {
        const interessados = interessadosDeSaida(s);
        return {
            s, moto: s.nome, motivo: MOTIVO_SAIDA[s.motivo] || 'Sem registro', saiu: s.saiu_em,
            dias: diasNaLoja(s), final: precoFinal(s), interessados,
        };
    });
    document.getElementById('estArquivoInfo').textContent = !saidas.length ? `Nenhuma saída nos últimos ${estArquivoDias} dias.`
        : `${saidas.length} moto(s) saíram nos últimos ${estArquivoDias} dias: ${conta('venda')} vendida(s), ${conta('devolucao')} devolvida(s) e ${conta(null)} sem registro (o anúncio saiu do site sem venda nem devolução lançada). `
            + ((D.estoque || {}).saidas_conferidas_em ? 'Venda e devolução lançadas no RevendaMais tiram a moto do estoque sozinhas.' : 'Sem o sistema de Dossiê, saída é o anúncio que deixou o site.')
            + ' Clique numa linha para ver os clientes que procuravam a moto.';
    renderDataTable('tblArquivo', [
        { key: 'moto', label: 'Moto', html: l => `<span class="arquivo-moto">${fotoDoSite(l.s.imagem) ? `<img src="${esc(l.s.imagem)}" alt="" loading="lazy">` : ''}${esc(l.moto)}</span>` },
        { key: 'motivo', label: 'Motivo' },
        { key: 'saiu', label: 'Saiu em', fmt: formatDia },
        { key: 'dias', label: 'Tempo até sair', num: true, fmt: (v, l) => l ? tempoNaLojaTexto(l.s) : v,
          title: 'Da entrada no estoque (RevendaMais) até a saída. Sem a data de entrada, desde que o anúncio apareceu no site' },
        { key: 'final', label: 'Último preço', num: true, fmt: v => v == null ? '—' : 'R$ ' + fmt(Math.round(v)) },
        { key: 'interessados', label: 'Leads no WhatsApp', num: true,
          html: l => l.interessados.length ? `<span class="cell-highlight">${fmt(l.interessados.length)} lead(s)</span>` : '<span class="cell-sub">—</span>',
          title: 'Clientes que procuraram por este modelo enquanto esteve em estoque' },
    ], linhas, {
        sort: 'saiu',
        onRow: l => {
            if (l.interessados && l.interessados.length) {
                drillTo(`leads que procuravam a ${l.moto} (${(l.s.motivo === 'venda' ? 'vendida' : l.s.motivo === 'devolucao' ? 'devolvida' : 'saiu')} em ${formatDia(l.saiu)})`, c => l.interessados.includes(c));
            }
        },
    });
}


// ── Visão Geral: movimentação da loja (RevendaMais) × vendas e leads do painel ──
// Mostra quanto da venda da loja passa pelas conversas acompanhadas e quais motos devolvidas tinham procura.
function renderVendasLoja() {
    const card = document.getElementById('cardVendasLoja');
    if (!card) return;
    const cardSafras = document.getElementById('cardSafrasBento');
    const totalRM = VENDAS_RM.length + DEVOLUCOES_RM.length;
    card.hidden = !totalRM || escopoCarteira;   // quem só vê a própria carteira não tem a loja toda para comparar
    if (card.hidden) {
        if (cardSafras) {
            cardSafras.classList.remove('bento-span-6');
            cardSafras.classList.add('bento-span-12');
        }
        return;
    } else if (cardSafras) {
        cardSafras.classList.remove('bento-span-12');
        cardSafras.classList.add('bento-span-6');
    }
    const datas = [...VENDAS_RM, ...DEVOLUCOES_RM].map(x => x.data).filter(Boolean);
    const desde = datas.length ? datas.reduce((m, d) => d < m ? d : m, datas[0]) : '';
    const linhasVendas = VENDAS_RM.map(v => {
        const c = v._confirmada;
        const vendedor = c && ((vendas[c.id] || {}).vendedor || c.vendedor_principal);
        return {
            tipo: 'venda',
            tipoLabel: 'Venda',
            v, moto: v.nome, data: v.data,
            situacao: c ? (!vendas[c.id] && c.compra_rm ? `Comprador falou no WhatsApp (mesmo telefone)${vendedor ? ' — ' + shortName(vendedor) : ''}`
                : `Confirmada no painel${vendedor ? ' — ' + shortName(vendedor) : ''}`)
                : v._candidatos.length ? `${v._candidatos.length} possível(is) comprador(es): conferir` : 'Sem conversa identificada (balcão)',
        };
    });
    const linhasDevolucoes = DEVOLUCOES_RM.map(d => {
        const nc = (d._candidatos || []).length;
        return {
            tipo: 'devolucao',
            tipoLabel: '↩️ Devolução',
            v: d, moto: d.nome, data: d.data,
            situacao: nc ? `↩️ Devolvida ao proprietário • ${nc} lead(s) procuravam no WhatsApp` : '↩️ Devolvida ao proprietário (sem procura identificada)',
        };
    });
    const linhas = [...linhasVendas, ...linhasDevolucoes].sort((a, b) => (b.data || '').localeCompare(a.data || ''));
    const confirmadas = VENDAS_RM.filter(v => v._confirmada).length;
    const aConferir = VENDAS_RM.filter(v => !v._confirmada && v._candidatos.length).length;
    const balcao = VENDAS_RM.length - confirmadas - aConferir;
    const cob = VENDAS_RM.length ? Math.round(confirmadas / VENDAS_RM.length * 100) : 0;
    const devComLeads = DEVOLUCOES_RM.filter(d => (d._candidatos || []).length).length;

    const badgesEl = document.getElementById('vendasLojaBadges');
    if (badgesEl) {
        let bHtml = `<span class="badge badge-success" style="font-size:var(--fs-xs);">${ic('cart')} ${VENDAS_RM.length} vendas RM</span>`;
        if (DEVOLUCOES_RM.length > 0) {
            bHtml += ` <span class="badge badge-warning" style="font-size:var(--fs-xs);">↩️ ${DEVOLUCOES_RM.length} devoluções RM</span>`;
        }
        bHtml += ` <span class="badge badge-primary" style="font-size:var(--fs-xs);">${ic('target')} ${confirmadas} conciliadas</span>`;
        if (aConferir > 0) {
            bHtml += ` <span class="badge badge-accent" style="font-size:var(--fs-xs);">${ic('zap')} ${aConferir} a conferir</span>`;
        }
        badgesEl.innerHTML = bHtml;
    }

    let texto = `${VENDAS_RM.length} venda(s) e ${DEVOLUCOES_RM.length} devolução(ões) lançadas no RevendaMais desde ${formatDia(desde)}: `
        + `${confirmadas} com a venda confirmada no painel (${cob}% de cobertura digital), ${aConferir} com possível comprador para conferir e ${balcao} sem conversa identificada (balcão ou outro canal). `;
    if (DEVOLUCOES_RM.length) {
        texto += `Das ${DEVOLUCOES_RM.length} moto(s) devolvidas, ${devComLeads} tinham cliente(s) procurando no WhatsApp antes da devolução. `;
    }
    texto += 'O RevendaMais não informa o comprador: o cruzamento é por modelo e data, e só conta como venda do painel depois de alguém confirmar na ficha. Clique numa linha para abrir a conversa, os possíveis compradores ou os interessados.';
    document.getElementById('vendasLojaInfo').textContent = texto;

    renderDataTable('tblVendasLoja', [
        { key: 'tipoLabel', label: 'Operação' },
        { key: 'moto', label: 'Veículo' },
        { key: 'data', label: 'Data', fmt: formatDia },
        { key: 'situacao', label: 'Situação no painel' },
    ], linhas, {
        sort: 'data',
        onRow: l => {
            if (l.tipo === 'venda') {
                if (l.v._confirmada) return openLeadModal(l.v._confirmada.id);
                if (l.v._candidatos.length) return abrirConciliacaoVenda(l.v);
            } else if (l.tipo === 'devolucao') {
                if (l.v._candidatos && l.v._candidatos.length) {
                    return drillTo(`leads que procuravam a ${l.v.nome} devolvida em ${formatDia(l.v.data)}`, c => l.v._candidatos.includes(c));
                }
            }
        },
    });
}

