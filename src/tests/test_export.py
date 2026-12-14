"""Offline export test with synthetic audio: WAV / MP3 / cancel."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import soundfile as sf  # noqa: E402

from exporter import ExportCancelled, export_file  # noqa: E402
from make_demo import ensure_demo  # noqa: E402

DEMO = ensure_demo()
src_dur = sf.info(DEMO).duration
out_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "build", "test")
os.makedirs(out_dir, exist_ok=True)

failed = []


def check(name, cond, detail=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {detail}")
    if not cond:
        failed.append(name)


progress = []
wav = os.path.join(out_dir, "export.wav")
res = export_file(DEMO, wav, 1.25, -5.0, progress_cb=progress.append)
info = sf.info(wav)
check("wav duration", abs(info.duration - src_dur / 1.25) < 0.8, f"{info.duration:.1f}s vs {src_dur / 1.25:.1f}s")
check("wav progress", len(progress) > 1 and progress[-1] == 1.0, f"calls={len(progress)}")
check("wav format", info.samplerate == 44100 and info.channels == 2 and info.format == "WAV")

mp3 = os.path.join(out_dir, "export.mp3")
res = export_file(DEMO, mp3, 0.75, 0.0)
info = sf.info(mp3)
check("mp3 duration", abs(info.duration - src_dur / 0.75) < 1.5, f"{info.duration:.1f}s vs {src_dur / 0.75:.1f}s")
check("mp3 magic", open(mp3, "rb").read(2) == b"\xff\xfb", "")

cancel_path = os.path.join(out_dir, "cancel.wav")
calls = {"n": 0}


def cancel_cb():
    calls["n"] += 1
    return calls["n"] > 2


try:
    export_file(DEMO, cancel_path, 1.0, 0.0, cancel_cb=cancel_cb)
    check("cancel raises", False, "no exception")
except ExportCancelled:
    check("cancel raises", True)
check("cancel removes partial", not os.path.exists(cancel_path))

print("EXPORT TEST", "OK" if not failed else f"FAILED {failed}")
sys.exit(1 if failed else 0)
