"""Tests zu Code-Review 4: Ausnahmen in der Songtext-Pruefung, eigene Woerter mit Sonderzeichen, „schwänzen“,
Streng-Modus-Fehlalarme, fehlendes stats.py, Thread-Sicherheit Live-Zensur, Statistik aus, Smart-Queue im
Hintergrund, Rueckfrage bei „Fehlalarm“, Statistik beim Update-Neustart."""
import os
import queue
import subprocess
import sys
import threading
import time
import types

import numpy as np
import pytest

import core

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(autouse=True)
def _reset_lists():
    core.set_word_lists([], [])
    core.set_sensitivity("normal")
    yield
    core.set_word_lists([], [])
    core.set_sensitivity("normal")


def _idx(text):
    return core.bad_word_indices(text.split())


class _Var:
    def __init__(self, value=None, **k):
        self.v = value

    def get(self):
        return self.v

    def set(self, v):
        self.v = v


def _bind(obj, cls, *names):
    for n in names:
        if isinstance(cls.__dict__.get(n), staticmethod):
            setattr(obj, n, getattr(cls, n))
        else:
            setattr(obj, n, getattr(cls, n).__get__(obj))


@pytest.fixture
def cvapp():
    return pytest.importorskip("cvapp")


# ───────────── 1) Ausnahme gibt nur das ganze Wort frei – Songtext und live gleich ─────────────
def test_allow_core_word_keeps_longer_forms_in_lyrics_and_live():
    core.set_word_lists([], ["fuck", "shit"])
    swear, _ = core.lyric_bad_words("what the fucking hell, so shitty", roblox=False)
    assert any(w.startswith("fuck") for w in swear) and any(w.startswith("shit") for w in swear)
    assert _idx("what the fucking hell so shitty") == {2, 5}
    # das erlaubte Wort selbst bleibt frei
    assert core.lyric_bad_words("fuck it", roblox=False)[0] == set()
    assert _idx("fuck it") == set()


def test_allow_exact_longer_form_only_frees_that_word():
    core.set_word_lists([], ["fucking"])
    assert core.lyric_bad_words("fucking great", roblox=False)[0] == set()
    assert _idx("fucking great") == set()
    swear, _ = core.lyric_bad_words("fuck this, fucked up", roblox=False)
    assert swear == {"fuck"}
    assert _idx("fuck this fucked up") == {0, 2}


def test_lyrics_and_live_agree():
    core.set_word_lists([], ["fuck"])
    for text in ("fucking", "fuck", "motherfucker", "shitty"):
        lyr = bool(core.lyric_bad_words(text, roblox=False)[0])
        live = bool(_idx(text))
        assert lyr == live, text


# ───────────── 2) Eigene Woerter mit Sonderzeichen ─────────────
def test_word_key_translates_leet():
    assert core.word_key("a$$") == "ass"
    assert core.word_key("$hit") == "shit"
    assert core.word_key("sh!t") == "shit"
    assert core.word_key("Discord!") == "discord"      # „!“ am Ende bleibt Satzzeichen
    assert core.word_key("b1tch") == "bitch"


def test_custom_special_words_do_not_shrink():
    res = core.set_word_lists(["a$$", "$hit", "(?i)", "x"], [])
    custom, allow = res
    assert custom == ["a$$", "$hit"] and allow == []
    assert set(res.rejected) == {"(?i)", "x"}
    for harmless in ("a", "an", "as", "hit", "i"):
        assert not core.is_bad_word(harmless), harmless
    assert core.is_bad_word("ass") and core.is_bad_word("a$$")
    assert core.lyric_bad_words("such a$$ move", roblox=False)[0]


def test_word_list_change_shows_rejected_hint(cvapp):
    a = types.SimpleNamespace()
    _bind(a, cvapp.App, "word_list_change")
    msgs = []
    a.status_txt = types.SimpleNamespace(set=msgs.append)
    a._save = a._render_word_lists = lambda: None
    new = a.word_list_change("custom", add="(?i), banane")
    assert new == ["banane"]
    assert msgs and "zu kurz/ungültig" in msgs[-1] and "(?i)" in msgs[-1]


