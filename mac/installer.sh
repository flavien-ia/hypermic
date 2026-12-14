#!/bin/bash
# Installe HyperMic sur Mac : construit HyperMic.app, pose son
# lancement automatique (LaunchAgent) et le démarre.
#
#   bash mac/installer.sh              construire, installer, lancer
#   bash mac/installer.sh --construire construire l'application seulement
#   bash mac/installer.sh --desinstaller
#
# L'application est construite dans mac/build/HyperMic.app. Son
# exécutable (mac/main.swift) lance le programme Python du projet et lui
# prête son identité : c'est à « HyperMic » que macOS demande d'autoriser
# le micro, l'enregistrement du son du système et le pilotage des navigateurs.
#
# Le LaunchAgent remplace les deux tâches planifiées de Windows : lancé à
# l'ouverture de session, relancé s'il s'arrête sur une erreur, pas après
# « Quitter » (qui sort normalement).
#
# Attention : chaque reconstruction change la signature de l'application, et
# macOS peut alors redemander les autorisations.
set -euo pipefail

RACINE="$(cd "$(dirname "$0")/.." && pwd)"
APP="$RACINE/mac/build/HyperMic.app"
ETIQUETTE="fr.hypermic"
AGENT="$HOME/Library/LaunchAgents/$ETIQUETTE.plist"
DOMAINE="gui/$(id -u)"

desinstaller() {
  launchctl bootout "$DOMAINE/$ETIQUETTE" 2>/dev/null || true
  rm -f "$AGENT"
  rm -rf "$HOME/Applications/HyperMic.app"   # le lanceur, posé par l'outil à son démarrage
  echo "Lancement automatique et lanceur retirés. L'application reste dans $APP."
}

construire() {
  if ! xcrun --find swiftc >/dev/null 2>&1; then
    echo "Le compilateur Swift manque : xcode-select --install, puis relancer." >&2
    exit 3
  fi
  rm -rf "$APP"
  mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
  xcrun swiftc -O -target "$(uname -m)-apple-macos14.2" \
    -framework AppKit -framework AVFoundation -framework CoreAudio \
    -o "$APP/Contents/MacOS/HyperMic" "$RACINE/mac/main.swift"

  # Info.plist : identité, textes des demandes d'autorisation, chemin du projet.
  cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleIdentifier</key><string>$ETIQUETTE</string>
  <key>CFBundleName</key><string>HyperMic</string>
  <key>CFBundleDisplayName</key><string>HyperMic</string>
  <key>CFBundleExecutable</key><string>HyperMic</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleDevelopmentRegion</key><string>en</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>LSMinimumSystemVersion</key><string>14.2</string>
  <key>LSUIElement</key><true/>
  <key>NSMicrophoneUsageDescription</key><string>HyperMic enregistre ta voix pendant tes visios et tes appels, pour en garder la transcription.</string>
  <key>NSAudioCaptureUsageDescription</key><string>HyperMic enregistre le son de tes visios (la voix de tes interlocuteurs), pour en garder la transcription.</string>
  <key>NSAppleEventsUsageDescription</key><string>HyperMic lit le titre des onglets pour repérer une visio ouverte qui ne s'enregistre pas.</string>
  <key>RVProjet</key><string>$RACINE</string>
</dict>
</plist>
PLIST
  # Les demandes d'autorisation dans la langue du Mac : l'anglais, sauf sur un Mac en français.
  mkdir -p "$APP/Contents/Resources/fr.lproj" "$APP/Contents/Resources/en.lproj"
  cat > "$APP/Contents/Resources/fr.lproj/InfoPlist.strings" <<'TEXTES'
"NSMicrophoneUsageDescription" = "HyperMic enregistre ta voix pendant tes visios et tes appels, pour en garder la transcription.";
"NSAudioCaptureUsageDescription" = "HyperMic enregistre le son de tes visios (la voix de tes interlocuteurs), pour en garder la transcription.";
"NSAppleEventsUsageDescription" = "HyperMic lit le titre des onglets pour repérer une visio ouverte qui ne s'enregistre pas.";
TEXTES
  cat > "$APP/Contents/Resources/en.lproj/InfoPlist.strings" <<'TEXTES'
"NSMicrophoneUsageDescription" = "HyperMic records your voice during your video calls, to keep a transcript of them.";
"NSAudioCaptureUsageDescription" = "HyperMic records the sound of your video calls (the other people's voices), to keep a transcript of them.";
"NSAppleEventsUsageDescription" = "HyperMic reads tab titles to notice an open call that isn't being recorded.";
TEXTES
  plutil -lint "$APP/Contents/Resources/fr.lproj/InfoPlist.strings" "$APP/Contents/Resources/en.lproj/InfoPlist.strings" >/dev/null
  if [ -f "$RACINE/assets/hypermic.icns" ]; then
    cp "$RACINE/assets/hypermic.icns" "$APP/Contents/Resources/"
  fi
  # Signature locale (« ad hoc ») : sans elle, macOS refuse de retenir les autorisations.
  codesign --force --sign - "$APP"
  echo "Application construite : $APP"
}

installer() {
  mkdir -p "$HOME/Library/LaunchAgents" "$HOME/.hypermic"
  cat > "$AGENT" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$ETIQUETTE</string>
  <key>ProgramArguments</key>
  <array><string>$APP/Contents/MacOS/HyperMic</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>
  <key>ThrottleInterval</key><integer>60</integer>
  <key>ProcessType</key><string>Interactive</string>
  <key>StandardErrorPath</key><string>$HOME/.hypermic/lanceur.log</string>
</dict>
</plist>
PLIST
  launchctl bootout "$DOMAINE/$ETIQUETTE" 2>/dev/null || true
  launchctl bootstrap "$DOMAINE" "$AGENT"
  launchctl kickstart -k "$DOMAINE/$ETIQUETTE"
  echo "Lancement automatique installé ($AGENT) et HyperMic démarré."
}

case "${1:-}" in
  --desinstaller) desinstaller ;;
  --construire) construire ;;
  *) construire; installer ;;
esac
