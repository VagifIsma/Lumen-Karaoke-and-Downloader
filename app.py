from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import tempfile
import threading
import webbrowser
from pathlib import Path
from typing import Any, Optional

import webview

import accelerator
import updater
from converter import Converter
from karaoke import Karaoke


def default_download_dir() -> str:
    home = os.path.expanduser("~")
    downloads = os.path.join(home, "Downloads")
    return downloads if os.path.isdir(downloads) else home


def hide_console() -> None:
    if sys.platform != "win32":
        return
    try:
        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, 0)
    except Exception:
        pass


class Api:
    def __init__(self) -> None:
        self.converter = Converter()
        self.converter.separator.flat_karaoke = True
        self._data = Path(os.getenv("LOCALAPPDATA", Path.home())) / "Lumen"
        self._session = tempfile.TemporaryDirectory(prefix="lumen_session_", ignore_cleanup_errors=True)
        self._work = Path(self._session.name) / "work"
        self._pending = None
        self._opening = threading.Lock()
        self._update_lock = threading.Lock()
        self._karaoke = Karaoke()
        self._studio = None
        self._studio_lock = threading.Lock()
        self.folder = default_download_dir()
        self._window: Optional[Any] = None

    def set_window(self, window: webview.Window) -> None:
        self._window = window

    def ready(self) -> dict:
        tools = self.converter.ensure_tools()
        tools["folder"] = self.folder
        tools["version"] = updater.VERSION
        tools["gpu_available"] = accelerator.available()
        tools["gpu_enabled"] = bool(accelerator.device())
        tools["gpu_installed"] = bool(accelerator.device(ignore_disabled=True))
        tools["installed"] = updater.installed()
        tools["keep"] = not (self._data / "session-only").exists()
        try:
            tools["language"] = (self._data / "language.txt").read_text().strip()
        except OSError:
            pass
        return tools

    def set_gpu(self, enabled):
        if not self._update_lock.acquire(blocking=False):
            return {"error": "busy"}
        try:
            if self.converter._busy or self._opening.locked():
                return {"error": "busy"}
            off = accelerator.PACK / "disabled"
            if enabled:
                name = accelerator.device(ignore_disabled=True) or accelerator.install()
                off.unlink(missing_ok=True)
            elif accelerator.device(ignore_disabled=True):
                off.touch()
                name = "CPU"
            else:
                return {"error": "unavailable"}
            return {"name": name}
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            return {"error": "space" if str(exc) == "Space" else "unavailable"}
        finally:
            self._update_lock.release()

    def check_update(self):
        if not updater.installed():
            return {"error": "source"}
        try:
            available = updater.latest()
            return {"version": available["version"], "size": available["size"]} if available else {}
        except (OSError, ValueError, KeyError, TypeError):
            return {"error": "offline"}

    def install_update(self, version):
        if not self._window or not self._update_lock.acquire(blocking=False):
            return {"error": "busy"}
        try:
            if (self.converter._busy or self._opening.locked()
                    or self._studio and (self._studio.room or self._studio.exporting)):
                return {"error": "busy"}
            updater.start_update(version)
            # Let the bridge return before tearing down the window and player.
            threading.Timer(0.5, self.close).start()
            return {"ok": True}
        except (OSError, ValueError, KeyError, TypeError):
            return {"error": "failed"}
        finally:
            self._update_lock.release()

    def set_language(self, language):
        if language in ("en", "ru"):
            self._data.mkdir(parents=True, exist_ok=True)
            (self._data / "language.txt").write_text(language, encoding="ascii")

    def _target(self, mode):
        if mode != "karaoke":
            return self.folder
        self._pending = None
        return str(self._work)

    def fetch_info(self, url: str) -> dict:
        return self.converter.fetch_info(url)

    def start_download(
        self,
        url: str,
        fmt: str,
        quality: str,
        folder: str,
        download_playlist: bool,
        audio_mode: str = "one",
    ) -> dict:
        if folder:
            self.folder = folder
        return self.converter.start_download(
            url, fmt, quality, self._target(audio_mode), download_playlist, audio_mode
        )

    def start_local(
        self,
        path: str,
        fmt: str,
        quality: str,
        folder: str,
        audio_mode: str = "stems",
    ) -> dict:
        if folder:
            self.folder = folder
        return self.converter.start_local(path, fmt, quality, self._target(audio_mode), audio_mode)

    def pick_audio(self) -> dict:
        if not self._window:
            return {"ok": False}
        result = self._window.create_file_dialog(
            webview.FileDialog.OPEN,
            directory=self.folder,
            file_types=("Audio (*.mp3;*.wav;*.flac;*.m4a;*.ogg;*.aac;*.wma;*.aiff;*.opus)",),
        )
        if not result:
            return {"ok": False}
        chosen = result[0] if isinstance(result, (list, tuple)) else result
        if not chosen:
            return {"ok": False}
        return {"ok": True, "path": chosen, "name": os.path.basename(chosen)}

    def get_progress(self) -> dict:
        return self.converter.get_progress()

    def _open_studio(self, folder, language=None):
        from studio import Studio
        with self._studio_lock:
            if self._studio is None:
                self._studio = Studio(self._data)
            return self._studio.open(folder, language)

    def library(self, language=None):
        try:
            if self._open_studio(self.folder, language):
                return {"ok": True}
            return {"ok": False, "error": "No songs yet. Choose Karaoke to create a song."}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def _shutdown(self):
        self.stop_lyrics()
        if self._studio:
            self._studio.close()
        self._session.cleanup()

    def sing_along(self, language=None, lyrics_language="auto", keep=True, accurate=False) -> dict:
        result = self.converter.get_progress()
        if result["status"] != "done" or not result.get("karaoke_format"):
            return {"ok": False, "error": "Finish a karaoke split first."}
        if not self._opening.acquire(blocking=False):
            return {"ok": False, "error": "Already preparing lyrics."}
        try:
            if self._pending is None:
                setting = self._data / "session-only"
                if keep:
                    setting.unlink(missing_ok=True)
                else:
                    self._data.mkdir(parents=True, exist_ok=True)
                    setting.touch()
                destination = self._data / "Library" if keep else Path(self._session.name)
                fmt = result["karaoke_format"]
                self._pending = self._karaoke.build(
                    self._work, fmt, lyrics_language, destination, result["track_title"], accurate
                )
                for stem in ("vocals", "instrumental"):
                    (self._work / f"{stem}.{fmt}").unlink(missing_ok=True)
            if not self._open_studio(self._pending, language):
                return {"ok": False, "error": "Could not open the player. Retry."}
            return {"ok": True}
        except (OSError, ValueError, RuntimeError, TimeoutError) as exc:
            return {"ok": False, "error": str(exc)}
        finally:
            self._opening.release()

    def stop_lyrics(self) -> None:
        self._karaoke.cancel()

    def cancel(self) -> dict:
        return self.converter.cancel()

    def pick_folder(self) -> dict:
        if not self._window:
            return {"ok": False, "folder": self.folder}
        result = self._window.create_file_dialog(webview.FileDialog.FOLDER, directory=self.folder)
        if result:
            chosen = result[0] if isinstance(result, (list, tuple)) else result
            if chosen:
                self.folder = chosen
        return {"ok": True, "folder": self.folder}

    def open_folder(self, folder: str = "") -> dict:
        path = folder or self.folder
        if not path or not os.path.isdir(path):
            return {"ok": False}
        os.startfile(path)  # noqa: S606 — user-selected local folder
        return {"ok": True}

    def open_external(self, url: str) -> dict:
        if isinstance(url, str) and url.startswith("http"):
            webbrowser.open(url)
        return {"ok": True}

    def minimize(self) -> None:
        if self._window:
            self._window.minimize()

    def close(self) -> None:
        if self._window:
            self._window.destroy()


def main() -> None:
    ui = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui", "index.html")
    api = Api()
    window = webview.create_window(
        "Lumen",
        ui,
        js_api=api,
        width=920,
        height=820,
        min_size=(780, 680),
        frameless=True,
        easy_drag=False,
        shadow=True,
        text_select=True,
        background_color="#09121F",
    )
    api.set_window(window)

    def on_shown() -> None:
        threading.Timer(0.4, hide_console).start()

    window.events.closed += api._shutdown
    window.events.shown += on_shown
    webview.start()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        try:
            ctypes.windll.user32.MessageBoxW(0, str(exc), "Lumen could not start", 0x10)
        except Exception:
            pass
        raise
