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
from kit.dashboard import DEFAULT_PORT, THIS_MACHINE, Dashboard, Install
from kit.engine import Engine, is_installed
from kit.gateway import Gateway
from kit.giving import Giving
from kit.server import SETTINGS, build_server
from kit.store import Store, StoreError, default_folder

ADDRESS, RESET_PASSWORD = "--address", "--reset-password"
HELP = f"""python3 start.py                     démarre le Dashboard
python3 start.py {ADDRESS}           redonne l'adresse, avec le code tant qu'il n'y a pas de mot de passe
python3 start.py {RESET_PASSWORD}    oublie le mot de passe ; le démarrage suivant donne un nouveau code

Réglages, en variables d'environnement : KIT_HOST et KIT_PORT (adresse), KIT_PUBLIC_HOST (nom de cette machine pour les
autres appareils), KIT_DATA (dossier des données)."""


def _say(text: str) -> None:
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def _complain(text: str) -> None:
    """Say why it stops on the error output: the only one a service keeps in its log."""
    sys.stderr.write(text + "\n")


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
    if auth.setup_code:
        _say(f"\nOuvre cette adresse pour installer ton Dashboard :\n\n  {install.address}#code={auth.setup_code}\n")
        _say(f"Si la page demande un code : {auth.setup_code}\n")
        if install.host == THIS_MACHINE:
            _say("Depuis un autre appareil, remplace « localhost » par le nom ou l'adresse de cette machine.\n")
    else:
        _say(f"Dashboard prêt : {install.address}")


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


def _engine(dashboard: Dashboard) -> Engine:
    """The program of the page, told what the services of the kit answer."""
    engine = Engine(dashboard.store.folder / "engine", f"{SETTINGS}/")
    engine.giving = Giving(dashboard.collector, dashboard.connections, engine.given, engine.config)
    gateway = Gateway(dashboard.connections, dashboard.collector, engine.giving)
    gateway.start()
    engine.gateway_url = gateway.url
    dashboard.has_program = True
    return engine


def main() -> int:
    """Serve until the process is stopped."""
    unknown = set(sys.argv[1:]) - {ADDRESS, RESET_PASSWORD}
    if unknown:
        _say(HELP)
        return 0 if unknown <= {"-h", "--help"} else 2
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    store, install = Store(default_folder()), Install.from_environment()
    try:
        done = _command(store, install)
        if done is not None:
            return done
        auth = Auth(store)
        dashboard = Dashboard(store, install)
        address = (os.environ.get("KIT_HOST") or "127.0.0.1", int(os.environ.get("KIT_PORT") or DEFAULT_PORT))
        engine = _engine(dashboard) if is_installed() else None
        server = build_server(dashboard, auth, address, engine=engine)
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
    running = threading.Thread(target=engine.run, args=(stop, dashboard.is_paused), daemon=True) if engine else None
    if running:
        running.start()
    _welcome(auth, install)
    server.serve_forever()
    server.server_close()
    if running:
        running.join()  # it stops the processes it started
    # An AI may take minutes to answer, and Python would wait for it. Files are replaced in one go: leaving is safe.
    logging.shutdown()
    os._exit(0)


if __name__ == "__main__":
    sys.exit(main())
