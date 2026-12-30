from __future__ import annotations

import ctypes
import os
import sys
import threading
import webbrowser
from pathlib import Path
from typing import Any, Optional

import webview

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
        return tools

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
            url, fmt, quality, self.folder, download_playlist, audio_mode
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
        return self.converter.start_local(path, fmt, quality, self.folder, audio_mode)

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

    def _open_studio(self, folder):
        from studio import Studio
        with self._studio_lock:
            if self._studio is None:
                self._studio = Studio()
            return self._studio.open(folder)

    def library(self):
        try:
            if self._open_studio(self.folder):
                return {"ok": True}
            return {"ok": False, "error": "No players yet. Choose the folder containing your karaoke folders or create a song with Sing along."}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def _shutdown(self):
        self.stop_lyrics()
        if self._studio:
            self._studio.close()

    def sing_along(self) -> dict:
        result = self.converter.get_progress()
        if result["status"] != "done" or not result.get("karaoke_format"):
            return {"ok": False, "error": "Finish a karaoke split first."}
        try:
            page = self._karaoke.build(Path(result["output_dir"]), result["karaoke_format"])
            try:
                if self._open_studio(page):
                    return {"ok": True}
            except Exception:
                pass
            if not webbrowser.open(page.as_uri()):
                return {"ok": False, "error": "Open the saved Sing along page in the output folder."}
            return {"ok": True}
        except (ValueError, OSError) as exc:
            return {"ok": False, "error": str(exc)}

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
