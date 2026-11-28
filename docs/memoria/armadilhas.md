# Armadilhas

O que já quebrou, enganou ou custou caro, e como evitar. Uma entrada por armadilha, com a data em que
foi descoberta.

## ChatGuru e exportações

- **2026-09-22 · Os links de mídia da exportação expiram 10 minutos depois de gerada.** Áudio que não
  foi baixado na hora só volta com nova exportação do mesmo período; reprocessar o CSV antigo não
  renova os links. Por isso `atualizar.py` roda `00_audios.py` primeiro.
- **2026-09-22 · Álbuns de fotos no mesmo segundo só diferem pelo link.** A deduplicação compara o link
  sem a assinatura e só remove repetições entre arquivos diferentes, nunca dentro do mesmo arquivo.
- **2026-09-22 · O ChatGuru exporta enviadas e recebidas em dois arquivos.** O vigia espera até 3
  minutos pela metade que falta. Duas exportações de "recebidas" sem a de "enviadas" não se juntam:
  isso não é bug.
- **2026-11-08 · `detectar_formato` (01) lê só 64 KB, e o corte podia cair no meio de um caractere UTF-8.** A exportação
  virava cp1252, o 00a mandava a metade para `raw/rejeitados` e o 01 parava por "faltam as colunas". Hoje tolera só o fim
  incompleto quando o arquivo continua depois do corte. A vigia carrega o 01 dentro do servidor: lá a correção só vale
  depois de reiniciar.

## Gemini

- **2026-09-22 · A Batch API ignora `response_json_schema`.** Use `response_schema` via
  `types.Schema.from_json_schema`.
- **2026-09-22 · A cota real de tokens em lote é bem menor que a documentada.** O script corta o lote
  pela metade a cada 429.
- **2026-09-23 · Um lote pode ficar horas na fila.** Por isso o dia a dia usa chamadas diretas.
- **2026-09-24 · Créditos esgotados devolvem 402 e não adianta repetir.** Antes, o 402 era repetido 5
  vezes por item: a rodada levava de 30 a 53 minutos e atrapalhava a junção das exportações, o que
  parecia outro defeito. Hoje falha na hora. Toda lista de "erros que não se repetem" deve incluir o 402.
- **2026-11-08 · Mudar `formatar_conversa`, `hash_conversa`, `mascarar_dados_pessoais`, `memoria_conversa`,
  `VERSAO_PROMPT` ou `MODELO_PADRAO` reclassifica a base inteira (pago).** `tests/test_prompt_classificacao.py` guarda o
  carimbo das conversas do sintético: se falhar, não atualize os valores sem o dono decidir pagar. Se mudar
  `tests/sintetico.gerar_conversas`, refaça os valores com o 02 de antes da mudança.
- **2026-11-08 · Um lote do Batch enviado com um texto pode voltar depois de o texto mudar.** Vale a revisão do envio:
  o estado do lote guarda `revisao_prompt`, e lote sem essa chave é "v3".
- **2026-11-08 · "Aguardando confirmação" só segura o lote pago se TODA rodada da vigia passar `MRMOTOS_IA_LIMITE`.**
  A primeira versão só limitava a rodada do pedido: a seguinte, por CSV, mandava o lote. A espera mora em
  `dados/ia_aguardando.json` (o 02 grava ao parar e apaga ao rodar; `vigiar.limite_da_rodada`).

## Classificação e regras de texto

- **2026-11-07 · `metricas.ultimo_autor` conta template como vendedor.** Os "33% de SEM_RESPOSTA_VEND com o vendedor por
  último" eram quase todos template; pelo último autor humano, só 11 de 451 estavam errados. Para regra de gargalo, use
  o último autor humano (`revisao_classificacao.fatos_da_conversa`).
- **2026-11-07 · Mensagem com status Erro não chegou ao cliente.** "sem_atendimento com resposta do vendedor" (4,5%)
  incluía essas; com resposta humana entregue eram 6 de 624.
- **2026-11-08 · Palavra-chave solta casa por substring:** "fica" casava "verificar" e "a loja fica na avenida". Em
  regra de texto, prefira frase ou regex com `\b` e contexto (valor, verbo).

