"""Supervisor: una sola instancia, relanzado ante fallos y sin duplicar audio."""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import time
from pathlib import Path

from .instance import SingleInstance, lock_path

TITLE = "MusicBox"


def log_event(base: Path, message: str) -> None:
    try:
        (base / "var").mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with (base / "var" / "launcher.log").open("a", encoding="utf-8") as fh:
            fh.write(f"{stamp}  {message}\n")
    except OSError:
        pass


def focus_window(title: str = TITLE) -> bool:
    if os.name != "nt":
        return False
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW(None, title)
        if not hwnd:
            return False
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
        return True
    except Exception:  # noqa: BLE001
        return False


def notify(text: str) -> None:
    if os.name == "nt":
        try:
            ctypes.windll.user32.MessageBoxW(None, text, TITLE, 0x40)
            return
        except Exception:  # noqa: BLE001
            pass
    print(text)


def run_supervisor(base: Path, argv: list[str], attempts: int = 5) -> int:
    guard = SingleInstance(lock_path())
    if not guard.acquire():
        if not focus_window():
            notify("MusicBox ya está abierto.")
        return 0
    guard.release()  # el hijo toma el relevo

    try:
        errlog = (base / "var" / "server.err").open("ab")
    except OSError:
        errlog = subprocess.DEVNULL

    failures = 0
    while True:
        try:
            process = subprocess.Popen(
                argv,
                cwd=str(base),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=errlog,
                close_fds=True,
            )
            log_event(base, f"app arrancada (pid {process.pid})")
        except OSError as exc:
            log_event(base, f"no se pudo arrancar: {exc}")
            notify(f"No se pudo arrancar MusicBox:\n{exc}")
            return 1

        code = process.wait()
        if code == 0:
            log_event(base, "cierre normal de la app")
            return 0

        failures += 1
        if failures >= attempts:
            log_event(base, f"la app falló {failures} veces seguidas; dejo de reintentar")
            notify(
                "MusicBox se ha cerrado varias veces seguidas.\n"
                "Revisa var\\server.err para ver el motivo."
            )
            return 1

        delay = min(30, 3 * failures)
        log_event(base, f"la app terminó con código {code}; reintento en {delay}s")
        time.sleep(delay)
