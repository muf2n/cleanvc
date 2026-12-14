"""
CleanVC – Sprachen (Deutsch / English).

Der DEUTSCHE Originaltext ist der Schluessel. tr("Speichern") -> "Save" (bei "en"), sonst unveraendert.
Uebersetzungen stehen in translations_en.json (UTF-8, {"deutsch": "english"}).

Was tr() alles kann (damit im Code fast nichts angefasst werden muss):
  1. exakter Treffer im Woerterbuch
  2. Vorlagen: Schluessel mit Platzhaltern ("Fertig: {n} Wörter ersetzt" oder "{} Songs") passen auf fertige
     Texte ("Fertig: 3 Wörter ersetzt"). Die Platzhalter werden in die englische Vorlage uebernommen
     ({0}/{1} oder gleiche Namen erlauben eine andere Reihenfolge).
  3. Emojis/Zeichen vorne und ":", "…", "." hinten werden abgetrennt und wieder angehaengt
  4. mehrzeilige Texte: Zeile fuer Zeile
install_tk() haengt tr() in Tkinter ein (Optionen text/label/title/message/detail + Fenstertitel) –
so laufen alle Labels, Knoepfe, Canvas-Texte, Menues und Dialoge automatisch durch die Uebersetzung.
"""
import json
import os
import re
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LANGS = ("de", "en")
LANG = "de"
_D = None               # Woerterbuch de -> en
_TPL = None             # [(regex, de_namen, en_text)]
_CACHE = {}
_TPL_RE = re.compile(r"\{([A-Za-z_]\w*|\d*)(?:[:!][^{}]*)?\}")
_STRIP_RE = re.compile(r"^([^0-9A-Za-zÄÖÜäöüß„\"'(\[<`{*]*)(.*?)([\s:…!?.,]*)$", re.S)


def _load():
    global _D, _TPL
    d = {}
    try:
        with open(os.path.join(BASE_DIR, "translations_en.json"), encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, dict):
            d = {k: v for k, v in raw.items() if isinstance(k, str) and isinstance(v, str) and v and not k.startswith("//")}
    except Exception:
        d = {}
    for k, v in list(d.items()):            # auch ohne Emoji vorne / Satzzeichen hinten finden
        mk, mv = _STRIP_RE.match(k), _STRIP_RE.match(v)
        if mk and mv and mk.group(2) and mv.group(2) and mk.group(2) != k:
            d.setdefault(mk.group(2), mv.group(2))
    for k, v in list(d.items()):            # Ueberschriften in GROSSBUCHSTABEN (title.upper())
        ku = k.upper()
        if ku != k and "{" not in k:
            d.setdefault(ku, v.upper())
    tpl = []
    for k, v in d.items():
        if "{" not in k:
            continue
        names, parts, pos = [], [], 0
        for m in _TPL_RE.finditer(k):
            parts.append(re.escape(k[pos:m.start()]))
            parts.append("(.+?)")
            names.append(m.group(1))
            pos = m.end()
        if not names:
            continue
        lit = _TPL_RE.sub("", k)
        if len(re.sub(r"[\W\d_]", "", lit)) < 2:
            continue                       # nur Platzhalter -> wuerde alles treffen
        parts.append(re.escape(k[pos:]))
        try:
            rx = re.compile("^" + "".join(parts) + "$", re.S)
        except re.error:
            continue
        tpl.append((len(lit), rx, names, v))
    tpl.sort(key=lambda x: -x[0])
    _D, _TPL = d, [(rx, n, v) for _, rx, n, v in tpl]


def table():
    if _D is None:
        _load()
    return _D


def set_lang(code):
    """Sprache setzen ("de" | "en"). Gibt die gesetzte Sprache zurueck."""
    global LANG
    code = code if code in LANGS else "de"
    if code != LANG:
        LANG = code
        _CACHE.clear()
    return LANG


def system_lang():
    """Sprache des Systems: de* -> "de", eine andere erkannte Sprache -> "en", unbekannt -> "de"."""
    env = os.environ.get("CLEANVC_LANG", "").strip().lower()
    if env[:2] in LANGS:
        return env[:2]
    code = ""
    if sys.platform == "win32":
        try:
            import ctypes
            import locale
            lid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            code = locale.windows_locale.get(lid, "") or ""
        except Exception:
            code = ""
    if not code:
        try:
            import locale
            code = (locale.getlocale()[0] or "") or (os.environ.get("LANG") or "")
        except Exception:
            code = os.environ.get("LANG") or ""
    code = code.strip().lower()
    if not code or code in ("c", "posix") or code.startswith(("c.", "posix")):
        return "de"
    return "de" if code.startswith(("de", "german")) else "en"


