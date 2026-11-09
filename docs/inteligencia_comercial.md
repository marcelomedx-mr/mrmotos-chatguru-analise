# Inteligência comercial (spec 019, frente G)

Cartões do gerente calculados no `03_analisar_conversas.py`, **sem IA paga**, pelo módulo `inteligencia.py` (funções
puras, testes em `tests/test_inteligencia.py` e `tests/test_inteligencia_pipeline.py`). Sem dado de cliente: só ids de
conversa, nomes de vendedor (chave das listas por vendedor), modelos de moto, bancos e números agregados.

Cada número sai com a amostra e o "como calculamos" (`como`). Taxa com poucos casos sai mesmo assim, marcada
`pouca_amostra: true`, com a faixa provável de 95% (`faixa_provavel: [mínimo, máximo]`, intervalo de Wilson; `null` sem
casos). Amostras mínimas (`AMOSTRA_MINIMA`): 50 leads para taxa de venda, 10 créditos decididos para aprovação, 20
mensagens copiadas medidas, 20 leads para um recorte de objeção aparecer.

## Bloco `inteligencia` no data.js (versão 1)

```
inteligencia: {
  versao: 1, gerado_em: "AAAA-MM-DDTHH:MM",
  primeira_resposta: {
    como, amostra_minima, janela: {de, ate}, total: {leads, vendas}, taxa_geral,
    faixas: [{faixa, rotulo, leads, vendas, taxa, faixa_provavel, pouca_amostra}],
        // faixa, nesta ordem: ate5, ate15, ate60, ate240, mais240, sem (minutos com a loja aberta)
    por_chegada: [{faixa, rotulo, leads, vendas, taxa, faixa_provavel, pouca_amostra, t1_mediana_min}],
        // faixa: 08-10, 10-12, 12-14, 14-16, 16-18 (loja aberta), fechada
    comparacao: {de: "ate5", para: "mais240", vezes, confiavel}
  },
  objecoes: {
    como, amostra_minima, minimo_recorte, janela: {de, ate}, total: {leads, vendas},
    itens: [{objecao, rotulo, leads, contornadas, vendas, vendas_contornadas, vendas_sem_contornar,
             taxa, faixa_provavel, pouca_amostra, taxa_contornadas}],          // objecao: PRECO, CREDITO, ...
    por_modelo: [{modelo, objecao, rotulo, leads, vendas, taxa, faixa_provavel, pouca_amostra}],        // até 12
    por_faixa_preco: [{faixa, rotulo_faixa, objecao, rotulo, leads, vendas, taxa, faixa_provavel, pouca_amostra}],
        // faixa: ate15, 15-25, 25-40, 40-60, mais60 (R$ mil); até 12
    sem_preco
  },
  financeiras: {
    como, amostra_minima, total: {decididos, aprovados, pendentes},
    itens: [{financeira, decididos, aprovados, pendentes, taxa, faixa_provavel, pouca_amostra}],
        // até 8 bancos + "Banco não citado", "Mais de um banco", "Outros bancos"
    por_entrada: [{faixa, rotulo, decididos, aprovados, pendentes, taxa, faixa_provavel, pouca_amostra}],
        // faixa: ate3, 3-6, 6-10, mais10 (R$ mil), sem_info
    cruzado: [{financeira, faixa, rotulo, decididos, aprovados, pendentes, taxa, faixa_provavel, pouca_amostra}]
  },
  perdas: {
    como, total, voltaram_sozinhos, esperando_moto, sem_referencia,
    codigos: [{codigo, rotulo, acao, volta, de?, ate?}],
    contagem: [{codigo, rotulo, registro, ia}],
    voltas: [{id, motivo, fonte: "registro"|"ia", acao, perdido_em, dias, vendedor,
              moto?: {nome, preco, slug?, codigo?, url?}, por?: "mais_barata"|"orcamento"}]
  },
  mensagem_sugerida: {
    como, amostra_minima, copias, medidas, aguardando, enviadas, responderam, taxa, faixa_provavel, pouca_amostra,
    por_origem: [{origem, rotulo, medidas, responderam, aguardando, taxa, faixa_provavel, pouca_amostra}],
    referencia: {taxa, rotulo} | null          // resposta de todos os follow-ups (dados/cadencia_retomada.json)
  },
  custo_ia: {
    como, mes: "AAAA-MM", brl_min, brl_max, registros, sem_custo, vendas, vendas_loja, por_venda_min, por_venda_max,
    orcamento_brl | null, gasto_pct | null, projecao_brl, aviso: null | "vai_passar" | "passou",
    meses: [{mes, brl_min, brl_max, registros, sem_custo, vendas, vendas_loja, por_venda_min, por_venda_max}]   // até 3
  },
  resumo_8h: {
    como, dia: "AAAA-MM-DD", em: "AAAA-MM-DDTHH:MM" | null (antes das 8h), total | null,
    loja: [{id, grupo: "quentes"|"followups"|"plantao"|"match", motivo, prioridade: "alta"|"media"|null}],   // até 10
    vendedores: {"nome do vendedor": [mesmo item]},          // até 10 por vendedor, pelo responsável do lead
    total_por_vendedor: {"nome do vendedor": n}
  }
}
```

