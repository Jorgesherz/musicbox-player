#!/usr/bin/env python3
"""Ejecutable autónomo: supervisor + aplicación en un solo binario.

Sin ``--child`` actúa de supervisor y se relanza a sí mismo; con ``--child``
arranca la app. Así el .exe de Windows (o el binario de Linux) no depende de
tener Python instalado.
"""

from __future__ import annotations

import sys
from pathlib import Path

from musicbox.supervisor import run_supervisor


def base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def main() -> int:
    extra = [arg for arg in sys.argv[1:] if arg != "--child"]
    if "--child" in sys.argv:
        sys.argv = [sys.argv[0], *extra]
        sys.path.insert(0, str(base_dir()))
        from desktop import main as app_main

        return app_main()

    if getattr(sys, "frozen", False):
        argv = [sys.executable, "--child", *extra]
    else:
        argv = [sys.executable, str(Path(__file__).resolve()), "--child", *extra]
    return run_supervisor(base_dir(), argv)


if __name__ == "__main__":
    raise SystemExit(main())
