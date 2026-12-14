"""Les visios à traiter : les lister, puis nommer les voix, poser le projet et les marquer traitées.

    python scripts/traiter.py liste [--toutes]
    python scripts/traiter.py traiter "<dossier de la visio>" [--voix "Interlocuteur 1=Prénom Nom"]... [--projet "<projet>"]

`liste` répond en JSON. `traiter` fait ce que fait la page Mes visios, par les mêmes fonctions. Utilisé
par la skill hypermic-traiter. Tout est vérifié avant la première écriture : une voix inconnue arrête
tout sans rien changer.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from hypermic import config, vue  # noqa: E402


def liste(toutes):
    visios = [{**_fiche(v), "dossier": str(config.SORTIE / v["id"])} for v in vue.liste()["visios"] if toutes or not v["traitee"]]
    print(json.dumps(visios, ensure_ascii=False, indent=1))


def _fiche(v):
    return {k: v[k] for k in ("date", "heure", "duree", "titre", "application", "participants", "voix", "projet",
                              "projet_auto", "compte_rendu", "traitee")}


def traiter(dossier, voix, projet):
    v = dossier.resolve()
    if v.is_file():
        v = v.parent
    config.SORTIE = v.parent.parent
    id_ = f"{v.parent.name}/{v.name}"
    connues = {t["nom"] for t in vue.visio(id_)["tours"]}
    paires = []
    for p in voix:
        ancien, egal, nouveau = p.partition("=")
        ancien, nouveau = ancien.strip(), nouveau.strip()
        if not egal or not nouveau:
            raise vue.ErreurVue(f"voix attendue sous la forme « Interlocuteur 1=Prénom Nom » : {p}")
        if ancien not in connues:
            raise vue.ErreurVue(f"pas de voix « {ancien} » dans cette visio (il y a : {', '.join(sorted(connues))})")
        paires.append((ancien, nouveau))
    if len({a for a, _ in paires}) < len(paires):
        raise vue.ErreurVue("une voix est nommée deux fois")
    # Un nouveau nom qui est l'étiquette d'une autre voix à renommer les mélangerait.
    if {n for _, n in paires} & {a for a, _ in paires}:
        raise vue.ErreurVue("un nouveau nom est aussi une voix à renommer : fais-le en deux fois")
    for ancien, nouveau in paires:
        vue.renommer_voix(id_, ancien, nouveau)
    if projet:
        vue.poser_projet(id_, projet)
    vue.marquer_traitee(id_, True)
    d = vue.visio(id_)
    print(json.dumps({"dossier": str(v), **_fiche(d)}, ensure_ascii=False, indent=1))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Les visios à traiter de HyperMic.")
    sous = ap.add_subparsers(dest="quoi", required=True)
    li = sous.add_parser("liste")
    li.add_argument("--toutes", action="store_true")
    li.add_argument("--transcriptions", type=Path, help="un autre dossier que celui de l'outil (essais)")
    tr = sous.add_parser("traiter")
    tr.add_argument("visio", type=Path)
    tr.add_argument("--voix", action="append", default=[])
    tr.add_argument("--projet", default="")
    o = ap.parse_args()
    try:
        if o.quoi == "liste":
            if o.transcriptions:
                config.SORTIE = o.transcriptions.resolve()
            liste(o.toutes)
        else:
            traiter(o.visio, o.voix, o.projet)
    except vue.ErreurVue as e:
        sys.exit(f"Impossible : {e}")


if __name__ == "__main__":
    main()
