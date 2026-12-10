#!/usr/bin/env python3
"""
Write build/preview.json: the one file the preview page for this render is
built from.

Nothing in this pipeline posts on its own. A render ends with a video, a
caption, and this manifest. The preview page for that video is assembled from
the manifest alone, so the caption the generator wrote and the exact artifact
to publish travel with the video instead of being retyped later.

Usage (the workflow sets GITHUB_RUN_ID for it):
    GITHUB_RUN_ID=12345 python scripts/preview_manifest.py
"""
import json
import os
import re
import sys
from datetime import date, datetime, timezone

BUILD = "build"
PLAN = os.path.join(BUILD, "plan.json")
META = os.path.join(BUILD, "meta.json")
CAPTION = os.path.join(BUILD, "caption.txt")
OUT = os.path.join(BUILD, "preview.json")

# Name of the uploaded artifact the publish workflow downloads from.
ARTIFACT = os.environ.get("PREVIEW_ARTIFACT", "video")


def read_json(path):
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def main():
    if not os.path.exists(CAPTION):
        sys.exit("preview_manifest: build/caption.txt is missing")
    with open(CAPTION, encoding="utf-8") as fh:
        caption = fh.read().strip()
    if not caption:
        sys.exit("preview_manifest: build/caption.txt is empty")

    plan = read_json(PLAN)
    meta = read_json(META)
    if not plan and not meta:
        sys.exit("preview_manifest: neither plan.json nor meta.json was written")

    day = plan.get("date") or date.today().isoformat()
    slot = plan.get("slot") or meta.get("kind") or "friday"
    first = plan.get("ayah_first") or plan.get("start")
    last = plan.get("ayah_last") or plan.get("end")
    if first and last:
        ayahs = str(first) if str(first) == str(last) else f"{first}-{last}"
    else:
        ayahs = ""
    surah = plan.get("surah")

    parts = [day, str(slot)]
    if surah:
        parts.append(str(surah))
    if ayahs:
        parts.append(ayahs)

    manifest = {
        "schema": 1,
        "video_id": "-".join(parts),
        "date": day,
        "slot": slot,
        "theme": plan.get("theme"),
        "surah": surah,
        "surah_name": plan.get("name"),
        "ayahs": ayahs,
        "reciter": plan.get("reciter_name") or plan.get("reciter"),
        "duration": plan.get("duration") or meta.get("duration"),
        "bytes": plan.get("bytes") or meta.get("bytes"),
        "caption": caption,
        "hashtags": re.findall(r"#[^\s#]+", caption),
        "run_id": os.environ.get("GITHUB_RUN_ID", ""),
        "artifact": ARTIFACT,
        "video_path": "build/video.mp4",
        "caption_path": "build/caption.txt",
        "privacy": "SELF_ONLY",
        "publish_workflow": "publish.yml",
        "written_at": datetime.now(timezone.utc).isoformat(),
    }

    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)

    print(f"[preview] {manifest['video_id']} run={manifest['run_id']} "
          f"{len(manifest['hashtags'])} tags {manifest['bytes']} bytes")
    print(f"[preview] caption: {caption}")


if __name__ == "__main__":
    main()
