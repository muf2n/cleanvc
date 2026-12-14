"""🧭 Hilfe: regelbasierte Vorschlaege fuer jedes Problem."""
import types

import pytest

import assistant

BASE = dict(running=True, mic_on=True, mic_vol=100, music_vol=55, mon="Kopfhörer (Realtek) [MME]", mon_vol=60,
            mon_voice=False, out="CABLE Input (VB-Audio Virtual Cable) [MME]", target="roblox", rbx_guard=True,
            rbx_rules=True, auto_censor=True, lc_app=False, lc_dc=False, lc_mic=True, lc_speed="fast",
            cen_sens="normal", cen_mode="beep", cen_vol=50, hear_beep=True, mic_ns=True, stable=True, boost=0,
            duck=True, diag=[])


def st(**kw):
    d = dict(BASE)
    d.update(kw)
    return d


def actions(res):
    return {(t["action"], t["value"]) for t in res["tips"] if t["action"]}


def test_every_problem_has_advice_and_known_actions():
    for key, title, _ in assistant.PROBLEMS:
        res = assistant.advise(key, BASE)
        assert res["key"] == key and res["title"] == title and res["explain"] and res["tips"]
        for t in res["tips"]:
            assert t["action"] is None or t["action"] in assistant.ACTIONS


def test_match_titles_and_freetext():
    for key, title, _ in assistant.PROBLEMS:
        assert assistant.match_problem(title) == key
    cases = {
        "meine freunde hören mich doppelt": "double",
        "es gibt ein Echo": "double",
        "die Musik ist viel zu leise für die anderen": "music_quiet",
        "ich höre die musik nicht": "no_monitor",
        "der piepton kommt bei discord nicht an": "beep_discord",
        "ein Schimpfwort ist durchgerutscht": "missed_word",
        "es rauscht total": "noise",
        "mein VC wurde gesperrt": "rbx_ban",
        "update geht nicht": "update",
        "in der Schule ist youtube blockiert": "school_wifi",
        "freunde hören mich nicht": "silent",
    }
    for text, key in cases.items():
        assert assistant.match_problem(text) == key, text
    assert assistant.match_problem("") is None
    assert assistant.match_problem("blablub") is None
    assert assistant.advise(None, BASE)["key"] is None


def test_double_voice():
    res = assistant.advise("double", st(mon="CABLE Input (VB-Audio) [MME]", mon_voice=True))
    assert ("mon_off", None) in actions(res) and ("mon_voice_off", None) in actions(res)
    text = " ".join(t["text"] for t in res["tips"])
    assert "zweimal" in text and "Abhören" in text
    assert not actions(assistant.advise("double", BASE))


def test_music_quiet():
    res = assistant.advise("music_quiet", st(music_vol=11))
    assert ("music_vol", 60) in actions(res)            # Roblox-Schutz: hoechstens 60
    assert ("target", "discord") in actions(res)
    res = assistant.advise("music_quiet", st(music_vol=11, target="discord"))
    assert ("music_vol", 85) in actions(res)
    res = assistant.advise("music_quiet", st(music_vol=11, running=False))
    assert res["tips"][0]["action"] == "start"
    res = assistant.advise("music_quiet", st(music_vol=90, target="discord"))
    assert any(t["ok"] for t in res["tips"])


def test_no_monitor():
    assert ("open_tab", "conn") in actions(assistant.advise("no_monitor", st(mon="(aus)")))
    assert ("mon_vol", 60) in actions(assistant.advise("no_monitor", st(mon_vol=5)))
    assert ("open_tab", "conn") in actions(assistant.advise("no_monitor", st(mon="CABLE Input [MME]")))


def test_beep_discord():
    res = assistant.advise("beep_discord", st(cen_vol=20))
    text = " ".join(t["text"] for t in res["tips"])
    assert "Krisp" in text
    assert ("cen_vol", 70) in actions(res) and ("cen_mode", "silence") in actions(res)


def test_missed_word():
    res = assistant.advise("missed_word", st(auto_censor=False, cen_sens="locker", rbx_rules=False, lc_mic=False,
                                             lc_app=True))
    a = actions(res)
    assert {("auto_censor", True), ("cen_sens", "normal"), ("rbx_rules", True), ("lc_mic", True),
            ("lc_speed", "normal"), ("open_tab", "censor")} <= a
    assert ("cen_sens", "streng") in actions(assistant.advise("missed_word", BASE))


