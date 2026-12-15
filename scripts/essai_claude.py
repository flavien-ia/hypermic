"""Essai du classement par Claude Code, sans toucher au vrai config.json.

    uv run python scripts/essai_claude.py           # avec un faux Claude
    uv run python scripts/essai_claude.py --vrai    # en plus, un vrai appel (compte Claude de la machine)

1. tant que la personne n'a rien accepté, Claude n'est jamais appelé ;
2. le choix s'écrit dans config.json sans effacer le reste ;
3. un projet inventé par Claude est écarté, un projet existant est proposé avec sa raison ;
4. une erreur ou un délai dépassé ne casse rien ;
5. (--vrai) Claude Code range une visio sur Orange parmi trois projets.
"""
import os
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["HYPERMIC_LANGUE"] = "fr"  # les textes attendus sont en français, quel que soit l'ordinateur
from hypermic import claude_code, config  # noqa: E402

ENTETE = {"reunion": "Point keynote", "application": "Google Meet",
          "participants_agenda": ["Miguel Alvarez"], "voix": ["Moi", "Miguel Alvarez"]}
CORPS = ("**Moi** (00:00:01) : Bonjour Miguel, on cale la keynote du 18 pour Orange Business ?\n"
         "**Miguel Alvarez** (00:00:05) : Oui, côté Orange on aimerait parler des agents et de l'OpenTech.\n")
PROJETS = {"Orange": ["Echange Orange", "Cadrage OpenTech"], "CPF": ["Echange CPF"], "Frontière": ["Catch-up"]}


def faux(reponse, code=0):
    appels = []

    def executer(cmd, **k):
        appels.append((cmd, k))
        if isinstance(reponse, Exception):
            raise reponse
        return SimpleNamespace(returncode=code, stdout=json.dumps({"result": reponse}), stderr="")
    return executer, appels


def main():
    with tempfile.TemporaryDirectory() as d:
        config.RACINE = Path(d)
        (Path(d) / "config.json").write_text('{"nom": "Essai", "vocabulaire": ["Orange"]}', encoding="utf-8")
        claude_code.trouver = lambda: "claude"

        executer, appels = faux('{"projet": "Orange", "raison": "keynote Orange"}')
        assert claude_code.choix() is None
        assert claude_code.proposer(ENTETE, CORPS, PROJETS, executer) is None and not appels
        claude_code.poser_choix(False)
        assert claude_code.proposer(ENTETE, CORPS, PROJETS, executer) is None and not appels
        print("1. jamais appelé sans accord : ok")

        claude_code.poser_choix(True)
        r = json.loads((Path(d) / "config.json").read_text(encoding="utf-8"))
        assert r == {"nom": "Essai", "vocabulaire": ["Orange"], "classement_claude": True}, r
        print("2. choix écrit dans config.json, le reste gardé : ok")

        assert claude_code.proposer(ENTETE, CORPS, PROJETS, executer) == ("Orange", "Claude : keynote Orange")
        cmd, k = appels[0]
        assert "--tools" in cmd and cmd[cmd.index("--tools") + 1] == "" and "--strict-mcp-config" in cmd
        assert cmd[cmd.index("--setting-sources") + 1] == "" and "Miguel Alvarez" in k["input"]
        assert "Cadrage OpenTech" in k["input"] and k["cwd"] != str(config.RACINE)
        executer, _ = faux('Voici : {"projet": "Keynotes 2027", "raison": "nouveau"}')
        assert claude_code.proposer(ENTETE, CORPS, PROJETS, executer) is None
        executer, _ = faux('{"projet": "", "raison": "rien de clair"}')
        assert claude_code.proposer(ENTETE, CORPS, PROJETS, executer) is None
        assert claude_code.proposer(ENTETE, CORPS, {}, executer) is None
        print("3. projet existant proposé, projet inventé ou vide écarté : ok")

        for e in (faux("pas du json")[0], faux("{}", code=1)[0],
                  faux(subprocess.TimeoutExpired("claude", 1))[0], faux(OSError("absent"))[0]):
            assert claude_code.proposer(ENTETE, CORPS, PROJETS, e) is None
        print("4. erreurs sans conséquence : ok")

        if "--vrai" in sys.argv:
            del claude_code.trouver
            import importlib
            importlib.reload(claude_code)
            claude_code.poser_choix(True)
            assert claude_code.trouver(), "Claude Code introuvable"
            r = claude_code.proposer(ENTETE, CORPS, PROJETS)
            print("5. vrai Claude Code :", r)
            assert r and r[0] == "Orange", r
    print("tout est bon")


if __name__ == "__main__":
    main()
