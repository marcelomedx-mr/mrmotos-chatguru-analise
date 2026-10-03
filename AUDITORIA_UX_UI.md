# Revisão de UX e UI — MR Motos

Data: 03/10/2026. Escopo: acesso, importação, atualização, atendimento, indicadores, estoque, funil, exploração de clientes, histórico da IA e administração.

O maior ganho está em tornar o sistema mais claro para agir: mostrar a próxima tarefa, explicar a qualidade dos dados e permitir recuperar problemas dentro do painel. A mudança visual deve apoiar esse objetivo.

A avaliação abaixo registra a situação encontrada antes das correções. As prioridades já aplicadas estão descritas a seguir. O vigia não foi interrompido e nenhuma chamada real ao Gemini foi feita para esta revisão ou para as alterações de interface.

## Correções aplicadas em 03/10/2026

- **Clareza dos dados:** vendas confirmadas são usadas no cabeçalho, indicadores, evolução semanal, safras, canais, vendedores, modelos e metas. Indicações da IA ficam separadas como tarefas de conferência. Os critérios operacionais da fila foram preservados.
- **Operação:** central “Atualizações e pendências” com resultado, arquivos, etapas e instruções para CSV rejeitado ou áudio vencido. O cabeçalho usa um aviso curto. Uma conclusão mais recente substitui avisos anteriores.
- **Conexão:** estado compartilhado, local, sem conexão e sessão encerrada; opções de reconectar ou entrar novamente. Falha da API por HTTP bloqueia gravações em vez de gravar silenciosamente apenas no navegador.
- **Celular:** navegação compacta, clientes antes dos indicadores completos, filtros avançados recolhidos, ficha em tela cheia e correções de largura nas sete abas.
- **Teclado e leitura:** setas/Home/End nas abas, foco contido nos diálogos e devolvido ao fechar, ordenação por botões, ficha por Enter, texto alternativo dos gráficos, contraste dos textos secundários nos dois temas e respeito à preferência de reduzir movimento.
- **Histórico:** dez registros por página no celular, escolha de tamanho e paginação também no topo. A tarja extensa de custos continua removida.
- **Acesso:** login e convite usam o mesmo tema, permitem mostrar/ocultar senha e explicam recuperação. O convite só oferece abrir o painel depois de criar a senha.
- **Cobertura de áudio:** a ficha avisa quando mensagens de áudio recebidas não têm transcrição, independentemente de a análise salva estar atual. Transcrições de mensagens não entregues não cobrem áudios recebidos.
- **Vigia:** `/api/status` passa a informar estado e última checagem do processo atual. O servidor já em execução incorpora esse metadado no próximo reinício normal; até lá o painel mostra explicitamente que não dispõe dessa informação. A tarefa do Windows foi conferida como `Running` e não foi reiniciada nesta alteração.

A suíte de testes usa dados fictícios, clientes de IA simulados e navegador com perfil separado. Inclui falha de conexão, sessão vencida, avisos substituídos, confirmação humana de venda, cobertura de áudio e sete abas em cinco larguras. As capturas novas ficam em `scratch/ux-prints/`.

Continuam como evoluções posteriores: grupos de navegação e índices de seções, reorganização completa da ficha, upload de CSV pela interface, gestão de usuários/configurações no painel, inventário de arquivos aguardando/rejeitados e medição de desempenho com volume real. Validação com vendedores, leitores de tela e zoom real de 200% ainda precisa ser realizada. Essas propostas não são funcionalidades entregues nesta rodada.

## Como a revisão foi feita

- Leitura dos componentes do painel, regras de filtros, sincronização, registros, histórico, login, convite e documentação operacional; inspeção dos pontos relevantes do servidor e do processamento.
- Chromium com perfil separado e uma cópia do projeto com 163 conversas inventadas, servidor somente local, `--sem-vigia` e `MRMOTOS_SEM_IA=1`.
- Passagem pelas sete abas e pelo login em 320, 390, 768, 1024 e 1440 pixels de largura: 40 combinações de tela e largura. Inspeção adicional da ficha, teclado e tema alternativo.
- Consulta às recomendações do W3C e Nielsen Norman Group.
- Evidências reproduzíveis em [achados.json](scratch/auditoria-ux/achados.json) e capturas em `scratch/auditoria-ux/`.

