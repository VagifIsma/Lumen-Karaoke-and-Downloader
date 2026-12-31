// Monitor remote voices only in Together mode. Never route the local mic to its own speaker.
const hosted = location.hostname === "127.0.0.1";
const songId = location.pathname.split("/").at(-2);
const vocal = $("#vocal"),
  panel = $("#panel"),
  content = $("#content");
const takes = [],
  remote = new Map();
let ctx, master, dry, mix, mic, recorders, challenge, roomState, noticeTimer, live;
function notify(text) {
  $("#notice").textContent = text;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => ($("#notice").textContent = ""), 5500);
}
function button(parent, title, action) {
  const el = element("button", parent, title);
  el.onclick = action;
  return el;
}
function show(title) {
  $("#heading").textContent = title;
  content.replaceChildren();
  if (!panel.open) panel.showModal();
}
$("#dismiss").onclick = () => panel.close();
panel.onclose = () => content.querySelectorAll("audio,video").forEach((el) => el.pause());
function initAudio() {
  if (!ctx) {
    ctx = new AudioContext();
    dry = ctx.createMediaStreamDestination();
    mix = ctx.createMediaStreamDestination();
    master = ctx.createAnalyser();
    master.fftSize = 512;
    if (hosted) {
      const source = ctx.createMediaElementSource(audio);
      shiftMusic = pitchBus(ctx, source, master);
      shiftGuide = pitchBus(ctx, ctx.createMediaElementSource(vocal), ctx.destination);
      shiftMusic(0);
      shiftGuide(0);

      monitorOutput = ctx.createGain();
      monitorOutput.gain.value = voiceMode === "together" ? 1 : 0;
      monitorOutput.connect(ctx.destination);

      master.connect(ctx.destination);
      musicDelay = ctx.createDelay(1);
      master.connect(musicDelay).connect(mix);
    }
  }
  return ctx.resume();
}
function inputNode(source, id = 6, monitor = null) {
  const meter = ctx.createAnalyser();
  meter.fftSize = 4096;
  source.connect(meter);
  meter.connect(dry);
  const compressor = ctx.createDynamicsCompressor();
  compressor.threshold.value = -10;
  if (hosted) {
    const out = ctx.createGain(),
      delay = ctx.createDelay(1);
    const fx = voiceBus(ctx, out);
    meter.connect(compressor).connect(fx.input);
    out.connect(delay).connect(mix);
    if (monitor) out.connect(monitor).connect(monitorOutput);
    processing.set(id, { fx, delay });
    liveEffects();
    alignMix();
  }
  return meter;
}
async function localMic() {
  await initAudio();
  if (mic) return;
  if (!navigator.mediaDevices?.getUserMedia)
    throw Error("Open the song from Lumen's local library to enable microphone access.");
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, autoGainControl: false },
  });
  const source = ctx.createGain();
  source.gain.value = micLevel;
  ctx.createMediaStreamSource(stream).connect(source);
  mic = { stream, source, meter: inputNode(source) };
}
function release() {
  if (!recorders && !challenge && !hostCapture && mic) {
    mic.stream.getTracks().forEach((t) => t.stop());
    mic.meter.disconnect();
    processing.get(6)?.fx.select("clean");
    processing.delete(6);
    mic = null;
  }
}
function syncGuide() {
  vocal.volume = (Number($("#guide").value) / 100) * audio.volume;
  vocal.muted = audio.muted;
  vocal.playbackRate = audio.playbackRate;
  if (audio.paused || !vocal.volume) {
    vocal.pause();
    return;
  }
  if (Math.abs(vocal.currentTime - audio.currentTime) > 0.075) vocal.currentTime = audio.currentTime;
  if (vocal.paused)
    vocal.play().catch(() => notify("Keep the matching vocals file beside the instrumental."));
}
$("#guide").oninput = syncGuide;
for (const event of ["playing", "pause", "seeked", "timeupdate", "volumechange", "ratechange"])
  audio.addEventListener(event, syncGuide);
