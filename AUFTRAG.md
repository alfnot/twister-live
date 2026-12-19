# twister-live – AUFTRAG (Version 2, 19.12.2026)

Rechner: Musik-Rechner (cachyos-musik), Live 12.4.7 nativ (linux-native-ableton), Shell fish
Ordner: ~/src/twister-live (uv-Projekt, Python 3.14)

## Ziel
Midi Fighter Twister als Device-Steuerung für Ableton Live, mit Anzeige, welcher Regler welchen
Parameter bedient (Ersatz für Twister Sister aus Bitwig). Steuerung und Anzeige aus einem Programm
(Variante C2), damit Fenster und Regler immer zusammenpassen.

## Aufbau
- AbletonOSC (ideoforms, Commit 0ca6821) als Bedienoberfläche in Live (Platz 4), Ports 11000/11001
- twister-live: liest Twister per MIDI (mido + python-rtmidi), setzt Parameter über OSC,
  meldet Wert-Listener an, schickt Werte an die LED-Ringe, zeigt 4×4-Fenster (PySide6)
- Dateien: `src/twister_live/app.py` (Logik + Fenster), `live_link.py` (OSC), `twister.py` (MIDI),
  `mapping.py` (Zuordnungsdateien)
- Start: `uv run twister-live`
- `probe.py`: Verbindungstest (MIDI-Ports, gewähltes Device, Parameternamen)

## Entscheidungen
- C2 statt C1 (nur Anzeige) – Reihenfolge von Anzeige und Steuerung garantiert gleich
- Twister Overlay (M4L) verworfen: nur macOS getestet, Web-Ansicht, M4L ungetestet
- Version 0.1: nur Bank 1, erste 16 Parameter ohne „Device On“ (Index 0), absolute Regler,
  jetziges Twister-Preset, keine Farben/Seiten/Zuordnungsdateien
- Gewähltes Device: alle 250 ms abfragen (AbletonOSC hat keinen Listener dafür)
- AbletonOSC-Log auf „warning“ (sonst wird jede Wertänderung protokolliert)
- 0.2: Zuordnungsdateien pro Device (TOML, Zuordnung nach Parametername, Seite = Twister-Bank 1–4)
  - Ablage `~/.config/twister-live/devices/live/<Klassenname>.toml` (Live-Devices) bzw.
    `…/plugins/<angezeigter Name>.toml` (Plugins, Racks, Max-Devices)
  - Knopf „Vorlage erzeugen“ (alle Parameter in Lives Reihenfolge, Rest als Kommentar; überschreibt nie),
    „Neu laden“, „Ordner öffnen“
  - ohne Datei: Lives Reihenfolge ohne „Device On“, 16 pro Seite, max. 4 Seiten
  - unbekannter Name in der Datei → Feld rot mit „? Name“
  - Fenster zeigt die Seite der zuletzt gedrehten Bank

## Befunde
- AbletonOSC läuft im nativen Live 12 (Log + Port 11000 geprüft)
- Twister (Preset djtt-ableton, aseqdump): Drehen = CC auf Kanal 1, absolut, oben links CC 0,
  ca. 1,7 Werte pro Raste; Drücken = Note on/off Note 0 auf Kanal 2
- Klassennamen (AbletonOSC `/live/device/get/class_name`): Hybrid Reverb → „Hybrid“,
  Presswerk (VST3) → „PluginDevice“ → Plugins müssen nach Namen erkannt werden
- mido sieht den Twister als „Midi Fighter Twister:Midi Fighter Twister MIDI 1 24:0“
- Beispiel-Hall-Device: 55 Parameter, Lives interne Reihenfolge unpraktisch (Decay, Size weit hinten)
  → Seiten und Zuordnungsdateien pro Device nötig

## Voraussetzungen zum Testen
- In Live: Bedienoberfläche „Twister“ (Platz 3) auf „Keine“, beim Twister-Eingang „Remote“ aus
  (sonst reagieren DJTT-Skript und twister-live auf dieselben Regler)
- AbletonOSC-Konsole (run-console.py) darf nicht gleichzeitig laufen (Port 11001)

## Bekannte Grenzen 0.1
- Return-/Master-Spur: AbletonOSC liefert kein gewähltes Device (sucht nur normale Spuren)
- Wird das gewählte Device gelöscht/verschoben, können Listener-Abmeldungen in AbletonOSC Fehler werfen
- Echo-Schutz: 0,3 s nach einer Drehung keine Rückmeldung an denselben Ring

## Stand
- 0.1 läuft (19.12., Commit be6b54f, GitHub alfnot/twister-live privat)
- 0.2 geschrieben, offline mit nachgebildetem Live/Twister geprüft (Bildschirmfoto); echter Test offen

## Offen / nächste Schritte
- 0.2 testen; prüfen, ob der Twister beim Bankwechsel eine Meldung sendet (vermutet: Kanal 4, CC 0–3)
- Farben (in Zuordnungsdatei), Klassennamen von Racks/Max-Devices prüfen
- absolut vs. relativ (feinere Auflösung)
- AbletonOSC nur auf 127.0.0.1 lauschen lassen (jetzt 0.0.0.0)
