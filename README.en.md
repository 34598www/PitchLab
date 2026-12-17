# PitchLab

**Version 1.0.6**

![PitchLab icon](docs/icon.png)

A desktop time-stretch and pitch-shift player for Windows: change the speed and pitch of an audio file in real time, with playback controls, linked pitch, automatic playlist discovery, and file export.

- Time-stretch without changing pitch: 0.25× – 4.00×
- Pitch shift without changing speed: ±24 semitones
- Linked pitch: speed and pitch move together (tape-style varispeed)
- Playlist: audio files placed inside the PitchLab folder are automatically listed, with click-to-play and prev/next navigation
- Export WAV / MP3 / FLAC
- Independent implementation; MIT-licensed code; all dependencies are open source

> Language: the GUI follows the system language — Chinese locales use Chinese, all other locales use English. For testing, set `PITCHLAB_LANG=zh` or `PITCHLAB_LANG=en` to override.

![PitchLab](docs/screenshot.en.png)

## Features

| Feature | Description |
| --- | --- |
| Open audio | Drag a file or click Open; mp3 / wav / flac / ogg are supported natively, m4a and similar formats via ffmpeg |
| Playlist | Audio files placed inside the PitchLab folder (or subfolders) are automatically discovered and displayed; supports live directory refresh, adding files, click-to-play, and previous/next track (`PageUp`/`PageDown`) |
| Track info | Reads embedded title, artist and album cover; falls back to the filename when tags are absent |
| Playback | Space play/pause, ←/→ seek 5 seconds, progress drag, loop |
| Speed | 0.25× – 4.00× via slider or ± buttons, applied in real time |
| Pitch | ±24 semitones, independent of speed |
| Linked pitch | Enable "Link speed" to couple speed and pitch; `pitch = 12·log2(speed)` |
| Export | Render the current speed/pitch to WAV / MP3 (320 kbps) / FLAC, with progress and cancel; compensates DSP latency and applies gain-only headroom when needed to prevent clipping (no tone change) |
| Volume | Slider at the bottom |

Shortcuts: `Space` play/pause · `←`/`→` seek 5 seconds · `PageUp`/`PageDown` previous/next track · `Ctrl+O` open a file.

## Download

Download `PitchLab-win64.zip` from Releases, extract it, and run `PitchLab.exe`.

The build uses an onedir layout (not a single-file executable), so LGPL libraries (Qt, libsndfile, etc.) remain separate DLLs. This complies with the LGPL relinking/replacement requirement; see `THIRD_PARTY_NOTICES.md` for details.

## Command line

```powershell
PitchLab.exe --version                              # print version
PitchLab.exe --export "in.mp3" "out.mp3" 1.25 -5    # export (speed, semitones)
PitchLab.exe --selftest "in.wav"                    # windowless self-test
PitchLab.exe --dump-ui "in.wav" ui.png              # offscreen UI screenshot
```

## Build from source

Requirements: Python 3.10+, MinGW-w64 g++ (only needed when rebuilding the DLL).

```powershell
pip install -r requirements.txt

# 1) DSP DLL (native/smstretch.dll is already committed; skip if not rebuilding)
cd native
set MINGW_BIN=C:\path\to\mingw64\bin
build.cmd

# 2) package
cd ..
python tools\make_icon.py
python -m PyInstaller --noconfirm --clean app.spec
# -> dist\PitchLab\PitchLab.exe
```

## Tests

```powershell
python src\tests\test_dsp.py        # speed/pitch frequency and duration accuracy
python src\tests\test_engine.py     # playback / seek / speed / pause / loop / end
python src\tests\test_export.py     # WAV/MP3 export and cancellation
python src\tests\test_export_timing.py  # latency compensation, tail flush, peak safety
python src\tests\test_metadata.py   # ID3/cover-art metadata and fallback
python src\tests\test_ui_load.py    # rapid-load race (offscreen)
python src\tests\test_ui_export.py  # UI export path (offscreen)
python src\tests\test_playlist.py   # playlist folder scan, live refresh & track switching (offscreen)
```

All test audio is synthesized; no third-party audio assets are used. `test_engine.py` needs an available audio output device and skips when none is present.

## Demo track

`demo/minuet_in_g_bwv_anh_114.mid` is the public-domain *Minuet in G major* (BWV Anh. 114; traditionally attributed to J. S. Bach, now generally attributed to Christian Petzold). The score comes from the [Mutopia Project](https://www.mutopiaproject.org/) (Public Domain) and was retimed to 120 BPM.

The MP3 under `demo/` was rendered with the **Microsoft GS Wavetable Synth** included in Windows; no external sound fonts are used. Audio files are not committed to git (see `.gitignore`); the same files are available in the Release.

## Architecture

```
PySide6 GUI
   │
   ▼
PlayerEngine (Python)
   ├─ decode  soundfile / libsndfile or ffmpeg subprocess
   ├─ resample  soxr
   ├─ render thread 2048 frames → smstretch.dll → ring buffer (~0.3 s)
   └─ output  sounddevice → PortAudio → WASAPI
smstretch.dll (C++, statically linked libstdc++)
   └─ Signalsmith Stretch (MIT) real-time phase vocoder / pitch shifter
```

- Time-stretch: change the input/output frame ratio (`1/speed`), keeping pitch constant
- Pitch shift: `setTransposeSemitones()`, duration unchanged
- Linked mode: bind the two with `pitch = 12·log2(speed)`
- Export: use the same DSP offline, block by block; writes WAV/FLAC or hands the result to LAME for MP3

## License

- Project code: **MIT** (see `LICENSE`)
- Third-party components and licenses: see `THIRD_PARTY_NOTICES.md`
- Note: PitchLab is an independent project and is not affiliated with any other audio application.

[中文说明](README.md)
