"""Encendido y apagado del monitor de la Raspberry según el horario."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess

log = logging.getLogger(__name__)


class Screen:
    """Apaga/enciende la salida de vídeo. Silencioso si no hay método disponible."""

    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled
        self._vcgencmd = shutil.which("vcgencmd")
        self._xset = shutil.which("xset")
        self._state: bool | None = None
        self._warned = False

    def _run(self, *args: str) -> bool:
        if not self.enabled:
            return False
        try:
            result = subprocess.run(
                list(args),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
                check=False,
            )
            return result.returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False

    def on(self) -> None:
        if not self.enabled or self._state is True:
            return
        ok = False
        if self._vcgencmd:
            ok = self._run(self._vcgencmd, "display_power", "1")
        if not ok and self._xset and os.environ.get("DISPLAY"):
            ok = self._run(self._xset, "dpms", "force", "on")
        self._state = True
        log.info("Monitor encendido" if ok else "Monitor: no hay método de control disponible")

    def off(self) -> None:
        if not self.enabled or self._state is False:
            return
        ok = False
        if self._vcgencmd:
            ok = self._run(self._vcgencmd, "display_power", "0")
        if not ok and self._xset and os.environ.get("DISPLAY"):
            ok = self._run(self._xset, "dpms", "force", "off")
        self._state = False
        if not ok and not self._warned:
            self._warned = True
            log.info("No se pudo controlar el monitor (¿vcgencmd instalado?)")
