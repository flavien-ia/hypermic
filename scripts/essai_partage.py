"""Essai du partage d'une visio et des fiches des skills, dans un dossier temporaire.

    uv run python scripts/essai_partage.py [fichier.docx]     (garde le document, pour l'ouvrir)

1. le Word est un zip complet, dont chaque partie est du XML valide, avec le bon contenu ;
2. ce qui ne regarde que la personne n'y entre pas (projet, adresses mail, état « traitée ») ;
3. le texte à coller ne garde aucune marque Markdown ;
4. un passage : seulement les tours demandés, celui en cours au début compris ;
5. rien à partager : refusé ;
6. la commande de la skill écrit le document dans le dossier de la visio, ou affiche le texte ;
7. par la page : texte et Word servis avec le jeton, refusés sans lui ;
8. chaque skill livrée a sa fiche, et la page les range toutes (leur forme : essai_langue.py) ;
9. la commande de /hypermic-traiter liste, nomme, classe et marque ; une erreur n'écrit rien.
"""
import os
import io
import json
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import xml.dom.minidom
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["HYPERMIC_LANGUE"] = "fr"  # les textes attendus sont en français, quel que soit l'ordinateur
from hypermic import config, partage, rangement, vue  # noqa: E402

TEXTE = """---
date: 2026-12-01
debut: "10:00"
duree_min: 12
application: "Zoom"
participants_agenda: ["Paul Martin", "invite@exemple.fr"]
adresses_agenda: {"paul.secret@exemple.fr": "Paul Martin", "pas une adresse": ""}
voix: ["Moi", "Paul Martin"]
langue: "fra"
projet: "Projet Secret"
traitee: "2026-12-02"
---

# Point d'essai

**Moi** (00:00:00) : Bonjour, on parle de R&D <et> de "prix".
**Paul Martin** (00:01:00) : Le budget est de 12 000 €.\x0b
**Moi** (00:05:00) : Noté.
**Paul Martin** (01:02:03) : À jeudi.
"""
CR = """# Point d'essai : compte rendu

**Mardi 1er décembre 2026.** Moi, Paul Martin.

## Décisions

- Le **budget** est validé, voir [la visio](<2026-12/x/transcription.md>).
  - Détail du `poste` un.

## Suites

- **Paul Martin** : envoyer le devis.
"""


def contenu(octets):
    z = zipfile.ZipFile(io.BytesIO(octets))
    assert z.testzip() is None
    for nom in z.namelist():
        xml.dom.minidom.parseString(z.read(nom))
    attendus = {"[Content_Types].xml", "_rels/.rels", "word/document.xml", "word/styles.xml", "word/numbering.xml"}
    assert attendus <= set(z.namelist()), z.namelist()
    doc = xml.dom.minidom.parseString(z.read("word/document.xml"))
    styles = z.read("word/styles.xml").decode("utf-8")
    for p in doc.getElementsByTagName("w:pStyle"):
        assert f'w:styleId="{p.getAttribute("w:val")}"' in styles, p.getAttribute("w:val")
    return "\n".join("".join(t.firstChild.data for t in p.getElementsByTagName("w:t") if t.firstChild)
                     for p in doc.getElementsByTagName("w:p")), b"".join(z.read(n) for n in z.namelist()).decode("utf-8")


