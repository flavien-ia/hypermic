# Publie une version de HyperMic : c'est elle que les installations iront chercher
# (miseajour.py lit la dernière version de la page Releases du dépôt GitHub).
#
#   powershell -ExecutionPolicy Bypass -File windows/publier.ps1 -Version 1.0.1 -Notes notes.md
#
# Dans l'ordre :
#   1. vérifie le dépôt : branche master, rien en cours, à jour avec GitHub ;
#   2. écrit le numéro dans VERSION, commit « Version X » et étiquette vX ;
#   3. fabrique les paquets (windows/paquet.ps1) depuis ce commit ;
#   4. pousse master et l'étiquette ;
#   5. crée la version sur GitHub avec les deux zips, SHA256SUMS.txt et le prompt
#      d'installation : les installations la trouveront à leur prochaine recherche
#      (6 h au plus, ou « Rechercher une mise à jour » dans le menu de l'icône).
#
# Les notes (fichier Markdown, en français) disent en clair ce qui change pour la
# personne qui utilise l'outil. Une fois publiée, une version ne se retire pas des
# machines qui l'ont installée : en cas d'erreur, publier la suivante.
param(
  [Parameter(Mandatory = $true)][string]$Version,
  [Parameter(Mandatory = $true)][string]$Notes
)
$ErrorActionPreference = "Stop"
$racine = Split-Path -Parent $PSScriptRoot
Push-Location $racine
try {
  if ($Version -notmatch '^\d+\.\d+\.\d+$') { throw "Version attendue sous la forme 1.2.3 : $Version" }
  if (-not (Test-Path $Notes)) { throw "Fichier de notes introuvable : $Notes" }
  $Notes = (Resolve-Path $Notes).Path
  $actuelle = (Get-Content VERSION -Raw).Trim()
  $cle = { param($v) ($v.Split(".") | ForEach-Object { $_.PadLeft(6, "0") }) -join "." }
  # Égale à VERSION : le numéro a été posé à la main dans un commit (première version), on l'étiquette tel quel.
  if ((& $cle $Version) -lt (& $cle $actuelle)) { throw "La version $Version ne peut pas être plus ancienne que l'actuelle ($actuelle)" }

  # 1. Le dépôt
  if ((git rev-parse --abbrev-ref HEAD) -ne "master") { throw "Publier depuis la branche master" }
  if (git status --porcelain) { throw "Des modifications ne sont pas commitées : commiter d'abord" }
  git fetch origin --quiet
  if ((git rev-parse HEAD) -ne (git rev-parse origin/master)) { throw "master n'est pas à jour avec GitHub (pull ou push d'abord)" }
  if (git tag --list "v$Version") { throw "L'étiquette v$Version existe déjà" }

  # 2. Numéro, commit, étiquette
  if ($Version -ne $actuelle) {
    [IO.File]::WriteAllText((Join-Path $racine "VERSION"), "$Version`n", (New-Object System.Text.UTF8Encoding($false)))
    git add VERSION
    git commit --quiet -m "Version $Version"
  }
  git tag -a "v$Version" -m "HyperMic $Version"

  # 3. Paquets
  $sortie = Join-Path $env:TEMP "hypermic-publication-$Version"
  if (Test-Path $sortie) { Remove-Item $sortie -Recurse -Force }
  & powershell -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "paquet.ps1") $sortie
  if ($LASTEXITCODE -ne 0) { throw "Fabrication des paquets en échec" }

  # 4. GitHub
  git push --quiet origin master
  git push --quiet origin "v$Version"

  # 5. La version publiée
  gh release create "v$Version" --repo flavien-ia/hypermic --title "HyperMic $Version" --notes-file $Notes `
    (Join-Path $sortie "HyperMic-windows.zip") (Join-Path $sortie "HyperMic-mac.zip") `
    (Join-Path $sortie "SHA256SUMS.txt") (Join-Path $sortie "Installer-HyperMic.md")
  if ($LASTEXITCODE -ne 0) { throw "Création de la version sur GitHub en échec (le commit et l'étiquette sont poussés : relancer seulement gh release create)" }
  Remove-Item $sortie -Recurse -Force
  Write-Output "HyperMic $Version publié : https://github.com/flavien-ia/hypermic/releases/tag/v$Version"
} finally {
  Pop-Location
}
