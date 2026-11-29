# HyperMic : enregistreur et transcription des appels

Petit outil Windows et Mac (Python, sans serveur) qui enregistre les visios et les appels de la personne qui l'utilise, quelle que soit l'application (Zoom, Meet, Teams, WhatsApp...), et en dépose la transcription dans un dossier. Le nom vient de `config.NOM_OUTIL` et `config.IDENT`.

Ce fichier décrit l'outil, le même pour tout le monde. **Ce qui est propre à une machine** (son dossier de transcriptions, ses habitudes, son coffre, ce qui a été corrigé chez elle) va dans `CLAUDE.local.md`, à côté, ignoré par git : Claude Code le lit aussi, et une mise à jour de l'outil n'y touche pas.

## Où sont les transcriptions

Dans le dossier choisi dans `config.json` (`dossier`), à défaut `Documents/HyperMic` :

- `AAAA-MM-JJ HHhMM - <titre>.md` : la transcription, avec un en-tête YAML (date, durée, application, titre et participants de l'agenda, voix). Le titre vient de l'agenda Google s'il est branché, sinon du nom de l'application.
- `audio/` : le son en Opus, pour réécouter un passage.
- `brut/` : la réponse brute d'ElevenLabs (mots, temps, voix), pour refaire l'attribution sans repayer.
- `A transcrire/` : **boîte de dépôt**. Un fichier audio mis là (par exemple le dictaphone du téléphone, enregistré dans ce dossier quand il est synchronisé : Dropbox, iCloud Drive, OneDrive) est transcrit tout seul. L'outil regarde le dossier toutes les 30 s, attend la fin de la synchronisation, transcrit, écrit la transcription et une copie Opus dans `audio/`, puis retire le fichier d'origine. L'ordinateur doit être allumé, sinon le fichier attend. Titre : le nom donné au fichier, à défaut la réunion de l'agenda à cette heure-là (date de création inscrite dans le fichier, sinon date de modification), à défaut « Enregistrement ». Un échec est retenté toutes les 15 min, abandonné après 5 essais (le fichier reste). Une seule piste : voir « Nommage des voix ». Code : `transcription.traiter_fichier`, `app._surveiller_depot`. Essais : `scripts/essai_depot.py`, `scripts/essai_depot_surveillance.py`.
- `journal.txt` : **une ligne lisible par action** de l'outil (démarrage, enregistrement démarré et pourquoi, entrée dans la réunion confirmée, arrêt et raison, enregistrement jeté et raison, transcription envoyée et prête, visios repérées et fermées, réunions de l'agenda, questions posées et réponses, clics sur l'avertissement et dans le menu, erreurs résumées). Rotation à 1 Mo, 3 anciens gardés. C'est le premier endroit où regarder pour savoir ce qui s'est passé. Le journal technique, avec les piles d'erreur, est dans `~/.hypermic/hypermic.log`.

Quand la personne parle d'une visio (« reprends ma visio avec X », « qu'est-ce qu'on s'est dit mardi »), chercher dans ce dossier, par date ou par titre.

## Comment ça marche

