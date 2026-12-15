"""Grosse Sprachlisten (badwords.json): laden, alle Beispiele erkannt, typische Alltagswoerter frei."""
import json
import os
import pytest
import core

HERE = os.path.dirname(__file__)
EX = json.load(open(os.path.join(HERE, "badwords_examples.json"), encoding="utf-8"))


@pytest.fixture(autouse=True)
def _plain(monkeypatch):
    monkeypatch.setattr(core, "ROBLOX_RULES", False)
    monkeypatch.setattr(core, "SENS", "normal")


def test_loaded_many_languages():
    assert len(core.FILTER_LANGUAGES) >= 35
    assert not core._USE_BUILTIN
    for lang in ("en", "de", "tr", "ja", "ko", "zh", "ar", "ru", "es", "tl", "no", "sr"):
        assert core.HOT_BY_LANG.get(lang), lang


@pytest.mark.parametrize("code", sorted(EX))
def test_examples_detected(code):
    miss = [e for e in EX[code] if not core.bad_word_indices(e.split()) and not core.bad_word_indices(list(e))]
    assert not miss, miss


@pytest.mark.parametrize("text", ["hoe gaat het", "ich höre dich", "wir fanden das gut", "die FDP", "Nike Schuhe",
                                  "Küken und Küsse", "ein fitter Typ", "다시 발견", "날씨 발표", "生日你快乐", "我操作电脑",
                                  "ジャクソン", "パチンコ", "시발점", "Mango", "Fukushima", "Scunthorpe", "Kurve", "Amina"])
def test_everyday_text_clean(text):
    assert core.bad_word_indices(text.split()) == set()


def test_hot_for_prefers_extra_then_language():
    h = core.hot_for("de", ["eigenes"])
    assert h[0] == "eigenes" and len(h) <= 40 and len(h) > 5