with tempfile.TemporaryDirectory() as d:
    config.SORTIE, config.NOM = Path(d), "Moi"
    v = config.SORTIE / "2026-12" / "2026-12-01 10h00 - Point d'essai"
    v.mkdir(parents=True)
    (v / rangement.TRANSCRIPTION).write_text(TEXTE, encoding="utf-8")
    (v / rangement.COMPTE_RENDU).write_text(CR, encoding="utf-8")
    id_ = f"2026-12/{v.name}"
    visio = vue.visio(id_)

    p = partage.preparer(visio)
    octets = partage.docx(p)
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_bytes(octets)
    lu, tout = contenu(octets)
    assert 'Bonjour, on parle de R&D <et> de "prix".' in lu and "12 000 €" in lu and "Mardi 1er décembre 2026, 10h00, Zoom, 12 min" in lu, lu
    assert "Participants : Moi, Paul Martin\n" in lu, lu
    assert "Le budget est validé, voir la visio." in lu and "Détail du poste un." in lu and "1:02:03" in lu, lu
    assert 'w:lang w:val="fr-FR"' in tout
    print("1. document Word valide et complet : ok")

    texte = partage.texte(p)
    for prive in ("Projet Secret", "invite@exemple.fr", "paul.secret", "2026-12-02", "transcription.md"):
        assert prive not in tout and prive not in texte, prive
    assert visio["adresses"] == [{"adresse": "paul.secret@exemple.fr", "nom": "Paul Martin"}, {"adresse": "invite@exemple.fr", "nom": ""}], visio["adresses"]
    print("2. projet, adresses mail et état traité absents : ok")

    assert "**" not in texte and "`" not in texte and "](" not in texte and "# " not in texte, texte
    assert "DÉCISIONS" in texte and "Paul Martin (1:00) : Le budget" in texte, texte
    double = {**visio, "compte_rendu_texte": "# X\n\n**Mardi 1er décembre 2026, 10h00, Zoom.** Moi.\n"}
    assert partage.texte(partage.preparer(double, transcription=False)).count("décembre") == 1, "date écrite deux fois"
    print("3. texte à coller sans marques : ok")

    e = partage.preparer(visio, compte_rendu=False, de=90, a=300)
    assert [t["t"] for t in e["tours"]] == [60, 300], e["tours"]
    assert "Extrait, à partir de 1:00 et jusqu'à 5:00" in contenu(partage.docx(e))[0]
    assert partage.nom_fichier(e, "2026-12-01") == "Point d'essai - 2026-12-01 - extrait.docx", partage.nom_fichier(e, "2026-12-01")
    print("4. un passage seulement : ok")

    for options in ({"compte_rendu": False, "transcription": False}, {"compte_rendu": False, "de": 9999, "a": 10}):
        try:
            partage.preparer(visio, **options)
            raise SystemExit("aurait dû être refusé")
        except partage.RienAPartager:
            pass
    print("5. rien à partager : refusé : ok")

    def commande(*options):
        return subprocess.run([sys.executable, str(Path(__file__).parent / "partager.py"), str(v), *options],
                              capture_output=True, text=True, encoding="utf-8")
    r = commande("--contenu", "compte-rendu")
    fichier = Path(r.stdout.strip())
    assert r.returncode == 0 and fichier.parent.resolve() == v.resolve() and "Transcription" not in contenu(fichier.read_bytes())[0], r
    r = commande("--contenu", "transcription", "--de", "1:00", "--a", "2:00", "--texte")
    assert r.returncode == 0 and "12 000 €" in r.stdout and "Noté" not in r.stdout, r
    assert commande("--de", "midi").returncode != 0
    print("6. commande de la skill : ok")

    serveur = vue.Vue(jeton="essai").demarrer()
    base = f"http://127.0.0.1:{serveur.port}"
    q = f"id={urllib.parse.quote(id_)}&cr=1&texte=0"
    with urllib.request.urlopen(f"{base}/partage.docx?{q}&j=essai") as r:
        assert r.headers["Content-Type"] == partage.TYPE_DOCX and "compte%20rendu.docx" in r.headers["Content-Disposition"], r.headers
        contenu(r.read())
    with urllib.request.urlopen(f"{base}/api/partage?{q}&j=essai") as r:
        assert "DÉCISIONS" in json.load(r)["texte"]
    for adresse, code in ((f"/partage.docx?{q}", 403), (f"/api/partage?{q}&j=faux", 403), ("/partage.docx?id=../x&cr=1&j=essai", 404)):
        try:
            urllib.request.urlopen(base + adresse)
            raise SystemExit(f"aurait dû être refusé : {adresse}")
        except urllib.error.HTTPError as e:
            assert e.code == code, (adresse, e.code)
    print("7. servi par la page avec le jeton, refusé sans : ok")

    livrees = {f.parent.name for f in vue.SKILLS.glob("hypermic*/SKILL.md")}
    rubriques = vue.skills()["rubriques"]
    fiches = {s["nom"]: s["markdown"] for r in rubriques for s in r["skills"]}
    assert set(fiches) == livrees, livrees ^ set(fiches)
    assert "Autres skills" not in [r["titre"] for r in rubriques], "skill à ranger dans vue.RUBRIQUES"
    for nom, md in fiches.items():
        assert md.startswith(f"# /{nom}\n\n"), nom
        assert re.findall(r"^## (.+)$", md, re.M) == ["Quand l'utiliser", "Comment ça se passe", "Ce que ça crée pour toi", "Prérequis"], nom
        assert "—" not in md and "–" not in md, nom
    print(f"8. {len(fiches)} skills, {len(fiches)} fiches à la forme commune : ok")

    def traiter(*options):
        return subprocess.run([sys.executable, str(Path(__file__).parent / "traiter.py"), *options], capture_output=True, text=True, encoding="utf-8")
    f = v / rangement.TRANSCRIPTION
    vue.marquer_traitee(id_, False)
    r = json.loads(traiter("liste", "--transcriptions", d).stdout)
    assert [x["titre"] for x in r] == ["Point d'essai"] and Path(r[0]["dossier"]).samefile(v) and r[0]["compte_rendu"], r
    avant = f.read_bytes()
    for mauvais in (["--voix", "Moi=Zoé", "--voix", "Personne=X"], ["--voix", "Moi="], ["--voix", "Moi=Paul Martin", "--voix", "Paul Martin=Y"]):
        assert traiter("traiter", str(v), *mauvais).returncode != 0 and f.read_bytes() == avant, mauvais
    r = json.loads(traiter("traiter", str(v), "--voix", "Moi=Zoé", "--projet", "Refonte").stdout)
    assert r["voix"] == ["Paul Martin", "Zoé"] and r["projet"] == "Refonte" and r["traitee"], r
    assert json.loads(traiter("liste", "--transcriptions", d).stdout) == [] and len(json.loads(traiter("liste", "--toutes", "--transcriptions", d).stdout)) == 1
    print("9. commande de /hypermic-traiter : ok")

print("Tout est bon.")
