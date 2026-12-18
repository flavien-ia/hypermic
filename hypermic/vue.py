"""La page « Mes visios » : un petit serveur web local, lancé avec l'outil, ouvert depuis le menu de l'icône.

Il n'écoute que sur 127.0.0.1, sur un port libre choisi au démarrage, et chaque requête
doit porter le jeton tiré au démarrage (dans l'adresse ouverte par le menu) : une autre
page web ou un autre programme ne peut ni lire les visios ni rien y changer. L'en-tête
Host est vérifié aussi (contre le rebinding DNS).

Ce qu'il sert :
  GET  /                       la page (hypermic/vue/index.html)
  GET  /api/visios             toutes les visios (en-têtes seulement), les projets, les bilans,
                               les transcriptions en cours ou en attente
  GET  /api/visio?id=          une visio : en-tête, tours de parole, compte rendu
  GET  /api/recherche?q=       les passages des transcriptions qui contiennent ces mots
  GET  /api/bilan?nom=         un compte rendu de projet ou de mois (dossier « Comptes rendus »)
  GET  /api/skills             les fiches des skills de HyperMic (DOC.fr.md), par rubrique
  GET  /api/partage?id=&cr=&texte=   le texte à coller d'une visio (cr=1 : compte rendu, texte=1 : transcription)
  GET  /partage.docx?id=&cr=&texte=  la même chose en document Word, à télécharger
  GET  /audio?id=              le son, avec les requêtes partielles (Range) pour se déplacer
  POST /api/projet             {id, projet} : le projet de la visio (champ de l'en-tête)
  POST /api/titre              {id, titre} : renomme la visio (dossier et titre du texte)
  POST /api/supprimer          {id} : la visio part à la corbeille du système
  POST /api/traitee            {id, traitee} : marque la visio traitée (date du jour) ou à traiter
  POST /api/voix               {id, ancien, nouveau} : renomme une voix dans toute la transcription
  GET  /api/vocabulaire        les termes envoyés à la transcription (ceux de la machine, ceux d'office)
  GET  /api/mail               l'envoi par mail est-il réglé, et depuis quelle adresse (jamais la clé)
  GET  /api/mail/suivi?message=   un mail accepté par Brevo a-t-il échoué ensuite
  POST /api/mail/reglage       {adresse, cle} : envoie un mail d'essai à soi, puis garde ; {oublier: true} : retire
  POST /api/mail/envoyer       {id, a, objet, texte, word, cr, transcription} : envoie depuis l'adresse de la personne
  POST /api/vocabulaire        {termes} : remplace les termes de la machine (config.json)
  POST /api/langue             {langue} : fr ou en, pour toute l'interface
  POST /api/claude             {active} : accepter ou refuser le classement par Claude Code
  GET  /api/agenda             l'agenda est-il branché, et comment (jamais son adresse)
  POST /api/agenda             {adresse} : vérifie l'adresse iCal, puis la garde ; {debrancher: true} : retire

Un identifiant de visio est « AAAA-MM/<nom du dossier> », toujours vérifié contre la liste
réelle des visios : aucun chemin venu de la page n'est suivi tel quel.
"""
import json
import logging
import re
import secrets
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import agenda, claude_code, config, courriel, langue, partage, rangement
from .langue import t

log = logging.getLogger("hypermic")
PAGE = config.RACINE / "hypermic" / "vue" / "index.html"
SKILLS = config.RACINE / ".claude" / "skills"
# L'ordre des fiches dans la page ; une skill qui n'est pas citée va dans « Autres skills ».
RUBRIQUES = [("Par où commencer", ["hypermic"]),
             ("Traiter tes visios", ["hypermic-traiter"]),
             ("Faire un compte rendu", ["hypermic-cr-visio", "hypermic-cr-projet", "hypermic-cr-mois"]),
             ("Partager", ["hypermic-partager"])]
