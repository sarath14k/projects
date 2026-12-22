#!/usr/bin/env bash
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
    echo "Please run as root (use sudo)" >&2
    exit 1
fi

STAMP="$(date +%Y%m%d-%H%M%S)"

echo "Updating SDDM configuration..."
if [ -f /etc/sddm.conf ]; then
    cp -a /etc/sddm.conf "/etc/sddm.conf.bak.$STAMP"
fi
cat > /etc/sddm.conf <<'EOF'
[Autologin]
User=sarath
Session=hyprland-uwsm
EOF

if [ -f /etc/default/grub ]; then
    echo "Updating GRUB configuration..."
    cp -a /etc/default/grub "/etc/default/grub.bak.$STAMP"
    sed -i 's/\bsplash\b//g' /etc/default/grub
    if command -v grub-mkconfig >/dev/null 2>&1; then
        grub-mkconfig -o /boot/grub/grub.cfg
    elif command -v update-grub >/dev/null 2>&1; then
        update-grub
    else
        echo "Warning: neither grub-mkconfig nor update-grub was found." >&2
    fi
else
    echo "Warning: /etc/default/grub not found; skipping GRUB update." >&2
fi

echo "Done! Please reboot to see the changes."
