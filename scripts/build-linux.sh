#!/usr/bin/env bash
# Genera un ejecutable Ãºnico (y opcionalmente un AppImage) para Linux.
#
#   bash scripts/build-linux.sh              -> ./MusicBox
#   bash scripts/build-linux.sh --appimage   -> ./MusicBox + MusicBox-<arch>.AppImage
set -euo pipefail

# PyInstaller ejecuta `ldd` y decodifica su salida como UTF-8; en locales
# Latin-1 (es_ES) falla con UnicodeDecodeError. Forzamos UTF-8.
export LC_ALL=C.UTF-8
# appimagetool es un AppImage: esto evita depender de FUSE.
export APPIMAGE_EXTRACT_AND_RUN=1

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$APP_DIR"
WANT_APPIMAGE=0
[[ "${1:-}" == "--appimage" ]] && WANT_APPIMAGE=1

say() { printf '\033[1;33m==>\033[0m %s\n' "$*"; }

if [[ ! -x ".venv/bin/python" ]]; then
  say "Creando entorno virtualâ€¦"
  python3 -m venv .venv
  .venv/bin/pip install --quiet --upgrade pip
  .venv/bin/pip install --quiet -r requirements.txt
fi

say "Instalando PyInstallerâ€¦"
.venv/bin/pip install --quiet pyinstaller

say "Construyendo MusicBox (un solo archivo)â€¦"
.venv/bin/pyinstaller \
  --noconfirm --onefile --windowed --name MusicBox \
  --icon "$APP_DIR/musicbox.png" --add-data "$APP_DIR/musicbox.png:." \
  --add-data "$APP_DIR/musicbox/templates:musicbox/templates" \
  --distpath "$APP_DIR" --workpath "$APP_DIR/var/build" --specpath "$APP_DIR/var" \
  --exclude-module unittest --exclude-module pydoc \
  desktop.py >/dev/null

chmod +x "$APP_DIR/MusicBox"

chmod +x MusicBox
say "Ejecutable listo: $APP_DIR/MusicBox ($(du -h MusicBox | cut -f1))"

# Acceso directo en el menÃº de aplicaciones.
mkdir -p "$HOME/.local/share/applications"
cat > "$HOME/.local/share/applications/musicbox.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=MusicBox
Comment=Reproductor de mÃºsica programado
Exec=$APP_DIR/MusicBox
Icon=$APP_DIR/musicbox.png
Terminal=false
Categories=Audio;Music;Player;
EOF

if [[ $WANT_APPIMAGE -eq 1 ]]; then
  ARCH="$(uname -m)"
  case "$ARCH" in
    aarch64|arm64) TOOL_ARCH="aarch64" ;;
    x86_64|amd64)  TOOL_ARCH="x86_64"  ;;
    *) echo "Arquitectura no soportada para AppImage: $ARCH" >&2; exit 1 ;;
  esac

  TOOL="$APP_DIR/var/appimagetool-$TOOL_ARCH.AppImage"
  if [[ ! -x "$TOOL" ]]; then
    say "Descargando appimagetool ($TOOL_ARCH)â€¦"
    curl -L --fail -o "$TOOL" \
      "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-$TOOL_ARCH.AppImage"
    chmod +x "$TOOL"
  fi

  APPDIR="$APP_DIR/var/MusicBox.AppDir"
  rm -rf "$APPDIR"
  mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/applications" \
           "$APPDIR/usr/share/icons/hicolor/256x256/apps"
  cp "$APP_DIR/MusicBox" "$APPDIR/usr/bin/MusicBox"
  cp "$APP_DIR/musicbox.png" "$APPDIR/musicbox.png"
  cp "$APP_DIR/musicbox.png" "$APPDIR/usr/share/icons/hicolor/256x256/apps/musicbox.png"

  cat > "$APPDIR/MusicBox.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=MusicBox
Comment=Reproductor de mÃºsica programado
Exec=MusicBox
Icon=musicbox
Terminal=false
Categories=Audio;Music;Player;
EOF
  cp "$APPDIR/MusicBox.desktop" "$APPDIR/usr/share/applications/musicbox.desktop"

  cat > "$APPDIR/AppRun" <<'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
# Los datos del usuario viven fuera del AppImage (que es de solo lectura).
export MUSICBOX_HOME="${MUSICBOX_HOME:-$HOME/.config/musicbox}"
mkdir -p "$MUSICBOX_HOME"
exec "$HERE/usr/bin/MusicBox" "$@"
EOF
  chmod +x "$APPDIR/AppRun"

  OUT="$APP_DIR/MusicBox-$ARCH.AppImage"
  ARCH="$TOOL_ARCH" "$TOOL" --no-appstream "$APPDIR" "$OUT" >/dev/null
  chmod +x "$OUT"
  say "AppImage listo: $OUT"
fi

cat <<'TXT'

Puedes ejecutarlo con doble clic o desde el menÃº de aplicaciones.
Si lo mueves de sitio, mueve tambiÃ©n config.toml y la carpeta de mÃºsica.
TXT
