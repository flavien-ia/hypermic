"""Retrouve dans l'agenda de la personne la réunion qui correspond à un enregistrement.

Deux sources, en lecture seule :
- l'adresse secrète iCal de son agenda (Google, Outlook, iCloud...), collée dans la page Mes visios
  et gardée dans le coffre du système : le branchement de tout le monde ;
- l'API Google Agenda (jeton calendar.readonly de l'item GCAL_API, copié dans .env, sur un client
  OAuth Desktop à son nom) : le branchement d'origine, servi en premier quand il existe.

Les deux rendent des événements au format de l'API Google, que la suite lit de la même façon.
"""
import json
import logging
import os
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

from . import config  # charge aussi le .env, qui porte le jeton de l'agenda Google
from .langue import t

log = logging.getLogger("hypermic")
CLIENT = Path.home() / ".config" / "gcloud" / "youtube-oauth-client.json"
PLATEFORMES = {"zoom": "zoom.us", "teams": "teams.microsoft", "meet": "meet.google"}
MOTS_VISIO = ("zoom", "teams", "meet.google", "whereby", "webex")


def _jeton():
    refresh = os.environ.get("GCAL_REFRESH_TOKEN")
    if not refresh or not CLIENT.exists():
        return None
    brut = json.loads(CLIENT.read_text(encoding="utf-8"))
    c = brut.get("installed") or brut.get("web")
    r = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": c["client_id"],
            "client_secret": c["client_secret"],
            "refresh_token": refresh,
            "grant_type": "refresh_token",
        },
        timeout=20,
    )
    return r.json().get("access_token")


def _date(e, cle):
    v = e.get(cle, {}).get("dateTime")
    return datetime.fromisoformat(v) if v else None


# ----- l'adresse iCal -----

SECRET = ("HyperMic agenda", "ical")
_cache = {"adresse": None, "instant": 0.0, "calendrier": None}
_verrou = threading.Lock()
FRAICHEUR = 240  # s : la vigie demande les réunions toutes les 5 min, un enregistrement en plus


class ErreurAgenda(Exception):
    pass


def adresse_ical():
    from . import systeme
    try:
        return systeme.lire_secret(*SECRET)
    except Exception:
        log.exception("Coffre du système illisible (agenda)")
        return None


def _normaliser(adresse):
    adresse = (adresse or "").strip()
    if adresse.lower().startswith("webcal://"):
        adresse = "https://" + adresse[len("webcal://"):]
    if not adresse.lower().startswith("https://") or any(c in adresse for c in " \r\n\t"):
        raise ErreurAgenda(t("Colle l'adresse complète, celle qui commence par https:// (ou webcal://)."))
    return adresse


def _telecharger(adresse):
    import icalendar
    try:
        r = requests.get(adresse, timeout=30, headers={"User-Agent": config.NOM_OUTIL})
    except requests.RequestException:
        raise ErreurAgenda(t("Agenda injoignable : vérifie ta connexion, puis réessaie."))
    if r.status_code in (401, 403, 404):
        raise ErreurAgenda(t("Cette adresse ne donne pas d'agenda (refusée ou introuvable) : recopie-la depuis ton agenda."))
    if not r.ok:
        raise ErreurAgenda(t("Agenda injoignable ({code}) : réessaie dans un moment.", code=r.status_code))
    if b"BEGIN:VCALENDAR" not in r.content[:2000]:
        raise ErreurAgenda(t("Cette adresse donne une page, pas un agenda : prends l'adresse au format iCal (ics)."))
    try:
        return icalendar.Calendar.from_ical(r.content)
    except Exception:
        raise ErreurAgenda(t("Agenda illisible : recopie l'adresse au format iCal depuis ton agenda."))


def _calendrier():
    """L'agenda iCal, relu au plus toutes les 4 min. None s'il n'est pas branché."""
    adresse = adresse_ical()
    if not adresse:
        return None
    with _verrou:
        if _cache["adresse"] == adresse and time.monotonic() - _cache["instant"] < FRAICHEUR:
            return _cache["calendrier"]
        cal = _telecharger(adresse)
        _cache.update(adresse=adresse, instant=time.monotonic(), calendrier=cal)
        return cal


def _proprietaire(cal):
    """L'adresse de la personne : Google nomme son agenda principal par elle (X-WR-CALNAME), à défaut
    celle réglée pour l'envoi par mail."""
    nom = str(cal.get("X-WR-CALNAME") or "").strip().lower()
    if "@" in nom:
        return nom
    mail = config._reglages().get("mail") or {}
    return str(mail.get("adresse") or "").strip().lower() or None


