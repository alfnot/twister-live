"""Reglerfarben und Reglerart aus einem MFT-Editor-Preset (JSON, format "mft-editor-v1").

Feldbedeutung (MFT Editor, mft_editor/model/config.py): 15 Felder pro Regler,
Feld 8 = MIDI-Typ (2 = relativ "Enc 3FH/41H"), Feld 9 = aktive, Feld 10 = inaktive Farbe.
Am Geraet leuchtet im Normalzustand die INAKTIVE Farbe (geprueft 19.12.2026).

Herkunft der Farbtabelle COLOR_MAP: uebernommen aus dem MFT Editor
(https://github.com/BrettKinny/mft-editor, Lizenz LGPL-3.0-or-later), Datei
mft_editor/model/color_map.py; dort laut Kommentar aus der Twister-Firmware gewonnen
(colorMap.c, DJ TechTools, Midi_Fighter_Twister_Open_Source). twister-live steht unter
GPL-3.0-or-later (siehe LICENSE), das mit LGPL-3.0-or-later vertraeglich ist.

Einstellungen: ~/.config/twister-live/einstellungen.toml (wird beim ersten Start angelegt;
Vorgabe-Preset = presets/twister-live-relativ.json in diesem Repo).
"""

import json
import tomllib
from pathlib import Path

SETTINGS_PATH = Path.home() / ".config" / "twister-live" / "einstellungen.toml"
# Preset aus dem Repo (src/twister_live/ -> ../../presets/)
REPO_PRESET = Path(__file__).resolve().parents[2] / "presets" / "twister-live-relativ.json"
DEFAULT_SETTINGS_TEXT = '''# twister-live Einstellungen

# MFT-Editor-Preset (JSON), das gerade im Twister ist. Daraus liest twister-live die Farben
# der Regler fuer das Fenster. Nach Aenderungen im MFT Editor das Preset dort speichern
# (File -> Export) und in twister-live "Neu laden" klicken.
twister_preset = "@PRESET@"

# Nur fuer Regler, die im Preset auf relativ ("Enc 3FH/41H") stehen.
# Werte nach Aenderung mit "Neu laden" uebernehmen.
[relativ]
umdrehungen_ganzer_bereich = 2.0   # langsam drehen: so viele Umdrehungen fuer 0-100 %
beschleunigung_max = 4.0           # schnell drehen: hoechstens so viel schneller
umschalter_pro_umdrehung = 8       # Umschalter (z. B. Filter Type): Wechsel pro Umdrehung
nachrichten_pro_umdrehung = 120    # gemessen 19.12.2026 (Empfindlichkeit "Responsive")
'''

TYPE_FIELD = 8        # encoder_midi_type
REL_ENC = 2           # "Enc 3FH/41H"
ACTIVE_FIELD = 9
INACTIVE_FIELD = 10

