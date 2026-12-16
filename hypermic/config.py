"""Chemins et réglages de l'enregistreur de visios."""
import json
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv

# Nom de l'outil (record-visios jusqu'au 27/11/2026). IDENT sert aux dossiers et fichiers.
NOM_OUTIL = "HyperMic"
IDENT = "hypermic"

RACINE = Path(__file__).resolve().parent.parent
load_dotenv(RACINE / ".env")


def _reglages():
    """config.json (à la racine, propre à chaque machine) : dossier, prénom, exclusions, vocabulaire."""
    f = RACINE / "config.json"
    if f.exists():
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def ecrire_reglage(cle, valeur):
    """Pose un réglage dans config.json, sans toucher aux autres."""
    f = RACINE / "config.json"
    reglages = {}
    if f.exists():
        reglages = json.loads(f.read_text(encoding="utf-8"))  # illisible : on refuse plutôt que d'effacer le reste
    reglages[cle] = valeur
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(reglages, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, f)


# Où arrivent les transcriptions (et l'audio compressé, pour réécouter un passage).
# config.json, {"dossier": "C:\\...\\HyperMic"} ; à défaut, Documents\HyperMic.
SORTIE = Path(os.path.expandvars(os.path.expanduser(
    _reglages().get("dossier") or str(Path.home() / "Documents" / NOM_OUTIL))))
# Prénom de la personne qui utilise l'outil, donné à la voix de son micro.
# config.json, {"nom": "Prénom"}.
NOM = _reglages().get("nom") or "Moi"
# Boîte de dépôt : on y met un enregistrement fait ailleurs (dictaphone du téléphone),
# l'outil le transcrit tout seul puis le retire.
DEPOT = SORTIE / "A transcrire"
EXTENSIONS_DEPOT = {".m4a", ".mp3", ".wav", ".aac", ".flac", ".ogg", ".opus", ".mp4", ".caf", ".amr", ".wma", ".mov"}
DEPOT_INTERVALLE = 30   # s entre deux regards sur le dossier de dépôt (dossier local, aucun réseau)
DEPOT_STABLE = 20       # s sans changement de taille avant de transcrire (Dropbox, iCloud ou OneDrive peut finir de synchroniser)
DEPOT_ESSAIS = 5        # essais (un toutes les 15 min) avant d'abandonner un fichier

# Travail en cours : enregistrements bruts et file d'attente de transcription.
# Surtout pas dans AppData : Claude Desktop (paquet MSIX) redirige les écritures
# AppData de ses processus fils vers son dossier privé, si bien qu'un outil lancé
# depuis Claude et le même outil lancé par Windows n'y voient pas les mêmes fichiers.
DONNEES = Path.home() / f".{IDENT}"
FILE = DONNEES / "file"
JOURNAL = DONNEES / f"{IDENT}.log"              # technique, avec les piles d'erreur
JOURNAL_LISIBLE = SORTIE / "journal.txt"          # une ligne par action, à côté des transcriptions
ARRET_VOLONTAIRE = DONNEES / "arret-volontaire"  # posé par « Quitter », lu par la veille

TAUX = 16000            # Hz, largement suffisant pour la parole
BLOC = 1600             # 100 ms par lecture
DUREE_MIN = 8           # s ; en dessous, l'enregistrement est jeté
# Place libre sur le disque de la file (~/.hypermic). Un appel prend environ 230 Mo de l'heure (deux pistes
# 16 kHz), et sa transcription un peu plus pendant quelques minutes. Sous ESPACE_MIN, rien ne s'enregistre
# (ou l'enregistrement s'arrête en gardant ce qui précède) ; sous ESPACE_ALERTE, la personne est prévenue.
ESPACE_MIN = 300_000_000
ESPACE_ALERTE = 1_000_000_000
OCTETS_PAR_MINUTE = 2 * 2 * TAUX * 60
CONTROLE_DISQUE = 15   # s entre deux regards sur la place libre pendant un enregistrement
DUREE_MAX = 4 * 3600    # s ; au-delà, arrêt dès que plus personne ne parle (voir CALME_MAX)
CALME_MAX = 300         # s sans parole entendue (micro ou visio) qui arrêtent un enregistrement de plus de 4 h
DUREE_PLAFOND = 8 * 3600  # s ; arrêt d'office, même si on parle encore (micro resté pris à tort)
MARGE_AVANT = 30        # s gardées avant le premier son entendu de la visio
VOIX_MIN = 60           # s de parole au micro qui suffisent à garder, même si la visio reste muette
SEUIL_VOIX = 320        # niveau efficace (int16) d'un bloc de parole, environ -40 dBFS
# Applications dont l'enregistrement est gardé même si rien n'en sort (notes vocales).
SANS_CONFIRMATION = ("WhatsApp", "WhatsApp Web", "Signal")
FIN_SI_VISIO = 600      # s de micro libre tolérées tant qu'une visio reste ouverte (micro coupé)
FIN_VIGIE = 90          # s sans micro, sans visio ni réunion avant d'arrêter un enregistrement lancé par le filet

