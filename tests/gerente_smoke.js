// tests/gerente_smoke.js — a gestão do gerente, a fila "Sem dono", o motivo da perda, o "copiou a mensagem" e a
// inteligência (spec 019, frentes E e G) no Chromium, com o login de cada papel no servidor de verdade.
//   node tests/gerente_smoke.js http://127.0.0.1:PORTA/ cfg.json [pasta_dos_prints]
// cfg.json: {"gerente": {"usuario", "senha"}, "vendedor": {"usuario", "senha", "nome"}, "terceiro": login, "desligado": nome}.
// Quem sobe o servidor e confere o que ficou gravado é tests/test_gerente_navegador_019.py.
// Em 1440, 768 e 375 px, nos temas escuro e claro: sem rolagem lateral, sem erro de JS, e as vistas de cada papel. As
// ações (que gravam) rodam uma vez só, na primeira tela de cada papel.
const path = require('path');
const fs = require('fs');

function carregarPlaywright() {
    for (const p of ['playwright', '/opt/node22/lib/node_modules/playwright']) {
        try { return require(p); } catch (e) { /* tenta o próximo */ }
    }
    throw new Error('Pacote playwright não encontrado (npm i playwright)');
}

const url = process.argv[2];
const cfg = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const prints = process.argv[4] ? path.resolve(process.argv[4]) : null;
if (prints) fs.mkdirSync(prints, { recursive: true });
const problemas = [];
const TELAS = [
    ['computador', { viewport: { width: 1440, height: 900 } }],
    ['tablet', { viewport: { width: 768, height: 1024 } }],
    ['celular', { viewport: { width: 375, height: 812 }, isMobile: true, hasTouch: true }],
];

async function entrar(contexto, quem) {
    const r = await contexto.request.post(url + 'api/login', { data: { usuario: quem.usuario, senha: quem.senha } });
    if (r.status() !== 200) throw new Error(`login de ${quem.usuario} recusado (${r.status()})`);
}

async function pronta(page) {
    await page.goto(url, { waitUntil: 'load' });
    await page.waitForFunction(() => typeof modoServidor !== 'undefined' && modoServidor && !document.getElementById('carregandoDados'), null, { timeout: 30000 });
    await page.waitForTimeout(400);
}

// Sem rolagem lateral na página (a tabela larga rola dentro do cartão, nunca a página)
async function semRolagem(page, tag, onde) {
    const largura = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
    if (largura[0] > largura[1] + 1) problemas.push(`${tag} ${onde}: rolagem lateral (${largura[0]} > ${largura[1]})`);
}

async function foto(page, nome) {
    if (prints) await page.screenshot({ path: path.join(prints, nome + '.png'), fullPage: true });
}

async function esperar(page, fn, arg, tag, oque, ms = 10000) {
    try { await page.waitForFunction(fn, arg, { timeout: ms }); return true; }
    catch (e) { problemas.push(`${tag} ${oque}`); return false; }
}

