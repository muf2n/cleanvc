"""🌐 Sprachauswahl Deutsch/English: tr/trf, Sprache speichern/laden, Abdeckung der UI-Texte, Handy-Seite, Bot."""
import ast
import json
import os
import re
import types

import pytest

import i18n

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def en():
    old = i18n.LANG
    i18n.set_lang("en")
    yield i18n
    i18n.set_lang(old)


# ───────────── tr / trf ─────────────
def test_de_returns_text_unchanged():
    i18n.set_lang("de")
    for t in ("Speichern", "🔊  Ton & Mikro", "Fertig: 3 Wörter ersetzt", "", None, 5):
        assert i18n.tr(t) == t
    assert i18n.trf("Lautstärke {} %", 5) == "Lautstärke 5 %"
    assert i18n.trf("Taste: {k}", k="F9") == "Taste: F9"


def test_exact_emoji_and_suffix(en):
    tr = en.tr
    assert tr("Speichern") == "Save"
    assert tr("  ▶   Abspielen") == "  ▶   Play"            # Emoji/Leerzeichen vorne bleiben
    assert tr("Ändern …") == "Change …"
    assert tr("JETZT LÄUFT") == "NOW PLAYING"                # Ueberschriften in Grossbuchstaben
    assert tr("Etwas ganz Unbekanntes 123") == "Etwas ganz Unbekanntes 123"


def test_templates_and_parts(en):
    tr = en.tr
    assert tr("⬇ Lade … 45%") == "⬇ Loading … 45%"
    assert tr("🔎 Prüfe 3 Songs auf die Roblox-Regeln …") == "🔎 Checking 3 songs against the Roblox rules …"
    assert tr("⏺  5 Sekunden aufnehmen") == "⏺  Record 5 seconds"
    assert tr("♥ Zu Favoriten hinzugefügt: Mein Song") == "♥ Added to favorites: Mein Song"   # Songname bleibt
    assert tr("Zuletzt gesehen: gerade eben  ·  verbunden seit 01.02.2026").startswith("Last seen: just now")
    assert tr("Ich höre: aus") == "I hear: off"
    assert tr("Erkannt: Roblox") == "Detected: Roblox"


def test_multiline(en):
    out = en.tr("**Als Nächstes:**\n1. Foo (Wunsch von Bob)\n… und 3 weitere")
    assert out == "**Up next:**\n1. Foo (requested by Bob)\n… and 3 more"


def test_trf(en):
    assert en.trf("Taste: {}", "F9") == "Key: F9"
    assert en.trf("Fertig: {} von {} geladen", 2, 5) == "Done: 2 of 5 loaded"
    assert en.trf("Fehler: {}") == "Error: {}"
    assert i18n.L("Ja", "Yes") == "Yes"


def test_set_lang_rejects_unknown():
    old = i18n.LANG
    assert i18n.set_lang("fr") == "de"
    i18n.set_lang(old)


# ───────────── Sprache speichern / laden ─────────────
def test_resolve_and_config(tmp_path, monkeypatch):
    monkeypatch.setenv("CLEANVC_LANG", "en")
    assert i18n.system_lang() == "en"
    assert i18n.resolve(None) == "en"
    assert i18n.resolve("de") == "de"                     # gespeicherte Wahl gewinnt
    monkeypatch.setenv("CLEANVC_LANG", "de")
    assert i18n.resolve(None) == "de"
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({"lang": "en"}), encoding="utf-8")
    assert i18n.lang_from_config(str(p)) == "en"
    p.write_text("kaputt{", encoding="utf-8")
    assert i18n.lang_from_config(str(p)) == "de"           # kaputte Config -> Systemsprache (hier de)
    assert i18n.lang_from_config(str(tmp_path / "fehlt.json")) == "de"


