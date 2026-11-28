// Card da aba Estoque (pedido do dono, 2026-10-28): número curto no quadro, um selo só na foto (o mais urgente),
// "nunca postada" para quem nunca teve post e o nome do PDF baixado direto.
// Rodar com: node tests/card_estoque.js sandbox_painel/estoque.js
const assert = require('assert/strict');
const fs = require('fs');
const vm = require('vm');

const contexto = {
    Array, Object, Set, Map, Number, String, Boolean, Math, Date, JSON, isFinite, decodeURIComponent, encodeURIComponent,
    document: { addEventListener() {} },
    location: { protocol: 'file:' },
    fmt: n => (n == null ? '—' : n.toLocaleString('pt-BR')),
    esc: s => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'),
    ic: nome => `[${nome}]`,
    formatDia: d => d,
    formatDate: d => d,
    // do app.js: aqui cada moto do teste diz se chegou ou está parada
    chegouAgora: it => !!it._chegou,
    motoParada: it => !!it._parada,
    // do app.js, para a ficha da moto
    D: {},
    estoqueAoVivo: false,
    reducaoPreco: () => 0,
    historicoPrecos: () => '',
    tempoNaLojaTexto: () => '10 dias',
    idadeTexto: () => '10 dias',
    diasNoSite: () => 10,
};
contexto.window = contexto;
vm.createContext(contexto);
vm.runInContext(fs.readFileSync(process.argv[2], 'utf8'), contexto);
const instagram = motos => vm.runInContext(`INSTAGRAM_ESTOQUE = ${JSON.stringify({ motos, por_anuncio: {} })}`, contexto);

// 1. Número curto: até 9.999 inteiro; depois "mil" com uma casa (sem ",0"); de 100 mil em diante sem casa; milhão "mi"
{
    const c = contexto.numeroCurto;
    assert.equal(c(0), '0');
    assert.equal(c(9876), '9.876');
    assert.equal(c(10000), '10 mil');
    assert.equal(c(48480), '48,5 mil');
    assert.equal(c(89653), '89,7 mil');
    assert.equal(c(123456), '123 mil');
    assert.equal(c(999999), '1 mi');
    assert.equal(c(1250000), '1,3 mi');
    assert.equal(c(null), '');
}

