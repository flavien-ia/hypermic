---
name: hypermic
description: Point d'entrée de HyperMic dans Claude : demande à la personne ce qu'elle veut (compte rendu d'une visio, d'un projet ou d'un mois, traitement des visios en attente, partage d'une visio) puis lance la skill qui le fait. Use quand la personne tape "/hypermic", ou parle de ses visios, appels ou réunions enregistrés ("mes visios", "mes transcripts", "un compte rendu", "qu'est-ce qu'on s'est dit").
user-invocable: true
---

# HyperMic

**Langue** : parle à la personne dans la sienne. Ces consignes sont en français ; si elle utilise l'anglais, la page « Mes visios » s'appelle « My calls » chez elle, et ses boutons sont en anglais.

HyperMic enregistre et transcrit les visios et les appels de la personne. Cette skill aiguille : elle ne fait rien elle-même.

## 1. Si la demande est déjà claire, aiguille directement

- Une visio précise (« le compte rendu de ma visio avec Paul mardi », « résume l'appel de ce matin ») : skill `hypermic-cr-visio`.
- Tout un projet (« fais le point sur le projet Refonte », « où on en est avec le client Martin ») : skill `hypermic-cr-projet`.
- Tout un mois (« le bilan de mes visios de novembre », « ce qui s'est passé ce mois-ci ») : skill `hypermic-cr-mois`.
- Faire le tri de ses visios (« traite mes visios », « qu'est-ce que je dois retenir de mes derniers appels », « range ce qui est sorti de la réunion ») : skill `hypermic-traiter`.
- Transmettre une visio à quelqu'un (« partage la transcription avec Claire », « prépare le compte rendu de mardi à envoyer ») : skill `hypermic-partager`.

Invoque-la avec l'outil Skill, en lui passant ce que la personne a dit.

## 2. Sinon, demande

Pose une seule question dans le chat, numérotée :

« Qu'est-ce que tu veux faire ? »

1. **Traiter mes visios** : en tirer ce qui compte, le ranger au bon endroit, et les marquer traitées.
2. **Le compte rendu d'une visio** : celle de ton choix, rangé à côté de sa transcription.
3. **Le point sur un projet** : un compte rendu de toutes les visios d'un projet.
4. **Le bilan d'un mois** : un compte rendu de toutes les visios d'un mois.
5. **Partager une visio** : un document Word ou un texte à envoyer toi-même.

Puis lance la skill qui correspond (`hypermic-traiter`, `hypermic-cr-visio`, `hypermic-cr-projet`, `hypermic-cr-mois`, `hypermic-partager`).

## Ce que la personne peut aussi faire sans Claude

Le menu de l'icône de HyperMic, « Mes visios », ouvre une page dans son navigateur : ses visios par mois ou par projet, la recherche, l'écoute, le choix du projet de chaque visio, le partage par mail, en Word ou en texte (bouton « Partager ») et la fiche de chaque skill (icône livre, en haut de la colonne). Si elle veut classer ou parcourir ses visios, dis-lui de l'ouvrir.
