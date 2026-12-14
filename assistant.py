"""
CleanVC – Einstellungs-Hilfe (🧭 Hilfe).

Regelbasiert, ohne Internet und ohne Sprachmodell: Der Nutzer waehlt ein Problem (oder tippt es ein),
die Hilfe schaut sich die aktuellen Einstellungen an und gibt eine Erklaerung + konkrete Vorschlaege.
Vorschlaege koennen eine Aktion haben ("Übernehmen"-Knopf) – geaendert wird erst nach dem Klick (in der App).

state (dict, alle Schluessel optional):
  running, mic_on, mic_vol, music_vol, mon, mon_vol, mon_voice, out, target ("roblox"/"discord"),
  rbx_guard, rbx_rules, auto_censor, lc_app, lc_dc, lc_mic, lc_speed, cen_sens, cen_mode, cen_vol,
  hear_beep, mic_ns, stable, boost, duck, diag ([(status, titel, detail)] aus dem Diagnosezentrum)
"""
import re
import unicodedata

# Aktionen, die die App ausfuehren darf: name -> Knopf-Text
ACTIONS = {
    "start": "Verbindung starten",
    "music_vol": "Musik-Lautstärke setzen",
    "mon_vol": "Mithör-Lautstärke setzen",
    "mic_vol": "Mikro-Lautstärke setzen",
    "mic_on": "Mikro einschalten",
    "mon_off": "Mithören ausschalten",
    "mon_voice_off": "Eigene Stimme mithören aus",
    "mic_ns": "Rauschunterdrückung an",
    "stable": "Stabiler Modus an",
    "boost_off": "Boost aus",
    "rbx_guard": "Roblox-Schutz an",
    "rbx_rules": "Roblox-Regeln an",
    "auto_censor": "Automatisch zensieren an",
    "lc_mic": "Mikro live zensieren an",
    "lc_app": "Spotify live zensieren an",
    "cen_sens": "Empfindlichkeit ändern",
    "cen_mode": "Ersetzen durch … ändern",
    "cen_vol": "Piepton lauter",
    "lc_speed": "Live-Zensur auf „Genau“",
    "target": "Auf Discord umstellen",
    "diagnose": "Diagnose starten",
    "update": "Nach Updates suchen",
    "open_tab": "Einstellung öffnen",
}

# (Schluessel, Titel, Stichwoerter) – Stichwoerter klein und ohne Umlaut-Punkte (werden gefaltet verglichen)
PROBLEMS = [
    ("double", "Freunde hören mich doppelt",
     ["doppelt", "zweimal", "2 mal", "2x", "echo", "hall", "double", "twice", "zweifach", "wiederholt"]),
    ("music_quiet", "Musik zu leise für Freunde",
     ["leise", "zu leise", "hort man kaum", "kaum", "quiet", "lauter", "musik leise"]),
    ("no_monitor", "Ich höre die Musik nicht",
     ["ich hore", "hore nichts", "hor nichts", "hore die musik nicht", "selbst nicht", "kopfhorer", "mithoren", "i cant hear"]),
    ("beep_discord", "Piepton kommt nicht an (Discord)",
     ["piep", "beep", "piepton", "krisp", "discord piep", "ton kommt nicht"]),
    ("missed_word", "Schimpfwort wurde nicht gepiept",
     ["nicht gepiept", "durchgerutscht", "schimpfwort", "nicht zensiert", "zensur geht nicht", "verpasst",
      "nicht erkannt", "rutscht"]),
    ("noise", "Freunde hören Rauschen",
     ["rauschen", "rauscht", "knacken", "knackt", "knacksen", "brummen", "stottert", "verzerrt", "noise", "kratzt",
      "abgehackt", "robot"]),
    ("rbx_ban", "Voice-Chat in Roblox gesperrt",
     ["gesperrt", "sperre", "gebannt", "ban", "banned", "suspended", "voice chat weg", "vc weg", "vc sperre"]),
    ("silent", "Freunde hören gar nichts",
     ["horen mich nicht", "hort mich nicht", "horen nichts", "gar nichts", "stumm", "kein ton", "hort keiner",
      "nobody hears"]),
    ("update", "Update klappt nicht",
     ["update", "aktualisier", "neue version", "updaten"]),
    ("school_wifi", "Schul-WLAN blockiert",
     ["schule", "schul", "wlan", "wifi", "internat", "blockiert", "gesperrtes netz", "youtube geht nicht",
      "kein internet", "netz"]),
]
TITLES = {k: t for k, t, _ in PROBLEMS}


