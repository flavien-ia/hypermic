---
name: hypermic
description: Point d'entrée de HyperMic dans Claude : demande à la personne ce qu'elle veut (compte rendu d'une visio, d'un projet ou d'un mois, partage d'une visio) puis lance la skill qui le fait. Use quand la personne tape "/hypermic", ou parle de ses visios, appels ou réunions enregistrés ("mes visios", "mes transcripts", "un compte rendu", "qu'est-ce qu'on s'est dit").
user-invocable: true
---

# HyperMic

HyperMic enregistre et transcrit les visios et les appels de la personne. Cette skill aiguille : elle ne fait rien elle-même.

## 1. Si la demande est déjà claire, aiguille directement

- Une visio précise (« le compte rendu de ma visio avec Paul mardi », « résume l'appel de ce matin ») : skill `hypermic-cr-visio`.
- Tout un projet (« fais le point sur le projet Refonte », « où on en est avec le client Martin ») : skill `hypermic-cr-projet`.
- Tout un mois (« le bilan de mes visios de novembre », « ce qui s'est passé ce mois-ci ») : skill `hypermic-cr-mois`.
- Transmettre une visio à quelqu'un (« partage la transcription avec Claire », « prépare le compte rendu de mardi à envoyer ») : skill `hypermic-partager`.

Invoque-la avec l'outil Skill, en lui passant ce que la personne a dit.

## 2. Sinon, demande

Pose une seule question avec l'outil AskUserQuestion (ou, à défaut, dans le chat, numérotée) :

« Qu'est-ce que tu veux faire ? »

1. **Le compte rendu d'une visio** : celle de ton choix, rangé à côté de sa transcription.
2. **Le point sur un projet** : un compte rendu de toutes les visios d'un projet.
3. **Le bilan d'un mois** : un compte rendu de toutes les visios d'un mois.
4. **Partager une visio** : un document Word ou un texte à envoyer toi-même.

Puis lance la skill qui correspond (`hypermic-cr-visio`, `hypermic-cr-projet`, `hypermic-cr-mois`, `hypermic-partager`).

## Ce que la personne peut aussi faire sans Claude

Le menu de l'icône de HyperMic, « Mes visios », ouvre une page dans son navigateur : ses visios par mois ou par projet, la recherche, l'écoute, le choix du projet de chaque visio, le partage (bouton « Partager ») et la fiche de chaque skill (icône livre, en haut de la colonne). Si elle veut classer ou parcourir ses visios, dis-lui de l'ouvrir.
