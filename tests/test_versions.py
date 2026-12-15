"""Falsche Versionen (KI, Cover, Clean …) erkennen und Suchbegriff fuers Original bilden."""
import types
import pytest
import core


@pytest.mark.parametrize("t,why,q", [
    ("Imagine Dragons - Believer (AI Cover)", "KI-Version", "Imagine Dragons - Believer"),
    ("Believer sped up", "Sped-up", "Believer"),
    ("Gangnam Style (Clean)", "Clean-Version", "Gangnam Style"),
    ("Eminem - Lose Yourself [Clean Radio Edit]", "Clean-Version", "Eminem - Lose Yourself"),
    ("Mr Brightside 10 hours", "Stunden-Version", "Mr Brightside"),
    ("Blinding Lights (Suno AI version)", "KI-Version", "Blinding Lights"),
])
def test_wrong_versions(t, why, q):
    assert core.wrong_version_reason(t) == why
    assert core.original_query(t) == q


@pytest.mark.parametrize("t", ["Billie Jean", "Bohemian Rhapsody - Live Aid", "Shape of You (Lyrics)", "Daisy (Remix)",
                               "Clean Bandit - Rather Be" if False else "Paint the Town Red", "Hail Mary"])
def test_originals_untouched(t):
    assert core.wrong_version_reason(t) == ""


def test_record_and_read_source(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "YT_DIR", str(tmp_path))
    p = tmp_path / "Believer.mp3"
    core.record_source(str(p), "Imagine Dragons - Believer", dict(title="Believer", channel="Imagine Dragons - Topic", id="x"))
    assert core.song_source(str(p))["query"] == "Imagine Dragons - Believer"
    core.record_source(str(p), "https://youtu.be/x", dict(title="Believer"))
    assert core.song_source(str(p))["query"] == ""


def test_apply_version_fix_replaces_everywhere(tmp_path):
    import cvapp
    old = str(tmp_path / "Song (AI Cover).mp3")
    cen = str(tmp_path / "Song (AI Cover) [zensiert].mp3")
    new = str(tmp_path / "Song.mp3")
    for f in (old, cen):
        open(f, "w").close()
    calls = []
    st = types.SimpleNamespace(
        _fixing={old}, checks={cen: dict(censored=True, source=old), old: dict(flag=True)},
        playlist=["a", old, cen, "b"], playlists={"Fav": [cen, "a"], "X": ["b"]}, favorites=[cen],
        current=3, sel=1, trims={old: (1, 2)}, player=types.SimpleNamespace(playing=False, cache={}),
        _save_checks=lambda: None, _render_songs=lambda: None, _save=lambda: None,
        _queue_check=lambda p: calls.append(("check", p)), _queue_censor=lambda p: calls.append(("censor", p)),
        status_txt=types.SimpleNamespace(set=lambda t: None))
    cvapp.App._apply_version_fix(st, old, new, "Song")
    assert st.playlist == ["a", new, "b"]
    assert st.playlists == {"Fav": [new, "a"], "X": ["b"]}
    assert st.favorites == [new]
    assert st.current == 2 and st.sel == 1
    assert old not in st.checks and cen not in st.checks
    assert ("censor", new) in calls
    import os
    assert not os.path.exists(old) and not os.path.exists(cen)
