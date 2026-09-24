# Painel de atendimento MR Motos — como usar

Análise das conversas de WhatsApp (ChatGuru) com IA: funil, motivos de perda, motos mais procuradas,
desempenho do time e fila de follow-up.

## Rotina diária

1. No ChatGuru: **Relatórios → Mensagens**, filtre o período e clique em **Exportar Relatório**.
2. Salve na pasta `raw/` **os dois arquivos** que o ChatGuru gera: um com as mensagens enviadas e outro
   com as recebidas. O sistema junta os dois num arquivo só, ordenado pelo número do contato (coluna C) e
   pela hora da mensagem (coluna G), antes de qualquer análise. Os originais ficam em `csv_processados/originais/`.
3. **Com o `servidor.py` rodando, é só isso:** ele vigia a pasta e processa sozinho em ~20 segundos.
   Quem estiver com o painel aberto vê "✅ Dados novos — Recarregar".
   Dica: configure o navegador para baixar direto em `raw/` (ou para perguntar onde salvar).

   Sem o servidor, rode **em até 10 minutos** (os links dos áudios expiram):

   ```
   python atualizar.py
   ```

   Ele junta enviadas + recebidas, baixa e transcreve os áudios, lê o estoque do site, junta com o histórico (descartando mensagens
   repetidas), classifica com IA só as conversas novas/alteradas, gera o painel e faz o backup semanal.
   A saída da vigia fica em `dados/atualizacao.log`.

Pode exportar períodos que se sobrepõem: o que já foi registrado é ignorado.
Se só uma das metades chegar, a vigia espera a outra por até 3 minutos (baixando os áudios nesse meio
tempo); depois processa sozinha e o painel avisa. Exportação antiga, com as duas juntas, também funciona.
Se o Excel/Google Planilhas abrir e salvar o CSV, tudo bem — o script aceita `,` ou `;`.

## Rotina de follow-up (aba Oportunidades)

A fila abre em **"O que fazer hoje"**: primeiro envios que falharam e quem está esperando resposta, depois os
follow-ups vencidos e os retornos combinados. **A fila ignora o período do topo** (vale o que está pendente hoje);
vendedor, canal e negócio continuam valendo.

- **Cadência:** depois da resposta do vendedor, novos toques em **D+1, D+3, D+7, D+14 e D+21**
  (a mediana até a venda é ~12 dias; 75% fecham em até 25). Depois do 5º toque sem resposta, a cadência encerra.
- **Janela de 24h (WhatsApp oficial):** até 24h depois da última mensagem do cliente dá para escrever livre;
  depois disso, só com **template aprovado**. A fila mostra qual é o caso de cada lead.
- Nos dados da loja, **~65% dos clientes respondem a um template de retomada** — e 3 em cada 4 que sumiram
  depois de receber proposta nunca foram chamados de novo.
- **Registre cada retomada no ✔** (ou em "📝 Registrar retomada" na ficha): o que aconteceu (chamei sem resposta,
  respondeu, proposta enviada, visita agendada, pediu para chamar depois, sem interesse, comprou) e a data do
  próximo contato. O lead some da fila até essa data e **volta sozinho no dia combinado**, mesmo com prioridade baixa;
  se o cliente escrever antes, volta na hora. Com o servidor, o time todo vê os registros (atualiza a cada minuto).
- **⚠️ Envio falhou:** a última mensagem do vendedor deu erro no ChatGuru; o cliente não recebeu nada. Reenvie
  (fora da janela de 24h, só por template).
- **"Resultado das retomadas registradas"** (fim da aba): por pessoa, quantos clientes responderam depois, quantas
  propostas/visitas e vendas confirmadas vieram em seguida. Mostra o que aconteceu depois, não prova causa.
- Padrão da fila: prioridade alta, pendência parada há até 7 dias (cliente esperando: desde a mensagem dele;
  follow-up: desde o dia em que venceu). Para um mutirão do acumulado, use "Alta + média" e "Até 30 dias".

## Vendas confirmadas

O número de vendas vem da IA lendo as conversas, e pode errar. Para ele ficar confiável:

- **Oportunidades → "Vendas a confirmar"** (ou o aviso na Visão geral): clientes que a IA indica que compraram.
  Abra a ficha e clique **✅ Confirmar venda** (moto, valor, data e vendedor) ou **✗ Não comprou**.
- Venda que a IA não percebeu: na ficha do cliente, **✅ Confirmar venda**. Ao registrar uma retomada como
  "Comprou com a gente", a venda é confirmada junto.
- O cartão **Vendas** mostra quantas são confirmadas e quantas ainda são só da IA. "Não comprou" tira da conta.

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
Entram: exportações, classificações e transcrições (pagas), áudios (irrecuperáveis), retomadas e vendas
registradas pelo time, logins e estoque.

**Uma vez**, defina a senha (e guarde num cofre de senhas — sem ela o backup não abre):

```
setx MRMOTOS_BACKUP_SENHA "uma-senha-forte"
```

