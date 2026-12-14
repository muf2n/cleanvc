"""Übersicht (Dashboard), Aktivitaeten-Liste und Taskleisten-Befehle – ohne Tk-Fenster und ohne echtes pystray."""
import queue
import types

import numpy as np
import pytest

import core


class _Var:
    def __init__(self, v):
        self.v = v

    def get(self):
        return self.v

    def set(self, v):
        self.v = v


@pytest.fixture
def app():
    cvapp = pytest.importorskip("cvapp")
    App = cvapp.App

    class Fake:
        pass
    a = Fake()
    for name in [n for n in dir(App) if n.startswith(("_dash", "_act_", "_tray", "ACT_"))] + \
            ["_status_of", "_notify_bg", "_quit_app", "_handle"]:
        val = getattr(App, name)
        if isinstance(App.__dict__.get(name), staticmethod):
            setattr(a, name, val)
        else:
            setattr(a, name, val.__get__(a) if callable(val) else val)
    a.activity, a.hotq, a.tray, a._tray_last_note = [], queue.Queue(), None, 0.0
    a.player = core.Player()
    a.engine = core.Engine(a.player, core.VoiceFX())
    a.playlist, a.current, a.checks, a.censoring = [], -1, {}, set()
    a.T = dict(muted="#999999")
    for n, v in dict(mic_on=True, vol_mic=120, out_var="CABLE Input (VB-Audio Virtual Cable) [MME]",
                     rbx_guard=True, target="roblox", lock=True, rbx_rules=True, lc_mic=False, lc_app=True,
                     lc_dc=False, mic_ns=True).items():
        setattr(a, n, _Var(v))
    a._dash_proc = lambda: (2.5, 180.0)
    return a


def test_activity_list_keeps_newest_and_merges_progress(app):
    app._act_push("")                                 # leere Statuszeile wird ignoriert
    assert app.activity == []
    app._act_push("⬇ Lade Song 10 %", now=100)
    app._act_push("⬇ Lade Song 55 %", now=101)       # Fortschritt ersetzt die letzte Zeile
    assert len(app.activity) == 1 and app.activity[0][1].endswith("55 %")
    app._act_push("✔ Geladen: Song A", now=102)
    app._act_push("✔ Geladen: Song B", now=103)      # andere Meldung -> eigene Zeile
    assert [t for _, t in app.activity][-2:] == ["✔ Geladen: Song A", "✔ Geladen: Song B"]
    app._act_push("⬇ Lade Song 10 %", now=200)       # spaeter gleiche Art -> neue Zeile
    assert len(app.activity) == 4
    for k in range(50):
        app._act_push(f"Meldung Nummer {k}x{'y' * k}", now=300 + k * 10)
    assert len(app.activity) == app.ACT_MAX
    lines = app._act_lines(6)
    assert len(lines) == 6 and lines[0][1].startswith("Meldung Nummer 49")   # neueste zuerst
    assert len(lines[0][0]) == 5 and lines[0][0][2] == ":"                  # Uhrzeit HH:MM


def test_tray_commands_go_through_hotq(app):
    acts = app._tray_actions()
    cmds = [x[1] for x in acts if x]
    assert cmds == ["show", "play", "next", "mic", "tray_quit"]
    assert acts[-2] is None                          # Trennlinie vor "Beenden"
    for c in cmds:
        app._tray_fire(c)
    got = [app.hotq.get_nowait() for _ in cmds]
    assert got == [(c, None) for c in cmds]
    # "tray_quit" landet im Tk-Thread bei _quit_app -> echtes Beenden (nicht nur verstecken)
    closed = []
    app._really_quit = False
    app._close = lambda: closed.append(app._really_quit)
    app._is_foreground = lambda: True
    app._handle("tray_quit", None)
    assert closed == [True]


def test_tray_start_without_pystray_is_silent(app, monkeypatch):
    import builtins
    real = builtins.__import__

    def fake_import(name, *a, **k):
        if name == "pystray":
            raise ImportError("fehlt")
        return real(name, *a, **k)
    monkeypatch.setattr(builtins, "__import__", fake_import)
    app._tray_start()
    assert app.tray is None
    assert app._tray_notify("hallo") is False
    app._tray_stop()                                 # darf ohne Symbol nichts tun


