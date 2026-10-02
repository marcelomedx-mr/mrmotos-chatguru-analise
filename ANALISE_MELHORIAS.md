# Análise de melhorias — painel ChatGuru / MR Motos

## Atualização de 02/10/2026

Implementadas melhorias locais sem chamadas adicionais ao Gemini:

- Cache incremental da IA (resumo anterior + contexto recente + mensagens novas),
  com confirmação de prefixo, limite de rodadas e retorno ao histórico completo quando necessário.
- Aviso de CSV rejeitado encerrado após importação posterior concluída.
- Validade por conversa comparada com o cache pago, data da análise e aviso no painel.
- Primeira resposta, último atendimento humano e passagens entre vendedores; responsável
  definido pelo gerente, separado do vendedor da venda confirmada.
- Prioridade diária por recência, resposta pendente, retornos, encerramento e chegadas ao estoque.
- Correções humanas separadas/auditadas, com nova conferência exigida após mudanças na conversa.
- Diário de tokens para operações futuras, inclusive respostas inválidas, e alerta mensal configurável.
- Aba **Histórico da IA** para o gerente: últimas análises e diário de chamadas separados,
  filtros, paginação, evolução diária, tokens medidos, falhas/tentativas e acesso à ficha.
  Consulta local sem IA; sem reconstrução fictícia do consumo anterior ao diário.
- Estimativa em reais no histórico, com tabela oficial por data, desconto de lote,
  entrada em cache, cotação de referência editável e faixa para modalidade antiga desconhecida.
  Não altera o cache pago nem consulta APIs de IA ou câmbio ao abrir o painel.
- Ingestão reaproveita CSVs inalterados e reconstrói quando o histórico muda, mantendo multiplicidade.
- Login com sessão/saída e carteira restrita opcional aplicada no servidor.
- Mascaramento de nome no cabeçalho, e-mails e endereços explícitos no payload futuro,
  preservando hashes existentes. Não é anonimização completa de texto livre.
- Backup com código/caixa de entrada/dados locais, restauração isolada a cada novo backup
  e segundo destino criptografado configurável. Restauração real conferida: 4.002 análises/conversas.

Os logins existentes mantêm acesso à equipe até configuração explícita da carteira.
Não foi escolhido destino secundário nem feita integração com serviços externos.
Histórico da IA e custos em reais conferidos no Chromium (desktop/celular), com 122 testes na suíte e
validação local de 4.002 análises preservadas, nenhum registro fictício de chamada
e nenhuma chamada adicional ao Gemini. O diário está vazio até as próximas operações normais.
Comparação paga entre respostas incrementais/completas, política de retenção e integração
ChatGuru API continuam fora desta entrega. Configuração e limites em `COMO_USAR.md`.

Os achados históricos abaixo são preservados como histórico da revisão anterior.

**Revisão de 24/09/2026.** Substitui a análise de 23/09/2026, que está no histórico do git (commit `2c76ed3`). A maior parte dela já foi implementada.

**Escopo.** Li por inteiro:
- todo o Python: `atualizar.py`, `vigiar.py`, `servidor.py`, `backup.py`, `iniciar_com_windows.py` e `scripts/00a` a `03`;
- o `dashboard/app.js`.

O `index.html` e o `style.css` li só em parte. As pastas com dados (`raw/`, `csv_processados/`, `dados/`) não estão no repositório, então nada rodou contra a base real. Os achados vêm da leitura do código. Os marcados **(reproduzido)** foram confirmados em teste isolado, no Chromium ou no Node. Python e JS passam na checagem de sintaxe.

**Diagnóstico.** A base está sólida:
- arquivos gravados de forma atômica;
- casos de borda bem tratados (envio com erro, metade da exportação, links de áudio que vencem);
- avisos por etapa;
- documentação clara.

Os riscos que sobraram são de outro tipo:
- **Segurança:** um texto vindo do cliente pode virar código no painel.
- **Disponibilidade:** o painel depende de um CDN.
- **Falhas silenciosas ou que travam a vigia.**
- **Métricas ainda abertas** da análise anterior.

## Situação depois da implementação (24/09/2026, à tarde)

A maior parte deste documento já foi implementada no branch `claude/lucid-davinci-e3f4dn`, com testes automáticos
(39 testes com uma base inventada + o painel aberto no Chromium, rodando no GitHub a cada push).

