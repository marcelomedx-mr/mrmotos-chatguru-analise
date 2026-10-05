# Aprimoramentos do painel atual

Diretriz de 05/10/2026, após o retorno do usuário: melhorar o **MR Motos — Análise de Atendimento** sem transformar sua estrutura ou exigir que a equipe reaprenda a operação.

## Base que deve ser preservada

- Identidade MR, título, cores existentes e temas claro/escuro.
- Abas e ordem atuais: **Visão Geral, Oportunidades, Estoque, Atendimento, Motos, Funil & Gargalos, Explorar Leads e Histórico da IA**.
- Posição e nomes de Buscar, Atender, filtros e ações já conhecidas.
- Estrutura de cartões, tabelas, gráficos e ficha da conversa.
- Menu compacto do celular, filtros recolhíveis, central de pendências e melhorias de teclado já existentes.

A proposta anterior com navegação lateral e grupos Trabalho diário/Gestão/Sistema não é a direção aprovada. Não implementar uma troca geral de arquitetura com base no relatório de 04/10.

## Ajustes visuais pontuais

| Área existente | Aprimoramento | O que a equipe percebe |
|---|---|---|
| Cabeçalho e abas | Reduzir discretamente espaços excedentes; alinhar marca, ações e contagens | O mesmo painel, com mais conteúdo útil à vista |
| Filtros | Uniformizar alturas, alinhamentos e espaços; manter rótulos e posições | Controles mais fáceis de localizar e ler |
| Indicadores | Números alinhados, leitura consistente e destaque proporcional | Comparação mais rápida, sem trocar a ordem dos cartões |
| Títulos de gráficos | Usar capitalização normal e espaçamento entre letras consistente | Títulos mais legíveis, mantendo as mesmas seções |
| Tabelas e fila | Dar peso ao nome e ao próximo passo; manter telefone e metadados secundários | Encontrar mais rápido a informação importante na mesma linha |
| Ações | Preservar Atender como principal e exportações como secundárias | Maior clareza do próximo clique, sem mover os comandos |
| Avisos | Melhorar contraste e alinhamento no local existente; indicar pendências com texto | Entender o estado do sistema sem novas tarjas |

Os ajustes precisam respeitar os temas e os alvos de toque. Compactar espaços não significa reduzir texto, truncar conteúdo importante ou retirar indicadores.

## Correções de comportamento com o mesmo fluxo

Conferir novamente e corrigir, na versão de implementação, os problemas reproduzidos na revisão anterior:

1. Preservar a observação ao trocar de cliente e voltar.
2. Evitar repetir um registro ao pressionar atalhos durante um salvamento.
3. Confirmar a gravação antes de anunciar sucesso e preservar os campos quando houver dúvida ou erro.
4. Fazer o número clicado corresponder à lista aberta.
5. Evitar conflito entre o vendedor escolhido e o vendedor acessado pelo ranking.
6. Validar datas invertidas e distinguir filtro sem resultados de fila realmente concluída.

Essas correções melhoram a operação conhecida e não precisam de uma nova organização de telas. Não representam correções já realizadas neste documento.

## Execução gradual

Primeiro, corrigir os comportamentos com cenários de teste específicos. Depois, aplicar um pequeno conjunto de ajustes visuais no estilo existente e comparar antes/depois com os mesmos dados. Repetir nas demais telas somente quando o ajuste for coerente com o componente já utilizado.

Verificar que abas, nomes, destinos e ordem dos blocos continuam reconhecíveis; que teclado e celular mantêm as melhorias existentes; e que a quantidade de conteúdo visível não é obtida à custa da legibilidade.

O trabalho pode usar dados já salvos e exemplos fictícios. Esses ajustes não exigem chamadas ao Gemini, reanálise de conversas ou alteração do vigia.

## Proposta demonstrativa

A comparação visual desta rodada usa um recorte da Visão Geral com dados fictícios, conservando a composição do painel. É uma proposta para orientar pequenos ajustes, não uma substituição do sistema em operação.

As duas representações foram conferidas em Chrome isolado, nas larguras 320, 390, 768 e 1024 px e nos temas claro/escuro. Não houve erros de JavaScript nem alargamento horizontal; as expansões de avisos, filtros e critério do indicador funcionaram. Evidências em `scratch/refino-pontual-20261005/validacao.json`. As demais abas e ações aparecem como referência visual, sem simular a aplicação completa.
