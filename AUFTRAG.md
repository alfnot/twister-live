# twister-live – AUFTRAG (Version 19, 20.12.2026)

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
- 0.3: Zuordnen im Fenster (Variante A gewählt; B „Lernen in Live“ und C „Ziehen“ zurückgestellt)
  - Feld anklicken → Liste aller Parameter mit Suchfeld (schon belegte grau mit „S<Seite>/<Regler>“),
    „– frei –“ leert das Feld → Datei wird sofort gespeichert (ganz neu geschrieben, eigene
    Kommentare gehen verloren) und neu geladen
  - Knöpfe < > zum Blättern im Fenster; leere Seiten bis Bank 4 lassen sich so neu belegen
  - < > schalten auch den Twister auf dieselbe Bank (Lösung a; b „nur Twister bestimmt“ und
    c „nur Hinweis“ verworfen). Twister → Fenster weiterhin über den CC beim Drehen.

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
- 0.2 läuft (19.12., Commit eb1e101): eigene Reihenfolge per Datei und Seitenwechsel über Bank getestet
- 0.3 läuft (19.12., Commit e270896)
- 0.4 läuft (19.12., Commit 390310e; Korrektur 69e82fb); leerer fester Platz bestätigt (Presswerk)
- 0.5 läuft (19.12., Commit 1e66f3a): Farben in Fenster und Twister gleich
- Übertragungsfehler 19.12.: app.py kam veraltet auf dem Musik-Rechner an → seither nach jeder
  Übertragung zurücklesen und vergleichen

- 0.4: Priorität für Devices ohne eigene Datei (Kombination aus festen Plätzen + Wortliste
  gewählt; Lives „Best of“-Bänke zurückgestellt, ungeprüft ob verfügbar)
  - Datei `~/.config/twister-live/prioritaet.toml`, wird beim ersten Start mit Vorgaben angelegt;
    Knopf „Priorität“ öffnet sie
  - `[fest]`: Regler-Nummer auf Seite 1 = Liste möglicher Namen (ganzer Name, erste Variante,
    die das Device hat); Vorgabe: 4 = Dry/Wet/Mix/…, 8 = Output/Gain/…
  - `[reihenfolge] woerter`: füllen die freien Plätze; Wort trifft, wenn ein Wort im
    Parameternamen damit beginnt
  - `[hinten] woerter`: ganz nach hinten (Vorgabe EQ, Sync, 16th, On, LFO)
  - Vorgaben nach Test mit Auto Filter angepasst: „Freq“ direkt nach „Cutoff“ (sonst Frequency
    erst Regler 11), „Type“ aus `[hinten]` (Filter Type/Algo Type sind wichtig), „LFO“ nach hinten
  - Ergebnis Auto Filter Seite 1: Frequency, Resonance, Drive, Dry/Wet / Env Amount, Env Attack,
    Env Release, Output / S/C Gain, Filter Morph, Filter Type, Filter Slope / …
  - Korrektur 19.12.: Wörter mit „/“ treffen jetzt („S/C“ trifft „S/C Gain“); Namen werden an
    Leerzeichen getrennt und zusätzlich bei / - . zerlegt. „S/C“ neu in `[hinten]` (Vorgabe)
  - Fester Platz ohne passenden Parameter bleibt leer (Korrektur 19.12.; vorher aufgefüllt –
    so steuert Regler 8 nie etwas anderes als Output)
  - „Vorlage erzeugen“ nutzt dieselbe Reihenfolge
- 0.5: Farben im Fenster = Farben am Twister (Wunsch: einfach dieselbe Farbe wie am Regler)
  - Farbbalken unten in jedem Feld (wie das Farbsegment am Regler), je Bank/Seite
  - Quelle: MFT-Editor-Preset (JSON), Pfad in `~/.config/twister-live/einstellungen.toml`
    (`twister_preset`, Vorgabe `~/Apps/mft-presets/djtt-ableton.json`); wird bei Start und
    „Neu laden“ gelesen
  - Feldbedeutung und Farbtabelle aus dem MFT Editor (model/config.py: Feld 9 aktiv,
    Feld 10 inaktiv; model/color_map.py: 128 Farben aus der Firmware, 0 = aus)
  - Am Gerät leuchtet im Normalzustand die INAKTIVE Farbe (Foto 19.12.: Bank 1 Regler 1–8 blau
    = inaktiv 6, 9–16 dunkel = inaktiv 0) → das Fenster zeigt die inaktive Farbe
  - Grenze: Ändert man Farben im MFT Editor, muss das Preset als Datei gespeichert werden;
    twister-live liest nicht vom Gerät
