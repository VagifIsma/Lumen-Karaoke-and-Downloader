// Two overlapping delay ramps shift pitch without moving the playback clock.
function pitchBus(context, source, output) {
  let key, modulators = [];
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
    const length = Math.round(context.sampleRate * Math.min(.6, .07 / Math.abs(slope)));
    for (const phase of [0, .5]) {
      const delay = context.createDelay(1), fade = context.createGain();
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
      automate(delay.delayTime, x => .003 + (slope > 0 ? x : 1-x) * length / context.sampleRate * Math.abs(slope));
      automate(fade.gain, x => Math.sin(Math.PI*x) ** 2);
    }
    const when = context.currentTime + .005;
    for (const mod of modulators) mod.start(when);
  };
}

// Apply one room preset to the summed voices. Keep raw inputs available for scoring.
function voiceBus(context, output) {
  const input = context.createGain(), shifted = context.createGain();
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
      ring.gain.value = .3;
      osc = context.createOscillator();
      osc.frequency.value = 65;
      osc.connect(ring.gain);
      osc.start();
      input.connect(ring).connect(output);
    } else if (name === "echo") {
      echo = context.createDelay();
      echo.delayTime.value = .21;
      const wet = context.createGain();
      wet.gain.value = .42;
      input.connect(output);
      input.connect(echo).connect(wet).connect(output);
      wet.connect(echo);
    } else {
      input.connect(shifted);
      shift(name === "giant" ? -6 : name === "chip" ? 7 : 0);
    }
  }
  select("clean");
  return {input, select};
}