audio.addEventListener("waiting", () => vocal.pause());
audio.addEventListener("play", () => {
  initAudio();
  animate();
});
function listTakes() {
  show("Your takes");
  element("p", content, "Save the versions you want before leaving this page.");
  if (!takes.length) element("small", content, "Press Record to start a take.");
  for (const take of takes.slice().reverse()) {
    element("h3", content, take.title);
    const player = element(take.video ? "video" : "audio", content);
    player.style.maxWidth = "100%";
    player.controls = true;
    player.onplay = () =>
      content.querySelectorAll("audio,video").forEach((other) => {
        if (other !== player) other.pause();
      });
    player.src = take.url;
    const save = element("a", content, "Save " + take.ext.toUpperCase());
    save.href = take.url;
    save.onclick = () => {
      take.saved = true;
    };
    save.download = $("h1").textContent + " - " + take.title + "." + take.ext;
    if (hosted && !take.video) {
      const mp3 = button(content, "Save MP3", async () => {
        mp3.disabled = true;
        mp3.textContent = "Converting…";
        try {
          const source = await fetch(take.url).then((r) => r.blob());
          const response = await fetch("../mp3", { method: "POST", body: source });
          if (!response.ok) throw Error("Save the original recording instead.");
          const link = document.createElement("a");
          link.download = save.download.replace(/\.[^.]+$/, ".mp3");
          link.href = URL.createObjectURL(await response.blob());
          link.click();
          take.saved = true;
          setTimeout(() => URL.revokeObjectURL(link.href), 60000);
        } catch (e) {
          element("small", content, e.message);
        } finally {
          mp3.disabled = false;
          mp3.textContent = "Save MP3";
        }
      });
    }
    button(content, "Discard", () => {
      if (
        !take.saved &&
        !confirm(
          document.documentElement.lang === "ru"
            ? "Удалить несохранённую запись?"
            : "Discard this unsaved take?",
        )
      )
        return;
      player.pause();
      URL.revokeObjectURL(take.url);
      takes.splice(takes.indexOf(take), 1);
      $("#takes").textContent = "Takes · " + takes.length;
      listTakes();
    });
  }
}
$("#takes").onclick = () => {
  audio.pause();
  listTakes();
};
function recorder(stream, title, video = false) {
  const rec = new MediaRecorder(stream, video ? { videoBitsPerSecond: 1800000 } : {}),
    chunks = [];
  rec.ondataavailable = (e) => {
    if (e.data.size) chunks.push(e.data);
  };
  rec.finished = new Promise(
    (resolve) =>
      (rec.onstop = () => {
        if (chunks.length) {
          const type = chunks[0].type || rec.mimeType;
          const blob = new Blob(chunks, { type });
          takes.push({
            title,
            url: URL.createObjectURL(blob),
            video,
            ext: type.includes("mp4") ? (video ? "mp4" : "m4a") : type.includes("ogg") ? "ogg" : "webm",
          });
        }
        resolve();
      }),
  );
  return rec;
}
async function stopTake() {
  if (!recorders) return;
  const active = recorders;
  recorders = null;
  $("#record").disabled = true;
  for (const r of active) if (r.state !== "inactive") r.stop();
  release();
  await Promise.all(active.filter((r) => r.started).map((r) => r.finished));
  $("#record").disabled = false;
  $("#record").classList.remove("live");
  $("#record").textContent = "● Record";
  $("#takes").textContent = "Takes · " + takes.length;
  if (!challenge && !audio.ended) {
    audio.pause();
    listTakes();
  }
}
let takeNumber = 0;
async function startTake(local, clip = false) {
  panel.close();
  $("#record").disabled = true;
  try {
    await initAudio();
    if (local) await localMic();
    else if (!hasPhones()) throw Error("Start a phone mic first.");
    const title = "Take " + ++takeNumber;
    alignMix();
    recorders = [recorder(dry.stream, title + " · Voices")];
    if (hosted) recorders.push(recorder(mix.stream, title + " · Mix"));
    if (clip && hosted) {
      try {
        recorders.push(clipRecorder(title));
      } catch {
        notify("Video unavailable. Recording audio only.");
      }
    }
    for (const r of recorders) {
      try {
        r.start(1000);
        r.started = true;
      } catch (error) {
        const tracks = r.stream.getVideoTracks();
        if (!tracks.length) throw error;
        tracks.forEach((track) => track.stop());
        notify("Video unavailable. Recording audio only.");
      }
    }
    $("#record").classList.add("live");
    $("#record").textContent = "■ Stop recording";
    await audio.play();
  } catch (e) {
    notify(e.message);
    if (recorders) await stopTake();
    release();
  } finally {
    $("#record").disabled = false;
  }
}
$("#record").onclick = () => {
  if (recorders) return stopTake();
  show("Record a take");
  element(
    "p",
    content,
    "Use headphones. Recording follows playback, including all live phone mics. Tell everyone before recording.",
  );
  const clip = hosted && clipOption();
  button(content, "Record with computer mic", () => startTake(true, clip.checked));
  if (hasPhones()) button(content, "Phone mics only", () => startTake(false, clip.checked));
};
for (const event of ["pause", "playing"])
  audio.addEventListener(event, () => {
    for (const r of recorders || []) {
      if (audio.paused && r.state === "recording") r.pause();
      if (!audio.paused && r.state === "paused") r.resume();
    }
  });
window.addEventListener("beforeunload", (e) => {
  if (recorders || takes.some((t) => !t.saved)) {
    e.preventDefault();
    e.returnValue = "";
  }
});
window.addEventListener("pagehide", () => {
  mic?.stream.getTracks().forEach((t) => t.stop());
  live?.close();
});

