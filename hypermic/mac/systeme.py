"""Ce que l'application demande au système, version Mac."""
import contextlib
import fcntl
import logging
import subprocess

from .. import config, langue
from ..langue import t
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


def apres_icone(icone, double_clic=None):
    """Donne un nom à l'icône : macOS lit alors la place retenue sous ce nom (fil principal).
    Sur Mac, un clic ouvre le menu (pas de double-clic dans la barre des menus) : `double_clic` est ignoré."""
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


def _trousseau(commande):
    """Une commande de `security` donnée sur l'entrée standard : un mot de passe passé en argument
    se verrait dans la liste des programmes."""
    return subprocess.run(["security", "-i"], input=commande + "\n", capture_output=True, text=True)


def _entre_guillemets(s):
    if any(c in s for c in "\r\n\0"):
        raise ValueError("retour à la ligne refusé")
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def ecrire_secret(nom, compte, valeur):
    """Garde un mot de passe dans le Trousseau du Mac."""
    _trousseau(f"add-generic-password -U -s {_entre_guillemets(nom)} -a {_entre_guillemets(compte)} -w {_entre_guillemets(valeur)}")
    if lire_secret(nom, compte) != valeur:
        raise OSError("le Trousseau n'a pas gardé le mot de passe")


def lire_secret(nom, compte):
    """Le mot de passe gardé pour ce compte, ou None."""
    r = subprocess.run(["security", "find-generic-password", "-s", nom, "-a", compte, "-w"], capture_output=True, text=True)
    return r.stdout.rstrip("\n") or None if r.returncode == 0 else None


def effacer_secret(nom, compte):
    subprocess.run(["security", "delete-generic-password", "-s", nom, "-a", compte], capture_output=True)


# Le lanceur de ~/Applications : une petite application AppleScript, que Spotlight et le
# Launchpad trouvent. Elle ne lance pas l'outil elle-même : elle réveille le LaunchAgent,
# qui le démarre sous l'identité de HyperMic.app (les autorisations restent les siennes)
# et le relance s'il s'arrête sur une erreur. S'il tourne déjà, elle le dit.
VERSION_LANCEUR = "2"
SCRIPT_LANCEUR = """set agent to "gui/" & (do shell script "id -u") & "/fr.hypermic"
try
  do shell script "launchctl print " & agent & " | grep -q 'state = running'"
  display notification "@DEJA@" with title "HyperMic"
on error
  try
    do shell script "launchctl kickstart " & agent
  on error
    display alert "@ABSENT@" message "@ABSENT_AIDE@"
  end try
end try
"""


def _script_lanceur():
    """Le script dans la langue de la personne (aucun de ces textes ne contient de guillemet droit)."""
    return (SCRIPT_LANCEUR.replace("@DEJA@", t("HyperMic tourne déjà : c'est le rond dans la barre des menus."))
            .replace("@ABSENT@", t("HyperMic n'est pas installé pour démarrer tout seul."))
            .replace("@ABSENT_AIDE@", t("Relance l'installation : bash mac/installer.sh, dans le dossier de HyperMic.")))


def poser_lanceur():
    """HyperMic dans ~/Applications, refait s'il manque ou si le script a changé."""
    import plistlib
    import shutil
    import tempfile
    from pathlib import Path
    app = Path.home() / "Applications" / f"{config.NOM_OUTIL}.app"
    info = app / "Contents" / "Info.plist"
    try:
        if plistlib.loads(info.read_bytes()).get("RVLanceur") == f"{VERSION_LANCEUR}-{langue.courante()}":
            return
    except (OSError, ValueError):
        pass
    with tempfile.TemporaryDirectory() as d:
        neuf = Path(d) / app.name
        subprocess.run(["osacompile", "-o", str(neuf), "-e", _script_lanceur()], check=True, capture_output=True)
        reglages = plistlib.loads((neuf / "Contents" / "Info.plist").read_bytes())
        reglages.update({"CFBundleName": config.NOM_OUTIL, "CFBundleDisplayName": config.NOM_OUTIL,
                         "CFBundleIdentifier": "fr.hypermic.lanceur", "LSUIElement": True,
                         "RVLanceur": f"{VERSION_LANCEUR}-{langue.courante()}"})
        (neuf / "Contents" / "Info.plist").write_bytes(plistlib.dumps(reglages))
        icone = config.RACINE / "assets" / "hypermic.icns"
        if icone.is_file():
            shutil.copy(icone, neuf / "Contents" / "Resources" / "applet.icns")
        # L'application a changé après sa compilation : la signer de nouveau (signature locale).
        subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(neuf)], check=True, capture_output=True)
        app.parent.mkdir(exist_ok=True)
        if app.exists():
            shutil.rmtree(app)
        shutil.move(str(neuf), str(app))
    log.info("Lanceur posé : %s", app)


def deja_lance():
    try:
        notifier(None, t("HyperMic tourne déjà : c'est le rond dans la barre des menus."))
    except Exception:
        pass
