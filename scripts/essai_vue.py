"""La page « Mes visios » sur un dossier de démonstration, sans toucher aux vraies transcriptions.

    uv run python scripts/essai_vue.py [dossier]      puis ouvrir http://127.0.0.1:8765/?j=essai

Fabrique (une fois) un dossier de fausses visios sur deux mois, avec des projets, un compte
rendu, un bilan de projet et du son, puis sert la page dessus. Par défaut le dossier est
~/.hypermic/demo-vue. Port 8765, jeton « essai » : pour l'essai seulement, l'outil tire
un port libre et un jeton au hasard.
"""
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from hypermic import config, rangement  # noqa: E402

VISIOS = [
    ("2026-11-28 14h00", "Point hebdo refonte du site", "Google Meet", "Refonte du site", ["Paul Martin", "Claire Dubois"], 42),
    ("2026-11-26 10h30", "Devis maquettes", "Zoom", "Refonte du site", ["Paul Martin"], 18),
    ("2026-11-24 09h15", "Appel Sophie", "WhatsApp", "", [], 7),
    ("2026-11-20 16h00", "Lancement campagne d'hiver", "Microsoft Teams", "Campagne d'hiver", ["Marc Leroy", "Inès Benali", "Tom Garnier"], 55),
    ("2026-11-12 11h00", "Recrutement développeur", "Google Meet", "", ["Julien Morel"], 31),
    ("2026-10-30 15h30", "Atelier arborescence", "Zoom", "Refonte du site", ["Paul Martin", "Claire Dubois"], 64),
    ("2026-10-22 10h00", "Premier contact refonte", "Google Meet", "Refonte du site", ["Paul Martin"], 25),
    ("2026-10-09 17h00", "Bilan trimestriel", "Microsoft Teams", "", ["Marc Leroy"], 48),
]
TOURS = [
    ("Moi", "Bonjour à tous, merci d'être là. On fait le point sur l'avancement et sur le devis des maquettes."),
    ("{a}", "Bonjour. De notre côté, les retours sur l'arborescence sont bons, on aimerait avancer sur la page d'accueil."),
    ("Moi", "Parfait. Je propose trois maquettes de page d'accueil d'ici vendredi, avec deux variantes de couleurs."),
    ("{a}", "D'accord. Pour le budget, on reste sur l'enveloppe dont on a parlé, et on valide le devis cette semaine."),
    ("{b}", "Je voulais ajouter une question sur le calendrier : la mise en ligne est toujours prévue pour mi-janvier ?"),
    ("Moi", "Oui, mi-janvier reste tenable si les contenus arrivent avant les fêtes. Je vous envoie la liste des textes à fournir."),
    ("{a}", "Très bien. Alors on se revoit jeudi prochain pour les maquettes."),
]
CR = """# Point hebdo refonte du site : compte rendu

**Samedi 28 novembre 2026, 14h00, Google Meet, 42 min.** Moi, Paul Martin (client), Claire Dubois (contenus).

## Objet

Faire le point sur l'avancement et le devis des maquettes.

## Ce qui a été dit

- Les retours sur l'arborescence sont bons.
- La mise en ligne reste prévue mi-janvier, si les contenus arrivent avant les fêtes.

## Décisions

- Trois maquettes de page d'accueil d'ici vendredi, avec deux variantes de couleurs.
- Le devis est validé cette semaine, dans l'enveloppe prévue.

## Suites

- **Moi** : envoyer la liste des textes à fournir.
- **Paul Martin** : valider le devis cette semaine.
"""


