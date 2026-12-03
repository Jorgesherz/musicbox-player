"""Bandeja del sistema y teclas multimedia (opcionales, con degradación limpia)."""

from __future__ import annotations

import logging
import sys
import threading
from pathlib import Path

log = logging.getLogger(__name__)


def _icon_file(base: Path) -> Path | None:
    candidates = [base / "musicbox.png"]
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        candidates.append(Path(bundle) / "musicbox.png")
    candidates.append(Path(__file__).resolve().parent.parent / "musicbox.png")
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def start_tray(base: Path, box, on_show, on_quit):
    try:
        import pystray
        from PIL import Image
    except Exception:  # noqa: BLE001
        log.info("Bandeja no disponible (falta pystray o Pillow)")
        return None

    icon_file = _icon_file(base)
    if icon_file is None:
        log.info("Bandeja no disponible: no encuentro musicbox.png")
        return None
    try:
        image = Image.open(icon_file)
    except Exception:  # noqa: BLE001
        log.info("Bandeja no disponible: icono ilegible", exc_info=True)
        return None

    def call(action):
        def handler(_icon=None, _item=None):
            try:
                action()
            except Exception:  # noqa: BLE001
                log.debug("Error en la bandeja", exc_info=True)

        return handler

    try:
        menu = pystray.Menu(
            pystray.MenuItem("Mostrar MusicBox", call(on_show), default=True),
            pystray.MenuItem("Reproducir / pausar", call(box.toggle)),
            pystray.MenuItem("Siguiente", call(box.next_track)),
            pystray.MenuItem("Anterior", call(box.prev_track)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Salir", call(on_quit)),
        )
        icon = pystray.Icon("MusicBox", image, "MusicBox", menu)
    except Exception:  # noqa: BLE001
        log.info("Bandeja no disponible", exc_info=True)
        return None

    threading.Thread(target=icon.run, name="tray", daemon=True).start()
    log.info("Bandeja del sistema activa")
    return icon


def start_media_keys(box):
    """Teclas multimedia globales (Windows; en Wayland puede no estar disponible)."""
    try:
        from pynput import keyboard
    except Exception:  # noqa: BLE001
        log.info("Teclas multimedia no disponibles (falta pynput)")
        return None

    def on_press(key) -> None:
        try:
            if key == keyboard.Key.media_play_pause:
                box.toggle()
            elif key == keyboard.Key.media_next:
                box.next_track()
            elif key == keyboard.Key.media_previous:
                box.prev_track()
        except Exception:  # noqa: BLE001
            log.debug("Error atendiendo tecla multimedia", exc_info=True)

    try:
        listener = keyboard.Listener(on_press=on_press)
        listener.daemon = True
        listener.start()
    except Exception:  # noqa: BLE001
        log.info("Teclas multimedia no disponibles", exc_info=True)
        return None

    log.info("Teclas multimedia activas")
    return listener