- Eigenes Preset `presets/twister-live.json` (19.12., Commit 1e66f3a): Kopie von djtt-ableton.json,
  nur Farben geändert – 16 Farben pro Feld, gleich in allen 4 Bänken (inaktiv 1, 16, 22, 29,
  36, 45, 59, 63, 64, 67, 71, 78, 85, 95, 105, 111), aktiv = 127 (blasses Blau-Weiss).
  Im MFT Editor importiert und gesendet; `einstellungen.toml` zeigt darauf.
  - Verworfen: Farben per MIDI von aussen setzen (Kanal 2, CC = Reglernummer, Wert = Farbe) –
    Test 19.12. ohne Wirkung (vermutlich wegen Drücker-Typ „Note“; nicht weiter verfolgt)
  - Nach dem Senden waren Regler 9–12 hellblau (aktive Farbe, Zustand hing fest); einmal
    drücken setzte sie zurück
  - MFT-Editor-Vorschau zeichnet die AKTIVE Farbe (darum dort alles weiss)
- 0.6: relative Regler (Entscheid 19.12.: fein mit Beschleunigung)
  - Tests vorab mit `presets/twister-live-reltest.json` (nur Regler 1 relativ):
    sendet nur 65 (+1) / 63 (−1), auch schnell keine grösseren Werte; LED-Ring folgt den Werten
    von twister-live wie im absoluten Modus; 120 Nachrichten pro Umdrehung („Responsive“)
  - twister-live erkennt pro Regler am Preset (Feld 8 = 2), ob er relativ ist
  - Einstellungen `einstellungen.toml` [relativ]: umdrehungen_ganzer_bereich 2.0,
    beschleunigung_max 4.0 (ab 60 Nachrichten/s = ½ Umdr./s), umschalter_pro_umdrehung 8,
    nachrichten_pro_umdrehung 120; fehlende Werte = diese Vorgaben
  - eigener Wert pro Parameter, Live-Rückmeldungen 0,3 s nach eigener Drehung ignoriert
    (sonst springen ältere Echos zurück); Ring sofort aus eigenem Wert
  - Preset `presets/twister-live-relativ.json`: wie twister-live.json, alle 64 Regler relativ
- 0.6 läuft (19.12., Test: „besser, feiner regelbar“)
- 0.7: Bank-Schalter 1–4 statt < Seite > (aktive Bank hervorgehoben, leere abgeblendet, aber
  anklickbar; Klick schaltet Fenster und Twister); „Vorlage erzeugen“ entfernt – Zuordnen im
  Fenster legt die Datei selbst an (Ausgangspunkt = automatische Belegung)
- 0.7 läuft (Test „ist gut so“); nicht separat committet, zusammen mit 0.8
- 0.8: Felder gezeichnet wie der Twister (QPainter): Knopf, 11 LED-Punkte für den Wert (weicher
  Übergang wie „Blended Bar“), Farbsegment unten (6 Uhr), Name (bei Überlänge gekürzt) + Wert
  darunter, dunkle Platte mit runden Ecken; Farbschein auf Wunsch weggelassen. Fenster 900×900.
  Nebenbei korrigiert: Werte-Speicher wird beim Device-Wechsel geleert (vorher konnten Werte des
  vorigen Devices mit gleichem Parameter-Index kurz für relative Regler verwendet werden)
