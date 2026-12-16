"""Offline export: render the current speed/pitch settings to WAV / FLAC / MP3."""
from __future__ import annotations

import os
import tempfile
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
PEAK_CEILING = 10 ** (-0.3 / 20.0)  # avoid 0 dBFS clipping in the final 16-bit file


class ExportCancelled(Exception):
    pass


@dataclass
class ExportResult:
    path: str
    duration: float
    frames: int


def _same_file(a: str, b: str) -> bool:
    """True when writing b would clobber a (relative paths/symlinks included)."""
    try:
        return os.path.samefile(a, b)
    except OSError:
        return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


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
    """Render `src_path` with the given speed (1.0 = original) and pitch (semitones).

    The DSP has an input/output latency; the rendered stream is trimmed by that
    amount and flushed with silence so the exported audio stays aligned with the
    source and keeps the expected duration. A peak guard then lowers the whole
    render if necessary so a 16-bit export cannot clip.

    The final file is written to a temporary sibling and swapped into place only
    after a successful close, so an existing target is preserved on failure or
    cancellation. Writing onto the currently open source file is rejected.
    """
    if _same_file(src_path, out_path):
        raise ValueError(
            T(
                "输出路径不能与当前打开的音频文件相同",
                "The output path must not be the currently open audio file.",
            )
        )

    try:
        sr = int(sf.info(src_path).samplerate)
    except Exception:
        # libsndfile cannot probe some ffmpeg-only containers (m4a/aac/opus/wma).
        # decode_file() has the ffmpeg fallback; use a safe export rate until then.
        sr = 48000
    data, sr = decode_file(src_path, sr)
    total = len(data)

    ext = os.path.splitext(out_path)[1].lower()
    output_ext = ext if ext in (".wav", ".mp3", ".flac") else ".wav"

    st = Stretcher(2, sr)
    st.set_speed(speed)
    st.set_transpose(pitch)
    effective_speed = st.speed
    st.prime()
    input_latency, output_latency = st.latency()
    # The trim distance is in output frames: input-domain latency divided by
    # the speed factor, plus output-domain latency. (The engine's tail flush
    # uses the inverse conversion, input-domain frames of silence.)
    delay_frames = int(round(input_latency / effective_speed + output_latency))
    target_frames = int(total / effective_speed)

    tmp_dir = os.path.dirname(os.path.abspath(out_path)) or "."
    float_fd, float_path = tempfile.mkstemp(prefix=".pitchlab-", suffix=".wav", dir=tmp_dir)
    os.close(float_fd)
    final_tmp_path: str | None = None

    peak = 0.0
    written = 0

    try:
        with sf.SoundFile(
            float_path, mode="w", samplerate=sr, channels=2, subtype="FLOAT", format="WAV"
        ) as tmp:
            skip = int(delay_frames)

            def emit(block: np.ndarray) -> None:
                nonlocal skip, written, peak
                if skip:
                    n = min(skip, len(block))
                    block = block[n:]
                    skip -= n
                if len(block) == 0 or written >= target_frames:
                    return
                block = block[:target_frames - written]
                peak = max(peak, float(np.max(np.abs(block))))
                tmp.write(block)
                written += len(block)

            pos = 0
            while pos < total:
                if cancel_cb is not None and cancel_cb():
                    raise ExportCancelled()
                block = data[pos:pos + BLOCK]
                pos += len(block)
                emit(st.process(block))
                if progress_cb is not None:
                    progress_cb(0.85 * min(1.0, pos / max(1, total)))

            # The tail of the source is still in flight after the last input block.
            # Feed silence until the delayed tail has come out and target duration
            # has been written.
            silence = np.zeros((BLOCK, 2), dtype=np.float32)
            idle_blocks = 0
            while written < target_frames:
                if cancel_cb is not None and cancel_cb():
                    raise ExportCancelled()
                out = st.process(silence)
                if len(out) == 0:
                    idle_blocks += 1
                    if idle_blocks > 100:
                        break
                else:
                    idle_blocks = 0
                emit(out)

            # Defensive fallback; normally the loop above produces exactly enough.
            while written < target_frames:
                n = min(BLOCK, target_frames - written)
                tmp.write(np.zeros((n, 2), dtype=np.float32))
                written += n

        gain = 1.0
        if peak > PEAK_CEILING:
            gain = PEAK_CEILING / peak

        final_fd, final_tmp_path = tempfile.mkstemp(
            prefix=".pitchlab-out-", suffix=output_ext, dir=tmp_dir
        )
        os.close(final_fd)
        if ext == ".mp3":
            write, close = _mp3_writer(final_tmp_path, sr)
        elif ext == ".flac":
            write, close = _sf_writer(final_tmp_path, sr, "PCM_16")
        else:
            write, close = _sf_writer(final_tmp_path, sr, "PCM_16")

        frames_written = 0
        try:
            with sf.SoundFile(float_path, mode="r") as tmp_in:
                while True:
                    if cancel_cb is not None and cancel_cb():
                        raise ExportCancelled()
                    block = tmp_in.read(BLOCK, dtype="float32", always_2d=True)
                    if len(block) == 0:
                        break
                    if gain != 1.0:
                        block *= gain
                    write(block)
                    frames_written += len(block)
                    if progress_cb is not None:
                        progress_cb(0.85 + 0.15 * frames_written / max(1, target_frames))
            close()
        except Exception:
            try:
                close()
            except Exception:
                pass
            raise

        # Swap only after the new file is fully written and closed. The old
        # target survives cancellation or any encoder failure.
        os.replace(final_tmp_path, out_path)
        final_tmp_path = None

        if progress_cb is not None:
            progress_cb(1.0)
        return ExportResult(path=out_path, duration=frames_written / sr, frames=frames_written)
    finally:
        st.close()
        for temp_path in (float_path, final_tmp_path):
            if temp_path:
                try:
                    os.remove(temp_path)
                except OSError:
                    pass