def test_system_lang_from_locale(monkeypatch):
    monkeypatch.delenv("CLEANVC_LANG", raising=False)
    import locale
    monkeypatch.setattr(i18n.sys, "platform", "linux")
    monkeypatch.setattr(locale, "getlocale", lambda *a: ("de_AT", "UTF-8"))
    assert i18n.system_lang() == "de"
    monkeypatch.setattr(locale, "getlocale", lambda *a: ("en_US", "UTF-8"))
    assert i18n.system_lang() == "en"
    monkeypatch.setattr(locale, "getlocale", lambda *a: ("fr_FR", "UTF-8"))
    assert i18n.system_lang() == "en"


def test_set_language_saves_choice_and_rebuilds():
    cvapp = pytest.importorskip("cvapp")
    old = i18n.LANG
    i18n.set_lang("de")
    calls = []
    a = types.SimpleNamespace(cfg={}, ovm=None, tray=None, _remote_cache={"v": {"x": 1}})
    a._save = lambda: calls.append(("save", dict(a.cfg)))
    a._rebuild_keep = lambda tab: calls.append(("rebuild", tab))
    try:
        cvapp.App.set_language(a, "en")
        assert i18n.LANG == "en" and a.cfg["lang"] == "en"
        assert ("rebuild", "look") in calls and calls[0] == ("save", {"lang": "en"})
        assert a._remote_cache["v"]["lang"] == "en"
        calls.clear()
        cvapp.App.set_language(a, "en")                      # gleiche Sprache -> nur speichern
        assert calls == [("save", {"lang": "en"})]
        cvapp.App.set_language(a, "xx")                      # Unsinn -> nichts
        assert a.cfg["lang"] == "en"
    finally:
        i18n.set_lang(old)


def test_save_writes_lang_only_when_chosen():
    src = open(os.path.join(APP_DIR, "cvapp.py"), encoding="utf-8").read()
    assert 'cfg["lang"] = self.cfg["lang"]' in src
    assert 'i18n.set_lang(i18n.resolve(self.cfg.get("lang")))' in src


# ───────────── Tkinter-Haken ─────────────
def test_tk_options_hook(en):
    import tkinter as tk
    i18n.install_tk()
    opts = tk.Misc._options(None, {"text": "Speichern", "bg": "#000"})
    assert "Save" in opts and "#000" in opts
    i18n.set_lang("de")
    assert "Speichern" in tk.Misc._options(None, {"text": "Speichern"})


# ───────────── Handy-Seite + Discord-Bot ─────────────
def test_phone_page_language(en):
    import extras
    html = extras.page_html("en")
    assert '<html lang="en">' in html and "/*EN*/" not in html
    m = re.search(r"const EN=(\{.*?\});", html)
    d = json.loads(m.group(1))
    assert d["Nichts ausgewählt"] == "Nothing selected" and d["Alle"] == "All"
    assert "</script" not in m.group(1)
    assert '<html lang="de">' in extras.page_html("de")
    code, body, _ct, _c = extras.Remote(lambda: {}, lambda c, v: None).handle("/")
    assert code == 200 and '<html lang="en">' in body


def test_bot_replies_translated(en):
    import extras
    b = extras.BotBrain(lambda *a: None, lambda w: None, lambda: "Song X")
    de = b.handle("!np", dict(uid=1, who="A"))
    assert en.tr(de) == "🎧 Now playing: **Song X**"
    assert en.tr(b.help_text()).startswith("**CleanVC** 🎵\n`!play <song or link>` – request a song")
    custom = extras.bot_text("Yo {song} kommt gleich", "Lied")
    assert en.tr(custom) == custom                        # eigener Text des Nutzers bleibt unveraendert
    assert en.tr(extras.bot_text(extras.DEFAULT_WISH_MSG, "Lied")) == "🎵 Loading: **Lied**"


