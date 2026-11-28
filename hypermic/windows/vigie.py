"""Le filet de sécurité : repérer une visio qui ne s'enregistre pas.

Indépendant de la détection du micro, qui peut tomber en panne sans prévenir
(registre du micro resté figé plusieurs jours sur un PC, visio perdue) :

- les onglets de visio ouverts dans le navigateur, TOUS les onglets et pas
  seulement l'onglet actif, lus par l'accessibilité de Windows (UI Automation,
  environ une seconde pour une vingtaine d'onglets) ;
- les fenêtres de réunion des applications Zoom et Teams ;
- les réunions de l'agenda en cours (voir agenda.reunions_en_cours).

Ce module ne fait que constater ; c'est l'application qui pose la question.
"""
import logging
import re

import uiautomation as auto
import win32gui

log = logging.getLogger("hypermic")

NAVIGATEURS = ("Google Chrome", "Microsoft Edge", "Brave")

# Titre d'onglet ou de fenêtre -> service. Un onglet Meet en réunion s'appelle
# « Meet - abc-defg-hij » ou « Meet – <titre> » ; la page d'accueil, elle,
# s'appelle « Google Meet » et ne compte pas.
MOTIFS_ONGLETS = [
    (re.compile(r"^Meet\s[-–]\s"), "Google Meet"),
    (re.compile(r"(Réunion|Meeting|Appel|Call).*Microsoft Teams|Microsoft Teams.*(Réunion|Meeting|Appel|Call)"), "Teams"),
    (re.compile(r"Zoom.*(Réunion|Meeting)|(Réunion|Meeting).*Zoom"), "Zoom"),
]
CLASSES_FENETRES = {"ZPContentViewWndClass": "Zoom"}  # fenêtre de réunion de l'application Zoom
MOTIFS_FENETRES = [
    (re.compile(r"^(Réunion Zoom|Zoom Meeting)"), "Zoom"),
    (re.compile(r"(Réunion|Meeting|Appel|Call).*\| Microsoft Teams"), "Teams"),
]


def _onglets():
    """Titres de tous les onglets des navigateurs ouverts."""
    titres = []
    for fenetre in auto.GetRootControl().GetChildren():
        # Fenêtre par fenêtre : une fenêtre qui se ferme pendant la lecture
        # (vécu le 25/10) ne doit pas faire perdre les onglets des autres.
        try:
            if not fenetre.ClassName.startswith("Chrome_WidgetWin"):
                continue
            if not any(n in (fenetre.Name or "") for n in NAVIGATEURS):
                continue
            for ctl, _ in auto.WalkControl(fenetre, maxDepth=12):
                if ctl.ControlTypeName == "TabItemControl" and ctl.Name:
                    titres.append(ctl.Name)
        except Exception:
            log.debug("fenêtre illisible, ignorée", exc_info=True)
    return titres


def _fenetres():
    trouvees = []

    def rappel(h, _):
        if win32gui.IsWindowVisible(h):
            trouvees.append((win32gui.GetClassName(h), win32gui.GetWindowText(h)))

    win32gui.EnumWindows(rappel, None)
    return trouvees


def visios_ouvertes():
    """Services de visio ouverts en ce moment : {"Google Meet": "Meet - abc-defg-hij", ...}.

    À appeler dans un fil où l'UI Automation est initialisée
    (auto.UIAutomationInitializerInThread).
    """
    vues = {}
    try:
        for titre in _onglets():
            for motif, service in MOTIFS_ONGLETS:
                if motif.search(titre):
                    vues.setdefault(service, titre)
    except Exception:
        log.exception("lecture des onglets")
    try:
        for classe, titre in _fenetres():
            service = CLASSES_FENETRES.get(classe)
            if not service:
                service = next((s for m, s in MOTIFS_FENETRES if m.search(titre)), None)
            if service:
                vues.setdefault(service, titre or classe)
    except Exception:
        log.exception("lecture des fenêtres")
    return vues
