#!/usr/bin/env bash
# Install script for mpv-share-opener
# PikaOS (Debian fork) compatible: sets up symlink/alias to mpv-share

set -euo pipefail

echo "Installing mpv-share-opener..."

SCRIPT_DST="/home/sarath/.local/bin/mpv-share-opener"
SCRIPT_SRC="/home/sarath/projects/cachy scripts/scripts/mpv-share"

# Create the opener script (already exists; just verify)
if [ ! -f "$SCRIPT_DST" ]; then
    # Create a minimal opener that delegates to mpv-share
    mkdir -p "$(dirname "$SCRIPT_DST")"
    cat > "$SCRIPT_DST" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
VIDEO_FILE="${1:-}"
if [ -z "$VIDEO_FILE" ]; then
    echo "Usage: mpv-share-opener <video-file>" >&2
    exit 1
fi
exec "$HOME/.local/bin/mpv-share" "$VIDEO_FILE"
EOF
    chmod +x "$SCRIPT_DST"
    chown sarath:sarath "$SCRIPT_DST"
    echo "Created mpv-share-opener"
else
    echo "mpv-share-opener already exists at $SCRIPT_DST"
fi

# Ensure mpv-share symlink exists (required by opener)
MPV_SHARE_LINK="/home/sarath/.local/bin/mpv-share"
if [ ! -L "$MPV_SHARE_LINK" ] && [ ! -f "$MPV_SHARE_LINK" ]; then
    ln -sf "/home/sarath/projects/cachy scripts/scripts/mpv-share" "$MPV_SHARE_LINK"
    echo "Created symlink: $MPV_SHARE_LINK -> cachy scripts/mpv-share"
elif [ -L "$MPV_SHARE_LINK" ]; then
    echo "Symlink already exists: $MPV_SHARE_LINK -> $(readlink "$MPV_SHARE_LINK")"
fi

echo "Installation complete."
echo "Usage: /home/sarath/.local/bin/mpv-share-opener <video-file>"
