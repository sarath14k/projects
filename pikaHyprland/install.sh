#!/usr/bin/env bash
set -euo pipefail

if [ "$(id -u)" -eq 0 ]; then
    echo "Run this installer as your normal user; it uses sudo when needed." >&2
    exit 1
fi

TARGET_USER="$(id -un)"
BRIDGE_PATTERN='^([^ ]*/)?python3 .*/mpv_bridge\.py$'

echo "🚀 Starting MeetShare Pro Universal Installer..."

if command -v apt >/dev/null 2>&1; then
    sudo apt-get update
    sudo apt-get install -y mpv zenity pipewire-bin python3 libnotify-bin
elif command -v dnf >/dev/null 2>&1; then
    sudo dnf install -y mpv zenity pipewire-utils python3 libnotify
elif command -v pacman >/dev/null 2>&1; then
    sudo pacman -S --noconfirm mpv zenity pipewire python3 libnotify
else
    echo "❌ Unknown package manager. Please install mpv, zenity, pipewire, and python3 manually." >&2
    exit 1
fi

if ! command -v modprobe >/dev/null 2>&1 || ! command -v chmod >/dev/null 2>&1; then
    echo "❌ modprobe and chmod are required." >&2
    exit 1
fi
MODPROBE_BIN="$(command -v modprobe)"
CHMOD_BIN="$(command -v chmod)"

echo "v4l2loopback" | sudo tee /etc/modules-load.d/v4l2loopback.conf >/dev/null
echo 'options v4l2loopback devices=1 exclusive_caps=1,1,1,1 card_label="MPV Virtual Cam" video_nr=2' |
    sudo tee /etc/modprobe.d/v4l2loopback.conf >/dev/null
echo 'KERNEL=="video2", SUBSYSTEM=="video4linux", MODE="0666"' |
    sudo tee /etc/udev/rules.d/99-mpvshare-cam.rules >/dev/null

SUDOERS_TMP="$(mktemp)"
trap 'rm -f -- "$SUDOERS_TMP"' EXIT
printf '%s ALL=(ALL) NOPASSWD: %s v4l2loopback *, %s 666 /dev/video2\n' \
    "$TARGET_USER" "$MODPROBE_BIN" "$CHMOD_BIN" > "$SUDOERS_TMP"
if command -v visudo >/dev/null 2>&1 && ! visudo -cf "$SUDOERS_TMP" >/dev/null; then
    echo "❌ Generated sudoers rule failed validation." >&2
    exit 1
fi
sudo install -m 0440 "$SUDOERS_TMP" /etc/sudoers.d/mpvshare

sudo modprobe v4l2loopback || true
sudo udevadm control --reload-rules || true
sudo udevadm trigger --subsystem-match=video4linux || true

INSTALL_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BRIDGE_PATH="$INSTALL_DIR/mpv_bridge.py"
if [ ! -f "$BRIDGE_PATH" ]; then
    echo "❌ mpv_bridge.py was not found next to this installer." >&2
    exit 1
fi

AUTOSTART_DIR="$HOME/.config/autostart"
mkdir -p "$AUTOSTART_DIR"
cat > "$AUTOSTART_DIR/meetshare.desktop" <<EOF
[Desktop Entry]
Type=Application
Exec=python3 "$BRIDGE_PATH"
Hidden=false
NoDisplay=false
X-GNOME-Autostart-enabled=true
Name=MeetShare Bridge
Comment=Media Sharing Bridge for Google Meet
EOF

HYPR_CONF="$HOME/.config/hypr/hyprland.conf"
if [ -f "$HYPR_CONF" ] && ! grep -q "mpv_bridge.py" "$HYPR_CONF"; then
    printf 'exec-once = python3 "%s"\n' "$BRIDGE_PATH" >> "$HYPR_CONF"
fi

pkill -f "$BRIDGE_PATTERN" 2>/dev/null || true
for _ in {1..20}; do
    pgrep -f "$BRIDGE_PATTERN" >/dev/null 2>&1 || break
    sleep 0.1
done

nohup python3 "$BRIDGE_PATH" > /tmp/mpv_bridge.log 2>&1 &
disown || true

echo "🎉 Universal Installation Complete!"
echo "Your dashboard is live at: http://127.0.0.1:9999/"
