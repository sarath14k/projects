#!/usr/bin/env bash
# Install script for monitor-autoswitch
# PikaOS (Debian fork) compatible: uses apt

set -euo pipefail

echo "Installing monitor-autoswitch..."

# Ensure Python script is executable and in path
SCRIPT_PATH="/home/sarath/.local/bin/monitor-autoswitch.py"
mkdir -p "$(dirname "$SCRIPT_PATH")"
if [ ! -x "$SCRIPT_PATH" ]; then
    chmod +x "$SCRIPT_PATH"
    chown sarath:sarath "$SCRIPT_PATH"
    echo "Set executable permission on $SCRIPT_PATH"
fi

# Ensure systemd user service file exists
SERVICE_FILE="/home/sarath/.config/systemd/user/monitor-autoswitch.service"
TIMER_FILE="/home/sarath/.config/systemd/user/monitor-autoswitch.timer"

if [ ! -f "$SERVICE_FILE" ]; then
    cat > "$SERVICE_FILE" <<'EOF'
[Unit]
Description=Automated Monitor Switcher Daemon
After=hyprland.service

[Service]
Type=simple
ExecStart=/home/sarath/.local/bin/monitor-autoswitch.py
Restart=always
RestartSec=5
User=sarath

[Install]
WantedBy=default.target
EOF
    echo "Created systemd service: $SERVICE_FILE"
fi

if [ ! -f "$TIMER_FILE" ]; then
    cat > "$TIMER_FILE" <<'EOF'
[Unit]
Description=Run monitor-autoswitch every 4 seconds

[Timer]
OnBootSec=5s
OnUnitActiveSec=4s
PersistentSec=yes

[Install]
WantedBy=timers.target
EOF
    echo "Created systemd timer: $TIMER_FILE"
fi

# Enable the service and timer
systemctl --user daemon-reload 2>/dev/null || true
systemctl --user enable --now monitor-autoswitch.service 2>/dev/null || true
systemctl --user enable --now monitor-autoswitch.timer 2>/dev/null || true

echo "Installation complete."
echo "Service: monitor-autoswitch.service (polls every 4s)"
echo "Timer: monitor-autoswitch.timer (every 4s)"
