"""Essai du rangement (un dossier par mois, un dossier par visio) et du sommaire, sans ElevenLabs.

    uv run python scripts/essai_rangement.py

Dans un dossier temporaire :
1. deux transcriptions à l'ancien format (à plat, audio/ et brut/ à côté) et un fichier
   Markdown qui n'en est pas une : les deux premières sont rangées, le troisième ne bouge pas ;
2. une nouvelle transcription écrite par transcription._ecrire (vrai ffmpeg) : son dossier,
   ses trois fichiers, son en-tête ;
3. le sommaire : mois, liens, projets ; il change quand on classe une visio.
"""
import os
import sys
import tempfile
import wave
from datetime import datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["HYPERMIC_LANGUE"] = "fr"  # les textes attendus sont en français, quel que soit l'ordinateur
from hypermic import config, rangement, transcription  # noqa: E402

ANCIENNE = """---
date: {date}
debut: "{heure}"
duree_min: 33
application: "Google Meet"
reunion: "{titre}"
participants_agenda: ["Paul Martin"]
voix: ["Moi", "Paul Martin"]
langue: "fra"
audio: "audio/{base}.opus"
modele: scribe_v3
---

# {titre}

**Moi** (00:00:01) : Bonjour Paul.
"""


def ancienne(sortie, date, heure, titre, nom=None):
    base = f"{date} {heure.replace(':', 'h')} - {titre}"
    nom = nom or base
    (sortie / f"{nom}.md").write_text(ANCIENNE.format(date=date, heure=heure, titre=titre, base=base), encoding="utf-8")
    (sortie / "audio" / f"{base}.opus").write_bytes(b"son")
    (sortie / "brut" / f"{nom}.json").write_text("{}", encoding="utf-8")


