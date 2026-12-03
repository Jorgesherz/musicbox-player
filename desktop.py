#!/usr/bin/env python3
"""MusicBox como aplicación de escritorio nativa (ventana Tkinter)."""

from __future__ import annotations

import argparse
import atexit
import logging
import sys
import threading
import tomllib
from pathlib import Path

from musicbox.config import ConfigError, load_config
from musicbox.core import MusicBox
from musicbox.instance import SingleInstance, lock_path
from musicbox.logging_setup import setup_logging
from musicbox.paths import app_base, ensure_config

BASE = app_base(Path(__file__).resolve().parent)


def main() -> int:
    parser = argparse.ArgumentParser(description="MusicBox (aplicación de escritorio)")
    parser.add_argument("--config", help="ruta alternativa a config.toml")
    parser.add_argument("--web", action="store_true", help="servir también la interfaz web")
    parser.add_argument("--fullscreen", action="store_true", help="abrir a pantalla completa")
    args = parser.parse_args()

    config_path = Path(args.config).expanduser() if args.config else ensure_config(BASE)
    try:
        cfg = load_config(config_path, BASE)
    except (ConfigError, tomllib.TOMLDecodeError) as exc:
        print(f"Error de configuración: {exc}", file=sys.stderr)
        return 2

    setup_logging(cfg)
    log = logging.getLogger("musicbox")
    log.info("MusicBox escritorio · música en %s", cfg.music_dir)

    try:
        from musicbox import autostart

        if autostart.is_enabled() != cfg.autostart:
            autostart.set_enabled(cfg.autostart, BASE)
    except Exception:  # noqa: BLE001
        log.warning("No se pudo sincronizar el arranque automático", exc_info=True)
    atexit.register(lambda: log.info("proceso terminado"))

    guard = SingleInstance(lock_path())
    if not guard.acquire(wait=2.0):
        log.warning("Ya hay otra instancia de MusicBox en marcha")
        return 0

    box = MusicBox(cfg)
    try:
        box.start()

        if args.web:
            if not cfg.pin:
                log.error("Interfaz web desactivada: define un PIN en Ajustes")
            else:
                from musicbox.web import serve

                threading.Thread(target=serve, args=(box, cfg), daemon=True).start()

        try:
            from musicbox.ui import run
        except ImportError:
            log.error("Falta Tkinter. En Raspberry Pi OS: sudo apt install python3-tk")
            return 1

        run(box, cfg, fullscreen=args.fullscreen)
        log.info("ventana cerrada")
    finally:
        box.stop()
        guard.release()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
