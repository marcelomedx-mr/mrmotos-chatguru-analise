# Decisões do dono

O que já foi decidido e por quê. Antes de propor mudar uma destas, traga o motivo novo; elas não são
bugs. Uma entrada por decisão, com a data em que foi tomada.

## IA e dados

- **2026-09-22 · Gemini, não Claude, para classificar e transcrever.** Modelo `gemini-3.8-flash`
  via `google-genai` (`MODELO_PADRAO` em `scripts/02_classificar_ia.py`). Escolha do dono.
- **2026-10-22 · O atendimento sai do ChatGuru e vai para o SellFlux, com leitura automática pela
  API** (substitui a regra de 22/09 "só CSV, sem API"). O dono quer o histórico sem exportação
  manual. Enquanto o ChatGuru estiver ligado, os CSVs continuam valendo. Plano: `docs/integracao_sellflux.md`.
- **2026-10-22 · SellFlux, decisões do dono** (detalhe na seção 7 do plano):
  - **IA:** não cita preço nem disponibilidade.
  - **Contatos:** todos os do ChatGuru (4.730 em 22/10) vão para o SellFlux com tags e campos `ia_*`.
  - **Chaves:** duas. A do painel, limitada (sem excluir, sem enviar); a do Claude, com escrita só
    com aprovação.
  - **Produtos:** vêm da central de estoque.
  - **Novidades:** só por varredura, sem endereço público.
  - **"Chegou a moto":** vira aviso e tarefa para o vendedor, sem template automático.
