// Regras do motor de gestos do celular (sandbox_painel/gestos.js, spec 019 frente D). Rodar com:
//   node tests/gestos_regras.js sandbox_painel/gestos.js
// Sem navegador: o motor recebe um elemento falso e eventos de ponteiro inventados, e o relógio é o do teste.
// Confere os limiares (10 px antes de decidir, eixo com 1,2×, 40% do curso ou 0,11 px/ms), o cancelamento
// (pointercancel, velocidade final ao contrário, segundo dedo, mouse, botão, borda da tela) e o movimento reduzido.
const assert = require('assert/strict');
const path = require('path');

const G = require(path.resolve(process.argv[2] || 'sandbox_painel/gestos.js'));

// ── Relógio, temporizadores e preferências do teste ──
let agora = 0;
let filaTempo = [];
let reduzido = false;
let vibrou = 0;
G._ambiente.agora = () => agora;
G._ambiente.agendar = (fn, ms) => { filaTempo.push({ fn, quando: agora + ms }); };
G._ambiente.reduzido = () => reduzido;
G._ambiente.toque = () => true;
G._ambiente.vibrar = () => { vibrou++; };
G._ambiente.larguraJanela = () => 375;
G._ambiente.posicaoAtual = el => el._pos || 0;
function avancar(ms) {
    agora += ms;
    const prontos = filaTempo.filter(t => t.quando <= agora);
    filaTempo = filaTempo.filter(t => t.quando > agora);
    prontos.forEach(t => t.fn());
}

// ── Elemento falso: guarda os ouvintes, o estilo e as classes ──
function elemento({ largura = 300, altura = 600 } = {}) {
    const ouvintes = {};
    const classes = new Set();
    return {
        offsetWidth: largura, offsetHeight: altura, style: {},
        classList: { toggle: (c, on) => (on ? classes.add(c) : classes.delete(c)), remove: c => classes.delete(c), add: c => classes.add(c), contains: c => classes.has(c) },
        addEventListener(tipo, fn, captura) { (ouvintes[tipo] = ouvintes[tipo] || []).push({ fn, captura: !!captura }); },
        removeEventListener(tipo, fn) { ouvintes[tipo] = (ouvintes[tipo] || []).filter(o => o.fn !== fn); },
        setPointerCapture() { this.capturou = true; },
        releasePointerCapture() {},
        disparar(tipo, ev) { (ouvintes[tipo] || []).forEach(o => o.fn(ev)); return ev; },
        _classes: classes,
    };
}
const alvoLivre = { closest: () => null };
const alvoBotao = { closest: sel => (/button/.test(sel) ? {} : null) };
const alvoCampo = { closest: sel => (/input/.test(sel) ? {} : null) };
const alvoFaixa = { closest: sel => (/data-sem-arrasto/.test(sel) ? {} : null) };
const ev = (x, y, extra = {}) => ({ pointerId: 1, pointerType: 'touch', isPrimary: true, clientX: x, clientY: y, target: alvoLivre,
    stopPropagation() { this.parou = true; }, preventDefault() { this.impediu = true; }, ...extra });

// Arrasta de (x0, y0) por passos de 16 ms até (x1, y1) e solta (ou cancela)
function arrastar(zona, x0, y0, x1, y1, { passos = 10, ms = 16, fim = 'pointerup', extra = {} } = {}) {
    zona.disparar('pointerdown', ev(x0, y0, extra));
    for (let i = 1; i <= passos; i++) {
        avancar(ms);
        zona.disparar('pointermove', ev(x0 + (x1 - x0) * i / passos, y0 + (y1 - y0) * i / passos, extra));
    }
    avancar(ms);
    zona.disparar(fim, ev(x1, y1, extra));
}

function montar(opcoes = {}) {
    const el = elemento(opcoes.dim);
    const zona = opcoes.mesmaZona === false ? elemento(opcoes.dim) : el;
    const registro = { confirmou: [], moveu: [], depois: [] };
    const motor = G.arrastavel({
        el, zona, eixo: opcoes.eixo || 'x', bordas: opcoes.bordas,
        limites: opcoes.limites || (() => [-Infinity, Infinity]),
        limite: opcoes.limite || (() => el.offsetWidth * 0.4),
        fora: s => s * el.offsetWidth,
        aoConfirmar: s => registro.confirmou.push(s),
        aoMover: (p, ms) => registro.moveu.push([p, ms]),
        depois: s => registro.depois.push(s),
    });
    return { el, zona, motor, registro };
}

let casos = 0;
function caso(nome, fn) { filaTempo = []; reduzido = false; vibrou = 0; fn(); casos++; }

