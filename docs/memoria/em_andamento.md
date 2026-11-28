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
- 2026-11-08 · 01 · `extract_seller_name` (código morto) numa rodada do 01. (A rolagem lateral de 2 px era a fonte do Linux do CI:
  corrigida no time/saas-ci.)
- 2026-11-08 · testes · `test_refino_comportamento_no_navegador` deu "Page crashed" duas vezes na bateria cheia rodada
  na pasta da produção com o painel no ar (etapas diferentes); sozinho passa. Investigar memória do Chromium. Na junção da
  `time/saas-base3` (08/11) o mesmo com `test_celular_navegador` (abrindo a página com movimento reduzido); sozinho passa.

### Rodada de 09/11 (10 pedidos do dono pelo celular): publicada às 12:14

Sem reiniciar (só interface); cópia anterior em `_obsoletos/painel_publicado/2026-11-09_121422`. As horas no
`atividade_time` (`operacao_local.py`) valem desde a rodada automática das 11:43. Feito: ficha com a avaliação nova,
deslize da ficha sem engasgo ao voltar (folha sem rolagem de lado) e vizinhas pré-carregadas, cartões soltos na Fila e em
Leads, "Saiba mais" no Atendimento, "Todo o período" na avaliação, cartão do Time no placar do celular, Início–fim no
placar, velocímetro sem sobrepor, gestos na ficha da moto (‹ › e puxar para fechar), Relatório do dia (gerente).

