import pytest

import core
import extras


# ── _clean_title ──

@pytest.mark.parametrize("raw,expected", [
    ("BABY - JUSTIN BIEBER FT. LUDACRIS (RADIO EDIT)", "BABY - JUSTIN BIEBER"),
    ("Payphone (clean version) Lyrics - Maroon 5", "Payphone - Maroon 5"),
    ("Maroon 5 Maps Audio Clean Version", "Maroon 5 Maps"),
    ("PSY - GANGNAM STYLE (Official Music Video)", "PSY - GANGNAM STYLE"),
    ("Artist - Song (feat. Someone)", "Artist - Song"),
    ("Artist - Song [Official Video]", "Artist - Song"),
    ("Artist - Song (Clean - Lyrics)", "Artist - Song"),
    ("Artist - Song", "Artist - Song"),
])
def test_clean_title(raw, expected):
    assert core._clean_title(raw) == expected


# ── _fetch_lyrics (gemocktes lrclib) ──

def item(track, artist, dur, lyrics="la la la", instrumental=False):
    return dict(trackName=track, artistName=artist, duration=dur, plainLyrics=lyrics, instrumental=instrumental)


def test_fetch_lyrics_prefers_exact_length(fake_lrclib):
    calls = fake_lrclib([
        item("Payphone", "Maroon 5", 260, "far off"),
        item("Payphone", "Maroon 5", 231, "exact"),
        item("Payphone", "Maroon 5", 233, "close"),
    ])
    assert core._fetch_lyrics("Maroon 5 Payphone", 231) == "exact"
    assert len(calls) == 1 and "lrclib.net" in calls[0]


def test_fetch_lyrics_within_5s(fake_lrclib):
    fake_lrclib([item("Song", "Artist", 204, "near")])
    assert core._fetch_lyrics("anything", 200) == "near"


def test_fetch_lyrics_plan_b_needs_title_and_artist(fake_lrclib):
    fake_lrclib([item("Payphone", "Maroon 5", 231, "plan b")])
    # 30 s Abweichung, Titel + Kuenstler im Suchtext -> genommen
    assert core._fetch_lyrics("Maroon 5 Payphone", 261) == "plan b"
    # Kuenstler fehlt -> nicht genommen
    assert core._fetch_lyrics("Payphone", 261) is None
    # Titel fehlt -> nicht genommen
    assert core._fetch_lyrics("Maroon 5 Maps", 261) is None


def test_fetch_lyrics_plan_b_max_45s(fake_lrclib):
    fake_lrclib([item("Payphone", "Maroon 5", 231, "plan b")])
    assert core._fetch_lyrics("Maroon 5 Payphone", 231 + 45) == "plan b"
    assert core._fetch_lyrics("Maroon 5 Payphone", 231 + 46) is None


def test_fetch_lyrics_plan_b_picks_nearest(fake_lrclib):
    fake_lrclib([
        item("Payphone", "Maroon 5", 200, "far"),
        item("Payphone", "Maroon 5", 240, "nearest"),
        item("Payphone", "Other Band", 245, "wrong artist"),
    ])
    assert core._fetch_lyrics("Maroon 5 - Payphone", 256) == "nearest"


def test_fetch_lyrics_plan_b_featured_artist(fake_lrclib):
    fake_lrclib([item("Baby", "Justin Bieber feat. Ludacris", 214, "baby baby")])
    assert core._fetch_lyrics("Justin Bieber Baby", 240) == "baby baby"


def test_fetch_lyrics_no_duration_takes_first(fake_lrclib):
    fake_lrclib([item("A", "B", 100, "first"), item("C", "D", 300, "second")])
    assert core._fetch_lyrics("whatever", 0) == "first"


def test_fetch_lyrics_instrumental_and_empty(fake_lrclib):
    fake_lrclib([item("Song", "Artist", 200, None, instrumental=True)])
    assert core._fetch_lyrics("Artist Song", 200) == ""
    fake_lrclib([item("Song", "Artist", 200, None)])
    assert core._fetch_lyrics("Artist Song", 200) is None


def test_fetch_lyrics_empty_query_and_network_error():
    assert core._fetch_lyrics("   ", 100) is None
    # urlopen ist per conftest gesperrt -> Fehler wird abgefangen
    assert core._fetch_lyrics("Maroon 5 Payphone", 231) is None


