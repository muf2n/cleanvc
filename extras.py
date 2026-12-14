"""CleanVC Extras: Handy-Fernbedienung, Spotify-Import, Sound-Pack, Autostart."""
import math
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
try:
    import i18n               # 🌐 Deutsch / English
except Exception:
    i18n = None


def tr(text):
    return i18n.tr(text) if i18n else text


def cur_lang():
    return i18n.LANG if i18n else "de"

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
<meta name="referrer" content="no-referrer">
<title>CleanVC</title><style>
:root{--bg:#121212;--panel:#1a1a1a;--card:#242424;--fg:#f2f2f2;--mut:#a0a0a0;--acc:#1db954;--red:#ff6b81}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent;margin:0}
body{font-family:-apple-system,system-ui,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--fg);padding-bottom:40px;overflow-x:hidden}
button{font-family:inherit;cursor:pointer}button:disabled{opacity:.35}
.hero{position:relative;padding:calc(18px + env(safe-area-inset-top)) 18px 16px;overflow:hidden}
.bgblur{position:absolute;inset:-40px;background-size:cover;background-position:center;filter:blur(50px);opacity:.25}
.hero:after{content:"";position:absolute;inset:0;background:linear-gradient(180deg,rgba(18,18,18,.15),var(--bg) 92%)}
.hero>*{position:relative;z-index:1}
.top{display:flex;align-items:center;gap:10px;margin-bottom:16px}
.logo{width:34px;height:34px;border-radius:50%;background:var(--acc);color:#000;display:grid;place-items:center;font-weight:800}
.top b{font-size:18px}.top small{margin-left:auto;color:var(--mut);font-size:12px;display:flex;align-items:center;gap:6px;min-width:0}
.top small span:last-child{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:150px}
.dot{width:8px;height:8px;border-radius:50%;background:var(--acc);box-shadow:0 0 8px var(--acc);flex:none}
.np{display:flex;flex-direction:column;align-items:center;text-align:center}
.cover{width:min(52vw,220px);aspect-ratio:1;border-radius:14px;background:var(--card);box-shadow:0 18px 50px rgba(0,0,0,.55);background-size:cover;background-position:center;display:grid;place-items:center;font-size:56px}
.title{font-size:19px;font-weight:800;margin-top:16px;line-height:1.25;padding:0 6px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.sub{color:var(--mut);font-size:13px;margin-top:4px}
.prog{width:100%;margin-top:14px}.bar{height:6px;border-radius:6px;background:rgba(255,255,255,.12);overflow:hidden}
.bar i{display:block;height:100%;width:0;background:var(--fg);border-radius:6px;transition:width .9s linear}
.times{display:flex;justify-content:space-between;color:var(--mut);font-size:11px;margin-top:6px}
.ctl{display:flex;align-items:center;justify-content:center;gap:14px;margin-top:8px}
.ib{background:none;border:0;color:var(--fg);width:52px;height:52px;border-radius:50%;display:grid;place-items:center}
.ib svg{width:30px;height:30px;fill:currentColor}.ib.sm svg{width:22px;height:22px}.ib.on{color:var(--acc)}
.play{width:68px;height:68px;border-radius:50%;border:0;background:var(--fg);display:grid;place-items:center}
.play svg{width:32px;height:32px;fill:#000}
button:active{transform:scale(.95)}
.vol{display:flex;align-items:center;gap:10px;margin:12px 2px 0}.vol svg{width:20px;height:20px;fill:var(--mut);flex:none}
.vol span{color:var(--mut);font-size:12px;width:42px;text-align:right;flex:none}
input[type=range]{-webkit-appearance:none;appearance:none;flex:1;min-width:0;height:44px;background:transparent;margin:0}
input[type=range]::-webkit-slider-runnable-track{height:6px;border-radius:6px;background:rgba(255,255,255,.14)}
input[type=range]::-moz-range-track{height:6px;border-radius:6px;background:rgba(255,255,255,.14)}
input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:26px;height:26px;margin-top:-10px;border-radius:50%;background:#fff;box-shadow:0 2px 8px rgba(0,0,0,.5)}
input[type=range]::-moz-range-thumb{width:26px;height:26px;border:0;border-radius:50%;background:#fff}
input[type=range]:disabled{opacity:.35}
.chips{display:flex;gap:8px;margin-top:12px}.chip{flex:1;min-height:48px;border:0;border-radius:14px;background:var(--card);color:var(--fg);padding:10px 6px;font-size:14px;font-weight:700;display:flex;align-items:center;justify-content:center;gap:6px}
.chip.on{background:var(--acc);color:#000}.chip.off{background:#3a1c25;color:var(--red)}
.tabs{display:flex;margin:6px 12px 12px;background:var(--panel);border-radius:16px;padding:4px;position:sticky;top:0;z-index:5}
.tabs button{flex:1;min-width:0;min-height:44px;border:0;background:none;color:var(--mut);padding:8px 2px;border-radius:12px;font-size:13px;font-weight:700;white-space:nowrap}
.tabs .on{background:var(--card);color:var(--fg)}
.pane{display:none}.pane.show{display:block}
.list{padding:0 10px}.song{display:flex;align-items:center;gap:12px;width:100%;min-height:56px;border:0;background:none;color:var(--fg);padding:6px 8px;border-radius:14px;text-align:left}
.song:active,.song.cur{background:var(--panel)}.th{width:46px;height:46px;border-radius:10px;flex:none;background-size:cover;background-position:center;display:grid;place-items:center;font-weight:800;color:#fff;font-size:20px}
.sn{flex:1;min-width:0}.sn b{display:block;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sn small{color:var(--mut);font-size:11px}.song.cur b{color:var(--acc)}
.eq{display:flex;gap:2px;align-items:flex-end;height:16px}.eq i{width:3px;background:var(--acc);border-radius:2px;animation:eq .8s infinite ease-in-out}
.eq i:nth-child(2){animation-delay:.2s}.eq i:nth-child(3){animation-delay:.4s}@keyframes eq{0%,100%{height:4px}50%{height:16px}}
.bchips{display:flex;gap:8px;overflow-x:auto;padding:0 12px 10px;scrollbar-width:none}
.bchips button{flex:none;min-height:44px;border:0;border-radius:22px;background:var(--card);color:var(--fg);padding:0 16px;font-size:14px;font-weight:600}
.bchips button.on{background:var(--acc);color:#000}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;padding:0 12px}
.tile{border:0;border-radius:14px;min-height:76px;color:#fff;font-weight:700;font-size:14px;padding:12px;text-align:left;display:flex;flex-direction:column;justify-content:space-between;gap:6px;box-shadow:0 6px 18px rgba(0,0,0,.35);overflow:hidden;word-break:break-word}
.tile svg{width:22px;height:22px;fill:#fff;opacity:.9}
.big{display:block;width:calc(100% - 24px);margin:12px;min-height:52px;border:0;border-radius:14px;background:#3a1c25;color:var(--red);font-size:15px;font-weight:800}
.mx{background:var(--panel);border-radius:16px;margin:0 12px 10px;padding:10px 12px 4px}
.mxh{display:flex;justify-content:space-between;align-items:center;font-size:14px}.mxh span{color:var(--mut);font-size:13px}
.mxr{display:flex;align-items:center;gap:10px}
.mb{flex:none;width:48px;height:44px;border:0;border-radius:12px;background:var(--card);color:var(--fg);font-size:18px}
.mb.on{background:#3a1c25;color:var(--red)}
.hint{color:var(--mut);font-size:12px;line-height:1.45;padding:0 16px 10px}.hint.g{color:#f9a826}
.lock{display:none;margin:0 12px 10px;padding:10px 12px;border-radius:12px;background:var(--panel);color:var(--mut);font-size:13px}
.nope .lock{display:block}
.empty{color:var(--mut);text-align:center;padding:36px 20px;font-size:14px;line-height:1.5}
.err,.toast{position:fixed;left:16px;right:16px;bottom:20px;padding:12px;border-radius:14px;text-align:center;display:none;z-index:9}
.err{background:#3a1c25;color:#ffb3bf}.toast{background:#2a2a2a;color:var(--fg)}
#gate{position:fixed;inset:0;background:var(--bg);display:none;flex-direction:column;align-items:center;justify-content:center;gap:16px;padding:30px;text-align:center;z-index:20}
#gate .logo{width:64px;height:64px;font-size:30px}#gate p{color:var(--mut);line-height:1.5;font-size:15px}
</style></head><body>
<div id="gate"><div class="logo">♪</div><b>CleanVC Fernbedienung</b><p id="gatemsg">Verbinde …</p></div>
<div class="hero"><div class="bgblur" id="bgb"></div>
<div class="top"><div class="logo">♪</div><b>CleanVC</b><small><span class="dot"></span><span id="gm">verbunden</span></small></div>
<div class="np"><div class="cover" id="cov">♪</div><div class="title" id="tt">Nichts ausgewählt</div><div class="sub" id="sub">Tippe unten auf einen Song</div>
<div class="prog"><div class="bar"><i id="pb"></i></div><div class="times"><span id="t1">0:00</span><span id="t2">0:00</span></div></div>
<div class="ctl"><button class="ib sm m" id="shuf" aria-label="Zufall" onclick="c('shuffle')"><svg viewBox="0 0 24 24"><path d="M10.6 9.2 5.4 4 4 5.4l5.2 5.2 1.4-1.4zM14.5 4l2 2L4 18.6 5.4 20 18 7.5l2 2V4h-5.5zm.3 9.4-1.4 1.4 3.1 3.1-2 2.1H20v-5.5l-2 2-3.2-3.1z"/></svg></button>
<button class="ib m" aria-label="Zurück" onclick="c('prev')"><svg viewBox="0 0 24 24"><path d="M6 6h2v12H6zm3.5 6 8.5 6V6z"/></svg></button>
<button class="play m" aria-label="Play/Pause" onclick="c('play')"><svg id="pi" viewBox="0 0 24 24"><path d="M8 5v14l11-7z"/></svg></button>
<button class="ib m" aria-label="Weiter" onclick="c('next')"><svg viewBox="0 0 24 24"><path d="M6 18l8.5-6L6 6v12zM16 6v12h2V6h-2z"/></svg></button>
<button class="ib sm m" id="loop" aria-label="Wiederholen" onclick="c('loop')"><svg viewBox="0 0 24 24"><path d="M7 7h10v3l4-4-4-4v3H5v6h2V7zm10 10H7v-3l-4 4 4 4v-3h12v-6h-2v4z"/></svg></button></div></div>
<div class="vol"><svg viewBox="0 0 24 24"><path d="M3 9v6h4l5 5V4L7 9H3zm13.5 3A4.5 4.5 0 0 0 14 8v8a4.5 4.5 0 0 0 2.5-4z"/></svg>
<input id="vol" class="v" type="range" min="0" max="200" oninput="vl.textContent=this.value+'%'" onchange="c('vol',this.value)"><span id="vl">100%</span></div>
<div class="chips"><button class="chip" id="mic" onclick="c('mic')">🎙 Mikro</button><button class="chip s" onclick="c('stopsfx')">⏹ Sounds stoppen</button></div></div>
<div class="tabs"><button data-t="1" class="on" onclick="tab(1)">Songs</button><button data-t="2" onclick="tab(2)">Playlists</button><button data-t="3" onclick="tab(3)">Sounds</button><button data-t="4" onclick="tab(4)">Mischpult</button></div>
<div class="pane show" id="p1"><div class="lock">🔒 Musik steuern ist für dieses Handy aus. Am PC unter Extras → Handy-Fernbedienung freigeben.</div><div id="songs" class="list"></div></div>
<div class="pane" id="p2"><div class="lock">🔒 Musik steuern ist für dieses Handy aus.</div><div class="hint">Tippe auf eine Playlist, um zu wechseln.</div><div id="pls" class="list"></div></div>
<div class="pane" id="p3"><div class="lock">🔒 Soundboard ist für dieses Handy aus.</div><div id="boards" class="bchips"></div><div id="sounds" class="grid"></div><button class="big s" onclick="c('stopsfx')">⏹ Alle stoppen</button></div>
<div class="pane" id="p4"><div class="lock">🔒 Lautstärke ändern ist für dieses Handy aus.</div><div class="hint g" id="guard" style="display:none"></div><div id="mix"></div>
<div class="hint">Der rote Knopf schaltet einen Kanal stumm. Mikro ganz aus: oben „Mikro“ antippen.</div></div>
<div class="err" id="err">⚠ Keine Verbindung zum PC – ist CleanVC offen?</div><div class="toast" id="toast"></div>
<script>
let LANG=document.documentElement.lang||'de';const EN=/*EN*/{};
const L=s=>(LANG=='en'&&EN[s])||s;
function xl(){const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;while(n=w.nextNode()){const p=n.parentNode;if(!p||p.closest('#songs,#pls,#sounds,#boards,#mix,#tt,#sub,#gm,#vl,#t1,#t2,script,style'))continue;if(n._o===undefined)n._o=n.nodeValue;const t=n._o.trim();if(t)n.nodeValue=n._o.replace(t,L(t))}
 document.querySelectorAll('[aria-label]').forEach(b=>{if(b._o===undefined)b._o=b.getAttribute('aria-label');b.setAttribute('aria-label',L(b._o))})}
xl();
const Q=new URLSearchParams(location.search);let K=Q.get('k'),T=localStorage.getItem('cvt')||'',S=null,DEAD=false,BUSY=false;
if(K)history.replaceState(null,'',location.pathname);
const $=id=>document.getElementById(id);
const COLS=['#e8505b','#f9a826','#14b8a6','#3b82f6','#8b5cf6','#ec4899','#22c55e','#f97316','#06b6d4'];
const col=s=>COLS[[...s].reduce((a,ch)=>a+ch.charCodeAt(0),0)%COLS.length];
const fmt=s=>{s=Math.max(0,Math.floor(s||0));return Math.floor(s/60)+':'+String(s%60).padStart(2,'0')};
const esc=s=>String(s).replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
const ue=s=>encodeURIComponent(String(s==null?'':s)).replace(/[!'()*]/g,c=>'%'+c.charCodeAt(0).toString(16).toUpperCase());
const num=x=>{x=Number(x);return isFinite(x)?x:0};
const key=s=>String(s).replace(/[^a-z0-9_]/gi,'');
const cov=i=>'/api/cover?t='+ue(T)+'&i='+num(i)+'&s='+ue(S&&S.sig);
const api=p=>fetch(p,{headers:{'X-CleanVC-Token':T},cache:'no-store'});
function toast(t){const e=$('toast');e.textContent=t;e.style.display='block';clearTimeout(toast.h);toast.h=setTimeout(()=>e.style.display='none',2200)}
function gone(m){DEAD=true;$('gatemsg').textContent=m;$('gate').style.display='flex'}
function pair(){return fetch('/api/pair?k='+encodeURIComponent(K),{cache:'no-store'}).then(r=>{if(!r.ok)throw r.status;return r.json()}).then(d=>{T=d.t;K=null;localStorage.setItem('cvt',T)})}
function lost(){T='';localStorage.removeItem('cvt');if(!K)gone(L('Dieses Handy wurde in CleanVC getrennt. Scanne den QR-Code am PC neu.'))}
function c(a,v){if(DEAD)return;api('/api/cmd?c='+ue(a)+(v!==undefined?'&v='+encodeURIComponent(v):'')).then(r=>{if(r.status==403)toast(L('🔒 Dafür hat dieses Handy keine Erlaubnis'));else if(r.status==401)lost();setTimeout(load,200)}).catch(()=>{$('err').style.display='block'})}
function tab(n){for(let i=1;i<5;i++)$('p'+i).classList.toggle('show',i==n);document.querySelectorAll('.tabs button').forEach(b=>b.classList.toggle('on',b.dataset.t==n))}
function pl(i){c('playlist',i<0?'':S.playlists[i].n);tab(1)}
function bd(i){c('board',S.boards[i])}
function mx(k,v){c('mix',k+':'+v)}
const PLAY='<path d="M8 5v14l11-7z"/>',PAUSE='<path d="M6 5h4v14H6zm8 0h4v14h-4z"/>';
const SPK='<svg viewBox="0 0 24 24"><path d="M3 9v6h4l5 5V4L7 9H3zm13.5 3A4.5 4.5 0 0 0 14 8v8a4.5 4.5 0 0 0 2.5-4z"/></svg>';
function load(){if(DEAD||BUSY)return;
 if(!T){if(!K)return gone(L('Scanne den QR-Code in CleanVC (Extras → Handy-Fernbedienung) mit der Handy-Kamera.'));
  BUSY=true;pair().then(()=>{BUSY=false;load()}).catch(e=>{BUSY=false;gone(L(e==429?'Zu viele Versuche – warte eine Minute und scanne dann neu.':e==409?'Zu viele Geräte verbunden. Trenne zuerst eins in CleanVC.':'Dieser QR-Code ist nicht mehr gültig. Zeig in CleanVC den neuen QR-Code und scanne ihn.'))});return}
 api('/api/state').then(r=>{if(r.status==401){lost();throw 0}return r.json()}).then(render).catch(e=>{if(e!==0)$('err').style.display='block'})}
function render(d){$('err').style.display='none';if(!d.songs)return;S=d;const P=d.perms||{};
 if(d.lang&&d.lang!==LANG){LANG=d.lang;document.documentElement.lang=LANG;xl();render.k1=render.k2=render.k3=render.k4=null}
 $('gm').textContent=d.game||L(d.dev||'')||L('verbunden');
 $('tt').textContent=d.title||L('Nichts ausgewählt');$('sub').textContent=d.title?L(d.view||'Alle Songs'):L('Tippe unten auf einen Song');
 $('pi').innerHTML=d.playing?PAUSE:PLAY;$('pb').style.width=(d.len?100*d.pos/d.len:0)+'%';$('t1').textContent=fmt(d.pos);$('t2').textContent=fmt(d.len);
 $('shuf').classList.toggle('on',d.shuffle);$('loop').classList.toggle('on',d.loop);
 const m=$('mic');m.className='chip '+(d.mic?'on':'off');m.textContent=L(d.mic?'🎙 Mikro an':'🔇 Mikro stumm');m.disabled=!P.mic;
 document.querySelectorAll('.m').forEach(b=>b.disabled=!P.music);document.querySelectorAll('.s').forEach(b=>b.disabled=!P.sfx);
 $('p1').classList.toggle('nope',!P.music);$('p2').classList.toggle('nope',!P.music);$('p3').classList.toggle('nope',!P.sfx);$('p4').classList.toggle('nope',!P.vol);
 const v=$('vol');v.disabled=!P.vol;if(d.guard)v.max=d.guard;else v.max=200;if(document.activeElement!==v){v.value=d.vol;$('vl').textContent=d.vol+'%'}
 const cu=d.cur>=0?cov(d.cur):'';
 if(cu!==render.cu){render.cu=cu;$('cov').style.backgroundImage=cu?'url("'+cu+'")':'';$('cov').textContent=cu?'':'♪';$('bgb').style.backgroundImage=cu?'url("'+cu+'")':''}
 const k1=[d.sig,d.cur,d.playing,P.music].join('|');
 if(k1!==render.k1){render.k1=k1;
  $('songs').innerHTML=d.songs.length?d.songs.map((s,i)=>'<button class="song'+(i==d.cur?' cur':'')+'" '+(P.music?'':'disabled ')+'onclick="c(\'song\','+i+')"><div class="th" style="background-color:'+col(s.n)+';background-image:url(&quot;'+cov(i)+'&quot;)"></div><div class="sn"><b>'+esc(s.n)+'</b><small>'+(s.locked?L('🔒 gesperrt (nicht jugendfrei)'):esc(s.d||''))+'</small></div>'+(i==d.cur&&d.playing?'<div class="eq"><i></i><i></i><i></i></div>':'')+'</button>').join(''):'<div class="empty">'+L('Noch keine Songs.')+'<br>'+L('Lade am PC welche über YouTube.')+'</div>'}
 const k2=JSON.stringify([d.playlists,d.view,P.music]);
 if(k2!==render.k2){render.k2=k2;const dis=P.music?'':'disabled ';
  $('pls').innerHTML='<button class="song'+(d.view?'':' cur')+'" '+dis+'onclick="pl(-1)"><div class="th" style="background:#1db954">♪</div><div class="sn"><b>'+L('Alle Songs')+'</b><small>'+num(d.total)+' Songs</small></div></button>'+
  (d.playlists||[]).map((p,i)=>'<button class="song'+(p.n==d.view?' cur':'')+'" '+dis+'onclick="pl('+i+')"><div class="th" style="background:'+col(p.n)+'">≡</div><div class="sn"><b>'+esc(p.n)+'</b><small>'+num(p.c)+' Songs</small></div></button>').join('')}
 const k3=JSON.stringify([d.boards,d.board,d.sounds,P.sfx]);
 if(k3!==render.k3){render.k3=k3;const dis=P.sfx?'':'disabled ';
  $('boards').innerHTML=(d.boards||[]).length>1?d.boards.map((b0,i)=>{const b=L(b0);return '<button '+dis+'class="'+(b0==d.board?'on':'')+'" onclick="bd('+i+')">'+esc(b)+'</button>'}).join(''):'';
  $('sounds').innerHTML=(d.sounds||[]).length?d.sounds.map(s=>'<button '+dis+'class="tile" style="background:'+col(s.n)+'" onclick="c(\'sound\','+num(s.i)+')">'+SPK+esc(s.n)+'</button>').join(''):'<div class="empty" style="grid-column:1/-1">'+L('Keine Sounds in diesem Board.')+'</div>'}
 const g=$('guard');g.style.display=d.guard?'block':'none';if(d.guard)g.textContent=L('🛡 Roblox-Schutz an: Musik höchstens {} %').replace('{}',num(d.guard));
 const k4=JSON.stringify([(d.mix||[]).map(x=>[x.k,x.n,x.max]),P.vol,d.guard]);
 if(k4!==render.k4){render.k4=k4;const dis=P.vol?'':'disabled ';
  $('mix').innerHTML=(d.mix||[]).map(x=>(x=Object.assign({},x,{k:key(x.k)}),x)).map(x=>'<div class="mx"><div class="mxh"><b>'+esc(x.n)+'</b><span id="mv_'+x.k+'"></span></div><div class="mxr"><input '+dis+'type="range" id="mr_'+x.k+'" min="0" max="'+num(x.k=='music'&&d.guard?d.guard:x.max)+'" oninput="$(\'mv_'+x.k+'\').textContent=this.value+\'%\'" onchange="mx(\''+x.k+'\',this.value)"><button '+dis+'class="mb" id="mm_'+x.k+'" aria-label="'+L('stumm')+'" onclick="c(\'mute\',\''+x.k+'\')">🔇</button></div></div>').join('')}
 (d.mix||[]).forEach(x=>{x=Object.assign({},x,{k:key(x.k)});const r=$('mr_'+x.k);if(!r)return;if(document.activeElement!==r){r.value=x.v;$('mv_'+x.k).textContent=x.mute?L('stumm'):x.v+'%'}$('mm_'+x.k).classList.toggle('on',!!x.mute)})}
load();setInterval(load,1000);
</script></body></html>"""

_PAGE_CACHE = {}
PAGE_DATA_TEXTS = ("Alle", "♥ Favoriten", "🕘 Zuletzt gespielt", "Dieser PC", "Handy", "Gerät")


def page_html(lang=None):
    """Handy-Seite in der aktuellen Sprache: <html lang> + Woerterbuch (nur Texte, die auf der Seite vorkommen)."""
    lang = lang or cur_lang()
    if lang not in _PAGE_CACHE:
        en = {}
        if i18n:
            for k, v in i18n.table().items():
                if v != k and len(k) > 1 and (k in PAGE or k in PAGE_DATA_TEXTS) and "{" not in k[:1]:
                    en[k] = v
        js = json.dumps(en, ensure_ascii=True, sort_keys=True).replace("</", "<\\/")
        _PAGE_CACHE[lang] = PAGE.replace('<html lang="de">', f'<html lang="{lang}">', 1).replace("/*EN*/{}", js, 1)
    return _PAGE_CACHE[lang]


# Rechte pro Handy
PERMS = ("music", "vol", "mic", "sfx")
PERM_LABELS = {"music": "Musik", "vol": "Lautstärke", "mic": "Mikro", "sfx": "Soundboard"}
CMD_PERM = {"play": "music", "next": "music", "prev": "music", "shuffle": "music", "loop": "music",
            "song": "music", "playlist": "music", "vol": "vol", "mix": "vol", "mute": "vol",
            "mic": "mic", "sound": "sfx", "stopsfx": "sfx", "board": "sfx"}
MIX_KEYS = ("music", "mic", "sfx", "app", "dc")


def ua_short(ua):
    """User-Agent -> kurzer Name wie 'iPhone · Safari'."""
    u = ua or ""
    dev = ("iPhone" if "iPhone" in u else "iPad" if "iPad" in u else "Android" if "Android" in u else
           "Windows" if "Windows" in u else "Mac" if "Macintosh" in u else "Linux" if "Linux" in u else "Gerät")
    br = ("Edge" if "Edg" in u else "Samsung" if "SamsungBrowser" in u else "Opera" if "OPR/" in u else
          "Firefox" if ("Firefox" in u or "FxiOS" in u) else "Chrome" if ("Chrome" in u or "CriOS" in u) else
          "Safari" if "Safari" in u else "Browser")
    return f"{dev} · {br}"


def _fin(x):
    """Zahl aus der Config -> endliche float >= 0 (inf/nan/Muell -> 0)."""
    try:
        x = float(x or 0)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return x if math.isfinite(x) and x >= 0 else 0.0


def _hash(tok):
    import hashlib
    return hashlib.sha256(tok.encode("utf-8")).hexdigest()


class Remote:
    """Kleiner Webserver im WLAN. Befehle gehen ueber on_cmd(cmd, wert) an die App (thread-sicher per Queue).

    Sicherheit: Der Schluessel aus dem QR-Code dient nur zum Koppeln. Jedes Handy bekommt dabei ein eigenes
    Geraete-Token (gespeichert wird nur dessen Hash) mit eigenen Rechten. Nur vom PC selbst (127.0.0.1, z. B.
    Stream Deck) darf der Schluessel direkt Befehle schicken."""

    MAX_DEVICES = 10
    LOCK_FAILS = 10          # so viele falsche Schluessel pro Minute -> 60 s Sperre

    def __init__(self, get_state, on_cmd, port=8765, get_cover=None, on_devices=None, host="0.0.0.0"):
        self.get_state, self.on_cmd, self.port, self.get_cover = get_state, on_cmd, port, get_cover
        self.on_devices, self.host = on_devices, host
        self.key = self.new_key()
        self.httpd = None
        self.devices = {}            # hash -> dict(id, name, ua, added, seen, perms)
        self._lock = threading.Lock()
        self._fails = {}             # Client-IP -> [Zeitpunkte falscher Schluessel]

    @staticmethod
    def new_key():
        return secrets.token_urlsafe(9)

    @property
    def url(self):
        return f"http://{lan_ip()}:{self.port}/?k={self.key}"

    # ── Geraete ──
    def load_devices(self, lst):
        out = {}
        for d in (lst if isinstance(lst, (list, tuple)) else []):
            try:
                if not isinstance(d, dict):
                    continue
                h = str(d["h"])
                if len(h) != 64:
                    continue
                perms = {p: bool((d.get("perms") or {}).get(p, True)) for p in PERMS}
                out[h] = dict(id=h[:12], name=str(d.get("name") or "Handy")[:40], ua=str(d.get("ua") or "")[:200],
                              added=_fin(d.get("added")), seen=_fin(d.get("seen")), perms=perms)
            except Exception:
                continue
        with self._lock:
            self.devices = out

    def export_devices(self):
        with self._lock:
            return [dict(h=h, id=d["id"], name=d["name"], ua=d["ua"], added=d["added"], seen=d["seen"],
                         perms=dict(d["perms"])) for h, d in sorted(self.devices.items(), key=lambda x: -x[1]["added"])]

    def _notify(self, msg=None):
        if self.on_devices:
            try:
                self.on_devices(msg)
            except Exception:
                _log.debug("ignoriert", exc_info=True)

    LOOPBACK = ("127.0.0.1", "::1", "::ffff:127.0.0.1")

    @classmethod
    def is_loopback(cls, ip):
        return str(ip or "") in cls.LOOPBACK

    def _locked(self, ip=""):
        """Sperre pro Client-IP. Der PC selbst (127.0.0.1/::1, z. B. Stream Deck) wird nie gesperrt."""
        if self.is_loopback(ip):
            return False
        now = time.time()
        if not isinstance(self._fails, dict):
            self._fails = {}
        for k in list(self._fails):
            lst = [t for t in self._fails[k] if now - t < 60]
            if lst:
                self._fails[k] = lst
            else:
                del self._fails[k]
        return len(self._fails.get(str(ip or ""), ())) >= self.LOCK_FAILS

    def check_key(self, key, ip=""):
        import hmac
        with self._lock:
            if self._locked(ip):
                return None
            ok = bool(key) and hmac.compare_digest(str(key).encode("utf-8"), str(self.key).encode("utf-8"))
            if not ok and not self.is_loopback(ip):
                ip = str(ip or "")
                if ip in self._fails or len(self._fails) < 1000:       # Speicher begrenzen
                    self._fails.setdefault(ip, []).append(time.time())
            return ok

    def pair(self, key, ua="", ip=""):
        """Neues Handy koppeln. Rueckgabe: (http_code, token_oder_meldung)."""
        ok = self.check_key(key, ip)
        if ok is None:
            return 429, "Zu viele Versuche"
        if not ok:
            return 403, "Falscher Schlüssel"
        tok = secrets.token_urlsafe(24)
        h = _hash(tok)
        now = time.time()
        with self._lock:
            if len(self.devices) >= self.MAX_DEVICES:
                return 409, "Zu viele Geräte"
            base = ua_short(ua)
            names = {d["name"] for d in self.devices.values()}
            name, n = base, 2
            while name in names:
                name, n = f"{base} {n}", n + 1
            self.devices[h] = dict(id=h[:12], name=name, ua=str(ua)[:200], added=now, seen=now,
                                   perms={p: True for p in PERMS})
        self._notify(f"📱 Neues Handy verbunden: {name}")
        return 200, tok

    def device_for(self, token, touch=True):
        if not token:
            return None
        h = _hash(str(token))
        with self._lock:
            d = self.devices.get(h)
            if d and touch:
                d["seen"] = time.time()
            return dict(d, perms=dict(d["perms"])) if d else None

    def revoke(self, dev_id):
        with self._lock:
            hs = [h for h, d in self.devices.items() if d["id"] == dev_id]
            for h in hs:
                name = self.devices.pop(h)["name"]
        if hs:
            self._notify(f"🔌 Getrennt: {name}")
        return bool(hs)

    def revoke_all(self):
        """Alle Handys trennen und neuen Schluessel erzeugen (alte QR-Codes/Links gehen nicht mehr)."""
        with self._lock:
            self.devices = {}
            self.key = self.new_key()
            self._fails = {}
        self._notify("🔌 Alle Handys getrennt – neuer QR-Schlüssel erstellt")
        return self.key

    def set_perm(self, dev_id, perm, on):
        if perm not in PERMS:
            return False
        with self._lock:
            hit = [d for d in self.devices.values() if d["id"] == dev_id]
            for d in hit:
                d["perms"][perm] = bool(on)
        if hit:
            self._notify(None)
        return bool(hit)

    # ── Anfragen ──
    def handle(self, path, token="", ua="", ip=""):
        """Reine Logik einer GET-Anfrage. Rueckgabe: (code, body(bytes|str), content_type, cache)."""
        u = urllib.parse.urlparse(path)
        q = urllib.parse.parse_qs(u.query, keep_blank_values=True)
        arg = lambda n, d="": q.get(n, [d])[0]
        txt = "text/plain; charset=utf-8"
        js = "application/json"
        if u.path == "/":
            return 200, page_html(), "text/html; charset=utf-8", False
        if u.path == "/api/pair":
            code, res = self.pair(arg("k"), ua, ip)
            if code != 200:
                return code, json.dumps({"error": res}), js, False
            return 200, json.dumps({"t": res}), js, False
        token = token or arg("t")
        dev = self.device_for(token)
        if dev is None and self.is_loopback(ip) and arg("k"):
            ok = self.check_key(arg("k"), ip)          # nur vom PC selbst (Stream Deck): Schluessel = alle Rechte
            if ok is None:
                return 429, "Zu viele Versuche", txt, False
            if ok:
                dev = dict(id="pc", name="Dieser PC", perms={p: True for p in PERMS})
        if dev is None:
            return 401, json.dumps({"error": "Nicht gekoppelt – QR-Code neu scannen."}), js, False
        if u.path == "/api/state":
            st = dict(self.get_state() or {})
            st["perms"], st["dev"] = dev["perms"], dev["name"]
            return 200, json.dumps(st), js, False
        if u.path == "/api/cover":
            f = self.get_cover(arg("i", "-1")) if self.get_cover else None
            if f and os.path.exists(f):
                with open(f, "rb") as fh:
                    return 200, fh.read(), "image/jpeg", True
            return 404, "", txt, False
        if u.path == "/api/cmd":
            c, v = arg("c"), q.get("v", [None])[0]
            need = CMD_PERM.get(c)
            if need is None:
                return 400, json.dumps({"error": "Unbekannter Befehl"}), js, False
            if not dev["perms"].get(need):
                return 403, json.dumps({"error": f"Keine Erlaubnis: {PERM_LABELS[need]}"}), js, False
            if v is not None:
                v = str(v)[:120]
            self.on_cmd(c, v)
            return 200, "ok", txt, False
        return 404, "nicht gefunden", txt, False

    def start(self):
        if self.httpd:
            return True
        remote = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                try:
                    code, body, ctype, cache = remote.handle(self.path, self.headers.get("X-CleanVC-Token", ""),
                                                             self.headers.get("User-Agent", ""), self.client_address[0])
                except Exception:
                    _log.debug("Fernbedienung-Fehler", exc_info=True)
                    code, body, ctype, cache = 500, "Fehler", "text/plain", False
                b = body.encode("utf-8") if isinstance(body, str) else body
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(b)))
                self.send_header("Cache-Control", "private, max-age=3600" if cache else "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                self.end_headers()
                self.wfile.write(b)

        for port in (self.port, self.port + 1, self.port + 2) if self.port else (0,):
            try:
                self.httpd = ThreadingHTTPServer((self.host, port), H)
                self.port = self.httpd.server_address[1]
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


# ───────────── Fernbedienung: Verbindung zur App (laeuft im Tk-Haupt-Thread) ─────────────
def make_remote(app):
    """Remote-Objekt der App anlegen (ohne zu starten). Geraete + Schluessel kommen aus app.cfg."""
    if getattr(app, "remote", None) is not None:
        return app.remote
    state = {"v": {}}
    r = Remote(lambda: state["v"], lambda c, v: app.hotq.put(("remote", (c, v))), get_cover=app._remote_cover,
               on_devices=lambda msg: app.hotq.put(("remote", ("_devices", msg))))
    key = app.cfg.get("remote_key")
    if valid_remote_key(key):
        r.key = key
    app.cfg["remote_key"] = r.key                   # kaputter/zu kurzer Schluessel -> neu erzeugt
    devs = app.cfg.get("remote_devices")
    if not isinstance(devs, list):
        devs = []
        app.cfg["remote_devices"] = []
    try:
        r.load_devices(devs)
    except Exception:
        _log.debug("Geraeteliste kaputt – ignoriert", exc_info=True)
    app.remote = r
    app._remote_cache = state                       # erst nach Erfolg setzen
    return r


REMOTE_KEY_MIN = 8


def valid_remote_key(key):
    """Nur ein Text mit Mindestlaenge ist ein gueltiger Schluessel aus der Config."""
    return isinstance(key, str) and len(key.strip()) >= REMOTE_KEY_MIN and key == key.strip()


def remote_cfg_devices(app):
    r = getattr(app, "remote", None)
    if r is not None:
        return r.export_devices()
    devs = app.cfg.get("remote_devices")
    return devs if isinstance(devs, list) else []


def _song_name(p):
    return os.path.splitext(os.path.basename(p))[0]


def remote_extra_state(app):
    """Zusatz fuer /api/state: Mischpult, Soundboard (aktives Board), Playlists."""
    import core
    mute = getattr(app.engine, "mute", {}) or {}
    mix = [dict(k=k, n=n, v=int(round(var.get())), max=int(mx), mute=bool(mute.get(k)))
           for k, n, var, mx, _cb in app._mixer_channels() if k in MIX_KEYS]
    board = getattr(app, "sb_board", core.ALL_BOARD)
    boards = [core.ALL_BOARD] + list(getattr(app, "sound_boards", {}) or {})
    idx = core.board_indices(app.sounds, getattr(app, "sound_boards", {}), board)
    sounds = [dict(n=app.sounds[i]["name"][:30], i=i) for i in idx]
    pls = [dict(n=n, c=len(l)) for n, l in app.playlists.items()]
    for x in mix:
        x["n"] = tr(x["n"])
    return dict(lang=cur_lang(), mix=mix, guard=app.RBX_MAX_VOL if app._guard_on() else 0, boards=boards,
                board=board if board in boards else core.ALL_BOARD, sounds=sounds, playlists=pls,
                view=app.view or "", total=len(app.playlist))


def set_mix(app, key, val):
    """Lautstaerke eines Mischpult-Kanals setzen. Roblox-Schutz begrenzt die Musik. Rueckgabe: neuer Wert."""
    for k, _n, var, mx, cb in app._mixer_channels():
        if k == key:
            val = max(0.0, min(float(mx), float(val)))
            if k == "music" and app._guard_on():
                val = min(val, float(app.RBX_MAX_VOL))
            var.set(val)
            cb(val)
            return val
    return None


def remote_handle(app, rc, v):
    """Befehl vom Handy (oder Stream Deck) ausfuehren – nur im Tk-Haupt-Thread aufrufen."""
    if rc == "_devices":
        app.cfg["remote_devices"] = remote_cfg_devices(app)
        app._save()
        if v:
            app.status_txt.set(v)
        remote_devices_refresh(app)
        return
    try:
        if rc == "play":
            app.play_pause()
        elif rc == "next":
            app.next_track(False)
        elif rc == "prev":
            app.prev_track()
        elif rc == "mic":
            app.mic_on.set(not app.mic_on.get())
            app.engine.mic_on = app.mic_on.get()
        elif rc == "shuffle":
            app._toggle_shuffle()
        elif rc == "loop":
            app._toggle_loop()
        elif rc == "stopsfx":
            app.engine.sfx.stop()
        elif rc == "vol" and v is not None:
            set_mix(app, "music", v)
        elif rc == "mix" and v and ":" in v:
            k, val = v.split(":", 1)
            set_mix(app, k, val)
        elif rc == "mute" and v in MIX_KEYS:
            app._mixer_mute(v)
        elif rc == "song" and v is not None:
            vis = app._remote_vis()
            i = int(v)
            if 0 <= i < len(vis):
                app.play_from_view(vis[i])
        elif rc == "sound" and v is not None:
            app.play_sound(int(v))
        elif rc == "board" and v is not None:
            app.set_board(v)
        elif rc == "playlist" and v is not None:
            if not v or v in app.playlists:
                app.set_view(v or None)
        else:
            return
    except (ValueError, TypeError):
        return
    except Exception:
        _log.debug("Fernbedienung-Befehl %s fehlgeschlagen", rc, exc_info=True)
    if getattr(app, "_remote_cache", None) is not None:
        try:
            app._remote_cache["v"] = app._remote_state()       # Handy sieht die Aenderung sofort
        except Exception:
            _log.debug("ignoriert", exc_info=True)


def _ago(t):
    if not t:
        return "nie"
    s = max(0, time.time() - t)
    if s < 60:
        return "gerade eben"
    if s < 3600:
        return f"vor {int(s // 60)} Min."
    if s < 86400:
        return f"vor {int(s // 3600)} Std."
    return time.strftime("am %d.%m.", time.localtime(t))


def remote_devices_ui(app, box):
    """Liste "Verbundene Geraete" in der Fernbedienungs-Karte (Extras)."""
    import tkinter as tk
    fr = tk.Frame(box, bg=app.T["panel"])
    fr.pack(fill="x", padx=18, pady=(0, 14))
    app._rdev_frame = fr
    remote_devices_refresh(app)


def remote_devices_refresh(app):
    import tkinter as tk
    fr = getattr(app, "_rdev_frame", None)
    if fr is None or not fr.winfo_exists():
        return
    if getattr(app, "_rdev_after", None):
        try:
            app.after_cancel(app._rdev_after)
        except Exception:
            pass
    app._rdev_after = app.after(20000, lambda: remote_devices_refresh(app))
    for w in fr.winfo_children():
        w.destroy()
    T = app.T
    r = make_remote(app)
    devs = r.export_devices()
    tk.Frame(fr, bg=T.get("border", T["card"]), height=1).pack(fill="x", pady=(0, 10))
    app.lbl(fr, f"Verbundene Geräte ({len(devs)})", 10, bold=True, bg=T["panel"]).pack(anchor="w")
    app.lbl(fr, "Jedes Handy bekommt beim ersten Scannen einen eigenen Zugang. Mit den Schaltern legst du fest, "
                "was es darf.", 8, muted=True, bg=T["panel"], wraplength=640, justify="left").pack(anchor="w", pady=(2, 6))
    if not devs:
        app.lbl(fr, "Noch kein Handy verbunden.", 9, muted=True, bg=T["panel"]).pack(anchor="w", pady=(0, 6))
    for d in devs:
        card = tk.Frame(fr, bg=T["card"])
        card.pack(fill="x", pady=4)
        top = tk.Frame(card, bg=T["card"])
        top.pack(fill="x", padx=12, pady=(8, 2))
        app.btn(top, "Trennen", lambda i=d["id"]: r.revoke(i), small=True).pack(side="right")
        app.lbl(top, "📱 " + d["name"], 10, bold=True, bg=T["card"]).pack(anchor="w")
        added = time.strftime("%d.%m.%Y", time.localtime(d["added"])) if d["added"] else "?"
        app.lbl(top, f"Zuletzt gesehen: {_ago(d['seen'])}  ·  verbunden seit {added}", 8, muted=True,
                bg=T["card"]).pack(anchor="w")
        pr = tk.Frame(card, bg=T["card"])
        pr.pack(fill="x", padx=12, pady=(6, 10))
        for p in PERMS:
            var = tk.BooleanVar(master=fr, value=d["perms"].get(p, True))
            app.switch(pr, var, lambda p=p, var=var, i=d["id"]: r.set_perm(i, p, var.get())).pack(side="left")
            app.lbl(pr, PERM_LABELS[p], 9, bg=T["card"]).pack(side="left", padx=(6, 16))
    app.btn(fr, "⛔ Alle trennen + neuen Schlüssel", lambda: remote_reset_all(app), small=True).pack(anchor="w", pady=(8, 0))


def remote_reset_all(app):
    from tkinter import messagebox
    if not messagebox.askyesno("CleanVC", "Alle Handys trennen und einen neuen QR-Schlüssel erstellen?\n\n"
                                          "Alte QR-Codes und kopierte Links gehen dann nicht mehr – auch "
                                          "Stream-Deck-Links musst du neu kopieren."):
        return
    r = make_remote(app)
    app.cfg["remote_key"] = r.revoke_all()
    app.cfg["remote_devices"] = []
    app._save()
    try:
        app._refresh_remote_ui()
    except Exception:
        _log.debug("ignoriert", exc_info=True)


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
DEFAULT_WISH_MSG = "🎵 Wird geladen: {song}"
DEFAULT_NP_MSG = "▶ Läuft jetzt: {song} (Wunsch von {wer})"
WISH_DEFAULTS = dict(skip="owner", role="", max=3, msg_wish=DEFAULT_WISH_MSG, msg_np=DEFAULT_NP_MSG)
WISH_COOLDOWN = 15


def clean_wish_cfg(d):
    """Bot-Einstellungen pruefen (cfg "wish_cfg")."""
    d = d if isinstance(d, dict) else {}
    out = dict(WISH_DEFAULTS)
    out["skip"] = "all" if d.get("skip") == "all" else "owner"
    oid, oname = d.get("owner_id"), d.get("owner_name")
    if isinstance(oid, int) and not isinstance(oid, bool) and oid > 0 and isinstance(oname, str) and oname:
        out["owner_id"], out["owner_name"] = oid, norm_discord_name(oname)[:60]   # gemerkte Besitzer-ID
    out["role"] = str(d.get("role") or "").strip().lstrip("@")[:60]
    try:
        m = float(d.get("max", 3))
        out["max"] = max(1, min(20, int(m))) if math.isfinite(m) else 3
    except (TypeError, ValueError, OverflowError):
        out["max"] = 3
    for k in ("msg_wish", "msg_np"):
        t = str(d.get(k) or "").strip()
        out[k] = t[:200] if t else WISH_DEFAULTS[k]
    return out


def bot_text(tpl, song="", wer=""):
    """Eigenen Bot-Text fuellen: {song} und {wer}. Bewusst kein str.format (sicher bei beliebigem Text)."""
    t = (tpl or "").strip() or DEFAULT_WISH_MSG
    out = t.replace("{song}", f"**{song}**").replace("{wer}", wer or "?")
    return out[:400]


BOT_COMMANDS = {"!wunsch": "wish", "!song": "wish", "!play": "wish", "!np": "np", "!jetzt": "np",
                "!skip": "skip", "!next": "skip", "!queue": "queue", "!q": "queue", "!warteschlange": "queue",
                "!hilfe": "help", "!help": "help", "!cleanvc": "help"}


def parse_bot_command(text):
    """'!wunsch Song' -> ('wish', 'Song'). '!song' ohne Text = !np. Unbekannt -> None."""
    t = (text or "").strip()
    if not t.startswith("!"):
        return None
    head, _, rest = t.partition(" ")
    cmd = BOT_COMMANDS.get(head.lower())
    rest = rest.strip()
    if cmd is None:
        return None
    if cmd == "wish":
        if not rest:
            return ("np", "") if head.lower() == "!song" else ("help", "")
        return "wish", rest
    return cmd, rest


def skip_votes_needed(listeners):
    """Stimmen fuer !skip (Nicht-Besitzer): 2 oder die Haelfte der Leute im Sprachkanal (das Groessere).
    Nie weniger als 2 – sonst koennte jemand allein im Kanal mit einer Stimme skippen."""
    try:
        n = int(listeners or 0)
    except (TypeError, ValueError, OverflowError):
        n = 0
    return max(2, (n + 1) // 2)


def norm_discord_name(name):
    """Discord-Benutzername vergleichbar machen: ohne Leerzeichen/@, klein."""
    return str(name or "").strip().lstrip("@").strip().lower()


def owner_match(user, me, owner_id=None):
    """Ist dieser Discord-Nutzer der Besitzer?  Nur der eindeutige Benutzername (user.name) zaehlt –
    NIE der Anzeigename/Nickname, den jeder frei setzen kann. Ist die User-ID schon bekannt, nur noch per ID."""
    if user is None:
        return False
    if owner_id:
        return getattr(user, "id", None) == owner_id
    me = norm_discord_name(me)
    return bool(me) and norm_discord_name(getattr(user, "name", "")) == me


def wish_block_reason(cfg, roles, is_owner, in_queue):
    """None = Wunsch erlaubt, sonst Text fuer die Antwort."""
    if is_owner:
        return None
    role = (cfg.get("role") or "").strip().lower()
    if role and role not in [str(r).strip().lower() for r in (roles or [])]:
        return f"🚫 Nur Leute mit der Rolle **{cfg.get('role')}** dürfen sich Songs wünschen."
    mx = int(cfg.get("max") or 3)
    if in_queue >= mx:
        return (f"⏳ Du hast schon {in_queue} Wunsch in der Warteschlange – warte, bis er gespielt wurde."
                if mx == 1 else
                f"⏳ Du hast schon {in_queue} Wünsche in der Warteschlange (max. {mx}) – warte, bis einer gespielt wurde.")
    return None


class BotBrain:
    """Die ganze Befehls-Logik des Wunsch-Bots – ohne Discord, damit sie testbar ist.
    handle(text, ctx) -> Antworttext oder None. ctx: uid, who, channel, roles, owner(bool), listeners(int)."""

    PENDING_MAX_AGE = 300

    def __init__(self, on_wish, on_skip, now_playing, clock=time.time):
        self.on_wish, self.on_skip, self.now_playing, self.clock = on_wish, on_skip, now_playing, clock
        self.settings = dict(WISH_DEFAULTS)
        self.me = ""                    # Discord-Name des PC-Besitzers
        self.queue = []                 # [(titel, uid|None, wer)] – setzt die App regelmaessig
        self._pending = {}              # wunsch_id -> (uid, zeit): wird noch geladen
        self._cool = {}
        self._votes, self._vote_song = set(), None
        self._wid = 0
        self._lock = threading.Lock()

    def done(self, wid):
        """Wunsch fertig geladen (oder fehlgeschlagen) -> uid des Wuenschenden."""
        with self._lock:
            v = self._pending.pop(int(wid), None)
        return v[0] if v else None

    def in_queue(self, uid):
        now = self.clock()
        with self._lock:
            for k in [k for k, (_, t) in self._pending.items() if now - t > self.PENDING_MAX_AGE]:
                self._pending.pop(k, None)
            pend = sum(1 for u, _ in self._pending.values() if u == uid)
        return pend + sum(1 for x in list(self.queue) if x[1] == uid)

    def help_text(self):
        s = self.settings
        lines = ["**CleanVC** 🎵", "`!wunsch <Song oder Link>` – Song wünschen", "`!np` – was läuft gerade?",
                 "`!queue` – die nächsten 5 Songs"]
        if s.get("skip") == "all":
            lines.append(f"`!skip` – Song überspringen (Abstimmung: {skip_votes_needed(0)} Stimmen "
                         "oder die Hälfte im Sprachkanal)")
        else:
            lines.append("`!skip` – Song überspringen (nur " + (self.me or "der DJ") + ")")
        extra = [f"max. {s.get('max', 3)} Wünsche pro Person"]
        if s.get("role"):
            extra.insert(0, f"wünschen nur mit Rolle **{s['role']}**")
        lines.append("ℹ " + ", ".join(extra))
        return "\n".join(lines)

    def handle(self, text, ctx):
        p = parse_bot_command(text)
        if not p:
            return None
        cmd, arg = p
        s = self.settings
        uid, who, owner = ctx.get("uid"), ctx.get("who") or "?", bool(ctx.get("owner"))
        if cmd == "help":
            return self.help_text()
        if cmd == "np":
            return "🎧 Läuft gerade: **" + (self.now_playing() or "nichts") + "**"
        if cmd == "queue":
            q = list(self.queue)[:5]
            with self._lock:
                pend = len(self._pending)
            if not q:
                out = "📭 Die Warteschlange ist leer."
            else:
                out = "**Als Nächstes:**\n" + "\n".join(
                    f"{i}. {t[:70]}" + (f" (Wunsch von {w})" if w else "") for i, (t, _u, w) in enumerate(q, 1))
                if len(self.queue) > 5:
                    out += f"\n… und {len(self.queue) - 5} weitere"
            if pend:
                out += f"\n⏳ {pend} Wunsch{'e' if pend != 1 else ''} wird gerade geladen."
            return out
        if cmd == "skip":
            song = self.now_playing()
            if not song:
                return "Gerade läuft nichts."
            if owner:
                self._votes, self._vote_song = set(), None
                self.on_skip(who)
                return "⏭ Übersprungen."
            if s.get("skip") != "all":
                return "🚫 Nur " + (self.me or "der DJ") + " darf Songs überspringen."
            with self._lock:
                if self._vote_song != song:
                    self._votes, self._vote_song = set(), song
                self._votes.add(uid)
                have, need = len(self._votes), skip_votes_needed(ctx.get("listeners", 0))
                if have >= need:
                    self._votes, self._vote_song = set(), None
            if have >= need:
                self.on_skip(who)
                return f"⏭ Abstimmung geschafft ({have}/{need}) – Song wird übersprungen."
            return f"🗳 Stimme gezählt: {have}/{need}. Noch {need - have} mit `!skip` nötig."
        if cmd == "wish":
            why = wish_block_reason(s, ctx.get("roles") or [], owner, self.in_queue(uid))
            if why:
                return why
            now = self.clock()
            with self._lock:
                if not owner and now - self._cool.get(uid, -1e9) < WISH_COOLDOWN:
                    return f"⏳ Kurz warten – max. ein Wunsch alle {WISH_COOLDOWN} Sekunden."
                self._cool[uid] = now
                self._wid += 1
                wid = self._wid
                self._pending[wid] = (uid, now)
            self.on_wish(arg[:200], who, ctx.get("channel"), wid)
            return bot_text(s.get("msg_wish"), arg[:80], who)
        return None


class WishBot:
    """Eigener Discord-Bot: Freunde schreiben  !wunsch <Song oder Link>  -> CleanVC laedt ihn in die Warteschlange.
    !np, !queue, !skip, !hilfe. Ausserdem: meldet, wenn jemand in deinen Sprachkanal kommt (Join-Sound).
    Alles, was die App betrifft, geht ueber Callbacks (die App legt es in ihre hotq)."""

    def __init__(self, on_wish, on_join, now_playing, on_skip=None):
        self.on_wish, self.on_join, self.now_playing = on_wish, on_join, now_playing
        self.brain = BotBrain(on_wish, on_skip or (lambda who: None), now_playing)
        self.client = self.loop = self.thread = None
        self.status = "aus"
        self.owner = ""          # dein Discord-Name, nur gesetzt wenn der Join-Sound an ist
        self.owner_ident = None  # (benutzername, user_id) – nach dem ersten Treffer nur noch per ID
        self.on_owner_id = None  # Callback(name, id): ID in der Config merken (laeuft im Bot-Thread)

    def owner_id(self):
        """Gemerkte ID – nur gueltig, solange der eingetragene Name derselbe ist."""
        oi = self.owner_ident
        return oi[1] if oi and oi[0] == norm_discord_name(self.me) else None

    def is_owner(self, user):
        """Besitzer pruefen; beim ersten Treffer per Benutzername die User-ID merken."""
        oid = self.owner_id()
        if oid:
            return owner_match(user, self.me, oid)
        if not owner_match(user, self.me):
            return False
        uid = getattr(user, "id", None)
        if isinstance(uid, int) and uid > 0:
            self.owner_ident = (norm_discord_name(self.me), uid)
            if self.on_owner_id:
                try:
                    self.on_owner_id(norm_discord_name(self.me), uid)
                except Exception:
                    _log.debug("ignoriert", exc_info=True)
        return True

    @property
    def me(self):
        return self.brain.me

    @me.setter
    def me(self, v):
        self.brain.me = (v or "").strip()

    @property
    def running(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self, token):
        if self.running or not token:
            return
        self.status = "verbindet …"
        self.thread = threading.Thread(target=self._run, args=(token.strip(),), daemon=True)
        self.thread.start()

    @staticmethod
    def _listeners(guild, me, author, owner_id=None):
        """Menschen im Sprachkanal des Besitzers (per Benutzername/ID, nie per Nickname),
        sonst im Kanal des Schreibenden. skip_votes_needed verlangt trotzdem immer mind. 2 Stimmen."""
        ch = None
        try:
            if guild is not None and (me or owner_id):
                for vc in guild.voice_channels:
                    if any(owner_match(m, me, owner_id) for m in vc.members):
                        ch = vc
                        break
            if ch is None and getattr(author, "voice", None) is not None:
                ch = author.voice.channel
            return sum(1 for m in ch.members if not m.bot) if ch is not None else 0
        except Exception:
            return 0

    def _run(self, token):
        import asyncio, importlib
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
        client = discord.Client(intents=intents, allowed_mentions=discord.AllowedMentions.none())
        self.client = client
        bot = self

        @client.event
        async def on_ready():
            bot.status = f"verbunden als {client.user.name}"

        @client.event
        async def on_message(msg):
            if msg.author.bot or not msg.content.startswith("!"):
                return
            a = msg.author
            ctx = dict(uid=a.id, who=a.display_name, channel=msg.channel.id,
                       roles=[r.name for r in getattr(a, "roles", []) or []],
                       owner=bot.is_owner(a),
                       listeners=bot._listeners(msg.guild, bot.me, a, bot.owner_id()))
            try:
                reply = bot.brain.handle(msg.content, ctx)
            except Exception:
                _log.debug("Bot-Befehl fehlgeschlagen", exc_info=True)
                reply = None
            if reply:
                await msg.reply(tr(reply)[:1900])     # eingebaute Texte je nach Sprache

        @client.event
        async def on_voice_state_update(member, before, after):
            ch = after.channel
            if member.bot or ch is None or (before.channel is not None and before.channel.id == ch.id):
                return
            own = norm_discord_name(bot.owner)
            oid = bot.owner_id() if own == norm_discord_name(bot.me) else None
            if not own or owner_match(member, own, oid):
                return
            if any(owner_match(m, own, oid) for m in ch.members):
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
            await ch.send(tr(text)[:1900])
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


# ───────────── Wunsch-Bot: Verbindung zur App (laeuft im Tk-Haupt-Thread) ─────────────
def make_wishbot(app):
    if getattr(app, "wishbot", None) is None:
        app.wishbot = WishBot(lambda q, who, ch, wid: app.hotq.put(("wish", (q, who, ch, wid))),
                              lambda who: app.hotq.put(("join", who)),
                              lambda: app._now_title(),
                              on_skip=lambda who: app.hotq.put(("next", None)))
        app.wishbot.on_owner_id = lambda name, uid: app.hotq.put(("wish_owner", (name, uid)))
    b = app.wishbot
    b.brain.settings = clean_wish_cfg(app.cfg.get("wish_cfg"))
    b.me = app.join_owner.get()
    oid, oname = b.brain.settings.get("owner_id"), b.brain.settings.get("owner_name")
    if oid and oname == norm_discord_name(b.me):
        b.owner_ident = (oname, oid)
    return b


def wish_owner_learned(app, arg):
    """Bot hat den Besitzer erstmals per Benutzername erkannt -> User-ID in wish_cfg merken (Tk-Thread)."""
    try:
        name, uid = arg
    except (TypeError, ValueError):
        return
    wc = app.cfg.get("wish_cfg")
    wc = dict(wc) if isinstance(wc, dict) else {}
    wc.update(owner_id=uid, owner_name=name)
    app.cfg["wish_cfg"] = clean_wish_cfg(wc)
    b = getattr(app, "wishbot", None)
    if b is not None:
        b.brain.settings = app.cfg["wish_cfg"]
    try:
        app._save()
    except Exception:
        _log.debug("ignoriert", exc_info=True)


def wish_received(app, arg):
    """!wunsch kam an: Link aufloesen und ueber YouTube laden (Hintergrund)."""
    q, who, ch, wid = (tuple(arg) + (0,))[:4]
    app.status_txt.set(f"🙋 Wunsch von {who}: {q[:50]}")

    def work(q=q):
        qq = q
        try:
            if is_meta_link(q):
                _name, tracks = resolve_music_link(q)
                qq = tracks[0]
        except Exception:
            _log.debug("ignoriert", exc_info=True)
        app._yt_jobs([(qq, f"wish:{ch}:{int(wid or 0)}:{who}")])
    threading.Thread(target=work, daemon=True).start()


def wish_done(app, path, title, target):
    """Gewuenschter Song ist geladen -> in die Warteschlange. 'Laeuft jetzt' meldet wish_tick."""
    parts = target.split(":", 3)
    if len(parts) == 4 and parts[2].isdigit():
        _, ch, wid, who = parts
    else:                                   # altes Format wish:<kanal>:<wer>
        _, ch, who = target.split(":", 2)
        wid = "0"
    b = getattr(app, "wishbot", None)
    uid = b.brain.done(int(wid)) if b else None
    meta = app.__dict__.setdefault("_wish_meta", {})
    meta[path] = dict(ch=ch, who=who, uid=uid)
    app._add([path], to_view=False)
    app.queue_song(path)
    app.status_txt.set(f"🙋 {who}: {title}")
    if not app.player.playing:
        app.next_track(False)
        wish_tick(app)
    elif b:
        try:
            b.send(int(ch), f"✔ **{title}** ist in der Warteschlange (Platz {len(app.upnext)})")
        except ValueError:
            pass


def wish_tick(app):
    """Regelmaessig: Warteschlange an den Bot geben und 'laeuft jetzt' fuer Wunsch-Songs melden."""
    b = getattr(app, "wishbot", None)
    if b is None:
        return
    meta = app.__dict__.setdefault("_wish_meta", {})
    b.brain.queue = [(_song_name(p), meta.get(p, {}).get("uid"), meta.get(p, {}).get("who", ""))
                     for p in list(app.upnext)[:50]]
    if not (0 <= app.current < len(app.playlist)) or not app.player.playing:
        return
    cur = app.playlist[app.current]
    m = meta.pop(cur, None)
    if m and m.get("ch"):
        try:
            b.send(int(m["ch"]), bot_text(b.brain.settings.get("msg_np") or DEFAULT_NP_MSG, _song_name(cur), m["who"]))
        except ValueError:
            pass


def wish_settings_ui(app, box):
    """Zusatz-Einstellungen fuer den Wunsch-Bot (Skip, Rolle, Limit, eigene Texte)."""
    import tkinter as tk
    T = app.T
    cfg = clean_wish_cfg(app.cfg.get("wish_cfg"))
    v = dict(skip=tk.StringVar(master=box, value=cfg["skip"]), role=tk.StringVar(master=box, value=cfg["role"]),
             max=tk.StringVar(master=box, value=str(cfg["max"])),
             msg_wish=tk.StringVar(master=box, value=cfg["msg_wish"]), msg_np=tk.StringVar(master=box, value=cfg["msg_np"]))

    def apply(*_a):
        old = app.cfg.get("wish_cfg")
        new = dict(old) if isinstance(old, dict) else {}         # gemerkte Besitzer-ID behalten
        new.update({k: x.get() for k, x in v.items()})
        app.cfg["wish_cfg"] = clean_wish_cfg(new)
        b = getattr(app, "wishbot", None)
        if b is not None:
            b.brain.settings = app.cfg["wish_cfg"]

    def save(*_a):
        apply()
        app._save()

    def entry(parent, var, width):
        e = tk.Entry(parent, textvariable=var, width=width, bg=T["card"], fg=T["fg"], insertbackground=T["fg"],
                     relief="flat", font=("Segoe UI", 10))
        e.pack(side="left", ipady=5)
        e.bind("<FocusOut>", save)
        e.bind("<Return>", save)
        return e

    for x in v.values():
        x.trace_add("write", apply)
    r = app.setting_row(box, "Wer darf skippen?", "„Alle“: Mit !skip wird abgestimmt – 2 Stimmen oder die Hälfte der "
                        "Leute in deinem Sprachkanal. Du selbst darfst immer skippen (dafür unten deinen "
                        "Discord-Namen eintragen).")
    app.seg(r, v["skip"], [("owner", "Nur ich"), ("all", "Alle")], cmd=save).pack()
    r = app.setting_row(box, "Nur diese Rolle darf wünschen", "Name einer Discord-Rolle, z. B. DJ. Leer = alle dürfen.")
    entry(r, v["role"], 16)
    r = app.setting_row(box, "Max. Wünsche pro Person", "So viele Songs darf jemand gleichzeitig in der Warteschlange haben.")
    sp = tk.Spinbox(r, from_=1, to=20, textvariable=v["max"], width=4, bg=T["card"], fg=T["fg"],
                    buttonbackground=T["card"], relief="flat", font=("Segoe UI", 10), command=save)
    sp.pack(ipady=4)
    sp.bind("<FocusOut>", save)
    r = app.setting_row(box, "Antwort bei Wunsch", "Eigener Text. {song} = Songname, {wer} = wer gewünscht hat.")
    entry(r, v["msg_wish"], 30)
    r = app.setting_row(box, "Text bei „läuft jetzt“", "Kommt im Discord, sobald ein gewünschter Song startet.")
    entry(r, v["msg_np"], 30)
