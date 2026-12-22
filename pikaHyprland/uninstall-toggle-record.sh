#!/usr/bin/env bash
# Uninstall script for toggle-record
# PikaOS (Debian fork) compatible: systemctl + cleanup

set -euo pipefail

echo "Uninstalling toggle-record..."

SERVICE_FILE="/home/sarath/.config/systemd/user/toggle-record.service"
SCRIPT_PATH="/home/sarath/.local/bin/toggle-record.sh"
LOG_FILE="$HOME/recording_debug.log"
REC_DIR="$HOME/Videos/Recordings"

# Disable and stop the service
systemctl --user stop toggle-record.service 2>/dev/null || true
systemctl --user disable toggle-record.service 2>/dev/null || true

if [ -f "$SERVICE_FILE" ]; then
    rm -f "$SERVICE_FILE"
    echo "Removed service: $SERVICE_FILE"
fi

# Remove the script (ask user confirmation already in script, but here we just do it)
if [ -f "$SCRIPT_PATH" ]; then
    rm -f "$SCRIPT_PATH"
    echo "Removed script: $SCRIPT_PATH"
fi

# Clean up log file (keep content, just unlink if empty/old)
if [ -f "$LOG_FILE" ] && [ ! -s "$LOG_FILE" ]; then
    rm -f "$LOG_FILE"
    echo "Cleaned empty log: $LOG_FILE"
fi

# Note: do not remove recordings directory or existing recordings
echo "Uninstallation complete."
echo "Recordings in $REC_DIR were kept."
