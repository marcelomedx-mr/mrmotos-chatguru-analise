# Em andamento

Quadro de recados entre os agentes e o dono. Ao começar um trabalho que vai deixar arquivos alterados
sem commit, anote aqui: quem, desde quando, quais arquivos e o que falta. Ao terminar (commit feito ou
trabalho descartado), apague a sua linha.

Formato: `- AAAA-MM-DD · agente · arquivos · o que falta`

## Agora

- 2026-10-16 · (anotado pelo Claude, a confirmar) · Há alterações não commitadas em `dashboard/`,
  `servidor.py`, `estoque_central.py`, `operacao_local.py`, `scripts/03_analisar_conversas.py` e
  `tests/`. Não são do Claude; provavelmente são do Codex. Quem for o dono, substitua esta linha
  pela sua.
- 2026-10-16 · Claude, a pedido do dono · Os arquivos novos do Codex (páginas de teste da UX v2,
  `visoes.js`, `filtros-ativos.js`, `proveniencia.js` e seus testes) foram para `_obsoletos/`,
  no mesmo caminho relativo. Para retomar esse trabalho, mova-os de volta (`_obsoletos/LEIA-ME.md`).

## Pendências para decidir (dono)

- Prazo de guarda das conversas de clientes (LGPD): quanto tempo manter antes de apagar ou anonimizar.
- Passo de publicação entre o preview (8766) e a produção (8080), para que edições em `dashboard/`
  não apareçam para a equipe antes de prontas.
