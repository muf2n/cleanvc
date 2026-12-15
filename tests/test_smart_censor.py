"""Smart Censor: eigene Woerter, Ausnahmen, Empfindlichkeit, Mehrsprachigkeit, Fehlalarm."""
import json
import queue
import types

import pytest

import core


@pytest.fixture(autouse=True)
def _reset_lists():
    core.set_word_lists([], [])
    core.set_sensitivity("normal")
    yield
    core.set_word_lists([], [])
    core.set_sensitivity("normal")


def idx(text):
    return core.bad_word_indices(text.split())


# ── Ausnahmen ──

def test_allow_wins_over_builtin_lists():
    assert core.is_bad_word("geil") and core.is_bad_word("Discord")
    core.set_word_lists([], ["geil", "discord"])
    assert not core.is_bad_word("geil")
    assert not core.is_bad_word("Discord!")
    assert idx("add me on discord") == {0, 1}     # „add me“ bleibt, discord nicht


def test_allow_wins_over_custom_and_swear():
    core.set_word_lists(["banane"], ["banane", "shit"])
    assert not core.is_bad_word("banane")
    assert not core.is_bad_word("Shit")
    assert core.is_bad_word("fuck")


def test_allow_phrase():
    core.set_word_lists([], ["go die"])
    assert idx("just go die") == set()


def test_allow_is_case_and_accent_insensitive():
    core.set_word_lists([], ["GEIL"])
    assert not core.is_bad_word("geil")


# ── eigene Woerter ──

def test_custom_single_word_and_forms():
    assert not core.is_bad_word("banane")
    core.set_word_lists(["Banane"], [])
    assert core.is_bad_word("banane")
    assert core.is_bad_word("Bananen,")
    assert not core.is_bad_word("bananenbrot")


def test_custom_phrase():
    core.set_word_lists(["du bist raus"], [])
    assert idx("hey du bist raus ok") == {1, 2, 3}
    assert idx("du bist cool") == set()


def test_custom_words_with_special_chars():
    # Review 4: Schluessel unter 3 Zeichen („c++“→„c“, „a.b“→„ab“) werden abgelehnt (sonst piept „a/an/as“)
    res = core.set_word_lists(["c++", "a.b", "x.y.z"], [])
    assert list(res.rejected) == ["c++", "a.b"]
    assert core.is_bad_word("x.y.z") and not core.is_bad_word("a.b")


def test_clean_word_list_robust():
    assert core.clean_word_list(None) == []
    assert core.clean_word_list(123) == []
    assert core.clean_word_list(["a", "A", "  ", 5, None, "b  c"]) == ["a", "b c"]
    assert core.clean_word_list("eins, zwei\ndrei") == ["eins", "zwei", "drei"]
    custom, allow = core.set_word_lists("xyz", {"bad": 1})
    assert custom == ["xyz"] and allow == []


def test_text_bad_spans_respects_lists():
    core.set_word_lists(["banane"], ["shit"])
    spans = core.text_bad_spans("oh shit eine Banane, fuck")
    assert [w for _, _, w in spans] == ["Banane,", "fuck"]


def test_lyric_bad_words_with_lists():
    core.set_word_lists(["banane"], ["discord"])
    swear, rbx = core.lyric_bad_words("join my discord, banane and snapchat", roblox=True)
    assert "banane" in swear
    assert "discord" not in rbx and "snapchat" in rbx


# ── Empfindlichkeit ──

def test_strict_catches_variants():
    for w in ("fuk", "phuck", "sh1t", "f*ck", "b!tch", "Wixxer", "verfickt"):
        core.set_sensitivity("normal")
        normal = core.is_bad_word(w)
        core.set_sensitivity("streng")
        assert core.is_bad_word(w), w
        # (seit 4.5 erkennen die grossen Sprachlisten manche Schreibweisen schon im Normal-Modus – das ist gewollt)


@pytest.mark.parametrize("w", ["class", "Sussex", "Dickens", "glass", "Assistent", "scunthorpe", "Mississippi",
                               "fake", "fuchs", "picture", "hello", "Tschüss", "passau"])
def test_strict_no_false_positives(w):
    core.set_sensitivity("streng")
    assert not core.is_bad_word(w)


def test_set_sensitivity_validates():
    assert core.set_sensitivity("quatsch") == "normal"
    assert core.min_prob("locker") == 0.6 and core.min_prob("normal") == 0.0


