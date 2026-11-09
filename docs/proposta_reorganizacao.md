# Proposta: reorganizar o projeto em pacotes e quebrar o app.js

Proposta de 2026-11-07 para uma rodada futura. **Nada foi movido.** O mapa de hoje está em [MAPA.md](MAPA.md).

## 1. Por quê

- A raiz tem 19 arquivos `.py`: pontos de entrada (`servidor.py`, `atualizar.py`, `backup.py`…) misturados com
  bibliotecas (`armazem.py`, `estoque_central.py`, `operacao_local.py`…). Quem chega não sabe o que pode rodar.
- `scripts/` mistura as etapas do pipeline (`00a` a `03`, abertas a cada rodada) com ferramentas manuais (LGPD,
  publicação, estudos, conferências).
- `sandbox_painel/app.js` tem 8 mil linhas; é o arquivo que mais gente edita ao mesmo tempo e o que mais conflita.

## 2. Alvo

```
(raiz)          só pontos de entrada finos: servidor.py, atualizar.py, vigiar.py, backup.py,
                iniciar_com_windows.py, servidor_sandbox.py (o nome e o lugar que a tarefa agendada e o costume usam)
integracoes/    conversa com outros sistemas, sem depender de nada do projeto:
                estoque_central.py e dossie_motor.py (Dossiê), vendas_rm.py (RevendaMais/Gmail),
                instagram_estoque.py (ig-intel), visitas_site.py (site), midia_segura.py, sellflux.py (hoje o 00s)
pipeline/       as etapas (00a … 03, cadencia) e o que elas usam: operacao_local.py, armazem.py
painel/         o servidor por partes (rotas, sessões e usuários, dados por papel), acesso_cloudflare.py,
                saude_geral.py, venda_unica.py, historico_ia.py, custos_ia.py
scripts/        só ferramentas manuais: publicar_painel, excluir_titular, retencao, lgpd_comum, migrar_painel_banco,
                conferir_contratos, conferir_tarefas.ps1, chance_compra, sellflux_exportar, sandbox_sellflux, icones
```

Regra de dependência, cobrada por um teste que lê os `import` (AST): `integracoes` não importa nada do projeto;
`pipeline` importa `integracoes`; `painel` importa os dois; ninguém importa `scripts/`.

## 3. Riscos (o que quebra e como se proteger)

