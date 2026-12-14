---
name: hypermic-cr-mois
description: Bilan de toutes les visios d'un mois enregistrées par HyperMic : avec qui, sur quoi, ce qui a été décidé, ce qui reste à faire. Appelée par /hypermic ; use aussi quand la personne dit "le bilan de mes visios de novembre", "qu'est-ce qui s'est passé ce mois-ci", "résume mes réunions du mois dernier".
---

# Le bilan d'un mois

**Langue** : parle à la personne dans la sienne. Ces consignes sont en français ; si elle utilise l'anglais, la page « Mes visios » s'appelle « My calls » chez elle, et ses boutons sont en anglais. Les documents que tu écris sont dans la langue des visios, titres des sections compris.

## 1. Choisir le mois

Lis `~/.hypermic/emplacements.json` (sous Windows : `C:\Users\<nom>\.hypermic\emplacements.json`), puis `SOMMAIRE.md`, rangé par mois. Les visios d'un mois sont dans le dossier `AAAA-MM/` du dossier des transcriptions.

Mois nommé (« novembre », « le mois dernier ») : prends-le. Sinon, demande lequel en proposant les trois derniers mois qui ont des visios, numérotés avec leur nombre de visios.

## 2. Un compte rendu par visio d'abord

Pour chaque visio du mois, dans l'ordre des dates :

- si son dossier a un `compte-rendu.md`, lis-le ;
- sinon, fais-le d'abord en suivant la skill `hypermic-cr-visio` (lecture en entier, puis `compte-rendu.md` dans son dossier), sans demander à chaque fois. Annonce au départ combien il y en a à faire.

Un mois chargé peut compter beaucoup de visios : dis combien avant de commencer, et propose de s'en tenir à celles qui ont un projet si la personne veut aller vite.

## 3. Écrire le bilan

Fichier `Comptes rendus/Mois - <AAAA-MM>.md` dans le dossier des transcriptions (crée `Comptes rendus/` s'il manque ; s'il existe déjà, demande avant de le remplacer). Dans la langue des visios :

```markdown
# <Mois année> : le bilan des visios

<N> visios, <durée totale> en tout.

## L'essentiel du mois

<Trois à cinq phrases : les sujets qui ont occupé le mois, les décisions qui comptent.>

## Par projet

### <Projet>

- <ce qui a avancé, décidé, ce qui reste ouvert>, avec les liens vers les comptes rendus.

### Sans projet

- <idem, regroupé par sujet>

## Suites ouvertes à la fin du mois

- **<Qui>** : <quoi>, <pour quand si c'est dit> ([visio du <date>](<chemin relatif vers son compte-rendu.md>)).

## Les visios du mois

- <date heure>, <durée> : [<titre>](<chemin relatif vers sa transcription.md>), <une phrase>.
```

Règles : fidèle aux comptes rendus, sans invention ; une suite faite plus tard dans le mois n'est plus ouverte. Les visios personnelles se résument en une ligne neutre, sans détail.

## 4. Rendre la main

Dans le chat : « L'essentiel du mois », les suites ouvertes de la personne, et le chemin du fichier.

## Ce que tu ne fais pas

Tu ne modifies aucune transcription, tu ne changes pas le projet d'une visio, tu n'envoies rien.