def fabriquer(dossier):
    config.SORTIE = dossier
    if (dossier / rangement.SOMMAIRE).exists():
        return
    dossier.mkdir(parents=True, exist_ok=True)
    import imageio_ffmpeg
    son = dossier / "son-essai.opus"
    # Une minute de son doux (deux notes qui alternent), pour essayer le lecteur et les sauts.
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                    "-i", "sine=frequency=330:duration=60", "-af", "volume=0.15", "-c:a", "libopus", "-b:a", "24k",
                    str(son)], check=True)
    for quand, titre, appli, projet, participants, duree in VISIOS:
        debut = datetime.strptime(quand, "%Y-%m-%d %Hh%M")
        v = rangement.dossier_visio(debut, f"{quand} - {titre}")
        noms = {"a": participants[0] if participants else "Interlocuteur 1",
                "b": participants[1] if len(participants) > 1 else "Interlocuteur 2"}
        corps = "".join(f"**{n.format(**noms)}** (00:00:{i * 8:02d}) : {t}\n" for i, (n, t) in enumerate(TOURS))
        entete = ["---", f"date: {debut:%Y-%m-%d}", f'debut: "{debut:%H:%M}"', f"duree_min: {duree}",
                  f"application: {json.dumps(appli)}", f"reunion: {json.dumps(titre, ensure_ascii=False)}",
                  f"participants_agenda: {json.dumps(participants, ensure_ascii=False)}",
                  f"voix: {json.dumps(sorted({'Moi', noms['a'], noms['b']}), ensure_ascii=False)}",
                  'langue: "fra"', 'audio: "audio.opus"', "modele: scribe_v3",
                  f"projet: {json.dumps(projet, ensure_ascii=False)}", "---", "", f"# {titre}", "", ""]
        (v / rangement.TRANSCRIPTION).write_text("\n".join(entete) + corps, encoding="utf-8")
        (v / "audio.opus").write_bytes(son.read_bytes())
        (v / rangement.BRUT).write_text("{}", encoding="utf-8")
        if titre.startswith("Point hebdo"):
            (v / rangement.COMPTE_RENDU).write_text(CR, encoding="utf-8")
    son.unlink()
    (dossier / rangement.SYNTHESES).mkdir()
    (dossier / rangement.SYNTHESES / "Projet - Refonte du site (2026-11-29).md").write_text(
        "# Refonte du site : le point au 29/11/2026\n\n4 visios, du 22/10 au 28/11.\n\n## Où en est le projet\n\n"
        "Arborescence validée, maquettes de la page d'accueil attendues vendredi, mise en ligne visée mi-janvier.\n\n"
        "## Les visios\n\n- 28/11 : [Point hebdo refonte du site](<2026-11/2026-11-28 14h00 - Point hebdo refonte du site/"
        "compte-rendu.md>), maquettes et devis.\n", encoding="utf-8")
    rangement.refaire_sommaire()


def file_de_demonstration(dossier):
    """Deux enregistrements dans une fausse file : l'un en cours de transcription, l'autre en attente.
    Ils sortent de la file au bout de 60 s, comme une transcription qui se termine."""
    import json
    import shutil
    from datetime import datetime, timedelta
    from types import SimpleNamespace
    from hypermic.app import App
    config.FILE = dossier.parent / (dossier.name + "-file")
    shutil.rmtree(config.FILE, ignore_errors=True)
    maintenant = datetime.now().astimezone()
    faux = []
    for i, (titre, il_y_a, duree) in enumerate([("Point avec Camille", 50, 42), ("Zoom", 5, 3)]):
        d = config.FILE / f"essai-{i}"
        d.mkdir(parents=True)
        (d / "meta.json").write_text(json.dumps({
            "debut": (maintenant - timedelta(minutes=il_y_a)).isoformat(), "duree": duree * 60,
            "application": "Zoom", "reunion": {"titre": titre} if i == 0 else None}), encoding="utf-8")
        faux.append(d)
    app = SimpleNamespace(enr=None, en_traitement={faux[0]})
    app._en_attente = lambda: App._en_attente(app)
    fin = time.monotonic() + 60

    def en_cours():
        if time.monotonic() > fin:
            shutil.rmtree(config.FILE, ignore_errors=True)
            config.FILE.mkdir(parents=True, exist_ok=True)
        return App._en_cours(app)
    return en_cours


if __name__ == "__main__":
    dossier = Path(sys.argv[1]) if len(sys.argv) > 1 else config.DONNEES / "demo-vue"
    fabriquer(dossier)
    from hypermic import vue
    from hypermic import agenda
    agenda._jeton = lambda: None  # la démonstration ne lit jamais l'agenda Google de la machine
    os.environ.pop("GCAL_REFRESH_TOKEN", None)
    config.RACINE = dossier  # les réglages changés depuis la page (vocabulaire, Claude Code) restent dans la démonstration
    v = vue.Vue(port=8765, jeton="essai", en_cours=file_de_demonstration(dossier)).demarrer()
    print(f"Dossier de démonstration : {dossier}")
    print(f"Page : {v.adresse()}", flush=True)
    while True:
        time.sleep(3600)
