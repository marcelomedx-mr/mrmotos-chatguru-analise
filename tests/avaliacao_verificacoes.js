// tests/avaliacao_verificacoes.js — verificações da Avaliação do atendimento (spec 018), rodadas DENTRO da página do
// sandbox. Injetado por tests/sandbox_smoke.js (base sintética gerada "agora": nenhum evento no prazo de contestação)
// e por tests/gamificacao_smoke.js (relógio do 03 no dia da base: há eventos contestáveis e uma contestação pendente,
// gravada por tests/test_gamificacao_navegador.py). O login do sandbox sintético é o gerente; a carteira é simulada
// com o mesmo recorte que o servidor.py manda a ela (avaliacao_da_carteira).
window.__avalEsperar = ms => new Promise(r => setTimeout(r, ms));
// Espera uma condição da tela (resposta do servidor, novo desenho) em vez de um tempo fixo, que falhava com a máquina
// ocupada (bateria inteira). Conta voltas, não Date.now(): o smoke do jogo fixa o relógio (page.clock.setFixedTime)
window.__avalAte = async (condicao, ms = 10000) => {
    for (let i = 0; i < ms / 50; i++) {
        try { if (condicao()) return true; } catch (e) { /* a tela ainda está desenhando */ }
        await window.__avalEsperar(50);
    }
    try { return !!condicao(); } catch (e) { return false; }
};

window.__avalComoVendedor = function (nome) {
    const b = D.avaliacao;
    window.__avalOriginal = window.__avalOriginal || { bloco: b, vendedor: vendedorAtual, gerente: ehGerenteAtual };
    const taxa = p => (Array.isArray(p) && p[1] ? Math.round(p[0] / p[1] * 1000) / 1000 : null);
    const poucos = Object.keys(b.vendedores || {}).length < 3;
    const proprio = b.vendedores[nome];
    D.avaliacao = {
        versao: b.versao, gerado_em: b.gerado_em, semanas: b.semanas, regras: b.regras,
        time: { semanas: b.time.semanas.map(s => ({ inicio: s.inicio, fechada: s.fechada, ...(poucos ? {} : { percentual: {
            resposta: taxa(s.resposta), retomada: taxa(s.retomada), no_prazo: taxa(s.no_prazo), fila_noite: taxa(s.fila_noite),
            sem_resposta_1dia: taxa(s.sem_resposta_1dia), atendimento: taxa([s.atendimento.feitos, s.atendimento.aplicaveis]) } }) })) },
        vendedores: { [nome]: { ...proprio, semanas: proprio.semanas.map(({ cordialidade, clareza, ...s }) => s),
            eventos: proprio.eventos.filter(e => e.vendedor === nome) } },
    };
    vendedorAtual = nome;
    ehGerenteAtual = false;
    return nome;
};

window.__avalComoGerente = function () {
    const o = window.__avalOriginal;
    if (!o) return;
    D.avaliacao = o.bloco;
    vendedorAtual = o.vendedor;
    ehGerenteAtual = o.gerente;
    window.__avalOriginal = null;
};

