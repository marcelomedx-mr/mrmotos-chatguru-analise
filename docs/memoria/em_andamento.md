# Em andamento

Quadro de recados entre os agentes e o dono. Ao começar um trabalho que vai deixar arquivos alterados
sem commit, anote aqui: quem, desde quando, quais arquivos e o que falta. Ao terminar (commit feito ou
trabalho descartado), apague a sua linha.

Formato: `- AAAA-MM-DD · agente · arquivos · o que falta`

## Agora

- 2026-11-01 · Claude (agente "estoque") · branch `estoque-historico` no worktree `../_trabalho/painel-estoque-historico` · Histórico do estoque lido do Dossiê atrás de `MRMOTOS_ESTOQUE_HISTORICO_FONTE=dossie` (`estoque_central.py`, `00b_estoque.py`, `vigiar.py`, `servidor.py`). Sem commit; espera o "pode" do dono. Relatório: `../specs/012-dados-unificados/estoque-um-leitor.md`.

- 2026-10-18 · Antigravity · `sandbox_painel/`, `servidor_sandbox.py` (porta 8767), `tests/regras_painel_v2.js` · Redesign SaaS em andamento (uma aba por vez). Concluídas com testes puros, Bento Grid 12 col, Command Deck executivo e responsividade mobile (375x812 sem overflow): Visão Geral, Fila do Dia/Kanban, Atendimento/Vendedores e Motos/Produtos. Próxima aba: Funil & Gargalos (`#content-bottlenecks`). Produção (8080) intacta. Backup em `_obsoletos/sandbox_painel_2026-10-17/`.
- 2026-10-21 · Claude (teste visual Apple) · `sandbox_hig/` (porta 8769) e o preview `sandbox-hig` ficaram superados: o visual foi para o `sandbox_painel`. Falta: dono autorizar apagar a pasta, a linha do `.gitignore` e o preview.

O teste de nova interface (UX v2, páginas `*_teste` e `preview_ux_v2`) foi descartado pelo dono em
2026-10-16 e está em `_obsoletos/dashboard/` e `_obsoletos/tests/`. Não retomar sem o dono pedir.

O patch `_obsoletos/codex-descartado/alteracoes-codex-2026-10-16.patch` foi todo restaurado em
2026-10-16, a pedido do dono (ajustes de 14 e 15/10, movimentação do RevendaMais, regras de gerente e
contagem da conta "Análise de Chats por IA" como atendente). Fica só como registro.

## Pendências para decidir (dono)

- Prazo de guarda das conversas de clientes (LGPD): quanto tempo manter antes de apagar ou anonimizar.
