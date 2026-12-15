"""La langue de l'interface : français ou anglais, celle de l'ordinateur.

Les textes sont écrits en français dans le code, et passés à `t("...", nom=valeur)` ; leur anglais
est dans hypermic/textes/en.json ({français: anglais}), que la page Mes visios utilise aussi (sa
fonction `T`). Un texte sans traduction s'affiche en français : scripts/essai_langue.py le refuse.

Un ordinateur en français donne le français, tout autre l'anglais ; `"langue": "fr"` ou `"en"` dans
config.json passe outre. Restent en français : les noms de dossiers et de fichiers de l'outil
(« A transcrire », « Comptes rendus », compte-rendu.md...), que ses programmes et ses skills
cherchent sous ce nom, SOMMAIRE.md (lu par l'IA) et les journaux.
"""
import json
import os
import re
import subprocess
import sys

from . import config

TEXTES = config.RACINE / "hypermic" / "textes" / "en.json"
_anglais = None
_systeme = None


def _du_systeme():
    """« fr » si le système est en français, sinon « en »."""
    global _systeme
    if _systeme is None:
        code = os.environ.get("HYPERMIC_LANGUE", "")  # pour les essais : ne dépend pas de la machine
        try:
            if code:
                pass
            elif sys.platform == "win32":
                import ctypes
                code = "fr" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x0C else "en"
            elif sys.platform == "darwin":
                r = subprocess.run(["defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True, timeout=5)
                code = next((m for m in r.stdout.replace('"', " ").replace(",", " ").split() if m[:2].isalpha()), "")
        except Exception:
            pass
        code = code or os.environ.get("LANG", "")
        _systeme = "fr" if code.lower().startswith("fr") else "en"
    return _systeme


def courante():
    choisie = config._reglages().get("langue")
    return choisie if choisie in ("fr", "en") else _du_systeme()


def anglais():
    global _anglais
    if _anglais is None:
        _anglais = json.loads(TEXTES.read_text(encoding="utf-8"))
    return _anglais


def t(francais, *, langue=None, **valeurs):
    """Le texte dans la langue de l'interface (ou dans `langue`), `{nom}` remplacé par la valeur donnée."""
    texte = anglais().get(francais, francais) if (langue or courante()) == "en" else francais
    return re.sub(r"\{(\w+)\}", lambda m: str(valeurs[m[1]]) if m[1] in valeurs else m[0], texte)


def prenom():
    """Le nom donné à la voix de la personne : son prénom, ou « Moi » dans sa langue."""
    return t("Moi") if config.NOM == "Moi" else config.NOM


def poser(langue):
    if langue not in ("fr", "en"):
        raise ValueError("langue inconnue")
    config.ecrire_reglage("langue", langue)
