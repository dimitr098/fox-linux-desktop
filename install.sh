#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$HOME/.local/share/fox-linux"
CFG_DIR="$HOME/.config/fox-linux"
BIN_DIR="$HOME/.local/bin"
BIN_LINK="$BIN_DIR/fox"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "[Fox] Detecting Linux distribution..."
if command -v apt-get >/dev/null 2>&1; then
  sudo apt-get update
  sudo apt-get install -y python3 python3-venv python3-gi gir1.2-gtk-3.0 \
    gir1.2-ayatanaappindicator3-0.1 alsa-utils pulseaudio-utils xdg-utils curl
elif command -v pacman >/dev/null 2>&1; then
  sudo pacman -Sy --needed --noconfirm python python-gobject gtk3 \
    libayatana-appindicator alsa-utils libpulse xdg-utils curl
elif command -v dnf >/dev/null 2>&1; then
  sudo dnf install -y python3 python3-gobject gtk3 libayatana-appindicator-gtk3 \
    alsa-utils pulseaudio-utils xdg-utils curl
else
  echo "[Fox] Unsupported package manager. Install Python3, GTK3, AyatanaAppIndicator, curl manually."
  exit 1
fi

if ! command -v ollama >/dev/null 2>&1; then
  echo "[Fox] Installing local Ollama runtime..."
  curl -fsSL https://ollama.com/install.sh | sh
fi

TOTAL_RAM_GB=$(awk '/MemTotal/ {printf "%d", $2/1024/1024}' /proc/meminfo)
if [ "$TOTAL_RAM_GB" -ge 14 ]; then
  MODEL_NAME="qwen2.5-coder:7b"
else
  MODEL_NAME="qwen2.5:3b"
fi

echo "[Fox] Pulling offline model ($MODEL_NAME)..."
ollama pull "$MODEL_NAME" || echo "[Fox] Note: start 'ollama serve' and run 'ollama pull $MODEL_NAME'."

mkdir -p "$APP_DIR" "$CFG_DIR" "$BIN_DIR" "$HOME/.local/share/applications" "$APP_DIR/voices"
cp -r "$SCRIPT_DIR/src" "$SCRIPT_DIR/packaging" "$APP_DIR/"

if [ ! -f "$CFG_DIR/config.json" ]; then
  printf '{\n  "language": "bg",\n  "model": "%s",\n  "permission_level": 1,\n  "hybrid_search": false\n}\n' "$MODEL_NAME" > "$CFG_DIR/config.json"
fi

python3 -m venv "$APP_DIR/venv" --system-site-packages
"$APP_DIR/venv/bin/pip" install --upgrade pip
"$APP_DIR/venv/bin/pip" install requests duckduckgo-search faster-whisper piper-tts

cat << 'LAUNCHER' > "$BIN_LINK"
#!/usr/bin/env bash
exec "$HOME/.local/share/fox-linux/venv/bin/python" "$HOME/.local/share/fox-linux/src/main.py" "$@"
LAUNCHER
chmod +x "$BIN_LINK"

sed "s|__EXEC__|$BIN_LINK|g; s|__ICON__|$APP_DIR/packaging/fox.svg|g" \
  "$APP_DIR/packaging/fox-assistant.desktop" > "$HOME/.local/share/applications/fox-assistant.desktop"

echo "[Fox] Installation complete!"
echo "Run 'fox' in terminal (make sure ~/.local/bin is in PATH) or launch Fox Desktop Assistant from your menu."