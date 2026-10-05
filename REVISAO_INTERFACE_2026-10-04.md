# Revisão da interface — experiência, hierarquia e visibilidade

> **Diretriz revisada em 05/10/2026:** o usuário quer aprimorar o painel atual, preservando a familiaridade da equipe. As sugestões abaixo de nova navegação lateral, agrupamento em Trabalho diário/Gestão/Sistema e reorganização ampla das telas foram descartadas. A direção vigente está em [Aprimoramentos do painel atual](APRIMORAMENTOS_PAINEL_ATUAL.md). Os achados de comportamento continuam como evidências da revisão, sujeitos à conferência do código antes de cada correção.

Revisão de 04/10/2026, sobre a versão posterior às correções de 03/10. Este documento descreve achados atuais e uma proposta de evolução; não representa alterações já aplicadas ao painel.

## Diagnóstico principal

O sistema reúne recursos úteis, mas ainda dá destaque semelhante a tarefas, resultados, filtros e explicações. A pessoa precisa procurar o que fazer dentro de telas de relatório. A próxima rodada deve organizar cada tela pela decisão que ela permite tomar: **contexto → próxima ação → informação necessária → aprofundamento**.

Também há inconsistências de interação que precisam vir antes do refinamento visual: rascunhos perdidos, envios repetidos, filtros incompatíveis e diferenças entre o número clicado e a lista aberta.

## Evidências desta revisão

- Código do painel, seus registros e filtros, documentação anterior e pontos pertinentes do servidor.
- Chrome com perfil separado, código atual e 163 conversas fictícias. Servidor somente local, sem vigia e com chamadas de IA bloqueadas.
- Sete abas em cinco larguras: 320, 390, 768, 1024 e 1440 px; altura de 900 px. Mais cenários de fila preenchida, ficha, digitação, atalhos e navegação entre números e listas.
- Não apareceram erros de JavaScript nem alargamento horizontal da página nessas 35 combinações. Isso preserva os ganhos anteriores, mas não comprova toda a acessibilidade.
- As medidas abaixo dependem dos dados fictícios, dos filtros e de seções inicialmente abertas. Não são números comerciais da loja nem medições de uso por vendedores.
- A cópia de teste foi criada antes de alterações concorrentes em estoque/giro observadas ao encerrar a revisão. Essas alterações não afetam os problemas reproduzidos de atendimento e filtros; as medidas da aba Motos representam a cópia inspecionada, anterior à nova coluna de motivo da saída.
- Evidências: [medidas e cenários](scratch/revisao-hierarquia-20261004/achados.json), [navegação e filtros](scratch/revisao-hierarquia-20261004/navegacao.json). Capturas na mesma pasta; scripts de reprodução em `scratch/auditar_hierarquia_20261004.js` e `scratch/verificar_drill_20261004.js`.

| Observação medida | Resultado | Implicação |
|---|---:|---|
| Início do conteúdo em desktop, 1440 px | 375 px abaixo do topo | Cerca de 42% da primeira tela é ocupado antes da área de trabalho |
| Primeiro cliente da fila preenchida, desktop | 920 px abaixo do topo | Os indicadores ainda empurram a tarefa para fora da primeira tela |
| Primeiro cliente da fila preenchida, celular de 390 px | 798 px abaixo do topo | Cabe apenas o começo do primeiro cartão na tela de 900 px |
| Barra fixa em largura de 768 px | 263 px de altura | Consome quase 30% da altura durante a rolagem |
| Primeiro registro do histórico, celular de 390 px | 2.141 px abaixo do topo | Filtros, indicadores e atividade diária adiam o detalhamento |
| Conversa na ficha móvel inspecionada | Começa a 1.764 px do topo da ficha | A recomendação aparece bem antes das mensagens que permitem conferi-la |
| Tela Motos, celular de 390 px | Aproximadamente 7.985 px de comprimento | Falta uma entrada por tarefa e um índice de seções |

## Prioridade 1 — corrigir confiança e continuidade

### 1. Preservar o que a pessoa está escrevendo

**Reproduzido:** digitar uma observação no modo Atender, pular o cliente e voltar deixa o campo vazio. O corpo da tela é recriado por `renderAtender()`; não há rascunho por conversa. A sincronização também pode retirar uma conversa da fila durante uma edição.

**Melhoria:** manter um rascunho por conversa durante a sessão, mostrar “Observação ainda não registrada” e preservar texto/data ao navegar ou após erro. Se o time atualizar o mesmo cliente, informar a mudança e deixar a pessoa decidir quando avançar. Persistência entre sessões deve ser uma decisão explícita, considerando dados pessoais e equipamentos compartilhados.