## Windows e processo

- **2026-09-23 · Sob `pythonw` (tarefa agendada) não há console.** Subprocessos precisam receber
  stdout/stderr explicitamente, ou morrem calados no primeiro `print`.
- **Console cp1252.** Emoji ou caractere fora do cp1252 num `print` quebra quando a saída vai para o
  console; use `PYTHONIOENCODING=utf-8` ou `reconfigure`.
- **2026-10-04 · Arquivo aberto trava.** Manter o banco ou os arquivos do Dossiê abertos atrapalha o
  Dossiê; leia rápido e feche. `os.replace` pode falhar com `PermissionError` se outro processo estiver
  lendo o destino.
- **2026-10-05 · Reiniciar o servidor de produção desloga todos** (as sessões ficam na memória).
  Procedimento, só com autorização do dono: `python iniciar_com_windows.py --parar`, esperar a porta
  8080 liberar, `Start-ScheduledTask -TaskName 'MR Motos - Painel'`.
- **2026-10-21 · Python no Windows grava CRLF.** `open(p, 'w')` em modo texto troca cada `\n` por `\r\n`, e o
  repositório é LF (`eol=lf`): o arquivo inteiro aparece como mudado. Ao editar por script, use
  `open(p, 'w', newline='')` ou modo binário; confira com `git ls-files --eol`.
- **2026-10-23 · `imaplib.IMAP4_SSL` (e smtplib, poplib) sem `ssl_context` não confere o certificado.** O padrão
  do Python é um contexto sem verificação. Toda conexão TLS de e-mail passa
  `ssl_context=ssl.create_default_context()` (`vendas_rm.py`, com teste).
- **2026-10-23 · `wsl` chamado pelo Git Bash recebe caminhos convertidos.** `/srv/x` vira `C:/Program Files/Git/srv/x`
  e o comando roda na pasta atual (já criou uma pasta `C:` dentro do projeto). Use `MSYS_NO_PATHCONV=1 wsl ...`
  ou chame pelo PowerShell. A sandbox da auditoria fica na distro `auditoria` (`/opt/audit-tools/README.md`).

## Painel (JavaScript)

- **2026-10-21 · Os scripts do painel dividem o escopo global.** Um `const` com o mesmo nome em dois arquivos
  (`operacao.js` e `app.js`, por exemplo) derruba a página inteira, e cada arquivo testado sozinho passa.
  `test_scripts_do_painel_nao_repetem_nomes` junta os scripts na ordem do `index.html` e confere.
- **2026-11-08 · Uma `function` sobe só dentro do próprio arquivo.** Com o `app.js` dividido por tela (spec 019 H), o que
  roda na carga (`let DIA_DOS_CALCULOS = hojeISO()`, `lerLocal(...)`, `aplicarVendas()`) quebra se a função for para
  uma tela que carrega depois: por isso as datas e o `lerLocal` ficam no `app.js`. O que roda no `DOMContentLoaded`
  pode estar em qualquer arquivo. Teste que recorta função pelo nome lê o texto de todas as telas com
  `tests/fonte_do_painel.js` (em Python, `conftest.fonte_do_painel`), não só o `app.js`.
- **2026-10-21 · Um `display` no CSS vence o atributo `hidden`.** O Kanban (`display: grid`) seguia na tela ao voltar para
  a Lista. O `apple.css` força `[hidden] { display: none !important }`; para mostrar algo, tire o `hidden`, não use CSS.
- **2026-10-22 · O sandbox sintético não lia o retrato do Dossiê da base** (`retrato` devolvia None), então a Movimentação da
  loja só aparecia vazia por causa do defeito acima. Hoje o `servidor_sandbox.py` lê o `estoque_central.json` da base sintética.
- **2026-10-22 · Janela dentro de outro bloco deixava a página inerte.** `abrirDialogo` deixava inerte todo filho do `body`
  que não fosse a janela; o painel lateral (`drawerCampanhaEstoque`) fica dentro do fundo escurecido, que ficava inerte e
  levava o painel junto: página "congelada". Hoje fica inerte só quem não contém a janela (publicado em 22/10).
