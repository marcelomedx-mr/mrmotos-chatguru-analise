**Análise de melhorias — dashboard ChatGuru / MR Motos**

Análise realizada em 23/09/2026. Foram examinados o código, os agregados locais e a interface em uma prévia local. A base contém 3.428 conversas, com última mensagem em 22/09/2026 às 17h22; todas possuem classificação de IA. Não houve alteração no código da aplicação, execução de serviços pagos nem contato com clientes. A autenticação e o processamento completo não foram testados em execução: os achados dessas partes vêm da leitura do código.

**Diagnóstico:** o projeto já oferece uma base útil para a operação comercial: fila de retomadas, próximo passo sugerido, transcrição de áudio, estoque relacionado ao interesse e acesso à conversa original. As maiores oportunidades estão em corrigir a seleção dos contatos, validar os resultados comerciais e registrar o efeito das ações dos vendedores.

**1. Prioridade imediata: impedir que contatos ativos desapareçam da fila.**

O filtro global usa a data do primeiro contato, inclusive na aba Oportunidades. Na interface, com a fila padrão de prioridade alta e última mensagem em até sete dias, selecionar o período global de sete dias reduziu a lista de 161 para 120 oportunidades. Dentre os excluídos, 15 eram classificados como prioridade alta aguardando resposta: o cartão passou de 61 para 46. São contatos antigos com atividade recente.

Recomendação: separar o período de aquisição, usado na análise gerencial, do período de atividade e vencimento, usado na operação. A fila do dia deve considerar responsável, pendência e prazo. Sua janela padrão de sete dias também merece revisão, pois esconde parte dos follow-ups previstos para D+14 e D+21. Oferecer filtros explícitos para aquisição e atividade quando necessários.

Evidência: [filtros globais](<D:/@MR Motos/AI ChatGuru Analise/dashboard/app.js:265>), [aplicação dos filtros às abas](<D:/@MR Motos/AI ChatGuru Analise/dashboard/app.js:398>) e [filtro da fila](<D:/@MR Motos/AI ChatGuru Analise/dashboard/app.js:973>).

**2. Prioridade imediata: uma tentativa de envio com erro não pode encerrar a espera do cliente.**

O cálculo do último autor inclui mensagens com status `Erro`. Na base, 18 conversas terminam em tentativa de envio com erro, enquanto a última mensagem sem erro é do cliente; 16 são de compra/troca. O dashboard recebe esses casos como se o vendedor tivesse falado por último. O horário do último envio usado na cadência também inclui erros.

Recomendação: distinguir tentativa, envio sem erro e entrega confirmada quando a origem fornecer esse status. Calcular quem aguarda resposta a partir da última interação válida e criar uma pendência específica de falha de envio. Usar uma mesma regra para fila, cadência e métricas de retorno.

Evidência: [último autor](<D:/@MR Motos/AI ChatGuru Analise/scripts/01_preprocessar.py:700>) e [sinais de follow-up](<D:/@MR Motos/AI ChatGuru Analise/scripts/03_analisar_conversas.py:931>).

**3. Alta prioridade: confirmar a venda antes de usar a conversão para decidir.**

O painel apresenta 37 vendas entre 2.756 conversas classificadas como compra/troca. Desses 37 fechamentos, 35 não têm a marca explícita `COMPROU` no pré-processamento e dependem da inferência da IA. Isso não demonstra que estejam errados; demonstra que o indicador não foi reconciliado com um registro comercial independente. A própria marca `COMPROU` também precisa de disciplina operacional.

Recomendação: separar “venda sugerida pela conversa” de “venda confirmada”, registrando origem da confirmação, data, valor, moto e responsável. Integrar ao controle de vendas existente ou permitir confirmação manual auditável. Medir separadamente vendas realizadas no período e conversão dos leads que entraram no período. Para comparar safras de leads, usar janelas iguais de maturação, como conversão em 7, 14 e 30 dias.

Evidência: [classificação de fechamento](<D:/@MR Motos/AI ChatGuru Analise/scripts/02_classificar_ia.py:58>), [aplicação da IA](<D:/@MR Motos/AI ChatGuru Analise/scripts/03_analisar_conversas.py:889>) e [indicador exibido](<D:/@MR Motos/AI ChatGuru Analise/dashboard/app.js:465>).

**4. Alta prioridade: transformar a retomada em tarefa com resultado.**

