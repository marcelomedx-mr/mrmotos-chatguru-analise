// Esqueleto do visual Apple: barra de abas do celular, menu lateral sempre aberto no computador
// e o fio da barra do topo que só aparece depois de rolar. Não muda nenhuma regra do painel:
// cada item da barra de abas só clica no botão correspondente do menu lateral.
(function () {
    'use strict';

    function iniciar() {
        var corpo = document.body;
        var barra = document.getElementById('tabbar');
        var itens = barra ? Array.prototype.slice.call(barra.querySelectorAll('.tabbar-item')) : [];

        itens.forEach(function (item) {
            item.addEventListener('click', function () {
                var destino = item.dataset.tabbar;
                if (destino === 'mais') { document.getElementById('btnMenu').click(); return; }
                var aba = document.getElementById('tab-' + destino);
                if (aba) aba.click();
                window.scrollTo(0, 0);
            });
        });

        // Item ativo da barra de abas acompanha a tela aberta; telas fora da barra acendem "Mais"
        function marcarAtivo() {
            var ativa = document.querySelector('.nav-tab.active');
            var nome = ativa ? ativa.dataset.tab : 'overview';
            var naBarra = itens.some(function (i) { return i.dataset.tabbar === nome; });
            itens.forEach(function (i) {
                var acesa = naBarra ? i.dataset.tabbar === nome : i.dataset.tabbar === 'mais';
                i.classList.toggle('active', acesa);
                if (acesa) i.setAttribute('aria-current', 'page'); else i.removeAttribute('aria-current');
            });
        }

        // Contador de clientes quentes: o mesmo número do menu lateral
        var contador = document.getElementById('tabCountOpp');
        var selo = document.getElementById('tabbarBadgeOpp');
        function copiarContador() {
            if (!contador || !selo) return;
            var n = contador.textContent.trim();
            selo.textContent = n;
            selo.hidden = !n;
        }

        var nav = document.querySelector('.nav-tabs');
        if (nav && window.MutationObserver) {
            new MutationObserver(marcarAtivo).observe(nav, { subtree: true, attributes: true, attributeFilter: ['class'] });
        }
        if (contador && window.MutationObserver) {
            new MutationObserver(copiarContador).observe(contador, { childList: true, characterData: true, subtree: true });
        }
        // Janela estreita mostra só o ponto da conexão: o texto vai para a dica do ponto
        var estado = document.getElementById('connectionState');
        var faixa = document.querySelector('.operation-strip');
        function copiarEstado() { if (estado && faixa) faixa.title = estado.textContent.trim(); }
        if (estado && window.MutationObserver) {
            new MutationObserver(copiarEstado).observe(estado, { childList: true, characterData: true, subtree: true });
        }

        marcarAtivo();
        copiarContador();
        copiarEstado();

        // Origem e validade dos dados num balão que abre pelo ponto da conexão (pedido do dono em 2026-10-21).
        // Na página fica só o aviso de dados desatualizados; o resto aparece ao clicar no ponto.
        var meta = document.querySelector('.page-meta');
        var ponto = faixa && faixa.querySelector('.status-dot');
        if (meta && ponto && estado) {
            meta.id = meta.id || 'pageMeta';
            meta.setAttribute('role', 'dialog');
            meta.setAttribute('aria-label', 'Sobre os dados');
            var botao = document.createElement('button');
            botao.type = 'button';
            botao.className = 'status-botao';
            botao.setAttribute('aria-expanded', 'false');
            botao.setAttribute('aria-controls', meta.id);
            botao.title = 'Sobre os dados';
            faixa.insertBefore(botao, ponto);
            botao.appendChild(ponto);
            botao.appendChild(estado);
            var fecharMeta = function () {
                meta.classList.remove('aberta');
                meta.style.top = meta.style.right = '';
                botao.setAttribute('aria-expanded', 'false');
            };
            botao.addEventListener('click', function (e) {
                e.stopPropagation();
                if (meta.classList.contains('aberta')) return fecharMeta();
                var r = botao.getBoundingClientRect();
                meta.style.top = Math.round(r.bottom + 8) + 'px';
                meta.style.right = Math.max(16, Math.round(window.innerWidth - r.right - 8)) + 'px';
                meta.classList.add('aberta');
                botao.setAttribute('aria-expanded', 'true');
            });
            document.addEventListener('click', function (e) { if (meta.classList.contains('aberta') && !meta.contains(e.target)) fecharMeta(); });
            document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && meta.classList.contains('aberta')) { fecharMeta(); botao.focus(); } });
            window.addEventListener('resize', fecharMeta);
            window.addEventListener('scroll', function () { if (meta.classList.contains('aberta')) fecharMeta(); }, { passive: true });
        }

        // Barra do navegador (theme-color) na cor do fundo do tema em uso. As duas metas do index.html seguem o tema do
        // sistema; quem escolheu o tema à mão (data-theme no html, botão do tema) ficava com a barra do outro tema
        function pintarBarraDoNavegador() {
            var raiz = getComputedStyle(document.documentElement).getPropertyValue('--canvas').trim();
            var cor = /^#[0-9a-f]{6}$/i.test(raiz) ? raiz.toLowerCase() : null;
            if (!cor) {
                var m = getComputedStyle(corpo).backgroundColor.match(/\d+(\.\d+)?/g);
                if (!m) return;
                cor = '#' + m.slice(0, 3).map(function (n) { return ('0' + (Math.round(+n)).toString(16)).slice(-2); }).join('');
            }
            Array.prototype.forEach.call(document.querySelectorAll('meta[name="theme-color"]'), function (meta) {
                if (meta.content !== cor) meta.content = cor;
            });
        }
        if (window.MutationObserver) {
            new MutationObserver(pintarBarraDoNavegador).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
        }
        pintarBarraDoNavegador();

        // Barra do topo: transparente no alto da página, com fio e fundo sólido depois de rolar (padrão iOS/macOS)
        var rolou = false;
        function aoRolar() {
            var agora = window.scrollY > 4;
            if (agora !== rolou) { rolou = agora; corpo.classList.toggle('rolou', agora); }
        }
        window.addEventListener('scroll', aoRolar, { passive: true });
        aoRolar();
    }

    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar);
    else iniciar();
})();
