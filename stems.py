from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Optional

import accelerator

MODEL = "htdemucs"
PERCENT_RE = re.compile(r"(\d+(?:\.\d+)?)%")


def demucs_cached() -> bool:
    try:
        import yaml
        from huggingface_hub import try_to_load_from_cache

        repo = "adefossez/HTDemucs"
        meta = try_to_load_from_cache(repo, MODEL + ".yaml")
        if not isinstance(meta, str):
            return False
        models = yaml.safe_load(Path(meta).read_text(encoding="utf8"))["models"]
        return bool(models) and all(isinstance(
            try_to_load_from_cache(repo, f"{name}.safetensors"), str
        ) for name in models)
    except (OSError, ValueError, TypeError, KeyError, ImportError):
        return False
    except yaml.YAMLError:
        return False


def probe_device() -> dict[str, Any]:
    gpu = accelerator.device()
    if gpu:
        return {"ok":True,"device":"cuda","device_name":gpu}
    try:
        import torch

        cuda = bool(torch.cuda.is_available())
        name = torch.cuda.get_device_name(0) if cuda else "CPU"
        return {
            "ok": True,
            "device": "cuda" if cuda else "cpu",
            "device_name": name,
        }
    except Exception as exc:
        return {"ok": False, "device": "cpu", "device_name": "CPU", "error": str(exc)}


def ensure_ffmpeg_shim(ffmpeg_exe: str) -> str:
    bindir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bin")
    os.makedirs(bindir, exist_ok=True)
    dest = os.path.join(bindir, "ffmpeg.exe")
    src = os.path.abspath(ffmpeg_exe)
    if not os.path.exists(dest):
        try:
            os.link(src, dest)
        except OSError:
            shutil.copy2(src, dest)
    path = os.environ.get("PATH", "")
    if bindir.lower() not in path.lower():
        os.environ["PATH"] = bindir + os.pathsep + path
    return dest


def safe_folder_name(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]', " ", name).strip(" .")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return (cleaned or "stems")[:80]


