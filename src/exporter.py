"""Offline export: render the current speed/pitch settings to WAV / FLAC / MP3."""
from __future__ import annotations

import os
from dataclasses import dataclass

import numpy as np
import soundfile as sf

try:  # optional MP3 encoder (bundled LAME)
    import lameenc

    _HAS_LAME = True
except Exception:  # pragma: no cover
    lameenc = None
    _HAS_LAME = False

from engine import decode_file
from i18n import T
from stretch import Stretcher

BLOCK = 4096


class ExportCancelled(Exception):
    pass


@dataclass
class ExportResult:
    path: str
    duration: float
    frames: int


def _mp3_writer(path: str, sample_rate: int):
    if not _HAS_LAME:
        raise RuntimeError(
            T(
                "缺少 lameenc，无法导出 MP3；请改导出 WAV/FLAC",
                "lameenc is not available; cannot export MP3. Export WAV/FLAC instead.",
            )
        )
    enc = lameenc.Encoder()
    enc.set_bit_rate(320)
    enc.set_in_sample_rate(int(sample_rate))
    enc.set_channels(2)
    enc.set_quality(2)
    fh = open(path, "wb")

    def write(block: np.ndarray) -> None:
        pcm = np.clip(block, -1.0, 1.0)
        ints = (pcm * 32767.0).astype("<i2")
        fh.write(enc.encode(ints.reshape(-1).tobytes()))

    def close() -> None:
        fh.write(enc.flush())
        fh.close()

    return write, close


def _sf_writer(path: str, sample_rate: int, subtype: str):
    fh = sf.SoundFile(path, mode="w", samplerate=sample_rate, channels=2, subtype=subtype)

    def write(block: np.ndarray) -> None:
        fh.write(block)

    def close() -> None:
        fh.close()

    return write, close


def export_file(
    src_path: str,
    out_path: str,
    speed: float,
    pitch: float,
    progress_cb=None,
    cancel_cb=None,
) -> ExportResult:
    """Render `src_path` with the given speed (1.0 = original) and pitch (semitones)."""
    info = sf.info(src_path)
    sr = int(info.samplerate)
    data, sr = decode_file(src_path, sr)
    total = len(data)

    ext = os.path.splitext(out_path)[1].lower()
    if ext == ".mp3":
        write, close = _mp3_writer(out_path, sr)
    elif ext == ".flac":
        write, close = _sf_writer(out_path, sr, "PCM_16")
    else:
        write, close = _sf_writer(out_path, sr, "PCM_16")

    st = Stretcher(2, sr)
    st.set_speed(speed)
    st.set_transpose(pitch)
    st.prime()

    frames_written = 0
    pos = 0
    try:
        while pos < total:
            if cancel_cb is not None and cancel_cb():
                raise ExportCancelled()
            block = data[pos:pos + BLOCK]
            pos += len(block)
            out = st.process(block)
            if len(out):
                write(out)
                frames_written += len(out)
            if progress_cb is not None:
                progress_cb(min(1.0, pos / max(1, total)))
    finally:
        st.close()
        if cancel_cb is not None and cancel_cb():
            close()
            try:
                os.remove(out_path)
            except OSError:
                pass
            raise ExportCancelled()
        close()

    return ExportResult(path=out_path, duration=frames_written / sr, frames=frames_written)
