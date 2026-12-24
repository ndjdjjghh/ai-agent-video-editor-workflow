#!/bin/bash
# Installs everything the editor needs, on macOS or Debian/Ubuntu Linux. All free / open source.
# Safe to run again at any time: it skips what is already there.
set -e
cd "$(dirname "$0")"
say()  { printf '\n==> %s\n' "$*"; }
stop() { printf '\n✗ %s\n' "$*" >&2; exit 1; }
OS=$(uname -s)

good_python() { "$1" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; }
find_python() {
  for p in python3 python3.13 python3.12 python3.11 python3.14 python3.10; do
    if command -v "$p" >/dev/null && good_python "$p"; then command -v "$p"; return; fi
  done
}
# The browser file itself must be there, not only the Playwright package
browser_ok() { node -e "process.exit(require('fs').existsSync(require('playwright').chromium.executablePath())?0:1)" 2>/dev/null; }

if [ "$OS" = Darwin ]; then
  [ "$(uname -m)" = arm64 ] && say "macOS on Apple Silicon" || say "macOS on Intel (not a supported target; trying anyway)"
  for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do
    if ! command -v brew >/dev/null && [ -x "$b" ]; then eval "$("$b" shellenv)"; fi
  done
  command -v brew >/dev/null || stop "Homebrew is not installed. Install it from https://brew.sh (one command), open a new Terminal window, then run ./setup.sh again."
  # ffmpeg-full: Homebrew's plain ffmpeg has no subtitle or HDR support
  if ! brew list --formula ffmpeg-full >/dev/null 2>&1; then say "Installing FFmpeg"; brew install ffmpeg-full; fi
  command -v node >/dev/null || { say "Installing Node.js"; brew install node; }
  [ -n "$(find_python)" ] || { say "Installing Python"; brew install python@3.13; }
  PY=$(find_python); VENV=1
elif [ "$OS" = Linux ]; then
  say "Linux"
  SUDO=""; [ "$(id -u)" = 0 ] || SUDO=sudo
  need=""
  command -v ffmpeg >/dev/null || need="$need ffmpeg"
  command -v curl >/dev/null || need="$need curl"
  command -v node >/dev/null || need="$need nodejs npm"
  fc-list 2>/dev/null | grep -q NotoColorEmoji || need="$need fontconfig fonts-noto-color-emoji"
  PY=$(find_python); [ -n "$PY" ] || need="$need python3"
  # Newer Debian/Ubuntu do not allow pip to touch the system's Python: use a private one
  if [ -n "$PY" ] && "$PY" -c 'import sysconfig,os,sys; sys.exit(not os.path.exists(sysconfig.get_path("stdlib")+"/EXTERNALLY-MANAGED"))'; then
    VENV=1; "$PY" -c 'import ensurepip' 2>/dev/null || need="$need python3-venv"
  fi
  if [ -n "$need" ]; then
    command -v apt-get >/dev/null || stop "Please install these with your system's package tool, then run ./setup.sh again:$need"
    say "Installing:$need"
    $SUDO apt-get update || true
    $SUDO apt-get install -y $need
  fi
  PY=$(find_python); [ -n "$PY" ] || stop "Python 3.10 or newer is needed."
else
  stop "Only macOS and Linux are supported. On Windows, install WSL (Ubuntu) and run this inside it."
fi

# If the plain "python3" command is too old, a newer one is used through .venv
[ "$PY" = "$(command -v python3)" ] || VENV=1
if [ -n "$VENV$EDITOR_FORCE_VENV" ] || [ -d .venv ]; then
  if ! .venv/bin/python -c 'import pip' 2>/dev/null; then
    say "Creating the project's own Python in .venv"
    "$PY" -m venv --clear .venv
  fi
  PY=.venv/bin/python
fi
say "Installing Python packages (the first time takes several minutes)"
"$PY" -m pip install -q --disable-pip-version-check -r requirements.txt \
  || stop "The Python packages could not be installed. Check the internet connection and run ./setup.sh again."

if ! browser_ok; then                          # draws the animated captions
  say "Installing the caption drawing browser"
  node -e "require('playwright')" 2>/dev/null || npm install --no-save --no-package-lock playwright
  if [ "$OS" = Linux ]; then npx playwright install --with-deps chromium; else npx playwright install chromium; fi
fi
say "Checking"
if "$PY" editor.py doctor; then echo "Setup OK"; else stop "Setup finished, but something still needs attention. See 'How to fix' above."; fi
