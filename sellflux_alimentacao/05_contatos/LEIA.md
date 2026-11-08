# Contatos (histórico do ChatGuru) para o SellFlux

## O que é

Um registro por **telefone de cliente**, com nome, tags e campos `ia_*`, no contrato de
`01_vocabulario/campos_lead.json` e `01_vocabulario/tags.json`. É o que o painel já sabe do cliente, preparado
para entrar no SellFlux. O exportador **não chama o SellFlux** e não muda a conta.

Arquivos (em `dados/sellflux/`, pasta ignorada pelo git):

- `contatos_importacao.json` — `{"gerado_em", "total", "contatos": [{"nome", "telefone", "tags", "campos"}]}`
- `contatos_importacao.csv` — o mesmo, uma linha por contato (colunas `nome`, `telefone`, `tags` separadas por
  vírgula e uma coluna por campo `ia_*`; UTF-8 com BOM)
- `contatos_resumo.json` — só contagens (contatos, por tag, campos preenchidos, excluídos por motivo)

## Como gerar de novo

```
python scripts/sellflux_exportar.py contatos
```

Precisa de `dados/analise_completa.json` (saída do `03`). O exportador **não** roda a IA nem a atualização:
deixe o painel atualizar antes. Também lê `dados/vendas.json` (vendas confirmadas no painel) e
`dados/vendas_rm.json` (RevendaMais).

## Regras

- **Telefone** em E.164 (`+55DDDNÚMERO`). Celular antigo sem o 9 ganha o 9 (o mesmo cliente não vira dois contatos).
- **Mesmo telefone em várias conversas**: os `ia_*` vêm da conversa mais recente **que tem classificação da IA**;
  nome, responsável e `ia_ultima_conversa` vêm da mais recente de todas; `cliente_comprou` vale se **qualquer**
  conversa indicar compra.
- **Tags**: `origem_chatguru` sempre; `origem_*` pelo canal detectado (Instagram, Facebook, OLX, Site, Indicação)
  e pelas etiquetas SITE/INDICAÇÃO do nome do chat; `negocio_*` pela IA e pelas etiquetas (TROCA, CONSIGNAÇÃO,
  REPASSE, QUER VENDER); `cliente_comprou` (etiqueta COMPROU, venda confirmada no painel ou compra no
  RevendaMais); `pos_venda` se a última compra conhecida tem até 90 dias (a etiqueta COMPROU sozinha não traz a data).
- **Campos**: só os que têm valor; números saem como número. Valor fora do vocabulário do contrato é descartado
  e contado no resumo. `ia_categoria` "Não identificada" não vai.
- **Textos livres** (`ia_resumo`, `ia_proximo_passo`) passam pelo mascaramento do `02`, depois pelo
  `anonimizar_payload`, depois tiram placa (Mercosul e antiga). Limite de 1.000 caracteres.
- **Nome**: o nome do chat sem as etiquetas da equipe. Sem nome utilizável, o contato vai só com o telefone.
- Contatos sem classificação da IA levam só os campos básicos (`ia_comprou`, `ia_fonte`, `ia_atualizado_em`,
  `ia_ultima_conversa`, `ia_cidade`, `ia_responsavel`).

## O que fica de fora, e por quê

| Motivo | O que é |
|---|---|
| `sem_telefone` | conversa sem número |
| `grupo` | grupo do WhatsApp (`...@g.us` ou `número-número`) |
| `telefone_invalido` | não é número brasileiro com DDD (estrangeiro ou incompleto) |
| `numero_interno` | telefone listado em `dados/sellflux_numeros_internos.txt` (opcional, um por linha, `#` comenta) |

O código do painel **não tem** a ideia de "número da equipe/loja": as contas da equipe aparecem só como
vendedores, por nome. Por isso a exclusão de números internos depende do arquivo opcional acima. Se o dono
quiser, ele cria o arquivo com os celulares da loja e da equipe.

## Descadastro (não contatar)

O código **não tem** nenhuma detecção de "não quero receber mensagens" / bloqueado / opt-out, então a tag
`ia_nao_contatar` **não é gerada** (não inventamos detecção). Quem pedir para parar de receber deve ser marcado
à mão no SellFlux. Antes de qualquer campanha para esta base, decidir como identificar esses pedidos.

## O que o contrato prevê e os dados atuais não preenchem

- `origem_anuncio` (mensagem pronta de anúncio pago): não há detecção no código.
- Tags `ia_*` de ação do painel (`ia_quente_sem_resposta`, `ia_retomar`...): são do painel ao vivo, não da carga histórica.
- Canais Google, YouTube e TikTok: o `03` os detecta, mas `tags.json` não tem tag para eles (o resumo conta quantos).
- `ia_cidade`: usa a cidade da IA e, sem ela, a região do DDD (o `03` já combina o nome do chat). A `cidade_tag`
  do `01` não é usada: "QUER MT-07" vira "estado MT" lá.

## Quando for carregar no SellFlux (depois, com autorização do dono)

Em lotes pequenos, sempre começando por uma amostra de poucos contatos:

1. `leadCreate` (ou `leadUpdate` se o telefone já existir) com nome, telefone e `tags_add`.
2. `leadCustomFieldUpdate` com os `campos` (os campos precisam existir antes: `leadCustomFieldDefCreate`, ver `campos_lead.json`).
3. Guardar o que foi enviado; só reenviar o que mudou.

Nenhuma tag desta carga dispara mensagem ao cliente.

## LGPD

O arquivo tem **telefone e nome de cliente**. Fica em `dados/` (ignorado pelo git): **nunca** commitar, colar
em conversa, anexar a e-mail ou subir fora do SellFlux da loja.
