"""Real-time audio engine: decode -> Signalsmith Stretch -> WASAPI output."""
from __future__ import annotations

import os
import logging
import shutil
import subprocess
import sys
import threading
import time

import numpy as np
import sounddevice as sd
import soundfile as sf

try:  # optional high quality resampler
    import soxr
except Exception:  # pragma: no cover
    soxr = None

from PySide6.QtCore import QObject, Signal

from i18n import T
from stretch import Stretcher

_LOGGER = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# decoding
# ---------------------------------------------------------------------------

def _ffmpeg_exe() -> str | None:
    """Look for ffmpeg next to the exe first, then on PATH, then imageio-ffmpeg."""
    candidates = []
    if getattr(sys, "frozen", False):
        candidates.append(os.path.join(os.path.dirname(sys.executable), "ffmpeg.exe"))
    for cand in candidates:
        if os.path.exists(cand):
            return cand
    for name in ("ffmpeg", "ffmpeg.exe"):
        found = shutil.which(name)
        if found:
            return found
    try:
        import imageio_ffmpeg  # optional, dev-only

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def _decode_ffmpeg(path: str, target_sr: int) -> np.ndarray:
    exe = _ffmpeg_exe()
    if not exe:
        raise RuntimeError(T("缺少 ffmpeg，无法解码该格式", "ffmpeg is not available; cannot decode this format"))
    cmd = [
        exe, "-v", "error", "-i", path,
        "-f", "f32le", "-ac", "2", "-ar", str(target_sr), "-",
    ]
    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode("utf-8", "replace")[:500])
    data = np.frombuffer(proc.stdout, dtype="<f4").reshape(-1, 2)
    return np.ascontiguousarray(data, dtype=np.float32)


def decode_file(path: str, target_sr: int) -> tuple[np.ndarray, int]:
    """Return (frames, 2) float32 audio at target_sr."""
    ext = os.path.splitext(path)[1].lower()
    try:
        data, sr = sf.read(path, dtype="float32", always_2d=True)
        if data.shape[1] == 1:
            data = np.repeat(data, 2, axis=1)
        elif data.shape[1] > 2:
            data = data[:, :2]
        if sr != target_sr:
            if soxr is not None:
                data = soxr.resample(data, sr, target_sr, quality="HQ")
            else:
                idx = np.linspace(0, len(data) - 1, int(round(len(data) * target_sr / sr)))
                data = np.stack([np.interp(idx, np.arange(len(data)), data[:, c]) for c in range(2)], axis=1)
        return np.ascontiguousarray(data, dtype=np.float32), target_sr
    except Exception:
        if ext in (".m4a", ".aac", ".mp4", ".opus", ".wma", ".amr"):
            return _decode_ffmpeg(path, target_sr), target_sr
        raise


def waveform_peaks(data: np.ndarray, bins: int = 900) -> np.ndarray:
    mono = np.abs(data).max(axis=1)
    if len(mono) == 0:
        return np.zeros(bins, dtype=np.float32)
    idx = np.linspace(0, len(mono), bins + 1).astype(np.int64)
    out = np.zeros(bins, dtype=np.float32)
    for i in range(bins):
        a, b = idx[i], max(idx[i] + 1, idx[i + 1])
        seg = mono[a:b]
        out[i] = float(seg.max()) if len(seg) else 0.0
    m = float(out.max())
    return (out / m) if m > 0 else out


# ---------------------------------------------------------------------------
# engine
# ---------------------------------------------------------------------------