TOUR = re.compile(r"^\*\*(.+?)\*\* \((\d+):(\d\d):(\d\d)\) : (.*)$")
POLICES = {f.name: f for f in (PAGE.parent / "polices").glob("*.woff2")}  # liste fermée : aucun autre chemin n'est servi
TYPES_AUDIO = {".opus": "audio/ogg", ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".wav": "audio/wav"}


class ErreurVue(Exception):
    def __init__(self, message, code=400):
        super().__init__(message)
        self.code = code


# ----- lecture -----

def _index():
    return {f"{m}/{v.name}": v for m, v in rangement.visios()}


def _dossier(id_):
    v = _index().get(id_ or "")
    if v is None:
        raise ErreurVue(t("visio introuvable (supprimée ou renommée entre-temps ?)"), 404)
    return v


def _audio(v):
    for nom in ("audio.opus", "audio.mp3", "audio.m4a", "audio.wav"):
        if (v / nom).is_file():
            return v / nom
    return None


def _resume(id_, v):
    e, titre, _ = rangement._infos(id_.split("/")[0], v)
    return {
        "id": id_,
        "titre": titre,
        "date": str(e.get("date") or ""),
        "heure": str(e.get("debut") or ""),
        "duree": e.get("duree_min") or 0,
        "application": e.get("application") or "",
        "projet": e.get("projet") or "",
        "projet_auto": bool(e.get("projet") and e.get("projet_auto")),
        "projet_raison": e.get("projet_raison") or "",
        "traitee": str(e.get("traitee") or ""),
        "participants": [p for p in (e.get("participants_agenda") or []) if p],
        "voix": [p for p in (e.get("voix") or []) if p],
        "compte_rendu": (v / rangement.COMPTE_RENDU).is_file(),
        "audio": _audio(v) is not None,
    }


def liste():
    visios = [_resume(i, v) for i, v in _index().items()]
    bilans = []
    d = config.SORTIE / rangement.SYNTHESES
    if d.is_dir():
        bilans = sorted(f.name for f in d.glob("*.md"))
    projets = sorted({v["projet"] for v in visios if v["projet"]}, key=str.lower)
    return {"visios": visios, "projets": projets, "bilans": bilans, "dossier": str(config.SORTIE),
            "outil": config.NOM_OUTIL,
            "claude": {"choix": claude_code.choix(), "disponible": claude_code.trouver() is not None}}


def _corps(texte):
    """Le texte après l'en-tête YAML."""
    m = re.match(r"^---\r?\n.*?\r?\n---\r?\n", texte, re.S)
    return texte[m.end():] if m else texte


def _tours(texte):
    tours = []
    for ligne in _corps(texte).splitlines():
        m = TOUR.match(ligne)
        if m:
            t = int(m[2]) * 3600 + int(m[3]) * 60 + int(m[4])
            tours.append({"nom": m[1], "t": t, "texte": m[5]})
    return tours


def _adresses(e):
    """[{adresse, nom}] des invités, proposés quand on envoie la visio par mail. Avant la 1.0.10, l'en-tête
    n'avait que l'adresse des invités sans nom, à la place de leur nom."""
    connues = e.get("adresses_agenda")
    connues = dict(connues) if isinstance(connues, dict) else {}
    for p in e.get("participants_agenda") or []:
        if p and "@" in p:
            connues.setdefault(p, "")
    return [{"adresse": a, "nom": n or ""} for a, n in connues.items() if courriel.ADRESSE.match(a)]


def visio(id_):
    v = _dossier(id_)
    texte = (v / rangement.TRANSCRIPTION).read_text(encoding="utf-8")
    cr = v / rangement.COMPTE_RENDU
    e = rangement.entete(texte)
    return {**_resume(id_, v), "tours": _tours(texte), "langue": e.get("langue") or "", "adresses": _adresses(e),
            "compte_rendu_texte": cr.read_text(encoding="utf-8") if cr.is_file() else ""}