const grades = ["Miss", "Good", "Great", "Perfect"];
function scoreSample(i, t, measure) {
  const p = challenge.players[i],
    index = Math.floor(t * 10);
  if (countdown || !p || p.out || p.seen.has(index)) return;
  const ref = features.notes[index];
  if (!ref) return;
  const n = lines.findIndex(
    (line) => t - delay >= line[0].start - 0.05 && t - delay <= line.at(-1).end + 0.05,
  );
  if (n < 0 || (rows[n].who !== -1 && rows[n].who !== i)) return;
  p.seen.add(index);
  const target = ref * 2 ** (transpose / 12),
    hz = measure();
  const g = grade(hz, target);
  traceNote(p.trace, index, hz, target, g === 3);
  p.misses = g ? 0 : p.misses + 1;
  if (challenge.game === "sudden" && p.misses >= 10) p.out = true;
  p.bins[g]++;
  p.total++;
  p.hits += g;
  p.combo = g ? p.combo + 1 : 0;
  p.streak = Math.max(p.streak, p.combo);
  p.points += [0, 30, 65, 100][g] * Math.min(4, 1 + Math.floor(p.combo / 15));
  $("#gameNote").textContent = p.name + " · " + grades[g] + " ×" + p.combo;
  challenge.glow = Math.max(challenge.glow, g / 3);
  $("#points").textContent = challenge.players
    .map((p) => p.name + " " + (p.out ? "OUT" : p.points))
    .join(" · ");
}
function score() {
  if (!challenge || audio.paused || audio.seeking || !mic) return;
  challenge.players.forEach((p, i) => {
    if (challenge.phones && i !== hostSeat) return;
    scoreSample(i, audio.currentTime - (0.06 + localOffset / 1000) * audio.playbackRate, () => {
      mic.meter.getFloatTimeDomainData(challenge.buffer);
      return frequency(challenge.buffer, ctx.sampleRate);
    });
  });
}
async function playGame(phones) {
  if (starting) return;
  const game = $("#gameMode")?.value || "classic";
  if (["roulette", "battle"].includes(game) && count < 2)
    return element("p", content, "Choose two or more singers.");
  if (game === "replay" && !phones) return element("p", content, "Choose Room singers for this mode.");
  const clip = phones && $("#autoClip")?.checked;
  starting = true;
  audio.pause();
  panel.close();
  try {
    await initAudio();
    if (!phones) await localMic();
    else if (
      !Array.from({ length: count }, (_, i) =>
        i === hostSeat && hostCapture ? { last: performance.now() } : remote.get(i),
      ).every((r) => r && performance.now() - r.last < 1500)
    ) {
      throw Error("Start a live phone mic for each singer first.");
    }
    board = "";
    replayMix = null;
    if (game === "replay") {
      publish({ mode: "blind" });
      updateMode("blind");
      publish({ capture: true });
    }
    challenge = {
      game,
      id: Date.now(),
      phones,
      seen: new Set(),
      buffer: new Float32Array(4096),
      glow: 0,
      players: names.slice(0, count).map((name, i) => ({
        name: (game === "battle" ? (i % 2 ? "🟠 " : "🔵 ") : "") + name,
        team: i % 2,
        color: colors[i],
        trace: [],
        bins: [0, 0, 0, 0],
        misses: 0,
        seen: new Set(),
        points: 0,
        total: 0,
        hits: 0,
        combo: 0,
        streak: 0,
      })),
    };
    $("#parts").disabled = true;
    $("#battle").textContent = "Finish round";
    audio.currentTime = 0;
    beginRound();
    $("#record").disabled = true;
    $("#battle").disabled = true;
    audio.controls = false;
    await countIn(phones);
    if (clip || game === "replay") {
      challenge.clip = true;
      await startTake(false, clip);
      challenge.take = takeNumber;
      if (!recorders) throw Error("Could not start recording.");
    } else await audio.play();
  } catch (e) {
    const failed = challenge;
    challenge = null;
    if (failed) finishRound(failed);
    release();
    $("#parts").disabled = false;
    $("#battle").textContent = "Pitch challenge";
    notify(e.message);
  } finally {
    starting = false;
    $("#record").disabled = false;
    $("#battle").disabled = false;
    audio.controls = true;
  }
}
function results() {
  const round = challenge,
    players = round.players;
  challenge = null;
  finishRound(round);
  if (round.game === "replay") replayMix = takes.find((t) => t.title === "Take " + round.take + " · Mix");
  release();
  $("#battle").textContent = "Pitch challenge";
  $("#parts").disabled = false;
  $("#points").textContent = $("#gameNote").textContent = "";
  const accuracy = (p) => (p.total ? p.hits / (3 * p.total) : 0);
  players.sort(
    (a, b) => Number(!!a.out) - Number(!!b.out) || accuracy(b) - accuracy(a) || b.points - a.points,
  );
  board =
    "Results · accuracy\n" +
    (round.game === "battle" ? teamScore(players) + "\n" : "") +
    players
      .map(
        (p, i) =>
          i +
          1 +
          ". " +
          p.name +
          " · " +
          rank(p) +
          " · " +
          (p.total ? Math.round(accuracy(p) * 100) + "%" : "—") +
          " · " +
          p.points +
          " pts · ★ " +
          p.bins[3] +
          " · ×" +
          p.streak,
      )
      .join("\n");
  publishClock();
  show("Round results");
  if (round.game === "battle") element("h3", content, teamScore(players));
  if (round.game === "replay") showReplay();
  element(
    "h3",
    content,
    players.every((p) => p.out)
      ? "No survivors"
      : players[0].hits
        ? "Top accuracy · " + players[0].name
        : "No matching notes",
  );
  for (const p of players) {
    const line = element("div", content);
    line.className = "group";
    element("b", line, p.name + " · " + rank(p));
    element(
      "small",
      line,
      "★ " + p.bins[3] + "   ◆ " + p.bins[2] + "   ● " + p.bins[1] + "   ✕ " + p.bins[0],
    );
    element(
      "span",
      line,
      p.total
        ? Math.round(100 * accuracy(p)) + "% · " + p.points + " pts · Best combo " + p.streak
        : "No scored notes",
    );
  }
  element("small", content, "★ Perfect · ◆ Great · ● Good · ✕ Miss");
  if (takes.length) button(content, "Listen & save", listTakes);
  if (roomState?.queue.length) button(content, "Queue", library);
}
$("#battle").onclick = async () => {
  if (challenge) {
    audio.pause();
    if (challenge.clip) await stopTake();
    if (challenge) results();
    return;
  }
  if (!features.notes?.some(Boolean)) {
    show("Pitch challenge");
    element("p", content, "No reference pitches. Regenerate the song with Sing along.");
    if (hosted) button(content, "Guess the song", startQuiz);
    return;
  }
  if (recorders) return notify("Stop recording before restarting the song.");
  show("Pitch challenge");
  roundChoices();
  element(
    "p",
    content,
    "Sing the highlighted part. Octaves count. Ranking uses average accuracy so longer solos don't decide the winner. Use headphones.",
  );
  element(
    "small",
    content,
    "A shared mic scores the same sound for everyone on Together lines. Phone mode gives each singer a separate input.",
  );
  if (hasPhones()) clipOption();
  const actions = element("p", content);
  button(actions, "Computer mic", () => playGame(false));
  if (hasPhones())
    button(actions, "Room singers", async () => {
      const state = await control("list");
      roster = state.guests;
      if (
        state.guests.length + (hostCapture ? 1 : 0) !== count ||
        state.guests.some((g, i) => g.slot !== i || !g.ready || !g.mic || !g.confirmed)
      ) {
        element("p", content, "Press Ready to sing on each device, then use Party → Use joined singers.");
        return;
      }
      await playGame(true);
    });
};
audio.addEventListener("ended", async () => {
  const wasRecording = !!recorders;
  if (recorders && musicDelay?.delayTime.value) {
    for (const r of recorders) if (r.state === "paused") r.resume();
    await new Promise((resolve) => setTimeout(resolve, musicDelay.delayTime.value * 1000));
  }
  await stopTake();
  if (challenge) results();
  else if (wasRecording) listTakes();
  else if (hosted && audio.ended && autoAdvance) await playNext();

});
// Beat-reactive lights and the upcoming handoff.
const canvas = $("#meter"),
  paint = canvas.getContext("2d");
