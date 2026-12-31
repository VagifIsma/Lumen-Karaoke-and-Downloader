// Two overlapping delay ramps shift pitch without moving the playback clock.
function pitchBus(context, source, output) {
  let key,
    modulators = [];
  return (steps) => {
    if (key === steps) return;
    key = steps;
    source.disconnect();
    for (const mod of modulators) mod.stop();
    modulators = [];
    if (!steps) {
      source.connect(output);
      return;
    }
    const slope = 1 - 2 ** (steps / 12);
    const length = Math.round(context.sampleRate * Math.min(0.6, 0.07 / Math.abs(slope)));
    for (const phase of [0, 0.5]) {
      const delay = context.createDelay(1),
        fade = context.createGain();
      source.connect(delay).connect(fade).connect(output);
      function automate(param, curve) {
        const oscillator = context.createBufferSource();
        oscillator.buffer = context.createBuffer(1, length, context.sampleRate);
        const values = oscillator.buffer.getChannelData(0);
        for (let i = 0; i < length; i++) values[i] = curve((i / length + phase) % 1);
        oscillator.loop = true;
        param.value = 0;
        oscillator.connect(param);
        modulators.push(oscillator);
      }
      automate(
        delay.delayTime,
        (x) => 0.003 + (((slope > 0 ? x : 1 - x) * length) / context.sampleRate) * Math.abs(slope),
      );
      automate(fade.gain, (x) => Math.sin(Math.PI * x) ** 2);
    }
    const when = context.currentTime + 0.005;
    for (const mod of modulators) mod.start(when);
  };
}

// Apply one room preset to the summed voices. Keep raw inputs available for scoring.
function voiceBus(context, output) {
  const input = context.createGain(),
    shifted = context.createGain();
  const shift = pitchBus(context, shifted, output);
  let preset, osc, echo;
  function select(name) {
    if (preset === name) return;
    preset = name;
    input.disconnect();
    osc?.stop();
    osc = null;
    echo?.disconnect();
    shift(0);
    if (name === "robot") {
      const ring = context.createGain();
      ring.gain.value = 0.3;
      osc = context.createOscillator();
      osc.frequency.value = 65;
      osc.connect(ring.gain);
      osc.start();
      input.connect(ring).connect(output);
    } else if (name === "echo") {
      echo = context.createDelay();
      echo.delayTime.value = 0.21;
      const wet = context.createGain();
      wet.gain.value = 0.42;
      input.connect(output);
      input.connect(echo).connect(wet).connect(output);
      wet.connect(echo);
    } else {
      input.connect(shifted);
      shift(name === "giant" ? -6 : name === "chip" ? 7 : 0);
    }
  }
  select("clean");
  return { input, select };
}

const avatars = ["🦊", "🐼", "🐯", "🐙", "🐸", "🐱"];
const presets = [
  ["room", "Room default"],
  ["clean", "Natural"],
  ["robot", "Robot"],
  ["chip", "Chipmunk"],
  ["giant", "Giant"],
  ["echo", "Canyon echo"],
];
function personalMix(parent, entries, levels, change) {
  parent.replaceChildren();
  for (const [slot, name] of entries) {
    const row = document.createElement("label");
    row.className = "mixRow";
    const title = document.createElement("span");
    title.translate = false;
    title.textContent = name;
    const volume = document.createElement("input");
    Object.assign(volume, { type: "range", min: 0, max: 100, value: levels[slot] ?? 75 });
    const mute = document.createElement("button");
    let previous = Number(volume.value) || 75;
    function update() {
      levels[slot] = Number(volume.value);
      mute.textContent = levels[slot] ? "🔊" : "🔇";
      change(slot);
    }
    mute.onclick = () => {
      if (Number(volume.value)) {
        previous = Number(volume.value);
        volume.value = 0;
      } else volume.value = previous;
      update();
    };
    volume.oninput = update;
    update();
    row.append(title, volume, mute);
    parent.append(row);
  }
}
function masked(text, i, j) {
  return (i + j) % 3 === 0 ? "•".repeat(Math.min(9, text.length)) : text;
}
function pitchLane(canvas, notes, time, key, traces) {
  const g = canvas.getContext("2d"),
    W = canvas.width,
    H = canvas.height;
  const now = time * 10,
    x = (n) => W * (0.42 + (n - now) / 48);
  const center =
    notes[Math.floor(now)] ||
    notes.slice(Math.max(0, Math.floor(now)), Math.floor(now) + 20).find(Boolean) ||
    220;
  const note = (hz) => 12 * Math.log2(hz / 220);
  const middle = note(center) + key;
  canvas.center = (canvas.center ?? middle) * 0.92 + middle * 0.08;
  const y = (pitch) => H * (0.5 - Math.max(-0.45, Math.min(0.45, (pitch - canvas.center) / 24)));
  g.clearRect(0, 0, W, H);
  g.fillStyle = "#081327cc";
  g.fillRect(0, 0, W, H);
  g.fillStyle = "#ffffff12";
  for (let j = 0; j < 7; j++) g.fillRect(0, (H * j) / 6, W, 1);
  for (let n = Math.max(0, Math.floor(now) - 21); n < Math.min(notes.length, now + 29); n++) {
    if (!notes[n]) continue;
    g.fillStyle = n <= now ? "#b7c8ea70" : "#d7e4ff";
    g.fillRect(x(n), y(note(notes[n]) + key) - 4, W / 48 + 1, 8);
  }
  g.fillStyle = "#ffffff90";
  g.fillRect(x(now), 0, 2, H);
  for (const { trace, color } of traces) {
    g.strokeStyle = g.fillStyle = color;
    g.lineWidth = 4;
    g.beginPath();
    let prev = -100;
    for (const [n, pitch, perfect] of trace) {
      const px = x(n + 0.5),
        py = y(pitch);
      if (n - prev > 2 || n < prev) g.moveTo(px, py);
      else g.lineTo(px, py);
      prev = n;
      if (perfect && Math.abs(n - now) < 3) {
        g.save();
        g.shadowBlur = 18;
        g.shadowColor = color;
        g.fillRect(px - 6, py - 6, 12, 12);
        g.restore();
      }
    }
    g.stroke();
  }
}
function traceNote(trace, index, hz, target, perfect) {
  if (!hz || !target) return;
  const adjusted = 12 * Math.log2(hz / 220) - 12 * Math.round(Math.log2(hz / target));
  trace.push([index, adjusted, perfect]);
  if (trace.length > 45) trace.shift();
}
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
