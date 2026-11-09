# Mapa do projeto

Para quem chega: onde fica cada coisa no Painel da MR Motos. As regras estão no [AGENTS.md](../AGENTS.md), o uso do dia
a dia no [COMO_USAR.md](../COMO_USAR.md) (guia completo: gerente e técnico), o resumo de uma página para o vendedor no
[guia_vendedor.md](guia_vendedor.md) e o combinado entre os sistemas da loja no `D:\@MR Motos\DADOS.md` (fora
deste repositório). Antes de mexer, leia [decisões](memoria/decisoes.md), [armadilhas](memoria/armadilhas.md),
[conceitos](memoria/conceitos.md) e [em andamento](memoria/em_andamento.md). Proposta para reorganizar as pastas:
[proposta_reorganizacao.md](proposta_reorganizacao.md).

## 1. O que está no ar e onde se pode mexer

| Onde | O que é | Cuidado |
|---|---|---|
| `D:\@MR Motos\AI ChatGuru Analise`, branch `redesign/painel-saas` | **A produção.** A tarefa agendada "MR Motos - Painel" roda `pythonw servidor.py --log` desta pasta, na porta 8080 | Não grave nem rode git aqui sem o dono. Trabalho novo vai num worktree |
| `dashboard/` | A tela no ar, servida direto do disco | Salvou, a equipe vê. Só muda por `python scripts/publicar_painel.py --confirmar` (cópia anterior em `_obsoletos/painel_publicado/`, `--voltar` devolve) |
| `atualizar.py` e `scripts/00*`, `01`, `02`, `03` | Abertos de novo a cada rodada da vigia (subprocesso) | Salvar já muda a produção na próxima rodada, sem reiniciar |
| `servidor.py` e os módulos que ele importa | Carregados uma vez | Só valem depois de reiniciar a tarefa, e reiniciar desloga todos: só com o dono |
| `sandbox_painel/` | A tela nova, com os previews `sandbox-dados-reais` (8767) e `sandbox-sintetico` (8768) | É aqui que se mexe na interface |
| `.claude/worktrees/` e `D:\@MR Motos\_trabalho\` | Worktrees de trabalho em paralelo (cada um com a sua branch) | Fora do git da produção; apague só depois de juntar (veja o passo a passo do coordenador) |

## 2. Pastas

| Pasta | No git | O que tem |
|---|---|---|
| (raiz) | sim | Pontos de entrada (seção 3) e os módulos que eles importam (seção 5) |
| `scripts/` | sim | Etapas do pipeline (`00a` … `03`, nomes com número: carregue pelo caminho) e ferramentas de linha de comando |
| `dashboard/` | sim, menos `data.js`, `mensagens.js`, `cadencia_retomada.js` | A tela no ar (cópia publicada do sandbox) |
| `sandbox_painel/` | sim, menos `_*/` e os dados | A tela em construção. `_base_sintetica/`, `_dados_sintetico/`, `_dados_teste/`, `_base_sellflux/` são cópias de dados, nunca servidas por HTTP |
| `tests/` | sim | Bateria (pytest + scripts Node do navegador), base inventada em `tests/sintetico.py`, contratos em `tests/contratos/` |
| `docs/` | sim | Este mapa, a memória (`memoria/`), o guia do vendedor (`guia_vendedor.md`), contratos publicados (`contratos/`), o jogo do atendimento (`jogo/`: regulamento, aviso aos vendedores, relatório de impacto, plano do piloto, definição de conteúdo), a inteligência comercial (`inteligencia_comercial.md`: formato do bloco e regras), plano do SellFlux, roteiro do redesign (com o quadro do que foi feito), ideias |
| `sellflux_alimentacao/` | sim | O que vai para o SellFlux (vocabulário, conhecimento, templates, agente). Leia o `LEIA.md` dela |
| `.github/workflows/` | sim | CI: a bateria inteira a cada push (Ubuntu, Python 3.11, Chromium do playwright fixo) |
| `.claude/launch.json`, `.codex/config.toml` | sim | Previews do Claude Code e servidores MCP do Codex (token só por variável) |
| `raw/`, `csv_processados/` | não | Exportações do ChatGuru e do SellFlux (entrada) e o histórico delas. **Dados pessoais** |
| `dados/` | não | Tudo o que o pipeline e o time gravam (seção 6). **Dados pessoais** |
| `_obsoletos/` | não | O que saiu de uso. `painel_publicado/` é a cópia que o `--voltar` usa: não mexa |
| `scratch/` | não | Pasta do teste de restauração do `backup.py` (`restauracao-*`, apagada no fim) |
| `node_modules/` | não | `playwright` 1.64.1 e o Chromium dele, para os testes de navegador |

**Arquivos da tela** (`sandbox_painel/`, publicados em `dashboard/`; HTML, CSS e JS puros, sem framework):

| Arquivo | O que tem |
|---|---|
| `index.html` | Esqueleto de todas as telas, o sprite de ícones e as janelas (ficha, registro, Atender, busca) |
| `style.css` | A folha de estilo única (spec 019 B): tokens → base → componentes → telas, com o índice dos tokens no topo. `apple.css` ficou vazio de propósito |
| `app.js` | O grosso da tela: dados, filtros, fila, ficha, registros, Atender, Ctrl+K, celular (8,5 mil linhas; a divisão por tela é a frente H da spec 019) |
| `operacao.js` | Regras puras da fila, da prioridade, das vendas e dos números (testadas em Node: `tests/regras_painel_v2.js`) |
| `interface.js` | Menu, vistas, conexão, tela cheia e o aviso com Desfazer (`window.toast`, usado por `mostrarAviso`) |
| `estoque.js` | Aba Estoque, ficha da moto e o celular do estoque |
| `gamificacao.js` | Avaliação do atendimento (spec 018) e o jogo (Desafio, "Sua semana") |
| `gerente.js` | Gestão do gerente, "Atualizar agora", faixas Sem dono e Voltar a chamar, Inteligência e "Hoje às 8h" (spec 019 E e G) |
| `gestos.js` | Gestos de toque do celular (spec 019 D): folha que fecha puxando, deslizar no Atender e na ficha |
| `apple-shell.js`, `tema.js`, `saude.js`, `historico.js` | Barra de baixo do celular, tema claro/escuro, tela de Saúde e Histórico da IA (desligado) |

## 3. Pontos de entrada

| Comando | Para quê |
|---|---|
| `python servidor.py` | Painel na 8080 com login, a vigia (`vigiar.py`) e o motor do Dossiê (`dossie_motor.py`) junto. Comandos de usuários: `--criar-usuario`, `--convidar-usuario`, `--vincular`, `--escopo`, `--gerente`, `--listar-usuarios` |
| `python iniciar_com_windows.py` | Cria a tarefa "MR Motos - Painel" (`--status`, `--parar`, `--remover`) |
| `python atualizar.py` | Rodada completa à mão (`--so-estoque`, `--so-conversas`). Com o servidor no ar, a vigia faz isso sozinha |
| `python vigiar.py` | A vigia sem o servidor |
| `python backup.py` | Backup 7-Zip criptografado (`--listar`, `--se-vencido`, `--testar-restauracao`, `--adotar-destino`) |
| `python servidor_sandbox.py` | Tela do `sandbox_painel/` com os dados reais em leitura (8767; `--sintetico PASTA`, `--sellflux`) |
| `python scripts/publicar_painel.py` | Leva o sandbox para `dashboard/` (`--confirmar`, `--voltar`) |
| `python scripts/02_classificar_ia.py` | IA paga: `--estimar`, `--amostra N`, `--retomar`, `--preparar-incremental`. Só com o dono |
| `python scripts/excluir_titular.py`, `scripts/retencao.py` | LGPD: exclusão a pedido e prazo de guarda (desligados até o dono decidir) |
| `python scripts/migrar_painel_banco.py` | Migração dos JSON para `dados/painel.db` (`--rodada`) |
| `python scripts/chance_compra.py`, `scripts/cadencia_retomada.py` | Estudos com o gabarito de vendas (`--backtest`; o 2º também gera o cartão "Quando retomar") |
| `python -P scripts/gerar_nomes_vendedores.py` | Mapa de nomes dos vendedores entre sistemas, `dados/vendedores_nomes.json` (sem flag só mostra; `--confirmar` grava) |
| `python -P scripts/calibrar_gamificacao.py` | Réguas do jogo e da avaliação, só em agregados (`--semanas 12`); não grava nada |
| `python -I scripts/conferir_contratos.py`, `pwsh -File scripts/conferir_tarefas.ps1` | Conferem os contratos com o Dossiê e as tarefas do Windows (só leitura) |
| `python scripts/sellflux_exportar.py`, `scripts/sandbox_sellflux.py` | Carga para o SellFlux (`dados/sellflux/`) e leitura do SellFlux para o sandbox |
| `python scripts/icones_tela_inicial.py` | Gera os ícones da tela inicial (precisa de Pillow; uso raro) |
| `python tests/sintetico.py PASTA [--servir]` | Base inventada completa, e o painel dela em http://localhost:8799 |

## 4. Fluxo: do CSV à tela

```
ChatGuru: Relatórios → Mensagens (enviadas + recebidas) ──► raw/*.csv
SellFlux (Instagram): scripts/00s_sellflux.py a cada 10 min ─► raw/SellFlux_*.csv   (+ respostas do Zernio pelo ig-intel)
        │  vigiar.py (dentro do servidor.py) chama atualizar.py; à mão: python atualizar.py
        ▼
00a_juntar_exportacoes   junta enviadas + recebidas (originais em csv_processados/originais/)
00_audios                baixa os áudios (links vencem em 10 min) e transcreve (Gemini)
00b_estoque              estoque do site (/api/estoque.json) ou o histórico do Dossiê
00c_dossie               retrato do Dossiê (site + RevendaMais) → dados/estoque_central.json
00d_vendas_rm            alertas de venda do RevendaMais no Gmail → dados/vendas_rm.json
01_preprocessar          junta CSVs, tira repetidas → dados/conversas_processadas.json (+ painel.db)
02_classificar_ia        só conversas novas/alteradas vão ao Gemini → dados/classificacao_ia.json
03_analisar_conversas    regras e cruzamentos → dashboard/data.js e mensagens.js
cadencia_retomada        cartão "Quando retomar" → dashboard/cadencia_retomada.js
backup.py --se-vencido   backup semanal
        ▼
servidor.py (8080) monta o data.js por papel (gerente, equipe, carteira, time) e grava retomadas, vendas, metas,
                 ajustes, folgas, horário da loja e acessos (o que a tela do gerente muda)
```

O resultado de cada etapa fica em `dados/atualizacao_etapas.json`, e o painel mostra os avisos. A vigia também roda
`atualizar.py --so-estoque` uma vez por dia a partir das 7h, mesmo sem exportação nova.

## 5. Quem importa quem (código Python)

| Módulo da raiz | Para quê | Importado por |
|---|---|---|
| `operacao_local.py` | Regras locais (responsável, papéis, diário de tokens `uso_tokens.jsonl`, anonimização do envio) | servidor, 00_audios, 02, 03, sellflux_exportar |
| `armazem.py` | Banco do Painel `dados/painel.db` (chaves `MRMOTOS_PAINEL_BANCO`, `MRMOTOS_PAINEL_RODADA`) | servidor, 00_audios, 01, 02, 03, lgpd_comum, migrar; vigiar e backup pelo caminho |
| `estoque_central.py` | Única leitura do Dossiê (somente leitura, conexão curta) | servidor, dossie_motor, 00b, 00c, 03, sellflux_exportar; vigiar pelo caminho |
| `vendas_rm.py` | Vendas do RevendaMais e impressão do telefone (HMAC) | servidor, 00d, 03, lgpd_comum, sellflux_exportar |
| `dossie_motor.py` | Mantém o Dossiê ligado e pede as conferências | servidor |
| `vigiar.py` | Vigia de `raw/` e das leituras periódicas | servidor |
| `acesso_cloudflare.py` | Login assinado pelo `painel.veredus.com.br` | servidor |
| `saude_geral.py` | Tela "Saúde dos sistemas" | servidor, servidor_sandbox |
| `venda_unica.py` | Venda confirmada com o código MR | servidor |
| `historico_ia.py`, `custos_ia.py` | Tela "Histórico da IA" (desligada) e custo estimado | servidor (o `custos_ia` pelo `historico_ia`) |
| `instagram_estoque.py`, `visitas_site.py` | Instagram de cada moto (ig-intel) e procura no site | servidor, servidor_sandbox |
| `midia_segura.py` | Confere host, nome e tamanho de mídia baixada | 00_audios, 00s |
| `avaliacao.py` | Avaliação do atendimento (spec 018): nomes entre sistemas, checklist por vendedor, venda e assistência, eventos, contestação, 12 semanas congeladas. Funções puras | 03, servidor, gerar_nomes_vendedores; calibrar_gamificacao pelo 03 |
| `gamificacao.py` | Jogo do atendimento v1.1 (meta do time, estrelas, dias limpos, desafio, filtro da carteira) e o horário da loja por versões (`ler_horario_loja`, `validar_dias`, `faixa_do_dia`). Funções puras; a única leitura é `dados/horario_loja.json` | 03, servidor, avaliacao; calibrar_gamificacao pelo 03 |
| `inteligencia.py` | Inteligência comercial (spec 019 G): curva da 1ª resposta × venda, objeções, bancos, perdas e voltas, mensagem copiada, custo da IA, foto das 8h, e o recorte do vendedor (`bloco_da_carteira`). Funções puras, sem IA paga | 03, servidor |

Os scripts rodam com `python -P` a partir de `scripts/` e põem a raiz no `sys.path` (ou carregam o vizinho pelo
caminho, com `importlib`). Módulo novo da raiz importado pelo 01 ou pelo 03 entra em `MODULOS_PIPELINE` (`backup.py`);
arquivo novo da tela entra em `ARQUIVOS_DO_PAINEL` (`servidor.py`).

## 6. Dados, segredos e chaves

- **`dados/`** (fora do git, dados pessoais): `conversas_processadas.json`, `classificacao_ia.json` e `transcricoes.json`
  (pagos), `audios/`, `retomadas.json`, `vendas.json`, `metas.json`, `ajustes_leads.json`, `painel_usuarios.json`,
  `registros_log.jsonl` (auditoria), `uso_tokens.jsonl` (diário da IA), `painel.db`, estoque (`estoque*.json`),
  `vendas_rm.json`, `chave_telefones.bin` (chave do HMAC), logs (`servidor.log`, `atualizacao.log`). Jogo e avaliação:
  `gamificacao_estado.json`, `gamificacao_config.json` (o dono grava), `gamificacao_sombra.json`, `folgas.json`,
  `avaliacao_estado.json` (12 semanas congeladas, o 03 grava), `avaliacao_contestacoes.json` (o servidor grava) e
  `vendedores_nomes.json` (mapa de nomes). Spec 019: `horario_loja.json` (versões do horário, o servidor grava pela
  tela do gerente), `folgas.json` (agora também pela tela), `mensagens_copiadas.jsonl` (uma linha por cópia de mensagem
  pronta, sem o texto; o servidor grava), `inteligencia_estado.json` (a foto das 8h; o 03 grava),
  `inteligencia_sombra.json` (só com `MRMOTOS_INTELIGENCIA=sombra`), `operacao_config.json` (`orcamento_ia_mes_brl`,
  `limite_tokens_mes`) e o campo `desligado` dos logins em `painel_usuarios.json`. O que entra no backup está em
  `INCLUIR` (`backup.py`).
- **Segredos, só em variável do usuário (setx), nunca no código nem no git:** `GEMINI_API_KEY`, `MRMOTOS_BACKUP_SENHA`,
  `MRMOTOS_GMAIL_USUARIO` e `MRMOTOS_GMAIL_SENHA_APP`, `MRMOTOS_SELLFLUX_TOKEN`, `MRMOTOS_IGINTEL_TOKEN_PAINEL`,
  `MRMOTOS_METRICAS_TOKEN`, `MRMOTOS_SAUDE_TOKEN`. Quem define é o dono; nunca imprima.
- **Chaves de comportamento** (setx; várias são relidas do registro e valem sem reiniciar, confira no módulo de cada uma): `MRMOTOS_SELLFLUX_LEITURA`,
  `MRMOTOS_CHATGURU_CSV`, `MRMOTOS_ZERNIO_RESPOSTAS`, `MRMOTOS_ESTOQUE_HISTORICO_FONTE`, `MRMOTOS_ESTOQUE_FONTE`,
  `MRMOTOS_VENDAS_RM_FONTE`, `MRMOTOS_PAINEL_BANCO`, `MRMOTOS_PAINEL_RODADA`, `MRMOTOS_ACESSO_EMAILS`,
  `MRMOTOS_ACESSO_AUD`, `MRMOTOS_GAMIFICACAO` (vazio, `sombra` ou `1`; a avaliação do atendimento roda sempre),
  `MRMOTOS_INTELIGENCIA` (vazio ou `1`: bloco no `data.js`; `sombra`: só em `dados/inteligencia_sombra.json`; `0`:
  desligada). `MRMOTOS_IA_LIMITE` é posta pela vigia no "Atualizar agora" (até quantas conversas a IA roda sem
  confirmar): não defina à mão. Para rodar sem IA: `MRMOTOS_SEM_IA=1` (fora do pytest, que simula a IA).

## 7. Portas

| Porta | Quem | Observação |
|---|---|---|
| 8080 | Painel (produção, `servidor.py`) | Nunca suba um segundo servidor aqui: no Windows o Python divide a porta sem erro |
| 8765 | Dossiê (produção) | Ligado pelo `dossie_motor.py`; publicado no Tailscale em 8443 |
| 8787 | ig-intel (produção) | Instagram de cada moto e respostas do Zernio |
| 8766 | preview `painel-servidor-teste` | Dados reais, sem senha, só `localhost` |
| 8767 | previews `sandbox-dados-reais` e `sandbox-sellflux` | Um de cada vez |
| 8768 | preview `sandbox-sintetico` | O `DADOS.md` lista 8768 como teste do Dossiê, mas o preview dele usa 8876 |
| 8799 | `tests/sintetico.py --servir` | |
| 8800–9189 | servidores dos testes de navegador (porta sorteada) | Longe das portas acima: `tests/test_portas_dos_testes.py` confere |

Os outros sistemas da loja (Gestor 8090, Repassinho 8795, Lote de Peças 4173…) estão na tabela do `DADOS.md`.

## 8. Testes

- `python -m pytest tests -q --capture=no` da raiz, com `$env:PYTHONIOENCODING='utf-8'` (detalhes nas
  [armadilhas](memoria/armadilhas.md), seção Testes), com `$env:MRMOTOS_SEM_IA='1'` e `-p no:cacheprovider` num
  worktree. A bateria leva de 7 a 15 minutos (mais com o painel no ar); os testes de navegador precisam do `node_modules/` (num worktree, crie uma junção
  para o da produção com `cmd /c mklink /J` e, ao terminar, tire só a junção com `cmd /c rmdir`, nunca apagando
  recursivo). "Page crashed" ou `ConnectionAbortedError` na bateria cheia: rode o arquivo sozinho.
- Nada de dado real: a base é inventada (`tests/sintetico.py`), o pipeline roda numa cópia do código (`projeto`,
  `base_pronta` no `tests/conftest.py`) e a IA é simulada. `tests/guarda_dados.py` impede a bateria de gravar no
  `dados/` da pasta real, e `tests/test_portas_dos_testes.py` mantém os servidores dos testes longe das portas da seção 7.
- Antes de publicar o sandbox, `tests/test_sandbox_navegador.py` tem de passar; depois de publicar, rode a bateria de
  novo (os testes de `dashboard/` só pegam a tela publicada).
- O CI (`.github/workflows/testes.yml`) roda tudo a cada push, no Linux com Python 3.11.

## 9. Sistemas vizinhos

| Sistema | Pasta | Como o Painel fala com ele |
|---|---|---|
| Dossiê (estoque, códigos MR, PDFs) | `D:\@MR Motos\@MR Motos - Dossiê` | Lê o banco em somente leitura (`estoque_central.py`) ou `GET /api/estoque`; nunca `import dossie` |
| ig-intel (Instagram, Zernio) | `D:\@MR Motos\ig-intel` (dados em `ig-intel-dados`) | Rotas `/api/stock/vehicles` e `/api/inbox/respostas`, com token |
| SellFlux (atendimento do Instagram) | nuvem; material em `sellflux_alimentacao/` | MCP pelo `curl` (o Cloudflare deles barra o `urllib`), só leitura |
| ChatGuru (WhatsApp) | nuvem | Só os CSV exportados à mão em `raw/` |
| RevendaMais | nuvem | Alertas de venda no Gmail (`00d_vendas_rm.py`, só leitura) |
| Site mrmotos.com.br | `D:\@MR Motos\@MR Motos - Site` | `/api/estoque.json` (00b) e `/api/metricas` (procura) |
| Gestor Financeiro | `D:\@MR Motos\@MR Motos - Gestor Financeiro` | Vai ler `GET /api/vendas/confirmadas` do Painel |
| Backup diário no Drive | `D:\@MR Motos\_backup` | Cópia criptografada às 23h (com `dados/painel.db`) e aviso na tela de Saúde |
| Especificações | `D:\@MR Motos\specs\` | Specs 004 a 019 citadas no código e na memória (018: avaliação do atendimento unificada ao jogo; 019: painel SaaS premium) |
| Acesso remoto | Tailscale e Cloudflare Tunnel (`painel.veredus.com.br`) | Nunca porta aberta no roteador |

## 10. Onde mexer para…

| Mudar | Arquivo |
|---|---|
| Uma regra da fila, da prioridade ou da venda na tela | `sandbox_painel/operacao.js` (regras puras, testadas em Node) ou a tela: `app.js` (base) e `visao.js`, `fila.js`, `atendimento.js`, `motos.js`, `funil.js`, `leads.js`, `ferramentas.js`, `atender.js`, `celular.js` |
| Um estilo da tela | `sandbox_painel/style.css` (folha única; classe que nenhum `.js`/`.html` usa não fica: `test_css_sem_regra_morta`) |
| Cor, tipo, raio, sombra, curva ou duração | Os tokens da camada 1 de `sandbox_painel/style.css` (nunca valor solto; o tema claro só troca tokens) |
| Uma tela do gerente (acessos, horário, folgas, redistribuir, Atualizar agora) ou um cartão da Inteligência | `sandbox_painel/gerente.js` (regras de tela em `tests/regras_gerente.js`) e a rota em `servidor.py` |
| Um gesto do celular | `sandbox_painel/gestos.js` (todo gesto clica num botão visível; limiares no topo, testes em `tests/gestos_regras.js`) |
| O aviso com Desfazer | `window.toast` em `sandbox_painel/interface.js` (`mostrarAviso` no `app.js` usa ele) |
| O horário da loja | `gamificacao.py` (`ler_horario_loja`, `validar_dias`) e `/api/horario-loja`; o `01_preprocessar.py` ainda usa o fixo `HORARIO_COMERCIAL` |
| Um número da Inteligência comercial | `inteligencia.py` (formato em `docs/inteligencia_comercial.md`) |
| O que o "Atualizar agora" roda | `vigiar.py` (fila do pedido, `LIMITE_IA_SEM_CONFIRMAR`) e `atualizar.py` (`MRMOTOS_IA_LIMITE`) |
| Um texto, tecla ou botão que o vendedor usa | A tela, o [COMO_USAR.md](../COMO_USAR.md) e o [guia_vendedor.md](guia_vendedor.md), juntos |
| O que a IA lê | `scripts/02_classificar_ia.py` (`SYSTEM_PROMPT`; mudar `VERSAO_PROMPT` reclassifica tudo e é pago) |
| Uma regra calculada para o painel | `scripts/03_analisar_conversas.py` (gera o `data.js`) |
| Quem leva cada ponto da avaliação (R1–R7), o checklist por vendedor, venda e assistência | `avaliacao.py` (puro; o 03 lê e grava, o servidor filtra por papel) |
| Uma régua do jogo (meta, faixas, etapas, dias limpos) | `PADROES` em `gamificacao.py`; na loja, `dados/gamificacao_config.json` (o dono grava) |
| Uma rota da API | `servidor.py` (vale depois de reiniciar) |
| O que entra no backup | `INCLUIR` e `MODULOS_PIPELINE` em `backup.py` |
| O que a carteira e a publicação podem levar | `ARQUIVOS_DO_PAINEL` em `servidor.py` |
