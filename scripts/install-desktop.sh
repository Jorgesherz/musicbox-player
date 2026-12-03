#!/usr/bin/env bash
# Instala MusicBox como aplicación de escritorio en Raspberry Pi OS,
# con arranque automático al iniciar sesión.
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
say() { printf '\033[1;33m==>\033[0m %s\n' "$*"; }

say "Instalando Tkinter…"
sudo apt-get update -qq
sudo apt-get install -y python3-tk

if [[ ! -x "$APP_DIR/.venv/bin/python" ]]; then
  say "Creando entorno virtual…"
  python3 -m venv "$APP_DIR/.venv"
  "$APP_DIR/.venv/bin/pip" install --quiet --upgrade pip
  "$APP_DIR/.venv/bin/pip" install --quiet -r "$APP_DIR/requirements.txt"
fi

# El modo ventana y el modo servidor comparten reproductor: solo uno puede estar.
say "Desactivando el servicio web (si estaba activo)…"
systemctl --user disable --now musicbox 2>/dev/null || true
rm -f "$HOME/.config/autostart/musicbox-kiosk.desktop"

say "Creando entrada de aplicación…"
mkdir -p "$HOME/.local/share/applications" "$HOME/.config/autostart"
cat > "$HOME/.local/share/applications/musicbox.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=MusicBox
Comment=Reproductor de música programado
Exec=/bin/sh $APP_DIR/scripts/run-supervised.sh
Path=$APP_DIR
Icon=$APP_DIR/musicbox.png
Terminal=false
Categories=Audio;Music;Player;
StartupNotify=false
EOF

say "Activando el arranque automático al iniciar sesión…"
cat > "$HOME/.config/autostart/musicbox.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=MusicBox
Comment=Reproductor de música programado
Exec=/bin/sh $APP_DIR/scripts/run-supervised.sh
Path=$APP_DIR
Icon=$APP_DIR/musicbox.png
Terminal=false
X-GNOME-Autostart-enabled=true
X-GNOME-Autostart-Delay=3
EOF

DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || true)"
[[ -n "$DESKTOP_DIR" ]] || DESKTOP_DIR="$HOME/Desktop"
if [[ -d "$DESKTOP_DIR" ]]; then
  say "Añadiendo icono al escritorio…"
  cp "$HOME/.local/share/applications/musicbox.desktop" "$DESKTOP_DIR/musicbox.desktop"
  chmod +x "$DESKTOP_DIR/musicbox.desktop"
  gio set "$DESKTOP_DIR/musicbox.desktop" metadata::trusted true 2>/dev/null || true
fi

cat <<'TXT'

Listo. La app se abrirá sola al iniciar sesión.

  - Ábrela ahora:  doble clic en el icono MusicBox del escritorio
  - Pantalla completa: F11   ·   Salir del kiosco: Esc
  - Atajos: espacio play/pausa · ← → pista anterior/siguiente

Si la Pi no entra sola al escritorio, actívalo con:

  sudo raspi-config
  System Options -> Boot / Auto Login -> Desktop Autologin

En una Pi sin escritorio (Lite), usa el modo servidor: bash scripts/install.sh
(arranca al encender, sin iniciar sesión) y controla desde el móvil.
TXT
