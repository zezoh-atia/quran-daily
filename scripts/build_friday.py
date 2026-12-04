#!/usr/bin/env python3
"""
Friday special: salawat on the Prophet and the first ten ayahs of Surah Al-Kahf.

Runs on Thursday evening so the video is ready for Friday. Every text on
screen is either Quran or a well-known narration with its source named:

- Salawat Ibrahimiyya - Bukhari 3370, Muslim 406 (agreed upon).
- "The best of your days is Friday..." - Abu Dawud 1047, graded sahih by
  al-Albani.
- Al-Kahf ayahs 1-10, with the narration in Muslim 809 about the first ten
  ayahs being a protection from the Dajjal.

Nothing here is invented: if a wording could not be traced to a named source
it is not used.

Output: build/video.mp4 and build/caption.txt
"""
import json
import os
import sys
from datetime import datetime, timezone

import requests

import build_video as bv

KAHF = 18
FIRST_AYAHS = int(os.environ.get("FRIDAY_AYAHS", "10"))

SALAWAT = (
    "اللَّهُمَّ صَلِّ عَلَى مُحَمَّدٍ وَعَلَى آلِ مُحَمَّدٍ، كَمَا صَلَّيْتَ عَلَى "
    "إِبْرَاهِيمَ وَعَلَى آلِ إِبْرَاهِيمَ، إِنَّكَ حَمِيدٌ مَجِيدٌ. اللَّهُمَّ بَارِكْ "
    "عَلَى مُحَمَّدٍ وَعَلَى آلِ مُحَمَّدٍ، كَمَا بَارَكْتَ عَلَى إِبْرَاهِيمَ وَعَلَى "
    "آلِ إِبْرَاهِيمَ، إِنَّكَ حَمِيدٌ مَجِيدٌ"
)
SALAWAT_SOURCE = "متفق عليه - رواه البخاري ومسلم"

HADITH = (
    "إِنَّ مِنْ أَفْضَلِ أَيَّامِكُمْ يَوْمَ الْجُمُعَةِ، فَأَكْثِرُوا عَلَيَّ مِنَ "
    "الصَّلَاةِ فِيهِ، فَإِنَّ صَلَاتَكُمْ مَعْرُوضَةٌ عَلَيَّ"
)
HADITH_SOURCE = "رواه أبو داود (1047) وصححه الألباني"

TITLE = "يوم الجمعة"
SUBTITLE = "اللهم صلِّ وسلِّم على نبينا محمد ﷺ"
KAHF_HEADER = "سورة الكهف - أول عشر آيات"
KAHF_NOTE = "من حفظ عشر آيات من أول سورة الكهف عصم من الدجال - رواه مسلم"

TITLE_SECONDS = 5.0
HADITH_SECONDS = 8.0
CLOSING_SECONDS = 12.0

STYLES = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: CardTitle,Amiri,300,&H00E8D9B0,&H000000FF,&H00101010,&H64000000,-1,0,0,0,100,100,0,0,1,5,3,5,80,80,0,1
Style: Card,Amiri,190,&H00F5EFE0,&H000000FF,&H00101010,&H64000000,0,0,0,0,100,100,0,0,1,5,3,5,90,90,0,1
Style: CardSmall,Amiri,150,&H00F5EFE0,&H000000FF,&H00101010,&H64000000,0,0,0,0,100,100,0,0,1,4,2,5,90,90,0,1
Style: Attrib,Amiri,104,&H00B9C4D0,&H000000FF,&H00101010,&H64000000,0,0,0,0,100,100,0,0,1,3,1,5,100,100,0,1
Style: CardTop,Amiri,150,&H00E8D9B0,&H000000FF,&H00101010,&H64000000,-1,0,0,0,100,100,0,0,1,5,3,8,80,80,120,1
Style: Salawat,Amiri,118,&H00F5EFE0,&H000000FF,&H00101010,&H64000000,0,0,0,0,100,100,0,0,1,4,2,8,80,80,300,1
Style: Ayah,Amiri,210,&H00FFFFFF,&H000000FF,&H00101010,&H64000000,0,0,0,0,100,100,0,0,1,5,3,5,70,70,0,1
Style: Ref,Amiri,88,&H00B9C4D0,&H000000FF,&H00101010,&H64000000,0,0,0,0,100,100,0,0,1,3,1,2,80,80,120,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def wrap(text, every=6):
    """Break long Arabic text into short lines so cards stay readable."""
    words = text.split()
    lines = [" ".join(words[i:i + every]) for i in range(0, len(words), every)]
    return "\\N".join(lines)


def dialogue(start, end, style, text):
    return (f"Dialogue: 0,{bv.ass_timestamp(start)},{bv.ass_timestamp(end)},"
            f"{style},,0,0,0,,{text}")