| Risco | O que quebra | Proteção |
|---|---|---|
| **Tarefa agendada** "MR Motos - Painel" | Ela roda `pythonw "<pasta>\servidor.py" --log` com a pasta como diretório. Sem `servidor.py` na raiz, o Painel não sobe no próximo login e ninguém vê erro | `servidor.py` fica na raiz como ponto de entrada fino. Teste: o comando que `iniciar_com_windows.py` registra aponta para um arquivo que existe |
| **Backup** (`INCLUIR` e `MODULOS_PIPELINE` em `backup.py`) | Listas por nome de arquivo. Módulo movido some do `.7z`, o teste de restauração (que refaz o 01 e o 03 com o código restaurado) falha e o painel mostra "backup falhou" | Antes de mover: as listas saem de um mapa de imports, com teste. **Hoje já faltam** `acesso_cloudflare`, `instagram_estoque`, `midia_segura`, `saude_geral`, `venda_unica`, `visitas_site` e `servidor_sandbox`: o `servidor.py` e o `00_audios` restaurados só do `.7z` não abrem (o código está no GitHub, mas o backup diz levar o código) |
| **Imports por caminho e `python -P`** | As etapas rodam com `-P` a partir de `scripts/` e põem a raiz no `sys.path`; `vigiar.py`, `atualizar.modulo()`, o 02 (lê o `atualizar`), o 03 (lê o 02), o `00a`/`00_audios` (leem o 01), `lgpd_comum`, `sellflux_exportar`, `sandbox_sellflux` e `backup.py` carregam vizinhos com `spec_from_file_location`. Cada um calcula a raiz com `dirname(dirname(__file__))`: um nível a mais e o `BASE` passa a apontar para dentro do pacote, onde nasce um `dados/` vazio. Painel vazio, ou dado gravado no lugar errado | Um `caminhos.py` com `RAIZ`, `DADOS`, `DASHBOARD` usado por todos, antes de mover qualquer coisa. Teste: todo caminho de `spec_from_file_location` existe e todo `BASE` é a pasta do `AGENTS.md` |
| **Nomes com número** (`00a_…`, `01_…`) | Não dá `import`; testes, `atualizar.py`, `vigiar.py`, docs e memória citam os nomes | Manter os nomes na primeira rodada. Renomear para `etapa_01_preprocessar.py` só depois, numa rodada própria |
| **Cópias do projeto** | `tests/sintetico.copiar_projeto` copia `scripts/`, `dashboard/` e os `.py` da raiz; `scripts/sandbox_sellflux.copiar_codigo` copia `scripts/*.py` e a raiz; testes fazem `sys.path.insert(0, projeto)`. Pacote novo não copiado: a cópia importa o da pasta real | Uma lista única "código do projeto" (em `caminhos.py`) usada pelo backup e pelas duas cópias, com teste de que a cópia importa só de si mesma |
| **`sys.modules` dividido na bateria** | A coleta importa `servidor` da pasta real (com `operacao_local`, `armazem`, `estoque_central`, `vendas_rm`, `vigiar`); scripts da cópia carregados no mesmo processo recebem esses módulos. Em 07/11 isso fazia a IA simulada gravar no `dados/uso_tokens.jsonl` real (corrigido em `tests/guarda_dados.py`). Com pacotes (`painel.servidor`), o mesmo vale para o pacote inteiro | Na fase 0, o fixture `projeto` tira de `sys.modules` os módulos da pasta real enquanto o teste usa a cópia (e devolve depois) |
| **Globais trocados por fora** | `servidor_sandbox.py` troca `servidor.DASHBOARD_DIR`, `RETOMADAS_PATH`, `VENDAS_PATH`… e `estoque_central.retrato`; os testes fazem `monkeypatch` de atributos. Um ponto de entrada que reexporta (`from painel.servidor import *`) copia os nomes: a troca não chega ao módulo de verdade e **o sandbox passa a gravar no `dados/` da produção** | Ponto de entrada por apelido, não por cópia: `sys.modules[__name__] = painel.servidor` (e `main()` quando rodado direto). Teste: todos os caminhos do sandbox ficam dentro de `sandbox_painel/` |
| **`publicar_painel.py`** | Lê `ARQUIVOS_DO_PAINEL` por AST em `<raiz>/servidor.py`. Com a lista em outro arquivo, `lista_esperada()` devolve `None` e a publicação cai, calada, na regra fraca das extensões | Mudar o caminho junto, com teste de que a lista real é achada |
| **Vigia em subprocesso** | A vigia abre `atualizar.py` e as etapas a cada rodada pelo caminho de hoje. Mover com o servidor no ar quebra a rodada seguinte | Mover só com a tarefa parada (pedido do dono: desloga todos) e numa troca só |
| **Caminhos fora do repositório** | `D:\@MR Motos\.claude\launch.json` (previews do Painel com o caminho absoluto de `servidor.py` e `servidor_sandbox.py`), specs e memória com caminhos, `DADOS.md` | Pontos de entrada ficam na raiz; grep em `D:\@MR Motos` antes de tirar qualquer apelido |
| **Trabalho em aberto** | Branches e worktrees abertos conflitam com um movimento grande (o git acompanha mal código movido entre arquivos) | Só com `em_andamento.md` sem branch aberta; um commit só de `git mv` (sem editar conteúdo) e outro com os ajustes de caminho |

## 4. Passo a passo seguro

**Fase 0, redes de proteção (nada se move; cada item com teste e na produção sem reinício quando possível):**
1. `caminhos.py` na raiz com `RAIZ`, `DADOS`, `DASHBOARD`, `SCRIPTS` e a lista `CODIGO`; os módulos passam a usá-lo.
2. `INCLUIR`/`MODULOS_PIPELINE` do backup e as duas cópias do projeto geradas de `CODIGO`; teste que confere com os
   imports reais (fecha a falta de hoje no backup).
3. Testes: todo `spec_from_file_location` aponta para arquivo existente; a regra de dependência da seção 2; a tarefa
   agendada aponta para um arquivo existente; o fixture `projeto` isola `sys.modules`.

**Fase 1, `integracoes/`** (folhas, ninguém delas importa o projeto): `git mv` num commit; na raiz, apelidos por
`sys.modules`; ajustar `caminhos.CODIGO`. Conferir: bateria inteira, CI, `python backup.py --testar-restauracao`
numa cópia, preview `painel-servidor-teste`. Produção: com o "pode" do dono, `python iniciar_com_windows.py --parar`,
juntar, iniciar a tarefa, conferir `/api/status`, a tela de Saúde e uma rodada `python atualizar.py --so-estoque`.
Voltar atrás: `git revert` do commit e reiniciar.

**Fase 2, `pipeline/`:** as etapas continuam rodando por caminho (`python -P pipeline/<etapa>.py`); `atualizar.py`
e `vigiar.py` passam a usar `caminhos.SCRIPTS`. Mesmo roteiro de conferência; aqui a vigia é o risco maior.

