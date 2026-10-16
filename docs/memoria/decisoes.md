# Decisões do dono

O que já foi decidido e por quê. Antes de propor mudar uma destas, traga o motivo novo; elas não são
bugs. Uma entrada por decisão, com a data em que foi tomada.

## IA e dados

- **2026-09-22 · Gemini, não Claude, para classificar e transcrever.** Modelo `gemini-3.8-flash`
  via `google-genai` (`MODELO_PADRAO` em `scripts/02_classificar_ia.py`). Escolha do dono.
- **2026-09-22 · Só exportações CSV do ChatGuru, sem API ou webhook ao vivo.** A operação depende de
  alguém exportar; o painel deve avisar quando a base fica velha, não trocar de integração.
- **2026-09-22 · CPF e telefone são mascarados antes de qualquer envio à IA**
  (`mascarar_dados_pessoais`, aplicado às mensagens e às transcrições ao montar o texto da conversa).
  Esse texto entra no hash: mudar essa função reclassifica conversas. Reforços novos (nome do chat,
  e-mail, endereço) ficam em `anonimizar_payload` (`operacao_local.py`), que muda só o texto
  enviado e preserva o hash.
- **2026-09-22 · A data da exportação fica fora do hash da conversa.** Exportar de novo não pode
  reclassificar tudo. O hash é versão do prompt + modelo + texto da conversa.
- **2026-09-23 · Até 500 conversas pendentes vão em chamadas diretas; lote (Batch API) só acima
  disso.** O lote é mais barato, mas pode ficar horas na fila; no dia a dia a rapidez vale o custo
  extra (centavos). `LIMITE_CHAMADA_DIRETA`.
- **2026-10-04 · O estoque nunca entra no prompt da IA.** Mudaria o hash e reclassificaria tudo.
  O estoque em texto, sem dado pessoal, fica em `dados/contexto_estoque.md` para outras conversas.

## Vendas e indicadores

- **2026-09-23 · Venda é registrada por botão no painel ("Confirmar venda").** Não há sistema de
  vendas para importar. Ficam em `dados/vendas.json`; resultados de retomada em `dados/retomadas.json`.
- **Venda = compra ou troca confirmada por uma pessoa.** Consignação e venda para a loja não contam.
  O que a IA indica fica em "Vendas a confirmar" até alguém confirmar (`COMO_USAR.md`).
- **2026-09-23 · A fila de oportunidades ignora o período escolhido no topo, de propósito**, para
  não esconder lead quente antigo.
- **Mesmo segundo: a mensagem do cliente vem antes da do vendedor** ao juntar enviadas e recebidas
  (`00a_juntar_exportacoes.py`). Pedido do dono.

## Acesso e equipe

- **2026-09-22 · Acesso remoto só pela Tailscale**, com login por usuário (PBKDF2). Não há
  publicação na internet aberta.
- **2026-09-23 · Login pode ser ligado a um vendedor do ChatGuru**; o painel abre na fila dele.
  Com escopo "carteira", ele só vê as próprias conversas, e o ranking de templates de retomada fica
  vazio para ele (testado em `tests/test_servidor.py`).
- **2026-10-05 · O painel do Dossiê fica sem senha na tailnet.** Escolha consciente do dono, sabendo
  que a rede é compartilhada com outras duas pessoas. Não propor senha; no máximo descrever o risco.

## Estoque e Dossiê

- **2026-10-04 · A fonte de verdade do estoque é o Dossiê** (site da loja + alertas do RevendaMais),
  lido em modo somente leitura por `estoque_central.py`. O scraper do site (`00b_estoque.py`) segue
  como complemento e histórico.
- **2026-10-05 · O Dossiê é mantido ligado pelo `dossie_motor.py`, dentro do servidor do painel.**
  As tarefas agendadas do próprio Dossiê não são instaladas (fariam o trabalho em dobro).

## Backup

- **2026-09-23 · Backup semanal 7-Zip criptografado** no disco de backup, com teste de restauração
  antes de apagar cópias antigas. A senha é do dono (`MRMOTOS_BACKUP_SENHA`).

## Forma de trabalhar com agentes

- **2026-10-05 · Implementar e revisar no próprio agente, sem workflows de vários agentes.** Duas
  vezes eles estouraram o limite mensal de uso relendo os arquivos grandes.
- **2026-10-16 · Regras e memória compartilhadas ficam no repositório** (`AGENTS.md` e esta pasta),
  para Claude e Codex enxergarem o mesmo contexto.