- **2026-10-26 · A publicação levava `cadencia_retomada.js` velho para a produção.** É dado (o `atualizar.py` regrava o de
  `dashboard/`), mas o script só protegia `data.js` e `mensagens.js`. Hoje está na lista `DADOS`; arquivo de dados novo vai lá também.
- **2026-10-22 · Rodar o pytest de dentro de `sandbox_painel/` cria `.pytest_cache` ali**, e a publicação levava a pasta.
  Hoje o `publicar_painel.py` pula pastas ocultas; rode o pytest da raiz.
- **2026-10-22 · Erro em qualquer `init` do `DOMContentLoaded` derruba os seguintes** (o clique do "Confirmar" sumiu quando o
  `initPaineisRecolhiveis` quebrou com as vistas). Mudou a estrutura do HTML: procure `insertBefore` e seletores com `>`.
- **2026-11-08 · `aplicarVendas` roda depois de `cruzarEstoque` e sobrescreve `c._estoque`.** Regra de estoque × lead
  mudada num lado só faz a moto contar o lead e o lead ficar sem a moto: mexa em `motoServeAoLead` (lead) e
  `cruzarEstoque` (moto) juntas.
- **2026-11-08 · `c.whatsapp` é o número cru do ChatGuru** (sem tirar 55 nem o 9) e pode vir no formato antigo, sem o 9:
  compare telefone sempre por DDD + 8 últimos dígitos.
- **2026-11-08 · Sem vendedor no login não quer dizer gerente.** `gerenteNoPainel` era `!vendedorAtual || ehGerenteAtual`
  e o login de escopo "time" via as ferramentas do gerente. Só o arquivo aberto sem servidor conta como gerente.
- **2026-11-08 · A grade bento (`style.css`) não tem `bento-span-8`:** um cartão com essa classe virava uma coluna estreita
  no celular. O jogo define a classe na própria seção do `apple.css` (`.jogo-grade`).
- **2026-11-09 · Regra de toque (44 px, campo de 16 px) perde para a regra do componente por id ou com mais classes.**
  `.atender-topo .btn-icone` (44 px) perdia para `.atender-nav .btn-tool.btn-icone` e `#atFechar` (30 px); o campo de 16 px
  perdia para `#atObs`. Contagem no CSS não mostra (o tamanho vem de variável): meça na tela (`tests/consertos_smoke.js`).
- **2026-11-09 · `getComputedStyle` devolve `color(srgb r g b / a)` para cor feita com `color-mix`**, com canais de 0 a
  1. Conta de contraste que só lê `rgb(...)` erra o fundo desses botões.

## Testes

- **2026-10-20 · O CI roda Python 3.11; esta máquina, 3.14.** O `http.server` muda entre versões (um pedido
  sem versão HTTP vira resposta HTTP/0.9, sem linha de status, no 3.11). Teste que passa aqui pode falhar
  no CI: confira o comportamento esperado nas duas versões.
- **2026-10-05 · Rode `python -m pytest tests -q --capture=no`.** Sem `tests`, o pytest coleta um
  script da raiz que imprime e sai; sem `--capture=no`, morre com "I/O operation on closed file".
- **2026-10-04 · `MRMOTOS_SEM_IA=1` no ambiente fazia o 02 recusar até os clientes falsos** (5 testes falhavam). Desde
  2026-11-07 a fixture de cliente falso chama `test_classificar.sem_ia_de_verdade(monkeypatch)`, que tira a chave e troca
  `genai.Client` pelo `ClienteFalso`; teste novo com cliente falso faz o mesmo.
- **2026-11-07 · `sys.modules` é compartilhado entre os testes.** O 02 da cópia faz `import operacao_local` e recebia o
  da raiz quando outro teste já tinha carregado o 02 da raiz: gravava no `dados/uso_tokens.jsonl` real. Módulo da raiz
  carregado num teste aponta para a produção; a guarda (`tests/guarda_dados.py`) desvia ou recusa.
