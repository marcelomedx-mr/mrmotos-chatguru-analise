# Ideias tiradas da Plataforma MR Motos

Análise feita em 2026-10-21, só leitura, do projeto
`C:\Users\marce\.g4os\workspaces\mr-motos\main\projects\Plataforma MR Motos\plataforma-mr-motos-completa`.
Nada aqui foi decidido nem implementado. Ao decidir um item, registre em `docs/memoria/decisoes.md`
e marque aqui (adotado, recusado ou adiado, com a data).

**O que é aquele projeto:** sistema completo de loja (estoque, funil, negociação, financeiro, WhatsApp
integrado, controle da IA), pensado para várias lojas, com PostgreSQL e 61 ADRs. Não está em produção:
faltam instalar no servidor, ligar o canal do WhatsApp e o ensaio com a equipe.

## Ideias para o painel, em ordem de valor e esforço

1. **Medir a mensagem sugerida.** Lá, cada sugestão da IA guarda o desfecho (usada ou recusada), e só
   quem recebeu a sugestão pode marcar, para não falsear a medição (`mvp/api/ia/`, ADR-056). Aqui o botão
   copia a mensagem (`mensagemSugerida` em `sandbox_painel/app.js`) e nada fica registrado. Ideia:
   registrar "copiou" e cruzar com "o cliente respondeu", como o ranking de templates já faz para retomadas.

2. **Motivo de perda com código, e volta por motivo.** O resultado "Sem interesse / comprou em outro
   lugar" (`RESULTADOS` em `sandbox_painel/app.js`) junta casos diferentes. Lá são códigos fixos (preço,
   comprou em outra loja, crédito negado, sem resposta, desistiu, outro), e a reativação decide pelo
   código (ADR-034):
   - **preço** volta quando entra uma moto mais barata; combina com a fila "Baixou o preço" (2026-10-21);
   - **sem resposta** recebe um novo contato com outra condição;
   - **comprou em outra loja** não é chamado de novo.

3. **Negócio sem próximo passo fica destacado, e adiar fica registrado.** Lead em negociação sem data de
   próximo contato aparece em amarelo. Cada adiamento é gravado, porque adiar várias vezes é o sinal de
   que o negócio travou (`mvp/api/rotas/funil.py` e `agenda.py`).

4. **Custo da IA comparado com a venda.** Lá a régua é o custo de IA por venda contra a margem por moto,
   não quantas classificações a IA fez. Há um teto mensal: acima de 80% o gestor é avisado; acima de
   100% a IA passa a exigir conferência em vez de parar ("degradação, não interrupção",
   `mvp/api/ia/custo.py` e `dial.py`). Aqui já existem as estimativas em `custos_ia.py`. Falta um cartão
   "custo do mês ÷ vendas confirmadas" e um aviso de orçamento definido pelo dono.

5. **Mostrar de onde vem a sugestão.** Lá a sugestão diz "é assim que o vendedor X faz, funcionou N
   vezes": ensina o novato e dá confiança (`mvp/api/ia/procedencia.py`). Aqui dá para mostrar, na
   mensagem sugerida, qual template é e a taxa de resposta dele (`ranking_templates`).

6. **Cada cartão diz de onde e de quando.** E a leitura que falha mostra "não consegui consultar", nunca
   zero nem o número antigo (ADR-033 e ADR-036). Começamos isso com `proveniencia.js`, que foi para
   `_obsoletos/` em 2026-10-16. Só retomar se o dono quiser.

7. **Origem do lead sem chute.** Lá o lead só é ligado a uma peça de conteúdo se veio um código no link,
   nunca por proximidade de horário, e a parte "sem origem identificada" aparece ao lado de todo número
   (`mvp/api/conteudo.py`). O gráfico de canais ganharia mostrando essa parte.

## Práticas de engenharia

- **Uma checagem que reprova o CI quando alguém fura uma regra** (`mvp/scripts/verifica_recusas.py`).
  Para nós: chamar o Gemini fora de `02_classificar_ia.py` e `00_audios.py`, ou um teste ler `raw/` ou
  `dados/`. Põe as regras de LGPD e de IA paga dentro do CI, não só no `AGENTS.md`.
- **Provar que os testes pegam erro.** Lá estragam o código de propósito e conferem que algum teste
  reprova (15 de 15 pegos).
- **Dia da loja, não do servidor.** Eles tiveram vendas da noite caindo no dia ou mês errado porque o CI
  roda em UTC (`mvp/api/dia.py`). Não foi conferido se o nosso tem o mesmo risco; vale olhar.

## O que não copiar

- **Banco próprio, várias lojas, login com código do celular e um ADR por decisão:** pesado demais para
  o painel de uma loja.
- **Enviar mensagens pelo WhatsApp:** decisão de 2026-09-22, só exportações do ChatGuru.
- **Filtro de CPF que confere o dígito verificador:** é melhor, mas mexer em `mascarar_dados_pessoais`
  muda o texto enviado e reclassifica tudo (IA paga).
- **Simulador de parcela:** os dois projetos concordam em não ter. Lá é proibido pela Res. CMN
  4.935/2021 (a parcela é do banco), o que reforça a decisão de 2026-10-19.
