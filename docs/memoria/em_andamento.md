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

### Rodada 018: avaliação do atendimento unificada ao jogo (08/11)

Spec `D:\@MR Motos\specs\018-avaliacao-unificada\spec.md`. Branches `time/av-backend` (avaliacao.py, jogo v1.1, 03,
servidor, backup, scripts), `time/av-tela` (sandbox) e `time/av-docs` (`docs/jogo/`, COMO_USAR, memória, mapa). A
frente da classificação (`roteiro_por_vendedor` no 02, `REVISAO_PROMPT` v3.2) ainda não tem branch. Falta:

- 2026-11-08 · coordenador · juntar as branches numa integração; bateria inteira + navegador; `02 --estimar` numa cópia
  dos dados reais antes e depois (mesmos pendentes); 03 numa cópia dos dados reais com `MRMOTOS_SEM_IA=1` (sem erro;
  conferir contagens, `nomes_sem_dono` e o filtro de carteira).
- 2026-11-08 · coordenador · na produção, com o dono: juntar e **reiniciar o servidor no mesmo momento** (armadilha da
  avaliação no `data.js`); `python -P scripts/gerar_nomes_vendedores.py` (conferir) e `--confirmar`; publicar o sandbox
  e rodar a bateria de novo; push.
- 2026-11-08 · coordenador · 16/11: `setx MRMOTOS_GAMIFICACAO sombra`; 21/11: `python -P scripts/calibrar_gamificacao.py`
  com a semana sombra; 23/11: `setx MRMOTOS_GAMIFICACAO 1`; 30/11: refazer a conta da retomada (8% ou mais → 8/15/25%).
- 2026-11-08 · dono · antes de 16/11: escolher o prêmio com o time e assinar o regulamento (`docs/jogo/regulamento.md`);
  entregar o aviso (`docs/jogo/aviso_vendedores.md`) com assinatura de ciência; gravar `dados/gamificacao_config.json`
  (proposta no `COMO_USAR.md`; decidir `medir_instagram` e `retomada_com_conteudo`; conferir feriados); registrar as
  folgas em `dados/folgas.json` (sem tela ainda).
- 2026-11-08 · dono · antes de 23/11: assinar o plano do piloto (`docs/jogo/piloto.md`); preencher o responsável no RIPD
  (`docs/jogo/ripd.md`); montar as primeiras fichas do kit por moto (`docs/jogo/conteudo.md`); confirmar o papel de um
  vendedor que quase não pega lead novo e leva faltas divididas (calibração).
- 2026-11-08 · dono · até 05/12: advogado (CLT, LGPD, vendedor PJ), contador (NR-1 e avaliação ergonômica preliminar),
  aviso de privacidade dos clientes citando a avaliação, cláusulas-padrão do contrato do Gemini; perguntar ao time se há
  retomada por ligação ou celular e conferir 5 conversas antes de 07/12.

## Pendências para decidir (dono)

- Branches que só saem com `git branch -D` (decisão do dono): `codex/analise-incremental` (já toda dentro da
  `redesign/painel-saas`; o `-d` recusa por causa do upstream) e `claude/hopeful-cerf-a9f4b2` (conserto já no 8cea289).
  A `time/bugs-python` (o ec5ea33 entrou como d1cddea) também só sai com `-D`. Limpeza de 08/11: worktrees da rodada e os 6 antigos de `_trabalho/`
  removidos (patches em `_obsoletos/2026-11-08/worktrees/`), `sandbox_hig/` em `_obsoletos/2026-11-08/`.
- Piso de R$ 1.000 para registrar venda (`VALOR_MINIMO_VENDA` em `sandbox_painel/app.js`), no ar desde a publicação de 04/11: confirmar ou mudar.
- Prazo de guarda das conversas de clientes (LGPD): quanto tempo manter antes de apagar ou anonimizar.
- Banco do Painel em modo duplo: a semana de comparação termina em 10/11; decidir se o banco vira a fonte.
- Prompt v3.1: o dono (08/11) prefere não pagar para medir; acompanhar nas próximas classificações (campo `revisao_prompt`).
- Pedidos antigos que o git não mostra se foram feitos: criar `MRMOTOS_SAUDE_TOKEN` (spec 016) e `MRMOTOS_METRICAS_TOKEN` (procura no site com dados reais); reiniciar o ig-intel com a rota de respostas e `setx MRMOTOS_ZERNIO_RESPOSTAS 1`; marcar os gerentes com `--gerente`; `python backup.py --adotar-destino` uma vez (E: e secundário).
- SellFlux: revisar os [VALIDAR] de `sellflux_alimentacao/` e criar a chave "Painel" limitada antes da carga da fase A; preencher `dados/vendedores_alias.json`.
- token de máquina para o Gestor ler `/api/vendas/confirmadas` (16-14); Estoque no celular (item 7).
