# Conceitos

Vocabulário do negócio e onde cada termo aparece no código.

## Entrada

- **Exportação**: o relatório "Mensagens" do ChatGuru, em CSV, salvo em `raw/`. Vem em duas metades
  (enviadas e recebidas) que `00a_juntar_exportacoes.py` junta; os originais vão para
  `csv_processados/originais/`.
- **Conversa / chat**: identificada pelo `Chat_ID`. Link para abrir no ChatGuru:
  `https://s20.chatguru.app/chats#{chat_id}`.
- **Etiquetas do chat**: marcações que a equipe põe no nome do chat (COMPROU, TROCA, CONSIGNAÇÃO,
  INSTAGRAM...). Viram `tags` em `01_preprocessar.py` (status, tipo de negócio e canal); não entram no nome da moto.
- **Canal** (`canal_origem` na análise, `canal` no `data.js`; `classify_channel` no 03): de onde o lead veio. "Instagram" é só a conversa no direct (SellFlux, `sf_`); quem chamou no WhatsApp (ChatGuru) vindo do Instagram (texto do link ou etiqueta INSTAGRAM) é "WhatsApp via Instagram" (2026-11-04).
- **Áudio do Instagram** (SellFlux): chave e arquivo `ig_<asset_id>`, sem extensão, em `dados/audios`; download em
  andamento é `<nome>.<pid>.part`. O 00_audios reconhece pelo nome (`eh_audio_baixado`) e o tipo pelos bytes
  (`tipo_do_audio`) e transcreve como o do WhatsApp (pago, centavos por áudio; o dono autorizou em 08/11/2026). Só o
  áudio que o cliente manda tem link: o que a equipe manda pelo app do Instagram chega sem link e fica "[áudio]".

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
- **Versão do prompt** (`VERSAO_PROMPT`, hoje `v3`): entra no hash; mudá-la reclassifica todas as conversas.
- **Revisão do prompt** (`REVISAO_PROMPT`, hoje `v3.2`, com o checklist por vendedor `roteiro_por_vendedor` e a régua de cordialidade e clareza): marca o texto do prompt, fora do hash. Cada entrada de
  `classificacao_ia.json` grava `revisao_prompt` ao lado de hash, modelo e tipo_api; ausente = v3.