async function vistas(page, papel, tag, nomeFoto) {
    // Visão Geral › Hoje: o cartão "Hoje às 8h" (cada um a sua lista)
    await page.evaluate(() => { showTab('overview'); mostrarVisao('overview', 'hoje'); });
    await page.waitForTimeout(200);
    const hoje = await page.evaluate(() => ({ visivel: !document.getElementById('cardHoje8h').hidden, seletor: !!document.querySelector('[data-intel-8h-de]'),
        temResumo: !!(D.inteligencia && D.inteligencia.resumo_8h) }));
    if (hoje.temResumo && !hoje.visivel) problemas.push(`${tag} "Hoje às 8h" não aparece`);
    if (papel === 'vendedor' && hoje.seletor) problemas.push(`${tag} vendedor vê a lista dos colegas no "Hoje às 8h"`);
    await semRolagem(page, tag, 'Hoje');
    await foto(page, `${nomeFoto}-hoje`);

    const visoes = await page.evaluate(() => ({
        gestao: [...document.querySelectorAll('[data-visao="gestao"]')].some(b => !b.hidden),
        intel: [...document.querySelectorAll('[data-visao="inteligencia"]')].some(b => !b.hidden),
        dia: [...document.querySelectorAll('[data-visao="dia"]')].some(b => !b.hidden),
        bloco: !!(D.inteligencia && D.inteligencia.primeira_resposta),
    }));
    if (papel === 'gerente' && (!visoes.gestao || !visoes.intel)) problemas.push(`${tag} gerente sem as vistas Gestão e Inteligência`);
    if (papel === 'gerente' && !visoes.dia) problemas.push(`${tag} gerente sem a subpágina Relatório do dia na Visão`);
    if (papel === 'vendedor' && (visoes.gestao || visoes.intel || visoes.dia)) problemas.push(`${tag} vendedor vê as vistas do gerente`);
    if (papel === 'vendedor' && visoes.bloco) problemas.push(`${tag} o vendedor recebeu a inteligência da loja no data.js`);

    if (papel === 'gerente') {
        await page.evaluate(() => mostrarVisao('overview', 'inteligencia'));
        await page.waitForTimeout(200);
        const intel = await page.evaluate(() => {
            const el = document.getElementById('inteligenciaConteudo');
            return { cards: el.querySelectorAll('.intel-card').length, como: el.querySelectorAll('.intel-card .ger-como').length,
                ranking: /Destaque|Mais ágil|Maior taxa|1º lugar|melhor vendedor/i.test(el.textContent) };
        });
        if (intel.cards !== 6) problemas.push(`${tag} Inteligência com ${intel.cards} cartões (esperava 6)`);
        if (intel.como < 6) problemas.push(`${tag} cartão da Inteligência sem "Como calculamos"`);
        if (intel.ranking) problemas.push(`${tag} Inteligência com ranking por pessoa`);
        await semRolagem(page, tag, 'Inteligência');
        await foto(page, `${nomeFoto}-inteligencia`);

        // Visão › Relatório do dia (2026-11-09): abre pela subpágina e desenha a tabela por vendedor
        await page.locator('.visao-switch [data-visao="dia"]').first().click();
        if (await esperar(page, () => !document.getElementById('visaoDia').hidden && document.querySelector('#tblRelDia thead th')
            && document.getElementById('relDiaResumo').textContent.trim(), null, tag, 'Relatório do dia não desenhou')) {
            await semRolagem(page, tag, 'Relatório do dia');
            await foto(page, `${nomeFoto}-relatorio-dia`);
        }

        await page.evaluate(() => showTab('sellers'));
        await page.locator('.visao-switch [data-visao="gestao"]').first().click();
        if (await esperar(page, () => document.querySelector('#gerAcessos .ger-lista') && document.querySelector('#gerHorarioForm')
            && document.querySelector('#gerFolgas .ger-cal') && document.querySelector('#gerSemDonoGestao .ger-lista, #gerSemDonoGestao .ger-vazio'), null, tag, 'Gestão não carregou')) {
            await semRolagem(page, tag, 'Gestão');
            await foto(page, `${nomeFoto}-gestao`);
        }
    }

    // Fila: as faixas "Sem dono" e "Voltar a chamar" (somem vazias)
    await page.evaluate(() => { showTab('opportunities'); mostrarVisao('opportunities', 'fila'); });
    await page.waitForTimeout(300);
    await page.evaluate(() => document.querySelectorAll('.ger-faixa details').forEach(d => { d.open = true; }));
    await semRolagem(page, tag, 'Fila');
    // Celular: "Por dia" mostra só a agenda (junção com a frente D); as faixas voltam com "Lista"
    if (page.viewportSize().width <= 768) {
        const faixas = await page.evaluate(() => {
            const vis = () => [...document.querySelectorAll('.ger-faixa')].filter(f => f.getClientRects().length > 0).length;
            const lista = vis();
            definirModoFila('agenda');
            const agenda = vis();
            definirModoFila('lista');
            return { lista, agenda, voltou: vis() };
        });
        if (faixas.agenda) problemas.push(`${tag} "Por dia" mostra ${faixas.agenda} faixa(s) Sem dono/Voltar a chamar junto da agenda`);
        if (faixas.voltou !== faixas.lista) problemas.push(`${tag} as faixas não voltaram com "Lista" (${faixas.lista} → ${faixas.voltou})`);
    }
    await foto(page, `${nomeFoto}-fila`);

    // Registro da retomada: "Sem interesse" pergunta o motivo
    await page.evaluate(() => {
        const c = filaDoAtender()[0] || D.conversas[0];
        abrirRetomada(c.id);
        document.querySelector('#rOpcoes input[value="perdido"]').click();
    });
    await page.waitForTimeout(400);
    const motivo = await page.evaluate(() => ({ visivel: !document.getElementById('rMotivo').hidden, n: document.querySelectorAll('#rMotivo input').length }));
    if (!motivo.visivel || motivo.n !== 6) problemas.push(`${tag} "Sem interesse" sem a pergunta do motivo (${motivo.n} opções)`);
    await semRolagem(page, tag, 'registro com motivo');
    await foto(page, `${nomeFoto}-motivo`);
    await page.evaluate(() => fecharRetomada());

    // Atualizações e pendências: "Atualizar agora" só para o gerente
    await page.click('#btnOperacao').catch(async () => { await page.evaluate(() => document.getElementById('btnOperacao').click()); });
    await page.waitForTimeout(700);   // a folha sobe (500 ms) antes da foto
    if (papel === 'gerente') {
        await esperar(page, () => /parada|Atualizar agora|Atualizando|pedida/.test(document.getElementById('atualizarAgora').textContent), null, tag, '"Atualizar agora" não carregou');
        await semRolagem(page, tag, 'Atualizar agora');
        await foto(page, `${nomeFoto}-atualizar`);
    } else {
        await page.waitForTimeout(300);
        if (await page.evaluate(() => !document.getElementById('atualizarAgora').hidden)) problemas.push(`${tag} vendedor vê "Atualizar agora"`);
    }
    await page.evaluate(() => document.getElementById('systemClose').click());
}