def _fold(t):
    t = unicodedata.normalize("NFKD", (t or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w ]", " ", t).split())


def match_problem(text):
    """Freitext oder Titel -> Problem-Schluessel (oder None). Einfaches Stichwort-Matching."""
    f = _fold(text)
    if not f:
        return None
    for k, title, _ in PROBLEMS:              # genau ein Titel aus der Liste
        if f == _fold(title) or f == k:
            return k
    best, score = None, 0
    for k, title, kws in PROBLEMS:
        s = 0
        for kw in kws:
            kf = _fold(kw)
            if kf and re.search(r"(?<!\w)" + re.escape(kf), f):
                s += 2 if " " in kf else 1
        if s > score:
            best, score = k, s
    # "leise" + "ich" ohne "freunde" -> eher: ich hoere nichts
    if best == "music_quiet" and re.search(r"\bich\b", f) and not re.search(r"freund|andere|die anderen", f):
        best = "no_monitor"
    return best


def _tip(text, action=None, value=None, ok=False):
    return dict(text=text, action=action, value=value, label=ACTIONS.get(action, "") if action else "", ok=ok)


def _diag_fail(state, *names):
    """Diagnose-Eintraege mit Warnung/Fehler, deren Titel eines der Woerter enthaelt."""
    out = []
    for c in state.get("diag") or []:
        try:
            st, title, detail = c[0], c[1], c[2]
        except (TypeError, IndexError):
            continue
        if st in ("warn", "err") and any(n.lower() in str(title).lower() for n in names):
            out.append((title, detail))
    return out


def _num(state, key, default):
    try:
        return float(state.get(key, default))
    except (TypeError, ValueError):
        return default


def advise(key, state=None):
    """Problem + aktueller Zustand -> dict(key, title, explain, tips=[dict(text, action, value, label, ok)])."""
    st = dict(state or {})
    tips = []
    running = bool(st.get("running", True))
    out_dev = str(st.get("out") or "")
    mon = str(st.get("mon") or "")
    music = _num(st, "music_vol", 100)
    target = st.get("target") or "roblox"
    guard = bool(st.get("rbx_guard", True)) and target == "roblox"
    explain = ""

    def need_running():
        if not running:
            tips.insert(0, _tip("Die Verbindung ist aus – ohne sie kommt bei deinen Freunden nichts an.", "start"))

    if key == "double":
        explain = ("Wenn dich Freunde doppelt hören, kommt deine Stimme auf zwei Wegen an. Die häufigsten Gründe: "
                   "CleanVC ist zweimal offen, oder Windows schickt dein Mikro zusätzlich weiter („Mithören“).")
        if "cable" in mon.lower():
            tips.append(_tip("„Mithören“ ist auf das Kabel gestellt – damit geht alles doppelt an deine Freunde. "
                             "Mithören ausschalten (danach unter Verbindung deine Kopfhörer wählen).", "mon_off"))
        if st.get("mon_voice"):
            tips.append(_tip("„Eigene Stimme mithören“ ist an. Zum Testen ok, sonst lieber aus.", "mon_voice_off"))
        tips.append(_tip("Schau unten in der Taskleiste (bei der Uhr) und im Task-Manager, ob CleanVC zweimal läuft. "
                         "Das zweite Fenster schließen."))
        tips.append(_tip("Windows: Rechtsklick auf das Lautsprecher-Symbol → Sound → Aufnahme → dein Mikro → "
                         "Eigenschaften → Abhören → Haken bei „Dieses Gerät als Wiedergabequelle verwenden“ entfernen. "
                         "Dasselbe bei „CABLE Output“ prüfen."))
        tips.append(_tip("In Roblox/Discord nur „CABLE Output“ als Mikrofon wählen – nicht zusätzlich dein echtes Mikro."))
    elif key == "music_quiet":
        explain = "Wie laut deine Freunde die Musik hören, hängt von der Musik-Lautstärke in CleanVC ab – und davon, wie Discord/Roblox sie verarbeitet."
        need_running()
        goal = 60 if guard else 85
        if music < 40:
            tips.append(_tip(f"Die Musik-Lautstärke steht nur auf {int(music)} %. Auf {goal} % stellen.",
                             "music_vol", goal))
        elif music < goal:
            tips.append(_tip(f"Musik-Lautstärke ist {int(music)} %. Etwas lauter geht noch: {goal} %.", "music_vol", goal))
        else:
            tips.append(_tip(f"Musik-Lautstärke ({int(music)} %) passt.", ok=True))
        if guard:
            tips.append(_tip("Im Roblox-Modus ist die Musik wegen des Roblox-Schutzes auf höchstens 60 % begrenzt "
                             "(laute Musik = VC-Sperre). Für lautere Musik Discord nehmen.", "target", "discord"))
        if st.get("duck") and st.get("mic_on"):
            tips.append(_tip("„Musik leiser machen, wenn ich rede“ ist an – solange du sprichst, ist die Musik leiser."))
        if target == "discord":
            tips.append(_tip("Discord: Einstellungen → Sprache & Video → „Automatische Verstärkungsregelung“ aus "
                             "und „Rauschunterdrückung“ auf „Keine“ – sonst wird Musik leiser gedreht."))
        tips.append(_tip("Deine Freunde können dich in Discord/Roblox auch selbst lauter stellen "
                         "(Rechtsklick auf deinen Namen → Lautstärke)."))
    elif key == "no_monitor":
        explain = "Was DU hörst, kommt über „Mithören“ (deine Kopfhörer). Deine Freunde hören die Musik über das Kabel – das ist getrennt."
        need_running()
        if not mon or mon == "(aus)":
            tips.append(_tip("„Mithören“ ist aus. Unter Verbindung deine Kopfhörer bzw. Lautsprecher auswählen.",
                             "open_tab", "conn"))
        elif "cable" in mon.lower():
            tips.append(_tip("„Mithören“ ist auf das Kabel gestellt – dann hörst du selbst nichts. Unter Verbindung "
                             "deine Kopfhörer auswählen.", "open_tab", "conn"))
        mv = _num(st, "mon_vol", 60)
        if mv < 20:
            tips.append(_tip(f"Die Mithör-Lautstärke steht auf {int(mv)} %. Auf 60 % stellen.", "mon_vol", 60))
        tips.append(_tip("Windows-Lautstärke prüfen (Lautsprecher-Symbol unten rechts) und ob die Kopfhörer "
                         "als Ausgabegerät gewählt sind."))
    elif key == "beep_discord":
        explain = ("Discord filtert gleichmäßige Töne als „Störgeräusch“ heraus. Der Piepton ist so ein Ton – "
                   "deshalb kommt er oft nicht an, obwohl das Wort trotzdem weg ist.")
        tips.append(_tip("Discord: Einstellungen → Sprache & Video → Rauschunterdrückung (Krisp) auf „Keine“, "
                         "Echo-Unterdrückung und „Automatische Verstärkungsregelung“ aus."))
        if _num(st, "cen_vol", 50) < 40:
            tips.append(_tip(f"Der Piepton ist recht leise ({int(_num(st, 'cen_vol', 50))} %). Auf 70 % stellen.",
                             "cen_vol", 70))
        if st.get("cen_mode") == "beep":
            tips.append(_tip("Alternative: Statt Piepton einfach Stille – das kommt garantiert an.", "cen_mode", "silence"))
        if not st.get("hear_beep", True):
            tips.append(_tip("„Piepton selbst hören“ ist aus – DU hörst ihn deshalb nicht, deine Freunde schon.", ok=True))
    elif key == "missed_word":
        explain = ("Die Erkennung ist gut, aber nicht perfekt. Bei Songs hilft der Songtext, bei Live-Zensur "
                   "(Spotify, Discord, Mikro) muss die Spracherkennung schnell genug sein.")
        if not st.get("auto_censor", True):
            tips.append(_tip("„Automatisch zensieren“ ist aus – neue Songs werden nicht zensiert.", "auto_censor", True))
        sens = st.get("cen_sens") or "normal"
        if sens == "locker":
            tips.append(_tip("Empfindlichkeit steht auf „Locker“ – unsichere Wörter werden ausgelassen. Auf „Normal“ stellen.",
                             "cen_sens", "normal"))
        elif sens == "normal":
            tips.append(_tip("„Streng“ erkennt auch verfremdete Schreibweisen (z. B. „fuk“, „sh1t“).", "cen_sens", "streng"))
        if not st.get("rbx_rules", True):
            tips.append(_tip("Roblox-Regeln sind aus – Beleidigungen, Drogen usw. werden nicht gepiept.", "rbx_rules", True))
        if not st.get("lc_mic") and target == "roblox":
            tips.append(_tip("Dein eigenes Mikro wird nicht live zensiert.", "lc_mic", True))
        if (st.get("lc_app") or st.get("lc_dc")) and st.get("lc_speed") == "fast":
            tips.append(_tip("Live-Zensur steht auf „Schnell“ – „Genau“ erkennt mehr (etwas mehr Verzögerung).",
                             "lc_speed", "normal"))
        tips.append(_tip("Fehlt ein bestimmtes Wort? Unter Zensur → „Eigene Wörter“ eintragen, dann wird es immer gepiept.",
                         "open_tab", "censor"))
        tips.append(_tip("Bei einem Song: in der Musik-Liste auf ⋮ → „Jetzt zensieren“ und das Wort selbst markieren."))
    elif key == "noise":
        explain = "Rauschen kommt meistens vom Mikro (zu laut, kein Filter) oder von Aussetzern, wenn der PC zu langsam ist."
        if not st.get("mic_ns", True):
            tips.append(_tip("Die Rauschunterdrückung fürs Mikro ist aus.", "mic_ns", True))
        mv = _num(st, "mic_vol", 100)
        if mv > 150:
            tips.append(_tip(f"Mikro-Lautstärke ist sehr hoch ({int(mv)} %) – das verstärkt auch Rauschen. Auf 100 % stellen.",
                             "mic_vol", 100))
        if not st.get("stable", True):
            tips.append(_tip("„Stabiler Modus“ ist aus – das kann Knacksen und Aussetzer machen.", "stable", True))
        if int(_num(st, "boost", 0)):
            tips.append(_tip("Boost/Mega ist an – das übersteuert schnell und klingt verzerrt.", "boost_off"))
        if music > 100:
            tips.append(_tip(f"Musik steht auf {int(music)} % – über 100 % kann verzerren.", "music_vol", 85))
        tips.append(_tip("In Discord die Rauschunterdrückung (Krisp) testweise an, in Roblox das echte Mikro "
                         "nicht zusätzlich auswählen."))
    elif key == "rbx_ban":
        explain = ("Roblox wertet Musik im Voice-Chat als Störung („Disruptive Audio“) – auch saubere Songs. "
                   "Deshalb kann der VC gesperrt werden, egal wie gut die Zensur ist.")
        if target == "roblox":
            tips.append(_tip("Für Musik mit Freunden lieber Discord nehmen – dort ist Musik erlaubt.", "target", "discord"))
        if not st.get("rbx_guard", True):
            tips.append(_tip("Der Roblox-Schutz ist aus (begrenzt Lautstärke, kein Boost, Warnung).", "rbx_guard", True))
        if not st.get("rbx_rules", True):
            tips.append(_tip("Roblox-Regeln sind aus – damit werden z. B. „Discord“, Nummern oder Beleidigungen nicht gepiept.",
                             "rbx_rules", True))
        if not st.get("lc_mic"):
            tips.append(_tip("Dein Mikro live zensieren, damit dir nichts rausrutscht.", "lc_mic", True))
        if music > 60 and target == "roblox":
            tips.append(_tip(f"Musik ist mit {int(music)} % recht laut. 50 % ist sicherer.", "music_vol", 50))
        tips.append(_tip("Die Sperre endet von selbst (meist nach 1 Tag bis ein paar Tagen). Einspruch geht über "
                         "Roblox → Einstellungen → „Kontoverlauf“ bzw. den Roblox-Support."))
    elif key == "silent":
        explain = "Damit Freunde dich hören, muss die Verbindung laufen, das Kabel gewählt sein und in Roblox/Discord „CABLE Output“ als Mikro eingestellt sein."
        need_running()
        if out_dev and "cable" not in out_dev.lower():
            tips.append(_tip(f"Gesendet wird an „{out_dev}“ statt an „CABLE Input“.", "open_tab", "conn"))
        if not st.get("mic_on", True):
            tips.append(_tip("Dein Mikro ist in CleanVC aus (F8).", "mic_on", True))
        if _num(st, "mic_vol", 100) < 20:
            tips.append(_tip("Die Mikro-Lautstärke ist fast auf 0.", "mic_vol", 100))
        tips.append(_tip("In Roblox/Discord als Mikrofon „CABLE Output (VB-Audio Virtual Cable)“ wählen."))
        tips.append(_tip("Mit der Diagnose prüfen, ob das Kabel installiert ist.", "diagnose"))
    elif key == "update":
        explain = "Updates kommen von GitHub. Klappt es nicht, ist meistens das Internet gesperrt oder ein Virenscanner blockiert."
        bad = _diag_fail(st, "GitHub", "Update")
        if bad:
            tips.append(_tip(f"Die Diagnose sagt: {bad[0][0]} – {bad[0][1]}. Handy-Hotspot probieren."))
        elif not st.get("diag"):
            tips.append(_tip("Diagnose starten – sie prüft, ob GitHub erreichbar ist.", "diagnose"))
        tips.append(_tip("Nochmal versuchen.", "update"))
        tips.append(_tip("Wenn ein Virenscanner meckert: CleanVC-Ordner als Ausnahme eintragen. "
                         "Startet die neue Version nicht, holt CleanVC automatisch die alte zurück."))
        tips.append(_tip("Im Schul-/Internats-WLAN ist GitHub oft gesperrt – zu Hause oder per Hotspot updaten."))
    elif key == "school_wifi":
        explain = ("Schul- und Internats-WLANs sperren oft YouTube, Songtext-Seiten oder GitHub. "
                   "Musik abspielen und zensieren geht trotzdem – nur das Laden aus dem Internet nicht.")
        bad = _diag_fail(st, "Internet")
        if bad:
            tips.append(_tip("Gesperrt: " + ", ".join(t.replace("Internet: ", "") for t, _ in bad) + "."))
        elif not st.get("diag"):
            tips.append(_tip("Diagnose starten – sie zeigt, welche Seiten gesperrt sind.", "diagnose"))
        tips.append(_tip("Handy-Hotspot benutzen, um Songs zu laden oder zu updaten."))
        tips.append(_tip("Songs zu Hause vorher laden und zensieren lassen – danach brauchen sie kein Internet mehr."))
        tips.append(_tip("Die Spracherkennung (Live-Zensur) läuft ohne Internet, sobald sie einmal geladen wurde."))
    else:
        return dict(key=None, title="Problem nicht erkannt",
                    explain="Wähle ein Problem aus der Liste oder beschreibe es mit anderen Worten "
                            "(z. B. „doppelt“, „leise“, „Rauschen“, „gesperrt“).", tips=[])
    return dict(key=key, title=TITLES.get(key, key), explain=explain, tips=tips)


def help_for(text, state=None):
    """Freitext/Titel -> Rat (siehe advise)."""
    return advise(match_problem(text), state)