# Filet de sécurité
VIGIE = 60              # s entre deux lectures des onglets et fenêtres de visio
VIGIE_RAPIDE = 10       # s, idem pendant un enregistrement dont le micro s'est libéré
VIGIE_DELAI = 60        # s qu'une visio doit rester ouverte avant la question
AGENDA_INTERVALLE = 300  # s entre deux lectures de l'agenda
AGENDA_DELAI = 180      # s après le début d'une réunion avant la question
FIN_APRES = 15          # s sans application au micro avant d'arrêter
SONDE = 2               # s entre deux lectures de l'état du micro

# Applications qui prennent le micro sans être une conversation.
# Comparaison en minuscules, par sous-chaîne du nom de clé du registre.
EXCLUS_DEFAUT = [
    "claude_pzs8sxrjxfjjc",               # dictée de l'app Claude (registre)
    "pzs8sxrjxfjjc",                      # idem, vue par les sessions audio (chemin WindowsApps)
    "textinputhost.exe",                  # dictée Windows, vue par les sessions audio
    "microsoftwindows.client.cbs",        # dictée Windows (Win+H)
    "screensketch",                       # capture d'écran vidéo
    "windowssoundrecorder",               # magnétophone Windows
    "audacity",
    "obs64",
    "armourycrate",
    "xboxgamingoverlay",
    "gamingapp",
    "openai.codex",
    "#claude.exe",                        # dictée de Claude Code (installation native)
    # Les deux systèmes. Micros virtuels et réduction de bruit : ils tiennent le
    # vrai micro en permanence ; la visio, elle, prend leur micro virtuel et reste vue.
    "krisp",
    "nvidia broadcast",
    "nvbroadcast",
    "voicemod",
    "steelseriessonar",
    "wavelink",                           # Elgato Wave Link
    "com.rogueamoeba",                    # Loopback, Audio Hijack, SoundSource (Mac)
    # Dictée et assistants vocaux : on leur parle, ce n'est pas un appel.
    "wispr",                              # Wispr Flow
    "superwhisper",
    "macwhisper",
    "chatgpt",                            # app ChatGPT (mode vocal), Windows
    "com.openai.chat",                    # app ChatGPT, Mac
    "copilot",                            # Microsoft Copilot (mode vocal)
    "voiceaccess",                        # accès vocal de Windows
    # Mac (clés « bundle#chemin »)
    "com.anthropic",                      # app Claude et ses processus d'aide (dictée)
    "/.local/share/claude/",              # dictée de Claude Code (installation native)
    "/.claude/local/",                    # idem, ancienne installation
    "/claude.app/",
    "fr.hypermic",                        # l'enregistreur lui-même (rôle « capture »)
    "hypermic.app",
    "com.apple.voicememos",               # Dictaphone
    "com.apple.speechrecognitioncore",    # dictée
    "corespeechd",                        # « Dis Siri »
    "com.apple.siri",
    "com.obsproject",
]


# Vocabulaire envoyé à ElevenLabs Scribe à chaque transcription (« keyterms ») :
# les mots que la transcription écorche le plus (par exemple « Cloud » pour
# Claude). S'ajoutent aux participants de l'agenda.
# Limites de l'API : 1 000 termes, 50 caractères et 5 mots par terme, sans < > { } [ ] \.
# Coût : 20 % de plus sur la transcription. Les termes propres à chacun (son nom,
# ses structures, ses produits, ses clients) vont dans config.json,
# {"vocabulaire": ["terme", ...]} ; ici, seulement les mots communs de l'IA.
VOCABULAIRE_DEFAUT = [
    "Claude", "Claude Code", "Anthropic", "OpenAI", "ChatGPT", "GPT", "Gemini", "Mistral",
    "Midjourney", "ElevenLabs", "Cursor", "Vercel", "Copilot", "LLM", "AGI",
    "agentique", "prompt", "vibe coding",
]


VOCABULAIRE_MAX = 1000        # termes par transcription
VOCABULAIRE_LONGUEUR = 50     # caractères par terme
VOCABULAIRE_MOTS = 5          # mots par terme
VOCABULAIRE_INTERDITS = "<>{}[]\\"


def vocabulaire():
    # Le prénom n'est plus ajouté d'office : il va dans les termes de la personne, où elle le voit et peut le retirer.
    return list(dict.fromkeys(t for t in list(VOCABULAIRE_DEFAUT) + vocabulaire_perso() if t))


