"""Fabrique assets/hypermic.ico, l'icône du raccourci du bureau (même dessin que
le rond de la barre des tâches, en rouge).

    uv run python scripts/icone.py
"""
from pathlib import Path

from PIL import Image, ImageDraw

sortie = Path(__file__).resolve().parent.parent / "assets" / "hypermic.ico"
sortie.parent.mkdir(exist_ok=True)
img = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.ellipse((16, 16, 240, 240), fill=(220, 40, 40, 255))
d.ellipse((86, 86, 170, 170), fill=(255, 255, 255, 255))
img.save(sortie, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print(sortie)
