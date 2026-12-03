"""Lectura y validación de ``config.toml``."""

from __future__ import annotations

import json
import logging
import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

DAY_NAMES = {
    "lun": 0, "lunes": 0, "mon": 0, "monday": 0,
    "mar": 1, "martes": 1, "tue": 1, "tuesday": 1,
    "mie": 2, "mié": 2, "miercoles": 2, "miércoles": 2, "wed": 2, "wednesday": 2,
    "jue": 3, "jueves": 3, "thu": 3, "thursday": 3,
    "vie": 4, "viernes": 4, "fri": 4, "friday": 4,
    "sab": 5, "sáb": 5, "sabado": 5, "sábado": 5, "sat": 5, "saturday": 5,
    "dom": 6, "domingo": 6, "sun": 6, "sunday": 6,
}


class ConfigError(ValueError):
    """La configuración no es válida."""


def parse_time(value: str) -> int:
    """Convierte ``"08:30"`` en 510 (minutos desde medianoche)."""
    try:
        hh, mm = str(value).strip().split(":")
        hour, minute = int(hh), int(mm)
    except (AttributeError, ValueError) as exc:
        raise ConfigError(f"hora inválida {value!r}: usa el formato HH:MM") from exc
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ConfigError(f"hora fuera de rango: {value!r}")
    return hour * 60 + minute


def parse_days(value: object) -> frozenset[int]:
    """Acepta ``[0, 1, ...]`` o ``["lun", "mar", ...]``. 0 = lunes."""
    if value is None:
        return frozenset(range(7))
    if isinstance(value, (int, str)):
        value = [value]
    days: set[int] = set()
    for item in value:  # type: ignore[union-attr]
        if isinstance(item, int):
            if not 0 <= item <= 6:
                raise ConfigError(f"día fuera de rango: {item} (0=lunes … 6=domingo)")
            days.add(item)
            continue
        key = str(item).strip().lower()
        if key not in DAY_NAMES:
            raise ConfigError(f"día desconocido: {item!r}")
        days.add(DAY_NAMES[key])
    if not days:
        raise ConfigError("'days' no puede estar vacío")
    return frozenset(days)


def _path(base: Path, value: object, default: str) -> Path:
    raw = Path(str(value or default)).expanduser()
    return raw if raw.is_absolute() else (base / raw).resolve()


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


@dataclass(frozen=True)
class Config:
    base_dir: Path
    music_dir: Path
    cache_file: Path
    log_file: Path
    start: str
    end: str
    start_min: int
    end_min: int
    days: frozenset[int]
    restart_daily: bool
    volume: int
    fade_seconds: int
    shuffle: bool
    host: str
    port: int
    pin: str
    mpv_endpoint: str
    mpv_path: str | None
    audio_device: str | None
    ao: str | None
    screen_power: bool
    autostart: bool
    log_level: str
    config_path: Path | None = None


