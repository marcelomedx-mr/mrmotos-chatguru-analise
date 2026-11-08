# Painel de atendimento MR Motos — como usar

Quem vai mexer no código começa pelo [mapa do projeto](docs/MAPA.md): pastas, fluxo, portas, dados e testes.

Análise das conversas de WhatsApp (ChatGuru) com IA: funil, motivos de perda, motos mais procuradas,
desempenho do time, fila de follow-up e inteligência de estoque.

## Navegação, avisos e registros

- Abra **Atualizações e pendências**, abaixo do cabeçalho, para conferir a última rodada,
  seus arquivos e etapas, e instruções para CSV rejeitado ou áudio vencido. Consultar a central
  ou o histórico não chama a IA. Para recuperar links vencidos, exporte novamente o mesmo
  período no ChatGuru e salve os CSVs novos em `raw/` imediatamente; repetir o arquivo antigo
  não renova seus links. Transcrever novos áudios ou atualizar análises pode consumir tokens.
  Quando há pendência, o próprio botão diz quantas são (por exemplo, **Atualizações • 2 pendências**).
- A linha de conexão informa se os registros estão **compartilhados com o time**, apenas
  **neste navegador**, **sem conexão** ou com a **sessão encerrada**. Sem conexão no painel
  servido pelo servidor, as gravações ficam bloqueadas. Reconecte ou entre novamente antes
  de salvar; os campos do formulário não são limpos por essa falha.
  Se a sessão terminou, **Entrar novamente em outra aba** preserva a tela em andamento.
  Após entrar, volte à aba original e clique em **Conferir sessão**.
- **Vendas confirmadas** nos indicadores, rankings e metas exigem confirmação humana.
  Indicações da IA permanecem em **Oportunidades → Vendas a confirmar**. Seus totais podem
  ser menores que os exibidos anteriormente, que somavam confirmações e indicações.
- No celular, use **Ir para** para trocar de tela. Na fila, filtros de prioridade/janela
  ficam em detalhes, e os indicadores completos aparecem depois dos clientes. O histórico
  abre com dez registros por página, com controles de paginação no topo e no final.
- Use setas, Home e End entre abas no computador; Enter ordena colunas ou abre uma linha
  selecionada. Tab permanece no diálogo aberto e Escape fecha e devolve o foco. Gráficos
  oferecem **Ver valores em texto**. Login e convite permitem conferir a senha digitada.
- A ficha distingue **análise desatualizada** de **conteúdo incompleto**: uma análise atual
  pode não conter a fala de áudios sem transcrição. Confira essa indicação junto ao resumo.
- Na Visão Geral, **O que os dados estão dizendo** traz primeiro o que pede ação (borda vermelha),
  depois o que pede atenção (laranja) e por último o informativo (verde). Com 7, 30 ou 90 dias
  escolhidos, uma linha abaixo dos indicadores diz com qual período as setas ▲▼ comparam.
- Na fila, **Indicadores e resultados da fila** pode ser recolhido para sobrar mais espaço para os
  clientes; o painel lembra a escolha neste navegador. Em tela larga os seis indicadores ficam numa linha.

Recarregue o painel após a atualização dos arquivos de interface. A informação nova de
saúde do vigia é carregada pelo servidor no próximo reinício normal. Até lá a central
declara que a versão em execução não informa a checagem atual; isso não indica que ele parou.
O horário da última atualização, sozinho, não comprova que o monitoramento está ativo.

## Rotina diária

1. No ChatGuru: **Relatórios → Mensagens**, filtre o período e clique em **Exportar Relatório**.
2. Salve na pasta `raw/` **os dois arquivos** que o ChatGuru gera: um com as mensagens enviadas e outro
   com as recebidas. O sistema junta os dois num arquivo só, ordenado pelo número do contato (coluna C) e
   pela hora da mensagem (coluna G), antes de qualquer análise. Os originais ficam em `csv_processados/originais/`.
3. **Com o `servidor.py` rodando, é só isso:** ele vigia a pasta e processa sozinho em ~20 segundos.
   Quem estiver com o painel aberto vê "✅ Dados novos — Recarregar".
   Dica: configure o navegador para baixar direto em `raw/` (ou para perguntar onde salvar). CSV que não é o
   relatório de Mensagens (por exemplo, a fila exportada pelo próprio painel) vai para `raw/rejeitados/` com um
   aviso no painel, sem atrapalhar as exportações certas.
   O aviso de rejeição some após uma importação posterior concluída com sucesso (ou em 24 horas).
   O registro original fica no log; isso não recupera automaticamente o arquivo rejeitado.

   Sem o servidor, rode **em até 10 minutos** (os links dos áudios expiram):

   ```
   python atualizar.py
   ```

   Ele junta enviadas + recebidas, baixa e transcreve os áudios, lê o estoque do site, junta com o histórico (descartando mensagens
   repetidas), classifica com IA só as conversas novas/alteradas, gera o painel e faz o backup semanal.
   A saída da vigia fica em `dados/atualizacao.log`.

Pode exportar períodos que se sobrepõem: o que já foi registrado é ignorado.
Conversas inalteradas não são reenviadas à IA. Nas alteradas, o sistema usa a classificação
anterior como resumo, até seis mensagens recentes de contexto e apenas as mensagens novas,
se isso reduzir o texto enviado em pelo menos 20%. Chats curtos usam o histórico completo
quando ele custa menos. Alterações no histórico, nas transcrições, no nome do chat, no modelo
ou na versão do prompt também pedem análise completa. Depois de quatro atualizações incrementais,
a próxima relê tudo para limitar erros acumulados no resumo.

Na instalação dessa melhoria, `python scripts/02_classificar_ia.py --preparar-incremental`
prepara as análises existentes sem chamar a API nem reclassificar a base. Só prepara conversas
cujo hash coincide com a análise salva. `--estimar` continua sem escrever dados ou chamar a API
e mostra quantas análises serão incrementais/completas e a estimativa de texto evitado.
As instruções e o schema continuam sendo enviados: a economia mostrada é do contexto da conversa,
não uma promessa de redução equivalente no total da fatura.

Se só uma das metades chegar, a vigia espera a outra por até 3 minutos (baixando os áudios nesse meio
tempo); depois processa sozinha e o painel avisa. Exportação antiga, com as duas juntas, também funciona.
Se o Excel/Google Planilhas abrir e salvar o CSV, tudo bem — o script aceita `,` ou `;`.
Só uma atualização roda por vez: se o servidor já estiver processando e alguém rodar `python atualizar.py`,
o segundo avisa "Outra atualização já está rodando" e sai sem mexer em nada.

## Conversas do SellFlux (Instagram) e a chave do ChatGuru

Decisão de 01/11/2026: o painel lê o SellFlux (hoje só o Instagram) **junto** com as exportações do ChatGuru
(WhatsApp). Quando o número do WhatsApp passar para o SellFlux, a análise dos CSV do ChatGuru é desligada por uma
chave, sem mudar código. As duas chaves valem na hora (o painel as relê do Windows a cada volta), sem reiniciar:

