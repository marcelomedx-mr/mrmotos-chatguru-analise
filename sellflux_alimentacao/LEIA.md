# O que vai alimentar o SellFlux

Tudo o que será carregado no SellFlux na fase A do plano (`docs/integracao_sellflux.md`).
**Nada daqui foi enviado ainda.** A conta continua como estava em 22/10.

Cada item só vai para o SellFlux depois de o dono aprovar. A carga é feita pelo MCP (pelo Claude,
com aprovação de cada passo) ou pela chave "Painel".

| # | Pasta | O que é | Vai para | Situação |
|---|---|---|---|---|
| 1 | `01_vocabulario/` | campos `ia_*` do contato, tags da loja, 2 funis de negócios | campos personalizados, tags, CRM | pronto para revisar |
| 2 | `02_produtos/` | como gerar o catálogo de motos da central de estoque | Produtos | script pronto; o arquivo fica em `dados/sellflux/` |
| 3 | `03_conhecimento/` | 7 documentos: políticas, loja, objeções, perguntas frequentes | base de conhecimento da IA (skills) | tem itens [VALIDAR] |
| 4 | `04_contexto_agente/` | texto fixo da loja que a IA lê em toda conversa (6 mil de 8 mil caracteres) | contexto do agente | pronto para revisar |
| 5 | `05_contatos/` | como gerar a importação dos contatos do ChatGuru com tags e campos `ia_*` | contatos | script pronto; o arquivo fica em `dados/sellflux/` |
| 6 | `06_templates/` | 7 rascunhos de templates oficiais do WhatsApp | templates (aprovação da Meta) | rascunho |
| 7 | `07_agente/` | ajustes propostos ao agente "Atendimentos", campos e tags da própria IA, 22 testes | agente de IA | precisa de aprovação, item a item |
| 8 | `08_acessos/` | permissões da chave "Painel", mapa de vendedores | tela de permissões | o dono cria a chave |

## Ordem de carga sugerida

1. **Primeiro:**
   - chave "Painel" (8);
   - campos e tags da loja (1);
   - campos e tags da IA (7).
2. Funis (1).
3. **Conhecimento e contexto:**
   - conhecimento (3) e contexto (4), depois de resolver os [VALIDAR];
   - ligar a base ao agente (7).
4. Produtos (2).
5. **Contatos (5):**
   - só depois de os campos existirem;
   - em lotes, conferindo as primeiras dezenas;
   - são 4.730 contatos (contagem de 22/10), cerca de 47% do limite de 10 mil do plano.
6. **Ajustes do agente (7):** rodar os 22 testes com o agente desligado ou num canal de teste.
7. Templates (6): enviar à Meta.

## Regras desta pasta

- **Sem dado pessoal.**
  - Os arquivos com contatos e estoque ficam em `dados/sellflux/`, fora do git, e não se compartilham.
  - Gerar com `python scripts/sellflux_exportar.py tudo`.
- **Sem placa, `rm_id`, CPF ou dado do Dossiê** em nenhum arquivo.
- **Rascunhos ficam aqui**, nunca em `dashboard/`: a produção serve aquela pasta ao vivo.
- **Itens [VALIDAR]:** a lista completa está em `03_conhecimento/LEIA.md` e `07_agente/ajustes_agente.md`.
  Até o dono confirmar, a IA responde "o consultor confirma".
