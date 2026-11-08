# Em andamento

Quadro de recados entre os agentes e o dono. Ao começar um trabalho que vai deixar arquivos alterados
sem commit, anote aqui: quem, desde quando, quais arquivos e o que falta. Ao terminar (commit feito ou
trabalho descartado), apague a sua linha.

Formato: `- AAAA-MM-DD · agente · arquivos · o que falta`

## Agora

Conferido no git em 2026-11-08 (`git branch --no-merged redesign/painel-saas`): o trabalho das linhas antigas (spec 016,
visões do dia, respostas do Zernio, histórico do estoque pelo Dossiê, segurança, LGPD, SellFlux, procura no site,
celular e etapa 5 do Gestor) já está na `redesign/painel-saas`. O que elas deixaram para o dono está nas pendências.

### Rodada do time de agentes (07 e 08/11): esperando a junção do coordenador

Sem push e sem merge; cada branch tem o seu worktree em `.claude/worktrees/`. A junção é feita em
`integracao/2026-11-08` (worktree `_trabalho/painel-integracao`), que já tem `time/testes` e `time/revisao`.

- 2026-11-07 · `time/testes` (e7e616a) · `tests/guarda_dados.py`, `tests/conftest.py`, `scripts/limpar_uso_de_teste.py` e testes · Falta: limpar o `dados/uso_tokens.jsonl` da produção com `python -P scripts/limpar_uso_de_teste.py --confirmar` (dono ou coordenador).
- 2026-11-07 · `time/revisao` (b4d155b) · `revisao_classificacao.py`, gancho no 03, `backup.py`, selo "revisado" no sandbox · Falta: vereditos dos revisores (183 VEND_NAO_SEGUIU com o vendedor por último, cerca de 190 NAO_IDENTIFICADO com resposta humana, 2.795 sem forma de pagamento); publicar o selo quando o dono pedir.
- 2026-11-08 · `time/bugs-python` (83d9352, ec5ea33) · 03 (regras de texto), 01 (corte UTF-8 nos 64 KB), 00_audios (áudio do Instagram) · Falta: reiniciar o Painel para a vigia usar o 01 corrigido; o ec5ea33 depende da dúvida 6 (pendências).
- 2026-11-08 · `time/bugs-js` (c0ccdcf) · `sandbox_painel/app.js`, `estoque.js` e testes (busca por telefone, estoque do lead, modalidades, "buscam parecida") · Falta: publicar o sandbox quando o dono pedir.
- 2026-11-08 · `time/prompt` (0e89776) · `scripts/02_classificar_ia.py` (`REVISAO_PROMPT` v3.1), `tests/test_prompt_classificacao.py` · Nada reclassificado. Falta: medir a v3.1 contra as 166 conversas auditadas (pago; o `--amostra` só pega pendentes, pediria script à parte); a revisão e o painel ainda não leem `revisao_prompt`.
- 2026-11-08 · `time/vendas` (ab8916f) · `vendas_rm.py`, `scripts/ligar_vendas_rm.py`, 03 (`venda_rm` antes do laço), `operacao.js`, `app.js`, `estoque.js`, `backup.py` · Falta: conferir as 21 vendas ambíguas (lotes `ambiguos_01..03.json`) e rodar com `--revisoes`; decidir se o script vira rotina (sem ele, venda nova liga só pelo telefone); tela para a provável "para conferir" e para a conversão por vendedor e canal; publicar o sandbox.
- 2026-11-08 · `time/gamificacao` (d773169) · `gamificacao.py`, `sandbox_painel/gamificacao.js`, `scripts/calibrar_gamificacao.py`, 03, `servidor.py`, `index.html`, `apple.css`, `app.js` · Desligado sem `MRMOTOS_GAMIFICACAO`. Falta: semana zero (o script sugere as faixas, o dono grava), tela de folgas (hoje `dados/folgas.json` à mão), "conferi" do dono, modo sombra na tela; `1` só depois de reiniciar o servidor.
- 2026-11-08 · `time/organizacao` (b1b4956) · `docs/MAPA.md`, `docs/proposta_reorganizacao.md`, CI (playwright 1.64.1), `.gitignore`, `.gitattributes`, `requirements.txt`, `launch.json`, portas dos testes · Falta: corrigir a rolagem lateral de Oportunidades em 1440 px (aparece com o Chromium 158); tirar `extract_seller_name` (código morto do 01) numa rodada do 01.
- 2026-11-08 · `time/docs` · `docs/memoria/` (esta atualização).

### Limpeza depois da junção

- Worktrees já juntados em `_trabalho/` (painel-contratos, painel-estoque-historico, painel-lgpd, painel-respostas, painel-seguranca, painel-visoes) e os da rodada: `git worktree remove` depois de conferir o `git status` e guardar um patch.
- `claude/hopeful-cerf-a9f4b2` (21/10, worktree `.claude/worktrees/hopeful-cerf-a9f4b2`): o git não a vê como junta, mas a correção do Match C2B2C entrou no 8cea289. Sai só com patch guardado e o "pode" do dono (pede `git branch -D`).

## Pendências para decidir (dono)

- Piso de R$ 1.000 para registrar venda (`VALOR_MINIMO_VENDA` em `sandbox_painel/app.js`), no ar desde a publicação de 04/11: confirmar ou mudar.
- Prazo de guarda das conversas de clientes (LGPD): quanto tempo manter antes de apagar ou anonimizar.
- Dúvida 6 da spec 010 (áudio do Instagram, IA paga): o ec5ea33 (`time/bugs-python`) já transcreve o `ig_<asset_id>`. Se a resposta for "não": `git revert ec5ea33`, filtrar `ig_` em `links_de_audio_em_raw` e corrigir `specs/010-sellflux-leitura/producao.md` (linha 105).
- Banco do Painel em modo duplo: a semana de comparação termina em 10/11; decidir se o banco vira a fonte.
- Medir o prompt v3.1 numa amostra do gabarito (reclassificação paga).
- Pedidos antigos que o git não mostra se foram feitos: criar `MRMOTOS_SAUDE_TOKEN` (spec 016) e `MRMOTOS_METRICAS_TOKEN` (procura no site com dados reais); reiniciar o ig-intel com a rota de respostas e `setx MRMOTOS_ZERNIO_RESPOSTAS 1`; marcar os gerentes com `--gerente`; `python backup.py --adotar-destino` uma vez (E: e secundário).
- SellFlux: revisar os [VALIDAR] de `sellflux_alimentacao/` e criar a chave "Painel" limitada antes da carga da fase A; preencher `dados/vendedores_alias.json`.
- Apagar `sandbox_hig/` e a linha dele no `.gitignore` (o preview sai na `time/organizacao`); token de máquina para o Gestor ler `/api/vendas/confirmadas` (16-14); Estoque no celular (item 7).
