# PitchLab

**版本 1.0.6**

[English](README.en.md)

> 界面语言自动跟随系统：中文系统显示中文，其他系统显示英文。测试时可用环境变量 `PITCHLAB_LANG=zh|en` 强制覆盖。

![PitchLab icon](docs/icon.png)

桌面端「变速变调播放器」：实时改变音频的**速度**与**音高**，带播放控制、音高连结、播放列表和文件导出。

- 变速不变调：0.25× ~ 4.00×
- 变调不变速：±24 半音
- 音高连结：速度与音高联动（磁带式，快放升调、慢放降调）
- 播放列表：放入 PitchLab 目录的音频文件自动扫描显示，支持点击切换与上下曲切换
- 导出 WAV / MP3 / FLAC
- 独立实现，MIT 许可，依赖全部为开源许可

![PitchLab](docs/screenshot.png)

## 功能

| 功能 | 说明 |
| --- | --- |
| 打开音频 | 拖拽文件或点「打开」；mp3 / wav / flac / ogg 原生支持，m4a 等可配合 ffmpeg |
| 播放列表 | 将音频文件放入 PitchLab 目录（或子文件夹）即可自动显示在播放列表中；支持实时监控刷新、添加曲目、点击切换与上一曲/下一曲（`PageUp`/`PageDown`） |
| 曲目标签 | 读取内嵌的标题、艺术家与专辑封面；没有标签时回退到文件名 |
| 播放控制 | 空格播放/暂停、←/→ 快退快进 5 秒、进度条拖动、循环播放 |
| 速度 | 0.25× ~ 4.00×，滑杆 / ± 按钮，实时生效 |
| 音高 | ±24 半音，可独立调节 |
| 音高连结 | 打开「连结速度」后速度与音高联动，`pitch = 12·log2(speed)` |
| 导出 | 把当前速度/音高渲染成 WAV / MP3（320 kbps）/ FLAC，带进度与取消；自动补偿处理延迟，并在必要时整段留峰值余量以避免削波（不改音色） |
| 音量 | 底部滑杆 |

快捷键：`空格` 播放/暂停 · `←`/`→` 快退/快进 5 秒 · `PageUp`/`PageDown` 上一曲/下一曲 · `Ctrl+O` 打开文件。

## 下载

从 Releases 下载 `PitchLab-win64.zip`，解压后双击 `PitchLab.exe`。
onedir 结构（不是单文件），这样 LGPL 库（Qt、libsndfile 等）以独立 DLL 形式存在，符合 LGPL 对「可替换」的要求，详见 `THIRD_PARTY_NOTICES.md`。

## 命令行

```powershell
PitchLab.exe --version                              # 打印版本号
PitchLab.exe --export "in.mp3" "out.mp3" 1.25 -5    # 导出（速度、半音）
PitchLab.exe --selftest "in.wav"                    # 无窗口自检
PitchLab.exe --dump-ui "in.wav" ui.png              # 离屏截图
```

## 从源码构建

需要：Python 3.10+、MinGW-w64 g++（只有重编 DLL 时才需要）。

```powershell
pip install -r requirements.txt

# 1) DSP DLL（已提交编译好的 native/smstretch.dll，可跳过）
cd native
set MINGW_BIN=C:\path\to\mingw64\bin
build.cmd

# 2) 打包
cd ..
python tools\make_icon.py
python -m PyInstaller --noconfirm --clean app.spec
# -> dist\PitchLab\PitchLab.exe
```

## 测试（全部用合成音频，不含任何第三方音源）

```powershell
python src\tests\test_dsp.py        # 变速/变调的频率与时长精度
python src\tests\test_engine.py     # 播放/seek/变速/暂停/循环/结束
python src\tests\test_export.py     # WAV/MP3 导出与取消
python src\tests\test_export_timing.py  # 延迟补偿、尾部补齐与防削波
python src\tests\test_metadata.py   # ID3/专辑封面元数据与回退
python src\tests\test_ui_load.py    # 快速连续打开文件的加载竞态（离屏）
python src\tests\test_ui_export.py  # 界面导出路径（离屏）
python src\tests\test_playlist.py   # 播放列表目录扫描、动态刷新与切歌测试（离屏）
```

`test_engine.py` 需要系统有可用的音频输出设备；没有设备时会自动跳过。

## 演示曲

`demo/minuet_in_g_bwv_anh_114.mid` 是公有领域的《G 大调小步舞曲》
（BWV Anh. 114，传统归于 J. S. Bach，实为 Christian Petzold 所作），
谱面来自 [Mutopia Project](https://www.mutopiaproject.org/)（Public Domain），速度调整为 120 BPM。

`demo/` 下的 MP3 用 Windows 自带的 **Microsoft GS Wavetable Synth** 渲染，不含任何外部音源；
音频文件未提交到 git（见 `.gitignore`），Release 里有同一版本。

## 架构

```
PySide6 GUI
   │
   ▼
PlayerEngine (Python)
   ├─ 解码  soundfile / libsndfile 或 ffmpeg 子进程
   ├─ 重采样 soxr
   ├─ 渲染线程 2048 帧 → smstretch.dll → 环形缓冲（约 0.3 s）
   └─ 输出  sounddevice → PortAudio → WASAPI
smstretch.dll (C++，静态链接 libstdc++)
   └─ Signalsmith Stretch (MIT) 实时相位声码器 / 移调
```

- 变速：改变输入/输出帧数比（`1/speed`），音高不变
- 变调：`setTransposeSemitones()`，时长不变
- 连结：把两者按 `pitch = 12·log2(speed)` 绑定
- 导出：离线用同一个 DSP，逐块渲染后写 WAV/FLAC 或交给 LAME 编码 MP3

## 许可

- 本项目代码：**MIT**（见 `LICENSE`）
- 第三方组件与许可证：见 `THIRD_PARTY_NOTICES.md`
- 说明：PitchLab 是独立项目，与任何其他音频软件没有关联。
