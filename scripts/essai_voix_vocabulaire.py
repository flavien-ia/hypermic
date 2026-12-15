"""Essai des écritures de la page Mes visios : renommer une voix, modifier le vocabulaire.

    uv run python scripts/essai_voix_vocabulaire.py

Tout se passe dans un dossier temporaire : ni les vraies visios ni le vrai config.json ne sont touchés.
1. une voix renommée l'est dans tous ses tours, dans l'en-tête et dans le sommaire, pas dans le texte dit ;
2. un nom générique est aussi remplacé dans le compte rendu (« Interlocuteur 1 », pas « Interlocuteur 12 ») ;
3. donner à une voix le nom d'une autre les réunit ;
4. voix inconnue, nom vide : refusés, rien n'est écrit ;
5. le vocabulaire s'écrit dans config.json sans effacer le reste, nettoyé et sans doublon ;
6. un terme hors des limites de l'API est refusé, rien n'est écrit ;
7. les termes écrits partent bien à la transcription suivante.
"""
import os
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["HYPERMIC_LANGUE"] = "fr"  # les textes attendus sont en français, quel que soit l'ordinateur
from hypermic import config, rangement, vue  # noqa: E402

TEXTE = """---
date: 2026-12-01
debut: "10:00"
duree_min: 12
application: "Zoom"
participants_agenda: ["Paul Martin"]
voix: ["Interlocuteur 1", "Interlocuteur 12", "Interlocuteur 2", "Moi"]
projet: "Essai"
---

# Point d'essai

**Moi** (00:00:00) : Bonjour, **Interlocuteur 1** (00:00:05) n'est pas un tour de parole ici.
**Interlocuteur 1** (00:00:08) : Bonjour à tous.
**Interlocuteur 2** (00:00:16) : Oui, bonjour.
**Interlocuteur 12** (00:00:24) : Je suis là aussi.
**Interlocuteur 1** (00:00:32) : On commence.
"""
CR = "# Compte rendu\n\nInterlocuteur 1 ouvre la séance. Interlocuteur 12 écoute. Suites pour Interlocuteur 1.\n"


def refuse(appel, *args):
    try:
        appel(*args)
    except vue.ErreurVue as e:
        return str(e)
    raise AssertionError("aurait dû être refusé")