async function acoesDoGerente(page, tag) {
    const t = `${tag} [ações]`;
    await page.evaluate(() => { showTab('sellers'); mostrarVisao('sellers', 'gestao'); renderGestao(); });
    await esperar(page, () => document.querySelector('#gerAcessos .ger-lista') && document.querySelector('#gerHorarioForm'), null, t, 'Gestão não carregou');

    // Acessos: o próprio login sem botão; desligar e religar outro (sem apagar)
    const proprio = await page.evaluate(() => !!document.querySelector('[data-ger-login="gerente"] .ger-motivo') && !document.querySelector('[data-ger-login="gerente"] button'));
    if (!proprio) problemas.push(`${t} o próprio acesso do gerente aparece para desligar`);
    const ordem = await page.evaluate(() => [...document.querySelectorAll('#gerAcessos [data-ger-login]')].map(li => li.dataset.gerLogin));
    if (ordem.join() !== [...ordem].sort().join()) problemas.push(`${t} acessos fora da ordem alfabética: ${ordem}`);
    await page.click(`[data-ger-acesso="${cfg.terceiro}"]`);
    await esperar(page, l => document.querySelector(`[data-ger-acesso="${l}"]`)?.textContent.trim() === 'Religar', cfg.terceiro, t, 'desligar não virou "Religar"');
    await page.click(`[data-ger-acesso="${cfg.terceiro}"]`);
    await esperar(page, l => document.querySelector(`[data-ger-acesso="${l}"]`)?.textContent.trim() === 'Desligar', cfg.terceiro, t, 'religar não voltou a "Desligar"');

    // Horário: recusa sem dia aberto; sexta até as 20h vale da próxima segunda; cancelar a mudança
    await page.evaluate(() => document.querySelectorAll('#gerHorarioForm [data-ger-abre]').forEach(c => { c.checked = false; }));
    await page.click('#gerHorarioForm [type="submit"]');
    const recusa = await page.evaluate(() => { const e = document.getElementById('gerHorarioErro'); return !e.hidden && e.textContent; });
    if (!recusa || !/pelo menos um dia/.test(recusa)) problemas.push(`${t} horário sem dia aberto não foi recusado na tela`);
    await page.evaluate(() => gerDesenharHorario());
    await page.selectOption('.ger-dia[data-dia="4"] [data-ger-ate]', '20');
    await page.click('#gerHorarioForm [type="submit"]');
    await esperar(page, () => /20h/.test(document.querySelector('#gerHorario .ger-proxima')?.textContent || ''), null, t, 'o horário novo não apareceu como "A partir de segunda"');
    await page.click('[data-ger-horario-cancelar]');
    await esperar(page, () => document.querySelector('#gerHorarioForm') && !document.querySelector('#gerHorario .ger-proxima'), null, t, '"Cancelar a mudança" não tirou o horário novo');

    // Folgas: marcar, tirar e marcar de novo um dia da vendedora
    await page.selectOption('[data-ger-folga-vendedor]', cfg.vendedor.nome);
    const dia = await page.evaluate(() => [...document.querySelectorAll('[data-ger-folga]')].find(b => !b.disabled && b.dataset.gerFolga >= hojeISO())?.dataset.gerFolga);
    if (!dia) problemas.push(`${t} calendário de folgas sem dia para marcar`);
    else {
        for (const esperado of ['true', 'false', 'true']) {
            await page.click(`[data-ger-folga="${dia}"]`);
            await esperar(page, ([d, v]) => document.querySelector(`[data-ger-folga="${d}"]`)?.getAttribute('aria-pressed') === v, [dia, esperado], t, `folga não ficou ${esperado}`);
        }
    }

    // Clientes de quem saiu: prévia, escolher quem recebe, transferir
    await page.selectOption('[data-ger-saiu]', cfg.desligado);
    await esperar(page, () => /vão para|vai para|Nenhuma/.test(document.querySelector('.ger-previa-texto')?.textContent || ''), null, t, 'a prévia da redistribuição não veio');
    const recebem = await page.evaluate(() => [...document.querySelectorAll('[data-ger-para]')].map(c => c.value));
    if (recebem.length !== 2) problemas.push(`${t} redistribuição com ${recebem.length} recebedores (esperava 2)`);
    if (recebem.length === 2) {
        await page.uncheck(`[data-ger-para][value="${recebem[1]}"]`);
        await esperar(page, () => document.querySelectorAll('[data-ger-para]:checked').length === 1 && /para:/.test(document.querySelector('.ger-previa-texto')?.textContent || ''), null, t, 'a prévia não refez com um recebedor');
        await page.check(`[data-ger-para][value="${recebem[1]}"]`);
        await esperar(page, () => document.querySelectorAll('[data-ger-para]:checked').length === 2 && document.querySelector('[data-ger-redistribuir-confirmar]'), null, t, 'a prévia não voltou com os dois');
        await page.click('[data-ger-redistribuir-confirmar]');
        await esperar(page, () => /Nenhuma conversa (quente|na carteira)/.test(document.querySelector('.ger-previa-texto')?.textContent || ''), null, t, 'depois de transferir, a prévia ainda tem conversas quentes ou abertas');
    }

    // Sem dono: o gerente sem vendedor vê a lista, sem "Assumir"
    const semDono = await page.evaluate(() => ({ itens: document.querySelectorAll('#gerSemDonoGestao .ger-linha').length, assumir: !!document.querySelector('#gerSemDonoGestao [data-ger-assumir]') }));
    if (!semDono.itens) problemas.push(`${t} a lista Sem dono do gerente veio vazia (a base sintética tem 1)`);
    if (semDono.assumir) problemas.push(`${t} gerente sem vendedor com o botão Assumir`);

    // "Atualizar agora": nunca pede o lote pago sem o número na tela e a confirmação
    const enviados = [];
    const lote = { vigia: { estado: 'monitorando' }, pode_pedir: true, pedido: { aguardando: null, rodando: null, ultimo: null },
        ia: { limite_sem_confirmar: 500, aguardando_confirmacao: 812 }, vai_rodar: ['Conversas novas'], vai_rodar_com_confirmacao: [], nao_roda: ['Estoque'], rodada: {} };
    await page.route('**/api/atualizar-agora', async rota => {
        if (rota.request().method() === 'POST') {
            enviados.push(rota.request().postDataJSON());
            return rota.fulfill({ status: 202, contentType: 'application/json', body: JSON.stringify({ ok: true, ...lote }) });
        }
        return rota.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(lote) });
    });
    await page.evaluate(() => document.getElementById('btnOperacao').click());
    await esperar(page, () => document.querySelector('[data-ger-lote]') && document.querySelector('[data-ger-atualizar]'), null, t, '"Atualizar agora" sem os botões com o lote esperando');
    await page.click('[data-ger-atualizar]');
    await page.waitForTimeout(300);
    await page.click('[data-ger-lote]');
    if (enviados.some(e => e.confirmar_lote)) problemas.push(`${t} o lote pago saiu antes do "Sim"`);
    await esperar(page, () => document.querySelector('[data-ger-lote-sim]'), null, t, 'sem a confirmação "Sim, mandar"');
    await page.click('[data-ger-lote-sim]');
    await page.waitForTimeout(400);
    if (JSON.stringify(enviados) !== JSON.stringify([{}, { confirmar_lote: true, pendentes: 812 }])) problemas.push(`${t} pedidos do "Atualizar agora": ${JSON.stringify(enviados)}`);
    await page.unroute('**/api/atualizar-agora');
    await page.evaluate(() => document.getElementById('systemClose').click());

    // Perda com motivo na janela de registro (o motivo é obrigatório na tela)
    const id = await page.evaluate(() => { const c = filaDoAtender()[0] || D.conversas.find(x => !isRetomado(x)); abrirRetomada(c.id); document.querySelector('#rOpcoes input[value="perdido"]').click(); return c.id; });
    await page.click('#rSalvar');
    const erro = await page.evaluate(() => { const e = document.getElementById('rErro'); return !e.hidden && e.textContent; });
    if (!erro || !/por que perdeu/i.test(erro)) problemas.push(`${t} "Sem interesse" salvou sem o motivo`);
    await page.click('#rMotivo input[value="outra_loja"]');
    await page.click('#rSalvar');
    await esperar(page, i => !retomadaAberta() && (retomadas[i] || []).at(-1)?.motivo === 'outra_loja', id, t, 'a perda com motivo não foi gravada');
    // Junção com o acabamento: o aviso do registro diz o motivo e oferece Desfazer
    const avisoJanela = await avisoDoRegistro(page, id);
    if (!avisoJanela.motivo || !avisoJanela.desfazer) problemas.push(`${t} aviso da perda pela janela sem o motivo ou sem Desfazer: ${JSON.stringify(avisoJanela)}`);
    // Erro de uma ação longe de um cartão do gerente: aviso de erro (nada de alert)
    const erroSolto = await page.evaluate(() => { gerMostrarErro(null, 'Erro de teste solto'); return !!document.querySelector('#aviso .toast.toast-erro'); });
    if (!erroSolto) problemas.push(`${t} erro fora do cartão não saiu como aviso de erro`);

    // "Copiou a mensagem sugerida": a ficha manda a origem e a tela, nunca o texto
    const comMsg = await page.evaluate(() => (D.conversas.find(c => c.mensagem && c.nome) || {}).id);
    if (comMsg) {
        await page.evaluate(i => openLeadModal(i), comMsg);
        await page.waitForSelector('#mCopiarMsg', { state: 'visible' });
        const pedido = page.waitForRequest(r => r.url().endsWith('/api/mensagem-copiada') && r.method() === 'POST', { timeout: 10000 }).catch(() => null);
        await page.click('#mCopiarMsg');
        const r = await pedido;
        const corpo = r && r.postDataJSON();
        if (!corpo || corpo.id !== comMsg || corpo.tela !== 'ficha' || !corpo.origem || Object.keys(corpo).sort().join() !== 'id,origem,tela') {
            problemas.push(`${t} "copiou a mensagem" não foi registrado como devia: ${JSON.stringify(corpo)}`);
        }
        await page.waitForTimeout(300);
        await page.evaluate(() => closeLeadModal());
    } else problemas.push(`${t} nenhuma conversa com mensagem sugerida na base`);
}

