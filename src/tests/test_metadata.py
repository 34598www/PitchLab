"""Metadata test: embedded ID3 title/artist/cover and fallback behavior."""
import base64
import os
import sys

import lameenc
import numpy as np
import soundfile as sf

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from metadata import read_track_meta  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUTDIR = os.path.join(ROOT, "build", "test")
os.makedirs(OUTDIR, exist_ok=True)

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)

failed = []


def check(name, cond, detail=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {detail}")
    if not cond:
        failed.append(name)


def synchsafe(number: int) -> bytes:
    return bytes([
        (number >> 21) & 0x7F,
        (number >> 14) & 0x7F,
        (number >> 7) & 0x7F,
        number & 0x7F,
    ])


def id3_frame(frame_id: str, payload: bytes) -> bytes:
    return frame_id.encode("ascii") + len(payload).to_bytes(4, "big") + b"\x00\x00" + payload


def make_tagged_mp3(path: str) -> None:
    sr = 44100
    n = int(0.2 * sr)
    t = np.arange(n) / sr
    mono = (0.1 * np.sin(2 * np.pi * 440 * t) * 32767).astype("<i2")
    stereo = np.repeat(mono, 2)
    enc = lameenc.Encoder()
    enc.set_bit_rate(128)
    enc.set_in_sample_rate(sr)
    enc.set_channels(2)
    enc.set_quality(2)
    mp3 = enc.encode(stereo.tobytes()) + enc.flush()

    frames = b"".join([
        id3_frame("TIT2", b"\x00Test Title"),
        id3_frame("TPE1", b"\x00Test Artist"),
        id3_frame("APIC", b"\x00image/png\x00\x03\x00" + PNG),
    ])
    tag = b"ID3\x03\x00\x00" + synchsafe(len(frames)) + frames
    with open(path, "wb") as fh:
        fh.write(tag + mp3)


mp3_path = os.path.join(OUTDIR, "metadata_with_cover.mp3")
make_tagged_mp3(mp3_path)
meta = read_track_meta(mp3_path)
check("title", meta.title == "Test Title", repr(meta.title))
check("artist", meta.artist == "Test Artist", repr(meta.artist))
check("cover", meta.cover is not None and meta.cover.startswith(b"\x89PNG\r\n\x1a\n"),
      f"bytes={len(meta.cover) if meta.cover else 0}")

plain_path = os.path.join(OUTDIR, "metadata_plain.wav")
sf.write(plain_path, np.zeros((4410, 2), dtype=np.float32), 44100, subtype="PCM_16")
plain = read_track_meta(plain_path)
check("plain fallback", plain.title is None and plain.artist is None and plain.cover is None)

missing = read_track_meta(os.path.join(OUTDIR, "does-not-exist.flac"))
check("missing file fallback", missing.title is None and missing.cover is None)

print("METADATA TEST", "OK" if not failed else f"FAILED {failed}")
sys.exit(1 if failed else 0)
