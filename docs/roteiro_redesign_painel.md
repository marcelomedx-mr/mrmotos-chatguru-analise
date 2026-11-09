# Roteiro do redesign do painel (sandbox_painel → padrão SaaS premium)

Avaliação feita em 2026-10-19 sobre `sandbox_painel/` servido por `servidor_sandbox.py` (porta 8767),
nas abas Visão Geral, Oportunidades (lista e Kanban) e Atendimento, em 1440×900, no celular
(375×812) e nos temas claro e escuro. Nenhum arquivo do sandbox foi alterado na avaliação.

Para quem vai executar (Antigravity ou outro agente): leia antes `AGENTS.md` e `docs/memoria/`.
As decisões de 2026-10-17 em `decisoes.md` (meta sem percentual inventado, números só na faixa de
indicadores, vendas do RevendaMais e do time lado a lado com a fonte no rótulo, Kanban com as mesmas
regras da lista, tema seguindo o sistema) continuam valendo; este roteiro não as desfaz.

## Quadro em 08/11/2026 (spec 019)

Conferido no código da `time/saas-base3` (a34b790), que junta as frentes A a G da spec 019
(`D:\@MR Motos\specs\019-painel-saas-premium\spec.md`) sobre a produção (`redesign/painel-saas`, 51f5387). **Ainda não
está no ar**: o coordenador junta, roda a bateria e publica com o servidor parado (passo a passo em
`memoria/em_andamento.md`). Fontes do quadro: este roteiro (19/10), o relatório de usabilidade de 04/11
(`D:\Downloads\relatorio_usabilidade_painel_mrmotos.md`, duas baterias, 91 achados) e a bateria de testes automáticos.

### Spec 019, por frente

| Frente | Situação |
|---|---|
| A · Números | Feita. "% até 15 min" em minutos úteis, uma conta só para velocímetro, cartão e placar (`respostaRapidaUtil`); vendas do mês pela data da venda em todo o painel (`vendasPelaData`, `vendasDoMes`) |
| B · Design system | Feita em boa parte. Uma folha só (`style.css`; `apple.css` vazio até sair das referências), tokens com índice no topo, fonte mínima de 12 px, 4 raios e a cápsula, 2 sombras, tema claro só por tokens, `!important` só em utilitários, curvas e durações das skills do Emil, `:hover` só com mouse, movimento reduzido sem deslocamento, contraste alto (`tests/test_design_system.py`). Falta juntar cada componente num lugar só: as camadas 3 e 4 ainda seguem a ordem em que o painel cresceu |
| C · Acabamento | Feita. Esqueleto depois de 300 ms, vazio com ação, aviso com Desfazer (no lugar de `mostrarAviso` e do `confirm()` do que dá para desfazer), Ctrl+K com comandos, J/K/Enter/R na fila, gráfico semanal em dois, sem ranking, Ligar (`tel:`), sem emoji nem `alert()` na tela |
| D · Celular | Feita. Hoje com a "Fila de hoje" em destaque, Por dia, Atender em passos com Travei e problemas comuns, motos da ficha lado a lado, Estoque no celular, gestos com botão equivalente. O card da fila que revela ações está pronto e desligado (`Gestos.chaves.cardDaFila`) |
| E · Autonomia do gerente | Feita. Desligar e religar login, Atualizar agora, horário da loja (vale da próxima segunda), Sem dono com Assumir, Redistribuir com prévia, folgas pela tela |
| F · Segurança e LGPD | Feita. Leitura auditada sem dado pessoal, login sem vendedor só com os números do time, `Server` sem versão, pedido de outro site recusado também no login |
| G · Inteligência comercial | Feita. 6 cartões do gerente, "Hoje às 8h", "Voltar a chamar", motivo da perda com código, mensagem copiada medida, custo da IA por venda (`docs/inteligencia_comercial.md`) |
| H · Código | Em andamento em outra branch (`time/saas-dividir`): dividir o `app.js` (8.564 linhas) por tela, depois das frentes de tela |
| I · Documentos | Esta rodada: este quadro, `COMO_USAR.md` conferido contra a tela, `docs/guia_vendedor.md` (uma página), `MAPA.md` e a memória |

### Roteiro de 19/10, passo a passo

