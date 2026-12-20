"""Zuordnungsdateien pro Device (TOML).

Ablage: ~/.config/twister-live/devices/
- live/<Klassenname>.toml    fuer Live-eigene Devices (z. B. live/Hybrid.toml)
- plugins/<Name>.toml        fuer Plugins, Racks und Max-Devices – diese teilen sich einen
                             Klassennamen (z. B. "PluginDevice"), deshalb nach angezeigtem Namen

Gemessen 19.12.2026: Hybrid Reverb -> class_name "Hybrid"; Presswerk (VST3) -> "PluginDevice".
Dass Racks/Max-Devices ebenfalls gemeinsame Klassennamen haben, ist vermutet (nicht geprueft).

Format:
    [[seite]]
    regler = ["Decay", "Size", "", ...]   # bis 16 Namen, "" = Regler frei
Seite 1-4 = Twister-Bank 1-4.
"""

import json
import re
import tomllib
from pathlib import Path

BASE_DIR = Path.home() / ".config" / "twister-live" / "devices"
SLOTS = 16
PAGES = 4

# Klassennamen, bei denen der angezeigte Name das Device bestimmt
BY_NAME_CLASSES = {
    "PluginDevice", "AuPluginDevice",
    "AudioEffectGroupDevice", "InstrumentGroupDevice",
    "MidiEffectGroupDevice", "DrumGroupDevice",
    "MxDeviceAudioEffect", "MxDeviceInstrument", "MxDeviceMidiEffect",
}


def _safe(name: str) -> str:
    name = name.replace("/", "_").replace("\\", "_").strip()
    return name.lstrip(".") or "unbenannt"


def mapping_path(class_name: str, device_name: str) -> Path:
    if class_name in BY_NAME_CLASSES or class_name.endswith("PluginDevice"):
        return BASE_DIR / "plugins" / f"{_safe(device_name)}.toml"
    return BASE_DIR / "live" / f"{_safe(class_name)}.toml"


def default_pages(names):
    """Ohne Datei: Lives Reihenfolge ohne 'Device On' (Index 0), 16 pro Seite, max. 4 Seiten."""
    rest = [n for i, n in enumerate(names) if i != 0]
    pages = [rest[i:i + SLOTS] for i in range(0, len(rest), SLOTS)][:PAGES]
    return pages or [[]]


def load_pages(path: Path):
    """Liest eine Zuordnungsdatei -> Liste von Seiten (Liste von Namen).

    Wirft ValueError mit verstaendlicher Meldung bei Formatfehlern.
    """
    try:
        with open(path, "rb") as f:
            data = tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise ValueError(f"TOML-Fehler: {e}") from e
    seiten = data.get("seite")
    if not isinstance(seiten, list) or not seiten:
        raise ValueError("keine [[seite]]-Abschnitte gefunden")
    pages = []
    for nr, seite in enumerate(seiten[:PAGES], start=1):
        regler = seite.get("regler", []) if isinstance(seite, dict) else None
        if not isinstance(regler, list) or not all(isinstance(r, str) for r in regler):
            raise ValueError(f"Seite {nr}: 'regler' muss eine Liste von Texten sein")
        pages.append(list(regler[:SLOTS]))
    return pages


def _toml_str(s: str) -> str:
    # JSON-Strings sind gueltige TOML-Basic-Strings
    return json.dumps(s, ensure_ascii=False)


def template_text(class_name: str, device_name: str, names) -> str:
    """Vorlage mit allen Parametern in Lives Reihenfolge (ohne 'Device On')."""
    rest = [n for i, n in enumerate(names) if i != 0]
    used = rest[:SLOTS * PAGES]
    extra = rest[SLOTS * PAGES:]
    lines = [
        f"# twister-live Zuordnung fuer: {device_name} (Klasse {class_name})",
        "# Jede [[seite]] = eine Twister-Bank (1-4), 16 Regler von links oben nach rechts unten.",
        '# Namen beliebig umsortieren, "" = Regler frei. Gelesen beim naechsten Device-Wechsel',
        "# oder mit 'Neu laden'.",
        "",
    ]
    for p in range(0, len(used), SLOTS):
        chunk = used[p:p + SLOTS]
        lines.append(f"[[seite]]  # Bank {p // SLOTS + 1}")
        lines.append("regler = [")
        for r in range(0, len(chunk), 4):
            lines.append("  " + ", ".join(_toml_str(n) for n in chunk[r:r + 4]) + ",")
        lines.append("]")
        lines.append("")
    if extra:
        lines.append("# Nicht zugeordnet (kein Platz mehr) – bei Bedarf oben gegen andere tauschen:")
        for n in extra:
            lines.append(f"#   {_toml_str(n)}")
        lines.append("")
    return "\n".join(lines)


