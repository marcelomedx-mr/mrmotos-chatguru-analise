# Em andamento

Quadro de recados entre os agentes e o dono. Ao começar um trabalho que vai deixar arquivos alterados
sem commit, anote aqui: quem, desde quando, quais arquivos e o que falta. Ao terminar (commit feito ou
trabalho descartado), apague a sua linha.

Formato: `- AAAA-MM-DD · agente · arquivos · o que falta`

## Agora

Conferido no git em 2026-11-08 (`git branch --no-merged redesign/painel-saas`): o trabalho das linhas antigas (spec 016,
visões do dia, respostas do Zernio, histórico do estoque pelo Dossiê, segurança, LGPD, SellFlux, procura no site,
celular e etapa 5 do Gestor) já está na `redesign/painel-saas`. O que elas deixaram para o dono está nas pendências.

### Rodada do time de agentes (07 e 08/11): junta, publicada e no ar em 08/11 04:06

`integracao/2026-11-08` entrou na `redesign/painel-saas` por fast-forward (6b38bdb), com `time/testes`, `time/revisao`,
`time/bugs-python` (só o 83d9352), `time/bugs-js`, `time/prompt`, `time/vendas`, `time/gamificacao`,
`time/organizacao` e `time/docs`. Dados copiados para `dados/`: `revisao_classificacao.json` (524 vereditos),
`vendas_ligadas.json` (21 ligações) e `vendas_rm_variantes.json`. `uso_tokens.jsonl` limpo (887 linhas de teste; cópia
`uso_tokens.jsonl.antes-limpeza-20261108-040526`). Painel refeito sem IA, servidor reiniciado e sandbox publicado
(cópia em `_obsoletos/painel_publicado/2026-11-08_040635`). O que segue em aberto:

- 2026-11-08 · vendas · 5 ambíguas de confiança baixa, 11 que voltaram (ver decisões) e a Lander de 20/10: rodar
  `python -P scripts\ligar_vendas_rm.py --sem-email` para gerar os lotes, conferir e rodar com `--revisoes`; decidir se o
  script vira rotina (sem ele, venda nova liga só pelo telefone); tela para a provável "para conferir" e para a conversão
  por vendedor e canal.
- 2026-11-08 · jogo do atendimento · desligado (sem `MRMOTOS_GAMIFICACAO`). Semana zero: `setx MRMOTOS_GAMIFICACAO sombra`,
  depois `python -P scripts\calibrar_gamificacao.py`; o dono grava `dados/gamificacao_config.json` (início do piloto,
  prêmio, feriados, faixas) e só então `1`. Falta: tela de folgas, "conferi" do dono, sombra na tela.
- 2026-11-08 · prompt v3.1 · medir contra o gabarito da auditoria (pago); a revisão e o painel ainda não leem `revisao_prompt`.
- 2026-11-08 · tela · rolagem lateral de Oportunidades em 1440 px com o Chromium 158 (2 px); `extract_seller_name` (código
  morto do 01) numa rodada do 01.
- 2026-11-08 · testes · `test_refino_comportamento_no_navegador` deu "Page crashed" duas vezes na bateria cheia rodada
  na pasta da produção com o painel no ar (etapas diferentes); sozinho passa. Investigar memória do Chromium.

## Pendências para decidir (dono)

- Branches que só saem com `git branch -D` (decisão do dono): `codex/analise-incremental` (já toda dentro da
  `redesign/painel-saas`; o `-d` recusa por causa do upstream) e `claude/hopeful-cerf-a9f4b2` (conserto já no 8cea289).
  A `time/bugs-python` (o ec5ea33 entrou como d1cddea) também só sai com `-D`. Limpeza de 08/11: worktrees da rodada e os 6 antigos de `_trabalho/`
  removidos (patches em `_obsoletos/2026-11-08/worktrees/`), `sandbox_hig/` em `_obsoletos/2026-11-08/`.
- Piso de R$ 1.000 para registrar venda (`VALOR_MINIMO_VENDA` em `sandbox_painel/app.js`), no ar desde a publicação de 04/11: confirmar ou mudar.
- Prazo de guarda das conversas (LGPD): decidido em 08/11, 24 meses (ver decisões). Falta ligar na produção
  (`setx MRMOTOS_RETENCAO_DIAS 730` e uma tarefa com `scripts\retencao.py --executar` depois do backup).
- Banco do Painel em modo duplo: a semana de comparação termina em 10/11; decidir se o banco vira a fonte.
- Prompt v3.1: o dono (08/11) prefere não pagar para medir; acompanhar nas próximas classificações (campo `revisao_prompt`).
- Pedidos antigos que o git não mostra se foram feitos: criar `MRMOTOS_SAUDE_TOKEN` (spec 016) e `MRMOTOS_METRICAS_TOKEN` (procura no site com dados reais); reiniciar o ig-intel com a rota de respostas e `setx MRMOTOS_ZERNIO_RESPOSTAS 1`; marcar os gerentes com `--gerente`; `python backup.py --adotar-destino` uma vez (E: e secundário).
- SellFlux: revisar os [VALIDAR] de `sellflux_alimentacao/` e criar a chave "Painel" limitada antes da carga da fase A; preencher `dados/vendedores_alias.json`.
- token de máquina para o Gestor ler `/api/vendas/confirmadas` (16-14); Estoque no celular (item 7).
