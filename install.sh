#!/usr/bin/env bash
# Installs the dashboard on this machine and starts it with the session. Running it again updates the service.
# The texts are read by the person who installs it: they are in French.
set -euo pipefail

NAME=dashboard-kit
LABEL=org.dashboard-kit
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
PORT=
HOST=
PUBLIC_HOST=
MODE=native
AI=
WITH=

usage() {
  cat <<'TEXT'
./install.sh              installe le Dashboard et le démarre avec ta session
./install.sh --with claude  l'installe, puis te laisse avec Claude, qui cherche de quoi le remplir
                          (ou codex, opencode, grok)
./install.sh --docker     le fait tourner dans Docker
./install.sh --uninstall  arrête le service (tes réglages restent dans le dossier data)

  --port 8787             change le port
  --lan                   l'ouvre aux autres appareils de la maison
  --name nas.local        le nom de cette machine pour les autres appareils : l'adresse affichée l'utilise
  --local                 le réserve à cette machine (réglage de départ)
  --ai claude,codex       avec --docker : met ces IA dans le conteneur (claude, codex, opencode)
TEXT
}

say() { printf '%s\n' "$*"; }
fail() { say "$*" >&2; exit 1; }

# The port and the address are kept in .env, which docker compose reads too: running this again changes nothing.
saved() {
  local value
  value=$(sed -n "s/^$1=//p" "$HERE/.env" 2>/dev/null | tail -n 1) || true
  say "${value:-$2}"
}

remember() {
  local rest
  rest=$(grep -v "^$1=" "$HERE/.env" 2>/dev/null) || true
  printf '%s\n' ${rest:+"$rest"} "$1=$2" >"$HERE/.env"
}

# The npm packages of AI programs given by their names, separated by commas.
packages() {
  local name list=
  for name in ${1//,/ }; do
    case "$name" in
      claude) list="$list @anthropic-ai/claude-code" ;;
      codex) list="$list @openai/codex" ;;
      opencode) list="$list @opencode/cli" ;;
      *) return 1 ;;
    esac
  done
  [ -n "$list" ] && say "${list# }"
}

read_settings() {
  if [ -n "$PORT" ]; then remember KIT_PORT "$PORT"; fi
  if [ -n "$HOST" ]; then remember KIT_BIND "$HOST"; fi
  if [ -n "$PUBLIC_HOST" ]; then remember KIT_PUBLIC_HOST "$PUBLIC_HOST"; fi
  if [ -n "$AI" ]; then remember AI_CLI "$(packages "$AI")"; fi
  PORT=$(saved KIT_PORT 8787)
  HOST=$(saved KIT_BIND 127.0.0.1)
}

read_options() {
  while [ $# -gt 0 ]; do
    case "$1" in
      --docker) MODE=docker ;;
      --uninstall) MODE=uninstall ;;
      --lan) HOST=0.0.0.0 ;;
      --local) HOST=127.0.0.1 PUBLIC_HOST=localhost ;;
      --name)
        PUBLIC_HOST=${2:-}
        [[ $PUBLIC_HOST =~ ^[A-Za-z0-9.-]+$ ]] || fail "Après --name, écris le nom ou l'adresse IP de cette machine."
        shift
        ;;
      --port)
        PORT=${2:-}
        [[ $PORT =~ ^[0-9]+$ ]] || fail "Il faut un numéro après --port."
        shift
        ;;
      --ai)
        AI=${2:-}
        packages "$AI" >/dev/null || fail "Après --ai, écris une ou plusieurs IA parmi claude, codex et opencode."
        shift
        ;;
      --with)
        WITH=${2:-}
        [[ $WITH =~ ^(claude|codex|opencode|grok)$ ]] || fail "Après --with, écris claude, codex, opencode ou grok."
        command -v "$WITH" >/dev/null || fail "« $WITH » n'est pas installé sur cette machine."
        shift
        ;;
      -h | --help) usage; exit 0 ;;
      *) usage; fail "Option inconnue : $1" ;;
    esac
    shift
  done
}

