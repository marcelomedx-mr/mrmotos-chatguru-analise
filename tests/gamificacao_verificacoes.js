// tests/gamificacao_verificacoes.js — verificações do jogo do atendimento, rodadas DENTRO da página do sandbox.
// tests/gamificacao_smoke.js injeta este arquivo. Espera a base sintética gerada com MRMOTOS_GAMIFICACAO=1 e o relógio
// do navegador em 22/09/2026 17:40 (terça, depois das 16h). O login do sandbox sintético é o gerente; o vendedor que
// joga é simulado trocando vendedorAtual/ehGerenteAtual e o bloco pelo que o servidor manda à carteira.
window.__jogoEsperar = ms => new Promise(r => setTimeout(r, ms));

window.__jogoComoVendedor = function () {
    const b = D.gamificacao;
    const nome = Object.keys(b.vendedores).sort()[0];
    window.__jogoOriginal = window.__jogoOriginal || { bloco: b, vendedor: vendedorAtual, gerente: ehGerenteAtual };
    // o mesmo recorte do gamificacao.bloco_da_carteira (servidor.py): só a própria entrada, sem a análise
    D.gamificacao = { ...b, vendedores: { [nome]: b.vendedores[nome] }, analise: undefined, risco_por_vendedor: undefined };
    vendedorAtual = nome;
    ehGerenteAtual = false;
    return nome;
};

window.__jogoComoGerente = function () {
    const o = window.__jogoOriginal;
    if (!o) return;
    D.gamificacao = o.bloco;
    vendedorAtual = o.vendedor;
    ehGerenteAtual = o.gerente;
};

