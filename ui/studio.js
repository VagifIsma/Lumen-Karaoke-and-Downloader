// Audio routing. Microphones feed the recorders and meters, never the speakers.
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
panel.onclose = () => content.querySelectorAll("audio").forEach((el) => el.pause());
function initAudio() {
  if (!ctx) {
    ctx = new AudioContext();
    dry = ctx.createMediaStreamDestination();
    mix = ctx.createMediaStreamDestination();
    master = ctx.createAnalyser();
    master.fftSize = 512;
    if (hosted) {
      const source = ctx.createMediaElementSource(audio);
      source.connect(master);
      master.connect(ctx.destination);
      master.connect(mix);
    }
  }
  return ctx.resume();
}
function inputNode(source) {
  const meter = ctx.createAnalyser();
  meter.fftSize = 4096;
  source.connect(meter);
  meter.connect(dry);
  const compressor = ctx.createDynamicsCompressor();
  compressor.threshold.value = -10;
  meter.connect(compressor).connect(mix);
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
  mic = { stream, meter: inputNode(ctx.createMediaStreamSource(stream)) };
}
function release() {
  if (!recorders && !challenge && mic) {
    mic.stream.getTracks().forEach((t) => t.stop());
    mic.meter.disconnect();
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
    const player = element("audio", content);
    player.controls = true;
    player.onplay = () =>
      content.querySelectorAll("audio").forEach((other) => {
        if (other !== player) other.pause();
      });
    player.src = take.url;
    const save = element("a", content, "Save " + take.ext.toUpperCase());
    save.href = take.url;
    save.onclick = () => {
      take.saved = true;
    };
    save.download = $("h1").textContent + " - " + take.title + "." + take.ext;
    if (hosted) {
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
      if (!take.saved && !confirm("Discard this unsaved take?")) return;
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
function recorder(stream, title) {
  const rec = new MediaRecorder(stream),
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
            ext: type.includes("mp4") ? "m4a" : type.includes("ogg") ? "ogg" : "webm",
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
  await Promise.all(active.map((r) => r.finished));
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
async function startTake(local) {
  panel.close();
  $("#record").disabled = true;
  try {
    await initAudio();
    if (local) await localMic();
    else if (!hasPhones()) throw Error("Start a phone mic first.");
    const title = "Take " + ++takeNumber;
    recorders = [recorder(dry.stream, title + " · Voices")];
    if (hosted) recorders.push(recorder(mix.stream, title + " · Mix"));
    for (const r of recorders) r.start(1000);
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
  button(content, "Record with computer mic", () => startTake(true));
  if (hasPhones()) button(content, "Phone mics only", () => startTake(false));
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

// Autocorrelation on a downsampled microphone window.
function frequency(samples, rate) {
  const step = Math.max(1, Math.floor(rate / 12000));
  const length = Math.floor(samples.length / step);
  let energy = 0;
  for (let i = 0; i < length; i++) energy += samples[i * step] ** 2;
  if (energy / length < 0.00002) return 0;
  const minLag = Math.floor(rate / step / 900);
  const maxLag = Math.ceil(rate / step / 70);
  const correlation = new Float32Array(maxLag + 2);
  for (let lag = minLag - 1; lag <= maxLag + 1; lag++) {
    let sum = 0;
    for (let i = lag; i < length; i++) sum += samples[i * step] * samples[(i - lag) * step];
    correlation[lag] = sum / energy;
  }
  // Inspect local maxima only. The descending shoulder at zero lag is not a period.
  let best = 0.42;
  const peaks = [];
  for (let lag = minLag; lag <= maxLag; lag++) {
    const value = correlation[lag];
    if (value > correlation[lag - 1] && value >= correlation[lag + 1]) {
      peaks.push(lag);
      best = Math.max(best, value);
    }
  }
  const lag = peaks.find((i) => correlation[i] >= Math.max(0.42, best * 0.9));
  if (!lag) return 0;
  const [left, mid, right] = correlation.subarray(lag - 1, lag + 2);
  const period = lag + (0.5 * (left - right)) / (left - 2 * mid + right);
  return rate / step / period;
}
function grade(hz, reference) {
  if (!hz) return 0;
  const distance = Math.abs(12 * Math.log2(hz / reference));
  const error = Math.abs(distance - 12 * Math.round(distance / 12));
  return error < 0.5 ? 3 : error < 1 ? 2 : error < 2 ? 1 : 0;
}
const grades = ["Miss", "Good", "Great", "Perfect"];
function score() {
  if (!challenge || audio.paused || audio.seeking) return;
  const t = audio.currentTime;
  const index = Math.floor((t - (challenge.phones ? 0.15 : 0.06)) * 10);
  if (challenge.seen.has(index)) return;
  challenge.seen.add(index);
  const ref = features.notes[index];
  if (!ref) return;
  const line = lines[shown];
  if (!line || t - delay < line[0].start - 0.1 || t - delay > line.at(-1).end + 0.25) return;
  const who = rows[shown].who;
  const feedback = [];
  challenge.players.forEach((p, i) => {
    if (who !== -1 && who !== i) return;
    const meter = challenge.phones ? remote.get(i)?.meter : mic?.meter;
    if (!meter) return;
    meter.getFloatTimeDomainData(challenge.buffer);
    const hz = frequency(challenge.buffer, ctx.sampleRate);
    const g = grade(hz, ref);
    p.total++;
    p.hits += g;
    p.combo = g ? p.combo + 1 : 0;
    p.streak = Math.max(p.streak, p.combo);
    p.points += [0, 30, 65, 100][g] * Math.min(4, 1 + Math.floor(p.combo / 15));
    feedback.push(names[i] + " · " + grades[g] + " ×" + p.combo);
    challenge.glow = Math.max(challenge.glow, g / 3);
  });
  $("#gameNote").textContent = feedback.join("   ");
  $("#points").textContent = challenge.players.map((p, i) => names[i] + " " + p.points).join("   ·   ");
}
async function playGame(phones) {
  panel.close();
  try {
    await initAudio();
    if (!phones) await localMic();
    else if (
      !Array.from({ length: count }, (_, i) => remote.get(i)).every(
        (r) => r && performance.now() - r.last < 1500,
      )
    ) {
      throw Error("Start a live phone mic for each singer first.");
    }
    challenge = {
      phones,
      seen: new Set(),
      buffer: new Float32Array(4096),
      glow: 0,
      players: names
        .slice(0, count)
        .map((name) => ({ name, points: 0, total: 0, hits: 0, combo: 0, streak: 0 })),
    };
    $("#parts").disabled = true;
    $("#battle").textContent = "Finish round";
    audio.currentTime = 0;
    await audio.play();
  } catch (e) {
    challenge = null;
    release();
    $("#parts").disabled = false;
    $("#battle").textContent = "Pitch challenge";
    notify(e.message);
  }
}
function results() {
  const players = challenge.players;
  challenge = null;
  release();
  $("#battle").textContent = "Pitch challenge";
  $("#parts").disabled = false;
  $("#points").textContent = $("#gameNote").textContent = "";
  show("Round results");
  const accuracy = (p) => (p.total ? p.hits / (3 * p.total) : 0);
  players.sort((a, b) => accuracy(b) - accuracy(a) || b.points - a.points);
  element("h3", content, players[0].hits ? "Top accuracy · " + players[0].name : "No matching notes");
  for (const p of players) {
    const line = element("div", content);
    line.className = "group";
    element("b", line, p.name);
    element(
      "span",
      line,
      p.total
        ? Math.round(100 * accuracy(p)) + "% · " + p.points + " pts · Best combo " + p.streak
        : "No scored notes",
    );
  }
  if (takes.length) button(content, "Listen & save", listTakes);
  if (roomState?.queue.length) button(content, "Queue", library);
}
$("#battle").onclick = () => {
  if (challenge) {
    audio.pause();
    results();
    return;
  }
  if (!features.notes?.some(Boolean))
    return notify("No reference pitches. Regenerate the song with Sing along.");
  if (recorders) return notify("Stop recording before restarting the song.");
  show("Pitch challenge");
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
  const actions = element("p", content);
  button(actions, "Computer mic", () => playGame(false));
  if (hasPhones()) button(actions, "Phone mics", () => playGame(true));
};
audio.addEventListener("ended", async () => {
  const wasRecording = !!recorders;
  await stopTake();
  if (challenge) results();
  else if (wasRecording) listTakes();
  else if (roomState?.queue.length) library();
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
async function library() {
  try {
    const state = await control("list");
    show("Karaoke library");
    element("small", content, "Open a song or build a queue. Save your takes before switching.");
    if (state.queue.length) {
      element("h3", content, "Up next");
      for (const id of state.queue) element("p", content, state.songs[id]);
      button(content, "Play next", async () => {
        if (recorders) {
          notify("Stop recording first.");
          return;
        }
        if (takes.some((t) => !t.saved)) return listTakes();
        await control("pop");
        location.href = "../" + state.queue[0] + "/#play";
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
      element("p", group, title);
      button(group, id === songId ? "Current" : "Open", () => {
        if (id !== songId) location.href = "../" + id + "/";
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
    notify("Saved " + data.saved + " in the song folder.");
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
function connect() {
  if (live && live.readyState < 2) return;
  live = new WebSocket(new URL("../live", location.href).href.replace(/^http/, "ws"));
  live.binaryType = "arraybuffer";
  live.onmessage = ({ data }) => {
    if (!ctx || ctx.state !== "running" || data.byteLength !== 2050) return;
    const slot = new Uint8Array(data)[0];
    if (!remote.has(slot)) {
      const bus = ctx.createGain();
      remote.set(slot, { bus, meter: inputNode(bus), time: 0 });
    }
    const input = remote.get(slot);
    input.last = performance.now();
    const buf = ctx.createBuffer(1, 1024, 16000);
    buf.copyToChannel(
      Float32Array.from(new Int16Array(data, 2), (s) => s / 32768),
      0,
    );
    const packet = ctx.createBufferSource();
    packet.buffer = buf;
    packet.connect(input.bus);
    if (input.time > ctx.currentTime + 0.4) return;
    input.time = Math.max(ctx.currentTime + 0.015, input.time);
    packet.start(input.time);
    input.time += buf.duration;
  };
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
        "Local room · Song requests on your Wi-Fi. Use the computer microphone unless you supply a trusted certificate.",
      );
      button(content, "Start room", async () => {
        try {
          await control("party");
          party();
        } catch (e) {
          element("p", content, e.message);
        }
      });
      element(
        "p",
        content,
        "Phone mics · Create a temporary HTTPS link with Cloudflare Quick Tunnel. Anyone with this QR can see song titles and join. Guest names, requests and live mic audio pass through Cloudflare. Stop the room to disconnect.",
      );
      const online = button(content, "Enable phone mics online", async () => {
        content.querySelectorAll("button").forEach((b) => (b.disabled = true));
        online.textContent = "Connecting… First use downloads cloudflared";
        try {
          await control("online");
          await party();
        } catch (e) {
          content.querySelectorAll("button").forEach((b) => (b.disabled = false));
          online.textContent = "Retry phone link";
          element("p", content, e.message);
        }
      });
      return;
    }
    connect();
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
        guests.textContent =
          snapshot.guests.map((g) => g.name + " · Mic " + (g.slot + 1)).join(" / ") +
          " · " +
          snapshot.queue.length +
          " queued";
        setTimeout(refresh, 1500);
      } catch (e) {
        guests.textContent = e.message;
      }
    };
    refresh();
    button(content, "Use joined singers", async () => {
      if (challenge) return;
      const { guests } = await control("list");
      if (!guests.length) {
        element("p", content, "Waiting for guests");
        return;
      }
      if (guests.some((g, i) => g.slot !== i)) {
        element("p", content, "A guest has disconnected. Rejoin missing slots before starting a round.");
        return;
      }
      count = guests.length;

      for (const g of guests) {
        names[g.slot] = g.name;
        colors[g.slot] = palette[g.color];
      }
      arrange();
      save();
      applyParts();
      panel.close();
    });
    button(content, "Stop room", async () => {
      await control("stop");
      live?.close();
      remote.clear();
      panel.close();
    });
  } catch (e) {
    notify(e.message);
  }
}
$("#party").onclick = party;
if (hosted) {
  control("list")
    .then((state) => {
      if (state.room) {
        connect();
      }
    })
    .catch((e) => notify(e.message));
  if (location.hash === "#play") audio.play().catch(() => notify("Press Play to continue the queue."));
} else {
  for (const id of ["party", "libraryBtn", "export"])
    $("#" + id).onclick = () => notify("Open this song from Karaoke library in Lumen.");
}
