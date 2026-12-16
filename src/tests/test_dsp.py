"""DSP accuracy: speed changes must keep pitch, pitch changes must keep duration."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from stretch import Stretcher  # noqa: E402

SR = 48000
FREQ = 1000.0
DUR = 8.0


def tone(freq=FREQ, dur=DUR, sr=SR):
    t = np.arange(int(sr * dur)) / sr
    m = 0.5 * np.sin(2 * np.pi * freq * t)
    return np.stack([m, m], axis=1).astype(np.float32)


def inst_freq(x, sr=SR):
    mono = x.mean(axis=1).astype(np.float64)
    mid = len(mono) // 2
    seg = mono[mid - sr // 2: mid + sr // 2]
    spec = np.fft.fft(seg)
    n = len(seg)
    h = np.zeros(n)
    h[0] = 1
    h[1:n // 2] = 2
    h[n // 2] = 1
    analytic = np.fft.ifft(spec * h)
    phase = np.unwrap(np.angle(analytic))
    f = np.diff(phase) * sr / (2 * np.pi)
    f = f[len(f) // 4: 3 * len(f) // 4]
    return float(np.median(f))


def render(speed, semi, block=1024):
    st = Stretcher(2, SR)
    st.set_speed(speed)
    st.set_transpose(semi)
    st.prime()
    src = tone()
    out = np.concatenate([st.process(src[i:i + block]) for i in range(0, len(src), block)])
    st.close()
    return out


CASES = [
    ("passthru", 1.0, 0.0),
    ("speed 0.5", 0.5, 0.0),
    ("speed 0.75", 0.75, 0.0),
    ("speed 1.5", 1.5, 0.0),
    ("speed 2.0", 2.0, 0.0),
    ("speed 4.0", 4.0, 0.0),
    ("pitch +12", 1.0, 12.0),
    ("pitch +7", 1.0, 7.0),
    ("pitch +2", 1.0, 2.0),
    ("pitch -2", 1.0, -2.0),
    ("pitch -7", 1.0, -7.0),
    ("pitch -12", 1.0, -12.0),
    ("combo 1.5/-5", 1.5, -5.0),
]

failed = 0
print(f"{'case':14s} {'expected':>9s} {'measured':>9s} {'err Hz':>8s}  ok")
for name, speed, semi in CASES:
    out = render(speed, semi)
    expected = FREQ * 2 ** (semi / 12.0)
    measured = inst_freq(out)
    err = measured - expected
    tol = 3.0 if semi else 1.0
    ok = abs(err) < tol
    failed += 0 if ok else 1
    print(f"{name:14s} {expected:9.1f} {measured:9.1f} {err:+8.2f}  {'OK' if ok else 'FAIL'}")

# Speed bounds must agree with the native clamp before process() sizes its
# output buffer. Also keep the DSP layer importable without the GUI toolkit.
st = Stretcher(2, SR)
st.set_speed(1e6)
hi_ok = abs(st.speed - 20.0) < 1e-6
st.set_speed(-1.0)
lo_ok = abs(st.speed - 0.05) < 1e-6
st.close()
if not (hi_ok and lo_ok):
    failed += 1
print(f"speed clamp   upper={hi_ok} lower={lo_ok}")
if "PySide6" in sys.modules:
    print("[FAIL] importing the DSP layer pulled in PySide6")
    failed += 1
else:
    print("[OK] DSP layer does not import PySide6")

print("DSP TEST", "OK" if failed == 0 else f"FAILED ({failed})")
sys.exit(1 if failed else 0)
