"""Handy-Fernbedienung: Pairing, Geraete-Token, Rechte, Trennen, State (Mischpult/Soundboard/Playlists)."""
import json
import urllib.error
import urllib.request

import pytest

import core
import extras

_URLOPEN = urllib.request.urlopen          # echte Funktion merken (conftest sperrt urlopen fuer Tests)
UA_IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile Safari/604.1"
UA_ANDROID = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36"


def get(port, path, token=None, ua=UA_IPHONE):
    h = {"User-Agent": ua}
    if token:
        h["X-CleanVC-Token"] = token
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=h)
    try:
        with _URLOPEN(req, timeout=5) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


@pytest.fixture
def server():
    cmds, events = [], []
    state = {"title": "Song A", "songs": [], "mix": [{"k": "music", "v": 50}], "sounds": [{"n": "Boom", "i": 0}]}
    r = extras.Remote(lambda: state, lambda c, v: cmds.append((c, v)), port=0, host="127.0.0.1",
                      on_devices=events.append)
    assert r.start()
    yield r, cmds, events
    r.stop()


def pair(r, ua=UA_IPHONE):
    code, body = get(r.port, f"/api/pair?k={r.key}", ua=ua)
    assert code == 200, body
    return json.loads(body)["t"]


def test_page_and_pairing(server):
    r, cmds, events = server
    code, body = get(r.port, "/")
    assert code == 200 and b"Mischpult" in body and b"Playlists" in body
    code, _ = get(r.port, "/api/pair?k=falsch")
    assert code == 403
    t1, t2 = pair(r), pair(r, UA_ANDROID)
    assert t1 != t2 and len(t1) > 20
    names = [d["name"] for d in r.export_devices()]
    assert sorted(names) == ["Android · Chrome", "iPhone · Safari"]
    assert any("Neues Handy" in (e or "") for e in events)
    # nur der Hash wird gespeichert
    assert t1 not in json.dumps(r.export_devices())


def test_token_needed_and_state(server):
    r, cmds, _ = server
    assert get(r.port, "/api/state")[0] == 401
    assert get(r.port, "/api/state", token="quatsch")[0] == 401
    t = pair(r)
    code, body = get(r.port, "/api/state", token=t)
    d = json.loads(body)
    assert code == 200 and d["title"] == "Song A"
    assert d["perms"] == {"music": True, "vol": True, "mic": True, "sfx": True}
    assert d["dev"] == "iPhone · Safari" and d["mix"] and d["sounds"]
    # Token geht auch als ?t= (fuer Cover-Bilder)
    assert get(r.port, f"/api/state?t={t}")[0] == 200


def test_rights_403(server):
    r, cmds, _ = server
    t = pair(r)
    dev = r.export_devices()[0]["id"]
    assert get(r.port, "/api/cmd?c=play", token=t)[0] == 200
    assert get(r.port, "/api/cmd?c=gibtsnicht", token=t)[0] == 400
    r.set_perm(dev, "vol", False)
    r.set_perm(dev, "sfx", False)
    assert get(r.port, "/api/cmd?c=mix&v=music:80", token=t)[0] == 403
    assert get(r.port, "/api/cmd?c=vol&v=150", token=t)[0] == 403
    assert get(r.port, "/api/cmd?c=mute&v=mic", token=t)[0] == 403
    assert get(r.port, "/api/cmd?c=sound&v=0", token=t)[0] == 403
    assert get(r.port, "/api/cmd?c=stopsfx", token=t)[0] == 403
    assert get(r.port, "/api/cmd?c=mic", token=t)[0] == 200
    r.set_perm(dev, "mic", False)
    assert get(r.port, "/api/cmd?c=mic", token=t)[0] == 403
    assert get(r.port, "/api/cmd?c=playlist&v=Chill", token=t)[0] == 200
    assert cmds == [("play", None), ("mic", None), ("playlist", "Chill")]
    st = json.loads(get(r.port, "/api/state", token=t)[1])
    assert st["perms"] == {"music": True, "vol": False, "mic": False, "sfx": False}


def test_revoke_and_reset(server):
    r, cmds, events = server
    t1, t2 = pair(r), pair(r, UA_ANDROID)
    d1 = next(d for d in r.export_devices() if d["name"].startswith("iPhone"))
    assert r.revoke(d1["id"])
    assert get(r.port, "/api/state", token=t1)[0] == 401
    assert get(r.port, "/api/cmd?c=play", token=t1)[0] == 401
    assert get(r.port, "/api/state", token=t2)[0] == 200
    old = r.key
    new = r.revoke_all()
    assert new != old and r.key == new
    assert get(r.port, "/api/state", token=t2)[0] == 401
    assert get(r.port, f"/api/pair?k={old}")[0] == 403
    assert get(r.port, f"/api/pair?k={new}")[0] == 200
    assert cmds == []


def test_lockout_and_max_devices(server):
    r, _, _ = server
    for _ in range(r.LOCK_FAILS):
        get(r.port, "/api/pair?k=falsch")
    assert get(r.port, f"/api/pair?k={r.key}")[0] == 200        # der PC selbst (127.0.0.1) wird nie gesperrt
    r.revoke_all()
    for _ in range(r.LOCK_FAILS):
        r.check_key("falsch", "192.168.0.50")
    assert r.pair(r.key, "", "192.168.0.50")[0] == 429             # fremde IP: auch der richtige Schluessel kurz gesperrt
    assert r.pair(r.key, "", "192.168.0.51")[0] == 200             # andere Handys duerfen weiter koppeln
    r.revoke_all()
    for _ in range(r.MAX_DEVICES):
        pair(r)
    assert get(r.port, f"/api/pair?k={r.key}")[0] == 409


