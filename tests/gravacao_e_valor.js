// Gravação no servidor e valor da venda (bateria de usabilidade de 2026-11-03). Rodar com:
// node tests/gravacao_e_valor.js sandbox_painel/app.js
// O app.js precisa da página para rodar inteiro; aqui entram só as funções testadas, tiradas do arquivo.
const assert = require('assert/strict');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const fonte = require('./fonte_do_painel').fonteDoPainel(process.argv[2]);   // o app.js e as telas que saíram dele

function funcao(nome, texto = fonte) {
    const m = new RegExp(`(?:async\\s+)?function ${nome}\\(`).exec(texto);
    assert.ok(m, `${nome} deve existir`);
    let i = m.index + m[0].length, nivel = 1;
    while (nivel) { const ch = texto[i++]; if (ch === '(') nivel++; else if (ch === ')') nivel--; }
    let fim = texto.indexOf('{', i);
    nivel = 0;
    do { const ch = texto[fim++]; if (ch === '{') nivel++; else if (ch === '}') nivel--; } while (nivel);
    return texto.slice(m.index, fim);
}

const minimo = /const VALOR_MINIMO_VENDA = \d+;/.exec(fonte);
assert.ok(minimo, 'VALOR_MINIMO_VENDA deve existir no app.js ou nas telas');
const conexao = [];
const contexto = { AbortSignal, definirConexao: e => conexao.push(e), exigirGravacaoDisponivel() {}, fetch: null, hojeISO: () => '2026-11-03' };
vm.createContext(contexto);
vm.runInContext([minimo[0], ...['pedirAPI', 'sessaoTerminou', 'postJSON', 'erroGravacaoIncerta', 'fmtReais',
    'parseValor', 'valorLidoTexto', 'lerCamposVenda', 'codigoPeloNome'].map(nome => funcao(nome))].join('\n'), contexto);
// Estoque inventado para o código pelo nome da moto (9)
contexto.ESTOQUE = [{ codigo: 'MR21001', nome: 'HONDA CB 500F 2020/2021' }, { codigo: 'MR21002', nome: 'YAMAHA MT-03 ABS 2022/2023' },
    { codigo: 'MR21003', nome: 'YAMAHA MT-07 2021/2021' }, { codigo: null, nome: 'HONDA XRE 300 SEM CÓDIGO' }];

const resposta = (status, corpo, type = 'basic') => ({ status, type, ok: status >= 200 && status < 300,
    json: async () => { if (corpo === undefined) throw new SyntaxError('sem corpo'); return corpo; } });

async function enviar(r) {
    let pedido;
    conexao.length = 0;
    contexto.fetch = async (url, opcoes) => { pedido = opcoes; if (r instanceof Error) throw r; return r; };
    try { return { dados: await contexto.postJSON('/api/retomadas', { id: 'x' }), pedido }; }
    catch (erro) { return { erro, pedido }; }
}

