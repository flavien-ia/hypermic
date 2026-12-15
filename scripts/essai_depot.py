"""Essai du dossier de dépôt et du nommage des voix, sans téléphone.

1. Règles de nommage sur des cas fabriqués (aucun appel réseau).
2. Deux fichiers m4a (le format du dictaphone de l'iPhone) fabriqués avec la synthèse
   vocale d'ElevenLabs : une conversation à deux voix, puis une voix seule. Chacun passe
   dans la vraie chaîne `traiter_fichier`, avec sortie dans un dossier d'essai.

    uv run python scripts/essai_depot.py <dossier d'essai>
"""
import os
import subprocess
import sys
import wave
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["HYPERMIC_LANGUE"] = "fr"  # les textes attendus sont en français, quel que soit l'ordinateur
from hypermic import config, transcription as t  # noqa: E402

sortie = Path(sys.argv[1])
config.SORTIE = sortie
config.DEPOT = sortie / "A transcrire"
for d in (config.DEPOT,):
    d.mkdir(parents=True, exist_ok=True)


def mots(*voix):
    return [{"type": "word", "speaker_id": v, "start": i * 0.5, "end": i * 0.5 + 0.4, "text": "x"} for i, v in enumerate(voix)]


print("1. Règles de nommage")
parole = np.ones(100, bool)
deux = mots("s0", "s0", "s0", "s1", "s1", "s1")
cas = [
    ("pièce, deux voix, rien ne les distingue", t._nommer_voix(deux, parole, [], separable=False)),
    ("pièce, une seule voix (dictée)", t._nommer_voix(mots("s0", "s0", "s0"), parole, [], separable=False)),
    ("fichier déposé, trois voix", t._nommer_voix(mots("s0", "s1", "s2"), None, [], separable=False)),
    ("visio, la voix s1 domine le micro", t._nommer_voix(deux, np.array([False] * 15 + [True] * 85), [], separable=True)),
]
for nom, noms in cas:
    print(f"   {nom:45} {noms}")

print("2. Fichiers déposés")
CLE = os.environ["ELEVENLABS_API_KEY"]
voix = [v["voice_id"] for v in requests.get("https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": CLE}, timeout=30).json()["voices"]
        if v.get("category") == "premade"][:2]


def dire(voice, texte):
    r = requests.post(f"https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=pcm_16000",
                      headers={"xi-api-key": CLE}, json={"text": texte, "model_id": "eleven_multilingual_v2"}, timeout=120)
    r.raise_for_status()
    return np.frombuffer(r.content, dtype=np.int16)


def deposer(nom, repliques):
    morceaux = []
    for v, texte in repliques:
        morceaux += [dire(voix[v], texte), np.zeros(int(0.5 * config.TAUX), np.int16)]
    wav = sortie / "tmp.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(config.TAUX)
        w.writeframes(np.concatenate(morceaux).tobytes())
    cree = (datetime.now(timezone.utc) - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
    cible = config.DEPOT / nom
    subprocess.run([t.FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-i", str(wav), "-c:a", "aac", "-b:a", "64k",
                    "-metadata", f"creation_time={cree}", str(cible)], check=True)
    wav.unlink()
    return cible


f1 = deposer("Rdv Dupont.m4a", [(0, "Bonjour monsieur Dupont, merci de nous recevoir."),
                                (1, "Avec plaisir. Parlons du budget de la formation."),
                                (0, "Très bien, je vous propose un devis pour trois jours.")])
f2 = deposer("Nouvel enregistrement 12.m4a", [(0, "Note pour moi : relancer Alex mardi au sujet de la démo.")])

for f in (f1, f2):
    print(f"\n--- {f.name}")
    md = t.traiter_fichier(f)
    texte = md.read_text(encoding="utf-8")
    for ligne in texte.splitlines():
        if ligne.startswith(("voix:", "reunion:", "fichier_origine:", "# ", "**")):
            print("   ", ligne[:130])
    print("    original retiré :", not f.exists(), "| audio archivé :", any(md.parent.glob("audio.*")))