def _invites(composant, moi):
    invites = composant.get("ATTENDEE") or []
    if not isinstance(invites, list):
        invites = [invites]
    sortie = []
    for a in invites:
        adresse = str(a).strip()
        if adresse.lower().startswith("mailto:"):
            adresse = adresse[7:]
        params = getattr(a, "params", {}) or {}
        nom = str(params.get("CN") or "").strip().strip('"')
        if nom.lower() == adresse.lower():
            nom = ""
        sortie.append({
            "email": adresse,
            "displayName": nom,
            "self": bool(moi) and adresse.lower() == moi,
            "resource": str(params.get("CUTYPE") or "").upper() in ("RESOURCE", "ROOM"),
            "responseStatus": {"DECLINED": "declined", "ACCEPTED": "accepted", "TENTATIVE": "tentative"}.get(
                str(params.get("PARTSTAT") or "").upper(), "needsAction"),
        })
    return sortie


def _horaire(v):
    if isinstance(v, datetime):
        return {"dateTime": (v if v.tzinfo else v.astimezone()).isoformat()}
    if isinstance(v, date):
        return {"date": v.isoformat()}  # journée entière
    return {}


def _evenements_ical(debut, fin):
    """Les événements de l'agenda iCal entre debut et fin, récurrences dépliées, au format de l'API Google."""
    import recurring_ical_events
    cal = _calendrier()
    if cal is None:
        return None
    moi = _proprietaire(cal)
    sortie = []
    for c in recurring_ical_events.of(cal).between(debut, fin):
        if str(c.get("STATUS") or "").upper() == "CANCELLED":
            continue
        d0 = c.get("DTSTART").dt if c.get("DTSTART") is not None else None
        d1 = c.get("DTEND").dt if c.get("DTEND") is not None else None
        if d1 is None and d0 is not None and c.get("DURATION") is not None:
            d1 = d0 + c.get("DURATION").dt
        sortie.append({
            "id": f"{c.get('UID')}@{d0}",
            "summary": str(c.get("SUMMARY") or ""),
            "start": _horaire(d0),
            "end": _horaire(d1),
            "location": str(c.get("LOCATION") or ""),
            # Lien de visio : Google le met dans la description et dans X-GOOGLE-CONFERENCE.
            "description": " ".join(str(c.get(k) or "") for k in ("DESCRIPTION", "URL", "X-GOOGLE-CONFERENCE")),
            "attendees": _invites(c, moi),
        })
    return sortie


def _evenements(debut, fin):
    """Les événements de l'agenda branché, au format de l'API Google ; None si aucun n'est branché."""
    jeton = _jeton()
    if jeton:
        r = requests.get(
            "https://www.googleapis.com/calendar/v3/calendars/primary/events",
            headers={"Authorization": f"Bearer {jeton}"},
            params={"timeMin": debut.isoformat(), "timeMax": fin.isoformat(),
                    "singleEvents": "true", "orderBy": "startTime", "maxResults": 50},
            timeout=20,
        )
        r.raise_for_status()
        return r.json().get("items", [])
    return _evenements_ical(debut, fin)


def etat():
    """Ce que la page Mes visios montre : l'agenda branché, et par quel moyen."""
    if os.environ.get("GCAL_REFRESH_TOKEN") and CLIENT.exists():
        return {"source": "google", "nom": ""}
    if adresse_ical():
        return {"source": "ical", "nom": config._reglages().get("agenda_nom") or ""}
    return {"source": None, "nom": ""}


def brancher(adresse):
    """Vérifie l'adresse (l'agenda se télécharge et se lit), puis la garde dans le coffre du système."""
    from . import systeme
    adresse = _normaliser(adresse)
    cal = _telecharger(adresse)
    nombre = sum(1 for _ in cal.walk("VEVENT"))
    if not nombre:
        raise ErreurAgenda(t("Cet agenda ne contient aucun événement : vérifie que c'est le bon."))
    nom = str(cal.get("X-WR-CALNAME") or "").strip()[:120]
    systeme.ecrire_secret(*SECRET, adresse)
    config.ecrire_reglage("agenda_nom", nom)
    with _verrou:
        _cache.update(adresse=adresse, instant=time.monotonic(), calendrier=cal)
    log.info("Agenda branché par son adresse iCal (%s, %d événements)", nom or "sans nom", nombre)
    return {"source": "ical", "nom": nom, "evenements": nombre}


