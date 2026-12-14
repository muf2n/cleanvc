"""Mikrofon-Studio: Testaufnahme in der Engine, Mikro-Profile, Uebersteuerungs-Zaehler."""
import numpy as np
import pytest

import core

SR = core.SR


def _engine():
    return core.Engine(core.Player(), core.VoiceFX())


def _feed(e, x, block=1024):
    out = np.zeros((block, 2), np.float32)
    for i in range(0, len(x), block):
        chunk = x[i:i + block]
        e.mic_ring.write(chunk[:, None])
        e._out_cb(out[:len(chunk)], len(chunk), None, None)


def test_recording_fills_raw_and_processed():
    e = _engine()
    e.mic_gain = 0.5
    e.mic_proc.ns.on = False
    e.mic_proc.hpf = False
    assert not e.rec_on
    e.rec_start(0.5)
    n = int(0.5 * SR)
    t = np.arange(n + 4096) / SR
    x = (0.4 * np.sin(2 * np.pi * 300 * t)).astype(np.float32)
    _feed(e, x)
    assert not e.rec_on                       # stoppt von selbst, wenn voll
    raw, proc = e.rec_result()
    assert len(raw) == len(proc) == n
    assert e.rec_progress == pytest.approx(1.0)
    assert np.max(np.abs(raw)) > 0.3          # roh = ohne Lautstaerke-Regler
    assert np.max(np.abs(proc)) > 0.05
    # fertig = mit Regler (0,5) -> deutlich leiser als roh
    late = slice(n // 2, n)
    assert np.max(np.abs(proc[late])) < 0.7 * np.max(np.abs(raw[late]))


def test_recording_inactive_by_default_and_partial_result():
    e = _engine()
    _feed(e, np.zeros(4096, np.float32))
    assert e.rec_result() == (None, None)
    e.rec_start(1.0)
    _feed(e, (np.ones(2048, np.float32) * 0.1))
    raw, proc = e.rec_result()
    assert len(raw) == len(proc) == 2048
    assert e.rec_on
    e.rec_stop()
    _feed(e, np.ones(2048, np.float32) * 0.1)
    assert len(e.rec_result()[0]) == 2048


def test_preview_play_array_only_monitor():
    e = _engine()
    e.mon_vol = 1.0
    e.preview.play_array(np.full(2048, 0.5, np.float32), key="mic_test")
    assert e.preview.is_playing("mic_test")
    out = np.zeros((1024, 2), np.float32)
    e.mic_ring.write(np.zeros((1024, 1), np.float32))
    e._out_cb(out, 1024, None, None)
    assert np.max(np.abs(out)) < 1e-6         # nichts im Kabel
    mon = e.mon_ring.read(1024, SR)
    assert np.max(np.abs(mon)) > 0.3          # aber auf dem Kopfhoerer


def test_clip_counter():
    mp = core.MicProcessor()
    mp.process(np.full(256, 0.5, np.float32))
    assert mp.clips == 0
    mp.process(np.full(256, 1.2, np.float32))
    assert mp.clips == 1


# ── Profile ueber die App-Methoden (ohne Tk-Fenster und ohne Audio-Geraete) ──

class _Var:
    def __init__(self, v):
        self.v = v

    def get(self):
        return self.v

    def set(self, v):
        self.v = v


@pytest.fixture
def fake_app():
    cvapp = pytest.importorskip("cvapp")
    App = cvapp.App

    class Fake:
        pass
    a = Fake()
    for name in [n for n in dir(App) if n.startswith("_mic_profile") or n.startswith("MIC_")] + ["_apply_mic"]:
        val = getattr(App, name)
        setattr(a, name, val.__get__(a) if callable(val) else val)
    for _, attr, d in App.MIC_PROFILE_KEYS:
        setattr(a, attr, _Var(d))
    a.engine = core.Engine(core.Player(), core.VoiceFX())
    a.saved = 0
    a._save_later = lambda: setattr(a, "saved", a.saved + 1)
    return a


def test_profiles_save_load_delete(fake_app):
    a = fake_app
    assert a._mic_profile_names() == ["Normal"]
    a.mic_bass.set(6.0)
    a.mic_gate.set(30.0)
    a.mic_ns.set(False)
    a.vol_mic.set(150.0)
    a.duck.set(False)
    assert a._mic_profile_save("Nachts")
    assert not a._mic_profile_save("Normal")          # reserviert
    assert a.mic_profiles["Nachts"]["bass"] == 6.0
    assert a._mic_profile_names() == ["Normal", "Nachts"]
    assert "Bass +6 dB" in a._mic_profile_info(a.mic_profiles["Nachts"])

    assert a._mic_profile_load("Normal")
    assert a.mic_bass.get() == 0.0 and a.mic_ns.get() is True and a.vol_mic.get() == 100.0
    assert a.engine.mic_proc.gate == 0 and a.engine.mic_gain == pytest.approx(1.5)

    assert a._mic_profile_load("Nachts")
    assert a.mic_bass.get() == 6.0 and a.mic_ns.get() is False and a.duck.get() is False
    mp = a.engine.mic_proc
    assert mp.bass == 6.0 and mp.gate == pytest.approx(0.3) and mp.ns.on is False
    assert a.engine.mic_gain == pytest.approx(2.25) and a.engine.duck is False

    assert not a._mic_profile_load("gibtsnicht")
    assert not a._mic_profile_delete("Normal")
    assert a._mic_profile_delete("Nachts")
    assert a._mic_profile_names() == ["Normal"]
    assert a.saved >= 3


def test_profiles_survive_save_roundtrip(fake_app, tmp_path):
    """mic_profiles landet in cfg und ist JSON-tauglich."""
    import json
    a = fake_app
    a._mic_profile_save("Laut")
    txt = json.dumps({"mic_profiles": a.mic_profiles})
    back = json.loads(txt)["mic_profiles"]
    a.mic_profiles = back
    a.mic_bass.set(-3.0)
    assert a._mic_profile_load("Laut") and a.mic_bass.get() == 0.0
