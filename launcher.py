"""Lanzador para la instalación con entorno virtual (desarrollo / scripts)."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from musicbox.supervisor import notify, run_supervisor


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


BASE = app_dir()


def python_for_app() -> str | None:
    candidates = [
        BASE / ".venv" / "Scripts" / "pythonw.exe",
        BASE / ".venv" / "Scripts" / "python.exe",
    ]
    if not getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable))
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return shutil.which("pythonw") or shutil.which("python")


def main() -> int:
    interpreter = python_for_app()
    if interpreter is None:
        notify("No encuentro Python. Vuelve a ejecutar scripts\\install.ps1.")
        return 1

    script = BASE / "desktop.py"
    if not script.exists():
        notify(f"No encuentro {script}")
        return 1

    return run_supervisor(BASE, [interpreter, str(script), *sys.argv[1:]])


if __name__ == "__main__":
    raise SystemExit(main())
