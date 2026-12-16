"""ctypes binding for smstretch.dll (Signalsmith Stretch C wrapper)."""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys

import numpy as np

from i18n import T

_DLL_NAME = "smstretch.dll"
_MIN_SPEED = 0.05
_MAX_SPEED = 20.0


def _candidate_dirs() -> list[str]:
    dirs = []
    here = os.path.dirname(os.path.abspath(__file__))
    dirs.append(os.path.join(here, "..", "native"))
    dirs.append(os.path.join(here, ".."))
    # PyInstaller onefile: files are unpacked next to the executable
    if getattr(sys, "frozen", False):
        dirs.append(getattr(sys, "_MEIPASS", os.path.dirname(sys.executable)))
        dirs.append(os.path.dirname(sys.executable))
    return [os.path.abspath(d) for d in dirs]


def _load_dll() -> ctypes.CDLL:
    last_error = None
    for d in _candidate_dirs():
        path = os.path.join(d, _DLL_NAME)
        if os.path.exists(path):
            try:
                return ctypes.CDLL(path)
            except OSError as exc:  # pragma: no cover
                last_error = exc
    raise OSError(
        T(
            f"找不到 {_DLL_NAME}（已查找: {_candidate_dirs()}）{last_error or ''}",
            f"Could not find {_DLL_NAME} (searched: {_candidate_dirs()}) {last_error or ''}",
        )
    )


_lib = _load_dll()
_lib.smstretch_create.argtypes = [ctypes.c_int, ctypes.c_int]
_lib.smstretch_create.restype = ctypes.c_void_p
_lib.smstretch_destroy.argtypes = [ctypes.c_void_p]
_lib.smstretch_reset.argtypes = [ctypes.c_void_p]
_lib.smstretch_set_transpose.argtypes = [ctypes.c_void_p, ctypes.c_float]
_lib.smstretch_set_speed.argtypes = [ctypes.c_void_p, ctypes.c_float]
_lib.smstretch_input_latency.argtypes = [ctypes.c_void_p]
_lib.smstretch_input_latency.restype = ctypes.c_int
_lib.smstretch_output_latency.argtypes = [ctypes.c_void_p]
_lib.smstretch_output_latency.restype = ctypes.c_int
_lib.smstretch_prime.argtypes = [ctypes.c_void_p, ctypes.c_int]
_lib.smstretch_process.argtypes = [
    ctypes.c_void_p,
    ctypes.POINTER(ctypes.POINTER(ctypes.c_float)),
    ctypes.c_int,
    ctypes.POINTER(ctypes.POINTER(ctypes.c_float)),
    ctypes.c_int,
]
_lib.smstretch_process.restype = ctypes.c_int


class Stretcher:
    """Streaming time-stretch + pitch-shift for de-interleaved float32 audio.

    The native handle is not internally synchronized. Call the setters and
    process() from the same thread; PlayerEngine queues UI parameter changes
    and applies them on its render thread.
    """

    def __init__(self, channels: int, sample_rate: int):
        self.channels = int(channels)
        self.sample_rate = int(sample_rate)
        self._h = _lib.smstretch_create(self.channels, self.sample_rate)
        if not self._h:
            raise RuntimeError(T("smstretch_create 失败", "smstretch_create failed"))
        self._speed = 1.0
        self._semitones = 0.0

    # -- lifetime ----------------------------------------------------
    def close(self) -> None:
        if getattr(self, "_h", None):
            _lib.smstretch_destroy(self._h)
            self._h = None

    def __del__(self):  # pragma: no cover
        try:
            self.close()
        except Exception:
            pass

    # -- parameters --------------------------------------------------
    def set_speed(self, speed: float) -> None:
        self._speed = max(_MIN_SPEED, min(float(speed), _MAX_SPEED))
        _lib.smstretch_set_speed(self._h, self._speed)

    def set_transpose(self, semitones: float) -> None:
        self._semitones = float(semitones)
        _lib.smstretch_set_transpose(self._h, self._semitones)

    @property
    def speed(self) -> float:
        return self._speed

    @property
    def semitones(self) -> float:
        return self._semitones

    def reset(self) -> None:
        _lib.smstretch_reset(self._h)

    def prime(self, frames: int | None = None) -> None:
        if frames is None:
            frames = max(0, _lib.smstretch_input_latency(self._h))
        _lib.smstretch_prime(self._h, int(frames))

    def latency(self) -> tuple[int, int]:
        return (
            _lib.smstretch_input_latency(self._h),
            _lib.smstretch_output_latency(self._h),
        )

    # -- processing --------------------------------------------------
    def process(self, block: np.ndarray) -> np.ndarray:
        """block: (frames, channels) float32 -> (out_frames, channels) float32"""
        block = np.ascontiguousarray(block, dtype=np.float32)
        if block.ndim == 1:
            block = block[:, None]
        frames = block.shape[0]
        if frames == 0:
            return np.zeros((0, self.channels), dtype=np.float32)

        # The DLL wants de-interleaved planar buffers: ch0[0..n], ch1[0..n], ...
        in_planar = np.ascontiguousarray(block.T)

        out_max = int(np.ceil(frames / self._speed)) + 64
        out_planar = np.zeros((self.channels, out_max), dtype=np.float32)

        in_ptrs = (ctypes.POINTER(ctypes.c_float) * self.channels)(
            *[ctypes.cast(in_planar.ctypes.data + c * in_planar.strides[0],
                          ctypes.POINTER(ctypes.c_float)) for c in range(self.channels)]
        )
        out_ptrs = (ctypes.POINTER(ctypes.c_float) * self.channels)(
            *[ctypes.cast(out_planar.ctypes.data + c * out_planar.strides[0],
                          ctypes.POINTER(ctypes.c_float)) for c in range(self.channels)]
        )
        produced = _lib.smstretch_process(self._h, in_ptrs, frames, out_ptrs, out_max)
        produced = max(0, min(produced, out_max))
        return np.ascontiguousarray(out_planar[:, :produced].T)
