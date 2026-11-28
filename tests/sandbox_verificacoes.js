// tests/sandbox_verificacoes.js — verificações do sandbox, rodadas DENTRO da página do painel.
//
// tests/sandbox_smoke.js injeta este arquivo e chama window.__verificarSandbox(). Espera a base sintética de
// tests/sintetico.py (casos fixos das melhorias de venda) e o relógio do navegador em 22/09/2026 17:40
// (terça, loja aberta, 18 min depois da última mensagem do caso "quente"). Devolve a lista de problemas.
window.__verificarSandbox = async function ({ celular = false } = {}) {
    const problemas = [];
    const espera = ms => new Promise(r => setTimeout(r, ms));
    const abrirAba = async aba => { document.getElementById('tab-' + aba).click(); await espera(350); };
    const linhasDaFila = () => [...document.querySelectorAll('#oppBody tr')].map(tr => tr.innerText.replace(/\s+/g, ' '));
    const posicao = (lista, nome) => lista.findIndex(l => l.includes(nome));
    // Quem passa da largura da tela (o 1º elemento que estoura e cujo pai não estoura), para a falha dizer onde mexer
    const quemEstoura = () => {
        const fora = el => el.getClientRects().length && el.getBoundingClientRect().right > innerWidth + 1;
        const recortado = el => { for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) if (getComputedStyle(p).overflowX !== 'visible') return true; return false; };
        const el = [...document.querySelectorAll('body *')].find(e => fora(e) && !fora(e.parentElement) && !recortado(e));
        if (!el) return '';
        const nome = e => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (e.classList.length ? '.' + [...e.classList].slice(0, 2).join('.') : '');
        return ` em ${el.parentElement ? nome(el.parentElement) + ' > ' : ''}${nome(el)}`;
    };
    const rolagemLateral = () => document.documentElement.scrollWidth > innerWidth + 1;
    // Fonte mais larga que a do sistema: o Linux do CI não tem a Segoe UI e desenha com uma fonte da largura da
    // DejaVu Sans; lá o topo passava da tela em 2 a 22 px e o cartão do Explorar Leads no celular ia a 324 px, e aqui
    // passava (2026-11-08). Espaça as letras até uma amostra ficar com a largura que tem na DejaVu Sans (ou na Verdana,
    // parecida, no Windows), no peso normal e no negrito dos botões e títulos (o que mais alarga; vale o maior). Onde a
    // fonte da página já é larga assim (o CI), não muda nada.
    const comFonteLarga = async fazer => {
        const amostra = document.createElement('span');
        amostra.textContent = 'Conectado • registros compartilhados com o time · Funil e Gargalos · Explorar Leads';
        amostra.style.cssText = 'position:absolute;left:0;top:0;visibility:hidden;white-space:nowrap;font-size:16px;letter-spacing:0';
        document.body.appendChild(amostra);
        const fontePagina = getComputedStyle(document.body).fontFamily;
        const largura = (familia, peso) => { amostra.style.font = `${peso} 16px ${familia}`; return amostra.getBoundingClientRect().width; };
        const pesos = [400, 600].map(p => ({ atual: largura(fontePagina, p), larga: largura(`'DejaVu Sans', Verdana, ${fontePagina}`, p) }));
        const letras = amostra.textContent.length;
        amostra.remove();
        if (pesos.every(p => p.larga < p.atual * 1.05)) return fazer();   // a fonte da página já é larga
        const em = Math.max(...pesos.map(p => (p.larga - p.atual) / letras / 16));
        const estilo = document.createElement('style');
        estilo.textContent = `*, *::before, *::after { letter-spacing: ${em.toFixed(4)}em !important; }`;
        document.head.appendChild(estilo);
        await espera(150);
        try { return await fazer(); } finally { estilo.remove(); await espera(150); }
    };

    // 1. Visual Apple carregado
    if (!/apple-system/.test(getComputedStyle(document.body).fontFamily)) problemas.push('apple.css não carregou (sem a fonte do sistema)');
    if (!document.getElementById('tabbar')) problemas.push('sem a barra de abas do celular');
    if (celular && getComputedStyle(document.getElementById('tabbar')).display === 'none') problemas.push('barra de abas escondida no celular');
    if (!celular && document.querySelectorAll('.nav-secao').length !== 3) problemas.push('menu lateral sem as 3 seções');

    // 2. Aviso de cliente quente sem resposta (caso fixo "Otávio Quente", 18 min esperando)
    const alerta = document.getElementById('alertaQuentes');
    if (!alerta || alerta.hidden || !alerta.textContent.includes('Otávio')) problemas.push('aviso de quente sem resposta não mostrou o caso fixo');
    if (!/^\(\d+\) /.test(document.title)) problemas.push(`título da aba sem o número de quentes: "${document.title}"`);

    // 2b. O aviso "Carregando os dados" some quando o painel termina de desenhar
    if (document.getElementById('carregandoDados')) problemas.push('aviso "Carregando os dados" continua na tela depois de abrir');

    // 2c. Abertura mais leve (2026-10-23): o cruzamento com o RevendaMais e com o estoque dá o mesmo resultado que a
    // versão antiga (aqui reescrita como referência), que repetia o trabalho por conversa a cada venda e a cada moto
    {
        const chave = m => (!m || m === 'N/I') ? '' : m.toUpperCase().replace(/[^A-Z0-9]/g, '');
        const esperado = VENDAS_RM.map(v => {
            let confirmada = null; const candidatos = [];
            D.conversas.forEach(c => {
                if (c.tipo_negocio === 'venda_para_loja' || c.tipo_negocio === 'consignacao') return;
                const venda = vendaConfirmada(c);
                if (venda) {
                    const motoVendida = pedacosModelo(venda.moto);
                    const mesma = casaVeiculoRM(c, v) || (v._modelo.size > 0 && [...v._modelo].every(p => motoVendida.has(p)));
                    if (!confirmada && mesma && venda.data && Math.abs(diasEntre(venda.data, v.data)) <= VENDA_RM_FOLGA_DATA) confirmada = c;
                    return;
                }
                if (vendas[c.id] || !c._proposta || !casaVeiculoRM(c, v)) return;
                const ultima = (c.ultima_msg_iso || '').slice(0, 10);
                if (!ultima) return;
                const antes = diasEntre(ultima, v.data);
                if (antes > VENDA_RM_DIAS_ANTES || antes < -VENDA_RM_DIAS_DEPOIS) return;
                candidatos.push({ c, pontos: STAGE_IDX[c.funil] * 100 - Math.abs(antes) });
            });
            return confirmada ? 'c:' + confirmada.id : candidatos.sort((x, y) => y.pontos - x.pontos).slice(0, 3).map(x => x.c.id).join(',');
        });
        const obtido = VENDAS_RM.map(v => v._confirmada ? 'c:' + v._confirmada.id : v._candidatos.map(c => c.id).join(','));
        if (VENDAS_RM.length < 2) problemas.push('base sintética sem as vendas do RevendaMais para conferir o cruzamento');
        if (JSON.stringify(esperado) !== JSON.stringify(obtido)) problemas.push(`cruzamento com o RevendaMais mudou: ${JSON.stringify(obtido)} em vez de ${JSON.stringify(esperado)}`);
        const estoqueDiferente = D.conversas.filter(c => Array.isArray(c._estoque)).filter(c => {
            // 2026-11-08: também a moto cuja chave (de cruzarEstoque) é a do lead, nome curto do site ("CB600F" × "CB 600F Hornet")
            const ref = ESTOQUE.filter(it => c._mk.length >= 3 && /[A-Z]/.test(c._mk) && ((chave(it.nome).includes(c._mk)
                && (c.marca === 'N/I' || !c.marca || chave(c.marca) === chave(it.marca))) || (it._chaves || []).includes(c._mk)));
            return ref.length !== c._estoque.length || ref.some((it, i) => it !== c._estoque[i]);
        });
        if (estoqueDiferente.length) problemas.push(`${estoqueDiferente.length} conversa(s) com o estoque compatível diferente da regra`);
        if (!D.conversas.some(c => (c._estoque || []).length)) problemas.push('nenhuma conversa casou com o estoque na base sintética');
    }

    // 3. Todas as telas abrem sem rolagem lateral
    for (const aba of ['overview', 'opportunities', 'stock', 'sellers', 'products', 'bottlenecks', 'leads']) {
        await abrirAba(aba);
        if (rolagemLateral()) problemas.push(`${aba}: rolagem lateral (${document.documentElement.scrollWidth} > ${innerWidth})${quemEstoura()}`);
    }
    // 3b. ... e com a fonte mais larga do Linux do CI: quem cede é o texto da conexão no topo, não a tela
    if (!celular) {
        await comFonteLarga(async () => {
            for (const aba of ['overview', 'opportunities', 'stock', 'sellers', 'products', 'bottlenecks', 'leads']) {
                await abrirAba(aba);
                if (rolagemLateral()) problemas.push(`${aba}: rolagem lateral com fonte mais larga (${document.documentElement.scrollWidth} > ${innerWidth})${quemEstoura()}`);
            }
        });
    }

    // 4. Grupos novos da fila, com os casos fixos e na ordem da regra
    await abrirAba('opportunities');
    const esperado = {
        baixou: ['Karina Baixou'],
        posvenda: ['Wagner Comprou', 'Elaine Comprou', 'Felipe Voltou'],      // satisfação, indicação, troca
        recontato: ['Sabrina Parecida', 'Tiago Credito', 'Yuri Pesquisa'],     // moto parecida, crédito, pesquisa
        estoque: ['Lucas Falta'],
    };
    for (const [grupo, nomes] of Object.entries(esperado)) {
        const botao = document.querySelector(`[data-pill-grupo="${grupo}"]`);
        if (!botao) { problemas.push(`fila sem o botão "${grupo}"`); continue; }
        botao.click();
        await espera(350);
        const lista = linhasDaFila();
        const pos = nomes.map(n => posicao(lista, n));
        nomes.forEach((n, i) => { if (pos[i] < 0) problemas.push(`grupo "${grupo}" sem ${n}`); });
        if (pos.every(p => p >= 0) && pos.some((p, i) => i && p < pos[i - 1])) problemas.push(`grupo "${grupo}" fora da ordem da regra: ${nomes.join(' → ')}`);
    }
    // Nenhuma célula da fila transborda para a de baixo (no celular a linha vira cartão e a altura fixa cortava o texto)
    document.querySelector('[data-pill-grupo="todas"]')?.click();
    await espera(300);
    const transbordam = [...document.querySelectorAll('#oppBody td')].filter(td => td.getClientRects().length && td.scrollHeight > td.clientHeight + 2);
    if (transbordam.length) problemas.push(`${transbordam.length} célula(s) da fila com o texto saindo da célula (${transbordam[0].dataset.label || 'sem rótulo'})`);
    // Kanban do recontato tem coluna própria (no computador). No celular a fila é sempre a lista (2026-11-04): o
    // Kanban de 10 colunas não cabe, e mesmo com o modo Kanban escolhido no computador a tela estreita mostra a lista
    document.querySelector('[data-pill-grupo="recontato"]')?.click();
    await espera(200);
    document.getElementById('btnViewKanban')?.click();
    await espera(300);
    if (!celular && !document.querySelector('.opp-kanban-col[data-col="recontato"]')) problemas.push('Kanban sem a coluna Recontato');
    if (celular && getComputedStyle(document.getElementById('oppKanban')).display !== 'none') problemas.push('Kanban aparece no celular');
    document.getElementById('btnViewLista')?.click();
    await espera(200);
    // Voltar do Kanban para a Lista esconde o quadro (o display: grid dele vencia o "hidden")
    if (getComputedStyle(document.getElementById('oppKanban')).display !== 'none') problemas.push('Kanban continua na tela depois de voltar para a Lista');
    if (document.querySelector('#visaoFila > .table-wrapper').hidden) problemas.push('lista escondida depois de voltar do Kanban');
    // Prioridade e janela da fila começam recolhidas
    if (document.getElementById('queueFilters').open) problemas.push('filtros de prioridade e janela abertos por padrão');
    // Cartão "Quando retomar" (gerado por scripts/cadencia_retomada.py na base de teste)
    const cadencia = document.getElementById('cardCadencia');
    if (!cadencia || cadencia.hidden || !/follow-ups medidos/.test(cadencia.textContent)) problemas.push('cartão "Quando retomar" não apareceu');

    // 5. Modo Atender no pós-venda: só aqui aparece "Contato de pós-venda feito"; registrar tira o cliente da lista
    document.querySelector('[data-pill-grupo="posvenda"]').click();
    await espera(300);
    document.getElementById('btnAtenderFila').click();
    await espera(600);
    const nome = document.getElementById('atNome')?.textContent || '';
    if (!nome.includes('Wagner')) problemas.push(`Atender do pós-venda começou por "${nome}", e não pela satisfação (Wagner)`);
    if (!document.querySelector('.at-resultado[data-resultado="pos_venda"]')) problemas.push('Atender sem o resultado "Contato de pós-venda feito"');
    if (!/avaliação/.test(document.querySelector('.mensagem-texto')?.textContent || '')) problemas.push('mensagem de pós-venda sem o pedido de avaliação');
    if (celular && getComputedStyle(document.querySelector('.atender-corpo')).gridTemplateColumns.split(' ').length > 1) problemas.push('Atender em duas colunas no celular');
    const antes = document.getElementById('atPosicao').textContent;
    document.querySelector('.at-resultado[data-resultado="pos_venda"]')?.click();
    await espera(1200);
    const depois = document.getElementById('atPosicao').textContent;
    const total = s => parseInt((s || '').split(' de ')[1] || '0', 10);
    if (total(depois) !== total(antes) - 1) problemas.push(`registro de pós-venda não tirou o cliente da lista (${antes} → ${depois})`);
    document.getElementById('atFechar').click();
    await espera(300);
    // desfaz o registro para a próxima rodada (celular) encontrar a mesma base
    const wagner = D.conversas.find(c => c.nome === 'Wagner Comprou');
    if (wagner) await fetch('/api/retomadas', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: wagner.id, desfazer: true }) });

    // 6. Ficha com a conversa no formato do WhatsApp
    await abrirAba('leads');
    document.querySelector('#leadsTableBody tr')?.click();
    await espera(900);
    const conversa = document.getElementById('mConversa');
    if (!conversa || !conversa.querySelector('.msg') || !conversa.querySelector('.wa-dia')) problemas.push('ficha sem a conversa no formato do WhatsApp');

    // 6b. Ficha aberta pelo Explorar Leads: ← → passam para o contato anterior e o próximo da lista filtrada
    {
        const tecla = key => (document.activeElement || document.body).dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true }));
        const nomeNaFicha = () => document.getElementById('mNome')?.textContent;
        const posicao = () => document.getElementById('mPosicao')?.textContent || '';
        const nav = document.getElementById('mNav');
        if (!nav || nav.hidden) problemas.push('ficha do Explorar Leads sem os botões de anterior e próximo');
        else if (filteredLeads.length > 1) {
            if (!/^1 de /.test(posicao()) || !document.getElementById('mAnterior').disabled) problemas.push(`ficha do 1º lead não mostra "1 de ..." com o anterior desligado: "${posicao()}"`);
            tecla('ArrowRight');
            await espera(300);
            if (modalLeadId !== filteredLeads[1].id || nomeNaFicha() !== filteredLeads[1].nome || !/^2 de /.test(posicao())) problemas.push(`seta → não abriu o 2º lead da lista (ficha: "${nomeNaFicha()}", posição "${posicao()}")`);
            tecla('ArrowLeft');
            await espera(300);
            if (modalLeadId !== filteredLeads[0].id) problemas.push(`seta ← não voltou para o 1º lead (ficha: "${nomeNaFicha()}")`);
            tecla('ArrowLeft');   // no primeiro, ← não faz nada
            await espera(200);
            if (modalLeadId !== filteredLeads[0].id) problemas.push('seta ← no 1º lead saiu da ficha dele');
            document.getElementById('mProximo').click();
            await espera(300);
            if (modalLeadId !== filteredLeads[1].id) problemas.push('botão "Próximo contato" não abriu o 2º lead');
        }
        document.querySelector('#leadModal .modal-close')?.click();
        await espera(300);
        // Aberta de outro lugar (busca, fila, estoque), a ficha não tem lista para andar
        openLeadModal(filteredLeads[0]?.id);
        await espera(300);
        if (!document.getElementById('mNav')?.hidden) problemas.push('ficha aberta fora do Explorar Leads mostra anterior e próximo');
        tecla('ArrowRight');
        await espera(200);
        if (filteredLeads[0] && modalLeadId !== filteredLeads[0].id) problemas.push('seta → trocou a ficha aberta fora do Explorar Leads');
    }
    document.querySelector('#leadModal .modal-close')?.click();
    await espera(300);

    // 6b2. Revisão da classificação (revisao_classificacao.py, no 03): o campo corrigido mostra o selo "revisado" com o
    // valor original da IA no title (a base sintética tem conversas só com mensagem automática que a IA simulada
    // chama de SEM_RESPOSTA_LEAD); ficha sem revisão não mostra selo
    {
        const revisada = D.conversas.find(c => c.revisao && c.revisao.campos && c.revisao.campos.gargalo);
        const intacta = D.conversas.find(c => !c.revisao);
        const fechar = async () => { document.querySelector('#leadModal .modal-close')?.click(); await espera(300); };
        if (!revisada) problemas.push('base sintética sem conversa revisada pela camada de revisão');
        else {
            openLeadModal(revisada.id);
            await espera(300);
            const selo = document.querySelector('#mGargalo .selo-revisado');
            const original = BOTTLENECK_LABELS[revisada.revisao.campos.gargalo] || revisada.revisao.campos.gargalo;
            if (!selo || !selo.title.includes(original)) problemas.push(`ficha revisada sem o selo com o gargalo original: "${selo ? selo.title : ''}"`);
            await fechar();
        }
        if (intacta) {
            openLeadModal(intacta.id);
            await espera(300);
            if (document.querySelector('#leadModal .selo-revisado')) problemas.push('ficha sem revisão mostra o selo "revisado"');
            await fechar();
        }
    }

    // 6c. Ficha aberta por Oportunidades: na lista, ← → andam pela fila inteira (a tabela troca de página junto);
    // no quadro, pelos cartões da mesma coluna
    {
        const tecla = key => (document.activeElement || document.body).dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true }));
        const fechar = async () => { document.querySelector('#leadModal .modal-close')?.click(); await espera(300); };
        await abrirAba('opportunities');
        document.getElementById('btnViewLista')?.click();
        await espera(300);
        const ids = oppListaIds.slice();
        document.querySelector('#oppBody tr[data-ficha]')?.click();
        await espera(500);
        if (ids.length < 2) problemas.push(`fila de Oportunidades curta demais para testar as setas (${ids.length})`);
        else if (document.getElementById('mNav').hidden || !document.getElementById('mPosicao').textContent.startsWith(`1 de ${ids.length}`)) {
            problemas.push(`ficha aberta por Oportunidades sem "1 de ${ids.length}": "${document.getElementById('mPosicao').textContent}"`);
        } else {
            tecla('ArrowRight');
            await espera(300);
            if (modalLeadId !== ids[1]) problemas.push('seta → na ficha de Oportunidades não abriu o 2º cliente da fila');
        }
        await fechar();
        // Fila longa (todos os grupos, prioridades e dias) para passar da 1ª para a 2ª página
        const filtroFila = (grupo, prio, janela) => {
            document.getElementById('oppPrioridade').value = prio;
            document.getElementById('oppJanela').value = janela;
            const sel = document.getElementById('oppGrupo');
            sel.value = grupo;
            sel.dispatchEvent(new Event('change'));
        };
        filtroFila('todas', 'alta,media,baixa', '');
        await espera(400);
        const longa = oppListaIds.slice();
        if (longa.length <= OPP_PAGE_SIZE) problemas.push(`fila de Oportunidades sem 2ª página para testar as setas (${longa.length})`);
        else {
            const ids = longa;
            // do último da 1ª página para o 1º da 2ª: a tabela acompanha e o foco volta para a linha dele
            document.querySelector(`#oppBody tr[data-ficha="${CSS.escape(ids[OPP_PAGE_SIZE - 1])}"]`)?.click();
            await espera(500);
            tecla('ArrowRight');
            await espera(500);
            if (modalLeadId !== ids[OPP_PAGE_SIZE] || oppPage !== 2) problemas.push(`seta → no fim da página de Oportunidades não foi para o 1º da página 2 (página ${oppPage})`);
            await fechar();
            if (!document.activeElement?.closest(`#oppBody tr[data-ficha="${CSS.escape(ids[OPP_PAGE_SIZE])}"]`)) problemas.push('ao fechar a ficha, o foco não voltou para a linha do último cliente visto em Oportunidades');
        }
        filtroFila('fila_hoje', 'alta,media', '7');
        await espera(300);
        document.getElementById('btnViewKanban')?.click();
        await espera(400);
        const coluna = [...document.querySelectorAll('#oppKanban .opp-kanban-col')].find(col => col.querySelectorAll('.opp-kanban-card').length >= 2);
        if (coluna) {
            const cartoes = [...coluna.querySelectorAll('.opp-kanban-card')].map(el => el.dataset.ficha);
            coluna.querySelector('.opp-kanban-card .opp-kanban-card-name').click();
            await espera(500);
            if (!document.getElementById('mPosicao').textContent.startsWith(`1 de ${cartoes.length}`)) problemas.push(`ficha aberta pelo quadro não mostra "1 de ${cartoes.length}" da coluna: "${document.getElementById('mPosicao').textContent}"`);
            tecla('ArrowRight');
            await espera(300);
            if (modalLeadId !== cartoes[1]) problemas.push('seta → na ficha aberta pelo quadro não foi para o próximo cartão da coluna');
            await fechar();
        }
        document.getElementById('btnViewLista')?.click();
        await espera(300);
    }

    // 7. Aba Motos: estoque em dinheiro e onde investir
    await abrirAba('products');
    await espera(400);
    const dinheiro = document.getElementById('dinheiroInfo')?.textContent || '';
    if (!/perderam por falta/.test(dinheiro)) problemas.push(`estoque em dinheiro sem as perdas por falta: "${dinheiro.slice(0, 120)}"`);
    const modelos = (document.getElementById('tblDinheiroModelos')?.innerText || '').toUpperCase();
    if (!modelos.includes('CB 650') || !modelos.includes('COMPRAR')) problemas.push('lista de compra sem a CB 650R para comprar');
    if (!document.querySelector('#tblDinheiroReducoes tbody tr td.num')) problemas.push('sem a tabela de efeito das reduções de preço');
    if (!/compradores/.test(document.getElementById('investirCanaisInfo')?.textContent || '')) problemas.push('cartão "Onde investir em anúncio" vazio');

    // 8. Menu lateral (computador): os ícones não mudam de lugar entre fechado e aberto
    if (!celular) {
        const menu = document.querySelector('.app-sidebar');
        const lugares = () => [...menu.querySelectorAll('.tab-svg, .logo-mark')].map(e => { const b = e.getBoundingClientRect(); return `${Math.round(b.x)},${Math.round(b.y)}`; }).join(' ');
        menu.style.transition = 'none';
        menu.style.width = '60px'; menu.offsetHeight; const fechado = lugares();
        menu.style.width = '248px'; menu.offsetHeight; const aberto = lugares();
        menu.style.width = ''; menu.offsetHeight;   // volta sem animação antes de medir o rodapé
        if (fechado !== aberto) problemas.push('ícones do menu mudam de lugar ao abrir');
        window.scrollTo({ top: document.documentElement.scrollHeight, behavior: 'instant' });
        await espera(100);
        const m = menu.getBoundingClientRect(), rodape = document.querySelector('.footer').getBoundingClientRect();
        if (m.bottom < innerHeight - 1 || rodape.left < m.right - 1) problemas.push(`menu termina antes do rodapé ou o rodapé passa por baixo dele (menu até ${Math.round(m.bottom)} e ${Math.round(m.right)} px; rodapé a partir de ${Math.round(rodape.left)} px)`);
        menu.style.transition = '';
        window.scrollTo({ top: 0, behavior: 'instant' });
    }

    // 8a. Revisão do dono (2026-10-21): fila sem o bloco de indicadores e com todos os atalhos à vista; estoque com espaço
    // entre a busca e as motos; Visão Geral em Hoje e Análises, com a movimentação da loja nas Análises; origem dos dados
    // no balão do ponto de conexão
    await abrirAba('opportunities');
    if (!document.getElementById('queueMetrics').hidden) problemas.push('fila ainda mostra o bloco de indicadores');
    const atalhos = document.getElementById('oppPillsBar');
    if (!celular && atalhos.scrollWidth > atalhos.clientWidth + 1) problemas.push('atalhos da fila rolam de lado em vez de quebrar linha (computador)');
    if (celular && atalhos.getBoundingClientRect().height > 60) problemas.push('atalhos da fila em várias linhas no celular (devem rolar de lado)');
    await abrirAba('stock');
    await espera(600);
    const grade = document.getElementById('estGrade'), busca = document.querySelector('.est-ferramentas');
    if (grade && busca && grade.getBoundingClientRect().top - busca.getBoundingClientRect().bottom < 8) problemas.push('grade de motos colada na barra de busca do estoque');
    // 8b. Foto do card sempre quadrada (2026-10-27): o site passou a ter fotos em pé e deitadas, e uma foto alta
    // esticava a caixa (o card é uma coluna flex). A base sintética não tem foto: os cards de teste entram aqui.
    if (grade) {
        const svg = (w, h) => 'data:image/svg+xml,' + encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}"><rect width="${w}" height="${h}" fill="gray"/></svg>`);
        const teste = document.createElement('div');
        teste.className = 'estoque-grade';
        teste.innerHTML = [[600, 1100], [1200, 600], [800, 800]].map(([w, h]) =>
            `<article class="estoque-card"><a class="estoque-foto" href="#"><img src="${svg(w, h)}" alt=""></a><div class="estoque-corpo"><p>x</p></div></article>`).join('');
        grade.after(teste);
        await Promise.all([...teste.querySelectorAll('img')].map(i => i.decode().catch(() => {})));
        const caixas = [...teste.querySelectorAll('.estoque-foto')].map(a => a.getBoundingClientRect());
        if (caixas.some(c => Math.abs(c.width - c.height) > 1 || Math.abs(c.height - caixas[0].height) > 1))
            problemas.push('fotos do estoque não ficam quadradas e do mesmo tamanho: ' + caixas.map(c => `${Math.round(c.width)}x${Math.round(c.height)}`).join(', '));
        teste.remove();
    }
    // 8c. Instagram de cada moto (specs/008 T12, 2026-10-28): posts, soma das visualizações e último post, vindos do
    // ig-intel (na base sintética, números inventados pelo servidor do sandbox, achados pelo endereço do anúncio).
    // Card novo (pedido do dono, 2026-10-28): quadro de números (interessados, site e Instagram), um selo só na foto,
    // botões numa fileira e o PDF do dossiê baixado direto, sem abrir outra página
    {
        for (let i = 0; i < 20 && !document.querySelector('#estGrade .estoque-instagram'); i++) await espera(150);
        const colunas = [...document.querySelectorAll('#estGrade .estoque-quadro .estoque-instagram')];
        if (!colunas.length) problemas.push('cards do estoque sem a coluna do Instagram');
        else if (!colunas.some(l => /visualizaç/.test(l.textContent))) problemas.push('coluna do Instagram sem a soma das visualizações');
        const cards = [...document.querySelectorAll('#estGrade .estoque-card')];
        // Ficha da moto (pedido do dono, 2026-10-28): o clique no card abre o painel lateral com a moto; "Posts (N)"
        // abre a ficha já na parte do Instagram, com os N posts (lidos na hora, aqui inventados pelo servidor) e o
        // de maior alcance marcado "mais visto"
        {
            const lateral = document.getElementById('drawerCampanhaEstoque');
            const fechar = async () => { document.getElementById('btnFecharDrawerCampanha').click(); await espera(350); };
            const comFicha = cards.find(c => c.dataset.url);
            if (!comFicha) problemas.push('card do estoque sem a ficha da moto');
            else {
                comFicha.querySelector('.estoque-preco').click();
                await espera(450);
                if (!lateral.classList.contains('open') || !/Ficha da moto/.test(document.getElementById('drawerCampanhaTag').textContent))
                    problemas.push('clique no card não abre a ficha da moto');
                else if (!lateral.querySelector('#fichaProcura') || !lateral.querySelector('#fichaInstagram'))
                    problemas.push('ficha da moto sem a procura ou sem o Instagram');
                await fechar();
            }
            const botaoPosts = document.querySelector('#estGrade [data-est-acao="posts"]');
            if (!botaoPosts) problemas.push('card com post no Instagram sem o botão "Posts"');
            else {
                const n = +(/\((\d+)\)/.exec(botaoPosts.textContent) || [])[1];
                botaoPosts.click();
                for (let i = 0; i < 20 && !lateral.querySelector('#fichaPosts .ficha-posts'); i++) await espera(150);
                await espera(200);
                const posts = [...lateral.querySelectorAll('#fichaPosts .ficha-post')];
                const caixa = document.getElementById('drawerCampanhaBody'), corpo = caixa.getBoundingClientRect();
                const parte = lateral.querySelector('#fichaInstagram')?.getBoundingClientRect();
                // no alto do painel, ou o mais alto que dá (ficha curta, que não rola até lá)
                const noFim = caixa.scrollTop >= caixa.scrollHeight - caixa.clientHeight - 2;
                if (posts.length !== n) problemas.push(`ficha com ${posts.length} post(s) e o botão dizia ${n}`);
                if (n >= 2 && lateral.querySelectorAll('#fichaPosts .ficha-post-mais-visto').length !== 1) problemas.push('ficha sem um "mais visto" só');
                if (posts.some(p => p.tagName === 'A' && !p.href.startsWith('https://www.instagram.com/'))) problemas.push('post da ficha com link fora do Instagram');
                if (!parte || parte.top < corpo.top - 2 || parte.top > corpo.bottom - 40 || (parte.top > corpo.top + 60 && !noFim))
                    problemas.push('"Posts" não abre a ficha na parte do Instagram');
                await fechar();
            }
            if (lateral.classList.contains('open') || !document.getElementById('drawerCampanhaBackdrop').hidden) problemas.push('ficha da moto não fecha');
        }
        if (cards.some(c => !c.querySelector('.estoque-quadro .estoque-quadro-interesse'))) problemas.push('card do estoque sem o quadro de números');
        if (cards.some(c => c.querySelectorAll('.estoque-tags-foto .tag-mini').length > 1)) problemas.push('card do estoque com mais de um selo na foto');
        if (cards.some(c => /giro rápido/.test(c.textContent))) problemas.push('card do estoque ainda com o selo "giro rápido"');
        if (cards.some(c => /sem post há/.test(c.querySelector('.estoque-tags-foto')?.textContent || '')
            && /^sem post$/.test(c.querySelector('.estoque-instagram .estoque-quadro-valor')?.textContent.trim() || '')))
            problemas.push('moto que nunca teve post com o selo "sem post há N dias" em vez de "nunca postada"');
        if (estoqueAoVivo && cards.some(c => c.querySelector('.tag-dossie') && !c.querySelector('[data-est-acao="pdf"]')))
            problemas.push('card com dossiê aprovado sem o botão de baixar o PDF');
        if (cards.some(c => !c.querySelector('.tag-dossie') && c.querySelector('[data-est-acao="pdf"]')))
            problemas.push('botão de baixar o PDF em moto sem dossiê aprovado');
        // O botão baixa o arquivo com o nome que o servidor deu; se o servidor recusar, o motivo vira aviso e nada
        // é baixado. O servidor aqui é simulado: o teste não baixa nenhum dossiê de verdade
        const fetchOriginal = window.fetch, clickOriginal = HTMLAnchorElement.prototype.click, avisoOriginal = window.mostrarAviso;
        const baixados = [], avisos = [];
        try {
            HTMLAnchorElement.prototype.click = function () { if (this.download) baixados.push(this.download); else clickOriginal.call(this); };
            window.mostrarAviso = t => avisos.push(t);
            window.fetch = async url => (url === '/api/dossie/moto-teste/pdf'
                ? new Response(new Blob(['%PDF-1.4']), { status: 200, headers: { 'Content-Type': 'application/pdf',
                    'Content-Disposition': `attachment; filename="Dossie Teste.pdf"; filename*=UTF-8''Dossi%C3%AA%20Teste.pdf` } })
                : fetchOriginal(url));
            const botao = document.createElement('button');
            botao.innerHTML = 'Baixar PDF';
            await baixarDossiePdf({ slug: 'moto-teste' }, botao);
            if (baixados[0] !== 'Dossiê Teste.pdf') problemas.push(`PDF do dossiê não baixou com o nome do servidor: ${JSON.stringify(baixados)}`);
            if (botao.disabled || botao.innerHTML !== 'Baixar PDF') problemas.push('botão do PDF não volta ao normal depois de baixar');
            window.fetch = async () => new Response(JSON.stringify({ erro: 'O dossiê mudou depois da aprovação.' }),
                { status: 409, headers: { 'Content-Type': 'application/json' } });
            await baixarDossiePdf({ slug: 'moto-teste' }, botao);
            if (baixados.length !== 1) problemas.push('PDF recusado pelo servidor virou arquivo baixado');
            if (!avisos.includes('O dossiê mudou depois da aprovação.')) problemas.push('PDF recusado sem o motivo do servidor no aviso');
        } finally {
            window.fetch = fetchOriginal;
            HTMLAnchorElement.prototype.click = clickOriginal;
            window.mostrarAviso = avisoOriginal;
        }
        if (!/Instagram de /.test(document.getElementById('estFonte').textContent)) problemas.push('origem dos dados do estoque sem a hora do Instagram');
        if (!document.querySelector('#estOrdem option[value="instagram"]') || !document.querySelector('#estSituacao option[value="sempost"]'))
            problemas.push('estoque sem a ordem por visualizações no Instagram ou o filtro "sem post"');
    }
    await abrirAba('overview');
    if (document.getElementById('visaoHoje').hidden || !document.getElementById('visaoAnalises').hidden) problemas.push('Visão Geral não abre em "Hoje"');
    document.querySelector('#content-overview [data-visao="analises"]').click();
    await espera(400);
    const loja = document.getElementById('cardVendasLoja');
    if (document.getElementById('visaoAnalises').hidden) problemas.push('botão "Análises" não troca a vista');
    else if (!loja || loja.hidden || !loja.offsetHeight) problemas.push('Movimentação da loja (RevendaMais) não aparece nas Análises');
    // Conciliação da venda (painel lateral): abre por cima sem deixar a página inerte, e os botões recebem o clique.
    // Antes o fundo escurecido ficava inerte e levava o painel junto: a página parecia congelada.
    const vendaConferir = [...document.querySelectorAll('#tblVendasLoja tbody tr')].find(tr => /possíve/.test(tr.innerText));
    if (!vendaConferir) problemas.push('Movimentação da loja sem a venda "a conferir" da base sintética');
    else {
        vendaConferir.click();
        await espera(400);
        const lateral = document.getElementById('drawerCampanhaEstoque');
        const confirmar = lateral.querySelector('[data-conciliar-venda]');
        const r = confirmar?.getBoundingClientRect();
        const noPonto = r && document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
        if (!confirmar || lateral.closest('[inert]') || !confirmar.contains(noPonto)) problemas.push('painel de conciliação da venda abre travado (botões não recebem o clique)');
        document.getElementById('btnFecharDrawerCampanha').click();
        await espera(300);
        if (!document.getElementById('drawerCampanhaBackdrop').hidden || document.querySelector('.app-shell').inert) problemas.push('painel de conciliação não fecha ou deixa a página inerte');
    }
    document.querySelector('#content-overview [data-visao="hoje"]').click();
    await espera(200);
    const balao = document.querySelector('.page-meta');
    const pontoDados = document.querySelector('.status-botao');
    if (!pontoDados) problemas.push('ponto de conexão sem o balão de origem dos dados');
    else {
        if (balao.querySelector('.header-subtitle').offsetHeight) problemas.push('origem dos dados ainda aparece na página, fora do balão');
        pontoDados.click();
        await espera(200);
        if (!balao.classList.contains('aberta') || !balao.querySelector('.header-subtitle').offsetHeight) problemas.push('balão de origem dos dados não abriu');
        document.body.click();
        await espera(100);
    }

    // 8a2. Vistas das páginas: seletor no alto e submenu no menu lateral, só embaixo da página aberta; o submenu
    // abre a vista; atalho para um cartão de outra vista (Motos → "Análise de giro") troca a vista sozinho
    const VISOES = { overview: ['hoje', 'analises'], opportunities: ['fila', 'resultados'], stock: ['avenda', 'movimento'],
        sellers: ['time', 'qualidade'], products: ['procura', 'compra'] };
    for (const [aba, [primeira, segunda]] of Object.entries(VISOES)) {
        await abrirAba(aba);
        const grupos = [...document.querySelectorAll(`#content-${aba} > [data-visao-grupo]`)];
        const visivel = () => grupos.filter(g => !g.hidden).map(g => g.dataset.visaoGrupo).join(',');
        if (visivel() !== primeira) { problemas.push(`${aba}: abre na vista "${visivel()}", e não em "${primeira}"`); continue; }
        if (!document.querySelector(`#content-${aba} > .visao-switch [data-visao="${segunda}"]`)) problemas.push(`${aba}: sem o seletor de vistas`);
        const subsAbertos = [...document.querySelectorAll('.nav-sub')].filter(sub => !sub.hidden).map(sub => sub.dataset.subDe);
        if (subsAbertos.join() !== aba) problemas.push(`${aba}: submenu aberto em "${subsAbertos.join()}"`);
        const itemMenu = document.querySelector(`.nav-sub[data-sub-de="${aba}"] [data-visao="${segunda}"]`);
        if (!itemMenu) { problemas.push(`${aba}: submenu sem a vista "${segunda}"`); continue; }
        itemMenu.click();
        await espera(250);
        if (visivel() !== segunda) problemas.push(`${aba}: o submenu não abriu a vista "${segunda}"`);
        if (!itemMenu.classList.contains('active')) problemas.push(`${aba}: item do submenu não ficou marcado`);
        document.querySelector(`#content-${aba} > .visao-switch [data-visao="${primeira}"]`).click();
        await espera(150);
        if (visivel() !== primeira) problemas.push(`${aba}: o seletor não voltou para "${primeira}"`);
    }
    // Clicar numa página do menu abre sempre a primeira vista dela (pedido do dono em 2026-10-22)
    await abrirAba('products');
    document.querySelector('.nav-sub[data-sub-de="products"] [data-visao="compra"]').click();
    await espera(150);
    await abrirAba('stock');
    await abrirAba('products');
    if (document.getElementById('visaoProcura').hidden) problemas.push('Motos: voltar pela aba não abriu a primeira vista (Procura)');
    document.querySelector('.nav-sub[data-sub-de="products"] [data-visao="compra"]').click();
    await espera(150);
    await abrirAba('products');
    if (document.getElementById('visaoProcura').hidden) problemas.push('Motos: clicar na própria aba não voltou para a primeira vista');
    document.getElementById('btnScrollGiro')?.click();
    await espera(300);
    if (document.getElementById('visaoCompra').hidden) problemas.push('Motos: "Análise de giro" não abriu a vista Compra e investimento');
    document.querySelector('#content-products > .visao-switch [data-visao="procura"]').click();
    await espera(150);

    // 8a3. Relatório do dia: subpágina da Visão Geral (pedido do dono em 2026-11-09), não mais aba do cartão do Time.
    // Sem login o painel é do gerente, que vê a subpágina; abrir desenha a tabela do dia
    if (document.querySelector('#cardDesempenhoTime [data-time-vista="dia"], #cardDesempenhoTime #vistaDia')) problemas.push('Relatório do dia ainda no cartão do Time');
    await abrirAba('overview');
    const abaDia = document.querySelector('#content-overview > .visao-switch [data-visao="dia"]');
    const menuDia = document.querySelector('.nav-sub[data-sub-de="overview"] [data-visao="dia"]');
    if (!abaDia || abaDia.hidden || !menuDia || menuDia.hidden) problemas.push('Visão Geral sem a subpágina "Relatório do dia" (no seletor e no menu)');
    else {
        menuDia.click();
        await espera(300);
        const vistaDia = document.getElementById('visaoDia');
        // Com 4 vistas o seletor não cabe no celular: ele rola dentro dele e a vista aberta fica inteira na tela
        const bAtivo = abaDia.getBoundingClientRect();
        if (bAtivo.left < -1 || bAtivo.right > innerWidth + 1) problemas.push(`botão "Relatório do dia" fora da tela (${Math.round(bAtivo.left)} a ${Math.round(bAtivo.right)} de ${innerWidth} px)`);
        if (!vistaDia || vistaDia.hidden) problemas.push('o menu não abriu o Relatório do dia');
        else {
            if (!document.querySelector('#tblRelDia thead th')) problemas.push('Relatório do dia sem a tabela por vendedor');
            if (!document.getElementById('relDiaResumo').textContent.trim()) problemas.push('Relatório do dia sem o resumo do dia');
            if (!document.getElementById('relDia').value) problemas.push('Relatório do dia sem o dia escolhido');
        }
        document.querySelector('#content-overview > .visao-switch [data-visao="hoje"]').click();
        await espera(150);
    }

    // 8b. Menu recolhido: um traço no lugar dos títulos das seções
    if (!celular && document.body.classList.contains('menu-recolhido')) {
        const traco = getComputedStyle(document.querySelector('.nav-secao'), '::before');
        if (traco.content === 'none' || traco.opacity !== '1') problemas.push('menu recolhido sem o traço no lugar do título da seção');
    }

    // 8c. Trocar de tela abre do topo
    await abrirAba('overview');
    window.scrollTo({ top: 600, behavior: 'instant' });
    await abrirAba('sellers');
    if (scrollY > 0) problemas.push(`tela nova abriu rolada (${Math.round(scrollY)} px)`);

    // 8d. Metas do mês como terceira aba do cartão do time
    const abaMetas = document.querySelector('#cardDesempenhoTime [data-time-vista="metas"]');
    if (!abaMetas) problemas.push('cartão do time sem a aba "Metas do mês"');
    else {
        abaMetas.click();
        await espera(200);
        if (document.getElementById('vistaMetas').hidden || !document.getElementById('vistaAvaliacao')?.hidden) problemas.push('aba Metas não trocou a vista do cartão do time');
        if (!document.querySelector('#tblMetas tfoot tr')) problemas.push('aba Metas sem a tabela de metas');
        document.querySelector('#cardDesempenhoTime [data-time-vista="avaliacao"]')?.click();
        await espera(100);
    }

    // 8g. Avaliação do atendimento (spec 018) no lugar do ranking pela nota da IA (tests/avaliacao_verificacoes.js)
    if (typeof window.__verificarAvaliacao !== 'function') problemas.push('tests/avaliacao_verificacoes.js não foi carregado');
    else problemas.push(...await window.__verificarAvaliacao({ celular }));
    await abrirAba('sellers');

    // 8e. Filtro de 90 dias (13 semanas): as barras do cartão de vendas cabem no cartão
    const presetAntes = document.querySelector('.gf-preset.active');
    const p90 = [...document.querySelectorAll('.gf-preset')].find(b => /90/.test(b.textContent));
    if (p90) {
        p90.click();
        await abrirAba('overview');
        await espera(300);
        const barras = document.querySelector('.mini-day-bars');
        const cartao = barras?.closest('.cmd-card')?.getBoundingClientRect();
        const fora = barras ? [...barras.children].filter(c => c.getBoundingClientRect().right > cartao.right + 0.5).length : 0;
        if (!barras || barras.children.length < 12) problemas.push('cartão de vendas sem as barras semanais no filtro de 90 dias');
        else if (fora) problemas.push(`${fora} barra(s) do cartão de vendas saem do cartão no filtro de 90 dias`);
        presetAntes?.click();
        await espera(300);
    }

    // 8f. Botão "Hoje" (pedido do dono em 2026-11-06): marca só o dia de hoje (o relógio do teste está no dia da base) e,
    //     no Atendimento, o placar conta o que o time fez no dia pela data da mensagem, com cliente antigo junto
    const pHoje = document.querySelector('.gf-preset[data-dias="hoje"]');
    if (!pHoje) problemas.push('sem o botão "Hoje" no topo');
    else {
        const antes = document.querySelector('.gf-preset.active');
        pHoje.click();
        await abrirAba('sellers');
        await espera(300);
        if (G.de !== hojeISO() || G.ate !== hojeISO() || !pHoje.classList.contains('active')) problemas.push(`"Hoje" marcou ${G.de} a ${G.ate}`);
        const cab = [...document.querySelectorAll('#tblVendedores thead th')].map(th => th.textContent.trim());
        // Início–fim (2026-11-09): a 1ª e a última mensagem de cada um no dia
        if (cab.slice(1, 5).join('|') !== 'Conversas|Mensagens|Início–fim|Leads novos') problemas.push(`placar com as colunas ${cab.slice(1, 5).join(', ')}`);
        const horario = document.querySelector('#tblVendedores tfoot td:nth-child(4)')?.textContent || '';
        if (!/^\d{2}:\d{2}–\d{2}:\d{2}/.test(horario.trim())) problemas.push(`placar do dia sem o início e o fim do time: "${horario.trim()}"`);
        const frase = document.getElementById('atividadeTime')?.textContent || '';
        const noRodape = parseInt(document.querySelector('#tblVendedores tfoot td:nth-child(2)')?.textContent || '', 10);
        if (!/conversas? com mensagem do time hoje/.test(frase) || !(noRodape > 0)) problemas.push(`placar do dia vazio: "${frase.slice(0, 80)}" / ${noRodape}`);
        antes?.click();
        await espera(300);
    }
    if (shortName('Equipe (app do Instagram)') !== 'App do Instagram') problemas.push(`nome curto da conta do Instagram: "${shortName('Equipe (app do Instagram)')}"`);

    // 12. Listas vazias com a ação que resolve, e metas com erro no cartão e confirmação (bateria de usabilidade,
    //     FS7-003 e FS7-006, 2026-11-04)
    if (!celular) {
        await abrirAba('opportunities');
        const buscaFila = document.getElementById('oppBusca');
        buscaFila.value = 'zzzz-nenhum';
        buscaFila.dispatchEvent(new Event('input', { bubbles: true }));
        await espera(400);
        const ampliar = document.querySelector('#oppBody [data-fila-ampliar]');
        if (!ampliar) problemas.push('fila vazia sem o botão "Ver todas as abertas"');
        ampliar?.click();
        await espera(300);
        if (buscaFila.value || document.getElementById('oppGrupo').value !== 'todas') problemas.push('"Ver todas as abertas" não ampliou a fila');
        await abrirAba('leads');
        const buscaLeads = document.getElementById('filterSearch');
        buscaLeads.value = 'zzzz-nenhum';
        buscaLeads.dispatchEvent(new Event('input', { bubbles: true }));
        await espera(500);
        const limparLeads = document.querySelector('#leadsTableBody [data-leads-limpar]');
        if (!limparLeads) problemas.push('Explorar Leads vazio sem o botão "Limpar filtros"');
        limparLeads?.click();
        await espera(400);
        if (buscaLeads.value || !document.querySelector('#leadsTableBody tr[data-ficha]')) problemas.push('"Limpar filtros" do Explorar Leads vazio não trouxe os leads');
        await abrirAba('stock');
        const buscaEst = document.getElementById('estBusca');
        buscaEst.value = 'zzzz-nenhum';
        buscaEst.dispatchEvent(new Event('input', { bubbles: true }));
        await espera(400);
        const limparEst = document.querySelector('#estGrade [data-est-limpar]');
        if (!limparEst) problemas.push('Estoque vazio sem o botão "Limpar filtros"');
        limparEst?.click();
        await espera(300);
        if (buscaEst.value) problemas.push('"Limpar filtros" do Estoque vazio não limpou a busca');
        // Metas: falha mostra o erro no cartão (não um alert); sucesso mostra a confirmação
        if (podeEditarMetas()) {
            await abrirAba('sellers');
            renderMetas();
            document.querySelector('#metasAcoes [data-metas="editar"]')?.click();
            await espera(200);
            const fetchMetas = window.fetch, alertMetas = window.alert;
            let alertou = false;
            window.alert = () => { alertou = true; };
            window.fetch = (url, op = {}) => (op.method === 'POST' ? Promise.reject(new TypeError('Failed to fetch')) : fetchMetas(url, op));
            try {
                document.querySelector('#metasAcoes [data-metas="salvar"]')?.click();
                await espera(1200);
            } finally {
                window.fetch = fetchMetas;
                window.alert = alertMetas;
            }
            const erroMetas = document.querySelector('#metasAcoes .form-erro');
            if (alertou || !erroMetas || erroMetas.hidden) problemas.push('erro ao salvar metas não aparece no cartão');
            if (erroMetas && /\.\.$/.test(erroMetas.textContent)) problemas.push('erro das metas termina com dois pontos');
            await sincronizar();
            document.querySelector('#metasAcoes [data-metas="salvar"]')?.click();
            await espera(1200);
            const avisoMetas = document.getElementById('aviso');
            if (avisoMetas.hidden || !/^Metas de .* salvas\.$/.test(avisoMetas.textContent)) problemas.push(`salvar metas sem a confirmação ("${avisoMetas.textContent}")`);
        }
    }

    // 9. Tema claro com as cores da Apple (a página pode abrir em qualquer tema: vai para o claro e volta)
    const temaInicial = document.documentElement.dataset.theme;
    if (temaInicial !== 'light') document.getElementById('btnTema').click();
    await espera(200);
    if (getComputedStyle(document.body).backgroundColor !== 'rgb(242, 242, 247)') problemas.push(`tema claro sem o fundo da Apple: ${getComputedStyle(document.body).backgroundColor}`);
    if (temaInicial !== 'light') document.getElementById('btnTema').click();

    // 11. Celular: espaço útil (revisão do celular, 2026-11-04)
    if (celular) {
        await abrirAba('opportunities');
        document.querySelector('[data-pill-grupo="todas"]')?.click();
        await espera(300);
        scrollTo(0, 0);
        await espera(200);
        // a. A fila abre com um cliente à vista, acima da barra de baixo, em cartão compacto (era 1 por tela, 501 px)
        const linha = document.querySelector('#oppBody tr');
        const barraDeBaixo = document.getElementById('tabbar').getBoundingClientRect().top;
        const topoLinha = linha ? Math.round(linha.getBoundingClientRect().top) : null;
        if (topoLinha === null || topoLinha >= barraDeBaixo) problemas.push(`fila no celular abre sem cliente à vista (1º em y=${topoLinha}, barra em ${Math.round(barraDeBaixo)})`);
        const alturas = [...document.querySelectorAll('#oppBody tr')].slice(0, 5).map(t => Math.round(t.getBoundingClientRect().height));
        if (alturas.some(a => a > 320)) problemas.push(`cartão da fila alto demais no celular: ${alturas.join(', ')} px`);
        // b. Grupo, prioridade e janela atrás do "Ajustar"
        if (document.getElementById('oppGrupo').getClientRects().length) problemas.push('fila no celular mostra o "Mostrar" sem tocar em Ajustar');
        document.getElementById('oppAjustar').click();
        await espera(100);
        if (!document.getElementById('oppGrupo').getClientRects().length) problemas.push('"Ajustar" não abriu grupo, prioridade e janela');
        document.getElementById('oppAjustar').click();
        await espera(100);
        // c. Ao rolar, só a linha do título e dos botões fica presa; período e Filtros saem da tela
        scrollTo(0, 800);
        await espera(300);
        const titulo = document.getElementById('pageTitle').getBoundingClientRect();
        const periodos = document.querySelector('.filter-bar').getBoundingClientRect();
        if (Math.abs(titulo.top) > 1 || titulo.height > 80) problemas.push(`título não ficou preso no topo ao rolar (topo ${Math.round(titulo.top)}, altura ${Math.round(titulo.height)})`);
        if (periodos.bottom > titulo.bottom) problemas.push('período e Filtros continuam presos no topo ao rolar');
        scrollTo(0, 0);
        await espera(200);
        // d. Atender: no celular em passos (spec 019, frente D: 1 ler, 2 responder, 3 registrar). O botão fixo leva ao
        //    próximo passo até o registro e some nele; observação antes dos botões e o erro da gravação à vista
        document.getElementById('btnAtenderFila').click();
        await espera(800);
        const ir = document.getElementById('atIrRegistro');
        if (ir.hidden || !ir.getClientRects().length) problemas.push('Atender no celular sem o botão fixo do próximo passo');
        for (let i = 0; i < 3 && !ir.hidden; i++) { ir.click(); await espera(500); }
        const registro = document.querySelector('#atCorpo .at-registro').getBoundingClientRect();
        if (registro.top < 0 || registro.top > innerHeight - 100) problemas.push(`o botão fixo não levou ao registro (topo em ${Math.round(registro.top)})`);
        if (!ir.hidden) problemas.push('botão fixo continua na tela com o registro à vista');
        if (document.getElementById('atObs').getBoundingClientRect().top > document.querySelector('.at-resultado').getBoundingClientRect().top) {
            problemas.push('Atender no celular com a observação depois dos botões, que gravam no toque');
        }
        // Gravação que falha (só nesta página: o POST não sai): antes o aviso ficava abaixo da borda da tela
        const fetchOriginal = window.fetch;
        window.fetch = (url, op = {}) => (op.method === 'POST' ? Promise.reject(new TypeError('Failed to fetch')) : fetchOriginal(url, op));
        try {
            const botao = document.querySelector('.at-resultado[data-resultado="tentativa"]');
            botao.scrollIntoView({ block: 'center' });
            await espera(200);
            botao.click();
            await espera(1500);
        } finally {
            window.fetch = fetchOriginal;
        }
        const erro = document.getElementById('atErro');
        const caixa = erro.getBoundingClientRect();
        if (erro.hidden || caixa.top < 0 || caixa.bottom > innerHeight + 1) problemas.push(`erro da gravação no Atender fora da tela (${Math.round(caixa.top)}–${Math.round(caixa.bottom)} de ${innerHeight})`);
        document.getElementById('atFechar').click();
        await espera(300);
        await sincronizar();   // a falha simulada marcou a conexão como caída

        // e. Segunda rodada (2026-11-04): botões da fila com nome, faixa de grupos esmaecida, sem Kanban no celular
        await abrirAba('opportunities');
        document.querySelector('[data-pill-grupo="todas"]')?.click();
        await espera(300);
        const rotulo = document.querySelector('#oppBody .cell-actions .acao-rotulo');
        if (!rotulo || !rotulo.getClientRects().length) problemas.push('botões da fila sem o nome embaixo do ícone no celular');
        if (document.querySelector('#oppBody [data-action="msg"] use[href="#i-mail"]')) problemas.push('copiar a mensagem ainda com o envelope (parece e-mail)');
        const faixa = document.getElementById('oppPillsBar');
        faixa.scrollLeft = 0;
        bordasDaFaixa(faixa);
        if (faixa.scrollWidth > faixa.clientWidth && !faixa.classList.contains('mais-a-direita')) problemas.push('faixa de grupos sem a borda esmaecida mostrando que há mais grupos');
        if (getComputedStyle(document.querySelector('.opp-view-switch')).display !== 'none') problemas.push('seletor Lista/Kanban aparece no celular');
        // f. Balão de ajuda não abre com o toque, e nenhum diz "explorar leads" num cartão que filtra outra coisa
        await abrirAba('stock');
        const cartaoKpi = document.querySelector('.kpi-card[data-tip-title]');
        cartaoKpi?.dispatchEvent(new PointerEvent('pointerover', { pointerType: 'touch', bubbles: true, clientX: 100, clientY: 100 }));
        await espera(150);
        const balaoDeAjuda = document.getElementById('saasHoverTooltip');
        if (balaoDeAjuda && !balaoDeAjuda.hidden) problemas.push('balão de ajuda abre com o toque no celular');
        if (document.querySelector('[data-tip-foot*="explorar leads"]')) problemas.push('balão com "Clique para explorar leads detalhados" num cartão que não abre leads');
        // g. Explorar Leads em cartão compacto, sem a planilha e o link do ChatGuru no celular
        await abrirAba('leads');
        const alturasDosLeads = () => [...document.querySelectorAll('#leadsTableBody tr')].slice(0, 5).map(t => Math.round(t.getBoundingClientRect().height));
        const alturasLeads = alturasDosLeads();
        if (alturasLeads.some(a => a > 320)) problemas.push(`cartão do Explorar Leads alto demais no celular: ${alturasLeads.join(', ')} px`);
        // ... também com a fonte mais larga do Linux do CI (o nome comprido quebrava em 2 linhas: 324 px)
        const alturasLargas = await comFonteLarga(async () => alturasDosLeads());
        if (alturasLargas.some(a => a > 320)) problemas.push(`cartão do Explorar Leads alto demais no celular com fonte mais larga: ${alturasLargas.join(', ')} px`);
        if (getComputedStyle(document.getElementById('btnExportCSV')).display !== 'none') problemas.push('Exportar CSV aparece no celular');
        // h. Rótulos da barra de baixo com 12 px, o mínimo do painel
        const rotuloBarra = parseFloat(getComputedStyle(document.querySelector('.tabbar-item')).fontSize);
        if (rotuloBarra < 12) problemas.push(`rótulos da barra de baixo com ${rotuloBarra} px`);
        // i. Ficha: sem o Chat ID, × e setas com 44 px e os 4 botões em duas colunas
        document.querySelector('#leadsTableBody tr .btn-view-lead')?.click();
        await espera(800);
        if (document.querySelector('#mMeta .meta-chat-id')?.getClientRects().length) problemas.push('ficha no celular mostra o Chat ID técnico');
        const fechar = document.getElementById('btnCloseModal').getBoundingClientRect();
        if (fechar.width < 44 || fechar.height < 44) problemas.push(`× da ficha com ${Math.round(fechar.width)}×${Math.round(fechar.height)} px`);
        const colunasBotoes = new Set([...document.querySelectorAll('#leadModal .modal-actions > .btn-action')].map(b => Math.round(b.getBoundingClientRect().left)));
        if (colunasBotoes.size !== 2) problemas.push(`botões da ficha em ${colunasBotoes.size} coluna(s), e não em 2 × 2`);
        closeLeadModal();
        await espera(300);
    }

    // 10. Nomes maliciosos da base não executam
    if (window.__pwned) problemas.push(`código injetado pelo nome do cliente executou (__pwned=${window.__pwned})`);
    return problemas;
};
