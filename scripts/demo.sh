#!/usr/bin/env bash
# Start the whole demo: the agent service on this laptop, the app on the phone over USB, and the market
# dashboard in Brave.
# Usage: scripts/demo.sh [--emulator]
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PORT=8080
APP=com.equinox.negotiator
DEVICE=-d
[[ "${1:-}" == "--emulator" ]] && DEVICE=-e

export JAVA_HOME="$(/usr/libexec/java_home -v 21)"
export ANDROID_HOME="${ANDROID_HOME:-$HOME/Library/Android/sdk}"

echo "Stopping any previous agent service on port $PORT"
lsof -ti "tcp:$PORT" -sTCP:LISTEN | xargs kill 2>/dev/null || true

echo "Building and installing the app"
(cd "$ROOT/android" && ./gradlew -q assembleDebug)
adb "$DEVICE" install -r "$ROOT/android/app/build/outputs/apk/debug/app-debug.apk" >/dev/null
adb "$DEVICE" reverse "tcp:$PORT" "tcp:$PORT" >/dev/null
# Android freezes background apps: keep the screen on while plugged in.
adb "$DEVICE" shell svc power stayon usb

echo "Starting the agent service on http://127.0.0.1:$PORT"
cd "$ROOT/server"
uv run python -m negotiator &
SERVER=$!
trap 'kill $SERVER 2>/dev/null' EXIT
until curl -s -o /dev/null "http://127.0.0.1:$PORT/api/services"; do sleep 0.2; done

adb "$DEVICE" shell am start -S -n "$APP/.MainActivity" >/dev/null
open -a "Brave Browser" "http://localhost:$PORT/market/"

echo "Ready. Long press the title \"El negociador\" in the app to reset. Ctrl+C stops everything."
wait $SERVER
