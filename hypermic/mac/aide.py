"""L'exécutable de HyperMic.app (mac/main.swift), qui fait ce que Python ne sait pas faire sur Mac.

Le lanceur de l'application pose HYPERMIC_HELPER sur son propre chemin :
tout ce qui passe par lui hérite des autorisations données à HyperMic
(micro, son du système, pilotage des navigateurs).
"""
import json
import os
import subprocess

from .. import config

APP = config.RACINE / "mac" / "build" / "HyperMic.app"


def binaire():
    return os.environ.get("HYPERMIC_HELPER") or str(APP / "Contents" / "MacOS" / "HyperMic")


def processus():
    """Programmes qui utilisent le micro ou jouent du son : [{pid, bundle, chemin, entree, sortie}]."""
    r = subprocess.run([binaire(), "processus"], capture_output=True, text=True, timeout=10)
    return json.loads(r.stdout or "[]")


def cle(p):
    """Clé d'un programme, comparée aux exclusions et lue par nom_lisible : « bundle#chemin »."""
    return f"{p.get('bundle') or ''}#{p.get('chemin') or ''}"
