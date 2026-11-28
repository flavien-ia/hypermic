"""Version de `micro` propre au système : windows/micro.py ou mac/micro.py.

Ce module se remplace par la bonne version au chargement, si bien que
`from hypermic import micro` donne directement le module du système
(et qu'un essai qui en remplace une fonction la remplace pour de bon).
"""
import importlib
import sys

from . import MAC

sys.modules[__name__] = importlib.import_module(f"{__package__}.{'mac' if MAC else 'windows'}.micro")
