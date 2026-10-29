# Em andamento

Quadro de recados entre os agentes e o dono. Ao começar um trabalho que vai deixar arquivos alterados
sem commit, anote aqui: quem, desde quando, quais arquivos e o que falta. Ao terminar (commit feito ou
trabalho descartado), apague a sua linha.

Formato: `- AAAA-MM-DD · agente · arquivos · o que falta`

## Agora

- 2026-10-18 · Antigravity · `sandbox_painel/`, `servidor_sandbox.py` (porta 8767), `tests/regras_painel_v2.js` · Redesign SaaS em andamento (uma aba por vez). Concluídas com testes puros, Bento Grid 12 col, Command Deck executivo e responsividade mobile (375x812 sem overflow): Visão Geral, Fila do Dia/Kanban, Atendimento/Vendedores e Motos/Produtos. Próxima aba: Funil & Gargalos (`#content-bottlenecks`). Produção (8080) intacta. Backup em `_obsoletos/sandbox_painel_2026-10-17/`.
- 2026-10-28 · Claude (Instagram com um leitor só, specs/008 T12) · `instagram_estoque.py`, `tests/test_instagram_estoque.py`, `servidor_sandbox.py` (rota `/api/instagram-estoque`), `sandbox_painel/estoque.js`, `index.html` (ícone `camera`, 1 filtro e 1 ordenação), `tests/sandbox_verificacoes.js` (8c), `sandbox_painel/style.css` (bloco do card e da ficha), `tests/card_estoque.js` + `tests/test_card_estoque.py`, `docs/memoria/decisoes.md` (card e ficha de 28/10) · Instagram nos cards da aba Estoque do sandbox (posts, soma das visualizações, último post, selo "sem post"/"nunca postada" com 14+ dias), lido do ig-intel (`GET /api/stock/vehicles`) pelo código da moto; o card redesenhado a pedido do dono em 28/10 (um selo só, quadro de números, fileira de botões com "Baixar PDF" direto); e a ficha da moto no painel lateral (clique no card; "Posts (N)" abre nos posts, com o de maior alcance marcado), com 2 rotas novas no sandbox (`/api/instagram-estoque/<código>/posts` e `/capa/<id>`). Commitado em 28/10 na `redesign/painel-saas`, a pedido do dono, sem push. Token `painel` criado e guardado em `MRMOTOS_IGINTEL_TOKEN_PAINEL` (28/10); leitura real conferida. Falta: as 3 rotas no `servidor.py` e a publicação, só quando o dono pedir.
- 2026-10-21 · Claude (teste visual Apple) · `sandbox_hig/` (porta 8769) e o preview `sandbox-hig` ficaram superados: o visual foi para o `sandbox_painel`. Falta: dono autorizar apagar a pasta, a linha do `.gitignore` e o preview.

O teste de nova interface (UX v2, páginas `*_teste` e `preview_ux_v2`) foi descartado pelo dono em
2026-10-16 e está em `_obsoletos/dashboard/` e `_obsoletos/tests/`. Não retomar sem o dono pedir.

O patch `_obsoletos/codex-descartado/alteracoes-codex-2026-10-16.patch` foi todo restaurado em
2026-10-16, a pedido do dono (ajustes de 14 e 15/10, movimentação do RevendaMais, regras de gerente e
contagem da conta "Análise de Chats por IA" como atendente). Fica só como registro.

## Pendências para decidir (dono)

- Prazo de guarda das conversas de clientes (LGPD): quanto tempo manter antes de apagar ou anonimizar.