def load_config(path: Path | None, base_dir: Path) -> Config:
    """Carga ``path`` (si existe) aplicando valores por defecto sensatos."""
    raw: dict = {}
    if path is not None and path.exists():
        # utf-8-sig: tolera el BOM que añaden algunos editores de Windows.
        raw = tomllib.loads(path.read_bytes().decode("utf-8-sig"))

    schedule = raw.get("schedule", {})
    player = raw.get("player", {})
    audio = raw.get("audio", {})
    server = raw.get("server", {})
    paths = raw.get("paths", {})
    screen_cfg = raw.get("screen", {})
    desktop_cfg = raw.get("desktop", {})
    log_cfg = raw.get("log", {})

    start = str(schedule.get("start", "08:30"))
    end = str(schedule.get("end", "22:00"))
    start_min = parse_time(start)
    end_min = parse_time(end)

    volume = _clamp(int(player.get("volume", 65)), 0, 100)
    fade = _clamp(int(player.get("fade_seconds", 20)), 0, 300)
    port = _clamp(int(server.get("port", 8080)), 1, 65535)

    audio_device = str(audio.get("audio_device", "") or "").strip() or None
    ao = str(audio.get("ao", "") or "").strip() or None

    base = base_dir.resolve()

    if os.name == "nt":
        pipe_name = str(paths.get("mpv_pipe", "musicbox-mpv")).strip() or "musicbox-mpv"
        mpv_endpoint = rf"\\.\pipe\{pipe_name}"
    else:
        mpv_endpoint = str(_path(base, paths.get("mpv_socket"), "var/mpv.sock"))
    return Config(
        base_dir=base,
        music_dir=_path(base, paths.get("music_dir"), "music"),
        cache_file=_path(base, paths.get("cache_file"), "var/library.json"),
        log_file=_path(base, paths.get("log_file"), "var/musicbox.log"),
        start=start,
        end=end,
        start_min=start_min,
        end_min=end_min,
        days=parse_days(schedule.get("days")),
        restart_daily=bool(schedule.get("restart_daily", True)),
        volume=volume,
        fade_seconds=fade,
        shuffle=bool(player.get("shuffle", True)),
        host=str(server.get("host", "0.0.0.0")),
        port=port,
        pin=str(server.get("pin", "") or "").strip(),
        mpv_endpoint=mpv_endpoint,
        mpv_path=str(paths.get("mpv_path", "") or "").strip() or None,
        audio_device=audio_device,
        ao=ao,
        screen_power=bool(screen_cfg.get("power", False)),
        autostart=bool(desktop_cfg.get("autostart", True)),
        log_level=str(log_cfg.get("level", "INFO")).upper(),
        config_path=(
            path.resolve() if path is not None else (base / "config.toml")
        ),
    )


def dump_config(cfg: Config) -> str:
    """Serializa la configuración a TOML (la reescribe el diálogo de Ajustes)."""

    def q(value: str) -> str:
        return json.dumps(value, ensure_ascii=False)

    days = ", ".join(str(day) for day in sorted(cfg.days))
    if os.name == "nt":
        pipe = cfg.mpv_endpoint.rsplit("\\", 1)[-1]
        socket = "var/mpv.sock"
    else:
        pipe = "musicbox-mpv"
        socket = cfg.mpv_endpoint

    return (
        "# Configuración de MusicBox.\n"
        "# Puedes editarla a mano; la app también la reescribe desde Ajustes.\n\n"
        "[schedule]\n"
        f"start = {q(cfg.start)}\n"
        f"end = {q(cfg.end)}\n"
        f"days = [{days}]\n"
        f"restart_daily = {str(cfg.restart_daily).lower()}\n\n"
        "[player]\n"
        f"volume = {cfg.volume}\n"
        f"fade_seconds = {cfg.fade_seconds}\n"
        f"shuffle = {str(cfg.shuffle).lower()}\n\n"
        "[audio]\n"
        f"audio_device = {q(cfg.audio_device or '')}\n"
        f"ao = {q(cfg.ao or '')}\n\n"
        "[screen]\n"
        f"power = {str(cfg.screen_power).lower()}\n\n"
        "[desktop]\n"
        f"autostart = {str(cfg.autostart).lower()}\n\n"
        "[server]\n"
        f"host = {q(cfg.host)}\n"
        f"port = {cfg.port}\n"
        f"pin = {q(cfg.pin)}\n\n"
        "[paths]\n"
        f"music_dir = {q(cfg.music_dir.as_posix())}\n"
        f"cache_file = {q(cfg.cache_file.as_posix())}\n"
        f"log_file = {q(cfg.log_file.as_posix())}\n"
        f"mpv_socket = {q(socket)}\n"
        f"mpv_pipe = {q(pipe)}\n"
        f"mpv_path = {q(cfg.mpv_path or '')}\n\n"
        "[log]\n"
        f"level = {q(cfg.log_level)}\n"
    )
