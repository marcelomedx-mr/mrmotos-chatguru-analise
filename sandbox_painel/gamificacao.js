/* Jogo do atendimento: vista "Desafio" (Atendimento) e mini-cartão "Sua semana" (Visão Geral, Hoje).
 * Os números vêm prontos do bloco DASHBOARD_DATA.gamificacao (gamificacao.py, rodado pelo 03): a tela não recalcula
 * regra nenhuma, só compara o relógio com em_risco.ate dos clientes em risco. Sem o bloco, a vista some.
 * Nomes globais com o prefixo "jogo" (os scripts do painel dividem o escopo global). Nada de IA aqui. */

const JOGO_OCULTO_KEY = 'mrmotos.jogoOculto';
const JOGO_VISTOS_KEY = 'mrmotos.jogoVistos';
const JOGO_ITENS = {
    resposta: { nome: 'Resposta no prazo', um: 'resposta no prazo', varios: 'respostas no prazo' },
    retomada: { nome: 'Retomada em dia', um: 'retomada em dia', varios: 'retomadas em dia' },
};
const JOGO_ESTADO_HOJE = { limpo: 'hoje sem cliente esquecido até agora', em_risco: 'cliente esperando hoje',
    folga: 'folga hoje', esquecido: 'hoje teve cliente esquecido' };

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

// ── estado da tela ─────────────────────────────────────────────────────────────────────────────────────────────

function jogoBloco() { return (typeof D !== 'undefined' && D && D.gamificacao) || null; }
function jogoGerente() { return typeof gerenteNoPainel === 'function' ? gerenteNoPainel() : true; }
function jogoMeuVendedor() {
    const b = jogoBloco();
    return b && typeof vendedorAtual !== 'undefined' && vendedorAtual && (b.vendedores || {})[vendedorAtual] ? vendedorAtual : '';
}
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

// ── pedaços ────────────────────────────────────────────────────────────────────────────────────────────────────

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

function jogoLinhaItem(nome, item) {
    const it = JOGO_ITENS[nome] || { nome };
    const cinza = item.amostra === 'pouca';
    const semana = item.semana || [];
    const rotulo = cinza ? 'pouca amostra' : item.amostra === '4sem' ? '4 sem.' : 'semana';
    const faltam = jogoTextoFaltam(nome, item);
    return `<li class="jogo-item${cinza ? ' cinza' : ''}">
        <div class="jogo-item-topo"><strong>${esc(it.nome)}</strong>${jogoEstrelas(item.estrelas, cinza)}</div>
        <div class="jogo-item-numeros">
            <span class="jogo-taxa">${cinza ? '—' : jogoPct(item.taxa)}</span>
            <span class="jogo-rotulo">${esc(rotulo)}${item.amostra === '4sem' ? ` · ${jogoNum(item.feitos)} de ${jogoNum(item.total)}` : ''}</span>
            <span class="jogo-rotulo">esta semana: ${semana[1] ? `${jogoNum(semana[0])} de ${jogoNum(semana[1])} (${jogoPct(item.taxa_semana)})` : 'sem casos'}</span>
            ${item.evolucao ? '<span class="jogo-evolucao">↑ evolução: +5 pontos sobre as suas 4 semanas</span>' : ''}
        </div>
        ${faltam ? `<p class="jogo-faltam">${esc(faltam)}</p>` : ''}
    </li>`;
}

function jogoCartaoSemana(nome, entrada, regras, titulo) {
    const s = entrada.semana || {};
    const itens = (regras.itens || Object.keys(s.itens || {})).filter(n => (s.itens || {})[n]);
    return `<div class="jogo-semana">
        ${titulo ? `<h4 class="jogo-nome">${esc(titulo)}</h4>` : ''}
        <ul class="jogo-itens">${itens.map(n => jogoLinhaItem(n, s.itens[n])).join('')}</ul>
        <p class="jogo-nota">${ic('star')} <strong>${s.estrelas || 0} de ${s.possiveis || 0}</strong> estrelas na semana
            ${s.possiveis ? '' : '<span class="jogo-rotulo">(ainda sem amostra)</span>'}</p>
    </div>`;
}

