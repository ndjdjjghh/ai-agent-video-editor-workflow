#!/bin/bash
# Opens the private website on this computer only. Keep this window open while you use it; Ctrl+C stops it.
# The first time it installs what is missing (free) and asks you to choose a password.
cd "$(dirname "$0")" || exit 1
stop() { printf '\n✗ %s\n' "$*" >&2; exit 1; }
export PORT="${PORT:-8000}"
python() { if [ -x .venv/bin/python ]; then .venv/bin/python "$@"; else python3 "$@"; fi; }

if [ ! -f .setup-done ]; then
  bash setup.sh || stop "Setup did not finish. Read the message above, then start this file again."
  python -m pip install -q --disable-pip-version-check -r requirements-web.txt || stop "The website packages could not be installed. Check the internet connection and start this file again."
  touch .setup-done
fi
if [ ! -f "${EDITOR_DATA:-web_data}/password.json" ]; then
  until python web/server.py password; do [ -t 0 ] || exit 1; echo "Please try again."; done
fi
# Open the browser as soon as the website answers
( for _ in $(seq 60); do
    if curl -s -o /dev/null "http://127.0.0.1:$PORT/"; then
      if command -v open >/dev/null; then open "http://127.0.0.1:$PORT/"; elif command -v xdg-open >/dev/null; then xdg-open "http://127.0.0.1:$PORT/"; fi
      break
    fi; sleep 1
  done ) >/dev/null 2>&1 &
python web/server.py
