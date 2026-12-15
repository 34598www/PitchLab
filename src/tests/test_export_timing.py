"""Regression test: export latency trimming, tail flush and peak safety."""
import os
import sys

import numpy as np
import soundfile as sf

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import exporter as exporter_module  # noqa: E402
from exporter import export_file  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUTDIR = os.path.join(ROOT, "build", "test")
os.makedirs(OUTDIR, exist_ok=True)
SR = 44100
FRAMES = int(2.2 * SR)
BURSTS = (0.5, 1.5, 2.0, 2.15)

failed = []


def check(name, cond, detail=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {detail}")
    if not cond:
        failed.append(name)


def envelope(x, hop_seconds=0.01):
    mono = x.mean(axis=1)
    hop = int(SR * hop_seconds)
    frames = len(mono) // hop
    e = np.sqrt(np.mean(mono[:frames * hop].reshape(frames, hop) ** 2, axis=1))
    return e


src = np.zeros((FRAMES, 2), dtype=np.float32)
for t in BURSTS:
    i = int(t * SR)
    n = int(0.02 * SR)
    tt = np.arange(n) / SR
    burst = (0.25 * np.sin(2 * np.pi * 1000 * tt)).astype(np.float32)
    src[i:i + n, 0] = burst
    src[i:i + n, 1] = burst

src_path = os.path.join(OUTDIR, "export_timing_in.wav")
out_path = os.path.join(OUTDIR, "export_timing_out.wav")
sf.write(src_path, src, SR, subtype="PCM_16")

res = export_file(src_path, out_path, 1.0, -10.0)
out, sr2 = sf.read(out_path, dtype="float32", always_2d=True)

check("sample rate", sr2 == SR)
check("duration preserved", len(out) == FRAMES, f"{len(out)} frames vs {FRAMES}")
check("result frames", res.frames == FRAMES, f"{res.frames}")
check("peak below full scale", float(np.max(np.abs(out))) < 0.9999,
      f"peak={float(np.max(np.abs(out))):.4f}")

es, eo = envelope(src), envelope(out)
best = (-2.0, 0)
for lag in range(-30, 31):
    if lag >= 0:
        a, b = es[:len(es) - lag], eo[lag:]
    else:
        a, b = es[-lag:], eo[:len(eo) + lag]
    a = a - a.mean()
    b = b - b.mean()
    corr = float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12))
    if corr > best[0]:
        best = (corr, lag)
check("timing aligned", abs(best[1]) <= 1, f"lag={best[1] * 10} ms corr={best[0]:.3f}")

# The last burst is close to the end: this catches missing tail flush.
tail = float(np.sqrt(np.mean(eo[214:218] ** 2)))
check("tail preserved", tail > 0.01, f"tail RMS={tail:.4f}")

# Exercise the gain-only peak guard even with a quiet synthetic source.
guarded = os.path.join(OUTDIR, "export_timing_guarded.wav")
old_ceiling = exporter_module.PEAK_CEILING
exporter_module.PEAK_CEILING = 0.05
try:
    export_file(src_path, guarded, 1.0, -10.0)
finally:
    exporter_module.PEAK_CEILING = old_ceiling
gy, _ = sf.read(guarded, dtype="float32", always_2d=True)
gpeak = float(np.max(np.abs(gy)))
check("peak guard scales output", 0.045 <= gpeak <= 0.0505, f"peak={gpeak:.4f}")
check("peak guard keeps length", len(gy) == FRAMES, f"{len(gy)} frames vs {FRAMES}")

print("EXPORT TIMING TEST", "OK" if not failed else f"FAILED {failed}")
sys.exit(1 if failed else 0)
