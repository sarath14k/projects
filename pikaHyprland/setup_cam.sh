#!/usr/bin/env bash
set -euo pipefail

[ "$(id -u)" -eq 0 ] || { echo "Run with sudo: sudo $0" >&2; exit 1; }

MODPROBE_BIN="$(command -v modprobe)"
CHMOD_BIN="$(command -v chmod)"
TARGET_USER="${SUDO_USER:-}"
if [ -z "$TARGET_USER" ] || [ "$TARGET_USER" = "root" ]; then
    echo "Run with sudo from your normal user account." >&2
    exit 1
fi

install -d /etc/modules-load.d /etc/modprobe.d /etc/udev/rules.d /etc/sudoers.d

echo "v4l2loopback" > /etc/modules-load.d/v4l2loopback.conf
echo 'options v4l2loopback devices=1 exclusive_caps=1,1,1,1 card_label="MPV Virtual Cam" video_nr=2' > /etc/modprobe.d/v4l2loopback.conf
echo 'KERNEL=="video2", SUBSYSTEM=="video4linux", MODE="0666"' > /etc/udev/rules.d/99-mpvshare-cam.rules

SUDOERS_TMP="$(mktemp)"
trap 'rm -f -- "$SUDOERS_TMP"' EXIT
printf '%s ALL=(ALL) NOPASSWD: %s v4l2loopback *, %s 666 /dev/video2\n' \
    "$TARGET_USER" "$MODPROBE_BIN" "$CHMOD_BIN" > "$SUDOERS_TMP"
if command -v visudo >/dev/null 2>&1 && ! visudo -cf "$SUDOERS_TMP" >/dev/null; then
    echo "Generated sudoers rule failed validation." >&2
    exit 1
fi
install -m 0440 "$SUDOERS_TMP" /etc/sudoers.d/mpvshare

modprobe v4l2loopback
udevadm control --reload-rules
udevadm trigger --subsystem-match=video4linux
udevadm settle --timeout=3 2>/dev/null || true
echo "Virtual cam ready: $(v4l2-ctl --list-devices | grep -A1 'MPV Virtual Cam' | tail -1)"