def main():
    with tempfile.TemporaryDirectory() as d:
        sortie = Path(d)
        config.SORTIE = sortie
        config.RACINE = sortie  # pas de config.json : le classement par Claude Code reste coupé
        for sous in ("audio", "brut"):
            (sortie / sous).mkdir()
        ancienne(sortie, "2026-10-26", "09:16", "Echange Orange")
        ancienne(sortie, "2026-11-06", "17:17", "Echange CPF", nom="2026-11-06 17h17 - Echange CPF (2)")
        (sortie / "notes.md").write_text("# Mes notes\n", encoding="utf-8")

        # 1. Migration
        assert rangement.migrer() == 2
        v1 = sortie / "2026-10" / "2026-10-26 09h16 - Echange Orange"
        v2 = sortie / "2026-11" / "2026-11-06 17h17 - Echange CPF (2)"
        for v in (v1, v2):
            assert sorted(f.name for f in v.iterdir()) == ["audio.opus", "brut.json", "transcription.md"], list(v.iterdir())
        assert 'audio: "audio.opus"' in (v1 / "transcription.md").read_text(encoding="utf-8")
        assert (sortie / "notes.md").exists(), "un Markdown qui n'est pas une transcription ne bouge pas"
        assert not (sortie / "audio").exists() and not (sortie / "brut").exists()
        assert rangement.migrer() == 0
        print("1. anciennes transcriptions rangées : ok")

        # 2. Nouvelle transcription
        mix = sortie / "melange.wav"
        with wave.open(str(mix), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
            w.writeframes((np.sin(np.arange(16000) / 5) * 8000).astype("<i2").tobytes())
        resultat = {"language_code": "fra", "words": [
            {"type": "word", "speaker_id": "a", "start": 0.1, "end": 0.4, "text": "Bonjour"}]}
        debut = datetime(2026, 11, 30, 11, 30)
        md, nb = transcription._ecrire("2026-11-30 11h30 - Catch-up", "Catch-up", debut, 600, "Zoom", {},
                                       [], {"a": "Moi"}, resultat, mix)
        v3 = sortie / "2026-11" / "2026-11-30 11h30 - Catch-up"
        assert md == v3 / "transcription.md" and nb == 1
        assert sorted(f.name for f in v3.iterdir())[1:] == ["brut.json", "transcription.md"]
        assert next(v3.glob("audio.*")).stat().st_size > 0
        texte = md.read_text(encoding="utf-8")
        assert 'projet: ""' in texte and "audio: \"audio." in texte
        md2, _ = transcription._ecrire("2026-11-30 11h30 - Catch-up", "Catch-up", debut, 600, "Zoom", {},
                                       [], {"a": "Moi"}, resultat, mix)
        assert md2.parent.name == "2026-11-30 11h30 - Catch-up (2)"
        print("2. nouvelle transcription dans son dossier : ok")

        # 3. Sommaire
        rangement.refaire_sommaire()
        s = (sortie / "SOMMAIRE.md").read_text(encoding="utf-8")
        assert s.index("## Novembre 2026") < s.index("## Octobre 2026")
        assert "(<2026-10/2026-10-26 09h16 - Echange Orange/transcription.md>)" in s
        assert "Participants : Paul Martin." in s and "4 visio(s) en tout, dont 4 à traiter" in s
        assert "## Projets" not in s
        avant = rangement.signature()
        t = v1 / "transcription.md"
        t.write_text(t.read_text(encoding="utf-8").replace("modele: scribe_v3", 'modele: scribe_v3\nprojet: "Orange"'),
                     encoding="utf-8")
        (v2 / "compte-rendu.md").write_text("# CR\n", encoding="utf-8")
        assert rangement.signature() != avant
        rangement.refaire_sommaire()
        s = (sortie / "SOMMAIRE.md").read_text(encoding="utf-8")
        assert "- Orange : 1 visio(s), la dernière le 26/10 09h16." in s, s
        assert "- (sans projet) : 3 visio(s)." in s
        assert "[Compte rendu](<2026-11/2026-11-06 17h17 - Echange CPF (2)/compte-rendu.md>)" in s
        print("3. sommaire, projets et comptes rendus : ok")

        # 4. Le projet appris des choix de la personne (v1 : « Echange Orange », Paul Martin, projet Orange)
        from hypermic import vue
        def nouvelle(heure, titre, reunion, participants):
            md, _ = transcription._ecrire(f"2026-12-01 {heure} - {titre}", titre, datetime(2026, 12, 1, int(heure[:2])),
                                          600, "Zoom", {"titre": reunion} if reunion else {}, participants,
                                          {"a": "Moi"}, resultat, mix)
            return rangement.entete(md.read_text(encoding="utf-8")), md.parent
        e, a = nouvelle("09h00", "Echange Orange", "Echange Orange", [])
        assert e.get("projet") == "Orange" and e.get("projet_auto") is True and "même réunion" in e["projet_raison"], e
        e, b = nouvelle("10h00", "Point divers", "Point divers", ["Paul Martin"])
        assert e.get("projet") == "Orange" and "Paul Martin" in e["projet_raison"], e
        # Une proposition ne sert jamais de modèle : même titre que « Point divers », pas de projet appris.
        e, _ = nouvelle("11h00", "Point divers", "", [])
        assert not e.get("projet"), e
        # Paul est aussi dans un autre projet confirmé : plus de décision par les participants.
        vue.poser_projet(f"2026-11/{v2.name}", "CPF")
        e, _ = nouvelle("12h00", "Autre sujet", "Autre sujet", ["Paul Martin"])
        assert not e.get("projet"), e
        # Confirmer depuis la page retire la marque « proposé ».
        vue.poser_projet(f"2026-12/{b.name}", "Orange")
        e = rangement.entete((b / "transcription.md").read_text(encoding="utf-8"))
        assert e["projet"] == "Orange" and "projet_auto" not in e and "projet_raison" not in e, e
        rangement.refaire_sommaire()
        s = (sortie / "SOMMAIRE.md").read_text(encoding="utf-8")
        assert "Projet : Orange (proposé par l'outil, à confirmer)." in s
        print("4. projet appris des choix, proposé puis confirmé : ok")
        print()
        print(s)
    print("tout est bon")


if __name__ == "__main__":
    main()
