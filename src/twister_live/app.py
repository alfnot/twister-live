"""twister-live: Hauptprogramm (Steuerlogik + Fenster).

Version 0.10 (20.12.2026):
- Return- und Master-Spur (braucht AbletonOSC-Patch patches/abletonosc-return-master.patch):
  Spur-Kennung "r0", "r1", ... bzw. "master"; Kopfzeile zeigt "Return A" / "Master"
- feste Plaetze finden auch Namen mit Nummer ("Output Gain 1")

Version 0.9 (19.12.2026):
- Knopf "Oben halten": Fenster bleibt ueber Live (wird gemerkt, ebenso Groesse/Position)
- kompakter: Kopfzeile zweizeilig, kurze Zuordnungs-Zeile (Details als Tooltip), Startgroesse
  640x700, Felder kleiner moeglich (Knopf skaliert mit)

Version 0.8 (19.12.2026):
- Felder gezeichnet wie der Twister: Knopf, 11 LED-Punkte fuer den Wert, Farbsegment unten,
  Name und Wert darunter (ohne Farbschein); dunkles Gehaeuse

Version 0.7 (19.12.2026):
- Bank-Schalter 1 2 3 4 statt < Seite >: aktive Bank hervorgehoben, leere Baenke abgeblendet
  (aber anklickbar, um dort zuzuordnen); Klick schaltet Fenster und Twister
- Knopf "Vorlage erzeugen" entfernt (das Zuordnen im Fenster legt die Datei selbst an)

Version 0.6 (19.12.2026):
- Relative Regler: steht ein Regler im Twister-Preset auf "Enc 3FH/41H" (sendet 65 = +1,
  63 = -1), rechnet twister-live selbst: fein bei langsamem Drehen, Beschleunigung bei
  schnellem; Umschalter in groben Schritten. Einstellungen in einstellungen.toml [relativ].
  Absolute Regler funktionieren wie bisher (erkannt pro Regler am Preset).

Version 0.5 (19.12.2026):
- Jedes Feld zeigt unten einen Farbbalken in der Farbe, die der Regler am Twister hat
  (inaktive Farbe aus dem MFT-Editor-Preset, je Bank; siehe twister_colors.py)

Version 0.4 (19.12.2026):
- Devices ohne eigene Datei werden nach ~/.config/twister-live/prioritaet.toml belegt
  (feste Plaetze z. B. Dry/Wet = Regler 4, dann Woerter-Reihenfolge, "hinten"-Woerter zuletzt);
  "Vorlage erzeugen" nutzt dieselbe Reihenfolge; Knopf "Priorität" oeffnet die Datei

Version 0.3 (19.12.2026):
- Feld im Fenster anklicken -> Parameter aus Liste waehlen -> Datei wird gespeichert
- Knoepfe < > blaettern im Fenster und schalten den Twister auf dieselbe Bank

Version 0.2 (19.12.2026):
- Zuordnungsdateien pro Device (siehe mapping.py), Knopf "Vorlage erzeugen", "Neu laden"
- Seiten = Twister-Baenke 1-4 (CC 0-63); das Fenster zeigt die Seite der zuletzt
  benutzten Bank (bzw. nach Bankwechsel-Meldung, falls der Twister eine sendet)
- ohne Datei: Lives Reihenfolge ohne "Device On", 16 pro Seite
- weiterhin: absolute Regler, keine Farben

Ablauf:
- alle 250 ms fragen, welches Device gewaehlt ist (AbletonOSC hat dafuer keinen Listener)
- bei Wechsel: alte Listener abmelden; Name, Klasse, Parameter-Namen/Min/Max/is_quantized
  holen; Zuordnung laden; pro zugeordnetem Parameter einen Wert-Listener anmelden
- Regler gedreht -> Wert umrechnen -> an Live senden
- Wert aus Live -> Fenster und LED-Ring aktualisieren
"""

import math
import sys
import time

from PySide6.QtCore import QPointF, QRectF, QSettings, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QBrush, QColor, QDesktopServices, QFont, QPainter, QPen,
                           QRadialGradient)
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QFrame,
                               QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMainWindow,
                               QMessageBox, QPushButton, QVBoxLayout, QWidget)

from . import __version__
from . import mapping
from . import twister_colors
from .live_link import LiveLink
from .twister import Twister

