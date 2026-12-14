import pytest

import core


def idx(text):
    return core.bad_word_indices(text.split())


# ── Schimpfwoerter ──

@pytest.mark.parametrize("text,expected", [
    ("what the fuck man", {2}),
    ("this is fucking great", {2}),
    ("du bist ein arschloch", {3}),
    ("so eine scheiße", {2}),
    ("Shit!", {0}),
    ("hello world nice day", set()),
])
def test_swear_words(text, expected):
    assert idx(text) == expected


def test_empty_and_none():
    assert core.bad_word_indices([]) == set()
    assert core.bad_word_indices([None, "", "  "]) == set()


# ── Roblox-Regeln ──

def test_add_me_on_snapchat():
    out = idx("add me on snapchat")
    assert {0, 1, 3} <= out          # "add me" (Phrase) + "snapchat" (Plattform)


def test_kill_yourself():
    assert {0, 1} <= idx("kill yourself now")
    assert idx("just kys bro") == {1}
    assert {0, 1} <= idx("go die")


def test_ich_wohne_in_graz_also_following_words():
    out = idx("ich wohne in Graz")
    assert out == {0, 1, 2, 3}       # "Graz" (Folgewort) wird mit ueberpiept


def test_following_words_limited_to_three():
    words = "ich wohne in Graz am Hauptplatz neben dem Brunnen".split()
    out = core.bad_word_indices(words)
    assert out == {0, 1, 2, 3, 4, 5}
    assert 6 not in out and 8 not in out


def test_my_name_is_hides_name():
    out = idx("hi my name is Max")
    assert {1, 2, 3, 4} <= out
    assert 0 not in out


def test_phone_number_in_one_word():
    assert idx("ruf 066412345 an") == {1}


def test_phone_number_split_over_words():
    out = idx("call 0664 123 45 now")
    assert {1, 2, 3} <= out
    assert 0 not in out and 4 not in out


def test_meine_nummer_phrase_and_digits():
    out = idx("meine nummer ist 0664 123 45 67")
    assert out == set(range(7))


def test_short_numbers_stay_free():
    assert idx("ich hab 3 kills") == set()
    assert idx("the score is 12 to 5") == set()
    assert idx("1234 ok") == set()            # nur 4 Ziffern


def test_number_at_end_of_sentence():
    out = idx("number 12345")
    assert 1 in out


def test_punctuation_is_ignored_in_phrases():
    assert {0, 1} <= core.bad_word_indices(["Kill", "yourself!"])


def test_roblox_rules_off(roblox_rules):
    roblox_rules(False)
    assert idx("add me on snapchat") == set()
    assert idx("ich wohne in Graz") == set()
    assert idx("call 0664 123 45 now") == set()
    assert idx("kill yourself") == set()
    # Schimpfwoerter bleiben verboten
    assert idx("what the fuck") == {2}


def test_roblox_rules_restored_after_previous_test():
    assert core.ROBLOX_RULES is True
    assert idx("add me on snapchat")


# ── is_bad_word / censor ──

@pytest.mark.parametrize("w", ["fuck", "Fucking", "shit", "Arschloch", "bitch!", "SEX"])
def test_is_bad_word_true(w):
    assert core.is_bad_word(w)


@pytest.mark.parametrize("w", ["hello", "", None, "class", "Sussex", "essex", "Dickens", "scunthorpe"])
def test_is_bad_word_false(w):
    assert not core.is_bad_word(w)


def test_is_bad_word_roblox_words(roblox_rules):
    assert core.is_bad_word("snapchat")
    assert core.is_bad_word("discord")
    assert core.is_bad_word("idiot")
    roblox_rules(False)
    assert not core.is_bad_word("snapchat")
    assert not core.is_bad_word("idiot")
    assert core.is_bad_word("fuck")


@pytest.mark.parametrize("w,expected", [
    ("fuck", "f***"),
    ("shit", "s***"),
    ("ab", "a*"),
    ("a", "a"),
    ("", ""),
])
def test_censor(w, expected):
    assert core.censor(w) == expected
