"""CleanVC Extras: Handy-Fernbedienung, Spotify-Import, Sound-Pack, Autostart."""
import os
import re
import sys
import json
import logging
import time
import socket
import secrets
import threading
import urllib.request
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

_log = logging.getLogger("cleanvc.extras")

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
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#121212"><meta name="apple-mobile-web-app-capable" content="yes">
<title>CleanVC</title><style>
:root{--bg:#121212;--panel:#1a1a1a;--card:#242424;--fg:#f2f2f2;--mut:#a0a0a0;--acc:#1db954;--acc2:#1db954}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent;margin:0}
body{font-family:-apple-system,system-ui,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--fg);padding-bottom:40px}
.hero{position:relative;padding:calc(18px + env(safe-area-inset-top)) 18px 20px;overflow:hidden}
.bgblur{position:absolute;inset:-40px;background-size:cover;background-position:center;filter:blur(50px);opacity:.25;transition:background-image .4s}
.hero:after{content:"";position:absolute;inset:0;background:linear-gradient(180deg,rgba(13,15,23,.15),var(--bg) 92%)}
.hero>*{position:relative;z-index:1}
.top{display:flex;align-items:center;gap:10px;margin-bottom:18px}
.logo{width:34px;height:34px;border-radius:50%;background:var(--acc);color:#000;display:grid;place-items:center;font-weight:800}
.top b{font-size:18px}.top small{margin-left:auto;color:var(--mut);font-size:12px;display:flex;align-items:center;gap:6px}
.dot{width:8px;height:8px;border-radius:50%;background:#2fd27a;box-shadow:0 0 8px #2fd27a}
.np{display:flex;flex-direction:column;align-items:center;text-align:center}
.cover{width:min(62vw,250px);aspect-ratio:1;border-radius:14px;background:var(--card);box-shadow:0 18px 50px rgba(0,0,0,.55);background-size:cover;background-position:center;display:grid;place-items:center;font-size:64px}
.title{font-size:20px;font-weight:800;margin-top:18px;line-height:1.25;padding:0 10px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.sub{color:var(--mut);font-size:13px;margin-top:4px}
.prog{width:100%;margin-top:18px}.bar{height:6px;border-radius:6px;background:rgba(255,255,255,.12);overflow:hidden}
.bar i{display:block;height:100%;width:0;background:var(--fg);border-radius:6px;transition:width .9s linear}
.times{display:flex;justify-content:space-between;color:var(--mut);font-size:11px;margin-top:6px}
.ctl{display:flex;align-items:center;justify-content:center;gap:22px;margin-top:10px}
.ib{background:none;border:0;color:var(--fg);padding:8px;border-radius:50%;display:grid;place-items:center}
.ib svg{width:30px;height:30px;fill:currentColor}.ib.sm svg{width:22px;height:22px}.ib.on{color:var(--acc2)}
.play{width:70px;height:70px;border-radius:50%;border:0;background:var(--fg);display:grid;place-items:center}
.play svg{width:32px;height:32px;fill:#000}
button:active{transform:scale(.93)}
.vol{display:flex;align-items:center;gap:12px;margin:18px 2px 0}.vol svg{width:20px;height:20px;fill:var(--mut)}
input[type=range]{-webkit-appearance:none;flex:1;height:6px;border-radius:6px;background:rgba(255,255,255,.12)}
input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:22px;height:22px;border-radius:50%;background:#fff;box-shadow:0 2px 8px rgba(0,0,0,.5)}
.vol span{color:var(--mut);font-size:12px;width:40px;text-align:right}
.chips{display:flex;gap:8px;margin-top:16px}.chip{flex:1;border:0;border-radius:14px;background:var(--card);color:var(--fg);padding:12px 6px;font-size:13px;font-weight:600;display:flex;align-items:center;justify-content:center;gap:6px}
.chip.on{background:var(--acc);color:#000}.chip.off{background:#3a1c25;color:#ff8a9a}
.tabs{display:flex;margin:6px 16px 10px;background:var(--panel);border-radius:16px;padding:4px}
.tabs button{flex:1;border:0;background:none;color:var(--mut);padding:11px;border-radius:12px;font-size:14px;font-weight:700}
.tabs .on{background:var(--card);color:var(--fg)}
.list{padding:0 12px}.song{display:flex;align-items:center;gap:12px;width:100%;border:0;background:none;color:var(--fg);padding:8px;border-radius:14px;text-align:left}
.song:active,.song.cur{background:var(--panel)}.th{width:46px;height:46px;border-radius:10px;flex:none;background-size:cover;background-position:center;display:grid;place-items:center;font-weight:800;color:#fff}
.sn{flex:1;min-width:0}.sn b{display:block;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sn small{color:var(--mut);font-size:11px}.song.cur b{color:var(--acc2)}
.eq{display:flex;gap:2px;align-items:flex-end;height:16px}.eq i{width:3px;background:var(--acc2);border-radius:2px;animation:eq .8s infinite ease-in-out}
.eq i:nth-child(2){animation-delay:.2s}.eq i:nth-child(3){animation-delay:.4s}@keyframes eq{0%,100%{height:4px}50%{height:16px}}
.grid{display:grid;grid-template-columns:repeat(2,1fr);gap:10px;padding:0 16px}
.tile{border:0;border-radius:14px;min-height:86px;color:#fff;font-weight:700;font-size:14px;padding:12px;text-align:left;display:flex;flex-direction:column;justify-content:space-between;box-shadow:0 6px 18px rgba(0,0,0,.35)}
.tile svg{width:22px;height:22px;fill:#fff;opacity:.9}
.empty{color:var(--mut);text-align:center;padding:40px 20px;font-size:14px;line-height:1.5}
.err{position:fixed;left:16px;right:16px;bottom:20px;background:#3a1c25;color:#ffb3bf;padding:12px;border-radius:14px;text-align:center;display:none;z-index:9}
</style></head><body>
<div class="hero"><div class="bgblur" id="bgb"></div>
<div class="top"><div class="logo">♪</div><b>CleanVC</b><small><span class="dot"></span><span id="gm">verbunden</span></small></div>
<div class="np"><div class="cover" id="cov">♪</div><div class="title" id="tt">Nichts ausgewählt</div><div class="sub" id="sub">Tippe unten auf einen Song</div>
<div class="prog"><div class="bar"><i id="pb"></i></div><div class="times"><span id="t1">0:00</span><span id="t2">0:00</span></div></div>
<div class="ctl"><button class="ib sm" id="shuf" onclick="c('shuffle')"><svg viewBox="0 0 24 24"><path d="M10.6 9.2 5.4 4 4 5.4l5.2 5.2 1.4-1.4zM14.5 4l2 2L4 18.6 5.4 20 18 7.5l2 2V4h-5.5zm.3 9.4-1.4 1.4 3.1 3.1-2 2.1H20v-5.5l-2 2-3.2-3.1z"/></svg></button>
<button class="ib" onclick="c('prev')"><svg viewBox="0 0 24 24"><path d="M6 6h2v12H6zm3.5 6 8.5 6V6z"/></svg></button>
<button class="play" onclick="c('play')"><svg id="pi" viewBox="0 0 24 24"><path d="M8 5v14l11-7z"/></svg></button>
<button class="ib" onclick="c('next')"><svg viewBox="0 0 24 24"><path d="M6 18l8.5-6L6 6v12zM16 6v12h2V6h-2z"/></svg></button>
<button class="ib sm" id="loop" onclick="c('loop')"><svg viewBox="0 0 24 24"><path d="M7 7h10v3l4-4-4-4v3H5v6h2V7zm10 10H7v-3l-4 4 4 4v-3h12v-6h-2v4z"/></svg></button></div></div>
<div class="vol"><svg viewBox="0 0 24 24"><path d="M3 9v6h4l5 5V4L7 9H3zm13.5 3A4.5 4.5 0 0 0 14 8v8a4.5 4.5 0 0 0 2.5-4z"/></svg>
<input id="vol" type="range" min="0" max="200" oninput="vl.textContent=this.value+'%'" onchange="c('vol',this.value)"><span id="vl">100%</span></div>
<div class="chips"><button class="chip" id="mic" onclick="c('mic')">🎙 Mikro</button><button class="chip" onclick="c('stopsfx')">⏹ Sounds stoppen</button></div></div>
<div class="tabs"><button id="t_s" class="on" onclick="tab(1)">Songs</button><button id="t_b" onclick="tab(2)">Soundboard</button></div>
<div id="songs" class="list"></div><div id="sounds" class="grid" style="display:none"></div><div class="err" id="err">⚠ Keine Verbindung zum PC – ist CleanVC offen?</div>
<script>
const K=new URLSearchParams(location.search).get('k');let S=null;const $=id=>document.getElementById(id);
const COLS=['#e8505b','#f9a826','#14b8a6','#3b82f6','#8b5cf6','#ec4899','#22c55e','#f97316','#06b6d4'];
const col=s=>COLS[[...s].reduce((a,ch)=>a+ch.charCodeAt(0),0)%COLS.length];
const fmt=s=>{s=Math.max(0,Math.floor(s));return Math.floor(s/60)+':'+String(s%60).padStart(2,'0')};
function c(a,v){fetch('/api/cmd?k='+K+'&c='+a+(v!==undefined?'&v='+encodeURIComponent(v):'')).then(()=>setTimeout(load,200))}
function tab(n){$('songs').style.display=n==1?'':'none';$('sounds').style.display=n==2?'':'none';$('t_s').className=n==1?'on':'';$('t_b').className=n==2?'on':''}
function esc(s){return s.replace(/[&<>"]/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[m]))}
const PLAY='<path d="M8 5v14l11-7z"/>',PAUSE='<path d="M6 5h4v14H6zm8 0h4v14h-4z"/>';
function load(){fetch('/api/state?k='+K).then(r=>r.json()).then(d=>{$('err').style.display='none';if(!d.songs)return;$('gm').textContent=d.game||'verbunden';
$('tt').textContent=d.title||'Nichts ausgewählt';$('sub').textContent=d.title?(d.view||'Alle Songs'):'Tippe unten auf einen Song';
$('pi').innerHTML=d.playing?PAUSE:PLAY;$('pb').style.width=(d.len?100*d.pos/d.len:0)+'%';$('t1').textContent=fmt(d.pos);$('t2').textContent=fmt(d.len);
$('shuf').classList.toggle('on',d.shuffle);$('loop').classList.toggle('on',d.loop);
const m=$('mic');m.className='chip '+(d.mic?'on':'off');m.textContent=d.mic?'🎙 Mikro an':'🔇 Mikro aus';
const v=$('vol');if(document.activeElement!==v){v.value=d.vol;$('vl').textContent=d.vol+'%'}
const cu=d.cur>=0?'/api/cover?k='+K+'&i='+d.cur+'&s='+d.sig:'';
if(cu!==load.cu){load.cu=cu;$('cov').style.backgroundImage=cu?'url('+cu+')':'';$('cov').textContent=cu?'':'♪';$('bgb').style.backgroundImage=cu?'url('+cu+')':''}
if(d.sig!==load.sig||d.cur!==load.cur||d.playing!==load.pl){load.sig=d.sig;load.cur=d.cur;load.pl=d.playing;
$('songs').innerHTML=d.songs.length?d.songs.map((s,i)=>'<button class="song'+(i==d.cur?' cur':'')+'" onclick="c(\'song\','+i+')"><div class="th" style="background-color:'+col(s.n)+';background-image:url(/api/cover?k='+K+'&i='+i+'&s='+d.sig+')"></div><div class="sn"><b>'+esc(s.n)+'</b><small>'+(s.locked?'🔒 gesperrt (nicht jugendfrei)':(s.d||''))+'</small></div>'+(i==d.cur&&d.playing?'<div class="eq"><i></i><i></i><i></i></div>':'')+'</button>').join(''):'<div class="empty">Noch keine Songs.<br>Lade am PC welche über YouTube.</div>';
$('sounds').innerHTML=d.sounds.length?d.sounds.map((s,i)=>'<button class="tile" style="background:'+col(s)+'" onclick="c(\'sound\','+i+')"><svg viewBox="0 0 24 24"><path d="M3 9v6h4l5 5V4L7 9H3zm13.5 3A4.5 4.5 0 0 0 14 8v8a4.5 4.5 0 0 0 2.5-4z"/></svg>'+esc(s)+'</button>').join(''):'<div class="empty" style="grid-column:1/-1">Noch keine Sounds im Soundboard.</div>'}
}).catch(()=>{$('err').style.display='block'})}
load();setInterval(load,1000);
</script></body></html>"""


class Remote:
    """Kleiner Webserver im WLAN. Befehle gehen ueber on_cmd(cmd, wert) an die App (thread-sicher per Queue)."""

    def __init__(self, get_state, on_cmd, port=8765, get_cover=None):
        self.get_state, self.on_cmd, self.port, self.get_cover = get_state, on_cmd, port, get_cover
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
                if u.path == "/api/cover":
                    f = remote.get_cover(q.get("i", ["-1"])[0]) if remote.get_cover else None
                    if f and os.path.exists(f):
                        with open(f, "rb") as fh:
                            b = fh.read()
                        self.send_response(200)
                        self.send_header("Content-Type", "image/jpeg")
                        self.send_header("Content-Length", str(len(b)))
                        self.send_header("Cache-Control", "max-age=3600")
                        self.end_headers()
                        self.wfile.write(b)
                        return
                    return self._send(404, "", "text/plain")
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
                _log.debug("ignoriert", exc_info=True)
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


# ───────────────────────── Spiel-Erkennung ─────────────────────────
GAMES = {
    "robloxplayerbeta.exe": "Roblox", "robloxstudiobeta.exe": "Roblox Studio",
    "fortniteclient-win64-shipping.exe": "Fortnite", "javaw.exe": "Minecraft", "minecraft.windows.exe": "Minecraft",
    "valorant-win64-shipping.exe": "Valorant", "cs2.exe": "Counter-Strike 2", "gta5.exe": "GTA V",
    "gta5_enhanced.exe": "GTA V", "rocketleague.exe": "Rocket League", "among us.exe": "Among Us",
    "r5apex.exe": "Apex Legends", "r5apex_dx12.exe": "Apex Legends", "overwatch.exe": "Overwatch 2",
    "leagueoflegends.exe": "League of Legends", "league of legends.exe": "League of Legends",
    "fallguys_client_game.exe": "Fall Guys", "eldenring.exe": "Elden Ring", "rainbowsix.exe": "Rainbow Six Siege",
    "cod.exe": "Call of Duty", "cod24-cod.exe": "Call of Duty", "rustclient.exe": "Rust", "deadbydaylight-win64-shipping.exe":
    "Dead by Daylight", "genshinimpact.exe": "Genshin Impact", "zenlesszonezero.exe": "Zenless Zone Zero",
    "starrail.exe": "Honkai: Star Rail", "palworld-win64-shipping.exe": "Palworld", "terraria.exe": "Terraria",
    "stardew valley.exe": "Stardew Valley", "fifa.exe": "EA FC", "fc25.exe": "EA FC 25", "fc26.exe": "EA FC 26",
    "marvel-win64-shipping.exe": "Marvel Rivals", "repo.exe": "R.E.P.O.", "lethal company.exe": "Lethal Company",
}
_place_names = {}


def _roblox_place():
    """Liest aus den neuesten Roblox-Logdateien, in welchem Spiel (Place-ID) man gerade ist."""
    d = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Roblox", "logs")
    try:
        logs = sorted((os.path.join(d, f) for f in os.listdir(d) if f.endswith(".log")), key=os.path.getmtime)
    except Exception:
        return None
    for f in reversed(logs[-3:]):
        try:
            with open(f, "rb") as fh:
                fh.seek(max(0, os.path.getsize(f) - 3_000_000))
                txt = fh.read().decode("utf-8", "ignore")
        except Exception:
            continue
        ids = re.findall(r"(?:place\s+|placeid[=:]\s*|placeId=)(\d{5,})", txt, re.I)
        if ids:
            return ids[-1]
    return None


def _roblox_game_name(place_id):
    if place_id in _place_names:
        return _place_names[place_id]
    name = None
    try:
        h = {"User-Agent": "CleanVC"}
        with urllib.request.urlopen(urllib.request.Request(
                f"https://apis.roblox.com/universes/v1/places/{place_id}/universe", headers=h), timeout=8) as r:
            uid = json.load(r).get("universeId")
        if uid:
            with urllib.request.urlopen(urllib.request.Request(
                    f"https://games.roblox.com/v1/games?universeIds={uid}", headers=h), timeout=8) as r:
                data = json.load(r).get("data") or []
            if data:
                name = data[0].get("name")
    except Exception:
        _log.debug("ignoriert", exc_info=True)
    _place_names[place_id] = name
    return name


def detect_game():
    """Rueckgabe: dict(game, detail, exe) oder None, wenn kein bekanntes Spiel laeuft."""
    try:
        import psutil
    except ImportError:
        return None
    found = None
    for p in psutil.process_iter(["name"]):
        n = (p.info.get("name") or "").lower()
        if n in GAMES:
            if n == "javaw.exe":            # nur Minecraft, nicht jedes Java-Programm
                try:
                    if "minecraft" not in " ".join(p.cmdline()).lower():
                        continue
                except Exception:
                    continue
            found = (GAMES[n], n)
            if n == "robloxplayerbeta.exe":
                break
    if not found:
        return None
    game, exe = found
    detail = None
    if exe == "robloxplayerbeta.exe":
        pid = _roblox_place()
        if pid:
            detail = _roblox_game_name(pid) or f"Place {pid}"
    return dict(game=game, detail=detail, exe=exe)


# ───────────────────────── Discord-Status (Rich Presence) ─────────────────────────
class DiscordStatus:
    """Zeigt in Discord „Spielt CleanVC“ mit aktuellem Song. Braucht eine Discord-App-ID."""

    def __init__(self):
        self.rpc = None
        self.app_id = None
        self.error = ""
        self._last = None

    def _connect(self, app_id):
        try:
            from pypresence import Presence
        except ImportError:
            import subprocess
            subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "pypresence"],
                           creationflags=0x08000000 if os.name == "nt" else 0, capture_output=True)
            import importlib
            importlib.invalidate_caches()
            from pypresence import Presence
        self.rpc = Presence(str(app_id))
        self.rpc.connect()
        self.app_id = app_id

    def update(self, app_id, details, state, start=None, playing=True):
        """Wird ca. alle 15 s aus einem Hintergrund-Thread aufgerufen."""
        try:
            if not app_id:
                return self.clear()
            if self.rpc is None or self.app_id != app_id:
                self.clear()
                self._connect(app_id)
            key = (details, state, start, playing)
            if key == self._last:
                return True
            kw = dict(details=(details or "CleanVC")[:120], state=(state or "")[:120],
                      large_image="logo", large_text="CleanVC – saubere Musik für Roblox & Discord",
                      buttons=[{"label": "CleanVC holen", "url": "https://github.com/muf2n/cleanvc"}])
            if start and playing:
                kw["start"] = int(start)
            self.rpc.update(**kw)
            self._last = key
            self.error = ""
            return True
        except Exception as e:
            self.error = str(e)[:120]
            self.rpc = None
            self._last = None
            return False

    def clear(self):
        try:
            if self.rpc:
                self.rpc.clear()
                self.rpc.close()
        except Exception:
            _log.debug("ignoriert", exc_info=True)
        self.rpc = None
        self._last = None
        return True


# ───────────────────────── Links von Musik-Diensten auflösen ─────────────────────────
# Spotify, Apple Music, Deezer, Tidal, Amazon Music sind kopiergeschuetzt -> nur den Namen holen
# und den Song dann ueber YouTube laden. SoundCloud, TikTok, Bandcamp, YouTube (Music) usw. laedt yt-dlp direkt.
META_SITES = ("open.spotify.com", "spotify.link", "music.apple.com", "deezer.com", "deezer.page.link", "dzr.page.link",
              "tidal.com", "music.amazon.", "amazon.de/music", "amazon.com/music")


def is_meta_link(text):
    t = text.strip().lower()
    return t.startswith("http") and any(s in t for s in META_SITES)


def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120",
                                               "Accept-Language": "de,en;q=0.8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.geturl(), r.read().decode("utf-8", "replace")


def _og(html, prop):
    m = re.search(r'<meta[^>]+property="%s"[^>]+content="([^"]*)"' % re.escape(prop), html) or \
        re.search(r'<meta[^>]+content="([^"]*)"[^>]+property="%s"' % re.escape(prop), html)
    import html as _h
    return _h.unescape(m.group(1)).strip() if m else ""


def resolve_music_link(url):
    """Rueckgabe: (name, ["Kuenstler - Titel", ...]). Ein einzelner Song -> Liste mit 1 Eintrag."""
    url = url.strip()
    low = url.lower()
    if "spotify" in low:
        if "spotify.link" in low:                      # Kurzlink -> echte Adresse
            url, _ = _get(url)
        return spotify_tracks(url)
    if "deezer" in low or "dzr.page.link" in low:
        if "page.link" in low:
            url, _ = _get(url)
        m = re.search(r"deezer\.com/(?:\w{2}/)?(track|album|playlist)/(\d+)", url)
        if not m:
            raise ValueError("Deezer-Link nicht erkannt")
        kind, did = m.groups()
        if kind == "track":
            _, js = _get(f"https://api.deezer.com/track/{did}")
            d = json.loads(js)
            return d.get("title", "Deezer"), [f"{d.get('artist', {}).get('name', '')} - {d.get('title', '')}".strip(" -")]
        _, js = _get(f"https://api.deezer.com/{kind}/{did}")
        d = json.loads(js)
        name = d.get("title") or "Deezer"
        _, js = _get(f"https://api.deezer.com/{kind}/{did}/tracks?limit=500")
        tr = json.loads(js).get("data") or []
        return name[:40], [f"{t.get('artist', {}).get('name', '')} - {t.get('title', '')}".strip(" -") for t in tr]
    # Apple Music, Tidal, Amazon: Seite lesen
    _, html = _get(url)
    tracks, name = [], ""
    for blk in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html, re.S):
        try:
            d = json.loads(blk)
        except Exception:
            continue
        for item in (d if isinstance(d, list) else [d]):
            if not isinstance(item, dict):
                continue
            name = name or item.get("name", "")
            artist = item.get("byArtist")
            if isinstance(artist, list):
                artist = artist[0] if artist else {}
            a_name = artist.get("name", "") if isinstance(artist, dict) else ""
            for t in item.get("tracks") or item.get("track") or []:
                if isinstance(t, dict) and t.get("name"):
                    ta = t.get("byArtist") or {}
                    if isinstance(ta, list):
                        ta = ta[0] if ta else {}
                    tracks.append(f"{ta.get('name', a_name)} - {t['name']}".strip(" -"))
            if item.get("@type") in ("MusicRecording", "Song") and item.get("name") and not tracks:
                tracks.append(f"{a_name} - {item['name']}".strip(" -"))
    if not tracks:
        t = _og(html, "og:title") or re.sub(r"<.*?>", "", (re.search(r"<title>(.*?)</title>", html, re.S) or [None, ""])[1])
        t = re.sub(r"\s*[\-–|]\s*(Apple Music|TIDAL|Amazon Music).*$", "", t)
        t = re.sub(r"\s+(bei|on|auf)\s+(Apple Music|TIDAL|Amazon Music)\s*$", "", t, flags=re.I)
        t = re.sub(r"^(.*?)\s+(von|by)\s+(.*)$", r"\3 - \1", t)          # "Song von Künstler" -> "Künstler - Song"
        if t.strip():
            tracks = [t.strip()]
            name = name or t.strip()
    if not tracks:
        raise RuntimeError("Konnte keinen Song aus dem Link lesen.")
    seen, out = set(), []
    for t in tracks:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return (name or "Import")[:40], out


# ═══════════════════ Songwünsche + Join-Sound über einen eigenen Discord-Bot ═══════════════════
class WishBot:
    """Eigener Discord-Bot: Freunde schreiben  !wunsch <Song oder Link>  -> CleanVC laedt ihn in die Warteschlange.
    !np zeigt den aktuellen Song. Ausserdem: meldet, wenn jemand in deinen Sprachkanal kommt (Join-Sound)."""

    def __init__(self, on_wish, on_join, now_playing):
        self.on_wish, self.on_join, self.now_playing = on_wish, on_join, now_playing
        self.client = self.loop = self.thread = None
        self.status = "aus"
        self.owner = ""          # dein Discord-Name (fuer den Join-Sound)
        self._cool = {}

    @property
    def running(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self, token):
        if self.running or not token:
            return
        self.status = "verbindet …"
        self.thread = threading.Thread(target=self._run, args=(token.strip(),), daemon=True)
        self.thread.start()

    def _run(self, token):
        import asyncio, importlib, time as _t
        try:
            import discord
        except ImportError:
            try:
                import core
                self.status = "installiert discord.py (einmalig) …"
                core._pip("discord.py")
                importlib.invalidate_caches()
                import discord
            except Exception:
                self.status = "Fehler: discord.py konnte nicht installiert werden"
                return
        intents = discord.Intents.default()
        intents.message_content = True
        intents.voice_states = True
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        client = discord.Client(intents=intents)
        self.client = client
        bot = self

        @client.event
        async def on_ready():
            bot.status = f"verbunden als {client.user.name}"

        @client.event
        async def on_message(msg):
            if msg.author.bot:
                return
            t = msg.content.strip()
            low = t.lower()
            for pre in ("!wunsch ", "!song ", "!play "):
                if low.startswith(pre):
                    q = t[len(pre):].strip()
                    if not q:
                        return
                    now = _t.time()
                    if now - bot._cool.get(msg.author.id, 0) < 15:
                        await msg.reply("⏳ Kurz warten – max. ein Wunsch alle 15 Sekunden.")
                        return
                    bot._cool[msg.author.id] = now
                    await msg.reply(f"🎵 Wird geladen: **{q[:80]}**")
                    bot.on_wish(q, msg.author.display_name, msg.channel.id)
                    return
            if low in ("!np", "!song", "!jetzt"):
                await msg.reply("🎧 Läuft gerade: **" + (bot.now_playing() or "nichts") + "**")
            elif low in ("!hilfe", "!cleanvc"):
                await msg.reply("**CleanVC** 🎵\n`!wunsch <Song oder Link>` – Song wünschen\n`!np` – was läuft gerade?")

        @client.event
        async def on_voice_state_update(member, before, after):
            ch = after.channel
            if member.bot or ch is None or (before.channel is not None and before.channel.id == ch.id):
                return
            own = (bot.owner or "").strip().lower()
            if not own or own in (member.name.lower(), member.display_name.lower()):
                return
            if any(own in (m.name.lower(), m.display_name.lower()) for m in ch.members):
                bot.on_join(member.display_name)

        try:
            self.loop.run_until_complete(client.start(token))
        except discord.LoginFailure:
            self.status = "Fehler: Bot-Token ist falsch"
        except discord.PrivilegedIntentsRequired:
            self.status = "Fehler: „Message Content Intent“ im Developer Portal einschalten"
        except Exception as e:
            if self.status != "aus":
                self.status = f"Fehler: {str(e)[:80]}"
        finally:
            self.client = None

    def send(self, channel_id, text):
        c, loop = self.client, self.loop
        if not c or not loop:
            return

        async def go():
            ch = c.get_channel(channel_id) or await c.fetch_channel(channel_id)
            await ch.send(text)
        try:
            import asyncio
            asyncio.run_coroutine_threadsafe(go(), loop)
        except Exception:
            _log.debug("ignoriert", exc_info=True)

    def stop(self):
        self.status = "aus"
        c, loop = self.client, self.loop
        if c and loop:
            try:
                import asyncio
                asyncio.run_coroutine_threadsafe(c.close(), loop)
            except Exception:
                _log.debug("ignoriert", exc_info=True)
        self.thread = None