| Passo | Situação |
|---|---|
| 0 · Proteger o trabalho | Feito (19/10); o sandbox deixou de copiar logins e dados reais em 08/11 |
| 1 · Fundação visual | Feito em boa parte na 019 B. Falta: componentes num lugar só e o `.cmd-card` no padrão do indicador (ainda 19 regras próprias) |
| 2 · Estrutura (shell) | Feito (19/10): menu lateral recolhível, barra superior, filtros num botão, conexão discreta; no celular, barra de baixo |
| 3 · Uma definição por número | Feito: "Fila de hoje" e "Quentes" (19/10); vendas e "% até 15 min" (019 A) |
| 4 · Visão Geral em uma tela | Feito em parte: Hoje, Análises e Inteligência viraram vistas; gráfico semanal em dois (019 C). Altura da página não medida nesta rodada |
| 5 · Fila com um só nível de filtro | Feito: atalhos com contagem como filtro principal, prioridade e janela recolhidas, J/K/Enter/R. Kanban fica só leitura (decisão do dono, 08/11) |
| 6 · Acabamento | Feito em boa parte (019 B e C). Falta: tabelas largas com coluna fixa (não conferido) |
| 7 · Desempenho e código | Buscas duplicadas: feito (19/10). Dividir o `app.js`: frente H, em andamento. Dados por aba sob demanda: aberto |
| 8 · Abas restantes | Feito (19/10) |
| 9 · Levar para a produção | Publicado em 19/10 e a cada rodada (a última, a 018, em 08/11 às 16:20). A 019 espera a junção |

### Relatório de usabilidade de 04/11: achados críticos e importantes

| Achado | Situação |
|---|---|
| FS1-001 e FS4-001 · lead sem vendedor invisível para a carteira | Feito (019 E): fila "Sem dono" com Assumir (lead novo, dos últimos 7 dias, sem resposta do time). Lead antigo sem dono fica com o gerente; a resposta dada pelo app do Instagram continua sem chegar (limite do SellFlux) |
| FS10-001 · desligar o vendedor não tirava o login | Feito (019 E): Desligar e Religar em Gestão › Acessos; ao desligar o vendedor, o aviso oferece "Desligar o login" |
| FS1-002 · carteira de quem saiu | Feito (019 E): Redistribuir com prévia |
| FS2-002 e F02-002 · venda de R$ 33 | Feito antes da 019 (publicação do sandbox) |
| FS2-001 e F02-001 · sessão terminada parecia queda de rede | Feito antes da 019 |
| F10-001 · Atender travado depois de a rede voltar | Feito em 04/11: a gravação confere a conexão na hora (`conferirConexaoAgora`) |
| F10-002 · erro do Atender fora da tela no celular | Feito em 04/11: o aviso rola até ficar à vista |
| F10-003 · sessão caía com 8 h exatas | Feito em 04/11: renova com o uso |
| F09-001 · tela de login sem estilo | Feito: as folhas de estilo saem antes do login (`ARQUIVOS_PUBLICOS`) |
| FS3-001 · código MR fora da busca do estoque | Feito em 04/11 |
| FS5-001 · leitura que falha mostrava zero | Feito em 04/11: "não consegui consultar às HH:MM" e sem visitas quando a leitura falha |
| FS12-001 · placa no texto escrito pela IA | Feito em 04/11 (`sem_placa` no 03) |
| F17-001 · `data.js` sem cache por carteira | Feito antes da 019 (cache do recorte) |
| FS7-003 · lista vazia sem ação | Feito (019 C) |
| FS8-001 · Ctrl+K só achava cliente | Feito (019 C) |
| FS9-002 · perda sem motivo | Feito (019 G): motivo com código e volta por motivo |
| FS10-004 · "Rode o atualizar.py" na tela | Feito (019 E): Atualizar agora; a tela não manda mais rodar script |
| F15-001 · registro sem IP | Feito em parte (019 F): login certo e errado gravam o IP |
| F18-001 · COMO_USAR com as teclas erradas | Feito: o `COMO_USAR.md` foi conferido contra a tela nesta rodada |
| FS8-003 · Kanban parado | Decisão do dono (019): fica só leitura no computador |
| FS8-004 · `app.js` monolítico | Frente H, em andamento |
| FS10-002 · tela de usuários | Em parte: desligar e religar pela tela; convite, senha esquecida, gerente, escopo e vínculo seguem no terminal |
| FS10-003 · apelidos entre sistemas | Aberto: `dados/vendedores_alias.json` e `dados/vendedores_nomes.json` editados à mão |
| FS9-001 · metade dos leads sem origem | Aberto: depende dos links por canal (`COMO_USAR.md`, "Origem dos leads") |
| FS11-001 · fuso em UTC | Aberto: só pesa se o servidor sair do computador da loja |
| F18-002 · nenhuma ajuda dentro do painel | Aberto: o guia do vendedor existe; falta um botão "Ajuda" na tela que o abra |

