import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import updater


def metadata(version="1.10.0"):
    return {
        "tag_name": "v" + version,
        "assets": [
            {
                "name": updater.ASSET,
                "state": "uploaded",
                "size": 4,
                "browser_download_url": f"https://github.com/{updater.REPO}/releases/download/v{version}/{updater.ASSET}",
                "digest": "sha256:" + hashlib.sha256(b"test").hexdigest(),
            }
        ],
    }


class UpdateTests(unittest.TestCase):
    def test_release_order(self):
        self.assertEqual(updater.release(metadata(), "1.9.9")["version"], "1.10.0")
        self.assertIsNone(updater.release(metadata(), "1.10.0"))
        self.assertIsNone(updater.release(metadata(), "2.0.0"))

    def test_invalid_release(self):
        for data in (
            metadata("1.5.1-beta"),
            dict(metadata(), draft=True),
            dict(metadata(), prerelease=True),
        ):
            with self.assertRaises(ValueError):
                updater.release(data)
        for key, bad in (
            ("digest", None),
            ("browser_download_url", "https://example.org"),
            ("size", updater.MAX_SIZE + 1),
            ("state", "new"),
        ):
            data = metadata()
            data["assets"][0][key] = bad
            with self.assertRaises(ValueError):
                updater.release(data, "1.0.0")

    def test_download_checks_before_writing(self):
        info = updater.release(metadata(), "1.0.0")
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for data in (b"bad!", b"tes", b"test too long", b"test"):
                response = io.BytesIO(data)
                response.geturl = lambda: info["url"]
                with patch("updater.request", return_value=response):
                    if data == b"test":
                        self.assertEqual(
                            updater.download(info, folder).read_bytes(), data
                        )
                    else:
                        with self.assertRaises(ValueError):
                            updater.download(info, folder)
                        self.assertEqual(list(folder.iterdir()), [])

    def test_changed_release_not_launched(self):
        with (
            patch("updater.installed", return_value=True),
            patch("updater.latest", return_value={"version": "2.0.1"}),
            patch("updater.subprocess.Popen") as launch,
        ):
            with self.assertRaises(ValueError):
                updater.start_update("2.0.0")
            launch.assert_not_called()
