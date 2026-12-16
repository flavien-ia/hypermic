"""Essai : une note vocale WhatsApp Web ne déclenche pas l'enregistrement, une visio oui.

Simule Chrome qui tient le micro, avec successivement WhatsApp puis Meet au premier plan.

    uv run python scripts/essai_whatsapp.py
"""
import os
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["HYPERMIC_LANGUE"] = "fr"  # les textes attendus sont en français, quel que soit l'ordinateur
from hypermic import app, avertissement, config, micro, sessions_audio, vigie  # noqa: E402
# Jamais la vraie file d'attente : l'essai vide la file à la fin, et effacerait un vrai enregistrement
# qui attend sa transcription (arrivé le 16/12/2026).
import tempfile as _tempfile  # noqa: E402
config.FILE = Path(_tempfile.mkdtemp(prefix="hypermic-essai-file-"))

CHROME = "C:#Program Files#Google#Chrome#Application#chrome.exe"
ZOOM = "C:#Users#moi#AppData#Roaming#Zoom#bin#Zoom.exe"

config.FIN_APRES = 2
etat = {"micro": [], "premier_plan": ""}
micro.applications_au_micro = lambda ex: list(etat["micro"])
micro.fenetre_au_premier_plan = lambda: etat["premier_plan"]
micro.adresse_au_premier_plan = lambda: etat.get("adresse", "")
micro.nom_lisible = lambda a: "Google Meet"
sessions_audio.programmes_qui_jouent = lambda: []
vigie.visios_ouvertes = lambda: {}
avertissement.afficher = lambda *a: None


class Faux:
    def __getattr__(self, n):
        return lambda *a, **k: None


a = app.App()
a.icone = Faux()
threading.Thread(target=a._surveiller, daemon=True).start()


def cas(titre, apps, premier_plan, attente=7):
    etat["micro"], etat["premier_plan"] = apps, premier_plan
    time.sleep(attente)
    demarre = a.enr is not None
    etat["micro"] = []
    time.sleep(8)
    # Un enregistrement démarré est arrêté puis jeté (rien entendu) : on le nettoie.
    for d in a._en_attente():
        import shutil
        shutil.rmtree(d, ignore_errors=True)
    print(f"{titre:55} enregistrement démarré : {demarre}")


cas("1. note vocale (Chrome, onglet WhatsApp au premier plan)", [CHROME], "(2) WhatsApp - Google Chrome")
cas("2. visio Meet (Chrome, onglet Meet au premier plan)", [CHROME], "Meet - abc-defg-hij - Google Chrome")
cas("3. Zoom (application) pendant que WhatsApp est devant", [ZOOM], "WhatsApp - Google Chrome")
cas("4. note vocale de nouveau, après la visio", [CHROME], "WhatsApp - Google Chrome")
