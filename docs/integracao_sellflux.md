# Integração painel ↔ SellFlux

Plano para trocar o ChatGuru pelo SellFlux sem perder o que o painel já faz. Revisado em
2026-10-22 com a conta real, lida pelo MCP (só leitura).

Fontes: a conta (pelo MCP), a coleção "API REST V2" (361 endpoints, igual à de 17/09), o código
deste projeto e os estudos em `D:\@MR Motos\Sellflux\` (28/09 e 05/10).

## A ideia em uma frase

**O SellFlux executa, o painel pensa.**
- **SellFlux:** conversa, envia, roda a IA de pré-atendimento, o CRM e as automações.
- **Painel:** lê tudo de volta, cruza com estoque, Dossiê e RevendaMais, mede, e devolve só
  conclusões (campos `ia_*`, tags, tarefas, avisos, produtos, conhecimento).
- O painel nunca escreve para o cliente.

---

## 0. Como a conta está hoje (lida em 22/10)

| Item | Estado |
|---|---|
| Plano | Padrão, desde 21/10: 2 canais, 8 usuários (7 em uso), 10.000 contatos |
| Canais | nenhum conectado (0 WhatsApp, 0 Instagram) |
| Departamentos | Comercial, Consignação, Administrativo |
| Agente de IA | um só, "Atendimentos", **desligado** |
| Campos personalizados, funis, produtos, conhecimento, templates WhatsApp, automações | **nenhum** |
| Tags | 73, todas padrão do sistema (nenhuma da loja) |

**Como é o agente "Atendimentos":**
- **Modelo:** `sfx-1.0-max` em tudo, temperatura 0,1.
- **Antes de cada resposta:** um bloco de resumo da conversa.
- **Ferramentas:** políticas, data e hora, e transferência para as 3 filas.
- **Estoque:** não vê ("não passa preço nem disponibilidade").
- **Limite:** 50 interações.

**Conclusão:** a conta está praticamente vazia. A maior oportunidade agora é **configurar o SellFlux
já com a inteligência do painel**: campos, tags, funis, produtos, conhecimento e base de clientes.
Isso vem antes de pensar em sincronização.

**Permissões e acesso:**
- A tela de permissões mostra tudo liberado: ler, escrever, excluir, e enviar WhatsApp, SMS, e-mail
  e ligações.
- O token atual não abre integrações, apps, listas, escala nem layout.
- A visibilidade de conversas não pôde ser testada (ainda não há canal).

---

## 1. Configurar a conta com o que o painel sabe (fase A, uma vez)

Tudo pelo MCP, com o dono aprovando cada bloco antes de gravar.

1. **Vocabulário único.**
   - Campos `ia_*` (seção 3).
   - Tags da loja no lugar das etiquetas que a equipe escrevia no nome do contato no ChatGuru.
     - Origem: Instagram, OLX, site, indicação, anúncio.
     - Negócio: compra, troca, consignação, repasse.
     - Situação: comprou, pós-venda.
   - Funil de negócios com as etapas que o painel já usa (primeiro contato → sondagem → simulação →
     proposta → negociação → fechamento). O painel e o SellFlux passam a falar a mesma língua.
2. **Produtos.**
   - A central de estoque publica as motos de loja em Produtos (preço, status, link, foto), sem
     placa nem `rm_id`.
   - O catálogo serve à equipe (card de Produtos no chat, negócios).
   - **A IA não cita preço nem disponibilidade** (decisão de 22/10): o agente fica sem a ferramenta
     `products`.
3. **Conhecimento (skills).** Documentos em texto, gerados do histórico de ~4,8 mil conversas:
   - perguntas mais frequentes, com a resposta que a equipe dá;
   - respostas às objeções que **fecharam venda** (preço, entrada, parcela, crédito, troca, frete);
   - políticas já decididas: consignação 6% ou valor líquido + R$ 150, cartão até 18x,
     financiamento no nome de parente só depois de recusa.
4. **Contexto do agente** (`agent_context`, até 8.000 caracteres): resumo fixo da loja,
   sem estoque nem preço.
5. **Base histórica de clientes** (aprovada em 22/10).
   - Importar os 4.730 contatos do ChatGuru (contagem de 22/10) com tags e campos `ia_*`.
   - Assim, quem volta é reconhecido desde o primeiro dia.
   - Usa ~47% do limite de 10 mil do plano.
   - Quem pediu para não receber mensagens entra com a tag de opt-out.
6. **Templates oficiais do WhatsApp.**
   - Retomada, "chegou a moto", lembrete de visita.
   - O painel sugere os textos com base no que funcionou; o dono aprova; a Meta aprova.

---

## 2. Histórico automático (fase B, contínuo)

### O que a conta permite (pelos schemas)

- **`chatList`:**
  - filtra pela data de **início** do atendimento (UTC);
  - 30 por página;
  - sem "alterado desde".
- **`chatMessages`:**
  - 60 por página, sem filtro de data;
  - traz autor (`client | team | bot | device | internal`), `user_id`, erro de envio e horário UTC;
  - **não cita tipo de mensagem nem link de mídia**. É o maior risco para áudios, e só dá para
    confirmar com um canal conectado.
- **`leadActivityDigest`:**
  - filtra por **data da mensagem**, para até 50 contatos por chamada;
  - devolve contagens cliente/equipe/IA e situação do follow-up;
  - é a peça que resolve o "quem teve mensagem nova".
- **`aiAgentsAttendanceMessages` e `aiAgentsMessageLogs`:** o log completo de cada resposta da IA
  (blocos, ferramentas, o que foi ao modelo, erro). Servem para a auditoria.
- **`dealList`:** filtra por `updated_at`. Serve para vendas e etapas.

### Como o painel puxa

Um script novo, `scripts/00s_sellflux.py`, chamado pela `vigiar.py` a cada 10 min:

1. `chatList` dos atendimentos abertos e dos iniciados nos últimos 30 dias, mais `leadActivityDigest`
   para achar contatos com mensagem nova em atendimentos antigos.
2. Para cada atendimento com novidade, `chatMessages` até chegar numa mensagem já conhecida. O
   estado fica em `dados/sellflux_estado.json`.
3. Grava `raw/SellFlux_juntado_<data>.csv` **no formato que o 01 já lê**. Assim 01, 02, 03 e o
   painel não mudam.
   - cliente → `Autor = 'N/D'`;
   - equipe → nome do vendedor (mapa `user_id` → nome em `dados/vendedores_alias.json`);
   - IA → `Tipo = 'template'`, autor "IA SellFlux", para não contar como vendedor;
   - `Chat_ID = sf_<id>`;
   - horário convertido de UTC para Goiânia.
4. A IA paga não roda a cada 10 min: o 02 só classifica uma conversa depois de 30 min sem
   mensagem nova. O `atualizar.py` precisa de um modo leve, só conversas.

O histórico do ChatGuru fica como está e não é reclassificado.

**Webhook: fora por ora** (decisão de 22/10, só varredura). O Flux tem a etapa "webhook", que avisaria
o painel na hora, mas exige um endereço público. Reavaliar se a varredura de 10 min ficar lenta.

**Plano B:** a exportação manual do SellFlux (ZIP por e-mail com `atendimentos.csv` e
`mensagens.csv`), que o painel pode pegar do Gmail como já faz com o RevendaMais.

### O que muda fora da ingestão

- Botão "Link ChatGuru" → "Abrir no SellFlux". O modelo de link já é configurável em `app.js:12`,
  em `dashboard/` e em `sandbox_painel/`.
- Logins, metas e carteira continuam pelo nome do vendedor, via mapa de apelidos.
- O prompt do 02 não muda agora (entra no hash).

---

## 3. Painel alimentando o SellFlux (fase B, contínuo)

### Posse dos dados

| Quem escreve | O quê |
|---|---|
| SellFlux (IA e equipe) | conversa, campos de qualificação, etapas do negócio, tags de operação |
| Painel | só campos e tags `ia_*`, tarefas, avisos, notas "Painel", produtos, conhecimento, contexto do agente |
| Ninguém automático | mensagem ao cliente (decisão de 22/10: nem o "chegou a moto") |

O painel grava **só quando o valor muda** e nunca troca o nome do contato.

### Campos `ia_*`

São criados com `leadCustomFieldDefCreate` (tipos: texto, número, data, sim/não).

| Campo | Vem de |
|---|---|
| `ia_etapa` | `estagio_funil` |
| `ia_motivo_perda` | `gargalo` |
| `ia_temperatura` | `urgencia` |
| `ia_prioridade_retomada` | `prioridade_retomada` |
| `ia_negocio` | `tipo_negocio` |
| `ia_moto_interesse` | marca, modelo e ano |
| `ia_orcamento` / `ia_entrada` / `ia_parcela_max` | `criterios` (número) |
| `ia_moto_do_cliente` | moto da troca e valor pedido |
| `ia_pagamento` / `ia_financiamento` | forma de pagamento e situação do crédito |
| `ia_objecao` | objeção e se foi contornada |
| `ia_resumo` / `ia_proximo_passo` | texto da classificação |
| `ia_responsavel` | último vendedor humano |
| `ia_atualizado_em` | data (tipo data) |

A IA do SellFlux lê esses campos (variáveis do contato). Cliente que volta não é perguntado de novo.

### Tags que disparam automações

O painel aplica as tags com `leadTagBulk` (até 500 contatos por chamada); o Flux executa.
- `ia_chegou_moto`, `ia_baixou_preco`: cruzamento do pedido do cliente com o estoque. **Não
  disparam mensagem ao cliente**: o painel manda aviso e tarefa ao vendedor responsável.
- `ia_retomar`: follow-up vencido e prioridade alta. Só esses merecem template pago (a Meta cobra
  por mensagem).
- `ia_fin_reprovado`: roteiro do financiamento no nome de parente.
- `ia_comprou`: tira o cliente das retomadas.

### Avisos e tarefas para a equipe

- **`notificationSend`:** aviso na caixa do vendedor dentro do SellFlux, com até 4.000 caracteres
  e link ("cliente quente esperando há 40 min", "a moto que o fulano pediu chegou"). É interno: não
  vai para o cliente. A fila do painel passa a chegar onde o vendedor trabalha.
- **`taskCreate`:** tarefas com prazo para follow-up.
- **`chatAttendanceReport`:** mostra fila parada e "IA presa há mais de 1 h". Vira alerta no painel.
- **Negócios:** o painel lê o status de venda para confirmar vendas e medir conversão.

---

## 4. A IA de pré-atendimento: melhor e mais barata

### Como o painel a melhora

1. **Memória de retorno:** campos `ia_*` e base importada.
2. **Estoque:** a IA não fala de estoque (decisão de 22/10). Quando o cliente pergunta por uma
   moto, ela registra o interesse e transfere; o painel cruza o pedido com o estoque e avisa o vendedor.
3. **Conhecimento que vende:** skills geradas das conversas que fecharam, revistas por semana.
4. **Auditoria com o log completo.** `aiAgentsMessageLogs` mostra cada passo da IA. O painel marca:
   - transferência errada ou tardia;
   - promessa fora da política;
   - pergunta repetida;
   - conversa travada.

   A aba "IA × humano" mede taxa de transferência, tempo até o humano assumir e conversão dos leads
   que a IA qualificou.
5. **Critérios de transferência.** As 3 ferramentas de transferência têm um texto de critério; o
   painel mostra o que de fato vai para Consignação, Comercial e Administrativo, e o texto é
   ajustado.

**Nada muda no agente sem o dono aprovar.**

### Divisão de custos

Hoje o agente usa o modelo maior (`sfx-1.0-max`) para tudo e resume a conversa antes de cada
resposta. Proposta:

| Camada | Quem faz | Modelo |
|---|---|---|
| Horário, endereço, lembretes, retomadas, fila parada | Flux e mensagens fixas | nenhum |
| Frete, simulação (se um dia entrarem) | ferramenta `request_api` (dado pronto) | nenhum raciocínio extra |
| Triagem (repasse, spam, pós-venda, departamento) | bloco roteador | barato: `sfx-1-mini`, `GLM-5.3-Flash` ou `deepseek-v4-flash` |
| Conversa de venda | agente principal | médio (testar `sfx-1-mini` × `sfx-1.0-max` na auditoria) |
| Fechamento, crédito, resumo da transferência | agente específico | o mais capaz, pouco volume |
| Resumo da conversa | só em conversa longa, não a cada mensagem | barato |
| Classificação, auditoria, conhecimento | painel, Gemini flash em lote | ~US$ 0,002 por conversa |

Outros ajustes:
- Baixar o limite de 50 para 15–20 interações antes de transferir.
- Começar com **um agente com ferramentas** (como está) e só separar em especialistas (o desenho
  v4) onde a auditoria mostrar erro. Cada agente a mais é mais chamada paga.
- Falta o preço de cada modelo no SellFlux: perguntar à Verta/SellFlux como o crédito é cobrado
  por modelo.

---

## 5. Segurança do token

A chave atual pode excluir dados e enviar WhatsApp, SMS e e-mail. Proposta: **duas chaves**.

| Chave | Usuário | Permissões |
|---|---|---|
| Painel (sincronização automática) | usuário "Painel" | Leads, Conversas, Negócios, Tarefas, Agenda: ler e escrever, **sem excluir**. Produtos e RAG: ler e escrever. Comunicação: **nada**. |
| Claude (MCP, análise e configuração) | o dono | ler. Escrita liberada só na hora de configurar, com o dono aprovando cada ação. |

As duas chaves ficam em variáveis de ambiente definidas pelo dono (`MRMOTOS_SELLFLUX_TOKEN`), nunca
no código. O Cloudflare do SellFlux bloqueia o cliente HTTP padrão do Python (erro 1010); o script
precisa usar `curl` ou `requests` com cabeçalhos próprios.

---

## 6. Ordem sugerida

| Fase | O quê | Depende de |
|---|---|---|
| A | Configurar a conta: vocabulário, produtos, conhecimento, contexto, base histórica, templates | aprovação do dono, item a item |
| A' | Ajustar o agente: modelos por camada, limite, ferramentas de produto | fase A |
| B | Conectar o WhatsApp; adaptador de leitura no sandbox, em paralelo com o ChatGuru | canal conectado |
| B' | Escrita contínua: `ia_*`, tags, avisos, tarefas, produtos | chave "Painel" |
| C | Auditoria da IA, aba "IA × humano", webhook do Flux | B estável |
| D | Desligar o ChatGuru: exportação final com áudios baixados | B validada |

## 7. Decisões do dono (respondidas em 22/10)

| Pergunta | Decisão |
|---|---|
| A IA cita preço e disponibilidade? | **Não**, como hoje: qualifica e transfere |
| Importar os contatos do ChatGuru? | **Sim**, todos (4.730 em 22/10), com tags e campos `ia_*` |
| Chave "Painel" limitada? | **Sim**, duas chaves (seção 5) |
| Fonte dos Produtos | **Central de estoque** |
| Webhook com endereço público? | **Não por ora**, só varredura |
| "Chegou a moto" | **Aviso e tarefa para o vendedor**, sem template automático |

Ainda em aberto: o custo de cada modelo de IA no SellFlux (perguntar à Verta/SellFlux).