# ── find_bad_words (gemockte Lyrics + Spracherkennung) ──

def _w(word, s):
    return dict(s=s, e=s + 0.3, w=word)


@pytest.fixture
def asr(monkeypatch):
    calls = []

    def setup(lyrics, first, english):
        monkeypatch.setattr(core, "get_lyrics", lambda path: dict(synced=[], plain=lyrics))

        def fake_transcribe(path, progress, hot=(), lang=None):
            calls.append(dict(lang=lang, hot=list(hot)))
            return english if lang == "en" else first
        monkeypatch.setattr(core, "transcribe_words", fake_transcribe)
        return calls
    return setup


def test_find_bad_words_second_pass_english(asr):
    # Gangnam-Style-Fall: koreanisch erkannt, Songtext hat aber "sexy"
    calls = asr("Oppan gangnam style\nHey, sexy lady",
                [_w("오빤", 1.0), _w("강남스타일", 1.5)],
                [_w("oppa", 1.0), _w("gangnam", 1.5), _w("hey", 10.0), _w("sexy", 10.4), _w("lady", 10.8)])
    hits = core.find_bad_words("/tmp/psy.mp3", lambda *_: None)
    assert [c["lang"] for c in calls] == [None, "en"]
    assert "sexy" in calls[0]["hot"]
    assert len(hits) == 1
    a, b, w = hits[0]
    assert w == "sexy"
    assert a == pytest.approx(10.34) and b == pytest.approx(10.76)


def test_find_bad_words_no_second_pass_if_first_finds(asr):
    calls = asr("what the fuck", [_w("what", 0), _w("the", 0.5), _w("fuck", 1.0)], [])
    hits = core.find_bad_words("/tmp/x.mp3", lambda *_: None)
    assert [c["lang"] for c in calls] == [None]
    assert [h[2] for h in hits] == ["fuck"]


def test_find_bad_words_no_second_pass_if_lyrics_clean(asr):
    calls = asr("sunshine and rainbows", [_w("sunshine", 0)], [_w("fuck", 0)])
    assert core.find_bad_words("/tmp/x.mp3", lambda *_: None) == []
    assert [c["lang"] for c in calls] == [None]


def test_find_bad_words_second_pass_error_is_ignored(asr, monkeypatch):
    asr("Hey, sexy lady", [_w("hey", 0)], [])

    def boom(path, progress, hot=(), lang=None):
        if lang:
            raise RuntimeError("kein Modell")
        return [_w("hey", 0)]
    monkeypatch.setattr(core, "transcribe_words", boom)
    assert core.find_bad_words("/tmp/x.mp3", lambda *_: None) == []


# ── Links ──

@pytest.mark.parametrize("url,expected", [
    ("https://www.youtube.com/watch?v=abc123&list=PL123", False),
    ("https://youtu.be/abc123?list=PL123&v=abc", False),
    ("https://www.youtube.com/playlist?list=PL123", True),
    ("https://music.youtube.com/playlist?list=PL123", True),
    ("https://soundcloud.com/artist/sets/my-set", True),
    ("https://soundcloud.com/artist/song", False),
    ("https://artist.bandcamp.com/album/xyz", True),
    ("https://www.youtube.com/watch?v=abc123", False),
    ("youtube.com/playlist?list=PL123", False),        # kein http
    ("Maroon 5 Payphone", False),
])
def test_is_playlist_link(url, expected):
    assert core.is_playlist_link(url) is expected


def test_is_playlist_link_youtu_be_single_video_from_playlist():
    assert core.is_playlist_link("https://youtu.be/abc123?list=PL123") is False


@pytest.mark.parametrize("url,expected", [
    ("https://open.spotify.com/track/abc", True),
    ("https://spotify.link/xyz", True),
    ("https://music.apple.com/de/album/x/123?i=456", True),
    ("https://www.deezer.com/de/track/123", True),
    ("https://deezer.page.link/abc", True),
    ("  HTTPS://OPEN.SPOTIFY.COM/track/abc  ", True),
    ("https://soundcloud.com/artist/song", False),
    ("https://www.youtube.com/watch?v=abc", False),
    ("open.spotify.com/track/abc", False),             # kein http
    ("spotify", False),
])
def test_is_meta_link(url, expected):
    assert extras.is_meta_link(url) is expected
