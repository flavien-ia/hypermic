"""Capture de deux pistes, le micro et le son de l'ordinateur. Version Mac.

L'exécutable de HyperMic.app (rôle « capture ») fait la capture : le micro
par défaut (AVAudioEngine) et tout le son qui sort de l'ordinateur (tap Core
Audio, macOS 14.2). Il envoie sur sa sortie des trames déjà converties en 16 kHz
mono : un octet (M ou S), la longueur, les échantillons. Ici, un fil les lit et
les répartit, et chaque piste écrit son fichier WAV, mesure la parole et se
recale sur l'horloge, comme sous Windows.
"""
import logging
import queue
import struct
import subprocess
import threading
import time
import wave

import numpy as np

from .. import config
from . import aide, sessions_audio

log = logging.getLogger("hypermic")


class Piste(threading.Thread):
    def __init__(self, type_, chemin, t0, arret):
        super().__init__(daemon=True, name=f"piste-{type_}")
        self.type_ = type_
        self.chemin = chemin
        self.t0 = t0
        self.arret = arret
        self.file = queue.Queue()
        self.ecrits = 0
        self.peripheriques = []
        self.voix_s = 0.0
        self.premiere_voix = None
        self.derniere_voix = None

    def _ecrire(self, fichier, donnees):
        fichier.writeframes(donnees.tobytes())
        self.ecrits += len(donnees)

    def _recaler(self, fichier, a_venir):
        """Complète par du silence quand la piste a pris du retard sur l'horloge
        (changement de périphérique, son système encore muet au départ)."""
        attendu = int((time.monotonic() - self.t0) * config.TAUX) - a_venir
        manque = attendu - self.ecrits
        if manque > config.TAUX // 4:
            self._ecrire(fichier, np.zeros(manque, dtype=np.int16))

    def run(self):
        reste = np.zeros(0, dtype=np.int16)
        with wave.open(str(self.chemin), "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(config.TAUX)
            # À l'arrêt, on vide d'abord ce qui reste dans la file.
            while not (self.arret.is_set() and self.file.empty()):
                try:
                    morceau = self.file.get(timeout=0.5)
                except queue.Empty:
                    # Le tap du son système ne livre rien tant que rien ne joue :
                    # le silence est comblé ici, pour rester aligné sur le micro.
                    self._recaler(f, 0)
                    continue
                reste = np.concatenate([reste, morceau])
                while len(reste) >= config.BLOC:
                    d, reste = reste[:config.BLOC], reste[config.BLOC:]
                    self._recaler(f, len(d))
                    self._ecrire(f, d)
                    if np.sqrt(np.mean(d.astype(np.float32) ** 2)) > config.SEUIL_VOIX:
                        self.voix_s += len(d) / config.TAUX
                        if self.premiere_voix is None:
                            self.premiere_voix = self.ecrits / config.TAUX
                        self.derniere_voix = time.monotonic()
                        if self.type_ == "systeme":
                            sessions_audio.dernier_son_systeme = self.derniere_voix
            if len(reste):
                self._ecrire(f, reste)
            self._recaler(f, 0)


class Enregistrement:
    """Un enregistrement en cours, dans son propre dossier de la file."""

    def __init__(self, dossier):
        self.dossier = dossier
        self.debut = time.time()
        self.arret = threading.Event()
        self.arret_demande = False
        t0 = time.monotonic()
        self.pistes = [
            Piste("micro", dossier / "micro.wav", t0, self.arret),
            Piste("systeme", dossier / "systeme.wav", t0, self.arret),
        ]
        for p in self.pistes:
            p.start()
        self.capture = subprocess.Popen([aide.binaire(), "capture"], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        threading.Thread(target=self._lire, daemon=True, name="capture").start()
        threading.Thread(target=self._messages, daemon=True, name="capture-messages").start()

    def _lire(self):
        flux = self.capture.stdout
        pistes = {b"M": self.pistes[0], b"S": self.pistes[1]}
        while True:
            entete = flux.read(5)
            if len(entete) < 5:
                break
            n = struct.unpack("<I", entete[1:])[0]
            donnees = flux.read(n)
            if len(donnees) < n:
                break
            piste = pistes.get(entete[:1])
            if piste is not None:
                piste.file.put(np.frombuffer(donnees, dtype=np.int16))
        if not self.arret_demande:
            log.error("La capture s'est arrêtée d'elle-même (code %s)", self.capture.poll())

    def _messages(self):
        for ligne in self.capture.stderr:
            texte = ligne.decode("utf-8", "replace").strip()
            if texte.startswith("micro: "):
                self.pistes[0].peripheriques.append(texte[7:])
                log.info("Micro utilisé : %s", texte[7:])
            elif texte.startswith("systeme: "):
                self.pistes[1].peripheriques.append(texte[9:])
                log.info("Son de l'ordinateur capté sur : %s", texte[9:])
            elif texte.startswith("erreur: "):
                log.error("Capture : %s", texte[8:])
            elif texte:
                log.info("Capture : %s", texte.removeprefix("info: "))

    def voix(self):
        p = self.pistes[0]
        return p.voix_s, p.premiere_voix

    def calme(self):
        instants = [p.derniere_voix for p in self.pistes if p.derniere_voix is not None]
        return time.monotonic() - max(instants) if instants else float("inf")

    def duree(self):
        return time.time() - self.debut

    def arreter(self):
        self.arret_demande = True
        try:
            self.capture.terminate()
            self.capture.wait(timeout=5)
        except Exception:
            self.capture.kill()
        time.sleep(0.6)  # laisser les pistes vider leur file
        self.arret.set()
        for p in self.pistes:
            p.join(timeout=10)
        sessions_audio.dernier_son_systeme = None
        return {p.type_: p.peripheriques for p in self.pistes}
