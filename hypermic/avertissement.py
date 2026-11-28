"""Version de `avertissement` propre au système : windows/avertissement.py ou mac/avertissement.py.

Ce module se remplace par la bonne version au chargement, si bien que
`from hypermic import avertissement` donne directement le module du système
(et qu'un essai qui en remplace une fonction la remplace pour de bon).
"""
import importlib
import sys

from . import MAC

sys.modules[__name__] = importlib.import_module(f"{__package__}.{'mac' if MAC else 'windows'}.avertissement")