def _preparer(id_, cr, transcription):
    d = visio(id_)
    try:
        return d, partage.preparer(d, compte_rendu=cr, transcription=transcription)
    except partage.RienAPartager as e:
        raise ErreurVue(str(e))


def a_partager(params):
    """Ce que la page demande de partager : compte rendu, transcription, ou les deux."""
    return _preparer(params.get("id", [""])[0], params.get("cr", ["0"])[0] == "1", params.get("texte", ["0"])[0] == "1")


def regler_mail(donnees):
    try:
        if donnees.get("oublier") is True:
            return courriel.oublier()
        return courriel.regler(donnees.get("adresse"), donnees.get("cle"))
    except courriel.ErreurMail as e:
        raise ErreurVue(str(e))


def regler_agenda(donnees):
    try:
        if donnees.get("debrancher") is True:
            return agenda.debrancher()
        return agenda.brancher(donnees.get("adresse"))
    except agenda.ErreurAgenda as e:
        raise ErreurVue(str(e))


def suivre_mail(message):
    try:
        return courriel.suivi(message)
    except courriel.ErreurMail:
        return {"echecs": []}  # le suivi est un plus : son échec n'est pas celui du mail


def envoyer_mail(donnees):
    """Le texte part tel que la personne l'a relu ; le Word, s'il est joint, est refait depuis la visio."""
    v = _dossier(donnees.get("id"))
    piece = None
    if donnees.get("word") is True:
        d, p = _preparer(donnees.get("id"), donnees.get("cr") is True, donnees.get("transcription") is True)
        piece = (partage.nom_fichier(p, d["date"]), partage.docx(p))
    try:
        r = courriel.envoyer(donnees.get("a"), donnees.get("objet"), donnees.get("texte"), piece)
    except courriel.ErreurMail as e:
        log.info("Mail pas envoyé pour « %s » (page Mes visios) : %s", v.name, e)
        raise ErreurVue(str(e))
    log.info("Visio « %s » envoyée par mail (page Mes visios)%s", v.name, ", avec le document Word" if piece else "")
    return r


def skills():
    """Les fiches des skills livrées avec l'outil : DOC.fr.md ou DOC.md (anglais), à côté de chaque SKILL.md."""
    nom = "DOC.md" if langue.courante() == "en" else "DOC.fr.md"
    fiches = {f.parent.name: f.read_text(encoding="utf-8") for f in sorted(SKILLS.glob(f"hypermic*/{nom}"))}
    rangees = {n for _, noms in RUBRIQUES for n in noms}
    rubriques = RUBRIQUES + [("Autres skills", [n for n in fiches if n not in rangees])]
    return {"rubriques": [{"titre": t(titre), "skills": [{"nom": n, "markdown": fiches[n]} for n in noms if n in fiches]}
                          for titre, noms in rubriques if any(n in fiches for n in noms)]}


def recherche(q):
    """Les visios dont la transcription ou le compte rendu contient tous les mots, avec trois passages au plus."""
    mots = [m for m in re.split(r"\s+", (q or "").strip().lower()) if m]
    if not mots:
        return {"resultats": []}
    resultats = []
    for id_, v in _index().items():
        try:
            texte = (v / rangement.TRANSCRIPTION).read_text(encoding="utf-8")
            cr = (v / rangement.COMPTE_RENDU).read_text(encoding="utf-8") if (v / rangement.COMPTE_RENDU).is_file() else ""
        except OSError:
            continue
        tout = (texte + "\n" + cr).lower()
        if not all(m in tout for m in mots):
            continue
        passages = [t for t in _tours(texte) if any(m in t["texte"].lower() for m in mots)][:3]
        resultats.append({"id": id_, "passages": passages})
    return {"resultats": resultats}


def bilan(nom):
    d = config.SORTIE / rangement.SYNTHESES
    fichiers = {f.name: f for f in d.glob("*.md")} if d.is_dir() else {}
    if nom not in fichiers:
        raise ErreurVue(t("compte rendu introuvable"), 404)
    return {"nom": nom, "texte": fichiers[nom].read_text(encoding="utf-8")}


