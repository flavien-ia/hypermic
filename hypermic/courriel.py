"""Envoyer par mail ce qu'on partage, depuis l'adresse de la personne, par son compte Brevo.

Brevo (gratuit pour cet usage) marche avec n'importe quelle messagerie, et sa clé n'ouvre pas la
boîte de la personne : créée en accès restreint, « Transactional email » seulement, elle ne sait
qu'envoyer. Rien ne part sans un clic sur « Envoyer », dans la page Mes visios, avec le destinataire
et le texte sous les yeux. Le réglage se fait une fois dans la page et se vérifie par un mail d'essai
à soi-même : l'adresse va dans config.json (`"mail": {"adresse": ...}`), la clé dans le coffre du
système (Gestionnaire d'identification de Windows, Trousseau du Mac), jamais dans un fichier ni au
journal. Sans réglage, la page ouvre la messagerie de la personne, adresse et objet remplis.

Trois pièges de Brevo, traités ici :
- il prend `{{` et `{%` pour un gabarit et perd le mail après avoir répondu « reçu » : on les sépare ;
- un mail accepté peut échouer ensuite (expéditeur pas validé) : `suivi` relit ses événements ;
- une adresse gratuite (gmail.com, outlook.fr...) est remplacée par une adresse technique de Brevo :
  la réponse est donc toujours dirigée vers l'adresse de la personne.
"""
import base64
import logging
import re

import requests

from . import config, systeme
from .langue import t

log = logging.getLogger("hypermic")

API = "https://api.brevo.com/v3"
SECRET = "HyperMic Brevo"   # nom de l'entrée dans le coffre du système
ADRESSE = re.compile(r"^[^\s@,;<>\"()\[\]\\]+@[^\s@,;<>\"()\[\]\\]+\.[^\s@,;<>\"()\[\]\\.]+$")
DESTINATAIRES_MAX = 20
DELAI = 30   # s
ECHECS = {"error", "hardBounces", "softBounces", "blocked", "invalid", "hardBounce", "softBounce"}


class ErreurMail(ValueError):
    """Un message à montrer tel quel à la personne."""


def reglage():
    """L'adresse d'envoi, ou None si l'envoi direct n'est pas réglé."""
    r = config._reglages().get("mail")
    return r.get("adresse") if isinstance(r, dict) else None


def etat():
    """Ce que la page a besoin de savoir, sans la clé."""
    return {"regle": bool(reglage()), "adresse": reglage() or ""}


def _appel(methode, chemin, cle, **options):
    """Un appel à Brevo. Rend le JSON, ou traduit l'échec."""
    try:
        r = requests.request(methode, API + chemin, headers={"api-key": cle, "accept": "application/json"},
                             timeout=DELAI, **options)
    except requests.exceptions.ConnectionError:
        raise ErreurMail(t("Brevo est injoignable. Vérifie ta connexion internet."))
    except requests.exceptions.RequestException:
        raise ErreurMail(t("Brevo n'a pas répondu à temps. Le mail est peut-être parti : regarde si tu en as reçu "
                         "la copie avant de recommencer."))
    try:
        d = r.json() if r.content else {}
    except ValueError:
        d = {}
    if r.ok:
        return d
    code, dit = str(d.get("code") or ""), str(d.get("message") or "")
    log.warning("Brevo a refusé (%s, %s)", r.status_code, code)
    if re.search(r"\bIP\b", dit):
        raise ErreurMail(t("Brevo bloque cet ordinateur : dans ton compte, Sécurité, Adresses IP autorisées, "
                         "désactive le blocage des adresses inconnues."))
    if r.status_code == 401:
        raise ErreurMail(t("Brevo refuse cette clé. Vérifie qu'elle est copiée en entier et toujours active."))
    if r.status_code == 403 or code == "permission_denied":
        raise ErreurMail(t("Cette clé n'a pas le droit d'envoyer : dans Brevo, donne-lui l'accès « Emails transactionnels », sur « Tous »."))
    if code == "not_enough_credits" or r.status_code == 402:
        raise ErreurMail(t("Tu as atteint la limite d'envois de ton compte Brevo. Réessaie demain."))
    if r.status_code == 429:
        raise ErreurMail(t("Trop d'envois d'affilée pour Brevo. Réessaie dans une minute."))
    if "sender" in dit.lower():
        raise ErreurMail(t("Ton adresse n'est pas encore validée chez Brevo : ajoute-la dans « Expéditeurs », puis saisis le code reçu par mail."))
    if r.status_code >= 500:
        raise ErreurMail(t("Brevo a un souci en ce moment. Réessaie plus tard."))
    raise ErreurMail(t("Brevo a refusé ce mail : {raison}", raison=dit[:200]) if dit else t("Brevo a refusé ce mail."))


def _sans_gabarit(s):
    """`{{` et `{%` séparés par une espace : Brevo ne les prend plus pour un gabarit."""
    return re.sub(r"\{(?=[{%])", "{ ", s)