def write_template(path: Path, text: str) -> bool:
    """Schreibt die Vorlage. False, wenn die Datei schon existiert (nie ueberschreiben)."""
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return True


def pages_text(class_name: str, device_name: str, pages, all_names) -> str:
    """Zuordnungsdatei aus Seiten (Liste von Namenslisten) erzeugen.

    Leere Seiten am Ende fallen weg; Parameter ohne Platz werden als Kommentar aufgelistet.
    """
    pages = [list(p) + [""] * (SLOTS - len(p)) for p in pages][:PAGES]
    while pages and not any(pages[-1]):
        pages.pop()
    if not pages:
        pages = [[""] * SLOTS]   # alles frei – trotzdem gueltige Datei
    used = {n for p in pages for n in p if n}
    rest = [n for i, n in enumerate(all_names) if i != 0 and n not in used]
    lines = [
        f"# twister-live Zuordnung fuer: {device_name} (Klasse {class_name})",
        "# Jede [[seite]] = eine Twister-Bank (1-4), 16 Regler von links oben nach rechts unten.",
        '# "" = Regler frei. Wird von twister-live beim Zuordnen im Fenster neu geschrieben',
        "# (eigene Kommentare gehen dabei verloren).",
        "",
    ]
    for nr, chunk in enumerate(pages, start=1):
        lines.append(f"[[seite]]  # Bank {nr}")
        lines.append("regler = [")
        for r in range(0, SLOTS, 4):
            lines.append("  " + ", ".join(_toml_str(n) for n in chunk[r:r + 4]) + ",")
        lines.append("]")
        lines.append("")
    if rest:
        lines.append("# Nicht zugeordnet:")
        for n in rest:
            lines.append(f"#   {_toml_str(n)}")
        lines.append("")
    return "\n".join(lines)


