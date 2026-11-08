# Conceitos

Vocabulário do negócio e onde cada termo aparece no código.

## Entrada

- **Exportação**: o relatório "Mensagens" do ChatGuru, em CSV, salvo em `raw/`. Vem em duas metades
  (enviadas e recebidas) que `00a_juntar_exportacoes.py` junta; os originais vão para
  `csv_processados/originais/`.
- **Conversa / chat**: identificada pelo `Chat_ID`. Link para abrir no ChatGuru:
  `https://s20.chatguru.app/chats#{chat_id}`.
- **Etiquetas do chat**: marcações que a equipe põe no nome do chat (COMPROU, TROCA, CONSIGNAÇÃO,
  INSTAGRAM...). Viram `tags` em `01_preprocessar.py`.
- **Canal** (`canal_origem` na análise, `canal` no `data.js`; `classify_channel` no 03): de onde o lead veio. "Instagram" é só a conversa no direct (SellFlux, `sf_`); quem chamou no WhatsApp (ChatGuru) vindo do Instagram (texto do link ou etiqueta INSTAGRAM) é "WhatsApp via Instagram" (2026-11-04).

## Classificação (IA)

- **Classificação**: o JSON que o Gemini devolve por conversa (`OUTPUT_SCHEMA` em `02_classificar_ia.py`).
- **Tipo de negócio**: `compra`, `troca`, `consignacao`, `venda_para_loja`, `outro`. Só compra e troca
  contam como venda.
- **Estágio do funil**: `sem_atendimento` → `primeiro_contato` → `sondagem` → `simulacao` → `proposta`
  → `negociacao` → `fechamento`. Vale o mais avançado já atingido.
- **Gargalo**: o motivo de a conversa não avançar (`GARGALOS`), como `SEM_RESPOSTA_VEND`, `PRECO_ALTO`,
  `SEM_ENTRADA`, ou `VENDA_FECHADA` quando fechou.
- **Atualização incremental**: quando chegam mensagens novas, a IA recebe o estado anterior, as 6
  últimas mensagens já vistas e as novas, em vez do histórico inteiro. Depois de 4 atualizações
  seguidas, a próxima relê tudo, para não acumular erro (`preparar_requisicao`).
- **Versão do prompt** (`VERSAO_PROMPT`): mudá-la reclassifica todas as conversas.

## Atendimento

- **Período do topo**: as análises contam a conversa pelo dia do 1º contato (`_dia`); a fila vai pela última
  mensagem e o placar do Atendimento (Conversas, Mensagens) pela data de cada mensagem (`atividade_time`).
- **Fila de oportunidades / Atender fila**: as conversas que pedem ação agora. Segue o período do topo pela
  data da última mensagem (`filaDaTela`).
- **Fila de hoje**: os 4 grupos do cartão Tarefas — esperando resposta em horário, plantão fora do
  horário, follow-ups de hoje/vencidos e moto que chegou —, prioridade alta e média, até 7 dias
  (`tarefasDaFila`). É o padrão da fila e o número do botão Atender.
- **Quentes**: cliente esperando resposta, prioridade alta, até 7 dias, sem retomada registrada
  (`quentesAguardando`). Selo do menu e indicador da Visão Geral.
- **Retomada**: contato do vendedor para reabrir uma conversa parada. O resultado é registrado pela
  equipe no painel.
- **Template de retomada**: mensagem de retomada repetida (enviada depois de mais de 20 horas de
  silêncio do cliente); o painel mostra quais têm mais resposta (`ranking_templates`).
- **Venda confirmada / Venda a confirmar**: confirmada por uma pessoa no painel, ou só indicada pela IA.
- **Ajustes**: correções que a equipe faz na análise de uma conversa (`/api/ajustes`). O campo
  `responsavel` transfere o lead para outro vendedor.
- **Carteira**: as conversas de um vendedor. Um login com escopo "carteira" só vê as dele.
- **Tempo de primeira resposta**: corrido (`tempo_primeira_resposta_min`) ou só em horário de
  atendimento (`tempo_primeira_resposta_util_min`).
- **Proveniência**: de onde vem cada número do painel e quão recente ele é. O módulo em construção
  (`proveniencia.js`) foi para `_obsoletos/dashboard/` em 2026-10-16, antes de entrar no painel.

## Operação

- **Vigia** (`vigiar.py`): roda dentro do servidor; processa sozinho quando chega CSV em `raw/` e
  confere o estoque uma vez por dia. Estado em `/api/status`.
- **Motor do Dossiê** (`dossie_motor.py`): mantém o painel do Dossiê ligado e dispara as conferências
  dele em horário comercial.
- **Estoque central** (`estoque_central.py`): junta o site da loja e o Dossiê no bloco "estoque" do
  painel e em `/api/estoque`.
- **Dossiê aprovado**: PDF de uma moto que a equipe aprovou para enviar ao cliente; o painel abre
  pelo servidor (`/api/dossie/<slug>/pdf`).