**Aceite:** escrever → pular → voltar mantém o conteúdo; atualização de outro vendedor não apaga uma edição. Evidência: `dashboard/app.js:3713`, `:3720`, `:3778`.

### 2. Tornar o salvamento previsível

**Reproduzido:** com a resposta do servidor artificialmente atrasada, pressionar o atalho `1` duas vezes produz dois POSTs. Desabilitar os botões não bloqueia o caminho pelo teclado. O servidor acrescenta cada registro recebido ao histórico, sem identificação de operação repetida.

**Melhoria:** uma operação por conversa por vez; estado textual “Salvando…”; teclas e botões respeitando a mesma trava; proteção no servidor contra repetição da mesma operação. “Pular” e “Próximo” precisam tratar uma gravação em andamento de forma explícita.

**Aceite:** clique duplo, tecla mantida e repetição após demora não duplicam o mesmo registro. Evidência: `dashboard/app.js:3802`, `:3816`, `:3836`; `servidor.py:775`.

### 3. Distinguir falha de confirmação de falha de gravação

**Confirmado no código:** uma falha de rede pode terminar com “Nada foi registrado”. Se o servidor salvou antes de a resposta se perder, a interface não tem evidência para afirmar isso. No modo local, erros de armazenamento também são ignorados por `salvarLocal()`.

**Melhoria:** usar “Não foi possível confirmar o salvamento” quando o resultado é desconhecido; consultar o estado antes de repetir; manter os campos preenchidos. Só anunciar “Salvo e compartilhado” após confirmação, ou “Salvo neste navegador” após persistência local bem-sucedida.

**Aceite:** perda da resposta e armazenamento bloqueado não mostram um sucesso ou uma negativa falsa. Evidência: `dashboard/app.js:1206`, `:1405`, `:1428`, `:1591`, `:3842`. O cenário de resposta perdida foi identificado por leitura, não injetado no servidor real.

### 4. Fazer cada número abrir os clientes que ele conta

**Reproduzido:** a etapa Proposta do funil mostrou **137**, mas o clique abriu **75** conversas. O número é cumulativo; a ação mostra apenas quem está parado naquela etapa. Há uma explicação, mas a associação entre número e lista continua inconsistente.

**Melhoria:** a ação principal abre exatamente a população contada. Se for útil ver quem parou, oferecer “75 parados nesta etapa” como ação diferente. Identificar o funil como etapas da conversa; “Fechamento identificado” não deve voltar a ser apresentado como venda confirmada pelo time.

**Aceite:** total da lista aberta coincide com o total clicado, para o mesmo recorte. Evidência: `dashboard/app.js:2878`, `:2899`; `dashboard/index.html:441`.

### 5. Evitar filtros incompatíveis ao explorar o ranking

**Reproduzido:** manter o filtro da vendedora fictícia Bruna e clicar na linha do vendedor fictício Rafael abre zero resultados. O ranking mostra o time inteiro, mas a lista resultante conserva o filtro anterior.

**Melhoria:** ao explorar outro vendedor, substituir explicitamente esse filtro e mostrar o novo contexto. Oferecer retorno ao ranking anterior com período, posição e seleção preservados.

**Aceite:** clicar no vendedor B com A selecionado mostra a carteira esperada de B, sem exigir que a pessoa descubra um filtro conflitante. Evidência: `dashboard/app.js:763`, `:2072`, `:2122`, `:3144`.

### 6. Não confundir recorte vazio com trabalho concluído

**Confirmado:** “O que fazer hoje” começa limitado à prioridade alta e até sete dias; a interface celebra quando não encontra resultados nesse recorte. Listas especiais ignoram parte dos controles que permanecem visíveis. Datas invertidas dentro do período disponível também geraram zero resultados, sem rejeição do intervalo.

**Melhoria:** mostrar “Nenhum cliente neste filtro” e uma ação “Ver todas as pendências”; indicar quantos ficaram fora. Reservar “Fila concluída” para conclusão efetiva da tarefa. Ocultar ou desabilitar controles que não atuam no grupo escolhido. Validar início ≤ fim, com mensagem junto aos campos.

**Aceite:** ausência de dados, ausência de resultados e erro de filtro têm estados diferentes. Evidência: `dashboard/index.html:193`, `:204`; `dashboard/app.js:532`, `:1866`, `:1957`, `:3733`.

## Prioridade 2 — reorganizar a hierarquia

### 7. Encurtar a estrutura acima do conteúdo

Reduzir o cabeçalho a identificação, navegação, busca e estado compacto dos dados. Retirar dele a repetição dos indicadores da Visão Geral. Conexão saudável deve ter presença discreta; erros e ações necessárias ganham destaque proporcional à consequência.

