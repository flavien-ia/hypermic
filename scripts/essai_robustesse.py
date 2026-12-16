"""Une visio enregistrée ne se perd jamais, quoi qu'il arrive à sa transcription.

Tout se passe dans un dossier temporaire, avec une fausse réponse d'ElevenLabs : rien n'est envoyé,
les vraies visios et la vraie file ne sont pas touchées.

    uv run python scripts/essai_robustesse.py

1. Plus de crédit (402, puis quota_exceeded en 401) : l'enregistrement reste en file, la personne
   est prévenue une seule fois, la page dit pourquoi ça attend.
2. Clé refusée : pareil, avec son message.
3. Le crédit revient : la transcription part, l'enregistrement quitte la file.
4. L'écriture échoue après la réponse d'ElevenLabs : le nouvel essai la reprend sans repayer.
5. Un mélange tronqué laissé par un arrêt en plein travail n'est jamais repris.
6. Un fichier déposé sans crédit ne s'use pas ses 5 essais.
7. Une icône qui ne se met plus à jour n'arrête pas la file.
8. Un appel interrompu par un arrêt brutal (sans meta.json) est remis en file au démarrage.
9. Disque plein pendant la transcription : elle attend, la personne le sait.
(Le disque plein pendant un appel est essayé par essai_confirmation.py.)
"""
import json
import os
import sys
import tempfile
import wave
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["HYPERMIC_LANGUE"] = "fr"  # les textes attendus sont en français, quel que soit l'ordinateur
os.environ.setdefault("ELEVENLABS_API_KEY", "essai")
from hypermic import app, config, rangement, transcription  # noqa: E402

# Jamais la vraie file ni le vrai dossier des transcriptions.
racine = Path(tempfile.mkdtemp(prefix="hypermic-essai-robustesse-"))
config.FILE = racine / "file"
config.SORTIE = racine / "sortie"
config.DEPOT = config.SORTIE / "A transcrire"
for d in (config.FILE, config.SORTIE, config.DEPOT):
    d.mkdir(parents=True)
rangement.classer_nouvelle = lambda dossier: None  # ni apprentissage ni Claude Code ici
transcription.agenda.reunion_en_cours = lambda *x, **k: None  # ni agenda Google

ok = True


def verifier(libelle, condition):
    global ok
    ok &= bool(condition)
    print(("   ok   " if condition else "   ÉCHEC ") + libelle)


# ----- fausse réponse d'ElevenLabs -----
appels = []
reponse = {"statut": 200, "texte": ""}


class Reponse:
    def __init__(self, statut, texte, corps=None):
        self.status_code, self.text, self._corps = statut, texte, corps
        self.ok = statut == 200

    def json(self):
        return self._corps


def faux_post(url, **kwargs):
    appels.append(url)
    if reponse["statut"] != 200:
        return Reponse(reponse["statut"], reponse["texte"])
    mots = [{"type": "word", "text": "Bonjour", "start": 0.5, "end": 1.0, "speaker_id": "speaker_0"},
            {"type": "spacing", "text": " ", "start": 1.0, "end": 1.1, "speaker_id": "speaker_0"},
            {"type": "word", "text": "tout le monde.", "start": 1.1, "end": 2.0, "speaker_id": "speaker_0"}]
    return Reponse(200, "", {"language_code": "fra", "words": mots})


transcription.requests.post = faux_post