def test_noise():
    a = actions(assistant.advise("noise", st(mic_ns=False, mic_vol=190, stable=False, boost=2, music_vol=150)))
    assert {("mic_ns", True), ("mic_vol", 100), ("stable", True), ("boost_off", None), ("music_vol", 85)} <= a
    assert not actions(assistant.advise("noise", BASE))


def test_roblox_ban():
    res = assistant.advise("rbx_ban", st(rbx_guard=False, rbx_rules=False, lc_mic=False, music_vol=80))
    a = actions(res)
    assert {("target", "discord"), ("rbx_guard", True), ("rbx_rules", True), ("lc_mic", True), ("music_vol", 50)} <= a
    assert "Störung" in res["explain"]
    assert ("target", "discord") not in actions(assistant.advise("rbx_ban", st(target="discord")))


def test_silent():
    a = actions(assistant.advise("silent", st(running=False, mic_on=False, out="Lautsprecher (Realtek)")))
    assert {("start", None), ("mic_on", True), ("open_tab", "conn"), ("diagnose", None)} <= a


def test_update_and_school_wifi_use_diagnose():
    a = actions(assistant.advise("update", BASE))
    assert ("diagnose", None) in a and ("update", None) in a
    diag = [("warn", "Internet: GitHub", "nicht erreichbar"), ("ok", "Internet: YouTube", "ok"),
            ("warn", "Internet: Songtexte (lrclib)", "nicht erreichbar")]
    res = assistant.advise("update", st(diag=diag))
    assert "GitHub" in res["tips"][0]["text"] and ("diagnose", None) not in actions(res)
    res = assistant.advise("school_wifi", st(diag=diag))
    assert "GitHub" in res["tips"][0]["text"] and "lrclib" in res["tips"][0]["text"]
    assert "YouTube" not in res["tips"][0]["text"]
    assert "Hotspot" in " ".join(t["text"] for t in res["tips"])


def test_robust_against_bad_state():
    for key, _, _ in assistant.PROBLEMS:
        assistant.advise(key, dict(music_vol="x", mic_vol=None, diag=[None, ("warn",)], mon=None))
        assistant.advise(key, None)


# ── App: „Übernehmen“ erst nach Klick ──

class _Var:
    def __init__(self, v):
        self.v = v

    def get(self):
        return self.v

    def set(self, v):
        self.v = v


def test_app_apply_only_on_click():
    cvapp = pytest.importorskip("cvapp")
    import core
    App = cvapp.App

    class Fake:
        pass
    a = Fake()
    for n in ("_assist_state", "assist_apply", "assist_ask", "_guard_on"):
        setattr(a, n, getattr(App, n).__get__(a))
    a.RBX_MAX_VOL = App.RBX_MAX_VOL
    a.player = core.Player()
    a.engine = core.Engine(a.player, core.VoiceFX())
    for n, v in dict(vol_music=11, vol_mic=100, vol_mon=60, mic_on=True, mon_var="x", mon_voice=False,
                     out_var="CABLE Input", target="roblox", rbx_guard=True, rbx_rules=True, auto_censor=True,
                     lc_app=False, lc_dc=False, lc_mic=False, lc_speed="fast", cen_sens="normal", cen_mode="beep",
                     cen_vol=50, hear_beep=True, mic_ns=True, stable=True, boost=0, duck=True).items():
        setattr(a, n, _Var(v))
    calls = []
    a._save = lambda: calls.append("save")
    a._render_assist = lambda: None
    a.status_txt = types.SimpleNamespace(set=lambda t: calls.append(t))
    # Fragen aendert nichts
    assert a.assist_ask("Musik zu leise für Freunde") == "music_quiet"
    assert a.vol_music.get() == 11 and not calls
    res = assistant.advise(a.assist_key, a._assist_state())
    tip = next(t for t in res["tips"] if t["action"] == "music_vol")
    # Klick -> uebernommen (Roblox-Schutz begrenzt auf 60)
    assert a.assist_apply(tip["action"], 90) is True
    assert a.vol_music.get() == 60 and a.player.volume == pytest.approx(0.6) and "save" in calls
    a.assist_apply("mon_vol", 70)
    assert a.engine.mon_vol == pytest.approx(0.7)
    assert a.assist_apply("unbekannt", 1) is False
    assert a.assist_apply("cen_sens", "quatsch") is False
