"""Ventana horaria de reproducción y vigilante de cambios de estado."""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta

from .config import Config

log = logging.getLogger(__name__)

SECONDS_PER_DAY = 24 * 3600


def _now_seconds(now: datetime) -> int:
    return now.hour * 3600 + now.minute * 60 + now.second


def in_window(
    now: datetime,
    days: frozenset[int],
    start_seconds: int,
    end_seconds: int,
) -> bool:
    now_s = _now_seconds(now)
    if start_seconds == end_seconds:  # ventana de 24 h
        return now.weekday() in days
    if start_seconds < end_seconds:
        return now.weekday() in days and start_seconds <= now_s < end_seconds
    # cruza la medianoche: la cola pertenece a la ventana del día anterior
    yesterday = (now.weekday() - 1) % 7
    return (now_s >= start_seconds and now.weekday() in days) or (
        now_s < end_seconds and yesterday in days
    )


def seconds_until_end(now: datetime, start_seconds: int, end_seconds: int) -> int:
    """Segundos que faltan para el cierre de la ventana actual (0 si está cerrada)."""
    if start_seconds == end_seconds:
        return SECONDS_PER_DAY
    now_s = _now_seconds(now)
    if start_seconds < end_seconds:
        return max(0, end_seconds - now_s)
    if now_s >= start_seconds:
        return SECONDS_PER_DAY - now_s + end_seconds
    return max(0, end_seconds - now_s)


def phase(now: datetime, cfg: Config) -> tuple[str, int]:
    """Devuelve ("on" | "fading" | "off", segundos hasta el cierre)."""
    start_s = cfg.start_min * 60
    end_s = cfg.end_min * 60
    if not in_window(now, cfg.days, start_s, end_s):
        return "off", _seconds_until_next_open(now, cfg)
    remaining = seconds_until_end(now, start_s, end_s)
    if cfg.fade_seconds > 0 and remaining <= cfg.fade_seconds:
        return "fading", remaining
    return "on", remaining


def _seconds_until_next_open(now: datetime, cfg: Config) -> int:
    """Cuánto falta para la próxima apertura (para mostrarlo en la web)."""
    start_s = cfg.start_min * 60
    for offset in range(0, 8):
        day = (now + timedelta(days=offset)).date()
        candidate = datetime.combine(day, datetime.min.time()) + timedelta(seconds=start_s)
        if day.weekday() in cfg.days and candidate > now:
            return int((candidate - now).total_seconds())
    return 0


class ScheduleWatcher(threading.Thread):
    """Hilo que detecta los cruces de la ventana y avisa al reproductor."""

    def __init__(
        self,
        cfg: Config,
        on_open,
        on_fade,
        on_close,
        on_tick,
        interval: float = 5.0,
    ) -> None:
        super().__init__(name="schedule", daemon=True)
        self.cfg = cfg
        self.on_open = on_open
        self.on_fade = on_fade
        self.on_close = on_close
        self.on_tick = on_tick
        self.interval = interval
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        last = phase(datetime.now(), self.cfg)[0]
        log.info("Vigilante horario activo (estado inicial: %s)", last)
        while not self._stop.wait(self.interval):
            current = phase(datetime.now(), self.cfg)[0]
            if current != last:
                log.info("Cambio de estado horario: %s → %s", last, current)
                try:
                    if current == "on":
                        self.on_open()
                    elif current == "fading":
                        self.on_fade()
                    else:
                        self.on_close()
                except Exception:  # noqa: BLE001 - el hilo no debe morir
                    log.exception("Error aplicando el cambio de horario")
                last = current
            try:
                self.on_tick()
            except Exception:  # noqa: BLE001
                log.exception("Error en el latido del reproductor")
