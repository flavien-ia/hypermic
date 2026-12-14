---
name: hypermic-partager
description: Prépare le partage d'une visio enregistrée par HyperMic : un document Word ou un texte à coller, avec le compte rendu, la transcription, les deux ou un seul passage. N'envoie rien. Appelée par /hypermic ; use aussi quand la personne dit "partage la transcription de ma visio avec X", "prépare le transcript pour Paul", "je veux envoyer le compte rendu de mardi", "donne-moi juste le passage sur le budget, à envoyer".
---

# Partager une visio

**Langue** : parle à la personne dans la sienne. Ces consignes sont en français ; si elle utilise l'anglais, la page « Mes visios » s'appelle « My calls » chez elle, et ses boutons sont en anglais.

## 1. Trouver la visio

Lis `~/.hypermic/emplacements.json` (sous Windows : `C:\Users\<nom>\.hypermic\emplacements.json`) : `transcriptions` est le dossier des visios, `sommaire` le fichier `SOMMAIRE.md`, `projet` le dossier de HyperMic et `python` son Python.

`SOMMAIRE.md` donne une ligne par visio, la plus récente en haut. Choisis d'après cette page. Sans précision, prends la plus récente et dis laquelle. Si plusieurs correspondent, demande laquelle, en les listant numérotées (date, heure, titre).

## 2. Savoir ce qu'on partage

Si la personne l'a dit, fais-le. Sinon, pose une seule question :

1. **Le compte rendu** : court, ce qui convient le plus souvent. S'il n'existe pas (pas de `compte-rendu.md` dans le dossier de la visio), propose de le faire d'abord avec la skill `hypermic-cr-visio`.
2. **La transcription complète** : tout ce qui s'est dit.
3. **Les deux**, dans un même document.
4. **Un passage** : cherche-le toi-même dans `transcription.md` d'après le sujet donné, et montre où il commence et finit (heure et premiers mots) avant de le préparer.

## 3. Relire avant de partager

Lis en entier ce qui va partir. Signale à la personne, avec l'heure du passage, ce qu'elle ne voudrait sans doute pas transmettre à ce destinataire : un mot de passe ou un code dicté, un aparté personnel, un avis sur quelqu'un, un prix ou une information sur un autre client. Ne retire rien de toi-même : propose de s'en tenir au compte rendu ou à un passage.

Signale aussi les voix restées génériques (« Interlocuteur 2 ») : elles se renomment dans la page « Mes visios », d'un clic sur le nom.

## 4. Préparer

Avec le Python et le dossier donnés par `emplacements.json` :

```bash
"<python>" "<projet>/scripts/partager.py" "<dossier de la visio>" --contenu compte-rendu
```

- `--contenu tout`, `compte-rendu` ou `transcription` ;
- `--de 12:30 --a 18:00` (minutes:secondes, ou heures:minutes:secondes) pour un passage, avec `--contenu transcription` ;
- `--texte` pour afficher le texte à coller dans un mail ou une messagerie, sans faire de document ;
- `--sortie "<fichier.docx>"` pour le ranger ailleurs que dans le dossier de la visio.

La commande répond par le chemin du document. Le projet de la visio et les adresses mail des invités n'y figurent jamais.

## 5. Rendre la main

Dans le chat : ce que contient le document, son chemin (en lien), et ce que tu as signalé à l'étape 3. Avec `--texte`, donne le texte dans un bloc à copier.

## Ce que tu ne fais pas

Tu n'envoies rien et tu ne mets rien en ligne : c'est la personne qui joint le document ou colle le texte. Pour un envoi par mail, indique-lui le bouton « Partager » puis « Par mail » de la visio, dans « Mes visios » : le mail part à son nom, après relecture. Si elle te demande d'écrire le mail, prépare un brouillon qu'elle enverra. Tu ne modifies ni `transcription.md` ni `compte-rendu.md`.