def resolve(saved):
    """cfg["lang"] -> Sprache (gespeicherte Wahl gewinnt, sonst Systemsprache)."""
    return saved if saved in LANGS else system_lang()


def lang_from_config(path=None):
    """Sprache direkt aus der Config lesen (fuer den Starter) – nie Fehler."""
    try:
        if path is None:
            path = os.path.join(os.path.expanduser("~"), ".cleanvc.json")
        with open(path, encoding="utf-8") as f:
            c = json.load(f)
        return resolve(c.get("lang") if isinstance(c, dict) else None)
    except Exception:
        return resolve(None)


def _fill(en, names, groups):
    seq = iter(range(len(groups)))

    def rep(m):
        nm = m.group(1)
        if nm.isdigit():
            i = int(nm)
        elif nm and nm in names:
            i = names.index(nm)
        else:
            i = next(seq, len(groups) - 1)
        g = groups[i] if 0 <= i < len(groups) else ""
        return _word(g)
    return _TPL_RE.sub(rep, en)


def _word(g):
    """Eingesetzter Wert (z. B. „an“/„aus“, „vor 3 Min.“): uebersetzen, wenn das Woerterbuch ihn kennt."""
    if not g or len(g) > 200:
        return g
    return _tr(g, 2)


def _tr(s, depth=0):
    d = _D
    r = d.get(s)
    if r is not None:
        return r
    st = s.strip()
    if not st:
        return s
    m = _STRIP_RE.match(s)
    if depth < 3 and m and m.group(2) and m.group(2) != s:          # Emoji vorne / Satzzeichen hinten
        core = _tr(m.group(2), depth + 1)
        if core != m.group(2):
            return m.group(1) + core + m.group(3)
    for rx, names, en in _TPL:
        m = rx.match(s)
        if m:
            return _fill(en, names, m.groups())
    if depth < 3:
        if "\n" in s:
            lines = s.split("\n")
            out = [_tr(x, depth + 1) if x.strip() else x for x in lines]
            if out != lines:
                return "\n".join(out)
        for sep in ("  ·  ", " · ", ": ", " – ", "  "):     # zusammengesetzte Texte: Teil fuer Teil
            if sep in s:
                parts = s.split(sep) if sep != ": " else s.split(sep, 1)
                out = [_tr(x, depth + 1) if x.strip() else x for x in parts]
                if out[0] != parts[0] or (sep != ": " and out != parts):
                    return sep.join(out)
    return s


def tr(text):
    """Deutschen Text in die aktuelle Sprache uebersetzen (unbekannt/de -> unveraendert)."""
    if LANG == "de" or not isinstance(text, str) or not text:
        return text
    r = _CACHE.get(text)
    if r is None:
        if _D is None:
            _load()
        r = _tr(text)
        if len(_CACHE) > 20000:
            _CACHE.clear()
        _CACHE[text] = r
    return r


def trf(text, *args, **kw):
    """Vorlage uebersetzen und fuellen: trf("Fertig: {n} Wörter ersetzt", n=3). Ohne Werte: nur uebersetzen."""
    t = text
    if LANG != "de":
        if _D is None:
            _load()
        t = _D.get(text, text)
    if not args and not kw:
        return t
    try:
        return t.format(*args, **kw)
    except (KeyError, IndexError, ValueError):
        return text.format(*args, **kw)


def L(de, en):
    """Kurzform fuer zwei feste Texte: L("Ja", "Yes")."""
    return en if LANG == "en" else de


# ───────────── Tkinter einhaengen ─────────────
_TK_KEYS = ("text", "label", "title", "message", "detail")
_installed = False


def _tr_opts(src):
    if not isinstance(src, dict):
        return src
    out = None
    for k in _TK_KEYS:
        v = src.get(k)
        if isinstance(v, str) and v:
            t = tr(v)
            if t != v:
                if out is None:
                    out = dict(src)
                out[k] = t
    return src if out is None else out


def install_tk():
    """tr() in Tkinter einhaengen. Bei "de" aendert sich nichts (tr gibt den Text unveraendert zurueck)."""
    global _installed
    if _installed:
        return
    import tkinter as tk
    orig_options = tk.Misc._options

    def _options(self, cnf, kw=None):
        if LANG != "de":
            cnf, kw = _tr_opts(cnf), _tr_opts(kw)
        return orig_options(self, cnf, kw)
    tk.Misc._options = _options
    orig_title = tk.Wm.wm_title

    def wm_title(self, string=None):
        return orig_title(self, tr(string) if isinstance(string, str) else string)
    tk.Wm.wm_title = wm_title
    tk.Wm.title = wm_title
    _installed = True
