#!/usr/bin/env bash
# Uninstall script for pikabar modules
# PikaOS (Debian fork): removes symlinks from ~/.config/pikabar-quickshell/Scripts/

set -euo pipefail

echo "Uninstalling pikabar modules..."

PIKABAR_SCRIPTS_DIR="/home/sarath/.config/pikabar-quickshell/Scripts"

# fetch_wallpaper.sh
FW_LINK="$PIKABAR_SCRIPTS_DIR/fetch_wallpaper.sh"
if [ -L "$FW_LINK" ]; then
    rm -f "$FW_LINK"
    echo "Removed symlink: $FW_LINK"
elif [ -f "$FW_LINK" ]; then
    rm -f "$FW_LINK"
    echo "Removed file: $FW_LINK"
fi

# convert_wallpapers.sh
CW_LINK="$PIKABAR_SCRIPTS_DIR/convert_wallpapers.sh"
if [ -L "$CW_LINK" ]; then
    rm -f "$CW_LINK"
    echo "Removed symlink: $CW_LINK"
elif [ -f "$CW_LINK" ]; then
    rm -f "$CW_LINK"
    echo "Removed file: $CW_LINK"
fi

echo "Uninstallation complete."
