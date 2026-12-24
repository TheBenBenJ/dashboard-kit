#!/usr/bin/env python3
"""Starts the dashboard. Nothing to install but Python 3.11 or newer; `--help` lists what it can do.

The texts printed here are read by the person who installs it: they are in French.
"""

import logging
import os
import signal
import sys
import threading
from types import FrameType

if sys.version_info < (3, 11):  # noqa: UP036 - the person may start it with an older Python
    sys.exit("Il faut Python 3.11 ou plus récent.")

from kit.auth import AUTH_FILE, SESSIONS_FILE, Auth
from kit.dashboard import Dashboard, Install
from kit.server import build_server
from kit.store import Store, StoreError, default_folder

DEFAULT_PORT = 8787
ADDRESS, RESET_PASSWORD = "--address", "--reset-password"
HELP = f"""python3 start.py                     démarre le Dashboard
python3 start.py {ADDRESS}           redonne l'adresse, avec le code tant qu'il n'y a pas de mot de passe
python3 start.py {RESET_PASSWORD}    oublie le mot de passe ; le démarrage suivant donne un nouveau code

Réglages, en variables d'environnement : KIT_HOST et KIT_PORT (adresse), KIT_DATA (dossier des données)."""


def _say(text: str) -> None:
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def _complain(text: str) -> None:
    """Say why it stops on the error output: the only one a service keeps in its log."""
    sys.stderr.write(text + "\n")


def _install() -> Install:
    port = int(os.environ.get("KIT_PUBLIC_PORT") or os.environ.get("KIT_PORT") or DEFAULT_PORT)
    return Install("docker" if os.environ.get("KIT_INSTALL") == "docker" else "native", port)


def _reset_password(store: Store) -> int:
    store.delete(AUTH_FILE)
    store.delete(SESSIONS_FILE)
    _say("Mot de passe oublié. Relance le Dashboard : il donnera un nouveau code.")
    return 0


def _announce_found(dashboard: Dashboard) -> None:
    """Say which AIs the machine already has: the assistant plugs them in at one touch."""
    names = [offer["name"] for offer in dashboard.found("ai")]
    if names:
        _say(f"IA trouvées ici : {', '.join(names)}. L'assistant te proposera de les brancher.\n")


def _welcome(auth: Auth, install: Install) -> None:
    address = f"http://localhost:{install.port}/"
    if auth.setup_code:
        _say(f"\nOuvre cette adresse pour installer ton Dashboard :\n\n  {address}#code={auth.setup_code}\n")
        _say(f"Depuis un autre appareil, le code à saisir est : {auth.setup_code}\n")
    else:
        _say(f"Dashboard prêt : {address}")


def _command(store: Store, install: Install) -> int | None:
    """Run what the command line asks besides serving; None when it asks nothing."""
    if RESET_PASSWORD in sys.argv[1:]:
        return _reset_password(store)
    if ADDRESS in sys.argv[1:]:
        auth = Auth(store)
        _welcome(auth, install)
        if auth.setup_code:
            _announce_found(Dashboard(store, install))
        return 0
    return None


def main() -> int:
    """Serve until the process is stopped."""
    unknown = set(sys.argv[1:]) - {ADDRESS, RESET_PASSWORD}
    if unknown:
        _say(HELP)
        return 0 if unknown <= {"-h", "--help"} else 2
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    store, install = Store(default_folder()), _install()
    try:
        done = _command(store, install)
        if done is not None:
            return done
        auth = Auth(store)
        dashboard = Dashboard(store, install)
        address = (os.environ.get("KIT_HOST") or "127.0.0.1", int(os.environ.get("KIT_PORT") or DEFAULT_PORT))
        server = build_server(dashboard, auth, address)
    except StoreError as error:
        _complain(f"Un fichier de données est abîmé : {error}")
        return 1
    except OSError as error:
        _complain(f"Le Dashboard ne peut pas démarrer (port déjà pris ?) : {error}")
        return 1
    stop = threading.Event()

    def _stop(_signal: int, _frame: FrameType | None) -> None:
        stop.set()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    threading.Thread(target=dashboard.run_background, args=(stop,), daemon=True).start()
    _welcome(auth, install)
    server.serve_forever()
    server.server_close()
    # An AI may take minutes to answer, and Python would wait for it. Files are replaced in one go: leaving is safe.
    logging.shutdown()
    os._exit(0)


if __name__ == "__main__":
    sys.exit(main())
