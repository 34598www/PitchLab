"""Playlist test: auto-discovers files placed inside PitchLab folder and switches tracks."""
import os
import shutil
import sys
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
from version import __version__  # noqa: E402

PLAYLIST_TEST_DIR = os.path.join(ROOT, "build", "test", "playlist_box")
if os.path.exists(PLAYLIST_TEST_DIR):
    shutil.rmtree(PLAYLIST_TEST_DIR)
os.makedirs(os.path.join(PLAYLIST_TEST_DIR, "demo"), exist_ok=True)
os.makedirs(os.path.join(PLAYLIST_TEST_DIR, "build"), exist_ok=True)

TRACK_1 = os.path.join(PLAYLIST_TEST_DIR, "01_alpha.wav")
TRACK_2 = os.path.join(PLAYLIST_TEST_DIR, "demo", "02_beta.wav")
TRACK_3 = os.path.join(PLAYLIST_TEST_DIR, "03_gamma.wav")
IGNORED_BUILD = os.path.join(PLAYLIST_TEST_DIR, "build", "should_ignore.wav")

sf.write(TRACK_1, [[0.0, 0.0]] * 4410, 44100, subtype="PCM_16")
sf.write(TRACK_2, [[0.0, 0.0]] * 8820, 44100, subtype="PCM_16")
sf.write(IGNORED_BUILD, [[0.0, 0.0]] * 4410, 44100, subtype="PCM_16")

failed = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {detail}")
    if not cond:
        failed.append(name)


def wait_until_loaded(app: QApplication, win: ui.MainWindow, expected_title: str, timeout: float = 10.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        app.processEvents()
        if win._load_thread is None and win.lbl_title.text() == expected_title:
            return True
        time.sleep(0.03)
    return False


app = QApplication(sys.argv)
win = ui.MainWindow(playlist_dir=PLAYLIST_TEST_DIR)

check("version is 1.0.6", __version__ == "1.0.6", f"got {__version__}")

initial_basenames = [os.path.basename(p) for p in win.playlist_paths()]
check(
    "auto-discovers root and subfolder audio files while ignoring internal build dir",
    initial_basenames == ["01_alpha.wav", "02_beta.wav"],
    f"got {initial_basenames}",
)
check(
    "playlist widget count matches discovered tracks",
    win.playlist_widget.count() == 2,
    f"count={win.playlist_widget.count()}",
)

# Drop a new file into the PitchLab folder while running and verify it appears
sf.write(TRACK_3, [[0.0, 0.0]] * 6615, 44100, subtype="PCM_16")
win.refresh_playlist()
updated_basenames = [os.path.basename(p) for p in win.playlist_paths()]
check(
    "new file placed in PitchLab folder appears in playlist",
    updated_basenames == ["01_alpha.wav", "03_gamma.wav", "02_beta.wav"],
    f"got {updated_basenames}",
)

# Click first item in playlist -> loads 01_alpha
win._on_playlist_item_clicked(win.playlist_widget.item(0))
check(
    "clicking playlist item loads track 1",
    wait_until_loaded(app, win, "01_alpha"),
    f"title={win.lbl_title.text()}",
)

# Switch to next track -> loads 03_gamma
win.play_next()
check(
    "play_next switches to next playlist track",
    wait_until_loaded(app, win, "03_gamma"),
    f"title={win.lbl_title.text()}",
)

# Switch to previous track -> returns to 01_alpha
win.play_previous()
check(
    "play_previous returns to previous playlist track",
    wait_until_loaded(app, win, "01_alpha"),
    f"title={win.lbl_title.text()}",
)

win.close()
print("PLAYLIST TEST", "OK" if not failed else f"FAILED: {failed}")
sys.exit(0 if not failed else 1)
