"""Auswahl der richtigen Song-Version (Original statt Cover/KI/Clean) und Doppelstart-Schutz."""
import core


def E(title, ch="Some Channel", d=200, views=1_000_000, id="x"):
    return dict(title=title, channel=ch, duration=d, view_count=views, id=id)


def test_prefers_topic_original_over_covers_ai_and_clean():
    entries = [
        E("Believer (Clean)", "CleanSongs", id="clean"),
        E("Imagine Dragons - Believer (AI Cover)", "AI Music", id="ai"),
        E("Believer - Imagine Dragons (sped up)", "speed", id="sped"),
        E("Believer", "Imagine Dragons - Topic", d=204, views=500_000_000, id="topic"),
        E("Imagine Dragons - Believer (Lyrics)", "7clouds", id="lyrics"),
    ]
    best = core.pick_best_version(entries, "Imagine Dragons - Believer")
    assert best["id"] == "topic"


def test_want_clean_prefers_clean():
    entries = [E("Believer", "Imagine Dragons - Topic", id="topic"), E("Imagine Dragons - Believer (Clean)", "x", id="clean")]
    assert core.pick_best_version(entries, "Imagine Dragons - Believer", want_clean=True)["id"] == "clean"


def test_explicit_query_words_are_not_penalised():
    entries = [E("Believer (Remix)", "DJ", id="remix"), E("Believer", "Imagine Dragons - Topic", id="topic")]
    assert core.pick_best_version(entries, "Imagine Dragons Believer remix")["id"] == "remix"


def test_wrong_song_and_long_videos_rejected():
    entries = [E("Thunder", "Imagine Dragons - Topic", id="other"), E("Believer 10 hours", "x", d=36000, id="long")]
    assert core.pick_best_version(entries, "Imagine Dragons - Believer") is None


def test_duration_match_helps():
    entries = [E("Believer", "a", d=320, id="far"), E("Believer", "b", d=204, id="near")]
    assert core.pick_best_version(entries, "Believer", duration=204)["id"] == "near"


def test_default_is_original_version():
    assert core.YT_CLEAN is False
