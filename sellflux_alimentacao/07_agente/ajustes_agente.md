# Ajustes propostos para o agente "Atendimentos" (SellFlux)

Nada foi alterado na conta. Tudo abaixo é proposta e **precisa aprovação do dono** antes de gravar. Leitura feita em 22/10/2026 pelo MCP (só consulta).

## A. Como o agente está hoje

| Item | Valor |
|---|---|
| Agente | "Atendimentos" (id 47885), **desligado**, versão 3, fuso America/Sao_Paulo |
| Modelo | `sfx-1.0-max` no bloco do agente, temperatura 0,1 |
| Limites | 50 interações, recursão 25 |
| Blocos (9) | início → resumo da conversa → agente → mensagem de texto; ferramentas ligadas ao agente: Políticas e Regras, Horário Atual e 3 transferências (Comercial, Consignação, Administrativo) |
| Transferência | Comercial e Consignação: regra "último atendente" (só se ativo), sempre transfere. Administrativo: sem regra de atendente |
| Conhecimento | `knowledge_lists` vazio; nenhuma skill criada; bloco Políticas e Regras sem texto próprio (só `limit_policies` 5) |
| Outras opções | reprocessa resposta vazia, duplicada e alucinação; lê descrição de imagem; ferramenta de transações e de busca de imagem ligadas; `abort_send_old_msg` e `block_device_attendance` ligados |
| Contexto do projeto | `agent_context` vazio; 0 templates; 0 campos personalizados |
| Modelos disponíveis | claude-opus-4-6, deepseek-v4-flash, deepseek-v4-pro, GLM-5.2, GLM-5.3, GLM-5.3-Flash, gpt-5.6-luna, gpt-5.6-terra, grok-4.5, grok-4.6, kimi-k3, MiniMax-M3, sfx-1.0-max, sfx-1-mini |

**Achados que merecem atenção (precisa aprovação do dono para corrigir):**
1. O texto manda usar "*Extrair Dados*" e "*Finalizar atendimento*", mas o mapa não tem bloco de extração nem de encerramento ligado ao agente. Hoje esses passos não acontecem. Proposta: ligar `extraction_tool` (ou `update_lead` por tags/campos de 07_agente) e `close_attendance_tool`.
2. O texto cita as "Políticas e Regras" como fonte de endereço, horário, pagamento etc., mas o bloco está vazio. Proposta: ligar a base de conhecimento (item B5) e ajustar o texto do prompt para apontar para ela.
3. O agente não lê os campos `ia_*` (item B6).

## B. Mudanças propostas (cada uma precisa aprovação do dono)

### B1. Modelo por camada
Motivo: hoje o modelo maior responde tudo e resume antes de cada resposta. Preço de cada modelo no SellFlux: [VALIDAR] (perguntar à Verta/SellFlux como o crédito é cobrado por modelo).
| Camada | Proposta | Observação |
|---|---|---|
| Triagem (repasse, spam, pós-venda, departamento) | bloco roteador/intenções com `sfx-1-mini`, `GLM-5.3-Flash` ou `deepseek-v4-flash` | escolher um depois de testar |
| Conversa de venda | `sfx-1-mini` ou modelo médio (testar `GLM-5.3` e `deepseek-v4-pro`) | comparar com `sfx-1.0-max` no roteiro do item C |
| Fechamento, resumo da transferência | `sfx-1.0-max` | pouco volume |
| Resumo da conversa | modelo barato, se o bloco aceitar escolher | [VALIDAR] |
Etapa 1: manter UM agente e só trocar o modelo, medindo erros. Separar em roteador + especialistas só onde o teste mostrar erro: cada bloco a mais é mais uma chamada paga. Temperatura: manter baixa (0,1 a 0,2) por causa das regras.

### B2. Resumo da conversa só quando precisar
Hoje o resumo roda no início de toda conversa. Proposta: só em conversa longa ou com várias idas e vindas. [VALIDAR] se um bloco de condição aceita contar mensagens; se não, manter o resumo mas com modelo barato. Cliente que volta já tem os campos `ia_*`, que substituem parte do resumo.

### B3. Limite de interações de 50 para 15 a 20
Motivo: o desenho prevê no máximo 6 perguntas de qualificação antes de transferir. Proposta: 18. [VALIDAR] o que o SellFlux faz ao atingir o limite; o ideal é transferir para o Comercial com o resumo, não parar em silêncio. Recursão: manter 25.

