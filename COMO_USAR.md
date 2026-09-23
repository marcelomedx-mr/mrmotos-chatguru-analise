# Painel de atendimento MR Motos — como usar

Análise das conversas de WhatsApp (ChatGuru) com IA: funil, motivos de perda, motos mais procuradas,
desempenho do time e fila de follow-up.

## Rotina diária

1. No ChatGuru: **Relatórios → Mensagens**, filtre o período e clique em **Exportar Relatório**.
2. Salve o CSV na pasta `raw/`.
3. **Com o `servidor.py` rodando, é só isso:** ele vigia a pasta e processa sozinho em ~20 segundos.
   Quem estiver com o painel aberto vê "✅ Dados novos — Recarregar".
   Dica: configure o navegador para baixar direto em `raw/` (ou para perguntar onde salvar).

   Sem o servidor, rode **em até 10 minutos** (os links dos áudios expiram):

   ```
   python atualizar.py
   ```

   Ele baixa e transcreve os áudios, lê o estoque do site, junta com o histórico (descartando mensagens
   repetidas), classifica com IA só as conversas novas/alteradas, gera o painel e faz o backup semanal.
   A saída da vigia fica em `dados/atualizacao.log`.

Pode exportar períodos que se sobrepõem: o que já foi registrado é ignorado.
Se o Excel/Google Planilhas abrir e salvar o CSV, tudo bem — o script aceita `,` ou `;`.

## Rotina de follow-up (aba Oportunidades)

A fila abre em **"O que fazer hoje"**: primeiro quem está esperando resposta, depois os follow-ups vencidos.

- **Cadência:** depois da resposta do vendedor, novos toques em **D+1, D+3, D+7, D+14 e D+21**
  (a mediana até a venda é ~12 dias; 75% fecham em até 25). Depois do 5º toque sem resposta, a cadência encerra.
- **Janela de 24h (WhatsApp oficial):** até 24h depois da última mensagem do cliente dá para escrever livre;
  depois disso, só com **template aprovado**. A fila mostra qual é o caso de cada lead.
- Nos dados da loja, **~65% dos clientes respondem a um template de retomada** — e 3 em cada 4 que sumiram
  depois de receber proposta nunca foram chamados de novo.
- Marque ✔ ao retomar; se o cliente responder, ele volta sozinho para a fila na próxima atualização.
- Padrão da fila: prioridade alta, últimos 7 dias. Para um mutirão do acumulado, use "Alta + média" e "Até 30 dias".

## Estoque × leads

A cada atualização o estoque de **mrmotos.com.br/produtos** é lido (nome, ano, preço, foto) e cruzado com os leads:

- **Aba Motos → "Estoque atual × quem procurou":** cada moto do site com quantos leads a pediram,
  quantos **desistiram por falta dela** e quantos seguem em aberto. Clique para ver a lista.
- **Oportunidades → Mostrar "Perderam por falta — a moto está no estoque":** quem chamar de volta.
- **Fila e leads:** marcação "🏍️ em estoque". **Ficha:** a moto que o cliente pediu (com foto e link)
  ou, se não houver, até 3 parecidas da mesma categoria.
- Se o site mudar de layout ou estiver fora do ar, o painel usa o último estoque lido.

## Backup

Semanal e automático pelo `atualizar.py`, criptografado (7-Zip, AES-256, nomes de arquivo inclusos), em
`E:\Backups MR Motos ChatGuru` (disco "MED - Backup"); guarda os 8 mais recentes.
Entram: exportações, classificações e transcrições (pagas), áudios (irrecuperáveis), retomados, logins e estoque.

**Uma vez**, defina a senha (e guarde num cofre de senhas — sem ela o backup não abre):

```
setx MRMOTOS_BACKUP_SENHA "uma-senha-forte"
```