class StemSeparator:
    def __init__(self) -> None:
        self.flat_karaoke = False
        self.process: Optional[subprocess.Popen[str]] = None

    def cancel(self) -> None:
        proc = self.process
        if not proc or proc.poll() is not None:
            return
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        else:
            proc.terminate()

    def separate(
        self,
        source: str,
        dest_folder: str,
        mode: str,
        fmt: str,
        quality: str,
        ffmpeg_exe: str,
        cancel_check: Callable[[], bool],
        on_progress: Callable[..., None],
    ) -> str:
        if not os.path.isfile(source):
            raise FileNotFoundError("That audio file could not be found.")

        ensure_ffmpeg_shim(ffmpeg_exe)
        info = probe_device()
        device = info.get("device") if info.get("ok") else "cpu"
        if device not in {"cuda", "cpu"}:
            device = "cpu"

        track = Path(source).stem
        label = "karaoke" if mode == "karaoke" else "stems"
        out_dir = os.path.join(dest_folder, f"{safe_folder_name(track)} ({label})")
        if mode == "karaoke" and self.flat_karaoke:
            out_dir = dest_folder
        os.makedirs(out_dir, exist_ok=True)

        with tempfile.TemporaryDirectory(prefix="lumen_demucs_") as work:
            args = self._args(source, work, mode, fmt, quality, str(device))
            on_progress(
                status="separating",
                percent=2,
                text="Loading Demucs… first run may download the model",
                filename=os.path.basename(source),
            )
            try:
                self._run(args, cancel_check, on_progress, device=str(device))
            except RuntimeError:
                if device != "cuda" or cancel_check():
                    raise
                on_progress(text="GPU unavailable. Retrying on CPU…",percent=2)
                # Keep any partial GPU output out of the CPU result.
                work=str(Path(work)/"cpu")
                args=self._args(source,work,mode,fmt,quality,"cpu")
                self._run(args,cancel_check,on_progress,device="cpu")
            produced = self._collect(work)
            if not produced:
                raise RuntimeError("Demucs finished but no stem files were created.")
            if cancel_check():
                raise RuntimeError("Cancelled")
            self._export(produced, out_dir, mode, fmt, quality, ffmpeg_exe)

        on_progress(status="done", percent=100, text="Saved", filename=out_dir, output_dir=out_dir, track_title=safe_folder_name(track))
        return out_dir

    def _args(
        self,
        source: str,
        work: str,
        mode: str,
        fmt: str,
        quality: str,
        device: str,
    ) -> list[str]:
        args = [
            sys.executable,
            "-m",
            "demucs",
            "-n",
            MODEL,
            "-d",
            device,
            "-o",
            work,
            "--filename",
            "{stem}.{ext}",
        ]
        if device == "cuda" and accelerator.device():
            args[:3] = [sys.executable, "-E", "-s", "-u", "-X", "utf8", accelerator.__file__, "separate"]
        if fmt == "mp3":
            bitrate = quality if quality in {"128", "192", "320"} else "192"
            args += ["--mp3", "--mp3-bitrate", bitrate, "--mp3-preset", "2"]
        if mode == "karaoke":
            args += ["--two-stems", "vocals"]
        args.append(source)
        return args

    def _run(
        self,
        args: list[str],
        cancel_check: Callable[[], bool],
        on_progress: Callable[..., None],
        device: str,
    ) -> None:
        env = os.environ.copy()
        # Skip remote metadata checks only if the complete HTDemucs bag is cached.
        if demucs_cached():
            env["HF_HUB_OFFLINE"] = "1"
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        self.process = subprocess.Popen(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            creationflags=accelerator.HIDDEN,
            cwd=os.path.dirname(os.path.abspath(__file__)),
        )
        log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "demucs.log")
        lines: list[str] = []
        buffer = ""
        try:
            assert self.process.stdout is not None
            while True:
                if cancel_check():
                    self.cancel()
                    raise RuntimeError("Cancelled")
                chunk = self.process.stdout.read(256)
                if not chunk:
                    break
                buffer += chunk
                buffer = buffer.replace("\r", "\n")
                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    text = line.strip()
                    if not text:
                        continue
                    lines.append(text)
                    self._emit(text, on_progress, device)
            code = self.process.wait()
            if cancel_check():
                raise RuntimeError("Cancelled")
            if code != 0:
                tail = "\n".join(lines[-12:])
                try:
                    Path(log_path).write_text("\n".join(lines), encoding="utf-8")
                except OSError:
                    pass
                raise RuntimeError(tail or f"Demucs exited with code {code}.")
        finally:
            self.process = None

    def _emit(self, line: str, on_progress: Callable[..., None], device: str) -> None:
        lowered = line.lower()
        match = PERCENT_RE.search(line)
        percent = float(match.group(1)) if match else None
        if "download" in lowered:
            on_progress(
                text="Downloading Demucs model (first time)",
                percent=min(percent or 5, 15),
            )
            return
        if percent is not None:
            mapped = 15 + percent * 0.8
            kind = "GPU" if device == "cuda" else "CPU"
            on_progress(text=f"Separating stems on {kind}", percent=round(mapped, 1))

    def _collect(self, work: str) -> list[Path]:
        files: list[Path] = []
        for path in Path(work).rglob("*"):
            if path.is_file() and path.suffix.lower() in {".wav", ".mp3", ".flac"}:
                files.append(path)
        return files

    def _export(
        self,
        files: list[Path],
        out_dir: str,
        mode: str,
        fmt: str,
        quality: str,
        ffmpeg_exe: str,
    ) -> None:
        rename = {
            "no_vocals": "instrumental",
            "no vocals": "instrumental",
        }
        for src in files:
            stem = rename.get(src.stem.lower(), src.stem.lower())
            dest = os.path.join(out_dir, f"{stem}{src.suffix.lower()}")
            shutil.move(str(src), dest)
            if fmt == "wav" and quality == "48000" and dest.lower().endswith(".wav"):
                resampled = dest + ".tmp.wav"
                cmd = [
                    ffmpeg_exe,
                    "-y",
                    "-i",
                    dest,
                    "-ar",
                    "48000",
                    "-acodec",
                    "pcm_s16le",
                    resampled,
                ]
                completed = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if completed.returncode == 0 and os.path.isfile(resampled):
                    os.replace(resampled, dest)


def convert_audio(
    source: str,
    dest_folder: str,
    fmt: str,
    quality: str,
    ffmpeg_exe: str,
) -> str:
    ensure_ffmpeg_shim(ffmpeg_exe)
    base = safe_folder_name(Path(source).stem)
    dest = os.path.join(dest_folder, f"{base}.{fmt}")
    index = 2
    while os.path.exists(dest):
        dest = os.path.join(dest_folder, f"{base} {index}.{fmt}")
        index += 1
    cmd = [ffmpeg_exe, "-y", "-i", source]
    if fmt == "mp3":
        bitrate = quality if quality in {"128", "192", "320"} else "192"
        cmd += ["-codec:a", "libmp3lame", "-b:a", f"{bitrate}k"]
    elif fmt == "wav":
        rate = "48000" if quality == "48000" else "44100"
        cmd += ["-ar", rate, "-acodec", "pcm_s16le"]
    else:
        raise ValueError("Local files can be saved as MP3 or WAV.")
    cmd.append(dest)
    completed = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if completed.returncode != 0 or not os.path.isfile(dest):
        err = (completed.stderr or "FFmpeg could not convert that file.").strip().splitlines()
        raise RuntimeError(err[-1] if err else "FFmpeg could not convert that file.")
    return dest