# ----- écriture -----

def _sommaire():
    """Refait le sommaire après une écriture. Un échec (fichier tenu par Dropbox, par exemple) ne fait pas
    échouer l'action, déjà enregistrée dans la transcription : l'outil refait le sommaire de lui-même
    dans les 30 s (app._surveiller_depot)."""
    try:
        rangement.refaire_sommaire()
    except OSError as e:
        log.warning("Sommaire pas refait tout de suite (%s) : il le sera au prochain passage", e)



def poser_projet(id_, projet):
    v = _dossier(id_)
    projet = re.sub(r"\s+", " ", str(projet or "")).strip().replace('"', "'")[:80]
    try:
        # Un choix de la personne, même identique à la proposition, la confirme : il devient un modèle.
        rangement.poser_champs(v / rangement.TRANSCRIPTION, {"projet": projet}, retirer=("projet_auto", "projet_raison"))
    except ValueError as e:
        raise ErreurVue(str(e))
    _sommaire()
    log.info("Projet de « %s » : %s (page Mes visios)", v.name, projet or "aucun")
    return {"id": id_, "projet": projet}


def _malgre_verrou(action, essais=10, pause=0.3):
    """Renommer ou déplacer un dossier de visio. Sous Windows, c'est refusé tant qu'un de ses fichiers
    est ouvert ailleurs : Dropbox qui le synchronise, un antivirus, un lecteur (WinError 32 ou 5).
    On réessaie quelques secondes, puis on le dit clairement."""
    import time
    for n in range(essais):
        try:
            return action()
        except PermissionError:
            if n == essais - 1:
                raise ErreurVue(t("un fichier de cette visio est utilisé par un autre programme (Dropbox qui synchronise, ou un lecteur) : réessaie dans quelques secondes"))
            time.sleep(pause)


def renommer(id_, titre):
    v = _dossier(id_)
    from .transcription import _nettoyer
    titre = _nettoyer(str(titre or ""))
    if not titre.strip():
        raise ErreurVue(t("titre vide"))
    prefixe = v.name.split(" - ", 1)[0]
    nouveau = v.parent / f"{prefixe} - {titre}"
    if nouveau == v:
        return {"id": id_}
    if nouveau.exists():
        raise ErreurVue(t("une visio porte déjà ce titre à la même heure"))
    _malgre_verrou(lambda: v.rename(nouveau))
    f = nouveau / rangement.TRANSCRIPTION
    texte = f.read_text(encoding="utf-8")
    texte = re.sub(r"^# .*$", lambda _m: f"# {titre}", texte, count=1, flags=re.M)
    f.write_text(texte, encoding="utf-8")
    _sommaire()
    log.info("Visio renommée : « %s » devient « %s » (page Mes visios)", v.name, nouveau.name)
    return {"id": f"{v.parent.name}/{nouveau.name}"}


def marquer_traitee(id_, traitee):
    """Traitée : la personne l'a lue et en a rangé ce qui compte. Champ `traitee` de l'en-tête, la date du jour."""
    from datetime import date
    v = _dossier(id_)
    f = v / rangement.TRANSCRIPTION
    try:
        if traitee:
            jour = str(rangement.entete(f.read_text(encoding="utf-8")[:rangement.ENTETE_MAX]).get("traitee") or date.today().isoformat())
            rangement.poser_champs(f, {"traitee": jour})
        else:
            jour = ""
            rangement.poser_champs(f, {}, retirer=("traitee",))
    except ValueError as e:
        raise ErreurVue(str(e))
    _sommaire()
    log.info("Visio « %s » marquée %s (page Mes visios)", v.name, "traitée" if traitee else "à traiter")
    return {"id": id_, "traitee": jour}