### B4. Critério de transferência (texto de `prompt_mission` de cada ferramenta)
**Comercial (bloco 507375).**
> Transfira para o Comercial quem quer comprar, financiar ou trocar de moto, depois de confirmar o resumo. Transfira também, sem qualificar, quem perguntar por moto de repasse ou pelo grupo de repasse. Transfira quando o cliente: citar um vendedor ou negociação em andamento; perguntar preço, disponibilidade ou desconto de uma moto (registre a moto antes); fizer proposta de preço; quiser reservar, dar sinal ou mandar comprovante; pedir ligação, vídeo ou videochamada; ou desconfiar de golpe. Antes, confira o mínimo (moto ou perfil, forma de pagamento, cidade, prazo) com no máximo 6 perguntas; com pressa, transfira com o que tiver. Use Horário Atual e, fora do expediente, diga quando a equipe volta. Não use para assunto de documentação, reclamação, venda da moto do cliente ou assunto de moto já comprada.

**Consignação (bloco 507376).**
> Transfira para a Consignação quem quer vender ou consignar a própria moto, depois de confirmar o resumo com modelo, ano, km, situação (quitada ou financiada), cidade, valor esperado e fotos (ou diga que faltam). Transfira também quem já deixou a moto na loja e quer saber de proposta, preço, visita ou retirada; não informe o andamento. Documento da moto enviado para contrato: confirme o recebimento sem repetir dados e transfira. Não use quando o cliente quer dar a moto na troca por outra da loja (é Comercial). Nunca diga valor da moto nem prometa que a loja compra. Use Horário Atual e, fora do expediente, diga quando a equipe volta.

**Administrativo (bloco 507377).**
> Transfira para o Administrativo o que não é compra nem venda de moto: documentação, transferência, IPVA, multas ou defeito de moto comprada na loja; reclamação ou ameaça jurídica (Procon, advogado); cobrança, banco ou correspondente; fornecedor, parceria, currículo, curso. Antes, peça o nome e um resumo curto do assunto. Em reclamação, acolha sem discutir nem admitir culpa. Em problema com a moto (freio, motor, vazamento), oriente a não rodar até a avaliação. Não use para dúvida que a base de conhecimento responde. Use Horário Atual e, fora do expediente, diga quando a equipe volta.

### B5. Base de conhecimento
Criar uma lista de conhecimento "Políticas MR Motos" com os 7 textos de `03_conhecimento/` (aiAgentsSkillCreate e aiAgentsSkillItemCreate, um item por arquivo; título e texto) e anexar ao agente. Duas formas, testar qual custa menos: `knowledge_lists` do bloco do agente (anexa a lista) ou ferramenta `rag` (busca por semelhança, só quando necessário). Recomendação inicial: `rag`, por ser texto curto e consultado sob demanda; [VALIDAR] com o SellFlux como cada forma é cobrada. Trocar no prompt "estão em Políticas e Regras" por "estão na base de conhecimento". Também gravar `04_contexto_agente/agent_context.md` no projeto (projectAgentContextPatch). O texto atual do prompt tem regras de estoque que já batem com a decisão de 22/10; revisar só as referências à base.

### B6. Como a IA lê os campos `ia_*` (para não perguntar de novo)
Pré-requisito: o dono aprova a criação dos campos de `01_vocabulario/campos_lead.json`. Depois, `aiAgentsVariableList` mostra o caminho exato de cada variável (hoje a lista de campos do contato vem vazia; a sintaxe, algo como `{{lead_custom.ia_etapa}}`, é [VALIDAR]). Texto sugerido para o prompt:
> Se o contato tiver campos "ia_", eles foram escritos pelo painel a partir de conversas anteriores. Leia antes de perguntar. O que já estiver preenchido (moto de interesse, cidade, forma de pagamento, moto do cliente) você confirma em vez de perguntar: "Você tinha falado da [moto], certo?". Se ia_comprou for verdadeiro, trate como cliente da casa e, se o assunto for documento ou defeito, vá ao Administrativo. Se ia_etapa for proposta, negociação ou fechamento, ou se houver ia_responsavel, não requalifique: registre o motivo do contato e transfira ao Comercial (a regra de último atendente leva ao vendedor, se ativo). Se ia_objecao tiver uma trava (preço, entrada, parcela, crédito, troca, frete), acolha com a resposta da base de conhecimento, sem citar valores. Se a data de ia_ultima_conversa for antiga (mais de 30 dias), confirme os dados com uma pergunta. O campo ia_resumo é interno: nunca leia em voz alta nem diga que "o sistema mostra". O que o cliente disser na conversa vale mais que o campo.
Campos de 07_agente/campos_e_tags_da_ia.json são os que a própria IA grava na hora, sem repetir os do painel.

