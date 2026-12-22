#!/usr/bin/env bash
# Uninstall script for mpv-share
# PikaOS (Debian fork): removes symlink, optionally cleans v4l2loopback

set -euo pipefail

echo "Uninstalling mpv-share..."

SCRIPT_DST="/home/sarath/.local/bin/mpv-share"
SCRIPT_SRC="/home/sarath/projects/cachy scripts/scripts/mpv-share"

# Remove the symlink
if [ -L "$SCRIPT_DST" ]; then
    rm -f "$SCRIPT_DST"
    echo "Removed symlink: $SCRIPT_DST"
elif [ -f "$SCRIPT_DST" ]; then
    rm -f "$SCRIPT_DST"
    echo "Removed script: $SCRIPT_DST"
else
    echo "No symlink/script found at: $SCRIPT_DST"
fi

# Note: do NOT remove the source script from ~/projects/cachy scripts/
# that would be upstream removal; only remove the local symlink

# Optionally remove v4l2loopback configuration (dangerous - ask)
read -p "Remove v4l2loopback configuration too? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    # Remove modprobe config
    rm -f /etc/modules-load.d/v4l2loopback.conf
    rm -f /etc/modprobe.d/v4l2loopback.conf
    rm -f /etc/udev/rules.d/99-mpvshare-cam.rules
    rm -f /etc/sudoers.d/mpvshare
    echo "Removed v4l2loopback configuration files"
    echo "NOTE: You may need to reboot or run: udevadm control --reload-rules"
fi

echo "Uninstallation complete."
