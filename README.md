# Lumen · Sing along

**Turn a recording into a karaoke player on Windows.** Separate the vocals, play the instrumental and follow a bouncing ball from word to word. See the next two lines and who sings them before they scroll into place.

[Quick start](#getting-started) · [Create a karaoke track](#sing-along) · [How it works](#how-it-works) · [Original project](https://github.com/rbertinc/youtube-to-mp3)

![Silent demo of the ball landing on each word as the lyrics advance](docs/screenshots/sing-along.gif)

**My contribution** · I added [local word recognition](karaoke.py) and a [browser player](ui/karaoke.html) to [rbertinc’s Lumen](https://github.com/rbertinc/youtube-to-mp3). The player reads the audio clock, so seeking moves the ball and lyrics together. After generation, the HTML page and instrumental work offline.

## Converter and stem separation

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
git clone --branch vagif/karaoke https://github.com/VagifIsma/youtube-to-mp3.git
cd youtube-to-mp3
.\run.bat
```

The first run takes a while. It creates a `.venv` folder, installs the app's packages, then downloads PyTorch and Demucs (a few GB with the GPU build). Later runs start right away. The first stem split also downloads the Demucs model, about 80 MB.

Files are saved to your Downloads folder by default. You can pick another folder in the app.

## Sing along

1. Choose a local recording or an authorized single video, select MP3 or WAV and **Karaoke**, then start the split.
2. Click **Sing along** in the completion banner. The first use downloads the multilingual Whisper base model (about 150 MB). Recognition runs locally on the CPU using the isolated vocals. Cancel stops recognition and keeps both tracks.
3. Press play in the browser. The ball follows the words over the instrumental. Seek with the audio controls, go full screen or adjust the lyrics by 0.1 seconds per click.

Reopen `Sing along (mp3).html` or `Sing along (wav).html` offline. Keep the matching instrumental beside it. The page contains the recognized words and timings. Generating again in the same folder replaces that format's page. Singing, overlapping voices and long instrumental passages can lead to missed or incorrect words and timing drift.

### Share a song

Open **Solo · Parts** for a duet or a group of up to six. Give each singer a name. Color and name identify each part, and **Together** marks lines for everyone. The editor pauses playback.

**Auto arrange** rotates soloists at vocal re-entries, pauses and phrase boundaries. Repeated lines are candidates for a shared chorus. This is a suggested arrangement, not voice identification. Use **Split** at a handoff, **Join** to extend a section and the dropdown to match each singer to the recording. Changing group size or choosing Auto arrange rebuilds the parts. **Done** saves the arrangement in this browser when local storage is available.

### Set the stage

Pick Aurora, Starlight or Still. **Photo or video** loads a local image or a browser-compatible video. For a video you have permission to use, save the matching MP4 in Lumen first, then choose it here. The video is muted, loops and follows playback. A dark overlay keeps lyrics legible. Select the file again after reopening the page.

Regenerate older players with **Sing along** to get the new controls.

## How it works

| File | What it does |
| --- | --- |
| `app.py` | Opens the app window ([pywebview](https://pywebview.flowrl.com/)) and connects the UI to the Python code |
| `converter.py` | Downloads and converts with [yt-dlp](https://github.com/yt-dlp/yt-dlp) and FFmpeg, and reports progress |
| `stems.py` | Runs Demucs to split audio into stems |
| `karaoke.py` | Recognizes word timings with faster-whisper and writes a local player |
| `ui/karaoke.html` | Plays the instrumental and animates lyrics from the audio clock |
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