def destinataires(brut):
    trouves = list(dict.fromkeys(a for a in re.split(r"[,;\s]+", str(brut or "")) if a))
    if not trouves:
        raise ErreurMail(t("Il manque l'adresse du destinataire."))
    for a in trouves:
        if not ADRESSE.match(a):
            raise ErreurMail(t("Cette adresse ne semble pas complète : {adresse}", adresse=a[:80]))
    if len(trouves) > DESTINATAIRES_MAX:
        raise ErreurMail(t("{n} destinataires au plus.", n=DESTINATAIRES_MAX))
    return trouves


def composer(expediteur, a, objet, texte, piece=None):
    """La demande à Brevo. `piece` : (nom du fichier, octets) du document Word, ou None."""
    objet = re.sub(r"\s+", " ", str(objet or "")).strip()[:200]
    if not objet:
        raise ErreurMail(t("Il manque l'objet du mail."))
    if not str(texte or "").strip():
        raise ErreurMail(t("Le mail est vide."))
    nom = {"name": config.NOM[:70]} if config.NOM != "Moi" else {}
    m = {"sender": {"email": expediteur, **nom}, "replyTo": {"email": expediteur, **nom},
         "to": [{"email": x} for x in a], "subject": _sans_gabarit(objet),
         "textContent": _sans_gabarit(str(texte).replace("\r\n", "\n"))}
    if expediteur.lower() not in [x.lower() for x in a]:
        m["bcc"] = [{"email": expediteur}]  # le mail ne passe pas par sa messagerie : la copie lui en garde une trace
    if piece:
        m["attachment"] = [{"name": piece[0], "content": base64.b64encode(piece[1]).decode("ascii")}]
    return m


def regler(adresse, cle):
    """Envoie un mail d'essai à soi-même, puis garde le réglage. Rien n'est gardé si Brevo refuse."""
    adresse, cle = str(adresse or "").strip(), re.sub(r"\s+", "", str(cle or ""))
    if not ADRESSE.match(adresse):
        raise ErreurMail(t("Cette adresse ne semble pas complète."))
    if not cle:
        raise ErreurMail(t("Il manque la clé Brevo."))
    if cle.startswith("xsmtpsib-"):
        raise ErreurMail(t("C'est une clé SMTP. Il faut une clé API : elle commence par « xkeysib- »."))
    if not re.fullmatch(r"[\x21-\x7e]+", cle):
        raise ErreurMail(t("Cette clé contient des caractères inattendus : recopie-la depuis Brevo."))
    r = _appel("POST", "/smtp/email", cle, json=composer(
        adresse, [adresse], t("HyperMic : l'envoi par mail fonctionne"),
        t("Ce mail d'essai vient de HyperMic.") + "\n\n" + t("Tu peux maintenant partager tes visios par mail, depuis cette adresse.") + "\n"))
    ancienne = reglage()
    if ancienne and ancienne != adresse:
        systeme.effacer_secret(SECRET, ancienne)
    systeme.ecrire_secret(SECRET, adresse, cle)
    config.ecrire_reglage("mail", {"adresse": adresse})
    log.info("Envoi par mail réglé, depuis %s", adresse)
    return {**etat(), "message": r.get("messageId") or ""}


def oublier():
    adresse = reglage()
    if adresse:
        systeme.effacer_secret(SECRET, adresse)
        config.ecrire_reglage("mail", None)
        log.info("Réglage de l'envoi par mail retiré")
    return etat()


def _cle():
    adresse = reglage()
    if not adresse:
        raise ErreurMail(t("L'envoi direct n'est pas encore réglé."))
    cle = systeme.lire_secret(SECRET, adresse)
    if not cle:
        raise ErreurMail(t("La clé Brevo n'est plus sur cet ordinateur : refais le réglage de l'envoi."))
    return adresse, cle


def envoyer(a, objet, texte, piece=None):
    """Remet le mail à Brevo. Rend son identifiant, pour `suivi`."""
    a = destinataires(a)
    adresse, cle = _cle()
    r = _appel("POST", "/smtp/email", cle, json=composer(adresse, a, objet, texte, piece))
    return {"message": r.get("messageId") or ""}


def suivi(message):
    """Les adresses pour qui ce mail, pourtant accepté, a échoué ensuite : [{adresse, raison}]."""
    if not re.fullmatch(r"<[^<>\s]{1,300}>", str(message or "")):
        return {"echecs": []}
    _, cle = _cle()
    r = _appel("GET", "/smtp/statistics/events", cle, params={"messageId": message, "limit": 100})
    echecs = {}
    for e in r.get("events") or []:
        if e.get("event") in ECHECS:
            echecs[str(e.get("email") or "")] = str(e.get("reason") or "")[:200]
        elif e.get("event") == "delivered":
            echecs.pop(str(e.get("email") or ""), None)
    for adresse, raison in echecs.items():
        log.warning("Mail pas arrivé (Brevo) : %s", raison or "raison inconnue")
    return {"echecs": [{"adresse": a, "raison": r} for a, r in echecs.items()]}
