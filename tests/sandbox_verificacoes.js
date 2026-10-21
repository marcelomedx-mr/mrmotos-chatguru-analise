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

    // 1. Visual Apple carregado
    if (!/apple-system/.test(getComputedStyle(document.body).fontFamily)) problemas.push('apple.css não carregou (sem a fonte do sistema)');
    if (!document.getElementById('tabbar')) problemas.push('sem a barra de abas do celular');
    if (celular && getComputedStyle(document.getElementById('tabbar')).display === 'none') problemas.push('barra de abas escondida no celular');
    if (!celular && document.querySelectorAll('.nav-secao').length !== 3) problemas.push('menu lateral sem as 3 seções');

    // 2. Aviso de cliente quente sem resposta (caso fixo "Otávio Quente", 18 min esperando)
    const alerta = document.getElementById('alertaQuentes');
    if (!alerta || alerta.hidden || !alerta.textContent.includes('Otávio')) problemas.push('aviso de quente sem resposta não mostrou o caso fixo');
    if (!/^\(\d+\) /.test(document.title)) problemas.push(`título da aba sem o número de quentes: "${document.title}"`);

    // 3. Todas as telas abrem sem rolagem lateral
    for (const aba of ['overview', 'opportunities', 'stock', 'sellers', 'products', 'bottlenecks', 'leads']) {
        await abrirAba(aba);
        if (document.documentElement.scrollWidth > innerWidth + 1) problemas.push(`${aba}: rolagem lateral (${document.documentElement.scrollWidth} > ${innerWidth})`);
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
    // Kanban do recontato tem coluna própria
    document.querySelector('[data-pill-grupo="recontato"]')?.click();
    await espera(200);
    document.getElementById('btnViewKanban')?.click();
    await espera(300);
    if (!document.querySelector('.opp-kanban-col[data-col="recontato"]')) problemas.push('Kanban sem a coluna Recontato');
    document.getElementById('btnViewLista')?.click();
    await espera(200);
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
    document.querySelector('#leadModal .modal-close')?.click();
    await espera(300);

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

    // 9. Tema claro com as cores da Apple (a página pode abrir em qualquer tema: vai para o claro e volta)
    const temaInicial = document.documentElement.dataset.theme;
    if (temaInicial !== 'light') document.getElementById('btnTema').click();
    await espera(200);
    if (getComputedStyle(document.body).backgroundColor !== 'rgb(242, 242, 247)') problemas.push(`tema claro sem o fundo da Apple: ${getComputedStyle(document.body).backgroundColor}`);
    if (temaInicial !== 'light') document.getElementById('btnTema').click();

    // 10. Nomes maliciosos da base não executam
    if (window.__pwned) problemas.push(`código injetado pelo nome do cliente executou (__pwned=${window.__pwned})`);
    return problemas;
};
