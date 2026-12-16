"""De l'audio à une transcription Markdown attribuée, rangée dans le dossier des transcriptions.

Deux entrées possibles :

- un enregistrement de l'outil (deux pistes WAV : le micro et le son de l'ordinateur),
  traité par `traiter` ;
- un fichier audio déposé dans « A transcrire » (dictaphone du téléphone),
  traité par `traiter_fichier`.

Dans les deux cas : ElevenLabs Scribe transcrit d'un seul tenant, voix séparées
(diarisation), une même personne garde la même étiquette tout du long.
L'utilisateur n'est reconnu que quand on peut le distinguer (voir `_nommer_voix`).
"""
import json
import logging
import math
import os
import re
import shutil
import subprocess
import tempfile
import wave
from datetime import datetime, timedelta
from pathlib import Path

import imageio_ffmpeg
import numpy as np
import requests

from . import agenda, config, rangement
from .langue import courante, prenom, t

# Cache la console de ffmpeg sous Windows ; l'option n'existe pas sur Mac (0 = aucune).
SANS_FENETRE = getattr(subprocess, "CREATE_NO_WINDOW", 0)

log = logging.getLogger("hypermic")
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
MODELE = "scribe_v3"  # même prix que v2 (0,20 $/h), moins d'erreurs (comparé le 13/11)
FENETRE = 0.1  # s, grain de l'analyse d'énergie
SYS_MIN = 10   # s de voix sur le son de l'ordinateur pour pouvoir distinguer l'utilisateur

# Noms de fichiers qui ne disent rien (dictaphone de l'iPhone, horodatages) :
# le titre vient alors de l'agenda.
GENERIQUE = re.compile(
    r"^(nouvel enregistrement|new recording|enregistrement|recording|audio|memo vocal|voice memo)?[\s_-]*\d*$",
    re.IGNORECASE,
)


class ErreurTranscription(Exception):
    """Une transcription impossible pour l'instant. L'enregistrement reste dans la file.

    raison : « credit » (plus de crédit ElevenLabs), « cle » (clé absente ou refusée), « disque »
    (disque plein), ou None
    (réseau, service indisponible, fichier illisible...). Les deux premières demandent une action
    de la personne : l'outil le lui dit une fois, sans répéter à chaque nouvel essai.
    """

    def __init__(self, message, raison=None):
        super().__init__(message)
        self.raison = raison


def _raison(statut, texte):
    """Classe un refus d'ElevenLabs (https://elevenlabs.io/docs/eleven-api/resources/errors) :
    le manque de crédit arrive en 402 (payment_required), ou en 400 ou 401 (quota_exceeded)."""
    bas = texte.lower()
    if statut == 402 or any(m in bas for m in ("quota_exceeded", "payment_required", "insufficient", "credits")):
        return "credit"
    if statut in (401, 403) or "invalid_api_key" in bas or "authentication_error" in bas:
        return "cle"
    return None


def _ffmpeg(*args):
    r = subprocess.run(
        [FFMPEG, "-hide_banner", "-loglevel", "error", "-y", *args],
        capture_output=True, text=True, creationflags=SANS_FENETRE,
    )
    if r.returncode != 0:
        plein = "no space left" in r.stderr.lower()
        raise ErreurTranscription(f"ffmpeg : {r.stderr.strip()[:300]}", raison="disque" if plein else None)


def _melanger(dossier, debut_utile=0.0):
    """Mélange les deux pistes, en coupant ce qui précède debut_utile (salle d'attente)."""
    mix = dossier / "melange.flac"
    if not mix.exists():
        # Écrit sous un nom provisoire puis renommé : un outil arrêté en plein mélange ne laisse
        # jamais un mélange tronqué, qui serait repris tel quel et ferait perdre la fin de l'appel.
        provisoire = dossier / "melange.partiel.flac"
        coupe = ["-ss", f"{debut_utile:.2f}"] if debut_utile else []
        _ffmpeg(
            *coupe, "-i", str(dossier / "micro.wav"), *coupe, "-i", str(dossier / "systeme.wav"),
            "-filter_complex", "amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.95",
            "-ac", "1", "-ar", str(config.TAUX), "-f", "flac", str(provisoire),
        )
        provisoire.replace(mix)
    return mix