class PlayerEngine(QObject):
    error = Signal(str)
    finished = Signal()
    stateChanged = Signal(bool)      # playing
    positionChanged = Signal(float)  # seconds (source timeline)
    durationChanged = Signal(float)

    BLOCK = 2048               # input frames per stretcher call
    RING_SECONDS = 3.0         # ring capacity
    TARGET_SECONDS = 0.30      # buffer level before we consider ourselves fed
    STREAM_BLOCKSIZE = 1024

    def __init__(self, parent=None):
        super().__init__(parent)
        self._device_sr = int(round(sd.query_devices(kind="output")["default_samplerate"])) or 48000
        self._audio: np.ndarray | None = None
        self._sr = self._device_sr
        self._duration = 0.0

        self._stretcher: Stretcher | None = None
        self._speed = 1.0
        self._pitch = 0.0
        self._volume = 0.85
        self._loop = False
        self._playing = False
        self._stop = False

        self._pos = 0            # input frame position
        self._seek_epoch = 0
        self._flush_left = 0
        self._draining = False
        self._dropped_frames = 0
        self._ring = np.zeros(0, dtype=np.float32)
        self._ring_cap = 0
        self._w = 0
        self._r = 0
        self._count = 0
        self._lock = threading.Lock()

        self._pending_speed = self._speed
        self._pending_pitch = self._pitch
        self._pending_volume = self._volume

        self._stream: sd.OutputStream | None = None
        self._worker: threading.Thread | None = None
        self._load_lock = threading.Lock()
        self._audio_lock = threading.RLock()
        self._target_frames = int(self._device_sr * self.TARGET_SECONDS)
        self.underruns = 0

    # ------------------------------------------------------------------
    @property
    def duration(self) -> float:
        return self._duration

    @property
    def sample_rate(self) -> int:
        return self._sr

    @property
    def playing(self) -> bool:
        return self._playing

    @property
    def loop(self) -> bool:
        return self._loop

    def position(self) -> float:
        if self._audio is None:
            return 0.0
        with self._lock:
            buffered = self._count
        # _pos counts consumed input; subtract what is still sitting in the ring
        heard = (self._pos - buffered * self._speed) / self._sr
        return max(0.0, min(heard, self._duration))

    def has_audio(self) -> bool:
        return self._audio is not None

    # ------------------------------------------------------------------
    def peaks(self, bins: int = 900):
        if self._audio is None:
            return None
        return waveform_peaks(self._audio, bins)

    def load(self, path: str) -> None:
        with self._load_lock:
            self.stop()
            self._audio = None
            self._duration = 0.0
            data, sr = decode_file(path, self._device_sr)
            self._audio = data
            self._sr = sr
            self._duration = len(data) / sr
            self._pos = 0
            self._flush_left = 0
            self._draining = False
            self._seek_epoch += 1
            self._make_ring()
            if self._stream is None:
                self._open_stream()
            if self._stretcher is not None:
                self._stretcher.close()
            self._stretcher = Stretcher(2, sr)
            self._stretcher.set_speed(self._speed)
            self._stretcher.set_transpose(self._pitch)
            self.durationChanged.emit(self._duration)
            self.positionChanged.emit(0.0)
            self._start_worker()

    def _make_ring(self) -> None:
        self._ring_cap = int(self._sr * self.RING_SECONDS)
        self._target_frames = int(self._sr * self.TARGET_SECONDS)
        self._ring = np.zeros((self._ring_cap, 2), dtype=np.float32)
        with self._lock:
            self._w = self._r = self._count = 0

    def _open_stream(self) -> None:
        self._stream = sd.OutputStream(
            samplerate=self._sr,
            channels=2,
            dtype="float32",
            blocksize=self.STREAM_BLOCKSIZE,
            latency="low",
            callback=self._callback,
        )
        self._stream.start()

    # ------------------------------------------------------------------
    def _callback(self, outdata, frames, time_info, status):  # PortAudio thread
        if not self._playing:
            outdata.fill(0)
            return
        with self._lock:
            n = min(frames, self._count)
            if n > 0:
                first = min(n, self._ring_cap - self._r)
                outdata[:first] = self._ring[self._r:self._r + first]
                if n - first > 0:
                    outdata[first:n] = self._ring[:n - first]
                self._r = (self._r + n) % self._ring_cap
                self._count -= n
            else:
                outdata.fill(0)
            if n < frames:
                outdata[n:].fill(0)
                self.underruns += 1

    def _push_locked(self, block: np.ndarray) -> None:
        n = len(block)
        if n == 0:
            return
        if self._count + n > self._ring_cap:
            self._dropped_frames += n
            _LOGGER.warning("ring buffer full; dropped %d frames", n)
            return
        first = min(n, self._ring_cap - self._w)
        self._ring[self._w:self._w + first] = block[:first]
        if n - first > 0:
            self._ring[:n - first] = block[first:]
        self._w = (self._w + n) % self._ring_cap
        self._count += n

    def _push(self, block: np.ndarray) -> None:
        with self._lock:
            self._push_locked(block)

    def _free(self) -> int:
        with self._lock:
            return self._ring_cap - self._count

    # ------------------------------------------------------------------
    def _next_block(self) -> np.ndarray | None:
        n = len(self._audio)
        if self._pos >= n:
            return None
        end = min(self._pos + self.BLOCK, n)
        block = self._audio[self._pos:end]
        self._pos = end
        return block

    def _render_loop(self) -> None:
        while not self._stop:
            try:
                if not self._playing or self._audio is None:
                    time.sleep(0.01)
                    continue

                # Input is done. Keep consuming silence until the DSP's
                # latency tail has come out, then wait for the audio callback
                # to drain the ring buffer before reporting finished.
                if self._draining:
                    with self._audio_lock:
                        if not self._draining:
                            continue
                        epoch = self._seek_epoch
                        with self._lock:
                            empty = self._count == 0
                    if empty:
                        with self._audio_lock:
                            if epoch != self._seek_epoch or not self._draining:
                                continue
                            self._playing = False
                            self._draining = False
                        self.stateChanged.emit(False)
                        self.finished.emit()
                    else:
                        time.sleep(0.004)
                    continue

                if self._flush_left > 0:
                    if self._count >= self._target_frames:
                        time.sleep(0.004)
                        continue
                    with self._audio_lock:
                        if self._flush_left <= 0:
                            continue
                        n = min(self.BLOCK, self._flush_left)
                        epoch = self._seek_epoch
                        out = self._stretcher.process(np.zeros((n, 2), dtype=np.float32))
                        self._flush_left -= n
                        if self._flush_left <= 0:
                            self._draining = True
                    if len(out):
                        if self._volume != 1.0:
                            out = out * self._volume
                        with self._lock:
                            if epoch == self._seek_epoch:
                                self._push_locked(out)
                    continue

                # keep roughly TARGET_SECONDS buffered: low latency, no starvation
                if self._count >= self._target_frames:
                    time.sleep(0.004)
                    continue
                # a slow playback speed makes output blocks bigger than BLOCK
                need = int(self.BLOCK / max(self._speed, 0.05)) + 64
                if self._free() < need:
                    time.sleep(0.004)
                    continue

                if self._pending_volume != self._volume:
                    self._volume = self._pending_volume

                with self._audio_lock:
                    # apply pending parameters on the audio thread
                    if self._pending_speed != self._speed:
                        self._speed = self._pending_speed
                        if self._stretcher:
                            self._stretcher.set_speed(self._speed)
                    if self._pending_pitch != self._pitch:
                        self._pitch = self._pending_pitch
                        if self._stretcher:
                            self._stretcher.set_transpose(self._pitch)

                    epoch = self._seek_epoch
                    block = self._next_block()
                    if block is None:
                        if self._loop:
                            self._pos = 0
                            if self._stretcher:
                                self._stretcher.reset()
                                self._stretcher.prime()
                            continue
                        if self._stretcher:
                            in_lat, out_lat = self._stretcher.latency()
                            # Flush distance in output frames is in_lat/speed +
                            # out_lat; feed the equivalent amount of input-domain
                            # silence: in_lat + out_lat * speed.
                            self._flush_left = max(
                                0,
                                int(round(in_lat + out_lat * self._speed)) + self.BLOCK,
                            )
                        else:
                            self._flush_left = 0
                        if self._flush_left <= 0:
                            self._draining = True
                        continue
                    out = self._stretcher.process(block)

                if len(out):
                    if self._volume != 1.0:
                        out = out * self._volume
                    with self._lock:
                        if epoch == self._seek_epoch:
                            self._push_locked(out)
            except Exception as exc:  # pragma: no cover - defensive
                import traceback

                self._last_error = traceback.format_exc()
                print("engine worker error:", exc, file=sys.stderr)
                traceback.print_exc()
                self._playing = False
                self.error.emit(str(exc))
                time.sleep(0.2)

    def _start_worker(self) -> None:
        if self._worker and self._worker.is_alive():
            return
        self._stop = False
        self._worker = threading.Thread(target=self._render_loop, daemon=True, name="render")
        self._worker.start()

    # ------------------------------------------------------------------
    def play(self) -> None:
        if self._audio is None:
            return
        if self._pos >= len(self._audio):
            self.seek(0.0)
        self._playing = True
        self.stateChanged.emit(True)

    def pause(self) -> None:
        self._playing = False
        self.stateChanged.emit(False)

    def toggle(self) -> None:
        if self._playing:
            self.pause()
        else:
            self.play()

    def stop(self) -> None:
        self._playing = False
        self._stop = True
        if self._worker and self._worker.is_alive():
            self._worker.join(timeout=1.0)
        self._worker = None
        self.stateChanged.emit(False)

    def seek(self, seconds: float) -> None:
        if self._audio is None:
            return
        seconds = max(0.0, min(seconds, self._duration))
        with self._audio_lock:
            self._pos = int(seconds * self._sr)
            self._flush_left = 0
            self._draining = False
            if self._stretcher is not None:
                self._stretcher.reset()
                self._stretcher.prime()
            with self._lock:
                self._seek_epoch += 1
                self._w = self._r = self._count = 0
        self.positionChanged.emit(self.position())

    def set_speed(self, speed: float) -> None:
        self._pending_speed = max(0.15, min(float(speed), 4.0))

    def set_pitch(self, semitones: float) -> None:
        self._pending_pitch = max(-24.0, min(float(semitones), 24.0))

    def set_volume(self, v: float) -> None:
        self._pending_volume = max(0.0, min(float(v), 1.0))

    def set_loop(self, on: bool) -> None:
        self._loop = bool(on)

    # ------------------------------------------------------------------
    def close(self) -> None:
        self.stop()
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        if self._stretcher is not None:
            self._stretcher.close()
            self._stretcher = None
