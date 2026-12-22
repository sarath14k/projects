#!/usr/bin/env bash
# Uninstall script for hypr-stream-mode
# PikaOS (Debian fork) compatible: uses systemctl + file removal

set -euo pipefail

SCRIPT="hypr-stream-mode"
SCRIPT_PATH="/home/sarath/.local/bin/$SCRIPT"
CONF_PATH="/home/sarath/.config/hypr/hyprland.conf"
LUA_PATH="/home/sarath/.config/hypr/hyprland.lua"
SERVICE_FILE="/etc/systemd/user/hypr-stream-mode.service"

echo "Uninstalling $SCRIPT..."

# Remove systemd service
if [ -f "$SERVICE_FILE" ]; then
    systemctl --user stop "$SCRIPT.service" 2>/dev/null || true
    systemctl --user disable "$SCRIPT.service" 2>/dev/null || true
    rm -f "$SERVICE_FILE"
    echo "Removed systemd service: $SERVICE_FILE"
fi

# Remove autostart from hyprland.conf
if [ -f "$CONF_PATH" ] && grep -q "hypr-stream-mode" "$CONF_PATH"; then
    sed -i "/hypr-stream-mode/d" "$CONF_PATH"
    echo "Removed autostart from $CONF_PATH"
fi

# Remove Hyprland.lua binding
if [ -f "$LUA_PATH" ] && grep -q "hypr-stream-mode" "$LUA_PATH"; then
    sed -i "/hypr-stream-mode/d" "$LUA_PATH"
    echo "Removed Hyprland.lua binding"
fi

# Remove the script itself (only if we installed it)
if [ -f "$SCRIPT_PATH" ]; then
    rm -f "$SCRIPT_PATH"
    echo "Removed script: $SCRIPT_PATH"
fi

# Cleanup empty directory
SCRIPT_DIR="$(dirname "$SCRIPT_PATH")"
if [ -d "$SCRIPT_DIR" ] && [ -z "$(ls -A "$SCRIPT_DIR")" ]; then
    rmdir "$SCRIPT_DIR"
    echo "Cleaned up empty directory: $SCRIPT_DIR"
fi

echo "Uninstallation complete."