Venda confirmada (uma regra só, `venda_confirmada`): `dados/vendas.json` confirmada (negada anula) ou `venda_rm` com
certeza (certo, forte ou revisado: `vendas_rm.conta_como_venda`). Leads medidos: compra ou troca, de quem escreveu
primeiro, chegados desde a 1ª venda lida do RevendaMais até 21 dias atrás.

Foto das 8h: tirada na 1ª rodada do 03 depois das 8h e guardada em `dados/inteligencia_estado.json`
(`{versao, resumo_8h}`), que vale o dia todo. As regras são as da Fila de hoje do painel (`calcularTarefasFilaDia`),
refeitas em Python; a retomada vale a de qualquer pessoa.

## Quem vê (feito no servidor na junção da fase 1)

O bloco inteiro é só do gerente. Para qualquer outro login, `inteligencia.bloco_da_carteira(bloco, vendedor,
permitidos=None)` devolve `{versao, gerado_em, resumo_8h: {como, dia, em, itens, total}, voltas}`: a foto das 8h e as
voltas **do próprio vendedor**; saem a curva, as objeções, os bancos, o custo, as mensagens e as listas dos colegas.
Login sem vendedor: listas vazias. Aplicar duas vezes dá o mesmo.

No `servidor.py`, `dados_sem_avaliacao_alheia(dados, vendedor, permitidos)` aplica o filtro (equipe sem ser gerente:
`permitidos=None`; carteira: os ids dela, e o `total` da foto acompanha o corte); o caminho sem filtro do `data.js`
exige também a falta do bloco `inteligencia`. Testes: `tests/test_inteligencia_servidor_019.py`.

O filtro só vale depois de reiniciar o servidor. Até lá, publicar o 03 com `setx MRMOTOS_INTELIGENCIA sombra`: o bloco
vai só para `dados/inteligencia_sombra.json`. `MRMOTOS_INTELIGENCIA=0` desliga. Sem a chave (ou `1`), o bloco vai no
data.js.

## Campo novo em `dados/retomadas.json`: `motivo` (servidor e tela feitos)

- `POST /api/retomadas` aceita `"motivo"`: `preco` | `outra_loja` | `credito_negado` | `sem_resposta` | `desistiu` |
  `outro` (`servidor.MOTIVOS_PERDA`, igual a `inteligencia.MOTIVOS_PERDA` e ao `GER_MOTIVOS_PERDA` do
  `sandbox_painel/gerente.js`; testes conferem). Outro valor: 400. Só com `resultado: "perdido"`; nos outros
  resultados, ignorado. No servidor é opcional; **a tela exige**: "Sem interesse" pergunta "Por que perdeu?" com 6
  opções (Achou caro, Comprou em outra loja, Crédito negado, Parou de responder, Desistiu de comprar, Outro motivo), na
  janela de registro e no Atender (teclas 1–6). `fin_negado` já conta como `credito_negado`.
- Gravado no registro: `{em, por, resultado, proximo_em, obs, ultima_msg_iso, motivo?, operacao_id?}`. A conferência
  do reenvio por `operacao_id` compara também `motivo`.
- Registro antigo sem `motivo` vale o gargalo da IA (`fonte: "ia"`) só na contagem: não gera volta (o palpite da IA
  pode ser de quem comprou em outra loja).

Volta por motivo (`VOLTAS`, dias contados do registro da perda; só com o motivo escolhido no registro; cliente que
escreveu depois não entra):

| Código | Na tela | Volta |
|---|---|---|
| `preco` | Achou caro | Até 180 dias depois: avisar quando entrar moto do mesmo modelo mais barata que a mais barata do dia da perda (histórico de preços); sem referência, uma que entrou depois, do mesmo modelo ou categoria, dentro do valor que o cliente disse |
| `outra_loja` | Comprou em outra loja | Não chamar: só volta se ele escrever |
| `credito_negado` | Crédito negado | Chamar de 30 a 45 dias depois (outro banco, mais entrada) |
| `sem_resposta` | Parou de responder | Uma última mensagem de 30 a 60 dias depois |
| `desistiu` | Desistiu de comprar | Perguntar de novo de 60 a 120 dias depois |
| `outro` | Outro motivo | Sem volta automática |