// 1. Borda elástica: anda menos que o dedo, cresce sempre e nunca passa da dimensão
caso('elastico', () => {
    assert.equal(G.elastico(0, 300), 0);
    const a = G.elastico(50, 300), b = G.elastico(150, 300), c = G.elastico(3000, 300);
    assert.ok(a > 0 && a < 50, `elástico de 50 px deu ${a}`);
    assert.ok(b > a && b < 150);
    assert.ok(c < 300, 'nunca passa da dimensão do elemento');
    assert.ok(Math.abs(G.elastico(-50, 300) + a) < 1e-9, 'simétrico');
});

// 2. Direção: 10 px antes de decidir; horizontal só com |dx| > 1,2·|dy|
caso('decidirEixo', () => {
    assert.equal(G.decidirEixo(6, 5, 'x'), null, 'menos de 10 px: ainda não decide');
    assert.equal(G.decidirEixo(12, 2, 'x'), true);
    assert.equal(G.decidirEixo(12, 11, 'x'), false, 'diagonal não vira gesto lateral');
    assert.equal(G.decidirEixo(-12, 9, 'x'), true, '12 > 1,2 × 9');
    assert.equal(G.decidirEixo(3, 14, 'y'), true);
    assert.equal(G.decidirEixo(14, 3, 'y'), false);
});

// 3. Duração da soltura: distância ÷ velocidade, entre 150 e 500 ms
caso('duracaoSoltura', () => {
    assert.equal(G.duracaoSoltura(10, 2), 150);
    assert.equal(G.duracaoSoltura(5000, 0.1), 500);
    assert.equal(G.duracaoSoltura(300, 1), 300);
});

// 4. Arrasto lento além de 40% confirma, na direção do dedo, e só depois da soltura
caso('distancia confirma', () => {
    const { el, zona, registro } = montar();
    arrastar(zona, 200, 300, 60, 302, { passos: 20, ms: 40 });   // 140 px = 47% de 300, devagar (0,17 px/ms no fim... média baixa)
    assert.equal(registro.confirmou.length, 0, 'confirma só quando a soltura termina');
    assert.match(el.style.transition, /^transform \d+ms cubic-bezier\(0\.32, 0\.72, 0, 1\)$/);
    assert.equal(el.style.transform, 'translateX(-300px)', 'sai pelo lado do dedo');
    avancar(600);
    assert.deepEqual(registro.confirmou, [-1]);
    assert.deepEqual(registro.depois, [-1]);
    assert.equal(el.style.transform, '', 'volta ao lugar para o próximo conteúdo');
});

// 5. Arrasto curto e lento volta ao lugar, sem confirmar
caso('curto volta', () => {
    const { el, zona, registro } = montar();
    arrastar(zona, 200, 300, 150, 300, { passos: 10, ms: 60 });   // 50 px em 660 ms
    assert.equal(el.style.transform, 'translateX(0px)');
    avancar(600);
    assert.equal(registro.confirmou.length, 0);
});

// 6. Peteleco: curto mas rápido (média acima de 0,11 px/ms) confirma
caso('peteleco confirma', () => {
    const { zona, registro } = montar();
    arrastar(zona, 200, 300, 140, 300, { passos: 4, ms: 16 });   // 60 px (20%) em 80 ms
    avancar(600);
    assert.deepEqual(registro.confirmou, [-1]);
});

// 7. Passou do limite mas voltou rápido no fim: desiste
caso('volta no fim desiste', () => {
    const { zona, registro, el } = montar();
    zona.disparar('pointerdown', ev(330, 300));
    let x = 330;
    for (let i = 0; i < 16; i++) { avancar(16); x -= 15; zona.disparar('pointermove', ev(x, 300)); }   // -240 px
    for (let i = 0; i < 3; i++) { avancar(16); x += 20; zona.disparar('pointermove', ev(x, 300)); }    // volta rápido (ainda -180)
    avancar(16);
    zona.disparar('pointerup', ev(x, 300));
    avancar(600);
    assert.equal(registro.confirmou.length, 0, 'velocidade final no sentido contrário cancela');
    assert.equal(el.style.transform, 'translateX(0px)');
});

// 8. pointercancel (o navegador tomou o gesto) sempre volta
caso('pointercancel volta', () => {
    const { zona, registro, el } = montar();
    arrastar(zona, 300, 300, 50, 300, { passos: 10, ms: 16, fim: 'pointercancel' });
    avancar(600);
    assert.equal(registro.confirmou.length, 0);
    assert.equal(el.style.transform, 'translateX(0px)');
});

