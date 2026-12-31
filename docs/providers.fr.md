# Brancher chaque service

Ces étapes sont celles que l'assistant affiche ; cette page les réunit pour les lire avant de commencer.
Elle est écrite par `tools/provider_guide.py` : ne la modifie pas à la main.

## IA

### Programme installé sur cette machine

Ton abonnement Claude, ChatGPT, Grok, Copilot… par son outil en ligne de commande, ou OpenCode.

Durée : 5 minutes. Coût : Compris dans l'abonnement de l'outil. Il te faut : Un compte chez l'éditeur de l'outil, et l'abonnement qu'il demande.

- **Claude, installation directe** : Installe Claude Code. [Page d'installation](https://code.claude.com/docs/en/setup)

  ```
  curl -fsSL https://claude.ai/install.sh | bash
  ```

- **Claude, installation directe** : Dans un terminal, connecte-toi avec ton compte Claude.

  ```
  claude auth login
  ```

- **Codex, installation directe** : Installe Codex. [Documentation de Codex](https://learn.chatgpt.com/docs/codex/cli)

  ```
  npm install -g @openai/codex
  ```

- **Codex, installation directe** : Dans un terminal, connecte-toi avec ton compte ChatGPT.

  ```
  codex login
  ```

- **OpenCode, installation directe** : Installe OpenCode. [Documentation d'OpenCode](https://opencode.ai/docs/)

  ```
  curl -fsSL https://opencode.ai/v2/install | bash
  ```

- **OpenCode, installation directe** : Dans un terminal, lance OpenCode, tape /connect et choisis ton fournisseur.

  ```
  opencode
  ```

- **OpenCode** : Pour choisir le modèle, ajoute à la fin de la commande ci-dessous --model, puis son nom complet (fournisseur/modèle). [Choisir un modèle](https://opencode.ai/docs/models/)
- **Grok, installation directe** : Installe Grok. [Documentation de Grok](https://docs.grok.com/build/overview)

  ```
  curl -fsSL https://x.ai/cli/unified/install.sh | bash
  ```

- **Grok, installation directe** : Dans un terminal, connecte-toi avec ton compte.

  ```
  grok login
  ```

- **Antigravity, installation directe** : Installe Antigravity. [Documentation d'Antigravity](https://antigravity.google/docs/cli)

  ```
  curl -fsSL https://antigravity.google/cli/install.sh | bash
  ```

- **Antigravity, installation directe** : Dans un terminal, connecte-toi avec ton compte Google.

  ```
  agy login
  ```

- **GitHub Copilot, installation directe** : Installe Copilot (il lui faut Node.js 22 ou plus récent). [Page d'installation](https://docs.github.com/en/copilot/how-tos/copilot-cli/set-up-copilot-cli/install-copilot-cli)

  ```
  npm install -g @github/copilot
  ```

- **GitHub Copilot, installation directe** : Dans un terminal, connecte-toi avec ton compte GitHub.

  ```
  copilot login
  ```

- **Mistral Vibe, installation directe** : Installe Vibe. [Page d'installation](https://docs.mistral.ai/getting-started/quickstarts/vibe-code/install-cli)

  ```
  curl -LsSf https://mistral.ai/vibe/install.sh | bash
  ```

- **Mistral Vibe, installation directe** : Dans un terminal, lance Vibe : il propose de te connecter.

  ```
  vibe
  ```

- **Qwen Code, installation directe** : Installe Qwen Code. [Page d'installation](https://qwenlm.github.io/qwen-code-docs/en/users/quickstart/)

  ```
  npm install -g @qwen-code/qwen-code@latest
  ```

- **Qwen Code, installation directe** : Dans un terminal, lance Qwen Code et suis son menu de connexion.

  ```
  qwen
  ```

- **Claude, installation avec Docker** : Sur la machine qui fait tourner Docker, ajoute cette ligne au fichier .env du dossier du Dashboard (crée-le s'il n'existe pas). Pour plusieurs outils, garde une seule ligne et sépare les noms par un espace.

  ```
  AI_CLI=@anthropic-ai/claude-code
  ```

- **Codex, installation avec Docker** : Sur la machine qui fait tourner Docker, ajoute cette ligne au fichier .env du dossier du Dashboard (crée-le s'il n'existe pas). Pour plusieurs outils, garde une seule ligne et sépare les noms par un espace.

  ```
  AI_CLI=@openai/codex
  ```

- **OpenCode, installation avec Docker** : Sur la machine qui fait tourner Docker, ajoute cette ligne au fichier .env du dossier du Dashboard (crée-le s'il n'existe pas). Pour plusieurs outils, garde une seule ligne et sépare les noms par un espace.

  ```
  AI_CLI=@opencode/cli
  ```

- **Claude ou Codex ou OpenCode, installation avec Docker** : Dans ce dossier, reconstruis le conteneur avec l'outil dedans.

  ```
  docker compose up -d --build
  ```

- **Claude, installation avec Docker** : Connecte-toi dans le conteneur : une adresse s'affiche, ouvre-la et colle le code reçu.

  ```
  docker compose exec dashboard claude auth login
  ```

- **Codex, installation avec Docker** : Connecte-toi dans le conteneur : une adresse et un code s'affichent.

  ```
  docker compose exec dashboard codex login --device-auth
  ```

- **OpenCode, installation avec Docker** : Lance OpenCode dans le conteneur, tape /connect et choisis ton fournisseur.

  ```
  docker compose exec dashboard opencode
  ```

- **Grok ou Antigravity ou GitHub Copilot ou Mistral Vibe ou Qwen Code, installation avec Docker** : Cet outil ne s'ajoute pas au conteneur. Pour l'utiliser, installe le Dashboard sans Docker.

  ```
  ./install.sh
  ```

- **Autre commande** : Installe l'outil sur cette machine et connecte-toi dedans, comme son éditeur l'indique.
- **Autre commande** : Écris la commande ci-dessous : elle reçoit la demande sur son entrée standard et écrit sa réponse sur sa sortie standard.
- Appuie sur « Tester » : l'outil doit répondre en quelques secondes.

À savoir :

- Le Dashboard ne voit jamais ton mot de passe ni ton jeton : tu te connectes dans l'outil lui-même.
- L'usage compte dans les limites de ton abonnement.
- Si l'outil refuse une option, mets-le à jour : les options sont celles des versions de décembre 2026.

### Adresse d'un modèle

Un modèle chez toi (Ollama, LM Studio, llama.cpp) ou un service en ligne compatible OpenAI.

Durée : 5 à 15 minutes. Coût : Gratuit chez toi, à l'usage en ligne.

- **Ollama** : Installe Ollama, puis télécharge un modèle. [Télécharger Ollama](https://ollama.com/download)

  ```
  ollama pull qwen3:8b
  ```

- **LM Studio** : Dans LM Studio, télécharge un modèle, puis démarre le serveur dans l'onglet Developer. [Télécharger LM Studio](https://lmstudio.ai)
- **llama.cpp** : Démarre le serveur de llama.cpp avec ton modèle. [Page de llama.cpp](https://github.com/ggml-org/llama.cpp)

  ```
  llama-server -m modele.gguf --port 8080
  ```

- **Ollama ou LM Studio ou llama.cpp, installation avec Docker** : Le modèle est sur la même machine que Docker : garde host.docker.internal dans l'adresse, et règle le modèle pour qu'il écoute sur toutes les interfaces (pour Ollama : OLLAMA_HOST=0.0.0.0).
- **OpenAI** : Crée une clé, copie-la, puis ajoute du crédit au compte. [Clés OpenAI](https://platform.openai.com/api-keys)
- **Mistral** : Choisis une offre, crée une clé et copie-la. [Clés Mistral](https://console.mistral.ai/api-keys)
- **OpenRouter** : Crée une clé et copie-la. [Clés OpenRouter](https://openrouter.ai/keys)
- **OpenAI ou Mistral ou OpenRouter** : Écris le nom exact du modèle à utiliser.
- **Autre adresse** : Colle l'adresse du service : elle se termine en général par /v1.
- Appuie sur « Tester ».

À savoir :

- Un petit modèle local peut se tromper dans son résumé.

### Clé API Claude

Claude payé à l'usage, sans programme à installer.

Durée : 5 minutes. Coût : À l'usage, avec du crédit prépayé. Il te faut : Un compte Claude Console et un moyen de paiement.

- Crée un compte dans la console, puis ajoute du crédit dans « Billing ». [Crédit de la console](https://platform.claude.com/settings/billing)
- Dans « API keys », crée une clé et copie-la : elle ne s'affiche qu'une fois. [Clés de la console](https://platform.claude.com/settings/keys)
- Colle la clé ci-dessous, puis appuie sur « Tester ».

À savoir :

- C'est un compte à part : un abonnement Claude ne paie pas l'usage d'une clé.

## Agenda

### Lien d'agenda

Le lien secret de Google Agenda, d'Outlook ou de tout agenda au format iCal. Lecture seule.

Durée : 2 minutes. Coût : Gratuit.

- **Google Agenda** : Sur un ordinateur, ouvre les paramètres de Google Agenda. [Paramètres de Google Agenda](https://calendar.google.com/calendar/u/0/r/settings)
- **Google Agenda** : Dans « Paramètres de mes agendas », choisis l'agenda, puis « Intégrer l'agenda ».
- **Google Agenda** : Copie « Adresse secrète au format iCal ».
- **Outlook.com** : Sur Outlook.com, ouvre Paramètres, Calendrier, puis « Calendriers partagés ». [Calendriers partagés d'Outlook](https://outlook.live.com/calendar/0/options/calendar/SharedCalendars)
- **Outlook.com** : Sous « Publier un calendrier », choisis l'agenda et le niveau de détail, puis « Publier ».
- **Outlook.com** : Copie le lien ICS, pas le lien HTML.
- **Autre** : Copie le lien iCal (.ics ou webcal) que donne ton service.
- Colle le lien ci-dessous, puis appuie sur « Tester ».

À savoir :

- Lecture seule, un lien par agenda.
- Un changement peut mettre quelques heures à arriver : c'est le service qui décide.
- Ce lien donne accès à l'agenda : ne le partage avec personne.

### iCloud, Nextcloud ou CalDAV

Tous les agendas d'un compte iCloud, Nextcloud, Fastmail ou d'un serveur CalDAV.

Durée : 3 minutes. Coût : Gratuit.

- **iCloud** : Connecte-toi à ton compte Apple. L'identification à deux facteurs doit être active. [Compte Apple](https://account.apple.com)
- **iCloud** : Dans « Connexion et sécurité », ouvre « Mots de passe pour applications ».
- **iCloud** : Génère un mot de passe nommé Dashboard et copie-le.
- **Nextcloud** : Dans Nextcloud, ouvre Paramètres, Sécurité, puis crée un mot de passe d'application.
- **Nextcloud** : Remplace « mon-serveur » par le nom de ton Nextcloud dans l'adresse.
- **Fastmail** : Dans Fastmail, ouvre Settings, Privacy & Security, et crée un mot de passe pour application avec l'accès aux calendriers.
- **Autre** : Trouve l'adresse CalDAV de ton service et, s'il en propose, crée un mot de passe d'application.
- Remplis les champs, puis appuie sur « Tester ».

À savoir :

- Changer le mot de passe du compte Apple supprime ses mots de passe pour applications.

### Compte Google

Tous tes agendas Google d'un coup, à jour en quelques minutes. Demande une application Google.

Durée : 10 minutes. Coût : Gratuit. Il te faut : Un compte Google personnel.

- Ouvre la page « Personal mode » de Google Cloud avec le compte dont tu veux lire les agendas. Ce mode évite la validation de Google et l'expiration au bout de 7 jours. [Créer l'application Google](https://console.cloud.google.com/auth/overview/personal)
- Laisse Google créer un nouveau projet, ou choisis un projet déjà en « Personal mode ».
- Dans « Application type », choisis « Desktop app ».
- Ne coche pas la case de l'agent IA, accepte les conditions, puis « Continue ».
- Copie « Client ID » et « Client secret » dans les champs ci-dessous : le secret ne s'affiche qu'une fois.
- Vérifie en haut de la page que ce même projet est choisi, puis appuie sur « Activer ». [Activer Google Calendar API](https://console.cloud.google.com/apis/library/calendar-json.googleapis.com)
- Reviens ici, appuie sur « Enregistrer », puis sur « Autoriser », et accepte l'accès en lecture à tes agendas.

À savoir :

- Pour un seul agenda, « Lien d'agenda » suffit et prend 2 minutes.
- Seul le compte Google qui a créé l'application peut s'en servir : chacun crée la sienne.

### Jours fériés et vacances scolaires

Les jours fériés de ton pays, et les vacances scolaires de ta zone en France. Sans compte.

Durée : 1 minute. Coût : Gratuit.

- Choisis ton pays et, en France, ta zone scolaire.
- Appuie sur « Tester ».

À savoir :

- Les jours fériés propres à une région ne sont pas donnés.

## Mails

### Boîte mail

Les mails non lus de Gmail, iCloud, Yahoo, Orange… ou de toute boîte IMAP. Rien n'est marqué comme lu.

Durée : 3 minutes. Coût : Gratuit.

- **Gmail** : Active la validation en deux étapes de ton compte Google, si ce n'est pas fait. [Validation en deux étapes](https://myaccount.google.com/signinoptions/twosv)
- **Gmail** : Crée un mot de passe d'application nommé Dashboard et copie ses 16 lettres. [Mots de passe d'application Google](https://myaccount.google.com/apppasswords)
- **iCloud** : Connecte-toi à ton compte Apple. L'identification à deux facteurs doit être active. [Compte Apple](https://account.apple.com)
- **iCloud** : Dans « Connexion et sécurité », « Mots de passe pour applications », génère un mot de passe nommé Dashboard et copie-le.
- **Yahoo** : Ouvre la page de sécurité de ton compte Yahoo. Sous « Connexions externes », crée un mot de passe d'application nommé Dashboard et copie-le. [Aide de Yahoo](https://fr.aide.yahoo.com/kb/SLN15241.html)
- **Orange** : Sur le site de ta messagerie Orange, ouvre les paramètres, « Tous les paramètres », puis « Sécurité », et autorise l'accès POP/IMAP. Si Orange te donne un mot de passe pour les logiciels, c'est lui qu'il faut écrire ici.
- **Infomaniak** : Dans Infomaniak Mail, ouvre le menu à côté de ton adresse, puis ses réglages, et ajoute un appareil nommé Dashboard. Copie son mot de passe : il ne s'affiche qu'une fois. [Aide d'Infomaniak](https://www.infomaniak.com/fr/support/faq/711/gerer-les-appareils-mots-de-passe-depuis-mail-infomaniak)
- **Free ou SFR ou La Poste ou Bouygues Telecom ou OVHcloud** : Utilise l'adresse et le mot de passe de ta boîte mail.
- **Autre** : Cherche le serveur IMAP dans l'aide de ton service. Si ton compte a une double authentification, crée un mot de passe d'application.
- Remplis les champs, puis appuie sur « Tester ».

À savoir :

- Outlook.com et Hotmail ne marchent pas : Microsoft refuse ce type de connexion.
- Changer le mot de passe d'un compte Google ou Apple supprime ses mots de passe d'application.

## Banque

### Bankin'

Tes soldes et tes opérations, lus dans les mails que Bankin' t'envoie. Aucun accès à ta banque.

Durée : 5 minutes. Coût : Gratuit, avec un compte Bankin'. Il te faut : Tes banques déjà reliées dans l'application Bankin'.

- Dans l'application Bankin', ouvre Mon Profil, Notifications, puis « Notifications quotidiennes ». [Aide de Bankin' : notifications quotidiennes](https://support.bankin.com/hc/fr/articles/20570860948241)
- Choisis les comptes à inclure et coche le canal « Email » : ce mail donne les soldes chaque matin.
- Reviens à Mon Profil, « Notifications & Alertes », « Alertes de transaction », et active « Email » : ces mails donnent les opérations. [Aide de Bankin' : alertes de transaction](https://support.bankin.com/hc/fr/articles/20570553980945)
- Dans « Boîte mail », prends celle qui reçoit ces messages.
- **Gmail** : Pour Gmail, crée un mot de passe d'application (la validation en deux étapes doit être active). [Mots de passe d'application Google](https://myaccount.google.com/apppasswords)
- Attends le premier mail, demain matin au plus tard, puis appuie sur « Tester ».

À savoir :

- Les soldes datent du dernier mail quotidien.
- L'historique commence quand tu actives les mails : Bankin' ne renvoie pas les anciens.
- Si Bankin' change la forme de ses mails, la lecture peut s'arrêter jusqu'à une mise à jour.

### Fichier de ma banque

Les opérations d'un export OFX ou CSV, que presque toutes les banques proposent. Marche partout, à la main.

Durée : 3 minutes. Coût : Gratuit.

- Sur le site de ta banque, ouvre le compte puis cherche « Télécharger » ou « Exporter les opérations ».
- Choisis le format OFX s'il existe (parfois nommé Money), sinon CSV, et la période voulue.
- Choisis le fichier ci-dessous, puis appuie sur « Tester ».

À savoir :

- Rien ne se met à jour tout seul : importe un nouveau fichier quand tu veux.

## Patrimoine

### Mes documents

Ton patrimoine à partir de tes documents : relevés, offre de prêt, estimation. Ou écrit à la main.

Durée : 5 minutes. Coût : Gratuit. Il te faut : Un relevé, une offre de prêt ou un tableau d'amortissement.

- Importe un document ou écris une première fiche : ton écran « Patrimoine » la compte aussitôt. Tes fiches prennent la place des montants du même genre écrits dans les réglages de cet écran.

À savoir :

- Les montants sont ceux du jour du document : importe le suivant pour les mettre à jour.
- Le Dashboard additionne et calcule ton échéancier. Il ne conseille aucun placement.
- Tes documents restent sur cette machine. Seule l'IA que tu choisis les lit, au moment où tu les importes.
- Débrancher cette rubrique efface ses fiches et ses documents.

## Météo

### Open-Meteo

La météo d'une ville, avec le modèle de Météo-France ou d'un autre service météo. Sans compte ni clé.

Durée : 1 minute. Coût : Gratuit pour un usage personnel.

- Écris ta ville, puis appuie sur « Tester ».

### MET Norway (yr.no)

La météo d'une ville sur neuf jours, par le service météo norvégien. Sans compte ni clé.

Durée : 1 minute. Coût : Gratuit.

- Écris ta ville, puis appuie sur « Tester ».

À savoir :

- Donne la quantité de pluie, pas le risque de pluie.

### OpenWeather

La météo d'une ville sur cinq jours, avec la clé gratuite d'un compte OpenWeather.

Durée : 5 minutes, puis jusqu'à 2 heures d'attente. Coût : Gratuit. Il te faut : Un compte OpenWeather.

- Crée un compte gratuit et confirme ton adresse mail. [Créer un compte](https://home.openweathermap.org/users/sign_up)
- Copie la clé affichée dans « API keys ». [Mes clés](https://home.openweathermap.org/api_keys)
- Une clé neuve peut mettre deux heures à marcher : d'ici là, le test répond « accès refusé ».
- Écris ta ville et ta clé, puis appuie sur « Tester ».

À savoir :

- Cinq jours de prévisions, une toutes les trois heures.

## Actu

### Journaux et sites

Plus de 70 journaux au choix, par rubrique, et n'importe quel site qui a un flux RSS.

Durée : 1 minute. Coût : Gratuit.

- Coche tes journaux, rubrique par rubrique.
- Pour un autre site, cherche « RSS » sur sa page et colle l'adresse du flux dans « Autres flux ».
- Appuie sur « Tester ».

### Google Actualités

Les rubriques de Google Actualités, et une liste par sujet qui t'intéresse. Sans compte.

Durée : 1 minute. Coût : Gratuit.

- Coche tes rubriques.
- Écris un sujet par ligne : une ville, un club, un métier… Chaque sujet a sa liste.
- Appuie sur « Tester ».

À savoir :

- Google ne donne pas les photos des articles.
- Les liens passent par Google avant d'arriver au journal.

### FreshRSS ou Miniflux

Les articles du lecteur de flux que tu héberges déjà, avec tes catégories.

Durée : 3 minutes. Coût : Gratuit. Il te faut : Un lecteur de flux que cette machine peut joindre.

- **FreshRSS** : Dans FreshRSS, ouvre les réglages d'administration, « Authentification », et active l'accès par l'API. [Aide de FreshRSS](https://freshrss.github.io/FreshRSS/en/users/06_Mobile_access.html)
- **FreshRSS** : Dans ton profil FreshRSS, choisis un mot de passe d'API. L'adresse de l'API est affichée sous ce champ : elle finit par /api/greader.php.
- **Miniflux** : Dans Miniflux, ouvre « Settings », « API Keys », puis « Create a new API key ». Copie la clé : elle ne s'affiche qu'une fois. [Aide de Miniflux](https://miniflux.app/docs/api.html)
- **Autre (API Google Reader)** : Pour un autre lecteur qui parle l'API de Google Reader, cherche son adresse dans son aide.
- Remplis les champs, puis appuie sur « Tester ».

### Mastodon

Les articles les plus partagés sur un serveur Mastodon, et les messages des hashtags que tu suis. Sans compte.

Durée : 1 minute. Coût : Gratuit.

- Garde le serveur proposé, ou écris celui que tu connais.
- Écris les hashtags à suivre, un par ligne, si tu en veux.
- Appuie sur « Tester ».

À savoir :

- Certains serveurs ne montrent rien sans compte : essaies-en un autre.

### Hacker News

La première page du site d'actualité des développeurs, en anglais. Sans compte.

Durée : 1 minute. Coût : Gratuit.

- Rien à préparer : appuie sur « Tester ».

## Musique

### Spotify

Tes dernières écoutes, tes préférés, tes playlists et une télécommande. Demande un compte Premium.

Durée : 5 minutes. Coût : Compris dans Spotify Premium. Il te faut : Un compte Spotify Premium.

- Ouvre le tableau de bord des développeurs de Spotify avec ton compte et appuie sur « Create app ». [Créer l'application Spotify](https://developer.spotify.com/dashboard)
- Donne un nom et une description, par exemple « Mon tableau ». Le nom ne doit pas contenir « Spotify ».
- Dans « Redirect URIs », colle cette adresse telle quelle : Spotify refuse « localhost ».

  ```
  http://127.0.0.1:8787/oauth/callback
  ```

- Accepte les conditions, puis appuie sur « Save ».
- Copie le « Client ID » de l'application dans le champ ci-dessous. Le « Client secret » ne sert pas.
- Si le compte à lire n'est pas celui qui a créé l'application, ajoute-le dans son onglet « User Management » (5 personnes au plus).
- Reviens ici, appuie sur « Enregistrer », puis sur « Autoriser », et accepte l'accès à tes écoutes et à la lecture sur tes appareils.

À savoir :

- Spotify interdit de donner ses données à une IA et d'en garder une copie : elles s'affichent, mais aucune routine ne les lit et rien n'est écrit sur le disque.
- Sans Premium, ou pour que l'IA lise tes écoutes, relie Spotify à Last.fm et branche Last.fm.
- Spotify redemande ton accord tous les 6 mois : la connexion repasse alors à « À autoriser ».

### Deezer

Tes titres les plus écoutés, tes artistes préférés et tes playlists, depuis ton profil public.

Durée : 5 minutes. Coût : Gratuit. Il te faut : Un compte Deezer au profil public.

- Les conditions de Deezer réservent son accès aux développeurs inscrits, pour un usage privé et non commercial : crée ton compte développeur. Deezer peut le refuser. [S'inscrire chez Deezer](https://developers.deezer.com)
- Dans Deezer, ouvre les paramètres du compte, puis « Préférences de partage », et vérifie que « Rendre mon profil privé » n'est pas choisi. [Préférences de partage](https://www.deezer.com/account/share)
- Ouvre « Paramètres », puis « Gestion du compte » : ton numéro d'utilisateur est en haut de la page. Copie-le dans le champ ci-dessous.
- Appuie sur « Tester ».

À savoir :

- Deezer interdit de donner ses données à une IA et d'en garder une copie : elles s'affichent, mais aucune routine ne les lit et rien n'est écrit sur le disque.
- Deezer ne donne pas l'historique de tes écoutes. Pour l'avoir, relie Deezer à Last.fm (page « Préférences de partage » de ton compte Deezer, dans un navigateur) et branche Last.fm.

### Last.fm

Tes écoutes de tous tes lecteurs réunies : Spotify, Deezer et beaucoup d'autres s'y relient. L'IA peut les lire.

Durée : 5 minutes. Coût : Gratuit. Il te faut : Un compte Last.fm.

- Crée un compte Last.fm si tu n'en as pas. [Créer un compte](https://www.last.fm/join)
- Relie ce que tu écoutes. Spotify : dans Last.fm, « Settings », « Applications », puis « Connect » à côté de « Spotify Scrobbling ». Deezer : dans un navigateur, « Préférences de partage » de ton compte, Last.fm, puis « Lier ». [Applications reliées à Last.fm](https://www.last.fm/settings/applications)
- Demande une clé : seul le nom de l'application est obligatoire, par exemple « Mon tableau ». [Créer la clé](https://www.last.fm/api/account/create)
- Copie « API key » dans le champ ci-dessous. Le « Shared secret » ne sert pas.
- Appuie sur « Tester ».

À savoir :

- Last.fm n'enregistre que ce qui est écouté après avoir relié ton lecteur.
- La clé est réservée à un usage non commercial.

### ListenBrainz

L'équivalent libre de Last.fm : ton nom d'utilisateur suffit, sans clé. L'IA peut le lire.

Durée : 3 minutes. Coût : Gratuit. Il te faut : Un compte ListenBrainz.

- Crée un compte ListenBrainz si tu n'en as pas, et relie ton lecteur dans ses réglages. [Ouvrir ListenBrainz](https://listenbrainz.org)
- Copie ton nom d'utilisateur dans le champ ci-dessous : il est dans l'adresse de ton profil, après « /user/ ».
- Appuie sur « Tester ».

À savoir :

- Tes écoutes y sont publiques : tout le monde peut les lire avec ton nom.
- ListenBrainz n'enregistre que ce que ton lecteur lui envoie.
- Les préférés d'un compte récent apparaissent quand ListenBrainz les a calculés.

### Serveur de musique (Navidrome, Subsonic)

Ta musique chez toi : Navidrome, Gonic, Airsonic et les autres serveurs qui parlent Subsonic. L'IA peut la lire.

Durée : 1 minute. Coût : Gratuit. Il te faut : Un serveur de musique déjà installé.

- Copie l'adresse avec laquelle tu ouvres ton serveur de musique.
- Écris le nom et le mot de passe que tu y utilises, puis appuie sur « Tester ».

À savoir :

- Ces serveurs retiennent les écoutes par album : la liste montre des albums, pas des titres.

## Santé

### Montre et téléphone

Xiaomi, Garmin, Apple, Samsung… : pas, sommeil, cœur, poids et séances, envoyés par ton téléphone.

Durée : 10 minutes. Coût : Gratuit sur Android, app payante sur iPhone. Il te faut : Ton téléphone, avec l'app de ta montre.

- **Xiaomi (Mi Fitness), Android** : Dans Mi Fitness : « Profil », « Paramètres de l'application », puis active la synchronisation avec le cloud. Reviens à « Profil », « Données tierces » (Third-party data), choisis « Health Connect » et connecte-le. [Aide de Xiaomi](https://www.mi.com/global/support/faq/details/KA-728033/)
- **Xiaomi (Mi Fitness), iPhone** : Dans Mi Fitness : « Profil », « Données tierces » (Third-party data), active « Santé » et choisis les données. [Aide de Xiaomi](https://www.mi.com/global/support/faq/details/KA-230360/)
- **Garmin, Android** : Dans Garmin Connect, active le partage avec Health Connect. Il faut Android 14 ou plus récent. [Aide de Garmin](https://support.garmin.com/en-US/?faq=JToBEy0jfe6pIygark2Ui5)
- **Garmin, iPhone** : Dans Garmin Connect : « Plus », « Paramètres », « Connect Apps », « Apple Health », puis « Connect with Apple Health ». Choisis les données et autorise. [Aide de Garmin](https://support.garmin.com/en-US/?faq=lK5FPB9iPF5PXFkIpFlFPA)
- **Apple Watch** : Rien à régler sur l'Apple Watch : elle écrit déjà dans Santé.
- **Une autre montre** : Dans l'app de ta montre, autorise le partage avec Health Connect (Android) ou Santé (iPhone).
- Appuie sur « Enregistrer » ci-dessous : l'adresse accepte les envois à partir de là. Ouvre ensuite ce Dashboard sur ton téléphone, reviens ici et copie-la.

  ```
  http://nas.local:8787/in/ta-clé/health-phone
  ```

- **Android** : Installe « Health Connect to Webhook ». Dans « Données à synchroniser », active Pas, Distance, Calories actives, Fréquence cardiaque au repos, Variabilité de fréquence cardiaque, Poids, Sommeil et Séances d'exercice, et autorise l'accès, en arrière-plan aussi. [Voir l'app sur Google Play](https://play.google.com/store/apps/details?id=com.hcwebhook.app)
- **Android** : Dans « Webhooks », appuie sur « Ajouter un webhook » et colle l'adresse. « Tester le Webhook » vérifie que ton téléphone joint le Dashboard.
- **Android** : Dans « Quand synchroniser », choisis « Intervalle », par exemple 60 minutes. Puis, dans « Synchronisation manuelle », prends « 30 derniers jours » et appuie sur « Synchroniser maintenant ».
- **iPhone** : Installe « Health Auto Export ». Ouvre « Exporter », « Automatisé », puis « Nouvelle automatisation ». Choisis « API REST », le format « JSON », et colle l'adresse. L'app fait payer ces envois : environ 7 $ par an ou 25 $ à vie, avec 7 jours d'essai. [Aide de l'app](https://help.healthyapps.dev/fr/health-auto-export/automations/rest-api/)
- **iPhone** : Dans « Type de données », prends « Indicateurs de santé » : pas, distance (marche et course), énergie active, fréquence cardiaque au repos, variabilité de la fréquence cardiaque, poids et sommeil. Active « Résumer les données », groupées par jour, puis enregistre.
- **iPhone** : Appuie sur « Exécuter maintenant ». Pour les semaines passées, ouvre « Téléversement manuel » et choisis les dates.
- **iPhone** : Pour tes séances, crée une deuxième automatisation avec la même adresse et « Entraînements » dans « Type de données », en « Version 2 ». Laisse les itinéraires désactivés : ils ne servent pas ici.
- Reviens ici après le premier envoi : « Tester » dit combien de jours et de séances ton téléphone a envoyés.

À savoir :

- Ton téléphone doit pouvoir ouvrir ce Dashboard : installe-le avec `./install.sh --lan --name nas.local`, ou mets Tailscale sur les deux.
- L'adresse ci-dessous contient ta clé : ne la donne à personne.
- Rien ne sort de chez toi : le téléphone envoie directement ici. Les deux derniers mois sont gardés.
- Garmin garde pour lui la Body Battery et le stress : ils n'arrivent ni dans Santé, ni dans Health Connect.

### Strava

Tes séances des deux derniers mois : durée, distance, cœur. Demande un abonnement Strava.

Durée : 5 minutes. Coût : Compris dans l'abonnement Strava. Il te faut : Un compte Strava avec abonnement.

- Ouvre la page « My API Application » de Strava et crée une application. Donne-lui un nom, par exemple « Mon tableau ». [Créer l'application Strava](https://www.strava.com/settings/api)
- Dans « Authorization Callback Domain », mets ceci.

  ```
  127.0.0.1
  ```

- Copie « Client ID » et « Client Secret » dans les champs ci-dessous.
- Appuie sur « Enregistrer », puis sur « Autoriser », et laisse cochée la lecture de tes activités.

À savoir :

- Strava interdit de donner ses données à une IA et de les garder plus de 7 jours : elles s'affichent, mais aucune routine ne les lit et rien n'est écrit sur le disque.
- Depuis juin 2026, il faut un abonnement Strava pour créer une application, même pour lire ses propres séances.
- Sans abonnement, passe par « Montre et téléphone » : tes séances y sont aussi, et l'IA peut les lire.

### Intervals.icu

Séances, sommeil et cœur au repos : Polar, Suunto, Coros, Amazfit, Wahoo, Huawei…

Durée : 5 minutes. Coût : Gratuit. Il te faut : Un compte Intervals.icu relié à ta montre.

- Crée un compte et relie ta montre dans les réglages. [Réglages d'Intervals.icu](https://intervals.icu/settings)
- Tout en bas de la même page, dans « Developer Settings », crée une clé API et copie-la ci-dessous.
- Appuie sur « Tester ».

À savoir :

- Les séances que Intervals.icu reçoit de Strava ne sont pas transmises : relie ta montre directement.
- Garmin a changé ses règles en octobre 2026 : Intervals.icu prévient qu'il devra sans doute couper ces données-là. Pour une Garmin, prends plutôt « Montre et téléphone ».

## Traitement

### Mes ordonnances

Tes médicaments, lus sur tes ordonnances ou écrits ici : ce qu'il en reste, quand racheter, quoi renouveler.

Durée : 2 minutes. Coût : Gratuit. Il te faut : Tes ordonnances et tes boîtes.

- Importe une ordonnance, en photo ou en PDF, ou écris un premier médicament.
- Écris ensuite ce qu'il te reste de chaque boîte dans l'écran « Traitement ». Importe l'ordonnance suivante quand tu l'as : elle met la liste à jour.

À savoir :

- Vérifie chaque médicament avec ton ordonnance avant de l'ajouter : une IA peut mal lire une photo.
- Le Dashboard compte ce qui reste. Pour une dose ou un oubli, demande à ton médecin ou à ton pharmacien.
- La liste reste sur cette machine. Seule l'IA que tu choisis lit l'ordonnance que tu importes.
- Débrancher ce service efface la liste et les ordonnances.

## Dossier santé

### Ton dossier

Ton dossier pour le médecin : consultations, résultats, antécédents, vaccins, soignants. Lu dans tes documents.

Durée : 5 minutes. Coût : Gratuit. Il te faut : Un compte rendu, une analyse, un carnet de vaccination ou une convocation.

- Importe un document ou écris une première fiche. Avant un rendez-vous, écris dans sa fiche ce que tu veux aborder : « Dossier complet » rassemble tout sur une page à montrer.

À savoir :

- Le Dashboard range ce que disent tes documents. Il n'interprète aucun résultat : c'est le rôle de ton médecin.
- Vérifie chaque fiche avec le document avant de l'ajouter : une IA peut mal lire un chiffre.
- Tes documents restent sur cette machine. Seule l'IA que tu choisis lit ceux que tu importes : une IA installée chez toi les garde chez toi.
- Débrancher cette rubrique efface ses fiches et ses documents.

## Fichiers

### iCloud Drive ou dossier de la machine

iCloud Drive sur un Mac, un disque, un NAS, ou le dossier que OneDrive, Dropbox ou Nextcloud garde sur la machine.

Durée : 2 minutes. Coût : Gratuit. Il te faut : Le dossier doit être sur la machine où tourne ce Dashboard.

- **iCloud Drive, installation directe** : Sur ton Mac, ouvre « Réglages Système », ton nom, « iCloud », « Drive », et vérifie que la synchronisation est active.
- **OneDrive ou Dropbox ou Nextcloud, installation directe** : Installe le programme de ce service sur la machine de ce Dashboard et connecte-toi : son dossier est trouvé tout seul.
- **Dossier de la machine, installation directe** : Écris le chemin complet du dossier. Sur un Mac : clic droit sur le dossier dans le Finder en tenant la touche Option, puis « Copier … en tant que nom de chemin ».
- **installation avec Docker** : Ce Dashboard tourne dans Docker : il ne voit que le dossier que tu lui donnes. Choisis « Dossier de la machine » ci-dessous, puis ajoute cette ligne au fichier .env, avec le tien. Pour iCloud Drive : /Users/ton-nom/Library/Mobile Documents/com~apple~CloudDocs.

  ```
  KIT_FILES=/chemin/du/dossier
  ```

- **installation avec Docker** : Pour qu'une routine puisse y ranger des fichiers, ajoute aussi la ligne KIT_FILES_MODE=rw. Relance ensuite le Dashboard avec cette commande, puis écris /files comme chemin.

  ```
  docker compose up -d
  ```

- **installation directe** : Appuie sur « Tester ». Si le Mac demande l'accès à ce dossier, accepte. S'il refuse sans rien demander, le message dit quoi ajouter dans « Accès complet au disque ».
- **installation avec Docker** : Appuie sur « Tester » pour compter les fichiers trouvés.

À savoir :

- iCloud Drive : Apple n'ouvre ses fichiers à aucun autre programme. Il faut donc que ce Dashboard tourne sur ton Mac. Ton mot de passe Apple ne t'est jamais demandé ici.
- Les fichiers sont lus sur place : rien n'est copié ni modifié, sauf par une routine que tu installes pour les ranger.
- Les 2000 fichiers modifiés le plus récemment sont gardés ici, pour chercher sans attendre.

### Google Drive

Tous les dossiers de ton Drive, et ce qu'on a partagé avec toi. Demande une application Google.

Durée : 10 minutes. Coût : Gratuit. Il te faut : Un compte Google personnel.

- Tu as déjà branché ton agenda avec « Compte Google » ? Reprends le même Client ID et le même Client secret, et passe à l'étape « Activer ».
- Sinon, ouvre la page « Personal mode » de Google Cloud avec le compte dont tu veux voir les fichiers. Ce mode évite la validation de Google et l'expiration au bout de 7 jours. [Créer l'application Google](https://console.cloud.google.com/auth/overview/personal)
- Laisse Google créer un nouveau projet, ou choisis un projet déjà en « Personal mode ».
- Dans « Application type », choisis « Desktop app ». Ne coche pas la case de l'agent IA, accepte les conditions, puis « Continue ».
- Copie « Client ID » et « Client secret » dans les champs ci-dessous : le secret ne s'affiche qu'une fois.
- Vérifie en haut de la page que ce même projet est choisi, puis appuie sur « Activer ». [Activer Google Drive API](https://console.cloud.google.com/apis/library/drive.googleapis.com)
- Reviens ici, appuie sur « Enregistrer », puis sur « Autoriser », et accepte l'accès aux informations sur tes fichiers.

À savoir :

- Seuls les noms, les dates et les dossiers sont lus : l'accès demandé ne permet pas d'ouvrir le contenu. Un appui sur un fichier l'ouvre chez Google.
- Une routine peut y enregistrer des fichiers, dans des dossiers à elle : Google ne lui ouvre pas les tiens.
- Seul le compte Google qui a créé l'application peut s'en servir : chacun crée la sienne.
- Les 2000 fichiers modifiés le plus récemment sont gardés ici, pour chercher sans attendre.

### Nextcloud, kDrive ou WebDAV

Ton Nextcloud, kDrive, un NAS Synology, et tout serveur qui parle WebDAV.

Durée : 5 minutes. Coût : Gratuit. Il te faut : L'adresse WebDAV de ton espace.

- **Nextcloud** : Dans Nextcloud, ouvre « Fichiers », puis « Paramètres des fichiers » en bas à gauche, et copie l'adresse sous « WebDAV ».
- **Nextcloud** : Dans tes paramètres personnels, ouvre « Sécurité », donne un nom à un nouveau mot de passe d'application et crée-le. Copie l'identifiant et le mot de passe affichés.
- **kDrive** : Ouvre kDrive dans ton navigateur. Le nombre après « /drive/ » dans l'adresse est ton numéro de kDrive : remplace 123456 par lui. Les offres kSuite Free et Standard n'ont pas cet accès. [Aide d'Infomaniak](https://www.infomaniak.com/fr/support/faq/2409)
- **kDrive** : L'identifiant est l'adresse mail de ton compte Infomaniak. Avec la double authentification, crée un mot de passe d'application.
- **Serveur WebDAV** : Active WebDAV sur ton serveur (paquet « WebDAV Server » sur un Synology) et écris l'adresse du dossier à montrer.
- Remplis les champs ci-dessous et appuie sur « Tester ».

À savoir :

- Nextcloud donne directement ses derniers fichiers. Les autres serveurs sont parcourus dossier par dossier, jusqu'à 300 dossiers.
- Les 2000 fichiers modifiés le plus récemment sont gardés ici, pour chercher sans attendre.

### Dropbox

Tous les dossiers de ton Dropbox, sans rien installer. Demande une application Dropbox.

Durée : 5 minutes. Coût : Gratuit. Il te faut : Un compte Dropbox.

- Crée une application : « Scoped access », « Full Dropbox », puis un nom que personne n'a encore pris. [Créer l'application Dropbox](https://www.dropbox.com/developers/apps/create)
- Dans l'onglet « Permissions », coche « files.metadata.read », et « files.content.write » si une routine doit y ranger des fichiers, puis « Submit ».
- Dans l'onglet « Settings », ajoute cette adresse sous « Redirect URIs ».

  ```
  http://127.0.0.1:8787/oauth/callback
  ```

- Copie « App key » dans le champ ci-dessous. Le secret ne sert pas.
- Appuie sur « Enregistrer », puis sur « Autoriser », et accepte.

À savoir :

- Seuls les noms, les dates et les dossiers sont lus : l'accès demandé ne permet pas d'ouvrir le contenu. Un appui sur un fichier l'ouvre chez Dropbox.
- Les 2000 fichiers modifiés le plus récemment sont gardés ici, pour chercher sans attendre.

## Notes

### Notes écrites ici

Écris tes notes et tes listes à cocher dans le Dashboard, sur l'ordinateur ou le téléphone.

Durée : 1 minute. Coût : Gratuit. Il te faut : Rien.

- Appuie sur « Tester », puis sur « Enregistrer ». Tu écris ensuite tes notes dans l'écran « Notes ».

À savoir :

- Tes notes restent sur cette machine. Une IA ne les lit que si tu les ajoutes toi-même à une routine.
- Débrancher ce service efface les notes écrites ici.

### Application ou dossier de la machine

Notes d'Apple sur un Mac, Obsidian, un export de Google Keep, ou un dossier de textes.

Durée : 2 minutes. Coût : Gratuit. Il te faut : Les notes doivent être sur la machine où tourne ce Dashboard.

- **Notes d'Apple, installation directe** : Appuie sur « Tester ». Ton Mac demande si ce Dashboard peut contrôler « Notes » : accepte. Le premier essai peut prendre une minute.
- **Notes d'Apple, installation avec Docker** : Ce Dashboard tourne dans Docker : il ne peut pas ouvrir l'application Notes. Installe-le directement sur ton Mac, puis reviens ici et appuie sur « Tester ».
- **Obsidian, installation directe** : Appuie sur « Tester » : le dernier coffre ouvert dans Obsidian est trouvé tout seul. Pour un autre coffre, choisis « Dossier de la machine » et écris son chemin.
- **Google Keep** : Ouvre Google Takeout, appuie sur « Tout désélectionner », coche « Keep », puis « Étape suivante » et « Créer une exportation ». [Ouvrir Google Takeout](https://takeout.google.com/)
- **Google Keep** : Google t'envoie un mail avec l'archive. Télécharge-la sur la machine de ce Dashboard, sans la décompresser, et écris son chemin ci-dessous.
- **Dossier de la machine** : Écris le chemin du dossier. Les fichiers .md et .txt sont lus, sous-dossiers compris. Sur un Mac : clic droit sur le dossier dans le Finder en tenant la touche Option, puis « Copier … en tant que nom de chemin ».
- **Obsidian ou Google Keep ou Dossier de la machine, installation avec Docker** : Ce Dashboard tourne dans Docker : il ne voit que le dossier que tu lui donnes. Ajoute cette ligne au fichier .env, avec le tien, puis choisis « Dossier de la machine ».

  ```
  KIT_FILES=/chemin/du/dossier
  ```

- **Obsidian ou Google Keep ou Dossier de la machine, installation avec Docker** : Relance le Dashboard avec cette commande. Son chemin commence alors par /files.

  ```
  docker compose up -d
  ```

- **Google Keep ou Dossier de la machine, installation directe** : Appuie sur « Tester ». Si le Mac demande l'accès à ce dossier, accepte. S'il refuse sans rien demander, le message dit quoi ajouter dans « Accès complet au disque ».
- **Obsidian ou Google Keep ou Dossier de la machine, installation avec Docker** : Appuie sur « Tester » pour compter les notes trouvées.

À savoir :

- Tes notes sont lues sur place : rien n'est copié ni modifié.
- Notes d'Apple : Apple n'ouvre les notes d'iCloud qu'à ses propres applications. Il faut donc que ce Dashboard tourne sur ton Mac. Une note verrouillée n'est jamais lue.
- Google Keep : Google n'ouvre Keep qu'aux entreprises. Reste son export, qui ne se met pas à jour tout seul.
- Les 300 notes modifiées le plus récemment sont montrées.

### Nextcloud Notes

Les notes de l'application Notes de ton Nextcloud, favoris en tête.

Durée : 3 minutes. Coût : Gratuit. Il te faut : Un Nextcloud avec l'application Notes.

- Dans Nextcloud, vérifie que l'application « Notes » est installée : son icône est dans le menu du haut.
- Dans tes paramètres personnels, ouvre « Sécurité », donne un nom à un nouveau mot de passe d'application et crée-le. Copie l'identifiant et le mot de passe affichés.
- Remplis les champs ci-dessous et appuie sur « Tester ».

À savoir :

- Les notes sont lues, jamais modifiées.
- Les 300 notes modifiées le plus récemment sont montrées.

### Joplin

Les notes et les tâches de Joplin, ouvert sur la machine de ce Dashboard.

Durée : 2 minutes. Coût : Gratuit. Il te faut : Joplin pour ordinateur, ouvert sur la machine où tourne ce Dashboard.

- Dans Joplin, ouvre les options, puis « Web Clipper », et active le service.
- Sur la même page, ouvre les options avancées et copie le jeton d'autorisation.
- Colle-le ci-dessous et appuie sur « Tester ».

À savoir :

- Joplin ne répond que lorsqu'il est ouvert, et seulement à sa propre machine. Fermé, tes dernières notes restent affichées jusqu'au prochain démarrage du Dashboard.
- Les 300 notes modifiées le plus récemment sont montrées, sans la corbeille.

### Notion

Tes dernières pages Notion, avec leur texte et leurs cases à cocher.

Durée : 3 minutes. Coût : Gratuit. Il te faut : Un espace Notion dont tu es propriétaire.

- Ouvre la page des jetons personnels de Notion et appuie sur « New token ». [Ouvrir les jetons Notion](https://www.notion.so/developers/tokens)
- Donne-lui un nom, choisis ton espace si Notion le demande, coche la capacité « Notion API » seulement, et « 1 year » comme expiration.
- Appuie sur « Create token », copie le jeton : il ne s'affiche qu'une fois. Colle-le ci-dessous et appuie sur « Tester ».

À savoir :

- Le jeton donne à ce Dashboard les mêmes droits que toi dans Notion. Il ne fait que lire.
- Le jeton expire au bout d'un an au plus : il faudra en créer un autre.
- Les 50 pages modifiées le plus récemment sont montrées : Notion limite le nombre de demandes.

## Maison

Proposé seulement quand le Dashboard a son programme complet : sans lui, aucun écran ne montrerait ces données.

### Home Assistant

Tes lampes, tes prises, ta télé et tes scènes, pièce par pièce, avec l'état de chacune.

Durée : 3 minutes. Coût : Gratuit. Il te faut : Un Home Assistant que la machine de ce Dashboard peut joindre.

- Ouvre Home Assistant avec un compte administrateur, et touche ton nom en bas du menu pour ouvrir ton profil.
- Dans l'onglet « Sécurité », tout en bas, crée un « jeton d'accès longue durée » et nomme-le « Dashboard ».
- Copie-le tout de suite, il n'est montré qu'une fois, et colle-le ci-dessous avec l'adresse de ton Home Assistant. Appuie sur « Tester ».

À savoir :

- Le jeton donne tous les droits de ton compte dans Home Assistant : il reste sur cette machine, et tu peux le supprimer là où tu l'as créé.
- Il faut un compte administrateur : Home Assistant ne dit dans quelle pièce est chaque accessoire qu'à un administrateur.
- Sont repris : les lampes, les prises, les interrupteurs, les ventilateurs, les télés, les serrures, les scènes et les scripts.

### Homebridge

Les lampes, prises et autres accessoires que Homebridge ajoute à l'app Maison d'Apple.

Durée : 3 minutes. Coût : Gratuit. Il te faut : Homebridge et son interface web, joignables depuis la machine de ce Dashboard.

- Dans l'interface de Homebridge, ouvre les réglages et vérifie que le mode « insecure » est activé, puis redémarre Homebridge s'il ne l'était pas.
- Dans la gestion des utilisateurs, crée un compte réservé à ce Dashboard. Il n'a pas besoin d'être administrateur, mais doit rester sans double authentification.
- Ouvre une fois l'interface avec ce compte et range tes accessoires en pièces : le Dashboard les reprendra.
- Écris ci-dessous l'adresse, le nom et le mot de passe de ce compte, puis appuie sur « Tester ».

À savoir :

- Homebridge doit tourner en mode « insecure » : sans lui, il ne montre ses accessoires à personne. Les autres appareils de ton réseau qui parlent son langage peuvent alors les commander aussi.
- Seuls les accessoires passés par Homebridge sont là, pas ceux ajoutés directement dans l'app Maison. Les scènes et les pièces de l'app Maison restent chez Apple.
- Les pièces sont celles de l'écran des accessoires de Homebridge.

## Voiture

### Home Assistant

Batterie, autonomie, kilométrage, portes et position, pour les marques que Home Assistant sait lire.

Durée : 5 minutes. Coût : Gratuit ; certaines marques font payer l'accès à leurs données. Il te faut : Un Home Assistant que la machine de ce Dashboard peut joindre, et le compte de l'appli de ta voiture.

- Dans Home Assistant, ajoute l'intégration de ta marque (Renault, Tesla, Volvo…), si ce n'est pas déjà fait, et vérifie que ta voiture y apparaît avec son kilométrage. [Intégrations de Home Assistant](https://www.home-assistant.io/integrations/)
- Touche ton nom en bas du menu pour ouvrir ton profil. Dans l'onglet « Sécurité », tout en bas, crée un « jeton d'accès longue durée » et nomme-le « Dashboard ». Si tu l'as déjà fait pour Maison, le même jeton marche ici.
- Copie-le tout de suite, il n'est montré qu'une fois, et colle-le ci-dessous avec l'adresse de ton Home Assistant. Appuie sur « Tester » : le Dashboard dit ce qu'il lit de ta voiture.

À savoir :

- La voiture n'est jamais réveillée : le relevé est le dernier que Home Assistant a reçu, au rythme permis par la marque.
- Rien n'est commandé d'ici : ni verrouillage, ni climatisation, ni charge.
- Le fond de carte vient d'un service public : il voit le quartier affiché. Choisis « Non » à la position pour ne pas l'afficher.
- Le jeton donne tous les droits de ton compte dans Home Assistant : il reste sur cette machine, et tu peux le supprimer là où tu l'as créé.

### Carnet de la voiture

Ce que disent ses papiers : ce qui est à prévoir, ce qu'elle coûte chaque mois, son entretien.

Durée : 5 minutes. Coût : Gratuit. Il te faut : La carte grise, une facture de garage, un contrat d'assurance ou un contrôle technique.

- Importe un document ou écris une première fiche : ton écran « Voiture » la montre aussitôt. Si un service sait lire ta voiture, branche-le aussi : son niveau et sa position s'affichent en haut.

À savoir :

- Le Dashboard range ce que disent tes papiers. Il ne remplace pas l'avis d'un garagiste.
- Vérifie les dates et les montants avant d'ajouter une fiche : une IA peut mal lire un chiffre.
- Tes documents restent sur cette machine. Seule l'IA que tu choisis les lit, au moment où tu les importes.
- Débrancher cette rubrique efface ses fiches et ses documents.

## Courses

### Tes courses

Tes produits habituels et tes commandes : la liste se coche seule quand un produit est à racheter.

Durée : 5 minutes. Coût : Gratuit. Il te faut : Une liste, un ticket de caisse, ou le mail d'une commande, quel que soit le magasin.

- Importe une commande type, un ticket ou une liste, ou écris un premier produit : ton écran « Courses » le montre aussitôt. Chaque commande importée ensuite précise le rythme de tes produits.

À savoir :

- Rien n'est commandé d'ici : la liste se copie dans l'appli de ton magasin, ou se planifie un jour de la semaine.
- Le rythme d'un produit vient de tes commandes : écris-le toi-même tant qu'il n'y en a qu'une.
- Tes documents restent sur cette machine. Seule l'IA que tu choisis les lit, au moment où tu les importes.
- Débrancher cette rubrique efface ses fiches et ses documents.

### Mails de commande

Tes commandes Carrefour Drive, HelloFresh, PrepMyMeal et Uber Eats, lues dans leurs mails. Rien n'est commandé.

Durée : 2 minutes. Coût : Gratuit. Il te faut : La boîte mail où arrivent tes confirmations de commande.

- Dans « Boîte mail », prends celle qui reçoit ces messages, ou remplis-en une autre.
- **Gmail** : Pour Gmail, crée un mot de passe d'application (la validation en deux étapes doit être active). [Mots de passe d'application Google](https://myaccount.google.com/apppasswords)
- Appuie sur « Tester » : le Dashboard dit combien de mails de commande il trouve chez chacun.

À savoir :

- Seuls ces quatre services sont lus. Leurs mails sont gardés sur ta machine, aucun autre mail n'est ouvert.
- Si l'un d'eux change la forme de ses mails, la lecture peut s'arrêter jusqu'à une mise à jour.
- Outlook.com et Hotmail ne marchent pas : Microsoft refuse ce type de connexion.

## Notifications

### ntfy, sur le téléphone

Une vraie notification sur iPhone ou Android, sans créer de compte.

Durée : 2 minutes. Coût : Gratuit. Il te faut : L'application ntfy sur ton téléphone.

- Installe l'application ntfy sur ton téléphone. [Liens vers les magasins](https://docs.ntfy.sh/subscribe/phone/)
- Dans l'application, abonne-toi à un sujet que tu inventes : des lettres, des chiffres et des tirets, 64 caractères au plus.
- Écris le même nom ci-dessous, puis appuie sur « Tester » : le téléphone doit sonner.

À savoir :

- Le nom du sujet sert de mot de passe : qui le devine lit tes messages. Choisis-le long et sans rapport avec toi.
- Les messages passent par le serveur ntfy.sh, sauf si tu donnes l'adresse du tien.
- Un message trop long est coupé : le texte entier reste sur le Dashboard.

### Telegram

Un message de ton propre bot dans l'application Telegram.

Durée : 3 minutes. Coût : Gratuit. Il te faut : Un compte Telegram.

- Ouvre une conversation avec BotFather dans Telegram et envoie /newbot. [Ouvrir BotFather](https://t.me/BotFather)
- Donne un nom au bot, puis un identifiant qui finit par « bot ». BotFather répond avec une clé : copie-la ci-dessous.
- Ouvre la conversation avec ton bot et envoie-lui n'importe quel message.
- Appuie sur « Tester » : le bot t'écrit, et le numéro de la conversation s'affiche ici. Recopie-le dans son champ avant d'enregistrer.

À savoir :

- La clé du bot permet d'écrire à sa place : garde-la pour toi.

### Discord, Slack ou une adresse

Dans un salon de discussion, ou vers ta maison connectée et tes automatisations.

Durée : 5 minutes. Coût : Gratuit.

- **Discord** : Crée un webhook dans le salon de ton choix, en suivant la page d'aide de Discord, et copie son adresse. [Aide de Discord](https://support.discord.com/hc/en-us/articles/228383668-Intro-to-Webhooks)
- **Slack** : Clique sur « Create New App », puis donne un nom à l'application et choisis ton espace de travail. [Documentation de Slack](https://docs.slack.dev/messaging/sending-messages-using-incoming-webhooks)
- **Slack** : Dans ses réglages, ouvre « Incoming Webhooks » et active « Activate Incoming Webhooks ».
- **Slack** : Clique sur « Add New Webhook to Workspace », choisis le salon, puis « Authorize ». Copie l'adresse affichée sous « Webhook URLs for Your Workspace ».
- **Home Assistant** : Crée une automatisation avec un déclencheur webhook. Son adresse est celle de Home Assistant, suivie de /api/webhook/ et de l'identifiant choisi. Le texte arrive dans trigger.json.text, le titre dans trigger.json.title. [Documentation de Home Assistant](https://www.home-assistant.io/triggers/webhook/)
- **Autre adresse** : Prépare une adresse qui accepte un message JSON de la forme {"title": …, "text": …}.
- Colle l'adresse ci-dessous, puis appuie sur « Tester » : un message doit arriver.

À savoir :

- L'adresse sert de mot de passe : qui la connaît peut écrire à ta place.
