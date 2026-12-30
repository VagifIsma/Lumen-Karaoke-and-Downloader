import json
import tempfile
import unittest
from pathlib import Path

from karaoke import Karaoke, write_player


class PlayerTest(unittest.TestCase):
    def test_safe_offline_page(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / "А & Б (karaoke)"
            folder.mkdir()
            words = [[1, 2, "</script><script>alert(1)</script>"], [3, 4, "Привет"]]
            for fmt in ("wav", "mp3"):
                page = write_player(folder, fmt, words).read_text(encoding="utf8")
                self.assertIn(f'src="instrumental.{fmt}"', page)
                self.assertIn("А &amp; Б", page)
                self.assertEqual(page.count("</script>"), 1)
                raw = page.split("const words = ", 1)[1].split(";\n", 1)[0]
                self.assertEqual(json.loads(raw), words)

    def test_missing_pair(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaisesRegex(ValueError, "vocals and instrumental"):
                Karaoke().build(Path(root), "mp3")
