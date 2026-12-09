#!/usr/bin/env python3
"""
Append the per-video hashtags to build/caption.txt.

Reads build/plan.json (written by build_video.py) so the mood and the reciter
tags match the video that was just built. With no plan.json it builds the
Friday set. Tags come from scripts/tags.py, which applies the owner's rule:
2 general, 1 intention, 1 mood, 1 reciter (4-7 tags in total).

Tags are dropped from the end if the caption would pass TikTok's limit, and
whatever was dropped is printed.
"""
import json
import os
from datetime import date

import tags as tagrule
import textnorm

LIMIT = int(os.environ.get("CAPTION_LIMIT", "2000"))
CAPTION = os.path.join("build", "caption.txt")
PLAN = os.path.join("build", "plan.json")


def load_plan():
    if os.path.exists(PLAN):
        with open(PLAN, encoding="utf-8") as fh:
            p = json.load(fh)
        return {
            "date": p.get("date") or date.today().isoformat(),
            "slot": p.get("slot"),
            "theme": p.get("theme"),
            "reciter_name": p.get("reciter_name"),
        }
    return {"date": date.today().isoformat(), "slot": None,
            "theme": None, "reciter_name": None}


def main():
    with open(CAPTION, encoding="utf-8") as fh:
        caption = fh.read().rstrip("\n")

    plan = load_plan()
    tags = tagrule.tags_for(plan)

    kept, dropped = [], []
    for tag in tags:
        if tag in caption:
            continue
        trial = " ".join(kept + [tag])
        if len(caption) + 1 + len(trial) <= LIMIT:
            kept.append(tag)
        else:
            dropped.append(tag)

    out = textnorm.to_latin_digits(caption + (" " + " ".join(kept) if kept else ""))
    with open(CAPTION, "w", encoding="utf-8") as fh:
        fh.write(out + "\n")

    print(f"[caption] {len(out)} chars, {len(kept)} tags "
          f"({plan.get('slot') or 'friday'})")
    if dropped:
        print("[caption] dropped for length: " + " ".join(dropped))
    print(out)


if __name__ == "__main__":
    main()
