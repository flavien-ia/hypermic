"""Essai de la langue de l'interface : chaque texte a son anglais, et tout s'affiche dans la bonne langue.

    uv run python scripts/essai_langue.py              l'essai
    uv run python scripts/essai_langue.py --manquants  les textes sans anglais, en JSON, à traduire

1. chaque texte du code et de la page a une traduction, et aucune ne sert plus à rien ;
2. les {valeurs} et les balises sont les mêmes dans les deux langues, sans tiret cadratin ;
3. la langue suit le système, ou le réglage de config.json ;
4. la page est servie dans la langue choisie, et on en change depuis la page ;
5. les erreurs, les fiches des skills et le document partagé suivent aussi ;
6. chaque skill a sa fiche dans les deux langues.
"""
import ast
import json
import re
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from hypermic import config, langue, partage, rangement, vue  # noqa: E402

RACINE = Path(__file__).resolve().parent.parent


def textes_du_code():
    """Tous les textes passés à t(), L() ou T(), et le cadre de la page."""
    trouves = {titre for titre, _ in vue.RUBRIQUES}
    for f in (RACINE / "hypermic").rglob("*.py"):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and n.args and (getattr(n.func, "id", "") in ("t", "L") or getattr(n.func, "attr", "") == "t"):
                trouves |= {c.value for c in ast.walk(n.args[0]) if isinstance(c, ast.Constant) and isinstance(c.value, str)}
    page = (RACINE / "hypermic/vue/index.html").read_text(encoding="utf-8")
    chaine = r'"((?:[^"\\]|\\.)*)"'
    for m in re.finditer(r"\bT\(", page):
        # Le premier argument : une chaîne, ou un choix entre plusieurs.
        reste, fin, prof = page[m.end():m.end() + 1500], 0, 0
        dans = False
        for fin, c in enumerate(reste):
            if c == '"' and (not fin or reste[fin - 1] != "\\"):
                dans = not dans
            elif not dans and c in "([":
                prof += 1
            elif not dans and (c == "{" or c == "," and not prof or c == ")" and not prof):
                break
            elif not dans and c in ")]":
                prof -= 1
        trouves |= {json.loads(f'"{s}"') for s in re.findall(chaine, reste[:fin])}
    cadre = page[page.index('<div class="app"'):page.index("<script>")]
    trouves |= {s.strip() for s in re.findall(r">([^<>]+)<", cadre) if s.strip()}
    trouves |= set(re.findall(r'(?:placeholder|title|aria-label)="([^"]+)"', cadre))
    # Les titres des échecs passent par {echec}, les choix de mots par une variable.
    return {s for s in trouves if re.search(r"[A-Za-zÀ-ÿ]{1}", s)}


textes = textes_du_code()
anglais = json.loads(langue.TEXTES.read_text(encoding="utf-8")) if langue.TEXTES.exists() else {}
if "--manquants" in sys.argv:
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(sorted(textes - set(anglais)), ensure_ascii=False, indent=0))
    print("EN TROP", json.dumps(sorted(set(anglais) - textes), ensure_ascii=False))
    sys.exit()

assert not textes - set(anglais), "sans anglais : " + "\n".join(sorted(textes - set(anglais)))
assert not set(anglais) - textes, "ne sert plus : " + "\n".join(sorted(set(anglais) - textes))
# Une variable locale nommée t masquerait la fonction dans tout le reste de sa fonction.
for f in (RACINE / "hypermic").rglob("*.py"):
    for fn in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
        if isinstance(fn, ast.FunctionDef):
            # Les compréhensions ont leur propre portée : leurs variables ne masquent rien autour.
            dedans = {id(x) for c in ast.walk(fn) if isinstance(c, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)) for x in ast.walk(c)}
            noms = [n for n in ast.walk(fn) if isinstance(n, ast.Name) and n.id == "t" and id(n) not in dedans]
            pose = any(isinstance(n.ctx, ast.Store) for n in noms) or any(a.arg == "t" for a in fn.args.args)
            appelle = any(isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id == "t" for c in ast.walk(fn))
            assert not (pose and appelle), f"{f.name} : {fn.name} a une variable t et appelle t()"
print(f"1. {len(textes)} textes, tous traduits, t() jamais masquée : ok")