- Fazer agora: `python backup.py` · Ver os existentes: `python backup.py --listar`
- Outro destino: `setx MRMOTOS_BACKUP_DESTINO "X:\pasta"`
- Restaurar: abra o `.7z` no 7-Zip, digite a senha e extraia na pasta do projeto; depois rode `python atualizar.py`.

## Acesso remoto (time)

```
python servidor.py --criar-usuario nome     # uma vez por pessoa (pede a senha)
python servidor.py                          # deixe rodando (também processa sozinho o que cair em raw/)
```

- Na loja: `http://192.168.1.4:8080` · Pelo Tailscale: `http://marcelomed:8080`
- HTTPS pelo Tailscale (recomendado): `tailscale serve --bg 8080` → `https://marcelomed.taild2c510.ts.net`
- Pelo servidor, o "✔ retomado" da fila de oportunidades é compartilhado e registra quem retomou.
- Usuário novo só vale depois de reiniciar o servidor.
- **Nunca** abra a porta no roteador nem crie link público: o painel tem dados pessoais de clientes.

## Pastas

| Pasta | O que tem |
|---|---|
| `raw/` | Caixa de entrada: exportações novas do ChatGuru |
| `csv_processados/` | Histórico de todas as exportações já incorporadas |
| `dados/` | Conversas processadas, classificações da IA, áudios e transcrições. **Dados pessoais — não compartilhar** |
| `dashboard/` | O painel (`index.html`). `data.js` e `mensagens.js` são gerados pelo `atualizar.py` |
| `scripts/` | `00_audios` → `00b_estoque` → `01_preprocessar` → `02_classificar_ia` → `03_analisar_conversas` |
| (raiz) | `atualizar.py` (roda tudo), `servidor.py` (painel remoto + vigia), `vigiar.py` (vigia sem servidor), `backup.py` |

## Configurações

| O quê | Onde |
|---|---|
| Chave do Gemini | variável de ambiente `GEMINI_API_KEY` (`setx GEMINI_API_KEY "..."`) |
| Modelo e nível de raciocínio da IA | `scripts/02_classificar_ia.py` (`MODELO_PADRAO`, `NIVEL_RACIOCINIO`) |
| Instruções da IA (categorias, motivos, prioridade) | `scripts/02_classificar_ia.py` (`SYSTEM_PROMPT`). Ao mudar, suba `VERSAO_PROMPT` para reclassificar tudo |
| Horário comercial | `scripts/01_preprocessar.py` (`HORARIO_COMERCIAL`) **e** `dashboard/app.js` (`HORARIO_COMERCIAL`) |
| Link das conversas no ChatGuru | `dashboard/app.js` (`CHATGURU_URL_TEMPLATE_PADRAO`) |

## Custos (Gemini 3.8 Flash, preços até 31/12/2026)

- Classificação: ~US$ 0,0015 por conversa (≈ US$ 5 para 3.400 conversas em lote; atualizações diárias custam centavos).
- Transcrição: ~US$ 0,0008 por áudio de 30 s.

## Problemas comuns

| Mensagem | O que fazer |
|---|---|
| "Os links já expiraram" | Exporte de novo e salve em `raw/` logo em seguida (com o servidor rodando, o resto é automático) |
| "⚠️ A atualização automática falhou" no painel | Veja o fim de `dados/atualizacao.log`; corrija o CSV (ou apague-o de `raw/`) |
| "Defina a senha do backup" | Rode uma vez `setx MRMOTOS_BACKUP_SENHA "..."` |
| "Destino indisponível" no backup | O disco E: não está conectado; o backup roda na próxima atualização |
| "Cota de lote cheia (429)" | Normal na conta nova; o script envia o restante na próxima rodada. Rode `atualizar.py` de novo depois |
| "faltam as colunas …" | O CSV não é o relatório de **Mensagens** do ChatGuru, ou os cabeçalhos foram editados |
| Classificação interrompida | `python scripts/02_classificar_ia.py --retomar` baixa o lote que ficou em andamento |