A barra fixa precisa ser curta, sobretudo entre 768 e 1024 px. Preservar busca, contexto e filtros ativos; abrir controles extensos sob demanda. Um alerta extenso não deve competir com o título e a ação principal. Isso respeita a preferência já expressa de não recolocar tarjas de informação.

**Aceite proposto:** o primeiro cliente e a ação principal ficam visíveis sem rolar, em notebook e celular; a barra fixa não encobre a área em foco. Testar também telas de menor altura, não apenas menor largura.

### 8. Organizar navegação por tarefa e responsabilidade

Proposta de agrupamento, preservando as funcionalidades existentes:

| Grupo | Destinos | Pergunta respondida |
|---|---|---|
| Trabalho diário | Minha fila, buscar conversas, estoque disponível | Quem atender e o que oferecer? |
| Gestão | Resultados, equipe, funil e motivos de parada | Onde melhorar o resultado da loja? |
| Sistema | Importações e pendências, consumo da IA, análises salvas, configurações | Os dados estão confiáveis e qual foi o consumo? |

O vínculo existente entre login e vendedor deve continuar orientando a carteira. Para o gerente, propor uma entrada com resultado e pendências do time. No computador, navegação lateral compacta é uma opção; no celular, poucos destinos principais visíveis e os demais em um menu rotulado. Validar o agrupamento com quem usa o sistema antes de fixar todos os nomes.

### 9. Separar resultado de período de tarefa atual

A Visão Geral ainda combina indicadores filtrados pelo primeiro contato com pendências que consideram a carteira atual. Um único texto de contexto não explica a base de todos os números.

**Proposta:** bloco **Resultados do período**, com período e filtros ao lado do título; bloco **Precisa de ação**, identificado como “Toda a carteira” ou “Minha carteira”. Evitar misturar números de bases diferentes numa mesma linha de cartões. Cada indicador deve explicitar a unidade: conversa, pessoa, tentativa, venda ou chamada.

Destacar no máximo três ações principais, com volume, motivo e destino. As demais observações ficam agrupadas por assunto. A métrica de acerto da IA pertence à qualidade dos dados, sem competir com clientes esperando atendimento. Evidência: `dashboard/app.js:805`, `:915`, `:1025`; `dashboard/interface.js:94`.

### 10. Colocar a fila antes dos indicadores também no computador

A ordem já foi melhorada no celular. No desktop, seis cartões e os filtros aparecem antes da primeira conversa.

**Ordem proposta:** título “Minha fila” → busca e filtros essenciais → resumo curto de pendências → clientes → resultados e gráficos recolhidos. Cada linha/cartão deve priorizar **nome, moto de interesse, motivo da prioridade, última interação e próxima ação**. Telefone, canal e detalhes secundários podem ficar em expansão.

As primeiras ações devem ter nome explícito: “Abrir conversa” e “Registrar resultado”. O símbolo de marcação sozinho não explica o que será registrado. A exportação fica como ação secundária.

### 11. Reorganizar a ficha para conferir antes de agir

Hoje a ficha começa com ações externas, diagnóstico e mensagem sugerida. A conversa e partes do estado da análise aparecem mais abaixo. O identificador técnico do chat também ocupa espaço importante no cabeçalho móvel.

**Ordem proposta:** identificação e situação → última mensagem e próxima ação → validade/limitação da recomendação → ação principal → detalhes. Colocar Chat ID e metadados em “Detalhes”. Mostrar estados compactos “Há mensagens novas” ou “Áudios sem transcrição” junto à sugestão que eles afetam.

No desktop, manter conversa e resumo lado a lado quando houver espaço. No celular, oferecer seções identificáveis **Resumo, Mensagens, Registros e Conferência**, preservando a posição ao alternar. Evitar rolagem dentro de rolagem sem uma indicação clara. O histórico humano e a origem da informação precisam continuar distinguíveis da análise da IA.

**Aceite:** a pessoa encontra a última mensagem, a próxima ação e a limitação da análise antes de copiar uma sugestão. Evidência: `dashboard/index.html:707`, `:729`, `:739`, `:765` e captura `390-ficha.png`.

### 12. Reordenar Atendimento e Motos pela decisão

