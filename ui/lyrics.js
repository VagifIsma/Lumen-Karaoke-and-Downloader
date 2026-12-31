// Corrections stay separate from the transcription, including in older players.
const originalLines = lines.slice();
let corrections = features.corrections || {};

function correctedLine(source, text) {
  const tokens = text.trim().split(/\s+/u);
  if (tokens.length === source.length) return source.map((w, i) => ({ ...w, text: tokens[i] }));

  // Leave matching edges alone. Borrow one adjacent cue for pure insertions.
  let left = 0,
    right = 0;
  const limit = Math.min(tokens.length, source.length);
  while (left < limit && tokens[left] === source[left].text) left++;
  while (left + right < limit && tokens.at(-1 - right) === source.at(-1 - right).text) right++;
  if (left + right === source.length) {
    if (left) left--;
    else right--;
  }
  const result = source.slice(0, left);
  const middle = tokens.slice(left, tokens.length - right);
  const first = source[left].start,
    last = source[source.length - right - 1].end;
  const step = middle.length ? (last - first) / middle.length : 0;
  middle.forEach((word, i) =>
    result.push({ text: word, start: first + i * step, end: first + (i + 1) * step }),
  );
  return result.concat(source.slice(source.length - right));
}

function applyCorrections(changes) {
  corrections = changes;
  originalLines.forEach((source, i) => {
    const text = changes[i];
    const line = text ? correctedLine(source, text) : source;
    if (lines[i] === line) return;
    lines[i] = line;
    const holder = rows[i].phrase;
    holder.replaceChildren();
    for (const word of line) {
      element("span", holder, word.text);
      holder.append(" ");
    }
  });
  shown = -1;
  fit();
  draw();
  publishChart();
}

if (Object.keys(corrections).length) applyCorrections(corrections);
$("#editLyrics").onclick = () => {
  if (!hosted) return notify("Use the library player to save corrections.");
  if (challenge || recorders) return notify("Finish the round or recording before editing.");
  audio.pause();
  show("Edit lyrics");
  element("p", content, "Correct the words in each line. The timing of unchanged words stays in place.");
  const preview = element("audio", content);
  preview.src = vocal.src;
  preview.preload = "none";
  let previewEnd = 0;
  preview.ontimeupdate = () => {
    if (preview.currentTime >= previewEnd) preview.pause();
  };
  const review = [];
  if (["turbo","small","base"].includes(features.recognizer))
    element("small", content, "Whisper · " + features.recognizer);
  const fields = lines.map((line, i) => {
    const row = element("div", content);
    row.className = "correction";
    const t = Math.floor(line[0].start);
    const cue = Math.floor(t / 60) + ":" + String(t % 60).padStart(2, "0");
    button(row, "▶ " + cue, () => {
      previewEnd = line.at(-1).end + delay + 0.4;
      preview.currentTime = Math.max(0, line[0].start + delay - 0.35);
      preview.play().catch((e) => (status.textContent = e.message));
    });
    const field = element("input", row);
    field.setAttribute("aria-label", cue);
    field.translate = false;
    field.maxLength = 400;
    field.value = lyric(i);
    if (!corrections[i] && Array.isArray(features.uncertain) &&
        features.uncertain.some(t => t >= line[0].start && t < line.at(-1).end)) {
      row.classList.add("review");
      review.push(field);
    }
    return field;
  });
  const actions = element("div", content);
  actions.className = "editBar";
  if (review.length) {
    element("small", actions, "Yellow lines may contain errors. Listen before correcting.");
    let cursor = 0;
    button(actions, "Next uncertain line", () => {
      const field = review[cursor++ % review.length];
      field.focus();
      field.scrollIntoView({block: "center"});
    });
  }
  const status = element("small", actions);
  const save = button(actions, "Save lyrics", async () => {
    const changes = {};
    fields.forEach((field, i) => {
      const text = field.value.trim().replace(/\s+/gu, " ");
      if (text && text !== originalLines[i].map((w) => w.text).join(" ")) changes[i] = text;
    });
    save.disabled = true;
    try {
      await control("lyrics", { id: songId, changes });
      applyCorrections(changes);
      panel.close();
      notify("Lyrics saved");
    } catch (e) {
      status.textContent = e.message;
    } finally {
      save.disabled = false;
    }
  });
  button(actions, "Restore original", () =>
    fields.forEach((field, i) => {
      field.value = originalLines[i].map((w) => w.text).join(" ");
    }),
  );
  fields[Math.max(0, shown)].scrollIntoView({ block: "center" });
};
