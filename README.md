# Lumen: YouTube to MP3

A small Windows desktop app that turns YouTube videos and playlists into MP3, WAV or MP4 files. It can also split any song into separate stems (vocals, drums, bass, other) or a karaoke pair (vocals and instrumental) with [Demucs](https://github.com/facebookresearch/demucs). Splitting runs on your NVIDIA GPU when there is one.

![Lumen converting a YouTube video to MP3](docs/screenshots/main.png)

## Screenshots

| Split into stems on the GPU | Karaoke from a local file |
| --- | --- |
| ![Splitting a YouTube video into vocals, drums, bass and other stems](docs/screenshots/stems.png) | ![Splitting a local MP3 into vocals and instrumental](docs/screenshots/karaoke.png) |

| Whole playlists |
| --- |
| ![Converting a 24-video playlist to MP3](docs/screenshots/playlist.png) |

## Features

- **YouTube to MP3, WAV or MP4.** Paste a video or playlist link, pick a format and quality, and convert.
  - MP3: 128, 192 or 320 kbps
  - WAV: 44.1 kHz or 48 kHz
  - MP4: 360p, 720p, 1080p or best available
- **Whole playlists.** Convert every video in a playlist in one go.
- **Stem splitting.** Split a YouTube video or a local audio file (MP3, WAV, FLAC, M4A, OGG and more) into:
  - **Stems:** vocals, drums, bass and other
  - **Karaoke:** vocals and instrumental
- **GPU acceleration.** Uses CUDA on NVIDIA cards and falls back to the CPU otherwise.
- **No setup by hand.** `run.bat` creates the environment and installs everything the first time you run it.

## Requirements

- Windows 10 or 11
- [Python 3.12](https://www.python.org/downloads/) (3.10 or 3.11 also work)
- Optional: an NVIDIA GPU for faster stem splitting

> Stem splitting needs Python 3.10 to 3.12, because PyTorch 2.2 has no builds for newer versions. With a newer Python only, the app still runs, but without stems.

## Getting started

```powershell
git clone https://github.com/rbertinc/youtube-to-mp3.git
cd youtube-to-mp3
.\run.bat
```

The first run takes a while. It creates a `.venv` folder, installs the app's packages, then downloads PyTorch and Demucs (a few GB with the GPU build). Later runs start right away. The first stem split also downloads the Demucs model, about 80 MB.

Files are saved to your Downloads folder by default. You can pick another folder in the app.

## How it works

| File | What it does |
| --- | --- |
| `app.py` | Opens the app window ([pywebview](https://pywebview.flowrl.com/)) and connects the UI to the Python code |
| `converter.py` | Downloads and converts with [yt-dlp](https://github.com/yt-dlp/yt-dlp) and FFmpeg, and reports progress |
| `stems.py` | Runs Demucs to split audio into stems |
| `ui/index.html` | The interface |
| `run.bat` | Picks a supported Python, sets up the environment, installs packages, and starts the app |

FFmpeg comes from [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg), so you don't need to install it yourself.

## Troubleshooting

- **"Stem splitting is not installed on this computer"**: the environment was built with a Python newer than 3.12. Install Python 3.12, delete the `.venv` folder and the `.no_stems` file if there is one, then run `run.bat` again.
- **YouTube downloads stop working**: YouTube changes often. Update yt-dlp:
  ```powershell
  .\.venv\Scripts\python.exe -m pip install -U yt-dlp
  ```
- **Stem splitting fails**: details are written to `demucs.log` in the project folder.

## Legal

Only download or split media you have the right to use. Respect YouTube's Terms of Service and the copyright of the people who made the content.

## License

[MIT](LICENSE)
