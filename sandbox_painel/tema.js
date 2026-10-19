// Aplica o tema (claro/escuro) antes de a página desenhar, para não piscar. Sem escolha salva,
// segue o sistema. Arquivo separado porque a política de segurança do servidor não aceita script embutido.
(function () {
    var salvo = null;
    try { salvo = localStorage.getItem('mrmotos.tema'); } catch (e) { /* navegador sem armazenamento */ }
    var claro = salvo ? salvo === 'light' : (window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches);
    document.documentElement.dataset.theme = claro ? 'light' : 'dark';
})();
