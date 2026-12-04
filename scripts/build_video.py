#!/usr/bin/env python3
"""
Build today's vertical Quran recitation video.

- Picks a short surah (so the audio fits inside TikTok's 10 minute API limit),
  rotating by date, or uses the SURAH env var.
- Downloads the recitation ayah by ayah from AlQuran Cloud (Mishary Alafasy),
  which also gives the Uthmani text for the subtitles.
- Concatenates the audio, times one subtitle cue per ayah, and renders a
  1080x1920 MP4 with the Arabic text burned in through libass (which shapes
  Arabic correctly).

Output: build/video.mp4 plus build/caption.txt
"""
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from datetime import date, datetime, timezone

import requests

API = "https://api.alquran.cloud/v1/surah/{surah}/ar.alafasy"
FONT_URL = (
    "https://github.com/google/fonts/raw/main/ofl/amiri/Amiri-Regular.ttf"
)
FONT_BOLD_URL = (
    "https://github.com/google/fonts/raw/main/ofl/amiri/Amiri-Bold.ttf"
)

# Short surahs only: their audio stays well under TikTok's 10 minute cap.
SHORT_SURAHS = [
    112, 113, 114, 108, 110, 103, 105, 106, 107, 109, 111, 104, 102, 101,
    100, 99, 98, 97, 96, 95, 94, 93, 92, 91, 90, 89, 88, 87, 86, 85, 84,
    83, 82, 81, 80, 79, 78, 1, 55, 67,
]
MAX_SECONDS = 9 * 60 + 30

BUILD = "build"
FONT_DIR = os.path.join(BUILD, "fonts")


def log(msg):
    print(f"[build_video] {msg}", flush=True)


def run(cmd, **kw):
    log(" ".join(str(c) for c in cmd))
    subprocess.run(cmd, check=True, **kw)


def download(url, path):
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return path
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(path, "wb") as fh:
            for chunk in r.iter_content(256 * 1024):
                fh.write(chunk)
    return path