# (R, G, B), uebernommen aus mft_editor/model/color_map.py (Firmware colorMap.c)
COLOR_MAP = [
    (0, 0, 0), (0, 0, 255), (0, 0, 255), (0, 1, 255), (0, 3, 255), (0, 6, 255), (0, 9, 255),
    (0, 14, 255), (0, 20, 255), (0, 28, 255), (0, 37, 255), (0, 44, 255), (0, 56, 255),
    (0, 71, 255), (0, 85, 255), (0, 103, 255), (0, 123, 255), (0, 137, 255), (0, 160, 255),
    (0, 186, 255), (0, 214, 255), (0, 242, 255), (0, 255, 250), (0, 255, 237), (0, 255, 225),
    (0, 255, 212), (0, 255, 199), (0, 255, 191), (0, 255, 178), (0, 255, 165), (0, 255, 153),
    (0, 255, 140), (0, 255, 127), (0, 255, 119), (0, 255, 106), (0, 255, 93), (0, 255, 80),
    (0, 255, 67), (0, 255, 59), (0, 255, 46), (0, 255, 33), (0, 255, 21), (0, 255, 8),
    (0, 255, 0), (0, 255, 0), (0, 255, 0), (0, 255, 0), (0, 255, 0), (0, 255, 0), (0, 255, 0),
    (0, 255, 0), (2, 255, 0), (3, 255, 0), (6, 255, 0), (9, 255, 0), (14, 255, 0), (22, 255, 0),
    (33, 255, 0), (47, 255, 0), (60, 255, 0), (81, 255, 0), (111, 255, 0), (148, 255, 0),
    (196, 255, 0), (255, 255, 0), (255, 233, 0), (255, 203, 0), (255, 176, 0), (255, 153, 0),
    (255, 130, 0), (255, 117, 0), (255, 98, 0), (255, 80, 0), (255, 65, 0), (255, 52, 0),
    (255, 44, 0), (255, 34, 0), (255, 25, 0), (255, 18, 0), (255, 12, 0), (255, 7, 0),
    (255, 5, 0), (255, 2, 0), (255, 1, 0), (255, 0, 0), (255, 0, 0), (255, 0, 4), (255, 0, 16),
    (255, 0, 29), (255, 0, 42), (255, 0, 55), (255, 0, 63), (255, 0, 76), (255, 0, 89),
    (255, 0, 102), (255, 0, 114), (255, 0, 127), (255, 0, 135), (255, 0, 148), (255, 0, 161),
    (255, 0, 174), (255, 0, 186), (255, 0, 195), (255, 0, 208), (255, 0, 221), (255, 0, 233),
    (255, 0, 246), (255, 0, 255), (219, 0, 255), (196, 0, 255), (170, 0, 255), (148, 0, 255),
    (133, 0, 255), (127, 0, 255), (111, 0, 255), (111, 0, 250), (83, 0, 237), (60, 0, 225),
    (47, 0, 212), (32, 0, 199), (22, 0, 199), (16, 0, 191), (15, 0, 178), (14, 0, 165),
    (13, 0, 153), (12, 0, 140), (11, 0, 127), (188, 220, 225),
]
assert len(COLOR_MAP) == 128


def color_hex(index):
    """Farbindex 0-127 -> '#rrggbb', None fuer 0 (aus)."""
    index = int(index) & 0x7F
    if index == 0:
        return None
    r, g, b = COLOR_MAP[index]
    return f"#{r:02x}{g:02x}{b:02x}"


def preset_path():
    """Pfad aus einstellungen.toml (legt die Datei mit Vorgabe an, falls sie fehlt)."""
    if not SETTINGS_PATH.exists():
        SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS_PATH.write_text(DEFAULT_SETTINGS_TEXT.replace("@PRESET@", REPO_PRESET.as_posix()),
                                 encoding="utf-8")
    data = tomllib.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    return Path(str(data.get("twister_preset", ""))).expanduser()


def load_colors():
    """-> (farben, info). farben = 64 Eintraege (Bank*16 + Regler) mit '#rrggbb' oder None.

    Bei Fehlern: farben = None, info = Meldung.
    """
    try:
        path = preset_path()
    except (OSError, tomllib.TOMLDecodeError) as e:
        return None, f"Einstellungen nicht lesbar: {e}"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        encoders = data["encoders"]
        if data.get("format") != "mft-editor-v1" or len(encoders) < 64:
            return None, f"{path.name}: unbekanntes Format"
        farben = [color_hex(enc[INACTIVE_FIELD]) for enc in encoders[:64]]
    except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
        return None, f"Twister-Preset nicht lesbar ({path}): {e}"
    return farben, f"Farben: {path.name}"


REL_DEFAULTS = {
    "umdrehungen_ganzer_bereich": 2.0,
    "beschleunigung_max": 4.0,
    "umschalter_pro_umdrehung": 8,
    "nachrichten_pro_umdrehung": 120,
}


def load_relative():
    """-> (relativ: 64 x bool je Regler, einstellungen: dict).

    relativ aus dem Preset (Feld 8 == 2); fehlt das Preset: alle False (= absolut wie bisher).
    Einstellungen aus [relativ] in einstellungen.toml, fehlende Werte = Vorgaben.
    """
    einstellungen = dict(REL_DEFAULTS)
    relativ = [False] * 64
    try:
        path = preset_path()
        data = tomllib.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        for k, v in data.get("relativ", {}).items():
            if k in einstellungen:
                einstellungen[k] = type(REL_DEFAULTS[k])(v)
        enc = json.loads(path.read_text(encoding="utf-8"))["encoders"]
        relativ = [int(e[TYPE_FIELD]) == REL_ENC for e in enc[:64]]
    except (OSError, ValueError, KeyError, IndexError, TypeError, tomllib.TOMLDecodeError):
        pass
    return relativ, einstellungen