- **Atendimento:** primeiro pendências, retornos vencidos e evolução do time; depois comparação e ranking. A nota atual descreve conversas e pode incluir vários participantes, portanto o título não deve sugerir uma avaliação individual incontestável. Metodologia e tamanho da amostra ficam acessíveis junto ao resultado.
- **Motos:** primeiro “Disponível agora” e “Clientes para avisar”; depois demanda, estoque faltante e giro. Gráficos gerais e diagnósticos avançados podem iniciar recolhidos.
- **Telas extensas:** incluir índice de seções com títulos claros e preservar a escolha de expansão. “Recolher todos” ajuda usuários experientes, mas não estabelece a hierarquia inicial.

Evidência: `dashboard/index.html:268`, `:288`, `:342`, `:392`; `dashboard/app.js:616`.

### 13. Simplificar a exploração de conversas e seus filtros

A lista combina filtros globais, oito controles locais e onze colunas. O botão “Limpar filtros” apaga apenas uma parte do recorte.

**Proposta:** busca, situação e responsável à vista; filtros avançados recolhidos; resumo dos filtros efetivos com remoção individual. Diferenciar “Limpar filtros desta lista” de “Limpar todos”. Na tabela inicial, priorizar conversa/cliente, interesse, situação, última interação e próxima ação. Demais colunas podem ser opcionais.

Revisar termos como “Score”, “Lead”, “Retomada” e “Prioridade (IA)”. A prioridade de atendimento hoje também considera regras locais e ajustes humanos; o rótulo precisa refletir isso. Só trocar a unidade “conversas” por “clientes” onde houver garantia de contagem de pessoas únicas. Evidência: `dashboard/index.html:485`, `:528`, `:554`, `:564`; `dashboard/app.js:285`, `:3561`.

### 14. Dar ao histórico duas entradas com significados claros

Propor **Consumo registrado** e **Análises por conversa**. No primeiro, mostrar custo das chamadas no período, tokens medidos e falhas. No segundo, validade, cobertura e custo das últimas análises disponíveis. Hoje o mesmo título “Custo estimado em reais” pode fazer o usuário confundir essas bases.

Deixar período e tipo de visão à vista; busca, modelo, resultado e cotação em filtros organizados. Exibir uma linha compacta de resumo antes da lista. Atividade diária e metodologia ficam em detalhes. Manter “sem medição” diferente de zero e custo em reais identificado como estimativa, sem devolver a tarja extensa retirada.

Ao filtrar ou paginar, conservar a última leitura com “Atualizando…”; se falhar, mostrar “Tentar novamente” junto aos resultados anteriores. Hoje todo o conteúdo é ocultado no carregamento. Evidência: `dashboard/historico.js:52`, `:67`, `:79`, `:82`; `dashboard/index.html:590`.

## Prioridade 3 — consistência e acabamento funcional

### 15. Consolidar a linguagem visual

- Manter a identidade existente até haver uma orientação real da marca. Uma cor principal para ações e seleção; cores de estado reservadas para significados consistentes.
- Diminuir a disputa entre bordas coloridas, ícones grandes e cartões de mesmo tamanho. Usar espaço e tipografia para agrupar, evitando tratar toda informação como indicador principal.
- Substituir gradualmente emojis operacionais por uma família coerente de ícones, sempre acompanhada por texto quando a ação não for óbvia.
- Estabelecer tamanhos estáveis para título de tela, seção, valor, texto e metadado. Usar números alinhados nas comparações, unidades explícitas e formatação uniforme de datas, moedas e percentuais.
- Oferecer densidade confortável e compacta se a comparação com o time comprovar necessidade; não reduzir fontes para fazer mais conteúdo caber.

### 16. Completar teclado, foco e nomes acessíveis

As abas, os diálogos e a ordenação já receberam melhorias. Ainda faltam:

- Ações por teclado nas células do mapa motivo × vendedor e equivalentes acionáveis na alternativa textual dos gráficos.
- Nome persistente e associação da opção ativa na busca, incluindo anúncio da quantidade de resultados.
- Foco previsível depois de salvar e avançar cliente, ou de substituir os botões de paginação; página atual identificada programaticamente.
- Rótulo visível para a observação no modo Atender, sem depender só de placeholder.
- Validação com leitor de tela, zoom real de 200%, foco sob barras fixas e alvos de toque em todos os fluxos.

Evidência: `dashboard/app.js:744`, `:3003`, `:3430`, `:3658`, `:3728`, `:3778`; `dashboard/index.html:655`. Não afirmar conformidade completa de acessibilidade a partir desta inspeção.

### 17. Tornar espera, ausência e recuperação visíveis

Padronizar “Carregando”, “Atualizando”, “Sem resultados neste filtro”, “Sem dados importados” e “Não foi possível carregar”. No modo Atender, uma falha ao buscar mensagens atualmente limpa a área sem explicar o problema (`dashboard/app.js:3788`).

