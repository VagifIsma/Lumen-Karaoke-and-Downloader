# Lumen — Karaoke & Media Downloader

[**Download Lumen for Windows x64**](https://github.com/VagifIsma/Lumen-Karaoke-and-Downloader/releases/latest/download/Lumen-Setup.exe) · [**Update an existing installation**](https://github.com/VagifIsma/Lumen-Karaoke-and-Downloader/releases/latest/download/Lumen-Update.exe) · [Release notes and SHA-256](https://github.com/VagifIsma/Lumen-Karaoke-and-Downloader/releases/latest)

**Already have Lumen?** Save recordings, close the party room and exit Lumen. On older versions run **Lumen-Update.exe** once. Starting with 1.5, the installed app checks this repository’s latest stable release at startup. Click **Updates → Update & restart** to apply it. Lumen checks the download size and SHA-256 against the GitHub release metadata, verifies the staged app and restores replaced files on a failed installation. The update reuses the existing Python environment and keeps the library and settings. If the runtime requirements change, use the full installer. Temporary songs expire when the app closes. Neither executable is code-signed.

**Уже установлен Lumen?** Сохраните записи, закройте комнату и приложение. Для перехода со старой версии один раз запустите **Lumen-Update.exe**. Начиная с 1.5, Lumen проверяет обновления при запуске. Нажмите **Обновления → Обновить и перезапустить**. Сохранённые песни и настройки останутся на месте. Временные песни удаляются при закрытии программы.

**First installation**. Open **Lumen-Setup.exe**, click **Install**, then **Launch**. A per-user shortcut opens Lumen later. No manual Python setup is needed. The installer is unsigned. It needs internet access, Windows 10/11 x64, WebView2, .NET Framework 4.8 and approximately 3 GB of available space. It includes uv and downloads an isolated Python 3.12 and pinned CPU dependencies. The first song downloads the models.

**Optional NVIDIA acceleration**. In Karaoke or Stems, use the NVIDIA button to install GPU support once (2.3 GB download, 10 GB free space during installation). A compatible NVIDIA card and driver are required. Demucs separation and Whisper recognition run locally. If GPU processing fails, Lumen retries on the CPU. Switch back with **Use CPU** at any time between songs.

**Create karaoke tracks and download media on Windows.** Demucs separates vocals from the backing track. Whisper recognizes lyrics and times each word. Both AI models run locally after the initial download. Sing solo or invite friends to an online room, play party games and record your performance.

[Quick start](#getting-started) · [Create a karaoke track](#sing-along) · [Online party](#play-from-different-locations) · [Record](#record-and-save) · [Play](#play-a-round) · [Party](#party-on-wi-fi) · [How it works](#how-it-works) · [Original project](https://github.com/rbertinc/youtube-to-mp3)

![Silent demo of the ball landing on each word as the lyrics advance](docs/screenshots/sing-along.gif)

**My contribution** · I added [local word recognition](karaoke.py) and a [browser player](ui/karaoke.html) to [rbertinc’s Lumen](https://github.com/rbertinc/youtube-to-mp3). The player reads the audio clock, so seeking moves the ball and lyrics together. After generation, the HTML page and instrumental work offline.

## Converter and stem separation

A small Windows desktop app that turns YouTube videos and playlists into MP3, WAV or MP4 files. It can also split any song into separate stems (vocals, drums, bass, other) or a karaoke pair (vocals and instrumental) with [Demucs](https://github.com/facebookresearch/demucs). Splitting runs on your NVIDIA GPU when there is one.

![Karaoke library and local audio controls](docs/screenshots/studio.png)

## Original converter screenshots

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

For the source version, install Python 3.12 and run these commands.

```powershell
git clone --branch vagif/karaoke https://github.com/VagifIsma/Lumen-Karaoke-and-Downloader.git
cd Lumen-Karaoke-and-Downloader
.\run.bat
```

The first run takes a while. It creates a `.venv` folder, installs the app's packages, then downloads PyTorch and Demucs (a few GB with the GPU build). Later runs start right away. The first stem split also downloads the Demucs model, about 80 MB.

Regular conversions and stem exports use Downloads by default. You can pick another folder in the app. Karaoke has its own storage controls.

## Sing along

1. Choose a local recording or an authorized single video, select MP3 or WAV and **Karaoke**. Set **Song language** if known, or keep automatic detection. This setting is independent of RU / EN for the interface.
2. Start processing. Select the song language if you know it. **Accurate lyrics** uses Whisper Large v3 Turbo (about 1.6 GB once, enabled by default with NVIDIA acceleration). Turn it off for Whisper Small. Lumen can fall back to Small or a cached Base model if loading fails. New transcriptions show the model in **Edit lyrics**. Yellow lines mark uncertain words for review. Use the timestamp to listen and **Next uncertain line** to jump between them. Existing lyrics and corrections stay intact. The player opens automatically in Zen Browser if installed in its standard Windows location, otherwise in your default browser. The player starts in the desktop interface language.
3. Press play. Use **Edit lyrics** to preview a vocal line, correct recognition errors and save. Replacing a word keeps its cue. Changing the word count redistributes time in the edited part of the line. **Restore original** followed by **Save lyrics** clears corrections. Guests receive updated lyrics. Singing, overlapping voices and long instrumental passages can still affect accuracy.

**Storage**. No separate song folder is created in Downloads. With **Keep in library after closing** enabled, new tracks and timing data stay in one directory under `%LOCALAPPDATA%\Lumen\Library`. Clear the checkbox to use temporary storage. Temporary audio, timings and corrections are removed on normal shutdown. Explicit downloads, model caches and MP4 exports remain. Your choice is remembered for future runs. Existing song folders are left in place. Open them through **Karaoke library** to use the new editor.

### Share a song

Open **Solo · Parts** for a duet or a group of up to six. Give each singer a name. Color and name identify each part, and **Together** marks lines for everyone. The editor pauses playback.

**Auto arrange** rotates soloists at vocal re-entries, pauses and phrase boundaries. Repeated lines are candidates for a shared chorus. This is a suggested arrangement, not voice identification. Use **Split** at a handoff, **Join** to extend a section and the dropdown to match each singer to the recording. Changing group size or choosing Auto arrange rebuilds the parts. **Done** saves the arrangement in this browser when local storage is available.

### Set the stage

Pick Aurora, Starlight or Still. **Photo or video** loads a local image or a browser-compatible video. For a video you have permission to use, save the matching MP4 in Lumen first, then choose it here. The video is muted, loops and follows playback. A dark overlay keeps lyrics legible. Select the file again after reopening the page.

Open older players from **Karaoke library** to use the current interface. Reprocess the source audio for updated recognition.

### Sound, shuffle and clips

- Switch **RU / EN** in the desktop window, player or guest page. Each browser remembers its own choice when local storage is available. Song lyrics stay in their original language.
- In the Lumen player choose **Library → Random song** with at least two playable entries. The current entry is skipped. Save or discard your takes before switching.
- **Sound & FX** changes key by up to six semitones either way and tempo from 75% to 125%. Guests follow the host. The guide vocal follows the key, and scoring compares clean microphone input with the transposed notes.
- Choose **Robot**, **Chipmunk**, **Giant** or **Canyon echo**. Together applies the preset to other singers. In both modes the mix and clip include effects, while the separate Voices track stays clean. Your own mic never feeds back into your speakers.
- For an automatic **1280 × 720 performance clip**, get everyone’s consent and check **Create a video** before choosing **Pitch challenge → Room singers** or a recording input in **Record**. Keep the player visible. The browser draws the title, lyrics, singers and score over an animated background, with the backing and active mics. It does not capture the camera or desktop. End the round or let the song finish. Choose **Listen & save** or **Takes** and download the video (usually WebM in Edge) before leaving the player. **Export MP4** remains a separate karaoke export using the original backing.

### Быстрый старт

Нажмите **RU** в приложении, выберите режим **Караоке** и укажите язык песни. Плеер откроется сам. Снимите галочку **Оставить в библиотеке после выхода**, если хотите сохранить песню только до закрытия Lumen. Для правки распознанных слов используйте **Исправить текст → Сохранить текст**.

Откройте песню и выберите **Звук и эффекты** для смены темпа, тональности и голоса. Для игры через интернет откройте **Комната → Создать онлайн-комнату**, дождитесь ссылки и отправьте её друзьям. Гости выбирают аватар, подключают микрофоны и нажимают **Я готов петь**. Ведущий нажимает **Распределить партии** и выбирает режим в **Соревновании**. Альтернативный вход по восьмизначному коду доступен на временном адресе комнаты. Для записи клипа с согласия всех участников откройте **Соревнование**, отметьте создание клипа и выберите **Участники комнаты**. Скачайте ролик через **Послушать и сохранить** до закрытия вкладки.

## Record and save

Keep Lumen open and use the automatic player or **Karaoke library**. Wear headphones, turn up **Guide vocals** to rehearse and lower it to sing alone. Select **Record**, choose your microphone and grant browser access. Tell everyone before recording. Pause the song to pause recording. Stop recording or let the song finish.

| Record in the player | Review a take |
| --- | --- |
| ![Recording a sample with a virtual mic](docs/screenshots/recording.png) | ![Listen to the mix and voices, then download either version](docs/screenshots/takes.png) |

**Takes** keeps two audio versions and any optional clip in memory. **Voices** contains the active microphones. **Mix** adds the instrumental at playback volume. The guide vocal stays out of the mix. Listen, then use **Save MP3** for a local 192 kbps conversion or download the original browser recording, usually WebM in Edge. Save before switching songs or closing the tab. The original download also works for takes over the 128 MB conversion limit.

### Party games · 1.3

Open **Pitch challenge**. Light bars show the target ahead of the vertical marker. Colored trails show octave-adjusted singing, with a flash for perfect hits. Guests see their own trace. Results include accuracy, best streak, note counts and grades S (95%), A (85%), B (70%), C (50%) and D. A dash means no scored samples.

| Mode | Rules |
| --- | --- |
| Chaos | Each singer cycles through four effects every 15 seconds of song time. Hear them in Together or in the recorded mix. |
| Team battle | Odd and even seats form two teams. The higher mean of individual accuracy scores wins. |
| Memory | Sing with every third word masked. |
| Sudden death | Ten consecutive missed pitch samples eliminate a player from scoring. |
| Roulette | Assign parts at random with advance cues. Original assignments return after the round. |
| Guess the song | With at least two library entries, guess an eight-second instrumental preview. Choose **Reveal answer** to see who got it. Use a library you have permission to share. |
| Blind replay | Ask everyone for permission first. The round records the mix in Blind. Afterward the host can select **Play mix for participants**. The latest replay (up to 64 MB) is held in memory. Guests who confirmed and stayed connected receive a temporary media link. Keep it private. |

**Sound & FX** on the computer and **My sound** on each guest device provide individual effects, input gain, a manual microphone offset (±300 ms) and per-singer monitoring levels. The speaker button mutes a singer only for you. Use headphones, check the level meter and increase the offset if you hear your recorded part late. The host estimates compensation from ping and playback timestamps for the mix and video. Network delays can still be audible live. The clean Voices track is unadjusted.

### Play a round

Choose **Parts** first. **Group voices** estimates which lines sound alike from their vocal spectra and pitch. Different registers, backing vocals or overlapping singers can confuse the grouping. Review the proposed handoffs and shared lines.

Start **Pitch challenge** to play from the beginning. The player compares microphone pitch with the isolated voice at roughly ten samples per second, allowing octave changes. Within half a semitone earns Perfect, within one earns Great, within two earns Good. Larger differences or silence on a scored note count as a Miss. A streak increases the points multiplier every 15 hits up to 4×. The results rank singers by average accuracy, using points to break ties. This is a practice game. Noise and device latency affect the result.

The computer mic scores whoever is assigned to the current part. Everyone receives the same reading on shared passages when using one mic. Use phone mode for separate readings. **Record** also works during a round. Upcoming singers get a three-second cue and the light meter responds to the backing track and successful notes. Choose **Still** to disable the lights.

### Library, queue and video

**Karaoke library** lists saved tracks and indexes older generated folders under the selected save location. The index in `%LOCALAPPDATA%\Lumen\songs.json` stores paths. Keep the song files in place. Choose **Library** in the player to browse, add requests and advance the queue. Queued songs start automatically in order, including requests from phones. Turn off **Play next song automatically** to step through manually. Recordings and game results pause the queue. If the browser blocks audio, press Play. The player remembers your choice of 11 built-in backgrounds for the current browser origin. **Export MP4** renders a 720p H.264 video with the instrumental, waveform, timed lyric highlighting, singer colors and next line. It uses its own layout and excludes microphone takes and custom backgrounds. New tracks export to Downloads. Legacy tracks export `Sing along.mp4` beside the player.

The standalone HTML supports offline lyrics, the guide track with the matching vocals file, and microphone-only recording in browsers that grant access. The library, mixed recording, MP3 conversion, party room and MP4 render require the local app. Regenerate older songs for reference pitch and voice grouping.

### Play from different locations

**Party → Start online room** opens a temporary [Cloudflare Quick Tunnel](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/). The first use downloads cloudflared and verifies its checksum. Keep the Windows app and host tab open while waiting for the QR. The address can take several minutes to become reachable. If activation fails, stop the room and try again.

1. Send **Copy invite** privately to friends or show them the QR. Guests can use different internet connections. They open the link in a browser, enter a name, tap **Join room** and **Start mic**, check the meter and tap **Ready to sing** after the backing loads. Alternatively, open the room’s temporary base address and enter its eight-digit PIN. The PIN requires that address. Wear headphones and keep the tab visible. Tap **Tap to hear the song** if the browser blocks playback.
2. The host can click **Join with computer mic** or just run the room. Allow up to six singers total. Wait for the confirmation check mark and **Mic on**, then choose **Use joined singers**. Adjust **Parts** if needed.
3. Choose **Blind** or **Together**. Press Play for free singing or **Pitch challenge → Room singers** for a scored round with a three-second countdown. Confirm readiness again for each new round. Each device plays the backing locally and follows host play, pause and seek changes. Guests see upcoming lyrics, assignments, scores and final rankings. The game uses the playback position captured with each guest's mic packet to score it. Internet delay is still audible when monitoring voices.
4. After a brief disconnect the guest page retries and the server reserves the slot for 30 seconds. Tap **Start mic** again. Choose **Stop room** when finished.

| Mode | What singers hear |
| --- | --- |
| **Blind** (default) | The backing track. The server sends no live voices to other guests. The host still receives audio for scoring and can record it. |
| **Together** | The backing and the other singers, without playing their own mic back to them. Guests can adjust the volume of other singers. |

The host can switch modes live. In both modes, **Record** can capture all active microphones. Tell everyone before recording. Only share recordings you have permission to share. Anyone with the invite can join. The current instrumental, timed lyrics, library titles, guest names, scores, requests and mic audio travel through Cloudflare. Original vocal tracks and local takes stay private. Guess the song shares a short instrumental preview, and Blind replay can share the selected round mix after the host requests playback. This temporary service depends on Cloudflare availability.

### Party on Wi-Fi

1. On the computer, open **Party → Start room** on a trusted private network. Keep Lumen and the player open. The QR grants access to the current instrumental, lyrics, titles and request queue. Keep it within the group.
2. Up to six guests scan the QR, enter names, choose colors and request songs. Use **Use joined singers** on the computer before editing parts. This rebuilds the assignments.
3. For individual live microphones, the phone browser needs trusted HTTPS. Without it the room runs in queue mode and the computer mic still works. Supply a trusted TLS certificate chain and its matching key as `cert.pem` and `key.pem` in `%LOCALAPPDATA%\Lumen`. Set `LUMEN_TLS_HOST` before launch to a certificate hostname resolving to the computer on the phones. Set `LUMEN_LAN_IP` to select a private IPv4 interface if needed. Keep the key private.
4. With HTTPS, tap **Start mic** on each phone, allow audio capture, then tap **Ready to sing** and keep the page visible. Select **Room singers** in the challenge. The room sends live audio to connected Lumen host players, where it can be scored and recorded. Stop the mics and use **Stop room** when finished.

### Verification

Run `python -m unittest -v` inside the configured environment. For the optional browser check install Playwright there and run `python check_player.py` with Edge installed. It uses temporary files, test tones, virtual microphones and a second loopback browser page. Run `python check_party.py` for an additional host and two-guest round covering audio routing, synchronization, scoring and reconnection. By default these checks use virtual devices on loopback. To route both guest sessions over public HTTPS, run `python check_party.py --online`. It creates a temporary Cloudflare link with generated test signals and simulated microphones only. Physical devices on separate networks still need a manual check.

## How it works

| File | What it does |
| --- | --- |
| `app.py` | Opens the app window ([pywebview](https://pywebview.flowrl.com/)) and connects the UI to the Python code |
| `converter.py` | Downloads and converts with [yt-dlp](https://github.com/yt-dlp/yt-dlp) and FFmpeg, and reports progress |
| `stems.py` | Runs Demucs to split audio into stems |
| `karaoke.py` | Recognizes word timings with faster-whisper and writes a local player |
| `ui/karaoke.html` | Plays the instrumental and animates lyrics from the audio clock |
| `ui/index.html` | The converter and library entry point |
| `analysis_audio.py` | Estimates reference pitch, timbre and energy |
| `studio.py` | Hosts the local player, library, MP3 conversion and optional party room |
| `ui/games.js` | Round rules, countdown, quiz, replay and personal controls |
| `ui/sound.js` | Shared pitch shifting and microphone effects |
| `ui/language.js` | English and Russian interface strings |
| `ui/studio.js` | Handles scoring, microphone mixing, recording and visuals |
| `ui/phone.html` | Lets guests join, request tracks and send live audio |
| `video_export.py` | Renders timed karaoke videos with FFmpeg |
| `run.bat` | Picks a supported Python, sets up the environment, installs packages, and starts the app |

FFmpeg comes from [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg), so you don't need to install it yourself.

## Build the Windows installer

From the repository root run `powershell -File packaging/build.ps1` with the .NET Framework C# compiler available. The output goes to `.venv/release/Lumen-Setup.exe`. Pass `--verify` to the installer to populate a private verification folder beside it and test dependencies without creating shortcuts or uninstall entries.

For each version update `VERSION` in `updater.py` and the version references in `packaging/Setup.cs` together. After verifying the full installer, run `packaging/check_update.ps1 -PreviousVersion 1.3.0` with the previous verified build available under `.venv/release/verification`. This checks rollback and migration in an isolated fixture. Publish `Lumen-Setup.exe`, `Lumen-Update.exe` and `SHA256SUMS.txt` together on a stable GitHub release tagged `vX.Y.Z`. The update package covers app files, UI and verification scripts. A different dependency lock or launcher requires a full installation. Source checkouts still use Git.

## Troubleshooting

- **Setup stopped**. Check the network connection and `%LOCALAPPDATA%\Programs\LumenKaraoke\setup.log`. Reopen the installer to retry. Windows Installed Apps can remove Lumen. Save your songs outside the installation directory.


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
