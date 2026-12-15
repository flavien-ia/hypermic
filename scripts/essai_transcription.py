"""Essai de bout en bout sans visio réelle.

Fabrique un faux appel avec la synthèse vocale d'ElevenLabs : une voix sur la
piste micro (l'utilisateur), deux voix sur la piste système (les autres), plus un
écho des autres dans le micro (comme en haut-parleurs). Puis le fait passer
dans la vraie chaîne de transcription, avec une sortie dans un dossier d'essai.

    uv run python scripts/essai_transcription.py <dossier de sortie>
"""
import json
import os
import sys
import wave
from datetime import datetime
from pathlib import Path

import numpy as np
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["HYPERMIC_LANGUE"] = "fr"  # les textes attendus sont en français, quel que soit l'ordinateur
from hypermic import agenda, config, transcription  # noqa: E402

sortie = Path(sys.argv[1])
config.SORTIE = sortie
sortie.mkdir(parents=True, exist_ok=True)

CLE = os.environ["ELEVENLABS_API_KEY"]
voix = requests.get("https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": CLE}, timeout=30).json()["voices"]
premades = [v["voice_id"] for v in voix if v.get("category") == "premade"][:3]


def dire(voice, texte):
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=pcm_16000",
        headers={"xi-api-key": CLE},
        json={"text": texte, "model_id": "eleven_multilingual_v2"},
        timeout=120,
    )
    r.raise_for_status()
    return np.frombuffer(r.content, dtype=np.int16)


repliques = [
    ("micro", 0, "Bonjour à tous, merci d'être là. On fait le point sur l'atelier de jeudi."),
    ("systeme", 1, "Bonjour, merci. De notre côté, la salle est réservée et les participants sont confirmés."),
    ("systeme", 2, "Petite question : est-ce qu'on prévoit une pause déjeuner sur place ?"),
    ("micro", 0, "Oui, une heure, et on reprend à quatorze heures avec les cas pratiques."),
    ("systeme", 1, "Parfait, je transmets au traiteur dès aujourd'hui."),
]

micro_piste, sys_piste = [], []
for piste, v, texte in repliques:
    son = dire(premades[v], texte)
    blanc = np.zeros(int(0.6 * config.TAUX), np.int16)
    if piste == "micro":
        micro_piste += [son, blanc]
        sys_piste += [np.zeros_like(son), blanc]
    else:
        sys_piste += [son, blanc]
        micro_piste += [(son * 0.1).astype(np.int16), blanc]  # écho des haut-parleurs

dossier = sortie / "file-essai"
dossier.mkdir(parents=True, exist_ok=True)
for nom, morceaux in (("micro", micro_piste), ("systeme", sys_piste)):
    bruit = (np.random.randn(sum(len(m) for m in morceaux)) * 30).astype(np.int16)
    with wave.open(str(dossier / f"{nom}.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(config.TAUX)
        w.writeframes((np.concatenate(morceaux) + bruit).tobytes())

duree = sum(len(m) for m in micro_piste) / config.TAUX
(dossier / "meta.json").write_text(json.dumps({
    "debut": datetime.now().astimezone().isoformat(),
    "duree": duree,
    "application": "Essai",
    "reunion": {"titre": "Essai de transcription", "participants": []},
}), encoding="utf-8")

print("agenda maintenant :", agenda.reunion_en_cours())
md = transcription.traiter(dossier)
print(md)
print(md.read_text(encoding="utf-8"))
