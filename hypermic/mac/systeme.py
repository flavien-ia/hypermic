"""Ce que l'application demande au système, version Mac."""
import contextlib
import fcntl
import logging
import subprocess

from .. import config
from . import applescript

log = logging.getLogger("hypermic")


def ouvrir(chemin):
    subprocess.run(["open", str(chemin)])


def contexte_vigie():
    return contextlib.nullcontext()


def preparer_icone():
    """Pas d'icône dans le Dock : seulement le rond de la barre des menus."""
    try:
        import AppKit
        AppKit.NSApplication.sharedApplication().setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)
    except Exception:
        log.exception("Réglage de l'icône impossible")


def sur_le_fil_principal(fonction):
    """AppKit ne se touche que depuis le fil principal, où tourne l'icône."""
    from PyObjCTools import AppHelper
    AppHelper.callAfter(fonction)


def notifier(icone, texte):
    texte = texte.replace("\\", "\\\\").replace('"', '\\"')
    applescript.executer(f'display notification "{texte}" with title "{config.NOM_OUTIL}"')


def instance_unique():
    """Un verrou à garder tant que l'outil tourne, ou None s'il tourne déjà."""
    config.DONNEES.mkdir(parents=True, exist_ok=True)
    f = open(config.DONNEES / "instance.lock", "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def deja_lance():
    try:
        notifier(None, f"{config.NOM_OUTIL} tourne déjà : c'est le rond dans la barre des menus.")
    except Exception:
        pass
