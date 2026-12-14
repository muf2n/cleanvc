"""Tests zu Code-Review 3: XSS Handy-Seite, Rate-Limit pro IP, Discord-Besitzer, kaputte Configs,
'Alle Songs', Reihenfolge Spiel-Profil, kein Tk-Zugriff im HTTP-Thread."""
import io
import json
import math
import queue
import re
import types

import pytest

import core
import extras


class _Var:
    def __init__(self, v):
        self.v = v

    def get(self):
        return self.v

    def set(self, v):
        self.v = v


def _bind(obj, cls, *names):
    for n in names:
        setattr(obj, n, getattr(cls, n).__get__(obj))


# ───────────── 1) XSS auf der Handy-Seite ─────────────
def test_page_escapes_everything_inserted_into_html():
    js = extras.PAGE
    # sig/Token/Index gehen nur noch encodiert in die Cover-URL
    assert "'&s='+d.sig" not in js and "'&s='+ue(" in js
    assert "t='+T+" not in js and "?t='+ue(T)" in js
    assert "url(/api/cover" not in js                       # nie mehr unquotiertes url(...) im Attribut
    assert "const ue=" in js and "encodeURIComponent" in js
    # Zahlen gehen ueber num(), Mischpult-Schluessel ueber key()
    for raw in ("'+d.total+'", "'+p.c+'", "'+s.i+'", "'+x.max+'"):
        assert raw not in js, raw
    assert "key(x.k)" in js
    # jede Texteinsetzung in innerHTML laeuft ueber esc()
    for field in ("s.n", "s.d||''", "p.n", "b", "x.n"):
        assert f"esc({field})" in js, field


def test_remote_state_sig_has_no_playlist_name(monkeypatch):
    cvapp = pytest.importorskip("cvapp")
    App = cvapp.App
    a = types.SimpleNamespace()
    _bind(a, App, "_remote_state", "_remote_vis", "_remote_cover", "_is_explicit", "_game_text")
    evil = "x')\"><img src=x onerror=alert(1)>"
    a._visible = lambda: [0, 1]
    a.playlist = ["/m/a.mp3", "/m/b.mp3"]
    a.current, a.durs, a.sounds, a.view, a.game = 1, {}, [], evil, None
    a.lock, a.vol_music, a.mic_on, a.shuffle, a.loop = _Var(False), _Var(80), _Var(True), _Var(False), _Var(True)
    a.player = types.SimpleNamespace(playing=False, data=None)
    a.checks = {}
    monkeypatch.setattr(cvapp, "extras", None)
    st = a._remote_state()
    assert re.fullmatch(r"[0-9a-f]{12}", st["sig"])
    assert evil not in st["sig"]
    a.view = "andere"
    assert a._remote_state()["sig"] != st["sig"]           # Wechsel der Ansicht aendert sig trotzdem
    # 9) Cover-Pfade sind vorberechnet, _remote_cover liest nur die Liste (kein Tk im HTTP-Thread)
    a._visible = lambda: (_ for _ in ()).throw(AssertionError("Tk-Zugriff im HTTP-Thread"))
    assert a._remote_cover("1") == core._cover_file("/m/b.mp3")
    assert a._remote_cover("5") is None and a._remote_cover("-1") is None and a._remote_cover("x") is None


# ───────────── 2) Rate-Limit pro Client-IP, Loopback nie gesperrt ─────────────
def test_rate_limit_per_ip_and_loopback_free():
    r = extras.Remote(lambda: {}, lambda c, v: None)
    for _ in range(r.LOCK_FAILS):
        assert r.check_key("falsch", "10.0.0.5") is False
    assert r.check_key(r.key, "10.0.0.5") is None                # gesperrt
    assert r.pair(r.key, "", "10.0.0.5")[0] == 429
    assert r.check_key(r.key, "10.0.0.6") is True                # andere IP nicht betroffen
    for ip in ("127.0.0.1", "::1"):
        for _ in range(r.LOCK_FAILS * 3):
            r.check_key("falsch", ip)
        assert r.check_key(r.key, ip) is True                    # PC selbst nie gesperrt
    assert "127.0.0.1" not in r._fails and "::1" not in r._fails
    # Stream-Deck-Link vom PC geht trotz vieler Fehlversuche
    for _ in range(r.LOCK_FAILS * 2):
        r.handle("/api/cmd?k=falsch&c=play", ip="127.0.0.1")
    assert r.handle(f"/api/cmd?k={r.key}&c=play", ip="127.0.0.1")[0] == 200


@pytest.fixture
def server():
    r = extras.Remote(lambda: {"songs": []}, lambda c, v: None, port=0, host="127.0.0.1")
    assert r.start()
    yield r
    r.stop()


def _get(port, path):
    import urllib.error
    import urllib.request
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://127.0.0.1:{port}{path}", timeout=5) as resp:
            return resp.status
    except urllib.error.HTTPError as e:
        return e.code


