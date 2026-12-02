# Fabrique les paquets d'une version de HyperMic, un par système, dans un même dossier :
#   HyperMic-windows.zip, HyperMic-mac.zip   le projet, prêt à dézipper
#   SHA256SUMS.txt                           leurs empreintes, que l'outil vérifie avant d'installer
#   Installer-HyperMic.md                    le prompt d'installation (copie d'INSTALL.md)
# Ce sont les fichiers publiés sur la page Releases par windows/publier.ps1.
# Pour installer à la main : glisser le zip du système et Installer-HyperMic.md dans
# Claude Code, qui dézippe et installe.
#
# Le zip contient le code, CLAUDE.md, INSTALL.md et VERSION, sans aucun secret ni
# réglage de cette machine : seuls les fichiers que git suit ou verrait (hors
# .gitignore) y entrent, donc ni .env, ni config.json, ni .venv. Le zip Mac
# laisse de côté windows/, le zip Windows laisse de côté mac/ et .github/ ;
# hypermic/ part entier dans les deux (il choisit son système au lancement).
# Chaque zip porte aussi FICHIERS, la liste de ses fichiers : la mise à jour
# suivante s'en sert pour retirer ceux que la nouvelle version n'a plus.
#
#   powershell -ExecutionPolicy Bypass -File windows/paquet.ps1 [dossier de sortie]
#
# Par défaut, tout va dans le dossier installateurs/ du projet (ignoré par git).
param([string]$Sortie = "")
$ErrorActionPreference = "Stop"

$racine = Split-Path -Parent $PSScriptRoot
if (-not $Sortie) { $Sortie = Join-Path $racine "installateurs" }
Push-Location $racine
try {
  $version = (Get-Content VERSION -Raw).Trim()
  $fichiers = git ls-files --cached --others --exclude-standard | Where-Object { Test-Path $_ -PathType Leaf }
  foreach ($interdit in ".env", "config.json", "CLAUDE.local.md", "FICHIERS") {
    if ($fichiers -contains $interdit) { throw "$interdit ne doit pas partir dans le zip" }
  }
  New-Item -ItemType Directory -Force -Path $Sortie | Out-Null
  foreach ($ancien in "HyperMic-windows.zip", "HyperMic-mac.zip", "SHA256SUMS.txt", "Installer-HyperMic.md") {
    $f = Join-Path $Sortie $ancien
    if (Test-Path $f) { Remove-Item $f }
  }
  $paquets = [ordered]@{
    "windows" = @("mac/", ".github/")
    "mac"     = @("windows/")
  }
  $sommes = @()
  $utf8 = New-Object System.Text.UTF8Encoding($false)
  foreach ($systeme in $paquets.Keys) {
    $exclus = $paquets[$systeme]
    $liste = @($fichiers | Where-Object { $f = $_; -not ($exclus | Where-Object { $f.StartsWith($_) }) })
    # Copie dans un dossier temporaire « HyperMic », pour que le zip s'ouvre sur ce dossier.
    $etape = Join-Path $env:TEMP "hypermic-paquet-$systeme"
    if (Test-Path $etape) { Remove-Item $etape -Recurse -Force }
    foreach ($f in $liste) {
      $cible = Join-Path $etape "HyperMic\$f"
      New-Item -ItemType Directory -Force -Path (Split-Path -Parent $cible) | Out-Null
      Copy-Item $f $cible
    }
    $manifeste = @($liste) + "FICHIERS" | Sort-Object
    [IO.File]::WriteAllText((Join-Path $etape "HyperMic\FICHIERS"), (($manifeste -join "`n") + "`n"), $utf8)
    $nom = "HyperMic-$systeme.zip"
    $zip = Join-Path $Sortie $nom
    # tar de Windows sait écrire un zip (-a d'après l'extension) en gardant les sous-dossiers.
    & "$env:SystemRoot\System32\tar.exe" -a -c -f $zip -C $etape HyperMic
    if ($LASTEXITCODE -ne 0) { throw "tar a échoué" }
    Remove-Item $etape -Recurse -Force
    $sommes += "$((Get-FileHash $zip -Algorithm SHA256).Hash.ToLower())  $nom"
    Write-Output "$systeme : $zip ($($liste.Count) fichiers, version $version)"
  }
  [IO.File]::WriteAllText((Join-Path $Sortie "SHA256SUMS.txt"), (($sommes -join "`n") + "`n"), $utf8)
  Copy-Item INSTALL.md (Join-Path $Sortie "Installer-HyperMic.md") -Force
  Write-Output "Empreintes : $(Join-Path $Sortie 'SHA256SUMS.txt') ; prompt : $(Join-Path $Sortie 'Installer-HyperMic.md')"
} finally {
  Pop-Location
}
