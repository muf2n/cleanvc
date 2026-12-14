"""Schimpfwoerter in vielen Sprachen – und harmlose Woerter, die aehnlich aussehen, bleiben frei."""
import pytest
import core

BAD = ["mierda", "putain", "cazzo", "caralho", "kurwa", "блять", "сука", "orospu", "शरम" if False else "मादरचोद",
       "địt", "tangina", "anjing", "クソ", "死ね", "씨발", "개새끼", "他妈的", "傻逼", "เหี้ย", "كس", "godverdomme",
       "Scheiße", "fuck", "chinga", "vaffanculo", "pierdolę", "blyat"]
OK = ["Jackson", "ジャクソン", "パチンコ", "マンゴー", "ゾクゾク", "ファックス", "やくそく", "시발점", "cụm", "tít", "fagioli",
      "FDP", "suka", "ayrı", "aminado", "p'tit", "fickle", "Manko", "nutteloos", "muschio", "Uganda", "युगांडा",
      "conocer", "cono", "putting", "merci", "Lady", "Gaga"]


@pytest.fixture(autouse=True)
def _plain(monkeypatch):
    monkeypatch.setattr(core, "ROBLOX_RULES", False)
    monkeypatch.setattr(core, "SENS", "normal")


@pytest.mark.parametrize("w", BAD)
def test_bad_in_many_languages(w):
    assert core.is_bad_word(w)


@pytest.mark.parametrize("w", OK)
def test_harmless_lookalikes(w):
    assert not core.is_bad_word(w)


def test_split_japanese_and_korean_tokens():
    assert core.bad_word_indices(["お前", "ク", "ソ", "だ"]) == {1, 2}
    assert core.bad_word_indices(["씨", "발"]) == {0, 1}
    assert core.bad_word_indices(["시", "발점"]) == set()


def test_lyrics_in_other_languages():
    sw, _ = core.lyric_bad_words("君はクソだ\nputain de merde", roblox=False)
    assert "クソ" in sw and "putain" in sw


def test_many_languages_listed():
    assert len(core.FILTER_LANGUAGES) >= 15