def test_rate_limit_server_never_locks_this_pc(server):
    for _ in range(server.LOCK_FAILS + 2):
        assert _get(server.port, "/api/pair?k=falsch") == 403
    assert _get(server.port, f"/api/pair?k={server.key}") == 200      # echtes Koppeln geht weiter
    assert _get(server.port, f"/api/cmd?k={server.key}&c=play") == 200


# ───────────── 3) Discord-Besitzer nur per Benutzername / ID ─────────────
def _user(uid, name, display):
    return types.SimpleNamespace(id=uid, name=name, display_name=display, bot=False)


def test_owner_only_by_username_not_nickname():
    assert extras.owner_match(_user(1, "muf2n", "Muf"), "Muf2n")
    assert extras.owner_match(_user(1, "muf2n", "x"), " @muf2n ")
    assert not extras.owner_match(_user(2, "hacker", "muf2n"), "muf2n")     # Nickname zaehlt nicht
    assert not extras.owner_match(_user(2, "hacker", "muf2n"), "")
    assert extras.owner_match(_user(7, "neu", "x"), "muf2n", owner_id=7)
    assert not extras.owner_match(_user(8, "muf2n", "x"), "muf2n", owner_id=7)  # ID bekannt -> nur ID


def test_wishbot_learns_owner_id():
    learned = []
    wb = extras.WishBot(lambda *a: None, lambda *a: None, lambda: "Song")
    wb.on_owner_id = lambda n, i: learned.append((n, i))
    wb.me = "Muf2n"
    assert not wb.is_owner(_user(2, "hacker", "muf2n"))
    assert wb.is_owner(_user(42, "muf2n", "Muffin"))
    assert learned == [("muf2n", 42)] and wb.owner_id() == 42
    assert not wb.is_owner(_user(43, "muf2n", "Muffin"))      # danach nur noch per ID
    wb.me = "anderer"                                         # Name geaendert -> alte ID gilt nicht mehr
    assert wb.owner_id() is None


def test_wish_cfg_keeps_owner_id():
    c = extras.clean_wish_cfg({"owner_id": 42, "owner_name": "Muf2n", "skip": "all"})
    assert c["owner_id"] == 42 and c["owner_name"] == "muf2n"
    for bad in ({"owner_id": "42", "owner_name": "x"}, {"owner_id": True, "owner_name": "x"},
                {"owner_id": 5}, {"owner_id": -1, "owner_name": "x"}):
        assert "owner_id" not in extras.clean_wish_cfg(bad)
    app = types.SimpleNamespace(cfg={"wish_cfg": {"skip": "all"}}, wishbot=None, _save=lambda: None)
    extras.wish_owner_learned(app, ("muf2n", 99))
    assert app.cfg["wish_cfg"]["owner_id"] == 99 and app.cfg["wish_cfg"]["skip"] == "all"


def test_listeners_and_min_votes():
    owner, other, alone = _user(1, "muf2n", "M"), _user(2, "x", "muf2n"), _user(3, "y", "Y")
    vc1 = types.SimpleNamespace(members=[other])                   # Nickname-Faelscher allein
    vc2 = types.SimpleNamespace(members=[owner, _user(4, "a", "a"), _user(5, "b", "b")])
    guild = types.SimpleNamespace(voice_channels=[vc1, vc2])
    assert extras.WishBot._listeners(guild, "muf2n", alone) == 3       # Kanal des echten Besitzers
    assert extras.WishBot._listeners(guild, "", alone, owner_id=1) == 3
    assert extras.skip_votes_needed(1) == 2 and extras.skip_votes_needed(0) == 2
    b = extras.BotBrain(lambda *a: None, lambda who: None, lambda: "Song")
    b.settings = dict(b.settings, skip="all")
    assert "1/2" in b.handle("!skip", dict(uid=3, who="y", listeners=1))   # allein: 1 Stimme reicht nicht


# ───────────── 4) + 6) kaputte remote_devices / remote_key ─────────────
def _remote_app(cfg):
    return types.SimpleNamespace(cfg=cfg, hotq=queue.Queue(), _remote_cover=lambda i: None)


@pytest.mark.parametrize("devs", [123, "abc", {"h": 1}, [1, None, "x", {"h": "y" * 64, "added": float("inf")}]])
def test_make_remote_with_broken_devices(devs):
    app = _remote_app({"remote_devices": devs})
    r = extras.make_remote(app)
    assert app.remote is r and app._remote_cache == {"v": {}}
    assert isinstance(r.export_devices(), list)
    assert isinstance(extras.remote_cfg_devices(app), list)


@pytest.mark.parametrize("key", [12345, None, "", "kurz", ["x"], {"a": 1}, 1.5])
def test_make_remote_with_broken_key(key):
    app = _remote_app({"remote_key": key})
    r = extras.make_remote(app)
    assert isinstance(r.key, str) and len(r.key) >= extras.REMOTE_KEY_MIN
    assert app.cfg["remote_key"] == r.key
    assert r.pair(r.key, "", "10.1.1.1")[0] == 200                # Koppeln geht (kein 500)
    good = "A" * 12
    assert extras.make_remote(_remote_app({"remote_key": good})).key == good


