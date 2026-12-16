# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec: onedir build (LGPL-friendly, libraries stay replaceable)."""
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

datas = []
datas += [("src/assets/icon.png", "assets")]
datas += [
    ("LICENSE", "."),
    ("THIRD_PARTY_NOTICES.md", "."),
    ("THIRD_PARTY_LICENSES", "THIRD_PARTY_LICENSES"),
]
binaries = [("native/smstretch.dll", ".")]
datas += collect_data_files("_sounddevice_data")
binaries += collect_dynamic_libs("_sounddevice_data")
binaries += collect_dynamic_libs("soxr")

hiddenimports = [
    "sounddevice",
    "soundfile",
    "soxr",
    "_sounddevice_data",
    "lameenc",
    "exporter",
    "stretch",
    "engine",
    "theme",
    "ui",
    "metadata",
    "version",
    "tinytag",
]

a = Analysis(
    ["src/main.py"],
    pathex=["src"],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "imageio_ffmpeg", "matplotlib", "scipy", "pandas"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PitchLab",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon="build/app.ico",
    version="file_version_info.txt",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="PitchLab",
)
