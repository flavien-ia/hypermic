---
name: hypermic-cr-projet
description: Compte rendu de toutes les visios d'un projet enregistrées par HyperMic : où en est le projet, ce qui a été décidé, qui doit faire quoi. Appelée par /hypermic ; use aussi quand la personne dit "fais le point sur le projet X", "où on en est avec le client Y", "résume toutes mes visios sur Z".
---

# Le point sur un projet

**Langue** : parle à la personne dans la sienne. Ces consignes sont en français ; si elle utilise l'anglais, la page « Mes visios » s'appelle « My calls » chez elle, et ses boutons sont en anglais. Les documents que tu écris sont dans la langue des visios, titres des sections compris.

## 1. Choisir le projet

Lis `~/.hypermic/emplacements.json` (sous Windows : `C:\Users\<nom>\.hypermic\emplacements.json`), puis `SOMMAIRE.md` : la liste des projets est en tête, avec le nombre de visios de chacun, et chaque ligne de visio dit son projet.

Le projet d'une visio se choisit dans la page « Mes visios » (menu de l'icône de HyperMic) ; il est écrit dans l'en-tête de sa transcription, `projet: "<nom>"`.

- Projet nommé par la personne : prends celui de la liste qui correspond (même orthographe, ou le plus proche, en le disant).
- Sinon : demande lequel, en listant les projets numérotés.
- Aucune visio n'a de projet : dis-le, et explique qu'on choisit le projet d'une visio dans la page « Mes visios ». Propose, en attendant, un point fait sur les visios dont le titre ou les participants correspondent, que tu listes et qu'elle valide.

## 2. Un compte rendu par visio d'abord

Pour chaque visio du projet, de la plus ancienne à la plus récente :

- si son dossier a un `compte-rendu.md`, lis-le ;
- sinon, fais-le d'abord en suivant la skill `hypermic-cr-visio` (lecture en entier, puis `compte-rendu.md` dans son dossier), sans demander à chaque fois. Annonce au départ combien il y en a à faire.

C'est ce qui garde la synthèse fidèle sur un projet de vingt visios : elle s'appuie sur des comptes rendus complets, pas sur des extraits.

## 3. Écrire la synthèse

Fichier `Comptes rendus/Projet - <nom> (<AAAA-MM-JJ>).md` dans le dossier des transcriptions (crée `Comptes rendus/` s'il manque ; la date est celle du jour). Dans la langue des visios :

```markdown
# <Projet> : le point au <date>

<N> visios, du <première date> au <dernière date>. Participants : <les noms qui reviennent, avec leur rôle quand il est dit>.

## Où en est le projet

<Un paragraphe : la situation aujourd'hui, d'après la dernière visio.>

## Décisions, dans l'ordre

- **<date>** : <décision>. ([<titre de la visio>](<chemin relatif vers son compte-rendu.md>))

## Suites ouvertes

- **<Qui>** : <quoi>, <pour quand si c'est dit> (décidé le <date>).

## Questions en suspens

- <Ce qui a été soulevé et pas tranché.>

## Les visios

- <date> : [<titre>](<chemin relatif vers sa transcription.md>), <une phrase>.
```

Règles : fidèle aux comptes rendus, sans invention. Une suite qu'une visio plus récente montre faite n'est plus ouverte : déplace-la dans les décisions, ou retire-la en le disant. Deux visios qui se contredisent : écris les deux, datées.

## 4. Rendre la main

Dans le chat : le paragraphe « Où en est le projet », les suites ouvertes de la personne, et le chemin du fichier.

## Ce que tu ne fais pas

Tu ne modifies aucune transcription, tu ne changes pas le projet d'une visio, tu n'envoies rien.
