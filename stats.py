"""Statistik fuer CleanVC – reine Funktionen (Zaehlen, Zusammenfassen, Auswerten).

Alles bleibt lokal in ~/.cleanvc_stats.json. Aufbau der Daten:

    {"v": 1, "on": True, "migrated": True,
     "days": {"2026-12-14": {"secs": 0.0, "sessions": 0, "songs": {}, "artists": {},
                             "sounds": {}, "censor": {}, "games": {}}},
     "old":  {... gleiche Felder, Summe aller alten Tage ..., "from": "2026-01-01", "to": "2026-10-01"}}

Tage, die aelter als KEEP_DAYS sind, werden in "old" zusammengefasst (nur noch fuer „Alles“).
"""
import json
import os
import re
import time

PATH = os.path.join(os.path.expanduser("~"), ".cleanvc_stats.json")
VERSION = 1
KEEP_DAYS = 60              # so viele Tage bleiben einzeln (fuer 7/30 Tage + Balken)
MAX_BYTES = 1_000_000       # Datei hoechstens ~1 MB
MAX_KEYS_OLD = 400          # so viele Songs/Kuenstler/... im Sammeltopf „old“
COUNTERS = ("songs", "artists", "sounds", "censor", "games")
PERIODS = {"7": 7, "30": 30, "all": None}


# ───────────── Grundgeruest ─────────────
def new():
    return {"v": VERSION, "on": True, "migrated": False, "days": {}, "old": _empty()}


def _empty():
    d = {"secs": 0.0, "sessions": 0}
    for k in COUNTERS:
        d[k] = {}
    return d


def _num(v, default=0):
    try:
        v = float(v)
        return v if v == v and 0 <= v < float("inf") else default      # NaN / Infinity / negativ -> Standard
    except (TypeError, ValueError, OverflowError):
        return default


def _clean_bucket(b):
    """Einen Tag (oder „old“) reparieren: fehlende Felder ergaenzen, Muell verwerfen."""
    out = _empty()
    if not isinstance(b, dict):
        return out
    out["secs"] = float(_num(b.get("secs")))
    out["sessions"] = int(_num(b.get("sessions")))
    for k in COUNTERS:
        src = b.get(k)
        if isinstance(src, dict):
            for name, n in src.items():
                n = _num(n)
                if isinstance(name, str) and name and n > 0:
                    out[k][name] = n if k == "games" else int(n)
    for k in ("from", "to"):
        if isinstance(b.get(k), str):
            out[k] = b[k]
    return out


def normalize(d):
    """Beliebige (evtl. kaputte) Daten in eine gueltige Statistik verwandeln."""
    out = new()
    if not isinstance(d, dict):
        return out
    out["on"] = bool(d.get("on", True))
    out["migrated"] = bool(d.get("migrated", False))
    days = d.get("days")
    if isinstance(days, dict):
        for k, b in days.items():
            if isinstance(k, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", k):
                out["days"][k] = _clean_bucket(b)
    out["old"] = _clean_bucket(d.get("old"))
    return out


def load(path=PATH):
    """Laedt die Statistik. Kaputte Datei -> wird als .kaputt beiseitegelegt, neue leere Statistik."""
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
    except FileNotFoundError:
        return new()
    except Exception:
        try:
            os.replace(path, path + ".kaputt")
        except OSError:
            pass
        return new()
    return normalize(raw)


def save(d, path=PATH, today=None):
    """Speichert (vorher zusammenfassen, damit die Datei klein bleibt). True = geklappt."""
    compact(d, today=today)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, path)
        return True
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False


def clear(d):
    """Alles loeschen, nur die Einstellung „sammeln an/aus“ bleibt."""
    on = d.get("on", True)
    d.clear()
    d.update(new())
    d["on"] = on
    d["migrated"] = True
    return d


# ───────────── Zaehlen ─────────────
def day_key(ts=None):
    return time.strftime("%Y-%m-%d", time.localtime(time.time() if ts is None else ts))


