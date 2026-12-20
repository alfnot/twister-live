# Lokale Patches für AbletonOSC

AbletonOSC (ideoforms/AbletonOSC, Commit 0ca6821) wird kaum noch gepflegt (letzter Commit
19.11.2025, viele offene Pull Requests) – darum liegen die Korrekturen hier als Patches.

Beide Patches im kopierten `AbletonOSC`-Ordner (in Lives Remote-Scripts-Ordner) anwenden,
**in dieser Reihenfolge**, danach Live neu starten:

    patch -p1 < /pfad/zu/twister-live/patches/abletonosc-device-observer.patch
    patch -p1 < /pfad/zu/twister-live/patches/abletonosc-return-master.patch

## 1. abletonosc-device-observer.patch (`abletonosc/device.py`)
Behebt die Endlosschleife "Observer not connected": Gehörte ein Wert-Listener zu einem Device,
das nicht mehr an dieser Stelle steht, brach AbletonOSC beim Abmelden ab und liess den alten
Eintrag stehen. Jetzt wird der Fehler abgefangen und der Eintrag trotzdem gelöscht.
(Siehe auch das geschlossene Issue #137 bei AbletonOSC.)

## 2. abletonosc-return-master.patch (`handler.py`, `device.py`, `view.py`)
Macht Devices auf Return-Spuren und der Master-Spur erreichbar:
- Spur-Kennung `0, 1, 2 …` = normale Spur, `"r0"`, `"r1"` … = Return-Spur A, B … (nach Position,
  unabhängig vom Namen), `"master"` = Master-Spur
- gilt für alle `/live/device/...`-Befehle und für `/live/view/get/selected_device`
- normale Spuren verhalten sich wie vorher
Ein ähnlicher, offener Pull Request bei AbletonOSC (#189) erkennt Return-Spuren am Namensanfang
("A-…"); dieser Patch nimmt stattdessen die Position, damit Umbenennen nichts kaputt macht.

Beim Entwickeln (Linux, linux-native-ableton) angewendet auf
`~/.local/share/ableton-live-12/push3_opt/push3/products/live/Live/AppLive/Python/remote-scripts/AbletonOSC/`
(Originale dort als `*.py.bak`). Nach einem Update von Live oder AbletonOSC neu anwenden.
