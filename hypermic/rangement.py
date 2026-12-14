"""Le rangement du dossier des transcriptions, et son sommaire.

    <dossier>/
      SOMMAIRE.md                       une ligne par visio, la plus récente en haut
      journal.txt
      A transcrire/                     boîte de dépôt
      2026-11/                          un dossier par mois
        2026-11-30 11h30 - Titre/       un dossier par visio
          transcription.md              le texte, avec son en-tête (date, durée, voix, projet...)
          audio.opus                    le son (audio.mp3 si Opus a échoué)
          brut.json                     la réponse brute d'ElevenLabs
          compte-rendu.md               s'il a été fait (skill hypermic-compte-rendu)

Le sommaire est la porte d'entrée de l'IA qui cherche une visio : il est refait
après chaque transcription et dès que le dossier change (visio ajoutée, supprimée,
renommée, classée dans un projet, compte rendu ajouté). Le projet d'une visio est
le champ `projet:` de l'en-tête de sa transcription, posé par la skill
hypermic-classer ou à la main. `migrer()` range au nouveau format les
transcriptions écrites à plat par les versions d'avant (.md, audio/ et brut/).
"""
import json
import logging
import os
import re
import shutil
from datetime import date

from . import config
from .langue import t

log = logging.getLogger("hypermic")

TRANSCRIPTION = "transcription.md"
COMPTE_RENDU = "compte-rendu.md"
BRUT = "brut.json"
ENTETE_MAX = 40_000   # caractères lus pour trouver l'en-tête (une réunion à cent invités y tient)
SOMMAIRE = "SOMMAIRE.md"
SYNTHESES = "Comptes rendus"   # comptes rendus de projet et de mois (skills hypermic-cr-projet, -mois)
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]
_MOIS = re.compile(r"^\d{4}-\d{2}$")


def dossier_visio(debut, base):
    """Le dossier d'une nouvelle visio, créé : <mois>/<base>, ou <base> (2) s'il existe déjà."""
    mois = config.SORTIE / f"{debut:%Y-%m}"
    cible, n = mois / base, 2
    while cible.exists():
        cible = mois / f"{base} ({n})"
        n += 1
    cible.mkdir(parents=True)
    return cible


def entete(texte):
    """Les champs de l'en-tête YAML écrit par transcription._ecrire (valeurs en JSON ou nues)."""
    m = re.match(r"^---\r?\n(.*?)\r?\n---", texte, re.S)
    champs = {}
    if not m:
        return champs
    for ligne in m[1].splitlines():
        cle, sep, val = ligne.partition(":")
        if not sep:
            continue
        val = val.strip()
        try:
            val = json.loads(val)
        except ValueError:
            pass
        champs[cle.strip()] = val
    return champs


def visios():
    """[(mois, dossier de la visio)] de la plus récente à la plus ancienne."""
    trouvees = []
    if not config.SORTIE.exists():
        return trouvees
    for mois in config.SORTIE.iterdir():
        if mois.is_dir() and _MOIS.match(mois.name):
            for v in mois.iterdir():
                if (v / TRANSCRIPTION).is_file():
                    trouvees.append((mois.name, v))
    return sorted(trouvees, key=lambda mv: (mv[0], mv[1].name), reverse=True)


def signature():
    """Change quand une visio arrive, part, change de nom, de projet ou reçoit son compte rendu."""
    sig = []
    for m, v in visios():
        try:
            t = (v / TRANSCRIPTION).stat().st_mtime_ns
        except OSError:
            t = 0
        sig.append((m, v.name, t, (v / COMPTE_RENDU).exists()))
    s = config.SORTIE / SYNTHESES
    if s.is_dir():
        sig += sorted(f.name for f in s.glob("*.md"))
    return tuple(sig)


def _infos(mois, v):
    try:
        e = entete((v / TRANSCRIPTION).read_text(encoding="utf-8")[:ENTETE_MAX])
    except OSError:
        e = {}
    titre = v.name.split(" - ", 1)[1] if " - " in v.name else v.name
    try:
        d = date.fromisoformat(str(e.get("date")))
        quand = f"{d:%d/%m} {str(e.get('debut', '')).replace(':', 'h')}".strip()
    except ValueError:
        quand = v.name.split(" - ", 1)[0]
    return e, titre, quand