Melhorias do relatório também feitas na 019: esqueleto (FS7-004), `alert()` das metas (FS7-006), atalhos da fila
(FS8-002), cópia da mensagem medida (FS9-003), custo da IA por venda (FS9-004; o selo "negócio travado" segue aberto),
horário da loja pela tela (FS10-005; moto parada e limites seguem no código), Origin no login (FS12-002), símbolos como
ícone (FS7-007) e regras soltas do tema claro (FS7-001).

### Bateria de testes automáticos

Rodada inteira na `time/saas-docs` (código igual ao da `time/saas-base3`), em 08/11, com `MRMOTOS_SEM_IA=1`:
**1.219 passaram, 1 pulado, 3 "xpassed" e 12 subtestes**, sem falha (15 min nesta máquina, com o painel no ar). Entraram
na 019 os testes de cada frente: `test_design_system*.py`, `test_acabamento_navegador_019.py`, `test_celular_*.py`,
`test_gerente_*_019.py`, `test_autonomia_gerente_019.py`, `test_atualizar_agora_019.py`, `test_horario_loja_019.py`,
`test_sem_dono_redistribuir_019.py`, `test_lgpd_servidor_019.py`, `test_inteligencia*.py` e os scripts Node
(`acabamento_smoke.js`, `celular_smoke.js`, `gerente_smoke.js`, `design_smoke.js`, `gestos_regras.js`, `regras_gerente.js`).
A bateria de usabilidade (as 31 frentes do relatório) não foi refeita; refazê-la depois de publicar a 019 mede o ganho.

### O que segue aberto

1. **Publicar a 019** (coordenador, com o servidor parado; passo a passo em `memoria/em_andamento.md`).
2. **Decisões do dono:** ligar o card da fila com gesto; confirmar as voltas por motivo e o orçamento da IA
   (R$ 100/mês, sugestões aplicadas); tirar ou não o "Principal: <vendedor>" do sinal "Perdas por falta de retorno da
   loja" (resto de ranking).
3. **Técnico:** o `01_preprocessar.py` ainda usa o horário fixo (o tempo de 1ª resposta não segue o horário editado);
   `mensagens_copiadas.jsonl` fora da exclusão por titular (`scripts/lgpd_comum.py`); CSS com cada componente num lugar
   só e o `.cmd-card`; `app.js` por tela (frente H); dados por aba sob demanda; botão "Ajuda" com o guia do vendedor;
   tela de usuários completa e apelidos; lembrar a vista do card do Time e a página dos paginadores (item 15 abaixo);
   selo "negócio travado"; fuso horário fixo se o servidor sair da loja.

## Progresso

**2026-10-19 (Claude, passos 0 a 2, branch `redesign/painel-saas`)**

- Passo 0: sandbox versionado (as pastas `sandbox_painel/_*/` continuam fora do git). Novo modo
  `python servidor_sandbox.py --sintetico sandbox_painel/_base_sintetica` (preview `sandbox-sintetico`,
  porta 8768), com base gerada por `tests/sintetico.py`. O sandbox deixou de servir por HTTP as pastas
  com `_` (antes `/_dados_teste/painel_usuarios.json` abria pela URL). Teste em `tests/test_servidor_sandbox.py`.
- Passo 1: escala de fonte (12 a 32 px, 8 degraus) e de raio (6, 10, 16 px e pílula) aplicada em todo o
  `style.css`. Ícones SVG num sprite (`index.html`, função `ic()` em `interface.js`) no lugar dos emojis
  de interface. Em texto puro, atributo, `<option>` e na mensagem de simulação para o WhatsApp do cliente
  o emoji saiu ou ficou. Cartão de indicador (KPI) virou um componente único, sem as faixas decorativas.
- Passo 2: menu lateral recolhível (gaveta no celular), barra superior com título da tela, período,
  "Filtros" em painel, conexão, Buscar, Atender e tema. Origem dos dados e recorte aplicado ficam numa
  linha acima do conteúdo.

