"""Burn timed, colored lyrics into a portable 720p instrumental MP4."""

import os
import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg


def stamp(value):
    t = max(0, round(value * 100))
    return f"{t // 360000}:{t // 6000 % 60:02}:{t // 100 % 60:02}.{t % 100:02}"


def clean(text):
    return str(text).translate(
        str.maketrans({"\\": "／", "{": "(", "}": ")", "\n": " ", "\r": " "})
    )[:100]


def subtitles(data):
    out = [
        """[Script Info]
ScriptType: v4.00+
PlayResX: 1280
PlayResY: 720
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,Segoe UI,72,&H0087DBFF,&H00FFFFFF,&H00140F09,&H90000000,-1,0,0,0,100,100,0,0,1,2,1,5,40,40,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"""
    ]

    def event(start, end, text):
        if end > start:
            out.append(f"Dialogue: 0,{stamp(start)},{stamp(end)},Main,,0,0,0,,{text}")

    rows = data["rows"]
    offset = data.get("delay", 0)
    for i, row in enumerate(rows):
        words = row["words"]
        start = words[0]["start"] + offset
        nxt = rows[i + 1]["words"] if i + 1 < len(rows) else []
        end = words[-1]["end"] + offset
        if nxt:
            end = min(end + 0.35, nxt[0]["start"] + offset)
            event(
                start,
                end,
                r"{\pos(640,490)\fs44\1c&HDDD4BF&}"
                + " ".join(clean(w["text"]) for w in nxt),
            )
        color = row["color"]
        if len(color) != 7 or not all(c in "0123456789abcdefABCDEF" for c in color[1:]):
            raise ValueError("Invalid part color.")
        bgr = color[5:7] + color[3:5] + color[1:3]
        event(start, end, r"{\pos(640,215)\fs38\1c&H" + bgr + "&}" + clean(row["name"]))
        lyric = r"{\pos(640,360)\1c&H" + bgr + "&}"
        for j, w in enumerate(words):
            until = words[j + 1]["start"] if j + 1 < len(words) else w["end"]
            lyric += (
                r"{\kf"
                + str(max(1, round((until - w["start"]) * 100)))
                + "}"
                + clean(w["text"])
                + " "
            )
        event(start, end, lyric)
    return "\n".join(out)


def export_video(page, data):
    from karaoke import track_file, track_title

    audio = track_file(page, "instrumental")
    dest = page.parent
    name = "Sing along"
    if page.suffix == ".json":
        dest = Path.home() / "Downloads"
        dest.mkdir(exist_ok=True)
        name = track_title(page) + " - Karaoke"
    with tempfile.TemporaryDirectory(dir=dest) as folder:
        path = Path(folder)
        (path / "lyrics.ass").write_text(subtitles(data), encoding="utf-8-sig")
        cmd = [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-v",
            "error",
            "-nostdin",
            "-i",
            str(audio.resolve()),
            "-filter_complex",
            "[0:a]showwaves=s=1280x720:mode=cline:rate=25:colors=0x183e54,ass=lyrics.ass,format=yuv420p[v]",
            "-map",
            "[v]",
            "-map",
            "0:a",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            "song.mp4",
        ]
        result = subprocess.run(
            cmd,
            check=False,
            cwd=folder,
            capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode:
            raise RuntimeError(result.stderr.decode(errors="replace")[-300:])
        target = dest / f"{name}.mp4"
        i = 2
        while target.exists():
            target = dest / f"{name} {i}.mp4"
            i += 1
        os.rename(path / "song.mp4", target)
        return target
