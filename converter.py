import os
import re
import shutil
import tempfile
import threading
from pathlib import Path
from typing import Any, Optional

import yt_dlp

from stems import StemSeparator, convert_audio, ensure_ffmpeg_shim, probe_device

YOUTUBE_RE = re.compile(
    r"(https?://)?(www\.|m\.|music\.)?"
    r"(youtube\.com|youtu\.be)/"
    r"(watch\?v=|shorts/|embed/|playlist\?list=|live/)?[\w\-]{5,}",
    re.IGNORECASE,
)


def is_youtube_url(url: str) -> bool:
    text = (url or "").strip()
    if not text:
        return False
    if "youtube.com" in text.lower() or "youtu.be" in text.lower():
        return True
    return bool(YOUTUBE_RE.search(text))


def format_duration(seconds: Any) -> str:
    try:
        total = int(float(seconds))
    except (TypeError, ValueError):
        return ""
    if total < 0:
        return ""
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def friendly_error(exc: BaseException) -> str:
    msg = str(exc).strip() or exc.__class__.__name__
    lowered = msg.lower()
    if "private video" in lowered:
        return "This video is private."
    if "video unavailable" in lowered or "content isn't available" in lowered:
        return "This video is unavailable."
    if "age-restricted" in lowered or "sign in to confirm" in lowered:
        return "This video is age-restricted and cannot be converted here."
    if "ffmpeg" in lowered:
        return "Conversion failed. FFmpeg could not process this file."
    if "cancelled" in lowered:
        return "Cancelled."
    if "stem tools" in lowered or "no module named 'demucs'" in lowered or "no module named 'torch'" in lowered:
        return "Stem tools are not installed yet. Close the app and run run.bat again."
    if "http error 404" in lowered or "unable to download webpage" in lowered:
        return "YouTube could not be reached for this link. Check the URL and your connection."
    if "unsupported url" in lowered:
        return "That does not look like a supported YouTube URL."
    # Keep the UI tidy — yt-dlp errors can be very long.
    first_line = msg.splitlines()[0]
    return first_line[:240]


def resolve_ffmpeg() -> str:
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


