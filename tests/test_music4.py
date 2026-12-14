"""Favoriten, Verlauf, Smart Queue und Deezer-Empfehlungen (ohne echtes Netz)."""
import json
import random

import pytest

import core


# ── Favoriten ──

def test_clean_favorites_robust():
    assert core.clean_favorites(None) == []
    assert core.clean_favorites("a.mp3") == []
    assert core.clean_favorites(["a.mp3", 3, None, "", "a.mp3", "b.mp3"]) == ["a.mp3", "b.mp3"]


def test_toggle_favorite():
    favs, on = core.toggle_favorite([], "a.mp3")
    assert favs == ["a.mp3"] and on
    favs, on = core.toggle_favorite(favs, "a.mp3")
    assert favs == [] and not on


def test_favorites_history_save_load_roundtrip(tmp_path):
    favs, _ = core.toggle_favorite(["x.mp3"], "y.mp3")
    hist = core.history_add([], "x.mp3", 100)
    hist = core.history_add(hist, "y.mp3", 200)
    f = tmp_path / "cfg.json"
    f.write_text(json.dumps({"favorites": favs, "history": hist}), encoding="utf-8")
    c = json.loads(f.read_text(encoding="utf-8"))
    assert core.clean_favorites(c["favorites"]) == ["x.mp3", "y.mp3"]
    assert core.clean_history(c["history"]) == [{"p": "y.mp3", "t": 200}, {"p": "x.mp3", "t": 100}]


# ── Verlauf ──

@pytest.mark.parametrize("secs,ended,ok", [(0, False, False), (29.9, False, False), (30, False, True),
                                           (5, True, True), ("kaputt", False, False), (None, True, True)])
def test_history_rule(secs, ended, ok):
    assert core.history_should_count(secs, ended) is ok


def test_history_add_dedupe_and_limit():
    h = []
    for k in range(60):
        h = core.history_add(h, f"s{k}.mp3", k)
    assert len(h) == core.HIST_MAX == 50
    assert h[0] == {"p": "s59.mp3", "t": 59}
    h = core.history_add(h, "s30.mp3", 999)
    assert h[0]["p"] == "s30.mp3" and [e["p"] for e in h].count("s30.mp3") == 1


def test_clean_history_robust():
    raw = [{"p": "a", "t": "12"}, {"p": "a", "t": 5}, "x", {"p": 3}, {"t": 4}, {"p": "b", "t": "nope"}]
    assert core.clean_history(raw) == [{"p": "a", "t": 12}, {"p": "b", "t": 0}]
    assert core.clean_history({"p": "a"}) == []


def test_ago_text():
    assert core.ago_text(0) == ""
    assert core.ago_text(1000, now=1010) == "gerade eben"
    assert core.ago_text(1000, now=1000 + 5 * 60) == "vor 5 Min."
    assert core.ago_text(1000, now=1000 + 3 * 3600) == "vor 3 Std."
    assert core.ago_text(1000, now=1000 + 30 * 3600) == "gestern"


# ── Smart Queue ──

def test_artist_from_name():
    assert core.artist_from_name(r"C:\Music\Drake ft. Future - Life Is Good.mp3") == "drake"
    assert core.artist_from_name("Maroon 5 - Payphone (Clean).mp3") == "maroon 5"
    assert core.artist_from_name("Nur ein Titel.mp3") == ""


ART = lambda p: core.artist_from_name(p)  # noqa: E731


def test_smart_pick_avoids_recent_and_same_artist():
    cands = ["A - 1.mp3", "A - 2.mp3", "B - 1.mp3", "C - 1.mp3", "D - 1.mp3"]
    hist = ["A - 1.mp3", "C - 1.mp3"]        # A-1 laeuft gerade, C-1 lief vorher
    for seed in range(40):
        got = core.smart_pick(cands, hist, ART, random.Random(seed))
        assert got in ("B - 1.mp3", "D - 1.mp3")


def test_smart_pick_same_artist_only_if_needed():
    cands = ["A - 1.mp3", "A - 2.mp3", "B - 1.mp3"]
    hist = ["A - 1.mp3", "B - 1.mp3"]        # nur A-2 ist "frisch" -> trotz gleichem Kuenstler
    assert core.smart_pick(cands, hist, ART, random.Random(1)) == "A - 2.mp3"


def test_smart_pick_all_recent_takes_oldest():
    cands = ["A - 1.mp3", "B - 1.mp3", "C - 1.mp3", "D - 1.mp3"]
    hist = ["A - 1.mp3", "B - 1.mp3", "C - 1.mp3", "D - 1.mp3"]
    assert core.smart_pick(cands, hist, ART, random.Random(3)) == "D - 1.mp3"


