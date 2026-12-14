"""Prépare le partage d'une visio : un document Word dans son dossier, ou le texte à coller.

    python scripts/partager.py "<dossier de la visio>" [options]

    --contenu tout | compte-rendu | transcription   ce qu'on partage (tout à défaut)
    --de 12:30 --a 18:00                             seulement ce passage de la transcription
    --texte                                          écrit le texte à coller, sans faire de document
    --sortie <fichier.docx>                          où ranger le document (le dossier de la visio à défaut)

Rien n'est envoyé. Utilisé par la skill hypermic-partager ; la page Mes visios passe par le même
module (hypermic/partage.py).
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from hypermic import config, partage, vue  # noqa: E402


def secondes(s):
    try:
        morceaux = [int(x) for x in s.strip().split(":")]
    except ValueError:
        morceaux = []
    if not 1 <= len(morceaux) <= 3 or any(m < 0 for m in morceaux):
        raise argparse.ArgumentTypeError(f"temps attendu sous la forme 12:30 ou 1:02:30 : {s}")
    if len(morceaux) == 1:
        morceaux.append(0)  # « 12 » : la douzième minute
    total = 0
    for m in morceaux:
        total = total * 60 + m
    return total


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Prépare le partage d'une visio (rien n'est envoyé).")
    ap.add_argument("visio", type=Path)
    ap.add_argument("--contenu", choices=["tout", "compte-rendu", "transcription"], default="tout")
    ap.add_argument("--de", type=secondes)
    ap.add_argument("--a", type=secondes)
    ap.add_argument("--texte", action="store_true")
    ap.add_argument("--sortie", type=Path)
    o = ap.parse_args()
    v = o.visio.resolve()
    if v.is_file():
        v = v.parent
    config.SORTIE = v.parent.parent  # le dossier des transcriptions, d'après la visio donnée
    try:
        d = vue.visio(f"{v.parent.name}/{v.name}")
        p = partage.preparer(d, compte_rendu=o.contenu != "transcription",
                             transcription=o.contenu != "compte-rendu", de=o.de, a=o.a)
    except (vue.ErreurVue, partage.RienAPartager) as e:
        sys.exit(f"Partage impossible : {e}")
    if o.texte:
        print(partage.texte(p), end="")
        return
    cible = o.sortie or v / partage.nom_fichier(p, d["date"])
    cible.write_bytes(partage.docx(p))
    print(cible)


if __name__ == "__main__":
    main()
