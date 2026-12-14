"""End-to-end UI export test (offscreen): drives the real window export path."""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

TESTS = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(TESTS)
sys.path.insert(0, SRC)
sys.path.insert(0, TESTS)

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox  # noqa: E402

import soundfile as sf  # noqa: E402

import theme  # noqa: E402
import ui  # noqa: E402
from make_demo import ensure_demo  # noqa: E402

ROOT = os.path.dirname(SRC)
DEMO = ensure_demo()
OUT = os.path.join(ROOT, "build", "test", "ui_export.wav")
os.makedirs(os.path.dirname(OUT), exist_ok=True)
if os.path.exists(OUT):
    os.remove(OUT)

app = QApplication(sys.argv)
app.setStyle("Fusion")
app.setStyleSheet(theme.APP_QSS)

win = ui.MainWindow()
win.resize(420, 700)
win.show()
win._load_path(DEMO)

QMessageBox.exec = lambda self: 0  # silence modal boxes
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (OUT, "WAV 音频 (*.wav)"))

state = {"started": False, "done": False, "error": None}


def poll():
    if not state["started"]:
        if win.engine.has_audio():
            win.engine.pause()
            win.speed_slider.setValue(1.25)
            win.pitch_slider.setValue(-3.0)
            win.export_current()
            worker = win._export_worker
            worker.done.connect(lambda p, d: (state.update(done=True), app.quit()))
            worker.failed.connect(lambda m: (state.update(error=m), app.quit()))
            state["started"] = True


timer = QTimer()
timer.timeout.connect(poll)
timer.start(150)
QTimer.singleShot(60000, app.quit)
app.exec()

if not state["done"]:
    print("UI EXPORT TEST FAIL:", state["error"] or "timeout")
    sys.exit(1)

info = sf.info(OUT)
expected = win.engine.duration * 1.0 / 1.25
ok = abs(info.duration - expected) < 0.8
print(f"UI EXPORT TEST {'OK' if ok else 'FAIL'}: {info.duration:.1f}s vs {expected:.1f}s")
sys.exit(0 if ok else 1)
