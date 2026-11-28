# Installe le lancement automatique de l'enregistreur, puis le lance.
#
# Deux tâches planifiées Windows, et plus de raccourci dans le dossier Démarrage :
#   HyperMic          à l'ouverture de session
#   HyperMic-veille   toutes les 10 minutes, relance l'outil s'il s'est arrêté
#                          (sauf après « Quitter » dans le menu de l'icône)
#
# Pourquoi des tâches planifiées : un programme lancé depuis une session Claude
# appartient à l'arbre de processus de Claude, et disparaît quand Claude Desktop
# redémarre (vécu le 2026-10-21 à 01:46, mise à jour nocturne). Lancé par le
# Planificateur, il n'a plus aucun lien avec Claude.
#
# Désinstaller : Unregister-ScheduledTask HyperMic, HyperMic-veille
$racine = Split-Path -Parent $PSScriptRoot
$pythonw = Join-Path $racine ".venv\Scripts\pythonw.exe"
$script = Join-Path $racine "hypermic.pyw"

# Anciens raccourcis de démarrage, remplacés par les tâches.
foreach ($nom in "Visios.lnk", "record-visios.lnk", "HyperMic.lnk") {
  $lnk = Join-Path ([Environment]::GetFolderPath("Startup")) $nom
  if (Test-Path $lnk) { Remove-Item $lnk; Write-Output "Raccourci retiré : $nom" }
}

# Ancien nom (record-visios, jusqu'au 27/11/2026) : tâches et raccourci du bureau
# retirés, dossier de travail (file d'attente des transcriptions) repris.
Get-ScheduledTask -TaskName "record-visios", "record-visios-veille" -ErrorAction SilentlyContinue |
  ForEach-Object { Unregister-ScheduledTask -TaskName $_.TaskName -Confirm:$false; Write-Output "Ancienne tâche retirée : $($_.TaskName)" }
$ancien = Join-Path ([Environment]::GetFolderPath("Desktop")) "record-visios.lnk"
if (Test-Path $ancien) { Remove-Item $ancien; Write-Output "Ancien raccourci du bureau retiré." }
$donnees = Join-Path $HOME ".hypermic"
$anciennes = Join-Path $HOME ".record-visios"
if ((Test-Path $anciennes) -and -not (Test-Path $donnees)) {
  Move-Item $anciennes $donnees
  Get-ChildItem $donnees -Filter "record-visios.log*" | ForEach-Object { Rename-Item $_.FullName ($_.Name -replace "^record-visios", "hypermic") }
  Write-Output "Dossier de travail repris : $donnees"
}

$moi = "$env:USERDOMAIN\$env:USERNAME"
$principal = New-ScheduledTaskPrincipal -UserId $moi -LogonType Interactive -RunLevel Limited
# Durée illimitée (le défaut de 72 h tuerait l'outil), sur batterie aussi,
# et jamais deux instances de la même tâche.
$reglages = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Seconds 0) `
  -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
  -MultipleInstances IgnoreNew

$action = New-ScheduledTaskAction -Execute $pythonw -Argument "`"$script`"" -WorkingDirectory $racine
$session = New-ScheduledTaskTrigger -AtLogOn -User $moi
Register-ScheduledTask -TaskName "HyperMic" -Action $action -Trigger $session `
  -Principal $principal -Settings $reglages -Force `
  -Description "Enregistreur et transcription des visios (C:\DEV\hypermic)" | Out-Null

$actionVeille = New-ScheduledTaskAction -Execute $pythonw -Argument "`"$script`" --veille" -WorkingDirectory $racine
$toutes10 = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 10)
Register-ScheduledTask -TaskName "HyperMic-veille" -Action $actionVeille -Trigger $toutes10 `
  -Principal $principal -Settings $reglages -Force `
  -Description "Relance HyperMic s'il s'est arrêté (sauf arrêt volontaire)" | Out-Null
Write-Output "Tâches planifiées : HyperMic (ouverture de session), HyperMic-veille (toutes les 10 min)."

# Raccourci sur le bureau pour relancer à la main (après un « Quitter », par exemple).
# Lancé depuis le bureau, son parent est l'Explorateur : aucun lien avec Claude.
$bureau = Join-Path ([Environment]::GetFolderPath("Desktop")) "HyperMic.lnk"
$sh = New-Object -ComObject WScript.Shell
$r = $sh.CreateShortcut($bureau)
$r.TargetPath = $pythonw
$r.Arguments = "`"$script`""
$r.WorkingDirectory = $racine
$r.IconLocation = (Join-Path $racine "assets\hypermic.ico")
$r.Description = "Lancer l'enregistreur de visios"
$r.Save()
Write-Output "Raccourci du bureau : $bureau"

Start-ScheduledTask -TaskName "HyperMic"
Write-Output "Enregistreur lancé par le Planificateur de tâches."

# Icône toujours visible près de l'horloge, pas dans la flèche des icônes cachées.
# Windows ne crée l'entrée qu'à la première apparition de l'icône : on l'attend.
for ($i = 0; $i -lt 15; $i++) {
  Start-Sleep -Seconds 1
  $entrees = Get-ChildItem "HKCU:\Control Panel\NotifyIconSettings" |
    Where-Object { (Get-ItemProperty $_.PSPath).InitialTooltip -match "^(HyperMic|record-visios|Visios)" }
  if ($entrees) {
    $entrees | ForEach-Object { Set-ItemProperty $_.PSPath -Name IsPromoted -Value 1 -Type DWord }
    Write-Output "Icône épinglée près de l'horloge."
    break
  }
}
