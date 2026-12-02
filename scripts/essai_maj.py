"""Essai de l'installation des mises à jour, sans réseau ni vraie installation.

    uv run python scripts/essai_maj.py

Fabrique dans un dossier temporaire une fausse installation (version 1.0.0) et une
fausse version 1.0.1 préparée, puis vérifie :
1. l'installation : fichiers remplacés, ajoutés, retirés ; réglages et secrets intacts ;
2. l'échec (dépendances) : tout revient comme avant, la version est marquée en échec ;
3. l'outil déjà en marche (Windows) : rien n'est touché, la version reste préparée ;
4. une copie de développement (.git) : rien n'est touché ;
5. un paquet piégé (chemin « .. ») : refusé.
"""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import miseajour  # noqa: E402

LIBRE = lambda: False  # noqa: E731  (l'outil peut tourner sur la machine de l'essai)


def ecrire(racine, fichiers):
    for nom, texte in fichiers.items():
        f = racine / nom
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(texte, encoding="utf-8")


def installation(base):
    racine = base / "installe"
    ecrire(racine, {
        "VERSION": "1.0.0\n", "hypermic.pyw": "ancien", "hypermic/a.py": "a ancien", "hypermic/vieux.py": "à retirer",
        "uv.lock": "lock 1", "config.json": '{"nom": "Camille"}', ".env": "ELEVENLABS_API_KEY=secret",
        "CLAUDE.local.md": "notes de la machine", "FICHIERS": "VERSION\nhypermic.pyw\nhypermic/a.py\nhypermic/vieux.py\nuv.lock\n",
    })
    return racine


def preparer(base, maj, lock="lock 1"):
    dossier = maj / "1.0.1"
    ecrire(dossier / "HyperMic", {
        "VERSION": "1.0.1\n", "hypermic.pyw": "nouveau", "hypermic/a.py": "a nouveau", "hypermic/neuf.py": "ajouté",
        "uv.lock": lock, "FICHIERS": "VERSION\nhypermic.pyw\nhypermic/a.py\nhypermic/neuf.py\nuv.lock\n",
    })
    (maj / "prete.json").write_text(json.dumps({"version": "1.0.1", "dossier": str(dossier)}), encoding="utf-8")


def lire(racine, nom):
    f = racine / nom
    return f.read_text(encoding="utf-8") if f.exists() else None


def essai_installation(base):
    racine, maj = installation(base / "1"), base / "1" / "maj"
    preparer(base / "1", maj)
    relancer = miseajour.appliquer(racine, maj, argv=[], autre_instance=LIBRE)
    assert not relancer
    assert lire(racine, "VERSION").strip() == "1.0.1"
    assert lire(racine, "hypermic/a.py") == "a nouveau" and lire(racine, "hypermic/neuf.py") == "ajouté"
    assert lire(racine, "hypermic/vieux.py") is None, "le fichier retiré de la version doit disparaître"
    assert lire(racine, "config.json") == '{"nom": "Camille"}' and lire(racine, ".env") == "ELEVENLABS_API_KEY=secret"
    assert lire(racine, "CLAUDE.local.md") == "notes de la machine"
    assert not (maj / "prete.json").exists() and not (maj / "1.0.1").exists()
    r = miseajour.resultat(maj)
    assert r["ok"] and r["version"] == "1.0.1" and r["avant"] == "1.0.0" and not r["dependances"], r
    print("1. installation : ok")


def essai_echec(base):
    racine, maj = installation(base / "2"), base / "2" / "maj"
    preparer(base / "2", maj, lock="lock 2")
    appels = []

    def executer(commande, dossier):
        appels.append(lire(dossier, "uv.lock"))
        if len(appels) == 1:
            raise RuntimeError("uv sync a échoué : réseau coupé")

    miseajour._uv = lambda: "uv"
    assert not miseajour.appliquer(racine, maj, argv=[], executer=executer, autre_instance=LIBRE)
    assert appels == ["lock 2", "lock 1"], appels  # essai, puis retour aux dépendances d'avant
    assert lire(racine, "VERSION").strip() == "1.0.0" and lire(racine, "hypermic/a.py") == "a ancien"
    assert lire(racine, "hypermic/vieux.py") == "à retirer" and lire(racine, "hypermic/neuf.py") is None
    assert json.loads((maj / "echecs.json").read_text(encoding="utf-8")) == ["1.0.1"]
    r = miseajour.resultat(maj)
    assert not r["ok"] and "réseau coupé" in r["erreur"] and "remis" in r["erreur"], r
    print("2. échec et retour en arrière : ok")


def essai_en_marche(base):
    if sys.platform != "win32":
        print("3. outil déjà en marche : essai Windows seulement")
        return
    import ctypes
    racine, maj = installation(base / "3"), base / "3" / "maj"
    preparer(base / "3", maj)
    h = ctypes.windll.kernel32.CreateMutexW(None, False, "Global\\hypermic")
    try:
        assert not miseajour.appliquer(racine, maj, argv=[])
    finally:
        ctypes.windll.kernel32.CloseHandle(h)
    assert lire(racine, "VERSION").strip() == "1.0.0" and (maj / "prete.json").exists()
    print("3. outil déjà en marche : ok (rien touché, version gardée pour plus tard)")


def essai_developpement(base):
    racine, maj = installation(base / "4"), base / "4" / "maj"
    (racine / ".git").mkdir()
    preparer(base / "4", maj)
    assert not miseajour.appliquer(racine, maj, argv=[], autre_instance=LIBRE)
    assert lire(racine, "VERSION").strip() == "1.0.0" and not (maj / "prete.json").exists()
    print("4. copie de développement : ok")


def essai_paquet_piege(base):
    z = base / "piege.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("HyperMic/VERSION", "9.9.9")
        f.writestr("HyperMic/../../dehors.txt", "non")
    try:
        miseajour._extraire(z, base / "piege")
    except RuntimeError as e:
        assert "refusé" in str(e)
        assert not (base / "dehors.txt").exists()
        print("5. paquet piégé : ok (refusé)")
        return
    raise AssertionError("le paquet piégé aurait dû être refusé")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        base = Path(d)
        essai_installation(base)
        essai_echec(base)
        essai_en_marche(base)
        essai_developpement(base)
        essai_paquet_piege(base)
    print("tout est bon")
