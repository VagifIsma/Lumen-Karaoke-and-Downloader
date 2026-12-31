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


def mark_fades(samples, words, rate=16000):
    """Flag a vocal level drop followed by a strong re-entry on a word."""
    import numpy as np

    block = rate // 20
    frames = samples[:len(samples) // block * block].reshape(-1, block)
    power = np.mean(frames ** 2, axis=1)
    last = -10
    for index, word in enumerate(words):
        start = word[0]
        i = round(start * 20)
        if start - last < 5 or i < 40 or i + 8 > len(power):
            continue
        before = power[i-40:i-12].mean()
        quiet = power[i-12:i-2].mean()
        after = power[i:i+8].mean()
        if min(before, after) > max(0.00001, 12 * quiet):
            # Whisper can put the first syllable slightly before the energy rise.
            if index and start - words[index-1][0] < .5 and (
                    index == 1 or words[index-1][0] - words[index-2][1] >= .5):
                word = words[index-1]
            word.append(True)
            last = start


def transcribe(vocals):
    from faster_whisper import WhisperModel

    from faster_whisper.audio import decode_audio

    samples = decode_audio(vocals, sampling_rate=16000)
    model = WhisperModel("base", device="cpu", compute_type="int8")
    segments, _ = model.transcribe(
        samples, word_timestamps=True, condition_on_previous_text=False,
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
    mark_fades(samples, words)
    from analysis_audio import profiles
    backing = Path(vocals).with_name("instrumental" + Path(vocals).suffix)
    return words, profiles(samples, decode_audio(str(backing), sampling_rate=16000))


def render_player(folder, fmt, words, features=None):
    template = Path(__file__).with_name("ui").joinpath("karaoke.html").read_text(encoding="utf8")
    title = folder.name.removesuffix(" (karaoke)")
    for script in ("language", "sound", "studio", "games"):
        js = Path(__file__).with_name("ui").joinpath(script + ".js").read_text(encoding="utf8")
        template = template.replace(f"/*{script}*/", js)
    return (template.replace("vocals.mp3", f"vocals.{fmt}")
            .replace("/*features*/{}", json.dumps(features or {}).replace("<", r"\u003c"))
            .replace("instrumental.mp3", f"instrumental.{fmt}")
            .replace("<!--song-->", html.escape(title))
            .replace("/*words*/[]", json.dumps(words).replace("<", r"\u003c")))


def write_player(folder, fmt, words, features=None):
    page = render_player(folder, fmt, words, features)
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
            words, features = json.loads(output)
            if not words:
                raise ValueError("No words detected. Try a recording with clearer vocals.")
            return write_player(folder, fmt, words, features)
        finally:
            with self.lock:
                self.worker = None


if __name__ == "__main__":
    print(json.dumps(transcribe(sys.argv[1])))