def _archiver_audio(mix, dossier):
    """Copie compressée (Opus, environ 11 Mo par heure) dans le dossier de la visio."""
    cible = dossier / "audio.opus"
    try:
        _ffmpeg("-i", str(mix), "-c:a", "libopus", "-b:a", "24k", "-application", "voip", str(cible))
    except ErreurTranscription:
        cible.unlink(missing_ok=True)
        cible = dossier / "audio.mp3"
        _ffmpeg("-i", str(mix), "-c:a", "libmp3lame", "-b:a", "32k", str(cible))
    return cible


def _energie(chemin):
    """Énergie en dB par fenêtre de 100 ms, lue par morceaux (fichiers de plusieurs heures)."""
    pas = int(config.TAUX * FENETRE)
    sortie = []
    with wave.open(str(chemin), "rb") as w:
        while True:
            brut = w.readframes(pas * 600)
            if not brut:
                break
            x = np.frombuffer(brut, dtype=np.int16).astype(np.float32)
            n = len(x) // pas
            if n == 0:
                break
            x = x[: n * pas].reshape(n, pas)
            sortie.append(20 * np.log10(np.sqrt((x ** 2).mean(axis=1)) + 1))
    return np.concatenate(sortie) if sortie else np.zeros(0)


def _micro_domine(dossier):
    """(domine, separable).

    domine : pour chaque fenêtre de 100 ms, vrai quand c'est le micro qui porte la voix.
    separable : le son de l'ordinateur porte-t-il des voix ? Sinon (conversation dans la
    pièce, visio dont les autres sont muets), tout le monde passe par le micro et rien ne
    distingue l'utilisateur des autres.
    """
    mic, sys_ = _energie(dossier / "micro.wav"), _energie(dossier / "systeme.wav")
    n = max(len(mic), len(sys_))
    mic = np.pad(mic, (0, n - len(mic)))
    sys_ = np.pad(sys_, (0, n - len(sys_)))

    def actif(db):
        if len(db) == 0:
            return np.zeros(0, bool), 0.0
        seuil = max(np.percentile(db, 20) + 12, 30)
        ref = np.percentile(db, 90)
        return db > seuil, ref

    mic_actif, mic_ref = actif(mic)
    sys_actif, sys_ref = actif(sys_)
    # En haut-parleurs, la voix des autres revient dans le micro : elle y est
    # plus faible que dans la piste système, d'où la comparaison normalisée.
    domine = mic_actif & (~sys_actif | ((mic - mic_ref) > (sys_ - sys_ref) + 6))
    return domine, bool(sys_actif.sum() * FENETRE >= SYS_MIN)


def _motscles(participants):
    """Participants de l'agenda puis vocabulaire fixe, sans doublon, aux limites de l'API."""
    termes, vus = [], set()
    for t in [p for p in participants if p and "@" not in p] + config.vocabulaire():
        t = re.sub(r"[<>{}\[\]\\]", " ", str(t))
        t = re.sub(r"\s+", " ", t).strip()
        if not t or len(t) > 50 or len(t.split()) > 5 or t.lower() in vus:
            continue
        vus.add(t.lower())
        termes.append(t)
    return termes[:1000]


def _scribe(mix, motscles):
    cle = os.environ.get("ELEVENLABS_API_KEY")
    if not cle:
        raise ErreurTranscription("clé ElevenLabs absente du .env (node scripts/secrets.mjs)", raison="cle")
    donnees = [
        ("model_id", MODELE),
        ("diarize", "true"),
        ("timestamps_granularity", "word"),
        ("tag_audio_events", "false"),
    ]
    for essai_motscles in ([motscles, []] if motscles else [[]]):
        champs = donnees + [("keyterms", m) for m in essai_motscles]
        with open(mix, "rb") as f:
            r = requests.post(
                "https://api.elevenlabs.io/v1/speech-to-text",
                headers={"xi-api-key": cle},
                data=champs,
                files={"file": (mix.name, f, "audio/flac")},
                timeout=(30, 3600),
            )
        if r.ok:
            return r.json()
        log.warning("ElevenLabs a refusé (%s) : %s", r.status_code, r.text[:300])
        if r.status_code not in (400, 422) or _raison(r.status_code, r.text):
            break
    raise ErreurTranscription(f"ElevenLabs {r.status_code} : {r.text[:200]}", raison=_raison(r.status_code, r.text))