const bins = new Uint8Array(256);
let animation,
  lastScore = 0;
function animate(now = 0) {
  cancelAnimationFrame(animation);
  if (!ctx || audio.paused) return;
  if (now - lastScore >= 75) {
    score();
    lastScore = now;
  }
  if (challenge) {
    pitchLane($("#lane"), features.notes, audio.currentTime, transpose, challenge.players);
    if (challenge.game === "chaos") liveEffects();
  }
  master.getByteFrequencyData(bins);
  const level = (features.levels?.[Math.floor(audio.currentTime * 20)] || 0) / 100;
  const glow = challenge?.glow || 0;
  if (challenge) challenge.glow *= 0.96;
  if (canvas.width !== innerWidth || canvas.height !== canvas.clientHeight) {
    canvas.width = innerWidth;
    canvas.height = canvas.clientHeight;
  }
  const W = canvas.width,
    H = canvas.height;
  paint.clearRect(0, 0, W, H);
  const time = audio.currentTime - delay;
  const rest = start(shown) - time > 2 || time - lines[shown].at(-1).end > 1;
  if ($("#theme").value !== "still" && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
    const light = paint.createRadialGradient(W / 2, H, 0, W / 2, H, W * 0.65);
    light.addColorStop(0, "rgba(76,242,202," + (0.08 + level * 0.15 + glow * 0.25) + ")");
    light.addColorStop(1, "transparent");
    paint.fillStyle = light;
    paint.fillRect(0, 0, W, H);
    for (let i = 0; i < 84; i++) {
      const amplitude = hosted
        ? bins[Math.floor(Math.abs(i - 42) * 2)] / 255
        : level * (0.6 + 0.35 * Math.sin(i * 0.6 + time * 4));
      const h = H * amplitude * (rest ? 0.85 : 0.36);
      paint.fillStyle = "rgba(126,217,255," + (rest ? 0.35 : 0.14) + ")";
      paint.fillRect((i * W) / 84, H - h, W / 132, h);
    }
  }
  const upcoming = sections.find((s) => start(s.at) > time && start(s.at) - time <= 3);
  if (upcoming && count > 1)
    $("#status").textContent = label(upcoming.role) + " in " + Math.ceil(start(upcoming.at) - time);
  animation = requestAnimationFrame(animate);
}

// Deterministic clustering of phrase timbres. Repeated sections remain shared.
$("#voices").onclick = () => {
  if (count < 2 || !features.voices?.length) {
    $("#hint").textContent = "Choose two or more singers and use a newly generated song.";
    return;
  }
  const parts = [];
  lines.forEach((line, i) => {
    const values = features.voices.slice(Math.floor(start(i)), Math.ceil(line.at(-1).end)).filter(Boolean);
    if (values.length) {
      const v = values[0].map((_, j) => values.reduce((sum, row) => sum + row[j], 0) / values.length);
      parts.push({ i, v });
    }
  });
  if (parts.length < count) {
    $("#hint").textContent = "Too few voiced phrases to group.";
    return;
  }
  const distance = (a, b) => a.reduce((sum, x, j) => sum + (x - b[j]) ** 2, 0);
  const centers = [parts[0].v];
  while (centers.length < count) {
    const far = parts.map((p) => Math.min(...centers.map((c) => distance(c, p.v))));
    centers.push(parts[far.indexOf(Math.max(...far))].v);
  }
  for (let pass = 0; pass < 10; pass++) {
    for (const p of parts) {
      const distances = centers.map((c) => distance(p.v, c));
      p.role = distances.indexOf(Math.min(...distances));
    }
    centers.forEach((c, k) => {
      const group = parts.filter((p) => p.role === k);
      if (group.length)
        centers[k] = c.map((_, j) => group.reduce((sum, p) => sum + p.v[j], 0) / group.length);
    });
  }
  arrange();
  const base = sections;
  sections = [];
  let k = 0;
  const byLine = new Map(parts.map((p) => [p.i, p.role]));
  lines.forEach((line, i) => {
    if (base[k + 1]?.at === i) k++;
    const role = base[k].role === -1 ? -1 : (byLine.get(i) ?? base[k].role);
    if (role !== sections.at(-1)?.role) sections.push({ at: i, role });
  });
  $("#hint").textContent = "Estimated by timbre. Review each change before singing.";
  editLines();
};