**Fase 3, `painel/`:** quebrar o `servidor.py` (100 KB) em rotas, sessões e usuários, e dados por papel. Primeiro no
`servidor_sandbox.py` e no preview; login e sessão têm testes próprios (`test_servidor.py`, `test_seguranca_painel.py`,
`test_tunel_cloudflare.py`).

**Fase 4:** depois de quatro semanas sem uso (grep em `D:\@MR Motos`), apagar os apelidos que não são pontos de entrada.

## 5. Quebrar o `sandbox_painel/app.js`

**Feito em 2026-11-08 (spec 019, frente H), na `time/saas-dividir`.** O `app.js` ficou com a base e as telas foram para
`visao.js`, `fila.js`, `atendimento.js`, `motos.js`, `funil.js`, `leads.js`, `ferramentas.js`, `atender.js` e
`celular.js`, logo depois dele no `index.html` (nomes diferentes dos do passo 2 abaixo, e o `app.js` primeiro: ele guarda
o que roda na carga). Os testes recortam pelo `tests/fonte_do_painel.js` (passo 1). O que segue é o plano de 07/11,
guardado como histórico.

**Como estava (linhas de 07/11):** 8.003 linhas em seções marcadas por faixas `// ═══`: globais e gráficos (7–236),
preparo dos dados (237–435), estoque × leads (436–1043), filtros e painéis recolhíveis (1044–1302), inicialização e
abas (1303–1459), drill-down (1460–1482), balões (1483–1639), Visão Geral (1640–3169), Oportunidades (3170–4535),
Atendimento (4536–5483), Motos (5484–6302), Funil (6303–6597), tabela ordenável (6598–6660), Explorar Leads
(6661–7297), links (7298–7436), ferramentas: tema, busca e Atender (7437–7868), utilitários (7869–8003).

**Restrições que valem para qualquer divisão:**
- **Sem módulos ES nem empacotador.** O `atualizar.py` abre `dashboard/index.html` por `file://`, onde
  `<script type="module">` não carrega. Ficam scripts clássicos, na ordem do `index.html`.
- **Escopo global dividido.** Nome repetido entre arquivos derruba a página
  (`test_scripts_do_painel_nao_repetem_nomes` junta os scripts na ordem do `index.html`). Uma `function` sobe só dentro
  do próprio arquivo: o que um arquivo usa *ao carregar* tem de vir de um arquivo anterior; o que roda no
  `DOMContentLoaded` (o `app.js` tem dois) pode estar em qualquer um.
- **Lista fechada.** Arquivo novo entra em `ARQUIVOS_DO_PAINEL` (`servidor.py`), senão o login de carteira recebe 404 e
  a publicação não o leva. O mesmo arquivo vai para `dashboard/` só pelo `publicar_painel.py`.
- **Testes que recortam o `app.js` pelo nome das funções.** `captacao_match.js`, `gravacao_e_valor.js`,
  `link_conversa.js` e `regras_painel_v2.js` fazem `indexOf('function x(')` … `indexOf('function y(')` no texto do
  `app.js`; `test_painel.py` lista quatro arquivos à mão. Função movida: o recorte vira lixo sem erro claro.
- **Publicação aos pedaços.** O `publicar_painel.py` troca arquivo por arquivo; com mais arquivos, cresce a chance de
  alguém carregar um `index.html` novo com um script velho. Vale um `?v=` gerado na publicação.

**Passos:**
1. Antes de mover: um `tests/fonte_do_painel.js` que junta os scripts na ordem do `index.html` e devolve uma função
   pelo nome (erro claro se não achar); os quatro testes acima passam a usá-lo; `test_painel.py` lê a lista do
   `index.html`.
2. Arquivos novos, nesta ordem no `index.html`, depois de `cadencia_retomada.js`: `painel-base.js` (globais,
   gráficos, utilitários, tabela ordenável, links), `painel-dados.js` (preparo e estoque × leads), `painel-filtros.js`,
   `visao-geral.js`, `oportunidades.js`, `atendimento.js`, `motos.js`, `funil.js`, `leads.js`, `ferramentas.js`; o
   `app.js` fica com a inicialização, as abas, o drill-down e os balões (cerca de 350 linhas), por último.
3. Uma seção por commit, só recortar e colar (`git diff --color-moved` mostra só movimento), com a bateria do
   navegador (`test_sandbox_navegador.py`, `test_painel.py`, `test_regras_painel.py`) a cada passo.
4. Fazer numa janela sem branch aberta mexendo no `app.js` (hoje é o arquivo mais disputado) e publicar o conjunto
   inteiro de uma vez, com a bateria verde antes e depois; `--voltar` devolve o anterior (os arquivos novos ficam, sem uso).
5. O `style.css` (5.790 linhas) e o `apple.css` (1.773) seguem o mesmo caminho depois, por seção.