Hoje a ação é uma marcação “retomado”, associada à última mensagem conhecida. Ela ajuda a organizar o trabalho, mas não registra um histórico de tentativas, resultado do contato ou próximo compromisso. As marcações compartilhadas são carregadas na inicialização; a consulta periódica acompanha atualizações do processamento, sem atualizar a lista de retomados. Duas telas abertas podem continuar mostrando estados diferentes.

Recomendação: registrar responsável atual, vencimento, ação feita, resultado e próxima ação. Resultados úteis: respondeu, pediu retorno em uma data, proposta enviada, visita agendada, negociação retomada, venda confirmada e encerramento. Sincronizar a fila entre usuários e desfazer a atualização visual se o servidor rejeitar a gravação. Medir contatos feitos → respostas → avanço → vendas recuperadas, mantendo atribuição observacional distinta de prova de causalidade.

Evidência: [sincronização e gravação](<D:/@MR Motos/AI ChatGuru Analise/dashboard/app.js:796>) e [cadência](<D:/@MR Motos/AI ChatGuru Analise/dashboard/app.js:921>).

**5. Alta prioridade: exigir evidência e revisar a prioridade da IA.**

A validação atual verifica campos, tipos e opções permitidas; não exige uma mensagem de apoio para cada diagnóstico. Há 13 fechamentos, entre os 68 de todos os tipos de negócio, com prioridade diferente de “nenhuma”, contrariando a instrução do prompt. O frontend exclui fechamentos da fila, o que limita esse efeito específico. Já a prioridade de retomada “hoje” fica em cache quando a conversa não muda, sem considerar passagem do tempo ou estoque novo.

Recomendação: guardar evidência por mensagem para etapa, objeção e fechamento; permitir correção humana; avaliar uma amostra representativa revisada pela equipe, incluindo vendas, perdas, áudios e retomadas. Medir erros por categoria e versão do prompt. Manter a interpretação histórica em cache e recalcular a prioridade operacional com recência, prazo prometido, pendência, estoque e histórico de ações. Classificação completa não equivale a classificação correta.

Evidência: [regras de prioridade](<D:/@MR Motos/AI ChatGuru Analise/scripts/02_classificar_ia.py:94>), [cache](<D:/@MR Motos/AI ChatGuru Analise/scripts/02_classificar_ia.py:238>) e [validação](<D:/@MR Motos/AI ChatGuru Analise/scripts/02_classificar_ia.py:259>).

**6. Alta prioridade: alinhar as recomendações ao resultado medido.**

Na interface, uma Tiger 1200 com 18 leads, 72% de avanço até proposta e zero vendas aparece acompanhada da sugestão de manter estoque por ter “boa saída”. O cartão “Canal que mais converte” também compara chegada à proposta. Esses dados sustentam interesse e avanço comercial; não sustentam, sozinhos, giro de estoque ou retorno de investimento.

Além disso, 1.870 conversas (54,6%) estão em “Orgânico/Direto”, categoria usada como fallback quando não se identifica origem. Isso mistura origem desconhecida com tráfego orgânico comprovado.

Recomendação: ajustar os textos ao indicador; criar “Origem não identificada”; incorporar origem/campanha quando disponível. Para recomendar estoque, combinar procura qualificada, vendas confirmadas, margem, preço e tempo em estoque. Para anúncios, combinar vendas atribuídas, maturidade dos leads e investimento. Exibir tamanho da amostra e distinguir hipóteses de recomendações sustentadas por resultados.

Evidência: [recomendações de modelo e canal](<D:/@MR Motos/AI ChatGuru Analise/dashboard/app.js:645>) e [fallback da origem](<D:/@MR Motos/AI ChatGuru Analise/scripts/03_analisar_conversas.py:482>).

**7. Próxima evolução: ofertas compatíveis e responsabilidade comercial clara.**

O schema guarda modelo, ano e forma de pagamento, mas não campos próprios para orçamento, entrada disponível, parcela máxima, prazo de compra e condições da troca. O cruzamento de estoque usa principalmente o nome do modelo. Extrair essas restrições com evidência permitiria sugerir alternativas mais compatíveis; campo não informado deve permanecer desconhecido, sem virar zero.

Também há 1.512 conversas com mais de um vendedor. O responsável principal é definido pelo volume histórico de mensagens. Isso pode atribuir espera, qualidade ou venda à pessoa errada. Separar dono atual, autor da primeira resposta, executor da retomada e responsável pelo fechamento. Na avaliação do time, comparar tipos de negócio, origem e maturidade semelhantes.

