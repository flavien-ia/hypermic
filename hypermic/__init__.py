"""HyperMic.

Le code propre à chaque système vit dans `windows/` et `mac/` ; les modules
`micro`, `sessions_audio`, `enregistreur`, `vigie`, `avertissement` et
`systeme` de ce dossier choisissent la bonne version au chargement.

Sous Windows, COM en mode multithread pour tout le programme, fixé ICI, avant
tout le reste. Le premier module qui initialise COM fixe le mode du fil principal :
- soundcard veut du multithread, et refuse de se charger si COM est déjà
  initialisé (il prend le « déjà fait » pour une erreur) : il passe donc en premier ;
- comtypes (pycaw, uiautomation) se met par défaut en « appartement », ce qui
  rendait les fils d'enregistrement muets (le 25/10 à 11h28, des zéros) :
  sys.coinit_flags le fait suivre en multithread.
"""
import sys

MAC = sys.platform == "darwin"

if not MAC:
    import soundcard  # noqa: F401  (premier à initialiser COM, en multithread)

    sys.coinit_flags = 0  # COINIT_MULTITHREADED, lu par comtypes à son import
