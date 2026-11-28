// Fonte larga do CI aqui no Windows (2026-11-09). O Linux do GitHub não tem a Segoe UI e mede como a Verdana: o que
// quebra linha ou alarga a página só lá aparece aqui com este arquivo pré-carregado no Node dos testes de navegador:
//   $env:NODE_OPTIONS='--require ./tests/fonte_larga.js'; python -m pytest tests/test_sandbox_navegador.py -q --capture=no
// Troca a Segoe UI pela Verdana com @font-face local (o font-family calculado não muda, então a conferência
// "apple.css carregou" segue valendo; um `*{font-family:Verdana!important}` a derrubaria).
const pw = require(require.resolve('playwright', { paths: [process.cwd()] }));
const NOMES = ['Segoe UI Variable Text', 'Segoe UI Variable Display', 'Segoe UI', 'SF Pro Text', '-apple-system'];
const CSS = NOMES.map(n => `@font-face{font-family:'${n}';src:local('Verdana');font-weight:100 550}`
    + `@font-face{font-family:'${n}';src:local('Verdana Bold');font-weight:551 900}`).join('');
const INJETAR = `(() => { const por = () => { const s = document.createElement('style'); s.textContent = ${JSON.stringify(CSS)};
  (document.head || document.documentElement).appendChild(s); };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', por); else por(); })()`;
const lancar = pw.chromium.launch.bind(pw.chromium);
pw.chromium.launch = async (...a) => {
    const browser = await lancar(...a);
    const novoContexto = browser.newContext.bind(browser);   // browser.newPage também passa por aqui
    browser.newContext = async (...b) => { const c = await novoContexto(...b); await c.addInitScript(INJETAR); return c; };
    return browser;
};
