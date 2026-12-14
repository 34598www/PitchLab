"""Render the window offscreen to a PNG so the UI can be reviewed without a desktop."""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import theme  # noqa: E402
import ui  # noqa: E402

app = QApplication(sys.argv)
app.setStyle("Fusion")
app.setStyleSheet(theme.APP_QSS)

w = ui.MainWindow()
w.resize(420, 700)
w.show()

# fake a loaded track for the preview
w.lbl_title.setText("Demo Track")
w.lbl_artist.setText("PitchLab Demo")
w.artwork.set_track("Demo Track")
w.lbl_dur.setText("0:24")
w.lbl_pos.setText("0:08")
rng = np.random.default_rng(7)
peaks = np.abs(rng.normal(0, 1, 900))
peaks = np.convolve(peaks, np.ones(5) / 5, mode="same")
w.wave.set_peaks(peaks / peaks.max())
w.wave.set_progress(0.35)
w.progress.setValue(0.35, emit=False)
w.speed_slider.setValue(1.3)
w.pitch_slider.setValue(-2.5)

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "build", "ui_preview.png")
os.makedirs(os.path.dirname(out), exist_ok=True)


def shot():
    w.grab().save(out)
    print("saved", os.path.abspath(out))
    app.quit()


QTimer.singleShot(600, shot)
app.exec()
