import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from karaoke import Karaoke
from stems import StemSeparator


class AccelerationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.input = self.root / "speech.wav"
        self.input.touch()

    def test_separation_fallback(self):
        splitter = StemSeparator()
        calls = []

        def simulate(args, cancel, progress, device):
            calls.append(device)
            path = Path(args[args.index("-o") + 1])
            if device == "cuda":
                (path / "vocals.wav").write_bytes(b"incomplete")
                raise RuntimeError("GPU error")
            path.mkdir(exist_ok=True)
            (path / "vocals.wav").write_bytes(b"cpu vocals")
            (path / "no_vocals.wav").write_bytes(b"cpu backing")

        with (
            patch("accelerator.device", return_value="Test RTX"),
            patch("stems.ensure_ffmpeg_shim"),
            patch.object(splitter, "_run", side_effect=simulate),
        ):
            folder = Path(
                splitter.separate(
                    str(self.input),
                    str(self.root),
                    "karaoke",
                    "wav",
                    "44100",
                    "ffmpeg",
                    lambda: False,
                    Mock(),
                )
            )
        self.assertEqual(calls, ["cuda", "cpu"])
        self.assertEqual((folder / "vocals.wav").read_bytes(), b"cpu vocals")
        self.assertEqual((folder / "instrumental.wav").read_bytes(), b"cpu backing")

    def test_recognition_fallback(self):
        for name in ["vocals.wav", "instrumental.wav"]:
            (self.root / name).touch()
        gpu = Mock(returncode=1)
        gpu.communicate.return_value = (b"", b"CUDA failed")
        cpu = Mock(returncode=0)
        cpu.communicate.return_value = (b'[[[0,1,"OK"]],{}]', b"")
        with (
            patch("accelerator.device", return_value="Test RTX"),
            patch("karaoke.subprocess.Popen", side_effect=[gpu, cpu]) as start,
        ):
            page = Karaoke().build(self.root, "wav")
        self.assertEqual(
            [call.args[0][-1] for call in start.call_args_list], ["cuda", "cpu"]
        )
        self.assertTrue(page.exists())

    def test_cancel_does_not_restart(self):
        for name in ["vocals.wav", "instrumental.wav"]:
            (self.root / name).touch()
        karaoke = Karaoke()
        proc = Mock(returncode=1)

        def cancel():
            karaoke.cancel()
            return b"", b""

        proc.communicate.side_effect = cancel
        with (
            patch("accelerator.device", return_value="Test RTX"),
            patch("karaoke.subprocess.Popen", return_value=proc) as start,
            self.assertRaisesRegex(ValueError, "Cancelled"),
        ):
            karaoke.build(self.root, "wav")
        start.assert_called_once()