- **2026-11-07 · Fixture de sessão (`base_pronta`) roda antes das fixtures autouse de cada teste** e não herda o
  esconderijo das chaves da máquina. Pipeline em fixture de sessão usa `conftest.montar_base_sem_chaves()`.
- **2026-11-08 · Em teste de JS com `vm`, array criado dentro do contexto tem outro protótipo** e não passa no
  `assert.deepStrictEqual` contra array do Node: converta com `Array.from` antes de comparar.
- **2026-11-08 · O Linux do CI não tem a Segoe UI: a fonte lá é mais larga (mede como a Verdana daqui).** A rolagem
  lateral do `test_sandbox_navegador` (1442/1462 px) e o cartão de 324 px vinham disso, não do Chromium (seguiu com o 156
  fixo). Texto que não pode quebrar precisa poder encolher; o teste confere também com letras espaçadas (`comFonteLarga`).
  Para ver aqui (09/11): `$env:NODE_OPTIONS='--require ./tests/fonte_larga.js'` antes do pytest troca a Segoe UI pela
  Verdana nos testes de navegador (um `*{font-family:Verdana!important}` derruba a conferência do apple.css).
- **2026-11-08 · No Linux o `shutil.rmtree` apaga por descritor:** `os.rmdir("dados", dir_fd=fd)`, nome relativo. Quem
  audita caminho (a guarda) tem de juntar o nome à pasta do `dir_fd`, não à pasta atual; no Windows não há `dir_fd`.
- **2026-10-21 · Nesta máquina a bateria passa inteira** com `PYTHONIOENCODING=utf-8` (sem ela, falha o
  teste do backup, console cp1252) e o `playwright` em `node_modules/`. Qualquer falha é de verdade.
- **2026-10-21 · Os scripts de navegador sobem o servidor com `process.env.PYTHON`** (sem ela, `python3`, que não
  existe no Windows): os testes em Python passam `PYTHON=sys.executable`.
- **2026-10-22 · Depois de publicar o sandbox, rode a bateria de novo.** Os testes de `test_painel.py` e
  `test_refino_interface.py` abrem `dashboard/`: rodando só antes da publicação, 4 falhas só apareceram no CI.
  Repetiu em 2026-11-04 (o "Ajustar" do celular escondeu `#oppGrupo` dos smokes). Para pegar antes: monte uma base com
  `sintetico.montar_base`, copie a tela do sandbox para o `dashboard/` dela e rode `painel_smoke.js` e `ux_smoke.js`
  com `PYTHON` definido. Nunca teste gravando no `dashboard/` real.
- **2026-11-08 · `page.hover` num aviso que some sozinho espera 30 s se o aviso sair antes:** o Playwright aguarda o aviso
  parar de entrar (250 ms) e, com duração curta, ele já foi embora. Teste de pausa com o mouse usa 1,5 s ou mais.
- **2026-10-22 · `page.clock` do Playwright esvazia o `performance` da página** (`getEntriesByType` volta vazio). Para
  medir a ordem dos pedidos, use `page.on('request')` no script do teste.
- **2026-10-21 · A base sintética do pytest é uma só para a sessão** (`base_pronta`) e os testes de navegador
  gravam registros nela: quem depende do estado inicial copia a base e apaga `dados/retomadas.json` e afins.
- **2026-10-28 · Com `MRMOTOS_ESTOQUE_FONTE=api` no ambiente (o `setx` da etapa 3), 10 testes do estoque falhavam.**
  Liam o Dossiê de produção (8765) em vez dos dados de teste. Desde 2026-11-01 o `tests/conftest.py` tira essa chave,
  `MRMOTOS_VENDAS_RM_FONTE`, `MRMOTOS_ESTOQUE_HISTORICO_FONTE` e `MRMOTOS_DOSSIE_URL` (`CHAVES_DA_MAQUINA`): a bateria
  passa com as variáveis definidas na máquina. Quem testa a rota define a chave no próprio teste.

## Painel e portas

