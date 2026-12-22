#!/usr/bin/env bash
# Uninstall script for sub_selector
# PikaOS (Debian fork): removes script, optionally cleans zenity

set -euo pipefail

echo "Uninstalling sub_selector..."

SCRIPT_PATH="/home/sarath/.local/bin/sub_selector.sh"

# Remove the script
if [ -f "$SCRIPT_PATH" ]; then
    rm -f "$SCRIPT_PATH"
    echo "Removed script: $SCRIPT_PATH"
else
    echo "No script found at: $SCRIPT_PATH"
fi

echo "Uninstallation complete."
