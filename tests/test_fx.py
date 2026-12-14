import itertools
import json
import time

import numpy as np
import pytest

import core

SR = core.SR


def noise(n=SR, seed=0):
    rng = np.random.default_rng(seed)
    return (rng.standard_normal((n, 2)) * 0.2).astype(np.float32)


def run(fx, x, block=1024):
    return np.concatenate([fx.process(x[i:i + block]) for i in range(0, len(x), block)])


# ── Rueckwaertskompatibilitaet: alte Modi ──

@pytest.mark.parametrize("mode", list(core.MusicFX.MODES))
def test_mode_roundtrip(mode):
    fx = core.MusicFX()
    fx.mode = mode
    assert fx.mode == mode


def test_presets_match_old_modes():
    fx = core.MusicFX()
    fx.mode = "slowed"
    s = fx.get_state()
    assert s["tempo"] == "slowed" and s["reverb"] and s["reverb_mix"] == 45 and fx.rate == 0.85
    fx.mode = "nightcore"
    assert fx.rate == 1.22 and not fx.get_state()["reverb"]
    fx.mode = "bass"
    assert fx.get_state()["bass"] and fx.rate == 1.0
    fx.mode = "karaoke"
    assert fx.get_state()["karaoke"]
    fx.mode = "quatsch"
    assert fx.mode == "normal" and not fx.active


def test_custom_mode_and_describe():
    fx = core.MusicFX()
    fx.mode = "slowed"
    fx.set("echo", True)
    assert fx.mode == core.MusicFX.CUSTOM and fx.active
    assert "Echo" in fx.describe() and "Hall" in fx.describe()


def test_clean_state_tolerant():
    s = core.MusicFX.clean_state({"tempo": "warp", "bass_db": 99, "echo_ms": "x", "pitch_st": float("nan"),
                                  "reverb": 1, "foo": 3})
    assert s["tempo"] == "normal" and s["bass_db"] == 12 and s["echo_ms"] == 300 and s["pitch_st"] == 2
    assert s["reverb"] is True and "foo" not in s
    assert core.MusicFX.clean_state("slowed")["tempo"] == "slowed"     # alter cfg-Wert (String)
    assert core.MusicFX.clean_state(None) == core.MusicFX.DEFAULT


def test_tempo_exclusive():
    fx = core.MusicFX()
    fx.set("tempo", "slowed")
    fx.set("tempo", "nightcore")
    assert fx.rate == 1.22
    fx.set("tempo", "kaputt")
    assert fx.rate == 1.0


# ── Kombinationen ──

FLAGS = ["reverb", "bass", "karaoke", "echo", "pitch"]


