#!/usr/bin/env bash
set -euo pipefail

usage() {
    notify-send "Subtitles" "Usage: $0 <video-file>" 2>/dev/null || true
    exit 1
}

VIDEO_PATH="${1:-}"
[ -n "$VIDEO_PATH" ] && [ -f "$VIDEO_PATH" ] || usage

LANG_CODE="${SUB_LANG:-en}"
SUBLIMINAL="${SUBLIMINAL:-$HOME/.local/bin/subliminal}"
if [ ! -x "$SUBLIMINAL" ]; then
    notify-send "Subtitles" "subliminal not found: $SUBLIMINAL" 2>/dev/null || true
    exit 1
fi
if ! command -v notify-send >/dev/null 2>&1; then
    echo "notify-send is required." >&2
    exit 1
fi

DIR="$(dirname -- "$VIDEO_PATH")"
LOG="$(mktemp)"
trap 'rm -f -- "$LOG"' EXIT

notify-send -t 2000 "🔍 Searching..." "Fetching the best subtitle match..." 2>/dev/null || true

if "$SUBLIMINAL" download -l "$LANG_CODE" -d "$DIR" "$VIDEO_PATH" > "$LOG" 2>&1 &&
    grep -Eq 'Downloaded [1-9][0-9]* subtitle' "$LOG"; then
    notify-send "✅ Success" "Found and downloaded the best match!" 2>/dev/null || true
else
    notify-send -t 4000 "Subtitles" "No subtitle found. Check the file name or your internet connection." 2>/dev/null || true
    exit 1
fi
