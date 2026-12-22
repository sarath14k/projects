#!/usr/bin/env bash
# Install script for pikobar modules (fetch_wallpaper + convert_wallpapers)
# PikaOS (Debian fork) compatible: apt deps for curl, jq, ffmpeg

set -euo pipefail

echo "Installing pikabar modules..."

PIKABAR_SCRIPTS_DIR="/home/sarath/.config/pikabar-quickshell/Scripts"
mkdir -p "$PIKABAR_SCRIPTS_DIR"

# fetch_wallpaper.sh
FW_SOURCE="/home/sarath/projects/dotfiles/home/.config/pikabar-quickshell/Scripts/fetch_wallpaper.sh"
FW_DEST="$PIKABAR_SCRIPTS_DIR/fetch_wallpaper.sh"

if [ ! -L "$FW_DEST" ] && [ ! -f "$FW_DEST" ]; then
    ln -sf "$FW_SOURCE" "$FW_DEST"
    echo "Symlinked fetch_wallpaper.sh"
elif [ -L "$FW_DEST" ]; then
    echo "Symlink already exists: $FW_DEST -> $(readlink "$FW_DEST")"
fi

chmod +x "$FW_DEST"
chown sarath:sarath "$FW_DEST"

# convert_wallpapers.sh
CW_SOURCE="/home/sarath/projects/dotfiles/home/.config/pikabar-quickshell/scripts/convert_wallpapers.sh"
CW_DEST="$PIKABAR_SCRIPTS_DIR/convert_wallpapers.sh"

if [ ! -L "$CW_DEST" ] && [ ! -f "$CW_DEST" ]; then
    ln -sf "$CW_SOURCE" "$CW_DEST"
    echo "Symlinked convert_wallpapers.sh"
elif [ -L "$CW_DEST" ]; then
    echo "Symlink already exists: $CW_DEST -> $(readlink "$CW_DEST")"
fi

chmod +x "$CW_DEST"
chown sarath:sarath "$CW_DEST"

# Check dependencies
MISSING=0
for cmd in curl jq ffmpeg; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        echo "Missing dependency: $cmd"
        MISSING=1
    fi
done

if [ "$MISSING" -eq 1 ]; then
    echo "Installing dependencies via apt..."
    apt-get update -qq 2>/dev/null
    apt-get install -y -qq curl jq ffmpeg 2>/dev/null || {
        echo "Warning: could not install all dependencies"
    }
fi

echo "Installation complete."
echo "Modules installed to: $PIKABAR_SCRIPTS_DIR"
