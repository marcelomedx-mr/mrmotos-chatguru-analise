// Aplica o tema (claro/escuro) antes de a página desenhar, para não piscar. Sem escolha salva,
// segue o sistema. Arquivo separado porque a política de segurança do servidor não aceita script embutido.
(function () {
    var salvo = null;
    try { salvo = localStorage.getItem('mrmotos.tema'); } catch (e) { /* navegador sem armazenamento */ }
    var claro = salvo ? salvo === 'light' : (window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches);
    document.documentElement.dataset.theme = claro ? 'light' : 'dark';
})();

// Arquivo da página que não carregou (o proxy do Tailscale chegou a devolver 502 quando muitos pedidos chegavam
// juntos, 2026-10-23): sem um dos scripts, o painel ficava parado em "Carregando os dados" até a pessoa recarregar.
// Este é o primeiro script da página, então percebe a falha dos outros: recarrega sozinho uma vez e, se falhar de
// novo, troca o "Carregando" por um aviso com "Tentar de novo".
(function () {
    var CHAVE = 'mrmotos.recargaAutomatica';
    var falhou = false;
    var tentativas = function () { try { return Number(sessionStorage.getItem(CHAVE) || 0); } catch (e) { return 1; } };
    var marcar = function (n) { try { if (n) sessionStorage.setItem(CHAVE, String(n)); else sessionStorage.removeItem(CHAVE); } catch (e) { /* sem armazenamento */ } };

    function avisar() {
        var caixa = document.getElementById('carregandoDados');
        if (!caixa) return;
        caixa.textContent = 'Não foi possível carregar o painel (a conexão falhou). ';
        caixa.classList.add('carregando-falhou');
        var botao = document.createElement('button');
        botao.type = 'button';
        botao.className = 'btn-link';
        botao.textContent = 'Tentar de novo';
        botao.addEventListener('click', function () { marcar(0); location.reload(); });
        caixa.appendChild(botao);
    }

    window.addEventListener('error', function (e) {
        var el = e.target;
        if (falhou || !el || el === window || (el.tagName !== 'SCRIPT' && el.tagName !== 'LINK')) return;
        if (el.tagName === 'LINK' && el.rel !== 'stylesheet') return;
        if (!/^https?:/.test(location.protocol)) return;   // aberto como arquivo: não há servidor para tentar de novo
        falhou = true;
        if (tentativas() < 1) {
            marcar(tentativas() + 1);
            setTimeout(function () { location.reload(); }, 600);
            return;
        }
        if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', avisar);
        else avisar();
    }, true);

    // Página inteira carregada sem falha: a próxima falha ganha de novo uma recarga automática
    window.addEventListener('load', function () { if (!falhou) marcar(0); });
})();

// Menu lateral recolhido desde o primeiro desenho (spec 019 C): o initShell (interface.js) só roda depois dos dados
// (~2 MB) e, até lá, o menu aparecia aberto e a tela "pulava" ao recolher; o esqueleto de carregamento ficava mais
// estreito que os cartões de verdade. Mesma regra do initShell: sem escolha salva, recolhido.
(function () {
    var recolhido = true;
    try { recolhido = localStorage.getItem('mrmotos.menuRecolhido') !== '0'; } catch (e) { /* sem armazenamento */ }
    if (!recolhido) return;
    var aplicar = function () { if (!document.body) return false; document.body.classList.add('menu-recolhido'); return true; };
    if (aplicar() || !window.MutationObserver) return;
    var vigia = new MutationObserver(function () { if (aplicar()) vigia.disconnect(); });
    vigia.observe(document.documentElement, { childList: true });
})();
