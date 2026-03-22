#!/usr/bin/env bash
set -euo pipefail

DISPLAY="${DISPLAY:-:99}"
SCREEN_GEOMETRY="${SCREEN_GEOMETRY:-1280x800x24}"
FIREFOX_URL="${FIREFOX_URL:-http://challenge:8080/}"

cleanup() {
  local exit_code=$?
  trap - EXIT INT TERM
  pkill -TERM -P $$ 2>/dev/null || true
  wait || true
  exit "$exit_code"
}

trap cleanup EXIT INT TERM

Xvfb "$DISPLAY" -screen 0 "$SCREEN_GEOMETRY" -ac +extension RANDR &

for _ in $(seq 1 20); do
  if xdpyinfo -display "$DISPLAY" >/dev/null 2>&1; then
    break
  fi
  sleep 0.5
done

fluxbox >/tmp/fluxbox.log 2>&1 &
x11vnc -display "$DISPLAY" -forever -shared -nopw -rfbport 5900 -o /tmp/x11vnc.log >/dev/null 2>&1 &
websockify --web=/usr/share/novnc/ 6080 127.0.0.1:5900 >/tmp/websockify.log 2>&1 &

cd /opt/firefox4
./firefox -no-remote -profile /opt/firefox-profile "$FIREFOX_URL" >/tmp/firefox.log 2>&1 &
FIREFOX_PID=$!

wait "$FIREFOX_PID"
