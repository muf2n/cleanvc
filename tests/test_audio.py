import numpy as np
import pytest

import core

SR = core.SR


def rms(x):
    return float(np.sqrt(np.mean(np.asarray(x, np.float64) ** 2)))


def run_blocks(fn, x, block):
    return np.concatenate([fn(x[i:i + block]) for i in range(0, len(x), block)])


# ── NoiseSuppressor ──

@pytest.mark.parametrize("block", [512, 480, 100, 1000])
def test_noise_suppressor_keeps_length(block):
    ns = core.NoiseSuppressor()
    rng = np.random.default_rng(0)
    x = (rng.standard_normal(SR // 4) * 0.05).astype(np.float32)
    for i in range(0, len(x), block):
        chunk = x[i:i + block]
        out = ns.process(chunk)
        assert len(out) == len(chunk)
        assert out.dtype == np.float32
        assert np.all(np.isfinite(out))


def test_noise_suppressor_reduces_noise():
    ns = core.NoiseSuppressor()
    rng = np.random.default_rng(1)
    noise = (rng.standard_normal(SR * 2) * 0.03).astype(np.float32)
    out = run_blocks(ns.process, noise, 512)
    tail_in, tail_out = noise[SR:], out[SR:]
    assert rms(tail_out) < 0.6 * rms(tail_in)


def _voice_through_suppressor():
    ns = core.NoiseSuppressor()
    rng = np.random.default_rng(2)
    n_noise, n_voice = SR // 2, SR // 2
    noise = (rng.standard_normal(n_noise + n_voice) * 0.01).astype(np.float32)
    t = np.arange(n_voice) / SR
    voice = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    x = noise.copy()
    x[n_noise:] += voice
    return x, run_blocks(ns.process, x, 512), n_noise


def _corr(a, b):
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))


def test_noise_suppressor_keeps_voice_loudness():
    x, out, n0 = _voice_through_suppressor()
    a, b = n0 + SR // 10, len(x) - 2000
    ratio = rms(out[a + 512:b + 512]) / rms(x[a:b])
    assert 0.85 < ratio < 1.15


def test_noise_suppressor_delay():
    """Tatsaechliche Verzoegerung = N + H = 768 Samples (16 ms)."""
    x, out, n0 = _voice_through_suppressor()
    a, b = n0 + SR // 10, len(x) - 2000
    delay = core.NoiseSuppressor.N
    assert _corr(x[a:b], out[a + delay:b + delay]) > 0.99


def test_noise_suppressor_delay_is_512():
    x, out, n0 = _voice_through_suppressor()
    a, b = n0 + SR // 10, len(x) - 2000
    assert _corr(x[a:b], out[a + 512:b + 512]) > 0.95


def test_noise_suppressor_off_is_passthrough():
    ns = core.NoiseSuppressor()
    ns.on = False
    x = np.linspace(-1, 1, 512, dtype=np.float32)
    assert ns.process(x) is x
    ns.on, ns.strength = True, 0.0
    assert ns.process(x) is x


# ── MusicFX ueber Player.render ──

def make_player(mode, seconds=1.0):
    p = core.Player()
    rng = np.random.default_rng(3)
    n = int(SR * seconds)
    t = np.arange(n) / SR
    left = 0.3 * np.sin(2 * np.pi * 220 * t) + 0.05 * rng.standard_normal(n)
    right = 0.3 * np.sin(2 * np.pi * 330 * t) + 0.05 * rng.standard_normal(n)
    p.data = np.stack([left, right], 1).astype(np.float32)
    p.playing = True
    p.fx.mode = mode
    return p


@pytest.mark.parametrize("mode", list(core.MusicFX.MODES))
@pytest.mark.parametrize("voice_opt", [True, False])
def test_player_render_all_modes(mode, voice_opt):
    p = make_player(mode)
    p.voice_opt = voice_opt
    outs = [p.render(512) for _ in range(20)]
    for o in outs:
        assert o.shape == (512, 2)
        assert o.dtype == np.float32
        assert not np.isnan(o).any()
        assert np.all(np.isfinite(o))
    assert rms(np.concatenate(outs)) > 1e-3       # es kommt auch etwas raus


@pytest.mark.parametrize("mode,rate", [("normal", 1.0), ("bass", 1.0), ("karaoke", 1.0),
                                       ("slowed", 0.85), ("nightcore", 1.22)])
def test_player_render_speed(mode, rate):
    p = make_player(mode)
    assert p.fx.rate == rate
    blocks = 30
    for _ in range(blocks):
        p.render(512)
    assert abs(p.pos - blocks * 512 * rate) <= 1


def test_player_render_not_playing_is_silent():
    p = make_player("normal")
    p.playing = False
    o = p.render(256)
    assert o.shape == (256, 2) and not o.any()
    p2 = core.Player()
    assert p2.render(128).shape == (128, 2)


def test_player_render_until_end():
    p = make_player("nightcore", seconds=0.05)   # 2400 Samples
    for _ in range(10):
        o = p.render(512)
        assert o.shape == (512, 2) and not np.isnan(o).any()
    assert p.ended and not p.playing


def test_karaoke_removes_centered_voice():
    p = make_player("karaoke")
    t = np.arange(SR) / SR
    mono = (0.3 * np.sin(2 * np.pi * 1000 * t)).astype(np.float32)   # Mitte, ueber dem 160-Hz-Bass
    p.data = np.stack([mono, mono], 1)
    p.voice_opt = False
    out = np.concatenate([p.render(512) for _ in range(40)])
    assert rms(out[SR // 10:]) < 0.05 * rms(mono)
