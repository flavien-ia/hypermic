"""Retrouve dans Google Agenda la réunion qui correspond à un enregistrement.

Lecture seule (jeton calendar.readonly de l'item GCAL_API, copié dans .env),
sur le client OAuth Desktop partagé.
"""
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from . import config  # noqa: F401  (charge le .env, qui porte le jeton de l'agenda)

log = logging.getLogger("hypermic")
CLIENT = Path.home() / ".config" / "gcloud" / "youtube-oauth-client.json"
PLATEFORMES = {"zoom": "zoom.us", "teams": "teams.microsoft", "meet": "meet.google"}
MOTS_VISIO =("zoom", "teams", "meet.google", "whereby", "webex")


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
        jeton = _jeton()
        if not jeton:
            return []
        moment = moment or datetime.now(timezone.utc)
        r = requests.get(
            "https://www.googleapis.com/calendar/v3/calendars/primary/events",
            headers={"Authorization": f"Bearer {jeton}"},
            params={
                "timeMin": (moment - timedelta(hours=6)).isoformat(),
                "timeMax": (moment + timedelta(minutes=1)).isoformat(),
                "singleEvents": "true",
                "maxResults": 50,
            },
            timeout=20,
        )
        r.raise_for_status()
        reunions = []
        for e in r.json().get("items", []):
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
        log.exception("Agenda Google injoignable")
        return []


def reunion_en_cours(moment=None, application=None):
    """Renvoie {titre, participants, adresses} pour l'événement qui couvre ce moment, ou None.

    application : nom lisible de l'application enregistrée (« Google Meet »,
    « Zoom (navigateur) »...), pour écarter un événement d'une autre plateforme.
    """
    app = (application or "").lower()
    plateforme = next((p for p in PLATEFORMES if p in app), None)
    try:
        jeton = _jeton()
        if not jeton:
            return None
        moment = moment or datetime.now(timezone.utc)
        r = requests.get(
            "https://www.googleapis.com/calendar/v3/calendars/primary/events",
            headers={"Authorization": f"Bearer {jeton}"},
            params={
                "timeMin": (moment - timedelta(hours=4)).isoformat(),
                "timeMax": (moment + timedelta(minutes=30)).isoformat(),
                "singleEvents": "true",
                "orderBy": "startTime",
                "maxResults": 50,
            },
            timeout=20,
        )
        r.raise_for_status()
        candidats = []
        for e in r.json().get("items", []):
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
        log.exception("Agenda Google injoignable")
        return None
