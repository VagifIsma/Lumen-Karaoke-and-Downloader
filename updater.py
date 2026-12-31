"""Fetch only the stable Windows update published in the Lumen repository."""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

VERSION = "1.6.0"
REPO = "VagifIsma/Lumen-Karaoke-and-Downloader"
LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
ASSET = "Lumen-Update.exe"
ROOT = Path(__file__).resolve().parent
MAX_SIZE = 8 * 1024 * 1024


def installed():
    if sys.platform != "win32" or not (ROOT / "lumen.version").is_file():
        return False
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Uninstall\LumenKaraokeStudio",
        ) as key:
            icon = winreg.QueryValueEx(key, "DisplayIcon")[0]
            return Path(icon).resolve() == ROOT / "Lumen.exe"
    except OSError:
        return False


def release(data, current=VERSION):
    tag = data.get("tag_name", "")
    if (
        data.get("draft")
        or data.get("prerelease")
        or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag)
    ):
        raise ValueError("Invalid stable release")
    version = tag[1:]
    if tuple(map(int, version.split("."))) <= tuple(map(int, current.split("."))):
        return None
    url = f"https://github.com/{REPO}/releases/download/{tag}/{ASSET}"
    for item in data["assets"]:
        if item["name"] != ASSET:
            continue
        digest = item.get("digest") or ""
        size = item["size"]
        if (
            item["browser_download_url"] != url
            or item.get("state") != "uploaded"
            or not re.fullmatch(r"sha256:[a-f0-9]{64}", digest)
            or not 0 < size <= MAX_SIZE
        ):
            raise ValueError("Invalid update metadata")
        return {"version": version, "url": url, "size": size, "hash": digest[7:]}
    raise ValueError("No compatible update")


def request(url):
    req = urllib.request.Request(
        url, headers={"User-Agent": f"Lumen-Karaoke/{VERSION}"}
    )
    return urllib.request.urlopen(req, timeout=15)


def latest():
    with request(LATEST) as response:
        return release(json.loads(response.read(1024 * 1024)))


def download(info, folder):
    folder.mkdir(parents=True, exist_ok=True)
    with request(info["url"]) as response:
        if not response.geturl().startswith("https://"):
            raise ValueError("Insecure download")
        data = response.read(info["size"] + 1)
    if len(data) != info["size"] or hashlib.sha256(data).hexdigest() != info["hash"]:
        raise ValueError("Invalid update file")
    with tempfile.NamedTemporaryFile(
        dir=folder, prefix="Lumen-", suffix=".part", delete=False
    ) as tmp:
        tmp.write(data)
        path = Path(tmp.name)
    target = path.with_suffix(".exe")
    path.replace(target)
    return target


def start_update(expected):
    if not installed():
        raise ValueError("Not an installed copy")
    info = latest()
    if not info or info["version"] != expected:
        raise ValueError("Release has changed")
    path = download(info, ROOT.parent / "Updates")
    subprocess.Popen([str(path), "--restart", str(os.getpid())], cwd=path.parent)
