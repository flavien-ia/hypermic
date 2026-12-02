"""Mises à jour automatiques de HyperMic.

Deux moments :

- pendant que l'outil tourne (fil « mises à jour » de hypermic/app.py), `chercher()`
  regarde la dernière version publiée sur GitHub (flavien-ia/hypermic, page Releases).
  Si elle est plus récente, il télécharge le zip du système, vérifie son empreinte
  SHA-256 et le prépare dans ~/.hypermic/maj/. L'outil se relance dès qu'il est libre
  (aucun enregistrement, aucune transcription en cours, aucune question ouverte) ;
- au lancement, avant de charger quoi que ce soit d'autre (hypermic.pyw), `appliquer()`
  remplace les fichiers du projet par ceux de la version préparée, retire ceux qu'elle
  n'a plus, met à jour les dépendances si `uv.lock` a changé, reconstruit l'application
  Mac si `mac/main.swift` a changé, et remet tout comme avant au moindre échec.

Jamais touchés : `.env`, `config.json`, `CLAUDE.local.md`, `.venv/`, `mac/build/`, `.git/`.
Désactivé dans une copie de développement (dossier `.git` présent : on y passe par git)
et par `config.json`, `{"mises_a_jour": false}`.

Ce module n'utilise que la bibliothèque standard pour appliquer : il tourne avant les
dépendances, que `uv sync` peut remplacer. Le téléchargement passe par requests,
dont les certificats marchent aussi avec le Python d'uv sur Mac.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path, PurePosixPath

DEPOT_GITHUB = "flavien-ia/hypermic"
RACINE = Path(__file__).resolve().parent
MAJ = Path.home() / ".hypermic" / "maj"
MANIFESTE = "FICHIERS"            # liste des fichiers du paquet, écrite par windows/paquet.ps1
SOMMES = "SHA256SUMS.txt"         # empreintes des zips, publiées avec chaque version
CODE_RELANCE = 75                 # Mac : le LaunchAgent relance l'outil quand il sort sur ce code
PROTEGES = {".env", "config.json", "CLAUDE.local.md"}
DOSSIERS_PROTEGES = (".venv/", "mac/build/", ".git/", "installateurs/")
SANS_FENETRE = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# ----- versions -----

def version_actuelle(racine=RACINE):
    try:
        return (racine / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return "0"


def _cle(version):
    """« 1.2.10 » -> (1, 2, 10), pour comparer."""
    return tuple(int(n) for n in re.findall(r"\d+", version)[:3]) or (0,)


def systeme():
    return "mac" if sys.platform == "darwin" else "windows"


def nom_zip():
    return f"HyperMic-{systeme()}.zip"


def actives(racine=RACINE):
    """(True, "") si les mises à jour automatiques sont permises ici, sinon (False, raison)."""
    if (racine / ".git").exists():
        return False, "copie de développement (dossier .git) : les mises à jour passent par git"
    try:
        reglages = json.loads((racine / "config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        reglages = {}
    if reglages.get("mises_a_jour") is False:
        return False, "désactivées dans config.json"
    return True, ""


def _lire_json(f, defaut):
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaut


def _ecrire_json(f, donnees):
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f.name + ".tmp")
    tmp.write_text(json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, f)


def _empreinte(f):
    h = hashlib.sha256()
    with open(f, "rb") as fh:
        for bloc in iter(lambda: fh.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def _protege(chemin):
    return chemin in PROTEGES or chemin.startswith(DOSSIERS_PROTEGES)


def _chemin_sur(chemin):
    """Un chemin relatif du projet, sans « .. » ni racine : sinon None."""
    p = PurePosixPath(chemin.replace("\\", "/"))
    if not chemin or p.is_absolute() or ".." in p.parts or ":" in chemin:
        return None
    return p.as_posix()


# ----- chercher et préparer (pendant que l'outil tourne) -----

def chercher(racine=RACINE, maj=MAJ, journal=None):
    """Prépare la dernière version si elle est plus récente. Rend son numéro, ou None.

    Lève une exception si GitHub ne répond pas ou si le paquet est abîmé."""
    import requests

    dire = journal or (lambda *a: None)
    entetes = {"User-Agent": "HyperMic", "Accept": "application/vnd.github+json"}
    r = requests.get(f"https://api.github.com/repos/{DEPOT_GITHUB}/releases/latest", headers=entetes, timeout=20)
    if r.status_code == 404:
        return None  # aucune version publiée
    r.raise_for_status()
    publiee = r.json()
    version = publiee["tag_name"].lstrip("vV")
    if _cle(version) <= _cle(version_actuelle(racine)):
        return None
    if version in _lire_json(maj / "echecs.json", []):
        return None  # cette version a déjà échoué ici : on attend la suivante
    prete = _lire_json(maj / "prete.json", {})
    if prete.get("version") == version and (Path(prete.get("dossier", "")) / "HyperMic" / "VERSION").exists():
        return version

    fichiers = {a["name"]: a for a in publiee.get("assets", [])}
    paquet = fichiers.get(nom_zip())
    if not paquet:
        raise RuntimeError(f"la version {version} n'a pas de paquet {nom_zip()}")
    attendue = None
    if fichiers.get(SOMMES):
        s = requests.get(fichiers[SOMMES]["browser_download_url"], headers={"User-Agent": "HyperMic"}, timeout=30)
        s.raise_for_status()
        for ligne in s.text.splitlines():
            morceaux = ligne.split()
            if len(morceaux) == 2 and morceaux[1].lstrip("*") == nom_zip():
                attendue = morceaux[0].lower()
    digest = (paquet.get("digest") or "").lower()
    if digest.startswith("sha256:"):
        if attendue and attendue != digest[7:]:
            raise RuntimeError("les empreintes publiées ne concordent pas")
        attendue = digest[7:]
    if not attendue:
        raise RuntimeError(f"la version {version} ne publie pas l'empreinte de son paquet")

    maj.mkdir(parents=True, exist_ok=True)
    zip_ = maj / f"{version}.zip"
    partiel = zip_.with_name(zip_.name + ".part")
    dire(f"Téléchargement de la version {version}")
    with requests.get(paquet["browser_download_url"], headers={"User-Agent": "HyperMic"}, stream=True, timeout=60) as t:
        t.raise_for_status()
        with open(partiel, "wb") as f:
            for bloc in t.iter_content(1 << 16):
                f.write(bloc)
    if _empreinte(partiel) != attendue:
        partiel.unlink(missing_ok=True)
        raise RuntimeError(f"empreinte du paquet {version} incorrecte : fichier abîmé ou modifié, rien n'est installé")
    os.replace(partiel, zip_)

    dossier = maj / version
    shutil.rmtree(dossier, ignore_errors=True)
    try:
        _extraire(zip_, dossier)
        lue = (dossier / "HyperMic" / "VERSION").read_text(encoding="utf-8").strip()
        if lue != version or not (dossier / "HyperMic" / "hypermic.pyw").exists():
            raise RuntimeError(f"le paquet {version} est incomplet ou annonce la version {lue}")
    except Exception:
        shutil.rmtree(dossier, ignore_errors=True)
        raise
    finally:
        zip_.unlink(missing_ok=True)
    _ecrire_json(maj / "prete.json", {"version": version, "dossier": str(dossier),
                                      "notes": (publiee.get("body") or "")[:2000]})
    return version


def _extraire(zip_, dossier):
    with zipfile.ZipFile(zip_) as z:
        for info in z.infolist():
            chemin = _chemin_sur(info.filename)
            if chemin is None or not (chemin == "HyperMic" or chemin.startswith("HyperMic/")):
                raise RuntimeError(f"chemin refusé dans le paquet : {info.filename}")
        z.extractall(dossier)


# ----- appliquer (au lancement, avant tout le reste) -----

def _autre_instance():
    """True si HyperMic tourne déjà (la veille passe toutes les 10 min) : ne rien toucher."""
    if sys.platform == "win32":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.CreateMutexW(None, False, "Global\\hypermic")
        deja = k.GetLastError() == 183  # ERROR_ALREADY_EXISTS
        if h:
            k.CloseHandle(h)  # rendu tout de suite : l'outil le reprend lui-même
        return deja
    import fcntl
    verrou = Path.home() / ".hypermic" / "instance.lock"
    verrou.parent.mkdir(parents=True, exist_ok=True)
    with open(verrou, "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return True
        fcntl.flock(f, fcntl.LOCK_UN)
    return False


def _attendre_fin(pid, delai=60):
    """Windows : l'ancienne instance, qui a lancé celle-ci, doit avoir fini avant qu'on touche à ses fichiers."""
    if sys.platform != "win32":
        return
    import ctypes
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if h:
        k.WaitForSingleObject(h, delai * 1000)
        k.CloseHandle(h)


def _uv():
    nom = "uv.exe" if sys.platform == "win32" else "uv"
    candidats = [shutil.which("uv"), Path.home() / ".local" / "bin" / nom, Path.home() / ".cargo" / "bin" / nom]
    if sys.platform == "win32":
        candidats.append(Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links" / nom)
    else:
        candidats += [Path("/opt/homebrew/bin/uv"), Path("/usr/local/bin/uv")]
    for c in candidats:
        if c and Path(c).is_file():
            return str(c)
    raise RuntimeError("uv introuvable : impossible de mettre à jour les dépendances")


def _executer(commande, racine):
    r = subprocess.run(commande, cwd=racine, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=900, creationflags=SANS_FENETRE)
    if r.returncode != 0:
        raise RuntimeError(f"{' '.join(commande[:3])} a échoué : {(r.stderr or r.stdout).strip()[-400:]}")


def _differe(a, b):
    if a.exists() != b.exists():
        return True
    return a.exists() and _empreinte(a) != _empreinte(b)


def appliquer(racine=RACINE, maj=MAJ, argv=None, executer=_executer, autre_instance=None):
    """Installe la version préparée s'il y en a une. Rend True s'il faut relancer l'outil
    (Mac, application reconstruite : elle doit tourner sous son nouvel exécutable).

    Ne lève jamais : un échec remet les fichiers d'avant et se note dans resultat.json."""
    argv = sys.argv if argv is None else argv
    if "--apres-maj" in argv:
        try:
            _attendre_fin(int(argv[argv.index("--apres-maj") + 1]))
        except (IndexError, ValueError):
            pass
    prete = _lire_json(maj / "prete.json", None)
    if not prete:
        return False
    version = prete.get("version", "")
    source = Path(prete.get("dossier", "")) / "HyperMic"
    ok, _ = actives(racine)
    if not ok or _cle(version) <= _cle(version_actuelle(racine)) or not (source / "VERSION").exists():
        _nettoyer(maj, prete)
        return False
    try:
        if (autre_instance or _autre_instance)():
            return False  # l'outil tourne : il se relancera lui-même quand il sera libre
    except Exception:
        return False

    avant = version_actuelle(racine)
    nouveaux = sorted(p.relative_to(source).as_posix() for p in source.rglob("*") if p.is_file())
    nouveaux = [f for f in nouveaux if _chemin_sur(f) and not _protege(f)]
    anciens = []
    if (racine / MANIFESTE).exists():
        anciens = [_chemin_sur(l.strip()) for l in (racine / MANIFESTE).read_text(encoding="utf-8").splitlines()]
    a_retirer = sorted({f for f in anciens if f and not _protege(f)} - set(nouveaux))
    a_retirer = [f for f in a_retirer if (racine / f).is_file()]
    lock_change = _differe(racine / "uv.lock", source / "uv.lock")
    swift_change = systeme() == "mac" and _differe(racine / "mac" / "main.swift", source / "mac" / "main.swift")

    sauvegarde = maj / "sauvegarde"
    shutil.rmtree(sauvegarde, ignore_errors=True)
    existaient = []
    for f in nouveaux + a_retirer:
        if (racine / f).is_file():
            (sauvegarde / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(racine / f, sauvegarde / f)
            existaient.append(f)
    ecrits = []
    try:
        for f in nouveaux:
            cible = racine / f
            cible.parent.mkdir(parents=True, exist_ok=True)
            tmp = cible.with_name(cible.name + ".maj-tmp")
            shutil.copy2(source / f, tmp)
            os.replace(tmp, cible)
            ecrits.append(f)
        for f in a_retirer:
            (racine / f).unlink()
        if lock_change:
            executer([_uv(), "sync", "--frozen"], racine)
        if swift_change:
            executer(["bash", "mac/installer.sh", "--construire"], racine)
    except Exception as e:
        erreur = str(e)[:500]
        try:
            for f in ecrits:
                if f not in existaient:
                    (racine / f).unlink(missing_ok=True)
            for f in existaient:
                (racine / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(sauvegarde / f, racine / f)
            if lock_change:
                executer([_uv(), "sync", "--frozen"], racine)
            retour = "les fichiers d'avant sont remis"
        except Exception as e2:
            retour = f"retour en arrière incomplet ({str(e2)[:200]}) : réinstaller l'outil"
        echecs = _lire_json(maj / "echecs.json", [])
        _ecrire_json(maj / "echecs.json", sorted(set(echecs) | {version}))
        _ecrire_json(maj / "resultat.json", {"ok": False, "version": version, "avant": avant,
                                             "erreur": f"{erreur} ; {retour}", "date": time.time()})
        _nettoyer(maj, prete)
        return False

    _ecrire_json(maj / "resultat.json", {"ok": True, "version": version, "avant": avant,
                                         "dependances": lock_change, "application": swift_change,
                                         "notes": prete.get("notes", ""), "date": time.time()})
    _nettoyer(maj, prete)
    return swift_change


def _nettoyer(maj, prete):
    (maj / "prete.json").unlink(missing_ok=True)
    if prete and prete.get("dossier"):
        dossier = Path(prete["dossier"])
        if dossier.parent == maj:
            shutil.rmtree(dossier, ignore_errors=True)
    shutil.rmtree(maj / "sauvegarde", ignore_errors=True)


def resultat(maj=MAJ):
    """Le compte rendu de la dernière installation, lu une fois puis effacé."""
    f = maj / "resultat.json"
    r = _lire_json(f, None)
    f.unlink(missing_ok=True)
    return r
