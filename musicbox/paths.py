"""Resolución de la carpeta de datos según el modo de ejecución."""

from __future__ import annotations

import os
import sys
from pathlib import Path

DEFAULT_CONFIG = """\
# Configuración de MusicBox (generada automáticamente).

[schedule]
start = "08:30"
end = "22:00"
days = [0, 1, 2, 3, 4, 5, 6]
restart_daily = true

[player]
volume = 65
fade_seconds = 20
shuffle = true

[audio]
audio_device = ""

[screen]
power = false

[server]
host = "0.0.0.0"
port = 8080

[paths]
music_dir = "{music}"
mpv_pipe = "musicbox-mpv"
mpv_path = ""

[log]
level = "INFO"
"""


def app_base(default: Path) -> Path:
    """MUSICBOX_HOME > carpeta del ejecutable (frozen) > carpeta del código."""
    env = os.environ.get("MUSICBOX_HOME")
    if env:
        base = Path(env).expanduser()
    elif getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
    else:
        base = default
    try:
        base.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return base


def default_music_dir() -> Path:
    home = Path.home()
    for name in ("Música", "Music"):
        candidate = home / name
        if candidate.exists():
            return candidate
    return home / "Music"


def ensure_config(base: Path) -> Path:
    """Devuelve config.toml, creándolo la primera vez."""
    path = base / "config.toml"
    if path.exists():
        return path

    example = base / "config.example.toml"
    try:
        if example.exists():
            path.write_text(example.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            music = default_music_dir().as_posix()
            path.write_text(DEFAULT_CONFIG.format(music=music), encoding="utf-8")
    except OSError:
        pass
    return path
