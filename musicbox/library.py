"""Escaneo de la carpeta de música y lectura de etiquetas."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)

SUPPORTED = {
    ".mp3", ".flac", ".m4a", ".mp4", ".ogg", ".oga", ".opus",
    ".wav", ".aac", ".wma", ".aiff", ".aif", ".ape", ".webm",
}

_TRACK_NUMBER = re.compile(r"^\s*\d{1,3}\s*[-._)]\s*")


@dataclass
class Track:
    path: str
    title: str
    artist: str
    album: str
    duration: float

    def to_dict(self) -> dict:
        return asdict(self)


def _clean(value: object) -> str:
    if isinstance(value, (list, tuple)):
        value = value[0] if value else None
    if value is None:
        return ""
    return str(value).strip()


def _pretty_name(path: Path) -> str:
    stem = _TRACK_NUMBER.sub("", path.stem)
    stem = stem.replace("_", " ").replace("  ", " ")
    return stem.strip() or path.stem


def read_tags(path: Path) -> dict:
    """Etiquetas ID3/Vorbis/MP4 con mutagen; si falla, usa el nombre del archivo."""
    try:
        from mutagen import File as MutagenFile

        audio = MutagenFile(str(path), easy=True)
        if audio is None:
            raise ValueError("formato sin soporte de etiquetas")
        info = getattr(audio, "info", None)
        duration = float(getattr(info, "length", 0.0) or 0.0)
        return {
            "title": _clean(audio.get("title")) or _pretty_name(path),
            "artist": _clean(audio.get("artist")),
            "album": _clean(audio.get("album")),
            "duration": duration,
        }
    except Exception:  # noqa: BLE001 - cualquier archivo raro cae al plan B
        return {"title": _pretty_name(path), "artist": "", "album": "", "duration": 0.0}


class Library:
    """Carpeta musical indexada en memoria y cacheada en disco."""

    def __init__(self, music_dir: Path, cache_file: Path) -> None:
        self.music_dir = music_dir
        self.cache_file = cache_file
        self.tracks: list[Track] = []
        self.by_path: dict[str, Track] = {}
        self.scanned_at: datetime | None = None

    # ------------------------------------------------------------------ escaneo
    def _files(self) -> list[Path]:
        if not self.music_dir.exists():
            self.music_dir.mkdir(parents=True, exist_ok=True)
            return []
        found = [
            p
            for p in self.music_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in SUPPORTED and not p.name.startswith(".")
        ]
        found.sort(key=lambda p: str(p).lower())
        return found

    def _load_cache(self) -> dict:
        try:
            with self.cache_file.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            if data.get("version") != 1:
                return {}
            return data.get("files", {})
        except (OSError, ValueError):
            return {}

    def _save_cache(self, files: dict) -> None:
        try:
            self.cache_file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.cache_file.with_suffix(".tmp")
            with tmp.open("w", encoding="utf-8") as fh:
                json.dump({"version": 1, "files": files}, fh, ensure_ascii=False)
            tmp.replace(self.cache_file)
        except OSError as exc:
            log.warning("No se pudo guardar la caché de la biblioteca: %s", exc)

    def refresh(self) -> list[Track]:
        cache = self._load_cache()
        new_cache: dict[str, dict] = {}
        tracks: list[Track] = []
        dirty = False

        for path in self._files():
            try:
                stat = path.stat()
            except OSError:
                continue
            key = str(path)
            entry = cache.get(key)
            if (
                entry
                and entry.get("mtime") == stat.st_mtime
                and entry.get("size") == stat.st_size
            ):
                meta = entry
            else:
                meta = {"mtime": stat.st_mtime, "size": stat.st_size, **read_tags(path)}
                dirty = True

            new_cache[key] = meta
            tracks.append(
                Track(
                    path=key,
                    title=meta.get("title") or _pretty_name(path),
                    artist=meta.get("artist") or "",
                    album=meta.get("album") or "",
                    duration=float(meta.get("duration") or 0.0),
                )
            )

        if len(cache) != len(new_cache):
            dirty = True

        tracks.sort(key=lambda t: ((t.artist or "~").lower(), t.title.lower()))
        self.tracks = tracks
        self.by_path = {t.path: t for t in tracks}
        self.scanned_at = datetime.now()
        if dirty:
            self._save_cache(new_cache)
        log.info("Biblioteca: %d pistas en %s", len(tracks), self.music_dir)
        return tracks
