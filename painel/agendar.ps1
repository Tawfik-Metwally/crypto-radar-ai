# Liga a coleta de hora em hora no Agendador do Windows. Só roda com o PC ligado e o usuário conectado, não acorda o PC.
# Desligar: Disable-ScheduledTask -TaskName 'Painel BTC coleta'
$dir = $PSScriptRoot; $node = (Get-Command node.exe).Source
$acao = New-ScheduledTaskAction -Execute "$env:WINDIR\System32\conhost.exe" -Argument "--headless `"$node`" `"$dir\coletar.js`"" -WorkingDirectory $dir
$inicio = (Get-Date).Date.AddHours((Get-Date).Hour + 1).AddMinutes(4)
$gatilho = New-ScheduledTaskTrigger -Once -At $inicio -RepetitionInterval (New-TimeSpan -Hours 1)
$cfg = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 5) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -Priority 8
Register-ScheduledTask -TaskName 'Painel BTC coleta' -Action $acao -Trigger $gatilho -Settings $cfg -Description 'Coleta publica do painel do BTC, cerca de 10 segundos por hora'
