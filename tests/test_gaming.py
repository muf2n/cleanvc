"""Spiel-Profile und Overlay-Layouts (reine Logik aus core)."""
import json

import core


def test_profiles_take_over_old_game_playlists():
    old = {"🎮 Roblox – RIVALS": "Zocken", "🎮 Fortnite": "Chill", "leer": ""}
    got = core.clean_game_profiles(None, old)
    assert got == {"🎮 Roblox – RIVALS": {"playlist": "Zocken"}, "🎮 Fortnite": {"playlist": "Chill"}}
    # vorhandenes Profil bleibt, nur fehlende Playlist wird ergaenzt
    got = core.clean_game_profiles({"🎮 Fortnite": {"volume": 70}}, old)
    assert got["🎮 Fortnite"] == {"volume": 70, "playlist": "Chill"}
    # zurueck fuer aeltere Versionen
    assert core.game_playlists_from_profiles(got)["🎮 Fortnite"] == "Chill"


def test_clean_game_profile_tolerant():
    p = core.clean_game_profile({"playlist": " A ", "board": "", "volume": "250", "fx": None,
                                 "target": "xbox", "foo": 1})
    assert p == {"playlist": "A", "volume": 200}
    assert core.clean_game_profile("kaputt") == {}
    assert core.clean_game_profiles({"x": {}, "": {"volume": 5}}) == {}


def test_apply_caps_volume_with_roblox_guard():
    prof = {"volume": 150, "target": "roblox"}
    plan = core.plan_game_profile(prof, current_target="discord", guard=True, playing=False, max_vol=60)
    assert plan["target"] == "roblox" and plan["volume"] == 60 and plan["capped"]
    # Schutz aus -> volle Lautstaerke
    plan = core.plan_game_profile(prof, current_target="discord", guard=False, playing=False, max_vol=60)
    assert plan["volume"] == 150 and "capped" not in plan
    # Profil sagt nichts zum Modus, App ist aber im Roblox-Modus -> trotzdem begrenzt
    plan = core.plan_game_profile({"volume": 90}, current_target="roblox", guard=True, playing=False)
    assert plan["volume"] == 60 and "target" not in plan
    # Discord-Profil aus dem Roblox-Modus heraus -> nicht begrenzt
    plan = core.plan_game_profile({"volume": 90, "target": "discord"}, current_target="roblox", guard=True,
                                  playing=False)
    assert plan == {"target": "discord", "volume": 90}


def test_apply_playlist_only_when_idle_and_known_things():
    prof = {"playlist": "Zocken", "board": "Memes", "fx": "nightcore"}
    plan = core.plan_game_profile(prof, current_target="discord", guard=True, playing=False,
                                  playlists=["Zocken"], boards=["Memes"])
    assert plan["playlist"] == "Zocken" and plan["board"] == "Memes"
    assert plan["fx"]["tempo"] == "nightcore"
    plan = core.plan_game_profile(prof, current_target="discord", guard=True, playing=True,
                                  playlists=["Zocken"], boards=[])
    assert "playlist" not in plan and "board" not in plan
    # geloeschtes Preset / unbekannter Effekt -> nichts aendern
    assert "fx" not in core.plan_game_profile({"fx": "preset:Weg"}, current_target="discord", guard=False,
                                              playing=False, presets={})
    st = core.MusicFX.clean_state({"echo": True})
    plan = core.plan_game_profile({"fx": "preset:Hall"}, current_target="discord", guard=False, playing=False,
                                  presets={"Hall": st})
    assert plan["fx"] == st


def test_ov_widgets_keep_old_positions():
    old = {"music": {"x": 900, "y": 33, "pinned": True, "show": True}, "mic": {"x": 5, "y": 6, "pinned": False}}
    st = core.clean_ov_widgets(old, {"music": (1, 1), "mic": (2, 2), "sounds": (3, 4), "lyrics": (7, 8)})
    assert (st["music"]["x"], st["music"]["y"], st["music"]["pinned"]) == (900, 33, True)
    assert (st["mic"]["x"], st["mic"]["y"], st["mic"]["pinned"], st["mic"]["show"]) == (5, 6, False, True)
    assert (st["sounds"]["x"], st["sounds"]["y"]) == (3, 4)
    assert st["music"]["scale"] == 100 and st["music"]["alpha"] == 82 and st["music"]["color"] == ""
    bad = core.clean_ov_widget({"scale": 999, "alpha": 1, "color": "rot"}, "lyrics")
    assert (bad["scale"], bad["alpha"], bad["color"]) == (150, 40, "")


def test_ov_layout_save_and_load():
    st = core.clean_ov_widgets({}, {"music": (10, 10), "mic": (20, 20), "sounds": (30, 30), "lyrics": (40, 40)})
    st["music"].update(x=500, scale=130, alpha=60, color="#ff0000")
    lays = {"Roblox": core.ov_layout_snapshot(st)}
    st["music"]["x"] = 1                     # spaeteres Verschieben aendert das Layout nicht
    assert lays["Roblox"]["music"]["x"] == 500
    lays = core.clean_ov_layouts(json.loads(json.dumps(lays)))   # wie gespeichert + geladen
    new = core.ov_layout_apply(st, lays["Roblox"])
    assert new["music"]["x"] == 500 and new["music"]["scale"] == 130 and new["music"]["color"] == "#ff0000"
    # Widget fehlt im Layout -> bleibt wie es ist
    partial = core.ov_layout_apply(new, {"mic": {"x": 77, "y": 88}})
    assert partial["mic"]["x"] == 77 and partial["music"]["x"] == 500
    assert core.clean_ov_layouts({"": {}, "X": "kaputt", "Y": {"music": {"x": 3}}}) == \
        {"Y": {"music": core.clean_ov_widget({"x": 3}, "music")}}
