"""Build an offline sing-along page from a completed Demucs pair."""
from __future__ import annotations

import html
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading


def transcribe(vocals):
    from faster_whisper import WhisperModel

    model = WhisperModel("base", device="cpu", compute_type="int8")
    segments, _ = model.transcribe(
        vocals, word_timestamps=True, condition_on_previous_text=False,
        beam_size=3, vad_filter=True, vad_parameters={"min_silence_duration_ms": 700},
    )
    words = []
    for segment in segments:
        for word in segment.words or []:
            text = word.word.strip()
            start, end = word.start, word.end
            if not text or not (0 <= start < end and math.isfinite(end)):
                continue
            if words and start <= words[-1][0]:
                words[-1][1] = max(words[-1][1], end)
                words[-1][2] += " " + text
            else:
                words.append([start, end, text])
    return words


def write_player(folder, fmt, words):
    template = Path(__file__).with_name("ui").joinpath("karaoke.html").read_text(encoding="utf8")
    title = folder.name.removesuffix(" (karaoke)")
    page = (template.replace("instrumental.mp3", f"instrumental.{fmt}")
            .replace("<!--song-->", html.escape(title))
            .replace("/*words*/[]", json.dumps(words).replace("<", r"\u003c")))
    target = folder / f"Sing along ({fmt}).html"
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
        path = Path(tmp.name)
    try:
        path.write_text(page, encoding="utf8")
        os.replace(path, target)
    finally:
        path.unlink(missing_ok=True)
    return target


class Karaoke:
    def __init__(self):
        self.lock = threading.Lock()
        self.worker = None

    def cancel(self):
        with self.lock:
            if self.worker is not None:
                self.worker.kill()

    def build(self, folder, fmt):
        vocals = folder / f"vocals.{fmt}"
        if not vocals.is_file() or not (folder / f"instrumental.{fmt}").is_file():
            raise ValueError("Both vocals and instrumental must still be in the output folder.")
        # Isolate inference from PyTorch and release model memory on completion.
        with self.lock:
            if self.worker is not None:
                raise ValueError("Already preparing lyrics.")
            self.worker = proc = subprocess.Popen(
                [sys.executable, __file__, str(vocals)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        try:
            output, errors = proc.communicate()
            if proc.returncode:
                detail = errors.decode(errors="replace").strip().splitlines()
                if not detail:
                    raise ValueError("Cancelled.")
                raise ValueError("Check the model download and run.bat setup. " + detail[-1][:250])
            words = json.loads(output)
            if not words:
                raise ValueError("No words detected. Try a recording with clearer vocals.")
            return write_player(folder, fmt, words)
        finally:
            with self.lock:
                self.worker = None


if __name__ == "__main__":
    print(json.dumps(transcribe(sys.argv[1])))
