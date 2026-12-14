"""Tests fuer die Befunde aus dem Review von Phase 2."""
import numpy as np
import core

SR = core.SR


def _drums(sec=2.0):
    t = np.arange(int(SR * sec)) / SR
    x = np.sin(2 * np.pi * 60 * t) * (np.sin(2 * np.pi * 2 * t) > 0.6) * 0.3
    x += np.random.default_rng(0).standard_normal(len(t)) * 0.02
    return np.stack([x, x], 1).astype(np.float32)


def _run(fx, x, bs=1024):
    return np.concatenate([fx.process(x[i:i + bs]) for i in range(0, len(x) - bs + 1, bs)])


def _rms(a):
    return float(np.sqrt(np.mean(a * a)))


def test_guard_stops_effects_from_making_music_louder():
    x = _drums()
    loud = core.MusicFX()
    loud.set("bass", True); loud.set("bass_db", 12)
    loud.set("echo", True); loud.set("echo_fb", 70); loud.set("echo_mix", 100)
    y_free = _run(loud, x)
    safe = core.MusicFX()
    safe.set_state(loud.get_state())
    safe.guard = True
    y_safe = _run(safe, x)
    n = len(y_safe)
    assert _rms(y_free) > _rms(x[:n]) * 1.3          # ohne Schutz deutlich lauter
    assert _rms(y_safe[SR // 2:]) <= _rms(x[SR // 2:n]) * 1.1   # mit Schutz nicht lauter als ohne Effekt


def test_guard_without_effects_changes_nothing():
    x = _drums(0.5)
    fx = core.MusicFX()
    fx.guard = True
    y = _run(fx, x)
    assert np.allclose(y, x[:len(y)])
