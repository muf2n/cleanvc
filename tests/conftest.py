import io
import json
import os
import sys
import urllib.request

import pytest

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

import core  # noqa: E402


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    """Kein echtes Netzwerk in Tests (YouTube/lrclib sind ohnehin blockiert)."""
    def _blocked(*a, **k):
        raise OSError("Netzwerk in Tests gesperrt")
    monkeypatch.setattr(urllib.request, "urlopen", _blocked)


@pytest.fixture
def roblox_rules(monkeypatch):
    """Erlaubt das Umschalten von core.ROBLOX_RULES; monkeypatch setzt es danach zurueck."""
    def _set(value):
        monkeypatch.setattr(core, "ROBLOX_RULES", value)
    yield _set


@pytest.fixture
def fake_lrclib(monkeypatch):
    """Ersetzt urlopen durch eine Fake-lrclib-Antwort. Gibt eine Liste der abgefragten URLs zurueck."""
    calls = []

    def install(items):
        def _urlopen(req, timeout=None):
            calls.append(req.full_url if hasattr(req, "full_url") else req)
            return io.BytesIO(json.dumps(items).encode("utf-8"))
        monkeypatch.setattr(urllib.request, "urlopen", _urlopen)
        return calls
    return install
