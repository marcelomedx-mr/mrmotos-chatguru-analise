# Acessos ao SellFlux

Decisão de 22/10: duas chaves. Nenhuma fica no código, só em variável de ambiente definida pelo dono.

## 1. Chave "Painel" (sincronização automática)

Criar um usuário "Painel" (ocupa 1 dos 8 usuários do plano; hoje 7 em uso) e a chave de API dele, com:

| Grupo | Funcionalidade | Ler | Escrever | Excluir |
|---|---|---|---|---|
| Dados | Leads | ✅ | ✅ | ❌ |
| Dados | Produtos | ✅ | ✅ | ❌ |
| Dados | RAG (IA) | ✅ | ✅ | ❌ |
| Dados | Páginas | ❌ | ❌ | ❌ |
| CRM | Conversas | ✅ | ❌ | ❌ |
| CRM | Negócios (Deals) | ✅ | ✅ | ❌ |
| CRM | Tarefas | ✅ | ✅ | ❌ |
| CRM | Agenda | ✅ | ❌ | ❌ |
| CRM | Chamados (Tickets) | ❌ | ❌ | ❌ |
| Campanhas | Estratégias, Campanhas, Pastas, Etapas | ✅ | ❌ | ❌ |
| Sistema | Equipe | ✅ | ❌ | ❌ |
| Sistema | Políticas | ✅ | ✅ | ❌ |
| Sistema | Projeto, Caixa de e-mail, Domínios, Dispositivos, Usuários, Kanban | ❌ | ❌ | ❌ |
| Comunicação | SMS, chamadas, grupos, WhatsApp, e-mail | — | **nenhum** | — |

O usuário "Painel" precisa **ver todas as conversas**, de todos os departamentos. No teste de 22/10,
o relatório da fila contou atendimentos que a listagem não mostrou.

Variável: `MRMOTOS_SELLFLUX_TOKEN_PAINEL`. Gravar no PowerShell (janela própria):

```powershell
[Environment]::SetEnvironmentVariable('MRMOTOS_SELLFLUX_TOKEN_PAINEL', (Read-Host 'Cole a chave do Painel'), 'User')
```

## 2. Chave do Claude (MCP, análise e configuração)

- É a chave atual, em `MRMOTOS_SELLFLUX_TOKEN`, usada pelo `.mcp.json`.
- **Leitura:** livre.
- **Escrita:** só com o dono aprovando cada ação.
- **Exclusão e envio de mensagens:** nunca.
- Depois da configuração inicial (fase A), trocar por uma chave só de leitura.

## 3. Mapa de vendedores

Os logins, metas e a carteira do painel usam o nome do vendedor que vinha do ChatGuru. No SellFlux, o
vendedor é um `user_id`. O mapa fica em `dados/vendedores_alias.json`, fora do git:

```json
{ "sellflux_user_id": "Nome exatamente como aparece no painel hoje" }
```

Como montar: listar a equipe pelo MCP (`teamList`) e o dono indica quem é quem. São 7 usuários hoje.
Vendedor inativo continua no mapa, para o histórico.

## 4. O que nunca vai para o SellFlux

Placa, `rm_id`, CPF e dados do Dossiê. Nenhum campo, tag, nota ou produto leva esses dados.
