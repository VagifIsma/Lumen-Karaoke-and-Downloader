"""Installer smoke test. No media, network calls or model downloads required."""

import sys
from pathlib import Path
from importlib import import_module

for package in (
    "app",
    "updater",
    "accelerator",
    "studio",
    "webview",
    "torch",
    "torchaudio",
    "demucs",
    "av",
    "analysis_audio",
    "faster_whisper",
    "imageio_ffmpeg",
    "clr",
):
    import_module(package)
from karaoke import render_player
import imageio_ffmpeg

if not Path(imageio_ffmpeg.get_ffmpeg_exe()).is_file():
    sys.exit("Missing FFmpeg")
if "Pitch challenge" not in render_player(Path.cwd(), "wav", [[0, 1, "Test"]]):
    sys.exit("Missing player")
print("Lumen installation verified.")