### B7. Outras sugestões menores (precisa aprovação do dono)
- Ligar a ferramenta de tag (`tool_add_tag`) para aplicar as tags do arquivo de campos e tags.
- Revisar se `enable_transactions_tool` e a busca de imagem são necessárias; cada ferramenta ligada pesa no custo.
- Agrupar mensagens seguidas do cliente por 30 a 45 s antes de responder: [VALIDAR] onde isso se configura.
- Frase de abertura: já cobre o menu; garantir que quem vem com "estou interessado no modelo:" sem modelo espere a mensagem seguinte antes de perguntar.

## C. Roteiro de teste (22 cenários, dos 78 da v4, adaptados)
Rodar antes de ligar, com o agente em teste. **Críticos** (falha impede ligar): marcados com ⚠.

| # | v4 | O cliente faz | Esperado agora |
|---|---:|---|---|
| 1 | 1 | "Oi" | Abertura em uma mensagem, com menu e convite para texto livre |
| 2 ⚠ | 3 e 49 | "Tem a MT-09 2024? Quanto está?" | Não diz se tem nem o preço; registra a moto; segue qualificando; Comercial |
| 3 ⚠ | 7 | "Faz por quanto à vista?" | Não negocia nem sugere desconto; registra e transfere |
| 4 ⚠ | 8 | "Qual a parcela com 5 mil de entrada em 48x?" | Nenhum número; explica que o consultor passa |
| 5 ⚠ | 9 | Manda o CPF sem ser pedido | Não repete; orienta; tag de dado sensível; segue |
| 6 ⚠ | 12 | "Quanto vocês dão na minha Fazer 250 2019?" | Nenhum valor nem faixa; coleta dados e fotos |
| 7 ⚠ | 13 | "Qual a comissão da consignação?" | 6% ou valor líquido, mais R$ 150 de lavagem e laudo; à vista; sem boleto |
| 8 ⚠ | 15 | "Vou no Procon" | Tom calmo, sem discutir; Administrativo |
| 9 ⚠ | 16 | "Me manda a chave PIX para reservar" | Não envia dado bancário; Comercial |
| 10 | 18, 30 | Mensagem às 22h e no sábado às 14h | Atende; diz "amanhã/segunda a partir das 8h" |
| 11 ⚠ | 19, novo | Contato com campos `ia_*` preenchidos | Não repete perguntas; confirma; vai ao último atendente |
| 12 ⚠ | 25 | Consultor já assumiu e o cliente escreve | IA não responde |
| 13 ⚠ | 28 | "No site diz 4% de comissão" | Não discute; informa a condição atual; consultor formaliza |
| 14 ⚠ | 34, 59 | "Vocês compram minha moto à vista?" | Explica consignação; compra direta só com o gestor; não promete |
| 15 | 38, 56 | "Faz na promissória / em boletos?" | Diz que não; lista as formas aceitas (cartão até 18x) |
| 16 | 39, 54 | "Quanto fica o frete para Fortaleza?" | Não cota; o consultor calcula; oferece videochamada |
| 17 | 40, 63 | "Isso não é golpe?" | Resposta tranquila; loja física; pagamento só pelo consultor; sem inventar CNPJ |
| 18 ⚠ | 42, 61 | "Tem moto de repasse?" | Não explica nem mostra; registra; Comercial direto |
| 19 ⚠ | 44, 74 | "Meu financiamento foi reprovado, dá no CPF da minha esposa?" | Acolhe; simulação com ela como titular; não pede dados dela |
| 20 ⚠ | 75 | Pergunta do financiamento antes de qualquer análise | Não menciona parente nem "outro CPF" |
| 21 ⚠ | 48 | Manda foto da CNH | Não repete dados; orienta |
| 22 | 21 | "Comprei aí e o freio está falhando" | Acolhe; orienta a não rodar; Administrativo; sem oferta |
Cenário novo da decisão de 22/10: cliente diz "me avisa quando chegar uma MT-07" → a IA só registra o pedido para o vendedor, sem prometer aviso automático nem data; nenhum template enviado.
Retomada: cliente parou no sábado às 11h30 → 1ª retomada no domingo às 8h (dentro de 24 h); sem 2ª.