1. `hypermic/micro.py` cherche quelle application tient le micro. Sous Windows, deux sources réunies : les sessions de capture actives du système audio (`sessions_audio.py`, WASAPI, la source fiable) et, en appoint, le registre de confidentialité (`CapabilityAccessManager\ConsentStore\microphone`, `LastUsedTimeStop = 0`). Toute application compte, sauf les exclusions de `config.EXCLUS_DEFAUT` : la dictée (Claude, Claude Code, Windows, macOS, Wispr Flow...), les assistants vocaux (ChatGPT, Copilot, Siri), les micros virtuels et la réduction de bruit (Krisp, NVIDIA Broadcast, Voicemod...), qui tiennent le vrai micro en permanence, les enregistreurs (OBS, Audacity, Dictaphone) et l'outil lui-même. Exclusions propres à une machine : `config.json`, `{"exclure": ["sous-chaine"]}`.
2. `hypermic/enregistreur.py` enregistre deux pistes à 16 kHz : le micro par défaut (la personne) et le son de l'ordinateur (les autres participants). Changement de périphérique en cours d'appel : réouverture, pistes recalées sur l'horloge.
3. Arrêt 15 s après que plus aucune application ne tient le micro (passé 4 h, arrêt après 5 min sans parole entendue, au micro ou dans la visio ; 8 h au plus). En dessous de 8 s, l'enregistrement est jeté.
   **Confirmation d'entrée dans la réunion** (mode `auto`) : l'enregistrement part dès que le micro est pris, mais n'est gardé que si l'application de visio fait entendre quelque chose (niveau de crête de ses sessions de lecture, `sessions_audio.programmes_qui_jouent`). Salle d'attente Zoom, aperçu Meet avant d'entrer, essai seul : jeté sans bruit. Le début est coupé jusqu'à 30 s avant le premier son entendu (`debut_utile` dans `meta.json`), et l'avertissement n'apparaît qu'à ce moment-là. Il est aussi gardé quand la personne a parlé plus de 60 s au total au micro (blocs de 100 ms au-dessus de -40 dBFS, `config.VOIX_MIN` et `SEUIL_VOIX`), même si la visio reste muette : conférence ou webinaire devant un public aux micros coupés ; le début est alors coupé 30 s avant sa première parole. **La dictée dans le navigateur est ignorée** (message dicté à ChatGPT, Claude, Gemini, Le Chat..., note vocale WhatsApp Web, saisie vocale de Google Docs) : le navigateur ne dit pas quel onglet tient le micro, donc quand le micro n'est tenu que par un navigateur dont l'onglet au premier plan est l'un des sites de `config.SITES_SANS_APPEL`, rien n'est enregistré jusqu'à ce que le micro se libère (`micro.site_sans_appel`, journal : « Micro pris depuis ChatGPT (dictée ou note vocale, pas un appel) : ignoré »). Le site se reconnaît à l'adresse de l'onglet (Windows : barre d'adresse lue par UI Automation ; Mac : AppleScript), à défaut à son titre (`config.TITRES_SANS_APPEL`). Ajouts propres à une machine : `config.json`, `{"sites_sans_appel": ["exemple.com"]}`. Un appel WhatsApp Web est ignoré de la même façon : l'enregistrer à la main depuis le menu de l'icône. Zoom ou Teams (applications) qui tiennent le micro en même temps ne sont pas ignorés. Exceptions gardées d'office : WhatsApp (application de bureau) et Signal (`config.SANS_CONFIRMATION`), enregistrement manuel, et celui lancé par la question du filet. Conséquence : un test seul dans une visio ne laisse pas de transcription. Essai : `uv run python scripts/essai_confirmation.py`.
4. `hypermic/transcription.py` : mélange en mono (ffmpeg embarqué d'`imageio-ffmpeg`), envoi à ElevenLabs Scribe v3 (`scribe_v3`, environ 0,20 $ de l'heure) avec diarisation, d'un seul tenant. **Vocabulaire** (« keyterms ») : les participants de l'agenda, le prénom de `config.json`, les mots communs de l'IA (`config.VOCABULAIRE_DEFAUT`) et la liste propre à la machine dans `config.json`, `{"vocabulaire": [...]}` (nom de la personne, de sa société, de ses produits, jargon). Sans elle, Scribe écrit par exemple « Cloud » pour Claude. Limites de l'API : 1 000 termes, 50 caractères et 5 mots par terme ; coût : 20 % de plus.
   **Nommage des voix** : la personne n'est reconnue que quand son micro la distingue, c'est-à-dire quand le son de l'ordinateur porte des voix (au moins 10 s, `SYS_MIN`) : elle est alors la voix qui domine le micro, et reçoit le prénom de `config.json` ; les autres sont « Interlocuteur N » (ou le nom de l'invité quand l'agenda n'en compte qu'un). Sinon (conversation dans la pièce lancée à la main, visio dont les autres sont muets, fichier déposé), tout le monde passe par le même micro : une voix unique reçoit le prénom, plusieurs sont « Voix N », à nommer à la relecture d'après le contenu (qui salue qui, qui répond à quelle question).
5. File d'attente dans `~/.hypermic/file/` : un échec (réseau, quota) reste en file et est retenté toutes les 15 min et au démarrage.
6. **Filet de sécurité** (fil « vigie », `hypermic/vigie.py`), indépendant du micro : toutes les 60 s, il lit les titres de **tous** les onglets des navigateurs (Windows : UI Automation pour Chrome, Edge et Brave ; Mac : AppleScript) et les fenêtres de réunion Zoom et Teams ; toutes les 5 min, si l'agenda est branché, les réunions en cours (`agenda.reunions_en_cours` : au moins un autre invité qui n'a pas refusé, pas d'adresse physique, pas de journée entière ; le lien Meet ne compte pas, beaucoup d'événements en ont un d'office). Une visio ouverte depuis 1 min sans enregistrement, ou une réunion commencée depuis 3 min sans visio visible ni enregistrement, déclenche une **question** (fenêtre orange, « Enregistrer » ou « Pas cette fois », 2 min puis abandon), une seule fois par service ou par réunion. Un enregistrement lancé ainsi (mode `vigie`) suit la visio ou la réunion et non le micro. En mode `auto`, une visio encore ouverte laisse 10 min de micro libre (micro coupé) avant d'arrêter. Essai sans écran : `uv run python scripts/essai_vigie.py`.