def _nommer_voix(mots, domine, participants, separable=True):
    """Associe chaque étiquette de voix à un nom.

    Quand le son de l'ordinateur porte des voix (visio), l'utilisateur est la voix qui domine
    le micro. Sinon (conversation dans la pièce, enregistrement d'un téléphone, fichier
    déposé), tout le monde passe par le même micro et rien ne le distingue : une voix
    unique est la sienne, plusieurs restent « Voix N », à nommer par le contenu au rangement.
    """
    voix = []
    for m in mots:
        s = m.get("speaker_id")
        if m.get("type") == "word" and s and s not in voix:
            voix.append(s)
    if not separable or domine is None:
        if len(voix) == 1:
            return {voix[0]: prenom()}
        return {s: t("Voix {n}", n=i) for i, s in enumerate(voix, 1)}

    votes = {}
    for m in mots:
        if m.get("type") != "word" or not m.get("speaker_id"):
            continue
        a, b = int(m["start"] / FENETRE), max(int(m["end"] / FENETRE), int(m["start"] / FENETRE) + 1)
        tranche = domine[a:b]
        micro = bool(len(tranche)) and tranche.mean() > 0.5
        v = votes.setdefault(m["speaker_id"], [0, 0])
        v[0] += micro
        v[1] += 1

    noms = {}
    if votes:
        utilisateur, (pour, total) = max(votes.items(), key=lambda kv: kv[1][0] / kv[1][1])
        if total >= 3 and pour / total >= 0.5:
            noms[utilisateur] = prenom()

    autres = [s for s in voix if s not in noms]
    if len(autres) == 1 and len(participants) == 1:
        noms[autres[0]] = participants[0]
    else:
        for i, s in enumerate(autres, 1):
            noms[s] = t("Interlocuteur {n}", n=i)
    return noms


def _horodatage(s):
    s = int(s)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def _tours(mots, noms):
    """Regroupe les mots en tours de parole."""
    tours = []
    for m in mots:
        if m.get("type") == "word":
            nom = noms.get(m.get("speaker_id"), t("Voix inconnue"))
            if not tours or tours[-1]["nom"] != nom:
                tours.append({"nom": nom, "debut": m["start"], "texte": ""})
        if tours:
            tours[-1]["texte"] += m.get("text", "")
    return [t for t in tours if t["texte"].strip()]


def _nettoyer(nom):
    # « Société / Prénom » donnait « Société   Prénom » (vécu le 26/10) : la barre
    # devient un tiret, puis les espaces multiples se réduisent.
    nom = re.sub(r"\s*/\s*", " - ", nom)
    nom = re.sub(r'[<>:"\\|?*\n\r\t]+', " ", nom)
    return re.sub(r"\s{2,}", " ", nom).strip()[:90] or t("Visio")


def _yaml(v):
    return json.dumps(v, ensure_ascii=False)