Não houve entrevista com vendedores, teste com leitor de tela ou medição de desempenho em celulares físicos. Isso é uma revisão técnica e heurística, não uma certificação de acessibilidade nem uma pesquisa de usabilidade com usuários. As telas usam dados fictícios; seus números não descrevem o resultado da loja.

## O que já funciona bem e deve ser preservado

- Modo de atendimento por cliente, busca com atalhos e mensagem sugerida para copiar.
- Fila organizada por pendência, retorno combinado e chegada de estoque.
- Correção humana separada do resultado pago da IA.
- Aviso de análise desatualizada e indicação da data dos dados.
- Paginação, filtros, abas desenhadas sob demanda e carregamento das mensagens por conversa no servidor.
- Tema claro/escuro; oportunidades e histórico adaptados para cartões em celular.
- Registros compartilhados com auditoria; vendas confirmadas preservadas.
- Deduplicação, reaproveitamento de análises, histórico de consumo e backup verificado.
- Nenhum erro de JavaScript foi observado no percurso automatizado desta revisão.

## Problemas confirmados com prioridade alta

### 1. Transformar avisos em orientação para resolver

**Hoje:** `acompanharAtualizacao()` informa problemas de áudios, processamento e CSVs no cabeçalho. Em falhas, manda abrir `dados/atualizacao.log` no computador do servidor. O usuário precisou perguntar o que fazer com links vencidos.

**Proposta:** criar uma central **Atualizações e pendências**, com estado, horário, etapa afetada, quantidade afetada, consequência e instrução de recuperação. Manter apenas um indicador compacto no cabeçalho; detalhes aparecem ao abrir a central. Isso respeita a preferência já expressa de retirar tarjas extensas.

Exemplo, usando o caso real investigado anteriormente:

> Atualização concluída com pendências · 28 áudios não recuperados. Os textos foram importados. Exporte novamente o mesmo período e salve os novos arquivos imediatamente na caixa de entrada. Reutilizar o CSV antigo não renova os links.

