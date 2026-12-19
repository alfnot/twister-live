"""Verbindungstest fuer twister-live.

1. Listet die MIDI-Ein-/Ausgaenge, die mido (python-rtmidi) sieht.
2. Fragt AbletonOSC nach dem gewaehlten Device und dessen Parameternamen.

Start:  uv run probe.py
Hinweis: run-console.py von AbletonOSC darf nicht gleichzeitig laufen
(beide brauchen Port 11001 fuer die Antworten).
"""

import threading
import time

import mido
from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_server import ThreadingOSCUDPServer
from pythonosc.udp_client import SimpleUDPClient

LIVE_HOST = "127.0.0.1"
LIVE_PORT = 11000   # AbletonOSC empfaengt hier
REPLY_PORT = 11001  # AbletonOSC antwortet hierhin


def main():
    print("MIDI-Eingaenge:")
    for name in mido.get_input_names():
        print("  ", name)
    print("MIDI-Ausgaenge:")
    for name in mido.get_output_names():
        print("  ", name)

    antworten = {}
    ereignis = threading.Event()

    def merken(adresse, *werte):
        antworten[adresse] = werte
        ereignis.set()

    dispatcher = Dispatcher()
    dispatcher.set_default_handler(merken)
    server = ThreadingOSCUDPServer(("127.0.0.1", REPLY_PORT), dispatcher)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    client = SimpleUDPClient(LIVE_HOST, LIVE_PORT)

    def frage(adresse, *werte, warten=1.0):
        ereignis.clear()
        client.send_message(adresse, list(werte))
        ereignis.wait(warten)
        time.sleep(0.1)
        return antworten.get(adresse)

    auswahl = frage("/live/view/get/selected_device")
    print("Gewaehltes Device (Spur, Device):", auswahl)
    if auswahl and len(auswahl) >= 2:
        spur, device = auswahl[0], auswahl[1]
        namen = frage("/live/device/get/parameters/name", spur, device)
        print("Parameternamen:", namen)
    else:
        print("Keine Antwort von AbletonOSC (laeuft Live? Device gewaehlt?)")
        if "/live/error" in antworten:
            print("Fehler von Live:", antworten["/live/error"])

    server.shutdown()


if __name__ == "__main__":
    main()