def supprimer(id_):
    v = _dossier(id_)
    from . import systeme
    _malgre_verrou(lambda: systeme.corbeille(v))
    _sommaire()
    log.info("Visio mise à la corbeille : %s (page Mes visios)", v.name)
    return {"ok": True}


GENERIQUE = re.compile(r"^(Interlocuteur|Voix|Speaker|Voice) \d+$")


def renommer_voix(id_, ancien, nouveau):
    """Donne un autre nom à une voix, dans tous ses tours de parole et dans l'en-tête.

    Un nom déjà porté par une autre voix réunit les deux. Un nom générique (« Interlocuteur 2 »,
    « Voix 1 ») est aussi remplacé dans le compte rendu, s'il y en a un."""
    v = _dossier(id_)
    ancien = str(ancien or "")
    nouveau = re.sub(r"\s+", " ", str(nouveau or "").replace("*", "")).strip()[:60]
    if not nouveau:
        raise ErreurVue(t("nom vide"))
    f = v / rangement.TRANSCRIPTION
    texte = f.read_text(encoding="utf-8")
    debut = len(texte) - len(_corps(texte))
    corps, n = re.subn(rf"^\*\*{re.escape(ancien)}\*\* \(", lambda _m: f"**{nouveau}** (", texte[debut:], flags=re.M)
    if not ancien or not n:
        raise ErreurVue(t("voix introuvable dans cette transcription"), 404)
    if nouveau == ancien:
        return {"voix": sorted({t["nom"] for t in _tours(texte)}), "tours": 0}
    f.write_text(texte[:debut] + corps, encoding="utf-8")
    voix = sorted({t["nom"] for t in _tours(corps)})
    try:
        rangement.poser_champs(f, {"voix": voix})
    except ValueError as e:
        raise ErreurVue(str(e))
    cr = v / rangement.COMPTE_RENDU
    if GENERIQUE.match(ancien) and cr.is_file():
        avant = cr.read_text(encoding="utf-8")
        apres = re.sub(rf"(?<!\w){re.escape(ancien)}(?!\d)", lambda _m: nouveau, avant)
        if apres != avant:
            cr.write_text(apres, encoding="utf-8")
    _sommaire()
    log.info("Voix renommée dans « %s » : « %s » devient « %s », %d tour(s) (page Mes visios)", v.name, ancien, nouveau, n)
    return {"voix": voix, "tours": n}


def vocabulaire():
    return {"termes": config.vocabulaire_perso(),
            "office": list(config.VOCABULAIRE_DEFAUT),
            "limites": {"longueur": config.VOCABULAIRE_LONGUEUR, "mots": config.VOCABULAIRE_MOTS}}


def poser_vocabulaire(termes):
    if not isinstance(termes, list):
        raise ErreurVue(t("liste de termes attendue"))
    try:
        ecrits = config.poser_vocabulaire(termes)
    except ValueError as e:
        raise ErreurVue(str(e))
    log.info("Vocabulaire de la transcription : %d terme(s) (page Mes visios)", len(ecrits))
    return {**vocabulaire(), "termes": ecrits}


# ----- serveur -----

