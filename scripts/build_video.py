#!/usr/bin/env python3
"""
Build one vertical Quran recitation video for a slot of the day.

- The passage (surah, start ayah, last ayah) and the reciter come from
  scripts/plan.py, which is deterministic per date and slot. Env vars
  SURAH, START_AYAH, END_AYAH and RECITER override the plan (manual runs).
- Audio comes from everyayah (one file per ayah, SSSAAA.mp3) for every reciter
  in the plan, with AlQuran Cloud's per-ayah audio kept as a fallback for the
  reciters that only exist there.
- The subtitle text is the Uthmani text from quran-uthmani. The basmala that
  edition prepends to ayah 1 of every surah except al-Fatiha and at-Tawba is
  stripped, because it is not part of that ayah.
- Audio is cut on ayah boundaries inside a 20-45 s window, and the video is
  1080x1920 with the Arabic text burned in through drawtext (harfbuzz shapes
  Arabic correctly; libass on this box does not).

Output: build/video.mp4, build/caption.txt, build/meta.json, build/plan.json
"""
import json
import os
import subprocess
import sys
from datetime import date, datetime, timezone

import requests

import plan as planner
import textnorm

TEXT_API = "https://api.alquran.cloud/v1/surah/{surah}/quran-uthmani"
AUDIO_API = "https://api.alquran.cloud/v1/surah/{surah}/{edition}"
EVERYAYAH = "https://everyayah.com/data/{folder}/{surah:03d}{ayah:03d}.mp3"

FONT_URL = (
    "https://github.com/google/fonts/raw/main/ofl/amiri/Amiri-Regular.ttf"
)
FONT_BOLD_URL = (
    "https://github.com/google/fonts/raw/main/ofl/amiri/Amiri-Bold.ttf"
)

# The window is the finished video's length. LEAD seconds of silence sit in
# front of the recitation for the title card, so the audio itself gets the rest.
MIN_SECONDS = int(os.environ.get("MIN_SECONDS", "20"))
MAX_SECONDS = int(os.environ.get("MAX_SECONDS", "45"))
HARD_MAX_SECONDS = int(os.environ.get("HARD_MAX_SECONDS", "60"))
LEAD = 1.5
AUDIO_MIN = MIN_SECONDS - LEAD
AUDIO_MAX = MAX_SECONDS - LEAD

BUILD = "build"
FONT_DIR = os.path.join(BUILD, "fonts")
FONT_AR = os.path.join(BUILD, "fonts", "Amiri-Bold.ttf")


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


def get_json(url):
    r = requests.get(url, timeout=60)
    r.raise_for_status()
    return r.json()["data"]


