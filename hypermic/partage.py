"""Partager une visio : un document Word, ou un texte à coller, fait pour quelqu'un d'autre.

Rien n'est envoyé ni mis en ligne : le document est fabriqué ici, la personne l'envoie elle-même.
On y met le compte rendu, la transcription ou les deux, en entier ou un passage (de telle à telle
minute). N'y entrent jamais ce qui ne regarde qu'elle : le projet, la raison de son classement,
l'état « traitée », les adresses mail des invités, les noms de fichiers.

Le Word est écrit avec la bibliothèque standard (un .docx est un zip de fichiers XML). Les
fonctions prennent la visio telle que la rend `vue.visio` ; elles servent à la page Mes visios
et à scripts/partager.py (skill hypermic-partager).
"""
import io
import re
import zipfile
from datetime import date, datetime, timezone
from xml.sax.saxutils import escape

from . import config

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
# Les encres des voix, dans le même ordre que sur la page Mes visios.
VOIX = ["6F35F4", "007155", "0B4CFF", "C70024", "A84200", "7A6400", "006C8F", "A3159E", "7A4A2A", "1A1410"]
LANGUES = {"fra": "fr-FR", "fr": "fr-FR", "eng": "en-US", "en": "en-US", "spa": "es-ES", "es": "es-ES",
           "deu": "de-DE", "de": "de-DE", "ita": "it-IT", "it": "it-IT", "por": "pt-PT", "pt": "pt-PT"}
TYPE_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class RienAPartager(ValueError):
    pass


# ----- ce que contient le partage -----

def duree(t):
    t = int(t)
    h, m, s = t // 3600, t % 3600 // 60, t % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _quand(d):
    """« Samedi 28 novembre 2026, 14h00, Google Meet, 42 min »"""
    morceaux = []
    try:
        j = date.fromisoformat(d["date"])
        jour = "1er" if j.day == 1 else str(j.day)
        morceaux.append(f"{JOURS[j.weekday()].capitalize()} {jour} {MOIS[j.month - 1]} {j.year}")
    except (ValueError, TypeError, KeyError):
        pass
    if d.get("heure"):
        morceaux.append(str(d["heure"]).replace(":", "h"))
    if d.get("application"):
        morceaux.append(str(d["application"]))
    if d.get("duree"):
        morceaux.append(f"{d['duree']} min")
    return ", ".join(morceaux)


def preparer(d, compte_rendu=True, transcription=True, de=None, a=None):
    """Ce qu'on partage de la visio. `de` et `a` (en secondes) bornent la transcription à un passage."""
    cr = (d.get("compte_rendu_texte") or "").strip() if compte_rendu else ""
    cr = re.sub(r"^---\r?\n.*?\r?\n---\r?\n", "", cr, count=1, flags=re.S).strip()
    tours = list(d.get("tours") or []) if transcription else []
    extrait = ""
    if tours and (de is not None or a is not None):
        debut, fin = de or 0, a if a is not None else float("inf")
        # Le tour en cours au début du passage en fait partie.
        avant = [t for t in tours if t["t"] <= debut]
        premier = avant[-1]["t"] if avant else debut
        tours = [t for t in tours if premier <= t["t"] <= fin]
        if tours:
            extrait = f"Extrait, à partir de {duree(tours[0]['t'])}" + (f" et jusqu'à {duree(fin)}" if a is not None else "")
    if not cr and not tours:
        raise RienAPartager("rien à partager : ni compte rendu, ni transcription dans ce qui est demandé")
    gens = [p for p in (d.get("participants") or []) if "@" not in p]
    voix = list(dict.fromkeys(t["nom"] for t in (d.get("tours") or [])))
    if gens and config.NOM in voix and config.NOM not in gens:
        gens.insert(0, config.NOM)  # l'agenda ne cite que les invités, pas la personne elle-même
    gens = gens or voix
    return {"titre": d["titre"], "quand": _quand(d), "participants": gens, "compte_rendu": cr,
            "tours": tours, "extrait": extrait, "langue": LANGUES.get(str(d.get("langue") or "").lower(), "fr-FR")}


def nom_fichier(p, jour=""):
    from .transcription import _nettoyer
    quoi = "extrait" if p["extrait"] else "transcription" if not p["compte_rendu"] else \
        "compte rendu" if not p["tours"] else "compte rendu et transcription"
    return _nettoyer(f"{p['titre']}")[:80].strip(" .") + (f" - {jour}" if jour else "") + f" - {quoi}.docx"


def _en_tete(p):
    """Date, participants : sauf si le compte rendu commence déjà par eux (c'est son format habituel)."""
    if p["compte_rendu"]:
        debut = next((c for g, _, c in _blocs(p["compte_rendu"]) if g != "titre"), "").lower()
        if len(p["quand"].split(", ")) > 1 and all(m.lower() in debut for m in p["quand"].split(", ")[:2]):
            return []
    return [p["quand"]] + (["Participants : " + ", ".join(p["participants"])] if p["participants"] else [])