class _Requete(BaseHTTPRequestHandler):
    serveur_vue = None  # la Vue, posée par Vue.demarrer

    def log_message(self, *args):
        pass  # pas de journal par requête

    def _hote_ok(self):
        vue = self.serveur_vue
        return self.headers.get("Host", "") in (f"127.0.0.1:{vue.port}", f"localhost:{vue.port}")

    def _autorise(self, params):
        vue = self.serveur_vue
        if not self._hote_ok():
            return False
        jeton = self.headers.get("X-Jeton") or params.get("j", [""])[0]
        return secrets.compare_digest(jeton, vue.jeton)

    def _json(self, donnees, code=200):
        corps = json.dumps(donnees, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corps)

    def _refus(self):
        self._json({"erreur": t("accès refusé : ouvre la page depuis le menu de l'icône")}, 403)

    def _police(self, nom):
        """Les polices du design system Hypervibe, embarquées (le navigateur ne passe pas le jeton à une police)."""
        f = POLICES.get(nom)
        if f is None or not f.is_file():
            return self._json({"erreur": "inconnu"}, 404)
        corps = f.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "font/woff2")
        self.send_header("Content-Length", str(len(corps)))
        self.send_header("Cache-Control", "max-age=86400")
        self.end_headers()
        self.wfile.write(corps)

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(url.query)
        if url.path.startswith("/polices/") and self._hote_ok():
            return self._police(url.path.removeprefix("/polices/"))
        if not self._autorise(params):
            return self._refus()
        try:
            if url.path == "/":
                icones = (PAGE.parent / "icones.json").read_text(encoding="utf-8")
                page = PAGE.read_text(encoding="utf-8").replace("/*ICONES*/{}", icones, 1)
                if langue.courante() == "en":
                    # « </ » séparé : un texte ne peut pas fermer le script où il est posé.
                    textes = json.dumps(langue.anglais(), ensure_ascii=False).replace("</", "<\\/")
                    page = page.replace('/*LANGUE*/"fr"', '"en"', 1).replace("/*TEXTES*/{}", textes, 1)
                corps = page.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(corps)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "no-referrer")
                self.end_headers()
                self.wfile.write(corps)
            elif url.path == "/api/visios":
                d = liste()
                try:
                    d["en_cours"] = self.serveur_vue.en_cours()
                except Exception:
                    log.exception("Transcriptions en cours illisibles")
                    d["en_cours"] = []
                self._json(d)
            elif url.path == "/api/visio":
                self._json(visio(params.get("id", [""])[0]))
            elif url.path == "/api/recherche":
                self._json(recherche(params.get("q", [""])[0]))
            elif url.path == "/api/bilan":
                self._json(bilan(params.get("nom", [""])[0]))
            elif url.path == "/api/vocabulaire":
                self._json(vocabulaire())
            elif url.path == "/api/skills":
                self._json(skills())
            elif url.path == "/api/mail":
                self._json(courriel.etat())
            elif url.path == "/api/agenda":
                self._json(agenda.etat())
            elif url.path == "/api/mail/suivi":
                self._json(suivre_mail(params.get("message", [""])[0]))
            elif url.path == "/api/partage":
                self._json({"texte": partage.texte(a_partager(params)[1])})
            elif url.path == "/partage.docx":
                self._document(params)
            elif url.path == "/audio":
                self._audio(params.get("id", [""])[0])
            else:
                self._json({"erreur": "inconnu"}, 404)
        except ErreurVue as e:
            self._json({"erreur": str(e)}, e.code)
        except ConnectionError:
            pass  # le navigateur a abandonné la réponse (saut dans le son, page fermée) : normal
        except Exception as e:
            log.exception("Page Mes visios : erreur sur %s", url.path)
            self._json({"erreur": str(e)[:200]}, 500)

    def do_POST(self):
        url = urllib.parse.urlparse(self.path)
        if not self._autorise({}):  # jeton dans l'en-tête seulement : jamais par un formulaire d'un autre site
            return self._refus()
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 5_000_000:  # une transcription de plusieurs heures, relue avant un envoi, tient largement
                raise ErreurVue(t("demande trop longue"), 413)
            donnees = json.loads(self.rfile.read(n) or b"{}")
            if url.path == "/api/projet":
                self._json(poser_projet(donnees.get("id"), donnees.get("projet")))
            elif url.path == "/api/titre":
                self._json(renommer(donnees.get("id"), donnees.get("titre")))
            elif url.path == "/api/traitee":
                self._json(marquer_traitee(donnees.get("id"), donnees.get("traitee") is True))
            elif url.path == "/api/supprimer":
                self._json(supprimer(donnees.get("id")))
            elif url.path == "/api/voix":
                self._json(renommer_voix(donnees.get("id"), donnees.get("ancien"), donnees.get("nouveau")))
            elif url.path == "/api/vocabulaire":
                self._json(poser_vocabulaire(donnees.get("termes")))
            elif url.path == "/api/langue":
                if donnees.get("langue") not in ("fr", "en"):
                    raise ErreurVue("langue")
                langue.poser(donnees.get("langue"))
                self.serveur_vue.au_changement()
                self._json({"langue": langue.courante()})
            elif url.path == "/api/mail/reglage":
                self._json(regler_mail(donnees))
            elif url.path == "/api/mail/envoyer":
                self._json(envoyer_mail(donnees))
            elif url.path == "/api/agenda":
                self._json(regler_agenda(donnees))
            elif url.path == "/api/claude":
                claude_code.poser_choix(donnees.get("active") is True)
                self._json({"choix": claude_code.choix()})
            else:
                self._json({"erreur": "inconnu"}, 404)
        except ErreurVue as e:
            self._json({"erreur": str(e)}, e.code)
        except Exception as e:
            log.exception("Page Mes visios : erreur sur %s", url.path)
            self._json({"erreur": str(e)[:200]}, 500)

    def _document(self, params):
        d, p = a_partager(params)
        corps = partage.docx(p)
        nom = partage.nom_fichier(p, d["date"])
        self.send_response(200)
        self.send_header("Content-Type", partage.TYPE_DOCX)
        self.send_header("Content-Length", str(len(corps)))
        self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(nom, safe=""))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corps)
        log.info("Document à partager préparé : %s (page Mes visios)", nom)

    def _audio(self, id_):
        f = _audio(_dossier(id_))
        if f is None:
            raise ErreurVue(t("pas de son pour cette visio"), 404)
        taille = f.stat().st_size
        debut, fin = 0, taille - 1
        m = re.match(r"bytes=(\d*)-(\d*)$", self.headers.get("Range", ""))
        partiel = bool(m and (m[1] or m[2]))
        if partiel:
            if m[1]:
                debut = int(m[1])
                fin = min(int(m[2]), taille - 1) if m[2] else taille - 1
            else:
                debut = max(0, taille - int(m[2]))
            if debut > fin:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{taille}")
                self.end_headers()
                return
        self.send_response(206 if partiel else 200)
        self.send_header("Content-Type", TYPES_AUDIO.get(f.suffix, "application/octet-stream"))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(fin - debut + 1))
        if partiel:
            self.send_header("Content-Range", f"bytes {debut}-{fin}/{taille}")
        self.end_headers()
        position, reste = debut, fin - debut + 1
        while reste > 0:
            with open(f, "rb") as fh:
                fh.seek(position)
                bloc = fh.read(min(1 << 16, reste))
            if not bloc:
                break
            self.wfile.write(bloc)
            position += len(bloc)
            reste -= len(bloc)


class Vue:
    def __init__(self, port=0, jeton=None, au_changement=lambda: None, en_cours=lambda: []):
        self.au_changement = au_changement  # langue changée depuis la page : le menu de l'icône suit
        self.en_cours = en_cours            # transcriptions en cours ou en attente, montrées en tête de liste
        self.jeton = jeton or secrets.token_urlsafe(24)
        self.port_demande = port
        self.port = None
        self.serveur = None

    def demarrer(self):
        gestionnaire = type("Requete", (_Requete,), {"serveur_vue": self})
        self.serveur = ThreadingHTTPServer(("127.0.0.1", self.port_demande), gestionnaire)
        self.serveur.daemon_threads = True
        self.port = self.serveur.server_address[1]
        threading.Thread(target=self.serveur.serve_forever, daemon=True, name="page Mes visios").start()
        return self

    def adresse(self):
        return f"http://127.0.0.1:{self.port}/?j={self.jeton}"

    def ouvrir(self):
        if self.serveur is None:
            self.demarrer()
        webbrowser.open(self.adresse())