Medidas na base sintética, 1440×900, antes → depois:

| Medida | Antes | Depois |
|---|---|---|
| Tamanhos de fonte na Visão Geral | 25 (mínimo 8,75 px) | 9 (mínimo 12 px) |
| Tamanhos de fonte nas outras abas | 7 a 19 | 4 a 6 |
| Raios distintos na Visão Geral | 11 | 4 |
| Moldura antes do 1º cartão (desktop) | 300 px | 139 px |
| Moldura antes do 1º cartão (celular 375 px) | ~460 px | 235 px |
| Emojis como ícone na tela | 45 | 0 (sobra o ✔ de texto) |

Falta dos passos 1 e 2: juntar os três blocos de "tema claro" nos componentes e passar os cartões
`.cmd-card` (Command Deck) para o mesmo padrão do componente de indicador.

**2026-10-19, depois (pedidos do dono):** modo atendimento refeito (esqueleto fixo, ordem Resumo → Últimas
mensagens → Mensagem sugerida → Contexto → "O que aconteceu?", texto 14/12 px); Histórico da IA desligado;
menu lateral recolhido que abre ao parar o mouse e fecha ao escolher a tela; filtro "Este mês" (compara com o
mesmo trecho do mês anterior); card de vendas seguindo o período; Canais só com o gráfico (valores no centro);
paginação em Objeções e Pontos de atenção; Ranking e Placar num card só.

## Revisão geral de 2026-10-19 — o que ainda dá para melhorar

Medido com os dados reais no sandbox (8767), 1280×800, todas as abas abertas.

**Prioridade alta (problema de verdade)**

1. **[Resolvido em 2026-10-19: tabelas paginadas, a aba caiu para 1,8 mil elementos.] Aba Motos desenha 22,9 mil elementos.** A tabela de captação tem 1.149 linhas (16,9 mil elementos) e a de
   modelos 257, todas na página, dentro de caixas com rolagem. Em computador fraco da loja isso trava. Paginar
   (25 por página) ou mostrar as 50 primeiras com busca.
2. **[Resolvido em 2026-10-19: tests/test_regras_painel.py.] Os testes de regra do painel não rodam no CI.** `tests/regras_painel_v2.js` só roda à mão; nenhum teste do
   pytest nem o `.github/workflows/testes.yml` o chama. Um teste em pytest que execute `node tests/regras_painel_v2.js`
   resolve.
3. **[Resolvido em 2026-10-19: "Fila de hoje" e "Quentes", ver conceitos.md.] Um número por nome (passo 3 do roteiro).** A fila ainda aparece como 166 (selo do menu, só quentes), 252
   (Atender, Oportunidades) e 332 (Tarefas do dia). Precisa da decisão do dono sobre o que cada um conta.
4. **[Resolvido em 2026-10-19: uma chamada de cada ao abrir.] Chamadas repetidas ao abrir.** retomadas, vendas, metas, vendedores, ajustes e estoque vão duas vezes ao
   servidor no carregamento.
5. **Ordem para levar à produção.** A branch `redesign/painel-saas` saiu de `codex/analise-incremental`, que tem
   commits ainda fora da `main`. Juntar primeiro essa base, depois o redesign.
6. **LGPD (resolvido em 2026-11-08):** o sandbox não copia mais logins nem segredos (usa `usuarios_teste.json`, criado
   a cada início) e apaga `_dados_teste/` ao iniciar e ao sair; derrubado à força, `python servidor_sandbox.py --limpar`.

**Prioridade média (consistência visual)**

7. **[Resolvido em 2026-10-19: Funil, Explorar Leads, Estoque e Motos no padrão novo.] Telas que ainda não passaram pelo redesign:** Funil & Gargalos, Explorar Leads (8 filtros em selects soltos,
   tabela de 50 linhas), Estoque (cartões de moto) e Motos. Aplicar os componentes já prontos (indicador, card,
   tabela, paginador) e o mesmo cabeçalho de card.
8. **[Em aberto em 2026-11-08: segue com 19 regras próprias em `style.css`; entra na arrumação das camadas 3 e 4.]
   Command Deck (`.cmd-card`)** das abas ainda tem estilo próprio; passar para o componente de indicador.
