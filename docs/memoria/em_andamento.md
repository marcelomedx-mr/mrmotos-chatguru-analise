# Em andamento

Quadro de recados entre os agentes e o dono. Ao começar um trabalho que vai deixar arquivos alterados
sem commit, anote aqui: quem, desde quando, quais arquivos e o que falta. Ao terminar (commit feito ou
trabalho descartado), apague a sua linha.

Formato: `- AAAA-MM-DD · agente · arquivos · o que falta`

## Agora

- 2026-11-01 · Claude (visões do dia com o SellFlux + testes sem a produção) · worktree `_trabalho/painel-visoes`, branch `visoes-do-dia` · `scripts/03_analisar_conversas.py` (meta `sellflux_ate`), `sandbox_painel/operacao.js` (`intervaloDoDia`, `referenciaDaConversa`, `refAteISO` nas feitas, `alertasQuentes` com base por conversa), `sandbox_painel/app.js` (`DIA_BASE`: feitas, fim do gráfico de vendas, aviso de quentes), `vendas_rm.py` (`MRMOTOS_SEM_REGISTRO`), `tests/conftest.py` (`CHAVES_DA_MAQUINA`), testes em `test_chave_chatguru.py`, `regras_painel_v2.js`, `test_vendas_rm.py` · Sem commit. Falta: dono revisar, commit, juntar na pasta principal; a tela só muda com a publicação do sandbox.

- 2026-11-01 · Claude (auditoria do Painel, `specs/015-auditoria-seguranca/painel.md`, P-04/07/08/09/10) · worktree `_trabalho/painel-seguranca`, branch `seguranca-painel` · `servidor.py`, `acesso_cloudflare.py`, `scripts/publicar_painel.py`, `dashboard/operacao.js` e `sandbox_painel/operacao.js` (Sair), `requirements.txt`, testes em `tests/test_seguranca_painel.py`. Sem commit. Falta: dono revisar, commitar, levar para a pasta principal, marcar gerentes (`--gerente`) e reiniciar.
- 2026-10-27 · Claude (etapa 5, specs/005-gestor-codigo) · `estoque_central.py` (código da moto também nas saídas, para o Gestor ligar a venda pelo código), `tests/test_estoque_rota.py` · Sem commit, parada em teste: espera o Gestor (em construção em outra conversa, decisão do dono 27/10). Não publicar nem commitar antes.
- 2026-10-18 · Antigravity · `sandbox_painel/`, `servidor_sandbox.py` (porta 8767), `tests/regras_painel_v2.js` · Redesign SaaS em andamento (uma aba por vez). Concluídas com testes puros, Bento Grid 12 col, Command Deck executivo e responsividade mobile (375x812 sem overflow): Visão Geral, Fila do Dia/Kanban, Atendimento/Vendedores e Motos/Produtos. Próxima aba: Funil & Gargalos (`#content-bottlenecks`). Produção (8080) intacta. Backup em `_obsoletos/sandbox_painel_2026-10-17/`.
- 2026-10-20 · Claude (sessão do site) · `visitas_site.py`, `tests/test_visitas_site.py`, `servidor_sandbox.py` (rota `/api/visitas-site`), `sandbox_painel/estoque.js`, `index.html`, `style.css` (só a linha de visitas nos cards, 2 filtros e 1 ordenação) · Procura no site por moto (visitas, WhatsApp, simulações de mrmotos.com.br/api/metricas) na aba Estoque do sandbox. Commitado em 27/10 (4020893, a pedido do dono; tela já publicada em 22/10, rota do servidor.py vale no próximo reinício). Falta: dono definir `MRMOTOS_METRICAS_TOKEN` (setx) para o sandbox com dados reais; levar para a produção só quando o dono pedir.
- 2026-10-21 · Claude (teste visual Apple) · `sandbox_hig/` (porta 8769) e o preview `sandbox-hig` ficaram superados: o visual foi para o `sandbox_painel`. Falta: dono autorizar apagar a pasta, a linha do `.gitignore` e o preview.

- 2026-10-22 · Claude (integração SellFlux) · `docs/integracao_sellflux.md`, `docs/memoria/decisoes.md` (regra de 22/09 trocada), `.mcp.json` (5 servidores MCP do SellFlux em app.vertachat.com, token pela variável `MRMOTOS_SELLFLUX_TOKEN`, sem segredo no arquivo) , `sellflux_alimentacao/` (tudo o que vai para o SellFlux), `scripts/sellflux_exportar.py` + `tests/test_sellflux_exportar.py` (gera `dados/sellflux/` com produtos e contatos) · Plano revisado com a conta real; as 6 decisões foram respondidas em 22/10. Nada gravado no SellFlux, sem commit. Falta: dono revisar a pasta e os [VALIDAR], criar a chave "Painel" limitada; depois a carga da fase A, item a item, com aprovação.