(async () => {
    // 1. Sessão do painel vencida: o servidor responde 401 sem corpo. Antes, ler o corpo primeiro dava
    //    "Não foi possível confirmar o salvamento" e a conexão seguia "Conectado".
    let { erro, pedido } = await enviar(resposta(401));
    assert.match(erro.message, /^Sua sessão terminou/);
    assert.equal(erro.confirmacaoDesconhecida, undefined);
    assert.deepEqual(conexao, ['expirada']);
    assert.equal(pedido.method, 'POST');
    assert.equal(pedido.redirect, 'manual');
    assert.equal(pedido.headers['X-Requested-With'], 'XMLHttpRequest');   // a Cloudflare responde 401, não redireciona
    assert.equal(pedido.headers['Content-Type'], 'application/json');

    // 2. Login do veredus vencido: redirecionamento para a página de login, ou 403 em página (não em JSON)
    for (const r of [resposta(0, undefined, 'opaqueredirect'), resposta(403)]) {
        ({ erro } = await enviar(r));
        assert.match(erro.message, /^Sua sessão terminou/);
        assert.deepEqual(conexao, ['expirada']);
    }

    // 3. Recusa do próprio painel: a mensagem dele, sem mexer na conexão; recusa sem JSON diz que nada foi gravado
    ({ erro } = await enviar(resposta(403, { erro: 'Sem permissão para este cliente.' })));
    assert.equal(erro.message, 'Sem permissão para este cliente.');
    assert.deepEqual(conexao, []);
    ({ erro } = await enviar(resposta(429)));
    assert.match(erro.message, /código 429.*nada foi gravado/);
    assert.equal(erro.confirmacaoDesconhecida, undefined);

    // 4. Incerto (pode ter gravado): queda de rede, erro do servidor e resposta sem JSON
    ({ erro } = await enviar(new TypeError('Failed to fetch')));
    assert.equal(erro.confirmacaoDesconhecida, true);
    assert.deepEqual(conexao, ['offline']);
    for (const r of [resposta(500, { erro: 'falhou' }), resposta(502), resposta(200), resposta(200, [1])]) {
        ({ erro } = await enviar(r));
        assert.equal(erro.confirmacaoDesconhecida, true);
    }

    // 5. Gravou
    const { dados } = await enviar(resposta(200, { registros: [] }));
    assert.deepEqual(dados, { registros: [] });

    // 6. Valor da venda: "33 mil" virava R$ 33 e "-5000" virava 5000
    const valor = contexto.parseValor;
    for (const [txt, esperado] of [['45.900', 45900], ['45900', 45900], ['R$ 45.900,00', 45900], ['45900,5', 45900.5],
        ['33 mil', 33000], ['33mil', 33000], ['33k', 33000], ['33 K', 33000], ['33,9 mil', 33900], ['33.9 mil', 33900],
        ['45,9 mil reais', 45900], ['1,2 milhão', 1.2]]) {
        assert.equal(valor(txt), esperado, txt);
    }
    for (const txt of ['-5000', 'R$ -45.900', '33-35 mil', 'abc', '', '0']) assert.equal(valor(txt), null, txt);

    // 7. Regra: venda abaixo de R$ 1.000 é recusada no formulário ("47.9" querendo dizer R$ 47.900); sem valor, pode
    const caixa = campos => ({ querySelector: sel => {
        const nome = /name="(\w+)"/.exec(sel)[1];
        return nome in campos ? { value: campos[nome] } : null;
    } });
    const base = { moto: 'Honda CG 160', data: '2026-11-03', vendedor: 'Vendedor Inventado' };
    assert.equal(contexto.lerCamposVenda(caixa({ ...base, valor: '33 mil' })).valor, 33000);
    assert.equal(contexto.lerCamposVenda(caixa({ ...base, valor: '1.000' })).valor, 1000);
    assert.equal(contexto.lerCamposVenda(caixa({ ...base, valor: '' })).valor, null);
    assert.match(contexto.lerCamposVenda(caixa({ ...base, valor: '47.9' })).erro, /R\$\s47,90 é baixo para uma moto/);
    assert.match(contexto.lerCamposVenda(caixa({ ...base, valor: '1,2 milhão' })).erro, /baixo para uma moto/);
    assert.match(contexto.lerCamposVenda(caixa({ ...base, valor: '-5000' })).erro, /^Valor inválido/);

    // 8. Data da venda depois de hoje é recusada (spec 019 C): era aceita e a venda contava num mês que ainda não chegou
    contexto.hojeISO = () => '2026-11-03';
    assert.match(contexto.lerCamposVenda(caixa({ ...base, data: '2026-11-04' })).erro || '', /^A data da venda não pode ser depois de hoje/);
    assert.equal(contexto.lerCamposVenda(caixa({ ...base, data: '2026-11-03' })).data, '2026-11-03', 'hoje pode');
    assert.equal(contexto.lerCamposVenda(caixa({ ...base, data: '2026-10-30' })).erro, undefined);

    // 9. Código da moto pelo nome (bateria FS6-002, 2026-11-04): uma moto só do estoque que combine vira o código dela;
    //    mais de uma ou nenhuma, a mensagem do formulário (antes o campo só aceitava 7 letras e parava num balão)
    assert.equal(contexto.lerCamposVenda(caixa({ ...base, codigo: 'mr21002' })).codigo, 'MR21002');
    assert.equal(contexto.lerCamposVenda(caixa({ ...base, codigo: 'cb 500' })).codigo, 'MR21001');
    assert.equal(contexto.lerCamposVenda(caixa({ ...base, codigo: 'Mt-07' })).codigo, 'MR21003');
    assert.match(contexto.lerCamposVenda(caixa({ ...base, codigo: 'yamaha' })).erro, /^Código da moto/, 'duas Yamaha: não escolhe sozinho');
    assert.match(contexto.lerCamposVenda(caixa({ ...base, codigo: 'xre 300' })).erro, /^Código da moto/, 'moto sem código no estoque');
    assert.equal(contexto.lerCamposVenda(caixa({ ...base, codigo: '' })).codigo, null);

    // 10. Conferência do mês (aba Saúde): cada "confirmada sem código" acha a conversa dela no registro de vendas
    //     (mesma data, moto e vendedor, sem código), uma conversa por venda; sem par, sem botão (bateria FS6-001)
    {
        const saudeJs = fs.readFileSync(path.join(path.dirname(process.argv[2]), 'saude.js'), 'utf8');
        const ctxSaude = {};
        vm.createContext(ctxSaude);
        vm.runInContext(funcao('conversasDasVendasSemCodigo', saudeJs), ctxSaude);
        const registro = {
            c1: { status: 'confirmada', data: '2026-09-10', moto: 'CB 500F', vendedor: 'Ana', codigo: null },
            c2: { status: 'confirmada', data: '2026-09-10', moto: 'CB 500F', vendedor: 'Ana' },
            c3: { status: 'confirmada', data: '2026-09-12', moto: 'MT-03', vendedor: 'Beto', codigo: 'MR21002' },
            c4: { status: 'negada', data: '2026-09-15', moto: 'XRE 300', vendedor: 'Ana' },
            c5: { status: 'confirmada', data: '2026-09-20', moto: 'Fazer 250', vendedor: 'Beto' },
        };
        const itens = [{ data: '2026-09-10', moto: 'CB 500F', vendedor: 'Ana' }, { data: '2026-09-10', moto: 'CB 500F', vendedor: 'Ana' },
            { data: '2026-09-10', moto: 'CB 500F', vendedor: 'Ana' }, { data: '2026-09-15', moto: 'XRE 300', vendedor: 'Ana' },
            { data: '2026-09-20', moto: 'Fazer 250', vendedor: 'Beto' }];
        assert.deepEqual(Array.from(ctxSaude.conversasDasVendasSemCodigo(itens, registro)), ['c1', 'c2', null, null, 'c5']);
        assert.deepEqual(Array.from(ctxSaude.conversasDasVendasSemCodigo(itens, registro, id => id !== 'c5')), ['c1', 'c2', null, null, null],
            'conversa fora do painel não ganha botão');
    }

    // 11. Nome do vendedor para mostrar: sem cargo e, acima de 20 letras, primeiro e último nome (FS1-003, 2026-11-04)
    {
        const ctxNome = {};
        vm.createContext(ctxNome);
        vm.runInContext(['const NOME_CURTO_MAX = 20;', funcao('shortName')].join('\n'), ctxNome);
        const curto = ctxNome.shortName;
        assert.equal(curto('Rossimar Junio Kuramoto Nicolau'), 'Rossimar Nicolau');
        assert.equal(curto('Gleidson Moura Cassiano'), 'Gleidson Cassiano');
        assert.equal(curto('Ana Paula Souza'), 'Ana Paula Souza', 'nome curto fica inteiro');
        assert.equal(curto('Bruna Costa - Consultor de Vendas'), 'Bruna Costa');
        assert.equal(curto('Marcelo - Análise de Chats por IA'), 'Marcelo');
        assert.equal(curto('Maximiliano Bartholomeu'), 'Maximiliano Bartholomeu', 'dois nomes longos não perdem nenhum');
        assert.equal(curto(''), '—');
    }

    // 8. O formulário mostra o que vai ser gravado
    assert.equal(contexto.valorLidoTexto(''), '');
    assert.match(contexto.valorLidoTexto('33 mil'), /^Vai gravar R\$\s33\.000$/);
    assert.match(contexto.valorLidoTexto('47.9'), /^R\$\s47,90: baixo para uma moto/);
    assert.match(contexto.valorLidoTexto('-5000'), /^Valor não reconhecido/);

    // 9. Rede que oscilou no celular (bateria de 2026-11-04): a conexão ficava "offline" até a próxima consulta automática
    //    e salvar era recusado com a rede já de volta. Agora, antes de recusar, confere na hora.
    const pasta = path.dirname(process.argv[2]);
    const interfaceJs = fs.readFileSync(path.join(pasta, 'interface.js'), 'utf8');
    const trocas = [];
    let consultas = [];
    const ctx = { AbortSignal, estado: 'offline', fetch: null };
    vm.createContext(ctx);
    vm.runInContext(['var estadoConexao = "offline";', 'function definirConexao(e) { estadoConexao = e; trocas.push(e); }',
        funcao('pedirAPI'), funcao('sessaoTerminou'), funcao('exigirGravacaoDisponivel', interfaceJs),
        funcao('conferirConexaoAgora', interfaceJs)].join('\n'), Object.assign(ctx, { trocas }));
    const gravarCom = async (estado, r) => {
        vm.runInContext(`estadoConexao = ${JSON.stringify(estado)}`, ctx);
        trocas.length = 0;
        consultas = [];
        ctx.fetch = async (url, opcoes) => { consultas.push([url, opcoes]); if (r instanceof Error) throw r; return r; };
        try { await ctx.exigirGravacaoDisponivel(); return { ok: true }; } catch (erro) { return { erro }; }
    };
    let g = await gravarCom('offline', resposta(200, { usuario: 'ana' }));
    assert.equal(g.ok, true, 'a rede voltou: grava');
    assert.deepEqual(trocas, ['compartilhado']);
    assert.equal(consultas[0][0], '/api/eu');
    assert.equal(consultas[0][1].redirect, 'manual');
    g = await gravarCom('offline', new TypeError('Failed to fetch'));
    assert.match(g.erro.message, /^Sem conexão com o time/, 'ainda sem rede: recusa sem perder o que foi preenchido');
    assert.deepEqual(trocas, []);
    g = await gravarCom('offline', resposta(401));
    assert.match(g.erro.message, /^Sua sessão terminou/);
    assert.deepEqual(trocas, ['expirada']);
    g = await gravarCom('expirada', resposta(200, {}));
    assert.match(g.erro.message, /^Sua sessão terminou/, 'sessão encerrada não volta sozinha');
    assert.equal(consultas.length, 0);
    g = await gravarCom('compartilhado', resposta(200, {}));
    assert.equal(g.ok, true);
    assert.equal(consultas.length, 0, 'conectado: grava sem consultar antes');
    // Toda chamada espera a conferência: sem o await, a recusa virava promessa esquecida e a gravação seguia
    for (const [arquivo, texto] of [['app.js e telas', fonte], ['operacao.js', fs.readFileSync(path.join(pasta, 'operacao.js'), 'utf8')]]) {
        const chamadas = texto.match(/(?:await\s+)?exigirGravacaoDisponivel\(\)/g) || [];
        assert.ok(chamadas.length && chamadas.every(c => c.startsWith('await')), `${arquivo}: ${chamadas}`);
    }

    console.log('Gravação e valor da venda: sessão terminada reconhecida, "33 mil" vira R$ 33.000, menos de R$ 1.000 recusado, conexão conferida antes de recusar.');
})().catch(e => { console.error(e); process.exit(1); });
