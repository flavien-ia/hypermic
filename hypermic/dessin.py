"""Le logo de HyperMic : cinq barres arrondies, comme un égaliseur, sur un rond nuit.

Les barres portent les cinq couleurs de l'arc-en-ciel Hypervibe (corail, jaune, turquoise, bleu,
violet, de gauche à droite), celles du fond des boutons Hypervibe. Le même dessin sert :
  - aux fichiers d'icône du lanceur (scripts/icone.py : assets/hypermic.ico et .icns) ;
  - au rond près de l'horloge, selon l'état (app.py) :
      veille         barres grises immobiles, à la forme du logo ;
      pause          barres grises aplaties : le démarrage automatique est coupé ;
      enregistrement les barres en couleur bougent comme un égaliseur (images_enregistrement) ;
      transcription  barres toutes orange, qu'une vague lente traverse de gauche à droite
                     (images_transcription) : une seule couleur, pour ne pas la confondre avec l'enregistrement.
Les animations bouclent sans à-coup : chaque mouvement fait un nombre entier de cycles par boucle.
"""
import math

from PIL import Image, ImageDraw

COULEURS = [(0xFF, 0x60, 0x40), (0xFF, 0xE5, 0x00), (0x00, 0xC8, 0x96), (0x4B, 0x7B, 0xFF), (0x8B, 0x5C, 0xF6)]
NUIT = (0x1A, 0x14, 0x10)
GRIS = (0xA3, 0x9A, 0x90)          # veille
GRIS_SOMBRE = (0x63, 0x5B, 0x53)   # pause
ORANGE = (0xFF, 0x9A, 0x1F)        # transcription
LOGO = [0.30, 0.52, 0.70, 0.52, 0.30]   # hauteur des barres, en part de la taille de l'image
PLAT = [0.12] * 5

MARGE = 0.09        # entre le bord de l'image et le rond
LARGEUR = 0.085     # d'une barre
PAS = 0.13          # d'un centre de barre au suivant
BAS = 0.10    # hauteur la plus basse d'une barre
# La plus haute : la place que le rond laisse à chaque barre, une marge gardée (celles des bords sont plus courtes).
HAUTS = [round(2 * ((0.5 - MARGE) ** 2 - (abs(k - 2) * PAS + LARGEUR / 2) ** 2) ** 0.5 - 0.10, 3) for k in range(5)]

IMAGES = 40         # par boucle d'animation
PAS_ANIMATION = 0.1  # s entre deux images : une boucle en 4 s


def ondes(taille, hauteurs=LOGO, couleurs=COULEURS, sur=4):
    """Une image RGBA carrée de `taille` pixels, dessinée `sur` fois plus grande puis réduite (bords lisses)."""
    n = taille * sur
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    m = n * MARGE
    d.ellipse((m, m, n - m, n - m), fill=NUIT + (255,))
    largeur = n * LARGEUR
    if not isinstance(couleurs[0], tuple):
        couleurs = [couleurs] * 5
    for k, h in enumerate(hauteurs):
        cx = n / 2 + (k - 2) * n * PAS
        demi = max(n * h, largeur) / 2     # jamais moins qu'un point rond
        d.rounded_rectangle((cx - largeur / 2, n / 2 - demi, cx + largeur / 2, n / 2 + demi),
                            radius=largeur / 2, fill=tuple(couleurs[k]) + (255,))
    return img.resize((taille, taille), Image.LANCZOS)


def _borne(h, k):
    return min(HAUTS[k], max(BAS, h))


def hauteurs_enregistrement(t):
    """Un égaliseur : chaque barre mêle trois ondes de fréquences entières (t de 0 à 1 = une boucle).
    La barre du milieu monte plus haut, comme une voix ; les déphasages évitent tout mouvement d'ensemble."""
    hauteurs = []
    for k in range(5):
        centre = 1 - abs(k - 2) / 2.5                     # 1 au milieu, 0,2 aux bords
        a = 2 * math.pi * t
        v = (0.55 * math.sin(a * 2 + k * 1.9)
             + 0.30 * math.sin(a * 3 + k * 2.7 + 1.0)
             + 0.15 * math.sin(a * 5 + k * 0.8 + 2.0))    # de -1 à 1
        hauteurs.append(_borne(0.20 + 0.30 * centre + 0.22 * v, k))
    return hauteurs


def hauteurs_transcription(t):
    """Une vague lente et régulière, de gauche à droite : l'outil travaille, sans parler."""
    hauteurs = []
    for k in range(5):
        phase = (t - k / 7) % 1.0
        bosse = math.exp(-((phase - 0.5) / 0.13) ** 2)    # une seule bosse par boucle
        hauteurs.append(_borne(0.18 + 0.48 * bosse, k))
    return hauteurs


def images_enregistrement(taille=64):
    return [ondes(taille, hauteurs_enregistrement(i / IMAGES)) for i in range(IMAGES)]


def images_transcription(taille=64):
    return [ondes(taille, hauteurs_transcription(i / IMAGES), ORANGE) for i in range(IMAGES)]


def image_repos(etat, taille=64):
    """Veille : la forme du logo, en gris. Pause : barres aplaties, plus sombres."""
    if etat == "pause":
        return ondes(taille, PLAT, GRIS_SOMBRE)
    return ondes(taille, LOGO, GRIS)
