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
import time
import webbrowser
from pathlib import Path

import imageio_ffmpeg
import qrcode
from aiohttp import WSMsgType, web

from karaoke import render_player, track_file, track_title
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
        self.owner = self.shared = self.chart = self.clock = None
        self.seats = {}
        self.replay = None
        self.listeners = set()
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
        app.router.add_post(prefix + "/replay", self.share_replay)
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
        await self.runner.cleanup()

    def open(self, folder, language=None):
        url = asyncio.run_coroutine_threadsafe(
            self.register(Path(folder)), self.loop
        ).result(10)
        if not url:
            return False
        if language in ("en", "ru"):
            url += "?lang=" + language
        for base in (os.getenv("ProgramFiles"), os.getenv("LOCALAPPDATA")):
            if base:
                zen = Path(base) / "Zen Browser" / "zen.exe"
                if zen.is_file():
                    subprocess.Popen([str(zen), url])
                    return True
        return webbrowser.open(url)

    async def register(self, folder):
        preferred = str(folder) if folder.is_file() else None
        if preferred:
            folder = folder.parent
        first = None
        library = self.root / "Library"
        pages = list(library.glob("* (???).json"))
        if preferred and Path(preferred).suffix == ".json":
            pages.append(Path(preferred))
        known = {v: k for k, v in self.songs.items()}
        for page in pages:
            if (
                page.stem[-4:-1] not in ("mp3", "wav")
                or not track_file(page, "instrumental").is_file()
            ):
                continue
            key = known.setdefault(str(page), secrets.token_hex(8))
            self.songs[key] = str(page)
            if str(page) == preferred:
                first = key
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
            saved = {
                k: v
                for k, v in self.songs.items()
                if Path(v).suffix != ".json" or Path(v).parent == library
            }
            tmp.write_text(json.dumps(saved), encoding="utf8")
            tmp.replace(self.index)
            return f"{self.base}/{self.key}/{first}/"

    def catalog(self):
        return {
            k: track_title(Path(v)) + " · " + Path(v).stem[-5:]
            for k, v in self.songs.items()
            if Path(v).is_file()
        }

    def _edit_file(self, song):
        page = Path(self.songs[song])
        if page.suffix == ".json":
            return page.with_suffix(".edits")
        return self.root / f"{song}.edits"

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
            if page.suffix == ".json":
                words, features = json.loads(raw)
            else:
                words = json.JSONDecoder().raw_decode(
                    raw.split("const words = ", 1)[1]
                )[0]
                features = (
                    json.JSONDecoder().raw_decode(raw.split("const features = ", 1)[1])[
                        0
                    ]
                    if "const features = " in raw
                    else {}
                )
        except (ValueError, IndexError):
            raise web.HTTPBadRequest(text="Regenerate this player in Lumen.")
        edit = self._edit_file(request.match_info["song"])
        if edit.exists():
            features["corrections"] = json.loads(edit.read_text(encoding="utf8"))
        return web.Response(
            text=render_player(page.parent, fmt, words, features, track_title(page)),
            content_type="text/html",
            headers={"Referrer-Policy": "no-referrer", "Cache-Control": "no-store"},
        )

    async def media(self, request):
        page, fmt = self.lookup(request)
        name = request.match_info["file"]
        if name not in (f"instrumental.{fmt}", f"vocals.{fmt}"):
            raise web.HTTPNotFound()
        return web.FileResponse(track_file(page, Path(name).stem))

    def state(self):
        return {
            "songs": self.catalog(),
            "queue": self.queue,
            "room": self.room,
            "guests": sorted(
                (
                    {k: v for k, v in g.items() if k not in ("seat", "transport")}
                    for g in self.guests.values()
                    if "name" in g
                ),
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
            elif action == "next":
                # Consume exactly one playable entry, including last-second phone requests.
                while self.queue:
                    key = self.queue.pop(0)
                    if key in self.songs:
                        page = Path(self.songs[key])
                        if page.is_file() and track_file(page, "instrumental").is_file():
                            return web.json_response({"next": key})
                return web.json_response({"next": None})
            elif action == "pop" and self.queue:
                self.queue.pop(0)
            elif action == "lyrics" and data.get("id") in self.songs:
                changes = data.get("changes")
                if not isinstance(changes, dict) or not all(
                    i.isdigit()
                    and isinstance(text, str)
                    and 0 < len(text.strip()) <= 400
                    for i, text in changes.items()
                ):
                    raise ValueError("Invalid text")
                edit = self._edit_file(data["id"])
                if changes:
                    tmp = edit.with_suffix(".edits.tmp")
                    tmp.write_text(json.dumps(changes), encoding="utf8")
                    tmp.replace(edit)
                else:
                    edit.unlink(missing_ok=True)
                return web.json_response({"ok": True})
            elif action == "sample" and data.get("id") in self.songs:
                page = Path(self.songs[data["id"]])
                source = track_file(page, "instrumental")
                sample = await asyncio.to_thread(
                    subprocess.run,
                    [
                        imageio_ffmpeg.get_ffmpeg_exe(),
                        "-loglevel",
                        "error",
                        "-i",
                        str(source),
                        "-t",
                        "8",
                        "-ac",
                        "1",
                        "-b:a",
                        "96k",
                        "-f",
                        "mp3",
                        "pipe:1",
                    ],
                    capture_output=True,
                    timeout=30,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                if not sample.stdout or sample.returncode:
                    raise ValueError("Audio preview unavailable.")
                return web.json_response(
                    {
                        "sample": "data:audio/mpeg;base64,"
                        + base64.b64encode(sample.stdout).decode()
                    }
                )
            elif action == "export":
                if self.exporting:
                    raise ValueError("An export is already running.")
                self.exporting = True
                try:
                    file = await asyncio.to_thread(
                        export_video, Path(self.songs[data["id"]]), data
                    )
                    return web.json_response({"saved": str(file)})
                finally:
                    self.exporting = False
        except (OSError, ValueError, RuntimeError) as exc:
            return web.json_response({"error": str(exc)})
        return web.json_response(self.state())

    async def share_replay(self, request):
        owner = self.owner
        if (
            not owner
            or request.headers.get("Origin") != self.base
            or request.query.get("song") != self.shared
            or not request.content_length
            or request.content_length > 64 * 1024**2
        ):
            raise web.HTTPForbidden()
        data = await request.content.readexactly(request.content_length)
        if owner is not self.owner or not self.room:
            raise web.HTTPConflict()
        key = secrets.token_urlsafe(24)
        self.replay = (
            key,
            data,
            "audio/mp4" if request.content_type == "audio/mp4" else "audio/webm",
        )
        for peer in list(self.listeners):
            if peer in self.guests and not peer.closed:
                try:
                    await peer.send_json({"replay": key})
                except (RuntimeError, ConnectionError):
                    pass
        return web.json_response({"ok": True})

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

    async def broadcast(self, message, exclude=None):
        # A slow receiver must not build an ever-growing backlog of old vocals.
        for peer, guest in list(self.guests.items()):
            if peer is exclude or "name" not in guest or peer.closed:
                continue
            try:
                if isinstance(message, bytes):
                    if guest["transport"].get_write_buffer_size() < 65536:
                        await peer.send_bytes(message)
                else:
                    await peer.send_json(message)
            except (ConnectionError, RuntimeError):
                continue

    async def live(self, request):
        song = request.query.get("song")
        if (
            request.headers.get("Origin") != self.base
            or song not in self.songs
            or not self.room
        ):
            raise web.HTTPForbidden()
        ws = web.WebSocketResponse(heartbeat=10, max_msg_size=4 * 1024 * 1024)
        await ws.prepare(request)
        if self.owner:
            await self.owner.close(code=4001, message=b"Another player is now hosting")
        self.owner = ws
        if self.shared != song:
            for guest in self.guests.values():
                guest.update(ready=False, confirmed=False)
        self.shared = song
        self.replay = None
        self.listeners.clear()
        self.chart = None
        self.clock = None
        try:
            await ws.send_json(
                {"mode": self.room["mode"], "settings": self.state()["guests"]}
            )
            async for msg in ws:
                if ws is not self.owner or not self.room:
                    break
                if (
                    msg.type == WSMsgType.BINARY
                    and len(msg.data) == 2048
                    and self.room["mode"] == "together"
                ):
                    await self.broadcast(bytes([6, 0]) + msg.data)
                if msg.type != WSMsgType.TEXT:
                    continue
                data = json.loads(msg.data)
                if data.get("capture"):
                    self.listeners = {
                        ws for ws, g in self.guests.items() if g.get("confirmed")
                    }
                    self.replay = None
                if "quiz" in data:
                    await self.broadcast({"quiz": data["quiz"]})
                if "chart" in data:
                    self.chart = {"chart": data["chart"], "song": song}
                    await self.broadcast(self.chart)
                if "clock" in data:
                    self.clock = {"clock": data["clock"], "stamp": time.monotonic()}
                    await self.broadcast(self.clock)
                if data.get("mode") in ("blind", "together"):
                    self.room["mode"] = data["mode"]
                    await self.broadcast({"mode": data["mode"]})
                    await ws.send_json({"mode": data["mode"]})
        finally:
            if self.owner is ws:
                self.owner = None
                self.shared = self.clock = self.chart = None
                await self.broadcast({"offline": True})
        return ws

    async def backing(self, request):
        # Only the currently hosted instrumental is reachable from the guest network.
        key = request.match_info["id"]
        if key != self.shared or not self.room:
            raise web.HTTPNotFound()
        page = Path(self.songs[key])
        return web.FileResponse(
            track_file(page, "instrumental"),
            headers={"Cache-Control": "private, no-store"},
        )

    async def start_room(self, online=False):
        ip = "127.0.0.1" if online else private_ip()
        context = None
        if not online and (self.root / "cert.pem").is_file():
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(self.root / "cert.pem", self.root / "key.pem")
        token = secrets.token_urlsafe(20)
        app = web.Application()

        pin = f"{secrets.randbelow(100000000):08d}"
        failures = []

        async def enter(request):
            now = time.monotonic()
            failures[:] = [t for t in failures if now - t < 60]
            if request.method == "POST":
                if len(failures) >= 10:
                    raise web.HTTPTooManyRequests(
                        text="Retry in 60 s / Повторите через минуту"
                    )
                data = await request.post()
                if str(data.get("pin")) == pin:
                    raise web.HTTPSeeOther(location=f"/{token}/")
                failures.append(now)
            if request.method == "POST":
                raise web.HTTPSeeOther(location="/?retry=1")
            return web.FileResponse(Path(__file__).with_name("ui") / "enter.html")

        async def listen(request):
            if not self.replay or request.match_info["key"] != self.replay[0]:
                raise web.HTTPNotFound()
            return web.Response(
                body=self.replay[1],
                content_type=self.replay[2],
                headers={"Cache-Control": "private, no-store"},
            )

        app.router.add_get("/", enter)
        app.router.add_post("/", enter)
        app.router.add_get(f"/{token}/listen/{{key}}", listen)

        async def join(request):
            return web.FileResponse(
                Path(__file__).with_name("ui") / "phone.html",
                headers={"Referrer-Policy": "no-referrer"},
            )

        async def script(request):
            return web.FileResponse(
                Path(__file__).with_name("ui") / request.match_info["script"]
            )

        app.router.add_get(f"/{token}/{{script:(?:language|sound)[.]js}}", script)
        app.router.add_get(f"/{token}/", join)
        app.router.add_get(f"/{token}/voice", self.voice)
        app.router.add_get(f"/{token}/track/{{id}}", self.backing)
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
                "pin": pin,
                "address": self.origin,
                "mode": "blind",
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
                except (TimeoutError, ClientError, OSError):
                    pass
                await asyncio.sleep(5)
        self.room["failed"] = True

    async def stop_room(self):
        if self.probe:
            self.probe.cancel()
            await asyncio.gather(self.probe, return_exceptions=True)
            self.probe = None
        self.room = None
        self.seats.clear()
        self.replay = None
        self.listeners.clear()
        if self.owner:
            await self.owner.close(code=4000)
        await asyncio.gather(
            *(ws.close(code=4000) for ws in list(self.guests)), return_exceptions=True
        )
        if self.link:
            await self.link.close()
            self.link = None
        if self.site:
            await self.site.cleanup()
        self.site = self.room = None

    async def voice(self, request):
        if not self.room or request.headers.get("Origin") != self.origin:
            raise web.HTTPForbidden()
        now = time.monotonic()
        self.seats = {
            token: pair for token, pair in self.seats.items() if pair[1] > now
        }
        resume = request.query.get("seat", "")
        # A device can recover connectivity before the old socket's heartbeat expires.
        previous = next(
            (
                peer
                for peer, profile in self.guests.items()
                if profile["seat"] == resume
            ),
            None,
        )
        if previous is not None:
            old = self.guests.pop(previous)
            self.seats[resume] = (old["slot"], now + 30)
            asyncio.create_task(previous.close(code=4000))
        active = {g["slot"] for g in self.guests.values()}
        reserved = {pair[0] for pair in self.seats.values()}
        if resume in self.seats:
            slot = self.seats.pop(resume)[0]
        else:
            slot = next((i for i in range(6) if i not in active | reserved), None)
        if slot is None:
            raise web.HTTPServiceUnavailable(text="Room full")
        ws = web.WebSocketResponse(max_msg_size=16384, heartbeat=10)
        seat = secrets.token_urlsafe(18)
        guest = self.guests[ws] = {
            "slot": slot,
            "transport": request.transport,
            "seat": seat,
        }
        try:
            await ws.prepare(request)
            await ws.send_json(
                {
                    "songs": self.catalog(),
                    "slot": slot,
                    "seat": seat,
                    "mode": self.room["mode"],
                }
            )
            async for msg in ws:
                if not self.room or ws not in self.guests:
                    break
                if msg.type == WSMsgType.TEXT:
                    try:
                        data = json.loads(msg.data)
                    except ValueError:
                        break
                    if not isinstance(data, dict):
                        break
                    if type(data.get("ping")) in (float, int):
                        await ws.send_json(
                            {"pong": data["ping"], "stamp": time.monotonic()}
                        )
                    if (
                        "name" in data
                        and type(data.get("color")) is int
                        and data["color"] in range(6)
                    ):
                        guest.update(
                            name=str(data["name"])[:18] or f"Guest {slot + 1}",
                            color=data["color"],
                        )
                        await ws.send_json({"joined": True, "mode": self.room["mode"]})
                        if self.chart:
                            await ws.send_json(self.chart)
                        if self.clock:
                            await ws.send_json(self.clock)
                    if "name" in guest:
                        if type(data.get("pingMs")) is int:
                            guest["ping"] = max(0, min(data["pingMs"], 9999))
                        if type(data.get("offset")) is int:
                            guest["offset"] = max(-300, min(data["offset"], 300))
                        if type(data.get("avatar")) is int:
                            guest["avatar"] = data["avatar"] % 6
                        if data.get("fx") in (
                            "room",
                            "clean",
                            "chip",
                            "robot",
                            "echo",
                            "giant",
                        ):
                            guest["fx"] = data["fx"]
                            if self.owner and not self.owner.closed:
                                await self.owner.send_json(
                                    {"settings": self.state()["guests"]}
                                )
                        if (
                            type(data.get("answer")) is int
                            and self.owner
                            and not self.owner.closed
                        ):
                            await self.owner.send_json(
                                {"vote": slot, "answer": data["answer"]}
                            )
                        if "ready" in data:
                            guest["ready"] = bool(data["ready"])
                        if "confirmed" in data:
                            guest["confirmed"] = bool(
                                data["confirmed"]
                                and guest.get("mic")
                                and guest.get("ready")
                            )
                        if "mic" in data:
                            guest["mic"] = bool(data["mic"])
                            if not guest["mic"]:
                                guest["confirmed"] = False
                        if (
                            isinstance(data.get("add"), str)
                            and data["add"] in self.songs
                            and len(self.queue) < 100
                        ):
                            self.queue.append(data["add"])
                            await ws.send_json({"queued": True})
                elif (
                    msg.type == WSMsgType.BINARY
                    and "name" in guest
                    and len(msg.data) == 2056
                ):
                    if not self.owner or self.owner.closed:
                        continue
                    try:
                        await self.owner.send_bytes(bytes([slot, 0]) + msg.data)
                    except (ConnectionError, RuntimeError):
                        continue
                    if self.room["mode"] == "together":
                        await self.broadcast(
                            bytes([slot, 0]) + msg.data[8:], exclude=ws
                        )
        finally:
            self.listeners.discard(ws)
            removed = self.guests.pop(ws, None)
            if removed and self.room and "name" in guest and ws.close_code != 4002:
                self.seats[seat] = (slot, time.monotonic() + 30)
        return ws
