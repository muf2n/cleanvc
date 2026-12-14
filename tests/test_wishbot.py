"""Wunsch-Bot ohne echtes Discord: Befehls-Parser, Rechte, Limit, Skip-Abstimmung, eigene Texte."""
import extras
from extras import BotBrain, parse_bot_command, skip_votes_needed, clean_wish_cfg, bot_text


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def brain(np="Song A", **settings):
    calls = {"wish": [], "skip": []}
    clk = Clock()
    b = BotBrain(lambda q, who, ch, wid: calls["wish"].append((q, who, ch, wid)),
                 lambda who: calls["skip"].append(who), lambda: np, clock=clk)
    b.settings = clean_wish_cfg(settings)
    b.me = "muf"
    return b, calls, clk


def ctx(uid, who=None, owner=False, roles=(), listeners=0):
    return dict(uid=uid, who=who or f"user{uid}", channel=55, roles=list(roles), owner=owner, listeners=listeners)


def test_parser():
    assert parse_bot_command("!wunsch  Never Gonna Give You Up ") == ("wish", "Never Gonna Give You Up")
    assert parse_bot_command("!PLAY abc") == ("wish", "abc")
    assert parse_bot_command("!song") == ("np", "")
    assert parse_bot_command("!wunsch") == ("help", "")
    assert parse_bot_command("!skip") == ("skip", "")
    assert parse_bot_command("!queue") == ("queue", "")
    assert parse_bot_command("!q") == ("queue", "")
    assert parse_bot_command("!hilfe") == ("help", "")
    assert parse_bot_command("hallo !skip") is None
    assert parse_bot_command("!skipper") is None
    assert parse_bot_command("") is None


def test_votes_needed():
    assert [skip_votes_needed(n) for n in range(0, 9)] == [2, 2, 2, 2, 2, 3, 3, 4, 4]


def test_cfg_and_text():
    c = clean_wish_cfg({"skip": "all", "role": "@DJ ", "max": "99", "msg_wish": "  "})
    assert c["skip"] == "all" and c["role"] == "DJ" and c["max"] == 20 and c["msg_wish"] == extras.DEFAULT_WISH_MSG
    assert clean_wish_cfg(None)["max"] == 3 and clean_wish_cfg({"max": "x"})["max"] == 3
    assert clean_wish_cfg({"skip": "hacker"})["skip"] == "owner"
    assert bot_text("Lade {song} für {wer}", "Song", "Ana") == "Lade **Song** für Ana"
    assert bot_text("{song.__class__} {0} {", "x") == "{song.__class__} {0} {"     # kein format-Trick


def test_wish_custom_text_and_cooldown():
    b, calls, clk = brain(msg_wish="Okay {wer}, {song} kommt!")
    assert b.handle("!wunsch Song X", ctx(1, "Ana")) == "Okay Ana, **Song X** kommt!"
    assert calls["wish"] == [("Song X", "Ana", 55, 1)]
    assert "Kurz warten" in b.handle("!wunsch Song Y", ctx(1))
    clk.t += 16
    assert "Wird" not in b.handle("!wunsch Song Y", ctx(1)) and len(calls["wish"]) == 2


def test_wish_role():
    b, calls, _ = brain(role="DJ")
    assert "Rolle" in b.handle("!wunsch a", ctx(1, roles=["Member"]))
    assert b.handle("!wunsch a", ctx(2, roles=["member", "dj"])).startswith("🎵 Wird geladen")
    assert b.handle("!wunsch a", ctx(3, owner=True)).startswith("🎵")          # Besitzer darf immer
    assert len(calls["wish"]) == 2


def test_wish_limit_counts_pending_and_queue():
    b, calls, clk = brain(max=2)
    for _ in range(2):
        b.handle("!wunsch a", ctx(7))
        clk.t += 20
    r = b.handle("!wunsch c", ctx(7))
    assert "max. 2" in r and len(calls["wish"]) == 2
    # Wunsch 1 ist fertig geladen und liegt jetzt in der Warteschlange der App -> zaehlt weiter
    assert b.done(1) == 7
    b.queue = [("a", 7, "user7")]
    assert "max. 2" in b.handle("!wunsch c", ctx(7))
    b.queue = []                                   # gespielt -> wieder Platz
    assert b.handle("!wunsch c", ctx(7)).startswith("🎵")
    # andere Leute sind nicht betroffen
    assert b.handle("!wunsch z", ctx(8)).startswith("🎵")
    # alte "haengende" Wuensche verfallen
    clk.t += 1000
    assert b.in_queue(7) == 0


def test_skip_owner_only():
    b, calls, _ = brain()
    assert "Nur muf" in b.handle("!skip", ctx(1))
    assert b.handle("!skip", ctx(9, owner=True)) == "⏭ Übersprungen."
    assert calls["skip"] == ["user9"]


