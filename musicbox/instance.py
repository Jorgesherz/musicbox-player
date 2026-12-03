"""Bloqueo de instancia única (fichero bloqueado por el sistema operativo).

El bloqueo se libera solo cuando el proceso termina, así que no quedan
"cerrojos fantasma" tras un cierre inesperado.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

if os.name == "nt":  # pragma: no cover - plataforma específica
    import msvcrt
else:  # pragma: no cover
    import fcntl


def lock_path() -> Path:
    """Bloqueo global del usuario: dos copias de la app no pueden coincidir."""
    if os.name == "nt":
        root = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    else:
        root = Path(os.environ.get("XDG_RUNTIME_DIR") or (Path.home() / ".cache"))
    return root / "musicbox.lock"


class SingleInstance:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._fh = None

    def acquire(self, wait: float = 0.0) -> bool:
        """Intenta tomar el bloqueo; con ``wait`` reintenta durante N segundos."""
        deadline = time.monotonic() + max(0.0, wait)
        while True:
            if self._try_lock():
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.1)

    def _try_lock(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = open(self.path, "a+b")
        try:
            if os.name == "nt":
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            return False
        self._fh = handle
        try:
            handle.seek(0)
            handle.truncate()
            handle.write(str(os.getpid()).encode("ascii"))
            handle.flush()
        except OSError:
            pass
        return True

    def release(self) -> None:
        if self._fh is None:
            return
        try:
            if os.name == "nt":
                self._fh.seek(0)
                msvcrt.locking(self._fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        try:
            self._fh.close()
        except OSError:
            pass
        self._fh = None
