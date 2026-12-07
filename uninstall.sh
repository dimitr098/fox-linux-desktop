#!/usr/bin/env bash
set -euo pipefail
rm -rf "$HOME/.local/share/fox-linux"
rm -f "$HOME/.local/bin/fox"
rm -f "$HOME/.local/share/applications/fox-assistant.desktop"
rm -f "$HOME/.config/autostart/fox-assistant.desktop"
echo "[Fox] Uninstalled Fox Desktop."