def duration_of(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", path],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


def ensure_fonts():
    os.makedirs(FONT_DIR, exist_ok=True)
    for url in (FONT_URL, FONT_BOLD_URL):
        name = url.rsplit("/", 1)[-1]
        target = os.path.join(FONT_DIR, name)
        if not os.path.exists(target):
            log(f"downloading font {name}")
            download(url, target)
    return FONT_DIR


def fetch_surah(number):
    r = requests.get(API.format(surah=number), timeout=60)
    r.raise_for_status()
    data = r.json()["data"]
    return data["name"], data["ayahs"]


def pick_surah():
    """Use SURAH if set, otherwise rotate through the short surahs by date."""
    if os.environ.get("SURAH"):
        return int(os.environ["SURAH"])
    today = date.today()
    start = today.toordinal() % len(SHORT_SURAHS)
    return SHORT_SURAHS[start]


def ass_timestamp(seconds):
    h = int(seconds // 3600)
    m = int(seconds % 3600 // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def build_ass(cues, out_path, title):
    """One cue per ayah, plus a title card for the first two seconds."""
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Ayah,Amiri,84,&H00FFFFFF,&H000000FF,&H00101010,&H64000000,0,0,0,0,100,100,0,0,1,4,2,5,80,80,0,1
Style: Title,Amiri,110,&H00E8D9B0,&H000000FF,&H00101010,&H64000000,-1,0,0,0,100,100,0,0,1,5,2,5,60,60,0,1
Style: Ref,Amiri,52,&H00B9C4D0,&H000000FF,&H00101010,&H64000000,0,0,0,0,100,100,0,0,1,3,1,2,80,80,120,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [
        f"Dialogue: 0,{ass_timestamp(0)},{ass_timestamp(2.2)},Title,,0,0,0,,{title}",
    ]
    for start, end, text, ref in cues:
        safe = text.replace("\n", "\\N")
        lines.append(
            f"Dialogue: 0,{ass_timestamp(start)},{ass_timestamp(end)},Ayah,,0,0,0,,{safe}"
        )
        lines.append(
            f"Dialogue: 0,{ass_timestamp(start)},{ass_timestamp(end)},Ref,,0,0,0,,{ref}"
        )
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(head + "\n".join(lines) + "\n")
    return out_path


def main():
    os.makedirs(BUILD, exist_ok=True)
    font_dir = ensure_fonts()

    surah = pick_surah()
    name, ayahs = fetch_surah(surah)
    log(f"surah {surah} ({name}) with {len(ayahs)} ayahs")

    audio_dir = os.path.join(BUILD, f"surah_{surah}")
    os.makedirs(audio_dir, exist_ok=True)

    parts, cues = [], []
    cursor = 2.2  # the title card runs for the first 2.2 seconds
    total = 0.0
    for ayah in ayahs:
        path = os.path.join(audio_dir, f"{ayah['numberInSurah']:03d}.mp3")
        download(ayah["audio"], path)
        d = duration_of(path)
        total += d
        if total > MAX_SECONDS:
            log(f"audio would pass {MAX_SECONDS}s at ayah "
                f"{ayah['numberInSurah']}, stopping there")
            break
        parts.append(path)
        cues.append(
            (cursor, cursor + d, ayah["text"], f"{name} - {ayah['numberInSurah']}")
        )
        cursor += d

    if not parts:
        sys.exit("no audio downloaded")

    concat_list = os.path.join(BUILD, "audio.txt")
    with open(concat_list, "w") as fh:
        for p in parts:
            fh.write(f"file '{os.path.abspath(p)}'\n")

    recitation = os.path.join(BUILD, "recitation.m4a")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_list,
         "-c:a", "aac", "-b:a", "192k", recitation])

    ass_path = os.path.join(BUILD, "subs.ass")
    build_ass(cues, ass_path, name)

    # Two seconds of silence in front so the title card has room, then the audio.
    lead = os.path.join(BUILD, "lead.m4a")
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
         "-t", "2.2", "-c:a", "aac", lead])
    audio_in = os.path.join(BUILD, "audio_full.m4a")
    alist = os.path.join(BUILD, "audio_full.txt")
    with open(alist, "w") as fh:
        fh.write(f"file '{os.path.abspath(lead)}'\n")
        fh.write(f"file '{os.path.abspath(recitation)}'\n")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", alist,
         "-c:a", "aac", "-b:a", "192k", audio_in])

    video = os.path.join(BUILD, "video.mp4")
    ass_filter = (
        f"ass={ass_path}:fontsdir={font_dir},"
        "vignette=PI/5,format=yuv420p"
    )
    run([
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", "color=c=0x0b1220:s=1080x1920:r=30",
        "-i", audio_in,
        "-vf", ass_filter,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", "30",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
        "-shortest", "-movflags", "+faststart",
        video,
    ])

    dur = duration_of(video)
    size = os.path.getsize(video)
    log(f"video.mp4 {dur:.1f}s {size / 1e6:.1f} MB")
    if dur > 10 * 60:
        sys.exit("video is longer than TikTok's 10 minute limit")
    if size > 4 * 1024 ** 3:
        sys.exit("video is larger than TikTok's 4 GB limit")

    ayah_range = f"{parts and 1}-{len(parts)}"
    caption = (
        f"{name} | سورة {name} - الآيات {ayah_range}\n"
        "#quran #قرآن #تلاوة #اسلام #quranrecitation #القرآن_الكريم"
    )
    with open(os.path.join(BUILD, "caption.txt"), "w", encoding="utf-8") as fh:
        fh.write(caption)

    with open(os.path.join(BUILD, "meta.json"), "w") as fh:
        json.dump({
            "surah": surah,
            "name": name,
            "ayahs": len(parts),
            "duration": round(dur, 2),
            "bytes": size,
            "built_at": datetime.now(timezone.utc).isoformat(),
        }, fh, ensure_ascii=False, indent=2)

    log("done")


if __name__ == "__main__":
    main()