// Login sem vendedor e sem ser gerente (escopo "time", spec 019; revisão adversarial, achado 2): o data.js vem sem as
// conversas. A tela não o trata como gerente: só o cartão com os números do time e "Peça ao gerente...", e o estoque;
// sem as telas que dependem das conversas e sem as ferramentas do gerente.
async function vistasDoTime(page, tag, nomeFoto) {
    const v = await page.evaluate(() => {
        const visivel = el => !!el && !el.hidden && el.getClientRects().length > 0;
        const card = document.getElementById('cardSoTime');
        return {
            gerente: gerenteNoPainel(), escopo: escopoAtual,
            card: visivel(card), texto: card ? card.textContent : '',
            total: D.resumo_loja ? fmt(D.resumo_loja.conversas) : null,
            abas: [...document.querySelectorAll('.nav-tab')].filter(b => !b.hidden).map(b => b.dataset.tab),
            barra: [...document.querySelectorAll('.tabbar-item')].filter(b => !b.hidden).map(b => b.dataset.tabbar),
            opcoes: [...document.querySelectorAll('#navegacaoCompacta option')].filter(o => !o.hidden && !o.disabled).map(o => o.value),
            vistasDoGerente: [...document.querySelectorAll('[data-visao="gestao"], [data-visao="inteligencia"], [data-visao="dia"]')].some(b => !b.hidden),
            outrasNaVisao: [...document.querySelectorAll('#content-overview > *')].filter(el => el !== card && visivel(el)).length,
        };
    });
    if (v.gerente || v.escopo !== 'time') problemas.push(`${tag} login sem vendedor tratado como gerente (escopo ${v.escopo})`);
    if (!v.card || !/Peça ao gerente para ligar seu login a um vendedor/.test(v.texto)) problemas.push(`${tag} sem o cartão "Peça ao gerente..."`);
    if (!v.total || !v.texto.includes(v.total)) problemas.push(`${tag} o cartão não mostra o total de conversas do time (${v.total})`);
    if (v.abas.join() !== 'overview,stock') problemas.push(`${tag} telas à vista: ${v.abas}`);
    if (v.barra.join() !== 'overview,stock,mais') problemas.push(`${tag} barra de baixo: ${v.barra}`);
    if (v.opcoes.join() !== 'overview,stock') problemas.push(`${tag} "Ir para" oferece: ${v.opcoes}`);
    if (v.vistasDoGerente) problemas.push(`${tag} login sem vendedor vê as vistas do gerente`);
    if (v.outrasNaVisao) problemas.push(`${tag} a Visão Geral mostra ${v.outrasNaVisao} bloco(s) além do cartão (com números zerados)`);
    const aba = await page.evaluate(() => { showTab('opportunities'); const a = currentTab; showTab('overview'); return a; });
    if (aba !== 'overview') problemas.push(`${tag} a fila abriu para o login sem vendedor`);
    await semRolagem(page, tag, 'cartão do time');
    await foto(page, `${nomeFoto}-time`);
    await page.click('#btnOperacao').catch(async () => { await page.evaluate(() => document.getElementById('btnOperacao').click()); });
    await page.waitForTimeout(700);
    if (await page.evaluate(() => !document.getElementById('atualizarAgora').hidden)) problemas.push(`${tag} login sem vendedor vê "Atualizar agora"`);
    await page.evaluate(() => document.getElementById('systemClose').click());
}

