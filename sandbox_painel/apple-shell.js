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
