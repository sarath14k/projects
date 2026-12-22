#!/usr/bin/env bash
# Install script for mpv-share (cachy scripts)
# PikaOS (Debian fork) compatible: apt deps, v4l2loopback setup

set -euo pipefail

echo "Installing mpv-share..."

SCRIPT_SRC="/home/sarath/projects/cachy scripts/scripts/mpv-share"
SCRIPT_DST="/home/sarath/.local/bin/mpv-share"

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
for cmd in v4l2-ctl pactl mpv hyprctl jq wf-recorder slurp; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        echo "Missing dependency: $cmd"
        MISSING=1
    fi
done

if [ "$MISSING" -eq 1 ]; then
    echo "Installing dependencies via apt..."
    apt-get update -qq 2>/dev/null
    apt-get install -y -qq v4l2-tools mpv jq 2>/dev/null || {
        echo "Warning: could not install all dependencies"
    }
fi

# Ensure v4l2loopback is set up (same as setup_cam.sh)
echo "Ensuring v4l2loopback configuration..."
if [ -f /etc/modules-load.d/v4l2loopback.conf ]; then
    echo "v4l2loopback module already configured"
else
    echo "v4l2loopback not configured; running setup..."
    bash /home/sarath/projects/pikaHyprland/setup_cam.sh 2>/dev/null || {
        echo "Warning: could not configure v4l2loopback automatically"
        echo "Run: sudo bash /home/sarath/projects/pikaHyprland/setup_cam.sh"
    }
fi

# Ensure mpv config exists
MPV_CONF="$HOME/.config/mpv/mpv-share.conf"
if [ ! -f "$MPV_CONF" ]; then
    mkdir -p "$HOME/.config/mpv"
    cat > "$MPV_CONF" <<'CONF'
# mpv-share configuration file
# This is loaded by mpv-share-opener

# Bind 's' key to toggle sharing mode
bind-s = "toggle-mpv-share"

# Script message for toggling
script-message-actions = {
    toggle-mpv-share = {
        content = "lua-toggle-mpv-share",
    },
}
CONF
    echo "Created $MPV_CONF"
fi

echo "Installation complete."
echo "Usage: /home/sarath/.local/bin/mpv-share <video-file>"
echo "Symlink: $SCRIPT_DST -> $SCRIPT_SRC"
