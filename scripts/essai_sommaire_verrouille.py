"""Essai : SOMMAIRE.md tenu ouvert par un autre programme (Dropbox qui synchronise, sous Windows).

    uv run python scripts/essai_sommaire_verrouille.py

1. tenu ouvert un instant : le sommaire est refait dès qu'il est libéré ;
2. tenu ouvert tout du long : l'action de la page réussit quand même (le champ est écrit dans
   la transcription), le sommaire attend le prochain passage, et aucun .tmp ne traîne.
Sous Windows seulement : ailleurs, un fichier ouvert se remplace sans difficulté.
"""
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["HYPERMIC_LANGUE"] = "fr"  # les textes attendus sont en français, quel que soit l'ordinateur
from hypermic import config, rangement, vue  # noqa: E402

if sys.platform != "win32":
    print("Essai propre à Windows : rien à vérifier ici.")
    sys.exit(0)

TEXTE = '---\ndate: 2026-12-01\ndebut: "10:00"\nduree_min: 12\nvoix: ["Moi"]\n---\n\n# Essai\n\n**Moi** (00:00:00) : Bonjour.\n'

with tempfile.TemporaryDirectory() as d:
    config.SORTIE = Path(d)
    v = config.SORTIE / "2026-12" / "2026-12-01 10h00 - Essai"
    v.mkdir(parents=True)
    (v / rangement.TRANSCRIPTION).write_text(TEXTE, encoding="utf-8")
    id_ = f"2026-12/{v.name}"
    rangement.refaire_sommaire()
    sommaire = config.SORTIE / rangement.SOMMAIRE

    # 1. Tenu ouvert une seconde (open de Python ne partage pas la suppression : le remplacement est refusé).
    verrou = open(sommaire, "rb")
    threading.Timer(1.0, verrou.close).start()
    debut = time.time()
    vue.marquer_traitee(id_, True)
    assert "Traitée le" in sommaire.read_text(encoding="utf-8"), "sommaire pas refait après la libération"
    print(f"1. tenu ouvert une seconde : sommaire refait après {time.time() - debut:.1f} s : ok")

    # 2. Tenu ouvert tout du long.
    with open(sommaire, "rb"):
        r = vue.marquer_traitee(id_, False)
        assert r["traitee"] == "", r
        assert "traitee" not in rangement.entete((v / rangement.TRANSCRIPTION).read_text(encoding="utf-8"))
        assert not (config.SORTIE / (rangement.SOMMAIRE + ".tmp")).exists(), ".tmp oublié"
    assert "Traitée le" in sommaire.read_text(encoding="utf-8")  # pas encore refait...
    rangement.refaire_sommaire()                                    # ...le prochain passage s'en charge
    assert "Traitée le" not in sommaire.read_text(encoding="utf-8")
    print("2. tenu ouvert tout du long : action enregistrée, sommaire refait au passage suivant : ok")

print("Tout est bon.")
