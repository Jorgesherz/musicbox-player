"""Lógica central: biblioteca + reproductor + horario."""

from __future__ import annotations

import logging
import random
import threading
import time
import unicodedata
from datetime import datetime
from pathlib import Path

from .config import Config
from .library import Library
from .player import Player, PlayerError
from .schedule import ScheduleWatcher, phase
from .screen import Screen

log = logging.getLogger(__name__)

STATUS_CACHE_SECONDS = 0.8


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


class MusicBox:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.library = Library(cfg.music_dir, cfg.cache_file)
        self.player = Player(
            cfg.mpv_endpoint,
            mpv_path=cfg.mpv_path,
            volume=cfg.volume,
            audio_device=cfg.audio_device,
            ao=cfg.ao,
            log_file=cfg.log_file.with_name("mpv.log"),
        )
        self.screen = Screen(cfg.screen_power)
        self._lock = threading.RLock()
        self._scanning = False
        self._should_play = False
        self._queue: list[str] = []
        self._fade_stop = threading.Event()
        self._watcher: ScheduleWatcher | None = None
        self._status_cache: tuple[float, dict | None] = (0.0, None)
        self._needs_rebuild = False
        self._reload_after_scan = False
        self._config_mtime = self._current_config_mtime()

    # ------------------------------------------------------------------ arranque
    def start(self) -> None:
        try:
            self.player.start()
        except PlayerError as exc:
            log.error("No se pudo iniciar mpv: %s", exc)

        self._scan(blocking=False)
        current, _ = phase(datetime.now(), self.cfg)

        if current == "off":
            self._should_play = False
            self._safe(self.player.pause)
            self.screen.off()
        else:
            self._should_play = True
            self.screen.on()
            # Si la biblioteca ya está en caché arranca al momento; si el
            # escaneo sigue en marcha, el latido lo detecta en 5 s.
            self.play(rebuild=self.cfg.restart_daily)

        self._watcher = ScheduleWatcher(
            self.cfg,
            on_open=self._on_window_open,
            on_fade=self._on_window_fade,
            on_close=self._on_window_close,
            on_tick=self._heartbeat,
        )
        self._watcher.start()

    def stop(self) -> None:
        if self._watcher is not None:
            self._watcher.stop()
        self._fade_stop.set()
        self.player.stop()

    # -------------------------------------------------------------- transiciones
    def _on_window_open(self) -> None:
        log.info("Ventana abierta: empezando la sesión")
        self.screen.on()
        self._should_play = True
        self.play(rebuild=self.cfg.restart_daily, fade_in=True)

    def _on_window_fade(self) -> None:
        remaining = phase(datetime.now(), self.cfg)[1]
        seconds = max(1.0, min(float(self.cfg.fade_seconds), float(remaining)))
        log.info("Fundido de salida (%.0fs)", seconds)
        self._fade_to(0, seconds)

    def _on_window_close(self) -> None:
        log.info("Ventana cerrada: pausando")
        self._should_play = False
        self._fade_stop.set()
        self._safe(self.player.pause)
        self._safe(lambda: self.player.set_actual_volume(self.cfg.volume))
        self.screen.off()

    def _heartbeat(self) -> None:
        self._reload_config_if_changed()
        if not self.player.is_running() or self.player.needs_restart():
            log.warning("mpv no está sano; reiniciando")
            try:
                self.player.restart()
            except PlayerError as exc:
                log.error("No se pudo reiniciar mpv: %s", exc)
                return
        if not self._should_play:
            return
        if phase(datetime.now(), self.cfg)[0] == "fading":
            return
        self._safe(self._play_if_needed)

    def _play_if_needed(self) -> None:
        with self._lock:
            if (self.player.get("playlist-count", 0) or 0) == 0:
                if not self._load_library():
                    return
            if self.player.get("idle-active", False) or self.player.get("pause", True):
                self.player.play()

    # ------------------------------------------------------------------ acciones
    def play(self, rebuild: bool = False, fade_in: bool = False) -> bool:
        with self._lock:
            self._fade_stop.set()
            if not self._safe(self.player.start):
                return False
            if rebuild or self._needs_rebuild or (self.player.get("playlist-count", 0) or 0) == 0:
                if not self._load_library():
                    return False
            if fade_in and self.cfg.fade_seconds > 0:
                self._safe(lambda: self.player.set_actual_volume(0))
                self._safe(self.player.play)
                self._fade_to(self.cfg.volume, self.cfg.fade_seconds, start=0)
            else:
                self._safe(lambda: self.player.set_actual_volume(self.cfg.volume))
                self._safe(self.player.play)
            self._should_play = True
            self._invalidate_status()
            return True

    def pause(self) -> None:
        with self._lock:
            self._should_play = False
            self._fade_stop.set()
            self._safe(self.player.pause)
            self._invalidate_status()

    def toggle(self) -> None:
        # mpv informa pause=False cuando está idle, así que hay que mirar ambos.
        if self.player.get("idle-active", False) or self.player.get("pause", True):
            self.play()
        else:
            self.pause()

    def play_index(self, index: int) -> None:
        with self._lock:
            total = len(self._queue)
            if total == 0:
                return
            target = max(0, min(int(index), total - 1))
            self._safe(lambda: self.player.play_index(target))
            self._safe(self.player.play)
            self._should_play = True
            self._invalidate_status()

    def next_track(self) -> None:
        with self._lock:
            if (self.player.get("playlist-count", 0) or 0) == 0:
                self.play(rebuild=True)
                return
            self._safe(self.player.next)
            if self.player.get("idle-active", False) or self.player.get("pause", True):
                self._safe(self.player.play)
            self._should_play = True
            self._invalidate_status()

    def prev_track(self) -> None:
        with self._lock:
            if (self.player.get("playlist-count", 0) or 0) == 0:
                return
            self._safe(self.player.previous)
            if self.player.get("idle-active", False) or self.player.get("pause", True):
                self._safe(self.player.play)
            self._should_play = True
            self._invalidate_status()

    def seek(self, seconds: float) -> None:
        duration = float(self.player.get("duration", 0) or 0)
        target = max(0.0, min(seconds, duration if duration > 0 else seconds))
        self._safe(lambda: self.player.seek(target))
        self._invalidate_status()

    def set_volume(self, value: int) -> None:
        value = max(0, min(100, int(value)))
        self._fade_stop.set()
        self.player.volume = value
        self._safe(lambda: self.player.set_actual_volume(value))
        self._invalidate_status()

    def scan(self, blocking: bool = False) -> None:
        self._scan(blocking=blocking)

    def update_settings(
        self,
        *,
        start: str,
        end: str,
        days: list[int],
        music_dir: Path,
        screen_power: bool,
        restart_daily: bool,
        pin: str = "",
        autostart: bool = True,
    ) -> None:
        """Aplica cambios en caliente desde el diálogo de Ajustes."""
        from dataclasses import replace

        from .config import parse_time

        with self._lock:
            folder_changed = str(music_dir) != str(self.cfg.music_dir)
            self.cfg = replace(
                self.cfg,
                start=start,
                end=end,
                start_min=parse_time(start),
                end_min=parse_time(end),
                days=frozenset(days),
                screen_power=screen_power,
                restart_daily=restart_daily,
                music_dir=music_dir,
                pin=pin,
                autostart=autostart,
            )
            if self._watcher is not None:
                self._watcher.cfg = self.cfg
            self.screen.enabled = self.cfg.screen_power
            self._invalidate_status()

            if folder_changed:
                log.info("Carpeta de música nueva: %s", music_dir)
                self.library = Library(music_dir, self.cfg.cache_file)
                self._queue = []
                self._needs_rebuild = True
                self._reload_after_scan = True
                self._scan(blocking=False)

    def save_settings(self) -> None:
        from .config import dump_config

        path = self.cfg.config_path or (Path(self.cfg.base_dir) / "config.toml")
        path.write_text(dump_config(self.cfg), encoding="utf-8")
        self._config_mtime = self._current_config_mtime()

    # ------------------------------------------------------------------ utilidades
    def _current_config_mtime(self) -> float:
        path = self.cfg.config_path
        if path is None:
            return 0.0
        try:
            return path.stat().st_mtime
        except OSError:
            return 0.0

    def _reload_config_if_changed(self) -> None:
        """Si editas config.toml a mano, se aplica sin reiniciar."""
        path = self.cfg.config_path
        if path is None or not path.exists():
            return
        try:
            mtime = path.stat().st_mtime
        except OSError:
            return
        if mtime == self._config_mtime:
            return
        self._config_mtime = mtime

        from .config import load_config

        try:
            new = load_config(path, self.cfg.base_dir)
        except Exception:  # noqa: BLE001
            log.exception("config.toml no es válido; mantengo la anterior")
            return

        audio_changed = (
            new.audio_device != self.cfg.audio_device
            or new.ao != self.cfg.ao
            or new.mpv_path != self.cfg.mpv_path
        )
        folder_changed = new.music_dir != self.cfg.music_dir

        self.cfg = new
        if self._watcher is not None:
            self._watcher.cfg = new
        self.screen.enabled = new.screen_power
        self.player.volume = new.volume
        self._safe(lambda: self.player.set_actual_volume(new.volume))
        self._invalidate_status()

        if folder_changed:
            self.library = Library(new.music_dir, new.cache_file)
            self._queue = []
            self._needs_rebuild = True
            self._reload_after_scan = True
            self._scan(blocking=False)

        if audio_changed:
            log.info("Ajustes de audio cambiados; reinicio mpv")
            self._safe(self.player.restart)

        log.info("config.toml recargado en caliente")

    def search(self, query: str, limit: int = 80) -> list[dict]:
        needle = _normalize(query.strip())
        if not needle:
            return []

        matches: list[tuple[int, object]] = []
        for track in self.library.tracks:
            haystack = _normalize(f"{track.title} {track.artist} {track.album}")
            if needle in haystack:
                priority = 0 if _normalize(track.title).startswith(needle) else 1
                matches.append((priority, track))

        matches.sort(key=lambda item: (item[0], item[1].title.lower()))
        return [
            {
                "path": track.path,
                "title": track.title,
                "artist": track.artist,
                "album": track.album,
            }
            for _priority, track in matches[:limit]
        ]

    def play_track(self, path: str) -> bool:
        """Reproduce un archivo concreto (resultado del buscador)."""
        with self._lock:
            if not self._safe(self.player.start):
                return False
            if not self._safe(lambda: self.player.append_and_play(path)):
                return False
            if path not in self._queue:
                self._queue.append(path)
            self._should_play = True
            self._invalidate_status()
            return True

    def _invalidate_status(self) -> None:
        self._status_cache = (0.0, None)

    # ------------------------------------------------------------------ interno
    def _safe(self, func) -> bool:
        try:
            func()
            return True
        except PlayerError as exc:
            log.warning("Operación con mpv fallida: %s", exc)
            return False

    def _load_library(self) -> bool:
        tracks = self.library.tracks
        if not tracks:
            log.debug("Biblioteca todavía vacía (%s)", self.cfg.music_dir)
            return False
        paths = [t.path for t in tracks]
        if self.cfg.shuffle:
            random.shuffle(paths)
        try:
            self.player.set_queue(paths)
        except PlayerError as exc:
            log.warning("No se pudo cargar la cola: %s", exc)
            return False
        self._queue = paths
        self._needs_rebuild = False
        log.info("Cola cargada: %d pistas", len(paths))
        return True

    def _fade_to(self, target: int, seconds: float, start: float | None = None) -> None:
        self._fade_stop.set()
        stop = threading.Event()
        self._fade_stop = stop
        if seconds <= 0:
            self._safe(lambda: self.player.set_actual_volume(target))
            return

        current = start
        if current is None:
            current = float(self.player.get("volume", target) or target)

        def worker() -> None:
            steps = max(1, int(seconds / 0.25))
            for step in range(1, steps + 1):
                if stop.is_set():
                    return
                value = current + (target - current) * (step / steps)
                try:
                    self.player.set_actual_volume(round(value))
                except PlayerError:
                    return
                stop.wait(0.25)

        threading.Thread(target=worker, name="fade", daemon=True).start()

    def _scan(self, blocking: bool = False) -> None:
        if self._scanning:
            return

        def run() -> None:
            self._scanning = True
            try:
                self.library.refresh()
            except Exception:  # noqa: BLE001
                log.exception("Error escaneando la biblioteca")
            finally:
                self._scanning = False
            if self._reload_after_scan:
                self._reload_after_scan = False
                if self._should_play:
                    self.play(rebuild=True)

        if blocking:
            run()
        else:
            threading.Thread(target=run, name="scan", daemon=True).start()

    # -------------------------------------------------------------------- estado
    def status(self) -> dict:
        """Instantánea compartida (0,8 s) para no interrogar a mpv en cada petición."""
        now = time.monotonic()
        expires, cached = self._status_cache
        if cached is not None and now < expires:
            return cached
        data = self._build_status()
        self._status_cache = (now + STATUS_CACHE_SECONDS, data)
        return data

    def _build_status(self) -> dict:
        now = datetime.now()
        current, remaining = phase(now, self.cfg)
        p = self.player

        alive = p.is_running()
        idle = True
        paused = True
        path = ""
        position = 0.0
        index = 0
        count = 0

        if alive:
            # Si la primera consulta falla, el enlace está caído: no perdemos
            # 6 timeouts seguidos y respondemos rápido.
            probe = p.get("idle-active", None, timeout=0.7)
            if probe is None:
                alive = False
            else:
                idle = bool(probe)
                path = p.get("path", "", timeout=0.7) or ""
                paused = bool(p.get("pause", True, timeout=0.7))
                position = float(p.get("time-pos", 0, timeout=0.7) or 0)
                index = int(p.get("playlist-playing-pos", 0, timeout=0.7) or 0)
                count = int(p.get("playlist-count", 0, timeout=0.7) or 0)

        track = self.library.by_path.get(path) if path else None
        duration = 0.0
        if track is not None:
            title, artist, album = track.title, track.artist, track.album
            duration = track.duration
        else:
            title = (p.get("media-title", "", timeout=0.7) or "") if alive else ""
            artist = album = ""
        if duration <= 0 and alive:
            duration = float(p.get("duration", 0, timeout=0.7) or 0)

        return {
            "server_time": now.isoformat(timespec="seconds"),
            "schedule": {
                "start": self.cfg.start,
                "end": self.cfg.end,
                "days": sorted(self.cfg.days),
                "phase": current,
                "seconds_to_end": remaining,
            },
            "player": {
                "alive": alive,
                "idle": idle,
                "paused": paused,
                "playing": alive and not idle and not paused,
                "position": round(position, 2),
                "duration": round(duration, 2),
                "title": title,
                "artist": artist,
                "album": album,
                "path": path,
                "volume": self.player.volume,
                "index": index,
                "count": count,
            },
            "library": {
                "tracks": len(self.library.tracks),
                "scanning": self._scanning,
                "music_dir": str(self.cfg.music_dir),
                "scanned_at": (
                    self.library.scanned_at.isoformat(timespec="seconds")
                    if self.library.scanned_at
                    else None
                ),
            },
        }

    def queue(self, limit: int = 30) -> dict:
        """Siguiente música usando la cola en memoria (sin interrogar a mpv)."""
        paths = self._queue
        total = len(paths)
        if total == 0:
            return {"items": [], "count": 0}

        position = int(self.player.get("playlist-playing-pos", 0) or 0)
        start = max(0, min(position, total - 1))
        items = []
        for step in range(1, min(limit, total - 1) + 1):
            path = paths[(start + step) % total]
            track = self.library.by_path.get(path)
            if track is not None:
                items.append({"title": track.title, "artist": track.artist})
            else:
                items.append({"title": path.rsplit("/", 1)[-1].rsplit("\\", 1)[-1], "artist": ""})
        return {"items": items, "count": total}