SLOTS = mapping.SLOTS
PAGES = mapping.PAGES
POLL_MS = 250
NO_DEVICE_AFTER_S = 1.0  # so lange ohne gueltige Antwort -> "kein Device"
REL_ACCEL_FROM = 60.0  # relativ: ab so vielen Nachrichten/s beginnt die Beschleunigung (= ½ Umdr./s)
ECHO_WINDOW_S = 0.3  # so lange nach einer Drehung keine Rueckmeldung an denselben Ring
INFO_KEYS = ("name", "min", "max", "is_quantized", "device_name", "class_name")


def spur_id(v):
    """Spur-Kennung von AbletonOSC: Zahl (normale Spur) oder Text "rN" (Return) / "master".
    Return/Master nur mit dem Patch patches/abletonosc-return-master.patch."""
    if isinstance(v, str) and not v.lstrip("-").isdigit():
        return v
    return int(v)


class Slot(QWidget):
    """Ein Feld im 4x4-Raster = ein Twister-Regler, gezeichnet wie am Geraet (0.8):
    Knopf, 11 weisse LED-Punkte fuer den Wert, Farbsegment unten (6 Uhr), darunter Name + Wert.
    Anklicken = Parameter zuordnen."""

    clicked = Signal(int)
    RING_DOTS = 11                      # wie am Twister
    ARC_START, ARC_SPAN = 225.0, 270.0  # Grad: links unten im Uhrzeigersinn bis rechts unten

    def __init__(self, number):
        super().__init__()
        self.slot_nr = number
        self.name_text, self.value_text, self.missing = "–", "", False
        self.color = None       # '#rrggbb' oder None (Regler am Twister dunkel)
        self.ring = None        # Wert 0..1 fuer die LED-Punkte, None = kein Parameter
        self.hover = False
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Klicken, um einen Parameter zuzuordnen")
        self.setMinimumSize(120, 140)
        self.setAttribute(Qt.WA_Hover)

    # --- Daten setzen ---
    def set_color(self, color):
        self.color = color
        self.update()

    def set_ring(self, frac):
        self.ring = None if frac is None else max(0.0, min(1.0, float(frac)))
        self.update()

    def set_value_text(self, text):
        self.value_text = text
        self.update()

    def show_param(self, name, value_text="", missing=False, ring=None):
        self.name_text, self.value_text, self.missing = name, value_text, missing
        self.ring = ring
        self.update()

    def clear(self):
        self.show_param("–", "", False, None)

    # --- Maus ---
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.slot_nr)
        super().mousePressEvent(event)

    def enterEvent(self, event):
        self.hover = True
        self.update()

    def leaveEvent(self, event):
        self.hover = False
        self.update()

    # --- Zeichnen ---
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        text_h = 46
        r_ring = max(20.0, min(w * 0.30, (h - text_h - 16) * 0.40))
        cx, cy = w / 2, 8 + r_ring + 12
        # Scheibe (bei Maus darueber etwas heller)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2c2c2c" if self.hover else "#232323"))
        p.drawEllipse(QPointF(cx, cy), r_ring + 12, r_ring + 12)
        # Farbsegment unten (6 Uhr)
        inner = r_ring * 0.66
        rect = QRectF(cx - inner, cy - inner, 2 * inner, 2 * inner)
        p.setPen(QPen(QColor(self.color) if self.color else QColor("#333"), max(4.0, r_ring * 0.13),
                      Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawArc(rect, int((270 - 28) * 16), int(56 * 16))
        # LED-Punkte: Wert mit weichem Uebergang am letzten Punkt ("Blended Bar")
        lit = None if self.ring is None else self.ring * (self.RING_DOTS - 1)
        dot = max(2.5, r_ring * 0.08)
        p.setPen(Qt.NoPen)
        for i in range(self.RING_DOTS):
            ang = math.radians(self.ARC_START - i * self.ARC_SPAN / (self.RING_DOTS - 1))
            x, y = cx + r_ring * math.cos(ang), cy - r_ring * math.sin(ang)
            if lit is None:
                col = QColor("#363636")
            else:
                f = max(0.0, min(1.0, lit - i + 1))
                v = int(58 + f * (240 - 58))
                col = QColor(v, v, v)
            p.setBrush(col)
            p.drawEllipse(QPointF(x, y), dot, dot)
        # Knopf
        knob = r_ring * 0.56
        grad = QRadialGradient(QPointF(cx - knob * 0.3, cy - knob * 0.35), knob * 1.3)
        grad.setColorAt(0, QColor("#4a4a4a"))
        grad.setColorAt(1, QColor("#151515"))
        p.setBrush(QBrush(grad))
        p.setPen(QPen(QColor("#0c0c0c"), 1.5))
        p.drawEllipse(QPointF(cx, cy), knob, knob)
        # Nummer klein oben links
        f = QFont()
        f.setPointSizeF(8.5)
        p.setFont(f)
        p.setPen(QColor("#666"))
        p.drawText(QRectF(6, 2, 30, 16), Qt.AlignLeft | Qt.AlignTop, str(self.slot_nr + 1))
        # Name + Wert
        ty = cy + r_ring + 16
        f.setPointSizeF(10.5)
        f.setBold(True)
        p.setFont(f)
        if self.missing:
            p.setPen(QColor("#e77"))
        elif self.name_text == "–":
            p.setPen(QColor("#555"))
        else:
            p.setPen(QColor("#e6e6e6"))
        name = p.fontMetrics().elidedText(self.name_text, Qt.ElideRight, int(w - 8))
        p.drawText(QRectF(0, ty, w, 20), Qt.AlignHCenter | Qt.AlignTop, name)
        f.setBold(False)
        f.setPointSizeF(9.5)
        p.setFont(f)
        p.setPen(QColor("#9fd"))
        p.drawText(QRectF(0, ty + 20, w, 18), Qt.AlignHCenter | Qt.AlignTop, self.value_text)


class ParamPicker(QDialog):
    """Liste aller Parameter des Devices mit Suchfeld. Ergebnis: Name oder "" (= frei)."""

    FREE = "– frei –"

    def __init__(self, parent, title, names, used, current):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(380, 520)
        layout = QVBoxLayout(self)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Suchen …")
        self.list = QListWidget()
        layout.addWidget(self.filter)
        layout.addWidget(self.list)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        layout.addWidget(buttons)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.list.itemDoubleClicked.connect(lambda _: self.accept())
        self.filter.textChanged.connect(self.apply_filter)

        free = QListWidgetItem(self.FREE)
        free.setData(Qt.UserRole, "")
        self.list.addItem(free)
        seen = set()
        for n in names:
            if n in seen:
                continue   # doppelte Namen nur einmal (Zuordnung ist nach Name)
            seen.add(n)
            text = n + (f"    ({used[n]})" if n in used else "")
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, n)
            if n in used:
                item.setForeground(Qt.gray)
            self.list.addItem(item)
            if n == current:
                self.list.setCurrentItem(item)
        if self.list.currentItem() is None:
            self.list.setCurrentRow(0)
        self.filter.setFocus()

    def apply_filter(self, text):
        text = text.lower()
        first = None
        for i in range(self.list.count()):
            item = self.list.item(i)
            hide = bool(text) and text not in item.text().lower() and i != 0
            item.setHidden(hide)
            if not hide and first is None and i != 0:
                first = item
        if first is not None:
            self.list.setCurrentItem(first)

    def choice(self):
        item = self.list.currentItem()
        return None if item is None else item.data(Qt.UserRole)


class MainWindow(QMainWindow):
    """Hauptfenster. Merkt sich Groesse, Position und "Oben halten" (QSettings,
    ~/.config/twister-live/twister-live.conf)."""

    def __init__(self):
        super().__init__()
        self.settings = QSettings("twister-live", "twister-live")
        self.setWindowTitle(f"twister-live {__version__}")
        central = QWidget()
        central.setObjectName("central")
        central.setStyleSheet("#central { background: #141414; }"
                              "QPushButton { background: #333; color: #ddd; border: 1px solid #555;"
                              " border-radius: 4px; padding: 3px 8px; }"
                              "QPushButton:hover { background: #3d3d3d; }")
        outer = QVBoxLayout(central)

        top = QHBoxLayout()
        self.header = QLabel("Warte auf Live …")
        self.header.setStyleSheet("color: #eee; font-size: 12pt; font-weight: bold;")
        self.bank_label = QLabel("Bank")
        self.bank_label.setStyleSheet("color: #888; font-size: 10pt;")
        self.bank_buttons = []
        for b in range(PAGES):
            btn = QPushButton(str(b + 1))
            btn.setFixedWidth(30)
            btn.setToolTip(f"Bank {b + 1} am Twister und im Fenster")
            self.bank_buttons.append(btn)
        self.btn_reload = QPushButton("Neu laden")
        self.btn_folder = QPushButton("Ordner")
        self.btn_folder.setToolTip("Ordner mit den Zuordnungsdateien öffnen")
        self.btn_prio = QPushButton("Priorität")
        self.btn_pin = QPushButton("📌 Oben halten")
        self.btn_pin.setCheckable(True)
        self.btn_pin.setToolTip("Fenster immer über anderen Fenstern (z. B. Live) halten")
        title_row = QHBoxLayout()
        title_row.addWidget(self.header)
        title_row.addStretch()
        title_row.addWidget(self.btn_pin)
        outer.addLayout(title_row)
        top.addWidget(self.bank_label)
        for btn in self.bank_buttons:
            top.addWidget(btn)
        top.addSpacing(12)
        top.addStretch()
        for b in (self.btn_reload, self.btn_folder, self.btn_prio):
            top.addWidget(b)
        outer.addLayout(top)

        self.source_label = QLabel("")
        self.source_label.setStyleSheet("color: #888; font-size: 9pt;")
        self.source_label.setToolTip("")
        outer.addWidget(self.source_label)

        # Gehaeuse wie am Twister: dunkle Platte mit runden Ecken
        panel = QWidget()
        panel.setObjectName("panel")
        panel.setStyleSheet("#panel { background: #1c1c1c; border-radius: 18px; }")
        grid = QGridLayout(panel)
        grid.setSpacing(4)
        grid.setContentsMargins(10, 10, 10, 10)
        self.slots = []
        for i in range(SLOTS):
            slot = Slot(i)
            grid.addWidget(slot, i // 4, i % 4)
            self.slots.append(slot)
        outer.addWidget(panel, 1)   # Platte bekommt den freien Platz, nicht die Kopfzeile
        self.setCentralWidget(central)

        self.btn_pin.toggled.connect(self.set_pinned)
        geo = self.settings.value("geometry")
        if geo is not None:
            self.restoreGeometry(geo)
        else:
            self.resize(640, 700)
        pinned = str(self.settings.value("oben_halten", "false")).lower() == "true"
        self.btn_pin.setChecked(pinned)   # setzt bei True auch das Fenster-Flag

    def set_pinned(self, on):
        """Fenster ueber allen anderen halten (Fenster-Flag; unter XFCE/X11 erwartet zu gehen)."""
        # Korrektur 19.12.: Qt versteckt das Fenster beim Aendern der Flags. Darum VORHER merken,
        # ob es sichtbar war (nachher ist isVisible() immer False -> Fenster blieb unsichtbar).
        war_sichtbar = self.isVisible()
        self.setWindowFlag(Qt.WindowStaysOnTopHint, on)
        self.settings.setValue("oben_halten", on)
        self.btn_pin.setStyleSheet("QPushButton { background: #fc6; color: #111; }" if on else "")
        if war_sichtbar:
            self.show()

    def closeEvent(self, event):
        self.settings.setValue("geometry", self.saveGeometry())
        super().closeEvent(event)


class Controller:
    def __init__(self, window, live, twister):
        self.window = window
        self.live = live
        self.twister = twister

        self.current = None        # (spur, device) des gewaehlten Devices
        self.pending = None        # (spur, device), fuer das gerade Infos geladen werden
        self.pending_since = 0.0
        self.info = {}             # siehe INFO_KEYS
        self.page_names = []       # Seite -> Liste von Namen (wie in der Datei)
        self.pages = []            # Seite -> 16 x (Parameter-Index oder None)
        self.labels = []           # Seite -> 16 x (Anzeigename, fehlt?)
        self.positions = {}        # Parameter-Index -> [(seite, slot), …]
        self.minmax = {}           # Parameter-Index -> (min, max, quantisiert)
        self.value_text = {}       # Parameter-Index -> Klartextwert
        self.listening = []        # angemeldete Wert-Listener (spur, device, index)
        self.last_turn = {}        # CC -> Zeitpunkt der letzten Drehung
        self.page = 0
        self.track_name = ""
        self.map_path = None
        self.prio_error = None
        self.colors, self.colors_info = twister_colors.load_colors()
        self.relativ, self.rel = twister_colors.load_relative()
        self.values = {}           # Parameter-Index -> aktueller Wert (fuer relative Regler)
        self.rel_acc = {}          # CC -> Zaehler fuer Umschalter
        self.rel_last = {}         # CC -> Zeit der letzten relativen Nachricht

        live.message.connect(self.on_live)
        twister.encoder_turned.connect(self.on_encoder)
        twister.bank_changed.connect(self.set_page)
        window.btn_reload.clicked.connect(self.reload)
        window.btn_folder.clicked.connect(self.open_folder)
        window.btn_prio.clicked.connect(self.open_priority)
        for b, btn in enumerate(window.bank_buttons):
            btn.clicked.connect(lambda _=False, b=b: self.goto_page(b))
        for slot in window.slots:
            slot.clicked.connect(self.assign_slot)

        # AbletonOSC protokolliert sonst jede Wertaenderung in seine Logdatei
        live.send("/live/api/set/log_level", "warning")

        self.last_selected = time.monotonic()
        self.timer = QTimer()
        self.timer.timeout.connect(self.poll)
        self.timer.start(POLL_MS)
        self.show_page()   # Farben schon vor dem ersten Device zeigen

    # ---------------------------------------------------------------- Live -> Programm
    def on_live(self, address, values):
        if address == "/live/view/get/selected_device":
            if len(values) >= 2:
                self.last_selected = time.monotonic()
                self.on_selected((spur_id(values[0]), int(values[1])))
        elif address == "/live/error":
            # Korrektur 19.12.: frueher setzte JEDE Fehlermeldung zurueck – auch Fehler beim
            # (Ab-)Melden von Listenern; das fuehrte mit "Observer not connected" zu einer
            # Endlosschleife. Jetzt nur ins Terminal; "kein Device" erkennt poll() daran,
            # dass die Abfrage des gewaehlten Devices ausbleibt.
            # 20.12.: "None is not in list" kommt bei jeder Abfrage (alle 250 ms), solange in
            # Live kein Device gewaehlt ist (AbletonOSC sucht None in der Device-Liste) – harmlos,
            # darum nicht mehr ausgeben.
            if any("None is not in list" in str(v) for v in values):
                return
            print("AbletonOSC-Fehler:", *values, file=sys.stderr)
        elif address.startswith("/live/device/get/parameters/"):
            self.on_info(address.rsplit("/", 1)[1], values, multi=True)
        elif address == "/live/device/get/name":
            self.on_info("device_name", values)
        elif address == "/live/device/get/class_name":
            self.on_info("class_name", values)
        elif address == "/live/track/get/name":
            if self.current and len(values) >= 2 and spur_id(values[0]) == self.current[0]:
                self.track_name = str(values[1])
                self.update_header()
        elif address == "/live/device/get/parameter/value":
            self.on_value(values)
        elif address == "/live/device/get/parameter/value_string":
            self.on_value_string(values)

    def poll(self):
        """Alle 250 ms: gewaehltes Device abfragen. Kommt 1 s lang keine gueltige Antwort
        (Return-/Master-Spur, Spur ohne Device, nichts gewaehlt), Anzeige zuruecksetzen."""
        self.live.send("/live/view/get/selected_device")
        if (self.current is not None or self.pending is not None) and \
                time.monotonic() - self.last_selected > NO_DEVICE_AFTER_S:
            self.reset("Kein Device gewählt")

    def on_selected(self, sel):
        if sel == self.current:
            return
        if sel == self.pending and time.monotonic() - self.pending_since < 2.0:
            return  # Antworten unterwegs; nach 2 s ohne Antwort neu anfragen
        self.request_device(sel)

    def request_device(self, sel):
        self.stop_listening()
        self.current = None
        self.pending = sel
        self.pending_since = time.monotonic()
        self.info = {}
        for what in ("name", "min", "max", "is_quantized"):
            self.live.send(f"/live/device/get/parameters/{what}", *sel)
        self.live.send("/live/device/get/name", *sel)
        self.live.send("/live/device/get/class_name", *sel)

    def on_info(self, what, values, multi=False):
        if self.pending is None or len(values) < 3 or (spur_id(values[0]), int(values[1])) != self.pending:
            return
        self.info[what] = list(values[2:]) if multi else str(values[2])
        if all(k in self.info for k in INFO_KEYS):
            self.setup_device()

    def setup_device(self):
        spur, device = self.current = self.pending
        self.pending = None
        names = self.info["name"]
        cls, dev_name = self.info["class_name"], self.info["device_name"]
        self.map_path = mapping.mapping_path(cls, dev_name)

        page_names = None
        source = f"Zuordnung: automatisch nach {mapping.PRIO_PATH.name} – keine Datei {self.map_path}"
        kurz = "Zuordnung: automatisch"
        if self.map_path.exists():
            try:
                page_names = mapping.load_pages(self.map_path)
                source = f"Zuordnung: {self.map_path}"
                kurz = f"Zuordnung: {self.map_path.name}"
            except (ValueError, OSError) as e:
                source = f"Fehler in {self.map_path}: {e} – Standard verwendet"
                kurz = f"Fehler in {self.map_path.name} – siehe Tooltip"
        if page_names is None:
            page_names = self.auto_pages(names)
            if self.prio_error:
                source += f" | {self.prio_error}"
                kurz += " (Fehler in prioritaet.toml – siehe Tooltip)"
        self.page_names = [list(p) for p in page_names]

        # Namen -> Index (erstes Vorkommen; 'Device On' ist normal Index 0)
        name_to_idx = {}
        for i, n in enumerate(names):
            name_to_idx.setdefault(n, i)

        self.pages, self.labels, self.positions = [], [], {}
        for p, pn in enumerate(page_names):
            idx_row, label_row = [], []
            for s in range(SLOTS):
                n = pn[s] if s < len(pn) else ""
                if not n:
                    idx_row.append(None)
                    label_row.append(("–", False))
                elif n in name_to_idx:
                    idx = name_to_idx[n]
                    idx_row.append(idx)
                    label_row.append((n, False))
                    self.positions.setdefault(idx, []).append((p, s))
                else:
                    idx_row.append(None)
                    label_row.append((f"? {n}", True))   # Name gibt es in diesem Device nicht
            self.pages.append(idx_row)
            self.labels.append(label_row)

        self.minmax = {i: (float(self.info["min"][i]), float(self.info["max"][i]),
                           bool(self.info["is_quantized"][i])) for i in self.positions}
        self.value_text = {}
        self.values = {}      # Werte gehoeren zum vorigen Device (gleiche Indizes!) -> leeren
        self.rel_acc = {}
        self.track_name = ""
        # kurz anzeigen, alles im Tooltip (Maus darueber)
        self.window.source_label.setText(kurz)
        self.window.source_label.setToolTip(f"{source}\n{self.colors_info}")
        if isinstance(spur, str):
            # Return-/Master-Spur: AbletonOSC liefert den Namen dafuer nicht -> selbst benennen
            self.track_name = "Master" if spur == "master" else f"Return {chr(65 + int(spur[1:]))}"
        else:
            self.live.send("/live/track/get/name", spur)
        if self.page >= len(self.pages):
            self.page = 0

        # Ringe aller 4 Baenke: zuerst auf 0, die Listener liefern gleich die echten Werte
        for p in range(PAGES):
            for s in range(SLOTS):
                self.twister.set_ring(p * SLOTS + s, 0)
        self.show_page()
        self.update_header()
        for idx in self.positions:
            # meldet sofort den aktuellen Wert (+ Text), danach jede Aenderung
            self.live.send("/live/device/start_listen/parameter/value", spur, device, idx)
            self.listening.append((spur, device, idx))

    def show_page(self):
        self.update_bank_buttons()
        labels = self.labels[self.page] if self.page < len(self.labels) else []
        idx_row = self.pages[self.page] if self.page < len(self.pages) else []
        for s, slot in enumerate(self.window.slots):
            slot.set_color(self.colors[self.page * SLOTS + s] if self.colors else None)
            if s < len(labels):
                name, missing = labels[s]
                idx = idx_row[s]
                if idx is None:
                    slot.show_param(name, "", missing, None)
                else:
                    slot.show_param(name, self.value_text.get(idx, ""), missing, self.frac(idx))
            else:
                slot.clear()

    def frac(self, idx):
        """Wert eines Parameters als 0..1 (fuer die LED-Punkte im Fenster), None wenn unbekannt."""
        if idx not in self.values or idx not in self.minmax:
            return None
        lo, hi, _ = self.minmax[idx]
        return 0.0 if hi <= lo else (self.values[idx] - lo) / (hi - lo)

    def update_slot_ring(self, idx):
        for p, s in self.positions.get(idx, []):
            if p == self.page:
                self.window.slots[s].set_ring(self.frac(idx))

    def update_bank_buttons(self):
        """Aktive Bank hervorheben; Baenke ohne zugeordnete Parameter abblenden."""
        for b, btn in enumerate(self.window.bank_buttons):
            belegt = b < len(self.pages) and any(i is not None for i in self.pages[b])
            if b == self.page:
                style = "background: #fc6; color: #111; font-weight: bold; border: 1px solid #fc6;"
            elif belegt:
                style = "background: #333; color: #ddd;"
            else:
                style = "background: #262626; color: #555;"
            btn.setStyleSheet(f"QPushButton {{ {style} border-radius: 4px; padding: 3px 0; }}")

    def set_page(self, page):
        if page != self.page and 0 <= page < PAGES:
            self.page = page
            self.show_page()

    def goto_page(self, page):
        """Seite im Fenster wechseln und den Twister auf dieselbe Bank schalten."""
        if 0 <= page < PAGES:
            self.set_page(page)
            self.twister.select_bank(page)

    def stop_listening(self):
        for spur, device, idx in self.listening:
            self.live.send("/live/device/stop_listen/parameter/value", spur, device, idx)
        self.listening = []

    def reset(self, text):
        self.stop_listening()
        self.current = None
        self.pending = None
        self.pages, self.labels, self.positions, self.page_names = [], [], {}, []
        self.window.header.setText(text)
        self.window.source_label.setText("")
        for slot in self.window.slots:
            slot.clear()
        self.show_page()
        for cc in range(SLOTS * PAGES):
            self.twister.set_ring(cc, 0)

    def update_header(self):
        if self.current is None:
            return
        teile = [t for t in (self.track_name, self.info.get("device_name", "")) if t]
        self.window.header.setText(" › ".join(teile) if teile else f"Spur {self.current[0] + 1}, Device {self.current[1] + 1}")

    def param_for(self, values):
        """Parameter-Index zu einer Wertmeldung (spur, device, index, …), sonst None."""
        if self.current is None or len(values) < 4:
            return None
        if (spur_id(values[0]), int(values[1])) != self.current:
            return None
        idx = int(values[2])
        return idx if idx in self.positions else None

    def on_value(self, values):
        idx = self.param_for(values)
        if idx is None:
            return
        lo, hi, _ = self.minmax[idx]
        ring = 0 if hi <= lo else round((float(values[3]) - lo) / (hi - lo) * 127)
        now = time.monotonic()
        # Eigenen Wert fuer relative Regler nachfuehren – aber nicht direkt nach einer eigenen
        # Drehung: dann sind die Rueckmeldungen von Live aelter als der eigene Wert.
        recent = any(now - self.last_turn.get(p * SLOTS + s, 0) <= ECHO_WINDOW_S
                     for p, s in self.positions[idx])
        if not recent or idx not in self.values:
            self.values[idx] = float(values[3])
            self.update_slot_ring(idx)
        for p, s in self.positions[idx]:
            cc = p * SLOTS + s
            # Rueckmeldung auf eine eigene Drehung nicht an den Ring zurueckschicken (sonst Ruckeln)
            if now - self.last_turn.get(cc, 0) > ECHO_WINDOW_S:
                self.twister.set_ring(cc, ring)

    def on_value_string(self, values):
        idx = self.param_for(values)
        if idx is None:
            return
        self.value_text[idx] = str(values[3])
        for p, s in self.positions[idx]:
            if p == self.page:
                self.window.slots[s].set_value_text(self.value_text[idx])

    # ------------------------------------------------------------- Twister -> Live
    def on_encoder(self, cc, value):
        page, s = divmod(cc, SLOTS)
        if page >= PAGES:
            return
        self.set_page(page)   # Fenster folgt der benutzten Bank
        if self.current is None or page >= len(self.pages):
            return
        idx = self.pages[page][s]
        if idx is None:
            return  # Regler frei
        lo, hi, quantized = self.minmax[idx]
        now = time.monotonic()
        if cc < len(self.relativ) and self.relativ[cc]:
            new = self.relative_step(cc, idx, value, lo, hi, quantized, now)
            if new is None:
                return
        else:
            new = lo + value / 127 * (hi - lo)
            if quantized:
                new = round(new)
        self.last_turn[cc] = now
        spur, device = self.current
        self.live.send("/live/device/set/parameter/value", spur, device, idx, float(new))

    def relative_step(self, cc, idx, value, lo, hi, quantized, now):
        """Relativer Regler: 65 = +1, 63 = -1 (auch 64+n / 64-n werden akzeptiert).
        -> neuer Wert oder None (noch kein Schritt, z. B. Umschalter)."""
        richtung = value - 64
        if richtung == 0 or idx not in self.values:
            return None
        cur = self.values[idx]
        n_rev = float(self.rel["nachrichten_pro_umdrehung"])
        if quantized:
            pro_schritt = max(1, round(n_rev / max(1, self.rel["umschalter_pro_umdrehung"])))
            acc = self.rel_acc.get(cc, 0)
            if acc and (acc > 0) != (richtung > 0):
                acc = 0   # Richtungswechsel: neu zaehlen
            acc += richtung
            if abs(acc) < pro_schritt:
                self.rel_acc[cc] = acc
                return None
            self.rel_acc[cc] = 0
            new = round(cur) + (1 if acc > 0 else -1)
        else:
            # Beschleunigung aus dem Abstand zur letzten Nachricht dieses Reglers
            dt = now - self.rel_last.get(cc, 0)
            self.rel_last[cc] = now
            rate = 1.0 / dt if dt > 0 else 1000.0          # Nachrichten pro Sekunde
            factor = min(self.rel["beschleunigung_max"], max(1.0, rate / REL_ACCEL_FROM))
            step = (hi - lo) / (n_rev * self.rel["umdrehungen_ganzer_bereich"])
            new = cur + richtung * step * factor
        new = min(hi, max(lo, new))
        self.values[idx] = new
        self.update_slot_ring(idx)
        # Ring sofort aus dem eigenen Wert setzen (Rueckmeldung von Live wird kurz ignoriert)
        ring = 0 if hi <= lo else round((new - lo) / (hi - lo) * 127)
        self.twister.set_ring(cc, ring)
        return new

    # ------------------------------------------------------------- Zuordnen im Fenster
    def assign_slot(self, slot_nr):
        if self.current is None:
            return
        names = self.info["name"]
        used = {}
        for p, pn in enumerate(self.page_names):
            for s, n in enumerate(pn):
                if n:
                    used.setdefault(n, f"S{p + 1}/{s + 1}")
        current = ""
        if self.page < len(self.page_names) and slot_nr < len(self.page_names[self.page]):
            current = self.page_names[self.page][slot_nr]
        title = f"Seite {self.page + 1}, Regler {slot_nr + 1}"
        dlg = ParamPicker(self.window, title, names, used, current)
        if dlg.exec() != QDialog.Accepted:
            return
        choice = dlg.choice()
        if choice is None or choice == current:
            return
        while len(self.page_names) <= self.page:
            self.page_names.append([])
        row = self.page_names[self.page]
        row.extend([""] * (SLOTS - len(row)))
        row[slot_nr] = choice
        text = mapping.pages_text(self.info["class_name"], self.info["device_name"],
                                  self.page_names, names)
        try:
            mapping.save_pages(self.map_path, text)
        except OSError as e:
            QMessageBox.warning(self.window, "twister-live", f"Speichern fehlgeschlagen:\n{e}")
            return
        self.reload()

    def auto_pages(self, names):
        fest, woerter, hinten, self.prio_error = mapping.load_priority()
        return mapping.priority_pages(names, fest, woerter, hinten)

    # ------------------------------------------------------------- Knoepfe
    def reload(self):
        self.colors, self.colors_info = twister_colors.load_colors()
        self.relativ, self.rel = twister_colors.load_relative()
        self.show_page()
        if self.current is not None:
            self.request_device(self.current)

    def open_folder(self):
        folder = self.map_path.parent if self.map_path else mapping.BASE_DIR
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def open_priority(self):
        mapping.load_priority()   # legt die Datei an, falls sie fehlt
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(mapping.PRIO_PATH)))

    def close(self):
        self.timer.stop()
        self.stop_listening()


def run():
    app = QApplication(sys.argv)
    try:
        twister = Twister()
    except RuntimeError as e:
        QMessageBox.critical(None, "twister-live", str(e))
        return
    try:
        live = LiveLink()
    except OSError as e:
        QMessageBox.critical(None, "twister-live",
                             f"Port 11001 nicht verfügbar ({e}).\nLäuft run-console.py oder ein zweites twister-live?")
        twister.close()
        return
    window = MainWindow()
    controller = Controller(window, live, twister)
    window.show()
    code = app.exec()
    controller.close()
    live.close()
    twister.close()
    sys.exit(code)