def test_poll_without_remote_and_always_reschedules():
    cvapp = pytest.importorskip("cvapp")
    a = types.SimpleNamespace()
    a._remote_cache = {"v": {}}                       # Cache da, aber remote fehlt (alter Absturz-Fall)
    sched = []
    a.after = lambda ms, fn: sched.append(ms)

    def boom():
        raise RuntimeError("Teil kaputt")
    a._poll_body = boom
    _bind(a, cvapp.App, "_poll")
    a._poll()
    a._poll()
    assert sched == [60, 60]                              # trotz Fehler neu geplant
    # _poll_body selbst greift nicht mehr direkt auf self.remote zu
    import inspect
    src = inspect.getsource(cvapp.App._poll_body)
    assert "self.remote.httpd" not in src and 'getattr(self, "remote", None)' in src


# ───────────── 5) Infinity / NaN in der Config ─────────────
INF, NAN = float("inf"), float("nan")


def test_clean_functions_survive_infinity():
    for v in (INF, -INF, NAN, "inf", "Infinity", 10 ** 400, "1e999"):
        p = core.clean_game_profile({"volume": v, "target": "roblox"})
        assert "volume" not in p and p["target"] == "roblox"
        w = core.clean_ov_widget({"x": v, "y": v, "scale": v, "alpha": v}, "music")
        assert all(isinstance(w[k], int) for k in ("x", "y", "scale", "alpha"))
        assert w["scale"] == 100 and w["alpha"] == 82
        lay = core.clean_ov_layouts({"L": {"music": {"x": v, "scale": v}}})
        assert lay["L"]["music"]["scale"] == 100
        s = core.MusicFX.clean_state({k: v for k in core.MusicFX.RANGES})
        assert all(math.isfinite(s[k]) for k in core.MusicFX.RANGES)
        assert extras.clean_wish_cfg({"max": v})["max"] == 3
    assert core.clean_game_profile({"volume": 150.6})["volume"] == 151


def test_config_loader_drops_nonfinite():
    raw = '{"xfade": Infinity, "mon_vol": NaN, "ov": {"a": -Infinity, "b": 1}, "trims": {"s": [1, Infinity]}}'
    c = core.load_config_dict(io.StringIO(raw))
    assert "xfade" not in c and "mon_vol" not in c and c["ov"] == {"b": 1}
    assert c["trims"]["s"] == [1, 0.0]
    assert json.loads(json.dumps(c)) == c                          # wieder sauber speicherbar
    assert core.load_config_dict(io.StringIO("[1, 2]")) == {}


# ───────────── 7) „Alle Songs“ (leerer Wert) ─────────────
def test_all_songs_blank_value_reaches_app():
    cmds = []
    r = extras.Remote(lambda: {}, lambda c, v: cmds.append((c, v)))
    assert r.handle(f"/api/cmd?k={r.key}&c=playlist&v=", ip="127.0.0.1")[0] == 200
    assert cmds == [("playlist", "")]
    app = types.SimpleNamespace(playlists={"Chill": []}, view="Chill")
    app.set_view = lambda v: setattr(app, "view", v)
    extras.remote_handle(app, "playlist", "")
    assert app.view is None


# ───────────── 8) Reihenfolge: erst auf Roblox umschalten, dann Spiel-Profil ─────────────
def test_game_profile_applied_after_auto_switch():
    cvapp = pytest.importorskip("cvapp")
    App = cvapp.App
    a = types.SimpleNamespace()
    _bind(a, App, "_on_game", "_game_text", "_switch_target")
    calls = []
    a.game, a.page = None, "music"
    a.target, a.game_auto, a.status_txt = _Var("discord"), _Var(True), _Var("")
    a.vol_music = _Var(50)
    a.profiles = {"discord": {"music": 50}, "roblox": {"music": 40}}
    a._cur_target = "discord"
    a._collect_profile = lambda: {"music": a.vol_music.get()}

    def apply_profile(t):
        a._cur_target = t
        a.vol_music.set(a.profiles.get(t, {}).get("music", 100))
        calls.append(("switch", t))
    a._apply_profile = apply_profile
    a.game_profiles = lambda: {a._game_text(): {"volume": 30}}

    def apply_game_profile(key, auto=False):
        calls.append(("profile", a.target.get()))
        a.vol_music.set(30)
        return True
    a.apply_game_profile = apply_game_profile
    a._refresh_game_profiles = a._build_ui = lambda: None
    a.show = lambda p: None
    a._on_game({"game": "Roblox", "detail": ""})
    assert calls == [("switch", "roblox"), ("profile", "roblox")]
    assert a.vol_music.get() == 30                         # Profil-Lautstaerke bleibt
    assert a.profiles["discord"]["music"] == 50            # Discord-Profil nicht ueberschrieben
