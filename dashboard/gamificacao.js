/* Avaliação do atendimento e jogo do atendimento (spec 018: uma régua só).
 * - Avaliação: cartão "Avaliação do atendimento" (Atendimento › Time). O gerente vê a tabela do time em ordem
 *   alfabética, sem posição nem medalha, e abre cada pessoa (12 semanas, "por que contou", vendas e assistências,
 *   contestações para decidir); a carteira vê só "Sua semana" e contesta os próprios eventos no prazo. Números do
 *   bloco DASHBOARD_DATA.avaliacao (avaliacao.py, rodado sempre pelo 03; o servidor manda à carteira só a entrada dela).
 * - Jogo: vista "Desafio" e mini-cartão "Sua semana" em Hoje, do bloco DASHBOARD_DATA.gamificacao (só com a chave
 *   MRMOTOS_GAMIFICACAO): estrelas, meta do time, dias limpos. Os itens com estrela já vêm da avaliação.
 * A tela não recalcula regra: só compara o relógio com prazos (cliente em risco, prazo da contestação). Sem o bloco,
 * a parte dele some ou avisa. Nomes globais com os prefixos "jogo" e "aval" (os scripts dividem o escopo global). */

const JOGO_OCULTO_KEY = 'mrmotos.jogoOculto';
const JOGO_VISTOS_KEY = 'mrmotos.jogoVistos';
const JOGO_ITENS = {
    resposta: { nome: 'Resposta no prazo', um: 'resposta no prazo', varios: 'respostas no prazo' },
    retomada: { nome: 'Retomada em dia', um: 'retomada em dia', varios: 'retomadas em dia' },
};
// v1.1: nada de "quebrou"; o dia com cliente esquecido é só um fato, e o coringa segura a sequência
const JOGO_ESTADO_HOJE = { limpo: 'hoje sem cliente esquecido até agora', em_risco: 'cliente esperando hoje',
    folga: 'folga hoje', esquecido: 'hoje teve cliente esquecido; amanhã é um dia novo',
    coringa: 'hoje o coringa segurou a sequência' };
const JOGO_PECAS = { resposta: 'resposta no prazo', meta_time: 'meta do time', dias_limpos: 'dias limpos',
    retomada: 'retomada', desafio: 'desafio da semana', evolucao: 'estrela de evolução' };

// ── regras de tela (puras: tests/regras_gamificacao.js) ─────────────────────────────────────────────────────────

