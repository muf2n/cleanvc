import json
import os
import shutil
import subprocess
import sys
import time

import pytest

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STARTER = os.path.join(APP_DIR, "cleanvc.py")

BROKEN = "raise RuntimeError('kaputtes Update')\n"
GOOD = ("import os\n"
        "# funktionierende alte Version\n"
        "def main():\n"
        "    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ran.txt'), 'a') as f:\n"
        "        f.write('ok\\n')\n")


def _env(tmp_path):
    env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "PYTHONPATH")}
    env["HOME"] = str(tmp_path)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


@pytest.fixture
def app(tmp_path):
    d = tmp_path / "app"
    d.mkdir()
    shutil.copy(STARTER, d / "cleanvc.py")
    (d / "cvapp.py").write_text(BROKEN, encoding="utf-8")
    (d / "cvapp.py.bak").write_text(GOOD, encoding="utf-8")
    return d


def _start(d, tmp_path):
    return subprocess.run([sys.executable, str(d / "cleanvc.py")], cwd=str(d), env=_env(tmp_path),
                          capture_output=True, text=True, timeout=20)


def _wait_for(path, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        if path.exists():
            return True
        time.sleep(0.05)
    return False


def test_rollback_after_failed_update(app, tmp_path):
    marker = app / "update_pending.json"
    marker.write_text(json.dumps({"version": "9.9.9", "from": "3.9.0", "files": ["cvapp.py"], "new": []}),
                      encoding="utf-8")
    r = _start(app, tmp_path)
    assert r.returncode == 0, r.stderr
    assert (app / "cvapp.py").read_text(encoding="utf-8") == GOOD
    assert not (app / "cvapp.py.bak").exists()
    assert not marker.exists()
    # Neustart (--restart) startet die wiederhergestellte Version
    assert _wait_for(app / "ran.txt")
    log = tmp_path / ".cleanvc_logs" / "start_fehler.log"
    assert log.exists()
    txt = log.read_text(encoding="utf-8")
    assert "kaputtes Update" in txt and "9.9.9" in txt


def test_rollback_removes_new_files_but_never_starter(app, tmp_path):
    (app / "neu.py").write_text("x = 1\n", encoding="utf-8")
    (app / "update_pending.json").write_text(json.dumps(
        {"version": "9.9.9", "from": "3.9.0", "files": ["cvapp.py", "neu.py", "cleanvc.py", "../evil.py"],
         "new": ["neu.py", "cleanvc.py"]}), encoding="utf-8")
    r = _start(app, tmp_path)
    assert r.returncode == 0, r.stderr
    assert not (app / "neu.py").exists()
    assert (app / "cleanvc.py").exists()
    assert (app / "cvapp.py").read_text(encoding="utf-8") == GOOD
    _wait_for(app / "ran.txt")


def test_no_marker_no_rollback(app, tmp_path):
    r = _start(app, tmp_path)
    assert r.returncode != 0
    assert "kaputtes Update" in r.stderr
    assert (app / "cvapp.py").read_text(encoding="utf-8") == BROKEN
    assert (app / "cvapp.py.bak").read_text(encoding="utf-8") == GOOD
    time.sleep(0.3)
    assert not (app / "ran.txt").exists()


def test_working_app_starts_normally(app, tmp_path):
    (app / "cvapp.py").write_text(GOOD, encoding="utf-8")
    marker = app / "update_pending.json"
    marker.write_text(json.dumps({"files": ["cvapp.py"]}), encoding="utf-8")
    r = _start(app, tmp_path)
    assert r.returncode == 0, r.stderr
    assert (app / "ran.txt").read_text() == "ok\n"
    assert marker.exists()                         # Marker raeumt erst die App selbst weg
    assert (app / "cvapp.py.bak").exists()