def _day(d, day=None):
    day = day or day_key()
    b = d["days"].get(day)
    if b is None:
        b = d["days"][day] = _empty()
    return b


def _inc(bucket, key, name, n=1):
    name = (name or "").strip()[:120]
    if not name:
        return
    c = bucket[key]
    c[name] = c.get(name, 0) + n


def add_time(d, secs, day=None):
    if secs > 0:
        b = _day(d, day)
        b["secs"] = round(b["secs"] + secs, 1)


def add_session(d, day=None):
    _day(d, day)["sessions"] += 1


def song_name(path_or_title):
    """Dateipfad -> Anzeigename ohne Ordner und Endung."""
    s = re.split(r"[\\/]", str(path_or_title or ""))[-1]       # Windows- und Linux-Pfade
    base, ext = os.path.splitext(s)
    return base if ext and len(ext) <= 5 else s


def split_artist(title):
    """„Künstler - Titel“ -> ("Künstler", "Titel"). Ohne Trenner -> (None, Titel)."""
    t = (title or "").strip()
    m = re.match(r"^(.+?)\s+[-–—]\s+(.+)$", t)
    if not m:
        return None, t
    artist = m.group(1).strip()
    # „A feat. B“ / „A ft. B“ / „A x B“ zaehlen fuer den ersten Kuenstler
    artist = re.split(r"\s+(?:feat\.?|ft\.?|featuring|x|&)\s+", artist, maxsplit=1, flags=re.I)[0].strip()
    return (artist or None), m.group(2).strip()


def add_play(d, song, day=None):
    name = song_name(song)
    b = _day(d, day)
    _inc(b, "songs", name)
    artist, _ = split_artist(name)
    if artist:
        _inc(b, "artists", artist)


def add_sound(d, name, day=None):
    _inc(_day(d, day), "sounds", name)


def add_censor(d, category, n=1, day=None):
    _inc(_day(d, day), "censor", category, n)


def add_game(d, game, secs, day=None):
    if secs > 0:
        b = _day(d, day)
        g = (game or "").strip()[:120]
        if g:
            b["games"][g] = round(b["games"].get(g, 0) + secs, 1)


def censor_category(word, bad_re=None, rbx_re=None):
    """Grobe Kategorie eines gepiepten Worts: „Schimpfwort“ oder „Roblox-Regel“ (Rest = Sonstiges)."""
    w = (word or "").strip()
    if not w or w == "?":
        return "Sonstiges"
    if bad_re is None or rbx_re is None:
        import core
        bad_re, rbx_re = core.BAD_RE, core._RBX_RE
    if bad_re.search(w):
        return "Schimpfwort"
    if rbx_re.search(w) or re.search(r"\d{2,}", w):
        return "Roblox-Regel"
    return "Sonstiges"


# ───────────── Alte cfg-Statistik uebernehmen ─────────────
def migrate_cfg(d, cfg_stats):
    """Die alte Statistik aus der Einstellungsdatei ({Pfad: {plays, secs, last}}) einmalig uebernehmen.
    Landet im Sammeltopf „old“ (kein Datum bekannt) – zaehlt also bei „Alles“."""
    if d.get("migrated"):
        return False
    d["migrated"] = True
    if not isinstance(cfg_stats, dict) or not cfg_stats:
        return False
    old = d["old"]
    for path, v in cfg_stats.items():
        if not isinstance(v, dict):
            continue
        name = song_name(path)
        plays = int(_num(v.get("plays")))
        old["secs"] = round(old["secs"] + _num(v.get("secs")), 1)
        if plays and name:
            _inc(old, "songs", name, plays)
            artist, _ = split_artist(name)
            if artist:
                _inc(old, "artists", artist, plays)
    return True


# ───────────── Zusammenfassen ─────────────
def _merge(into, b):
    into["secs"] = round(into["secs"] + b.get("secs", 0), 1)
    into["sessions"] += b.get("sessions", 0)
    for k in COUNTERS:
        for name, n in b.get(k, {}).items():
            into[k][name] = into[k].get(name, 0) + n
            if k == "games":
                into[k][name] = round(into[k][name], 1)


