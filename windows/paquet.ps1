# Fabrique de quoi donner HyperMic à quelqu'un, un paquet par système :
#   installateurs/mac/      HyperMic.zip + « Installer HyperMic.md »
#   installateurs/windows/  HyperMic.zip + « Installer HyperMic.md »
# On glisse les deux fichiers du bon dossier dans son Claude Code, qui dézippe
# et installe. Le prompt (copie d'INSTALL.md) est le même pour les deux.
#
# Le zip contient le code, CLAUDE.md et INSTALL.md, sans aucun secret ni
# réglage de cette machine : seuls les fichiers que git suit ou verrait (hors
# .gitignore) y entrent, donc ni .env, ni config.json, ni .venv. Le zip Mac
# laisse de côté windows/, le zip Windows laisse de côté mac/ et .github/ ;
# hypermic/ part entier dans les deux (il choisit son système au lancement).
#
#   powershell -ExecutionPolicy Bypass -File windows/paquet.ps1 [dossier de sortie]
#
# Par défaut, tout va dans le dossier installateurs/ du projet (ignoré par git).
param([string]$Sortie = "")

$racine = Split-Path -Parent $PSScriptRoot
if (-not $Sortie) { $Sortie = Join-Path $racine "installateurs" }
Push-Location $racine
try {
  $fichiers = git ls-files --cached --others --exclude-standard | Where-Object { Test-Path $_ }
  foreach ($interdit in ".env", "config.json", "CLAUDE.local.md") {
    if ($fichiers -contains $interdit) { throw "$interdit ne doit pas partir dans le zip" }
  }
  $paquets = @{
    "mac"     = @{ Nom = "HyperMic";      Exclus = @("windows/") }
    "windows" = @{ Nom = "HyperMic"; Exclus = @("mac/", ".github/") }
  }
  foreach ($systeme in $paquets.Keys) {
    $exclus = $paquets[$systeme].Exclus
    $nom = $paquets[$systeme].Nom
    $liste = $fichiers | Where-Object { $f = $_; -not ($exclus | Where-Object { $f.StartsWith($_) }) }
    # Copie dans un dossier temporaire au nom de l'outil, pour que le zip s'ouvre sur ce dossier.
    $etape = Join-Path $env:TEMP "hypermic-paquet-$systeme"
    if (Test-Path $etape) { Remove-Item $etape -Recurse -Force }
    foreach ($f in $liste) {
      $cible = Join-Path $etape "$nom\$f"
      New-Item -ItemType Directory -Force -Path (Split-Path -Parent $cible) | Out-Null
      Copy-Item $f $cible
    }
    $dossier = Join-Path $Sortie $systeme
    New-Item -ItemType Directory -Force -Path $dossier | Out-Null
    Get-ChildItem $dossier -File | Remove-Item
    $zip = Join-Path $dossier "$nom.zip"
    if (Test-Path $zip) { Remove-Item $zip }
    # tar de Windows sait écrire un zip (-a d'après l'extension) en gardant les sous-dossiers.
    & "$env:SystemRoot\System32\tar.exe" -a -c -f $zip -C $etape $nom
    if ($LASTEXITCODE -ne 0) { throw "tar a échoué" }
    Remove-Item $etape -Recurse -Force
    $md = Join-Path $dossier "Installer $nom.md"
    Copy-Item INSTALL.md $md -Force
    (Get-Item $md).LastWriteTime = Get-Date
    Write-Output "$systeme : $zip ($(@($liste).Count) fichiers) et $md"
  }
} finally {
  Pop-Location
}
