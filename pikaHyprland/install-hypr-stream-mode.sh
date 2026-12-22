#!/usr/bin/env bash
# Install script for hypr-stream-mode
# PikaOS (Debian fork) compatible: uses apt only

set -euo pipefail

SCRIPT="hypr-stream-mode"
SCRIPT_PATH="/home/sarath/.local/bin/$SCRIPT"
CONF_PATH="/home/sarath/.config/hypr/hyprland.conf"
LUA_PATH="/home/sarath/.config/hypr/hyprland.lua"

echo "Installing $SCRIPT..."

# Ensure directory exists
mkdir -p "$(dirname "$SCRIPT_PATH")"

# The script is already placed; just verify it's executable
if [ ! -x "$SCRIPT_PATH" ]; then
    chmod +x "$SCRIPT_PATH"
    echo "Set executable permission on $SCRIPT_PATH"
fi

# Ensure hyprland config has autostart entry
if [ -f "$CONF_PATH" ] && ! grep -q "hypr-stream-mode" "$CONF_PATH"; then
    printf 'exec-once = /home/sarath/.local/bin/%s\n' "$SCRIPT" >> "$CONF_PATH"
    echo "Added autostart to $CONF_PATH"
fi

if [ -f "$LUA_PATH" ] && ! grep -q "hypr-stream-mode" "$LUA_PATH"; then
    printf 'hl.exec_cmd([[/home/sarath/.local/bin/%s]])' "$SCRIPT" >> "$LUA_PATH"
    echo "Added Hyprland.lua binding"
fi

# Install systemd user service if not present
SERVICE_FILE="/etc/systemd/user/hypr-stream-mode.service"
if [ ! -f "$SERVICE_FILE" ]; then
    cat > "$SERVICE_FILE" <<EOF
[Unit]
Description=Hyprland Stream Mode
After=hyprland.service

[Service]
Type=oneshot
ExecStart=/home/sarath/.local/bin/$SCRIPT
RemainAfterExit=yes

[Install]
WantedBy=default.target
EOF
    systemctl --user daemon-reload 2>/dev/null || true
    echo "Created systemd service: $SERVICE_FILE"
fi

echo "Installation complete."
echo "Usage: /home/sarath/.local/bin/$SCRIPT"
echo "Toggle: SUPER+ALT+T"
