# Regras para agentes (Claude, Codex e outros)

Painel interno da MR Motos: lê as exportações do ChatGuru (WhatsApp), classifica as conversas com o
Gemini e mostra funil, fila de atendimento, vendas e estoque para a equipe da loja.

Fluxo: `raw/` → `scripts/00a` (junta enviadas + recebidas) → `00_audios` (transcreve) → `01_preprocessar`
→ `02_classificar_ia` (Gemini) → `03_analisar_conversas` → `dashboard/`, servido por `servidor.py`
(com `vigiar.py` e `dossie_motor.py` rodando dentro dele). Uso do dia a dia: `COMO_USAR.md`.

## Dados entre sistemas

Antes de mexer em dados, estoque, vendas, leads ou integração com outro sistema, leia ../DADOS.md (combinado aprovado em 26/10/2026): o Painel é o centro, cada dado tem um dono, código da moto MR21001, portas e o que nunca atravessa.

## Antes de mexer, leia

- `docs/memoria/decisoes.md`: o que o dono já decidiu. Não proponha desfazer como se fosse bug.
- `docs/memoria/armadilhas.md`: o que já quebrou e por quê.
- `docs/memoria/conceitos.md`: o vocabulário do negócio e do código.
- `docs/memoria/em_andamento.md`: quem está mexendo em quê agora. Anote o seu trabalho lá.

## Regras invioláveis

1. **Dados pessoais (LGPD).** `raw/`, `csv_processados/`, `dados/`, `*.csv`, `dashboard/data.js` e
   `dashboard/mensagens.js` têm CPF, telefone e conversas reais. Não leia nem cole o conteúdo deles
   em respostas, logs, testes ou documentos. Para entender o formato, use `tests/sintetico.py`. Toda
   saída nova de dados precisa entrar no `.gitignore` antes do primeiro commit.
2. **Produção ao vivo.** A tarefa agendada "MR Motos - Painel" roda `servidor.py` na porta 8080 e
   serve `dashboard/` **direto desta pasta**: qualquer arquivo salvo em `dashboard/` (inclusive
   rascunhos e páginas de teste) fica visível na hora para a equipe. Mudanças em Python só valem
   depois de reiniciar, e reiniciar desloga todo mundo: peça ao dono antes. Nunca suba um segundo
   `servidor.py` na 8080; para testar, use o preview `painel-servidor-teste` (porta 8766).
   A interface nova nasce em `sandbox_painel/` (preview `sandbox-dados-reais`, porta 8767) e vai para
   `dashboard/` só por `python scripts/publicar_painel.py --confirmar`, quando o dono pedir: o script
   guarda a versão anterior e `--voltar` a devolve.
3. **IA paga.** Não rode `atualizar.py`, `02_classificar_ia.py` nem `00_audios.py` com a IA de
   verdade sem o dono pedir. Mudar `VERSAO_PROMPT`, o modelo ou o texto enviado reclassifica
   conversas; acima de 500 pendentes sai um lote pago sem confirmação.
4. **Dossiê é outro sistema.** Só `estoque_central.py` o lê, em modo somente leitura e com conexão
   curta. Nunca `import dossie`, nunca altere o código do Dossiê, nunca exponha placa nem `rm_id`.
5. **Dois agentes trabalham nesta mesma pasta.** Antes de `git add`, rode `git status` e `git diff`
   e confira que cada trecho é seu. Nunca commite, reverta ou "conserte" o trabalho em aberto de
   outro agente; avise o dono quando houver sobreposição.
6. **Git:** commit e push só quando o dono pedir. Mas não deixe um pedido concluído sem commit:
   ao terminar, ofereça o commit ou anote o trabalho em `docs/memoria/em_andamento.md`, e registre
   as decisões novas em `docs/memoria/decisoes.md`. Nunca descarte alterações sem saber de quem são
   (veja "Trabalho sem commit" nas armadilhas) e sem guardar um patch antes.
7. **Segredos:** a senha do backup (`MRMOTOS_BACKUP_SENHA`) e a chave do Gemini (`GEMINI_API_KEY`)
   são definidas pelo dono. Nunca as defina, escolha ou imprima.

## Testes

- `python -m pytest tests -q --capture=no` (com `tests`, e com `--capture=no`; veja as armadilhas).
- Nesta máquina rode com o console em UTF-8 para passar tudo, inclusive os testes de navegador
  (o `playwright` e o Chromium dele estão em `node_modules/`, fora do git, desde 2026-10-21):
  `$env:PYTHONIOENCODING='utf-8'; python -m pytest tests -q --capture=no`. Sem a variável, falha só
  o teste do backup (console cp1252). O CI do GitHub (`.github/workflows/testes.yml`) roda tudo no
  que for enviado com push. Antes de publicar o sandbox, `test_sandbox_navegador.py` tem de passar.
- Todo bug corrigido ganha um teste que falhava antes da correção.
- Toda regra de negócio nova (o que conta como venda, como se mede tempo, o que entra na fila)
  ganha um teste que a descreve.

## Interface e animação

- Skills de design do projeto em `.claude/skills/` (Emil Kowalski, MIT, commit 5206a95, instaladas em
  2026-11-08): mobile-native, animate, emil-design-eng, review-animations (só por comando), break-ui e gestures.
  Valem junto com apple-hig-designer e frontend-ui-engineering.
- O painel é HTML/CSS/JS puro, sem framework: não sugerir nem instalar React, Vaul, Motion, Sonner ou Tailwind.
  Gesto com Pointer Events; animação com transição CSS, `@starting-style` e WAAPI.
- Sem quique (mola que passa do ponto) no que abre por botão; quique só ao soltar um arraste. Ação de teclado
  frequente (Ctrl+K, atalhos da fila, troca de aba) não anima.
- Curvas e durações vêm dos tokens do design system (`--ease-out`, `--ease-in-out`, `--ease-drawer`); nada de
  curva solta.
- Todo gesto tem dica visível e um botão que faz o mesmo: os vendedores têm pouca instrução.

## Memória do projeto

`docs/memoria/` é a memória compartilhada entre os agentes e o dono. Regras:

- Uma entrada por fato, com data (AAAA-MM-DD) e o porquê. Curta: se precisa de mais de 5 linhas,
  o detalhe vai no código ou num documento próprio.
- Ao descobrir que uma entrada ficou errada, corrija ou apague; não acumule versões.
- Revisão mensal: o que não serve mais sai.
- Nenhum dado pessoal, senha, endereço interno ou trecho de conversa real.
