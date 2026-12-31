import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import numpy as np

from analysis_audio import pitch, profiles
from karaoke import store_track, write_player
from studio import Studio
from video_export import stamp, subtitles


class AnalysisTest(unittest.TestCase):
    def test_tone_and_silence(self):
        sample = 0.5 * np.sin(2 * np.pi * 220 * np.arange(16000) / 16000)
        self.assertAlmostEqual(pitch(sample[:1024]), 220, delta=2)
        self.assertEqual(pitch(np.zeros(1024)), 0)
        for hz in (70, 85, 110, 330, 660, 780):
            tone = np.sin(2 * np.pi * hz * np.arange(1024) / 16000)
            self.assertAlmostEqual(pitch(tone), hz, delta=hz * 0.01)
        data = profiles(sample, sample)
        self.assertEqual(len(data["notes"]), 10)
        self.assertEqual(len(data["levels"]), 20)
        self.assertEqual(len(data["voices"][0]), 17)
        json.dumps(data, allow_nan=False)

    def test_export(self):
        self.assertEqual(stamp(65.25), "0:01:05.25")
        text = subtitles(
            {
                "delay": 0.2,
                "rows": [
                    {
                        "name": "Singer",
                        "color": "#ffffff",
                        "words": [
                            {"start": 0, "end": 1, "text": "hello{test}"},
                            {"start": 1, "end": 2, "text": "world"},
                        ],
                    }
                ],
            }
        )
        self.assertIn("0:00:00.20", text)
        self.assertIn("hello(test)", text)
        self.assertIn("kf100", text)


class LibraryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / "Example (karaoke)"
        self.folder.mkdir()
        for fmt in ("mp3", "wav"):
            (self.folder / f"instrumental.{fmt}").write_bytes(b"test")
            self.page = write_player(self.folder, fmt, [[0, 1, "hello"]])
        self.studio = Studio(self.root)
        self.addCleanup(self.studio.close)

    def register(self, path):
        return asyncio.run_coroutine_threadsafe(
            self.studio.register(path), self.studio.loop
        ).result(5)

    def test_library_and_session_tracks(self):
        for name in ("vocals", "instrumental"):
            (self.folder / (name + ".wav")).write_bytes(name.encode())
        for keep in (True, False):
            dest = self.root / ("Library" if keep else "temporary")
            page = store_track(
                self.folder, "wav", [[0, 1, "Word"]], {}, dest, "Example - 1"
            )
            self.assertFalse(any(f.is_dir() for f in dest.iterdir()))
            url = self.register(page)
            with urlopen(url) as response:
                self.assertIn("<h1>Example - 1</h1>", response.read().decode())
            for name in ("vocals", "instrumental"):
                with urlopen(url + name + ".wav") as response:
                    self.assertEqual(response.read(), name.encode())
            saved = json.loads(self.studio.index.read_text())
            self.assertEqual(str(page) in saved.values(), keep)

    def test_guest_link_probe_and_close(self):
        class TestLink:
            proc = None
            returncode = None
            closed = False

            async def open(self, root, port):
                self.proc = self
                return f"http://127.0.0.1:{port}"

            async def close(self):
                self.closed = True

        async def run():
            with patch("studio.PhoneLink", TestLink):
                await self.studio.start_room(online=True)
                link = self.studio.link
                self.assertFalse(self.studio.room["ready"])
                await asyncio.wait_for(self.studio.probe, 3)
                self.assertTrue(self.studio.room["ready"])
                await self.studio.stop_room()
                self.assertTrue(link.closed)
                self.assertIsNone(self.studio.room)

        asyncio.run_coroutine_threadsafe(run(), self.studio.loop).result(6)

    def test_preferred_song_and_persistence(self):
        url = self.register(self.page)
        with urlopen(url, timeout=3) as response:
            self.assertIn('src="instrumental.wav"', response.read().decode())
        self.register(self.root)
        self.assertEqual(len(json.loads(self.studio.index.read_text())), 2)
        with urlopen(url + "instrumental.wav", timeout=3) as response:
            self.assertEqual(response.read(), b"test")

    def test_import_rebuilds_template_and_isolates_files(self):
        with self.page.open("a", encoding="utf8") as page:
            page.write("<script>untrusted_input()</script>")
        url = self.register(self.page)
        with urlopen(url, timeout=3) as response:
            self.assertNotIn(b"untrusted_input", response.read())
        with self.assertRaises(HTTPError) as denied:
            urlopen(url + "songs.json", timeout=3)
        self.assertEqual(denied.exception.code, 404)
        request = Request(
            self.studio.base + "/" + self.studio.key + "/control", data=b"{}"
        )
        with self.assertRaises(HTTPError) as denied:
            urlopen(request, timeout=3)
        self.assertEqual(denied.exception.code, 403)