- **2026-11-09 · `publicar_painel.py --confirmar` pode parar no meio no Windows.** A troca do `.novo` pelo arquivo
  (`os.replace`) falhou no `visao.js` com o painel no ar (provável leitura do servidor no mesmo instante): 5 de 6
  arquivos trocados e um `visao.js.novo` sobrando. Rodar `--confirmar` de novo termina. Atenção: a 2ª rodada guarda
  só o que faltava, então o `--voltar` devolve só esse arquivo; a versão anterior inteira fica na 1ª cópia.

- **2026-10-23 · Servidor HTTP do Python com a fila padrão (5) quebra atrás do Tailscale.** O proxy pede os ~15
  arquivos da página de uma vez, o Windows recusa o excesso e o proxy devolve 502: o painel parava em
  "Carregando os dados" e o pedido nem aparecia no log. `ServidorPainel.request_queue_size = 128`; teste de
  rajada em `test_servidor.py`. Servidor novo (sandbox, Dossiê) precisa do mesmo cuidado.

- **2026-10-19 · O servidor do painel serve tudo o que está na pasta de estáticos.** O sandbox guardava
  cópias de logins e vendas em `sandbox_painel/_dados_teste/`, e elas abriam pela URL. Hoje o
  `servidor_sandbox.py` recusa caminhos com `_`; não guarde dados em pasta servida sem um bloqueio assim.
- **A porta 8765 é do painel do Dossiê.** Para testar o painel, use `painel-servidor-teste` (porta
  8766, dados reais, sem senha, sem vigia), aberto por `localhost` ou `127.0.0.1`: com outro nome
  ele responde 403. O antigo preview "dashboard" (http.server na 8765, sem senha, em todas as
  interfaces) saiu do `.claude/launch.json` em 2026-10-16.
- **2026-10-16 · Busca em `dashboard/*.js` pega também `data.js` e `mensagens.js`** (dados pessoais).
  Nomeie os arquivos de código (`app.js`, `estoque.js`...) ou exclua os dois da busca.
- **2026-10-16 · Mascaramento novo de dado pessoal vai em `anonimizar_payload`** (`operacao_local.py`,
  só no envio ao Gemini), não no `mascarar_dados_pessoais` do 02: o texto do 02 forma o hash do cache,
  e mudá-lo reclassifica as conversas afetadas (IA paga).
- **2026-10-16 · Arquivo novo em `dashboard/` precisa entrar em `ARQUIVOS_DO_PAINEL`** (`servidor.py`),
  senão o login de carteira recebe 404 nele. O teste confere a lista com o que está no git.
- **2026-10-16 · Tudo o que é salvo em `dashboard/` fica acessível em produção** para quem tem login,
  inclusive páginas de teste e protótipos. Rascunho de interface fica fora dessa pasta, ou é apagado
  ao terminar.

## Estoque

- **2026-10-04 · A listagem do site passa por cache (LiteSpeed).** O `00b_estoque.py` força a
  renovação; sem isso, apareciam menos anúncios.
- **2026-09-24 · Alguns links da listagem dão 404 no próprio site.** Não é defeito do scraper; ele
  tenta de novo nas próximas leituras.
- **2026-09-24 · A data de publicação do site vem em UTC.** Converta para o horário de Brasília (UTC-3).

## Backup

- **2026-10-18 · Módulo novo da raiz importado pelo 01 ou pelo 03 entra em `MODULOS_PIPELINE`**
  (`backup.py`). Sem isso o teste de restauração quebra e o painel mostra "backup falhou" mesmo com o
  `.7z` criado (aconteceu com `vendas_rm.py`). `tests/test_backup_modulos.py` cobra.
- **2026-11-08 · O `INCLUIR` do `backup.py` não leva 6 módulos da raiz que o `servidor.py` importa:** o `.7z` sozinho
  não sobe o painel. Detalhe em `docs/proposta_reorganizacao.md`.

## Trabalho sem commit

