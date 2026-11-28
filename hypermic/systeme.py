"""Version de `systeme` propre au système : windows/systeme.py ou mac/systeme.py.

Ce module se remplace par la bonne version au chargement, si bien que
`from hypermic import systeme` donne directement le module du système
(et qu'un essai qui en remplace une fonction la remplace pour de bon).
"""
import importlib
import sys

from . import MAC

sys.modules[__name__] = importlib.import_module(f"{__package__}.{'mac' if MAC else 'windows'}.systeme")
