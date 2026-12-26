#!/bin/zsh
# usage: tools/shot.sh <index onglet> <largeur> <hauteur> <sortie.png> [dark|light] [mobile]
# Capture de brief.html servie par le serveur de test (port 8799, photos locales), animations coupées, mode choisi.
# Le dossier du projet est déduit de l'emplacement de ce script (un lien symbolique est suivi) ; le scratch est dans /tmp/rk/serve.
# Affiche le <title> rendu : un titre qui commence par ERR: est une erreur JavaScript de la page.
PROJET="${0:A:h:h}"
SCRATCH=/tmp/rk/serve
CH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
if [[ $# -lt 4 ]]; then
  sed -n '2,5p' "$0" | sed 's/^# //'
  exit 2
fi
if [[ ! -x "$CH" ]]; then
  echo "Google Chrome absent ($CH) : pas de capture possible." >&2
  exit 1
fi
mkdir -p "$SCRATCH"
cd "$PROJET" || exit 1
MODE=${5:-light}
python3 - "$1" "$MODE" "$SCRATCH" "$3" <<'PY'
import sys
from pathlib import Path
from core.paths import output_path
k, mode, scratch, hauteur = sys.argv[1], sys.argv[2], Path(sys.argv[3]), sys.argv[4]
h = output_path('brief.html').read_text(encoding='utf-8').replace("location.port==='8765'", "location.port==='8799'")
inj = ('<style>*,*::before,*::after{animation-duration:0s!important;animation-delay:0s!important;transition-duration:0s!important;transition-delay:0s!important}</style>'
       '<script>try{localStorage.setItem("perso:mode","%s");localStorage.removeItem("perso:theme")}catch(e){};window.__err=[];window.onerror=function(m,s,l){window.__err.push(m+" @"+l);document.title="ERR:"+m+" @"+l;};'
       'addEventListener("load",function(){setTimeout(function(){var o=document.querySelectorAll("#onglets .onglet");if(o[%s])o[%s].click();window.scrollTo(0,0);},300);});</script>') % (mode, k, k)
page = h.replace('<head>', '<head>' + inj, 1)
(scratch / 'index.html').write_text(page, encoding='utf-8')
(scratch / 'index2.html').write_text(page, encoding='utf-8')
(scratch / 'cadre.html').write_text('<html><body style="margin:0;background:#888"><iframe src="/" style="width:390px;height:%spx;border:0;display:block"></iframe></body></html>' % hauteur, encoding='utf-8')
PY
python3 "$PROJET/tools/test_server.py" "$SCRATCH" 8799 "$PROJET" 2>"$SCRATCH/log.txt" &
SP=$!
sleep 1
if [[ "$6" == "mobile" ]]; then URL="http://127.0.0.1:8799/cadre"; W=520; else URL="http://127.0.0.1:8799/"; W=$2; fi
"$CH" --headless=new --disable-gpu --no-sandbox --hide-scrollbars --force-prefers-reduced-motion --window-size=$W,$3 --virtual-time-budget=20000 --screenshot="$4" "$URL" 2>/dev/null >/dev/null
"$CH" --headless=new --disable-gpu --no-sandbox --force-prefers-reduced-motion --window-size=$2,900 --virtual-time-budget=12000 --dump-dom "$URL" 2>/dev/null | grep -o "<title>[^<]*</title>" | head -1
kill $SP 2>/dev/null
