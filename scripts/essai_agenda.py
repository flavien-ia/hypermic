"""L'agenda branché par son adresse iCal, sans réseau ni coffre.

    uv run python scripts/essai_agenda.py

Un faux agenda au format de Google (fuseau Europe/Paris, réunion hebdomadaire, une occurrence
déplacée, une annulée, invités avec leurs réponses, une journée entière, un rendez-vous en
présentiel), servi à la place du téléchargement : on vérifie ce qu'en tirent reunion_en_cours
(titre et participants d'un enregistrement) et reunions_en_cours (la question du filet).
"""
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["HYPERMIC_LANGUE"] = "fr"
os.environ.pop("GCAL_REFRESH_TOKEN", None)  # jamais le vrai agenda Google ici
from hypermic import agenda, config  # noqa: E402

ICS = """BEGIN:VCALENDAR
PRODID:-//Google Inc//Google Calendar 70.9054//EN
VERSION:2.0
X-WR-CALNAME:moi@exemple.fr
X-WR-TIMEZONE:Europe/Paris
BEGIN:VTIMEZONE
TZID:Europe/Paris
BEGIN:STANDARD
DTSTART:19701025T030000
TZOFFSETFROM:+0200
TZOFFSETTO:+0100
RRULE:FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU
END:STANDARD
BEGIN:DAYLIGHT
DTSTART:19700329T020000
TZOFFSETFROM:+0100
TZOFFSETTO:+0200
RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU
END:DAYLIGHT
END:VTIMEZONE
BEGIN:VEVENT
UID:hebdo@exemple
SUMMARY:Point hebdo Acme
DTSTART;TZID=Europe/Paris:20261103T100000
DTEND;TZID=Europe/Paris:20261103T110000
RRULE:FREQ=WEEKLY;BYDAY=TU
EXDATE;TZID=Europe/Paris:20261208T100000
DESCRIPTION:Rejoindre : https://meet.google.com/abc-defg-hij
ORGANIZER;CN=Camille Martin:mailto:camille@acme.fr
ATTENDEE;CN=Camille Martin;PARTSTAT=ACCEPTED:mailto:camille@acme.fr
ATTENDEE;CN=moi@exemple.fr;PARTSTAT=ACCEPTED:mailto:moi@exemple.fr
ATTENDEE;CN=Salle Jupiter;CUTYPE=RESOURCE;PARTSTAT=ACCEPTED:mailto:salle@acme.fr
ATTENDEE;CN=Paul Durand;PARTSTAT=DECLINED:mailto:paul@acme.fr
END:VEVENT
BEGIN:VEVENT
UID:hebdo@exemple
RECURRENCE-ID;TZID=Europe/Paris:20261215T100000
SUMMARY:Point hebdo Acme (décalé)
DTSTART;TZID=Europe/Paris:20261215T140000
DTEND;TZID=Europe/Paris:20261215T150000
DESCRIPTION:https://meet.google.com/abc-defg-hij
ATTENDEE;CN=Camille Martin;PARTSTAT=ACCEPTED:mailto:camille@acme.fr
ATTENDEE;CN=moi@exemple.fr;PARTSTAT=ACCEPTED:mailto:moi@exemple.fr
END:VEVENT
BEGIN:VEVENT
UID:refuse@exemple
SUMMARY:Comité que j'ai refusé
DTSTART:20261216T150000Z
DTEND:20261216T160000Z
ATTENDEE;CN=Léa;PARTSTAT=ACCEPTED:mailto:lea@acme.fr
ATTENDEE;PARTSTAT=DECLINED:mailto:moi@exemple.fr
END:VEVENT
BEGIN:VEVENT
UID:cafe@exemple
SUMMARY:Café avec Léa
DTSTART;TZID=Europe/Paris:20261217T090000
DTEND;TZID=Europe/Paris:20261217T100000
LOCATION:12 rue de la Paix, Paris
ATTENDEE;CN=Léa;PARTSTAT=ACCEPTED:mailto:lea@acme.fr
END:VEVENT
BEGIN:VEVENT
UID:conge@exemple
SUMMARY:Congés
DTSTART;VALUE=DATE:20261218
DTEND;VALUE=DATE:20261219
END:VEVENT
END:VCALENDAR
""".encode("utf-8")

