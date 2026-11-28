"""Ce que l'application demande au système, version Windows."""
import logging
import os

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


def sur_le_fil_principal(fonction):
    """pystray sous Windows accepte les mises à jour depuis n'importe quel fil."""
    fonction()


def notifier(icone, texte):
    icone.notify(texte, "HyperMic")


def instance_unique():
    """Un verrou à garder tant que l'outil tourne, ou None s'il tourne déjà."""
    mutex = win32event.CreateMutex(None, False, "Global\\hypermic")
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        return None
    return mutex


def deja_lance():
    """Lancement à la main (raccourci du bureau) : dire que tout va bien, sinon le clic semble ne rien faire."""
    win32api.MessageBox(0, "HyperMic tourne déjà : c'est le rond près de l'horloge.",
                        "HyperMic", 0x40 | 0x40000)  # information, au premier plan