// 9. Mouse não arrasta; campo de texto, faixa que rola de lado e borda da tela não começam gesto; rolagem vertical
//    não é gesto lateral. Botão começa (no Atender os botões cobrem metade do cartão)
caso('quem não começa', () => {
    for (const [nome, extra, x0] of [['mouse', { pointerType: 'mouse' }, 200], ['campo', { target: alvoCampo }, 200], ['faixa', { target: alvoFaixa }, 200], ['borda', {}, 10]]) {
        const { zona, registro, el } = montar({ bordas: true });
        arrastar(zona, x0, 300, x0 - 180, 300, { extra });
        avancar(600);
        assert.equal(registro.confirmou.length, 0, `${nome} não deveria confirmar`);
        assert.equal(el.style.transform, undefined, `${nome} não deveria mover`);
    }
    const b = montar();
    arrastar(b.zona, 250, 300, 60, 300, { extra: { target: alvoBotao } });
    avancar(600);
    assert.deepEqual(b.registro.confirmou, [-1], 'arrasto que começa num botão vale');
    const { zona, registro, el } = montar();
    arrastar(zona, 200, 100, 205, 400);   // rolagem
    avancar(600);
    assert.equal(registro.confirmou.length, 0);
    assert.equal(el.style.transform, undefined, 'rolagem vertical não move o cartão de lado');
});

// 10. Segundo dedo é ignorado
caso('segundo dedo', () => {
    const { zona, registro } = montar();
    zona.disparar('pointerdown', ev(250, 300));
    avancar(16); zona.disparar('pointermove', ev(230, 300));
    zona.disparar('pointerdown', ev(100, 300, { pointerId: 2 }));
    avancar(16); zona.disparar('pointermove', ev(20, 300, { pointerId: 2 }));
    avancar(16); zona.disparar('pointerup', ev(20, 300, { pointerId: 2 }));
    avancar(600);
    assert.equal(registro.confirmou.length, 0, 'o 2º dedo não solta nem move o gesto do 1º');
    avancar(16); zona.disparar('pointerup', ev(230, 300));
    avancar(600);
    assert.equal(registro.confirmou.length, 0);
});

// 11. Botão desabilitado (limite 0 daquele lado): só elasticidade, sem confirmar
caso('limite fechado', () => {
    const { zona, registro, el } = montar({ limites: () => [-Infinity, 0] });
    arrastar(zona, 50, 300, 230, 300, { passos: 6, ms: 16 });   // para a direita, rápido
    avancar(600);
    assert.equal(registro.confirmou.length, 0);
    const maior = Math.max(...registro.moveu.map(([p]) => p));
    assert.ok(maior > 0 && maior < 180, `resiste: andou ${maior} de 180 px`);
});

// 12. Estado "armado" ao cruzar o limite: classe e vibração uma vez só
caso('armado', () => {
    const { zona, el } = montar();
    zona.disparar('pointerdown', ev(250, 300));
    for (let x = 240; x >= 40; x -= 10) { avancar(16); zona.disparar('pointermove', ev(x, 300)); }
    assert.ok(el._classes.has('armado'));
    assert.equal(vibrou, 1);
    avancar(16); zona.disparar('pointerup', ev(40, 300));
    assert.ok(!el._classes.has('armado'));
});

// 13. Clique logo depois do arrasto não vale (o dedo soltou em cima de um botão)
caso('clique depois do arrasto', () => {
    const { zona } = montar();
    arrastar(zona, 250, 300, 150, 300, { passos: 10, ms: 60 });
    const clique = zona.disparar('click', ev(150, 300));
    assert.ok(clique.parou && clique.impediu, 'o clique da soltura é engolido');
    avancar(500);
    const outro = zona.disparar('click', ev(150, 300));
    assert.ok(!outro.parou, 'o clique seguinte vale');
    arrastar(zona, 250, 300, 150, 300, { passos: 10, ms: 60 });
    const doMotor = zona.disparar('click', ev(150, 300, { isTrusted: false }));
    assert.ok(!doMotor.parou, 'o clique do próprio motor no × (isTrusted false) não é engolido');
});

// 14. Movimento reduzido: o rastreio continua; a soltura vira opacidade (confirma) ou volta curta (desiste)
caso('movimento reduzido', () => {
    reduzido = true;
    let m = montar();
    arrastar(m.zona, 250, 300, 60, 300, { passos: 10, ms: 30 });
    assert.equal(m.el.style.transition, 'opacity 150ms ease');
    assert.equal(m.el.style.opacity, '0');
    assert.ok(!/300px/.test(m.el.style.transform || ''), 'não desliza para fora');
    avancar(160);
    assert.deepEqual(m.registro.confirmou, [-1]);
    assert.equal(m.el.style.opacity, '');
    m = montar();
    arrastar(m.zona, 250, 300, 230, 300, { passos: 10, ms: 60 });
    assert.equal(m.el.style.transition, 'transform 150ms cubic-bezier(0.23, 1, 0.32, 1)', 'volta curta com a curva do token --ease-out');
    assert.equal(m.el.style.transform, 'translateX(0px)');
    avancar(160);
    assert.equal(m.el.style.transition, '', 'a transição inline sai quando a soltura termina');
});