def vocabulaire_perso():
    """Les termes propres à la machine (config.json), modifiables depuis la page Mes visios."""
    termes = _reglages().get("vocabulaire", [])
    return [t for t in termes if isinstance(t, str) and t.strip()] if isinstance(termes, list) else []


def poser_vocabulaire(termes):
    """Nettoie, vérifie (limites de l'API) et écrit les termes de la machine. Rend la liste écrite."""
    from . import langue  # ici : langue lit config
    propres = []
    for t in termes:
        t = " ".join(str(t or "").split())
        if not t:
            continue
        if len(t) > VOCABULAIRE_LONGUEUR:
            raise ValueError(langue.t("« {mot}… » est trop long : {n} caractères au plus", mot=t[:30], n=VOCABULAIRE_LONGUEUR))
        if len(t.split()) > VOCABULAIRE_MOTS:
            raise ValueError(langue.t("« {mot} » compte trop de mots : {n} au plus", mot=t, n=VOCABULAIRE_MOTS))
        if any(c in t for c in VOCABULAIRE_INTERDITS):
            raise ValueError(langue.t("« {mot} » contient un signe refusé ({signes})", mot=t, signes=" ".join(VOCABULAIRE_INTERDITS)))
        if t.lower() not in {p.lower() for p in propres}:
            propres.append(t)
    place = VOCABULAIRE_MAX - len(VOCABULAIRE_DEFAUT)
    if len(propres) > place:
        raise ValueError(langue.t("trop de termes : {n} au plus", n=place))
    ecrire_reglage("vocabulaire", propres)
    return propres


# Sites où l'on parle au micro du navigateur sans être en appel : dictée d'un
# message à une IA, note vocale. Le navigateur ne dit pas quel onglet tient le
# micro : quand il est seul à le tenir et que l'onglet au premier plan est l'un
# de ceux-là, rien n'est enregistré. Reconnus par l'adresse de l'onglet quand on
# peut la lire, sinon par son titre. Ajouts propres à une machine : config.json,
# {"sites_sans_appel": ["exemple.com"]}.
SITES_SANS_APPEL = {
    "chatgpt.com": "ChatGPT", "chat.openai.com": "ChatGPT",
    "claude.ai": "Claude",
    "gemini.google.com": "Gemini", "aistudio.google.com": "Google AI Studio",
    "copilot.microsoft.com": "Copilot",
    "perplexity.ai": "Perplexity",
    "chat.mistral.ai": "Le Chat",
    "grok.com": "Grok",
    "chat.deepseek.com": "DeepSeek",
    "notebooklm.google.com": "NotebookLM",
    "web.whatsapp.com": "WhatsApp Web",
    "translate.google.": "Google Traduction",
    "docs.google.com": "Google Docs",
}
# Titre d'onglet, quand l'adresse est illisible : « Ma question - Claude », « ChatGPT »,
# « (2) WhatsApp ». Le nom doit être un segment entier du titre.
TITRES_SANS_APPEL = re.compile(
    r"(^|\s[-–—|]\s|\)\s)(ChatGPT|Claude|Gemini|Google Gemini|Copilot|Perplexity|Le Chat|Mistral AI|Grok|DeepSeek|WhatsApp)(\s[-–—|]\s|$)")


def site_sans_appel(titre, adresse):
    """Nom du site au premier plan si l'on y parle sans être en appel, sinon None."""
    adresse = (adresse or "").lower()
    adresse = re.sub(r"^[a-z]+://", "", adresse)
    sites = dict(SITES_SANS_APPEL)
    sites.update({s.lower(): s for s in _reglages().get("sites_sans_appel", [])})
    for site, nom in sites.items():
        if adresse.startswith(site) or adresse.startswith("www." + site):
            return nom
    if adresse:
        return None  # adresse lue et inconnue : le titre ne compte pas
    titre = re.sub(r"\s[-–—]\s(Google Chrome|Microsoft Edge|Brave|Mozilla Firefox|Safari|Arc)$", "", titre or "")
    m = TITRES_SANS_APPEL.search(titre)
    if m:
        return m.group(2)
    return "WhatsApp Web" if "whatsapp" in titre.lower() else None


def exclusions():
    ex = list(EXCLUS_DEFAUT) + [s.lower() for s in _reglages().get("exclure", [])]
    # L'enregistreur lui-même prend le micro : il ne doit pas se déclencher seul.
    # Sous pythonw, l'exécutable qui tient le micro peut être python.exe ou
    # pythonw.exe, du venv ou de l'installation de base : on exclut les quatre.
    for p in {sys.executable, getattr(sys, "_base_executable", sys.executable)}:
        dossier = os.path.dirname(p).lower().replace("\\", "#")
        ex += [f"{dossier}#python.exe", f"{dossier}#pythonw.exe"]
    return ex


def creer_dossiers():
    for d in (SORTIE, DEPOT, FILE):
        d.mkdir(parents=True, exist_ok=True)