9. **[Resolvido em 2026-11-08, spec 019 B: o tema claro só troca tokens (`tests/test_design_system.py`).] Tema claro
   em 103 regras soltas** (`:root[data-theme="light"] ...`). Trocar por tokens de superfície e texto
   nos componentes, para o tema claro sair de graça.
10. **[Em parte em 2026-11-08: fonte mínima de 12 px pelos tokens (spec 019 B); os dois tamanhos de botão não foram
    conferidos.] Campos de formulário e botões** ainda em 12, 13, 13,33 e 14 px. Regra base `font: inherit` e dois
    tamanhos de botão (pequeno 12 px, normal 14 px).
11. **[Resolvido em 2026-11-08, spec 019 C: nenhum emoji como ícone na tela.] Restos de emoji:** ↩️ nas devoluções, ▶
    em "Atender esta fila", ✔ em textos. Trocar pelos ícones do sprite.

**Experiência (padrão SaaS premium)**

12. **[Resolvido em 2026-11-08, spec 019 C: esqueleto depois de 300 ms e vazio com ação.] Carregamento e vazio:**
    esqueleto no lugar de "—" enquanto carrega, e estado vazio com ação ("Nenhum cliente neste filtro — limpar filtros").
13. **[Resolvido em 2026-11-08, spec 019 C.] Paleta de comandos:** o Ctrl+K hoje só busca cliente. Acrescentar ações
    ("ir para Estoque", "Este mês", "Atender fila", "Tema escuro") e atalhos de teclado para as telas.
14. **[Resolvido em 2026-11-04 (botão fixo "O que aconteceu?") e 2026-11-08 (Atender em passos, spec 019 D).] Modo
    atendimento no celular:** o "O que aconteceu?" fica no fim; um botão fixo "Registrar" no rodapé leva direto a ele.
15. **[Em aberto em 2026-11-08: aba, filtros, menu e painéis recolhidos são lembrados; a vista do card do Time
    (Avaliação, Placar, Metas) e a página dos paginadores, não.] Lembrar escolhas:** vista do card Ranking/Placar e
    página dos paginadores, como já é feito com a aba e os filtros.

**Código**

16. **[Em andamento em 2026-11-08, spec 019 H: `app.js` com 8.564 linhas; `style.css` com 7.506, numa folha só.]**
    `app.js` com 6.984 linhas (produção: 4.556) e `style.css` com 5.668 (produção: 2.510). Dividir o JS por tela
    (passo 7) e, depois da migração, apagar as regras de CSS que nenhuma tela usa.

## Situação atual (avaliação de 2026-10-19, antes dos passos 0 a 2)

**O que já está bom e deve ser mantido**

- As regras de negócio da Fase 2 têm teste puro (`node tests/regras_painel_v2.js sandbox_painel/operacao.js`)
  e passam.
- Tarefas antes de indicadores: o Command Deck (vendas, tarefas do dia, SLA, pulso do estoque) e os
  cartões "O que os dados estão dizendo" levam a uma ação.
- Tema claro e escuro funcionam; no celular não há rolagem horizontal; há cuidados de acessibilidade
  (alvos de 24 px, texto alternativo dos gráficos, `aria-live`).
- A fila tem bom conteúdo por linha: prioridade, situação, janela de 24 h do WhatsApp, próximo passo.
- Carregamento em ~0,6 s nesta máquina.

**O que separa o painel de um SaaS premium**

