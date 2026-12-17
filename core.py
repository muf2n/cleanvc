"""
CleanVC – Audio-Kern (Engine, Musik, Soundboard, App-Sound, Jugendschutz, Zensur, YouTube, Cover)

So funktioniert's:
  Mikrofon ──► Stimmeffekt ─┐
                            ├─► Mixer ─► Limiter ─► "CABLE Input"  ──►  Roblox (Mikro = "CABLE Output")
  Musik ──► Clean-Kette ────┘                    └─► deine Kopfhoerer (Mithoeren)

Benoetigt: VB-Audio Virtual Cable (kostenlos, vb-audio.com/Cable)
Hotkeys (wenn Paket "keyboard" installiert): F8 Mikro an/aus, F9 Play/Pause, F10 naechster Song
"""
import math
import os
import re
import sys
import json
import logging
import time
import shutil
import urllib.parse
import urllib.request
import queue
import random
import threading
import unicodedata

import numpy as np

import soundfile as sf
class _LazySignal:
    """scipy.signal erst laden, wenn es wirklich gebraucht wird (spart ~1-3 s beim Start)."""
    _mod = None

    def __getattr__(self, name):
        if _LazySignal._mod is None:
            from scipy import signal as _s
            _LazySignal._mod = _s
        return getattr(_LazySignal._mod, name)


signal = _LazySignal()


def warm_up():
    """Schwere Pakete im Hintergrund vorladen, waehrend das Fenster schon offen ist."""
    try:
        signal.lfilter
    except Exception:
        _log.debug("ignoriert", exc_info=True)


# vorberechnete Butterworth-Filter fuer 48 kHz (statt scipy beim Start)
_BP_400_3200 = ([0.026495667765663308, 0.0, -0.052991335531326615, 0.0, 0.026495667765663308],
                [1.0, -3.451039598626279, 4.50706401584707, -2.6513004961930093, 0.5956541945905183])
_HP_85 = ([0.9921632629235807, -1.9843265258471614, 0.9921632629235807], [1.0, -1.9842651104561944, 0.9843879412381293])
_HP_90 = ([0.991704195577231, -1.983408391154462, 0.991704195577231], [1.0, -1.9833395695993392, 0.9834772127095841])
try:
    import sounddevice as sd
except Exception:  # z. B. ohne Soundkarte
    sd = None

try:
    import keyboard  # optional, fuer globale Hotkeys
except Exception:
    keyboard = None

_log = logging.getLogger("cleanvc.core")

VERSION = "4.5.3"
UPDATE_URL = "https://raw.githubusercontent.com/muf2n/cleanvc/main/"
SR = 48000
BLOCK = 512
APP = "CleanVC"
CONFIG = os.path.join(os.path.expanduser("~"), ".cleanvc.json")
AUDIO_EXT = (".mp3", ".wav", ".flac", ".ogg", ".aiff", ".aif")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SOUND_DIR = os.path.join(BASE_DIR, "sounds")
LYR_CACHE = os.path.join(os.path.expanduser("~"), ".cleanvc_lyrics.json")
VOICEMOD_CACHE = os.path.expandvars(r"%LOCALAPPDATA%\VoicemodV3\cache")

try:
    import mutagen  # optional: liest Interpret/Titel/Explicit-Tag aus Musikdateien
except Exception:
    mutagen = None

    def _install_mutagen():
        # einmalig im Hintergrund nachinstallieren (wirkt ab dem naechsten Start)
        try:
            import subprocess
            exe = sys.executable.replace("pythonw.exe", "python.exe")
            subprocess.run([exe, "-m", "pip", "install", "mutagen", "--quiet", "--disable-pip-version-check"],
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=300)
        except Exception:
            _log.debug("ignoriert", exc_info=True)
    threading.Thread(target=_install_mutagen, daemon=True).start()

# Woerter, fuer die man im Roblox-Voice-Chat gesperrt werden kann (Schimpfwoerter, Beleidigungen,
# Sexuelles, Drogen) - Deutsch + Englisch. Wortanfang zaehlt (z. B. "fuck" trifft auch "fucking").
BAD_WORDS = [
    r"fuck", r"motherf", r"shit", r"bitch", r"nigg", r"cunt", r"puss(y|ies)", r"dick(s|head)?\b", r"cock(s)?\b",
    r"whore", r"slut", r"hoes?\b", r"fag(?:s|got|gots|gy)?\b", r"retard(?:ed)?\b", r"porn", r"blowjob", r"asshole", r"bastard", r"cocaine",
    r"sex\b", r"(?<!')tits?\b", r"titties", r"cum\b", r"horny", r"weed\b", r"blunt\b", r"xanax", r"lean\b",
    r"fick(?!le)", r"schei(ß|ss)", r"hurens", r"hure\b", r"nutte(?!lo)", r"fotze", r"wichs", r"schlampe", r"arschloch",
    r"missgeburt", r"spast", r"schwuchtel", r"behindert", r"kokain", r"titten", r"muschi(?!o)", r"pimmel", r"schwanz",
    r"bumsen", r"koks\b", r"kiffen", r"opfer\b",
    # haeufige Formen, bei denen das Schimpfwort nicht am Wortanfang steht
    r"bullshit", r"dumbass", r"jackass", r"(?:ge|ver|abge)f(?:i|u)ck", r"wanker", r"twat\b",
    # Tuerkisch (oft auch im deutschen Voice-Chat): nur die haeufigsten
    r"amk\b", r"orospu", r"siktir", r"siker(?:im|sin)\b", r"yarr?ak", r"piç\b",
]

# ── Weitere Sprachen (Woerter MIT Leerzeichen dazwischen: Wortanfang wird geprueft) ──
# Vorsicht bei kurzen Woertern: es wird auch die Form OHNE Akzente geprueft (z. B. „coño“ → „cono“),
# deshalb stehen Woerter, die ohne Akzent etwas Harmloses heissen, nur MIT Akzent bzw. mit \b drin.
LANG_WORDS = {
    "Spanisch": [r"mierda", r"joder\b", r"jodid[oa]s?\b", r"put[ao]s?\b", r"hijueputa", r"cabr[oó]n(?:es)?\b",
                 r"pendej[oa]", r"gilipollas", r"coño\b", r"verga\b", r"chinga", r"culer[oa]", r"maric[oó]n",
                 r"follar", r"zorra\b", r"carajo", r"malparid[oa]", r"concha tu", r"pinche\b"],
    "Portugiesisch": [r"porra\b", r"caralho", r"buceta", r"fod(?:er|a-?se|e-?se|ido|ida)\b", r"merda\b", r"viado\b",
                      r"arrombad[oa]", r"piroca", r"cuzão", r"puta que pariu"],
    "Französisch": [r"putain", r"merde\b", r"connard", r"connasse", r"salope", r"encul", r"nique\b", r"niquer",
                    r"ntm\b", r"pute\b", r"bâtard", r"couilles", r"bordel de merde"],
    "Italienisch": [r"cazz[oi]\b", r"vaffanculo", r"fanculo", r"stronz", r"puttan", r"minchia", r"coglion",
                    r"porca (?:puttana|troia|madonna)", r"figlio di puttana", r"bastardo"],
    "Niederländisch": [r"kut\b", r"godverdomme", r"klootzak", r"tering\b", r"hoer\b", r"kankerlijer", r"mongool",
                       r"teringlijer"],
    "Polnisch": [r"kurw", r"pierdol", r"spierdal", r"wypierdal", r"jeban", r"jebać", r"jebie\b", r"zajeb", r"wyjeb",
                 r"chuj", r"pizd", r"skurwysyn", r"dziwk"],
    "Russisch": [r"хуй", r"хуе", r"хуя", r"нахуй", r"нахер", r"пизд", r"бля\b", r"блять", r"блядь", r"бляд",
                 r"еба", r"ебу", r"ебл", r"ёба", r"заеб", r"уеб", r"выеб", r"сука\b", r"суки\b", r"мудак", r"пидор",
                 r"пидар", r"залуп", r"говно", r"blyat", r"cyka\b", r"suka blyat", r"pizdec", r"nahui", r"nahuy"],
    "Türkisch": [r"(?-i:amına)\b", r"amina koy", r"göt\b", r"götün", r"pezevenk", r"kahpe", r"gavat", r"ibne\b", r"sikik",
                 r"sikeyim", r"oç\b"],
    "Arabisch": [r"كس\b", r"كسم", r"كس امك", r"شرموط", r"منيوك", r"زب\b", r"زبي", r"ينعل", r"خرا\b",
                 r"عرص", r"قحب", r"sharmouta", r"sharmoota", r"kos omak", r"kosomak", r"ayre\b"],
    "Hindi": [r"bh?[ae]h?[ae]nch[oa]d", r"madarch[oa]d", r"chutiy[aeo]", r"gaand\b", r"bhosd", r"harami",
              r"chod\b", r"lavde", r"lawde", r"चूतिया", r"चुतिया", r"मादरचोद", r"भेनचोद", r"बहनचोद", r"भोसड़", r"रंडी", r"गांडू", r"गांड़",
              r"हरामी"],
    "Vietnamesisch": [r"địt\b", r"đụ\b", r"đéo\b", r"lồn\b", r"cặc\b", r"đĩ\b", r"đù má", r"vãi lồn"],
    "Tagalog": [r"putang ina", r"putangina", r"tangina", r"gago\b", r"tarantado", r"puki\b", r"kantot"],
    "Indonesisch": [r"anjing\b", r"bangsat", r"kontol", r"memek", r"ngentot", r"jancuk", r"bajingan"],
    "Japanisch (Lautschrift)": [r"kuso\b", r"chikush[oō]", r"chinko\b", r"chinpo\b", r"kichigai"],
    "Koreanisch (Lautschrift)": [r"ssibal", r"shibal", r"sibal\b", r"gaesaekki", r"byeongsin", r"jiral\b"],
}
# Sprachen OHNE Leerzeichen zwischen den Woertern (Japanisch, Chinesisch, Thai) und Koreanisch (Endungen haengen
# direkt am Wort): hier wird ueberall im Text gesucht, auch wenn die Spracherkennung ein Wort in Stuecke teilt.
NOSPACE_WORDS = {
    "Japanisch": [r"クソ(?!ン)", r"糞", r"ちくしょう", r"チクショウ", r"畜生", r"死ね", r"ファック(?!ス)", r"ビッチ", r"まんこ",
                  r"マンコ", r"ちんこ", r"(?<![パガ])チンコ", r"ちんぽ", r"チンポ", r"セックス", r"キチガイ", r"きちがい", r"ぶっ殺"],
    "Koreanisch": [r"씨발", r"씨바", r"시발(?!점)", r"씨팔", r"시팔", r"ㅅㅂ", r"ㅆㅂ", r"개새끼", r"개새기", r"새끼야", r"좆",
                   r"병신", r"지랄", r"미친놈", r"미친년", r"엿먹어", r"니미", r"썅", r"존나", r"졸라", r"꺼져"],
    "Chinesisch": [r"操你", r"肏", r"他妈的", r"他媽的", r"妈的", r"媽的", r"傻逼", r"傻屄", r"屌", r"婊子", r"鸡巴",
                   r"雞巴", r"王八蛋", r"草泥马", r"卧槽", r"我操", r"日你", r"去死", r"贱人", r"賤人"],
    "Thai": [r"เหี้ย", r"ควย", r"เย็ด", r"สัส", r"ไอ้สัตว์", r"อีดอก"],
}
YT_DIR = os.path.join(os.path.expanduser("~"), "Music", "CleanVC Downloads")
_NOWIN = 0x08000000  # CREATE_NO_WINDOW


def _pip(*pkgs, upgrade=False):
    import subprocess
    exe = sys.executable.replace("pythonw.exe", "python.exe")
    cmd = [exe, "-m", "pip", "install", "--quiet", "--disable-pip-version-check"] + (["-U"] if upgrade else []) + list(pkgs)
    try:
        return subprocess.run(cmd, creationflags=_NOWIN if os.name == "nt" else 0, timeout=900,
                              capture_output=True).returncode == 0
    except Exception:
        return False


def _find_js_runtime():
    """yt-dlp braucht fuer YouTube eine JavaScript-Laufzeit (Deno oder Node)."""
    import sysconfig
    dirs = []
    for scheme in (None, f"{os.name}_user"):
        try:
            dirs.append(sysconfig.get_path("scripts", scheme) if scheme else sysconfig.get_path("scripts"))
        except Exception:
            _log.debug("ignoriert", exc_info=True)
    for name in ("deno", "node"):
        p = shutil.which(name)
        if not p:
            for d in dirs:
                cand = os.path.join(d or "", name + (".exe" if os.name == "nt" else ""))
                if os.path.exists(cand):
                    p = cand
                    break
        if p:
            return name, p
    return None


def list_playlist(url):
    """Liest alle Eintraege einer YouTube-Playlist / eines SoundCloud-Sets (ohne Download).
    Rueckgabe: (name, [link, ...])."""
    import importlib
    try:
        import yt_dlp
    except ImportError:
        _pip("yt-dlp[default]", "imageio-ffmpeg")
        importlib.invalidate_caches()
        import yt_dlp
    opts = {"quiet": True, "no_warnings": True, "extract_flat": "in_playlist", "skip_download": True}
    js = _find_js_runtime()
    if js:
        opts["js_runtimes"] = {js[0]: {"path": js[1]}}
    with yt_dlp.YoutubeDL(opts) as y:
        info = y.extract_info(url, download=False)
    ents = [e for e in (info.get("entries") or []) if e]
    links = []
    for e in ents:
        u = e.get("url") or e.get("webpage_url") or ""
        if u and not u.startswith("http") and e.get("id"):
            u = "https://www.youtube.com/watch?v=" + e["id"]
        if u:
            links.append(u)
    if not links:
        raise RuntimeError("Keine Songs in der Playlist gefunden (ist sie öffentlich?)")
    return (info.get("title") or "Playlist")[:40], links


def is_playlist_link(url):
    u = url.lower()
    # Ein einzelnes Video aus einer Playlist (watch?v=...&list=...) bleibt ein einzelner Song
    # youtu.be/<id>?list=... ist ebenfalls ein einzelnes Video aus einer Playlist
    return u.startswith("http") and (("list=" in u and "youtube." in u and "v=" not in u)
                                     or ("soundcloud.com" in u and "/sets/" in u)
                                     or ("bandcamp.com" in u and "/album/" in u))


YT_CLEAN = False  # True: beim Laden per Name gezielt die Clean-Version suchen (Standard: Original, CleanVC zensiert)

# Woerter im Titel, die auf eine "falsche" Version hindeuten (nur Abzug, wenn sie NICHT in der Suche stehen)
_BAD_VERSION = [
    (r"\bcover\b", 45), (r"\b(ai|a\.i\.)\b", 60), (r"\b(suno|udio)\b", 60), (r"\bremix\b", 35),
    (r"sped\s*up|speed\s*up", 45), (r"\bslowed\b", 45), (r"\bnightcore\b", 50), (r"\b8d\b", 45),
    (r"\bkaraoke\b", 60), (r"\binstrumental\b", 60), (r"\blive\b", 25), (r"\breaction\b", 60),
    (r"\b\d+\s*(hour|hours|stunden?)\b", 60), (r"bass\s*boost", 40), (r"\breverb\b", 30), (r"\blo-?fi\b", 35),
    (r"\bmashup\b", 40), (r"fan\s*made", 35), (r"\bextended\b", 20), (r"\bacoustic\b", 30),
    (r"\bpiano\b", 30), (r"\bparody\b", 60), (r"\btutorial\b", 60), (r"\b(edit|audio edit)\b", 15),
]


# Eindeutig „falsche“ Versionen (fuer das automatische Ersetzen bereits geladener Songs).
# Remix/Live/Acoustic fehlen absichtlich: die koennen gewollt sein.
_WRONG_VERSION = [
    (r"\b(?:ai|a\.i\.)\b", "KI-Version"), (r"\b(?:suno|udio)\b", "KI-Version"), (r"\bcover\b", "Cover"),
    (r"sped\s*up|speed\s*up|\bspedup\b", "Sped-up"), (r"\bslowed\b", "Slowed"), (r"\bnightcore\b", "Nightcore"),
    (r"\b8d\b", "8D-Audio"), (r"\bkaraoke\b", "Karaoke"), (r"\binstrumental\b", "Instrumental"),
    (r"\breaction\b", "Reaction-Video"), (r"\b\d+\s*(?:hour|hours|stunden?)\b", "Stunden-Version"),
    (r"bass\s*boost", "Bass-Boost"), (r"\breverb\b", "Reverb-Edit"), (r"\blo-?fi\b", "Lofi-Version"),
    (r"\bmashup\b", "Mashup"), (r"fan\s*made", "Fan-Version"), (r"\bparody\b", "Parodie"),
    (r"\b(?:clean(?:\s*version)?|radio\s*edit|radio\s*version|censored|zensiert)\b", "Clean-Version"),
]


def wrong_version_reason(title):
    """Warum ein geladener Song (nach Titel) wohl NICHT das Original ist – oder "" wenn alles passt."""
    t = (title or "").lower()
    for pat, why in _WRONG_VERSION:
        if re.search(pat, t):
            return why
    return ""


def original_query(title):
    """Suchbegriff fuer das Original aus einem Titel wie „Believer (AI Cover) sped up“ -> „Believer“."""
    q = title or ""
    junk = "|".join(p for p, _ in _WRONG_VERSION)
    q = re.sub(r"[\(\[][^\)\]]*(?:" + junk + r")[^\)\]]*[\)\]]", " ", q, flags=re.I)
    q = re.sub(junk, " ", q, flags=re.I)
    q = re.sub(r"\b(?:version|edit|by|feat\.?|ft\.?)\s*$", " ", q, flags=re.I)
    q = _clean_title(re.sub(r"\s+\d+$", "", q))           # „Titel 2“ (doppelter Dateiname)
    q = re.sub(r"[|•·]+", " ", q)
    return re.sub(r"\s+", " ", q).strip(" -_|")


def _sources_file():
    return os.path.join(YT_DIR, "_quellen.json")


def record_source(path, query, info):
    """Merkt sich, wonach gesucht wurde und was geladen wurde (fuer spaeteres „Original holen“)."""
    try:
        f = _sources_file()
        data = {}
        if os.path.exists(f):
            with open(f, encoding="utf-8") as fh:
                data = json.load(fh) or {}
        data[os.path.basename(path)] = dict(query=query if not re.match(r"https?://", query or "") else "",
                                            title=info.get("title") or "", channel=info.get("channel") or
                                            info.get("uploader") or "", id=info.get("id") or "",
                                            duration=info.get("duration") or 0)
        with open(f, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False)
    except Exception:
        _log.debug("Quelle merken fehlgeschlagen", exc_info=True)


def song_source(path):
    try:
        with open(_sources_file(), encoding="utf-8") as fh:
            return (json.load(fh) or {}).get(os.path.basename(path)) or {}
    except Exception:
        return {}


def pick_best_version(entries, query, want_clean=False, duration=None):
    """Waehlt aus YouTube-Suchergebnissen die passendste ORIGINAL-Version.
    entries: Liste von dicts (title, channel/uploader, duration, url/id, view_count). Rueckgabe: Eintrag oder None."""
    ql = (query or "").lower()
    words = [w for w in re.findall(r"\w+", ql) if len(w) > 1 and w not in ("the", "and", "feat", "ft", "von", "official")]
    artist = ql.split(" - ")[0].strip() if " - " in ql else ""
    song = ql.split(" - ", 1)[1] if " - " in ql else ""
    stop = ("the", "and", "feat", "ft", "von", "official", "a", "of")
    song_words = [w for w in re.findall(r"\w+", song) if len(w) > 1 and w not in stop]
    # Versions-Woerter, die der Nutzer AUSDRUECKLICH sucht (z. B. "remix", "live") muessen im Titel stehen
    wanted = [pat for pat, _ in _BAD_VERSION if re.search(pat, ql)]
    best, best_score = None, -1e9
    for e in entries or []:
        if not e:
            continue
        t = (e.get("title") or "").lower()
        ch = (e.get("channel") or e.get("uploader") or "").lower()
        hay = t + " " + ch
        hit = sum(w in hay for w in words) / max(1, len(words))
        if words and hit < 0.5:
            continue
        if song_words and sum(w in t for w in song_words) / len(song_words) < 0.6:
            continue            # der Songtitel selbst muss im Videotitel stehen (sonst anderer Song vom Kuenstler)
        if any(not re.search(pat, t) for pat in wanted):
            continue            # gesuchte Version (Remix, Live …) fehlt
        sc = 40 * hit
        if ch.endswith(" - topic"):
            sc += 30            # automatisch erstellter Original-Audio-Kanal (YouTube Music)
        if "vevo" in ch:
            sc += 20
        if artist and artist.replace(" ", "") in ch.replace(" ", ""):
            sc += 15
        if re.search(r"official\s*(audio|music\s*video|video|lyric)", t):
            sc += 10
        for pat, pen in _BAD_VERSION:
            if re.search(pat, t) and not re.search(pat, ql):
                sc -= pen
        is_clean = bool(re.search(r"\b(clean|radio edit|radio version|censored|zensiert)\b", t))
        if want_clean:
            sc += 50 if is_clean else -10
        elif is_clean and not re.search(r"\bclean\b", ql):
            sc -= 30            # lieber das Original – CleanVC zensiert selbst
        d = e.get("duration") or 0
        if d and d > 900:
            continue
        if duration and d:
            sc -= min(40, abs(d - duration) / 2)
        elif d:
            if d < 90:
                sc -= 15
            elif d > 480:
                sc -= 10
        vc = e.get("view_count") or 0
        if vc:
            sc += min(10, math.log10(vc + 1))
        if sc > best_score:
            best, best_score = e, sc
    return best if best is not None and best_score > 0 else None


