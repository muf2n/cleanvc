"""✕ schickt CleanVC in den Hintergrund – mit Symbol neben der Uhr oder (ohne pystray) minimiert."""
import types
import cvapp


def _stub(tray, on=True):
    calls = []
    st = types.SimpleNamespace(tray_close=types.SimpleNamespace(get=lambda: on), tray=tray, cfg={"tray_hint": True},
                               _save=lambda: calls.append("save"), withdraw=lambda: calls.append("withdraw"),
                               iconify=lambda: calls.append("iconify"), _tray_notify=lambda m: True)
    return st, calls


def test_hides_to_tray():
    st, calls = _stub(object())
    assert cvapp.App._tray_hide(st) is True and "withdraw" in calls


def test_without_tray_minimizes_instead_of_quitting():
    st, calls = _stub(None)
    assert cvapp.App._tray_hide(st) is True and "iconify" in calls


def test_switch_off_really_closes():
    st, calls = _stub(object(), on=False)
    assert cvapp.App._tray_hide(st) is False and not calls
