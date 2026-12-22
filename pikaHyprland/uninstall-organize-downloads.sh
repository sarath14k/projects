#!/usr/bin/env bash
# Uninstall script for organize_downloads
# PikaOS (Debian fork): removes script + optional systemd service

set -euo pipefail

echo "Uninstalling organize_downloads..."

SCRIPT_PATH="/home/sarath/.local/bin/organize_downloads.py"
SERVICE_FILE="/home/sarath/.config/systemd/user/organize-downloads.service"

# Disable and stop the service
systemctl --user stop organize-downloads.service 2>/dev/null || true
systemctl --user disable organize-downloads.service 2>/dev/null || true

if [ -f "$SERVICE_FILE" ]; then
    rm -f "$SERVICE_FILE"
    echo "Removed service: $SERVICE_FILE"
fi

# Remove the script
if [ -f "$SCRIPT_PATH" ]; then
    rm -f "$SCRIPT_PATH"
    echo "Removed script: $SCRIPT_PATH"
fi

echo "Uninstallation complete."
