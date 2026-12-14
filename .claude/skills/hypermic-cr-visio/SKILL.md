---
name: hypermic-cr-visio
description: Compte rendu d'une visio ou d'un appel enregistré par HyperMic, écrit à côté de sa transcription. Appelée par /hypermic ; use aussi quand la personne dit "fais le compte rendu de ma visio avec X", "CR de la réunion de mardi", "résume-moi l'appel de ce matin", "qu'est-ce qu'on a décidé et qui fait quoi".
---

# Compte rendu d'une visio

**Langue** : parle à la personne dans la sienne. Ces consignes sont en français ; si elle utilise l'anglais, la page « Mes visios » s'appelle « My calls » chez elle, et ses boutons sont en anglais. Les documents que tu écris sont dans la langue des visios, titres des sections compris.

## 1. Trouver les visios

Lis `~/.hypermic/emplacements.json` (sous Windows : `C:\Users\<nom>\.hypermic\emplacements.json`) : `transcriptions` est le dossier des visios, `sommaire` le fichier `SOMMAIRE.md`. S'il manque, HyperMic n'a pas démarré depuis sa mise à jour : cherche `config.json` dans le dossier de HyperMic (champ `dossier`), à défaut `Documents/HyperMic`.

`SOMMAIRE.md` donne une ligne par visio, la plus récente en haut : date et heure, durée, application, titre, lien vers `transcription.md`, compte rendu s'il existe, projet, participants, voix. Choisis la visio d'après cette page, sans ouvrir les transcriptions au hasard. Pour une visio désignée par son sujet (« l'appel où on a parlé du devis »), cherche le mot dans les `transcription.md` du dossier.

Sans précision, prends la plus récente et dis laquelle. Si plusieurs correspondent, demande laquelle, en les listant numérotées (date, heure, titre).

Chaque visio a son dossier (`AAAA-MM/<date heure - titre>/`) : `transcription.md`, `audio.opus`, `brut.json` (sans intérêt pour la lecture) et, s'il existe, `compte-rendu.md`.

## 2. Lire en entier

Lis `transcription.md` **en entier**, par morceaux si elle est longue : un compte rendu fait sur un extrait oublie les décisions de la fin. L'en-tête donne la date, la durée, l'application, les participants de l'agenda et le projet ; puis une ligne par tour de parole, `**Nom** (hh:mm:ss) : texte`.

La personne est reconnue sous son prénom quand son micro le permet. Nomme les voix restées génériques (« Interlocuteur 1 », « Voix 2 », ou « Speaker 1 », « Voice 2 » en anglais) d'après le contenu : qui salue qui, qui se présente, à qui une question est adressée. Ce qui reste incertain s'écrit tel quel : « Claire (?) ».

## 3. Écrire `compte-rendu.md`

Dans le dossier de la visio. S'il existe déjà, demande avant de le remplacer. Dans la langue de la visio, court et factuel :

```markdown
# <Titre> : compte rendu

**<Jour date>, <heure>, <application>, <durée>.** <Participants, avec leur rôle quand il est dit.>

## Objet

<Une ou deux phrases : pourquoi cet échange.>

## Ce qui a été dit

- <Les points importants, regroupés par sujet. Chiffres, dates et noms tels qu'ils ont été prononcés.>

## Décisions

- <Ce qui a été tranché. « Aucune décision » s'il n'y en a pas.>

## Suites

- **<Qui>** : <quoi>, <pour quand si c'est dit>.
```

Règles :

- **Fidèle** : rien que ce qui a été dit. Pas d'interprétation, pas d'action inventée, pas d'échéance qui n'a pas été dite.
- Corrige seulement les erreurs évidentes de transcription (un nom propre mal entendu, un terme technique déformé).
- Les apartés personnels et les secrets dictés à voix haute (mot de passe, code) n'entrent pas dans le compte rendu. S'il y a un secret, dis à la personne qu'il est dans la transcription et qu'il vaut mieux le changer.

## 4. Rendre la main

Dans le chat : trois à six lignes (objet, décisions, ses suites à elle), puis le chemin du compte rendu. Le sommaire et la page « Mes visios » le montreront tout seuls dans la minute.

## Ce que tu ne fais pas

Tu n'envoies rien (mail, message) : si la personne veut partager le compte rendu, suis la skill `hypermic-partager`, qui prépare un document ou un texte à envoyer elle-même. Tu ne modifies pas `transcription.md`, et tu n'écris jamais `SOMMAIRE.md`.