def ass_timestamp(seconds):
    h = int(seconds // 3600)
    m = int(seconds % 3600 // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def fetch_surah(number):
    """Legacy helper kept for scripts/build_friday.py: Alafasy text + audio."""
    data = get_json(AUDIO_API.format(surah=number, edition="ar.alafasy"))
    return data["name"], data["ayahs"]


def fetch_text(surah):
    """Uthmani text for the whole surah, basmala stripped from ayah 1."""
    data = get_json(TEXT_API.format(surah=surah))
    name, ayahs = data["name"], data["ayahs"]
    basmala = get_json(TEXT_API.format(surah=1))["ayahs"][0]["text"].strip("\ufeff").strip()
    for a in ayahs:
        text = a["text"].replace("\ufeff", "").strip()
        if a["numberInSurah"] == 1 and surah not in (1, 9) and text.startswith(basmala):
            text = text[len(basmala):].strip()
        a["text"] = text
    return name, ayahs


_edition_cache = {}


def audio_urls(surah, ayah, reciter):
    """everyayah first, then AlQuran Cloud's per-ayah audio as a fallback.

    A generator on purpose: the fallback is only asked for when the everyayah
    file actually fails. Some editions (ar.mohamedtablawi, ar.yasseraldossari)
    carry no per-ayah audio at all, and resolving them up front used to crash a
    build whose everyayah audio was perfectly fine.
    """
    name, folder, edition = planner.RECITERS[reciter]
    if folder:
        yield EVERYAYAH.format(folder=folder, surah=surah, ayah=ayah)
    if edition:
        try:
            if edition not in _edition_cache:
                _edition_cache[edition] = get_json(
                    AUDIO_API.format(surah=surah, edition=edition))["ayahs"]
            url = _edition_cache[edition][ayah - 1].get("audio")
        except Exception as exc:  # noqa: BLE001 - the fallback is never fatal
            log(f"fallback edition {edition} unusable: {exc}")
            url = None
        if url:
            yield url


def fetch_audio(surah, ayah, reciter, path):
    last = None
    for url in audio_urls(surah, ayah, reciter):
        try:
            download(url, path)
            return url
        except Exception as exc:  # noqa: BLE001 - any source failure falls through
            last = exc
            log(f"audio source failed for {surah}:{ayah} "
                f"({url.split('/')[2]}): {exc}")
    sys.exit(f"no audio for {surah}:{ayah} with {reciter}: {last}")


def esc(text):
    """Escape a string for a drawtext text='' value."""
    out = []
    for ch in text:
        if ch in "\\'%:,":
            out.append("\\" + ch)
        else:
            out.append(ch)
    return "".join(out)


def dt(text, font, size, colour, y, t0, t1, border=4):
    return (
        f"drawtext=fontfile={font}:text='{esc(text)}':fontsize={size}:"
        f"fontcolor={colour}:borderw={border}:bordercolor=black@0.75:"
        f"x=(w-text_w)/2:y={y}:enable='between(t,{t0:.2f},{t1:.2f})'"
    )


def wrap_text(text, size):
    """Split an ayah into lines that fit the 1080px frame at this font size."""
    per_line = max(12, int(900 / (size * 0.215)))
    words = text.replace("\n", " ").split()
    lines, cur = [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > per_line:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return lines


def build_filters(cues, title):
    """Title card, one text block per ayah, and the surah/ayah reference."""
    filters = [dt(title, FONT_AR, 132, "0xE8D9B0", 520, 0.0, 1.5, border=5)]
    for start, end, text, ref in cues:
        size = 150 if len(text) <= 30 else (112 if len(text) <= 80 else 88)
        lines = wrap_text(text, size)
        lh = int(size * 1.55)
        top = max(240, (1920 - len(lines) * lh) // 2)
        for i, line in enumerate(lines):
            filters.append(dt(line, FONT_AR, size, "0xFFFFFF",
                              top + i * lh, start, end, border=4))
        filters.append(dt(ref, FONT_AR, 58, "0xB9C4D0", 1700, start, end, border=3))
    return filters


def resolve_plan():
    """Manual env overrides win; otherwise the deterministic plan for now."""
    today = date.today()
    slot = os.environ.get("SLOT") or planner.slot_now(datetime.now().hour)
    if slot not in planner.SLOTS:
        slot = planner.slot_now(datetime.now().hour)
    p = planner.plan_for(today, slot)

    if os.environ.get("SURAH"):
        p["surah"] = int(os.environ["SURAH"])
        p["start"] = int(os.environ.get("START_AYAH", "1"))
        p["end"] = int(os.environ.get("END_AYAH", p["start"] + 10))
        p["theme"] = "اختيار يدوي"
    if os.environ.get("RECITER"):
        key = os.environ["RECITER"]
        if key not in planner.RECITERS:
            sys.exit(f"unknown reciter {key}; known: {', '.join(planner.RECITERS)}")
        name, folder, edition = planner.RECITERS[key]
        p.update({"reciter": key, "reciter_name": name,
                  "everyayah_folder": folder, "alquran_edition": edition})
    return p


def main():
    os.makedirs(BUILD, exist_ok=True)
    ensure_fonts()

    p = resolve_plan()
    surah, start_ayah, last_ayah = p["surah"], p["start"], p["end"]
    name, ayahs = fetch_text(surah)
    if last_ayah > len(ayahs):
        last_ayah = len(ayahs)
    if not 1 <= start_ayah <= last_ayah:
        sys.exit(f"bad ayah range {start_ayah}-{last_ayah} for surah {surah} "
                 f"({len(ayahs)} ayahs)")
    p["end"] = last_ayah
    log(f"plan: {p['slot']} | {p['theme']} | surah {surah} ({name}) "
        f"{start_ayah}-{last_ayah} | {p['reciter_name']}")

    audio_dir = os.path.join(BUILD, f"surah_{surah}")
    os.makedirs(audio_dir, exist_ok=True)

    parts, cues = [], []
    cursor = LEAD  # a short title card, then the recitation starts
    total = 0.0
    for ayah in ayahs[start_ayah - 1:last_ayah]:
        no = ayah["numberInSurah"]
        path = os.path.join(audio_dir, f"{p['reciter']}_{no:03d}.mp3")
        fetch_audio(surah, no, p["reciter"], path)
        d = duration_of(path)
        if parts and total + d > AUDIO_MAX:
            log(f"ayah {no} would pass the {MAX_SECONDS}s video window, "
                f"stopping at {total:.1f}s of audio")
            break
        if not parts and d > AUDIO_MAX:
            log(f"warning: first ayah {no} alone runs {d:.1f}s, over the "
                f"{MAX_SECONDS}s video window")
            if d > HARD_MAX_SECONDS:
                sys.exit(f"ayah {no} runs {d:.1f}s, over the hard cap "
                         f"{HARD_MAX_SECONDS}s")
        total += d
        parts.append(path)
        cues.append((cursor, cursor + d, ayah["text"], f"{name} - {no}"))
        cursor += d
        if total >= AUDIO_MAX:
            break

    if not parts:
        sys.exit("no audio downloaded")
    if total < AUDIO_MIN:
        log(f"warning: only {total:.1f}s of audio, under the {MIN_SECONDS}s "
            f"video window")

    concat_list = os.path.join(BUILD, "audio.txt")
    with open(concat_list, "w") as fh:
        for path in parts:
            fh.write(f"file '{os.path.abspath(path)}'\n")

    recitation = os.path.join(BUILD, "recitation.m4a")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_list,
         "-c:a", "aac", "-b:a", "192k", recitation])

    filters = build_filters(cues, name)

    # Silence in front so the title card has room, then the recitation.
    lead = os.path.join(BUILD, "lead.m4a")
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
         "-t", str(LEAD), "-c:a", "aac", lead])
    audio_in = os.path.join(BUILD, "audio_full.m4a")
    alist = os.path.join(BUILD, "audio_full.txt")
    with open(alist, "w") as fh:
        fh.write(f"file '{os.path.abspath(lead)}'\n")
        fh.write(f"file '{os.path.abspath(recitation)}'\n")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", alist,
         "-c:a", "aac", "-b:a", "192k", audio_in])

    video = os.path.join(BUILD, "video.mp4")
    vf = ",".join(filters + ["vignette=PI/5", "format=yuv420p"])
    run([
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", "color=c=0x0b1220:s=1080x1920:r=30",
        "-i", audio_in,
        "-vf", vf,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", "30",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
        "-shortest", "-movflags", "+faststart",
        video,
    ])

    dur = duration_of(video)
    size = os.path.getsize(video)
    log(f"video.mp4 {dur:.1f}s {size / 1e6:.1f} MB")
    if not MIN_SECONDS - 0.5 <= dur <= MAX_SECONDS + 0.5:
        log(f"warning: {dur:.1f}s is outside the {MIN_SECONDS}-{MAX_SECONDS}s window")
    if dur > 10 * 60:
        sys.exit("video is longer than TikTok's 10 minute limit")
    if size > 4 * 1024 ** 3:
        sys.exit("video is larger than TikTok's 4 GB limit")

    first = start_ayah
    last = start_ayah + len(parts) - 1
    ayah_range = f"{first}" if first == last else f"{first}-{last}"
    # Tags are added per video by scripts/caption_tags.py.
    caption = textnorm.to_latin_digits(f"{name} | الآيات {ayah_range}")
    with open(os.path.join(BUILD, "caption.txt"), "w", encoding="utf-8") as fh:
        fh.write(caption)

    p.update({
        "name": name,
        "ayah_first": first,
        "ayah_last": last,
        "duration": round(dur, 2),
        "bytes": size,
        "built_at": datetime.now(timezone.utc).isoformat(),
    })
    with open(os.path.join(BUILD, "plan.json"), "w", encoding="utf-8") as fh:
        json.dump(p, fh, ensure_ascii=False, indent=2)
    with open(os.path.join(BUILD, "meta.json"), "w", encoding="utf-8") as fh:
        json.dump(p, fh, ensure_ascii=False, indent=2)

    log(f"caption: {caption.splitlines()[0]}")
    log("done")


if __name__ == "__main__":
    main()
