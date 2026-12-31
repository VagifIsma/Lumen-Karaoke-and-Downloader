"""Optional Windows CUDA runtime, separate from Lumen's CPU environment."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PACK = Path(os.getenv("LOCALAPPDATA", Path.home())) / "Lumen" / "torch-2.5.1-cu121"
MARKER = PACK / "device.json"
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
WHEELS = """torch==2.5.1+cu121 --hash=sha256:473d76257636c66b22cbfac6f616d6b522ef3d3473c13decb1afda22a7b059eb
torchaudio==2.5.1+cu121 --hash=sha256:80400d75da5852bb5491f6259d47a163a00c2d1479ed57d3d95fde205e1b2815
"""


def device(ignore_disabled=False):
    if not ignore_disabled and (PACK / "disabled").exists():
        return None
    if sys.platform != "win32" or sys.version_info[:2] != (3, 12):
        return None
    try:
        if (PACK / "torch/lib/torch_cuda.dll").is_file():
            return json.loads(MARKER.read_text(encoding="utf8"))["name"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def available():
    return (
        sys.platform == "win32"
        and sys.version_info[:2] == (3, 12)
        and (ROOT / "uv.exe").is_file()
        and bool(shutil.which("nvidia-smi"))
    )


def verify(folder):
    run = subprocess.run(
        [sys.executable, "-E", "-s", "-X", "utf8", __file__, "probe", str(folder)],
        capture_output=True,
        check=True,
        timeout=150,
        creationflags=HIDDEN,
    )
    name = json.loads(run.stdout)["name"]
    (folder / "device.json").write_text(json.dumps({"name": name}), encoding="utf8")
    return name


def install():
    if device():
        return device()
    if not available() or PACK.exists():
        raise RuntimeError("CUDA runtime unavailable")
    PACK.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(PACK.parent).free < 10 * 1024**3:
        raise RuntimeError("Space")
    with tempfile.TemporaryDirectory(dir=PACK.parent, prefix="gpu-") as tmp:
        stage = Path(tmp) / "runtime"
        lock = Path(tmp) / "pinned.txt"
        lock.write_text(WHEELS, encoding="ascii")
        subprocess.run(
            [
                str(ROOT / "uv.exe"),
                "--no-config",
                "pip",
                "install",
                "--python",
                sys.executable,
                "--target",
                str(stage),
                "--no-deps",
                "--require-hashes",
                "--index-url",
                "https://download.pytorch.org/whl/cu121",
                "-r",
                str(lock),
            ],
            env={**os.environ, "UV_SYSTEM_CERTS": "true", "UV_HTTP_TIMEOUT": "180"},
            check=True,
            timeout=3600,
            creationflags=HIDDEN,
        )
        name = verify(stage)
        stage.rename(PACK)
        return name


def load_libraries():
    # Called only in the isolated recognition process.
    folder = str(PACK / "torch/lib")
    os.environ["PATH"] = folder + os.pathsep + os.environ.get("PATH", "")
    return os.add_dll_directory(folder)


if __name__ == "__main__":
    if sys.argv[1] == "probe":
        sys.path.insert(0, sys.argv[2])
        import torch
        import torchaudio  # noqa: F401 - verify native audio libraries load

        if not torch.cuda.is_available() or torch.version.cuda != "12.1":
            raise RuntimeError("CUDA unavailable")
        torch.ones(2, device="cuda").sum().item()
        print(json.dumps({"name": torch.cuda.get_device_name(0)}))
    elif sys.argv[1] == "separate":
        sys.path.insert(0, str(PACK))
        from demucs.separate import main

        sys.argv = ["demucs", *sys.argv[2:]]
        main()