Consertos de tela da análise de 09/11 e nomes sem jargão (14a254b) publicados às 22:02, sem reiniciar; cópia anterior em
`_obsoletos/painel_publicado/2026-11-09_220209`. A análise (funções, SellFlux, UX/UI no computador e no celular) está em
`D:\@MR Motos\reports\2026-11-09-analise-painel\`: seguem abertos os pacotes 2 (a Fila aparecer ao abrir), 3 (leitor do
SellFlux para o volume do WhatsApp) e 4 (correções de Python que pedem um reinício).

Relatório do dia movido para Visão Geral › Relatório do dia (pedido do dono) e publicado às 14:40, sem reiniciar. A
publicação parou no último arquivo e foi terminada às 14:41: a versão anterior inteira está em
`_obsoletos/painel_publicado/2026-11-09_144030` (o `--voltar` sozinho devolveria só o `visao.js`, de `..._144059`).

- 2026-11-09 · dono · SellFlux: responder os 42 [VALIDAR] de `sellflux_alimentacao/` (lista curta em perguntas) e criar a
  chave "Painel"; depois a carga da fase A, bloco a bloco com aprovação.

### Rodada 019: painel SaaS premium: junta, publicada e no ar em 09/11 06:13

Spec `D:\@MR Motos\specs\019-painel-saas-premium\spec.md`. `integracao/saas-final` (frentes A a I e as 8 correções da
revisão adversarial) entrou na `redesign/painel-saas` por fast-forward (cec340d); servidor parado antes do merge,
painel refeito sem IA, servidor reiniciado e sandbox publicado (d378a32; cópia em
`_obsoletos/painel_publicado/2026-11-09_061303`). Conferido nos dados da produção: 0 vazamento por carteira (avaliação,
checklist, crédito e bloco `inteligencia`); `--listar-usuarios` sem login "só os números do time". Quadro do que foi
feito e do que segue aberto: topo de `docs/roteiro_redesign_painel.md`. Falta:

- 2026-11-09 · dono · abrir o painel com o login de gerente e com o de um vendedor e conferir Gestão, Sem dono, Hoje às
  8h e o celular (o agente não entra com senha real).
- 2026-11-08 · dono · depois da publicação, na tela do gerente (Atendimento › Gestão): desligar os logins de quem saiu
  e dividir os clientes deles (Clientes de quem saiu); marcar as folgas antes de 16/11 (semana sombra do jogo); conferir
  o horário da loja.
- 2026-11-08 · dono · decidir: ligar o card da fila com gesto (`Gestos.chaves.cardDaFila`, hoje desligado); confirmar as
  voltas por motivo e o orçamento da IA de R$ 100/mês (sugestões aplicadas; outro valor em `orcamento_ia_mes_brl` de
  `dados/operacao_config.json`); entregar o `docs/guia_vendedor.md` ao time e dizer se o painel ganha um botão "Ajuda"
  que o abra.
- 2026-11-08 · LGPD · `dados/mensagens_copiadas.jsonl` ainda fora da exclusão por titular (`scripts/lgpd_comum.py`).

### Rodada 018: avaliação do atendimento unificada ao jogo: publicada e no ar em 08/11 16:20

Spec `D:\@MR Motos\specs\018-avaliacao-unificada\spec.md`. Entrou na `redesign/painel-saas` (a567f96, tela em ec53154):
atribuição, backend, tela, prompt v3.2 (`roteiro_por_vendedor`), documentos e as 12 correções da revisão adversarial.
Servidor parado antes do merge e reiniciado junto (sem janela de vazamento); `dados/vendedores_nomes.json`,
`dados/gamificacao_config.json` (calibração + sugestões do dono: meta 30%, prêmio "almoço ou churrasco do time",
`medir_instagram` false) e `dados/folgas.json` gravados antes da 1ª rodada; 10 semanas congeladas (24/08 a 26/10).
`MRMOTOS_GAMIFICACAO=sombra` desde 08/11 (antes do combinado de 16/11: só calcula, ninguém vê). Filtro por login conferido
nos dados reais: 0 vazamentos. Falta:

- 2026-11-08 · coordenador · 21/11: `python -P scripts/calibrar_gamificacao.py` com a semana sombra; 23/11:
  `setx MRMOTOS_GAMIFICACAO 1`; 30/11: refazer a conta da retomada (8% ou mais → 8/15/25%).
- 2026-11-08 · dono · antes de 16/11: escolher o prêmio com o time e assinar o regulamento (`docs/jogo/regulamento.md`);
  entregar o aviso (`docs/jogo/aviso_vendedores.md`) com assinatura de ciência; gravar `dados/gamificacao_config.json`
  (proposta no `COMO_USAR.md`; decidir `medir_instagram` e `retomada_com_conteudo`; conferir feriados); registrar as
  folgas (pela tela, Atendimento › Gestão › Folgas).
- 2026-11-08 · dono · antes de 23/11: assinar o plano do piloto (`docs/jogo/piloto.md`); preencher o responsável no RIPD
  (`docs/jogo/ripd.md`); montar as primeiras fichas do kit por moto (`docs/jogo/conteudo.md`); confirmar o papel de um
  vendedor que quase não pega lead novo e leva faltas divididas (calibração).
- 2026-11-08 · dono · até 05/12: advogado (CLT, LGPD, vendedor PJ), contador (NR-1 e avaliação ergonômica preliminar),
  aviso de privacidade dos clientes citando a avaliação, cláusulas-padrão do contrato do Gemini; perguntar ao time se há
  retomada por ligação ou celular e conferir 5 conversas antes de 07/12.

## Pendências para decidir (dono)

- Conferido em 08/11: `MRMOTOS_SAUDE_TOKEN` (avisos HTTP 200 desde 03/11), `MRMOTOS_METRICAS_TOKEN` (leitura real de
  08/11), ig-intel com a rota e `MRMOTOS_ZERNIO_RESPOSTAS=1`, gerentes marcados e `--adotar-destino` (01/11). Branches antigas
  apagadas em 08/11 (patches e bundle em `_obsoletos/2026-11-08/branches/`); a remota `codex/analise-incremental` fica.
  Mapa do SellFlux (`dados/vendedores_alias.json`) corrigido em 08/11 (Mateus Vendedor e Supervisão de Vendas - Diogo Henrique).
- Trocar o `METRICAS_TOKEN` (dono, com o login da Cloudflare): o valor da produção também está em texto puro no
  `.dev.vars` do site e passou pela leitura de um agente em 08/11. Passo a passo no roteiro das pendências.
- Prazo de guarda das conversas (LGPD): 24 meses, sugestão aplicada pelo dono em 08/11. Simulação de 08/11: 0 conversas
  (a mais antiga é de nov/2025; a primeira saída seria em nov/2027). A rotina `scripts/retencao.py` APAGA em vez de
  anonimizar: fica desligada até existir o modo de anonimizar (antes de nov/2027).
- Banco do Painel: o dono aplicou a sugestão de 08/11, virar `banco` em 10/11 depois das 18h se as comparações seguirem com
  0 diferenças (`MRMOTOS_PAINEL_BANCO` e `MRMOTOS_PAINEL_RODADA` = `banco`, exige reinício; volta com `duplo`).
- Prompt v3.1: o dono (08/11) prefere não pagar para medir; acompanhar nas próximas classificações (campo `revisao_prompt`).
- SellFlux (dono): revisar os [VALIDAR] de `sellflux_alimentacao/` e criar a chave "Painel" só de leitura antes da carga da fase A
  (hoje a leitura usa a chave do Claude, que tem escrita).
- token de máquina para o Gestor ler `/api/vendas/confirmadas` (16-14). (O Estoque no celular, item 7, foi feito na
  spec 019 D e está no ar desde 09/11.)
