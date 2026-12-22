#!/usr/bin/env bash
# Install script for mpv-share-audio (cachy scripts)
# PikaOS (Debian fork) compatible: apt deps, pactl setup

set -euo pipefail

echo "Installing mpv-share-audio..."

SCRIPT_SRC="/home/sarath/projects/cachy scripts/scripts/mpv-share-audio"
SCRIPT_DST="/home/sarath/.local/bin/mpv-share-audio"

# Symlink or copy the script
if [ ! -L "$SCRIPT_DST" ] && [ ! -f "$SCRIPT_DST" ]; then
    ln -sf "$SCRIPT_SRC" "$SCRIPT_DST"
    echo "Created symlink: $SCRIPT_DST -> $SCRIPT_SRC"
elif [ -L "$SCRIPT_DST" ]; then
    echo "Symlink already exists: $SCRIPT_DST -> $(readlink "$SCRIPT_DST")"
fi

chmod +x "$SCRIPT_DST"
chown sarath:sarath "$SCRIPT_DST"

# Verify dependencies
MISSING=0
for cmd in pactl; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        echo "Missing dependency: $cmd"
        MISSING=1
    fi
done

if [ "$MISSING" -eq 1 ]; then
    echo "Installing dependencies via apt..."
    apt-get update -qq 2>/dev/null
    apt-get install -y -qq pipewire-bin 2>/dev/null || {
        echo "Warning: could not install pipewire-bin"
    }
fi

echo "Installation complete."
echo "Usage: /home/sarath/.local/bin/mpv-share-audio"
echo "Ctrl+Shift+S in mpv to enable audio sharing"
