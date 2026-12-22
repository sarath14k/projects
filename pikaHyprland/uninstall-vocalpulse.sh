#!/usr/bin/env bash
# Uninstall script for vocalpulse
# PikaOS (Debian fork): removes venv, wrapper, cleans profile

set -euo pipefail

echo "Uninstalling vocalpulse..."

VOCALPULSE_DIR="$HOME/.local/share/vocalpulse"
VOCALPULSE_SCRIPT="/home/sarath/.local/bin/vocalpulse"
VOCALPULSE_VENV="$VOCALPULSE_DIR/venv"
PROFILE="/home/sarath/.bashrc"

# Remove the wrapper script
if [ -f "$VOCALPULSE_SCRIPT" ]; then
    rm -f "$VOCALPULSE_SCRIPT"
    echo "Removed wrapper: $VOCALPULSE_SCRIPT"
fi

# Optionally remove the venv (ask)
read -p "Remove Python venv at $VOCALPULSE_VENV? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    rm -rf "$VOCALPULSE_VENV"
    echo "Removed venv: $VOCALPULSE_VENV"
fi

# Optionally remove the GUI script source
read -p "Remove GUI script at $VOCALPULSE_GUI? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    rm -f "$VOCALPULSE_GUI"
    echo "Removed GUI script: $VOCALPULSE_GUI"
fi

# Remove env vars from profile (safe: just remove the lines)
if [ -f "$PROFILE" ]; then
    # Remove HSA_OVERRIDE_GFX_VERSION and PYTORCH_ROCM_ARCH lines
    sed -i "/^export HSA_OVERRIDE_GFX_VERSION/d" "$PROFILE"
    sed -i "/^export PYTORCH_ROCM_ARCH/d" "$PROFILE"
    echo "Cleaned env vars from $PROFILE"
fi

echo "Uninstallation complete."