- **2026-10-16 · Trabalho sem commit some.** Os ajustes de 14 e 15/10 (Financiamento negado,
  filtros da fila, regra de gerente) ficaram só na pasta, sem commit e sem registro aqui. Um agente os
  atribuiu ao Codex por suposição e descartou tudo junto com um teste que o dono não quis. Foram
  recuperados de um patch guardado antes do descarte e do registro da sessão. Ao concluir um pedido,
  faça o commit (ou anote em `em_andamento.md`) e registre aqui as decisões novas.
- **Antes de descartar alterações, descubra de quem são.** Os registros das sessões ficam em
  `~/.claude/projects/D---MR-Motos-AI-ChatGuru-Analise/*.jsonl`; os pedidos do dono e as edições
  feitas aparecem lá. Na dúvida, pergunte, e guarde um patch (`git diff > arquivo.patch`) fora do git
  antes de qualquer `git restore`.
- **Um pedido pode depender de código mais antigo que também não tinha commit.** Em 15/10, o campo
  "Responsável atual" usava uma regra de gerente no servidor que nunca tinha sido commitada.
  Restaurar só a edição mais recente não basta: confira o que ela pressupõe.
- **Mudança em Python só vale depois de reiniciar o servidor.** Em 14/10 o servidor estava ligado
  desde antes do botão "Financiamento negado"; a tela mostrava o botão, mas o servidor recusava o
  registro. Depois de mexer em Python, peça ao dono para reiniciar.
- **2026-11-01 · …mas os scripts que a vigia roda em subprocesso valem na próxima rodada, sem reiniciar.**
  `atualizar.py` (o `main`), `scripts/00_audios`, `01`, `02`, `03` e `00s` são abertos de novo a cada rodada: salvar
  um deles já muda a produção. Esperam o reinício só os módulos importados pelo `servidor.py` (`vigiar.py`, o `00a`
  dentro da vigia, `estoque_central`, `vendas_rm`, `acesso_cloudflare`…). Mudança nesses scripts precisa deixar o
  caminho padrão igual ao de antes (teste).
- **2026-11-01 · Chave lida do registro do Windows muda o resultado dos testes.** `atualizar.variavel` lê o registro
  antes do ambiente (setx vale sem reiniciar); o `tests/conftest.py` liga `MRMOTOS_SEM_REGISTRO=1` e tira as chaves de
  `CHAVES_DA_MAQUINA` do ambiente e do `winreg.QueryValueEx` do processo do pytest. Chave nova lida do registro entra
  nessa lista, e o leitor dela respeita `MRMOTOS_SEM_REGISTRO` (os subprocessos dos testes só têm essa proteção).

## Git e worktrees

- **2026-11-07 · Worktree criado por ferramenta de agentes nasce da `main`, 135 commits atrás:** troque para
  `redesign/painel-saas` (`git checkout -B <branch> redesign/painel-saas`) antes de trabalhar.
- **2026-11-08 · Em worktree com junção `node_modules`, apague a junção com `cmd /c rmdir` antes de `git worktree
  remove`**, para não arriscar o `node_modules` da produção.

## Vendas do RevendaMais

- **2026-11-08 · `venda_rm` tem de existir antes do laço da análise no 03** (a revisão da classificação lê
  `conv['venda_rm']` dentro dele). Um teste confere a ordem no `main()`.
- **2026-11-08 · `scripts/ligar_vendas_rm.py --sem-email` apagava as ligações pelo nome** (só se refazem com o nome do
  e-mail). Hoje elas são mantidas do `vendas_ligadas.json` anterior.
- **2026-11-08 · O `compra_rm` do telefone mantém o formato antigo** {data, vendedor, veiculo, ano, pos_venda} (o
  `test_pipeline` confere as chaves). Só nome e revisado levam `metodo` e `confianca` no `compra_rm`.

## Jogo do atendimento

- **2026-11-08 · Na base real, cerca de 73% das primeiras respostas são saudações ou textos colados iguais** e contam
  como vazias: o "no prazo" com conteúdo dá 19–34% por semana, abaixo dos 37% medidos sem o filtro. Calibre na semana
  zero (`scripts/calibrar_gamificacao.py`) antes do piloto.
