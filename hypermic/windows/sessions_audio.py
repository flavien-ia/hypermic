"""Quels programmes captent le micro en ce moment, d'après le système audio de Windows.

Source directe : les sessions de capture actives sur chaque micro branché
(WASAPI, IAudioSessionManager2). Elle ne dépend pas du service de suivi de la
confidentialité (camsvc), dont le registre a cessé d'être mis à jour le
2026-10-20 sans aucune erreur, ce qui a fait manquer une visio Meet le 24/10.
"""
import logging
import os

import comtypes
import psutil
from pycaw.api.audiopolicy import IAudioSessionControl2
from pycaw.api.endpointvolume import IAudioMeterInformation
from pycaw.constants import DEVICE_STATE, EDataFlow
from pycaw.utils import AudioUtilities

log = logging.getLogger("hypermic")
ACTIVE = 1  # AudioSessionStateActive
_initialise = set()


def _com():
    """COM doit être initialisé dans chaque fil qui l'appelle."""
    import threading
    t = threading.get_ident()
    if t not in _initialise:
        try:
            comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        except OSError:
            pass  # déjà initialisé dans ce fil (fil principal, cf. __init__.py)
        _initialise.add(t)


def programmes_qui_jouent(seuil=0.01):
    """Chemins (format registre) des programmes qui émettent du son en ce moment.

    Niveau de crête de chaque session de lecture (IAudioMeterInformation) : sert à
    savoir si l'application de visio fait entendre quelqu'un, signe qu'on est
    vraiment entré dans la réunion et pas dans une salle d'attente.
    """
    _com()
    trouves = set()
    for sortie in AudioUtilities.GetAllDevices(EDataFlow.eRender.value, DEVICE_STATE.ACTIVE.value):
        try:
            gestionnaire = sortie.AudioSessionManager
            if gestionnaire is None:
                continue
            liste = gestionnaire.GetSessionEnumerator()
            for i in range(liste.GetCount()):
                ctl = liste.GetSession(i)
                if ctl is None or ctl.GetState() != ACTIVE:
                    continue
                if ctl.QueryInterface(IAudioMeterInformation).GetPeakValue() < seuil:
                    continue
                pid = ctl.QueryInterface(IAudioSessionControl2).GetProcessId()
                try:
                    trouves.add(psutil.Process(pid).exe().replace("\\", "#"))
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
        except Exception:
            log.debug("sortie %s illisible", getattr(sortie, "FriendlyName", "?"), exc_info=True)
    return sorted(trouves)


def programmes_au_micro():
    """Chemins des exécutables qui ont une session de capture active, hors ce processus.

    Renvoyés au format des clés du registre (« C:#...#chrome.exe ») pour que
    les exclusions et les noms lisibles s'appliquent de la même façon.
    """
    _com()
    moi = os.getpid()
    trouves = set()
    for micro in AudioUtilities.GetAllDevices(EDataFlow.eCapture.value, DEVICE_STATE.ACTIVE.value):
        try:
            gestionnaire = micro.AudioSessionManager
            if gestionnaire is None:
                continue
            liste = gestionnaire.GetSessionEnumerator()
            for i in range(liste.GetCount()):
                ctl = liste.GetSession(i)
                if ctl is None or ctl.GetState() != ACTIVE:
                    continue
                pid = ctl.QueryInterface(IAudioSessionControl2).GetProcessId()
                if pid in (0, moi):
                    continue
                try:
                    chemin = psutil.Process(pid).exe()
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
                trouves.add(chemin.replace("\\", "#"))
        except Exception:
            log.debug("micro %s illisible", getattr(micro, "FriendlyName", "?"), exc_info=True)
    return sorted(trouves)