def test_tray_start_with_fake_pystray(app, monkeypatch):
    import sys
    made = {}

    class Icon:
        HAS_NOTIFICATION = True

        def __init__(self, name, image, title, menu):
            made.update(name=name, image=image, menu=menu)
            self.notes, self.stopped = [], False

        def run(self):
            pass

        def notify(self, msg, title=None):
            self.notes.append(msg)

        def stop(self):
            self.stopped = True

    class Menu:
        SEPARATOR = "---"

        def __init__(self, *items):
            self.items = items

    def MenuItem(text, action, default=False):
        return types.SimpleNamespace(text=text, action=action, default=default)
    monkeypatch.setitem(sys.modules, "pystray", types.SimpleNamespace(Icon=Icon, Menu=Menu, MenuItem=MenuItem))
    app._tray_start()
    icon = app.tray
    assert isinstance(icon, Icon) and made["image"].size == (64, 64)
    items = made["menu"].items
    assert items[0].text == "Öffnen" and items[0].default and "---" in items
    items[1].action(icon, items[1])                  # Klick im Menue (pystray-Thread) -> nur in die Queue
    assert app.hotq.get_nowait() == ("play", None)
    # Benachrichtigung nur, wenn das Fenster nicht vorne ist
    app._is_foreground = lambda: True
    app._notify_bg("yt_done", ("p.mp3", "Mein Song", "playlist"))
    assert icon.notes == []
    app._is_foreground = lambda: False
    app._notify_bg("yt_done", ("p.mp3", "Mein Song", "playlist"))
    app._notify_bg("yt_done", ("p2.mp3", "Song 2", "playlist"))      # gleich danach: gedrosselt
    app._notify_bg("status", "egal")                                  # andere Befehle: nie
    assert icon.notes == ["⬇ Download fertig: Mein Song"]
    app._tray_last_note = 0
    app._notify_bg("update_done", {"version": "9.9"})
    assert "9.9" in icon.notes[-1]
    app._tray_stop()
    assert icon.stopped and app.tray is None


def test_dash_values(app):
    v = app._dash_values()
    assert v["title"] == "Nichts ausgewählt" and v["frac"] == 0 and not v["playing"]
    st = {k: (val, col) for k, _, val, col in v["status"]}
    assert st["mic"][0] == "an · 120 %"
    assert st["out"][0].startswith("CABLE Input") and "[MME]" not in st["out"][0]
    assert st["mode"][0] == "Roblox" and st["guard"][0] == "aktiv"
    assert st["conn"][0] == "aus" and st["bot"][0] == "aus"
    chips = dict(v["filters"])
    assert chips["🔒 Jugendfrei"] and chips["🎧 Zensur Spotify"] and not chips["🎙 Zensur Mikro"]
    assert chips["✨ Kein Effekt"] is False
    assert v["cpu"] == "2.5 %" and v["ram"] == "180 MB"
    assert v["level_txt"] == "–∞ dB" and v["level"] == 0
    # Song läuft, Discord-Modus, Effekt an, Verbindung läuft mit Pegel
    app.playlist, app.current = ["/x/Mein Song.mp3"], 0
    app.checks["/x/Mein Song.mp3"] = dict(flag=False)
    app.player.data = np.zeros((core.SR * 10, 2), np.float32)
    app.player.pos = core.SR * 5
    app.player.playing = True
    app.target.set("discord")
    app.mic_on.set(False)
    app.player.fx.mode = "nightcore"
    app.engine.streams = [object()]           # "Verbindung laeuft" ohne echte Geraete
    app.engine.levels["out"] = 0.5
    app._act_push("✔ Geladen: Mein Song")
    v = app._dash_values()
    st = {k: (val, col) for k, _, val, col in v["status"]}
    assert v["title"] == "Mein Song" and v["playing"] and v["frac"] == pytest.approx(0.5)
    assert v["t_now"] == "0:05" and v["t_len"] == "0:10"
    assert "jugendfrei" in v["song_status"]
    assert st["mic"][0] == "aus" and st["mode"][0] == "Discord" and st["guard"][0].startswith("an (")
    assert st["conn"][0] == "läuft"
    assert ("✨ Nightcore", True) in v["filters"]
    assert v["level_txt"] == "−6.0 dB" and v["level"] == pytest.approx(0.5)
    assert v["acts"][0][1] == "✔ Geladen: Mein Song"
