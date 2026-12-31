"""Build an offline sing-along page from a completed Demucs pair."""

from __future__ import annotations

import html
import json
import math
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path


def mark_fades(samples, words, rate=16000):
    """Flag a vocal level drop followed by a strong re-entry on a word."""
    import numpy as np

    block = rate // 20
    frames = samples[: len(samples) // block * block].reshape(-1, block)
    power = np.mean(frames**2, axis=1)
    last = -10
    for index, word in enumerate(words):
        start = word[0]
        i = round(start * 20)
        if start - last < 5 or i < 40 or i + 8 > len(power):
            continue
        before = power[i - 40 : i - 12].mean()
        quiet = power[i - 12 : i - 2].mean()
        after = power[i : i + 8].mean()
        if min(before, after) > max(0.00001, 12 * quiet):
            # Whisper can put the first syllable slightly before the energy rise.
            if (
                index
                and start - words[index - 1][0] < 0.5
                and (index == 1 or words[index - 1][0] - words[index - 2][1] >= 0.5)
            ):
                word = words[index - 1]
            word.append(True)
            last = start


def timed_words(segments):
    """Split coincident onsets into separate cues without combining their text."""
    cues = []
    for segment in segments:
        for word in segment.words or []:
            text = word.word.strip()
            start, end = word.start, word.end
            if (
                not text
                or start is None
                or end is None
                or not (0 <= start <= end and math.isfinite(end))
            ):
                continue
            if cues and text == cues[-1][2] and [start, end] == cues[-1][:2]:
                continue
            cues.append([start, end, text])

    result = []
    i = 0
    while i < len(cues):
        start = cues[i][0]
        j = i + 1
        while j < len(cues) and cues[j][0] <= start:
            j += 1
        end = max(c[1] for c in cues[i:j])
        if end == start:
            end = start + 0.15
        if j < len(cues):
            end = min(end, cues[j][0])
        for k in range(i, j):
            step = (end - start) / (j - i)
            result.append(
                [
                    start + step * (k - i),
                    end if k == j - 1 else start + step * (k - i + 1),
                    cues[k][2],
                ]
            )
        i = j
    return result


def recognize(samples, language, device, accurate=False):
    from faster_whisper import WhisperModel
    from huggingface_hub.errors import LocalEntryNotFoundError

    options = {
        "device": device,
        "compute_type": "float16" if device == "cuda" else "int8",
    }
    errors = (OSError, ValueError, RuntimeError, LocalEntryNotFoundError)
    # A failed optional download must not prevent offline use of Small.
    for name in ["turbo", "small", "base"] if accurate else ["small", "base"]:
        try:
            try:
                model = WhisperModel(name, local_files_only=True, **options)
            except errors:
                if name == "base":
                    raise
                model = WhisperModel(name, **options)
            break
        except errors:
            if name == "base" or (name == "small" and device == "cuda"):
                raise
    # Lift quiet separated vocals without amplifying near-silent tracks excessively.
    peak = float(abs(samples).max(initial=0))
    if 0 < peak < 0.8:
        samples = samples * min(8, 0.8 / peak)
    segments, _ = model.transcribe(
        samples,
        language=None if language == "auto" else language,
        language_detection_segments=3,
        word_timestamps=True,
        condition_on_previous_text=False,
        beam_size=5,
        temperature=0.0,
        vad_filter=True,
        vad_parameters={
            "min_silence_duration_ms": 1000,
            "threshold": 0.35,
            "speech_pad_ms": 500,
        },
        hallucination_silence_threshold=2.5,
    )
    segments = list(segments)
    uncertain = [
        w.start
        for seg in segments
        for w in (seg.words or [])
        if w.start is not None and w.probability < 0.55
    ]
    return timed_words(segments), {"recognizer": name, "uncertain": uncertain}


def transcribe(vocals, language="auto", device="cpu", accurate=False):
    if device == "cuda":
        import accelerator

        _dlls = accelerator.load_libraries()
    from faster_whisper.audio import decode_audio

    samples = decode_audio(vocals, sampling_rate=16000)
    words, details = recognize(samples, language, device, accurate)
    mark_fades(samples, words)
    from analysis_audio import profiles

    backing = Path(vocals).with_name("instrumental" + Path(vocals).suffix)
    return words, profiles(
        samples, decode_audio(str(backing), sampling_rate=16000)
    ) | details


def track_file(page, stem):
    fmt = page.stem[-4:-1]
    if page.suffix == ".json":
        return page.with_suffix(f".{stem}.{fmt}")
    return page.parent / f"{stem}.{fmt}"


def track_title(page):
    if page.suffix == ".json":
        return page.stem[:-6].rsplit(" - ", 1)[0]
    return page.parent.name.removesuffix(" (karaoke)")


def store_track(folder, fmt, words, features, destination, title):
    """Publish metadata last so a half-copied pair cannot enter the library."""
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / f"{title} - {secrets.token_hex(6)} ({fmt}).json"
    with tempfile.NamedTemporaryFile(dir=destination, delete=False) as tmp:
        meta = Path(tmp.name)
    try:
        meta.write_text(json.dumps([words, features]), encoding="utf8")
        for name in ("instrumental", "vocals"):
            shutil.copyfile(folder / f"{name}.{fmt}", track_file(target, name))
        os.replace(meta, target)
    except Exception:
        for name in ("instrumental", "vocals"):
            track_file(target, name).unlink(missing_ok=True)
        raise
    finally:
        meta.unlink(missing_ok=True)
    return target


def render_player(folder, fmt, words, features=None, title=None):
    template = (
        Path(__file__)
        .with_name("ui")
        .joinpath("karaoke.html")
        .read_text(encoding="utf8")
    )
    title = title or folder.name.removesuffix(" (karaoke)")
    for script in ("language", "sound", "studio", "games", "lyrics"):
        js = (
            Path(__file__)
            .with_name("ui")
            .joinpath(script + ".js")
            .read_text(encoding="utf8")
        )
        template = template.replace(f"/*{script}*/", js)
    return (
        template.replace("vocals.mp3", f"vocals.{fmt}")
        .replace("/*features*/{}", json.dumps(features or {}).replace("<", r"\u003c"))
        .replace("instrumental.mp3", f"instrumental.{fmt}")
        .replace("<!--song-->", html.escape(title))
        .replace("/*words*/[]", json.dumps(words).replace("<", r"\u003c"))
    )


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
                self.cancelled = True
                self.worker.kill()

    def build(
        self, folder, fmt, language="auto", destination=None, title=None, accurate=False
    ):
        vocals = folder / f"vocals.{fmt}"
        if not vocals.is_file() or not (folder / f"instrumental.{fmt}").is_file():
            raise ValueError(
                "Both vocals and instrumental must still be in the output folder."
            )
        # Isolate inference from PyTorch and release model memory on completion.
        import accelerator

        for device in ("cuda", "cpu") if accelerator.device() else ("cpu",):
            with self.lock:
                if self.worker is not None:
                    raise ValueError("Already preparing lyrics.")
                self.cancelled = False
                self.worker = proc = subprocess.Popen(
                    [
                        sys.executable,
                        "-E",
                        "-s",
                        "-X",
                        "utf8",
                        __file__,
                        str(vocals),
                        language,
                        "turbo" if accurate else "small",
                        device,
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    creationflags=accelerator.HIDDEN,
                )
            try:
                output, errors = proc.communicate()
            finally:
                with self.lock:
                    self.worker = None
                    if self.cancelled:
                        raise ValueError("Cancelled.")
            if proc.returncode and device == "cuda":
                continue
            if proc.returncode:
                detail = errors.decode(errors="replace").strip().splitlines()
                if not detail:
                    raise ValueError("Cancelled.")
                raise ValueError(
                    "Check the model download and run.bat setup. " + detail[-1][:250]
                )
            words, features = json.loads(output)
            if not words:
                raise ValueError(
                    "No words detected. Try a recording with clearer vocals."
                )
            if destination is not None:
                return store_track(folder, fmt, words, features, destination, title)
            return write_player(folder, fmt, words, features)


if __name__ == "__main__":
    print(
        json.dumps(
            transcribe(
                sys.argv[1],
                sys.argv[2] if len(sys.argv) > 2 else "auto",
                sys.argv[-1] if len(sys.argv) > 3 else "cpu",
                len(sys.argv) > 4 and sys.argv[3] == "turbo",
            )
        )
    )
