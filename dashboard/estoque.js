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
    return it ? `<div class="at-dossie"><span>📄 Dossiê aprovado da ${esc(it.nome)}</span>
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
        ? `<a class="btn-action" href="${esc(linkDossiePdf(it))}" target="_blank" rel="noopener" title="Abre o PDF aprovado numa aba: dali dá para baixar ou compartilhar">📄 Abrir dossiê</a>`
        : '<span class="estoque-dossie-estado">📄 Dossiê aprovado. O arquivo abre pelo servidor do painel.</span>';
    const copiar = it.dossie.mensagem
        ? `<button type="button" class="btn-action" data-est-acao="copiar" data-slug="${esc(it.slug)}" title="Texto pronto para mandar junto com o PDF">Copiar mensagem</button>` : '';
    // O PDF e a mensagem levam o preço aprovado; se o site já mostra outro, o vendedor precisa saber antes de enviar
    const outroPreco = it.dossie.preco && it.preco && Math.round(it.dossie.preco) !== Math.round(it.preco)
        ? `<span class="estoque-dossie-aviso">⚠️ O dossiê traz R$ ${fmt(Math.round(it.dossie.preco))} e o site, R$ ${fmt(Math.round(it.preco))}. Confirme o preço antes de enviar.</span>` : '';
    return `<div class="estoque-acoes">${baixar}${copiar}${outroPreco}</div>`;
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
        if (it) drillTo(`interessados em ${it.nome}`, c => interessadoEmMoto(c) && c._estoque.some(x => x.url === url));
        return;
    }
    const it = ESTOQUE.find(x => x.slug === el.dataset.slug);
    if (it && dossieAprovado(it) && el.dataset.estAcao === 'copiar') copyText(it.dossie.mensagem, el);
}

document.addEventListener('DOMContentLoaded', () => {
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
    desenharGradeEstoque();
    renderFaltamNoSite();
    renderRetirarDoSite();
    renderArquivoEstoque();
}

// De quando é o que está na tela, e de onde veio. Estado saudável fica discreto; fonte parada aparece por extenso
function renderFonteEstoque() {
    const est = D.estoque || {}, f = est.fontes || {};
    const partes = [estoqueFalhou ? 'Não foi possível atualizar agora: esta é a última leitura'
        : estoqueAoVivo ? '🟢 Ao vivo' : 'Leitura da última atualização do painel'];
    if (est.lido_em) partes.push(`site conferido em ${formatDate(est.lido_em)}`);
    if (f.alertas_ate) partes.push(`RevendaMais até ${formatDia(f.alertas_ate)}`);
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
        kpi('🏍️', fmt(ESTOQUE.length), 'Disponíveis agora', `${fmt(comInteresse)} com clientes interessados`,
            'kpi-primary', null, () => filtrarEstoque('todas')),
        kpi('📄', comDossie ? `${fmt(ESTOQUE.filter(dossieAprovado).length)} de ${fmt(ESTOQUE.length)}` : '—', 'Com dossiê aprovado',
            comDossie ? 'PDF pronto para enviar ao cliente' : 'aparece com o sistema de Dossiê',
            'kpi-success', null, comDossie ? () => filtrarEstoque('dossie') : null, situacao === 'dossie'),
        kpi('📝', comDossie ? fmt(faltam.length) : '—', 'Em estoque, sem anúncio',
            faltam.length ? `${fmt(esperando)} cliente(s) esperando • a mais antiga entrou há ${espera} dia(s)` : comDossie ? 'tudo o que entrou está no site' : 'aparece com o sistema de Dossiê',
            'kpi-warning', null, faltam.length ? () => irParaPainelEstoque('tblFaltamSite') : null),
        kpi('🚫', fmt(retirar.length), 'Vendidas ainda anunciadas', retirar.length ? 'pedir para retirar do site' : 'nenhuma no momento',
            'kpi-danger', null, retirar.length ? () => irParaPainelEstoque('tblRetirarSite') : null),
        kpi('💨', fmt(saidas30.length), 'Saíram (30 dias)',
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
};

const ORDENS_ESTOQUE = {
    interessados: (a, b) => (estInteressados.get(b.url) || 0) - (estInteressados.get(a.url) || 0) || a.nome.localeCompare(b.nome),
    recentes: (a, b) => (b.desde || '').localeCompare(a.desde || ''),
    antigas: (a, b) => (diasNaLoja(b) ?? -1) - (diasNaLoja(a) ?? -1),
    menor: (a, b) => (a.preco ?? Infinity) - (b.preco ?? Infinity),
    maior: (a, b) => (b.preco ?? -1) - (a.preco ?? -1),
    nome: (a, b) => a.nome.localeCompare(b.nome),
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
    const etiquetas = [
        chegouAgora(it) && '<span class="tag-mini tag-novo">🆕 chegou</span>',
        motoParada(it) && '<span class="tag-mini tag-parada">🧊 parada</span>',
        dossieAprovado(it) && '<span class="tag-mini tag-dossie">📄 dossiê aprovado</span>',
        it.conferida === false && '<span class="tag-mini tag-conferir" title="Não apareceu na leitura mais recente do site: confirme antes de oferecer">⚠️ confirmar no site</span>',
    ].filter(Boolean).join('');
    return `<article class="estoque-card"${link !== '#' ? ` data-abrir="${link}"` : ''}>
        <a class="estoque-foto" href="${link}" target="_blank" rel="noopener" title="${destino}">
            ${foto ? `<img src="${esc(foto)}" alt="" loading="lazy">` : `<span class="estoque-sem-foto">${esc(it.marca || 'Sem foto')}</span>`}
        </a>
        <div class="estoque-corpo">
            ${etiquetas ? `<div class="estoque-tags">${etiquetas}</div>` : ''}
            <h4 class="estoque-nome"><a href="${link}" target="_blank" rel="noopener" title="${destino}">${esc(it.nome)}</a></h4>
            ${detalhes.length ? `<p class="estoque-detalhes"${entrada ? ` title="${esc(entrada)}"` : ''}>${esc(detalhes.join(' • '))}</p>` : ''}
            <p class="estoque-preco">${it.preco ? 'R$ ' + fmt(Math.round(it.preco)) : 'Preço sob consulta'}${reducao
                ? ` <span class="estoque-reducao" title="${esc(historicoPrecos(it))}">▼ R$ ${fmt(Math.round(reducao))}</span>` : ''}</p>
            ${n ? `<button type="button" class="btn-link estoque-interessados" data-est-acao="leads" data-url="${esc(it.url)}"
                    title="Clientes do filtro que pediram este modelo, ainda sem compra, com conversa nos últimos 120 dias">${fmt(n)} interessado${n > 1 ? 's' : ''} →</button>`
                : '<span class="estoque-sem-interesse">Sem interessados no filtro</span>'}
            ${painel && anuncio !== '#' ? `<a class="estoque-anuncio" href="${esc(anuncio)}" target="_blank" rel="noopener">ver anúncio no site ↗</a>` : ''}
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
        v, moto: v.veiculo, ano: v.ano, cor: v.cor ? v.cor.toLowerCase() : null, km: v.km, entrada: v.entrada,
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
        { key: 'moto', label: 'Moto' },
        { key: 'ano', label: 'Ano' },
        { key: 'cor', label: 'Cor' },
        { key: 'km', label: 'Km', num: true, fmt: v => v == null ? '—' : fmt(v) },
        { key: 'entrada', label: 'Entrou em', fmt: formatDia },
        { key: 'dias', label: 'Sem anúncio há', num: true, fmt: v => v == null ? '—' : `${v} dia(s)`, bad: v => v != null && v >= 7 },
        { key: 'clientes', label: 'Clientes esperando', num: true, fmt: fmt, good: v => v > 0,
          title: 'Clientes do filtro que pediram este modelo, ainda sem compra, com conversa nos últimos 120 dias, e sem nenhuma unidade dele anunciada no site' },
    ], linhas, {
        sort: 'clientes',
        onRow: l => l.clientes && drillTo(`esperando ${l.v.nome}, que já está na loja sem anúncio`, c => esperaSemAnuncio(c) && c._semAnuncio.some(x => x.nome === l.v.nome && x.entrada === l.v.entrada)),
    });
}