AVIS = f"Transcription automatique, faite par {config.NOM_OUTIL} : quelques mots peuvent être mal transcrits."


# ----- texte à coller -----

def _sans_marques(ligne):
    ligne = re.sub(r"\[([^\]]+)\]\((?:<[^>]*>|[^)\s]+)\)", r"\1", ligne)
    return re.sub(r"\*\*(.+?)\*\*", r"\1", ligne).replace("`", "")


def texte(p):
    lignes = [p["titre"], *_en_tete(p)]
    if p["compte_rendu"]:
        lignes.append("")
        for genre, niveau, contenu in _blocs(p["compte_rendu"]):
            brut = _sans_marques(contenu)
            if genre == "titre":
                if niveau > 1:  # le titre du compte rendu répète celui de la visio
                    lignes += ["", brut.upper() if niveau == 2 else brut]
            elif genre == "puce":
                lignes.append("  " * niveau + "- " + brut)
            else:
                lignes.append(brut)
    if p["tours"]:
        lignes += ["", "TRANSCRIPTION" + (f" ({p['extrait'].lower()})" if p["extrait"] else ""), ""]
        lignes += [f"{t['nom']} ({duree(t['t'])}) : {t['texte']}" for t in p["tours"]]
        lignes += ["", AVIS]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(l for l in lignes if l is not None)).strip() + "\n"


# ----- document Word -----

def _blocs(md):
    """Le Markdown d'un compte rendu en blocs (genre, niveau, texte) : titres, puces, paragraphes."""
    for ligne in md.splitlines():
        if not ligne.strip():
            continue
        h = re.match(r"^(#{1,6})\s+(.*)$", ligne)
        li = re.match(r"^(\s*)[-*]\s+(.*)$", ligne)
        if h:
            yield "titre", len(h[1]), h[2].strip()
        elif li:
            yield "puce", min(len(li[1].replace("\t", "  ")) // 2, 2), li[2].strip()
        elif not re.match(r"^\s*([-*_]\s*){3,}$", ligne):  # un filet de séparation ne dit rien
            yield "texte", 0, re.sub(r"^>\s?", "", ligne.strip())


def _xml(s):
    """Texte échappé, sans les caractères de contrôle que XML refuse (Word n'ouvrirait pas le fichier)."""
    return escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff￾￿]", "", str(s)))


def _run(s, gras=False, couleur=None, taille=None):
    prop = ("<w:b/>" if gras else "") + (f'<w:color w:val="{couleur}"/>' if couleur else "") \
        + (f'<w:sz w:val="{taille}"/>' if taille else "")
    return f"<w:r>{f'<w:rPr>{prop}</w:rPr>' if prop else ''}<w:t xml:space=\"preserve\">{_xml(s)}</w:t></w:r>"


def _runs(contenu):
    contenu = re.sub(r"\[([^\]]+)\]\((?:<[^>]*>|[^)\s]+)\)", r"\1", contenu).replace("`", "")
    return "".join(_run(m[2:-2], gras=True) if m.startswith("**") and m.endswith("**") and len(m) > 4 else _run(m)
                   for m in re.split(r"(\*\*.+?\*\*)", contenu) if m)


def _p(contenu, style=None, puce=None):
    prop = (f'<w:pStyle w:val="{style}"/>' if style else "") \
        + (f'<w:numPr><w:ilvl w:val="{puce}"/><w:numId w:val="1"/></w:numPr>' if puce is not None else "")
    return f"<w:p>{f'<w:pPr>{prop}</w:pPr>' if prop else ''}{contenu}</w:p>"


W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
TETE = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


def _styles(langue):
    def style(ident, nom, para, run, base="Normal"):
        suite = '<w:next w:val="Normal"/>' if ident.startswith(("Title", "Heading")) else ""
        return (f'<w:style w:type="paragraph" w:styleId="{ident}"><w:name w:val="{nom}"/><w:basedOn w:val="{base}"/>{suite}'
                f"<w:qFormat/><w:pPr>{para}</w:pPr><w:rPr>{run}</w:rPr></w:style>")
    return (TETE + f"<w:styles {W}><w:docDefaults><w:rPrDefault><w:rPr>"
            '<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri" w:eastAsia="Calibri"/>'
            f'<w:color w:val="1A1410"/><w:sz w:val="22"/><w:lang w:val="{langue}"/></w:rPr></w:rPrDefault>'
            '<w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
            '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>'
            + style("Title", "Title", '<w:spacing w:after="60" w:line="240" w:lineRule="auto"/>', '<w:b/><w:sz w:val="40"/>')
            + style("Subtitle", "Subtitle", '<w:spacing w:after="40"/>', '<w:color w:val="635B53"/>')
            + style("Heading1", "heading 1", '<w:keepNext/><w:spacing w:before="360" w:after="120"/><w:outlineLvl w:val="0"/>',
                    '<w:b/><w:sz w:val="30"/>')
            + style("Heading2", "heading 2", '<w:keepNext/><w:spacing w:before="240" w:after="80"/><w:outlineLvl w:val="1"/>',
                    '<w:b/><w:sz w:val="25"/>')
            + style("Heading3", "heading 3", '<w:keepNext/><w:spacing w:before="160" w:after="60"/><w:outlineLvl w:val="2"/>',
                    '<w:b/>')
            + style("ListBullet", "List Bullet", '<w:spacing w:after="60"/>', "")
            + style("Avis", "Avis", '<w:spacing w:before="240"/>', '<w:i/><w:color w:val="635B53"/><w:sz w:val="19"/>')
            + "</w:styles>")


