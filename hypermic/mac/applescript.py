"""Lire les onglets des navigateurs et les fenêtres des applications par AppleScript.

Chaque navigateur n'est interrogé que s'il tourne déjà (pgrep), sinon AppleScript
le lancerait, ou demanderait où il se trouve s'il n'est pas installé. La
première fois, macOS demande d'autoriser HyperMic à piloter chaque navigateur.
"""
import logging
import subprocess

log = logging.getLogger("hypermic")

# Nom du processus (pgrep) -> (nom de l'application pour AppleScript, propriété du titre d'un onglet)
NAVIGATEURS = {
    "Google Chrome": ("Google Chrome", "title"),
    "Brave Browser": ("Brave Browser", "title"),
    "Microsoft Edge": ("Microsoft Edge", "title"),
    "Arc": ("Arc", "title"),
    "Safari": ("Safari", "name"),
}
_refus = set()


def executer(script, timeout=10):
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[:200])
    return r.stdout.rstrip("\n")


def tourne(processus):
    return subprocess.run(["pgrep", "-xq", processus]).returncode == 0


def _signaler_refus(cible, erreur):
    if cible not in _refus:
        _refus.add(cible)
        log.info("Lecture impossible de %s (autorisation à donner dans Réglages Système, "
                 "Confidentialité et sécurité, Automatisation) : %s", cible, erreur)


def onglets():
    """Titres de tous les onglets des navigateurs ouverts."""
    titres = []
    for processus, (app, prop) in NAVIGATEURS.items():
        if not tourne(processus):
            continue
        script = f'''
set acc to ""
tell application "{app}"
    repeat with w in windows
        repeat with t in tabs of w
            set acc to acc & ({prop} of t) & linefeed
        end repeat
    end repeat
end tell
return acc'''
        try:
            titres += [t for t in executer(script).split("\n") if t]
        except Exception as e:
            _signaler_refus(app, e)
    return titres


def fenetres(processus):
    """Noms des fenêtres d'une application (accessibilité de macOS), [] si elle ne tourne pas."""
    if not tourne(processus):
        return []
    try:
        sortie = executer(f'''
set AppleScript's text item delimiters to linefeed
tell application "System Events" to tell process "{processus}" to return (name of every window) as text''')
        return [t for t in sortie.split("\n") if t]
    except Exception as e:
        _signaler_refus(f"les fenêtres de {processus}", e)
        return []


def premier_plan():
    """Titre de ce qu'on a sous les yeux : l'onglet actif si un navigateur est devant, sinon le nom de l'application."""
    try:
        app = executer('tell application "System Events" to return name of first process whose frontmost is true')
    except Exception:
        return ""
    if app in NAVIGATEURS:
        nom, prop = NAVIGATEURS[app]
        actif = "current tab" if nom == "Safari" else "active tab"
        try:
            return executer(f'tell application "{nom}" to return {prop} of {actif} of front window')
        except Exception:
            return app
    return app


def adresse_premier_plan():
    """Adresse de l'onglet actif si un navigateur est devant, sinon ""."""
    try:
        app = executer('tell application "System Events" to return name of first process whose frontmost is true')
        if app not in NAVIGATEURS:
            return ""
        nom, _ = NAVIGATEURS[app]
        actif = "current tab" if nom == "Safari" else "active tab"
        return executer(f'tell application "{nom}" to return URL of {actif} of front window')
    except Exception:
        return ""