async function control(action, fields = {}) {
  const response = await fetch("../control", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action, ...fields }),
  });
  if (!response.ok) throw Error("Lumen is unavailable. Reopen the library.");
  const data = await response.json();
  if (data.error) throw Error(data.error);
  if (data.songs) roomState = data;
  return data;
}
let advancing = false, autoAdvance = true;
try { autoAdvance = localStorage.getItem("lumen.autoAdvance") !== "off"; } catch {}
async function playNext() {
  if (advancing || recorders || challenge) return;
  if (takes.some((t) => !t.saved)) return listTakes();
  advancing = true;
  try {
    const { next } = await control("next");
    if (!next) {
      advancing = false;
      if (roomState) roomState.queue = [];
      return;
    }
    if (next === songId) {
      if (panel.open) panel.close();
      audio.currentTime = 0;
      await audio.play().catch(() => notify("Press Play to continue the queue."));
      advancing = false;
      return;
    }
    location.href = "../" + next + "/#play";
  } catch (e) {
    advancing = false;
    notify(e.message);
  }
}
async function library() {
  try {
    const state = await control("list");
    show("Karaoke library");
    element("small", content, "Open a song or build a queue. Save your takes before switching.");
    const toggle = element("label", content);
    const checkbox = element("input", toggle);
    checkbox.type = "checkbox";
    checkbox.id = "autoAdvance";
    checkbox.checked = autoAdvance;
    element("span", toggle, "Play next song automatically");
    checkbox.onchange = () => {
      autoAdvance = checkbox.checked;
      try { localStorage.setItem("lumen.autoAdvance",autoAdvance ? "on" : "off"); } catch {}
    };
    const other = Object.keys(state.songs).filter((id) => id !== songId);
    const random = button(content, "Random song", () => {
      if (recorders || challenge) return notify("Finish recording or the round first.");
      if (takes.some((t) => !t.saved)) return listTakes();
      location.href = "../" + other[Math.floor(Math.random() * other.length)] + "/#play";
    });
    random.disabled = !other.length;
    if (!other.length) element("small", content, "Add another song to shuffle.");
    if (state.queue.length) {
      element("h3", content, "Up next");
      for (const id of state.queue) element("p", content, state.songs[id]).translate = false;
      button(content, "Play next", async () => {
        if (recorders) {
          notify("Stop recording first.");
          return;
        }
        if (takes.some((t) => !t.saved)) return listTakes();
        if (challenge) return notify("Finish recording or the round first.");
        await playNext();
      });
      button(content, "Skip first", async () => {
        await control("pop");
        library();
      });
    }
    element("h3", content, "Songs");
    for (const [id, title] of Object.entries(state.songs)) {
      const group = element("div", content);
      group.className = "group";
      element("p", group, title).translate = false;
      button(group, id === songId ? "Current" : "Open", () => {
        if (recorders || challenge) return notify("Finish recording or the round first.");
        if (takes.some((t) => !t.saved)) return listTakes();
        if (id !== songId) location.href = "../" + id + (sending ? "/#room" : "/");
      });
      button(group, "+ Queue", async () => {
        await control("add", { id });
        library();
      });
    }
  } catch (e) {
    notify(e.message);
  }
}
$("#libraryBtn").onclick = library;
$("#export").onclick = async () => {
  $("#export").disabled = true;
  $("#export").textContent = "Rendering…";
  try {
    const data = await control("export", {
      id: songId,
      delay,
      rows: rows.map(({ who }, i) => ({
        words: lines[i],
        name: count > 1 ? label(who) : "",
        color: tint(who),
      })),
    });
    notify("✓ " + data.saved);
  } catch (e) {
    notify(e.message);
  } finally {
    $("#export").disabled = false;
    $("#export").textContent = "Export MP4";
  }
};
function hasPhones() {
  return [...remote.values()].some((input) => performance.now() - input.last < 1500);
}
let voiceMode = "blind",
  hostCapture = null,
  hostSeat = -1,
  board = "",
  sending = false;
function publish(data) {
  if (live?.readyState === 1) live.send(JSON.stringify(data));
}
function publishChart() {
  publish({
    chart: {
      title: $("h1").textContent,
      notes: features.notes || [],
      rows: rows.map(({ who }, i) => ({
        words: lines[i],
        who,
        name: label(who),
        color: tint(who),
      })),
    },
  });
}
function publishClock() {
  if (live?.readyState !== 1) return;
  const scores = challenge?.players
    .map(
      (p) =>
        p.name +
        " · " +
        rank(p) +
        " · " +
        p.points +
        " pts · " +
        p.combo +
        "×" +
        (p.total ? " · " + Math.round((100 * p.hits) / (3 * p.total)) + "%" : ""),
    )
    .join("\n");
  publish({
    clock: {
      pos: audio.currentTime,
      rate: audio.playbackRate,
      key: transpose,
      effect,
      effects: liveEffects(),
      singers: singerList(),
      countdown,
      game: challenge?.game,
      round: challenge?.id,
      delay,
      playing: !audio.paused && !audio.ended && audio.readyState >= 3,
      recording: !!recorders,
      board: scores || board,
    },
  });
}
for (const event of ["playing", "pause", "seeked", "ended", "ratechange", "waiting"])
  audio.addEventListener(event, publishClock);
