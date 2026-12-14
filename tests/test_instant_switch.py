"""Selbst gewaehlter Song startet sofort (kein Crossfade), automatisches Weiterspielen blendet weich ueber."""
import numpy as np
import core


def _player():
    p = core.Player()
    p.crossfade = 3.0
    p.data = np.ones((core.SR * 10, 2), np.float32)
    p.pos = core.SR
    p.playing = True
    p.ended = False
    return p


def test_manual_switch_is_instant():
    p = _player()
    p.token += 1
    assert p._install(np.zeros((core.SR * 5, 2), np.float32), 0, 0, p.token)
    assert p.xf is None


def test_auto_switch_crossfades():
    p = _player()
    p.token += 1
    assert p._install(np.zeros((core.SR * 5, 2), np.float32), 0, 0, p.token, xfade=True)
    assert p.xf is not None