## Registro: `dados/mensagens_copiadas.jsonl` (gravado pelo servidor)

- `POST /api/mensagem-copiada` ← `{"id": chat_id, "origem", "modelo"?, "tela"?}`, sem o texto. `origem`: `ia` (a
  mensagem sugerida da IA), `pos_venda`, `chegou`, `dossie`, `baixa_preco`, `recontato`, `sem_anuncio`, `objecao`,
  `modelo`, `outra` (`servidor.ORIGENS_MENSAGEM`); `tela`: `fila`, `atender`, `ficha`, `retomadas`, `hoje`, `estoque`;
  `modelo`: até 40 letras, números, `_.-`. Login, `_pode_lead` e conversa no painel; a mesma cópia (login, conversa,
  origem, modelo) em 2 min responde `{"ok": true, "repetido": true}` sem gravar. A tela chama depois que a mensagem
  sugerida foi mesmo copiada (`copiarMensagemSugerida` no `app.js`: fila, Atender e ficha), com a origem dela
  (`mensagemSugeridaComOrigem`: `ia`, `pos_venda`, `chegou`, `dossie`, `baixa_preco`, `recontato`, `sem_anuncio`).

## Na tela (`sandbox_painel/gerente.js`)

- **Visão Geral › Inteligência**, só o gerente: tempo de resposta × venda, objeções que viraram venda, banco por perfil,
  custo da IA por venda (com o aviso do orçamento), mensagem copiada × resposta e perdas por motivo. Cada cartão com o
  `como` em "Como calculamos" e estado vazio com ação; a dúvida de pouca amostra vem escrita (`intelDuvida`).
- **"Hoje às 8h"** (Visão Geral › Hoje): a foto das 8h; o gerente escolhe "Loja toda" ou um vendedor (ordem alfabética),
  o vendedor vê só a dele. O que já foi feito hoje aparece marcado.
- **"Voltar a chamar"** (Oportunidades): as voltas por motivo, a mais antiga primeiro; some quando vazia.
- Grava uma linha por cópia: `{em: "AAAA-MM-DDTHH:MM:SS" (hora do servidor), id, por, vendedor, origem, modelo, tela,
  ultima_msg_iso, msgs_lead, ultimo_autor}`. Entra no backup (`backup.py`).
- O 03 lê as linhas e agrupa por conversa (`inteligencia.copias_por_conversa`: `{chat_id: [{em, por, origem,
  ultima_msg_iso}]}`, as 50 últimas de cada uma).
- Medida do 03: respondeu = mensagem do cliente em até 48 h depois da cópia; enviou = mensagem do vendedor de 2 min
  antes a 60 min depois; mesma origem copiada de novo em 30 min conta uma vez; sem 48 h de base, "aguardando".
- Falta: entrar na exclusão por titular (`scripts/lgpd_comum.py`).

## Orçamento da IA

`dados/operacao_config.json` → `"orcamento_ia_mes_brl": 100` (sugestão: outubro custou R$ 67). Sem a chave, vale
R$ 100; `0` ou `null`, sem orçamento. Aviso `vai_passar` pela projeção (gasto ÷ dias corridos × dias do mês) e
`passou` pelo gasto.

## Medido nos dados reais (cópia, 08/11/2026)

- 03: 15,2–15,3 s antes e 15,3 s depois (a parte nova leva ~0,1 s); data.js de 17.988.365 para 18.015.890 bytes
  (+27 KB, +0,15%).
- Curva (2.080 leads de 14/08 a 18/10, 52 vendas): até 5 min 3,7%; 5–15 min 2,7%; 15 min–1 h 3,0%; 1–4 h 1,9%; mais
  de 4 h 1,7%; sem resposta 0% (86 leads). Cai com a demora, mas as faixas ainda se encostam (diferença não confiável).
  Por chegada: 12h–14h 5,2%; 14h–16h 0,5%; loja fechada 1,9% (resposta mediana 89 min úteis).
- Objeções (906 leads, 29 vendas): desconfiança 14,7% (34, poucos casos), achou caro 5,9%, crédito 1,1%, vai pensar 0%.
- Bancos (438 créditos decididos): BV 76%, Santander 92%, Omni 53%, PAN 41%, banco não citado 32%; entrada até R$ 3 mil
  25%, acima de R$ 10 mil 50%.
- Perdas com registro: 1 (sem código; o painel ainda não pede o motivo). Mensagens copiadas: nenhuma (registro novo).
- Custo da IA: outubro R$ 66,56 para 34 vendas confirmadas com conversa (R$ 1,96 por venda); novembro até o dia 8,
  R$ 31,12 (projeção R$ 116,70: passa da sugestão de R$ 100).
