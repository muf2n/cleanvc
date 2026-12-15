"""Mikro bleibt fest: Geraete werden wiedererkannt, auch wenn Windows Nummer/Reihenfolge aendert."""
import core


def test_device_key_ignores_windows_number_and_api():
    a = "Mikrofon (2- USB Audio Device)  [MME]"
    b = "Mikrofon (USB Audio Device)  [Windows WASAPI]"
    assert core.device_key(a) == core.device_key(b)


def test_match_prefers_same_api():
    labels = ["Mikrofon (3- USB Audio Device)  [WASAPI]", "Mikrofon (3- USB Audio Device)  [MME]",
              "CABLE Output (VB-Audio Virtual C  [MME]"]
    assert core.match_device("Mikrofon (2- USB Audio Device)  [MME]", labels) == labels[1]


def test_match_missing_returns_none():
    assert core.match_device("Headset (Arctis 7)  [MME]", ["Mikrofon (Realtek)  [MME]"]) is None
    assert core.match_device("", ["x"]) is None


def test_virtual_devices_detected():
    assert core.is_virtual_device("CABLE Output (VB-Audio Virtual C  [MME]")
    assert core.is_virtual_device("Voicemeeter Out B1")
    assert not core.is_virtual_device("Mikrofon (Realtek(R) Audio)  [MME]")


def test_mme_truncation_matches():
    # MME schneidet bei 31 Zeichen ab, WASAPI nicht
    assert core.match_device("Mikrofon (Realtek(R) High Definition Audio)  [WASAPI]",
                             ["Mikrofon (Realtek(R) High Defini  [MME]"]) == "Mikrofon (Realtek(R) High Defini  [MME]"