def _find_best_version(q, js=None, want_clean=False):
    """Sucht auf YouTube die beste Version (Original, gute Qualitaet) und gibt den Link zurueck (oder None)."""
    try:
        import yt_dlp
        opts = {"quiet": True, "no_warnings": True, "extract_flat": True, "skip_download": True}
        if js:
            opts["js_runtimes"] = js
        with yt_dlp.YoutubeDL(opts) as y:
            info = y.extract_info("ytsearch10:" + q + (" clean version" if want_clean else ""), download=False)
        e = pick_best_version(info.get("entries") or [], q, want_clean)
        if e:
            return e.get("url") or ("https://www.youtube.com/watch?v=" + e["id"])
    except Exception:
        _log.debug("Versionssuche", exc_info=True)
    return None


def _find_clean_version(q, js=None):
    """Sucht auf YouTube nach einer Clean-/Radio-Version des Songs. Rueckgabe: Link oder None."""
    try:
        import yt_dlp
        opts = {"quiet": True, "no_warnings": True, "extract_flat": True, "skip_download": True}
        if js:
            opts["js_runtimes"] = js
        with yt_dlp.YoutubeDL(opts) as y:
            info = y.extract_info("ytsearch6:" + q + " clean version", download=False)
        words = [w for w in re.findall(r"\w+", q.lower()) if len(w) > 2]
        for e in info.get("entries") or []:
            t = (e.get("title") or "").lower()
            if not re.search(r"\b(clean|radio edit|radio version)\b", t) or "explicit" in t:
                continue
            if words and sum(w in t for w in words) < max(1, len(words) // 2):
                continue
            if (e.get("duration") or 0) > 900:
                continue
            return e.get("url") or ("https://www.youtube.com/watch?v=" + e["id"])
    except Exception:
        _log.debug("ignoriert", exc_info=True)
    return None


def yt_to_mp3(url, progress):
    """Laedt die Tonspur eines YouTube-Videos und speichert sie als MP3. Rueckgabe: (pfad, titel)."""
    query = url
    import subprocess
    import importlib
    try:
        import yt_dlp
        import imageio_ffmpeg
    except ImportError:
        progress("⚙ Installiere YouTube-Downloader (einmalig, dauert kurz) …")
        _pip("yt-dlp[default]", "imageio-ffmpeg")
        if not _find_js_runtime():
            _pip("deno")
        importlib.invalidate_caches()
        import yt_dlp
        import imageio_ffmpeg
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    os.makedirs(YT_DIR, exist_ok=True)

    def hook(d):
        if d.get("status") == "downloading":
            tot = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            pct = d.get("downloaded_bytes", 0) / tot * 100 if tot else 0
            progress(f"⬇ Lade … {pct:.0f}%")

    opts = {"format": "bestaudio/best", "outtmpl": os.path.join(YT_DIR, "%(id)s.%(ext)s"), "noplaylist": True,
            "quiet": True, "no_warnings": True, "progress_hooks": [hook], "noprogress": True}
    js = _find_js_runtime()
    if js:
        opts["js_runtimes"] = {js[0]: {"path": js[1]}}
    if not re.match(r"https?://", url):
        progress("🔎 Suche die beste Version …" if not YT_CLEAN else "🔎 Suche Clean-Version …")
        best = _find_best_version(url, opts.get("js_runtimes"), want_clean=YT_CLEAN)
        if best:
            url = best
        if not re.match(r"https?://", url):
            url = "ytsearch1:" + url  # Name statt Link -> erstes YouTube-Suchergebnis
        opts["match_filter"] = lambda info, *a, **k: "zu lang (über 15 Min.)" if (info.get("duration") or 0) > 900 else None
    last = None
    for attempt in range(2):
        try:
            with yt_dlp.YoutubeDL(opts) as y:
                info = y.extract_info(url, download=True)
                if info and info.get("entries") is not None:
                    ents = [e for e in info["entries"] if e]
                    if not ents:
                        raise RuntimeError("Nichts Passendes auf YouTube gefunden.")
                    info = ents[0]
                src = y.prepare_filename(info)
            break
        except Exception as e:
            last = e
            if attempt == 0:
                progress("⚙ Aktualisiere Downloader und versuche erneut …")
                _pip("yt-dlp[default]", upgrade=True)
    else:
        raise RuntimeError(f"{last}\n\nTipp: CleanVC einmal neu starten (der Downloader wurde aktualisiert).")
    title = info.get("title") or "YouTube"
    safe = re.sub(r'[\\/:*?"<>|]+', "", title).strip()[:120] or "YouTube"
    dst = os.path.join(YT_DIR, safe + ".mp3")
    k = 2
    while os.path.exists(dst):
        dst = os.path.join(YT_DIR, f"{safe} {k}.mp3")
        k += 1
    progress("🎵 Wandle in MP3 um …")
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", src, "-vn", "-ar", "48000", "-ac", "2", "-b:a", "192k", dst],
                   creationflags=_NOWIN if os.name == "nt" else 0, capture_output=True, check=True)
    try:
        os.remove(src)
    except Exception:
        _log.debug("ignoriert", exc_info=True)
    if info.get("thumbnail"):
        save_cover_from_url(dst, info["thumbnail"])  # YouTube-Vorschaubild als Cover
    record_source(dst, query, info)
    return dst, title


# Grosse Schimpfwort-Listen pro Sprache (badwords.json neben dieser Datei). Fehlt die Datei, gelten die Listen oben.
# Format: {code: {"language": Name, "words": [Muster], "nospace": [Muster], "hot": [Woerter]}}
HOT_BY_LANG = {}        # Whisper-Sprachcode -> Woerter, auf die die Spracherkennung besonders achten soll
_WHISPER_CODE = {"nb": ("no", "nn"), "fil": ("tl",), "hr": ("hr", "sr", "bs"), "ms": ("ms",), "id": ("id",)}


_EXTRA_PHRASES = []    # Flueche aus mehreren Woertern („putang ina“, „kos omak“) aus badwords.json


def _load_badwords():
    words, nospace, names = [], [], []
    try:
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "badwords.json")
        if not os.path.exists(p):
            return words, nospace, names
        with open(p, encoding="utf-8") as fh:
            data = json.load(fh)
        for code, d in (data.items() if isinstance(data, dict) else ()):
            if not isinstance(d, dict):
                continue
            ok_w, ok_n = [], []
            for src, dst in ((d.get("words"), ok_w), (d.get("nospace"), ok_n), (d.get("phrases"), _EXTRA_PHRASES)):
                for x in src if isinstance(src, list) else ():
                    try:
                        if isinstance(x, str) and x:
                            re.compile(x)
                            dst.append(x)
                    except re.error:
                        _log.debug("badwords: ungueltiges Muster %r", x)
            words += ok_w
            nospace += ok_n
            if ok_w or ok_n:
                names.append(str(d.get("language") or code))
            hot = [h for h in (d.get("hot") or []) if isinstance(h, str) and h and " " not in h][:40]
            for wc in _WHISPER_CODE.get(code, (code,)):
                HOT_BY_LANG.setdefault(wc, [])
                HOT_BY_LANG[wc] += [h for h in hot if h not in HOT_BY_LANG[wc]]
    except Exception:
        _log.warning("badwords.json konnte nicht geladen werden", exc_info=True)
        return [], [], []
    return words, nospace, names


_EXTRA_WORDS, _EXTRA_NOSPACE, _EXTRA_NAMES = _load_badwords()
# Mit badwords.json ersetzen deren (gruendlich gepruefte) Listen die kleinen eingebauten Sprachlisten oben
_USE_BUILTIN = not (_EXTRA_WORDS or _EXTRA_NOSPACE)
# (die en/de-Listen dort enthalten auch BAD_WORDS, nur gruendlicher; ein paar kurze Woerter, die in kleineren Sprachen
#  harmlos sind – schwed. „fick“ = bekam, rum. „cum“ = wie –, bleiben fuer deutsche/englische Musik trotzdem drin)
_PRIORITY_WORDS = [r"fick\b", r"slut\b", r"cum\b", r"fick(?:e|st|t)\b"]
_ALL_WORDS = ((BAD_WORDS + [w for ws in LANG_WORDS.values() for w in ws]) if _USE_BUILTIN else _PRIORITY_WORDS) \
    + _EXTRA_WORDS
BAD_RE = re.compile(r"\b(?:" + "|".join(p for p in _ALL_WORDS if " " not in p) + r")", re.I)
# Muster mit Leerzeichen treffen nie ein einzelnes Wort -> werden ueber mehrere Woerter hinweg gesucht
_SWEAR_PHRASES = [p.replace(" ", r"\s+") for p in _ALL_WORDS if " " in p] + _EXTRA_PHRASES
SWEAR_PHRASE_RE = re.compile(r"(?<!\w)(?:" + "|".join(_SWEAR_PHRASES) + r")", re.I) if _SWEAR_PHRASES else None
# kurze Woerter, die MIT Akzent etwas Harmloses heissen (vietn. „cụm“, „tít“, „hòe“, türk. „küt“) -> nicht gefaltet pruefen
_NOFOLD = frozenset(("cum", "tit", "tits", "hoe", "hoes", "sex", "lean", "dick", "dicks", "cock", "cocks", "kut"))
_NOSPACE_ALL = ([w for ws in NOSPACE_WORDS.values() for w in ws] if _USE_BUILTIN else []) + _EXTRA_NOSPACE
NOSPACE_RE = re.compile(r"(?:" + "|".join(_NOSPACE_ALL) + r")" if _NOSPACE_ALL else r"(?!x)x")   # leer = trifft nie
FILTER_LANGUAGES = ("Englisch", "Deutsch", "Türkisch") + tuple(k for k in LANG_WORDS if "(" not in k and k != "Türkisch") \
    + tuple(NOSPACE_WORDS)
if _EXTRA_NAMES:
    FILTER_LANGUAGES = tuple(dict.fromkeys(["Englisch", "Deutsch"] + _EXTRA_NAMES))


def hot_for(lang, extra=(), limit=40):
    """Woerter fuer die Spracherkennung: eigene/aus dem Songtext zuerst, dann die der erkannten Sprache."""
    out = []
    for w in list(extra) + list(HOT_BY_LANG.get(lang or "", ())):
        if w and w not in out:
            out.append(w)
    return out[:limit]

# ── Roblox-Regeln (Community Standards): zusaetzlich zu Schimpfwoertern ──
# Einzelne Woerter
RBX_WORDS = [
    # Beleidigungen / Mobbing / Diskriminierung
    r"hurensohn", r"wichser", r"idiot", r"vollidiot", r"dumme?r? sau", r"bastard", r"kanake", r"zigeuner", r"neger",
    r"tranny", r"kike", r"chink", r"spic\b", r"loser\b", r"stupid\b", r"hässlich", r"dummkopf", r"trottel",
    # Gewalt / Extremismus / Selbstverletzung
    r"kys\b", r"suicide", r"selbstmord", r"umbringen", r"erschie(ß|ss)", r"abstechen", r"vergewaltig", r"rape\b",
    r"nazi", r"hitler", r"terror", r"bombe?\b", r"amoklauf", r"massaker",
    # Sexuelles
    r"nackt", r"naked", r"nudes?\b", r"boobs", r"brüste", r"sexy", r"pedo", r"pädo", r"onlyfans", r"stripper",
    r"geil\b", r"kondom", r"condom",
    # Drogen
    r"meth\b", r"heroin", r"drogen", r"drugs?\b", r"gras\b", r"joint\b", r"ecstasy", r"mdma", r"lsd\b", r"vape",
    # Andere Plattformen (Chat aus Roblox raus verlegen)
    r"snapchat", r"snap\b", r"discord", r"insta\b", r"instagram", r"whatsapp", r"telegram", r"skype",
    # Persoenliche Infos
    r"gmail", r"hotmail", r"gmx\b", r"yahoo", r"outlook", r"@",
]
# Mehrere Woerter zusammen (werden im ganzen Satz gesucht)
RBX_PHRASES = [
    r"kill (?:your ?self|urself|you)", r"go die", r"i(?:'| wi)ll kill", r"ich (?:bring|mach) dich (?:um|kalt)",
    r"stirb", r"ich töte dich", r"shoot (?:you|up)",
    r"(?:my|meine) (?:nummer|number|handynummer|phone number|adresse|address|email|e-mail|insta|snap)",
    r"(?:ich wohne|i live) (?:in|at)", r"(?:ich heiße|my name is|mein name ist)", r"(?:ich bin aus|i'?m from)", r"(?:wo|where) (?:wohnst du|do you live)", r"(?:add|adde) (?:me|mich)",
    r"(?:date|daten?) (?:me|mich)", r"e-?date", r"(?:be|sei) my (?:girlfriend|boyfriend|gf|bf)",
    r"willst du mit mir (?:gehen|zusammen)", r"meine freundin werden", r"kiss me", r"küss mich",
    r"wie alt bist du", r"how old are you", r"send (?:pics|pictures|bilder)", r"schick (?:mir )?(?:bilder|fotos)",
    r"dot com", r"punkt (?:de|com|at)",
]
ROBLOX_RULES = True
_RBX_RE = re.compile(r"\b(?:" + "|".join(RBX_WORDS) + r")", re.I)
_RBX_PHRASE_RE = re.compile(r"(?:" + "|".join(RBX_PHRASES) + r")", re.I)
_DIGITS = re.compile(r"\d")
_RBX_INFO_RE = re.compile(r"wohne|live|nummer|number|adresse|address|mail|insta|snap|heiße|name is|ich bin aus|i'?m from", re.I)


# ── Smart Censor: eigene Woerter, Ausnahmen, Empfindlichkeit ──
CUSTOM_WORDS = []      # Woerter/Saetze, die ZUSAETZLICH gepiept werden (vom Nutzer)
ALLOW_WORDS = []       # Woerter/Saetze, die NIE gepiept werden (Ausnahmen gewinnen immer)
SENS_LEVELS = ("locker", "normal", "streng")
SENS = "normal"
# Live-Zensur: so sicher muss sich die Spracherkennung mindestens sein, damit gepiept wird
SENS_MIN_PROB = {"locker": 0.6, "normal": 0.0, "streng": 0.0}
# Nur bei „streng“: aehnlich klingende / absichtlich verfremdete Schreibweisen
STRICT_WORDS = [
    # „fuck“ hier, damit „ffuck“ (gekuerzt → „fuck“) im Streng-Modus erkannt wird
    r"fuck", r"fuk\b", r"fukk", r"fuk(?:ing|in|ed|er|s)\b", r"fuc\b", r"fucc", r"phuc?k", r"fck", r"fcuk", r"fuq",
    r"fvck", r"fk\b", r"fking", r"effing",
    r"wtf\b", r"stfu\b", r"dafuq", r"mofo", r"mf\b", r"sht\b", r"shyt", r"shite?", r"biatch", r"beyotch", r"biotch",
    r"btch", r"azz\b", r"a55", r"dik\b",
    # „fik“/„fuk“ nur als ganzes Wort bzw. mit Doppel-k: sonst piepen „Fiktion“, „fiktiv“, „Fukushima“, „Fukuoka“
    # („puss“ fehlt absichtlich: „Puss in Boots“)
    r"fik(?:en|t)\b", r"fikk", r"figg", r"wix", r"wixx", r"huan\b", r"hurn\b", r"schei(?:s|ß)?\b", r"scheis\b", r"arsch\b",
    r"arschgesicht", r"kack", r"spasti", r"mistgeburt", r"hdf\b", r"fresse\b", r"f[-_.]?wort",
]
_STRICT_RE = re.compile(r"\b(?:" + "|".join(STRICT_WORDS) + r")", re.I)
_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s", "!": "i", "€": "e"})
_CUSTOM_RE = None
_CUSTOM_PHRASE_RE = None
_ALLOW = frozenset()
_ALLOW_PHRASE_RE = None


# Echte deutsche Woerter, deren Umlaut beim Falten NICHT entfernt werden darf (sonst „schwänzen“ → „schwanz“)
_KEEP_UMLAUT_RE = re.compile(r"schwänz")
MIN_WORD_KEY = 3   # eigene Woerter muessen mind. so lang sein (sonst piept z. B. „a“ jedes „a/an/as“)


def fold_word(w):
    """Kleinschreibung, Akzente weg (é→e, ç→c, ı→i, ü→u), lang gezogene Buchstaben kuerzen (fuuuck→fuck).
    Ausnahme: in „schwänz…“ (Schule schwänzen) bleibt das „ä“ erhalten."""
    w = unicodedata.normalize("NFC", (w or "").lower().replace("ı", "i"))
    keep = set()
    for m in _KEEP_UMLAUT_RE.finditer(w):
        keep.update(range(m.start(), m.end()))
    out = []
    for i, c in enumerate(w):
        if i in keep:
            out.append(c)
        else:
            out.append("".join(x for x in unicodedata.normalize("NFKD", c) if not unicodedata.combining(x)))
    return re.sub(r"(\w)\1{2,}", r"\1", "".join(out))


def word_key(w):
    """Vergleichs-Schluessel fuer Ausnahmen: gefaltet, Leet-Zeichen uebersetzt ($→s, @→a, 1→i …),
    ohne Satzzeichen, Leerzeichen vereinheitlicht."""
    w = re.sub(r"\((?:songtext|geschätzt)\)", "", (w or "").lower())
    # „!“ nur mitten im Wort als „i“ werten („sh!t“), am Ende ist es ein Satzzeichen („discord!“)
    w = re.sub(r"!+(?![\w$@!])", "", fold_word(w)).translate(_LEET)
    return " ".join(re.sub(r"[^\w'\-]", "", p).strip("'-") for p in w.split()).strip()


def clean_word_list(items, maxn=300, maxlen=60):
    """Liste aus Text (eine Zeile/Komma = ein Eintrag) oder Liste -> saubere, eindeutige Eintraege."""
    if isinstance(items, str):
        items = re.split(r"[\n,;]+", items)
    if not isinstance(items, (list, tuple, set, frozenset)):
        return []
    out, seen = [], set()
    for x in items:
        if not isinstance(x, str):
            continue
        x = " ".join(x.split())[:maxlen]
        k = word_key(x)
        if not k or k in seen:
            continue
        seen.add(k)
        out.append(x)
        if len(out) >= maxn:
            break
    return out


def _phrase_re(keys):
    if not keys:
        return None
    return re.compile(r"(?<!\w)(?:" + "|".join(r"\s+".join(re.escape(p) for p in k.split())
                                             for k in sorted(keys, key=len, reverse=True)) + r")(?!\w)", re.I)


class WordLists(tuple):
    """(eigene Woerter, Ausnahmen) – zusaetzlich .rejected: abgelehnte eigene Woerter (zu kurz/ungueltig)."""
    rejected = ()


def custom_word_ok(w):
    """Taugt der Eintrag als eigenes Schimpfwort? (Schluessel ohne Leerzeichen mind. MIN_WORD_KEY Zeichen)"""
    return len(word_key(w).replace(" ", "")) >= MIN_WORD_KEY


