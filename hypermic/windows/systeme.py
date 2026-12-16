"""Ce que l'application demande au système, version Windows."""
import logging
import os
import threading

import uiautomation as auto
import win32api
import win32event
import winerror

log = logging.getLogger("hypermic")


def ouvrir(chemin):
    os.startfile(chemin)


def contexte_vigie():
    """Le fil du filet de sécurité lit les onglets par l'UI Automation, à initialiser dans ce fil."""
    return auto.UIAutomationInitializerInThread()


def preparer_icone():
    pass


def corbeille(chemin):
    """Envoie un fichier ou un dossier à la Corbeille de Windows (récupérable)."""
    from win32com.shell import shell, shellcon
    drapeaux = shellcon.FOF_ALLOWUNDO | shellcon.FOF_NOCONFIRMATION | shellcon.FOF_SILENT | shellcon.FOF_NOERRORUI
    code, abandon = shell.SHFileOperation((0, shellcon.FO_DELETE, str(chemin), None, drapeaux, None, None))
    if code or abandon:
        raise OSError(f"mise à la corbeille impossible (code {code})")


def avant_icone():
    pass


def apres_icone(icone, double_clic=None):
    """Double-clic sur l'icône : `double_clic` (la page Mes visios). Le simple clic gauche ne fait
    plus rien : pystray y lançait l'action par défaut, et un clic de trop arrêtait un enregistrement.
    Le clic droit ouvre toujours le menu."""
    from pystray._util import win32 as w
    WM_LBUTTONDBLCLK = 0x0203
    origine = icone._message_handlers.get(w.WM_NOTIFY)
    if origine is None:
        return

    def notifier_clic(wparam, lparam):
        if lparam == WM_LBUTTONDBLCLK:
            if double_clic:
                double_clic()
            return 0
        if lparam == w.WM_LBUTTONUP:
            return 0
        return origine(wparam, lparam)

    icone._message_handlers[w.WM_NOTIFY] = notifier_clic


def relancer_apres_maj():
    """Lance la nouvelle instance, qui attend la fin de celle-ci (et installe la mise à jour s'il y en a une).
    Sert aussi à « Relancer », dans le menu.

    Détachée de tout : ni console, ni lien avec la tâche planifiée qui a lancé l'outil."""
    import subprocess
    import sys
    from .. import config
    commande = [sys.executable, str(config.RACINE / "hypermic.pyw"), "--apres-maj", str(os.getpid())]
    base = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    for drapeaux in (base | subprocess.CREATE_BREAKAWAY_FROM_JOB, base):
        try:
            subprocess.Popen(commande, cwd=config.RACINE, creationflags=drapeaux, close_fds=True)
            return 0
        except OSError:
            log.debug("Lancement détaché impossible avec ces drapeaux", exc_info=True)
    log.error("Relance après mise à jour impossible : la veille relancera l'outil dans 10 min au plus")
    return 0


_VERROU_ICONE = threading.RLock()


def sur_le_fil_principal(fonction):
    """pystray sous Windows accepte les mises à jour depuis n'importe quel fil, mais pas deux à la fois :
    deux changements d'icône simultanés perdent des ressources graphiques de Windows (une icône chargée
    jamais rendue), et, le stock de 10 000 épuisé, tout changement d'icône échoue. Vu après deux jours
    d'animation, le 16/12/2026 : la transcription s'était arrêtée avec. Les mises à jour passent donc une
    à une."""
    with _VERROU_ICONE:
        fonction()


def notifier(icone, texte):
    icone.notify(texte, "HyperMic")


def instance_unique():
    """Un verrou à garder tant que l'outil tourne, ou None s'il tourne déjà."""
    mutex = win32event.CreateMutex(None, False, "Global\\hypermic")
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        return None
    return mutex


def ecrire_secret(nom, compte, valeur):
    """Garde un mot de passe dans le Gestionnaire d'identification de Windows (chiffré, lié à la session)."""
    import win32cred
    win32cred.CredWrite({"Type": win32cred.CRED_TYPE_GENERIC, "TargetName": nom, "UserName": compte,
                         "CredentialBlob": valeur, "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE}, 0)


def lire_secret(nom, compte):
    """Le mot de passe gardé pour ce compte, ou None."""
    import pywintypes
    import win32cred
    try:
        c = win32cred.CredRead(nom, win32cred.CRED_TYPE_GENERIC, 0)
    except pywintypes.error:
        return None
    return c["CredentialBlob"].decode("utf-16-le") if c["UserName"] == compte else None


def effacer_secret(nom, compte):
    import pywintypes
    import win32cred
    try:
        win32cred.CredDelete(nom, win32cred.CRED_TYPE_GENERIC, 0)
    except pywintypes.error:
        pass  # déjà absent


def poser_lanceur():
    """HyperMic dans le menu Démarrer : la recherche de Windows le trouve, on peut l'y épingler.

    Fait au démarrage et non par l'installeur : lancé depuis Claude Desktop (paquet MSIX),
    l'installeur verrait ses écritures dans AppData, où vit le menu Démarrer, redirigées vers
    un dossier privé. L'outil, lancé par le Planificateur, écrit au vrai endroit. Le raccourci
    lance l'outil comme celui du bureau (parent : l'Explorateur), ou dit qu'il tourne déjà."""
    import pythoncom
    from win32com.client import Dispatch
    from win32com.shell import shell, shellcon
    from .. import config
    from ..langue import t
    cible = config.RACINE / ".venv" / "Scripts" / "pythonw.exe"
    arguments = f'"{config.RACINE / "hypermic.pyw"}"'
    icone = config.RACINE / "assets" / "hypermic.ico"
    dossier = shell.SHGetFolderPath(0, shellcon.CSIDL_PROGRAMS, None, 0)
    lnk = os.path.join(dossier, f"{config.NOM_OUTIL}.lnk")
    pythoncom.CoInitialize()
    try:
        r = Dispatch("WScript.Shell").CreateShortcut(lnk)
        if os.path.exists(lnk) and os.path.normcase(r.TargetPath) == os.path.normcase(str(cible)) \
                and r.Arguments == arguments:
            return
        r.TargetPath = str(cible)
        r.Arguments = arguments
        r.WorkingDirectory = str(config.RACINE)
        if icone.is_file():
            r.IconLocation = str(icone)
        r.Description = t("Enregistreur et transcription des visios")
        r.Save()
        log.info("Lanceur posé dans le menu Démarrer : %s", lnk)
    finally:
        pythoncom.CoUninitialize()


def deja_lance():
    """Lancement à la main (raccourci du bureau) : dire que tout va bien, sinon le clic semble ne rien faire."""
    from ..langue import t
    win32api.MessageBox(0, t("HyperMic tourne déjà : c'est le rond près de l'horloge."),
                        "HyperMic", 0x40 | 0x40000)  # information, au premier plan