- 0.9: Knopf „📌 Oben halten“ (Qt WindowStaysOnTopHint; Wunsch: Fenster verschwand hinter Live);
  Zustand, Grösse und Position gemerkt in `~/.config/twister-live/twister-live.conf` (QSettings).
  Kompakter: Titel + Oben-halten in Zeile 1, Bank/Knöpfe in Zeile 2, Zuordnungs-Zeile kurz
  (Details im Tooltip), Start 640×700, Felder ab 120×140
- Twister-Einstellungen (MFT Editor, Pull 19.12., Preset djtt-ableton): System-Kanal 4;
  Regler 1 Bank 1: CC 0 Kanal 1, Detent an, „Responsive“, Drücker „Note Hold“ Note 0 Kanal 2;
  Seitentasten: „Bank Side Buttons“ an, Taste 2 = Bank Down, Taste 5 = Bank Up, übrige „CC Hold“
- Bankwechsel von aussen funktioniert: CC 0–3, Wert 127, Kanal 4 = Bank 1–4 (Test: danach CC 0
  statt 16). Erster Test wirkte erfolglos, weil der Wechsel am Gerät kaum sichtbar war.
- Die mittleren Seitentasten senden nur Note 9 (links) / 12 (rechts) auf Kanal 4, kein
  Bankwechsel; welche physische Taste „Bank Up/Down“ ist, ist ungeklärt
- MFT Editor: vor „Pull“ prüfen, dass unten rechts „Connected …“ steht (sonst „No device“ und
  der Editor zeigt nur Vorgabewerte)

## Repo für andere vorbereitet (20.12.2026)
- Lizenz: GPL-3.0-or-later (`LICENSE`). Grund: Farbtabelle aus mft-editor (LGPL-3.0-or-later)
  übernommen (Entscheid: Tabelle behalten statt selbst berechnen); dort aus der
  Twister-Firmware (colorMap.c) – das Firmware-Repo von DJ TechTools zeigt keine Lizenz
  (Restrisiko, wie bei mft-editor). Herkunft in `twister_colors.py` und README genannt.
- `README.md` (Englisch): Funktionen, Voraussetzungen, Installation (uv, AbletonOSC + Patch,
  Twister-Preset, Live-Einstellungen), Bedienung, Dateien, Fehlersuche, getestet nur Linux
- `pyproject.toml`: Version 0.9.0, Beschreibung, Lizenz, requires-python >=3.11 (Syntax mit
  3.11 geprüft, nicht laufen gelassen), E-Mail-Adresse entfernt; `.python-version` entfernt
- Vorgabe-Preset in neuer `einstellungen.toml` = `presets/twister-live-relativ.json` im Repo
  (eine bestehende eigene Datei bleibt unverändert)
- Menüeintrag: `scripts/install-desktop.sh` schreibt ihn mit dem echten Repo-Pfad;
  `twister-live.desktop` mit festem Pfad entfernt
- `docs/screenshot.png` (Beispieldaten)
- 20.12.: Geschichte zweimal mit `git filter-repo` bereinigt, jeweils danach `push --force`:
  1. alte E-Mail-Adresse (Autor/Committer, alter Inhalt von pyproject.toml) → noreply-Adresse
  2. Vorname und Pfade `/home/<name>/` in allen alten Dateien und Nachrichten ersetzt
  Geprüft: 15 Commits, alle `alfnot <noreply>`, keine Treffer mehr für E-Mail oder Vorname.
  **Alle Commit-Kennungen in diesem Dokument davor sind damit veraltet.** Stand danach: ebc5220.
  Sicherungen der alten Geschichte (nur lokal): `~/twister-live-backup-2026-12-20.bundle`
  (vor Schritt 1) und `~/twister-live-backup-2026-12-20b.bundle` (vor Schritt 2).
  Einschränkung: GitHub kann überschriebene Commits über die alte Kennung noch eine Zeit lang
  ausliefern; endgültig entfernen nur über den GitHub-Support (Sicherheit mittel).
- 20.12.: Repo **öffentlich** gemacht (`gh repo edit … --visibility public`, geprüft: PUBLIC).
- Pull Request an AbletonOSC verworfen (Projekt kaum gepflegt, 20.12.)