- **Carimbo da classificação**: `hash_conversa` = sha256(`VERSAO_PROMPT`|modelo|conversa formatada, sem a linha "Data da
  exportação"). `SYSTEM_PROMPT`, schema e o texto do pedido incremental não entram.
- **Revisão da classificação** (`revisao` no `data.js` e na `analise_completa`): {fonte: regra|revisor|venda, campos:
  {campo: valor original}, motivo}. Vereditos dos revisores em `dados/revisao_classificacao.json` (versão 1, itens por
  `chat_id`), que entra no backup.
- **Último autor humano**: entre as mensagens entregues, a última que não é template. Mídia sem texto do vendedor,
  figurinha ou mensagem não suportada do cliente deixam "incerto"; áudio do vendedor com transcrição conta como texto.

## Atendimento

- **Período do topo**: as análises contam a conversa pelo dia do 1º contato (`_dia`); a fila vai pela última
  mensagem e o placar do Atendimento (Conversas, Mensagens) pela data de cada mensagem (`atividade_time`).
- **`atividade_time`** (03, `operacao_local.atividade_do_time`): `[dia, autor, enviadas, modelos, 1ª 'HH:MM', última 'HH:MM']`
  por conversa. As horas (2026-11-09) dão o **Início–fim** do placar (num dia, a 1ª e a última mensagem da pessoa; em
  vários, a mediana; no Time, quem começou primeiro e quem parou por último) e o **Relatório do dia** do gerente
  (Visão Geral › Relatório do dia, só o gerente; `relatorioDoDia` em `operacao.js`). data.js antigo, sem as horas: "—".
- **Fila de oportunidades / Atender fila**: as conversas que pedem ação agora. Segue o período do topo pela
  data da última mensagem (`filaDaTela`).
- **Fila de hoje**: os 4 grupos do cartão Tarefas — esperando resposta em horário, plantão fora do
  horário, follow-ups de hoje/vencidos e moto que chegou —, prioridade alta e média, até 7 dias
  (`tarefasDaFila`). É o padrão da fila e o número do botão Atender. Na tela (2026-11-09) o plantão aparece como
  "Escreveram com a loja fechada" e a moto que chegou como "Moto que chegou para o cliente"; no código seguem `plantao`
  e `match`.
- **Quentes**: cliente esperando resposta, prioridade alta, até 7 dias, sem retomada registrada
  (`quentesAguardando`). Selo do menu e indicador da Visão Geral.
- **Retomada**: contato do vendedor para reabrir uma conversa parada. O resultado é registrado pela
  equipe no painel.
- **Template de retomada**: mensagem de retomada repetida (enviada depois de mais de 20 horas de
  silêncio do cliente); o painel mostra quais têm mais resposta (`ranking_templates`).
- **Venda confirmada / Venda a confirmar**: confirmada por uma pessoa no painel, ou só indicada pela IA.
- **Venda ligada** (`venda_rm`, campo da conversa no `data.js`): {data, vendedor, veiculo, ano, metodo:
  telefone|nome|moto|revisado, confianca: certo|forte|provavel}. Gerado pelo 03 (`vendas_rm.ligar_conversas`) a partir de
  `dados/vendas_rm.json`, `vendas_ligadas.json` e `vendas_rm_variantes.json`.
- **Venda de salão**: venda do RevendaMais sem conversa ligada (o cliente foi direto à loja); é esperada e entra no
  resumo como `salao`.
- **Moto × lead**: `motoServeAoLead(e, mk, marca)` (`app.js`, lado do lead, usado por `aplicarVendas`) e `cruzarEstoque`
  (lado da moto). `totalCategoria` (`clustersCompradoresMoto`, `estoque.js`): clientes da mesma categoria e faixa de
  orçamento, antes do corte em 5 do Radar.
- **Modalidades** (`contarModalidades(R)`, `visao.js`): Fin, Troca, À vista e Outros da barra de pagamento da Visão geral.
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
- **`scripts/ligar_vendas_rm.py`**: script avulso que relê o Gmail só para leitura (`BODY.PEEK`) e grava
  `vendas_ligadas.json` (nome, moto, revisado), `vendas_rm_variantes.json` (só impressões), os lotes `ambiguos_NN.json`
  mascarados e `resumo_vendas_ligadas.json`. `--revisoes` aplica as decisões de quem conferiu ([{venda, chat_id|null}]).
- **Mapa do projeto**: `docs/MAPA.md` (pastas, entradas, fluxo, portas, dados, testes, vizinhos) para quem chega;
  `docs/proposta_reorganizacao.md` é o plano futuro de pacotes (a quebra do `app.js` por tela já foi feita: spec 019 H).
- **Telas do painel**: o `app.js` é a base; cada tela tem o seu arquivo (`visao.js`, `fila.js`, `atendimento.js`,
  `motos.js`, `funil.js`, `leads.js`, `ferramentas.js` com tema e Ctrl+K, `atender.js`, `celular.js`). A sincronização
  com o servidor (`sincronizar`, `pedirAPI`, `gravarRetomada`, `gravarVenda`) está no `fila.js`.

## Jogo do atendimento (sandbox)

- **No prazo**: lead novo respondido com conteúdo em até 15 min úteis (loja aberta) ou 60 min úteis, até as 9h (loja
  fechada). Lead sem resposta conta como fora para o time.
- **Resposta com conteúdo**: mensagem humana com mídia, dado (R$, número de 3+ caracteres, número com mil, km, x, vezes,
  parcelas ou cc) ou texto com 20+ letras depois de tirar as frases vazias (10+ se for pergunta). Texto colado igual em
  5+ conversas na semana é mensagem pronta e conta como vazia, salvo se traz R$ ou mídia.
- **Vez do cliente**: mensagens do cliente depois da 1ª resposta humana. Fica aberta até uma resposta com conteúdo
  (modelo e frase vazia não fecham) e começa na 1ª mensagem que não é vazia.
- **Sumiço**: o vendedor respondeu no dia D e o cliente não voltou no mesmo dia. Em dia = alguém do time escreveu (modelo
  vale) ou registrou resultado até o 2º dia trabalhado do vendedor depois de D. Cliente que escreve antes cancela.
- **Dia limpo** (v1.1): dia trabalhado em que, no fechamento, o vendedor tem no máximo `dia_limpo_tolerancia` (2)
  clientes esquecidos novos (esperando 240+ min úteis, mensagem com até 7 dias, prioridade alta ou média, sem retomada;
  cada um conta uma vez, no dia em que passa das 4 h). 1 coringa por semana conta como limpo. Dia que a base ainda não
  cobre fica "aguardando".
- **Estrela**: faixa fixa por item (bronze, prata, ouro). Abaixo da amostra mínima vale a soma de 4 semanas; sem amostra,
  o item fica cinza. Estrela de evolução (v1.1): +5 pontos na resposta (+3 na retomada) sobre a própria mediana das 4
  semanas antes do ciclo de 4 semanas; quem está no ouro ganha por se manter.
- **Etapas** (`etapas` na configuração): as peças do jogo ligam por data (`etapas_do_piloto`); peça desligada mostra a
  taxa sem estrela.
- **Meta em catraca** (`meta_do_time`): parte de `meta_time_base` e sobe um degrau depois de batida em 2 das últimas 3
  semanas fechadas daquele nível; nunca desce; semana atípica não conta.

## Avaliação do atendimento (spec 018)

- **Avaliação do atendimento** (`avaliacao.py`, bloco `avaliacao` no `data.js`): os itens de cada pessoa por semana
  (resposta, retomada, atendimento, vendas, esquecidos, abandonados e informativos), com 12 semanas. Calculada sempre.
- **Evento**: cada ponto da avaliação, `{id, semana, vendedor, tipo, chat_id, quando, resultado, motivo, peso,
  individual}`. `tipo`: resposta, resposta_fora, retomada, retomada_fora, esquecido, abandonado, roteiro, venda,
  assistencia. `resultado`: ok, fora ou time. `id` = sha1(semana|tipo|chat_id|quando|vendedor)[:12], igual em toda
  rodada; o do checklist (`roteiro`, um por pessoa e conversa na semana) vai sem o `quando`. `motivo` é gerado pelo
  sistema, sem dado do cliente. `peso` fracionário = falta dividida. `chegou_depois`: venda ou assistência que entrou
  numa semana já fechada.
- **Falta do time** (`resultado: "time"`): omissão que não é de ninguém (responsável de folga, ninguém atendendo,
  contestação aceita, pessoa fora da conta individual). Entra só no total do time.
- **Responsável no momento** (R2): o transferido pelo gerente (`ajustes_leads.json`, campo `responsavel`) a partir de
  `responsavel_em` (ajuste antigo: `em`); senão o autor da última mensagem humana antes do momento.
- **Atendimento substancial** (R5.4, `participacao`): 2 ou mais mensagens humanas com conteúdo na conversa, ou um dia
  trabalhado inteiro como responsável com o cliente esperando resposta. Só quem teve atendimento substancial leva "não"
  no checklist.
- **Checklist por vendedor** (`roteiro_por_vendedor` na conversa do `data.js`): `{nome: {passo: "sim"|"nao"}, "_fonte"}`,
  passo ausente = não se aplica. `_fonte`: `ia` (marcado pela IA por vendedor), `unico` (conversa de um vendedor só),
  `regra` (regra de evidência pelas mensagens, `EVIDENCIAS`) ou `time` (ninguém do time na conversa).
- **Venda que conta** (R6, `credito_vendas`): venda do RevendaMais certo, forte ou revisado, ou venda confirmada no
  painel. `venda_credito` na conversa: `{fechou, assistencias, conferir}`.
- **Assistência**: quem mandou mensagem humana com conteúdo na conversa ligada nos 30 dias antes da venda e não fechou.
- **Nome canônico**: o nome do vendedor no painel. `nome_canonico` devolve como casou: painel, mapa, token (palavra de 4+
  letras sem cargo), ambiguo (sem dono), sem_par (fica com o próprio nome) ou sem_pessoa (app do Instagram).
- **Nome sem dono** (`nomes_sem_dono` no bloco): nome do RevendaMais que casa com mais de uma pessoa; a venda fica só com
  o time até o gerente escrever o nome em `dados/vendedores_nomes.json`.
- **Semana congelada**: semana fechada (segunda seguinte, 12h) guardada em `dados/avaliacao_estado.json` com itens,
  eventos das pessoas e informativos. Não muda mais, salvo contestação aceita (marca `corrigida`) e venda ou assistência
  que chega depois (só acrescenta, `chegou_depois`; `vendas_chaves` evita contar duas vezes).
- **Contestação** (`dados/avaliacao_contestacoes.json`): `{id: {evento, vendedor, motivo, criado_em, status: pendente |
  aceita | recusada, decidido_por, decidido_em, nota}}`. Contestável: ponto da própria pessoa, com falta, sem pedido
  anterior e até 7 dias depois de a semana fechar (`contestavel`, `prazo_contestacao`).

## Inteligência comercial (spec 019)

- **Inteligência comercial** (`inteligencia.py`, bloco `inteligencia` no data.js, só do gerente): curva da 1ª resposta ×
  venda, objeções que viraram venda, aprovação por banco × entrada, perdas com motivo e volta, mensagem copiada ×
  resposta, custo da IA por venda e a foto das 8h. Sem IA paga; formato em `docs/inteligencia_comercial.md`.
- **Foto das 8h** (`resumo_8h`, `dados/inteligencia_estado.json`): os 10 primeiros da Fila de hoje da loja e de cada
  vendedor, tirada na 1ª rodada do 03 depois das 8h e mantida o dia todo.
- **Volta por motivo** (`perdas.voltas`): cliente perdido que já pode ser chamado de novo, pela regra do motivo
  (`VOLTAS`); motivo `preco` só volta com moto mais barata do mesmo modelo no estoque.
- **Mensagem copiada** (`dados/mensagens_copiadas.jsonl`, uma linha por cópia, gravado pelo servidor sem o texto): cada
  Copiar de mensagem pronta; o 03 mede se o cliente respondeu em 48 h.

## Gestão e tela (spec 019)

- **Escopo "time"** (`so_time`, `/api/eu`): login sem vendedor e sem ser gerente. Recebe só os números do time (`acesso`
  e `resumo_loja` no `data.js`), sem conversas, ficha nem registros, até ser ligado a um vendedor.
- **Login desligado** (`desligado`, `desligado_em`, `desligado_por` em `painel_usuarios.json`): não entra, mas senha,
  vendedor e papel ficam; "Religar" devolve. Não confundir com **vendedor desligado** (`dados/vendedores_inativos.json`,
  "Vendedores na loja"): sai do placar e dos gráficos e libera o Redistribuir.
- **Sem dono** (`fila_sem_dono`, `SEM_DONO_DIAS` = 7, `/api/sem-dono`): lead que chegou nos últimos 7 dias, sem
  mensagem de ninguém do time, sem transferência e sem venda. **Assumir** = transferência com `assumido: true` no ajuste.
- **Redistribuir** (`/api/redistribuir`): prévia com `assinatura` e o plano (conversa → vendedor) da carteira de um
  vendedor desligado; a gravação só vale com a mesma assinatura.
- **Atualizar agora** (`vigiar.pedir_rodada`, `/api/atualizar-agora`): rodada leve pedida pelo gerente; a IA roda só
  até `LIMITE_IA_SEM_CONFIRMAR` (500) pendentes ou o número que ele confirmou mais a folga (`folga_confirmada`).
- **Horário da loja** (`dados/horario_loja.json`, `{"versoes": [{"vale_desde", "dias"}]}`, dia 0 = segunda): cada dia usa
  a versão que valia nele; versão nova começa sempre na próxima segunda. `horario_loja` no `data.js`: o de hoje e o
  próximo.
- **Aviso com Desfazer** (`window.toast` em `interface.js`, chamado por `mostrarAviso`): até 3, 4 s (erro 6 s), pausa
  no mouse e com a aba escondida, mesmo `id` atualiza o aviso que está na tela.
- **Gesto** (`gestos.js`, `Gestos.arrastavel`): arrasto que, ao confirmar, clica num botão visível (× da folha, setas
  do Atender e da ficha). **Dica de gesto**: a linha com "Entendi" na 1ª vez (`mrmotos.dica.*` no navegador).
- **Atender em passos** (celular, `PASSOS_ATENDER`): 1 ler, 2 responder, 3 registrar; o cartão de cada parte tem
  `data-at-passo`. **Travei** e os **problemas comuns** só navegam, nunca gravam.

## Testes

- **Guarda do `dados/` real** (`tests/guarda_dados.py`): desvio dos caminhos por teste + auditoria do Python
  (`sys.addaudithook`) + retrato do `dados/` no começo e no fim da sessão. Para testar a guarda:
  `guarda_dados.protegendo(pasta_tmp)`.
- **`conftest.esconder_chaves_da_maquina(mp)`**: tira `CHAVES_DA_MAQUINA` do ambiente e da leitura do registro e liga
  `MRMOTOS_SEM_REGISTRO=1`. Usada pela fixture autouse de cada teste e por `montar_base_sem_chaves`.