class _W:
    def __init__(self, word, start, end, probability):
        self.word, self.start, self.end, self.probability = word, start, end, probability


def test_live_censor_threshold():
    lc = core.LiveCensor(seconds=2, name="Test")
    words = [_W(" what", 0.0, 0.2, 0.9), _W(" fuck", 0.3, 0.5, 0.4), _W(" shit", 0.6, 0.8, 0.95)]
    assert [h[2] for h in lc.pick_hits(words)] == [" fuck", " shit"]          # normal
    lc = core.LiveCensor(seconds=2, name="Test", min_prob=core.min_prob("locker"))
    assert [h[2] for h in lc.pick_hits(words)] == [" shit"]                    # locker: nur sichere
    words[2].probability = None
    assert [h[2] for h in lc.pick_hits(words)] == [" shit"]


def test_live_censor_hotwords_include_custom():
    core.set_word_lists(["banane", "zwei worte"], [])
    hw = core.LiveCensor(seconds=2).hot_words()
    assert "banane" in hw and "zwei worte" not in hw


# ── Mehrsprachigkeit ──

@pytest.mark.parametrize("w", ["FUCK", "Fück", "fuuuuck", "SCHEISSE", "Scheiße", "ŞİKTİR", "siktir", "amk",
                               "orospu", "piç", "verfickt", "gefickt", "abgefuckt", "bullshit", "dumbass", "Hurensohn"])
def test_multilingual_detected(w):
    assert core.is_bad_word(w)


@pytest.mark.parametrize("w", ["pic", "Amina", "Pässe", "Hölle", "Fuchs", "Ampel", "Sikh"])
def test_multilingual_no_false_positive(w):
    assert not core.is_bad_word(w)


# ── Fehlalarm-Ablauf ──

def test_add_allow_word_strips_markers_and_dedupes():
    allow, k = core.add_allow_word("Discord (Songtext)", [])
    assert k == "discord" and allow == ["discord"]
    allow, k = core.add_allow_word("DISCORD!", allow)
    assert allow == ["discord"]
    assert core.add_allow_word("  ", []) == ([], "")


def test_false_alarm_flow(tmp_path, monkeypatch):
    cvapp = pytest.importorskip("cvapp")
    App = cvapp.App
    # Review 4: „Fehlalarm“ fragt jetzt nach – hier mit „Ja“ beantworten
    monkeypatch.setattr(cvapp.messagebox, "askyesno", lambda *a, **k: True)

    class Fake:
        pass
    a = Fake()
    for n in ("_add_cen_log", "_save_cen_log", "_cen_log_for_file", "cen_false_alarm"):
        setattr(a, n, getattr(App, n).__get__(a))
    a.CEN_LOG = str(tmp_path / "zensur.json")
    a.cen_log, a._cl_job = [], None
    a.after = lambda ms, f: None
    a.after_cancel = lambda j: None
    a._render_cen_log = a._render_word_lists = lambda: None
    saved = []
    a._save = lambda: saved.append(list(core.ALLOW_WORDS))
    a.status_txt = types.SimpleNamespace(set=lambda t: None)

    # Live-Zensur meldet ein Wort -> Verlauf
    lc = core.LiveCensor(seconds=2, name="Mikro")
    lc.on_hit = lambda src, word, sure: a._add_cen_log(src, word, sure)
    lc._report(0, " Discord,", 0.4)
    e = a.cen_log[-1]
    assert e["w"] == core.censor("Discord,") and e["raw"] == "Discord,"
    # Datei: nur maskiert
    a._save_cen_log()
    with open(a.CEN_LOG, encoding="utf-8") as f:
        on_disk = json.load(f)
    assert "raw" not in on_disk[0] and on_disk[0]["w"].startswith("D*")
    # Fehlalarm -> Ausnahme -> nie wieder gepiept
    assert core.is_bad_word("discord")
    assert a.cen_false_alarm(e) is True
    assert core.ALLOW_WORDS == ["discord"] and saved
    assert e["fa"] is True
    assert not core.is_bad_word("Discord")
    # nach Neustart (aus Datei geladen) gibt es kein echtes Wort mehr -> kein Fehlalarm moeglich
    assert a.cen_false_alarm(on_disk[0]) is False