@pytest.mark.parametrize("combo", [c for r in (1, 2, 3, 5) for c in itertools.combinations(FLAGS, r)])
def test_combinations_shape_finite(combo):
    fx = core.MusicFX()
    fx.set_state({k: True for k in combo} | {"pitch_st": -3, "bass_db": 12, "echo_fb": 70})
    x = noise(SR // 2)
    for block in (1024, 512, 333):
        for i in range(0, len(x), block):
            o = fx.process(x[i:i + block])
            assert o.shape == (len(x[i:i + block]), 2)
            assert o.dtype == np.float32
            assert np.all(np.isfinite(o))


def test_normal_is_passthrough():
    fx = core.MusicFX()
    x = noise(1024)
    assert fx.process(x) is x
    assert fx.process(None) is None


def test_echo_makes_delayed_copy():
    fx = core.MusicFX()
    fx.set_state({"echo": True, "echo_ms": 200, "echo_fb": 50, "echo_mix": 60})
    x = np.zeros((SR, 2), np.float32)
    x[100] = 1.0
    out = run(fx, x)
    D = int(SR * 0.2)
    assert out[100, 0] == pytest.approx(1.0)
    assert out[100 + D, 0] == pytest.approx(0.6, abs=1e-5)          # erstes Echo
    assert out[100 + 2 * D, 0] == pytest.approx(0.3, abs=1e-5)      # Rueckkopplung
    quiet = np.delete(out[:, 0], [100, 100 + D, 100 + 2 * D, 100 + 3 * D, 100 + 4 * D])
    assert np.abs(quiet).max() < 1e-6


def test_echo_short_blocks_longer_than_delay():
    """Bloecke laenger als die Verzoegerung muessen genauso funktionieren."""
    a, b = core.MusicFX(), core.MusicFX()
    for f in (a, b):
        f.set_state({"echo": True, "echo_ms": 120})
    x = noise(SR, seed=5)
    assert np.allclose(run(a, x, 256), run(b, x, 9000), atol=1e-5)


def test_pitch_shifts_frequency():
    fx = core.MusicFX()
    fx.set_state({"pitch": True, "pitch_st": 4})
    t = np.arange(SR) / SR
    s = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    out = run(fx, np.stack([s, s], 1))[SR // 4:, 0]
    spec = np.abs(np.fft.rfft(out * np.hanning(len(out))))
    peak = np.argmax(spec) * SR / len(out)
    assert abs(peak - 440 * 2 ** (4 / 12)) < 15


def test_reverb_mix_zero_and_full():
    fx = core.MusicFX()
    fx.set_state({"reverb": True, "reverb_mix": 0})
    x = noise(1024)
    assert fx.process(x) is x
    fx.set("reverb_mix", 100)
    assert np.all(np.isfinite(fx.process(x)))


def test_cpu_budget():
    """Alle Effekte gleichzeitig: < 5 % CPU-Zeit pro Echtzeit-Sekunde (1024er Bloecke)."""
    fx = core.MusicFX()
    fx.set_state({"tempo": "slowed", "reverb": True, "bass": True, "karaoke": True, "echo": True, "pitch": True})
    x = noise(1024)
    for _ in range(5):
        fx.process(x)
    n = 94                       # ~2 s Audio
    t = time.process_time()
    for _ in range(n):
        fx.process(x)
    assert (time.process_time() - t) / (n * 1024 / SR) < 0.05


def test_player_render_combined():
    p = core.Player()
    p.data = noise(SR)
    p.playing = True
    p.fx.set_state({"tempo": "nightcore", "echo": True, "pitch": True, "reverb": True})
    for _ in range(20):
        o = p.render(1024)
        assert o.shape == (1024, 2) and np.all(np.isfinite(o))


# ── Presets Export/Import ──

def test_presets_json_roundtrip():
    pr = {"Mein Vibe": {"tempo": "slowed", "echo": True, "echo_ms": 450}, "Bass": {"bass": True, "bass_db": 6}}
    txt = core.fx_presets_to_json(pr)
    back = core.fx_presets_from_json(txt)
    assert set(back) == {"Mein Vibe", "Bass"}
    assert back["Mein Vibe"]["echo_ms"] == 450 and back["Bass"]["bass_db"] == 6
    assert json.loads(txt)["cleanvc_fx_presets"] == 1


def test_presets_import_variants():
    assert "Importiert" in core.fx_presets_from_json(json.dumps({"tempo": "nightcore"}))
    assert set(core.fx_presets_from_json(json.dumps({"A": {"echo": True}}))) == {"A"}
    for bad in ("kein json", "[1,2]", json.dumps({"presets": {}}), json.dumps({"A": 5})):
        with pytest.raises(ValueError):
            core.fx_presets_from_json(bad)


# ── Soundboard-Boards ──

SOUNDS = [{"name": "Bruh", "path": "a"}, {"name": "Oof", "path": "b"}, {"name": "Vine Boom", "path": "c"}]


def test_board_filter():
    boards = {"Memes": ["Bruh", "Vine Boom", "Weg"], "Roblox": ["Oof"], "Leer": []}
    assert core.board_indices(SOUNDS, boards, "Alle") == [0, 1, 2]
    assert core.board_indices(SOUNDS, boards, "Memes") == [0, 2]
    assert core.board_indices(SOUNDS, boards, "Roblox") == [1]
    assert core.board_indices(SOUNDS, boards, "Leer") == []
    assert core.board_indices(SOUNDS, boards, "Gibtsnicht") == [0, 1, 2]


def test_clean_boards():
    assert core.clean_boards(None) == {"Memes": [], "Roblox": []}
    b = core.clean_boards({"Alle": ["x"], " A ": ["x", "x", 3], "": [], "B": "kaputt"})
    assert b == {"A": ["x"], "B": []}


def test_boards_rename_and_remove():
    boards = {"Memes": ["Bruh", "Oof"], "R": ["Oof"]}
    core.boards_rename_sound(boards, "Oof", "Bruh")
    assert boards == {"Memes": ["Bruh"], "R": ["Bruh"]}
    core.boards_remove_sound(boards, "Bruh", sounds=[{"name": "Bruh"}])   # gibt es noch -> bleibt
    assert boards["R"] == ["Bruh"]
    core.boards_remove_sound(boards, "Bruh")
    assert boards == {"Memes": [], "R": []}
