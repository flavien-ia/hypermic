"""Fabrique les icônes du lanceur : assets/hypermic.ico (Windows : menu Démarrer, bureau)
et assets/hypermic.icns (Mac : HyperMic.app et le lanceur de ~/Applications). C'est le logo :
cinq barres arrondies aux couleurs de l'arc-en-ciel Hypervibe sur un rond nuit (hypermic/dessin.py).

    uv run python scripts/icone.py              les deux fichiers d'icône
    uv run python scripts/icone.py <dossier>    en plus, un aperçu de chaque état et de chaque animation (GIF)
"""
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from hypermic import dessin  # noqa: E402

assets = Path(__file__).resolve().parent.parent / "assets"
assets.mkdir(exist_ok=True)
# Chaque taille dessinée pour elle-même : une petite icône reste nette.
tailles = [16, 24, 32, 48, 64, 128, 256]
images = [dessin.ondes(t) for t in tailles]
images[-1].save(assets / "hypermic.ico", sizes=[(t, t) for t in tailles], append_images=images[:-1])
dessin.ondes(1024, sur=2).save(assets / "hypermic.icns")
print(assets / "hypermic.ico")
print(assets / "hypermic.icns")

if len(sys.argv) > 1:
    sortie = Path(sys.argv[1])
    sortie.mkdir(parents=True, exist_ok=True)

    def sur_creme(im):
        """Le GIF ne garde pas la transparence partielle des bords : on pose l'image sur le fond crème."""
        c = Image.new("RGBA", im.size, (0xFA, 0xF8, 0xF5, 255))
        c.alpha_composite(im)
        return c.convert("RGB")

    dessin.ondes(256).save(sortie / "logo.png")
    for etat in ("veille", "pause"):
        dessin.image_repos(etat, 128).save(sortie / f"{etat}.png")
    duree = int(dessin.PAS_ANIMATION * 1000)
    for nom, f in (("enregistrement", dessin.images_enregistrement), ("transcription", dessin.images_transcription)):
        boucle = [sur_creme(im) for im in f(128)]
        boucle[0].save(sortie / f"{nom}.gif", save_all=True, append_images=boucle[1:], duration=duree, loop=0)
    print(sortie)