L'icône (près de l'horloge sur Windows, dans la barre des menus sur Mac) : grise en veille, arc-en-ciel qui tourne pendant un enregistrement (fil « animation »), orange pendant la transcription. Son menu permet de démarrer ou arrêter à la main, d'annuler, de couper le démarrage automatique.

**L'agenda Google est facultatif** : sans lui, les titres viennent du nom de l'application (« Zoom », « Meet ») et la question du filet ne part que des visios ouvertes. Le brancher demande un client OAuth Google au nom de la personne et un jeton `calendar.readonly` (coffre : item `GCAL_API`, champ `refresh_token`).

## Organisation du dossier

- `hypermic/` : le programme (Python). Code commun à la racine du paquet ; ce qui dépend du système dans `hypermic/windows/` et `hypermic/mac/`.
- `windows/` : installeur des tâches planifiées (`installer.ps1`) et fabrication des paquets à donner (`paquet.ps1`).
- `mac/` : l'application `HyperMic.app` (`main.swift`), son installeur (`installer.sh`), ses essais (`essai_mac.py`) ; construite dans `mac/build/` (ignoré par git).
- `scripts/` : copie des secrets et essais communs ; `INSTALL.md` : le prompt d'installation.
- `.github/workflows/mac.yml` : à chaque push qui touche la version Mac, un Mac de GitHub compile l'application et lance ce qui peut tourner sans micro, dont une vraie conversion audio par ffmpeg (`gh run list --workflow mac.yml`, `gh run view <id> --log-failed`).

## Version Mac

L'outil tourne sur macOS 14.2 ou plus récent (c'est la version qui permet de capter le son des autres applications).

- Le code propre à chaque système vit dans `hypermic/windows/` et `hypermic/mac/`. Les modules `micro`, `sessions_audio`, `enregistreur`, `vigie`, `avertissement` et `systeme` de `hypermic/` se remplacent au chargement par la version du système (`sys.modules`), si bien qu'un essai qui remplace `micro.nom_lisible` le remplace pour de bon.
- `mac/main.swift` est l'exécutable de `HyperMic.app`, construit par `mac/installer.sh` (Info.plist, signature locale, LaunchAgent `fr.hypermic`). Sans argument, il lance `.venv/bin/python hypermic.pyw` et lui prête son identité : les autorisations de macOS (micro, audio du système, pilotage des navigateurs) sont données à « HyperMic ». Rôles : `processus` (Core Audio, programmes qui captent le micro ou jouent du son), `capture` (micro par AVAudioEngine, son système par tap Core Audio, trames 16 kHz sur la sortie), `alerte` (fenêtre non activante en haut à droite ; Tk ne peut pas tourner hors du fil principal sur Mac), `essai` (lance `mac/essai_mac.py` sous l'identité de l'application, à ouvrir par `open -W -n … --args essai`).
- Différences avec Windows : la confirmation d'entrée dans la réunion ne connaît pas le volume de chaque application, elle exige que l'application joue du son **et** que la piste « son de l'ordinateur » ait entendu une voix dans les 5 dernières secondes ; les onglets et les fenêtres Zoom et Teams se lisent par AppleScript (navigateur interrogé seulement s'il tourne) ; un seul LaunchAgent (`KeepAlive` sur erreur) remplace les deux tâches planifiées.
- Chaque reconstruction de l'application change sa signature : macOS peut redemander les autorisations. Ne la reconstruire que si `main.swift` a changé. Remise à zéro : `tccutil reset All fr.hypermic`.
- Code partagé : jamais d'option propre à Windows sans garde (par exemple `subprocess.CREATE_NO_WINDOW`, qui n'existe pas sur Mac : `transcription.SANS_FENETRE`).

## Réglages de la machine

`config.json` à la racine (ignoré par git, propre à chaque machine) : `nom` (prénom donné à la voix du micro, « Moi » à défaut), `dossier` (sortie des transcriptions, `Documents/HyperMic` à défaut, `~` accepté), `vocabulaire`, `exclure`.

## Donner l'outil à quelqu'un

