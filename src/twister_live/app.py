"""twister-live: Hauptprogramm (Steuerlogik + Fenster).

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

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QMainWindow, QMessageBox, QPushButton,
                               QVBoxLayout, QWidget)

from . import __version__
from . import mapping
from .live_link import LiveLink
from .twister import Twister

SLOTS = mapping.SLOTS
PAGES = mapping.PAGES
POLL_MS = 250
ECHO_WINDOW_S = 0.3  # so lange nach einer Drehung keine Rueckmeldung an denselben Ring
INFO_KEYS = ("name", "min", "max", "is_quantized", "device_name", "class_name")


class Slot(QFrame):
    """Ein Feld im 4x4-Raster = ein Twister-Regler."""

    def __init__(self, number):
        super().__init__()
        self.setFrameShape(QFrame.StyledPanel)
        self.setMinimumSize(150, 70)
        self.setStyleSheet("Slot { background: #2b2b2b; border: 1px solid #444; border-radius: 6px; }"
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

    def show_param(self, name, value_text="", missing=False):
        self.name.setText(name)
        self.name.setStyleSheet("font-weight: bold; font-size: 11pt;"
                                + (" color: #e77;" if missing else ""))
        self.value.setText(value_text)

    def clear(self):
        self.show_param("–", "")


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
        self.btn_template = QPushButton("Vorlage erzeugen")
        self.btn_reload = QPushButton("Neu laden")
        self.btn_folder = QPushButton("Ordner öffnen")
        top.addWidget(self.header)
        top.addStretch()
        top.addWidget(self.page_label)
        for b in (self.btn_template, self.btn_reload, self.btn_folder):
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

        live.message.connect(self.on_live)
        twister.encoder_turned.connect(self.on_encoder)
        twister.bank_changed.connect(self.set_page)
        window.btn_template.clicked.connect(self.make_template)
        window.btn_reload.clicked.connect(self.reload)
        window.btn_folder.clicked.connect(self.open_folder)

        # AbletonOSC protokolliert sonst jede Wertaenderung in seine Logdatei
        live.send("/live/api/set/log_level", "warning")

        self.timer = QTimer()
        self.timer.timeout.connect(lambda: live.send("/live/view/get/selected_device"))
        self.timer.start(POLL_MS)

    # ---------------------------------------------------------------- Live -> Programm
    def on_live(self, address, values):
        if address == "/live/view/get/selected_device":
            if len(values) >= 2:
                self.on_selected((int(values[0]), int(values[1])))
        elif address == "/live/error":
            # z. B. Return-/Master-Spur gewaehlt oder Spur ohne Device
            if self.current is not None or self.pending is not None:
                self.reset("Kein Device auf einer normalen Spur gewählt")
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
        source = f"Zuordnung: Standard (Lives Reihenfolge) – keine Datei {self.map_path}"
        if self.map_path.exists():
            try:
                page_names = mapping.load_pages(self.map_path)
                source = f"Zuordnung: {self.map_path}"
            except (ValueError, OSError) as e:
                source = f"Fehler in {self.map_path}: {e} – Standard verwendet"
        if page_names is None:
            page_names = mapping.default_pages(names)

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
        self.window.source_label.setText(source)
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
        self.window.page_label.setText(f"Seite {self.page + 1}/{n_pages}" if self.current else "")
        labels = self.labels[self.page] if self.page < len(self.labels) else []
        idx_row = self.pages[self.page] if self.page < len(self.pages) else []
        for s, slot in enumerate(self.window.slots):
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

    def stop_listening(self):
        for spur, device, idx in self.listening:
            self.live.send("/live/device/stop_listen/parameter/value", spur, device, idx)
        self.listening = []

    def reset(self, text):
        self.stop_listening()
        self.current = None
        self.pending = None
        self.pages, self.labels, self.positions = [], [], {}
        self.window.header.setText(text)
        self.window.page_label.setText("")
        self.window.source_label.setText("")
        for slot in self.window.slots:
            slot.clear()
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
        new = lo + value / 127 * (hi - lo)
        if quantized:
            new = round(new)
        self.last_turn[cc] = time.monotonic()
        spur, device = self.current
        self.live.send("/live/device/set/parameter/value", spur, device, idx, float(new))

    # ------------------------------------------------------------- Knoepfe
    def make_template(self):
        if self.current is None:
            QMessageBox.information(self.window, "twister-live", "Kein Device gewählt.")
            return
        text = mapping.template_text(self.info["class_name"], self.info["device_name"], self.info["name"])
        if mapping.write_template(self.map_path, text):
            QMessageBox.information(self.window, "twister-live",
                                    f"Vorlage geschrieben:\n{self.map_path}\n\n"
                                    "Im Texteditor umsortieren, speichern, dann 'Neu laden'.")
        else:
            QMessageBox.warning(self.window, "twister-live",
                                f"Datei existiert schon, nicht überschrieben:\n{self.map_path}")

    def reload(self):
        if self.current is not None:
            self.request_device(self.current)

    def open_folder(self):
        folder = self.map_path.parent if self.map_path else mapping.BASE_DIR
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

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
    window.resize(820, 460)
    window.show()
    code = app.exec()
    controller.close()
    live.close()
    twister.close()
    sys.exit(code)