setInterval(publishClock, 500);
function updateMode(value) {
  voiceMode = value;
  if (monitorOutput) monitorOutput.gain.value = value === "together" ? 1 : 0;
  for (const id of remote.keys()) setMonitor(id);
  const badge = $("#roomBadge");
  badge.hidden = !sending;
  badge.textContent = (value === "blind" ? "Blind" : "Together") + (hostCapture ? " · Mic on" : " · Hosting");
  for (const el of document.querySelectorAll("[data-mode]"))
    el.setAttribute("aria-pressed", String(el.dataset.mode === voiceMode));
}
function stopHostMic() {
  if (hostCapture) {
    mic?.source.disconnect(hostCapture.source);
    hostCapture.source.disconnect();
    hostCapture.node.disconnect();
    hostCapture = null;
  }
  release();
  updateMode(voiceMode);
}
async function startHostMic() {
  await localMic();
  if (!sending) {
    release();
    return;
  }
  const source = ctx.createGain();
  mic.source.connect(source);
  const node = ctx.createScriptProcessor(4096, 1, 1);
  const data = new Int16Array(1024);
  let cursor = 0,
    phase = 0;
  node.onaudioprocess = (e) => {
    if (!sending || voiceMode !== "together" || live?.readyState !== 1) {
      cursor = 0;
      return;
    }
    const samples = e.inputBuffer.getChannelData(0);
    for (let i = 0; i < samples.length; i++) {
      phase += 16000;
      if (phase < ctx.sampleRate) continue;
      phase -= ctx.sampleRate;
      data[cursor++] = Math.max(-1, Math.min(1, samples[i])) * 32767;
      if (cursor === data.length) {
        if (live.bufferedAmount < 32768) live.send(data);
        cursor = 0;
      }
    }
  };
  source.connect(node);
  node.connect(ctx.destination);
  hostCapture = { node, source };
  updateMode(voiceMode);
}
function connect() {
  if (live && live.readyState < 2) return;
  const ws = new WebSocket(new URL("../live?song=" + songId, location.href).href.replace(/^http/, "ws"));
  live = ws;
  ws.binaryType = "arraybuffer";
  ws.onopen = () => {
    sending = true;
    publishChart();
    publishClock();
    updateMode(voiceMode);
  };
  ws.onclose = (e) => {
    if (live !== ws) return;
    sending = false;
    stopHostMic();
    for (const input of remote.values()) {
      input.monitor.disconnect();
      input.bus.disconnect();
    }
    for (const id of remote.keys()) {
      processing.get(id)?.fx.select("clean");
      processing.delete(id);
    }
    remote.clear();
    if (e.code === 4001) notify("Another player is hosting the room.");
    if (![1000, 4000, 4001].includes(e.code) && roomState?.room)
      setTimeout(async () => {
        try {
          if (live === ws && (await control("list")).room) connect();
        } catch {
          notify("Host disconnected. Reopen the library.");
        }
      }, 1200);
  };
  ws.onmessage = ({ data }) => {
    if (typeof data === "string") {
      const d = JSON.parse(data);
      if (d.settings) {
        roster = d.settings;
        liveEffects();
      }
      if (quizRound && !quizRound.revealed && d.vote !== undefined && !quizRound.votes.has(d.vote))
        quizRound.votes.set(d.vote, d.answer);
      if (d.mode) updateMode(d.mode);
      return;
    }
    if (!ctx || ctx.state !== "running" || data.byteLength !== 2058) return;
    const slot = new Uint8Array(data)[0];
    if (!remote.has(slot)) {
      const bus = ctx.createGain(),
        monitor = ctx.createGain();
      monitor.gain.value = voiceMode === "together" ? 0.75 : 0;
      remote.set(slot, { bus, monitor, meter: inputNode(bus, slot, monitor), time: 0 });
      setMonitor(slot);
    }
    const input = remote.get(slot);
    input.last = performance.now();
    const position = new DataView(data).getFloat64(2, true);
    if (recorders && !audio.paused && !audio.seeking && position >= 0) {
      const age = (audio.currentTime - position) / audio.playbackRate;
      const delay = processing.get(slot)?.delay.delayTime;
      if (delay && age >= -0.3 && age < 0.9) {
        const adjusted = Math.max(0, Math.min(0.95, musicDelay.delayTime.value - age - 0.018));
        delay.setTargetAtTime(adjusted, ctx.currentTime, 0.35);
      }
    }
    const samples = Float32Array.from(new Int16Array(data, 10), (s) => s / 32768);
    if (
      challenge?.phones &&
      slot !== hostSeat &&
      !audio.paused &&
      Number.isFinite(position) &&
      position >= 0 &&
      Math.abs(position - audio.currentTime) < 2
    ) {
      scoreSample(slot, position, () => frequency(samples, 16000));
    }
    const buf = ctx.createBuffer(1, 1024, 16000);
    buf.copyToChannel(samples, 0);
    const packet = ctx.createBufferSource();
    packet.buffer = buf;
    packet.connect(input.bus);
    if (input.time > ctx.currentTime + 0.35) return;
    input.time = Math.max(ctx.currentTime + 0.018, input.time);
    packet.start(input.time);
    input.time += buf.duration;
  };
}
function partyTools(state) {
  const info = element(
    "p",
    content,
    "Blind · Only the backing plays. Together · Hear the other singers live. In both modes the host receives mic audio for scoring and can record it. Wear headphones.",
  );
  const modes = element("nav", content);
  for (const [value, title] of [
    ["blind", "Blind"],
    ["together", "Together"],
  ]) {
    const toggle = button(modes, title, () => publish({ mode: value }));
    toggle.disabled = challenge?.game === "replay";
    toggle.dataset.mode = value;
  }
  updateMode(state.room.mode);
  const host = button(content, hostCapture ? "Stop host mic" : "Join with computer mic", async () => {
    if (challenge) {
      info.textContent = "Finish the round before changing singers.";
      return;
    }
    host.disabled = true;
    try {
      if (hostCapture) {
        stopHostMic();
        hostSeat = -1;
      } else await startHostMic();
      host.textContent = hostCapture ? "Stop host mic" : "Join with computer mic";
      info.textContent = "Choose Use joined singers to update the parts before playing.";
    } catch (e) {
      info.textContent = e.message;
    } finally {
      host.disabled = false;
    }
  });
  button(content, "Copy invite", async (e) => {
    try {
      await navigator.clipboard.writeText(state.room.url);
      e.target.textContent = "Copied";
    } catch {
      info.textContent = state.room.url;
    }
  });
}
async function party() {
  try {
    await initAudio();
    const state = await control("list");
    show("Party room");
    if (!state.room) {
      element(
        "p",
        content,
        "Only share songs you have permission to share. Both room types share the current instrumental, lyrics and library titles. Local room · Song requests on your Wi-Fi. Use the computer microphone unless you supply a trusted certificate.",
      );
      button(content, "Start room", async () => {
        try {
          await control("party");
          connect();
          party();
        } catch (e) {
          element("p", content, e.message);
        }
      });
      element(
        "p",
        content,
        "Phone mics · Create a temporary HTTPS link with Cloudflare Quick Tunnel. Anyone with this QR can see song titles and join. Instrumental, lyrics, guest names, requests and live mic audio pass through Cloudflare. Stop the room to disconnect.",
      );
      const online = button(content, "Start online room", async () => {
        content.querySelectorAll("button").forEach((b) => (b.disabled = true));
        online.textContent = "Connecting… First use downloads cloudflared";
        try {
          await control("online");
          connect();
          await party();
        } catch (e) {
          content.querySelectorAll("button").forEach((b) => (b.disabled = false));
          online.textContent = "Retry phone link";
          element("p", content, e.message);
        }
      });
      return;
    }
    if (!sending && live?.readyState !== 0) {
      element(
        "p",
        content,
        "Sharing makes this instrumental and its lyrics available to everyone in the room.",
      );
      button(content, "Share this song", () => {
        connect();
        live.addEventListener("open", party, { once: true });
      });
      button(content, "Stop room", async () => {
        await control("stop");
        panel.close();
      });
      return;
    }
    partyTools(state);
    element(
      "small",
      content,
      state.room.online
        ? "Temporary internet link · Keep this QR private. Start the mic on each phone."
        : state.room.url.startsWith("https:")
          ? "Join on the same Wi-Fi. Start each mic on its phone."
          : "Queue mode · Phone mics require a trusted HTTPS certificate. Use the computer mic for this room.",
    );
    const qr = element("img", content);
    qr.alt = "Scan to join";
    qr.src = "data:image/png;base64," + state.room.qr;
    const linkText = element("p", content);
    function updateLink(room) {
      qr.hidden = !room.ready;
      linkText.textContent = room.failed
        ? "Link unavailable. Stop this room and retry or start a local room."
        : room.ready
          ? room.url
          : "Waiting for the HTTPS address to become reachable. This can take several minutes. Keep the room open.";
    }
    updateLink(state.room);
    element("p", content, state.room.address + " · PIN " + state.room.pin);
    element("small", content, "Start mic, wait for the song to load, then tap Ready to sing.");
    const mixer = element("div", content);
    const guests = element("p", content);
    const refresh = async () => {
      if (!panel.open || !qr.isConnected) return;
      try {
        const snapshot = await control("list");
        if (!snapshot.room) {
          panel.close();
          return;
        }
        updateLink(snapshot.room);
        roster = snapshot.guests;
        refreshMix(mixer);
        liveEffects();
        guests.textContent =
          snapshot.guests
            .map(
              (g) =>
                avatars[g.avatar || 0] +
                " " +
                g.name +
                " · " +
                (g.ping ?? "…") +
                " ms" +
                (g.confirmed ? " ✓" : "") +
                (g.ready ? " · Ready" : " · Loading") +
                (g.mic ? " · Mic on" : " · Mic off"),
            )
            .join(" / ") +
          " · " +
          snapshot.queue.length +
          " queued";
        setTimeout(refresh, 1500);
      } catch (e) {
        guests.textContent = e.message;
        setTimeout(refresh, 3000);
      }
    };
    refresh();
    button(content, "Use joined singers", async () => {
      if (challenge) return;
      const { guests } = await control("list");
      roster = guests;
      if (!guests.length) {
        element("p", content, "Waiting for guests");
        return;
      }
      if (guests.some((g, i) => g.slot !== i)) {
        element("p", content, "A guest has disconnected. Rejoin missing slots before starting a round.");
        return;
      }
      if (guests.length === 6 && hostCapture) {
        element("p", content, "Six places are filled. Stop the host mic or ask one guest to leave.");
        return;
      }
      count = guests.length + (hostCapture ? 1 : 0);
      hostSeat = hostCapture ? guests.length : -1;
      if (hostCapture) {
        names[hostSeat] = avatars[myAvatar] + " Host";
        colors[hostSeat] = palette[hostSeat];
      }

      for (const g of guests) {
        names[g.slot] = avatars[g.avatar || 0] + " " + g.name;
        colors[g.slot] = palette[g.color];
      }
      arrange();
      save();
      applyParts();
      publishChart();
      panel.close();
    });
    button(content, "Stop room", async () => {
      await control("stop");
      live?.close();
      hostSeat = -1;
      panel.close();
    });
  } catch (e) {
    notify(e.message);
  }
}
$("#party").onclick = party;
$("#roomBadge").onclick = party;
dialog.addEventListener("close", () => queueMicrotask(publishChart));
if (hosted) {
  control("list")
    .then((state) => {
      if (state.room && ["#play", "#room"].includes(location.hash)) {
        initAudio();
        connect();
      }
    })
    .catch((e) => notify(e.message));
  if (location.hash === "#play") audio.play().catch(() => notify("Press Play to continue the queue."));
} else {
  for (const id of ["party", "libraryBtn", "export"])
    $("#" + id).onclick = () => notify("Open this song from Karaoke library in Lumen.");
}