with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    config.SORTIE = d / "visios"
    config.RACINE = d
    (d / "config.json").write_text('{"nom": "Essai", "vocabulaire": ["Orange"], "classement_claude": false}', encoding="utf-8")
    v = config.SORTIE / "2026-12" / "2026-12-01 10h00 - Point d'essai"
    v.mkdir(parents=True)
    f = v / rangement.TRANSCRIPTION
    f.write_text(TEXTE, encoding="utf-8")
    (v / rangement.COMPTE_RENDU).write_text(CR, encoding="utf-8")
    id_ = f"2026-12/{v.name}"

    r = vue.renommer_voix(id_, "Interlocuteur 1", "  Paul   *Martin* ")
    texte = f.read_text(encoding="utf-8")
    assert r == {"voix": ["Interlocuteur 12", "Interlocuteur 2", "Moi", "Paul Martin"], "tours": 2}, r
    assert texte.count("**Paul Martin** (") == 2 and "**Interlocuteur 12** (00:00:24)" in texte, texte
    assert "Bonjour, **Interlocuteur 1** (00:00:05) n'est pas" in texte, "le texte dit ne doit pas changer"
    e = rangement.entete(texte)
    assert e["voix"] == r["voix"] and e["projet"] == "Essai" and e["duree_min"] == 12, e
    assert [t["nom"] for t in vue.visio(id_)["tours"]] == ["Moi", "Paul Martin", "Interlocuteur 2", "Interlocuteur 12", "Paul Martin"]
    assert "Paul Martin" in (config.SORTIE / rangement.SOMMAIRE).read_text(encoding="utf-8")
    print("1. voix renommée dans ses tours, l'en-tête et le sommaire : ok")

    cr = (v / rangement.COMPTE_RENDU).read_text(encoding="utf-8")
    assert cr == "# Compte rendu\n\nPaul Martin ouvre la séance. Interlocuteur 12 écoute. Suites pour Paul Martin.\n", cr
    print("2. nom générique remplacé dans le compte rendu : ok")

    r = vue.renommer_voix(id_, "Interlocuteur 2", "Paul Martin")
    assert r == {"voix": ["Interlocuteur 12", "Moi", "Paul Martin"], "tours": 1}, r
    vue.renommer_voix(id_, "Moi", "Claire")
    assert "Claire" not in (v / rangement.COMPTE_RENDU).read_text(encoding="utf-8")  # un vrai nom n'est pas cherché dans le compte rendu
    print("3. deux voix réunies sous un même nom : ok")

    avant = f.read_text(encoding="utf-8")
    refuse(vue.renommer_voix, id_, "Personne", "Paul")
    refuse(vue.renommer_voix, id_, "Claire", " * ")
    refuse(vue.renommer_voix, id_, "", "Paul")
    refuse(vue.renommer_voix, "2026-12/../ailleurs", "Claire", "Paul")
    assert f.read_text(encoding="utf-8") == avant
    print("4. voix inconnue, nom vide, visio inconnue : refusés, rien d'écrit : ok")

    r = vue.poser_vocabulaire(["Orange", "  Equisafe ", "orange", "", "Studio   Entremondes"])
    assert r["termes"] == ["Orange", "Equisafe", "Studio Entremondes"], r
    assert "Claude" in r["office"] and config.NOM not in r["office"]
    reglages = json.loads((d / "config.json").read_text(encoding="utf-8"))
    assert reglages == {"nom": "Essai", "vocabulaire": ["Orange", "Equisafe", "Studio Entremondes"], "classement_claude": False}, reglages
    assert vue.vocabulaire()["termes"] == r["termes"]
    print("5. vocabulaire écrit dans config.json, le reste gardé : ok")

    for mauvais in (["x" * 51], ["un deux trois quatre cinq six"], ["a<b"], "Orange", [f"terme{i}" for i in range(1000)]):
        refuse(vue.poser_vocabulaire, mauvais)
    assert json.loads((d / "config.json").read_text(encoding="utf-8")) == reglages
    print("6. terme hors limites refusé, rien d'écrit : ok")

    from datetime import date
    r = vue.marquer_traitee(id_, True)
    assert r["traitee"] == date.today().isoformat() and rangement.entete(f.read_text(encoding="utf-8"))["traitee"] == r["traitee"]
    assert vue.visio(id_)["traitee"] == r["traitee"] and rangement.entete(f.read_text(encoding="utf-8"))["projet"] == "Essai"
    sommaire = (config.SORTIE / rangement.SOMMAIRE).read_text(encoding="utf-8")
    assert f"Traitée le {date.today():%d/%m/%Y}." in sommaire and "dont 0 à traiter" in sommaire, sommaire
    assert vue.marquer_traitee(id_, True)["traitee"] == r["traitee"]  # déjà traitée : la date reste
    assert vue.marquer_traitee(id_, False)["traitee"] == "" and "traitee" not in rangement.entete(f.read_text(encoding="utf-8"))
    assert "dont 1 à traiter" in (config.SORTIE / rangement.SOMMAIRE).read_text(encoding="utf-8")
    print("8. visio marquée traitée puis à traiter : en-tête, page et sommaire suivent : ok")

    assert "Equisafe" in config.vocabulaire() and "Claude" in config.vocabulaire() and "Essai" not in config.vocabulaire()
    vue.poser_vocabulaire(["Orange"])
    assert "Equisafe" not in config.vocabulaire()
    print("7. les termes écrits partent à la transcription suivante : ok")

print("Tout est bon.")
