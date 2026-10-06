# Aprimoramentos do painel atual

Diretriz de 05/10/2026, após o retorno do usuário: melhorar o **MR Motos — Análise de Atendimento** sem transformar sua estrutura ou exigir que a equipe reaprenda a operação.

**Aplicado ao painel em 06/10/2026.** O refino usa as telas e componentes existentes. A implementação e a validação abaixo substituem o estado anterior de proposta.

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

Correções implementadas e verificadas com dados fictícios:

1. A observação permanece ao pular, voltar ou fechar e reabrir o modo Atender na mesma aba do navegador. Atualizações de registros do time respeitam o cliente que está sendo editado. O rascunho é temporário; recarregar ou fechar a página o descarta.
2. Atalhos repetidos, navegação e novo envio ficam bloqueados durante o salvamento. A janela completa protege salvar, apagar, editar e fechar enquanto aguarda a resposta.
3. Uma falha de rede ou resposta inválida informa que a confirmação é desconhecida, mantém os campos e orienta conferir o histórico. Cada inclusão de retomada conserva um `operacao_id` até ser confirmada; o servidor reconhece o reenvio por usuário e cliente sem duplicar registro ou auditoria. A proteção vale enquanto esse registro permanece no histórico (até 100 registros por cliente). Após consultar o histórico, repetir os mesmos campos confirma a inclusão já salva; editar os campos representa um novo contato. Apagar registros segue o fluxo existente, com bloqueio de envios simultâneos.
4. Os números cumulativos do funil abrem exatamente os clientes que chegaram à etapa ou avançaram além dela.
5. Clicar em outro vendedor no ranking atualiza o filtro Vendedor e conserva os demais filtros.
6. Datas invertidas mantêm o último intervalo válido e explicam o erro. Uma fila vazia por filtro mostra como ampliar a busca, e a conclusão informa os contatos registrados nesta sessão.
7. Confirmar uma compra na janela completa limpa o rascunho daquele cliente e avança o modo Atender. Escritas locais de retomadas, vendas, metas, vendedores e conferências só alteram a memória depois de verificar a gravação no navegador.

Essas correções mantêm a organização das telas. O aviso de dados antigos ficou mais curto, com a mesma orientação para exportar mensagens e contatos. Os gráficos permanecem dentro dos cartões durante o redimensionamento, e os botões de registro da fila e summaries receberam alvos de toque maiores.

## Verificação da implementação

Os testes reproduziram as falhas antes das correções. Depois, foram verificados:

- **46 testes de servidor e retomadas**, incluindo reenvio, conteúdo conflitante, chave inválida e quatro inclusões concorrentes da mesma operação.
- **13 cenários de interface** no Chrome isolado: rascunho, teclado, resposta perdida após gravação real no servidor fictício, reconciliação pelo histórico, compra, trava da janela, sessão vencida após gravação parcial, armazenamento local, conferência, funil, vendedor, datas e fila vazia. Integrados ao pytest em `tests/test_refino_interface.py`.
- **8 testes do painel**: sintaxe, prioridade, login, correções e fluxos de navegador. As oito abas passaram em 320, 390, 768, 1024 e 1440 px, incluindo foco, teclado, paginação e perda de conexão.
- **179 casos Python exercitados em execuções complementares**. Cinco testes de clientes de IA falsos foram executados com a trava `MRMOTOS_SEM_IA` retirada somente no processo de teste para permitir a simulação; os clientes reais foram substituídos pelos testes. Nenhuma chamada real ao Gemini foi realizada.
- Capturas comparativas da Visão Geral e Oportunidades em 320, 390 e 1440 px, nos dois temas. Evidências em `scratch/refino-aplicado-20261005/validacao-css.json` e nos PNGs da mesma pasta.

Use `python -m pytest tests` para a suíte oficial. Os scripts de inspeção antigos de `scratch/` não são testes pytest; alguns substituem stdout durante a importação. As verificações de navegador precisam do Playwright e do executável Chrome configurados no ambiente de testes.

## Carregamento das melhorias

O navegador recebe os arquivos atualizados ao recarregar o painel; finalize o contato em andamento antes de atualizar a página. A proteção adicional de reenvio no servidor depende de iniciar `servidor.py` com o código atual. Esta rodada não reiniciou o servidor em uso nem o vigia. Preserve os parâmetros habituais de acesso e monitoramento na próxima inicialização.

Os testes usaram cópias do código e uma base sintética, sem ler ou reprocessar conversas reais. Nenhuma nova análise ou transcrição foi solicitada.

## Referência demonstrativa anterior

A comparação visual desta rodada usa um recorte da Visão Geral com dados fictícios, conservando a composição do painel. É uma proposta para orientar pequenos ajustes, não uma substituição do sistema em operação.

As duas representações foram conferidas em Chrome isolado, nas larguras 320, 390, 768 e 1024 px e nos temas claro/escuro. Não houve erros de JavaScript nem alargamento horizontal; as expansões de avisos, filtros e critério do indicador funcionaram. Evidências em `scratch/refino-pontual-20261005/validacao.json`. As demais abas e ações aparecem como referência visual, sem simular a aplicação completa.
