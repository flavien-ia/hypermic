# Installer HyperMic sur un nouvel ordinateur (Mac ou PC)

Ce fichier est un prompt pour Claude Code. Pour installer l'outil : télécharger depuis la page de la dernière version (https://github.com/flavien-ia/hypermic/releases/latest) ce fichier (`Installer-HyperMic.md`) et le zip du système (`HyperMic-windows.zip` ou `HyperMic-mac.zip`), les glisser dans Claude Code, et envoyer. Plus simple encore : ne glisser que le zip, qui contient ce fichier sous le nom `INSTALL.md`, et écrire « Installe HyperMic en suivant le fichier INSTALL.md de ce zip » (en anglais : « Install HyperMic by following the INSTALL.md file in this zip »).

---

## Pour Claude : ta mission

Tu installes **HyperMic** sur l'ordinateur de la personne avec qui tu parles, un Mac ou un PC Windows. L'outil enregistre ses visios et ses appels (Zoom, Meet, Teams, WhatsApp...) dès qu'une application prend le micro, puis les transcrit avec ElevenLabs et dépose le texte dans un dossier. Le fonctionnement détaillé et les pièges sont dans `CLAUDE.md` : lis-le une fois le projet dézippé.

Commence par savoir sur quel système tu es (`uname -s` : `Darwin` pour un Mac, sinon Windows), puis suis les étapes dans l'ordre, une après l'autre, sans en sauter. Chaque étape dit ce qui change entre **Mac** et **Windows**.

0. dézipper le projet ;
1. préparer la machine ;
2. installer et tester le coffre Bitwarden, en accompagnant la personne pas à pas ;
3. lui faire créer une clé ElevenLabs, en lui expliquant comment, et la ranger au coffre par une fenêtre ;
4. lui demander ses réglages (prénom, dossier, vocabulaire) ; parle-lui dans sa langue tout du long, l'interface de HyperMic étant en français ou en anglais selon son ordinateur ;
5. installer l'outil, le tester de bout en bout, puis le lancer ;
6. adapter `CLAUDE.md` à cette machine, et faire le point avec elle.

**Sur Mac, une précision honnête à donner dès le début** : la version Mac est récente et n'a pas encore tourné sur un vrai Mac avant cette installation. Si une étape coince (compilation, autorisations, capture du son), c'est à toi de corriger le code sur place, en lisant les messages d'erreur ; la section « Si ça coince sur Mac » en fin de fichier dit où regarder.

### Comment tu parles