def _ligne(mois, v, e, titre, quand):
    morceaux = [quand]
    if e.get("duree_min"):
        morceaux.append(f"{e['duree_min']} min")
    if e.get("application"):
        morceaux.append(str(e["application"]))
    texte = f"- {', '.join(morceaux)} : [{titre}](<{mois}/{v.name}/{TRANSCRIPTION}>)."
    if (v / COMPTE_RENDU).exists():
        texte += f" [Compte rendu](<{mois}/{v.name}/{COMPTE_RENDU}>)."
    if e.get("projet"):
        texte += f" Projet : {e['projet']}" + (" (proposé par l'outil, à confirmer)." if e.get("projet_auto") else ".")
    if e.get("traitee"):
        try:
            texte += f" Traitée le {date.fromisoformat(str(e['traitee'])):%d/%m/%Y}."
        except ValueError:
            texte += " Traitée."
    participants = [p for p in (e.get("participants_agenda") or []) if p]
    voix = [p for p in (e.get("voix") or []) if p]
    if participants:
        texte += f" Participants : {', '.join(participants)}."
    if voix:
        texte += f" Voix : {', '.join(voix)}."
    return texte


def refaire_sommaire():
    """Réécrit SOMMAIRE.md à partir des en-têtes des transcriptions (sans toucher aux transcriptions)."""
    toutes = [(m, v, *_infos(m, v)) for m, v in visios()]
    projets = {}
    for m, v, e, titre, quand in toutes:
        if e.get("projet"):
            projets.setdefault(str(e["projet"]), []).append(quand)
    sans_projet = sum(1 for _, _, e, _, _ in toutes if not e.get("projet"))
    lignes = [
        "# Sommaire des transcriptions",
        "",
        f"Une ligne par visio ou appel, la plus récente en haut. Refait par {config.NOM_OUTIL} dès que le "
        "dossier change : ne pas le modifier à la main.",
        "",
        "Chaque visio a son dossier, `AAAA-MM/<date heure - titre>/`, avec `transcription.md` (le texte, "
        "précédé d'un en-tête : date, durée, application, participants de l'agenda, voix, projet), "
        "`audio.opus` (le son), `brut.json` (la réponse brute d'ElevenLabs : mots, temps, voix) et, "
        "s'il a été fait, `compte-rendu.md`.",
        "",
        f"{len(toutes)} visio(s) en tout, dont {sum(1 for _, _, e, _, _ in toutes if not e.get('traitee'))} "
        "à traiter (une visio est « traitée » quand la personne l'a lue et en a rangé ce qui compte : "
        "champ `traitee` de l'en-tête, posé depuis la page Mes visios).",
    ]
    if projets:
        lignes += ["", "## Projets", ""]
        for nom in sorted(projets, key=str.lower):
            lignes.append(f"- {nom} : {len(projets[nom])} visio(s), la dernière le {projets[nom][0]}.")
        if sans_projet:
            lignes.append(f"- (sans projet) : {sans_projet} visio(s).")
    syntheses = sorted((config.SORTIE / SYNTHESES).glob("*.md"), reverse=True) if (config.SORTIE / SYNTHESES).is_dir() else []
    if syntheses:
        lignes += ["", "## Comptes rendus de projet et de mois", ""]
        lignes += [f"- [{f.stem}](<{SYNTHESES}/{f.name}>)" for f in syntheses]
    courant = None
    for m, v, e, titre, quand in toutes:
        if m != courant:
            courant = m
            a, mm = m.split("-")
            lignes += ["", f"## {MOIS[int(mm) - 1].capitalize()} {a}", ""]
        lignes.append(_ligne(m, v, e, titre, quand))
    if not toutes:
        lignes += ["", "Aucune transcription pour l'instant."]
    config.SORTIE.mkdir(parents=True, exist_ok=True)
    cible = config.SORTIE / SOMMAIRE
    tmp = cible.with_name(SOMMAIRE + ".tmp")
    tmp.write_text("\n".join(lignes) + "\n", encoding="utf-8")
    _remplacer(tmp, cible)


