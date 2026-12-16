"""Rapid-load UI test: a newer file must win without overlapping QThreads."""
import os
import sys
import threading
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

TESTS = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(TESTS)
ROOT = os.path.dirname(SRC)
sys.path.insert(0, SRC)
sys.path.insert(0, TESTS)

import soundfile as sf  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import ui  # noqa: E402

OUTDIR = os.path.join(ROOT, "build", "test")
os.makedirs(OUTDIR, exist_ok=True)
A = os.path.join(OUTDIR, "ui_load_a.wav")
B = os.path.join(OUTDIR, "ui_load_b.wav")
sf.write(A, [[0.0, 0.0]] * 4410, 44100, subtype="PCM_16")   # 0.1 s
sf.write(B, [[0.0, 0.0]] * 13230, 44100, subtype="PCM_16")  # 0.3 s

app = QApplication(sys.argv)
win = ui.MainWindow()

entered_a = threading.Event()
original_meta = ui.read_track_meta


def slow_meta(path):
    if os.path.abspath(path) == os.path.abspath(A):
        entered_a.set()
        time.sleep(0.5)
    return original_meta(path)


ui.read_track_meta = slow_meta

win._load_path(A)
if not entered_a.wait(5.0):
    print("UI LOAD TEST FAIL: first load did not reach metadata")
    win.close()
    sys.exit(1)

# Request B while A is still finishing its metadata work. B must become the
# only pending load and A's late result must be ignored.
win._load_path(B)

deadline = time.time() + 15.0
ok = False
while time.time() < deadline:
    app.processEvents()
    if (
        win._load_thread is None
        and win.lbl_title.text() == "ui_load_b"
        and abs(win.engine.duration - 0.3) < 0.08
    ):
        ok = True
        break
    time.sleep(0.05)

win.close()
print("UI LOAD TEST", "OK" if ok else "FAIL: stale load won or timed out")
sys.exit(0 if ok else 1)