# ───────────── 3) „schwänzen“ ist kein „Schwanz“ ─────────────
@pytest.mark.parametrize("w", ["schwänzen", "schwänzt", "Schwänze", "geschwänzt", "schwänzte", "SCHWÄNZEN"])
def test_schwaenzen_not_censored(w):
    assert not core.is_bad_word(w)
    core.set_sensitivity("streng")
    assert not core.is_bad_word(w)


def test_umlaut_fix_keeps_real_hits():
    assert core.is_bad_word("Schwanz")
    assert core.is_bad_word("arschlöcher") and core.is_bad_word("Arschlöcher")
    for w in ("Fück", "ŞİKTİR", "Scheiße"):
        assert core.is_bad_word(w), w
    assert core.lyric_bad_words("wir schwänzen heute die Schule", roblox=False)[0] == set()


# ───────────── 4) Streng-Modus-Fehlalarme ─────────────
@pytest.mark.parametrize("w", ["Fiktion", "fiktiv", "Fukushima", "Fukuoka", "Puss", "Leann", "Science-Fiktion"])
def test_strict_no_false_alarms(w):
    core.set_sensitivity("streng")
    assert not core.is_bad_word(w)


@pytest.mark.parametrize("w", ["fuk", "fukk", "fuking", "phuck", "Kacke", "fikt", "fikken", "ffuck", "sh1t", "Wixxer"])
def test_strict_wanted_hits_stay(w):
    core.set_sensitivity("streng")
    assert core.is_bad_word(w)


def test_strict_lyrics_puss_in_boots():
    core.set_sensitivity("streng")
    assert core.lyric_bad_words("Puss in Boots and Leann", roblox=False)[0] == set()


# ───────────── 5) stats.py fehlt ─────────────
def test_cvapp_imports_without_stats_module():
    code = ("import sys; sys.modules['stats'] = None; sys.path.insert(0, %r); import cvapp; "
            "assert cvapp.cvstats is None; print('ok')" % APP_DIR)
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60, cwd=APP_DIR,
                       env=dict(os.environ, HOME=os.environ.get("HOME", "/tmp")))
    assert r.returncode == 0 and "ok" in r.stdout, r.stderr[-800:]


def test_stats_page_and_counting_without_module(cvapp, monkeypatch):
    monkeypatch.setattr(cvapp, "cvstats", None)
    monkeypatch.setattr(cvapp.tk, "BooleanVar", _Var)
    monkeypatch.setattr(cvapp.tk, "StringVar", _Var)
    a = types.SimpleNamespace(stats={})
    _bind(a, cvapp.App, "_st_enabled", "_st_init", "_st_tick", "_st_count", "_st_flush", "_st_render",
          "_st_toggle", "_st_clear", "_stats_tick", "_restart_app")
    a._st_init()
    assert a._st_enabled() is False
    a.player = types.SimpleNamespace(playing=True, data=None)
    a.playlist, a.current, a.game = ["x.mp3"], 0, {"game": "Roblox"}
    a.checks = {}
    a._st_last_t = time.time() - 30
    a._st_tick()
    a._st_count("play", "x.mp3")
    a._st_flush()
    a._st_toggle()
    a._st_clear()
    a._stats_tick()
    a._stats_tick()
    assert a.stats == {}
    texts = []
    inner = types.SimpleNamespace(winfo_exists=lambda: True, winfo_children=lambda: [])
    a._st_inner, a.T = inner, {"panel": "#000"}
    a.lbl = lambda parent, text="", *x, **k: (texts.append(text), types.SimpleNamespace(pack=lambda **kw: None))[1]
    a._st_render()
    assert any("Statistik-Modul fehlt" in t and "Update nochmal laden" in t for t in texts)


# ───────────── 6) Thread-Sicherheit / Worker stirbt nicht ─────────────
def test_lists_swapped_concurrently_no_errors():
    errors, stop = [], threading.Event()

    def swapper():
        i = 0
        while not stop.is_set():
            if i % 2:
                core.set_word_lists(["banane", "zwei worte"], ["go die", "geil"])
            else:
                core.set_word_lists([], [])
            i += 1

    def reader():
        try:
            for _ in range(3000):
                core.is_bad_word("banane")
                core.is_allowed("geil")
                core.bad_word_indices(["go", "die", "zwei", "worte"])
                core.lyric_bad_words("banane go die", roblox=False)
        except Exception as e:      # pragma: no cover - darf nicht passieren
            errors.append(e)

    t = threading.Thread(target=swapper, daemon=True)
    t.start()
    try:
        reader()
    finally:
        stop.set()
        t.join(5)
    assert errors == []


