#!/bin/bash
set -e
[ "$(id -u)" -eq 0 ] || { echo "Run with sudo: sudo $0"; exit 1; }

MODPROBE_BIN=$(command -v modprobe)
CHMOD_BIN=$(command -v chmod)
TARGET_USER="${SUDO_USER:-sarath}"

echo "v4l2loopback" > /etc/modules-load.d/v4l2loopback.conf
echo 'options v4l2loopback devices=1 exclusive_caps=1,1,1,1 card_label="MPV Virtual Cam" video_nr=2' > /etc/modprobe.d/v4l2loopback.conf
echo 'KERNEL=="video2", SUBSYSTEM=="video4linux", MODE="0666"' > /etc/udev/rules.d/99-mpvshare-cam.rules
echo "$TARGET_USER ALL=(ALL) NOPASSWD: $MODPROBE_BIN v4l2loopback *, $CHMOD_BIN 666 /dev/video2" > /etc/sudoers.d/mpvshare
chmod 440 /etc/sudoers.d/mpvshare

modprobe v4l2loopback
udevadm control --reload-rules
udevadm trigger --subsystem-match=video4linux
echo "Virtual cam ready: $(v4l2-ctl --list-devices | grep -A1 'MPV Virtual Cam' | tail -1)"
