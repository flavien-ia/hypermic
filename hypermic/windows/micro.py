"""Quelle application utilise le micro en ce moment ?

Windows le note dans le registre (c'est ce qui allume l'icône de micro près de
l'horloge) : pour chaque application, LastUsedTimeStart et LastUsedTimeStop.
Un Stop à zéro avec un Start non nul veut dire « en cours d'utilisation ».
"""
import logging
import time
import winreg

import win32gui

from .. import config
from ..langue import t
from . import sessions_audio

log = logging.getLogger("hypermic")

BASE = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"

# Une entrée restée « en cours » après le plantage d'une application ne doit
# pas déclencher un enregistrement sans fin : au-delà de 12 h, on l'ignore.
PEREMPTION = 12 * 3600

# Les dates du registre sont des FILETIME (centaines de ns depuis 1601).
_EPOQUE = 116444736000000000


def _scanner(chemin, actives, maintenant):
    try:
        cle = winreg.OpenKey(winreg.HKEY_CURRENT_USER, chemin)
    except OSError:
        return
    with cle:
        i = 0
        while True:
            try:
                nom = winreg.EnumKey(cle, i)
            except OSError:
                break
            i += 1
            if nom == "NonPackaged":
                continue
            try:
                with winreg.OpenKey(cle, nom) as sc:
                    debut = winreg.QueryValueEx(sc, "LastUsedTimeStart")[0]
                    fin = winreg.QueryValueEx(sc, "LastUsedTimeStop")[0]
            except OSError:
                continue
            if debut and fin == 0:
                age = maintenant - (debut - _EPOQUE) / 1e7
                if age < PEREMPTION:
                    actives.append(nom)


def applications_au_micro(exclusions):
    """Applications qui tiennent le micro, hors exclusions.

    Deux sources réunies : les sessions de capture du système audio (directes,
    fiables) et le registre de confidentialité, gardé en appoint. Le registre
    seul a cessé d'être mis à jour le 2026-10-20 et a fait manquer une visio.
    """
    actives = []
    maintenant = time.time()
    _scanner(BASE, actives, maintenant)
    _scanner(BASE + r"\NonPackaged", actives, maintenant)
    try:
        actives += sessions_audio.programmes_au_micro()
    except Exception:
        log.exception("Lecture des sessions audio impossible")
    uniques = sorted(set(actives))
    return [a for a in uniques if not any(e in a.lower() for e in exclusions)]


def _titres_fenetres():
    titres = []

    def rappel(h, _):
        if win32gui.IsWindowVisible(h):
            t = win32gui.GetWindowText(h)
            if t:
                titres.append(t)

    win32gui.EnumWindows(rappel, None)
    return titres


NAVIGATEURS = ("chrome.exe", "msedge.exe", "firefox.exe", "brave.exe")


def fenetre_au_premier_plan():
    """Titre de la fenêtre que l'utilisateur a sous les yeux (pour un navigateur : l'onglet actif)."""
    try:
        return win32gui.GetWindowText(win32gui.GetForegroundWindow())
    except Exception:
        return ""


def adresse_au_premier_plan():
    """Adresse de l'onglet actif du navigateur au premier plan (barre d'adresse lue par
    l'accessibilité de Windows), ou "" si elle est illisible."""
    try:
        import uiautomation as auto
        with auto.UIAutomationInitializerInThread():
            fenetre = auto.ControlFromHandle(win32gui.GetForegroundWindow())
            if not fenetre or not fenetre.ClassName.startswith(("Chrome_WidgetWin", "MozillaWindowClass")):
                return ""
            for ctl, _ in auto.WalkControl(fenetre, maxDepth=12):
                if ctl.ControlTypeName == "EditControl":
                    valeur = (ctl.GetValuePattern().Value or "").strip()
                    if valeur and " " not in valeur and "." in valeur.split("/")[0]:
                        return valeur
    except Exception:
        log.debug("Adresse de l'onglet illisible", exc_info=True)
    return ""


def site_sans_appel(actives):
    """Nom du site si le micro n'est tenu que par un navigateur dont l'onglet actif est
    un site où l'on parle sans être en appel (dictée à une IA, note vocale WhatsApp Web).

    Le navigateur ne dit pas quel onglet tient le micro, mais on dicte en restant sur l'onglet.
    """
    if not actives or not all(any(n in a.lower() for n in NAVIGATEURS) for a in actives):
        return None
    return config.site_sans_appel(fenetre_au_premier_plan(), adresse_au_premier_plan())


def nom_lisible(cle):
    """Nom de l'application à partir de sa clé de registre."""
    b = cle.lower()
    table = [
        ("zoom", "Zoom"),
        ("msteams", "Teams"),
        ("teams", "Teams"),
        ("whatsapp", "WhatsApp"),
        ("signal", "Signal"),
        ("slack", "Slack"),
        ("discord", "Discord"),
        ("skype", "Skype"),
    ]
    for motif, nom in table:
        if motif in b:
            return nom
    if any(n in b for n in ("chrome.exe", "msedge.exe", "firefox.exe", "brave.exe")):
        # Dans un navigateur, le titre de la fenêtre dit souvent ce qui tourne.
        titres = " | ".join(_titres_fenetres())
        if "Meet" in titres:
            return "Google Meet"
        if "WhatsApp" in titres:
            return "WhatsApp Web"
        if "Teams" in titres:
            return t("Teams (navigateur)")
        if "Zoom" in titres:
            return t("Zoom (navigateur)")
        return "Navigateur"
    # Repli : le nom du fichier exécutable.
    return cle.split("#")[-1].replace(".exe", "").split("_")[0]
