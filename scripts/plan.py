#!/usr/bin/env python3
"""
The day's plan: which passage, from which reciter, for each of the three slots.

Deterministic on purpose: the same date and slot always produce the same plan,
so a re-run of a scheduled slot never changes what it produces and never
duplicates a video.

Rules (the owner's): one voice per video, no voice twice in the same day, and
the voice that leads the day changes every day so no single reciter dominates.

Usage:
    python scripts/plan.py --slot morning      # or noon / evening
    python scripts/plan.py --json --slot noon
"""
import argparse
import json
from datetime import date

SLOTS = ("morning", "noon", "evening")

# key: (Arabic name, everyayah folder, AlQuran Cloud edition for the fallback)
# Every folder was checked live against everyayah on 2026-12-09: a per-ayah
# file (013028.mp3) returns audio. Three names in the approved list did not
# exist under those exact spellings; the folders below are the real ones.
RECITERS = {
    "minshawi": ("محمد صديق المنشاوي", "Minshawy_Murattal_128kbps", "ar.minshawi"),
    "husary": ("محمود خليل الحصري", "Husary_128kbps", "ar.husary"),
    "tablawi": ("محمد محمود الطبلاوي", "Mohammad_al_Tablaway_128kbps", "ar.mohamedtablawi"),
    "dossari": ("ياسر الدوسري", "Yasser_Ad-Dussary_128kbps", "ar.yasseraldossari"),
    "ayyoub": ("محمد أيوب", "Muhammad_Ayyoub_128kbps", "ar.muhammadayyoub"),
    "hudhaify": ("علي الحذيفي", "Hudhaify_128kbps", "ar.hudhaify"),
    "alafasy": ("مشاري راشد العفاسي", "Alafasy_128kbps", "ar.alafasy"),
    "muaiqly": ("ماهر المعيقلي", "MaherAlMuaiqly128kbps", "ar.mahermuaiqly"),
}

# Murattal only: a mujawwad ayah runs about 35 s on its own, which leaves no
# room inside the 20-45 s window.
ROTATION = (
    "minshawi", "husary", "tablawi", "dossari",
    "ayyoub", "hudhaify", "alafasy", "muaiqly",
)

# theme, surah, start ayah, last ayah of the passage
CATALOG = (
    ("طمأنينة", 13, 28, 28),
    ("استغفار", 71, 10, 12),
    ("رحمة", 39, 53, 53),
    ("قرب الله", 2, 186, 186),
    ("صبر", 94, 5, 6),
    ("توكل", 65, 2, 3),
    ("شكر", 14, 7, 7),
    ("خشوع", 23, 1, 9),
    ("نور", 24, 35, 35),
    ("توبة", 66, 8, 8),
    ("ذكر", 33, 41, 43),
    ("رزق", 62, 9, 10),
    ("جنة", 55, 1, 12),
    ("ليل", 92, 1, 11),
    ("ضحى", 93, 1, 11),
    ("شرح", 94, 1, 8),
    ("تين", 95, 1, 8),
    ("أول ما نزل", 96, 1, 10),
    ("قدر", 97, 1, 5),
    ("زلزلة", 99, 1, 8),
    ("عصر", 103, 1, 3),
    ("كوثر", 108, 1, 3),
    ("نصر", 110, 1, 3),
    ("إخلاص", 112, 1, 4),
    ("فلق", 113, 1, 5),
    ("ناس", 114, 1, 6),
    ("ملك", 67, 1, 11),
    ("نبأ", 78, 1, 16),
    ("يونس في بطن الحوت", 21, 87, 88),
    ("تعارف", 49, 13, 13),
    ("مودة", 30, 21, 21),
    ("شفاء", 17, 82, 82),
    ("يس", 36, 1, 10),
    ("فاتحة", 1, 1, 7),
)


def slot_now(hour):
    """Which slot a run started at this Cairo hour belongs to."""
    if hour < 10:
        return "morning"
    if hour < 17:
        return "noon"
    return "evening"


def plan_for(day, slot):
    i = SLOTS.index(slot)
    d = day.toordinal()
    lead = d % len(ROTATION)
    key = ROTATION[(lead + i) % len(ROTATION)]
    n = d * len(SLOTS) + i
    theme, surah, start, end = CATALOG[n % len(CATALOG)]
    name, folder, edition = RECITERS[key]
    return {
        "date": day.isoformat(),
        "slot": slot,
        "theme": theme,
        "surah": surah,
        "start": start,
        "end": end,
        "reciter": key,
        "reciter_name": name,
        "everyayah_folder": folder,
        "alquran_edition": edition,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", choices=SLOTS, default="morning")
    ap.add_argument("--date", default=None, help="YYYY-MM-DD, default today")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    day = date.fromisoformat(args.date) if args.date else date.today()
    p = plan_for(day, args.slot)
    if args.json:
        print(json.dumps(p, ensure_ascii=False))
    else:
        print(f"{p['date']} {p['slot']}: {p['theme']} - سورة {p['surah']} "
              f"{p['start']}-{p['end']} - {p['reciter_name']}")


if __name__ == "__main__":
    main()