Evidência: [schema comercial](<D:/@MR Motos/AI ChatGuru Analise/scripts/02_classificar_ia.py:124>), [cruzamento com estoque](<D:/@MR Motos/AI ChatGuru Analise/dashboard/app.js:176>) e [placar](<D:/@MR Motos/AI ChatGuru Analise/dashboard/app.js:1106>).

**8. Próxima evolução: funil por acontecimentos observados.**

O funil cumulativo considera que quem chegou à proposta passou por simulação. Na compra à vista, isso não é necessariamente verdade. A IA registra a etapa mais avançada; o gráfico transforma essa posição em passagem pelas etapas anteriores. Isso prejudica a interpretação das taxas de transição.

Recomendação: manter um percurso comercial comum — contato, qualificação, proposta, negociação, venda — e tratar financiamento, troca e visita como acontecimentos ou ramificações. Registrar datas e evidências de cada avanço. Separar negócio aberto, perdido confirmado e sem atividade: silêncio não prova perda definitiva. A métrica de resposta à retomada também precisa atribuir uma resposta ao episódio correto e desconsiderar envios com erro; hoje pode contar a mesma resposta em mais de uma retomada.

Evidência: [funil cumulativo](<D:/@MR Motos/AI ChatGuru Analise/dashboard/app.js:1427>) e [cálculo de reativações](<D:/@MR Motos/AI ChatGuru Analise/scripts/03_analisar_conversas.py:951>).

**9. Correções técnicas que protegem a operação.**

- A vigia espera o pipeline inteiro, incluindo a IA. Exportações recebidas durante esse processamento podem ter o download dos áudios atrasado. Separar captura imediata de arquivos/áudios da classificação e usar um conjunto explícito de arquivos por execução. [Vigia](<D:/@MR Motos/AI ChatGuru Analise/vigiar.py:90>).
- Um link de áudio expirado pode impedir o download dos demais, pois a etapa verifica a menor validade e retorna. Tratar validade por arquivo. A cobertura atual é boa: 2.734 de 2.745 mensagens de áudio têm transcrição útil, oito não têm fala e três estão sem transcrição. [Download](<D:/@MR Motos/AI ChatGuru Analise/scripts/00_audios.py:125>).
- Atualização pode aparecer como bem-sucedida mesmo com falhas toleradas em IA, áudio, estoque ou backup. Mostrar estado e última execução bem-sucedida de cada etapa, além da cobertura e idade dos dados. [Orquestração](<D:/@MR Motos/AI ChatGuru Analise/atualizar.py:50>).
- `data.js` e `mensagens.js` são escritos diretamente enquanto podem estar sendo servidos. Publicar arquivos validados de forma atômica, identificando sua geração, para evitar conteúdo parcial ou versões incompatíveis. [Publicação](<D:/@MR Motos/AI ChatGuru Analise/scripts/03_analisar_conversas.py:1280>).
- Remover usuário ou trocar senha não atualiza a lista já carregada pelo servidor. Recarregar credenciais e invalidar sessões imediatamente. O projeto já oferece autenticação e backup criptografado; padronizar o acesso criptografado previsto na documentação ao usar a rede. [Usuários](<D:/@MR Motos/AI ChatGuru Analise/servidor.py:85>) e [carregamento no início](<D:/@MR Motos/AI ChatGuru Analise/servidor.py:290>).
- A deduplicação de mensagens ocorre antes da atualização do nome/status do chat. Uma exportação só com alteração da marca `COMPROU`, sem mensagens novas, pode ser descartada. Atualizar metadados independentemente da deduplicação. Não foi constatado resultado final desatualizado por esse mecanismo nos CSVs atuais. [Deduplicação](<D:/@MR Motos/AI ChatGuru Analise/scripts/01_preprocessar.py:580>).

**Sequência sugerida de implementação:** corrigir seleção da fila e mensagens com erro; confirmar vendas e revisar os textos dos indicadores; registrar tarefas e resultados de retomada; validar a IA e recalcular prioridades; aprofundar ofertas, atribuição e análise econômica. Tratar a revogação de acesso e a integridade das atualizações em paralelo às primeiras correções.

Para o vendedor, a tela inicial proposta é “Minha fila de hoje”, com motivo da prioridade, prazo, resumo, próxima ação e registro do resultado. Para o gestor, destacar vendas confirmadas, conversão de leads com tempo suficiente de acompanhamento, clientes aguardando, follow-ups vencidos e vendas após retomada. A base atual já permite iniciar essa evolução sem reescrever toda a aplicação.