def test_key_only_from_this_pc():
    r = extras.Remote(lambda: {"x": 1}, lambda c, v: None)
    code, *_ = r.handle(f"/api/cmd?k={r.key}&c=play", ip="192.168.0.23")
    assert code == 401                                             # Handy im WLAN: Schluessel reicht nicht
    code, *_ = r.handle(f"/api/cmd?k={r.key}&c=play", ip="127.0.0.1")
    assert code == 200                                             # Stream Deck auf dem PC
    code, *_ = r.handle("/api/cmd?k=falsch&c=play", ip="127.0.0.1")
    assert code == 401


def test_devices_roundtrip():
    r = extras.Remote(lambda: {}, lambda c, v: None)
    tok = r.pair(r.key, UA_ANDROID)[1]
    r.set_perm(r.export_devices()[0]["id"], "mic", False)
    r2 = extras.Remote(lambda: {}, lambda c, v: None)
    r2.load_devices(json.loads(json.dumps(r.export_devices())) + [{"h": "kaputt"}, "Müll"])
    d = r2.device_for(tok)
    assert d and d["perms"]["mic"] is False and d["perms"]["music"] is True


def test_ua_short():
    assert extras.ua_short(UA_IPHONE) == "iPhone · Safari"
    assert extras.ua_short(UA_ANDROID) == "Android · Chrome"
    assert extras.ua_short("") == "Gerät · Browser"


# ── App-Seite (ohne Tk): State und Befehle ──
class _Var:
    def __init__(self, v):
        self.v = v

    def get(self):
        return self.v

    def set(self, v):
        self.v = v


class _Eng:
    def __init__(self):
        self.mute = {k: False for k in extras.MIX_KEYS}
        self.vals = {}


class FakeApp:
    RBX_MAX_VOL = 60

    def __init__(self, guard=False):
        self.guard = guard
        self.engine = _Eng()
        self.vars = {k: _Var(100.0) for k in extras.MIX_KEYS}
        self.sounds = [dict(name="Boom", path="a"), dict(name="Bruh", path="b"), dict(name="Pipe", path="c")]
        self.sound_boards = {"Memes": ["Bruh"]}
        self.sb_board = "Memes"
        self.playlists = {"Chill": ["x", "y"], "Gaming": []}
        self.view = None
        self.playlist = ["x", "y", "z"]
        self.log = []

    def _guard_on(self):
        return self.guard

    def _mixer_channels(self):
        mx = {"music": 200, "mic": 200, "sfx": 100, "app": 100, "dc": 200}
        return [(k, k.title(), self.vars[k], mx[k], lambda v, k=k: self.engine.vals.__setitem__(k, v))
                for k in extras.MIX_KEYS]

    def _mixer_mute(self, k):
        self.engine.mute[k] = not self.engine.mute[k]

    def play_sound(self, i):
        self.log.append(("sound", i))

    def set_board(self, n):
        self.sb_board = n

    def set_view(self, v):
        self.view = v


def test_extra_state():
    a = FakeApp()
    st = extras.remote_extra_state(a)
    assert [m["k"] for m in st["mix"]] == list(extras.MIX_KEYS)
    assert st["sounds"] == [{"n": "Bruh", "i": 1}]                  # nur das aktive Board, mit echtem Index
    assert st["boards"] == [core.ALL_BOARD, "Memes"]
    assert st["playlists"] == [{"n": "Chill", "c": 2}, {"n": "Gaming", "c": 0}]
    assert st["guard"] == 0 and st["total"] == 3
    json.dumps(st)


def test_handle_mixer_and_roblox_guard():
    a = FakeApp(guard=True)
    extras.remote_handle(a, "mix", "music:180")
    assert a.vars["music"].get() == 60 and a.engine.vals["music"] == 60     # Roblox-Schutz
    extras.remote_handle(a, "vol", "999")
    assert a.vars["music"].get() == 60
    assert extras.remote_extra_state(a)["guard"] == 60
    extras.remote_handle(a, "mix", "sfx:250")
    assert a.vars["sfx"].get() == 100                                       # Kanal-Maximum
    extras.remote_handle(a, "mix", "dc:-5")
    assert a.vars["dc"].get() == 0
    extras.remote_handle(a, "mix", "quatsch")
    extras.remote_handle(a, "mix", "music:abc")
    extras.remote_handle(a, "mute", "mic")
    assert a.engine.mute["mic"] is True
    extras.remote_handle(a, "mute", "alles")
    a.guard = False
    extras.remote_handle(a, "mix", "music:150")
    assert a.vars["music"].get() == 150


def test_handle_board_playlist_sound():
    a = FakeApp()
    extras.remote_handle(a, "board", core.ALL_BOARD)
    assert a.sb_board == core.ALL_BOARD
    extras.remote_handle(a, "playlist", "Chill")
    assert a.view == "Chill"
    extras.remote_handle(a, "playlist", "gibtsnicht")
    assert a.view == "Chill"
    extras.remote_handle(a, "playlist", "")
    assert a.view is None
    extras.remote_handle(a, "sound", "2")
    extras.remote_handle(a, "sound", "x")
    assert a.log == [("sound", 2)]