| Para | Rode num terminal |
|---|---|
| Ligar a leitura do SellFlux (a cada 10 min) | `setx MRMOTOS_SELLFLUX_LEITURA 1` |
| Desligar a leitura do SellFlux | `setx MRMOTOS_SELLFLUX_LEITURA 0` |
| **Desligar** a análise dos CSV do ChatGuru (depois da troca do WhatsApp) | `setx MRMOTOS_CHATGURU_CSV 0` |
| Religar a análise dos CSV do ChatGuru | `setx MRMOTOS_CHATGURU_CSV 1` |
| Juntar as respostas dadas pelo app do Instagram (lidas do Zernio pelo ig-intel; precisa do ig-intel com a rota `/api/inbox/respostas` e do token `MRMOTOS_IGINTEL_TOKEN_PAINEL`) | `setx MRMOTOS_ZERNIO_RESPOSTAS 1` |
| Parar de juntar as respostas do app | `setx MRMOTOS_ZERNIO_RESPOSTAS 0` |

Com o ChatGuru desligado:
- CSV do ChatGuru salvo em `raw/` **fica lá sem processar**, e o painel avisa uma vez ("Análise do ChatGuru
  desligada…"). Para processar um arquivo assim, religue a chave.
- As conversas do ChatGuru já lidas continuam no painel (histórico); as do SellFlux seguem chegando.
- O cabeçalho deixa de pedir "exporte o ChatGuru" e passa a mostrar a idade da última mensagem.
- Como nenhuma exportação vai mais disparar a rodada completa, a conferência diária (a partir das 7h) passa a
  ser completa: estoque, Dossiê, vendas, cartão "Quando retomar" e o backup semanal.

Os leads do Instagram mostram "Abrir no SellFlux" no lugar do ChatGuru e não têm botão de WhatsApp (o SellFlux
não tem o telefone). **Respostas dadas pelo app do Instagram não chegam ao painel** (limite do SellFlux,
conferido em 29/10 e 01/11): o lead fica como "esperando resposta" e "Sem vendedor". Responda pelo SellFlux
("Assumir") para o painel ver quem respondeu. O nome de cada pessoa do SellFlux no painel fica em
`dados/vendedores_alias.json` (campo `"painel"`). Detalhes: `D:\@MR Motos\specs\010-sellflux-leitura\`.

## Modo atendimento (ao lado do ChatGuru)

**▶ Atender** (no topo, ou "▶ Atender esta fila" na aba Oportunidades) abre a fila atual **um cliente por vez**, numa
coluna que cabe ao lado do ChatGuru: situação (esperando há quanto tempo, follow-up vencido), moto, resumo da IA,
**mensagem sugerida pronta para copiar**, o que o cliente pode pagar e as últimas mensagens.

- Registre o que aconteceu com **um clique** (ou as teclas **1 a 8**; quem está no pós-venda ganha a **9**). "Chamar depois" e "visita" pedem só a data
  (amanhã, em 3 ou 7 dias, ou outra); "Comprou" abre a janela da venda. O cliente sai da lista e vem o próximo.
- Atalhos: **J / →** próximo, **K / ←** anterior, **C** copia a mensagem, **O** abre a conversa no ChatGuru, **Esc** sai.
- A observação permanece ao pular um cliente e voltar, ou fechar e reabrir Atender na mesma aba. Recarregar ou
  fechar a página descarta esses rascunhos temporários.
- Durante **Salvando…**, aguarde a confirmação: novos envios e a troca de cliente ficam bloqueados. Se aparecer
  **Não foi possível confirmar o salvamento**, reconecte e confira os registros do cliente na ficha. Os campos
  permanecem preenchidos; uma confirmação perdida pode corresponder a um contato que o servidor já salvou.
- A lista segue os filtros da fila (grupo, prioridade, janela): ajuste na aba Oportunidades antes de entrar.
  O número ao lado de **▶ Atender** é o tamanho dessa lista; a dica do botão diz por quem ela começa.
- A mensagem sugerida não inventa preço nem condição. Se a moto que o cliente pediu chegou ao estoque, ela já vem
  com a moto, o preço e o link do site. Fora da janela de 24h, mande o template e, quando o cliente responder, a mensagem.

**🔍 Buscar** (ou **Ctrl+K**, ou **/**): qualquer cliente por nome, telefone ou moto, de qualquer aba; Enter abre a ficha.
**☀️/🌙** alterna tema claro/escuro (sem escolha, segue o sistema). Em tela estreita os filtros do topo ficam recolhidos
no botão **⚙️ Filtros**, que mostra o que está ativo.

## Rotina de follow-up (aba Oportunidades)

A fila abre em **"O que fazer hoje"**: primeiro envios que falharam e quem está esperando resposta, depois os
follow-ups vencidos e os retornos combinados. **A fila ignora o período do topo** (vale o que está pendente hoje);
vendedor, canal e negócio continuam valendo.

- **Cadência:** depois da resposta do vendedor, novos toques em **D+1, D+3, D+7, D+14 e D+21**
  (a mediana até a venda é ~12 dias; 75% fecham em até 25). Depois do 5º toque sem resposta, a cadência encerra.
- **Janela de 24h (WhatsApp oficial):** até 24h depois da última mensagem do cliente dá para escrever livre;
  depois disso, só com **template aprovado**. A fila mostra qual é o caso de cada lead.
- Nos dados da loja, **~65% dos clientes respondem a um template de retomada** — e 3 em cada 4 que sumiram
  depois de receber proposta nunca foram chamados de novo. A tabela **"Templates de retomada"** (fim da aba)
  mostra qual texto traz mais resposta.
- **Registre cada retomada no ✔** (ou no modo atendimento, ou em "📝 Registrar retomada" na ficha): o que aconteceu e a
  data do próximo contato. O lead some da fila até essa data e **volta sozinho no dia combinado**, mesmo com prioridade
  baixa; se o cliente escrever antes, volta na hora. Com o servidor, o time todo vê os registros (atualiza a cada minuto).
  "Apagar meu último registro" apaga só o seu, nunca o de outra pessoa.
- **✉️** na linha copia a mensagem sugerida.
- **⚠️ Envio falhou:** a última mensagem do vendedor deu erro no ChatGuru; o cliente não recebeu nada. Reenvie
  (fora da janela de 24h, só por template).
- **🆕 Chegou a moto que procuravam:** clientes que pediram um modelo que entrou no site nos últimos 7 dias e ainda
  não compraram. Avise enquanto a moto está disponível.
- **"Resultado das retomadas registradas"** (fim da aba): por pessoa, quantos clientes responderam depois, quantas
  propostas/visitas e vendas confirmadas vieram em seguida. Mostra o que aconteceu depois, não prova causa.
- Padrão da fila: prioridade alta, pendência parada há até 7 dias (cliente esperando: desde a mensagem dele;
  follow-up: desde o dia em que venceu). Para um mutirão do acumulado, use "Alta + média" e "Até 30 dias".

## Vendas confirmadas e metas

O número de vendas vem da IA lendo as conversas, e pode errar. Para ele ficar confiável:

- **Oportunidades → "Vendas a confirmar"** (ou o aviso na Visão geral): clientes que a IA indica que compraram.
  Abra a ficha e clique **✅ Confirmar venda** (moto, valor, data e vendedor) ou **✗ Não comprou**.
- Venda que a IA não percebeu: na ficha do cliente, **✅ Confirmar venda**. Ao registrar uma retomada como
  "Comprou com a gente", a venda é confirmada junto.
- O cartão **Vendas** mostra quantas são confirmadas e quantas ainda são só da IA. "Não comprou" tira da conta.
  O aviso **"Acerto da IA nas vendas"** mostra quantas das vendas indicadas pela IA o time confirmou.
- **Conversão por safra** (Visão geral): compradores de cada semana que compraram em até 14 e 30 dias. Semanas
  recentes aparecem "em maturação": ainda não deu tempo de fechar.
- **Metas do mês** (aba Atendimento): meta da loja e de cada vendedor, vendas do mês e o ritmo projetado para o fim do
  mês. Só o gerente define as metas (login sem vendedor ligado, ou marcado como gerente).
- **Venda reconhecida pelo telefone (RevendaMais):** quando o RevendaMais lança uma venda e o telefone do comprador é o
  de uma conversa, a venda conta como confirmada sozinha e a ficha mostra "Venda lançada no RevendaMais". Se o cliente
  começou a conversa mais de 3 dias depois da compra, a ficha só avisa que ele já tinha comprado (pós-venda) e não conta
  como venda do WhatsApp. "Não foi venda deste atendimento" na ficha desfaz o reconhecimento.

**Ligar a leitura do RevendaMais (uma vez):** a etapa `00d_vendas_rm.py` lê do Gmail os alertas "Venda - #..." de
`info@revendamais.com.br` (só leitura). Crie uma senha de app na conta Google (Segurança → Senhas de app) e grave, num
terminal: `setx MRMOTOS_GMAIL_USUARIO "conta@gmail.com"` e `setx MRMOTOS_GMAIL_SENHA_APP "a senha de app"`; depois
reinicie a tarefa "MR Motos - Painel". Sem isso a etapa aparece como "ausente" e o painel segue como antes. Do e-mail
ficam só o dia, o vendedor, o veículo, o ano e uma impressão digital do telefone (`dados/vendas_rm.json`, com a chave em
`dados/chave_telefones.bin`): nome, e-mail, telefone, placa e valores são descartados, e nada disso vai para a IA.

Toda mudança em venda, retomada ou meta também fica em `dados/registros_log.jsonl` (quem, quando, antes e depois).

## Avaliação do atendimento (Atendimento → Avaliação do atendimento)

Uma régua só para o jogo e para a análise do gerente (`avaliacao.py`, spec 018). Substitui o "ranking pela nota da
IA". É calculada em **toda atualização, com ou sem a chave do jogo**, e guarda 12 semanas. A semana fecha na segunda
seguinte, às 12h, e daí em diante não muda (só por contestação aceita).

**Cada um pelos seus atos** (regras R1 a R7; texto para o time em `docs/jogo/regulamento.md`, item 7):

- Mensagem que a pessoa mandou conta para ela. Modelo não conta para ninguém.
- Cliente esperando conta para o responsável naquela hora: o transferido pelo gerente (campo "Responsável atual" da
  ficha) ou o último que escreveu. De folga (`dados/folgas.json`), a falta vai para o time.
- Lead que passou de 15 min: falta dividida entre quem estava atendendo na hora.
- Checklist: cada passo feito conta para quem fez; o que faltou só pesa para quem teve atendimento substancial.
- Venda: conta para quem fechou (vendedor do RevendaMais; sem ele, o da venda confirmada no painel). Quem atendeu nos
  30 dias antes ganha assistência. Os dois sistemas com vendedores diferentes: vale o RevendaMais e a venda fica
  marcada "conferir". Venda provável e pós-venda não contam.
- Login de análise do dono, app do Instagram sem nome e vendedor inativo entram só nos números do time.

**O gerente vê:** a tabela do time em **ordem alfabética**, sem posição nem medalha: resposta no prazo, 1ª resposta
(mediana em minutos úteis), retomada, atendimento ("X de Y passos"), vendas (e assistências), esquecidos e
abandonados, coloridos pelas faixas fixas. Clicar numa pessoa abre as 12 semanas (as fechadas marcadas), o ritmo, os
eventos da semana com "por que contou", vendas e assistências, cordialidade e clareza (só informação, com a régua) e
a **fila de contestações** para decidir. Vendas marcadas "conferir" e "nomes sem dono" também aparecem para ele.

**O vendedor vê:** só o próprio cartão ("Sua semana"), com os mesmos itens, a lista "por que contou" e o botão
**Contestar** em cada ponto dentro do prazo. O time aparece só em percentual (some com menos de 3 pessoas).
Cordialidade e clareza não aparecem para ele. Login de equipe que não é gerente vê as conversas da loja, mas da
avaliação só a própria entrada.

**Contestação:** até 7 dias depois de a semana fechar, um pedido por ponto, motivo com até 300 caracteres e sem dado
de cliente. O gerente aceita ou recusa (com nota). Aceita: a falta sai da pessoa e vai para o time, e a semana fica
"corrigida por contestação" na próxima atualização. Tudo vai para `dados/registros_log.jsonl`. Rotas do servidor:
`POST /api/avaliacao/contestar`, `GET /api/avaliacao/contestacoes` e `POST /api/avaliacao/decidir`.

**Mapa de nomes entre sistemas** (`dados/vendedores_nomes.json`): o nome que vale é o do painel (autor no ChatGuru e
o vendedor ligado ao login). O RevendaMais e o SellFlux escrevem os nomes de outro jeito. Para gerar o mapa:

```
python -P scripts/gerar_nomes_vendedores.py              # só mostra o mapa e quem ficou sem dono (não grava)
python -P scripts/gerar_nomes_vendedores.py --confirmar  # grava; o que o gerente já escreveu no arquivo fica
```

Formato, editável à mão: `{"versao": 1, "pessoas": {"Nome no painel": {"revendamais": ["Nome completo no RM"],
"sellflux": [], "outros": []}}}`. Nome que casa com mais de uma pessoa fica fora: a venda vai só para o time e o
gerente vê o aviso "nome sem dono" até escrever o nome no arquivo. Nome sem par no painel (quem só vende no salão)
ganha a venda com o próprio nome. Sem o arquivo, vale o casamento automático por palavra.

**Arquivos** (todos em `dados/`, fora do git e no backup): `avaliacao_estado.json` (12 semanas congeladas; o 03
grava), `avaliacao_contestacoes.json` (o servidor grava; decididas há mais de 13 semanas saem) e
`vendedores_nomes.json`.

**Reiniciar o servidor:** o filtro por papel do bloco novo e as rotas de contestação só valem depois de reiniciar o
`servidor.py`. E o 03 já põe a avaliação no `data.js` na primeira rodada depois de a versão nova chegar à pasta: o
servidor antigo entregaria a avaliação dos colegas a todo login. Reinicie junto com a atualização do código, antes da
rodada seguinte (veja as armadilhas).

## Jogo do atendimento (Atendimento → Desafio)

Meta do time, estrelas de "Resposta no prazo" e "Retomada em dia", dias limpos, desafio da semana e estrela de
evolução (`gamificacao.py`, v1.1). As taxas de resposta e retomada vêm da avaliação do atendimento: uma conta só.
Regulamento, aviso aos vendedores, relatório de impacto, plano do piloto e definição de conteúdo: `docs/jogo/`.

A chave vale na próxima atualização, sem reiniciar:

- `setx MRMOTOS_GAMIFICACAO sombra` — calcula e grava só em `dados/gamificacao_sombra.json` (fora do painel). É a
  semana sombra, de 16 a 21/11. Números só em agregados: `python -P scripts/calibrar_gamificacao.py [--semanas 12]`
  (o mesmo cálculo do 03, sem gravar nada; sugere faixas, partida da meta e tolerância do dia limpo).
- `setx MRMOTOS_GAMIFICACAO 1` — liga a vista Desafio e o mini-cartão (piloto a partir de 23/11). **Só depois de
  reiniciar o `servidor.py` com o filtro por carteira**: sem isso, um login de carteira receberia os números dos colegas.
- `setx MRMOTOS_GAMIFICACAO 0` — desliga (o estado fica guardado). A avaliação do atendimento continua.

**Calendário (etapas):** 23/11 resposta, meta do time e dias limpos · 07/12 retomada · 14/12 desafio · 21/12
evolução. Peça que ainda não ligou mostra a taxa, sem estrela. Decisão provisória em 19/12 e confirmação de 04 a
30/01/2027 (`docs/jogo/piloto.md`). Regra nova só na segunda-feira.

**Réguas da v1.1** (padrões no `PADROES` de `gamificacao.py`, calibrados com 12 semanas reais em 08/11/2026):

- Meta do time: parte de 30%; sobe 2 pontos só depois de batida em 2 das últimas 3 semanas daquele nível; nunca desce;
  teto 60%. Semanas atípicas não mexem nela (16/11, 23/11, 21/12, 28/12).
- Estrelas: resposta 25/35/45%; retomada 5/10/20% (provisórias: refazer a conta em 30/11; se o time ficar em 8% ou mais,
  usar 8/15/25%).
- Dia limpo: cada cliente esquecido conta uma vez, no dia em que passa de 4 h úteis; até 2 tolerados; 1 coringa por
  semana. Conquistas "5 dias limpos em 2 semanas" e "10 em 4 semanas". A volta ao dia limpo é destacada; nunca se
  avisa "quebrou".
- Evolução: +5 pontos na resposta e +3 na retomada sobre a própria mediana das 4 semanas antes do ciclo; quem está no
  ouro ganha por se manter.
- Desafio: alvo = mediana das 4 semanas anteriores do time + 5 pontos (sumidos: + 3); a cada 4 semanas, 1 sem desafio.
- Prêmio do time proporcional aos dias trabalhados na semana. Avisos de risco só com a loja aberta e para quem
  trabalha no dia.

Ajustes em `dados/gamificacao_config.json` (todos opcionais; valem na próxima atualização). Proposta da calibração:

```json
{"inicio_piloto": "2026-11-23", "premio_meta_time": "", "premio_proporcional": true,
 "feriados": ["2026-11-20", "2026-12-25", "2027-01-01"],
 "fora_do_jogo": ["Marcelo - Análise de Chats por IA", "Equipe (app do Instagram)"],
 "faixas": {"resposta": [0.25, 0.35, 0.45], "retomada": [0.05, 0.10, 0.20]},
 "meta_time_base": 0.30, "meta_time_degraus": [0.0, 0.02], "meta_time_teto": 0.60,
 "semanas_atipicas": ["2026-11-16", "2026-11-23", "2026-12-21", "2026-12-28"],
 "etapas": [{"semana": "2026-11-23", "liga": ["resposta", "meta_time", "dias_limpos"]},
            {"semana": "2026-12-07", "liga": ["retomada"]}, {"semana": "2026-12-14", "liga": ["desafio"]},
            {"semana": "2026-12-21", "liga": ["evolucao"]}],
 "desafios": [{"id": "fila_manha", "alvo": 0.36}, {"id": "sumidos", "alvo": 0.08},
              {"id": "foto_video", "alvo": 0.43}, {"id": "proximo_passo", "alvo": 0.42}],
 "dia_limpo_tolerancia": 2, "coringa_semana": 1,
 "medir_instagram": false, "retomada_com_conteudo": false}
```

- `premio_meta_time`: o prêmio que o time escolher (fica vazio até lá).
- `medir_instagram: false`: o jogo mede só o WhatsApp. Recomendado até conferir a captura das respostas do Instagram
  (70% dos leads do Instagram estavam sem resposta registrada). Medindo o Instagram, use `meta_time_base` 0.25 e o
  alvo da fila da manhã 0.30.
- `retomada_com_conteudo: true`: modelo e "e aí, tudo bem?" deixam de valer como retomada (a pesquisa pede contato
  sempre com conteúdo; a taxa cai para cerca de 3%).
- `meta_time_no_prazo`: fixa a meta num valor e ignora a subida.
- `tolerancia` é aceito como sinônimo de `dia_limpo_tolerancia`.

Folgas e férias (sem registro, o dia de loja aberta conta como trabalhado, e a falta desse dia fica com a pessoa):
`dados/folgas.json` = `{"Nome do vendedor como no painel": ["2026-11-18", "2026-11-19"]}`.

## Estoque × leads

A cada atualização o estoque de **mrmotos.com.br/produtos** é lido (nome, ano, preço, foto), cruzado com os leads e
guardado num histórico (`dados/estoque_historico.json`): quando cada moto apareceu no site, os preços que teve e
quando saiu.

**Histórico vindo do Dossiê (um leitor do site só):** com `setx MRMOTOS_ESTOQUE_HISTORICO_FONTE dossie` o painel
para de ler o site. Quem lê é o Dossiê, que guarda o mesmo histórico (mesma regra de saída) e o publica em
`GET /api/estoque/historico`; o painel copia a rota para `dados/estoque_historico_dossie.json` (na atualização, na
checagem diária e, no servidor, a cada 15 min). Se a rota falhar, vale a última cópia e o painel avisa "não consegui
consultar o histórico do Dossiê às HH:MM". Para voltar atrás: `setx MRMOTOS_ESTOQUE_HISTORICO_FONTE site` (vale na
próxima leitura, sem reiniciar); `estoque.json` e `estoque_historico.json` ficaram parados, intactos, e o `00b` volta a
lê-los e a ler o site.

**Data de publicação e km:** a listagem não traz isso — só a página de cada moto. Por isso, na primeira vez que
uma moto aparece no histórico, o script também abre a página dela e lê a data real de publicação (substitui a
estimativa: a idade deixa de aparecer com "≥") e a quilometragem. Motos já lidas não são reconsultadas todo dia.
Se a página de uma moto não abrir (aconteceu com 8 das 76 no primeiro backfill — links da listagem que dão 404
no site; vale avisar quem cuida do site), o script tenta de novo sozinho na próxima leitura, sem travar o resto.

**Checagem diária, mesmo sem exportação do ChatGuru:** o histórico perde precisão se passar um dia sem olhar o
site (uma moto só conta como "saiu" depois de faltar em duas leituras de dias diferentes). Por isso, com o
`servidor.py` rodando, a vigia confere o site sozinha uma vez por dia a partir das 7h, independente de ter
chegado exportação nova. Para conferir na mão: `python atualizar.py --so-estoque` (não mexe nas conversas).

**Leitura do site sem cache:** o site guarda cada página da listagem em cache num horário diferente; lida assim, a
listagem vem com buracos e com anúncios já retirados (o painel chegou a ver 75 motos quando havia 82). O
`00b_estoque.py` pede a versão atual de todas as páginas, espera 3 s entre elas e, se o site pedir calma (429), aguarda.

**Central de estoque (sistema de Dossiê: site + RevendaMais):** a fonte única do estoque é o banco do Dossiê, em
`..\@MR Motos - Dossiê` (ou na pasta da variável `MRMOTOS_DOSSIE_DIR`). Ele é lido **somente leitura** pelo
`estoque_central.py`, que junta com a leitura do site e o histórico daqui. Do RevendaMais só entram dados do veículo
(modelo, ano, cor, km, dia): placa, cliente, vendedor e valores nunca chegam ao painel. Sem o Dossiê na máquina, o painel
segue só com a leitura do site, como antes. A central alimenta:

- **o painel ao vivo:** com o servidor, a aba Estoque consulta `/api/estoque` ao abrir e a cada 5 minutos (uma leitura do
  Dossiê vale 45 s para todos). Venda ou devolução lançada no RevendaMais tira a moto do estoque sozinha, sem recarregar;
- **o `data.js`:** o `scripts/00c_dossie.py` grava `dados/estoque_central.json` e o 03 monta o mesmo estoque para as
  análises, para o painel aberto como arquivo e como reserva;
- **o dossiê aprovado:** `/api/dossie/<moto>/pdf` entrega o PDF só se a moto continua aprovada, no site e com o arquivo
  igual ao da aprovação (cada download fica em `dados/registros_log.jsonl`: quem e de qual moto);
- **a IA:** `dados/contexto_estoque.md`, regravado a cada atualização, traz o estoque de agora em texto, sem dados
  pessoais (disponíveis, sem anúncio, saídas com motivo e procura por modelo em contagens), para anexar em conversas com
  IA. A classificação das conversas não recebe o estoque: ele muda todo dia e a análise ficaria velha (o cruzamento com
  os leads é feito no painel, sempre com o estoque atual e sem custo).

**O servidor do painel mantém o Dossiê ligado e em dia** (`dossie_motor.py`, junto com a vigia): se o painel do Dossiê
(porta 8765) estiver fora do ar, ele é ligado sem janela; das 7h às 21h o servidor pede ao Dossiê a conferência leve
(listagem do site + alertas do RevendaMais, o "Conferir agora") a cada 30 minutos e a rodada completa (o "Rodar agora":
anúncios, fotos, vídeos e PDFs) a cada 2 horas. Os pedidos entram na fila do próprio Dossiê; rodada feita à mão conta.
A situação aparece em `/api/status` (`dossie`) e a saída do painel do Dossiê ligado daqui fica em
`dados/dossie_painel.log`. Para desligar esse cuidado: variável `MRMOTOS_DOSSIE_MOTOR=0` (ou `--sem-vigia`). Não crie
também as tarefas do `instalar_agendamento.bat` do Dossiê: fariam o mesmo trabalho em dobro (não quebra, só repete).

A aba mostra de quando é a conferência do site e dos alertas e avisa por extenso quando ela tem mais de 24 h ou quando o
painel do Dossiê está fora do ar. **Rota nova no servidor exige reiniciar a tarefa "MR Motos - Painel"**
(`python iniciar_com_windows.py --parar` e iniciar de novo); até lá a aba funciona com o estoque do `data.js`.

- **Aba Estoque (o que oferecer agora):** grade com a foto do site, km, preço, dias no site e quantos clientes do filtro
  estão interessados (clique para ver quem). Cartões: **disponíveis**, **com dossiê aprovado**, **em estoque sem anúncio**
  (entrou pelo RevendaMais e falta publicar: dá para oferecer, confirmando na loja), **vendidas ainda anunciadas** (pedir
  a retirada do anúncio) e **saíram em 30 dias**. Cada número abre a lista que conta. O arquivo de saídas fica no fim.
- **Card clicável:** clicar no card (foto, nome ou área livre) abre a moto no **painel do Dossiê**, para revisar e
  aprovar; "ver anúncio no site" continua no card. No computador da loja abre o endereço local; nos outros aparelhos, o
  endereço publicado no Tailscale (abaixo). Sem publicação, fora do computador da loja o card abre o anúncio.
- **Dossiê pelo Tailscale:** o painel do Dossiê está publicado na mesma rede do painel de atendimento, em outra porta:
  `https://<este-pc>.<rede>.ts.net:8443` (o painel de atendimento continua no endereço de sempre, sem a porta). Foi
  criado com `tailscale serve --bg --https=8443 http://127.0.0.1:8765`; para desfazer, `tailscale serve --https=8443 off`.
  O servidor descobre esse endereço sozinho (consulta o `tailscale serve` a cada 5 minutos); a variável
  `MRMOTOS_DOSSIE_URL` só é necessária para apontar outro endereço. **O Dossiê está sem senha:** qualquer aparelho que
  alcança este computador pelo Tailscale pode abrir e alterar os dossiês. Para exigir senha, grave `PAINEL_SENHA=...`
  no `.env` do Dossiê e reinicie o painel dele; o servidor daqui passa a comandar o Dossiê pela linha de comando.
- **Botão do dossiê:** no card da moto, na ficha do lead, na fila e no "Atender esta fila", **Abrir dossiê** abre o PDF
  aprovado numa aba (dali dá para baixar ou compartilhar na conversa) e **Copiar mensagem** copia o mesmo texto do
  "Preparar envio" do Dossiê. Moto sem aprovação mostra "Dossiê em revisão"; se o
  site já mostra outro preço, o card avisa antes do envio.
  Na **fila de Oportunidades** (botão 📄 da linha) e no **Atender esta fila** o PDF também fica a um clique, e a mensagem
  sugerida já apresenta o dossiê quando a moto do cliente tem um aprovado.
- **Já está na loja, ainda sem anúncio:** a fila "📦 Já está na loja, ainda sem anúncio" lista quem pediu um modelo que
  entrou pelo RevendaMais e ainda não foi publicado (só quando nenhuma unidade do modelo está no site). A mensagem
  sugerida avisa da chegada; na aba Estoque, a coluna **Clientes esperando** dá a ordem de publicação, e o filtro
  **"Para aprovar: com interessados e sem dossiê"** dá a ordem de aprovação dos dossiês.
- **Vendas do RevendaMais × painel:** cada venda lançada no RevendaMais é cruzada, por modelo e data, com as conversas. Quem
  chegou a proposta e conversava perto da data entra em **Vendas a confirmar** ("foi este cliente?"); a ficha já sugere a
  moto e o dia. Nada conta como venda sem alguém confirmar: o RevendaMais não informa o comprador. Na Visão Geral, o
  painel **"Vendas da loja × vendas confirmadas no painel"** mostra quantas vendas da loja têm conversa confirmada, quantas
  estão a conferir e quantas não passaram pelo WhatsApp acompanhado (não aparece para login que só vê a própria carteira).
- **Tempo na loja:** onde o Dossiê ligou a moto à entrada no RevendaMais, idade e giro contam da **entrada no estoque**, não
  do anúncio ("Na loja há", "Tempo até sair"); o card mostra quantos dias o anúncio levou para ir ao ar.
- **Captação:** as colunas **Na loja agora** e **Sinal** destacam as motos oferecidas por clientes cujo modelo tem comprador
  procurando e nenhuma unidade na loja (nem anunciada, nem aguardando anúncio).
- **Aba Motos → Radar do estoque:** motos no site e idade mediana, **paradas** (45+ dias e no máximo 1 lead no último
  mês: reveja preço, fotos ou anúncio), com **preço reduzido**, que **chegaram** nos últimos 7 dias (e quantos clientes
  procuravam) e que **saíram do site** nos últimos 30 dias. Cada cartão filtra a tabela.
- **"Estoque atual × quem procurou":** cada moto com idade, redução de preço, leads dos últimos 30 dias, quantos
  **desistiram por falta dela** e quantos seguem em aberto. Clique para ver a lista.
- **"Procura × oferta × giro":** por categoria, marca ou faixa de preço — motos no site, paradas, quantas saíram e em
  quanto tempo, leads e **leads por moto no site**. O sinal (🟢 comprar mais / 🔴 segurar ou rever preço) compara com a
  média da loja; confira margem e preço de compra antes de decidir.
- **"Saíram do site":** o que girou nos últimos 180 dias e em quanto tempo. A coluna **Motivo** diz se foi venda ou
  devolução (do Dossiê); "Sem registro" é anúncio que saiu do site sem venda nem devolução lançada. "Anúncio antigo" é o que já
  não existia quando o histórico começou (só estava na listagem em cache) e, como as devoluções, não entra no giro. Uma moto só conta como saída depois de faltar em leituras de dois dias diferentes.
- **"Captação":** motos que clientes querem vender, consignar ou dar na troca, com km e valor pedido, e quantos
  compradores procuram o mesmo modelo. Comece pelas que têm comprador: é compra com demanda garantida.
- **Oportunidades → "Perderam por falta — a moto está no estoque"** e **"Chegou a moto que procuravam"**: quem chamar.
- **Fila e leads:** marcação "🏍️ em estoque". **Ficha:** a moto que o cliente pediu (com foto e link) ou, se não houver,
  até 3 parecidas da mesma categoria (dentro do orçamento, quando o cliente disse quanto pode pagar).
- Se o site mudar de layout, estiver fora do ar ou vier bem menos motos que na leitura anterior, o painel usa o
  último estoque lido e avisa.

## O que a IA lê em cada conversa

Etapa do funil, motivo da perda, moto de interesse, forma de pagamento, notas do atendimento, prioridade e próximo passo.
Na versão atual (v3) também:

- **o que o cliente pode pagar** (orçamento, entrada, parcela máxima, ano mínimo) e **a moto dele** (vender, consignar ou
  troca: modelo, ano, km, valor pedido, valor oferecido pela loja);
- **roteiro do atendimento** — se o vendedor se apresentou, descobriu o pagamento, mostrou a moto, ofereceu simulação ou
  alternativa, convidou para visita, pediu o fechamento e fez follow-up. Desde 08/11 vira o **checklist por vendedor**
  da Avaliação do atendimento ("X de Y passos"), que é a nota do atendimento. Na conversa com troca de vendedor, cada
  passo vai para quem o fez (pelas mensagens de cada um); as próximas classificações poderão trazer a marcação da IA por
  vendedor, sem reclassificar nada. Cordialidade e clareza ficam só como informação do gerente; proatividade sai da tela;
- **objeção principal** do cliente, a resposta do vendedor e se o cliente seguiu depois — a aba Atendimento junta as
  respostas da própria loja que funcionaram, por objeção (material de treino);
- **financeira** citada na análise de crédito (aba Funil: aprovação por banco);
- o **trecho da conversa** que sustenta o diagnóstico e a **mensagem de retomada** pronta.

Ao passar da v2 para a v3 a base toda é reclassificada **uma vez**, em lote (estimativa: ~US$ 8 para ~3.400
conversas). O lote vai para a fila do Google e **não trava as atualizações**: o painel segue com a classificação
anterior e cada atualização confere se o lote terminou (normalmente minutos a poucas horas; o painel mostra
"IA: parte das conversas fica para a próxima rodada" enquanto isso). As telas que dependem dos campos novos vão
se completando conforme o lote volta. Para esperar e baixar na hora: `python scripts/02_classificar_ia.py --retomar`.

## Origem dos leads (links de WhatsApp por canal)

Mais da metade dos leads chega sem pista de origem. Use um link diferente em cada canal, com texto pré-preenchido —
a primeira mensagem do cliente diz de onde ele veio e o painel reconhece sozinho:

| Canal | Link (troque pelo número da loja) |
|---|---|
| Instagram (bio, stories) | `https://wa.me/5562XXXXXXXXX?text=Olá!%20Vim%20pelo%20Instagram` |
| Site | `https://wa.me/5562XXXXXXXXX?text=Olá!%20Vi%20a%20moto%20no%20site` |
| Google (anúncio, perfil) | `https://wa.me/5562XXXXXXXXX?text=Olá!%20Vi%20no%20Google` |
| OLX | `https://wa.me/5562XXXXXXXXX?text=Olá!%20Vi%20a%20moto%20na%20OLX` |
| YouTube / TikTok | `...?text=Olá!%20Vi%20no%20YouTube` / `...?text=Olá!%20Vi%20no%20TikTok` |

Também valem códigos curtos no fim do texto (`[ig]`, `[site]`, `[google]`, `[olx]`, `[fb]`, `[yt]`, `[tiktok]`, `[ind]`).
As frases reconhecidas ficam em `scripts/03_analisar_conversas.py` (`ORIGENS_TEXTO`).

## Backup

Semanal e automático pelo `atualizar.py`, criptografado (7-Zip, AES-256, nomes de arquivo inclusos), em
`E:\Backups MR Motos ChatGuru` (disco "MED - Backup"); guarda os 8 mais recentes.
Entram: exportações, classificações e transcrições (pagas), áudios (irrecuperáveis), retomadas, vendas e metas
registradas pelo time com a auditoria, logins, estoque e o histórico do estoque, e o estado do jogo e da avaliação do
atendimento (com as contestações, a configuração e o mapa de nomes dos vendedores).

**Uma vez**, defina a senha (e guarde num cofre de senhas — sem ela o backup não abre):

```
setx MRMOTOS_BACKUP_SENHA "uma-senha-forte"
```

- Fazer agora: `python backup.py` · Ver os existentes: `python backup.py --listar`
- Outro destino: `setx MRMOTOS_BACKUP_DESTINO "X:\pasta"`
- Restaurar: abra o `.7z` no 7-Zip, digite a senha e extraia na pasta do projeto; depois rode `python atualizar.py`.

## Acesso remoto (time)

```
python servidor.py --criar-usuario nome                  # gerente: vê o time todo e define metas (você digita a senha)
python servidor.py --criar-usuario aliny --vendedor aliny  # vendedor: o painel abre na fila dele
python servidor.py --convidar-usuario aliny --vendedor aliny  # ela mesma escolhe a senha: gera um link, você manda por WhatsApp
python servidor.py --vincular nome aliny                 # liga um login que já existe ('-' desliga)
python servidor.py --listar-usuarios
python iniciar_com_windows.py                            # uma vez: o servidor sobe sozinho a cada login no Windows
```

**Servidor iniciando com o Windows:** `python iniciar_com_windows.py` cria a tarefa "MR Motos - Painel",
que roda o servidor sem janela sempre que você entra no Windows; a saída fica em `dados/servidor.log`
(trocado por `servidor.log.1` a cada 5 MB).
Se o vigia encontrar a trava ocupada durante um reinício, ele aguarda e tenta novamente
a cada 10 segundos. Ao liberar a trava, assume a vigilância sem precisar de outro reinício;
apenas uma instância processa a pasta por vez.
`--status` mostra se está rodando, `--parar` para agora, `--remover` desfaz. Com a tarefa ativa, não abra
`python servidor.py` num terminal ao mesmo tempo (os dois disputariam a porta 8080). O computador precisa
estar ligado, com a sua conta aberta e sem suspender.

**Login ligado ao vendedor:** a parte do nome basta (`aliny`, `mateus`, `diogo`); se houver dúvida, o comando
lista os nomes. Ao entrar, o vendedor cai direto na aba Oportunidades com a própria fila; o filtro Vendedor
continua livre para ver o time todo.

- Na loja: `http://192.168.1.4:8080` · Pelo Tailscale: `http://marcelomed:8080`
- HTTPS pelo Tailscale (recomendado): `tailscale serve --bg 8080` → `https://marcelomed.taild2c510.ts.net`
- Pelo servidor, retomadas, vendas e metas são compartilhadas e registram quem fez; a ficha carrega só a conversa aberta.
- Criar, trocar a senha ou remover usuário (`--remover-usuario nome`) vale na hora, sem reiniciar o servidor.
- **Convite (`--convidar-usuario`):** o link abre pelo Tailscale sem pedir login, a pessoa escolhe a própria
  senha e o link vale só uma vez (por padrão, 7 dias; `--dias-convite N` muda isso). Serve também para
  redefinir a senha de quem esqueceu — a senha antiga continua valendo até o link ser usado.
- 10 senhas erradas em 10 minutos bloqueiam só o aparelho que errou (também pelo Tailscale), não o time todo.
- **Nunca** abra a porta no roteador nem crie link público: o painel tem dados pessoais de clientes.

## Pastas

| Pasta | O que tem |
|---|---|
| `raw/` | Caixa de entrada: exportações novas do ChatGuru (`rejeitados/`: CSVs que não eram o relatório de Mensagens) |
| `csv_processados/` | Histórico de todas as exportações já incorporadas (`originais/`: as metades enviadas/recebidas antes de juntar) |
| `dados/` | Conversas processadas, classificações da IA, áudios, transcrições, estoque e registros do time. **Dados pessoais — não compartilhar** |
| `dashboard/` | O painel (`index.html`). `data.js` e `mensagens.js` são gerados pelo `atualizar.py`; `vendor/` tem o Chart.js |
| `scripts/` | `00a_juntar_exportacoes` → `00_audios` → `00b_estoque` → `00c_dossie` → `00d_vendas_rm` → `01_preprocessar` → `02_classificar_ia` → `03_analisar_conversas` |
| `tests/` | Testes automáticos com uma base inventada (nenhum dado real) |
| (raiz) | `atualizar.py` (roda tudo), `servidor.py` (painel remoto + vigia), `iniciar_com_windows.py`, `vigiar.py` (vigia sem servidor), `backup.py` |

## Configurações

| O quê | Onde |
|---|---|
| Chave do Gemini | variável de ambiente `GEMINI_API_KEY` (`setx GEMINI_API_KEY "..."`) |
| Modelo e nível de raciocínio da IA | `scripts/02_classificar_ia.py` (`MODELO_PADRAO`, `NIVEL_RACIOCINIO`) |
| Instruções da IA (categorias, motivos, prioridade) | `scripts/02_classificar_ia.py` (`SYSTEM_PROMPT`). Ao mudar, suba `VERSAO_PROMPT` para reclassificar tudo |
| Horário comercial | `scripts/01_preprocessar.py` (`HORARIO_COMERCIAL`) **e** `dashboard/app.js` (`HORARIO_COMERCIAL`) |
| Moto parada / chegada recente | `dashboard/app.js` (`DIAS_PARADA` = 45, `DIAS_CHEGOU` = 7) |
| Frases de origem dos links | `scripts/03_analisar_conversas.py` (`ORIGENS_TEXTO`) |
| Link das conversas no ChatGuru | `dashboard/app.js` (`CHATGURU_URL_TEMPLATE_PADRAO`) |

## Custos (Gemini 3.8 Flash, preços até 31/12/2026)

- Classificação (v3): ~US$ 0,0025 por conversa, estimativa (≈ US$ 8 para 3.400 conversas em lote; atualizações diárias
  custam centavos). A v2 custava ~US$ 0,0015: o prompt e a resposta da v3 são maiores — confira o consumo real no
  resumo de tokens que o script imprime.
  Até 500 conversas novas vão em chamadas diretas paralelas (poucos minutos); acima disso, em lote (metade do preço,
  mas a fila do Google pode levar horas — sem travar o painel).
- Transcrição: ~US$ 0,0008 por áudio de 30 s.
- Teste com poucas conversas antes de uma mudança grande: `python scripts/02_classificar_ia.py --amostra 20`.

## Problemas comuns

| Mensagem | O que fazer |
|---|---|
| "Os links já expiraram" | Exporte de novo e salve em `raw/` logo em seguida (com o servidor rodando, o resto é automático) |
| "⚠️ A atualização automática falhou" no painel | Veja o fim de `dados/atualizacao.log`; corrija o CSV (ou apague-o de `raw/`) |
| "… movido para raw/rejeitados/" | O arquivo não era o relatório de **Mensagens** do ChatGuru (ou estava vazio). Nada a fazer se foi engano |
| "Última atualização com avisos" no painel | O painel foi gerado, mas uma etapa falhou (IA, áudios, estoque ou backup); o aviso diz qual. Detalhes em `dados/atualizacao_etapas.json` |
| "IA: parte das conversas fica para a próxima rodada" | Normal durante uma reclassificação em lote ou após uma falha pontual: a próxima atualização completa |
| "Outra atualização já está rodando" | O servidor (ou outro terminal) está processando. Espere terminar; a vigia tenta de novo sozinha |
| "Não foi possível salvar" ao registrar retomada ou venda | O servidor caiu ou a conexão falhou; nada foi gravado. Tente de novo |
| "Defina a senha do backup" | Rode uma vez `setx MRMOTOS_BACKUP_SENHA "..."` |
| "Destino indisponível" no backup | O disco E: não está conectado; o backup roda na próxima atualização |
| "Cota de lote cheia (429)" | Normal na conta nova; o script envia o restante na próxima rodada. Rode `atualizar.py` de novo depois |
| "❌ Sem créditos na conta do Gemini" (402) | Acabou o saldo pré-pago. Recarregue em [ai.studio/projects](https://ai.studio/projects) → Billing. Até lá, áudios novos não são transcritos e conversas novas usam as regras de palavras-chave em vez da IA; nada se perde, é só classificado de novo assim que houver crédito |
| "faltam as colunas …" | O CSV não é o relatório de **Mensagens** do ChatGuru, ou os cabeçalhos foram editados |
| Atualização interrompida (servidor fechado no meio, Ctrl+C) | Nada a fazer: quando o servidor volta, a vigia conclui a rodada sozinha com o histórico |
| Classificação em lote interrompida | `python scripts/02_classificar_ia.py --retomar` espera o lote em andamento e baixa o resultado |

## Para quem mexe no código

Os testes usam uma base inventada (`tests/sintetico.py`), sem dados reais e sem chamar o Gemini:

```
pip install -r requirements.txt pytest
python -m pytest tests                      # pipeline, IA simulada, servidor, estoque
python tests/sintetico.py C:\temp\base --servir   # painel com a base inventada em http://localhost:8799
```

O teste do painel no navegador (`tests/painel_smoke.js`) precisa de `npm install playwright` e
`npx playwright install chromium`; sem eles, é pulado. O GitHub roda tudo a cada push (`.github/workflows/testes.yml`).
# Ajustes locais de 02/10/2026 (sem reclassificar a base)

O painel conserva as análises pagas. As melhorias abaixo usam os dados existentes;
novos CSVs seguem o processamento normal, que pode chamar Gemini somente para
conversas novas/alteradas e áudios ainda não transcritos. Não foi feita uma comparação
paga entre análise incremental e análise completa.

- **Validade da análise:** a ficha mostra a data da IA e avisa quando o histórico atual
  difere do que foi analisado. O resumo anterior continua disponível e deve ser conferido
  contra as mensagens. O topo avisa quantas análises estão nessa situação.
  Um fechamento inferido por análise desatualizada não encerra a fila nem conta como
  venda sugerida até nova análise/conferência. Vendas confirmadas pelo time são preservadas.
- **Responsável:** por padrão é quem realizou o último atendimento humano entregue.
  Templates, erros de envio e a conta de análise automática não mudam a carteira.
  É uma inferência pelo CSV, pois o relatório não informa a atribuição oficial do ChatGuru.
  A ficha separa primeira resposta, último atendimento e passagens entre vendedores.
  O gerente pode definir o responsável atual em **Conferir análise e responsável**.
  A venda confirmada mantém o vendedor informado no registro da venda.
- **Prioridade diária:** encerrados ficam sem retomada; retornos vencidos, resposta recente
  pendente e chegada da moto procurada ganham prioridade. Intenção alta sem atividade por
  mais de 7 dias passa a média, e após 30 dias passa a baixa. A fila mantém seus filtros
  de cadência e janela. A ficha mostra a indicação original da IA e o motivo da prioridade
  de hoje. O cálculo acompanha a virada do dia, sem chamada à IA.
- **Conferência humana:** etapa, gargalo, modelo, marca e prioridade podem ser corrigidos
  na ficha. São guardados em `dados/ajustes_leads.json`, separados do cache pago, com
  autor/data e auditoria em `dados/registros_log.jsonl`. Campos vazios voltam à análise
  original. Quando a conversa muda, as correções de análise aguardam nova conferência;
  o responsável definido continua valendo. Sem servidor, ficam só neste navegador.
  A nota da IA é da conversa inteira, incluindo participantes; não isola o desempenho
  individual (desde 08/11 a avaliação por pessoa usa o checklist por vendedor; veja "Avaliação do
  atendimento"). Tempo da primeira resposta é atribuído a quem respondeu primeiro.
- **Histórico da IA:** nova aba no menu superior, disponível ao gerente. A visão
  **Últimas análises salvas** mostra uma análise por conversa, data, modelo, tokens
  disponíveis, validade e acesso à ficha atual. Não é um histórico de todas as versões.
  **Chamadas e respostas registradas** mostra o diário, incluindo respostas inválidas,
  falhas, tentativas, duração, análise completa/incremental, áudios e operações de lote.
  Há filtros por data da operação, tipo, resultado e busca por conversa/modelo/execução,
  resumo dos tokens medidos, evolução diária e paginação. Os filtros gerais por primeiro
  contato não se aplicam a esta aba. **Atualizar registros** apenas relê os arquivos locais.
  No fim dessa aba, **Consumo e conferências do time** mantém o acompanhamento mensal.
  **Custo estimado em reais** mostra o total dos registros calculáveis e uma coluna por
  registro. Usa a tabela paga oficial do Gemini 3.8 Flash, consultada em 02/10/2026,
  com desconto de lote e tratamento da entrada em cache. Inclui raciocínio na saída.
  As tarifas publicadas para janeiro de 2027 são selecionadas pela data da operação.
  A conversão inicial usa PTAX de venda de 02/10/2026: US$ 1 = R$ 5,2238.
  O filtro **Dólar em reais** permite simular outra cotação sem salvar mudanças no servidor.
  Todas as datas usam essa cotação de referência, não uma série de câmbio histórico.
  No cache antigo, a modalidade de cobrança não foi registrada: o custo aparece como
  uma faixa entre lote e chamada direta. Novas análises guardam essa modalidade.
  Modelo sem tarifa cadastrada ou medição incompleta aparece como **Não disponível**;
  esses valores não entram no total. O valor é estimado, sem impostos, spread, créditos,
  armazenamento ou serviços extras; não substitui a fatura do Google. Fontes:
  [preços Google](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.8-flash) e
  [PTAX Banco Central](https://ptax.bcb.gov.br/ptax_internet/consultarUltimaCotacaoDolar.do).
  `dados/uso_tokens.jsonl` registra as próximas operações; o diário começa vazio se não
  houve novas chamadas desde a implantação. A consulta nunca dispara uma análise.
  Não é possível reconstruir o gasto histórico completo a partir do cache antigo.
  “Sem medição” não significa custo zero. Envios/consultas de lote são operações;
  cada resultado de lote aparece separado por conversa. Os registros não guardam
  mensagens, transcrições, nomes, chaves nem textos de erros da API. Os nomes exibidos
  vêm do painel atual. Correções humanas continuam na auditoria local separada.
  Tokens de leitura do cache são parte da entrada; não são somados duas vezes.
  Para configurar um alerta mensal, crie `dados/operacao_config.json` com
  `{"limite_tokens_mes": 1000000}` (substitua pelo limite desejado). É um alerta em tokens,
  não um bloqueio de chamadas nem um orçamento monetário. Os registros não guardam mensagens.
- **Ingestão:** `dados/ingestao_csv.json.gz` reaproveita os CSVs já incorporados.
  Arquivos alterados/removidos/reordenados provocam reconstrução; a multiplicidade de
  mensagens idênticas dentro de um mesmo CSV é mantida. O cache é descartável, e os
  originais continuam no histórico. Ao alterar regras de ingestão, suba `VERSAO_INGESTAO`.
  Para forçar reconstrução local, defina `MRMOTOS_RECONSTRUIR_CSV=1` ao executar o pré-processamento.
- **Privacidade do envio:** futuras requisições omitem o nome no cabeçalho do chat,
  preservam etiquetas reconhecidas e mascaram e-mails e endereços explicitamente escritos
  como rua/avenida/alameda/travessa, além do mascaramento já existente. Não é anonimização
  completa de texto livre. O hash canônico continua igual, evitando reclassificação em massa.

O login pelo navegador agora usa sessão de até 8 horas e botão **Sair**. Trocar a senha
ou remover o login invalida a sessão. A sessão também termina ao reiniciar o servidor.
Clientes de API com HTTP Basic continuam compatíveis. Use HTTPS pelo acesso remoto;
na rede local HTTP, o cookie não usa `Secure`, pois não funcionaria nesse protocolo.

Por compatibilidade, os logins atuais mantêm o acesso à equipe. Para restringir um
login já vinculado a vendedor à sua carteira, execute no terminal do projeto:

```powershell
python servidor.py --escopo NOME_DO_LOGIN carteira
```

Para devolver acesso à equipe, use `--escopo NOME_DO_LOGIN equipe`. O servidor filtra
`data.js`, retomadas, vendas e correções, bloqueia outras conversas e gravações fora
da carteira, e impede baixar `mensagens.js` inteiro. O gerente continua vendo todos.
Depois de mudar o escopo ou transferir uma carteira, recarregue o painel. Dados já
carregados numa aba anterior não podem ser retirados da memória do navegador.

O backup agora inclui código, painel, CSVs em espera, correções e diário de tokens.
Para conferir a restauração do último arquivo, sem extrair sobre a produção:

```powershell
python backup.py --testar-restauracao
```

Cada novo backup também executa esse teste antes de remover backups antigos.
O teste extrai numa pasta temporária em `scratch/`, valida JSONs e reconstrói o painel
com o código local e as classificações restauradas, sem Gemini. A pasta é removida ao
terminar; o resultado fica em `dados/backup_restauracao.json`. Não testa a senha de
um futuro computador nem abre acesso remoto. Guarde a senha do backup separadamente.
Para uma segunda cópia criptografada, configure `MRMOTOS_BACKUP_DESTINO_SECUNDARIO`
com uma pasta independente (disco externo ou pasta de sincronização já configurada).
O próximo backup copia e confere o conteúdo por SHA-256. Nenhum destino secundário
foi escolhido nem serviço externo contratado por estes ajustes.

`MRMOTOS_SEM_IA=1` bloqueia as chamadas de classificação/transcrição e consultas de
lote. Foi usado nas operações locais desta entrega; não ativa esse bloqueio permanente
no funcionamento normal da loja.
