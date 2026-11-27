#!/usr/bin/env bash
# kcaa setup for Linux / macOS
#  1. creates a venv with the kcaa MCP server
#  2. installs the LLM SDKs into KiCad's own Python (the chat panel runs there)
#  3. links the plugin into KiCad's scripting/plugins directory
#  4. points the plugin settings at the venv interpreter
#
# Usage: ./setup_plugin.sh [KICAD_VERSION]   (default 9.0)
set -euo pipefail

KICAD_VERSION="${1:-9.0}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$HERE")"
VENV="$ROOT/.venv"

case "$(uname -s)" in
  Darwin)
    PLUGIN_DIR="$HOME/Documents/KiCad/$KICAD_VERSION/scripting/plugins"
    KICAD_PY="/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3"
    SETTINGS_DIR="$HOME/Library/Application Support/kcaa"
    ;;
  *)
    PLUGIN_DIR="$HOME/.local/share/kicad/$KICAD_VERSION/scripting/plugins"
    KICAD_PY="$(command -v python3)"   # Linux KiCad uses the system Python
    SETTINGS_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/kcaa"
    ;;
esac

echo "==> Creating virtualenv at $VENV"
python3 -m venv "$VENV"
"$VENV/bin/python" -m pip install --upgrade pip >/dev/null
"$VENV/bin/python" -m pip install -e "$ROOT"

echo "==> Installing LLM SDKs into KiCad's Python ($KICAD_PY)"
if [ -x "$KICAD_PY" ]; then
  "$KICAD_PY" -m pip install --user anthropic openai \
    || echo "    !! pip install failed; install 'anthropic' (and/or 'openai') for KiCad's Python manually"
else
  echo "    !! KiCad Python not found at $KICAD_PY - install 'anthropic' for it manually"
fi

echo "==> Linking plugin into $PLUGIN_DIR"
mkdir -p "$PLUGIN_DIR"
ln -sfn "$HERE" "$PLUGIN_DIR/kcaa_plugin"

echo "==> Writing settings"
mkdir -p "$SETTINGS_DIR"
SETTINGS="$SETTINGS_DIR/settings.json"
"$VENV/bin/python" - "$SETTINGS" "$VENV/bin/python" <<'PY'
import json, os, sys
path, py = sys.argv[1], sys.argv[2]
data = json.load(open(path)) if os.path.exists(path) else {}
data["python_path"] = py
json.dump(data, open(path, "w"), indent=2)
print("    python_path =", py)
PY

echo
echo "Done. Restart KiCad, open the PCB editor and use Tools > External Plugins > KiCad AI Assistant."
echo "Set ANTHROPIC_API_KEY (or OPENAI_API_KEY) in your environment, or enter a key in Settings."
