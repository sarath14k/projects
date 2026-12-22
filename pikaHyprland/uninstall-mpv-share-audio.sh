#!/usr/bin/env bash
# Uninstall script for mpv-share-audio
# PikaOS (Debian fork): removes symlink only

set -euo pipefail

echo "Uninstalling mpv-share-audio..."

SCRIPT_DST="/home/sarath/.local/bin/mpv-share-audio"
SCRIPT_SRC="/home/sarath/projects/cachy scripts/scripts/mpv-share-audio"

# Remove the symlink
if [ -L "$SCRIPT_DST" ]; then
    rm -f "$SCRIPT_DST"
    echo "Removed symlink: $SCRIPT_DST"
elif [ -f "$SCRIPT_DST" ]; then
    rm -f "$SCRIPT_DST"
    echo "Removed script: $SCRIPT_DST"
else
    echo "No symlink/script found at: $SCRIPT_DST"
fi

echo "Uninstallation complete."
echo "Source script kept at: $SCRIPT_SRC"
