"""
CleanVC – Diagnosezentrum.

Prueft Schritt fuer Schritt, ob alles fuer CleanVC passt, und sagt bei jedem Problem in einfachen Worten,
was zu tun ist. Laeuft im Hintergrund (Internet-Pruefungen dauern ein paar Sekunden).
Ergebnis: Liste aus Check(status, titel, detail, tipp)  ·  status = "ok" | "warn" | "err" | "info"
"""
import importlib.util
import os
import platform
import shutil
import sys
import time
import urllib.request
from collections import namedtuple

import cvlog

Check = namedtuple("Check", "status title detail tip")

# Pakete: (Import-Name, wofuer, Pflicht?)
PACKAGES = [
    ("sounddevice", "Audio (ohne geht nichts)", True),
    ("numpy", "Audio-Berechnung", True),
    ("soundfile", "Songs lesen", True),
    ("faster_whisper", "Zensur per Spracherkennung", False),
    ("yt_dlp", "Songs von YouTube laden", False),
    ("imageio_ffmpeg", "Songs umwandeln", False),
    ("keyboard", "Hotkeys (F7–F10)", False),
    ("mutagen", "Songinfos und Cover", False),
    ("PIL", "Cover und QR-Code", False),
    ("pypresence", "Discord-Status", False),
]

# Internet: (Name, Adresse, wofuer)
SITES = [
    ("GitHub", "https://raw.githubusercontent.com/muf2n/cleanvc/main/version.json", "Updates"),
    ("YouTube", "https://www.youtube.com/", "Songs laden"),
    ("Songtexte (lrclib)", "https://lrclib.net/", "Zensur über Songtexte"),
]


def _reach(url, timeout=5):
    t0 = time.time()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "CleanVC-Diagnose"}, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            r.read(256)
        return True, int((time.time() - t0) * 1000)
    except Exception as e:
        return False, str(e)[:80]


def run(info, progress=lambda t: None):
    """info: dict von der App: running, out, mic, mon, latency_ms, version, check_update (Funktion)."""
    out = []
    add = lambda *a: out.append(Check(*a))

    # 1) Audio-Geraete
    progress("Prüfe Audio-Geräte …")
    try:
        import sounddevice as sd
        devs = sd.query_devices()
        outs = [d["name"] for d in devs if d["max_output_channels"] > 0]
        ins = [d["name"] for d in devs if d["max_input_channels"] > 0]
        if any("CABLE Input" in n for n in outs):
            add("ok", "VB-Cable", "„CABLE Input“ ist vorhanden.", "")
        else:
            add("err", "VB-Cable", "Kein virtuelles Kabel gefunden.",
                "VB-Cable installieren (Installieren.bat oder vb-audio.com) und den PC neu starten.")
        if ins:
            add("ok", "Mikrofon", f"{len(ins)} Eingänge gefunden · gewählt: {info.get('mic') or '–'}", "")
        else:
            add("err", "Mikrofon", "Kein Mikrofon gefunden.", "Mikro anstecken und in Windows unter Sound erlauben.")
        sel = info.get("out") or ""
        if sel and "CABLE" not in sel:
            add("warn", "Ausgang", f"Ausgang ist „{sel}“ statt „CABLE Input“.",
                "Unter Einstellungen → Verbindung „CABLE Input“ als Ausgang wählen.")
    except Exception as e:
        add("err", "Audio", f"Audio-Geräte konnten nicht gelesen werden: {e}", "sounddevice neu installieren.")

    # 2) Verbindung
    if info.get("running"):
        lat = info.get("latency_ms")
        add("ok", "Verbindung", "läuft" + (f" · Verzögerung ca. {lat} ms" if lat else ""), "")
    else:
        add("warn", "Verbindung", "Die Verbindung ist aus – deine Freunde hören nichts.",
            "Einstellungen → Verbindung → „Verbinden“.")

    # 3) Pakete
    progress("Prüfe Pakete …")
    missing = [(n, why, must) for n, why, must in PACKAGES if importlib.util.find_spec(n) is None]
    if not missing:
        add("ok", "Pakete", "Alle Pakete sind installiert.", "")
    for n, why, must in missing:
        add("err" if must else "warn", f"Paket {n}", f"fehlt – betrifft: {why}",
            "Installieren.bat nochmal starten (braucht Internet).")

    # 4) Internet
    for name, url, why in SITES:
        progress(f"Prüfe Internet: {name} …")
        ok, res = _reach(url)
        if ok:
            add("ok", f"Internet: {name}", f"erreichbar ({res} ms)", "")
        else:
            add("warn", f"Internet: {name}", f"nicht erreichbar – betrifft: {why}",
                "Kein Internet oder das Netz sperrt die Seite (z. B. Schul-WLAN). Handy-Hotspot probieren.")

    # 5) Update
    progress("Prüfe Updates …")
    try:
        newer = info["check_update"]() if info.get("check_update") else None
        if newer:
            add("info", "Update", f"Version {newer.get('version')} ist verfügbar (du hast {info.get('version')}).",
                "Einstellungen → Updates → „Jetzt nach Updates suchen“.")
        else:
            add("ok", "Update", f"Du hast die neueste Version ({info.get('version')}) – oder GitHub ist nicht erreichbar.", "")
    except Exception:
        cvlog.get("diagnose").debug("Update-Prüfung", exc_info=True)

    # 6) Speicherplatz
    try:
        free = shutil.disk_usage(info.get("base_dir") or os.path.expanduser("~")).free / 1e9
        if free < 1:
            add("warn", "Speicherplatz", f"Nur noch {free:.1f} GB frei.", "Platz schaffen – Songs und Spracherkennung brauchen Platz.")
        else:
            add("ok", "Speicherplatz", f"{free:.0f} GB frei", "")
    except Exception:
        cvlog.get("diagnose").debug("Speicherplatz", exc_info=True)

    # 7) Fehlerprotokoll
    errs = [l for l in cvlog.recent_errors() if " ERROR " in l]
    if errs:
        add("warn", "Fehlerprotokoll", f"{len(errs)} Fehler zuletzt · neuester: {errs[-1][20:120]}",
            "Mit „Protokoll öffnen“ ansehen oder den Bericht an Claude schicken.")
    else:
        add("ok", "Fehlerprotokoll", "Keine Fehler protokolliert.", "")

    add("info", "System", f"Windows {platform.release()} · Python {sys.version.split()[0]} · CleanVC {info.get('version')}", "")
    return out


def report_text(checks, version):
    """Bericht zum Kopieren oder Speichern (ohne persoenliche Daten wie Dateipfade mit Benutzernamen)."""
    icon = {"ok": "OK  ", "warn": "!!  ", "err": "XX  ", "info": "i   "}
    home = os.path.expanduser("~")
    lines = [f"CleanVC-Diagnose · Version {version} · {time.strftime('%Y-%m-%d %H:%M')}", ""]
    for c in checks:
        lines.append(f"{icon.get(c.status, '    ')}{c.title}: {c.detail}".replace(home, "~"))
        if c.tip:
            lines.append(f"      → {c.tip}")
    errs = cvlog.recent_errors()[-15:]
    if errs:
        lines += ["", "Letzte Einträge im Fehlerprotokoll:"] + [e.replace(home, "~") for e in errs]
    return "\n".join(lines)
