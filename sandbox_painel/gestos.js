// Gestos de toque do celular (spec 019, frente D; resumo em AGENTS.md, "Interface e animação").
// Regra-mãe: todo gesto é atalho de um botão que já está na tela. Ao terminar, o motor só clica nesse botão
// (× da folha, setas do Atender e da ficha); com o botão desabilitado, o gesto vira só elasticidade. Teclado e toque
// no botão continuam trocando na hora. Só com dedo (pointerType "touch") numa tela de toque de até 768 px.
// Duas fases: rastreio 1:1 (transform direto no elemento, sem curva) e soltura com a curva do Vaul (--ease-drawer).
// Nada de keyframe no que o gesto toca: a folha entra por transição (style.css, @starting-style).
// Não fazemos: puxar para atualizar, trocar de aba deslizando, gesto que encerra lead, deslize na borda da tela.
(function (raiz) {
    'use strict';
    const CURVA = 'cubic-bezier(0.32, 0.72, 0, 1)';          // --ease-drawer
    const CURVA_SAIDA = 'cubic-bezier(0.23, 1, 0.32, 1)';    // --ease-out
    const DECIDE_PX = 10;          // o dedo anda 10 px antes de o motor decidir a direção
    const RAZAO_LATERAL = 1.2;     // lateral só com |dx| > 1,2·|dy| (diagonal fica com a rolagem)
    const VEL_CONFIRMA = 0.11;     // px/ms de média: peteleco curto também confirma
    const VEL_DESISTE = 0.1;       // px/ms no sentido contrário, no fim: desiste
    const JANELA_VEL = 100;        // ms finais usados para a velocidade da soltura
    const BORDA_PX = 24;           // perto da borda o gesto é do sistema (voltar)
    const DUR_MIN = 150, DUR_MAX = 500, DUR_REDUZIDO = 150;
    const CLIQUE_ENGOLIDO = 400;   // o clique que o navegador manda ao soltar o dedo não vale
    // Campos de texto e áreas que rolam de lado não começam arrasto. Botão e link começam (o clique da soltura é engolido):
// no Atender os botões cobrem metade do cartão, e o gesto que não pega em metade da tela parece quebrado
const NAO_ARRASTA = 'input, select, textarea, [contenteditable="true"], [data-sem-arrasto]';

    const consulta = q => (typeof raiz.matchMedia === 'function' ? raiz.matchMedia(q) : { matches: false });
    // O que vem do navegador fica aqui: o teste em Node (tests/gestos_regras.js) troca por um relógio próprio
    const ambiente = {
        agora: () => raiz.performance.now(),
        agendar: (fn, ms) => raiz.setTimeout(fn, ms),
        reduzido: () => consulta('(prefers-reduced-motion: reduce)').matches,
        toque: () => consulta('(pointer: coarse) and (max-width: 768px)').matches,
        vibrar: () => { try { if (raiz.navigator && raiz.navigator.vibrate) raiz.navigator.vibrate(10); } catch (e) { /* sem vibração */ } },
        larguraJanela: () => raiz.innerWidth,
        posicaoAtual: (el, eixo) => {
            const t = raiz.getComputedStyle(el).transform;
            if (!t || t === 'none') return 0;
            const m = new raiz.DOMMatrixReadOnly(t);
            return eixo === 'x' ? m.m41 : m.m42;
        },
    };

    // Hora do evento (a do dedo, dada pelo navegador); sem ela, o relógio do ambiente. O relógio falso dos testes de
    // navegador congela o performance.now() da página, mas não o timeStamp dos eventos
    const tempo = e => (e && typeof e.timeStamp === 'number' && e.timeStamp > 0 ? e.timeStamp : ambiente.agora());

    // Borda elástica: passou do limite, anda uma fração do dedo (e nunca mais que o próprio tamanho)
    function elastico(passou, dim, c = 0.55) {
        return (passou * dim * c) / (dim + c * Math.abs(passou));
    }

    // null = ainda não decidiu; true = o gesto é deste eixo; false = é do outro (rolagem): o motor larga
    function decidirEixo(dx, dy, eixo) {
        if (Math.hypot(dx, dy) < DECIDE_PX) return null;
        return eixo === 'x' ? Math.abs(dx) > Math.abs(dy) * RAZAO_LATERAL : Math.abs(dy) > Math.abs(dx);
    }

    function duracaoSoltura(distancia, velocidade) {
        return Math.round(Math.min(DUR_MAX, Math.max(DUR_MIN, Math.abs(distancia) / Math.max(Math.abs(velocidade), 0.5))));
    }

    // Rascunho na folha: um campo de texto que a pessoa preencheu (o que já veio preenchido não conta)
    function temRascunho(raizCampos) {
        if (!raizCampos || !raizCampos.querySelectorAll) return false;
        return [...raizCampos.querySelectorAll('textarea, input[type="text"], input[type="search"], input:not([type])')]
            .some(c => String(c.value || '').trim() !== '' && c.value !== c.defaultValue);
    }

    // Card da fila que revela ações: só com a chave ligada e o aviso com Desfazer (toast) no painel. Sem o Desfazer,
    // um toque errado gravaria "Chamei, sem resposta" sem volta (spec 019: depois da frente C)
    function cardDaFilaLigado({ chave, toast } = {}) {
        return chave === true && typeof toast === 'function';
    }

    // Motor genérico. o = { el, zona, eixo: 'x'|'y', limites() -> [min, max], limite() -> px para confirmar,
    //   fora(s) -> px de destino, aoConfirmar(s), aoMover?(p, ms), depois?(s), bordas?, ativo?() }
    function arrastavel(o) {
        let g = null, ultimoArraste = -1e9, soltura = 0;
        const T = p => (o.eixo === 'x' ? `translateX(${p}px)` : `translateY(${p}px)`);
        const dimensao = () => (o.eixo === 'x' ? o.el.offsetWidth : o.el.offsetHeight);

        // Só o clique que o navegador gera ao soltar o dedo; o clique do próprio motor no botão (aoConfirmar: .click(),
        // isTrusted false) passa, senão o × dentro da alça nunca fecharia a folha
        function aoClicar(e) {
            if (e.isTrusted === false) return;
            if (tempo(e) - ultimoArraste < CLIQUE_ENGOLIDO) { e.stopPropagation(); e.preventDefault(); }
        }
        function aoDescer(e) {
            if (g || e.pointerType !== 'touch' || e.isPrimary === false || !ambiente.toque()) return;
            if (o.ativo && !o.ativo()) return;
            if (e.target && e.target.closest && e.target.closest(NAO_ARRASTA)) return;
            if (o.bordas && (e.clientX < BORDA_PX || e.clientX > ambiente.larguraJanela() - BORDA_PX)) return;
            const pos = ambiente.posicaoAtual(o.el, o.eixo) || 0;   // pegar no meio da soltura: parte de onde está
            g = { id: e.pointerId, x0: e.clientX, y0: e.clientY, base: pos, pos, t0: tempo(e), decidiu: false, hist: [], armado: false };
        }
        function aoMoverDedo(e) {
            if (!g || e.pointerId !== g.id) return;
            const dx = e.clientX - g.x0, dy = e.clientY - g.y0;
            if (!g.decidiu) {
                const meu = decidirEixo(dx, dy, o.eixo);
                if (meu === null) return;
                if (!meu) { g = null; return; }
                g.decidiu = true;
                soltura++;
                try { o.zona.setPointerCapture(e.pointerId); } catch (err) { /* evento sintético */ }
                // A espiada da dica e a entrada do cliente anterior (WAAPI) venceriam o transform do dedo: param aqui
                if (o.el.getAnimations) o.el.getAnimations().forEach(a => a.cancel());
                o.el.style.transition = 'none';
            }
            const [min, max] = o.limites();
            const dim = dimensao() || 1;
            let p = g.base + (o.eixo === 'x' ? dx : dy);
            if (p < min) p = min - elastico(min - p, dim);
            if (p > max) p = max + elastico(p - max, dim);
            g.pos = p;
            o.el.style.transform = T(p);
            if (o.aoMover) o.aoMover(p, 0);
            const t = tempo(e);
            g.hist.push({ p, t });
            if (g.hist.length > 30) g.hist.shift();
            const armado = Math.abs(p) >= o.limite() && (p < 0 ? min < 0 : max > 0);
            if (armado !== g.armado) {
                g.armado = armado;
                o.el.classList.toggle('armado', armado);
                if (armado) ambiente.vibrar();
            }
        }
        function fim(soltou, e) {
            const a = g;
            g = null;
            if (!a.decidiu) return;
            const agora = tempo(e);
            ultimoArraste = agora;
            o.el.classList.remove('armado');
            const [min, max] = o.limites();
            const recentes = a.hist.filter(h => agora - h.t <= JANELA_VEL);
            const v = recentes.length > 1 ? (recentes[recentes.length - 1].p - recentes[0].p) / Math.max(1, recentes[recentes.length - 1].t - recentes[0].t) : 0;
            const desloc = a.pos - a.base;
            const media = Math.abs(desloc) / Math.max(1, agora - a.t0);
            const s = Math.sign(a.pos);
            const permitido = s < 0 ? min < 0 : max > 0;
            const desistiu = Math.sign(v) === -s && Math.abs(v) > VEL_DESISTE;
            const vai = soltou && s !== 0 && permitido && !desistiu && (Math.abs(a.pos) >= o.limite() || media > VEL_CONFIRMA);
            const destino = vai ? o.fora(s) : 0;
            const reduzido = ambiente.reduzido();
            const ms = reduzido ? DUR_REDUZIDO : duracaoSoltura(destino - a.pos, v);
            const minha = soltura;
            if (reduzido) {
                // Movimento reduzido: o que confirma some por opacidade; o que desiste volta curto, sem quique
                o.el.style.transition = vai ? `opacity ${ms}ms ease` : `transform ${ms}ms ${CURVA_SAIDA}`;
                if (vai) o.el.style.opacity = '0'; else o.el.style.transform = T(0);
            } else {
                o.el.style.transition = `transform ${ms}ms ${CURVA}`;
                o.el.style.transform = T(destino);
            }
            if (o.aoMover) o.aoMover(destino, ms);
            ambiente.agendar(() => {
                if (minha !== soltura) return;   // outro arrasto pegou no meio: ele cuida do resto
                if (vai) {
                    o.aoConfirmar(s);
                    o.el.style.transition = 'none';
                    o.el.style.transform = '';
                    o.el.style.opacity = '';
                    if (o.depois) o.depois(s);
                }
                o.el.style.transition = '';
            }, ms);
        }
        const soltar = ok => e => { if (g && e.pointerId === g.id) fim(ok, e); };
        const aoSoltar = soltar(true), aoCancelar = soltar(false);

        o.zona.addEventListener('click', aoClicar, true);
        o.zona.addEventListener('pointerdown', aoDescer);
        o.zona.addEventListener('pointermove', aoMoverDedo);
        o.zona.addEventListener('pointerup', aoSoltar);
        o.zona.addEventListener('pointercancel', aoCancelar);
        return {
            ocupado: () => !!(g && g.decidiu),
            destruir() {
                o.zona.removeEventListener('click', aoClicar, true);
                o.zona.removeEventListener('pointerdown', aoDescer);
                o.zona.removeEventListener('pointermove', aoMoverDedo);
                o.zona.removeEventListener('pointerup', aoSoltar);
                o.zona.removeEventListener('pointercancel', aoCancelar);
            },
        };
    }

    // Chaves: o card da fila que revela ações fica desligado até a frente C trazer o aviso com Desfazer (toast)
    const chaves = { cardDaFila: false };

    // ── Ligação com o painel (só no navegador) ───────────────────────────────────────────────────────────────────
    const CURVA_MEIO = 'cubic-bezier(0.77, 0, 0.175, 1)';   // --ease-in-out
    const dicasVistas = new Set();
    function dicaVista(chave) {
        if (dicasVistas.has(chave)) return true;
        try { return raiz.localStorage.getItem('mrmotos.dica.' + chave) === '1'; } catch (e) { return false; }
    }
    function marcarDica(chave, onde) {
        dicasVistas.add(chave);
        try { raiz.localStorage.setItem('mrmotos.dica.' + chave, '1'); } catch (e) { /* sem armazenamento: vale nesta aba */ }
        const d = onde && onde.querySelector('.dica-gesto');
        if (d) d.remove();
    }

    // Dica de primeira vez: uma linha com "Entendi" e, sem movimento reduzido, uma espiada de 24 px que mostra o gesto.
    // Some de vez com o "Entendi" ou com o primeiro gesto feito
    function mostrarDica({ chave, onde, antesDe, texto, espiar }) {
        if (!ambiente.toque() || dicaVista(chave) || onde.querySelector('.dica-gesto')) return;
        const d = document.createElement('div');
        d.className = 'dica-gesto';
        d.setAttribute('role', 'note');
        const linha = document.createElement('span');
        linha.textContent = texto;
        const ok = document.createElement('button');
        ok.type = 'button';
        ok.dataset.dicaOk = '';
        ok.textContent = 'Entendi';
        ok.addEventListener('click', () => marcarDica(chave, onde));
        d.append(linha, ok);
        onde.insertBefore(d, antesDe || onde.firstChild);
        if (espiar && !ambiente.reduzido() && espiar.el.animate) {
            const ida = espiar.eixo === 'x' ? 'translateX(-24px)' : 'translateY(24px)';
            const anim = espiar.el.animate([{ transform: 'none', easing: CURVA_MEIO }, { transform: ida, offset: 0.45, easing: CURVA_MEIO }, { transform: 'none' }],
                { duration: 700, delay: 400 });
            espiar.el.addEventListener('pointerdown', () => anim.cancel(), { once: true });   // o dedo pega antes de a espiada acabar
        }
    }

    // O próximo cliente entra pelo lado oposto ao do dedo (8 px e opacidade, 200 ms); com movimento reduzido, só opacidade
    function entrar(el, s) {
        if (!el.animate) return;
        const quadros = ambiente.reduzido() ? [{ opacity: 0 }, { opacity: 1 }]
            : [{ opacity: 0, transform: `translateX(${-s * 8}px)` }, { opacity: 1, transform: 'none' }];
        el.animate(quadros, { duration: 200, easing: CURVA_SAIDA });
    }

    // Folhas (ficha, "O que aconteceu?" e as outras janelas que sobem de baixo): puxar o cabeçalho para baixo fecha,
    // clicando no × dela. Com rascunho (campo de texto preenchido) a folha só resiste. O véu clareia junto com o dedo
    function ligarFolhas() {
        document.querySelectorAll('.modal-overlay').forEach(veu => {
            const folha = veu.querySelector('.modal-container');
            const alca = folha && folha.querySelector('.modal-header');
            const fechar = alca && (alca.querySelector('.modal-close') || folha.querySelector('.modal-close'));
            if (!fechar) return;
            let cor = null;
            const limparVeu = () => { cor = null; veu.style.backgroundColor = ''; veu.style.transition = ''; };
            arrastavel({
                el: folha, zona: alca, eixo: 'y',
                ativo: () => veu.style.display === 'flex',
                limites: () => [0, temRascunho(folha) ? 0 : Infinity],
                limite: () => folha.offsetHeight * 0.4,
                fora: () => folha.offsetHeight,
                aoMover: (p, ms) => {
                    if (!cor) {
                        const m = raiz.getComputedStyle(veu).backgroundColor.match(/[\d.]+/g);
                        cor = m ? { rgb: m.slice(0, 3).join(', '), alfa: m.length > 3 ? +m[3] : 1 } : { rgb: '0, 0, 0', alfa: 0.3 };
                    }
                    const resta = 1 - Math.min(1, Math.max(0, p / (folha.offsetHeight || 1)));
                    veu.style.transition = ms ? `background-color ${ms}ms ${CURVA}` : 'none';
                    veu.style.backgroundColor = `rgba(${cor.rgb}, ${(cor.alfa * resta).toFixed(3)})`;
                    if (ms && p === 0) ambiente.agendar(limparVeu, ms);
                },
                aoConfirmar: () => fechar.click(),
                depois: limparVeu,
            });
        });
    }

    // Atender: deslizar o cliente para o lado = anterior/próximo (clica nas setas do topo). Começando na borda da tela
    // o gesto é do sistema (voltar). Na 1ª vez, a dica com a espiada
    function ligarAtender() {
        const at = document.getElementById('atender'), corpo = document.getElementById('atCorpo');
        const ant = document.getElementById('atAnterior'), prox = document.getElementById('atProximo');
        if (!at || !corpo || !ant || !prox) return;
        arrastavel({
            el: corpo, zona: corpo, eixo: 'x', bordas: true,
            ativo: () => !at.hidden && !!corpo.querySelector('.at-registro'),
            limites: () => [prox.disabled ? 0 : -Infinity, ant.disabled ? 0 : Infinity],
            limite: () => corpo.offsetWidth * 0.4,
            fora: s => s * corpo.offsetWidth,
            aoConfirmar: s => { marcarDica('atender', at); (s < 0 ? prox : ant).click(); },
            depois: s => entrar(corpo, s),
        });
        if (raiz.MutationObserver) new raiz.MutationObserver(() => {
            if (at.hidden || prox.disabled || !corpo.querySelector('.at-registro')) return;
            mostrarDica({ chave: 'atender', onde: corpo.parentElement, antesDe: corpo, espiar: { el: corpo, eixo: 'x' },
                texto: 'Arraste o cliente para o lado para ir ao próximo. As setas lá em cima fazem o mesmo.' });
        }).observe(at, { attributes: true, attributeFilter: ['hidden'] });
    }

    // Ficha: deslizar para o lado = contato anterior/próximo da lista de onde ela abriu (clica em ‹ ›); sem a lista,
    // só elasticidade. A faixa de motos lado a lado rola de lado e não começa o gesto (data-sem-arrasto)
    function ligarFicha() {
        const veu = document.getElementById('leadModal');
        const corpo = veu && veu.querySelector('.modal-body');
        const nav = document.getElementById('mNav'), ant = document.getElementById('mAnterior'), prox = document.getElementById('mProximo');
        if (!corpo || !nav || !ant || !prox) return;
        arrastavel({
            el: corpo, zona: corpo, eixo: 'x', bordas: true,
            ativo: () => veu.style.display === 'flex',
            limites: () => [nav.hidden || prox.disabled ? 0 : -Infinity, nav.hidden || ant.disabled ? 0 : Infinity],
            limite: () => corpo.offsetWidth * 0.4,
            fora: s => s * corpo.offsetWidth,
            aoConfirmar: s => { marcarDica('folha', corpo); (s < 0 ? prox : ant).click(); },
            depois: s => entrar(corpo, s),
        });
        if (raiz.MutationObserver) new raiz.MutationObserver(() => {
            if (veu.style.display !== 'flex') return;
            mostrarDica({ chave: 'folha', onde: corpo, antesDe: corpo.firstChild,
                texto: nav.hidden ? 'Para fechar, puxe a ficha para baixo pela parte de cima.'
                    : 'Para fechar, puxe a ficha para baixo pela parte de cima. Arraste para o lado para ir ao próximo cliente.' });
        }).observe(veu, { attributes: true, attributeFilter: ['style'] });
    }

    // Ficha da moto (gaveta do Estoque; pedido do dono, 2026-11-09): puxar o cabeçalho para baixo fecha (clica no ×) e,
    // aberta pela grade do Estoque, deslizar o corpo para o lado = moto anterior/próxima (clica em ‹ ›). No celular a
    // gaveta ocupa a tela toda e sobe de baixo, como as folhas
    function ligarFichaMoto() {
        const veu = document.getElementById('drawerCampanhaBackdrop');
        const gaveta = document.getElementById('drawerCampanhaEstoque');
        const alca = gaveta && gaveta.querySelector('.stock-drawer-header');
        const corpo = document.getElementById('drawerCampanhaBody');
        const fechar = document.getElementById('btnFecharDrawerCampanha');
        const nav = document.getElementById('drawerNav'), ant = document.getElementById('drawerAnterior'), prox = document.getElementById('drawerProximo');
        if (!veu || !gaveta || !alca || !corpo || !fechar) return;
        const aberta = () => !veu.hidden;
        // O véu é o pai da gaveta: clareia a cor de fundo dele (a opacidade apagaria a gaveta junto)
        let cor = null;
        const limparVeu = () => { cor = null; veu.style.backgroundColor = ''; veu.style.transition = ''; };
        arrastavel({
            el: gaveta, zona: alca, eixo: 'y',
            ativo: aberta,
            limites: () => [0, temRascunho(gaveta) ? 0 : Infinity],
            limite: () => gaveta.offsetHeight * 0.3,
            fora: () => gaveta.offsetHeight,
            aoMover: (p, ms) => {
                if (!cor) {
                    const m = raiz.getComputedStyle(veu).backgroundColor.match(/[\d.]+/g);
                    cor = m ? { rgb: m.slice(0, 3).join(', '), alfa: m.length > 3 ? +m[3] : 1 } : { rgb: '0, 0, 0', alfa: 0.3 };
                }
                const resta = 1 - Math.min(1, Math.max(0, p / (gaveta.offsetHeight || 1)));
                veu.style.transition = ms ? `background-color ${ms}ms ${CURVA}` : 'none';
                veu.style.backgroundColor = `rgba(${cor.rgb}, ${(cor.alfa * resta).toFixed(3)})`;
                if (ms && p === 0) ambiente.agendar(limparVeu, ms);
            },
            aoConfirmar: () => fechar.click(),
            depois: limparVeu,
        });
        if (!nav || !ant || !prox) return;
        arrastavel({
            el: corpo, zona: corpo, eixo: 'x', bordas: true,
            ativo: () => aberta() && !nav.hidden,
            limites: () => [prox.disabled ? 0 : -Infinity, ant.disabled ? 0 : Infinity],
            limite: () => corpo.offsetWidth * 0.35,
            fora: s => s * corpo.offsetWidth,
            aoConfirmar: s => { marcarDica('moto', corpo); (s < 0 ? prox : ant).click(); },
            depois: s => entrar(corpo, s),
        });
        if (raiz.MutationObserver) new raiz.MutationObserver(() => {
            if (!aberta()) return;
            mostrarDica({ chave: 'moto', onde: corpo, antesDe: corpo.firstChild,
                texto: nav.hidden ? 'Para fechar, puxe a ficha para baixo pela parte de cima.'
                    : 'Para fechar, puxe a ficha para baixo pela parte de cima. Arraste para o lado para ir à próxima moto.' });
        }).observe(veu, { attributes: true, attributeFilter: ['hidden'] });
    }

    // Card da fila (só com a chave ligada e o aviso com Desfazer): deslizar o cartão para a esquerda abre duas ações com
    // nome ("Chamei, sem resposta" e "O que aconteceu?"); nada grava no deslize. A mesma coisa sem gesto: o botão de
    // registro do próprio cartão
    function ligarCardDaFila() {
        const corpo = document.getElementById('oppBody');
        if (!corpo) return;
        let linha = null;
        corpo.addEventListener('pointerdown', e => { linha = e.target.closest ? e.target.closest('tr[data-ficha]') : null; }, true);
        const ligado = () => cardDaFilaLigado({ chave: chaves.cardDaFila, toast: raiz.toast });
        document.body.classList.toggle('gesto-card-fila', ligado());
        arrastavel({
            get el() { return linha || corpo; }, zona: corpo, eixo: 'x', bordas: true,
            ativo: () => !!linha && ligado(),
            limites: () => [-Infinity, 0],
            limite: () => 72,
            fora: () => 0,
            aoConfirmar: () => abrirAcoesDoCard(linha),
        });
    }
    function abrirAcoesDoCard(tr) {
        if (!tr) return;
        const id = tr.dataset.ficha;
        const painel = document.createElement('div');
        painel.className = 'at-travei acoes-card';
        painel.setAttribute('role', 'group');
        painel.setAttribute('aria-label', 'Ações do cliente');
        [['Chamei, sem resposta', () => raiz.registrarSemResposta && raiz.registrarSemResposta(id)],
         ['O que aconteceu?', () => { const b = tr.querySelector('[data-reg]'); if (b) b.click(); }],
         ['Cancelar', () => {}]].forEach(([nome, fazer]) => {
            const b = document.createElement('button');
            b.type = 'button';
            b.textContent = nome;
            b.addEventListener('click', () => { painel.remove(); fazer(); });
            painel.append(b);
        });
        document.body.append(painel);
        painel.querySelector('button').focus();
    }

    function ligar() {
        [ligarFolhas, ligarAtender, ligarFicha, ligarFichaMoto, ligarCardDaFila].forEach(f => {
            try { f(); } catch (e) { if (raiz.console) raiz.console.error('gestos', e); }   // gesto quebrado não derruba o painel
        });
    }
    if (typeof document !== 'undefined') {
        if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', ligar);
        else ligar();
    }

    const Gestos = { elastico, decidirEixo, duracaoSoltura, temRascunho, cardDaFilaLigado, arrastavel, _ambiente: ambiente, chaves };
    raiz.Gestos = Gestos;
    if (typeof module !== 'undefined' && module.exports) module.exports = Gestos;
})(typeof window !== 'undefined' ? window : globalThis);
