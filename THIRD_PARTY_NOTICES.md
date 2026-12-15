# Third-Party Notices

PitchLab's own source code is licensed under the **MIT License** (see `LICENSE`).
It uses the following third-party components. Their licenses remain in effect.

| Component | License | Used for | Where |
| --- | --- | --- | --- |
| Signalsmith Stretch | MIT | Time-stretch / pitch-shift DSP (header-only C++) | `native/signalsmith-stretch.h` |
| signalsmith-linear | MIT | FFT / STFT helpers used by Signalsmith Stretch | `native/signalsmith-linear/` |
| PySide6 (Qt for Python) | LGPL-3.0 | GUI toolkit | Python package, bundled as DLLs |
| libsndfile | LGPL-2.1 | Audio decoding/encoding (via `soundfile`) | bundled DLL |
| LAME | LGPL-2.1 | MP3 encoding (via `lameenc`) | bundled extension module |
| libsoxr | LGPL-2.1 | Sample-rate conversion (via `soxr`) | bundled DLL |
| PortAudio | MIT | Audio output (via `sounddevice`) | bundled DLL |
| NumPy | BSD-3-Clause | Numeric arrays | bundled package |
| python-sounddevice | MIT | PortAudio binding | Python package |
| python-soundfile | BSD-3-Clause | libsndfile binding | Python package |
| TinyTag | MIT | Embedded title / artist / cover-art metadata | Python package |
| PyInstaller | GPL-2.0 with bootloader exception | Packaging | build-time only |

Optional: FFmpeg (not bundled) can be placed next to the executable to decode
formats libsndfile does not handle (m4a/aac/opus). Its license depends on the
build you use.

## License texts

- Signalsmith Stretch: `native/LICENSE-signalsmith-stretch.txt`
- signalsmith-linear: `native/LICENSE-signalsmith-linear.txt`
- Qt / PySide6 (LGPLv3): https://www.qt.io/licensing/open-source-lgpl-obligations
- libsndfile (LGPL-2.1): https://github.com/libsndfile/libsndfile/blob/master/COPYING
- LAME (LGPL-2.1): https://lame.sourceforge.io/license.txt
- libsoxr (LGPL-2.1): https://sourceforge.net/p/soxr/code/ci/master/tree/COPYING
- PortAudio (MIT): https://www.portaudio.com/license.html
- NumPy (BSD-3-Clause): https://numpy.org/doc/stable/license.html
- TinyTag (MIT): `THIRD_PARTY_LICENSES/tinytag.txt`

## LGPL compliance note

Qt (PySide6), libsndfile, LAME and libsoxr are LGPL libraries. The release
build is shipped **on directory** (`dist/PitchLab/`) with these libraries as
separate DLLs / extension modules, so they can be replaced by the user.
If you repackage PitchLab as a single-file executable you are responsible for
providing a way to relink or replace those libraries.

## Non-affiliation

PitchLab is an independent project. It is not affiliated with, endorsed by, or
derived from the code or assets of any other audio application.