def enregistrement(nom):
    """Un faux appel de 20 s dans la file : deux pistes 16 kHz et son meta.json."""
    d = config.FILE / nom
    d.mkdir()
    son = (np.sin(np.linspace(0, 20 * 440 * 2 * np.pi, 20 * config.TAUX)) * 3000).astype(np.int16)
    for piste in ("micro.wav", "systeme.wav"):
        with wave.open(str(d / piste), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(config.TAUX)
            w.writeframes(son.tobytes())
    debut = datetime.now().astimezone() - timedelta(minutes=5)
    (d / "meta.json").write_text(json.dumps({
        "debut": debut.isoformat(), "duree": 20, "application": "Google Meet",
        "reunion": {"titre": f"Essai {nom}", "participants": []}, "debut_utile": 0}), encoding="utf-8")
    return d


# ----- une fausse application : la vraie logique de la file, sans icône -----
notifications = []
a = SimpleNamespace(enr=None, en_traitement=set(), blocage=None, transcriptions=0)
for nom in ("_en_attente", "_passage_file", "_bloquer", "_debloquer", "_transcrire_depot", "_en_cours"):
    setattr(a, nom, getattr(app.App, nom).__get__(a))
a._rafraichir = lambda: None
a._notifier = notifications.append

print("1. plus de crédit")
d1, d2 = enregistrement("e1"), enregistrement("e2")
reponse.update(statut=402, texte='{"detail":{"type":"payment_required","message":"insufficient credits"}}')
a._passage_file()
verifier("les deux enregistrements restent en file", d1.exists() and d2.exists() and (d1 / "micro.wav").exists())
verifier("un seul envoi : le second n'est pas tenté pour rien", len(appels) == 1)
verifier("la personne est prévenue, avec le crédit nommé", len(notifications) == 1 and "crédit" in notifications[0])
reponse.update(statut=401, texte='{"detail":{"status":"quota_exceeded","message":"quota"}}')
a._passage_file()
verifier("quota_exceeded (401) compris comme un manque de crédit", a.blocage == "credit")
verifier("pas de nouvelle notification au nouvel essai", len(notifications) == 1)
en_cours = a._en_cours()
verifier("la page dit pourquoi ça attend", len(en_cours) == 2 and all(e["blocage"] == "credit" for e in en_cours))

print("2. clé refusée")
reponse.update(statut=401, texte='{"detail":{"status":"invalid_api_key","message":"Invalid API key"}}')
a._passage_file()
verifier("clé refusée reconnue, enregistrements gardés", a.blocage == "cle" and d1.exists() and d2.exists())
verifier("la personne est prévenue de la clé", len(notifications) == 2 and "Clé" in notifications[1])

print("3. le crédit revient")
reponse.update(statut=200, texte="")
a._passage_file()
faites = sorted(p.parent.name for p in config.SORTIE.glob("*/*/transcription.md"))
verifier("deux transcriptions écrites", len(faites) == 2)
verifier("les enregistrements ont quitté la file", not d1.exists() and not d2.exists())
verifier("le blocage est levé", a.blocage is None)

print("4. écriture en échec après la réponse d'ElevenLabs")
d3 = enregistrement("e3")
vraie_ecriture = transcription._ecrire
transcription._ecrire = lambda *x, **k: (_ for _ in ()).throw(OSError("disque plein"))
envois = len(appels)
a._passage_file()
verifier("l'enregistrement reste en file, réponse gardée", d3.exists() and (d3 / "reponse.json").exists())
transcription._ecrire = vraie_ecriture
a._passage_file()
verifier("le nouvel essai réussit sans renvoyer à ElevenLabs", not d3.exists() and len(appels) == envois + 1)

print("5. mélange tronqué laissé par un arrêt")
d4 = enregistrement("e4")
(d4 / "melange.partiel.flac").write_bytes(b"tronque")
mix = transcription._melanger(d4)
with wave.open(str(d4 / "micro.wav")) as w:
    attendu = w.getnframes() / w.getframerate()
import subprocess  # noqa: E402
sortie = subprocess.run([transcription.FFMPEG, "-i", str(mix), "-f", "null", "-"], capture_output=True, text=True).stderr
verifier("le mélange est refait en entier", "time=00:00:2" in sortie or "time=00:00:19" in sortie)

print("6. fichier déposé sans crédit")
f = config.DEPOT / "dictaphone.wav"
with wave.open(str(f), "wb") as w:
    w.setnchannels(1), w.setsampwidth(2), w.setframerate(config.TAUX)
    w.writeframes(np.zeros(5 * config.TAUX, np.int16).tobytes())
reponse.update(statut=402, texte='{"detail":{"type":"payment_required"}}')
echecs = {}
for _ in range(7):
    echecs[f] = (echecs.get(f, (0, 0))[0], 0)  # comme si les 15 min étaient passées
    a._transcrire_depot(f, echecs)
verifier("7 refus faute de crédit : aucun essai compté, le fichier est toujours là",
         echecs[f][0] == 0 and f.exists())

print("7. icône qui ne se met plus à jour")
reponse.update(statut=200, texte="")
d5 = enregistrement("e5")
b = SimpleNamespace(**vars(a))
for nom in ("_en_attente", "_passage_file", "_bloquer", "_debloquer", "_rafraichir"):
    setattr(b, nom, getattr(app.App, nom).__get__(b))
b._rafraichir_icone = lambda: (_ for _ in ()).throw(OSError("[WinError 0] L'opération a réussi."))
b._passage_file()
verifier("la transcription passe malgré l'icône en panne", not d5.exists())

print("8. appel interrompu par un arrêt brutal (pas de meta.json)")
d6 = enregistrement("20261216-140052-abc123")
(d6 / "meta.json").unlink()
d7 = enregistrement("20261216-150000-court")
(d7 / "meta.json").unlink()
with wave.open(str(d7 / "micro.wav"), "wb") as w:  # 2 s : trop court, comme un enregistrement normal
    w.setnchannels(1), w.setsampwidth(2), w.setframerate(config.TAUX)
    w.writeframes(np.zeros(2 * config.TAUX, np.int16).tobytes())
(d7 / "systeme.wav").unlink()
app.App._recuperer_interrompus(a)
meta = json.loads((d6 / "meta.json").read_text(encoding="utf-8")) if (d6 / "meta.json").exists() else {}
verifier("l'appel interrompu est remis en file, avec son heure et sa durée",
         meta.get("debut", "").startswith("2026-12-16T14:00:52") and round(meta.get("duree", 0)) == 20)
verifier("un bout de 2 s n'est pas remis en file", not (d7 / "meta.json").exists())
a._passage_file()
verifier("et il est transcrit", not d6.exists())

print("9. disque plein pendant la transcription")
import errno  # noqa: E402
d8 = enregistrement("e8")
notifications.clear()
transcription._ecrire = lambda *x, **k: (_ for _ in ()).throw(OSError(errno.ENOSPC, "No space left on device"))
a._passage_file()
verifier("l'enregistrement attend, la personne sait que c'est le disque",
         d8.exists() and a.blocage == "disque" and len(notifications) == 1 and "Disque plein" in notifications[0])
transcription._ecrire = vraie_ecriture
a._passage_file()
verifier("la place revenue, la transcription passe", not d8.exists() and a.blocage is None)

import shutil  # noqa: E402
shutil.rmtree(racine, ignore_errors=True)
print("\nTout est bon." if ok else "\nDES ÉCHECS.")
sys.exit(0 if ok else 1)
