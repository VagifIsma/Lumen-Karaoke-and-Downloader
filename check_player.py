"""Optional Edge smoke test. Uses a virtual microphone and temporary files."""

import asyncio
import tempfile
import wave
from pathlib import Path
from unittest.mock import patch

import av
import numpy as np
from playwright.sync_api import sync_playwright

from analysis_audio import profiles
from karaoke import write_player
from studio import Studio


def check(browser, root, server):
    samples = np.zeros(16000 * 10, dtype=np.float32)
    samples[:16000] = 0.1 * np.sin(2 * np.pi * 220 * np.arange(16000) / 16000)
    for stem in ("vocals", "instrumental"):
        with wave.open(str(root / f"{stem}.wav"), "wb") as f:
            f.setparams((1, 2, 16000, 0, "NONE", "NONE"))
            f.writeframes((samples * 32767).astype("<i2").tobytes())
    path = write_player(
        root, "wav", [[0, 1, "First."], [2, 3, "Second."]], profiles(samples, samples)
    )
    url = asyncio.run_coroutine_threadsafe(server.register(path), server.loop).result(5)
    errors = []
    page = browser.new_page()
    page.set_default_timeout(8000)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url)
    page.wait_for_function("audio.readyState>=2 && !!roomState")
    for rate in (44100, 48000):
        for tone in (70, 85, 110, 160, 220, 330, 440, 560, 780):
            hz = page.evaluate(
                """([f,r])=>frequency(Float32Array.from({length:4096},
              (_,i)=>.25*Math.sin(i*2*Math.PI*f/r)),r)""",
                [tone, rate],
            )
            assert abs(hz - tone) < tone * 0.01, (tone, hz)
    assert page.evaluate(
        "frequency(new Float32Array(4096),48000)===0 && grade(440,220)===3 && grade(0,220)===0"
    )
    page.click("#battle")
    page.get_by_text("Computer mic", exact=True).click()
    page.wait_for_function("!!challenge")
    page.click("#record")
    page.get_by_text("Record with computer mic").click()
    page.wait_for_function("recorders?.length===2")
    page.wait_for_function("audio.currentTime>1.2")
    page.click("#record")
    page.wait_for_function("takes.length===2")
    page.click("#battle")
    page.get_by_text("Listen & save").click()
    for i in range(2):
        with page.expect_download() as download:
            page.locator("#content a").nth(i).click()
        dest = root / f"take{i}.webm"
        download.value.save_as(dest)
        with av.open(str(dest)) as recording:
            assert any(
                np.max(np.abs(frame.to_ndarray())) > 0.001
                for frame in recording.decode(audio=0)
            )
    with page.expect_download() as download:
        page.get_by_text("Save MP3", exact=True).first.click()
    download.value.save_as(root / "take.mp3")
    with av.open(str(root / "take.mp3")) as recording:
        assert recording.streams.audio[0].codec_context.name.startswith("mp3")
    page.click("#dismiss")
    page.click("#export")
    page.wait_for_function("!$('#export').disabled", timeout=30000)
    with av.open(str(root / "Sing along.mp4")) as mp4:
        assert mp4.streams.video and mp4.streams.audio
    with patch("studio.private_ip", return_value="127.0.0.1"):
        page.click("#party")
        page.get_by_text("Start room").click()
        page.wait_for_selector("#content img")
        phone = browser.new_page()
        phone.on("pageerror", lambda e: errors.append(str(e)))
        phone.goto(server.room["url"])
        phone.fill("#name", "Guest")
        phone.click("#join")
        phone.click("summary")
        phone.click("#add")
        phone.click("#mic")
        page.wait_for_function("hasPhones()")
        assert len(server.queue) == 1
        page.get_by_text("Use joined singers").click()
        page.click("#party")
        page.get_by_text("Stop room").click()
        page.wait_for_function("!$('#panel').open")
        assert not server.room
    assert not errors, errors


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        root = Path(folder)
        server = Studio(root)
        try:
            browser = pw.chromium.launch(
                channel="msedge",
                args=[
                    "--use-fake-device-for-media-stream",
                    "--use-fake-ui-for-media-stream",
                    "--autoplay-policy=no-user-gesture-required",
                ],
            )
            check(browser, root, server)
            browser.close()
            print("Pitch, two downloads, MP4, phone input and queue passed.")
        finally:
            server.close()
