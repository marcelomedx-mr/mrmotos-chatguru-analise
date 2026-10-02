# Ajustes locais — 02/10/2026

Autorização: implementar as melhorias apontadas sem novas chamadas pagas à IA.
Preservar classificações, hashes e versão do prompt. Não rodar `atualizar.py` nem
transcrever/reclassificar a base durante esta entrega. Testes usam dados sintéticos.

1. Mostrar validade/data da análise e separar papéis dos vendedores.
2. Recalcular prioridade diariamente e permitir correções humanas auditadas.
3. Registrar uso real de tokens das próximas operações e mostrar limites/estimativas.
   Não apresentar o cache legado como consumo histórico completo.
4. Reutilizar a ingestão de CSVs já lidos, preservando multiplicidade e reconstrução segura.
5. Criar login com sessão e saída, e opção de carteira restrita no servidor.
6. Reforçar anonimização somente no payload de futuras chamadas, sem invalidar o cache.
7. Testar restauração isolada e oferecer segundo destino de backup configurável.
8. Verificar com testes locais e Chromium, regenerar somente os dados locais do painel,
   confirmar cache intacto e documentar operação/limitações.

Riscos: deduplicação deve manter mensagens iguais dentro da mesma exportação;
correção humana não pode sobrescrever a resposta paga; carteira precisa bloquear
dados/conversas/ações no servidor; sessão cai ao trocar senha/remover login;
restauração não extrai sobre dados de produção. Nenhuma integração externa nova.
