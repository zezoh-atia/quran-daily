#!/usr/bin/env python3
"""
The hashtag rule for every video: 4-7 tags, built per video, not a fixed block.

2 general (one trending + one Quran/Islamic), 1 for intention or sadaqah,
1 for the video's mood, and 1 carrying the reciter's name. The Friday video has
no reciter, so its fifth tag is the salawat instead.

Pools are the ones the owner approved; the pick inside each pool rotates with
the date and slot, so two videos the same day never carry the same two general
tags.
"""
from datetime import date

SLOTS = ("morning", "noon", "evening")

TRENDING = ("#fyp", "#foryou", "#foryoupage", "#ترند", "#اكسبلور")
QURAN = ("#قرآن", "#تيك_توك_إسلامي", "#إسلاميات", "#ريلز_قرآن", "#حالات_واتس_قرآن")
INTENTION = "#أجر"
SALAWAT = "#اللهم_صل_على_نبينا_محمد"
FRIDAY_MOOD = "#الجمعة"


def slug(text):
    """'ماهر المعيقلي' -> '#ماهر_المعيقلي'."""
    return "#" + "_".join(str(text).split())


def tags_for(plan):
    """plan: dict with date, slot, theme, reciter_name (reciter_name may be None)."""
    day = date.fromisoformat(plan["date"])
    slot = plan.get("slot")
    i = SLOTS.index(slot) if slot in SLOTS else 0
    n = day.toordinal() * len(SLOTS) + i

    tags = [TRENDING[n % len(TRENDING)], QURAN[n % len(QURAN)], INTENTION]

    theme = plan.get("theme")
    tags.append(slug(theme) if theme else FRIDAY_MOOD)

    if plan.get("reciter_name"):
        tags.append(slug(plan["reciter_name"]))
    else:
        tags.append(SALAWAT)

    out = []
    for t in tags:
        if t not in out:
            out.append(t)
    return out