def set_word_lists(custom=(), allow=()):
    """Eigene Woerter und Ausnahmen setzen (baut die Erkennung neu). Gibt die bereinigten Listen zurueck
    (als WordLists: entpacken wie ein Paar; .rejected = abgelehnte eigene Woerter, z. B. „a$$“ ist ok, „(?i)“ nicht)."""
    global CUSTOM_WORDS, ALLOW_WORDS, _CUSTOM_RE, _CUSTOM_PHRASE_RE, _ALLOW, _ALLOW_PHRASE_RE
    custom, allow = clean_word_list(custom), clean_word_list(allow)
    rejected = [c for c in custom if not custom_word_ok(c)]
    custom = [c for c in custom if custom_word_ok(c)]
    ck = [word_key(c) for c in custom]
    singles = [k for k in ck if " " not in k]
    custom_re = (re.compile(r"(?<!\w)(?:" + "|".join(re.escape(k) for k in sorted(singles, key=len, reverse=True))
                            + r")(?:s|es|e|en|er|n|ing|z)?(?!\w)", re.I) if singles else None)
    ak = [word_key(a) for a in allow]
    # erst alles fertig bauen, dann zuweisen (andere Threads lesen die Regex gleichzeitig)
    _CUSTOM_RE, _CUSTOM_PHRASE_RE = custom_re, _phrase_re([k for k in ck if " " in k])
    _ALLOW, _ALLOW_PHRASE_RE = frozenset(k for k in ak if " " not in k), _phrase_re([k for k in ak if " " in k])
    CUSTOM_WORDS, ALLOW_WORDS = custom, allow
    res = WordLists((custom, allow))
    res.rejected = tuple(rejected)
    return res


def set_sensitivity(level):
    global SENS
    SENS = level if level in SENS_LEVELS else "normal"
    return SENS


def min_prob(level=None):
    return SENS_MIN_PROB.get(level or SENS, 0.0)


def is_allowed(w):
    """True, wenn das Wort auf der Ausnahmeliste steht (wird dann nie gepiept)."""
    k = word_key(w)
    allow, phrase_re = _ALLOW, _ALLOW_PHRASE_RE   # je EINMAL lesen (Tk-Thread kann die Listen gerade tauschen)
    return bool(k) and (k in allow or bool(phrase_re is not None and phrase_re.fullmatch(k)))


def add_allow_word(word, allow=None):
    """Fehlalarm: Wort zur Ausnahmeliste hinzufuegen. Rueckgabe: (neue Liste, Eintrag oder "")."""
    allow = list(ALLOW_WORDS if allow is None else allow)
    k = word_key(word)
    if not k:
        return allow, ""
    if k not in {word_key(a) for a in allow}:
        allow.append(k)
    return allow, k


def _variants(w, strict=None):
    """Schreibweisen, die geprueft werden: [(wort, nur_streng)]. Die um Doppelbuchstaben gekuerzte Form
    („Leann“ → „lean“) wird nur gegen die Streng-Liste geprueft, nie gegen die normalen Schimpfwoerter."""
    strict = (SENS == "streng") if strict is None else strict
    f = fold_word(w)
    out = [(w, False)] if f == w.lower() else [(w, False), (f, False)]
    if strict:
        g = re.sub(r"[^\w]", "", f.translate(_LEET))
        if g and all(g != v for v, _ in out):
            out.append((g, False))
        d = re.sub(r"(\w)\1+", r"\1", g)
        if d and all(d != v for v, _ in out):
            out.append((d, True))
    return out


def is_bad_word(w):
    w = (w or "").strip()
    if not w or is_allowed(w):
        return False
    custom_re, strict = _CUSTOM_RE, SENS == "streng"   # EINMAL lesen (Thread-sicher)
    if NOSPACE_RE.search(unicodedata.normalize("NFC", w)):   # nur Originalschrift (Faltung wuerde マンゴー → マンコ machen)
        return True
    low = w.lower()
    for v, strict_only in _variants(w, strict):
        if not strict_only:
            folded = v != w and v != low
            if any(not (folded and m.group(0).lower() in _NOFOLD) for m in BAD_RE.finditer(v)):
                return True
            if SWEAR_PHRASE_RE is not None and SWEAR_PHRASE_RE.search(v):   # z. B. „bull\s?shit“ als ein Wort
                return True
            if ROBLOX_RULES and _RBX_RE.search(v):
                return True
            if custom_re is not None and custom_re.search(word_key(v)):
                return True
        if strict and _STRICT_RE.search(v):
            return True
    return False


def _phrase_hits(words, regexes):
    """Saetze ueber mehrere Woerter: Treffer -> [(erstes, letztes Wort, Treffertext)]"""
    regexes = [r for r in regexes if r is not None]
    if not regexes:
        return []
    res = []
    for fold in (False, True):
        pos, text = [], ""
        for w in words:
            clean = re.sub(r"[^\w@'\-]", "", fold_word(w) if fold else w.lower())
            if text:
                text += " "
            pos.append((len(text), len(text) + len(clean)))
            text += clean
        for rx in regexes:
            for m in rx.finditer(text):
                idx = [i for i, (a, b) in enumerate(pos) if a < m.end() and b > m.start()]
                if idx:
                    res.append((idx[0], idx[-1], m.group(0)))
    return res


def bad_word_indices(words):
    """Welche Woerter (Index) ueberpiept werden muessen. Beachtet Schimpfwoerter, eigene Woerter, Ausnahmen und –
    wenn an – die Roblox-Regeln (Saetze wie „kill yourself“, Telefonnummern, Adressen, andere Plattformen)."""
    words = [(w or "").strip() for w in words]
    out = {i for i, w in enumerate(words) if is_bad_word(w)}
    if not words:
        return out
    # Japanisch/Chinesisch/Koreanisch: die Spracherkennung teilt Woerter oft in einzelne Zeichen („ク“ „ソ“) ->
    # Woerter ohne Leerzeichen aneinanderhaengen und darin suchen
    pos, text = [], ""
    for w in words:
        pos.append((len(text), len(text) + len(w)))
        text += w
    for m in NOSPACE_RE.finditer(text):
        out.update(i for i, (a, b) in enumerate(pos) if a < m.end() and b > m.start())
    custom_phrase_re, allow_phrase_re = _CUSTOM_PHRASE_RE, _ALLOW_PHRASE_RE   # EINMAL lesen (Thread-sicher)
    for a, b, _ in _phrase_hits(words, [custom_phrase_re, SWEAR_PHRASE_RE]):
        out.update(range(a, b + 1))
    if ROBLOX_RULES:
        for a, last, txt in _phrase_hits(words, [_RBX_PHRASE_RE]):
            out.update(range(a, last + 1))
            # bei persoenlichen Infos auch das, was danach kommt (Ort, Nummer, Name …)
            if _RBX_INFO_RE.search(txt):
                out.update(range(last + 1, min(len(words), last + 4)))
        # Telefonnummern & Co.: Ziffernfolgen ab 5 Ziffern (auch auf mehrere Woerter verteilt)
        run, cnt = [], 0
        for i, w in enumerate(words + [""]):
            d = len(_DIGITS.findall(w))
            if d and d >= len(re.sub(r"\W", "", w)) * 0.6:
                run.append(i)
                cnt += d
            else:
                if cnt >= 5:
                    out.update(run)
                run, cnt = [], 0
    # Ausnahmen gewinnen immer
    out = {i for i in out if not is_allowed(words[i])}
    for a, b, _ in _phrase_hits(words, [allow_phrase_re]):
        out.difference_update(range(a, b + 1))
    return out


def text_bad_spans(text):
    """Verbotene Stellen in einem Text (z. B. Songtext-Zeile): [(start, ende, wort)] – mit eigenen Woertern,
    Ausnahmen, Empfindlichkeit und Roblox-Regeln."""
    toks = [(m.start(), m.end(), m.group(0)) for m in re.finditer(r"\S+", text or "")]
    hit = bad_word_indices([t[2] for t in toks])
    return [toks[i] for i in sorted(hit)]


def _rx_words(rx, text):
    """Treffer einer Liste im Text (klein), ohne Woerter von der Ausnahmeliste.
    Geprueft wird nur das GANZE Wort (wie bei der Live-Zensur): Ausnahme „fuck“ gibt „fucking“ nicht frei."""
    out = set()
    if rx is None or not text:
        return out
    for m in rx.finditer(text):
        full = re.match(r"[\w'\-]*", text[m.start():]).group(0) or m.group(0)
        if not is_allowed(full):
            out.add(m.group(0).lower())
    return out


def lyric_bad_words(text, roblox=None):
    """(Schimpfwoerter inkl. eigener Woerter, Roblox-Woerter) in einem Songtext – Ausnahmen beachtet."""
    roblox = ROBLOX_RULES if roblox is None else roblox
    text = text or ""
    f = fold_word(text)
    custom_re, custom_phrase_re = _CUSTOM_RE, _CUSTOM_PHRASE_RE   # EINMAL lesen (Thread-sicher)
    swear = (_rx_words(BAD_RE, text) | {m.group(0) for m in NOSPACE_RE.finditer(text)}
             | _rx_words(SWEAR_PHRASE_RE, text.lower()) | _rx_words(SWEAR_PHRASE_RE, f) | _rx_words(custom_re, f) | _rx_words(custom_phrase_re, f)
             | _rx_words(custom_re, f.translate(_LEET)))   # eigene Woerter wie „a$$“ (Schluessel „ass“)
    if SENS == "streng":
        swear |= _rx_words(_STRICT_RE, f)
    rbx = set()
    if roblox:
        rbx = (_rx_words(_RBX_RE, text) | _rx_words(_RBX_PHRASE_RE, text.lower())) - swear
    return swear, rbx


def censor(w):
    return w[0] + "*" * (len(w) - 1) if len(w) > 1 else w


_TITLE_JUNK = r"clean|explicit|radio|edit|version|lyrics?|audio|video|official|visuali[sz]er|remaster(?:ed)?|hd|hq|4k|mv"


def _clean_title(name):
    name = re.sub(r"\((?:feat|ft|from|official|lyric|audio|video|prod)[^)]*\)", "", name, flags=re.I)
    name = re.sub(r"\[[^\]]*\]", "", name)
    # Klammern mit Zusaetzen wie (Clean Lyrics), (RADIO EDIT), (Clean - Lyrics), (Radio version)
    name = re.sub(r"\((?:[^)]*\b(?:" + _TITLE_JUNK + r")\b[^)]*)\)", "", name, flags=re.I)
    # Zusaetze ohne Klammern: "Maps Audio Clean Version", "... Lyrics - Maroon 5"
    name = re.sub(r"\b(?:clean version|radio edit|radio version|official (?:music )?video|lyric video|lyrics|audio|clean)\b",
                  "", name, flags=re.I)
    # "ft. Ludacris" ohne Klammern
    name = re.sub(r"\s(?:ft|feat)\.?\s[^-(]+", " ", name, flags=re.I)
    name = re.sub(r"\s+-\s*-\s+", " - ", name)
    return re.sub(r"\s+", " ", name).strip(" -_|")


def check_song(path):
    """Prueft einen Song auf nicht jugendfreien Inhalt. Rueckgabe: dict(flag=True/False/None, why=str)."""
    base = os.path.splitext(os.path.basename(path))[0]
    artist = title = ""
    explicit_tag = False
    if mutagen is not None:
        try:
            mf = mutagen.File(path)
            if mf is not None and mf.tags is not None:
                for k in list(mf.tags.keys()):
                    ku = str(k).upper()
                    v = mf.tags[k]
                    txt = str(v.text[0] if hasattr(v, "text") and v.text else v)
                    if "ADVISORY" in ku and txt.strip() in ("1", "4"):
                        explicit_tag = True
                    if ku in ("TPE1", "ARTIST", "\xa9ART") and not artist:
                        artist = txt
                    if ku in ("TIT2", "TITLE", "\xa9NAM") and not title:
                        title = txt
        except Exception:
            _log.debug("ignoriert", exc_info=True)
    title_raw = title
    if re.search(r"\bexplicit\b", base + " " + title, re.I) or explicit_tag:
        return dict(flag=True, why="als „Explicit“ gekennzeichnet")
    if not title:
        if " - " in base:
            artist, title = [x.strip() for x in base.split(" - ", 1)]
        else:
            title = base
    title = _clean_title(title)
    try:
        dur = sf.info(path).duration
    except Exception:
        dur = 0
    lyrics = None
    for q in ([f"{artist} {title}"] if artist else []) + [title, _clean_title(base)]:
        lyrics = _fetch_lyrics(q, dur)
        if lyrics is not None:
            break
    if lyrics is None:
        return dict(flag=None, why="Songtext nicht gefunden – bitte selbst prüfen")
    sw, rb = lyric_bad_words(lyrics, roblox=True)
    swear = sorted(sw)
    if re.search(r"\b(clean|radio edit|radio version|jugendfrei)\b", base + " " + title_raw, re.I):
        swear = []     # Clean-Version: Schimpfwoerter sind im Song schon raus (Songtext ist der vom Original)
    rbx = sorted(rb)
    hits = swear + (rbx if ROBLOX_RULES else [])
    info = dict(swear=bool(swear), rbx=[censor(h) for h in rbx[:8]])
    if hits:
        return dict(flag=True, why="im Songtext: " + ", ".join(censor(h) for h in hits[:6]), **info)
    return dict(flag=False, why="Songtext geprüft – nichts gefunden", **info)


