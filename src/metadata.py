"""Best-effort title/artist/cover-art metadata for local audio files."""
from __future__ import annotations

from dataclasses import dataclass

try:
    from tinytag import TinyTag
except Exception:  # pragma: no cover - optional at runtime
    TinyTag = None


@dataclass(slots=True)
class TrackMeta:
    title: str | None = None
    artist: str | None = None
    cover: bytes | None = None


def _clean(value: object) -> str | None:
    text = str(value).strip() if value is not None else ""
    return text or None


def read_track_meta(path: str) -> TrackMeta:
    """Read tags and embedded art; never raise into the audio-loading path."""
    meta = TrackMeta()
    if TinyTag is None:
        return meta
    try:
        tag = TinyTag.get(path, image=True)
    except Exception:  # noqa: BLE001 - metadata is optional
        return meta

    meta.title = _clean(getattr(tag, "title", None))
    meta.artist = _clean(getattr(tag, "artist", None))
    try:
        images = tag.images
        image = getattr(images, "front_cover", None) or getattr(images, "any", None)
        data = getattr(image, "data", None)
        if data:
            meta.cover = bytes(data)
    except Exception:  # noqa: BLE001 - broken art must not block playback
        pass
    return meta
