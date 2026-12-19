"""twister-live 0.1: Hauptprogramm (Steuerlogik + Fenster).

Umfang 0.1 (abgesprochen 19.12.2026):
- nur Twister-Bank 1 (CC 0-15)
- die ersten 16 Parameter des gewaehlten Devices, ohne "Device On" (Index 0)
- absolute Regler, Preset im Twister unveraendert
- Fenster 4x4 mit Name und Wert; LED-Ringe folgen den Werten aus Live
- noch keine Farben, Seiten, Zuordnungsdateien

Ablauf:
- alle 250 ms fragen, welches Device gewaehlt ist (AbletonOSC hat dafuer keinen Listener)
- bei Wechsel: alte Listener abmelden, Name/Min/Max/is_quantized holen,
  dann pro Parameter einen Wert-Listener anmelden
- Regler gedreht -> Wert umrechnen -> an Live senden
- Wert aus Live -> Fenster und LED-Ring aktualisieren
"""

import sys
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QApplication, QFrame, QGridLayout, QLabel,
                               QMainWindow, QMessageBox, QVBoxLayout, QWidget)

from . import __version__
from .live_link import LiveLink
from .twister import Twister

SLOTS = 16
POLL_MS = 250
ECHO_WINDOW_S = 0.3  # so lange nach einer Drehung keine Rueckmeldung an denselben Ring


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

    def show_param(self, name, value_text=""):
        self.name.setText(name)
        self.value.setText(value_text)

    def clear(self):
        self.show_param("–", "")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"twister-live {__version__}")
        central = QWidget()
        central.setObjectName("central")
        central.setStyleSheet("#central { background: #1e1e1e; }")
        outer = QVBoxLayout(central)
        self.header = QLabel("Warte auf Live …")
        self.header.setStyleSheet("color: #eee; font-size: 12pt; font-weight: bold;")
        outer.addWidget(self.header)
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
        self.info = {}             # names, min, max, is_quantized
        self.param_index = []      # Slot -> Parameter-Index in Live
        self.minmax = {}           # Parameter-Index -> (min, max, quantisiert)
        self.listening = []        # angemeldete Wert-Listener (spur, device, index)
        self.last_turn = {}        # Slot -> Zeitpunkt der letzten Drehung
        self.device_name = ""
        self.track_name = ""

        live.message.connect(self.on_live)
        twister.encoder_turned.connect(self.on_encoder)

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
            self.on_param_info(address.rsplit("/", 1)[1], values)
        elif address == "/live/device/get/name":
            if len(values) >= 3 and tuple(values[:2]) == self.current:
                self.device_name = str(values[2])
                self.update_header()
        elif address == "/live/track/get/name":
            if self.current and len(values) >= 2 and int(values[0]) == self.current[0]:
                self.track_name = str(values[1])
                self.update_header()
        elif address == "/live/device/get/parameter/value":
            self.on_value(values)
        elif address == "/live/device/get/parameter/value_string":
            self.on_value_string(values)

    def on_selected(self, sel):
        if sel == self.current or sel == self.pending:
            return
        self.stop_listening()
        self.current = None
        self.pending = sel
        self.info = {}
        for what in ("name", "min", "max", "is_quantized"):
            self.live.send(f"/live/device/get/parameters/{what}", *sel)

    def on_param_info(self, what, values):
        if self.pending is None or len(values) < 2 or (int(values[0]), int(values[1])) != self.pending:
            return
        self.info[what] = list(values[2:])
        if all(k in self.info for k in ("name", "min", "max", "is_quantized")):
            self.setup_device()

    def setup_device(self):
        spur, device = self.current = self.pending
        self.pending = None
        names = self.info["name"]
        # Index 0 = "Device On" -> ueberspringen
        self.param_index = [i for i in range(len(names)) if i != 0][:SLOTS]
        self.minmax = {i: (float(self.info["min"][i]), float(self.info["max"][i]),
                           bool(self.info["is_quantized"][i])) for i in self.param_index}
        self.device_name = ""
        self.track_name = ""
        self.update_header()
        self.live.send("/live/device/get/name", spur, device)
        self.live.send("/live/track/get/name", spur)
        for slot_nr, slot in enumerate(self.window.slots):
            if slot_nr < len(self.param_index):
                slot.show_param(names[self.param_index[slot_nr]])
            else:
                slot.clear()
                self.twister.set_ring(slot_nr, 0)
        for idx in self.param_index:
            # meldet sofort den aktuellen Wert (+ Text), danach jede Aenderung
            self.live.send("/live/device/start_listen/parameter/value", spur, device, idx)
            self.listening.append((spur, device, idx))

    def stop_listening(self):
        for spur, device, idx in self.listening:
            self.live.send("/live/device/stop_listen/parameter/value", spur, device, idx)
        self.listening = []

    def reset(self, text):
        self.stop_listening()
        self.current = None
        self.pending = None
        self.param_index = []
        self.window.header.setText(text)
        for slot_nr, slot in enumerate(self.window.slots):
            slot.clear()
            self.twister.set_ring(slot_nr, 0)

    def update_header(self):
        if self.current is None:
            return
        teile = [t for t in (self.track_name, self.device_name) if t]
        self.window.header.setText(" › ".join(teile) if teile else f"Spur {self.current[0] + 1}, Device {self.current[1] + 1}")

    def slot_for(self, values):
        """Slot-Nummer zu einer Wertmeldung (spur, device, index, …), sonst None."""
        if self.current is None or len(values) < 4:
            return None
        if (int(values[0]), int(values[1])) != self.current:
            return None
        idx = int(values[2])
        return self.param_index.index(idx) if idx in self.param_index else None

    def on_value(self, values):
        slot_nr = self.slot_for(values)
        if slot_nr is None:
            return
        idx = int(values[2])
        lo, hi, _ = self.minmax[idx]
        cc = 0 if hi <= lo else round((float(values[3]) - lo) / (hi - lo) * 127)
        # Rueckmeldung auf eine eigene Drehung nicht an den Ring zurueckschicken (sonst Ruckeln)
        if time.monotonic() - self.last_turn.get(slot_nr, 0) > ECHO_WINDOW_S:
            self.twister.set_ring(slot_nr, cc)

    def on_value_string(self, values):
        slot_nr = self.slot_for(values)
        if slot_nr is None:
            return
        slot = self.window.slots[slot_nr]
        slot.value.setText(str(values[3]))

    # ------------------------------------------------------------- Twister -> Live
    def on_encoder(self, cc, value):
        if self.current is None or cc >= len(self.param_index):
            return  # andere Bank oder kein Parameter auf diesem Regler
        idx = self.param_index[cc]
        lo, hi, quantized = self.minmax[idx]
        new = lo + value / 127 * (hi - lo)
        if quantized:
            new = round(new)
        self.last_turn[cc] = time.monotonic()
        spur, device = self.current
        self.live.send("/live/device/set/parameter/value", spur, device, idx, float(new))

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
    window.resize(700, 420)
    window.show()
    code = app.exec()
    controller.close()
    live.close()
    twister.close()
    sys.exit(code)