- Écris dans la langue de la personne (en français par défaut), en phrases simples, sans jargon. Ne lui montre pas les noms de scripts : décris ce que tu fais (« j'installe l'outil du coffre », pas « je lance install-bw.mjs »).
- Tiens une liste des étapes à jour, pour qu'elle sache où on en est.
- Pose les questions dans le chat, numérotées, et attends la réponse avant de continuer.
- **Aucune clé ne passe par le chat.** Les secrets se saisissent dans des fenêtres dédiées que tu ouvres ; tu ne les vois jamais, tu ne les affiches jamais (pas d'`echo`, pas de `cat .env`). Si la personne colle une clé dans le chat malgré tout, dis-lui de la supprimer chez ElevenLabs et d'en créer une autre : elle est maintenant dans l'historique de la conversation.
- Avant chaque fenêtre, préviens : ce qu'elle va demander, qu'elle peut s'ouvrir derrière la fenêtre de Claude (regarder dans la barre des tâches sur PC, dans le Dock sur Mac), et que rien de ce qu'on y tape ne t'est transmis.
- Sur Mac, macOS va poser plusieurs questions d'autorisation au nom de « HyperMic » (micro, son du système, pilotage du navigateur). Annonce chacune avant qu'elle n'apparaisse et dis de répondre « Autoriser ».

### Raccourcis utilisés plus bas

Le plugin Hypervibe porte les outils du coffre. Une fois installé (étape 1), retrouve son dossier et garde-le dans une variable pour la session :

```bash
VAULT=$(find "$HOME/.claude/plugins" -path "*hypervibe/scripts/vault/vault.mjs" 2>/dev/null | head -1)
LAUNCH="$(dirname "$VAULT")/launch.mjs"
echo "$VAULT"
```

`VAULT` lit le coffre (`status`, `account`, `get <item> <champ>`) ; `LAUNCH` ouvre les fenêtres (`login`, `unlock`, `add`). Codes de sortie de `vault.mjs get` : 0 lu, 2 coffre verrouillé, 3 session expirée, 4 item absent, 5 champ absent.

---

## Étape 0 : dézipper le projet

Le code est dans le zip glissé avec ce fichier (`HyperMic-windows.zip` ou `HyperMic-mac.zip`). Si seul le zip a été glissé et que tu lis ce fichier après l'avoir ouvert ailleurs (un dossier temporaire, par exemple), installe quand même à l'endroit choisi ci-dessous, depuis le zip. S'il n'y en a pas, télécharge celui du système depuis https://github.com/flavien-ia/hypermic/releases/latest (avec `curl -L`). Son chemin figure dans le message ; sinon, cherche `HyperMic*.zip` dans Téléchargements, sur le Bureau et dans le dossier courant, et demande s'il reste introuvable.

1. Choisis où installer :
   - **Mac** : `~/HyperMic`. Pas dans `~/Documents` ni sur le Bureau (souvent synchronisés par iCloud), ni dans Dropbox.
   - **Windows** : `C:\DEV\hypermic` si `C:\DEV` existe, sinon `C:\Users\<nom>\HyperMic`. Jamais dans `AppData` (Claude Desktop y redirige les écritures), ni dans un dossier synchronisé (Dropbox, OneDrive, Google Drive).

   Dis à la personne où tu l'installes.
2. Si ce dossier existe déjà, ne l'écrase pas : demande d'abord (c'est peut-être une installation précédente, avec son `config.json` et son `.env` à garder).
3. Dézippe : le zip s'ouvre sur un dossier `HyperMic`.
   ```bash
   cd "<dossier parent>" && tar -xf "<chemin du zip>"
   ```
4. Travaille ensuite depuis ce dossier (`cd` dedans) pour toutes les commandes qui suivent. Ce fichier y est aussi, sous le nom `INSTALL.md`.

## Étape 1 : préparer la machine

**Mac**

1. **Version de macOS** : `sw_vers -productVersion` doit donner 14.2 ou plus (Sonoma, Sequoia ou plus récent) : c'est la version qui permet de capter le son des autres participants. En dessous, arrête-toi et explique pourquoi (mise à jour de macOS nécessaire).
2. **Outils de développement d'Apple** (pour construire la petite application) : `xcode-select -p`. S'ils manquent : `xcode-select --install`. Une fenêtre d'Apple s'ouvre : dire de cliquer sur « Installer », d'accepter la licence, et d'attendre la fin (5 à 15 minutes). Vérifie ensuite que `xcrun --find swiftc` répond.
3. **Node.js** (pour les outils du coffre) : `node --version`. S'il manque : `brew install node` si `brew` existe ; sinon ouvre https://nodejs.org/fr/download (`open https://nodejs.org/fr/download`) et guide la personne : télécharger l'installeur macOS (.pkg), le double-cliquer, suivre les écrans (son mot de passe de session lui sera demandé, c'est normal, et tu ne le vois pas). Puis rouvre un terminal ou ajoute `/usr/local/bin` au `PATH` de la session.
4. **uv** (qui installe Python et les dépendances) : `uv --version`. S'il manque : `curl -LsSf https://astral.sh/uv/install.sh | sh`, puis ajoute `"$HOME/.local/bin"` au `PATH` de la session.

**Windows**

1. **Windows 10 ou 11.**
2. **Node.js** : `node --version`. S'il manque : `winget install --id OpenJS.NodeJS.LTS -e --accept-source-agreements --accept-package-agreements`, puis ajoute `"/c/Program Files/nodejs"` au `PATH` de la session.
3. **uv** : `uv --version`. S'il manque : `winget install --id astral-sh.uv -e --accept-source-agreements --accept-package-agreements`, puis ajoute `"$HOME/.local/bin"` au `PATH` de la session.

**Dans les deux cas : le plugin Hypervibe.** Cherche `vault.mjs` avec la commande des raccourcis. S'il est introuvable, installe le plugin :

```bash
claude plugin marketplace add flavien-ia/hypervibe-harness
claude plugin install hypervibe@hypervibe-harness
```

Si la commande `claude` n'est pas disponible dans ton terminal, demande à la personne de taper elle-même dans la zone de message `/plugin marketplace add flavien-ia/hypervibe-harness`, puis `/plugin install hypervibe@hypervibe-harness`. Ensuite, elle tape `/reload-plugins` ou ouvre une nouvelle conversation, et tu reprends à l'étape 2. Explique-lui en une phrase que ce plugin apporte le coffre-fort à clés et quelques garde-fous (il demande par exemple confirmation avant toute publication de code).

## Étape 2 : installer et tester le coffre Bitwarden

Le coffre garde la clé ElevenLabs chiffrée. Explique d'abord à la personne, en trois phrases : c'est un coffre-fort en ligne gratuit (Bitwarden, hébergé en Europe) ; il s'ouvre avec un **mot de passe maître** qu'elle seule connaît ; une fois ouvert, il le reste 12 heures puis se referme tout seul.

1. **Suis la skill `hypervibe:_add-keyring`** (invoque-la ; si tu ne peux pas, lis son `SKILL.md` dans le dossier du plugin, `skills/_add-keyring/`, et suis-le à la lettre). Elle installe l'outil Bitwarden, demande si la personne a déjà un compte, ouvre la page d'inscription sinon, puis ouvre la fenêtre de connexion et celle de déverrouillage (sur Mac, ce sont des fenêtres du Terminal). Insiste sur deux points au moment de l'inscription :
   - le mot de passe maître ne se récupère pas : s'il est perdu, le coffre est perdu. Le noter sur papier, rangé chez soi ;
   - la double authentification (application type Google Authenticator) est recommandée.
2. **Test du coffre** : `node "$VAULT" status` doit répondre `unlocked`, et `node "$VAULT" account` doit montrer `"signedIn": true` avec son adresse. Le test complet (écrire une clé puis la relire) se fait à l'étape 3 avec la vraie clé.
3. Si une fenêtre échoue trois fois (mauvais mot de passe), ne la rouvre pas d'office : demande d'abord. Code de sortie 8 : pas d'internet, rien n'a été refusé.

## Étape 3 : la clé ElevenLabs

ElevenLabs est le service qui transforme l'audio en texte et reconnaît qui parle.

1. **Explique ce que ça coûte**, sans inventer de chiffre : la transcription se paie à l'heure d'audio, environ 0,20 $ de l'heure à la date d'écriture de ce fichier, plus 20 % pour le vocabulaire. L'offre gratuite peut suffire pour un essai, mais un usage quotidien demande un abonnement : lui conseiller de regarder https://elevenlabs.io/pricing.
2. **Guide la création de la clé**, une instruction à la fois, en attendant qu'elle confirme chaque point :
   1. créer un compte sur https://elevenlabs.io (ou se connecter) ;
   2. ouvrir la page des clés : https://elevenlabs.io/app/settings/api-keys (sinon, en bas à gauche : son profil, puis « API Keys », ou le menu « Developers ») ;
   3. cliquer sur « Create API Key », la nommer `HyperMic` ;
   4. dans les permissions, si l'écran en propose : activer « Speech to Text » (obligatoire), « Text to Speech » et la lecture des voix (« Voices », lecture) qui servent au test de l'étape 5 ; ou ne rien restreindre ;
   5. copier la clé : elle ne s'affiche qu'une fois. **Ne pas la coller dans le chat.**
3. **Ouvre la fenêtre qui range la clé au coffre** (prévenir d'abord : une fenêtre va demander la clé, saisie masquée) :
   ```bash
   node "$LAUNCH" add --name ELEVENLABS --service ElevenLabs --fields "api_key:secret"
   ```
4. **Vérifie qu'elle se relit**, sans l'afficher :
   ```bash
   node "$VAULT" get ELEVENLABS api_key > /dev/null; echo "code:$?"
   ```
   `code:0` : le coffre marche de bout en bout (écriture puis lecture). Dis-le à la personne. Code 2 ou 3 : coffre refermé, ouvre la fenêtre `node "$LAUNCH" unlock` puis relis. Code 4 : la fenêtre a été fermée sans enregistrer, rouvre-la après avoir demandé.

## Étape 4 : les réglages

Pose ces questions dans le chat, numérotées, en une fois :

1. **Ton prénom ?** C'est le nom donné à ta voix dans les transcriptions.
2. **Où ranger les transcriptions ?** Propose `Documents/HyperMic` par défaut ; si elle a Dropbox, iCloud Drive, OneDrive ou Google Drive, propose un dossier dedans (pratique pour les relire du téléphone, et pour la boîte de dépôt `A transcrire` décrite dans `CLAUDE.md`).
3. **Des mots que la transcription doit bien écrire ?** Son nom complet, le nom de sa société, de ses produits, de ses clients réguliers, le jargon de son métier. Une liste, même courte. Facultatif.

Puis écris `config.json` à la racine du projet (il est propre à la machine et n'est pas versionné). Chemin complet du dossier, `~` accepté :

```json
{
  "nom": "Prénom",
  "dossier": "~/Documents/HyperMic",
  "vocabulaire": ["Prénom Nom", "Sa société"]
}
```

Termes du vocabulaire : 50 caractères et 5 mots au plus chacun, sans `< > { } [ ] \`.

**Puis une question à part, facultative : le classement par Claude Code.** Regarde d'abord si Claude Code existe en ligne de commande : `command -v claude || ls ~/.local/bin/claude*`. S'il n'y est pas (seule l'application de bureau est installée), ne pose pas la question : dis-lui en une phrase que la page Mes visios la lui posera le jour où Claude Code sera installé en ligne de commande. Sinon, explique-lui, puis demande « Tu veux l'activer ? » :

- **À quoi ça sert** : HyperMic propose tout seul le projet de chaque nouvelle visio d'après ses choix passés (même réunion à l'agenda, mêmes participants). Quand il ne devine pas (un appel WhatsApp, un enregistrement du téléphone, une première visio avec quelqu'un), il peut demander à Claude Code de choisir parmi ses projets, d'après le début de la conversation. La proposition reste à confirmer d'un clic, comme les autres.
- **Ce que ça implique** : le titre, les participants et le début de la transcription (environ deux pages) partent chez Anthropic, par son compte Claude ; chaque classement consomme un peu de son abonnement (petit modèle, quelques milliers de jetons, bien moins qu'un message dans Claude Code). Rien n'est installé en plus, et elle peut l'arrêter à tout moment depuis la page Mes visios.

Ajoute sa réponse à `config.json` : `"classement_claude": true` ou `false`. Sans réponse, la page Mes visios lui reposera la question.

## Étape 5 : installer, tester, lancer

1. **Dépendances** : `uv sync` à la racine du projet. Il installe Python si besoin et crée `.venv`. Vérifie que `.venv/bin/python` (Mac) ou `.venv/Scripts/pythonw.exe` (Windows) existe.
2. **Copie de la clé pour l'outil** : `node scripts/secrets.mjs`. L'outil démarre seul à l'ouverture de session, coffre souvent fermé : il lit donc une copie de la clé dans `.env` (non versionné). Code 2 ou 3 : ouvre la fenêtre de déverrouillage puis relance. Le message « sans agenda » est normal (voir plus bas).
3. **Essai de la transcription** : explique qu'on fabrique un faux appel de trois voix avec la synthèse vocale d'ElevenLabs, qu'on le transcrit par la vraie chaîne, et que ça coûte quelques centimes. Sur Mac, remplace `$TEMP` par `$TMPDIR`.
   ```bash
   uv run python scripts/essai_transcription.py "$TEMP/hypermic-essai"
   ```
   Lis le fichier `.md` produit dans ce dossier et montre-lui un extrait : les voix doivent être séparées et son prénom attribué à la voix du micro. Une erreur 401 : la clé est mauvaise ou manque de permissions (retour à l'étape 3). Une erreur de quota ou de paiement : le compte ElevenLabs n'a pas assez de crédit. Efface le dossier d'essai ensuite.

**Mac, la suite**

4. **Construire l'application** : `bash mac/installer.sh --construire`. Elle compile `mac/main.swift` et crée `mac/build/HyperMic.app`. Une erreur de compilation : lis-la, corrige `main.swift`, recommence (voir « Si ça coince sur Mac »).
5. **Essayer les briques une par une, sous l'identité de l'application.** Lancé depuis ton terminal, l'essai demanderait les autorisations pour le terminal et non pour HyperMic : il passe donc par `open`, et sa sortie va dans `~/.hypermic/essai.txt`.
   ```bash
   APP="$PWD/mac/build/HyperMic.app"
   open -W -n "$APP" --args essai processus; cat ~/.hypermic/essai.txt
   ```
   Puis, dans l'ordre, en annonçant chaque fois ce qui va se passer :
   - `essai capture` : macOS demande l'accès au **micro**, puis à l'**enregistrement audio du système** (« Autoriser »). Le Mac prononce une phrase pendant 8 s. Attendu dans `essai.txt` : deux pistes de même durée, et de la parole sur « systeme ». Si macOS n'a rien demandé et que « systeme » est muet : Réglages Système, Confidentialité et sécurité, « Enregistrement de l'écran et de l'audio du système » (ou « Audio du système »), activer HyperMic.
   - `essai alerte` : une petite fenêtre apparaît en haut à droite ; elle clique un bouton, la réponse est écrite dans `essai.txt`.
   - `essai onglets` (avec un onglet ouvert dans Chrome ou Safari) : macOS demande d'autoriser HyperMic à **contrôler le navigateur** (« Autoriser »). Attendu : la liste des titres d'onglets.
6. **Lancement automatique** : `bash mac/installer.sh`. Il reconstruit l'application, pose un LaunchAgent (`~/Library/LaunchAgents/fr.hypermic.plist` : lancé à l'ouverture de session, relancé s'il s'arrête sur une erreur, pas après « Quitter ») et le démarre. ⚠️ La reconstruction change la signature de l'application : si macOS redemande les autorisations, dire « Autoriser » à nouveau. Pour relancer plus tard : `launchctl kickstart -k gui/$(id -u)/fr.hypermic`. **Ne lance jamais l'outil autrement** (Python direct) : il n'aurait pas les autorisations et mourrait avec Claude.
7. **Vérifie** : `launchctl print gui/$(id -u)/fr.hypermic | grep state` doit dire `running`, et le fichier `journal.txt` du dossier choisi doit contenir une ligne de démarrage. Demande-lui si elle voit un rond gris dans la barre des menus, en haut à droite. Sinon, lis `~/.hypermic/hypermic.log` et `~/.hypermic/lanceur.log`.

**Windows, la suite**

4. **Lancement automatique** :
   ```bash
   powershell -ExecutionPolicy Bypass -File windows/installer.ps1
   ```
   Il pose deux tâches planifiées (au démarrage de la session, et une veille qui relance l'outil toutes les 10 minutes s'il s'est arrêté), un raccourci sur le bureau, lance l'outil et épingle son icône près de l'horloge. **Ne lance jamais l'outil autrement** (`pythonw` direct, `Start-Process`) : il mourrait avec Claude. Pour le relancer : `Start-ScheduledTask HyperMic`.
5. **Vérifie** : `Get-ScheduledTask HyperMic, HyperMic-veille` (deux tâches, état `Running` ou `Ready`), et le fichier `journal.txt` dans le dossier choisi doit contenir une ligne de démarrage. Demande-lui si elle voit l'icône ronde grise près de l'horloge. Si elle est dans la flèche des icônes cachées, relance l'installeur.

**Dans les deux cas : premier vrai test.** Propose-lui de lancer une courte visio avec quelqu'un (ou un appel WhatsApp), de parler une minute, de raccrocher, puis d'attendre une à deux minutes. La transcription doit apparaître dans son dossier. Un test seul dans une visio vide est jeté exprès (voir « Confirmation d'entrée dans la réunion » dans `CLAUDE.md`) : il faut un interlocuteur, ou parler plus d'une minute. Si rien n'arrive, lis `journal.txt` : il dit ce que l'outil a vu et décidé.

## Étape 6 : noter ce qui est propre à cette machine, et faire le point

1. **Ne modifie pas `CLAUDE.md`** : il décrit l'outil, le même pour tout le monde, et une mise à jour le remplacerait. Écris plutôt `CLAUDE.local.md` à la racine du projet (ignoré par git, lu lui aussi par Claude Code) : le système (Mac ou Windows), le prénom, le dossier des transcriptions (celui de `config.json`), le dossier du projet, et ce qui s'est passé pendant l'installation. Si tu as corrigé du code, note-y précisément quoi et pourquoi, et dis à la personne de transmettre ces corrections à celui qui lui a donné l'outil : elles doivent rejoindre la version commune, sinon la prochaine mise à jour les effacera.
2. **Dis-lui l'essentiel**, en quelques lignes :
   - l'icône (près de l'horloge sur PC, dans la barre des menus sur Mac) : grise en veille, arc-en-ciel qui tourne pendant un enregistrement, orange pendant la transcription ; son menu permet d'enregistrer à la main, d'arrêter, d'annuler ;
   - **prévenir les gens** : l'enregistrement est automatique, et c'est à elle de dire à ses interlocuteurs qu'elle enregistre. Une fenêtre le lui rappelle au début de chaque enregistrement, avec un bouton « Ne pas enregistrer » ;
   - **pour parcourir ses visios** : « Mes visios » dans le menu de l'icône ouvre une page dans son navigateur (par mois ou par projet, recherche, écoute, choix du projet de chaque visio) ;
   - **le projet de chaque visio** : l'outil le propose d'après ses choix passés (et par Claude Code si elle l'a activé), marqué « proposé » jusqu'à ce qu'elle le confirme dans Mes visios ;
   - **pour un compte rendu** : taper `/hypermic` dans Claude Code (le compte rendu d'une visio, le point sur un projet, ou le bilan d'un mois), trier ses visios en attente, ou en partager une. Chaque skill a sa fiche dans « Mes visios », icône livre en haut de la colonne. Ces skills sont installées dans Claude Code au premier démarrage de l'outil ;
   - **les mises à jour sont automatiques** : l'outil regarde toutes les 6 heures s'il existe une nouvelle version, la télécharge, et l'installe dès qu'il est libre (aucun enregistrement ni transcription en cours) ; il se relance alors seul, en quelques secondes, et le dit par une notification. Le menu de l'icône affiche la version et permet de chercher tout de suite. Pour les couper : `"mises_a_jour": false` dans `config.json` ;
   - si elle change de clé ElevenLabs : la ranger au coffre de la même façon, puis `node scripts/secrets.mjs` ;
   - pour désinstaller : sur Mac `bash mac/installer.sh --desinstaller`, sur PC `Unregister-ScheduledTask HyperMic, HyperMic-veille`, puis supprimer le dossier du projet.
3. **Son agenda n'est pas encore branché**, et l'outil marche sans : les titres viennent alors du nom de l'application (« Zoom », « Meet ») au lieu du titre de la réunion, et la question « tu veux enregistrer cette réunion ? » ne part que des visios ouvertes. **Propose-lui de le brancher** : dans « Mes visios », l'icône calendrier en haut de la colonne, puis coller l'adresse de son agenda au format iCal (Google Agenda : Paramètres, son agenda, « Adresse secrète au format iCal » ; Outlook et iCloud : la page l'explique). Une minute, sans compte à connecter ; l'adresse reste dans le coffre du système.

---

## Si ça coince sur Mac

L'architecture est décrite dans `CLAUDE.md`, section « Version Mac ». En bref : `mac/main.swift` est l'exécutable de `HyperMic.app` (lanceur du Python, liste des programmes audio par Core Audio, capture du micro et du son système, petites fenêtres) ; `hypermic/mac/` est le code Python propre au Mac.

- **Erreur de compilation Swift** : `main.swift` a été écrit sans compilateur sous la main. Corrige ce que `swiftc` signale (une API renommée, un type à convertir), sans changer ce que fait le programme. Les API de capture du son système sont celles de macOS 14.2 : `CATapDescription`, `AudioHardwareCreateProcessTap`, `AudioHardwareCreateAggregateDevice`.
- **`essai processus` vide pendant une visio** : la liste de Core Audio (`kAudioHardwarePropertyProcessObjectList`) ne voit rien ; lancer l'exécutable à la main (`"$APP/Contents/MacOS/HyperMic" processus`) pendant que le micro est pris pour comparer.
- **Piste « systeme » muette** : autorisation « audio du système » refusée ou absente (Réglages Système, Confidentialité et sécurité), ou erreur affichée dans `essai.txt` (lignes « Capture : »).
- **Aucune demande d'autorisation, tout est refusé** : l'essai n'est pas passé par `open` (il faut `open -W -n "$APP" --args essai ...`), ou la signature a changé : `tccutil reset All fr.hypermic`, puis recommencer les essais.
- **Le rond n'apparaît pas dans la barre des menus** : `~/.hypermic/lanceur.log` (le lanceur) et `~/.hypermic/hypermic.log` (Python) disent pourquoi.