import icalendar  # noqa: E402

agenda._jeton = lambda: None  # jamais le vrai agenda Google (le .env remet son jeton au chargement)
os.environ.pop("GCAL_REFRESH_TOKEN", None)
agenda.adresse_ical = lambda: "https://exemple.invalid/agenda.ics"
agenda._telecharger = lambda adresse: icalendar.Calendar.from_ical(ICS)
config._reglages = lambda: {}

ok = True


def verifier(libelle, condition, vu=None):
    global ok
    ok &= bool(condition)
    print(("   ok   " if condition else "   ÉCHEC ") + libelle + ("" if condition or vu is None else f" (vu : {vu})"))


def paris(*a):
    from zoneinfo import ZoneInfo
    return datetime(*a, tzinfo=ZoneInfo("Europe/Paris")).astimezone(timezone.utc)


print("1. réunion hebdomadaire (récurrence dépliée, heure de Paris)")
r = agenda.reunion_en_cours(paris(2026, 12, 1, 10, 20), "Google Meet")
verifier("titre de l'occurrence du 1er décembre", r and r["titre"] == "Point hebdo Acme", r)
verifier("participants : les autres, sans la salle ni moi", r and r["participants"] == ["Camille Martin", "Paul Durand"], r)
verifier("adresses proposées pour le partage", r and "camille@acme.fr" in r["adresses"], r)
r = agenda.reunion_en_cours(paris(2026, 12, 1, 10, 20), "Zoom")
verifier("un appel Zoom ne prend pas le titre d'une réunion Meet", r is None, r)

print("2. exceptions de la récurrence")
verifier("occurrence supprimée (8 décembre) : rien", agenda.reunion_en_cours(paris(2026, 12, 8, 10, 20)) is None)
r = agenda.reunion_en_cours(paris(2026, 12, 15, 14, 10))
verifier("occurrence déplacée (15 décembre à 14 h) : son titre", r and r["titre"] == "Point hebdo Acme (décalé)", r)
verifier("et plus rien à l'heure d'origine", agenda.reunion_en_cours(paris(2026, 12, 15, 10, 20)) is None)

print("3. la question du filet")
en_cours = agenda.reunions_en_cours(paris(2026, 12, 1, 10, 20))
verifier("la réunion en cours est vue, avec ses invités qui n'ont pas refusé",
         len(en_cours) == 1 and en_cours[0]["participants"] == ["Camille Martin"], en_cours)
verifier("réunion que j'ai refusée : pas de question", agenda.reunions_en_cours(paris(2026, 12, 16, 16, 30)) == [])
verifier("rendez-vous en présentiel : pas de question", agenda.reunions_en_cours(paris(2026, 12, 17, 9, 30)) == [])
verifier("journée entière : rien", agenda.reunion_en_cours(paris(2026, 12, 18, 11, 0)) is None)

print("4. adresses collées")
verifier("webcal:// devient https://", agenda._normaliser(" webcal://exemple.fr/a.ics ") == "https://exemple.fr/a.ics")
try:
    agenda._normaliser("exemple.fr/a.ics")
    verifier("une adresse sans https:// est refusée", False)
except agenda.ErreurAgenda as e:
    verifier("une adresse sans https:// est refusée, avec un message clair", "https://" in str(e))

print("5. agenda non branché")
agenda.adresse_ical = lambda: None
agenda._cache.update(adresse=None, instant=0.0, calendrier=None)
verifier("rien, sans erreur", agenda.reunion_en_cours() is None and agenda.reunions_en_cours() == []
         and agenda.etat()["source"] is None)

print("\nTout est bon." if ok else "\nDES ÉCHECS.")
sys.exit(0 if ok else 1)