## 20.12.2026: Punkte 4, 5, 6 aus der offenen Liste
- 4 (Commit 32c9f6e, läuft): feste Plätze finden auch Namen mit Nummer („Output Gain“ →
  „Output Gain 1“, „Mix“ → „Mix 1“); ganzer Name hat Vorrang. Getestet mit Presswerk.
- 6 zurückgestellt: Ableton definiert Controller-Bänke (je 8 Parameter, benannt) für ca. 60–70
  eigene Devices in `remote-scripts/ableton/v3/control_surface/default_bank_definitions.pyc`
  (Python 3.11-Bytecode; mit Stubs ausgelesen). Hybrid: main, Algorithm Pg1/2, EQ Pg1/2, Global.
  AutoFilter2 „main“ ohne Frequency/Resonance → für den Twister teils schlechter als die
  Priorität; Namen weichen teils ab („EQ Low Gain“ vs. „EQ Lo Gain“). Falls umgesetzt: Bänke
  lokal aus der eigenen Live-Installation auslesen (nicht ins Repo – Ableton-Urheberrecht).
- 5 (0.10): Return- und Master-Spur. AbletonOSC-Patch `patches/abletonosc-return-master.patch`
  (Spur-Kennung "rN"/"master", nach Position statt Name wie im offenen PR #189); twister-live
  akzeptiert Text-Kennungen, Kopfzeile „Return A“ / „Master“. Patch mit nachgebildetem Live
  geprüft (Gerät auswählen, Listener an/ab, Wert setzen).

## Behobene Probleme
- 19.12.: Nach Klick auf „Oben halten“ verschwand das Fenster (Prozess lief weiter). Ursache:
  Qt versteckt das Fenster beim Ändern der Flags, der Code zeigte es nur wieder an, wenn es
  danach noch sichtbar war – nie. Lösung: Sichtbarkeit vorher merken. Gegenprobe: mit altem Code
  bleibt das Fenster im Test unsichtbar, mit neuem sichtbar.
- 19.12.: Fenster blieb bei „Kein Device auf einer normalen Spur gewählt“ hängen (nach Umbenennen
  von Hybrid.toml + Neu laden). Ursache (Log AbletonOSC): AbletonOSC merkt sich Wert-Listener nach
  Spur/Device/Parameter-Nummer; stand dort inzwischen ein anderes Device, wirft Live beim Abmelden
  „Observer not connected“, AbletonOSC bricht ab und lässt den alten Eintrag stehen → jede neue
  Anmeldung scheitert erneut. twister-live wertete jede /live/error-Meldung als „kein Device“
  → Endlosschleife.
  - Lösung 1 (lokaler Patch AbletonOSC, `abletonosc/device.py` im Remote-Scripts-Ordner von Live,
    Original als `device.py.bak`): Fehler beim Abmelden abfangen, Eintrag trotzdem löschen;
    dazu `prop` → `'value'` in der Warnung (NameError). Bei Update von Live/AbletonOSC neu machen.
  - Lösung 2 (twister-live): /live/error setzt nicht mehr zurück (nur Ausgabe im Terminal);
    „kein Device“ erst, wenn 1 s lang keine gültige Antwort auf die Device-Abfrage kommt.
- 19.12.: Regler in Bank 3 bewegte zusätzlich einen Mixer-Send → Ursache: DJTT-Skript (Platz 3)
  und „Remote“ beim Twister-Eingang waren noch aktiv. Lösung: Platz 3 „Keine“, Remote + Track aus.

## Offen / nächste Schritte
- Klassennamen von Racks/Max-Devices prüfen
- AbletonOSC nur auf 127.0.0.1 lauschen lassen (jetzt 0.0.0.0)
- Ableton-Controller-Banks als Vorlage nutzen (zurückgestellt, 20.12.)
- evtl. Satz im README: Berichte von Windows/macOS willkommen
- Terminal-Meldungen „None is not in list“ reduzieren
- später: Verträglichkeit mit Live 13 prüfen
- erledigt und daher gestrichen: Bankwechsel-Meldung, eigenes Preset mit Bank-Tasten und
  relativen Reglern, feste Plätze für Namen mit Nummer
