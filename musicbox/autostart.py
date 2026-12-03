"""Activar o desactivar el arranque automático al iniciar sesión."""

from __future__ import annotations

import logging
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

log = logging.getLogger(__name__)


def _windows_link() -> Path | None:
    if os.name != "nt":
        return None
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return None
    return (
        Path(appdata)
        / "Microsoft"
        / "Windows"
        / "Start Menu"
        / "Programs"
        / "Startup"
        / "MusicBox.lnk"
    )


def _linux_entry() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config")
    return Path(base) / "autostart" / "musicbox.desktop"


def is_enabled() -> bool:
    if os.name == "nt":
        link = _windows_link()
        return bool(link and link.exists())
    return _linux_entry().exists()


def _ps_quote(value: object) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def _windows_target(base: Path) -> tuple[str, str]:
    exe = base / "MusicBox.exe"
    if exe.exists():
        return str(exe), ""
    pythonw = base / ".venv" / "Scripts" / "pythonw.exe"
    return str(pythonw), str(base / "desktop.py")


def _set_windows(enabled: bool, base: Path) -> bool:
    link = _windows_link()
    if link is None:
        return False
    if not enabled:
        try:
            link.unlink()
        except FileNotFoundError:
            pass
        return True

    target, argument = _windows_target(base)
    icon = base / "musicbox.ico"
    icon_path = str(icon if icon.exists() else Path(target))
    link.parent.mkdir(parents=True, exist_ok=True)

    script = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$s = $ws.CreateShortcut({_ps_quote(link)}); "
        f"$s.TargetPath = {_ps_quote(target)}; "
        f"$s.WorkingDirectory = {_ps_quote(base)}; "
        f"$s.IconLocation = {_ps_quote(icon_path + ',0')}; "
        f"$s.Description = 'MusicBox - reproductor de musica programado'; "
        + (f"$s.Arguments = {_ps_quote(argument)}; " if argument else "")
        + "$s.Save()"
    )
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            check=True,
            capture_output=True,
            creationflags=flags,
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("No se pudo crear el acceso de inicio: %s", exc)
        return False
    return link.exists()


def _linux_exec(base: Path) -> str:
    # Dentro de un AppImage, sys.executable es la ruta temporal del montaje;
    # el AppImage real está en la variable APPIMAGE.
    appimage = os.environ.get("APPIMAGE")
    if appimage:
        return shlex.quote(appimage)
    if getattr(sys, "frozen", False):
        return shlex.quote(sys.executable)
    binary = base / "MusicBox"
    if binary.exists():
        return shlex.quote(str(binary))
    return (
        f"{shlex.quote(str(base / '.venv' / 'bin' / 'python'))} "
        f"{shlex.quote(str(base / 'desktop.py'))}"
    )


def _linux_icon(base: Path) -> Path:
    """Copia el icono a una ruta estable (fuera del montaje del AppImage)."""
    icon = base / "musicbox.png"
    if icon.exists():
        return icon
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        try:
            shutil.copyfile(Path(bundle) / "musicbox.png", icon)
        except OSError:
            pass
    return icon


def _set_linux(enabled: bool, base: Path) -> bool:
    entry = _linux_entry()
    if not enabled:
        try:
            entry.unlink()
        except FileNotFoundError:
            pass
        return True

    entry.parent.mkdir(parents=True, exist_ok=True)
    icon = _linux_icon(base)
    content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=MusicBox\n"
        "Comment=Reproductor de música programado\n"
        f"Exec={_linux_exec(base)}\n"
        f"Path={base}\n"
        f"Icon={icon}\n"
        "Terminal=false\n"
        "X-GNOME-Autostart-enabled=true\n"
        "X-GNOME-Autostart-Delay=3\n"
    )
    try:
        entry.write_text(content, encoding="utf-8")
    except OSError as exc:
        log.warning("No se pudo escribir el autostart: %s", exc)
        return False
    return True


def set_enabled(enabled: bool, base: Path) -> bool:
    try:
        if os.name == "nt":
            return _set_windows(enabled, base)
        return _set_linux(enabled, base)
    except Exception:  # noqa: BLE001
        log.exception("Fallo gestionando el arranque automático")
        return False