- **2026-11-08 · O "37%" da spec antiga media outra coisa:** qualquer 1ª mensagem humana ("oi, um momento" vale), por
  conversa, só WhatsApp. Com a régua do jogo (lead novo, resposta com conteúdo) a mesma janela dá 27%. Não use o 37% como
  base de nada do jogo.
- **2026-11-08 · Cliente esquecido recontado todo dia punia o volume:** a mesma espera aparecia em média em 4,5 dias, e os
  2 vendedores com mais conversas teriam 0 dia limpo com qualquer tolerância de 0 a 3. A v1.1 conta cada um uma vez
  (`esquecido_uma_vez`); se voltar a recontar, não ligue os dias limpos.
- **2026-11-08 · Inativo fora da escala ganhava acertos e nunca falta** (aparecia com 100%), e o app do Instagram sem
  nome entrava como pessoa. Os dois vão para `fora` (R4): o acerto fica só no time e a falta vira "time".
- **2026-11-08 · O `data.js` guarda o roteiro como 1/0/null e o jogo esperava "sim"/"nao":** o próximo passo e o desafio
  "Próximo passo" ficavam sempre vazios. Leia o roteiro por `gamificacao.roteiro_normal`, que aceita os dois.
- **2026-11-08 · Respostas do Instagram quase não chegam:** 70% dos leads do Instagram (desde 28/10) estavam sem resposta
  registrada, e o no prazo do time caía de 36% (WhatsApp) para 25%. É captura, não desempenho: meça só o WhatsApp
  (`medir_instagram: false`) até conferir.

## Avaliação do atendimento

- **2026-11-08 · O 03 põe o bloco `avaliacao` no `data.js` na primeira rodada da vigia depois de o código chegar à pasta
  da produção (o 03 roda em subprocesso, sem reinício).** O `servidor.py` antigo não conhece o bloco e o entregaria
  inteiro, com os números e eventos dos colegas, à carteira e à equipe. Junte o código e reinicie o servidor no mesmo
  momento, antes da rodada seguinte (com o dono).
- **2026-11-08 · Campo novo da IA tem de ser opcional no `validar()` do 02.** Classificação antiga sem
  `roteiro_por_vendedor` não pode virar "inválida": seria reclassificada (pago). Valide o campo só quando vier e descarte
  vendedor que não é autor na conversa.
- **2026-11-08 · O mesmo vendedor tem nomes diferentes em cada sistema** (ChatGuru com cargo ou apelido, RevendaMais com
  nome completo, SellFlux com outro). Nunca compare nome cru: use `avaliacao.nome_canonico` e o mapa
  `dados/vendedores_nomes.json`. Antes, o vendedor da venda do RevendaMais criava "pessoas" sem atividade no jogo.
- **2026-11-08 · Endereço da loja não é convite para visita, "chave reserva" não é reserva e follow-up de 1 dia útil não
  pegava nada** (na amostra conferida). A regra de evidência usa 2 h úteis de silêncio do cliente para o follow-up.
  Mexeu numa regex de `EVIDENCIAS`? Confira contra a amostra antes (meta: 85% de acerto).
- **2026-11-08 · Rotas novas e filtro novo do servidor só valem depois de reiniciar** (contestação dá erro e a carteira
  recebe tudo até lá). Reiniciar desloga todos: combine com o dono.
- **2026-11-08 · Semana congelada não se refaz: rodada em que o jogo falhou não fecha semana** nem regrava
  `dados/avaliacao_estado.json` (o 03 avisa no log). Antes, a semana ficava para sempre sem respostas e esquecidos.
- **2026-11-08 · O `em` de `dados/ajustes_leads.json` muda a cada correção** (prioridade, funil). Para saber desde quando
  vale a transferência, use `responsavel_em` (`gamificacao.inicio_transferencia`).
- **2026-11-08 · Transferência não regrava a conferência do ajuste** (`total_msgs`, `ultima_msg_iso`, `por`, `em`):
  Assumir e Redistribuir faziam isso e a correção desatualizada voltava a valer. Quem transferiu: `responsavel_por`.