def test_is_allowed_reads_globals_once(monkeypatch):
    """Wird _ALLOW_PHRASE_RE zwischen Pruefung und Benutzung auf None gesetzt, darf nichts knallen."""
    class Flip:
        def fullmatch(self, k):
            return None

        def __bool__(self):
            core._ALLOW_PHRASE_RE = None      # simuliert den Tk-Thread, der gerade neu setzt
            return True
    monkeypatch.setattr(core, "_ALLOW_PHRASE_RE", Flip())
    assert core.is_allowed("hallo") is False


class _W:
    def __init__(self, word, start, end):
        self.word, self.start, self.end, self.probability = word, start, end, 1.0


def _run_worker(monkeypatch, lc, rounds=3, timeout=8.0):
    class Model:
        def transcribe(self, audio, **kw):
            return [types.SimpleNamespace(words=[_W(" fuck", 0.5, 0.8)])], None
    monkeypatch.setattr(core, "_whisper_model", lambda progress, name="small": Model())
    lc.enabled = True
    th = threading.Thread(target=lc._worker, args=(lambda m: None,), daemon=True)
    th.start()
    noise = (np.random.default_rng(1).standard_normal((core.SR // 2, 2)) * 0.3).astype(np.float32)
    t0 = time.time()
    while time.time() - t0 < timeout and lc._calls < rounds:
        lc.write(noise)
        time.sleep(0.05)
    lc.enabled = False
    th.join(5)
    return th


def test_worker_survives_pick_hits_error(monkeypatch):
    lc = core.LiveCensor(seconds=12, win=2.0, step=0.5, name="Test")
    lc._calls = 0
    orig = lc.pick_hits

    def flaky(words, start_abs=0):
        lc._calls += 1
        if lc._calls == 1:
            raise AttributeError("'NoneType' object has no attribute 'fullmatch'")
        return orig(words, start_abs)
    lc.pick_hits = flaky
    th = _run_worker(monkeypatch, lc)
    assert lc._calls >= 2 and not th.is_alive()


def test_worker_survives_errors_elsewhere_in_loop(monkeypatch):
    lc = core.LiveCensor(seconds=12, win=2.0, step=0.5, name="Test")
    lc._calls = 0

    def boom(*a):
        lc._calls += 1
        raise RuntimeError("Verlauf kaputt")
    lc._report = boom
    lc.pick_hits = lambda words, start_abs=0: [(lc.wabs + core.SR * 5 + lc._calls * core.SR * 2,
                                                lc.wabs + core.SR * 6 + lc._calls * core.SR * 2, "fuck", 1.0)]
    th = _run_worker(monkeypatch, lc)
    assert lc._calls >= 2 and not th.is_alive()


# ───────────── 7) Alte Statistik zaehlt nicht, wenn „Statistik sammeln“ aus ist ─────────────
def _stats_obj(cvapp, on):
    a = types.SimpleNamespace(stats={}, st_data={"on": on}, checks={}, playlist=["x.mp3"], current=0)
    a.player = types.SimpleNamespace(playing=True, data=None)
    _bind(a, cvapp.App, "_st_enabled", "_stats_tick")
    return a


def test_old_stats_tick_respects_switch(cvapp, monkeypatch):
    if cvapp.cvstats is None:
        pytest.skip("stats.py fehlt")
    a = _stats_obj(cvapp, False)
    a._st_last = time.time() - 1
    a._stats_tick()
    assert a.stats == {}
    b = _stats_obj(cvapp, True)
    b._st_last = time.time() - 1
    b._stats_tick()
    assert b.stats.get("x.mp3", {}).get("secs", 0) > 0


# ───────────── 8) Smart Queue: keine Tag-Lesungen im Tk-Thread ─────────────
def test_artist_of_never_reads_tags_in_tk_thread(cvapp, monkeypatch):
    calls = []
    monkeypatch.setattr(core.mutagen, "File", lambda p: calls.append(p))
    a = types.SimpleNamespace(coverq=queue.Queue())
    _bind(a, cvapp.App, "_artist_of", "_artist_from_tags")
    songs = [f"/m/song{i}.mp3" for i in range(600)]
    t0 = time.time()
    for p in songs:
        assert a._artist_of(p) == ""
    assert calls == [] and time.time() - t0 < 1.0
    assert a.coverq.qsize() == 600
    a._artist_of(songs[0])                    # nicht doppelt einreihen
    assert a.coverq.qsize() == 600
    assert a._artist_of("/m/Drake - Hotline Bling.mp3") == core.artist_from_name("/m/Drake - Hotline Bling.mp3")


def test_cover_worker_fills_artist_cache(cvapp, monkeypatch):
    tag = types.SimpleNamespace(text=["Daft Punk"])
    mf = types.SimpleNamespace(tags={"TPE1": tag})
    monkeypatch.setattr(core.mutagen, "File", lambda p: mf)
    a = types.SimpleNamespace(coverq=queue.Queue(), hotq=queue.Queue(), durs={})
    _bind(a, cvapp.App, "_artist_of", "_artist_from_tags", "_cover_worker")
    assert a._artist_of("/m/track01.mp3") == ""
    threading.Thread(target=a._cover_worker, daemon=True).start()
    t0 = time.time()
    while "/m/track01.mp3" not in a.__dict__.get("_artist_tags", {}) and time.time() - t0 < 3:
        time.sleep(0.02)
    assert a._artist_of("/m/track01.mp3") == core.norm_artist("Daft Punk")
    assert a.hotq.empty()                       # Kuenstler-Auftraege loesen kein Neuzeichnen aus


# ───────────── 9) „Fehlalarm“ fragt nach ─────────────
def _fa_obj(cvapp):
    a = types.SimpleNamespace(cen_log=[])
    _bind(a, cvapp.App, "cen_false_alarm")
    a._save = a._render_cen_log = a._render_word_lists = lambda: None
    a.msgs = []
    a.status_txt = types.SimpleNamespace(set=a.msgs.append)
    return a


def test_false_alarm_asks_with_masked_word(cvapp, monkeypatch):
    asked = []
    monkeypatch.setattr(cvapp.messagebox, "askyesno", lambda *x, **k: (asked.append(x[1]), False)[1])
    a = _fa_obj(cvapp)
    e = {"raw": "fuck", "w": core.censor("fuck")}
    assert a.cen_false_alarm(e) is False
    assert core.ALLOW_WORDS == [] and core.is_bad_word("fuck")
    assert asked and "„f***“ wirklich nie mehr piepen?" in asked[0] and "fuck" not in asked[0]


def test_false_alarm_yes_adds_and_explains_undo(cvapp, monkeypatch):
    monkeypatch.setattr(cvapp.messagebox, "askyesno", lambda *x, **k: True)
    a = _fa_obj(cvapp)
    e = {"raw": "Discord,", "w": core.censor("Discord,")}
    a.cen_log.append(e)
    assert a.cen_false_alarm(e) is True
    assert core.ALLOW_WORDS == ["discord"] and e["fa"] is True
    assert "Ausnahmen" in a.msgs[-1] and "discord" not in a.msgs[-1]


# ───────────── 10) Update-Neustart speichert die Statistik ─────────────
def test_restart_flushes_stats(cvapp, monkeypatch):
    popen = []
    monkeypatch.setattr(subprocess, "Popen", lambda *x, **k: popen.append(x))
    monkeypatch.setattr(cvapp, "_release_single", lambda: None)
    for flush_ok in (True, False):
        a = types.SimpleNamespace()
        _bind(a, cvapp.App, "_restart_app")
        flushed = []

        def flush(ok=flush_ok):
            flushed.append(1)
            if not ok:
                raise OSError("Platte voll")
        a._st_flush = flush
        a._save = a._dash_shutdown = a.destroy = lambda: None
        stop = types.SimpleNamespace(stop=lambda: None)
        a.appcap = a.dccap = a.engine = stop
        a._restart_app()
        assert flushed == [1]
    assert len(popen) == 2                     # Neustart passiert auch, wenn das Speichern scheitert