// 15. Folha (eixo y): puxar para baixo fecha; com rascunho só resiste
caso('folha', () => {
    let rascunho = false;
    const el = elemento({ altura: 600 });
    const zona = elemento();
    const fechou = [];
    G.arrastavel({ el, zona, eixo: 'y', limites: () => [0, rascunho ? 0 : Infinity], limite: () => 600 * 0.4,
        fora: () => 600, aoConfirmar: () => fechou.push(1) });
    arrastar(zona, 180, 40, 182, 330, { passos: 12, ms: 30 });
    avancar(600);
    assert.equal(fechou.length, 1, 'puxou 290 px de 600: fecha');
    rascunho = true;
    arrastar(zona, 180, 40, 182, 330, { passos: 12, ms: 30 });
    avancar(600);
    assert.equal(fechou.length, 1, 'com rascunho a folha não fecha');
    arrastar(zona, 180, 300, 182, 60, { passos: 6, ms: 16 });
    avancar(600);
    assert.equal(fechou.length, 1, 'para cima não fecha');
});

// 16. Pegar no meio da soltura: começa da posição em que a folha está, não do zero
caso('pegar no meio', () => {
    const { el, zona, registro } = montar();
    el._pos = -120;   // a soltura anterior ainda está no caminho
    zona.disparar('pointerdown', ev(200, 300));
    avancar(16); zona.disparar('pointermove', ev(188, 300));
    assert.equal(registro.moveu.at(-1)[0], -132, 'soma o dedo à posição atual');
});

// 17. Rascunho de folha: campo de texto preenchido pela pessoa
caso('temRascunho', () => {
    const campos = vals => ({ querySelectorAll: () => vals.map(([value, defaultValue = '']) => ({ value, defaultValue, type: 'text' })) });
    assert.equal(G.temRascunho(campos([['']])), false);
    assert.equal(G.temRascunho(campos([['vai ver com a esposa']])), true);
    assert.equal(G.temRascunho(campos([['  ']])), false, 'só espaço não é rascunho');
    assert.equal(G.temRascunho(campos([['texto do servidor', 'texto do servidor']])), false, 'o que já veio preenchido não conta');
    assert.equal(G.temRascunho(null), false);
});

// 18. Card da fila: só com a chave ligada E o aviso com Desfazer
caso('chave do card da fila', () => {
    assert.equal(G.cardDaFilaLigado({}), false, 'sem chave e sem aviso com Desfazer');
    assert.equal(G.cardDaFilaLigado({ chave: true }), false, 'chave sem o aviso com Desfazer não liga');
    assert.equal(G.cardDaFilaLigado({ chave: true, toast: () => {} }), true);
    assert.equal(G.cardDaFilaLigado({ chave: false, toast: () => {} }), false);
});

// 19. A hora vem do evento (timeStamp do navegador): com o relógio da página parado, o arrasto lento não vira peteleco
caso('hora do evento', () => {
    const { zona, registro, el } = montar();
    const comHora = (x, t) => ev(x, 300, { timeStamp: t });
    zona.disparar('pointerdown', comHora(250, 1000));
    for (let i = 1; i <= 10; i++) zona.disparar('pointermove', comHora(250 - i * 5, 1000 + i * 80));   // relógio do teste parado
    zona.disparar('pointerup', comHora(200, 1900));
    avancar(600);
    assert.equal(registro.confirmou.length, 0, '50 px em 900 ms não é peteleco');
    assert.equal(el.style.transform, 'translateX(0px)');
});

// 20. A espiada da dica e a entrada do cliente (WAAPI) param quando o dedo pega: senão venceriam o transform do dedo
caso('para as animações', () => {
    const { el, zona, registro } = montar();
    let paradas = 0;
    el.getAnimations = () => [{ cancel: () => { paradas++; } }];
    arrastar(zona, 250, 300, 200, 300, { passos: 5, ms: 60 });
    assert.equal(paradas, 1, 'cancela uma vez, quando o gesto é decidido');
    assert.ok(registro.moveu.length > 1);
});

console.log(`Regras dos gestos ok (${casos} casos)`);
