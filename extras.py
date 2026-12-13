"""CleanVC Extras: Handy-Fernbedienung, Spotify-Import, Sound-Pack, Autostart."""
import os
import re
import sys
import json
import socket
import secrets
import threading
import urllib.request
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# ───────────────────────── Sound-Pack (beliebte Meme-Sounds) ─────────────────────────
SOUND_PACK = [
    "vine boom sound effect", "bruh sound effect", "metal pipe falling sound effect", "airhorn sound effect",
    "sad violin meme sound", "emotional damage meme sound", "taco bell bong sound effect",
    "windows xp error sound", "among us role reveal sound", "wow anime meme sound", "fbi open up sound effect",
    "spongebob disappointed sound", "dun dun dun sound effect", "rizz sound effect", "oh no no no laugh meme",
    "cartoon running sound effect", "punch sound effect", "victory fanfare sound effect",
]


# ───────────────────────── Spotify-Playlist auslesen (ohne Login) ─────────────────────────
def spotify_tracks(url):
    """Liest Name + Songs einer oeffentlichen Spotify-Playlist/Album ueber die Embed-Seite.
    Rueckgabe: (name, ["Kuenstler - Titel", ...])"""
    m = re.search(r"open\.spotify\.com/(?:intl-\w+/)?(playlist|album|track)/([A-Za-z0-9]+)", url)
    if not m:
        raise ValueError("Das ist kein Spotify-Link (open.spotify.com/playlist/...)")
    kind, sid = m.groups()
    req = urllib.request.Request(f"https://open.spotify.com/embed/{kind}/{sid}",
                                 headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120"})
    with urllib.request.urlopen(req, timeout=20) as r:
        html = r.read().decode("utf-8", "replace")
    j = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.S)
    if not j:
        raise RuntimeError("Spotify hat die Seite geändert – Playlist konnte nicht gelesen werden.")
    data = json.loads(j.group(1))
    name, tracks = "Spotify", []

    def walk(o):
        nonlocal name
        if isinstance(o, dict):
            if isinstance(o.get("trackList"), list):
                for t in o["trackList"]:
                    if isinstance(t, dict) and t.get("title"):
                        artist = t.get("subtitle") or ""
                        tracks.append((artist.split(",")[0].strip() + " - " if artist else "") + t["title"])
                if o.get("name") or o.get("title"):
                    name = o.get("name") or o.get("title")
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(data)
    if not tracks and kind == "track":
        t = re.search(r'"title":"(.*?)".*?"subtitle":"(.*?)"', html)
        if t:
            tracks = [f"{t.group(2)} - {t.group(1)}"]
    seen, out = set(), []
    for t in tracks:
        if t not in seen:
            seen.add(t)
            out.append(t)
    if not out:
        raise RuntimeError("Keine Songs gefunden – ist die Playlist öffentlich?")
    return str(name)[:40], out


# ───────────────────────── Autostart mit Windows ─────────────────────────
def _startup_file():
    return os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup", "CleanVC.vbs")


def autostart_enabled():
    return os.name == "nt" and os.path.exists(_startup_file())


def set_autostart(on):
    if os.name != "nt":
        return False
    f = _startup_file()
    if on:
        exe = sys.executable
        if exe.lower().endswith("python.exe"):
            exe = exe[:-10] + "pythonw.exe"
        script = os.path.join(BASE_DIR, "cleanvc.py")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write('CreateObject("WScript.Shell").Run """%s"" ""%s"" --min", 0, False\n' % (exe, script))
    elif os.path.exists(f):
        os.remove(f)
    return True


# ───────────────────────── Handy-Fernbedienung ─────────────────────────
def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


