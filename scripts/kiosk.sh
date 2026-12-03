#!/usr/bin/env bash
# Abre la interfaz de MusicBox a pantalla completa en la Raspberry (kiosco).
set -euo pipefail

URL="${MUSICBOX_URL:-http://localhost:8080}"

BROWSER=""
for candidate in chromium chromium-browser google-chrome; do
  if command -v "$candidate" >/dev/null 2>&1; then
    BROWSER="$(command -v "$candidate")"
    break
  fi
done
if [[ -z "$BROWSER" ]]; then
  echo "ERROR: no encuentro Chromium. Instálalo con: sudo apt install chromium" >&2
  exit 1
fi

# Espera a que el servidor responda (máximo 60 s).
for _ in $(seq 1 60); do
  if python3 - "$URL" <<'PY' >/dev/null 2>&1
import sys, urllib.request
urllib.request.urlopen(sys.argv[1] + "/api/status", timeout=1).read(1)
PY
  then
    break
  fi
  sleep 1
done

# Sin salvapantallas ni apagado de pantalla.
if command -v xset >/dev/null 2>&1 && [[ -n "${DISPLAY:-}" ]]; then
  xset s off  || true
  xset -dpms  || true
fi

exec "$BROWSER" \
  --kiosk "$URL" \
  --no-first-run \
  --no-default-browser-check \
  --disable-session-crashed-bubble \
  --disable-infobars \
  --disable-translate \
  --disable-background-networking \
  --disable-component-update \
  --disable-sync \
  --disable-features=Translate,MediaRouter \
  --autoplay-policy=no-user-gesture-required \
  --hide-scrollbars \
  --password-store=basic
