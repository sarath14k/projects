#!/usr/bin/env bash
# Install script for backup-home
# PikaOS (Debian fork): sets up backup script + systemd service + timer

set -euo pipefail

echo "Installing backup-home..."

BACKUP_SCRIPT="/home/sarath/.local/bin/backup-home.sh"
SERVICE_FILE="/home/sarath/.config/systemd/user/backup-home.service"
TIMER_FILE="/home/sarath/.config/systemd/user/backup-home.timer"

# Ensure the backup script is executable
mkdir -p "$(dirname "$BACKUP_SCRIPT")"
if [ -f "$BACKUP_SCRIPT" ]; then
    chmod +x "$BACKUP_SCRIPT"
    chown sarath:sarath "$BACKUP_SCRIPT"
    echo "Verified backup-home.sh"
else
    echo "ERROR: backup-home.sh not found at $BACKUP_SCRIPT"
    exit 1
fi

# Create systemd service
if [ ! -f "$SERVICE_FILE" ]; then
    cat > "$SERVICE_FILE" <<'EOF'
[Unit]
Description=Backup Home Directory
After=network.target

[Service]
Type=oneshot
ExecStart=/home/sarath/.local/bin/backup-home.sh
RemainAfterExit=yes

[Install]
WantedBy=default.target
EOF
    echo "Created systemd service: $SERVICE_FILE"
fi

# Create systemd timer (daily at 2am)
if [ ! -f "$TIMER_FILE" ]; then
    cat > "$TIMER_FILE" <<'EOF'
[Unit]
Description=Run backup-home daily

[Timer]
OnCalendar=*-*-02/1:00:00
PersistentSec=yes

[Install]
WantedBy=timers.target
EOF
    echo "Created systemd timer: $TIMER_FILE"
fi

# Enable the service and timer
systemctl --user daemon-reload 2>/dev/null || true
systemctl --user enable --now backup-home.service 2>/dev/null || true
systemctl --user enable --now backup-home.timer 2>/dev/null || true

# Create the archives directory structure
ARCHIVE_DIR="$HOME/Downloads_Archive"
mkdir -p "$ARCHIVE_DIR/{Movies,Series,Documents,Images,Music,Archives,Apps,Subtitles}"
echo "Created archive directory structure: $ARCHIVE_DIR"

echo "Installation complete."
echo "Service: backup-home.service"
echo "Timer: backup-home.timer (daily at 02:00)"
echo "Runs: /home/sarath/.local/bin/backup-home.sh"