def test_smart_pick_never_current_and_edge_cases():
    assert core.smart_pick([], ["x"], ART, random.Random(0)) is None
    assert core.smart_pick(["only.mp3"], ["only.mp3"], ART, random.Random(0)) == "only.mp3"
    assert core.smart_pick(["a", "b"], ["a"], lambda p: "", random.Random(0)) == "b"
    boom = lambda p: (_ for _ in ()).throw(ValueError("kaputt"))  # noqa: E731
    assert core.smart_pick(["a", "b"], ["a"], boom, random.Random(0)) == "b"


def test_smart_pick_window_20():
    cands = [f"K{k} - s.mp3" for k in range(25)]
    hist = cands[:21]                       # aktueller + 20 zuletzt gespielte
    for seed in range(30):
        assert core.smart_pick(cands, hist, ART, random.Random(seed)) in cands[21:]


# ── Empfehlungen (gefaelschtes Deezer) ──

SEARCH = {"data": [{"title": "Payphone", "artist": {"id": 1, "name": "Maroon 5"}}]}
RELATED = {"data": [{"id": 2, "name": "OneRepublic"}, {"id": 3, "name": "Bruno Mars"}, {"id": 4, "name": "Kein Top"}]}
TOPS = {
    2: {"data": [{"title": "Counting Stars", "title_short": "Counting Stars", "artist": {"name": "OneRepublic"}},
                 {"title": "Apologize", "artist": {"name": "OneRepublic"}},
                 {"title": "Secrets", "artist": {"name": "OneRepublic"}}]},
    3: {"data": [{"title": "Grenade", "artist": {"name": "Bruno Mars"}},
                 {"title": "Uptown Funk", "artist": {"name": "Mark Ronson"}}]},
    4: {"data": []},
    1: {"data": [{"title": "Payphone", "artist": {"name": "Maroon 5"}},
                 {"title": "Sugar", "artist": {"name": "Maroon 5"}},
                 {"title": "Memories", "artist": {"name": "Maroon 5"}}]},
}


def fake_deezer(urls):
    def fetch(url):
        urls.append(url)
        assert url.startswith("https://api.deezer.com/")
        if "/search?" in url:
            return SEARCH
        if "/related" in url:
            return RELATED
        aid = int(url.split("/artist/")[1].split("/")[0])
        return TOPS[aid]
    return fetch


def test_parsers():
    assert core.parse_deezer_search(SEARCH) == dict(artist_id=1, artist="Maroon 5", title="Payphone")
    assert core.parse_deezer_search({"data": []}) is None
    assert core.parse_deezer_related(RELATED)[0] == (2, "OneRepublic")
    assert core.parse_deezer_top(TOPS[3])[1] == dict(artist="Mark Ronson", title="Uptown Funk")
    assert core.parse_deezer_top({"data": [{"title": ""}, "x"]}) == []
    with pytest.raises(core.RecError):
        core.parse_deezer_related({"error": {"type": "Exception", "message": "Quota"}})
    with pytest.raises(core.RecError):
        core.parse_deezer_top("kein json")


def test_recommend_similar():
    urls = []
    res = core.recommend_similar("Maroon 5 - Payphone (Official Video)", fetch=fake_deezer(urls), limit=8,
                                 exclude=["OneRepublic - Apologize"])
    names = [x["name"] for x in res["items"]]
    assert res["seed"] == "Maroon 5"
    assert names[:3] == ["OneRepublic - Counting Stars", "OneRepublic - Secrets", "Bruno Mars - Grenade"]
    assert "OneRepublic - Apologize" not in names          # schon vorhanden
    assert "Maroon 5 - Payphone" not in names               # der Song selbst
    assert "Maroon 5 - Sugar" in names                      # aufgefuellt mit Hits vom selben Kuenstler
    assert 5 <= len(names) <= 8 and len(set(names)) == len(names)
    assert "q=Maroon%205%20Payphone" in urls[0]
    assert any("/artist/1/related" in u for u in urls) and any("/artist/2/top?limit=5" in u for u in urls)


def test_recommend_errors_friendly():
    def offline(url):
        raise OSError("kein Netz")
    with pytest.raises(core.RecError, match="Verbindung"):
        core.recommend_similar("x", fetch=offline)
    with pytest.raises(core.RecError, match="nichts gefunden"):
        core.recommend_similar("x", fetch=lambda u: {"data": []})
    with pytest.raises(core.RecError):
        core.recommend_similar("", fetch=lambda u: {})


def test_recommend_default_fetch_blocked_network():
    # conftest sperrt urlopen -> freundlicher Fehler statt Absturz
    with pytest.raises(core.RecError, match="online"):
        core.recommend_similar("Maroon 5 Payphone")