class Converter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._busy = False
        self._ffmpeg = ""
        self.separator = StemSeparator()
        self.progress: dict[str, Any] = self._idle_progress()

    def _idle_progress(self) -> dict[str, Any]:
        return {
            "status": "idle",
            "percent": 0,
            "text": "",
            "filename": "",
            "index": 0,
            "total": 0,
            "error": "",
            "output_dir": "",
        }

    def get_progress(self) -> dict[str, Any]:
        with self._lock:
            return dict(self.progress)

    def _set_progress(self, **kwargs: Any) -> None:
        with self._lock:
            self.progress.update(kwargs)

    def cancel(self) -> dict[str, Any]:
        self._cancel.set()
        self.separator.cancel()
        self._set_progress(text="Cancelling…")
        return {"ok": True}

    def ensure_tools(self) -> dict[str, Any]:
        try:
            self._ffmpeg = resolve_ffmpeg()
            ensure_ffmpeg_shim(self._ffmpeg)
        except Exception as exc:
            return {"ok": False, "error": f"Could not load FFmpeg: {exc}"}
        stems = probe_device()
        return {
            "ok": True,
            "ffmpeg": self._ffmpeg,
            "stems_ok": bool(stems.get("ok")),
            "device": stems.get("device") or "cpu",
            "device_name": stems.get("device_name") or "CPU",
        }

    def fetch_info(self, url: str) -> dict[str, Any]:
        url = (url or "").strip()
        if not is_youtube_url(url):
            return {"ok": False, "error": "Paste a full YouTube video or playlist link."}

        if not self._ffmpeg:
            tools = self.ensure_tools()
            if not tools["ok"]:
                return tools

        try:
            info = self._extract(url, flat=True)
        except Exception as exc:
            return {"ok": False, "error": friendly_error(exc)}

        kind = info.get("_type") or "video"
        has_playlist = kind == "playlist" or bool(info.get("playlist_count"))
        is_playlist_page = "list=" in url and "/playlist" in url.split("?")[0]
        entries = [e for e in (info.get("entries") or []) if e]

        title = info.get("title") or "YouTube video"
        channel = info.get("uploader") or info.get("channel") or info.get("playlist_uploader") or ""
        duration = format_duration(info.get("duration"))
        thumbnail = _best_thumbnail(info)
        video_id = info.get("id") or ""
        playlist_title = ""
        playlist_count = 0

        if kind == "playlist":
            playlist_title = title
            playlist_count = info.get("playlist_count") or len(entries)
            first = entries[0] if entries else {}
            # Prefer the specific video if the URL points at one.
            video = self._video_from_watch_url(url)
            if video:
                title = video.get("title") or first.get("title") or title
                channel = video.get("uploader") or video.get("channel") or channel
                duration = format_duration(video.get("duration")) or duration
                thumbnail = _best_thumbnail(video) or thumbnail
                video_id = video.get("id") or video_id
            else:
                title = first.get("title") or title
                channel = first.get("uploader") or first.get("channel") or channel
                duration = format_duration(first.get("duration"))
                thumbnail = _best_thumbnail(first) or thumbnail
                video_id = first.get("id") or video_id
                if not thumbnail and video_id:
                    thumbnail = f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
        else:
            playlist_title = info.get("playlist_title") or ""
            playlist_count = int(info.get("playlist_count") or 0)
            has_playlist = bool(playlist_title) or "list=" in url
            if not thumbnail and video_id:
                thumbnail = f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"

        return {
            "ok": True,
            "kind": "playlist" if kind == "playlist" else "video",
            "title": title,
            "channel": channel,
            "duration": duration,
            "thumbnail": thumbnail or "",
            "id": video_id,
            "webpage_url": info.get("webpage_url") or url,
            "has_playlist": bool(has_playlist or is_playlist_page),
            "playlist_title": playlist_title,
            "playlist_count": int(playlist_count or 0),
            "default_playlist": bool(is_playlist_page),
        }

    def start_download(
        self,
        url: str,
        fmt: str,
        quality: str,
        folder: str,
        download_playlist: bool,
        audio_mode: str = "one",
    ) -> dict[str, Any]:
        url = (url or "").strip()
        folder = (folder or "").strip()
        fmt = (fmt or "mp3").lower()
        quality = (quality or "").strip()
        audio_mode = (audio_mode or "one").lower()

        if self._busy:
            return {"ok": False, "error": "A conversion is already running."}
        if not is_youtube_url(url):
            return {"ok": False, "error": "Paste a full YouTube video or playlist link."}
        if fmt not in {"mp3", "wav", "mp4"}:
            return {"ok": False, "error": "Choose MP3, WAV, or MP4."}
        if audio_mode not in {"one", "stems", "karaoke"}:
            return {"ok": False, "error": "Choose one file, stems, or karaoke."}
        if audio_mode != "one" and fmt == "mp4":
            return {"ok": False, "error": "Stems are available for MP3 and WAV, not MP4."}
        if not folder:
            folder = os.path.join(os.path.expanduser("~"), "Downloads")
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as exc:
            return {"ok": False, "error": f"Could not use that folder: {exc}"}

        if not self._ffmpeg:
            tools = self.ensure_tools()
            if not tools["ok"]:
                return tools
        if audio_mode != "one":
            stems = probe_device()
            if not stems.get("ok"):
                return {
                    "ok": False,
                    "error": "Stem tools are not installed yet. Close the app and run run.bat again.",
                }

        self._cancel.clear()
        self._busy = True
        self._set_progress(
            status="downloading",
            percent=0,
            text="Starting…",
            filename="",
            index=0,
            total=0,
            error="",
            output_dir=folder,
            karaoke_format=fmt if audio_mode == "karaoke" else None,
        )

        thread = threading.Thread(
            target=self._run_download,
            args=(url, fmt, quality, folder, bool(download_playlist), audio_mode),
            daemon=True,
        )
        thread.start()
        return {"ok": True}

    def start_local(
        self,
        path: str,
        fmt: str,
        quality: str,
        folder: str,
        audio_mode: str = "stems",
    ) -> dict[str, Any]:
        path = (path or "").strip()
        folder = (folder or "").strip()
        fmt = (fmt or "mp3").lower()
        quality = (quality or "").strip()
        audio_mode = (audio_mode or "stems").lower()

        if self._busy:
            return {"ok": False, "error": "A conversion is already running."}
        if not path or not os.path.isfile(path):
            return {"ok": False, "error": "Choose an audio file from your computer."}
        if Path(path).suffix.lower() not in AUDIO_EXTS:
            return {"ok": False, "error": "Use an audio file such as MP3, WAV, FLAC, or M4A."}
        if fmt not in {"mp3", "wav"}:
            return {"ok": False, "error": "Local files can be saved as MP3 or WAV."}
        if audio_mode not in {"one", "stems", "karaoke"}:
            return {"ok": False, "error": "Choose one file, stems, or karaoke."}
        if not folder:
            folder = os.path.join(os.path.expanduser("~"), "Downloads")
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as exc:
            return {"ok": False, "error": f"Could not use that folder: {exc}"}

        if not self._ffmpeg:
            tools = self.ensure_tools()
            if not tools["ok"]:
                return tools
        if audio_mode != "one":
            stems = probe_device()
            if not stems.get("ok"):
                return {
                    "ok": False,
                    "error": "Stem tools are not installed yet. Close the app and run run.bat again.",
                }

        self._cancel.clear()
        self._busy = True
        self._set_progress(
            status="separating" if audio_mode != "one" else "converting",
            percent=0,
            text="Starting…",
            filename=os.path.basename(path),
            index=0,
            total=0,
            error="",
            output_dir=folder,
            karaoke_format=fmt if audio_mode == "karaoke" else None,
        )
        thread = threading.Thread(
            target=self._run_local,
            args=(path, fmt, quality, folder, audio_mode),
            daemon=True,
        )
        thread.start()
        return {"ok": True}

    def _video_from_watch_url(self, url: str) -> Optional[dict[str, Any]]:
        if "watch?v=" not in url and "youtu.be/" not in url and "/shorts/" not in url:
            return None
        try:
            return self._extract(url, flat=False, noplaylist=True)
        except Exception:
            return None

    def _extract(self, url: str, flat: bool, noplaylist: bool = False) -> dict[str, Any]:
        opts: dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "noplaylist": noplaylist,
            "extract_flat": "in_playlist" if flat else False,
            "ffmpeg_location": self._ffmpeg or None,
        }
        with yt_dlp.YoutubeDL(_clean_opts(opts)) as ydl:
            info = ydl.extract_info(url, download=False)
        if not info:
            raise RuntimeError("No information was returned for that link.")
        return info

    def _run_download(
        self,
        url: str,
        fmt: str,
        quality: str,
        folder: str,
        download_playlist: bool,
        audio_mode: str,
    ) -> None:
        work_dir = None
        want_stems = audio_mode in {"stems", "karaoke"}
        try:
            target_folder = folder
            target_fmt = fmt
            target_quality = quality
            if want_stems:
                download_playlist = False
                work_dir = tempfile.mkdtemp(prefix="lumen_mix_")
                target_folder = work_dir
                target_fmt = "wav"
                target_quality = "44100"
            opts = self._ydl_opts(target_fmt, target_quality, target_folder, download_playlist)
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([url])
            if self._cancel.is_set():
                self._set_progress(status="idle", text="Cancelled", percent=0)
                return
            if want_stems:
                mix = _first_audio(work_dir or folder)
                self._set_progress(status="separating", percent=8, text="Preparing stems", filename=os.path.basename(mix))
                out_dir = self.separator.separate(
                    mix,
                    folder,
                    audio_mode,
                    fmt,
                    quality,
                    self._ffmpeg,
                    self._cancel.is_set,
                    self._set_progress,
                )
                self._set_progress(status="done", percent=100, text="Saved", error="", output_dir=out_dir)
            else:
                self._set_progress(status="done", percent=100, text="Saved", error="")
        except Exception as exc:
            if self._cancel.is_set() or "cancelled" in str(exc).lower():
                self._set_progress(status="idle", text="Cancelled", percent=0, error="")
            else:
                self._set_progress(
                    status="error",
                    text="Could not convert",
                    error=friendly_error(exc),
                )
        finally:
            if work_dir:
                shutil.rmtree(work_dir, ignore_errors=True)
            self._busy = False

    def _run_local(
        self,
        path: str,
        fmt: str,
        quality: str,
        folder: str,
        audio_mode: str,
    ) -> None:
        try:
            if audio_mode == "one":
                self._set_progress(status="converting", text="Writing file", percent=30)
                dest = convert_audio(path, folder, fmt, quality, self._ffmpeg)
                if self._cancel.is_set():
                    self._set_progress(status="idle", text="Cancelled", percent=0)
                    return
                self._set_progress(
                    status="done",
                    percent=100,
                    text="Saved",
                    filename=os.path.basename(dest),
                    output_dir=folder,
                )
                return
            self.separator.separate(
                path,
                folder,
                audio_mode,
                fmt,
                quality,
                self._ffmpeg,
                self._cancel.is_set,
                self._set_progress,
            )
        except Exception as exc:
            if self._cancel.is_set() or "cancelled" in str(exc).lower():
                self._set_progress(status="idle", text="Cancelled", percent=0, error="")
            else:
                self._set_progress(
                    status="error",
                    text="Could not split",
                    error=friendly_error(exc),
                )
        finally:
            self._busy = False

    def _ydl_opts(
        self,
        fmt: str,
        quality: str,
        folder: str,
        download_playlist: bool,
    ) -> dict[str, Any]:
        if download_playlist:
            outtmpl = os.path.join(
                folder,
                "%(playlist_title,title)s",
                "%(playlist_index)03d - %(title).120B [%(id)s].%(ext)s",
            )
        else:
            outtmpl = os.path.join(folder, "%(title).150B [%(id)s].%(ext)s")

        opts: dict[str, Any] = {
            "outtmpl": outtmpl,
            "windowsfilenames": True,
            "noprogress": True,
            "quiet": True,
            "no_warnings": True,
            "ffmpeg_location": self._ffmpeg,
            "progress_hooks": [self._hook],
            "postprocessor_hooks": [self._pp_hook],
            "noplaylist": not download_playlist,
            "ignoreerrors": True if download_playlist else False,
            "overwrites": False,
            "retries": 3,
            "fragment_retries": 3,
        }

        if fmt == "mp3":
            bitrate = quality if quality in {"128", "192", "320"} else "192"
            opts["format"] = "bestaudio/best"
            opts["postprocessors"] = [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": bitrate,
                },
                {"key": "FFmpegMetadata", "add_metadata": True},
            ]
        elif fmt == "wav":
            rate = "48000" if quality == "48000" else "44100"
            opts["format"] = "bestaudio/best"
            opts["postprocessors"] = [
                {"key": "FFmpegExtractAudio", "preferredcodec": "wav"},
                {"key": "FFmpegMetadata", "add_metadata": True},
            ]
            opts["postprocessor_args"] = {"ffmpeg": ["-ar", rate, "-acodec", "pcm_s16le"]}
        else:
            height = _mp4_height(quality)
            if height:
                opts["format"] = (
                    f"bestvideo[height<={height}][ext=mp4]+bestaudio[ext=m4a]/"
                    f"bestvideo[height<={height}]+bestaudio/"
                    f"best[height<={height}][ext=mp4]/"
                    f"best[height<={height}]"
                )
            else:
                opts["format"] = "bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best"
            opts["merge_output_format"] = "mp4"
            opts["postprocessors"] = [{"key": "FFmpegMetadata", "add_metadata": True}]

        return _clean_opts(opts)

    def _hook(self, data: dict[str, Any]) -> None:
        if self._cancel.is_set():
            raise yt_dlp.utils.DownloadError("Cancelled")

        status = data.get("status")
        info = data.get("info_dict") or {}
        filename = os.path.basename(data.get("filename") or info.get("title") or "")
        index = int(info.get("playlist_index") or 0)
        total = int(info.get("n_entries") or info.get("playlist_count") or 0)

        if status == "downloading":
            total_bytes = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
            downloaded = data.get("downloaded_bytes") or 0
            percent = 0
            if total_bytes:
                percent = max(0, min(100, downloaded / total_bytes * 100))
            elif data.get("_percent_str"):
                try:
                    percent = float(str(data["_percent_str"]).replace("%", "").strip())
                except ValueError:
                    percent = 0
            text = "Downloading"
            if index and total:
                text = f"Downloading {index} of {total}"
            self._set_progress(
                status="downloading",
                percent=round(percent, 1),
                text=text,
                filename=filename,
                index=index,
                total=total,
            )
        elif status == "finished":
            text = "Processing"
            if index and total:
                text = f"Processing {index} of {total}"
            self._set_progress(
                status="converting",
                percent=100 if not total else round(index / total * 100, 1),
                text=text,
                filename=filename,
                index=index,
                total=total,
            )

    def _pp_hook(self, data: dict[str, Any]) -> None:
        if self._cancel.is_set():
            raise yt_dlp.utils.DownloadError("Cancelled")
        if data.get("status") != "started":
            return
        name = (data.get("postprocessor") or "FFmpeg").replace("FFmpeg", "").strip() or "file"
        self._set_progress(status="converting", text=f"Writing {name.lower()}", percent=95)