// 2. Um selo só na foto: o mais urgente, com "+N" e todos os avisos no título
{
    instagram({ MR21001: { posts: 0, dias_sem_post: 20 } });
    const it = { codigo: 'MR21001', conferida: false, _chegou: true };
    assert.deepEqual(Array.from(contexto.avisosDaMoto(it), a => a.texto), ['confirmar no site', 'nunca postada', 'chegou']);
    const selo = contexto.seloDaFoto(it);
    assert.equal((selo.match(/class="tag-mini/g) || []).length, 1, 'só um selo na foto');
    assert.match(selo, /confirmar no site <span class="estoque-selo-mais">\+2<\/span>/);
    assert.match(selo, /title="confirmar no site: [^"]*\nnunca postada: [^"]*\nchegou: [^"]*"/);
    assert.equal(contexto.seloDaFoto({ codigo: 'MR29999' }), '', 'moto sem aviso fica sem selo');
}

// 3. Instagram: quem nunca teve post é "nunca postada" (não "sem post há 31d"); quem teve, "sem post há Nd";
//    nos primeiros 14 dias no estoque, nenhum selo
{
    instagram({
        MR21002: { posts: 0, dias_sem_post: 31 },
        MR21003: { posts: 3, views: 48480, dias_sem_post: 24, melhor_post: 'https://www.instagram.com/p/abc/' },
        MR21004: { posts: 0, dias_sem_post: 5 },
        MR21005: { posts: 2, views: 900, dias_sem_post: 3, melhor_post: 'https://exemplo.com/p/x' },
    });
    const texto = codigo => Array.from(contexto.avisosDaMoto({ codigo }), a => a.texto);
    assert.deepEqual(texto('MR21002'), ['nunca postada']);
    assert.deepEqual(texto('MR21003'), ['sem post há 24d']);
    assert.deepEqual(texto('MR21004'), []);

    const nunca = contexto.colunaInstagram({ codigo: 'MR21002' });
    assert.match(nunca, /<strong>sem post<\/strong>/);
    assert.match(nunca, /vale postar/);
    assert.match(nunca, /estoque-quadro-alerta/);
    const nova = contexto.colunaInstagram({ codigo: 'MR21004' });
    assert.doesNotMatch(nova, /estoque-quadro-alerta/, 'moto recém-chegada sem post não fica em alerta');
    assert.doesNotMatch(nova, /vale postar|no estoque<\/span>/, 'sem contagem de dias no card: ela fica no título');
    assert.match(nova, /title="[^"]*5 dias no estoque/);

    const comPosts = contexto.colunaInstagram({ codigo: 'MR21003' });
    assert.match(comPosts, /<strong>48,5 mil<\/strong> visualizações/);
    assert.match(comPosts, /em 3 posts/, 'a soma é de todos os posts da moto');
    assert.match(comPosts, /último há 24 dias/);
    assert.match(comPosts, /48\.480 visualizações somadas/, 'o número inteiro fica no título');
    assert.equal(contexto.colunaInstagram({ codigo: 'MR29999' }), '', 'moto que o ig-intel não conhece fica sem a coluna');

    // "Posts (N)" no card abre a ficha na parte do Instagram; sem post (ou sem anúncio) não há botão
    const url = 'https://mrmotos.com.br/motos/honda-cb-500x/';
    const botao = contexto.botaoPostsCard({ codigo: 'MR21003', url });
    assert.match(botao, /data-est-acao="posts"/);
    assert.match(botao, new RegExp(`data-url="${url}"`));
    assert.match(botao, /Posts \(3\)<\/button>/);
    assert.equal(contexto.botaoPostsCard({ codigo: 'MR21002', url }), '', 'moto sem post fica sem o botão');
    assert.equal(contexto.botaoPostsCard({ codigo: 'MR21003' }), '', 'sem anúncio não há como achar a moto');
}

// 4. PDF baixado direto: endereço sem ?abrir=1 (o servidor manda como anexo) e o nome que o servidor deu
{
    assert.equal(contexto.linkBaixarPdf({ slug: 'yamaha-mt-07-2023' }), '/api/dossie/yamaha-mt-07-2023/pdf');
    assert.equal(contexto.nomeDoPdf(`attachment; filename="Dossie MT-07.pdf"; filename*=UTF-8''Dossi%C3%AA%20MT-07.pdf`), 'Dossiê MT-07.pdf');
    assert.equal(contexto.nomeDoPdf('attachment; filename="Dossie MT-07.pdf"'), 'Dossie MT-07.pdf');
    assert.equal(contexto.nomeDoPdf(null), '');
}

// 5. Ficha da moto: todos os posts, do mais novo ao mais antigo, com o de maior alcance marcado "mais visto"
{
    assert.equal(contexto.vezesONormal(2.27), '2,3× o normal');
    assert.equal(contexto.vezesONormal(1), '1,0× o normal');
    const lista = contexto.listaPostsFicha({ posts: [
        { id: 31, link: 'https://www.instagram.com/p/C1/', tipo: 'carousel', dia: '2026-10-25', views: 9000, alcance: 14619,
          lift: 2.27, lift_idade: 'D7', provisorio: false, capa: '/api/instagram-estoque/capa/31', mais_visto: true },
        { id: 30, link: 'https://www.instagram.com/reel/R1/', tipo: 'reel', dia: '2026-10-20', views: 18869, alcance: 11000,
          lift: 1.34, lift_idade: 'D3', provisorio: true, capa: 'https://outro.site/x.jpg', mais_visto: false },
        { id: 29, link: 'javascript:alert(1)', tipo: null, dia: null, views: null, alcance: null, lift: null, capa: null, mais_visto: false },
    ] });
    const itens = lista.split('<li>').slice(1);
    assert.equal(itens.length, 3);
    assert.equal((lista.match(/mais visto<\/span>/g) || []).length, 1, 'um "mais visto" só');
    assert.match(itens[0], /ficha-post-destaque/);
    assert.match(itens[0], /<strong>Carrossel<\/strong> · 2026-10-25 <span class="tag-mini ficha-post-mais-visto">mais visto/);
    assert.match(itens[0], /9\.000 visualizações · 14,6 mil de alcance/);
    assert.match(itens[0], /2,3× o normal<\/span>/);
    assert.match(itens[0], /<img class="ficha-post-capa" src="\/api\/instagram-estoque\/capa\/31"/);
    assert.match(itens[0], /href="https:\/\/www\.instagram\.com\/p\/C1\/" target="_blank" rel="noopener"/);
    assert.match(itens[1], /<strong>Reels<\/strong>/);
    assert.match(itens[1], /1,3× o normal · ainda subindo/);
    assert.doesNotMatch(itens[1], /outro\.site/, 'capa só pelo servidor do painel');
    assert.match(itens[2], /^<div class="ficha-post"/, 'link fora do Instagram não vira link');
    assert.doesNotMatch(itens[2], /javascript:/);
    assert.match(itens[2], /sem números ainda/);
    assert.match(contexto.listaPostsFicha({ posts: [] }), /ainda não tem post no Instagram da loja/);   // sem o nome técnico (spec 019 C)
}

// 6. Ficha da moto: avisos por escrito, dossiê com os botões, procura e a parte do Instagram (onde "Posts" abre)
{
    instagram({ MR21006: { posts: 3, views: 48480, alcance: 30100, dias_sem_post: 2 }, MR21007: { posts: 0, dias_sem_post: 31 } });
    contexto.estoqueAoVivo = true;
    const it = { codigo: 'MR21006', url: 'https://mrmotos.com.br/motos/x/', slug: 'x', nome: 'Honda X', conferida: false, preco: 30000,
        dossie: { estado: 'aprovado', mensagem: 'Olá!', preco: 31000 } };
    const ficha = contexto.fichaMotoHtml(it);
    assert.match(ficha, /id="fichaAvisos"[\s\S]*confirmar no site<\/span> <span>Não apareceu na leitura mais recente do site/);
    assert.match(ficha, /id="fichaDossie"[\s\S]*data-ficha-acao="pdf"[\s\S]*data-ficha-acao="copiar"/);
    assert.match(ficha, /O dossiê traz R\$ 31\.000 e o site, R\$ 30\.000/);
    assert.match(ficha, /id="fichaProcura"[\s\S]*Sem interessados no filtro[\s\S]*Anúncio no site/);
    assert.doesNotMatch(ficha, /data-ficha-acao="compradores"/, 'sem interessados não há o que abrir');
    assert.match(ficha, /id="fichaInstagram"[\s\S]*3 posts · 48\.480 visualizações somadas · alcance somado de 30\.100 · último há 2 dias/);
    assert.match(ficha, /id="fichaPosts"[^>]*><p class="ficha-nota">Carregando os posts…/);
    contexto.estoqueAoVivo = false;
    assert.doesNotMatch(contexto.fichaMotoHtml(it), /data-ficha-acao="pdf"/, 'sem o servidor do painel não há PDF');
    const nunca = contexto.fichaMotoHtml({ codigo: 'MR21007', url: 'https://mrmotos.com.br/motos/y/', nome: 'Y' });
    assert.match(nunca, /Nenhum post ainda: 31 dias no estoque, vale postar\./);
    assert.doesNotMatch(nunca, /fichaPosts/);
    assert.doesNotMatch(nunca, /fichaDossie/, 'sem dossiê e sem painel do Dossiê, sem a parte');
}

// 7. A busca do estoque acha a moto pelo código (MR21001), além de modelo, marca e cor (bateria de usabilidade, 2026-11-04)
{
    assert.match(contexto.textoDeBuscaDaMoto({ nome: 'Honda CB 500', marca: 'HONDA', cor: 'Preta', codigo: 'MR21116' }), /MR21116/);
    assert.doesNotMatch(contexto.textoDeBuscaDaMoto({ nome: 'Honda CB 500' }), /undefined/);
}

// 8. Leitura do site ou do Instagram que falha: "não consegui consultar às HH:MM", nunca zero (DADOS.md). O servidor
//    responde {lido_em: null, motos: {}} quando nunca conseguiu ler: antes, todo card mostrava 0 visitas
{
    const url = 'https://mrmotos.com.br/motos/honda-x/';
    vm.runInContext(`VISITAS_SITE = ${JSON.stringify({ lido_em: null, motos: {}, erro: 'leitura do site falhou (URLError)' })}`, contexto);
    assert.equal(contexto.visitasDa({ url }), null, 'sem leitura, sem número');
    vm.runInContext(`VISITAS_SITE = ${JSON.stringify({ lido_em: '2026-11-04T09:00', motos: {} })}`, contexto);
    assert.equal(contexto.visitasDa({ url }).visitas7d, 0, 'numa leitura que valeu, anúncio sem registro tem 0 visitas');
    vm.runInContext('VISITAS_SITE = null', contexto);

    const falha = new Date(2026, 10, 4, 14, 5);
    const fonte = contexto.textoDaFonte;
    assert.equal(fonte('visitas do site', { lido_em: null, motos: {} }, falha, 'simuladas'), 'visitas do site: não consegui consultar às 14:05');
    assert.equal(fonte('visitas do site', null, falha, 'simuladas'), 'visitas do site: não consegui consultar às 14:05');
    assert.equal(fonte('Instagram', { lido_em: '2026-11-04T09:00' }, falha, 'simulado'),
        'Instagram de 2026-11-04T09:00 (não consegui consultar às 14:05)', 'vale a leitura anterior, com a hora da falha');
    assert.equal(fonte('Instagram', { lido_em: '2026-11-04T09:00', sintetico: true }, null, 'simulado'), 'Instagram de 2026-11-04T09:00 (simulado)');
    assert.equal(fonte('Instagram', null, null, 'simulado'), '', 'sem consulta ainda, nada no rodapé');
}

// 9. Marca no filtro: sigla em maiúsculas e palavras com a 1ª maiúscula, também depois de hífen (FS3-004, 2026-11-04)
{
    const m = contexto.nomeDaMarca;
    assert.equal(m('BMW'), 'BMW');
    assert.equal(m('ktm'), 'KTM');
    assert.equal(m('ROYAL ENFIELD'), 'Royal Enfield');
    assert.equal(m('HARLEY-DAVIDSON'), 'Harley-Davidson');
    assert.equal(m('MV AGUSTA'), 'MV Agusta');
    assert.equal(m('HONDA'), 'Honda');
    assert.equal(m(''), '');
}

// 10. Os botões de conversa do Estoque dizem onde ela está (ChatGuru ou SellFlux): cliente do Instagram abria o SellFlux
//     com o rótulo "ChatGuru" fixo (FS3-002, 2026-11-04)
assert.doesNotMatch(fs.readFileSync(process.argv[2], 'utf8'), /\} ChatGuru<\/a>/, 'rótulo "ChatGuru" fixo num botão de conversa');

// 11. "Buscam parecida" no card e na ficha conta todos os clientes da mesma categoria e faixa de orçamento; só a lista
//     do Radar fica nos 5 mais recentes. Antes, o card e a ficha mostravam no máximo "5" (bug de 2026-11-08)
{
    contexto.diasAtePublicar = () => null;   // do app.js
    const lista = Array.from({ length: 12 }, (_, i) => ({ id: 'p' + (i + 1), categoria: 'Street', tipo_negocio: 'compra',
        _estoque: [], _diasParado: 10, ultima_msg_iso: `2026-11-${String(i + 1).padStart(2, '0')}T10:00` }));
    lista.push({ id: 'outra', categoria: 'Trail', tipo_negocio: 'compra', _estoque: [], _diasParado: 10, ultima_msg_iso: '2026-11-20T10:00' });
    vm.runInContext('estLinhas = ' + JSON.stringify(lista), contexto);
    const it = { url: 'https://mrmotos.com.br/motos/u1/', nome: 'X', preco: 15000, _categoria: 'Street' };
    assert.match(contexto.cardMotoEstoque(it), /<strong>12<\/strong> buscam parecida/);
    assert.match(contexto.parteProcuraFicha(it), /<strong>12<\/strong> clientes buscam moto parecida/);
    const grupos = contexto.clustersCompradoresMoto(it);
    assert.equal(grupos.totalCategoria, 12);
    assert.deepEqual(Array.from(grupos.matchCategoria, c => c.id), ['p12', 'p11', 'p10', 'p9', 'p8'], 'o Radar segue com os 5 mais recentes');
    vm.runInContext('estLinhas = []', contexto);
}

console.log('Card do estoque: número curto, um selo só na foto, nunca postada, nome do PDF, botão Posts, ficha da moto, busca pelo código, leitura que falha, marca e rótulo da conversa verificados.');
