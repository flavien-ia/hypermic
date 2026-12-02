"""Classement par Claude Code : proposer le projet d'une visio que l'apprentissage n'a pas su classer.

Facultatif, et seulement si la personne l'a accepté (`"classement_claude": true` dans
config.json, posé à l'installation ou depuis la page Mes visios). HyperMic lance alors
Claude Code sans fenêtre (`claude -p`), avec le compte Claude de la personne : pas de
deuxième clé, un peu de son abonnement (petit modèle, environ 3 000 jetons par visio).
Ce qui part chez Anthropic : le titre, les participants et le début de la transcription.

Claude Code tourne à nu : aucun réglage, aucun CLAUDE.md, aucune skill, aucun outil,
aucun serveur MCP, aucune session gardée. Il choisit parmi les projets existants ou
aucun, jamais un nouveau. Sans Claude Code en ligne de commande, rien ne se passe.
"""
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import config

log = logging.getLogger(__name__)

CLE = "classement_claude"
MODELE = "haiku"
EXTRAIT = 6000      # caractères de transcription envoyés (environ deux pages)
DELAI = 120         # s au plus pour une réponse

CONSIGNES = (
    "Tu ranges les visios d'une personne dans ses projets. On te donne une visio (titre, "
    "application, participants, début de la transcription) et la liste de ses projets, chacun "
    "avec quelques titres de visios déjà classées dedans. Choisis le projet dont parle la visio, "
    "seulement parmi ceux de la liste, écrit exactement pareil. Si aucun ne correspond "
    "clairement, choisis aucun : mieux vaut ne rien proposer que se tromper. Réponds uniquement "
    'par un objet JSON : {"projet": "<nom exact, ou chaîne vide>", "raison": "<pourquoi, en '
    'quinze mots au plus, en français>"}.'
)


def choix():
    """True (accepté), False (refusé) ou None (pas encore demandé)."""
    v = config._reglages().get(CLE)
    return v if isinstance(v, bool) else None


def poser_choix(valeur):
    """Écrit le choix dans config.json, sans toucher au reste."""
    f = config.RACINE / "config.json"
    reglages = config._reglages()
    reglages[CLE] = bool(valeur)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(reglages, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, f)
    log.info("Classement par Claude Code : %s", "activé" if valeur else "refusé")


def trouver():
    """Le chemin de Claude Code en ligne de commande, ou None.

    L'outil démarre par une tâche planifiée ou un LaunchAgent, dont le PATH est court :
    on regarde aussi là où l'installeur officiel le pose."""
    trouve = shutil.which("claude")
    if trouve:
        return trouve
    maison = Path.home()
    candidats = [maison / ".local" / "bin" / "claude", maison / ".claude" / "local" / "claude",
                 Path("/opt/homebrew/bin/claude"), Path("/usr/local/bin/claude")]
    if sys.platform == "win32":
        candidats = [maison / ".local" / "bin" / "claude.exe",
                     Path(os.environ.get("APPDATA", "")) / "npm" / "claude.cmd"]
    for c in candidats:
        if c.is_file():
            return str(c)
    return None


def _commande(chemin):
    base = [chemin]
    if chemin.lower().endswith((".cmd", ".bat")):
        base = ["cmd", "/c", chemin]
    return base + ["-p", "--model", MODELE, "--setting-sources", "", "--disable-slash-commands",
                   "--strict-mcp-config", "--tools", "", "--no-session-persistence",
                   "--output-format", "json", "--system-prompt", CONSIGNES]


def _demande(entete, corps, projets):
    lignes = ["## La visio", f"Titre : {entete.get('reunion') or entete.get('titre') or ''}",
              f"Application : {entete.get('application') or ''}"]
    gens = [p for p in (entete.get("participants_agenda") or []) + (entete.get("voix") or []) if p]
    if gens:
        lignes.append("Participants : " + ", ".join(dict.fromkeys(gens)))
    lignes += ["", "Début de la transcription :", corps[:EXTRAIT], "", "## Ses projets"]
    for nom, titres in projets.items():
        lignes.append(f"- {nom}" + (f" (par exemple : {' ; '.join(list(dict.fromkeys(titres))[:4])})" if titres else ""))
    return "\n".join(lignes)


def _lire_reponse(sortie):
    """Le JSON de Claude, dans le champ `result` de la sortie de `claude -p`."""
    texte = json.loads(sortie).get("result") or ""
    debut, fin = texte.find("{"), texte.rfind("}")
    if debut < 0 or fin < debut:
        return None
    return json.loads(texte[debut:fin + 1])


def proposer(entete, corps, projets, executer=subprocess.run):
    """Rend (projet, raison) ou None. `projets` : {nom: [titres de visios classées]}."""
    if not projets or choix() is not True:
        return None
    chemin = trouver()
    if not chemin:
        log.info("Classement par Claude Code : Claude Code introuvable en ligne de commande")
        return None
    options = {}
    if sys.platform == "win32":
        options["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        with tempfile.TemporaryDirectory(prefix="hypermic-claude-") as vide:
            r = executer(_commande(chemin), input=_demande(entete, corps, projets), capture_output=True,
                         text=True, encoding="utf-8", timeout=DELAI, cwd=vide, **options)
        if r.returncode != 0:
            log.warning("Classement par Claude Code : échec (code %s) %s", r.returncode,
                        (r.stderr or r.stdout or "")[-300:].strip())
            return None
        reponse = _lire_reponse(r.stdout)
    except subprocess.TimeoutExpired:
        log.warning("Classement par Claude Code : pas de réponse en %d s", DELAI)
        return None
    except Exception as e:
        log.warning("Classement par Claude Code : %s", e)
        return None
    if not isinstance(reponse, dict):
        return None
    projet = str(reponse.get("projet") or "").strip()
    if projet not in projets:  # jamais un projet inventé
        return None
    raison = str(reponse.get("raison") or "").strip()[:200]
    return projet, "Claude : " + (raison or "d'après le contenu de la visio")