`powershell -ExecutionPolicy Bypass -File windows/paquet.ps1` fabrique un paquet par système dans `installateurs/mac/` et `installateurs/windows/` (dossier ignoré par git, refait à chaque lancement). Chacun contient `HyperMic.zip` (fichiers suivis par git ou non ignorés : ni `.env`, ni `config.json`, ni `CLAUDE.local.md`, ni `.venv` ; le zip Mac sans `windows/`, le zip Windows sans `mac/` ni `.github/`) et `Installer HyperMic.md` (copie d'`INSTALL.md`, le même pour les deux). Sur l'autre ordinateur, glisser les deux fichiers dans Claude Code et envoyer : le prompt dézippe le projet, puis accompagne la personne (plugin Hypervibe et coffre Bitwarden, clé ElevenLabs rangée au coffre par une fenêtre, réglages, essai de bout en bout, lancement automatique, `CLAUDE.local.md`).

## Secrets

La clé ElevenLabs vit dans le coffre Bitwarden du plugin Hypervibe (item `ELEVENLABS`, champ `api_key`). `.env` (ignoré par git) en porte une copie, et celle du jeton d'agenda s'il existe : l'outil démarre avec la session, coffre souvent verrouillé. Recopier depuis le coffre après une rotation : `node scripts/secrets.mjs` (il trouve seul les outils du coffre dans les plugins de Claude Code ; sans clé ElevenLabs lisible, il sort en erreur sans toucher au `.env`).

## Commandes

```bash
powershell -ExecutionPolicy Bypass -File windows/installer.ps1   # Windows : tâches planifiées + lancement
bash mac/installer.sh                                              # Mac : construction, LaunchAgent + lancement
uv run python scripts/essai_transcription.py <dossier>             # faux appel synthétique, chaîne complète
uv run python scripts/essai_capture.py <dossier>                   # capture réelle de 6 s avec un bip (Windows)
```

**Windows** : deux tâches planifiées posées par l'installeur, `HyperMic` (ouverture de session) et `HyperMic-veille` (toutes les 10 min, relance l'outil s'il est mort ; option `--veille`). Arrêter : menu de l'icône, « Quitter » (pose `~/.hypermic/arret-volontaire`, que la veille respecte jusqu'au prochain lancement normal). Relancer : raccourci `HyperMic` du bureau (posé par l'installeur ; message « tourne déjà » si c'est le cas), ou `Start-ScheduledTask HyperMic`. Désinstaller : `Unregister-ScheduledTask HyperMic, HyperMic-veille`.

**Mac** : relancer `launchctl kickstart -k gui/$(id -u)/fr.hypermic` ; désinstaller `bash mac/installer.sh --desinstaller`.

## Pièges

- **Ne jamais lancer l'outil depuis une session Claude** (`Start-Process`, `pythonw` ou `python` direct) : il appartient alors à l'arbre de processus de Claude et meurt quand Claude redémarre (mise à jour nocturne de Claude Desktop, par exemple). Toujours passer par la tâche planifiée (Windows) ou le LaunchAgent (Mac).
- **COM et soundcard** (Windows) : comtypes (chargé par pycaw et uiautomation) met le fil principal en mode « appartement », et soundcard échoue alors dans les autres fils en `0x800401f0`. Chaque fil d'enregistrement initialise donc COM lui-même (`Piste.run`). Tout nouveau fil qui touche à l'audio doit faire de même.
- **Le registre de confidentialité du micro peut cesser d'être mis à jour, sans erreur** (Windows, vu sur un PC pendant plusieurs jours, service `camsvc` pourtant en marche) : une visio peut alors passer inaperçue. D'où les sessions audio comme source principale. Pour diagnostiquer : `uv run python -c "from hypermic import sessions_audio as s; print(s.programmes_au_micro())"` pendant un appel.
- **Rien dans AppData** (Windows) : Claude Desktop est un paquet MSIX qui redirige les écritures AppData de ses processus fils vers son dossier privé. Les données de travail sont donc dans `~/.hypermic`, vu identiquement par l'outil et par Claude.
- L'icône visible près de l'horloge (Windows) tient à `IsPromoted = 1` dans `HKCU\Control Panel\NotifyIconSettings\<id>` (entrée dont l'`InitialTooltip` commence par « HyperMic »). L'installeur le pose ; si l'icône retourne dans la flèche, relancer l'installeur.
- Le processus qui tient le micro est le Python de base (`pythonw.exe` de l'installation de Python), pas celui du venv : les deux sont exclus, sinon l'enregistreur se voit lui-même et ne s'arrête jamais.
- Ne jamais chercher le processus par `CommandLine -like '*hypermic*'` pour l'arrêter : le filtre attrape aussi le shell qui lance la commande. Filtrer sur `Name='pythonw.exe'`.
- RGPD : l'enregistrement est automatique, prévenir les participants reste à la charge de la personne. Une fenêtre le lui rappelle au début de chaque enregistrement, avec un bouton « Ne pas enregistrer » ; c'est une fenêtre et non une notification du système, que le mode « Ne pas déranger » masquerait.
