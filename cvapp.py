#!/usr/bin/env python3
"""
CleanVC – die eigentliche App (Oberflaeche). Gestartet wird sie ueber cleanvc.py (Starter mit Update-Schutz).

CleanVC – Musik, Soundboard & Voicechanger für Voice-Chat (Roblox / Discord)

  Mikrofon ─► Stimmeffekt ─┐
  Musik ─► Clean-Kette ────┤
  Soundboard ──────────────┼─► Mixer ─► Limiter ─► "CABLE Input" ─► Roblox / Discord (Mikro = "CABLE Output")
  App-Sound (z. B. Spotify)┘                  └─► deine Kopfhörer (Mithören)
"""
import os
import sys
import json
import queue
import random
import threading
import time
import traceback

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, filedialog, messagebox, simpledialog, colorchooser

import numpy as np
import core
import cvlog
_log = cvlog.setup(core.VERSION)
import diagnose
try:
    import stats as cvstats   # 📊 Statistik (fehlt evtl. nach einem unvollstaendigen Update)
except Exception:
    cvstats = None
try:
    import assistant          # 🧭 Hilfe (regelbasiert)
except Exception:             # z. B. Datei fehlt nach einem unvollstaendigen Update
    assistant = None
try:
    import i18n               # 🌐 Sprache Deutsch / English
except Exception:             # Datei fehlt -> alles bleibt Deutsch
    i18n = None
tr = i18n.tr if i18n else (lambda t: t)
if i18n:
    i18n.install_tk()
from core import (SR, APP, CONFIG, AUDIO_EXT, SOUND_DIR, LYR_CACHE, VOICEMOD_CACHE, sd, sf, re, shutil, BAD_RE,
                  get_lyrics, cached_words, transcribe_words, locate_words,
                  Player, VoiceFX, Engine, AppCapture, list_audio_apps, check_song, yt_to_mp3, find_cover,
                  find_bad_words, censor_song, make_beep, keyboard, list_devices, fmt, _fetch_lyrics, _clean_title,
                  VERSION, check_update, install_update)

try:
    import extras
except Exception:
    extras = None
try:
    from PIL import Image, ImageTk, ImageDraw
except Exception:
    Image = ImageTk = ImageDraw = None

    def _install_pillow():
        core._pip("pillow")
    threading.Thread(target=_install_pillow, daemon=True).start()

# ───────────────────────────── Designs ─────────────────────────────

THEMES = {
    "Schlicht": dict(bg="#121212", side="#0a0a0a", panel="#1a1a1a", card="#242424", hover="#2e2e2e",
                     fg="#f2f2f2", muted="#a0a0a0", acc="#1db954", acc_fg="#000000"),
    "Midnight": dict(bg="#0d0f17", side="#080a10", panel="#151826", card="#1e2234", hover="#272c42",
                     fg="#eef0ff", muted="#8d93b5", acc="#8b5cf6", acc_fg="#ffffff", acc2="#22d3ee"),
    "Sunset": dict(bg="#140d12", side="#0c0709", panel="#1f141b", card="#2a1b24", hover="#36222e",
                   fg="#fff1ec", muted="#b8939b", acc="#ff6b4a", acc_fg="#ffffff", acc2="#ffc145"),
    "Spotify": dict(bg="#121212", side="#000000", panel="#181818", card="#222224", hover="#2c2c2f",
                    fg="#f4f4f5", muted="#a1a1aa", acc="#1ed760", acc_fg="#000000"),
    "Discord": dict(bg="#313338", side="#1e1f22", panel="#2b2d31", card="#383a40", hover="#43454c",
                    fg="#f2f3f5", muted="#a3a6ad", acc="#5865f2", acc_fg="#ffffff"),
    "Neon": dict(bg="#0b0f15", side="#05080c", panel="#111720", card="#17202b", hover="#202c3a",
                 fg="#e8f8ff", muted="#7f93a8", acc="#00e5ff", acc_fg="#001318"),
}
RED, ORANGE, GREEN = "#ff5a5f", "#ffb020", "#2fd27a"
FONT = "Segoe UI"
DISCORD_APP_ID = "1581632814628208783"   # Discord-App-ID fuer „Spielt CleanVC“ (in den Einstellungen aenderbar)
FONT_H = "Segoe UI"       # Ueberschriften (wird beim Start auf "Segoe UI Variable Display" gesetzt, falls vorhanden)


def _mix(c1, c2, t):
    """Farbe zwischen c1 und c2 mischen (t=0 -> c1, t=1 -> c2)."""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(x + (y - x) * t) for x, y in zip(a, b))


def rrect(cv, x1, y1, x2, y2, r, **kw):
    """Abgerundetes Rechteck auf einem Canvas."""
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
           x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return cv.create_polygon(pts, smooth=True, splinesteps=12, **kw)


class RButton(tk.Canvas):
    """Runder Knopf (Pille) mit Hover-Effekt. kind: accent | normal | ghost | danger"""

    def __init__(self, parent, text, cmd, T, kind="normal", small=False, width=None, fill_x=False, anchor="center",
                 font_size=None, fg=None, bgcol=None):
        pbg = parent["bg"]
        self.T, self.cmd, self.kind, self.small, self.fill_x, self.anchor = T, cmd, kind, small, fill_x, anchor
        self._text, self._fg, self._bgcol = text, fg, bgcol
        self.font = tkfont.Font(family=FONT, size=font_size or (9 if small else 10), weight="bold")
        self.h = 28 if small else 36
        self.fixed_w = width
        w = width * 8 if width else self.font.measure(tr(text)) + (24 if small else 34)
        super().__init__(parent, width=w, height=self.h, bg=pbg, highlightthickness=0, bd=0, cursor="hand2")
        self.hover = self.down = False
        self.bind("<Enter>", lambda e: self._set(hover=True))
        self.bind("<Leave>", lambda e: self._set(hover=False, down=False))
        self.bind("<ButtonPress-1>", lambda e: self._set(down=True))
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Configure>", lambda e: self.draw())
        self.draw()

    def _set(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)
        self.draw()

    def _release(self, e):
        was = self.down
        self._set(down=False)
        if was and 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height() and self.cmd:
            self.cmd()

    def colors(self):
        T = self.T
        if self._bgcol:
            base, fg = self._bgcol, self._fg or T["fg"]
        elif self.kind == "accent":
            base, fg = T["acc"], T["acc_fg"]
        elif self.kind == "ghost":
            base, fg = None, self._fg or T["fg"]
        elif self.kind == "danger":
            base, fg = "#e5484d", "#ffffff"
        else:
            base, fg = T["card"], self._fg or T["fg"]
        if base is None:
            fill = T["hover"] if self.hover else None
        else:
            fill = _mix(base, "#ffffff", 0.12) if self.hover else base
            if self.down:
                fill = _mix(base, "#000000", 0.18)
        return fill, fg

    def draw(self):
        try:
            self.delete("all")
            w = self.winfo_width() if self.fill_x else int(self["width"])
            if w <= 1:
                w = int(self["width"])
            fill, fg = self.colors()
            if fill:
                rrect(self, 1, 1, w - 1, self.h - 1, self.h / 2 if self.kind != "nav" else 10, fill=fill, outline="")
            x = 14 if self.anchor == "w" else w / 2
            self.create_text(x, self.h / 2, text=self._text, fill=fg, font=self.font,
                             anchor="w" if self.anchor == "w" else "center")
        except tk.TclError:
            pass

    def configure(self, cnf=None, **kw):
        redraw = False
        for k in ("text", "fg", "bg_color"):
            if k in kw:
                v = kw.pop(k)
                if k == "text":
                    self._text = v
                    if not self.fixed_w and not self.fill_x:
                        kw["width"] = self.font.measure(tr(v)) + (24 if self.small else 34)
                elif k == "fg":
                    self._fg = v
                else:
                    self._bgcol = v
                redraw = True
        if "bg" in kw and not isinstance(kw["bg"], str):
            kw.pop("bg")
        if cnf or kw:
            super().configure(cnf, **kw)
        if redraw:
            self.draw()
    config = configure


class TrVar(tk.StringVar):
    """StringVar, deren Texte beim Setzen uebersetzt werden (fuer Labels mit textvariable)."""

    def set(self, value):
        return super().set(tr(value) if isinstance(value, str) else value)


class RoundBox:
    """Abgerundete Karte. Gibt einen Frame zurueck, in den man normal Widgets packt; pack/grid
    des Frames wirken auf die runde Huelle."""

    @staticmethod
    def make(parent, fill, radius=16, pad=0, border=None):
        cv = tk.Canvas(parent, bg=parent["bg"], highlightthickness=0, bd=0, height=10)
        inner = tk.Frame(cv, bg=fill)
        win = cv.create_window(pad, pad, window=inner, anchor="nw")

        def redraw(e=None):
            try:
                w, h = cv.winfo_width(), cv.winfo_height()
                cv.delete("bgr")
                if border:
                    rrect(cv, 0, 0, w, h, radius, fill=border, outline="", tags="bgr")
                    rrect(cv, 1, 1, w - 1, h - 1, radius - 1, fill=fill, outline="", tags="bgr")
                else:
                    rrect(cv, 0, 0, w, h, radius, fill=fill, outline="", tags="bgr")
                cv.tag_lower("bgr")
                cv.itemconfigure(win, width=max(1, w - 2 * pad))
            except tk.TclError:
                pass

        def sync(*a):
            # Hoehe der Huelle an den Inhalt anpassen
            try:
                if not cv.winfo_exists():
                    return
                want = inner.winfo_reqheight() + 2 * pad
                if int(cv["height"]) != want:
                    cv.configure(height=want)
            except tk.TclError:
                pass

        def on_cv(*a):
            redraw()
            sync()
        inner.bind("<Configure>", sync, add="+")
        cv.bind("<Configure>", on_cv, add="+")
        for ms in (5, 80, 400, 1200):
            cv.after(ms, sync)
        inner.pack = cv.pack
        inner.grid = cv.grid
        inner.place = cv.place
        inner.pack_forget = cv.pack_forget
        inner.shell = cv
        return inner


def _lum(hexcol):
    r, g, b = (int(hexcol[i:i + 2], 16) for i in (1, 3, 5))
    return 0.299 * r + 0.587 * g + 0.114 * b


def tile_color(name):
    cols = ["#e8505b", "#f9a826", "#14b8a6", "#3b82f6", "#8b5cf6", "#ec4899", "#22c55e", "#f97316", "#06b6d4"]
    return cols[sum(map(ord, name)) % len(cols)]


class Slider(tk.Canvas):
    """Schieberegler im App-Look (statt grauem Standard-Regler)."""

    def __init__(self, parent, var, maxv, command, T, length=200, minv=0):
        super().__init__(parent, height=18, width=length, bg=parent["bg"], highlightthickness=0, cursor="hand2")
        self.var, self.maxv, self.minv, self.command, self.T = var, maxv, minv, command, T
        self.hover = False
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<Button-1>", self._set)
        self.bind("<B1-Motion>", self._set)
        self.bind("<Enter>", lambda e: (setattr(self, "hover", True), self.draw()))
        self.bind("<Leave>", lambda e: (setattr(self, "hover", False), self.draw()))
        self.bind("<MouseWheel>", lambda e: self._step(1 if e.delta > 0 else -1))
        var.trace_add("write", lambda *a: self.draw())

    def _step(self, d):
        v = min(self.maxv, max(self.minv, self.var.get() + d * (self.maxv - self.minv) / 50))
        self.var.set(v)
        self.command(v)

    def _set(self, e):
        w = max(1, self.winfo_width() - 14)
        v = self.minv + min(1, max(0, (e.x - 7) / w)) * (self.maxv - self.minv)
        self.var.set(v)
        self.command(v)

    def draw(self):
        try:
            self.delete("all")
            w = self.winfo_width()
            frac = (self.var.get() - self.minv) / max(1e-9, self.maxv - self.minv)
            x = 7 + (w - 14) * min(1, max(0, frac))
            self.create_line(7, 9, w - 7, 9, fill=self.T["card"], width=5, capstyle="round")
            self.create_line(7, 9, x, 9, fill=self.T["acc"], width=5, capstyle="round")
            r = 7 if self.hover else 6
            self.create_oval(x - r, 9 - r, x + r, 9 + r, fill=self.T["fg"], outline="")
        except tk.TclError:
            pass


def _win_style(win, clickthrough):
    """Windows: Fenster ohne Taskleisten-Eintrag, ohne Fokus-Klau und optional klick-durchlaessig."""
    if os.name != "nt":
        return
    try:
        import ctypes
        u = ctypes.windll.user32
        hwnd = u.GetParent(win.winfo_id()) or win.winfo_id()
        st = u.GetWindowLongW(hwnd, -20)
        st |= 0x80000 | 0x80 | 0x08000000          # LAYERED | TOOLWINDOW | NOACTIVATE
        st = (st | 0x20) if clickthrough else (st & ~0x20)   # TRANSPARENT = Klicks gehen durch
        u.SetWindowLongW(hwnd, -20, st)
    except Exception:
        _log.debug("ignoriert", exc_info=True)


class OverlayManager:
    """Overlay wie bei Discord: Widgets ueber dem Spiel. Strg+Shift+O = Bearbeiten-Modus
    (verschieben, anpinnen, ausblenden). Angepinnte Widgets bleiben sichtbar und lassen Klicks durch."""

    BG = "#161616"

    def __init__(self, app):
        self.app = app
        self.edit = False
        # Position, 📌, sichtbar + (neu) Groesse/Deckkraft/Farbe pro Widget – alte Eintraege bleiben erhalten
        self.state = core.clean_ov_widgets(app.cfg.get("ov_widgets"), app.ov_defaults())
        self.wins = {}
        self.dim = None
        self.bar = None
        self.pop = None          # kleines Einstellungs-Fenster (⚙) im Bearbeiten-Modus
        self._sc = 1.0           # Skalierung des Widgets, das gerade gebaut wird
        self.build()

    # ---------- Look pro Widget ----------
    def s(self, n):
        """Groesse n mal Skalierung des aktuellen Widgets."""
        return max(1, int(round(n * self._sc)))

    def acc(self, key):
        return self.state[key].get("color") or self.app.T["acc"]

    def alpha(self, key):
        a = self.state[key].get("alpha", 82) / 100
        return max(a, 0.7) if self.edit else a

    def save(self):
        for k, w in self.wins.items():
            try:
                self.state[k]["x"], self.state[k]["y"] = w.winfo_x(), w.winfo_y()
            except tk.TclError:
                pass
        self.app.cfg["ov_widgets"] = self.state
        self.app._save()

    def close(self):
        self.save()
        for w in list(self.wins.values()) + [self.dim, self.bar, self.pop, getattr(self, "ask", None)]:
            try:
                if w is not None:
                    w.destroy()
            except tk.TclError:
                pass
        self.wins = {}

    # ---------- Aufbau ----------
    def build(self):
        for w in self.wins.values():
            try:
                w.destroy()
            except tk.TclError:
                pass
        self.wins = {}
        for k, title in App.OV_WIDGETS:
            if not self.state[k]["show"]:
                continue
            if not self.edit and not self.state[k]["pinned"]:
                continue
            self.wins[k] = self._make(k, title)

    def _make(self, key, title):
        app, T = self.app, self.app.T
        st = self.state[key]
        self._sc = st.get("scale", 100) / 100
        w = tk.Toplevel(app)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.configure(bg=self.acc(key) if self.edit else self.BG)
        try:
            w.attributes("-alpha", self.alpha(key))     # Transparenz VOR _win_style setzen (Klick-Durchlass)
        except tk.TclError:
            pass
        w.geometry(f"+{st['x']}+{st['y']}")
        w._sc = self._sc
        w._acc = self.acc(key)
        # im Bearbeiten-Modus: Rahmen in Akzentfarbe (wie Discords gestrichelter Rahmen) + Kopfzeile
        body = tk.Frame(w, bg=self.BG, padx=self.s(12), pady=self.s(10))
        body.pack(padx=2 if self.edit else 0, pady=2 if self.edit else 0)
        if self.edit:
            head = tk.Frame(body, bg=self.BG)
            head.pack(fill="x", pady=(0, 6))
            tk.Label(head, text=title, bg=self.BG, fg="#ffffff", font=(FONT, 9, "bold")).pack(side="left")
            pin = tk.Label(head, text="📌", bg=T["acc"] if st["pinned"] else "#2a2d3a", fg="#ffffff",
                           font=(FONT, 9), padx=6, cursor="hand2")
            pin.pack(side="right", padx=(4, 0))
            pin.bind("<Button-1>", lambda e, k=key: self.toggle_pin(k))
            hide = tk.Label(head, text="✕", bg="#2a2d3a", fg="#ffffff", font=(FONT, 9), padx=6, cursor="hand2")
            hide.pack(side="right")
            hide.bind("<Button-1>", lambda e, k=key: self.toggle_show(k))
            gear = tk.Label(head, text="⚙", bg="#2a2d3a", fg="#ffffff", font=(FONT, 9), padx=6, cursor="hand2")
            gear.pack(side="right", padx=(0, 4))
            gear.bind("<Button-1>", lambda e, k=key: self.open_settings(k))
            for wd in (head,) + tuple(x for x in head.winfo_children() if x not in (pin, hide, gear)):
                self._draggable(w, wd, key)
        content = tk.Frame(body, bg=self.BG)
        content.pack(fill="both")
        getattr(self, "_w_" + key)(w, content)
        if self.edit:
            self._draggable(w, body, key)
        w.update_idletasks()
        _win_style(w, clickthrough=not self.edit)
        return w

    def _draggable(self, w, widget, key):
        def start(e):
            w._dx, w._dy = e.x_root - w.winfo_x(), e.y_root - w.winfo_y()

        def drag(e):
            x, y = e.x_root - w._dx, e.y_root - w._dy
            w.geometry(f"+{x}+{y}")
            self.state[key]["x"], self.state[key]["y"] = x, y
        widget.bind("<Button-1>", start, add="+")
        widget.bind("<B1-Motion>", drag, add="+")

    def _lbl(self, parent, text="", size=9, bold=False, fg="#ffffff", **kw):
        return tk.Label(parent, text=text, bg=self.BG, fg=fg, font=(FONT, self.s(size), "bold" if bold else "normal"), **kw)

    # ---------- Widgets ----------
    def _w_music(self, w, f):
        app = self.app
        top = tk.Frame(f, bg=self.BG)
        top.pack(fill="x")
        w.cov = tk.Label(top, bg=self.BG)
        w.cov.pack(side="left")
        tx = tk.Frame(top, bg=self.BG)
        tx.pack(side="left", padx=self.s(10))
        w.t = self._lbl(tx, "", 10, True, width=26, anchor="w")
        w.t.pack(anchor="w")
        w.s = self._lbl(tx, "", 8, fg="#8d93b5", anchor="w")
        w.s.pack(anchor="w")
        w.p = tk.Canvas(f, height=self.s(5), width=self.s(300), bg=self.BG, highlightthickness=0)
        w.p.pack(fill="x", pady=(self.s(8), 2))
        w.vz = None
        if app.ov_viz.get():
            w.vz = tk.Canvas(f, height=self.s(22), width=self.s(300), bg=self.BG, highlightthickness=0)
            w.vz.pack(fill="x", pady=(4, 0))
            w.bars = np.zeros(28)
        if self.edit:
            ctl = tk.Frame(f, bg=self.BG)
            ctl.pack(pady=(4, 0))
            for txt, cmd in [("⏮", app.prev_track), ("⏯", app.play_pause), ("⏭", lambda: app.next_track(False)),
                             ("■", app.engine.sfx.stop)]:
                b = tk.Label(ctl, text=txt, bg="#22263a", fg="#ffffff", font=(FONT, self.s(12)), padx=self.s(12),
                             cursor="hand2")
                b.pack(side="left", padx=3)
                b.bind("<Button-1>", lambda e, c=cmd: c())

    def _w_mic(self, w, f):
        w.m = self._lbl(f, "", 11, True)
        w.m.pack(anchor="w")
        w.lv = tk.Canvas(f, height=self.s(6), width=self.s(180), bg=self.BG, highlightthickness=0)
        w.lv.pack(fill="x", pady=(self.s(6), 0))
        w.cz = self._lbl(f, "", 8, fg="#8d93b5")
        w.cz.pack(anchor="w", pady=(4, 0))

    def _w_sounds(self, w, f):
        app = self.app
        snds = app.sounds[:8]
        if not snds:
            self._lbl(f, "Noch keine Sounds", 9, fg="#8d93b5").pack()
            return
        for i, s in enumerate(snds):
            k = s.get("key")
            txt = s["name"][:14] + (f"  ⌨{k}" if k else "")
            b = tk.Label(f, text=txt, bg=tile_color(s["name"]), fg="#ffffff", font=(FONT, self.s(8), "bold"),
                         width=17, pady=self.s(6), cursor="hand2")
            b.grid(row=i // 2, column=i % 2, padx=3, pady=3)
            b.bind("<Button-1>", lambda e, n=i: app.play_sound(n))

    def _w_lyrics(self, w, f):
        col = self.state["lyrics"].get("color") or (self.app.T["acc2"] if "acc2" in self.app.T else "#22d3ee")
        w.l1 = self._lbl(f, "", 14, True, fg=col, wraplength=self.s(500), justify="center")
        w.l1.pack()
        w.l2 = self._lbl(f, "", 10, fg="#c8c9d6", wraplength=self.s(500), justify="center")
        w.l2.pack()
        w.lines, w.path = None, None

    # ---------- Bearbeiten-Modus ----------
    def set_edit(self, on):
        self.save()
        self.edit = on
        app, T = self.app, self.app.T
        pop_key = getattr(self.pop, "_key", None) if on else None
        for x in (self.dim, self.bar, self.pop) + (() if on else (getattr(self, "ask", None),)):
            try:
                if x is not None:
                    x.destroy()
            except tk.TclError:
                pass
        self.dim = self.bar = self.pop = None
        if on:
            # Bildschirm abdunkeln wie bei Discord
            d = tk.Toplevel(app)
            d.overrideredirect(True)
            d.attributes("-topmost", True)
            try:
                d.attributes("-alpha", 0.45)
            except tk.TclError:
                pass
            d.configure(bg="#000000")
            d.geometry(f"{app.winfo_screenwidth()}x{app.winfo_screenheight()}+0+0")
            d.bind("<Button-1>", lambda e: None)
            self.dim = d
            # Werkzeugleiste oben in der Mitte
            b = tk.Toplevel(app)
            b.overrideredirect(True)
            b.attributes("-topmost", True)
            b.configure(bg="#161616")
            fr = tk.Frame(b, bg="#161616", padx=12, pady=8)
            fr.pack()
            tk.Label(fr, text="Overlay bearbeiten", bg="#161616", fg="#ffffff", font=(FONT, 10, "bold")).pack(side="left", padx=(0, 12))
            for k, title in App.OV_WIDGETS:
                on_ = self.state[k]["show"]
                lb = tk.Label(fr, text=title, bg=T["acc"] if on_ else "#2a2d3a", fg="#ffffff", font=(FONT, 9, "bold"),
                              padx=10, pady=4, cursor="hand2")
                lb.pack(side="left", padx=3)
                lb.bind("<Button-1>", lambda e, kk=k: self.toggle_show(kk))
            for txt, cmd in (("💾 Layout speichern", self.ask_save_layout), ("📂 Layout laden", self.layout_menu)):
                lb = tk.Label(fr, text=txt, bg="#2a2d3a", fg="#ffffff", font=(FONT, 9, "bold"), padx=10, pady=4,
                              cursor="hand2")
                lb.pack(side="left", padx=(8 if txt.startswith("💾") else 3, 0))
                lb.bind("<Button-1>", lambda e, c=cmd: c(e))
            done = tk.Label(fr, text="✔ Fertig", bg="#2fd27a", fg="#04210f", font=(FONT, 9, "bold"), padx=12, pady=4,
                            cursor="hand2")
            done.pack(side="left", padx=(12, 0))
            done.bind("<Button-1>", lambda e: self.set_edit(False))
            tk.Label(fr, text=(app.keymap().get("ov_edit") or "").upper() + " = fertig", bg="#161616", fg="#8d93b5",
                     font=(FONT, 8)).pack(side="left", padx=(10, 0))
            b.update_idletasks()
            b.geometry(f"+{(app.winfo_screenwidth() - b.winfo_reqwidth()) // 2}+18")
            self.bar = b
        self.build()
        if on and self.bar:
            self.bar.lift()
        if pop_key and self.state[pop_key]["show"]:
            self.open_settings(pop_key)

    def toggle_pin(self, k):
        self.state[k]["pinned"] = not self.state[k]["pinned"]
        self.set_edit(True)

    def toggle_show(self, k):
        self.state[k]["show"] = not self.state[k]["show"]
        self.set_edit(self.edit)

    # ---------- ⚙ Einstellungen pro Widget (im Bearbeiten-Modus) ----------
    COLORS = ["", "#22d3ee", "#2fd27a", "#ff5a5f", "#f5a524", "#a855f7", "#ff6ad5", "#ffffff"]

    def replace_state(self, new):
        """Neuen Zustand uebernehmen (z. B. Layout geladen), ohne alte Fensterpositionen zurueckzuschreiben."""
        for w in self.wins.values():
            try:
                w.destroy()
            except tk.TclError:
                pass
        self.wins = {}
        self.state = {k: dict(v) for k, v in new.items()}
        self.set_edit(self.edit)

    def change(self, key, field, value):
        self.state[key][field] = value
        self.set_edit(self.edit)

    def open_settings(self, key):
        """Kleines Fenster neben dem Widget: Groesse, Transparenz, Farbe, ausblenden."""
        try:
            if self.pop is not None:
                self.pop.destroy()
        except tk.TclError:
            pass
        st, app = self.state[key], self.app
        p = tk.Toplevel(app)
        p.overrideredirect(True)
        p.attributes("-topmost", True)
        p.configure(bg=self.acc(key))
        p._key = key
        self.pop = p
        fr = tk.Frame(p, bg=self.BG, padx=12, pady=10)
        fr.pack(padx=2, pady=2)
        head = tk.Frame(fr, bg=self.BG)
        head.pack(fill="x", pady=(0, 6))
        title = dict(App.OV_WIDGETS)[key]
        tk.Label(head, text="⚙ " + title, bg=self.BG, fg="#ffffff", font=(FONT, 10, "bold")).pack(side="left")
        x = tk.Label(head, text="✕", bg="#2a2d3a", fg="#ffffff", font=(FONT, 9), padx=6, cursor="hand2")
        x.pack(side="right")
        x.bind("<Button-1>", lambda e: (p.destroy(), setattr(self, "pop", None)))

        def stepper(label, field, lo, hi, step):
            r = tk.Frame(fr, bg=self.BG)
            r.pack(fill="x", pady=3)
            tk.Label(r, text=label, bg=self.BG, fg="#c8c9d6", font=(FONT, 9), width=12, anchor="w").pack(side="left")
            for txt, d in (("−", -step), ("+", step)):
                b = tk.Label(r, text=txt, bg="#2a2d3a", fg="#ffffff", font=(FONT, 10, "bold"), width=3, cursor="hand2")
                b.bind("<Button-1>", lambda e, d=d: self.change(key, field, min(hi, max(lo, st[field] + d))))
                if d < 0:
                    b.pack(side="left")
                    tk.Label(r, text=f"{st[field]} %", bg=self.BG, fg="#ffffff", font=(FONT, 9, "bold"),
                             width=6).pack(side="left")
                else:
                    b.pack(side="left")
        stepper("Größe", "scale", *core.OV_SCALE, 10)
        stepper("Deckkraft", "alpha", *core.OV_ALPHA, 10)
        r = tk.Frame(fr, bg=self.BG)
        r.pack(fill="x", pady=(5, 3))
        tk.Label(r, text="Farbe", bg=self.BG, fg="#c8c9d6", font=(FONT, 9), width=12, anchor="w").pack(side="left")
        for c in self.COLORS:
            sel = (st.get("color") or "") == c
            chip = tk.Label(r, text="✔" if sel else ("A" if not c else " "), bg=c or app.T["acc"],
                            fg="#000000" if _lum(c or app.T["acc"]) > 140 else "#ffffff",
                            font=(FONT, 8, "bold"), width=2, cursor="hand2",
                            relief="solid" if sel else "flat", bd=1)
            chip.pack(side="left", padx=1)
            chip.bind("<Button-1>", lambda e, c=c: self.change(key, "color", c))
        tk.Label(fr, text="A = Farbe aus dem Design", bg=self.BG, fg="#8d93b5", font=(FONT, 7)).pack(anchor="w")
        hide = tk.Label(fr, text="👁 Ausblenden", bg="#2a2d3a", fg="#ffffff", font=(FONT, 9), padx=8, pady=3,
                        cursor="hand2")
        hide.pack(anchor="w", pady=(6, 0))
        hide.bind("<Button-1>", lambda e: self.toggle_show(key))
        p.update_idletasks()
        sw, sh = app.winfo_screenwidth(), app.winfo_screenheight()
        w = self.wins.get(key)
        if w is not None and w.winfo_exists():
            px = w.winfo_x() + w.winfo_width() + 8
            if px + p.winfo_reqwidth() > sw:
                px = max(0, w.winfo_x() - p.winfo_reqwidth() - 8)
            py = min(max(0, w.winfo_y()), max(0, sh - p.winfo_reqheight()))
        else:
            px, py = (sw - p.winfo_reqwidth()) // 2, 90
        p.geometry(f"+{px}+{py}")
        p.lift()

    # ---------- Layout-Profile ----------
    def ask_save_layout(self, e=None):
        """Namen fuer das Layout abfragen (Fenster bleibt ueber dem abgedunkelten Bildschirm)."""
        app, T = self.app, self.app.T
        try:
            if getattr(self, "ask", None) is not None:
                self.ask.destroy()
        except tk.TclError:
            pass
        d = tk.Toplevel(app, bg="#161616")
        self.ask = d
        d.title("Layout speichern")
        d.attributes("-topmost", True)
        d.resizable(False, False)
        fr = tk.Frame(d, bg="#161616", padx=16, pady=12)
        fr.pack()
        tk.Label(fr, text="Name für dieses Layout (z. B. „Roblox“ oder „Stream“):", bg="#161616", fg="#ffffff",
                 font=(FONT, 9)).pack(anchor="w")
        var = tk.StringVar(value=app.cfg.get("ov_layout_last", ""))
        ent = tk.Entry(fr, textvariable=var, width=30, bg="#22263a", fg="#ffffff", insertbackground="#ffffff",
                       relief="flat", font=(FONT, 10))
        ent.pack(fill="x", ipady=4, pady=(6, 8))

        def ok(*a):
            n = var.get().strip()[:40]
            if n:
                app.ov_save_layout(n)
            d.destroy()
        bf = tk.Frame(fr, bg="#161616")
        bf.pack(fill="x")
        b = tk.Label(bf, text="💾 Speichern", bg=T["acc"], fg=T["acc_fg"], font=(FONT, 9, "bold"), padx=10, pady=3,
                     cursor="hand2")
        b.pack(side="right")
        b.bind("<Button-1>", ok)
        c = tk.Label(bf, text="Abbrechen", bg="#2a2d3a", fg="#ffffff", font=(FONT, 9), padx=10, pady=3, cursor="hand2")
        c.pack(side="right", padx=(0, 6))
        c.bind("<Button-1>", lambda e: d.destroy())
        ent.bind("<Return>", ok)
        ent.bind("<Escape>", lambda e: d.destroy())
        d.update_idletasks()
        d.geometry(f"+{(app.winfo_screenwidth() - d.winfo_reqwidth()) // 2}+80")
        d.lift()
        ent.focus_force()

    def layout_menu(self, e=None):
        app = self.app
        m = tk.Menu(app, tearoff=0)
        lays = app.cfg.get("ov_layouts") or {}
        if not lays:
            m.add_command(label="  Noch keine Layouts – erst „💾 Layout speichern“", state="disabled")
        for n in sorted(lays, key=str.lower):
            m.add_command(label="  " + n, command=lambda n=n: app.ov_load_layout(n))
        x, y = (e.x_root, e.y_root) if e is not None else (app.winfo_pointerx(), app.winfo_pointery())
        m.tk_popup(x, y)

    # ---------- laufend aktualisieren ----------
    def _viz(self, w, T):
        """Balken-Visualizer: Frequenzbaender des aktuellen Musik-Stuecks."""
        d = getattr(self.app.player, "last_dry", None)
        nb = len(w.bars)
        lv = np.zeros(nb)
        if self.app.player.playing and d is not None and len(d) > 64:
            x = d.mean(axis=1) if d.ndim == 2 else d
            spec = np.abs(np.fft.rfft(x * np.hanning(len(x))))
            edges = np.unique(np.geomspace(2, len(spec) - 1, nb + 1).astype(int))
            lv = np.array([spec[a:b].mean() if b > a else 0 for a, b in zip(edges[:-1], edges[1:])])
            lv = np.pad(lv, (0, max(0, nb - len(lv))))[:nb]
            lv = np.clip(np.log10(1 + lv * 4) / 1.6, 0, 1)
        w.bars = np.maximum(lv, w.bars * 0.72)
        cv = w.vz
        cv.delete("all")
        ww, hh = max(40, cv.winfo_width()), int(22 * getattr(w, "_sc", 1))
        bw = ww / nb
        for i, v in enumerate(w.bars):
            h = max(2, v * hh)
            cv.create_rectangle(i * bw + 1, hh - h, (i + 1) * bw - 2, hh, fill=getattr(w, "_acc", T["acc"]), outline="")

    def tick(self):
        app, T = self.app, self.app.T
        w = self.wins.get("music")
        if w is not None and w.winfo_exists():
            if 0 <= app.current < len(app.playlist):
                p = app.playlist[app.current]
                nm = os.path.splitext(os.path.basename(p))[0]
                w.t.config(text=nm[:30])
                w.s.config(text=("▶ läuft" if app.player.playing else "⏸ pausiert") + (f" · {app.view}" if app.view else ""))
                if getattr(w, "_cp", None) != p:
                    w._cp = p
                    img = app.cover_img(p, int(44 * getattr(w, "_sc", 1)), nm)
                    if img:
                        w.cov.config(image=img)
                        w.cov.image = img
            else:
                w.t.config(text="Nichts läuft")
                w.s.config(text=app._game_text() if app.game else "F9 = Play · F10 = Weiter")
            n, pos = app.player.length, app.player.pos
            w.p.delete("all")
            ww = max(10, w.p.winfo_width())
            w.p.create_line(3, 3, ww - 3, 3, fill="#2a2d3a", width=4, capstyle="round")
            if n:
                w.p.create_line(3, 3, 3 + (ww - 6) * min(1, pos / n), 3, fill=getattr(w, "_acc", T["acc"]), width=4,
                                capstyle="round")
            if getattr(w, "vz", None) is not None:
                self._viz(w, T)
        w = self.wins.get("mic")
        if w is not None and w.winfo_exists():
            e = app.engine
            on = app.mic_on.get() and not (e.ptt and not e.ptt_down)
            w.m.config(text="🎙 Mikro an" if on else ("🔇 Push-to-Talk" if e.ptt and app.mic_on.get() else "🔇 Mikro aus"),
                       fg="#2fd27a" if on else "#ff5a5f")
            lvl = min(1.0, getattr(e.mic_proc, "level", 0) * 1.5) if hasattr(e, "mic_proc") else 0
            w.lv.delete("all")
            ww = max(10, w.lv.winfo_width())
            w.lv.create_line(3, 3, ww - 3, 3, fill="#2a2d3a", width=5, capstyle="round")
            w.lv.create_line(3, 3, 3 + (ww - 6) * lvl, 3, fill=self.state["mic"].get("color") or "#2fd27a", width=5,
                             capstyle="round")
            w.cz.config(text="🧼 Live-Zensur an" if e.mic_lc.enabled else "")
        w = self.wins.get("lyrics")
        if w is not None and w.winfo_exists():
            kw = getattr(app, "kara", None)
            if 0 <= app.current < len(app.playlist):
                p = app.playlist[app.current]
                src = (app.checks.get(p) or {}).get("source") or p
                if w.path != src:
                    w.path, w.lines = src, None
                    w.l1.config(text="…")
                    w.l2.config(text="")

                    def work(path=src, ww=w):
                        try:
                            d = get_lyrics(path)
                        except Exception:
                            d = {}
                        ww.lines = [tuple(x) for x in (d.get("synced") or [])]
                    threading.Thread(target=work, daemon=True).start()
                elif w.lines:
                    t = app.player.song_time()
                    i = -1
                    for k, (tt, _) in enumerate(w.lines):
                        if tt <= t + 0.15:
                            i = k
                        else:
                            break
                    clean = lambda s: BAD_RE.sub(lambda m: core.censor(m.group(0)), s)
                    w.l1.config(text=clean(w.lines[i][1]) if i >= 0 else "♪")
                    w.l2.config(text=clean(w.lines[i + 1][1]) if i + 1 < len(w.lines) else "")
                elif w.lines == []:
                    w.l1.config(text="Kein Songtext gefunden")
            else:
                w.l1.config(text="🎤 Songtext erscheint hier")
                w.l2.config(text="")


class App(tk.Tk):
    PROFILE_DEFAULTS = {
        "roblox": dict(music=100, boost=1, vopt=True, lock=True, duck=True, mic_vol=100, mic_on=True),
        "discord": dict(music=100, boost=0, vopt=False, lock=False, duck=True, mic_vol=100, mic_on=True),
    }

    def __init__(self):
        super().__init__()
        # Fehler in Klick-Funktionen landen im Protokoll statt still zu verschwinden
        self.report_callback_exception = lambda et, ev, tb: _log.error("Fehler in der Oberfläche", exc_info=(et, ev, tb))
        global FONT, FONT_H
        try:
            fams = set(tkfont.families(self))
            if "Segoe UI Variable Display" in fams:
                FONT_H = "Segoe UI Variable Display"
            if "Segoe UI Variable Text" in fams:
                FONT = "Segoe UI Variable Text"
        except Exception:
            _log.debug("ignoriert", exc_info=True)
        self.title("CleanVC")
        self.geometry("1200x820")
        self.minsize(1050, 700)
        self.cfg = {}
        try:
            with open(CONFIG, encoding="utf-8") as f:
                self.cfg = core.load_config_dict(f)        # kein Dict -> {}, Infinity/NaN entfernt
        except Exception:
            _log.debug("ignoriert", exc_info=True)
        if i18n:
            i18n.set_lang(i18n.resolve(self.cfg.get("lang")))
        self.player = Player()
        self.fx = VoiceFX()
        self.engine = Engine(self.player, self.fx)
        self.cen_log = self._load_cen_log()
        for lc in (self.engine.mic_lc, self.engine.app_ring, self.engine.dc_ring):
            lc.on_hit = lambda src, word, sure: self.hotq.put(("cen_hit", (src, word, sure)))
        self.appcap = AppCapture(self.engine.app_ring)
        self.dccap = core.MultiCapture(self.engine.dc_ring)
        self.hotq = queue.Queue()
        self.checkq = queue.Queue()
        self.coverq = queue.Queue()
        self.playlist, self.sounds, self.trims, self.profiles = [], [], {}, {}
        self.current, self.sel, self.sb_sel = -1, -1, -1
        self.playlists, self.view, self.upnext, self.play_ctx = {}, None, [], None
        self.checks, self.durs, self.imgs = {}, {}, {}
        try:
            with open(LYR_CACHE, encoding="utf-8") as f:
                self.checks = json.load(f)
        except Exception:
            _log.debug("ignoriert", exc_info=True)
        self.ins, self.outs = list_devices() if sd else ([], [])
        self._init_vars()
        self._load_state()
        self._st_init()                 # 📊 Statistik-Seite: Datei laden, Session zaehlen
        self._dash_init()
        threading.Thread(target=self._check_worker, daemon=True).start()
        threading.Thread(target=self._cover_worker, daemon=True).start()
        self.censorq = queue.Queue()
        self.censoring = set()
        threading.Thread(target=self._censor_worker, daemon=True).start()
        self.page = self.cfg.get("page") if self.cfg.get("page") in ("dash", "music", "sounds", "mixer", "mic", "app", "stats", "settings") else "dash"
        self._build_ui()
        self._apply_profile(self.target.get())
        for p in self.playlist:
            self._queue_check(p)
            self.coverq.put(p)
        self._hotkeys()
        for v in (self.cen_mode, self.cen_freq, self.cen_vol, self.cen_sound):
            v.trace_add("write", self._beep_changed)
        ico = os.path.join(BASE_DIR, "CleanVC.ico")
        if os.path.exists(ico):
            try:
                self.iconbitmap(ico)
            except Exception:
                _log.debug("ignoriert", exc_info=True)
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.after(100, self._poll)
        self._warm = threading.Thread(target=core.warm_up, daemon=True)
        self.after(30, self._warm.start)
        self.after(200, self._autostart)
        self.after(3000, lambda: self.check_updates(silent=True))
        self.after(1200, self._lc_apply)
        if extras is not None:
            threading.Thread(target=self._game_worker, daemon=True).start()
            threading.Thread(target=self._presence_worker, daemon=True).start()
        if "--min" in sys.argv:
            self.after(300, self.iconify)
        if self.overlay_on.get():
            self.after(1500, lambda: (self.toggle_overlay() if not getattr(self, "ovm", None) else None))
        if self.remote_on.get():
            self.after(2000, lambda: self.toggle_remote(quiet=True))
        if self.cfg.get("dc_on"):
            self.after(1500, lambda: self.toggle_dc() if not self.engine.dc_on else None)

    # ═════════════════════════════ Zustand ═════════════════════════════
    def _init_vars(self):
        V = tk
        self.mic_var, self.out_var, self.mon_var = V.StringVar(), V.StringVar(), V.StringVar()
        self.vol_music, self.vol_mic = V.DoubleVar(value=100), V.DoubleVar(value=100)
        self.vol_mon, self.vol_duck = V.DoubleVar(value=60), V.DoubleVar(value=35)
        self.vol_sfx, self.vol_app = V.DoubleVar(value=90), V.DoubleVar(value=80)
        self.vol_dc = V.DoubleVar(value=100)
        self.lc_app, self.lc_dc = V.BooleanVar(value=False), V.BooleanVar(value=False)
        self.lc_delay = V.DoubleVar(value=5)
        self.lc_mic, self.lc_mic_delay = V.BooleanVar(value=False), V.DoubleVar(value=2)
        self.lc_speed = V.StringVar(value="fast")
        self.lc_mic_mode = V.StringVar(value="silence")    # silence | beep (nur fuers eigene Mikro)
        self.ptt_on, self.ptt_key = V.BooleanVar(value=False), V.StringVar(value="caps lock")
        self.eq_bass, self.eq_mid, self.eq_treble = V.DoubleVar(value=0), V.DoubleVar(value=0), V.DoubleVar(value=0)
        self.xfade = V.DoubleVar(value=0)
        self.overlay_on = V.BooleanVar(value=False)
        self.autostart = V.BooleanVar(value=False)
        self.remote_on = V.BooleanVar(value=False)
        self.spot_var = V.StringVar()
        self.game_detect, self.game_auto = V.BooleanVar(value=True), V.BooleanVar(value=True)
        self.wish_on, self.wish_token = V.BooleanVar(value=False), V.StringVar(value="")
        self.join_on, self.join_owner, self.join_sound = V.BooleanVar(value=False), V.StringVar(value=""), V.StringVar(value="")
        self.ov_viz = V.BooleanVar(value=True)
        self.find_var, self.song_filter = V.StringVar(value=""), V.StringVar(value="all")
        self.yt_clean = V.BooleanVar(value=False)
        self.smart_queue = V.BooleanVar(value=True)     # Zufall: keine Wiederholungen, Kuenstler wechseln
        self.rbx_rules = V.BooleanVar(value=True)
        self.rbx_guard = V.BooleanVar(value=True)
        self.game = None
        self.norm = V.BooleanVar(value=True)
        self.dc_status = V.BooleanVar(value=False)
        self.dc_appid = V.StringVar(value="")
        self.sleep_at = None          # Zeitpunkt (time.time()) fuer den Sleep-Timer
        self.sleep_after_song = False
        self.boost, self.target = V.IntVar(value=0), V.StringVar(value="roblox")
        self.mic_on, self.duck, self.mon_voice = V.BooleanVar(value=True), V.BooleanVar(value=True), V.BooleanVar(value=False)
        self.mic_on.trace_add("write", lambda *a: getattr(self, "_mic_loaded", False) and self._save_later())
        self.vopt, self.lock = V.BooleanVar(value=True), V.BooleanVar(value=True)
        self.shuffle, self.loop = V.BooleanVar(value=False), V.BooleanVar(value=True)
        self.fx_var = V.StringVar(value="Normal")
        self.yt_var, self.yt_sb_var = V.StringVar(), V.StringVar()
        self.sb_mode = V.StringVar(value="overlap")       # overlap | exclusive | toggle
        self.cen_mode = V.StringVar(value="beep")          # beep | sound | silence
        self.cen_freq, self.cen_vol = V.DoubleVar(value=1000), V.DoubleVar(value=50)
        self.cen_sound = V.StringVar(value="")
        self.theme_name = V.StringVar(value="Schlicht")
        self.accent = ""
        self.app_sel = V.StringVar(value="")
        self.status_txt = TrVar(value="")             # Statuszeile: Texte laufen durch tr()
        self.hear_beep = V.BooleanVar(value=True)
        self.stable = V.BooleanVar(value=True)
        self.auto_censor = V.BooleanVar(value=True)
        self.cen_sens = V.StringVar(value="normal")        # Empfindlichkeit: locker | normal | streng
        self.mic_hpf, self.mic_auto = V.BooleanVar(value=True), V.BooleanVar(value=False)
        self.mic_bass, self.mic_treble, self.mic_gate = V.DoubleVar(value=0), V.DoubleVar(value=0), V.DoubleVar(value=0)
        self.mic_ns, self.mic_ns_amt = V.BooleanVar(value=True), V.DoubleVar(value=60)

    def _load_state(self):
        c = self.cfg
        self.playlist = [p for p in c.get("playlist", []) if os.path.exists(p)]
        pls = c.get("playlists") if isinstance(c.get("playlists"), dict) else {}
        self.playlists = {n: [p for p in l if p in self.playlist] for n, l in pls.items() if isinstance(l, list)}
        self.favorites = [p for p in core.clean_favorites(c.get("favorites")) if p in self.playlist]   # ♥
        self.history = core.clean_history(c.get("history"))                                          # 🕘
        self.smart_queue.set(c.get("smart_queue") is not False)
        self.view = (c.get("view") if isinstance(c.get("view"), str) and
                     (c.get("view") in self.playlists or c.get("view") in core.VIRTUAL_VIEWS) else None)
        snd = c.get("sounds") if isinstance(c.get("sounds"), list) else []
        self.sounds = [x for x in snd if isinstance(x, dict) and os.path.exists(str(x.get("path", "")))]
        self.sound_boards = core.clean_boards(c.get("sound_boards"))
        _known = {x.get("name") for x in self.sounds}
        for _items in self.sound_boards.values():      # Sounds, die es nicht mehr gibt, aus den Boards nehmen
            _items[:] = [n for n in _items if n in _known]
        sbb = c.get("sb_board")
        self.sb_board = sbb if isinstance(sbb, str) and sbb in self.sound_boards else core.ALL_BOARD
        self.trims = {k: tuple(v) for k, v in c.get("trims", {}).items()}
        self.profiles = c.get("profiles", {})
        for key, var in [("mon_vol", self.vol_mon), ("duck_lvl", self.vol_duck), ("sfx_vol", self.vol_sfx),
                         ("app_vol", self.vol_app), ("dc_vol", self.vol_dc), ("cen_freq", self.cen_freq), ("cen_vol", self.cen_vol)]:
            if key in c:
                var.set(c[key])
        for key, var in [("fx", self.fx_var), ("sb_mode", self.sb_mode), ("cen_mode", self.cen_mode),
                         ("cen_sound", self.cen_sound), ("theme", self.theme_name), ("target", self.target)]:
            if key in c:
                var.set(c[key])
        migrate = not c.get("ui4")
        if migrate:                       # schlichtes Design: einmalig auf "Schlicht" umstellen
            self.theme_name.set("Schlicht")
        if self.theme_name.get() not in THEMES:
            self.theme_name.set("Schlicht")
        self.accent = "" if migrate else c.get("accent", "")
        self.hear_beep.set(c.get("hear_beep", True))
        self.stable.set(c.get("stable", True))
        self.engine.stable = self.stable.get()
        self.auto_censor.set(c.get("auto_censor", True))
        mp = c.get("mic_proc", {})
        self.mic_hpf.set(mp.get("hpf", True))
        self.mic_auto.set(mp.get("auto", False))
        self.mic_bass.set(mp.get("bass", 0))
        self.mic_treble.set(mp.get("treble", 0))
        self.mic_gate.set(mp.get("gate", 0))
        self.mic_ns.set(mp.get("ns", True))
        self.mic_ns_amt.set(mp.get("ns_amt", 60))
        mpr = c.get("mic_profiles")
        self.mic_profiles = {n: v for n, v in mpr.items() if isinstance(v, dict)} if isinstance(mpr, dict) else {}
        self._apply_mic()
        self.engine.hear_beep = self.hear_beep.get()
        self.shuffle.set(c.get("shuffle", False))
        self.loop.set(c.get("loop", True))
        ins = [l for l, _ in self.ins]
        outs = [l for l, _ in self.outs]

        def pick(saved, pool, pref):
            if saved in pool:
                return saved
            for key in pref:
                for l in pool:
                    if all(k.lower() in l.lower() for k in key):
                        return l
            return pool[0] if pool else ""
        dmic = dout = ""
        try:
            dmic = sd.query_devices(sd.default.device[0])["name"]
            dout = sd.query_devices(sd.default.device[1])["name"]
        except Exception:
            _log.debug("ignoriert", exc_info=True)
        # Mikro: DEINE Wahl bleibt gespeichert (mic_pref) – auch wenn das Headset mal fehlt oder Windows es umbenennt.
        # Nie automatisch ein virtuelles Geraet (z. B. „CABLE Output“) als Mikro nehmen.
        self.mic_pref = c.get("mic_pref") or c.get("mic") or ""
        self._mic_missing = None
        real_ins = [l for l in ins if not core.is_virtual_device(l)]
        found = core.match_device(self.mic_pref, ins)
        if found:
            self.mic_var.set(found)
        else:
            dm = "" if core.is_virtual_device(dmic) else dmic
            self.mic_var.set(pick(None, real_ins or ins, [(dm[:25], "MME"), (dm[:25],), ("MME",)]) if dm or real_ins
                             else "")
            if self.mic_pref:
                self._mic_missing = self.mic_pref
        self.out_var.set(core.match_device(c.get("out"), outs)
                         or pick(None, outs, [("CABLE Input", "MME"), ("CABLE Input",)]))
        mon = c.get("mon")
        self.mon_var.set("(aus)" if mon == "(aus)" else core.match_device(mon, outs)
                         or pick(None, ["(aus)"] + outs, [(dout[:25], "MME"), (dout[:25],)]))
        if "roblox" not in self.profiles and "music" in c:   # alte Einstellungen uebernehmen
            b = c.get("boost", 0)
            self.profiles["roblox"] = dict(music=c.get("music", 100), boost=2 if b is True else int(b or 0),
                                           vopt=True, lock=c.get("roblox_mode", True), duck=True,
                                           mic_vol=c.get("mic_vol", 0), mic_on=c.get("mic_on", False))
        self.fx_var.set("Normal")         # kein Voicechanger mehr – Stimme bleibt unveraendert
        self.fx.set("Normal")
        self.engine.sfx.volume = self.vol_sfx.get() / 100
        self.engine.app_vol = self.vol_app.get() / 100
        self.engine.dc_vol = self.vol_dc.get() / 100
        self.lc_app.set(c.get("lc_app", False))
        self.lc_dc.set(c.get("lc_dc", False))
        self.lc_delay.set(c.get("lc_delay", 5))
        self.lc_mic.set(c.get("lc_mic", False))
        self.lc_mic_delay.set(c.get("lc_mic_delay", 2))
        self.lc_speed.set(c.get("lc_speed", "fast"))
        self.lc_mic_mode.set(c.get("lc_mic_mode", "silence"))
        self.ptt_on.set(c.get("ptt_on", False))
        self.ptt_key.set(c.get("ptt_key", "caps lock"))
        self.engine.ptt = self.ptt_on.get()
        eq = c.get("eq", {})
        self.eq_bass.set(eq.get("bass", 0))
        self.eq_mid.set(eq.get("mid", 0))
        self.eq_treble.set(eq.get("treble", 0))
        self.xfade.set(c.get("xfade", 0))
        self.overlay_on.set(c.get("overlay", False))
        self.remote_on.set(c.get("remote", False))
        self.autostart.set(bool(extras and extras.autostart_enabled()))
        self.overlay_pos = c.get("overlay_pos", None)
        self.game_detect.set(c.get("game_detect", True))
        self.game_auto.set(c.get("game_auto", True))
        # 🎮 Spiel-Profile (alte "Playlist pro Spiel" einmalig uebernehmen) + 🖼 Overlay-Layouts
        c["game_profiles"] = core.clean_game_profiles(c.get("game_profiles"),
                                                      None if "game_profiles" in c else c.get("game_playlists"))
        c["ov_layouts"] = core.clean_ov_layouts(c.get("ov_layouts"))
        if isinstance(c.get("fx_state"), dict):          # neue, kombinierbare Effekte
            self.player.fx.set_state(c["fx_state"])
        else:                                           # alte Konfiguration: nur ein Modus-String
            self.player.fx.mode = c.get("music_fx", "normal") if c.get("music_fx") in core.MusicFX.MODES else "normal"
        fp = c.get("fx_presets")
        self.fx_presets = {str(n): core.MusicFX.clean_state(v) for n, v in fp.items()} if isinstance(fp, dict) else {}
        self.wish_on.set(bool(c.get("wish_on")))
        self.wish_token.set(c.get("wish_token", ""))
        self.join_on.set(bool(c.get("join_on")))
        self.join_owner.set(c.get("join_owner", ""))
        self.join_sound.set(c.get("join_sound", ""))
        self.ov_viz.set(c.get("ov_viz", True))
        self.rbx_rules.set(c.get("rbx_rules", True))
        self.rbx_guard.set(c.get("rbx_guard", True))
        self.song_filter.set(c.get("song_filter", "all"))
        # ab 4.4: Standard ist die Original-Version (CleanVC zensiert selbst) – einmalig umstellen
        self.yt_clean.set(bool(c.get("yt_clean", False)) if c.get("ytv2") else False)
        core.YT_CLEAN = self.yt_clean.get()
        core.ROBLOX_RULES = self.rbx_rules.get()
        # 🧠 Smart Censor: eigene Woerter, Ausnahmen, Empfindlichkeit (robust gegen kaputte Werte)
        _wl = core.set_word_lists(c.get("custom_words"), c.get("allow_words"))
        if getattr(_wl, "rejected", ()):
            _log.info("Eigene Wörter verworfen (zu kurz/ungültig): %s", list(_wl.rejected))
        self.cen_sens.set(c.get("cen_sens") if c.get("cen_sens") in core.SENS_LEVELS else "normal")
        self._apply_sens()
        self.after(2500, self._sync_censored_playlists)
        if not c.get("lyr_fix1"):
            # einmalig: Songs ohne gefundenen Songtext mit der verbesserten Suche nochmal pruefen
            self.cfg["lyr_fix1"] = True
            self.after(4000, lambda: [self._queue_check(p, force=True) for p, ck in list(self.checks.items())
                                      if p in self.playlist and ck.get("flag") is None and not ck.get("manual")])
        if (self.wish_on.get() or self.join_on.get()) and self.wish_token.get():
            self.after(3000, self._wish_changed)
        self.norm.set(c.get("normalize", True))
        self.dc_status.set(c.get("dc_status", True))
        self.dc_appid.set(c.get("dc_appid") or DISCORD_APP_ID)
        core.Player.normalize = self.norm.get()
        self.stats = c.get("stats", {})
        self._apply_eq()
        self.engine.mon_vol = self.vol_mon.get() / 100
        self.engine.duck_level = self.vol_duck.get() / 100

    def _save(self):
        prof = dict(self.profiles)
        prof[self.target.get()] = self._collect_profile()
        cfg = dict(ui3=True, ui4=True, mic=self.mic_var.get(), mic_pref=getattr(self, "mic_pref", "") or self.mic_var.get(), out=self.out_var.get(), mon=self.mon_var.get(),
                   mon_vol=self.vol_mon.get(), duck_lvl=self.vol_duck.get(), sfx_vol=self.vol_sfx.get(),
                   app_vol=self.vol_app.get(), dc_vol=self.vol_dc.get(), dc_on=self.engine.dc_on, lc_app=self.lc_app.get(), lc_dc=self.lc_dc.get(), lc_delay=self.lc_delay.get(), lc_mic=self.lc_mic.get(), lc_mic_delay=self.lc_mic_delay.get(), lc_speed=self.lc_speed.get(), lc_mic_mode=self.lc_mic_mode.get(), ptt_on=self.ptt_on.get(), ptt_key=self.ptt_key.get(), xfade=self.xfade.get(), overlay=self.overlay_on.get(), remote=self.remote_on.get(),
                   ov_widgets=self.cfg.get("ov_widgets"), keys=self.cfg.get("keys", {}), game_detect=self.game_detect.get(), normalize=self.norm.get(), dc_status=self.dc_status.get(), dc_appid=self.dc_appid.get().strip(), stats=getattr(self, "stats", {}), game_auto=self.game_auto.get(),
                   music_fx=self.player.fx.mode, fx_state=self.player.fx.get_state(),
                   fx_presets=getattr(self, "fx_presets", {}), sound_boards=getattr(self, "sound_boards", {}),
                   sb_board=getattr(self, "sb_board", core.ALL_BOARD), game_playlists=core.game_playlists_from_profiles(self.cfg.get("game_profiles", {})),
                   game_profiles=self.cfg.get("game_profiles", {}), ov_layouts=self.cfg.get("ov_layouts", {}),
                   ov_layout_last=self.cfg.get("ov_layout_last", ""),
                   wish_on=self.wish_on.get(), wish_token=self.wish_token.get().strip(), join_on=self.join_on.get(),
                   join_owner=self.join_owner.get().strip(), join_sound=self.join_sound.get(), ov_viz=self.ov_viz.get(), rbx_rules=self.rbx_rules.get(), rec_secs=self.cfg.get("rec_secs", 5), mini_pos=self.cfg.get("mini_pos"), rbx_guard=self.rbx_guard.get(), mic_on_global=self.mic_on.get(), lyr_fix1=self.cfg.get("lyr_fix1", False), song_filter=self.song_filter.get(), yt_clean=self.yt_clean.get(), ytv2=True,
                   remote_key=self.cfg.get("remote_key"), wish_cfg=self.cfg.get("wish_cfg", {}),
                   remote_devices=extras.remote_cfg_devices(self) if extras else self.cfg.get("remote_devices", []),
                   eq=dict(bass=self.eq_bass.get(), mid=self.eq_mid.get(), treble=self.eq_treble.get()), fx=self.fx_var.get(), playlist=self.playlist, sounds=self.sounds,
                   trims=self.trims, profiles=prof, target=self.target.get(), sb_mode=self.sb_mode.get(),
                   cen_mode=self.cen_mode.get(), cen_freq=self.cen_freq.get(), cen_vol=self.cen_vol.get(),
                   cen_sound=self.cen_sound.get(), cen_sens=self.cen_sens.get(),
                   custom_words=list(core.CUSTOM_WORDS), allow_words=list(core.ALLOW_WORDS), theme=self.theme_name.get(), accent=self.accent,
                   shuffle=self.shuffle.get(), loop=self.loop.get(), hear_beep=self.hear_beep.get(), stable=self.stable.get(),
                   auto_censor=self.auto_censor.get(), playlists=self.playlists, view=self.view,
                   favorites=getattr(self, "favorites", []), history=getattr(self, "history", []), smart_queue=self.smart_queue.get(),
                   mic_proc=dict(hpf=self.mic_hpf.get(), auto=self.mic_auto.get(), bass=self.mic_bass.get(),
                                 treble=self.mic_treble.get(), gate=self.mic_gate.get(),
                                 ns=self.mic_ns.get(), ns_amt=self.mic_ns_amt.get()),
                   mic_profiles=getattr(self, "mic_profiles", {}),
                   page=self.page, tray_close=self.tray_close.get(), tray_v2=True, tray_hint=self.cfg.get("tray_hint", False))
        if i18n and self.cfg.get("lang") in i18n.LANGS:
            cfg["lang"] = self.cfg["lang"]          # 🌐 nur eine bewusst gewaehlte Sprache speichern
        if self.cfg.get("versions_checked_v1"):
            cfg["versions_checked_v1"] = True
        try:
            with open(CONFIG, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=1)
        except Exception:
            _log.debug("ignoriert", exc_info=True)

    # ═════════════════════════════ Design / Bausteine ═════════════════════════════
    @property
    def T(self):
        t = dict(THEMES[self.theme_name.get()])
        if self.accent:
            t["acc"] = self.accent
            t["acc_fg"] = "#000000" if _lum(self.accent) > 140 else "#ffffff"
        return t

    def _style(self):
        T = self.T
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure(".", background=T["bg"], foreground=T["fg"], fieldbackground=T["card"], bordercolor=T["card"],
                    lightcolor=T["card"], darkcolor=T["card"], troughcolor=T["card"], font=(FONT, 9))
        s.configure("Horizontal.TScale", background=T["acc"], troughcolor=T["card"], sliderthickness=14,
                    bordercolor=T["panel"], lightcolor=T["acc"], darkcolor=T["acc"])
        s.configure("TCombobox", fieldbackground=T["card"], background=T["card"], foreground=T["fg"],
                    arrowcolor=T["fg"], selectbackground=T["card"], selectforeground=T["fg"], padding=5)
        s.map("TCombobox", fieldbackground=[("readonly", T["card"])], foreground=[("readonly", T["fg"])],
              selectbackground=[("readonly", T["card"])], selectforeground=[("readonly", T["fg"])],
              background=[("readonly", T["card"])])
        s.layout("Slim.Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
            ("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
        s.configure("Slim.Vertical.TScrollbar", background=T["card"], troughcolor=T["bg"], bordercolor=T["bg"],
                    lightcolor=T["card"], darkcolor=T["card"], gripcount=0, width=8, arrowsize=8)
        s.map("Slim.Vertical.TScrollbar", background=[("active", T["hover"]), ("pressed", T["muted"])],
              lightcolor=[("active", T["hover"])], darkcolor=[("active", T["hover"])])
        self.option_add("*TCombobox*Listbox.background", T["card"])
        self.option_add("*TCombobox*Listbox.foreground", T["fg"])
        self.option_add("*TCombobox*Listbox.selectBackground", T["acc"])
        self.option_add("*TCombobox*Listbox.selectForeground", T["acc_fg"])

    def lbl(self, parent, text="", size=9, bold=False, muted=False, bg=None, **kw):
        T = self.T
        fg = kw.pop("fg", None) or (T["muted"] if muted else T["fg"])
        kw.setdefault("anchor", "w")
        fam = FONT_H if size >= 14 else FONT
        return tk.Label(parent, text=text, bg=bg or parent["bg"], fg=fg,
                        font=(fam, size, "bold" if bold else "normal"), **kw)

    def btn(self, parent, text, cmd, accent=False, small=False, width=None, bg=None):
        return RButton(parent, text, cmd, self.T, kind="accent" if accent else "normal", small=small,
                       width=width, bgcol=bg if (bg and not accent) else None)

    def seg(self, parent, var, options, cmd=None, bg=None):
        """Pillen-Umschalter (z. B. Aus | Boost | Mega)."""
        T = self.T
        f = RoundBox.make(parent, T["card"], radius=18, pad=3)
        row = tk.Frame(f, bg=T["card"])
        row.pack()
        btns = []

        def paint(*a):
            for val, b in btns:
                try:
                    on = var.get() == val
                    b.kind = "accent" if on else "ghost"
                    b._bgcol = None
                    b.draw()
                except tk.TclError:
                    pass

        def pick(val):
            var.set(val)
            paint()
            if cmd:
                cmd()
        for val, txt in options:
            b = RButton(row, txt, lambda v=val: pick(v), T, kind="ghost", small=True)
            b.pack(side="left")
            btns.append((val, b))
        tid = var.trace_add("write", paint)
        row.bind("<Destroy>", lambda e: (var.trace_remove("write", tid) if e.widget is row else None))
        paint()
        f.shell.configure(width=sum(int(b["width"]) for _, b in btns) + 6)
        return f

    def header(self, page, title, subtitle="", icon="♪"):
        """Schlichter Seitenkopf: grosser Titel, kurzer Untertitel, rechts Platz fuer Knoepfe."""
        T = self.T
        top = tk.Frame(page, bg=T["bg"])
        top.pack(fill="x", pady=(4, 16))
        right = tk.Frame(top, bg=T["bg"])
        right.pack(side="right", anchor="n", pady=(8, 0))
        left = tk.Frame(top, bg=T["bg"])
        left.pack(side="left", fill="x", expand=True)
        self.lbl(left, title, 24, bold=True).pack(anchor="w")
        if subtitle:
            self.lbl(left, subtitle, 9, muted=True, wraplength=640, justify="left").pack(anchor="w", pady=(2, 0))
        return right

    def toggle(self, parent, text, var, cmd=None):
        T = self.T
        return tk.Checkbutton(parent, text=text, variable=var, command=cmd, bg=parent["bg"], fg=T["fg"],
                              selectcolor=T["card"], activebackground=parent["bg"], activeforeground=T["fg"],
                              font=(FONT, 9), highlightthickness=0, bd=0, cursor="hand2", anchor="w")

    def slider(self, parent, text, var, cb, maxv=100, width=None, unit="%", minv=0):
        T = self.T
        row = tk.Frame(parent, bg=parent["bg"])
        self.lbl(row, text, width=14).pack(side="left")
        val = self.lbl(row, f"{int(var.get())}{unit}", muted=True, width=7)
        var.trace_add("write", lambda *a: val.config(text=f"{int(var.get())}{unit}") if val.winfo_exists() else None)
        Slider(row, var, maxv, lambda v: cb(float(v)), T, length=width or 200, minv=minv).pack(
            side="left", fill="x", expand=True, padx=6)
        val.pack(side="left")
        return row

    def card(self, parent, title=None, pad=16):
        T = self.T
        c = RoundBox.make(parent, T["panel"], radius=18, pad=pad)
        if title:
            self.lbl(c, title, 11, bold=True).pack(anchor="w", pady=(0, 10))
        return c

    def scroll_area(self, parent):
        T = self.T
        outer = tk.Frame(parent, bg=T["bg"])
        cv = tk.Canvas(outer, bg=T["bg"], highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(outer, orient="vertical", command=cv.yview, style="Slim.Vertical.TScrollbar")
        inner = tk.Frame(cv, bg=T["bg"])
        win = cv.create_window(0, 0, window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>", lambda e: cv.itemconfigure(win, width=e.width))
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        def wheel(e):
            cv.yview_scroll(int(-e.delta / 120) if e.delta else (1 if e.num == 5 else -1), "units")
        def leave(e):
            try:      # nur abmelden, wenn die Maus den Bereich wirklich verlassen hat (nicht beim Wechsel in eine Karte)
                x, y = cv.winfo_pointerxy()
                if cv.winfo_rootx() <= x < cv.winfo_rootx() + cv.winfo_width() and \
                        cv.winfo_rooty() <= y < cv.winfo_rooty() + cv.winfo_height():
                    return
            except tk.TclError:
                pass
            cv.unbind_all("<MouseWheel>")
            cv.unbind_all("<Button-4>")
            cv.unbind_all("<Button-5>")
        for w in (cv, inner):
            w.bind("<Enter>", lambda e: (cv.bind_all("<MouseWheel>", wheel), cv.bind_all("<Button-4>", wheel),
                                         cv.bind_all("<Button-5>", wheel)))
            w.bind("<Leave>", leave)
        outer.canvas = cv
        return outer, inner

    def cover_img(self, path, size, name=""):
        """Cover-Bild als PhotoImage (oder bunte Kachel mit Anfangsbuchstabe)."""
        key = (path, size)
        if key in self.imgs:
            return self.imgs[key]
        img = None
        if Image is not None:
            cf = core._cover_file(path) if path else None
            try:
                if cf and os.path.exists(cf):
                    im = Image.open(cf).convert("RGB")
                    w, h = im.size
                    m = min(w, h)
                    im = im.crop(((w - m) // 2, (h - m) // 2, (w + m) // 2, (h + m) // 2)).resize((size, size), Image.LANCZOS)
                else:
                    im = Image.new("RGB", (size, size), tile_color(name or "?"))
                    d = ImageDraw.Draw(im)
                    ch = (name.strip()[:1] or "♪").upper()
                    from PIL import ImageFont
                    fnt = None
                    fonts = ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf") if ch.isalnum() else \
                        ("seguisym.ttf", "segoeuib.ttf", "DejaVuSans-Bold.ttf")
                    for fn in fonts:
                        try:
                            fnt = ImageFont.truetype(fn, int(size * 0.45))
                            break
                        except Exception:
                            _log.debug("ignoriert", exc_info=True)
                    if fnt is None:
                        fnt = ImageFont.load_default()
                    d.text((size / 2, size / 2), ch, fill="white", anchor="mm", font=fnt)
                mask = Image.new("L", (size, size), 0)
                ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1], radius=max(4, size // 8), fill=255)
                bgc = Image.new("RGB", (size, size), self.T["panel"])
                bgc.paste(im, (0, 0), mask)
                img = ImageTk.PhotoImage(bgc)
            except Exception:
                img = None
        if img is not None and path:
            if os.path.exists(core._cover_file(path)):
                self.imgs[key] = img
        return img

    # ═════════════════════════════ Oberfläche ═════════════════════════════
    def _build_ui(self):
        for w in self.winfo_children():
            if isinstance(w, tk.Toplevel):
                continue      # Overlay, Karaoke & Dialoge offen lassen
            w.destroy()
        self.imgs = {}
        T = self.T
        self._style()
        self.configure(bg=T["bg"])
        root = tk.Frame(self, bg=T["bg"])
        root.pack(fill="both", expand=True)
        self._build_playerbar(root)
        body = tk.Frame(root, bg=T["bg"])
        body.pack(fill="both", expand=True)
        self._build_sidebar(body)
        self.main = tk.Frame(body, bg=T["bg"])
        self.main.pack(side="left", fill="both", expand=True)
        self.pages = {}
        for name, fn in [("dash", self._page_dash), ("music", self._page_music), ("sounds", self._page_sounds), ("mixer", self._page_mixer),
                         ("mic", self._page_mic),
                         ("app", self._page_app), ("stats", self._page_stats), ("settings", self._page_settings)]:
            f = tk.Frame(self.main, bg=T["bg"])
            fn(f)
            self.pages[name] = f
        self.show(self.page)

    def show(self, name):
        self.page = name
        for n, f in self.pages.items():
            f.pack_forget()
        self.pages[name].pack(fill="both", expand=True, padx=22, pady=(18, 10))
        T = self.T
        for n, b in self.nav.items():
            on = n == name
            b.kind = "nav"
            b._bgcol = T["card"] if on else None
            b._fg = T["fg"] if on else T["muted"]
            if not on:
                b.kind = "ghost"
            b.draw()
        if name == "mixer" and not getattr(self, "_mix_job", None):
            self._mixer_tick()       # Pegelanzeige laeuft nur, solange das Mischpult offen ist
        if name == "dash" and not getattr(self, "_dash_job", None):
            self._dash_tick()        # Übersicht frischt sich nur auf, solange sie sichtbar ist
        if name == "stats":
            self._st_render()        # Statistik beim Öffnen frisch auswerten

    def _build_sidebar(self, body):
        T = self.T
        sb = tk.Frame(body, bg=T["side"], width=236)
        sb.pack(side="left", fill="y")
        sb.pack_propagate(False)
        head = tk.Frame(sb, bg=T["side"])
        head.pack(fill="x", padx=18, pady=(18, 12))
        logo = tk.Canvas(head, width=40, height=40, bg=T["side"], highlightthickness=0)
        logo.create_oval(2, 2, 38, 38, fill=T["acc"], outline="")
        logo.create_text(20, 20, text="♪", fill=T["acc_fg"], font=(FONT, 15, "bold"))
        logo.pack(side="left")
        tt = tk.Frame(head, bg=T["side"])
        tt.pack(side="left", padx=10)
        self.lbl(tt, "CleanVC", 16, bold=True, bg=T["side"]).pack(anchor="w")
        self.lbl(tt, f"Version {VERSION}", 7, muted=True, bg=T["side"]).pack(anchor="w")
        self.lbl(sb, "MENÜ", 7, bold=True, muted=True, bg=T["side"]).pack(anchor="w", padx=22, pady=(0, 6))
        self.nav = {}
        for key, txt in [("dash", "🏠    Übersicht"), ("music", "🎵    Musik"), ("sounds", "🔊    Soundboard"), ("mixer", "🎚    Mischpult"),
                         ("mic", "🎙    Mikrofon"),
                         ("app", "🎧    App-Sound"), ("stats", "📊    Statistik"), ("settings", "⚙    Einstellungen")]:
            b = RButton(sb, txt, lambda k=key: self.show(k), T, kind="ghost", fill_x=True, anchor="w", font_size=10,
                        fg=T["muted"])
            b.h = 36
            b.configure(height=36)
            b.pack(fill="x", padx=12, pady=0)
            self.nav[key] = b
        tk.Frame(sb, bg=_mix(T["side"], T["fg"], 0.08), height=1).pack(fill="x", padx=20, pady=10)
        self.lbl(sb, "ICH SPIELE GERADE AUF", 7, bold=True, muted=True, bg=T["side"]).pack(anchor="w", padx=22)
        tg = RoundBox.make(sb, T["panel"], radius=14, pad=4)
        tg.pack(fill="x", padx=14, pady=(8, 4))
        tbtn = {}

        def paint_target(*a):
            for val, b in tbtn.items():
                on = self.target.get() == val
                b._bgcol = (T["acc"] if val == "roblox" else "#5865f2") if on else None
                b.kind = "accent" if on else "ghost"
                b._fg = "#ffffff" if on else T["muted"]
                b.draw()

        def pick(val):
            self.target.set(val)
            paint_target()
            self._switch_target()
        trow = tk.Frame(tg, bg=T["panel"])
        trow.pack(fill="x")
        for val, txt in [("roblox", "🎮 Roblox"), ("discord", "💬 Discord")]:
            b = RButton(trow, txt, lambda v=val: pick(v), T, kind="ghost", small=True, fill_x=True)
            b.pack(side="left", fill="x", expand=True)
            tbtn[val] = b
        paint_target()
        self.game_lbl = self.lbl(sb, self._game_text(), 9, bold=True, bg=T["side"], wraplength=200, justify="left",
                                 fg=T["fg"] if self.game else T["muted"])
        self.game_lbl.pack(anchor="w", padx=20, pady=(8, 0))
        self.target_hint = self.lbl(sb, "", 8, muted=True, bg=T["side"], wraplength=190, justify="left")
        self.target_hint.pack(anchor="w", padx=20, pady=(2, 0))
        bottom = tk.Frame(sb, bg=T["side"])
        bottom.pack(side="bottom", fill="x", padx=18, pady=16)
        self.conn_lbl = self.lbl(bottom, "● Verbindung aus", 9, bold=True, bg=T["side"], fg=RED)
        self.conn_lbl.pack(anchor="w")
        self.meter = tk.Canvas(bottom, height=6, bg=_mix(T["side"], T["fg"], 0.08), highlightthickness=0)
        self.meter.pack(fill="x", pady=(6, 10))
        km = self.keymap()
        nice = lambda k: (km.get(k) or "–").upper()
        hk = (f"{nice('prev')} Zurück · {nice('play')} Play/Pause\n{nice('next')} Weiter · {nice('mic')} Mikro"
              if keyboard else "Hotkeys aus (Paket fehlt)")
        self.lbl(bottom, hk, 8, muted=True, bg=T["side"], justify="left").pack(anchor="w")

    def _build_playerbar(self, root):
        T = self.T
        bar = tk.Frame(root, bg=T["side"], height=104)
        bar.pack(side="bottom", fill="x")
        bar.pack_propagate(False)
        self.pb_bar, self._pb_bg = bar, T["side"]
        tk.Frame(root, bg=T["card"], height=1).pack(side="bottom", fill="x")
        left = tk.Frame(bar, bg=T["side"], width=400)
        left.pack(side="left", fill="y", padx=(16, 0))
        left.pack_propagate(False)
        self.pb_cover = tk.Label(left, bg=T["side"])
        self.pb_cover.pack(side="left", pady=14)
        tx = tk.Frame(left, bg=T["side"])
        tx.pack(side="left", fill="x", expand=True, padx=12)
        ex = tk.Frame(tx, bg=T["side"])           # Knoepfe unter dem Titel -> Titel bekommt die ganze Breite
        for txt, cb in [("⋮", self._current_menu), ("≡", self._queue_menu), ("✨", self._fx_menu), ("⏾", self._sleep_menu),
                        ("⧉", lambda e: self.toggle_mini())]:
            b = tk.Label(ex, text=txt, bg=T["side"], fg=T["muted"], font=(FONT, 13, "bold"), padx=5, cursor="hand2")
            b.pack(side="left")
            b.bind("<Button-1>", lambda e, c=cb: c(e))
            b.bind("<Enter>", lambda e, w=b: w.config(fg=T["fg"]))
            b.bind("<Leave>", lambda e, w=b: w.config(fg=T["acc"] if ((w is getattr(self, "sleep_btn", None) and
                                                                        (self.sleep_at or self.sleep_after_song)) or
                                                                       (w is getattr(self, "fx_btn", None) and
                                                                        self.player.fx.mode != "normal")) else T["muted"]))
            if txt == "⏾":
                self.sleep_btn = b
            if txt == "✨":
                self.fx_btn = b
                if self.player.fx.mode != "normal":
                    b.config(fg=T["acc"])
        self.pb_title = self.lbl(tx, "Nichts ausgewählt", 10, bold=True, bg=T["side"])
        self.pb_title.pack(anchor="w", pady=(12, 0))
        self.pb_sub = self.lbl(tx, "", 8, muted=True, bg=T["side"], textvariable=self.status_txt)
        self.pb_sub.pack(anchor="w")
        ex.pack(anchor="w", pady=(2, 0))
        right = tk.Frame(bar, bg=T["side"])
        right.pack(side="right", fill="y", padx=16)
        rt = tk.Frame(right, bg=T["side"])
        rt.pack(pady=(10, 2), anchor="e")
        self.lbl(rt, "Lauter:", 8, muted=True, bg=T["side"]).pack(side="left", padx=(0, 6))
        self.seg(rt, self.boost, [(0, "Aus"), (1, "Boost"), (2, "Mega")],
                 cmd=self._boost_changed).pack(side="left")
        rb = tk.Frame(right, bg=T["side"])
        rb.pack(anchor="e")
        self.lbl(rb, "🔈", 10, bg=T["side"]).pack(side="left")
        self.music_vol_lbl = self.lbl(rb, f"{int(self.vol_music.get())}%", 8, muted=True, bg=T["side"], width=5)

        def mv(v):
            v = float(v)
            if self._guard_on() and v > self.RBX_MAX_VOL:
                v = self.RBX_MAX_VOL
                self.after_idle(lambda: self.vol_music.set(self.RBX_MAX_VOL))
                self.status_txt.set(f"🛡 Roblox-Schutz: Musik im Roblox-Modus höchstens {self.RBX_MAX_VOL} %")
            self.player.volume = v / 100
            self.music_vol_lbl.config(text=f"{int(v)}%")
        Slider(rb, self.vol_music, 200, mv, T, length=150).pack(side="left", padx=6)
        self.vol_music.trace_add("write", lambda *a: self.music_vol_lbl.config(text=f"{int(self.vol_music.get())}%")
                                 if self.music_vol_lbl.winfo_exists() else None)
        self.music_vol_lbl.pack(side="left")
        rc = tk.Frame(right, bg=T["side"])
        rc.pack(anchor="e", pady=(2, 0))
        hp = tk.Label(rc, text="🎧", bg=T["side"], fg=T["muted"], font=(FONT, 10), cursor="hand2")
        hp.pack(side="left")
        hp.bind("<Button-1>", self._monitor_menu)
        self.mon_lbl = self.lbl(rc, "", 8, muted=True, bg=T["side"], width=11, anchor="w", cursor="hand2")

        def monv(v):
            self.engine.mon_vol = float(v) / 100
            self._mon_text()
            self._save_later()
        Slider(rc, self.vol_mon, 200, monv, T, length=150).pack(side="left", padx=6)
        self.mon_lbl.pack(side="left")
        self.mon_lbl.bind("<Button-1>", self._monitor_menu)
        self._mon_text()
        mid = tk.Frame(bar, bg=T["side"])
        mid.pack(side="left", fill="both", expand=True, padx=20)
        ctr = tk.Frame(mid, bg=T["side"])
        ctr.pack(pady=(14, 4))
        self.pb_heart = tk.Label(ctr, text="♡", bg=T["side"], fg=T["muted"], font=(FONT, 15), cursor="hand2",
                                 padx=8, width=2)
        self.pb_heart.pack(side="left")
        self.pb_heart.bind("<Button-1>", self._pb_heart_click)
        for txt, cmd in [("⇄", self._toggle_shuffle), ("⏮", self.prev_track)]:
            b = tk.Label(ctr, text=txt, bg=T["side"], fg=T["muted"], font=(FONT, 15), cursor="hand2", padx=8)
            b.bind("<Button-1>", lambda e, c=cmd: c())
            b.pack(side="left")
            if txt == "⇄":
                self.shuf_btn = b
        self.play_btn = tk.Canvas(ctr, width=44, height=44, bg=T["side"], highlightthickness=0, cursor="hand2")
        self.play_btn.pack(side="left", padx=10)
        self.play_btn.bind("<Button-1>", lambda e: self.play_pause())
        for txt, cmd in [("⏭", lambda: self.next_track(False)), ("↻", self._toggle_loop)]:
            b = tk.Label(ctr, text=txt, bg=T["side"], fg=T["muted"], font=(FONT, 15), cursor="hand2", padx=8)
            b.bind("<Button-1>", lambda e, c=cmd: c())
            b.pack(side="left")
            if txt == "↻":
                self.loop_btn = b
        tk.Label(ctr, text="", bg=T["side"], font=(FONT, 15), padx=8, width=2).pack(side="left")   # Gegenstueck zum ♡
        pr = tk.Frame(mid, bg=T["side"])
        pr.pack(fill="x")
        self.t_now = self.lbl(pr, "0:00", 8, muted=True, bg=T["side"], width=5)
        self.t_now.pack(side="left")
        self.prog = tk.Canvas(pr, height=14, bg=T["side"], highlightthickness=0, cursor="hand2")
        self.prog.pack(side="left", fill="x", expand=True, padx=6)
        self.prog.bind("<Button-1>", self._seek_click)
        self.t_len = self.lbl(pr, "0:00", 8, muted=True, bg=T["side"], width=5)
        self.t_len.pack(side="left")
        self._draw_play()
        self._refresh_mode_btns()
        self._update_playerbar_info()

    # ───────────── Sleep-Timer ─────────────
    def _fx_menu(self, e):
        m = self._menu()
        fx = self.player.fx
        m.add_command(label="  ✨  MUSIK-EFFEKT  (hören alle im VC)", state="disabled")
        m.add_separator()
        for k, name in core.MusicFX.MODES.items():
            mark = "●" if fx.mode == k else "  "
            m.add_command(label=f"  {mark}  {name}", command=lambda k=k: self.set_music_fx(k))
        if fx.mode == core.MusicFX.CUSTOM:
            m.add_command(label="  ●  Eigene Mischung: " + fx.describe()[:40], state="disabled")
        presets = getattr(self, "fx_presets", {})
        if presets:
            m.add_separator()
            m.add_command(label="  MEINE PRESETS", state="disabled")
            cur = fx.get_state()
            for n in sorted(presets, key=str.lower):
                mark = "●" if presets[n] == cur else "  "
                m.add_command(label=f"  {mark}  {n}", command=lambda n=n: self.load_fx_preset(n))
        m.add_separator()
        m.add_command(label="  🎛  Effekt-Studio …  (Effekte mischen)", command=self.open_fx_studio)
        m.tk_popup(e.x_root, e.y_root)

    def set_music_fx(self, k):
        self.player.fx.mode = k
        self.cfg["music_fx"] = k
        self._fx_changed(save_now=True)

    def _fx_changed(self, save_now=False):
        """Nach jeder Effekt-Aenderung: ✨-Knopf faerben, Statuszeile, Studio-Fenster, speichern."""
        fx = self.player.fx
        if getattr(self, "fx_btn", None) and self.fx_btn.winfo_exists():
            self.fx_btn.config(fg=self.T["acc"] if fx.mode != "normal" else self.T["muted"])
        self.status_txt.set("✨ Effekt: " + fx.describe())
        sync = getattr(self, "_fx_studio_sync", None)
        if sync:
            sync()
        if getattr(self, "_fx_save_job", None):
            self.after_cancel(self._fx_save_job)
            self._fx_save_job = None
        if save_now:
            self._save()
        else:                       # Regler: erst speichern, wenn man kurz loslaesst
            self._fx_save_job = self.after(700, lambda: (setattr(self, "_fx_save_job", None), self._save()))

    def load_fx_preset(self, name):
        st = getattr(self, "fx_presets", {}).get(name)
        if st is None:
            return
        self.player.fx.set_state(st)
        self._fx_changed(save_now=True)
        self.status_txt.set(f"✨ Preset geladen: {name}")

    def save_fx_preset(self, parent=None):
        name = simpledialog.askstring(APP, "Name für dein Preset:", parent=parent or self,
                                      initialvalue="" if self.player.fx.mode in core.MusicFX.MODES else "Mein Effekt")
        name = (name or "").strip()[:40]
        if not name:
            return None
        if name in self.fx_presets and not messagebox.askyesno(APP, f"„{name}“ gibt es schon. Überschreiben?",
                                                                parent=parent or self):
            return None
        self.fx_presets[name] = self.player.fx.get_state()
        self._save()
        self.status_txt.set(f"✨ Preset gespeichert: {name}")
        return name

    def export_fx_presets(self, parent=None):
        if not self.fx_presets:
            messagebox.showinfo(APP, "Du hast noch keine eigenen Presets gespeichert.", parent=parent or self)
            return
        path = filedialog.asksaveasfilename(parent=parent or self, title="Presets exportieren", defaultextension=".json",
                                            initialfile="CleanVC-Effekte.json", filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(core.fx_presets_to_json(self.fx_presets))
            self.status_txt.set(f"✨ {len(self.fx_presets)} Presets exportiert")
        except Exception as ex:
            messagebox.showerror(APP, f"Konnte nicht speichern:\n{ex}", parent=parent or self)

    def import_fx_presets(self, parent=None):
        path = filedialog.askopenfilename(parent=parent or self, title="Presets importieren",
                                          filetypes=[("JSON", "*.json"), ("Alle Dateien", "*.*")])
        if not path:
            return 0
        try:
            with open(path, encoding="utf-8") as f:
                got = core.fx_presets_from_json(f.read())
        except Exception as ex:
            messagebox.showerror(APP, f"Datei konnte nicht gelesen werden:\n{ex}", parent=parent or self)
            return 0
        for n, st in got.items():
            k, i = n, 2
            while k in self.fx_presets and self.fx_presets[k] != st:
                k, i = f"{n} ({i})", i + 1
            self.fx_presets[k] = st
        self._save()
        self.status_txt.set(f"✨ {len(got)} Presets importiert")
        return len(got)

    def open_fx_studio(self):
        """Effekt-Studio: alle Musik-Effekte einzeln an/aus + Staerke, eigene Presets."""
        T = self.T
        old = getattr(self, "_fx_win", None)
        if old is not None and old.winfo_exists():
            old.deiconify()
            old.lift()
            return
        win = tk.Toplevel(self, bg=T["bg"])
        self._fx_win = win
        win.title("✨ Effekt-Studio")
        win.geometry("940x640")
        win.minsize(860, 560)
        fx = self.player.fx
        V = tk
        tempo = V.StringVar(value=fx.state["tempo"])
        flags = {k: V.BooleanVar(value=fx.state[k]) for k in ("reverb", "bass", "karaoke", "echo", "pitch")}
        nums = {k: V.DoubleVar(value=fx.state[k]) for k in core.MusicFX.RANGES}
        busy = {"v": False}

        def push(key, value):
            if busy["v"]:
                return
            fx.set(key, value)
            self._fx_changed()

        def num_cb(key):
            def cb(v):
                v = round(v)
                nums[key].set(v)
                push(key, v)
            return cb

        def sync():
            if not win.winfo_exists():
                return
            busy["v"] = True
            try:
                s = fx.state
                tempo.set(s["tempo"])
                for k, var in flags.items():
                    if bool(var.get()) != s[k]:
                        var.set(s[k])
                for k, var in nums.items():
                    if var.get() != s[k]:
                        var.set(s[k])
                info.config(text="Gerade aktiv: " + fx.describe())
            finally:
                busy["v"] = False
        self._fx_studio_sync = sync

        def closed(e=None):
            if e is None or e.widget is win:
                self._fx_studio_sync = None
        win.bind("<Destroy>", closed)

        head = tk.Frame(win, bg=T["bg"])
        head.pack(fill="x", padx=18, pady=(14, 0))
        self.lbl(head, "✨  Effekt-Studio", 16, bold=True).pack(side="left")
        self.btn(head, "Alles aus", lambda: self.set_music_fx("normal"), small=True).pack(side="right")
        info = self.lbl(win, "", 9, muted=True)
        info.pack(anchor="w", padx=20, pady=(2, 0))
        self.lbl(win, "Effekte lassen sich mischen – alle im Voice-Chat hören das Ergebnis.", 8,
                 muted=True).pack(anchor="w", padx=20)
        body = tk.Frame(win, bg=T["bg"])
        body.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        cols = [tk.Frame(body, bg=T["bg"]) for _ in range(2)]
        for i, c in enumerate(cols):
            c.pack(side="left", fill="both", expand=True, padx=(0, 10) if i == 0 else (10, 0))

        def fx_row(box, key, title, desc, last=False):
            r = self.setting_row(box, title, desc, last=True)
            self.switch(r, flags[key], lambda k=key: push(k, bool(flags[k].get()))).pack()
            return r

        def sub_slider(box, text, key, unit, last=False):
            row = tk.Frame(box, bg=T["panel"])
            row.pack(fill="x", padx=18, pady=(0, 10 if last else 4))
            lo, hi = core.MusicFX.RANGES[key]
            self.slider(row, text, nums[key], num_cb(key), maxv=hi, minv=lo, unit=unit, width=170).pack(fill="x")

        box = self.section(cols[0], "Tempo")
        r = self.setting_row(box, "Geschwindigkeit", "Slowed = langsamer & tiefer, Nightcore = schneller & höher", last=True)
        self.seg(r, tempo, [("normal", "Normal"), ("slowed", "Slowed"), ("nightcore", "Nightcore")],
                 cmd=lambda: push("tempo", tempo.get()), bg=T["panel"]).pack()
        box = self.section(cols[0], "Raum")
        fx_row(box, "reverb", "Hall", "Klingt wie in einer großen Halle")
        sub_slider(box, "Stärke", "reverb_mix", " %")
        tk.Frame(box, bg=_mix(T["panel"], T["fg"], 0.06), height=1).pack(fill="x", padx=18)
        fx_row(box, "echo", "Echo", "Wiederholt den Ton kurz danach", last=True)
        sub_slider(box, "Verzögerung", "echo_ms", " ms")
        sub_slider(box, "Nachhall", "echo_fb", " %")
        sub_slider(box, "Lautstärke", "echo_mix", " %", last=True)

        box = self.section(cols[1], "Klang")
        fx_row(box, "bass", "Bass-Boost", "Mehr Wumms im Bass")
        sub_slider(box, "Stärke", "bass_db", " dB")
        tk.Frame(box, bg=_mix(T["panel"], T["fg"], 0.06), height=1).pack(fill="x", padx=18)
        fx_row(box, "pitch", "Tonhöhe", "Höher oder tiefer, ohne das Tempo zu ändern")
        sub_slider(box, "Halbtöne", "pitch_st", " HT")
        tk.Frame(box, bg=_mix(T["panel"], T["fg"], 0.06), height=1).pack(fill="x", padx=18)
        fx_row(box, "karaoke", "Karaoke", "Nimmt den Gesang raus (klappt nicht bei jedem Song)", last=True)

        box = self.section(cols[1], "Meine Presets")
        pr = tk.Frame(box, bg=T["panel"])
        pr.pack(fill="x", padx=14, pady=10)
        pick = tk.StringVar()
        cb = ttk.Combobox(pr, textvariable=pick, state="readonly", width=22)
        cb.pack(side="left", fill="x", expand=True, ipady=2)

        def refill(sel=None):
            names = sorted(self.fx_presets, key=str.lower)
            cb.config(values=names)
            pick.set(sel if sel in names else (names[0] if names else ""))
            if not names:
                pick.set("")
        cb.bind("<<ComboboxSelected>>", lambda e: self.load_fx_preset(pick.get()))

        def do_save():
            n = self.save_fx_preset(win)
            if n:
                refill(n)

        def do_del():
            n = pick.get()
            if n in self.fx_presets and messagebox.askyesno(APP, f"Preset „{n}“ löschen?", parent=win):
                del self.fx_presets[n]
                self._save()
                refill()
        pb = tk.Frame(box, bg=T["panel"])
        pb.pack(fill="x", padx=14, pady=(0, 6))
        for txt, cmd, acc in (("💾 Speichern …", do_save, True), ("Laden", lambda: self.load_fx_preset(pick.get()), False),
                              ("Löschen", do_del, False)):
            self.btn(pb, txt, cmd, accent=acc, small=True).pack(side="left", padx=(0, 6))
        pb2 = tk.Frame(box, bg=T["panel"])
        pb2.pack(fill="x", padx=14, pady=(0, 12))
        self.btn(pb2, "⇪ Export (.json) …", lambda: self.export_fx_presets(win), small=True).pack(side="left", padx=(0, 6))
        self.btn(pb2, "⇩ Import …", lambda: (self.import_fx_presets(win), refill(pick.get())),
                 small=True).pack(side="left")
        hint = self.lbl(box, "", 8, muted=True, bg=T["panel"], wraplength=380, justify="left")
        hint.pack(anchor="w", padx=16, pady=(0, 10))

        def refill(sel=None, _old=refill):
            _old(sel)
            hint.config(text="" if self.fx_presets else
                        "Noch keine eigenen Presets – stell oben Effekte ein und tippe auf „Speichern“.")
        refill()
        sync()

    def _sleep_menu(self, e):
        import time as _t
        m = self._menu()
        if self.sleep_at:
            rest = max(0, int(self.sleep_at - _t.time()))
            m.add_command(label=f"  ⏾  Musik stoppt in {rest // 60}:{rest % 60:02d}", state="disabled")
        elif self.sleep_after_song:
            m.add_command(label="  ⏾  Musik stoppt nach diesem Song", state="disabled")
        else:
            m.add_command(label="  ⏾  SLEEP-TIMER", state="disabled")
        m.add_separator()
        for mins in (15, 30, 45, 60, 90):
            m.add_command(label=f"       In {mins} Minuten stoppen", command=lambda n=mins: self.set_sleep(n))
        m.add_command(label="       Nach diesem Song stoppen", command=lambda: self.set_sleep("song"))
        if self.sleep_at or self.sleep_after_song:
            m.add_separator()
            m.add_command(label="  ✕   Timer aus", command=lambda: self.set_sleep(None))
        m.tk_popup(e.x_root, e.y_root)

    def set_sleep(self, v):
        import time as _t
        self.sleep_after_song = v == "song"
        self.sleep_at = (_t.time() + v * 60) if isinstance(v, int) else None
        on = bool(self.sleep_at or self.sleep_after_song)
        if getattr(self, "sleep_btn", None) and self.sleep_btn.winfo_exists():
            self.sleep_btn.config(fg=self.T["acc"] if on else self.T["muted"])
        self.status_txt.set("⏾ Sleep-Timer: " + ("aus" if not on else ("nach diesem Song" if self.sleep_after_song
                                                                          else f"{v} Minuten")))

    def _sleep_tick(self):
        import time as _t
        if not self.sleep_at:
            return
        rest = self.sleep_at - _t.time()
        base = self.vol_music.get() / 100
        if rest <= 0:
            self.player.playing = False
            self.player.volume = base
            self.set_sleep(None)
            self.status_txt.set("⏾ Sleep-Timer: Musik gestoppt. Gute Nacht 🌙")
        elif rest < 8:
            self.player.volume = base * rest / 8      # sanft ausblenden

    # ───────────── Statistiken ─────────────
    def _stats_tick(self):
        import time as _t
        now = _t.time()
        dt = now - getattr(self, "_st_last", now)
        self._st_last = now
        if not self._st_enabled():          # „Statistik sammeln“ aus (oder Modul fehlt) -> nichts zaehlen
            return
        if not (self.player.playing and 0 <= self.current < len(self.playlist)) or dt > 2:
            return
        p = self.playlist[self.current]
        src = (self.checks.get(p) or {}).get("source") or p      # zensierte Version zaehlt fuers Original
        st = self.stats.setdefault(src, {"plays": 0, "secs": 0.0})
        st["secs"] = st.get("secs", 0.0) + dt
        if getattr(self, "_st_song", None) != self.current:
            self._st_song, self._st_played = self.current, 0.0
        self._st_played += dt
        if self._st_played >= 30 and not getattr(self, "_st_counted", None) == (self.current, id(self.player.data)):
            self._st_counted = (self.current, id(self.player.data))
            st["plays"] = st.get("plays", 0) + 1
            st["last"] = int(now)
            self._st_count("play", src)
        self._st_save = getattr(self, "_st_save", 0) + dt
        if self._st_save > 60:
            self._st_save = 0
            self._save()

    def _mon_text(self):
        if not getattr(self, "mon_lbl", None) or not self.mon_lbl.winfo_exists():
            return
        off = self.mon_var.get() in ("", "(aus)")
        self.mon_lbl.config(text="Ich höre: aus" if off else f"Ich höre: {int(self.vol_mon.get())}%")

    def _save_later(self):
        if getattr(self, "_sv_job", None):
            self.after_cancel(self._sv_job)
        self._sv_job = self.after(800, self._save)

    def _monitor_menu(self, e):
        """Schnell auswaehlen, wo DU die Musik hoerst (oder aus)."""
        m = self._menu()
        cur = self.mon_var.get()
        m.add_command(label="  🎧  WO HÖRE ICH DIE MUSIK?", state="disabled")
        m.add_command(label=("  ✔  " if cur in ("", "(aus)") else "       ") + "Gar nicht (nur die anderen hören sie)",
                      command=lambda: self._set_monitor("(aus)"))
        m.add_separator()
        for lab, _ in self.outs:
            if "CABLE" in lab:
                continue           # das virtuelle Kabel ist nicht zum Hoeren da
            m.add_command(label=("  ✔  " if lab == cur else "       ") + lab[:60], command=lambda l=lab: self._set_monitor(l))
        m.tk_popup(e.x_root, e.y_root)

    def _set_monitor(self, lab):
        self.mon_var.set(lab)
        self._mon_text()
        self._save()
        if self.engine.running:
            self._restart_engine()
        self.status_txt.set("🎧 Mithören: " + ("aus" if lab == "(aus)" else lab[:40]))

    def _draw_play(self):
        T = self.T
        c = self.play_btn
        c.delete("all")
        c.create_oval(2, 2, 42, 42, fill=T["fg"], outline="")
        ic = self._pb_bg if hasattr(self, "_pb_bg") else T["side"]
        if self.player.playing:
            rrect(c, 15, 13, 20, 31, 2, fill=ic, outline="")
            rrect(c, 24, 13, 29, 31, 2, fill=ic, outline="")
        else:
            c.create_polygon(18, 12, 18, 32, 32, 22, fill=ic, outline="", smooth=False)
        self._play_state = self.player.playing

    def _refresh_mode_btns(self):
        T = self.T
        self.shuf_btn.config(fg=T["acc"] if self.shuffle.get() else T["muted"])
        self.loop_btn.config(fg=T["acc"] if self.loop.get() else T["muted"])

    def _toggle_shuffle(self):
        self.shuffle.set(not self.shuffle.get())
        self._refresh_mode_btns()

    def _toggle_loop(self):
        self.loop.set(not self.loop.get())
        self._refresh_mode_btns()

    def _update_playerbar_info(self):
        if 0 <= self.current < len(self.playlist):
            p = self.playlist[self.current]
            name = os.path.splitext(os.path.basename(p))[0]
            self.pb_title.config(text=name[:42] + ("…" if len(name) > 42 else ""))
            img = self.cover_img(p, 60, name)
        else:
            self.pb_title.config(text="Nichts ausgewählt")
            img = self.cover_img(None, 60, "♪")
        if img:
            self.pb_cover.config(image=img)
            self.pb_cover.image = img
        self._pb_heart_refresh()
        self._tint_playerbar()

    def _tint_playerbar(self):
        """Player-Leiste bekommt einen Hauch der Cover-Farbe (wie bei Spotify)."""
        T = self.T
        col = None
        if Image is not None and 0 <= self.current < len(self.playlist):
            cf = core._cover_file(self.playlist[self.current])
            if os.path.exists(cf):
                try:
                    im = Image.open(cf).convert("RGB").resize((24, 24))
                    px = list(im.getdata())
                    px.sort(key=lambda p: max(p) - min(p), reverse=True)   # die buntesten Pixel
                    top = px[:120]
                    col = "#%02x%02x%02x" % tuple(sum(p[k] for p in top) // len(top) for k in range(3))
                except Exception:
                    col = None
        new = _mix(T["side"], col, 0.14) if col else T["side"]
        old = getattr(self, "_pb_bg", T["side"])
        if new == old:
            return

        def walk(w):
            for ch in w.winfo_children():
                try:
                    if str(ch.cget("bg")) == old:
                        ch.configure(bg=new)
                except tk.TclError:
                    pass
                walk(ch)
        try:
            if self.pb_bar.cget("bg") == old:
                self.pb_bar.configure(bg=new)
            walk(self.pb_bar)
        except tk.TclError:
            return
        self._pb_bg = new
        self._draw_play()

    # ───────────── Seite: Musik ─────────────
    def _page_music(self, page):
        T = self.T
        top = self.header(page, "Musik", "Deine Songs, Playlisten und YouTube-Downloads – sauber für Roblox & Discord.", "♪")
        self.auto_btn = RButton(top, "🧼  Auto-Zensur", lambda: (self.auto_censor.set(not self.auto_censor.get()),
                                                               self._auto_changed()), T, small=True)
        self.auto_btn.pack(side="left", padx=4)
        self.lock_btn = RButton(top, "🔒  Jugendschutz", lambda: (self.lock.set(not self.lock.get()), self._lock_changed()),
                                T, small=True)
        self.lock_btn.pack(side="left", padx=4)
        # Suche / YouTube
        sr = RoundBox.make(page, T["panel"], radius=18, pad=10)
        sr.pack(fill="x", pady=(0, 12))
        ent = tk.Entry(sr, textvariable=self.yt_var, bg=T["card"], fg=T["fg"], insertbackground=T["fg"],
                       relief="flat", font=(FONT, 10), highlightthickness=0)
        ent.pack(side="left", fill="x", expand=True, ipady=7, padx=(0, 8))
        ent.bind("<Return>", lambda e: self.yt_download("playlist"))
        self._placeholder(ent, self.yt_var, "🔎  Songname oder Link (YouTube, Spotify, SoundCloud, Apple Music, Deezer …) – auch ganze Playlisten")
        self.btn(sr, "⬇  Laden", lambda: self.yt_download("playlist"), accent=True).pack(side="left", padx=2)
        self.btn(sr, "📥 Mehrere", self.batch_dialog).pack(side="left", padx=2)
        self.btn(sr, "+ Dateien", self.add_files).pack(side="left", padx=2)
        self.btn(sr, "+ Ordner", self.add_folder).pack(side="left", padx=2)
        rc = RoundBox.make(page, T["panel"], radius=16, pad=6)          # ✨ Empfehlungen (online)
        rc.pack(fill="x", pady=(0, 12))
        self.lbl(rc, "✨  Ähnliche Songs entdecken", 10, bold=True, bg=T["panel"]).pack(side="left", padx=(10, 8))
        self.btn(rc, "✨ Vorschläge zeigen", self.recs_dialog, small=True, bg=T["card"]).pack(side="right", padx=4)
        self.btn(rc, "🔁 Originale holen", self.fix_versions_dialog, small=True, bg=T["card"]).pack(side="right", padx=4)
        self.lbl(rc, "passend zum ausgewählten oder laufenden Song · Empfehlungen kommen von Deezer (Internet)", 8,
                 muted=True, bg=T["panel"]).pack(side="left")    # nach den Knoepfen packen -> wird gekuerzt, nicht die Knoepfe
        # Playlisten-Reiter
        self.chip_row = tk.Frame(page, bg=T["bg"])
        self.chip_row.pack(fill="x", pady=(0, 10))
        # Kopf der aktuellen Ansicht
        vh = tk.Frame(page, bg=T["bg"])
        vh.pack(fill="x", pady=(0, 8))
        self.view_title = self.lbl(vh, "", 14, bold=True)
        self.view_title.pack(side="left")
        self.btn(vh, "▶ Alle abspielen", lambda: self.play_view(False), accent=True, small=True).pack(side="left", padx=(14, 4))
        self.btn(vh, "⇄ Zufällig", lambda: self.play_view(True), small=True).pack(side="left", padx=4)
        self.view_more = tk.Label(vh, text="⋮", bg=T["bg"], fg=T["muted"], font=(FONT, 14, "bold"), padx=8,
                                  cursor="hand2")
        self.view_more.bind("<Button-1>", self._view_menu)
        self.count_lbl = self.lbl(vh, "", 8, muted=True)
        self.count_lbl.pack(side="right")
        self.lbl(vh, "Tipp: Rechtsklick oder ⋮ bei einem Song für alle Optionen", 8, muted=True).pack(side="right", padx=12)
        sr = tk.Frame(page, bg=T["bg"])
        sr.pack(fill="x", pady=(0, 8))
        sbox = RoundBox.make(sr, T["card"], radius=16, pad=2)
        sbox.pack(side="left", fill="x", expand=True)
        ent = tk.Entry(sbox, textvariable=self.find_var, bg=T["card"], fg=T["fg"], insertbackground=T["fg"],
                       relief="flat", font=(FONT, 10), highlightthickness=0, bd=0)
        ent.pack(fill="x", padx=12, ipady=6)
        self._placeholder(ent, self.find_var, "🔎  In deinen Songs suchen …")
        ent.bind("<KeyRelease>", lambda e: self._find_later())
        ent.bind("<Escape>", lambda e: (self.find_var.set(""), self.focus(), self._render_songs()))
        self.seg(sr, self.song_filter, [("all", "Alle"), ("clean", "✅ Jugendfrei"), ("roblox", "🛡 Roblox-sicher")],
                 cmd=self._filter_changed).pack(side="left", padx=(10, 0))
        hdr = tk.Frame(page, bg=T["bg"])
        hdr.pack(fill="x", padx=(10, 22))
        self.lbl(hdr, "#", 8, muted=True, width=3).pack(side="left")
        self.lbl(hdr, "TITEL", 8, bold=True, muted=True).pack(side="left", padx=(56, 0))
        self.lbl(hdr, "    ", 8, muted=True).pack(side="right")
        self.lbl(hdr, "DAUER", 8, bold=True, muted=True).pack(side="right")
        tk.Frame(page, bg=T["card"], height=1).pack(fill="x", pady=(4, 4))
        area, self.song_box = self.scroll_area(page)
        area.pack(fill="both", expand=True)
        self.song_rows = {}
        self._render_songs()
        self._lock_changed(refresh=False)
        self._auto_changed()

    def _placeholder(self, ent, var, text):
        T = self.T

        def show(e=None):
            if not var.get():
                ent.delete(0, "end")
                ent.insert(0, tr(text))
                ent.config(fg=T["muted"])
                ent.ph = True

        def hide(e=None):
            if getattr(ent, "ph", False):
                ent.delete(0, "end")
                ent.config(fg=T["fg"])
                ent.ph = False
        ent.bind("<FocusIn>", hide, add="+")
        ent.bind("<FocusOut>", show, add="+")
        ent.ph = False
        show()

    def _entry_text(self, var):
        v = var.get().strip()
        return "" if v.startswith("🔎") else v

    def _status_of(self, path):
        c = self.checks.get(path) or {}
        f = c.get("flag")
        if c.get("censored"):
            return "🧼 zensiert", GREEN
        if path in getattr(self, "censoring", ()):
            return "🧼 wird zensiert …", ORANGE
        if c.get("manual") and f is False and "Roblox" in c.get("why", ""):
            return "🛡 Roblox-sicher (von dir)", GREEN
        if f is True and c.get("swear") is False and not c.get("manual"):
            return "🛡 nicht Roblox-sicher", ORANGE
        if f is True:
            return ("🔒 nicht jugendfrei – gesperrt" if self.lock.get() else "⚠ nicht jugendfrei"), RED
        if f is None:
            return "? Songtext nicht gefunden", ORANGE
        if f == "pending":
            return "… wird geprüft", self.T["muted"]
        return "✓ jugendfrei", self.T["muted"]

    def _visible(self):
        if self.view and (self.view in self.playlists or self.view in core.VIRTUAL_VIEWS):
            idx = [self.playlist.index(p) for p in self._view_paths(self.view) if p in self.playlist]
        else:
            idx = list(range(len(self.playlist)))
        q = self._entry_text(self.find_var).lower() if hasattr(self, "find_var") else ""
        f = self.song_filter.get() if hasattr(self, "song_filter") else "all"
        if q:
            words = q.split()
            idx = [i for i in idx if all(w in os.path.basename(self.playlist[i]).lower() for w in words)]
        if f != "all":
            idx = [i for i in idx if self._song_class(self.playlist[i], f)]
        return idx

    def _song_class(self, p, f):
        """clean = jugendfrei (keine Schimpfwoerter) · roblox = haelt zusaetzlich die Roblox-Regeln ein."""
        c = self.checks.get(p) or {}
        if c.get("censored"):
            return True
        fl = c.get("flag")
        if c.get("manual"):
            return fl is False
        if f == "clean":
            return fl is False or (fl is True and c.get("swear") is False)
        return fl is False and "rbx" in c and not c.get("rbx")

    def _find_later(self):
        if getattr(self, "_find_job", None):
            self.after_cancel(self._find_job)
        self._find_job = self.after(180, self._render_songs)

    def _filter_changed(self, *a):
        if self.song_filter.get() == "roblox":
            # aeltere Pruefungen kennen die Roblox-Regeln noch nicht -> einmal neu pruefen
            n = 0
            for p in self.playlist:
                c = self.checks.get(p) or {}
                if c.get("flag") is False and "rbx" not in c and not c.get("manual") and not c.get("censored"):
                    self._queue_check(p, force=True)
                    n += 1
            if n:
                self.status_txt.set(f"🛡 Prüfe {n} Songs auf die Roblox-Regeln …")
        self._save()
        self._render_songs()

    def _render_chips(self):
        T = self.T
        for w in self.chip_row.winfo_children():
            w.destroy()
        names = [None] + list(self.playlists)
        for n in names[:1] + list(core.VIRTUAL_VIEWS) + names[1:9]:
            on = n == self.view
            txt = ("🎵 Alle Songs" if n is None else f"{n}  ·  {len(self._view_paths(n))}" if n in core.VIRTUAL_VIEWS
                   else f"{n}  ·  {len(self.playlists[n])}")
            b = RButton(self.chip_row, txt, lambda v=n: self.set_view(v), T, kind="accent" if on else "normal", small=True)
            b.pack(side="left", padx=(0, 6))
            if n is not None:
                b.bind("<Button-3>", lambda e, v=n: self._view_menu(e, v))
        if len(names) > 9:
            more = tk.Label(self.chip_row, text=f"Mehr ({len(names) - 9}) ▾", bg=T["card"], fg=T["fg"],
                            font=(FONT, 9, "bold"), padx=14, pady=6, cursor="hand2")
            more.pack(side="left", padx=(0, 6))

            def pop(e):
                m = self._menu()
                for n in names[9:]:
                    m.add_command(label=f"    {n}  ({len(self.playlists[n])})", command=lambda v=n: self.set_view(v))
                m.tk_popup(e.x_root, e.y_root)
            more.bind("<Button-1>", pop)
        add = tk.Label(self.chip_row, text="＋ Neue Playlist", bg=T["bg"], fg=T["acc"], font=(FONT, 9, "bold"),
                       padx=10, pady=6, cursor="hand2")
        add.pack(side="left")
        add.bind("<Button-1>", lambda e: self.new_playlist())
        imp = tk.Label(self.chip_row, text="📥 Importieren", bg=T["bg"], fg=T["muted"], font=(FONT, 9, "bold"),
                       padx=10, pady=6, cursor="hand2")
        imp.pack(side="left")
        imp.bind("<Button-1>", lambda e: self.import_playlist_dialog())

    def set_view(self, v):
        self.view = v if (v in self.playlists or v in core.VIRTUAL_VIEWS) else None
        self.sel = -1
        self._render_songs()
        self._save()

    def _render_songs(self):
        T = self.T
        for w in self.song_box.winfo_children():
            w.destroy()
        self.song_rows = {}
        self._render_chips()
        vis = self._visible()
        for pos, i in enumerate(vis):
            self.song_rows[i] = self._song_row(i, self.playlist[i], pos + 1)
        if self.view:
            self.view_title.config(text=self.view if self.view in core.VIRTUAL_VIEWS else "📃 " + self.view)
            self.view_more.pack(side="left", padx=4)
        else:
            self.view_title.config(text="Alle Songs")
            self.view_more.pack_forget()
        if not vis:
            msg = ("Noch keine Favoriten – klick bei einem Song auf das Herz ♡." if self.view == core.FAV_VIEW else
                   "Noch nichts gespielt – Songs erscheinen hier, sobald sie 30 Sekunden gelaufen sind."
                   if self.view == core.HIST_VIEW else
                   "Diese Playlist ist leer – bei einem Song auf ⋮ → „Zu Playlist hinzufügen“ klicken."
                   if self.view else
                   "Noch keine Songs – oben einen YouTube-Link oder Namen eingeben oder Dateien hinzufügen.")
            self.lbl(self.song_box, msg, 10, muted=True).pack(pady=40)
        self._update_count()

    def _update_count(self):
        vis = self._visible()
        n = sum(1 for k in vis if self._is_explicit(k))
        self.count_lbl.config(text=f"{len(vis)} Songs" + (f" · {n} nicht jugendfrei" if n else ""))
        if not vis and getattr(self, "song_box", None) is not None and (self._entry_text(self.find_var) or
                                                                         self.song_filter.get() != "all"):
            for w in self.song_box.winfo_children():
                if isinstance(w, tk.Label):
                    w.config(text="Keine passenden Songs gefunden.")

    def _song_row(self, i, p, num_txt=None):
        T = self.T
        name = os.path.splitext(os.path.basename(p))[0]
        st, col = self._status_of(p)
        locked = self.lock.get() and self._is_explicit(i)
        if num_txt is None:
            vis = self._visible()
            num_txt = vis.index(i) + 1 if i in vis else i + 1
        row = tk.Frame(self.song_box, bg=T["bg"], padx=10, pady=6, cursor="hand2")
        row.pack(fill="x")
        num = self.lbl(row, "♫" if i == self.current else str(num_txt), 10, width=3,
                       fg=T["acc"] if i == self.current else T["muted"])
        num.pack(side="left")
        img = self.cover_img(p, 44, name)
        cov = tk.Label(row, bg=T["bg"], image=img) if img else tk.Label(row, text="♪", bg=tile_color(name), fg="white",
                                                                      width=4, height=2)
        cov.image = img
        cov.pack(side="left", padx=(4, 12))
        tx = tk.Frame(row, bg=T["bg"])
        tx.pack(side="left", fill="x", expand=True)
        t1 = self.lbl(tx, name, 10, bold=True, fg=(T["muted"] if locked else (T["acc"] if i == self.current else T["fg"])))
        t1.pack(anchor="w")
        tr = self.trims.get(p)
        extra = f"   ✂ {tr[0]:.0f}s–{tr[1]:.0f}s" if tr and tr[1] else (f"   ✂ ab {tr[0]:.0f}s" if tr else "")
        if p in self.upnext:
            extra += f"   ≡ Warteschlange #{self.upnext.index(p) + 1}"
        if self.view == core.HIST_VIEW:
            ht = next((e["t"] for e in self.history if e["p"] in (p, (self.checks.get(p) or {}).get("source"))), 0)
            extra += "   🕘 " + core.ago_text(ht) if ht else ""
        t2 = self.lbl(tx, st + extra, 8, fg=col)
        t2.pack(anchor="w")
        dots = tk.Label(row, text="⋮", bg=T["bg"], fg=T["muted"], font=(FONT, 15, "bold"), padx=10, cursor="hand2")
        dots.pack(side="right")
        dots.bind("<Button-1>", lambda e, k=i: self._song_menu(e, k))
        d = self.durs.get(p)
        t3 = self.lbl(row, fmt(d) if d else "", 9, muted=True)
        t3.pack(side="right")
        heart = self._heart_label(row, p, T["bg"])
        heart.pack(side="right", padx=(0, 14))
        widgets = [row, num, cov, tx, t1, t2, t3, dots, heart]

        def paint(bg):
            for w in widgets:
                try:
                    w.config(bg=bg)
                except Exception:
                    _log.debug("ignoriert", exc_info=True)
            dots.config(fg=T["fg"] if bg != T["bg"] else T["muted"])
        row.paint = paint
        for w in widgets:
            if w is not dots and w is not heart:
                w.bind("<Button-1>", lambda e, k=i: self._select_song(k))
                w.bind("<Double-Button-1>", lambda e, k=i: self.play_from_view(k))
            w.bind("<Button-3>", lambda e, k=i: self._song_menu(e, k))
            w.bind("<Enter>", lambda e, k=i: self.song_rows[k].paint(T["card"]) if k != self.sel and k in self.song_rows else None)
            w.bind("<Leave>", lambda e, k=i: self.song_rows[k].paint(T["bg"]) if k != self.sel and k in self.song_rows else None)
        if i == self.sel:
            paint(T["hover"])
        return row

    def _select_song(self, i):
        T = self.T
        if self.sel in self.song_rows:
            self.song_rows[self.sel].paint(T["bg"])
        self.sel = i
        if i in self.song_rows:
            self.song_rows[i].paint(T["hover"])
        if 0 <= i < len(self.playlist):
            c = self.checks.get(self.playlist[i]) or {}
            self.status_txt.set("Jugendschutz: " + c.get("why", "—"))

    # ───────────── ♥ Favoriten · 🕘 Zuletzt gespielt · 🧠 Smart Queue · ✨ Empfehlungen ─────────────
    def _view_paths(self, name):
        """Songs einer Playlist – auch der virtuellen (♥ Favoriten, 🕘 Zuletzt gespielt)."""
        if name == core.FAV_VIEW:
            return [p for p in self.favorites if p in self.playlist]
        if name == core.HIST_VIEW:
            have, out = set(self.playlist), []
            for e in self.history:
                if e["p"] in have and e["p"] not in out:
                    out.append(e["p"])
            return out
        return list(self.playlists.get(name) or [])

    def _heart_label(self, parent, p, bg, size=13):
        T = self.T
        on = p in self.favorites
        h = tk.Label(parent, text="♥" if on else "♡", bg=bg, fg=T["acc"] if on else T["muted"],
                     font=(FONT, size), cursor="hand2", padx=4)
        h.bind("<Button-1>", lambda e: self.toggle_favorite(p))
        return h

    def toggle_favorite(self, p):
        if not p:
            return
        self.favorites, on = core.toggle_favorite(self.favorites, p)
        self.status_txt.set(("♥ Zu Favoriten hinzugefügt: " if on else "♡ Aus Favoriten entfernt: ")
                            + os.path.splitext(os.path.basename(p))[0][:50])
        self._save_later()
        self._pb_heart_refresh()
        if getattr(self, "song_box", None) is not None and self.song_box.winfo_exists():
            if self.view == core.FAV_VIEW:
                self._render_songs()
            else:
                self._render_chips()
                for k, q in enumerate(self.playlist):
                    if q == p:
                        self._rerow(k)

    def _pb_heart_refresh(self):
        h = getattr(self, "pb_heart", None)
        if h is None or not h.winfo_exists():
            return
        T = self.T
        p = self.playlist[self.current] if 0 <= self.current < len(self.playlist) else None
        on = p in self.favorites
        h.config(text="♥" if on else "♡", fg=T["acc"] if on else (T["muted"] if p else _mix(T["side"], T["muted"], 0.4)))

    def _pb_heart_click(self, e=None):
        if 0 <= self.current < len(self.playlist):
            self.toggle_favorite(self.playlist[self.current])

    def clear_history(self):
        if messagebox.askyesno(APP, "Den Verlauf „Zuletzt gespielt“ leeren?\n\nDeine Songs bleiben natürlich da."):
            self.history = []
            self._save()
            self._render_songs()

    def _hist_src(self, p):
        return (self.checks.get(p) or {}).get("source") or p       # zensierte Version zaehlt fuers Original

    def _hist_tick(self, ended=False):
        """Verlauf: ein Song kommt rein, wenn er 30 s lief oder zu Ende gespielt wurde."""
        now = time.time()
        dt = now - getattr(self, "_hi_last", now)
        self._hi_last = now
        if not (0 <= self.current < len(self.playlist)) or self.player.data is None:
            return
        key = (self.playlist[self.current], id(self.player.data))
        if getattr(self, "_hi_key", None) != key:
            self._hi_key, self._hi_secs, self._hi_done = key, 0.0, False
        if self.player.playing and dt <= 2:
            self._hi_secs += dt
        if self._hi_done or not core.history_should_count(self._hi_secs, ended):
            return
        self._hi_done = True
        self.history = core.history_add(self.history, self._hist_src(key[0]), now)
        self._save_later()
        if self.page == "music" and getattr(self, "chip_row", None) is not None and self.chip_row.winfo_exists():
            if self.view == core.HIST_VIEW:
                self._render_songs()
            else:
                self._render_chips()

    def _artist_of(self, p):
        """Kuenstler fuer Smart Queue – im Tk-Thread NUR aus dem Dateinamen (+ Cache). Steht keiner im Namen,
        liest der Hintergrund-Worker (_cover_worker) die Tags und fuellt _artist_tags (beim naechsten Mal da)."""
        cache = self.__dict__.setdefault("_artist_cache", {})
        a = cache.get(p)
        if a is None:
            a = cache[p] = core.artist_from_name(p) or ""
        if a:
            return a
        tags = self.__dict__.setdefault("_artist_tags", {})
        if p in tags:
            return tags[p]
        pend = self.__dict__.setdefault("_artist_pending", set())
        q = getattr(self, "coverq", None)
        if core.mutagen is not None and q is not None and p not in pend:
            pend.add(p)
            q.put(("artist", p))
        return ""

    @staticmethod
    def _artist_from_tags(p):
        """Kuenstler aus den Tags (langsam: Datei oeffnen) – nur im Hintergrund-Thread aufrufen."""
        if core.mutagen is None:
            return ""
        try:
            mf = core.mutagen.File(p)
            for k in (list(mf.tags.keys()) if mf is not None and mf.tags is not None else []):
                if str(k).upper() in ("TPE1", "ARTIST", "\xa9ART"):
                    v = mf.tags[k]
                    return core.norm_artist(v.text[0] if hasattr(v, "text") and v.text else v) or ""
        except Exception:
            _log.debug("ignoriert", exc_info=True)
        return ""

    def _smart_next(self, cands):
        """Zufall mit Smart Queue (Auswahl-Regeln stehen in core.smart_pick)."""
        cur = self.playlist[self.current] if 0 <= self.current < len(self.playlist) else None
        hist = ([self._hist_src(cur)] if cur else []) + [e["p"] for e in self.history]
        keyed = {}
        for k in cands:
            keyed.setdefault(self._hist_src(self.playlist[k]), k)
        pick = core.smart_pick(list(keyed), hist, self._artist_of, random)
        return keyed.get(pick, random.choice(cands))

    def recs_dialog(self, p=None):
        """✨ Aehnliche Songs von Deezer (Internet) – Laden geht ueber den YouTube-Download."""
        T = self.T
        if p is None:
            k = self.sel if 0 <= self.sel < len(self.playlist) else self.current
            p = self.playlist[k] if 0 <= k < len(self.playlist) else None
        if not p:
            messagebox.showinfo(APP, "Klick zuerst einen Song an oder spiel einen ab –\n"
                                     "dann zeige ich dir ähnliche Songs.")
            return
        q = core.song_query(self._hist_src(p))
        old = getattr(self, "_recs_win", None)
        if old is not None and old.winfo_exists():
            old.destroy()
        win = tk.Toplevel(self, bg=T["bg"])
        self._recs_win = win
        win.title("✨ Ähnliche Songs")
        win.geometry("560x560")
        win.minsize(460, 380)
        win.transient(self)
        self.lbl(win, "✨ Ähnlich wie:", 9, muted=True, bg=T["bg"]).pack(anchor="w", padx=18, pady=(16, 0))
        self.lbl(win, q[:60], 13, bold=True, bg=T["bg"]).pack(anchor="w", padx=18)
        self.lbl(win, "🌐 Empfehlungen kommen von Deezer (Internet). „Laden“ holt den Song über YouTube – "
                      "die Clean-Version wird automatisch gesucht.", 8, muted=True, bg=T["bg"], wraplength=510,
                 justify="left").pack(anchor="w", padx=18, pady=(4, 10))
        body = tk.Frame(win, bg=T["bg"])
        body.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        win._body, win._query = body, q
        self._recs_fetch(win)

    def _recs_fetch(self, win):
        T = self.T
        for w in win._body.winfo_children():
            w.destroy()
        self.lbl(win._body, "🔎 Suche ähnliche Songs …", 10, muted=True, bg=T["bg"]).pack(pady=40)
        token = object()
        win._token = token
        q = win._query
        exclude = [core.song_query(x) for x in self.playlist]

        def work():
            try:
                res, err = core.recommend_similar(q, exclude=exclude), None
            except core.RecError as e:
                res, err = None, str(e)
            except Exception:
                _log.debug("Empfehlungen", exc_info=True)
                res, err = None, "Das hat leider nicht geklappt – versuch es später nochmal."
            self.hotq.put(("recs", (token, res, err)))
        threading.Thread(target=work, daemon=True).start()

    def _recs_show(self, token, res, err):
        win = getattr(self, "_recs_win", None)
        if win is None or not win.winfo_exists() or getattr(win, "_token", None) is not token:
            return
        T = self.T
        body = win._body
        for w in body.winfo_children():
            w.destroy()
        if err or not res:
            self.lbl(body, "😕 " + (err or "Keine Vorschläge gefunden."), 10, bg=T["bg"], wraplength=480,
                     justify="center").pack(pady=(40, 12))
            self.btn(body, "🔄 Nochmal versuchen", lambda: self._recs_fetch(win), small=True).pack()
            return
        target = ("pl:" + self.view) if self.view in self.playlists else "playlist"
        where = f"in „{self.view}“" if target != "playlist" else "in „Alle Songs“"
        top = tk.Frame(body, bg=T["bg"])
        top.pack(fill="x", padx=4, pady=(0, 6))
        self.lbl(top, f"{len(res['items'])} Vorschläge · landen {where}", 9, muted=True, bg=T["bg"]).pack(side="left")
        btns = []

        def load(name, b):
            if getattr(b, "_done", False):
                return
            b._done = True
            b.kind = "normal"
            b.configure(text="✓ Lädt …")
            self.status_txt.set("⬇ Lade: " + name)
            self._yt_jobs([(name, target)])

        def load_all():
            todo = [(n, b) for n, b in btns if not getattr(b, "_done", False)]
            for n, b in todo:
                b._done = True
                b.kind = "normal"
                b.configure(text="✓ Lädt …")
            if todo:
                self.status_txt.set(f"⬇ Lade {len(todo)} Songs …")
                self._yt_jobs([(n, target) for n, _ in todo])
        self.btn(top, "⬇ Alle laden", load_all, small=True).pack(side="right")
        box = RoundBox.make(body, T["panel"], radius=16, pad=6)
        box.pack(fill="both", expand=True)
        for k, it in enumerate(res["items"]):
            row = tk.Frame(box, bg=T["panel"])
            row.pack(fill="x", padx=10, pady=4)
            tx = tk.Frame(row, bg=T["panel"])
            tx.pack(side="left", fill="x", expand=True)
            self.lbl(tx, it["title"][:48], 10, bold=True, bg=T["panel"]).pack(anchor="w")
            self.lbl(tx, it["artist"][:48], 8, muted=True, bg=T["panel"]).pack(anchor="w")
            b = self.btn(row, "⬇ Laden", None, accent=True, small=True)
            b.cmd = lambda n=it["name"], bb=b: load(n, bb)
            b.pack(side="right")
            btns.append((it["name"], b))

    # ───────────── Menüs & Playlisten ─────────────
    def _menu(self):
        T = self.T
        return tk.Menu(self, tearoff=0, bg=T["card"], fg=T["fg"], activebackground=T["acc"],
                       activeforeground=T["acc_fg"], bd=0, font=(FONT, 10), relief="flat")

    def _song_menu(self, e, i):
        if not (0 <= i < len(self.playlist)):
            return
        self._select_song(i)
        p = self.playlist[i]
        expl = self._is_explicit(i)
        m = self._menu()
        m.add_command(label="  ▶   Abspielen", command=lambda: self.play_from_view(i))
        m.add_command(label="  ⏭   Als Nächstes abspielen", command=lambda: self.queue_song(p, front=True))
        m.add_command(label="  ≡   In die Warteschlange", command=lambda: self.queue_song(p))
        if p in self.upnext:
            m.add_command(label="  ⊖   Aus Warteschlange entfernen", command=lambda: self.unqueue(p))
        m.add_separator()
        m.add_command(label="  ＋  Zu Playlist hinzufügen …", command=lambda: self.playlist_dialog(p))
        m.add_command(label="  ♡   Aus Favoriten entfernen" if p in self.favorites else "  ♥   Zu Favoriten",
                      command=lambda: self.toggle_favorite(p))
        m.add_command(label="  ✨  Ähnliche Songs  (Internet)", command=lambda: self.recs_dialog(p))
        if self.view and p in self.playlists.get(self.view, []):
            m.add_command(label=f"  ⊖   Aus „{self.view}“ entfernen", command=lambda: self.remove_from_playlist(p))
        m.add_separator()
        m.add_command(label="  📝  Songtext ansehen / zensieren", command=self.lyrics_selected)
        m.add_command(label="  🎤  Karaoke-Fenster", command=self.karaoke_window)
        m.add_command(label="  ✂   Schneiden", command=self.cut_song)
        m.add_command(label="  🧼  Jetzt zensieren", command=self.censor_selected)
        m.add_command(label="  ✓   Als jugendfrei markieren" if expl else "  ⚠   Als nicht jugendfrei markieren",
                      command=self.toggle_flag)
        if not self._song_class(p, "roblox"):
            ck = self.checks.get(p) or {}
            why = (" (" + ", ".join(ck.get("rbx", [])[:3]) + ")") if ck.get("rbx") else ""
            m.add_command(label="  🛡   Als Roblox-sicher markieren" + why, command=lambda: self.mark_roblox_safe(p))
            if ck.get("swear") is False:
                m.add_command(label="  🧼  Roblox-Wörter rauspiepen", command=self.censor_selected)
        m.add_command(label="  🔄  Jugendschutz neu prüfen", command=self.recheck_sel)
        m.add_separator()
        m.add_command(label="  📂  Im Ordner anzeigen", command=lambda: self.show_in_folder(p))
        m.add_command(label="  🗑   Aus CleanVC entfernen", command=self.remove_sel)
        m.tk_popup(e.x_root, e.y_root)

    def _view_menu(self, e, name=None):
        name = name or self.view
        if not name:
            return
        m = self._menu()
        m.add_command(label="  ▶   Abspielen", command=lambda: (self.set_view(name), self.play_view(False)))
        m.add_command(label="  ⇄   Zufällig abspielen", command=lambda: (self.set_view(name), self.play_view(True)))
        if name in core.VIRTUAL_VIEWS:
            if name == core.HIST_VIEW:
                m.add_separator()
                m.add_command(label="  🗑   Verlauf leeren", command=self.clear_history)
            m.tk_popup(e.x_root, e.y_root)
            return
        m.add_separator()
        m.add_command(label="  📋  Teilen-Code kopieren (für Discord)", command=lambda: self.copy_playlist_code(name))
        m.add_command(label="  📤  Als Datei exportieren …", command=lambda: self.export_playlist_file(name))
        m.add_separator()
        m.add_command(label="  ✎   Umbenennen …", command=lambda: self.rename_playlist(name))
        m.add_command(label="  🗑   Playlist löschen", command=lambda: self.delete_playlist(name))
        m.tk_popup(e.x_root, e.y_root)

    # ───────────── Playlisten exportieren / importieren ─────────────
    def _playlist_data(self, name):
        songs = []
        for p in self.playlists.get(name, []):
            src = (self.checks.get(p) or {}).get("source") or p      # bei zensierten Kopien das Original teilen
            title = os.path.splitext(os.path.basename(src))[0]
            if title not in [s["t"] for s in songs]:
                songs.append({"t": title, "d": int(self.durs.get(p) or 0)})
        return {"cleanvc_playlist": 1, "name": name, "songs": songs}

    @staticmethod
    def _encode_code(data):
        import base64, zlib
        raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        return "CVC1:" + base64.urlsafe_b64encode(zlib.compress(raw, 9)).decode("ascii")

    @staticmethod
    def _decode_code(text):
        import base64, zlib, re as _re
        m = _re.search(r"CVC1:([A-Za-z0-9_\-=]+)", text.replace("\n", "").replace(" ", ""))
        if not m:
            raise ValueError("Kein CleanVC-Code gefunden (beginnt mit CVC1:)")
        return json.loads(zlib.decompress(base64.urlsafe_b64decode(m.group(1))).decode("utf-8"))

    def copy_playlist_code(self, name):
        data = self._playlist_data(name)
        if not data["songs"]:
            return messagebox.showinfo(APP, "Die Playlist ist leer.")
        code = self._encode_code(data)
        self.clipboard_clear()
        self.clipboard_append(code)
        extra = "" if len(code) < 1900 else "\n\n⚠ Der Code ist sehr lang – für Discord lieber „Als Datei exportieren“ nehmen."
        messagebox.showinfo(APP, f"📋 Code für „{name}“ ({len(data['songs'])} Songs) kopiert!\n\n"
                                 "Einfach in Discord einfügen. Dein Freund klickt in CleanVC auf „📥 Importieren“ "
                                 "und fügt den Code dort ein." + extra)

    def export_playlist_file(self, name):
        data = self._playlist_data(name)
        if not data["songs"]:
            return messagebox.showinfo(APP, "Die Playlist ist leer.")
        safe = "".join(ch for ch in name if ch.isalnum() or ch in " -_").strip() or "Playlist"
        f = filedialog.asksaveasfilename(title="Playlist exportieren", initialfile=f"{safe}.cleanvc",
                                         defaultextension=".cleanvc",
                                         filetypes=[("CleanVC-Playlist", "*.cleanvc"), ("Alle Dateien", "*.*")])
        if not f:
            return
        with open(f, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1)
        self.status_txt.set(f"📤 „{name}“ exportiert ({len(data['songs'])} Songs)")

    def import_playlist_dialog(self):
        T = self.T
        w = tk.Toplevel(self)
        w.title("Playlist importieren")
        w.configure(bg=T["panel"])
        w.transient(self)
        w.geometry(f"+{self.winfo_rootx() + 380}+{self.winfo_rooty() + 160}")
        self.lbl(w, "Playlist importieren", 15, bold=True, bg=T["panel"]).pack(anchor="w", padx=20, pady=(16, 4))
        self.lbl(w, "Teilen-Code einfügen (beginnt mit CVC1:) – oder eine .cleanvc-Datei öffnen.", 9, muted=True,
                 bg=T["panel"]).pack(anchor="w", padx=20)
        txt = tk.Text(w, height=5, width=60, bg=T["card"], fg=T["fg"], insertbackground=T["fg"], relief="flat",
                      font=(FONT, 9), wrap="char")
        txt.pack(padx=20, pady=10)
        try:
            clip = self.clipboard_get()
            if "CVC1:" in clip:
                txt.insert("1.0", clip)            # Code aus der Zwischenablage schon einfuegen
        except Exception:
            _log.debug("ignoriert", exc_info=True)
        bot = tk.Frame(w, bg=T["panel"])
        bot.pack(fill="x", padx=20, pady=(0, 16))

        def from_code():
            try:
                data = self._decode_code(txt.get("1.0", "end"))
            except Exception as ex:
                return messagebox.showerror(APP, f"Code ungültig:\n{ex}", parent=w)
            w.destroy()
            self.import_playlist(data)

        def from_file():
            f = filedialog.askopenfilename(title="Playlist öffnen", parent=w,
                                           filetypes=[("CleanVC-Playlist", "*.cleanvc *.json"), ("Alle Dateien", "*.*")])
            if not f:
                return
            try:
                with open(f, encoding="utf-8") as fh:
                    data = json.load(fh)
            except Exception as ex:
                return messagebox.showerror(APP, f"Datei konnte nicht gelesen werden:\n{ex}", parent=w)
            w.destroy()
            self.import_playlist(data)
        self.btn(bot, "📂 Datei öffnen …", from_file, small=True).pack(side="left")
        self.btn(bot, "Importieren", from_code, accent=True, small=True).pack(side="right")
        txt.focus_set()

    def import_playlist(self, data):
        if not isinstance(data, dict) or "songs" not in data:
            return messagebox.showerror(APP, "Das ist keine CleanVC-Playlist.")
        base = str(data.get("name") or "Importiert")[:40]
        name, k = base, 2
        while name in self.playlists:
            name, k = f"{base} {k}", k + 1
        have = {os.path.splitext(os.path.basename(p))[0].lower(): p for p in self.playlist}
        found, missing = [], []
        for s in data["songs"]:
            t = str(s.get("t", "")).strip()
            if not t:
                continue
            p = have.get(t.lower())
            (found if p else missing).append(p or t)
        self.playlists[name] = found
        self._save()
        msg = f"📥 „{name}“: {len(found) + len(missing)} Songs.\n✔ {len(found)} hast du schon."
        if missing:
            msg += f"\n⬇ {len(missing)} fehlen – jetzt von YouTube laden? (ca. {max(1, len(missing) // 4)} Min.)"
            dl = messagebox.askyesno(APP, msg)
        else:
            messagebox.showinfo(APP, msg)
            dl = False
        self.view = name
        self.show("music")
        self._render_songs()
        if dl:
            self._yt_jobs([(t, "pl:" + name) for t in missing])

    def new_playlist(self, add_path=None):
        n = simpledialog.askstring(APP, "Name der neuen Playlist:", parent=self)
        n = (n or "").strip()[:40]
        if not n:
            return None
        if n in self.playlists or n in core.VIRTUAL_VIEWS:
            messagebox.showinfo(APP, f"Die Playlist „{n}“ gibt es schon.")
            return None
        self.playlists[n] = [add_path] if add_path else []
        self._save()
        self._render_songs()
        self.status_txt.set(f"📃 Playlist „{n}“ erstellt")
        return n

    def rename_playlist(self, old):
        n = simpledialog.askstring(APP, "Neuer Name:", initialvalue=old, parent=self)
        n = (n or "").strip()[:40]
        if not n or n == old:
            return
        if n in self.playlists or n in core.VIRTUAL_VIEWS:
            messagebox.showinfo(APP, f"Die Playlist „{n}“ gibt es schon.")
            return
        self.playlists = {(n if k == old else k): v for k, v in self.playlists.items()}
        if self.view == old:
            self.view = n
        self._save()
        self._render_songs()

    def delete_playlist(self, name):
        if not messagebox.askyesno(APP, f"Playlist „{name}“ löschen?\n\nDie Songs selbst bleiben in CleanVC."):
            return
        self.playlists.pop(name, None)
        if self.view == name:
            self.view = None
        self._save()
        self._render_songs()

    def remove_from_playlist(self, p, name=None):
        name = name or self.view
        if name in self.playlists and p in self.playlists[name]:
            self.playlists[name].remove(p)
            self._save()
            self._render_songs()

    def toggle_in_playlist(self, p, name):
        l = self.playlists.setdefault(name, [])
        if p in l:
            l.remove(p)
            self.status_txt.set(f"Aus „{name}“ entfernt")
        else:
            l.append(p)
            self.status_txt.set(f"✔ Zu „{name}“ hinzugefügt")
        self._save()
        self._render_songs()

    def playlist_dialog(self, p):
        T = self.T
        w = tk.Toplevel(self)
        w.title("Zu Playlist hinzufügen")
        w.configure(bg=T["panel"])
        w.transient(self)
        w.resizable(False, False)
        w.geometry(f"+{self.winfo_rootx() + 380}+{self.winfo_rooty() + 120}")
        head = tk.Frame(w, bg=T["panel"])
        head.pack(fill="x", padx=20, pady=(16, 4))
        self.lbl(head, "Zu Playlist hinzufügen", 15, bold=True, bg=T["panel"]).pack(side="left")
        x = tk.Label(head, text="✕", bg=T["panel"], fg=T["fg"], font=(FONT, 13), cursor="hand2")
        x.pack(side="right")
        x.bind("<Button-1>", lambda e: w.destroy())
        name = os.path.splitext(os.path.basename(p))[0]
        self.lbl(w, name[:55], 9, muted=True, bg=T["panel"]).pack(anchor="w", padx=20, pady=(0, 10))
        tk.Frame(w, bg=T["card"], height=1).pack(fill="x")
        box = tk.Frame(w, bg=T["panel"])
        box.pack(fill="x", padx=12, pady=8)

        def mosaic(paths):
            key = ("mosaic", tuple(paths[:4]))
            if key in self.imgs:
                return self.imgs[key]
            try:
                from PIL import Image, ImageTk
                im = Image.new("RGB", (48, 48), T["card"])
                for k, q in enumerate(paths[:4]):
                    f = core._cover_file(q)
                    sz = (24, 24) if len(paths) > 1 else (48, 48)
                    if f and os.path.exists(f):
                        t = Image.open(f).convert("RGB").resize(sz)
                    else:
                        t = Image.new("RGB", sz, tile_color(os.path.basename(q)))
                    im.paste(t, ((k % 2) * 24, (k // 2) * 24) if len(paths) > 1 else (0, 0))
                ph = ImageTk.PhotoImage(im)
                self.imgs[key] = ph
                return ph
            except Exception:
                return None

        def fill():
            for c in box.winfo_children():
                c.destroy()
            if not self.playlists:
                self.lbl(box, "Noch keine Playlist – erstelle unten eine.", 9, muted=True, bg=T["panel"]).pack(pady=14, padx=10)
            for n, l in self.playlists.items():
                inside = p in l
                r = tk.Frame(box, bg=T["panel"], cursor="hand2", padx=8, pady=5)
                r.pack(fill="x")
                img = mosaic(l)
                c = tk.Label(r, bg=T["card"], image=img, width=48, height=48) if img else \
                    tk.Label(r, text="♪", bg=tile_color(n), fg="white", width=5, height=2)
                c.image = img
                c.pack(side="left")
                tt = tk.Frame(r, bg=T["panel"])
                tt.pack(side="left", padx=12, fill="x", expand=True)
                a = self.lbl(tt, n, 10, bold=True, bg=T["panel"])
                a.pack(anchor="w")
                b = self.lbl(tt, f"{len(l)} Titel", 8, muted=True, bg=T["panel"])
                b.pack(anchor="w")
                ck = tk.Label(r, text="✔" if inside else "", bg=T["panel"], fg=T["acc"], font=(FONT, 13, "bold"), width=2)
                ck.pack(side="right")
                for ww in (r, c, tt, a, b, ck):
                    ww.bind("<Button-1>", lambda e, nn=n: (self.toggle_in_playlist(p, nn), fill()))
                    ww.bind("<Enter>", lambda e, rr=r, ws=(r, tt, a, b, ck): [x_.config(bg=T["card"]) for x_ in ws])
                    ww.bind("<Leave>", lambda e, rr=r, ws=(r, tt, a, b, ck): [x_.config(bg=T["panel"]) for x_ in ws])

        fill()
        tk.Frame(w, bg=T["card"], height=1).pack(fill="x")
        bot = tk.Frame(w, bg=T["panel"])
        bot.pack(fill="x", padx=16, pady=12)

        def create():
            n = self.new_playlist(add_path=p)
            if n:
                fill()
        self.btn(bot, "＋  Neue Playlist", create, bg=T["fg"]).pack(side="right")
        try:
            bot.winfo_children()[-1].config(fg=T["bg"])
        except Exception:
            _log.debug("ignoriert", exc_info=True)
        w.minsize(380, 0)
        w.bind("<Escape>", lambda e: w.destroy())
        w.focus_set()

    def queue_song(self, p, front=False):
        if p in self.upnext:
            self.upnext.remove(p)
        if front:
            self.upnext.insert(0, p)
            self.status_txt.set("⏭ Wird als Nächstes gespielt")
        else:
            self.upnext.append(p)
            self.status_txt.set(f"≡ In der Warteschlange (Platz {len(self.upnext)})")
        self._render_songs()
        self._preload_next()

    def unqueue(self, p):
        if p in self.upnext:
            self.upnext.remove(p)
            self._render_songs()

    def _queue_menu(self, e):
        m = self._menu()
        if not self.upnext:
            m.add_command(label="  Warteschlange ist leer", state="disabled")
            m.add_command(label="  (⋮ bei einem Song → „Als Nächstes abspielen“)", state="disabled")
        else:
            m.add_command(label="  ALS NÄCHSTES", state="disabled")
            for k, p in enumerate(self.upnext[:15]):
                nm = os.path.splitext(os.path.basename(p))[0][:45]
                m.add_command(label=f"  {k + 1}.  {nm}", command=lambda q=p: self.unqueue(q))
            m.add_separator()
            m.add_command(label="  (anklicken = entfernen)", state="disabled")
            m.add_command(label="  🗑  Warteschlange leeren", command=lambda: (self.upnext.clear(), self._render_songs()))
        m.tk_popup(e.x_root, e.y_root)

    def _current_menu(self, e):
        if 0 <= self.current < len(self.playlist):
            self._song_menu(e, self.current)

    def karaoke_window(self):
        T = self.T
        if getattr(self, "kara", None) is not None and self.kara.winfo_exists():
            self.kara.lift()
            return
        w = tk.Toplevel(self)
        w.title("🎤 Karaoke")
        w.configure(bg="#0b0b0f")
        w.attributes("-topmost", True)
        w.geometry(f"640x230+{self.winfo_rootx() + 300}+{self.winfo_rooty() + 80}")
        self.kara = w
        w.k_title = tk.Label(w, text="", bg="#0b0b0f", fg="#8a8ca0", font=(FONT, 9, "bold"))
        w.k_title.pack(pady=(10, 4))
        w.k_prev = tk.Label(w, text="", bg="#0b0b0f", fg="#55576a", font=(FONT, 12), wraplength=600)
        w.k_prev.pack()
        w.k_cur = tk.Label(w, text="", bg="#0b0b0f", fg=T["acc"], font=(FONT, 20, "bold"), wraplength=610)
        w.k_cur.pack(pady=6)
        w.k_next = tk.Label(w, text="", bg="#0b0b0f", fg="#c8c9d6", font=(FONT, 13), wraplength=600)
        w.k_next.pack()
        w.k_path, w.k_lines = None, []

    def _karaoke_tick(self):
        w = getattr(self, "kara", None)
        if w is None or not w.winfo_exists():
            return
        if not (0 <= self.current < len(self.playlist)):
            w.k_cur.config(text="Kein Song läuft")
            return
        p = self.playlist[self.current]
        src = (self.checks.get(p) or {}).get("source") or p
        if w.k_path != src:
            w.k_path, w.k_lines = src, None
            w.k_title.config(text=os.path.splitext(os.path.basename(p))[0][:70])
            w.k_cur.config(text="Lade Songtext …")
            w.k_prev.config(text="")
            w.k_next.config(text="")

            def work(path=src):
                try:
                    d = get_lyrics(path)
                except Exception:
                    d = {}
                self.hotq.put(("kara_lyrics", (path, d)))
            threading.Thread(target=work, daemon=True).start()
            return
        if w.k_lines is None:
            return
        if not w.k_lines:
            return
        t = self.player.song_time()
        i = -1
        for k, (tt, _) in enumerate(w.k_lines):
            if tt <= t + 0.15:
                i = k
            else:
                break
        clean = lambda s: BAD_RE.sub(lambda m: core.censor(m.group(0)), s)
        get = lambda k: clean(w.k_lines[k][1]) if 0 <= k < len(w.k_lines) else ""
        if getattr(w, "k_i", None) != i:
            w.k_i = i
            w.k_prev.config(text=get(i - 1))
            w.k_cur.config(text=get(i) or "♪")
            w.k_next.config(text=get(i + 1))

    # ───────────── Overlay wie bei Discord (Widgets ueber dem Spiel) ─────────────
    OV_WIDGETS = [("music", "🎵 Musik"), ("mic", "🎙 Mikro"), ("sounds", "🔊 Soundboard"), ("lyrics", "🎤 Songtext")]

    def toggle_overlay(self):
        """Overlay an/aus (Schalter in Extras)."""
        if getattr(self, "ovm", None):
            self.ovm.close()
            self.ovm = None
            self.overlay_on.set(False)
        else:
            self.ovm = OverlayManager(self)
            self.overlay_on.set(True)
            if not any(v.get("pinned") for v in self.ovm.state.values()):
                self.ovm.set_edit(True)      # beim ersten Mal gleich den Bearbeiten-Modus zeigen
        self._save()

    def overlay_edit(self):
        if not getattr(self, "ovm", None):
            self.toggle_overlay()
        if self.ovm:
            self.ovm.set_edit(not self.ovm.edit)

    def _overlay_tick(self):
        if getattr(self, "ovm", None):
            self.ovm.tick()

    # ── 🖼 Overlay-Editor: Look pro Widget + Layout-Profile ──
    def ov_defaults(self):
        sw = self.winfo_screenwidth()
        return {"music": (sw - 380, 40), "mic": (40, 40), "sounds": (40, 260), "lyrics": (sw // 2 - 260, 120)}

    def _ov_state(self):
        """Zustand aller Overlay-Widgets – vom offenen Overlay oder aus der Konfiguration."""
        if getattr(self, "ovm", None):
            return self.ovm.state
        st = core.clean_ov_widgets(self.cfg.get("ov_widgets"), self.ov_defaults())
        self.cfg["ov_widgets"] = st
        return st

    def ov_set(self, key, field, value, later=False):
        """Eine Einstellung eines Widgets aendern (Groesse/Deckkraft/Farbe/sichtbar)."""
        st = self._ov_state()
        st[key][field] = value
        self.cfg["ov_widgets"] = st

        def apply():
            self._ov_job = None
            if getattr(self, "ovm", None):
                self.ovm.set_edit(self.ovm.edit)       # neu aufbauen (speichert auch)
            else:
                self._save()
        if getattr(self, "_ov_job", None):
            self.after_cancel(self._ov_job)
            self._ov_job = None
        if later:                                     # Regler: erst anwenden, wenn man kurz loslaesst
            self._ov_job = self.after(300, apply)
        else:
            apply()

    def ov_save_layout(self, name):
        name = str(name).strip()[:40]
        if not name:
            return False
        if getattr(self, "ovm", None):
            self.ovm.save()                            # aktuelle Fensterpositionen holen
        lays = self.cfg.setdefault("ov_layouts", {})
        lays[name] = core.ov_layout_snapshot(self._ov_state())
        self.cfg["ov_layout_last"] = name
        self._save()
        self.status_txt.set(f"🖼 Overlay-Layout gespeichert: {name}")
        self._refresh_ov_layouts()
        return True

    def ov_load_layout(self, name):
        lay = (self.cfg.get("ov_layouts") or {}).get(name)
        if not lay:
            return False
        new = core.ov_layout_apply(self._ov_state(), lay)
        self.cfg["ov_widgets"] = new
        self.cfg["ov_layout_last"] = name
        if getattr(self, "ovm", None):
            self.ovm.replace_state(new)
        else:
            self._save()
        self.status_txt.set(f"🖼 Overlay-Layout geladen: {name}")
        if getattr(self, "ov_ed_box", None) and self.ov_ed_box.winfo_exists():
            self._rebuild_keep("extra")
        return True

    def ov_delete_layout(self, name):
        lays = self.cfg.get("ov_layouts") or {}
        if name in lays and messagebox.askyesno(APP, f"Overlay-Layout „{name}“ löschen?"):
            del lays[name]
            self._save()
            self._refresh_ov_layouts()

    def _refresh_ov_layouts(self):
        cb = getattr(self, "ov_lay_cb", None)
        if cb is not None and cb.winfo_exists():
            names = sorted(self.cfg.get("ov_layouts") or {}, key=str.lower)
            cb.config(values=names)
            if self.ov_lay_var.get() not in names:
                self.ov_lay_var.set(self.cfg.get("ov_layout_last") if self.cfg.get("ov_layout_last") in names
                                    else (names[0] if names else ""))

    def _ov_pick_color(self, key, chip):
        cur = self._ov_state()[key].get("color") or self.T["acc"]
        col = colorchooser.askcolor(color=cur, title="Farbe für das Widget", parent=self)[1]
        if col:
            self.ov_set(key, "color", col)
            chip.config(bg=col)

    def _set_overlay_editor(self, col):
        """Karte „🖼 Overlay-Editor“ (Extras-Tab)."""
        T = self.T
        st = self._ov_state()
        box = self.section(col, "🖼 Overlay-Editor")
        self.ov_ed_box = box
        self.lbl(box, "Für jedes Overlay-Widget: Größe, Deckkraft (weniger = durchsichtiger), Farbe und ob es zu sehen ist. "
                 "Geht auch direkt im Spiel: F6 drücken und beim Widget auf ⚙ klicken.", 8, muted=True, bg=T["panel"],
                 wraplength=660, justify="left").pack(anchor="w", padx=18, pady=(12, 0))
        for key, title in self.OV_WIDGETS:
            d = st[key]
            r = self.setting_row(box, title, None)
            scale = tk.DoubleVar(value=d["scale"])
            alpha = tk.DoubleVar(value=d["alpha"])
            top = tk.Frame(r, bg=T["panel"])
            top.pack(anchor="e")
            self.lbl(top, "Größe", 8, muted=True, bg=T["panel"]).pack(side="left", padx=(0, 4))
            self.mini_slider(top, scale, lambda v, k=key: self.ov_set(k, "scale", int(round(v)), later=True),
                             maxv=core.OV_SCALE[1], minv=core.OV_SCALE[0], length=110).pack(side="left", padx=(0, 10))
            self.lbl(top, "Deckkraft", 8, muted=True, bg=T["panel"]).pack(side="left", padx=(0, 4))
            self.mini_slider(top, alpha, lambda v, k=key: self.ov_set(k, "alpha", int(round(v)), later=True),
                             maxv=core.OV_ALPHA[1], minv=core.OV_ALPHA[0], length=110).pack(side="left")
            bot = tk.Frame(r, bg=T["panel"])
            bot.pack(anchor="e", pady=(6, 0))
            self.lbl(bot, "Farbe", 8, muted=True, bg=T["panel"]).pack(side="left", padx=(0, 4))
            chip = tk.Label(bot, text="  ", bg=d["color"] or T["acc"], width=3, cursor="hand2", relief="flat")
            chip.pack(side="left")
            chip.bind("<Button-1>", lambda e, k=key, c=chip: self._ov_pick_color(k, c))
            self.btn(bot, "↺ Design", lambda k=key, c=chip: (self.ov_set(k, "color", ""), c.config(bg=self.T["acc"])),
                     small=True).pack(side="left", padx=(6, 16))
            self.lbl(bot, "Sichtbar", 8, muted=True, bg=T["panel"]).pack(side="left", padx=(0, 6))
            show = tk.BooleanVar(value=d["show"])
            self.switch(bot, show, lambda k=key, v=show: self.ov_set(k, "show", bool(v.get()))).pack(side="left")
        r = self.setting_row(box, "💾 Layout-Profile", "Speichert Positionen und Einstellungen aller Widgets unter einem "
                             "Namen – z. B. eins für Roblox und eins für Fortnite. Im F6-Modus: „💾 Layout speichern“.",
                             last=True)
        self.ov_lay_var = tk.StringVar()
        self.ov_lay_cb = ttk.Combobox(r, textvariable=self.ov_lay_var, state="readonly", width=16)
        self.ov_lay_cb.pack(side="left", padx=(0, 6))
        self.btn(r, "Laden", lambda: self.ov_lay_var.get() and self.ov_load_layout(self.ov_lay_var.get()),
                 small=True).pack(side="left", padx=(0, 4))

        def save_new():
            n = simpledialog.askstring(APP, "Name für das Overlay-Layout:", parent=self,
                                       initialvalue=self.ov_lay_var.get() or "Mein Layout")
            if n and n.strip():
                self.ov_save_layout(n)
        self.btn(r, "💾 Speichern …", save_new, small=True).pack(side="left", padx=(0, 4))
        self.btn(r, "🗑", lambda: self.ov_lay_var.get() and self.ov_delete_layout(self.ov_lay_var.get()),
                 small=True).pack(side="left")
        self._refresh_ov_layouts()

    # ───────────── Handy-Fernbedienung ─────────────
    def _remote_vis(self):
        vis = self._visible()
        return vis if vis else list(range(len(self.playlist)))

    def _remote_cover(self, i):
        """Laeuft im HTTP-Thread: KEIN Tk-Zugriff, nur die in _remote_state vorberechnete Liste lesen."""
        try:
            covers = getattr(self, "_remote_covers", None) or ()
            i = int(i)
            return covers[i] if 0 <= i < len(covers) else None
        except Exception:
            return None

    def _remote_state(self):
        import hashlib
        vis = self._remote_vis()
        paths = [self.playlist[k] for k in vis]
        self._remote_covers = tuple(core._cover_file(p) for p in paths)   # fuer _remote_cover (HTTP-Thread)
        cur = vis.index(self.current) if self.current in vis else -1
        songs = [dict(n=os.path.splitext(os.path.basename(self.playlist[k]))[0][:60],
                      locked=bool(self.lock.get() and self._is_explicit(k)),
                      d=fmt(self.durs[self.playlist[k]]) if self.durs.get(self.playlist[k]) else "") for k in vis]
        title = os.path.splitext(os.path.basename(self.playlist[self.current]))[0] \
            if 0 <= self.current < len(self.playlist) else ""
        sounds = [x["name"][:30] for x in self.sounds]
        pl = self.player
        st = dict(title=title, playing=bool(pl.playing), vol=int(self.vol_music.get()), cur=cur,
                  songs=songs, sounds=sounds, sig=hashlib.sha1(json.dumps([paths, len(sounds), self.view or ""], default=str).encode("utf-8")).hexdigest()[:12],
                  pos=round(pl.song_time(), 1) if pl.data is not None else 0,
                  len=round(pl.t0 + pl.length / SR, 1) if pl.data is not None else 0,
                  mic=bool(self.mic_on.get()), shuffle=bool(self.shuffle.get()), loop=bool(self.loop.get()),
                  view=self.view or "Alle Songs", game=self._game_text() if self.game else "")
        if extras is not None:
            st.update(extras.remote_extra_state(self))          # Mischpult, Soundboard (aktives Board), Playlists
        return st

    # ───────────── Spiel-Erkennung ─────────────
    def _game_worker(self):
        import time as _t
        last = "x"
        while True:
            g = None
            if getattr(self, "_f_game", True):
                try:
                    g = extras.detect_game()
                except Exception:
                    g = None
            key = json.dumps(g, sort_keys=True)
            if key != last:
                last = key
                self.hotq.put(("game", g))
            _t.sleep(5)

    def _presence_worker(self):
        import time as _t
        ds = extras.DiscordStatus()
        self._presence = ds
        while True:
            try:
                appid = getattr(self, "_f_appid", "")
                if getattr(self, "_f_dc", False) and appid:
                    snap = getattr(self, "_presence_snap", None)
                    if snap:
                        ds.update(appid, *snap)
                elif ds.rpc:
                    ds.clear()
            except Exception:
                _log.debug("ignoriert", exc_info=True)
            _t.sleep(15)

    def _presence_tick(self):
        """Laeuft im Haupt-Thread: Text fuer den Discord-Status vorbereiten."""
        import time as _t
        if not self.dc_status.get():
            return
        if 0 <= self.current < len(self.playlist):
            nm = os.path.splitext(os.path.basename(self.playlist[self.current]))[0]
            nm = nm.replace(" (zensiert)", "")
            for junk in (" (Official Music Video)", " (Official Video)", " (Official Audio)", " [Official Video]",
                         " (Lyrics)", " (Official Lyric Video)"):
                nm = nm.replace(junk, "")
            details = ("🎵 " if self.player.playing else "⏸ ") + nm
            start = _t.time() - self.player.song_time() if self.player.playing else None
            if start is not None:
                start = round(start / 5) * 5          # nicht bei jeder Kleinigkeit neu senden
        else:
            details, start = "🎵 Musik mit CleanVC", None
        state = self._game_text() if self.game else "sauber & jugendfrei 🧼"
        self._presence_snap = (details, state, start, bool(self.player.playing))

    def _game_text(self):
        g = self.game
        if not g:
            return "Kein Spiel erkannt"
        return f"🎮 {g['game']}" + (f" – {g['detail']}" if g.get("detail") else "")

    def _on_game(self, g):
        old = self.game
        self.game = g
        if hasattr(self, "game_lbl") and self.game_lbl.winfo_exists():
            self.game_lbl.config(text=self._game_text(), fg=self.T["fg"] if g else self.T["muted"])
        prof = self.game_profiles().get(self._game_text()) if g else None
        # 1) ZUERST Ziel automatisch auf Roblox stellen (ausser das Spiel-Profil sagt etwas anderes).
        #    Erst danach das Profil anwenden – sonst speichert _switch_target die Profil-Lautstaerke
        #    ins Discord-Profil und das Roblox-Profil ueberschreibt sie wieder.
        if g and g["game"] == "Roblox" and self.game_auto.get() and self.target.get() != "roblox" \
                and not (prof or {}).get("target"):
            self.target.set("roblox")
            self._switch_target()
            self.status_txt.set("🎮 Roblox erkannt – Einstellungen für Roblox geladen")
            self._build_ui()
            self.show(self.page)
        # 2) dann das Spiel-Profil
        if g and (not old or old.get("detail") != g.get("detail") or old.get("game") != g.get("game")):
            self.status_txt.set("Erkannt: " + self._game_text())
            if prof:
                self.apply_game_profile(self._game_text(), auto=True)     # 🎮 Spiel-Profil laden
        self._refresh_game_profiles()

    RBX_MAX_VOL = 60

    def _guard_on(self):
        return bool(getattr(self, "rbx_guard", None) and self.rbx_guard.get() and self.target.get() == "roblox")

    def _apply_guard(self):
        """Roblox-Schutz: im Roblox-Modus kein Boost/Mega und Lautstaerke begrenzen."""
        self.player.fx.guard = self._guard_on()      # Effekte (Bass, Echo …) duerfen dann nicht lauter machen
        if not self._guard_on():
            return
        if self.boost.get():
            self.boost.set(0)
            self.engine.boost = 0
        if self.vol_music.get() > self.RBX_MAX_VOL:
            self.vol_music.set(self.RBX_MAX_VOL)
            self.player.volume = self.RBX_MAX_VOL / 100

    def _boost_changed(self):
        if self._guard_on() and self.boost.get():
            self.boost.set(0)
            self.status_txt.set("🛡 Roblox-Schutz: Boost/Mega ist im Roblox-Modus aus (zu laut = VC-Sperre)")
        self.engine.boost = self.boost.get()

    def _guard_warn(self):
        """Einmal pro Start vor dem ersten Song im Roblox-Modus warnen. True = abspielen."""
        if not self._guard_on() or getattr(self, "_guard_ok", False):
            return True
        ok = messagebox.askyesno(APP, "🚨 Achtung, Roblox-Modus\n\nRoblox wertet Musik im Voice-Chat als Störung "
                                      "und kann deinen Voice-Chat dafür sperren – auch bei sauberen Songs.\n\n"
                                      "Für Musik mit Freunden ist Discord sicherer.\n\nTrotzdem abspielen?")
        self._guard_ok = ok
        return ok

    def _rbx_changed(self):
        core.ROBLOX_RULES = self.rbx_rules.get()
        self._save()
        self.status_txt.set("🛡 Roblox-Regeln " + ("an" if core.ROBLOX_RULES else "aus"))

    # ── 🎮 Spiel-Profile (pro Spiel: Playlist, Board, Lautstaerke, Effekt, Modus) ──
    GP_KEEP = "(nicht ändern)"

    def game_profiles(self):
        return self.cfg.setdefault("game_profiles", {})

    def _fx_choices(self):
        """[(Anzeige, Wert)] fuer die Effekt-Auswahl im Profil."""
        out = [(n, k) for k, n in core.MusicFX.MODES.items()]
        out += [("⭐ " + n, core.FX_PRESET_PREFIX + n) for n in sorted(getattr(self, "fx_presets", {}), key=str.lower)]
        return out

    def _fx_current_choice(self):
        fx = self.player.fx
        if fx.mode in core.MusicFX.MODES:
            return fx.mode
        cur = fx.get_state()
        for n, st in getattr(self, "fx_presets", {}).items():
            if st == cur:
                return core.FX_PRESET_PREFIX + n
        return None

    def _gp_describe(self, p):
        bits = []
        if p.get("playlist"):
            bits.append("🎶 " + p["playlist"])
        if p.get("board"):
            bits.append("🔊 " + p["board"])
        if "volume" in p:
            bits.append(f"🔈 {p['volume']} %")
        if p.get("fx"):
            fx = p["fx"]
            bits.append("✨ " + (fx[len(core.FX_PRESET_PREFIX):] if fx.startswith(core.FX_PRESET_PREFIX)
                                 else core.MusicFX.MODES.get(fx, fx)))
        if p.get("target"):
            bits.append("🎯 " + ("Roblox" if p["target"] == "roblox" else "Discord"))
        return "  ·  ".join(bits) or "ändert nichts"

    def apply_game_profile(self, key, auto=False):
        """Profil eines Spiels anwenden. Lautstaerke nie ueber den Roblox-Schutz,
        Playlist nur, wenn gerade nichts laeuft. True = es gab ein Profil."""
        prof = self.game_profiles().get(key)
        if not prof:
            return False
        plan = core.plan_game_profile(
            prof, current_target=self.target.get(), guard=bool(self.rbx_guard.get()),
            playing=bool(self.player.playing), max_vol=self.RBX_MAX_VOL, playlists=list(self.playlists),
            boards=list(self.sound_boards), presets=getattr(self, "fx_presets", {}))
        notes = []
        if "target" in plan:
            self.target.set(plan["target"])
            self._switch_target()
            notes.append("Roblox-Modus" if plan["target"] == "roblox" else "Discord-Modus")
        if "volume" in plan:
            self.vol_music.set(plan["volume"])
            self.player.volume = plan["volume"] / 100
            self._apply_guard()                          # doppelt sicher: Roblox-Schutz gewinnt immer
            notes.append(f"Lautstärke {int(self.vol_music.get())} %" + (" (🛡 begrenzt)" if plan.get("capped") else ""))
        if "board" in plan:
            self.sb_board = plan["board"]
            self._render_sounds()
            notes.append("Board „" + plan["board"] + "“")
        if "fx" in plan:
            self.player.fx.set_state(plan["fx"])
            self._fx_changed()
            notes.append("Effekt " + self.player.fx.describe())
        if "playlist" in plan and self.play_playlist_by_name(plan["playlist"]):
            notes.append("spiele „" + plan["playlist"] + "“")
        self._save()
        if "target" in plan:
            self._build_ui()
            self.show(self.page)
        self.status_txt.set(("🎮 " if auto else "✔ ") + "Profil " + key.replace("🎮 ", "") + ": " +
                            (", ".join(notes) if notes else "nichts zu ändern"))
        return True

    def _refresh_game_profiles(self):
        """Karte „Spiel-Profile“ in Extras auffrischen (falls sichtbar)."""
        box = getattr(self, "gp_list", None)
        if not box or not box.winfo_exists():
            return
        T = self.T
        if getattr(self, "gp_now", None) and self.gp_now.winfo_exists():
            key = self._game_text() if self.game else ""
            has = key in self.game_profiles()
            self.gp_now.config(text=(key + ("  ·  Profil vorhanden ✔" if has else "  ·  noch kein Profil"))
                               if key else "Gerade läuft kein Spiel. Starte ein Spiel – oder lege ein Profil von Hand an.")
        for w in box.winfo_children():
            w.destroy()
        profs = self.game_profiles()
        if not profs:
            self.lbl(box, "Noch keine Spiel-Profile gespeichert.", 9, muted=True, bg=T["panel"]).pack(anchor="w", pady=4)
            return
        cur = self._game_text() if self.game else ""
        for name in sorted(profs, key=str.lower):
            row = tk.Frame(box, bg=T["card"])
            row.pack(fill="x", pady=3)
            txt = tk.Frame(row, bg=T["card"])
            txt.pack(side="left", fill="x", expand=True, padx=12, pady=8)
            self.lbl(txt, name + ("   ● läuft gerade" if name == cur else ""), 10, bold=True, bg=T["card"],
                     fg=T["acc"] if name == cur else None).pack(anchor="w")
            self.lbl(txt, self._gp_describe(profs[name]), 8, muted=True, bg=T["card"], wraplength=480,
                     justify="left").pack(anchor="w", pady=(2, 0))
            self.btn(row, "🗑", lambda n=name: self.delete_game_profile(n), small=True, bg=T["card"]).pack(side="right", padx=(0, 10))
            self.btn(row, "✏ Bearbeiten", lambda n=name: self.edit_game_profile(n), small=True, bg=T["card"]).pack(side="right", padx=4)
            self.btn(row, "▶", lambda n=name: self.apply_game_profile(n), small=True, bg=T["card"]).pack(side="right")

    _refresh_game_playlist = _refresh_game_profiles      # alter Name (wird noch von _on_game benutzt)

    def game_profile_from_current(self):
        """Profil für das laufende Spiel aus den jetzigen Einstellungen."""
        key = self._game_text() if self.game else ""
        if not key:
            messagebox.showinfo(APP, "Gerade läuft kein Spiel.\n\nStarte zuerst das Spiel (z. B. Roblox) – "
                                     "oder lege mit „+ Neues Profil“ eins von Hand an.")
            return
        if key in self.game_profiles() and not messagebox.askyesno(
                APP, f"Für „{key}“ gibt es schon ein Profil. Mit den jetzigen Einstellungen überschreiben?"):
            return
        p = dict(self.game_profiles().get(key, {}))          # z. B. Playlist behalten, wenn gerade keine offen ist
        p.update({k: v for k, v in dict(volume=self.vol_music.get(), target=self.target.get(),
                                         fx=self._fx_current_choice(), board=self.sb_board,
                                         playlist=self.view).items() if v is not None})
        self.game_profiles()[key] = core.clean_game_profile(p)
        self._save()
        self._refresh_game_profiles()
        self.status_txt.set(f"✔ Profil gespeichert: {key}")

    def delete_game_profile(self, name):
        if name in self.game_profiles() and messagebox.askyesno(APP, f"Profil „{name}“ löschen?"):
            del self.game_profiles()[name]
            self._save()
            self._refresh_game_profiles()

    def edit_game_profile(self, name=None):
        """Fenster zum Bearbeiten (name=None: neues Profil, Spielname eintippen)."""
        T = self.T
        p = dict(self.game_profiles().get(name, {})) if name else {}
        win = tk.Toplevel(self, bg=T["bg"])
        win.title("🎮 Spiel-Profil")
        win.transient(self)
        win.resizable(False, False)
        f = tk.Frame(win, bg=T["bg"], padx=22, pady=18)
        f.pack(fill="both")
        self.lbl(f, "🎮 Spiel-Profil", 14, bold=True).pack(anchor="w")
        self.lbl(f, "Wird automatisch geladen, sobald CleanVC das Spiel erkennt. „(nicht ändern)“ = so lassen, wie es gerade ist.",
                 8, muted=True, wraplength=430, justify="left").pack(anchor="w", pady=(2, 12))
        grid = tk.Frame(f, bg=T["bg"])
        grid.pack(fill="x")
        row = [0]

        def line(title):
            self.lbl(grid, title, 9, bold=True).grid(row=row[0], column=0, sticky="w", pady=6, padx=(0, 14))
            cell = tk.Frame(grid, bg=T["bg"])
            cell.grid(row=row[0], column=1, sticky="w", pady=6)
            row[0] += 1
            return cell

        game_var = tk.StringVar(value=name or (self._game_text() if self.game else "🎮 "))
        c = line("Spiel")
        if name:
            self.lbl(c, name, 10).pack(anchor="w")
        else:
            tk.Entry(c, textvariable=game_var, width=30, bg=T["card"], fg=T["fg"], insertbackground=T["fg"],
                     relief="flat", font=(FONT, 10)).pack(ipady=4)

        def combo(title, values, cur):
            cc = line(title)
            var = tk.StringVar(value=cur)
            cb = ttk.Combobox(cc, textvariable=var, values=values, state="readonly", width=28)
            cb.pack(anchor="w")
            return var

        K = self.GP_KEEP
        pl_var = combo("🎶 Playlist", [K] + list(self.playlists), p.get("playlist") or K)
        bd_var = combo("🔊 Soundboard-Board", [K, core.ALL_BOARD] + list(self.sound_boards), p.get("board") or K)
        fxc = self._fx_choices()
        fx_name = next((d for d, v in fxc if v == p.get("fx")), K)
        fx_var = combo("✨ Musik-Effekt", [K] + [d for d, _ in fxc], fx_name)
        tg_names = {"roblox": "Roblox", "discord": "Discord"}
        tg_var = combo("🎯 Modus", [K, "Roblox", "Discord"], tg_names.get(p.get("target"), K))
        c = line("🔈 Musik-Lautstärke")
        vol_on = tk.BooleanVar(value="volume" in p)
        vol = tk.DoubleVar(value=p.get("volume", self.vol_music.get()))
        self.switch(c, vol_on).pack(side="left", padx=(0, 10))
        self.mini_slider(c, vol, lambda v: None, maxv=200, length=180).pack(side="left")
        hint = self.lbl(f, "", 8, muted=True, wraplength=430, justify="left")
        hint.pack(anchor="w", pady=(8, 0))

        def upd_hint(*a):
            rb = tg_var.get() == "Roblox" or (tg_var.get() == K and self.target.get() == "roblox")
            hint.config(text=f"🛡 Im Roblox-Modus mit Roblox-Schutz bleibt die Musik trotzdem bei höchstens "
                             f"{self.RBX_MAX_VOL} %." if rb and vol_on.get() and vol.get() > self.RBX_MAX_VOL else "")
        for v in (tg_var, vol_on, vol):
            v.trace_add("write", upd_hint)
        upd_hint()

        def ok():
            key = name or game_var.get().strip()
            if key and not key.startswith("🎮 "):
                key = "🎮 " + key
            if not key or key == "🎮":
                messagebox.showinfo(APP, "Bitte den Namen des Spiels eintragen (so wie links in der Seitenleiste).", parent=win)
                return
            newp = dict(playlist=None if pl_var.get() == K else pl_var.get(),
                        board=None if bd_var.get() == K else bd_var.get(),
                        fx=dict(fxc).get(fx_var.get()),
                        target={"Roblox": "roblox", "Discord": "discord"}.get(tg_var.get()),
                        volume=vol.get() if vol_on.get() else None)
            self.game_profiles()[key] = core.clean_game_profile(newp)
            self._save()
            win.destroy()
            self._refresh_game_profiles()
            self.status_txt.set(f"✔ Profil gespeichert: {key}")
        bar = tk.Frame(f, bg=T["bg"])
        bar.pack(fill="x", pady=(16, 0))
        self.btn(bar, "Speichern", ok, accent=True).pack(side="right")
        self.btn(bar, "Abbrechen", win.destroy).pack(side="right", padx=(0, 8))
        win.update_idletasks()
        win.geometry(f"+{self.winfo_rootx() + 220}+{self.winfo_rooty() + 120}")
        return win

    def _set_game_profiles(self, col):
        """Karte „🎮 Spiel-Profile“ (Extras-Tab)."""
        T = self.T
        box = self.section(col, "🎮 Spiel-Profile")
        r = self.setting_row(box, "Profil pro Spiel", "Für jedes Spiel eigene Einstellungen: Playlist, Soundboard-Board, "
                             "Musik-Lautstärke, Effekt und Roblox/Discord-Modus. Startest du das Spiel, lädt CleanVC sie "
                             "automatisch. Die Playlist startet nur, wenn gerade nichts läuft.")
        self.btn(r, "+ Neues Profil", lambda: self.edit_game_profile(None), small=True).pack()
        r = self.setting_row(box, "Gerade erkannt", "…")
        self.btn(r, "💾 Profil aus jetzigen Einstellungen", self.game_profile_from_current, accent=True, small=True).pack()
        self.gp_now = [w for w in r.master.winfo_children() if w is not r][0].winfo_children()[1]   # Erklaer-Text der Zeile
        self.gp_list = tk.Frame(box, bg=T["panel"])
        self.gp_list.pack(fill="x", padx=18, pady=(0, 14))
        self._refresh_game_profiles()

    def play_playlist_by_name(self, name):
        paths = self._view_paths(name)
        idx = [self.playlist.index(p) for p in paths if p in self.playlist]
        if not idx:
            return False
        self.play_ctx = [self.playlist[k] for k in idx]
        self.play_index(random.choice(idx) if self.shuffle.get() else idx[0])
        return True

    # ── Songwünsche / Join-Sound ──
    def _wish_status(self):
        b = getattr(self, "wishbot", None)
        return "● " + (b.status if b else "aus")

    def _wish_changed(self, restart=False):
        self._save()
        if extras is None or not hasattr(extras, "WishBot"):
            return
        b = extras.make_wishbot(self)
        b.owner = self.join_owner.get().strip() if self.join_on.get() else ""
        want = (self.wish_on.get() or self.join_on.get()) and bool(self.wish_token.get().strip())
        if b.running and (restart or not want):
            b.stop()
        if want and not b.running:
            b.start(self.wish_token.get())

    # ── Mini-Player: kleines Fenster, immer im Vordergrund ──
    def toggle_mini(self):
        w = getattr(self, "mini", None)
        if w is not None and w.winfo_exists():
            self.cfg["mini_pos"] = [w.winfo_x(), w.winfo_y()]
            w.destroy()
            self.mini = None
            return
        T = self.T
        w = tk.Toplevel(self)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.configure(bg=T["side"], highlightthickness=1, highlightbackground=T.get("line", "#2a2a2a"))
        x, y = self.cfg.get("mini_pos") or [self.winfo_screenwidth() - 380, 60]
        w.geometry(f"340x76+{int(x)}+{int(y)}")
        top = tk.Frame(w, bg=T["side"])
        top.pack(fill="both", expand=True, padx=12, pady=8)
        txt = tk.Frame(top, bg=T["side"])
        txt.pack(side="left", fill="both", expand=True)
        w.t1 = tk.Label(txt, text="", bg=T["side"], fg=T["fg"], font=(FONT, 10, "bold"), anchor="w")
        w.t1.pack(fill="x")
        w.t2 = tk.Label(txt, text="", bg=T["side"], fg=T["muted"], font=(FONT, 8), anchor="w")
        w.t2.pack(fill="x")
        btns = tk.Frame(top, bg=T["side"])
        btns.pack(side="right")
        for sym, cb in (("⏮", self.prev_track), ("⏯", self.play_pause), ("⏭", lambda: self.next_track(False)),
                        ("✕", self.toggle_mini)):
            b = tk.Label(btns, text=sym, bg=T["side"], fg=T["fg"] if sym != "✕" else T["muted"],
                         font=(FONT, 13), cursor="hand2", padx=5)
            b.pack(side="left")
            b.bind("<Button-1>", lambda e, c=cb: c())
        drag = {}

        def start(e):
            drag.update(x=e.x_root - w.winfo_x(), y=e.y_root - w.winfo_y())

        def move(e):
            w.geometry(f"+{e.x_root - drag.get('x', 0)}+{e.y_root - drag.get('y', 0)}")
        for z in (w, top, txt, w.t1, w.t2):
            z.bind("<Button-1>", start)
            z.bind("<B1-Motion>", move)
        self.mini = w
        self._mini_tick()

    def _mini_tick(self):
        w = getattr(self, "mini", None)
        if w is None or not w.winfo_exists():
            return
        title = os.path.splitext(os.path.basename(self.playlist[self.current]))[0] \
            if 0 <= self.current < len(self.playlist) else "Nichts ausgewählt"
        w.t1.config(text=title[:38])
        st = "▶ läuft" if self.player.playing else "⏸ pausiert"
        w.t2.config(text=f"{st} · Mikro {'an' if self.mic_on.get() else 'aus'}")
        self.after(500, self._mini_tick)

    def _now_title(self):
        if 0 <= self.current < len(self.playlist) and self.player.playing:
            return os.path.splitext(os.path.basename(self.playlist[self.current]))[0]
        return ""

    def _play_join_sound(self, who):
        name = self.join_sound.get()
        for i, s in enumerate(self.sounds):
            if s["name"] == name:
                self.play_sound(i)
                break
        self.status_txt.set(f"🚪 {who} ist in den Call gekommen")

    def toggle_remote(self, quiet=False):
        if extras is None:
            return messagebox.showerror(APP, "Fernbedienung nicht verfügbar (extras.py fehlt).")
        if getattr(self, "remote", None) and self.remote.httpd:
            self.remote.stop()
            self.remote_on.set(False)
            self._save()
            self._refresh_remote_ui()
            return
        extras.make_remote(self)
        if not self.remote.start():
            if not quiet:
                messagebox.showerror(APP, "Fernbedienung konnte nicht gestartet werden (Port belegt?).")
            return
        self.remote_on.set(True)
        self._save()
        self._refresh_remote_ui()

    def _refresh_remote_ui(self):
        lbl = getattr(self, "remote_lbl", None)
        if lbl is None or not lbl.winfo_exists():
            return
        on = bool(getattr(self, "remote", None) and self.remote.httpd)
        self.remote_btn.config(text="■ Stoppen" if on else "▶ Starten")
        if not on:
            lbl.config(text="aus")
            self.remote_qr.config(image="")
            self.remote_show.pack_forget()
            self.remote_copy.pack_forget()
            return
        # Adresse (IP) wird nie angezeigt – wichtig, wenn du streamst. QR-Code nur auf Klick für 30 s.
        lbl.config(text="✅ Läuft. Die Adresse ist versteckt (sicher beim Streamen).\n"
                        "Zum Verbinden kurz den QR-Code zeigen und mit dem Handy scannen.")
        self.remote_qr.config(image="")
        self.remote_show.pack(anchor="w", pady=(8, 4))
        self.remote_copy.pack(anchor="w")

    def _remote_reveal(self):
        if not (getattr(self, "remote", None) and self.remote.httpd):
            return
        url = self.remote.url

        def work():
            try:
                img = extras.qr_image(url, 200)
                self.hotq.put(("remote_qr", img))
            except Exception:
                _log.debug("ignoriert", exc_info=True)
        threading.Thread(target=work, daemon=True).start()
        self.after(30000, lambda: self.remote_qr.config(image="") if self.remote_qr.winfo_exists() else None)

    def _remote_copy(self):
        if getattr(self, "remote", None) and self.remote.httpd:
            self.clipboard_clear()
            self.clipboard_append(self.remote.url)
            self.status_txt.set("📋 Link kopiert – nicht in den Stream-Chat schicken 😉")

    # ───────────── Spotify-Import & Sound-Pack ─────────────
    def spotify_import(self):
        url = self.spot_var.get().strip()
        if not url:
            return messagebox.showinfo(APP, "Füge einen Spotify-Link ein (Playlist oder Album, muss öffentlich sein).")
        self.status_txt.set("🎧 Lese Spotify-Playlist …")

        def work():
            try:
                name, tracks = extras.spotify_tracks(url)
            except Exception as e:
                self.hotq.put(("error", f"Spotify-Import fehlgeschlagen:\n{e}"))
                return
            self.hotq.put(("spotify_ok", (name, tracks)))
        threading.Thread(target=work, daemon=True).start()

    def sound_pack(self):
        have = {x["name"].lower() for x in self.sounds}
        todo = [q for q in extras.SOUND_PACK if not any(w in have for w in [q.lower()])]
        if not messagebox.askyesno(APP, f"{len(todo)} beliebte Meme-Sounds ins Soundboard laden?\n"
                                        "(Vine Boom, Bruh, Metal Pipe, Airhorn, … – dauert ein paar Minuten)"):
            return
        self.show("sounds")
        self._yt_jobs([(q, "sound") for q in todo])

    def autostart_changed(self):
        if extras is None or not extras.set_autostart(self.autostart.get()):
            self.autostart.set(False)
            messagebox.showinfo(APP, "Autostart geht nur unter Windows.")

    # --- Tab: Extras ---
    def _set_extra(self, col):
        T = self.T
        box = self.section(col, "Beim Zocken")
        r = self.setting_row(box, "🎮 Overlay (wie bei Discord)", "Widgets über dem Spiel: Musik, Mikro, Soundboard, Songtext. "
                             "F6 = Bearbeiten (verschieben, 📌 anpinnen, ausblenden). Angepinnte Widgets bleiben "
                             "sichtbar und Klicks gehen durch. Roblox im Fenster- oder randlosen Modus.")
        self.switch(r, self.overlay_on, lambda: (self.overlay_on.set(not self.overlay_on.get()), self.toggle_overlay())).pack()
        r = self.setting_row(box, "Overlay bearbeiten", "Öffnet den Bearbeiten-Modus (geht auch mit F6 im Spiel). Dann Widgets einfach mit der Maus ziehen.")
        self.btn(r, "✏ Bearbeiten", self.overlay_edit, small=True).pack()
        r = self.setting_row(box, "📊 Visualizer im Overlay", "Kleine Balken im Musik-Widget, die zur Musik hüpfen.")
        self.switch(r, self.ov_viz, lambda: (self._save(), getattr(self, 'ovm', None) and self.ovm.build())).pack()
        r = self.setting_row(box, "🎮 Spiel erkennen", "CleanVC sieht, welches Spiel läuft – bei Roblox sogar welches "
                             "Roblox-Spiel (z. B. RIVALS). Wird links in der Seitenleiste, im Overlay und auf dem Handy gezeigt.")
        self.switch(r, self.game_detect, self._save).pack()
        r = self.setting_row(box, "Automatisch auf Roblox umstellen", "Sobald Roblox läuft, werden deine Roblox-Einstellungen "
                             "geladen (Jugendschutz, Boost …).")
        self.switch(r, self.game_auto, self._save).pack()
        r = self.setting_row(box, "Mit Windows starten", "CleanVC startet automatisch (minimiert), wenn du den PC anmachst.")
        self.switch(r, self.autostart, self.autostart_changed).pack()
        r = self.setting_row(box, "Beim Schließen in die Taskleiste minimieren", "Das ✕ versteckt CleanVC nur – es läuft "
                             "unten rechts (Symbol neben der Uhr) weiter. Beenden über Rechtsklick auf das Symbol."
                             + ("" if getattr(self, "tray", None) is not None else "  (Gerade aus: Paket „pystray“ fehlt.)"),
                             last=True)
        self.switch(r, self.tray_close, self._save).pack()
        self._set_game_profiles(col)          # 🎮 Spiel-Profile
        self._set_overlay_editor(col)         # 🖼 Overlay-Editor
        box = self.section(col, "🙋 Songwünsche über Discord")
        r = self.setting_row(box, "Songwünsche an", "Deine Freunde schreiben im Discord  !wunsch Songname  (oder einen "
                             "Spotify/YouTube-Link) und der Song kommt in deine Warteschlange. !np zeigt, was läuft.")
        self.switch(r, self.wish_on, self._wish_changed).pack()
        r = self.setting_row(box, "Bot-Token", "Im Developer Portal bei deiner App unter „Bot“: Token kopieren, "
                             "„Message Content Intent“ einschalten und den Bot auf deinen Server einladen. "
                             "Der Token bleibt nur auf deinem PC.")
        ent = tk.Entry(r, textvariable=self.wish_token, width=22, show="•", bg=T["card"], fg=T["fg"],
                       insertbackground=T["fg"], relief="flat", font=(FONT, 10))
        ent.pack(side="left", ipady=5, padx=(0, 6))
        self.btn(r, "Verbinden", lambda: (self.wish_on.set(True), self._wish_changed(restart=True)), small=True).pack(side="left")
        r = self.setting_row(box, "Status", None)
        self.wish_lbl = self.lbl(r, self._wish_status(), 9, muted=True, bg=T["panel"])
        self.wish_lbl.pack()
        extras.wish_settings_ui(self, box)
        r = self.setting_row(box, "🚪 Join-Sound", "Kommt ein Freund in deinen Discord-Sprachkanal, spielt CleanVC "
                             "einen Sound aus deinem Soundboard ab. Braucht den Bot von oben.")
        self.switch(r, self.join_on, self._wish_changed).pack()
        r = self.setting_row(box, "Dein Discord-Name", "Damit der Bot weiß, welcher Kanal deiner ist.")
        ent = tk.Entry(r, textvariable=self.join_owner, width=18, bg=T["card"], fg=T["fg"],
                       insertbackground=T["fg"], relief="flat", font=(FONT, 10))
        ent.pack(side="left", ipady=5)
        ent.bind("<FocusOut>", lambda e: self._wish_changed())
        r = self.setting_row(box, "Welcher Sound?", None, last=True)
        cb = ttk.Combobox(r, textvariable=self.join_sound, state="readonly", width=20,
                          values=[s["name"] for s in self.sounds])
        cb.pack()
        cb.bind("<<ComboboxSelected>>", lambda e: self._save())
        box = self.section(col, "💬 Discord-Status")
        r = self.setting_row(box, "„Spielt CleanVC“ in Discord zeigen", "Deine Freunde sehen in Discord, welcher Song gerade "
                             "läuft und welches Spiel du spielst. Discord muss auf dem PC offen sein.")
        self.switch(r, self.dc_status, self._dc_status_changed).pack()
        r = self.setting_row(box, "Discord-App-ID", "Einmal auf discord.com/developers eine App „CleanVC“ anlegen und "
                             "die Application ID hier einfügen.", last=True)
        ent = tk.Entry(r, textvariable=self.dc_appid, width=22, bg=T["card"], fg=T["fg"], insertbackground=T["fg"],
                       relief="flat", font=(FONT, 10))
        ent.pack(side="left", ipady=5, padx=(0, 6))
        ent.bind("<FocusOut>", lambda e: self._save())
        self.btn(r, "Speichern", lambda: (self._save(), self._dc_status_changed()), small=True).pack(side="left")
        self.dc_status_lbl = self.lbl(box, "", 8, muted=True, bg=T["panel"])
        self.dc_status_lbl.pack(anchor="w", padx=18, pady=(0, 10))
        box = self.section(col, "⌨ Tastenkürzel")
        km = self.keymap()
        for i, (act, label, _) in enumerate(self.KEY_ACTIONS):
            r = self.setting_row(box, label, "Funktioniert auch im Spiel." if i == 0 else None)
            if km.get(act):
                self.btn(r, "✕", lambda a=act: self.clear_action_key(a), small=True).pack(side="right", padx=(6, 0))
            self.btn(r, (km.get(act) or "keine Taste").upper(), lambda a=act, l=label: self.set_action_key(a, l),
                     accent=bool(km.get(act)), small=True).pack(side="right")
        r = self.setting_row(box, "Push-to-Talk-Taste", "Einschalten unter Ton & Mikro.")
        self.btn(r, (self.ptt_key.get() or "keine").upper(), self.set_ptt_key, small=True).pack()
        r = self.setting_row(box, "Alles zurücksetzen", "F6, F7, F8, F9 und F10 wie am Anfang.", last=True)
        self.btn(r, "Zurücksetzen", self.reset_keys, small=True).pack()
        box = self.section(col, "🎛 Stream Deck")
        r = self.setting_row(box, "Einfach: Hotkey-Taste", "In der Stream-Deck-App die Aktion „System → Hotkey“ auf eine "
                             "Taste ziehen und das CleanVC-Tastenkürzel von oben eintragen (z. B. F9 = Play/Pause). Fertig.")
        r = self.setting_row(box, "Profi: Befehle per Link", "Für jeden Song-, Sound- oder Player-Befehl einen Link kopieren "
                             "und im Stream Deck mit „Website“ (Hintergrund) oder dem Plugin „API Ninja“ benutzen.", last=True)
        self.btn(r, "Links anzeigen", self.streamdeck_dialog, small=True).pack()
        box = self.section(col, "📱 Handy-Fernbedienung")
        r = self.setting_row(box, "Fernbedienung", "Handy muss im selben WLAN sein. QR-Code mit der Handy-Kamera scannen. "
                             "Beim ersten Mal fragt Windows evtl. nach der Firewall → „Zulassen“.")
        self.remote_btn = self.btn(r, "▶ Starten", self.toggle_remote, accent=True, small=True)
        self.remote_btn.pack()
        qr = tk.Frame(box, bg=T["panel"])
        qr.pack(fill="x", padx=18, pady=(0, 12))
        self.remote_qr = tk.Label(qr, bg=T["panel"])
        self.remote_qr.pack(side="left")
        side = tk.Frame(qr, bg=T["panel"])
        side.pack(side="left", padx=14)
        self.remote_lbl = self.lbl(side, "aus", 9, muted=True, bg=T["panel"], wraplength=360, justify="left")
        self.remote_lbl.pack(anchor="w")
        self.remote_show = self.btn(side, "👁 QR-Code zeigen (30 s)", self._remote_reveal, small=True)
        self.remote_copy = self.btn(side, "📋 Link kopieren", self._remote_copy, small=True)
        self._refresh_remote_ui()
        extras.remote_devices_ui(self, box)
        box = self.section(col, "🎧 Spotify-Playlist importieren")
        r = tk.Frame(box, bg=T["panel"])
        r.pack(fill="x", padx=18, pady=12)
        ent = tk.Entry(r, textvariable=self.spot_var, bg=T["card"], fg=T["fg"], insertbackground=T["fg"],
                       relief="flat", font=(FONT, 10), highlightthickness=0)
        ent.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))
        self.btn(r, "Importieren", self.spotify_import, accent=True, small=True).pack(side="left")
        self.lbl(box, "Link einfügen (open.spotify.com/playlist/…). CleanVC sucht jeden Song auf YouTube, lädt ihn "
                      "und legt eine Playlist mit gleichem Namen an. Die Playlist muss öffentlich sein.", 8, muted=True,
                 bg=T["panel"], wraplength=700, justify="left").pack(anchor="w", padx=18, pady=(0, 12))
        box = self.section(col, "🔊 Sound-Pack")
        r = self.setting_row(box, "Meme-Sounds mit einem Klick", "Vine Boom, Bruh, Metal Pipe, Airhorn, Sad Violin, "
                             "Emotional Damage, Taco Bell … ins Soundboard laden.", last=True)
        self.btn(r, "Laden", self.sound_pack, accent=True, small=True).pack()

    def streamdeck_dialog(self):
        T = self.T
        if not (getattr(self, "remote", None) and self.remote.httpd):
            self.toggle_remote(quiet=True)       # die Links brauchen den kleinen Webserver
        if not (getattr(self, "remote", None) and self.remote.httpd):
            return messagebox.showerror(APP, "Konnte den Befehls-Server nicht starten.")
        base = f"http://127.0.0.1:{self.remote.port}/api/cmd?k={self.remote.key}&c="
        w = tk.Toplevel(self)
        w.title("Stream Deck – Befehle")
        w.configure(bg=T["bg"])
        w.geometry(f"560x620+{self.winfo_rootx() + 300}+{self.winfo_rooty() + 60}")
        self.lbl(w, "Stream Deck – Befehle", 16, bold=True, bg=T["bg"]).pack(anchor="w", padx=20, pady=(18, 2))
        self.lbl(w, "„Kopieren“ klicken und den Link im Stream Deck einfügen (Aktion „Website“ mit Haken bei "
                    "„Im Hintergrund“). Die Links funktionieren nur auf diesem PC und nur, solange CleanVC läuft.",
                 9, muted=True, bg=T["bg"], wraplength=510, justify="left").pack(anchor="w", padx=20, pady=(0, 10))
        area, box = self.scroll_area(w)
        area.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        items = [("⏯ Play / Pause", "play"), ("⏭ Nächster Song", "next"), ("⏮ Vorheriger Song", "prev"),
                 ("🎙 Mikro an/aus", "mic"), ("■ Alle Sounds stoppen", "stopsfx"), ("⇄ Zufällig an/aus", "shuffle")]
        items += [(f"🔊 {s['name'][:30]}", f"sound&v={i}") for i, s in enumerate(self.sounds)]

        def copy(u, lab):
            self.clipboard_clear()
            self.clipboard_append(u)
            self.status_txt.set(f"📋 Link kopiert: {lab}")
        sec = self.section(box, "Befehle")
        for i, (lab, cmd) in enumerate(items):
            r = self.setting_row(sec, lab, last=i == len(items) - 1)
            self.btn(r, "📋 Kopieren", lambda u=base + cmd, l=lab: copy(u, l), small=True).pack()

    def show_in_folder(self, p):
        try:
            import subprocess
            if os.name == "nt":
                subprocess.Popen(["explorer", "/select,", os.path.normpath(p)])
            else:
                subprocess.Popen(["xdg-open", os.path.dirname(p)])
        except Exception as ex:
            messagebox.showerror(APP, str(ex))

    def play_from_view(self, i):
        self.play_ctx = [self.playlist[k] for k in self._visible()]
        self.play_index(i)

    def play_view(self, shuffle):
        vis = [k for k in self._visible() if not (self.lock.get() and self._is_explicit(k))]
        if not vis:
            vis = self._visible()
        if not vis:
            return
        self.shuffle.set(shuffle)
        self._refresh_mode_btns()
        self.play_ctx = [self.playlist[k] for k in self._visible()]
        self.play_index(random.choice(vis) if shuffle else vis[0])

    def _auto_changed(self):
        T = self.T
        on = self.auto_censor.get()
        self.auto_btn.config(text="🧼  Auto-Zensur AN" if on else "🧼  Auto-Zensur AUS",
                             bg_color=GREEN if on else _mix(T["card"], "#000000", 0.25), fg="#04210f" if on else T["fg"])
        if on:
            for p in list(self.playlist):
                self._maybe_auto_censor(p)

    def _has_censored(self, path):
        return any((self.checks.get(p) or {}).get("source") == path for p in self.playlist)

    def _maybe_auto_censor(self, path):
        c = self.checks.get(path) or {}
        if (self.auto_censor.get() and c.get("flag") is True and not c.get("censored")
                and not self._has_censored(path) and path not in self.censoring):
            self._queue_censor(path)

    def _lock_changed(self, refresh=True):
        T = self.T
        on = self.lock.get()
        self.lock_btn.config(text="🔒  Jugendschutz AN" if on else "🔓  Jugendschutz AUS",
                             bg_color=GREEN if on else _mix(T["card"], "#000000", 0.25), fg="#04210f" if on else T["fg"])
        if refresh:
            self._render_songs()
            if on and 0 <= self.current < len(self.playlist) and self._is_explicit(self.current) and self.player.playing:
                self.player.playing = False
                self.status_txt.set("🔒 Gestoppt – dieser Song ist gesperrt")

    # ───────────── Seite: Soundboard ─────────────
    def _page_sounds(self, page):
        T = self.T
        top = self.header(page, "Soundboard", "Klick = abspielen · ✂ = schneiden · ⋮ oder Rechtsklick = Taste, Loop, Umbenennen", "🔊")
        self.btn(top, "■  Alle stoppen", self.engine.sfx.stop, accent=True, small=True).pack(side="left")
        bar = RoundBox.make(page, T["panel"], radius=18, pad=10)
        bar.pack(fill="x", pady=(0, 10))
        ent = tk.Entry(bar, textvariable=self.yt_sb_var, bg=T["card"], fg=T["fg"], insertbackground=T["fg"],
                       relief="flat", font=(FONT, 10), highlightthickness=0, width=12)
        ent.pack(side="left", fill="x", expand=True, ipady=7, padx=(0, 8))
        ent.bind("<Return>", lambda e: self.yt_download("sound"))
        self._placeholder(ent, self.yt_sb_var, "🔎  Meme/Sound von YouTube (Link oder Name) …")
        self.btn(bar, "⬇  Laden", lambda: self.yt_download("sound"), accent=True).pack(side="left", padx=2)
        self.btn(bar, "+ Sound", self.add_sounds).pack(side="left", padx=2)
        self.btn(bar, "●  Aufnehmen", self.record_sound).pack(side="left", padx=2)
        self.btn(bar, "Voicemod-Import", self.import_voicemod).pack(side="left", padx=2)
        opt = tk.Frame(page, bg=T["bg"])
        opt.pack(fill="x", pady=(0, 10))
        self.lbl(opt, "Wenn ich einen Sound anklicke:", 9, muted=True).pack(side="left", padx=(0, 8))
        self.seg(opt, self.sb_mode, [("overlap", "Überlagern"), ("exclusive", "Stoppt den alten"),
                                     ("toggle", "Nochmal klicken = Stopp")]).pack(side="left")
        sv = tk.Frame(opt, bg=T["bg"])
        sv.pack(side="right")
        self.slider(sv, "Lautstärke", self.vol_sfx, lambda v: setattr(self.engine.sfx, "volume", v / 100),
                    width=140).pack()
        self.lbl(page, "Klick = abspielen  ·  Rechtsklick = Taste zuweisen (geht auch im Spiel), Loop, Schneiden, Umbenennen", 8,
                 muted=True).pack(anchor="w", pady=(0, 6))
        body = tk.Frame(page, bg=T["bg"])
        body.pack(fill="both", expand=True)
        side = RoundBox.make(body, T["panel"], radius=18, pad=10)
        side.pack(side="left", fill="y", padx=(0, 10))
        side.shell.configure(width=180)
        self.sb_boards_box = tk.Frame(side, bg=T["panel"], width=160)
        self.sb_boards_box.pack(fill="both", expand=True)
        area, self.sb_box = self.scroll_area(body)
        area.pack(side="left", fill="both", expand=True)
        self.sb_tiles = []
        self._render_sounds()

    def _render_sounds(self):
        T = self.T
        if not getattr(self, "sb_box", None) or not self.sb_box.winfo_exists():
            return
        for w in self.sb_box.winfo_children():
            w.destroy()
        self.sb_tiles = []
        self._render_boards()
        cols = 5
        grid = tk.Frame(self.sb_box, bg=T["bg"])
        grid.pack(fill="x")
        for c in range(cols):
            grid.columnconfigure(c, weight=1, uniform="t")
        idx = core.board_indices(self.sounds, self.sound_boards, self.sb_board)
        for n, i in enumerate(idx):
            t = self._sound_tile(grid, i, self.sounds[i])
            t.grid(row=n // cols, column=n % cols, padx=5, pady=5, sticky="nsew")
            t.idx = i
            self.sb_tiles.append(t)
        if not self.sounds:
            self.lbl(self.sb_box, "Noch keine Sounds – füge welche hinzu, nimm einen auf oder lade sie von YouTube.", 10,
                     muted=True).pack(pady=40)
        elif not idx:
            self.lbl(self.sb_box, f"Board „{self.sb_board}“ ist noch leer.\n"
                                  "Neue Sounds landen automatisch hier – oder bei einem Sound ⋮ → „Zu Board …“.", 10,
                     muted=True, anchor="center", justify="center").pack(pady=40)

    # ── Boards (Soundboard-Seiten) ──
    def _render_boards(self):
        T = self.T
        box = getattr(self, "sb_boards_box", None)
        if box is None or not box.winfo_exists():
            return
        for w in box.winfo_children():
            w.destroy()
        self.lbl(box, "BOARDS", 8, bold=True, muted=True, bg=T["panel"]).pack(anchor="w", padx=8, pady=(2, 6))
        names = [core.ALL_BOARD] + list(self.sound_boards)
        for name in names:
            on = name == self.sb_board
            cnt = len(core.board_indices(self.sounds, self.sound_boards, name))
            bg = T["acc"] if on else T["panel"]
            fg = T["acc_fg"] if on else T["fg"]
            row = tk.Frame(box, bg=bg, cursor="hand2")
            row.pack(fill="x", pady=1)
            a = tk.Label(row, text=("🗂  " if name == core.ALL_BOARD else "▸  ") + name[:16], bg=bg, fg=fg,
                         font=(FONT, 9, "bold" if on else "normal"), anchor="w", padx=8, pady=5, cursor="hand2")
            a.pack(side="left", fill="x", expand=True)
            b = tk.Label(row, text=str(cnt), bg=bg, fg=fg if on else T["muted"], font=(FONT, 8), padx=8, cursor="hand2")
            b.pack(side="right")
            for w in (row, a, b):
                w.bind("<Button-1>", lambda e, n=name: self.set_board(n))
                w.bind("<Button-3>", lambda e, n=name: self._board_menu(e, n))
                if not on:
                    w.bind("<Enter>", lambda e, ws=(row, a, b): [x.config(bg=T["hover"]) for x in ws])
                    w.bind("<Leave>", lambda e, ws=(row, a, b): [x.config(bg=T["panel"]) for x in ws])
        self.btn(box, "+ Neues Board", self.new_board, small=True).pack(fill="x", pady=(10, 2))
        self.lbl(box, "Rechtsklick = umbenennen / löschen", 7, muted=True, bg=T["panel"], wraplength=150,
                 justify="left").pack(anchor="w", padx=6, pady=(4, 0))

    def set_board(self, name):
        self.sb_board = name if name in self.sound_boards else core.ALL_BOARD
        self._render_sounds()
        self._save()

    def _board_menu(self, e, name):
        m = self._menu()
        if name == core.ALL_BOARD:
            m.add_command(label="  „Alle“ zeigt immer jeden Sound", state="disabled")
        else:
            m.add_command(label="  Umbenennen …", command=lambda: self.rename_board(name))
            m.add_command(label="  Löschen", command=lambda: self.delete_board(name))
        m.add_separator()
        m.add_command(label="  + Neues Board …", command=self.new_board)
        m.tk_popup(e.x_root, e.y_root)

    def _ask_board_name(self, title, initial=""):
        new = (simpledialog.askstring(APP, title, initialvalue=initial, parent=self) or "").strip()[:30]
        if not new:
            return None
        if new == core.ALL_BOARD or new in self.sound_boards:
            messagebox.showinfo(APP, f"Ein Board „{new}“ gibt es schon.")
            return None
        return new

    def new_board(self, select=True):
        name = self._ask_board_name("Name für das neue Board (z. B. Memes, Roblox, Musik):")
        if name:
            self.sound_boards[name] = []
            if select:
                self.sb_board = name
            self._render_sounds()
            self._save()
        return name

    def rename_board(self, old):
        new = self._ask_board_name("Neuer Name für das Board:", old)
        if not new or old not in self.sound_boards:
            return
        self.sound_boards = {(new if k == old else k): v for k, v in self.sound_boards.items()}
        if self.sb_board == old:
            self.sb_board = new
        self._render_sounds()
        self._save()

    def delete_board(self, name):
        if name not in self.sound_boards:
            return
        if not messagebox.askyesno(APP, f"Board „{name}“ löschen?\nDie Sounds selbst bleiben erhalten (unter „Alle“)."):
            return
        del self.sound_boards[name]
        if self.sb_board == name:
            self.sb_board = core.ALL_BOARD
        self._render_sounds()
        self._save()

    def toggle_sound_board(self, i, board):
        if not (0 <= i < len(self.sounds)) or board not in self.sound_boards:
            return
        items, name = self.sound_boards[board], self.sounds[i]["name"]
        if name in items:
            items.remove(name)
            self.status_txt.set(f"„{name}“ aus Board „{board}“ entfernt")
        else:
            items.append(name)
            self.status_txt.set(f"„{name}“ liegt jetzt in „{board}“")
        self._render_sounds()
        self._save()

    def _board_add_new(self, name):
        """Neuer Sound: landet automatisch im gerade offenen Board."""
        items = self.sound_boards.get(getattr(self, "sb_board", core.ALL_BOARD))
        if items is not None and name not in items:
            items.append(name)

    # ── Sound aufnehmen ──
    def record_sound(self):
        T = self.T
        old = getattr(self, "_rec_win", None)
        if old is not None and old.winfo_exists():
            old.lift()
            return
        win = tk.Toplevel(self, bg=T["bg"])
        self._rec_win = win
        win.title("● Sound aufnehmen")
        win.resizable(False, False)
        self.lbl(win, "●  Sound aufnehmen", 14, bold=True).pack(anchor="w", padx=18, pady=(14, 2))
        self.lbl(win, "Nimmt dein Mikro auf (ohne Effekte). Danach kannst du den Sound direkt schneiden.", 9,
                 muted=True, wraplength=380, justify="left").pack(anchor="w", padx=18)
        secs = tk.DoubleVar(value=float(self.cfg.get("rec_secs", 5)))
        row = tk.Frame(win, bg=T["bg"])
        row.pack(fill="x", padx=18, pady=14)
        self.slider(row, "Länge", secs, lambda v: secs.set(round(v)), maxv=10, minv=3, unit=" s", width=200).pack(fill="x")
        st = self.lbl(win, "Bereit.", 11, bold=True)
        st.pack(anchor="w", padx=18)
        bar = tk.Canvas(win, height=8, bg=T["card"], highlightthickness=0, width=380)
        bar.pack(fill="x", padx=18, pady=(6, 0))
        foot = tk.Frame(win, bg=T["bg"])
        foot.pack(fill="x", padx=18, pady=14)
        go = self.btn(foot, "●  Aufnahme starten", lambda: start(), accent=True)
        go.pack(side="left")
        def cancel():
            if getattr(self, "_rec_busy", False):
                self._rec_cancel = True      # laufende Aufnahme verwerfen (nichts speichern)
            win.destroy()
        self.btn(foot, "Abbrechen", cancel).pack(side="right")
        win.protocol("WM_DELETE_WINDOW", cancel)

        def start():
            n = int(round(secs.get()))
            self.cfg["rec_secs"] = n
            self._rec_cancel = False
            go.pack_forget()
            err = self._rec_start(n)
            if err:
                st.config(text="✖ " + err, fg=RED)
                go.pack(side="left")
                return
            t0 = time.time()

            def tick():
                if not win.winfo_exists() or not getattr(self, "_rec_busy", False):
                    return
                el = time.time() - t0
                st.config(text=f"🔴 Aufnahme läuft … noch {max(0, n - el):.0f} s", fg=RED)
                try:
                    w = bar.winfo_width()
                    bar.delete("all")
                    bar.create_rectangle(0, 0, int(w * min(1, el / n)), 8, fill=RED, width=0)
                except tk.TclError:
                    return
                win.after(100, tick)
            tick()

    def _rec_start(self, secs):
        """Startet die Aufnahme. Rueckgabe: Fehlertext oder None. Ergebnis kommt ueber _rec_finish."""
        if getattr(self, "_rec_busy", False):
            return "Es läuft schon eine Aufnahme."
        eng = self.engine
        has_mic = eng.running and any(type(s).__name__ == "InputStream" for s in eng.streams)
        if has_mic:
            # Mikro laeuft schon ueber die Engine: rohe Mikro-Bloecke mitschneiden (ohne zweiten Stream)
            ring, parts = eng.mic_ring, []
            orig = type(ring).write.__get__(ring)

            def tap(x):
                parts.append(np.array(x, np.float32).reshape(-1))
                return orig(x)
            ring.write = tap
            self._rec_busy = True

            def done():
                ring.__dict__.pop("write", None)
                data = np.concatenate(parts)[:secs * SR] if parts else None
                self._rec_finish(data, None if data is not None and len(data) else "Kein Ton vom Mikro angekommen.")
            self.after(secs * 1000 + 150, done)
            return None
        if sd is None:
            return "Aufnahme geht nicht: Audio-Bibliothek fehlt."
        dev = self._dev_index(self.mic_var.get(), getattr(self, "ins", []))
        self._rec_busy = True

        def work():
            try:
                rec = sd.rec(int(secs * SR), samplerate=SR, channels=1, dtype="float32", device=dev)
                sd.wait()
                self.hotq.put(("rec_done", (np.asarray(rec, np.float32).reshape(-1), None)))
            except Exception as ex:
                self.hotq.put(("rec_done", (None, f"Mikro konnte nicht aufnehmen: {ex}")))
        threading.Thread(target=work, daemon=True).start()
        return None

    def _rec_finish(self, data, err):
        self._rec_busy = False
        if getattr(self, "_rec_cancel", False):
            self._rec_cancel = False
            self.status_txt.set("● Aufnahme abgebrochen")
            return
        win = getattr(self, "_rec_win", None)
        if win is not None and win.winfo_exists():
            win.destroy()
        if err or data is None or not len(data):
            messagebox.showerror(APP, err or "Aufnahme leer.")
            return
        try:
            os.makedirs(SOUND_DIR, exist_ok=True)
            base = "Aufnahme " + time.strftime("%d.%m. %H-%M")
            dst = os.path.join(SOUND_DIR, base + ".wav")
            k = 2
            while os.path.exists(dst):
                dst = os.path.join(SOUND_DIR, f"{base} ({k}).wav")
                k += 1
            pk = float(np.abs(data).max())
            if pk > 0.98:                       # uebersteuert -> leicht absenken
                data = data * (0.98 / pk)
            sf.write(dst, data, SR)
        except Exception as ex:
            messagebox.showerror(APP, f"Aufnahme konnte nicht gespeichert werden:\n{ex}")
            return
        name = os.path.splitext(os.path.basename(dst))[0]
        self.sounds.append(dict(name=name, path=dst))
        self._board_add_new(name)
        self._render_sounds()
        self._save()
        self.status_txt.set(f"● Aufnahme gespeichert: {name}")
        self.cut_sound(len(self.sounds) - 1)

    def _sound_tile(self, parent, i, snd):
        T = self.T
        playing = self.engine.sfx.is_playing(snd["path"])
        f = tk.Frame(parent, bg=T["panel"], padx=10, pady=10, cursor="hand2", highlightthickness=2,
                     highlightbackground=T["acc"] if playing else T["panel"], highlightcolor=T["acc"])
        ic = tk.Canvas(f, width=56, height=56, bg=T["panel"], highlightthickness=0, cursor="hand2")
        col = tile_color(snd["name"])
        ic.create_oval(2, 2, 54, 54, fill=col, outline="")
        ic.create_text(28, 28, text="■" if playing else "▶", fill="white", font=(FONT, 16, "bold"))
        ic.pack()
        name = snd["name"]
        nl = self.lbl(f, name[:22] + ("…" if len(name) > 22 else ""), 9, bold=True, bg=T["panel"], anchor="center",
                      justify="center")
        nl.pack(fill="x", pady=(8, 0))
        badges = (("⌨ " + snd["key"] + "  ") if snd.get("key") else "") + ("🔁 Loop  " if snd.get("loop") else "") + \
            ("✂" if snd.get("start") or snd.get("end") else "")
        bl = self.lbl(f, badges or " ", 8, muted=True, bg=T["panel"], anchor="center")
        bl.pack(fill="x")
        for w in (f, ic, nl, bl):
            w.bind("<Button-1>", lambda e, k=i: self.play_sound(k))
            w.bind("<Button-3>", lambda e, k=i: self._sound_menu(e, k))
        tools = tk.Frame(f, bg=T["panel"])
        tools.place(relx=1.0, x=4, y=-6, anchor="ne") if False else tools.place(relx=1.0, x=8, y=-8, anchor="ne")
        for txt, cb in (("✂", lambda e, k=i: self.cut_sound(k)), ("⋮", lambda e, k=i: self._sound_menu(e, k))):
            b = tk.Label(tools, text=txt, bg=T["panel"], fg=T["muted"], font=(FONT, 11, "bold"), padx=3, cursor="hand2")
            b.pack(side="left")
            b.bind("<Button-1>", cb)
            b.bind("<Enter>", lambda e, w=b: w.config(fg=T["fg"]))
            b.bind("<Leave>", lambda e, w=b: w.config(fg=T["muted"]))
        f.icon, f.playing = ic, playing
        return f

    def _sound_menu(self, e, i):
        T = self.T
        snd = self.sounds[i]
        m = tk.Menu(self, tearoff=0, bg=T["card"], fg=T["fg"], activebackground=T["acc"],
                    activeforeground=T["acc_fg"], bd=0, font=(FONT, 9))
        m.add_command(label=("✓ " if snd.get("loop") else "    ") + "Loop (endlos wiederholen)",
                      command=lambda: (snd.__setitem__("loop", not snd.get("loop")), self._render_sounds()))
        m.add_command(label="    ⌨ Taste zuweisen …" + (f"  (jetzt: {snd['key']})" if snd.get("key") else ""),
                      command=lambda: self.set_sound_key(i))
        if snd.get("key"):
            m.add_command(label="    ⌨ Taste entfernen",
                          command=lambda: (snd.pop("key", None), self._sound_hotkeys(), self._render_sounds(), self._save()))
        m.add_command(label="    ✂ Schneiden …", command=lambda: self.cut_sound(i))
        m.add_command(label="    Umbenennen …", command=lambda: self.rename_sound(i))
        bm = tk.Menu(m, tearoff=0, bg=T["card"], fg=T["fg"], activebackground=T["acc"],
                     activeforeground=T["acc_fg"], bd=0, font=(FONT, 9))
        for b, items in self.sound_boards.items():
            bm.add_command(label=("✓ " if snd["name"] in items else "    ") + b,
                           command=lambda b=b: self.toggle_sound_board(i, b))
        if self.sound_boards:
            bm.add_separator()
        bm.add_command(label="    + Neues Board …",
                       command=lambda: (lambda n: n and self.toggle_sound_board(i, n))(self.new_board(select=False)))
        m.add_cascade(label="    🗂 Zu Board …", menu=bm)
        m.add_command(label="    Als Zensur-Sound verwenden",
                      command=lambda: (self.cen_sound.set(snd["name"]), self.cen_mode.set("sound"),
                                       self.status_txt.set(f"Zensur-Sound: {snd['name']}")))
        m.add_separator()
        m.add_command(label="    Entfernen", command=lambda: self.remove_sound(i))
        m.tk_popup(e.x_root, e.y_root)

    def play_sound(self, i):
        if not (0 <= i < len(self.sounds)):
            return
        snd = self.sounds[i]
        key = snd["path"]
        mode = self.sb_mode.get()
        try:
            if mode == "toggle" and self.engine.sfx.is_playing(key):
                self.engine.sfx.stop_key(key)
            else:
                self.engine.sfx.play(key, snd.get("start", 0), snd.get("end"), loop=snd.get("loop", False),
                                     key=key, exclusive=(mode == "exclusive"))
                self._st_count("sound", snd.get("name") or os.path.basename(key))
        except Exception as ex:
            messagebox.showerror(APP, f"Sound konnte nicht abgespielt werden:\n{ex}")

    def _refresh_tiles(self):
        T = self.T
        keys = self.engine.sfx.playing_keys()
        for t in getattr(self, "sb_tiles", []):
            i = getattr(t, "idx", -1)
            if not (0 <= i < len(self.sounds)):
                continue
            on = self.sounds[i]["path"] in keys
            if on != t.playing:
                t.playing = on
                t.config(highlightbackground=T["acc"] if on else T["panel"])
                t.icon.delete("all")
                t.icon.create_oval(2, 2, 54, 54, fill=tile_color(self.sounds[i]["name"]), outline="")
                t.icon.create_text(28, 28, text="■" if on else "▶", fill="white", font=(FONT, 16, "bold"))

    # ───────────── Seite: Mikrofon ─────────────
    def _apply_mic(self):
        mp = self.engine.mic_proc
        mp.hpf, mp.autolevel = self.mic_hpf.get(), self.mic_auto.get()
        mp.bass, mp.treble, mp.gate = self.mic_bass.get(), self.mic_treble.get(), self.mic_gate.get() / 100
        mp.ns.on, mp.ns.strength = self.mic_ns.get(), self.mic_ns_amt.get() / 100

    def _page_mic(self, page):
        T = self.T
        self.header(page, "Mikrofon", "Stell dein Mikro so ein, wie es bei deinen Freunden ankommen soll. "
                                      "Mit „Mich selbst hören“ hörst du live, wie du klingst.", "🎙")
        area, page = self.scroll_area(page)
        area.pack(fill="both", expand=True)
        self._mic_studio_card(page)
        top = self.card(page, None)
        top.pack(fill="x")
        r = tk.Frame(top, bg=T["panel"])
        r.pack(fill="x")
        self.lbl(r, "Mikrofon", 8, muted=True, bg=T["panel"]).pack(anchor="w")
        cb = ttk.Combobox(r, textvariable=self.mic_var, values=[l for l, _ in self.ins], state="readonly")
        cb.pack(fill="x", pady=(2, 8), ipady=2)
        cb.bind("<<ComboboxSelected>>", self._mic_chosen)
        self.lbl(top, "PEGEL  (grün = gut · gelb = laut · rot = zu laut)", 8, bold=True, muted=True,
                 bg=T["panel"]).pack(anchor="w")
        self.mic_meter = tk.Canvas(top, height=16, bg=T["card"], highlightthickness=0)
        self.mic_meter.pack(fill="x", pady=(4, 0))
        self.mic_clip_lbl = self.lbl(top, "", 8, bold=True, bg=T["panel"], fg=RED)
        self.mic_clip_lbl.pack(anchor="w", pady=(2, 6))
        r2 = tk.Frame(top, bg=T["panel"])
        r2.pack(fill="x")
        self.toggle(r2, "🎙 Mikro an  (F8)", self.mic_on, lambda: setattr(self.engine, "mic_on", self.mic_on.get())).pack(side="left")
        self.toggle(r2, "🧼 Schimpfwörter live überpiepen", self.lc_mic, lambda: self._lc_apply("mic")).pack(side="left", padx=(12, 0))
        self.toggle(r2, "🎧 Mich selbst hören", self.mon_voice,
                    lambda: setattr(self.engine, "mon_voice", self.mon_voice.get())).pack(side="left", padx=20)
        cols = tk.Frame(page, bg=T["bg"])
        cols.pack(fill="x", pady=12)
        L = self.card(cols, "🎚  Klang")
        L.pack(side="left", fill="both", expand=True, padx=(0, 6))
        self.slider(L, "Lautstärke", self.vol_mic, lambda v: setattr(self.engine, "mic_gain", v / 100 * 1.5),
                    maxv=200).pack(fill="x", pady=3)
        self.slider(L, "Bass", self.mic_bass, lambda v: self._apply_mic(), maxv=12, minv=-12, unit=" dB").pack(fill="x", pady=3)
        self.slider(L, "Höhen", self.mic_treble, lambda v: self._apply_mic(), maxv=12, minv=-12, unit=" dB").pack(fill="x", pady=3)
        R = self.card(cols, "🧹  Störgeräusche")
        R.pack(side="left", fill="both", expand=True, padx=(6, 0))
        self.toggle(R, "🔇 Geräuschunterdrückung (nur Mikro, Musik bleibt unberührt)", self.mic_ns, self._apply_mic).pack(anchor="w", pady=2)
        self.slider(R, "Stärke", self.mic_ns_amt, lambda v: self._apply_mic()).pack(fill="x", pady=3)
        self.lbl(R, "Tipp: Schalte dafür in Discord unter Sprache & Video die Rauschunterdrückung (Krisp) "
                    "und die Echo-Unterdrückung aus – sonst filtert Discord auch die Musik und den Piep weg.", 8,
                 muted=True, bg=T["panel"], wraplength=360, justify="left").pack(anchor="w", pady=(0, 8))
        self.slider(R, "Rauschsperre", self.mic_gate, lambda v: self._apply_mic()).pack(fill="x", pady=3)
        self.lbl(R, "Schaltet das Mikro stumm, solange du nicht redest (Tastatur, Lüfter, Atmen). 0 = aus. "
                    "Langsam hochziehen, bis Hintergrundgeräusche weg sind.", 8, muted=True, bg=T["panel"],
                 wraplength=360, justify="left").pack(anchor="w", pady=(0, 8))
        self.toggle(R, "Brummfilter (tiefes Brummen & Trittschall weg)", self.mic_hpf, self._apply_mic).pack(anchor="w", pady=2)
        self.toggle(R, "Automatische Lautstärke (leise lauter, laut leiser)", self.mic_auto, self._apply_mic).pack(anchor="w", pady=2)
        self.toggle(R, "Musik leiser, wenn ich rede", self.duck, lambda: setattr(self.engine, "duck", self.duck.get())).pack(anchor="w", pady=2)
        self.btn(page, "Alles zurücksetzen", self._reset_mic, small=True).pack(anchor="w")

    def _reset_mic(self):
        self.mic_bass.set(0)
        self.mic_treble.set(0)
        self.mic_gate.set(0)
        self.mic_ns.set(True)
        self.mic_ns_amt.set(60)
        self.mic_hpf.set(True)
        self.mic_auto.set(False)
        self.vol_mic.set(100)
        self.engine.mic_gain = 1.5
        self._apply_mic()

    # ───────────── Mikrofon-Studio: Testaufnahme, Mikro-Profile, Übersteuerungs-Warnung ─────────────
    # (Schluessel im Profil, App-Variable, Werkseinstellung)
    MIC_PROFILE_KEYS = (("bass", "mic_bass", 0.0), ("treble", "mic_treble", 0.0), ("gate", "mic_gate", 0.0),
                        ("ns", "mic_ns", True), ("ns_amt", "mic_ns_amt", 60.0), ("hpf", "mic_hpf", True),
                        ("auto", "mic_auto", False), ("vol", "vol_mic", 100.0), ("duck", "duck", True),
                        ("duck_lvl", "vol_duck", 35.0))
    MIC_PROFILE_DEFAULT = "Normal"
    MIC_REC_SECONDS = 5

    def _mic_profile_collect(self):
        """Aktuelle Mikro-Einstellungen als Profil (dict)."""
        out = {}
        for key, attr, dflt in self.MIC_PROFILE_KEYS:
            v = getattr(self, attr).get()
            out[key] = bool(v) if isinstance(dflt, bool) else float(v)
        return out

    def _mic_profile_names(self):
        store = getattr(self, "mic_profiles", {})
        return [self.MIC_PROFILE_DEFAULT] + sorted((n for n in store if n != self.MIC_PROFILE_DEFAULT), key=str.lower)

    def _mic_profile_get(self, name):
        base = {k: d for k, _, d in self.MIC_PROFILE_KEYS}
        if name != self.MIC_PROFILE_DEFAULT:
            base.update(getattr(self, "mic_profiles", {}).get(name, {}))
        return base

    def _mic_profile_save(self, name, data=None):
        name = (name or "").strip()
        if not name or name == self.MIC_PROFILE_DEFAULT:
            return False
        if not hasattr(self, "mic_profiles"):
            self.mic_profiles = {}
        self.mic_profiles[name] = dict(data or self._mic_profile_collect())
        self._save_later()
        return True

    def _mic_profile_delete(self, name):
        if name == self.MIC_PROFILE_DEFAULT or name not in getattr(self, "mic_profiles", {}):
            return False
        del self.mic_profiles[name]
        self._save_later()
        return True

    def _mic_profile_load(self, name):
        """Alle Mikro-Regler auf das Profil setzen und sofort anwenden."""
        if name != self.MIC_PROFILE_DEFAULT and name not in getattr(self, "mic_profiles", {}):
            return False
        pr = self._mic_profile_get(name)
        for key, attr, dflt in self.MIC_PROFILE_KEYS:
            v = pr.get(key, dflt)
            try:
                getattr(self, attr).set(bool(v) if isinstance(dflt, bool) else float(v))
            except (TypeError, ValueError):
                getattr(self, attr).set(dflt)
        self._apply_mic()
        self.engine.mic_gain = self.vol_mic.get() / 100 * 1.5
        self.engine.duck = bool(self.duck.get())
        self.engine.duck_level = self.vol_duck.get() / 100
        self._save_later()
        return True

    def _mic_profile_info(self, pr):
        parts = [f"Lautstärke {int(pr.get('vol', 100))}%"]
        parts.append(f"Rauschfilter {int(pr.get('ns_amt', 60))}%" if pr.get("ns", True) else "Rauschfilter aus")
        if pr.get("gate", 0) > 0.5:
            parts.append(f"Sperre {int(pr['gate'])}%")
        for k, n in (("bass", "Bass"), ("treble", "Höhen")):
            if abs(pr.get(k, 0)) >= 0.5:
                parts.append(f"{n} {pr[k]:+.0f} dB")
        if pr.get("auto"):
            parts.append("Auto-Lautst.")
        return " · ".join(parts)

    def _mic_studio_card(self, page):
        T = self.T
        if not hasattr(self, "mic_rec_view"):
            self.mic_rec_view = tk.StringVar(value="after")
            self._mic_rec = None            # (roh, fertig) – nur im Speicher
            self._mic_rec_busy = False
        c = self.card(page, "🎙  Mikrofon-Studio")
        c.pack(fill="x", pady=(0, 12))
        cols = tk.Frame(c, bg=T["panel"])
        cols.pack(fill="x")
        L = tk.Frame(cols, bg=T["panel"])
        L.pack(side="left", fill="both", expand=True, padx=(0, 14))
        R = tk.Frame(cols, bg=T["panel"])
        R.pack(side="left", fill="both", expand=True)
        # Testaufnahme
        self.lbl(L, "TESTAUFNAHME – SO KLINGST DU", 8, bold=True, muted=True, bg=T["panel"]).pack(anchor="w")
        row = tk.Frame(L, bg=T["panel"])
        row.pack(fill="x", pady=(6, 6))
        self.mic_rec_btn = self.btn(row, f"⏺  {self.MIC_REC_SECONDS} Sekunden aufnehmen", self._mic_rec_start,
                                    accent=True, small=True)
        self.mic_rec_btn.pack(side="left")
        self.mic_play_btn = self.btn(row, "▶ Anhören", self._mic_rec_play, small=True, width=11)
        self.mic_play_btn.pack(side="right")
        self.seg(row, self.mic_rec_view, [("before", "Vorher"), ("after", "Nachher")],
                 cmd=self._mic_rec_view_changed).pack(side="right", padx=8)
        self.mic_wave = tk.Canvas(L, height=64, bg=T["card"], highlightthickness=0)
        self.mic_wave.pack(fill="x")
        self.mic_wave.bind("<Configure>", lambda e: self._mic_wave_draw())
        self.mic_rec_lbl = self.lbl(L, "", 8, muted=True, bg=T["panel"], wraplength=420, justify="left")
        self.mic_rec_lbl.pack(anchor="w", pady=(4, 0))
        self.lbl(L, "Vorher = direkt vom Mikro · Nachher = so hören dich die anderen. Wiedergabe nur auf deinem "
                    "Kopfhörer, nie im Voice-Chat.\nStartet nur auf Klick, bleibt auf deinem PC, wird nicht gespeichert.",
                 8, muted=True, bg=T["panel"], wraplength=420, justify="left").pack(anchor="w", pady=(2, 0))
        # Mikro-Profile
        self.lbl(R, "MIKRO-PROFILE", 8, bold=True, muted=True, bg=T["panel"]).pack(anchor="w")
        self.mic_prof_lb = tk.Listbox(R, height=5, bg=T["card"], fg=T["fg"], selectbackground=T["acc"],
                                      selectforeground=T["acc_fg"], highlightthickness=0, bd=0, activestyle="none",
                                      font=(FONT, 9), exportselection=False)
        self.mic_prof_lb.pack(fill="both", expand=True, pady=(6, 6))
        self.mic_prof_lb.bind("<Double-Button-1>", lambda e: self._mic_profile_ui_load())
        brow = tk.Frame(R, bg=T["panel"])
        brow.pack(fill="x")
        self.btn(brow, "Laden", self._mic_profile_ui_load, small=True).pack(side="left")
        self.btn(brow, "Löschen", self._mic_profile_ui_delete, small=True).pack(side="left", padx=6)
        self.btn(brow, "+ Profil aus aktuellen Einstellungen", self._mic_profile_ui_new, small=True).pack(side="right")
        self.mic_prof_lbl = self.lbl(R, "„Normal“ = Werkseinstellungen, ist immer da.", 8, muted=True, bg=T["panel"])
        self.mic_prof_lbl.pack(anchor="w", pady=(4, 0))
        self._mic_profiles_refresh()
        self._mic_rec_text()

    # Profile (Oberflaeche)
    def _mic_profiles_refresh(self, select=None):
        lb = getattr(self, "mic_prof_lb", None)
        if lb is None or not lb.winfo_exists():
            return
        names = self._mic_profile_names()
        self._mic_prof_rows = names
        lb.delete(0, "end")
        for n in names:
            lb.insert("end", f"  {n}   –   {tr(self._mic_profile_info(self._mic_profile_get(n)))}")
        if select in names:
            lb.selection_set(names.index(select))
            lb.see(names.index(select))

    def _mic_profile_selected(self):
        lb = getattr(self, "mic_prof_lb", None)
        sel = lb.curselection() if lb is not None else ()
        rows = getattr(self, "_mic_prof_rows", [])
        return rows[sel[0]] if sel and sel[0] < len(rows) else None

    def _mic_profile_msg(self, text, col=None):
        if getattr(self, "mic_prof_lbl", None) is not None and self.mic_prof_lbl.winfo_exists():
            self.mic_prof_lbl.config(text=text, fg=col or self.T["muted"])

    def _mic_profile_ui_load(self):
        n = self._mic_profile_selected()
        if not n:
            return self._mic_profile_msg("Wähle zuerst ein Profil in der Liste aus.", ORANGE)
        self._mic_profile_load(n)
        self._mic_profile_msg(f"✔ Profil „{n}“ geladen.", GREEN)

    def _mic_profile_ui_delete(self):
        n = self._mic_profile_selected()
        if not n:
            return self._mic_profile_msg("Wähle zuerst ein Profil in der Liste aus.", ORANGE)
        if n == self.MIC_PROFILE_DEFAULT:
            return self._mic_profile_msg("„Normal“ kann man nicht löschen.", ORANGE)
        if not messagebox.askyesno(APP, f"Profil „{n}“ löschen?", parent=self):
            return
        self._mic_profile_delete(n)
        self._mic_profiles_refresh()
        self._mic_profile_msg(f"Profil „{n}“ gelöscht.")

    def _mic_profile_ui_new(self):
        n = simpledialog.askstring(APP, "Name für das neue Mikro-Profil (z. B. „Nachts leise“):", parent=self)
        n = (n or "").strip()[:40]
        if not n:
            return
        if n == self.MIC_PROFILE_DEFAULT:
            return self._mic_profile_msg("„Normal“ ist schon vergeben – nimm einen anderen Namen.", ORANGE)
        if n in getattr(self, "mic_profiles", {}) and not messagebox.askyesno(
                APP, f"Profil „{n}“ gibt es schon. Überschreiben?", parent=self):
            return
        self._mic_profile_save(n)
        self._mic_profiles_refresh(select=n)
        self._mic_profile_msg(f"✔ Profil „{n}“ gespeichert.", GREEN)

    # Testaufnahme
    def _mic_rec_text(self, text=None, col=None):
        lb = getattr(self, "mic_rec_lbl", None)
        if lb is None or not lb.winfo_exists():
            return
        if text is None:
            text = ("Aufnahme fertig – wähle Vorher oder Nachher und drück „Anhören“." if self._mic_rec
                    else "Noch keine Aufnahme. Klick auf Aufnehmen und sprich ein paar Sätze.")
        lb.config(text=text, fg=col or self.T["muted"])

    def _mic_rec_start(self):
        if self._mic_rec_busy:
            return
        if not self.engine.running:
            return self._mic_rec_text("Die Verbindung ist aus – starte sie zuerst, dann klappt die Aufnahme.", ORANGE)
        self.engine.preview.stop_key("mic_test")
        self._mic_rec = None
        self._mic_rec_busy = True
        self.engine.rec_start(self.MIC_REC_SECONDS)
        self.mic_rec_btn.config(text="⏺  Nimmt auf … sprich jetzt!")
        self._mic_rec_text("🔴 Aufnahme läuft – sprich ganz normal, wie im Spiel.", RED)

    def _mic_rec_finish(self):
        raw, proc = self.engine.rec_result()
        self.engine.rec_stop()
        self._mic_rec_busy = False
        self._mic_rec = (raw.copy(), proc.copy()) if raw is not None and len(raw) else None
        self.engine.rec_raw = self.engine.rec_proc = None     # Speicher sofort freigeben
        self.engine.rec_pos = self.engine.rec_len = 0
        if self.mic_rec_btn.winfo_exists():
            self.mic_rec_btn.config(text=f"⏺  {self.MIC_REC_SECONDS} Sekunden aufnehmen")
        self._mic_rec_text()
        self._mic_wave_draw()

    def _mic_rec_data(self):
        if not self._mic_rec:
            return None
        return self._mic_rec[0 if self.mic_rec_view.get() == "before" else 1]

    def _mic_rec_view_changed(self):
        self._mic_wave_draw()
        if self.engine.preview.is_playing("mic_test"):
            self._mic_rec_play(restart=True)

    def _mic_rec_play(self, restart=False):
        pv = self.engine.preview
        if pv.is_playing("mic_test") and not restart:
            pv.stop_key("mic_test")
            return
        data = self._mic_rec_data()
        if data is None or not len(data):
            return self._mic_rec_text("Erst aufnehmen, dann anhören.", ORANGE)
        if self.mon_var.get() in ("", "(aus)") or not self.engine.running:
            return self._mic_rec_text("Kein Kopfhörer-Ausgang aktiv – wähle unter Einstellungen aus, wo du hörst.", ORANGE)
        pv.play_array(np.clip(data, -1, 1), key="mic_test")     # nur Kopfhoerer (Preview), nie ins Kabel
        self._mic_rec_text("▶ " + ("Vorher – direkt vom Mikro" if self.mic_rec_view.get() == "before"
                                   else "Nachher – so hören dich die anderen"))

    def _mic_wave_draw(self, live=None):
        cv = getattr(self, "mic_wave", None)
        if cv is None or not cv.winfo_exists():
            return
        T = self.T
        cv.delete("all")
        w, h = max(cv.winfo_width(), 10), max(cv.winfo_height(), 10)
        total = int(self.MIC_REC_SECONDS * SR)
        data = live if live is not None else self._mic_rec_data()
        if data is None:
            cv.create_text(w / 2, h / 2, text="Hier erscheint deine Aufnahme", fill=T["muted"], font=(FONT, 9))
            return
        nb = max(1, (w - 8) // 4)
        step = max(1, total // nb)
        mid = h / 2
        for i in range(nb):
            seg = data[i * step:(i + 1) * step]
            x = 4 + i * 4
            if not len(seg):
                cv.create_line(x, mid, x + 2, mid, fill=T["hover"])
                continue
            pk = float(np.max(np.abs(seg)))
            bh = max(1.0, min(1.0, np.sqrt(pk)) * (h / 2 - 4))
            col = RED if pk > 0.99 else T["acc"]
            cv.create_rectangle(x, mid - bh, x + 2, mid + bh, fill=col, width=0)

    def _mic_studio_tick(self):
        """Aus der Poll-Schleife (Haupt-Thread): Aufnahme-Fortschritt, Anhören-Knopf, Uebersteuerung."""
        mp = self.engine.mic_proc
        now = time.time()
        if getattr(self, "_mic_clip_seen", None) is None:
            self._mic_clip_seen = mp.clips
        if mp.clips != self._mic_clip_seen:
            self._mic_clip_seen = mp.clips
            self._mic_clip_until = now + 1.5
        lb = getattr(self, "mic_clip_lbl", None)
        if lb is not None and lb.winfo_exists():
            txt = "⚠ Übersteuert – Mikro leiser stellen" if now < getattr(self, "_mic_clip_until", 0) else ""
            if lb.cget("text") != txt:
                lb.config(text=txt)
        if getattr(self, "_mic_rec_busy", False):
            if self.engine.rec_on and self.engine.running:
                self._mic_tick_n = getattr(self, "_mic_tick_n", 0) + 1
                if self._mic_tick_n % 3 == 0:
                    raw, _ = self.engine.rec_result()
                    self._mic_wave_draw(live=raw)
            else:
                self._mic_rec_finish()
        pb = getattr(self, "mic_play_btn", None)
        if pb is not None and pb.winfo_exists():
            txt = "■ Stopp" if self.engine.preview.is_playing("mic_test") else "▶ Anhören"
            if pb._text != txt:
                pb.config(text=txt)

    def _restart_engine(self):
        if self.engine.running:
            self.engine.stop()
            self.toggle_engine(quiet=True)

    # ───────────── Songtext ─────────────
    def lyrics_selected(self):
        if not (0 <= self.sel < len(self.playlist)):
            messagebox.showinfo(APP, "Wähle zuerst einen Song aus (anklicken).")
            return
        path = self.playlist[self.sel]
        src = (self.checks.get(path) or {}).get("source") or path
        self._lyrics_window(src)

    def _lyrics_window(self, path):
        T = self.T
        name = os.path.splitext(os.path.basename(path))[0]
        win = tk.Toplevel(self, bg=T["bg"])
        win.title("📝 Songtext – " + name[:60])
        win.geometry("780x760")
        self.lbl(win, "📝  " + name[:70], 13, bold=True, bg=T["bg"]).pack(anchor="w", padx=16, pady=(14, 0))
        c = self.checks.get(path) or {}
        st, col = self._status_of(path)
        self.lbl(win, f"Filter: {st}  –  {c.get('why', '')}", 9, bg=T["bg"], fg=col).pack(anchor="w", padx=16, pady=(2, 0))
        self.lbl(win, "Rot = vom Filter gefunden  ·  Klick auf ein Wort = zum Zensieren an-/abwählen (gewählte Wörter "
                      "sind farbig hinterlegt)", 8, muted=True, bg=T["bg"], wraplength=740, justify="left").pack(anchor="w", padx=16, pady=(6, 6))
        box = tk.Frame(win, bg=T["panel"])
        box.pack(fill="both", expand=True, padx=16)
        txt = tk.Text(box, bg=T["panel"], fg=T["fg"], relief="flat", wrap="word", font=(FONT, 11), padx=14, pady=10,
                      cursor="hand2", highlightthickness=0, spacing1=2, spacing3=2)
        sb = ttk.Scrollbar(box, orient="vertical", command=txt.yview, style="Slim.Vertical.TScrollbar")
        txt.configure(yscrollcommand=sb.set)
        txt.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        txt.tag_configure("time", foreground=T["muted"], font=(FONT, 9))
        txt.tag_configure("bad", foreground=RED, font=(FONT, 11, "bold"))
        txt.tag_configure("pick", background=T["acc"], foreground=T["acc_fg"])
        txt.tag_configure("muted", foreground=T["muted"])
        foot = tk.Frame(win, bg=T["bg"])
        foot.pack(fill="x", padx=16, pady=12)
        info = self.lbl(foot, "", 9, muted=True, bg=T["bg"])
        info.pack(side="left")
        state = {"words": []}

        def refresh_info():
            n = sum(1 for w in state["words"] if w["sel"])
            info.config(text=f"{n} Wort/Wörter zum Zensieren ausgewählt" if state["words"] else "")

        def toggle_word(i):
            w = state["words"][i]
            w["sel"] = not w["sel"]
            (txt.tag_add if w["sel"] else txt.tag_remove)("pick", w["a"], w["b"])
            refresh_info()

        def show(lines, kind):
            """lines = [(t0, t1, text, [(text, s, e)] oder None)]"""
            txt.config(state="normal")
            txt.delete("1.0", "end")
            state["words"] = []
            if not lines:
                txt.insert("end", tr("Kein Songtext gefunden.\n\nKlick unten auf „🎤 Text per Spracherkennung“ – dann hört "
                                     "CleanVC den Song selbst ab (dauert 1–2 Minuten)."), "muted")
            for t0, t1, line, exact in lines:
                if t0 is not None:
                    txt.insert("end", f"{fmt(t0):>5}   ", "time")
                tokens = exact or [(m.group(0), None, None, m.start()) for m in re.finditer(r"\S+", line)]
                for k, tok in enumerate(tokens):
                    text = tok[0]
                    a = txt.index("end-1c")
                    txt.insert("end", text)
                    b = txt.index("end-1c")
                    i = len(state["words"])
                    if exact:
                        est, s0, e0 = tok[1], tok[1], tok[2]
                    else:
                        est = t0 + (tok[3] / max(1, len(line))) * (t1 - t0) if t0 is not None else None
                        s0 = e0 = None
                    bad = bool(BAD_RE.search(text))
                    state["words"].append(dict(text=text, est=est, l0=t0 if t0 is not None else 0,
                                               l1=t1 if t1 is not None else 0, s=s0, e=e0, sel=bad, a=a, b=b))
                    tag = f"w{i}"
                    txt.tag_add(tag, a, b)
                    if bad:
                        txt.tag_add("bad", a, b)
                        txt.tag_add("pick", a, b)
                    txt.tag_bind(tag, "<Button-1>", lambda e, i=i: toggle_word(i))
                    txt.insert("end", " ")
                txt.insert("end", "\n")
            txt.tag_raise("pick")
            txt.config(state="disabled")
            refresh_info()

        def from_asr(words):
            lines, cur = [], []
            for w in words:
                if cur and (w["s"] - cur[-1]["e"] > 0.8 or len(cur) >= 9):
                    lines.append(cur)
                    cur = []
                cur.append(w)
            if cur:
                lines.append(cur)
            return [(l[0]["s"], l[-1]["e"], " ".join(x["w"] for x in l), [(x["w"], x["s"], x["e"]) for x in l])
                    for l in lines]

        def load():
            txt.config(state="normal")
            txt.delete("1.0", "end")
            txt.insert("end", tr("Lade Songtext …"), "muted")
            txt.config(state="disabled")

            def work():
                d = get_lyrics(path)
                asr = cached_words(path)
                if d["synced"]:
                    sy = d["synced"]
                    lines = [(t, min(sy[k + 1][0] if k + 1 < len(sy) else t + 4, t + 8), ln, None)
                             for k, (t, ln) in enumerate(sy) if ln.strip()]
                    kind = "synced"
                elif asr:
                    lines, kind = from_asr(asr), "asr"
                elif d["plain"]:
                    lines = [(None, None, ln, None) for ln in d["plain"].splitlines()]
                    kind = "plain"
                else:
                    lines, kind = [], "none"
                win.after(0, lambda: show(lines, kind) if win.winfo_exists() else None)
            threading.Thread(target=work, daemon=True).start()

        def run_asr():
            info.config(text="🎤 Spracherkennung läuft … (1–2 Minuten)")

            def work():
                try:
                    words = transcribe_words(path, lambda t: win.after(0, lambda: info.config(text=t) if win.winfo_exists() else None))
                    win.after(0, lambda: show(from_asr(words), "asr") if win.winfo_exists() else None)
                except Exception as e:
                    win.after(0, lambda m=str(e): messagebox.showerror(APP, m, parent=win))
            threading.Thread(target=work, daemon=True).start()

        def apply():
            picks = [w for w in state["words"] if w["sel"]]
            if not picks:
                messagebox.showinfo(APP, "Wähle mindestens ein Wort aus (anklicken).", parent=win)
                return
            mode = self.cen_mode.get()
            snd = next((x["path"] for x in self.sounds if x["name"] == self.cen_sound.get()), None)
            if mode == "sound" and not snd:
                mode = "beep"
            freq, vol = self.cen_freq.get(), self.cen_vol.get() / 100
            info.config(text="🧼 Zensiere ausgewählte Wörter …")
            self.censoring.add(path)

            def work():
                try:
                    prog = lambda t: self.hotq.put(("status", "🧼 " + t))
                    hits = [(max(0.0, w["s"] - 0.06), w["e"] + 0.06, w["text"]) for w in picks if w["s"] is not None]
                    rest = [(w["text"], w["est"], w["l0"], w["l1"]) for w in picks if w["s"] is None]
                    missing = []
                    if rest:
                        more, missing = locate_words(path, rest, prog)
                        hits += more
                    if not hits:
                        raise RuntimeError("Die gewählten Wörter wurden im Song nicht gefunden.")
                    hits = sorted(hits)
                    out = censor_song(path, hits, mode, freq, vol, snd)
                    self.player.cache.pop(out, None)
                    self.hotq.put(("censored", (path, out, hits, "manual")))
                    if missing:
                        self.hotq.put(("status", "⚠ Nicht gefunden: " + ", ".join(missing[:5])))
                except Exception as e:
                    self.hotq.put(("censor_failed", (path, str(e))))
            threading.Thread(target=work, daemon=True).start()
            win.destroy()

        def mark(flag):
            self.checks[path] = dict(flag=flag, manual=True, why="von dir als " + ("nicht " if flag else "") + "jugendfrei markiert")
            self._save_checks()
            self._render_songs()
            win.destroy()

        self.btn(foot, "🧼 Ausgewählte zensieren", apply, accent=True).pack(side="right")
        self.btn(foot, "🎤 Text per Spracherkennung", run_asr, small=True).pack(side="right", padx=6)
        mk = tk.Frame(win, bg=T["bg"])
        mk.pack(fill="x", padx=16, pady=(0, 12))
        self.lbl(mk, "Filter falsch?", 9, muted=True, bg=T["bg"]).pack(side="left", padx=(0, 8))
        self.btn(mk, "✓ Ist jugendfrei", lambda: mark(False), small=True).pack(side="left", padx=2)
        self.btn(mk, "⚠ Ist NICHT jugendfrei", lambda: mark(True), small=True).pack(side="left", padx=2)
        load()

    # ───────────── Seite: App-Sound ─────────────
    def _page_app(self, page):
        T = self.T
        self.header(page, "App-Sound", "Spotify & Co. oder deinen Discord-Call in den Voice-Chat schicken – "
                                       "Spiel-Sounds bleiben draußen.", "🎧")
        dcc = self.card(page, "🎧  Discord-Call → Roblox  (deine DC-Freunde sind im Roblox-VC zu hören)")
        dcc.pack(fill="x", pady=(0, 12))
        rd = tk.Frame(dcc, bg=T["panel"])
        rd.pack(fill="x")
        self.dc_btn = self.btn(rd, "▶  Discord-Call weitergeben", self.toggle_dc, accent=True)
        self.dc_btn.pack(side="left")
        self.dc_state = self.lbl(rd, "aus", 9, muted=True, bg=T["panel"])
        self.dc_state.pack(side="left", padx=12)
        self.slider(dcc, "Lautstärke Discord", self.vol_dc, lambda v: setattr(self.engine, "dc_vol", v / 100),
                    maxv=200).pack(fill="x", pady=(12, 4))
        self._lc_row(dcc, self.lc_dc, "dc")
        self.lbl(dcc, "⚠ Wichtig: In Discord als Eingabegerät dein ECHTES Mikro wählen (nicht „CABLE Output“) – sonst hört "
                      "dein Freund sich selbst als Echo. Ziel oben links auf „Roblox“ lassen.", 8, bg=T["panel"], fg=ORANGE,
                 wraplength=740, justify="left").pack(anchor="w")
        c = self.card(page, "1.  App auswählen")
        c.pack(fill="x")
        row = tk.Frame(c, bg=T["panel"])
        row.pack(fill="x")
        self.app_combo = ttk.Combobox(row, textvariable=self.app_sel, state="readonly", width=50)
        self.app_combo.pack(side="left", ipady=3)
        self.btn(row, "⟳ Aktualisieren", self.refresh_apps, small=True).pack(side="left", padx=8)
        self.lbl(c, "Die App muss gerade Ton abspielen, damit sie in der Liste erscheint.", 8, muted=True,
                 bg=T["panel"]).pack(anchor="w", pady=(6, 0))
        c2 = self.card(page, "2.  Ins Mikro schicken")
        c2.pack(fill="x", pady=12)
        r2 = tk.Frame(c2, bg=T["panel"])
        r2.pack(fill="x")
        self.app_btn = self.btn(r2, "▶  App-Sound AN", self.toggle_app, accent=True)
        self.app_btn.pack(side="left")
        self.app_state = self.lbl(r2, "aus", 9, muted=True, bg=T["panel"])
        self.app_state.pack(side="left", padx=12)
        self.slider(c2, "Lautstärke", self.vol_app, lambda v: setattr(self.engine, "app_vol", v / 100)).pack(
            fill="x", pady=(12, 0))
        self._lc_row(c2, self.lc_app, "app")
        self.lbl(page, "Hinweis: Ohne Live-Zensur wird Musik aus Spotify nicht auf Schimpfwörter geprüft. Live-Zensur braucht etwas Rechenleistung und ist nicht 100 % perfekt. Die App hörst du selbst wie "
                       "gewohnt über deine Lautsprecher.", 8, muted=True, wraplength=760,
                 justify="left").pack(anchor="w", pady=6)
        self._app_ui_state()
        self._dc_ui_state()

    def refresh_apps(self):
        self.app_state.config(text="suche …")

        def work():
            apps = list_audio_apps()
            if not apps:
                core._pip("pycaw")
                apps = list_audio_apps()
            self.hotq.put(("apps", apps))
        threading.Thread(target=work, daemon=True).start()

    def toggle_app(self):
        if self.engine.app_on:
            self.engine.app_on = False
            self.appcap.stop()
            self._app_ui_state()
            return
        txt = self.app_sel.get()
        m = re.search(r"\(PID (\d+)\)", txt)
        if not m:
            messagebox.showinfo(APP, "Wähle zuerst eine App aus (auf „Aktualisieren“ klicken, während sie Ton abspielt).")
            return
        pid = int(m.group(1))
        self.app_state.config(text="starte …")

        def work():
            ok = self.appcap.start(pid)
            if not ok and "fehlt" in self.appcap.error:
                self.hotq.put(("status", "⚙ Installiere App-Sound-Modul (einmalig) …"))
                core._pip("proc-tap")
                import importlib
                importlib.invalidate_caches()
                ok = self.appcap.start(pid)
            self.hotq.put(("app_started", ok))
        threading.Thread(target=work, daemon=True).start()

    def _lc_row(self, parent, var, which):
        T = self.T
        r = tk.Frame(parent, bg=T["panel"])
        r.pack(fill="x", pady=(10, 4))
        self.switch(r, var, lambda: self._lc_apply(which)).pack(side="left")
        tx = tk.Frame(r, bg=T["panel"])
        tx.pack(side="left", padx=10)
        self.lbl(tx, "🧼 Live-Zensur", 10, bold=True, bg=T["panel"]).pack(anchor="w")
        st = self.lbl(tx, "Schimpfwörter werden live überpiept (Roblox hört alles ~5 s später, du nicht).",
                      8, muted=True, bg=T["panel"])
        st.pack(anchor="w")
        setattr(self, "lc_lbl_" + which, st)

    def _sync_lc(self):
        mode = self.cen_mode.get()
        snd = None
        if mode == "sound":
            x = next((x for x in self.sounds if x["name"] == self.cen_sound.get()), None)
            key = x["path"] if x else None
            if key and getattr(self, "_lc_snd_key", None) == key:
                snd = self._lc_snd
            elif key:
                try:
                    d, sr = sf.read(key, dtype="float32", always_2d=True)
                    d = d.mean(axis=1)
                    if sr != SR:
                        g = np.gcd(sr, SR)
                        d = core.signal.resample_poly(d, SR // g, sr // g).astype(np.float32)
                    pk = float(np.max(np.abs(d))) or 1.0
                    snd = (d / pk * 0.5).astype(np.float32)
                    self._lc_snd_key, self._lc_snd = key, snd
                except Exception:
                    snd = None
        fast = self.lc_speed.get() == "fast"
        E = self.engine
        for ring, prm in ((E.app_ring, ("base", 4.0, 0.6) if fast else ("small", 6.0, 1.5)),
                          (E.dc_ring, ("base", 4.0, 0.6) if fast else ("small", 6.0, 1.5)),
                          (E.mic_lc, ("tiny", 2.5, 0.3))):     # Mikro immer schnellste Erkennung (sonst zu spaet)
            ring.model_name, ring.win_s, ring.step_s = prm
        for ring in (self.engine.app_ring, self.engine.dc_ring, self.engine.mic_lc):
            ring.min_prob = core.min_prob(self.cen_sens.get())
            ring.sound = snd
            ring.mode = "silence" if mode == "silence" else ("sound" if snd is not None else "beep")
            if ring is self.engine.mic_lc and self.lc_mic_mode.get() == "silence":
                ring.mode = "silence"     # eigenes Wort komplett stumm (nicht hoerbar)
            ring.freq = float(self.cen_freq.get())
            ring.vol = float(self.cen_vol.get()) / 100 * 0.6
            nd = round(float(self.lc_mic_delay.get() if ring is self.engine.mic_lc else self.lc_delay.get()) * 2) / 2
            if ring.enabled and nd > ring.delay + 0.2:
                ring.filling = True        # mehr Verzoegerung -> kurz Puffer auffuellen
            ring.delay = nd

    def _lc_speed_changed(self):
        fast = self.lc_speed.get() == "fast"
        self.lc_delay.set(3 if fast else 5)
        self.lc_mic_delay.set(2.5)
        self._sync_lc()
        for ring in (self.engine.app_ring, self.engine.dc_ring, self.engine.mic_lc):
            if ring.enabled:               # mit dem anderen Modell neu starten
                ring.set_enabled(False)
                threading.Thread(target=lambda r=ring: (__import__("time").sleep(0.5), r.set_enabled(True)),
                                 daemon=True).start()
        self._save()

    def _lc_apply(self, which=None):
        self._sync_lc()
        for w, var, ring in (("app", self.lc_app, self.engine.app_ring), ("dc", self.lc_dc, self.engine.dc_ring),
                             ("mic", self.lc_mic, self.engine.mic_lc)):
            if which in (None, w) and ring.enabled != var.get():
                ring.set_enabled(var.get())
        self._save()

    def toggle_dc(self):
        if self.engine.dc_on:
            self.engine.dc_on = False
            self.dccap.stop()
            self.cfg["dc_on"] = False
            self._dc_ui_state()
            return
        self.dc_state.config(text="suche Discord …")

        def work():
            pids = core.find_discord_pids()
            if not pids:
                core._pip("pycaw")
                pids = core.find_discord_pids()
            if not pids:
                self.hotq.put(("dc_started", (False, "Discord wurde nicht gefunden – ist Discord offen und bist du im Call?")))
                return
            ok = self.dccap.start(pids)
            if not ok and "fehlt" in self.dccap.error:
                self.hotq.put(("status", "⚙ Installiere App-Sound-Modul (einmalig) …"))
                core._pip("proc-tap")
                import importlib
                importlib.invalidate_caches()
                ok = self.dccap.start(pids)
            self.hotq.put(("dc_started", (ok, self.dccap.error)))
        threading.Thread(target=work, daemon=True).start()

    def _dc_ui_state(self):
        T = self.T
        on = self.engine.dc_on
        self.dc_btn.config(text="■  Weitergeben stoppen" if on else "▶  Discord-Call weitergeben")
        self.dc_state.config(text="läuft – Roblox hört deinen Discord-Call" if on else "aus", fg=GREEN if on else T["muted"])

    def _app_ui_state(self):
        T = self.T
        on = self.engine.app_on
        self.app_btn.config(text="■  App-Sound AUS schalten" if on else "▶  App-Sound AN")
        self.app_state.config(text=f"läuft: {self.app_sel.get()}" if on else "aus", fg=GREEN if on else T["muted"])

    # ───────────── Seite: Einstellungen ─────────────
    def switch(self, parent, var, cmd=None):
        """Moderner An/Aus-Schalter."""
        T = self.T
        cv = tk.Canvas(parent, width=44, height=24, bg=parent["bg"], highlightthickness=0, cursor="hand2")

        def draw(*a):
            if not cv.winfo_exists():
                return
            cv.delete("all")
            on = bool(var.get())
            col = T["acc"] if on else T["hover"]
            cv.create_oval(1, 1, 23, 23, fill=col, outline="")
            cv.create_oval(21, 1, 43, 23, fill=col, outline="")
            cv.create_rectangle(12, 1, 32, 23, fill=col, outline="")
            x = 32 if on else 12
            cv.create_oval(x - 8, 4, x + 8, 20, fill="#ffffff", outline="")

        def click(e):
            var.set(not var.get())
            if cmd:
                cmd()
        cv.bind("<Button-1>", click)
        var.trace_add("write", draw)
        draw()
        return cv

    def setting_row(self, parent, title, desc=None, last=False):
        """Eine Zeile: links Titel + Erklaerung, rechts Platz fuer den Regler (Rueckgabe: rechter Frame)."""
        T = self.T
        row = tk.Frame(parent, bg=T["panel"])
        row.pack(fill="x")
        inner = tk.Frame(row, bg=T["panel"])
        inner.pack(fill="x", padx=18, pady=12)
        right = tk.Frame(inner, bg=T["panel"])
        right.pack(side="right")
        left = tk.Frame(inner, bg=T["panel"])
        left.pack(side="left", fill="x", expand=True, padx=(0, 20))
        self.lbl(left, title, 10, bold=True, bg=T["panel"]).pack(anchor="w")
        if desc:
            self.lbl(left, desc, 8, muted=True, bg=T["panel"], wraplength=440, justify="left").pack(anchor="w", pady=(2, 0))
        if not last:
            tk.Frame(row, bg=_mix(T["panel"], T["fg"], 0.06), height=1).pack(fill="x", padx=18)
        return right

    def section(self, parent, title):
        T = self.T
        self.lbl(parent, title.upper(), 8, bold=True, muted=True).pack(anchor="w", pady=(18, 7), padx=4)
        box = RoundBox.make(parent, T["panel"], radius=18, pad=4)
        box.pack(fill="x")
        return box

    def mini_slider(self, parent, var, cb, maxv=100, unit="%", minv=0, length=220):
        T = self.T
        f = tk.Frame(parent, bg=parent["bg"])
        fmtv = (lambda x: f"{round(x * 2) / 2:g}{unit}") if unit == " s" else (lambda x: f"{int(x)}{unit}")
        val = self.lbl(f, fmtv(var.get()), 9, muted=True, bg=parent["bg"], width=7)
        var.trace_add("write", lambda *a: val.config(text=fmtv(var.get())) if val.winfo_exists() else None)
        Slider(f, var, maxv, lambda v: cb(float(v)), T, length=length, minv=minv).pack(side="left")
        val.pack(side="left", padx=(6, 0))
        return f

    # ═════════════════════════════ Mischpult ═════════════════════════════
    MIX_DB_MIN = -48.0       # unterstes Ende der Pegelanzeige (dBFS)

    def _mixer_channels(self):
        """(Schluessel, Name, Variable, Maximum, Funktion zum Uebernehmen) – nutzt die vorhandenen Regler."""
        def music(v):
            if self._guard_on() and v > self.RBX_MAX_VOL:
                v = self.RBX_MAX_VOL
                self.after_idle(lambda: self.vol_music.set(self.RBX_MAX_VOL))
                self.status_txt.set(f"🛡 Roblox-Schutz: Musik im Roblox-Modus höchstens {self.RBX_MAX_VOL} %")
            self.player.volume = v / 100
        return [("mic", "🎙 Mikrofon", self.vol_mic, 200, lambda v: setattr(self.engine, "mic_gain", v / 100 * 1.5)),
                ("music", "🎵 Musik", self.vol_music, 200, music),
                ("sfx", "🔊 Soundboard", self.vol_sfx, 100, lambda v: setattr(self.engine.sfx, "volume", v / 100)),
                ("app", "🎧 App-Sound", self.vol_app, 100, lambda v: setattr(self.engine, "app_vol", v / 100)),
                ("dc", "💬 Discord-Call", self.vol_dc, 200, lambda v: setattr(self.engine, "dc_vol", v / 100))]

    def _mixer_fader(self, parent, var, maxv, cb, height):
        """Senkrechter Lautstaerke-Schieber (oben = laut)."""
        T = self.T
        cv = tk.Canvas(parent, width=38, height=height, bg=parent["bg"], highlightthickness=0, cursor="hand2")
        pad = 10

        def draw(*a):
            try:
                cv.delete("all")
                h = int(cv["height"])
                frac = min(1, max(0, var.get() / maxv))
                y = h - pad - (h - 2 * pad) * frac
                cv.create_line(19, pad, 19, h - pad, fill=T["card"], width=6, capstyle="round")
                cv.create_line(19, h - pad, 19, y, fill=T["acc"], width=6, capstyle="round")
                y100 = h - pad - (h - 2 * pad) * min(1, 100 / maxv)   # Markierung bei 100 %
                cv.create_line(8, y100, 13, y100, fill=T["muted"])
                cv.create_line(25, y100, 30, y100, fill=T["muted"])
                rrect(cv, 5, y - 8, 33, y + 8, 6, fill=T["fg"], outline="")
                cv.create_line(10, y, 28, y, fill=T["panel"], width=2)
            except tk.TclError:
                pass

        def put(v):
            v = min(maxv, max(0, v))
            var.set(v)
            cb(float(v))

        def at(e):
            h = int(cv["height"])
            put((1 - (e.y - pad) / max(1, h - 2 * pad)) * maxv)
        cv.bind("<Button-1>", at)
        cv.bind("<B1-Motion>", at)
        cv.bind("<Double-Button-1>", lambda e: put(100))            # Doppelklick = 100 %
        cv.bind("<MouseWheel>", lambda e: put(var.get() + (2 if e.delta > 0 else -2)))
        cv.bind("<Button-4>", lambda e: put(var.get() + 2))
        cv.bind("<Button-5>", lambda e: put(var.get() - 2))
        tid = var.trace_add("write", draw)
        cv.bind("<Destroy>", lambda e: (var.trace_remove("write", tid) if e.widget is cv else None))
        draw()
        return cv

    def _page_mixer(self, page):
        T = self.T
        self.header(page, "Mischpult", "Alle Quellen auf einen Blick: wie laut sie sind und wie viel davon ins Kabel geht.", "🎚")
        row = tk.Frame(page, bg=T["bg"])
        row.pack(fill="x")
        H = 230
        self._mix_meters, self._mix_mute_btn = {}, {}
        chans = self._mixer_channels() + [("out", "🔌 Ins Kabel", None, 0, None)]
        for i, (key, name, var, maxv, cb) in enumerate(chans):
            last = key == "out"
            card = RoundBox.make(row, _mix(T["panel"], T["acc"], 0.10) if last else T["panel"], radius=16, pad=10)
            card.shell.configure(width=120)       # schmal anfangen, Restplatz gleichmaessig verteilen
            card.pack(side="left", anchor="n", fill="x", expand=True, padx=(12 if last else 0, 0 if last else 8))
            bg = card["bg"]
            self.lbl(card, name, 9, bold=True, bg=bg, anchor="center").pack(fill="x")
            mid = tk.Frame(card, bg=bg)
            mid.pack(pady=(8, 4))
            m = tk.Canvas(mid, width=46, height=H, bg=bg, highlightthickness=0)
            m.pack(side="left")
            self._mix_meters[key] = m
            if var is not None:
                self._mixer_fader(mid, var, maxv, cb, H).pack(side="left", padx=(4, 0))
                val = self.lbl(card, f"{int(var.get())} %", 9, muted=True, bg=bg, anchor="center")
                val.pack(fill="x")
                t2 = var.trace_add("write", lambda *a, v=var, l=val: l.config(text=f"{int(v.get())} %")
                                   if l.winfo_exists() else None)
                val.bind("<Destroy>", lambda e, v=var, t=t2, l=val: (v.trace_remove("write", t) if e.widget is l else None))
                b = RButton(card, "M", lambda k=key: self._mixer_mute(k), T, small=True, width=5)
                b.pack(pady=(6, 0))
                self._mix_mute_btn[key] = b
            else:
                self._mix_db = self.lbl(card, "–∞ dB", 9, muted=True, bg=bg, anchor="center")
                self._mix_db.pack(fill="x")
                self._mix_clip_lbl = self.lbl(card, "Clipping: 0×", 9, bold=True, bg=bg, anchor="center")
                self._mix_clip_lbl.pack(fill="x", pady=(4, 0))
                self.btn(card, "zurücksetzen", self._mixer_clip_reset, small=True).pack(pady=(6, 0))
        self._mixer_paint_mutes()
        self._mix_conn = self.lbl(page, "", 9, muted=True)
        self._mix_conn.pack(anchor="w", pady=(14, 0))
        self.lbl(page, "Grün = alles gut  ·  Gelb ab −6 dB = laut  ·  Rot ab −1 dB = zu laut (wird abgeschnitten).  "
                       "„M“ = stumm fürs Kabel – du selbst hörst es weiter.  Doppelklick auf einen Schieber = 100 %.",
                 8, muted=True, wraplength=900, justify="left").pack(anchor="w", pady=(4, 0))
        self.lbl(page, "ℹ Roblox und Discord bekommen dieselbe Mischung – für getrennte Mischungen bräuchte es "
                       "ein zweites virtuelles Kabel.", 9, bg=T["bg"], fg=ORANGE, wraplength=900,
                 justify="left").pack(anchor="w", pady=(10, 0))

    def _mixer_mute(self, key):
        self.engine.mute[key] = not self.engine.mute.get(key, False)
        self._mixer_paint_mutes()

    def _mixer_paint_mutes(self):
        for k, b in getattr(self, "_mix_mute_btn", {}).items():
            try:
                on = self.engine.mute.get(k, False)
                b.kind = "danger" if on else "normal"
                b.draw()
            except tk.TclError:
                pass

    def _mixer_clip_reset(self):
        self.engine.clips = 0
        self._mixer_tick(once=True)

    def _mixer_draw_meter(self, cv, peak, dim=False):
        T = self.T
        cv.delete("all")
        H, x0, x1 = int(cv["height"]), 26, 42
        lo = self.MIX_DB_MIN
        db = 20 * np.log10(max(peak, 1e-6))

        def y(d):
            return H - 2 - (H - 4) * (min(0.0, max(lo, d)) - lo) / -lo
        cv.create_rectangle(x0, 2, x1, H - 2, fill=T["card"], width=0)
        top = y(db)
        for a, b, col in ((lo, -6.0, GREEN), (-6.0, -1.0, ORANGE), (-1.0, 0.0, RED)):
            if db > a:
                c = _mix(col, T["panel"], 0.6) if dim else col
                cv.create_rectangle(x0, max(top, y(b)), x1, y(a), fill=c, width=0)
        for d in (0, -6, -12, -24, -36):
            yy = y(d)
            cv.create_line(x0 - 4, yy, x0 - 1, yy, fill=T["muted"])
            cv.create_text(x0 - 6, yy, text=str(d), fill=T["muted"], font=(FONT, 7), anchor="e")
        return db

    def _mixer_tick(self, once=False):
        """Pegel ~15x pro Sekunde neu zeichnen – nur solange das Mischpult sichtbar ist."""
        if not once:
            self._mix_job = None
        if self.page != "mixer":
            return
        try:
            run = self.engine.running
            lv, mu = self.engine.levels, self.engine.mute
            for k, cv in self._mix_meters.items():
                if not cv.winfo_exists():
                    continue
                db = self._mixer_draw_meter(cv, lv.get(k, 0.0) if run else 0.0, dim=mu.get(k, False))
                if k == "out":
                    self._mix_db.config(text="–∞ dB" if db < -90 else f"{db:+.1f} dB".replace("-", "−"))
                    n = self.engine.clips
                    self._mix_clip_lbl.config(text=f"Clipping: {n}×", fg=RED if n else GREEN)
            self._mix_conn.config(text="" if run else "● Verbindung aus – starte die Verbindung, dann bewegen sich die Pegel.",
                                  fg=RED)
        except (tk.TclError, AttributeError):
            pass
        if not once:
            self._mix_job = self.after(66, self._mixer_tick)

    def _page_settings(self, page):
        T = self.T
        if not hasattr(self, "set_tab"):
            self.set_tab = tk.StringVar(value="conn")
        hr = self.header(page, "Einstellungen", f"CleanVC {VERSION} · alles an einem Ort", "⚙")
        self.btn(hr, "🧭 Hilfe", lambda: open_tab("diag"), small=True).pack()
        tabs = tk.Frame(page, bg=T["bg"])
        tabs.pack(fill="x", pady=(0, 4))
        holder = tk.Frame(page, bg=T["bg"])
        holder.pack(fill="both", expand=True)
        TABS = [("conn", "🔌  Verbindung"), ("sound", "🔊  Ton & Mikro"), ("music", "🎵  Musik"), ("censor", "🧼  Zensur"),
                ("extra", "✨  Extras"), ("look", "🎨  Design"), ("diag", "🩺  Diagnose"), ("update", "🔄  Updates")]
        btns = {}

        def paint():
            for k, b in btns.items():
                on = k == self.set_tab.get()
                b.kind = "accent" if on else "normal"
                b.draw()

        def open_tab(k):
            self.set_tab.set(k)
            paint()
            for w in holder.winfo_children():
                w.destroy()
            area, box = self.scroll_area(holder)
            area.pack(fill="both", expand=True)
            col = tk.Frame(box, bg=T["bg"])
            col.pack(fill="x", padx=(0, 14))
            getattr(self, "_set_" + k)(col)

        for k, txt in TABS:
            b = RButton(tabs, txt, lambda kk=k: open_tab(kk), T, small=True)
            b.pack(side="left", padx=(0, 6))
            btns[k] = b
        open_tab(self.set_tab.get())

    # --- Tab: Verbindung ---
    def _set_conn(self, col):
        T = self.T
        box = self.section(col, "Status")
        r = self.setting_row(box, "Verbindung", "Schickt Musik, Sounds und dein Mikro an das virtuelle Kabel. "
                             "In Roblox/Discord als Mikrofon „CABLE Output“ auswählen.", last=True)
        self.start_btn = self.btn(r, "■  Stoppen" if self.engine.running else "▶  Starten", self.toggle_engine, accent=True)
        self.start_btn.pack()
        box = self.section(col, "Geräte")
        for i, (txt, desc, var, vals) in enumerate([
                ("Mikrofon", "Dein echtes Mikro / Headset.", self.mic_var, [l for l, _ in self.ins]),
                ("Senden an", "Muss „CABLE Input“ sein.", self.out_var, [l for l, _ in self.outs]),
                ("Mithören", "Wo DU die Musik hörst (Kopfhörer).", self.mon_var, ["(aus)"] + [l for l, _ in self.outs])]):
            r = self.setting_row(box, txt, desc, last=i == 2)
            cb = ttk.Combobox(r, textvariable=var, values=vals, state="readonly", width=38)
            cb.pack()
            if var is self.mic_var:
                cb.bind("<<ComboboxSelected>>", self._mic_chosen)
            else:
                cb.bind("<<ComboboxSelected>>", lambda e: (self._save(), self._restart_engine() if self.engine.running else None))
        box = self.section(col, "Probleme?")
        r = self.setting_row(box, "🔌 Kabel testen", "Prüft, ob der Ton von CleanVC bei „CABLE Output“ ankommt "
                             "(das ist das Mikro für Roblox/Discord). Du hörst kurz einen Piep.")
        self.btn(r, "Testen", self.cable_test, small=True).pack()
        r = self.setting_row(box, "🔄 Geräte neu suchen", "Headset neu angesteckt? Dann hier klicken. Dein gewähltes Mikro "
                             "bleibt gespeichert und wird automatisch wieder genommen, sobald es da ist.")
        self.btn(r, "Suchen", self.rescan_devices, small=True).pack()
        r = self.setting_row(box, "Stabiler Modus", "Gegen Knacksen, Stottern und Aussetzer. Etwas mehr Verzögerung.", last=True)
        self.switch(r, self.stable, lambda: (setattr(self.engine, "stable", self.stable.get()), self._restart_engine())).pack()

    # --- Tab: Ton & Mikro ---
    def _set_sound(self, col):
        box = self.section(col, "Mikro")
        r = self.setting_row(box, "Mikro an  (F8)", "Bleibt so, wie du es zuletzt eingestellt hast – auch nach einem Neustart. F8 = an/aus.")
        self.switch(r, self.mic_on, lambda: setattr(self.engine, "mic_on", self.mic_on.get())).pack()
        r = self.setting_row(box, "Mikro-Lautstärke", "Mehr Feineinstellungen (Bass, Rauschen …) unter „Mikrofon“ links.")
        self.mini_slider(r, self.vol_mic, lambda v: setattr(self.engine, "mic_gain", v / 100 * 1.5), maxv=200).pack()
        r = self.setting_row(box, "Push-to-Talk", "Mikro ist nur an, solange du die Taste gedrückt hältst.")
        self.switch(r, self.ptt_on, lambda: (setattr(self.engine, "ptt", self.ptt_on.get()), self._save())).pack()
        r = self.setting_row(box, "Push-to-Talk-Taste", "Klicken und dann die gewünschte Taste drücken.")
        self.ptt_key_btn = self.btn(r, f"Taste: {self.ptt_key.get()}", self.set_ptt_key, small=True)
        self.ptt_key_btn.pack()
        box = self.section(col, "Wenn ich rede")
        r = self.setting_row(box, "Musik leiser machen", "Playlist, Soundboard-Musik und Spotify werden leiser, sobald du sprichst.")
        self.switch(r, self.duck, lambda: setattr(self.engine, "duck", self.duck.get())).pack()
        r = self.setting_row(box, "So leise wird sie", "Kleiner = leiser beim Reden.", last=True)
        self.mini_slider(r, self.vol_duck, lambda v: setattr(self.engine, "duck_level", v / 100)).pack()
        box = self.section(col, "Was ich selbst höre")
        r = self.setting_row(box, "Mithör-Lautstärke", "Wie laut DU die Musik auf deinen Kopfhörern hörst.")
        self.mini_slider(r, self.vol_mon, lambda v: setattr(self.engine, "mon_vol", v / 100), maxv=200).pack()
        r = self.setting_row(box, "Eigene Stimme mithören", "Du hörst dich selbst – praktisch zum Testen.", last=True)
        self.switch(r, self.mon_voice, lambda: setattr(self.engine, "mon_voice", self.mon_voice.get())).pack()
        box = self.section(col, "Klang")
        r = self.setting_row(box, "Voice-Chat-optimiert", "Mono + Filter, damit Musik im Voice-Chat klarer rüberkommt. "
                             "Für Roblox an lassen.", last=True)
        self.switch(r, self.vopt, lambda: setattr(self.player, "voice_opt", self.vopt.get())).pack()

    # --- Tab: Musik ---
    def _apply_eq(self):
        e = self.player.eq
        e.bass, e.mid, e.treble = (round(float(v.get())) for v in (self.eq_bass, self.eq_mid, self.eq_treble))
        self.player.crossfade = float(round(self.xfade.get()))

    def _set_music(self, col):
        box = self.section(col, "Equalizer (nur Musik)")
        for i, (txt, desc, var) in enumerate([("Bass", "Wummern / Tiefen", self.eq_bass),
                                              ("Mitten", "Stimmen im Song", self.eq_mid),
                                              ("Höhen", "Klarheit / Zischlaute", self.eq_treble)]):
            r = self.setting_row(box, txt, desc)
            self.mini_slider(r, var, lambda v: (self._apply_eq(), self._save()), maxv=12, unit=" dB", minv=-12).pack()
        r = self.setting_row(box, "Zurücksetzen", last=True)
        self.btn(r, "Alles auf 0", lambda: ([v.set(0) for v in (self.eq_bass, self.eq_mid, self.eq_treble)],
                                            self._apply_eq(), self._save()), small=True).pack()
        box = self.section(col, "Lautstärke")
        r = self.setting_row(box, "Lautstärke angleichen", "Alle Songs gleich laut – kein Song ist plötzlich viel lauter "
                             "oder leiser als der davor.", last=True)
        self.switch(r, self.norm, self._norm_changed).pack()
        box = self.section(col, "Übergänge")
        r = self.setting_row(box, "Crossfade", "Songs gehen weich ineinander über (0 = aus).", last=True)
        self.mini_slider(r, self.xfade, lambda v: (self._apply_eq(), self._save()), maxv=8, unit=" s").pack()
        box = self.section(col, "Zufallswiedergabe")
        r = self.setting_row(box, "🧠 Smart Queue", "Bei ⇄ Zufall: keine Wiederholung der letzten 20 Songs und nicht "
                             "zweimal derselbe Künstler hintereinander. Gesperrte Songs werden übersprungen.", last=True)
        self.switch(r, self.smart_queue, self._save).pack()
        box = self.section(col, "Songtext")
        r = self.setting_row(box, "🎤 Karaoke-Fenster", "Zeigt den Songtext passend zur Musik (kleines Fenster, "
                             "bleibt im Vordergrund).", last=True)
        self.btn(r, "Öffnen", self.karaoke_window, accent=True, small=True).pack()
        self._stats_section(col)

    def _dc_status_changed(self):
        self._save()
        if self.dc_status.get() and not self.dc_appid.get().strip():
            messagebox.showinfo(APP, "Für den Discord-Status brauchst du einmal eine App-ID:\n\n"
                                     "1. discord.com/developers/applications öffnen\n"
                                     "2. „New Application“ → Name: CleanVC\n"
                                     "3. Die „Application ID“ kopieren und hier einfügen.")
        self._presence_tick()
        self.after(3000, self._dc_status_info)

    def _dc_status_info(self):
        lb = getattr(self, "dc_status_lbl", None)
        if lb is None or not lb.winfo_exists():
            return
        ds = getattr(self, "_presence", None)
        if not self.dc_status.get():
            lb.config(text="")
        elif ds and ds.rpc:
            lb.config(text="✅ Verbunden – schau in dein Discord-Profil", fg=GREEN)
        elif ds and ds.error:
            lb.config(text="⚠ " + ds.error + " (ist Discord offen? App-ID richtig?)", fg=ORANGE)
        else:
            lb.config(text="Verbinde … (dauert bis zu 15 Sekunden)", fg=self.T["muted"])
            self.after(4000, self._dc_status_info)

    def _norm_changed(self):
        core.Player.normalize = self.norm.get()
        self.player.cache.clear()        # neu laden, damit es sofort wirkt
        self._save()
        self.status_txt.set("Lautstärke angleichen: " + ("an" if self.norm.get() else "aus") + " (ab dem nächsten Song)")

    def _stats_section(self, col):
        T = self.T
        box = self.section(col, "📊 Statistiken")
        st = {p: v for p, v in self.stats.items() if os.path.exists(p)}
        total = sum(v.get("secs", 0) for v in st.values())
        plays = sum(v.get("plays", 0) for v in st.values())
        h, m = int(total // 3600), int(total % 3600 // 60)
        r = self.setting_row(box, f"{h} Std. {m} Min. Musik gehört", f"{plays}× Songs abgespielt · {len(st)} verschiedene Songs")
        self.btn(r, "Zurücksetzen", self._reset_stats, small=True).pack()
        top = sorted(st.items(), key=lambda kv: (kv[1].get("plays", 0), kv[1].get("secs", 0)), reverse=True)[:10]
        if not top:
            self.lbl(box, "Noch keine Daten – hör ein bisschen Musik 🎵", 9, muted=True, bg=T["panel"]).pack(anchor="w", padx=18, pady=(0, 14))
            return
        lst = tk.Frame(box, bg=T["panel"])
        lst.pack(fill="x", padx=18, pady=(4, 14))
        for n, (p, v) in enumerate(top, 1):
            row = tk.Frame(lst, bg=T["panel"])
            row.pack(fill="x", pady=3)
            self.lbl(row, f"{n}.", 10, bold=True, muted=True, bg=T["panel"], width=3).pack(side="left")
            nm = os.path.splitext(os.path.basename(p))[0]
            img = self.cover_img(p, 32, nm)
            if img:
                cl = tk.Label(row, image=img, bg=T["panel"])
                cl.image = img
                cl.pack(side="left", padx=(0, 10))
            self.lbl(row, nm[:55], 9, bold=True, bg=T["panel"]).pack(side="left")
            mins = int(v.get("secs", 0) // 60)
            self.lbl(row, f"{v.get('plays', 0)}×  ·  {mins} Min.", 9, muted=True, bg=T["panel"]).pack(side="right")

    def _reset_stats(self):
        if messagebox.askyesno(APP, "Alle Statistiken löschen?"):
            self.stats = {}
            self._save()
            self._rebuild_keep("music")

    # ═════════════════════════════ 📊 Statistik-Seite ═════════════════════════════
    # Zaehlen + Auswerten steckt in stats.py (reine Funktionen); hier nur Anbindung und Anzeige.
    ST_WD = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")

    def _st_enabled(self):
        """Statistik zaehlen? Nur mit Statistik-Modul und wenn „Statistik sammeln“ an ist."""
        d = getattr(self, "st_data", None)
        return cvstats is not None and bool(d) and bool(d.get("on", True))

    def _st_init(self):
        self.st_period = tk.StringVar(value="7")
        self._st_last_t = self._st_saved = time.time()
        if cvstats is None:             # Modul fehlt -> Statistik still ueberspringen
            _log.warning("stats.py fehlt – Statistik ist aus")
            self.st_data = {"on": False}
            self._st_dirty = False
            self.st_on = tk.BooleanVar(value=False)
            return
        self.st_data = cvstats.load()
        self._st_dirty = cvstats.migrate_cfg(self.st_data, getattr(self, "stats", {}))   # alte Top-10 uebernehmen
        self.st_on = tk.BooleanVar(value=self.st_data.get("on", True))
        if self.st_data.get("on", True):
            cvstats.add_session(self.st_data)
            self._st_dirty = True

    def _st_tick(self):
        """Aus der Poll-Schleife: nur alle 5 s rechnen, alle 60 s speichern."""
        now = time.time()
        if now - self._st_last_t < 5:
            return
        dt = min(now - self._st_last_t, 10)       # nach Standby o. Ae. keine riesigen Spruenge
        self._st_last_t = now
        if self._st_enabled():
            if self.player.playing and 0 <= self.current < len(self.playlist):
                cvstats.add_time(self.st_data, dt)
                self._st_dirty = True
            if self.game and self.game.get("game"):
                cvstats.add_game(self.st_data, self.game["game"], dt)
                self._st_dirty = True
        if self._st_dirty and now - self._st_saved >= 60:
            self._st_flush()

    def _st_count(self, kind, value):
        d = getattr(self, "st_data", None)
        if not self._st_enabled():
            return
        try:
            if kind == "play":
                cvstats.add_play(d, value)
            elif kind == "sound":
                cvstats.add_sound(d, value)
            elif kind == "censor":
                cvstats.add_censor(d, cvstats.censor_category(value, core.BAD_RE, core._RBX_RE))
            self._st_dirty = True
        except Exception:
            _log.debug("Statistik: Zaehlen fehlgeschlagen", exc_info=True)

    def _st_flush(self):
        self._st_saved = time.time()
        if cvstats is None:
            return
        if getattr(self, "_st_dirty", False) and hasattr(self, "st_data"):
            self._st_dirty = False
            if not cvstats.save(self.st_data):
                _log.warning("Statistik nicht gespeichert")

    def _st_toggle(self):
        if cvstats is None:
            self.st_on.set(False)
            return
        self.st_data["on"] = bool(self.st_on.get())
        self._st_dirty = True
        self._st_flush()
        self.status_txt.set("📊 Statistik sammeln: " + ("an" if self.st_on.get() else "aus"))
        self._st_render()

    def _st_clear(self):
        if cvstats is None:
            return
        if not messagebox.askyesno(APP, "Die ganze Statistik löschen?\n\nWiedergabezeit, Top-Songs, Soundboard, "
                                        "Zensur und Spiele werden auf null gesetzt. Das kann man nicht rückgängig machen."):
            return
        cvstats.clear(self.st_data)
        self.stats = {}                 # auch die alte Top-10 in den Einstellungen
        self._st_dirty = True
        self._st_flush()
        self._save()
        self.status_txt.set("📊 Statistik gelöscht")
        self._st_render()

    def _page_stats(self, page):
        T = self.T
        right = self.header(page, "Statistik", "Was du so hörst und benutzt – nur auf deinem PC gespeichert.", "📊")
        self.seg(right, self.st_period, [("7", "7 Tage"), ("30", "30 Tage"), ("all", "Alles")],
                 cmd=self._st_render, bg=T["bg"]).pack()
        area, inner = self.scroll_area(page)
        area.pack(fill="both", expand=True)
        self._st_inner = inner
        self._st_render()

    def _st_card(self, g, title, r, c, cs=1):
        return self._dash_card(g, title, r, c, cs)

    def _st_render(self):
        inner = getattr(self, "_st_inner", None)
        if inner is None or not inner.winfo_exists():
            return
        T = self.T
        P = T["panel"]
        for w in inner.winfo_children():
            w.destroy()
        if cvstats is None:
            self.lbl(inner, "📊 Statistik-Modul fehlt – Update nochmal laden (Einstellungen → Update).", 10,
                     muted=True).pack(anchor="w", pady=12, padx=4)
            return
        per = self.st_period.get()
        s = cvstats.summary(self.st_data, per)
        g = tk.Frame(inner, bg=T["bg"])
        g.pack(fill="x", padx=(0, 12))
        for c in range(3):
            g.columnconfigure(c, weight=1, uniform="st")
        # kleine Kennzahlen
        kp = tk.Frame(g, bg=T["bg"])
        kp.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 6))
        hours = s["secs"] / 3600
        ndays = len(s["per_day"]) if per != "all" else max(1, sum(1 for _, v in s["per_day"] if v > 0))
        avg = s["secs"] / max(1, ndays)
        nums = [(f"{hours:.1f}".replace(".", ",") + " Std.", "Musik gesamt"),
                ((f"{avg / 3600:.1f}".replace(".", ",") + " Std.") if avg >= 3600 else f"{int(avg // 60)} Min.",
                 "Ø pro Tag" if per != "all" else "Ø pro Musik-Tag"),
                (str(s["plays"]), "Songs gespielt"),
                (str(s["sessions"]), "App-Starts"),
                (str(s["sound_uses"]), "Sounds gespielt")]
        for i, (val, txt) in enumerate(nums):
            kp.columnconfigure(i, weight=1, uniform="kpi")
            b = RoundBox.make(kp, P, radius=16, pad=14)
            b.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 5, 0 if i == len(nums) - 1 else 5))
            self.lbl(b, val, 15, bold=True, bg=P).pack(anchor="w")
            self.lbl(b, txt, 8, muted=True, bg=P).pack(anchor="w", pady=(2, 0))
        # Wiedergabezeit pro Tag
        title = {"7": "Wiedergabezeit – letzte 7 Tage", "30": "Wiedergabezeit – letzte 30 Tage"}.get(
            per, "Wiedergabezeit pro Tag")
        box = self._st_card(g, title, 1, 0, 3)
        cv = tk.Canvas(box, height=164, bg=P, highlightthickness=0)
        cv.pack(fill="x")
        cv.bind("<Configure>", lambda e, d=s["per_day"]: self._st_draw_bars(cv, d))
        if per == "all" and self.st_data["old"]["secs"] > 0:
            self.lbl(box, "Ältere Tage sind zusammengefasst und zählen nur noch in den Summen.", 8, muted=True,
                     bg=P).pack(anchor="w", pady=(6, 0))
        # Top-Listen
        empty = "Noch keine Daten in diesem Zeitraum."
        box = self._st_card(g, "Top 5 Songs", 2, 0)
        self._st_list(box, s["songs"], lambda n: f"{int(n)}×", empty + " Hör ein bisschen Musik 🎵")
        box = self._st_card(g, "Top 5 Künstler", 2, 1)
        self._st_list(box, s["artists"], lambda n: f"{int(n)}×",
                      "Noch keine Künstler. Tipp: Dateien wie „Künstler - Titel“ benennen.")
        box = self._st_card(g, "Soundboard Top 5", 2, 2)
        self._st_list(box, s["sounds"], lambda n: f"{int(n)}×", "Noch kein Sound abgespielt.")
        box = self._st_card(g, "Zensur pro Kategorie", 3, 0)
        self._st_list(box, s["censor"], lambda n: f"{int(n)}×", "Noch nichts gepiept 🧼", rank=False)
        box = self._st_card(g, "Spiele", 3, 1)
        self._st_list(box, s["games"], cvstats.fmt_dur, "Noch kein Spiel erkannt.", rank=False)
        # Datenschutz
        box = self._st_card(g, "Datenschutz", 3, 2)
        rr = tk.Frame(box, bg=P)
        rr.pack(fill="x")
        self.lbl(rr, "Statistik sammeln", 10, bold=True, bg=P).pack(side="left")
        self.switch(rr, self.st_on, self._st_toggle).pack(side="right")
        self.lbl(box, "🔒 Bleibt nur auf deinem PC. Nichts wird ins Internet geschickt.", 8, muted=True, bg=P,
                 wraplength=230, justify="left").pack(anchor="w", pady=(8, 0))
        if not self.st_on.get():
            self.lbl(box, "Sammeln ist aus – es wird gerade nichts gezählt.", 8, bg=P, fg="#f5a524",
                     wraplength=230, justify="left").pack(anchor="w", pady=(4, 0))
        self.btn(box, "🗑  Statistik löschen", self._st_clear, small=True).pack(anchor="w", pady=(10, 0))
        box.bind("<Configure>", lambda e, b=box: [w.config(wraplength=max(140, e.width - 10))
                                                   for w in b.winfo_children() if isinstance(w, tk.Label)], add="+")

    def _st_list(self, box, items, fmt, empty, rank=True):
        T = self.T
        P = T["panel"]
        if not items:
            self.lbl(box, empty, 9, muted=True, bg=P, wraplength=230, justify="left").pack(anchor="w")
            return
        mx = max(n for _, n in items) or 1
        for i, (name, n) in enumerate(items, 1):
            row = tk.Frame(box, bg=P)
            row.pack(fill="x", pady=(0, 6))
            top = tk.Frame(row, bg=P)
            top.pack(fill="x")
            if rank:
                self.lbl(top, f"{i}.", 9, bold=True, muted=True, bg=P, width=2).pack(side="left")
            self.lbl(top, fmt(n), 9, muted=True, bg=P).pack(side="right")
            nm = self.lbl(top, name if len(name) <= 34 else name[:33] + "…", 9, bold=True, bg=P)
            nm.pack(side="left", fill="x", expand=True)
            bar = tk.Canvas(row, height=4, bg=_mix(P, T["fg"], 0.07), highlightthickness=0)
            bar.pack(fill="x", pady=(3, 0))
            bar.bind("<Configure>", lambda e, c=bar, f=n / mx: (c.delete("all"), c.create_rectangle(
                0, 0, max(3, int(e.width * f)), 4, fill=T["acc"], outline="")))

    def _st_draw_bars(self, cv, per_day):
        try:
            if not cv.winfo_exists():
                return
            T = self.T
            cv.delete("all")
            w, h = cv.winfo_width(), int(cv["height"])
            n = max(1, len(per_day))
            top, bot, left = 32, 20, 4
            mx = max([v for _, v in per_day] + [1])
            if not any(v for _, v in per_day):
                cv.create_text(w / 2, h / 2 - 6, text="Noch keine Wiedergabezeit in diesem Zeitraum.",
                               fill=T["muted"], font=(FONT, 9))
            unit_h = mx >= 7200
            lab = (f"{mx / 3600:.1f}".replace(".", ",") + " Std.") if unit_h else f"{int(mx // 60)} Min."
            if any(v for _, v in per_day):
                cv.create_text(left, 2, text="max. " + lab, anchor="nw", fill=T["muted"], font=(FONT, 7))
            cv.create_line(left, h - bot, w - 2, h - bot, fill=_mix(T["panel"], T["fg"], 0.1))
            slot = (w - left - 2) / n
            bw = max(2, min(46, slot * 0.7))
            step = 1 if n <= 10 else (5 if n <= 40 else 10)
            for i, (day, v) in enumerate(per_day):
                x = left + slot * i + slot / 2
                bh = (h - top - bot) * (v / mx)
                if v > 0:
                    rrect(cv, x - bw / 2, h - bot - max(bh, 3), x + bw / 2, h - bot, min(6, bw / 2),
                          fill=T["acc"], outline="")
                    if n <= 10:
                        cv.create_text(x, h - bot - max(bh, 3) - 3, text=cvstats.fmt_dur(v).replace(" Min.", " m")
                                       .replace(" Std.", " h"), anchor="s", fill=T["fg"], font=(FONT, 7))
                if i % step == 0 or i == n - 1:
                    try:
                        tm = time.strptime(day, "%Y-%m-%d")
                        txt = (tr(self.ST_WD[tm.tm_wday]) + f" {tm.tm_mday}.") if n <= 10 else f"{tm.tm_mday}.{tm.tm_mon}."
                    except ValueError:
                        txt = day
                    cv.create_text(x, h - bot + 4, text=txt, anchor="n", fill=T["muted"], font=(FONT, 7))
        except tk.TclError:
            pass

    # --- Tab: Zensur ---
    # ── Zensur-Verlauf (nur auf diesem PC, Woerter werden maskiert gespeichert) ──
    CEN_LOG = os.path.join(os.path.expanduser("~"), ".cleanvc_zensur.json")

    def _load_cen_log(self):
        try:
            with open(self.CEN_LOG, encoding="utf-8") as f:
                d = json.load(f)
            return d[-300:] if isinstance(d, list) else []
        except Exception:
            return []

    def _add_cen_log(self, src, word, sure=True):
        # "raw" (das echte Wort) bleibt nur im Speicher – fuer den Fehlalarm-Knopf; in der Datei steht es maskiert
        self.cen_log.append(dict(t=time.strftime("%d.%m. %H:%M"), src=src, w=core.censor(word), sure=bool(sure),
                                 raw=str(word or "")))
        self._st_count("censor", word)
        del self.cen_log[:-300]
        if getattr(self, "_cl_job", None):
            self.after_cancel(self._cl_job)
        self._cl_job = self.after(1500, self._save_cen_log)
        self._render_cen_log()

    def _save_cen_log(self):
        self._cl_job = None
        try:
            with open(self.CEN_LOG, "w", encoding="utf-8") as f:
                json.dump(self._cen_log_for_file(), f, ensure_ascii=False)
        except Exception:
            _log.warning("Zensur-Verlauf nicht gespeichert", exc_info=True)

    def _cen_log_for_file(self):
        """Verlauf fuer die Datei: ohne die echten (unmaskierten) Woerter."""
        return [{k: v for k, v in e.items() if k != "raw"} for e in self.cen_log if isinstance(e, dict)]

    def cen_false_alarm(self, entry, ask=True):
        """„Fehlalarm“: das echte Wort kommt auf die Ausnahmeliste und wird nie wieder gepiept.
        Vorher Rueckfrage (sonst hebt ein versehentlicher Klick die Zensur eines echten Schimpfworts auf)."""
        raw = entry.get("raw") if isinstance(entry, dict) else None
        if not raw:
            return False
        k = core.word_key(raw)
        if not k:
            return False
        masked = core.censor(k)
        if ask and not messagebox.askyesno(
                APP, f"„{masked}“ wirklich nie mehr piepen?\n\nDas Wort kommt auf die Ausnahmeliste und wird "
                     "danach weder live noch in Songs zensiert.\nRückgängig: Zensur-Tab → Smart Censor → „✅ Ausnahmen“ → "
                     "Wort auswählen → －.",
                parent=self if isinstance(self, tk.Misc) else None):
            return False
        allow, k = core.add_allow_word(raw)
        if not k:
            return False
        core.set_word_lists(core.CUSTOM_WORDS, allow)
        for e in self.cen_log:            # alle Eintraege mit demselben Wort markieren
            if isinstance(e, dict) and e.get("raw") and core.word_key(e["raw"]) == k:
                e["fa"] = True
        self._save()
        self._render_cen_log()
        self._render_word_lists()
        self.status_txt.set(f"✓ „{masked}“ wird nicht mehr gepiept – rückgängig im Zensur-Tab unter „✅ Ausnahmen“ "
                            "(Wort auswählen → －)")
        return True

    def clear_cen_log(self):
        self.cen_log = []
        self._save_cen_log()
        self._render_cen_log()

    def _render_cen_log(self):
        box = getattr(self, "cen_log_box", None)
        if box is None or not box.winfo_exists():
            return
        T = self.T
        for w in box.winfo_children():
            w.destroy()
        if not self.cen_log:
            self.lbl(box, "Noch nichts gepiept.", 9, muted=True, bg=T["panel"]).pack(anchor="w", pady=6)
            return
        for e in reversed(self.cen_log[-8:]):
            row = tk.Frame(box, bg=T["panel"])
            row.pack(fill="x", pady=2)
            self.lbl(row, e["t"], 8, muted=True, bg=T["panel"], width=13, anchor="w").pack(side="left")
            self.lbl(row, e["src"][:28], 9, bg=T["panel"], width=24, anchor="w").pack(side="left")
            self.lbl(row, f"„{e['w']}“", 9, bg=T["panel"], anchor="w").pack(side="left", padx=(0, 10))
            if not e.get("sure", True):
                self.lbl(row, "unsicher", 8, bg=T["panel"], fg="#f5a524").pack(side="left")
            if e.get("fa"):
                self.lbl(row, "✓ Ausnahme", 8, bg=T["panel"], fg="#1ed760").pack(side="right", padx=(0, 6))
            elif e.get("raw"):
                self.btn(row, "Fehlalarm", lambda e=e: self.cen_false_alarm(e), small=True).pack(side="right")

    # ── 🧠 Smart Censor: Empfindlichkeit, eigene Woerter, Ausnahmen ──
    SENS_TEXT = {"locker": "Nur Wörter, bei denen sich die Erkennung sicher ist (weniger Fehlalarme).",
                 "normal": "Wie bisher.",
                 "streng": "Piept auch verfremdete Schreibweisen wie „fuk“, „sh1t“, „f*ck“ oder „Wixxer“."}

    def _apply_sens(self):
        lvl = core.set_sensitivity(self.cen_sens.get())
        for ring in (self.engine.app_ring, self.engine.dc_ring, self.engine.mic_lc):
            ring.min_prob = core.min_prob(lvl)

    def _sens_changed(self):
        self._apply_sens()
        self._save()
        self.status_txt.set("🧼 Empfindlichkeit: " + self.cen_sens.get().capitalize() + " – "
                            + self.SENS_TEXT.get(self.cen_sens.get(), ""))

    def word_list_change(self, kind, add=None, remove=None):
        """Eigene Woerter (kind="custom") bzw. Ausnahmen ("allow") aendern. Rueckgabe: neue Liste."""
        cur = list(core.CUSTOM_WORDS if kind == "custom" else core.ALLOW_WORDS)
        if add:
            cur += core.clean_word_list(add)
        if remove:
            rk = {core.word_key(x) for x in (remove if isinstance(remove, (list, tuple)) else [remove])}
            cur = [x for x in cur if core.word_key(x) not in rk]
        if kind == "custom":
            res = core.set_word_lists(cur, core.ALLOW_WORDS)
            new = res[0]
        else:
            res = core.set_word_lists(core.CUSTOM_WORDS, cur)
            new = res[1]
        self._save()
        self._render_word_lists()
        bad = list(getattr(res, "rejected", ()) or ())
        if bad:
            self.status_txt.set("⚠ Nicht übernommen (zu kurz/ungültig – mind. 3 Buchstaben): "
                                + ", ".join(f"„{b}“" for b in bad[:5]) + (" …" if len(bad) > 5 else ""))
        return new

    def _render_word_lists(self):
        for kind, words in (("custom", core.CUSTOM_WORDS), ("allow", core.ALLOW_WORDS)):
            lb = getattr(self, "wl_box_" + kind, None)
            if lb is None or not lb.winfo_exists():
                continue
            lb.delete(0, "end")
            for w in words:
                lb.insert("end", w)
            cnt = getattr(self, "wl_cnt_" + kind, None)
            if cnt is not None and cnt.winfo_exists():
                cnt.config(text=f"{len(words)} Einträge" if words else "noch leer")

    def _word_list_editor(self, box, kind, title, desc, hint, last=False):
        T = self.T
        r = self.setting_row(box, title, desc, last=last)
        wrap = tk.Frame(r, bg=T["panel"])
        wrap.pack()
        top = tk.Frame(wrap, bg=T["panel"])
        top.pack(fill="x")
        var = tk.StringVar()
        ent = tk.Entry(top, textvariable=var, bg=T["card"], fg=T["fg"], insertbackground=T["fg"], relief="flat",
                       font=(FONT, 10), width=22, highlightthickness=1, highlightbackground=T["card"],
                       highlightcolor=T["acc"])
        ent.pack(side="left", ipady=4, padx=(0, 6))
        ph = [True]

        def placeholder(on):
            if on and not var.get():
                ent.config(fg=T["muted"])
                var.set(tr(hint))
                ph[0] = True
            elif not on and ph[0]:
                var.set("")
                ent.config(fg=T["fg"])
                ph[0] = False
        placeholder(True)
        ent.bind("<FocusIn>", lambda e: placeholder(False))
        ent.bind("<FocusOut>", lambda e: placeholder(True))

        def add(*a):
            txt = "" if ph[0] else var.get().strip()
            if txt:
                self.word_list_change(kind, add=txt)
                var.set("")
        ent.bind("<Return>", add)
        self.btn(top, "＋", add, small=True).pack(side="left")
        mid = tk.Frame(wrap, bg=T["panel"])
        mid.pack(fill="x", pady=(6, 0))
        lbf = tk.Frame(mid, bg=T["card"])
        lbf.pack(side="left")
        lb = tk.Listbox(lbf, height=4, width=29, bg=T["card"], fg=T["fg"], selectbackground=T["acc"],
                        selectforeground=T["acc_fg"], relief="flat", highlightthickness=0, bd=0,
                        font=(FONT, 9), activestyle="none", selectmode="extended")
        lb.pack(padx=6, pady=4)
        side = tk.Frame(mid, bg=T["panel"])
        side.pack(side="left", anchor="n", padx=(6, 0))
        self.btn(side, "－", lambda: self.word_list_change(kind, remove=[lb.get(i) for i in lb.curselection()]),
                 small=True).pack(anchor="w")
        cnt = self.lbl(side, "", 8, muted=True, bg=T["panel"])
        cnt.pack(anchor="w", pady=(6, 0))
        setattr(self, "wl_box_" + kind, lb)
        setattr(self, "wl_cnt_" + kind, cnt)

    def _smart_censor_ui(self, col):
        T = self.T
        box = self.section(col, "🧠 Smart Censor")
        r = self.setting_row(box, "Empfindlichkeit", "😌 Locker = nur Wörter, bei denen sich die Erkennung sicher ist "
                             "(weniger Fehlalarme) · 👍 Normal = wie bisher · 🔒 Streng = auch absichtlich falsch "
                             "geschriebene Schimpfwörter wie „fuk“, „sh1t“ oder „f*ck“.")
        self.seg(r, self.cen_sens, [("locker", "😌 Locker"), ("normal", "👍 Normal"), ("streng", "🔒 Streng")],
                 cmd=self._sens_changed).pack()
        self._word_list_editor(box, "custom", "➕ Eigene Wörter",
                               "Wird zusätzlich IMMER gepiept – auch Sätze aus mehreren Wörtern "
                               "(z. B. ein Spitzname, den du nicht hören willst). Mit Enter oder ＋ hinzufügen.",
                               "Wort oder Satz …")
        self._word_list_editor(box, "allow", "✅ Ausnahmen",
                               "Wird NIE gepiept, z. B. „geil“ oder „Discord“. Ausnahmen gewinnen immer. "
                               "Tipp: Im Verlauf oben auf „Fehlalarm“ klicken.", "z. B. geil", last=True)
        self._render_word_lists()

    def _set_censor(self, col):
        T = self.T
        box = self.section(col, "Zensur-Verlauf")
        self.lbl(box, "Was CleanVC zuletzt gepiept hat – Songs, Mikro, Spotify und Discord. Bleibt nur auf deinem PC. "
                      "„unsicher“ = die Spracherkennung war sich nicht sicher. Wurde ein harmloses Wort gepiept? "
                      "Auf „Fehlalarm“ klicken – dann wird es nie wieder gepiept.", 8,
                 muted=True, bg=T["panel"], wraplength=640, justify="left").pack(anchor="w", pady=(4, 6))
        self.cen_log_box = tk.Frame(box, bg=T["panel"])
        self.cen_log_box.pack(fill="x")
        self._render_cen_log()
        self.btn(box, "Verlauf leeren", self.clear_cen_log, small=True).pack(anchor="w", pady=(8, 4))
        self._smart_censor_ui(col)
        box = self.section(col, "Allgemein")
        r = self.setting_row(box, "Automatisch zensieren", "Songs mit Schimpfwörtern werden sofort zensiert "
                             "(eine saubere Kopie erscheint unter dem Original).")
        self.switch(r, self.auto_censor, self._auto_changed).pack()
        r = self.setting_row(box, "🛡 Roblox-Regeln einhalten", "Piept zusätzlich alles, wofür man im Roblox-Voice-Chat "
                             "gesperrt werden kann: Beleidigungen, Drohungen, Sexuelles, Drogen, Dating-Anmache, "
                             "persönliche Infos (Nummer, Adresse, Wohnort) und andere Apps (Snapchat, Discord …). "
                             "Gilt für Songs, Spotify/Discord und dein Mikro.")
        self.switch(r, self.rbx_rules, self._rbx_changed).pack()
        r = self.setting_row(box, "🚨 Roblox-Schutz (gegen VC-Sperren)", "Roblox wertet Musik im Voice-Chat als Störung – "
                             "besonders laute. Im Roblox-Modus: kein Boost/Mega, Musik höchstens "
                             f"{self.RBX_MAX_VOL} % und vor dem ersten Song eine Warnung. Für Musik lieber Discord nehmen.")
        self.switch(r, self.rbx_guard, lambda: (self._apply_guard(), self._save())).pack()
        r = self.setting_row(box, "✅ Beim Laden die Clean-Version suchen", "Aus (empfohlen): CleanVC lädt die Original-Version "
                             "in guter Qualität und zensiert sie selbst. An: CleanVC sucht zuerst die Clean-/Radio-Version "
                             "(die ist oft gekürzt oder schlechter).")
        self.switch(r, self.yt_clean, lambda: (setattr(core, "YT_CLEAN", self.yt_clean.get()), self._save())).pack()
        r = self.setting_row(box, "Ersetzen durch", "Was statt dem Schimpfwort zu hören ist.", last=True)
        self.seg(r, self.cen_mode, [("beep", "Piepton"), ("sound", "Eigener Sound"), ("silence", "Stille")]).pack()
        box = self.section(col, "Live-Zensur (Spotify, Discord & dein Mikro)")
        r = self.setting_row(box, "Geschwindigkeit", "⚡ Schnell = kleinere Erkennung, wenig Verzögerung (Spotify ~3 s, Mikro ~1,5 s). "
                             "🎯 Genau = erkennt mehr, aber mehr Verzögerung (~5 s / ~2 s).")
        self.seg(r, self.lc_speed, [("fast", "⚡ Schnell"), ("normal", "🎯 Genau")], cmd=self._lc_speed_changed).pack()
        r = self.setting_row(box, "Spotify / App-Sound live zensieren",
                             "Schimpfwörter im App-Sound werden überpiept, bevor sie bei Roblox ankommen.")
        self.switch(r, self.lc_app, lambda: self._lc_apply("app")).pack()
        r = self.setting_row(box, "Discord-Call live zensieren",
                             "Auch Musik/Stimmen aus deinem Discord-Call. Für normale Gespräche lieber aus (Verzögerung).")
        self.switch(r, self.lc_dc, lambda: self._lc_apply("dc")).pack()
        r = self.setting_row(box, "Verzögerung Spotify/Discord", "So viel später hört Roblox den Ton. Weniger = schneller, "
                             "aber mehr Wörter können durchrutschen.")
        self.mini_slider(r, self.lc_delay, lambda v: (self._sync_lc(), self._save()), maxv=8, unit=" s", minv=2).pack()
        r = self.setting_row(box, "🎙 Mein Mikro live zensieren",
                             "Wenn DU ein Schimpfwort sagst, hören die anderen den Piepton. Deine Stimme kommt dafür "
                             "kurz später an (siehe Verzögerung Mikro).")
        self.switch(r, self.lc_mic, lambda: self._lc_apply("mic")).pack()
        self.lc_lbl_mic = self.lbl(box, "", 8, bg=self.T["panel"])
        self.lc_lbl_mic.pack(anchor="w", padx=18)
        r = self.setting_row(box, "Mein Wort ersetzen durch", "Stille = das Wort wird einfach rausgeschnitten, "
                             "keiner hört es. Piepton = wie oben eingestellt.")
        self.seg(r, self.lc_mic_mode, [("silence", "🔇 Stille"), ("beep", "Piepton / Sound")],
                 cmd=lambda: (self._sync_lc(), self._save())).pack()
        r = self.setting_row(box, "Verzögerung Mikro", "Weniger = du kommst schneller an, aber kurze Wörter "
                             "können durchrutschen.", last=True)
        self.mini_slider(r, self.lc_mic_delay, lambda v: (self._sync_lc(), self._save()), maxv=4, unit=" s", minv=1).pack()
        box = self.section(col, "Piepton")
        r = self.setting_row(box, "Höhe", "Tiefer oder höher piepen.")
        self.mini_slider(r, self.cen_freq, lambda v: None, maxv=2000, unit=" Hz", minv=300).pack()
        r = self.setting_row(box, "Lautstärke")
        self.mini_slider(r, self.cen_vol, lambda v: None).pack()
        r = self.setting_row(box, "Piepton selbst hören", "Aus = du hörst das Original, deine Freunde trotzdem den Piepton.")
        self.switch(r, self.hear_beep, lambda: setattr(self.engine, "hear_beep", self.hear_beep.get())).pack()
        r = self.setting_row(box, "Testen", last=True)
        self.btn(r, "🎧 Nur ich", lambda: self._test_beep(False), small=True).pack(side="left", padx=(0, 4))
        self.btn(r, "📢 Alle hören", lambda: self._test_beep(True), small=True).pack(side="left")
        box = self.section(col, "Eigener Sound")
        r = self.setting_row(box, "Sound aus dem Soundboard", "Nur wenn oben „Eigener Sound“ gewählt ist. "
                             "Tipp: Im Soundboard Rechtsklick → „Als Zensur-Sound verwenden“.", last=True)
        ttk.Combobox(r, textvariable=self.cen_sound, values=[s["name"] for s in self.sounds], state="readonly",
                     width=28).pack()
        self.lbl(col, "Einzelne Songs: in der Musik-Liste auf ⋮ → „Jetzt zensieren“ oder „Songtext ansehen“. "
                      "Die Erkennung ist gut, aber nicht perfekt – im Zweifel kurz reinhören.", 8, muted=True,
                 wraplength=700, justify="left").pack(anchor="w", pady=(12, 0))

    # --- Tab: Design ---
    def _set_look(self, col):
        T = self.T
        box = self.section(col, "Aussehen")
        r = self.setting_row(box, "Farbschema")
        self.seg(r, self.theme_name, [(n, n) for n in THEMES], cmd=self._rebuild).pack()
        r = self.setting_row(box, "Akzentfarbe", "Farbe von Knöpfen und Schaltern.", last=True)
        tk.Frame(r, bg=T["acc"], width=24, height=24).pack(side="left", padx=(0, 8))
        self.btn(r, "Ändern …", self._pick_accent, small=True).pack(side="left", padx=(0, 4))
        self.btn(r, "Zurücksetzen", lambda: (setattr(self, "accent", ""), self._rebuild()), small=True).pack(side="left")
        if i18n:
            box = self.section(col, "🌐 Sprache / Language")
            r = self.setting_row(box, "Sprache / Language", "Sprache der Oberfläche, der Handy-Fernbedienung und der "
                                 "Antworten vom Discord-Bot.", last=True)
            self.lang_var = tk.StringVar(value=i18n.LANG)
            self.seg(r, self.lang_var, [("de", "Deutsch"), ("en", "English")],
                     cmd=lambda: self.set_language(self.lang_var.get())).pack()

    def set_language(self, code):
        """🌐 Sprache wechseln: speichern und die Oberflaeche ohne Neustart neu aufbauen."""
        if not i18n or code not in i18n.LANGS:
            return
        self.cfg["lang"] = code
        changed = i18n.LANG != code
        i18n.set_lang(code)
        self._save()
        if not changed:
            return
        self._rebuild_keep("look")
        if getattr(self, "ovm", None):
            try:
                self.ovm.build()          # Overlay-Widgets mit neuen Texten
            except Exception:
                _log.debug("ignoriert", exc_info=True)
        if getattr(self, "tray", None) is not None:
            self._tray_stop()             # Taskleisten-Menue neu (eigener Thread)
            self.after(400, self._tray_start)
        rc = getattr(self, "_remote_cache", None)
        if isinstance(rc, dict):
            rc["v"] = dict(rc.get("v") or {}, lang=code)

    # --- Tab: Updates ---
    def _set_update(self, col):
        box = self.section(col, "CleanVC")
        r = self.setting_row(box, f"Version {VERSION}", "Beim Start wird automatisch nach Updates gesucht. Startet eine "
                             "neue Version nicht, holt CleanVC automatisch die vorherige zurück.", last=True)
        self.btn(r, "Jetzt nach Updates suchen", lambda: self.check_updates(silent=False), accent=True, small=True).pack()
        box = self.section(col, "Einstellungen sichern")
        r = self.setting_row(box, "Exportieren", "Speichert alle Einstellungen in eine Datei – z. B. für den Laptop "
                             "oder als Sicherung. Der Discord-Bot-Token wird nicht mitgespeichert.")
        self.btn(r, "Exportieren …", self.export_settings, small=True).pack()
        r = self.setting_row(box, "Importieren", "Lädt Einstellungen aus einer Datei. CleanVC startet danach neu.", last=True)
        self.btn(r, "Importieren …", self.import_settings, small=True).pack()

    def export_settings(self):
        self._save()
        try:
            with open(CONFIG, encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            messagebox.showerror(APP, f"Einstellungen konnten nicht gelesen werden:\n{e}")
            return
        for k in ("wish_token", "remote_key", "remote_devices"):
            data.pop(k, None)              # Geheimnisse bleiben auf dem PC
        data["_cleanvc_export"] = {"version": VERSION, "at": time.strftime("%Y-%m-%d %H:%M")}
        fn = filedialog.asksaveasfilename(title="Einstellungen exportieren", defaultextension=".json",
                                          initialfile=f"CleanVC-Einstellungen-{time.strftime('%Y-%m-%d')}.json",
                                          filetypes=[("CleanVC-Einstellungen", "*.json")])
        if not fn:
            return
        with open(fn, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        _log.info("Einstellungen exportiert")
        self.status_txt.set("💾 Einstellungen exportiert: " + os.path.basename(fn))

    def import_settings(self):
        fn = filedialog.askopenfilename(title="Einstellungen importieren", filetypes=[("CleanVC-Einstellungen", "*.json")])
        if not fn:
            return
        try:
            with open(fn, encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict) or "_cleanvc_export" not in data:
                raise ValueError("Das ist keine CleanVC-Einstellungsdatei.")
        except Exception as e:
            messagebox.showerror(APP, f"Import fehlgeschlagen:\n{e}")
            return
        if not messagebox.askyesno(APP, "Einstellungen übernehmen und CleanVC neu starten?\n\n"
                                        "Deine aktuellen Einstellungen werden vorher als Sicherung gespeichert."):
            return
        self._save()
        try:
            shutil.copy2(CONFIG, CONFIG + ".vor-import.bak")
            with open(CONFIG, encoding="utf-8") as f:
                cur = json.load(f)
        except Exception:
            cur = {}
        data.pop("_cleanvc_export", None)
        for k in ("wish_token", "remote_key", "remote_devices"):
            data[k] = cur.get(k, data.get(k))                 # eigene Geheimnisse behalten
        with open(CONFIG, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        _log.info("Einstellungen importiert aus %s", os.path.basename(fn))
        self._restart_app(save=False)

    # --- Tab: Diagnose ---
    DIAG_COL = {"ok": "#1ed760", "warn": "#f5a524", "err": "#e5484d", "info": "#4f8cff"}

    # ── 🧭 Hilfe (regelbasiert, siehe assistant.py) ──
    def _assist_state(self):
        """Aktuelle Werte der App fuer die Hilfe."""
        g = lambda name, d=None: (getattr(self, name).get() if hasattr(self, name) else d)
        res = getattr(self, "diag_result", None) or []
        return dict(running=bool(getattr(self.engine, "running", False)), mic_on=g("mic_on", True),
                    mic_vol=g("vol_mic", 100), music_vol=g("vol_music", 100), mon=g("mon_var", ""),
                    mon_vol=g("vol_mon", 60), mon_voice=g("mon_voice", False), out=g("out_var", ""),
                    target=g("target", "roblox"), rbx_guard=g("rbx_guard", True), rbx_rules=g("rbx_rules", True),
                    auto_censor=g("auto_censor", True), lc_app=g("lc_app", False), lc_dc=g("lc_dc", False),
                    lc_mic=g("lc_mic", False), lc_speed=g("lc_speed", "fast"), cen_sens=g("cen_sens", "normal"),
                    cen_mode=g("cen_mode", "beep"), cen_vol=g("cen_vol", 50), hear_beep=g("hear_beep", True),
                    mic_ns=g("mic_ns", True), stable=g("stable", True), boost=g("boost", 0), duck=g("duck", True),
                    diag=[(c[0], c[1], c[2]) for c in res])

    def assist_apply(self, action, value=None):
        """„Übernehmen“ aus der Hilfe – nur bekannte Aktionen. Rueckgabe: True, wenn etwas gemacht wurde."""
        E = self.engine
        if action == "start":
            if not E.running:
                self.toggle_engine()
        elif action == "music_vol":
            v = min(float(value), self.RBX_MAX_VOL) if self._guard_on() else float(value)
            self.vol_music.set(v)
            self.player.volume = v / 100
            lbl = getattr(self, "music_vol_lbl", None)
            if lbl is not None and lbl.winfo_exists():
                lbl.config(text=f"{int(v)}%")
        elif action == "mon_vol":
            self.vol_mon.set(value)
            E.mon_vol = float(value) / 100
        elif action == "mic_vol":
            self.vol_mic.set(value)
            E.mic_gain = float(value) / 100 * 1.5
        elif action == "mic_on":
            self.mic_on.set(True)
            E.mic_on = True
        elif action == "mon_off":
            self.mon_var.set("(aus)")
            if E.running:
                self._restart_engine()
        elif action == "mon_voice_off":
            self.mon_voice.set(False)
            E.mon_voice = False
        elif action == "mic_ns":
            self.mic_ns.set(True)
            self._apply_mic()
        elif action == "stable":
            self.stable.set(True)
            E.stable = True
            self._restart_engine()
        elif action == "boost_off":
            self.boost.set(0)
            E.boost = 0
        elif action == "rbx_guard":
            self.rbx_guard.set(True)
            self._apply_guard()
        elif action == "rbx_rules":
            self.rbx_rules.set(True)
            core.ROBLOX_RULES = True
        elif action == "auto_censor":
            self.auto_censor.set(True)
            self._auto_changed()
        elif action in ("lc_mic", "lc_app"):
            getattr(self, action).set(True)
            self._lc_apply(action[3:])
        elif action == "cen_sens" and value in core.SENS_LEVELS:
            self.cen_sens.set(value)
            self._apply_sens()
        elif action == "cen_mode" and value in ("beep", "sound", "silence"):
            self.cen_mode.set(value)
            self._sync_lc()
        elif action == "cen_vol":
            self.cen_vol.set(value)
            self._sync_lc()
        elif action == "lc_speed" and value in ("fast", "normal"):
            self.lc_speed.set(value)
            self._lc_speed_changed()
        elif action == "target" and value in ("roblox", "discord"):
            self.target.set(value)
            self._switch_target()
            self.after_idle(lambda: self._rebuild_keep("diag"))
        elif action == "diagnose":
            self.run_diagnose()
            return True
        elif action == "update":
            self.check_updates(silent=False)
            return True
        elif action == "open_tab" and value in ("conn", "sound", "music", "censor", "diag"):
            self._rebuild_keep(value)
            return True
        else:
            return False
        self._save()
        self.status_txt.set("✓ Übernommen: " + (assistant.ACTIONS.get(action, action) if assistant else action))
        self._render_assist()
        return True

    def _assist_ui(self, col):
        T = self.T
        if assistant is None:
            return
        box = self.section(col, "🧭 Hilfe")
        self.lbl(box, "Was klappt nicht? Wähle ein Problem oder beschreib es kurz. CleanVC schaut sich deine "
                      "Einstellungen an und schlägt etwas vor – geändert wird erst, wenn du auf „Übernehmen“ klickst.",
                 8, muted=True, bg=T["panel"], wraplength=680, justify="left").pack(anchor="w", padx=14, pady=(8, 6))
        row = tk.Frame(box, bg=T["panel"])
        row.pack(fill="x", padx=14, pady=(0, 6))
        if not hasattr(self, "assist_q"):
            self.assist_q = tk.StringVar(value="")
        cb = ttk.Combobox(row, textvariable=self.assist_q, values=[tr(t) for _, t, _ in assistant.PROBLEMS], width=46)
        cb.pack(side="left", padx=(0, 6))
        go = lambda *a: self.assist_ask(self.assist_q.get())
        cb.bind("<<ComboboxSelected>>", go)
        cb.bind("<Return>", go)
        self.btn(row, "Hilfe zeigen", go, accent=True, small=True).pack(side="left")
        self.assist_box = tk.Frame(box, bg=T["panel"])
        self.assist_box.pack(fill="x", padx=14, pady=(0, 8))
        self._render_assist()

    def assist_ask(self, text):
        if assistant and i18n:          # 🌐 uebersetzter Titel aus der Liste -> deutscher Titel
            text = {tr(t): t for _, t, _ in assistant.PROBLEMS}.get(text, text)
        self.assist_key = assistant.match_problem(text) if assistant else None
        self.assist_text = text
        self._render_assist()
        return self.assist_key

    def _render_assist(self):
        box = getattr(self, "assist_box", None)
        if assistant is None or box is None or not box.winfo_exists():
            return
        T = self.T
        for w in box.winfo_children():
            w.destroy()
        if not getattr(self, "assist_text", ""):
            return
        res = assistant.advise(getattr(self, "assist_key", None), self._assist_state())
        self.lbl(box, res["title"], 10, bold=True, bg=T["panel"]).pack(anchor="w", pady=(4, 2))
        self.lbl(box, res["explain"], 9, bg=T["panel"], wraplength=680, justify="left").pack(anchor="w", pady=(0, 6))
        for tip in res["tips"]:
            row = tk.Frame(box, bg=T["panel"])
            row.pack(fill="x", pady=2)
            tk.Label(row, text="✓" if tip["ok"] else ("→" if tip["action"] else "•"), bg=T["panel"],
                     fg="#1ed760" if tip["ok"] else T["acc"], font=(FONT, 10, "bold"), width=2).pack(side="left", anchor="n")
            if tip["action"]:
                self.btn(row, {"open_tab": "Öffnen", "diagnose": "Starten", "update": "Starten", "start": "Starten",
                          "target": "Discord nehmen"}.get(tip["action"], "Übernehmen"),
                         lambda t=tip: self.assist_apply(t["action"], t["value"]), small=True).pack(side="right", anchor="n")
            self.lbl(row, tip["text"], 9, bg=T["panel"], wraplength=560, justify="left").pack(side="left", fill="x",
                                                                                             expand=True)

    def _set_diag(self, col):
        T = self.T
        self._assist_ui(col)
        box = self.section(col, "Diagnosezentrum")
        r = self.setting_row(box, "Alles prüfen", "Kabel, Mikro, Verbindung, Pakete, Internet, Updates und Fehlerprotokoll. "
                             "Dauert ein paar Sekunden.", last=True)
        self.btn(r, "Jetzt prüfen", self.run_diagnose, accent=True, small=True).pack(side="left", padx=(0, 6))
        self.btn(r, "Protokoll öffnen", self.open_logs, small=True).pack(side="left")
        self.diag_box = self.section(col, "Ergebnis")
        self._render_diag()

    def _render_diag(self):
        box = getattr(self, "diag_box", None)
        if box is None or not box.winfo_exists():
            return
        T = self.T
        for w in box.winfo_children():
            w.destroy()
        res = getattr(self, "diag_result", None)
        if res is None:
            self.lbl(box, getattr(self, "diag_status", "Noch nicht geprüft – klick auf „Jetzt prüfen“."), 9,
                     muted=True, bg=T["panel"]).pack(anchor="w", pady=6)
            return
        for c in res:
            row = tk.Frame(box, bg=T["panel"])
            row.pack(fill="x", pady=3)
            tk.Label(row, text="●", fg=self.DIAG_COL.get(c.status, T["muted"]), bg=T["panel"],
                     font=(FONT, 11)).pack(side="left", anchor="n", padx=(0, 8))
            tx = tk.Frame(row, bg=T["panel"])
            tx.pack(side="left", fill="x", expand=True)
            self.lbl(tx, f"{c.title}: {c.detail}", 9, bg=T["panel"], wraplength=640, justify="left").pack(anchor="w")
            if c.tip:
                self.lbl(tx, "→ " + c.tip, 8, muted=True, bg=T["panel"], wraplength=640, justify="left").pack(anchor="w")
        bt = tk.Frame(box, bg=T["panel"])
        bt.pack(anchor="w", pady=(10, 2))
        self.btn(bt, "Bericht kopieren", self.copy_diag_report, small=True).pack(side="left", padx=(0, 6))
        self.btn(bt, "Bericht speichern …", self.save_diag_report, small=True).pack(side="left")

    def run_diagnose(self):
        if getattr(self, "_diag_busy", False):
            return
        self._diag_busy = True
        self.diag_result = None
        self.diag_status = "🩺 Prüfe …"
        self._render_diag()
        lat = None
        try:
            if self.engine.streams:
                lat = int(max(s.latency if isinstance(s.latency, (int, float)) else max(s.latency)
                              for s in self.engine.streams) * 1000)
        except Exception:
            _log.debug("Latenz", exc_info=True)
        info = dict(running=bool(self.engine.streams), out=self.out_var.get(), mic=self.mic_var.get(),
                    mon=self.mon_var.get(), latency_ms=lat, version=VERSION, base_dir=BASE_DIR,
                    check_update=core.check_update)

        def work():
            try:
                res = diagnose.run(info, lambda t: self.hotq.put(("diag_status", t)))
            except Exception as e:
                _log.exception("Diagnose")
                res = [diagnose.Check("err", "Diagnose", f"Prüfung abgebrochen: {e}", "")]
            self.hotq.put(("diag_done", res))
        threading.Thread(target=work, daemon=True, name="diagnose").start()

    def _diag_report(self):
        return diagnose.report_text(getattr(self, "diag_result", None) or [], VERSION)

    def copy_diag_report(self):
        self.clipboard_clear()
        self.clipboard_append(self._diag_report())
        self.status_txt.set("📋 Diagnose-Bericht kopiert – einfach in den Chat einfügen")

    def save_diag_report(self):
        fn = filedialog.asksaveasfilename(title="Diagnose-Bericht speichern", defaultextension=".txt",
                                          initialfile=f"CleanVC-Diagnose-{time.strftime('%Y-%m-%d')}.txt")
        if fn:
            with open(fn, "w", encoding="utf-8") as f:
                f.write(self._diag_report())
            self.status_txt.set("💾 Bericht gespeichert")

    def open_logs(self):
        try:
            os.makedirs(cvlog.LOG_DIR, exist_ok=True)
            os.startfile(cvlog.LOG_DIR)
        except Exception:
            messagebox.showinfo(APP, "Das Protokoll liegt hier:\n" + cvlog.LOG_FILE)

    def _rebuild(self):
        self._build_ui()
        self.show("settings")

    def _pick_accent(self):
        col = colorchooser.askcolor(color=self.T["acc"], title="Akzentfarbe wählen", parent=self)[1]
        if col:
            self.accent = col
            self._rebuild()

    def _test_beep(self, everyone=False):
        b = make_beep(int(0.6 * SR), self.cen_freq.get(), self.cen_vol.get() / 100)
        n = int(0.01 * SR)
        b[:n] *= np.linspace(0, 1, n)
        b[-n:] *= np.linspace(1, 0, n)
        seg = np.column_stack([b, b]).astype(np.float32)
        target = self.engine.sfx if everyone else self.engine.preview   # sfx = geht ins Kabel UND auf deine Kopfhoerer
        if everyone:
            seg = seg / max(1e-6, self.engine.sfx.volume)  # Soundboard-Lautstaerke nicht doppelt anwenden
        with target.lock:
            target.active.append(["beep-test", seg, 0, False])
        if not self.engine.running:
            self.status_txt.set("Zum Testen muss die Verbindung laufen (Einstellungen → Verbindung starten).")
        else:
            self.status_txt.set("📢 Piepton geht gerade an Discord/Roblox" if everyone else "🎧 Piepton nur auf deinen Kopfhörern")

    # ═════════════════════════════ Ziel Roblox / Discord ═════════════════════════════
    def _collect_profile(self):
        return dict(music=self.vol_music.get(), boost=self.boost.get(), vopt=self.vopt.get(), lock=self.lock.get(),
                    duck=self.duck.get(), mic_vol=self.vol_mic.get(), mic_on=self.mic_on.get())

    def _apply_profile(self, name):
        pr = dict(self.PROFILE_DEFAULTS[name])
        pr.update(self.profiles.get(name, {}))
        pr["mic_vol"] = 100     # Mikro immer auf 100 %
        # Mikro an/aus: wird gespeichert und bleibt so, wie du es zuletzt eingestellt hast
        if not getattr(self, "_mic_loaded", False):
            pr["mic_on"] = bool(self.cfg.get("mic_on_global", True))
            self._mic_loaded = True
        else:
            pr["mic_on"] = self.mic_on.get()
        self.vol_music.set(pr["music"])
        self.player.volume = pr["music"] / 100
        self.music_vol_lbl.config(text=f"{int(pr['music'])}%")
        self.boost.set(int(pr["boost"]))
        self.engine.boost = int(pr["boost"])
        self._apply_guard()
        self.vopt.set(pr["vopt"])
        self.player.voice_opt = pr["vopt"]
        self.lock.set(pr["lock"])
        self.duck.set(pr["duck"])
        self.engine.duck = pr["duck"]
        self.vol_mic.set(pr["mic_vol"])
        self.engine.mic_gain = pr["mic_vol"] / 100 * 1.5
        self.mic_on.set(pr["mic_on"])
        self.engine.mic_on = pr["mic_on"]
        self._cur_target = name
        self.target_hint.config(text="Roblox: Mikro „CABLE Output“ · Mono & Sperre an" if name == "roblox" else
                                "Discord: Mikro „CABLE Output“, Profil „Studio“ · voller Klang")
        self._lock_changed()

    def _switch_target(self):
        old = getattr(self, "_cur_target", None)
        if old:
            self.profiles[old] = self._collect_profile()
        self._apply_profile(self.target.get())

    # ═════════════════════════════ Verbindung ═════════════════════════════
    def _dev_index(self, label, pool):
        for l, i in pool:
            if l == label:
                return i
        m = core.match_device(label, [l for l, _ in pool])
        for l, i in pool:
            if l == m:
                return i
        return None

    def _mic_chosen(self, *_):
        """Du hast selbst ein Mikro gewaehlt -> das ist ab jetzt fest."""
        self.mic_pref = self.mic_var.get()
        self._mic_missing = None
        self._save()
        self._restart_engine()

    def rescan_devices(self, quiet=False):
        """Neu angesteckte Geraete finden (z. B. Headset) – Audio wird dafuer kurz neu gestartet."""
        was = self.engine.running
        if was:
            self.engine.stop()
        core.refresh_devices()
        self.ins, self.outs = list_devices() if sd else ([], [])
        labels = [l for l, _ in self.ins]
        found = core.match_device(getattr(self, "mic_pref", ""), labels)
        if found:
            self.mic_var.set(found)
            self._mic_missing = None
        o = core.match_device(self.out_var.get(), [l for l, _ in self.outs])
        if o:
            self.out_var.set(o)
        if was:
            self.toggle_engine(quiet=True)
        if not quiet:
            self.status_txt.set("🔄 Geräte neu gesucht" + (f" · Mikro: {found.split('  [')[0]}" if found else ""))
            if self.page == "settings":
                self._rebuild_keep()

    def _mic_watch(self):
        """Fehlt dein Mikro, alle 20 s nachsehen, ob es wieder da ist – aber nie mitten in der Musik."""
        try:
            if getattr(self, "_mic_missing", None) and not self.player.playing:
                self.rescan_devices(quiet=True)
                if not self._mic_missing:
                    self.status_txt.set("🎙 Dein Mikro ist wieder da ✓")
        except Exception:
            _log.debug("Mikro-Ueberwachung", exc_info=True)
        self.after(20000, self._mic_watch)

    def cable_test(self):
        """Prueft, ob der Ton von CleanVC bei „CABLE Output“ ankommt."""
        cab = [(l, i) for l, i in self.ins if "cable output" in l.lower()]
        if not cab:
            messagebox.showwarning(APP, "„CABLE Output“ wurde nicht gefunden.\n\nVB-Cable ist nicht installiert oder "
                                        "in Windows deaktiviert (Systemsteuerung → Sound → Aufnahme → Rechtsklick → "
                                        "„Deaktivierte Geräte anzeigen“).")
            return
        if "cable input" not in self.out_var.get().lower():
            messagebox.showwarning(APP, f"CleanVC schickt gerade an „{self.out_var.get() or '–'}“.\n\n"
                                        "Unter „Senden an“ muss „CABLE Input“ stehen – sonst kommt am Kabel nichts an.")
            return
        if not self.engine.running:
            self.toggle_engine(quiet=True)
        mme = [x for x in cab if "MME" in x[0]] or cab
        self.status_txt.set("🔌 Teste das Kabel …")

        def work():
            ok, db, txt = core.cable_selftest(self.engine, mme[0][1])
            self.hotq.put(("cable_test", (ok, db, txt)))
        threading.Thread(target=work, daemon=True).start()

    def _autostart(self):
        if getattr(self, "_warm", None) and self._warm.is_alive():
            self.after(150, self._autostart)      # warten, bis scipy im Hintergrund geladen ist
            return
        if sd and not self.engine.running and self._dev_index(self.out_var.get(), self.outs) is not None:
            self.toggle_engine(quiet=True)
        if getattr(self.engine, "mic_error", ""):
            self.status_txt.set("🎙 Mikro konnte nicht geöffnet werden – Einstellungen → Verbindung → anderes Mikro wählen "
                                "oder „Geräte neu suchen“.")
        elif getattr(self, "_mic_missing", None):
            self.status_txt.set(f"🎙 Dein Mikro „{self._mic_missing.split('  [')[0]}“ fehlt gerade – Headset angesteckt? "
                                "Es wird automatisch wieder genommen, sobald es da ist.")
        self.after(4000, self._auto_version_check)
        if not getattr(self, "_mic_watch_on", False):
            self._mic_watch_on = True
            self.after(20000, self._mic_watch)

    def toggle_engine(self, quiet=False):
        if self.engine.running:
            self.engine.stop()
        else:
            out = self._dev_index(self.out_var.get(), self.outs)
            if out is None:
                if not quiet:
                    messagebox.showwarning(APP, "Bitte unter Einstellungen ein Ausgabegerät wählen („CABLE Input“).")
                return
            mon = self._dev_index(self.mon_var.get(), self.outs)
            try:
                self.engine.start(self._dev_index(self.mic_var.get(), self.ins), out, None if mon == out else mon)
            except Exception as e:
                if not quiet:
                    messagebox.showerror(APP, f"Audio konnte nicht gestartet werden:\n{e}\n\nTipp: dasselbe Gerät mit [MME] wählen.")
                return
        if hasattr(self, "start_btn") and self.start_btn.winfo_exists():
            self.start_btn.config(text="■  Stoppen" if self.engine.running else "▶  Starten")

    # ═════════════════════════════ Playlist ═════════════════════════════
    def add_files(self):
        files = filedialog.askopenfilenames(title="Musik wählen", filetypes=[("Audio", " ".join("*" + e for e in AUDIO_EXT))])
        self._add(files)

    def add_folder(self):
        d = filedialog.askdirectory(title="Musikordner wählen")
        if d:
            found = []
            for r, _, names in os.walk(d):
                found += [os.path.join(r, n) for n in sorted(names) if n.lower().endswith(AUDIO_EXT)]
            self._add(found)

    def _add(self, paths, at=None, to_view=True):
        for p in paths:
            if to_view and self.view in self.playlists and p not in self.playlists[self.view]:
                self.playlists[self.view].append(p)
            if p in self.playlist:
                continue
            if at is None:
                self.playlist.append(p)
            else:
                self.playlist.insert(at, p)
                if self.current >= at:
                    self.current += 1
                at += 1
            self._queue_check(p)
            self.coverq.put(p)
        self._render_songs()

    def remove_sel(self):
        i = self.sel
        if 0 <= i < len(self.playlist):
            p = self.playlist[i]
            for l in self.playlists.values():
                while p in l:
                    l.remove(p)
            if p in self.upnext:
                self.upnext.remove(p)
            del self.playlist[i]
            if i == self.current:
                self.current = -1
            elif i < self.current:
                self.current -= 1
            self.sel = -1
            self._render_songs()
            self._save()

    def play_index(self, i, ask=True, xfade=False):
        if not (0 <= i < len(self.playlist)):
            return
        # Doppelklick / doppelt ausgeloest: derselbe Song innerhalb kurzer Zeit -> nur einmal starten
        now = time.time()
        last = getattr(self, "_last_play", (None, 0.0))
        if last[0] == self.playlist[i] and now - last[1] < 1.2:
            return
        self._last_play = (self.playlist[i], now)
        if ask and not self._guard_warn():
            return
        path = self.playlist[i]
        why = (self.checks.get(path) or {}).get("why", "")
        if self.lock.get() and self._is_explicit(i):
            alt = next((k for k, p in enumerate(self.playlist) if (self.checks.get(p) or {}).get("source") == path), None)
            if alt is not None:
                return self.play_index(alt, ask, xfade)   # automatisch die zensierte Version
            self.status_txt.set("🔒 Gesperrt: " + why + (" – wird gerade zensiert …" if path in self.censoring else " – tipp: „🧼 Zensieren“"))
            return
        if ask and self._is_explicit(i):
            if not messagebox.askyesno(APP, f"⚠ Dieser Song ist nicht jugendfrei.\n{why}\n\nTrotzdem abspielen?"):
                return
        old = self.current
        self.current = i
        st, en = self.trims.get(path, (0, 0))
        nxt = self._peek_next(i)
        src = (self.checks.get(path) or {}).get("source")

        self._play_req = getattr(self, "_play_req", 0) + 1
        req = self._play_req
        if not hasattr(self, "_load_lock"):
            self._load_lock = threading.Lock()

        def work():
            # immer nur EIN Ladevorgang gleichzeitig; ist schon ein neuerer Klick da, wird dieser verworfen
            with self._load_lock:
                if req != self._play_req:
                    return
                try:
                    if self.player.load(path, st, en, alt_path=src, xfade=xfade):
                        self.hotq.put(("loaded", path))
                    if nxt and req == self._play_req:
                        self.player.preload(nxt)
                except Exception as e:
                    self.hotq.put(("error", f"{os.path.basename(path)}:\n{e}"))
        threading.Thread(target=work, daemon=True, name="song-load").start()
        self._update_playerbar_info()
        for k in {old, i}:
            self._rerow(k)

    def _rerow(self, k):
        if k not in self.song_rows or not (0 <= k < len(self.playlist)):
            return
        old = self.song_rows[k]
        new = self._song_row(k, self.playlist[k])
        new.pack_forget()
        new.pack(fill="x", after=old)
        old.destroy()
        self.song_rows[k] = new

    def _ctx_indices(self):
        if self.play_ctx:
            idx = [self.playlist.index(p) for p in self.play_ctx if p in self.playlist]
            if idx:
                return idx
        return list(range(len(self.playlist)))

    def _next_index(self, auto, peek=False):
        ok = lambda k: not (self.lock.get() and self._is_explicit(k))
        while self.upnext:
            p = self.upnext[0]
            if p in self.playlist and ok(self.playlist.index(p)):
                if not peek:
                    self.upnext.pop(0)
                return self.playlist.index(p)
            self.upnext.pop(0)
        order = self._ctx_indices()
        cands = [k for k in order if ok(k)]
        if not cands:
            return None
        if self.shuffle.get() and len(cands) > 1:
            if peek:
                return None
            if self.smart_queue.get():
                return self._smart_next(cands)
            return random.choice([k for k in cands if k != self.current])
        pos = order.index(self.current) if self.current in order else -1
        after = [k for k in order[pos + 1:] if ok(k)]
        if after:
            return after[0]
        if auto and not self.loop.get():
            return None
        return cands[0]

    def _peek_next(self, i):
        k = self._next_index(True, peek=True)
        return self.playlist[k] if k is not None else None

    def _preload_next(self):
        nxt = self._peek_next(self.current)
        if nxt:
            threading.Thread(target=lambda: self.player.preload(nxt), daemon=True).start()

    def play_pause(self):
        if self.player.data is None:
            self.play_index(self.sel if self.sel >= 0 else 0)
            return
        self.player.playing = not self.player.playing

    def next_track(self, auto):
        had_q = bool(self.upnext)
        i = self._next_index(auto)
        if i is None:
            return
        self.play_index(i, ask=not auto, xfade=auto)   # Crossfade nur automatisch, selbst gewaehlt = sofort
        if had_q:
            self._render_songs()

    def prev_track(self):
        if self.player.length and self.player.pos > SR * 3:
            self.player.seek(0)
            return
        order = self._ctx_indices()
        if not order:
            return
        pos = order.index(self.current) if self.current in order else 0
        self.play_index(order[(pos - 1) % len(order)])

    def _seek_click(self, e):
        w = max(1, self.prog.winfo_width())
        self.player.seek(e.x / w)

    # ═════════════════════════════ YouTube ═════════════════════════════
    def yt_download(self, target):
        var = self.yt_var if target == "playlist" else self.yt_sb_var
        q = self._entry_text(var)
        if not q:
            try:
                q = self.clipboard_get().strip()
            except Exception:
                q = ""
        if not q:
            messagebox.showinfo(APP, "Bitte einen YouTube-Link oder Namen eingeben.")
            return
        var.set("")
        if extras is not None and extras.is_meta_link(q):
            # Spotify / Apple Music / Deezer / Tidal: Namen holen, dann ueber YouTube laden
            self.status_txt.set("🔎 Lese Link …")

            def work():
                try:
                    name, tracks = extras.resolve_music_link(q)
                except Exception as e:
                    self.hotq.put(("error", f"Link konnte nicht gelesen werden:\n{e}"))
                    return
                if len(tracks) == 1 or target != "playlist":
                    self.hotq.put(("status", f"🎵 Gefunden: {tracks[0]}"))
                    self._yt_jobs([(tracks[0], target)])
                else:
                    self.hotq.put(("spotify_ok", (name, tracks)))
            threading.Thread(target=work, daemon=True).start()
            return
        if core.is_playlist_link(q) and target == "playlist":
            # komplette YouTube-Playlist / SoundCloud-Set
            self.status_txt.set("🔎 Lese Playlist …")

            def work_pl():
                try:
                    name, links = core.list_playlist(q)
                except Exception as e:
                    self.hotq.put(("error", f"Playlist konnte nicht gelesen werden:\n{e}"))
                    return
                self.hotq.put(("spotify_ok", (name, links)))
            threading.Thread(target=work_pl, daemon=True).start()
            return
        self.status_txt.set("⬇ Starte Download …")
        self._yt_jobs([(q, target)])

    def _yt_jobs(self, jobs):
        def work():
            ok = 0
            for n, (q, target) in enumerate(jobs, 1):
                pre = f"[{n}/{len(jobs)}] " if len(jobs) > 1 else ""
                try:
                    path, title = yt_to_mp3(q, lambda t: self.hotq.put(("status", pre + t)))
                    self.hotq.put(("yt_done", (path, title, target)))
                    ok += 1
                except Exception as e:
                    self.hotq.put(("status", pre + f"✖ {q}: {str(e)[:90]}"))
            if len(jobs) > 1:
                self.hotq.put(("status", f"✔ Fertig: {ok} von {len(jobs)} geladen"))
        threading.Thread(target=work, daemon=True).start()

    # ───────────── Falsche Versionen (KI, Cover, Sped-up, Clean …) durch Originale ersetzen ─────────────
    def find_wrong_versions(self):
        """Geladene Songs, deren Titel nach KI/Cover/Clean-Version usw. aussieht. Rueckgabe: [(quelle, grund)]."""
        out, seen = [], set()
        ytd = os.path.normcase(os.path.abspath(core.YT_DIR))
        for p in self.playlist:
            src = (self.checks.get(p) or {}).get("source") or p
            if src in seen or src in getattr(self, "_fixing", set()):
                continue
            seen.add(src)
            if os.path.normcase(os.path.abspath(os.path.dirname(src))) != ytd:
                continue                       # nur Songs, die CleanVC selbst geladen hat
            title = core.song_source(src).get("title") or os.path.splitext(os.path.basename(src))[0]
            why = core.wrong_version_reason(title)
            if why:
                out.append((src, why))
        return out

    def fix_versions_dialog(self, auto=False):
        items = self.find_wrong_versions()
        if not items:
            if not auto:
                messagebox.showinfo(APP, "Alles gut – keine KI-, Cover-, Sped-up- oder Clean-Versionen gefunden.\n\n"
                                         "(Erkannt wird das am Titel. Klingt ein Song trotzdem falsch: Rechtsklick → "
                                         "löschen und neu laden – CleanVC sucht jetzt automatisch das Original.)")
            return
        T = self.T
        win = tk.Toplevel(self, bg=T["bg"])
        win.title("Originale holen")
        win.geometry("640x520")
        win.transient(self)
        self.lbl(win, f"🔁 {len(items)} Songs sind wohl nicht das Original", 13, bold=True, bg=T["bg"]).pack(
            anchor="w", padx=16, pady=(14, 2))
        self.lbl(win, "CleanVC lädt für die markierten Songs die Original-Version neu und ersetzt sie in allen Playlisten. "
                      "Zensierte Kopien werden danach automatisch neu zensiert. Die alten Dateien werden gelöscht.",
                 9, muted=True, wraplength=600, justify="left", bg=T["bg"]).pack(anchor="w", padx=16, pady=(0, 8))
        box = tk.Frame(win, bg=T["panel"])
        box.pack(fill="both", expand=True, padx=16)
        cv = tk.Canvas(box, bg=T["panel"], highlightthickness=0)
        sb = ttk.Scrollbar(box, orient="vertical", command=cv.yview)
        inner = tk.Frame(cv, bg=T["panel"])
        inner.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.create_window((0, 0), window=inner, anchor="nw")
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        vars_ = []
        for src, why in items:
            v = tk.BooleanVar(value=True)
            vars_.append((v, src))
            name = os.path.splitext(os.path.basename(src))[0][:60]
            tk.Checkbutton(inner, text=f"{name}   ·   {why}", variable=v, bg=T["panel"], fg=T["fg"],
                           selectcolor=T["card"], activebackground=T["panel"], activeforeground=T["fg"],
                           anchor="w", font=(FONT, 9), bd=0, highlightthickness=0).pack(fill="x", anchor="w", padx=8, pady=2)
        bar = tk.Frame(win, bg=T["bg"])
        bar.pack(fill="x", padx=16, pady=12)

        def go():
            chosen = [src for v, src in vars_ if v.get()]
            win.destroy()
            if chosen:
                self._fix_versions(chosen)
        self.btn(bar, f"🔁 Originale holen", go, accent=True).pack(side="right")
        self.btn(bar, "Später", win.destroy).pack(side="right", padx=8)

    def _fix_versions(self, srcs):
        self._fixing = getattr(self, "_fixing", set()) | set(srcs)

        def work():
            ok = 0
            for n, src in enumerate(srcs, 1):
                pre = f"🔁 [{n}/{len(srcs)}] "
                info = core.song_source(src)
                title = info.get("title") or os.path.splitext(os.path.basename(src))[0]
                q = info.get("query") or core.original_query(title)
                try:
                    if not q:
                        raise RuntimeError("kein Suchbegriff")
                    path, new_title = yt_to_mp3(q, lambda t: self.hotq.put(("status", pre + t)))
                    if core.wrong_version_reason(new_title):
                        try:
                            os.remove(path)
                        except Exception:
                            _log.debug("ignoriert", exc_info=True)
                        raise RuntimeError("kein Original auf YouTube gefunden")
                    self.hotq.put(("version_fixed", (src, path, new_title)))
                    ok += 1
                except Exception as e:
                    self.hotq.put(("version_fix_failed", src))
                    self.hotq.put(("status", pre + f"✖ {title[:40]}: {str(e)[:80]}"))
            self.hotq.put(("status", f"🔁 Fertig: {ok} von {len(srcs)} Songs durch das Original ersetzt"))
        threading.Thread(target=work, daemon=True).start()

    def _apply_version_fix(self, src, new, title):
        self._fixing.discard(src)
        old = [src] + [o for o, ck in self.checks.items() if ck.get("censored") and ck.get("source") == src]
        had_censored = len(old) > 1
        cur = self.playlist[self.current] if 0 <= self.current < len(self.playlist) else None
        sel = self.playlist[self.sel] if 0 <= self.sel < len(self.playlist) else None

        def swap(lst):
            idx = [i for i, p in enumerate(lst) if p in old]
            if not idx:
                return lst
            res = [p for p in lst if p not in old]
            res.insert(sum(1 for i in range(idx[0]) if lst[i] not in old), new)
            return res
        self.playlist[:] = swap(self.playlist)
        for name in list(self.playlists):
            self.playlists[name] = swap(self.playlists[name])
        self.favorites = swap(self.favorites)
        self.current = (self.playlist.index(new) if cur in old else
                        self.playlist.index(cur) if cur in self.playlist else -1)
        self.sel = (self.playlist.index(new) if sel in old else
                    self.playlist.index(sel) if sel in self.playlist else -1)
        playing_old = cur in old and self.player.playing
        for p in old:
            self.checks.pop(p, None)
            self.trims.pop(p, None)
            self.player.cache.pop(p, None)
            if p != cur or not playing_old:
                try:
                    if os.path.exists(p):
                        os.remove(p)
                except Exception:
                    _log.debug("alte Datei nicht geloescht", exc_info=True)
        self._save_checks()
        self._render_songs()
        self._save()
        self._queue_check(new)
        if had_censored:
            self._queue_censor(new)
        self.status_txt.set("🔁 Original geladen: " + title[:60])

    def _auto_version_check(self):
        """Einmalig nach dem Update: falsche Versionen finden und anbieten, sie zu ersetzen."""
        if self.cfg.get("versions_checked_v1"):
            return
        self.cfg["versions_checked_v1"] = True
        self._save()
        try:
            if self.find_wrong_versions():
                self.fix_versions_dialog(auto=True)
        except Exception:
            _log.debug("Versionspruefung", exc_info=True)

    def batch_dialog(self):
        T = self.T
        lst = os.path.join(BASE_DIR, "download_liste.txt")
        win = tk.Toplevel(self, bg=T["bg"])
        win.title("Mehrere laden")
        win.geometry("620x560")
        self.lbl(win, "Eine Zeile = ein Song oder Sound (Name oder Link). „sound:“ vorne = ins Soundboard. "
                      "Zeilen mit # werden übersprungen.", 9, muted=True, wraplength=580, justify="left",
                 bg=T["bg"]).pack(anchor="w", padx=14, pady=10)
        txt = tk.Text(win, bg=T["panel"], fg=T["fg"], insertbackground=T["fg"], relief="flat", font=("Consolas", 10))
        txt.pack(fill="both", expand=True, padx=14)
        try:
            with open(lst, encoding="utf-8") as f:
                txt.insert("1.0", f.read())
        except Exception:
            _log.debug("ignoriert", exc_info=True)

        def start():
            content = txt.get("1.0", "end")
            try:
                with open(lst, "w", encoding="utf-8") as f:
                    f.write(content)
            except Exception:
                _log.debug("ignoriert", exc_info=True)
            jobs = []
            for line in content.splitlines():
                line = line.strip()
                if line and not line.startswith("#"):
                    if line.lower().startswith("sound:"):
                        jobs.append((line[6:].strip(), "sound"))
                    else:
                        jobs.append((line, "playlist"))
            win.destroy()
            if jobs:
                self._yt_jobs(jobs)
        self.btn(win, "⬇  Alle laden", start, accent=True).pack(pady=12)

    # ═════════════════════════════ Soundboard-Verwaltung ═════════════════════════════
    def _store_sound(self, src, name):
        os.makedirs(SOUND_DIR, exist_ok=True)
        ext = os.path.splitext(src)[1] or ".ogg"
        safe = re.sub(r"[^\w\- ]", "", name).strip() or "Sound"
        dst = os.path.join(SOUND_DIR, safe + ext)
        k = 2
        while os.path.exists(dst):
            dst = os.path.join(SOUND_DIR, f"{safe} {k}{ext}")
            k += 1
        shutil.copy2(src, dst)
        self.sounds.append(dict(name=name, path=dst))
        self._board_add_new(name)

    def add_sounds(self):
        for f in filedialog.askopenfilenames(title="Sounds wählen", filetypes=[("Audio", " ".join("*" + e for e in AUDIO_EXT))]):
            try:
                self._store_sound(f, os.path.splitext(os.path.basename(f))[0])
            except Exception as e:
                messagebox.showerror(APP, f"{os.path.basename(f)}: {e}")
        self._render_sounds()

    def import_voicemod(self):
        if not os.path.isdir(VOICEMOD_CACHE):
            messagebox.showinfo(APP, "Voicemod-Ordner nicht gefunden.")
            return
        known = {os.path.basename(x["path"]) for x in self.sounds}
        found = 0
        for n in sorted(os.listdir(VOICEMOD_CACHE)):
            p = os.path.join(VOICEMOD_CACHE, n)
            dstname = "vm__" + n + ("" if n.lower().endswith(".ogg") else ".ogg")
            if n.lower().endswith((".dat", ".json", ".webp")) or dstname in known:
                continue
            try:
                info = sf.info(p)
            except Exception:
                continue
            if 0.5 <= info.duration <= 60:
                os.makedirs(SOUND_DIR, exist_ok=True)
                dst = os.path.join(SOUND_DIR, dstname)
                shutil.copy2(p, dst)
                found += 1
                self.sounds.append(dict(name=f"Voicemod {found} ({info.duration:.0f}s)", path=dst))
                self._board_add_new(self.sounds[-1]["name"])
        self._render_sounds()
        messagebox.showinfo(APP, f"{found} Voicemod-Sounds importiert. Store- und hochgeladene Sounds speichert Voicemod "
                                 "verschlüsselt – die lassen sich nicht übernehmen (lade sie stattdessen von YouTube).")

    def rename_sound(self, i):
        new = simpledialog.askstring(APP, "Neuer Name:", initialvalue=self.sounds[i]["name"], parent=self)
        if new and new.strip():
            old = self.sounds[i]["name"]
            self.sounds[i]["name"] = new.strip()
            if not any(s["name"] == old for s in self.sounds):
                core.boards_rename_sound(self.sound_boards, old, new.strip())
            self._render_sounds()

    def remove_sound(self, i):
        name = self.sounds[i]["name"]
        del self.sounds[i]
        core.boards_remove_sound(self.sound_boards, name, self.sounds)
        self._sound_hotkeys()
        self._render_sounds()

    # ═════════════════════════════ Schneiden ═════════════════════════════
    def cut_sound(self, i):
        snd = self.sounds[i]

        def save(a, b):
            snd["start"], snd["end"] = a, b
            if not a and b is None:
                snd.pop("start", None)
                snd.pop("end", None)
            self._render_sounds()
            self._save()
            self.status_txt.set(f"✂ Geschnitten: {snd['name']}")

        def save_new(a, b):
            """Ausschnitt als eigenen, neuen Sound speichern (Original bleibt)."""
            try:
                data, sr = sf.read(snd["path"], dtype="float32", always_2d=True)
                part = data[int(a * sr):int((b if b else len(data) / sr) * sr)]
                os.makedirs(SOUND_DIR, exist_ok=True)
                base = re.sub(r'[\\/:*?"<>|]+', "", snd["name"])[:50] or "Sound"
                dst = os.path.join(SOUND_DIR, base + " (Schnitt).wav")
                k = 2
                while os.path.exists(dst):
                    dst = os.path.join(SOUND_DIR, f"{base} (Schnitt {k}).wav")
                    k += 1
                sf.write(dst, part, sr)
            except Exception as e:
                messagebox.showerror(APP, f"Konnte nicht speichern:\n{e}")
                return
            self.sounds.insert(i + 1, dict(name=os.path.splitext(os.path.basename(dst))[0], path=dst))
            self._board_add_new(self.sounds[i + 1]["name"])
            self._render_sounds()
            self._save()
            self.status_txt.set("✂ Neuer Sound angelegt: " + os.path.basename(dst))
        self._cut_dialog(snd["path"], snd["name"], snd.get("start", 0), snd.get("end"), save, on_save_new=save_new)

    def cut_song(self):
        if not (0 <= self.sel < len(self.playlist)):
            messagebox.showinfo(APP, "Wähle zuerst einen Song aus (anklicken).")
            return
        path = self.playlist[self.sel]
        st, en = self.trims.get(path, (0, 0))

        def save(a, b):
            if a <= 0.05 and b is None:
                self.trims.pop(path, None)
            else:
                self.trims[path] = (a, b or 0)
            self._rerow(self.sel)
        self._cut_dialog(path, os.path.splitext(os.path.basename(path))[0], st, en or None, save)

    def _cut_dialog(self, path, name, start, end, on_save, on_save_new=None):
        T = self.T
        try:
            data, sr = sf.read(path, dtype="float32", always_2d=True)
        except Exception as e:
            messagebox.showerror(APP, str(e))
            return
        dur = len(data) / sr
        mono = np.abs(data).max(axis=1)
        W, H = 760, 170
        peaks = np.array([c.max() if len(c) else 0 for c in np.array_split(mono, W)])
        peaks = peaks / (peaks.max() + 1e-9)
        st = {"a": float(start or 0), "b": float(end) if end else dur, "drag": None}
        win = tk.Toplevel(self, bg=T["bg"])
        win.title("✂ Schneiden – " + name[:60])
        win.resizable(False, False)
        self.lbl(win, "✂  " + name[:70], 12, bold=True, bg=T["bg"]).pack(anchor="w", padx=16, pady=(14, 2))
        self.lbl(win, "Grün = Start, Rot = Ende – mit der Maus ziehen. „Vorhören“ hörst nur du.", 9, muted=True,
                 bg=T["bg"]).pack(anchor="w", padx=16)
        cv = tk.Canvas(win, width=W, height=H, bg=T["panel"], highlightthickness=0, cursor="sb_h_double_arrow")
        cv.pack(padx=16, pady=10)
        for x, pk in enumerate(peaks):
            h = max(1, pk * (H / 2 - 8))
            cv.create_line(x, H / 2 - h, x, H / 2 + h, fill=T["muted"])
        info = self.lbl(win, "", 10, bold=True, bg=T["bg"], anchor="center")
        info.pack()

        def t2x(t):
            return t / dur * W

        def x2t(x):
            return max(0.0, min(dur, x / W * dur))

        def redraw():
            cv.delete("sel")
            xa, xb = t2x(st["a"]), t2x(st["b"])
            cv.create_rectangle(0, 0, xa, H, fill="#000000", stipple="gray50", width=0, tags="sel")
            cv.create_rectangle(xb, 0, W, H, fill="#000000", stipple="gray50", width=0, tags="sel")
            cv.create_line(xa, 0, xa, H, fill=GREEN, width=3, tags="sel")
            cv.create_line(xb, 0, xb, H, fill=RED, width=3, tags="sel")
            info.config(text=f"Start {st['a']:.2f}s   ·   Ende {st['b']:.2f}s   ·   Länge {st['b'] - st['a']:.2f}s")

        def press(e):
            t = x2t(e.x)
            st["drag"] = "a" if abs(t - st["a"]) <= abs(t - st["b"]) else "b"
            move(e)

        def move(e):
            if st["drag"]:
                t = x2t(e.x)
                if st["drag"] == "a":
                    st["a"] = min(t, st["b"] - 0.05)
                else:
                    st["b"] = max(t, st["a"] + 0.05)
                redraw()
        cv.bind("<ButtonPress-1>", press)
        cv.bind("<B1-Motion>", move)
        cv.bind("<ButtonRelease-1>", lambda e: st.update(drag=None))
        fine = tk.Frame(win, bg=T["bg"])
        fine.pack(pady=8)

        def nudge(k, d):
            if k == "a":
                st["a"] = max(0.0, min(st["a"] + d, st["b"] - 0.05))
            else:
                st["b"] = min(dur, max(st["b"] + d, st["a"] + 0.05))
            redraw()
        for k, label in (("a", "Start"), ("b", "Ende")):
            self.lbl(fine, label + ":", 9, muted=True, bg=T["bg"]).pack(side="left", padx=(12, 4))
            for d in (-1, -0.1, 0.1, 1):
                self.btn(fine, f"{d:+g}s", lambda k=k, d=d: nudge(k, d), small=True).pack(side="left", padx=1)
        bt = tk.Frame(win, bg=T["bg"])
        bt.pack(pady=(4, 14))

        def preview():
            import time as _t
            self.engine.preview.stop()
            self.engine.preview.play(path, st["a"], st["b"])
            st["pv"] = (_t.time(), st["a"], st["b"])
            tick_head()

        def tick_head():
            import time as _t
            cv.delete("head")
            pv = st.get("pv")
            if not pv or not win.winfo_exists():
                return
            t = pv[1] + (_t.time() - pv[0])
            if t >= pv[2]:
                st["pv"] = None
                return
            x = t2x(t)
            cv.create_line(x, 0, x, H, fill="#ffffff", width=2, tags="head")
            win.after(40, tick_head)

        def save():
            self.engine.preview.stop()
            on_save(round(st["a"], 2), None if st["b"] >= dur - 0.05 else round(st["b"], 2))
            win.destroy()
        self.btn(bt, "▶ Vorhören", preview).pack(side="left", padx=3)
        self.btn(bt, "■ Stopp", lambda: (self.engine.preview.stop(), st.update(pv=None), cv.delete("head"))).pack(side="left", padx=3)
        self.btn(bt, "Zurücksetzen", lambda: (st.update(a=0.0, b=dur), redraw())).pack(side="left", padx=3)
        if on_save_new:
            def save_new():
                self.engine.preview.stop()
                on_save_new(round(st["a"], 2), None if st["b"] >= dur - 0.05 else round(st["b"], 2))
                win.destroy()
            self.btn(bt, "＋ Als neuen Sound", save_new).pack(side="left", padx=3)
        self.btn(bt, "✔ Speichern", save, accent=True).pack(side="left", padx=3)
        win.protocol("WM_DELETE_WINDOW", lambda: (self.engine.preview.stop(), win.destroy()))
        redraw()

    # ═════════════════════════════ Jugendschutz & Zensur ═════════════════════════════
    def _check_worker(self):
        while True:
            path = self.checkq.get()
            try:
                res = check_song(path)
            except Exception as e:
                res = dict(flag=None, why=f"Prüfung fehlgeschlagen: {e}")
            self.hotq.put(("checked", (path, res)))

    def _cover_worker(self):
        while True:
            path = self.coverq.get()
            if isinstance(path, tuple) and len(path) == 2 and path[0] == "artist":
                p = path[1]                          # Smart Queue: Kuenstler aus Tags (nicht im Tk-Thread)
                self.__dict__.setdefault("_artist_tags", {})[p] = self._artist_from_tags(p)
                self.__dict__.setdefault("_artist_pending", set()).discard(p)
                continue
            try:
                if path not in self.durs:
                    self.durs[path] = sf.info(path).duration
                find_cover(path)
            except Exception:
                _log.debug("ignoriert", exc_info=True)
            self.hotq.put(("cover", path))

    def _queue_check(self, path, force=False):
        if force or path not in self.checks:
            self.checks[path] = dict(flag="pending", why="wird geprüft …")
            self.checkq.put(path)

    def _save_checks(self):
        try:
            with open(LYR_CACHE, "w", encoding="utf-8") as f:
                json.dump({k: v for k, v in self.checks.items() if v.get("flag") != "pending"}, f, ensure_ascii=False)
        except Exception:
            _log.debug("ignoriert", exc_info=True)

    def _is_explicit(self, i):
        return (self.checks.get(self.playlist[i]) or {}).get("flag") is True

    def toggle_flag(self):
        if 0 <= self.sel < len(self.playlist):
            p = self.playlist[self.sel]
            now = (self.checks.get(p) or {}).get("flag") is True
            self.checks[p] = dict(flag=not now, manual=True,
                                  why="von dir als nicht jugendfrei markiert" if not now else "von dir als jugendfrei markiert")
            self._save_checks()
            self._render_songs()

    def _sync_censored_playlists(self):
        """Zensierte Kopien kommen in dieselben Playlisten wie das Original (direkt darunter)."""
        changed = False
        for out, ck in list(self.checks.items()):
            src = ck.get("source")
            if not ck.get("censored") or not src or out not in self.playlist:
                continue
            for name, lst in self.playlists.items():
                if src in lst and out not in lst:
                    lst.insert(lst.index(src) + 1, out)
                    changed = True
        if changed:
            self._render_songs()
            self._save()

    def mark_roblox_safe(self, p):
        old = self.checks.get(p) or {}
        self.checks[p] = dict(flag=False, manual=True, swear=False, rbx=[],
                              why="von dir als Roblox-sicher markiert" + (f" (vorher: {old.get('why')})" if old.get("why") else ""))
        self._save_checks()
        self._render_songs()
        self.status_txt.set("🛡 Als Roblox-sicher markiert: " + os.path.splitext(os.path.basename(p))[0])

    def recheck_sel(self):
        if 0 <= self.sel < len(self.playlist):
            self._queue_check(self.playlist[self.sel], force=True)
            self._rerow(self.sel)

    def censor_selected(self):
        if not (0 <= self.sel < len(self.playlist)):
            messagebox.showinfo(APP, "Wähle zuerst einen Song aus (anklicken).")
            return
        if self.cen_mode.get() == "sound" and not any(x["name"] == self.cen_sound.get() for x in self.sounds):
            messagebox.showinfo(APP, "Wähle unter Einstellungen → Zensur einen eigenen Sound (oder nimm den Piepton).")
            return
        path = self.playlist[self.sel]
        src = (self.checks.get(path) or {}).get("source")
        if src and os.path.exists(src):
            path = src   # zensierte Version ausgewaehlt -> Original neu zensieren
        self._queue_censor(path)

    def _queue_censor(self, path):
        if path in self.censoring:
            return
        self.censoring.add(path)
        snd_path = next((x["path"] for x in self.sounds if x["name"] == self.cen_sound.get()), None)
        mode = self.cen_mode.get()
        if mode == "sound" and not snd_path:
            mode = "beep"
        self.censorq.put((path, mode, self.cen_freq.get(), self.cen_vol.get() / 100, snd_path))
        self.status_txt.set(f"🧼 Zensur eingeplant: {os.path.splitext(os.path.basename(path))[0][:40]}")
        for k, p in enumerate(self.playlist):
            if p == path:
                self._rerow(k)

    def _beep_changed(self, *a):
        try:
            self._sync_lc()
        except Exception:
            _log.debug("ignoriert", exc_info=True)
        if getattr(self, "_rr_job", None):
            self.after_cancel(self._rr_job)
        self._rr_job = self.after(1500, self._rerender_censored)   # warten, bis du fertig geschoben hast

    def _rerender_censored(self):
        self._rr_job = None
        jobs = [(p, c["source"], c["hits"]) for p, c in self.checks.items()
                if c.get("censored") and c.get("hits") and os.path.exists(c.get("source", "")) and p in self.playlist]
        if not jobs:
            return
        mode = self.cen_mode.get()
        snd = next((x["path"] for x in self.sounds if x["name"] == self.cen_sound.get()), None)
        if mode == "sound" and not snd:
            return
        freq, vol = self.cen_freq.get(), self.cen_vol.get() / 100
        self.status_txt.set(f"🧼 Aktualisiere Piepton in {len(jobs)} zensierten Song(s) …")

        def work():
            for out, src, hits in jobs:
                try:
                    censor_song(src, [tuple(h) for h in hits], mode, freq, vol, snd)
                    self.player.cache.pop(out, None)
                    self.hotq.put(("rerendered", out))
                except Exception as e:
                    self.hotq.put(("status", f"✖ {os.path.basename(out)}: {e}"))
            self.hotq.put(("status", f"✔ Piepton in {len(jobs)} zensierten Song(s) aktualisiert"))
        threading.Thread(target=work, daemon=True).start()

    def _censor_worker(self):
        while True:
            path, mode, freq, vol, snd_path = self.censorq.get()
            name = os.path.splitext(os.path.basename(path))[0]
            try:
                prog = lambda t: self.hotq.put(("status", f"🧼 {name[:30]}: " + t))
                lyr = _fetch_lyrics(_clean_title(name), sf.info(path).duration) or ""
                hits = find_bad_words(path, prog, lyr)
                if not hits:
                    self.hotq.put(("censor_none", path))
                    continue
                prog(f"ersetze {len(hits)} Wörter …")
                out = censor_song(path, hits, mode, freq, vol, snd_path)
                self.hotq.put(("censored", (path, out, hits, 0)))
            except Exception as e:
                self.hotq.put(("censor_failed", (path, str(e))))

    # ═════════════════════════════ Auto-Update ═════════════════════════════
    def check_updates(self, silent=True):
        if not silent:
            self.status_txt.set("🔄 Suche nach Updates …")

        def work():
            info = check_update()
            self.hotq.put(("update_found" if info else ("update_none" if not silent else "noop"), info))
        threading.Thread(target=work, daemon=True).start()

    def _do_update(self, info):
        self.status_txt.set(f"⬇ Installiere Update {info['version']} …")

        def work():
            try:
                install_update(info, lambda t: self.hotq.put(("status", t)))
                self.hotq.put(("update_done", info))
            except Exception as e:
                self.hotq.put(("error", f"Update fehlgeschlagen (deine Version bleibt unverändert):\n{e}"))
        threading.Thread(target=work, daemon=True).start()

    def _restart_app(self, save=True):
        if save:
            self._save()
        try:
            self._st_flush()            # sonst gehen beim Update-Neustart bis zu 60 s Statistik verloren
        except Exception:
            _log.debug("Statistik beim Neustart nicht gespeichert", exc_info=True)
        try:
            self.appcap.stop()
            self.dccap.stop()
            self.engine.stop()
        except Exception:
            _log.debug("ignoriert", exc_info=True)
        import subprocess
        self._dash_shutdown()
        _release_single()
        subprocess.Popen([sys.executable, os.path.join(BASE_DIR, "cleanvc.py"), "--restart"], cwd=BASE_DIR)
        self.destroy()

    # ═════════════════════════════ Übersicht (Dashboard), Taskleisten-Symbol, Benachrichtigungen ═════════════════════════════
    ACT_MAX = 30            # so viele Statusmeldungen merken (gezeigt werden die neuesten 6)

    def _dash_init(self):
        """Aktivitaeten-Liste + Taskleisten-Symbol vorbereiten (einmal im __init__)."""
        self.activity = []
        self.tray = None
        self._tray_last_note = 0.0
        self._really_quit = False
        # ✕ = im Hintergrund weiterlaufen (Standard ab 4.5.3, einmalig fuer alle eingeschaltet)
        self.tray_close = tk.BooleanVar(value=bool(self.cfg.get("tray_close", True)) if self.cfg.get("tray_v2") else True)
        self.status_txt.trace_add("write", lambda *a: self._act_push(self.status_txt.get()))
        self.after(900, self._tray_start)

    # ───────────── Letzte Aktivitäten ─────────────
    @staticmethod
    def _act_key(text):
        """Gleicher Anfang ohne Zahlen = gleiche Meldung (z. B. Download-Fortschritt 10 % -> 20 %)."""
        k = re.sub(r"^\[\d+/\d+\]\s*", "", text)
        k = re.split(r"\d", k)[0].strip()
        return k if len(k) >= 3 else text

    def _act_push(self, text, now=None):
        text = " ".join(str(text or "").split())
        if not text:
            return
        now = time.time() if now is None else now
        acts = self.activity
        if acts and (acts[-1][1] == text or (now - acts[-1][0] < 6 and self._act_key(acts[-1][1]) == self._act_key(text))):
            acts[-1] = (now, text)        # Fortschritt ersetzt die letzte Zeile statt die Liste zu fluten
        else:
            acts.append((now, text))
        del acts[:-self.ACT_MAX]

    def _act_lines(self, n=6):
        """Die neuesten n Meldungen (neueste zuerst) als (Uhrzeit, Text)."""
        return [(time.strftime("%H:%M", time.localtime(t)), txt) for t, txt in reversed(self.activity[-n:])]

    # ───────────── Werte für die Übersicht (ohne Tk-Widgets, testbar) ─────────────
    def _dash_proc(self):
        """CPU (% vom ganzen PC) und RAM (MB) von CleanVC selbst – oder None ohne psutil."""
        try:
            import psutil
        except Exception:
            return None
        pr = getattr(self, "_dash_ps", None)
        if pr is None:
            pr = self._dash_ps = psutil.Process()
            pr.cpu_percent(None)
        try:
            return pr.cpu_percent(None) / max(1, psutil.cpu_count() or 1), pr.memory_info().rss / 1048576
        except Exception:
            return None

    def _dash_values(self):
        pl, eng = self.player, self.engine
        muted = None                       # None = normale, gedaempfte Farbe
        v = {}
        cur = self.playlist[self.current] if 0 <= self.current < len(self.playlist) else None
        v["path"] = cur
        v["title"] = os.path.splitext(os.path.basename(cur))[0] if cur else "Nichts ausgewählt"
        v["song_status"], v["song_col"] = self._status_of(cur) if cur else ("Wähle einen Song unter „Musik“", muted)
        n, pos = pl.length or 0, pl.pos or 0
        v["frac"] = min(1.0, pos / n) if n else 0.0
        v["t_now"], v["t_len"] = fmt(pos / SR), fmt(n / SR)
        v["playing"] = bool(pl.playing)
        run = bool(eng.running)
        mic = bool(self.mic_on.get())
        out = re.sub(r"\s*\[[^\]]*\]\s*$", "", self.out_var.get() or "").strip()
        out_ok = "cable" in out.lower()
        guard, roblox = bool(self.rbx_guard.get()), self.target.get() == "roblox"
        bot = getattr(self, "wishbot", None)
        v["status"] = [
            ("mic", "🎙 Mikro", f"an · {int(self.vol_mic.get())} %" if mic else "aus", GREEN if mic else RED),
            ("out", "🔌 Ausgang", (out[:22] + ("…" if len(out) > 22 else "")) or "keins gewählt", GREEN if out_ok else ORANGE),
            ("mode", "🎮 Modus", "Roblox" if roblox else "Discord", muted),
            ("guard", "🛡 Roblox-Schutz", ("aktiv" if roblox else "an (nur Roblox)") if guard else "aus",
             GREEN if guard and roblox else (muted if guard else ORANGE)),
            ("conn", "● Verbindung", "läuft" if run else "aus", GREEN if run else RED),
            ("bot", "🤖 Discord-Bot", (bot.status if bot else "aus"),
             GREEN if (bot and bot.running) else muted),
        ]
        v["running"] = run
        fx = pl.fx
        fxn = fx.describe() if fx.active else ""
        fxn = fxn[:12] + "…" if len(fxn) > 13 else fxn
        v["filters"] = [("🔒 Jugendfrei", bool(self.lock.get())), ("🛡 Roblox-Regeln", bool(self.rbx_rules.get())),
                        ("🎙 Zensur Mikro", bool(self.lc_mic.get())), ("🎧 Zensur Spotify", bool(self.lc_app.get())),
                        ("💬 Zensur Discord", bool(self.lc_dc.get())), (("✨ " + fxn) if fxn else "✨ Kein Effekt", bool(fxn)),
                        ("🔇 Geräuschunterdrückung", bool(self.mic_ns.get()))]
        p = self._dash_proc()
        v["cpu"] = f"{p[0]:.1f} %" if p else "–"
        v["ram"] = f"{p[1]:.0f} MB" if p else "–"
        rings = [("Mikro", eng.mic_lc), ("Spotify", eng.app_ring), ("Discord", eng.dc_ring)]
        on = [(nm, r) for nm, r in rings if getattr(r, "enabled", False)]
        if on:
            v["asr"] = " · ".join(f"{nm}: {r.status}" for nm, r in on)
            bad = any(getattr(r, "slow", False) or getattr(r, "late", 0) or "Fehler" in str(r.status) for _, r in on)
            v["asr_col"] = ORANGE if bad else GREEN
        else:
            v["asr"], v["asr_col"] = ("bereit (Modell geladen)" if getattr(core, "_WHISPER", None) else "aus"), muted
        lv = float(eng.levels.get("out", 0.0)) if run else 0.0
        v["level"] = min(1.0, lv)
        db = 20 * np.log10(max(lv, 1e-6))
        v["level_txt"] = "–∞ dB" if db < -90 else f"{db:+.1f} dB".replace("-", "−")
        v["level_col"] = GREEN if db < -6 else (ORANGE if db < -1 else RED)
        v["clips"] = int(getattr(eng, "clips", 0))
        v["acts"] = self._act_lines(6)
        return v

    # ───────────── Seite: Übersicht ─────────────
    def _dash_card(self, parent, title, r, c, cs=1):
        T = self.T
        box = RoundBox.make(parent, T["panel"], radius=16, pad=16)
        box.grid(row=r, column=c, columnspan=cs, sticky="nsew", padx=(0 if c == 0 else 6, 0 if c + cs >= 3 else 6), pady=6)
        self.lbl(box, title.upper(), 8, bold=True, muted=True, bg=T["panel"]).pack(anchor="w", pady=(0, 10))
        return box

    def _page_dash(self, page):
        T = self.T
        self.header(page, "Übersicht", "Alles Wichtige auf einen Blick – was läuft, was an ist und was zuletzt passiert ist.", "🏠")
        area, inner = self.scroll_area(page)
        area.pack(fill="both", expand=True)
        g = tk.Frame(inner, bg=T["bg"])
        g.pack(fill="x", padx=(0, 12))
        for c in range(3):
            g.columnconfigure(c, weight=1, uniform="dash")
        dw = self._dw = {}
        P = T["panel"]
        # Jetzt läuft
        box = self._dash_card(g, "Jetzt läuft", 0, 0, 2)
        row = tk.Frame(box, bg=P)
        row.pack(fill="x")
        dw["cover"] = tk.Label(row, bg=P)
        dw["cover"].pack(side="left", padx=(0, 16))
        info = tk.Frame(row, bg=P)
        info.pack(side="left", fill="both", expand=True)
        dw["title"] = self.lbl(info, "", 14, bold=True, bg=P)
        dw["title"].pack(anchor="w", fill="x")
        dw["song_status"] = self.lbl(info, "", 9, muted=True, bg=P)
        dw["song_status"].pack(anchor="w", pady=(2, 10))
        pr = tk.Frame(info, bg=P)
        pr.pack(fill="x")
        dw["t_now"] = self.lbl(pr, "0:00", 8, muted=True, bg=P, width=5)
        dw["t_now"].pack(side="left")
        dw["prog"] = tk.Canvas(pr, height=8, bg=P, highlightthickness=0)
        dw["prog"].pack(side="left", fill="x", expand=True, padx=6)
        dw["t_len"] = self.lbl(pr, "0:00", 8, muted=True, bg=P, width=5, anchor="e")
        dw["t_len"].pack(side="left")
        ctl = tk.Frame(info, bg=P)
        ctl.pack(anchor="w", pady=(10, 0))
        self.btn(ctl, "⏮", self.prev_track, small=True, width=5).pack(side="left", padx=(0, 6))
        dw["play"] = self.btn(ctl, "▶  Play", self.play_pause, accent=True, small=True, width=12)
        dw["play"].pack(side="left", padx=(0, 6))
        self.btn(ctl, "⏭  Weiter", lambda: self.next_track(False), small=True, width=11).pack(side="left")
        # Status
        box = self._dash_card(g, "Status", 0, 2)
        dw["status"] = {}
        for key, name, _, _ in self._dash_values()["status"]:
            rr = tk.Frame(box, bg=P)
            rr.pack(fill="x", pady=1)
            self.lbl(rr, name, 9, muted=True, bg=P, width=14).pack(side="left")
            if key == "conn":
                dw["conn_btn"] = self.btn(rr, "Starten", self._dash_conn, small=True, width=9)
                dw["conn_btn"].pack(side="right")
            val = self.lbl(rr, "", 9, bold=True, bg=P)
            val.pack(side="left", fill="x", expand=True)
            dw["status"][key] = val
        # Aktive Filter
        box = self._dash_card(g, "Aktive Filter", 1, 0)
        chips = tk.Frame(box, bg=P)
        chips.pack(fill="x")
        dw["chips"] = []
        for i, (txt, on) in enumerate(self._dash_values()["filters"]):
            ch = tk.Label(chips, text=txt, font=(FONT, 8), padx=7, pady=4, anchor="w")
            ch.grid(row=i // 2, column=i % 2, columnspan=2 if i == 6 else 1, sticky="ew",
                    padx=(0, 0 if i % 2 or i == 6 else 6), pady=3)
            dw["chips"].append(ch)
        chips.columnconfigure(0, weight=1)
        chips.columnconfigure(1, weight=1)
        # System
        box = self._dash_card(g, "System", 1, 1)
        for key, name in (("cpu", "CPU (CleanVC)"), ("ram", "RAM (CleanVC)"), ("asr", "Spracherkennung")):
            rr = tk.Frame(box, bg=P)
            rr.pack(fill="x", pady=1)
            self.lbl(rr, name, 9, muted=True, bg=P, width=15).pack(side="left", anchor="n")
            dw[key] = self.lbl(rr, "–", 9, bold=True, bg=P, wraplength=170, justify="left")
            dw[key].pack(side="left", fill="x", expand=True)
        rr = tk.Frame(box, bg=P)
        rr.pack(fill="x", pady=(8, 0))
        self.lbl(rr, "Pegel ins Kabel", 9, muted=True, bg=P).pack(side="left")
        dw["level_txt"] = self.lbl(rr, "", 9, bold=True, bg=P, anchor="e")
        dw["level_txt"].pack(side="right")
        dw["level"] = tk.Canvas(box, height=8, bg=P, highlightthickness=0)
        dw["level"].pack(fill="x", pady=(4, 0))
        dw["clips"] = self.lbl(box, "", 8, muted=True, bg=P)
        dw["clips"].pack(anchor="w", pady=(4, 0))
        # Letzte Aktivitäten
        box = self._dash_card(g, "Letzte Aktivitäten", 1, 2)
        dw["acts"] = []
        for _ in range(6):
            rr = tk.Frame(box, bg=P)
            rr.pack(fill="x", pady=1)
            t = self.lbl(rr, "", 8, muted=True, bg=P, width=6)
            t.pack(side="left", anchor="n")
            m = self.lbl(rr, "", 8, bg=P, wraplength=210, justify="left")
            m.pack(side="left", fill="x", expand=True)
            dw["acts"].append((t, m))
        box.bind("<Configure>", lambda e, ms=[m for _, m in dw["acts"]]:
                 [m.config(wraplength=max(120, e.width - 60)) for m in ms], add="+")
        # Schnellzugriff
        box = self._dash_card(g, "Schnellzugriff", 2, 0, 3)
        qr = tk.Frame(box, bg=P)
        qr.pack(fill="x")
        for txt, cmd in (("🎙  Mikro an/aus", lambda: self._handle("mic", None)),
                         ("⏹  Alle Sounds stoppen", self.engine.sfx.stop),
                         ("⧉  Mini-Player", self.toggle_mini),
                         ("✏  Overlay bearbeiten", self.overlay_edit),
                         ("🩺  Diagnose", lambda: self._rebuild_keep("diag")),
                         ("🎚  Mischpult", lambda: self.show("mixer"))):
            self.btn(qr, txt, cmd, small=True).pack(side="left", padx=(0, 8), pady=2)
        self._dw_cover = object()
        self._dash_apply(self._dash_values())

    def _dash_conn(self):
        self.toggle_engine()
        self._dash_tick(once=True)

    def _dash_apply(self, v):
        T, dw = self.T, self._dw
        P = T["panel"]
        if v["path"] != self._dw_cover or not getattr(dw["cover"], "image", None):
            img = self.cover_img(v["path"], 112, v["title"] if v["path"] else "♪")
            if img:
                dw["cover"].config(image=img)
                dw["cover"].image = img
            self._dw_cover = v["path"]
        t = v["title"]
        dw["title"].config(text=t[:46] + ("…" if len(t) > 46 else ""))
        dw["song_status"].config(text=v["song_status"], fg=v["song_col"] or T["muted"])
        dw["t_now"].config(text=v["t_now"])
        dw["t_len"].config(text=v["t_len"])
        cv = dw["prog"]
        cv.delete("all")
        w = max(20, cv.winfo_width())
        cv.create_line(4, 4, w - 4, 4, fill=T["card"], width=5, capstyle="round")
        if v["frac"] > 0:
            cv.create_line(4, 4, 4 + (w - 8) * v["frac"], 4, fill=T["acc"], width=5, capstyle="round")
        want = "⏸  Pause" if v["playing"] else "▶  Play"
        if dw["play"]._text != want:
            dw["play"].config(text=want)
        for key, _, val, col in v["status"]:
            dw["status"][key].config(text=val, fg=col or T["fg"])
        want = "Stoppen" if v["running"] else "Starten"
        if dw["conn_btn"]._text != want:
            dw["conn_btn"].config(text=want)
        for ch, (txt, on) in zip(dw["chips"], v["filters"]):
            ch.config(text=txt, bg=_mix(P, GREEN, 0.20) if on else T["card"], fg=T["fg"] if on else T["muted"])
        dw["cpu"].config(text=v["cpu"])
        dw["ram"].config(text=v["ram"])
        dw["asr"].config(text=v["asr"], fg=v["asr_col"] or T["fg"])
        dw["level_txt"].config(text=v["level_txt"], fg=v["level_col"] if v["running"] else T["muted"])
        cv = dw["level"]
        cv.delete("all")
        w = max(20, cv.winfo_width())
        cv.create_rectangle(0, 0, w, 8, fill=T["card"], width=0)
        if v["level"] > 0:
            cv.create_rectangle(0, 0, int(w * v["level"]), 8, fill=v["level_col"], width=0)
        dw["clips"].config(text=("Verbindung aus – kein Pegel" if not v["running"] else
                                 (f"Übersteuert: {v['clips']}× (Mischpult zeigt mehr)" if v["clips"] else "Kein Übersteuern")),
                           fg=RED if v["running"] and v["clips"] else T["muted"])
        acts = v["acts"]
        for k, (tl, ml) in enumerate(dw["acts"]):
            if k < len(acts):
                tl.config(text=acts[k][0])
                txt = acts[k][1]
                ml.config(text=txt[:64] + ("…" if len(txt) > 64 else ""), fg=T["fg"] if k == 0 else T["muted"])
            else:
                tl.config(text="")
                ml.config(text="Noch nichts passiert." if k == 0 and not acts else "", fg=T["muted"])

    def _dash_tick(self, once=False):
        """Übersicht alle 500 ms auffrischen – nur solange sie sichtbar ist."""
        if not once:
            self._dash_job = None
        if self.page != "dash" or not getattr(self, "_dw", None):
            return
        try:
            if self._dw["title"].winfo_exists():
                self._dash_apply(self._dash_values())
        except (tk.TclError, AttributeError, KeyError):
            _log.debug("Übersicht", exc_info=True)
        if not once:
            self._dash_job = self.after(500, self._dash_tick)

    # ───────────── Taskleisten-Symbol (pystray, eigener Thread -> nur über self.hotq) ─────────────
    def _tray_actions(self):
        """(Text, Befehl für self.hotq) – None = Trennlinie."""
        return [("Öffnen", "show"), ("Play / Pause", "play"), ("Nächster Song", "next"), ("Mikro an/aus", "mic"),
                None, ("Beenden", "tray_quit")]

    def _tray_fire(self, cmd):
        self.hotq.put((cmd, None))       # nie direkt an Tk – der Tk-Thread holt es in _poll ab

    def _tray_image(self):
        ico = os.path.join(BASE_DIR, "CleanVC.ico")
        try:
            if os.path.exists(ico):
                return Image.open(ico).convert("RGBA").resize((64, 64))
        except Exception:
            _log.debug("ignoriert", exc_info=True)
        im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.ellipse([2, 2, 62, 62], fill=(29, 185, 84, 255))
        d.ellipse([16, 36, 30, 48], fill="black")         # Note
        d.rectangle([27, 14, 31, 42], fill="black")
        d.polygon([(31, 14), (46, 20), (46, 26), (31, 21)], fill="black")
        return im

    def _tray_start(self):
        if self.tray is not None or Image is None:
            return
        try:
            import pystray
        except Exception:
            # Paket fehlt (z. B. nach Update ohne Neuinstallation) -> im Hintergrund nachinstallieren
            if not getattr(self, "_tray_pip_tried", False):
                self._tray_pip_tried = True

                def inst():
                    try:
                        core._pip("pystray")
                        import importlib
                        importlib.invalidate_caches()
                        self.hotq.put(("tray_retry", None))
                    except Exception:
                        _log.info("pystray konnte nicht installiert werden", exc_info=True)
                threading.Thread(target=inst, daemon=True).start()
            return
        try:
            items = []
            for a in self._tray_actions():
                if a is None:
                    items.append(pystray.Menu.SEPARATOR)
                else:
                    items.append(pystray.MenuItem(tr(a[0]), (lambda c: lambda icon, item: self._tray_fire(c))(a[1]),
                                                  default=a[1] == "show"))
            self.tray = pystray.Icon("CleanVC", self._tray_image(), "CleanVC", pystray.Menu(*items))
            threading.Thread(target=self.tray.run, daemon=True, name="tray").start()
        except Exception:
            _log.warning("Taskleisten-Symbol konnte nicht starten", exc_info=True)
            self.tray = None

    def _tray_stop(self):
        t, self.tray = getattr(self, "tray", None), None
        if t is not None:
            try:
                t.stop()
            except Exception:
                _log.debug("ignoriert", exc_info=True)

    def _dash_shutdown(self):
        """Beim echten Beenden/Neustart: Taskleisten-Symbol weg, Übersicht-Takt stoppen."""
        self._tray_stop()
        job, self._dash_job = getattr(self, "_dash_job", None), None
        if job:
            try:
                self.after_cancel(job)
            except Exception:
                _log.debug("ignoriert", exc_info=True)

    def _tray_notify(self, msg):
        t = getattr(self, "tray", None)
        if t is None or not getattr(t, "HAS_NOTIFICATION", True):
            return False
        try:
            t.notify(tr(msg), "CleanVC")
            return True
        except Exception:
            _log.debug("ignoriert", exc_info=True)
            return False

    def _tray_hide(self):
        """Schließen-Knopf: bei Einstellung "in die Taskleiste" nur verstecken. True = versteckt."""
        if not self.tray_close.get():
            return False
        self._save()
        if getattr(self, "tray", None) is None:
            self.iconify()            # kein Symbol neben der Uhr moeglich -> wenigstens minimiert weiterlaufen
            return True
        self.withdraw()
        if not self.cfg.get("tray_hint"):
            self.cfg["tray_hint"] = True
            self._tray_notify("CleanVC läuft unten rechts weiter. Rechtsklick auf das Symbol → Beenden.")
        return True

    def _quit_app(self):
        self._really_quit = True
        self._close()

    def _is_foreground(self):
        try:
            if self.state() in ("iconic", "withdrawn"):
                return False
            if sys.platform == "win32":
                import ctypes
                u = ctypes.windll.user32
                fg = u.GetForegroundWindow()
                own = int(self.wm_frame(), 16)
                return fg == own or u.GetAncestor(fg, 3) == own      # 3 = GA_ROOTOWNER (auch eigene Dialoge)
            return self.focus_displayof() is not None
        except Exception:
            return True

    def _notify_bg(self, cmd, arg):
        """Kleine Windows-Benachrichtigung, wenn CleanVC gerade nicht vorne ist."""
        if cmd not in ("yt_done", "update_done") or self._is_foreground():
            return
        now = time.time()
        if cmd == "yt_done":
            if now - self._tray_last_note < 10:          # Playlist-Download: nicht bei jedem Song melden
                return
            msg = "⬇ Download fertig: " + str(arg[1])[:80]
        else:
            msg = f"🔄 Update auf Version {arg.get('version', '?')} installiert."
        if self._tray_notify(msg):
            self._tray_last_note = now

    # ═════════════════════════════ Hotkeys & Update-Schleife ═════════════════════════════
    KEY_ACTIONS = [("play", "Play / Pause", "f9"), ("next", "Nächster Song", "f10"), ("prev", "Vorheriger Song", "f7"),
                   ("mic", "Mikro an/aus", "f8"), ("ov_edit", "Overlay bearbeiten / verschieben", "f6"),
                   ("stopsfx", "Alle Sounds stoppen", ""), ("show", "CleanVC nach vorne holen", "")]

    def keymap(self):
        km = dict((k, d) for k, _, d in self.KEY_ACTIONS)
        km.update(self.cfg.get("keys", {}))
        return km

    def _hotkeys(self):
        if not keyboard:
            return
        for h in getattr(self, "_main_hk", []):
            try:
                keyboard.remove_hotkey(h)
            except Exception:
                _log.debug("ignoriert", exc_info=True)
        self._main_hk = []
        for act, key in self.keymap().items():
            if not key:
                continue
            try:
                # F-Tasten werden "geschluckt" (gehen nicht ans Spiel), Kombis nicht
                sup = key.startswith("f") and key[1:].isdigit()
                self._main_hk.append(keyboard.add_hotkey(key, lambda c=act: self.hotq.put((c, None)), suppress=sup))
            except Exception:
                _log.debug("ignoriert", exc_info=True)
        self._sound_hotkeys()
        self._ptt_hook()

    def set_action_key(self, act, label):
        def done(k):
            if k in ("esc", "escape"):
                return
            keys = dict(self.cfg.get("keys", {}))
            for a, v in list(self.keymap().items()):      # Taste war schon belegt -> dort entfernen
                if v == k and a != act:
                    keys[a] = ""
            keys[act] = k
            self.cfg["keys"] = keys
            self._hotkeys()
            self._save()
            self._rebuild_keep("extra")
        self._ask_key(f"Taste für „{label}“", done)

    def clear_action_key(self, act):
        keys = dict(self.cfg.get("keys", {}))
        keys[act] = ""
        self.cfg["keys"] = keys
        self._hotkeys()
        self._save()
        self._rebuild_keep("extra")

    def reset_keys(self):
        self.cfg["keys"] = {}
        self._hotkeys()
        self._save()
        self._rebuild_keep("extra")

    def _rebuild_keep(self, tab):
        self.set_tab.set(tab)
        self._build_ui()
        self.show("settings")

    def _sound_hotkeys(self):
        """Eigene Tasten fuer Soundboard-Sounds (funktionieren auch im Spiel)."""
        if not keyboard:
            return
        for h in getattr(self, "_snd_hk", []):
            try:
                keyboard.remove_hotkey(h)
            except Exception:
                _log.debug("ignoriert", exc_info=True)
        self._snd_hk = []
        for snd in self.sounds:
            k = snd.get("key")
            if k:
                try:
                    self._snd_hk.append(keyboard.add_hotkey(k, lambda p=snd["path"]: self.hotq.put(("sound", p)),
                                                            suppress=False))
                except Exception:
                    _log.debug("ignoriert", exc_info=True)

    def _ptt_hook(self):
        if not keyboard:
            return
        for h in getattr(self, "_ptt_h", []):
            try:
                keyboard.unhook(h)
            except Exception:
                _log.debug("ignoriert", exc_info=True)
        self._ptt_h = []
        k = self.ptt_key.get()
        if not k:
            return
        try:
            self._ptt_h = [keyboard.on_press_key(k, lambda e: setattr(self.engine, "ptt_down", True), suppress=False),
                           keyboard.on_release_key(k, lambda e: setattr(self.engine, "ptt_down", False), suppress=False)]
        except Exception:
            _log.debug("ignoriert", exc_info=True)

    def _ask_key(self, title, on_key):
        """Kleines Fenster: naechste gedrueckte Taste(nkombination) aufnehmen."""
        if not keyboard:
            messagebox.showinfo(APP, "Tasten gehen nicht – das Paket „keyboard“ fehlt.")
            return
        T = self.T
        w = tk.Toplevel(self)
        w.title(title)
        w.configure(bg=T["panel"])
        w.transient(self)
        w.geometry(f"+{self.winfo_rootx() + 420}+{self.winfo_rooty() + 260}")
        self.lbl(w, title, 13, bold=True, bg=T["panel"]).pack(padx=24, pady=(18, 6))
        info = self.lbl(w, "Drück jetzt die Taste oder Kombination (z. B. Strg+1) …", 9, muted=True, bg=T["panel"])
        info.pack(padx=24, pady=(0, 18))

        def work():
            try:
                k = keyboard.read_hotkey(suppress=False)
            except Exception:
                k = ""
            self.hotq.put(("key_read", (w, k, on_key)))
        threading.Thread(target=work, daemon=True).start()

    def set_sound_key(self, i):
        snd = self.sounds[i]

        def done(k):
            if k in ("esc", "escape"):
                return
            for x in self.sounds:
                if x.get("key") == k:
                    x.pop("key", None)
            keys = dict(self.cfg.get("keys", {}))
            for a, v in self.keymap().items():
                if v == k:
                    keys[a] = ""
            self.cfg["keys"] = keys
            self._hotkeys()
            snd["key"] = k
            self._sound_hotkeys()
            self._render_sounds()
            self._save()
            self.status_txt.set(f"⌨ {snd['name']} → {k}")
        self._ask_key(f"Taste für „{snd['name'][:30]}“", done)

    def set_ptt_key(self):
        def done(k):
            if k in ("esc", "escape"):
                return
            self.ptt_key.set(k)
            self._ptt_hook()
            self._save()
            if hasattr(self, "ptt_key_btn") and self.ptt_key_btn.winfo_exists():
                self.ptt_key_btn.config(text=f"Taste: {k}")
        self._ask_key("Push-to-Talk-Taste", done)

    def _poll(self):
        """Haupt-Takt (60 ms). Ein Fehler in einem Teil darf die Neuplanung NIE verhindern (sonst haengt die App)."""
        try:
            self._poll_body()
        except Exception:
            now = time.time()
            if now - getattr(self, "_poll_err_t", 0.0) > 30:          # Log nicht alle 60 ms fluten
                self._poll_err_t = now
                _log.warning("Fehler im Haupt-Takt", exc_info=True)
        finally:
            try:
                self.after(60, self._poll)
            except tk.TclError:
                pass                # Fenster schon zu

    def _poll_body(self):
        T = self.T
        while not self.hotq.empty():
            cmd, arg = self.hotq.get()
            try:
                self._handle(cmd, arg)
            except Exception:
                traceback.print_exc()
        if self.player.ended:
            self.player.ended = False
            self._hist_tick(ended=True)
            if self.sleep_after_song:
                self.set_sleep(None)
                self.status_txt.set("⏾ Song zu Ende – Musik gestoppt. Gute Nacht 🌙")
            else:
                self.next_track(True)
        pl = self.player
        if (pl.crossfade > 0 and pl.playing and pl.full and pl.xf is None and pl.data is not None
                and (pl.end_at or len(pl.data)) - pl.pos < pl.crossfade * SR):
            if getattr(self, "_xf_for", None) != self.current:
                self._xf_for = self.current
                self.next_track(True)       # naechsten Song schon starten -> weicher Uebergang
        self._karaoke_tick()
        self._overlay_tick()
        self._sleep_tick()
        self._stats_tick()
        self._st_tick()
        self._hist_tick()
        self._f_game = self.game_detect.get()            # fuer Hintergrund-Threads (Tk-Variablen nur im Haupt-Thread lesen)
        self._f_dc = self.dc_status.get()
        self._f_appid = self.dc_appid.get().strip()
        if getattr(self, "_tick", 0) % 20 == 0:
            self._presence_tick()
        self._tick = getattr(self, "_tick", 0) + 1
        rem = getattr(self, "remote", None)
        if getattr(self, "_remote_cache", None) is not None and rem is not None and rem.httpd and (self._tick % 8 == 0 or not self._remote_cache["v"]):
            try:
                self._remote_cache["v"] = self._remote_state()
            except Exception:
                _log.debug("ignoriert", exc_info=True)
        if self._tick % 8 == 4 and getattr(self, "wishbot", None) is not None:
            extras.wish_tick(self)
        n = self.player.length
        pos = self.player.pos
        try:
            w = self.prog.winfo_width()
            self.prog.delete("all")
            self.prog.create_line(5, 7, w - 5, 7, fill=_mix(self._pb_bg, T["fg"], 0.12), width=5, capstyle="round")
            if n:
                x = 5 + (w - 10) * min(1, pos / n)
                self.prog.create_line(5, 7, x, 7, fill=T["acc"], width=5, capstyle="round")
                self.prog.create_oval(x - 6, 1, x + 6, 13, fill="#ffffff", outline="")
            self.t_now.config(text=fmt(pos / SR))
            self.t_len.config(text=fmt(n / SR))
            if self.player.playing != getattr(self, "_play_state", None):
                self._draw_play()
            run = self.engine.running
            self.conn_lbl.config(text="● Verbindung läuft" if run else "● Verbindung aus", fg=GREEN if run else RED)
            self.meter.delete("all")
            p = min(1.0, self.engine.peak) if run else 0
            mw = self.meter.winfo_width()
            self.meter.create_rectangle(0, 0, int(mw * p), 6, fill=GREEN if p < 0.7 else (ORANGE if p < 0.9 else RED), width=0)
            if self.page == "sounds":
                self._refresh_tiles()
            if self.page in ("app", "settings", "mic"):
                for w, ring in (("app", self.engine.app_ring), ("dc", self.engine.dc_ring), ("mic", self.engine.mic_lc)):
                    lb = getattr(self, "lc_lbl_" + w, None)
                    if lb is not None and lb.winfo_exists() and ring.enabled:
                        txt = "Live-Zensur: " + ring.status + (f" · {ring.count} Wörter überpiept" if ring.count else "")
                        if ring.filling:
                            txt = "Live-Zensur startet – Ton kommt in ein paar Sekunden …"
                        lb.config(text=txt, fg=ORANGE if (ring.slow or ring.late or "Fehler" in ring.status) else GREEN)
                    elif lb is not None and lb.winfo_exists():
                        lb.config(text="" if w == "mic" else
                                  "Schimpfwörter werden live überpiept (Roblox hört alles ~5 s später, du nicht).",
                                  fg=self.T["muted"])
            if self.engine.dc_on and self.page == "app" and hasattr(self, "dc_state") and self.dc_state.winfo_exists():
                import time as _t
                fresh = _t.time() - self.dccap.last_data < 1.5
                bars = "▮" * min(10, int(self.dccap.level * 60))
                self.dc_state.config(text=("🔊 Ton von Discord kommt an  " + bars) if fresh else
                                     "läuft – warte auf Ton von Discord (redet dein Freund gerade?)",
                                     fg=GREEN if fresh else ORANGE)
            if self.page == "mic" and hasattr(self, "mic_meter"):
                mm = self.mic_meter
                mm.delete("all")
                lv = min(1.0, self.engine.mic_proc.level * 1.5) if run else 0
                w = mm.winfo_width()
                mm.create_rectangle(0, 0, int(w * lv), 16, fill=GREEN if lv < 0.6 else (ORANGE if lv < 0.85 else RED), width=0)
                for f in (0.6, 0.85):
                    mm.create_line(int(w * f), 0, int(w * f), 16, fill=T["panel"])
                self._mic_studio_tick()
        except tk.TclError:
            pass

    def _handle(self, cmd, arg):
        self._notify_bg(cmd, arg)
        if cmd == "mic":
            self.mic_on.set(not self.mic_on.get())
            self.engine.mic_on = self.mic_on.get()
        elif cmd == "play":
            self.play_pause()
        elif cmd == "next":
            self.next_track(False)
        elif cmd == "prev":
            self.prev_track()
        elif cmd == "status":
            self.status_txt.set(arg)
        elif cmd == "version_fixed":
            self._apply_version_fix(*arg)
        elif cmd == "version_fix_failed":
            getattr(self, "_fixing", set()).discard(arg)
        elif cmd == "tray_retry":
            self._tray_start()
        elif cmd == "cable_test":
            ok, db, txt = arg
            lvl = f"\n\n(Pegel am Kabel: {db:.0f} dB)" if db is not None else ""
            if ok:
                self.status_txt.set("🔌 Kabel funktioniert ✓")
                messagebox.showinfo(APP, txt + lvl + "\n\nWenn Roblox/Discord trotzdem nichts hören:\n"
                                    "• Dort als Mikrofon „CABLE Output“ wählen (nicht „Standard“).\n"
                                    "• Roblox: Einstellungen → Mikrofon-Gerät; danach Roblox neu starten.\n"
                                    "• Discord: Sprachaktivierung-Empfindlichkeit runter oder auf Push-to-Talk.")
            else:
                self.status_txt.set("🔌 Kabel-Test: kein Ton angekommen")
                messagebox.showwarning(APP, txt + lvl + "\n\nSo behebst du das meistens:\n"
                                       "1. Windows-Sound (mmsys.cpl) → Aufnahme → „CABLE Output“: aktiviert? nicht stumm? "
                                       "Pegel auf 100?\n"
                                       "2. Dort Eigenschaften → Erweitert: 48000 Hz einstellen, Haken bei „Exklusiver Modus“ "
                                       "beide raus.\n"
                                       "3. Windows-Einstellungen → Datenschutz → Mikrofon: Zugriff für Apps erlauben.\n"
                                       "4. PC neu starten (VB-Cable braucht das nach der Installation).\n"
                                       "5. Danach hier nochmal „Testen“.")
        elif cmd == "loaded":
            self.status_txt.set("")
        elif cmd == "rec_done":
            self._rec_finish(*arg)
        elif cmd == "error":
            self.status_txt.set("✖ Fehler")
            messagebox.showerror(APP, arg[:800])
        elif cmd == "diag_status":
            self.diag_status = "🩺 " + arg
            self._render_diag()
        elif cmd == "diag_done":
            self._diag_busy = False
            self.diag_result = arg
            self._render_diag()
            self._render_assist()          # Hilfe nutzt die Diagnose-Ergebnisse
            bad = sum(c.status in ("err", "warn") for c in arg)
            self.status_txt.set("🩺 Diagnose fertig – " + (f"{bad} Hinweis(e)" if bad else "alles in Ordnung"))
        elif cmd == "wish":
            extras.wish_received(self, arg)
        elif cmd == "wish_owner":
            extras.wish_owner_learned(self, arg)
        elif cmd == "join":
            if self.join_on.get():
                self._play_join_sound(arg)
        elif cmd == "yt_done" and arg[2].startswith("wish:"):
            extras.wish_done(self, *arg)
        elif cmd == "yt_done":
            path, title, target = arg
            if target == "sound":
                self.sounds.append(dict(name=title[:60], path=path))
                self._board_add_new(title[:60])
                self._render_sounds()
                self.status_txt.set("✔ Im Soundboard: " + title)
            elif target.startswith("pl:"):
                name = target[3:]
                self._add([path], to_view=False)
                l = self.playlists.setdefault(name, [])
                if path not in l:
                    l.append(path)
                self._render_songs()
                self._save()
                self.status_txt.set(f"✔ In „{name}“: " + title)
            else:
                self._add([path])
                self.status_txt.set("✔ Geladen: " + title)
        elif cmd == "recs":
            self._recs_show(*arg)
        elif cmd == "checked":
            path, res = arg
            old = self.checks.get(path) or {}
            if not old.get("manual") and not old.get("censored"):
                self.checks[path] = res
                self._save_checks()
            for k, p in enumerate(self.playlist):
                if p == path:
                    self._rerow(k)
                    if self.lock.get() and res.get("flag") is True and k == self.current and self.player.playing:
                        self.player.playing = False
                        self.status_txt.set("🔒 Gestoppt – nicht jugendfrei: " + res.get("why", ""))
            self._update_count()
            self._maybe_auto_censor(path)
        elif cmd == "cover":
            self.imgs = {k: v for k, v in self.imgs.items() if k[0] != arg}
            for k, p in enumerate(self.playlist):
                if p == arg:
                    self._rerow(k)
                    if k == self.current:
                        self._update_playerbar_info()
        elif cmd == "update_found":
            notes = arg.get("notes", "")
            if messagebox.askyesno(APP, f"🔄 Neue Version {arg['version']} verfügbar (du hast {VERSION}).\n\n"
                                        f"{notes}\n\nJetzt aktualisieren? (dauert nur ein paar Sekunden)"):
                self._do_update(arg)
        elif cmd == "update_none":
            self.status_txt.set(f"✔ Du hast die neueste Version ({VERSION})")
        elif cmd == "update_done":
            messagebox.showinfo(APP, f"✔ Update auf Version {arg['version']} installiert. CleanVC startet jetzt neu.")
            self._restart_app()
        elif cmd == "noop":
            pass
        elif cmd == "tray_quit":
            self._quit_app()
        elif cmd == "rerendered":
            if 0 <= self.current < len(self.playlist) and self.playlist[self.current] == arg and self.player.playing:
                frac = self.player.pos / max(1, self.player.length)     # laufenden Song an gleicher Stelle neu laden
                src = (self.checks.get(arg) or {}).get("source")

                def reload(p=arg, f=frac, s=src):
                    if self.player.load(p, alt_path=s):
                        self.player.seek(f)
                threading.Thread(target=reload, daemon=True).start()
        elif cmd == "censor_failed":
            src, err = arg
            self.censoring.discard(src)
            self.status_txt.set("✖ Zensieren fehlgeschlagen")
            messagebox.showerror(APP, "Zensieren fehlgeschlagen:\n" + err[:500])
            for k, p in enumerate(self.playlist):
                if p == src:
                    self._rerow(k)
        elif cmd == "cen_hit":
            self._add_cen_log(*arg)
        elif cmd == "censored":
            src, out, hits, idx = arg
            n = len(hits)
            for h in hits[:40]:
                self._add_cen_log("Song: " + os.path.splitext(os.path.basename(src))[0][:22],
                                  str(h[2]) if len(h) > 2 else "?")
            self.censoring.discard(src)
            self.checks[out] = dict(flag=False, censored=True, source=src, hits=[list(h) for h in hits],
                                    why=(f"von dir zensiert: {n} Wörter ersetzt" if idx == "manual" else
                                         f"zensiert: {n} Wörter ersetzt (Erkennung nicht 100 % garantiert)"))
            self.player.cache.pop(out, None)
            self._save_checks()
            try:
                shutil.copy2(core._cover_file(src), core._cover_file(out))
            except Exception:
                _log.debug("ignoriert", exc_info=True)
            pos = self.playlist.index(src) + 1 if src in self.playlist else None
            self._add([out], at=pos, to_view=False)
            self._sync_censored_playlists()
            self.status_txt.set(f"🧼 Fertig: {n} Wörter ersetzt – die zensierte Version steht direkt unter dem Original")
        elif cmd == "censor_none":
            self.censoring.discard(arg)
            for k, p in enumerate(self.playlist):
                if p == arg:
                    self._rerow(k)
            self.status_txt.set("🧼 Keine Schimpfwörter gefunden.")
            messagebox.showinfo(APP, "Es wurden keine Wörter zum Überpiepen gefunden – auch nicht im Songtext.\n\n"
                                     "Bei Songs in anderen Sprachen (z. B. Koreanisch) erkennt die Spracherkennung "
                                     "englische Wörter manchmal nicht. Dann kannst du im Menü ⋮ → „Songtext ansehen / "
                                     "zensieren“ das Wort selbst anklicken und zensieren, oder den Song als "
                                     "Roblox-sicher markieren.")
        elif cmd == "apps":
            vals = [f"{n} (PID {p})" for p, n in arg]
            self.app_combo.config(values=vals)
            if vals and not self.app_sel.get():
                pick = next((v for v in vals if "spotify" in v.lower()), vals[0])
                self.app_sel.set(pick)
            self.app_state.config(text=f"{len(vals)} App(s) gefunden" if vals else
                                  "keine App gefunden – spielt gerade etwas Ton ab?")
        elif cmd == "game":
            self._on_game(arg)
        elif cmd == "ov_edit":
            self.overlay_edit()
        elif cmd == "stopsfx":
            self.engine.sfx.stop()
        elif cmd == "show":
            self.deiconify()
            self.lift()
            self.focus_force()
        elif cmd == "remote_qr":
            if getattr(self, "remote_qr", None) is not None and self.remote_qr.winfo_exists() and ImageTk:
                ph = ImageTk.PhotoImage(arg)
                self.remote_qr.config(image=ph)
                self.remote_qr.image = ph
        elif cmd == "spotify_ok":
            name, tracks = arg
            base, k = name, 2
            while name in self.playlists and self.playlists[name]:
                name, k = f"{base} {k}", k + 1
            self.playlists.setdefault(name, [])
            self._save()
            if messagebox.askyesno(APP, f"🎧 „{name}“: {len(tracks)} Songs gefunden.\n\nAlle laden und als Playlist anlegen? "
                                        f"(dauert etwa {max(1, len(tracks) // 4)} Min.)"):
                self.view = name
                self.show("music")
                self._render_songs()
                self._yt_jobs([(t, "pl:" + name) for t in tracks])
        elif cmd == "remote":
            extras.remote_handle(self, *arg)
        elif cmd == "kara_lyrics":
            path, d = arg
            w = getattr(self, "kara", None)
            if w is not None and w.winfo_exists() and w.k_path == path:
                w.k_lines = [tuple(x) for x in (d.get("synced") or [])]
                w.k_i = None
                if not w.k_lines:
                    w.k_cur.config(text="Kein zeitgenauer Songtext gefunden 😕")
                    w.k_next.config(text=(d.get("plain") or "")[:120])
        elif cmd == "sound":
            k = next((n for n, x in enumerate(self.sounds) if x["path"] == arg), None)
            if k is not None:
                self.play_sound(k)
        elif cmd == "key_read":
            w, k, cb = arg
            try:
                w.destroy()
            except Exception:
                _log.debug("ignoriert", exc_info=True)
            if k:
                cb(k)
        elif cmd == "dc_started":
            ok, err = arg
            if ok:
                self.engine.dc_on = True
                self.cfg["dc_on"] = True
            else:
                messagebox.showerror(APP, "Discord-Call konnte nicht weitergegeben werden:\n" + (err or "unbekannt"))
            self._dc_ui_state()
        elif cmd == "app_started":
            if arg:
                self.engine.app_on = True
            else:
                messagebox.showerror(APP, "App-Sound konnte nicht gestartet werden:\n" + (self.appcap.error or "unbekannt"))
            self._app_ui_state()

    def _close(self):
        if not self._really_quit and self._tray_hide():
            return                    # nur in die Taskleiste versteckt
        self._dash_shutdown()
        _update_confirmed()           # sauber gestartet und geschlossen -> Update hat funktioniert
        if getattr(self, "ovm", None):
            self.ovm.save()
        self._save()
        self._st_flush()
        if getattr(self, "remote", None):
            self.remote.stop()
        try:
            self.appcap.stop()
            self.dccap.stop()
            self.engine.stop()
        except Exception:
            _log.debug("ignoriert", exc_info=True)
        self.destroy()


# ── Nur eine CleanVC gleichzeitig (sonst kommt die Stimme doppelt ins Kabel) ──
_SINGLE_PORT = 47819
_single_sock = None


def _claim_single():
    """True = wir sind die einzige CleanVC. Sonst wird die offene nach vorne geholt."""
    global _single_sock
    import socket
    tries = 40 if "--restart" in sys.argv else 1   # beim Update-Neustart kurz warten, bis die alte zu ist
    for i in range(tries):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.bind(("127.0.0.1", _SINGLE_PORT))
            s.listen(2)
            _single_sock = s
            return True
        except OSError:
            s.close()
            if i < tries - 1:
                time.sleep(0.15)
    try:
        with socket.create_connection(("127.0.0.1", _SINGLE_PORT), timeout=1.5) as c:
            c.sendall(b"show")
    except OSError:
        pass
    return False


def _release_single():
    global _single_sock
    try:
        if _single_sock:
            _single_sock.close()
    except Exception:
        _log.debug("ignoriert", exc_info=True)
    _single_sock = None


def _single_listener(app):
    s = _single_sock
    if not s:
        return

    def loop():
        while _single_sock is s:
            try:
                c, _ = s.accept()
                with c:
                    if c.recv(16).startswith(b"show"):
                        app.hotq.put(("show", None))
            except OSError:
                return
    threading.Thread(target=loop, daemon=True).start()


def main():
    if not _claim_single():
        sys.exit(0)
    try:
        _app = App()
        _single_listener(_app)
        _app.after(15000, _update_confirmed)
        _app.mainloop()
    except Exception:
        _log.exception("Absturz")
        with open(os.path.join(BASE_DIR, "crash_log.txt"), "w", encoding="utf-8") as f:
            traceback.print_exc(file=f)
        raise


def _update_confirmed():
    """Die App laeuft sauber -> das Update auf DIESE Version ist bestaetigt (kein Zuruecksetzen mehr).
    Eine Markierung fuer eine NEUERE Version (gerade erst heruntergeladen) bleibt liegen."""
    f = os.path.join(BASE_DIR, "update_pending.json")
    try:
        with open(f, encoding="utf-8") as fh:
            ver = json.load(fh).get("version")
    except FileNotFoundError:
        return
    except Exception:
        ver = core.VERSION
    if ver != core.VERSION:
        return
    try:
        os.remove(f)
        _log.info("Update bestätigt – Version %s läuft", core.VERSION)
    except Exception:
        _log.warning("Update-Markierung konnte nicht gelöscht werden", exc_info=True)


if __name__ == "__main__":
    main()