window.__verificarAvaliacao = async function ({ celular = false, jogo = false, decidir = false } = {}) {
    const problemas = [];
    const espera = window.__avalEsperar;
    const vista = () => document.getElementById('vistaAvaliacao');
    const semRolagem = onde => {
        if (document.documentElement.scrollWidth > innerWidth + 1) problemas.push(`${onde}: a página rola de lado (${document.documentElement.scrollWidth}px > ${innerWidth}px)`);
    };
    // Cor de perigo do tema atual: nenhuma célula ou selo da pessoa pode usá-la (nada em vermelho por pessoa)
    const corDe = valor => { const s = document.createElement('span'); s.style.color = valor; document.body.append(s); const c = getComputedStyle(s).color; s.remove(); return c; };
    const vermelhos = new Set(['var(--accent-danger)', 'var(--accent-danger-light)', '#ff453a', '#ff3b30'].map(corDe));
    const pintadoDeVermelho = raiz => [...raiz.querySelectorAll('td, .aval-chip, .aval-item, .aval-item *')]
        .filter(el => vermelhos.has(getComputedStyle(el).color) || vermelhos.has(getComputedStyle(el).backgroundColor));
    // Prazo calculado aqui, sem a função da tela: 7 dias depois de a semana fechar (segunda seguinte, 12h)
    const prazo = semana => { const [a, m, d] = semana.split('-').map(Number); return new Date(a, m - 1, d + 14, 12, 0); };
    const b = D.avaliacao;
    if (!b) return ['sem o bloco avaliacao no data.js da base de teste'];

    document.getElementById('tab-sellers').click();
    await espera(300);
    if (typeof mostrarVisao === 'function') mostrarVisao('sellers', 'time');
    const aba = document.querySelector('#cardDesempenhoTime [data-time-vista="avaliacao"]');
    if (!aba || !/Avaliação do atendimento/.test(aba.textContent)) return ['cartão do time sem a aba "Avaliação do atendimento"'];
    if (!aba.classList.contains('active')) problemas.push('a Avaliação do atendimento não é a primeira vista do cartão do time');
    aba.click();
    await espera(200);
    if (vista().hidden) problemas.push('a vista da avaliação não abriu');

    // 1. Gerente: tabela do time em ordem alfabética, sem posição, medalha ou vermelho por pessoa
    const cab = [...vista().querySelectorAll('#tblAvaliacao thead th')].map(th => th.textContent.replace(/[▲▼↑↓⇅]/g, '').trim());
    const colunas = ['Vendedor', 'Resposta no prazo', '1ª resposta', 'Retomada', 'Atendimento', 'Vendas', 'Esquecidos', 'Abandonados'];
    if (cab.join('|') !== colunas.join('|')) problemas.push(`colunas da avaliação: ${cab.join(', ') || 'nenhuma'}`);
    const nomes = [...vista().querySelectorAll('#tblAvaliacao tbody tr[data-aval-pessoa]')].map(tr => tr.dataset.avalPessoa);
    if (nomes.length < 2) problemas.push(`gerente devia ver uma linha por pessoa (viu ${nomes.length})`);
    if (JSON.stringify(nomes) !== JSON.stringify([...nomes].sort((x, y) => x.localeCompare(y, 'pt-BR')))) problemas.push(`avaliação fora da ordem alfabética: ${nomes.join(', ')}`);
    if (/\b\d+\s?º|medalha|ranking|posição/i.test(vista().innerText)) problemas.push('a avaliação mostra posição, medalha ou ranking');
    if (vista().querySelector('.rank-medal, .rank-pos, .cell-bad, .badge-danger, .text-tone-danger')) problemas.push('marca de ranking ou de vermelho na avaliação');
    const pintadas = pintadoDeVermelho(vista());
    if (pintadas.length) problemas.push(`${pintadas.length} célula(s) em vermelho na avaliação`);
    if (!vista().querySelector('#tblAvaliacao tfoot tr')) problemas.push('avaliação sem a linha do time');
    if (vista().querySelectorAll('#tblAvaliacao tbody [class*="aval-faixa-"]').length === 0) problemas.push('nenhuma célula colorida pelas faixas');
    const seletor = document.getElementById('avaliacaoSemana');
    // As 12 semanas e, antes delas, "Todo o período" (pedido do dono, 2026-11-09)
    if (!seletor || seletor.options.length !== b.semanas.length + 1 || seletor.options[0].value !== 'todas') problemas.push('seletor de semana da avaliação sem as 12 semanas e o período todo');
    else {
        // No período todo, a linha do time soma as semanas: resposta no prazo [feitos, casos] de todas
        seletor.value = 'todas';
        seletor.dispatchEvent(new Event('change', { bubbles: true }));
        await espera(150);
        const soma = b.time.semanas.reduce((a, s) => [a[0] + ((s.resposta || [])[0] || 0), a[1] + ((s.resposta || [])[1] || 0)], [0, 0]);
        const celula = vista().querySelector('#tblAvaliacao tfoot td:nth-child(2)')?.textContent || '';
        if (soma[1] && !celula.includes(`${jogoNum(soma[0])} de ${jogoNum(soma[1])}`)) problemas.push(`período todo: time com "${celula.trim()}", esperado ${soma[0]} de ${soma[1]}`);
        const sel2 = document.getElementById('avaliacaoSemana');
        sel2.value = b.semanas[0];
        sel2.dispatchEvent(new Event('change', { bubbles: true }));
        await espera(150);
    }
    semRolagem('avaliação do gerente');

    // 2. Detalhe da pessoa: 12 semanas (congeladas marcadas), "por que contou", vendas, cordialidade e clareza com a régua
    const linha = vista().querySelector('#tblAvaliacao tbody tr[data-aval-pessoa]');
    linha?.click();
    await espera(250);
    const det = document.getElementById('avaliacaoPessoa');
    if (!det || det.hidden) problemas.push('clicar na pessoa não abriu o detalhe');
    else {
        const nome = linha.dataset.avalPessoa;
        const linhasSemana = det.querySelectorAll('.aval-semanas tbody tr').length;
        if (linhasSemana !== b.semanas.length) problemas.push(`detalhe com ${linhasSemana} semanas (esperado ${b.semanas.length})`);
        const fechadas = b.vendedores[nome].semanas.filter(s => s.fechada).length;
        if (det.querySelectorAll('.aval-semanas .aval-congelada').length !== fechadas) problemas.push(`semanas congeladas sem a marca no detalhe (${fechadas} fechadas)`);
        if (!/Cordialidade/.test(det.innerText) || !/Clareza/.test(det.innerText) || !det.querySelector('.aval-regua')) problemas.push('detalhe sem cordialidade e clareza com a régua');
        if (!det.querySelector('.aval-eventos') || !/Por que contou/i.test(det.innerText)) problemas.push('detalhe sem a lista "Por que contou"');
        if (!/Vendas e assistências/i.test(det.innerText)) problemas.push('detalhe sem vendas e assistências');
        if (det.querySelector('[data-aval-contestar]')) problemas.push('gerente vê o botão Contestar');
        if (/proatividade/i.test(det.textContent)) problemas.push('proatividade no detalhe da pessoa');
        semRolagem('detalhe da pessoa');
        det.querySelector('[data-aval-fechar]')?.click();
        await espera(100);
        if (!det.hidden) problemas.push('o detalhe da pessoa não fechou');
    }

    // 3. A nota da IA saiu da tela: o cartão de qualidade e o placar usam o checklist; proatividade em lugar nenhum
    const deck = document.getElementById('bentoSellersQualidade');
    if (!deck || !/Atendimento/.test(deck.innerText) || !/passos/.test(deck.innerText) || /\(IA\)|\/ 10|líder/i.test(deck.innerText)) {
        problemas.push(`cartão de qualidade ainda pela nota da IA: "${(deck?.innerText || '').replace(/\s+/g, ' ').slice(0, 90)}"`);
    }
    const cabPlacar = [...document.querySelectorAll('#tblVendedores thead th')].map(th => th.textContent.trim());
    if (cabPlacar.some(t => /Nota IA/.test(t)) || !cabPlacar.some(t => /Atendimento/.test(t))) problemas.push(`placar com a nota da IA: ${cabPlacar.join(', ')}`);
    if (/proatividade/i.test(document.getElementById('content-sellers').textContent)) problemas.push('proatividade ainda aparece no Atendimento');
    if (/proatividade/i.test(document.getElementById('leadModal').textContent)) problemas.push('proatividade ainda aparece na ficha');

    // 4. Carteira: só o próprio cartão "Sua semana", sem colegas, sem cordialidade e clareza
    const eu = Object.keys(b.vendedores).sort((x, y) => x.localeCompare(y, 'pt-BR'))
        .find(v => b.vendedores[v].eventos.some(e => e.semana === b.semanas[0])) || nomes[0];
    window.__avalComoVendedor(eu);
    try {
        renderAvaliacao();
        const texto = vista().textContent;
        if (vista().querySelector('#tblAvaliacao')) problemas.push('carteira vê a tabela do time');
        if (vista().querySelectorAll('.aval-cartao').length !== 1 || !/Sua semana/.test(vista().innerText)) problemas.push('carteira devia ver só "Sua semana"');
        const colegas = Object.keys(b.vendedores).filter(v => v !== eu).map(shortName).filter(n => texto.includes(n));
        if (colegas.length) problemas.push(`carteira vê colegas: ${colegas.join(', ')}`);
        if (/Cordialidade|Clareza/.test(texto)) problemas.push('carteira vê cordialidade ou clareza');
        if (pintadoDeVermelho(vista()).length) problemas.push('vermelho no cartão "Sua semana"');
        semRolagem('Sua semana (carteira)');

        // 5. Contestar só no prazo: botão em cada evento contestável dentro do prazo, e em nenhum outro
        const meus = D.avaliacao.vendedores[eu].eventos;
        const escolher = async semana => {
            const sel = document.getElementById('avaliacaoSemana');
            sel.value = semana;
            sel.dispatchEvent(new Event('change', { bubbles: true }));
            await espera(150);
        };
        const conferirBotoes = onde => {
            const semana = document.getElementById('avaliacaoSemana').value;
            // Sem pedido já feito: nem no data.js, nem no servidor (contestação gravada depois de o painel ser gerado)
            const pedidos = new Set(Object.values(avalEstado.contestacoes || {}).filter(c => c.vendedor === eu).map(c => c.evento));
            const devia = meus.filter(e => e.semana === semana && e.contestavel && !e.contestacao && !pedidos.has(e.id)
                && new Date() <= prazo(e.semana)).map(e => e.id).sort();
            const tem = [...vista().querySelectorAll('[data-aval-contestar]')].map(x => x.dataset.avalContestar).sort();
            if (JSON.stringify(devia) !== JSON.stringify(tem)) problemas.push(`${onde}: botão Contestar em [${tem.join(', ')}], esperado [${devia.join(', ')}]`);
            return tem;
        };
        const reais = conferirBotoes('carteira, semana atual');
        const velha = b.semanas.find(s => prazo(s) < new Date());
        const nova = b.semanas[0];
        const evento = (id, semana, extra) => ({ id, semana, vendedor: eu, tipo: 'esquecido', chat_id: null, quando: semana + 'T10:00',
            resultado: 'fora', motivo: 'cliente esperando resposta desde 10:00 passou de 4 h úteis', peso: 1, individual: true, contestavel: true, ...extra });
        meus.push(evento('f0a0a0a0a0a1', nova), evento('f0a0a0a0a0a3', nova, { tipo: 'resposta', resultado: 'ok', contestavel: false }));
        if (velha) meus.push(evento('f0a0a0a0a0a2', velha));
        // Quem atende muito tem muitos eventos: as faltas aparecem todas; o resto, os mais novos, com "Mostrar mais"
        for (let i = 0; i < 12; i++) {
            meus.push(evento(`f0a0a0a0b${String(i).padStart(3, '0')}`, nova, { tipo: 'resposta', resultado: 'ok', contestavel: false,
                quando: `${nova}T08:${String(i).padStart(2, '0')}`, motivo: 'respondeu o lead com conteúdo em 3 min úteis' }));
        }
        await escolher(nova);
        if (!conferirBotoes('evento forjado no prazo').includes('f0a0a0a0a0a1')) problemas.push('falta no prazo sem o botão Contestar');
        const mais = vista().querySelector('[data-aval-todos]');
        const antes = vista().querySelectorAll('.aval-evento').length;
        const daSemana = meus.filter(e => e.semana === nova).length;
        if (!mais || antes >= daSemana) problemas.push(`lista longa sem o "Mostrar mais" (${antes} de ${daSemana} eventos)`);
        else {
            mais.click();
            await espera(150);
            if (vista().querySelectorAll('.aval-evento').length !== daSemana) problemas.push('"Mostrar mais" não trouxe todos os eventos da semana');
        }
        if (velha) {
            await escolher(velha);
            if (conferirBotoes('semana com o prazo vencido').includes('f0a0a0a0a0a2')) problemas.push('falta com o prazo vencido ganhou o botão Contestar');
        }
        if (jogo && !reais.length) problemas.push('base do jogo sem nenhum evento contestável para a carteira');

        // 6. Contestar: aviso para não escrever dado de cliente, até 300 caracteres, POST /api/avaliacao/contestar
        await escolher(nova);
        vista().querySelector('[data-aval-contestar="f0a0a0a0a0a1"]')?.click();
        await espera(150);
        const form = vista().querySelector('.aval-form-contestar');
        const area = form?.querySelector('textarea');
        if (!form || !area || area.maxLength !== 300) problemas.push('formulário de contestação sem o campo de até 300 caracteres');
        if (!/não escreva/i.test(form?.textContent || '') || !/cliente/i.test(form?.textContent || '')) problemas.push('formulário sem o aviso para não escrever dado de cliente');
        if (form && area) {
            const fetchOriginal = window.fetch;
            let enviado = null;
            window.fetch = (url, op = {}) => {
                if (String(url).includes('/api/avaliacao/contestar')) {
                    enviado = JSON.parse(op.body);
                    return Promise.resolve(new Response(JSON.stringify({ ok: true, id: 'cteste000001', contestacao: { evento: enviado.evento, status: 'pendente' } }),
                        { status: 200, headers: { 'Content-Type': 'application/json' } }));
                }
                return fetchOriginal(url, op);
            };
            try {
                area.value = 'Estava de folga nesse dia (teste)';
                form.querySelector('[data-aval-enviar]').click();
                await window.__avalAte(() => enviado && !vista().querySelector('[data-aval-contestar="f0a0a0a0a0a1"]')
                    && /aguardando o gerente/i.test(vista().innerText), 5000);
            } finally {
                window.fetch = fetchOriginal;
            }
            if (!enviado || enviado.evento !== 'f0a0a0a0a0a1' || enviado.motivo !== 'Estava de folga nesse dia (teste)') problemas.push(`contestação enviada errada: ${JSON.stringify(enviado)}`);
            if (vista().querySelector('[data-aval-contestar="f0a0a0a0a0a1"]')) problemas.push('evento contestado continua com o botão');
            if (!/aguardando o gerente/i.test(vista().innerText)) problemas.push('evento contestado sem a situação "aguardando o gerente"');
        }
    } finally {
        window.__avalComoGerente();
        renderAvaliacao();
    }

    // 6b. Checklist de cada pessoa (placar, gráfico e tabela do roteiro): o gerente vê o de todos; o vendedor, o próprio
    // e o do time, sem virar ranking (servidor.py manda a ele só o próprio roteiro_por_vendedor; a tela também esconde)
    const checklistNaTela = () => {
        const cab = [...document.querySelectorAll('#tblVendedores thead th')];
        const col = cab.findIndex(th => /Atendimento/.test(th.textContent));
        const placar = [...document.querySelectorAll('#tblVendedores tbody tr')]
            .filter(tr => /\d/.test(tr.children[col]?.textContent || '')).map(tr => tr.querySelector('strong')?.textContent.trim());
        const roteiro = [...document.querySelectorAll('#tblRoteiro tbody tr')].map(tr => tr.children[0]?.textContent.trim());
        const grafico = [...document.querySelectorAll('[data-chart-text="chartQualidade"] li')].map(li => li.textContent.split(':')[0].trim());
        return { placar, roteiro, grafico };
    };
    try {
        renderSellers(baseRows());
        const doGerente = checklistNaTela();
        if (doGerente.placar.length < 2 || (TEM_GRAFICOS && doGerente.grafico.length < 2)) problemas.push(`gerente devia ver o checklist de cada um (placar: ${doGerente.placar.length}, gráfico: ${doGerente.grafico.length})`);
        window.__avalComoVendedor(eu);
        try {
            renderSellers(baseRows());
            const meu = shortName(eu);
            const { placar, roteiro, grafico } = checklistNaTela();
            if (placar.some(n => n !== meu)) problemas.push(`vendedor vê o checklist de colegas no placar: ${placar.join(', ')}`);
            if (roteiro.some(n => n !== meu)) problemas.push(`vendedor vê colegas na tabela do checklist: ${roteiro.join(', ')}`);
            if (grafico.some(n => n !== meu && n !== 'Time') || (TEM_GRAFICOS && !grafico.includes('Time'))) problemas.push(`gráfico do checklist do vendedor: ${grafico.join(', ')}`);
        } finally {
            window.__avalComoGerente();
            renderSellers(baseRows());
        }
    } catch (e) {
        problemas.push('checklist por pessoa quebrou a tela: ' + e.message);
    }

    // 7. Gerente: fila de contestações para decidir (a da base do jogo é de verdade: o POST vai ao servidor)
    if (decidir) {
        // As contestações vêm do servidor (GET /api/avaliacao/contestacoes): espera o aviso aparecer
        await window.__avalAte(() => document.querySelector('#avaliacaoFilaResumo [data-aval-abrir]'));
        const resumo = document.getElementById('avaliacaoFilaResumo');
        const abrir = resumo?.querySelector('[data-aval-abrir]');
        if (!abrir) problemas.push('gerente sem o aviso de contestações para decidir');
        else {
            abrir.click();
            const det = document.getElementById('avaliacaoPessoa');
            await window.__avalAte(() => det.querySelector('.aval-fila [data-aval-decidir="recusada"]'), 3000);
            const fila = det.querySelector('.aval-fila');
            const recusar = fila?.querySelector('[data-aval-decidir="recusada"]');
            if (!recusar) problemas.push('detalhe da pessoa sem a contestação para decidir');
            else {
                if (!/teste/i.test(fila.innerText)) problemas.push('a contestação não mostra o motivo do vendedor');
                const nota = fila.querySelector('textarea');
                if (!nota || nota.maxLength !== 300) problemas.push('decisão sem o campo de nota de até 300 caracteres');
                else nota.value = 'Conferido na conversa (teste)';
                recusar.click();
                // POST /api/avaliacao/decidir e o novo desenho da fila
                await window.__avalAte(() => /recusada/i.test(det.querySelector('.aval-fila')?.innerText || ''));
                if (!/recusada/i.test(det.querySelector('.aval-fila')?.innerText || '')) problemas.push('a decisão não apareceu na fila');
                semRolagem('fila de contestações');
            }
        }
    }

    // 8. Sem o bloco (data.js antigo) a tela não quebra
    const guardado = D.avaliacao;
    delete D.avaliacao;
    try {
        renderAvaliacao();
        if (typeof onGlobalChange === 'function') onGlobalChange();
        await espera(300);
        if (!/próxima atualização/i.test(vista().innerText)) problemas.push('sem o bloco avaliacao, sem o aviso de quando aparece');
        if (!/passos/.test(document.getElementById('bentoSellersQualidade')?.innerText || '')) problemas.push('sem o bloco avaliacao, o cartão do checklist sumiu');
    } catch (e) {
        problemas.push('sem o bloco avaliacao a tela quebrou: ' + e.message);
    } finally {
        D.avaliacao = guardado;
        renderAvaliacao();
    }
    semRolagem('Atendimento');
    return problemas;
};