| Item | Situação |
|---|---|
| 2.1 a 2.8 — XSS, Chart.js local, CSV errado, trava entre atualizações, estoque, desfazer, data do filtro, `--amostra` | **Corrigidos** |
| 3 — erro 400, lote sem travar a vigia, log do servidor, transcrição com falha | **Corrigidos** |
| 3 — backup também fora do PC e teste de restauração periódico | Aberto |
| 4.1 e 4.2 — cabeçalhos de segurança (CSP, X-Frame-Options, CORP) e CSV sem fórmula | **Feitos** |
| 4.3 a 4.6 — login com "sair", restringir o que cada vendedor vê, prazo de retenção, mascarar nome/e-mail para o Gemini | Abertos (dependem de decisão da loja) |
| 5.1 — acerto da IA pelas vendas conferidas | **Feito** (aviso na Visão geral) |
| 5.3 — conversão por safra (14 e 30 dias) | **Feito** |
| 5.5 — restrições da oferta e origem real | **Feitos**: critérios de compra pela IA v3; origem pelo texto pré-preenchido do link de WhatsApp |
| 5.2, 5.4, 5.7 e funil por acontecimentos — prioridade que envelhece, dono do lead, "hoje" único | Abertos |
| 5.6 — API do ChatGuru | Aberto (a documentação da API não pôde ser consultada deste ambiente) |
| 6 — testes e CI | **Feitos** |
| 6 — duplicações, código sem uso, consolidar o histórico de CSVs | Abertos |
| 6 — conversa carregada sob demanda pelo servidor | **Feito** (`/api/conversa/<id>`) |

Além disso, entraram: histórico e inteligência de estoque (idade, redução de preço, motos paradas, saídas, giro por
categoria/marca/faixa de preço, chegadas × quem procurava), captação (motos oferecidas × compradores), IA v3
(critérios de compra, moto do cliente, roteiro do atendimento, objeções com as respostas que funcionaram,
financeira, evidência e mensagem de retomada), modo atendimento em coluna estreita, busca global, tema claro,
metas do mês e ranking dos templates de retomada. Detalhes de uso no `COMO_USAR.md`.

## 1. O que a análise anterior pediu e onde está

