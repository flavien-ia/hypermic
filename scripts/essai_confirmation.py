"""Essai de la confirmation d'entrée dans la réunion, sans visio réelle.

1. Salle d'attente : micro pris par Chrome, la visio ne fait rien entendre,
   micro rendu. Attendu : enregistrement jeté, pas d'avertissement.
2. Vraie réunion : la visio fait entendre quelqu'un au bout de ~10 s.
   Attendu : avertissement à ce moment-là, enregistrement gardé, début coupé.
3. Note vocale WhatsApp sans son entendu : gardée.

    uv run python scripts/essai_confirmation.py
"""
import os
import json
import shutil
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["HYPERMIC_LANGUE"] = "fr"  # les textes attendus sont en français, quel que soit l'ordinateur
from hypermic import agenda, app, avertissement, config, micro, sessions_audio, vigie  # noqa: E402
# Jamais la vraie file d'attente : l'essai vide la file à la fin, et effacerait un vrai enregistrement
# qui attend sa transcription (arrivé le 16/12/2026).
import tempfile as _tempfile  # noqa: E402
config.FILE = Path(_tempfile.mkdtemp(prefix="hypermic-essai-file-"))
from hypermic.enregistreur import Enregistrement  # noqa: E402

config.FIN_APRES = 2
config.MARGE_AVANT = 3
CHROME = "C:#Program Files#Google#Chrome#Application#chrome.exe"
WHATSAPP = "C:#Program Files#WindowsApps#5319275A.WhatsAppDesktop_cv1g1gvanyjgm#WhatsApp.exe"

etat = {"micro": [], "joue": []}
avertissements = []
micro.applications_au_micro = lambda ex: list(etat["micro"])
micro.nom_lisible = lambda a: "WhatsApp" if "WhatsApp" in a else "Google Meet"
micro.fenetre_au_premier_plan = lambda: ""
sessions_audio.programmes_qui_jouent = lambda: list(etat["joue"])
vigie.visios_ouvertes = lambda: {}
agenda.reunion_en_cours = lambda *a, **k: None
avertissement.afficher = lambda nom, *a: avertissements.append(nom)


class Faux:
    def __getattr__(self, n):
        return lambda *a, **k: None


a = app.App()
a.icone = Faux()
threading.Thread(target=a._surveiller, daemon=True).start()


def appel(source, duree, son_apres=None):
    etat["micro"], etat["joue"] = [source], []
    t0 = time.monotonic()
    while time.monotonic() - t0 < duree:
        if son_apres is not None and time.monotonic() - t0 >= son_apres:
            etat["joue"] = [source]
        time.sleep(0.5)
    etat["micro"], etat["joue"] = [], []
    time.sleep(6)


def file():
    sortie = []
    for d in a._en_attente():
        m = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        sortie.append((m["application"], round(m["duree"]), round(m["debut_utile"])))
        shutil.rmtree(d)
    return sortie


appel(CHROME, 12)
print("1. salle d'attente | avertissements :", avertissements, "| en file :", file())
appel(CHROME, 20, son_apres=10)
print("2. vraie réunion   | avertissements :", avertissements, "| en file (app, durée, coupé) :", file())
avertissements.clear()
appel(WHATSAPP, 12)
print("3. note vocale     | avertissements :", avertissements, "| en file :", file())

# 4. Conférence devant un public muet : la visio ne fait rien entendre, mais l'utilisateur
#    parle plus de VOIX_MIN au total (simulé : 70 s de parole, première à 5 s).
avertissements.clear()
Enregistrement.voix = lambda self: (70.0, 5.0)
appel(CHROME, 12)
print("4. public muet     | avertissements :", avertissements, "| en file (app, durée, coupé) :", file())
