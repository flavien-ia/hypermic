"""Petites fenêtres en haut à droite de l'écran. Version Mac.

Tk ne peut tourner que dans le fil principal sur Mac, qui est déjà pris par
l'icône de la barre des menus : la fenêtre est donc dessinée par l'exécutable
de HyperMic.app (rôle « alerte »), qui la montre sans prendre le focus,
au-dessus des visios en plein écran, et renvoie le bouton choisi.
"""
import json
import logging
import subprocess
import threading

from ..langue import t
from . import aide

log = logging.getLogger("hypermic")


def _fenetre(couleur, titre, lignes, boutons, duree_s, a_l_expiration=None):
    """lignes : [(texte, style)] ; boutons : [(libellé, action)], le dernier est le bouton principal."""
    demande = {"titre": titre, "couleur": couleur, "lignes": [list(l) for l in lignes],
               "boutons": [b for b, _ in boutons], "duree": duree_s}
    try:
        r = subprocess.run([aide.binaire(), "alerte", json.dumps(demande, ensure_ascii=False)],
                           capture_output=True, text=True, timeout=duree_s + 30)
        reponse = r.stdout.strip()
    except Exception:
        log.exception("Fenêtre « %s » impossible", titre)
        return
    action = dict(boutons).get(reponse) if reponse != "expire" else a_l_expiration
    if action:
        action()


def _lancer(*args):
    threading.Thread(target=_fenetre, args=args, daemon=True, name="fenetre").start()


def afficher(application, annuler, compris=None):
    """Début d'un enregistrement. Sans bloquer l'appelant."""
    _lancer(
        "rouge",
        t("Enregistrement en cours ({source})", source=application),
        [(t("Pense à prévenir tes interlocuteurs :"), "texte"),
         (t("« Je garde une transcription de l'échange pour mes notes, ça vous va ? »"), "citation")],
        [(t("Ne pas enregistrer"), annuler), (t("Compris"), compris)],
        15,
    )


def question(titre, message, enregistrer, ignorer, expirer=None):
    """Visio vue sans enregistrement : demander. Sans réponse en 2 min, on n'enregistre pas."""
    _lancer(
        "orange",
        titre,
        [(message, "texte")],
        [(t("Pas cette fois"), ignorer), (t("Enregistrer"), enregistrer)],
        120,
        expirer or ignorer,
    )


def message(titre, texte):
    """Une information importante (disque plein) : reste jusqu'au clic, 30 min au plus."""
    _lancer("rouge", titre, [(texte, "texte")], [(t("Compris"), None)], 1800)
