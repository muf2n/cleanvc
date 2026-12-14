"""Mischpult: Pegelmessung, Clipping-Zaehler und Mute pro Kanal in Engine._out_cb (ohne echte Geraete)."""
import numpy as np
import pytest

import core

SR = core.SR
N = 512


def make_engine(music=0.0, sfx=0.0, mic=0.0, app=0.0, dc=0.0):
    p = core.Player()
    p.voice_opt = False
    if music:
        p.data = np.full((SR, 2), music, np.float32)
        p.playing = True
    eng = core.Engine(p, core.VoiceFX())
    eng.duck = False
    eng.mic_proc.hpf = False
    eng.mic_proc.ns.on = False
    eng.mic_gain = 1.0
    eng.sfx.render = lambda n: np.full((n, 2), sfx, np.float32)
    eng._mic_level = mic
    if app:
        eng.app_on = True
        eng.app_vol = 1.0
        eng.app_ring.read = lambda m, lat: np.full((m, 2), app, np.float32)
    if dc:
        eng.dc_on = True
        eng.dc_vol = 1.0
        eng.dc_ring.read = lambda m, lat: np.full((m, 2), dc, np.float32)
    return eng


def run(eng, blocks=4):
    out = np.zeros((N, 2), np.float32)
    for _ in range(blocks):
        eng.mic_ring.write(np.full((N, 1), eng._mic_level, np.float32))
        eng._out_cb(out, N, None, None)
    return out


def test_levels_start_at_zero():
    eng = make_engine()
    assert set(eng.levels) == {"mic", "music", "sfx", "app", "dc", "out"}
    assert all(v == 0.0 for v in eng.levels.values())
    assert eng.clips == 0
    assert not any(eng.mute.values())


def test_levels_per_source():
    eng = make_engine(music=0.1, sfx=0.2, mic=0.05, app=0.15, dc=0.25)
    run(eng)
    lv = eng.levels
    assert lv["music"] == pytest.approx(0.1 * eng.player.volume, rel=0.05)
    assert lv["sfx"] == pytest.approx(0.2, rel=0.01)
    assert lv["app"] == pytest.approx(0.15, rel=0.01)
    assert lv["dc"] == pytest.approx(0.25, rel=0.01)
    assert lv["mic"] > 0.01
    assert lv["out"] == pytest.approx(lv["music"] + 0.2 + 0.15 + 0.25 + lv["mic"], rel=0.1)
    assert eng.clips == 0


def test_levels_fall_back_when_silent():
    eng = make_engine(sfx=0.5)
    run(eng)
    assert eng.levels["sfx"] == pytest.approx(0.5, rel=0.01)
    eng.sfx.render = lambda n: np.zeros((n, 2), np.float32)
    run(eng, blocks=20)
    assert eng.levels["sfx"] < 0.01


@pytest.mark.parametrize("ch", ["music", "sfx", "app", "dc", "mic"])
def test_mute_removes_channel_from_cable(ch):
    vals = dict(music=0.3, sfx=0.3, app=0.3, dc=0.3, mic=0.3)
    vals = {k: (v if k == ch else 0.0) for k, v in vals.items()}
    eng = make_engine(**vals)
    out = run(eng)
    assert np.abs(out).max() > 0.05                     # ohne Mute kommt etwas ins Kabel
    eng.mute[ch] = True
    out = run(eng, blocks=6)
    assert np.abs(out).max() < 1e-3                     # mit Mute: Stille im Kabel
    assert eng.levels[ch] > 0.05                        # Pegel des Kanals zeigt die Quelle weiterhin an


def test_mute_sfx_still_in_headphones():
    eng = make_engine(sfx=0.4)
    eng.mute["sfx"] = True
    run(eng)
    mon = eng.mon_ring.read(N, SR)
    assert np.abs(mon).max() > 0.05


def test_clipping_counter():
    eng = make_engine(sfx=0.7, dc=0.6)
    out = run(eng, blocks=3)
    assert eng.clips == 3
    assert eng.levels["out"] > 1.0
    assert np.abs(out).max() <= 1.0                     # Limiter faengt es ab
    eng.mute["dc"] = True
    run(eng, blocks=3)
    assert eng.clips == 3                               # 0.7 allein uebersteuert nicht


def test_blk_peak():
    assert core._blk_peak(np.array([0.1, -0.5, 0.3], np.float32)) == pytest.approx(0.5)
    assert core._blk_peak(np.zeros(0, np.float32)) == 0.0
    assert core._blk_peak(0) == 0.0