def _puces():
    niveaux = "".join(
        f'<w:lvl w:ilvl="{n}"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/><w:lvlJc w:val="left"/>'
        f'<w:pPr><w:ind w:left="{360 * (n + 1)}" w:hanging="260"/></w:pPr></w:lvl>' for n in range(3))
    return (TETE + f'<w:numbering {W}><w:abstractNum w:abstractNumId="0"><w:multiLevelType w:val="hybridMultilevel"/>'
            f'{niveaux}</w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>')


def docx(p):
    """Le document Word, en octets."""
    corps = [_p(_run(p["titre"]), "Title")] + [_p(_run(l), "Subtitle") for l in _en_tete(p)]
    if p["compte_rendu"]:
        corps.append(_p(_run("Compte rendu"), "Heading1"))
        for genre, niveau, contenu in _blocs(p["compte_rendu"]):
            if genre == "titre":
                if niveau > 1:  # le titre du compte rendu répète celui du document
                    corps.append(_p(_runs(contenu), "Heading2" if niveau == 2 else "Heading3"))
            elif genre == "puce":
                corps.append(_p(_runs(contenu), "ListBullet", puce=niveau))
            else:
                corps.append(_p(_runs(contenu)))
    if p["tours"]:
        corps.append(_p(_run("Transcription"), "Heading1"))
        if p["extrait"]:
            corps.append(_p(_run(p["extrait"] + "."), "Subtitle"))
        ordre = list(dict.fromkeys(t["nom"] for t in p["tours"]))
        for t in p["tours"]:
            corps.append(_p(_run(t["nom"], gras=True, couleur=VOIX[ordre.index(t["nom"]) % len(VOIX)])
                            + _run(f"  {duree(t['t'])}  ", couleur="635B53", taille=18) + _run(t["texte"])))
        corps.append(_p(_run(AVIS), "Avis"))
    document = (TETE + f"<w:document {W}><w:body>{''.join(corps)}"
                '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
                '<w:pgMar w:top="1300" w:right="1300" w:bottom="1300" w:left="1300" w:header="700" w:footer="700" w:gutter="0"/>'
                "</w:sectPr></w:body></w:document>")
    maintenant = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    off = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    paquet = "http://schemas.openxmlformats.org/package/2006"
    ooxml = "application/vnd.openxmlformats-officedocument.wordprocessingml"
    parties = {
        "[Content_Types].xml": TETE + f'<Types xmlns="{paquet}/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            f'<Override PartName="/word/document.xml" ContentType="{ooxml}.document.main+xml"/>'
            f'<Override PartName="/word/styles.xml" ContentType="{ooxml}.styles+xml"/>'
            f'<Override PartName="/word/numbering.xml" ContentType="{ooxml}.numbering+xml"/>'
            '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>',
        "_rels/.rels": TETE + f'<Relationships xmlns="{paquet}/relationships">'
            f'<Relationship Id="rId1" Type="{off}/officeDocument" Target="word/document.xml"/>'
            f'<Relationship Id="rId2" Type="{paquet}/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>',
        "word/_rels/document.xml.rels": TETE + f'<Relationships xmlns="{paquet}/relationships">'
            f'<Relationship Id="rId1" Type="{off}/styles" Target="styles.xml"/>'
            f'<Relationship Id="rId2" Type="{off}/numbering" Target="numbering.xml"/></Relationships>',
        "word/document.xml": document,
        "word/styles.xml": _styles(p["langue"]),
        "word/numbering.xml": _puces(),
        "docProps/core.xml": TETE + f'<cp:coreProperties xmlns:cp="{paquet}/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f"<dc:title>{_xml(p['titre'])}</dc:title><dc:language>{_xml(p['langue'])}</dc:language>"
            f'<dcterms:created xsi:type="dcterms:W3CDTF">{maintenant}</dcterms:created></cp:coreProperties>',
    }
    sortie = io.BytesIO()
    with zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as z:
        for nom, contenu in parties.items():
            z.writestr(nom, contenu.encode("utf-8"))
    return sortie.getvalue()
