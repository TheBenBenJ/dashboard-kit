# Installer le Dashboard

## Le plus simple : Linux ou Mac

Dans un terminal :

```bash
git clone https://github.com/TheBenBenJ/dashboard-kit.git
cd dashboard-kit
./install.sh
```

Sans `git`, prends le [fichier ZIP](https://github.com/TheBenBenJ/dashboard-kit/archive/refs/heads/production.zip),
ouvre-le, et lance `./install.sh` dans son dossier.

Il faut Python 3.11 ou plus récent. S'il manque, le script propose d'en installer un sans toucher au système.
Le Dashboard démarre ensuite tout seul avec ta session.

Sur Mac, range le dossier ailleurs que dans Documents, Bureau ou Téléchargements : macOS les interdit aux services.

## Avec Claude, ou un autre agent

Si Claude Code, Codex, OpenCode ou Grok est déjà sur la machine, il peut tout faire avec toi :

```bash
./install.sh --with claude
```

Il installe le Dashboard, puis cherche sur la machine de quoi le remplir : programmes d'IA, boîtes mail et agendas de
Thunderbird ou de GNOME, flux suivis, exports de banque téléchargés, serveur de musique. Il te montre ce qu'il a trouvé
avant de brancher quoi que ce soit, te propose des routines, et laisse sous « À compléter » ce que toi seul peux donner.

- **Tes mots de passe ne passent jamais par lui** : tu les saisis dans la page. Il ne voit ni les secrets, ni le contenu
  de tes services.
- Ce qu'il lit part chez l'entreprise de son modèle, noms de comptes compris. Il te le dit et attend ton accord.
- Déjà installé ? Ouvre l'agent dans ce dossier et dis-lui « remplis mon Dashboard ». Dans Claude Code, la commande
  `/install-dashboard` fait la même chose.

## Avec Docker : partout, Windows compris

Installe [Docker](https://docs.docker.com/get-docker/), puis dans le dossier du Dashboard :

```bash
docker compose up -d --build
docker compose exec dashboard python3 start.py --address
```

La seconde commande donne l'adresse à ouvrir. Sur Linux et Mac, `./install.sh --docker` fait les deux.

Un conteneur ne voit pas les programmes de la machine. Pour utiliser un abonnement Claude, ChatGPT ou OpenCode, mets
l'outil dedans avec `./install.sh --docker --ai claude,codex,opencode` (garde ceux qu'il te faut) ; l'assistant donne
ensuite la commande pour s'y connecter.

## La première ouverture

1. Ouvre l'adresse affichée : elle contient un code qui prouve que la machine est à toi.
2. Choisis un mot de passe.
3. L'assistant te demande ce que tu veux voir, puis te fait brancher chaque service. Tu peux passer, et y revenir dans
   les réglages.

Les étapes de chaque service sont aussi réunies dans [providers.fr.md](providers.fr.md).

## Quelle IA choisir

L'assistant cherche d'abord ce que la machine a déjà : Claude, Codex, OpenCode, Antigravity, Grok, Copilot, Vibe,
Qwen Code, et les modèles servis par Ollama, LM Studio ou llama.cpp. « Brancher » essaie l'outil puis l'enregistre ; tu
peux en brancher plusieurs, et choisir pour chaque routine celui qui répond. S'il n'est pas connecté, les étapes
s'affichent.

Pour Copilot, Vibe et Qwen Code, le Dashboard ne sait pas couper l'accès aux fichiers ; à Antigravity, il le refuse sans
avoir pu vérifier qu'il ne lui reste aucun autre outil. Lis l'avertissement avant.

| Tu as | Choisis |
|---|---|
| Un abonnement (Claude, ChatGPT, Antigravity, Grok, Copilot…) | « Programme installé sur cette machine » : tu te connectes dans l'outil, le Dashboard le lance |
| Un modèle chez toi, ou une adresse | « Adresse d'un modèle » |
| Une clé d'API Claude | « Clé API Claude » |

## Quelle musique choisir

| Tu veux | Choisis |
|---|---|
| Que l'IA puisse en parler | Last.fm : Spotify, Deezer et beaucoup de lecteurs s'y relient |
| Voir ton compte Spotify (Premium) | Spotify |
| Voir tes préférés et tes playlists Deezer | Deezer |
| Suivre ta musique à la maison | « Serveur de musique » |

Spotify et Deezer interdisent de donner leurs données à une IA : elles s'affichent, mais aucune routine ne les lit.

## Ta montre et tes séances

| Tu as | Choisis |
|---|---|
| Une montre Xiaomi, Garmin, Apple, Samsung… | « Montre et téléphone » : ton téléphone envoie tes mesures tout seul, sans donner de mot de passe |
| Un abonnement Strava | Strava, pour tes séances. Il interdit de donner ses données à une IA |
| Un compte Intervals.icu | Intervals.icu, avec une simple clé |

Pour « Montre et téléphone », ton téléphone doit pouvoir joindre le Dashboard : voir
[L'ouvrir depuis le téléphone](#louvrir-depuis-le-téléphone). Sur Android, l'app d'envoi est gratuite ; sur iPhone, elle
est payante.

## Quelles sources pour le reste

| Partie | Choix |
|---|---|
| Agenda | un lien secret (le plus rapide), un compte iCloud, Nextcloud ou Google, les jours fériés et vacances scolaires |
| Budget | les mails de Bankin', ou le fichier que ta banque exporte (OFX de préférence, sinon CSV) |
| Météo | Open-Meteo, avec le modèle de Météo-France et sans compte ; MET Norway ; OpenWeather, avec une clé |
| Fichiers | iCloud Drive si le Dashboard est sur ton Mac, un dossier de la machine, Google Drive, Nextcloud ou kDrive, Dropbox |
| Notes | des notes écrites ici, Notes d'Apple si le Dashboard est sur ton Mac, Obsidian, un export de Google Keep, un dossier de textes, Joplin, Notion, Nextcloud |
| Maison | Home Assistant, ou Homebridge ; proposé quand le Dashboard a son programme complet |
| Courses | tes mails de commande (Carrefour Drive, HelloFresh, PrepMyMeal, Uber Eats) ; proposé avec le programme complet |
| Voiture | Home Assistant, qui lit Renault, Tesla, Volvo et d'autres ; proposé avec le programme complet |
| Actu | des journaux à cocher, Google Actualités par sujet, ton lecteur FreshRSS ou Miniflux, Mastodon, Hacker News |

Plusieurs sources d'une même partie s'additionnent, sauf la météo. Le menu « … » d'un encart dit ce qui le remplit, en
ajoute une, ou en coupe une sans perdre ses réglages.

## Le régler à ta façon

Tout est dans Réglages, sauf le thème clair ou sombre : il est dans le menu de ton prénom, en haut à droite.

- **Routines** : ce que l'IA écrit pour toi. Pars d'un modèle ou d'une page blanche, écris la consigne avec tes mots,
  coche ce qu'elle lit, choisis l'IA et le moment : à heures fixes, à intervalle régulier, ou quand il y a du nouveau.
  « Essayer » montre la réponse sans rien enregistrer.
- **Synchronisation**, sur la même page : à quelle fréquence chaque service est lu. Choisis-la sur sa ligne, donne la même
  à tous, ou garde « Conseillée pour chacun ». « Personnalisée… » ouvre le reste : heures fixes, jours, plage horaire.
  « Tout synchroniser » relit tout de suite, et « Passages automatiques » met tout en pause.
- **Notifications** : branche ntfy, Telegram, Discord, Slack ou une adresse dans Services, puis coche-la dans la routine.
- **Affichage** : les écrans du menu, ce que montre l'accueil, l'ordre de tes routines, et les logos des marques. Ils sont
  demandés à Google, qui voit alors le nom des sites : un interrupteur les coupe.

Un passage en échec garde l'ancien résultat à l'écran ; la raison est écrite sous la routine ou le service.

## L'ouvrir depuis le téléphone

- `./install.sh --lan --name nas.local` l'ouvre aux appareils de la maison. Mets le nom ou l'adresse IP de ta machine à la
  place de `nas.local` : l'adresse affichée l'utilisera. La connexion n'est pas chiffrée : garde cela pour un réseau de
  confiance.
- Installé sur un serveur, c'est la même commande : « localhost » n'ouvre le Dashboard que sur la machine où il tourne.
- Hors de la maison, passe par [Tailscale](https://tailscale.com) : `tailscale serve --bg 8787` donne une adresse
  chiffrée, visible de tes seuls appareils. N'ouvre pas le port sur ta box.

## Au quotidien

| Besoin | Commande |
|---|---|
| Retrouver l'adresse | `python3 start.py --address` |
| Mot de passe oublié | `python3 start.py --reset-password`, puis relance |
| Mettre à jour | `git pull`, puis `./install.sh` (avec Docker : `docker compose up -d --build`) |
| Changer le port | `./install.sh --port 9000` |
| Retirer le service | `./install.sh --uninstall` |
| Sauvegarder | copie le dossier `data` : il contient tes mots de passe, garde-le pour toi |

Avec Docker, fais précéder les commandes `python3` de `docker compose exec dashboard`, et relance avec
`docker compose restart`.