let transpose = 0,
  effect = "clean",
  shiftMusic,
  shiftGuide,
  monitorOutput;
$("#sound").onclick = async () => {
  await initAudio();
  show("Sound & FX");
  function setting(title, id, choices, value, change) {
    const group = element("label", content, title);
    group.className = "group";
    const select = element("select", group);
    select.id = id;
    for (const [key, text] of choices) select.add(new Option(text, key));
    select.value = value;
    select.onchange = () => {
      change(select.value);
      publishClock();
    };
  }
  if (hosted) {
    setting(
      "Key · semitones",
      "key",
      Array.from({ length: 13 }, (_, i) => [i - 6, (i > 6 ? "+" : "") + (i - 6)]),
      transpose,
      (value) => {
        transpose = Number(value);
        shiftMusic(transpose);
        shiftGuide(transpose);
      },
    );
    setting(
      "Voice effect",
      "fx",
      [
        ["clean", "Natural"],
        ["robot", "Robot"],
        ["chip", "Chipmunk"],
        ["giant", "Giant"],
        ["echo", "Canyon echo"],
      ],
      effect,
      (value) => {
        effect = value;
        liveEffects();
      },
    );
  }
  setting(
    "Tempo",
    "tempo",
    Array.from({ length: 11 }, (_, i) => {
      const percent = 75 + i * 5;
      return [percent / 100, percent + "%"];
    }),
    audio.playbackRate,
    (value) => {
      audio.playbackRate = Number(value);
    },
  );
  if (hosted) micSettings(setting);
  if (hosted)
    element(
      "small",
      content,
      "Everyone follows your settings. Effects apply to live voices, mixes and clips. Voices stays clean.",
    );
};

