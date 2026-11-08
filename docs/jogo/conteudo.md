# Resposta com conteúdo e kit de conteúdo por moto

## Em uma frase

**Resposta com conteúdo** responde ao que o cliente perguntou sobre a moto **e** traz pelo menos uma destas coisas:

1. **Preço ou condição** (à vista, entrada, parcelas, troca).
2. **Foto, vídeo ou áudio** da moto.
3. **Histórico** (revisões, laudo, km, documentação, IPVA, número de donos).
4. **Próximo passo** (simulação, visita, vídeo-chamada, reserva).

Por quê: o cliente quer preço, histórico e descrição. Rapidez sem informação não vende, e "oi, já te respondo" só
para o relógio.

## Exemplos (inventados)

| Conta | Não conta |
|---|---|
| "A CB 300 2022 está R$ 21.900 à vista, com 18 mil km. Quer que eu simule com entrada?" | "Oi, tudo bem? Já te respondo" |
| Foto da moto + "Essa é a que você perguntou, revisada na concessionária" | "Bom dia! Um momento" |
| "Ela tem laudo cautelar aprovado e manual. Consegue vir amanhã às 10h ver?" | "Vou verificar e te falo" |
| Áudio explicando a moto e as condições | Mensagem automática (modelo) |
| Ficha da moto colada **com preço (R$)** ou com foto | O mesmo texto colado para 5 ou mais clientes na semana, sem preço nem foto |

A regra não muda durante o piloto.

## Como o painel reconhece hoje

O painel não lê o sentido da frase: usa uma regra automática, igual para todos (`texto_com_conteudo` e
`resposta_com_conteudo` em `gamificacao.py`). A mensagem conta quando é de uma pessoa do time (não é modelo nem deu
erro) e traz:

- mídia (foto, vídeo, áudio ou documento); **ou**
- um dado: valor com R$, número de 3 ou mais algarismos (21.900, 2022), ou número com mil, km, x, vezes, parcelas ou
  cc; **ou**
- texto com 20 letras ou mais depois de tirar saudações e frases de espera ("oi", "bom dia", "um momento", "já te
  respondo", "fico no aguardo"…); pergunta com 10 letras já basta ("vai financiar?").

Não conta: texto colado igual em 5 ou mais conversas na mesma semana (mensagem pronta), a não ser que traga R$ ou
mídia. O primeiro nome do cliente é ignorado na comparação: trocar só o nome não muda nada.

A regra automática é mais larga que a definição escrita. Quem decide de verdade, na revisão sorteada e na
contestação, é uma pessoa, com a definição do topo desta página.

## Revisão sorteada do dono (nota de 0 a 4)

Em particular, com tom de treino. Um ponto para cada "sim":

1. Respondeu ao que o cliente perguntou?
2. Trouxe preço ou condição?
3. Trouxe histórico ou fotos?
4. Propôs um próximo passo?

O sorteio inclui conversas que ganharam estrela. Bom exemplo só é mostrado ao time com a permissão do vendedor e sem
dados do cliente.

## Retomada com conteúdo

- No máximo **1 contato por cliente por dia**.
- Cada contato traz **algo novo**: outra moto parecida, um vídeo, uma simulação, uma baixa de preço.
- Fora da janela de 24 horas do WhatsApp, só modelo aprovado; quando o cliente responder, mande o conteúdo.
- Hoje o painel ainda conta o modelo e o "e aí, tudo bem?" como retomada (`retomada_com_conteudo` desligado em
  `gamificacao.py`). O dono decide se liga (veja `COMO_USAR.md`).

## Kit de conteúdo por moto

O kit deixa fácil fazer o certo: tudo o que o cliente costuma pedir, pronto para mandar. O painel já tem o
**dossiê aprovado** de cada moto (botões **Abrir dossiê** e **Copiar mensagem** no card, na ficha e no Atender). O kit
completa o dossiê com o que falta. Uma ficha por moto, com o código MR (por exemplo, MR21001).

### Modelo de ficha

```
FICHA DA MOTO · código MR: ________

Moto: __________________  Ano/modelo: _____/_____  Cor: ________  Km: ________

1. PREÇO E CONDIÇÃO
   À vista: R$ ________
   Aceita troca: ( ) sim ( ) não
   Financiamento: entrada a partir de R$ ________ (simulação pelo banco; não prometer taxa)
   Link no site: ______________________________

2. FOTOS E VÍDEO (nomes dos arquivos ou link da pasta)
   ( ) frente   ( ) lateral direita   ( ) lateral esquerda   ( ) traseira
   ( ) painel ligado com o km   ( ) pneus   ( ) detalhes e marcas de uso
   ( ) vídeo com o motor ligado   ( ) vídeo de uma volta

3. HISTÓRICO
   Revisões: ______________________   Laudo cautelar: ( ) aprovado ( ) pendente
   Donos: ____   Manual: ( ) sim ( ) não   Chave reserva: ( ) sim ( ) não
   Documentação/IPVA: ______________________   Garantia: ______________________

4. PRÓXIMO PASSO (escolha um e complete)
   - "Quer vir ver? Tenho horário ______ ou ______."
   - "Posso fazer uma simulação. Quanto você pensa em dar de entrada?"
   - "Faço uma vídeo-chamada agora e te mostro a moto ligada."
   - "Com um sinal de R$ ______ eu seguro a moto para você até ______."
```

### Como usar

- Cole a ficha **e escreva uma linha para o cliente**, sobre o que ele perguntou. Ficha com preço (R$) ou com foto
  já conta como conteúdo; sem isso, a linha pessoal evita que vire mensagem pronta.
- Nunca invente preço, condição ou taxa: use só o que está na ficha ou no site. Moto sem ficha: pergunte na loja antes.
- Quem monta e atualiza as fichas: `[ responsável ]`. Ficha da moto que saiu do estoque sai junto.
