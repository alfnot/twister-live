"""Verbindung zu Ableton Live ueber AbletonOSC.

Senden: UDP an 127.0.0.1:11000 (AbletonOSC empfaengt dort).
Empfangen: UDP auf 127.0.0.1:11001 (AbletonOSC antwortet dorthin).

Der OSC-Server laeuft in einem eigenen Thread. Jede eingehende Nachricht wird
als Qt-Signal weitergegeben; Qt stellt sie dann im Haupt-Thread zu.
"""

import threading

from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_server import ThreadingOSCUDPServer
from pythonosc.udp_client import SimpleUDPClient
from PySide6.QtCore import QObject, Signal

LIVE_HOST = "127.0.0.1"
LIVE_PORT = 11000
REPLY_PORT = 11001


class LiveLink(QObject):
    # Adresse, Werte-Tupel
    message = Signal(str, tuple)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._client = SimpleUDPClient(LIVE_HOST, LIVE_PORT)
        dispatcher = Dispatcher()
        dispatcher.set_default_handler(self._on_message)
        # Wirft OSError, wenn Port 11001 belegt ist (z. B. run-console.py laeuft)
        self._server = ThreadingOSCUDPServer(("127.0.0.1", REPLY_PORT), dispatcher)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def _on_message(self, address, *values):
        self.message.emit(address, tuple(values))

    def send(self, address, *values):
        self._client.send_message(address, list(values))

    def close(self):
        self._server.shutdown()
        self._server.server_close()