def _remplacer(tmp, cible, essais=10, pause=0.3):
    """Remplace `cible` par `tmp`. Sous Windows, Dropbox, OneDrive ou un antivirus tiennent parfois
    le fichier ouvert un instant (synchronisation) et le remplacement est refusé (WinError 5) :
    on réessaie quelques fois. Toujours refusé : `tmp` est retiré et l'erreur remonte."""
    import time
    for n in range(essais):
        try:
            os.replace(tmp, cible)
            return
        except PermissionError:
            if n == essais - 1:
                tmp.unlink(missing_ok=True)
                raise
            time.sleep(pause)


# ----- l'en-tête, et le projet proposé d'après les choix de la personne -----

def poser_champs(fichier, champs, retirer=()):
    """Réécrit des champs de l'en-tête YAML d'une transcription, sans toucher au reste."""
    texte = fichier.read_text(encoding="utf-8")
    m = re.match(r"^(---\r?\n)(.*?)(\r?\n---)", texte, re.S)
    if not m:
        raise ValueError(t("en-tête de la transcription illisible"))
    cles = set(champs) | set(retirer)
    lignes = [l for l in m[2].splitlines() if l.partition(":")[0].strip() not in cles]
    lignes += [f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in champs.items()]
    fichier.write_text(m[1] + "\n".join(lignes) + texte[m.end(2):], encoding="utf-8")


# Titres qui ne disent rien de la réunion (nom de l'application, dépôt sans nom) :
# ils ne servent pas à reconnaître un projet.
TITRES_VIDES = {"visio", "enregistrement", "enregistrement manuel", "fichier depose", "zoom", "google meet", "meet",
                "microsoft teams", "teams", "whatsapp", "signal", "facetime", "slack", "discord", "skype", "webex",
                "call", "recording", "manual recording", "dropped file"}


def _cle(texte):
    """Un titre réduit à ses mots : minuscules, sans accents, sans chiffres ni ponctuation."""
    import unicodedata
    t = unicodedata.normalize("NFKD", str(texte or "")).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[^a-z]+", " ", t).strip()
    return "" if t in TITRES_VIDES else t


def _personnes(e):
    return {p.strip().lower() for p in (e.get("participants_agenda") or []) if p and p.strip()}


def proposer_projet(dossier):
    """Le projet d'une nouvelle visio, appris des visios que la personne a classées elle-même.

    Dans l'ordre : même titre de réunion à l'agenda (une réunion récurrente) ; sinon même
    titre de visio (un dépôt nommé pareil) ; sinon des participants communs avec des visios
    toutes classées dans UN seul projet. Seuls les choix confirmés servent de modèle, jamais
    une proposition : une erreur ne se propage pas. Rend (projet, raison) ou None."""
    e = entete((dossier / TRANSCRIPTION).read_text(encoding="utf-8")[:ENTETE_MAX])
    reunion = _cle(e.get("reunion"))
    titre = _cle(dossier.name.split(" - ", 1)[-1])
    personnes = _personnes(e)
    modeles = []
    for mois, v in visios():
        if v == dossier:
            continue
        try:
            ev = entete((v / TRANSCRIPTION).read_text(encoding="utf-8")[:ENTETE_MAX])
        except OSError:
            continue
        if ev.get("projet") and not ev.get("projet_auto"):
            modeles.append((v, ev))  # du plus récent au plus ancien
    for v, ev in modeles:
        if reunion and _cle(ev.get("reunion")) == reunion:
            return ev["projet"], t("même réunion à l'agenda que « {visio} »", visio=v.name)
    for v, ev in modeles:
        if titre and _cle(v.name.split(" - ", 1)[-1]) == titre:
            return ev["projet"], t("même titre que « {visio} »", visio=v.name)
    if personnes:
        communs = [(v, ev) for v, ev in modeles if personnes & _personnes(ev)]
        projets = {ev["projet"] for _, ev in communs}
        if len(projets) == 1:
            v, ev = communs[0]
            noms = {p.strip().lower(): p.strip() for p in (e.get("participants_agenda") or []) if p and p.strip()}
            qui = ", ".join(sorted(noms[p] for p in personnes & _personnes(ev)))
            return ev["projet"], t("avec {personnes}, comme « {visio} »", personnes=qui, visio=v.name)
    return None