def _trim(counter, keep):
    if len(counter) <= keep:
        return counter
    top = sorted(counter.items(), key=lambda kv: kv[1], reverse=True)[:keep]
    return dict(top)


def _cutoff(today, keep_days):
    t = time.mktime(time.strptime(today, "%Y-%m-%d"))
    return day_key(t - (keep_days - 1) * 86400 + 3600 * 3)   # +3h: Sommerzeit-sicher


def compact(d, today=None, keep_days=KEEP_DAYS, max_bytes=MAX_BYTES):
    """Tage aelter als keep_days in „old“ zusammenfassen. Wird die Datei trotzdem zu gross,
    werden noch mehr Tage zusammengefasst und lange Listen gekuerzt."""
    today = today or day_key()

    def fold(keep):
        cut = _cutoff(today, keep)
        for day in sorted(k for k in d["days"] if k < cut):
            old = d["old"]
            _merge(old, d["days"].pop(day))
            old["from"] = min(old.get("from", day), day)
            old["to"] = max(old.get("to", day), day)
        for k in COUNTERS:
            d["old"][k] = _trim(d["old"][k], MAX_KEYS_OLD)

    fold(keep_days)
    for keep in (31, 8, 1):
        if size(d) <= max_bytes:
            break
        fold(keep)
    if size(d) > max_bytes:      # Notbremse: auch die Tage selbst kuerzen
        for b in list(d["days"].values()) + [d["old"]]:
            for k in COUNTERS:
                b[k] = _trim(b[k], 50)
    return d


def size(d):
    return len(json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


# ───────────── Auswerten ─────────────
def days_in(period, today=None):
    """Liste der Tage (alt -> neu) fuer 7 / 30 Tage. „all“ -> None (= alles)."""
    n = PERIODS.get(str(period))
    if not n:
        return None
    today = today or day_key()
    t = time.mktime(time.strptime(today, "%Y-%m-%d")) + 3600 * 12
    return [day_key(t - i * 86400) for i in range(n - 1, -1, -1)]


def top(counter, n=5):
    return sorted(counter.items(), key=lambda kv: (-kv[1], kv[0].lower()))[:n]


def summary(d, period="7", today=None, n=5):
    """Auswertung fuer die Seite: Summen, Top-Listen und Wiedergabezeit pro Tag."""
    today = today or day_key()
    wanted = days_in(period, today)
    total = _empty()
    if wanted is None:
        _merge(total, d.get("old", _empty()))
        for b in d["days"].values():
            _merge(total, b)
        days = sorted(d["days"])
        if days:       # Balken: alle einzelnen Tage vom ersten bis heute (hoechstens KEEP_DAYS)
            first = max(days[0], _cutoff(today, KEEP_DAYS))
            span = days_in_range(min(first, today), today)
        else:
            span = [today]
    else:
        for k in wanted:
            if k in d["days"]:
                _merge(total, d["days"][k])
        span = wanted
    per_day = [(k, d["days"].get(k, {}).get("secs", 0.0)) for k in span]
    return {
        "secs": total["secs"], "sessions": total["sessions"],
        "plays": sum(total["songs"].values()), "sound_uses": sum(total["sounds"].values()),
        "songs": top(total["songs"], n), "artists": top(total["artists"], n),
        "sounds": top(total["sounds"], n), "censor": top(total["censor"], 10),
        "games": top(total["games"], n), "per_day": per_day,
    }


def days_in_range(first, last):
    out, t = [], time.mktime(time.strptime(first, "%Y-%m-%d")) + 3600 * 12
    while True:
        k = day_key(t)
        if k > last or len(out) > 400:
            break
        out.append(k)
        t += 86400
    return out


def fmt_dur(secs):
    """Sekunden -> „3 Std. 5 Min.“ / „12 Min.“ / „40 Sek.“"""
    secs = int(_num(secs))
    h, m = secs // 3600, secs % 3600 // 60
    if h:
        return f"{h} Std. {m} Min."
    if m:
        return f"{m} Min."
    return f"{secs} Sek."