window.__verificarJogo = async function ({ celular = false } = {}) {
    const problemas = [];
    const espera = window.__jogoEsperar;
    const semRolagemLateral = onde => {
        if (document.documentElement.scrollWidth > window.innerWidth + 1) problemas.push(`${onde}: a página rola de lado (${document.documentElement.scrollWidth}px > ${window.innerWidth}px)`);
    };
    const visao = () => document.getElementById('visaoDesafio');
    const texto = () => visao().innerText;
    const conferirVista = onde => {
        if (/\b[1-9]\s?º|medalha|posição|ranking/i.test(texto())) problemas.push(`${onde}: a vista do jogo mostra posição ou medalha`);
        if (/\p{Extended_Pictographic}/u.test(texto())) problemas.push(`${onde}: emoji na vista do jogo`);
        const fora = [...visao().querySelectorAll('svg')].filter(s => !(s.querySelector('use')?.getAttribute('href') || '').startsWith('#i-'));
        if (fora.length) problemas.push(`${onde}: ${fora.length} ícone(s) fora do sprite`);
        semRolagemLateral(onde);
    };
    if (!D.gamificacao) return ['sem o bloco gamificacao no data.js da base de teste'];

    // 1. Gerente: a vista Desafio abre pelo seletor do Atendimento, com a grade em ordem alfabética, análise e revisão
    document.getElementById('tab-sellers').click();
    await espera(300);
    const botao = document.querySelector('#content-sellers [data-visao-aba="sellers"][data-visao="desafio"]');
    if (!botao || botao.hidden) return [...problemas, 'sem o botão da vista Desafio no Atendimento'];
    botao.click();
    await espera(300);
    if (visao().hidden || !/Meta do time/.test(texto())) problemas.push('a vista Desafio não abriu com a meta do time');
    const nomes = [...visao().querySelectorAll('.jogo-grade-vendedores .jogo-nome')].map(e => e.textContent.trim());
    if (nomes.length < 2) problemas.push(`gerente devia ver um cartão por vendedor (viu ${nomes.length})`);
    if (JSON.stringify(nomes) !== JSON.stringify([...nomes].sort((x, y) => x.localeCompare(y, 'pt-BR')))) problemas.push(`cartões fora da ordem alfabética: ${nomes.join(', ')}`);
    // Spec 018: a análise de cada vendedor é uma só, a da Avaliação do atendimento (o Desafio aponta para ela)
    if (visao().querySelector('.jogo-tabela') || /Análise dos vendedores/.test(texto())) problemas.push('o Desafio ainda tem a análise própria dos vendedores');
    if (!visao().querySelector('.jogo-revisao [data-ficha]')) problemas.push('revisão do dono sem link de ficha');
    if (/quebr/i.test(texto())) problemas.push('a vista do jogo fala em "quebrou"');
    conferirVista('gerente');
    const irAvaliacao = visao().querySelector('[data-jogo="avaliacao"]');
    if (!irAvaliacao) problemas.push('o Desafio do gerente não leva à Avaliação do atendimento');
    else {
        irAvaliacao.click();
        await espera(300);
        if (document.getElementById('vistaAvaliacao')?.hidden !== false || document.getElementById('visaoTime').hidden) problemas.push('o link do Desafio não abriu a Avaliação do atendimento');
        botao.click();
        await espera(300);
    }

    // 2. Vendedor (carteira): um cartão só, sem a análise e sem a grade dos colegas
    const eu = window.__jogoComoVendedor();
    renderDesafio();
    if (visao().querySelector('.jogo-grade-vendedores')) problemas.push('carteira vê a grade dos colegas');
    if (/Análise dos vendedores|Revisão do dono/.test(texto())) problemas.push('carteira vê a análise ou a revisão do dono');
    if (visao().querySelectorAll('.jogo-semana').length !== 1 || !/Sua semana/.test(texto())) problemas.push('carteira devia ver só "Sua semana"');
    if (!visao().querySelector('.jogo-estrelas .ic use[href="#i-star"]')) problemas.push('estrelas sem o ícone do sprite');
    // O cartão do jogo lê os itens da avaliação (checklist, vendas e assistências) e leva ao "por que contou"
    if (D.avaliacao && (!/passos/.test(texto()) || !/assist|venda/i.test(texto()))) problemas.push('o cartão do jogo não traz os itens da avaliação');
    if (D.avaliacao && !visao().querySelector('[data-jogo="avaliacao"]')) problemas.push('o cartão do jogo não leva ao "por que contou"');
    // v1.1: coringa à vista, a volta ao dia limpo destacada, nunca "quebrou"
    const b = D.gamificacao;
    const seq = b.vendedores[eu].sequencia || {};
    if ((b.regras.dia_limpo || {}).coringa_semana && seq.ligada !== false && !/coringa/i.test(texto())) problemas.push('a sequência não mostra o coringa da semana');
    if (seq.voltou && !visao().querySelector('.jogo-voltou')) problemas.push('a volta ao dia limpo não foi destacada');
    if (/quebr/i.test(texto())) problemas.push('a vista da carteira fala em "quebrou"');
    conferirVista('carteira');

    // 3. Mini-cartão em Hoje, para quem joga (cabe em 2 linhas no celular)
    document.getElementById('tab-overview').click();
    await espera(300);
    renderMinhaSemana();
    const mini = document.getElementById('cardMinhaSemana');
    if (!mini || mini.hidden || !/dias? limpos?/.test(mini.innerText)) problemas.push('mini-cartão "Sua semana" não apareceu em Hoje');
    else {
        const linha = mini.querySelector('.jogo-mini-abrir');
        const alturaLinha = parseFloat(getComputedStyle(linha).lineHeight) || 20;
        if (linha.getBoundingClientRect().height > alturaLinha * 2 + 24) problemas.push(`mini-cartão passou de 2 linhas (${Math.round(linha.getBoundingClientRect().height)}px)`);
    }
    semRolagemLateral('Hoje com o mini-cartão');

    // 4. Aviso de conquista/risco: aparece uma vez (o smoke recarrega a página e confere que não volta)
    const aviso = document.getElementById('aviso');
    aviso.hidden = true;
    avisosDoJogo();
    if (aviso.hidden || !/Conquista|esperando|fechada/.test(aviso.textContent)) problemas.push(`o aviso do jogo não apareceu (${eu})`);
    aviso.hidden = true;
    avisosDoJogo();
    if (!aviso.hidden) problemas.push('o aviso do jogo apareceu duas vezes');

    // 5. Ocultar o jogo para mim: some o mini-cartão
    try { localStorage.setItem('mrmotos.jogoOculto', '1'); } catch (e) {}
    renderMinhaSemana();
    if (!mini.hidden) problemas.push('"Ocultar o jogo para mim" não escondeu o mini-cartão');
    try { localStorage.removeItem('mrmotos.jogoOculto'); } catch (e) {}
    window.__jogoComoGerente();
    return problemas;
};

// Depois de recarregar: o aviso já visto não volta
window.__verificarJogoRecarga = async function () {
    window.__jogoComoVendedor();
    const aviso = document.getElementById('aviso');
    aviso.hidden = true;
    avisosDoJogo();
    const problemas = aviso.hidden ? [] : [`o aviso do jogo voltou depois de recarregar: "${aviso.textContent}"`];
    window.__jogoComoGerente();
    return problemas;
};
