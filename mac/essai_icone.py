"""Essai de la place du rond dans la barre des menus (Mac de GitHub ou vrai Mac).

    uv run python mac/essai_icone.py

Une icône témoin est créée d'abord, puis celle de HyperMic, comme dans l'outil.
Sans réglage, macOS pose la plus récente à gauche des autres : HyperMic serait à
gauche de la témoin. Avec avant_icone() et apres_icone(), elle doit être à droite.
Laisse la place réglée dans les préférences du Python qui lance l'essai : sans effet
sur l'outil, qui tourne sous l'identité de HyperMic.app.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # lancé depuis mac/ : le projet est au-dessus

import AppKit  # noqa: E402
import pystray  # noqa: E402
from PIL import Image  # noqa: E402
from PyObjCTools import AppHelper  # noqa: E402

from hypermic.mac import systeme  # noqa: E402

AppKit.NSApplication.sharedApplication().setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)
barre = AppKit.NSStatusBar.systemStatusBar()
temoin = barre.statusItemWithLength_(AppKit.NSVariableStatusItemLength)
temoin.button().setTitle_("témoin")
temoin.setAutosaveName_("HyperMicEssaiTemoin")

systeme.avant_icone()
icone = pystray.Icon("hypermic", Image.new("RGBA", (64, 64), (200, 40, 40, 255)), "HyperMic (essai)")
resultat = {}


def mesurer():
    def x(item):
        f = item.button().window().frame()
        return f.origin.x, f.origin.x + f.size.width
    resultat["temoin"], resultat["hypermic"] = x(temoin), x(icone._status_item)
    resultat["ecran"] = AppKit.NSScreen.mainScreen().frame().size.width


def deroule(i):
    i.visible = True
    systeme.sur_le_fil_principal(lambda: systeme.apres_icone(i))
    time.sleep(2)
    systeme.sur_le_fil_principal(mesurer)
    time.sleep(1)
    i.stop()


icone.run(setup=deroule)
print("largeur de l'écran :", resultat.get("ecran"))
print("témoin   (gauche, droite) :", resultat.get("temoin"))
print("HyperMic (gauche, droite) :", resultat.get("hypermic"))
if not resultat:
    sys.exit("mesure impossible")
if resultat["hypermic"][0] <= resultat["temoin"][0]:
    sys.exit("HyperMic est à gauche de l'icône témoin : la place par défaut n'est pas prise en compte")
print("HyperMic est à droite de l'icône témoin : ok")