// Draw a shareable performance without capturing the desktop, camera or private invite.
function clipRecorder(title) {
  const screen = document.createElement("canvas");
  screen.width = 1280;
  screen.height = 720;
  const g = screen.getContext("2d");
  g.textAlign = "center";
  function render() {
    const t = Math.max(0, audio.currentTime - (musicDelay?.delayTime.value || 0) * audio.playbackRate);
    const bg = g.createRadialGradient(640 + 320 * Math.sin(t * 0.7), 120, 0, 640, 280, 850);
    bg.addColorStop(0, "#175e68");
    bg.addColorStop(0.6, "#171e42");
    bg.addColorStop(1, "#070d1a");
    g.fillStyle = bg;
    g.fillRect(0, 0, 1280, 720);
    let i = Math.max(0, shown);
    if (i > 0 && t - delay < start(i) && t - delay < lines[i - 1].at(-1).end) i--;
    const who = rows[i].who,
      color = tint(who);
    function caption(text, y, size, ink) {
      g.fillStyle = ink;
      g.font = "bold " + size + "px Segoe UI, sans-serif";
      g.fillText(text, 640, y, 1150);
    }
    caption("LUMEN   /   " + $("h1").textContent, 82, 30, "#cfdbef");
    caption(count > 1 ? label(who) : names[0], 228, 42, color);
    const phrase = (n) =>
      challenge?.game === "memory" ? lines[n].map((w, j) => masked(w.text, n, j)).join(" ") : lyric(n);
    caption(phrase(i), 363, 70, "#fff");
    if (lines[i + 1]) caption(phrase(i + 1), 455, 42, "#aebdd3");
    caption($("#points").textContent || names.slice(0, count).join("   /   "), 590, 28, "#e0e9ff");
    g.fillStyle = color;
    g.fillRect(0, 710, (1280 * t) / (audio.duration || 1), 10);
  }
  render();
  const stream = screen.captureStream(24);
  stream.addTrack(mix.stream.getAudioTracks()[0]);
  let rec;
  try {
    rec = recorder(stream, title + " · Clip", true);
  } catch (error) {
    stream.getVideoTracks()[0].stop();
    throw error;
  }
  let timer;
  rec.addEventListener("start", () => {
    timer = setInterval(render, 1000 / 24);
  });
  rec.addEventListener("stop", () => {
    clearInterval(timer);
    stream.getVideoTracks()[0].stop();
  });
  return rec;
}
function clipOption() {
  const row = element("label", content);
  const box = element("input", row);
  box.type = "checkbox";
  box.id = "autoClip";
  element("span", row, "Create a video with all live mics. Ask everyone first.");
  return box;
}
