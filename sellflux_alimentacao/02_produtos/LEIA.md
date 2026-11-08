# Produtos (motos à venda) para o SellFlux

## O que é

O catálogo de motos que está à venda hoje, no formato do `POST /products` do SellFlux. Serve à **equipe**
(consultar, montar proposta, vincular ao contato). A IA do SellFlux **não cota preço** (decisão do dono): o
preço fica no catálogo, mas o texto da IA não deve citá-lo.

O arquivo **não fica nesta pasta**: o exportador grava em `dados/sellflux/` (pasta ignorada pelo git).

- `dados/sellflux/produtos.json` — `{"gerado_em", "total", "produtos": [...]}`
- `dados/sellflux/produtos_resumo.json` — só contagens (total, sem foto, sem link, por categoria...)

## Como gerar de novo

```
python scripts/sellflux_exportar.py produtos
```

Lê o estoque que o painel já montou (`dados/estoque.json`, o histórico e o retrato do Dossiê em
`dados/estoque_central.json`). Não abre o Dossiê, não chama o SellFlux e não muda nada na conta. Antes de
exportar, deixe a atualização do painel rodar (assim o estoque está em dia).

## Cada produto

| Campo | De onde vem |
|---|---|
| `id_external` | `moto-` + 12 caracteres do SHA-1 do **endereço (slug) do anúncio no site**. Estável: não muda com preço, km ou foto, nem se o site trocar `/produtos/` por `/motos/`. Não é placa nem rm_id. Só muda se o site trocar o slug da moto. |
| `title` | nome do anúncio |
| `price` | preço do site (número, R$). Fica de fora se o anúncio estiver sem preço |
| `description` | `Ano 2021/2022 · 12.345 km · Cor Preto` (só o que existe) |
| `category` | Naked, Esportiva, Trail/Adventure, Custom/Cruiser, Scooter, Street/Urbana (mesma lista do `03`, casando palavra inteira). Se não casar, a marca |
| `currency` / `quantity` | `BRL` / `1` (cada moto é uma unidade) |
| `availability` | `in stock` (só entram motos à venda) |
| `link` / `image_link` | anúncio e foto principal no site |

## O que fica de fora, e por quê

- Vendidas, devolvidas e as que o Dossiê viu dar 404: não são estoque (o `montar()` do painel já as tira).
- Moto que só o Dossiê conhece e a última leitura do site não confirmou.
- Placa e rm_id: nunca saem, nem em texto livre (padrão de placa vira `[placa]`; se o endereço do anúncio
  trouxesse uma placa, o link é omitido e isso aparece no resumo).

## Quando for carregar no SellFlux (depois, com autorização do dono)

1. `POST /products` para os `id_external` que ainda não existem; `PUT /products` para os que já existem
   (guarde o mapa `id_external` → id do SellFlux depois do primeiro carregamento).
2. Moto que sumiu do arquivo desde a última carga: marcar `out of stock` (não apagar).
3. Rode o exportador de novo antes de cada carga; o `produtos_resumo.json` mostra o que mudou de tamanho.

## LGPD

Não há dado de cliente aqui, mas o arquivo está em `dados/`: não commite nem compartilhe a pasta.
