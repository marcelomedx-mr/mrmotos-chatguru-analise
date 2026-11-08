# Relatório de impacto à proteção de dados (resumido)

**Avaliação do atendimento e jogo do atendimento · MR Motos · versão 1 · 08/11/2026**

> **Não é parecer jurídico.** Rascunho feito a partir da pesquisa de 08/11/2026 (relatório "Gamificação para aumentar
> vendas" e notas `riscos_lgpd_clt.md`). Confirmar com advogado de proteção de dados antes de 23/11/2026.
> Base: LGPD, arts. 6º, 7º, 10, 18, 20, 37 e 38.

## 1. Identificação

| Campo | Valor |
|---|---|
| Controlador | MR Motos `[ razão social e CNPJ ]` |
| Responsável pelo tratamento e canal do titular | `[ nome e contato ]` |
| Sistema | Painel de atendimento (`avaliacao.py`, `gamificacao.py`, `scripts/03_analisar_conversas.py`, `servidor.py`) |
| Revisão | 19/12/2026 (decisão do piloto) e a cada mudança de regra |

## 2. O tratamento

**Titulares:** os vendedores (empregados) e os clientes que conversam com a loja.

**Dados dos vendedores:** nome como aparece no painel; horário e tipo das mensagens que enviaram (com ou sem
conteúdo); quem era o responsável por cada conversa; passos do atendimento feitos (checklist); vendas e
assistências; folgas registradas pelo gerente; contestações (motivo e decisão, até 300 caracteres); notas de
cordialidade e clareza dadas pela IA (só para o gerente).

**Dados dos clientes:** o texto e o horário das conversas nos canais da loja são **lidos** para medir o atendimento.
O registro da avaliação **não guarda dado do cliente**: cada ponto tem um motivo gerado pelo sistema (por exemplo,
"respondeu o lead das 10:12 com foto em 6 min úteis") e o identificador interno da conversa. Um teste automático
confere que estado e eventos não levam nome, telefone nem texto da conversa.

**Caminho dos dados:**

1. Exportações do ChatGuru (WhatsApp) e leitura do SellFlux (Instagram) chegam ao computador da loja.
2. A IA (Gemini, Google) classifica cada conversa nova ou alterada. Antes do envio, CPF, telefone, e-mail e
   endereço são mascarados e o nome do contato é omitido.
3. O sistema calcula a avaliação com regras locais, sem IA: tempos, conteúdo, responsável, checklist por vendedor,
   vendas e assistências.
4. O resultado vai para `dados/avaliacao_estado.json` (12 semanas) e para o painel.
5. O servidor entrega a cada login só o que ele pode ver (seção 6).

**Onde fica:** no computador da loja, na pasta `dados/` (fora do controle de versão), e no backup semanal
criptografado (7-Zip, AES-256). Acesso remoto só pela rede privada (Tailscale) ou pelo login do Cloudflare Access,
sempre com usuário e senha. Nenhuma porta aberta na internet.

## 3. Finalidade

- Melhorar o atendimento: responder no prazo, com conteúdo, e retomar quem parou de responder.
- Calcular a meta e o prêmio do time.
- Treinar o time.
- Atribuir cada ponto à pessoa certa quando o atendimento troca de mãos.

**Não é finalidade:** punir, advertir, demitir ou mudar comissão. No piloto, nenhum número tem esse uso.

## 4. Base legal provável

- **Execução do contrato de trabalho** (art. 7º, V): gestão do atendimento, que é a tarefa do vendedor.
- **Legítimo interesse** (art. 7º, IX), com o teste de balanceamento da seção 5, para a avaliação e o jogo.
- **Não** se usa consentimento como base: na relação de emprego o trabalhador não tem como recusar de verdade
  (Guia de Legítimo Interesse da ANPD, pp. 24–25). O "aceite" do jogo mede adesão, não é base legal.
- **Clientes:** usar as conversas para medir o atendimento é finalidade compatível com o atendimento, mas deve
  aparecer no aviso de privacidade da loja `[ pendente ]`.

## 5. Teste de balanceamento

| Pergunta | Resposta |
|---|---|
| A finalidade é legítima? | Sim: qualidade do atendimento e prêmio coletivo |
| É necessário? Há meio menos invasivo? | Mede só os canais da loja e o que já está nas conversas. Sem câmera, teclado, localização, tela ou celular pessoal |
| O vendedor espera isso? | Aviso de transparência ([aviso_vendedores.md](aviso_vendedores.md)) e regulamento ([regulamento.md](regulamento.md)) antes de 16/11 |
| Quais salvaguardas? | Seção 6: sem ranking, números privados, contestação com revisão humana, 12 semanas de guarda |

## 6. Riscos e medidas

| Risco | Medida (como está no sistema) |
|---|---|
| **Exposição entre colegas** (assédio por ranking ou cores) | Sem ranking, sem posição, sem medalha. Gerente vê o time em ordem alfabética, com faixas fixas. Nada em vermelho para uma pessoa. O login de vendedor recebe só a própria entrada (`avaliacao_da_carteira` no `servidor.py`) |
| **Descobrir o número do colega por diferença** | O percentual do time some quando há menos de 3 pessoas. A barra do time não é dividida por pessoa |
| **Decisão automática errada** (art. 20) | Cada ponto mostra "por que contou". Contestação até 7 dias depois de a semana fechar, decidida por uma pessoa. Nenhuma decisão de pagamento ou punição sai só da máquina |
| **Ponto atribuído à pessoa errada** quando o atendimento troca de mãos | Regras "cada um pelos seus atos" (R1 a R7, [regulamento](regulamento.md), item 7). A regra de evidência do checklist foi conferida contra 150 conversas com troca: todos os passos ficaram com 85% de acerto ou mais; o que não tem evidência fica com o time |
| **Venda creditada errado** | Vale o vendedor do RevendaMais; divergência com o painel vira "conferir" para o gerente. Nome que casa com mais de uma pessoa fica com o time ("nome sem dono") |
| **Pressão e estresse** (NR-1) | Piloto sem punição. Avisos só no painel e no horário da loja. Tolerância e coringa nos dias limpos, sem aviso de "quebrou". Pulso semanal ([piloto.md](piloto.md)). Registro no inventário de riscos psicossociais |
| **Manipulação dos números** | Regra de conteúdo escrita e fixa no piloto ([conteudo.md](conteudo.md)). Mensagem colada igual em 5 ou mais conversas não conta. Registro sem mensagem limitado. Revisão sorteada pelo dono |
| **Guarda além do necessário** | 12 semanas no estado da avaliação. Contestações decididas saem depois de 13 semanas; o registro de auditoria guarda só o tamanho e um hash curto do motivo e da nota, nunca o texto. Exclusão a pedido do titular apaga a ligação com a conversa também na memória congelada (`esquecer_conversas`) |
| **Vazamento** | Dados fora do controle de versão, backup criptografado, login com escopo por pessoa, sem acesso público, registro de auditoria (`dados/registros_log.jsonl`) |
| **Envio para fora do Brasil** (Gemini) | Só texto mascarado. Conferir se o contrato com o Google tem as cláusulas-padrão da Resolução CD/ANPD 19/2024 `[ pendente ]` |
| **Tratamento "de alto risco"** (Resolução CD/ANPD 2/2022: tecnologia nova e perfil profissional) | O piloto não mexe em salário nem gera punição. Este relatório e o registro das operações (art. 37) ficam guardados |
| **Vendedor PJ** (prova de subordinação) | Fica fora do jogo `[ confirmar com o advogado ]` |

## 7. Direitos dos titulares

- **Vendedor:** vê os próprios dados no painel; contesta pela tela; pede acesso, correção ou informação ao
  responsável (seção 1).
- **Cliente:** pedido de exclusão segue o script do painel (`scripts/excluir_titular.py`, ainda desligado até o dono
  decidir o prazo de guarda); a conversa excluída sai também da memória da avaliação.

## 8. Pendências

- [ ] Advogado confirmar base legal, CLT e o tratamento do PJ.
- [ ] Aviso de privacidade dos clientes citar o uso das conversas para melhorar o atendimento.
- [ ] Contrato do Gemini com as cláusulas-padrão.
- [ ] Nome e contato do responsável (seção 1).
- [ ] Contador confirmar o enquadramento da loja na NR-1 e registrar o jogo na avaliação ergonômica preliminar.

Assinatura do responsável: `[ __________ ]` · Data: `[ ___/___/______ ]`