// Aviso (toast) do último registro de um cliente: o texto traz o motivo da perda e há o botão Desfazer
function avisoDoRegistro(page, id) {
    return page.evaluate(i => {
        const el = document.querySelector(`#aviso .toast[data-toast-id="retomada-${CSS.escape(i)}"]`);
        const r = (retomadas[i] || []).at(-1);
        const motivo = r && gerMotivoTexto(r.motivo);
        return { texto: el ? el.querySelector('.toast-texto').textContent : null,
            motivo: !!(el && motivo && el.textContent.toLowerCase().includes(motivo.toLowerCase())),
            desfazer: !!(el && [...el.querySelectorAll('.toast-acao')].some(b => b.textContent === 'Desfazer')) };
    }, id);
}

async function acoesDoVendedor(page, tag) {
    const t = `${tag} [ações]`;
    // Sem dono: assumir (a conversa não está na carteira ainda: entra ao recarregar)
    await page.evaluate(() => { showTab('opportunities'); mostrarVisao('opportunities', 'fila'); });
    await esperar(page, () => document.querySelector('#filaSemDono [data-ger-assumir]'), null, t, 'a vendedora não vê a fila Sem dono com Assumir');
    const id = await page.evaluate(() => document.querySelector('#filaSemDono [data-ger-assumir]')?.dataset.gerAssumir);
    if (id) {
        await page.evaluate(() => { document.querySelector('#filaSemDono details').open = true; });
        await page.click('#filaSemDono [data-ger-assumir]');
        await esperar(page, () => document.querySelector('#filaSemDono .ger-recarregar') && document.querySelector('#filaSemDono .ger-ok'), null, t, 'assumir não confirmou na tela');
        await pronta(page);
        if (!(await page.evaluate(i => D.conversas.some(c => c.id === i), id))) problemas.push(`${t} o cliente assumido não entrou na carteira ao recarregar`);
    }
    // Atender: "Sem interesse" pergunta o motivo; a tecla 1 escolhe "Achou caro"
    // A base sintética é de setembro: a "Fila de hoje" vem vazia; o Atender percorre todas as abertas
    const cid = await page.evaluate(() => {
        showTab('opportunities');
        [['oppGrupo', 'todas'], ['oppJanela', ''], ['oppPrioridade', 'alta,media,baixa']].forEach(([id, v]) => {
            const el = document.getElementById(id); el.value = v; el.dispatchEvent(new Event('change'));
        });
        abrirAtender();
        return atAtual()?.id;
    });
    if (!cid) { problemas.push(`${t} Atender sem cliente na fila`); return; }
    const tecla = await page.evaluate(() => String(atTeclas(atAtual()).indexOf('perdido') + 1));
    await page.keyboard.press(tecla);
    await esperar(page, () => !document.getElementById('atMotivoBox').hidden, null, t, 'o Atender não perguntou o motivo');
    await page.keyboard.press('1');
    await esperar(page, i => (retomadas[i] || []).at(-1)?.motivo === 'preco', cid, t, 'a perda do Atender não gravou o motivo');
    const avisoAtender = await avisoDoRegistro(page, cid);
    if (!avisoAtender.motivo || !avisoAtender.desfazer) problemas.push(`${t} aviso da perda no Atender sem o motivo ou sem Desfazer: ${JSON.stringify(avisoAtender)}`);
    await page.evaluate(() => fecharAtender());
}