def _proposer_par_claude(dossier):
    """Quand l'apprentissage ne trouve rien : Claude Code, si la personne l'a accepté."""
    from . import claude_code
    if claude_code.choix() is not True:
        return None
    projets, gens = {}, {}
    for mois, v in visios():
        if v == dossier:
            continue
        try:
            ev = entete((v / TRANSCRIPTION).read_text(encoding="utf-8")[:ENTETE_MAX])
        except OSError:
            continue
        if ev.get("projet") and not ev.get("projet_auto"):
            projets.setdefault(ev["projet"], []).append(v.name.split(" - ", 1)[-1])
            gens.setdefault(ev["projet"], []).extend(
                p for p in (ev.get("participants_agenda") or []) + (ev.get("voix") or [])
                if p and not re.match(r"(Interlocuteur|Voix|Speaker|Voice) \d+$", str(p)))
    texte = (dossier / TRANSCRIPTION).read_text(encoding="utf-8")
    corps = re.sub(r"^---\r?\n.*?\r?\n---\r?\n", "", texte, count=1, flags=re.S)
    return claude_code.proposer(entete(texte), corps, projets, gens_projets=gens)


def classer_nouvelle(dossier):
    """Pose le projet proposé sur une visio qui vient d'arriver, marqué « proposé » (à confirmer)."""
    choix = proposer_projet(dossier)
    if not choix:
        choix = _proposer_par_claude(dossier)
    if not choix:
        return None
    projet, raison = choix
    poser_champs(dossier / TRANSCRIPTION, {"projet": projet, "projet_auto": True, "projet_raison": raison})
    log.info("Projet proposé pour « %s » : %s (%s)", dossier.name, projet, raison)
    return projet


def migrer():
    """Range au nouveau format les transcriptions écrites à plat. Rend le nombre de visios rangées."""
    if not config.SORTIE.exists():
        return 0
    n = 0
    for md in sorted(config.SORTIE.glob("*.md")):
        if md.name == SOMMAIRE:
            continue
        try:
            texte = md.read_text(encoding="utf-8")
            d = date.fromisoformat(str(entete(texte).get("date")))
            ancien_audio = str(entete(texte).get("audio") or "")
        except (OSError, ValueError):
            continue  # pas une transcription de l'outil
        try:
            cible = dossier_visio(d, md.stem)
            audio = config.SORTIE / ancien_audio if ancien_audio else None
            if audio and audio.is_file():
                nouvel_audio = f"audio{audio.suffix}"
                shutil.move(str(audio), str(cible / nouvel_audio))
                texte = texte.replace(f"audio: {json.dumps(ancien_audio, ensure_ascii=False)}",
                                      f"audio: {json.dumps(nouvel_audio, ensure_ascii=False)}", 1)
            brut = config.SORTIE / "brut" / f"{md.stem}.json"
            if brut.is_file():
                shutil.move(str(brut), str(cible / BRUT))
            (cible / TRANSCRIPTION).write_text(texte, encoding="utf-8")
            md.unlink()
            n += 1
        except Exception:
            log.exception("Rangement de %s impossible, il reste à sa place", md.name)
    for vieux in ("audio", "brut"):
        d = config.SORTIE / vieux
        try:
            if d.is_dir() and not any(d.iterdir()):
                d.rmdir()
        except OSError:
            pass
    if n:
        log.info("Rangement : %d transcription(s) déplacée(s) dans un dossier par mois et par visio", n)
    return n


def noter_emplacements():
    """~/.hypermic/emplacements.json : où sont le projet, son Python et les transcriptions.
    Les skills de HyperMic le lisent pour trouver le dossier, quel que soit le dossier de Claude."""
    import sys
    python = sys.executable
    if python.lower().endswith("pythonw.exe"):
        python = python[:-len("pythonw.exe")] + "python.exe"
    donnees = {"projet": str(config.RACINE), "python": python, "transcriptions": str(config.SORTIE),
               "sommaire": str(config.SORTIE / SOMMAIRE)}
    f = config.DONNEES / "emplacements.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8")
