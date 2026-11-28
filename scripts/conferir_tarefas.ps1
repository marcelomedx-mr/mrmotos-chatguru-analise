# Confere se os sistemas sobem sem ninguém entrar no Windows (spec 016, item 2). SÓ LEITURA: não muda nada.
#
# Uso:  pwsh -File scripts\conferir_tarefas.ps1
# Para cada tarefa diz o que já está certo e o que falta marcar no Agendador de Tarefas (quem marca é o Marcelo:
# o Windows pede a senha da conta). O Backup das 23h fica de fora de propósito: precisa do Google Drive montado,
# que só existe com a sessão aberta.

$tarefas = @('MR Motos - Painel', 'IG Intel')
$servicos = @('Cloudflared', 'Tailscale')
$falta = 0

foreach ($nome in $tarefas) {
    $t = Get-ScheduledTask -TaskName $nome -ErrorAction SilentlyContinue
    if (-not $t) { Write-Output "FALTA  $nome : tarefa não existe"; $falta++; continue }
    $gatilhos = @($t.Triggers | ForEach-Object { $_.CimClass.CimClassName })
    $naPartida = $gatilhos -contains 'MSFT_TaskBootTrigger'
    $semLogon = $t.Principal.LogonType -in @('Password', 'S4U')
    $contaCerta = $t.Principal.UserId -and $t.Principal.UserId -notmatch '^(SYSTEM|NT AUTHORITY)'
    $reinicia = [int]$t.Settings.RestartCount -ge 1
    Write-Output ""
    Write-Output "== $nome  (conta: $($t.Principal.UserId); estado: $($t.State))"
    foreach ($item in @(
            @($naPartida, 'gatilho "Ao iniciar o sistema"'),
            @($semLogon, '"Executar estando o usuário conectado ou não"'),
            @($contaCerta, 'roda na conta do Marcelo (não SYSTEM: as chaves MRMOTOS_* ficam no registro dele)'),
            @($reinicia, '"Se a tarefa falhar, reiniciar" (1 min, 3 vezes)'))) {
        if ($item[0]) { Write-Output "  ok     $($item[1])" } else { Write-Output "  FALTA  $($item[1])"; $falta++ }
    }
}

Write-Output ""
foreach ($nome in $servicos) {
    $s = Get-Service -Name $nome -ErrorAction SilentlyContinue
    if (-not $s) { Write-Output "FALTA  serviço $nome não existe"; $falta++ }
    elseif ($s.StartType -ne 'Automatic') { Write-Output "FALTA  serviço $nome não é automático ($($s.StartType))"; $falta++ }
    else { Write-Output "ok     serviço $nome automático ($($s.Status))" }
}

Write-Output ""
if ($falta) { Write-Output "$falta item(ns) para marcar. Depois: reiniciar o PC sem entrar e abrir painel. e dossie.veredus.com.br pelo celular." }
else { Write-Output 'Tudo certo: os sistemas sobem sem logon.' }
exit ([int]($falta -gt 0))
