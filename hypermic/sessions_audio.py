"""Version de `sessions_audio` propre au système : windows/sessions_audio.py ou mac/sessions_audio.py.

Ce module se remplace par la bonne version au chargement, si bien que
`from hypermic import sessions_audio` donne directement le module du système
(et qu'un essai qui en remplace une fonction la remplace pour de bon).
"""
import importlib
import sys

from . import MAC

sys.modules[__name__] = importlib.import_module(f"{__package__}.{'mac' if MAC else 'windows'}.sessions_audio")
