#!/usr/bin/env bash
# Install script for vocalpulse
# PikaOS (Debian fork): venv setup, ROCm/HSA env vars

set -euo pipefail

echo "Installing vocalpulse..."

VOCALPULSE_DIR="$HOME/.local/share/vocalpulse"
VOCALPULSE_SCRIPT="/home/sarath/.local/bin/vocalpulse"
VOCALPULSE_VENV="$VOCALPULSE_DIR/venv"

# Ensure the GUI script exists at source
VOCALPULSE_GUI="$VOCALPULSE_DIR/gui.py"
if [ ! -f "$VOCALPULSE_GUI" ]; then
    echo "ERROR: vocalpulse GUI not found at $VOCALPULSE_GUI"
    echo "Source repo may not have gui.py"
    exit 1
fi

# Create venv if it doesn't exist
if [ ! -d "$VOCALPULSE_VENV" ]; then
    echo "Creating Python virtual environment..."
    python3 -m venv "$VOCALPULSE_VENV"
    # Install any needed packages (minimal for now)
    "$VOCALPULSE_VENV/bin/pip" install --upgrade pip 2>/dev/null || true
fi

# Make the wrapper script executable
mkdir -p "$(dirname "$VOCALPULSE_SCRIPT")"
if [ ! -f "$VOCALPULSE_SCRIPT" ]; then
    cat > "$VOCALPULSE_SCRIPT" <<'EOF'
#!/usr/bin/env bash
export HSA_OVERRIDE_GFX_VERSION=12.0.0
export PYTORCH_ROCM_ARCH=gfx1200
source /home/sarath/.local/share/vocalpulse/venv/bin/activate
python /home/sarath/.local/share/vocalpulse/gui.py "$@"
EOF
    chmod +x "$VOCALPULSE_SCRIPT"
    chown sarath:sarath "$VOCALPULSE_SCRIPT"
    echo "Created vocalpulse wrapper: $VOCALPULSE_SCRIPT"
else
    echo "vocalpulse wrapper already exists: $VOCALPULSCRIPT"
fi

# Set environment vars in profile if not already present
PROFILE="/home/sarath/.bashrc"
for var in "HSA_OVERRIDE_GFX_VERSION" "PYTORCH_ROCM_ARCH"; do
    if ! grep -q "export $var=" "$PROFILE" 2>/dev/null; then
        echo "export $var=\${${var:-12.0.0}}" >> "$PROFILE"
        echo "Added $var to $PROFILE"
    fi
done

echo "Installation complete."
echo "Usage: /home/sarath/.local/bin/vocalpulse"