def _ecrire(base, titre, debut, duree, application, reunion, participants, noms, resultat, mix, source=None):
    """Écrit la transcription, l'audio compressé et la réponse brute dans un dossier de visio
    (<mois>/<base>/, voir rangement.py), puis refait le sommaire.

    Renvoie (chemin de transcription.md, nombre de tours de parole).
    """
    tours = _tours(resultat.get("words", []), noms)
    dossier = rangement.dossier_visio(debut, base)
    try:
        audio = _archiver_audio(mix, dossier)
    except Exception:
        shutil.rmtree(dossier, ignore_errors=True)
        raise
    minutes = math.ceil(duree / 60)
    entete = [
        "---",
        f"date: {debut:%Y-%m-%d}",
        f"debut: \"{debut:%H:%M}\"",
        f"duree_min: {minutes}",
        f"application: {_yaml(application)}",
        f"reunion: {_yaml(reunion.get('titre') or '')}",
        f"participants_agenda: {_yaml(participants)}",
        f"adresses_agenda: {_yaml(reunion.get('adresses') or {})}",
        f"voix: {_yaml(sorted(set(noms.values())))}",
        f"langue: {_yaml(resultat.get('language_code'))}",
        f"audio: {_yaml(audio.name)}",
        *([f"fichier_origine: {_yaml(source)}"] if source else []),
        f"modele: {MODELE}",
        'projet: ""',
        "---",
        "",
        f"# {titre}",
        "",
        t("{jour} à {heure}, {minutes} min, {application}.", jour=f"{debut:%d/%m/%Y}" if courante() == "fr" else f"{debut:%Y-%m-%d}",
          heure=f"{debut:%H:%M}", minutes=minutes, application=application)
        + (" " + t("Fichier d'origine : {source}.", source=source) if source else ""),
        "",
        "> " + t("Transcription automatique. {nom} n'est reconnu que quand son micro le permet (visio, ou une seule voix) ; "
                 "les autres voix viennent de l'agenda ou restent génériques (« Interlocuteur N », « Voix N ») : à nommer à la relecture.",
                 nom=prenom()),
        "",
        "",
    ]
    corps = [f"**{t['nom']}** ({_horodatage(t['debut'])}) : {t['texte'].strip()}\n" for t in tours]
    # La réponse brute (mots, temps, voix) permet de refaire l'attribution sans repayer.
    (dossier / rangement.BRUT).write_text(json.dumps(resultat, ensure_ascii=False), encoding="utf-8")
    cible = dossier / rangement.TRANSCRIPTION
    cible.write_text("\n".join(entete) + "\n".join(corps), encoding="utf-8")
    try:
        rangement.classer_nouvelle(dossier)
    except Exception:
        log.exception("Projet impossible à proposer pour %s", dossier.name)
    try:
        rangement.refaire_sommaire()
    except Exception:
        log.exception("Sommaire impossible à refaire")
    return cible, len(tours)


def traiter(dossier):
    """Transcrit un enregistrement de la file. Renvoie le chemin du Markdown produit."""
    meta = json.loads((dossier / "meta.json").read_text(encoding="utf-8"))
    debut = datetime.fromisoformat(meta["debut"])
    # Agenda injoignable pendant l'appel (hors ligne, appel très court) : on réessaie ici.
    reunion = meta.get("reunion") or agenda.reunion_en_cours(debut, meta.get("application")) or {}
    # Début coupé (salle d'attente) : l'heure, la durée et l'analyse des voix partent de là.
    coupe = float(meta.get("debut_utile") or 0)
    debut = debut + timedelta(seconds=coupe)
    meta["duree"] = max(0, meta.get("duree", 0) - coupe)
    titre = reunion.get("titre") or meta.get("application") or t("Visio")
    participants = reunion.get("participants") or []
    base = _nettoyer(f"{debut:%Y-%m-%d %Hh%M} - {titre}")

    mix = _melanger(dossier, coupe)
    # La réponse d'ElevenLabs est gardée dans la file dès qu'elle arrive : si l'écriture échoue
    # ensuite (dossier injoignable, disque plein, outil arrêté), le nouvel essai la reprend
    # sans repayer.
    brut = dossier / "reponse.json"
    if brut.exists():
        resultat = json.loads(brut.read_text(encoding="utf-8"))
        log.info("Transcription reprise sans nouvel envoi (réponse d'ElevenLabs déjà reçue) : %s", titre)
    else:
        log.info("Transcription envoyée à ElevenLabs : %s", titre)
        resultat = _scribe(mix, _motscles(participants))
        provisoire = dossier / "reponse.partiel.json"
        provisoire.write_text(json.dumps(resultat, ensure_ascii=False), encoding="utf-8")
        provisoire.replace(brut)
    domine, separable = _micro_domine(dossier)
    noms = _nommer_voix(resultat.get("words", []), domine[int(coupe / FENETRE):], participants, separable)
    cible, nb = _ecrire(base, titre, debut, meta.get("duree", 0), meta.get("application"),
                        reunion, participants, noms, resultat, mix)
    log.info("Transcription prête : %s (%d tours de parole, voix : %s)", cible.parent.name, nb,
             ", ".join(sorted(set(noms.values()))) or "aucune")
    # La transcription est écrite : l'enregistrement quitte la file. meta.json d'abord, pour qu'un
    # effacement incomplet (fichier tenu ouvert) ne fasse jamais transcrire deux fois.
    (dossier / "meta.json").unlink(missing_ok=True)
    shutil.rmtree(dossier, ignore_errors=True)
    return cible


