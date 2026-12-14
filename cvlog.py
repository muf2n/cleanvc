"""
CleanVC – Fehlerprotokoll.

Schreibt Fehler und wichtige Ereignisse in  %USERPROFILE%\\.cleanvc_logs\\cleanvc.log
(max. 3 Dateien a 1 MB). So laesst sich nachvollziehen, was beim Freund oder am Laptop schiefging.
Die Datei bleibt auf dem PC und wird nirgends hingeschickt.
"""
import logging
import logging.handlers
import os
import sys
import threading

LOG_DIR = os.path.join(os.path.expanduser("~"), ".cleanvc_logs")
LOG_FILE = os.path.join(LOG_DIR, "cleanvc.log")
_ready = False


def setup(version=""):
    """Einmal beim Start aufrufen. Faengt auch Fehler aus Threads ab."""
    global _ready
    if _ready:
        return logging.getLogger("cleanvc")
    _ready = True
    log = logging.getLogger("cleanvc")
    log.setLevel(logging.INFO)
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        h = logging.handlers.RotatingFileHandler(LOG_FILE, maxBytes=1_000_000, backupCount=2, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S"))
        log.addHandler(h)
    except Exception:
        log.addHandler(logging.NullHandler())

    def hook(exc_type, exc, tb):
        if issubclass(exc_type, KeyboardInterrupt):
            return sys.__excepthook__(exc_type, exc, tb)
        log.error("Unerwarteter Fehler", exc_info=(exc_type, exc, tb))

    def thook(args):
        if args.exc_type is SystemExit:
            return
        log.error("Fehler im Hintergrund (%s)", getattr(args.thread, "name", "?"),
                  exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    sys.excepthook = hook
    threading.excepthook = thook
    log.info("──── CleanVC %s startet (Python %s) ────", version, sys.version.split()[0])
    return log


def get(name="cleanvc"):
    return logging.getLogger(name if name.startswith("cleanvc") else "cleanvc." + name)


def recent_errors(max_lines=400):
    """Die letzten Fehler-Eintraege (fuer die Diagnose)."""
    try:
        with open(LOG_FILE, encoding="utf-8", errors="replace") as f:
            lines = f.readlines()[-max_lines:]
    except Exception:
        return []
    return [l.rstrip() for l in lines if " ERROR " in l or " WARNING " in l]