Disponibilizar “Ver arquivos afetados” e “Como recuperar”. Não oferecer “Tentar novamente” como solução para um link que já venceu. Mensagens devem explicar a recuperação, conforme as [orientações do NN/G sobre erros](https://www.nngroup.com/articles/error-message-guidelines/).

**Aceite:** uma pessoa consegue identificar o que faltou, o impacto e a próxima ação sem consultar o terminal.

### 2. Separar vendas confirmadas de indicações da IA

**Hoje:** `_venda` inclui venda confirmada e venda sugerida pela IA; os indicadores principais usam “Vendas”. Há explicação secundária, mas o número maior pode ser interpretado como resultado confirmado. Na base fictícia, o cartão mostrou 13 vendas, embora todas fossem apenas indicações.

**Proposta:** “Vendas confirmadas” como indicador oficial e “Vendas a conferir” como tarefa separada. Relatórios, conversão, ranking e metas devem explicitar quando usam inferência. Conferir todas as telas que dependem de `_venda`, para não corrigir somente o texto de um cartão.

**Aceite:** o gerente distingue imediatamente resultado confirmado, resultado sugerido e pendência de conferência.

### 3. Deixar o estado de conexão explícito

**Hoje:** em `sincronizar()`, falhas de API na inicialização podem deixar o painel funcionando em modo local. Existe uma nota sobre registros neste navegador, mas a transição não é apresentada como um problema de sincronização. Falhas de consulta do status retornam silenciosamente.

**Proposta:** distinguir “Compartilhado com o time”, “Somente neste navegador”, “Sem conexão” e “Sessão encerrada”. Uma falha na API de um painel servido por HTTP não deve trocar silenciosamente a origem de gravação. Apresentar opção de reconectar, manter os campos já preenchidos e pedir novo login quando necessário.

**Aceite:** nenhum registro parece compartilhado quando foi salvo apenas localmente; erros não apagam o formulário em andamento. Validar com falha de conexão, resposta 401 e restauração da conexão.

### 4. Colocar os clientes antes dos indicadores na fila

**Hoje:** em 390 × 900 pixels, os seis cartões de oportunidades ocupam quase toda a primeira tela. Os controles e clientes ficam abaixo. Os próprios cartões estreitos quebram os rótulos em muitas linhas.

**Proposta:** abrir a fila com título, resumo compacto de pendências, busca e ação “Atender fila”. Mostrar os clientes logo em seguida. Indicadores completos e gráficos ficam em “Resultados da fila”. Preservar o modo de atendimento existente.

**Aceite:** na tela de celular, o primeiro cliente aparece sem rolar uma tela inteira quando existem resultados. A ação de atendimento permanece fácil de encontrar.

### 5. Corrigir largura em celular

**Confirmado:** em 390 pixels, Oportunidades atingiu 399 pixels de largura. Em 320 pixels, Visão Geral, Oportunidades, Atendimento e Motos também ultrapassaram a largura disponível. Os elementos identificados incluem filtros da fila, conteúdo dos KPIs, cartões de atenção e controles de modelos.

**Proposta:** corrigir `min-width`, quebra de texto, colunas dos cartões e dimensionamento dos filtros. A rolagem horizontal de tabelas analíticas deve ficar dentro da tabela, com indicação visual; a página inteira deve caber na tela. Não mascarar o problema simplesmente escondendo o excesso.

**Aceite:** nenhuma rolagem horizontal da página em 320/390/768 pixels; campos, conteúdo e ações continuam disponíveis.

### 6. Corrigir navegação por teclado e foco

**Confirmado:** a seta direita não move o foco entre abas. As abas usam `role="tab"`, mas não associam os painéis com `aria-controls`; os cabeçalhos ordenáveis não oferecem foco nem `aria-sort`. Na ficha, Tab pode sair do modal; ao fechar, o foco não retorna ao elemento que abriu a ficha.

**Proposta:** implementar o padrão completo das [abas do W3C](https://www.w3.org/WAI/ARIA/apg/patterns/tabs/), manter foco dentro dos [modais](https://www.w3.org/WAI/ARIA/apg/patterns/dialog-modal/), devolver foco à origem e usar botões reais nos cabeçalhos de ordenação. Fornecer alternativa textual/tabela para os gráficos e nomes acessíveis aos canvas.

**Aceite:** é possível filtrar, ordenar, abrir ficha, registrar e fechar usando apenas teclado. Tab e Shift+Tab não escapam do modal; Escape fecha e restaura o foco.

## Melhorias de navegação e estrutura

### 7. Organizar as telas pela tarefa da pessoa

**Hoje:** sete abas horizontais misturam operação, análise comercial e manutenção. No celular, a faixa de abas mede aproximadamente 1153 pixels para uma tela de 390 pixels; boa parte do menu fica fora de vista.

**Proposta:** organizar em três grupos, preservando as funcionalidades:

| Grupo | Telas | Objetivo |
|---|---|---|
| Trabalho diário | Hoje / Minha fila; Clientes | Responder, retomar, agendar, confirmar |
| Gestão | Visão Geral; Equipe; Motos e estoque; Funil | Entender resultados e decidir |
| Operação do sistema | Importações e pendências; Histórico da IA; Configurações | Manter dados, acesso e custos |

O vendedor abre em Minha fila, como já ocorre para login vinculado. O gerente abre no resumo comercial com as tarefas críticas. Usar menu lateral no desktop e menu compacto visível no celular; evitar sete itens numa barra inferior. Validar os nomes com o time antes de alterar a navegação existente.

### 8. Explicar os filtros no lugar em que se aplicam

**Hoje:** a análise usa a data do primeiro contato; a fila ignora esse período; algumas tabelas consideram a base completa; o histórico da IA usa a data da operação. Os presets de 7/30/90 dias usam a referência dos dados exportados, não necessariamente o dia atual.

**Proposta:** mostrar “Período do primeiro contato”, “Pendências de hoje” ou “Data da chamada”, conforme a tela. Exibir o intervalo efetivo dos presets, chips dos filtros aplicados e uma limpeza contextual. Quando a base estiver atrasada, explicar que o intervalo termina nos dados disponíveis.

**Aceite:** o filtro visível afeta a seção esperada; exceções aparecem junto ao dado, e não apenas em texto distante.

### 9. Encurtar relatórios sem perder profundidade

**Hoje:** já existem painéis recolhíveis, o que é positivo. Ainda assim, na base fictícia, Motos chegou a cerca de 5173 pixels de altura no desktop e Atendimento a 7809 pixels no celular.

**Proposta:** usar os recolhíveis existentes com padrões por tarefa. Primeiro: diagnóstico, decisões e listas relevantes. Depois: detalhamento, metodologia e comparações. Criar índice de seções nas telas longas e preservar a escolha de expansão.

Essa direção segue o princípio de [divulgação progressiva do NN/G](https://www.nngroup.com/articles/progressive-disclosure/): recursos pouco frequentes ficam disponíveis quando a pessoa precisa deles.

### 10. Melhorar descoberta de busca e detalhes

**Proposta:** conservar Ctrl+K e “/”, apresentar a busca visível nas telas de clientes e mostrar alternativas quando não há resultado: conferir nome, telefone ou limpar filtros. Separar “Nenhum cliente na base” de “Nenhum cliente neste filtro”. Permitir abrir uma ficha e voltar mantendo página, seleção, filtros e posição de rolagem.

Salvar filtros na URL também facilita links e o botão Voltar. Não incluir telefone, nome ou texto sensível automaticamente em URLs compartilháveis; preferir identificadores internos e parâmetros de filtro.

## Direção visual recomendada

### 11. Consolidar identidade, tipografia e densidade

**Hoje:** o CSS já tem variáveis de cores e raios, mas também muitas cores fixas, gradientes, emojis, letras pequenas em caixa alta e estilos distintos entre login, convite e painel.

**Proposta:** manter a identificação MR Motos e consolidar uma paleta neutra com uma cor principal de ação. A escolha final da cor deve respeitar a identidade real da loja; não há manual de marca entre os arquivos revisados.

- Fundo discreto, superfícies simples e bordas leves; sombra principalmente para elementos sobrepostos.
- Texto principal entre 14 e 16 pixels; rótulos normalmente entre 12 e 14; evitar rótulos essenciais de aproximadamente 10 pixels, observados nos filtros e cabeçalho.
- Escala de espaçamento de 4, 8, 12, 16, 24 e 32 pixels; raios consistentes entre componentes.
- Ícones vetoriais consistentes; manter emojis apenas quando ajudarem a comunicação, sem depender deles como único nome de uma ação.
- Ação principal preenchida; secundárias discretas; ações destrutivas identificadas por texto e cor.
- Oferecer densidade confortável/compacta para tabelas se a necessidade do time justificar.

### 12. Melhorar contraste e áreas de toque

**Confirmado no CSS:** `--text-muted: #64748b` sobre o cartão escuro `#1a2236` tem contraste aproximado de 3,33:1; sobre `#0a0e17`, 4,06:1. São inferiores à referência de 4,5:1 para texto normal. No tema claro, essa mesma cor sobre branco atinge aproximadamente 4,76:1; não precisa receber a mesma correção.

**Proposta:** ajustar tokens por tema, verificar estados de hover/foco/seleção e não transmitir status só por cor. Adotar áreas confortáveis de toque de 44 × 44 pixels nas ações principais do celular. Foram observados botões de texto com altura de 15–19 pixels; a classificação de conformidade exige também verificar espaçamento e exceções, não apenas a altura isolada.

Referências: [contraste mínimo](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html), [alvos mínimos de 24 × 24 e exceções](https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum), [foco não encoberto](https://www.w3.org/WAI/WCAG22/Understanding/focus-not-obscured-minimum). Não confundir a meta prática de 44 pixels com o mínimo AA de 24 pixels.

### 13. Reorganizar a ficha do cliente

**Proposta:** no desktop, resumo e próximas ações ao lado da conversa; no celular, ficha em tela cheia, com cabeçalho compacto e seções “Resumo”, “Mensagens”, “Histórico” e “Conferência”. Mostrar perto da recomendação os estados “Análise atual”, “Desatualizada”, “Conferida pelo time” e “Conteúdo incompleto”.

Hoje a validade da análise informa se o histórico mudou; isso não garante que todos os áudios estavam disponíveis. Acrescentar cobertura de áudio por conversa, para distinguir uma análise atual de uma análise completa. A interface não deve inventar transcrição ou esconder a pendência.

Agrupar “Abrir no ChatGuru”, “Copiar mensagem” e “Registrar resultado” como sequência de trabalho. ID técnico, critérios extensos e notas metodológicas ficam em detalhes. Preservar os campos e a trilha de conferência humana.

## Operação e administração

### 14. Criar uma caixa de entrada de arquivos no painel

**Hoje:** importar depende de salvar CSVs em `raw/` no computador do servidor. Convites, usuários, escopo de carteira, alerta de tokens e várias configurações dependem de comandos ou arquivos.

**Proposta:** começar com uma tela somente de leitura mostrando arquivos aguardando processamento, rejeitados, últimos resultados e instruções. Em uma segunda etapa, permitir ao gerente enviar as exportações pelo painel, validando tipo, tamanho e cabeçalhos.

Como os links de áudio expiram rapidamente, o recebimento deve priorizar a captura dos áudios antes das etapas demoradas. Mostrar aceitação do arquivo, mensagens novas/reaproveitadas, áudios recuperados e pendências. A prévia de uso de IA deve ser identificada como estimativa; não gastar tokens apenas para estimar custo.

Preservar a importação automática pela pasta. Não acrescentar confirmações em toda atualização normal. Ações que iniciem uma reanálise extraordinária devem informar alcance e possibilidade de gasto antes de executar.

### 15. Mostrar se o vigia está ativo agora

**Hoje:** a tela apresenta estado/resultado da atualização. Isso não substitui uma indicação verificável de que a thread do vigia continua observando a pasta.

**Proposta:** estado explícito com última checagem recente: “Monitorando”, “Processando”, “Aguardando outra instância”, “Parado” ou “Sem informação”. A mensagem deve derivar do processo ativo/heartbeat, sem inferir saúde apenas porque o último processamento deu certo.

Mostrar também a data do último backup e se a restauração foi validada. Manter detalhes técnicos acessíveis ao gerente, recolhidos por padrão.

### 16. Dar feedback consistente aos registros

**Hoje:** a gravação no servidor ocorre antes da atualização visual, o que é correto. Ainda há misturas de `alert`, `confirm`, `prompt`, erros em formulário e avisos flutuantes. Copiar texto mostra somente um símbolo temporário, e o fallback de cópia não informa claramente uma falha.

**Proposta:** estados uniformes de “Salvando”, “Salvo e compartilhado” e “Não foi salvo”. Usar erros junto ao campo/ação e notificações breves com texto. Oferecer “Desfazer” para registros reversíveis, preservando auditoria e permissões. Confirmações ficam para consequências relevantes, como remoções, e não para cada atendimento.

### 17. Simplificar histórico e acompanhamento de custos

**Hoje:** o histórico distingue corretamente cache de últimas análises e diário de chamadas. No celular, uma página de 50 registros virou aproximadamente 29768 pixels de altura na base fictícia; a paginação fica no fim. A API já permite escolher o tamanho da página, mas o painel não oferece esse controle.

**Proposta:** 10–20 registros por página no celular; paginação também no topo; linhas compactas com detalhes expansíveis. Manter custo como estimativa, cobertura de medição e distinção entre lote e chamada direta. Oferecer resumo mensal e filtro para falhas/desatualizadas. Cotação e metodologia ficam em detalhes, sem recolocar a tarja que foi retirada.

O valor do cache antigo não representa todas as chamadas históricas. Evitar somar as duas visões como se fossem fontes independentes. “Sem medição” não deve aparecer como gasto zero.

### 18. Unificar acesso e configurações

**Proposta:** login e primeiro acesso com o mesmo sistema visual, opção de mostrar senha, feedback claro durante envio e instrução para convite vencido ou recuperação. O gerente pode ter uma área para usuários, carteira, parâmetros comerciais e alertas; continuar validando permissões no servidor.

Priorizar as configurações que hoje exigem editar arquivos: link ChatGuru, horário comercial, regras de exibição e alertas. Mostrar o efeito de cada mudança. Mudar prompt ou modelo de IA é uma operação distinta, pois pode provocar reclassificação e gasto.

## Desempenho e manutenção que afetam a experiência

### 19. Medir o carregamento com a base real antes de otimizar

O `data.js` atual tem aproximadamente 11 MB sem compressão. O servidor já comprime arquivos e carrega mensagens por conversa; isso deve ser preservado. Não foi medido tempo real de carregamento nem ganho de uma nova arquitetura nesta revisão.

Próximo passo: medir rede, parse de JavaScript e renderização com o volume da loja e um celular representativo. Se esses forem gargalos, mover resumo e listagem para consultas paginadas, evitando carregar todas as conversas antes da primeira ação. Isso é trabalho local de software e não exige refazer as análises pagas.

### 20. Proteger o redesign com verificações de UX

Criar verificações de foco dos modais, setas nas abas, ordenação por teclado, larguras móveis, estados vazios e falhas de sincronização. Testar formulários reais de retorno, venda e conferência em base fictícia. Respeitar redução de movimento e testar zoom de 200%.

Não reescrever o sistema inteiro para trocar o visual. Evoluir tokens visuais e componentes existentes em etapas, mantendo os dados e o comportamento comercial verificáveis. Revalidar quantitativos e filas após qualquer alteração de critério.

## Ordem sugerida de implementação

| Etapa | Entrega | Critério para avançar |
|---|---|---|
| 1 — Clareza e confiança | Avisos acionáveis, conexão/sessão, vendas separadas, saúde do vigia | Problemas podem ser compreendidos sem terminal; registros e números não induzem interpretação errada |
| 2 — Atendimento e celular | Fila antes dos KPIs, correções de largura, ficha móvel, teclado/foco | Atender e registrar uma tarefa em celular e teclado sem bloqueio |
| 3 — Sistema visual e navegação | Tipografia, contraste, ícones, grupos de navegação, filtros por contexto | Componentes consistentes, tarefas encontráveis e todos os filtros com escopo claro |
| 4 — Operação do gerente | Caixa de entrada, pendências de áudio, histórico compacto e configurações prioritárias | Importar, recuperar pendências e acompanhar custo sem editar arquivos na rotina |
| 5 — Validação com o time | Teste guiado com gerente e vendedores; medição no volume real | Comparar tempo, erros e conclusão das tarefas antes/depois |

As etapas 1–3 podem usar os dados já existentes. A cobertura de áudio e a central operacional podem precisar de novos metadados locais, não de IA. Não há motivo para reclassificar a base paga por uma troca de UI. Recuperar áudios, analisar conversas novas ou executar uma reanálise continua sujeito ao uso normal de tokens do Gemini.

## Tarefas para validar com pessoas da loja

1. Encontrar quem precisa de resposta hoje e registrar o próximo contato.
2. Encontrar uma moto recém-chegada e os clientes interessados.
3. Confirmar uma venda indicada pela IA sem confundi-la com venda já confirmada.
4. Entender e recuperar uma importação com áudio vencido.
5. Conferir se um registro foi compartilhado com o time.
6. Consultar o gasto estimado do mês e distinguir custo desconhecido de custo zero.

Medir tempo, conclusão, erros e dúvidas por tarefa. Ainda não há uma linha de base com usuários; a lista acima propõe como obtê-la. O sucesso do redesign deve ser medido pelo trabalho concluído com clareza, além da aparência.
