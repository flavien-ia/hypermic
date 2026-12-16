"""Essai de la surveillance du dossier « A transcrire » (logique seule, aucun réseau).

Vérifie : un fichier nouveau attend d'être stable, les fichiers qui ne sont pas de l'audio
ou qui sont temporaires sont ignorés, un échec déclenche un nouvel essai plus tard (pas
tout de suite), un fichier traité disparaît du suivi, et l'abandon après trop d'échecs.

    uv run python scripts/essai_depot_surveillance.py <dossier d'essai>
"""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["HYPERMIC_LANGUE"] = "fr"  # les textes attendus sont en français, quel que soit l'ordinateur
from hypermic import app, config, transcription  # noqa: E402
# Jamais la vraie file d'attente : l'essai vide la file à la fin, et effacerait un vrai enregistrement
# qui attend sa transcription (arrivé le 16/12/2026).
import tempfile as _tempfile  # noqa: E402
config.FILE = Path(_tempfile.mkdtemp(prefix="hypermic-essai-file-"))

racine = Path(sys.argv[1])
depot = racine / "A transcrire"
depot.mkdir(parents=True, exist_ok=True)
config.DEPOT = depot
config.DEPOT_STABLE = 0
appels = []


def faux_traiter(f):
    appels.append(f.name)
    if len(appels) == 1:
        raise RuntimeError("panne simulée")
    f.unlink()
    return Path("resultat.md")


transcription.traiter_fichier = faux_traiter


class Faux:
    def __getattr__(self, n):
        return lambda *a, **k: None


a = app.App()
a.icone = Faux()
vus, echecs = {}, {}
fichier = depot / "a.m4a"
fichier.write_bytes(b"x" * 100)
(depot / "notes.txt").write_bytes(b"x" * 100)       # pas de l'audio
(depot / ".temp.m4a").write_bytes(b"x" * 100)       # fichier temporaire
(depot / "vide.m4a").write_bytes(b"")               # pas encore synchronisé


def passage(titre):
    a._passage_depot(vus, echecs)
    print(f"{titre:52} appels : {appels}")


passage("1. fichier vu pour la première fois")
fichier.write_bytes(b"x" * 200)
passage("2. sa taille change (synchro en cours)")
passage("3. stable : transcription, elle échoue")
passage("4. juste après : attente avant le nouvel essai")
echecs[fichier] = (1, 0)
passage("5. délai écoulé : nouvel essai, il réussit")
passage("6. le fichier a disparu : suivi nettoyé")
print("   suivi vide :", not [f for f in vus if f.name == "a.m4a"], "| fichier retiré :", not fichier.exists())

abandon = depot / "b.m4a"
abandon.write_bytes(b"x" * 100)
a._passage_depot(vus, echecs)
echecs[abandon] = (config.DEPOT_ESSAIS, 0)
passage("7. fichier déjà échoué 5 fois : abandonné")
print("   ignorés, jamais transcrits :", sorted(n for n in ("notes.txt", ".temp.m4a", "vide.m4a") if n in appels) == [])