# ───────────── Abdeckung: alle deutschen UI-Texte im Woerterbuch ─────────────
GER = re.compile(r"[äöüÄÖÜß]|\b(und|oder|nicht|der|die|das|ein|eine|ist|mit|für|auf|aus|zu|wird|kein|keine|Fehler|"
                 r"Einstellungen|Musik|Mikro|bitte|Bitte|jetzt|hier|noch|Noch|alle|Alle|neu|Neu|Speichern|Laden|"
                 r"Abbrechen|Weiter|wählen|Wähle|Datei|Ordner|Lautstärke|Zensur|Hilfe|Verbindung|Aus|An|Lade|Prüfe|"
                 r"Songtext|Wörter|Sekunden|Minuten|gefunden|geladen|gespeichert|läuft|Mischpult|Statistik|"
                 r"Übersicht|Spiel|Handy|Geräte?|Warteschlange|Wunsch|Wünsche|löschen|Piepton|Stimme)\b")
UI_FILES = ("cvapp.py", "extras.py", "diagnose.py", "assistant.py", "stats.py", "core.py")
SKIP_CALLS = {"debug", "info", "warning", "error", "exception", "get", "pop", "setdefault", "startswith", "endswith",
              "replace", "split", "bind", "after", "compile", "search", "match", "sub", "findall", "fullmatch",
              "_write_log", "write"}


def _collect(path):
    tree = ast.parse(open(path, encoding="utf-8").read())
    skip = set()
    is_core, is_assist = path.endswith("core.py"), path.endswith("assistant.py")
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.Module)) and n.body and isinstance(n.body[0], ast.Expr):
            skip.add(id(n.body[0].value))                                          # Docstrings
        if isinstance(n, ast.JoinedStr):
            skip.update(id(v) for v in n.values)
        if isinstance(n, ast.Call):
            f = n.func
            name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
            if name in SKIP_CALLS or (isinstance(f, ast.Attribute) and getattr(f.value, "id", "") in ("_log", "re", "os")):
                for x in n.args:
                    skip.update(id(y) for y in ast.walk(x))
        if isinstance(n, (ast.Subscript, ast.Compare)):
            skip.update(id(y) for y in ast.walk(n))
        if isinstance(n, ast.Dict):
            for k in n.keys:
                if k is not None:
                    skip.update(id(y) for y in ast.walk(k))
        if (is_core and isinstance(n, (ast.List, ast.Set, ast.Tuple, ast.Dict))) or (is_assist and isinstance(n, ast.List)):
            skip.update(id(y) for y in ast.walk(n))           # Wortlisten / Regeln / Stichwoerter: nie uebersetzen
    out = []
    for n in ast.walk(tree):
        if id(n) in skip:
            continue
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            s = n.value
        elif isinstance(n, ast.JoinedStr):
            s = "".join(str(v.value) if isinstance(v, ast.Constant) else "{}" for v in n.values)
        else:
            continue
        if s.strip() and GER.search(s) and not re.search(r"\(\?|\\b|\[\^|\|", s) and "PAGE" not in s[:5]:
            if s.lstrip().startswith("<!DOCTYPE"):
                continue
            out.append(s)
    return out


def test_ui_text_coverage(en):
    found = []
    for f in UI_FILES:
        found += _collect(os.path.join(APP_DIR, f))
    found = sorted(set(found))
    missing = [s for s in found if en.tr(s) == s]
    cov = 1 - len(missing) / max(1, len(found))
    assert len(found) > 600
    assert cov >= 0.95, f"Abdeckung {cov:.1%}, fehlt z. B.: {missing[:30]}"


def test_translation_file_is_clean():
    with open(os.path.join(APP_DIR, "translations_en.json"), encoding="utf-8") as f:
        d = json.load(f)
    assert len(d) > 1000
    ph = re.compile(r"\{[^{}]*\}")
    for k, v in d.items():
        assert isinstance(v, str) and v.strip(), k
        assert len(ph.findall(k)) >= len([p for p in ph.findall(v) if not re.fullmatch(r"\{\d+\}", p)]), (k, v)
        assert not GER.search(v) or re.search(r"geil|Wixxer|Installieren\.bat|Sprache / Language|Deutsch", v), (k, v)
