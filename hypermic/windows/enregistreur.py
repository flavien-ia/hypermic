"""Capture de deux pistes : le micro (l'utilisateur) et le son de l'ordinateur (les autres).

Le son de l'ordinateur est pris en « loopback » sur la sortie par défaut :
c'est le flux numérique envoyé aux haut-parleurs, aux AirPods ou au casque,
avant qu'il n'en sorte. Si la sortie ou le micro par défaut change en cours
d'appel (AirPods connectés, débranchés), la piste se rouvre sur le nouveau.
"""
import logging
import threading
import time
import wave
import warnings

import comtypes
import numpy as np
import soundcard as sc

from .. import config

log = logging.getLogger("hypermic")
warnings.filterwarnings("ignore", category=sc.SoundcardRuntimeWarning)


def _peripherique(type_):
    if type_ == "micro":
        return sc.default_microphone()
    hp = sc.default_speaker()
    return sc.get_microphone(id=str(hp.id), include_loopback=True)


def _nom_defaut(type_):
    try:
        return (sc.default_microphone() if type_ == "micro" else sc.default_speaker()).id
    except Exception:
        return None


class Piste(threading.Thread):
    def __init__(self, type_, chemin, t0, arret):
        super().__init__(daemon=True, name=f"piste-{type_}")
        self.type_ = type_
        self.chemin = chemin
        self.t0 = t0
        self.arret = arret
        self.ecrits = 0
        self.peripheriques = []
        # Parole sur cette piste (utile pour le micro) : durée cumulée et premier instant.
        self.voix_s = 0.0
        self.premiere_voix = None
        # Dernier instant (horloge monotone) où quelqu'un a parlé sur cette piste.
        self.derniere_voix = None

    def _ecrire(self, fichier, donnees):
        fichier.writeframes(donnees.tobytes())
        self.ecrits += len(donnees)

    def _recaler(self, fichier, a_venir):
        """Complète par du silence quand la piste a pris du retard sur l'horloge
        (réouverture du périphérique, trou du loopback), pour que les deux
        pistes restent alignées dans le temps."""
        attendu = int((time.monotonic() - self.t0) * config.TAUX) - a_venir
        manque = attendu - self.ecrits
        if manque > config.TAUX // 4:
            self._ecrire(fichier, np.zeros(manque, dtype=np.int16))

    def run(self):
        # COM explicite dans ce fil : depuis que comtypes (sessions audio) est chargé,
        # le fil principal n'est plus en multithread et soundcard échouait ici en
        # CO_E_NOTINITIALIZED (0x800401f0).
        try:
            comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        except OSError:
            pass
        with wave.open(str(self.chemin), "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(config.TAUX)
            while not self.arret.is_set():
                try:
                    dev = _peripherique(self.type_)
                    actuel = _nom_defaut(self.type_)
                    self.peripheriques.append(dev.name)
                    log.info("%s : %s", "Micro utilisé" if self.type_ == "micro" else "Son de l'ordinateur capté sur", dev.name)
                    with dev.recorder(samplerate=config.TAUX, channels=1, blocksize=config.BLOC) as r:
                        dernier_controle = time.monotonic()
                        while not self.arret.is_set():
                            d = r.record(numframes=config.BLOC)
                            d = np.clip(d[:, 0] * 32767, -32768, 32767).astype(np.int16)
                            self._recaler(f, len(d))
                            self._ecrire(f, d)
                            # Bloc de 100 ms au-dessus de -40 dBFS : quelqu'un parle
                            # (le bruit de fond du micro est vers -70 dBFS).
                            if np.sqrt(np.mean(d.astype(np.float32) ** 2)) > config.SEUIL_VOIX:
                                self.voix_s += len(d) / config.TAUX
                                if self.premiere_voix is None:
                                    self.premiere_voix = self.ecrits / config.TAUX
                                self.derniere_voix = time.monotonic()
                            if time.monotonic() - dernier_controle > 1:
                                dernier_controle = time.monotonic()
                                if _nom_defaut(self.type_) != actuel:
                                    log.info("%s changé en cours d'enregistrement : bascule", "Micro" if self.type_ == "micro" else "Sortie audio")
                                    break
                except Exception:
                    log.exception("Erreur sur la piste %s, nouvel essai dans 1 s", self.type_)
                    time.sleep(1)
            self._recaler(f, 0)


class Enregistrement:
    """Un enregistrement en cours, dans son propre dossier de la file."""

    def __init__(self, dossier):
        self.dossier = dossier
        self.debut = time.time()
        self.arret = threading.Event()
        t0 = time.monotonic()
        self.pistes = [
            Piste("micro", dossier / "micro.wav", t0, self.arret),
            Piste("systeme", dossier / "systeme.wav", t0, self.arret),
        ]
        for p in self.pistes:
            p.start()

    def voix(self):
        """(secondes de parole au micro, instant de la première parole ou None)."""
        p = self.pistes[0]
        return p.voix_s, p.premiere_voix

    def calme(self):
        """Secondes depuis la dernière parole entendue, au micro ou dans le son de
        l'ordinateur (les autres participants). Infini si personne n'a parlé."""
        instants = [p.derniere_voix for p in self.pistes if p.derniere_voix is not None]
        return time.monotonic() - max(instants) if instants else float("inf")

    def duree(self):
        return time.time() - self.debut

    def arreter(self):
        self.arret.set()
        for p in self.pistes:
            p.join(timeout=10)
        return {p.type_: p.peripheriques for p in self.pistes}
