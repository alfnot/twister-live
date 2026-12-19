"""twister-live: Hauptprogramm (Steuerlogik + Fenster).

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

import sys
import time

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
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


class Slot(QFrame):
    """Ein Feld im 4x4-Raster = ein Twister-Regler. Anklicken = Parameter zuordnen."""

    clicked = Signal(int)

    def __init__(self, number):
        super().__init__()
        self.slot_nr = number
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Klicken, um einen Parameter zuzuordnen")
        self.setFrameShape(QFrame.StyledPanel)
        self.setMinimumSize(150, 70)
        self.setStyleSheet("Slot { background: #2b2b2b; border: 1px solid #444; border-radius: 6px; }"
                           "Slot:hover { border: 1px solid #888; }"
                           "QLabel { color: #ddd; background: transparent; }")
        layout = QVBoxLayout(self)
        self.number = QLabel(str(number + 1))
        self.number.setStyleSheet("color: #777; font-size: 9pt;")
        self.name = QLabel("–")
        self.name.setStyleSheet("font-weight: bold; font-size: 11pt;")
        self.name.setWordWrap(True)
        self.value = QLabel("")
        self.value.setStyleSheet("font-size: 10pt; color: #9fd;")
        for w in (self.number, self.name, self.value):
            layout.addWidget(w)
        layout.addStretch()
        # Farbbalken wie das Farbsegment unten am Twister-Regler
        self.bar = QFrame()
        self.bar.setFixedHeight(7)
        layout.addWidget(self.bar)
        self.set_color(None)

    def set_color(self, color):
        """color = '#rrggbb' oder None (Regler am Twister dunkel)."""
        # Nummer bleibt grau: reines Blau (z. B. #0009ff) ist auf dunklem Grund schlecht lesbar
        if color:
            self.bar.setStyleSheet(f"background: {color}; border: none; border-radius: 3px;")
        else:
            self.bar.setStyleSheet("background: #333; border: none; border-radius: 3px;")

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.slot_nr)
        super().mousePressEvent(event)

    def show_param(self, name, value_text="", missing=False):
        self.name.setText(name)
        self.name.setStyleSheet("font-weight: bold; font-size: 11pt;"
                                + (" color: #e77;" if missing else ""))
        self.value.setText(value_text)

    def clear(self):
        self.show_param("–", "")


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
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"twister-live {__version__}")
        central = QWidget()
        central.setObjectName("central")
        central.setStyleSheet("#central { background: #1e1e1e; }"
                              "QPushButton { background: #333; color: #ddd; border: 1px solid #555;"
                              " border-radius: 4px; padding: 3px 8px; }"
                              "QPushButton:hover { background: #3d3d3d; }")
        outer = QVBoxLayout(central)

        top = QHBoxLayout()
        self.header = QLabel("Warte auf Live …")
        self.header.setStyleSheet("color: #eee; font-size: 12pt; font-weight: bold;")
        self.page_label = QLabel("")
        self.page_label.setStyleSheet("color: #fc6; font-size: 11pt; font-weight: bold;")
        self.btn_prev = QPushButton("<")
        self.btn_next = QPushButton(">")
        for b in (self.btn_prev, self.btn_next):
            b.setFixedWidth(28)
        self.btn_template = QPushButton("Vorlage erzeugen")
        self.btn_reload = QPushButton("Neu laden")
        self.btn_folder = QPushButton("Ordner öffnen")
        self.btn_prio = QPushButton("Priorität")
        top.addWidget(self.header)
        top.addStretch()
        top.addWidget(self.btn_prev)
        top.addWidget(self.page_label)
        top.addWidget(self.btn_next)
        for b in (self.btn_template, self.btn_reload, self.btn_folder, self.btn_prio):
            top.addWidget(b)
        outer.addLayout(top)

        self.source_label = QLabel("")
        self.source_label.setStyleSheet("color: #888; font-size: 9pt;")
        outer.addWidget(self.source_label)

        grid = QGridLayout()
        self.slots = []
        for i in range(SLOTS):
            slot = Slot(i)
            grid.addWidget(slot, i // 4, i % 4)
            self.slots.append(slot)
        outer.addLayout(grid)
        self.setCentralWidget(central)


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
        window.btn_template.clicked.connect(self.make_template)
        window.btn_reload.clicked.connect(self.reload)
        window.btn_folder.clicked.connect(self.open_folder)
        window.btn_prio.clicked.connect(self.open_priority)
        window.btn_prev.clicked.connect(lambda: self.goto_page(self.page - 1))
        window.btn_next.clicked.connect(lambda: self.goto_page(self.page + 1))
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
                self.on_selected((int(values[0]), int(values[1])))
        elif address == "/live/error":
            # Korrektur 19.12.: frueher setzte JEDE Fehlermeldung zurueck – auch Fehler beim
            # (Ab-)Melden von Listenern; das fuehrte mit "Observer not connected" zu einer
            # Endlosschleife. Jetzt nur ins Terminal; "kein Device" erkennt poll() daran,
            # dass die Abfrage des gewaehlten Devices ausbleibt.
            print("AbletonOSC-Fehler:", *values, file=sys.stderr)
        elif address.startswith("/live/device/get/parameters/"):
            self.on_info(address.rsplit("/", 1)[1], values, multi=True)
        elif address == "/live/device/get/name":
            self.on_info("device_name", values)
        elif address == "/live/device/get/class_name":
            self.on_info("class_name", values)
        elif address == "/live/track/get/name":
            if self.current and len(values) >= 2 and int(values[0]) == self.current[0]:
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
            self.reset("Kein Device auf einer normalen Spur gewählt")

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
        if self.pending is None or len(values) < 3 or (int(values[0]), int(values[1])) != self.pending:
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
        if self.map_path.exists():
            try:
                page_names = mapping.load_pages(self.map_path)
                source = f"Zuordnung: {self.map_path}"
            except (ValueError, OSError) as e:
                source = f"Fehler in {self.map_path}: {e} – Standard verwendet"
        if page_names is None:
            page_names = self.auto_pages(names)
            if self.prio_error:
                source += f" | {self.prio_error}"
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
        self.track_name = ""
        self.window.source_label.setText(f"{source} | {self.colors_info}")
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
        n_pages = max(1, len(self.pages))
        if self.current:
            extra = "" if self.page < len(self.pages) else " (leer)"
            self.window.page_label.setText(f"Seite {self.page + 1}/{n_pages}{extra}")
        else:
            self.window.page_label.setText("")
        labels = self.labels[self.page] if self.page < len(self.labels) else []
        idx_row = self.pages[self.page] if self.page < len(self.pages) else []
        for s, slot in enumerate(self.window.slots):
            slot.set_color(self.colors[self.page * SLOTS + s] if self.colors else None)
            if s < len(labels):
                name, missing = labels[s]
                idx = idx_row[s]
                slot.show_param(name, self.value_text.get(idx, "") if idx is not None else "", missing)
            else:
                slot.clear()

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
        self.window.page_label.setText("")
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
        if (int(values[0]), int(values[1])) != self.current:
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
                self.window.slots[s].value.setText(self.value_text[idx])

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
    def make_template(self):
        if self.current is None:
            QMessageBox.information(self.window, "twister-live", "Kein Device gewählt.")
            return
        names = self.info["name"]
        text = mapping.pages_text(self.info["class_name"], self.info["device_name"],
                                  self.auto_pages(names), names)
        if mapping.write_template(self.map_path, text):
            QMessageBox.information(self.window, "twister-live",
                                    f"Vorlage geschrieben:\n{self.map_path}\n\n"
                                    "Im Texteditor umsortieren, speichern, dann 'Neu laden'.")
        else:
            QMessageBox.warning(self.window, "twister-live",
                                f"Datei existiert schon, nicht überschrieben:\n{self.map_path}")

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
    window.resize(960, 470)
    window.show()
    code = app.exec()
    controller.close()
    live.close()
    twister.close()
    sys.exit(code)
