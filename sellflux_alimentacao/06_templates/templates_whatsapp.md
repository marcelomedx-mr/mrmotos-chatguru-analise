# Rascunhos de templates oficiais do WhatsApp (Meta)

Estado: rascunho para o dono aprovar. Nada foi criado no SellFlux (a conta tem 0 templates, lido em 22/10/2026). Depois da aprovação do dono, criam-se com `officialTemplateCreate` e a Meta ainda precisa aprovar cada um.

## Quando um template é necessário
Só quando a janela de 24 horas da última mensagem do cliente está fechada. Dentro dela, a IA e a equipe escrevem texto livre, sem template.
- Resposta fora do horário da loja: NÃO precisa de template. O cliente acabou de escrever, então a janela está aberta e a IA responde normalmente e diz quando a equipe volta.
- Retomada fora do horário: vai às 8h do dia seguinte e, se ainda estiver dentro de 24 h, também é texto livre. Template só quando passou das 24 h.
- "Chegou a moto": sem template (decisão de 22/10). O vendedor recebe aviso e tarefa e chama o cliente por conta própria.

## Custo
Desde 01/10/2026 a Meta cobra cada mensagem de template enviada. Valores por categoria: [VALIDAR] na tabela vigente da Meta/SellFlux. Em geral a categoria Marketing custa mais que Utilidade. Por isso, só retomar quem vale a pena (prioridade alta, `ia_retomar`) e mandar no máximo uma ou duas vezes por contato.

## Regras gerais de texto
- Idioma pt_BR. Sem preço, sem condição de pagamento, sem disponibilidade de moto (a IA não cota). Sem urgência falsa.
- Variável nunca abre nem fecha o texto, e não há duas variáveis coladas.
- Todo template de Marketing leva o botão de saída "Não quero mais mensagens". Quem tocar recebe a tag de não contatar (automação do Flux) e sai das retomadas.
- A Meta pede um exemplo para cada variável; os exemplos abaixo são fictícios.
- A Meta pode reclassificar a categoria. Se reclassificar, o custo muda.

## 1. retomada_bom_dia
Categoria: MARKETING (reabre conversa sem ligação com uma transação).
Uso: cliente que parou de responder e passou das 24 h. Texto curto, como a loja já faz com boa resposta no histórico.
Corpo: `Bom dia, {{1}}! Tudo bem? Aqui é da MR Motos, de Goiânia. Posso continuar te ajudando com a sua moto?`
Variável: {{1}} primeiro nome do cliente (exemplo: Carlos).
Botões (resposta rápida): "Sim, pode continuar" · "Agora não" · "Não quero mais mensagens".

## 2. retomada_conversa_parada
Categoria: MARKETING (incentiva a retomar uma conversa de venda).
Uso: lead com `ia_retomar`, quando já se sabe o assunto.
Corpo: `Olá, {{1}}! Aqui é da MR Motos. A gente conversou sobre {{2}} e eu fiquei por aqui caso você ainda tenha interesse. Quer que um consultor continue o atendimento?`
Variáveis: {{1}} primeiro nome; {{2}} o assunto em poucas palavras, vindo de `ia_moto_interesse` ou do tipo de negócio (exemplo: "a Yamaha MT-07"; ou "a troca da sua moto"). Não inclui preço.
Botões: "Quero continuar" · "Agora não" · "Não quero mais mensagens".

## 3. retomada_apos_proposta
Categoria: MARKETING (follow-up de proposta comercial).
Uso: depois que o consultor mandou proposta e o cliente não respondeu (momentos D+1, D+3, D+7 do dossiê). Só enviar quando o consultor aprovar na tarefa.
Corpo: `Olá, {{1}}! Passando para saber se você conseguiu ver a proposta que o {{2}} te enviou. Se quiser ajustar entrada, forma de pagamento ou troca, é só responder esta mensagem.`
Variáveis: {{1}} primeiro nome; {{2}} primeiro nome do consultor que fez a proposta.
Botões: "Quero ajustar" · "Vou pensar" · "Não quero mais mensagens".

## 4. lembrete_visita
Categoria: UTILITY (lembrete de um compromisso já combinado com o cliente).
Uso: véspera ou manhã da visita agendada.
Corpo: `Olá, {{1}}! Passando para lembrar da sua visita à MR Motos {{2}}, às {{3}}. Estamos na Av. Pires Fernandes, 135, Setor Aeroporto, em Goiânia. Se não puder vir, responda aqui para remarcarmos.`
Variáveis: {{1}} primeiro nome; {{2}} dia (exemplo: amanhã, sexta-feira); {{3}} horário (exemplo: 10h).
Botões: "Confirmo" · "Preciso remarcar". Endereço sujeito à confirmação em [VALIDAR] (veja LEIA do conhecimento).

## 5. visita_remarcar
Categoria: UTILITY (continuação de um compromisso marcado).
Uso: cliente não apareceu na visita.
Corpo: `Olá, {{1}}! Sentimos sua falta na visita de {{2}} na MR Motos. Quer remarcar para outro dia ou horário? É só responder aqui.`
Variáveis: {{1}} primeiro nome; {{2}} dia da visita perdida (exemplo: ontem).
Botões: "Quero remarcar" · "Não tenho mais interesse".

## 6. pos_venda_satisfacao
Categoria: UTILITY (acompanhamento de uma compra feita). A Meta pode tratar como Marketing.
Uso: alguns dias depois da venda confirmada (quem decide o prazo é o dono: [VALIDAR], sugestão 7 dias).
Corpo: `Olá, {{1}}! Aqui é da MR Motos. Já faz alguns dias que você levou a sua {{2}}. Está tudo certo com a moto? Se precisar de algo, responda aqui que a gente te ajuda.`
Variáveis: {{1}} primeiro nome; {{2}} modelo da moto comprada (exemplo: Honda CB 500X).
Botões: "Tudo certo" · "Preciso de ajuda".
Se tocar "Preciso de ajuda": vai para o Administrativo. Só quem confirma que está tudo certo recebe o pedido de avaliação (modelo 7).

## 7. pos_venda_avaliacao_google
Categoria: MARKETING (pede avaliação pública).
Uso: logo depois de "Tudo certo" no modelo 6. Se o cliente responder dentro de 24 h, pode ir como texto livre e dispensa o template.
Corpo: `Que bom, {{1}}! Foi um prazer te atender na MR Motos. Se puder, conte como foi a sua experiência. Leva menos de um minuto e ajuda muito a nossa loja.`
Variável: {{1}} primeiro nome.
Botão de link: "Avaliar no Google" → [VALIDAR] link da avaliação do Google da loja (não inventar). Botão de saída: "Não quero mais mensagens".

## Não incluídos
- Aviso de chegada de moto (decisão de 22/10).
- Atualizações da moto para o dono de moto consignada: ideia futura; precisa de política de comunicação com o dono [VALIDAR].
- Instagram não tem template: depois de 24 h só a equipe responde, de forma manual.