Cada erro deve preservar o contexto e oferecer uma recuperação específica. Avisos gerais ficam na central; falhas de uma ação aparecem junto a ela. O retorno visual de uma cópia ou gravação deve dizer o que aconteceu e, quando aplicável, onde foi salvo.

### 18. Facilitar a operação sem exigir conhecimento das pastas

Evoluir a central para uma caixa de entrada de leitura: aguardando processamento, rejeitados, última atualização, cobertura de áudio e saúde do vigia. Mostrar horário da consulta e distinguir estado conhecido de informação antiga.

Upload de CSV e administração de usuários podem vir depois, com permissões e validação. Não usar um botão genérico “Reprocessar tudo” como recuperação: algumas operações podem consumir IA. Distinguir consultar dados, importar, recuperar áudio e reanalisar nas ações e em seus efeitos.

## Ordem recomendada de execução

| Rodada | Entrega | Como verificar |
|---|---|---|
| Confiança | Rascunhos, envio único, confirmação de salvamento, funil/listas e conflito de vendedor | Cenários reproduzidos acima deixam de falhar, inclusive com rede lenta |
| Hierarquia principal | Estrutura superior compacta, fila primeiro em todas as larguras, resumo de gestão e estados vazios | Próxima ação e primeiro cliente visíveis; filtros e bases de contagem compreensíveis |
| Profundidade | Ficha, histórico e reorganização de Atendimento/Motos | Menos busca e rolagem para chegar à mensagem, registro ou cliente interessado |
| Consistência | Linguagem, componentes, teclado, foco, estados de carregamento e erro | Mesma ação tem mesmo nome/comportamento; fluxos completos por teclado |
| Validação | Tarefas com gerente e vendedores, zoom/leitor de tela, volume real | Comparar tempo, erros, necessidade de ajuda e conclusão de tarefa |

As quatro primeiras rodadas podem ser desenvolvidas com a base já salva e testes fictícios. Não exigem reclassificar conversas nem chamar o Gemini. A recuperação de áudio ou uma reanálise acionada depois continua sujeita ao consumo normal do sistema.

## Critérios para uma nova interface

1. Em cada tela, o usuário identifica o contexto, o estado dos dados e a ação principal sem procurar em vários blocos.
2. Um número clicável abre a mesma população que ele conta; exceções são ações separadas.
3. Filtros visíveis afetam o bloco correspondente; filtros ocultos permanecem identificados.
4. Mudança de cliente, erro ou atualização do time não perde uma edição silenciosamente.
5. Rede lenta e atalhos repetidos não criam registros duplicados.
6. Estados vazios nunca sugerem conclusão quando há pendências fora do recorte.
7. Informações essenciais não dependem de cor, hover, gráfico ou rolagem horizontal da página.
8. Acesso a detalhe preserva o caminho de volta, filtros, página e posição de leitura.

## Proposta visual conferida

Foram preparados dois exemplos interativos com nomes e números fictícios: **Trabalho diário** e **Gestão da loja**. A busca, os filtros, a expansão das fichas, a simulação reversível de contato e os links para detalhes foram verificados no navegador.

As duas telas foram conferidas em 320, 390 e 1024 px, nos temas claro e escuro, sem erros de JavaScript nem alargamento horizontal. Isso valida a proposta demonstrativa; não substitui os testes necessários quando o desenho for integrado ao produto. Evidência: `scratch/revisao-hierarquia-20261004/proposta-validacao.json`.

## Fundamentação e limites

A ordem e o peso visual devem indicar importância e agrupamento, conforme a orientação de [hierarquia visual do Nielsen Norman Group](https://www.nngroup.com/articles/visual-hierarchy-ux-definition/). O aprofundamento sob demanda segue a [divulgação progressiva](https://www.nngroup.com/articles/progressive-disclosure/): tarefas frequentes continuam diretamente acessíveis, enquanto especializações ficam em detalhes identificáveis.

Responsividade deve preservar informação e funcionalidade ao reorganizar o conteúdo, conforme a referência de [reflow do W3C](https://www.w3.org/WAI/WCAG22/Understanding/reflow.html). Barras fixas também precisam respeitar a [visibilidade do foco](https://www.w3.org/WAI/WCAG22/Understanding/focus-not-obscured-minimum.html).

As prioridades combinam inspeção visual, cenários reproduzidos e julgamento de design. Não houve entrevista com vendedores, inspeção por leitor de tela nem medição de desempenho com dados reais nesta rodada. A proposta visual usa exemplos fictícios; não é uma captura do sistema modificado. Esta revisão produziu documentação e a proposta visual, sem modificar o código do produto, o vigia ou as análises pagas.
