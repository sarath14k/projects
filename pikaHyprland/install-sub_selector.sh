#!/usr/bin/env bash
# Install script for sub_selector
# PikaOS (Debian fork): installs subtitle selector script + zenity dependency check

set -euo pipefail

echo "Installing sub_selector..."

SCRIPT_PATH="/home/sarath/.local/bin/sub_selector.sh"
SOURCE_PATH="/home/sarath/projects/pikaHyprland/sub_selector.sh"

# Copy the script
mkdir -p "$(dirname "$SCRIPT_PATH")"
if [ ! -f "$SCRIPT_PATH" ]; then
    cp "$SOURCE_PATH" "$SCRIPT_PATH"
    chmod +x "$SCRIPT_PATH"
    chown sarath:sarath "$SCRIPT_PATH"
    echo "Copied sub_selector.sh to $SCRIPT_PATH"
else
    echo "sub_selector.sh already exists at $SCRIPT_PATH"
fi

# Check for zenity (required)
if ! command -v zenity >/dev/null 2>&1; then
    echo "Missing dependency: zenity"
    echo "Installing via apt..."
    apt-get update -qq 2>/dev/null
    apt-get install -y -qq zenity 2>/dev/null || {
        echo "Warning: could not install zenity"
    }
fi

# Check for subliminal (optional but recommended)
if ! python3 -c "import subliminal" 2>/dev/null; then
    echo "Optional: subliminal not installed"
    echo "Install via: pip3 install subliminal"
fi

echo "Installation complete."
echo "Usage: /home/sarath/.local/bin/sub_selector.sh <video-file>"
