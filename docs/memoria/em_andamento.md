# Em andamento

Quadro de recados entre os agentes e o dono. Ao começar um trabalho que vai deixar arquivos alterados
sem commit, anote aqui: quem, desde quando, quais arquivos e o que falta. Ao terminar (commit feito ou
trabalho descartado), apague a sua linha.

Formato: `- AAAA-MM-DD · agente · arquivos · o que falta`

## Agora

- 2026-10-16 · (anotado pelo Claude, a confirmar) · Há alterações não commitadas em `dashboard/`,
  `servidor.py`, `estoque_central.py`, `operacao_local.py`, `scripts/03_analisar_conversas.py` e
  `tests/`, além de arquivos novos de teste em `dashboard/` (`index_teste.html`, `preview_ux_v2.html`,
  `style_teste.css`, `ux_v2_teste.js`). Não são do Claude; provavelmente são do Codex. Quem for o
  dono, substitua esta linha pela sua.

## Pendências para decidir (dono)

- Prazo de guarda das conversas de clientes (LGPD): quanto tempo manter antes de apagar ou anonimizar.
- Passo de publicação entre o preview (8766) e a produção (8080), para que edições em `dashboard/`
  não apareçam para a equipe antes de prontas.
