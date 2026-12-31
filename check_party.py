"""Party integration check with two separate browser contexts and synthetic audio only."""

import argparse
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


def play(browser, host_url, guest_url=None):
    errors = []

    def create():
        p = browser.new_page(viewport={"width": 420, "height": 870})
        p.set_default_timeout(12000)
        p.on("pageerror", lambda e: errors.append(str(e)))
        return p

    host = create()
    host.set_viewport_size({"width": 1280, "height": 840})
    host.goto(host_url)
    host.wait_for_function("audio.readyState>=2")
    host.click("#party")
    if guest_url:
        host.get_by_text("Share this song", exact=True).click()
    else:
        host.get_by_text("Start room", exact=True).click()
        host.wait_for_selector("#content img")
        guest_url = host.evaluate("roomState.room.url")
    host.wait_for_function("sending")
    print("Host connected")
    guests = []
    for i in range(2):
        p = create()
        if i == 0 and not guest_url.startswith("https:"):
            p.route(
                "**/track/*",
                lambda route: route.fulfill(status=503, body="Retry"),
                times=1,
            )
        if i == 1 and not guest_url.startswith("https:"):
            p.goto(host.evaluate("roomState.room.address"))
            p.fill("input", host.evaluate("roomState.room.pin"))
            p.click("button")
        else:
            p.goto(guest_url, timeout=30000)
        p.fill("#name", ["Alex", "Sam"][i])
        p.click("#join")
        p.wait_for_function("joined && chart && backing.readyState>=2", timeout=30000)
        p.click("#mic")
        p.wait_for_function("!!stream")
        p.click("#ready")
        if i == 1:
            p.locator("summary").first.click()
            p.select_option("#myFx", "echo")
        guests.append(p)
    a, b = guests
    host.wait_for_function("remote.size===2")
    host.get_by_text("Join with computer mic").click()
    host.wait_for_function("!!hostCapture")
    host.get_by_text("Use joined singers", exact=True).click()
    host.wait_for_function("count===3 && hostSeat===2")
    print("Three singers ready")
    host.click("#sound")
    host.select_option("#tempo", "1.15")
    host.select_option("#key", "3")
    host.select_option("#fx", "robot")
    host.click("#dismiss")
    a.click("#language")
    a.wait_for_function(
        "document.documentElement.lang==='ru' && !$('#mic').textContent.includes('Stop mic')"
    )
    a.click("#language")
    host.click("#battle")
    host.check("#autoClip")
    host.get_by_text("Room singers", exact=True).click()
    host.wait_for_function("audio.currentTime>1 && challenge?.phones")
    assert host.evaluate("!$('#lane').hidden && liveEffects()[1]==='echo'")
    for p in guests:
        p.wait_for_function(
            "!backing.paused && backing.currentTime>.4 && document.querySelector('#board').textContent.includes('Alex')"
        )
        p.wait_for_function(
            "clock.effect==='robot' && clock.key===3 && clock.rate===1.15 && clock.recording"
        )
        assert p.evaluate(
            "mode==='blind' && !nextPacket.size && monitor.gain.value===0"
        )
    assert host.evaluate("[...remote.values()].every(r=>r.monitor.gain.value===0)")
    print("Blind passed")
    host.click("#party")
    host.click('[data-mode="together"]')
    for i, p in enumerate(guests):
        p.wait_for_function(
            "mode==='together' && nextPacket.has(6) && nextPacket.size===2"
        )
        assert p.evaluate("!nextPacket.has(slot) && monitor.gain.value>0")
    assert host.evaluate("[...remote.values()].every(r=>r.monitor.gain.value>0)")
    print("Together passed, no self echo")
    host.evaluate("audio.pause();audio.currentTime=14")
    for p in guests:
        p.wait_for_function("backing.paused && Math.abs(backing.currentTime-14)<.2")
    host.click('[data-mode="blind"]')
    for p in guests:
        p.wait_for_function("mode==='blind' && monitor.gain.value===0")
        p.evaluate("nextPacket.clear()")
    host.evaluate("audio.play()")
    host.wait_for_timeout(1400)
    for p in guests:
        assert p.evaluate("nextPacket.size===0")
        assert (
            abs(p.evaluate("backing.currentTime") - host.evaluate("audio.currentTime"))
            < 0.65
        )
    print("Seek, resume and privacy switch passed")
    a.evaluate("ws.close()")
    a.wait_for_function("joined && stream===null && slot===0 && !backing.paused")
    a.click("#mic")
    host.wait_for_function("performance.now()-remote.get(0).last<400")
    host.click("#dismiss")
    host.click("#battle")
    for p in guests:
        p.wait_for_function(
            "document.querySelector('#board').textContent.includes('Results')"
        )
        assert p.inner_text("#board") == host.evaluate("board")
    print("Reconnection and shared standings passed")
    host.get_by_text("Listen & save").click()
    with host.expect_download() as download:
        host.locator("#content video + a").click()
    with av.open(download.value.path()) as clip:
        assert clip.streams.video and clip.streams.audio
        assert next(clip.decode(video=0)).width == 1280
    with av.open(download.value.path()) as clip:
        assert any(np.max(np.abs(f.to_ndarray())) > 0.001 for f in clip.decode(audio=0))
    print("Shared sound settings and performance clip passed")
    host.click("#dismiss")
    for p in guests:
        p.click("#ready")
    host.click("#battle")
    host.select_option("#gameMode", "replay")
    host.get_by_text("Room singers", exact=True).click()
    host.wait_for_function(
        "challenge?.game==='replay' && audio.currentTime>1 && !!recorders"
    )
    host.click("#battle")
    host.get_by_text("Play mix for participants").click()
    for p in guests:
        p.wait_for_function("$('#replay').readyState>=2")
        p.evaluate("$('#replay').pause()")
    print("Blind replay passed")
    host.click("#dismiss")
    host.click("#battle")
    host.get_by_text("Guess the song", exact=True).click()
    a.locator("#quiz button").first.click()
    host.wait_for_function("quizRound?.votes.has(0)")
    host.get_by_text("Reveal answer", exact=True).click()
    b.wait_for_function("$('#quiz').textContent.includes('♫')")
    host.click("#dismiss")
    print("Shared quiz passed")
    host.evaluate("takes.forEach(t=>t.saved=true)")
    original = a.evaluate("chart.song")
    host.click("#libraryBtn")
    host.get_by_text("Open", exact=True).click()
    host.wait_for_function("sending")
    for p in guests:
        p.wait_for_function(
            "id=>joined && chart.song!==id && backing.readyState>=2", arg=original
        )
    print("Room retained across songs")
    host.click("#party")
    host.get_by_text("Stop room", exact=True).click()
    host.wait_for_function("!sending")
    assert not errors, errors