- Fazer agora: `python backup.py` · Ver os existentes: `python backup.py --listar`
- Outro destino: `setx MRMOTOS_BACKUP_DESTINO "X:\pasta"`
- Restaurar: abra o `.7z` no 7-Zip, digite a senha e extraia na pasta do projeto; depois rode `python atualizar.py`.

## Acesso remoto (time)

```
python servidor.py --criar-usuario nome                  # gerente: vê o time todo (pede a senha)
python servidor.py --criar-usuario aliny --vendedor aliny  # vendedor: o painel abre na fila dele
python servidor.py --vincular nome aliny                 # liga um login que já existe ('-' desliga)
python servidor.py --listar-usuarios
python iniciar_com_windows.py                            # uma vez: o servidor sobe sozinho a cada login no Windows
```

**Servidor iniciando com o Windows:** `python iniciar_com_windows.py` cria a tarefa "MR Motos - Painel",
que roda o servidor sem janela sempre que você entra no Windows; a saída fica em `dados/servidor.log`.
`--status` mostra se está rodando, `--parar` para agora, `--remover` desfaz. Com a tarefa ativa, não abra
`python servidor.py` num terminal ao mesmo tempo (os dois disputariam a porta 8080). O computador precisa
estar ligado, com a sua conta aberta e sem suspender.

**Login ligado ao vendedor:** a parte do nome basta (`aliny`, `mateus`, `diogo`); se houver dúvida, o comando
lista os nomes. Ao entrar, o vendedor cai direto na aba Oportunidades com a própria fila; o filtro Vendedor
continua livre para ver o time todo.

- Na loja: `http://192.168.1.4:8080` · Pelo Tailscale: `http://marcelomed:8080`
- HTTPS pelo Tailscale (recomendado): `tailscale serve --bg 8080` → `https://marcelomed.taild2c510.ts.net`
- Pelo servidor, retomadas e vendas confirmadas são compartilhadas e registram quem fez.
- Criar, trocar a senha ou remover usuário (`--remover-usuario nome`) vale na hora, sem reiniciar o servidor.
- 10 senhas erradas em 10 minutos bloqueiam só o aparelho que errou (também pelo Tailscale), não o time todo.
- **Nunca** abra a porta no roteador nem crie link público: o painel tem dados pessoais de clientes.

## Pastas

| Pasta | O que tem |
|---|---|
| `raw/` | Caixa de entrada: exportações novas do ChatGuru |
| `csv_processados/` | Histórico de todas as exportações já incorporadas (`originais/`: as metades enviadas/recebidas antes de juntar) |
| `dados/` | Conversas processadas, classificações da IA, áudios e transcrições. **Dados pessoais — não compartilhar** |
| `dashboard/` | O painel (`index.html`). `data.js` e `mensagens.js` são gerados pelo `atualizar.py` |
| `scripts/` | `00a_juntar_exportacoes` → `00_audios` → `00b_estoque` → `01_preprocessar` → `02_classificar_ia` → `03_analisar_conversas` |
| (raiz) | `atualizar.py` (roda tudo), `servidor.py` (painel remoto + vigia), `iniciar_com_windows.py`, `vigiar.py` (vigia sem servidor), `backup.py` |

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
  Até 500 conversas novas vão em chamadas diretas paralelas (poucos minutos); acima disso, em lote (metade do preço,
  mas a fila do Google pode levar horas).
- Transcrição: ~US$ 0,0008 por áudio de 30 s.

## Problemas comuns

| Mensagem | O que fazer |
|---|---|
| "Os links já expiraram" | Exporte de novo e salve em `raw/` logo em seguida (com o servidor rodando, o resto é automático) |
| "⚠️ A atualização automática falhou" no painel | Veja o fim de `dados/atualizacao.log`; corrija o CSV (ou apague-o de `raw/`) |
| "Última atualização com avisos" no painel | O painel foi gerado, mas uma etapa falhou (IA, áudios, estoque ou backup); o aviso diz qual. Detalhes em `dados/atualizacao_etapas.json` |
| "Não foi possível salvar" ao registrar retomada ou venda | O servidor caiu ou a conexão falhou; nada foi gravado. Tente de novo |
| "Defina a senha do backup" | Rode uma vez `setx MRMOTOS_BACKUP_SENHA "..."` |
| "Destino indisponível" no backup | O disco E: não está conectado; o backup roda na próxima atualização |
| "Cota de lote cheia (429)" | Normal na conta nova; o script envia o restante na próxima rodada. Rode `atualizar.py` de novo depois |
| "❌ Sem créditos na conta do Gemini" (402) | Acabou o saldo pré-pago. Recarregue em [ai.studio/projects](https://ai.studio/projects) → Billing. Até lá, áudios novos não são transcritos e conversas novas usam as regras de palavras-chave em vez da IA; nada se perde, é só classificado de novo assim que houver crédito |
| "faltam as colunas …" | O CSV não é o relatório de **Mensagens** do ChatGuru, ou os cabeçalhos foram editados |
| Atualização interrompida (servidor fechado no meio, Ctrl+C) | Nada a fazer: quando o servidor volta, a vigia conclui a rodada sozinha com o histórico |
| Classificação em lote interrompida | `python scripts/02_classificar_ia.py --retomar` baixa o lote que ficou em andamento |
