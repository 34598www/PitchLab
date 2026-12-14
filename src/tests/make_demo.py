"""Generate a synthetic demo track (no third-party audio involved)."""
from __future__ import annotations

import os
import sys

import numpy as np
import soundfile as sf

SR = 44100
DUR = 24.0


def synth(dur: float = DUR, sr: int = SR) -> np.ndarray:
    n = int(sr * dur)
    t = np.arange(n) / sr
    left = np.zeros(n, dtype=np.float64)
    right = np.zeros(n, dtype=np.float64)

    # pad chord: A3, C4, E4 with a slow tremolo
    for freq, amp in ((220.0, 0.16), (261.63, 0.12), (329.63, 0.12)):
        env = 0.55 + 0.45 * np.sin(2 * np.pi * 0.1 * t)
        left += amp * env * np.sin(2 * np.pi * freq * t)
        right += amp * env * np.sin(2 * np.pi * freq * t + 0.4)

    # kick every 0.5 s
    for start in np.arange(0.0, dur, 0.5):
        i0 = int(start * sr)
        m = min(n - i0, int(0.18 * sr))
        k = np.arange(m) / sr
        sig = 0.5 * np.sin(2 * np.pi * (70 - 60 * k / 0.18) * k) * np.exp(-k * 28)
        left[i0:i0 + m] += sig
        right[i0:i0 + m] += sig

    # hats every 0.25 s
    rng = np.random.default_rng(7)
    for start in np.arange(0.125, dur, 0.25):
        i0 = int(start * sr)
        m = min(n - i0, int(0.05 * sr))
        k = np.arange(m) / sr
        noise = rng.normal(0, 1, m) * np.exp(-k * 120) * 0.08
        left[i0:i0 + m] += noise
        right[i0:i0 + m] += noise * 0.8

    # simple pentatonic melody
    notes = [440.0, 523.25, 659.25, 587.33, 523.25, 440.0, 392.0, 440.0]
    for idx, start in enumerate(np.arange(0.0, dur, 0.5)):
        freq = notes[idx % len(notes)]
        i0 = int(start * sr)
        m = min(n - i0, int(0.45 * sr))
        k = np.arange(m) / sr
        env = np.minimum(1.0, k * 80) * np.exp(-k * 3)
        wave = 0.09 * (np.sin(2 * np.pi * freq * k) + 0.3 * np.sin(2 * np.pi * 2 * freq * k))
        left[i0:i0 + m] += wave * env
        right[i0:i0 + m] += wave * env

    peak = max(np.abs(left).max(), np.abs(right).max()) or 1.0
    data = np.stack([left, right], axis=1) * (0.8 / peak)
    return data.astype(np.float32)


def ensure_demo(path: str | None = None) -> str:
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    path = path or os.path.join(root, "build", "test", "demo.wav")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path):
        sf.write(path, synth(), SR, subtype="PCM_16")
    return path


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else None
    print("wrote", ensure_demo(target))
