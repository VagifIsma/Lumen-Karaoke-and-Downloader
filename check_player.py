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
        root,
        "wav",
        [[0, 1, "First."], [2, 3, "Second."]],
        profiles(samples, samples) | {"uncertain": [2.0]},
    )
    url = asyncio.run_coroutine_threadsafe(server.register(path), server.loop).result(5)
    errors = []
    page = browser.new_page()
    page.set_default_timeout(8000)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(Path("ui/index.html").resolve().as_uri())
    page.evaluate("""() => {
        window.pywebview={api:{
          check_update:async()=>({version:"1.6.0",size:115000}),
          install_update:async v=>{window.updateRequested=v;return {error:"busy"};}
        }};
        initUpdates({version:"1.5.0",installed:true});
    }""")
    page.wait_for_selector("#updates.available")
    page.click("#updates")
    assert "1.6.0" in page.inner_text("#updateVersion")
    page.click("#updateAction")
    page.wait_for_function(
        "window.updateRequested==='1.6.0' && $('updateInfo').innerText.includes('Finish')"
    )
    page.click("#updateClose")
    print("Update offer and busy guard passed")
    page.evaluate("""() => {
      state.audioMode="karaoke";state.stemsOk=true;state.gpuAvailable=true;
      state.gpuInstalled=true;state.gpuEnabled=true;state.deviceName="Test GPU";
      window.pywebview.api.set_gpu=async on=>({name:on?"Test GPU":"CPU"});
      renderGPU();syncLayout();
    }""")
    page.click("#gpuToggle")
    page.wait_for_function("!state.gpuEnabled && $('gpuLabel').textContent==='CPU'")
    page.click("#gpuToggle")
    page.wait_for_function("state.gpuEnabled && $('gpuLabel').textContent==='Test GPU'")
    print("GPU selector passed")
    page.click("#language")
    assert page.evaluate(
        'document.documentElement.lang==="ru" && document.querySelector("#library").textContent.includes("\u0411")'
    )
    page.click("#language")
    page.evaluate("""() => {
        window.launches=[];
        window.pywebview={api:{
          get_progress:async()=>({status:'done',karaoke_format:'wav'}),
          sing_along:async(...args)=>{launches.push(args);return {ok:true}},
          set_language:()=>{}
        }};
        window.lumenLanguage("ru");
        state.audioMode="karaoke";syncLayout();
        $("keepSong").checked=false; $("accurate").checked=true;
        $("lyricsLanguage").value="en";
        startPoll();
    }""")
    page.wait_for_function(
        "launches.length===1 && document.querySelector('#sing').hidden"
    )
    assert page.evaluate("launches") == [["ru", "en", False, True]]
    assert page.is_hidden("#openFolderBtn") and page.is_hidden("#folderRow")
    page.goto(url + "?lang=ru")
    page.wait_for_function("audio.readyState>=2 && !!roomState")
    assert page.evaluate("document.documentElement.lang==='ru'")
    page.click("#editLyrics")
    assert page.locator(".correction.review").count() == 1
    page.locator(".editBar button").first.click()
    assert page.evaluate("document.activeElement.closest('.review') !== null")
    page.locator(".correction input").first.fill("Fixed text.")
    page.locator(".editBar button").nth(-2).click()
    page.wait_for_function("lyric(0)==='Fixed text.' && !panel.open")
    page.reload()
    page.wait_for_function("lyric(0)==='Fixed text.' && lines[0].length===2")
    assert page.evaluate("lines[0][0].start===0 && lines[0][1].end===1")
    page.click("#editLyrics")
    page.locator(".editBar button").last.click()
    page.locator(".editBar button").nth(-2).click()
    page.wait_for_function("lyric(0)==='First.' && !panel.open")
    print("Automatic opening, language handoff and persistent lyric corrections passed")
    page.click("#sound")
    assert page.evaluate(
        "document.documentElement.lang==='ru' && $('#heading').textContent !== 'Sound & FX'"
    )
    for fx in ("chip", "giant", "echo", "robot", "clean"):
        page.select_option("#fx", fx)
    page.click("#dismiss")
    page.click("#language")
    for steps in (-6, 0, 6):
        measured = page.evaluate(
            """async steps => {
            const c = new OfflineAudioContext(1,48000,48000);
            const tone = c.createOscillator();
            tone.frequency.value = 220;
            pitchBus(c,tone,c.destination)(steps);
            tone.start();
            const data = (await c.startRendering()).getChannelData(0);
            return frequency(data.slice(24000,28096),48000);
        }""",
            steps,
        )
        expected = 220 * 2 ** (steps / 12)
        assert abs(measured - expected) < 0.02 * expected, (steps, measured)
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
    page.evaluate("count=2;sections=[{at:0,role:0},{at:1,role:1}];applyParts()")
    for mode in ("chaos", "memory", "roulette", "sudden", "battle"):
        page.click("#battle")
        if mode == "memory":
            page.click("#dismiss")
            page.click("#language")
            page.click("#battle")
            assert (
                page.locator('#gameMode option[value="memory"]').inner_text()
                != "Memory"
            )
            page.click("#dismiss")
            page.click("#language")
            page.click("#battle")
        page.select_option("#gameMode", mode)
        page.get_by_text("Computer mic", exact=True).click()
        page.wait_for_function("!!challenge && !starting")
        page.evaluate("audio.pause()")
        assert page.evaluate("!$('#lane').hidden")
        if mode == "chaos":
            assert page.evaluate(
                "()=>{const a=liveEffects()[6]; audio.currentTime=3;return a!=='clean'}"
            )
        if mode == "memory":
            assert page.evaluate("rows[0].phrase.textContent.includes('•')")
        if mode == "roulette":
            assert page.evaluate("sections[0].role!==sections[1].role")
        if mode == "sudden":
            assert page.evaluate("""()=>{ const p=challenge.players[0];p.seen.clear();p.misses=0;
                for(let i=0;i<10;i++)scoreSample(0,(i+.1)/10,()=>0);
                return p.out && rank(p)==='OUT'; }""")
        page.click("#battle")
        if mode == "battle":
            assert page.evaluate("board.includes('🔵')")
        page.click("#dismiss")
        assert page.evaluate(
            "rows[0].phrase.textContent.includes('First') && sections[0].role===0"
        )
    print("Chaos, memory, roulette, elimination and teams passed")
    page.evaluate("count=1;arrange();applyParts()")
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
        phone.locator("summary").last.click()
        phone.click("#add")
        phone.click("#mic")
        page.wait_for_function("hasPhones()")
        assert len(server.queue) == 1
        page.get_by_text("Use joined singers").click()
        page.click("#party")
        page.get_by_text("Stop room").click()
        page.wait_for_function("!$('#panel').open")
        assert not server.room
    other = root / "Other (karaoke)"
    other.mkdir()
    (other / "instrumental.wav").write_bytes((root / "instrumental.wav").read_bytes())
    page2 = write_player(other, "wav", [[0, 1, "Test."]])
    url2 = asyncio.run_coroutine_threadsafe(server.register(page2), server.loop).result(
        5
    )
    assert page.locator("#theme option:enabled").count() == 11
    for theme in [
        "sunset",
        "rain",
        "orbital",
        "stage",
        "waves",
        "embers",
        "grid",
        "bokeh",
    ]:
        page.select_option("#theme", theme)
        assert page.evaluate(
            "getComputedStyle(scene,'::before').backgroundImage!=='none'"
        )
    page.click("#libraryBtn")
    assert page.is_checked("#autoAdvance")
    page.uncheck("#autoAdvance")
    page.click("#dismiss")
    page.evaluate("async()=>{audio.currentTime=audio.duration-.25; await audio.play()}")
    page.wait_for_function("audio.ended")
    assert len(server.queue) == 1
    page.click("#libraryBtn")
    page.check("#autoAdvance")
    page.get_by_text("Random song", exact=True).click()
    page.wait_for_url(url2 + "#play")
    page.wait_for_function("!audio.paused && audio.readyState>=2")
    assert page.evaluate("scene.className==='bokeh'")
    page.evaluate("audio.currentTime=audio.duration-.25")
    page.wait_for_url(url + "#play")
    page.wait_for_function("!audio.paused && audio.currentTime>0")
    assert not server.queue
    # A repeat must restart the same page, even if its cached queue was empty.
    page.evaluate(
        "async()=>{await control('add',{id:songId});roomState.queue=[];audio.currentTime=audio.duration-.25}"
    )
    page.wait_for_function("!audio.paused && audio.currentTime<2")
    assert not server.queue
    page.evaluate("audio.currentTime=audio.duration-.25")
    page.wait_for_function("audio.ended")
    assert page.url == url + "#play"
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
                ],
            )
            check(browser, root, server)
            browser.close()
            print("Pitch, two downloads, MP4, phone input and queue passed.")
        finally:
            server.close()
