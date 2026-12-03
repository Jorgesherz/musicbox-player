#!/usr/bin/env bash
# Configura la interfaz de MusicBox para que se abra sola a pantalla completa
# al iniciar la sesión gráfica de la Raspberry Pi.
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
chmod +x "$APP_DIR/scripts/kiosk.sh"

if ! command -v chromium >/dev/null 2>&1 && ! command -v chromium-browser >/dev/null 2>&1; then
  echo "==> Instalando Chromium…"
  sudo apt-get update -qq
  sudo apt-get install -y chromium || sudo apt-get install -y chromium-browser
fi

echo "==> Registrando autostart…"
mkdir -p "$HOME/.config/autostart"
cat > "$HOME/.config/autostart/musicbox-kiosk.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=MusicBox
Comment=Interfaz de MusicBox a pantalla completa
Exec=$APP_DIR/scripts/kiosk.sh
Terminal=false
X-GNOME-Autostart-enabled=true
EOF

# Cursor oculto tras unos segundos de inactividad (opcional).
if ! command -v unclutter >/dev/null 2>&1; then
  sudo apt-get install -y unclutter >/dev/null 2>&1 || true
fi

cat <<'TXT'

Listo. Cierra sesión y vuelve a entrar (o reinicia la Pi) para ver MusicBox
a pantalla completa.

- Salir del kiosco:  Alt+F4
- Si usas Raspberry Pi OS Lite (sin escritorio), mira la sección "Kiosco mínimo"
  del README para montarlo con cage.
TXT