function jogoCartaoSequencia(entrada, b, nome) {
    const seq = entrada.sequencia || { dias: 0, recorde: 0 };
    const risco = jogoRiscoAgora(nome);
    const fecha = jogoFechamento(new Date(), b.regras.feriados || []);
    const conquistas = new Set((entrada.conquistas || []).map(c => c.id));
    return `<div class="jogo-sequencia">
        <p class="jogo-seq-numero">${ic('flame')} <strong>${seq.dias}</strong> ${seq.dias === 1 ? 'dia limpo' : 'dias limpos'} seguidos</p>
        <p class="jogo-rotulo">Recorde: ${seq.recorde} · ${esc(JOGO_ESTADO_HOJE[seq.hoje] || '')}</p>
        ${risco.length && fecha ? `<p class="jogo-risco">${ic('alert')} ${esc(jogoTextoRisco(risco.length, fecha, seq.dias, b.base_ate && b.base_ate.whatsapp))}</p>
            <button type="button" class="btn-tool btn-tool-destaque" data-jogo="ver-clientes">${ic('play')} Ver clientes</button>` : ''}
        <ul class="jogo-conquistas">${(b.regras.conquistas || []).map(c => `<li class="${conquistas.has(c.id) ? 'ganha' : ''}">
            <span class="jogo-medalha">${ic(conquistas.has(c.id) ? 'trophy' : 'target')}</span>
            <span><strong>${esc(c.nome)}</strong><small>${esc(c.regra)}</small></span></li>`).join('')}</ul>
    </div>`;
}

function jogoCelula(par, faixas, tipo = 'taxa') {
    if (!par || par[1] == null || !par[1]) return '<td class="jogo-cel-vazia">—</td>';
    const taxa = tipo === 'media' ? par[0] : par[0] / par[1];
    const nivel = faixas ? faixas.filter(f => taxa >= f - 1e-9).length : -1;
    const classe = nivel < 0 ? '' : ` class="jogo-faixa-${nivel}"`;
    return `<td${classe}>${jogoPct(taxa)} <small>${tipo === 'media' ? `${par[1]} conv.` : `${jogoNum(par[0])}/${jogoNum(par[1])}`}</small></td>`;
}

function jogoTabelaAnalise(b) {
    const faixas = (b.regras && b.regras.faixas) || {};
    const nomes = Object.keys(b.analise || {}).sort((x, y) => x.localeCompare(y, 'pt-BR'));
    const linhas = nomes.flatMap(v => (b.analise[v].semanas || []).slice(0, 4).map((s, i) => `<tr>
        <td>${i === 0 ? `<strong>${esc(typeof shortName === 'function' ? shortName(v) : v)}</strong>${b.analise[v].joga ? '' : ' <small>(sem login)</small>'}` : ''}</td>
        <td>${jogoDia(s.inicio)}${s.fechada ? '' : ' <small>parcial</small>'}</td>
        ${jogoCelula(s.resposta, faixas.resposta)}${jogoCelula(s.retomada, faixas.retomada)}${jogoCelula(s.ritmo, null)}
        ${jogoCelula(s.roteiro && s.roteiro[0] != null ? s.roteiro : null, null, 'media')}
        <td>${s.t1_p50 == null ? '—' : `${jogoNum(s.t1_p50)} / ${jogoNum(s.t1_p90)} min`}</td>
        <td>${jogoPct(s.comecou_vazia)}</td><td>${s.esperas_1dia}</td><td>${s.so_registro}</td><td>${s.pegou_atrasado}</td>
        <td>${jogoPct(s.proximo_passo)}</td><td>${s.objecoes && s.objecoes[1] ? `${s.objecoes[0]} de ${s.objecoes[1]}` : '—'}</td>
        <td>${s.notas ? s.notas.join(' · ') : '—'}</td><td>${s.vendas}</td>
        <td>${s.dias_limpos}/${s.dias_trabalhados}</td><td>${s.dias_sem_mensagem}</td></tr>`));
    return `<div class="table-wrapper"><table class="leads-table data-table jogo-tabela">
        <thead><tr><th>Vendedor</th><th>Semana</th><th>Resposta no prazo</th><th>Retomada em dia</th><th>Ritmo na conversa</th>
        <th>Roteiro essencial</th><th>1ª resposta (mediana / p90)</th><th>Começou com vazia</th><th>Esperas &gt; 1 dia</th>
        <th>Só registro</th><th>Pegou atrasado</th><th>Próximo passo</th><th>Objeções contornadas</th><th>Notas da IA</th>
        <th>Vendas</th><th>Dias limpos</th><th>Dias sem mensagem</th></tr></thead>
        <tbody>${linhas.join('') || '<tr><td colspan="17">Sem vendedores no período.</td></tr>'}</tbody></table></div>`;
}

