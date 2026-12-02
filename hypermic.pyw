"""Point d'entrée sans console (pythonw).

Une mise à jour préparée s'installe ici, avant de charger le programme et ses
dépendances (voir miseajour.py)."""
import sys

import miseajour

if miseajour.appliquer():
    sys.exit(miseajour.CODE_RELANCE)  # Mac : application reconstruite, le LaunchAgent la relance

from hypermic.app import main

main()
