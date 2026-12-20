#!/usr/bin/env bash
# Legt einen Menüeintrag für twister-live an (Linux, freedesktop: XFCE, KDE, GNOME …).
# Creates a menu entry for twister-live pointing at this repository.
#   bash scripts/install-desktop.sh
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
uv_bin="$(command -v uv || true)"
if [[ -z "$uv_bin" ]]; then
    echo "uv nicht gefunden / uv not found – https://docs.astral.sh/uv/" >&2
    exit 1
fi

target="${XDG_DATA_HOME:-$HOME/.local/share}/applications/twister-live.desktop"
mkdir -p "$(dirname "$target")"
cat > "$target" <<DESKTOP
[Desktop Entry]
Type=Application
Name=twister-live
GenericName=Midi Fighter Twister for Ableton Live
Comment=Control the selected Live device with a Midi Fighter Twister (via AbletonOSC)
Exec="$uv_bin" --directory "$repo" run twister-live
Path=$repo
Icon=input-dialpad
Terminal=false
Categories=AudioVideo;Audio;Music;
StartupNotify=true
DESKTOP
echo "Menüeintrag geschrieben / menu entry written: $target"
