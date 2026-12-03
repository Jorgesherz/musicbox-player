"""Configuración de logs compartida por la app de escritorio y el servidor web."""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler


def setup_logging(cfg) -> None:
    # Evita UnicodeEncodeError con acentos en consolas antiguas.
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                pass

    fmt = logging.Formatter("%(asctime)s  %(levelname)-7s %(name)s: %(message)s")
    root = logging.getLogger()
    try:
        root.setLevel(cfg.log_level)
    except ValueError:
        root.setLevel(logging.INFO)

    cfg.log_file.parent.mkdir(parents=True, exist_ok=True)
    file_handler = RotatingFileHandler(
        cfg.log_file, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(fmt)
    root.addHandler(file_handler)

    if sys.stderr is not None:
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(fmt)
        root.addHandler(stream_handler)
