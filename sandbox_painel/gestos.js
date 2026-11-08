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
    const NAO_ARRASTA = 'button, a, input, select, textarea, label, summary, [contenteditable="true"], [data-sem-arrasto]';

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

        function aoClicar(e) {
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

    const Gestos = { elastico, decidirEixo, duracaoSoltura, temRascunho, cardDaFilaLigado, arrastavel, _ambiente: ambiente,
        chaves: { cardDaFila: false } };
    raiz.Gestos = Gestos;
    if (typeof module !== 'undefined' && module.exports) module.exports = Gestos;
})(typeof window !== 'undefined' ? window : globalThis);
