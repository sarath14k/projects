#!/usr/bin/env bash
# Install script for toggle-record
# PikaOS (Debian fork) compatible: checks deps via apt, sets up env

set -euo pipefail

echo "Installing toggle-record..."

SCRIPT_PATH="/home/sarath/.local/bin/toggle-record.sh"
REC_DIR="$HOME/Videos/Recordings"
LOG_FILE="$HOME/recording_debug.log"

# Ensure script directory exists
mkdir -p "$(dirname "$SCRIPT_PATH")"

# Verify script is placed
if [ ! -f "$SCRIPT_PATH" ]; then
    echo "ERROR: toggle-record.sh not found at $SCRIPT_PATH"
    exit 1
fi

chmod +x "$SCRIPT_PATH"
chown sarath:sarath "$SCRIPT_PATH"
echo "Verified script at $SCRIPT_PATH"

# Check for required dependencies and install via apt if missing
MISSING=0
for cmd in rofi gpu-screen-recorder hyprctl jq slurm notify-send; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        echo "Missing dependency: $cmd"
        MISSING=1
    fi
done

if [ "$MISSING" -eq 1 ]; then
    echo "Installing missing dependencies via apt..."
    # PikaOS uses apt; install common recording/streaming deps
    apt-get update -qq 2>/dev/null
    apt-get install -y -qq rofi gpu-screen-recorder jq libnotify-bin 2>/dev/null || {
        echo "Warning: could not install all dependencies via apt"
        echo "Please install manually: rofi, gpu-screen-recorder, jq, libnotify-bin"
    }
fi

# Ensure recordings directory exists
mkdir -p "$REC_DIR"
chown sarath:sarath "$REC_DIR"
echo "Ensured recordings directory: $REC_DIR"

# Set up log file
touch "$LOG_FILE"
chown sarath:sarath "$LOG_FILE"
echo "Ensured log file: $LOG_FILE"

# Create systemd user service for toggle-record (manual trigger)
SERVICE_FILE="/home/sarath/.config/systemd/user/toggle-record.service"
if [ ! -f "$SERVICE_FILE" ]; then
    cat > "$SERVICE_FILE" <<EOF
[Unit]
Description=Screen Recording Toggle
After=hyprland.service

[Service]
Type=oneshot
ExecStart=/home/sarath/.local/bin/toggle-record.sh
RemainAfterExit=yes

[Install]
WantedBy=default.target
EOF
    echo "Created systemd service: $SERVICE_FILE"
fi

echo "Installation complete."
echo "Usage: /home/sarath/.local/bin/toggle-record.sh"
echo "Dependencies checked/ installed as needed."