def save_pages(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".toml.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


# ---------------------------------------------------------------------------
# Prioritaet (0.4): automatische Belegung fuer Devices ohne eigene Datei
# ---------------------------------------------------------------------------
PRIO_PATH = BASE_DIR.parent / "prioritaet.toml"

DEFAULT_PRIO_TEXT = '''# twister-live: automatische Belegung fuer Devices OHNE eigene Zuordnungsdatei
# (gilt auch fuer "Vorlage erzeugen"). Aenderungen wirken beim naechsten Device-Wechsel
# oder mit "Neu laden".

# Feste Plaetze auf Seite 1: Regler-Nummer (1-16) = moegliche Parameternamen.
# Der erste Name, den das Device hat, kommt auf diesen Regler.
# Hat das Device keinen davon, bleibt der Regler leer (damit er nie etwas anderes steuert).
# Vergleich: ganzer Name, Gross-/Kleinschreibung egal.
[fest]
4 = ["Dry/Wet", "Mix", "Wet", "Dry/Wet Mix", "Blend"]
8 = ["Output", "Output Gain", "Out Gain", "Out", "Volume", "Level", "Gain"]

# Danach werden die freien Plaetze in dieser Reihenfolge gefuellt:
# zuerst alle Parameter mit dem ersten Wort, dann dem zweiten usw.
# Ein Wort trifft, wenn ein Wort im Parameternamen damit BEGINNT
# ("Reso" trifft "Resonance", "Freq" trifft "EQ Lo Freq", "S/C" trifft "S/C Gain");
# Gross-/Kleinschreibung egal.
[reihenfolge]
woerter = [
  "Cutoff", "Freq", "Reso", "Drive", "Decay", "Size", "Time", "Feedback",
  "Amount", "Depth", "Rate", "Threshold", "Ratio", "Attack", "Release",
  "Gain",
]

# Parameter mit diesen Woertern kommen ganz nach hinten (nach Lives uebriger Reihenfolge).
[hinten]
woerter = ["EQ", "Sync", "16th", "On", "LFO", "S/C"]
'''


def load_priority():
    """-> (fest: {slot_index: [namen]}, woerter: [str], hinten: [str], fehler: str|None).

    Legt die Datei mit Vorgabewerten an, wenn sie fehlt.
    """
    fehler = None
    if not PRIO_PATH.exists():
        try:
            PRIO_PATH.parent.mkdir(parents=True, exist_ok=True)
            PRIO_PATH.write_text(DEFAULT_PRIO_TEXT, encoding="utf-8")
        except OSError as e:
            fehler = f"{PRIO_PATH} nicht angelegt: {e}"
    try:
        data = tomllib.loads(PRIO_PATH.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as e:
        fehler = f"Fehler in {PRIO_PATH}: {e} – Vorgabewerte verwendet"
        data = tomllib.loads(DEFAULT_PRIO_TEXT)
    fest = {}
    for key, namen in data.get("fest", {}).items():
        try:
            slot = int(key) - 1
        except ValueError:
            continue
        if 0 <= slot < SLOTS and isinstance(namen, list):
            fest[slot] = [str(n) for n in namen]
    woerter = [str(w) for w in data.get("reihenfolge", {}).get("woerter", [])]
    hinten = [str(w) for w in data.get("hinten", {}).get("woerter", [])]
    return fest, woerter, hinten, fehler


def _trifft(name, wort):
    """True, wenn ein Wort im Namen mit 'wort' beginnt (Gross-/Kleinschreibung egal).

    Woerter werden an Leerzeichen getrennt; zusaetzlich zaehlen die Teile bei / - .
    So trifft "S/C" den Namen "S/C Gain" und "Wet" den Namen "Dry/Wet".
    """
    wl = wort.lower()
    grob = name.lower().split()
    fein = name.lower().replace("/", " ").replace("-", " ").replace(".", " ").split()
    return any(t.startswith(wl) for t in grob + fein)


def _gleich(name, variante):
    return name.strip().lower() == variante.strip().lower()


def _gleich_mit_nummer(name, variante):
    """'Output Gain 1' passt zu 'Output Gain' (Leerzeichen + Zahl am Ende)."""
    return re.fullmatch(re.escape(variante.strip().lower()) + r"\s*\d+", name.strip().lower()) is not None


def priority_pages(names, fest, woerter, hinten=()):
    """Seiten nach Prioritaet: feste Plaetze auf Seite 1, dann Woerter, dann Rest, 'hinten' zuletzt.

    names = Lives Parameterliste (Index 0 = 'Device On' wird ausgelassen).
    Doppelte Namen kommen nur einmal vor (Zuordnung ist nach Name).
    """
    pool = []
    for i, n in enumerate(names):
        if i != 0 and n not in pool:
            pool.append(n)
    page1 = [""] * SLOTS
    reserviert = set(fest)   # feste Plaetze bleiben leer, wenn das Device keinen passenden Parameter hat
    for slot, varianten in sorted(fest.items()):
        # 1. Durchgang: ganzer Name; 2. Durchgang (seit 20.12.2026): Name mit angehaengter
        # Nummer, z. B. "Output Gain 1" fuer "Output Gain" – das erste in Lives Reihenfolge.
        treffer = None
        for passt in (_gleich, _gleich_mit_nummer):
            for v in varianten:  # Reihenfolge der Varianten zaehlt
                treffer = next((n for n in pool if passt(n, v)), None)
                if treffer:
                    break
            if treffer:
                break
        if treffer:
            page1[slot] = treffer
            pool.remove(treffer)
    hinten_liste = [n for n in pool if any(_trifft(n, w) for w in hinten)]
    vorne = [n for n in pool if n not in hinten_liste]
    ordered = []
    for w in woerter:
        for n in vorne:
            if n not in ordered and _trifft(n, w):
                ordered.append(n)
    ordered += [n for n in vorne if n not in ordered]
    ordered += hinten_liste
    it = iter(ordered)
    for s in range(SLOTS):
        if not page1[s] and s not in reserviert:
            page1[s] = next(it, "")
    pages = [page1]
    rest = list(it)
    for p in range(0, len(rest), SLOTS):
        if len(pages) >= PAGES:
            break
        pages.append(rest[p:p + SLOTS])
    return pages