def debrancher():
    from . import systeme
    systeme.effacer_secret(*SECRET)
    config.ecrire_reglage("agenda_nom", None)
    with _verrou:
        _cache.update(adresse=None, instant=0.0, calendrier=None)
    log.info("Agenda débranché (adresse iCal retirée du coffre du système)")
    return etat()


# ----- les réunions -----

def _lieu_physique(e):
    """Un lieu qui n'est pas un lien de visio : une adresse, donc du présentiel."""
    lieu = (e.get("location") or "").strip().lower()
    return bool(lieu) and not any(m in lieu for m in ("http", "meet", "zoom", "teams", "visio", "en ligne", "online"))


def _adresses(invites):
    """{adresse: nom} des invités, pour leur proposer le partage par mail (nom vide si l'agenda ne le donne pas)."""
    return {a["email"]: a.get("displayName") or "" for a in invites if a.get("email")}


def reunions_en_cours(moment=None):
    """Réunions de l'agenda en cours qui ont l'air d'être des visios.

    Beaucoup d'agendas mettent un lien Meet d'office sur chaque événement : le lien ne
    prouve rien. On retient ceux qui ont au moins un autre invité qui n'a pas
    refusé, sans adresse physique, avec heures de début et de fin, et que
    la personne n'a pas refusés.
    Renvoie [{id, titre, debut, fin, participants, adresses}].
    """
    try:
        moment = moment or datetime.now(timezone.utc)
        evenements = _evenements(moment - timedelta(hours=6), moment + timedelta(minutes=1))
        if not evenements:
            return []
        reunions = []
        for e in evenements:
            debut, fin = _date(e, "start"), _date(e, "end")
            if not debut or not fin or not (debut <= moment <= fin):
                continue
            invites = e.get("attendees", [])
            moi = next((a for a in invites if a.get("self")), None)
            if moi and moi.get("responseStatus") == "declined":
                continue
            autres = [a for a in invites if not a.get("self") and not a.get("resource")
                      and a.get("responseStatus") != "declined"]
            if not autres or _lieu_physique(e):
                continue
            reunions.append({
                "id": e["id"],
                "titre": e.get("summary", "").strip() or "Réunion",
                "debut": debut,
                "fin": fin,
                "participants": [a.get("displayName") or a.get("email") for a in autres],
                "adresses": _adresses(autres),
            })
        return reunions
    except Exception:
        log.exception("Agenda injoignable")
        return []


def reunion_en_cours(moment=None, application=None):
    """Renvoie {titre, participants, adresses} pour l'événement qui couvre ce moment, ou None.

    application : nom lisible de l'application enregistrée (« Google Meet »,
    « Zoom (navigateur) »...), pour écarter un événement d'une autre plateforme.
    """
    app = (application or "").lower()
    plateforme = next((p for p in PLATEFORMES if p in app), None)
    try:
        moment = moment or datetime.now(timezone.utc)
        evenements = _evenements(moment - timedelta(hours=4), moment + timedelta(minutes=30))
        if not evenements:
            return None
        candidats = []
        for e in evenements:
            debut, fin = _date(e, "start"), _date(e, "end")
            if not debut or not fin:
                continue  # journée entière
            moi = next((a for a in e.get("attendees", []) if a.get("self")), None)
            if moi and moi.get("responseStatus") == "declined":
                continue
            if not (debut - timedelta(minutes=15) <= moment <= fin + timedelta(minutes=15)):
                continue
            texte = json.dumps(e).lower()
            # Un appel Meet ne prend pas le titre d'un événement qui ne parle que de
            # Zoom, et inversement (vécu le 25/10 : un test Meet titré « Test Zoom »).
            cites = {p for p, motif in PLATEFORMES.items() if motif in texte}
            if plateforme and cites and plateforme not in cites:
                continue
            visio = any(m in texte for m in MOTS_VISIO) or "conferenceData" in e
            candidats.append((not visio, abs((moment - debut).total_seconds()), e))
        if not candidats:
            return None
        e = sorted(candidats, key=lambda c: (c[0], c[1]))[0][2]
        autres = [a for a in e.get("attendees", []) if not a.get("self") and not a.get("resource")]
        return {"titre": e.get("summary", "").strip(), "adresses": _adresses(autres),
                "participants": [a.get("displayName") or a.get("email") for a in autres]}
    except Exception:
        log.exception("Agenda injoignable")
        return None