| # | Problema | Evidência medida |
|---|----------|------------------|
| 1 | Sem sistema tipográfico | 26 tamanhos de fonte diferentes só na Visão Geral, incluindo 8 px e 8,75 px. Os tokens `--fs-*` existem em `style.css`, mas só 10 de ~305 declarações de `font-size` os usam. |
| 2 | Formas e ícones sem padrão | 11 raios de borda diferentes; ícones SVG nas abas convivem com emojis em 14 botões e nos cartões de indicador. |
| 3 | CSS em camadas de remendo | `style.css` com 5.609 linhas (o de produção tem 2.510), três blocos separados de "Adaptações do tema claro" e regras do mesmo componente espalhadas (o cartão de indicador tinha 8 camadas). Correção de 2026-10-19: os 241 `style=` inline são quase todos dinâmicos (largura de barra, cor do mapa de calor) e os `!important` são de utilitários (texto só para leitor de tela, movimento reduzido); não são problema. |
| 4 | Mesmo conceito, números diferentes na tela | Para "fila", aparecem ao mesmo tempo 166 (selo da aba), 252 (botão Atender, "Hoje", "oportunidades"), 341 (cartão Tarefas) e 342 (plantão fora do horário). Podem ter definições distintas, mas o usuário lê como a mesma coisa. |
| 5 | Muita moldura antes do conteúdo | Cabeçalho + faixa de conexão + abas + 7 filtros ocupam ~230 px no desktop e ~460 px no celular antes do primeiro cartão. |
| 6 | Visão Geral longa e com duas linguagens | 3.156 px de altura. Abaixo do Command Deck vem uma segunda faixa de indicadores com emoji grande centralizado, em outro estilo. O gráfico de evolução semanal mistura 5 séries em dois eixos. |
| 7 | Três camadas de filtro na fila | 7 cartões de indicador + painel de filtros (Mostrar, Prioridade, Pendência, Buscar) + 11 pílulas + seletor Lista/Kanban, todos recortando a mesma fila. |
| 8 | Tabelas espremidas | O Placar operacional (Atendimento) rola na horizontal dentro de um cartão de meia largura e quebra os nomes em várias linhas. |
| 9 | Chamadas repetidas | Retomadas, vendas, metas, vendedores e ajustes são buscados duas vezes no carregamento; `data.js` (2 MB) vem inteiro a cada abertura. |
| 10 | `app.js` monolítico | 6.949 linhas (o de produção tem 4.556) com HTML montado em strings. |

**Riscos de processo (resolver antes de continuar)**

- **O redesign não está versionado.** `sandbox_painel/` e `servidor_sandbox.py` estão no `.gitignore`;
  a única cópia de segurança é a manual em `_obsoletos/sandbox_painel_2026-10-17/`. Um erro de agente
  apaga dias de trabalho.
- **Dados reais no sandbox.** `_dados_teste/` guarda cópias de registros de `dados/` (desde 2026-11-08 sem logins,
  refeita a cada início e apagada ao sair), e o sandbox lê o `data.js` real. Isso também impede tirar prints para
  revisão de design sem expor clientes.
- **Divergência crescente com a produção.** A produção continua recebendo correções (vendas do
  RevendaMais, backup, estoque). Quanto mais tempo o sandbox viver separado, mais difícil será
  levar o trabalho para `dashboard/`.
- **Remendo por aba.** Terminar as abas restantes no estilo atual acrescenta mais uma camada de CSS
  por aba. A fundação (passo 1) deve vir antes de Funil & Gargalos.

## Próximos passos, em ordem

### 0. Proteger o trabalho (antes de qualquer tela nova)

- Versionar o sandbox numa branch própria (ex.: `redesign/painel-saas`), tirando `sandbox_painel/` e
  `servidor_sandbox.py` do `.gitignore` e mantendo **`sandbox_painel/_dados_teste/` ignorado**.
  Precisa do aval do dono (commit e push só com pedido dele).
- Dar ao sandbox uma opção de dados sintéticos gerados por `tests/sintetico.py`, para desenvolver,
  revisar e tirar prints sem dados pessoais. Os dados reais ficam só para a homologação final.
- `_dados_teste/` sai sozinha ao fechar o sandbox (desde 2026-11-08); se ele foi derrubado à força,
  `python servidor_sandbox.py --limpar`.

### 1. Fundação visual (design system), antes das abas restantes

Pronto quando: a Visão Geral usa só tokens, sem `!important`, sem `style=` inline estático e sem emoji
como ícone.

- **Tokens:** escala de tipo com 6 degraus (12, 13, 14, 16, 20, 28 px; mínimo 12 px), 3 raios
  (6, 10, 16 px), escala de espaço já existente (`--sp-*`), 2 níveis de sombra/elevação, cores
  semânticas (sucesso, alerta, perigo, informação, neutro) definidas uma vez para claro e escuro.
- **Componentes:** Cartão, Indicador (KPI), Selo, Botão (primário, secundário, fantasma), Chip de
  filtro, Tabela, Estado vazio, Esqueleto de carregamento, Aviso (toast), Gaveta lateral. Cada um com
  uma única regra de tema claro, junto do componente.
- **Ícones:** um conjunto só, em SVG de traço (o mesmo estilo Lucide já usado nas abas).
- **CSS reorganizado** em blocos `tokens → base → componentes → telas`, removendo as camadas de
  remendo. Fazer comparando prints antes/depois de cada aba.

