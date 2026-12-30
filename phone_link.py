"""Optional temporary HTTPS endpoint for the guest handler only."""

import asyncio
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path

URL = "https://github.com/cloudflare/cloudflared/releases/download/2026.12.2/cloudflared-windows-amd64.exe"
DIGEST = "6957105acaf646bd45a85f651057bde93738a7124dc41d6324f8abfe530a7264"


def client(root):
    local = root / "cloudflared.exe"
    if local.is_file() and hashlib.sha256(local.read_bytes()).hexdigest() == DIGEST:
        return str(local)
    if os.name != "nt":
        tool = shutil.which("cloudflared")
        if not tool:
            raise RuntimeError("Install cloudflared to enable phone links.")
        return tool
    root.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=root) as work:
        path = Path(work) / "download"
        with urllib.request.urlopen(URL, timeout=45) as src, path.open("wb") as dst:
            shutil.copyfileobj(src, dst)
        if hashlib.sha256(path.read_bytes()).hexdigest() != DIGEST:
            raise RuntimeError("Phone link download did not pass verification.")
        path.replace(local)
    return str(local)


class PhoneLink:
    def __init__(self):
        self.proc = None
        self.drain = None

    async def open(self, root, port):
        tool = await asyncio.to_thread(client, root)
        self.proc = await asyncio.create_subprocess_exec(
            tool,
            "tunnel",
            "--no-autoupdate",
            "--protocol",
            "http2",
            "--url",
            f"http://127.0.0.1:{port}",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            return await asyncio.wait_for(self._url(), timeout=45)
        except asyncio.TimeoutError:
            raise RuntimeError(
                "Phone link timed out. Retry or use the local room."
            ) from None

    async def _url(self):
        async for line in self.proc.stdout:
            match = re.search(rb"https://[a-z0-9-]+\.trycloudflare\.com\b", line)
            if match:
                self.drain = asyncio.create_task(self._drain())
                return match.group().decode("ascii")
        raise RuntimeError(
            "Could not start the phone link. Check the network or use the local room."
        )

    async def _drain(self):
        async for _ in self.proc.stdout:
            pass

    async def close(self):
        if self.proc and self.proc.returncode is None:
            try:
                self.proc.terminate()
            except ProcessLookupError:
                pass
            await self.proc.wait()
        if self.drain:
            await self.drain