for fr, en in anglais.items():
    assert sorted(re.findall(r"\{\w+\}", fr)) == sorted(re.findall(r"\{\w+\}", en)), (fr, en)
    assert sorted(re.findall(r"</?\w+>", fr)) == sorted(re.findall(r"</?\w+>", en)), (fr, en)
    assert en.strip() and "—" not in en and "–" not in en and '"' not in en, en
print("2. valeurs et balises identiques : ok")

systeme = langue._du_systeme()
assert systeme in ("fr", "en")
with tempfile.TemporaryDirectory() as d:
    config.RACINE, config.SORTIE = Path(d), Path(d) / "visios"
    assert langue.courante() == systeme
    for mauvais in ("de", None, ""):
        (Path(d) / "config.json").write_text(json.dumps({"langue": mauvais}), encoding="utf-8")
        assert langue.courante() == systeme
    langue.poser("en")
    assert langue.t("{n} destinataires au plus.", n=20) == "20 recipients at most." and langue.t("Moi") == "Me"
    assert langue.t("« {mot} » est déjà dans la liste.", mot="{mot}") == "“{mot}” is already in the list."
    assert langue.t("Moi", langue="fr") == "Moi"
    print(f"3. langue du système ({systeme}) ou choisie : ok")

    changements = []
    v = config.SORTIE / "2026-12" / "2026-12-01 10h00 - Point"
    v.mkdir(parents=True)
    (v / rangement.TRANSCRIPTION).write_text('---\ndate: 2026-12-01\ndebut: "14:05"\nlangue: "eng"\nvoix: ["Me"]\n---\n\n# Point\n\n**Me** (00:00:00) : Fine.\n', encoding="utf-8")
    page = vue.Vue(jeton="essai", au_changement=lambda: changements.append(1)).demarrer()

    def appel(chemin, corps=None):
        q = urllib.request.Request(f"http://127.0.0.1:{page.port}{chemin}", headers={"X-Jeton": "essai"},
                                   data=None if corps is None else json.dumps(corps).encode())
        try:
            with urllib.request.urlopen(q) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()
    html = appel("/")[1]
    assert 'const LANGUE = "en"' in html and "Choose a project" in html and html.count("</script>") == 1
    skills_en, erreur_en = appel("/api/skills")[1], appel("/api/visio?id=x")[1]
    assert appel("/api/langue", {"langue": "fr"})[0] == 200 and changements == [1]
    assert appel("/api/langue", {"langue": "xx"})[0] != 200 and langue.courante() == "fr"
    html = appel("/")[1]
    assert 'LANGUE*/"fr"' in html and "Choose a project" not in html
    print("4. page servie dans la langue choisie : ok")

    assert "## When to use it" in skills_en and "Quand l'utiliser" not in skills_en and "## Quand l'utiliser" in appel("/api/skills")[1]
    assert "not found" in erreur_en and "introuvable" in appel("/api/visio?id=x")[1]
    # Interface en français, visio en anglais : le document est en anglais.
    p = partage.preparer(vue.visio(f"2026-12/{v.name}"))
    assert "Tuesday 1 December 2026, 14:05" in partage.texte(p) and "TRANSCRIPT" in partage.texte(p) and "Me (0:00): Fine." in partage.texte(p), partage.texte(p)
    assert partage.nom_fichier(p) == "Point - transcript.docx", partage.nom_fichier(p)
    print("5. erreurs, fiches et document partagé : ok")

SECTIONS = {"DOC.fr.md": ["Quand l'utiliser", "Comment ça se passe", "Ce que ça crée pour toi", "Prérequis"],
            "DOC.md": ["When to use it", "How it works", "What it creates for you", "Prerequisites"]}
for skill in vue.SKILLS.glob("hypermic*"):
    lu = {nom: (skill / nom).read_text(encoding="utf-8") for nom in SECTIONS}
    for nom, titres in SECTIONS.items():
        assert lu[nom].startswith(f"# /{skill.name}\n\n") and re.findall(r"^## (.+)$", lu[nom], re.M) == titres, (skill.name, nom)
        assert "—" not in lu[nom] and "–" not in lu[nom], (skill.name, nom)
    compte = [len(re.findall(r"^\s*(?:\d+\.|-) ", x, re.M)) for x in lu.values()]
    assert compte[0] == compte[1], (skill.name, "pas les mêmes points dans les deux langues", compte)
print("6. fiches dans les deux langues : ok")
print("Tout est bon.")
