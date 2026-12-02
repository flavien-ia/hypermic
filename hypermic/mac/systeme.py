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


def corbeille(chemin):
    """Déplace un fichier ou un dossier dans la Corbeille du Mac (récupérable à la main)."""
    import shutil
    from pathlib import Path
    chemin = Path(chemin)
    poubelle = Path.home() / ".Trash"
    cible, n = poubelle / chemin.name, 2
    while cible.exists():
        cible = poubelle / f"{chemin.name} {n}"
        n += 1
    shutil.move(str(chemin), str(cible))


# Place du rond dans la barre des menus. macOS pose une nouvelle icône à gauche
# des autres ; quand le micro est pris, son indicateur (le micro orange) s'ajoute
# à droite et pousse tout vers la gauche, et sur un Mac à encoche l'icône la plus
# à gauche disparaît derrière l'encoche. On demande donc la place la plus à droite
# (position 0 : la distance au bord droit), une seule fois : si la personne la
# déplace ensuite (Commande + glisser), macOS retient son choix sous ce nom.
NOM_ICONE = "HyperMic"
CLE_POSITION = f"NSStatusItem Preferred Position {NOM_ICONE}"


def avant_icone():
    """À appeler avant de créer l'icône : sa place par défaut, tout à droite."""
    try:
        from Foundation import NSUserDefaults
        reglages = NSUserDefaults.standardUserDefaults()
        if reglages.objectForKey_(CLE_POSITION) is None:
            reglages.setDouble_forKey_(0.0, CLE_POSITION)
    except Exception:
        log.exception("Place de l'icône impossible à régler")


def apres_icone(icone):
    """Donne un nom à l'icône : macOS lit alors la place retenue sous ce nom (fil principal)."""
    try:
        icone._status_item.setAutosaveName_(NOM_ICONE)
    except Exception:
        log.exception("Nom de l'icône impossible à poser")


def relancer_apres_maj():
    """Le LaunchAgent relance l'outil quand il sort sur ce code (KeepAlive sur erreur)."""
    import miseajour
    return miseajour.CODE_RELANCE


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