function jogoRevisao(b) {
    const nomes = Object.keys(b.analise || {}).sort((x, y) => x.localeCompare(y, 'pt-BR'));
    const existe = new Set(D.conversas.map(c => c.id));
    return nomes.map(v => {
        const ids = (b.analise[v].revisao || []).filter(id => existe.has(id));
        return `<div class="jogo-revisao-linha"><strong>${esc(typeof shortName === 'function' ? shortName(v) : v)}</strong>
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
    let individual;
    if (gerente) {
        const nomes = Object.keys(b.vendedores || {}).sort((x, y) => x.localeCompare(y, 'pt-BR'));
        individual = `<div class="chart-card bento-span-12 jogo-card">
            <div class="bento-card-head"><h3 class="chart-title">${ic('users')} Semana de cada vendedor</h3>
                <span class="badge badge-neutral">ordem alfabética</span></div>
            <div class="jogo-grade-vendedores">${nomes.map(v => `<div class="jogo-mini-card">
                ${jogoCartaoSemana(v, b.vendedores[v], b.regras, typeof shortName === 'function' ? shortName(v) : v)}
                <p class="jogo-rotulo">${ic('flame')} ${(b.vendedores[v].sequencia || {}).dias || 0} dias limpos
                    · ${(b.risco_por_vendedor || {})[v] || 0} em risco hoje</p></div>`).join('') || '<p class="chart-help">Ninguém jogando ainda.</p>'}</div>
        </div>`;
    } else if (minha) {
        individual = `<div class="chart-card bento-span-8 jogo-card">
                <div class="bento-card-head"><h3 class="chart-title">${ic('star')} Sua semana</h3>
                    <span class="badge badge-neutral">comparada com faixas fixas e com você</span></div>
                ${jogoCartaoSemana(eu, minha, b.regras, '')}
            </div>
            <div class="chart-card bento-span-4 jogo-card">
                <div class="bento-card-head"><h3 class="chart-title">${ic('flame')} Sequência</h3></div>
                ${jogoCartaoSequencia(minha, b, eu)}
            </div>`;
    } else {
        individual = '';
    }
    el.innerHTML = `
        <p class="jogo-faixa bento-span-12">${esc(faixa)}</p>
        <div class="chart-card bento-span-12 jogo-card">
            <div class="bento-card-head"><h3 class="chart-title">${ic('target')} Meta do time</h3>
                <span class="badge badge-neutral">${meta.dias_restantes != null ? `${meta.dias_restantes} ${meta.dias_restantes === 1 ? 'dia' : 'dias'} de loja até sábado` : ''}</span></div>
            <p class="jogo-meta-texto">No prazo <strong>${jogoPct(t.no_prazo && t.no_prazo.taxa)}</strong> de ${jogoPct(meta.alvo)}
                ${meta.batida ? `<span class="badge badge-success">${ic('check-circle')} meta batida</span>` : ''}</p>
            ${t.no_prazo && t.no_prazo.taxa != null ? jogoBarra(t.no_prazo.taxa, meta.alvo, 'No prazo do time') : ''}
            ${t.vendas ? `<p class="jogo-meta-texto">Vendas da semana: <strong>${t.vendas.feitas != null ? `${t.vendas.feitas} de ${t.vendas.meta}` : jogoPct(t.vendas.taxa)}</strong></p>
                ${jogoBarra(t.vendas.feitas != null ? t.vendas.feitas / t.vendas.meta : t.vendas.taxa, 1, 'Vendas da semana')}` : ''}
            <p class="chart-help">Lead novo respondido com conteúdo em 15 min úteis (loja aberta) ou até as 9h (loja fechada).
                ${meta.premio ? `Prêmio: <strong>${esc(meta.premio)}</strong>, para quem trabalhou 3 dias ou mais.` : ''}</p>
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
            <div class="bento-card-head"><h3 class="chart-title">${ic('table')} Análise dos vendedores (4 semanas)</h3>
                <span class="badge badge-neutral">cores pelas faixas, não pela média do time</span></div>
            <p class="chart-help">Resposta e retomada valem estrela; ritmo, roteiro e o resto são informativos. "Só registro": retomada sem
                mensagem (pode ter sido ligação). "Dias sem mensagem": dia de escala sem nenhuma mensagem; se foi folga, registre em folgas.</p>
            ${jogoTabelaAnalise(b)}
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
            · ${ic('flame')} ${seq.dias || 0} ${seq.dias === 1 ? 'dia limpo' : 'dias limpos'}
            ${b.time && b.time.no_prazo && b.time.no_prazo.taxa != null ? `· time ${jogoPct(b.time.no_prazo.taxa)} de ${jogoPct(b.time.meta.alvo)}` : ''}</span>
            <span class="jogo-rotulo">Sua semana no jogo do atendimento</span></button>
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

document.addEventListener('click', e => {
    const alvo = e.target.closest('[data-jogo]');
    if (!alvo) return;
    if (alvo.dataset.jogo === 'ver-clientes') return jogoVerClientes();
    if (alvo.dataset.jogo === 'abrir') {
        showTab('sellers');
        if (typeof mostrarVisao === 'function') mostrarVisao('sellers', 'desafio');
    }
});
// Depois de todos os DOMContentLoaded (o interface.js cria os botões das vistas): sem o bloco, a vista some
document.addEventListener('DOMContentLoaded', () => setTimeout(jogoAtualizarVisibilidade, 0));
document.addEventListener('change', e => {
    if (e.target.id !== 'jogoOcultar') return;
    try { localStorage.setItem(JOGO_OCULTO_KEY, e.target.checked ? '1' : '0'); } catch (err) {}
    renderMinhaSemana();
});
