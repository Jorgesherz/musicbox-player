#!/usr/bin/env bash
# Instalador de MusicBox para Raspberry Pi OS (Debian/Bookworm).
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SERVICE_NAME="musicbox"

say()  { printf '\033[1;33m==>\033[0m %s\n' "$*"; }
die()  { printf '\033[1;31mERROR:\033[0m %s\n' "$*" >&2; exit 1; }

[[ $EUID -ne 0 ]] || die "Ejecútalo como usuario normal, no con sudo (pedirá sudo cuando haga falta)."
command -v apt-get >/dev/null || die "Este instalador es para Raspberry Pi OS / Debian."
command -v python3 >/dev/null || die "No encuentro python3."

say "Instalando paquetes del sistema (mpv, venv)…"
sudo apt-get update -qq
sudo apt-get install -y --no-install-recommends mpv python3-venv python3-pip

say "Creando entorno virtual en $APP_DIR/.venv"
python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install --quiet --upgrade pip
"$APP_DIR/.venv/bin/pip" install --quiet -r "$APP_DIR/requirements.txt"

mkdir -p "$APP_DIR/music" "$APP_DIR/var"
if [[ ! -f "$APP_DIR/config.toml" && -f "$APP_DIR/config.example.toml" ]]; then
  cp "$APP_DIR/config.example.toml" "$APP_DIR/config.toml"
  say "Creado config.toml a partir del ejemplo."
fi

say "Instalando el servicio de usuario de systemd…"
mkdir -p "$HOME/.config/systemd/user"
sed "s|@APP_DIR@|$APP_DIR|g" \
  "$APP_DIR/scripts/musicbox.service.in" \
  > "$HOME/.config/systemd/user/${SERVICE_NAME}.service"

# Arrancar aunque no haya sesión gráfica abierta.
if command -v loginctl >/dev/null; then
  sudo loginctl enable-linger "$USER" || true
fi

systemctl --user daemon-reload
systemctl --user enable --now "${SERVICE_NAME}.service"

sleep 2
if systemctl --user is-active --quiet "${SERVICE_NAME}.service"; then
  IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
  say "Listo. Abre http://${IP:-localhost}:8080 desde el móvil."
  say "Logs: journalctl --user -u ${SERVICE_NAME} -f"
else
  echo
  systemctl --user status "${SERVICE_NAME}.service" --no-pager || true
  die "El servicio no arrancó. Revisa: journalctl --user -u ${SERVICE_NAME} -n 50"
fi