def _fetch_lyrics(q, dur):
    if not q.strip():
        return None
    try:
        url = "https://lrclib.net/api/search?" + urllib.parse.urlencode({"q": q})
        req = urllib.request.Request(url, headers={"User-Agent": "CleanVC/1.0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.load(r)
    except Exception:
        return None
    best = None
    for item in data:
        if not item.get("plainLyrics") and not item.get("instrumental"):
            continue
        d = abs((item.get("duration") or 0) - dur) if dur else 0
        if d <= 5 and (best is None or d < best[0]):
            best = (d, item)
    if best is None and dur:
        # Plan B: Clean-/Radio-/Video-Versionen sind oft etwas laenger oder kuerzer.
        # Dann den naechstliegenden nehmen – aber nur, wenn Titel UND Kuenstler im Suchtext vorkommen.
        ql = q.lower()
        for item in data:
            if not item.get("plainLyrics") or item.get("instrumental"):
                continue
            tn, an = (item.get("trackName") or "").lower(), (item.get("artistName") or "").lower()
            if not tn or tn not in ql or not any(a.strip() and a.strip() in ql for a in re.split(r"[,&]| feat\.? | x ", an)):
                continue
            d = abs((item.get("duration") or 0) - dur)
            if d <= 45 and (best is None or d < best[0]):
                best = (d, item)
    if best is None:
        return None
    return "" if best[1].get("instrumental") else best[1]["plainLyrics"]


# ───────────────────────────── Audio-Bausteine ─────────────────────────────

class Ring:
    """Thread-sicherer Ringpuffer zwischen zwei Audio-Streams."""

    def __init__(self, size, ch):
        self.buf = np.zeros((size, ch), np.float32)
        self.size, self.ch = size, ch
        self.r = self.w = self.n = 0
        self.lock = threading.Lock()

    def write(self, x):
        x = np.asarray(x, np.float32).reshape(-1, self.ch)
        with self.lock:
            m = len(x)
            if m >= self.size:
                x, m = x[-self.size:], self.size
            end = self.w + m
            if end <= self.size:
                self.buf[self.w:end] = x
            else:
                k = self.size - self.w
                self.buf[self.w:] = x[:k]
                self.buf[:m - k] = x[k:]
            self.w = end % self.size
            self.n += m
            if self.n > self.size:
                self.r = (self.r + self.n - self.size) % self.size
                self.n = self.size

    def read(self, m, max_latency):
        out = np.zeros((m, self.ch), np.float32)
        with self.lock:
            if self.n > max_latency:  # zu viel Verzoegerung -> alte Samples verwerfen
                drop = self.n - max_latency // 2
                self.r = (self.r + drop) % self.size
                self.n -= drop
            k = min(m, self.n)
            end = self.r + k
            if end <= self.size:
                out[:k] = self.buf[self.r:end]
            else:
                j = self.size - self.r
                out[:j] = self.buf[self.r:]
                out[j:k] = self.buf[:k - j]
            self.r = end % self.size
            self.n -= k
        return out


class _ReportMixin:
    def _report(self, a, word, prob):
        """Jedes gepiepte Wort genau einmal melden (die Fenster ueberlappen sich, daher Doppelte filtern)."""
        cb = self.on_hit
        if cb is None:
            return
        key = a // (SR // 2)
        if key in self._reported or key - 1 in self._reported or key + 1 in self._reported:
            return
        self._reported.append(key)
        del self._reported[:-64]
        try:
            cb(self.name, word.strip(), prob >= 0.6)
        except Exception:
            _log.debug("Zensur-Meldung", exc_info=True)


class LiveCensor(_ReportMixin):
    """Ringpuffer fuer App-/Discord-Ton mit Live-Zensur.
    Aus: verhaelt sich wie ein normaler Ring (kaum Verzoegerung).
    An: haelt den Ton ein paar Sekunden zurueck, eine Spracherkennung hoert mit und
        ueberpiept Schimpfwoerter, BEVOR sie rausgehen."""

    HOT = ("fuck", "fucking", "shit", "bitch", "nigga", "motherfucker", "dick", "pussy", "ass",
           "Scheiße", "Fotze", "Hurensohn", "Wichser", "Schlampe", "Fick")

    def __init__(self, seconds=40, model="small", win=6.0, step=1.5, gate=0.003, pad=(0.15, 0.2), vad=False, name="",
                 min_prob=0.0):
        self.model_name, self.win_s, self.step_s, self.gate, self.vad = model, win, step, gate, vad
        self.min_prob = min_prob     # Empfindlichkeit: nur Woerter piepen, bei denen die Erkennung so sicher ist (0–1)
        self.name = name             # z. B. "Mikro" – fuer den Zensur-Verlauf
        self.on_hit = None           # Funktion(name, wort, sicher): wird bei jedem gepiepten Wort gerufen
        self._reported = []
        self.pad_pre, self.pad_post = pad      # Sicherheitsabstand um das Wort (Zeitstempel sind nicht exakt)
        self.size = SR * seconds
        self.buf = np.zeros((self.size, 2), np.float32)
        self.wabs = 0
        self.rabs = 0
        self.lock = threading.Lock()
        self.enabled = False
        self.delay = 5.0
        self.filling = False
        self.cuts = []
        self.mode, self.freq, self.vol = "beep", 1000.0, 0.5
        self.sound = None             # eigener Zensur-Sound (mono, 48 kHz)
        self.status = "aus"
        self.count = 0
        self.late = 0                 # Woerter, die (teilweise) zu spaet erkannt wurden
        self.took = 0.0               # wie lange die letzte Erkennung gedauert hat (s)
        self._late_seen = set()
        self.slow = False
        self._thread = None

    # --- Ring-Schnittstelle ---
    def write(self, x):
        x = np.asarray(x, np.float32).reshape(-1, 2)
        m = len(x)
        if m >= self.size:
            x, m = x[-self.size:], self.size
        with self.lock:
            i = self.wabs % self.size
            end = i + m
            if end <= self.size:
                self.buf[i:end] = x
            else:
                k = self.size - i
                self.buf[i:] = x[:k]
                self.buf[:m - k] = x[k:]
            self.wabs += m

    def _get(self, a, m):
        i = a % self.size
        end = i + m
        if end <= self.size:
            return self.buf[i:end].copy()
        k = self.size - i
        return np.concatenate([self.buf[i:], self.buf[:m - k]])

    def read(self, m, max_latency):
        out = np.zeros((m, 2), np.float32)
        with self.lock:
            lag = int(self.delay * SR) if self.enabled else max_latency // 2
            avail = self.wabs - self.rabs
            if self.enabled and self.filling:
                if avail < lag:
                    return out            # Puffer fuellt sich noch (einmalig ~5 s nach dem Einschalten)
                self.filling = False
            if avail > lag + (SR // 2 if self.enabled else max_latency // 2):
                self.rabs = self.wabs - lag   # zu weit hinten -> aufholen
                avail = lag
            k = min(m, max(0, avail))
            if k:
                out[:k] = self._get(self.rabs, k)
            a0, a1 = self.rabs, self.rabs + k
            self.rabs += k
            cuts = [c for c in self.cuts if c[1] > a0]
            self.cuts = cuts
        for s0, s1 in cuts:
            if s0 >= a1:
                continue
            i0, i1 = max(0, s0 - a0), min(k, s1 - a0)
            if i1 <= i0:
                continue
            if self.mode == "silence":
                out[i0:i1] = 0
                f = int(0.01 * SR)            # 10 ms weiche Kanten, damit es nicht knackt
                if i0 > 0:
                    j = max(0, i0 - f)
                    out[j:i0] *= np.linspace(1, 0, i0 - j, dtype=np.float32)[:, None]
                if i1 < k:
                    j = min(k, i1 + f)
                    out[i1:j] *= np.linspace(0, 1, j - i1, dtype=np.float32)[:, None]
            elif self.mode == "sound" and self.sound is not None and len(self.sound):
                off = (a0 + i0) - s0          # Position innerhalb des Schimpfworts
                idx = (np.arange(off, off + (i1 - i0)) % len(self.sound))
                out[i0:i1] = (self.sound[idx] * self.vol * 1.6)[:, None]
            else:
                t = (np.arange(a0 + i0, a0 + i1) / SR)
                out[i0:i1] = (self.vol * np.sin(2 * np.pi * self.freq * t)).astype(np.float32)[:, None]
        return out

    def hot_words(self):
        """Woerter, auf die die Spracherkennung besonders achten soll (inkl. eigener Woerter)."""
        lang_hot = HOT_BY_LANG.get(getattr(self, "lang", "") or "", [])[:15]
        return " ".join(list(self.HOT) + lang_hot + [w for w in CUSTOM_WORDS if " " not in w][:20])

    def pick_hits(self, words, start_abs=0):
        """Erkannte Woerter -> [(start, ende, wort, sicherheit)], die gepiept werden muessen.
        Bei „locker“ (min_prob) werden unsichere Erkennungen ausgelassen."""
        new = []
        hit = bad_word_indices([w.word for w in words])
        for k, w in enumerate(words):
            prob = getattr(w, "probability", 1.0)
            prob = 1.0 if prob is None else float(prob)
            if k in hit and prob >= self.min_prob:
                a = start_abs + int((w.start - self.pad_pre) * SR)
                b = start_abs + int((w.end + self.pad_post) * SR)
                new.append((a, b, w.word, prob))
        return new

    # --- Steuerung ---
    def set_enabled(self, on, progress=lambda m: None):
        with self.lock:
            if on and not self.enabled:
                self.filling = True
                self.rabs = self.wabs
                self.count = self.late = 0
                self.took = 0.0
                self._late_seen = set()
            if not on:
                self.cuts = []
                self.rabs = self.wabs
            self.enabled = on
        if on and (self._thread is None or not self._thread.is_alive()):
            self._thread = threading.Thread(target=self._worker, args=(progress,), daemon=True)
            self._thread.start()
        self.status = "startet …" if on else "aus"

    def _worker(self, progress):
        import time as _t
        try:
            self.status = "lade Spracherkennung …"
            model = _whisper_model(lambda m: setattr(self, "status", m), self.model_name)
        except Exception as e:
            self.status = f"Fehler: {e}"
            self.enabled = False
            return
        self.status = "aktiv"
        last = self.wabs
        win, step = int(self.win_s * SR), int(self.step_s * SR)
        while self.enabled:
            try:
                if self.wabs - last < step:
                    _t.sleep(0.15)
                    continue
                last = self.wabs
                n = min(win, last, self.size - SR)
                with self.lock:
                    chunk = self._get(last - n, n)
                start_abs = last - n
                mono = chunk.mean(axis=1)
                if float(np.sqrt(np.mean(mono ** 2))) < self.gate:
                    continue
                g = np.gcd(SR, 16000)
                m16 = signal.resample_poly(mono, 16000 // g, SR // g).astype(np.float32)
                t0 = _t.time()
                try:
                    # schnell: keine Wiederholungs-Versuche (temperature fallback), kurze Ausgabe, kein Rauschen auswerten
                    kw = dict(word_timestamps=True, beam_size=1, best_of=1, temperature=0.0,
                              condition_on_previous_text=False, compression_ratio_threshold=None,
                              log_prob_threshold=None, no_speech_threshold=None, max_new_tokens=60,
                              hotwords=self.hot_words(), vad_filter=self.vad,
                              vad_parameters=dict(min_silence_duration_ms=150, speech_pad_ms=150))
                    try:
                        segs, info = model.transcribe(m16, **kw)
                        words = [w for sg in segs for w in (sg.words or [])]
                    except TypeError:          # aeltere faster-whisper-Version
                        for k in ("max_new_tokens", "hotwords", "vad_parameters"):
                            kw.pop(k, None)
                        segs, info = model.transcribe(m16, **kw)
                        words = [w for sg in segs for w in (sg.words or [])]
                    # zuletzt sicher erkannte Sprache merken -> deren Schimpfwoerter bevorzugt hoeren
                    if words and getattr(info, "language_probability", 0) >= 0.8:
                        self.lang = info.language
                except Exception as e:
                    self.status = f"Fehler: {e}"
                    continue
                took = _t.time() - t0
                self.took = took if not self.took else self.took * 0.7 + took * 0.3
                self.slow = self.took > max(0.3, self.delay - self.step_s - 0.8)
                try:
                    new = self.pick_hits(words, start_abs)
                except Exception:
                    _log.exception("Live-Zensur: pick_hits fehlgeschlagen")
                    new = []
                if new:
                    with self.lock:
                        for a, b, word, prob in new:
                            key = a // (SR // 2)  # jedes Wort nur einmal als "zu spaet" zaehlen
                            if b <= self.rabs:
                                if key not in self._late_seen:
                                    self._late_seen.add(key)
                                    self.late += 1
                                continue          # zu spaet erkannt (schon gespielt)
                            if a < self.rabs and key not in self._late_seen:
                                self._late_seen.add(key)
                                self.late += 1    # Anfang schon gespielt -> nur Rest wird ueberpiept
                            dup = any(a < c1 and b > c0 for c0, c1 in self.cuts)
                            if dup:
                                # gleiches Wort nochmal erkannt -> Bereich NICHT immer weiter vergroessern
                                # (sonst wird aus einem kurzen Piep ein 2-Sekunden-Piep)
                                maxlen = int(1.2 * SR)
                                self.cuts = [(max(min(a, c0), c1 - maxlen), min(max(b, c1), c0 + maxlen))
                                             if (a < c1 and b > c0) else (c0, c1) for c0, c1 in self.cuts]
                            if not dup:
                                self.cuts.append((a, b))
                                self.count += 1
                                self._report(a, word, prob)   # nur wirklich gepiepte Woerter in den Verlauf
                spd = f" · Erkennung {self.took:.1f} s"
                if self.slow:
                    self.status = f"aktiv – PC zu langsam{spd} → Verzögerung auf {self.took + self.step_s + 0.8:.1f} s stellen"
                elif self.late:
                    self.status = f"aktiv{spd} – {self.late}× zu spät erkannt"
                else:
                    self.status = "aktiv" + spd

            except Exception as e:   # ein Fehler darf die Live-Zensur nicht still beenden
                _log.exception("Live-Zensur: Fehler im Erkennungs-Durchlauf")
                self.status = f"aktiv – Fehler: {e}"
                _t.sleep(0.3)


class PitchShifter:
    """Echtzeit-Pitch-Shift (Delay-Line mit zwei ueberblendeten Leseköpfen)."""

    def __init__(self, win_ms=45):
        self.W = int(SR * win_ms / 1000)
        self.size = 1 << 15
        self.buf = np.zeros(self.size, np.float32)
        self.w = 0
        self.phase = 0.0
        self.ratio = 1.0

    def process(self, x):
        n = len(x)
        ar = np.arange(n)
        self.buf[(self.w + ar) % self.size] = x
        if abs(self.ratio - 1.0) < 1e-3:
            self.w = (self.w + n) % self.size
            return x
        step = (1.0 - self.ratio) / self.W
        ph = (self.phase + step * np.arange(1, n + 1)) % 1.0
        self.phase = float(ph[-1])
        out = np.zeros(n, np.float32)
        for off in (0.0, 0.5):
            p = (ph + off) % 1.0
            pos = self.w + ar - (2.0 + p * self.W)
            i0 = np.floor(pos).astype(np.int64)
            f = (pos - i0).astype(np.float32)
            a = self.buf[i0 % self.size]
            b = self.buf[(i0 + 1) % self.size]
            out += (a + (b - a) * f) * (np.sin(np.pi * p) ** 2).astype(np.float32)
        self.w = (self.w + n) % self.size
        return out


class VoiceFX:
    EFFECTS = ["Normal", "Tief (Monster)", "Etwas tiefer", "Hoch (Chipmunk)", "Etwas hoeher", "Anime",
               "Daemon", "Alien", "Roboter", "Funkgeraet", "Telefon", "Echo", "Halle", "Stadion"]

    def __init__(self):
        self.effect = "Normal"
        self.ps = PitchShifter()
        self.rob_t = 0.0
        b, a = (np.array(v) for v in _BP_400_3200)
        self.rb, self.ra = b, a
        self.rzi = np.zeros(max(len(a), len(b)) - 1)
        self.ebuf = np.zeros(SR * 2, np.float32)
        self.ew = 0
        self.big = np.zeros(SR * 3, np.float32)
        self.bw = 0

    def set(self, name):
        self.effect = name
        self.ps.ratio = {"Tief (Monster)": 0.70, "Etwas tiefer": 0.86, "Hoch (Chipmunk)": 1.55,
                         "Etwas hoeher": 1.18, "Anime": 1.32, "Daemon": 0.62, "Alien": 1.12}.get(name, 1.0)
        self.big = np.zeros(SR * 3, np.float32)
        self.bw = 0

    def process(self, x):
        e = self.effect
        if self.ps.ratio != 1.0:
            y = self.ps.process(x)
            if e == "Daemon":           # tief + rau
                return (np.tanh(y * 3.0) * 0.5).astype(np.float32)
            if e == "Alien":            # leicht hoeher + schnelles Flattern
                n = len(y)
                t = self.rob_t + np.arange(n) / SR
                self.rob_t = (self.rob_t + n / SR) % 1.0
                return (y * (0.6 + 0.4 * np.sin(2 * np.pi * 9 * t))).astype(np.float32)
            return y
        if e == "Telefon":
            y, self.rzi = signal.lfilter(self.rb, self.ra, x, zi=self.rzi)
            return (np.clip(y * 2.2, -0.6, 0.6)).astype(np.float32)
        if e == "Stadion":                # grosser Hall: mehrere Reflexionen
            n, size = len(x), len(self.big)
            idx = (self.bw + np.arange(n)) % size
            y = x.copy()
            for d, g in ((0.11, 0.5), (0.23, 0.38), (0.41, 0.28), (0.67, 0.18)):
                y = y + g * self.big[(idx - int(SR * d)) % size]
            self.big[idx] = x + 0.3 * self.big[(idx - int(SR * 0.53)) % size]
            self.bw = (self.bw + n) % size
            return (y * 0.6).astype(np.float32)
        if e == "Roboter":
            n = len(x)
            t = self.rob_t + np.arange(n) / SR
            self.rob_t = (self.rob_t + n / SR) % 1.0
            return (0.25 * x + 1.4 * x * np.sin(2 * np.pi * 70 * t)).astype(np.float32)
        if e == "Funkgeraet":
            y, self.rzi = signal.lfilter(self.rb, self.ra, x, zi=self.rzi)
            return (np.tanh(y * 5) * 0.45).astype(np.float32)
        if e in ("Echo", "Halle"):
            d = int(SR * (0.28 if e == "Echo" else 0.07))
            fb = 0.45 if e == "Echo" else 0.6
            n, size = len(x), len(self.ebuf)
            idx = (self.ew + np.arange(n)) % size
            y = x + fb * self.ebuf[(idx - d) % size]
            self.ebuf[idx] = y
            self.ew = (self.ew + n) % size
            return (y * 0.75).astype(np.float32)
        return x


class Limiter:
    """Verhindert Uebersteuern/Knacksen (schnelle Attack, langsame Release)."""

    def __init__(self, ceiling=0.97):
        self.g = 1.0
        self.ceiling = ceiling

    def process(self, x):
        peak = float(np.max(np.abs(x))) if len(x) else 0.0
        target = min(1.0, self.ceiling / peak) if peak > 0 else 1.0
        new = target if target < self.g else self.g + (target - self.g) * 0.05
        ramp = np.linspace(self.g, new, len(x), dtype=np.float32)[:, None]
        self.g = new
        return np.clip(x * ramp, -0.99, 0.99)


class Compressor:
    """Macht Musik dichter/lauter (Lautheits-Boost), der Limiter faengt danach die Spitzen ab."""

    def __init__(self, target=0.45, max_gain=6.0):
        self.env = 0.1
        self.g = 1.0
        self.target = target
        self.max_gain = max_gain

    def process(self, x):
        rms = float(np.sqrt(np.mean(x ** 2))) + 1e-6
        # langsam regeln (ca. 0,3 s rauf / 1,5 s runter) -> kein "Pumpen" mehr
        self.env += (rms - self.env) * (0.04 if rms > self.env else 0.008)
        want = min(self.max_gain, max(0.5, self.target / self.env)) if self.env > 0.003 else self.g
        new = self.g + (want - self.g) * 0.02
        ramp = np.linspace(self.g, new, len(x), dtype=np.float32)[:, None]
        self.g = new
        return x * ramp


class SfxPlayer:
    """Soundboard wie bei Voicemod: mehrere Sounds gleichzeitig, Loop, Stopp-Modi."""

    def __init__(self):
        self.lock = threading.Lock()
        self.active = []   # [key, data, pos, loop]
        self.cache = {}
        self.volume = 0.9

    def load(self, path):
        if path not in self.cache:
            data, sr = sf.read(path, dtype="float32", always_2d=True)
            if data.shape[1] == 1:
                data = np.repeat(data, 2, axis=1)
            data = data[:, :2]
            if sr != SR:
                g = np.gcd(sr, SR)
                data = signal.resample_poly(data, SR // g, sr // g, axis=0).astype(np.float32)
            pk = float(np.max(np.abs(data))) + 1e-9
            self.cache[path] = np.ascontiguousarray(data * (0.9 / pk), np.float32)
        return self.cache[path]

    def segment(self, path, start=0.0, end=None):
        data = self.load(path)
        a = max(0, int((start or 0) * SR))
        b = len(data) if not end else min(len(data), int(end * SR))
        seg = data[a:b] if b > a else data
        n = min(len(seg) // 2, int(0.01 * SR))  # 10 ms ein-/ausblenden gegen Knacksen
        if n > 1:
            seg = seg.copy()
            ramp = np.linspace(0, 1, n, dtype=np.float32)[:, None]
            seg[:n] *= ramp
            seg[-n:] *= ramp[::-1]
        return seg

    def play(self, path, start=0.0, end=None, loop=False, key=None, exclusive=False):
        seg = self.segment(path, start, end)
        with self.lock:
            if exclusive:
                self.active.clear()
            self.active.append([key or path, seg, 0, bool(loop)])

    def is_playing(self, key):
        with self.lock:
            return any(a[0] == key for a in self.active)

    def stop_key(self, key):
        with self.lock:
            self.active = [a for a in self.active if a[0] != key]

    def playing_keys(self):
        with self.lock:
            return {a[0] for a in self.active}

    def stop(self):
        with self.lock:
            self.active.clear()

    def play_array(self, data, key="array", exclusive=True):
        """Fertige Samples abspielen (Mono oder Stereo, schon in SR) – z. B. die Mikro-Testaufnahme."""
        data = np.asarray(data, np.float32)
        if data.ndim == 1:
            data = np.repeat(data[:, None], 2, axis=1)
        data = np.ascontiguousarray(data[:, :2])
        with self.lock:
            if exclusive:
                self.active.clear()
            self.active.append([key, data, 0, False])

    def render(self, n):
        out = np.zeros((n, 2), np.float32)
        with self.lock:
            keep = []
            for item in self.active:
                key, data, pos, loop = item
                got = 0
                while got < n:
                    chunk = data[pos:pos + (n - got)]
                    out[got:got + len(chunk)] += chunk
                    got += len(chunk)
                    pos += len(chunk)
                    if pos >= len(data):
                        if loop and len(data) > 0:
                            pos = 0
                        else:
                            break
                item[2] = pos
                if loop or pos < len(data):
                    keep.append(item)
            self.active = keep
        return out * self.volume


def _peak(f0, gain_db, q=0.9):
    """Biquad-Glockenfilter (Mitten) nach RBJ-Cookbook."""
    A = 10 ** (gain_db / 40)
    w0 = 2 * np.pi * f0 / SR
    alpha = np.sin(w0) / (2 * q)
    cw = np.cos(w0)
    b = [1 + alpha * A, -2 * cw, 1 - alpha * A]
    a = [1 + alpha / A, -2 * cw, 1 - alpha / A]
    return np.array(b) / a[0], np.array(a) / a[0]


class MusicEQ:
    """3-Band-Equalizer nur fuer die Musik (Bass 100 Hz, Mitten 1 kHz, Hoehen 6 kHz)."""

    def __init__(self):
        self.bass = self.mid = self.treble = 0.0
        self._key = None
        self.f = []

    def _update(self):
        key = (self.bass, self.mid, self.treble)
        if key == self._key:
            return
        self._key = key
        self.f = []
        for g, mk in ((self.bass, lambda g: _shelf(100, g, "low")), (self.mid, lambda g: _peak(1000, g)),
                      (self.treble, lambda g: _shelf(6000, g, "high"))):
            if abs(g) > 0.1:
                b, a = mk(g)
                self.f.append([b, a, np.zeros((2, 2))])

    def process(self, x):
        self._update()
        if not self.f:
            return x
        for st in self.f:
            x, st[2] = signal.lfilter(st[0], st[1], x, axis=0, zi=st[2])
        return x.astype(np.float32)


def _lp2(fc):
    w = np.tan(np.pi * fc / SR)
    k = 1 / (1 + np.sqrt(2) * w + w * w)
    b = np.array([w * w * k, 2 * w * w * k, w * w * k])
    a = np.array([1.0, 2 * (w * w - 1) * k, (1 - np.sqrt(2) * w + w * w) * k])
    return b, a


_LP_160 = _lp2(160)


class MusicFX:
    """Musik-Effekte, frei kombinierbar: Tempo (Slowed/Nightcore), Hall, Bass-Boost, Karaoke, Echo, Tonhoehe.

    Alte API bleibt: fx.mode = "slowed" usw. setzt ein fertiges Preset; fx.mode liest den passenden
    Preset-Namen zurueck ("custom", wenn eine eigene Mischung aktiv ist)."""
    MODES = {"normal": "Normal", "slowed": "Slowed + Reverb", "nightcore": "Nightcore",
             "bass": "Bass-Boost", "karaoke": "Karaoke (ohne Gesang)"}
    CUSTOM = "custom"
    TEMPOS = {"normal": 1.0, "slowed": 0.85, "nightcore": 1.22}
    DEFAULT = {"tempo": "normal", "reverb": False, "reverb_mix": 45, "bass": False, "bass_db": 9,
               "karaoke": False, "echo": False, "echo_ms": 300, "echo_fb": 35, "echo_mix": 40,
               "pitch": False, "pitch_st": 2}
    PRESETS = {"normal": {}, "slowed": {"tempo": "slowed", "reverb": True, "reverb_mix": 45},
               "nightcore": {"tempo": "nightcore"}, "bass": {"bass": True, "bass_db": 9},
               "karaoke": {"karaoke": True}}
    # (min, max) fuer Zahlen-Regler
    RANGES = {"reverb_mix": (0, 100), "bass_db": (0, 12), "echo_ms": (120, 600), "echo_fb": (0, 70),
              "echo_mix": (0, 100), "pitch_st": (-4, 4)}

    def __init__(self):
        self.guard = False                       # Roblox-Schutz: Effekte duerfen nicht lauter machen
        self._gg = 1.0
        self._buf = np.zeros(SR, np.float32)     # (alt, ungenutzt; bleibt fuer Kompatibilitaet)
        self._combs = [(1557, 0.80), (1617, 0.79), (1491, 0.81), (1422, 0.82)]
        self._ap = [(556, 0.5), (441, 0.5)]
        self._reset_reverb()
        self._bass_db = None
        self._bz = np.zeros((2, 2))
        self._kz = np.zeros((2, 1))
        self._eb = np.zeros((SR, 2), np.float32)     # Echo-Ringpuffer (1 s reicht fuer max. 600 ms)
        self._ew = 0
        self._ps = None                               # Tonhoehe: zwei PitchShifter (links/rechts), erst bei Bedarf
        self._live = set()                            # Effekte, deren Verlauf gerade "warm" ist
        self.state = dict(self.DEFAULT)

    # ── Zustand ──
    @classmethod
    def clean_state(cls, d):
        """Macht aus beliebigen (auch kaputten/alten) Daten einen gueltigen Effekt-Zustand."""
        s = dict(cls.DEFAULT)
        if isinstance(d, str):
            d = cls.PRESETS.get(d, {})
        if not isinstance(d, dict):
            return s
        if d.get("tempo") in cls.TEMPOS:
            s["tempo"] = d["tempo"]
        for k in ("reverb", "bass", "karaoke", "echo", "pitch"):
            if k in d:
                s[k] = bool(d[k])
        for k, (lo, hi) in cls.RANGES.items():
            try:
                v = float(d[k])
                if math.isfinite(v):                  # kein NaN/Infinity
                    s[k] = min(hi, max(lo, v))
            except (KeyError, TypeError, ValueError, OverflowError):
                pass
        return s

    def get_state(self):
        return dict(self.state)

    def set_state(self, d):
        self.state = self.clean_state(d)

    def set(self, key, value):
        """Einen einzelnen Wert aendern (z. B. fx.set("echo", True), fx.set("bass_db", 6))."""
        s = dict(self.state)
        s[key] = value
        if key == "tempo" and value not in self.TEMPOS:
            s[key] = "normal"
        self.state = self.clean_state(s)

    @property
    def mode(self):
        for k, p in self.PRESETS.items():
            if self.state == self.clean_state(p):
                return k
        return "normal" if not self.active else self.CUSTOM

    @mode.setter
    def mode(self, m):
        self.state = self.clean_state(self.PRESETS.get(m, {}))

    @property
    def active(self):
        s = self.state
        return (s["tempo"] != "normal" or s["karaoke"] or (s["reverb"] and s["reverb_mix"] > 0)
                or (s["bass"] and s["bass_db"] > 0) or (s["echo"] and s["echo_mix"] > 0)
                or (s["pitch"] and round(s["pitch_st"] * 2) != 0))

    def describe(self):
        """Kurzer Text fuer die Statuszeile, z. B. "Slowed + Hall 45 % + Echo"."""
        m = self.mode
        if m in self.MODES:
            return self.MODES[m]
        s, parts = self.state, []
        if s["tempo"] != "normal":
            parts.append(self.MODES[s["tempo"]].split(" ")[0])
        if s["reverb"]:
            parts.append(f"Hall {int(s['reverb_mix'])} %")
        if s["bass"]:
            parts.append(f"Bass +{int(s['bass_db'])} dB")
        if s["karaoke"]:
            parts.append("Karaoke")
        if s["echo"]:
            parts.append("Echo")
        if s["pitch"]:
            parts.append(f"Tonhöhe {s['pitch_st']:+g}")
        return " + ".join(parts) or "Normal"

    @property
    def rate(self):
        return self.TEMPOS.get(self.state["tempo"], 1.0)

    # ── Bausteine ──
    def _reset_reverb(self):
        self._cb = [np.zeros(d, np.float32) for d, _ in self._combs]
        self._apx = [np.zeros(d, np.float32) for d, _ in self._ap]
        self._apy = [np.zeros(d, np.float32) for d, _ in self._ap]

    def _warm(self, name, on):
        """True, wenn der Effekt gerade erst eingeschaltet wurde (dann alten Verlauf leeren)."""
        if not on:
            self._live.discard(name)
            return False
        if name in self._live:
            return False
        self._live.add(name)
        return True

    def _reverb(self, x):
        out = np.zeros_like(x)
        step = 400
        for i in range(0, len(x), step):
            xi = x[i:i + step]
            k = len(xi)
            acc = np.zeros(k, np.float32)
            for j, (d, g) in enumerate(self._combs):
                b = self._cb[j]
                y = xi + g * b[:k]
                self._cb[j] = np.concatenate((b[k:], y)) if k < d else y[-d:]
                acc += y
            y = acc * 0.25
            for j, (d, g) in enumerate(self._ap):
                bx, by = self._apx[j], self._apy[j]
                o = -g * y + bx[:k] + g * by[:k]
                self._apx[j] = np.concatenate((bx[k:], y))
                self._apy[j] = np.concatenate((by[k:], o))
                y = o
            out[i:i + k] = y
        return out

    def _echo(self, x, ms, fb, mix):
        """Echo mit Rueckkopplung: Ringpuffer, blockweise vektorisiert (Teilbloecke <= Verzoegerung)."""
        D = max(1, int(SR * ms / 1000))
        size = len(self._eb)
        out = np.empty_like(x)
        for i in range(0, len(x), D):
            xi = x[i:i + D]
            idx = (self._ew + np.arange(len(xi))) % size
            d = self._eb[(idx - D) % size]
            self._eb[idx] = xi + fb * d
            out[i:i + len(xi)] = xi + mix * d
            self._ew = (self._ew + len(xi)) % size
        return out

    def _pitch(self, x, st):
        if self._ps is None:
            self._ps = [PitchShifter(win_ms=60), PitchShifter(win_ms=60)]
        r = float(2.0 ** (st / 12.0))
        cols = []
        for c, ps in enumerate(self._ps):
            ps.ratio = r
            cols.append(ps.process(np.ascontiguousarray(x[:, c])))
        return np.stack(cols, axis=1)

    def process(self, chunk):
        if chunk is None:
            return chunk
        s = self.state
        on_k = s["karaoke"]
        on_p = s["pitch"] and round(s["pitch_st"] * 2) != 0
        on_b = s["bass"] and s["bass_db"] > 0
        on_e = s["echo"] and s["echo_mix"] > 0
        on_r = s["reverb"] and s["reverb_mix"] > 0
        if self._warm("pitch", on_p):
            self._ps = None
        if self._warm("bass", on_b):
            self._bz = np.zeros((2, 2))
        if self._warm("echo", on_e):
            self._eb[:] = 0
        if self._warm("reverb", on_r):
            self._reset_reverb()
        if self._warm("karaoke", on_k):
            self._kz = np.zeros((2, 1))
        if not (on_k or on_p or on_b or on_e or on_r):
            return chunk
        y = chunk
        if on_k:
            side = (y[:, 0] - y[:, 1]) * 0.5
            mid = (y[:, 0] + y[:, 1]) * 0.5
            b, a = _LP_160
            low, self._kz[:, 0] = signal.lfilter(b, a, mid, zi=self._kz[:, 0])
            k = (side * 1.4 + low).astype(np.float32)
            y = np.stack([k, k], axis=1)
        if on_p:
            y = self._pitch(y, s["pitch_st"])
        if on_b:
            db = float(s["bass_db"])
            if db != self._bass_db:
                self._bass = _shelf(100, db, "low")
                self._bass_db = db
            y, self._bz = signal.lfilter(self._bass[0], self._bass[1], y, axis=0, zi=self._bz)
            y = y * (1.0 - db / 36.0)
        if on_e:
            y = self._echo(np.asarray(y, np.float32), s["echo_ms"], s["echo_fb"] / 100.0, s["echo_mix"] / 100.0)
        if on_r:
            mix = s["reverb_mix"] / 100.0
            wet = self._reverb(y.mean(axis=1).astype(np.float32))
            y = y * (1.0 - mix * 0.444) + wet[:, None] * mix
        y = np.asarray(y, np.float32)
        if self.guard:
            # Roblox-Schutz: Effekte duerfen die Musik nicht lauter machen als ohne Effekt
            rin = float(np.sqrt(np.mean(chunk * chunk)))
            rout = float(np.sqrt(np.mean(y * y)))
            want = min(1.0, rin / rout) if rout > 1e-6 and rin > 1e-6 else 1.0
            self._gg = want if want < self._gg else self._gg * 0.8 + want * 0.2
            if self._gg < 0.999:
                y = y * self._gg
        return y


def fx_presets_to_json(presets):
    """Eigene Effekt-Presets als JSON-Text (fuer Export)."""
    import json
    data = {n: MusicFX.clean_state(s) for n, s in (presets or {}).items() if str(n).strip()}
    return json.dumps({"cleanvc_fx_presets": 1, "presets": data}, ensure_ascii=False, indent=2)


def fx_presets_from_json(text):
    """Liest exportierte Presets ein. Erlaubt auch {Name: Zustand} oder einen einzelnen Zustand.
    Gibt {Name: Zustand} zurueck; wirft ValueError bei unbrauchbaren Daten."""
    import json
    try:
        d = json.loads(text)
    except Exception as ex:
        raise ValueError("Keine gültige JSON-Datei") from ex
    if not isinstance(d, dict):
        raise ValueError("Unbekanntes Format")
    if isinstance(d.get("presets"), dict):
        d = d["presets"]
    elif any(k in MusicFX.DEFAULT for k in d):
        d = {"Importiert": d}
    out = {}
    for n, s in d.items():
        if isinstance(s, dict) and str(n).strip():
            out[str(n).strip()[:40]] = MusicFX.clean_state(s)
    if not out:
        raise ValueError("Keine Presets in der Datei gefunden")
    return out


# ── Soundboard-Seiten (Boards) ──
ALL_BOARD = "Alle"
DEFAULT_BOARDS = {"Memes": [], "Roblox": []}


def clean_boards(d):
    """cfg "sound_boards" pruefen: {Board: [Soundnamen]} (ohne "Alle", ohne Doppelte)."""
    if not isinstance(d, dict):
        return {k: list(v) for k, v in DEFAULT_BOARDS.items()}
    out = {}
    for name, items in d.items():
        name = str(name).strip()
        if not name or name == ALL_BOARD:
            continue
        seen = []
        for s in items if isinstance(items, (list, tuple)) else []:
            if isinstance(s, str) and s not in seen:
                seen.append(s)
        out[name] = seen
    return out


def board_indices(sounds, boards, active):
    """Indizes der Sounds, die im Board `active` liegen ("Alle" / unbekanntes Board = alle)."""
    if active == ALL_BOARD or active not in (boards or {}):
        return list(range(len(sounds)))
    names = set(boards[active])
    return [i for i, s in enumerate(sounds) if s.get("name") in names]


def boards_rename_sound(boards, old, new):
    for items in boards.values():
        for j, s in enumerate(items):
            if s == old:
                items[j] = new
        seen = []
        items[:] = [s for s in items if not (s in seen or seen.append(s))]


def boards_remove_sound(boards, name, sounds=()):
    """Sound aus allen Boards nehmen (nur, wenn kein anderer Sound gleich heisst)."""
    if any(s.get("name") == name for s in sounds):
        return
    for items in boards.values():
        while name in items:
            items.remove(name)


# ── Spiel-Profile (pro erkanntem Spiel: Playlist, Board, Lautstaerke, Effekt, Modus) ──
GAME_TARGETS = ("roblox", "discord")
FX_PRESET_PREFIX = "preset:"


def finite_int(x, dflt=None, lo=None, hi=None):
    """Zahl aus der Config -> int (gerundet, begrenzt). NaN/Infinity/Muell -> dflt (nie OverflowError)."""
    try:
        v = float(x)
    except (TypeError, ValueError, OverflowError):
        return dflt
    if not math.isfinite(v):
        return dflt
    if lo is not None:
        v = max(lo, v)
    if hi is not None:
        v = min(hi, v)
    try:
        return int(round(v))
    except (OverflowError, ValueError):
        return dflt


def drop_nonfinite(o):
    """Geladene Config saeubern: Infinity/NaN (JSON erlaubt sie in Python) fallen aus Dicts weg,
    damit ueberall der Standardwert greift; in Listen werden sie 0."""
    if isinstance(o, float):
        return o if math.isfinite(o) else 0.0
    if isinstance(o, dict):
        return {k: drop_nonfinite(v) for k, v in o.items() if not (isinstance(v, float) and not math.isfinite(v))}
    if isinstance(o, list):
        return [drop_nonfinite(v) for v in o]
    return o


def load_config_dict(f):
    """Config-Datei lesen: kein Dict -> {}; nicht-endliche Zahlen entfernt."""
    d = json.load(f)
    return drop_nonfinite(d) if isinstance(d, dict) else {}


def clean_game_profile(p):
    """Ein Spiel-Profil pruefen. Leere Felder fallen weg (= "nicht aendern")."""
    if not isinstance(p, dict):
        return {}
    out = {}
    for k in ("playlist", "board", "fx"):
        v = p.get(k)
        if isinstance(v, str) and v.strip():
            out[k] = v.strip()[:80]
    if p.get("volume") is not None and p.get("volume") != "":
        vol = finite_int(p.get("volume"), None, 0, 200)
        if vol is not None:
            out["volume"] = vol
    if p.get("target") in GAME_TARGETS:
        out["target"] = p["target"]
    return out


def clean_game_profiles(d, legacy_playlists=None):
    """cfg "game_profiles" pruefen; alte "game_playlists" ({Spiel: Playlist}) werden uebernommen."""
    out = {}
    for game, p in (d.items() if isinstance(d, dict) else ()):
        game = str(game).strip()
        cp = clean_game_profile(p)
        if game and cp:
            out[game] = cp
    for game, pl in (legacy_playlists.items() if isinstance(legacy_playlists, dict) else ()):
        game = str(game).strip()
        if game and isinstance(pl, str) and pl.strip() and "playlist" not in out.get(game, {}):
            out.setdefault(game, {})["playlist"] = pl.strip()
    return out


def game_playlists_from_profiles(profiles):
    """Fuer aeltere Versionen weiter "game_playlists" mitspeichern."""
    return {g: p["playlist"] for g, p in (profiles or {}).items() if p.get("playlist")}


def fx_choice_state(choice, presets=None):
    """Effekt-Auswahl eines Profils -> Effekt-Zustand (oder None, wenn es den Effekt nicht mehr gibt).
    "slowed" usw. = fertiger Modus, "preset:Name" = eigenes Preset."""
    if not choice:
        return None
    if choice.startswith(FX_PRESET_PREFIX):
        st = (presets or {}).get(choice[len(FX_PRESET_PREFIX):])
        return MusicFX.clean_state(st) if isinstance(st, dict) else None
    if choice in MusicFX.MODES:
        fx = MusicFX()
        fx.mode = choice
        return fx.get_state()
    return None


def plan_game_profile(profile, *, current_target, guard, playing, max_vol=60,
                      playlists=(), boards=(), presets=None):
    """Was beim Erkennen eines Spiels passieren soll (reine Logik, testbar).
    guard = Roblox-Schutz eingeschaltet. Lautstaerke nie ueber max_vol, wenn danach Roblox-Modus + Schutz.
    Playlist nur, wenn gerade nichts laeuft. Gibt dict mit den Aenderungen zurueck."""
    p = clean_game_profile(profile)
    plan = {}
    target = p.get("target", current_target)
    if target != current_target:
        plan["target"] = target
    if "volume" in p:
        v = p["volume"]
        if guard and target == "roblox" and v > max_vol:
            v = max_vol
            plan["capped"] = True
        plan["volume"] = v
    if p.get("board") and (p["board"] == ALL_BOARD or p["board"] in boards):
        plan["board"] = p["board"]
    st = fx_choice_state(p.get("fx"), presets)
    if st is not None:
        plan["fx"] = st
    if p.get("playlist") and p["playlist"] in playlists and not playing:
        plan["playlist"] = p["playlist"]
    return plan


# ── Overlay: Einstellungen pro Widget + Layout-Profile ──
OV_KEYS = ("music", "mic", "sounds", "lyrics")
OV_SCALE = (80, 150)
OV_ALPHA = (40, 100)


def _hexcolor(c):
    return c if isinstance(c, str) and len(c) == 7 and c[0] == "#" and \
        all(ch in "0123456789abcdefABCDEF" for ch in c[1:]) else ""


def clean_ov_widget(d, key, default_xy=(40, 40)):
    """Ein Overlay-Widget: Position, angepinnt, sichtbar, Groesse %, Deckkraft %, Akzentfarbe ("" = Design)."""
    d = d if isinstance(d, dict) else {}

    def num(k, dflt, lo, hi):
        return finite_int(d.get(k, dflt), dflt, lo, hi)

    def pos(k, dflt):
        return finite_int(d.get(k, dflt), int(dflt), -100000, 100000)
    return dict(x=pos("x", default_xy[0]), y=pos("y", default_xy[1]),
                pinned=bool(d.get("pinned", key == "music")), show=bool(d.get("show", True)),
                scale=num("scale", 100, *OV_SCALE), alpha=num("alpha", 82, *OV_ALPHA),
                color=_hexcolor(d.get("color")))


def clean_ov_widgets(d, defaults=None):
    """cfg "ov_widgets" -> vollstaendiger Zustand fuer alle Widgets (alte Eintraege bleiben erhalten)."""
    d = d if isinstance(d, dict) else {}
    defaults = defaults or {}
    return {k: clean_ov_widget(d.get(k), k, defaults.get(k, (40, 40))) for k in OV_KEYS}


def clean_ov_layouts(d):
    """cfg "ov_layouts" = {Name: {Widget: Einstellungen}}."""
    out = {}
    for name, lay in (d.items() if isinstance(d, dict) else ()):
        name = str(name).strip()[:40]
        if name and isinstance(lay, dict):
            out[name] = {k: clean_ov_widget(lay[k], k) for k in OV_KEYS if isinstance(lay.get(k), dict)}
    return {n: l for n, l in out.items() if l}


def ov_layout_snapshot(state):
    """Aktuelles Overlay als Layout (Kopie, damit spaeteres Verschieben das Layout nicht aendert)."""
    return {k: dict(clean_ov_widget(v, k)) for k, v in (state or {}).items() if k in OV_KEYS}


def ov_layout_apply(state, layout):
    """Layout auf den Zustand legen; Widgets, die im Layout fehlen, bleiben wie sie sind."""
    out = {k: dict(v) for k, v in (state or {}).items()}
    for k, v in (layout or {}).items():
        if k in OV_KEYS and isinstance(v, dict):
            out[k] = clean_ov_widget(v, k, (out.get(k, {}).get("x", 40), out.get(k, {}).get("y", 40)))
    return out


# ═════════════════════════════ Musik: Favoriten, Verlauf, Smart Queue, Empfehlungen ═════════════════════════════
FAV_VIEW = "♥ Favoriten"              # virtuelle Playlisten (werden nicht in "playlists" gespeichert)
HIST_VIEW = "🕘 Zuletzt gespielt"
VIRTUAL_VIEWS = (FAV_VIEW, HIST_VIEW)
HIST_MAX = 50                         # so viele Songs merkt sich "Zuletzt gespielt"
HIST_MIN_SECS = 30                    # ab so vielen Sekunden zaehlt ein Song als "gespielt"
SMART_RECENT = 20                     # Smart Queue: diese letzten Songs moeglichst nicht wiederholen


def clean_favorites(d):
    """Favoriten aus der Konfiguration: Liste eindeutiger Pfade (robust gegen falsche Typen)."""
    out = []
    for p in d if isinstance(d, list) else []:
        if isinstance(p, str) and p and p not in out:
            out.append(p)
    return out


def toggle_favorite(favs, path):
    """Herz an/aus. Rueckgabe: (neue Liste, ist_jetzt_Favorit)."""
    favs = clean_favorites(favs)
    if path in favs:
        favs.remove(path)
        return favs, False
    favs.append(path)
    return favs, True


def clean_history(d):
    """Verlauf aus der Konfiguration: [{"p": Pfad, "t": Zeitstempel}], neuester zuerst, ohne Doppelte."""
    out, seen = [], set()
    for e in d if isinstance(d, list) else []:
        if not isinstance(e, dict) or not isinstance(e.get("p"), str) or not e.get("p"):
            continue
        try:
            t = int(e.get("t") or 0)
        except (TypeError, ValueError):
            t = 0
        if e["p"] in seen:
            continue
        seen.add(e["p"])
        out.append({"p": e["p"], "t": t})
    return out[:HIST_MAX]


def history_should_count(played_secs, ended, min_secs=HIST_MIN_SECS):
    """Ein Song kommt erst in den Verlauf, wenn er mindestens 30 s lief oder bis zum Ende gespielt wurde."""
    try:
        return bool(ended) or float(played_secs) >= min_secs
    except (TypeError, ValueError):
        return bool(ended)


def history_add(history, path, ts=None, limit=HIST_MAX):
    """Song vorne in den Verlauf; ein frueherer Eintrag desselben Songs wird entfernt."""
    ts = int(time.time() if ts is None else ts)
    out = [e for e in clean_history(history) if e["p"] != path]
    return ([{"p": path, "t": ts}] + out)[:limit]


def ago_text(ts, now=None):
    """Zeit kurz und einfach: "gerade eben", "vor 5 Min.", "vor 2 Std.", "gestern", "am 03.12."."""
    if not ts:
        return ""
    now = time.time() if now is None else now
    s = max(0, now - ts)
    if s < 60:
        return "gerade eben"
    if s < 3600:
        return f"vor {int(s // 60)} Min."
    if s < 86400:
        return f"vor {int(s // 3600)} Std."
    if s < 2 * 86400:
        return "gestern"
    return time.strftime("am %d.%m.", time.localtime(ts))


def artist_from_name(name):
    """Kuenstler aus "Kuenstler - Titel" (Dateiname). Klein geschrieben, ohne "feat."; "" wenn unbekannt."""
    base = os.path.splitext(re.split(r"[\\/]", str(name or ""))[-1])[0]
    base = re.sub(r"\[[^\]]*\]", "", base)
    if " - " not in base:
        return ""
    return norm_artist(base.split(" - ", 1)[0])


def norm_artist(a):
    """Kuenstlername vergleichbar machen: "Drake ft. Future" -> "drake"."""
    a = re.split(r"\s(?:ft|feat|featuring|x|&|und|and)\.?\s|,", str(a or ""), maxsplit=1, flags=re.I)[0]
    return re.sub(r"\s+", " ", a).strip(" -_|\"'").lower()


def smart_pick(candidates, history, artist_of, rng=random, recent_n=SMART_RECENT):
    """Naechsten Song fuer Zufallswiedergabe waehlen.

    candidates: moegliche Songs (schon ohne gesperrte), history: zuletzt gespielte Songs (neuester zuerst,
    der gerade laufende Song gehoert an Platz 0), artist_of: Funktion Song -> Kuenstler ("" = unbekannt).
    Regeln (wenn moeglich): nicht den aktuellen Song, keiner der letzten ~20 Songs, nicht zweimal derselbe
    Kuenstler direkt hintereinander. Sonst der am laengsten nicht gespielte Song."""
    cands = list(dict.fromkeys(candidates))
    if not cands:
        return None
    hist = [h for h in (history or []) if h is not None]
    cur = hist[0] if hist else None
    pool = [c for c in cands if c != cur] or cands
    try:
        last_artist = artist_of(cur) if cur is not None else ""
    except Exception:
        last_artist = ""

    def other_artist(c):
        if not last_artist:
            return True
        try:
            return artist_of(c) != last_artist
        except Exception:
            return True
    recent = set(hist[:recent_n + 1])          # der laufende Song + die letzten ~20
    fresh = [c for c in pool if c not in recent]
    for tier in ([c for c in fresh if other_artist(c)], fresh):
        if tier:
            return rng.choice(tier)
    # alles schon kuerzlich gelaufen: den am laengsten nicht gespielten nehmen (Kuenstler-Wechsel bevorzugt)
    pos = {h: i for i, h in reversed(list(enumerate(hist)))}
    for tier in ([c for c in pool if other_artist(c)], pool):
        if tier:
            oldest = max(pos.get(c, len(hist)) for c in tier)
            return rng.choice([c for c in tier if pos.get(c, len(hist)) == oldest])
    return None


# ── Empfehlungen ueber die oeffentliche Deezer-API (ohne Schluessel) ──
DEEZER_API = "https://api.deezer.com"


class RecError(Exception):
    """Empfehlungen konnten nicht geladen werden (Text ist fuer den Nutzer gedacht)."""


def deezer_fetch(url, timeout=12):
    """Standard-Abruf: JSON von Deezer holen."""
    req = urllib.request.Request(url, headers={"User-Agent": "CleanVC/" + VERSION, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def _dz_data(js):
    if not isinstance(js, dict):
        raise RecError("Deezer hat eine unerwartete Antwort geschickt.")
    if js.get("error"):
        raise RecError("Deezer hat gerade keine Antwort – versuch es später nochmal.")
    d = js.get("data")
    return [x for x in d if isinstance(x, dict)] if isinstance(d, list) else []


def parse_deezer_search(js):
    """Erster Treffer der Suche -> dict(artist_id, artist, title) oder None."""
    for t in _dz_data(js):
        a = t.get("artist") if isinstance(t.get("artist"), dict) else {}
        if a.get("id") and a.get("name"):
            return dict(artist_id=a["id"], artist=str(a["name"]), title=str(t.get("title") or ""))
    return None


def parse_deezer_related(js):
    """Aehnliche Kuenstler -> [(id, name)]."""
    return [(a["id"], str(a["name"])) for a in _dz_data(js) if a.get("id") and a.get("name")]


def parse_deezer_top(js, artist=""):
    """Top-Songs eines Kuenstlers -> [dict(artist, title)]."""
    out = []
    for t in _dz_data(js):
        title = str(t.get("title_short") or t.get("title") or "").strip()
        a = t.get("artist") if isinstance(t.get("artist"), dict) else {}
        name = str(a.get("name") or artist or "").strip()
        if title and name:
            out.append(dict(artist=name, title=title))
    return out


def song_query(path):
    """Suchtext fuer einen Song aus dem Dateinamen: "Kuenstler - Titel" ohne Zusaetze wie (Official Video)."""
    base = os.path.splitext(re.split(r"[\\/]", str(path or ""))[-1])[0]
    return _clean_title(base) or base


def recommend_similar(query, fetch=None, limit=8, exclude=(), per_artist=2):
    """Aehnliche Songs zu einem Song/Kuenstler ueber Deezer.

    fetch(url) -> JSON (fuer Tests austauschbar). exclude: schon vorhandene Songs ("Kuenstler - Titel").
    Rueckgabe: dict(seed="Kuenstler", items=[dict(artist, title, name="Kuenstler - Titel")]). Fehler -> RecError."""
    fetch = fetch or deezer_fetch
    q = re.sub(r"\s+-\s+", " ", str(query or "")).strip()
    if not q:
        raise RecError("Kein Song ausgewählt.")

    def get(path):
        try:
            return fetch(DEEZER_API + path)
        except RecError:
            raise
        except Exception as e:
            raise RecError("Keine Verbindung zu Deezer – bist du online?") from e
    seed = parse_deezer_search(get("/search?q=" + urllib.parse.quote(q) + "&limit=5"))
    if not seed:
        raise RecError("Zu diesem Song hat Deezer nichts gefunden.")
    have = {_rec_key(x) for x in exclude if x}
    have.add(_rec_key(f"{seed['artist']} - {seed['title']}"))
    items, seen = [], set()

    def take(tracks, n):
        k = 0
        for t in tracks:
            key = _rec_key(f"{t['artist']} - {t['title']}")
            if key in have or key in seen:
                continue
            seen.add(key)
            items.append(dict(t, name=f"{t['artist']} - {t['title']}"))
            k += 1
            if k >= n or len(items) >= limit:
                return
    related = parse_deezer_related(get(f"/artist/{seed['artist_id']}/related?limit=10"))
    for aid, name in related[:max(1, limit // per_artist + 1)]:
        if len(items) >= limit:
            break
        try:
            take(parse_deezer_top(get(f"/artist/{aid}/top?limit=5"), name), per_artist)
        except RecError:
            if not items:
                raise
            break
    if len(items) < limit:              # zu wenig aehnliche Kuenstler: weitere Hits vom selben Kuenstler
        try:
            take(parse_deezer_top(get(f"/artist/{seed['artist_id']}/top?limit=5"), seed["artist"]), limit - len(items))
        except RecError:
            pass
    if not items:
        raise RecError("Deezer kennt leider keine ähnlichen Songs dazu.")
    return dict(seed=seed["artist"], items=items[:limit])


def _rec_key(name):
    t = _clean_title(str(name)).lower()
    return re.sub(r"[^a-z0-9äöüß]+", "", t)


class Player:
    normalize = True      # alle Songs gleich laut

    def __init__(self):
        self.lock = threading.Lock()
        self.data = None
        self.pos = 0
        self.playing = False
        self.ended = False
        self.volume = 0.8
        self.voice_opt = True
        self.end_at = 0  # Sample, an dem der Song endet (0 = bis zum Schluss)
        self.hb, self.ha = (np.array(v) for v in _HP_85)
        self.zi = np.zeros((2, 2))

        self.alt = None       # Original-Spur (nur fuer deine Kopfhoerer, wenn ein zensierter Song laeuft)
        self.alt_chunk = None
        self.zi2 = np.zeros((2, 2))
        self.cache = {}       # vorgeladene Songs: path -> fertiges Audio (fuer sofortigen Wechsel)
        self.token = 0        # zaehlt Ladevorgaenge hoch, alte (ueberholte) Ladevorgaenge werden verworfen
        self.fade_out = False
        self.crossfade = 0.0  # Sekunden weicher Uebergang zum naechsten Song
        self.xf = None        # [alte_daten, alte_pos, altes_limit, gesamt, rest] waehrend eines Uebergangs
        self.full = False     # Song komplett geladen (fuer Crossfade-Zeitpunkt)
        self.t0 = 0.0         # Songzeit (s) an Position 0 der Daten (fuer Karaoke)
        self.eq = MusicEQ()
        self.fx = MusicFX()
        self._rfrac = 0.0

    @staticmethod
    def _decode(path):
        raw, sr = sf.read(path, dtype="float32", always_2d=True)
        if raw.shape[1] == 1:
            raw = np.repeat(raw, 2, axis=1)
        raw = raw[:, :2]
        if Player.normalize:
            # Lautstaerke angleichen: Lautheit ueber die lauteren Stellen messen (leise Intros zaehlen nicht)
            mono = raw.mean(axis=1)
            blk = max(1, sr // 10)
            n = len(mono) // blk
            if n > 10:
                e = np.sqrt(np.mean(mono[:n * blk].reshape(n, blk) ** 2, axis=1))
                loud = float(np.sqrt(np.mean(np.sort(e)[n // 3:] ** 2))) + 1e-9
            else:
                loud = float(np.sqrt(np.mean(mono ** 2))) + 1e-9
            raw *= min(0.17 / loud, 4.0)
        return raw, sr

    @staticmethod
    def _resample(x, sr):
        if sr == SR:
            return np.ascontiguousarray(x, np.float32)
        g = np.gcd(sr, SR)
        return signal.resample_poly(x, SR // g, sr // g, axis=0).astype(np.float32)

    def preload(self, path):
        """Laedt einen Song komplett im Hintergrund vor (max. 3 im Speicher)."""
        if path in self.cache:
            return
        try:
            raw, sr = self._decode(path)
            data = self._resample(raw, sr)
        except Exception:
            return
        self.cache[path] = data
        while len(self.cache) > 3:
            self.cache.pop(next(iter(self.cache)))

    def _install(self, data, pos, end_at, token, xfade=False):
        n = min(len(data) - pos, int(0.03 * SR))
        if n > 1:  # 30 ms einblenden
            data = data.copy()
            data[pos:pos + n] *= np.linspace(0, 1, n, dtype=np.float32)[:, None]
        with self.lock:
            if token != self.token:
                return False
            if (xfade and self.crossfade > 0 and self.data is not None and self.playing and not self.ended
                    and (self.end_at or len(self.data)) - self.pos > SR // 2):
                total = int(self.crossfade * SR)
                self.xf = [self.data, self.pos, self.end_at or len(self.data), total, total]
                self.fade_out = False
            self.data = data
            self.pos = pos
            self.end_at = end_at
            self.ended = False
            self.zi = np.zeros((2, 2))
            self.playing = True
        return True

    def load(self, path, start=0.0, end=0.0, alt_path=None, xfade=False):
        """Startet einen Song so schnell wie moeglich (die ersten Sekunden zuerst, der Rest laedt nach).
        alt_path: Original eines zensierten Songs -> laeuft synchron fuer deine Kopfhoerer mit.
        xfade: nur beim automatischen Weiterspielen weich ueberblenden – selbst gewaehlte Songs starten sofort."""
        with self.lock:
            self.token += 1
            token = self.token
            if self.playing and not (xfade and self.crossfade > 0):
                self.fade_out = True  # alten Song kurz ausblenden statt abzuhacken
            self.alt = None
            self.full = False
            self.t0 = 0.0
        end_at = int(end * SR) if end else 0
        if alt_path and os.path.exists(alt_path):
            raw, sr = self._decode(path)
            data = self._resample(raw, sr)
            araw, asr = self._decode(alt_path)
            alt = self._resample(araw, asr)
            n = min(len(data), len(alt))
            ok = self._install(data[:n], min(int(start * SR), n - 1), end_at, token, xfade)
            self.full = True
            if ok:
                with self.lock:
                    if token == self.token:
                        self.alt = alt[:n]
                        self.zi2 = np.zeros((2, 2))
            return ok
        if path in self.cache:
            data = self.cache[path]
            self.full = True
            return self._install(data, min(int(start * SR), len(data) - 1), end_at, token, xfade)
        raw, sr = self._decode(path)
        if sr == SR:
            self.full = True
            return self._install(np.ascontiguousarray(raw), min(int(start * SR), len(raw) - 1), end_at, token, xfade)
        # erst ein kurzes Stueck ab Startpunkt umrechnen und sofort abspielen ...
        g = np.gcd(sr, SR)
        up, down = SR // g, sr // g
        pad = down * max(1, int(0.1 * sr / down))
        a = (int(start * sr) // down) * down
        b = min(len(raw), a + down * max(1, int(8 * sr / down)))
        head = self._resample(raw[a:min(len(raw), b + pad)], sr)[:(b - a) * up // down]
        if not self._install(head, 0, max(0, end_at - a * up // down) if end_at else 0, token, xfade):
            return False
        self.t0 = a / sr
        # ... dann den Rest im Hintergrund dranhaengen
        if b < len(raw):
            tail = self._resample(raw[b - pad:], sr)[pad * up // down:]
            with self.lock:
                if token == self.token:
                    self.data = np.concatenate([self.data, tail])
        self.full = True
        return True

    @property
    def length(self):
        return 0 if self.data is None else len(self.data)

    def seek(self, frac):
        with self.lock:
            if self.data is not None:
                self.pos = int(max(0.0, min(1.0, frac)) * (len(self.data) - 1))

    def render(self, n):
        with self.lock:
            self.alt_chunk = None
            if self.data is None or not self.playing:
                return np.zeros((n, 2), np.float32)
            limit = self.end_at if self.end_at else len(self.data)
            p0 = self.pos
            rate = self.fx.rate
            out_n = n
            if rate != 1.0:            # Slowed / Nightcore: schneller oder langsamer lesen
                want = n * rate + self._rfrac
                n = max(2, int(want))
                self._rfrac = want - n
            chunk = self.data[self.pos:min(self.pos + n, limit)]
            if self.fade_out:
                self.fade_out = False
                self.playing = False
                chunk = chunk[:out_n]
                c = np.zeros((out_n, 2), np.float32)
                c[:len(chunk)] = chunk * np.linspace(1, 0, len(chunk), dtype=np.float32)[:, None]
                return (c * self.volume).astype(np.float32)
            self.pos += len(chunk)
            if len(chunk) < n:
                chunk = np.vstack([chunk, np.zeros((n - len(chunk), 2), np.float32)])
                self.playing = False
                self.ended = True
            if self.alt is not None:
                a = np.zeros((n, 2), np.float32)
                seg = self.alt[p0:min(p0 + n, limit, len(self.alt))]
                a[:len(seg)] = seg
                if self.voice_opt:
                    a = np.repeat(a.mean(axis=1, keepdims=True), 2, axis=1)
                    a, self.zi2 = signal.lfilter(self.hb, self.ha, a, axis=0, zi=self.zi2)
                self.alt_chunk = (a * self.volume).astype(np.float32)
                self.alt_dry = a.astype(np.float32)
            if self.xf is not None:       # Crossfade: alter Song blendet aus, neuer ein
                od, op, ol, tot, left = self.xf
                k = min(n, left)
                oc = np.zeros((n, 2), np.float32)
                seg = od[op:min(op + n, ol)]
                oc[:len(seg)] = seg
                g_old = np.linspace(left / tot, max(0, left - n) / tot, n, dtype=np.float32)
                g_old[k:] = 0
                chunk = chunk * (1 - g_old)[:, None] + oc * g_old[:, None]
                self.xf[1] += n
                self.xf[4] -= n
                if self.xf[4] <= 0 or op + n >= ol:
                    self.xf = None
            if out_n != n:
                src = np.linspace(0, n - 1, out_n)
                idx = np.arange(n)
                chunk = np.stack([np.interp(src, idx, chunk[:, 0]), np.interp(src, idx, chunk[:, 1])], 1).astype(np.float32)
                if self.alt is not None and self.alt_chunk is not None:
                    a = self.alt_dry
                    self.alt_dry = np.stack([np.interp(src, idx, a[:, 0]), np.interp(src, idx, a[:, 1])], 1).astype(np.float32)
                    self.alt_chunk = (self.alt_dry * self.volume).astype(np.float32)
                n = out_n
            chunk = self.eq.process(chunk)
            chunk = self.fx.process(chunk)
            if self.voice_opt:
                # Mono (Voice-Chat ist mono -> keine Ausloeschungen) + Bass-Filter gegen Matsch
                mono = chunk.mean(axis=1, keepdims=True)
                chunk = np.repeat(mono, 2, axis=1)
                chunk, self.zi = signal.lfilter(self.hb, self.ha, chunk, axis=0, zi=self.zi)
            self.last_dry = chunk.astype(np.float32)   # ohne Lautstaerke-Regler -> fuers Mithoeren
            return (chunk * self.volume).astype(np.float32)

    def song_time(self):
        return self.t0 + self.pos / SR


def _shelf(f0, gain_db, kind):
    """Biquad-Kuhschwanzfilter (Bass/Hoehen) nach RBJ-Cookbook."""
    A = 10 ** (gain_db / 40)
    w0 = 2 * np.pi * f0 / SR
    cw, sw = np.cos(w0), np.sin(w0)
    alpha = sw / 2 * np.sqrt(2)
    sq = 2 * np.sqrt(A) * alpha
    if kind == "low":
        b = [A * ((A + 1) - (A - 1) * cw + sq), 2 * A * ((A - 1) - (A + 1) * cw), A * ((A + 1) - (A - 1) * cw - sq)]
        a = [(A + 1) + (A - 1) * cw + sq, -2 * ((A - 1) + (A + 1) * cw), (A + 1) + (A - 1) * cw - sq]
    else:
        b = [A * ((A + 1) + (A - 1) * cw + sq), -2 * A * ((A - 1) + (A + 1) * cw), A * ((A + 1) + (A - 1) * cw - sq)]
        a = [(A + 1) - (A - 1) * cw + sq, 2 * ((A - 1) - (A + 1) * cw), (A + 1) - (A - 1) * cw - sq]
    return np.array(b) / a[0], np.array(a) / a[0]


class NoiseSuppressor:
    """Echte Geraeuschunterdrueckung (spektral) – nur fuers Mikro.
    Lernt das Dauerrauschen (Luefter, PC, Rauschen) laufend selbst und zieht es aus der Stimme raus.
    Latenz: ca. 11 ms."""
    N, H = 512, 256

    def __init__(self):
        self.on = True
        self.strength = 0.6          # 0..1
        self.win = np.sqrt(np.hanning(self.N + 1)[:-1]).astype(np.float32)
        nb = self.N // 2 + 1
        self.inbuf = np.zeros(self.N, np.float32)
        self.pend = np.zeros(0, np.float32)
        self.ola = np.zeros(self.N, np.float32)
        self.outq = np.zeros(self.H, np.float32)   # H reicht als Puffer -> Gesamtverzoegerung genau N
        self.P = np.full(nb, 1e-7)
        self.noise = np.full(nb, 1e-7)
        self.g = np.ones(nb)
        self.frames = 0

    def _frame(self, fr):
        X = np.fft.rfft(fr * self.win)
        p = X.real ** 2 + X.imag ** 2
        self.P = 0.6 * self.P + 0.4 * p
        # Rauschboden: faellt sofort, steigt nur langsam (Sprache wird nicht als Rauschen gelernt)
        self.frames += 1
        if self.frames <= 40:
            self.noise = self.P.copy() if self.frames == 1 else np.minimum(self.P, self.noise * 1.05)
        else:
            self.noise = np.minimum(self.P, self.noise * 1.004 + 1e-12)
        if self.frames < 20:          # erste 0,1 s nur lernen
            return np.fft.irfft(X).astype(np.float32) * self.win
        over = 1.0 + self.strength * 3.0
        floor = 0.25 - self.strength * 0.2
        g = 1.0 - over * self.noise / (self.P + 1e-12)
        g = np.clip(g, floor, 1.0)
        g = np.convolve(g, (0.25, 0.5, 0.25), mode="same")
        self.g = np.where(g > self.g, g, 0.65 * self.g + 0.35 * g)
        return np.fft.irfft(X * self.g).astype(np.float32) * self.win

    def process(self, x):
        if not self.on or self.strength <= 0.01:
            return x
        n = len(x)
        self.pend = np.concatenate((self.pend, x.astype(np.float32)))
        outs = [self.outq]
        H, N = self.H, self.N
        while len(self.pend) >= H:
            self.inbuf[:-H] = self.inbuf[H:]
            self.inbuf[-H:] = self.pend[:H]
            self.pend = self.pend[H:]
            self.ola += self._frame(self.inbuf)
            outs.append(self.ola[:H].copy())
            self.ola[:-H] = self.ola[H:]
            self.ola[-H:] = 0
        q = np.concatenate(outs)
        self.outq = q[n:]
        return q[:n]


class MicProcessor:
    """Mikro anpassen: Brummfilter, Bass/Hoehen, Rauschsperre (Noise-Gate), automatische Lautstaerke."""

    def __init__(self):
        self.hpf = True          # Brumm-/Trittschallfilter (unter 90 Hz weg)
        self.bass = 0.0          # dB (-12 .. +12)
        self.treble = 0.0        # dB
        self.gate = 0.0          # 0 = aus, sonst Schwelle 0..1 (Anteil)
        self.autolevel = False
        self._hb, self._ha = (np.array(v) for v in _HP_90)
        self._hz = np.zeros(2)
        self._eq = {}
        self._genv = 0.0
        self._gg = 1.0
        self._hold = 0
        self._comp = Compressor(target=0.12, max_gain=4.0)
        self.ns = NoiseSuppressor()
        self.level = 0.0         # Pegel nach der Bearbeitung (fuer die Anzeige)
        self.raw_level = 0.0
        self.clips = 0           # Zaehler: wie oft das Mikro (inkl. Lautstaerke-Regler) uebersteuert hat

    def _eqf(self, kind, f0, db, x):
        key = (kind, round(db, 1))
        st = self._eq.get(kind)
        if st is None or st[0] != key:
            b, a = _shelf(f0, db, kind)
            zi = st[3] if st else np.zeros(2)
            st = [key, b, a, zi]
            self._eq[kind] = st
        y, st[3] = signal.lfilter(st[1], st[2], x, zi=st[3])
        return y

    def process(self, x):
        pk = float(np.max(np.abs(x))) if len(x) else 0.0
        if pk > 0.99:
            self.clips += 1          # Uebersteuerung (fuer die Warnung in der Pegelanzeige)
        self.raw_level = max(self.raw_level * 0.85, pk)
        if self.hpf:
            x, self._hz = signal.lfilter(self._hb, self._ha, x, zi=self._hz)
        x = self.ns.process(x)
        if abs(self.bass) > 0.2:
            x = self._eqf("low", 200, self.bass, x)
        if abs(self.treble) > 0.2:
            x = self._eqf("high", 4000, self.treble, x)
        if self.gate > 0.001:
            rms = float(np.sqrt(np.mean(x ** 2))) if len(x) else 0
            thr = 0.002 + self.gate * 0.08
            if rms > thr:
                self._hold = int(0.25 * SR / max(1, len(x)))   # 250 ms nachhalten, damit Wortenden nicht abreissen
            elif self._hold > 0:
                self._hold -= 1
            target = 1.0 if self._hold > 0 else 0.0
            new = self._gg + (target - self._gg) * (0.6 if target > self._gg else 0.15)
            x = x * np.linspace(self._gg, new, len(x), dtype=np.float32)
            self._gg = new
        if self.autolevel:
            x = self._comp.process(x[:, None])[:, 0]
        x = np.clip(x, -1, 1).astype(np.float32)
        self.level = max(self.level * 0.85, float(np.max(np.abs(x))) if len(x) else 0)
        return x


LEVEL_FALL = 0.8      # Pegelanzeige: Spitze faellt pro Block auf 80 % (Anzeige laeuft ~15x/s, Bloecke ~47x/s)


def _blk_peak(x):
    """Spitzenwert eines Blocks (billig, fuer die Pegelanzeige)."""
    return float(np.abs(x).max()) if np.size(x) else 0.0


class Engine:
    def __init__(self, player, fx):
        self.player, self.fx = player, fx
        self.mic_ring = Ring(SR, 1)
        self.mon_ring = Ring(SR, 2)
        self.mic_gain = 1.0
        self.mic_proc = MicProcessor()
        self.stable = True   # groesserer Puffer -> kein Knacksen/Stottern auf langsameren PCs
        self.mic_on = True
        self.mon_vol = 0.6
        self.mon_voice = False
        self.duck = True
        self.duck_level = 0.35
        self.duck_g = 1.0
        self.hold = 0
        self.lim = Limiter()
        self.comp1 = Compressor(target=0.28, max_gain=3.0)   # Boost: lauter, klingt natuerlich
        self.comp2 = Compressor(target=0.40, max_gain=5.0)   # Mega-Boost: maximal laut
        self.boost = 0  # 0 = aus, 1 = Boost, 2 = Mega-Boost
        self.sfx = SfxPlayer()
        self.app_ring = LiveCensor(name="Spotify / App")  # Ton einer anderen App (z. B. Spotify), optional live zensiert
        self.hear_beep = True         # False = du hoerst bei zensierten Songs das Original
        self.app_vol = 0.8
        self.app_on = False
        self.mic_lc = LiveCensor(seconds=20, model="tiny", win=2.5, step=0.3, gate=0.01, pad=(0.35, 0.35), vad=True, name="Mikro")  # eigenes Mikro
        self.mic_lc.delay = 2.0
        self.dc_ring = LiveCensor(name="Discord-Call")   # Discord-Call (Stimmen deiner Freunde) -> Roblox, optional live zensiert
        self.dc_vol = 1.0
        self.dc_on = False
        self.ptt = False              # Push-to-Talk: Mikro nur, solange die Taste gedrueckt ist
        self.ptt_down = False
        self.preview = SfxPlayer()  # Vorhoeren beim Schneiden: nur Kopfhoerer, nicht Roblox
        self.peak = 0.0
        # Mischpult: Spitzenpegel pro Quelle (faellt langsam ab) und Stummschalten pro Kanal (nur fuers Kabel)
        self.levels = {"mic": 0.0, "music": 0.0, "sfx": 0.0, "app": 0.0, "dc": 0.0, "out": 0.0}
        self.mute = {"mic": False, "music": False, "sfx": False, "app": False, "dc": False}
        self.clips = 0                # wie oft die Summe vor dem Limiter ueber 1.0 lag (Bloecke)
        self.rec_on = False           # Mikro-Testaufnahme (nur im Speicher, nur auf Klick)
        self.rec_raw = self.rec_proc = None
        self.rec_pos = self.rec_len = 0
        self.streams = []
        self.out_ch = 2
        self.mon_ch = 2

    def start(self, mic, out, mon):
        self.stop()
        lat = "high" if self.stable else "low"
        bs = 1024 if self.stable else BLOCK
        self.mic_error = ""
        try:
            if mic is not None:
                # Mikro darf die Musik nie blockieren: klappt es nicht, laeuft der Rest trotzdem
                try:
                    s = sd.InputStream(device=mic, channels=1, samplerate=SR, blocksize=bs,
                                       dtype="float32", latency=lat, callback=self._mic_cb)
                    s.start()
                    self.streams.append(s)
                except Exception as e:
                    self.mic_error = str(e) or type(e).__name__
                    _log.warning("Mikro %s konnte nicht geoeffnet werden: %s", mic, e)
            self.out_ch = min(2, sd.query_devices(out)["max_output_channels"])
            s = sd.OutputStream(device=out, channels=self.out_ch, samplerate=SR, blocksize=bs,
                                dtype="float32", latency=lat, callback=self._out_cb)
            s.start()
            self.streams.append(s)
            if mon is not None:
                self.mon_ch = min(2, sd.query_devices(mon)["max_output_channels"])
                s = sd.OutputStream(device=mon, channels=self.mon_ch, samplerate=SR, blocksize=bs,
                                    dtype="float32", latency=lat, callback=self._mon_cb)
                s.start()
                self.streams.append(s)
        except Exception:
            self.stop()
            raise

    def stop(self):
        for s in self.streams:
            try:
                s.stop()
                s.close()
            except Exception:
                _log.debug("ignoriert", exc_info=True)
        self.streams = []

    @property
    def running(self):
        return bool(self.streams)

    def _mic_cb(self, indata, frames, t, status):
        self.mic_ring.write(indata[:, :1])

    def _out_cb(self, outdata, frames, t, status):
        try:
            raw = self.mic_ring.read(frames, int(SR * (0.12 if self.stable else 0.06)))[:, 0]
            talk = float(np.sqrt(np.mean(raw ** 2)))      # Sprache direkt am Mikro messen (unabhaengig vom Regler)
            v = raw * self.mic_gain
            if self.ptt and not self.ptt_down:
                v = v * 0
                talk = 0.0
            if not self.mic_on:
                v[:] = 0
            v = self.mic_proc.process(v.astype(np.float32))
            v = self.fx.process(v)
            if self.rec_on:
                self._rec_write(raw, v)
            if self.mic_lc.enabled:
                # Live-Zensur fuers eigene Mikro: Stimme kurz verzoegern, Schimpfwoerter ueberpiepen
                self.mic_lc.write(np.repeat(v[:, None], 2, axis=1))
                v = self.mic_lc.read(frames, SR)[:, 0].copy()
                talk = float(np.sqrt(np.mean(v ** 2))) / max(0.1, self.mic_gain)
            lv, mu = self.levels, self.mute
            lv["mic"] = max(_blk_peak(v), lv["mic"] * LEVEL_FALL)
            v_mon = v                 # fuers Mithoeren: "M" im Mischpult gilt nur fuers Kabel
            if mu["mic"]:
                v = v * 0
                talk = 0.0            # stummes Mikro duckt die Musik nicht
            self.player.last_dry = None
            self.player.alt_dry = None
            m = self.player.render(frames)
            m_alt = self.player.alt_chunk if not self.hear_beep else None
            # Mithoeren ist unabhaengig vom Musik-Regler (der ist nur fuer die anderen im Voice-Chat)
            dry = self.player.alt_dry if (m_alt is not None and self.player.alt_dry is not None) else self.player.last_dry
            mon_music = dry if dry is not None and len(dry) == frames else np.zeros((frames, 2), np.float32)

            # Ducking: Musik leiser, wenn du redest
            if self.duck and self.mic_on and talk > 0.012:
                self.hold = int(0.45 * SR / frames)
            elif self.hold > 0:
                self.hold -= 1
            target = self.duck_level if (self.duck and self.hold > 0) else 1.0
            new = self.duck_g + (target - self.duck_g) * (0.5 if target < self.duck_g else 0.06)
            ramp = np.linspace(self.duck_g, new, frames, dtype=np.float32)[:, None]
            m = m * ramp
            if m_alt is not None:
                m_alt = m_alt * ramp
            self.duck_g = new
            if self.boost == 1:
                m = self.comp1.process(m)
            elif self.boost == 2:
                m = self.comp2.process(m)
                m = np.tanh(m * 1.15) / np.tanh(1.15)  # weiche Saettigung: deutlich lauter, ohne hartes Knacken
            lv["music"] = max(_blk_peak(m), lv["music"] * LEVEL_FALL)
            if mu["music"]:
                m = m * 0
            self.sfx_last = self.sfx.render(frames)
            lv["sfx"] = max(_blk_peak(self.sfx_last), lv["sfx"] * LEVEL_FALL)
            if not mu["sfx"]:
                m = m + self.sfx_last     # Kopfhoerer bekommen sfx_last trotzdem (Mute gilt nur fuers Kabel)
            self.app_ring_last = 0
            a_pk = 0.0
            if self.app_on:
                # App-Sound (z. B. Spotify) wird beim Reden genauso leiser wie die Playlist
                self.app_ring_last = self.app_ring.read(frames, int(SR * 0.15)) * self.app_vol * ramp
                a_pk = _blk_peak(self.app_ring_last)
                if not mu["app"]:
                    m = m + self.app_ring_last
            lv["app"] = max(a_pk, lv["app"] * LEVEL_FALL)
            dc = 0
            d_pk = 0.0
            if self.dc_on:
                # Discord-Call: NICHT leiser machen, damit man deine Freunde immer versteht
                dc = self.dc_ring.read(frames, int(SR * 0.15)) * self.dc_vol
                d_pk = _blk_peak(dc)
                if mu["dc"]:
                    dc = 0
            lv["dc"] = max(d_pk, lv["dc"] * LEVEL_FALL)

            pre = m + dc + v[:, None]
            pk = _blk_peak(pre)
            if pk > 1.0:
                self.clips += 1       # Summe uebersteuert -> der Limiter muss eingreifen
            lv["out"] = max(min(pk, 2.0), lv["out"] * LEVEL_FALL)
            mix = self.lim.process(pre)
            self.peak = max(self.peak * 0.85, float(np.max(np.abs(mix))))
            if self.out_ch == 1:
                outdata[:, 0] = mix.mean(axis=1)
            else:
                outdata[:] = mix
            # Kopfhoerer: App-Sound und Discord hoerst du schon direkt aus der App -> nicht doppelt abspielen
            voice = v_mon[:, None] if self.mon_voice else 0
            mon = mon_music * 0.8 + self.sfx_last + voice
            self.mon_ring.write(np.clip(mon * self.mon_vol, -1, 1) + self.preview.render(frames))
        except Exception:
            outdata.fill(0)

    # ── Mikro-Testaufnahme: roh (direkt vom Mikro) + fertig (nach Bearbeitung & Effekt) ──
    def rec_start(self, seconds=5.0):
        """Startet die Testaufnahme. Puffer werden HIER angelegt, im Audio-Callback wird nur kopiert."""
        self.rec_on = False
        n = max(1, int(seconds * SR))
        self.rec_raw = np.zeros(n, np.float32)
        self.rec_proc = np.zeros(n, np.float32)
        self.rec_len, self.rec_pos = n, 0
        self.rec_on = True

    def rec_stop(self):
        self.rec_on = False

    @property
    def rec_progress(self):
        return self.rec_pos / self.rec_len if self.rec_len else 0.0

    def rec_result(self):
        """(roh, fertig) – nur der bereits aufgenommene Teil."""
        if self.rec_raw is None:
            return None, None
        return self.rec_raw[:self.rec_pos], self.rec_proc[:self.rec_pos]

    def _rec_write(self, raw, proc):
        p, n = self.rec_pos, min(len(raw), len(proc), self.rec_len - self.rec_pos)
        if n > 0:
            self.rec_raw[p:p + n] = raw[:n]
            self.rec_proc[p:p + n] = proc[:n]
            self.rec_pos = p + n
        if self.rec_pos >= self.rec_len:
            self.rec_on = False

    def _mon_cb(self, outdata, frames, t, status):
        d = self.mon_ring.read(frames, int(SR * 0.1))
        if self.mon_ch == 1:
            outdata[:, 0] = d.mean(axis=1)
        else:
            outdata[:] = d


# ───────────────────────────────── GUI ─────────────────────────────────

BG, PANEL, FG, ACC, MUTED = "#15161c", "#1f2129", "#e8e8ee", "#7c5cff", "#8a8ca0"


_VIRTUAL = ("cable", "vb-audio", "voicemeeter", "virtual", "stereomix", "stereo mix", "wave link", "steam streaming")


def is_virtual_device(label):
    """Virtuelles Geraet (VB-Cable, Voicemeeter, Stereomix …) – nie automatisch als Mikro nehmen."""
    lo = (label or "").lower()
    return any(v in lo for v in _VIRTUAL)


def device_key(label):
    """Geraetename ohne API und ohne die wechselnde Windows-Nummer („Mikrofon (2- USB Audio)“ = „Mikrofon (USB Audio)“).
    MME schneidet Namen nach 31 Zeichen ab -> nur die ersten 28 Zeichen vergleichen."""
    name = re.sub(r"\s*\[[^\]]*\]\s*$", "", label or "")
    name = re.sub(r"\(\s*\d+\s*-\s*", "(", name)
    name = re.sub(r"^\s*\d+\s*-\s*", "", name)
    return re.sub(r"\s+", " ", name).strip().lower()[:28]


def device_api(label):
    m = re.search(r"\[([^\]]*)\]\s*$", label or "")
    return m.group(1) if m else ""


def match_device(saved, labels, prefer_api="MME"):
    """Findet das gespeicherte Geraet wieder, auch wenn Windows Nummer oder Reihenfolge geaendert hat. Sonst None."""
    if not saved:
        return None
    if saved in labels:
        return saved
    key, api = device_key(saved), device_api(saved)
    same = [l for l in labels if device_key(l) == key]
    if not same:
        return None
    for want in (api, prefer_api):
        for l in same:
            if device_api(l) == want:
                return l
    return same[0]


def refresh_devices():
    """Geraeteliste neu einlesen (neu angestecktes Headset). Nur aufrufen, wenn KEIN Stream laeuft."""
    try:
        sd._terminate()
        sd._initialize()
    except Exception:
        _log.debug("Geraete neu einlesen fehlgeschlagen", exc_info=True)


def cable_selftest(engine, cable_out_index, secs=1.2):
    """Prueft, ob Ton, den CleanVC in „CABLE Input“ schickt, bei „CABLE Output“ (= Mikro fuer Roblox/Discord) ankommt.
    Rueckgabe: (ok, pegel_dB, text)."""
    if not engine.running:
        return False, None, "CleanVC-Audio läuft nicht (oben auf ▶ Starten)."
    t = np.arange(int(SR * secs)) / SR
    tone = (0.25 * np.sin(2 * np.pi * 880 * t)).astype(np.float32)
    rec = []
    try:
        ch = max(1, min(2, sd.query_devices(cable_out_index)["max_input_channels"]))

        def cb(indata, frames, ti, status):
            rec.append(indata[:, 0].copy())
        with sd.InputStream(device=cable_out_index, channels=ch, samplerate=SR, dtype="float32", callback=cb):
            time.sleep(0.15)
            engine.sfx.play_array(tone, key="cabletest", exclusive=False)
            time.sleep(secs + 0.35)
    except Exception as e:
        return False, None, f"„CABLE Output“ lässt sich nicht öffnen: {e}"
    x = np.concatenate(rec) if rec else np.zeros(1, np.float32)
    rms = float(np.sqrt(np.mean(x.astype(np.float64) ** 2))) if x.size else 0.0
    db = 20 * np.log10(max(rms, 1e-9))
    if db > -45:
        return True, db, "Der Ton kommt am Kabel an ✓ – Roblox/Discord müssen als Mikrofon „CABLE Output“ benutzen."
    return False, db, "Am Kabel kommt nichts an."


def list_devices():
    ins, outs = [], []
    apis = sd.query_hostapis()
    for i, d in enumerate(sd.query_devices()):
        api = apis[d["hostapi"]]["name"]
        if "WDM-KS" in api:
            continue
        label = f"{d['name']}  [{api.replace('Windows ', '')}]"
        if d["max_input_channels"] > 0:
            ins.append((label, i))
        if d["max_output_channels"] > 0:
            outs.append((label, i))
    return ins, outs


def fmt(sec):
    sec = int(sec)
    return f"{sec // 60}:{sec % 60:02d}"




# ───────────────────────────── Cover-Bilder ─────────────────────────────

COVER_DIR = os.path.join(BASE_DIR, "covers")


def _cover_file(path):
    import hashlib
    return os.path.join(COVER_DIR, hashlib.md5(path.encode("utf-8")).hexdigest()[:16] + ".jpg")


def find_cover(path, title_hint=None):
    """Sucht ein Cover: 1) in der Datei (ID3), 2) per iTunes-Suche. Gibt Bildpfad oder None zurueck."""
    dst = _cover_file(path)
    if os.path.exists(dst):
        return dst
    os.makedirs(COVER_DIR, exist_ok=True)
    if mutagen is not None:
        try:
            mf = mutagen.File(path)
            if mf is not None and mf.tags is not None:
                for k in mf.tags.keys():
                    if str(k).startswith("APIC"):
                        with open(dst, "wb") as f:
                            f.write(mf.tags[k].data)
                        return dst
        except Exception:
            _log.debug("ignoriert", exc_info=True)
    q = title_hint or _clean_title(os.path.splitext(os.path.basename(path))[0])
    q = re.sub(r"\((official|lyric|audio|video|music)[^)]*\)", "", q, flags=re.I).strip()
    try:
        url = "https://itunes.apple.com/search?" + urllib.parse.urlencode({"term": q, "entity": "song", "limit": 1})
        req = urllib.request.Request(url, headers={"User-Agent": "CleanVC/1.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            res = json.load(r).get("results", [])
        if res and res[0].get("artworkUrl100"):
            art = res[0]["artworkUrl100"].replace("100x100", "300x300")
            with urllib.request.urlopen(urllib.request.Request(art, headers={"User-Agent": "CleanVC/1.0"}), timeout=8) as r:
                data = r.read()
            with open(dst, "wb") as f:
                f.write(data)
            return dst
    except Exception:
        _log.debug("ignoriert", exc_info=True)
    return None


def save_cover_from_url(path, url):
    try:
        os.makedirs(COVER_DIR, exist_ok=True)
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "CleanVC/1.0"}), timeout=10) as r:
            data = r.read()
        dst = _cover_file(path)
        with open(dst, "wb") as f:
            f.write(data)
        return dst
    except Exception:
        return None


# ───────────────────────────── App-Sound (z. B. Spotify) ─────────────────────────────

def list_audio_apps():
    """Liefert [(pid, name)] von Programmen, die gerade Ton abspielen (Windows)."""
    apps = []
    try:
        from pycaw.pycaw import AudioUtilities
        seen = set()
        for sess in AudioUtilities.GetAllSessions():
            p = sess.Process
            if p is None:
                continue
            name = p.name()
            if name.lower() in ("python.exe", "pythonw.exe") or p.pid in seen:
                continue
            seen.add(p.pid)
            apps.append((p.pid, name))
    except Exception:
        _log.debug("ignoriert", exc_info=True)
    return sorted(apps, key=lambda a: a[1].lower())


DISCORD_NAMES = ("discord.exe", "discordptb.exe", "discordcanary.exe")


def find_discord_pids():
    """Alle Discord-Prozesse (der Call-Ton kommt je nach Version aus einem anderen)."""
    pids = []
    try:
        from pycaw.pycaw import AudioUtilities
        for sess in AudioUtilities.GetAllSessions():
            p = sess.Process
            if p is not None and p.name().lower() in DISCORD_NAMES and p.pid not in pids:
                pids.append(p.pid)
    except Exception:
        _log.debug("ignoriert", exc_info=True)
    try:
        import psutil
        for p in psutil.process_iter(["name"]):
            if (p.info["name"] or "").lower() in DISCORD_NAMES and p.pid not in pids:
                pids.append(p.pid)
    except Exception:
        _log.debug("ignoriert", exc_info=True)
    return pids


def find_discord_pid():
    p = find_discord_pids()
    return p[0] if p else None


class MultiCapture:
    """Hoert mehrere Prozesse ab und gibt nur den weiter, aus dem gerade Ton kommt (verhindert doppelten Ton)."""

    def __init__(self, ring):
        self.ring = ring
        self.taps = {}
        self.energy = {}
        self.active = None
        self.error = ""
        self.level = 0.0
        self.last_data = 0.0

    def start(self, pids):
        self.stop()
        try:
            import proctap
            Cap = getattr(proctap, "ProcessAudioCapture", None) or getattr(proctap, "ProcTap")
        except Exception as e:
            self.error = f"Bibliothek fehlt: {e}"
            return False
        import time as _t
        errs = []
        for pid in pids:
            def on_data(pcm, frames, pid=pid):
                try:
                    a = np.frombuffer(pcm, dtype=np.float32)
                    if not a.size:
                        return
                    e = float(np.sqrt(np.mean(a * a)))
                    self.energy[pid] = self.energy.get(pid, 0.0) * 0.9 + e * 0.1
                    cur = self.energy.get(self.active, 0.0) if self.active is not None else 0.0
                    if self.active is None or (pid != self.active and self.energy[pid] > cur * 1.6 + 1e-4):
                        self.active = pid
                    if pid == self.active:
                        self.ring.write(a.reshape(-1, 2))
                        self.level = max(self.level * 0.8, e)
                        if e > 0.003:
                            self.last_data = _t.time()
                except Exception:
                    _log.debug("ignoriert", exc_info=True)
            try:
                try:
                    t = Cap(pid, on_data=on_data, resample_quality="fast")
                except TypeError:
                    t = Cap(pid, on_data=on_data)
                t.start()
                self.taps[pid] = t
            except Exception as e:
                errs.append(f"PID {pid}: {e}")
        if not self.taps:
            self.error = "; ".join(errs) or "kein Discord-Prozess gefunden"
            return False
        return True

    def stop(self):
        for t in self.taps.values():
            try:
                t.stop()
                t.close()
            except Exception:
                _log.debug("ignoriert", exc_info=True)
        self.taps, self.energy, self.active, self.level = {}, {}, None, 0.0


class AppCapture:
    """Nimmt den Ton genau EINES Programms auf (Windows 10 2004+ / Windows 11) und schreibt ihn in einen Ringpuffer."""

    def __init__(self, ring):
        self.ring = ring
        self.tap = None
        self.pid = None
        self.error = ""

    def start(self, pid):
        self.stop()
        try:
            import proctap
            Cap = getattr(proctap, "ProcessAudioCapture", None) or getattr(proctap, "ProcTap")
        except Exception as e:
            self.error = f"Bibliothek fehlt: {e}"
            return False

        def on_data(pcm, frames):
            try:
                a = np.frombuffer(pcm, dtype=np.float32)
                if a.size:
                    self.ring.write(a.reshape(-1, 2))
            except Exception:
                _log.debug("ignoriert", exc_info=True)
        try:
            try:
                self.tap = Cap(pid, on_data=on_data, resample_quality="fast")
            except TypeError:
                self.tap = Cap(pid, on_data=on_data)
            self.tap.start()
            self.pid = pid
            return True
        except Exception as e:
            self.error = str(e)
            self.tap = None
            return False

    def stop(self):
        if self.tap is not None:
            try:
                self.tap.stop()
                self.tap.close()
            except Exception:
                _log.debug("ignoriert", exc_info=True)
        self.tap = None
        self.pid = None


# ───────────────────────────── Zensur (Schimpfwoerter ersetzen) ─────────────────────────────

_WHISPER = {}


_WHISPER_LOCK = threading.Lock()


def _whisper_model(progress, name="small"):
    with _WHISPER_LOCK:
        return _whisper_model_inner(progress, name)


def _whisper_model_inner(progress, name="small"):
    key = "m" if name == "small" else name
    if key in _WHISPER:
        return _WHISPER[key]
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        progress("⚙ Installiere Spracherkennung (einmalig) …")
        _pip("faster-whisper")
        import importlib
        importlib.invalidate_caches()
        from faster_whisper import WhisperModel
    progress("⚙ Lade Sprachmodell (einmalig ca. 500 MB) …" if name == "small" else "⚙ Lade schnelles Sprachmodell (einmalig ca. 150 MB) …")
    try:
        _WHISPER[key] = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=4, num_workers=1)
    except TypeError:
        _WHISPER[key] = WhisperModel(name, device="cpu", compute_type="int8")
    return _WHISPER[key]


def make_beep(n, freq=1000, vol=0.5):
    t = np.arange(n) / SR
    return (vol * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def fetch_synced_lyrics(path):
    """Zeitgenauer Songtext von lrclib: [(zeit_in_s, zeile)]"""
    base = _clean_title(os.path.splitext(os.path.basename(path))[0])
    base = re.sub(r"\s+\d+$", "", base)  # "Song 2" -> "Song"
    try:
        dur = sf.info(path).duration
    except Exception:
        dur = 0
    for q in (base, re.sub(r"\(.*?\)", "", base).strip()):
        try:
            url = "https://lrclib.net/api/search?" + urllib.parse.urlencode({"q": q})
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "CleanVC/1.0"}), timeout=10) as r:
                data = json.load(r)
        except Exception:
            continue
        best = None
        for item in data:
            if not item.get("syncedLyrics"):
                continue
            d = abs((item.get("duration") or 0) - dur) if dur else 0
            if d <= 6 and (best is None or d < best[0]):
                best = (d, item)
        if best:
            out = []
            for line in best[1]["syncedLyrics"].splitlines():
                m = re.match(r"\[(\d+):(\d+(?:\.\d+)?)\](.*)", line)
                if m:
                    out.append((int(m.group(1)) * 60 + float(m.group(2)), m.group(3).strip()))
            if out:
                return out
    return []


LYR_DIR = os.path.join(BASE_DIR, "lyrics")


def _lyr_file(path, kind):
    import hashlib
    os.makedirs(LYR_DIR, exist_ok=True)
    return os.path.join(LYR_DIR, hashlib.md5(path.encode("utf-8")).hexdigest()[:16] + "." + kind + ".json")


def get_lyrics(path):
    """Songtext fuer die Anzeige: dict(synced=[(t, zeile)], plain=str|None). Wird zwischengespeichert."""
    f = _lyr_file(path, "lrc")
    if os.path.exists(f):
        try:
            with open(f, encoding="utf-8") as fh:
                d = json.load(fh)
            return dict(synced=[tuple(x) for x in d.get("synced", [])], plain=d.get("plain"))
        except Exception:
            _log.debug("ignoriert", exc_info=True)
    synced = fetch_synced_lyrics(path)
    plain = None
    if not synced:
        name = _clean_title(os.path.splitext(os.path.basename(path))[0])
        try:
            dur = sf.info(path).duration
        except Exception:
            dur = 0
        plain = _fetch_lyrics(re.sub(r"\s+\d+$", "", name), dur) or None
    d = dict(synced=synced, plain=plain)
    if synced or plain:
        with open(f, "w", encoding="utf-8") as fh:
            json.dump(d, fh, ensure_ascii=False)
    return d


def cached_words(path):
    f = _lyr_file(path, "asr2")
    if not os.path.exists(f):
        f = _lyr_file(path, "asr")     # aeltere Version
    if os.path.exists(f):
        try:
            with open(f, encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            _log.debug("ignoriert", exc_info=True)
    return None


def transcribe_words(path, progress, hot=(), lang=None):
    """Spracherkennung mit Wort-Zeitstempeln: [{"s":start, "e":ende, "w":wort}] (zwischengespeichert).
    lang="en" erzwingt Englisch (fuer englische Woerter in z. B. koreanischen Songs)."""
    cfile = _lyr_file(path, "asr2" if not lang else "asr2_" + lang)
    if os.path.exists(cfile):
        try:
            with open(cfile, encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            _log.debug("ignoriert", exc_info=True)
    model = _whisper_model(progress)
    progress("🎤 Erkenne Songtext …" if not lang else "🎤 Zweiter Durchgang (Englisch) …")
    kw = dict(word_timestamps=True, vad_filter=False, beam_size=5)
    raw, sr = sf.read(path, dtype="float32", always_2d=True)
    mono = raw.mean(axis=1)
    if sr != 16000:
        g = np.gcd(sr, 16000)
        mono = signal.resample_poly(mono, 16000 // g, sr // g).astype(np.float32)
    mono = np.ascontiguousarray(mono, np.float32)
    first = not lang
    if not lang:
        # Sprache zuerst erkennen (an mehreren Stellen), dann gezielt auf die Schimpfwoerter DIESER Sprache achten
        try:
            try:
                det, prob, _ = model.detect_language(mono, language_detection_segments=3)
            except TypeError:
                det, prob, _ = model.detect_language(mono)
            if det and prob >= 0.5:
                lang = det
        except Exception:
            _log.debug("Spracherkennung (Sprache) fehlgeschlagen", exc_info=True)
    if lang:
        kw["language"] = lang
    hot = hot_for(lang, hot, limit=30)
    if hot:
        kw["hotwords"] = " ".join(hot)
    if first:
        _set_song_lang(path, lang)
    segments, info = model.transcribe(mono, **kw)
    words = []
    dur = info.duration or 1
    for seg in segments:
        progress(f"🎤 Erkenne Songtext … {min(99, int(seg.end / dur * 100))}%")
        for w in (seg.words or []):
            words.append(dict(s=round(w.start, 3), e=round(w.end, 3), w=w.word.strip()))
    with open(cfile, "w", encoding="utf-8") as fh:
        json.dump(words, fh, ensure_ascii=False)
    return words


def _set_song_lang(path, lang):
    try:
        if lang:
            with open(_lyr_file(path, "lang"), "w", encoding="utf-8") as fh:
                fh.write(lang)
    except Exception:
        _log.debug("ignoriert", exc_info=True)


def song_language(path):
    """Von der Spracherkennung erkannte Sprache eines Songs (z. B. "ja") oder ""."""
    try:
        with open(_lyr_file(path, "lang"), encoding="utf-8") as fh:
            return fh.read().strip()[:8]
    except Exception:
        return ""


def _norm(w):
    return re.sub(r"[^\wäöüß]", "", w.lower())


def locate_words(path, picks, progress):
    """Findet Zeiten fuer manuell gewaehlte Woerter. picks = [(text, t_est oder None, t_line_start, t_line_end)]
    Rueckgabe: [(start, ende, text)], nicht gefundene Woerter."""
    import difflib
    words = transcribe_words(path, progress)
    hits, missing = [], []
    for text, est, l0, l1 in picks:
        n = _norm(text)
        best = None
        for w in words:
            if est is not None and not (l0 - 1.5 <= w["s"] <= l1 + 1.5):
                continue
            r = difflib.SequenceMatcher(None, n, _norm(w["w"])).ratio()
            if r >= 0.6:
                dist = abs(w["s"] - est) if est is not None else 0
                if best is None or (r, -dist) > (best[0], -best[1]):
                    best = (r, dist, w)
        if best:
            w = best[2]
            hits.append((max(0.0, w["s"] - 0.06), w["e"] + 0.06, text))
        elif est is not None:
            hits.append((max(0.0, est - 0.7), est + 0.9, text + " (geschätzt)"))
        else:
            missing.append(text)
    hits.sort()
    return hits, missing


def find_bad_words(path, progress, lyrics_hint=""):
    """Spracherkennung mit Wort-Zeitstempeln + zeitgenauer Songtext als Absicherung. Gibt [(start, ende, wort)] zurueck."""
    ly = get_lyrics(path)
    synced = ly["synced"]
    if synced and not lyrics_hint:
        lyrics_hint = "\n".join(t for _, t in synced)
    if not lyrics_hint:
        lyrics_hint = ly.get("plain") or ""
    if not lyrics_hint:
        # z. B. Musikvideo (laenger als der Song): Songtext ohne Laengen-Vergleich holen
        name = re.sub(r"\s+\d+$", "", _clean_title(os.path.splitext(os.path.basename(path))[0]))
        lyrics_hint = _fetch_lyrics(name, 0) or _fetch_lyrics(re.sub(r"\(.*?\)", "", name).strip(), 0) or ""
    hot = sorted(w for w in set().union(*lyric_bad_words(lyrics_hint or "")) if " " not in w)
    hits = []
    tw = list(transcribe_words(path, progress, hot))
    passes = [tw]
    lang = song_language(path)
    if hot and lang != "en" and (lang or not bad_word_indices([w["w"] for w in tw])):
        # Songtext hat verbotene Woerter und der Song ist nicht englisch (z. B. K-Pop/J-Pop/Deutschrap mit
        # englischen Stellen) -> zusaetzlich gezielt auf Englisch abhoeren und BEIDE Ergebnisse nehmen
        try:
            passes.append(list(transcribe_words(path, progress, hot, lang="en")))
        except Exception:
            _log.debug("ignoriert", exc_info=True)
    for tw in passes:
        hit = bad_word_indices([w["w"] for w in tw])
        for k, w in enumerate(tw):
            if k in hit:
                hits.append((max(0.0, w["s"] - 0.06), w["e"] + 0.06, w["w"]))
    # Absicherung: Woerter, die laut Songtext an einer Stelle gesungen werden, die Erkennung aber verpasst hat
    for k, (t0, line) in enumerate(synced):
        t1 = synced[k + 1][0] if k + 1 < len(synced) else t0 + 4.0
        t1 = min(t1, t0 + 8.0)
        for p0, _p1, word in text_bad_spans(line):
            est = t0 + (p0 / max(1, len(line))) * (t1 - t0)
            if any(a - 1.2 <= est <= b + 1.2 for a, b, _ in hits):
                continue
            # Schaetzung ist ungenau -> etwas groesseres Fenster
            hits.append((max(0.0, est - 0.7), est + 0.9, re.sub(r"^\W+|\W+$", "", word) + " (Songtext)"))
    hits.sort()
    merged = []
    for a, b, w in hits:
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(b, merged[-1][1]), merged[-1][2])
        else:
            merged.append((a, b, w))
    return merged


def censor_song(path, hits, mode="beep", beep_freq=1000, beep_vol=0.5, sound_path=None):
    """Erzeugt eine zensierte Kopie. mode: beep | sound | silence"""
    data, sr = sf.read(path, dtype="float32", always_2d=True)
    if sr != SR:
        g = np.gcd(sr, SR)
        data = signal.resample_poly(data, SR // g, sr // g, axis=0).astype(np.float32)
    data = data[:, :2] if data.shape[1] >= 2 else np.repeat(data, 2, axis=1)
    rep_snd = None
    if mode == "sound" and sound_path:
        try:
            rep_snd = SfxPlayer().load(sound_path) * 0.8
        except Exception:
            rep_snd = None
    fade = int(0.008 * SR)
    for a, b, _w in hits:
        i, j = int(a * SR), min(len(data), int(b * SR))
        n = j - i
        if n <= 2 * fade:
            continue
        env = np.zeros(n, np.float32)  # 1 = Original, 0 = ersetzt
        env[:fade] = np.linspace(1, 0, fade)
        env[-fade:] = np.linspace(0, 1, fade)
        orig = data[i:j] * env[:, None]          # Originalton aus-/einblenden
        if mode == "beep":
            fill = make_beep(n, beep_freq, beep_vol)[:, None] * (1 - env[:, None])
        elif mode == "sound" and rep_snd is not None:
            r = np.resize(rep_snd, (n, 2)) if len(rep_snd) < n else rep_snd[:n]
            fill = r * (1 - env[:, None])
        else:
            fill = 0
        data[i:j] = orig + fill
    base, _ = os.path.splitext(path)
    out = base + " (zensiert).mp3"
    try:
        sf.write(out, data, SR, format="MP3")
    except Exception:
        out = base + " (zensiert).wav"
        sf.write(out, data, SR)
    return out


# ───────────────────────────── Auto-Update ─────────────────────────────

def _vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3])


def check_update(timeout=6):
    """Fragt GitHub nach der neuesten Version. Rueckgabe: dict aus version.json oder None."""
    try:
        req = urllib.request.Request(UPDATE_URL + "version.json?nocache=" + str(random.random()),
                                     headers={"User-Agent": "CleanVC/" + VERSION, "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            info = json.load(r)
        if _vtuple(info.get("version", "0")) > _vtuple(VERSION):
            return info
    except Exception:
        _log.debug("ignoriert", exc_info=True)
    return None


def install_update(info, progress):
    """Laedt alle Dateien, prueft sie (SHA-256) und ersetzt sie erst, wenn ALLES geklappt hat."""
    import hashlib
    import tempfile
    files = info.get("files", {})
    tmp = tempfile.mkdtemp(prefix="cleanvc_upd_")
    staged = []
    for n, (name, sha) in enumerate(files.items(), 1):
        if "/" in name or "\\" in name or name.startswith("."):
            raise RuntimeError(f"Ungültiger Dateiname im Update: {name}")
        progress(f"⬇ Lade Update {n}/{len(files)}: {name}")
        req = urllib.request.Request(UPDATE_URL + urllib.parse.quote(name) + "?v=" + info["version"],
                                     headers={"User-Agent": "CleanVC/" + VERSION})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read()
        if hashlib.sha256(data).hexdigest() != sha:
            raise RuntimeError(f"Prüfsumme stimmt nicht: {name} (Update abgebrochen, nichts verändert)")
        dst = os.path.join(tmp, name)
        with open(dst, "wb") as f:
            f.write(data)
        staged.append(name)
    old_req = ""
    try:
        with open(os.path.join(BASE_DIR, "requirements.txt"), encoding="utf-8") as f:
            old_req = f.read()
    except Exception:
        _log.debug("ignoriert", exc_info=True)
    new_files = [n for n in staged if not os.path.exists(os.path.join(BASE_DIR, n))]
    # Markierung fuer den Starter: startet die neue Version nicht, holt er diese Dateien aus *.bak zurueck
    with open(os.path.join(BASE_DIR, "update_pending.json"), "w", encoding="utf-8") as f:
        json.dump({"version": info.get("version"), "from": VERSION, "files": staged, "new": new_files,
                   "at": time.strftime("%Y-%m-%d %H:%M:%S")}, f)
    for name in staged:   # alte .bak von frueheren Updates weg, damit nie eine uralte Version zurueckkommt
        try:
            os.remove(os.path.join(BASE_DIR, name + ".bak"))
        except FileNotFoundError:
            pass
    done = []
    try:
        for name in staged:   # erst jetzt ersetzen (alte Version als .bak behalten)
            dst = os.path.join(BASE_DIR, name)
            if os.path.exists(dst):
                shutil.copy2(dst, dst + ".bak")
            shutil.copy2(os.path.join(tmp, name), dst)
            done.append(name)
    except Exception:
        # mitten im Ersetzen gescheitert (z. B. Virenscanner) -> sofort alles zurueck, Markierung weg
        for name in done:
            dst = os.path.join(BASE_DIR, name)
            try:
                if os.path.exists(dst + ".bak"):
                    os.replace(dst + ".bak", dst)
                elif name in new_files:
                    os.remove(dst)
            except Exception:
                _log.error("Zuruecksetzen von %s fehlgeschlagen", name, exc_info=True)
        try:
            os.remove(os.path.join(BASE_DIR, "update_pending.json"))
        except Exception:
            pass
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    shutil.rmtree(tmp, ignore_errors=True)
    logging.getLogger("cleanvc.update").info("Update %s installiert (%s)", info.get("version"), ", ".join(staged))
    if "requirements.txt" in staged:
        with open(os.path.join(BASE_DIR, "requirements.txt"), encoding="utf-8") as f:
            if f.read() != old_req:
                progress("⚙ Installiere neue Pakete …")
                _pip("-r", os.path.join(BASE_DIR, "requirements.txt"))
    return True
