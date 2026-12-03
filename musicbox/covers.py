"""Extracción y caché de carátulas embebidas (con Pillow)."""

from __future__ import annotations

import hashlib
import io
import logging
import threading
from pathlib import Path

log = logging.getLogger(__name__)

_lock = threading.Lock()
_calls = 0


def _art_bytes(track: Path) -> bytes | None:
    try:
        from mutagen import File as MutagenFile

        audio = MutagenFile(str(track))
    except Exception:  # noqa: BLE001
        return None
    if audio is None:
        return None

    pictures = getattr(audio, "pictures", None)
    if pictures:
        try:
            return pictures[0].data
        except (AttributeError, IndexError):
            pass

    tags = getattr(audio, "tags", None)
    if tags is None:
        return None

    for key in tags.keys():
        if str(key).startswith("APIC"):
            try:
                return tags[key].data
            except (AttributeError, KeyError):
                return None

    if "covr" in tags:  # M4A
        try:
            return bytes(tags["covr"][0])
        except (IndexError, TypeError, ValueError):
            return None
    return None


def cover_path(track: Path, cache_dir: Path, size: int = 150) -> Path | None:
    """Devuelve un PNG cacheado con la carátula, o None si no tiene."""
    global _calls
    try:
        stat = track.stat()
    except OSError:
        return None

    key = hashlib.sha1(
        f"{track}|{stat.st_mtime_ns}|{stat.st_size}|{size}".encode()
    ).hexdigest()[:20]
    target = cache_dir / f"{key}.png"
    if target.exists():
        return target

    data = _art_bytes(track)
    if not data:
        return None

    try:
        from PIL import Image

        image = Image.open(io.BytesIO(data))
        image.thumbnail((size, size))
        image = image.convert("RGB")
        cache_dir.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        image.save(tmp, "PNG", optimize=True)
        tmp.replace(target)
    except Exception:  # noqa: BLE001
        log.debug("No se pudo preparar la carátula de %s", track, exc_info=True)
        return None

    with _lock:
        _calls += 1
        cleanup = _calls % 100 == 0
    if cleanup:
        prune(cache_dir)
    return target


def prune(cache_dir: Path, keep: int = 400) -> None:
    """Limita la caché para no crecer sin control (borra las más antiguas)."""
    try:
        files = sorted(
            cache_dir.glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True
        )
    except OSError:
        return
    for old in files[keep:]:
        try:
            old.unlink()
        except OSError:
            pass
