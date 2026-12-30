"""Loopback player and opt-in party room. Only generated song pairs are exposed."""

import asyncio
import base64
import io
import ipaddress
import json
import os
import secrets
import socket
import ssl
import subprocess
import threading
import webbrowser
from pathlib import Path

import imageio_ffmpeg
import qrcode
from aiohttp import WSMsgType, web

from karaoke import render_player
from phone_link import PhoneLink
from video_export import export_video


def private_ip():
    for ip in (
        [os.environ["LUMEN_LAN_IP"]]
        if os.getenv("LUMEN_LAN_IP")
        else socket.gethostbyname_ex(socket.gethostname())[2]
    ):
        addr = ipaddress.ip_address(ip)
        if any(
            addr in ipaddress.ip_network(net)
            for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
        ):
            return ip
    raise ValueError("Connect to a private Wi-Fi network first.")


class Studio:
    def __init__(self, root=None):
        self.root = root or Path(os.getenv("LOCALAPPDATA", Path.home())) / "Lumen"
        self.index = self.root / "songs.json"
        self.songs = {}
        self.queue = []
        self.guests = {}
        self.hosts = set()
        self.site = None
        self.room = None
        self.probe = None
        self.link = None
        self.key = secrets.token_urlsafe(24)
        self.ready = threading.Event()
        self.exporting = False
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()
        if not self.ready.wait(8):
            raise RuntimeError("Studio could not start.")

    def run(self):
        asyncio.set_event_loop(self.loop)
        try:
            self.songs = json.loads(self.index.read_text(encoding="utf8"))
        except (OSError, ValueError):
            pass
        app = web.Application(client_max_size=4 * 1024 * 1024)
        prefix = "/" + self.key
        app.router.add_get(prefix + "/{song}/", self.player)
        app.router.add_get(prefix + "/{song}/{file}", self.media)
        app.router.add_post(prefix + "/control", self.control)
        app.router.add_post(prefix + "/mp3", self.mp3)
        app.router.add_get(prefix + "/live", self.live)
        self.runner = web.AppRunner(app, access_log=None)
        self.loop.run_until_complete(self.runner.setup())
        for port in [18439, 0]:
            try:
                site = web.TCPSite(self.runner, "127.0.0.1", port)
                self.loop.run_until_complete(site.start())
                break
            except OSError:
                if not port:
                    raise
        self.base = f"http://127.0.0.1:{self.runner.addresses[0][1]}"
        self.ready.set()
        self.loop.run_forever()
        self.loop.run_until_complete(self.shutdown())
        self.loop.close()

    def close(self):
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(3)

    async def shutdown(self):
        await self.stop_room()
        for ws in list(self.hosts):
            await ws.close()
        await self.runner.cleanup()

    def open(self, folder):
        url = asyncio.run_coroutine_threadsafe(
            self.register(Path(folder)), self.loop
        ).result(10)
        return bool(url and webbrowser.open(url))

    async def register(self, folder):
        preferred = str(folder) if folder.is_file() else None
        if preferred:
            folder = folder.parent
        first = None
        for path in [folder, *folder.glob("* (karaoke)")]:
            for fmt in ("mp3", "wav"):
                page = path / f"Sing along ({fmt}).html"
                if not page.is_file() or not (path / f"instrumental.{fmt}").is_file():
                    continue
                key = next(
                    (k for k, v in self.songs.items() if v == str(page)), None
                ) or secrets.token_hex(8)
                self.songs[key] = str(page)
                first = key if str(page) == preferred else first or key
        if not first:
            first = next(iter(self.catalog()), None)
        if first:
            self.root.mkdir(parents=True, exist_ok=True)
            tmp = self.index.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.songs), encoding="utf8")
            tmp.replace(self.index)
            return f"{self.base}/{self.key}/{first}/"

    def catalog(self):
        return {
            k: Path(v).parent.name.removesuffix(" (karaoke)")
            + " · "
            + Path(v).stem[-5:]
            for k, v in self.songs.items()
            if Path(v).is_file()
        }

    def lookup(self, request):
        path = self.songs.get(request.match_info["song"])
        if not path or not Path(path).is_file():
            raise web.HTTPNotFound()
        return Path(path), Path(path).stem[-4:-1]

    async def player(self, request):
        page, fmt = self.lookup(request)
        # Never serve imported HTML or scripts on the privileged player origin.
        raw = page.read_text(encoding="utf8")
        try:
            words = json.JSONDecoder().raw_decode(raw.split("const words = ", 1)[1])[0]
            features = (
                json.JSONDecoder().raw_decode(raw.split("const features = ", 1)[1])[0]
                if "const features = " in raw
                else {}
            )
        except (ValueError, IndexError):
            raise web.HTTPBadRequest(text="Regenerate this player in Lumen.")
        return web.Response(
            text=render_player(page.parent, fmt, words, features),
            content_type="text/html",
            headers={"Referrer-Policy": "no-referrer", "Cache-Control": "no-store"},
        )

    async def media(self, request):
        page, fmt = self.lookup(request)
        name = request.match_info["file"]
        if name not in (f"instrumental.{fmt}", f"vocals.{fmt}"):
            raise web.HTTPNotFound()
        return web.FileResponse(page.parent / name)

    def state(self):
        return {
            "songs": self.catalog(),
            "queue": self.queue,
            "room": self.room,
            "guests": sorted(
                (g for g in self.guests.values() if "name" in g),
                key=lambda g: g["slot"],
            ),
        }

    async def control(self, request):
        if request.headers.get("Origin") != self.base:
            raise web.HTTPForbidden()
        data = await request.json()
        action = data.get("action")
        try:
            if action in ("party", "online") and not self.site:
                await self.start_room(online=action == "online")
            elif action == "stop":
                await self.stop_room()
            elif action == "add" and data["id"] in self.songs and len(self.queue) < 100:
                self.queue.append(data["id"])
            elif action == "pop" and self.queue:
                self.queue.pop(0)
            elif action == "export":
                if self.exporting:
                    raise ValueError("An export is already running.")
                self.exporting = True
                try:
                    file = await asyncio.to_thread(
                        export_video, Path(self.songs[data["id"]]), data
                    )
                    return web.json_response({"saved": file.name})
                finally:
                    self.exporting = False
        except (OSError, ValueError, RuntimeError) as exc:
            return web.json_response({"error": str(exc)})
        return web.json_response(self.state())

    async def mp3(self, request):
        if request.headers.get("Origin") != self.base:
            raise web.HTTPForbidden()
        if not request.content_length or request.content_length > 128 * 1024 * 1024:
            raise web.HTTPBadRequest(
                text="Save the original recording for files over 128 MB."
            )
        audio = await request.content.readexactly(request.content_length)
        cmd = [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-loglevel",
            "error",
            "-protocol_whitelist",
            "pipe",
            "-i",
            "pipe:0",
            "-vn",
            "-codec:a",
            "libmp3lame",
            "-b:a",
            "192k",
            "-f",
            "mp3",
            "pipe:1",
        ]
        result = await asyncio.to_thread(
            subprocess.run,
            cmd,
            input=audio,
            check=False,
            capture_output=True,
            timeout=180,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode:
            raise web.HTTPBadRequest(
                text="MP3 conversion failed. Save the original recording."
            )
        return web.Response(body=result.stdout, content_type="audio/mpeg")

    async def live(self, request):
        if request.headers.get("Origin") != self.base:
            raise web.HTTPForbidden()
        ws = web.WebSocketResponse(heartbeat=15)
        await ws.prepare(request)
        self.hosts.add(ws)
        try:
            async for _ in ws:
                pass
        finally:
            self.hosts.discard(ws)
        return ws

    async def start_room(self, online=False):
        ip = "127.0.0.1" if online else private_ip()
        context = None
        if not online and (self.root / "cert.pem").is_file():
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(self.root / "cert.pem", self.root / "key.pem")
        token = secrets.token_urlsafe(20)
        app = web.Application()

        async def join(request):
            return web.FileResponse(
                Path(__file__).with_name("ui") / "phone.html",
                headers={"Referrer-Policy": "no-referrer"},
            )

        app.router.add_get(f"/{token}/", join)
        app.router.add_get(f"/{token}/voice", self.voice)
        self.site = web.AppRunner(app, access_log=None)
        try:
            await self.site.setup()
            await web.TCPSite(self.site, ip, 0, ssl_context=context).start()
            host = os.getenv("LUMEN_TLS_HOST", ip) if context else ip
            self.origin = (
                f"{'https' if context else 'http'}://{host}:{self.site.addresses[0][1]}"
            )
            if online:
                self.link = PhoneLink()
                self.origin = await self.link.open(self.root, self.site.addresses[0][1])
            url = f"{self.origin}/{token}/"
            png = io.BytesIO()
            qrcode.make(url).save(png, format="PNG")
            self.room = {
                "online": online,
                "ready": not online,
                "url": url,
                "qr": base64.b64encode(png.getvalue()).decode(),
            }
            if online:
                self.probe = asyncio.create_task(self.check_link())
        except Exception:
            await self.stop_room()
            raise

    async def check_link(self):
        from aiohttp import ClientError, ClientSession, ClientTimeout

        async with ClientSession(timeout=ClientTimeout(total=8)) as client:
            for _ in range(180):
                if self.link.proc.returncode is not None:
                    break
                try:
                    async with client.get(
                        self.room["url"], allow_redirects=False
                    ) as response:
                        if (
                            response.status == 200
                            and "Lumen Party" in await response.text()
                        ):
                            self.room["ready"] = True
                            return
                except (ClientError, asyncio.TimeoutError, OSError):
                    pass
                await asyncio.sleep(5)
        self.room["failed"] = True

    async def stop_room(self):
        if self.probe:
            self.probe.cancel()
            await asyncio.gather(self.probe, return_exceptions=True)
            self.probe = None
        if self.link:
            await self.link.close()
            self.link = None
        for ws in list(self.guests):
            await ws.close()
        if self.site:
            await self.site.cleanup()
        self.site = self.room = None

    async def voice(self, request):
        if (
            not self.room
            or request.headers.get("Origin") != self.origin
            or len(self.guests) >= 6
        ):
            raise web.HTTPForbidden()
        ws = web.WebSocketResponse(max_msg_size=16384, heartbeat=15)
        await ws.prepare(request)
        slot = next(
            i for i in range(6) if all(g["slot"] != i for g in self.guests.values())
        )
        guest = self.guests[ws] = {"slot": slot}
        await ws.send_json({"songs": self.catalog(), "slot": slot})
        try:
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    try:
                        data = json.loads(msg.data)
                    except ValueError:
                        break
                    if not isinstance(data, dict) or not isinstance(
                        data.get("add", ""), str
                    ):
                        break
                    if "name" in data and data.get("color") in range(6):
                        guest.update(
                            name=str(data["name"])[:18] or f"Guest {slot + 1}",
                            color=int(data["color"]),
                        )
                        await ws.send_json({"joined": True})
                    if (
                        "name" in guest
                        and data.get("add") in self.songs
                        and len(self.queue) < 100
                    ):
                        self.queue.append(data["add"])
                        await ws.send_json({"queued": True})
                elif (
                    msg.type == WSMsgType.BINARY
                    and "name" in guest
                    and len(msg.data) == 2048
                ):
                    for host in list(self.hosts):
                        try:
                            await host.send_bytes(bytes([slot, 0]) + msg.data)
                        except ConnectionError:
                            self.hosts.discard(host)
        finally:
            self.guests.pop(ws, None)
        return ws
