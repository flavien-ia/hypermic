"""Essai des briques Mac, une par une, avant de lancer l'outil.

    uv run python mac/essai_mac.py [processus|capture|alerte|onglets]   (sans argument : tout)

- processus : qui utilise le micro ou le son en ce moment (Core Audio) ;
- capture   : 8 s d'enregistrement pendant que le Mac parle (say) : la piste
              « son de l'ordinateur » doit entendre la voix, le micro aussi
              s'il est près des haut-parleurs ;
- alerte    : la petite fenêtre en haut à droite, cliquer un bouton ;
- onglets   : titres des onglets des navigateurs ouverts, fenêtres Zoom et Teams.

Les autorisations demandées par macOS pendant l'essai sont à accepter : elles
sont données à HyperMic.app et serviront à l'outil.
"""
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from hypermic import MAC  # noqa: E402

if not MAC:
    sys.exit("Cet essai est pour Mac.")

from hypermic.mac import aide, applescript, avertissement, enregistreur, vigie  # noqa: E402


def processus():
    print("Programmes qui utilisent le micro ou le son :")
    for p in aide.processus():
        print(f"  {'micro ' if p['entree'] else '      '}{'son ' if p['sortie'] else '    '} {aide.cle(p)}")


def capture():
    dossier = Path(tempfile.mkdtemp(prefix="hypermic-essai-"))
    enr = enregistreur.Enregistrement(dossier)
    time.sleep(1.5)
    subprocess.run(["say", "-v", "Thomas", "Bonjour, ceci est un essai de HyperMic. "
                    "Si tu entends cette phrase, le son de l'ordinateur est bien capté."])
    time.sleep(1.5)
    peripheriques = enr.arreter()
    print("Périphériques :", peripheriques)
    for nom in ("micro", "systeme"):
        with wave.open(str(dossier / f"{nom}.wav")) as w:
            d = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        crete = int(np.abs(d).max()) if len(d) else 0
        print(f"  {nom:8s} {len(d) / 16000:5.1f} s, crête {crete:5d}, parole {enr.pistes[0 if nom == 'micro' else 1].voix_s:.1f} s")
    print("Fichiers :", dossier)
    print("Attendu : deux pistes de même durée (8 à 10 s) ; « systeme » avec de la parole.")


def alerte():
    fait = []
    avertissement._fenetre("orange", "Essai de HyperMic", [("Clique sur un bouton.", "texte")],
                           [("Non", lambda: fait.append("Non")), ("Oui", lambda: fait.append("Oui"))], 30,
                           lambda: fait.append("expiré"))
    print("Réponse :", fait)


def onglets():
    print("Onglets :", applescript.onglets())
    print("Visios repérées :", vigie.visios_ouvertes())


essais = {"processus": processus, "capture": capture, "alerte": alerte, "onglets": onglets}
for nom in sys.argv[1:] or essais:
    print(f"\n== {nom} ==")
    essais[nom]()
