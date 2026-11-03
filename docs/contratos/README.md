# Contratos das rotas do Painel que outros sistemas leem

Spec `D:\@MR Motos\specs\016-integracao-enxuta`, item 4. Mesmo formato dos contratos do Dossiê e do IG Intel: um
arquivo por rota e versão (`<rota>.v<N>.json`), no subconjunto de JSON Schema que `tests/contrato.py` entende, mais
`x-versao` (o número que a rota devolve em `versao`) e `x-proibidos` (nomes de campo que nunca podem aparecer).

Quem lê guarda uma cópia igual nos testes dele. Mudou o formato: sobe a versão aqui, avisa quem lê e atualiza a cópia.

| Arquivo | Rota | Quem lê |
|---|---|---|
| `vendas-confirmadas.v1.json` | `GET /api/vendas/confirmadas?desde=AAAA-MM-DD` | Gestor (quando o Marcelo liberar, tarefa 16-14) |

`id` e `tel` são impressões (HMAC com `dados/chave_telefones.bin`, a regra do `../DADOS.md`): servem para casar e
não contar duas vezes, sem revelar a conversa nem o número. Nada de valor, nome, telefone ou moto em texto livre.
