# Em andamento

Quadro de recados entre os agentes e o dono. Ao começar um trabalho que vai deixar arquivos alterados
sem commit, anote aqui: quem, desde quando, quais arquivos e o que falta. Ao terminar (commit feito ou
trabalho descartado), apague a sua linha.

Formato: `- AAAA-MM-DD · agente · arquivos · o que falta`

## Agora

- 2026-10-16 · Claude · `servidor.py` · correção das pistas 1 a 3 da auditoria de segurança já
  commitada; a produção (8080) só passa a usá-la depois que o dono reiniciar o servidor. Apagar esta
  linha depois do reinício.

O teste de nova interface (UX v2, páginas `*_teste` e `preview_ux_v2`) foi descartado pelo dono em
2026-10-16 e está em `_obsoletos/dashboard/` e `_obsoletos/tests/`. Não retomar sem o dono pedir.

O patch `_obsoletos/codex-descartado/alteracoes-codex-2026-10-16.patch` tinha, misturados, os ajustes
de 14 e 15/10 do dono (já restaurados em 2026-10-16) e alterações mais antigas sem commit que **não**
foram restauradas: movimentação do RevendaMais × vendas e devoluções na Visão Geral (`estoque.js`,
`estoque_central.py` e parte do `app.js`), regras de metas e vendedores para gerente, abertura da fila
do gerente, e pequenos ajustes em `operacao_local.py` e no `03`. Ficam guardadas até o dono decidir.

## Pendências para decidir (dono)

- Prazo de guarda das conversas de clientes (LGPD): quanto tempo manter antes de apagar ou anonimizar.
- Passo de publicação entre o preview (8766) e a produção (8080), para que edições em `dashboard/`
  não apareçam para a equipe antes de prontas.
