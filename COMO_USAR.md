# Painel de atendimento MR Motos — como usar

Análise das conversas de WhatsApp (ChatGuru) com IA: funil, motivos de perda, motos mais procuradas,
desempenho do time e fila de follow-up.

## Rotina diária

1. No ChatGuru: **Relatórios → Mensagens**, filtre o período e clique em **Exportar Relatório**.
2. Salve o CSV na pasta `raw/`.
3. **Em até 10 minutos** (os links dos áudios expiram), rode:

   ```
   python atualizar.py
   ```

   Ele baixa e transcreve os áudios, junta com o histórico (descartando mensagens repetidas),
   classifica com IA só as conversas novas/alteradas e gera o painel. No fim abre o `dashboard/index.html`.

Pode exportar períodos que se sobrepõem: o que já foi registrado é ignorado.
Se o Excel/Google Planilhas abrir e salvar o CSV, tudo bem — o script aceita `,` ou `;`.

## Acesso remoto (time)

```
python servidor.py --criar-usuario nome     # uma vez por pessoa (pede a senha)
python servidor.py                          # deixe rodando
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
| `scripts/` | `00_audios` → `01_preprocessar` → `02_classificar_ia` → `03_analisar_conversas` |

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
| "Os links já expiraram" | Exporte de novo e rode o `atualizar.py` logo em seguida |
| "Cota de lote cheia (429)" | Normal na conta nova; o script envia o restante na próxima rodada. Rode `atualizar.py` de novo depois |
| "faltam as colunas …" | O CSV não é o relatório de **Mensagens** do ChatGuru, ou os cabeçalhos foram editados |
| Classificação interrompida | `python scripts/02_classificar_ia.py --retomar` baixa o lote que ficou em andamento |