| # | Recomendação de 23/09 | Situação |
|---|---|---|
| 1 | Fila sem o filtro de período; janela que não esconda D+14/D+21 | Feito |
| 2 | Envio com erro não encerra a espera; pendência "envio falhou" | Feito |
| 3 | Venda confirmada × sugerida pela IA | Feito (confirmação manual). **Aberto:** conversão por safra com maturação igual (7/14/30 dias) |
| 4 | Retomada com resultado, próximo contato e sincronização entre telas | Feito |
| 5 | Evidência por diagnóstico, correção humana, amostra de avaliação, prioridade recalculada | **Aberto** (ver 5.1 e 5.2) |
| 6 | Textos alinhados ao indicador; "Origem não identificada" | Feito. **Aberto:** origem/campanha real |
| 7 | Restrições da oferta (orçamento, entrada, parcela); dono do lead | **Aberto** |
| 8 | Funil por acontecimentos | **Aberto**: o funil continua cumulativo ([app.js:1968](dashboard/app.js#L1968)) |
| 9 | Vigia, áudios por arquivo, avisos por etapa, gravação atômica, usuários sem reiniciar, metadados | Feito |

## 2. Corrigir primeiro: bugs confirmados

### 2.1 Segurança: texto com aspas vira código no painel (reproduzido)

**O problema.** A função `esc()` ([app.js:2639](dashboard/app.js#L2639)) protege o HTML com `textContent` + `innerHTML`. Esse método troca `<`, `>` e `&`, mas **não troca aspas**. Mesmo assim, a função é usada dentro de atributos HTML (`title="…"`, `value="…"`, `aria-label="…"`) em 19 pontos do código.

Um valor com `"` fecha o atributo e cria atributos novos. No teste, `esc('Joao" onmouseover="…" x="')` dentro de `aria-label="…"` gerou um atributo `onmouseover` de verdade.

**Por onde entra.** Textos que chegam a esses atributos:
- **nome do cliente** ([app.js:1530](dashboard/app.js#L1530), na fila): vem do nome do chat no ChatGuru, que costuma ser o nome de perfil do WhatsApp. Ou seja, quem escolhe é o próprio cliente;
- observação da retomada ([app.js:1544](dashboard/app.js#L1544)): digitada por qualquer login e mostrada ao time todo;
- `proximo_passo` da IA ([app.js:2224](dashboard/app.js#L2224)): escrito a partir das mensagens do cliente;
- moto da venda ([app.js:1078](dashboard/app.js#L1078)) e nomes do estoque do site.

**O que um ataque consegue.** Um texto montado para isso roda script no navegador de quem abre o painel. O script consegue:
- ler `DASHBOARD_DATA` e `MENSAGENS`: todos os leads, telefones e conversas;
- mandar esses dados para fora, porque não há Content-Security-Policy;
- gravar vendas e retomadas em nome do usuário logado.

Mesmo sem má intenção, um `proximo_passo` com aspas (ex.: `Enviar "Oi, tudo bem?"`) já quebra o HTML da linha.

**Correção (poucas linhas):**
- `esc()` passa a trocar também `"` → `&quot;` e `'` → `&#39;`.
- Os `onclick="openLeadModal('${c.id}')"` inline ([app.js:1552](dashboard/app.js#L1552) e os demais) viram `data-id` + listener. Isso permite ligar uma CSP (ver 4.1).

### 2.2 Sem internet, o painel inteiro para

**O problema.** O Chart.js vem do CDN jsdelivr, sem `integrity` ([index.html:11](dashboard/index.html#L11)). Logo no início, o `app.js` usa `Chart` ([app.js:46](dashboard/app.js#L46)). Se o CDN não carregar (queda da internet da loja, bloqueio, CDN fora do ar), o script para nessa linha e **nada** aparece. Isso vale até para a fila, que nem usa gráfico.

**Correção.** Servir `chart.umd.min.js` de dentro de `dashboard/`, pasta que o servidor já entrega. Com isso, a página com dados pessoais também deixa de carregar um script de terceiros.

### 2.3 Um CSV errado em `raw/` trava os certos até reiniciar o servidor

**O problema.** Um CSV sem as colunas do ChatGuru faz o `01_preprocessar` abortar a rodada inteira ([01_preprocessar.py:507](scripts/01_preprocessar.py#L507)). Em seguida, a vigia põe na lista de falhas **todos** os arquivos daquela rodada ([vigiar.py:189](vigiar.py#L189)). O COMO_USAR manda apagar o CSV errado, mas mesmo depois disso as exportações válidas continuam ignoradas até o servidor reiniciar.

**Por que é provável.** O COMO_USAR sugere configurar o navegador para baixar direto em `raw/`. Assim, os próprios botões "Exportar CSV" e "Exportar fila" do painel salvam lá arquivos que não são do ChatGuru.

**Correção.** O `00a` já classifica esse arquivo como `"outro"`. A vigia pode:
1. mover esse arquivo para `raw/rejeitados/`;
2. avisar no painel;
3. seguir com os arquivos válidos.

### 2.4 Duas atualizações ao mesmo tempo

**O problema.** A trava contra duas rodadas simultâneas só vale dentro do processo da vigia ([vigiar.py:42](vigiar.py#L42)). O servidor agora sobe sozinho com o Windows. Se alguém rodar `python atualizar.py` à mão, ou deixar o `vigiar.py` aberto, dois pipelines processam os mesmos arquivos. Consequências:
- os dois pagam a IA pelas mesmas conversas;
- um falha ao mover o CSV que o outro já moveu;
- um pode ler o `conversas_processadas.json` enquanto o outro ainda grava (esse arquivo não é gravado de forma atômica).

**Correção.** Uma trava entre processos no `atualizar.py`: arquivo `dados/.atualizando.lock`, criado com exclusividade, com o PID de quem criou e limpeza de trava órfã.

### 2.5 Falha no estoque aparece como "ok"

**O problema.** Quando o site não responde ou muda de layout, o `00b_estoque.py` só avisa e faz `return` ([00b_estoque.py:89](scripts/00b_estoque.py#L89)). O código de saída fica 0, o `atualizar.py` registra a etapa como "ok" e o painel nunca mostra o aviso "estoque do site não foi lido", que já existe.

**Correção.**
- `sys.exit(1)` nos dois ramos de falha.
- Não sobrescrever o estoque quando a nova leitura vier muito menor que a anterior (ex.: menos da metade), porque isso indica leitura parcial.

### 2.6 "Desfazer" apaga o último registro de qualquer pessoa

**O problema.** Com `desfazer`, o `POST /api/retomadas` remove o último item da lista, seja de quem for ([servidor.py:403](servidor.py#L403)). Se uma pessoa registra e outra registra logo depois, o "desfazer" da primeira apaga o registro da segunda.

**Correção.** Desfazer só o último registro do próprio usuário, ou mandar o `em` do registro e conferir antes de apagar.

Vendas têm um problema parecido: cada gravação sobrescreve a anterior, sem histórico ([servidor.py:413](servidor.py#L413)). Para auditoria, guardar as versões anteriores: quem mudou, quando e o quê.

### 2.7 Filtro "7/30 dias" começa um dia depois (reproduzido)

**O problema.** O `aplicarPreset` calcula a data inicial com `toISOString()` ([app.js:350](dashboard/app.js#L350)), que converte para UTC. Quando a última mensagem da base é das 21h em diante (horário de Brasília), o período "7 dias" começa em 17/09 em vez de 16/09.

**Correção.** Usar a mesma formatação de data local de `somarDias`.

### 2.8 `--amostra` classifica tudo

**O problema.** No `02_classificar_ia.py`, o ramo de chamadas diretas ([linha 614](scripts/02_classificar_ia.py#L614)) vem antes do `--amostra` ([linha 621](scripts/02_classificar_ia.py#L621)). Com até 500 pendentes, `--amostra 20` manda **todas** as conversas para o Gemini, e todas são cobradas.

**Correção.** Inverter a ordem dos dois ramos.

## 3. Robustez do pipeline e da operação

- **Erro 400 numa só conversa derruba a IA em toda rodada.**
  - Hoje, os erros 400, 401, 403 e 404 interrompem tudo ([02:373](scripts/02_classificar_ia.py#L373), [02:402](scripts/02_classificar_ia.py#L402)). Para chave ou modelo errado, faz sentido.
  - Um 400 causado por uma conversa específica derruba a rodada inteira. Como a conversa continua pendente, isso se repete em toda atualização.
  - Enquanto isso, as chamadas em paralelo continuam sendo cobradas, e até 24 respostas já recebidas se perdem, porque o cache só é salvo a cada 25.
  - Sugestão: tratar 400 como falha daquela conversa, parar só com 401/403/404 e salvar o cache antes de propagar o erro.
- **Lote grande bloqueia a vigia por horas.**
  - Com mais de 500 pendentes (ex.: depois de subir `VERSAO_PROMPT`), o `atualizar.py` fica esperando o Batch API, em laço, por até 48 h ([02:515](scripts/02_classificar_ia.py#L515)).
  - Durante essa espera, nenhuma exportação nova chega ao painel. A vigia só baixa os áudios.
  - Sugestão: enviar o lote, gerar o painel com as classificações antigas e conferir o lote nas rodadas seguintes (um `--retomar` que não espera).
- **`dados/servidor.log` cresce sem limite.**
  - O arquivo só é trocado quando o servidor inicia ([servidor.py:485](servidor.py#L485)).
  - Cada aba aberta grava ~3 linhas por minuto (consultas de status e registros). Com o PC sempre ligado, o log cresce por semanas.
  - Sugestão: não registrar essas consultas quando respondem 200, e trocar o arquivo por tamanho durante a execução.
- **Transcrição que falha passa como "ok".** Só links vencidos geram o código 2 ([00_audios.py:243](scripts/00_audios.py#L243)). Se o Gemini recusar todas as transcrições (cota esgotada, chave inválida), o painel não avisa.
- **O backup fica só no disco E:.**
  - Um disco sempre ligado ao mesmo PC se perde junto em furto, incêndio ou ransomware. O `.7z` já sai criptografado, então dá para mandar uma cópia também para a nuvem (ex.: Google Drive).
  - Vale um teste de restauração periódico: abrir o último backup e conferir que `classificacao_ia.json` lê.
  - A senha vai na linha de comando do 7-Zip ([backup.py:88](backup.py#L88)), onde outros processos da mesma conta conseguem vê-la. Num PC de uso único, o risco é baixo.

## 4. Segurança e LGPD (reforços)

1. **Cabeçalhos no servidor** ([servidor.py:280](servidor.py#L280)):
   - `Cross-Origin-Resource-Policy: same-origin`: impede que outra página inclua `data.js` ou `mensagens.js` como script;
   - `X-Frame-Options: DENY`: impede que o painel seja embutido em outra página;
   - depois de 2.1 e 2.2, uma Content-Security-Policy que só aceite scripts do próprio painel.
2. **Exportação CSV** ([app.js:2597](dashboard/app.js#L2597)): no Excel, célula que começa com `=`, `+`, `-` ou `@` vira fórmula. O nome do cliente é texto livre. Prefixar `'` nesses casos.
3. **Login sem "sair".**
   - Com HTTP Basic ([servidor.py:189](servidor.py#L189)), o navegador guarda a senha até ser fechado.
   - Num computador compartilhado da loja, a próxima pessoa registra retomadas e vendas no nome de quem entrou antes.
   - Se isso acontecer na prática: login com cookie de sessão, botão "sair" e expiração.
4. **Todo login vê a base inteira.** O vínculo com o vendedor só escolhe qual fila abre primeiro. Se a intenção é que cada vendedor veja só os próprios leads, o filtro precisa ser feito no servidor.
5. **Retenção.**
   - Áudios, transcrições e conversas ficam guardados sem prazo. A LGPD pede guardar os dados só enquanto houver finalidade.
   - Definir um prazo (ex.: áudios com mais de 12 meses) e apagar de forma automática.
6. **O que vai para o Gemini.**
   - O mascaramento cobre CPF, telefone e datas ([02:197](scripts/02_classificar_ia.py#L197)).
   - O nome do chat vai inteiro ([02:229](scripts/02_classificar_ia.py#L229)). E-mails e endereços dentro do texto também vão.
   - Dá para mascarar e-mails e mandar só as etiquetas do chat (interesse, canal, status), sem o nome da pessoa.

## 5. Produto e métricas

1. **Medir o acerto da IA com o que o time já confirma.**
   - Cada "✅ Confirmar venda" ou "✗ Não comprou" numa venda sugerida é um rótulo de verdade.
   - Um cartão "a IA indicou N vendas; o time confirmou X e negou Y" mostra a precisão real, sem trabalho extra.
   - O mesmo cruzamento vale para as retomadas com resultado ("perdido", "comprou") contra o motivo e a prioridade que a IA deu.
   - É o começo do item 5 da análise anterior.
2. **Prioridade que envelhece.**
   - A prioridade de retomada fica em cache enquanto a conversa não muda ([02:242](scripts/02_classificar_ia.py#L242)). Um lead "alta" parado há semanas continua "alta".
   - Proposta: a IA registra intenção e contexto uma vez só. O painel recalcula a prioridade do dia com recência, retorno combinado, estoque novo e resultado das retomadas.
3. **Conversão por safra.** Comparar "leads da semana X que viraram venda em até 14/30 dias". A conta atual (vendas do período ÷ leads do período) penaliza as semanas recentes, que ainda não tiveram tempo de fechar.
4. **Dono do lead.**
   - O vendedor principal é quem mandou mais mensagens ([01:773](scripts/01_preprocessar.py#L773)).
   - Quando a conversa tem mais de um vendedor, espera, venda e "não deu seguimento" podem cair na pessoa errada.
   - Separar três papéis: quem respondeu primeiro, o dono atual (quem falou por último) e quem fechou.
5. **Funil por acontecimentos, restrições da oferta e origem real:** continuam como na análise anterior (itens 6 a 8).
6. **Menos dependência da exportação manual.**
   - Hoje tudo depende de exportar do ChatGuru e processar em até 10 minutos.
   - Se o ChatGuru oferecer API ou webhook de mensagens (a confirmar com eles), a fila fica quase em tempo real e acaba o problema dos links de áudio que vencem.
7. **Um só "hoje".**
   - Parte do painel conta os dias a partir da última mensagem exportada (`REF`, [app.js:26](dashboard/app.js#L26)); outra parte, a partir do relógio do computador ([app.js:1411](dashboard/app.js#L1411)).
   - Com dados de dois dias atrás, "parado há N dias" e "follow-up atrasado N dias" discordam.
   - Escolher uma referência só, ou mostrar as duas explicitamente.

## 6. Manutenção do código

- **Não há testes.**
  - São ~10 mil linhas, com muita lógica de datas e regras: junção de enviadas + recebidas, deduplicação, sinais de follow-up, cadência.
  - Proposta: testes com CSVs sintéticos (sem dados reais) e um GitHub Action que roda `pytest` a cada push. Isso pegaria regressões como as de 2.3, 2.5 e 2.7.
- **Listas e regras duplicadas.**
  - O catálogo de modelos existe três vezes ([01:170](scripts/01_preprocessar.py#L170), [03:30](scripts/03_analisar_conversas.py#L30), [03:658](scripts/03_analisar_conversas.py#L658)).
  - O horário comercial está no Python e no JS ([01:445](scripts/01_preprocessar.py#L445), [app.js:23](dashboard/app.js#L23)).
  - `chave_audio`, `carregar_json`/`salvar_json` e a leitura de variáveis do registro do Windows se repetem em vários scripts.
  - Proposta: um `scripts/comum.py` para o que é compartilhado. O horário comercial pode ir para o painel dentro do `data.js`.
- **Código e arquivos sem uso.**
  - `tempo_medio_resposta_min` e `tempos_resposta_individuais` ([01:693](scripts/01_preprocessar.py#L693)) não são lidos por nenhum outro arquivo, e ainda contam templates e erros como resposta.
  - O `analise_completa.json` ([03:1221](scripts/03_analisar_conversas.py#L1221)) é gravado a cada rodada, com indentação, e ninguém o lê.
  - Os classificadores por palavra-chave (~500 linhas do `03`) rodam em todas as conversas, mas hoje só servem de reserva quando falta a IA.
- **Crescimento.**
  - Cada rodada relê todo o histórico de CSVs ([01:487](scripts/01_preprocessar.py#L487)).
  - Para abrir uma ficha, o painel baixa o `mensagens.js` inteiro ([03:998](scripts/03_analisar_conversas.py#L998)), que hoje tem ~5 MB e só cresce.
  - Com o servidor no ar, uma rota `/api/conversa/<id>` pode entregar só a conversa aberta, e o histórico de CSVs pode ser consolidado de tempos em tempos.

## 7. Ordem sugerida

1. **Hoje:** 2.1 (aspas / XSS) e 2.2 (Chart.js servido localmente). São poucas linhas e fecham o risco mais sério.
2. **Esta semana:** 2.3 a 2.8 e os cabeçalhos do item 4.1. São pequenos e independentes entre si.
3. **Em seguida:** testes + GitHub Action, e a robustez do item 3 (erro 400, lote sem bloquear, log).
4. **Evolução:** medir o acerto da IA pelas confirmações (5.1), recalcular a prioridade (5.2), conversão por safra (5.3) e dono do lead (5.4).

## 8. Aprimoramentos de 02/10/2026

- **Contexto incremental implementado:** classificação anterior + seis mensagens recentes + mensagens novas,
  somente quando o prefixo analisado mantém o mesmo hash e o texto cai pelo menos 20%.
  Correções, mudanças de modelo/prompt e a quinta atualização usam o histórico completo.
  Chats curtos ficam com o histórico completo quando custa menos. O schema e as categorias foram preservados.
- **Medição determinística em base sintética:** 80 mensagens antigas + uma nova, 6.692 → 2.476 caracteres
  no envio (63% menos texto). Mantida a otimização. Prompt, schema, resposta e raciocínio ficam fora dessa
  medição; a economia na fatura depende das conversas reais e dos tokens reportados pela API.
- **Migração sem chamadas à API:** as 4.002 classificações válidas foram preservadas e receberam o marcador
  do histórico analisado. Zero pendentes. Backup em `dados/classificacao_ia.backup-antes-incremental.json`.
  O marcador só avança junto de respostas válidas; lotes guardam a fotografia do envio.
- **Aviso de CSV rejeitado resolvido:** a rejeição às 16h48 precedeu os envios corretos concluídos às 17h40
  e 17h50. O painel retinha o aviso por 24 horas mesmo após o sucesso. Agora uma importação posterior
  bem-sucedida encerra a notificação anterior; falhas e rejeições durante a rodada preservam o aviso.
  O CSV rejeitado já não estava disponível para distinguir arquivo vazio de cabeçalhos incorretos.