def test_skip_vote():
    b, calls, _ = brain(skip="all")
    r = b.handle("!skip", ctx(1, listeners=6))
    assert "1/3" in r and not calls["skip"]
    assert "1/3" in b.handle("!skip", ctx(1, listeners=6))          # doppelt zaehlt nicht
    assert "2/3" in b.handle("!skip", ctx(2, listeners=6))
    assert "geschafft" in b.handle("!skip", ctx(3, listeners=6))
    assert len(calls["skip"]) == 1
    # neue Abstimmung beginnt bei 0; ohne Sprachkanal: 2 Stimmen
    assert "1/2" in b.handle("!skip", ctx(1))
    assert "geschafft" in b.handle("!skip", ctx(2))


def test_skip_votes_reset_on_new_song():
    cur = {"s": "A"}
    calls = []
    b = BotBrain(lambda *a: None, calls.append, lambda: cur["s"])
    b.settings = clean_wish_cfg({"skip": "all"})
    assert "1/2" in b.handle("!skip", ctx(1))
    cur["s"] = "B"
    assert "1/2" in b.handle("!skip", ctx(2))
    assert calls == []


def test_skip_nothing_playing():
    b, calls, _ = brain(np="", skip="all")
    assert b.handle("!skip", ctx(1, owner=True)) == "Gerade läuft nichts."
    assert calls["skip"] == []


def test_queue_and_help():
    b, _, _ = brain(role="DJ", skip="all")
    assert "leer" in b.handle("!queue", ctx(1))
    b.queue = [(f"Song {i}", i, f"user{i}" if i % 2 else "") for i in range(8)]
    q = b.handle("!queue", ctx(1))
    assert "1. Song 0\n" in q and "2. Song 1 (Wunsch von user1)" in q and "5. Song 4" in q
    assert "Song 5" not in q and "3 weitere" in q
    h = b.handle("!hilfe", ctx(1))
    assert "!queue" in h and "!skip" in h and "DJ" in h and "Abstimmung" in h
    assert b.handle("!np", ctx(1)) == "🎧 Läuft gerade: **Song A**"
    assert b.handle("normaler Text", ctx(1)) is None


def test_wishbot_wiring():
    got = []
    wb = extras.WishBot(lambda *a: got.append(("wish",) + a), lambda who: None, lambda: "X",
                        on_skip=lambda who: got.append(("skip", who)))
    wb.me = " Muf "
    assert wb.brain.me == "Muf"
    wb.brain.handle("!wunsch abc", ctx(1, "Ana"))
    wb.brain.handle("!skip", ctx(2, "Muf", owner=True))
    assert got == [("wish", "abc", "Ana", 55, 1), ("skip", "Muf")]


class _Player:
    playing = True


class _App:
    def __init__(self):
        self.playlist, self.current, self.upnext = ["/m/Alt.mp3"], 0, []
        self.player = _Player()
        self.status = ""
        self.status_txt = type("S", (), {"set": lambda s, v: setattr(self, "status", v)})()

    def _add(self, paths, to_view=False):
        self.playlist += [p for p in paths if p not in self.playlist]

    def queue_song(self, p):
        self.upnext.append(p)

    def next_track(self, auto):
        p = self.upnext.pop(0)
        self.current = self.playlist.index(p)


def test_app_glue_queue_and_now_playing():
    a = _App()
    sent = []
    wb = extras.WishBot(lambda *x: None, lambda w: None, lambda: "Alt")
    wb.send = lambda ch, text: sent.append((ch, text))
    wb.brain.settings = clean_wish_cfg({"msg_np": "Jetzt: {song} von {wer}"})
    a.wishbot = wb
    wb.brain.handle("!wunsch neu", ctx(42, "Ana"))
    assert wb.brain.in_queue(42) == 1
    extras.wish_done(a, "/m/Neu.mp3", "Neu", "wish:55:1:Ana")
    assert sent == [(55, "✔ **Neu** ist in der Warteschlange (Platz 1)")]
    extras.wish_tick(a)
    assert wb.brain.queue == [("Neu", 42, "Ana")] and wb.brain.in_queue(42) == 1
    a.next_track(True)                                  # Song startet
    extras.wish_tick(a)
    assert sent[-1] == (55, "Jetzt: **Neu** von Ana") and wb.brain.queue == []
    extras.wish_tick(a)
    assert len(sent) == 2                               # nur einmal melden
    # altes Format ohne Wunsch-ID
    extras.wish_done(a, "/m/Alt2.mp3", "Alt2", "wish:55:Bob:mit:Doppelpunkt")
    assert a.upnext == ["/m/Alt2.mp3"]
