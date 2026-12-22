#!/usr/bin/env bash
# Uninstall script for mpv-share-opener
# PikaOS (Debian fork): removes the opener script, keeps mpv-share symlink

set -euo pipefail

echo "Uninstalling mpv-share-opener..."

SCRIPT_DST="/home/sarath/.local/bin/mpv-share-opener"

# Remove the opener script
if [ -f "$SCRIPT_DST" ]; then
    rm -f "$SCRIPT_DST"
    echo "Removed script: $SCRIPT_DST"
else
    echo "No script found at: $SCRIPT_DST"
fi

# Do NOT remove mpv-share symlink (that's managed separately)

echo "Uninstallation complete."
