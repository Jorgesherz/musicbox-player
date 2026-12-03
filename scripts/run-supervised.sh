#!/usr/bin/env bash
# Lanza MusicBox y lo relanza si se cae (equivalente al supervisor de Windows).
cd "$(dirname "$0")/.."

PYTHON=".venv/bin/python"
[[ -x "$PYTHON" ]] || PYTHON="python3"

failures=0
while true; do
  "$PYTHON" desktop.py
  code=$?
  if [[ $code -eq 0 ]]; then
    exit 0
  fi
  failures=$((failures + 1))
  if [[ $failures -ge 5 ]]; then
    echo "MusicBox se ha cerrado varias veces; revisa var/musicbox.log" >&2
    exit 1
  fi
  sleep $((3 * failures))
done