### 2. Estrutura da aplicação (shell)

- Navegação lateral recolhível no desktop no lugar da fileira de abas; no celular, barra inferior ou
  menu, em vez do seletor "Ir para".
- Barra superior compacta: busca/paleta de comandos (Ctrl+K, já existe), botão Atender, seletor de
  período global e usuário.
- Filtros viram chips com popover ("Período: tudo", "Vendedor: todos"…), em uma linha.
- A faixa "Conectado…" vira um indicador discreto na barra superior (ponto verde/âmbar), com o texto
  completo no clique.
- Meta: primeiro cartão visível a menos de 120 px do topo no desktop e 200 px no celular.

### 3. Uma definição por número

- Para cada número que aparece em mais de um lugar (fila, quentes, vendas), uma única função de
  cálculo em `operacao.js`, um teste em `tests/regras_painel_v2.js` e um nome que diga o recorte
  ("Fila de hoje", "Fila completa"), com "Como calculamos" no tooltip.
- Começar pelos quatro valores da fila (166, 252, 341, 342): decidir com o dono o que cada um conta,
  registrar em `docs/memoria/conceitos.md` e mostrar o mesmo valor em todos os lugares onde o nome
  for o mesmo.

### 4. Visão Geral em uma tela

- Command Deck + "O que os dados estão dizendo" + um gráfico principal cabem na primeira dobra.
- A segunda faixa de indicadores se funde ao Command Deck (mesma linguagem visual) ou sai, desde que
  a decisão de 2026-10-17 (números só na faixa de indicadores, fonte no rótulo) continue valendo.
- O gráfico semanal se divide em dois: volume (leads e propostas) e resultado (vendas do time,
  vendas e devoluções do RevendaMais).
- Mapa de calor, tempo de resposta por hora, safras e movimentação da loja vão para as abas
  analíticas (Funil & Gargalos, Atendimento), com um link "ver análise" na Visão Geral.

### 5. Fila (Oportunidades) com um só nível de filtro

- As pílulas viram o filtro principal; os 7 cartões de indicador viram contagens dentro das pílulas.
- O painel "Mostrar / Prioridade / Pendência" vai para um botão "Mais filtros".
- Atalhos de teclado na lista (próximo/anterior, abrir ficha, marcar feito), estilo caixa de entrada.
- O Kanban só se justifica se arrastar um cartão mudar o estado do lead; se não, avaliar com o dono
  se fica.

### 6. Acabamento de produto

- Esqueletos de carregamento no lugar de "—", estados vazios com ação, aviso com "desfazer" em todo
  registro, transições curtas (150–200 ms) e respeito a `prefers-reduced-motion`.
- Tabelas largas: colunas fixas para o nome, colunas secundárias recolhíveis, ou cartão de largura
  inteira em vez de meia largura.

### 7. Desempenho e código

- Remover as buscas duplicadas no carregamento.
- Dividir `app.js` por tela (visão geral, fila, atendimento, motos, funil, leads, estoque) sem mudar
  o comportamento, com os testes de regra passando a cada passo.
- Mais à frente: dados por aba sob demanda em vez de `data.js` inteiro.

### 8. Abas restantes no sistema novo

Funil & Gargalos, Explorar Leads, Estoque e Histórico da IA, já com os componentes do passo 1. Depois,
revisitar Visão Geral, Fila, Atendimento e Motos para tirar o que sobrou do estilo antigo.

### 9. Levar para a produção

- Antes de começar, comparar as correções feitas em `dashboard/` desde 2026-10-16 e trazê-las ao
  sandbox.
- Migrar por aba ou de uma vez, conforme o dono decidir, usando o preview `painel-servidor-teste`
  (porta 8766) e nunca salvando rascunho em `dashboard/` (ele aparece na hora para a equipe).
- Rodar `python -m pytest tests -q --capture=no` e os testes de regra do painel antes de publicar.

## Como medir se melhorou

Repetir as medidas da tabela acima a cada passo:

- tamanhos de fonte distintos na Visão Geral: de 26 para no máximo 8;
- raios de borda distintos: de 11 para no máximo 4;
- `!important` e `style=` inline estáticos: zero;
- altura da Visão Geral no desktop: de 3.156 px para até ~1.800 px;
- moldura antes do primeiro cartão: desktop ≤ 120 px, celular ≤ 200 px;
- um único valor por nome de número em toda a tela;
- chamadas de API repetidas no carregamento: zero.

