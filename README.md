# twister-live

Use a **DJ TechTools Midi Fighter Twister** as a controller for the **selected device in Ableton Live** – with a window that shows which knob controls which parameter, in the same colours as the knobs on the Twister.

![twister-live window (example data)](docs/screenshot.png)

twister-live talks to Live through [AbletonOSC](https://github.com/ideoforms/AbletonOSC) and to the Twister via MIDI. It is a small Python/Qt desktop app. The user interface and the code comments are in German.

## Features

- Follows the device you select in Live (Live devices and plugins, on audio/MIDI, return and master tracks)
- 4 banks × 16 knobs; bank buttons in the window switch the Twister too
- Window drawn like the Twister: knob, LED ring with the current value, colour segment, parameter name and value
- Automatic layout by priority (`prioritaet.toml`): e.g. *Dry/Wet* always on knob 4, *Output* on knob 8, important words (Cutoff, Freq, Reso, Drive, Decay …) first, EQ/LFO/sync parameters last
- Click a field to assign any parameter; the layout is saved per device (TOML)
- Relative (endless) encoders with acceleration: fine when turning slowly, fast when turning quickly; LED rings follow Live
- Knob colours read from the Twister preset, so window and hardware match
- "📌 Oben halten" keeps the window on top of Live; size, position and this setting are remembered

## Requirements

- **Ableton Live** with Python remote scripts (developed and tested with Live 12.4.7, see [Tested](#tested))
- **AbletonOSC** installed in Live, **plus the two patches in [`patches/`](patches/)**
- **Midi Fighter Twister** with a 2024-era firmware (the editor below does not support the June 2026 firmware `20260601`)
- **Python ≥ 3.11** and [uv](https://docs.astral.sh/uv/)
- To load the Twister preset: [mft-editor](https://github.com/BrettKinny/mft-editor) (Linux). Whether the official *Midi Fighter Utility* (Windows/macOS) can import the JSON presets in [`presets/`](presets/) is untested – probably not.

## Installation

### 1. twister-live

```sh
git clone https://github.com/alfnot/twister-live.git
cd twister-live
uv sync
```

### 2. AbletonOSC (in Live)

1. Install AbletonOSC as described in its README (copy the `AbletonOSC` folder into Live's Remote Scripts folder).
2. Apply the two patches from this repo inside the copied `AbletonOSC` folder, in this order:
   ```sh
   cd <Remote Scripts>/AbletonOSC
   patch -p1 < /path/to/twister-live/patches/abletonosc-device-observer.patch
   patch -p1 < /path/to/twister-live/patches/abletonosc-return-master.patch
   ```
   The first one stops AbletonOSC from failing with *Observer not connected* forever after devices are moved; the second one makes devices on return tracks and the master track reachable (see [`patches/README.md`](patches/README.md)).
3. Restart Live. In *Preferences → Link, Tempo & MIDI* choose **AbletonOSC** as a control surface (input/output: none).

### 3. Twister preset

Load [`presets/twister-live-relativ.json`](presets/twister-live-relativ.json) into the Twister (mft-editor: *File → Import Settings*, then *Send to Midi Fighter*). It sets all 64 knobs to relative mode ("Enc 3FH/41H") and gives each of the 16 positions its own colour.

If a knob shows the pale "pressed" colour after sending, press it once.

### 4. Live settings

The Twister must only be controlled by twister-live:

- no other Twister control surface script in Live (e.g. the DJ TechTools script)
- for the Twister **input**: *Track* and *Remote* off

### 5. Start

```sh
uv run twister-live
```

Optional menu entry (Linux): `bash scripts/install-desktop.sh`

## Use

- Select a device in Live → its parameters appear on the Twister and in the window.
- **Bank 1–4** buttons switch window and Twister.
- **Click a field** to put another parameter on that knob. This creates/updates the device's layout file.
- **Priorität** opens the priority rules, **Ordner** the folder with the layout files, **Neu laden** re-reads everything.

Large plugins: Live only exposes plugin parameters after you pick them with **Configure** in the plugin's title bar. Save the plugin as default preset afterwards to keep the selection.

## Files

| File | Purpose |
|---|---|
| `~/.config/twister-live/einstellungen.toml` | path of the Twister preset, settings for relative knobs (`[relativ]`) |
| `~/.config/twister-live/prioritaet.toml` | rules for the automatic layout |
| `~/.config/twister-live/devices/live/<class>.toml` | layout of a Live device (e.g. `Hybrid.toml`) |
| `~/.config/twister-live/devices/plugins/<name>.toml` | layout of a plugin, rack or Max device |
| `~/.config/twister-live/twister-live.conf` | window size/position, "Oben halten" |

All of them are created on demand and are plain text.

## Troubleshooting

- *"Port 11001 nicht verfügbar"* – another twister-live or AbletonOSC's `run-console.py` is running.
- *"Kein Device gewählt"* – no device is selected on the selected track. If it stays like this on a return/master track and the terminal shows `AbletonOSC-Fehler: … is not in list`, the second AbletonOSC patch is missing.
- *"Midi Fighter Twister nicht gefunden"* – Twister not connected.
- Values jump or a mixer send moves too – another Twister script in Live is still active (see step 4).

## Tested

Only on one machine: Linux (CachyOS), Ableton Live 12.4.7 running natively via [linux-native-ableton](https://github.com/velkajelka/linux-native-ableton), PipeWire/JACK, Twister with 2024-era firmware. macOS and Windows are untested; MIDI port names and "keep on top" may behave differently there. If you try it on another system, reports (working or not) are welcome as an [issue](https://github.com/alfnot/twister-live/issues).

## Credits and licence

- twister-live: **GPL-3.0-or-later**, see [LICENSE](LICENSE).
- The 128-colour Twister palette in `src/twister_live/twister_colors.py` is taken from [mft-editor](https://github.com/BrettKinny/mft-editor) (LGPL-3.0-or-later), which extracted it from the Twister firmware (`colorMap.c`, DJ TechTools).
- [AbletonOSC](https://github.com/ideoforms/AbletonOSC) by Daniel Jones; the patch in `patches/` modifies its `abletonosc/device.py`.
- "Midi Fighter Twister" and "DJ TechTools" are trademarks of DJ TechTools; "Ableton" and "Live" are trademarks of Ableton AG. This project is not affiliated with either.
