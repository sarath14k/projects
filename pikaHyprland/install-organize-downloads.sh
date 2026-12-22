#!/usr/bin/env bash
# Install script for organize_downloads
# PikaOS (Debian fork): Python script, no special deps beyond stdlib

set -euo pipefail

echo "Installing organize_downloads..."

SCRIPT_PATH="/home/sarath/.local/bin/organize_downloads.py"
SOURCE_PATH="/home/sarath/projects/pikaHyprland/organize_downloads.py"

# Copy the script to local bin
mkdir -p "$(dirname "$SCRIPT_PATH")"
if [ ! -f "$SCRIPT_PATH" ]; then
    cp "$SOURCE_PATH" "$SCRIPT_PATH"
    chmod +x "$SCRIPT_PATH"
    chown sarath:sarath "$SCRIPT_PATH"
    echo "Copied organize_downloads.py to $SCRIPT_PATH"
else
    echo "organize_downloads.py already exists at $SCRIPT_PATH"
fi

# Check Python is available (always is on PikaOS)
echo "Python3 available: $(command -v python3)"

# Create systemd user service for organizing on demand
SERVICE_FILE="/home/sarath/.config/systemd/user/organize-downloads.service"
if [ ! -f "$SERVICE_FILE" ]; then
    cat > "$SERVICE_FILE" <<EOF
[Unit]
Description=Organize Downloads
After=hyprland.service

[Service]
Type=oneshot
ExecStart=/home/sarath/.local/bin/organize_downloads.py
RemainAfterExit=yes

[Install]
WantedBy=default.target
EOF
    echo "Created systemd service: $SERVICE_FILE"
fi

echo "Installation complete."
echo "Usage: /home/sarath/.local/bin/organize_downloads.py"
echo "Runs archive overflow + categorization of Downloads directory."