- **2026-10-29 · Leitura das conversas do SellFlux (fase B), spec `D:\@MR Motos\specs\010-sellflux-leitura\`.**
  Só leitura, a cada 10 min, gravando CSV no formato do 01 (`Chat_ID = sf_<id>`, IA do SellFlux como mensagem
  automática). Primeiro só no sandbox, numa base separada; a produção fica pronta e desligada até o "pode". IA paga
  só com 30 min sem mensagem nova (só nas `sf_`), desligada no sandbox. No teste, a equipe responde o Instagram
  pelo SellFlux: o que é respondido pelo app do Instagram não sai na API.
- **2026-11-01 · O Painel lê já o SellFlux (conversas do Instagram) e mantém a análise dos CSV do ChatGuru**
  (WhatsApp). Palavras do dono: "Quando fizermos a transição do número do WhatsApp para o SellFlux desligamos a análise
  dos CSV." A chave é `MRMOTOS_CHATGURU_CSV=0` (setx, vale sem reiniciar): a vigia e o `atualizar.py` deixam os CSV do
  ChatGuru em `raw/` sem processar; SellFlux, histórico e o resto seguem, e a conferência diária vira rodada completa
  (backup e cadência). Detalhe e produção: `D:\@MR Motos\specs\010-sellflux-leitura\producao.md`.
- **2026-09-22 · CPF e telefone são mascarados antes de qualquer envio à IA**
  (`mascarar_dados_pessoais`, aplicado às mensagens e às transcrições ao montar o texto da conversa).
  Esse texto entra no hash: mudar essa função reclassifica conversas. Reforços novos (nome do chat,
  e-mail, endereço) ficam em `anonimizar_payload` (`operacao_local.py`), que muda só o texto
  enviado e preserva o hash.
- **2026-09-22 · A data da exportação fica fora do hash da conversa.** Exportar de novo não pode
  reclassificar tudo. O hash é versão do prompt + modelo + texto da conversa.
- **2026-09-23 · Até 500 conversas pendentes vão em chamadas diretas; lote (Batch API) só acima
  disso.** O lote é mais barato, mas pode ficar horas na fila; no dia a dia a rapidez vale o custo
  extra (centavos). `LIMITE_CHAMADA_DIRETA`.
- **2026-11-08 · "Atualizar agora" (tela do gerente, spec 019) roda a rodada leve com `MRMOTOS_IA_LIMITE=500`.** Acima
  disso o próprio 02 para sem chamar a API e grava o número em `dados/ia_aguardando.json`; confirmado, vale esse número
  + 10% (no mínimo 50). Enquanto o arquivo existir, toda rodada da vigia (CSV, SellFlux, diária) leva o limite de 500;
  sem lote esperando, as rodadas automáticas seguem sem limite. Revisão de 08/11: antes a rodada seguinte mandava o lote.
- **2026-10-04 · O estoque nunca entra no prompt da IA.** Mudaria o hash e reclassificaria tudo.
  O estoque em texto, sem dado pessoal, fica em `dados/contexto_estoque.md` para outras conversas.

- **2026-11-01 · Respostas dadas pelo app do Instagram vêm do Zernio, pela rota do ig-intel** (`GET /api/inbox/respostas`,
  token `MRMOTOS_IGINTEL_TOKEN_PAINEL`), com a chave `MRMOTOS_ZERNIO_RESPOSTAS=1` (desligada por padrão). Ligação pelo
  IGSID (`from` "ig_<conta>_<IGSID>" do atendimento = `participantId` do Zernio; 61 de 61 em 01/11). Sem duplicar o
  envio do próprio SellFlux: mesma conversa, ±2 min, texto igual. Falha do ig-intel não derruba a leitura do SellFlux.
  Resposta antes do primeiro atendimento no SellFlux ou de quem não tem conversa lá fica fora. Detalhe no `00s`.
- **2026-11-03 · Banco do Painel (`armazem.py`, spec 016) em modo duplo.** `MRMOTOS_PAINEL_BANCO=duplo` e
  `MRMOTOS_PAINEL_RODADA=duplo` gravam no banco e nos JSON; a vigia compara uma vez por dia e a aba Saúde mostra.
  Semana de comparação até 10/11. Voltar atrás: apagar as chaves (os JSON têm tudo).
- **2026-11-07 · Prompt v3.1 sem reclassificar: `VERSAO_PROMPT` fica `v3`; `REVISAO_PROMPT` marca o texto novo**
  (`scripts/02_classificar_ia.py`, fora do hash). O texto melhorado vale só para as próximas classificações, e cada
  uma grava `revisao_prompt` (sem o campo, foi a v3). Por quê: o hash cobre só `VERSAO_PROMPT|modelo|conversa
  formatada`, e reclassificar a base é pago.
- **2026-11-08 · Regras do prompt v3.1** (auditoria às cegas de 166 conversas e revisão de 2.800). Mensagem automática,
  mídia sem texto do vendedor e mensagem não entregue não são resposta humana. Estágio é o mais avançado: valor concreto
  enviado é proposta; contraproposta, desconto ou troca é negociação; na dúvida entre negociação e fechamento,
  negociação. Gargalo: o motivo dito pelo cliente vence; sem motivo, desempata a última fala humana, e follow-up não
  muda o gargalo. `forma_pagamento` é a que o cliente quer usar.
- **2026-11-07 · Camada de revisão da classificação** (`revisao_classificacao.py`, no 03 antes de contar funil,
  gargalos e vendedores): IA < regras dos fatos < revisor válido < venda registrada. A conversa corrigida leva
  `revisao` {fonte, campos com o valor original, motivo} ao `data.js`; a ficha do sandbox mostra o selo "revisado".
  Por quê: corrigir a IA sem chamar a API.
- **2026-11-07 · As regras dos fatos só corrigem contradição provada** (sem_atendimento ou SEM_RESPOSTA_VEND com
  resposta humana; SEM_RESPOSTA_LEAD com o cliente por último; só mensagens automáticas → SEM_RESPOSTA_VEND). Motivo
  dado pelo cliente, VENDA_FECHADA e forma de pagamento nunca mudam por regra; o que pede leitura fica para os revisores.
- **2026-11-07 · Veredito de revisor (`dados/revisao_classificacao.json`) só vale com confiança alta ou média e com a
  conversa igual à revisada** (mesma `ultima_mensagem_iso` e mesmo total de mensagens). Se a conversa mudou, vale a IA nova.
- **2026-11-07 · Venda confirmada no painel vira fechamento/VENDA_FECHADA**, salvo se for de mais de 3 dias antes do
  1º contato (pós-venda, mesma regra do RevendaMais). Venda negada pelo time desfaz o fechamento da IA (volta para negociação).
- **2026-11-08 · Regras de texto do 03 (conversas sem IA):** "nota fiscal" sozinha não é fechamento; "fica" só é
  proposta seguido de valor; "cartão de crédito" é Cartão, não financiamento; só "aprovado/aprovada/aprovou" contam
  como crédito aprovado. Por quê: frases comuns tiravam leads ativos da fila ou inflavam proposta e aprovação.
- **2026-11-08 · Prazo de guarda das conversas: 24 meses sem contato** (sugestão aplicada pelo dono). Rotina pronta:
  `scripts/retencao.py` (`MRMOTOS_RETENCAO_DIAS=730`); ela APAGA a conversa inteira das bases do Painel (não anonimiza)
  e não mexe em vendas nem na auditoria. Sem `--executar` só simula. Em 08/11 nenhuma conversa passava do prazo.
  Fica desligada até existir o modo de anonimizar (antes de nov/2027).
- **2026-11-08 · O nome da moto de interesse é só a moto.** Etiquetas do nome do chat (status, intenção, canal,
  pagamento) saem das pontas do `interesse_tag` (`limpar_interesse_do_chat`, 01); "MT-07" é moto, não Mato Grosso; marca
  e ano não se repetem dentro do modelo (`sem_marca_e_ano_repetidos`, 03, também no modelo da IA). Por quê: a tela
  mostrava "COMPROU XRE", "WHATSAPP" e "Yamaha YAMAHA XJ6 2013 2013" (usabilidade 04/11). Nome do chat e hash intactos.

## Vendas e indicadores

- **2026-11-06 · Botão "Hoje" no topo, e o placar do Atendimento conta pela data da mensagem.** "Hoje" é o dia de
  hoje de verdade, não o da última exportação. "Conversas" e "Mensagens" contam o que cada um mandou no período,
  com cliente antigo junto, como "Mensagens enviadas por usuário" do ChatGuru (modelo conta, erro não; "só modelo" à
  parte). As outras colunas seguem os "Leads novos" (1º contato no período). `atividade_time` (03), `atividadeNoPeriodo`.
- **2026-09-23 · Venda é registrada por botão no painel ("Confirmar venda").** Não há sistema de
  vendas para importar. Ficam em `dados/vendas.json`; resultados de retomada em `dados/retomadas.json`.
- **Venda = compra ou troca confirmada por uma pessoa.** Consignação e venda para a loja não contam.
  O que a IA indica fica em "Vendas a confirmar" até alguém confirmar (`COMO_USAR.md`).
- **2026-11-07 · Venda do RevendaMais ligada à conversa em cascata:** telefone → certo; nome do comprador parecido com
  o do contato e conversa ativa na janela → forte; moto citada + vendedor da venda + janela de 30 dias antes a 3
  depois, candidata única → provável; várias → ambígua (conferir); nenhuma → salão. **Só certo, forte e revisado
  contam como venda; provável aparece à parte, fora das contas** (`vendas_rm.ligar_conversas`, `scripts/ligar_vendas_rm.py`).
- **2026-11-07 · Telefone vale nas variações dos dois lados** (contato, número digitado pelo cliente, número do
  e-mail): com e sem DDD (sem DDD, completa com o da conversa e com o 62) e com e sem o 9. Número digitado em mais de 3
  conversas é da loja ou da equipe e não conta.
- **2026-11-08 · Piso de R$ 1.000 para registrar venda, mantido pelo dono** (`VALOR_MINIMO_VENDA` em
  `sandbox_painel/app.js`, só no formulário; regra 7 de `tests/gravacao_e_valor.js`). Por quê: nenhuma moto sai por menos,
  e abaixo disso quase sempre é "47.9" querendo dizer R$ 47.900.
- **2026-11-08 · Venda de salão conferida (revisado sem conversa) só quando quem conferiu viu todas as candidatas.**
  Na rodada de 08/11, 11 vereditos assim saíram do `dados/vendas_ligadas.json` (o conferente viu 6 de até 43
  candidatas) e voltam como ambíguas na próxima rodada do `scripts/ligar_vendas_rm.py`.
- **2026-11-07 · No Painel a venda ligada entra só como `venda_rm`** {data, vendedor, veículo, ano, método, confiança},
  nunca nome, telefone, placa ou `rm_id`; a venda tem id opaco (HMAC do `rm_id` e do dia com a chave local).
- **2026-11-04 · Canal "Instagram" é só a conversa no direct (SellFlux, `sf_`)**; quem chamou no WhatsApp vindo do
  Instagram vira "WhatsApp via Instagram" (`classify_channel` no 03). Por quê: o direct tem atendimento e respostas
  próprios (SellFlux e Zernio).
- **2026-11-08 · Barra de modalidades da Visão geral:** "Outros / Não informado" = leads fora de Fin, Troca e À vista
  (a união; `contarModalidades`). As três continuam se sobrepondo.
- **2026-10-19 · A fila de oportunidades segue o período do topo pela data da última mensagem** (no
  redesign; substitui a de 23/09, que ignorava o período). "7 dias" mostra quem conversou nos últimos 7 dias,
  mesmo com primeiro contato antigo; "Tudo" mostra a fila inteira. Os cartões da Visão Geral que abrem a
  fila contam na mesma base. Na produção desde a publicação de 2026-10-19.
- **Mesmo segundo: a mensagem do cliente vem antes da do vendedor** ao juntar enviadas e recebidas
  (`00a_juntar_exportacoes.py`). Pedido do dono.
- **2026-10-14 · "🚫 Financiamento negado" é um resultado de retomada que não encerra o atendimento.**
  O cliente ainda pode tentar outro banco, dar mais entrada ou usar avalista. Sem data, o lead sai da
  fila até escrever de novo; com "próximo contato", volta nesse dia. Fica por último na lista para não
  mudar as teclas 1–7 do Atender (`fin_negado` em `RESULTADOS`, no `app.js` e no `servidor.py`).
- **2026-10-14 · Financiamento reprovado tem botão próprio na fila.** Os leads com gargalo Financ.
  Reprovado saem de todo o grupo "Aguardando resposta" (alta e média), para cada lead aparecer em um
  botão só, e ganham o botão "🚫 Financiamento reprovado", com qualquer prioridade e qualquer tempo
  parado. As visões "O que fazer hoje" e "Todas as abertas" continuam mostrando esses leads.
- **2026-10-17 · Mês sem meta cadastrada mostra "Sem meta definida" com um link para definir**, sem inventar meta automática nem exibir percentual fictício.
- **2026-10-17 · Números de conversas, vendas confirmadas e quentes ficam só na faixa de indicadores**, saindo do cabeçalho para não repetir os mesmos números no topo.
- **2026-10-20 · Quadro de metas segue o filtro do topo e conta as vendas do RevendaMais por vendedor.** O vendedor
  vem do e-mail da venda (`vendedor_das_vendas` em `vendas_rm.py`, pelo dia e veículo) e o nome do RevendaMais é ligado
  ao do painel em `vendedorDoPainelPeloRM`; sem par seguro fica numa linha própria. A meta é mensal: ritmo e % só
  quando o período é um mês do dia 1 em diante. A coluna "Só pela IA" saiu do quadro.
- **2026-10-17 · Vendas do RevendaMais (7 dias e mês) e vendas confirmadas pelo time aparecem juntas com rótulo explícito da fonte** em cada indicador.
- **2026-10-21 · Fila "Baixou o preço" (só no sandbox, pedido do dono):** cliente que pediu um modelo cuja última mudança
  de preço foi para baixo nos últimos 7 dias, parado desde antes do dia da baixa, com os cortes do aviso de chegada.
  Quem achou caro (gargalo ou objeção de preço/parcela) vem primeiro. Botão, coluna do Kanban (depois de "Chegou") e
  mensagem pronta próprios; fica fora da "Fila de hoje" até o dono decidir (`baixaRecente`/`quemAvisarBaixa` em `operacao.js`).
- **2026-10-21 · Aviso de cliente quente sem resposta só dentro do painel (sandbox, pedido do dono):** nada é enviado
  para fora. Quentes que escreveram hoje, com a loja aberta, esperando 15 min ou mais (da mensagem ou da abertura):
  faixa no topo, número no título da aba e notificação do navegador se a pessoa permitir e a aba estiver em segundo
  plano (precisa de https, que o `tailscale serve` dá). A base não é ao vivo: o aviso mostra a hora da última exportação.
  "Atender agora" abre o Atender com esses clientes, maior espera primeiro (`alertasQuentes` em `operacao.js`).
- **2026-10-21 · Pós-venda e recompra (sandbox, pedido do dono):** quem comprou (data de `dataDaVenda`) recebe
  satisfação e avaliação (7 a 20 dias), indicação (30 a 59) e oferta de troca (365 a 730), cada etapa uma vez:
  feita quando há registro a partir do 1º dia da janela; janela vencida não volta. Grupo próprio, fora da "Fila de
  hoje", sem o período do topo. Resultado novo `pos_venda` (tecla 9, só para quem está numa etapa; encerra; fora do
  quadro de retomadas), aceito pelo `servidor.py`: a produção só aceita depois de reiniciar o servidor.
- **2026-10-21 · Recontato por motivo de perda (sandbox, pedido do dono):** um grupo "Recontato" com três motivos:
  desistiu por falta e chegou moto parecida (mesma categoria, preço até 10% acima do orçamento, parado desde antes da
  chegada), financiamento reprovado com 30 a 45 dias sem conversa e só pesquisando (`APENAS_CONSULTA`) com 60 a 120.
  Uma vez por janela; fora quem o time encerrou (sem interesse, comprou) ou tem retorno futuro. Sem o período do topo,
  fora da "Fila de hoje" (`recontatoPorPerda`/`quemRecontatar` em `operacao.js`).
- **2026-10-21 · Cadência de follow-up não muda por enquanto.** `scripts/cadencia_retomada.py` mediu 369 follow-ups:
  54% de resposta em 48 h, 7 compras em 21 dias. Nenhuma faixa de intervalo, hora ou dia tem o mínimo provável
  (Wilson, 95%) acima da média, então a cadência 1/3/7/14/21 continua. Pistas fracas: 8 a 14 dias entre toques
  foi o pior (40%) e o 3º toque cai para 30% (23 casos). Repetir com mais toques; o cartão "Quando retomar" mostra.
- **2026-10-21 · Onde investir em anúncio (sandbox, pedido do dono):** cartão na aba Motos. Canais: conversão com venda
  real, só compradores com 21+ dias desde o 1º contato, sem o período do topo; selo "rende mais/menos" só quando a faixa
  de Wilson (95%) não cruza a média. Motos: cliques no WhatsApp por visita no site (dados da sessão do site): "impulsionar"
  (menos visitas que a média e 2x os cliques) e "rever anúncio" (1,5x as visitas e metade dos cliques). Base real em
  21/10: 3.181 compradores, 45 vendas (1,4%); Instagram 3,1% "rende mais" por pouco (6 vendas); 48% sem origem.
- **2026-10-21 · Estoque em dinheiro (sandbox, pedido do dono):** cartão na aba Motos. Lista de compra e captação dos
  que perderam por falta de moto (período do topo), por modelo e faixa (as mesmas `FAIXAS_PRECO` da tabela de giro, agora
  em `operacao.js`): valor procurado = perdidos × preço de referência (mediana das unidades que passaram pela loja; sem
  elas, o orçamento do cliente), não faturamento perdido. Ação: já tem → chamar de volta; cliente oferece → captar;
  2+ perdidos → comprar. Reduções de preço: interessados novos 14 dias antes × depois e venda em 30 dias.
- **2026-10-21 · Visual Apple adotado no sandbox_painel (pedido do dono: um ambiente de teste único antes da
  produção).** `apple.css` por cima do `style.css` (paleta convertida para as cores da Apple), `apple-shell.js` (barra de
  abas no celular), menu em seções (Vendas, Loja, Equipe), fonte do sistema no lugar da Inter, modo Atender e conversa
  no formato do WhatsApp do iPhone (`conversaWhatsApp`). Menu continua recolhido abrindo ao passar o mouse (19/10).
  A cópia `sandbox_hig/` (porta 8769) ficou superada. Vem junto a correção do botão Match C2B2C (ramo `claude/hopeful-cerf-a9f4b2`).
- **2026-10-21 · Publicar o sandbox só com `test_sandbox_navegador.py` verde no CI.** Ele abre o sandbox no Chromium
  (computador e celular) com a base sintética e o relógio do navegador fixo em 22/09/2026 17:40 e confere visual Apple,
  grupos novos, aviso de quentes, Atender, conversa, aba Motos, menu e tema claro (`tests/sandbox_verificacoes.js`).
  A base ganhou casos fixos (`CASOS` em `tests/sintetico.py`), com sorteio próprio para não mudar o resto da base.
- **2026-10-21 · Ajustes do dono no sandbox:** Metas do mês é a 3ª aba do cartão do time (Ranking, Placar, Metas; o cartão
  separado saiu); filtros de prioridade e janela da fila começam recolhidos; trocar de tela abre do topo; no menu recolhido
  um traço fica no lugar de Vendas, Loja e Equipe; meia lua do SLA no centro, com o texto só ao passar o mouse; safras e
  movimentação da loja na largura toda; gráficos de categoria, marca e ano com 260 px.
- **2026-10-22 · Segunda rodada do dono no sandbox:** Visão Geral em duas vistas, "Hoje" (pulso e sinais) e "Análises"
  (números do período e gráficos), lembrada por navegador; fila sem o bloco de indicadores (os atalhos já contam) e com
  os atalhos quebrando linha; origem e validade dos dados num balão do ponto de conexão (na página só o aviso de dados
  velhos); sinais como lista no estilo Ajustes; menos subtextos explicativos (os que repetiam o título ou ensinavam a clicar).
- **2026-10-22 · Vistas nas páginas, com submenu no menu lateral:** Oportunidades (Fila | Resultados), Estoque (À venda |
  Movimento), Motos (Procura | Compra e investimento) e Atendimento (Time | Qualidade), além da Visão Geral. As vistas são
  blocos `data-visao-grupo` no `index.html`; seletor e submenu (só embaixo da página aberta) saem deles no `interface.js`.
  Nos atalhos da fila, o selecionado fica azul nos dois temas e "Aguardando" fica sempre em laranja.
- **2026-10-22 · Clicar numa página do menu abre sempre a primeira vista dela** (o navegador não lembra a vista); o
  submenu abre a outra direto. Nesse dia o sandbox foi publicado na produção a pedido do dono (cópia anterior em
  `_obsoletos/painel_publicado/2026-10-22_113701/`, `--voltar` devolve).
- **2026-10-17 · No Kanban da fila, cada lead entra em uma única coluna, com colunas iguais aos botões da fila e as mesmas regras de `filtrarOportunidades`**, para a lista e o Kanban nunca discordarem.
- **2026-10-17 · O tema padrão do painel segue o sistema operacional (`prefers-color-scheme`)** quando o usuário ainda não escolheu manualmente.

- **2026-11-08 · "% até 15 min" em minutos úteis, sobre as 1ªs respostas humanas (spec 019 A)** (`respostaRapidaUtil`,
  `operacao.js`): uma conta só para o velocímetro, o cartão e o placar. Quem ficou sem resposta aparece à parte, fora da
  taxa (o placar contava o tempo corrido e o velocímetro misturava duas bases).
- **2026-11-08 · Vendas do time pela data da venda em todo o painel (spec 019 A)** (`vendasPelaData`/`vendasDoMes`): venda
  confirmada sem data não entra em período nenhum (antes caía no dia do 1º contato). "Vendas destes leads" dos canais
  continua sendo a conversão dos leads do período. No gráfico semanal, venda de antes do eixo conta no selo e não estica o eixo.

## Acesso e equipe

- **2026-09-22 · Acesso remoto só pela Tailscale**, com login por usuário (PBKDF2). Não há
  publicação na internet aberta.
- **2026-09-23 · Login pode ser ligado a um vendedor do ChatGuru**; o painel abre na fila dele.
  Com escopo "carteira", ele só vê as próprias conversas, e o ranking de templates de retomada fica
  vazio para ele (testado em `tests/test_servidor.py`).
- **2026-10-16 · Vendas e devoluções lançadas no RevendaMais são série própria nos gráficos** (semanal,
  tabela de modelos, movimentação da loja): pela data da operação, sem depender da IA nem dos filtros
  de leads, e escondidas para o login de carteira. A ligação de cada venda com a conversa segue a cascata
  de 2026-11-07 (em Vendas e indicadores).
- **2026-10-16 · Venda do RevendaMais com o telefone da conversa conta como venda confirmada** (pelo
  WhatsApp), se a compra foi a partir de 3 dias antes do 1º contato; antes disso é pós-venda e não conta.
  A decisão do time na ficha prevalece. Do alerta por e-mail fica só dia, vendedor, veículo, ano e o HMAC
  do telefone (`vendas_rm.py`); margem e valores ficam de fora por enquanto.
- **2026-10-23 · Alerta do RevendaMais só vale com o From do RevendaMais e DMARC aprovado pelo Gmail**
  (`do_remetente` e `autenticado_pelo_gmail` em `vendas_rm.py`): o primeiro `Authentication-Results`
  tem de ser do `mx.google.com` com `dmarc=pass` e `header.from=revendamais.com.br`. Os alertas reais
  passam (conferido pelo dono em 23/10); o domínio usa DMARC `p=NONE`, então e-mail falso pode chegar à caixa.
- **2026-10-16 · Gerente ligado a vendedor define metas e liga/desliga vendedores** (`_eh_gerente` no
  servidor, `gerenteNoPainel()` no painel) e abre o painel da loja toda, não a própria fila.
- **2026-10-16 · A conta "Marcelo - Análise de Chats por IA" conta como atendente** (primeira resposta,
  responsável e ranking); antes era tratada como conta de sistema e ignorada.
- **2026-10-16 · Login de carteira só baixa a lista fechada `ARQUIVOS_DO_PAINEL`** (`servidor.py`), não
  qualquer arquivo da pasta; `.tmp` e caminhos com `:` não saem para ninguém, e as cópias temporárias
  de `data.js`/`mensagens.js` são gravadas em `dados/`. `--sem-senha` só atende Host local. Origem:
  auditoria de segurança de 2026-10-16 (pistas 1 a 3).
- **2026-10-15 · Gerente continua gerente mesmo ligado a um vendedor.** Regra única no servidor
  (`eh_gerente`): marcado como `gerente` (`--gerente USUARIO sim`) ou o do dono (`marcelo`, pelo nome). O
  painel recebe isso em `/api/eu` e usa `gerenteNoPainel()` para mostrar o campo "Responsável atual",
  o consumo do time e o Histórico da IA.
- **2026-11-01 · Carteira é o padrão do vendedor e gerente só marcado (auditoria P-04, `specs/015`).** Login ligado
  a vendedor vê só a carteira dele, salvo gerente ou `--escopo USUARIO equipe`; login sem vendedor não vira mais
  gerente sozinho. Na produção vale depois de reiniciar: antes, marque com `--gerente` quem precisa de metas.
- **2026-11-03 · Vendedores entram só pelo e-mail no veredus, cada um na própria carteira.** Logins `aliny`,
  `george`, `joaonoel` e `mateus` ligados ao vendedor, escopo carteira, com senha aleatória descartada (não entram
  pela senha). E-mails em `MRMOTOS_ACESSO_EMAILS`. O Painel ganhou aplicação própria no Access ("veredus - painel",
  política "Painel - equipe"); `MRMOTOS_ACESSO_AUD` aceita só ela, então o login do Dossiê não abre mais o Painel (P-07).
  A porta padrão continua só com o Marcelo: o Dossiê aceita qualquer e-mail que passe por ela.
- **O responsável por uma conversa é o autor da última mensagem humana enviada**
  (`responsavel_inferido`, `operacao_local.py`). Quando alguém assume sem mandar mensagem, o gerente
  corrige pelo campo "Responsável atual" da ficha.
- **2026-10-05 · O painel do Dossiê fica sem senha na tailnet.** Escolha consciente do dono, sabendo
  que a rede é compartilhada com outras duas pessoas. Não propor senha; no máximo descrever o risco.
- **2026-11-08 · Login sem vendedor e sem ser gerente vê só os números do time (spec 019, decisão do dono).** `/api/eu`
  devolve escopo `time`; o `data.js` sai sem conversas (com `acesso` e `resumo_loja`), ficha e registros negados, até o
  gerente ligar o login a um vendedor. Gerente sem vendedor segue vendo a loja. Na tela (revisão de 08/11): não é gerente
  (`gerenteNoPainel` olha o escopo); só a Visão Geral com o cartão do `resumo_loja` ("Peça ao gerente...") e o Estoque.
- **2026-11-08 · O gerente desliga e religa um login pela tela, sem apagar** (`desligado` em `painel_usuarios.json`,
  que a troca de senha não tira). Cai na hora, até pelo veredus. Ninguém desliga o próprio nem o do dono; o acesso de
  outro gerente só o dono muda.
- **2026-11-08 · Fila "Sem dono": lead que chegou nos últimos 7 dias (contados por dia, da data de referência do
  painel), sem mensagem de ninguém do time, sem transferência e sem venda;** e o cliente de quem saiu (dono desligado
  ou deixado "Sem vendedor") que escreveu de novo depois disso, nos últimos 7 dias, sem resposta. "Assumir" grava a
  transferência em `ajustes_leads` (`responsavel`, `responsavel_em`, `responsavel_por`, `assumido`), só se ainda na
  fila. A lista sai sem nome e telefone.
- **2026-11-08 · Redistribuir só a carteira de vendedor desligado**: alta antes de média, a mais recente primeiro, em
  rodízio entre os vendedores com login ligado e ativo (ordem alfabética, ou os que o gerente escolher). O resto das
  abertas vai para "Sem vendedor" (spec: "o resto vai para Sem dono"; corrigido na revisão de 08/11, que antes o
  deixava com quem saiu); as encerradas (venda, perda) ficam no histórico dele. A gravação confere a assinatura da prévia.
- **2026-11-08 · Leitura auditada sem dado pessoal**: abrir a conversa grava o id (id que não é do painel vai como
  hash), login certo e errado com o IP (nome que não existe fica de fora), exportar com "N linhas". Com teto (revisão
  de 08/11): por login e minuto, até 20 leituras negadas ou de id fora do painel viram linha (de id fora, 5 de amostra);
  o resto sai num total (`leituras_poupadas`) quando o minuto vira. Por quê: cada id inventado gravava uma linha.
- **2026-11-08 · A tela do gerente (Atendimento › Gestão, `sandbox_painel/gerente.js`) troca os comandos no computador do
  servidor**: acessos, horário da loja, folgas, clientes de quem saiu e a lista Sem dono; "Atualizar agora" fica em
  Atualizações e pendências. A tela não oferece o que o servidor recusaria (o próprio acesso, o do dono), e o lote pago da
  IA pede o número na tela e um "Sim, mandar N". A faixa "Sem dono" da fila some quando vazia (pouco texto para o vendedor).
- **2026-11-08 · O horário que a tela usa vem do servidor** (data.js `horario_loja`, o de hoje), dia a dia; sem ele, o
  de fábrica. "Fora do horário" e o aviso de quentes olham o dia de cada um.
- **2026-11-08 · POST de outro site é recusado, também no `/api/login` (spec 019 F):** vale o `Sec-Fetch-Site` do
  navegador (`same-origin` ou `none`); sem ele, o `Origin` tem de ser o `Host` (ou o `X-Forwarded-Host` vindo de
  127.0.0.1, do Tailscale ou do túnel); sem `Origin`, não é navegador e segue. O cabeçalho `Server` é só "Painel", sem a
  versão do Python.

## Estoque e Dossiê

- **2026-10-20 · O site da loja migrou para Astro/Cloudflare Workers (endereços `/motos/`), e o estoque é lido pela API `/api/estoque.json`** (`00b_estoque.py`). Traz todas as motos em uma requisição só com km e documentação, mantendo fallback de HTML. O histórico migra `/produtos/` para `/motos/` sem perder dias de anúncio nem preços anteriores, e `estoque_central.py` normaliza os links para cruzar com o Dossiê sem duplicar.
- **2026-10-04 · A fonte de verdade do estoque é o Dossiê** (site da loja + alertas do RevendaMais),
  lido em modo somente leitura por `estoque_central.py`. O scraper do site (`00b_estoque.py`) segue
  como complemento e histórico.
- **2026-11-01 · Um leitor do site só: o histórico do estoque passa para o Dossiê** (specs/012, item 1b). Com
  `MRMOTOS_ESTOQUE_HISTORICO_FONTE=dossie` o `00b` não lê o site: copia `GET /api/estoque/historico` (mesmo formato
  do `estoque_historico.json`) para `dados/estoque_historico_dossie.json`, e as motos vêm só do retrato do Dossiê.
  Sem a chave, tudo como antes. A chave é lida do registro (setx) antes do ambiente: liga e volta sem reiniciar.
- **2026-10-05 · O Dossiê é mantido ligado pelo `dossie_motor.py`, dentro do servidor do painel.**
  As tarefas agendadas do próprio Dossiê não são instaladas (fariam o trabalho em dobro).

## Avaliado e não adotado

- **2026-10-14 · API CredPro (simulação de financiamento em vários bancos) não entra no painel por
  enquanto.** Exige CPF do cliente e as credenciais da loja em cada banco, e o painel não guarda CPF.
  No máximo um piloto pequeno no ambiente de testes. Alternativa preferida: um pré-simulador de parcela
  próprio (tabela Price com taxas definidas pela loja), sem CPF nem terceiros.
- **2026-10-16 · Teste de nova interface (UX v2, páginas `*_teste` e `preview_ux_v2`) descartado pelo dono.** Está em
  `_obsoletos/dashboard/` e `_obsoletos/tests/`. Não retomar sem o dono pedir.
- **2026-11-08 · Várias lojas ficam fora deste projeto (spec 019, decisão do dono).** Não propor separação por loja.
- **2026-11-08 · Não fazer no celular: puxar para atualizar, trocar de tela deslizando, gesto que encerra lead e deslize
  na borda da tela (spec 019 D).** A borda é do sistema (voltar), e encerrar lead por engano não tem volta fácil.

## Backup

- **2026-09-23 · Backup semanal 7-Zip criptografado** no disco de backup, com teste de restauração
  antes de apagar cópias antigas. A senha é do dono (`MRMOTOS_BACKUP_SENHA`).
- **2026-11-08 · Todo `.py` da raiz entra no backup** (`INCLUIR`; `test_backup_leva_todo_modulo_python_da_raiz`).
  Antes, um servidor restaurado só do .7z não abria: faltavam visitas_site, saude_geral, acesso_cloudflare e outros.

## Redesign do painel (sandbox)

- **2026-10-19 · O redesign foi publicado na produção a pedido do dono** (`scripts/publicar_painel.py`). A interface
  anterior está em `_obsoletos/painel_publicado/2026-10-19_203806/`; `--voltar` a devolve.
- **2026-10-19 · O redesign segue `docs/roteiro_redesign_painel.md`, na branch `redesign/painel-saas`.**
  O código do sandbox é versionado; as cópias de dados (`sandbox_painel/_*/`) não. Base visual antes
  de telas novas: fonte mínima de 12 px na escala de tokens, ícones só do sprite SVG (`ic()`), nunca
  emoji como ícone, e menu lateral no lugar da fileira de abas.
- **2026-11-08 · O sandbox não copia login nem segredo, e a cópia de dados reais não fica no disco (LGPD).**
  `ARQUIVOS_COPIADOS` é lista fechada de registros da equipe; os logins são `usuarios_teste.json`, criado a cada
  início. Com dados reais, `_dados_teste/` e o `juntado/` do SellFlux saem ao iniciar e ao sair; derrubado à força,
  `python servidor_sandbox.py --limpar`. A base sintética guarda as gravações (sem dado real).
- **2026-10-19 · Modo atendimento, nesta ordem: Resumo da conversa (em destaque índigo), Últimas mensagens,
  Mensagem sugerida, Contexto do cliente e "O que aconteceu?".** O dono usa a tela dividida com o ChatGuru
  (uma coluna); em tela cheia o "O que aconteceu?" fica fixo à direita. Texto em 14 px; títulos e detalhes em 12 px.
- **2026-10-19 · Tela "Histórico da IA" desligada** (`HISTORICO_IA_ATIVO = false` em `app.js`; o código fica).
- **2026-10-19 · Menu lateral começa recolhido e abre ao passar o mouse**; "Fixar menu aberto" deixa sempre aberto.
- **2026-10-19 · Card de vendas da Visão Geral acompanha o filtro de período** (barras por dia, semana ou mês,
  `baldesDoPeriodo`); o selo do mês e a meta continuam mensais. Canais: só o gráfico, valores no centro ao passar o mouse.
- **2026-10-19 · Ranking (nota da IA) e Placar operacional ficam num card só, com seletor, Ranking primeiro.**
  Superada em 08/11 (specs 018 e 019 C): o card do Time tem Avaliação do atendimento, Placar e Metas, sem ranking.
- **2026-10-19 · Dois números para a fila, um por nome:** "Fila de hoje" (cartão Tarefas, botão Atender e visão
  padrão da fila: alta e média, até 7 dias, 4 grupos) e "Quentes" (selo do menu e indicador: esperando resposta,
  alta, até 7 dias). Antes eram 166, 213 e 332 para coisas parecidas. Definições em `conceitos.md`.
- **2026-10-19 · Todo card com tabela ou gráfico tem botão de tela cheia** (`initTelaCheia` em `interface.js`); Esc,
  clique fora ou o botão voltam o card ao lugar.
- **2026-10-19 · Sem simulador de financiamento (Tabela Price) no painel:** taxa e entrada eram inventadas. Na ficha
  e no atendimento fica só a sugestão de motos mais baratas do estoque quando o crédito foi reprovado.
- **2026-10-19 · A ordem da fila só muda pela "chance de compra" depois de passar no teste de volta no tempo**
  (`scripts/chance_compra.py --backtest`; regra de adoção no roteiro, seção Inteligência de dados). No 1º
  teste não passou: ganho pequeno com só 24 compradores.
- **2026-10-26 · Setas na ficha pelo Explorar Leads e por Oportunidades (pedido do dono):** a ficha passa para o contato
  anterior/próximo com ← → ou ‹ › ("3 de 120"), na ordem e nos filtros da tela, sem dar a volta no fim. Nas tabelas, a lista
  inteira (todas as páginas; ao fechar, a página é a do último visto); no quadro de Oportunidades, a coluna do cartão.
  Aberta de outro lugar (busca, estoque, atendimento) não tem setas.
- **2026-10-27 · Foto do card do Estoque sempre quadrada, cortada no centro (pedido do dono):** o site passou a ter fotos
  em vários formatos e os cards ficavam de alturas diferentes. Teste em `tests/sandbox_verificacoes.js` (8b).
- **2026-10-28 · Card do Estoque mais enxuto, com PDF baixado direto (pedido do dono):** um selo só na foto, o mais urgente
  (confirmar no site > sem post/nunca postada > parada > vista sem contato > pouco vista > chegou; os outros no título, com
  "+N"); quadro fixo com interessados, site (7 dias) e Instagram (soma de todos os posts, número curto como "48,5 mil");
  botões Baixar PDF, Compradores, Anúncio e Posts (abre a ficha, abaixo); Dossiê numa linha curta. Sai o selo "giro rápido" (marcava só a moto
  recém-chegada). O PDF baixa sem abrir outra página; recusa do servidor vira aviso. Testes em `tests/card_estoque.js` e
  `tests/sandbox_verificacoes.js` (8c).
- **2026-10-28 · Ficha da moto no painel lateral (pedido do dono):** o clique no card (e no nome) abre a ficha, não mais o
  anúncio; ela traz todos os avisos escritos, o dossiê (PDF, mensagem, "Abrir no Dossiê"), a procura (filtro e site em 7
  e 30 dias) e todos os posts do Instagram. O botão "Post" do card virou "Posts (N)" e abre a ficha nessa parte. O "mais
  visto" é o post de maior alcance (pessoas diferentes; dá para comparar reels com carrossel), não o de maior lift: em
  28/10, o lift apontava um carrossel em 7 das 21 motos com post. Posts e capas lidos do ig-intel só quando a ficha abre.
- **2026-11-04 · Celular, duas rodadas aprovadas pelo dono** (c61db86 e 7ec7a18, publicadas em 04/11; no computador nada
  muda): só a linha do título fica presa no topo; fila com busca e "Ajustar" numa linha e cartão compacto; Atender em uma
  coluna com o botão fixo "O que aconteceu?"; botões com nome; balão só com mouse; Kanban só fora do celular. O item 7
  (Estoque no celular) espera o dono.
- **2026-11-08 · Celular premium (spec 019, frente D):** até 768 px, uma cor só de atenção (`--cel-acao`, a laranja da marca)
  para "precisa de ação"; seleção e botão principal em `--cel-forte` (preto no claro, branco no escuro). Hoje com a "Fila
  de hoje" herói (o mesmo número do Atender), os próximos 7 dias com as retomadas e 4 cartões de atenção; "Por dia" na
  fila (agenda da semana, iniciais e nunca foto); Atender em passos (1 ler, 2 responder, 3 registrar), problemas comuns
  e "Travei" que não gravam nada; motos da ficha lado a lado com o "por que"; Estoque com chips, "Ajustar" e ficha em
  tela cheia. No computador nada muda (`app.js`, seção CELULAR; `style.css`, seção 20). "Por dia" mostra só a agenda (as
  faixas Sem dono e Voltar a chamar voltam com "Lista", que é como a fila abre).
- **2026-11-08 · Gestos (`gestos.js`):** só atalho de botão visível (o motor clica nele); arrasto pode começar em botão
  (no Atender eles cobrem metade do cartão), não em campo nem em faixa com `data-sem-arrasto`; a hora vem do
  `timeStamp` do evento. Card da fila que revela ações fica atrás de `Gestos.chaves.cardDaFila` (desligada): o aviso com
  Desfazer da frente C já está junto desde a `time/saas-base3`; ligar é decisão do dono.
- **2026-11-08 · Busca por telefone (lista de Leads e Ctrl+K) compara também DDD + 8 últimos dígitos**
  (`digitosTelefone`/`telefoneCasa` em `app.js`, mesma regra de `vendas_rm.normalizar_telefone`): o formato antigo do
  WhatsApp, sem o 9, e o novo se acham. A comparação crua continua.
- **2026-11-08 · O estoque do lead aceita também a moto cuja chave de `cruzarEstoque` é a do lead** (`motoServeAoLead`,
  recalculado em `aplicarVendas`); pela chave vale a marca do modelo (`MODELOS`), como no lado da moto. Por quê: o lead
  de "CB600F" perdia a "CB 600F Hornet" do site.
- **2026-11-08 · Card e ficha da moto mostram quantos buscam moto parecida ao todo**
  (`clustersCompradoresMoto().totalCategoria`); o Radar segue listando os 5 mais recentes.

- **2026-11-08 · Acabamento da tela (spec 019 C):** aviso (toast) com Desfazer substitui `mostrarAviso` e o `confirm()` do
  que dá para desfazer (venda, registro de retomada); "Apagar o meu último registro" continua com `confirm()`. Sem ranking:
  placar, boas práticas, metas e retomadas em ordem alfabética sem cor por pessoa; o vendedor vê a própria linha e o login
  sem vendedor e sem gerente só o time (`verLinhaDe`). Ctrl+K com comandos; J/K/Enter/R na fila; sem animação nos dois.
- **2026-11-08 · Uma folha de estilo só, com tokens (spec 019 B):** `style.css` em camadas (tokens → base → componentes →
  telas), `apple.css` vazio até sair de `login.html`, `primeiro-acesso.html` e das listas do servidor. Cor, raio, sombra,
  curva e duração só de token; tema claro só troca tokens; `!important` só em utilitários, movimento reduzido e canvas.
  Regras conferidas em `tests/test_design_system.py`. Mover regra entre camadas muda a cascata: só com prints iguais.
- **2026-11-08 · Kanban fica só leitura no computador (spec 019, decisão do dono).** Arrastar não muda o cliente; o
  registro é pela lista, pela ficha ou pelo Atender. No celular não aparece (decisão de 04/11).
- **2026-11-08 · Dois guias de uso (spec 019 I):** `docs/guia_vendedor.md` (uma página, frases curtas, gesto sempre com o
  botão equivalente) para o vendedor e `COMO_USAR.md` para o gerente e o técnico. Tecla, tela ou botão que muda atualiza
  os dois. Por quê: o `COMO_USAR.md` divergia da tela (teclas, "Ir para", fila "ignora o período") e o relatório de
  usabilidade de 04/11 deu 2,5 à ajuda (F18).
- **2026-11-09 · Relatório do dia é subpágina da Visão Geral (pedido do dono).** Visão › Relatório do dia, só para o
  gerente (`gerVisibilidade`), e não mais aba do cartão do Time no Atendimento. No celular, o seletor de vistas rola de
  lado dentro dele (como os períodos) quando os nomes não cabem; a página não anda de lado.
- **2026-11-09 · Sem o registro, a lista não é exportada.** "Exportar fila" e "Exportar CSV" (Leads) avisam o servidor
  antes de baixar (`baixarCSV` → `POST /api/registro/exportou`, telas `fila` e `analise`); se o registro falha, o arquivo
  não sai e a tela avisa. Por quê: é a única saída em massa de nome e telefone, e a rota existia desde a spec 019 F sem
  nenhuma tela chamá-la. Aprovado pelo dono com o pacote de consertos da análise de 09/11.
- **2026-11-09 · O sinal "Perdas por falta de retorno da loja" não cita vendedor** (saiu o "Principal: Fulano (N)",
  que todo login via). É o "sem ranking" de 08/11 aplicado ao último lugar que faltava; quem quer ver de quem são abre
  "Ver conversas".
- **2026-11-09 · "Até 15 min úteis" (Placar, velocímetro) e "No prazo" (Avaliação, jogo) continuam duas contas.** A
  primeira aceita qualquer 1ª mensagem; a segunda, só resposta com conteúdo. As dicas das três telas agora dizem isso.
  Os rótulos das duas réguas não mudaram.
- **2026-11-09 · Nomes de tela sem jargão (decisão do dono):** "SLA & Atendimento" → "Tempo de resposta"; "Match de
  estoque" → "Moto que chegou para o cliente"; "Plantão fora de hora" → "Escreveram com a loja fechada" (e "Atender
  plantão" → "Atender esses clientes"); "C2B2C" → "Comprar de cliente". **"Follow-ups" e "Score" ficam como estão**
  (o dono quis manter). No código os nomes `plantao`, `match` e `captacao` não mudam.

## Jogo do atendimento (sandbox)

- **2026-11-08 · Jogo do atendimento v1, piloto, chave `MRMOTOS_GAMIFICACAO` (vazio, `sombra` ou `1`).** Meta do time
  em degraus (base 37% + 3 pontos na 1ª semana, + 2 por semana; início padrão 23/11); estrela só em "resposta" (conteúdo
  em até 15 min úteis, lead com a loja aberta) e "retomada" (chamar de novo até o 2º dia trabalhado). Ritmo e roteiro só
  informam o gerente. XP, níveis e mural ficaram para depois (complexidade e piloto curto). Meta e réguas trocadas pela
  v1.1 (2026-11-08, seção "Avaliação do atendimento").
- **2026-11-08 · O item individual conta só o lead que chegou com a loja aberta**; a fila da noite fica com o time.
  Por quê: quem faz plantão ganharia de graça.
- **2026-11-08 · Lead fora do prazo é falta dividida entre quem estava atendendo na hora** (mandou mensagem até 60 min
  antes ou depois). Por quê: tira o incentivo de deixar o lead de 14 min para o colega sem punir quem estava fora do
  WhatsApp; dividir entre todos do dia deixava o vendedor de pouco volume com 0% em todas as semanas.
- **2026-11-08 · Escala do jogo: todo vendedor trabalha nos dias de loja aberta, menos as folgas de `dados/folgas.json`**
  (registradas pelo gerente). Sem mensagem no dia não é folga: dava para salvar a sequência ficando calado.
- **2026-11-08 · Registro de retomada sem mensagem vale no máximo 1 a cada 3 acertos da semana**; o que passar conta como fora.
- **2026-11-08 · Em `sombra` o bloco do jogo vai só para `dados/gamificacao_sombra.json`, nunca para o `data.js`.**
  Ligar com `1` só depois de reiniciar o `servidor.py` com o filtro `bloco_da_carteira`.
- **2026-11-08 · Horário da loja em `dados/horario_loja.json`, por versões que começam numa segunda** (a próxima, nunca
  a semana em curso: regra nova só na segunda). Cada dia usa a versão que valia nele, então semana passada não muda;
  domingo fica fechado (a semana do jogo vai de segunda a sábado); horas inteiras. Lido pelo jogo, pela avaliação, pelo
  01 (minutos úteis) e pela inteligência (`gamificacao.faixa_do_dia`) e entregue à tela (`horario_loja` no `data.js`).
- **2026-11-08 · Folgas pela tela (`/api/folgas`, só gerente), de 60 dias atrás a 1 ano à frente.**

## Avaliação do atendimento (spec 018)

Pedido do dono em 08/11: unificar a avaliação e o jogo, com venda confirmada e "cada um responsável pelos seus atos"
mesmo com troca de vendedor. Spec: `D:\@MR Motos\specs\018-avaliacao-unificada\spec.md`. Texto para o time: `docs/jogo/`.

- **2026-11-08 · Uma régua só: a Avaliação do atendimento (`avaliacao.py`) substitui o ranking pela nota da IA** e
  alimenta o jogo (o jogo lê dela as taxas de resposta e retomada). Calculada sempre, com ou sem `MRMOTOS_GAMIFICACAO`;
  12 semanas congeladas em `dados/avaliacao_estado.json`. Por quê: dois números diferentes para a mesma coisa.
- **2026-11-08 · Venda conta para quem fechou** (vendedor do RevendaMais; sem ele, o da venda confirmada no painel). Quem
  mandou mensagem com conteúdo na conversa nos 30 dias antes ganha **assistência**, visível no cartão. Os dois sistemas
  com vendedores diferentes: vale o RevendaMais, marcado "conferir". Provável e pós-venda não contam (decisão do dono).
- **2026-11-08 · Venda entra na meta do time e no cartão (vendas e assistências), sem estrela individual.** Por quê: a
  comissão já paga a venda, e estrela por venda incentiva disputa de cliente (pesquisa, Chan, Li & Pierce).
- **2026-11-08 · A nota do atendimento é o checklist por vendedor** ("X de Y passos" = feitos ÷ aplicáveis). Cordialidade e
  clareza ganham régua com exemplos e ficam só como informação do gerente (o servidor tira da carteira); proatividade
  sai da tela, mas continua no schema da IA. Por quê: as notas quase não variam (49% das cordialidades são 8).
- **2026-11-08 · R1–R4 (cada um pelos seus atos):** ato positivo → quem mandou a mensagem; omissão → responsável no
  momento (transferência do gerente desde `responsavel_em`, senão o último que escreveu), e de folga → time; lead fora do prazo →
  falta dividida (regra do v1); login de análise do dono, app do Instagram sem nome e inativos → só no time (na fila e
  no responsável o login do dono segue atendente, decisão de 16/10).
- **2026-11-08 · R5, checklist:** IA por vendedor (classificação nova) > conversa de um vendedor só > regra de evidência
  (pelas mensagens de cada um). Passo sem evidência em ninguém fica com o time. "Não" só pesa para quem teve atendimento
  substancial; quem só cobriu ganha o passo e não perde nada.
- **2026-11-08 · R7, contestação:** o vendedor contesta um ponto dele até 7 dias depois de a semana fechar (segunda, 12h);
  o gerente decide; aceita, a falta vai para o time e a semana congelada daquela pessoa é refeita, marcada "corrigida".
  Por quê: LGPD art. 20 (revisão humana de decisão automática).
- **2026-11-08 · Sem ranking, sem posição, sem medalha, nada em vermelho para uma pessoa.** O gerente vê o time em ordem
  alfabética, com faixas fixas; o vendedor vê só o próprio cartão e o time em percentual (some com menos de 3 pessoas).
- **2026-11-08 · Nome que vale é o do painel; o mapa `dados/vendedores_nomes.json` liga os nomes do RevendaMais e do
  SellFlux.** Casamento ambíguo → a venda fica só com o time e aparece "nome sem dono"; sem par (salão) → ganha com o
  próprio nome. Gerado por `scripts/gerar_nomes_vendedores.py` (sem flag só mostra) e editável pelo gerente.
- **2026-11-08 · Calendário do dono:** semana sombra 16–21/11; piloto em etapas a partir de 23/11 (resposta, meta e dias
  limpos; 07/12 retomada; 14/12 desafio; 21/12 evolução, segunda depois da revisão); decisão provisória 19/12;
  confirmação 04–30/01/2027. Regras de decisão pré-registradas em `docs/jogo/piloto.md`.
- **2026-11-08 · Jogo v1.1 com as réguas da calibração** (12 semanas reais, `PADROES` em `gamificacao.py`): meta do time
  parte de 30% e sobe 2 pontos só depois de batida em 2 das últimas 3 semanas, nunca desce, semanas atípicas não contam;
  estrelas de resposta 25/35/45% e retomada 5/10/20% (refazer em 30/11); dia limpo com tolerância 2, coringa 1 e cliente
  esquecido contado uma vez; prêmio proporcional aos dias trabalhados.
- **2026-11-08 · Nada pago para o passado:** a marcação do checklist por vendedor pela IA só vale nas próximas
  classificações (campo opcional; `VERSAO_PROMPT` e o hash não mudam). O passado usa a regra de evidência, conferida
  contra 150 conversas com troca (todos os passos com 85% ou mais de acerto).
- **2026-11-08 · Checklist por vendedor: o 02 relê o histórico inteiro uma vez só** (classificação de antes da v3.2);
  depois vale a lista parcial da IA, e quem ficou fora dela cai na regra de evidência. Por quê: senão a conversa iria
  inteira para a IA a cada mensagem nova, para sempre (custo).
- **2026-11-08 · Venda que chega depois do fechamento conta na semana da data da venda**, só acrescentando (marcada
  "chegou depois"), uma vez por conversa (assistência: uma por pessoa e conversa). Por quê: venda lançada ou ligada
  depois sumia da semana congelada.
- **2026-11-08 · Checklist contestável na semana aberta, com id sem o horário** (`semana|roteiro|chat_id|vendedor`).
  Por quê: o id levava a última mensagem da pessoa e a contestação ficava órfã quando ela escrevia de novo.
- **2026-11-08 · Transferência do gerente vale de `responsavel_em`** (o servidor grava só quando o responsável muda),
  não do `em` do ajuste, que muda a cada correção.

## Inteligência comercial (spec 019)

- **2026-11-08 · Venda confirmada na inteligência = `vendas.json` confirmada (negada anula) ou `venda_rm` certo, forte
  ou revisado**; leads medidos desde a 1ª venda lida do RevendaMais até 21 dias atrás. Por quê: antes dessa data a venda
  não aparece e o lead pareceria não ter comprado. Detalhe e formato do bloco em `docs/inteligencia_comercial.md`.
- **2026-11-08 · Motivo de perda com código no registro "perdido"** (`preco`, `outra_loja`, `credito_negado`,
  `sem_resposta`, `desistiu`, `outro`); `fin_negado` = crédito negado; registro sem código usa o gargalo da IA (fonte
  "ia") só na contagem, sem volta (revisão de 08/11: a IA via preço em quem comprou em outra loja). Volta: preço → moto
  do mesmo modelo mais barata que no dia da perda, até 180 dias; outra loja → não chamar; crédito 30–45
  dias; sem resposta 30–60; desistiu 60–120; outro, sem volta (sugestão aplicada, decisão do dono pendente).
- **2026-11-08 · Orçamento da IA sugerido R$ 100/mês** (`orcamento_ia_mes_brl` em `dados/operacao_config.json`; outubro
  custou R$ 67): aviso "vai passar" pela projeção do mês e "passou" pelo gasto.
- **2026-11-08 · Bloco `inteligencia` só do gerente**; o vendedor recebe só a própria foto das 8h e as próprias voltas
  (`inteligencia.bloco_da_carteira`, aplicado pelo `servidor.py` desde a junção da fase 1). `MRMOTOS_INTELIGENCIA=sombra`
  até o servidor ser reiniciado com o filtro. Por quê: custo da IA e listas dos colegas são de gestão (e o "sem ranking").
- **2026-11-08 · "Copiou a mensagem" tem um registro só: `dados/mensagens_copiadas.jsonl`, do servidor.** As duas frentes
  tinham feito um cada (a inteligência esperava um `.json` por conversa); a inteligência agrupa as linhas do servidor.
- **2026-11-08 · Na tela, "Sem interesse" exige o motivo** (janela de registro e Atender, teclas 1–6); o servidor segue
  aceitando sem (registro antigo, outra tela). Por quê: sem o motivo não há volta certa e a conta das perdas fica com o
  palpite da IA. A cópia avisa o servidor só depois de copiar de verdade, com a origem da mensagem e a tela.
- **2026-11-08 · Inteligência só para o gerente (Visão Geral › Inteligência) e "Hoje às 8h" para todos (cada um a sua
  lista)**, sem ranking: cada taxa com a amostra e, com poucos casos, a faixa provável escrita ("pode ser de X% a Y%").
  Texto de ajuda dessas telas fica à vista (`intel-nota`): na Visão Geral o `.chart-help` some por densidade.

## Testes

- **2026-11-07 · Teste nunca grava no `dados/` real.** `tests/guarda_dados.py` (ligado pelo conftest) desvia para tmp os
  caminhos do `dados/` dos módulos da raiz, inclusive valores padrão de funções; recusa com `PermissionError` gravar em
  `dados/`, `dashboard/`, `raw/` e `csv_processados/` do projeto (o teste falha mesmo se o erro for engolido) e compara o
  retrato do `dados/` no começo e no fim. Por quê: 887 linhas de teste no `uso_tokens.jsonl` distorciam a tela de custos.
- **2026-11-07 · Com o painel no ar (a porta 8080 local responde), mudança no `dados/` no fim da sessão vira aviso**,
  porque servidor e vigia gravam lá sozinhos. Linha de teste nova no `uso_tokens.jsonl` e gravação recusada falham sempre.
- **2026-11-07 · Linha de teste no `uso_tokens.jsonl` = modelo que não é o `MODELO_PADRAO` do 02, nem o `MODELO` do
  00_audios, nem `gemini-*`.** Linha sem modelo ou que não é JSON fica. Limpeza: `python -P scripts/limpar_uso_de_teste.py`
  (simula; `--confirmar` faz cópia datada e usa a trava do `atualizar.py`).
- **2026-11-08 · Portas sorteadas pelos testes de navegador ficam fora de 8700-8799** (Dossiê 8765, ig-intel 8787,
  previews 8766-8768). Por quê: no Windows o `http.server` divide a porta sem erro. `tests/test_portas_dos_testes.py` confere.
- **2026-11-08 · O playwright do CI fica fixo na versão do `node_modules` da loja (1.64.1, Chromium 156).** Ao atualizar
  um, atualize o outro (`.github/workflows/testes.yml`).

## Forma de trabalhar com agentes

- **2026-10-05 · Implementar e revisar no próprio agente, sem workflows de vários agentes.** Duas
  vezes eles estouraram o limite mensal de uso relendo os arquivos grandes.
- **2026-11-07 · Time de agentes nesta rodada, a pedido do dono** (exceção à decisão de 05/10; o limite de uso estourou
  uma vez: dividir em rodadas menores). Cada agente num worktree e numa branch `time/*`; o coordenador junta, roda a
  bateria inteira e publica.
- **2026-11-07 · O dono autorizou ler os dados de clientes para análise (os clientes consentiram)**; relatórios,
  commits e testes seguem sem dado pessoal.
- **2026-10-16 · Regras e memória compartilhadas ficam no repositório** (`AGENTS.md` e esta pasta),
  para Claude e Codex enxergarem o mesmo contexto.
- **2026-11-08 · Áudio do Instagram é transcrito como o do WhatsApp (dúvida 6 da spec 010: o dono disse sim).** Só o
  áudio novo, que chega com link no CSV do SellFlux; nenhuma conversa antiga volta para a IA por causa disso.
- **2026-11-08 · Mudança que pode gerar custo de IA fica fora da junção até o dono decidir**, num commit separado
  (ex.: ec5ea33, transcrição do áudio do Instagram, dúvida 6 da spec 010).
- **2026-11-08 · O que sai de uso vai para `_obsoletos/AAAA-MM-DD/`.** Worktree juntado sai por `git worktree remove`,
  depois de guardar um patch; a branch sai só com `git branch -d`.
- **2026-11-08 · `app.js` do painel dividido por tela, sem mudar o comportamento (spec 019, frente H).** O `app.js` fica
  com a base (globais, preparo, estoque × leads, filtros, abas, drill-down, balões, datas, tabela, links e utilitários)
  e as telas vão para `visao.js`, `fila.js`, `atendimento.js`, `motos.js`, `funil.js`, `leads.js`, `ferramentas.js`,
  `atender.js` e `celular.js`, nessa ordem no `index.html`, logo depois do `app.js`. Scripts clássicos no escopo global
  (sem módulos, por causa do `file://`). Arquivo novo entra no `index.html`, em `ARQUIVOS_DO_PAINEL` e em
  `tests/fonte_do_painel.js` (`test_divisao_painel.py` confere). Por quê: 8,5 mil linhas num arquivo que todo agente editava.
- **2026-11-08 · CSS sem uso sai da folha (spec 019 H).** `test_css_sem_regra_morta` cobra que toda classe e id do
  `style.css` apareça num `.js`/`.html` do painel (nome montado com `'x-' + y` ou `` `x-${y}` `` conta). Saíram 166
  regras (~800 linhas) com prints antes/depois iguais.