(async () => {
    const { chromium } = carregarPlaywright();
    const exe = fs.existsSync('/opt/pw-browsers/chromium/chrome') ? '/opt/pw-browsers/chromium/chrome' : undefined;
    let browser;
    try {
        browser = await chromium.launch(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH } : exe ? { executablePath: exe } : {});
        for (const papel of ['gerente', 'vendedor', 'time']) {
            let primeira = true;
            for (const [nome, opcoes] of TELAS) {
                for (const tema of ['dark', 'light']) {
                    const contexto = await browser.newContext({ ...opcoes, timezoneId: 'America/Sao_Paulo', locale: 'pt-BR', colorScheme: tema,
                        permissions: ['clipboard-read', 'clipboard-write'] });
                    const page = await contexto.newPage();
                    const tag = `[${papel}, ${nome}, tema ${tema === 'dark' ? 'escuro' : 'claro'}]`;
                    page.on('pageerror', e => problemas.push(`${tag} erro de JS: ${e.message}`));
                    page.on('console', m => { if (m.type() === 'error' && !/cadencia_retomada\.js|status of 404|net::ERR_/.test(m.text())) problemas.push(`${tag} console: ${m.text()}`); });
                    try {
                        await entrar(contexto, cfg[papel]);
                        await pronta(page);
                        if (papel === 'time') {
                            await vistasDoTime(page, tag, `time-${nome}-${tema === 'dark' ? 'escuro' : 'claro'}`);
                            await contexto.close();
                            continue;
                        }
                        if (primeira) {
                            if (papel === 'gerente') await acoesDoGerente(page, tag);
                            else await acoesDoVendedor(page, tag);
                            await pronta(page);
                        }
                        await vistas(page, papel, tag, `${papel}-${nome}-${tema === 'dark' ? 'escuro' : 'claro'}`);
                    } catch (e) {
                        problemas.push(`${tag} falha: ${e.message.split('\n')[0]}`);
                    }
                    primeira = false;
                    await contexto.close();
                }
            }
        }
    } catch (e) {
        problemas.push('falha no teste: ' + e.message);
    } finally {
        if (browser) await browser.close();
    }
    if (problemas.length) {
        console.error([...new Set(problemas)].join('\n'));
        process.exit(1);
    }
    console.log('Gestão do gerente ok: acessos, horário, folgas, redistribuição, Atualizar agora, perda com motivo e cópia (gerente);'
        + ' Sem dono com Assumir e motivo no Atender (carteira); login sem vendedor só com os números do time;'
        + ' vistas e Inteligência em 1440, 768 e 375 px, nos dois temas');
})();