def run(root, online=False):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="msedge",
            args=[
                "--use-fake-device-for-media-stream",
                "--use-fake-ui-for-media-stream",
                "--autoplay-policy=no-user-gesture-required",
                "--disable-background-timer-throttling",
            ],
        )
        server = Studio(root)
        try:
            samples = 0.02 * np.sin(2 * np.pi * 220 * np.arange(16000 * 65) / 16000)
            with wave.open(str(root / "instrumental.wav"), "wb") as f:
                f.setparams((1, 2, 16000, 0, "NONE", "NONE"))
                f.writeframes((samples * 32767).astype("<i2").tobytes())
            path = write_player(
                root,
                "wav",
                [[i, i + 0.8, f"Test {i}."] for i in range(65)],
                profiles(samples, samples),
            )
            second = root / "Other (karaoke)"
            second.mkdir()
            (second / "instrumental.wav").write_bytes(
                (root / "instrumental.wav").read_bytes()
            )
            write_player(second, "wav", [[0, 1, "Second."]])
            url = asyncio.run_coroutine_threadsafe(
                server.register(path), server.loop
            ).result(5)
            if online:

                async def prepare():
                    await server.start_room(online=True)
                    await server.probe
                    if not server.room["ready"]:
                        raise RuntimeError(
                            "The public guest link did not become reachable."
                        )
                    return server.room["url"]

                guest_url = asyncio.run_coroutine_threadsafe(
                    prepare(), server.loop
                ).result(1600)
                play(browser, url, guest_url)
            else:
                with patch("studio.private_ip", return_value="127.0.0.1"):
                    play(browser, url)
        finally:
            browser.close()
            server.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--online",
        action="store_true",
        help="Expose the temporary test room via Cloudflare using virtual mics and test tones only.",
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        run(Path(temp), online=args.online)