Em 2026-11-08 (`time/saas-base3`, conferido no código e nos testes da frente B): fonte mínima de 12 px; 4 raios e a
cápsula; tema claro só por tokens (antes 103 a 133 regras soltas); `!important` só em utilitários, movimento reduzido e
canvas dos gráficos (20 ocorrências; o alvo "zero" foi revisto em 19/10: esses não são problema); chamadas repetidas,
zero desde 19/10; um valor por nome para fila, quentes e vendas. Altura da Visão Geral e moldura antes do 1º cartão
não foram medidas nesta rodada.

## Inteligência de dados para atendimento e conversão (2026-10-19)

O gabarito que o sistema já tem: compra no RevendaMais ligada à conversa pelo telefone (`compra_rm`), venda
confirmada pelo time, resultado de cada retomada, estoque com dossiê e as mensagens com data e autor.
Tudo abaixo roda sem IA paga.

**1. Chance de compra calibrada com as vendas reais — feito o teste, ainda não muda a fila.**
`python scripts/chance_compra.py --backtest` treina uma regressão logística com o que dá para medir nas
mensagens até cada data de corte (a classificação da IA fica de fora: é uma foto de hoje, tirada depois
da compra) e testa em cortes mais novos. Resultado com os dados até 17/10, 4 cortes, 24 compradores:

| Ordem | AUC | compradores no top 100 (de 24) |
|---|---|---|
| Modelo (chance de compra) | 0,78 | 8 |
| Cliente esperando primeiro | 0,77 | 5 |
| Cliente mais recente primeiro | 0,72 | 5 |
| Sorteio | 0,51 | 1 |

Leitura: o modelo acha um pouco mais de compradores no topo, mas com 24 compras um comprador a mais ou a
menos muda a conclusão (por corte, a AUC variou de 0,50 a 0,90). **Decisão: não mudar a ordem da fila
agora.** Repetir todo mês; adotar quando, com 60 ou mais compradores no teste, o modelo achar pelo menos
30% mais compradores no top 100 que "cliente esperando primeiro" em 3 de 4 cortes.

Sinais que já dá para usar no atendimento (pesos estáveis entre os treinos): aumentam a chance o cliente ter
escrito hoje ou ontem, ter escrito em 3 ou 4 dias diferentes, a última palavra ser dele, o vendedor ter
mandado foto ou vídeo, chegar em horário comercial e a 1ª resposta sair em até 15 min. Diminuem: chegar
fora do horário, o cliente ter escrito num dia só, a última palavra ser do vendedor e a conversa ter mais
de 15 dias.

Para ter mais gabarito: das 89 vendas do RevendaMais, 55 estão ligadas a uma conversa. Descobrir por que
as outras 34 não ligam (telefone ausente, número diferente, venda de balcão) aumenta os exemplos.

**Próximas ideias (sem IA paga), em ordem de retorno esperado**

2. Tempo de resposta → venda real: curva de compra por faixa de 1ª resposta e por horário de chegada;
   mostra quanto o plantão fora do horário vale e sustenta um alerta de "quente sem resposta há X min".
3. Cadência de retomada calibrada: taxa de resposta e de compra por dia do toque (D+1, D+3, D+7…) e por
   template, usando os resultados registrados; a fila sugere o próximo toque com base nisso.
4. O que o vendedor que mais vende faz diferente: roteiro, mídia e tempo comparados com as vendas reais
   (não com a nota da IA), virando um guia curto por etapa do funil.
5. Respostas a objeção que terminaram em venda (não só "contornada"), por modelo e faixa de preço.
6. Aprovação de financiamento por financeira e entrada: qual banco tentar primeiro para cada perfil.
7. Demanda × estoque em dinheiro: leads perdidos por falta de moto, por modelo e faixa de preço, como
   lista de compra/captação; e efeito da redução de preço nos interessados.
8. Avisos proativos (pelo vigia): quente sem resposta em horário comercial e resumo diário às 8h com os
   10 primeiros da fila.
9. Avaliar a IA com o gabarito: medir o acerto de estágio, tipo de negócio e prioridade contra as vendas
   e os ajustes do time antes de qualquer troca de `VERSAO_PROMPT` (evita reclassificação paga às cegas).