def build_ass(ayah_cues, out_path):
    events = []

    # 1. Title card
    events.append(dialogue(0.0, TITLE_SECONDS, "CardTitle", TITLE))
    events.append(dialogue(0.8, TITLE_SECONDS, "CardSmall", SUBTITLE))

    # 2. The Friday hadith
    h_start = TITLE_SECONDS
    h_end = h_start + HADITH_SECONDS
    events.append(dialogue(h_start, h_end, "Card", wrap(HADITH, 6)))
    events.append(dialogue(h_start + 0.4, h_end, "Attrib", HADITH_SOURCE))

    # 3. Al-Kahf ayahs
    for start, end, text, ref in ayah_cues:
        events.append(dialogue(start, end, "Ayah", text.replace("\n", "\\N")))
        events.append(dialogue(start, end, "Ref", ref))

    # 4. Closing salawat card
    c_start = ayah_cues[-1][1]
    c_end = c_start + CLOSING_SECONDS
    events.append(dialogue(c_start, c_end, "CardTop", "صلوا على النبي"))
    events.append(dialogue(c_start + 0.5, c_end, "Salawat", wrap(SALAWAT, 5)))
    events.append(dialogue(c_start + 1.0, c_end, "Attrib", SALAWAT_SOURCE))

    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(STYLES + "\n".join(events) + "\n")
    return c_end


def silence(seconds, path):
    bv.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
            "-t", f"{seconds:.2f}", "-c:a", "aac", path])
    return path


def main():
    os.makedirs(bv.BUILD, exist_ok=True)
    font_dir = bv.ensure_fonts()

    name, ayahs = bv.fetch_surah(KAHF)
    bv.log(f"al-kahf: using the first {FIRST_AYAHS} of {len(ayahs)} ayahs")

    audio_dir = os.path.join(bv.BUILD, "surah_18")
    os.makedirs(audio_dir, exist_ok=True)

    parts, cues = [], []
    cursor = TITLE_SECONDS + HADITH_SECONDS
    for ayah in ayahs[:FIRST_AYAHS]:
        path = os.path.join(audio_dir, f"{ayah['numberInSurah']:03d}.mp3")
        bv.download(ayah["audio"], path)
        d = bv.duration_of(path)
        parts.append(path)
        cues.append((cursor, cursor + d, ayah["text"], f"الكهف - {ayah['numberInSurah']}"))
        cursor += d

    concat_list = os.path.join(bv.BUILD, "kahf_audio.txt")
    with open(concat_list, "w") as fh:
        for p in parts:
            fh.write(f"file '{os.path.abspath(p)}'\n")
    recitation = os.path.join(bv.BUILD, "kahf.m4a")
    bv.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_list,
            "-c:a", "aac", "-b:a", "192k", recitation])

    head = silence(TITLE_SECONDS + HADITH_SECONDS, os.path.join(bv.BUILD, "head.m4a"))
    tail = silence(CLOSING_SECONDS + 0.5, os.path.join(bv.BUILD, "tail.m4a"))
    alist = os.path.join(bv.BUILD, "friday_audio.txt")
    with open(alist, "w") as fh:
        for p in (head, recitation, tail):
            fh.write(f"file '{os.path.abspath(p)}'\n")
    audio_in = os.path.join(bv.BUILD, "friday_full.m4a")
    bv.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", alist,
            "-c:a", "aac", "-b:a", "192k", audio_in])

    ass_path = os.path.join(bv.BUILD, "subs.ass")
    total = build_ass(cues, ass_path)

    video = os.path.join(bv.BUILD, "video.mp4")
    bv.run([
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", "color=c=0x0b1220:s=1080x1920:r=30",
        "-i", audio_in,
        "-vf", f"ass={ass_path}:fontsdir={font_dir},vignette=PI/5,format=yuv420p",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", "30",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
        "-shortest", "-movflags", "+faststart",
        video,
    ])

    dur = bv.duration_of(video)
    size = os.path.getsize(video)
    bv.log(f"video.mp4 {dur:.1f}s {size / 1e6:.1f} MB (planned {total:.1f}s)")
    if dur > 10 * 60:
        sys.exit("video is longer than TikTok's 10 minute limit")

    caption = (
        "يوم الجمعة | سورة الكهف والصلاة على النبي ﷺ\n"
        "#الجمعة #الصلاة_على_النبي #سورة_الكهف #قرآن #jumuah"
    )
    with open(os.path.join(bv.BUILD, "caption.txt"), "w", encoding="utf-8") as fh:
        fh.write(caption)

    with open(os.path.join(bv.BUILD, "meta.json"), "w") as fh:
        json.dump({
            "kind": "friday",
            "surah": KAHF,
            "ayahs": len(parts),
            "duration": round(dur, 2),
            "bytes": size,
            "built_at": datetime.now(timezone.utc).isoformat(),
        }, fh, ensure_ascii=False, indent=2)
    bv.log("done")


if __name__ == "__main__":
    main()
