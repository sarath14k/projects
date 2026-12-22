#!/usr/bin/env bash
set -u

BRIDGE_PATTERN='^([^ ]*/)?python3 .*/mpv_bridge\.py$'

echo "🗑️ Starting MeetShare Pro Uninstallation..."

if pgrep -f "$BRIDGE_PATTERN" >/dev/null 2>&1; then
    echo "🛑 Stopping the background bridge..."
    pkill -f "$BRIDGE_PATTERN" 2>/dev/null || true
    for _ in {1..20}; do
        pgrep -f "$BRIDGE_PATTERN" >/dev/null 2>&1 || break
        sleep 0.1
    done
fi

echo "📂 Removing autostart entries..."
rm -f "$HOME/.config/autostart/meetshare.desktop"

echo "🖥️ Cleaning Hyprland config..."
for cfg in "$HOME/.config/hypr/hyprland.conf" "$HOME/.config/hypr/hyprland.lua" "$HOME/.config/hypr/exec.conf"; do
    if [ -f "$cfg" ] && grep -q 'mpv_bridge\.py' "$cfg"; then
        sed -i '/mpv_bridge\.py/d' "$cfg"
    fi
done

SYSTEM_FILES=(
    /etc/modules-load.d/v4l2loopback.conf
    /etc/modprobe.d/v4l2loopback.conf
    /etc/udev/rules.d/99-mpvshare-cam.rules
    /etc/sudoers.d/mpvshare
)
for file in "${SYSTEM_FILES[@]}"; do
    if [ -e "$file" ]; then
        sudo rm -f -- "$file" 2>/dev/null || echo "Warning: could not remove $file" >&2
    fi
done

echo "-------------------------------------------------------"
echo "✅ UNINSTALLATION COMPLETE!"
echo "-------------------------------------------------------"
echo "Note: System dependencies (mpv, pipewire, etc.) were kept"
echo "as they may be used by other applications."
echo ""
echo "To completely remove the files, you can delete this folder:"
echo "rm -rf \"$PWD\""
echo "-------------------------------------------------------"
