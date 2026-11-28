"""Quels programmes font entendre quelque chose ? Version Mac.

Sous Windows, chaque session de lecture donne son niveau sonore. Core Audio dit
seulement qui joue du son, pas à quel volume : une visio joue souvent du
silence dès qu'on y entre. On ne compte donc un programme que si, en plus, la
piste « son de l'ordinateur » de l'enregistrement en cours vient d'entendre
quelqu'un (signalé par enregistreur.Piste).
"""
import os
import time

from . import aide

# Dernier instant (horloge monotone) où la piste du son de l'ordinateur a entendu une voix.
dernier_son_systeme = None
RECENT = 5  # s


def programmes_qui_jouent(seuil=None):
    if dernier_son_systeme is None or time.monotonic() - dernier_son_systeme > RECENT:
        return []
    moi = os.getpid()
    return sorted({aide.cle(p) for p in aide.processus() if p.get("sortie") and p.get("pid") != moi})


def programmes_au_micro():
    moi = os.getpid()
    return sorted({aide.cle(p) for p in aide.processus() if p.get("entree") and p.get("pid") != moi})
