import json
import os

import stats


def test_counting_and_artist():
    d = stats.new()
    stats.add_play(d, r"C:\Musik\Drake - God's Plan.mp3", day="2026-12-14")
    stats.add_play(d, "Drake feat. Future - Life Is Good.mp3", day="2026-12-14")
    stats.add_play(d, "Ohne Kuenstler.wav", day="2026-12-13")
    stats.add_sound(d, "Airhorn", day="2026-12-14")
    stats.add_sound(d, "Airhorn", day="2026-12-14")
    stats.add_time(d, 5, day="2026-12-14")
    stats.add_time(d, 5, day="2026-12-14")
    stats.add_game(d, "Roblox", 10, day="2026-12-14")
    stats.add_session(d, day="2026-12-14")
    stats.add_censor(d, "Schimpfwort", day="2026-12-14")
    b = d["days"]["2026-12-14"]
    assert b["songs"]["Drake - God's Plan"] == 1
    assert b["artists"] == {"Drake": 2}
    assert b["sounds"] == {"Airhorn": 2}
    assert b["secs"] == 10 and b["sessions"] == 1 and b["games"] == {"Roblox": 10}
    assert "artists" not in d["days"]["2026-12-13"] or d["days"]["2026-12-13"]["artists"] == {}


def test_split_artist():
    assert stats.split_artist("A - B") == ("A", "B")
    assert stats.split_artist("A – B (Clean)") == ("A", "B (Clean)")
    assert stats.split_artist("Nur Titel") == (None, "Nur Titel")
    assert stats.split_artist("Travis Scott x Drake - Sicko")[0] == "Travis Scott"


def test_periods():
    d = stats.new()
    stats.add_time(d, 100, day="2026-12-14")
    stats.add_time(d, 50, day="2026-12-08")      # genau 7 Tage zurueck -> drin
    stats.add_time(d, 30, day="2026-12-07")      # 8 Tage -> nur bei 30
    stats.add_time(d, 7, day="2026-10-01")       # nur bei „Alles“
    for day in ("2026-12-14", "2026-12-07", "2026-10-01"):
        stats.add_play(d, "X - Song", day=day)
    s7 = stats.summary(d, "7", today="2026-12-14")
    assert s7["secs"] == 150 and len(s7["per_day"]) == 7 and s7["per_day"][-1] == ("2026-12-14", 100)
    assert s7["songs"] == [("X - Song", 1)]
    s30 = stats.summary(d, "30", today="2026-12-14")
    assert s30["secs"] == 180 and len(s30["per_day"]) == 30 and s30["plays"] == 2
    sa = stats.summary(d, "all", today="2026-12-14")
    assert sa["secs"] == 187 and sa["plays"] == 3 and sa["artists"] == [("X", 3)]


def test_top_sorting():
    assert stats.top({"b": 2, "a": 2, "c": 5}, 2) == [("c", 5), ("a", 2)]


def test_compact_old_days():
    d = stats.new()
    stats.add_time(d, 60, day="2026-01-01")
    stats.add_play(d, "A - Alt", day="2026-01-01")
    stats.add_time(d, 30, day="2026-12-14")
    stats.compact(d, today="2026-12-14", keep_days=60)
    assert "2026-01-01" not in d["days"] and "2026-12-14" in d["days"]
    assert d["old"]["secs"] == 60 and d["old"]["songs"] == {"A - Alt": 1}
    assert d["old"]["from"] == "2026-01-01"
    assert stats.summary(d, "all", today="2026-12-14")["secs"] == 90
    assert stats.summary(d, "30", today="2026-12-14")["secs"] == 30


def test_compact_size_limit():
    d = stats.new()
    for i in range(40):
        day = f"2026-11-{i % 30 + 1:02d}"
        for k in range(200):
            stats.add_play(d, f"Kuenstler{k} - Ein ziemlich langer Songtitel Nummer {k} {i}", day=day)
    assert stats.size(d) > 200_000
    stats.compact(d, today="2026-12-14", max_bytes=200_000)
    assert stats.size(d) <= 200_000
    assert len(d["old"]["songs"]) <= stats.MAX_KEYS_OLD


def test_migrate_cfg():
    d = stats.new()
    old = {r"C:\M\Eminem - Lose Yourself.mp3": {"plays": 4, "secs": 600.0, "last": 1},
           "kaputt": "nix", r"C:\M\Solo.mp3": {"plays": 0, "secs": 12}}
    assert stats.migrate_cfg(d, old) is True
    assert d["old"]["songs"] == {"Eminem - Lose Yourself": 4}
    assert d["old"]["artists"] == {"Eminem": 4}
    assert d["old"]["secs"] == 612
    assert stats.migrate_cfg(d, old) is False         # nur einmal
    assert d["old"]["songs"]["Eminem - Lose Yourself"] == 4


def test_load_broken_file(tmp_path):
    p = tmp_path / "s.json"
    p.write_text("{kaputt", encoding="utf-8")
    d = stats.load(str(p))
    assert d == stats.new()
    assert os.path.exists(str(p) + ".kaputt")
    p.write_text(json.dumps({"days": {"2026-12-14": {"secs": "x", "songs": {"A": -1, "B": 2}},
                                      "kein-datum": {}}, "old": [], "on": False}), encoding="utf-8")
    d = stats.load(str(p))
    assert d["on"] is False and list(d["days"]) == ["2026-12-14"]
    assert d["days"]["2026-12-14"]["songs"] == {"B": 2} and d["days"]["2026-12-14"]["secs"] == 0
    assert stats.load(str(tmp_path / "fehlt.json")) == stats.new()


def test_save_roundtrip_and_clear(tmp_path):
    p = str(tmp_path / "s.json")
    d = stats.new()
    stats.add_sound(d, "Boom", day="2026-12-14")
    assert stats.save(d, p, today="2026-12-14")
    assert stats.load(p)["days"]["2026-12-14"]["sounds"] == {"Boom": 1}
    d["on"] = False
    stats.clear(d)
    assert d["days"] == {} and d["on"] is False and d["migrated"] is True


def test_censor_category():
    import core
    assert stats.censor_category("fuck", core.BAD_RE, core._RBX_RE) == "Schimpfwort"
    assert stats.censor_category("0176123456", core.BAD_RE, core._RBX_RE) == "Roblox-Regel"
    assert stats.censor_category("", core.BAD_RE, core._RBX_RE) == "Sonstiges"


def test_fmt_dur():
    assert stats.fmt_dur(3700) == "1 Std. 1 Min."
    assert stats.fmt_dur(125) == "2 Min."
    assert stats.fmt_dur(9) == "9 Sek."
