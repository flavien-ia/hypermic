"""L'application : l'icône près de l'horloge (barre des menus sur Mac), la surveillance du micro, la file de transcription."""
import errno
import json
import shutil
import logging
import os
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler

import pystray

import miseajour

from . import agenda, avertissement, config, dessin, micro, rangement, sessions_audio, systeme, transcription, vigie
from . import langue
from .langue import t
from .vue import Vue
from .enregistreur import Enregistrement

log = logging.getLogger("hypermic")

MODES = {"auto": "le micro est pris", "manuel": "lancé à la main", "vigie": "après ta réponse à la question"}


def _duree(s):
    s = int(s or 0)
    return f"{s // 60} min {s % 60:02d} s" if s >= 60 else f"{s} s"


def _raison_attente(erreur):
    """Ce qui fait attendre toutes les transcriptions, et que la personne doit régler : « credit »,
    « cle », « disque » ; None pour un échec propre à un enregistrement (réseau, fichier illisible)."""
    raison = getattr(erreur, "raison", None)
    if raison:
        return raison
    if isinstance(erreur, OSError) and erreur.errno == errno.ENOSPC:
        return "disque"
    return None


def _taille(octets):
    """« 240 Mo », « 1,4 Go » (« 240 MB », « 1.4 GB » en anglais)."""
    if octets < 1_000_000_000:
        return t("{n} Mo", n=max(0, round(octets / 1_000_000)))
    n = f"{octets / 1_000_000_000:.1f}"
    return t("{n} Go", n=n if langue.courante() == "en" else n.replace(".", ","))


# Le rond près de l'horloge : le logo (cinq barres sur un rond nuit, hypermic/dessin.py), gris
# et immobile au repos, animé pendant un enregistrement (égaliseur) et une transcription (vague).
# Images calculées une fois, au premier besoin.
_animations = {}


def _images(etat):
    """Les images de l'état : une seule au repos, une boucle pour « enregistre » et « transcrit »."""
    if etat not in _animations:
        if etat == "enregistre":
            _animations[etat] = dessin.images_enregistrement()
        elif etat == "transcrit":
            _animations[etat] = dessin.images_transcription()
        else:
            _animations[etat] = [dessin.image_repos(etat)]
    return _animations[etat]


