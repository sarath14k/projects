#!/usr/bin/env bash
# Uninstall script for monitor-autoswitch
# PikaOS (Debian fork) compatible: uses systemctl

set -euo pipefail

echo "Uninstalling monitor-autoswitch..."

# Disable and stop the service/timer
systemctl --user stop monitor-autoswitch.service 2>/dev/null || true
systemctl --user stop monitor-autoswitch.timer 2>/dev/null || true
systemctl --user disable monitor-autoswitch.service 2>/dev/null || true
systemctl --user disable monitor-autoswitch.timer 2>/dev/null || true

# Remove service and timer files
SERVICE_FILE="/home/sarath/.config/systemd/user/monitor-autoswitch.service"
TIMER_FILE="/home/sarath/.config/systemd/user/monitor-autoswitch.timer"

if [ -f "$SERVICE_FILE" ]; then
    rm -f "$SERVICE_FILE"
    echo "Removed service: $SERVICE_FILE"
fi

if [ -f "$TIMER_FILE" ]; then
    rm -f "$TIMER_FILE"
    echo "Removed timer: $TIMER_FILE"
fi

# Optionally remove the script itself
SCRIPT_PATH="/home/sarath/.local/bin/monitor-autoswitch.py"
read -p "Remove $SCRIPT_PATH as well? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    rm -f "$SCRIPT_PATH"
    echo "Removed script: $SCRIPT_PATH"
fi

echo "Uninstallation complete."