PAGE = r"""<!DOCTYPE html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
<title>CleanVC Fernbedienung</title><style>
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}body{margin:0;font-family:system-ui,Segoe UI,Arial;background:#0f1014;color:#eee}
header{padding:16px;background:#17181e;position:sticky;top:0;z-index:2}h1{font-size:18px;margin:0 0 4px}#now{color:#1ed760;font-weight:700;font-size:15px;min-height:20px}
.ctl{display:flex;gap:10px;justify-content:center;margin:12px 0 6px}.ctl button{width:64px;height:64px;border-radius:50%;font-size:24px}
button{background:#23252e;color:#eee;border:0;border-radius:12px;padding:12px;font-size:15px}button:active{background:#1ed760;color:#000}
#play{background:#fff;color:#000}.vol{display:flex;align-items:center;gap:10px}input[type=range]{flex:1;accent-color:#1ed760}
.tabs{display:flex;gap:6px;padding:10px 16px}.tabs button{flex:1}.tabs .on{background:#fff;color:#000}
.list{padding:0 12px 30px}.song{display:block;width:100%;text-align:left;margin:6px 0}.song.cur{outline:2px solid #1ed760}
.grid{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;padding:0 12px 30px}.grid button{min-height:64px}
</style></head><body><header><h1>🎵 CleanVC</h1><div id="now">…</div>
<div class="ctl"><button onclick="c('prev')">⏮</button><button id="play" onclick="c('play')">⏯</button><button onclick="c('next')">⏭</button></div>
<div class="vol">🔈<input id="vol" type="range" min="0" max="200" onchange="c('vol',this.value)"><span id="vl"></span></div>
<div class="ctl" style="margin-top:8px"><button style="width:auto;border-radius:12px;height:auto" onclick="c('mic')">🎙 Mikro an/aus</button>
<button style="width:auto;border-radius:12px;height:auto" onclick="c('stopsfx')">■ Sounds stoppen</button></div></header>
<div class="tabs"><button id="t1" class="on" onclick="tab(1)">Songs</button><button id="t2" onclick="tab(2)">Soundboard</button></div>
<div id="songs" class="list"></div><div id="sounds" class="grid" style="display:none"></div>
<script>
const K=new URLSearchParams(location.search).get('k');let S=null,T=1;
function c(a,v){fetch('/api/cmd?k='+K+'&c='+a+(v!==undefined?'&v='+encodeURIComponent(v):'')).then(()=>setTimeout(load,250))}
function tab(n){T=n;document.getElementById('songs').style.display=n==1?'':'none';document.getElementById('sounds').style.display=n==2?'':'none';
document.getElementById('t1').className=n==1?'on':'';document.getElementById('t2').className=n==2?'on':''}
function esc(s){return s.replace(/[&<>"]/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[m]))}
function load(){fetch('/api/state?k='+K).then(r=>r.json()).then(d=>{const first=!S;S=d;
document.getElementById('now').textContent=(d.playing?'▶ ':'⏸ ')+(d.title||'Nichts ausgewählt');
const v=document.getElementById('vol');if(document.activeElement!==v)v.value=d.vol;document.getElementById('vl').textContent=d.vol+'%';
if(first||d.sig!==load.sig){load.sig=d.sig;
document.getElementById('songs').innerHTML=d.songs.map((s,i)=>'<button class="song'+(i==d.cur?' cur':'')+'" onclick="c(\'song\','+i+')">'+(s.locked?'🔒 ':'')+esc(s.n)+'</button>').join('');
document.getElementById('sounds').innerHTML=d.sounds.map((s,i)=>'<button onclick="c(\'sound\','+i+')">'+esc(s)+'</button>').join('');}
else{document.querySelectorAll('.song').forEach((b,i)=>b.classList.toggle('cur',i==d.cur))}}).catch(()=>{document.getElementById('now').textContent='⚠ Keine Verbindung zum PC'})}
load();setInterval(load,2000);
</script></body></html>"""


class Remote:
    """Kleiner Webserver im WLAN. Befehle gehen ueber on_cmd(cmd, wert) an die App (thread-sicher per Queue)."""

    def __init__(self, get_state, on_cmd, port=8765):
        self.get_state, self.on_cmd, self.port = get_state, on_cmd, port
        self.key = secrets.token_urlsafe(6)
        self.httpd = None

    @property
    def url(self):
        return f"http://{lan_ip()}:{self.port}/?k={self.key}"

    def start(self):
        if self.httpd:
            return True
        remote = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, body, ctype):
                b = body.encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(b)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                u = urllib.parse.urlparse(self.path)
                q = urllib.parse.parse_qs(u.query)
                if q.get("k", [""])[0] != remote.key:
                    return self._send(403, "Falscher Link – scanne den QR-Code in CleanVC neu.", "text/plain; charset=utf-8")
                if u.path == "/":
                    return self._send(200, PAGE, "text/html; charset=utf-8")
                if u.path == "/api/state":
                    return self._send(200, json.dumps(remote.get_state()), "application/json")
                if u.path == "/api/cmd":
                    remote.on_cmd(q.get("c", [""])[0], q.get("v", [None])[0])
                    return self._send(200, "ok", "text/plain")
                self._send(404, "nicht gefunden", "text/plain")

        for port in (self.port, self.port + 1, self.port + 2):
            try:
                self.httpd = ThreadingHTTPServer(("0.0.0.0", port), H)
                self.port = port
                break
            except OSError:
                self.httpd = None
        if not self.httpd:
            return False
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        return True

    def stop(self):
        if self.httpd:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            except Exception:
                pass
        self.httpd = None


def qr_image(text, size=220):
    """QR-Code als PIL-Bild (installiert 'qrcode' bei Bedarf)."""
    try:
        import qrcode
    except ImportError:
        import subprocess
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "qrcode"],
                       creationflags=0x08000000 if os.name == "nt" else 0, capture_output=True)
        import importlib
        importlib.invalidate_caches()
        import qrcode
    img = qrcode.make(text, border=2).convert("RGB")
    return img.resize((size, size))