# ---- Python ----

recent_enough() { "$1" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; }

find_python() {
  local name path
  for name in python3 python3.14 python3.13 python3.12 python3.11; do
    path=$(command -v "$name") || continue
    if recent_enough "$path"; then
      say "$path"
      return
    fi
  done
  return 1
}

# Without a recent Python, uv brings one in the person's own folder: nothing of the system changes.
python_from_uv() {
  local answer uv
  uv=$(command -v uv || say "$HOME/.local/bin/uv")
  if [ ! -x "$uv" ]; then
    say "Il faut Python 3.11 ou plus récent, et cette machine n'en a pas." >&2
    read -r -p "Installer uv (astral.sh), qui en apporte un sans toucher au système ? [o/N] " answer
    [[ $answer =~ ^[oOyY] ]] || fail "Installe Python 3.11 ou plus récent, puis relance ./install.sh."
    curl -LsSf https://astral.sh/uv/install.sh | sh >&2
  fi
  "$uv" python install 3.13 >&2
  "$uv" python find 3.13
}

# ---- service ----

# A path goes in a unit or a property list as text: these characters would need to be escaped there.
check_path() {
  [[ $HERE != *[\"\\%\<\>\&\$]* ]] || fail "Range ce dossier dans un chemin sans caractère spécial : $HERE"
  if [ "$(uname -s)" = Darwin ]; then
    case "$HERE" in
      "$HOME"/Documents* | "$HOME"/Desktop* | "$HOME"/Downloads*)
        fail "macOS interdit ce dossier aux services : déplace le Dashboard ailleurs, par exemple dans $HOME/dashboard."
        ;;
    esac
  fi
}

# A service starts with a short PATH: it gets the one of this terminal, to find the AI programs the person uses.
service_path() {
  local folder kept=
  local IFS=:
  for folder in $PATH; do
    [[ $folder != /* || $folder == *[\"\\%\<\>\&\$]* ]] || kept=$kept:$folder
  done
  say "${kept#:}"
}

install_systemd() {
  local unit="$HOME/.config/systemd/user/$NAME.service"
  mkdir -p "$(dirname "$unit")"
  cat >"$unit" <<UNIT
[Unit]
Description=Personal dashboard
After=network-online.target

[Service]
ExecStart="$1" "$HERE/start.py"
WorkingDirectory=$HERE
Environment=KIT_HOST=$HOST KIT_PORT=$PORT PYTHONDONTWRITEBYTECODE=1
Environment="PATH=$(service_path)"
Restart=on-failure
RestartSec=5
UMask=0077
NoNewPrivileges=true

[Install]
WantedBy=default.target
UNIT
  systemctl --user daemon-reload
  systemctl --user enable "$NAME.service"
  systemctl --user restart "$NAME.service"
  # Keeps it running when nobody is signed in: useful on a server, harmless elsewhere.
  loginctl enable-linger "$(id -un)" 2>/dev/null \
    || say "Pour qu'il tourne sans session ouverte : sudo loginctl enable-linger $(id -un)"
}

install_launchd() {
  local plist="$HOME/Library/LaunchAgents/$LABEL.plist" domain
  domain="gui/$(id -u)"
  mkdir -p "$(dirname "$plist")"
  cat >"$plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>$1</string><string>$HERE/start.py</string></array>
  <key>WorkingDirectory</key><string>$HERE</string>
  <key>EnvironmentVariables</key><dict>
    <key>KIT_HOST</key><string>$HOST</string>
    <key>KIT_PORT</key><string>$PORT</string>
    <key>PYTHONDONTWRITEBYTECODE</key><string>1</string>
    <key>PATH</key><string>$(service_path)</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>
  <key>Umask</key><integer>63</integer>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/$NAME.log</string>
</dict></plist>
PLIST
  launchctl bootout "$domain/$LABEL" 2>/dev/null || true
  launchctl bootstrap "$domain" "$plist"
}

# The service takes a moment to answer; its address shows the setup code of a new installation.
show_address() {
  local python=$1 _
  for _ in {1..30}; do
    if "$python" -c "import urllib.request as r; r.urlopen('http://127.0.0.1:$PORT/api/session', timeout=2)" 2>/dev/null; then
      KIT_PORT=$PORT "$python" "$HERE/start.py" --address
      return
    fi
    sleep 0.5
  done
  fail "Le Dashboard ne répond pas. Lance-le à la main pour voir pourquoi : KIT_PORT=$PORT $python \"$HERE/start.py\""
}

install_native() {
  local python
  check_path
  python=$(find_python || python_from_uv)
  case "$(uname -s)" in
    Darwin) install_launchd "$python" ;;
    *)
      if ! systemctl --user show-environment >/dev/null 2>&1; then
        say "Pas de service possible ici (systemd absent). Lance le Dashboard toi-même :"
        say "  KIT_HOST=$HOST KIT_PORT=$PORT $python \"$HERE/start.py\""
        return
      fi
      install_systemd "$python"
      ;;
  esac
  show_address "$python"
}

# A container does not see the programs of the machine: they are offered, not added without a word.
offer_ai() {
  local name answer found=
  [ -z "$(saved AI_CLI "")" ] || return 0
  for name in claude codex opencode; do
    if command -v "$name" >/dev/null; then found=${found:+$found,}$name; fi
  done
  [ -n "$found" ] || return 0
  say "IA trouvées sur cette machine : ${found//,/, }. Le conteneur ne les voit pas."
  if [ -t 0 ]; then
    read -r -p "Les installer aussi dans le conteneur ? Tu t'y connecteras ensuite. [o/N] " answer
    if [[ $answer =~ ^[oOyY] ]]; then remember AI_CLI "$(packages "$found")"; fi
  else
    say "Pour les y mettre : ./install.sh --docker --ai $found"
  fi
}

install_docker() {
  command -v docker >/dev/null || fail "Docker n'est pas installé : https://docs.docker.com/get-docker/"
  docker compose version >/dev/null 2>&1 || fail "Il manque « docker compose » : https://docs.docker.com/compose/install/"
  cd "$HERE"
  offer_ai
  docker compose up -d --build --wait
  docker compose exec dashboard python3 start.py --address
}

uninstall() {
  if [ -n "$(cd "$HERE" && docker compose ps -q 2>/dev/null)" ]; then
    (cd "$HERE" && docker compose down)
    say "Conteneur retiré. Tes réglages restent dans le volume Docker « data » : docker compose down -v pour tout effacer."
    return
  fi
  case "$(uname -s)" in
    Darwin)
      launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
      rm -f "$HOME/Library/LaunchAgents/$LABEL.plist"
      ;;
    *)
      systemctl --user disable --now "$NAME.service" 2>/dev/null || true
      rm -f "$HOME/.config/systemd/user/$NAME.service"
      ;;
  esac
  say "Service retiré. Tes réglages et tes mots de passe restent dans $HERE/data : efface ce dossier pour tout enlever."
}

# The agent finds its instructions in the folder (AGENTS.md): it is started there, in front of the person.
start_agent() {
  local request="Aide-moi à remplir mon Dashboard : il vient d'être installé ici. Suis docs/agent-setup.md."
  local option=
  if [ "$WITH" = opencode ]; then option=--prompt; fi
  cd "$HERE"
  if [ ! -t 0 ]; then
    say "Pour continuer avec $WITH, dans un terminal :"
    say "  cd \"$HERE\" && $WITH ${option:+$option }\"$request\""
    return
  fi
  exec "$WITH" ${option:+"$option"} "$request"
}

read_options "$@"
read_settings
case "$MODE" in
  native) install_native ;;
  docker) install_docker ;;
  uninstall) uninstall ;;
esac
if [ -n "$WITH" ] && [ "$MODE" != uninstall ]; then start_agent; fi
