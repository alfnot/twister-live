"""MIDI-Verbindung zum Midi Fighter Twister (mido + python-rtmidi).

Gemessen am 19.12.2026 (aseqdump, Preset djtt-ableton):
- Drehen: Control Change auf MIDI-Kanal 1 (mido: channel=0), absolut 0-127,
  Regler oben links = CC 0 (Bank 1: CC 0-15)
- Druecken: Note on/off auf MIDI-Kanal 2 (mido: channel=1)
- Ein CC an den Twister zurueck setzt den LED-Ring (und die Position).

Der Port wird ueber den Namen gesucht, weil sich die ALSA-Nummer (24:0)
nach Neustart oder Umstecken aendern kann.
"""

import mido
from PySide6.QtCore import QObject, Signal

PORT_NAME_PART = "Midi Fighter Twister"
ENCODER_CHANNEL = 0  # MIDI-Kanal 1


def _find_port(names):
    for name in names:
        if PORT_NAME_PART in name:
            return name
    return None


class Twister(QObject):
    # Regler-Nummer (CC), Wert 0-127
    encoder_turned = Signal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        in_name = _find_port(mido.get_input_names())
        out_name = _find_port(mido.get_output_names())
        if in_name is None or out_name is None:
            raise RuntimeError("Midi Fighter Twister nicht gefunden (angeschlossen?)")
        self.port_name = in_name
        # callback laeuft in einem rtmidi-Thread -> Signal -> Qt-Haupt-Thread
        self._in = mido.open_input(in_name, callback=self._on_midi)
        self._out = mido.open_output(out_name)

    def _on_midi(self, msg):
        if msg.type == "control_change" and msg.channel == ENCODER_CHANNEL:
            self.encoder_turned.emit(msg.control, msg.value)

    def set_ring(self, encoder, value):
        """LED-Ring (und Position) eines Reglers setzen, value 0-127."""
        value = max(0, min(127, int(value)))
        self._out.send(mido.Message("control_change", channel=ENCODER_CHANNEL,
                                    control=encoder, value=value))

    def close(self):
        self._in.close()
        self._out.close()