function renderRetirarDoSite() {
    const linhas = ((D.estoque || {}).retirar_do_site || []).map(x => ({
        x, moto: x.titulo || x.url, motivo: MOTIVO_SAIDA[x.motivo] || '—', data: x.data,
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
    ], linhas, { sort: 'data' });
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
    const totalRM = VENDAS_RM.length + DEVOLUCOES_RM.length;
    card.hidden = !totalRM || escopoCarteira;   // quem só vê a própria carteira não tem a loja toda para comparar
    if (card.hidden) return;
    const datas = [...VENDAS_RM, ...DEVOLUCOES_RM].map(x => x.data).filter(Boolean);
    const desde = datas.length ? datas.reduce((m, d) => d < m ? d : m, datas[0]) : '';
    const linhasVendas = VENDAS_RM.map(v => {
        const c = v._confirmada;
        const vendedor = c && ((vendas[c.id] || {}).vendedor || c.vendedor_principal);
        return {
            tipo: 'venda',
            tipoLabel: '✅ Venda',
            v, moto: v.nome, data: v.data,
            situacao: c ? (!vendas[c.id] && c.compra_rm ? `📱 Comprador falou no WhatsApp (mesmo telefone)${vendedor ? ' — ' + shortName(vendedor) : ''}`
                : `✅ Confirmada no painel${vendedor ? ' — ' + shortName(vendedor) : ''}`)
                : v._candidatos.length ? `🔎 ${v._candidatos.length} possível(is) comprador(es): conferir` : 'Sem conversa identificada (balcão)',
        };
    });
    const linhasDevolucoes = DEVOLUCOES_RM.map(d => {
        const nc = (d._candidatos || []).length;
        return {
            tipo: 'devolucao',
            tipoLabel: '↩️ Devolução',
            v: d, moto: d.nome, data: d.data,
            situacao: nc ? `↩️ Devolvida ao proprietário • 🔎 ${nc} lead(s) procuravam no WhatsApp` : '↩️ Devolvida ao proprietário (sem procura identificada)',
        };
    });
    const linhas = [...linhasVendas, ...linhasDevolucoes].sort((a, b) => (b.data || '').localeCompare(a.data || ''));
    const confirmadas = VENDAS_RM.filter(v => v._confirmada).length;
    const aConferir = VENDAS_RM.filter(v => !v._confirmada && v._candidatos.length).length;
    const balcao = VENDAS_RM.length - confirmadas - aConferir;
    const cob = VENDAS_RM.length ? Math.round(confirmadas / VENDAS_RM.length * 100) : 0;
    const devComLeads = DEVOLUCOES_RM.filter(d => (d._candidatos || []).length).length;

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
                if (l.v._candidatos.length) return drillTo(`possíveis compradores da ${l.v.nome} vendida em ${formatDia(l.v.data)}`, c => l.v._candidatos.includes(c));
            } else if (l.tipo === 'devolucao') {
                if (l.v._candidatos && l.v._candidatos.length) {
                    return drillTo(`leads que procuravam a ${l.v.nome} devolvida em ${formatDia(l.v.data)}`, c => l.v._candidatos.includes(c));
                }
            }
        },
    });
}
