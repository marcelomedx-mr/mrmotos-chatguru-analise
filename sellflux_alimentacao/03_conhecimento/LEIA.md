# 03_conhecimento: textos para a base de conhecimento do SellFlux

Estado em 22/10/2026: rascunhos. Nada foi carregado na conta (0 skills). Cada arquivo vira um item de uma lista de conhecimento "Políticas MR Motos" (título = primeira linha `# ...`; texto = o restante). Antes de carregar, o dono resolve ou aceita cada [VALIDAR] abaixo. Item [VALIDAR] a IA trata como "não definido": diz que o consultor confirma.

## Arquivos
| Arquivo | Assunto |
|---|---|
| sobre_a_loja.md | quem somos, endereço, horário, visita, repasse |
| politicas_pagamento_financiamento.md | formas de pagamento, cartão 18x, consórcio, reprovação e parente |
| politicas_consignacao.md | 6% ou valor líquido + R$ 150, o que a IA diz e não diz |
| politicas_troca_avaliacao.md | coleta da moto do cliente, sem valor |
| politicas_entrega_outros_estados.md | frete (consultor calcula), confiança, videochamada |
| objecoes_e_respostas.md | PRECO, ENTRADA, PARCELA, CREDITO, TROCA, FRETE, CONFIANCA, PRAZO_DECISAO e "ainda tem?" |
| perguntas_frequentes.md | respostas curtas às dúvidas comuns |

## Fontes
Desenho do time de agentes v4 (28/09/2026, seções 4 a 10), dossiê consolidado (07/08/2026), análise da jornada v3 com o histórico (28/09/2026), pesquisa pública (endereço e telefone fixo), `docs/memoria/decisoes.md`, `docs/integracao_sellflux.md` (decisões de 22/10/2026) e o agente "Atendimentos" lido pelo MCP. Nenhum dado de cliente foi usado.

## Decisões do dono respeitadas
A IA não cita preço nem disponibilidade; sem mensagem automática de "chegou a moto"; consignação 6% ou valor líquido + R$ 150, pago à vista, segurada, sem multa nem tempo mínimo, sem boleto; cartão até 18x; parente só depois da reprovação e sem pegar dados no chat; repasse vai direto ao consultor.

## Mudanças em relação ao v4 (por causa das decisões de 22/10)
- Saíram: kit de apresentação com preço, "moto vendida + alternativas + aviso", cotação de frete pela IA, regra de anúncio diferente da base.
- "Chegou a moto" virou registro do interesse; quem avisa o cliente é o vendedor.
- CNPJ da conta de recebimento: o v4 traz dois números diferentes e pede confirmação; não foram copiados.

## [VALIDAR] (dono decide)
1. Endereço oficial: vem do v4 e da pesquisa pública; conferir no Google Maps.
2. Telefone fixo (62) 3212-3881: vem de diretório público; confirmar se é o oficial.
3. Link do Google Maps, WhatsApp oficial, link do Tour 360° do site.
4. Razão social e CNPJ da conta de recebimento (o histórico mostra dois CNPJs diferentes).
5. "Desde 1990" (o material da loja também diz "mais de 20 anos").
6. Visita com ou sem agendamento; test ride.
7. Prazos de retorno da equipe por prioridade (sugestão do v4: 10 min, 30 min, 2 h) e da avaliação de troca e consignação.
8. Garantia por tipo de moto; custo e prazo de transferência; quem paga IPVA e multas.
9. Reserva: valor, validade, cancelamento, estorno.
10. Financiamento para outro estado: quais bancos e a partir de que ano da moto.
11. Formulário seguro de crédito: existe? Link.
12. A IA pode enviar o link do simulador do site?
13. Consignação: critérios de aceite (ano, km, valor mínimo, documentos) e prazo exato do pagamento ao dono.
14. Troca: regras para moto financiada entrar na troca.
15. Entrega para outro estado: forma, seguro, responsável e como o frete é calculado.
