"""Essai de capture réelle : enregistre 6 s pendant qu'un bip discret passe dans
la sortie audio, puis mesure ce que chaque piste a reçu.

    uv run python scripts/essai_capture.py <dossier>
"""
import os
import sys
import threading
import time
import wave
from pathlib import Path

import numpy as np
import soundcard as sc

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["HYPERMIC_LANGUE"] = "fr"  # les textes attendus sont en français, quel que soit l'ordinateur
from hypermic.enregistreur import Enregistrement  # noqa: E402

dossier = Path(sys.argv[1])
dossier.mkdir(parents=True, exist_ok=True)
enr = Enregistrement(dossier)
time.sleep(2)
t = np.arange(int(48000 * 2)) / 48000
sc.default_speaker().play((0.05 * np.sin(2 * np.pi * 440 * t)).astype(np.float32), samplerate=48000)
time.sleep(2)
print("périphériques :", enr.arreter(), "durée", round(enr.duree(), 1))
for nom in ("micro", "systeme"):
    with wave.open(str(dossier / f"{nom}.wav")) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(float)
    sec = [round(20 * np.log10(np.sqrt((x[i:i + 16000] ** 2).mean()) + 1)) for i in range(0, len(x), 16000)]
    print(nom, f"{len(x) / 16000:.1f} s", "dB par seconde :", sec)