class App:
    def __init__(self):
        self.verrou = threading.Lock()
        self.enr = None             # Enregistrement en cours
        self.mode = None            # "auto" ou "manuel"
        # Applications vues pendant l'enregistrement, nommées dès leur apparition :
        # à la fin, l'onglet Meet a pu être fermé et son titre n'est plus lisible.
        self.apps = {}
        self.auto = True
        self.ignorer = False        # après un arrêt manuel, attendre que le micro se libère
        self.silence_depuis = None
        self.vu_actif = 0
        self.transcriptions = 0     # en cours
        self.en_traitement = set()  # dossiers de la file et fichiers déposés en cours de transcription
        self.blocage = None         # « credit » ou « cle » : rien ne peut être transcrit sans une action de la personne
        self.controle_disque = 0.0  # dernier regard sur la place libre pendant un enregistrement
        self.reveil_file = threading.Event()
        # Filet de sécurité (fil « vigie ») : visios ouvertes, réunions de l'agenda,
        # et ce sur quoi une question a déjà été posée (« visio:Google Meet », « agenda:<id> »).
        self.visios = {}
        self.visios_depuis = {}
        self.absentes_depuis = {}
        self.reunions = []
        self.agenda_lu = 0.0
        self.traites = set()
        self.question_ouverte = False
        self.image_animation = 0
        self.fin_reunion = None     # enregistrement lancé pour une réunion de l'agenda
        self.son_distant = None     # s, premier son entendu de la visio pendant l'enregistrement
        self.prolonge = False       # passé 4 h, on continue tant que quelqu'un parle
        self.a_confirmer = False
        self.exclusions = config.exclusions()
        self.version = miseajour.version_actuelle()
        self.maj_prete = None       # version téléchargée, installée dès que l'outil est libre
        self.chercher_maj = threading.Event()
        self.code_sortie = 0        # Mac : CODE_RELANCE pour que le LaunchAgent relance l'outil
        self.vue = Vue(au_changement=self._rafraichir, en_cours=self._en_cours)
        systeme.avant_icone()
        self.icone = pystray.Icon(config.IDENT, _images("veille")[0], f"{config.NOM_OUTIL} : {t('En veille').lower()}", self._menu())

    # ----- menu -----

    def _menu(self):
        M = pystray.MenuItem
        L = lambda texte: lambda i: t(texte)  # traduit à l'affichage : la langue peut changer depuis la page
        return pystray.Menu(
            # Ce que fait l'outil en ce moment : une information, pas un bouton.
            M(lambda i: t("État : {etat}", etat=self._statut()[:1].lower() + self._statut()[1:]), None, enabled=False),
            pystray.Menu.SEPARATOR,
            M(L("Démarrer l'enregistrement"), self._demarrer_manuel, visible=lambda i: self.enr is None),
            M(L("Arrêter et transcrire"), self._arreter_manuel, visible=lambda i: self.enr is not None),
            M(L("Annuler cet enregistrement"), self._annuler, visible=lambda i: self.enr is not None),
            M(L("Démarrage automatique"), self._basculer_auto, checked=lambda i: self.auto),
            pystray.Menu.SEPARATOR,
            # L'action par défaut (en gras) : celle du double-clic sur l'icône, sous Windows.
            M(L("Mes visios"), self._ouvrir_vue, default=True),
            M(L("Ouvrir le dossier des transcriptions"), lambda: systeme.ouvrir(config.SORTIE)),
            M(L("Ouvrir le dossier de dépôt (« A transcrire »)"), lambda: systeme.ouvrir(config.DEPOT)),
            M(L("Retenter les transcriptions en attente"), self._retenter,
              visible=lambda i: bool(self._en_attente())),
            pystray.Menu.SEPARATOR,
            M(lambda i: t("Version {version} (la {suivante} s'installe dès que je suis libre)", version=self.version,
                          suivante=self.maj_prete) if self.maj_prete else f"Version {self.version}", None, enabled=False),
            M(L("Rechercher une mise à jour"), lambda: self.chercher_maj.set(),
              visible=lambda i: miseajour.actives()[0] and not self.maj_prete),
            M(L("Relancer"), self._relancer),
            M(L("Quitter"), self._quitter),
        )

    def _statut(self):
        if self.enr:
            m = int(self.enr.duree() // 60)
            return t("Enregistrement ({source}), {minutes} min", source=", ".join(sorted(set(self.apps.values()))) or t("manuel"), minutes=m)
        attente = len(self._en_attente())
        if self.transcriptions:
            return t("Transcription en cours…")
        if attente and self.blocage == "credit":
            return t("{n} transcription(s) en attente : plus de crédit ElevenLabs", n=attente)
        if attente and self.blocage == "disque":
            return t("{n} transcription(s) en attente : disque plein", n=attente)
        if attente and self.blocage == "cle":
            return t("{n} transcription(s) en attente : clé ElevenLabs refusée", n=attente)
        if attente:
            return t("{n} transcription(s) en attente", n=attente)
        return t("En veille") if self.auto else t("Démarrage automatique désactivé")

    def _etat_icone(self):
        if self.enr:
            return "enregistre"
        if self.transcriptions:
            return "transcrit"
        return "veille" if self.auto else "pause"

    def _animer(self):
        """Anime le rond pendant un enregistrement (égaliseur) et une transcription (vague)."""
        _images("enregistre"), _images("transcrit")
        while True:
            time.sleep(dessin.PAS_ANIMATION)
            etat = self._etat_icone()
            if etat not in ("enregistre", "transcrit"):
                continue
            self.image_animation += 1
            images = _images(etat)
            image = images[self.image_animation % len(images)]
            try:
                systeme.sur_le_fil_principal(
                    lambda etat=etat, image=image: self._etat_icone() == etat and setattr(self.icone, "icon", image))
            except Exception:
                log.debug("Animation de l'icône impossible", exc_info=True)

    def _rafraichir(self):
        # Sur Mac, l'icône ne se touche que depuis le fil principal. Une icône qui ne se met pas à jour ne
        # doit jamais arrêter le fil qui l'a demandé (enregistrement, transcription).
        try:
            systeme.sur_le_fil_principal(self._rafraichir_icone)
        except Exception:
            log.exception("Mise à jour de l'icône impossible")

    def _rafraichir_icone(self):
        images = _images(self._etat_icone())
        self.icone.icon = images[self.image_animation % len(images)]
        self.icone.title = f"{config.NOM_OUTIL} : {self._statut()}"[:127]
        self.icone.update_menu()

    def _notifier(self, texte):
        try:
            systeme.notifier(self.icone, texte)
        except Exception:
            log.exception("Notification impossible")

    # ----- enregistrement -----

    # ----- place sur le disque -----

    def _place_libre(self):
        try:
            config.FILE.mkdir(parents=True, exist_ok=True)
            return shutil.disk_usage(config.FILE).free
        except OSError:
            return None

    def _alerter_disque(self, cas, libre, minutes=0):
        """Fenêtre (pas une notification, que « Ne pas déranger » masquerait) : la personne doit savoir
        tout de suite que son appel n'est pas, ou plus, enregistré."""
        place = _taille(libre)
        if cas == "avant":
            titre = t("Disque plein : cet appel n'est pas enregistré")
            texte = t("Il ne reste que {place} sur le disque, pas assez pour enregistrer. Libère de la place (corbeille, téléchargements, vidéos) : le prochain appel sera enregistré.", place=place)
        elif cas == "pendant":
            titre = t("Disque plein : enregistrement arrêté")
            texte = t("Il ne restait que {place} sur le disque. Les {minutes} min déjà enregistrées sont gardées et seront transcrites ; la suite de l'appel n'est pas enregistrée. Libère de la place pour que le prochain appel le soit.", place=place, minutes=minutes)
        else:
            titre = t("Disque presque plein")
            texte = t("Il reste {place} sur le disque : de quoi enregistrer environ {minutes} min. Au-delà, l'enregistrement s'arrêtera, en gardant ce qui précède.", place=place, minutes=minutes)
        log.warning("%s. %s", titre, texte)
        try:
            avertissement.message(titre, texte)
        except Exception:
            log.exception("Fenêtre du disque plein impossible")
            self._notifier(titre)

    def _demarrer(self, mode, apps, noms=None, fin=None):
        libre = self._place_libre()
        if libre is not None and libre < config.ESPACE_MIN:
            # Rien ne s'écrirait : on le dit, une fois par appel (ignorer est levé quand le micro se libère).
            if not self.ignorer:
                self.ignorer = True
                self._alerter_disque("avant", libre)
            return
        with self.verrou:
            if self.enr:
                return
            dossier = config.FILE / f"{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
            dossier.mkdir(parents=True)
            self.enr = Enregistrement(dossier)
            self.mode = mode
            self.apps = {a: micro.nom_lisible(a) for a in apps}
            self.apps.update({f"vigie:{n}": n for n in (noms or [])})
            self.fin_reunion = fin
            self.silence_depuis = None
            self.son_distant = None
            self.prolonge = False
            # Démarrage par le micro : on attend d'entendre la visio (quelqu'un, le son
            # d'arrivée) pour confirmer qu'on est dans la réunion et pas en salle
            # d'attente. Les autres cas sont confirmés d'emblée.
            self.a_confirmer = mode == "auto" and not self._exempte()
        nom = " + ".join(sorted(set(self.apps.values()))) or "aucune application"
        log.info("Enregistrement démarré (%s) : %s%s", MODES[mode], nom,
                 ", gardé seulement si on entre vraiment dans la réunion" if self.a_confirmer else "")
        if not self.a_confirmer:
            self._avertir()
        if libre is not None and libre < config.ESPACE_ALERTE:
            self._alerter_disque("presque", libre, int((libre - config.ESPACE_MIN) // config.OCTETS_PAR_MINUTE))
        self.controle_disque = time.monotonic()
        self._rafraichir()
        threading.Thread(target=self._chercher_agenda, args=(self.enr,), daemon=True).start()

    def _exempte(self):
        """Notes vocales et appels de messagerie : gardés même sans son entendu."""
        return any(n in config.SANS_CONFIRMATION for n in self.apps.values())

    def _avertir(self):
        nom = " + ".join(sorted(set(self.apps.values()))) or "démarré à la main"
        log.info("Avertissement affiché : prévenir les participants")
        avertissement.afficher(nom, self._annuler_depuis_avertissement,
                               lambda: log.info("Avertissement : « Compris »"))

    def _chercher_agenda(self, enr):
        enr.reunion = agenda.reunion_en_cours(application=" ".join(self.apps.values()))

    def _arreter(self, garder=True, raison="à la main"):
        with self.verrou:
            enr, self.enr = self.enr, None
            noms = sorted(set(self.apps.values()))
            jamais_entendu = self.a_confirmer and self.son_distant is None
        if not enr:
            return
        peripheriques = enr.arreter()
        duree = enr.duree()
        log.info("Enregistrement arrêté (%s) après %s", raison, _duree(duree))
        if jamais_entendu and garder:
            # Micro ouvert sans que la visio ne fasse entendre personne : salle
            # d'attente, aperçu avant d'entrer, ou essai seul. Rien à garder.
            garder = False
            log.info("Rien entendu de la visio et moins d'une minute de parole : salle d'attente ou essai seul")
        if not garder or duree < config.DUREE_MIN:
            log.info("Enregistrement jeté, rien n'est gardé (%s)",
                     "annulé" if raison.startswith("annul") else "trop court" if garder else "pas de réunion")
            import shutil
            shutil.rmtree(enr.dossier, ignore_errors=True)
            self._rafraichir()
            return
        meta = {
            "debut": datetime.fromtimestamp(enr.debut).astimezone().isoformat(),
            "duree": duree,
            "application": " + ".join(noms) or t("Enregistrement manuel"),
            "reunion": getattr(enr, "reunion", None),
            "peripheriques": peripheriques,
            # Ce qui précède l'entrée dans la réunion (moins 30 s de marge) est coupé.
            "debut_utile": max(0.0, self.son_distant - config.MARGE_AVANT) if self.son_distant else 0.0,
        }
        (enr.dossier / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        log.info("Enregistrement mis en file pour la transcription%s",
                 f" (début coupé de {_duree(meta['debut_utile'])}, avant l'entrée dans la réunion)" if meta["debut_utile"] else "")
        self.reveil_file.set()
        self._rafraichir()

    def _demarrer_manuel(self, *_):
        self.ignorer = False
        self._demarrer("manuel", [])

    def _arreter_manuel(self, *_):
        self.ignorer = True
        threading.Thread(target=self._arreter, kwargs={"raison": "à la main, menu de l'icône"}, daemon=True).start()

    def _annuler_depuis_avertissement(self):
        self._annuler(raison="annulé depuis l'avertissement, bouton « Ne pas enregistrer »")

    def _annuler(self, *_, raison="annulé depuis le menu de l'icône"):
        self.ignorer = True
        threading.Thread(target=self._arreter, kwargs={"garder": False, "raison": raison}, daemon=True).start()
        self._notifier(t("Enregistrement annulé, rien n'est gardé."))

    def _ouvrir_vue(self, *_):
        try:
            self.vue.ouvrir()
            log.info("Page Mes visios ouverte depuis le menu")
        except Exception as e:
            log.exception("Page Mes visios impossible à ouvrir")
            self._notifier(t("Page Mes visios impossible à ouvrir : {raison}", raison=str(e)[:100]))

    def _retenter(self, *_):
        log.info("Nouvel essai des transcriptions en attente, demandé depuis le menu")
        self.reveil_file.set()

    def _basculer_auto(self, *_):
        self.auto = not self.auto
        log.info("Démarrage automatique %s depuis le menu", "activé" if self.auto else "désactivé")
        self._rafraichir()

    def _quitter(self, *_):
        # Arrêt voulu : la tâche de veille ne doit pas relancer l'outil dans 10 min.
        config.ARRET_VOLONTAIRE.touch()
        log.info("Arrêt de %s demandé (Quitter) : il ne sera pas relancé avant la prochaine ouverture de session", config.NOM_OUTIL)
        if self.enr:
            self._arreter(raison="Quitter")
        self.icone.stop()

    def _relancer(self, *_):
        """Ferme l'outil et le relance aussitôt (un enregistrement en cours est d'abord arrêté et
        mis en file de transcription). Même chemin que la relance après une mise à jour : Windows,
        une nouvelle instance qui attend la fin de celle-ci ; Mac, le LaunchAgent sur le code 75."""
        log.info("Relance de %s demandée depuis le menu", config.NOM_OUTIL)
        if self.enr:
            self._arreter(raison="Relancer")
        self.code_sortie = systeme.relancer_apres_maj()
        self.icone.stop()

    # ----- surveillance du micro -----

    def _site_sans_appel(self, actives):
        """Dictée à une IA ou note vocale dans le navigateur : rien n'est enregistré,
        jusqu'à ce que le micro se libère."""
        site = micro.site_sans_appel(actives)
        if not site:
            return False
        self.ignorer = True  # levé quand plus aucune application ne tient le micro
        self.vu_actif = 0
        log.info("Micro pris depuis %s (dictée ou note vocale, pas un appel) : ignoré, rien n'est enregistré", site)
        return True

    def _surveiller(self):
        while True:
            try:
                actives = micro.applications_au_micro(self.exclusions)
                if not actives:
                    self.ignorer = False
                if self.enr:
                    for a in actives:
                        if a not in self.apps:
                            self.apps[a] = micro.nom_lisible(a)
                    if self.a_confirmer and self.son_distant is None:
                        jouent = sessions_audio.programmes_qui_jouent()
                        if any(a in jouent for a in self.apps):
                            self.son_distant = self.enr.duree()
                            log.info("Entrée dans la réunion confirmée : la visio fait entendre quelqu'un (après %s)", _duree(self.son_distant))
                            self._avertir()
                        else:
                            # Personne ne se fait entendre, mais l'utilisateur parle depuis plus
                            # d'une minute au total : intervention devant un public aux micros
                            # coupés (conférence, webinaire). On garde, depuis sa première parole.
                            parole, premiere = self.enr.voix()
                            if parole >= config.VOIX_MIN:
                                self.son_distant = premiere or 0.0
                                log.info("Gardé sans son de la visio : tu as parlé %s (public aux micros coupés ?)", _duree(parole))
                                self._avertir()
                    if self.mode in ("auto", "vigie"):
                        reunion = self.fin_reunion is not None and datetime.now(timezone.utc) < self.fin_reunion
                        if self.mode == "auto":
                            # Le micro fait foi ; une visio encore ouverte laisse 10 min
                            # de grâce (micro coupé dans Meet) avant de conclure à la fin.
                            continue_ = bool(actives)
                            limite = config.FIN_SI_VISIO if (self.visios or reunion) else config.FIN_APRES
                        else:
                            # Lancé par le filet : la détection du micro est peut-être en
                            # panne, on suit la visio ouverte ou la réunion de l'agenda.
                            continue_ = bool(actives or self.visios or reunion)
                            limite = config.FIN_VIGIE
                        if continue_:
                            self.silence_depuis = None
                        elif self.silence_depuis is None:
                            self.silence_depuis = time.monotonic()
                        elif time.monotonic() - self.silence_depuis > limite:
                            self._arreter(raison="micro libéré" if self.mode == "auto"
                                          else "visio fermée ou réunion de l'agenda terminée")
                    # Disque plein en cours d'appel : chaque écriture échouerait, et l'appel serait perdu
                    # sans rien dire. On s'arrête avant, en gardant ce qui précède, et on le dit.
                    if self.enr and time.monotonic() - self.controle_disque > config.CONTROLE_DISQUE:
                        self.controle_disque = time.monotonic()
                        libre = self._place_libre()
                        if libre is not None and libre < config.ESPACE_MIN:
                            garde = not (self.a_confirmer and self.son_distant is None) and self.enr.duree() >= config.DUREE_MIN
                            minutes = int(self.enr.duree() // 60)
                            self.ignorer = True
                            self._arreter(raison="disque plein")
                            self._alerter_disque("pendant" if garde else "avant", libre, minutes)
                    # Garde-fou : un micro resté « occupé » à tort ne doit pas tourner
                    # indéfiniment. Passé 4 h, on continue tant que quelqu'un parle
                    # (au micro ou dans la visio) ; on s'arrête après 5 min de silence,
                    # et d'office à 8 h.
                    if self.enr and self.enr.duree() > config.DUREE_MAX:
                        calme = self.enr.calme()
                        if self.enr.duree() > config.DUREE_PLAFOND or calme > config.CALME_MAX:
                            plafond = self.enr.duree() > config.DUREE_PLAFOND
                            self.ignorer = True
                            self._arreter(raison="plafond de 8 h atteint" if plafond
                                          else f"plus de 4 h et personne n'a parlé depuis {_duree(min(calme, 86400))}")
                            self._notifier(t("Enregistrement arrêté après 8 h.") if plafond
                                           else t("Enregistrement arrêté : plus de 4 h et plus personne ne parle."))
                        elif not self.prolonge:
                            self.prolonge = True
                            log.info("4 h atteintes, mais on parle encore : l'enregistrement continue (arrêt après 5 min de silence, 8 h au plus)")
                    self._rafraichir()
                elif self.auto and actives and not self.ignorer and self._site_sans_appel(actives):
                    pass  # ignoré, voir _site_sans_appel
                elif self.auto and actives and not self.ignorer:
                    # Deux lectures de suite, pour ne pas partir sur un accès éclair.
                    self.vu_actif += 1
                    if self.vu_actif >= 2:
                        self._demarrer("auto", actives)
                else:
                    self.vu_actif = 0
            except Exception:
                log.exception("Erreur dans la surveillance du micro")
            time.sleep(config.SONDE)

    # ----- filet de sécurité -----

    def _veiller(self):
        with systeme.contexte_vigie():
            while True:
                try:
                    self._tour_de_vigie()
                except Exception:
                    log.exception("Erreur dans le filet de sécurité")
                # Pendant un enregistrement dont le micro s'est libéré, regarder plus
                # souvent : savoir vite si la visio est fermée, pour arrêter sans traîner.
                rapide = self.enr is not None and self.silence_depuis is not None
                time.sleep(config.VIGIE_RAPIDE if rapide else config.VIGIE)

    def _tour_de_vigie(self):
        maintenant = time.monotonic()
        visios = vigie.visios_ouvertes()
        for s, titre in visios.items():
            if s not in self.visios_depuis:
                log.info("Visio repérée : %s (« %s »)", s, titre[:80])
            self.visios_depuis.setdefault(s, maintenant)
            self.absentes_depuis.pop(s, None)
        for s in [s for s in self.visios_depuis if s not in visios]:
            log.info("Visio fermée : %s", s)
            del self.visios_depuis[s]
            self.absentes_depuis[s] = maintenant
        # Une visio fermée depuis 5 min : la prochaine sera une nouvelle réunion.
        for s, depuis in list(self.absentes_depuis.items()):
            if maintenant - depuis > 300:
                self.traites.discard(f"visio:{s}")
                del self.absentes_depuis[s]
        self.visios = visios
        if maintenant - self.agenda_lu >= config.AGENDA_INTERVALLE or not self.agenda_lu:
            avant = {r["id"] for r in self.reunions}
            self.reunions = agenda.reunions_en_cours()
            self.agenda_lu = maintenant
            for r in self.reunions:
                if r["id"] not in avant:
                    log.info("Réunion en cours à l'agenda : %s (%s)", r["titre"], ", ".join(r["participants"])[:120])

        if self.enr:
            # Ce qui est ouvert pendant un enregistrement est couvert : pas de question après.
            self.traites |= {f"visio:{s}" for s in visios} | {f"agenda:{r['id']}" for r in self.reunions}
            return
        if not self.auto or self.question_ouverte:
            return

        # Une visio ouverte depuis plus d'une minute, sans enregistrement.
        for s in visios:
            cle = f"visio:{s}"
            if cle not in self.traites and maintenant - self.visios_depuis[s] >= config.VIGIE_DELAI:
                reunion = self.reunions[0] if self.reunions else None
                self._demander(
                    [cle] + ([f"agenda:{reunion['id']}"] if reunion else []),
                    t("Visio ouverte ({service})", service=s),
                    t("{service} est ouvert depuis plus d'une minute et je n'enregistre pas.", service=s)
                    + ("\n" + t("Réunion à l'agenda : {titre}.", titre=reunion["titre"]) if reunion else ""),
                    [s],
                    reunion["fin"] if reunion else None,
                )
                return

        # Une réunion de l'agenda commencée depuis 3 min, sans visio visible ni enregistrement.
        if not visios:
            instant = datetime.now(timezone.utc)
            for r in self.reunions:
                cle = f"agenda:{r['id']}"
                if cle not in self.traites and (instant - r["debut"]).total_seconds() >= config.AGENDA_DELAI:
                    self._demander(
                        [cle],
                        t("Réunion en cours : {titre}", titre=r["titre"]),
                        t("Elle a commencé à {heure} et je n'enregistre rien. Si tu es en visio sur cet ordinateur, "
                          "je lance l'enregistrement.", heure=f"{r['debut'].astimezone():%H:%M}"),
                        [],
                        r["fin"],
                    )
                    return

    def _demander(self, cles, titre, message, noms, fin):
        """Pose la question une seule fois pour ces clés."""
        self.question_ouverte = True
        self.traites.update(cles)
        log.info("Question posée : %s", titre)

        def oui():
            self.question_ouverte = False
            self.ignorer = False
            log.info("Réponse « Enregistrer » : %s", titre)
            self._demarrer("vigie", [], noms=noms, fin=fin)

        def non():
            self.question_ouverte = False
            log.info("Réponse « Pas cette fois » : %s", titre)

        def expire():
            self.question_ouverte = False
            log.info("Question restée sans réponse (2 min) : %s", titre)

        avertissement.question(titre, message, oui, non, expire)

    # ----- dossier de dépôt (« A transcrire ») -----

    def _surveiller_depot(self):
        vus = {}      # fichier -> (taille, instant du dernier changement)
        echecs = {}   # fichier -> (nombre d'échecs, instant du prochain essai)
        sommaire = None
        while True:
            try:
                self._passage_depot(vus, echecs)
            except Exception:
                log.exception("Erreur dans la surveillance du dossier de dépôt")
            # Même passage : le sommaire suit le dossier (visio rangée, supprimée, classée à la main).
            try:
                sig = rangement.signature()
                if sig != sommaire:
                    rangement.refaire_sommaire()
                    sommaire = sig
            except Exception:
                log.exception("Sommaire impossible à refaire")
            time.sleep(config.DEPOT_INTERVALLE)

    def _passage_depot(self, vus, echecs):
        if not config.DEPOT.exists():
            return
        maintenant = time.monotonic()
        presents = set()
        for f in sorted(config.DEPOT.iterdir()):
            if (not f.is_file() or f.suffix.lower() not in config.EXTENSIONS_DEPOT
                    or f.name.startswith((".", "~"))):
                continue
            presents.add(f)
            try:
                taille = f.stat().st_size
            except OSError:
                continue
            if vus.get(f, (None,))[0] != taille:
                if f not in vus:
                    log.info("Fichier détecté dans « A transcrire » : %s", f.name)
                vus[f] = (taille, maintenant)  # nouveau, ou taille changée : la synchronisation du dossier continue
                continue
            if taille == 0 or maintenant - vus[f][1] < config.DEPOT_STABLE:
                continue
            essais, prochain = echecs.get(f, (0, 0))
            if essais >= config.DEPOT_ESSAIS or maintenant < prochain:
                continue
            self._transcrire_depot(f, echecs)
        for f in [f for f in vus if f not in presents]:  # traité ou retiré à la main
            vus.pop(f, None)
            echecs.pop(f, None)

    def _transcrire_depot(self, f, echecs):
        self.transcriptions += 1
        self.en_traitement.add(f)
        self._rafraichir()
        try:
            md = transcription.traiter_fichier(f)
            self._debloquer()
            self._notifier(t("Transcription prête : {titre}", titre=md.parent.name))
        except Exception as e:
            if _raison_attente(e):
                # Plus de crédit, clé refusée ou disque plein : ce n'est pas le fichier, il ne compte pas comme un essai
                # raté, et il sera repris toutes les 15 min jusqu'à ce que ce soit réglé.
                echecs[f] = (echecs.get(f, (0, 0))[0], time.monotonic() + 900)
                self._bloquer(_raison_attente(e), e)
                return
            n = echecs.get(f, (0, 0))[0] + 1
            echecs[f] = (n, time.monotonic() + 900)
            if n >= config.DEPOT_ESSAIS:
                log.error("Fichier déposé abandonné après %d essais, il reste dans « A transcrire » : %s (%s)",
                          n, f.name, e)
            else:
                log.exception("Transcription du fichier déposé %s en échec (essai %d sur %d), nouvel essai dans 15 min",
                              f.name, n, config.DEPOT_ESSAIS)
            self._notifier(t("Transcription de {fichier} en échec : {raison}", fichier=f.name, raison=str(e)[:100]))
        finally:
            self.transcriptions -= 1
            self.en_traitement.discard(f)
            self._rafraichir()

    # ----- file de transcription -----

    def _en_attente(self):
        en_cours = self.enr.dossier if self.enr else None
        return sorted(d for d in config.FILE.iterdir() if d.is_dir() and d != en_cours and (d / "meta.json").exists())

    def _en_cours(self):
        """Pour la page Mes visios : les transcriptions en cours, puis celles qui attendent
        (file, nouvel essai après un échec), avec un titre et une heure."""
        elements = []
        for dossier in self._en_attente():
            try:
                meta = json.loads((dossier / "meta.json").read_text(encoding="utf-8"))
                coupe = float(meta.get("debut_utile") or 0)
                debut = datetime.fromisoformat(meta["debut"]).timestamp() + coupe
                elements.append({
                    "cle": dossier.name,
                    "titre": (meta.get("reunion") or {}).get("titre") or meta.get("application") or t("Visio"),
                    "debut": debut, "duree": max(0, round((meta.get("duree", 0) - coupe) / 60)),
                    "etat": "transcription" if dossier in self.en_traitement else "attente",
                    "blocage": self.blocage})
            except Exception:
                continue
        for f in list(self.en_traitement):
            if f.is_file():
                try:
                    debut = f.stat().st_mtime
                except OSError:
                    continue
                elements.append({"cle": f.name, "titre": transcription._titre_du_fichier(f) or f.name,
                                 "debut": debut, "duree": None, "etat": "transcription", "blocage": None})
        return sorted(elements, key=lambda e: (e["etat"] != "transcription", -e["debut"]))

    def _travailler(self):
        while True:
            try:
                self._passage_file()
            except Exception:
                log.exception("Erreur dans la file de transcription, nouvel essai dans 15 min")
            self.reveil_file.wait(timeout=15 * 60)
            self.reveil_file.clear()

    def _passage_file(self):
        for dossier in self._en_attente():
            self.transcriptions += 1
            self.en_traitement.add(dossier)
            self._rafraichir()
            try:
                md = transcription.traiter(dossier)
                self._debloquer()
                self._notifier(t("Transcription prête : {titre}", titre=md.parent.name))
            except Exception as e:
                raison = _raison_attente(e)
                if raison:
                    # Plus de crédit, ou clé refusée : les suivantes échoueraient pareil. Elles attendent
                    # toutes dans la file, et la personne est prévenue une fois.
                    self._bloquer(raison, e)
                    break
                log.exception("Transcription en échec, nouvel essai dans 15 min : %s", e)
                self._notifier(t("Transcription en échec, nouvel essai plus tard : {raison}", raison=str(e)[:120]))
            finally:
                self.transcriptions -= 1
                self.en_traitement.discard(dossier)
                self._rafraichir()

    def _bloquer(self, raison, erreur):
        log.warning("Transcriptions en attente (%s), nouvel essai dans 15 min : %s", raison, erreur)
        if self.blocage == raison:
            return  # déjà dit : pas une notification toutes les 15 min
        self.blocage = raison
        if raison == "disque":
            message = t("Disque plein : les transcriptions attendent, rien n'est perdu. Libère de la place sur le disque, elles repartiront toutes seules.")
        elif raison == "credit":
            message = t("Plus de crédit ElevenLabs : les transcriptions attendent, rien n'est perdu. Ajoute des crédits sur elevenlabs.io, elles repartiront toutes seules.")
        else:
            message = t("Clé ElevenLabs refusée ou absente : les transcriptions attendent, rien n'est perdu. Vérifie la clé, elles repartiront toutes seules.")
        log.info("%s", message)
        self._notifier(message)

    def _debloquer(self):
        if self.blocage:
            log.info("Transcriptions reparties (%s réglé)", {"credit": "crédit", "cle": "clé"}.get(self.blocage, "disque plein"))
            self.blocage = None

    # ----- mises à jour -----

    def _mettre_a_jour(self):
        """Toutes les 6 h (et 2 min après le démarrage, ou à la demande depuis le menu) :
        une version plus récente est téléchargée, puis installée par une relance dès
        que l'outil est libre."""
        ok, raison = miseajour.actives()
        if not ok:
            log.info("Mises à jour automatiques désactivées : %s", raison)
            if (miseajour.RACINE / ".git").exists():
                self._suivre_copie_dev()
            return
        self.chercher_maj.wait(timeout=120)
        while True:
            self.chercher_maj.clear()
            try:
                version = miseajour.chercher(journal=log.info)
            except Exception as e:
                version = None
                log.warning("Recherche de mise à jour impossible, nouvel essai dans 6 h : %s", str(e)[:200])
            if version:
                self.maj_prete = version
                log.info("Version %s téléchargée et vérifiée : installée dès qu'aucun enregistrement "
                         "ni transcription n'est en cours", version)
                self._rafraichir()
                while self.enr or self.transcriptions or self.question_ouverte:
                    time.sleep(30)
                time.sleep(5)
                if self.enr or self.transcriptions or self.question_ouverte:
                    continue
                log.info("%s se relance pour passer de la version %s à la %s", config.NOM_OUTIL, self.version, version)
                self.code_sortie = systeme.relancer_apres_maj()
                self.icone.stop()
                return
            self.chercher_maj.wait(timeout=6 * 3600)

    def _libre(self):
        """Ni enregistrement, ni transcription, ni question ouverte, pendant 5 s : on peut relancer."""
        while self.enr or self.transcriptions or self.question_ouverte:
            time.sleep(30)
        time.sleep(5)
        return not (self.enr or self.transcriptions or self.question_ouverte)

    def _suivre_copie_dev(self):
        """Copie de développement : le code est déjà là (git), mais le programme en marche garde
        l'ancien. Quand VERSION change (une version vient d'être publiée depuis cette copie, par
        windows/publier.ps1), l'outil se relance dès qu'il est libre, comme après une mise à jour."""
        while True:
            time.sleep(60)
            nouvelle = miseajour.version_actuelle()
            if nouvelle == self.version:
                continue
            log.info("Version %s publiée depuis cette copie : relance dès qu'aucun enregistrement "
                     "ni transcription n'est en cours", nouvelle)
            if not self._libre():
                continue
            log.info("%s se relance pour passer de la version %s à la %s", config.NOM_OUTIL, self.version, nouvelle)
            self.code_sortie = systeme.relancer_apres_maj()
            self.icone.stop()
            return

    def _annoncer_maj(self, r):
        if r["ok"]:
            log.info("Mis à jour : version %s installée (avant : %s)%s%s", r["version"], r["avant"],
                     ", dépendances mises à jour" if r.get("dependances") else "",
                     ", application reconstruite" if r.get("application") else "")
            self._notifier(t("{outil} est passé en version {version}.", outil=config.NOM_OUTIL, version=r["version"]))
        else:
            log.error("Mise à jour vers la version %s en échec, la %s reste en place : %s",
                      r["version"], r["avant"], r["erreur"])
            self._notifier(t("La mise à jour vers la version {version} a échoué, l'ancienne version reste en place.", version=r["version"]))

    def _preparer_dossier(self):
        """Au démarrage : anciennes transcriptions rangées, emplacements notés pour les skills,
        skills de HyperMic installées dans Claude Code, lanceur posé (menu Démarrer, Applications)."""
        for etape in (rangement.migrer, rangement.noter_emplacements, installer_skills, systeme.poser_lanceur):
            try:
                etape()
            except Exception:
                log.exception("Préparation au démarrage en échec (%s)", etape.__name__)

    def _recuperer_interrompus(self):
        """Au démarrage, avant tout enregistrement : un appel interrompu par un arrêt brutal (ordinateur
        éteint ou planté, outil tué) a ses pistes sur le disque, lisibles (le module wave réécrit
        l'en-tête à chaque bloc), mais pas de meta.json, écrit seulement à l'arrêt normal. Sans lui,
        il resterait dans la file sans jamais être transcrit. On le lui écrit : il part en transcription."""
        import wave
        for d in sorted(config.FILE.iterdir()) if config.FILE.exists() else []:
            if not d.is_dir() or (d / "meta.json").exists() or not (d / "micro.wav").exists():
                continue
            try:
                debut = datetime.strptime(d.name[:15], "%Y%m%d-%H%M%S").astimezone()
                duree = 0.0
                for piste in ("micro.wav", "systeme.wav"):
                    if (d / piste).exists():
                        with wave.open(str(d / piste), "rb") as w:
                            duree = max(duree, w.getnframes() / w.getframerate())
            except Exception:
                log.exception("Enregistrement interrompu illisible, laissé dans la file : %s", d.name)
                continue
            if duree < config.DUREE_MIN:
                continue
            meta = {"debut": debut.isoformat(), "duree": duree, "application": t("Enregistrement interrompu"),
                    "reunion": None, "peripheriques": None, "debut_utile": 0.0}
            (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
            log.info("Enregistrement interrompu retrouvé (arrêt brutal pendant l'appel), %s, mis en file pour la transcription",
                     _duree(duree))

    def lancer(self, resultat_maj=None):
        self._preparer_dossier()
        try:
            self._recuperer_interrompus()
        except Exception:
            log.exception("Recherche des enregistrements interrompus impossible")
        try:
            self.vue.demarrer()
        except Exception:
            log.exception("Page Mes visios : serveur local impossible à démarrer")
        threading.Thread(target=self._surveiller, daemon=True, name="surveillance").start()
        threading.Thread(target=self._travailler, daemon=True, name="file").start()
        threading.Thread(target=self._veiller, daemon=True, name="vigie").start()
        threading.Thread(target=self._surveiller_depot, daemon=True, name="depot").start()
        threading.Thread(target=self._animer, daemon=True, name="animation").start()
        threading.Thread(target=self._mettre_a_jour, daemon=True, name="mises à jour").start()
        systeme.preparer_icone()

        def setup(i):
            i.visible = True
            systeme.sur_le_fil_principal(lambda: systeme.apres_icone(i, double_clic=self._ouvrir_vue))
            if resultat_maj:
                self._annoncer_maj(resultat_maj)

        self.icone.run(setup=setup)
        return self.code_sortie


def installer_skills():
    """Copie les skills de HyperMic (.claude/skills/hypermic-*) dans ~/.claude/skills, pour que
    Claude Code les trouve quel que soit le dossier où il travaille. Refait à chaque démarrage :
    une mise à jour de l'outil met donc aussi ses skills à jour. Pas dans une copie de
    développement : on y travaille sur les skills du projet, qui se chargent depuis ce dossier."""
    import shutil
    from pathlib import Path
    if not miseajour.actives()[0]:
        return
    marque = ".installee-par-hypermic"  # seules les skills portant cette marque sont remplacées ou retirées
    source = config.RACINE / ".claude" / "skills"
    cible = Path.home() / ".claude" / "skills"
    noms = set()
    for skill in sorted(source.glob("hypermic*")):
        if not (skill / "SKILL.md").is_file():
            continue
        noms.add(skill.name)
        dest = cible / skill.name
        if dest.exists() and not (dest / marque).exists():
            log.warning("Skill %s déjà présente dans Claude Code sans venir de HyperMic : laissée telle quelle", skill.name)
            continue
        neuf = {f.relative_to(skill): f.read_bytes() for f in skill.rglob("*") if f.is_file()}
        actuel = {f.relative_to(dest): f.read_bytes() for f in dest.rglob("*")
                  if f.is_file() and f.name != marque} if dest.exists() else {}
        if neuf == actuel:
            continue
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(skill, dest)
        (dest / marque).write_text("Installée et mise à jour par HyperMic.\n", encoding="utf-8")
        log.info("Skill %s installée dans Claude Code", skill.name)
    for ancienne in cible.glob("hypermic*"):
        if ancienne.name not in noms and (ancienne / marque).exists():
            shutil.rmtree(ancienne)
            log.info("Skill %s retirée de Claude Code (elle n'existe plus dans HyperMic)", ancienne.name)


class _FormatLisible(logging.Formatter):
    """« 2026-10-26 09:16:25  Enregistrement démarré... », erreurs signalées sans pile d'appels."""

    def __init__(self):
        super().__init__("%(asctime)s  %(message)s", "%Y-%m-%d %H:%M:%S")

    def format(self, rec):
        # Le journal technique a déjà mis la pile complète en cache dans rec.exc_text :
        # l'écarter le temps de ce format, pour n'écrire ici qu'une ligne.
        cache, rec.exc_text = rec.exc_text, None
        try:
            ligne = super().format(rec)
        finally:
            rec.exc_text = cache
        if rec.levelno >= logging.WARNING:
            ligne = ligne.replace("  ", "  ERREUR : ", 1)
        return ligne

    def formatException(self, ei):
        return f"  ({ei[0].__name__} : {str(ei[1])[:200]} ; détail dans {config.JOURNAL})"


def main():
    config.creer_dossiers()
    gestionnaire = RotatingFileHandler(config.JOURNAL, maxBytes=2_000_000, backupCount=2, encoding="utf-8")
    gestionnaire.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(threadName)s %(message)s"))
    log.addHandler(gestionnaire)
    # Journal lisible, à côté des transcriptions : une ligne par action, sans les
    # traces techniques (elles restent dans le journal technique ci-dessus).
    lisible = RotatingFileHandler(config.JOURNAL_LISIBLE, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    lisible.setFormatter(_FormatLisible())
    log.addHandler(lisible)
    log.setLevel(logging.INFO)

    # --veille : passage de la tâche planifiée qui relance l'outil s'il est mort.
    # Elle n'insiste pas après un « Quitter » ; tout autre lancement (ouverture
    # de session, installeur) lève ce drapeau.
    veille = "--veille" in sys.argv
    if veille and config.ARRET_VOLONTAIRE.exists():
        return
    config.ARRET_VOLONTAIRE.unlink(missing_ok=True)

    # Une seule instance à la fois. La veille passe toutes les 10 min : sortie silencieuse.
    verrou = systeme.instance_unique()
    if verrou is None:
        if not veille:
            log.info("Lancement à la main alors que %s tourne déjà : rien à faire", config.NOM_OUTIL)
            systeme.deja_lance()
        return
    log.info("%s %s démarre%s", config.NOM_OUTIL, miseajour.version_actuelle(),
             " (relancé automatiquement : il s'était arrêté)" if veille else "")
    code = App().lancer(miseajour.resultat())
    log.info("%s s'arrête", config.NOM_OUTIL)
    del verrou
    if code:
        sys.exit(code)
