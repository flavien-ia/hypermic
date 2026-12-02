# HyperMic

HyperMic enregistre tes visios et tes appels, quelle que soit l'application (Zoom, Meet, Teams, WhatsApp...), puis les transcrit en texte, voix par voix, dans un dossier de ton ordinateur.

- **Automatique** : l'enregistrement démarre dès qu'une application de visio prend le micro, et s'arrête quand tu raccroches. Une salle d'attente ou un essai seul ne laisse aucune trace.
- **Deux pistes** : ta voix d'un côté, celle de tes interlocuteurs de l'autre, pour savoir qui a dit quoi.
- **Transcription par ElevenLabs** (Scribe), environ 0,20 $ de l'heure d'audio, payés avec ta propre clé.
- **Boîte de dépôt** : un enregistrement fait ailleurs (le dictaphone de ton téléphone, par exemple) déposé dans le dossier `A transcrire` est transcrit tout seul.
- **Windows 10 ou 11, et macOS 14.2 ou plus récent.**

L'enregistrement est automatique : prévenir tes interlocuteurs reste à ta charge. Une fenêtre te le rappelle au début de chaque enregistrement, avec un bouton pour l'annuler.

## Retrouver ses visios

Chaque visio a son dossier, rangé par mois : la transcription, le son et, si tu le demandes, un compte rendu.

- **Mes visios**, dans le menu de l'icône, ouvre une page dans ton navigateur : tes visios par mois ou par projet, la recherche dans tout ce qui a été dit, l'écoute (un clic sur une phrase fait entendre le passage), et le choix du projet de chaque visio. HyperMic propose lui-même le projet des nouvelles visios d'après tes choix passés (même réunion, mêmes participants), et, si tu l'acceptes, demande à Claude Code de classer celles qu'il ne devine pas ; tu confirmes d'un clic.
- **`/hypermic` dans Claude Code** fait le compte rendu d'une visio, le point sur un projet, ou le bilan d'un mois.

## Installer

L'installation se fait avec [Claude Code](https://claude.com/claude-code). Télécharge deux fichiers de la [dernière version](../../releases/latest) : `Installer-HyperMic.md` et le zip de ton système (`HyperMic-windows.zip` ou `HyperMic-mac.zip`). Glisse-les dans Claude Code et envoie : il te guide pas à pas (coffre-fort pour ta clé, clé ElevenLabs, réglages, essai, lancement automatique).

## Mises à jour

Automatiques : HyperMic regarde toutes les 6 heures s'il existe une nouvelle version, la télécharge, vérifie son empreinte, et l'installe dès qu'il est libre (jamais pendant un enregistrement ou une transcription). Tes réglages, ta clé et tes transcriptions ne sont pas touchés. Le menu de l'icône affiche la version installée.

## Comment ça marche

Le fonctionnement détaillé est dans [CLAUDE.md](CLAUDE.md).