def _best_thumbnail(info: Optional[dict[str, Any]]) -> str:
    if not info:
        return ""
    if info.get("thumbnail"):
        return str(info["thumbnail"])
    thumbs = info.get("thumbnails") or []
    if thumbs:
        best = max(thumbs, key=lambda t: (t.get("height") or 0, t.get("width") or 0))
        return str(best.get("url") or "")
    return ""


AUDIO_EXTS = {
    ".mp3",
    ".wav",
    ".flac",
    ".m4a",
    ".aac",
    ".ogg",
    ".opus",
    ".wma",
    ".aiff",
    ".aif",
    ".webm",
}


def _first_audio(folder: str) -> str:
    found: list[str] = []
    for root, _, names in os.walk(folder):
        for name in names:
            path = os.path.join(root, name)
            if Path(path).suffix.lower() in AUDIO_EXTS and not name.endswith(".part"):
                found.append(path)
    if not found:
        raise RuntimeError("The download finished but no audio file was found.")
    found.sort(key=lambda item: os.path.getmtime(item), reverse=True)
    return found[0]


def _mp4_height(quality: str) -> Optional[int]:
    mapping = {"360": 360, "720": 720, "1080": 1080}
    return mapping.get(quality)


def _clean_opts(opts: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in opts.items() if value is not None}
