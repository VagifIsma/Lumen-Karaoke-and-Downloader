const games = {
  classic: ["Classic", "Sing your assigned parts."],
  chaos: ["Chaos", "Voice effects change every 15 seconds. Use Together or record a mix."],
  battle: ["Team battle", "Odd seats vs even seats. Highest team average wins."],
  memory: ["Memory", "Every third word is hidden."],
  sudden: ["Sudden death", "Ten missed notes in a row knock you out."],
  roulette: ["Roulette", "Random handoffs at section boundaries. Watch the next singer."],
  replay: ["Blind replay", "Record the mix in Blind. Ask everyone before recording and sharing the replay."],
};
let roster = [],
  localOffset = 0,
  myEffect = "room",
  myAvatar = 0,
  micLevel = 1,
  countdown = 0;
let quizRound,
  replayMix,
  starting = false,
  musicDelay;
const monitorLevels = {},
  processing = new Map();
const pick = (list) => list[Math.floor(Math.random() * list.length)];
function shuffle(values) {
  const items = values.slice();
  for (let i = items.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [items[i], items[j]] = [items[j], items[i]];
  }
  return items;
}
function roundChoices() {
  const select = element("select", content);
  select.id = "gameMode";
  for (const [key, [name]] of Object.entries(games)) {
    if (key === "replay" && !hasPhones()) continue;
    if (key === "chaos" && !hosted) continue;
    select.add(new Option(name, key));
  }
  const help = element("p", content);
  help.className = "modeHint";
  select.onchange = () => {
    help.textContent = games[select.value][1];
  };
  select.onchange();
  if (hosted) button(content, "Guess the song", startQuiz);
}
function rank(p) {
  if (p.out) return "OUT";
  if (!p.total) return "—";
  const a = p.hits / (3 * p.total);
  return a >= 0.95 ? "S" : a >= 0.85 ? "A" : a >= 0.7 ? "B" : a >= 0.5 ? "C" : "D";
}
function teamScore(players) {
  const scores = [0, 1].map((team) => {
    const list = players.filter((p) => p.team === team);
    return Math.round(
      (list.reduce((s, p) => s + (p.total ? p.hits / (3 * p.total) : 0), 0) * 100) / list.length,
    );
  });
  return (
    "🔵 " +
    scores[0] +
    "%   " +
    (scores[0] === scores[1] ? "🤝" : scores[0] > scores[1] ? "🏆 🔵" : "🏆 🟠") +
    "   🟠 " +
    scores[1] +
    "%"
  );
}
function setMemory(on) {
  rows.forEach(({ phrase }, i) =>
    lines[i].forEach((word, j) => {
      phrase.children[j].textContent = on ? masked(word.text, i, j) : word.text;
    }),
  );
  fit();
}
function roulette() {
  let last = -1;
  const result = [];
  for (let i = 0; i < lines.length; i++) {
    if (i && i % 3 && !sections.some((s) => s.at === i)) continue;
    last = pick(Array.from({ length: count }, (_, n) => n).filter((n) => n !== last));
    result.push({ at: i, role: last });
  }
  return result;
}
function liveEffects() {
  const result = {};
  function choose(id, preferred) {
    if (challenge?.game === "chaos")
      return ["robot", "chip", "giant", "echo"][(id + Math.floor(audio.currentTime / 15)) % 4];
    return preferred && preferred !== "room" ? preferred : effect;
  }
  for (const g of roster) result[g.slot] = choose(g.slot, g.fx);
  result[6] = choose(6, myEffect);
  for (const [id, channel] of processing) channel.fx.select(result[id] || effect);
  return result;
}
function singerList() {
  const entries = roster.map((g) => [g.slot, avatars[g.avatar || 0] + " " + g.name]);
  if (hostCapture) entries.push([6, avatars[myAvatar] + " " + (hostSeat >= 0 ? names[hostSeat] : "Host")]);
  return entries;
}
function setMonitor(id) {
  const r = remote.get(id);
  if (r) r.monitor.gain.value = voiceMode === "together" ? (monitorLevels[id] ?? 75) / 100 : 0;
}
function refreshMix(node) {
  const entries = singerList().filter(([id]) => id !== 6);
  const key = JSON.stringify(entries);
  if (node.dataset.key === key) return;
  node.dataset.key = key;
  personalMix(node, entries, monitorLevels, setMonitor);
}
function micSettings(setting) {
  setting("My effect", "personalFx", presets, myEffect, (value) => {
    myEffect = value;
    liveEffects();
  });
  setting(
    "Avatar",
    "avatar",
    avatars.map((a, i) => [i, a]),
    myAvatar,
    (v) => (myAvatar = Number(v)),
  );
  function range(name, min, max, value, unit, update) {
    const label = element("label", content, name);
    label.className = "group";
    const output = element("output", label, value + unit);
    const input = element("input", label);
    Object.assign(input, { type: "range", min, max, value, step: 10 });
    input.oninput = () => {
      output.value = input.value + unit;
      update(Number(input.value));
    };
  }
  range("Mic offset", -300, 300, localOffset, " ms", (v) => (localOffset = v));
  range("Mic gain", 0, 200, micLevel * 100, "%", (v) => {
    micLevel = v / 100;
    if (mic) mic.source.gain.value = micLevel;
  });
  const meter = element("meter", content);
  meter.style.width = "100%";
  const samples = new Float32Array(1024);
  const test = button(content, "Test microphone", async () => {
    try {
      await localMic();
      test.disabled = true;
      const until = performance.now() + 5000;
      const timer = setInterval(() => {
        mic?.meter.getFloatTimeDomainData(samples);
        meter.value = Math.max(...samples.map(Math.abs));
        if (!panel.open || !meter.isConnected || performance.now() > until) {
          clearInterval(timer);
          test.disabled = false;
          release();
        }
      }, 75);
    } catch (e) {
      element("p", content, e.message);
    }
  });
  refreshMix(element("div", content));
}
function beginRound() {
  $("#lane").hidden = false;
  if (challenge.game === "memory") setMemory(true);
  if (challenge.game === "roulette") {
    challenge.previous = sections;
    sections = roulette();
    applyParts();
  }
  liveEffects();
  publishChart();
}
function finishRound(round) {
  $("#lane").hidden = true;
  if (round.previous) {
    sections = round.previous;
    applyParts();
  }
  if (round.game === "memory") setMemory(false);
  liveEffects();
  publishChart();
}
async function countIn(phones) {
  if (!phones) return;
  const initial = roster.map((g) => g.name);
  for (const n of [3, 2, 1]) {
    countdown = n;
    $("#countdown").textContent = n;
    publishClock();
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
  countdown = 0;
  $("#countdown").textContent = "";
  const state = await control("list");
  if (
    !sending ||
    state.guests.length + (hostCapture ? 1 : 0) !== count ||
    state.guests.length !== roster.length ||
    state.guests.some(
      (g, i) =>
        !g.ready ||
        !g.mic ||
        !g.confirmed ||
        g.name !== initial[i] ||
        !remote.has(g.slot) ||
        performance.now() - remote.get(g.slot).last > 1500,
    )
  )
    throw Error("Check microphones and reconnect before starting.");
}
function showReplay() {
  if (!replayMix) return;
  element(
    "small",
    content,
    "Play the mix only with permission. Connected singers at the start receive a temporary copy.",
  );
  const preview = element("audio", content);
  preview.src = replayMix.url;
  preview.controls = true;
  const share = button(content, "Play mix for participants", async () => {
    share.disabled = true;
    try {
      const blob = await fetch(preview.src).then((r) => r.blob());
      const response = await fetch("../replay?song=" + encodeURIComponent(songId), {
        method: "POST",
        body: blob,
      });
      if (!response.ok) throw Error("Replay unavailable. Save the mix locally.");
      preview.currentTime = 0;
      await preview.play();
    } catch (e) {
      element("p", content, e.message);
    } finally {
      share.disabled = false;
    }
  });
}
async function startQuiz() {
  if (quizRound || challenge || recorders) return;
  audio.pause();
  try {
    const { songs } = await control("list");
    const options = shuffle(Object.keys(songs)).slice(0, 4);
    if (options.length < 2) return element("p", content, "Add another song to shuffle.");
    const answer = Math.floor(Math.random() * options.length);
    const choices = options.map((id) => songs[id]);
    show("Guess the song");
    const status = element("p", content, "Loading…");
    const result = await control("sample", { id: options[answer] });
    if (!status.isConnected || !panel.open) return;
    const player = element("audio", content);
    player.src = result.sample;
    player.controls = true;
    const votes = new Map();
    status.textContent = "♫";
    quizRound = { votes };
    const buttons = choices.map((name, i) => {
      const option = button(content, name, () => {
        votes.set(6, i);
        buttons.forEach((b) => (b.disabled = true));
      });
      option.translate = false;
      return option;
    });
    publish({ quiz: { sample: result.sample, choices } });
    player.play().catch(() => {});
    const reveal = button(content, "Reveal answer", () => {
      buttons.forEach((b) => (b.disabled = true));
      reveal.disabled = true;
      const winners = [...votes]
        .filter(([, i]) => i === answer)
        .map(([id]) => (id === 6 ? "Host" : roster.find((g) => g.slot === id)?.name));
      const text = "♫ " + choices[answer] + " · 🏆 " + (winners.join(", ") || "—");
      status.textContent = text;
      publish({ quiz: { result: text } });
      quizRound.revealed = true;
    });
  } catch (e) {
    element("p", content, e.message);
  }
}
panel.addEventListener("close", () => {
  if (quizRound) {
    publish({ quiz: null });
    quizRound = null;
  }
});

// Delay the recording paths only. Each guest packet carries its backing clock.
function alignMix() {
  if (!musicDelay || !ctx) return;
  const lag = roster.map((g) => Math.min(0.55, 0.1 + (g.ping || 0) / 2000 + (g.offset || 0) / 1000));
  const buffer = Math.max(roster.length ? 0.22 : 0, ...lag, localOffset / 1000);
  musicDelay.delayTime.value = buffer;
  for (const [id, channel] of processing) {
    const guest = roster.find((g) => g.slot === id);
    const latency =
      id === 6 ? localOffset / 1000 : guest ? 0.1 + (guest.ping || 0) / 2000 + (guest.offset || 0) / 1000 : 0;
    channel.delay.delayTime.cancelScheduledValues(ctx.currentTime);
    channel.delay.delayTime.value = Math.max(0, Math.min(0.95, buffer - latency));
  }
}