def _infos_fichier(chemin):
    """(début, durée en secondes) d'un fichier audio.

    Le début est la date de création inscrite dans le fichier (le dictaphone de l'iPhone
    la pose), à défaut la date de modification moins la durée.
    """
    r = subprocess.run([FFMPEG, "-hide_banner", "-i", str(chemin)], capture_output=True, text=True,
                       creationflags=SANS_FENETRE)
    sortie = r.stderr
    duree = 0.0
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", sortie)
    if m:
        duree = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    debut = None
    m = re.search(r"creation_time\s*:\s*(\S+)", sortie)
    if m:
        try:
            debut = datetime.fromisoformat(m[1].replace("Z", "+00:00")).astimezone()
        except ValueError:
            pass
    if debut is None:
        debut = datetime.fromtimestamp(chemin.stat().st_mtime).astimezone() - timedelta(seconds=duree)
    return debut, duree


def _titre_du_fichier(chemin):
    """Le nom choisi par l'utilisateur, ou None si le nom du fichier ne dit rien."""
    nom = chemin.stem.strip()
    if GENERIQUE.match(nom) or re.fullmatch(r"[\d\s._-]+", nom):
        return None
    return nom


def traiter_fichier(chemin):
    """Transcrit un enregistrement déposé dans « A transcrire ». Renvoie le chemin du Markdown.

    Une seule piste : rien ne dit qui est l'utilisateur (voir `_nommer_voix`). Le titre est le nom
    donné au fichier, à défaut la réunion de l'agenda à cette heure-là. Le fichier d'origine
    n'est retiré qu'une fois la transcription et la copie compressée écrites.
    """
    chemin = Path(chemin)
    debut, duree = _infos_fichier(chemin)
    reunion = agenda.reunion_en_cours(debut) or {}
    titre = _titre_du_fichier(chemin) or reunion.get("titre") or t("Enregistrement")
    participants = reunion.get("participants") or []
    base = _nettoyer(f"{debut:%Y-%m-%d %Hh%M} - {titre}")

    with tempfile.TemporaryDirectory(dir=config.DONNEES) as tmp:
        mix = Path(tmp) / "melange.flac"
        _ffmpeg("-i", str(chemin), "-vn", "-ac", "1", "-ar", str(config.TAUX), str(mix))
        log.info("Transcription envoyée à ElevenLabs : %s (fichier déposé, %d min)", titre, math.ceil(duree / 60))
        resultat = _scribe(mix, _motscles(participants))
        noms = _nommer_voix(resultat.get("words", []), None, participants, separable=False)
        cible, nb = _ecrire(base, titre, debut, duree, t("Fichier déposé"), reunion, participants,
                            noms, resultat, mix, source=chemin.name)
    log.info("Transcription prête : %s (%d tours de parole, voix : %s)", cible.parent.name, nb,
             ", ".join(sorted(set(noms.values()))) or "aucune")
    chemin.unlink()
    log.info("Fichier d'origine retiré du dossier de dépôt : %s (copie compressée dans le dossier de la visio)", chemin.name)
    return cible
