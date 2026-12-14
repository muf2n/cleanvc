#!/usr/bin/env python3
"""
CleanVC – Starter.

Diese Datei bleibt absichtlich klein und aendert sich fast nie. Sie startet die eigentliche App (cvapp.py).
Startet die App direkt nach einem Update nicht, holt sie automatisch die vorherige Version zurueck
(die *.bak-Dateien, die das Update angelegt hat) und startet neu.
"""
import json
import os
import sys
import time
import traceback

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
MARKER = os.path.join(BASE_DIR, "update_pending.json")
LOG_DIR = os.path.join(os.path.expanduser("~"), ".cleanvc_logs")


def _write_log(text):
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(os.path.join(LOG_DIR, "start_fehler.log"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")
    except Exception:
        pass


def _message(title, text):
    try:
        import tkinter as tk
        from tkinter import messagebox
        r = tk.Tk()
        r.withdraw()
        messagebox.showerror(title, text)
        r.destroy()
    except Exception:
        pass


def _lang():
    """Sprache fuer die Startmeldungen: gespeicherte Wahl, sonst Systemsprache. Nie ein Fehler."""
    try:
        import i18n
        return i18n.lang_from_config()
    except Exception:
        pass
    try:
        with open(os.path.join(os.path.expanduser("~"), ".cleanvc.json"), encoding="utf-8") as f:
            lang = json.load(f).get("lang")
        if lang in ("de", "en"):
            return lang
    except Exception:
        pass
    return "de"


_TEXTS = {
    "rollback": ("Das letzte Update hat nicht funktioniert.\n\n"
                 "CleanVC hat automatisch die vorherige Version wiederhergestellt und startet neu.",
                 "The last update didn't work.\n\n"
                 "CleanVC automatically restored the previous version and is restarting."),
    "title": ("CleanVC – Fehler beim Start", "CleanVC – Startup error"),
    "failed": ("CleanVC konnte nicht starten.", "CleanVC couldn't start."),
    "details": ("Details stehen in:", "Details are in:"),
}


def _t(key):
    de, en = _TEXTS[key]
    return en if _lang() == "en" else de


def _rollback():
    """Stellt die Dateien aus dem letzten Update wieder her. True = zurueckgesetzt."""
    try:
        with open(MARKER, encoding="utf-8") as f:
            info = json.load(f)
    except Exception:
        return False
    done = []
    for name in info.get("files", []):
        if "/" in name or "\\" in name or name.startswith("."):
            continue
        cur, bak = os.path.join(BASE_DIR, name), os.path.join(BASE_DIR, name + ".bak")
        try:
            if os.path.exists(bak):
                os.replace(bak, cur)
                done.append(name)
            elif name in info.get("new", []) and os.path.exists(cur) and name != "cleanvc.py":
                os.remove(cur)          # Datei kam erst mit dem Update dazu
                done.append(name)
        except Exception as e:
            _write_log(f"Zuruecksetzen von {name} fehlgeschlagen: {e}")
    try:
        os.remove(MARKER)
    except Exception:
        pass
    _write_log(f"Update {info.get('version')} zurueckgesetzt auf {info.get('from')}: {', '.join(done)}")
    return bool(done)


def run():
    try:
        import cvapp
        cvapp.main()
    except SystemExit:
        raise
    except BaseException:
        err = traceback.format_exc()
        _write_log("Startfehler:\n" + err)
        if os.path.exists(MARKER) and _rollback():
            _message("CleanVC", _t("rollback"))
            import subprocess
            subprocess.Popen([sys.executable, os.path.abspath(__file__), "--restart"], cwd=BASE_DIR)
            return
        _message(_t("title"),
                 _t("failed") + "\n\n" + err.strip().splitlines()[-1][:300] +
                 f"\n\n{_t('details')}\n{os.path.join(LOG_DIR, 'start_fehler.log')}")
        raise


if __name__ == "__main__":
    run()
