import json
import tempfile
import unittest
from itertools import pairwise
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from karaoke import Karaoke, mark_fades, recognize, timed_words, write_player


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

    def test_vocal_reentry(self):
        import numpy as np

        samples = np.ones(16000 * 12, dtype=np.float32) * 0.1
        samples[38400:48000] = 0
        words = [[3, 4, "Return"], [10, 11, "Steady"]]
        mark_fades(samples, words)
        self.assertEqual(words, [[3, 4, "Return", True], [10, 11, "Steady"]])

    def test_colliding_words_keep_independent_cues(self):
        raw = [(1, 1, "One"), (1, 2, "two"), (1.8, 2.8, "three"), (3, 3, "four")]
        segment = SimpleNamespace(
            words=[SimpleNamespace(start=a, end=b, word=text) for a, b, text in raw]
        )
        words = timed_words([segment])
        self.assertEqual([w[2] for w in words], ["One", "two", "three", "four"])
        self.assertTrue(all(a < b for a, b, _ in words))
        self.assertTrue(all(a[1] <= b[0] for a, b in pairwise(words)))

    def test_accurate_recognition_and_offline_fallback(self):
        import numpy as np

        model = Mock()
        segment = SimpleNamespace(
            words=[
                SimpleNamespace(start=0, end=1, word="clear", probability=0.95),
                SimpleNamespace(start=1, end=2, word="maybe", probability=0.3),
            ]
        )
        model.transcribe.return_value = ([segment], None)
        for attempts, selected in [
            ([model], "turbo"),
            ([OSError(), OSError(), model], "small"),
        ]:
            with patch("faster_whisper.WhisperModel", side_effect=attempts) as load:
                words, info = recognize(np.ones(1600) * 0.05, "ru", "cpu", True)
                self.assertEqual(load.call_args_list[0].args[0], "turbo")
                self.assertEqual(info, {"recognizer": selected, "uncertain": [1]})
                self.assertEqual(len(words), 2)
                self.assertEqual(model.transcribe.call_args.kwargs["language"], "ru")

    def test_missing_pair(self):
        with (
            tempfile.TemporaryDirectory() as root,
            self.assertRaisesRegex(ValueError, "vocals and instrumental"),
        ):
            Karaoke().build(Path(root), "mp3")
