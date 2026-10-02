# Entrega local sem chamadas pagas

- [x] Validade da IA e papéis de atendimento
- [x] Prioridade diária e correções humanas
- [x] Histórico de consumo e limite de tokens
- [x] Ingestão incremental dos CSVs
- [x] Sessão, saída e carteira opcional
- [x] Anonimização do payload sem invalidar cache
- [x] Restauração isolada e segundo backup configurável (destino não escolhido)
- [x] Testes, revisão, documentação e dados locais do painel

Verificação: 89 testes passaram (incluindo Chromium). As 4.002 conversas foram
preservadas; cache pago idêntico byte a byte; nenhuma chamada à IA durante a aplicação.
Servidor reiniciado pela tarefa existente do Windows. Backup criptografado atualizado
e restauração isolada conferida com 4.002 análises/conversas.
