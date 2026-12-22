#!/usr/bin/env bash
# Uninstall script for backup-home
# PikaOS (Debian fork): disables service/timer, removes script + archive dir config

set -euo pipefail

echo "Uninstalling backup-home..."

SERVICE_FILE="/home/sarath/.config/systemd/user/backup-home.service"
TIMER_FILE="/home/sarath/.config/systemd/user/backup-home.timer"
BACKUP_SCRIPT="/home/sarath/.local/bin/backup-home.sh"

# Disable and stop the service
systemctl --user stop backup-home.service 2>/dev/null || true
systemctl --user disable backup-home.service 2>/dev/null || true

if [ -f "$SERVICE_FILE" ]; then
    rm -f "$SERVICE_FILE"
    echo "Removed service: $SERVICE_FILE"
fi

# Disable and stop the timer
systemctl --user stop backup-home.timer 2>/dev/null || true
systemctl --user disable backup-home.timer 2>/dev/null || true

if [ -f "$TIMER_FILE" ]; then
    rm -f "$TIMER_FILE"
    echo "Removed timer: $TIMER_FILE"
fi

# Remove the script (ask confirmation)
read -p "Remove $BACKUP_SCRIPT? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    rm -f "$BACKUP_SCRIPT"
    echo "Removed script: $BACKUP_SCRIPT"
fi

# Note: do not remove the archive directory $HOME/Downloads_Archive/ 
# (user data); only clean the script and systemd units.

echo "Uninstallation complete."