function jogoPct(x) { return x == null ? '—' : Math.round(x * 100) + '%'; }
function jogoNum(x) { return x == null ? '—' : (Math.round(x * 10) / 10).toLocaleString('pt-BR'); }
function jogoDia(iso) { return iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}` : ''; }
function jogoIsoLocal(d) {
    const p = n => String(n).padStart(2, '0');
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}

// Hora de fechar a loja no dia de `agora` (18h; 12h no sábado; null no domingo e no feriado)
function jogoFechamento(agora, feriados = []) {
    const dia = jogoIsoLocal(agora).slice(0, 10);
    if (agora.getDay() === 0 || feriados.includes(dia)) return null;
    return agora.getDay() === 6 ? 12 : 18;
}

// O aviso de sequência em risco só aparece a partir das 16h (10h30 no sábado)
function jogoHoraDoAviso(agora, feriados = []) {
    const fecha = jogoFechamento(agora, feriados);
    if (fecha == null) return false;
    const min = agora.getHours() * 60 + agora.getMinutes();
    return min >= (fecha === 12 ? 10 * 60 + 30 : 16 * 60);
}

// Clientes de `vendedor` que vão passar de meio dia útil esperando até o fechamento de hoje (em_risco.ate, calculado
// pelo 03), menos os que ganharam registro de retomada depois da mensagem do cliente
function jogoEmRisco(conversas, vendedor, agora, retomadasPorId = {}, feriados = []) {
    const fecha = jogoFechamento(agora, feriados);
    if (fecha == null || !vendedor) return [];
    const hoje = jogoIsoLocal(agora).slice(0, 10);
    const limite = `${hoje}T${String(fecha).padStart(2, '0')}:00`;
    return (conversas || []).filter(c => {
        const r = c.em_risco;
        if (!r || r.vendedor !== vendedor || !r.ate || r.ate.slice(0, 10) !== hoje || r.ate > limite) return false;
        return !(retomadasPorId[c.id] || []).some(reg => (reg.em || '') > r.desde);
    });
}

function jogoTextoFaltam(nome, item) {
    const p = item && item.proxima;
    if (!p || !p.faltam) return '';
    const it = JOGO_ITENS[nome] || { um: 'caso no prazo', varios: 'casos no prazo' };
    return `faltam ${p.faltam} ${p.faltam === 1 ? it.um : it.varios} para ${p.faixa}`;
}

function jogoTextoRisco(n, fecha, dias, baseIso) {
    if (!n) return '';
    const base = baseIso ? ` (base das ${baseIso.slice(11, 16)})` : '';
    const meta = !dias ? 'fechar o dia limpo' : `manter ${dias === 1 ? '1 dia limpo' : dias + ' dias limpos'}`;
    return `${n === 1 ? '1 cliente esperando' : n + ' clientes esperando'}: responda até ${fecha}h para ${meta}${base}`;
}

// Novidades (conquista, semana fechada) que este usuário ainda não viu
function jogoNovidades(entrada, vistos) {
    return ((entrada && entrada.novidades) || []).filter(n => !vistos.has(n.chave));
}

function jogoTextoNovidade(n, regras) {
    if (n.tipo === 'semana') return `Semana de ${jogoDia(n.id)} fechada: ${n.estrelas} de ${n.possiveis} estrelas`;
    const c = ((regras && regras.conquistas) || []).find(x => x.id === n.id);
    return `Conquista: ${c ? c.nome : n.id}`;
}

// v1.1: linhas da sequência de dias limpos. A volta ao dia limpo é destacada; o coringa aparece; nunca "quebrou"
function jogoTextosSequencia(seq, regras, ligaEm = '') {
    const s = seq || {};
    if (s.ligada === false) {
        return [ligaEm ? `Os dias limpos entram no jogo em ${ligaEm}; até lá, só a contagem.` : 'Os dias limpos entram no jogo numa próxima etapa.'];
    }
    const linhas = [];
    if (s.voltou) linhas.push('De volta aos dias limpos');
    const coringa = Number(((regras || {}).dia_limpo || {}).coringa_semana || 0);
    if (coringa) {
        linhas.push(s.coringas > 0
            ? `${s.coringas} ${s.coringas === 1 ? 'coringa' : 'coringas'} nesta semana: o primeiro dia com cliente esquecido não zera a sequência`
            : 'O coringa da semana já foi usado; na segunda-feira vem outro');
    }
    return linhas;
}

// Estrela de evolução (v1.1): pontos sobre a mediana das 4 semanas antes do ciclo
function jogoTextoEvolucao(nome, regras) {
    const pp = ((regras || {}).evolucao_pp || {})[nome];
    const pontos = Math.round((pp != null ? pp : nome === 'retomada' ? 0.03 : 0.05) * 100);
    return `evolução: +${pontos} pontos sobre a mediana das suas 4 semanas`;
}

// Prêmio do time (v1.1): proporcional aos dias trabalhados, quando a configuração pede
function jogoTextoPremio(meta, semana) {
    const m = meta || {};
    if (!m.premio) return '';
    if (m.proporcional) {
        const parte = semana && semana.premio_parte != null ? ` (sua parte: ${jogoPct(semana.premio_parte)})` : '';
        return `Prêmio: ${m.premio}, proporcional aos dias trabalhados${parte}`;
    }
    return `Prêmio: ${m.premio}, para quem trabalhou 3 dias ou mais`;
}

// Dia em que uma peça do jogo liga, pelo calendário das etapas do piloto (DD/MM, ou '' sem a peça)
function jogoLigaEm(peca, etapas) {
    const e = ((etapas || {}).calendario || []).find(x => (x.liga || []).includes(peca));
    return e ? jogoDia(e.semana) : '';
}

// ── Avaliação do atendimento: regras de tela (puras) ───────────────────────────────────────────────────────────

const AVAL_FAIXAS_NOMES = ['abaixo do bronze', 'bronze', 'prata', 'ouro'];
const AVAL_MINIMOS = { resposta: 8, retomada: 5, atendimento: 6 };   // abaixo disso, o número aparece sem cor
const AVAL_PASSOS = {
    se_apresentou: 'Se apresentou', qualificou_pagamento: 'Descobriu o pagamento', apresentou_a_moto: 'Mostrou a moto',
    ofereceu_simulacao: 'Ofereceu simulação', ofereceu_alternativa: 'Ofereceu alternativa', convidou_visita: 'Convidou para visita',
    pediu_fechamento: 'Pediu o fechamento', fez_follow_up: 'Fez follow-up',
};
const AVAL_TIPOS = {
    resposta: 'Lead respondido no prazo', resposta_fora: 'Lead fora do prazo', retomada: 'Retomada',
    retomada_fora: 'Retomada não feita', esquecido: 'Cliente esquecido', abandonado: 'Cliente sem resposta',
    roteiro: 'Checklist do atendimento', venda: 'Venda', assistencia: 'Assistência na venda',
};
const AVAL_STATUS = { pendente: 'aguardando o gerente', aceita: 'aceita: corrigida na próxima atualização', recusada: 'recusada' };
// Régua das notas da IA que ficam só para o gerente (spec 018): o que é 3, 6, 8 e 10
const AVAL_REGUA = {
    // Mesma régua do prompt da IA (scripts/02_classificar_ia.py, REVISAO_PROMPT v3.2): mudou lá, muda aqui
    cordialidade: [[3, 'seco ou ríspido, sem cumprimento, ignora o que o cliente disse'],
        [6, 'educado, mas frio: só responde, sem cumprimento nem nome'],
        [8, 'cumprimenta, trata o cliente pelo nome ou com gentileza, agradece, tom amistoso'],
        [10, 'tudo do 8 e ainda acolhe a dúvida, a pressa ou a reclamação com empatia']],
    clareza: [[3, 'não responde o que foi perguntado, ou responde confuso'],
        [6, 'responde em parte ou vago ("tem sim", "depende"), sem o valor ou a condição'],
        [8, 'responde o que foi perguntado, com o preço ou a condição, em poucas mensagens'],
        [10, 'tudo do 8, completo e organizado, sem deixar pergunta sem resposta']],
};

function avalTaxa(par) { return Array.isArray(par) && par[1] > 0 ? par[0] / par[1] : null; }

// Faixa fixa de um item (0 = abaixo do bronze ... 3 = ouro). Sem faixa ou abaixo da amostra mínima: sem cor (null)
function avalNivel(par, faixas, minimo = 0) {
    const taxa = avalTaxa(par);
    const pouca = taxa != null && par[1] < minimo;
    const nivel = taxa == null || pouca || !Array.isArray(faixas) ? null : faixas.filter(f => taxa >= f - 1e-9).length;
    return { taxa, nivel, pouca };
}

// Até `dias` depois de a semana fechar (a semana fecha na segunda seguinte, às 12h): o mesmo prazo do avaliacao.py
function avalPrazoContestacao(semana, dias = 7) {
    const [a, m, d] = String(semana || '').split('-').map(Number);
    return new Date(a, (m || 1) - 1, (d || 1) + 7 + dias, 12, 0);
}

// O botão Contestar: evento contestável (o 03 marca: falta da própria pessoa), sem pedido feito e ainda no prazo
// pelo relógio de agora (o painel pode ter sido gerado antes de o prazo vencer)
function avalPodeContestar(e, agora, dias = 7, pedidos = null) {
    if (!e || !e.contestavel || e.contestacao || (pedidos && pedidos.has(e.id))) return false;
    return agora <= avalPrazoContestacao(e.semana, dias);
}

function avalTextoVendas(v) {
    const f = (v && v.fechadas) || 0, a = (v && v.assistencias) || 0;
    const partes = [f ? `${f} ${f === 1 ? 'venda' : 'vendas'}` : '', a ? `${a} ${a === 1 ? 'assistência' : 'assistências'}` : ''].filter(Boolean);
    return partes.length ? partes.join(' e ') : 'nenhuma';
}

function avalTextoPassos(at) { return at && at.aplicaveis ? `${jogoNum(at.feitos)} de ${jogoNum(at.aplicaveis)} passos` : '—'; }

// Pessoas da avaliação em ordem alfabética: nunca pela nota
function avalNomes(bloco) {
    return Object.keys((bloco && bloco.vendedores) || {}).sort((x, y) => x.localeCompare(y, 'pt-BR'));
}

// O que o evento fez na conta da pessoa, em palavras
function avalResultado(e) {
    if (e.tipo === 'roteiro' && e.aplicaveis != null) return `${e.feitos} de ${e.aplicaveis} passos`;
    if (e.resultado === 'time') return 'ficou com o time';
    if (e.resultado === 'fora') return e.peso != null && e.peso !== 1 ? `faltou (dividido: ${jogoNum(e.peso)})` : 'faltou';
    return 'contou';
}

// ── estado da tela ─────────────────────────────────────────────────────────────────────────────────────────────

function jogoBloco() { return (typeof D !== 'undefined' && D && D.gamificacao) || null; }
function avalBloco() { return (typeof D !== 'undefined' && D && D.avaliacao) || null; }
function jogoGerente() { return typeof gerenteNoPainel === 'function' ? gerenteNoPainel() : true; }
function jogoMeuVendedor() {
    const b = jogoBloco();
    return b && typeof vendedorAtual !== 'undefined' && vendedorAtual && (b.vendedores || {})[vendedorAtual] ? vendedorAtual : '';
}
function avalMeuVendedor() {
    const b = avalBloco();
    return b && typeof vendedorAtual !== 'undefined' && vendedorAtual && (b.vendedores || {})[vendedorAtual] ? vendedorAtual : '';
}
function avalNomeCurto(v) { return typeof shortName === 'function' ? shortName(v) : v; }
// Em "sombra" só o gerente vê; ligado, todo login vê pelo menos a meta do time
function jogoVisivel() {
    const b = jogoBloco();
    return !!b && (jogoGerente() || b.modo !== 'sombra');
}
function jogoOculto() { try { return localStorage.getItem(JOGO_OCULTO_KEY) === '1'; } catch (e) { return false; } }
function jogoChaveVistos() { return JOGO_VISTOS_KEY + ':' + ((typeof usuarioAtual !== 'undefined' && usuarioAtual) || 'local'); }
function jogoVistos() {
    try { return new Set(JSON.parse(localStorage.getItem(jogoChaveVistos()) || '[]')); } catch (e) { return new Set(); }
}
function jogoMarcarVistos(chaves) {
    const v = jogoVistos();
    chaves.forEach(k => v.add(k));
    try { localStorage.setItem(jogoChaveVistos(), JSON.stringify([...v].slice(-200))); } catch (e) {}
}
function jogoRiscoAgora(vendedor) {
    const b = jogoBloco();
    const feriados = (b && b.regras && b.regras.feriados) || [];
    return jogoEmRisco(D.conversas, vendedor, new Date(), typeof retomadas !== 'undefined' ? retomadas : {}, feriados);
}

function jogoAtualizarVisibilidade() {
    const ver = jogoVisivel();
    document.querySelectorAll('[data-visao="desafio"]').forEach(b => { b.hidden = !ver; });
    const grupo = document.getElementById('visaoDesafio');
    if (grupo && !ver && !grupo.hidden && typeof primeiraVisao === 'function') primeiraVisao('sellers');
}

// Avaliação: semana escolhida, pessoa aberta, contestação sendo escrita, contestações do servidor (gerente) e as
// enviadas nesta sessão (vendedor)
const avalEstado = { semana: null, pessoa: null, contestando: null, contestacoes: null, carregando: false, enviadas: new Map(),
    todos: null };

// ── pedaços do jogo ────────────────────────────────────────────────────────────────────────────────────────────

function jogoEstrelas(n, cinza) {
    return `<span class="jogo-estrelas${cinza ? ' jogo-cinza' : ''}" role="img" aria-label="${cinza ? 'sem amostra' : n + ' de 3 estrelas'}">`
        + [0, 1, 2].map(i => `<span class="jogo-estrela${i < n ? ' on' : ''}">${ic('star')}</span>`).join('') + '</span>';
}

function jogoBarra(taxa, alvo, rotulo) {
    const v = Math.max(0, Math.min(100, Math.round((taxa || 0) * 100)));
    const a = alvo == null ? null : Math.round(alvo * 100);
    return `<div class="jogo-barra${taxa != null && alvo != null && taxa >= alvo ? ' batida' : ''}" role="progressbar" aria-label="${esc(rotulo)}"
        aria-valuemin="0" aria-valuemax="100" aria-valuenow="${v}"><span style="width:${v}%"></span>${a != null ? `<i style="left:${a}%"></i>` : ''}</div>`;
}

function jogoLinhaItem(nome, item, b) {
    const it = JOGO_ITENS[nome] || { nome };
    const cinza = item.amostra === 'pouca';
    const semana = item.semana || [];
    const rotulo = cinza ? 'pouca amostra' : item.amostra === '4sem' ? '4 sem.' : 'semana';
    const faltam = jogoTextoFaltam(nome, item);
    const liga = item.ligado === false ? jogoLigaEm(nome, b && b.etapas) : '';
    return `<li class="jogo-item${cinza ? ' cinza' : ''}">
        <div class="jogo-item-topo"><strong>${esc(it.nome)}</strong>${item.ligado === false
            ? `<span class="jogo-rotulo">${liga ? `vale estrela a partir de ${esc(liga)}` : 'ainda sem estrela'}</span>` : jogoEstrelas(item.estrelas, cinza)}</div>
        <div class="jogo-item-numeros">
            <span class="jogo-taxa">${cinza ? '—' : jogoPct(item.taxa)}</span>
            <span class="jogo-rotulo">${esc(rotulo)}${item.amostra === '4sem' ? ` · ${jogoNum(item.feitos)} de ${jogoNum(item.total)}` : ''}</span>
            <span class="jogo-rotulo">esta semana: ${semana[1] ? `${jogoNum(semana[0])} de ${jogoNum(semana[1])} (${jogoPct(item.taxa_semana)})` : 'sem casos'}</span>
            ${item.evolucao ? `<span class="jogo-evolucao">↑ ${esc(jogoTextoEvolucao(nome, b && b.regras))}</span>` : ''}
        </div>
        ${faltam ? `<p class="jogo-faltam">${esc(faltam)}</p>` : ''}
    </li>`;
}

// Os outros itens da avaliação da pessoa na semana do jogo (checklist, vendas e assistências, esquecidos)
function jogoResumoAvaliacao(nome, semana) {
    const b = avalBloco();
    const e = b && (b.vendedores || {})[nome];
    const s = e && ((e.semanas || []).find(x => x.inicio === semana) || (e.semanas || [])[0]);
    if (!s) return '';
    return `<p class="jogo-aval">${ic('clipboard')} Na sua avaliação: atendimento ${esc(avalTextoPassos(s.atendimento))}
        · vendas: ${esc(avalTextoVendas(s.vendas))} · esquecidos: ${s.esquecidos || 0}
        <button type="button" class="btn-link" data-jogo="avaliacao">Por que contou →</button></p>`;
}

function jogoCartaoSemana(nome, entrada, b, titulo, comAvaliacao = false) {
    const s = entrada.semana || {};
    const itens = (b.regras.itens || Object.keys(s.itens || {})).filter(n => (s.itens || {})[n]);
    return `<div class="jogo-semana">
        ${titulo ? `<h4 class="jogo-nome">${esc(titulo)}</h4>` : ''}
        <ul class="jogo-itens">${itens.map(n => jogoLinhaItem(n, s.itens[n], b)).join('')}</ul>
        <p class="jogo-nota">${ic('star')} <strong>${s.estrelas || 0} de ${s.possiveis || 0}</strong> estrelas na semana
            ${s.possiveis ? '' : '<span class="jogo-rotulo">(ainda sem amostra)</span>'}</p>
        ${comAvaliacao ? jogoResumoAvaliacao(nome, (b.semana || {}).inicio) : ''}
    </div>`;
}

function jogoCartaoSequencia(entrada, b, nome) {
    const seq = entrada.sequencia || { dias: 0, recorde: 0 };
    const risco = jogoRiscoAgora(nome);
    const fecha = jogoFechamento(new Date(), b.regras.feriados || []);
    const conquistas = new Set((entrada.conquistas || []).map(c => c.id));
    const linhas = jogoTextosSequencia(seq, b.regras, jogoLigaEm('dias_limpos', b.etapas));
    return `<div class="jogo-sequencia">
        <p class="jogo-seq-numero">${ic('flame')} <strong>${seq.dias}</strong> ${seq.dias === 1 ? 'dia limpo' : 'dias limpos'} seguidos</p>
        ${seq.voltou ? `<p class="jogo-voltou">${ic('check-circle')} De volta aos dias limpos</p>` : ''}
        <p class="jogo-rotulo">Recorde: ${seq.recorde} · ${esc(JOGO_ESTADO_HOJE[seq.hoje] || '')}</p>
        ${linhas.filter(l => l !== 'De volta aos dias limpos').map(l => `<p class="jogo-rotulo">${esc(l)}</p>`).join('')}
        ${risco.length && fecha ? `<p class="jogo-risco">${ic('alert')} ${esc(jogoTextoRisco(risco.length, fecha, seq.dias, b.base_ate && b.base_ate.whatsapp))}</p>
            <button type="button" class="btn-tool btn-tool-destaque" data-jogo="ver-clientes">${ic('play')} Ver clientes</button>` : ''}
        <ul class="jogo-conquistas">${(b.regras.conquistas || []).map(c => `<li class="${conquistas.has(c.id) ? 'ganha' : ''}">
            <span class="jogo-medalha">${ic(conquistas.has(c.id) ? 'trophy' : 'target')}</span>
            <span><strong>${esc(c.nome)}</strong><small>${esc(c.regra)}</small></span></li>`).join('')}</ul>
    </div>`;
}

function jogoRevisao(b) {
    const nomes = Object.keys(b.analise || {}).sort((x, y) => x.localeCompare(y, 'pt-BR'));
    const existe = new Set(D.conversas.map(c => c.id));
    return nomes.map(v => {
        const ids = (b.analise[v].revisao || []).filter(id => existe.has(id));
        return `<div class="jogo-revisao-linha"><strong>${esc(avalNomeCurto(v))}</strong>
            ${ids.length ? ids.map((id, i) => `<button type="button" class="btn-view-lead" data-ficha="${esc(id)}">Ficha ${i + 1}</button>`).join('')
                : '<span class="jogo-rotulo">nenhuma conversa contou na semana</span>'}</div>`;
    }).join('');
}

// ── vista Desafio ──────────────────────────────────────────────────────────────────────────────────────────────

function renderDesafio() {
    jogoAtualizarVisibilidade();
    const el = document.getElementById('desafioConteudo');
    const b = jogoBloco();
    if (!el || !b || !jogoVisivel()) return;
    const gerente = jogoGerente();
    const eu = jogoMeuVendedor();
    const t = b.time || {};
    const sem = b.semana || {};
    const meta = t.meta || {};
    const base = b.base_ate && b.base_ate.whatsapp;
    const faixa = `Semana de ${jogoDia(sem.inicio)} a ${jogoDia(sem.fim)} · ${sem.estado === 'fechada' ? 'fechada' : 'parcial'}`
        + (base ? ` · base do WhatsApp até ${jogoDia(base)} ${base.slice(11, 16)}` : '')
        + (b.instagram_medido ? '' : ' · Instagram ainda não medido') + (b.modo === 'sombra' ? ' · modo sombra (só o gerente vê)' : '');
    const dz = t.desafio;
    const minha = eu ? b.vendedores[eu] : null;
    const contrib = minha && minha.semana && minha.semana.desafio;
    const premio = jogoTextoPremio(meta, minha && minha.semana);
    const metaLiga = meta.ligada === false ? jogoLigaEm('meta_time', b.etapas) : '';
    let individual;
    if (gerente) {
        const nomes = Object.keys(b.vendedores || {}).sort((x, y) => x.localeCompare(y, 'pt-BR'));
        individual = `<div class="chart-card bento-span-12 jogo-card">
            <div class="bento-card-head"><h3 class="chart-title">${ic('users')} Semana de cada vendedor</h3>
                <span class="badge badge-neutral">ordem alfabética</span></div>
            <div class="jogo-grade-vendedores">${nomes.map(v => `<div class="jogo-mini-card">
                ${jogoCartaoSemana(v, b.vendedores[v], b, avalNomeCurto(v))}
                <p class="jogo-rotulo">${ic('flame')} ${(b.vendedores[v].sequencia || {}).dias || 0} dias limpos
                    · ${(b.risco_por_vendedor || {})[v] || 0} em risco hoje</p></div>`).join('') || '<p class="chart-help">Ninguém jogando ainda.</p>'}</div>
        </div>`;
    } else if (minha) {
        individual = `<div class="chart-card bento-span-8 jogo-card">
                <div class="bento-card-head"><h3 class="chart-title">${ic('star')} Sua semana</h3>
                    <span class="badge badge-neutral">comparada com faixas fixas e com você</span></div>
                ${jogoCartaoSemana(eu, minha, b, '', true)}
            </div>
            <div class="chart-card bento-span-4 jogo-card">
                <div class="bento-card-head"><h3 class="chart-title">${ic('flame')} Sequência</h3></div>
                ${jogoCartaoSequencia(minha, b, eu)}
            </div>`;
    } else {
        individual = '';
    }
    const etapas = ((b.etapas || {}).calendario || []);
    el.innerHTML = `
        <p class="jogo-faixa bento-span-12">${esc(faixa)}</p>
        <div class="chart-card bento-span-12 jogo-card">
            <div class="bento-card-head"><h3 class="chart-title">${ic('target')} Meta do time</h3>
                <span class="badge badge-neutral">${meta.dias_restantes != null ? `${meta.dias_restantes} ${meta.dias_restantes === 1 ? 'dia' : 'dias'} de loja até sábado` : ''}</span></div>
            <p class="jogo-meta-texto">No prazo <strong>${jogoPct(t.no_prazo && t.no_prazo.taxa)}</strong> de ${jogoPct(meta.alvo)}
                ${meta.batida ? `<span class="badge badge-success">${ic('check-circle')} meta batida</span>` : ''}
                ${meta.atipica ? '<span class="badge badge-neutral">semana atípica: a meta não sobe</span>' : ''}</p>
            ${t.no_prazo && t.no_prazo.taxa != null ? jogoBarra(t.no_prazo.taxa, meta.alvo, 'No prazo do time') : ''}
            ${t.vendas ? `<p class="jogo-meta-texto">Vendas da semana: <strong>${t.vendas.feitas != null ? `${t.vendas.feitas} de ${t.vendas.meta}` : jogoPct(t.vendas.taxa)}</strong></p>
                ${jogoBarra(t.vendas.feitas != null ? t.vendas.feitas / t.vendas.meta : t.vendas.taxa, 1, 'Vendas da semana')}` : ''}
            <p class="chart-help">Lead novo respondido com conteúdo em 15 min úteis (loja aberta) ou até as 9h (loja fechada).
                Só o “oi” não conta aqui; por isso este número é menor que o “Até 15 min úteis” do Placar, que aceita qualquer 1ª mensagem.
                A venda conta para quem fechou e entra aqui, na meta do time, sem estrela individual.
                ${metaLiga ? `A meta liga em ${esc(metaLiga)}; até lá, só o número.` : 'A meta só sobe depois de batida.'}
                ${premio ? `<strong>${esc(premio)}</strong>.` : ''}</p>
        </div>
        ${individual}
        ${dz ? `<div class="chart-card bento-span-6 jogo-card">
            <div class="bento-card-head"><h3 class="chart-title">${ic('trophy')} Desafio da semana: ${esc(dz.titulo)}</h3>
                ${dz.batido ? `<span class="badge badge-success">cumprido</span>` : ''}</div>
            <p class="chart-help">${esc(dz.regra)}</p>
            <p class="jogo-meta-texto">Time: <strong>${jogoPct(dz.taxa)}</strong> de ${jogoPct(dz.alvo)}</p>
            ${dz.taxa != null ? jogoBarra(dz.taxa, dz.alvo, 'Desafio do time') : ''}
            ${contrib ? `<p class="jogo-rotulo">Você: ${contrib.feitos} de ${contrib.total}</p>` : ''}
        </div>` : ''}
        ${gerente ? `<div class="chart-card bento-span-12 jogo-card">
            <div class="bento-card-head"><h3 class="chart-title">${ic('clipboard')} Avaliação de cada vendedor</h3>
                <span class="badge badge-neutral">um lugar só</span></div>
            <p class="chart-help">Resposta, retomada, checklist, vendas e assistências de cada um, com o "por que contou" e as
                contestações para decidir, ficam na Avaliação do atendimento.</p>
            <button type="button" class="btn-tool btn-tool-destaque" data-jogo="avaliacao">${ic('clipboard')} Abrir a Avaliação do atendimento</button>
        </div>
        <div class="chart-card bento-span-12 jogo-card">
            <div class="bento-card-head"><h3 class="chart-title">${ic('search')} Revisão do dono</h3>
                <span class="badge badge-neutral">5 conversas por vendedor que contaram no prazo</span></div>
            <div class="jogo-revisao">${jogoRevisao(b)}</div>
        </div>` : ''}
        <details class="chart-card bento-span-12 jogo-card jogo-como">
            <summary>${ic('help')} Como funciona</summary>
            <ul>${(b.regras.como_funciona || []).map(x => `<li>${esc(x)}</li>`).join('')}</ul>
            <ul>${Object.entries(b.regras.faixas || {}).map(([n, f]) => `<li><strong>${esc((JOGO_ITENS[n] || { nome: n }).nome)}</strong>:
                ${esc((b.regras.textos || {})[n] || '')} Bronze ${jogoPct(f[0])}, prata ${jogoPct(f[1])}, ouro ${jogoPct(f[2])};
                mínimo de ${(b.regras.minimos || {})[n]} casos.</li>`).join('')}</ul>
            ${etapas.length ? `<p class="chart-help"><strong>Etapas do piloto</strong></p>
                <ul>${etapas.map(x => `<li>${jogoDia(x.semana)}: ${esc((x.liga || []).map(p => JOGO_PECAS[p] || p).join(', '))}</li>`).join('')}</ul>` : ''}
            <p class="chart-help">Regras versão ${b.regras.versao}.</p>
            <label class="gerenciar-opcao"><input type="checkbox" id="jogoOcultar" ${jogoOculto() ? 'checked' : ''}> Ocultar o jogo para mim
                (esconde o mini-cartão e os avisos neste navegador; a conta continua)</label>
        </details>`;
}

// ── mini-cartão (Visão Geral, Hoje) ────────────────────────────────────────────────────────────────────────────

function renderMinhaSemana() {
    jogoAtualizarVisibilidade();
    const el = document.getElementById('cardMinhaSemana');
    if (!el) return;
    const b = jogoBloco();
    const eu = jogoMeuVendedor();
    if (!b || !eu || b.modo === 'sombra' || jogoOculto()) { el.hidden = true; return; }
    const e = b.vendedores[eu];
    const s = e.semana || {};
    const seq = e.sequencia || {};
    const agora = new Date();
    const fecha = jogoFechamento(agora, b.regras.feriados || []);
    const risco = jogoHoraDoAviso(agora, b.regras.feriados || []) ? jogoRiscoAgora(eu) : [];
    el.hidden = false;
    el.innerHTML = `<button type="button" class="jogo-mini-abrir" data-jogo="abrir">
            <span class="jogo-mini-linha">${ic('star')} <strong>${s.estrelas || 0}/${s.possiveis || 0}</strong>
            · ${ic('flame')} ${seq.dias || 0} ${seq.dias === 1 ? 'dia limpo' : 'dias limpos'}${seq.voltou ? ' (de volta!)' : ''}</span>
            <span class="jogo-rotulo">Sua semana no jogo${b.time && b.time.no_prazo && b.time.no_prazo.taxa != null ? ` · time ${jogoPct(b.time.no_prazo.taxa)} de ${jogoPct(b.time.meta.alvo)}` : ''}</span></button>
        ${risco.length ? `<p class="jogo-risco">${ic('alert')} ${esc(jogoTextoRisco(risco.length, fecha, seq.dias || 0, b.base_ate && b.base_ate.whatsapp))}
            <button type="button" class="btn-tool btn-tool-destaque" data-jogo="ver-clientes">${ic('play')} Ver clientes</button></p>` : ''}`;
}

// ── avisos (só no painel, uma vez cada) ────────────────────────────────────────────────────────────────────────

function avisosDoJogo() {
    renderMinhaSemana();
    const b = jogoBloco();
    const eu = jogoMeuVendedor();
    if (!b || !eu || b.modo === 'sombra' || jogoOculto() || typeof mostrarAviso !== 'function') return;
    const vistos = jogoVistos();
    const novas = jogoNovidades(b.vendedores[eu], vistos);
    const textos = novas.map(n => jogoTextoNovidade(n, b.regras));
    const agora = new Date();
    const chaveRisco = 'risco:' + jogoIsoLocal(agora).slice(0, 10);
    const risco = jogoHoraDoAviso(agora, b.regras.feriados || []) && !vistos.has(chaveRisco) ? jogoRiscoAgora(eu) : [];
    if (risco.length) textos.push(jogoTextoRisco(risco.length, jogoFechamento(agora, b.regras.feriados || []),
        (b.vendedores[eu].sequencia || {}).dias || 0, b.base_ate && b.base_ate.whatsapp));
    if (!textos.length) return;
    jogoMarcarVistos([...novas.map(n => n.chave), ...(risco.length ? [chaveRisco] : [])]);
    mostrarAviso(textos.join(' · '));
}

function jogoVerClientes() {
    const ids = jogoRiscoAgora(jogoMeuVendedor()).map(c => c.id);
    if (!ids.length) return;
    showTab('opportunities');
    aplicarFiltroFila('todas', 'alta,media', ids, { manterOrdem: true });
    abrirAtender();
}

// ══ Avaliação do atendimento (Atendimento › Time) ══════════════════════════════════════════════════════════════

// "Todo o período" no seletor de semana (pedido do dono, 2026-11-09): as semanas somadas. Pares [feitos, casos] e
// contagens somam; a 1ª resposta e as taxas informativas viram a média das semanas pesada pelos leads (não dá para
// refazer a mediana sem os casos), marcada com "≈"
const AVAL_TODAS = 'todas';
function avalSomarSemanas(semanas) {
    const lista = (semanas || []).filter(s => s && typeof s === 'object');
    if (!lista.length) return null;
    const soma = { todas: true, semanas: lista.length, fechada: lista.every(s => s.fechada), corrigida: lista.some(s => s.corrigida) };
    const somar = (xs, f) => xs.reduce((a, x) => a + (Number(f(x)) || 0), 0);
    ['resposta', 'retomada', 'no_prazo', 'fila_noite', 'sem_resposta_1dia', 'ritmo', 'objecoes'].forEach(k => {
        const pares = lista.map(s => s[k]).filter(p => Array.isArray(p) && p.length === 2);
        if (pares.length) soma[k] = [somar(pares, p => p[0]), somar(pares, p => p[1])];
    });
    ['esquecidos', 'abandonados', 'so_registro', 'pegou_atrasado', 'dias_trabalhados', 'dias_limpos', 'dias_coringa',
        'dias_sem_mensagem', 'sem_dono'].forEach(k => {
        if (lista.some(s => typeof s[k] === 'number')) soma[k] = somar(lista, s => s[k]);
    });
    if (lista.some(s => s.vendas && typeof s.vendas === 'object')) {
        soma.vendas = { fechadas: somar(lista, s => (s.vendas || {}).fechadas), assistencias: somar(lista, s => (s.vendas || {}).assistencias) };
    } else if (lista.some(s => typeof s.vendas === 'number')) soma.vendas = somar(lista, s => s.vendas);
    const ats = lista.map(s => s.atendimento).filter(a => a && typeof a === 'object');
    if (ats.length) {
        soma.atendimento = { feitos: somar(ats, a => a.feitos), aplicaveis: somar(ats, a => a.aplicaveis), itens: {} };
        ats.forEach(a => Object.entries(a.itens || {}).forEach(([i, p]) => {
            const x = soma.atendimento.itens[i] || [0, 0];
            soma.atendimento.itens[i] = [x[0] + ((p && p[0]) || 0), x[1] + ((p && p[1]) || 0)];
        }));
    }
    const leads = s => (Array.isArray(s.resposta) ? Number(s.resposta[1]) || 0 : 0);
    ['t1_p50', 't1_p90', 'ate5', 'ate15', 'ate60', 'comecou_vazia'].forEach(k => {
        const xs = lista.filter(s => s[k] != null && leads(s) > 0);
        const peso = somar(xs, leads);
        if (peso) { const m = somar(xs, s => s[k] * leads(s)) / peso; soma[k] = k.startsWith('t1_') ? Math.round(m) : m; }
    });
    ['cordialidade', 'clareza'].forEach(k => {
        const xs = lista.filter(s => s[k] != null);
        if (xs.length) soma[k] = Math.round(somar(xs, s => s[k]) / xs.length * 10) / 10;
    });
    return soma;
}
function avalLinha(entrada, semana) {
    if (semana === AVAL_TODAS) return avalSomarSemanas(entrada && entrada.semanas);
    return ((entrada && entrada.semanas) || []).find(s => s.inicio === semana) || null;
}
function avalLinhaTime(b, semana) {
    // Na carteira o time vem só em percentual por semana (sem as contagens): sem como somar, o período fica sem o time
    if (semana === AVAL_TODAS) return (((b.time || {}).semanas) || []).some(s => s && 'percentual' in s) ? null : avalSomarSemanas((b.time || {}).semanas);
    return (((b.time || {}).semanas) || []).find(s => s.inicio === semana) || null;
}
function avalSemana(b) {
    const lista = b.semanas || [];
    if (avalEstado.semana !== AVAL_TODAS && !lista.includes(avalEstado.semana)) avalEstado.semana = lista[0] || null;
    return avalEstado.semana;
}
// "semana de 02/11" ou "todo o período (12 semanas)"
function avalNomeSemana(b, semana) {
    return semana === AVAL_TODAS ? `todo o período (${(b.semanas || []).length} semanas)` : `semana de ${jogoDia(semana)}`;
}
function avalT1(s) { return s.t1_p50 == null ? '—' : `${s.todas ? '≈' : ''}${jogoNum(s.t1_p50)} min`; }
function avalMinimos() {
    const m = ((jogoBloco() || {}).regras || {}).minimos || {};
    return { resposta: m.resposta || AVAL_MINIMOS.resposta, retomada: m.retomada || AVAL_MINIMOS.retomada,
        atendimento: m.roteiro || AVAL_MINIMOS.atendimento };
}
function avalQuando(q) { return q ? (q.length > 10 ? `${jogoDia(q)} ${q.slice(11, 16)}` : jogoDia(q)) : ''; }
function avalConversaExiste(id) { return !!id && typeof D !== 'undefined' && (D.conversas || []).some(c => c.id === id); }

// Número com a cor da faixa fixa (nunca vermelho: abaixo do bronze fica neutro) e o nome da faixa para quem não vê cor
function avalChip(par, faixas, minimo) {
    const { taxa, nivel, pouca } = avalNivel(par, faixas, minimo);
    if (taxa == null) return '<span class="aval-chip aval-sem">—</span>';
    const nome = nivel == null ? (pouca ? 'pouca amostra, sem faixa' : '') : AVAL_FAIXAS_NOMES[nivel];
    return `<span class="aval-chip${nivel == null ? '' : ' aval-faixa-' + nivel}"${nome ? ` title="${esc(nome)}"` : ''}>${jogoPct(taxa)}`
        + `${nome ? `<span class="sr-only">, ${esc(nome)}</span>` : ''}</span>`;
}

function avalCelula(par, faixas, minimo, sub) {
    if (avalTaxa(par) == null) return '<td class="num aval-vazia">—</td>';
    return `<td class="num">${avalChip(par, faixas, minimo)} <small>${sub || `${jogoNum(par[0])} de ${jogoNum(par[1])}`}</small></td>`;
}

function avalVendasCelula(v) {
    const f = (v && v.fechadas) || 0, a = (v && v.assistencias) || 0;
    return `${f}${a ? ` <small>+${a} ${a === 1 ? 'assistência' : 'assistências'}</small>` : ''}`;
}

function avalSeletorSemana(b, semana) {
    const todas = `<option value="${AVAL_TODAS}"${semana === AVAL_TODAS ? ' selected' : ''}>Todo o período · ${(b.semanas || []).length} semanas</option>`;
    return `<label class="aval-semana">Semana
        <select id="avaliacaoSemana">${todas}${(b.semanas || []).map(s => {
            const t = avalLinhaTime(b, s);
            const fim = new Date(s + 'T12:00');
            fim.setDate(fim.getDate() + 5);
            return `<option value="${esc(s)}"${s === semana ? ' selected' : ''}>${jogoDia(s)} a ${jogoDia(jogoIsoLocal(fim))}${t && t.fechada ? ' · fechada' : ' · parcial'}</option>`;
        }).join('')}</select></label>`;
}

function avalLegenda(b) {
    const f = (b.regras || {}).faixas || {};
    const min = avalMinimos();
    const linha = (nome, chave) => (f[chave] ? `<li><strong>${nome}</strong>: bronze ${jogoPct(f[chave][0])}, prata ${jogoPct(f[chave][1])}, ouro ${jogoPct(f[chave][2])}
        (cor a partir de ${min[chave]} casos)</li>` : '');
    return `<p class="aval-legenda" aria-label="Faixas">${AVAL_FAIXAS_NOMES.map((n, i) => `<span class="aval-chip aval-faixa-${i}">${esc(n)}</span>`).join(' ')}</p>
        <details class="aval-como"><summary>${ic('help')} Como é contado</summary>
            <p class="chart-help">Cada um responde pelos próprios atos: o ponto vai para quem mandou a mensagem; a falta, para quem
                era o responsável na hora (de folga, fica com o time). A venda é de quem fechou; quem atendeu antes ganha assistência.
                Todos são comparados com as mesmas faixas fixas, em ordem alfabética.</p>
            <ul>${linha('Resposta no prazo', 'resposta')}${linha('Retomada', 'retomada')}${linha('Atendimento', 'atendimento')}</ul>
            <ul>${Object.entries((b.regras || {}).textos || {}).map(([k, t]) => `<li><strong>${esc({ resposta: 'Resposta no prazo', retomada: 'Retomada',
                atendimento: 'Atendimento (checklist)', vendas: 'Vendas e assistências' }[k] || k)}</strong>: ${esc(t)}</li>`).join('')}
                <li><strong>Esquecidos</strong>: cliente de prioridade média ou alta esperando mais de 4 h úteis, para quem era responsável na hora.</li>
                <li><strong>Sem resposta (abandonados)</strong>: vez do cliente que ficou mais de 1 dia útil sem resposta com conteúdo.</li>
                <li><strong>Contestação</strong>: cada um pode contestar um evento seu até ${(b.regras || {}).contestacao_dias || 7} dias depois de a semana fechar;
                    o gerente decide e a semana corrigida fica marcada.</li></ul>
            <p class="chart-help">Semana fechada fica congelada: só uma contestação aceita a corrige. Ninguém é posto em lista de melhor e
                pior: a ordem é alfabética e as cores são das faixas fixas, iguais para todos.</p>
        </details>`;
}

// Itens da semana de uma pessoa (o mesmo para o gerente e para o próprio vendedor)
function avalItens(b, s, { time = null, estrelas = null } = {}) {
    const f = (b.regras || {}).faixas || {};
    const min = avalMinimos();
    const at = s.atendimento || {};
    const doTime = k => (time && time[k] != null ? ` · time ${jogoPct(time[k])}` : '');
    const estrela = k => (estrelas && estrelas[k] ? ` ${jogoEstrelas(estrelas[k].estrelas || 0, estrelas[k].amostra === 'pouca')}` : '');
    const passos = Object.keys(AVAL_PASSOS).filter(i => ((at.itens || {})[i] || [0, 0])[1] > 0);
    const item = (nome, valor, det) => `<li class="aval-item"><span class="aval-item-nome">${nome}</span>
        <span class="aval-item-valor">${valor}</span>${det ? `<span class="aval-item-det">${det}</span>` : ''}</li>`;
    const par = p => (p && p[1] ? `${jogoNum(p[0])} de ${jogoNum(p[1])}` : 'sem casos');
    return `<ul class="aval-itens">
        ${item('Resposta no prazo', avalChip(s.resposta, f.resposta, min.resposta) + estrela('resposta'), `${par(s.resposta)} leads${doTime('resposta')}`)}
        ${item('1ª resposta', avalT1(s), s.t1_p50 == null ? '' : s.todas ? 'média das medianas das semanas, pesada pelos leads (minutos úteis)'
            : `mediana em minutos úteis${s.t1_p90 != null ? ` · 10% mais lentos: ${jogoNum(s.t1_p90)} min` : ''}`)}
        ${item('Retomada', avalChip(s.retomada, f.retomada, min.retomada) + estrela('retomada'), `${par(s.retomada)} clientes${doTime('retomada')}`)}
        ${item('Atendimento', avalChip([at.feitos, at.aplicaveis], f.atendimento, min.atendimento), `${esc(avalTextoPassos(at))}${doTime('atendimento')}`)}
        ${passos.length ? `<li class="aval-item aval-item-passos"><details><summary>Passos do checklist</summary><ul class="aval-passos">${passos.map(i => {
            const [sim, aplic] = at.itens[i];
            return `<li><span>${esc(AVAL_PASSOS[i])}</span><span>${sim} de ${aplic}</span></li>`;
        }).join('')}</ul></details></li>` : ''}
        ${item('Vendas', esc(avalTextoVendas(s.vendas)), 'quem fechou ganha a venda; quem atendeu antes, a assistência')}
        ${item('Esquecidos', String(s.esquecidos || 0), 'passaram de 4 h úteis esperando')}
        ${item('Sem resposta', String(s.abandonados || 0), 'mais de 1 dia útil sem resposta com conteúdo')}
    </ul>`;
}

function avalInformativos(s, gerente) {
    const linhas = [
        ['Ritmo na conversa', s.ritmo && s.ritmo[1] ? `${jogoPct(avalTaxa(s.ritmo))} (${jogoNum(s.ritmo[0])} de ${jogoNum(s.ritmo[1])} vezes do cliente em 15 min)` : null],
        ['1ª resposta até 5 / 15 / 60 min', s.ate5 != null || s.ate15 != null ? `${jogoPct(s.ate5)} / ${jogoPct(s.ate15)} / ${jogoPct(s.ate60)}` : null],
        ['Começou com mensagem pronta vazia', s.comecou_vazia != null ? jogoPct(s.comecou_vazia) : null],
        ['Pegou lead já atrasado', s.pegou_atrasado != null ? String(s.pegou_atrasado) : null],
        ['Retomada só por registro', s.so_registro != null ? String(s.so_registro) : null],
        ['Objeções contornadas', s.objecoes && s.objecoes[1] ? `${s.objecoes[0]} de ${s.objecoes[1]}` : null],
        ['Dias trabalhados', s.dias_trabalhados != null ? `${s.dias_trabalhados}${s.dias_limpos != null ? ` · ${s.dias_limpos} limpos` : ''}${s.dias_coringa ? ` · ${s.dias_coringa} com coringa` : ''}` : null],
        ['Dias de escala sem mensagem', s.dias_sem_mensagem != null ? String(s.dias_sem_mensagem) : null],
    ];
    if (gerente) {
        linhas.push(['Cordialidade (IA, só informação)', s.cordialidade != null ? `${jogoNum(s.cordialidade)} de 10` : 'sem conversas avaliadas']);
        linhas.push(['Clareza (IA, só informação)', s.clareza != null ? `${jogoNum(s.clareza)} de 10` : 'sem conversas avaliadas']);
    }
    const visiveis = linhas.filter(([, v]) => v != null);
    return `<dl class="aval-info">${visiveis.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join('') || '<div><dt>Sem informativos nesta semana</dt><dd>—</dd></div>'}</dl>
        ${gerente ? `<details class="aval-regua"><summary>Régua da cordialidade e da clareza</summary>
            ${Object.entries(AVAL_REGUA).map(([nome, r]) => `<p><strong>${nome === 'cordialidade' ? 'Cordialidade' : 'Clareza'}</strong></p>
                <ul>${r.map(([n, t]) => `<li><strong>${n}</strong>: ${esc(t)}</li>`).join('')}</ul>`).join('')}
            <p class="chart-help">Notas da IA da conversa inteira: não entram na avaliação nem no jogo.</p></details>` : ''}`;
}

// Situação da contestação de um evento: a do servidor agora (decidida depois de o painel ser gerado), a do data.js
// ou a enviada nesta sessão
function avalStatusDe(e) {
    const servidor = avalEstado.contestacoes || {};
    if (e.contestacao) return (servidor[e.contestacao.id] || e.contestacao).status;
    const pedido = Object.values(servidor).find(c => c.evento === e.id && c.vendedor === e.vendedor);
    if (pedido) return pedido.status;
    return avalEstado.enviadas.has(e.id) ? avalEstado.enviadas.get(e.id) : null;
}

function avalFormContestar(id) {
    return `<form class="aval-form-contestar" data-aval-form="${esc(id)}" novalidate>
        <label for="avalMotivo">O que aconteceu? <small>(até 300 caracteres)</small></label>
        <textarea id="avalMotivo" maxlength="300" rows="3"></textarea>
        <p class="aval-aviso-lgpd">${ic('shield')} Não escreva nome, telefone ou CPF do cliente: conte só o que aconteceu
            (ex.: "estava de folga", "respondi por ligação").</p>
        <p class="form-erro" role="alert" hidden></p>
        <div class="aval-form-acoes">
            <button type="submit" class="btn-tool btn-tool-destaque" data-aval-enviar>${ic('send')} Enviar ao gerente</button>
            <button type="button" class="btn-tool" data-aval-cancelar>Cancelar</button>
        </div>
    </form>`;
}

// "Por que contou": os eventos da pessoa na semana, do mais novo para o mais velho, com o motivo gerado pelo sistema
const AVAL_OUTROS_VISIVEIS = 10;   // eventos sem falta mostrados antes do "Mostrar mais" (as faltas aparecem todas)

function avalEventos(entrada, semana, b, { contestar = false, gerente = false, nome = '' } = {}) {
    // Todo o período: os eventos que o painel guarda (as 2 últimas semanas)
    const eventos = (entrada.eventos || []).filter(e => semana === AVAL_TODAS || e.semana === semana)
        .sort((x, y) => String(y.quando).localeCompare(String(x.quando)));
    const recentes = new Set([AVAL_TODAS, ...(b.semanas || []).slice(0, 2)]);
    if (!eventos.length) {
        return `<div class="aval-eventos"><p class="chart-help">${recentes.has(semana)
            ? 'Nenhum evento nesta semana.'
            : 'Os eventos de cada ponto ficam no painel por 2 semanas; os números desta semana estão congelados acima.'}</p></div>`;
    }
    const dias = (b.regras || {}).contestacao_dias || 7;
    const agora = new Date();
    const pode = contestar && (typeof modoServidor === 'undefined' || modoServidor);
    // Quem atende muito tem centenas de eventos: as faltas (o que se contesta) aparecem todas; o resto, os mais novos
    const chave = `${nome}|${semana}`;
    const falta = e => e.resultado === 'fora' || !!e.contestavel;
    const outros = eventos.filter(e => !falta(e));
    const visiveis = avalEstado.todos === chave ? eventos
        : eventos.filter(e => falta(e) || outros.indexOf(e) < AVAL_OUTROS_VISIVEIS);
    const escondidos = eventos.length - visiveis.length;
    const nFaltas = eventos.length - outros.length;
    const resumo = `<p class="chart-help aval-ev-resumo">${eventos.length} ${eventos.length === 1 ? 'evento' : 'eventos'} na semana:
        ${nFaltas} com falta, ${outros.length} que contaram ou ficaram com o time.</p>`;
    return `${resumo}<ul class="aval-eventos">${visiveis.map(e => {
        const status = avalStatusDe(e);
        const icone = e.resultado === 'ok' ? 'check-circle' : e.resultado === 'time' ? 'users' : 'alert-circle';
        const itens = e.tipo === 'roteiro' ? Object.entries(e.itens || {}).map(([i, v]) => `<span class="aval-passo aval-passo-${v === 'sim' ? 'sim' : 'nao'}">${v === 'sim' ? ic('check-circle') : ''}${esc(AVAL_PASSOS[i] || i)}${v === 'sim' ? '' : '<span class="sr-only"> (faltou)</span>'}</span>`).join('') : '';
        return `<li class="aval-evento aval-ev-${esc(e.resultado || 'ok')}">
            <div class="aval-ev-topo">${ic(icone)}<strong>${esc(AVAL_TIPOS[e.tipo] || e.tipo)}</strong>
                <span class="aval-ev-quando">${esc(avalQuando(e.quando))}</span>
                <span class="aval-ev-res">${esc(avalResultado(e))}</span></div>
            <p class="aval-ev-motivo">${esc(e.motivo || '')}</p>
            ${itens ? `<p class="aval-passos-ev">${itens}</p>` : ''}
            ${gerente && e.conferir ? '<p class="aval-ev-conferir">RevendaMais e painel trazem vendedores diferentes: conferir.</p>' : ''}
            <div class="aval-ev-acoes">
                ${avalConversaExiste(e.chat_id) ? `<button type="button" class="btn-link" data-ficha="${esc(e.chat_id)}">Ver conversa</button>` : ''}
                ${status ? `<span class="aval-ev-status">${ic('hourglass')} Contestação ${esc(AVAL_STATUS[status] || status)}</span>` : ''}
                ${pode && !status && avalPodeContestar(e, agora, dias)
                    ? `<button type="button" class="btn-tool" data-aval-contestar="${esc(e.id)}">${ic('pen')} Contestar</button>` : ''}
            </div>
            ${avalEstado.contestando === e.id ? avalFormContestar(e.id) : ''}
        </li>`;
    }).join('')}</ul>
    ${escondidos ? `<button type="button" class="btn-tool aval-mais-eventos" data-aval-todos="${esc(chave)}">Mostrar mais ${escondidos}</button>` : ''}`;
}

function avalVendas(entrada, gerente) {
    const evs = (entrada.eventos || []).filter(e => e.tipo === 'venda' || e.tipo === 'assistencia')
        .sort((x, y) => String(y.quando).localeCompare(String(x.quando)));
    const tot = (entrada.semanas || []).reduce((a, s) => ({ fechadas: a.fechadas + ((s.vendas || {}).fechadas || 0),
        assistencias: a.assistencias + ((s.vendas || {}).assistencias || 0) }), { fechadas: 0, assistencias: 0 });
    return `<p class="chart-help">Nas 12 semanas: ${esc(avalTextoVendas(tot))}.</p>
        ${evs.length ? `<ul class="aval-vendas">${evs.map(e => `<li><strong>${e.tipo === 'venda' ? 'Venda' : 'Assistência'}</strong>
            <span class="aval-ev-quando">${esc(avalQuando(e.quando))}</span> ${esc(e.motivo || '')}
            ${gerente && e.conferir ? ' <span class="tag-mini">conferir</span>' : ''}
            ${avalConversaExiste(e.chat_id) ? ` <button type="button" class="btn-link" data-ficha="${esc(e.chat_id)}">Ver conversa</button>` : ''}</li>`).join('')}</ul>`
            : '<p class="chart-help">Nenhuma venda ou assistência nas 2 últimas semanas.</p>'}`;
}

function avalSemanas(b, entrada) {
    const f = (b.regras || {}).faixas || {};
    const min = avalMinimos();
    return `<div class="table-wrapper"><table class="leads-table data-table aval-semanas">
        <thead><tr><th>Semana</th><th>Resposta no prazo</th><th>Retomada</th><th>Atendimento</th><th>Vendas</th><th>Esquecidos</th></tr></thead>
        <tbody>${(b.semanas || []).map(sem => {
            const s = avalLinha(entrada, sem);
            if (!s) return `<tr><td>${jogoDia(sem)}</td><td class="num">—</td><td class="num">—</td><td class="num">—</td><td class="num">—</td><td class="num">—</td></tr>`;
            const at = s.atendimento || {};
            return `<tr><td>${jogoDia(sem)} ${s.fechada ? `<span class="aval-congelada" title="Semana fechada: não muda mais">${ic('shield')} fechada</span>` : '<small>parcial</small>'}
                ${s.corrigida ? ' <span class="tag-mini">corrigida por contestação</span>' : ''}</td>
                ${avalCelula(s.resposta, f.resposta, min.resposta)}${avalCelula(s.retomada, f.retomada, min.retomada)}
                ${avalCelula([at.feitos, at.aplicaveis], f.atendimento, min.atendimento, esc(avalTextoPassos(at)))}
                <td class="num">${avalVendasCelula(s.vendas)}</td><td class="num">${s.esquecidos || 0}</td></tr>`;
        }).join('')}</tbody></table></div>`;
}

// Contestações da pessoa (gerente): as pendentes com aceitar/recusar e nota; as decididas com a situação
function avalFila(b, nome) {
    const todas = Object.entries(avalEstado.contestacoes || {}).filter(([, c]) => c.vendedor === nome)
        .sort(([, x], [, y]) => (x.status === 'pendente' ? 0 : 1) - (y.status === 'pendente' ? 0 : 1) || String(y.criado_em).localeCompare(String(x.criado_em)));
    if (!todas.length) return avalEstado.contestacoes == null ? '' : '<div class="aval-fila"><p class="chart-help">Nenhuma contestação desta pessoa.</p></div>';
    const eventos = new Map(((b.vendedores[nome] || {}).eventos || []).map(e => [e.id, e]));
    return `<div class="aval-fila"><ul>${todas.map(([id, c]) => {
        const e = eventos.get(c.evento);
        const oQue = e ? `${esc(AVAL_TIPOS[e.tipo] || e.tipo)} · ${esc(avalQuando(e.quando))}: ${esc(e.motivo || '')}` : 'Evento de uma semana anterior às 2 que ficam no painel';
        return `<li class="aval-contestacao" data-contestacao="${esc(id)}">
            <p class="aval-ct-evento">${oQue}</p>
            <p class="aval-ct-motivo">${ic('message')} "${esc(c.motivo)}" <small>${esc(avalQuando(c.criado_em))}</small></p>
            ${c.status === 'pendente' ? `<label class="aval-ct-nota">Nota para o vendedor <small>(opcional, até 300 caracteres)</small>
                    <textarea maxlength="300" rows="2" data-aval-nota="${esc(id)}"></textarea></label>
                <p class="aval-aviso-lgpd">${ic('shield')} Não escreva nome, telefone ou CPF do cliente.</p>
                <p class="form-erro" role="alert" hidden></p>
                <div class="aval-form-acoes">
                    <button type="button" class="btn-tool btn-tool-destaque" data-aval-decidir="aceita" data-id="${esc(id)}">${ic('check-circle')} Aceitar</button>
                    <button type="button" class="btn-tool" data-aval-decidir="recusada" data-id="${esc(id)}">Recusar</button>
                </div>`
                : `<p class="aval-ct-decisao"><span class="badge badge-neutral">${esc(AVAL_STATUS[c.status] || c.status)}</span>
                    ${c.decidido_em ? `<small>em ${esc(avalQuando(c.decidido_em))}</small>` : ''}${c.nota ? ` · ${esc(c.nota)}` : ''}</p>`}
        </li>`;
    }).join('')}</ul></div>`;
}

function avalResumoFila() {
    const pend = {};
    Object.values(avalEstado.contestacoes || {}).forEach(c => { if (c.status === 'pendente') pend[c.vendedor] = (pend[c.vendedor] || 0) + 1; });
    const nomes = Object.keys(pend).sort((x, y) => x.localeCompare(y, 'pt-BR'));
    if (!nomes.length) return '';
    const total = nomes.reduce((s, v) => s + pend[v], 0);
    return `<p class="aval-fila-resumo">${ic('hourglass')} <strong>${total} ${total === 1 ? 'contestação' : 'contestações'} para decidir</strong>
        ${nomes.map(v => `<button type="button" class="btn-tool" data-aval-abrir="${esc(v)}">${esc(avalNomeCurto(v))} (${pend[v]})</button>`).join('')}</p>`;
}

function avalPendentesDe(v) {
    return Object.values(avalEstado.contestacoes || {}).filter(c => c.vendedor === v && c.status === 'pendente').length;
}

function avalTabelaTime(b, semana) {
    const f = (b.regras || {}).faixas || {};
    const min = avalMinimos();
    const nomes = avalNomes(b).filter(v => typeof naEquipe !== 'function' || naEquipe(v));
    if (!nomes.length) return '<p class="chart-help">A tabela de cada pessoa é do gerente. Ninguém com atendimento nas 12 semanas.</p>';
    const t = avalLinhaTime(b, semana) || {};
    const linhas = nomes.map(v => {
        const s = avalLinha(b.vendedores[v], semana) || {};
        const at = s.atendimento || {};
        const pend = avalPendentesDe(v);
        return `<tr class="clickable${avalEstado.pessoa === v ? ' aval-aberta' : ''}" data-aval-pessoa="${esc(v)}" tabindex="0"
                aria-label="Abrir a avaliação de ${esc(avalNomeCurto(v))}">
            <td><strong>${esc(avalNomeCurto(v))}</strong>${s.corrigida ? ' <span class="tag-mini">corrigida</span>' : ''}
                ${pend ? ` <span class="badge badge-warning">${pend} para decidir</span>` : ''}</td>
            ${avalCelula(s.resposta, f.resposta, min.resposta)}
            <td class="num">${avalT1(s)}</td>
            ${avalCelula(s.retomada, f.retomada, min.retomada)}
            ${avalCelula([at.feitos, at.aplicaveis], f.atendimento, min.atendimento, esc(avalTextoPassos(at)))}
            <td class="num">${avalVendasCelula(s.vendas)}</td>
            <td class="num">${s.esquecidos || 0}</td>
            <td class="num">${s.abandonados || 0}</td>
        </tr>`;
    }).join('');
    const ta = t.atendimento || {};
    // Linha do time: sem cor (as faixas são de cada pessoa); data-label para o cartão do celular
    const neutra = (par, rotulo) => (avalTaxa(par) == null ? `<td class="num" data-label="${rotulo}">—</td>`
        : `<td class="num" data-label="${rotulo}">${jogoPct(avalTaxa(par))} <small>${jogoNum(par[0])} de ${jogoNum(par[1])}</small></td>`);
    return `<div class="table-wrapper"><table class="leads-table data-table aval-tabela" id="tblAvaliacao">
        <thead><tr><th>Vendedor</th><th class="num">Resposta no prazo</th><th class="num">1ª resposta</th><th class="num">Retomada</th>
            <th class="num">Atendimento</th><th class="num">Vendas</th><th class="num">Esquecidos</th><th class="num">Abandonados</th></tr></thead>
        <tbody>${linhas}</tbody>
        <tfoot><tr><td>Time</td>${neutra(t.resposta, 'Resposta no prazo')}
            <td class="num" data-label="1ª resposta">${avalT1(t)}</td>${neutra(t.retomada, 'Retomada')}
            ${neutra([ta.feitos, ta.aplicaveis], 'Atendimento')}
            <td class="num" data-label="Vendas">${t.vendas || 0}${t.sem_dono ? ` <small>${t.sem_dono} sem dono</small>` : ''}</td>
            <td class="num" data-label="Esquecidos">${t.esquecidos || 0}</td><td class="num" data-label="Abandonados">${t.abandonados || 0}</td></tr></tfoot>
    </table></div>`;
}

function avalDetalheHtml(b, nome, semana) {
    const e = (b.vendedores || {})[nome];
    if (!e) return '';
    const s = avalLinha(e, semana) || {};
    return `<div class="aval-detalhe-topo">
            <h4>${ic('user')} ${esc(avalNomeCurto(nome))} <small>${esc(avalNomeSemana(b, semana))}${s.todas ? '' : s.fechada ? ' · fechada' : ' · parcial'}${s.corrigida ? ' · corrigida por contestação' : ''}</small></h4>
            <span class="aval-detalhe-acoes">
                <button type="button" class="btn-tool" data-aval-conversas="${esc(nome)}">${ic('list')} Ver os atendimentos</button>
                <button type="button" class="btn-tool" data-aval-fechar>${ic('x')} Fechar</button>
            </span>
        </div>
        ${avalFila(b, nome)}
        <div class="aval-detalhe-grade">
            <section class="aval-secao"><h5>${s.todas ? 'Itens do período' : 'Itens da semana'}</h5>${avalItens(b, s)}</section>
            <section class="aval-secao"><h5>Informativos</h5>${avalInformativos(s, true)}</section>
        </div>
        <section class="aval-secao"><h5>Por que contou</h5>${avalEventos(e, semana, b, { gerente: true, nome })}</section>
        <section class="aval-secao"><h5>Vendas e assistências</h5>${avalVendas(e, true)}</section>
        <section class="aval-secao"><h5>12 semanas</h5>${avalSemanas(b, e)}</section>`;
}

// Abre (ou atualiza) o detalhe da pessoa no mesmo lugar, sem refazer a vista inteira
function avalAbrirPessoa(nome, { rolar = false } = {}) {
    const b = avalBloco();
    const el = document.getElementById('avaliacaoPessoa');
    if (!b || !el || !(b.vendedores || {})[nome]) return;
    avalEstado.pessoa = nome;
    el.innerHTML = avalDetalheHtml(b, nome, avalSemana(b));
    el.hidden = false;
    document.querySelectorAll('#tblAvaliacao tr[data-aval-pessoa]').forEach(tr => tr.classList.toggle('aval-aberta', tr.dataset.avalPessoa === nome));
    if (rolar) el.scrollIntoView({ block: 'start', behavior: 'smooth' });
}

function avalFecharPessoa() {
    const el = document.getElementById('avaliacaoPessoa');
    avalEstado.pessoa = null;
    if (el) { el.hidden = true; el.innerHTML = ''; }
    document.querySelectorAll('#tblAvaliacao tr.aval-aberta').forEach(tr => tr.classList.remove('aval-aberta'));
}

function avalAtualizarGerente() {
    const b = avalBloco();
    const resumo = document.getElementById('avaliacaoFilaResumo');
    if (resumo) resumo.innerHTML = avalResumoFila();
    const tabela = document.getElementById('avaliacaoTabela');
    if (b && tabela) tabela.innerHTML = avalTabelaTime(b, avalSemana(b));
    if (avalEstado.pessoa) avalAbrirPessoa(avalEstado.pessoa);
}

// Contestações (o gerente recebe todas; o vendedor, as dele): pedidas ao servidor uma vez por abertura do painel
async function avalCarregarContestacoes(forcar = false) {
    if (avalEstado.carregando || (avalEstado.contestacoes && !forcar) || typeof modoServidor === 'undefined' || !modoServidor) return;
    avalEstado.carregando = true;
    try {
        const r = await pedirAPI('/api/avaliacao/contestacoes');
        if (r.ok) {
            const dados = await r.json();
            avalEstado.contestacoes = dados && typeof dados === 'object' && !Array.isArray(dados) ? dados : {};
            if (jogoGerente()) avalAtualizarGerente();
            else if (!avalEstado.contestando) renderAvaliacao();   // não apaga o que a pessoa está escrevendo
        }
    } catch (e) { /* sem conexão: a fila aparece na próxima abertura */ } finally {
        avalEstado.carregando = false;
    }
}

function avalVistaGerente(b, semana) {
    const sem = (b.nomes_sem_dono || []).length
        ? `<p class="aval-aviso">${ic('alert-circle')} Venda sem dono: o nome do vendedor no RevendaMais (${esc(b.nomes_sem_dono.join(', '))})
            não casa com ninguém do painel. Acerte o mapa de nomes para a venda contar para quem fechou.</p>` : '';
    // A explicação de "cada um pelos próprios atos" foi para o "Como é contado" (pedido do dono, 2026-11-09: menos texto)
    return `<p class="chart-help aval-intro">Clique na pessoa para ver o porquê.</p>
        <div id="avaliacaoFilaResumo">${avalResumoFila()}</div>
        ${sem}
        <div class="aval-topo">${avalSeletorSemana(b, semana)}${avalLegenda(b)}</div>
        <div id="avaliacaoTabela">${avalTabelaTime(b, semana)}</div>
        <div class="aval-detalhe" id="avaliacaoPessoa" role="region" aria-label="Avaliação da pessoa" hidden></div>`;
}

function avalVistaCarteira(b, eu, semana) {
    if (!eu) {
        return `<p class="chart-help aval-vazio">${ic('clipboard')} A avaliação de cada pessoa aparece para o gerente e, para cada vendedor,
            só o próprio cartão. Este login não está ligado a um vendedor.</p>`;
    }
    const e = b.vendedores[eu];
    const s = avalLinha(e, semana) || {};
    const t = avalLinhaTime(b, semana);
    const todas = semana === AVAL_TODAS;
    const jogo = jogoBloco();
    const estrelas = jogo && jogoVisivel() && jogo.modo !== 'sombra' && (jogo.semana || {}).inicio === semana
        ? (((jogo.vendedores || {})[eu] || {}).semana || {}).itens : null;
    // As do servidor (com a nota do gerente) valem sobre as do data.js, que só mudam na próxima atualização
    const doServidor = Object.entries(avalEstado.contestacoes || {}).filter(([, c]) => c.vendedor === eu).map(([id, c]) => ({ id, ...c }));
    const minhas = doServidor.length ? doServidor : [...(e.contestacoes || [])];
    avalEstado.enviadas.forEach((status, evento) => { if (!minhas.some(c => c.evento === evento)) minhas.push({ evento, status }); });
    const eventos = new Map((e.eventos || []).map(x => [x.id, x]));
    return `<div class="aval-topo">${avalSeletorSemana(b, semana)}</div>
        <div class="aval-cartao">
            <h4>${ic('user')} ${todas ? 'Seu período' : 'Sua semana'} <small>${todas ? `${(b.semanas || []).length} semanas somadas` : s.fechada ? 'fechada: não muda mais' : 'parcial: muda a cada atualização'}${s.corrigida ? ' · corrigida por contestação' : ''}</small></h4>
            ${avalItens(b, s, { time: t && t.percentual, estrelas })}
            <details class="aval-mais"><summary>Mais sobre a semana</summary>${avalInformativos(s, false)}</details>
        </div>
        <section class="aval-secao"><h5>Por que contou</h5>
            <p class="chart-help">Discorda de uma falta? Conteste até ${(b.regras || {}).contestacao_dias || 7} dias depois de a semana fechar: o gerente decide.</p>
            ${avalEventos(e, semana, b, { contestar: true, nome: eu })}</section>
        ${minhas.length ? `<section class="aval-secao"><h5>Suas contestações</h5><ul class="aval-vendas">${minhas.map(c => {
            const ev = eventos.get(c.evento);
            return `<li>${ev ? `<strong>${esc(AVAL_TIPOS[ev.tipo] || ev.tipo)}</strong> ${esc(avalQuando(ev.quando))}` : 'Evento de semana anterior'}:
                ${esc(AVAL_STATUS[c.status] || c.status)}${c.nota ? ` · nota do gerente: ${esc(c.nota)}` : ''}</li>`;
        }).join('')}</ul></section>` : ''}
        ${avalLegenda(b)}`;
}

function renderAvaliacao() {
    const el = document.getElementById('avaliacaoConteudo');
    if (!el) return;
    const b = avalBloco();
    if (!b || !b.vendedores) {
        el.innerHTML = `<p class="chart-help aval-vazio">${ic('clipboard')} A avaliação do atendimento aparece depois da próxima atualização dos dados.</p>`;
        return;
    }
    const semana = avalSemana(b);
    if (jogoGerente()) {
        el.innerHTML = avalVistaGerente(b, semana);
        if (avalEstado.pessoa && (b.vendedores || {})[avalEstado.pessoa]) avalAbrirPessoa(avalEstado.pessoa);
        else avalEstado.pessoa = null;
        avalCarregarContestacoes();
    } else {
        el.innerHTML = avalVistaCarteira(b, avalMeuVendedor(), semana);
        const area = el.querySelector('.aval-form-contestar textarea');
        if (area) area.focus();
        if (avalMeuVendedor()) avalCarregarContestacoes();
    }
}

async function avalEnviarContestacao(form) {
    const id = form.dataset.avalForm;
    const area = form.querySelector('textarea');
    const erro = form.querySelector('.form-erro');
    const botao = form.querySelector('[data-aval-enviar]');
    const motivo = (area.value || '').trim();
    const falhar = texto => { erro.hidden = false; erro.textContent = texto; botao.disabled = false; };
    if (!motivo) return falhar('Escreva o que aconteceu.');
    if (motivo.length > 300) return falhar('Use até 300 caracteres.');
    botao.disabled = true;
    try {
        const r = await postJSON('/api/avaliacao/contestar', { evento: id, motivo });
        avalEstado.enviadas.set(id, (r.contestacao && r.contestacao.status) || 'pendente');
        avalEstado.contestando = null;
        renderAvaliacao();
        if (typeof mostrarAviso === 'function') mostrarAviso('Contestação enviada. O gerente decide; a correção vale na próxima atualização.');
    } catch (e) {
        falhar(e.message || 'Não foi possível enviar. Tente de novo.');
    }
}

async function avalDecidir(botao) {
    const id = botao.dataset.id;
    const item = botao.closest('.aval-contestacao');
    const nota = item ? (item.querySelector('[data-aval-nota]') || {}).value || '' : '';
    const erro = item && item.querySelector('.form-erro');
    item && item.querySelectorAll('[data-aval-decidir]').forEach(x => { x.disabled = true; });
    try {
        const r = await postJSON('/api/avaliacao/decidir', { id, decisao: botao.dataset.avalDecidir, nota: nota.trim() });
        if (avalEstado.contestacoes && r.contestacao) avalEstado.contestacoes[id] = r.contestacao;
        avalAtualizarGerente();
        if (typeof mostrarAviso === 'function') mostrarAviso(r.aviso ? `Decisão gravada: ${r.aviso}.` : 'Decisão gravada.');
    } catch (e) {
        if (erro) { erro.hidden = false; erro.textContent = e.message || 'Não foi possível gravar a decisão.'; }
        item && item.querySelectorAll('[data-aval-decidir]').forEach(x => { x.disabled = false; });
    }
}

// "Ver os atendimentos": o vendedor vira o filtro do topo (troca o que estava, mantém período e canal) e a lista abre
function avalVerAtendimentos(v) {
    if (typeof G === 'undefined' || typeof drillTo !== 'function') return;
    G.vendedor = v;
    if (typeof onGlobalChange === 'function') onGlobalChange();
    drillTo(`atendimentos de ${avalNomeCurto(v)}`, c => c.vendedor_principal === v);
}

function avalAbrirVista() {
    if (typeof showTab === 'function') showTab('sellers');
    if (typeof mostrarVisao === 'function') mostrarVisao('sellers', 'time');
    if (typeof mostrarVistaTime === 'function') mostrarVistaTime('avaliacao', { rolar: true });
}

document.addEventListener('click', e => {
    const alvo = e.target.closest('[data-jogo]');
    if (alvo) {
        if (alvo.dataset.jogo === 'ver-clientes') return jogoVerClientes();
        if (alvo.dataset.jogo === 'avaliacao') return avalAbrirVista();
        if (alvo.dataset.jogo === 'abrir') {
            showTab('sellers');
            if (typeof mostrarVisao === 'function') mostrarVisao('sellers', 'desafio');
        }
        return;
    }
    if (!e.target.closest('#avaliacaoConteudo')) return;
    const decidir = e.target.closest('[data-aval-decidir]');
    if (decidir) return avalDecidir(decidir);
    const abrir = e.target.closest('[data-aval-abrir]');
    if (abrir) return avalAbrirPessoa(abrir.dataset.avalAbrir, { rolar: true });
    if (e.target.closest('[data-aval-fechar]')) return avalFecharPessoa();
    const todos = e.target.closest('[data-aval-todos]');
    if (todos) {
        avalEstado.todos = todos.dataset.avalTodos;
        return avalEstado.pessoa && jogoGerente() ? avalAbrirPessoa(avalEstado.pessoa) : renderAvaliacao();
    }
    const conversas = e.target.closest('[data-aval-conversas]');
    if (conversas) return avalVerAtendimentos(conversas.dataset.avalConversas);
    const contestar = e.target.closest('[data-aval-contestar]');
    if (contestar) { avalEstado.contestando = contestar.dataset.avalContestar; return renderAvaliacao(); }
    if (e.target.closest('[data-aval-cancelar]')) { avalEstado.contestando = null; return renderAvaliacao(); }
    const linha = e.target.closest('tr[data-aval-pessoa]');
    if (linha && !e.target.closest('a, button, input, select, textarea')) {
        if (avalEstado.pessoa === linha.dataset.avalPessoa) return avalFecharPessoa();
        avalAbrirPessoa(linha.dataset.avalPessoa, { rolar: true });
    }
});
document.addEventListener('submit', e => {
    const form = e.target.closest && e.target.closest('.aval-form-contestar');
    if (!form) return;
    e.preventDefault();
    avalEnviarContestacao(form);
});
// Depois de todos os DOMContentLoaded (o interface.js cria os botões das vistas): sem o bloco, a vista some
document.addEventListener('DOMContentLoaded', () => setTimeout(jogoAtualizarVisibilidade, 0));
document.addEventListener('change', e => {
    if (e.target.id === 'avaliacaoSemana') {
        avalEstado.semana = e.target.value;
        avalEstado.contestando = null;
        return renderAvaliacao();
    }
    if (e.target.id !== 'jogoOcultar') return;
    try { localStorage.setItem(JOGO_OCULTO_KEY, e.target.checked ? '1' : '0'); } catch (err) {}
    renderMinhaSemana();
});
