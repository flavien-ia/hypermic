"""Quelle application utilise le micro en ce moment ? Version Mac.

Core Audio (macOS 14 ou plus récent) dit, pour chaque programme qui lui parle,
s'il capte le micro et s'il joue du son : c'est l'exécutable de HyperMic.app
qui le lit (rôle « processus »).

Attention aux navigateurs : ce n'est pas l'application elle-même qui tient le
micro, mais un processus d'aide (« com.google.Chrome.helper », et pour Safari
« com.apple.WebKit.GPU »).
"""
import logging
import os

from .. import config
from ..langue import t
from . import aide, applescript

log = logging.getLogger("hypermic")

NAVIGATEURS = ("chrome", "webkit", "safari", "firefox", "brave", "edgemac", "microsoft edge", "thebrowser", "arc.app")


def applications_au_micro(exclusions):
    """Clés (« bundle#chemin ») des programmes qui captent le micro, hors exclusions."""
    moi = os.getpid()
    actives = sorted({aide.cle(p) for p in aide.processus() if p.get("entree") and p.get("pid") != moi})
    return [a for a in actives if not any(e in a.lower() for e in exclusions)]


def fenetre_au_premier_plan():
    return applescript.premier_plan()


def _navigateur(cle):
    return any(n in cle.lower() for n in NAVIGATEURS)


def adresse_au_premier_plan():
    return applescript.adresse_premier_plan()


def site_sans_appel(actives):
    """Nom du site si le micro n'est tenu que par un navigateur dont l'onglet actif est
    un site où l'on parle sans être en appel (dictée à une IA, note vocale WhatsApp Web)."""
    if not actives or not all(_navigateur(a) for a in actives):
        return None
    return config.site_sans_appel(fenetre_au_premier_plan(), adresse_au_premier_plan())


def nom_lisible(cle):
    b = cle.lower()
    table = [
        ("zoom", "Zoom"),
        ("teams", "Teams"),
        ("whatsapp", "WhatsApp"),
        ("signal", "Signal"),
        ("slack", "Slack"),
        ("discord", "Discord"),
        ("facetime", "FaceTime"),
        ("skype", "Skype"),
        ("webex", "Webex"),
    ]
    for motif, nom in table:
        if motif in b:
            return nom
    if _navigateur(cle):
        titres = " | ".join(applescript.onglets())
        if "Meet" in titres:
            return "Google Meet"
        if "WhatsApp" in titres:
            return "WhatsApp Web"
        if "Teams" in titres:
            return t("Teams (navigateur)")
        if "Zoom" in titres:
            return t("Zoom (navigateur)")
        return "Navigateur"
    # Repli : le nom de l'application dans le chemin (…/Truc.app/…), sinon le bundle.
    chemin = cle.split("#", 1)[-1]
    morceaux = [m for m in chemin.split("/") if m.endswith(".app")]
    if morceaux:
        return morceaux[0][:-4]
    return cle.split("#", 1)[0] or chemin.rsplit("/", 1)[-1] or "Application"
