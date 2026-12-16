"""Essai du filet de sécurité sans visio réelle ni fenêtre à l'écran.

Simule : un onglet Meet ouvert alors que la détection du micro est en panne
(aucune application vue au micro). Attendu : une question après le délai,
« Enregistrer » accepté, enregistrement en mode « vigie », puis arrêt quand
l'onglet se ferme. Puis : une réunion d'agenda sans onglet, question déclinée,
et pas de seconde question pour la même réunion.

    uv run python scripts/essai_vigie.py
"""
import os
import shutil
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["HYPERMIC_LANGUE"] = "fr"  # les textes attendus sont en français, quel que soit l'ordinateur
from hypermic import agenda, app, avertissement, config, micro, vigie  # noqa: E402
# Jamais la vraie file d'attente : l'essai vide la file à la fin, et effacerait un vrai enregistrement
# qui attend sa transcription (arrivé le 16/12/2026).
import tempfile as _tempfile  # noqa: E402
config.FILE = Path(_tempfile.mkdtemp(prefix="hypermic-essai-file-"))

config.VIGIE = 1
config.VIGIE_RAPIDE = 1
config.VIGIE_DELAI = 2
config.FIN_VIGIE = 3
config.AGENDA_INTERVALLE = 1
config.AGENDA_DELAI = 0

etat = {"visios": {}, "reunions": [], "reponse": True}
questions = []
micro.applications_au_micro = lambda ex: []          # détection du micro en panne
vigie.visios_ouvertes = lambda: dict(etat["visios"])
agenda.reunions_en_cours = lambda *a: list(etat["reunions"])
agenda.reunion_en_cours = lambda *a, **k: None
avertissement.afficher = lambda *a: None


def question(titre, message, oui, non, expirer=None):
    questions.append(titre)
    threading.Thread(target=oui if etat["reponse"] else non, daemon=True).start()


avertissement.question = question


class Faux:
    def __getattr__(self, n):
        return lambda *a, **k: None


a = app.App()
a.icone = Faux()
threading.Thread(target=a._surveiller, daemon=True).start()
threading.Thread(target=a._veiller, daemon=True).start()

etat["visios"] = {"Google Meet": "Meet - abc-defg-hij"}
time.sleep(6)
print("1. question posée :", questions, "| enregistre :", a.enr is not None, "| mode :", a.mode)
etat["visios"] = {}
time.sleep(8)
print("2. après fermeture de l'onglet, enregistre encore :", a.enr is not None)
for d in a._en_attente():
    print("   en file :", d.name)
    shutil.rmtree(d)

maintenant = datetime.now(timezone.utc)
etat["reponse"] = False
etat["reunions"] = [{"id": "r1", "titre": "Hyperpoint MAEP", "debut": maintenant - timedelta(minutes=5),
                     "fin": maintenant + timedelta(minutes=30), "participants": ["Alex"]}]
time.sleep(4)
print("3. question agenda :", questions[1:], "| enregistre :", a.enr is not None)
time.sleep(4)
print("4. pas de seconde question pour la même réunion :", len(questions) == 2)
