// Regras de tela do jogo do atendimento (sandbox_painel/gamificacao.js). Os números vêm prontos do 03; a tela só
// compara o relógio com em_risco.ate e escolhe o que avisar.
// Rodar com: node tests/regras_gamificacao.js sandbox_painel/gamificacao.js
const assert = require('assert/strict');
const fs = require('fs');
const vm = require('vm');

const contexto = { Array, Object, Set, Map, Number, String, Boolean, Math, Date, JSON, document: { addEventListener() {} } };
vm.createContext(contexto);
vm.runInContext(fs.readFileSync(process.argv[2], 'utf8'), contexto);
const j = contexto;
const quinta = (h, m = 0) => new Date(2026, 10, 12, h, m);   // quinta, 12/11/2026 (horário local)
const sabado = (h, m = 0) => new Date(2026, 10, 14, h, m);

// 1. Aviso de sequência em risco: a partir das 16h (10h30 no sábado); domingo e feriado, nunca
assert.equal(j.jogoHoraDoAviso(quinta(15, 59)), false);
assert.equal(j.jogoHoraDoAviso(quinta(16, 0)), true);
assert.equal(j.jogoHoraDoAviso(sabado(10, 29)), false);
assert.equal(j.jogoHoraDoAviso(sabado(10, 30)), true);
assert.equal(j.jogoHoraDoAviso(new Date(2026, 10, 15, 17)), false);                // domingo
assert.equal(j.jogoHoraDoAviso(new Date(2026, 10, 20, 17), ['2026-11-20']), false); // feriado
assert.equal(j.jogoFechamento(sabado(9)), 12);

// 2. Clientes em risco: só os do vendedor, que passam do meio dia útil até o fechamento de hoje, sem retomada registrada depois
{
    const A = 'Bruna Costa - Consultora de Vendas MR Motos';
    const conversas = [
        { id: 'a', em_risco: { desde: '2026-11-12T13:00', ate: '2026-11-12T17:00', vendedor: A } },
        { id: 'b', em_risco: { desde: '2026-11-12T13:00', ate: '2026-11-12T17:00', vendedor: 'Outro' } },
        { id: 'c', em_risco: { desde: '2026-11-11T13:00', ate: '2026-11-11T17:00', vendedor: A } },   // base de ontem
        { id: 'd', em_risco: { desde: '2026-11-12T12:00', ate: '2026-11-12T16:00', vendedor: A } },
        { id: 'e' },
    ];
    const ids = l => Array.from(l, c => c.id);   // array do contexto do vm vira array daqui
    assert.deepEqual(ids(j.jogoEmRisco(conversas, A, quinta(16, 10))), ['a', 'd']);
    const retomadas = { d: [{ em: '2026-11-12T14:00', resultado: 'tentativa' }], a: [{ em: '2026-11-12T12:00', resultado: 'tentativa' }] };
    assert.deepEqual(ids(j.jogoEmRisco(conversas, A, quinta(16, 10), retomadas)), ['a'], 'retomada depois da mensagem do cliente tira; antes, não');
    assert.deepEqual(ids(j.jogoEmRisco(conversas, '', quinta(16, 10))), []);
    assert.deepEqual(ids(j.jogoEmRisco(conversas, A, new Date(2026, 10, 15, 16))), [], 'domingo não tem fechamento');
}

// 3. Textos
assert.equal(j.jogoTextoFaltam('resposta', { proxima: { faixa: 'prata', faltam: 3 } }), 'faltam 3 respostas no prazo para prata');
assert.equal(j.jogoTextoFaltam('retomada', { proxima: { faixa: 'bronze', faltam: 1 } }), 'faltam 1 retomada em dia para bronze');
assert.equal(j.jogoTextoFaltam('resposta', { amostra: 'pouca' }), '');
assert.equal(j.jogoTextoRisco(3, 18, 6, '2026-11-12T15:42'), '3 clientes esperando: responda até 18h para manter 6 dias limpos (base das 15:42)');
assert.equal(j.jogoTextoRisco(1, 12, 1, null), '1 cliente esperando: responda até 12h para manter 1 dia limpo');
assert.equal(j.jogoTextoRisco(0, 18, 6, null), '');
assert.equal(j.jogoTextoRisco(2, 18, 0, null), '2 clientes esperando: responda até 18h para fechar o dia limpo');

// 4. Novidades: cada uma aparece uma vez (o que já foi visto fica no navegador)
{
    const entrada = { novidades: [{ tipo: 'conquista', id: 'sequencia_5', chave: 'conquista:sequencia_5' },
                                  { tipo: 'semana', id: '2026-11-09', chave: 'semana:2026-11-09', estrelas: 4, possiveis: 6 }] };
    assert.equal(j.jogoNovidades(entrada, new Set()).length, 2);
    assert.deepEqual(Array.from(j.jogoNovidades(entrada, new Set(['conquista:sequencia_5'])), n => n.chave), ['semana:2026-11-09']);
    const regras = { conquistas: [{ id: 'sequencia_5', nome: '5 dias limpos' }] };
    assert.equal(j.jogoTextoNovidade(entrada.novidades[0], regras), 'Conquista: 5 dias limpos');
    assert.equal(j.jogoTextoNovidade(entrada.novidades[1], regras), 'Semana de 09/11 fechada: 4 de 6 estrelas');
}

console.log('Regras do jogo ok');