- **2026-11-08 · "Atualizar agora" aceito com a vigia em `aguardando_trava` ficava preso na fila** (a vigia daquele
  servidor espera outra cópia liberar a pasta e não atende). Só `monitorando` e `processando` aceitam o pedido.
- **2026-11-08 · Campo opcional da IA ausente ou parcial não pode forçar envio completo para sempre.** O 02 relê o
  histórico inteiro só para classificação de antes da v3.2; prove com `02 --estimar` numa cópia (mesmos pendentes).
- **2026-11-08 · Equipe sem ser gerente recebe as conversas da loja: o que é de cada pessoa sai também de dentro
  delas** (`roteiro_por_vendedor`, `venda_credito`: `servidor.conversa_da_carteira`), não só dos blocos de avaliação e jogo.

## Modelos com o gabarito de vendas

- **2026-10-19 · A classificação da IA não serve para teste de volta no tempo.** Ela é uma foto de hoje,
  tirada depois da compra (quem comprou já está em "fechamento"); usá-la num teste vaza o resultado e infla
  a nota. `scripts/chance_compra.py` mede só o que dá para ver nas mensagens até cada data de corte.
- **Gabarito pequeno engana.** Com ~25 compras por teste, um comprador a mais muda a conclusão; avalie
  somando vários cortes e só mude a fila com a regra do roteiro (60+ compradores).

## Revisões feitas por IA

- **2026-10-16 · Revisões automáticas erram números de linha, inflam a gravidade e trazem achados
  falsos.** Numa revisão de 8 agentes, um achado era falso (formato de data do Dossiê) e vários
  números de linha apontavam para outro trecho. Confira cada achado no código antes de corrigir.

## SellFlux

- **2026-10-22 · O Cloudflare do SellFlux (app.vertachat.com) bloqueia o `urllib` do Python com o
  erro 1010 (403).** Com o mesmo token, o `curl` passa. Um script que chame a API precisa usar `curl`
  ou definir um User-Agent próprio. O 403 não é problema de token.
- **2026-10-22 · No CRM, toda escrita e o `crmBoardList` exigem `acting_user_id` = o `user_id` dono
  da chave.** Com outro id da equipe, a resposta é "sem permissão".
- **2026-10-29 · Resposta dada pelo app do Instagram não sai na leitura das conversas.** A tela do SellFlux mostra,
  o canal conta como enviada, mas `chatMessages` (qualquer filtro), `aiAgentsAttendanceMessages`,
  `leadActivityDigest` e os `GET` da REST (`apis.sellflux.app/api/v1/contact/...`) só trazem as do cliente:
  o lead parece "sem retorno". Mensagem sem tipo nem campo de mídia (foto vem como link no texto) e texto cortado
  em 500 caracteres. Detalhe em `D:\@MR Motos\specs\010-sellflux-leitura\spec.md`.
- **2026-11-07 · Por isso, no Instagram (`sf_`) a falta de resposta do vendedor não prova nada:** o que a equipe digita
  no app só chega pelo ig-intel (`MRMOTOS_ZERNIO_RESPOSTAS`). A revisão da classificação não aplica regras de ausência lá.
- **2026-10-29 · Chave trocada com `setx` não chega aos processos já abertos.** O ambiente guarda o valor de quando
  o processo abriu: a chave nova do SellFlux estava no registro e o processo ainda mandava a antiga ("Chave não
  encontrada"). O `00s_sellflux.py` lê primeiro o registro do usuário. Colar com Ctrl+V no `Read-Host -AsSecureString`
  grava um caractere de controle, não a chave: grave pela área de transferência (`Get-Clipboard`).
- **2026-11-01 · Link de mídia vindo de cliente virava caminho de arquivo.** O filtro de host aceitava
  `xcdninstagram.com` e o nome do arquivo saía do link (barra invertida gravava fora de `dados/audios`). Agora
  `midia_segura.py` confere host (lista exata, conferida nos CSVs), nome, pasta, tamanho, tipo e redirecionamento, e
  as etapas rodam com `python -P`. Script novo em `scripts/` que importe vizinho: carregue pelo caminho (importlib).