- 2026-10-29 · Claude (SellFlux fase B, leitura das conversas, spec aprovada em 29/10) · Novos: `scripts/00s_sellflux.py`, `scripts/sandbox_sellflux.py`, `tests/test_sellflux_leitura.py`, `tests/link_conversa.js`. Alterados: `servidor_sandbox.py` (`--sellflux`), `sandbox_painel/app.js` e `index.html` ("Abrir no SellFlux", sem WhatsApp para quem não tem telefone, hora da leitura no cabeçalho), `scripts/00a_juntar_exportacoes.py`, `scripts/02_classificar_ia.py` (30 min nas `sf_`), `scripts/00_audios.py` (chave pelo `asset_id`), `atualizar.py` (`--so-conversas`), `vigiar.py` (só com `MRMOTOS_SELLFLUX_LEITURA=1`), `tests/sintetico.py`, `tests/test_servidor_sandbox.py`, `.claude/launch.json` (`sandbox-sellflux`) · Sem commit. No sandbox (8767, preview `painel-sandbox-sellflux` da pasta raiz) os 18 leads do Instagram aparecem na fila. Dados reais da base em `sandbox_painel/_base_sellflux/` (fora do git): apagar quando a produção assumir. Falta: o mapa de vendedores (dono), o commit (dono) e a produção só com o "pode" (T14 da spec).

- 2026-11-01 · Claude (SellFlux, decisão do dono de 01/11: ler o SellFlux e manter o ChatGuru) · Chave `MRMOTOS_CHATGURU_CSV=0` em `atualizar.py` (`variavel`, `chatguru_csv_ligado`) e `vigiar.py` (CSV do ChatGuru fica em `raw/`, diária vira completa; `MRMOTOS_SELLFLUX_LEITURA` também do registro; leitura que falha leva o aviso ao painel); `scripts/03_analisar_conversas.py` (meta `chatguru_ate`, `chatguru_csv`, `sellflux` — já no ar, subprocesso); `scripts/00s_sellflux.py` (`--mapa-equipe` com campo `"painel"`); `sandbox_painel/app.js` (cabeçalho); `servidor_sandbox.py`; `tests/conftest.py` (chaves da máquina fora dos testes), `tests/test_chave_chatguru.py` (novo), `tests/link_conversa.js`, `tests/test_sellflux_leitura.py`; `COMO_USAR.md` · Sem commit, junto com a entrada de 29/10. `dados/vendedores_alias.json` gravado para o dono preencher (M3). Falta: o dono preencher o mapa, decidir T1/áudio e dar o "pode" do `../specs/010-sellflux-leitura/producao.md`.

- 2026-10-31 · Claude (veredus.com.br, `../specs/011-veredus-online/`) · Novo: `tests/test_tunel_cloudflare.py` (4 testes: senha errada pelo túnel da Cloudflare bloqueia só o aparelho, IP forjado não escapa, PC da loja não é bloqueado, cookie com Secure). Passam com o `servidor.py` atual, sem mudar código. `painel.veredus.com.br` → 8080 ligado no túnel, atrás do Cloudflare Access (só o dono por enquanto); a equipe continua como antes. Sem commit. Nota: no `servidor.log`, quem vem pelo túnel aparece como `tailscale:<ip>` (só o rótulo).
  Login único (T20/T21, 31/10): novo `acesso_cloudflare.py`; `servidor.py` ganhou `_acesso_veredus` em `_checar_acesso`
  (no endereço `*.veredus.com.br` vale o login assinado da Cloudflare; e-mail ligado em `MRMOTOS_ACESSO_EMAILS`, setx,
  hoje só `marcelo`; sem ligação cai na senha; local e Tailscale sem mudança). 6 testes novos em
  `tests/test_tunel_cloudflare.py`. Sem commit, aguarda reinício com o "pode". Voltar atrás sem reiniciar: apagar a
  variável (todo mundo volta para a senha).

- 2026-10-23 · Claude (auditoria de segurança run-2) · 13 correções no commit e9d06cd e o DMARC no bf247fd. Sem commit, junto com o trabalho da sessão do SellFlux: `sem_formula`/`linha_csv` em `scripts/sellflux_exportar.py` e o teste `test_csv_nao_deixa_texto_virar_formula_no_excel` em `tests/test_sellflux_exportar.py` (vão no commit daquele arquivo). Falta: reiniciar o servidor para valer na produção (pedir ao dono).

- 2026-11-01 · Claude (auditoria 015, LGPD e cópias) · worktree `_trabalho/painel-lgpd`, branch `lgpd-painel` · `backup.py` (senha pela entrada padrão do 7-Zip, marca de posse e poda com recusa, poda do secundário, limpeza de `scratch/restauracao-*`, `--adotar-destino`), novos `scripts/lgpd_comum.py`, `scripts/excluir_titular.py`, `scripts/retencao.py`, `tests/test_lgpd.py`, `tests/test_backup_seguranca.py` · Sem commit. Falta: o "pode" do dono; depois de publicar, `python backup.py --adotar-destino` (E: e secundário) uma vez; prazo de guarda é decisão do dono (`../specs/015-auditoria-seguranca/lgpd-roteiro.md`).

O teste de nova interface (UX v2, páginas `*_teste` e `preview_ux_v2`) foi descartado pelo dono em
2026-10-16 e está em `_obsoletos/dashboard/` e `_obsoletos/tests/`. Não retomar sem o dono pedir.

O patch `_obsoletos/codex-descartado/alteracoes-codex-2026-10-16.patch` foi todo restaurado em
2026-10-16, a pedido do dono (ajustes de 14 e 15/10, movimentação do RevendaMais, regras de gerente e
contagem da conta "Análise de Chats por IA" como atendente). Fica só como registro.

## Pendências para decidir (dono)

- Prazo de guarda das conversas de clientes (LGPD): quanto tempo manter antes de apagar ou anonimizar.
