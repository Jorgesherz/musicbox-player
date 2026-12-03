#!/usr/bin/env python3
"""MusicBox en modo servidor (interfaz web, kiosco o control desde el móvil)."""

from __future__ import annotations

import logging
import signal
import sys
import tomllib
from pathlib import Path

from musicbox.config import ConfigError, load_config
from musicbox.core import MusicBox
from musicbox.instance import SingleInstance, lock_path
from musicbox.logging_setup import setup_logging
from musicbox.paths import app_base, ensure_config
from musicbox.web import serve

BASE = app_base(Path(__file__).resolve().parent)


def main() -> int:
    config_path = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else ensure_config(BASE)
    if not config_path.exists():
        config_path = ensure_config(BASE)

    try:
        cfg = load_config(config_path, BASE)
    except (ConfigError, tomllib.TOMLDecodeError) as exc:
        print(f"Error de configuración: {exc}", file=sys.stderr)
        return 2

    setup_logging(cfg)
    log = logging.getLogger("musicbox")
    log.info("MusicBox servidor · música en %s", cfg.music_dir)
    log.info("Horario: %s - %s (días %s)", cfg.start, cfg.end, sorted(cfg.days))

    if not cfg.pin:
        log.error(
            "Modo web desactivado: define un PIN en [server] pin (mínimo 4 caracteres)."
        )
        return 0

    guard = SingleInstance(lock_path())
    if not guard.acquire(wait=1.0):
        log.warning("Ya hay otra instancia de MusicBox en marcha")
        return 0

    box = MusicBox(cfg)
    try:
        box.start()

        def shutdown(*_args) -> None:
            log.info("Apagando MusicBox…")
            raise KeyboardInterrupt

        for name in ("SIGTERM", "SIGINT", "SIGBREAK"):
            sig = getattr(signal, name, None)
            if sig is not None:
                try:
                    signal.signal(sig, shutdown)
                except (OSError, ValueError):
                    pass

        serve(box, cfg)
    except KeyboardInterrupt:
        pass
    finally:
        box.stop()
        guard.release()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
