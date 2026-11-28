"""Le filet de sécurité : repérer une visio qui ne s'enregistre pas. Version Mac.

Mêmes sources que sous Windows : les onglets de visio de tous les navigateurs
ouverts, les fenêtres de réunion de Zoom et Teams, et l'agenda (lu par l'application).
Ici par AppleScript (voir applescript.py). Ce module ne fait que constater.
"""
import logging
import re

from . import applescript

log = logging.getLogger("hypermic")

MOTIFS_ONGLETS = [
    (re.compile(r"^Meet\s[-–]\s"), "Google Meet"),
    (re.compile(r"(Réunion|Meeting|Appel|Call).*Microsoft Teams|Microsoft Teams.*(Réunion|Meeting|Appel|Call)"), "Teams"),
    (re.compile(r"Zoom.*(Réunion|Meeting)|(Réunion|Meeting).*Zoom"), "Zoom"),
]
# Processus de l'application -> (motif d'une fenêtre de réunion, service)
FENETRES = {
    "zoom.us": (re.compile(r"^(Réunion Zoom|Zoom Meeting|Zoom Webinar|Webinaire Zoom)"), "Zoom"),
    "Microsoft Teams": (re.compile(r"Réunion|Meeting|Appel|Call"), "Teams"),
}


def visios_ouvertes():
    """Services de visio ouverts en ce moment : {"Google Meet": "Meet - abc-defg-hij", ...}."""
    vues = {}
    try:
        for titre in applescript.onglets():
            for motif, service in MOTIFS_ONGLETS:
                if motif.search(titre):
                    vues.setdefault(service, titre)
    except Exception:
        log.exception("lecture des onglets")
    for processus, (motif, service) in FENETRES.items():
        try:
            for titre in applescript.fenetres(processus):
                if motif.search(titre):
                    vues.setdefault(service, titre)
        except Exception:
            log.exception("lecture des fenêtres de %s", processus)
    return vues
