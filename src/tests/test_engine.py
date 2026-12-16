"""Playback engine test: play, speed/pitch change, seek, pause, loop, EOF."""
import os
import sys
import time

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TESTS)
sys.path.insert(0, os.path.dirname(TESTS))

from make_demo import ensure_demo  # noqa: E402

from PySide6.QtCore import QCoreApplication  # noqa: E402

app = QCoreApplication([])

try:
    import sounddevice as sd

    sd.query_devices(kind="output")
except Exception as exc:  # noqa: BLE001
    print("SKIP: no audio output device -", exc)
    sys.exit(0)

from engine import PlayerEngine  # noqa: E402

DEMO = ensure_demo()
failed = []


def check(name, cond, detail=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {detail}")
    if not cond:
        failed.append(name)


eng = PlayerEngine()
eng.load(DEMO)
dur = eng.duration
print(f"loaded demo: {dur:.1f}s @ {eng.sample_rate}Hz")

eng.play()
time.sleep(2.0)
p1 = eng.position()
check("play 2s advances", 1.4 < p1 < 2.6, f"pos={p1:.2f} under={eng.underruns}")

time.sleep(1.5)
p2 = eng.position()
rate = (p2 - p1) / 1.5
check("1.0x rate", 0.8 < rate < 1.2, f"rate={rate:.2f}")

eng.set_speed(1.5)
time.sleep(1.5)
p3 = eng.position()
rate = (p3 - p2) / 1.5
check("1.5x rate", 1.15 < rate < 1.85, f"rate={rate:.2f}")

eng.set_speed(0.75)
eng.set_pitch(-5.0)
time.sleep(1.5)
p4 = eng.position()
rate = (p4 - p3) / 1.5
check("0.75x rate", 0.5 < rate < 1.0, f"rate={rate:.2f}")

eng.seek(10.0)
time.sleep(0.8)
pos = eng.position()
check("seek 10s", 9.3 < pos < 11.5, f"pos={pos:.2f}")

eng.pause()
time.sleep(0.4)
p5 = eng.position()
time.sleep(0.8)
check("pause freezes position", abs(eng.position() - p5) < 0.05, f"drift={eng.position() - p5:+.3f}")

eng.play()
time.sleep(0.8)
check("resume plays", eng.position() > p5 + 0.3, f"pos={eng.position():.2f}")
check("no underruns", eng.underruns <= 2, f"underruns={eng.underruns}")

eng.set_speed(1.0)
eng.set_loop(True)
eng.seek(dur - 0.8)
time.sleep(2.5)
check("loop wraps", eng.playing and eng.position() < 3.0, f"pos={eng.position():.2f} playing={eng.playing}")

eng.set_loop(False)
eng.seek(dur - 0.6)
time.sleep(2.0)
check("eof stops", not eng.playing, f"pos={eng.position():.2f}")
check("eof ring drained", eng._count == 0, f"buffered={eng._count}")
check("eof state reset", not eng._draining, f"draining={eng._draining}")

eng.close()
print("ENGINE TEST", "OK" if not failed else f"FAILED {failed}")
sys.exit(1 if failed else 0)
