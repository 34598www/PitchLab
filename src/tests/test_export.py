"""Offline export test with synthetic audio: WAV / MP3 / cancel."""
import os
import shutil
import subprocess
import sys
from unittest.mock import patch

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

# An existing target must survive a cancelled export.
kept_path = os.path.join(out_dir, "cancel_keep.wav")
with open(kept_path, "wb") as fh:
    fh.write(b"keep-me")
calls["n"] = 0
try:
    export_file(DEMO, kept_path, 1.0, 0.0, cancel_cb=cancel_cb)
    check("existing target cancel raises", False, "no exception")
except ExportCancelled:
    check("existing target cancel raises", True)
with open(kept_path, "rb") as fh:
    check("existing target preserved", fh.read() == b"keep-me")

# Exporting over the opened source file is rejected before any deletion.
same_path = os.path.join(out_dir, "export_same.wav")
shutil.copyfile(DEMO, same_path)
with open(same_path, "rb") as fh:
    same_before = fh.read()
try:
    export_file(same_path, same_path, 1.0, 0.0)
    check("same source rejected", False, "no exception")
except ValueError:
    check("same source rejected", True)
with open(same_path, "rb") as fh:
    check("same source preserved", fh.read() == same_before)

# libsndfile can't probe ffmpeg-only containers. A failed probe must fall back
# to decode_file() instead of aborting export.
probe_path = os.path.join(out_dir, "export_probe_fallback.wav")
if os.path.exists(probe_path):
    os.remove(probe_path)
with patch("exporter.sf.info", side_effect=RuntimeError("probe unsupported")):
    probe_res = export_file(DEMO, probe_path, 1.0, 0.0)
probe_info = sf.info(probe_path)
check("probe fallback export", os.path.exists(probe_path) and probe_info.frames > 0,
      f"{probe_res.duration:.1f}s")

# Real ffmpeg-only input (optional when ffmpeg is not installed).
from engine import _ffmpeg_exe  # noqa: E402

ffmpeg = _ffmpeg_exe()
if not ffmpeg:
    print("  [SKIP] real ffmpeg input export (ffmpeg not found)")
else:
    m4a_path = os.path.join(out_dir, "export_test_input.m4a")
    m4a_out = os.path.join(out_dir, "export_test_input.wav")
    for p in (m4a_path, m4a_out):
        if os.path.exists(p):
            os.remove(p)
    encode = subprocess.run(
        [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", DEMO,
         "-c:a", "aac", "-b:a", "128k", m4a_path],
        capture_output=True,
    )
    if encode.returncode != 0:
        print("  [SKIP] real ffmpeg input export (AAC encoder unavailable)")
    else:
        res = export_file(m4a_path, m4a_out, 1.0, 0.0)
        out_info = sf.info(m4a_out)
        src_info = sf.info(DEMO)
        check("ffmpeg input export", abs(out_info.duration - src_info.duration) < 0.3,
              f"{out_info.duration:.1f}s vs {src_info.duration:.1f}s")

print("EXPORT TEST", "OK" if not failed else f"FAILED {failed}")
sys.exit(1 if failed else 0)
