# Lokale Patches fuer fremde Software

## abletonosc-device-observer.patch
AbletonOSC (ideoforms/AbletonOSC, Commit 0ca6821), Datei `abletonosc/device.py`.
Behebt die Endlosschleife "Observer not connected" (siehe AUFTRAG.md, Behobene Probleme, 19.12.2026).

Angewendet auf die Kopie in Live:
`~/.local/share/ableton-live-12/push3_opt/push3/products/live/Live/AppLive/Python/remote-scripts/AbletonOSC/`
(Original dort als `abletonosc/device.py.bak`).

Nach einem Update von Live (z. B. 12.4.17) oder AbletonOSC neu anwenden, im AbletonOSC-Ordner:

    patch -p1 < ~/src/twister-live/patches/abletonosc-device-observer.patch

Danach Live neu starten.
